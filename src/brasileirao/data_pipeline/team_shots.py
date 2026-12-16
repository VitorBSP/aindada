"""Tabela `team_shots`: SOG e SHOT por jogo do gold, pela soma de atletas do `summary` da ESPN (ADR-0022).

Uso autorizado pelo dono (2026-12-07) só para pesquisa e cálculo interno do modelo, sem redistribuição dos dados
brutos (`docs/data-sources/catalog.md`); termos da ESPN `[não lido]`. O bruto fica em `data/raw/espn_shots/` (fora
do Git). Leitura ausente é nulo, nunca 0.

Casamento ESPN × gold como no H005: mesmo mandante e visitante, data (Brasília) mais próxima até `max_days` dias;
evento ou jogo ambíguo fica de fora.

Ligas europeias (`league="eng.1"` ou `"esp.1"`): mesmo formato, com o fuso da liga para a data do jogo e os arquivos
dos dois anos civis de cada temporada. Nada aqui liga o SOG ao modelo das ligas.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from brasileirao.contracts import LicenseStatus, MatchStatus
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.espn_shots import ESPN_SITE, LEAGUE, raw_dir_for, resolve_club

ESPN_SHOTS_DIR = raw_dir_for(LEAGUE)
SERIE_A_TIMEZONE = "America/Sao_Paulo"
SOURCE_NAME = "espn_summary_athlete_shots"
LINK_COLUMNS = ["match_id", "event_id", "shots_home", "shots_away", "sog_home", "sog_away"]
LICENSE_NOTE = (
    "ESPN summary (SHOT/SOG por atleta): uso autorizado pelo dono em 2026-12-07 só para pesquisa e cálculo interno "
    "do modelo; sem redistribuição dos dados brutos; termos da ESPN [não lido]"
)


@dataclass(frozen=True)
class TeamShotData:
    """Leituras casadas com o gold e a proveniência dos arquivos usados."""

    linked: pd.DataFrame
    files: list[dict[str, str]] = field(default_factory=list)
    retrieved_at: str | None = None
    unmatched_events: int = 0
    ambiguous_events: int = 0
    league: str = LEAGUE

    @property
    def available(self) -> bool:
        return bool(len(self.linked)) and bool(self.linked[["sog_home", "sog_away"]].notna().all(axis=1).any())

    def source_entry(self, seasons: Iterable[int]) -> dict[str, Any]:
        return {
            "source_name": SOURCE_NAME,
            "url": f"{ESPN_SITE}/{self.league}/summary",
            "license_status": LicenseStatus.RESEARCH_ONLY_UNVERIFIED.value,
            "allowed_uses": ["research", "internal_model_calculation"],
            "redistribution": False,
            "note": LICENSE_NOTE,
            "retrieved_at": self.retrieved_at,
            "seasons": sorted(seasons),
            "files": self.files,
            "linked_matches": len(self.linked),
            "unmatched_events": self.unmatched_events,
            "ambiguous_events": self.ambiguous_events,
        }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_espn_team_shots(
    root: Path,
    years: Iterable[int],
    registry: ClubRegistry | None,
    league: str = LEAGUE,
    timezone: str = SERIE_A_TIMEZONE,
) -> pd.DataFrame:
    """Uma linha por evento da ESPN com clubes e finalizações (soma de atletas) dos dois lados."""
    frames = []
    for year in years:
        events_path, shots_path = root / f"events_{year}.csv", root / f"team_shots_{year}.csv"
        if not (shots_path.exists() and events_path.exists()):
            continue
        events = pd.read_csv(events_path, dtype={"event_id": str})
        shots = pd.read_csv(shots_path, dtype={"event_id": str, "club_id": str})
        missing = shots["club_id"].isna()
        shots.loc[missing, "club_id"] = [
            resolve_club(registry, str(name), league) for name in shots.loc[missing, "espn_team_name"]
        ]
        columns = ["club_id", "athlete_shots", "athlete_shots_on_target"]
        home = shots[shots["side"] == "home"].set_index("event_id")[columns]
        away = shots[shots["side"] == "away"].set_index("event_id")[columns]
        joined = home.join(away, lsuffix="_home", rsuffix="_away", how="inner")
        frames.append(joined.join(events.set_index("event_id")[["kickoff_utc"]], how="left").reset_index())
    if not frames:
        return pd.DataFrame(columns=["event_id", "club_id_home", "club_id_away", "kickoff_date", *LINK_COLUMNS[2:]])
    espn = pd.concat(frames, ignore_index=True)
    espn["kickoff_date"] = (
        pd.to_datetime(espn["kickoff_utc"], utc=True).dt.tz_convert(timezone).dt.tz_localize(None)
    ).dt.normalize()
    return espn.rename(
        columns={
            "athlete_shots_home": "shots_home",
            "athlete_shots_away": "shots_away",
            "athlete_shots_on_target_home": "sog_home",
            "athlete_shots_on_target_away": "sog_away",
        }
    )


def link_to_gold(espn: pd.DataFrame, matches_data: pd.DataFrame, max_days: int = 30) -> tuple[pd.DataFrame, int, int]:
    """(leituras por `match_id`, eventos sem par, eventos ambíguos)."""
    finished = matches_data[matches_data["status"] == MatchStatus.FINISHED.value][
        ["match_id", "home_id", "away_id", "match_date"]
    ]
    candidates = espn.dropna(subset=["club_id_home", "club_id_away"]).merge(
        finished, left_on=["club_id_home", "club_id_away"], right_on=["home_id", "away_id"], how="inner"
    )
    candidates["gap"] = (candidates["match_date"] - candidates["kickoff_date"]).dt.days.abs()
    candidates = candidates[candidates["gap"] <= max_days].sort_values(["event_id", "gap"])
    best = candidates.drop_duplicates("event_id")
    ambiguous = int(best["match_id"].duplicated(keep=False).sum())
    best = best.drop_duplicates("match_id", keep=False)
    unmatched = int(espn["event_id"].nunique() - best["event_id"].nunique())
    linked = best[LINK_COLUMNS].reset_index(drop=True)
    for column in LINK_COLUMNS[2:]:
        linked[column] = pd.to_numeric(linked[column], errors="coerce").astype("float64")
    return linked, unmatched, ambiguous


def calendar_years(seasons: Iterable[int], league: str = LEAGUE) -> list[int]:
    """Anos civis dos arquivos da ESPN: a temporada na Série A; o ano de início e o seguinte nas ligas europeias."""
    span = 1 if league == LEAGUE else 2
    return sorted({int(season) + offset for season in seasons for offset in range(span)})


def load_team_shot_data(
    matches_data: pd.DataFrame,
    registry: ClubRegistry | None,
    root: Path = ESPN_SHOTS_DIR,
    league: str = LEAGUE,
    timezone: str = SERIE_A_TIMEZONE,
) -> TeamShotData:
    """Leituras de todas as temporadas do gold presentes em `root`; vazio (sem erro) se não houver arquivos."""
    years = calendar_years(matches_data["season"].unique(), league)
    espn = load_espn_team_shots(root, years, registry, league, timezone)
    linked, unmatched, ambiguous = link_to_gold(espn, matches_data)
    files: list[dict[str, str]] = []
    captured: list[str] = []
    for year in years:
        for kind in ("events", "team_shots", "captures"):
            path = root / f"{kind}_{year}.csv"
            if path.exists():
                files.append({"file": path.name, "sha256": _sha256(path)})
        captures_path = root / f"captures_{year}.csv"
        if captures_path.exists():
            captures = pd.read_csv(captures_path)
            captured += [str(value) for value in captures.loc[captures["http_status"] == 200, "requested_at_utc"]]
    retrieved_at = max(captured).replace("Z", "+00:00") if captured else None
    return TeamShotData(linked, files, retrieved_at, unmatched, ambiguous, league)
