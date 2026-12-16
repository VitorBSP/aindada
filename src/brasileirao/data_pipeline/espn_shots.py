"""Finalizações (SHOT) e finalizações no alvo (SOG) por time no `summary` da ESPN (card #93, pesquisa local).

Termos da ESPN `[não lido]` e catálogo com uso restrito ao placar ao vivo: este coletor é só pesquisa local.
O JSON bruto e a tabela por jogo ficam em `data/raw/espn_shots/` (fora do Git, ADR-0007); no repositório
entram apenas agregados (notebook H004).

Duas leituras independentes por time, para auditoria:
- `team_*`: `boxscore.teams[].statistics` (`totalShots`, `shotsOnTarget`);
- `athlete_*`: soma de `rosters[].roster[].stats` com abreviação `SHOT` e `SOG`.

Ligas: o padrão é a Série A (`bra.1`). A Premier League (`eng.1`) e a LaLiga (`esp.1`) usam as mesmas funções
com `league=`; o calendário da ESPN é por ano civil (`dates=<ano>`), então uma temporada europeia ocupa dois anos.
Cada liga grava em seu próprio diretório (`raw_dir_for`). Nada aqui está ligado a workflow.

Ausente é nulo, nunca 0: estatística que não veio, valor não numérico ou time sem elenco ficam `None`.
A ESPN também grava 0 no total do time quando falta o boxscore do jogo (H004: em 2022–2025, todo
`totalShots = 0` veio com finalizações na soma dos atletas). Total 0 contradito por soma de atletas > 0
vira `None`, com `team_zero_contradicted = True`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry, UnknownClubError

ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
LEAGUE = "bra.1"
EUROPEAN_LEAGUES = {"premier-league": "eng.1", "la-liga": "esp.1"}
TIMEOUT_SECONDS = 30
REQUEST_SPACING_SECONDS = 1.2
FINISHED_STATUSES = frozenset({"STATUS_FULL_TIME", "STATUS_FINAL", "STATUS_FINAL_AET", "STATUS_FINAL_PEN"})
TEAM_SHOTS, TEAM_SHOTS_ON_TARGET = "totalShots", "shotsOnTarget"
ATHLETE_SHOTS, ATHLETE_SHOTS_ON_TARGET = "SHOT", "SOG"
ATHLETE_GOALS, ATHLETE_OWN_GOALS = "G", "OG"


@dataclass(frozen=True)
class EspnEvent:
    event_id: str
    kickoff_utc: str
    status: str
    home_name: str
    away_name: str

    @property
    def finished(self) -> bool:
        return self.status in FINISHED_STATUSES


@dataclass(frozen=True)
class TeamShots:
    event_id: str
    side: str
    espn_team_name: str
    club_id: str | None
    team_shots: int | None
    team_shots_on_target: int | None
    athlete_shots: int | None
    athlete_shots_on_target: int | None
    team_zero_contradicted: bool = False
    score: int | None = None
    athlete_goals: int | None = None
    athlete_own_goals: int | None = None


@dataclass(frozen=True)
class Capture:
    url: str
    requested_at_utc: str
    http_status: int
    raw_sha256: str | None
    raw_path: str | None


def season_url(season: int, league: str = LEAGUE) -> str:
    return f"{ESPN_SITE}/{league}/scoreboard?dates={season}&limit=500"


def summary_url(event_id: str, league: str = LEAGUE) -> str:
    return f"{ESPN_SITE}/{league}/summary?event={event_id}"


def parse_season_events(payload: Mapping[str, Any]) -> list[EspnEvent]:
    events = []
    for event in payload.get("events", []):
        competition = event["competitions"][0]
        sides = {item.get("homeAway"): item for item in competition.get("competitors", [])}
        events.append(
            EspnEvent(
                event_id=str(event["id"]),
                kickoff_utc=str(event.get("date", "")),
                status=str(event.get("status", {}).get("type", {}).get("name", "")),
                home_name=str(sides.get("home", {}).get("team", {}).get("displayName", "")),
                away_name=str(sides.get("away", {}).get("team", {}).get("displayName", "")),
            )
        )
    return events


def _count(value: Any) -> int | None:
    """Contagem inteira não negativa, ou `None`. Nunca transforma ausência em 0."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    if number < 0 or number != int(number):
        return None
    return int(number)


def _team_statistic(team: Mapping[str, Any], name: str) -> int | None:
    for statistic in team.get("statistics") or []:
        if statistic.get("name") == name:
            return _count(statistic.get("displayValue", statistic.get("value")))
    return None


def _athlete_sum(roster: Mapping[str, Any] | None, abbreviation: str) -> int | None:
    """Soma por atleta; `None` se nenhum atleta traz a estatística (sem elenco não é zero finalização)."""
    if not roster:
        return None
    values = [
        _count(statistic.get("value"))
        for athlete in roster.get("roster") or []
        for statistic in athlete.get("stats") or []
        if statistic.get("abbreviation") == abbreviation
    ]
    present = [value for value in values if value is not None]
    return sum(present) if present else None


# Nomes da ESPN fora dos aliases de `data/reference/clubs.csv` (H004, H004b e H006, conferidos à mão contra o cadastro;
# os três do H006 vêm da Copa do Brasil de 2013).
# "Athletico Paranaense" só aparece no `summary`; o scoreboard escreve "Athletico-PR".
ESPN_ALIASES = {
    "América (MG)": "america-mg",
    "América Mineiro": "america-mg",
    "Athletico Paranaense": "athletico-pr",
    "Atlético Goianiense": "atletico-go",
    "Gremio Barueri": "gremio-barueri",
    "Guarani SP": "guarani",
}


# Nomes da ESPN fora de `data/reference/clubs_la_liga.csv` e `clubs_premier_league.csv` (H013a, conferidos à mão).
# "Deportivo" é o Deportivo La Coruña: o Alavés tem nome próprio na ESPN e as temporadas batem com o silver.
LEAGUE_ESPN_ALIASES: dict[str, dict[str, str]] = {
    LEAGUE: ESPN_ALIASES,
    "eng.1": {},
    "esp.1": {
        "Celta Vigo": "celta",
        "Deportivo": "deportivo-la-coruna",
        "Racing Santander": "racing-santander",
    },
}


def raw_dir_for(league: str = LEAGUE) -> Path:
    """Diretório do bruto e das tabelas por liga; o da Série A é o de sempre (`data/raw/espn_shots`)."""
    return PATHS.raw / "espn_shots" if league == LEAGUE else PATHS.raw / f"espn_shots_{league}"


def resolve_club(registry: ClubRegistry | None, espn_name: str, league: str = LEAGUE) -> str | None:
    """`club_id` pelo cadastro e, se faltar, pelo alias da ESPN da liga; alias sem clube no cadastro não vale."""
    if registry is None or not espn_name:
        return None
    try:
        return registry.resolve(espn_name)
    except (UnknownClubError, KeyError):
        alias = LEAGUE_ESPN_ALIASES.get(league, {}).get(espn_name)
        return alias if alias in registry.clubs else None


def _zero_contradicted(team_value: int | None, athlete_sum: int | None) -> bool:
    return team_value == 0 and athlete_sum is not None and athlete_sum > 0


def parse_team_shots(
    summary: Mapping[str, Any], event_id: str, registry: ClubRegistry | None, league: str = LEAGUE
) -> list[TeamShots]:
    teams = (summary.get("boxscore") or {}).get("teams") or []
    rosters = {roster.get("homeAway"): roster for roster in summary.get("rosters") or []}
    header = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    scores = {item.get("homeAway"): _count(item.get("score")) for item in header.get("competitors") or []}
    rows = []
    for team in teams:
        side = str(team.get("homeAway", ""))
        name = str((team.get("team") or {}).get("displayName", ""))
        roster = rosters.get(side)
        team_shots = _team_statistic(team, TEAM_SHOTS)
        team_on_target = _team_statistic(team, TEAM_SHOTS_ON_TARGET)
        athlete_shots = _athlete_sum(roster, ATHLETE_SHOTS)
        athlete_on_target = _athlete_sum(roster, ATHLETE_SHOTS_ON_TARGET)
        shots_contradicted = _zero_contradicted(team_shots, athlete_shots)
        on_target_contradicted = _zero_contradicted(team_on_target, athlete_on_target)
        rows.append(
            TeamShots(
                event_id=event_id,
                side=side,
                espn_team_name=name,
                club_id=resolve_club(registry, name, league),
                team_shots=None if shots_contradicted else team_shots,
                team_shots_on_target=None if on_target_contradicted else team_on_target,
                athlete_shots=athlete_shots,
                athlete_shots_on_target=athlete_on_target,
                team_zero_contradicted=shots_contradicted or on_target_contradicted,
                score=scores.get(side),
                athlete_goals=_athlete_sum(roster, ATHLETE_GOALS),
                athlete_own_goals=_athlete_sum(roster, ATHLETE_OWN_GOALS),
            )
        )
    return rows


Fetcher = Callable[[str], tuple[int, bytes]]


def urllib_fetch(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "aindada-research"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


@dataclass
class Collector:
    """Uma requisição por URL, espaçadas, sem nova tentativa em recusa (AGENTS.md). Bruto gravado com hash."""

    raw_dir: Path
    fetch: Fetcher = urllib_fetch
    spacing_seconds: float = REQUEST_SPACING_SECONDS
    sleep: Callable[[float], None] = time.sleep

    def __post_init__(self) -> None:
        self.captures: list[Capture] = []
        self._requested = False

    def get_json(self, url: str, name: str) -> Any | None:
        cached = self.raw_dir / f"{name}.json"
        if cached.exists():
            raw = cached.read_bytes()
            self.captures.append(Capture(url, "cache", 200, hashlib.sha256(raw).hexdigest(), str(cached)))
            return json.loads(raw)
        if self._requested:
            self.sleep(self.spacing_seconds)
        requested_at = datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        status, raw = self.fetch(url)
        if status in {408, 429} or status >= 500:
            self.sleep(self.spacing_seconds * 5)
            status, raw = self.fetch(url)
        self._requested = True
        if status != 200 or not raw:
            self.captures.append(Capture(url, requested_at, status, None, None))
            return None
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(raw)
        self.captures.append(Capture(url, requested_at, status, hashlib.sha256(raw).hexdigest(), str(cached)))
        return json.loads(raw)


def collect_season(
    collector: Collector,
    season: int,
    registry: ClubRegistry | None,
    event_ids: Iterable[str] | None = None,
    league: str = LEAGUE,
) -> tuple[list[EspnEvent], list[TeamShots]]:
    """Calendário do ano e finalizações dos jogos encerrados (ou só de `event_ids`, para amostra)."""
    payload = collector.get_json(season_url(season, league), f"season_{season}")
    if payload is None:
        return [], []
    events = parse_season_events(payload)
    wanted = set(event_ids) if event_ids is not None else None
    rows: list[TeamShots] = []
    for event in events:
        if not event.finished or (wanted is not None and event.event_id not in wanted):
            continue
        summary = collector.get_json(summary_url(event.event_id, league), f"summary_{event.event_id}")
        if summary is not None:
            rows.extend(parse_team_shots(summary, event.event_id, registry, league))
    return events, rows


def rows_as_dicts(rows: Iterable[TeamShots | EspnEvent | Capture]) -> list[dict[str, Any]]:
    return [asdict(row) for row in rows]


def write_season_tables(
    root: Path, year: int, events: Iterable[EspnEvent], rows: Iterable[TeamShots], captures: Iterable[Capture]
) -> None:
    """`events_<ano>.csv`, `team_shots_<ano>.csv` e `captures_<ano>.csv`, no formato lido por `team_shots`."""
    root.mkdir(parents=True, exist_ok=True)
    tables: tuple[tuple[str, type, Iterable[Any]], ...] = (
        ("events", EspnEvent, events),
        ("team_shots", TeamShots, rows),
        ("captures", Capture, captures),
    )
    for kind, row_type, items in tables:
        with (root / f"{kind}_{year}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=[field.name for field in fields(row_type)])
            writer.writeheader()
            writer.writerows(asdict(item) for item in items)
