"""H010c — checagem do pipeline com dados SINTÉTICOS (tests/fixtures/synthetic.py). Nada aqui é dado real.

Roda o caminho inteiro (entrega com SHA-256, coordenadas, exclusões, nível 1, nível 2, comparação pareada e
veredito) e as sanidades pré-registradas, que precisam dar 0,0. Uso: `python h010c_checagem_sintetica.py <pasta>`.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import h010c_xg_proprio as h
import numpy as np
import pandas as pd
from h005b_sog_cartola import walk_forward_full
from h010b_xg_proprio import decayed_features, paired_extended, verdict
from tests.fixtures.synthetic import synthetic_history

from brasileirao.config import RatingParams
from brasileirao.validation.backtest import compute_features

SEASONS = (2031, 2032)


def _expect_refusal(action: object, label: str) -> str:
    try:
        action()  # type: ignore[operator]
    except h.DeliveryError as error:
        return f"{label}: recusada ({error})"
    raise AssertionError(f"{label}: entrega deveria ter sido recusada")


def main(directory: Path) -> dict[str, object]:
    h.register_feature_sets()
    gold = synthetic_history()
    shots = h.synthetic_shots(gold, foreign_seasons=(2028, 2029))
    delivery = h.write_synthetic_delivery(shots, directory)
    refusals = [
        _expect_refusal(lambda: h.load_delivery(delivery.parquet, delivery.manifest), "marca synthetic sem permissão"),
        _expect_refusal(
            lambda: h.prepare_delivery(shots.assign(norm_x=shots["norm_x"] + 1), allow_synthetic=True),
            "coordenada divergente",
        ),
        _expect_refusal(
            lambda: h.prepare_delivery(shots.drop(columns=["league"]), allow_synthetic=True), "coluna faltando"
        ),
    ]
    tampered = directory / "adulterado"
    tampered.mkdir(exist_ok=True)
    copy = tampered / delivery.parquet.name
    copy.write_bytes(delivery.parquet.read_bytes() + b"x")
    refusals.append(
        _expect_refusal(lambda: h.load_delivery(copy, delivery.manifest, allow_synthetic=True), "SHA-256 divergente")
    )
    loaded = h.load_delivery(delivery.parquet, delivery.manifest, allow_synthetic=True)

    bad_match = str(gold.loc[gold["status"] == "finished", "match_id"].iloc[5])
    extra_goal = loaded[loaded["match_key"] == bad_match].iloc[[0]].assign(is_goal=1, team_side="home")
    with_error = pd.concat([loaded, extra_goal, extra_goal, extra_goal, extra_goal, extra_goal], ignore_index=True)
    excluded = h.serie_a_exclusions(with_error, gold)
    marked = h.mark_excluded(with_error, excluded)

    cutoffs = h.season_cutoffs(gold, SEASONS)
    serie_a = marked[(marked["league"] == h.SERIE_A) & (marked["is_penalty"] == 0) & ~marked["excluded"]]
    level1: dict[str, float] = {}
    oos: dict[tuple[str, str], pd.Series] = {}
    for key in h.SHOT_MODELS:
        oos[key] = h.walk_forward_npxg(marked, cutoffs, *key, seasons=SEASONS)
        subset = serie_a[serie_a["season"] == SEASONS[0]]
        probability = np.clip(oos[key].loc[subset.index].to_numpy(), 1e-15, 1 - 1e-15)
        outcome = subset["is_goal"].to_numpy()
        level1["/".join(key)] = float(-np.mean(outcome * np.log(probability) + (1 - outcome) * np.log(1 - probability)))
    chosen = h.choose_shot_model({key: level1["/".join(key)] for key in h.SHOT_MODELS})
    sanity = {
        "nivel1_desfechos_futuros": max(h.sanity_future_outcomes(marked, cutoffs, s, chosen) for s in SEASONS),
        "nivel1_corte_cross_league": max(h.sanity_cross_league_cut(marked, cutoffs, s, "interacoes") for s in SEASONS),
    }

    # Nível 2 com o pool cross-league, que já prevê 2030 (o P1 só prevê a partir do segundo ano de Série A).
    level2_key = ("cross_league", "base")
    level2_npxg = h.walk_forward_npxg(
        marked, h.season_cutoffs(gold, (2030, *SEASONS)), *level2_key, seasons=(2030, *SEASONS)
    )
    readings = h.match_npxg(marked, level2_npxg)
    penalties = marked[(marked["league"] == h.SERIE_A) & (marked["is_penalty"] == 1)]
    assert len(penalties) > 0 and level2_npxg.loc[penalties.index].isna().all()
    penalty_table = h.penalty_counts(marked)
    counts = marked[(marked["league"] == h.SERIE_A) & ~marked["excluded"]].pivot_table(
        index="match_key", columns="team_side", values="is_goal", aggfunc="size", fill_value=0
    )
    sog = pd.DataFrame(
        {
            "match_id": counts.index,
            "sog_home": (counts["home"] * 0.4).round(),
            "sog_away": (counts["away"] * 0.4).round(),
        }
    )
    finished = gold[gold["status"] == "finished"]
    sample = finished[finished["season"] == 2032].sample(5, random_state=11)
    sanity["nivel2_leituras_futuras"] = max(
        h.sanity_future_readings(gold, readings, "npxg", 3.0, sample),
        h.sanity_future_readings(gold, sog, "sog", 8.0, sample),
    )

    features = compute_features(gold, RatingParams())
    npxg_by_half = {half: h.npxg_features(gold, readings, half) for half in (3.0, 5.0, 8.0, 10.0)}
    sog_by_half = {half: decayed_features(gold, sog, "sog", half) for half in h.SOG_HALF_LIVES}
    sog_columns = h.assemble(sog_by_half, "sog", *h.SOG_HALF_LIVES)
    table = features.merge(sog_columns, on="match_id", how="left").merge(
        h.assemble(npxg_by_half, "npxg", 5.0, 10.0), on="match_id", how="left"
    )
    npxg_columns = [column for pair in h.COLUMNS["npxg"] for column in pair]
    missing = h.seasons_without_training_readings(table, (2031, 2032), npxg_columns, 2030)
    assert missing == [], missing
    without_2030 = table.assign(
        **{column: np.where(table["season"] == 2030, np.nan, table[column]) for column in npxg_columns}
    )
    assert h.seasons_without_training_readings(without_2030, (2031,), npxg_columns, 2030) == [2031]
    reference = walk_forward_full(table, [2032], "h010c_sog", first_training_season=2030)
    candidate = walk_forward_full(table, [2032], "h010c_sog_npxg", first_training_season=2030)

    corrupted_gold = gold.copy()
    later = (corrupted_gold["season"] > 2031) & (corrupted_gold["status"] == "finished")
    corrupted_gold.loc[later, ["home_goals", "away_goals"]] = corrupted_gold.loc[
        later, ["away_goals", "home_goals"]
    ].to_numpy()
    corrupted_table = (
        compute_features(corrupted_gold, RatingParams())
        .merge(sog_columns, on="match_id", how="left")
        .merge(h.assemble(npxg_by_half, "npxg", 5.0, 10.0), on="match_id", how="left")
    )
    original_2031 = walk_forward_full(table, [2031], "h010c_sog_npxg", first_training_season=2030).set_index("match_id")
    again_2031 = walk_forward_full(corrupted_table, [2031], "h010c_sog_npxg", first_training_season=2030).set_index(
        "match_id"
    )
    columns = ["p_home", "p_draw", "p_away", "p_observed_score"]
    sanity["modelo_de_gols_placares_futuros"] = float(
        np.abs(original_2031[columns].to_numpy() - again_2031.loc[original_2031.index, columns].to_numpy()).max()
    )

    # As sanidades não são vazias: mexer no PASSADO muda o npxG.
    season = SEASONS[1]
    past = marked.copy()
    before = past["match_date"].dt.date < cutoffs[season]
    past.loc[before, "is_goal"] = 1 - past.loc[before, "is_goal"]
    original = h.fit_predict_season(marked, season, cutoffs[season], *chosen)
    changed = h.fit_predict_season(past, season, cutoffs[season], *chosen)
    foreign_early = (marked["league"] != h.SERIE_A) & before
    cross = h.fit_predict_season(marked, season, cutoffs[season], "cross_league", "interacoes")
    cross_changed = h.fit_predict_season(marked[~foreign_early], season, cutoffs[season], "cross_league", "interacoes")
    controls = {
        "passado_alterado_muda_npxg": float(np.abs(original - changed.loc[original.index]).max()),
        "sem_chutes_estrangeiros_anteriores_muda_npxg": float(np.abs(cross - cross_changed.loc[cross.index]).max()),
    }
    assert all(value > 0 for value in controls.values()), controls
    paired = paired_extended(reference, candidate, [2032])
    outcome, checks = verdict(paired, paired, eligible=True)
    assert all(value == 0.0 for value in sanity.values()), sanity
    return {
        "dados": "SINTÉTICOS (tests/fixtures/synthetic.py), sem significado estatístico",
        "chutes": len(loaded),
        "chutes_por_liga": {str(k): int(v) for k, v in loaded["league"].value_counts().items()},
        "escalas_de_coordenada": {str(k): int(v) for k, v in loaded["coord_scale"].value_counts().items()},
        "recusas": refusals,
        "jogos_excluidos": {str(k): str(v) for k, v in excluded.items()},
        "nivel1_log_loss_2031": {key: round(value, 5) for key, value in level1.items()},
        "modelo_de_chute_escolhido": "/".join(chosen),
        "leituras_npxg": len(readings),
        "penaltis_fora_do_npxg": {
            "chutes_de_penalti": len(penalties),
            "com_npxg": int(level2_npxg.loc[penalties.index].notna().sum()),
            "cobrancas_contadas_a_parte": int(penalty_table["cobrancas"].sum()),
        },
        "sanidades": sanity,
        "controles_nao_vazios": controls,
        "comparacao_pareada_rodou": bool(np.isfinite(paired["1x2_mean"])),
        "veredito_da_funcao (sem significado)": outcome,
        "criterios": checks,
    }


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="h010c-sintetico-"))
    print(json.dumps(main(target), indent=1, ensure_ascii=False))
