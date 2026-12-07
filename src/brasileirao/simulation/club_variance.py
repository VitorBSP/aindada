"""Desvio da força latente de cada clube na data de referência (H003b, ADR-0021).

Só a **contagem** de jogos encerrados até a data de referência entra na recursão; nenhum resultado é usado.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from brasileirao.config import ClubStrengthVariance
from brasileirao.contracts import MatchStatus

KALMAN_MODEL_SUFFIX = "kalman-h003b"


def played_counts(matches_data: pd.DataFrame, reference_date: date) -> dict[tuple[int, str], int]:
    finished = matches_data[
        (matches_data["status"] == MatchStatus.FINISHED.value) & (matches_data["match_date"].dt.date <= reference_date)
    ]
    played: dict[tuple[int, str], int] = {}
    for column in ("home_id", "away_id"):
        for (season, club), count in finished.groupby(["season", column]).size().items():
            key = (int(str(season)), str(club))
            played[key] = played.get(key, 0) + int(count)
    return played


def _after_matches(variance: float, n_matches: int, r2: float, q2: float) -> float:
    for _ in range(n_matches):
        variance = variance * r2 / (variance + r2) + q2
    return variance


def club_strength_sd(
    matches_data: pd.DataFrame, reference_date: date, season: int, params: ClubStrengthVariance
) -> dict[str, float]:
    """`{club_id: √P}` para os clubes de `season`; vazio quando a variância não vale para a temporada."""
    if not params.applies_to(season):
        return {}
    clubs_by_season = {
        int(str(number)): frozenset(group["home_id"]) | frozenset(group["away_id"])
        for number, group in matches_data.groupby("season")
    }
    played = played_counts(matches_data, reference_date)
    s2, r2, q2 = params.s_off**2, params.r**2, params.q_round**2
    end_variance: dict[str, float] = {}
    previous_clubs: frozenset[str] = frozenset()
    current: dict[str, float] = {}
    for number in sorted(value for value in clubs_by_season if value <= season):
        clubs = clubs_by_season[number]
        league_mean = float(np.mean([end_variance[club] for club in previous_clubs])) if previous_clubs else 0.0
        current = {}
        for club in clubs:
            start = end_variance[club] + s2 if club in end_variance else s2 + league_mean
            current[club] = _after_matches(start, played.get((number, club), 0), r2, q2)
        if number < season:
            end_variance = {**{club: value for club, value in end_variance.items() if club not in clubs}, **current}
            previous_clubs = clubs
    return {club: float(np.sqrt(value)) for club, value in current.items()}
