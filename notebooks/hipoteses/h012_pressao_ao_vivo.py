"""H012 — pressão em jogo no ao vivo (card cerebro-operacao#190). PESQUISA.

Protocolo pré-registrado em `docs/methodology/validation.md` (seção H012, commit `738014d`). Referência R: a `h011c` da
`main` (`ad9fe27`), com curva por minuto e κ re-estimados em walk-forward; a D2 do H011d só age no acréscimo, fora dos
checkpoints. P1 e P2 multiplicam a taxa restante de R por exp(β · x), com x a pressão até o checkpoint.

Só agregados saem daqui (B1). Uso: python notebooks/hipoteses/h012_pressao_ao_vivo.py
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "src")]

import h011_ao_vivo as h  # noqa: E402
import h011c_curva_por_minuto as c  # noqa: E402
from h005b_sog_cartola import walk_forward_full  # noqa: E402

from brasileirao.data_pipeline.ingest import read_matches  # noqa: E402
from brasileirao.pipeline import load_model_config  # noqa: E402
from brasileirao.validation.backtest import compute_features  # noqa: E402

SEED = h.SEED
CHECKPOINTS = h.CHECKPOINTS
VALIDATION, TEST, S2026 = range(2019, 2022), range(2022, 2026), range(2026, 2027)
PARSIMONY = 0.001
RAW = ROOT / "data/raw/espn_shots/raw"
GAMES_TABLE = ROOT / "data/raw/espn_shots/tables/games_commentary_2018_2026.parquet"
GOLD = ROOT / "data/gold/matches_model.csv"

GOALS = {"Goal", "Goal - Header", "Goal - Volley", "Goal - Free-kick", "Penalty - Scored"}
ON_TARGET = {"Shot On Target", "Penalty - Saved"} | GOALS
SHOTS = ON_TARGET | {
    "Shot Off Target",
    "Shot Blocked",
    "Shot Hit Woodwork",
    "Penalty - Missed",
    "Penalty - Hit Woodwork",
}
CORNER = "Corner Awarded"
CORNER_TEXT = re.compile(r"^Corner,\s*(.+?)\.\s*Conceded by\s*(.+?)\.?\s*$")
FEATURES = {"P1": ("sot",), "P2": ("shot", "sot", "corner")}
VARIANTS = ("R", "P1", "P2")


# --------------------------------------------------------------------------------------------------- lances


def _names(summary: Mapping[str, Any]) -> dict[str, str]:
    competitors = ((summary.get("header") or {}).get("competitions") or [{}])[0].get("competitors") or []
    names: dict[str, str] = {}
    for item in competitors:
        team = item.get("team") or {}
        for key in ("displayName", "shortDisplayName", "name", "location"):
            if team.get(key):
                names[str(team[key])] = str(item.get("homeAway"))
    return names


def _rosters(summary: Mapping[str, Any]) -> dict[str, set[str]]:
    sides: dict[str, set[str]] = {"home": set(), "away": set()}
    for item in summary.get("rosters") or []:
        side = str(item.get("homeAway"))
        if side in sides:
            sides[side] |= {str((p.get("athlete") or {}).get("displayName")) for p in item.get("roster") or []}
    return sides


def _corner_side(text: str, names: Mapping[str, str], rosters: Mapping[str, set[str]]) -> str | None:
    match = CORNER_TEXT.match(text.strip())
    if not match:
        return None
    team, conceded = match.group(1).strip(), match.group(2).strip()
    if team in names:
        return names[team]
    holders = [side for side, players in rosters.items() if conceded in players]
    if len(holders) == 1:
        return "away" if holders[0] == "home" else "home"
    return None


def parse_pressure(summary: Mapping[str, Any]) -> tuple[list[dict[str, Any]], Counter[str]]:
    """Finalizações, chutes no gol e escanteios com lado e chave de tempo; e a contagem do que ficou de fora."""
    names, rosters = _names(summary), _rosters(summary)
    rows: list[dict[str, Any]] = []
    dropped: Counter[str] = Counter()
    for entry in summary.get("commentary") or []:
        play = entry.get("play") or {}
        kind = str((play.get("type") or {}).get("text") or "")
        if kind not in SHOTS and kind != CORNER:
            continue
        clock = h.CLOCK.match(str((play.get("clock") or {}).get("displayValue", "")))
        period = (play.get("period") or {}).get("number")
        if clock is None or period not in (1, 2):
            dropped["sem_relogio"] += 1
            continue
        if kind == CORNER:
            side = _corner_side(str(entry.get("text") or play.get("text") or ""), names, rosters)
        else:
            side = names.get(str((play.get("team") or {}).get("displayName")))
        if side not in ("home", "away"):
            dropped["sem_lado_" + ("escanteio" if kind == CORNER else "finalizacao")] += 1
            continue
        rows.append(
            {
                "side": side,
                "key": h.event_key(int(period), int(clock.group(1)), int(clock.group(2) or 0)),
                "shot": int(kind in SHOTS),
                "sot": int(kind in ON_TARGET),
                "corner": int(kind == CORNER),
            }
        )
    return rows, dropped


def load_pressure(games_table: Path, raw: Path) -> tuple[pd.DataFrame, set[str], Counter[str]]:
    games = pd.read_parquet(games_table)
    rows: list[dict[str, Any]] = []
    with_commentary: set[str] = set()
    dropped: Counter[str] = Counter()
    for game in games[games["has_summary"].astype(bool)].itertuples(index=False):
        summary = json.loads((raw / f"summary_{game.event_id}.json").read_text(encoding="utf-8"))
        if not summary.get("commentary"):
            continue
        with_commentary.add(game.match_key)
        events, missing = parse_pressure(summary)
        dropped.update(missing)
        rows.extend({"match_id": game.match_key, "season": int(game.season), **event} for event in events)
    return pd.DataFrame(rows), with_commentary, dropped


# ------------------------------------------------------------------------------------------------ estado


def pressure_at(game_pressure: pd.DataFrame, key: float) -> dict[str, dict[str, int]]:
    seen = game_pressure[game_pressure["key"] <= key]
    return {
        side: {name: int(seen.loc[seen["side"] == side, name].sum()) for name in ("shot", "sot", "corner")}
        for side in ("home", "away")
    }


def features(pressure: Mapping[str, Mapping[str, int]], side: str, names: Sequence[str]) -> np.ndarray:
    other = "away" if side == "home" else "home"
    return np.array([np.log((pressure[side][n] + 1) / (pressure[other][n] + 1)) for n in names], dtype=float)


def adjust(
    rate_home: float,
    rate_away: float,
    pressure: Mapping[str, Mapping[str, int]],
    variant: str,
    betas: Mapping[str, np.ndarray],
) -> tuple[float, float]:
    if variant == "R":
        return rate_home, rate_away
    names = FEATURES[variant]
    beta = betas[variant]
    return (
        rate_home * float(np.exp(features(pressure, "home", names) @ beta)),
        rate_away * float(np.exp(features(pressure, "away", names) @ beta)),
    )


# ------------------------------------------------------------------------------------------------- ajuste


def poisson_fit(x: np.ndarray, offset: np.ndarray, y: np.ndarray, iterations: int = 50) -> np.ndarray:
    """Máxima verossimilhança de Poisson com offset (Newton)."""
    beta = np.zeros(x.shape[1])
    for _ in range(iterations):
        mu = np.exp(offset + x @ beta)
        step = np.linalg.solve((x * mu[:, None]).T @ x, x.T @ (y - mu))
        beta = beta + step
        if np.abs(step).max() < 1e-12:
            break
    return beta


def checkpoint_rows(
    events_data: pd.DataFrame,
    pressure_data: pd.DataFrame,
    games: pd.DataFrame,
    rates: pd.DataFrame,
    item: c.Fitted,
    match_ids: Iterable[str],
) -> list[dict[str, Any]]:
    """Por jogo e checkpoint: estado, pressão e taxas de R."""
    events_by = dict(tuple(events_data.groupby("match_id")))
    pressure_by = dict(tuple(pressure_data.groupby("match_id")))
    empty_events, empty_pressure = events_data.iloc[0:0], pressure_data.iloc[0:0]
    lookup = rates.set_index("match_id")
    finals = games.set_index("match_id")
    rows = []
    for match_id in match_ids:
        game_events = events_by.get(match_id, empty_events)
        game_pressure = pressure_by.get(match_id, empty_pressure)
        rate_home, rate_away = float(lookup.at[match_id, "xg_home"]), float(lookup.at[match_id, "xg_away"])
        for minute in CHECKPOINTS:
            key = h.checkpoint_key(minute)
            state = h.state_at(game_events, key)
            r_home, r_away = c.rates_at(
                minute, state, rate_home, rate_away, item.tables["C_completa"], item.factors["C_completa"]
            )
            rows.append(
                {
                    "match_id": match_id,
                    "minute": minute,
                    "state": state,
                    "pressure": pressure_at(game_pressure, key),
                    "r_home": r_home,
                    "r_away": r_away,
                    "final_home": int(finals.at[match_id, "home_goals"]),
                    "final_away": int(finals.at[match_id, "away_goals"]),
                }
            )
    return rows


def fit_betas(rows: Sequence[Mapping[str, Any]]) -> dict[str, np.ndarray]:
    betas = {}
    for variant, names in FEATURES.items():
        x, offset, y = [], [], []
        for row in rows:
            for side, rate, goals in (
                ("home", row["r_home"], row["final_home"] - row["state"]["goals_home"]),
                ("away", row["r_away"], row["final_away"] - row["state"]["goals_away"]),
            ):
                x.append(features(row["pressure"], side, names))
                offset.append(np.log(max(rate, 1e-12)))
                y.append(goals)
        betas[variant] = poisson_fit(np.array(x), np.array(offset), np.array(y, dtype=float))
    return betas


def fit_season(
    events_data: pd.DataFrame, pressure_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, season: int
) -> tuple[c.Fitted, dict[str, np.ndarray]]:
    item = c.fit_season(events_data, games, rates, season)
    training = games.loc[games["evaluable"] & (games["season"] < season), "match_id"]
    return item, fit_betas(checkpoint_rows(events_data, pressure_data, games, rates, item, training))


# ---------------------------------------------------------------------------------------------- avaliação


def evaluate(
    events_data: pd.DataFrame,
    pressure_data: pd.DataFrame,
    games: pd.DataFrame,
    rates: pd.DataFrame,
    seasons: Iterable[int],
) -> tuple[pd.DataFrame, dict[int, tuple[c.Fitted, dict[str, np.ndarray]]]]:
    rows: list[dict[str, Any]] = []
    fitted = {}
    for season in seasons:
        item, betas = fit_season(events_data, pressure_data, games, rates, season)
        fitted[season] = (item, betas)
        ids = games.loc[games["evaluable"] & (games["season"] == season), "match_id"]
        for row in checkpoint_rows(events_data, pressure_data, games, rates, item, ids):
            for variant in VARIANTS:
                home, away = adjust(row["r_home"], row["r_away"], row["pressure"], variant, betas)
                ll_1x2, ll_score = c.losses_from_rates(home, away, row["state"], row["final_home"], row["final_away"])
                rows.append(
                    {
                        "match_id": row["match_id"],
                        "season": season,
                        "minute": row["minute"],
                        "variant": variant,
                        "ll_1x2": ll_1x2,
                        "ll_score": ll_score,
                    }
                )
    return pd.DataFrame(rows), fitted


def per_game(losses: pd.DataFrame, seasons: Iterable[int], minutes: Sequence[int] = CHECKPOINTS) -> pd.DataFrame:
    subset = losses[losses["season"].isin(list(seasons)) & losses["minute"].isin(list(minutes))]
    return subset.groupby(["variant", "match_id"])[["ll_1x2", "ll_score"]].mean()


def paired(
    losses: pd.DataFrame,
    variant: str,
    seasons: Iterable[int],
    minutes: Sequence[int] = CHECKPOINTS,
    n_resamples: int = 2000,
    seed: int = SEED,
) -> dict[str, float]:
    table = per_game(losses, seasons, minutes)
    left, right = table.loc["R"].sort_index(), table.loc[variant].sort_index()
    draws = np.random.default_rng(seed).integers(0, len(left), (n_resamples, len(left)))
    result: dict[str, float] = {"n_jogos": float(len(left))}
    for metric in ("ll_1x2", "ll_score"):
        difference = (right[metric] - left[metric]).to_numpy()
        means = difference[draws].mean(axis=1)
        result[f"{metric}_R"] = float(left[metric].mean())
        result[f"{metric}_{variant}"] = float(right[metric].mean())
        result[f"{metric}_delta"] = float(difference.mean())
        result[f"{metric}_ci_low"], result[f"{metric}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result


def choose(losses: pd.DataFrame) -> tuple[str, dict[str, dict[str, float]]]:
    table = per_game(losses, VALIDATION).groupby("variant").mean()
    summary = {v: {m: float(table.at[v, m]) for m in ("ll_1x2", "ll_score")} for v in VARIANTS}
    chosen = "P2" if summary["P2"]["ll_1x2"] - summary["P1"]["ll_1x2"] <= -PARSIMONY else "P1"
    return chosen, summary


def verdict(test: Mapping[str, float], sample_2026: Mapping[str, float]) -> tuple[str, dict[str, bool]]:
    checks = {
        "teste_1x2_melhora_pelo_menos_0_001": test["ll_1x2_delta"] <= -PARSIMONY,
        "teste_placar_restante_nao_piora": test["ll_score_delta"] <= 0,
        "2026_1x2_nao_piora": sample_2026["ll_1x2_delta"] <= 0,
        "2026_placar_restante_ate_0_001": sample_2026["ll_score_delta"] <= PARSIMONY,
    }
    return ("APROVADA" if all(checks.values()) else "REJEITADA"), checks


# ---------------------------------------------------------------------------------------------- sanidades


def _numbers(item: c.Fitted, betas: Mapping[str, np.ndarray]) -> np.ndarray:
    values = [share for _, share in item.tables["C_completa"]]
    values += [item.factors["C_completa"].down, item.factors["C_completa"].up]
    return np.array(values + [b for v in FEATURES for b in betas[v]], dtype=float)


def sanity_training(
    events_data: pd.DataFrame,
    pressure_data: pd.DataFrame,
    games: pd.DataFrame,
    rates: pd.DataFrame,
    fitted: Mapping[int, tuple[c.Fitted, dict[str, np.ndarray]]],
) -> float:
    rng = np.random.default_rng(SEED)
    gap = 0.0
    for season in (2022, 2026):
        events = events_data.copy()
        future = events["season"] >= season
        for column in ("key", "side"):
            events.loc[future, column] = rng.permutation(events.loc[future, column].to_numpy())
        pressure = pressure_data.copy()
        later = pressure["season"] >= season
        for column in ("key", "side", "shot", "sot", "corner"):
            pressure.loc[later, column] = rng.permutation(pressure.loc[later, column].to_numpy())
        again = fit_season(events, pressure, games, rates, season)
        gap = max(gap, float(np.abs(_numbers(*fitted[season]) - _numbers(*again)).max()))
    return gap


def sanity_state(
    events_data: pd.DataFrame,
    pressure_data: pd.DataFrame,
    games: pd.DataFrame,
    fitted: Mapping[int, tuple[c.Fitted, dict[str, np.ndarray]]],
) -> float:
    rng = np.random.default_rng(SEED)
    ids = games.loc[games["evaluable"] & (games["season"] >= 2022), "match_id"].sample(200, random_state=7)
    events_by = dict(tuple(events_data.groupby("match_id")))
    pressure_by = dict(tuple(pressure_data.groupby("match_id")))
    item, betas = fitted[2026]
    gap = 0.0
    for match_id in ids:
        game_events = events_by.get(match_id, events_data.iloc[0:0])
        game_pressure = pressure_by.get(match_id, pressure_data.iloc[0:0])
        for minute in CHECKPOINTS:
            key = h.checkpoint_key(minute)
            events, pressure = game_events.copy(), game_pressure.copy()
            later = events["key"] > key
            for column in ("side", "kind"):
                events.loc[later, column] = rng.permutation(events.loc[later, column].to_numpy())
            later = pressure["key"] > key
            for column in ("side", "shot", "sot", "corner"):
                pressure.loc[later, column] = rng.permutation(pressure.loc[later, column].to_numpy())
            for variant in VARIANTS:
                rates_ = []
                for game_e, game_p in ((game_events, game_pressure), (events, pressure)):
                    state = h.state_at(game_e, key)
                    base = c.rates_at(minute, state, 1.4, 1.1, item.tables["C_completa"], item.factors["C_completa"])
                    rates_.append(adjust(*base, pressure_at(game_p, key), variant, betas))
                gap = max(gap, abs(rates_[0][0] - rates_[1][0]), abs(rates_[0][1] - rates_[1][1]))
    return gap


# ----------------------------------------------------------------------------------------------------- main


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(output: Path = HERE / "h012_resultados.json") -> dict[str, Any]:
    matches = read_matches(GOLD)
    config = load_model_config(ROOT / "data/gold")
    data = h.load_events(RAW, GAMES_TABLE, matches)
    events_data, games = data.events, data.games
    pressure_data, with_commentary, dropped = load_pressure(GAMES_TABLE, RAW)
    features_data = compute_features(matches, config.rating_params)
    rates = walk_forward_full(features_data, range(2018, 2027), "elo_attack_defense", first_training_season=2006)
    games = games.copy()
    games["evaluable"] = (
        games["usable"] & games["match_id"].isin(with_commentary) & games["match_id"].isin(rates["match_id"])
    )

    losses, fitted = evaluate(events_data, pressure_data, games, rates, range(2019, 2027))
    chosen, validation = choose(losses)
    other = "P2" if chosen == "P1" else "P1"
    compared = {"teste_2022_2025": paired(losses, chosen, TEST), "amostra_2026": paired(losses, chosen, S2026)}
    by_minute = {f"teste_minuto_{m}": paired(losses, chosen, TEST, (m,)) for m in CHECKPOINTS}
    informative = {f"{other}_teste": paired(losses, other, TEST), f"{other}_2026": paired(losses, other, S2026)}
    result, checks = verdict(compared["teste_2022_2025"], compared["amostra_2026"])
    digest = hashlib.sha256()
    summaries = sorted(RAW.glob("summary_*.json"))
    for path in summaries:
        digest.update(path.read_bytes())
    evaluable = games[games["evaluable"]]
    pressure_eval = pressure_data[pressure_data["match_id"].isin(evaluable["match_id"])]
    item_2026, betas_2026 = fitted[2026]
    report = {
        "protocolo": "docs/methodology/validation.md, seção H012 (pré-registro 738014d)",
        "proveniencia": {
            "code_commit": subprocess.run(
                ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
            ).stdout.strip(),
            "espn_summaries": len(summaries),
            "espn_summaries_sha256_concat": digest.hexdigest(),
            "games_table_sha256": _sha(GAMES_TABLE),
            "serie_a_gold_sha256": _sha(GOLD),
            "seed": SEED,
        },
        "qualidade": {
            "jogos": len(games),
            "utilizaveis": int(games["usable"].sum()),
            "avaliaveis": int(games["evaluable"].sum()),
            "utilizaveis_sem_commentary": int((games["usable"] & ~games["match_id"].isin(with_commentary)).sum()),
            "avaliaveis_por_temporada": {str(k): int(v) for k, v in evaluable.groupby("season").size().items()},
            "lances_ignorados": dict(dropped),
            "por_jogo_avaliavel": {
                name: round(float(pressure_eval[name].sum()) / max(len(evaluable), 1), 3)
                for name in ("shot", "sot", "corner")
            },
        },
        "sanidades": {
            "treino_sem_futuro": sanity_training(events_data, pressure_data, games, rates, fitted),
            "estado_sem_futuro": sanity_state(events_data, pressure_data, games, fitted),
        },
        "validacao_2019_2021": validation,
        "escolhida": chosen,
        "escolhida_vs_R": compared,
        "escolhida_vs_R_por_checkpoint_teste": by_minute,
        "informativo_outra_variante": informative,
        "veredito": {"resultado": result, "variante": chosen, **checks},
        "ajuste_2026": {
            "treino_jogos": item_2026.training_games,
            "beta_P1_sot": [round(float(b), 6) for b in betas_2026["P1"]],
            "beta_P2_finalizacao_sot_escanteio": [round(float(b), 6) for b in betas_2026["P2"]],
            "beta_por_temporada": {
                str(season): {v: [round(float(b), 6) for b in fitted[season][1][v]] for v in FEATURES}
                for season in sorted(fitted)
            },
        },
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(main()["veredito"], ensure_ascii=False))
