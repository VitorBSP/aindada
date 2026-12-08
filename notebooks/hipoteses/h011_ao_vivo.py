"""H011 — modo ao vivo: ritmo de gols por minuto e efeito do cartão vermelho (card cerebro-operacao#89). PESQUISA.

Modelo atual do navegador (`apps/web/assets/live-round.js`, `league-live.js`): gols que faltam ~ Poisson independente
com os gols esperados do modelo × fração restante `max(0,01, (95 − min(m, 95)) / 95)`, com `m = 45` no intervalo;
sem efeito de expulsão.

Eventos: `keyEvents` dos `summary` da ESPN já em cache (sem requisição nova). Gol = `scoringPlay`; gol contra vem com
o time beneficiado (conferido no H010a). Vermelho = `Red Card` (inclui segundo amarelo). Uso da ESPN autorizado pelo
dono (2026-12-07) só para pesquisa; termos `[não lido]`. Nenhum nome ou ID sai daqui: o lado é `home`/`away`.

Tempo: cada evento vira uma chave ordenável `período·100 + minuto-base + acréscimo/100` (45'+2' do 1º tempo = 45,02;
47' do 2º tempo = 147,00). O checkpoint `m` inclui os eventos com minuto-base ≤ m do seu tempo (m = 45 é o intervalo,
com os acréscimos do 1º tempo).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SEED = 2027
CHECKPOINTS = (15, 30, 45, 60, 75)
MATCH_MINUTES = 95.0
MIN_REMAINING_FRACTION = 0.01
MAX_GOALS = 15
CLOCK = re.compile(r"^(\d+)'(?:\+(\d+)')?$")
VARIANTS = ("atual", "A_ritmo", "B_vermelho", "C_ritmo_vermelho")


def event_key(period: int, base: int, added: int) -> float:
    return 100.0 * (period - 1) + base + added / 100.0


def checkpoint_key(minute: int) -> float:
    """Último instante incluído no checkpoint (45 = intervalo, com os acréscimos do 1º tempo)."""
    return event_key(1, minute, 99) if minute <= 45 else event_key(2, minute, 99)


def linear_elapsed(key: float) -> float:
    """Minuto do relógio do modelo atual (acréscimo do 1º tempo fica em 45; teto de 95)."""
    if key < 100:
        return min(float(int(key)), 45.0)
    return min(float(int(key - 100)), MATCH_MINUTES)


def linear_remaining(key: float) -> float:
    return max(MIN_REMAINING_FRACTION, (MATCH_MINUTES - linear_elapsed(key)) / MATCH_MINUTES)


def checkpoint_linear_remaining(minute: int) -> float:
    return max(MIN_REMAINING_FRACTION, (MATCH_MINUTES - min(minute, MATCH_MINUTES)) / MATCH_MINUTES)


# ------------------------------------------------------------------------------------------------------- eventos


def _sides(summary: Mapping[str, Any]) -> dict[str, str]:
    competition = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    return {str(item.get("id")): str(item.get("homeAway")) for item in competition.get("competitors") or []}


def parse_events(summary: Mapping[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Gols e vermelhos com lado e chave de tempo; devolve também quantos eventos ficaram sem relógio ou lado."""
    sides = _sides(summary)
    events: list[dict[str, Any]] = []
    unreadable = 0
    for item in summary.get("keyEvents") or []:
        kind_text = str((item.get("type") or {}).get("text", ""))
        is_goal = bool(item.get("scoringPlay"))
        is_red = kind_text == "Red Card"
        if not (is_goal or is_red):
            continue
        match = CLOCK.match(str((item.get("clock") or {}).get("displayValue", "")))
        period = (item.get("period") or {}).get("number")
        side = sides.get(str((item.get("team") or {}).get("id")))
        if match is None or period not in (1, 2) or side not in ("home", "away"):
            unreadable += 1
            continue
        base, added = int(match.group(1)), int(match.group(2) or 0)
        events.append(
            {
                "kind": "goal" if is_goal else "red",
                "side": side,
                "period": int(period),
                "base_minute": base,
                "added": added,
                "key": event_key(int(period), base, added),
            }
        )
    return events, unreadable


@dataclass(frozen=True)
class EventData:
    events: pd.DataFrame
    games: pd.DataFrame


def load_events(raw_dir: Path, games_table: Path, gold: pd.DataFrame) -> EventData:
    """Eventos de todos os jogos com `summary` e a conferência dos gols com o placar oficial do gold."""
    games = pd.read_parquet(games_table)
    games = games[games["has_summary"].astype(bool)][["season", "event_id", "match_key"]].copy()
    rows: list[dict[str, Any]] = []
    unreadable: dict[str, int] = {}
    for game in games.itertuples(index=False):
        summary = json.loads((raw_dir / f"summary_{game.event_id}.json").read_text(encoding="utf-8"))
        events, missing = parse_events(summary)
        unreadable[game.match_key] = missing
        rows.extend({"match_id": game.match_key, "season": int(game.season), **event} for event in events)
    events_data = pd.DataFrame(rows)
    official = gold.set_index("match_id")[["home_goals", "away_goals", "status"]]
    games = games.rename(columns={"match_key": "match_id"}).join(official, on="match_id")
    goals = events_data[events_data["kind"] == "goal"].groupby(["match_id", "side"]).size().unstack(fill_value=0)
    reds = events_data[events_data["kind"] == "red"].groupby(["match_id", "side"]).size().unstack(fill_value=0)
    for side in ("home", "away"):
        games[f"event_goals_{side}"] = games["match_id"].map(goals.get(side, pd.Series(dtype=int))).fillna(0)
        games[f"reds_{side}"] = games["match_id"].map(reds.get(side, pd.Series(dtype=int))).fillna(0).astype(int)
    games["unreadable_events"] = games["match_id"].map(unreadable).fillna(0).astype(int)
    games["goals_match"] = (games["event_goals_home"] == games["home_goals"]) & (
        games["event_goals_away"] == games["away_goals"]
    )
    games["usable"] = games["goals_match"] & (games["unreadable_events"] == 0) & (games["status"] == "finished")
    return EventData(events_data, games)


# ------------------------------------------------------------------------------------------- fatores (só treino)


@dataclass(frozen=True)
class GoalCurve:
    """Fração acumulada de gols até cada chave de tempo, estimada em jogos de treino."""

    keys: np.ndarray

    def share_until(self, key: float) -> float:
        return float(np.searchsorted(self.keys, key, side="right") / len(self.keys))

    def remaining(self, key: float) -> float:
        return max(MIN_REMAINING_FRACTION, 1.0 - self.share_until(key))


def fit_curve(events_data: pd.DataFrame) -> GoalCurve:
    keys = np.sort(events_data.loc[events_data["kind"] == "goal", "key"].to_numpy(dtype=float))
    return GoalCurve(keys)


@dataclass(frozen=True)
class RedFactors:
    down: float
    up: float
    goals_down: int
    goals_up: int
    exposure_down: float
    exposure_up: float


def _remaining_fn(curve: GoalCurve | None):
    return curve.remaining if curve is not None else linear_remaining


def red_intervals(game_events: pd.DataFrame, side: str, remaining) -> list[tuple[int, float, int]]:
    """Intervalos (estado, fração de gols esperada, gols do lado) entre vermelhos; estado = sinal(vermelhos próprios −
    do adversário): +1 com um a menos, −1 com um a mais, 0 igual."""
    reds = game_events[game_events["kind"] == "red"].sort_values("key")
    goals = game_events[(game_events["kind"] == "goal") & (game_events["side"] == side)]["key"].to_numpy()
    cuts = [0.0, *reds["key"].tolist(), 1e9]
    intervals = []
    own = other = 0
    for index in range(len(cuts) - 1):
        if index > 0:
            red_side = reds.iloc[index - 1]["side"]
            own, other = (own + 1, other) if red_side == side else (own, other + 1)
        start, end = cuts[index], cuts[index + 1]
        share_start = 1.0 if index == 0 else remaining(start)
        share_end = 0.0 if end >= 1e9 else remaining(end)
        state = int(np.sign(own - other))
        scored = int(((goals > start) & (goals <= end)).sum()) if index > 0 else int((goals <= end).sum())
        intervals.append((state, max(share_start - share_end, 0.0), scored))
    return intervals


def fit_red_factors(
    events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, curve: GoalCurve | None
) -> RedFactors:
    """Fator = gols observados ÷ gols esperados (λ pré-jogo × fração de tempo) no estado, em jogos de treino."""
    remaining = _remaining_fn(curve)
    observed = {1: 0, -1: 0}
    expected = {1: 0.0, -1: 0.0}
    with_red = games[(games["reds_home"] + games["reds_away"]) > 0]
    by_match = dict(tuple(events_data.groupby("match_id")))
    lookup = rates.set_index("match_id")
    for game in with_red.itertuples(index=False):
        game_events = by_match[game.match_id]
        for side in ("home", "away"):
            rate = float(lookup.at[game.match_id, f"xg_{side}"])
            for state, share, scored in red_intervals(game_events, side, remaining):
                if state:
                    observed[state] += scored
                    expected[state] += rate * share
    return RedFactors(
        down=observed[1] / expected[1] if expected[1] else 1.0,
        up=observed[-1] / expected[-1] if expected[-1] else 1.0,
        goals_down=observed[1],
        goals_up=observed[-1],
        exposure_down=expected[1],
        exposure_up=expected[-1],
    )


# ------------------------------------------------------------------------------------------------------ previsão


def state_at(game_events: pd.DataFrame, key: float) -> dict[str, int]:
    """Placar e vermelhos por lado até a chave do checkpoint (só eventos com chave ≤ key)."""
    seen = game_events[game_events["key"] <= key]
    state = {}
    for side in ("home", "away"):
        state[f"goals_{side}"] = int(((seen["kind"] == "goal") & (seen["side"] == side)).sum())
        state[f"reds_{side}"] = int(((seen["kind"] == "red") & (seen["side"] == side)).sum())
    return state


def _poisson(rate: float) -> np.ndarray:
    goals = np.arange(MAX_GOALS + 1)
    log_pmf = goals * np.log(max(rate, 1e-12)) - rate - np.cumsum(np.r_[0.0, np.log(goals[1:])])
    return np.exp(log_pmf)


def remaining_rates(
    variant: str,
    minute: int,
    state: Mapping[str, int],
    rate_home: float,
    rate_away: float,
    curve: GoalCurve | None,
    factors: RedFactors | None,
) -> tuple[float, float]:
    if variant in ("A_ritmo", "C_ritmo_vermelho"):
        assert curve is not None
        fraction = curve.remaining(checkpoint_key(minute))
    else:
        fraction = checkpoint_linear_remaining(minute)
    home, away = rate_home * fraction, rate_away * fraction
    if variant in ("B_vermelho", "C_ritmo_vermelho"):
        assert factors is not None
        balance = int(np.sign(state["reds_home"] - state["reds_away"]))
        if balance > 0:
            home, away = home * factors.down, away * factors.up
        elif balance < 0:
            home, away = home * factors.up, away * factors.down
    return home, away


def checkpoint_losses(
    variant: str,
    minute: int,
    state: Mapping[str, int],
    rate_home: float,
    rate_away: float,
    final_home: int,
    final_away: int,
    curve: GoalCurve | None,
    factors: RedFactors | None,
) -> dict[str, float]:
    """Log loss do 1X2 final e do placar restante exato no checkpoint, mais P(≥ 1 gol restante) e gols esperados."""
    home_rate, away_rate = remaining_rates(variant, minute, state, rate_home, rate_away, curve, factors)
    home_pmf, away_pmf = _poisson(home_rate), _poisson(away_rate)
    grid = np.outer(home_pmf, away_pmf)
    lead = state["goals_home"] - state["goals_away"]
    difference = np.subtract.outer(np.arange(MAX_GOALS + 1), np.arange(MAX_GOALS + 1)) + lead
    probabilities = np.array([grid[difference > 0].sum(), grid[difference == 0].sum(), grid[difference < 0].sum()])
    probabilities = probabilities / probabilities.sum()
    final_difference = final_home - final_away
    outcome = 0 if final_difference > 0 else 1 if final_difference == 0 else 2
    left_home, left_away = final_home - state["goals_home"], final_away - state["goals_away"]
    score_probability = home_pmf[min(left_home, MAX_GOALS)] * away_pmf[min(left_away, MAX_GOALS)]
    return {
        "ll_1x2": float(-np.log(max(probabilities[outcome], 1e-15))),
        "ll_score": float(-np.log(max(score_probability, 1e-15))),
        "p_more_goals": float(1.0 - home_pmf[0] * away_pmf[0]),
        "more_goals": float(left_home + left_away > 0),
        "expected_left": home_rate + away_rate,
        "observed_left": float(left_home + left_away),
    }


def evaluate(
    events_data: pd.DataFrame,
    games: pd.DataFrame,
    rates: pd.DataFrame,
    seasons: Iterable[int],
    variants: Sequence[str] = VARIANTS,
) -> tuple[pd.DataFrame, dict[int, dict[str, Any]]]:
    """Perdas por jogo × checkpoint × variante; fatores da temporada S só com jogos utilizáveis de temporadas < S."""
    usable = games[games["usable"]]
    by_match = dict(tuple(events_data.groupby("match_id")))
    empty = events_data.iloc[0:0]
    lookup = rates.set_index("match_id")
    rows: list[dict[str, Any]] = []
    fitted: dict[int, dict[str, Any]] = {}
    for season in seasons:
        training_games = usable[usable["season"] < season]
        training_events = events_data[events_data["match_id"].isin(training_games["match_id"])]
        curve = fit_curve(training_events)
        factors = {
            "B_vermelho": fit_red_factors(training_events, training_games, rates, None),
            "C_ritmo_vermelho": fit_red_factors(training_events, training_games, rates, curve),
        }
        fitted[season] = {"curve": curve, "factors": factors, "training_games": len(training_games)}
        for game in usable[usable["season"] == season].itertuples(index=False):
            game_events = by_match.get(game.match_id, empty)
            rate_home, rate_away = (
                float(lookup.at[game.match_id, "xg_home"]),
                float(lookup.at[game.match_id, "xg_away"]),
            )
            for minute in CHECKPOINTS:
                state = state_at(game_events, checkpoint_key(minute))
                red_before = state["reds_home"] + state["reds_away"] > 0
                for variant in variants:
                    losses = checkpoint_losses(
                        variant,
                        minute,
                        state,
                        rate_home,
                        rate_away,
                        int(game.home_goals),
                        int(game.away_goals),
                        curve,
                        factors.get(variant),
                    )
                    rows.append(
                        {
                            "match_id": game.match_id,
                            "season": season,
                            "minute": minute,
                            "variant": variant,
                            "red_before": red_before,
                            **losses,
                        }
                    )
    return pd.DataFrame(rows), fitted


# ------------------------------------------------------------------------------------------------------ métricas


def pooled(losses: pd.DataFrame, variant: str, seasons: Iterable[int], minute: int | None = None) -> pd.DataFrame:
    """Perda por jogo: média dos 5 checkpoints (ou um checkpoint)."""
    subset = losses[(losses["variant"] == variant) & losses["season"].isin(list(seasons))]
    if minute is not None:
        subset = subset[subset["minute"] == minute]
    return subset.groupby("match_id")[["ll_1x2", "ll_score"]].mean().sort_index()


def paired(
    losses: pd.DataFrame,
    variant: str,
    seasons: Iterable[int],
    minute: int | None = None,
    n_resamples: int = 2000,
    seed: int = SEED,
    reference: str = "atual",
) -> dict[str, float]:
    """Diferença pareada por jogo (variante − referência), média e IC 95% por reamostragem de jogos."""
    left, right = pooled(losses, reference, seasons, minute), pooled(losses, variant, seasons, minute)
    right = right.loc[left.index]
    generator = np.random.default_rng(seed)
    draws = generator.integers(0, len(left), (n_resamples, len(left)))
    result: dict[str, float] = {"n_jogos": float(len(left))}
    for metric in ("ll_1x2", "ll_score"):
        difference = (right[metric] - left[metric]).to_numpy()
        means = difference[draws].mean(axis=1)
        result[f"{metric}_mean"] = float(difference.mean())
        result[f"{metric}_ci_low"], result[f"{metric}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result


def verdict(
    validation: Mapping[str, float], test: Mapping[str, float], season_2026: Mapping[str, float]
) -> tuple[str, dict[str, bool]]:
    """Regra pré-registrada (ver notebook), sobre a média dos 5 checkpoints, contra o modelo atual."""
    eligible = validation["ll_1x2_mean"] <= 0 and validation["ll_score_mean"] <= 0
    other = {"ll_1x2": "ll_score", "ll_score": "ll_1x2"}
    qualifying = [
        metric
        for metric in other
        if test[f"{metric}_mean"] <= -0.001 and test[f"{metric}_ci_high"] < 0 and test[f"{other[metric]}_mean"] <= 0
    ]
    confirmed = bool(qualifying) and all(season_2026[f"{metric}_mean"] < 0 for metric in qualifying)
    checks = {"elegivel_na_validacao": eligible, "ganho_no_teste": bool(qualifying), "direcao_2026": confirmed}
    if all(checks.values()):
        return "APROVADA", checks
    if not eligible or (test["ll_1x2_mean"] >= 0 and test["ll_score_mean"] >= 0):
        return "REJEITADA", checks
    return "PRECISA_REFINO", checks
