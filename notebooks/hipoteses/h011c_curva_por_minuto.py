"""H011c — curva de ritmo minuto a minuto na Variante C (card cerebro-operacao#89). PESQUISA.

Protocolo pré-registrado em `docs/methodology/validation.md` (seção H011, commit `893444e`). Compara a Variante C da
`main` (curva nos pontos 15/30/45/60/75, interpolação linear, piso de 0,01 no 95) com a mesma Variante C usando uma
fração restante por minuto inteiro. Leitura dos eventos, regra de jogo utilizável, λ pré-jogo e métricas: as do H011
(`h011_ao_vivo.py`). Só agregados saem daqui (B1).

Uso: python notebooks/hipoteses/h011c_curva_por_minuto.py  (escreve `h011c_resultados.json` ao lado)
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "src")]

import h011_ao_vivo as h  # noqa: E402
from h005b_sog_cartola import walk_forward_full  # noqa: E402

from brasileirao.data_pipeline.ingest import read_matches  # noqa: E402
from brasileirao.pipeline import load_model_config  # noqa: E402
from brasileirao.validation.backtest import compute_features  # noqa: E402

SEED = h.SEED
CHECKPOINTS = h.CHECKPOINTS
MAIN_MINUTES = tuple(range(1, 90))
LAST_FULL_MINUTE = 89
FLOOR = h.MIN_REMAINING_FRACTION
VARIANTS = ("C_atual", "C_completa")
TEST, S2026 = range(2022, 2026), range(2026, 2027)
TOLERANCE = 0.001


# ------------------------------------------------------------------------------------------------------- curvas


def checkpoint_table(curve: h.GoalCurve) -> list[tuple[float, float]]:
    """Pontos da C atual: 0 → 1,0; 15…75 da curva empírica; 95 → piso. Interpolação linear entre eles."""
    points = [(0.0, 1.0)]
    points += [(float(minute), curve.remaining(h.checkpoint_key(minute))) for minute in CHECKPOINTS]
    points.append((h.MATCH_MINUTES, FLOOR))
    return points


def minute_table(curve: h.GoalCurve) -> list[tuple[float, float]]:
    """C completa: 0 → 1,0; 1…89 pela regra do checkpoint do H011; 90…95 linear do 89 até o piso no 95."""
    points = [(0.0, 1.0)]
    points += [(float(minute), curve.remaining(h.checkpoint_key(minute))) for minute in range(1, LAST_FULL_MINUTE + 1)]
    last = points[-1][1]
    for minute in range(LAST_FULL_MINUTE + 1, int(h.MATCH_MINUTES) + 1):
        share = last + (FLOOR - last) * (minute - LAST_FULL_MINUTE) / (h.MATCH_MINUTES - LAST_FULL_MINUTE)
        points.append((float(minute), share))
    return points


def interpolate(points: Sequence[tuple[float, float]], minute: float) -> float:
    xs = np.array([point[0] for point in points])
    ys = np.array([point[1] for point in points])
    value = float(np.interp(min(max(minute, 0.0), h.MATCH_MINUTES), xs, ys))
    return max(FLOOR, value)


def key_minute(key: float) -> float:
    """Minuto do relógio ao vivo para uma chave de evento: acréscimo do 1º tempo fica no 45, o do 2º no 90."""
    return h.linear_elapsed(key)


@dataclass(frozen=True)
class Fitted:
    tables: dict[str, list[tuple[float, float]]]
    factors: dict[str, h.RedFactors]
    training_games: int


class TableCurve:
    """Adaptador para `h.fit_red_factors`: fração restante numa chave = tabela no minuto do relógio ao vivo."""

    def __init__(self, points: Sequence[tuple[float, float]]) -> None:
        self.points = list(points)

    def remaining(self, key: float) -> float:
        return interpolate(self.points, key_minute(key))


def fit_season(events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, season: int) -> Fitted:
    usable = games[games["usable"]]
    training_games = usable[usable["season"] < season]
    training_events = events_data[events_data["match_id"].isin(training_games["match_id"])]
    curve = h.fit_curve(training_events)
    tables = {"C_atual": checkpoint_table(curve), "C_completa": minute_table(curve)}
    factors = {
        name: h.fit_red_factors(training_events, training_games, rates, TableCurve(points))  # type: ignore[arg-type]
        for name, points in tables.items()
    }
    return Fitted(tables, factors, len(training_games))


# ------------------------------------------------------------------------------------------------------ previsão


def rates_at(
    minute: float, state: Mapping[str, int], rate_home: float, rate_away: float,
    points: Sequence[tuple[float, float]], factors: h.RedFactors,
) -> tuple[float, float]:
    fraction = interpolate(points, minute)
    home, away = rate_home * fraction, rate_away * fraction
    balance = int(np.sign(state["reds_home"] - state["reds_away"]))
    if balance > 0:
        home, away = home * factors.down, away * factors.up
    elif balance < 0:
        home, away = home * factors.up, away * factors.down
    return home, away


def losses_from_rates(
    home_rate: float, away_rate: float, state: Mapping[str, int], final_home: int, final_away: int
) -> tuple[float, float]:
    home_pmf, away_pmf = h._poisson(home_rate), h._poisson(away_rate)
    grid = np.outer(home_pmf, away_pmf)
    lead = state["goals_home"] - state["goals_away"]
    difference = np.subtract.outer(np.arange(h.MAX_GOALS + 1), np.arange(h.MAX_GOALS + 1)) + lead
    probabilities = np.array([grid[difference > 0].sum(), grid[difference == 0].sum(), grid[difference < 0].sum()])
    probabilities = probabilities / probabilities.sum()
    final_difference = final_home - final_away
    outcome = 0 if final_difference > 0 else 1 if final_difference == 0 else 2
    left_home, left_away = final_home - state["goals_home"], final_away - state["goals_away"]
    score = home_pmf[min(left_home, h.MAX_GOALS)] * away_pmf[min(left_away, h.MAX_GOALS)]
    return float(-np.log(max(probabilities[outcome], 1e-15))), float(-np.log(max(score, 1e-15)))


def evaluate(
    events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, seasons: Iterable[int],
    minutes: Sequence[int] = (*MAIN_MINUTES, 90),
) -> tuple[pd.DataFrame, dict[int, Fitted]]:
    usable = games[games["usable"]]
    by_match = dict(tuple(events_data.groupby("match_id")))
    empty = events_data.iloc[0:0]
    lookup = rates.set_index("match_id")
    rows: list[dict[str, Any]] = []
    fitted: dict[int, Fitted] = {}
    for season in seasons:
        item = fit_season(events_data, games, rates, season)
        fitted[season] = item
        for game in usable[usable["season"] == season].itertuples(index=False):
            game_events = by_match.get(game.match_id, empty)
            rate_home = float(lookup.at[game.match_id, "xg_home"])
            rate_away = float(lookup.at[game.match_id, "xg_away"])
            for minute in minutes:
                state = h.state_at(game_events, h.checkpoint_key(minute))
                for variant in VARIANTS:
                    home, away = rates_at(
                        minute, state, rate_home, rate_away, item.tables[variant], item.factors[variant]
                    )
                    ll_1x2, ll_score = losses_from_rates(home, away, state, int(game.home_goals), int(game.away_goals))
                    rows.append({"match_id": game.match_id, "season": season, "minute": minute, "variant": variant,
                                 "ll_1x2": ll_1x2, "ll_score": ll_score})
    return pd.DataFrame(rows), fitted


def paired(
    losses: pd.DataFrame, seasons: Iterable[int], minutes: Iterable[int], n_resamples: int = 2000, seed: int = SEED
) -> dict[str, float]:
    """C completa − C atual, média por jogo nos minutos dados; IC 95% por reamostragem de jogos."""
    subset = losses[losses["season"].isin(list(seasons)) & losses["minute"].isin(list(minutes))]
    per_game = subset.groupby(["variant", "match_id"])[["ll_1x2", "ll_score"]].mean()
    left, right = per_game.loc["C_atual"].sort_index(), per_game.loc["C_completa"].sort_index()
    draws = np.random.default_rng(seed).integers(0, len(left), (n_resamples, len(left)))
    result: dict[str, float] = {"n_jogos": float(len(left))}
    for metric in ("ll_1x2", "ll_score"):
        difference = (right[metric] - left[metric]).to_numpy()
        means = difference[draws].mean(axis=1)
        result[f"{metric}_atual"] = float(left[metric].mean())
        result[f"{metric}_completa"] = float(right[metric].mean())
        result[f"{metric}_delta"] = float(difference.mean())
        result[f"{metric}_ci_low"], result[f"{metric}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result


def verdict(test: Mapping[str, float], season_2026: Mapping[str, float]) -> tuple[str, dict[str, bool]]:
    checks = {
        f"{label}_{metric}": block[f"{metric}_delta"] <= TOLERANCE
        for label, block in (("teste", test), ("2026", season_2026))
        for metric in ("ll_1x2", "ll_score")
    }
    return ("APROVADA" if all(checks.values()) else "REJEITADA"), checks


# ----------------------------------------------------------------------------------------------------- sanidades


def sanity_training(events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame,
                    fitted: Mapping[int, Fitted]) -> float:
    """Corromper eventos das temporadas ≥ S não muda tabelas nem κ de S."""
    rng = np.random.default_rng(SEED)
    gap = 0.0
    for season in (2023, 2026):
        corrupted = events_data.copy()
        future = corrupted["season"] >= season
        corrupted.loc[future, "key"] = rng.permutation(corrupted.loc[future, "key"].to_numpy())
        corrupted.loc[future, "side"] = rng.permutation(corrupted.loc[future, "side"].to_numpy())
        again = fit_season(corrupted, games, rates, season)
        for variant in VARIANTS:
            original = np.array(fitted[season].tables[variant])
            gap = max(gap, float(np.abs(original - np.array(again.tables[variant])).max()))
            a, b = fitted[season].factors[variant], again.factors[variant]
            gap = max(gap, abs(a.down - b.down), abs(a.up - b.up))
    return gap


def sanity_state(events_data: pd.DataFrame, games: pd.DataFrame, fitted: Mapping[int, Fitted]) -> float:
    """Embaralhar eventos posteriores a m não muda as taxas previstas em m."""
    rng = np.random.default_rng(SEED)
    ids = games.loc[games["usable"] & (games["season"] >= 2022), "match_id"].sample(200, random_state=7)
    by_match = dict(tuple(events_data.groupby("match_id")))
    item = fitted[2026]
    gap = 0.0
    for match_id in ids:
        game_events = by_match.get(match_id, events_data.iloc[0:0])
        for minute in (*MAIN_MINUTES, 90):
            key = h.checkpoint_key(minute)
            shuffled = game_events.copy()
            later = shuffled["key"] > key
            shuffled.loc[later, "side"] = rng.permutation(shuffled.loc[later, "side"].to_numpy())
            shuffled.loc[later, "kind"] = rng.permutation(shuffled.loc[later, "kind"].to_numpy())
            for variant in VARIANTS:
                args = (1.4, 1.1, item.tables[variant], item.factors[variant])
                a = rates_at(minute, h.state_at(game_events, key), *args)
                b = rates_at(minute, h.state_at(shuffled, key), *args)
                gap = max(gap, abs(a[0] - b[0]), abs(a[1] - b[1]))
    return gap


# --------------------------------------------------------------------------------------------------------- main


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(output: Path = HERE / "h011c_resultados.json") -> dict[str, Any]:
    raw = ROOT / "data/raw/espn_shots/raw"
    games_table = ROOT / "data/raw/espn_shots/tables/games_commentary_2018_2026.parquet"
    gold_path = ROOT / "data/gold/matches_model.csv"
    matches = read_matches(gold_path)
    config = load_model_config(ROOT / "data/gold")
    data = h.load_events(raw, games_table, matches)
    events_data, games = data.events, data.games
    features = compute_features(matches, config.rating_params)
    rates = walk_forward_full(features, range(2018, 2027), "elo_attack_defense", first_training_season=2006)
    missing_rates = int((~games.loc[games["usable"], "match_id"].isin(rates["match_id"])).sum())

    losses, fitted = evaluate(events_data, games, rates, range(2022, 2027))
    blocks = {
        "teste_2022_2025": paired(losses, TEST, MAIN_MINUTES),
        "amostra_2026": paired(losses, S2026, MAIN_MINUTES),
    }
    informative = {
        "teste_checkpoints_15_75": paired(losses, TEST, CHECKPOINTS),
        "teste_minuto_90": paired(losses, TEST, (90,)),
        "amostra_2026_checkpoints_15_75": paired(losses, S2026, CHECKPOINTS),
        "amostra_2026_minuto_90": paired(losses, S2026, (90,)),
    }
    by_band = {
        f"teste_{start}_{end}": paired(losses, TEST, range(start, end + 1))
        for start, end in ((1, 14), (16, 29), (31, 44), (46, 59), (61, 74), (76, 89))
    }
    result, checks = verdict(blocks["teste_2022_2025"], blocks["amostra_2026"])
    fit_2026 = fitted[2026]
    digest = hashlib.sha256()
    summaries = sorted(raw.glob("summary_*.json"))
    for path in summaries:
        digest.update(path.read_bytes())
    report = {
        "protocolo": "docs/methodology/validation.md, seção H011 (pré-registro 893444e)",
        "proveniencia": {
            "code_commit": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                                          text=True, check=False).stdout.strip(),
            "espn_summaries": len(summaries),
            "espn_summaries_sha256_concat": digest.hexdigest(),
            "games_table_sha256": _sha(games_table),
            "serie_a_gold_sha256": _sha(gold_path),
            "seed": SEED,
        },
        "qualidade": {
            "jogos": len(games), "utilizaveis": int(games["usable"].sum()),
            "utilizaveis_sem_lambda": missing_rates,
        },
        "sanidades": {
            "treino_sem_futuro": sanity_training(events_data, games, rates, fitted),
            "estado_sem_futuro": sanity_state(events_data, games, fitted),
        },
        "principal_minutos_1_89": blocks,
        "informativo": informative,
        "teste_por_faixa": by_band,
        "veredito": {"resultado": result, **checks},
        "ajuste_2026": {
            "treino_jogos": fit_2026.training_games,
            "C_completa_por_minuto": [round(share, 6) for _, share in fit_2026.tables["C_completa"]],
            "C_atual_pontos": [[minute, round(share, 6)] for minute, share in fit_2026.tables["C_atual"]],
            "kappa": {name: {"menos": f.down, "mais": f.up} for name, f in fit_2026.factors.items()},
        },
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(main()["veredito"], ensure_ascii=False))
