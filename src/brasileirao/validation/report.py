"""Relatório de backtesting e seleção de modelo (Agente 06)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import (
    MODEL_VERSION,
    AttackDefenseParams,
    ClubStrengthVariance,
    EloParams,
    FormParams,
    ModelTrainingConfig,
    RatingParams,
    ShotFeatures,
    SimulationUncertainty,
)
from brasileirao.data_pipeline.team_shots import TeamShotData
from brasileirao.frame_values import as_int
from brasileirao.logging_utils import get_logger
from brasileirao.prediction.goals_model import SHOT_FEATURE_SETS, GoalsModel
from brasileirao.ratings.shots import SOG_MODEL_SUFFIX, build_shot_state_as_of
from brasileirao.simulation.club_variance import KALMAN_MODEL_SUFFIX
from brasileirao.validation.backtest import (
    DYNAMIC_VS_FIXED,
    PreparedCheckpoint,
    SimulationVariant,
    _final_points,
    _score_checkpoint,
    actual_final_order,
    calibration_report,
    compute_features,
    evaluate_predictions,
    goal_distribution_diagnostic,
    prepare_checkpoints,
    score_simulation_variants,
    season_checkpoints,
    training_window,
    tune_rating_params,
    walk_forward_predictions,
)

if TYPE_CHECKING:
    from brasileirao.pipeline import ModelConfig

LOGGER = get_logger(__name__)

VALIDATION_SEASONS = tuple(range(2013, 2019))
TEST_SEASONS = tuple(range(2019, 2026))
CANDIDATE_FEATURE_SETS = ("elo_only", "attack_defense_only", "elo_attack_defense", "full")
BENCHMARKS = ("base_rate", "intercept_only")
PARSIMONY_TOLERANCE = 0.001
FEATURE_SET_COMPLEXITY = {"elo_only": 1, "attack_defense_only": 1, "elo_attack_defense": 2, "full": 3}
STRENGTH_SD_GRID = (0.025, 0.05, 0.075, 0.1)
ROLLING_LOOKBACK = 6
SIMULATION_METRIC_NAMES = (
    "title_brier",
    "top4_brier",
    "relegation_brier",
    "position_log_loss",
    "points_mae",
    "points_interval_90_coverage",
)


def select_with_parsimony(losses: dict[str, float], complexity: dict[str, float]) -> str:
    """Menor perda; entre candidatos a até 0,001 da melhor, o mais simples."""
    best_loss = min(losses.values())
    eligible = [name for name, loss in losses.items() if loss <= best_loss + PARSIMONY_TOLERANCE]
    return min(eligible, key=lambda name: (complexity[name], losses[name]))


def select_feature_set(validation_losses: dict[str, float]) -> str:
    return select_with_parsimony(validation_losses, {name: FEATURE_SET_COMPLEXITY[name] for name in validation_losses})


def uncertainty_candidates(
    dynamic: bool, draw_inflation: bool, goal_dispersion: bool = False
) -> list[tuple[SimulationVariant, float]]:
    """Variantes de incerteza e sua complexidade (nenhuma < coeficientes < força latente crescente)."""
    candidates = [
        (SimulationVariant("sem_incerteza", dynamic, draw_inflation, goal_dispersion=goal_dispersion), 0.0),
        (
            SimulationVariant(
                "coeficientes",
                dynamic,
                draw_inflation,
                SimulationUncertainty(coefficient_draws=True),
                goal_dispersion,
            ),
            1.0,
        ),
    ]
    for position, strength_sd in enumerate(STRENGTH_SD_GRID, start=2):
        uncertainty = SimulationUncertainty(strength_sd=strength_sd)
        candidates.append(
            (
                SimulationVariant(f"forca_sd_{strength_sd}", dynamic, draw_inflation, uncertainty, goal_dispersion),
                position,
            )
        )
    return candidates


def select_goal_dispersion(
    match_validation: dict[str, dict[str, float]], season_validation: dict[str, dict[str, float]]
) -> bool:
    """Regra fixada antes de rodar: na validação, log loss 1X2 não piora, log loss do placar exato melhora
    mais que a tolerância de parcimônia e o log loss da posição final não piora mais que essa tolerância."""
    base, candidate = match_validation["sem_dispersao"], match_validation["dispersao_gols"]
    return bool(
        candidate["log_loss"] <= base["log_loss"]
        and candidate["score_log_loss"] < base["score_log_loss"] - PARSIMONY_TOLERANCE
        and season_validation["dispersao_gols"]["position_log_loss"]
        <= season_validation["sem_dispersao"]["position_log_loss"] + PARSIMONY_TOLERANCE
    )


def rolling_origin_selection(
    records: list[dict[str, Any]],
    target_seasons: Sequence[int],
    complexity: dict[str, float],
    lookback: int = ROLLING_LOOKBACK,
) -> dict[int, str]:
    """Para cada temporada-alvo, a variante com menor log loss de posição nas `lookback` anteriores."""
    season_losses = pd.DataFrame(records).groupby(["season", "variant"])["position_log_loss"].mean()
    available = {as_int(season) for season in season_losses.index.get_level_values("season")}
    choices: dict[int, str] = {}
    for target in target_seasons:
        window = list(range(target - lookback, target))
        missing = [season for season in window if season not in available]
        if missing:
            raise ValueError(f"temporadas sem registros para a origem móvel de {target}: {missing}")
        window_losses = season_losses.loc[window].groupby(level="variant").mean()
        choices[target] = select_with_parsimony(
            {str(name): float(loss) for name, loss in window_losses.items()}, complexity
        )
    return choices


def rolling_origin_summary(records: list[dict[str, Any]], choices: dict[int, str]) -> dict[str, float]:
    """Métricas no teste usando, em cada temporada, a variante escolhida pela origem móvel."""
    frame = pd.DataFrame(records)
    chosen_rows = frame[frame["variant"] == frame["season"].map(choices)]
    return {metric: float(chosen_rows[metric].mean()) for metric in SIMULATION_METRIC_NAMES}


def summarize_variants(records: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    means = pd.DataFrame(records).groupby("variant")[list(SIMULATION_METRIC_NAMES)].mean()
    return {
        str(name): {metric: float(row[metric]) for metric in SIMULATION_METRIC_NAMES} for name, row in means.iterrows()
    }


def rating_params_to_dict(params: RatingParams) -> dict[str, Any]:
    return asdict(params)


def rating_params_from_dict(payload: dict[str, Any]) -> RatingParams:
    return RatingParams(
        elo=EloParams(**payload["elo"]),
        attack_defense=AttackDefenseParams(**payload["attack_defense"]),
        form=FormParams(**payload["form"]),
    )


def run_backtest_report(
    matches_data: pd.DataFrame,
    rules_template: SeasonRules,
    output_dir: Path,
    simulation_rounds: tuple[int, ...] = (10, 19, 28),
    n_simulations: int = 2000,
) -> dict[str, Any]:
    tuned_params, tuning_records = tune_rating_params(matches_data, VALIDATION_SEASONS)
    features = compute_features(matches_data, tuned_params)

    validation_losses = {
        feature_set: evaluate_predictions(walk_forward_predictions(features, VALIDATION_SEASONS, feature_set)).log_loss
        for feature_set in CANDIDATE_FEATURE_SETS
    }
    chosen_feature_set = select_feature_set(validation_losses)

    test_metrics: dict[str, Any] = {}
    for feature_set in (*BENCHMARKS, *CANDIDATE_FEATURE_SETS):
        predictions = walk_forward_predictions(features, TEST_SEASONS, feature_set)
        test_metrics[feature_set] = asdict(evaluate_predictions(predictions))
    no_dixon_coles = walk_forward_predictions(features, TEST_SEASONS, chosen_feature_set, dixon_coles=False)
    test_metrics[f"{chosen_feature_set}_sem_dixon_coles"] = asdict(evaluate_predictions(no_dixon_coles))
    chosen_predictions = walk_forward_predictions(features, TEST_SEASONS, chosen_feature_set)
    per_season = {
        as_int(season): asdict(evaluate_predictions(season_predictions))
        for season, season_predictions in chosen_predictions.groupby("season")
    }
    predicted_draw_rate = float(chosen_predictions["p_draw"].mean())
    observed_draw_rate = float((chosen_predictions["home_goals"] == chosen_predictions["away_goals"]).mean())

    inflated_validation = walk_forward_predictions(
        features, VALIDATION_SEASONS, chosen_feature_set, draw_inflation=True
    )
    inflated_test = walk_forward_predictions(features, TEST_SEASONS, chosen_feature_set, draw_inflation=True)
    test_metrics[f"{chosen_feature_set}_inflacao_empates"] = asdict(evaluate_predictions(inflated_test))
    inflation_match_validation = {
        "sem_inflacao": validation_losses[chosen_feature_set],
        "inflacao_empates": evaluate_predictions(inflated_validation).log_loss,
    }
    predicted_draw_rate_inflated = float(inflated_test["p_draw"].mean())

    validation_checkpoints = prepare_checkpoints(
        matches_data, tuned_params, rules_template, VALIDATION_SEASONS, simulation_rounds, chosen_feature_set
    )
    test_checkpoints = prepare_checkpoints(
        matches_data, tuned_params, rules_template, TEST_SEASONS, simulation_rounds, chosen_feature_set
    )

    def score(checkpoints: Sequence[PreparedCheckpoint], variants: Sequence[SimulationVariant]) -> list[dict[str, Any]]:
        return score_simulation_variants(checkpoints, tuned_params, variants, n_simulations)

    simulation_records = score(test_checkpoints, DYNAMIC_VS_FIXED)
    simulation_summary = (
        pd.DataFrame(simulation_records)
        .groupby(["dynamic_ratings", "round"])
        .mean(numeric_only=True)
        .drop(columns=["season"])
        .reset_index()
        .to_dict(orient="records")
    )
    test_dynamic_vs_fixed = summarize_variants(simulation_records)
    validation_dynamic_vs_fixed = summarize_variants(score(validation_checkpoints, DYNAMIC_VS_FIXED))
    use_dynamic_ratings = bool(
        validation_dynamic_vs_fixed["dinamico"]["position_log_loss"]
        <= validation_dynamic_vs_fixed["fixo"]["position_log_loss"]
    )

    inflation_variants = [
        SimulationVariant("sem_inflacao", use_dynamic_ratings, False),
        SimulationVariant("inflacao_empates", use_dynamic_ratings, True),
    ]
    inflation_validation = summarize_variants(score(validation_checkpoints, inflation_variants))
    inflation_test = summarize_variants(score(test_checkpoints, inflation_variants))
    use_draw_inflation = bool(
        inflation_match_validation["inflacao_empates"]
        <= inflation_match_validation["sem_inflacao"] + PARSIMONY_TOLERANCE
        and inflation_validation["inflacao_empates"]["position_log_loss"]
        < inflation_validation["sem_inflacao"]["position_log_loss"] - PARSIMONY_TOLERANCE
    )

    dispersion_match: dict[str, dict[str, dict[str, float]]] = {}
    for period_name, seasons in (("validation", VALIDATION_SEASONS), ("test", TEST_SEASONS)):
        dispersion_match[period_name] = {
            variant_name: asdict(
                evaluate_predictions(
                    walk_forward_predictions(
                        features,
                        seasons,
                        chosen_feature_set,
                        draw_inflation=use_draw_inflation,
                        goal_dispersion=dispersion,
                    )
                )
            )
            for variant_name, dispersion in (("sem_dispersao", False), ("dispersao_gols", True))
        }
    dispersion_variants = [
        SimulationVariant("sem_dispersao", use_dynamic_ratings, use_draw_inflation),
        SimulationVariant("dispersao_gols", use_dynamic_ratings, use_draw_inflation, goal_dispersion=True),
    ]
    dispersion_validation = summarize_variants(score(validation_checkpoints, dispersion_variants))
    dispersion_test = summarize_variants(score(test_checkpoints, dispersion_variants))
    use_goal_dispersion = select_goal_dispersion(dispersion_match["validation"], dispersion_validation)
    current_season = max(TEST_SEASONS) + 1
    goal_distribution = {
        period_name: {
            variant_name: goal_distribution_diagnostic(
                features, seasons, chosen_feature_set, goal_dispersion=dispersion
            )
            for variant_name, dispersion in (("sem_dispersao", False), ("dispersao_gols", True))
        }
        for period_name, seasons in (
            ("validation", VALIDATION_SEASONS),
            ("test", TEST_SEASONS),
            ("current_season", (current_season,)),
        )
        if (features["season"].isin(seasons)).any()
    }
    fitted_dispersion = {
        str(season): GoalsModel.fit(
            training_window(features, season, 10, 2006), chosen_feature_set, goal_dispersion=True
        ).goal_dispersion
        for season in (*VALIDATION_SEASONS, *TEST_SEASONS, current_season)
    }

    candidates = uncertainty_candidates(use_dynamic_ratings, use_draw_inflation, use_goal_dispersion)
    candidate_variants = [variant for variant, _ in candidates]
    uncertainty_validation_records = score(validation_checkpoints, candidate_variants)
    uncertainty_test_records = score(test_checkpoints, candidate_variants)
    uncertainty_validation = summarize_variants(uncertainty_validation_records)
    uncertainty_test = summarize_variants(uncertainty_test_records)
    candidate_complexity = {variant.name: complexity for variant, complexity in candidates}
    all_uncertainty_records = uncertainty_validation_records + uncertainty_test_records
    rolling_choices = rolling_origin_selection(all_uncertainty_records, TEST_SEASONS, candidate_complexity)
    next_season = max(TEST_SEASONS) + 1
    rolling_next_choice = rolling_origin_selection(all_uncertainty_records, [next_season], candidate_complexity)
    chosen_uncertainty_name = select_with_parsimony(
        {name: metrics["position_log_loss"] for name, metrics in uncertainty_validation.items()},
        candidate_complexity,
    )
    chosen_uncertainty = next(variant for variant in candidate_variants if variant.name == chosen_uncertainty_name)

    report: dict[str, Any] = {
        "generated_at": datetime.now(tz=UTC).isoformat(),
        "model_version": MODEL_VERSION,
        "validation_seasons": list(VALIDATION_SEASONS),
        "test_seasons": list(TEST_SEASONS),
        "tuned_rating_params": rating_params_to_dict(tuned_params),
        "validation_log_loss": validation_losses,
        "chosen_feature_set": chosen_feature_set,
        "selection_rule": "menor log loss em validação; empate técnico (<=0,001) favorece o modelo mais simples",
        "test_metrics": test_metrics,
        "test_metrics_by_season": per_season,
        "draw_rate": {
            "predicted": predicted_draw_rate_inflated if use_draw_inflation else predicted_draw_rate,
            "observed": observed_draw_rate,
            "predicted_without_inflation": predicted_draw_rate,
            "predicted_with_inflation": predicted_draw_rate_inflated,
        },
        "calibration": calibration_report(chosen_predictions),
        "goal_distribution": goal_distribution,
        "season_simulation": {
            "rounds": list(simulation_rounds),
            "n_simulations": n_simulations,
            "summary_by_round": simulation_summary,
            "overall": {"dynamic": test_dynamic_vs_fixed["dinamico"], "fixed": test_dynamic_vs_fixed["fixo"]},
            "validation_overall": {
                "dynamic": validation_dynamic_vs_fixed["dinamico"],
                "fixed": validation_dynamic_vs_fixed["fixo"],
            },
            "dynamic_selected_on": "validation_seasons (log loss da posição final)",
            "draw_inflation": {
                "match_validation_log_loss": inflation_match_validation,
                "validation": inflation_validation,
                "test": inflation_test,
                "selected": use_draw_inflation,
                "selection_rule": (
                    "log loss de partidas na validação não piora mais que 0,001 e log loss da posição final "
                    "na validação melhora mais que 0,001"
                ),
            },
            "goal_dispersion": {
                "family": "Conway-Maxwell-Poisson com média preservada (nu = 1 é Poisson; nu > 1, subdispersão)",
                "fitted_nu_by_season": fitted_dispersion,
                "match_metrics": dispersion_match,
                "validation": dispersion_validation,
                "test": dispersion_test,
                "selected": use_goal_dispersion,
                "selection_rule": (
                    "na validação: log loss 1X2 não piora, log loss do placar exato melhora mais que 0,001 e log "
                    "loss da posição final não piora mais que 0,001"
                ),
            },
            "uncertainty": {
                "validation": uncertainty_validation,
                "test": uncertainty_test,
                "selected": chosen_uncertainty_name,
                "selection_rule": (
                    "menor log loss da posição final na validação; empate técnico (<=0,001) favorece o mais simples"
                ),
                "common_random_numbers": True,
                "rolling_origin": {
                    "lookback_seasons": ROLLING_LOOKBACK,
                    "selection_rule": (
                        "para cada temporada, menor log loss da posição final nas 6 temporadas anteriores; "
                        "empate técnico (<=0,001) favorece o mais simples"
                    ),
                    "choices": rolling_choices,
                    "test": rolling_origin_summary(uncertainty_test_records, rolling_choices),
                    "next_season_choice": rolling_next_choice,
                    "by_season_test": {
                        str(season): {
                            str(variant): float(loss)
                            for variant, loss in season_frame.groupby("variant")["position_log_loss"].mean().items()
                        }
                        for season, season_frame in pd.DataFrame(uncertainty_test_records).groupby("season")
                    },
                },
            },
            "records": simulation_records,
        },
        "tuning_records": tuning_records,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "backtest_report.json"
    report.update(kept_production_section(report_path))
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")
    config_path = output_dir / "model_config.json"
    previous_config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    # A variância por clube (ADR-0021) e o SOG (ADR-0022) foram escolhidos fora deste backtest (H003b, H005b):
    # reescrever o arquivo não os apaga.
    kept = {key: previous_config[key] for key in ("club_strength_variance", "shot_features") if key in previous_config}
    config_path.write_text(
        json.dumps(
            {
                "model_version": MODEL_VERSION,
                "feature_set": chosen_feature_set,
                "rating_params": rating_params_to_dict(tuned_params),
                "dynamic_ratings_in_simulation": use_dynamic_ratings,
                "draw_inflation": use_draw_inflation,
                "goal_dispersion": use_goal_dispersion,
                "simulation_uncertainty": asdict(chosen_uncertainty.uncertainty),
                **kept,
                "source_report": "backtest_report.json",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    LOGGER.info("backtest_report_written", extra={"chosen": chosen_feature_set})
    return report


PRODUCTION_SECTION = "production_2027"
PRODUCTION_FIRST_TRAINING_SEASON = 2011
PRODUCTION_ROUNDS = (10, 19, 28)
SEASON_METRICS = (
    "title_brier",
    "top4_brier",
    "relegation_brier",
    "position_log_loss",
    "points_mae",
    "points_interval_90_coverage",
)


def configuration_variants(model_config: ModelConfig) -> dict[str, ModelConfig]:
    """Fonte única das três configurações do critério de 2027 (backtest de produção e registro prospectivo).

    `reference_2026` sem variância por clube e sem SOG (S0), `sog_only_2027` só com o SOG (S1) e `production_2027`
    como está. Nenhum outro parâmetro muda; `from_season` é mantido.
    """
    return {
        "reference_2026": replace(model_config, club_variance=ClubStrengthVariance(), shot_features=ShotFeatures()),
        "sog_only_2027": replace(model_config, club_variance=ClubStrengthVariance()),
        "production_2027": model_config,
    }


def _measured(model_config: ModelConfig) -> dict[str, ModelConfig]:
    """`configuration_variants` sem `from_season`, para que as temporadas de teste usem a configuração de 2027."""
    return configuration_variants(
        replace(
            model_config,
            club_variance=replace(model_config.club_variance, from_season=None),
            shot_features=replace(model_config.shot_features, from_season=None),
        )
    )


def _match_level(
    features: pd.DataFrame, feature_set: str, seasons: tuple[int, ...], goal_dispersion: bool
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    predictions = walk_forward_predictions(
        features,
        seasons,
        feature_set,
        first_season=PRODUCTION_FIRST_TRAINING_SEASON,
        goal_dispersion=goal_dispersion,
    )
    by_season = {
        str(as_int(season)): asdict(evaluate_predictions(frame)) for season, frame in predictions.groupby("season")
    }
    return asdict(evaluate_predictions(predictions)), by_season


def production_backtest(
    matches_data: pd.DataFrame,
    rules_template: SeasonRules,
    model_config: ModelConfig,
    shot_data: TeamShotData,
    seasons: tuple[int, ...] = TEST_SEASONS,
    rounds: tuple[int, ...] = PRODUCTION_ROUNDS,
    n_simulations: int = 2000,
    seed: int = 7,
) -> dict[str, Any]:
    """Backtest da configuração que vai ao ar em 2027 (ADR-0021 + ADR-0022), lado a lado com a de 2026.

    Medição, não seleção: parâmetros congelados de `model_config`. Walk-forward com treino max(S − 10, 2011)…S − 1;
    ratings, SOG e variância por clube só com jogos encerrados até a data de referência. Só agregados (B1).
    """
    from brasileirao.pipeline import prepare_simulation  # noqa: PLC0415 (pipeline importa este módulo)

    if not shot_data.available:
        raise ValueError("sem leituras de SOG da ESPN: a configuração de 2027 não pode ser medida")
    configs = _measured(model_config)
    production_config = configs["production_2027"]
    shot_params = production_config.shot_features
    features = compute_features(matches_data, model_config.rating_params)
    last_date = matches_data["match_date"].max().date()
    _, shot_features = build_shot_state_as_of(matches_data, shot_data.linked, last_date, shot_params)
    features = features.merge(shot_features, on="match_id", how="left")
    sog_feature_set = SHOT_FEATURE_SETS[model_config.feature_set]
    match_level: dict[str, Any] = {}
    match_by_season: dict[str, Any] = {}
    # A variância por clube só entra na simulação da temporada: S1 e produção usam o mesmo modelo de partidas, e
    # o S1 é recalculado (não copiado) para que a igualdade seja uma verificação.
    for label, config in configs.items():
        feature_set = sog_feature_set if config.shot_features.enabled else model_config.feature_set
        match_level[label], match_by_season[label] = _match_level(
            features, feature_set, seasons, model_config.goal_dispersion
        )

    training = ModelTrainingConfig(first_training_season=PRODUCTION_FIRST_TRAINING_SEASON)
    records: list[dict[str, Any]] = []
    for checkpoint in season_checkpoints(matches_data, seasons, rounds):
        rules = replace(rules_template, season=checkpoint.season)
        season_matches = matches_data[matches_data["season"] == checkpoint.season]
        actual_order, actual_points = actual_final_order(season_matches, rules), _final_points(season_matches, rules)
        for label, config in configs.items():
            prepared = prepare_simulation(
                matches_data,
                checkpoint.season,
                checkpoint.reference_date,
                rules,
                config,
                training=training,
                shot_data=shot_data if config.shot_features.enabled else None,
            )
            result = prepared.simulator.run(n_simulations, seed, False, config.uncertainty, prepared.club_sd)
            score = _score_checkpoint(
                checkpoint, False, result, actual_order, actual_points, relegation_count=rules.relegation_count
            )
            records.append({"config": label, **{key: score[key] for key in ("season", "round", *SEASON_METRICS)}})
    season_frame = pd.DataFrame(records)

    def summary(frame: pd.DataFrame) -> dict[str, float]:
        return {metric: float(frame[metric].mean()) for metric in SEASON_METRICS}

    linked = shot_data.linked
    return {
        "description": (
            "configuração de 2027 (ADR-0021 + ADR-0022) medida nas temporadas de teste, ao lado da de 2026; "
            "medição, sem reescolha de hiperparâmetros"
        ),
        "generated_at": datetime.now(tz=UTC).isoformat(),
        "model_version": f"{MODEL_VERSION}+{KALMAN_MODEL_SUFFIX}+{SOG_MODEL_SUFFIX}",
        "reference_model_version": MODEL_VERSION,
        "test_seasons": list(seasons),
        "training_window": f"max(S - 10, {PRODUCTION_FIRST_TRAINING_SEASON}) .. S - 1",
        "configs": {
            "reference_2026": {
                "feature_set": model_config.feature_set,
                "goal_dispersion": model_config.goal_dispersion,
                "dynamic_ratings": False,
                "club_strength_variance": None,
                "shot_features": None,
            },
            "sog_only_2027": {
                "feature_set": sog_feature_set,
                "goal_dispersion": model_config.goal_dispersion,
                "dynamic_ratings": False,
                "club_strength_variance": None,
                "shot_features": {key: value for key, value in asdict(shot_params).items() if key != "from_season"},
            },
            "production_2027": {
                "feature_set": sog_feature_set,
                "goal_dispersion": model_config.goal_dispersion,
                "dynamic_ratings": False,
                "club_strength_variance": {
                    key: value for key, value in asdict(production_config.club_variance).items() if key != "from_season"
                },
                "shot_features": {key: value for key, value in asdict(shot_params).items() if key != "from_season"},
            },
        },
        "match_level": match_level,
        "match_level_by_season": match_by_season,
        "season_level": {
            "rounds": list(rounds),
            "n_simulations": n_simulations,
            "seed": seed,
            "dynamic_ratings": False,
            "overall": {label: summary(frame) for label, frame in season_frame.groupby("config")},
            "by_round": {
                label: {str(as_int(number)): summary(group) for number, group in frame.groupby("round")}
                for label, frame in season_frame.groupby("config")
            },
        },
        "shot_data": {
            "source": "espn_summary_athlete_shots",
            "redistribution": False,
            "linked_matches": len(linked),
            "matches_with_a_missing_reading": int(linked[["sog_home", "sog_away"]].isna().any(axis=1).sum()),
        },
    }


def kept_production_section(report_path: Path) -> dict[str, Any]:
    """A seção `production_2027` do relatório já gravado, para não apagá-la ao reescrever (medida fora do backtest)."""
    if not report_path.exists():
        return {}
    previous = json.loads(report_path.read_text(encoding="utf-8"))
    return {PRODUCTION_SECTION: previous[PRODUCTION_SECTION]} if PRODUCTION_SECTION in previous else {}


def add_production_section(report_path: Path, section: dict[str, Any]) -> dict[str, Any]:
    """Acrescenta `production_2027` ao `backtest_report.json`; nenhuma outra chave muda."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    updated = {**report, PRODUCTION_SECTION: section}
    report_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")
    return updated


def _json_default(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    return str(value)
