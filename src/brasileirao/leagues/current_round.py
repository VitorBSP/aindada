"""Rodada atual de uma liga (`data/current-round.json`), a versão enxuta da aba da Série A (ADR-0009, Decisão 3).

Não calcula probabilidade: junta os jogos já encerrados (placar do silver até a data da edição), os que faltam (com as
probabilidades do `forecast.json`) e, como ponto de partida, o ponto do `history.json` anterior ao primeiro jogo da
rodada. A rodada mostrada é a menor já iniciada que ainda não terminou; senão, a última encerrada.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd

from brasileirao.config import ROUND_WINDOW_DAYS, STALE_RESULT_HOURS
from brasileirao.contracts import MatchStatus
from brasileirao.frame_values import as_int, is_missing, optional_int
from brasileirao.leagues.schema import (
    CURRENT_ROUND_SCHEMA_VERSION,
    CompetitionHistory,
    CurrentRoundBaseline,
    CurrentRoundInfo,
    CurrentRoundMatch,
    LeagueCurrentRound,
    LeagueForecast,
)

BRASILIA = ZoneInfo("America/Sao_Paulo")


def _optional_text(value: object) -> str | None:
    return None if is_missing(value) else str(value)


def season_matches(matches_data: pd.DataFrame, forecast: LeagueForecast) -> list[CurrentRoundMatch]:
    """Jogos da temporada da edição: encerrados até a data de referência (silver) e os que faltam (forecast)."""
    reference = date.fromisoformat(forecast.reference_date)
    season = matches_data[matches_data["season"] == forecast.season]
    finished = season[
        (season["status"] == MatchStatus.FINISHED.value)
        & (season["match_date"].dt.date <= reference)
        & season["round"].notna()
    ]
    matches = [
        CurrentRoundMatch(
            match_id=str(match.match_id),
            round=optional_int(match.round),
            match_date=match.match_date.date().isoformat(),
            kickoff_utc=_optional_text(getattr(match, "kickoff_utc", None)),
            status=MatchStatus.FINISHED.value,
            home_id=str(match.home_id),
            away_id=str(match.away_id),
            home_goals=as_int(match.home_goals),
            away_goals=as_int(match.away_goals),
        )
        for match in finished.itertuples()
    ]
    matches.extend(
        CurrentRoundMatch(
            match_id=match.match_id,
            round=match.round,
            match_date=match.match_date,
            kickoff_utc=match.kickoff_utc,
            status=match.status,
            home_id=match.home_id,
            away_id=match.away_id,
            p_home=match.p_home,
            p_draw=match.p_draw,
            p_away=match.p_away,
        )
        for match in forecast.remaining
        if match.status != MatchStatus.CANCELLED.value
    )
    return [match for match in matches if match.round is not None]


def _day(match: CurrentRoundMatch) -> date:
    return date.fromisoformat(match.match_date)


def _kickoff_moment(match: CurrentRoundMatch) -> datetime:
    """Início do jogo; sem horário confirmado, o fim do dia em Brasília (a hipótese mais tardia)."""
    if match.kickoff_utc:
        moment = datetime.fromisoformat(match.kickoff_utc)
        return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    return datetime.combine(_day(match) + timedelta(days=1), time(), tzinfo=BRASILIA)


def _resolved(match: CurrentRoundMatch, now: datetime) -> bool:
    """Encerrado, adiado, ou sem placar há mais de `STALE_RESULT_HOURS` horas (a fonte atrasou)."""
    if match.status in {MatchStatus.FINISHED.value, MatchStatus.POSTPONED.value}:
        return True
    return now - _kickoff_moment(match) > timedelta(hours=STALE_RESULT_HOURS)


def _windows(matches: list[CurrentRoundMatch]) -> dict[int, tuple[list[CurrentRoundMatch], list[CurrentRoundMatch]]]:
    by_round: dict[int, list[CurrentRoundMatch]] = {}
    for match in matches:
        if match.round is not None:
            by_round.setdefault(match.round, []).append(match)
    windows = {}
    for number, round_matches in by_round.items():
        days = sorted(_day(match) for match in round_matches)
        anchor = days[(len(days) - 1) // 2]
        inside = [match for match in round_matches if abs((_day(match) - anchor).days) <= ROUND_WINDOW_DAYS]
        inside_ids = {match.match_id for match in inside}
        windows[number] = (inside, [match for match in round_matches if match.match_id not in inside_ids])
    return windows


def _order(match: CurrentRoundMatch) -> tuple[str, int, str, str]:
    return match.match_date, 0 if match.kickoff_utc else 1, match.kickoff_utc or "", match.match_id


def _baseline(history: CompetitionHistory | None, starts_on: date) -> CurrentRoundBaseline | None:
    if history is None:
        return None
    earlier = [point for point in history.points if date.fromisoformat(point.reference_date) < starts_on]
    if not earlier:
        return None
    point = max(earlier, key=lambda item: item.reference_date)
    return CurrentRoundBaseline(
        reference_date=point.reference_date,
        n_simulations=point.n_simulations,
        reconstructed=point.reconstructed,
        zones={club: dict(team.zones) for club, team in point.teams.items()},
    )


def build_current_round(
    matches_data: pd.DataFrame,
    forecast: LeagueForecast,
    history: CompetitionHistory | None,
    now: datetime | None = None,
) -> LeagueCurrentRound:
    moment = now or datetime.now(tz=UTC)
    today = moment.astimezone(BRASILIA).date()
    windows = _windows(season_matches(matches_data, forecast))
    started = sorted(
        (number, inside, outside)
        for number, (inside, outside) in windows.items()
        if inside and min(_day(match) for match in inside) <= max(today, date.fromisoformat(forecast.reference_date))
    )
    chosen: tuple[int, list[CurrentRoundMatch], list[CurrentRoundMatch], Literal["in_progress", "finished"]] | None = (
        None
    )
    for number, inside, outside in started:
        if not all(_resolved(match, moment) for match in inside):
            chosen = (number, inside, outside, "in_progress")
            break
    if chosen is None and started:
        number, inside, outside = started[-1]
        chosen = (number, inside, outside, "finished")
    info = None
    if chosen is not None:
        number, inside, outside, state = chosen
        delayed = [
            match
            for other, (_, other_outside) in windows.items()
            if other != number
            for match in other_outside
            if min(map(_day, inside)) <= _day(match) <= max(map(_day, inside)) + timedelta(days=0)
        ]
        listed = sorted([*inside, *delayed], key=_order)
        rescheduled = sorted(outside, key=_order)
        starts_on = min(_day(match) for match in inside)
        info = CurrentRoundInfo(
            round_number=number,
            state=state,
            starts_on=starts_on.isoformat(),
            ends_on=max(_day(match) for match in inside).isoformat(),
            match_ids=[match.match_id for match in listed],
            rescheduled_match_ids=[match.match_id for match in rescheduled],
            matches=[*listed, *rescheduled],
            baseline=_baseline(history, starts_on),
        )
    return LeagueCurrentRound(
        schema_version=CURRENT_ROUND_SCHEMA_VERSION,
        competition=forecast.competition,
        season=forecast.season,
        updated_at=forecast.generated_at,
        reference_date=forecast.reference_date,
        model_version=forecast.model_version,
        data_version=forecast.data_version,
        round=info,
    )
