"""Calendário histórico de copas pela ESPN (card #83, H006): só datas e fase, nunca placar.

Uso autorizado pelo dono em `docs/data-sources/catalog.md` (decisão de 2026-12-07: pesquisa e modelo interno);
termos da ESPN `[não lido]`. O JSON bruto fica em `data/raw/espn_cup_calendar/` (fora do Git, ADR-0007).

Uma linha por clube e jogo: `(club_id, kickoff_utc, competition, phase, knockout)`. O parser não lê placar,
vencedor, notas (que trazem o agregado) nem estatística: o insumo é o calendário público, conhecido antes da
rodada. Jogo adiado ou cancelado sai; o horário é o da última versão da fonte (ver limitações no H006).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.espn_shots import ESPN_SITE, Collector, resolve_club

CUP_LEAGUES = {
    "conmebol.libertadores": "libertadores",
    "conmebol.sudamericana": "sudamericana",
    "bra.copa_do_brazil": "copa_do_brasil",
}
LEAGUE_SLUG = "bra.1"
DROPPED_STATUSES = frozenset({"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_ABANDONED", "STATUS_FORFEIT"})
GROUP_PHASE_MARKER = "group"


def calendar_url(league: str, year: int) -> str:
    return f"{ESPN_SITE}/{league}/scoreboard?dates={year}&limit=1000"


def is_knockout(phase: str) -> bool:
    """Toda fase que não é de grupos é mata-mata (Copa do Brasil inteira; prévias e finais das continentais)."""
    return bool(phase) and GROUP_PHASE_MARKER not in phase


@dataclass(frozen=True)
class CupAppearance:
    event_id: str
    competition: str
    season: int | None
    phase: str
    knockout: bool
    kickoff_utc: str
    time_valid: bool | None
    espn_status: str
    espn_team_id: str
    espn_team_name: str
    club_id: str | None


@dataclass(frozen=True)
class LeagueMatch:
    """Jogo da Série A pela ESPN. Placar só para a análise descritiva do H006, nunca para as features."""

    event_id: str
    season: int | None
    kickoff_utc: str
    espn_status: str
    home_name: str
    away_name: str
    home_club_id: str | None
    away_club_id: str | None
    home_score: int | None
    away_score: int | None


def _score(value: Any) -> int | None:
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _season(event: Mapping[str, Any]) -> int | None:
    year = (event.get("season") or {}).get("year")
    return int(year) if isinstance(year, int) else None


def parse_cup_events(
    payload: Mapping[str, Any], competition: str, registry: ClubRegistry | None
) -> list[CupAppearance]:
    """Duas linhas por jogo (uma por clube). Não lê `score`, `winner`, `notes` nem `series`."""
    rows = []
    for event in payload.get("events") or []:
        status = str(((event.get("status") or {}).get("type") or {}).get("name", ""))
        if status in DROPPED_STATUSES:
            continue
        competition_data = (event.get("competitions") or [{}])[0]
        phase = str((event.get("season") or {}).get("slug", ""))
        time_valid = competition_data.get("timeValid")
        for competitor in competition_data.get("competitors") or []:
            team = competitor.get("team") or {}
            name = str(team.get("displayName", ""))
            rows.append(
                CupAppearance(
                    event_id=str(event["id"]),
                    competition=competition,
                    season=_season(event),
                    phase=phase,
                    knockout=is_knockout(phase),
                    kickoff_utc=str(event.get("date", "")),
                    time_valid=time_valid if isinstance(time_valid, bool) else None,
                    espn_status=status,
                    espn_team_id=str(team.get("id", "")),
                    espn_team_name=name,
                    club_id=resolve_club(registry, name),
                )
            )
    return rows


def parse_league_events(payload: Mapping[str, Any], registry: ClubRegistry | None) -> list[LeagueMatch]:
    rows = []
    for event in payload.get("events") or []:
        competition_data = (event.get("competitions") or [{}])[0]
        sides = {item.get("homeAway"): item for item in competition_data.get("competitors") or []}
        home, away = sides.get("home", {}), sides.get("away", {})
        home_name = str((home.get("team") or {}).get("displayName", ""))
        away_name = str((away.get("team") or {}).get("displayName", ""))
        status = str(((event.get("status") or {}).get("type") or {}).get("name", ""))
        finished = status in {"STATUS_FULL_TIME", "STATUS_FINAL"}
        rows.append(
            LeagueMatch(
                event_id=str(event["id"]),
                season=_season(event),
                kickoff_utc=str(event.get("date", "")),
                espn_status=status,
                home_name=home_name,
                away_name=away_name,
                home_club_id=resolve_club(registry, home_name),
                away_club_id=resolve_club(registry, away_name),
                home_score=_score(home.get("score")) if finished else None,
                away_score=_score(away.get("score")) if finished else None,
            )
        )
    return rows


def collect_cups(collector: Collector, years: Iterable[int], registry: ClubRegistry | None) -> list[CupAppearance]:
    """Calendário de cada copa por ano civil, deduplicado por (`event_id`, clube)."""
    seen: set[tuple[str, str]] = set()
    rows: list[CupAppearance] = []
    for year in years:
        for league, competition in CUP_LEAGUES.items():
            payload = collector.get_json(calendar_url(league, year), f"{league}_{year}")
            if payload is None:
                continue
            for row in parse_cup_events(payload, competition, registry):
                key = (row.event_id, row.espn_team_id)
                if key not in seen:
                    seen.add(key)
                    rows.append(row)
    return rows


def collect_league(collector: Collector, years: Iterable[int], registry: ClubRegistry | None) -> list[LeagueMatch]:
    seen: set[str] = set()
    rows: list[LeagueMatch] = []
    for year in years:
        payload = collector.get_json(calendar_url(LEAGUE_SLUG, year), f"{LEAGUE_SLUG}_{year}")
        if payload is None:
            continue
        for row in parse_league_events(payload, registry):
            if row.event_id not in seen:
                seen.add(row.event_id)
                rows.append(row)
    return rows
