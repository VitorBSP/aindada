"""H002 — Elo unificado Série A + Série B (card #88). Código de PESQUISA, fora do pacote publicado.

Linha de base (produção `cmp-elo-ad-0.3.0`): quem sobe para a A entra com a força média de quem desceu
(`RatingEngine.start_season`). Variante: a A e a B são processadas juntas, em ordem de data; na virada de
temporada, cada recém-chegado entra com

    entrada = média de quem saiu + δ + β · (rating na outra divisão − média dos recém-chegados nessa divisão)

para Elo, ataque e defesa (δ só no Elo). Com β = 0 e δ = 0 a variante é idêntica à linha de base (teste no
notebook). A Série B recebe a mesma regra para quem cai da A (β igual, sem δ).

Anti-vazamento: a virada de temporada de uma divisão acontece no primeiro jogo dela; nesse instante a outra
divisão só processou jogos de datas anteriores (lote por data, estado da véspera).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import RatingParams
from brasileirao.contracts import MatchStatus
from brasileirao.frame_values import as_int
from brasileirao.prediction.goals_model import GoalsModel
from brasileirao.prediction.metrics import binary_brier, log_loss, outcome_index
from brasileirao.ratings.history import ClubRating, RatingEngine, season_clubs_from_fixtures
from brasileirao.simulation.engine import SeasonSimulator
from brasileirao.validation.backtest import (
    actual_final_order,
    season_checkpoints,
    training_window,
    walk_forward_predictions,
)

FEATURE_SET = "elo_attack_defense"


@dataclass(frozen=True)
class CrossDivision:
    beta: float = 0.0
    delta: float = 0.0


class LinkedEngine(RatingEngine):
    """RatingEngine cujos recém-chegados podem herdar a força relativa medida na outra divisão."""

    def __init__(self, params: RatingParams, cross: CrossDivision, apply_delta: bool) -> None:
        super().__init__(params)
        self.cross = cross
        self.apply_delta = apply_delta
        self.other: LinkedEngine | None = None
        self.newcomers_by_season: dict[int, frozenset[str]] = {}

    def start_season(self, season: int, clubs: Iterable[str]) -> None:
        clubs_in_season = frozenset(clubs)
        previous_clubs = self.state.season_clubs
        elo_params = self.params.elo
        ad_params = self.params.attack_defense
        existing = self.state.ratings
        leavers = [existing[club] for club in previous_clubs - clubs_in_season if club in existing]
        if leavers:
            prior = ClubRating(
                elo=float(np.mean([rating.elo for rating in leavers])) + elo_params.promoted_offset,
                attack=float(np.mean([rating.attack for rating in leavers])),
                defense=float(np.mean([rating.defense for rating in leavers])),
                form=0.0,
            )
        else:
            prior = ClubRating(elo=elo_params.initial_rating, attack=0.0, defense=0.0, form=0.0)
        newcomers = [club for club in clubs_in_season if not (club in previous_clubs and club in existing)]
        if previous_clubs:
            self.newcomers_by_season[season] = frozenset(newcomers)
        entries = self._newcomer_entries(newcomers, prior, bool(previous_clubs))
        season_ratings: dict[str, ClubRating] = {}
        for club in clubs_in_season:
            season_ratings[club] = existing[club] if club not in entries else entries[club]
        mean_elo = float(np.mean([rating.elo for rating in season_ratings.values()]))
        mean_attack = float(np.mean([rating.attack for rating in season_ratings.values()]))
        mean_defense = float(np.mean([rating.defense for rating in season_ratings.values()]))
        keep_elo = 1.0 - elo_params.season_regression
        keep_ad = 1.0 - ad_params.season_regression
        for club, rating in season_ratings.items():
            existing[club] = ClubRating(
                elo=elo_params.initial_rating + (rating.elo - mean_elo) * keep_elo,
                attack=(rating.attack - mean_attack) * keep_ad,
                defense=(rating.defense - mean_defense) * keep_ad,
                form=rating.form * keep_ad,
            )
        self.state.base += mean_attack - mean_defense
        self.state.season = season
        self.state.season_clubs = clubs_in_season

    def _newcomer_entries(self, newcomers: list[str], prior: ClubRating, has_history: bool) -> dict[str, ClubRating]:
        delta = self.cross.delta if (self.apply_delta and has_history) else 0.0
        entries = {club: replace(prior, elo=prior.elo + delta) for club in newcomers}
        other = self.other
        if other is None or self.cross.beta == 0.0 or not has_history:
            return entries
        known = [club for club in newcomers if club in other.state.ratings]
        if not known:
            return entries
        other_ratings = [other.state.ratings[club] for club in known]
        mean_elo = float(np.mean([rating.elo for rating in other_ratings]))
        mean_attack = float(np.mean([rating.attack for rating in other_ratings]))
        mean_defense = float(np.mean([rating.defense for rating in other_ratings]))
        beta = self.cross.beta
        for club, rating in zip(known, other_ratings, strict=True):
            entries[club] = ClubRating(
                elo=prior.elo + delta + beta * (rating.elo - mean_elo),
                attack=prior.attack + beta * (rating.attack - mean_attack),
                defense=prior.defense + beta * (rating.defense - mean_defense),
                form=0.0,
            )
        return entries


def _batch(date_matches: pd.DataFrame) -> list[tuple[str, str, int, int]]:
    return [
        (str(match.home_id), str(match.away_id), as_int(match.home_goals), as_int(match.away_goals))
        for match in date_matches.itertuples(index=False)
    ]


@dataclass
class LinkedRun:
    serie_a: LinkedEngine
    serie_b: LinkedEngine
    features: pd.DataFrame


def run_linked(
    matches_a: pd.DataFrame,
    matches_b: pd.DataFrame,
    params_a: RatingParams,
    params_b: RatingParams,
    cross: CrossDivision,
    clubs_a: Mapping[int, Iterable[str]],
    clubs_b: Mapping[int, Iterable[str]],
    use_b: bool = True,
) -> LinkedRun:
    """Processa A e B (encerradas) juntas por data. Devolve os dois motores e as features pré-jogo da A."""
    serie_a = LinkedEngine(params_a, cross, apply_delta=True)
    serie_b = LinkedEngine(params_b, CrossDivision(beta=cross.beta, delta=0.0), apply_delta=False)
    serie_a.other, serie_b.other = serie_b, serie_a
    tagged = [matches_a.assign(division="A")]
    if use_b:
        tagged.append(matches_b.assign(division="B"))
    stream = pd.concat(tagged, ignore_index=True).sort_values(["match_date", "division", "match_id"])
    feature_rows: list[dict[str, object]] = []
    for match_date, date_matches in stream.groupby("match_date", sort=True):
        for division, engine, clubs in (("B", serie_b, clubs_b), ("A", serie_a, clubs_a)):
            division_matches = date_matches[date_matches["division"] == division]
            if division_matches.empty:
                continue
            for season, season_matches in division_matches.groupby("season"):
                season_number = int(str(season))
                if engine.state.season != season_number:
                    engine.start_season(season_number, clubs[season_number])
                if division == "A":
                    for match in season_matches.itertuples(index=False):
                        feature_rows.append(
                            {
                                "match_id": match.match_id,
                                "season": season_number,
                                "match_date": match.match_date,
                                "round": match.round,
                                "home_id": match.home_id,
                                "away_id": match.away_id,
                                "home_goals": as_int(match.home_goals),
                                "away_goals": as_int(match.away_goals),
                                **engine.pre_match_features(str(match.home_id), str(match.away_id)),
                            }
                        )
                engine.process_batch(_batch(season_matches))
        serie_a.state.last_match_date = pd.Timestamp(str(match_date)).date()
    return LinkedRun(serie_a, serie_b, pd.DataFrame(feature_rows))


def finished(matches: pd.DataFrame, reference_date: date | None = None) -> pd.DataFrame:
    keep = matches["status"] == MatchStatus.FINISHED.value
    if reference_date is not None:
        keep &= matches["match_date"].dt.date <= reference_date
    return matches.loc[keep]


@dataclass(frozen=True)
class Experiment:
    matches_a: pd.DataFrame
    matches_b: pd.DataFrame
    params_a: RatingParams
    params_b: RatingParams

    @property
    def clubs_a(self) -> dict[int, frozenset[str]]:
        return season_clubs_from_fixtures(self.matches_a)

    @property
    def clubs_b(self) -> dict[int, frozenset[str]]:
        return season_clubs_from_fixtures(self.matches_b)

    def run(self, cross: CrossDivision, reference_date: date | None = None, use_b: bool = True) -> LinkedRun:
        return run_linked(
            finished(self.matches_a, reference_date),
            finished(self.matches_b, reference_date),
            self.params_a,
            self.params_b,
            cross,
            self.clubs_a,
            self.clubs_b,
            use_b,
        )

    def newcomers(self) -> dict[int, frozenset[str]]:
        clubs = self.clubs_a
        return {season: clubs[season] - clubs[season - 1] for season in clubs if season - 1 in clubs}

    def predictions(self, cross: CrossDivision, seasons: Iterable[int], use_b: bool = True) -> pd.DataFrame:
        linked = self.run(cross, use_b=use_b)
        predictions = walk_forward_predictions(
            linked.features, list(seasons), FEATURE_SET, dixon_coles=True, goal_dispersion=True
        )
        meta = linked.features[["match_id", "round", "home_id", "away_id"]]
        merged = predictions.merge(meta, on="match_id", how="left")
        newcomers = self.newcomers()
        merged["involves_newcomer"] = [
            home in newcomers.get(season, frozenset()) or away in newcomers.get(season, frozenset())
            for season, home, away in zip(merged["season"], merged["home_id"], merged["away_id"], strict=True)
        ]
        return merged


def match_log_losses(predictions: pd.DataFrame) -> np.ndarray:
    outcomes = outcome_index(
        predictions["home_goals"].to_numpy(dtype=np.int64), predictions["away_goals"].to_numpy(dtype=np.int64)
    )
    probabilities = predictions[["p_home", "p_draw", "p_away"]].to_numpy()
    observed = probabilities[np.arange(len(outcomes)), outcomes]
    return np.asarray(-np.log(np.clip(observed, 1e-15, 1.0)), dtype=np.float64)


def newcomer_mask(predictions: pd.DataFrame, max_round: int = 10) -> np.ndarray:
    return (predictions["involves_newcomer"] & (predictions["round"] <= max_round)).to_numpy()


def summarize(predictions: pd.DataFrame, seasons: Iterable[int], max_round: int = 10) -> dict[str, float]:
    subset = predictions[predictions["season"].isin(list(seasons))]
    outcomes = outcome_index(
        subset["home_goals"].to_numpy(dtype=np.int64), subset["away_goals"].to_numpy(dtype=np.int64)
    )
    probabilities = subset[["p_home", "p_draw", "p_away"]].to_numpy()
    mask = newcomer_mask(subset, max_round)
    return {
        "n_global": len(subset),
        "log_loss_global": log_loss(probabilities, outcomes),
        "n_newcomer_r1_10": int(mask.sum()),
        "log_loss_newcomer_r1_10": log_loss(probabilities[mask], outcomes[mask]),
    }


def paired_bootstrap(
    baseline: pd.DataFrame, variant: pd.DataFrame, mask: np.ndarray, n_resamples: int = 2000, seed: int = 2027
) -> dict[str, float]:
    """Diferença (variante − linha de base) do log loss nos mesmos jogos, com IC de 95% por reamostragem."""
    ordered = variant.set_index("match_id").loc[baseline["match_id"]].reset_index()
    difference = (match_log_losses(ordered) - match_log_losses(baseline))[mask]
    generator = np.random.default_rng(seed)
    means = np.array(
        [difference[generator.integers(0, len(difference), len(difference))].mean() for _ in range(n_resamples)]
    )
    low, high = np.percentile(means, [2.5, 97.5])
    return {
        "mean_difference": float(difference.mean()),
        "ci95_low": float(low),
        "ci95_high": float(high),
        "n": len(difference),
    }


def relegation_checkpoint(
    experiment: Experiment,
    cross: CrossDivision,
    rules_template: SeasonRules,
    season: int,
    round_number: int,
    n_simulations: int,
    seed: int,
    full_features: pd.DataFrame,
    use_b: bool = True,
) -> dict[str, Any]:
    """Brier de rebaixamento (e do subconjunto de recém-chegados) no corte da rodada, ratings fixos.

    `full_features` só alimenta o treino do modelo de gols com temporadas < `season` (training_window).
    """
    checkpoint = season_checkpoints(experiment.matches_a, [season], [round_number])[0]
    linked = experiment.run(cross, checkpoint.reference_date, use_b=use_b)
    engine = linked.serie_a
    if engine.state.season != season:
        engine.start_season(season, experiment.clubs_a[season])
    training = training_window(full_features, season, 10, 2006)
    model = GoalsModel.fit(training, FEATURE_SET, goal_dispersion=True)
    rules = replace(rules_template, season=season)
    season_matches = experiment.matches_a[experiment.matches_a["season"] == season]
    simulator = SeasonSimulator(
        season_matches, checkpoint.reference_date, engine.state, model, experiment.params_a, rules
    )
    result = simulator.run(n_simulations, seed, False)
    club_ids = list(result.club_ids)
    order = actual_final_order(season_matches, rules)
    n_clubs = len(club_ids)
    actual_position = np.array([order.index(club) for club in club_ids])
    relegated = (actual_position >= n_clubs - 4).astype(float)
    probability = (result.positions >= n_clubs - 4).mean(axis=0)
    newcomer_set = experiment.newcomers().get(season, frozenset())
    is_newcomer = np.array([club in newcomer_set for club in club_ids])
    return {
        "season": season,
        "round": round_number,
        "reference_date": checkpoint.reference_date.isoformat(),
        "relegation_brier": binary_brier(probability, relegated),
        "relegation_brier_newcomers": binary_brier(probability[is_newcomer], relegated[is_newcomer]),
    }
