"""H005b — SOG da ESPN para os priors do Cartola (card #93): 1X2, placar, clean sheet e xG. Código de PESQUISA.

Reaproveita o casamento ESPN × gold e as médias com decaimento do H005 (`h005_xg_proxy.py`). Novidades:
- meias-vidas separadas para `SOG` feito e sofrido (`h_for`, `h_against`), todas com a mesma complexidade;
- métricas de clean sheet (SG): P(gols sofridos = 0) da matriz de placares, Brier e log loss por mando;
- erro e calibração dos gols esperados (λ) por mando.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
from h005_xg_proxy import EXTRA, _impute

from brasileirao.prediction import goals_model as goals_module
from brasileirao.prediction.goals_model import GoalsModel
from brasileirao.prediction.metrics import binary_brier, log_loss, outcome_index
from brasileirao.validation.backtest import observed_score_probabilities

SOG_COLUMNS = EXTRA["sog"][0] + EXTRA["sog"][1]
FOR_COLUMNS = ("log_sog_for_home", "log_sog_for_away")
AGAINST_COLUMNS = ("log_sog_against_home", "log_sog_against_away")


def assemble_sog(by_half_life: Mapping[float, pd.DataFrame], h_for: float, h_against: float) -> pd.DataFrame:
    """Colunas de SOG feito com meia-vida `h_for` e de SOG sofrido com `h_against` (mesmas partidas)."""
    made = by_half_life[h_for][["match_id", *FOR_COLUMNS]]
    conceded = by_half_life[h_against][["match_id", *AGAINST_COLUMNS]]
    return made.merge(conceded, on="match_id", how="outer")


def walk_forward_full(
    features: pd.DataFrame,
    seasons: Iterable[int],
    feature_set: str,
    first_training_season: int,
    window: int = 10,
    goal_dispersion: bool = True,
) -> pd.DataFrame:
    """Como `h005_xg_proxy.walk_forward`, acrescentando λ e P(clean sheet) por mando, da mesma matriz de placares."""
    home_columns, away_columns = goals_module.FEATURE_SETS[feature_set]
    extra = [column for column in dict.fromkeys(home_columns + away_columns) if column.startswith("log_")]
    frames = []
    for season in seasons:
        lower = max(first_training_season, season - window)
        training = features[(features["season"] >= lower) & (features["season"] < season)]
        test = features[features["season"] == season]
        training, test = _impute(training, test, extra) if extra else (training, test)
        model = GoalsModel.fit(training, feature_set, dixon_coles=True, goal_dispersion=goal_dispersion)
        matrices = model.score_probabilities(test)
        probabilities = model.outcome_probabilities(test)
        home_rate, away_rate = model.expected_goals(test)
        observed_score, _ = observed_score_probabilities(matrices, test)
        frames.append(
            pd.DataFrame(
                {
                    "match_id": test["match_id"].to_numpy(),
                    "season": season,
                    "home_goals": test["home_goals"].to_numpy(),
                    "away_goals": test["away_goals"].to_numpy(),
                    "p_home": probabilities[:, 0],
                    "p_draw": probabilities[:, 1],
                    "p_away": probabilities[:, 2],
                    "p_observed_score": observed_score,
                    "xg_home": home_rate,
                    "xg_away": away_rate,
                    "p_home_clean_sheet": matrices[:, :, 0].sum(axis=1),
                    "p_away_clean_sheet": matrices[:, 0, :].sum(axis=1),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def _binary_log_loss(probability: np.ndarray, outcome: np.ndarray) -> float:
    clipped = np.clip(probability, 1e-15, 1 - 1e-15)
    return float(-np.mean(outcome * np.log(clipped) + (1 - outcome) * np.log(1 - clipped)))


def calibration_error(probability: np.ndarray, outcome: np.ndarray, bins: int = 10) -> float:
    """Erro de calibração esperado (faixas de igual largura), em probabilidade."""
    edges = np.linspace(0.0, 1.0, bins + 1)
    index = np.clip(np.digitize(probability, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for bucket in range(bins):
        mask = index == bucket
        if mask.any():
            total += mask.mean() * abs(probability[mask].mean() - outcome[mask].mean())
    return float(total)


def per_match_losses(predictions: pd.DataFrame) -> dict[str, np.ndarray]:
    home_goals = predictions["home_goals"].to_numpy(dtype=np.int64)
    away_goals = predictions["away_goals"].to_numpy(dtype=np.int64)
    outcomes = outcome_index(home_goals, away_goals)
    probabilities = predictions[["p_home", "p_draw", "p_away"]].to_numpy()
    losses = {
        "1x2": -np.log(np.clip(probabilities[np.arange(len(outcomes)), outcomes], 1e-15, 1.0)),
        "score": -np.log(np.clip(predictions["p_observed_score"].to_numpy(dtype=np.float64), 1e-12, 1.0)),
    }
    for side, conceded in (("home", away_goals), ("away", home_goals)):
        probability = np.clip(predictions[f"p_{side}_clean_sheet"].to_numpy(dtype=np.float64), 1e-15, 1 - 1e-15)
        outcome = (conceded == 0).astype(float)
        losses[f"cs_{side}"] = -(outcome * np.log(probability) + (1 - outcome) * np.log(1 - probability))
    return losses


def summarize_full(predictions: pd.DataFrame, seasons: Iterable[int]) -> dict[str, float]:
    subset = predictions[predictions["season"].isin(list(seasons))]
    home_goals = subset["home_goals"].to_numpy(dtype=np.int64)
    away_goals = subset["away_goals"].to_numpy(dtype=np.int64)
    result: dict[str, float] = {
        "n": float(len(subset)),
        "log_loss_1x2": log_loss(
            subset[["p_home", "p_draw", "p_away"]].to_numpy(), outcome_index(home_goals, away_goals)
        ),
        "log_loss_score": float(per_match_losses(subset)["score"].mean()),
    }
    for side, goals, conceded in (("home", home_goals, away_goals), ("away", away_goals, home_goals)):
        probability = subset[f"p_{side}_clean_sheet"].to_numpy(dtype=np.float64)
        outcome = (conceded == 0).astype(float)
        rate = subset[f"xg_{side}"].to_numpy(dtype=np.float64)
        result.update(
            {
                f"cs_{side}_brier": binary_brier(probability, outcome),
                f"cs_{side}_log_loss": _binary_log_loss(probability, outcome),
                f"cs_{side}_predicted": float(probability.mean()),
                f"cs_{side}_observed": float(outcome.mean()),
                f"cs_{side}_ece": calibration_error(probability, outcome),
                f"xg_{side}_mean": float(rate.mean()),
                f"goals_{side}_mean": float(goals.mean()),
                f"xg_{side}_rmse": float(np.sqrt(np.mean((goals - rate) ** 2))),
                f"xg_{side}_deviance": float(
                    2 * np.mean(np.where(goals > 0, goals * np.log(np.maximum(goals, 1) / rate), 0.0) - (goals - rate))
                ),
            }
        )
    return result


def paired(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    seasons: Iterable[int],
    metrics: Sequence[str] = ("1x2", "score", "cs_home", "cs_away"),
    n_resamples: int = 2000,
    seed: int = 2027,
) -> dict[str, float]:
    """Diferença pareada (candidato − referência) e IC 95% por reamostragem dos mesmos jogos."""
    left = reference[reference["season"].isin(list(seasons))].reset_index(drop=True)
    right = candidate.set_index("match_id").loc[left["match_id"]].reset_index()
    left_losses, right_losses = per_match_losses(left), per_match_losses(right)
    generator = np.random.default_rng(seed)
    draws = generator.integers(0, len(left), (n_resamples, len(left)))
    result: dict[str, float] = {"n": float(len(left))}
    for metric in metrics:
        difference = right_losses[metric] - left_losses[metric]
        means = difference[draws].mean(axis=1)
        result[f"{metric}_mean"] = float(difference.mean())
        result[f"{metric}_ci_low"], result[f"{metric}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result
