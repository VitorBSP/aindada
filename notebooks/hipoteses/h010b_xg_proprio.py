"""H010b — xG próprio (walk-forward em dois níveis) contra `SOG (3, 8)` do ADR-0022. Código de PESQUISA.

Uso da ESPN autorizado pelo dono (2026-12-07) só para pesquisa e cálculo interno; termos da ESPN `[não lido]`. Dados
brutos e tabelas do H010a em `data/raw/espn_shots/` (fora do Git). `src/` não muda.

Nível 1 (chute): o xG dos chutes da temporada S vem de um modelo treinado só em chutes de temporadas < S. Alvo
`is_goal`. `shot_type` nunca entra (muda de vocabulário e carrega o desfecho).

Nível 2 (jogo): soma do xG por clube-jogo; média com decaimento exponencial só com jogos de datas anteriores (lote por
data, estado da véspera, como `h005_xg_proxy.shot_features`). Jogo sem leitura fica fora da média, nunca vira 0.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from h005b_sog_cartola import calibration_error, per_match_losses
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from brasileirao.contracts import MatchStatus
from brasileirao.data_pipeline.espn_shots import parse_team_shots
from brasileirao.prediction import goals_model as goals_module

SEED = 2027
SHOT_SEASONS = range(2018, 2027)
LEVEL1_OOS = range(2019, 2027)
LEVEL1_VALIDATION, LEVEL1_TEST, LEVEL1_2026 = range(2019, 2022), range(2022, 2026), range(2026, 2027)
CATEGORICAL = ("zone", "body_part", "origin")
BINARY = ("is_penalty", "has_assist", "inside_box")
COORDINATES = ("distance_to_goal", "shot_angle")
FORBIDDEN = ("shot_type", "raw_x", "raw_y", "norm_x", "norm_y", "minute", "period", "team_side")
FAMILIES = ("logistica", "hgb_calibrado")
FEATURE_VARIANTS = ("zona", "zona_coordenadas")
HALF_LIVES = ((3.0, 8.0), (5.0, 5.0), (5.0, 10.0))
SOG_HALF_LIVES = (3.0, 8.0)
BASE_HOME, BASE_AWAY = ("elo_diff", "ad_log_home"), ("elo_diff", "ad_log_away")
COLUMNS = {
    stat: ((f"log_{stat}_for_home", f"log_{stat}_against_away"), (f"log_{stat}_for_away", f"log_{stat}_against_home"))
    for stat in ("sog", "xg")
}
FEATURE_SETS = {"h010b_sog": ("sog",), "h010b_xg": ("xg",), "h010b_sog_xg": ("sog", "xg")}


def register_feature_sets() -> None:
    """Acrescenta, só neste processo, os conjuntos da pesquisa ao dicionário do modelo de gols."""
    for name, stats in FEATURE_SETS.items():
        home = BASE_HOME + tuple(column for stat in stats for column in COLUMNS[stat][0])
        away = BASE_AWAY + tuple(column for stat in stats for column in COLUMNS[stat][1])
        goals_module.FEATURE_SETS[name] = (home, away)
    for stat in COLUMNS:
        for column in COLUMNS[stat][0] + COLUMNS[stat][1]:
            goals_module.FEATURE_SCALES[column] = 1.0


# --------------------------------------------------------------------------------------------- dados e exclusões


@dataclass(frozen=True)
class ShotData:
    shots: pd.DataFrame
    games: pd.DataFrame
    excluded_games: pd.DataFrame


def load_shot_data(tables: Path) -> ShotData:
    """Chutes do H010a com a marca de jogo excluído (cobertura < 80% do boxscore ou gols divergentes do oficial)."""
    shots = pd.read_parquet(tables / "shots_commentary_2018_2026.parquet")
    games = pd.read_parquet(tables / "games_commentary_2018_2026.parquet")
    games = games[games["has_summary"].astype(bool)].copy()
    games["incomplete"] = games["shots_ratio"] < 0.8
    games["goals_diverge"] = ~games["goals_match_official"].astype(bool)
    games["excluded"] = games["incomplete"] | games["goals_diverge"]
    shots = shots.merge(games[["match_key", "excluded"]], on="match_key", how="left")
    shots["excluded"] = shots["excluded"].fillna(True).astype(bool)
    shots["inside_box"] = shots["inside_box"].map({True: 1, False: 0}).fillna(0).astype(int)
    for column in CATEGORICAL:
        shots[column] = shots[column].astype(str)
    return ShotData(shots, games, games[games["excluded"]])


def exclusion_counts(games: pd.DataFrame) -> pd.DataFrame:
    return (
        games.groupby("season")[["incomplete", "goals_diverge", "excluded"]]
        .sum()
        .assign(jogos=games.groupby("season").size())
        .astype(int)
    )


def team_sog(raw_dir: Path, games: pd.DataFrame) -> pd.DataFrame:
    """SOG por jogo (soma de atletas do boxscore do `summary`, como a produção do ADR-0022); ausente = nulo."""
    rows = []
    for game in games.itertuples(index=False):
        summary = json.loads((raw_dir / f"summary_{game.event_id}.json").read_text(encoding="utf-8"))
        sides = {
            team.side: team.athlete_shots_on_target for team in parse_team_shots(summary, str(game.event_id), None)
        }
        rows.append({"match_id": game.match_key, "sog_home": sides.get("home"), "sog_away": sides.get("away")})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------------ nível 1


def _impute_coordinates(training: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coordenada ausente: mediana da zona no TREINO (mediana global se a zona não tiver leitura) + indicador."""
    training, test = training.copy(), test.copy()
    for frame in (training, test):
        frame["coord_missing"] = frame["distance_to_goal"].isna().astype(int)
    for column in COORDINATES:
        by_zone = training.groupby("zone")[column].median()
        overall = float(training[column].median())
        for frame in (training, test):
            fill = frame["zone"].map(by_zone).fillna(overall)
            frame[column] = frame[column].fillna(fill)
    return training, test


def shot_pipeline(family: str, variant: str) -> Pipeline:
    numeric = list(BINARY) + ([*COORDINATES, "coord_missing"] if variant == "zona_coordenadas" else [])
    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    if family == "logistica":
        transformer = ColumnTransformer([("cat", encoder, list(CATEGORICAL)), ("num", StandardScaler(), numeric)])
        classifier = LogisticRegression(C=1.0, max_iter=2000)
        return Pipeline([("features", transformer), ("model", classifier)])
    transformer = ColumnTransformer([("cat", encoder, list(CATEGORICAL)), ("num", "passthrough", numeric)])
    booster = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.05,
        max_leaf_nodes=15,
        min_samples_leaf=50,
        l2_regularization=1.0,
        random_state=SEED,
    )
    calibrated = CalibratedClassifierCV(booster, method="isotonic", cv=3)
    return Pipeline([("features", transformer), ("model", calibrated)])


def _inputs(frame: pd.DataFrame, variant: str) -> pd.DataFrame:
    columns = list(CATEGORICAL) + list(BINARY)
    if variant == "zona_coordenadas":
        columns += [*COORDINATES, "coord_missing"]
    assert not set(columns) & set(FORBIDDEN)
    return frame[columns]


def fit_predict_season(shots: pd.DataFrame, season: int, family: str, variant: str) -> np.ndarray:
    """xG dos chutes da temporada `season` com um modelo treinado só em chutes de temporadas anteriores."""
    training = shots[(shots["season"] < season) & ~shots["excluded"]]
    test = shots[shots["season"] == season]
    if training.empty:
        raise ValueError(f"sem chute de treino antes de {season}")
    training, test = _impute_coordinates(training, test)
    model = shot_pipeline(family, variant).fit(_inputs(training, variant), training["is_goal"].to_numpy())
    return np.asarray(model.predict_proba(_inputs(test, variant))[:, 1])


def walk_forward_shots(
    shots: pd.DataFrame, family: str, variant: str, seasons: Iterable[int] = LEVEL1_OOS
) -> pd.Series:
    """xG fora da amostra por chute (índice da tabela de chutes); 2018 fica nulo (não há temporada anterior)."""
    xg = pd.Series(np.nan, index=shots.index, dtype=float)
    for season in seasons:
        mask = shots["season"] == season
        xg.loc[mask] = fit_predict_season(shots, season, family, variant)
    return xg


def base_rate_walk_forward(shots: pd.DataFrame, seasons: Iterable[int] = LEVEL1_OOS) -> pd.Series:
    """Referência trivial: taxa de gol dos chutes de treino (temporadas anteriores)."""
    xg = pd.Series(np.nan, index=shots.index, dtype=float)
    for season in seasons:
        training = shots[(shots["season"] < season) & ~shots["excluded"]]
        xg.loc[shots["season"] == season] = float(training["is_goal"].mean())
    return xg


def shot_metrics(outcome: np.ndarray, probability: np.ndarray) -> dict[str, float]:
    clipped = np.clip(probability, 1e-15, 1 - 1e-15)
    return {
        "n_chutes": float(len(outcome)),
        "taxa_gol": float(outcome.mean()),
        "xg_medio": float(probability.mean()),
        "auc": float(roc_auc_score(outcome, probability)) if 0 < outcome.sum() < len(outcome) else float("nan"),
        "brier": float(brier_score_loss(outcome, probability)),
        "log_loss": float(log_loss(outcome, clipped, labels=[0, 1])),
        "ece_10": calibration_error(probability, outcome.astype(float)),
    }


def calibration_table(outcome: np.ndarray, probability: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Decis do xG previsto: xG médio, taxa observada e número de chutes."""
    order = pd.qcut(pd.Series(probability).rank(method="first"), bins, labels=False)
    frame = pd.DataFrame({"decil": order.to_numpy() + 1, "xg": probability, "gol": outcome})
    return (
        frame.groupby("decil").agg(n=("gol", "size"), xg_medio=("xg", "mean"), taxa_gol=("gol", "mean")).reset_index()
    )


# ------------------------------------------------------------------------------------------------------ nível 2


def match_xg(shots: pd.DataFrame, xg: pd.Series, games: pd.DataFrame) -> pd.DataFrame:
    """xG por lado e jogo; jogo excluído, sem previsão (2018) ou com chute de lado desconhecido fica nulo."""
    scored = shots.assign(xg=xg)
    predicted_seasons = scored.loc[scored["xg"].notna(), "season"].unique()
    sums = scored.pivot_table(index="match_key", columns="team_side", values="xg", aggfunc="sum", fill_value=0.0)
    readable = games[
        ~games["excluded"] & (games["unknown_side_shots"].fillna(0) == 0) & games["season"].isin(predicted_seasons)
    ]
    result = pd.DataFrame({"match_id": readable["match_key"].to_numpy()})
    for side in ("home", "away"):
        column = sums[side] if side in sums else pd.Series(dtype=float)
        result[f"xg_{side}"] = result["match_id"].map(column).fillna(0.0)
    return result


def decayed_features(gold: pd.DataFrame, readings: pd.DataFrame, stat: str, half_life: float) -> pd.DataFrame:
    """`log_{stat}_{for|against}_{home|away}` antes de cada jogo encerrado do gold (estado da véspera)."""
    alpha = 1.0 - 0.5 ** (1.0 / half_life)
    finished = gold[gold["status"] == MatchStatus.FINISHED.value].merge(
        readings[["match_id", f"{stat}_home", f"{stat}_away"]], on="match_id", how="left"
    )
    finished = finished.sort_values(["match_date", "match_id"])
    state: dict[tuple[str, str], float] = {}
    rows: list[dict[str, object]] = []
    for _, date_matches in finished.groupby("match_date", sort=True):
        updates: list[tuple[tuple[str, str], float]] = []
        for match in date_matches.itertuples(index=False):
            home, away = str(match.home_id), str(match.away_id)
            row: dict[str, object] = {"match_id": match.match_id}
            for side, club in (("home", home), ("away", away)):
                for direction in ("for", "against"):
                    value = state.get((club, direction))
                    row[f"log_{stat}_{direction}_{side}"] = np.log(value) if value and value > 0 else np.nan
            made_home, made_away = getattr(match, f"{stat}_home"), getattr(match, f"{stat}_away")
            if pd.notna(made_home) and pd.notna(made_away):
                updates += [
                    ((home, "for"), float(made_home)),
                    ((home, "against"), float(made_away)),
                    ((away, "for"), float(made_away)),
                    ((away, "against"), float(made_home)),
                ]
            rows.append(row)
        for key, observed in updates:
            previous = state.get(key)
            state[key] = observed if previous is None else previous + alpha * (observed - previous)
    return pd.DataFrame(rows)


def assemble(by_half_life: Mapping[float, pd.DataFrame], stat: str, h_for: float, h_against: float) -> pd.DataFrame:
    made = by_half_life[h_for][["match_id", f"log_{stat}_for_home", f"log_{stat}_for_away"]]
    conceded = by_half_life[h_against][["match_id", f"log_{stat}_against_home", f"log_{stat}_against_away"]]
    return made.merge(conceded, on="match_id", how="outer")


# ----------------------------------------------------------------------------------------------- métricas pareadas


def extended_losses(predictions: pd.DataFrame) -> dict[str, np.ndarray]:
    """Perdas por jogo: 1X2, placar, SG (log loss e Brier) por mando e desvio de Poisson do xG por mando."""
    losses = per_match_losses(predictions)
    home_goals = predictions["home_goals"].to_numpy(dtype=np.float64)
    away_goals = predictions["away_goals"].to_numpy(dtype=np.float64)
    for side, conceded, goals in (("home", away_goals, home_goals), ("away", home_goals, away_goals)):
        probability = predictions[f"p_{side}_clean_sheet"].to_numpy(dtype=np.float64)
        losses[f"cs_{side}_brier"] = (probability - (conceded == 0)) ** 2
        rate = predictions[f"xg_{side}"].to_numpy(dtype=np.float64)
        losses[f"xg_dev_{side}"] = 2 * (
            np.where(goals > 0, goals * np.log(np.maximum(goals, 1) / rate), 0.0) - (goals - rate)
        )
    return losses


PAIRED_METRICS = (
    "1x2",
    "score",
    "cs_home",
    "cs_home_brier",
    "cs_away",
    "cs_away_brier",
    "xg_dev_home",
    "xg_dev_away",
)


def paired_extended(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    seasons: Iterable[int],
    metrics: Sequence[str] = PAIRED_METRICS,
    n_resamples: int = 2000,
    seed: int = SEED,
) -> dict[str, float]:
    """Diferença pareada (candidato − referência) e IC 95% por reamostragem dos mesmos jogos."""
    left = reference[reference["season"].isin(list(seasons))].reset_index(drop=True)
    right = candidate.set_index("match_id").loc[left["match_id"]].reset_index()
    left_losses, right_losses = extended_losses(left), extended_losses(right)
    generator = np.random.default_rng(seed)
    draws = generator.integers(0, len(left), (n_resamples, len(left)))
    result: dict[str, float] = {"n": float(len(left))}
    for metric in metrics:
        difference = right_losses[metric] - left_losses[metric]
        means = difference[draws].mean(axis=1)
        result[f"{metric}_mean"] = float(difference.mean())
        result[f"{metric}_ci_low"], result[f"{metric}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result


def verdict(test: Mapping[str, float], season_2026: Mapping[str, float], eligible: bool) -> tuple[str, dict[str, bool]]:
    """Regra pré-registrada (ver notebook). `test`/`season_2026`: saídas de `paired_extended` contra `SOG (3, 8)`."""
    gains = {metric: test[f"{metric}_mean"] <= -0.001 and test[f"{metric}_ci_high"] < 0 for metric in ("1x2", "score")}
    other = {"1x2": "score", "score": "1x2"}
    qualifying = [metric for metric, ok in gains.items() if ok and test[f"{other[metric]}_mean"] <= 0]
    sg_worse = any(
        test[f"{metric}_ci_low"] > 0 or (metric in ("cs_home", "cs_away") and test[f"{metric}_mean"] > 0.001)
        for metric in ("cs_home", "cs_home_brier", "cs_away", "cs_away_brier")
    )
    confirmed_2026 = bool(qualifying) and all(season_2026[f"{metric}_mean"] < 0 for metric in qualifying)
    checks = {
        "elegivel_na_validacao": eligible,
        "ganho_consistente_no_teste": bool(qualifying),
        "sem_piora_sg": not sg_worse,
        "direcao_confirmada_2026": confirmed_2026,
    }
    if all(checks.values()):
        return "APROVADA", checks
    if not eligible or (test["1x2_mean"] >= 0 and test["score_mean"] >= 0):
        return "REJEITADA", checks
    return "PRECISA_REFINO", checks
