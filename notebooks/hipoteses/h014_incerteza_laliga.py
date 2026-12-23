"""H014 — incerteza da simulação da LaLiga com mais simulações e checkpoints (ADR-0023, R5). PESQUISA.

Pré-registro: seção H014 de `docs/methodology/validation.md` (commit `e270d63`), anterior a este código. Roda sobre a
`main` com o #95 (zonas e desempate da liga no backtest). `src/` não muda. Saídas só com agregados (B1).
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
import pandas as pd
from h008_kalman_ligas import league_history

from brasileirao.config import PATHS, SimulationUncertainty
from brasileirao.contracts import MatchStatus
from brasileirao.leagues.ingest import load_league_pins
from brasileirao.leagues.rules import load_league_rules
from brasileirao.leagues.validation import split_seasons
from brasileirao.pipeline import ModelConfig, load_model_config
from brasileirao.validation.backtest import (
    PreparedCheckpoint,
    SimulationVariant,
    _simulator,
    prepare_checkpoints,
    score_simulation_variants,
)
from brasileirao.validation.report import SIMULATION_METRIC_NAMES, select_with_parsimony, summarize_variants

CODE = "la-liga"
ROUNDS = (5, 10, 15, 20, 25, 30, 35)
N_SIMULATIONS = 20_000
SEED, STABILITY_SEEDS = 2027, (2028, 2029)
PARSIMONY = 0.001
STRENGTH_SDS = (0.025, 0.05, 0.075, 0.1, 0.125, 0.15)
CURRENT = "forca_sd_0.025"
COVERAGE_TARGET, COVERAGE_FLOOR = (0.88, 0.92), 0.83
REPRODUCTION = {"rounds": (10, 19, 28), "n_simulations": 2000, "seed": 7}


def load_inputs() -> tuple[pd.DataFrame, Any, ModelConfig]:
    pins = load_league_pins(PATHS.league_source_pins, CODE)
    rules = load_league_rules(CODE, pins.current_season)
    config = load_model_config(PATHS.gold, f"league_model_config_{CODE}.json")
    history = league_history(pins)
    return history[history["season"] < rules.season], rules, config


def variants(config: ModelConfig) -> list[tuple[SimulationVariant, float]]:
    """Grade pré-registrada, em ordem de complexidade (ratings fixos, como na produção das ligas)."""
    dispersion = config.goal_dispersion
    grid = [
        (SimulationVariant("sem_incerteza", False, False, goal_dispersion=dispersion), 0.0),
        (
            SimulationVariant(
                "coeficientes", False, False, SimulationUncertainty(coefficient_draws=True), goal_dispersion=dispersion
            ),
            1.0,
        ),
    ]
    for position, sd in enumerate(STRENGTH_SDS, start=2):
        grid.append(
            (
                SimulationVariant(
                    f"forca_sd_{sd}", False, False, SimulationUncertainty(strength_sd=sd), goal_dispersion=dispersion
                ),
                float(position),
            )
        )
    return grid


# Execução paralela por checkpoint: os processos filhos herdam os checkpoints preparados (fork).
_PREPARED: list[PreparedCheckpoint] = []
_PARAMS: Any = None


def _score_one(task: tuple[int, tuple[SimulationVariant, ...], int, int]) -> list[dict[str, Any]]:
    index, grid, n_simulations, seed = task
    return score_simulation_variants([_PREPARED[index]], _PARAMS, list(grid), n_simulations, seed)


def score(
    prepared: Sequence[PreparedCheckpoint],
    params: Any,
    grid: Sequence[SimulationVariant],
    n_simulations: int,
    seed: int,
    workers: int | None = None,
) -> list[dict[str, Any]]:
    global _PREPARED, _PARAMS
    _PREPARED, _PARAMS = list(prepared), params
    tasks = [(index, tuple(grid), n_simulations, seed) for index in range(len(prepared))]
    with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        return [record for records in pool.map(_score_one, tasks) for record in records]


def prepare(history: pd.DataFrame, rules: Any, config: ModelConfig, seasons: Sequence[int], rounds: Sequence[int]):
    return prepare_checkpoints(history, config.rating_params, rules.league_rules(), seasons, rounds, config.feature_set)


def choose(summary: dict[str, dict[str, float]], grid: Sequence[tuple[SimulationVariant, float]]) -> str:
    complexity = {variant.name: weight for variant, weight in grid}
    return select_with_parsimony({name: metrics["position_log_loss"] for name, metrics in summary.items()}, complexity)


def by_round(records: list[dict[str, Any]], variant: str) -> dict[str, dict[str, float]]:
    rows = pd.DataFrame(records).query("variant == @variant")
    return {
        str(int(round_number)): {metric: float(group[metric].mean()) for metric in SIMULATION_METRIC_NAMES}
        for round_number, group in rows.groupby("round")
    }


def reproduction_gap(history: pd.DataFrame, rules: Any, config: ModelConfig) -> float:
    """Sanidade 1: rodadas 10/19/28, 2.000 simulações, semente 7 e a atual reproduzem o relatório de zonas."""
    report = json.loads((PATHS.gold / f"league_backtest_zones_{CODE}.json").read_text(encoding="utf-8"))
    _, test = split_seasons(rules.season)
    current = next(variant for variant, _ in variants(config) if variant.name == CURRENT)
    prepared = prepare(history, rules, config, test, REPRODUCTION["rounds"])
    records = score(prepared, config.rating_params, [current], REPRODUCTION["n_simulations"], REPRODUCTION["seed"])
    measured = summarize_variants(records)[CURRENT]
    return max(abs(measured[metric] - report["test"][metric]) for metric in SIMULATION_METRIC_NAMES)


def future_scores_gap(
    history: pd.DataFrame, rules: Any, config: ModelConfig, prepared: list[PreparedCheckpoint]
) -> float:
    """Sanidade 2: trocar os placares posteriores à data de 3 checkpoints sorteados não muda as simulações deles."""
    generator = np.random.default_rng(SEED)
    chosen = generator.choice(len(prepared), size=3, replace=False)
    variant = next(variant for variant, _ in variants(config) if variant.name == CURRENT)
    gap = 0.0
    for index in chosen:
        item = prepared[int(index)]
        cutoff = pd.Timestamp(item.checkpoint.reference_date)
        corrupted = history.copy()
        later = (corrupted["match_date"] > cutoff) & (corrupted["status"] == MatchStatus.FINISHED.value)
        corrupted.loc[later, ["home_goals", "away_goals"]] = corrupted.loc[
            later, ["away_goals", "home_goals"]
        ].to_numpy()
        again = prepare(corrupted, rules, config, [item.checkpoint.season], [item.checkpoint.round_number])[0]
        results = []
        for checkpoint in (item, again):
            model = checkpoint.models[(variant.draw_inflation, variant.goal_dispersion)]
            simulator = _simulator(
                checkpoint.season_matches,
                checkpoint.checkpoint.reference_date,
                checkpoint.state,
                model,
                config.rating_params,
                checkpoint.rules,
            )
            results.append(simulator.run(2000, SEED, False, variant.uncertainty))
        gap = max(
            gap,
            float(np.abs(results[0].points - results[1].points).max()),
            float(np.abs(results[0].positions - results[1].positions).max()),
        )
    return gap


def verdict(
    chosen: str, stable: bool, test: dict[str, dict[str, float]], rounds_test: dict[str, dict[str, float]]
) -> tuple[str, dict[str, bool]]:
    coverage = test[chosen]["points_interval_90_coverage"]
    current_coverage = test[CURRENT]["points_interval_90_coverage"]
    checks = {
        "escolhida_diferente_da_atual": chosen != CURRENT,
        "escolha_estavel": stable,
        "cobertura_media_no_alvo": COVERAGE_TARGET[0] <= coverage <= COVERAGE_TARGET[1],
        "nenhuma_rodada_abaixo_de_0_83": all(
            values["points_interval_90_coverage"] >= COVERAGE_FLOOR for values in rounds_test.values()
        ),
        "log_loss_posicao_sem_piora": test[chosen]["position_log_loss"] - test[CURRENT]["position_log_loss"]
        <= PARSIMONY,
    }
    if all(checks.values()):
        return "APROVADA", checks
    if chosen == CURRENT or abs(coverage - 0.90) >= abs(current_coverage - 0.90):
        return "REJEITADA", checks
    return "PRECISA_REFINO", checks


def run(log: Any = print) -> dict[str, Any]:
    history, rules, config = load_inputs()
    grid = variants(config)
    names = [variant for variant, _ in grid]
    validation_seasons, test_seasons = split_seasons(rules.season)
    gap_reproduction = reproduction_gap(history, rules, config)
    log(f"sanidade 1 (reprodução): {gap_reproduction}")
    assert gap_reproduction == 0.0
    validation = prepare(history, rules, config, validation_seasons, ROUNDS)
    test = prepare(history, rules, config, test_seasons, ROUNDS)
    log(f"checkpoints: validação {len(validation)}, teste {len(test)}")
    gap_future = future_scores_gap(history, rules, config, validation + test)
    log(f"sanidade 2 (placares futuros): {gap_future}")
    assert gap_future == 0.0
    validation_records = score(validation, config.rating_params, names, N_SIMULATIONS, SEED)
    validation_summary = summarize_variants(validation_records)
    chosen = choose(validation_summary, grid)
    log(f"escolhida (semente {SEED}): {chosen}")
    stability = {SEED: chosen}
    for seed in STABILITY_SEEDS:
        stability[seed] = choose(
            summarize_variants(score(validation, config.rating_params, names, N_SIMULATIONS, seed)), grid
        )
        log(f"escolhida (semente {seed}): {stability[seed]}")
    stable = sum(choice == chosen for choice in stability.values()) >= 2
    test_records = score(test, config.rating_params, names, N_SIMULATIONS, SEED)
    test_summary = summarize_variants(test_records)
    rounds_test = by_round(test_records, chosen)
    outcome, checks = verdict(chosen, stable, test_summary, rounds_test)
    return {
        "hipotese": "H014",
        "competicao": CODE,
        "pre_registro": "docs/methodology/validation.md, seção H014 (commit e270d63)",
        "validacao": list(validation_seasons),
        "teste": list(test_seasons),
        "rodadas": list(ROUNDS),
        "n_simulacoes": N_SIMULATIONS,
        "semente": SEED,
        "checkpoints": {"validacao": len(validation), "teste": len(test)},
        "sanidades": {"1_reproducao": gap_reproduction, "2_placares_futuros": gap_future},
        "validacao_por_variante": validation_summary,
        "escolhida": chosen,
        "estabilidade": {str(seed): choice for seed, choice in stability.items()},
        "teste_por_variante": test_summary,
        "teste_por_rodada_escolhida": rounds_test,
        "teste_por_rodada_atual": by_round(test_records, CURRENT),
        "veredito": outcome,
        "criterios": checks,
    }
