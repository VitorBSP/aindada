"""H011d — acréscimos `45+` e `90+` no modo ao vivo (cards cerebro-operacao#206 e #89). PESQUISA.

Protocolo pré-registrado em `docs/methodology/validation.md` (seção H011d, commit `8c947ae`). Referência R0: a `h011c`
da `main` (curva por minuto e κ do H011c, recalculados em walk-forward), com o minuto ao vivo preso em 45 e em 90
durante os acréscimos. D1 e D2 só mudam a fração restante nos pontos `45`, `45+k`, `90` e `90+k`.

Também audita os vermelhos de `scoreboard.details[]` contra os `keyEvents` (card #89), só com contagens.
Só agregados saem daqui (B1). Uso: python notebooks/hipoteses/h011d_acrescimos.py
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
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
import h011c_curva_por_minuto as c  # noqa: E402
from h005b_sog_cartola import walk_forward_full  # noqa: E402

from brasileirao.data_pipeline.ingest import read_matches  # noqa: E402
from brasileirao.pipeline import load_model_config  # noqa: E402
from brasileirao.validation.backtest import compute_features  # noqa: E402

SEED = h.SEED
FLOOR = h.MIN_REMAINING_FRACTION
VARIANTS = ("R0", "D1", "D2")
CANDIDATES = ("D1", "D2")
VALIDATION, TEST, S2026 = range(2019, 2022), range(2022, 2026), range(2026, 2027)
TOLERANCE = 0.001
STOPPAGE_BLOCKS = ("45", "45+", "90", "90+")
CLOCK = re.compile(r"^(\d+)'(?:\+(\d+)')?$")
RAW = ROOT / "data/raw/espn_shots/raw"
GAMES_TABLE = ROOT / "data/raw/espn_shots/tables/games_commentary_2018_2026.parquet"
GOLD = ROOT / "data/gold/matches_model.csv"


# ---------------------------------------------------------------------------------------------- acréscimos


def stoppage_lengths(summary: Mapping[str, Any]) -> tuple[int | None, int | None]:
    """Duração real do acréscimo: o `+k` do relógio de `Halftime` (1º tempo) e de `End Regular Time` (2º tempo)."""
    found: dict[str, int | None] = {"Halftime": None, "End Regular Time": None}
    for item in summary.get("keyEvents") or []:
        kind = str((item.get("type") or {}).get("text", ""))
        if kind in found and found[kind] is None:
            match = CLOCK.match(str((item.get("clock") or {}).get("displayValue", "")))
            if match and int(match.group(1)) in (45, 90):
                found[kind] = int(match.group(2) or 0)
    return found["Halftime"], found["End Regular Time"]


def load_lengths(games_table: Path, raw: Path) -> pd.DataFrame:
    games = pd.read_parquet(games_table)
    rows = []
    for game in games[games["has_summary"].astype(bool)].itertuples(index=False):
        summary = json.loads((raw / f"summary_{game.event_id}.json").read_text(encoding="utf-8"))
        first, second = stoppage_lengths(summary)
        rows.append({"match_id": game.match_key, "season": int(game.season), "L1": first, "L2": second})
    return pd.DataFrame(rows).set_index("match_id")


# ------------------------------------------------------------------------------------------------ pontos


@dataclass(frozen=True)
class Point:
    block: str
    key: float
    live_minute: float
    half: int
    added: int


def game_points(first: int | None, second: int | None) -> list[Point]:
    points = [Point("regular", h.checkpoint_key(minute), float(minute), 0, 0) for minute in range(1, 45)]
    if first is not None:
        points.append(Point("45", h.event_key(1, 45, 0), 45.0, 1, 0))
        points += [Point("45+", h.event_key(1, 45, k), 45.0, 1, k) for k in range(1, first + 1)]
    points.append(Point("intervalo", h.checkpoint_key(45), 45.0, 0, 0))
    points += [Point("regular", h.checkpoint_key(minute), float(minute), 0, 0) for minute in range(46, 90)]
    if second is not None:
        points.append(Point("90", h.event_key(2, 90, 0), 90.0, 2, 0))
        points += [Point("90+", h.event_key(2, 90, k), 90.0, 2, k) for k in range(1, second + 1)]
    return points


# ------------------------------------------------------------------------------------------------ ajuste


@dataclass(frozen=True)
class Fit:
    table: list[tuple[float, float]]
    factors: h.RedFactors
    curve: h.GoalCurve
    end_first: float
    per_minute: tuple[float, float]
    tail: tuple[dict[int, float], dict[int, float]]
    training_games: int

    def numbers(self) -> np.ndarray:
        values = [share for _, share in self.table] + [self.factors.down, self.factors.up, self.end_first]
        values += list(self.per_minute) + [v for tail in self.tail for v in tail.values()]
        return np.array(values + list(self.curve.keys), dtype=float)


def _tail(lengths: np.ndarray) -> dict[int, float]:
    """E[L − k | L ≥ k] para k = 0…max(L)."""
    return {k: float((lengths[lengths >= k] - k).mean()) for k in range(int(lengths.max()) + 1)} if len(lengths) else {}


def fit(events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, lengths: pd.DataFrame,
        season: int) -> Fit:
    base = c.fit_season(events_data, games, rates, season)
    usable = games[games["usable"] & (games["season"] < season)]
    training = events_data[events_data["match_id"].isin(usable["match_id"])]
    curve = h.fit_curve(training)
    goals = training[training["kind"] == "goal"]
    known = lengths.loc[lengths.index.intersection(usable["match_id"])]
    per_minute = []
    tails = []
    for half, base_minute, column in ((1, 45, "L1"), (2, 90, "L2")):
        observed = known[column].dropna().to_numpy(dtype=float)
        stoppage_share = float(((goals["period"] == half) & (goals["base_minute"] == base_minute)
                                & (goals["added"] > 0)).sum() / max(len(goals), 1))
        per_minute.append(stoppage_share / observed.mean() if len(observed) and observed.mean() > 0 else 0.0)
        tails.append(_tail(observed))
    return Fit(base.tables["C_completa"], base.factors["C_completa"], curve,
               1.0 - curve.share_until(h.checkpoint_key(45)),
               (per_minute[0], per_minute[1]), (tails[0], tails[1]), base.training_games)


def fraction(variant: str, point: Point, item: Fit) -> float:
    if variant == "R0" or point.block not in STOPPAGE_BLOCKS:
        return c.interpolate(item.table, point.live_minute)
    if variant == "D1":
        return item.curve.remaining(point.key)
    tail = item.tail[point.half - 1]
    left = tail.get(point.added, 0.0)
    end = item.end_first if point.half == 1 else 0.0
    return max(FLOOR, end + item.per_minute[point.half - 1] * left)


def rates_at(variant: str, point: Point, state: Mapping[str, int], rate_home: float, rate_away: float,
             item: Fit) -> tuple[float, float]:
    share = fraction(variant, point, item)
    home, away = rate_home * share, rate_away * share
    balance = int(np.sign(state["reds_home"] - state["reds_away"]))
    if balance > 0:
        home, away = home * item.factors.down, away * item.factors.up
    elif balance < 0:
        home, away = home * item.factors.up, away * item.factors.down
    return home, away


# -------------------------------------------------------------------------------------------------- avaliação


def evaluate(events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, lengths: pd.DataFrame,
             seasons: Iterable[int]) -> tuple[pd.DataFrame, dict[int, Fit], float]:
    """Perdas por jogo × ponto × variante. Nos pontos fora do acréscimo, a perda é calculada uma vez e repetida,
    depois de conferir que as taxas das três variantes são idênticas (sanidade 3)."""
    usable = games[games["usable"]]
    by_match = dict(tuple(events_data.groupby("match_id")))
    empty = events_data.iloc[0:0]
    lookup = rates.set_index("match_id")
    rows: list[dict[str, Any]] = []
    fitted: dict[int, Fit] = {}
    regular_gap = 0.0
    for season in seasons:
        item = fit(events_data, games, rates, lengths, season)
        fitted[season] = item
        for game in usable[usable["season"] == season].itertuples(index=False):
            game_events = by_match.get(game.match_id, empty)
            rate_home = float(lookup.at[game.match_id, "xg_home"])
            rate_away = float(lookup.at[game.match_id, "xg_away"])
            first, second = (None, None)
            if game.match_id in lengths.index:
                row = lengths.loc[game.match_id]
                first = None if pd.isna(row["L1"]) else int(row["L1"])
                second = None if pd.isna(row["L2"]) else int(row["L2"])
            for point in game_points(first, second):
                state = h.state_at(game_events, point.key)
                predicted = {v: rates_at(v, point, state, rate_home, rate_away, item) for v in VARIANTS}
                if point.block not in STOPPAGE_BLOCKS:
                    regular_gap = max(regular_gap, *(abs(a - b) for v in CANDIDATES
                                                     for a, b in zip(predicted[v], predicted["R0"], strict=True)))
                    shared = c.losses_from_rates(*predicted["R0"], state, int(game.home_goals), int(game.away_goals))
                for variant in VARIANTS:
                    ll_1x2, ll_score = (shared if point.block not in STOPPAGE_BLOCKS else
                                        c.losses_from_rates(*predicted[variant], state, int(game.home_goals),
                                                            int(game.away_goals)))
                    rows.append({"match_id": game.match_id, "season": season, "block": point.block,
                                 "variant": variant, "ll_1x2": ll_1x2, "ll_score": ll_score})
    return pd.DataFrame(rows), fitted, regular_gap


def per_game(losses: pd.DataFrame, seasons: Iterable[int], blocks: Sequence[str] | None) -> pd.DataFrame:
    subset = losses[losses["season"].isin(list(seasons))]
    if blocks is not None:
        subset = subset[subset["block"].isin(list(blocks))]
    return subset.groupby(["variant", "match_id"])[["ll_1x2", "ll_score"]].mean()


def paired(losses: pd.DataFrame, variant: str, seasons: Iterable[int], blocks: Sequence[str] | None = None,
           n_resamples: int = 2000, seed: int = SEED) -> dict[str, float]:
    table = per_game(losses, seasons, blocks)
    left, right = table.loc["R0"].sort_index(), table.loc[variant].sort_index()
    draws = np.random.default_rng(seed).integers(0, len(left), (n_resamples, len(left)))
    result: dict[str, float] = {"n_jogos": float(len(left))}
    for metric in ("ll_1x2", "ll_score"):
        difference = (right[metric] - left[metric]).to_numpy()
        means = difference[draws].mean(axis=1)
        result[f"{metric}_R0"] = float(left[metric].mean())
        result[f"{metric}_{variant}"] = float(right[metric].mean())
        result[f"{metric}_delta"] = float(difference.mean())
        result[f"{metric}_ci_low"], result[f"{metric}_ci_high"] = (float(x) for x in np.percentile(means, [2.5, 97.5]))
    return result


def choose(losses: pd.DataFrame) -> tuple[str, dict[str, dict[str, float]]]:
    table = per_game(losses, VALIDATION, None).groupby("variant").mean()
    summary = {variant: {m: float(table.at[variant, m]) for m in ("ll_1x2", "ll_score")} for variant in VARIANTS}
    chosen = min(CANDIDATES, key=lambda v: (round(summary[v]["ll_1x2"], 12), summary[v]["ll_score"]))
    return chosen, summary


def verdict(test_global: Mapping[str, float], test_90: Mapping[str, float],
            global_2026: Mapping[str, float]) -> tuple[str, dict[str, bool]]:
    checks = {
        **{f"teste_global_{m}": test_global[f"{m}_delta"] <= TOLERANCE for m in ("ll_1x2", "ll_score")},
        **{f"teste_minuto_90_{m}": test_90[f"{m}_delta"] <= 0 for m in ("ll_1x2", "ll_score")},
        **{f"2026_global_{m}": global_2026[f"{m}_delta"] <= TOLERANCE for m in ("ll_1x2", "ll_score")},
    }
    return ("APROVADA" if all(checks.values()) else "REJEITADA"), checks


# --------------------------------------------------------------------------------------------------- sanidades


def sanity_training(events_data: pd.DataFrame, games: pd.DataFrame, rates: pd.DataFrame, lengths: pd.DataFrame,
                    fitted: Mapping[int, Fit]) -> float:
    rng = np.random.default_rng(SEED)
    gap = 0.0
    for season in (2022, 2026):
        corrupted = events_data.copy()
        future = corrupted["season"] >= season
        for column in ("key", "side", "added"):
            corrupted.loc[future, column] = rng.permutation(corrupted.loc[future, column].to_numpy())
        shuffled_lengths = lengths.copy()
        later = shuffled_lengths["season"] >= season
        shuffled_lengths.loc[later, ["L1", "L2"]] = shuffled_lengths.loc[later, ["L1", "L2"]].sample(
            frac=1.0, random_state=SEED).to_numpy()
        again = fit(corrupted, games, rates, shuffled_lengths, season)
        original, other = fitted[season].numbers(), again.numbers()
        gap = max(gap, float(np.abs(original - other).max()) if len(original) == len(other) else float("inf"))
    return gap


def sanity_state(events_data: pd.DataFrame, games: pd.DataFrame, lengths: pd.DataFrame,
                 fitted: Mapping[int, Fit]) -> float:
    rng = np.random.default_rng(SEED)
    ids = games.loc[games["usable"] & (games["season"] >= 2022), "match_id"].sample(200, random_state=7)
    by_match = dict(tuple(events_data.groupby("match_id")))
    item = fitted[2026]
    gap = 0.0
    for match_id in ids:
        game_events = by_match.get(match_id, events_data.iloc[0:0])
        row = lengths.loc[match_id] if match_id in lengths.index else None
        first = None if row is None or pd.isna(row["L1"]) else int(row["L1"])
        second = None if row is None or pd.isna(row["L2"]) else int(row["L2"])
        for point in game_points(first, second):
            shuffled = game_events.copy()
            later = shuffled["key"] > point.key
            shuffled.loc[later, "side"] = rng.permutation(shuffled.loc[later, "side"].to_numpy())
            shuffled.loc[later, "kind"] = rng.permutation(shuffled.loc[later, "kind"].to_numpy())
            for variant in VARIANTS:
                a = rates_at(variant, point, h.state_at(game_events, point.key), 1.4, 1.1, item)
                b = rates_at(variant, point, h.state_at(shuffled, point.key), 1.4, 1.1, item)
                gap = max(gap, abs(a[0] - b[0]), abs(a[1] - b[1]))
    return gap


# ---------------------------------------------------------------------------------------- auditoria dos vermelhos


def red_audit(raw: Path, seasons: Iterable[int] = range(2018, 2027)) -> dict[str, Any]:
    """`scoreboard.details[]` × `keyEvents`, por temporada, só contagens. Filtro proposto: vermelho com atleta."""
    per_season: dict[str, dict[str, int]] = {}
    categories: Counter[str] = Counter()
    for season in seasons:
        payload = json.loads((raw / f"bra.1_{season}.json").read_text(encoding="utf-8"))
        counts = Counter()
        for event in payload.get("events") or []:
            if ((event.get("status") or {}).get("type") or {}).get("name") != "STATUS_FULL_TIME":
                continue
            if (event.get("season") or {}).get("year") != season:
                continue
            path = raw / f"summary_{event['id']}.json"
            if not path.exists():
                continue
            summary = json.loads(path.read_text(encoding="utf-8"))
            details = [x for x in (event.get("competitions") or [{}])[0].get("details") or [] if x.get("redCard")]
            with_athlete = [x for x in details if x.get("athletesInvolved")]
            key_reds = [k for k in summary.get("keyEvents") or [] if (k.get("type") or {}).get("text") == "Red Card"]
            counts["jogos"] += 1
            counts["details"] += len(details)
            counts["details_com_atleta"] += len(with_athlete)
            counts["keyEvents"] += len(key_reds)
            counts["jogos_divergentes_sem_filtro"] += len(details) != len(key_reds)
            by_side = Counter(str((x.get("team") or {}).get("id")) for x in with_athlete)
            key_side = Counter(str((k.get("team") or {}).get("id")) for k in key_reds)
            counts["jogos_divergentes_com_filtro"] += by_side != key_side
            if season == 2026:
                for item in details:
                    if item.get("athletesInvolved"):
                        continue
                    categories.update(_red_category(item, summary))
        per_season[str(season)] = dict(counts)
    return {"por_temporada": per_season, "sem_atleta_2026": dict(categories)}


def _minute(text: str) -> tuple[int, int] | None:
    match = CLOCK.match(text)
    return (int(match.group(1)), int(match.group(2) or 0)) if match else None


def _red_category(item: Mapping[str, Any], summary: Mapping[str, Any]) -> list[str]:
    clock = _minute(str((item.get("clock") or {}).get("displayValue", "")))
    team = str((item.get("team") or {}).get("id"))
    sides = {str(x.get("id")): x for x in ((summary.get("header") or {}).get("competitions") or [{}])[0]
             .get("competitors") or []}
    team_names = {str(name).lower() for key in ("displayName", "shortDisplayName", "name")
                  for name in [((sides.get(team) or {}).get("team") or {}).get(key)] if name}
    labels = []
    commentary = summary.get("commentary") or []
    var_overturned = False
    mentioned = False
    end_of_play: tuple[int, int] | None = None
    for entry in commentary:
        text = str(entry.get("text") or "")
        when = _minute(str((entry.get("time") or {}).get("displayValue", "")))
        if text.startswith("Second Half ends") and when:
            end_of_play = when
        if clock and when and abs((when[0] + when[1]) - (clock[0] + clock[1])) <= 2:
            lowered = text.lower()
            if "var decision: no red card" in lowered and any(name in lowered for name in team_names):
                var_overturned = True
            if "red card" in lowered and "var decision" not in lowered:
                mentioned = True
    labels.append("anulado_pelo_var_mesmo_time_ate_2_min" if var_overturned else
                  ("jogador_citado_no_commentary_ate_2_min" if mentioned else "sem_mencao_no_commentary"))
    if clock and end_of_play and clock >= end_of_play:
        labels.append("no_minuto_do_apito_final_ou_depois")
    if clock and clock[1] > 0:
        labels.append("no_acrescimo")
    return labels


# ----------------------------------------------------------------------------------------------------- main


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _lengths_summary(lengths: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for season, group in lengths.groupby("season"):
        row: dict[str, float] = {}
        for column, label in (("L1", "1T"), ("L2", "2T")):
            values = group[column].dropna()
            row[f"{label}_jogos"] = float(len(values))
            row[f"{label}_media"] = round(float(values.mean()), 2)
            row[f"{label}_mediana"] = float(values.median())
            row[f"{label}_p90"] = float(values.quantile(0.9))
        out[str(season)] = row
    return out


def main(output: Path = HERE / "h011d_resultados.json") -> dict[str, Any]:
    matches = read_matches(GOLD)
    config = load_model_config(ROOT / "data/gold")
    data = h.load_events(RAW, GAMES_TABLE, matches)
    events_data, games = data.events, data.games
    lengths = load_lengths(GAMES_TABLE, RAW)
    features = compute_features(matches, config.rating_params)
    rates = walk_forward_full(features, range(2018, 2027), "elo_attack_defense", first_training_season=2006)

    losses, fitted, regular_gap = evaluate(events_data, games, rates, lengths, range(2019, 2027))
    chosen, validation = choose(losses)
    blocks = {"global": None, "45": ("45",), "45+": ("45+",), "90": ("90",), "90+": ("90+",),
              "minuto_90": ("90", "90+")}
    compared = {
        label: {name: paired(losses, chosen, seasons, selection) for name, selection in blocks.items()}
        for label, seasons in (("teste_2022_2025", TEST), ("amostra_2026", S2026))
    }
    other = next(v for v in CANDIDATES if v != chosen)
    informative = {
        f"{other}_teste_{name}": paired(losses, other, TEST, selection) for name, selection in blocks.items()
    }
    result, checks = verdict(compared["teste_2022_2025"]["global"], compared["teste_2022_2025"]["minuto_90"],
                             compared["amostra_2026"]["global"])
    item = fitted[2026]
    tail_first, tail_second = item.tail
    digest = hashlib.sha256()
    summaries = sorted(RAW.glob("summary_*.json"))
    for path in summaries:
        digest.update(path.read_bytes())
    usable_ids = games.loc[games["usable"], "match_id"]
    known = lengths.loc[lengths.index.intersection(usable_ids)]
    report = {
        "protocolo": "docs/methodology/validation.md, seção H011d (pré-registro 8c947ae)",
        "proveniencia": {
            "code_commit": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                                          text=True, check=False).stdout.strip(),
            "espn_summaries": len(summaries),
            "espn_summaries_sha256_concat": digest.hexdigest(),
            "games_table_sha256": _sha(GAMES_TABLE),
            "serie_a_gold_sha256": _sha(GOLD),
            "seed": SEED,
        },
        "qualidade": {
            "jogos": len(games),
            "utilizaveis": int(games["usable"].sum()),
            "utilizaveis_sem_acrescimo_1T": int(known["L1"].isna().sum() + len(usable_ids) - len(known)),
            "utilizaveis_sem_acrescimo_2T": int(known["L2"].isna().sum() + len(usable_ids) - len(known)),
            "pontos_por_bloco_teste": losses[(losses["variant"] == "R0") & losses["season"].isin(list(TEST))]
            .groupby("block").size().astype(int).to_dict(),
        },
        "acrescimos": {"por_temporada": _lengths_summary(lengths)},
        "sanidades": {
            "treino_sem_futuro": sanity_training(events_data, games, rates, lengths, fitted),
            "estado_sem_futuro": sanity_state(events_data, games, lengths, fitted),
            "minutos_1_89_e_intervalo_iguais_a_R0": regular_gap,
        },
        "validacao_2019_2021": validation,
        "escolhida": chosen,
        "escolhida_vs_R0": compared,
        "informativo_outra_variante": informative,
        "veredito": {"resultado": result, "variante": chosen, **checks},
        "ajuste_2026": {
            "treino_jogos": item.training_games,
            "fracao_no_intervalo": round(item.end_first, 6),
            "gols_por_minuto_de_acrescimo_1T_2T": [round(v, 6) for v in item.per_minute],
            "acrescimo_restante_esperado_1T": {k: round(v, 4) for k, v in list(tail_first.items())[:13]},
            "acrescimo_restante_esperado_2T": {k: round(v, 4) for k, v in list(tail_second.items())[:16]},
            "fracao_D2_45_mais_k": [round(fraction("D2", Point("45+", 0.0, 45.0, 1, k), item), 4) for k in range(13)],
            "fracao_D2_90_mais_k": [round(fraction("D2", Point("90+", 0.0, 90.0, 2, k), item), 4) for k in range(16)],
            "fracao_D1_45_mais_k": [round(item.curve.remaining(h.event_key(1, 45, k)), 4) for k in range(13)],
            "fracao_D1_90_mais_k": [round(item.curve.remaining(h.event_key(2, 90, k)), 4) for k in range(16)],
            "fracao_R0_45_e_90": [round(c.interpolate(item.table, 45.0), 4), round(c.interpolate(item.table, 90.0), 4)],
        },
        "auditoria_vermelhos": red_audit(RAW),
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


MAX_ADDED_MINUTE = 15


def product_table(output: Path = HERE / "h011d_produto.json", season: int = 2026) -> dict[str, Any]:
    """Tabela da D2 para o produto: fração restante em `45+k` e `90+k`, k = 0…15, ajuste de `season` (treino < S).

    k acima de 15 usa o valor de 15 (a coluna `added_minute` da migração 0012 vai de 0 a 15). Só agregados (B1).
    """
    matches = read_matches(GOLD)
    config = load_model_config(ROOT / "data/gold")
    data = h.load_events(RAW, GAMES_TABLE, matches)
    lengths = load_lengths(GAMES_TABLE, RAW)
    features = compute_features(matches, config.rating_params)
    rates = walk_forward_full(features, range(2018, season + 1), "elo_attack_defense", first_training_season=2006)
    item = fit(data.events, data.games, rates, lengths, season)
    ks = range(MAX_ADDED_MINUTE + 1)
    table = {
        "protocolo": "H011d, variante D2 aprovada (docs/methodology/validation.md)",
        "temporada_do_ajuste": season,
        "treino_jogos": item.training_games,
        "fracao_no_intervalo": item.end_first,
        "gols_por_minuto_de_acrescimo_1T_2T": list(item.per_minute),
        "fracao_D2_45_mais_k": [fraction("D2", Point("45+", 0.0, 45.0, 1, k), item) for k in ks],
        "fracao_D2_90_mais_k": [fraction("D2", Point("90+", 0.0, 90.0, 2, k), item) for k in ks],
    }
    output.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return table


if __name__ == "__main__":
    if "--produto" in sys.argv:
        print(json.dumps(product_table(), ensure_ascii=False))
    else:
        print(json.dumps(main()["veredito"], ensure_ascii=False))
