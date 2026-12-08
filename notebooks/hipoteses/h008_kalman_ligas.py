"""H008 — Kalman do H003b em outras ligas e com ratings dinâmicos (card #87). Código de PESQUISA.

Frente 1: variância por clube (`club_strength_sd` de produção, ADR-0021) na Premier League, LaLiga e Série B,
contra a configuração atual de cada liga (força latente global fixa ou nenhuma).
Frente 2: Série A com a variância do H003b e ratings dinâmicos na simulação, contra o H003b com ratings fixos.

Tudo usa o simulador de produção (`SeasonSimulator.run`, com `club_strength_sd`) e as mesmas métricas do backtest
(`h003_incerteza_kalman.score`). A variância usa só a contagem de jogos encerrados até a data de referência.
"""

from __future__ import annotations

import multiprocessing
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from h003_incerteza_kalman import PreparedCheckpoint, score

from brasileirao.config import PATHS, ClubStrengthVariance, RatingParams, SimulationUncertainty
from brasileirao.data_pipeline.clubs import load_club_registry
from brasileirao.leagues.ingest import MATCH_COLUMNS, LeaguePins, history_records, openfootball_file
from brasileirao.leagues.sources import parse_openfootball
from brasileirao.simulation.club_variance import club_strength_sd
from brasileirao.simulation.engine import SeasonSimulator
from brasileirao.validation.backtest import (
    _final_points,
    actual_final_order,
    prepare_checkpoints,
)

H003B = ClubStrengthVariance(s_off=0.08, r=0.5, q_round=0.01)


@dataclass(frozen=True)
class Variant:
    """Uma configuração de simulação: ratings dinâmicos, força latente global e variância por clube."""

    name: str
    dynamic: bool = False
    strength_sd: float = 0.0
    club_variance: ClubStrengthVariance = field(default_factory=ClubStrengthVariance)


def league_history(pins: LeaguePins) -> pd.DataFrame:
    """Histórico openfootball fixado (commit e SHA-256 dos pins) com o mesmo código de produção (`history_records`)."""
    directory = (
        PATHS.league_data(pins.code)
        / "raw"
        / "openfootball"
        / f"{pins.openfootball_repo}-{pins.openfootball_commit[:12]}"
    )
    registry = load_club_registry(PATHS.reference / pins.clubs_file)
    records: list[dict[str, object]] = []
    for season in pins.history_seasons:
        text = (directory / openfootball_file(season, pins.openfootball_path)).read_text(encoding="utf-8")
        records.extend(
            history_records(parse_openfootball(text, season), registry, f"openfootball@{pins.openfootball_commit[:12]}")
        )
    matches = pd.DataFrame.from_records(records, columns=MATCH_COLUMNS)
    return _typed(matches)


def serie_b_history(path: Path) -> pd.DataFrame:
    return _typed(pd.read_csv(path, dtype={"match_id": str, "home_id": str, "away_id": str}))


def _typed(matches: pd.DataFrame) -> pd.DataFrame:
    matches = matches.copy()
    matches["match_date"] = pd.to_datetime(matches["match_date"])
    for column in ("round", "home_goals", "away_goals"):
        matches[column] = matches[column].astype("Int64")
    return matches


def prepare_league(
    matches: pd.DataFrame,
    params: RatingParams,
    rules_template: Any,
    seasons: Sequence[int],
    rounds: Sequence[int],
    feature_set: str,
) -> list[PreparedCheckpoint]:
    """Checkpoints pelo `prepare_checkpoints` de produção (o mesmo do tuning das ligas), com o modelo com dispersão."""
    prepared = []
    for item in prepare_checkpoints(matches, params, rules_template, seasons, rounds, feature_set):
        simulator = SeasonSimulator(
            item.season_matches,
            item.checkpoint.reference_date,
            item.state,
            item.models[(False, True)],
            params,
            item.rules,
        )
        order = actual_final_order(item.season_matches, item.rules)
        points = _final_points(item.season_matches, item.rules)
        prepared.append(
            PreparedCheckpoint(
                item.checkpoint,
                simulator,  # type: ignore[arg-type]
                np.array([order.index(club) for club in simulator.club_ids]),
                np.array([points[club] for club in simulator.club_ids]),
            )
        )
    return prepared


def evaluate_checkpoint(
    item: PreparedCheckpoint, matches: pd.DataFrame, variants: Sequence[Variant], n_simulations: int, seed: int
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    checkpoint = item.checkpoint
    for variant in variants:
        club_sd = club_strength_sd(matches, checkpoint.reference_date, checkpoint.season, variant.club_variance)
        result = item.simulator.run(
            n_simulations, seed, variant.dynamic, SimulationUncertainty(strength_sd=variant.strength_sd), club_sd
        )
        records.append(
            {
                "variant": variant.name,
                "season": checkpoint.season,
                "round": checkpoint.round_number,
                "mean_sd": float(np.mean(list(club_sd.values()))) if club_sd else variant.strength_sd,
                **score(result, item.actual_position, item.observed_points),
            }
        )
    return records


_WORKER: dict[str, Any] = {}


def _init_worker(prepared: list[PreparedCheckpoint], matches: pd.DataFrame) -> None:
    _WORKER["prepared"], _WORKER["matches"] = prepared, matches


def _run_one(task: tuple[int, tuple[Variant, ...], int, int]) -> list[dict[str, Any]]:
    index, variants, n_simulations, seed = task
    return evaluate_checkpoint(_WORKER["prepared"][index], _WORKER["matches"], variants, n_simulations, seed)


def evaluate_all(
    prepared: list[PreparedCheckpoint],
    matches: pd.DataFrame,
    variants: Sequence[Variant],
    n_simulations: int,
    seed: int,
    workers: int = 4,
) -> pd.DataFrame:
    """Todas as variantes em todos os checkpoints, mesma semente (números aleatórios comuns entre variantes)."""
    tasks = [(index, tuple(variants), n_simulations, seed) for index in range(len(prepared))]
    with multiprocessing.get_context("fork").Pool(
        workers, initializer=_init_worker, initargs=(prepared, matches)
    ) as pool:
        chunks = pool.map(_run_one, tasks, chunksize=1)
    return pd.DataFrame([record for chunk in chunks for record in chunk])


METRICS = [
    "coverage_90",
    "position_log_loss",
    "title_brier",
    "top4_brier",
    "relegation_brier",
    "points_mae",
    "interval_width",
    "mean_sd",
]


def aggregate(records: pd.DataFrame, early_rounds: int | None = None) -> pd.DataFrame:
    table = records.groupby("variant")[METRICS].mean()
    if early_rounds is not None:
        early = records[records["round"] <= early_rounds].groupby("variant")["coverage_90"].mean()
        table["coverage_90_early"] = early
    return table
