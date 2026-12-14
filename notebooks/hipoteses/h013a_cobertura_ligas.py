"""H013a — cobertura de SHOT/SOG e do `commentary` da ESPN na Premier League e na LaLiga. Código de PESQUISA.

Termos da ESPN `[não lido]`: uso restrito a pesquisa local. Os JSON crus ficam em `data/raw/espn_shots_leagues/`
(fora do Git, comprimidos em gzip); no repositório entram só agregados sem nome nem id de clube ou atleta (B1).

Coleta: uma requisição por URL, espaçadas; falha passageira (timeout, 408, 429, 5xx) tem no máximo uma segunda
tentativa; recusa ou erro permanente é registrado e não se repete (AGENTS.md). Cada resposta tem SHA-256 do corpo
descomprimido em `captures.csv`.

A temporada de cada jogo da ESPN sai do casamento com o silver de produção (openfootball fixado), por data (±1 dia)
e pelos dois `club_id`; jogos da temporada corrente (sem silver local) usam a janela de 1º de julho.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from h010a_dataset_chutes import parse_summary

from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry, UnknownClubError, load_club_registry
from brasileirao.data_pipeline.espn_shots import FINISHED_STATUSES, parse_team_shots
from brasileirao.leagues.ingest import history_records, load_league_pins, openfootball_file
from brasileirao.leagues.sources import OPENFOOTBALL_SOURCE, parse_openfootball

ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
LEAGUES = {"premier-league": "eng.1", "la-liga": "esp.1"}
RAW_ROOT = Path("data/raw/espn_shots_leagues")
SPACING_SECONDS = 1.2
TRANSIENT_WAIT_SECONDS = 6.0
TIMEOUT_SECONDS = 30
ABORT_AFTER_REFUSALS = 20
CURRENT_SEASON = 2026

# Nomes da ESPN fora do cadastro de clubes das ligas; conferidos à mão contra `data/reference/clubs_*.csv`.
# "Deportivo" é o Deportivo La Coruña: o Alavés tem nome próprio na ESPN e as temporadas batem com o silver.
ESPN_ALIASES: dict[str, dict[str, str]] = {
    "premier-league": {},
    "la-liga": {
        "Celta Vigo": "celta",
        "Deportivo": "deportivo-la-coruna",
        "Racing Santander": "racing-santander",
    },
}


def scoreboard_url(league: str, year: int) -> str:
    return f"{ESPN_SITE}/{league}/scoreboard?dates={year}&limit=1000"


def summary_url(league: str, event_id: str) -> str:
    return f"{ESPN_SITE}/{league}/summary?event={event_id}"


Fetcher = Callable[[str], tuple[int, bytes]]


def urllib_fetch(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "aindada-research", "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return 0, b""


def _plain(raw: bytes) -> bytes:
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def is_transient(status: int) -> bool:
    return status in {0, 408, 429} or status >= 500


@dataclass
class GzipCollector:
    """Cache gzip por URL; uma requisição, segunda só em falha passageira; recusas seguidas abortam a coleta."""

    raw_dir: Path
    fetch: Fetcher = urllib_fetch
    spacing_seconds: float = SPACING_SECONDS
    sleep: Callable[[float], None] = time.sleep
    requests_made: int = 0
    consecutive_refusals: int = 0
    captures: list[dict[str, Any]] = field(default_factory=list)

    def path(self, name: str) -> Path:
        return self.raw_dir / f"{name}.json.gz"

    def cached(self, name: str) -> Any | None:
        target = self.path(name)
        return json.loads(gzip.decompress(target.read_bytes())) if target.exists() else None

    def _attempt(self, url: str) -> tuple[int, bytes]:
        if self.requests_made:
            self.sleep(self.spacing_seconds)
        self.requests_made += 1
        return self.fetch(url)

    def get_json(self, url: str, name: str) -> Any | None:
        cached = self.cached(name)
        if cached is not None:
            return cached
        requested_at = datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        status, raw = self._attempt(url)
        attempts = 1
        if is_transient(status):
            self.sleep(TRANSIENT_WAIT_SECONDS)
            status, raw = self._attempt(url)
            attempts = 2
        record: dict[str, Any] = {
            "url": url,
            "requested_at_utc": requested_at,
            "http_status": status,
            "attempts": attempts,
            "raw_sha256": None,
            "raw_path": None,
        }
        if status != 200 or not raw:
            self.consecutive_refusals += 1
            self.captures.append(record)
            return None
        self.consecutive_refusals = 0
        plain = _plain(raw)
        payload = json.loads(plain)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.path(name).write_bytes(gzip.compress(plain, compresslevel=6))
        record["raw_sha256"] = hashlib.sha256(plain).hexdigest()
        record["raw_path"] = str(self.path(name))
        self.captures.append(record)
        return payload

    @property
    def refused_too_often(self) -> bool:
        return self.consecutive_refusals >= ABORT_AFTER_REFUSALS


def append_captures(path: Path, captures: Iterable[Mapping[str, Any]]) -> None:
    rows = list(captures)
    if not rows:
        return
    new_file = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


@dataclass(frozen=True)
class Event:
    league: str
    event_id: str
    kickoff_utc: str
    status: str
    home_name: str
    away_name: str
    home_score: int | None
    away_score: int | None

    @property
    def finished(self) -> bool:
        return self.status in FINISHED_STATUSES


def _score(value: Any) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def parse_scoreboard(league: str, payload: Mapping[str, Any]) -> list[Event]:
    events = []
    for event in payload.get("events") or []:
        competition = (event.get("competitions") or [{}])[0]
        sides = {item.get("homeAway"): item for item in competition.get("competitors") or []}
        home, away = sides.get("home", {}), sides.get("away", {})
        events.append(
            Event(
                league=league,
                event_id=str(event["id"]),
                kickoff_utc=str(event.get("date", "")),
                status=str(((event.get("status") or {}).get("type") or {}).get("name", "")),
                home_name=str((home.get("team") or {}).get("displayName", "")),
                away_name=str((away.get("team") or {}).get("displayName", "")),
                home_score=_score(home.get("score")),
                away_score=_score(away.get("score")),
            )
        )
    return events


def played_but_scheduled(event: Event, today: date) -> bool:
    """Jogo passado com placar que a ESPN deixou como `STATUS_SCHEDULED` (5 na LaLiga 2022-23)."""
    return (
        event.status == "STATUS_SCHEDULED"
        and event.kickoff_utc[:10] < today.isoformat()
        and event.home_score is not None
        and event.away_score is not None
    )


def scoreboard_years(first_season: int, today: date) -> list[int]:
    return list(range(first_season, today.year + 1))


def in_window(event: Event, first_season: int) -> bool:
    return event.kickoff_utc[:10] >= f"{first_season}-07-01"


def collect(
    collector_for: Callable[[str], GzipCollector],
    first_seasons: Mapping[str, int],
    today: date,
    deadline: float,
    log: Callable[[str], None] = print,
) -> dict[str, list[Event]]:
    """Calendários por ano civil e `summary` dos jogos encerrados desde a primeira temporada do histórico."""
    calendars: dict[str, list[Event]] = {}
    for code, league in LEAGUES.items():
        collector = collector_for(league)
        events: dict[str, Event] = {}
        for year in scoreboard_years(first_seasons[code], today):
            payload = collector.get_json(scoreboard_url(league, year), f"scoreboard_{year}")
            if payload is not None:
                events.update({event.event_id: event for event in parse_scoreboard(league, payload)})
        calendars[code] = sorted(events.values(), key=lambda event: event.kickoff_utc)
        wanted = [
            event
            for event in calendars[code]
            if in_window(event, first_seasons[code]) and (event.finished or played_but_scheduled(event, today))
        ]
        for position, event in enumerate(wanted, start=1):
            if time.monotonic() > deadline:
                log(f"{league}: prazo atingido em {position - 1}/{len(wanted)}")
                return calendars
            if collector.refused_too_often:
                log(f"{league}: {ABORT_AFTER_REFUSALS} recusas seguidas; coleta interrompida")
                return calendars
            collector.get_json(summary_url(league, event.event_id), f"summary_{event.event_id}")
            if position % 250 == 0:
                log(f"{league}: {position}/{len(wanted)} ({collector.requests_made} requisições)")
        log(f"{league}: {len(wanted)} jogos encerrados no histórico; {collector.requests_made} requisições")
    return calendars


# --- silver de produção e casamento -------------------------------------------------------------------------


def load_silver(code: str) -> pd.DataFrame:
    """Histórico do silver de produção (openfootball fixado e com SHA-256 conferido), sem a temporada corrente."""

    pins = load_league_pins(PATHS.league_source_pins, code)
    registry = load_club_registry(PATHS.reference / pins.clubs_file)
    repo_dir = f"{pins.openfootball_repo}-{pins.openfootball_commit[:12]}"
    folder = PATHS.league_data(code) / "raw" / OPENFOOTBALL_SOURCE / repo_dir
    records: list[dict[str, object]] = []
    for season in pins.history_seasons:
        text = (folder / openfootball_file(season, pins.openfootball_path)).read_text(encoding="utf-8")
        records.extend(history_records(parse_openfootball(text, season), registry, "openfootball"))
    return pd.DataFrame(records)


def resolve(registry: ClubRegistry, code: str, espn_name: str) -> str | None:
    try:
        return registry.resolve(espn_name)
    except (UnknownClubError, KeyError):
        alias = ESPN_ALIASES[code].get(espn_name)
        return alias if alias in registry.clubs else None


def season_by_window(kickoff_utc: str) -> int:
    day = date.fromisoformat(kickoff_utc[:10])
    return day.year if day.month >= 7 else day.year - 1


def match_events(events: pd.DataFrame, silver: pd.DataFrame) -> pd.DataFrame:
    """Casa jogo da ESPN com o silver pelos dois `club_id` e data a até 1 dia; traz temporada e placar do silver."""
    keyed = silver.assign(match_date=pd.to_datetime(silver["match_date"]).dt.date)
    lookup: dict[tuple[str, str], list[tuple[date, int, int, int]]] = {}
    for row in keyed.itertuples(index=False):
        lookup.setdefault((row.home_id, row.away_id), []).append(
            (row.match_date, int(row.season), int(row.home_goals), int(row.away_goals))
        )
    seasons, silver_home, silver_away = [], [], []
    for row in events.itertuples(index=False):
        found = None
        day = date.fromisoformat(row.kickoff_utc[:10])
        for candidate in lookup.get((row.home_id, row.away_id), []):
            if abs((candidate[0] - day).days) <= 1:
                found = candidate
                break
        seasons.append(found[1] if found else None)
        silver_home.append(found[2] if found else None)
        silver_away.append(found[3] if found else None)
    return events.assign(silver_season=seasons, silver_home_goals=silver_home, silver_away_goals=silver_away)


# --- métricas por jogo --------------------------------------------------------------------------------------


def commentary_profile(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Quanto do `commentary` serve a um xG (extração da H010a): finalizações, zona, coordenadas Opta e gols."""
    shots, own_goals = parse_summary(summary, "", 0, "")
    entries = summary.get("commentary") or []
    scales = {shot["coord_scale"] for shot in shots if shot["coord_scale"] != "ausente"}
    record: dict[str, Any] = {
        "commentary_entries": len(entries),
        "commentary_with_play": sum(1 for entry in entries if entry.get("play")),
        "commentary_shots": len(shots),
        "commentary_shots_with_zone": sum(shot["zone"] != "sem_classificacao" for shot in shots),
        "commentary_shots_with_xy": sum(shot["coord_scale"] != "ausente" for shot in shots),
        "commentary_shots_unknown_side": sum(shot["team_side"] not in {"home", "away"} for shot in shots),
        "coord_scale": "+".join(sorted(scales)) or "ausente",
    }
    for side in ("home", "away"):
        side_goals = sum(shot["is_goal"] for shot in shots if shot["team_side"] == side)
        record[f"{side}_commentary_goals"] = side_goals + own_goals[side]
    return record


GAME_COLUMNS = (
    *(
        f"{side}_{name}"
        for side in ("home", "away")
        for name in (
            "score_summary",
            "shots",
            "sog",
            "team_shots",
            "team_sog",
            "own_goals_for_rival",
            "commentary_goals",
        )
    ),
    "commentary_entries",
    "commentary_with_play",
    "commentary_shots",
    "commentary_shots_with_zone",
    "commentary_shots_with_xy",
    "commentary_shots_unknown_side",
    "coord_scale",
)


def game_record(summary: Mapping[str, Any], event_id: str) -> dict[str, Any]:
    """SOG/SHOT pela soma de atletas, placar da ESPN e perfil do `commentary`, num registro por jogo."""
    record: dict[str, Any] = {"event_id": event_id}
    for row in parse_team_shots(summary, event_id, None):
        if row.side not in {"home", "away"}:
            continue
        record[f"{row.side}_score_summary"] = row.score
        record[f"{row.side}_shots"] = row.athlete_shots
        record[f"{row.side}_sog"] = row.athlete_shots_on_target
        record[f"{row.side}_team_shots"] = row.team_shots
        record[f"{row.side}_team_sog"] = row.team_shots_on_target
        record[f"{row.side}_own_goals_for_rival"] = row.athlete_own_goals
    record.update(commentary_profile(summary))
    return record


def has_shots(frame: pd.DataFrame) -> pd.Series:
    columns = ["home_shots", "away_shots", "home_sog", "away_sog"]
    return frame[columns].notna().all(axis=1)


def goals_minus_own(frame: pd.DataFrame, side: str) -> pd.Series:
    """Gols do lado sem os contra a favor (gol contra é marcado pelo rival e não é finalização do lado)."""
    rival = "away" if side == "home" else "home"
    own = frame[f"{rival}_own_goals_for_rival"].fillna(0)
    return frame[f"{side}_score_summary"] - own


def league_calendar(code: str, today: date) -> pd.DataFrame:
    """Jogos da ESPN no histórico (encerrados ou passados com placar), com `club_id` e temporada do silver."""
    league = LEAGUES[code]
    pins = load_league_pins(PATHS.league_source_pins, code)
    registry = load_club_registry(PATHS.reference / pins.clubs_file)
    collector = GzipCollector(RAW_ROOT / "raw" / league)
    events: dict[str, Event] = {}
    for year in scoreboard_years(pins.history_seasons[0], today):
        payload = collector.cached(f"scoreboard_{year}")
        if payload is not None:
            events.update({event.event_id: event for event in parse_scoreboard(league, payload)})
    rows = [
        {
            **event.__dict__,
            "home_id": resolve(registry, code, event.home_name),
            "away_id": resolve(registry, code, event.away_name),
            "status_anomaly": not event.finished,
        }
        for event in events.values()
        if in_window(event, pins.history_seasons[0]) and (event.finished or played_but_scheduled(event, today))
    ]
    frame = match_events(pd.DataFrame(rows), load_silver(code))
    window = frame["kickoff_utc"].map(season_by_window)
    frame["season"] = frame["silver_season"].fillna(window.where(window >= pins.current_season)).astype("Int64")
    return frame


def league_games(code: str, today: date) -> pd.DataFrame:
    """Um registro por jogo: calendário casado com o silver e o que o `summary` em cache traz."""
    calendar = league_calendar(code, today)
    collector = GzipCollector(RAW_ROOT / "raw" / LEAGUES[code])
    records = []
    for event_id in calendar["event_id"]:
        summary = collector.cached(f"summary_{event_id}")
        record = {"event_id": event_id, "has_summary": summary is not None}
        if summary is not None:
            record.update(game_record(summary, event_id))
        records.append(record)
    games = calendar.merge(pd.DataFrame(records), on="event_id", how="left")
    return games.reindex(columns=[*games.columns, *(name for name in GAME_COLUMNS if name not in games.columns)])


def coherence(frame: pd.DataFrame) -> pd.DataFrame:
    """Colunas de coerência por jogo: placar ESPN × silver, gol > SOG, SOG > SHOT e gols do `commentary`."""
    out = frame.copy()
    out["shots_complete"] = has_shots(out)
    out["score_vs_silver"] = (out["home_score_summary"] == out["silver_home_goals"]) & (
        out["away_score_summary"] == out["silver_away_goals"]
    )
    goals_over = pd.Series(False, index=out.index)
    sog_over = pd.Series(False, index=out.index)
    for side in ("home", "away"):
        goals_over |= goals_minus_own(out, side) > out[f"{side}_sog"]
        sog_over |= out[f"{side}_sog"] > out[f"{side}_shots"]
    team_over = pd.Series(False, index=out.index)
    same_sog = pd.Series(True, index=out.index)
    for side in ("home", "away"):
        team_over |= goals_minus_own(out, side) > out[f"{side}_team_sog"]
        same_sog &= out[f"{side}_sog"] == out[f"{side}_team_sog"]
    out["goals_over_sog"] = goals_over & out["shots_complete"]
    out["goals_over_team_sog"] = team_over
    out["athlete_sog_equals_team"] = same_sog
    out["sog_over_shots"] = sog_over & out["shots_complete"]
    out["commentary_goals_match"] = (out["home_commentary_goals"] == out["home_score_summary"]) & (
        out["away_commentary_goals"] == out["away_score_summary"]
    )
    return out


def season_table(games: pd.DataFrame, silver_counts: Mapping[int, int]) -> pd.DataFrame:
    """Métricas (a), (b) e (c) por temporada, só com contagens e proporções."""
    rows = []
    for season, group in games.groupby("season"):
        summaries = group[group["has_summary"]]
        complete = summaries[summaries["shots_complete"]]
        shots = summaries["commentary_shots"].sum()
        athlete_shots = (complete["home_shots"] + complete["away_shots"]).sum()
        reference = silver_counts.get(int(season))
        rows.append(
            {
                "temporada": int(season),
                "jogos silver": reference if reference is not None else "n/d",
                "jogos ESPN casados": int(group["silver_season"].notna().sum()),
                "com summary": len(summaries),
                "com SHOT e SOG": len(complete),
                "(a) cobertura % do silver": round(100 * len(complete) / reference, 2) if reference else None,
                "placar summary = silver %": round(100 * summaries["score_vs_silver"].mean(), 2) if reference else None,
                "(b) jogos gol > SOG": int(complete["goals_over_sog"].sum()),
                "jogos gol > SOG do time (boxscore)": int(complete["goals_over_team_sog"].sum()),
                "SOG atletas = time %": round(100 * complete["athlete_sog_equals_team"].mean(), 2)
                if len(complete)
                else None,
                "SOG do time ausente %": round(
                    100 * complete[["home_team_sog", "away_team_sog"]].isna().any(axis=1).mean(), 2
                )
                if len(complete)
                else None,
                "jogos SOG > SHOT": int(complete["sog_over_shots"].sum()),
                "(c) jogos com finalização no commentary %": round(100 * (summaries["commentary_shots"] > 0).mean(), 2),
                "finalizações com zona %": round(100 * summaries["commentary_shots_with_zone"].sum() / shots, 2)
                if shots
                else None,
                "finalizações com x/y %": round(100 * summaries["commentary_shots_with_xy"].sum() / shots, 2)
                if shots
                else None,
                "commentary ÷ SHOT": round(float(complete["commentary_shots"].sum() / athlete_shots), 3)
                if athlete_shots
                else None,
                "gols do commentary = placar %": round(100 * summaries["commentary_goals_match"].mean(), 2),
                "escala x/y": "/".join(sorted(set(summaries["coord_scale"].dropna()))),
            }
        )
    return pd.DataFrame(rows)


# --- sonda da Série A 2015–2017 -----------------------------------------------------------------------------

SERIE_A = "bra.1"
PROBE_SEASONS = (2015, 2016, 2017)
PROBE_SIZE = 15
PROBE_SEED = 13
PROBE_SPACING_SECONDS = 3.0
SERIE_A_CACHE = Path("data/raw/espn_shots/raw")


def cached_plain(name: str) -> Any | None:
    """`summary`/calendário já baixado pela H004 (JSON sem compressão em `data/raw/espn_shots/raw`)."""
    target = SERIE_A_CACHE / f"{name}.json"
    return json.loads(target.read_bytes()) if target.exists() else None


def probe_sample(events: list[Event], cached_ids: set[str], size: int, seed: int) -> list[Event]:
    """Amostra de jogos encerrados; quando o cache já cobre o tamanho pedido, sorteia só dentro dele."""
    finished = sorted((event for event in events if event.finished), key=lambda event: event.event_id)
    in_cache = [event for event in finished if event.event_id in cached_ids]
    pool = in_cache if len(in_cache) >= size else finished
    return sorted(random.Random(seed).sample(pool, min(size, len(pool))), key=lambda event: event.kickoff_utc)


def probe_serie_a(collector: GzipCollector) -> pd.DataFrame:
    cached_ids = {path.stem.removeprefix("summary_") for path in SERIE_A_CACHE.glob("summary_*.json")}
    records = []
    for season in PROBE_SEASONS:
        name = f"season_{season}"
        payload = cached_plain(name) or collector.get_json(scoreboard_url(SERIE_A, season), f"scoreboard_{season}")
        if payload is None:
            continue
        for event in probe_sample(parse_scoreboard(SERIE_A, payload), cached_ids, PROBE_SIZE, PROBE_SEED):
            summary_name = f"summary_{event.event_id}"
            summary = cached_plain(summary_name)
            origin = "cache_h004"
            if summary is None:
                summary = collector.get_json(summary_url(SERIE_A, event.event_id), summary_name)
                origin = "coleta_h013a"
            record = {"season": season, "origin": origin, "fetched": summary is not None}
            if summary is not None:
                record.update(game_record(summary, event.event_id))
                record["home_score"], record["away_score"] = event.home_score, event.away_score
            records.append(record)
    return pd.DataFrame(records)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=1.9)
    parser.add_argument("--probe", action="store_true", help="só a sonda da Série A 2015–2017")
    arguments = parser.parse_args()
    if arguments.probe:
        collector = GzipCollector(RAW_ROOT / "raw" / SERIE_A, spacing_seconds=PROBE_SPACING_SECONDS)
        try:
            probe = probe_serie_a(collector)
        finally:
            append_captures(RAW_ROOT / "tables" / "captures_bra.1_sonda.csv", collector.captures)
        probe.to_csv(RAW_ROOT / "tables" / "sonda_serie_a_2015_2017.csv", index=False)
        print(probe.groupby(["season", "origin"]).size())
        return 0
    deadline = time.monotonic() + arguments.hours * 3600
    collectors: dict[str, GzipCollector] = {}

    def collector_for(league: str) -> GzipCollector:
        collectors[league] = GzipCollector(RAW_ROOT / "raw" / league)
        return collectors[league]

    first_seasons = {code: load_league_pins(PATHS.league_source_pins, code).history_seasons[0] for code in LEAGUES}
    try:
        collect(collector_for, first_seasons, datetime.now(tz=UTC).date(), deadline)
    finally:
        for league, collector in collectors.items():
            append_captures(RAW_ROOT / "tables" / f"captures_{league}.csv", collector.captures)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
