"""H006b — backtest walk-forward das features de calendário de copas (card #83). Código de PESQUISA.

Linha de base: produção `cmp-elo-ad-0.3.0` (`elo_attack_defense`, Dixon-Coles e dispersão dos gols), treinada com
S−10 a S−1 para a temporada S, como em `walk_forward_predictions`.

Variante (dois estágios, `src/` intacto): os gols esperados da linha de base recebem um fator de calendário

    gols do time T = xG_base(T) · exp(a · f(T) + d · f(adversário))

ajustado por regressão de Poisson com offset `log xG_base` e penalidade L2, nos jogos de treino que têm calendário
(temporadas >= 2013 e < S). `rho` e a dispersão continuam os da linha de base. Sem jogo de treino com calendário
(S = 2013), os coeficientes ficam 0 e a variante é idêntica à linha de base.

Features por time (calendário público, sem placar; `CalendarIndex` do H006):

- `short_rest` = `REST_CAP − min(days_since_last_match, REST_CAP)`; sem jogo anterior conhecido, 0. O teto evita o
  descanso inflado do começo da temporada (estaduais fora da base);
- `cup_next` = 1 se `days_to_next_cup_match <= 3`;
- `pre_knockout` = `is_pre_knockout_window`.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from brasileirao.prediction.calendar_features import LEAGUE_COMPETITION, CalendarIndex, ClubFixture
from brasileirao.prediction.goals_model import GoalsModel, outcome_probabilities, score_matrix
from brasileirao.validation.backtest import observed_score_probabilities, training_window

FEATURE_SET = "elo_attack_defense"
FIRST_CALENDAR_SEASON = 2013
REST_CAP = 7
WINDOW_DAYS = 3
ALPHA = 1e-3
DROPPED_STATUSES = frozenset({"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_ABANDONED", "STATUS_FORFEIT"})
VARIANTS: dict[str, tuple[str, ...]] = {
    "descanso": ("short_rest",),
    "descanso + copa em 3 dias": ("short_rest", "cup_next"),
    "descanso + pré-mata-mata": ("short_rest", "pre_knockout"),
    "descanso + copa em 3 dias + pré-mata-mata": ("short_rest", "cup_next", "pre_knockout"),
}
CALENDAR_COLUMNS = ("short_rest", "cup_next", "pre_knockout")


def _moment(text: object) -> datetime:
    return datetime.fromisoformat(str(text).replace("Z", "+00:00"))


def league_with_kickoff(matches: pd.DataFrame, espn_league: pd.DataFrame) -> pd.DataFrame:
    """Jogos da base (>= 2013) com o horário da ESPN, pela chave (temporada, mandante, visitante)."""
    espn = espn_league[~espn_league["espn_status"].isin(DROPPED_STATUSES)]
    espn = espn.dropna(subset=["home_club_id", "away_club_id"])
    keys = ["season", "home_club_id", "away_club_id"]
    if espn.duplicated(keys).any():
        raise ValueError("chave (temporada, mandante, visitante) repetida na ESPN")
    recent = matches[matches["season"] >= FIRST_CALENDAR_SEASON]
    merged = recent.merge(
        espn[[*keys, "kickoff_utc"]].rename(columns={"kickoff_utc": "espn_kickoff_utc"}),
        left_on=["season", "home_id", "away_id"],
        right_on=keys,
        how="left",
    )
    if merged["espn_kickoff_utc"].isna().any():
        raise ValueError("jogo da base sem horário da ESPN")
    return merged[["match_id", "season", "home_id", "away_id", "espn_kickoff_utc"]]


def calendar_features(league: pd.DataFrame, cups: pd.DataFrame) -> pd.DataFrame:
    """Features de calendário de mandante e visitante por `match_id`. Nenhuma coluna de placar entra aqui."""
    fixtures = [
        ClubFixture(str(row.club_id), _moment(row.kickoff_utc), str(row.competition), bool(row.knockout))
        for row in cups.dropna(subset=["club_id"]).itertuples(index=False)
    ]
    for row in league.itertuples(index=False):
        kickoff = _moment(row.espn_kickoff_utc)
        fixtures.append(ClubFixture(str(row.home_id), kickoff, LEAGUE_COMPETITION))
        fixtures.append(ClubFixture(str(row.away_id), kickoff, LEAGUE_COMPETITION))
    index = CalendarIndex(fixtures)
    records = []
    for row in league.itertuples(index=False):
        kickoff = _moment(row.espn_kickoff_utc)
        record: dict[str, object] = {"match_id": row.match_id}
        for side, club in (("home", row.home_id), ("away", row.away_id)):
            features = index.features(str(club), kickoff, WINDOW_DAYS)
            rest = features.days_since_last_match
            record[f"{side}_short_rest"] = 0 if rest is None else REST_CAP - min(rest, REST_CAP)
            record[f"{side}_cup_next"] = int(
                features.days_to_next_cup_match is not None and features.days_to_next_cup_match <= WINDOW_DAYS
            )
            record[f"{side}_pre_knockout"] = int(features.is_pre_knockout_window)
            record[f"{side}_in_cup_window"] = features.in_cup_window
            record[f"{side}_days_since_last_match"] = rest
        records.append(record)
    return pd.DataFrame(records)


def with_calendar(features: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Features de rating + calendário; jogos sem calendário (< 2013) ficam com zeros e `has_calendar = False`."""
    merged = features.merge(calendar, on="match_id", how="left")
    merged["has_calendar"] = merged["home_cup_next"].notna()
    for side in ("home", "away"):
        for column in CALENDAR_COLUMNS:
            merged[f"{side}_{column}"] = merged[f"{side}_{column}"].fillna(0).astype(float)
        merged[f"{side}_in_cup_window"] = merged[f"{side}_in_cup_window"].fillna(False).astype(bool)
    merged["any_cup_window"] = merged["home_in_cup_window"] | merged["away_in_cup_window"]
    merged["any_pre_knockout"] = (merged["home_pre_knockout"] + merged["away_pre_knockout"]) > 0
    return merged


def _stacked_design(frame: pd.DataFrame, columns: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
    """Linhas do mandante e do visitante empilhadas: [features próprias, features do adversário]."""
    home_own = frame[[f"home_{column}" for column in columns]].to_numpy(dtype=np.float64)
    away_own = frame[[f"away_{column}" for column in columns]].to_numpy(dtype=np.float64)
    return np.hstack([home_own, away_own]), np.hstack([away_own, home_own])


@dataclass(frozen=True)
class CalendarEffect:
    columns: tuple[str, ...]
    own: tuple[float, ...]
    opponent: tuple[float, ...]
    n_training_matches: int

    @property
    def coefficients(self) -> np.ndarray:
        return np.array([*self.own, *self.opponent], dtype=np.float64)

    def multipliers(self, frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        if not self.columns:
            return np.ones(len(frame)), np.ones(len(frame))
        home_design, away_design = _stacked_design(frame, self.columns)
        return np.exp(home_design @ self.coefficients), np.exp(away_design @ self.coefficients)


def fit_calendar_effect(
    training: pd.DataFrame, base_model: GoalsModel, columns: tuple[str, ...], alpha: float = ALPHA
) -> CalendarEffect:
    """Poisson com offset `log xG_base`, objetivo médio + (alpha/2)·||β||² (a mesma escala do `PoissonRegressor`)."""
    rows = training[training["has_calendar"]]
    if not columns or rows.empty:
        return CalendarEffect(columns, (0.0,) * len(columns), (0.0,) * len(columns), 0)
    home_rate, away_rate = base_model.expected_goals(rows)
    home_design, away_design = _stacked_design(rows, columns)
    design = np.vstack([home_design, away_design])
    offset = np.log(np.concatenate([home_rate, away_rate]))
    goals = np.concatenate(
        [rows["home_goals"].to_numpy(dtype=np.float64), rows["away_goals"].to_numpy(dtype=np.float64)]
    )
    n_rows = len(goals)

    def objective(beta: np.ndarray) -> tuple[float, np.ndarray]:
        rate = np.exp(offset + design @ beta)
        value = float(np.sum(rate - goals * np.log(rate)) / n_rows + 0.5 * alpha * beta @ beta)
        gradient = design.T @ (rate - goals) / n_rows + alpha * beta
        return value, gradient

    result = minimize(objective, np.zeros(design.shape[1]), jac=True, method="BFGS", options={"gtol": 1e-10})
    beta = result.x
    size = len(columns)
    return CalendarEffect(
        columns, tuple(float(v) for v in beta[:size]), tuple(float(v) for v in beta[size:]), len(rows)
    )


def _prediction_frame(
    test: pd.DataFrame, season: int, model: GoalsModel, home_rate: np.ndarray, away_rate: np.ndarray
) -> pd.DataFrame:
    matrices = score_matrix(
        home_rate, away_rate, model.rho, model.max_goals, model.draw_inflation, model.goal_dispersion
    )
    probabilities = outcome_probabilities(matrices)
    observed_score, observed_total = observed_score_probabilities(matrices, test)
    return pd.DataFrame(
        {
            "match_id": test["match_id"].to_numpy(),
            "season": season,
            "home_goals": test["home_goals"].to_numpy(),
            "away_goals": test["away_goals"].to_numpy(),
            "p_home": probabilities[:, 0],
            "p_draw": probabilities[:, 1],
            "p_away": probabilities[:, 2],
            "xg_home": home_rate,
            "xg_away": away_rate,
            "p_observed_score": observed_score,
            "p_observed_total": observed_total,
            "p_clean_sheet_home": matrices[:, :, 0].sum(axis=1),
            "p_clean_sheet_away": matrices[:, 0, :].sum(axis=1),
            "any_cup_window": test["any_cup_window"].to_numpy(),
            "any_pre_knockout": test["any_pre_knockout"].to_numpy(),
        }
    )


def walk_forward(
    features: pd.DataFrame, seasons: Iterable[int], variants: dict[str, tuple[str, ...]]
) -> tuple[dict[str, pd.DataFrame], list[dict[str, object]]]:
    """Previsões fora da amostra da linha de base (`""`) e de cada variante, mais os coeficientes por temporada."""
    predictions: dict[str, list[pd.DataFrame]] = {"": [], **{name: [] for name in variants}}
    effects: list[dict[str, object]] = []
    for season in seasons:
        training = training_window(features, season, 10, 2006)
        test = features[features["season"] == season]
        base_model = GoalsModel.fit(training, FEATURE_SET, dixon_coles=True, goal_dispersion=True)
        home_rate, away_rate = base_model.expected_goals(test)
        predictions[""].append(_prediction_frame(test, season, base_model, home_rate, away_rate))
        for name, columns in variants.items():
            effect = fit_calendar_effect(training, base_model, columns)
            if (training["season"] >= season).any():
                raise AssertionError("vazamento: treino do calendário com temporada >= teste")
            home_multiplier, away_multiplier = effect.multipliers(test)
            predictions[name].append(
                _prediction_frame(test, season, base_model, home_rate * home_multiplier, away_rate * away_multiplier)
            )
            effects.append(
                {
                    "season": season,
                    "variant": name,
                    "n_training_matches": effect.n_training_matches,
                    **{f"own_{column}": value for column, value in zip(columns, effect.own, strict=True)},
                    **{f"opp_{column}": value for column, value in zip(columns, effect.opponent, strict=True)},
                }
            )
    return {name: pd.concat(frames, ignore_index=True) for name, frames in predictions.items()}, effects


def _negative_log(probabilities: np.ndarray) -> np.ndarray:
    return np.asarray(-np.log(np.clip(probabilities, 1e-15, 1.0)), dtype=np.float64)


def _poisson_deviance(observed: np.ndarray, rate: np.ndarray) -> np.ndarray:
    ratio = np.where(observed > 0, observed / rate, 1.0)
    return np.asarray(2.0 * (np.where(observed > 0, observed * np.log(ratio), 0.0) - (observed - rate)))


def per_match_losses(predictions: pd.DataFrame) -> pd.DataFrame:
    """Perda por jogo de cada métrica (menor é melhor)."""
    home_goals = predictions["home_goals"].to_numpy(dtype=np.int64)
    away_goals = predictions["away_goals"].to_numpy(dtype=np.int64)
    outcomes = np.where(home_goals > away_goals, 0, np.where(home_goals == away_goals, 1, 2))
    probabilities = predictions[["p_home", "p_draw", "p_away"]].to_numpy()
    observed = probabilities[np.arange(len(outcomes)), outcomes]
    clean_home = (away_goals == 0).astype(float)
    clean_away = (home_goals == 0).astype(float)
    p_home, p_away = predictions["p_clean_sheet_home"].to_numpy(), predictions["p_clean_sheet_away"].to_numpy()
    return pd.DataFrame(
        {
            "log_loss_1x2": _negative_log(observed),
            "log_loss_placar": _negative_log(predictions["p_observed_score"].to_numpy()),
            "brier_sg_casa": (p_home - clean_home) ** 2,
            "log_loss_sg_casa": _negative_log(np.where(clean_home == 1, p_home, 1.0 - p_home)),
            "brier_sg_fora": (p_away - clean_away) ** 2,
            "log_loss_sg_fora": _negative_log(np.where(clean_away == 1, p_away, 1.0 - p_away)),
            "deviance_xg_casa": _poisson_deviance(home_goals.astype(float), predictions["xg_home"].to_numpy()),
            "deviance_xg_fora": _poisson_deviance(away_goals.astype(float), predictions["xg_away"].to_numpy()),
        }
    )


METRICS = (
    "log_loss_1x2",
    "log_loss_placar",
    "brier_sg_casa",
    "log_loss_sg_casa",
    "brier_sg_fora",
    "log_loss_sg_fora",
    "deviance_xg_casa",
    "deviance_xg_fora",
)
SUBSETS = {"global": None, "janela de copa (<= 3 dias)": "any_cup_window", "pré-mata-mata": "any_pre_knockout"}


def subset_mask(predictions: pd.DataFrame, subset: str) -> np.ndarray:
    column = SUBSETS[subset]
    return np.ones(len(predictions), dtype=bool) if column is None else predictions[column].to_numpy(dtype=bool)


def paired_difference(
    baseline: pd.DataFrame, variant: pd.DataFrame, mask: np.ndarray, n_resamples: int = 2000, seed: int = 2027
) -> pd.DataFrame:
    """Δ (variante − linha de base) por métrica nos mesmos jogos, com IC de 95% por bootstrap pareado (por jogo)."""
    if not (baseline["match_id"].to_numpy() == variant["match_id"].to_numpy()).all():
        raise ValueError("previsões desalinhadas")
    difference = (per_match_losses(variant) - per_match_losses(baseline)).to_numpy()[mask]
    generator = np.random.default_rng(seed)
    draws = generator.integers(0, len(difference), (n_resamples, len(difference)))
    means = difference[draws].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5], axis=0)
    return pd.DataFrame(
        {
            "métrica": list(METRICS),
            "n": len(difference),
            "Δ": difference.mean(axis=0),
            "ic95_baixo": low,
            "ic95_alto": high,
        }
    )


def summarize(predictions: pd.DataFrame, seasons: Iterable[int]) -> pd.DataFrame:
    """Média de cada métrica por subconjunto nas temporadas pedidas."""
    period = predictions[predictions["season"].isin(list(seasons))].reset_index(drop=True)
    losses = per_match_losses(period)
    rows = []
    for subset in SUBSETS:
        mask = subset_mask(period, subset)
        rows.append({"subconjunto": subset, "n": int(mask.sum()), **losses[mask].mean().to_dict()})
    return pd.DataFrame(rows)
