"""H003b — refino do H003 (card #87): ruído de entressafra separado do ruído durante a temporada. PESQUISA.

Recursão de Kalman de nível local para a variância `P_i` da força latente de cada clube (escala log dos gols):

- virada de temporada: `P ← P + s_off²` para quem continua; recém-chegado `P ← s_off² + média dos P de fim de
  temporada da liga anterior`; o primeiro ano do histórico começa com `P = s_off²`;
- cada jogo encerrado até a data de referência: atualização `P ← P·r² / (P + r²)` (informação do jogo) seguida de
  `P ← P + q_round²` (a força real também muda durante a temporada).

Com `q_round = 0` é exatamente o H003 (`q = s_off`, k = 1); com `s_off = 0` e `q_round = 0`, `P = 0` e a simulação é
a de produção. Só a contagem de jogos encerrados até a data entra na recursão, nunca resultados.
"""

from __future__ import annotations

import multiprocessing
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from h003_incerteza_kalman import PreparedCheckpoint, score

from brasileirao.contracts import MatchStatus
from brasileirao.ratings.history import season_clubs_from_fixtures


@dataclass(frozen=True)
class KalmanRefined:
    s_off: float
    r: float
    q_round: float

    @property
    def is_zero(self) -> bool:
        return self.s_off == 0.0 and self.q_round == 0.0


def _after_matches(variance: float, n_matches: int, r2: float, q2: float) -> float:
    for _ in range(n_matches):
        variance = variance * r2 / (variance + r2) + q2
    return variance


def played_counts(matches: pd.DataFrame, reference_date: date) -> dict[tuple[int, str], int]:
    finished = matches[
        (matches["status"] == MatchStatus.FINISHED.value) & (matches["match_date"].dt.date <= reference_date)
    ]
    played: dict[tuple[int, str], int] = {}
    for column in ("home_id", "away_id"):
        for (season_number, club), count in finished.groupby(["season", column]).size().items():
            key = (int(str(season_number)), str(club))
            played[key] = played.get(key, 0) + int(count)
    return played


def club_variances(matches: pd.DataFrame, reference_date: date, season: int, config: KalmanRefined) -> dict[str, float]:
    clubs_by_season = season_clubs_from_fixtures(matches)
    if config.is_zero:
        return dict.fromkeys(clubs_by_season[season], 0.0)
    played = played_counts(matches, reference_date)
    s2, r2, q2 = config.s_off**2, config.r**2, config.q_round**2
    end_variance: dict[str, float] = {}
    previous_clubs: frozenset[str] = frozenset()
    current: dict[str, float] = {}
    for season_number in sorted(number for number in clubs_by_season if number <= season):
        clubs = clubs_by_season[season_number]
        league_mean = float(np.mean([end_variance[club] for club in previous_clubs])) if previous_clubs else 0.0
        current = {}
        for club in clubs:
            start = end_variance[club] + s2 if club in end_variance else s2 + league_mean
            current[club] = _after_matches(start, played.get((season_number, club), 0), r2, q2)
        if season_number < season:
            end_variance = {**{club: value for club, value in end_variance.items() if club not in clubs}, **current}
            previous_clubs = clubs
    return current


def evaluate_checkpoint(
    item: PreparedCheckpoint, matches: pd.DataFrame, configs: Sequence[KalmanRefined], n_simulations: int, seed: int
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    checkpoint = item.checkpoint
    for config in configs:
        variances = club_variances(matches, checkpoint.reference_date, checkpoint.season, config)
        club_sd = {club: float(np.sqrt(variances[club])) for club in item.simulator.club_ids}
        result = item.simulator.run_with_club_sd(n_simulations, seed, club_sd)
        records.append(
            {
                "season": checkpoint.season,
                "round": checkpoint.round_number,
                "s_off": config.s_off,
                "r": config.r,
                "q_round": config.q_round,
                "mean_sd": float(np.mean(list(club_sd.values()))),
                **score(result, item.actual_position, item.observed_points),
            }
        )
    return records


_WORKER: dict[str, Any] = {}


def _init_worker(prepared: list[PreparedCheckpoint], matches: pd.DataFrame) -> None:
    _WORKER["prepared"], _WORKER["matches"] = prepared, matches


def _run_one(task: tuple[int, tuple[KalmanRefined, ...], int, int]) -> list[dict[str, Any]]:
    index, configs, n_simulations, seed = task
    return evaluate_checkpoint(_WORKER["prepared"][index], _WORKER["matches"], configs, n_simulations, seed)


def evaluate_all(
    prepared: list[PreparedCheckpoint],
    matches: pd.DataFrame,
    configs: Sequence[KalmanRefined],
    n_simulations: int,
    seed: int,
    workers: int = 4,
) -> pd.DataFrame:
    tasks = [(index, tuple(configs), n_simulations, seed) for index in range(len(prepared))]
    context = multiprocessing.get_context("fork")
    with context.Pool(workers, initializer=_init_worker, initargs=(prepared, matches)) as pool:
        chunks = pool.map(_run_one, tasks, chunksize=1)
    return pd.DataFrame([record for chunk in chunks for record in chunk])
