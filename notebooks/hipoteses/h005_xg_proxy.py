"""H005 — proxy de xG por finalizações (SHOT/SOG da ESPN pela soma de atletas), card #93. Código de PESQUISA.

Uso da ESPN autorizado pelo dono (2026-12-07) só para pesquisa e cálculo interno do modelo; dados brutos em
`data/raw/espn_shots/` (fora do Git).

Features (por time, antes de cada jogo): média com decaimento exponencial (meia-vida `h` jogos) das finalizações e
finalizações no alvo feitas e sofridas nos jogos **de datas anteriores** (lote por data, estado da véspera). Jogo
sem leitura da ESPN (nulo) não entra na média: nunca vira 0. Time sem nenhum jogo anterior com leitura fica com
feature nula, imputada no ajuste com a média do **treino** daquela temporada (nada do teste entra na imputação).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from brasileirao.contracts import MatchStatus
from brasileirao.prediction import goals_model as goals_module
from brasileirao.prediction.goals_model import GoalsModel
from brasileirao.prediction.metrics import log_loss, outcome_index
from brasileirao.validation.backtest import observed_score_probabilities

STATS = ("shots", "sog")
BASE_HOME, BASE_AWAY = ("elo_diff", "ad_log_home"), ("elo_diff", "ad_log_away")
EXTRA = {
    "sog": (("log_sog_for_home", "log_sog_against_away"), ("log_sog_for_away", "log_sog_against_home")),
    "shots": (("log_shots_for_home", "log_shots_against_away"), ("log_shots_for_away", "log_shots_against_home")),
}
VARIANTS = {"sog": ("sog",), "shots": ("shots",), "shots_sog": ("shots", "sog")}
# Nomes da ESPN de temporadas antigas fora do cadastro e dos aliases de `espn_shots.py` (H004b cobriu 2022–2026).
# Só pesquisa: cada nome aponta para um `club_id` que existe em `data/reference/clubs.csv` (conferido no notebook).
H005_ALIASES = {"Gremio Barueri": "gremio-barueri", "Guarani SP": "guarani", "América (MG)": "america-mg"}


def register_feature_sets() -> None:
    """Acrescenta, só neste processo, os conjuntos de variáveis da pesquisa ao dicionário do modelo de gols."""
    for name, stats in VARIANTS.items():
        home = BASE_HOME + tuple(column for stat in stats for column in EXTRA[stat][0])
        away = BASE_AWAY + tuple(column for stat in stats for column in EXTRA[stat][1])
        goals_module.FEATURE_SETS[f"h005_{name}"] = (home, away)
    for stat in STATS:
        for column in EXTRA[stat][0] + EXTRA[stat][1]:
            goals_module.FEATURE_SCALES[column] = 1.0


def load_espn(root: Path, years: Iterable[int]) -> pd.DataFrame:
    """Uma linha por evento da ESPN com clubes e finalizações (soma de atletas) dos dois lados."""
    frames = []
    for year in years:
        events_path, shots_path = root / f"events_{year}.csv", root / f"team_shots_{year}.csv"
        if not shots_path.exists():
            continue
        events = pd.read_csv(events_path, dtype={"event_id": str})
        shots = pd.read_csv(shots_path, dtype={"event_id": str})
        missing = shots["club_id"].isna()
        shots.loc[missing, "club_id"] = shots.loc[missing, "espn_team_name"].map(H005_ALIASES)
        home = shots[shots["side"] == "home"].set_index("event_id")
        away = shots[shots["side"] == "away"].set_index("event_id")
        joined = home[["club_id", "athlete_shots", "athlete_shots_on_target"]].join(
            away[["club_id", "athlete_shots", "athlete_shots_on_target"]], lsuffix="_home", rsuffix="_away", how="inner"
        )
        joined = joined.join(events.set_index("event_id")[["kickoff_utc"]], how="left").reset_index()
        frames.append(joined)
    espn = pd.concat(frames, ignore_index=True)
    espn["kickoff_date"] = (
        pd.to_datetime(espn["kickoff_utc"], utc=True)
        .dt.tz_convert("America/Sao_Paulo")
        .dt.tz_localize(None)
        .dt.normalize()
    )
    return espn.rename(
        columns={
            "athlete_shots_home": "shots_home",
            "athlete_shots_away": "shots_away",
            "athlete_shots_on_target_home": "sog_home",
            "athlete_shots_on_target_away": "sog_away",
        }
    )


@dataclass
class MatchLink:
    linked: pd.DataFrame
    unmatched_espn: int
    ambiguous: int


def link_to_gold(espn: pd.DataFrame, gold: pd.DataFrame, max_days: int = 30) -> MatchLink:
    """Casa cada evento da ESPN com o jogo do gold de mesmo mandante e visitante e data mais próxima (≤ max_days)."""
    finished = gold[gold["status"] == MatchStatus.FINISHED.value][["match_id", "home_id", "away_id", "match_date"]]
    candidates = espn.dropna(subset=["club_id_home", "club_id_away"]).merge(
        finished, left_on=["club_id_home", "club_id_away"], right_on=["home_id", "away_id"], how="inner"
    )
    candidates["gap"] = (candidates["match_date"] - candidates["kickoff_date"]).dt.days.abs()
    candidates = candidates[candidates["gap"] <= max_days].sort_values(["event_id", "gap"])
    best = candidates.drop_duplicates("event_id")
    ambiguous = int(best["match_id"].duplicated(keep=False).sum())
    best = best.drop_duplicates("match_id", keep=False)
    unmatched = int(espn["event_id"].nunique() - best["event_id"].nunique())
    columns = ["match_id", "event_id", "shots_home", "shots_away", "sog_home", "sog_away"]
    return MatchLink(best[columns].reset_index(drop=True), unmatched, ambiguous)


def shot_features(gold: pd.DataFrame, linked: pd.DataFrame, half_life: float) -> pd.DataFrame:
    """Features pré-jogo por partida encerrada do gold (log da média com decaimento; nulo sem histórico)."""
    alpha = 1.0 - 0.5 ** (1.0 / half_life)
    finished = gold[gold["status"] == MatchStatus.FINISHED.value].merge(linked, on="match_id", how="left")
    finished = finished.sort_values(["match_date", "match_id"])
    state: dict[tuple[str, str], float] = {}
    rows: list[dict[str, object]] = []
    for _, date_matches in finished.groupby("match_date", sort=True):
        updates: list[tuple[tuple[str, str], float]] = []
        for match in date_matches.itertuples(index=False):
            home, away = str(match.home_id), str(match.away_id)
            row: dict[str, object] = {"match_id": match.match_id}
            for stat in STATS:
                for side, club in (("home", home), ("away", away)):
                    for direction in ("for", "against"):
                        value = state.get((club, f"{stat}_{direction}"))
                        row[f"log_{stat}_{direction}_{side}"] = np.log(value) if value and value > 0 else np.nan
                made_home, made_away = getattr(match, f"{stat}_home"), getattr(match, f"{stat}_away")
                if pd.notna(made_home) and pd.notna(made_away):
                    updates += [
                        ((home, f"{stat}_for"), float(made_home)),
                        ((home, f"{stat}_against"), float(made_away)),
                        ((away, f"{stat}_for"), float(made_away)),
                        ((away, f"{stat}_against"), float(made_home)),
                    ]
            rows.append(row)
        for key, observed in updates:
            previous = state.get(key)
            state[key] = observed if previous is None else previous + alpha * (observed - previous)
    return pd.DataFrame(rows)


def _impute(training: pd.DataFrame, test: pd.DataFrame, columns: Sequence[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    means = training[list(columns)].mean()
    return training.fillna(dict(means)), test.fillna(dict(means))


def walk_forward(
    features: pd.DataFrame,
    seasons: Iterable[int],
    feature_set: str,
    first_training_season: int,
    window: int = 10,
) -> pd.DataFrame:
    """Probabilidades fora da amostra: temporada S treina com max(S − window, first_training_season) a S − 1."""
    home_columns, away_columns = goals_module.FEATURE_SETS[feature_set]
    extra = [column for column in dict.fromkeys(home_columns + away_columns) if column.startswith("log_")]
    frames = []
    for season in seasons:
        lower = max(first_training_season, season - window)
        training = features[(features["season"] >= lower) & (features["season"] < season)]
        test = features[features["season"] == season]
        training, test = _impute(training, test, extra) if extra else (training, test)
        model = GoalsModel.fit(training, feature_set, dixon_coles=True, goal_dispersion=True)
        matrices = model.score_probabilities(test)
        probabilities = model.outcome_probabilities(test)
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
                    "missing_extra": test[extra].isna().any(axis=1).to_numpy() if extra else False,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def match_losses(predictions: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    outcomes = outcome_index(
        predictions["home_goals"].to_numpy(dtype=np.int64), predictions["away_goals"].to_numpy(dtype=np.int64)
    )
    probabilities = predictions[["p_home", "p_draw", "p_away"]].to_numpy()
    one_x_two = -np.log(np.clip(probabilities[np.arange(len(outcomes)), outcomes], 1e-15, 1.0))
    score = -np.log(np.clip(predictions["p_observed_score"].to_numpy(dtype=np.float64), 1e-12, 1.0))
    return one_x_two, score


def summarize(predictions: pd.DataFrame, seasons: Iterable[int]) -> dict[str, float]:
    subset = predictions[predictions["season"].isin(list(seasons))]
    outcomes = outcome_index(
        subset["home_goals"].to_numpy(dtype=np.int64), subset["away_goals"].to_numpy(dtype=np.int64)
    )
    _, score = match_losses(subset)
    return {
        "n": len(subset),
        "log_loss_1x2": log_loss(subset[["p_home", "p_draw", "p_away"]].to_numpy(), outcomes),
        "log_loss_score": float(score.mean()),
    }


def paired_difference(
    reference: pd.DataFrame, candidate: pd.DataFrame, seasons: Iterable[int], n_resamples: int = 2000, seed: int = 2027
) -> dict[str, float]:
    """Diferença pareada (candidato − referência), média e IC 95% por reamostragem de jogos, para 1X2 e placar."""
    left = reference[reference["season"].isin(list(seasons))].set_index("match_id")
    right = candidate.set_index("match_id").loc[left.index]
    left_1x2, left_score = match_losses(left.reset_index())
    right_1x2, right_score = match_losses(right.reset_index())
    generator = np.random.default_rng(seed)
    result: dict[str, float] = {"n": float(len(left))}
    for name, difference in (("1x2", right_1x2 - left_1x2), ("score", right_score - left_score)):
        draws = generator.integers(0, len(difference), (n_resamples, len(difference)))
        means = difference[draws].mean(axis=1)
        result[f"{name}_mean"] = float(difference.mean())
        result[f"{name}_ci_low"], result[f"{name}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result
