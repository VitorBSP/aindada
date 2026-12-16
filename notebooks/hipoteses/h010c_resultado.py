"""H010c — resultado contra o pré-registro (seção H010c de `docs/methodology/validation.md`, commit `eb20a9a`).

Entrada: `tabelas_h010c/v1` do `duckai-aindada-acervo` (branch `claude/h010c-tabelas`), lida só se o SHA-256 do parquet
bater com o manifesto. O SOG da referência vem do código de produção sobre o cache local da ESPN
(`data/raw/espn_shots`).
Saídas só com agregados (B1): nenhum nome, slug ou ID de clube, atleta ou jogo.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import h010c_xg_proprio as h
import numpy as np
import pandas as pd
import sklearn
from h005b_sog_cartola import summarize_full, walk_forward_full
from h010b_xg_proprio import PAIRED_METRICS, calibration_table, paired_extended, shot_metrics, verdict

from brasileirao.data_pipeline.clubs import load_club_registry
from brasileirao.data_pipeline.ingest import read_matches
from brasileirao.data_pipeline.team_shots import load_team_shot_data
from brasileirao.pipeline import load_model_config
from brasileirao.ratings.shots import build_shot_state_as_of
from brasileirao.validation.backtest import compute_features, walk_forward_predictions

ROOT = Path(__file__).resolve().parents[2]
FIRST_TRAINING_SEASON = 2011
LEVEL1_SEASONS = range(2015, 2027)
LEVEL2_SEASONS = range(2018, 2027)
REPRODUCTION_SEASONS = range(2019, 2026)
EXPECTED_REPRODUCTION = 1.01855
SANITY_LEVEL1_SEASONS = (2018, 2022, 2026)
SANITY_CROSS_SEASONS = (2018, 2022)
SANITY_GOALS_SEASON = 2022
PERIODS = {"validação 2018–21": h.VALIDATION, "teste 2022–25": h.TEST, "2026": h.SEASON_2026}
NPXG_HALF_LIVES = sorted({half for pair in h.HALF_LIVES for half in pair})
GOAL_KEYS = (
    ("log loss 1X2", "log_loss_1x2"),
    ("log loss placar", "log_loss_score"),
    ("SG casa log loss", "cs_home_log_loss"),
    ("SG fora log loss", "cs_away_log_loss"),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_head(path: Path) -> str:
    command = ["git", "-C", str(path), "rev-parse", "HEAD"]
    return subprocess.run(command, capture_output=True, text=True, check=False).stdout.strip()


@dataclass
class Inputs:
    shots: pd.DataFrame
    gold: pd.DataFrame
    excluded: pd.Series
    cutoffs: dict[int, date]
    provenance: dict[str, Any]


def load_inputs(acervo: Path) -> Inputs:
    delivery = acervo / "tabelas_h010c" / "v1"
    parquet, manifest = delivery / "shots_commentary.parquet", delivery / "manifest.json"
    shots = h.load_delivery(parquet, manifest)
    gold_path = ROOT / "data/gold/matches_model.csv"
    gold = read_matches(gold_path)
    excluded = h.serie_a_exclusions(shots, gold)
    marked = h.mark_excluded(shots, excluded)
    cutoffs = h.season_cutoffs(gold, LEVEL1_SEASONS)
    provenance = {
        "codigo_commit": _git_head(ROOT),
        "acervo_commit": _git_head(acervo),
        "parquet_sha256": _sha256(parquet),
        "manifesto_sha256": _sha256(manifest),
        "manifesto_sha256_do_parquet": h.expected_sha256(
            json.loads(manifest.read_text(encoding="utf-8")), parquet.name
        ),
        "gold_sha256": _sha256(gold_path),
        "model_config": json.loads((ROOT / "data/gold/model_config.json").read_text())["model_version"],
        "sklearn": sklearn.__version__,
        "semente": h.SEED,
    }
    return Inputs(marked, gold, excluded, cutoffs, provenance)


def delivery_summary(inputs: Inputs) -> dict[str, Any]:
    shots = inputs.shots
    return {
        "chutes": len(shots),
        "chutes_por_liga": {str(k): int(v) for k, v in shots["league"].value_counts().items()},
        "escalas_de_coordenada": {str(k): int(v) for k, v in shots["coord_scale"].value_counts().items()},
        "jogos_serie_a": int(shots.loc[shots["league"] == h.SERIE_A, "match_key"].nunique()),
        "jogos_serie_a_excluidos_por_motivo": {str(k): int(v) for k, v in inputs.excluded.value_counts().items()},
        "chutes_excluidos": int(shots["excluded"].sum()),
        "cortes_D_S": {str(season): cutoff.isoformat() for season, cutoff in inputs.cutoffs.items()},
    }


# ------------------------------------------------------------------------------------------------------ nível 1


def level1_predictions(inputs: Inputs) -> dict[tuple[str, str], pd.Series]:
    return {
        key: h.walk_forward_npxg(inputs.shots, inputs.cutoffs, *key, seasons=LEVEL1_SEASONS) for key in h.SHOT_MODELS
    }


def _evaluable(shots: pd.DataFrame) -> pd.DataFrame:
    return shots[(shots["league"] == h.SERIE_A) & (shots["is_penalty"] == 0) & ~shots["excluded"]]


def level1_metrics(inputs: Inputs, oos: Mapping[tuple[str, str], pd.Series]) -> pd.DataFrame:
    evaluable = _evaluable(inputs.shots)
    rows = []
    periods = {str(season): [season] for season in LEVEL1_SEASONS} | {k: list(v) for k, v in PERIODS.items()}
    for key, npxg in oos.items():
        for label, seasons in periods.items():
            subset = evaluable[evaluable["season"].isin(seasons)]
            subset = subset[npxg.loc[subset.index].notna()]
            if subset.empty:
                continue
            outcome, probability = subset["is_goal"].to_numpy(), npxg.loc[subset.index].to_numpy()
            rows.append({"pool": key[0], "variante": key[1], "periodo": label, **shot_metrics(outcome, probability)})
    return pd.DataFrame(rows)


def choose(metrics: pd.DataFrame) -> tuple[tuple[str, str], dict[str, float]]:
    validation = metrics[metrics["periodo"] == "validação 2018–21"]
    losses = {
        key: float(validation[(validation["pool"] == key[0]) & (validation["variante"] == key[1])]["log_loss"].iloc[0])
        for key in h.SHOT_MODELS
    }
    shot_counts = validation["n_chutes"].unique()
    assert len(shot_counts) == 1, f"as quatro opções precisam ser avaliadas nos mesmos chutes: {shot_counts}"
    return h.choose_shot_model(losses), {"/".join(key): value for key, value in losses.items()}


def calibration(inputs: Inputs, npxg: pd.Series) -> pd.DataFrame:
    evaluable = _evaluable(inputs.shots)
    frames = []
    for label, seasons in PERIODS.items():
        subset = evaluable[evaluable["season"].isin(list(seasons))]
        frames.append(
            calibration_table(subset["is_goal"].to_numpy(), npxg.loc[subset.index].to_numpy()).assign(periodo=label)
        )
    return pd.concat(frames, ignore_index=True)


def penalty_summary(inputs: Inputs, npxg: pd.Series) -> dict[str, Any]:
    serie_a = inputs.shots[(inputs.shots["league"] == h.SERIE_A) & ~inputs.shots["excluded"]]
    penalties = serie_a[serie_a["is_penalty"] == 1]
    table = h.penalty_counts(inputs.shots).groupby("season").sum()
    return {
        "chutes_de_penalti": len(penalties),
        "com_npxg": int(npxg.loc[penalties.index].notna().sum()),
        "por_temporada": {str(k): {c: int(v) for c, v in row.items()} for k, row in table.iterrows()},
    }


def level1_sanities(inputs: Inputs, chosen: tuple[str, str]) -> dict[str, float]:
    outcomes = max(h.sanity_future_outcomes(inputs.shots, inputs.cutoffs, s, chosen) for s in SANITY_LEVEL1_SEASONS)
    cross = max(
        h.sanity_cross_league_cut(inputs.shots, inputs.cutoffs, s, variant)
        for s in SANITY_CROSS_SEASONS
        for variant in h.FEATURE_VARIANTS
    )
    return {"1_desfechos_futuros": outcomes, "2_corte_cross_league": cross}


# ------------------------------------------------------------------------------------------------------ nível 2


@dataclass
class Level2:
    features_base: pd.DataFrame
    features_sog: pd.DataFrame
    readings: pd.DataFrame
    sog_readings: pd.DataFrame
    npxg_by_half: dict[float, pd.DataFrame]
    goal_dispersion: bool
    shot_info: dict[str, Any]


def level2_inputs(inputs: Inputs, npxg: pd.Series) -> Level2:
    config = load_model_config(ROOT / "data/gold")
    gold = inputs.gold
    shot_data = load_team_shot_data(gold, load_club_registry())
    if not shot_data.available:
        raise RuntimeError("sem cache local da ESPN em data/raw/espn_shots: a referência não pode ser montada")
    params = replace(config.shot_features, from_season=None)
    assert (params.h_for, params.h_against) == h.SOG_HALF_LIVES
    _, sog_features = build_shot_state_as_of(gold, shot_data.linked, gold["match_date"].max().date(), params)
    features_base = compute_features(gold, config.rating_params)
    readings = h.match_npxg(inputs.shots, npxg)
    readings_by_season = gold.set_index("match_id").loc[readings["match_id"], "season"].value_counts().sort_index()
    return Level2(
        features_base=features_base,
        features_sog=features_base.merge(sog_features, on="match_id", how="left"),
        readings=readings,
        sog_readings=shot_data.linked[["match_id", "sog_home", "sog_away"]],
        npxg_by_half={half: h.npxg_features(gold, readings, half) for half in NPXG_HALF_LIVES},
        goal_dispersion=config.goal_dispersion,
        shot_info={
            "jogos_com_leitura_npxg": len(readings),
            "jogos_com_leitura_npxg_por_temporada": {str(k): int(v) for k, v in readings_by_season.items()},
            "jogos_com_sog": int(shot_data.linked[["sog_home", "sog_away"]].notna().all(axis=1).sum()),
            "sog_sem_par": shot_data.unmatched_events,
            "sog_ambiguos": shot_data.ambiguous_events,
        },
    )


def _table(level2: Level2, pair: tuple[float, float] | None, with_sog: bool) -> pd.DataFrame:
    table = level2.features_sog if with_sog else level2.features_base
    if pair is not None:
        table = table.merge(h.assemble(level2.npxg_by_half, "npxg", *pair), on="match_id", how="left")
    return table


def _walk(table: pd.DataFrame, seasons: Iterable[int], feature_set: str, dispersion: bool) -> pd.DataFrame:
    return walk_forward_full(table, list(seasons), feature_set, FIRST_TRAINING_SEASON, goal_dispersion=dispersion)


Variants = dict[tuple[str, tuple[float, float]], pd.DataFrame]


def goal_models(level2: Level2) -> tuple[pd.DataFrame, pd.DataFrame, Variants]:
    """(sem finalizações, referência SOG (3, 8), variantes)."""
    npxg_columns = [column for pair in h.COLUMNS["npxg"] for column in pair]
    for pair in h.HALF_LIVES:
        missing = h.seasons_without_training_readings(
            _table(level2, pair, False), LEVEL2_SEASONS, npxg_columns, FIRST_TRAINING_SEASON
        )
        assert missing == [], f"temporadas sem leitura de npxG no treino: {missing}"
    dispersion = level2.goal_dispersion
    no_shots = _walk(level2.features_base, LEVEL2_SEASONS, "elo_attack_defense", dispersion)
    reference = _walk(level2.features_sog, LEVEL2_SEASONS, "h010c_sog", dispersion)
    variants = {}
    for pair in h.HALF_LIVES:
        mode_a, mode_b = _table(level2, pair, False), _table(level2, pair, True)
        variants[("A: npxG substitui", pair)] = _walk(mode_a, LEVEL2_SEASONS, "h010c_npxg", dispersion)
        variants[("B: npxG + SOG", pair)] = _walk(mode_b, LEVEL2_SEASONS, "h010c_sog_npxg", dispersion)
    return no_shots, reference, variants


def reproduction(level2: Level2, no_shots: pd.DataFrame, reference: pd.DataFrame) -> dict[str, float]:
    """Sanidade 5 (sem finalizações = produção) e reprodução da referência SOG pelo código de produção."""
    dispersion = level2.goal_dispersion
    columns = ["p_home", "p_draw", "p_away", "p_observed_score"]

    def gap(left: pd.DataFrame, right: pd.DataFrame) -> float:
        merged = left.merge(right, on="match_id", suffixes=("_l", "_r"))
        assert len(merged) == len(left) == len(right)
        return float(
            np.abs(
                merged[[f"{c}_l" for c in columns]].to_numpy() - merged[[f"{c}_r" for c in columns]].to_numpy()
            ).max()
        )

    production = walk_forward_predictions(
        level2.features_base,
        LEVEL2_SEASONS,
        "elo_attack_defense",
        first_season=FIRST_TRAINING_SEASON,
        goal_dispersion=dispersion,
    )
    production_sog = walk_forward_predictions(
        level2.features_sog,
        LEVEL2_SEASONS,
        "elo_attack_defense_sog",
        first_season=FIRST_TRAINING_SEASON,
        goal_dispersion=dispersion,
    )
    return {
        "5_producao_sem_finalizacoes": gap(production, no_shots),
        "referencia_igual_producao_sog": gap(production_sog, reference),
        "log_loss_1x2_2019_2025_referencia": summarize_full(reference, REPRODUCTION_SEASONS)["log_loss_1x2"],
        "log_loss_1x2_2019_2025_sem_finalizacoes": summarize_full(no_shots, REPRODUCTION_SEASONS)["log_loss_1x2"],
    }


def level2_sanities(
    inputs: Inputs, level2: Level2, variants: Mapping[tuple[str, tuple[float, float]], pd.DataFrame]
) -> dict[str, float]:
    gold = inputs.gold
    finished = gold[(gold["status"] == "finished") & (gold["season"] >= LEVEL2_SEASONS[0])]
    sample = finished.sample(25, random_state=11)
    readings_gap = max(
        h.sanity_future_readings(gold, level2.readings, "npxg", 3.0, sample),
        h.sanity_future_readings(gold, level2.readings, "npxg", 10.0, sample),
        h.sanity_future_readings(gold, level2.sog_readings, "sog", 8.0, sample),
    )
    season = SANITY_GOALS_SEASON
    corrupted = gold.copy()
    later = (corrupted["season"] > season) & (corrupted["status"] == "finished")
    generator = np.random.default_rng(h.SEED)
    corrupted.loc[later, ["home_goals", "away_goals"]] = corrupted.loc[later, ["away_goals", "home_goals"]].to_numpy()[
        generator.permutation(int(later.sum()))
    ]
    config = load_model_config(ROOT / "data/gold")
    corrupted_base = compute_features(corrupted, config.rating_params)
    sog_columns = level2.features_sog.drop(columns=level2.features_base.columns.difference(["match_id"]))
    pair = h.HALF_LIVES[0]
    table = corrupted_base.merge(sog_columns, on="match_id", how="left").merge(
        h.assemble(level2.npxg_by_half, "npxg", *pair), on="match_id", how="left"
    )
    again = _walk(table, [season], "h010c_sog_npxg", level2.goal_dispersion).set_index("match_id")
    original = variants[("B: npxG + SOG", pair)].query("season == @season").set_index("match_id").loc[again.index]
    columns = ["p_home", "p_draw", "p_away", "p_observed_score"]
    return {
        "3_leituras_futuras": readings_gap,
        "4_placares_futuros": float(np.abs(original[columns].to_numpy() - again[columns].to_numpy()).max()),
    }


# --------------------------------------------------------------------------------------------- comparação e veredito


def grid(
    no_shots: pd.DataFrame,
    reference: pd.DataFrame,
    variants: Mapping[tuple[str, tuple[float, float]], pd.DataFrame],
    seasons: Iterable[int],
) -> pd.DataFrame:
    rows = []
    frames = [("sem finalizações", None, no_shots), ("SOG (3, 8) [referência]", None, reference)]
    frames += [(f"{mode} {pair}", (mode, pair), frame) for (mode, pair), frame in variants.items()]
    for label, key, frame in frames:
        summary = summarize_full(frame, seasons)
        rows.append({"config": label, "key": key, "n": summary["n"], **{name: summary[k] for name, k in GOAL_KEYS}})
    table = pd.DataFrame(rows)
    base = table.iloc[1]
    table["Δ 1X2"] = table["log loss 1X2"] - base["log loss 1X2"]
    table["Δ placar"] = table["log loss placar"] - base["log loss placar"]
    return table


def choose_variant(validation_grid: pd.DataFrame) -> tuple[tuple[str, tuple[float, float]], bool, int]:
    candidates = validation_grid.iloc[2:]
    eligible = candidates[(candidates["Δ 1X2"] <= 0) & (candidates["Δ placar"] <= 0)]
    pool = eligible if len(eligible) else candidates
    pick = pool.sort_values(["log loss placar", "log loss 1X2"]).iloc[0]
    return pick["key"], bool(len(eligible)), len(eligible)


def paired_table(
    reference: pd.DataFrame,
    no_shots: pd.DataFrame,
    variants: Mapping[tuple[str, tuple[float, float]], pd.DataFrame],
    chosen: tuple[str, tuple[float, float]],
) -> pd.DataFrame:
    rows = []
    for label, seasons in PERIODS.items():
        for (mode, pair), frame in variants.items():
            rows.append(
                {
                    "periodo": label,
                    "variante": f"{mode} {pair}",
                    "escolhida": (mode, pair) == chosen,
                    **paired_extended(reference, frame, seasons),
                }
            )
        rows.append(
            {
                "periodo": label,
                "variante": "sem finalizações",
                "escolhida": False,
                **paired_extended(reference, no_shots, seasons),
            }
        )
    return pd.DataFrame(rows)


def final_verdict(paired: pd.DataFrame, chosen: tuple[str, tuple[float, float]], eligible: bool) -> dict[str, Any]:
    label = f"{chosen[0]} {chosen[1]}"
    test = paired[(paired["periodo"] == "teste 2022–25") & (paired["variante"] == label)].iloc[0]
    season_2026 = paired[(paired["periodo"] == "2026") & (paired["variante"] == label)].iloc[0]
    outcome, checks = verdict(test, season_2026, eligible)
    return {
        "veredito": outcome,
        "variante": label,
        "criterios": checks,
        "teste": {
            m: [round(float(test[f"{m}_{s}"]), 5) for s in ("mean", "ci_low", "ci_high")] for m in PAIRED_METRICS
        },
        "2026": {
            m: [round(float(season_2026[f"{m}_{s}"]), 5) for s in ("mean", "ci_low", "ci_high")]
            for m in ("1x2", "score", "cs_home", "cs_away")
        },
        "n_teste": int(test["n"]),
        "n_2026": int(season_2026["n"]),
    }
