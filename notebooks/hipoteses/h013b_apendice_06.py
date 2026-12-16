"""H013b — apêndice pedido pelo Agente 06 (só relato; não muda o veredito nem o pré-registro). Código de PESQUISA.

Com as mesmas previsões walk-forward da H013b (produção, A = soma de atletas, B = SOG do time):
- Δ log loss 1X2 e Δ log loss de placar por temporada de teste, com IC pareado de 95% e de 97,5%;
- o teste inteiro com IC de 97,5% (Bonferroni para 2 ligas), mesma semente 2027 e 2.000 reamostragens;
- cobertura de SOG por temporada de teste;
- calibração do 1X2 (ECE de 10 faixas por resultado, `calibration_report` do repositório).

Saída: `notebooks/hipoteses/h013b_apendice_06.json`, só agregados (B1).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from h005b_sog_cartola import per_match_losses
from h013a_cobertura_ligas import LEAGUES
from h013b_sog_ligas import (
    BASE_SET,
    RESAMPLES,
    SEED,
    SOG_COLUMNS,
    SOG_SET,
    TEST,
    LeagueSetup,
    evaluated,
    predictions,
    setup,
    variant_features,
)

from brasileirao.validation.backtest import calibration_report

LEVELS = {"95": (2.5, 97.5), "97_5": (1.25, 98.75)}
VARIANTS = {"A_atletas": "athletes", "B_time": "team"}
METRICS = ("1x2", "score")


def paired_levels(reference: pd.DataFrame, candidate: pd.DataFrame, seasons: list[int]) -> dict[str, float]:
    """Mesmos sorteios do `paired` do H005b (semente e ordem dos jogos), com os dois níveis de IC."""
    left = reference[reference["season"].isin(seasons)].reset_index(drop=True)
    right = candidate.set_index("match_id").loc[left["match_id"]].reset_index()
    left_losses, right_losses = per_match_losses(left), per_match_losses(right)
    draws = np.random.default_rng(SEED).integers(0, len(left), (RESAMPLES, len(left)))
    result: dict[str, float] = {"n": float(len(left))}
    for metric in METRICS:
        difference = right_losses[metric] - left_losses[metric]
        means = difference[draws].mean(axis=1)
        result[f"{metric}_mean"] = float(difference.mean())
        for level, (low, high) in LEVELS.items():
            bounds = np.percentile(means, [low, high])
            result[f"{metric}_ci{level}_low"], result[f"{metric}_ci{level}_high"] = float(bounds[0]), float(bounds[1])
    return result


def ece_1x2(run: pd.DataFrame, seasons: list[int]) -> dict[str, float]:
    report = calibration_report(run[run["season"].isin(seasons)])
    return {outcome: float(report[outcome]["ece"]) for outcome in ("home", "draw", "away")}


def season_coverage(league: LeagueSetup, variant: str, season: int) -> dict[str, float]:
    """Jogos da temporada com leitura de SOG do próprio jogo e com as 4 variáveis antes da imputação."""
    readings = league.readings[league.readings["season"] == season]
    games = league.history[league.history["season"] == season]
    with_reading = readings[[f"{variant}_sog_home", f"{variant}_sog_away"]].notna().all(axis=1).sum()
    features = variant_features(league, variant)
    subset = features[features["season"] == season]
    return {
        "jogos": float(len(games)),
        "leitura_do_jogo": float(with_reading / len(games)),
        "variaveis_antes_da_imputacao": float(subset[list(SOG_COLUMNS)].notna().all(axis=1).mean()),
    }


def run_league(code: str) -> dict[str, object]:
    league = setup(code)
    test = evaluated(code, TEST)
    runs = {"producao": predictions(league, league.features, BASE_SET, test)}
    for name, variant in VARIANTS.items():
        runs[name] = predictions(league, variant_features(league, variant), SOG_SET, test)
    return {
        "temporadas_teste": test,
        "teste_inteiro": {name: paired_levels(runs["producao"], runs[name], test) for name in VARIANTS},
        "por_temporada": {
            str(season): {name: paired_levels(runs["producao"], runs[name], [season]) for name in VARIANTS}
            for season in test
        },
        "cobertura_por_temporada": {
            str(season): {name: season_coverage(league, variant, season) for name, variant in VARIANTS.items()}
            for season in test
        },
        "ece_1x2_teste": {name: ece_1x2(run, test) for name, run in runs.items()},
        "ece_1x2_por_temporada": {
            str(season): {name: ece_1x2(run, [season]) for name, run in runs.items()} for season in test
        },
    }


def main() -> int:
    results = {
        "nota": "Apêndice só de relato. O veredito e o pré-registro da H013b não mudam.",
        "semente": SEED,
        "reamostragens": RESAMPLES,
        "ic_bonferroni": "97,5% = 95% corrigido para 2 ligas",
        "ligas": {code: run_league(code) for code in LEAGUES},
    }
    target = Path("notebooks/hipoteses/h013b_apendice_06.json")
    target.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
