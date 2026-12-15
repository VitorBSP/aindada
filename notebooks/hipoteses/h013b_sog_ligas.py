"""H013b — SOG da ESPN no modelo de gols da Premier League e da LaLiga (card #208). Código de PESQUISA.

Pré-registro em `docs/methodology/validation.md` (seção H013b), commitado antes de rodar. Reaproveita:
- a coleta e o casamento ESPN × silver da H013a (`h013a_cobertura_ligas.py`);
- as médias com decaimento do H005 (`shot_features`) e o walk-forward e o IC pareado do H005b;
- o conjunto de produção `elo_attack_defense_sog` do ADR-0022 (imputação pela média do treino no `GoalsModel`).

Referência: produção das ligas (`elo_attack_defense`, `rating_params` de `league_model_config_<liga>.json`).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from h005_xg_proxy import shot_features
from h005b_sog_cartola import assemble_sog, paired, summarize_full, walk_forward_full
from h013a_cobertura_ligas import LEAGUES, league_games, load_silver

from brasileirao.config import PATHS
from brasileirao.leagues.forecast import LEAGUE_MODEL_CONFIG, training_config
from brasileirao.leagues.ingest import load_league_pins, match_id
from brasileirao.pipeline import load_model_config
from brasileirao.validation.backtest import compute_features
from brasileirao.validation.report import select_with_parsimony

COLLECTION_DAY = date(2026, 12, 14)
H_FOR, H_AGAINST = 3.0, 8.0
VALIDATION, TEST = (2020, 2021, 2022), (2023, 2024, 2025)
SEED, RESAMPLES = 2027, 2000
SOG_SET, BASE_SET = "elo_attack_defense_sog", "elo_attack_defense"
SOG_COLUMNS = ("log_sog_for_home", "log_sog_for_away", "log_sog_against_home", "log_sog_against_away")
# Temporadas com SOG apto pela H013a (critério pré-registrado no notebook H013a).
APT_SEASONS = {
    "premier-league": frozenset({2010, *range(2014, 2026)}),
    "la-liga": frozenset({2012, 2013, 2014, *range(2017, 2022), *range(2023, 2026)}),
}
REFERENCE_TEST_LOG_LOSS = {"premier-league": 0.98211, "la-liga": 0.96830}


@dataclass(frozen=True)
class LeagueSetup:
    code: str
    history: pd.DataFrame
    features: pd.DataFrame
    readings: pd.DataFrame
    first_training_season: int
    window: int
    goal_dispersion: bool


def silver_history(code: str) -> pd.DataFrame:
    """Silver de produção com os tipos de `read_silver` e a ordem de `compose`."""
    history = load_silver(code)
    history["match_date"] = pd.to_datetime(history["match_date"])
    for column in ("round", "home_goals", "away_goals"):
        history[column] = history[column].astype("Int64")
    return history.sort_values(["season", "match_date", "match_id"]).reset_index(drop=True)


def readings(code: str) -> pd.DataFrame:
    """Leituras de SOG por jogo do silver: soma de atletas (A) e do time com preenchimento pela de atletas (B)."""
    games = league_games(code, COLLECTION_DAY)
    games = games[games["silver_season"].notna() & games["has_summary"]].copy()
    games["season"] = games["silver_season"].astype(int)
    keys = zip(games["season"], games["home_id"], games["away_id"], strict=True)
    games["match_id"] = [match_id(season, home, away) for season, home, away in keys]
    apt = games["season"].isin(APT_SEASONS[code])
    out = pd.DataFrame({"match_id": games["match_id"], "season": games["season"]})
    for side in ("home", "away"):
        athlete = games[f"{side}_sog"].where(apt)
        team = games[f"{side}_team_sog"].fillna(games[f"{side}_sog"]).where(apt)
        out[f"athletes_sog_{side}"] = athlete.to_numpy(dtype=np.float64)
        out[f"team_sog_{side}"] = team.to_numpy(dtype=np.float64)
    return out.reset_index(drop=True)


def linked_for(readings_data: pd.DataFrame, variant: str) -> pd.DataFrame:
    """Formato de `shot_features` do H005: só `SOG`; `SHOT` fica ausente (não entra em nenhuma variante)."""
    return pd.DataFrame(
        {
            "match_id": readings_data["match_id"],
            "shots_home": np.nan,
            "shots_away": np.nan,
            "sog_home": readings_data[f"{variant}_sog_home"],
            "sog_away": readings_data[f"{variant}_sog_away"],
        }
    )


def sog_columns(history: pd.DataFrame, linked: pd.DataFrame) -> pd.DataFrame:
    by_half_life = {h: shot_features(history, linked, h) for h in {H_FOR, H_AGAINST}}
    return assemble_sog(by_half_life, H_FOR, H_AGAINST)


def setup(code: str) -> LeagueSetup:
    pins = load_league_pins(PATHS.league_source_pins, code)
    config = load_model_config(PATHS.gold, LEAGUE_MODEL_CONFIG.format(code=code))
    training = training_config(pins.history_seasons[0])
    history = silver_history(code)
    return LeagueSetup(
        code=code,
        history=history,
        features=compute_features(history, config.rating_params),
        readings=readings(code),
        first_training_season=training.first_training_season,
        window=training.training_seasons_window,
        goal_dispersion=config.goal_dispersion,
    )


def variant_features(league: LeagueSetup, variant: str, history: pd.DataFrame | None = None) -> pd.DataFrame:
    history = league.history if history is None else history
    features = league.features[league.features["season"] <= history["season"].max()]
    sog = sog_columns(history, linked_for(league.readings, variant))
    return features.merge(sog, on="match_id", how="left")


def predictions(league: LeagueSetup, features: pd.DataFrame, feature_set: str, seasons: Iterable[int]) -> pd.DataFrame:
    return walk_forward_full(
        features,
        seasons,
        feature_set,
        league.first_training_season,
        window=league.window,
        goal_dispersion=league.goal_dispersion,
    )


def evaluated(code: str, seasons: Iterable[int]) -> list[int]:
    return [season for season in seasons if season in APT_SEASONS[code]]


def run_league(code: str) -> dict[str, object]:
    league = setup(code)
    seasons = [*VALIDATION, *TEST]
    runs = {
        "producao": predictions(league, league.features, BASE_SET, seasons),
        "A_atletas": predictions(league, variant_features(league, "athletes"), SOG_SET, seasons),
        "B_time": predictions(league, variant_features(league, "team"), SOG_SET, seasons),
    }
    validation, test = evaluated(code, VALIDATION), evaluated(code, TEST)
    reproduction = summarize_full(runs["producao"], TEST)["log_loss_1x2"]
    validation_losses = {name: summarize_full(run, validation)["log_loss_1x2"] for name, run in runs.items()}
    chosen = select_with_parsimony(validation_losses, {"producao": 0.0, "A_atletas": 1.0, "B_time": 1.0})
    result: dict[str, object] = {
        "liga": code,
        "temporadas_validacao": validation,
        "temporadas_teste": test,
        "reproducao_teste_1x2": reproduction,
        "reproducao_referencia": REFERENCE_TEST_LOG_LOSS[code],
        "reproducao_ok": abs(reproduction - REFERENCE_TEST_LOG_LOSS[code]) < 1e-5,
        "validacao_1x2": validation_losses,
        "escolhida": chosen,
        "teste": {name: summarize_full(run, test) for name, run in runs.items()},
        "teste_pareado": {
            name: paired(runs["producao"], runs[name], test, n_resamples=RESAMPLES, seed=SEED)
            for name in ("A_atletas", "B_time")
        },
        "validacao_pareada": {
            name: paired(runs["producao"], runs[name], validation, n_resamples=RESAMPLES, seed=SEED)
            for name in ("A_atletas", "B_time")
        },
        "cobertura_leituras": coverage(league),
        "sanidade_S1": sanity_dates(league),
        "sanidade_S2": sanity_future(league, runs),
    }
    result["veredito"] = verdict(chosen, result["teste_pareado"])  # type: ignore[arg-type]
    return result


def verdict(chosen: str, test_paired: Mapping[str, Mapping[str, float]]) -> str:
    if chosen == "producao":
        return "REJEITADA"
    difference = test_paired[chosen]
    if difference["1x2_mean"] >= 0:
        return "REJEITADA"
    return "APROVADA" if difference["1x2_ci_high"] < 0 else "PRECISA_REFINO"


def coverage(league: LeagueSetup) -> dict[str, float]:
    """Fração de jogos avaliados com as quatro variáveis de SOG antes da imputação, por variante."""
    seasons = [*evaluated(league.code, VALIDATION), *evaluated(league.code, TEST)]
    result = {}
    for variant in ("athletes", "team"):
        features = variant_features(league, variant)
        subset = features[features["season"].isin(seasons)]
        result[variant] = float(subset[list(SOG_COLUMNS)].notna().all(axis=1).mean())
    return result


def sanity_dates(league: LeagueSetup, n_dates: int = 20) -> float:
    """S1: apagar leituras de jogos na data D ou depois não muda o SOG de jogos até D. Máxima diferença absoluta."""
    seasons = [*evaluated(league.code, VALIDATION), *evaluated(league.code, TEST)]
    history = league.history
    dates = np.sort(history.loc[history["season"].isin(seasons), "match_date"].unique())
    chosen = np.random.default_rng(SEED).choice(dates, size=n_dates, replace=False)
    worst = 0.0
    for variant in ("athletes", "team"):
        full = sog_columns(history, linked_for(league.readings, variant)).set_index("match_id")
        for cutoff in chosen:
            late = set(history.loc[history["match_date"] >= cutoff, "match_id"])
            trimmed = league.readings.copy()
            mask = trimmed["match_id"].isin(late)
            trimmed.loc[mask, [f"{variant}_sog_home", f"{variant}_sog_away"]] = np.nan
            partial = sog_columns(history, linked_for(trimmed, variant)).set_index("match_id")
            early = history.loc[history["match_date"] <= cutoff, "match_id"]
            left = full.loc[early, list(SOG_COLUMNS)].to_numpy(dtype=np.float64)
            right = partial.loc[early, list(SOG_COLUMNS)].to_numpy(dtype=np.float64)
            same_missing = np.isnan(left) == np.isnan(right)
            if not same_missing.all():
                return float("inf")
            difference = np.nan_to_num(np.abs(left - right), nan=0.0)
            worst = max(worst, float(difference.max(initial=0.0)))
    return worst


def sanity_future(league: LeagueSetup, runs: Mapping[str, pd.DataFrame]) -> float:
    """S2: probabilidades da temporada S iguais sem as temporadas posteriores. Máxima diferença absoluta."""
    worst = 0.0
    columns = ["p_home", "p_draw", "p_away", "p_observed_score"]
    for season in [*evaluated(league.code, VALIDATION), *evaluated(league.code, TEST)]:
        history = league.history[league.history["season"] <= season]
        truncated = {
            "producao": predictions(league, league.features[league.features["season"] <= season], BASE_SET, [season]),
            "A_atletas": predictions(league, variant_features(league, "athletes", history), SOG_SET, [season]),
            "B_time": predictions(league, variant_features(league, "team", history), SOG_SET, [season]),
        }
        for name, partial in truncated.items():
            full = runs[name][runs[name]["season"] == season].set_index("match_id")[columns]
            right = partial.set_index("match_id").loc[full.index, columns]
            worst = max(worst, float(np.abs(full.to_numpy() - right.to_numpy()).max()))
    return worst


def main() -> int:
    results = {code: run_league(code) for code in LEAGUES}
    target = Path("notebooks/hipoteses/h013b_resultados.json")
    target.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
    for code, result in results.items():
        print(code, result["escolhida"], result["veredito"], result["reproducao_ok"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
