"""Atribuição do movimento das zonas a cada jogo (a versão das ligas da `match_impacts` da Série A).

Para cada jogo disputado entre dois pontos do histórico, mede nas simulações do ponto anterior, em que o jogo ainda
estava em aberto, P(zona | resultado real) − P(zona) de cada clube. Lê o resultado já simulado: não roda nada novo.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Literal

import numpy as np
import pandas as pd

from brasileirao.frame_values import as_int, optional_int
from brasileirao.leagues.rules import Zone
from brasileirao.leagues.schema import HistoryMatchImpact
from brasileirao.simulation.engine import SimulationResult

MIN_IMPACT = 0.005
OUTCOMES: tuple[Literal["home"], Literal["draw"], Literal["away"]] = ("home", "draw", "away")


def played_between(season_matches: pd.DataFrame, after: date, until: date, finished: str) -> pd.DataFrame:
    days = season_matches["match_date"].dt.date
    window = (season_matches["status"] == finished) & (days > after) & (days <= until)
    played: pd.DataFrame = season_matches.loc[window].sort_values(["match_date", "match_id"])
    return played


def zone_match_impacts(
    result: SimulationResult, zones: Sequence[Zone], played_matches: pd.DataFrame
) -> list[HistoryMatchImpact]:
    indicators = {
        zone.zone_id: (result.positions >= zone.first - 1) & (result.positions <= zone.last - 1) for zone in zones
    }
    baseline = {zone_id: values.mean(axis=0) for zone_id, values in indicators.items()}
    column_of = {str(match_id): column for column, match_id in enumerate(result.remaining_matches["match_id"])}
    impacts: list[HistoryMatchImpact] = []
    for match in played_matches.itertuples(index=False):
        column = column_of.get(str(match.match_id))
        if column is None:
            continue
        home_goals, away_goals = as_int(match.home_goals), as_int(match.away_goals)
        actual = 0 if home_goals > away_goals else (1 if home_goals == away_goals else 2)
        simulated_home = result.simulated_home_goals[:, column]
        simulated_away = result.simulated_away_goals[:, column]
        same_outcome = (
            np.where(simulated_home > simulated_away, 0, np.where(simulated_home == simulated_away, 1, 2)) == actual
        )
        if not same_outcome.any():
            continue
        per_club: dict[str, dict[str, float]] = {}
        for club_index, club_id in enumerate(result.club_ids):
            values = {
                zone_id: round(float(indicator[same_outcome, club_index].mean() - baseline[zone_id][club_index]), 4)
                for zone_id, indicator in indicators.items()
            }
            kept = {zone_id: value for zone_id, value in values.items() if abs(value) >= MIN_IMPACT}
            if kept:
                per_club[club_id] = kept
        impacts.append(
            HistoryMatchImpact(
                match_id=str(match.match_id),
                round=optional_int(match.round),
                home_id=str(match.home_id),
                away_id=str(match.away_id),
                home_goals=home_goals,
                away_goals=away_goals,
                outcome=OUTCOMES[actual],
                outcome_probability=round(float(same_outcome.mean()), 4),
                impacts=per_club,
            )
        )
    return impacts
