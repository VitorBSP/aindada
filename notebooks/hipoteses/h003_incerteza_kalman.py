"""H003 — incerteza de força por clube com variância tipo Kalman (card #87). Código de PESQUISA.

Produção (`cmp-elo-ad-0.3.0`): ratings fixos na data de referência, sem incerteza extra
(`SimulationUncertainty(strength_sd=0)`). Variante: cada clube recebe uma força latente
`s_i ~ N(0, P_i)` fixa na temporada simulada, somada na escala log dos gols (como `strength_sd`, mas com
desvio próprio por clube). A variância segue uma recursão de Kalman de nível local:

- virada de temporada: `P ← P + q²` para quem continua; recém-chegado `P ← k_new · (q² + média dos P de fim de
  temporada da liga)`; o primeiro ano do histórico começa com `P = k_new · q²`;
- cada jogo disputado até a data de referência: `P ← 1 / (1/P + 1/r²)`.

`q = 0` e `r → 0` dão `P = 0`: a variante reproduz a produção (teste no notebook). A variância usa só a contagem
de jogos encerrados até a data de referência, nunca resultados futuros.
"""

from __future__ import annotations

import multiprocessing
from collections.abc import Iterable, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import RatingParams, SimulationUncertainty
from brasileirao.contracts import MatchStatus
from brasileirao.frame_values import as_int
from brasileirao.prediction.goals_model import GoalsModel
from brasileirao.prediction.metrics import binary_brier
from brasileirao.ratings.history import RatingEngine, season_clubs_from_fixtures
from brasileirao.simulation.engine import SeasonSimulator, SimulationResult, _sample_scores
from brasileirao.validation.backtest import (
    SeasonCheckpoint,
    _final_points,
    actual_final_order,
    compute_features,
    season_checkpoints,
    training_window,
)

FEATURE_SET = "elo_attack_defense"


@dataclass(frozen=True)
class KalmanVariance:
    q: float
    r: float
    newcomer_factor: float = 1.0

    @property
    def is_zero(self) -> bool:
        return self.q == 0.0


def club_variances(
    matches: pd.DataFrame, reference_date: date, season: int, config: KalmanVariance
) -> dict[str, float]:
    """Variância P de cada clube da temporada `season` na data de referência (só contagens de jogos encerrados)."""
    clubs_by_season = season_clubs_from_fixtures(matches)
    finished = matches[
        (matches["status"] == MatchStatus.FINISHED.value) & (matches["match_date"].dt.date <= reference_date)
    ]
    played: dict[tuple[int, str], int] = {}
    for column in ("home_id", "away_id"):
        for (season_number, club), count in finished.groupby(["season", column]).size().items():
            key = (int(str(season_number)), str(club))
            played[key] = played.get(key, 0) + int(count)
    if config.is_zero:
        return dict.fromkeys(clubs_by_season[season], 0.0)
    q2, information = config.q**2, 1.0 / config.r**2
    end_variance: dict[str, float] = {}
    current: dict[str, float] = {}
    previous_clubs: frozenset[str] = frozenset()
    for season_number in sorted(number for number in clubs_by_season if number <= season):
        clubs = clubs_by_season[season_number]
        league_mean = float(np.mean([end_variance[club] for club in previous_clubs])) if previous_clubs else 0.0
        start = {
            club: end_variance[club] + q2 if club in end_variance else config.newcomer_factor * (q2 + league_mean)
            for club in clubs
        }
        current = {
            club: 1.0 / (1.0 / start[club] + played.get((season_number, club), 0) * information) for club in clubs
        }
        if season_number < season:
            end_variance = {**{club: value for club, value in end_variance.items() if club not in clubs}, **current}
            previous_clubs = clubs
    return current


class ClubUncertaintySimulator(SeasonSimulator):
    """`SeasonSimulator.run` com força latente de desvio próprio por clube (mesmo gerador `(seed, 2)`)."""

    def run_with_club_sd(self, n_simulations: int, seed: int, club_sd: dict[str, float]) -> SimulationResult:
        sd = np.array([club_sd[club] for club in self.club_ids], dtype=np.float64)
        if not np.any(sd > 0):
            return self.run(n_simulations, seed, False, SimulationUncertainty())
        generator = np.random.default_rng(seed)
        latent_strength = sd[None, :] * np.random.default_rng((seed, 2)).standard_normal(
            (n_simulations, len(self.club_ids))
        )
        arrays = self._initial_arrays(n_simulations)
        n_remaining = len(self.remaining)
        simulated_home = np.zeros((n_simulations, n_remaining), dtype=np.int16)
        simulated_away = np.zeros((n_simulations, n_remaining), dtype=np.int16)
        home_all = np.array([self.club_index[club] for club in self.remaining["home_id"]], dtype=np.int64)
        away_all = np.array([self.club_index[club] for club in self.remaining["away_id"]], dtype=np.int64)
        batch_keys = self.remaining["match_date"].to_numpy()
        for batch_date in pd.unique(batch_keys):
            positions_in_batch = np.flatnonzero(batch_keys == batch_date)
            home_index, away_index = home_all[positions_in_batch], away_all[positions_in_batch]
            features = self._batch_features(arrays, home_index, away_index)
            shape = (n_simulations, len(positions_in_batch))
            home_rate, away_rate = self.goals_model.expected_goals(features)
            home_rate, away_rate = home_rate.reshape(shape), away_rate.reshape(shape)
            strength_gap = latent_strength[:, home_index] - latent_strength[:, away_index]
            home_rate, away_rate = home_rate * np.exp(strength_gap), away_rate * np.exp(-strength_gap)
            home_goals, away_goals = _sample_scores(
                home_rate,
                away_rate,
                self.goals_model.rho,
                self.goals_model.max_goals,
                self.goals_model.draw_inflation,
                generator,
                self.goals_model.goal_dispersion,
            )
            simulated_home[:, positions_in_batch] = home_goals
            simulated_away[:, positions_in_batch] = away_goals
        totals = self._final_totals(simulated_home, simulated_away, home_all, away_all)
        draw_lot = generator.random((n_simulations, len(self.club_ids)))
        final_order = self._rank_all(totals, simulated_home, simulated_away, home_all, away_all, draw_lot)
        positions = np.empty_like(final_order)
        rows = np.arange(n_simulations)[:, None]
        positions[rows, final_order] = np.arange(len(self.club_ids))[None, :]
        return SimulationResult(
            season=self.season,
            reference_date=self.reference_date,
            club_ids=self.club_ids,
            n_simulations=n_simulations,
            seed=seed,
            dynamic_ratings=False,
            observed_matches=self.observed,
            remaining_matches=self.remaining,
            observed_table=self.observed_table,
            final_order=final_order,
            positions=positions,
            points=totals["points"],
            wins=totals["wins"],
            goals_for=totals["goals_for"],
            goals_against=totals["goals_against"],
            simulated_home_goals=simulated_home,
            simulated_away_goals=simulated_away,
            uncertainty=SimulationUncertainty(),
        )


def states_at(
    matches: pd.DataFrame, params: RatingParams, checkpoints: Sequence[SeasonCheckpoint]
) -> dict[date, RatingEngine]:
    """Motor de ratings depois de todos os jogos encerrados até cada data (um único passe cronológico).

    Equivale a `build_state_as_of` para cada data: o lote por data usa o estado da véspera e o estado depois da
    data d só contém jogos com data <= d (sanidade no notebook).
    """
    wanted = sorted({checkpoint.reference_date for checkpoint in checkpoints})
    season_clubs = season_clubs_from_fixtures(matches)
    finished = matches[matches["status"] == MatchStatus.FINISHED.value].sort_values(["match_date", "match_id"])
    engine = RatingEngine(params)
    snapshots: dict[date, RatingEngine] = {}
    groups = list(finished.groupby(["season", "match_date"], sort=True))
    position = 0
    for reference in wanted:
        while position < len(groups) and pd.Timestamp(str(groups[position][0][1])).date() <= reference:
            (season, _), date_matches = groups[position]
            season_number = int(str(season))
            if engine.state.season != season_number:
                engine.start_season(season_number, season_clubs[season_number])
            engine.process_batch(
                [
                    (str(match.home_id), str(match.away_id), as_int(match.home_goals), as_int(match.away_goals))
                    for match in date_matches.itertuples(index=False)
                ]
            )
            position += 1
        snapshots[reference] = deepcopy(engine)
    return snapshots


@dataclass
class PreparedCheckpoint:
    checkpoint: SeasonCheckpoint
    simulator: ClubUncertaintySimulator
    actual_position: np.ndarray
    observed_points: np.ndarray


def prepare(
    matches: pd.DataFrame,
    params: RatingParams,
    rules_template: SeasonRules,
    seasons: Iterable[int],
    rounds: Iterable[int],
) -> list[PreparedCheckpoint]:
    checkpoints = season_checkpoints(matches, list(seasons), list(rounds))
    features = compute_features(matches, params)
    models = {
        season: GoalsModel.fit(training_window(features, season, 10, 2006), FEATURE_SET, goal_dispersion=True)
        for season in sorted({checkpoint.season for checkpoint in checkpoints})
    }
    engines = states_at(matches, params, checkpoints)
    season_clubs = season_clubs_from_fixtures(matches)
    prepared: list[PreparedCheckpoint] = []
    for checkpoint in checkpoints:
        engine = deepcopy(engines[checkpoint.reference_date])
        if engine.state.season != checkpoint.season:
            engine.start_season(checkpoint.season, season_clubs[checkpoint.season])
        rules = replace(rules_template, season=checkpoint.season)
        season_matches = matches[matches["season"] == checkpoint.season]
        simulator = ClubUncertaintySimulator(
            season_matches, checkpoint.reference_date, engine.state, models[checkpoint.season], params, rules
        )
        order = actual_final_order(season_matches, rules)
        points = _final_points(season_matches, rules)
        prepared.append(
            PreparedCheckpoint(
                checkpoint,
                simulator,
                np.array([order.index(club) for club in simulator.club_ids]),
                np.array([points[club] for club in simulator.club_ids]),
            )
        )
    return prepared


def score(result: SimulationResult, actual_position: np.ndarray, observed_points: np.ndarray) -> dict[str, float]:
    n_clubs = len(result.club_ids)
    positions = result.positions
    lower, upper = np.percentile(result.points, [5, 95], axis=0)
    position_probability = (positions == actual_position[None, :]).mean(axis=0)
    return {
        "coverage_90": float(np.mean((observed_points >= lower) & (observed_points <= upper))),
        "position_log_loss": float(-np.mean(np.log(np.clip(position_probability, 1e-4, 1.0)))),
        "title_brier": binary_brier((positions == 0).mean(axis=0), (actual_position == 0).astype(float)),
        "top4_brier": binary_brier((positions < 4).mean(axis=0), (actual_position < 4).astype(float)),
        "relegation_brier": binary_brier(
            (positions >= n_clubs - 4).mean(axis=0), (actual_position >= n_clubs - 4).astype(float)
        ),
        "points_mae": float(np.mean(np.abs(result.points.mean(axis=0) - observed_points))),
        "interval_width": float(np.mean(upper - lower)),
    }


def evaluate_checkpoint(
    item: PreparedCheckpoint,
    matches: pd.DataFrame,
    configs: Sequence[KalmanVariance],
    n_simulations: int,
    seed: int,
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
                "q": config.q,
                "r": config.r,
                "newcomer_factor": config.newcomer_factor,
                "mean_sd": float(np.mean(list(club_sd.values()))),
                **score(result, item.actual_position, item.observed_points),
            }
        )
    return records


_WORKER: dict[str, Any] = {}


def _init_worker(prepared: list[PreparedCheckpoint], matches: pd.DataFrame) -> None:
    _WORKER["prepared"], _WORKER["matches"] = prepared, matches


def _run_one(task: tuple[int, tuple[KalmanVariance, ...], int, int]) -> list[dict[str, Any]]:
    index, configs, n_simulations, seed = task
    return evaluate_checkpoint(_WORKER["prepared"][index], _WORKER["matches"], configs, n_simulations, seed)


def evaluate_all(
    prepared: list[PreparedCheckpoint],
    matches: pd.DataFrame,
    configs: Sequence[KalmanVariance],
    n_simulations: int,
    seed: int,
    workers: int = 4,
) -> pd.DataFrame:
    """Avalia todas as configurações em todos os checkpoints (processos com fork; mesma semente em todos)."""
    tasks = [(index, tuple(configs), n_simulations, seed) for index in range(len(prepared))]
    context = multiprocessing.get_context("fork")
    with context.Pool(workers, initializer=_init_worker, initargs=(prepared, matches)) as pool:
        chunks = pool.map(_run_one, tasks, chunksize=1)
    return pd.DataFrame([record for chunk in chunks for record in chunk])
