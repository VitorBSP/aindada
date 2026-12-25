"""H013c — sombra do SOG nas ligas em 2026-27 (card #208). Código de PESQUISA.

Pré-registro: seção H013c de `docs/methodology/validation.md` (commit `1a94a72`), anterior a este código. Reaproveita
a H013b sem mudar parâmetros (`readings`, `linked_for`, `sog_columns`, `predictions`, `sanity_dates`) e o H005b
(`per_match_losses`, `summarize_full`). `src/` não muda. Saídas só com agregados (B1).

Entradas:
- placares até 2025-26: openfootball fixado nos pins (`h013a.load_silver`);
- placares de 2026-27: openfootball nos commits fixados no pré-registro (`fetch_openfootball`, sem alteração);
- SOG: `summary` da ESPN do acervo privado (`espn_summary_ligas/v1`), conferidos pelo SHA-256 do manifesto.
"""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import h013b_sog_ligas as h13b
import numpy as np
import pandas as pd
import zstandard
from h005b_sog_cartola import per_match_losses, summarize_full
from h013a_cobertura_ligas import LEAGUES, game_record, load_silver, match_events, resolve

from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import load_club_registry
from brasileirao.leagues.ingest import history_records, load_league_pins, openfootball_file
from brasileirao.leagues.sources import fetch_openfootball, parse_openfootball

SEASON = 2026
CUTOFF = date(2026, 12, 7)
VARIANT = {"premier-league": "team", "la-liga": "athletes"}
VARIANT_NAME = {"team": "B_time", "athletes": "A_atletas"}
OPENFOOTBALL_2026 = {
    "premier-league": ("england", "1-premierleague.txt", "6e4993ec11ef5f5951ad0d6406f2c98eafa57c34"),
    "la-liga": ("espana", "1-liga.txt", "2a585f770010c88d2bd9875f7ab9ecbcf8a9d5dd"),
}
SEED, RESAMPLES = 2027, 2000
MIN_COVERAGE = 0.90
REPRODUCTION_TOLERANCE = 1e-12
H013B_RESULTS = Path(__file__).with_name("h013b_resultados.json")


# --- entradas -----------------------------------------------------------------------------------------------


def acervo_summaries(acervo: Path, league: str) -> dict[int, dict[str, Any]]:
    """`summary` por temporada do acervo, com o SHA-256 de cada pacote e de cada JSON conferido no manifesto."""
    root = acervo / "espn_summary_ligas" / "v1"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    expected = {
        (row["league"], int(row["season"]), str(row["event_id"])): row["sha256"] for row in manifest["captures"]
    }
    assets = manifest["assets"]
    result: dict[int, dict[str, Any]] = {}
    for package in sorted((root / league).glob("summary_*.tar.zst")):
        season = int(package.stem.split("_")[1].split(".")[0])
        relative = f"{league}/{package.name}"
        asset = assets.get(relative) if isinstance(assets, Mapping) else None
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        if asset is not None and (asset.get("sha256") if isinstance(asset, Mapping) else asset) != digest:
            raise ValueError(f"{relative}: SHA-256 do pacote difere do manifesto")
        summaries: dict[str, Any] = {}
        decompressor = zstandard.ZstdDecompressor()
        with (
            decompressor.stream_reader(io.BytesIO(package.read_bytes())) as stream,
            tarfile.open(fileobj=stream, mode="r|") as archive,
        ):
            for member in archive:
                raw = archive.extractfile(member).read()  # type: ignore[union-attr]
                event_id = member.name.removeprefix("summary_").removesuffix(".json")
                if hashlib.sha256(raw).hexdigest() != expected.get((league, season, event_id)):
                    raise ValueError(f"{relative}/{member.name}: SHA-256 difere do manifesto")
                summaries[event_id] = json.loads(raw)
        result[season] = summaries
    return result


def season_2026(code: str, raw_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Placares de 2026-27 até o corte, do commit fixado; jogo sem placar até o corte é contado e fica fora."""
    repo, path, commit = OPENFOOTBALL_2026[code]
    target = fetch_openfootball(raw_dir, repo, path, commit, [SEASON], {})
    name = openfootball_file(SEASON, path)
    content = (target / name).read_bytes()
    rows = parse_openfootball(content.decode("utf-8"), SEASON)
    until_cutoff = [row for row in rows if row.match_date <= CUTOFF]
    scored = [row for row in until_cutoff if row.home_goals is not None and row.away_goals is not None]
    pins = load_league_pins(PATHS.league_source_pins, code)
    registry = load_club_registry(PATHS.reference / pins.clubs_file)
    records = pd.DataFrame(history_records(scored, registry, f"openfootball@{commit[:12]}"))
    info = {
        "commit": commit,
        "arquivo": f"{repo}/2026-27/{path}",
        "sha256": hashlib.sha256(content).hexdigest(),
        "jogos_ate_o_corte": len(until_cutoff),
        "com_placar": len(scored),
        "sem_placar_fora": len(until_cutoff) - len(scored),
    }
    return records, info


def history(code: str, raw_dir: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    current, info = season_2026(code, raw_dir)
    combined = pd.concat([load_silver(code), current], ignore_index=True)
    combined["match_date"] = pd.to_datetime(combined["match_date"])
    for column in ("round", "home_goals", "away_goals"):
        combined[column] = combined[column].astype("Int64")
    return combined.sort_values(["season", "match_date", "match_id"]).reset_index(drop=True), info


def games_from_summaries(code: str, summaries: Mapping[int, Mapping[str, Any]], silver: pd.DataFrame) -> pd.DataFrame:
    """Um registro por `summary` (encerrado), casado com o silver como na H013a (dois `club_id`, data ± 1 dia)."""
    pins = load_league_pins(PATHS.league_source_pins, code)
    registry = load_club_registry(PATHS.reference / pins.clubs_file)
    rows = []
    for event_id, summary in ((key, value) for season in summaries.values() for key, value in season.items()):
        competition = summary["header"]["competitions"][0]
        sides = {item.get("homeAway"): item for item in competition.get("competitors") or []}
        status = str(((competition.get("status") or {}).get("type") or {}).get("name", ""))
        home = str(((sides.get("home") or {}).get("team") or {}).get("displayName", ""))
        away = str(((sides.get("away") or {}).get("team") or {}).get("displayName", ""))
        rows.append(
            {
                "event_id": event_id,
                "kickoff_utc": str(competition.get("date", "")),
                "status": status,
                "home_id": resolve(registry, code, home),
                "away_id": resolve(registry, code, away),
                "has_summary": True,
                **game_record(summary, event_id),
            }
        )
    frame = pd.DataFrame(rows)
    return match_events(frame, silver)


def readings_from(games: pd.DataFrame, code: str) -> pd.DataFrame:
    """Mesma regra de `h013b.readings`, com 2026-27 incluída como temporada apta (pré-registro)."""
    apt = h13b.APT_SEASONS[code] | {SEASON}
    games = games[games["silver_season"].notna()].copy()
    games["season"] = games["silver_season"].astype(int)
    keys = zip(games["season"], games["home_id"], games["away_id"], strict=True)
    games["match_id"] = [f"{season}-{home}-{away}" for season, home, away in keys]
    selected = games["season"].isin(apt)
    out = pd.DataFrame({"match_id": games["match_id"], "season": games["season"]})
    for side in ("home", "away"):
        athlete = games[f"{side}_sog"].where(selected)
        team = games[f"{side}_team_sog"].fillna(games[f"{side}_sog"]).where(selected)
        out[f"athletes_sog_{side}"] = athlete.to_numpy(dtype=np.float64)
        out[f"team_sog_{side}"] = team.to_numpy(dtype=np.float64)
    return out.reset_index(drop=True)


def league_setup(code: str, history_data: pd.DataFrame, readings_data: pd.DataFrame) -> h13b.LeagueSetup:
    pins = load_league_pins(PATHS.league_source_pins, code)
    config = h13b.load_model_config(PATHS.gold, h13b.LEAGUE_MODEL_CONFIG.format(code=code))
    training = h13b.training_config(pins.history_seasons[0])
    return h13b.LeagueSetup(
        code=code,
        history=history_data,
        features=h13b.compute_features(history_data, config.rating_params),
        readings=readings_data,
        first_training_season=training.first_training_season,
        window=training.training_seasons_window,
        goal_dispersion=config.goal_dispersion,
    )


# --- métricas -----------------------------------------------------------------------------------------------


def paired_with_bonferroni(
    reference: pd.DataFrame, candidate: pd.DataFrame, metrics: Iterable[str] = ("1x2", "score", "cs_home", "cs_away")
) -> dict[str, float]:
    """Diferença pareada (sombra − referência), IC 95% e IC 97,5% (Bonferroni, 2 ligas) com as mesmas reamostragens."""
    left = reference.reset_index(drop=True)
    right = candidate.set_index("match_id").loc[left["match_id"]].reset_index()
    left_losses, right_losses = per_match_losses(left), per_match_losses(right)
    draws = np.random.default_rng(SEED).integers(0, len(left), (RESAMPLES, len(left)))
    result: dict[str, float] = {"n": float(len(left))}
    for metric in metrics:
        difference = right_losses[metric] - left_losses[metric]
        means = difference[draws].mean(axis=1)
        result[f"{metric}_mean"] = float(difference.mean())
        result[f"{metric}_ci95_low"], result[f"{metric}_ci95_high"] = (
            float(x) for x in np.percentile(means, [2.5, 97.5])
        )
        result[f"{metric}_ci975_low"], result[f"{metric}_ci975_high"] = (
            float(x) for x in np.percentile(means, [1.25, 98.75])
        )
    return result


def verdict(paired: Mapping[str, float], coverage_share: float) -> str:
    if coverage_share < MIN_COVERAGE:
        return "inconclusiva_por_dados"
    if paired["1x2_mean"] < 0 and paired["1x2_ci975_high"] < 0:
        return "confirma"
    if paired["1x2_mean"] > 0 and paired["1x2_ci975_low"] > 0:
        return "contraria"
    return "inconclusiva"


def calibration(predictions: pd.DataFrame) -> dict[str, list[dict[str, float]]]:
    """Faixas de 0,1: probabilidade média prevista × frequência observada, no 1X2 (juntos) e no clean sheet."""
    home, away = predictions["home_goals"].to_numpy(int), predictions["away_goals"].to_numpy(int)
    outcome = {"p_home": home > away, "p_draw": home == away, "p_away": home < away}
    clean = {"p_home_clean_sheet": away == 0, "p_away_clean_sheet": home == 0}

    def table(pairs: list[tuple[np.ndarray, np.ndarray]]) -> list[dict[str, float]]:
        probability = np.concatenate([p for p, _ in pairs])
        observed = np.concatenate([o for _, o in pairs]).astype(float)
        bins = np.minimum((probability * 10).astype(int), 9)
        return [
            {
                "faixa": f"{index / 10:.1f}-{(index + 1) / 10:.1f}",
                "n": float((bins == index).sum()),
                "prevista": float(probability[bins == index].mean()),
                "observada": float(observed[bins == index].mean()),
            }
            for index in range(10)
            if (bins == index).any()
        ]

    return {
        "1x2": table([(predictions[column].to_numpy(float), mask) for column, mask in outcome.items()]),
        "clean_sheet": table([(predictions[column].to_numpy(float), mask) for column, mask in clean.items()]),
    }


# --- sanidades ----------------------------------------------------------------------------------------------


def reproduction_gaps(code: str, games: pd.DataFrame) -> dict[str, float]:
    """S1: com os dados até 2025-26, a referência e a variante reproduzem a H013b no teste 2023–2025."""
    stored = json.loads(H013B_RESULTS.read_text(encoding="utf-8"))[code]
    silver = h13b.silver_history(code)
    league = league_setup(code, silver, readings_from(games[games["silver_season"] < SEASON], code))
    variant = VARIANT[code]
    reference = h13b.predictions(league, league.features, h13b.BASE_SET, h13b.TEST)
    candidate = h13b.predictions(league, h13b.variant_features(league, variant), h13b.SOG_SET, h13b.TEST)
    test = h13b.evaluated(code, h13b.TEST)
    return {
        "referencia": abs(
            summarize_full(reference, test)["log_loss_1x2"] - stored["teste"]["producao"]["log_loss_1x2"]
        ),
        "variante": abs(
            summarize_full(candidate, test)["log_loss_1x2"] - stored["teste"][VARIANT_NAME[variant]]["log_loss_1x2"]
        ),
    }


def later_readings_gap(league: h13b.LeagueSetup, variant: str, n_dates: int = 20) -> float:
    """S2: apagar leituras de jogos com data ≥ D não muda o SOG dos jogos até D (20 datas de 2026-27)."""
    history_data = league.history
    dates = np.sort(history_data.loc[history_data["season"] == SEASON, "match_date"].unique())
    chosen = np.random.default_rng(SEED).choice(dates, size=min(n_dates, len(dates)), replace=False)
    full = h13b.sog_columns(history_data, h13b.linked_for(league.readings, variant)).set_index("match_id")
    worst = 0.0
    for cutoff in chosen:
        late = set(history_data.loc[history_data["match_date"] >= cutoff, "match_id"])
        trimmed = league.readings.copy()
        mask = trimmed["match_id"].isin(late)
        trimmed.loc[mask, [f"{variant}_sog_home", f"{variant}_sog_away"]] = np.nan
        partial = h13b.sog_columns(history_data, h13b.linked_for(trimmed, variant)).set_index("match_id")
        early = history_data.loc[history_data["match_date"] <= cutoff, "match_id"]
        left = full.loc[early, list(h13b.SOG_COLUMNS)].to_numpy(dtype=np.float64)
        right = partial.loc[early, list(h13b.SOG_COLUMNS)].to_numpy(dtype=np.float64)
        if not (np.isnan(left) == np.isnan(right)).all():
            return float("inf")
        worst = max(worst, float(np.nan_to_num(np.abs(left - right), nan=0.0).max(initial=0.0)))
    return worst


# --- execução -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LeagueRun:
    result: dict[str, Any]
    reference: pd.DataFrame
    shadow: pd.DataFrame


def run_league(code: str, acervo: Path, raw_dir: Path) -> LeagueRun:
    league_code = LEAGUES[code]
    variant = VARIANT[code]
    history_data, openfootball_info = history(code, raw_dir)
    summaries = acervo_summaries(acervo, league_code)
    games = games_from_summaries(code, summaries, history_data)
    reproduction = reproduction_gaps(code, games)
    if max(reproduction.values()) > REPRODUCTION_TOLERANCE:
        raise AssertionError(f"{code}: a H013b não se reproduz: {reproduction}")
    league = league_setup(code, history_data, readings_from(games, code))
    gap_later = later_readings_gap(league, variant)
    if gap_later != 0.0:
        raise AssertionError(f"{code}: leituras posteriores mudam o SOG: {gap_later}")
    reference = h13b.predictions(league, league.features, h13b.BASE_SET, [SEASON])
    shadow = h13b.predictions(league, h13b.variant_features(league, variant), h13b.SOG_SET, [SEASON])
    evaluated = history_data[(history_data["season"] == SEASON) & (history_data["match_date"].dt.date <= CUTOFF)]
    reference = reference[reference["match_id"].isin(evaluated["match_id"])].reset_index(drop=True)
    shadow = shadow[shadow["match_id"].isin(evaluated["match_id"])].reset_index(drop=True)
    readings_2026 = league.readings[league.readings["match_id"].isin(evaluated["match_id"])]
    usable = readings_2026[[f"{variant}_sog_home", f"{variant}_sog_away"]].notna().all(axis=1)
    espn_2026 = games[games["silver_season"] == SEASON]
    matched = espn_2026[espn_2026["silver_home_goals"].notna()]
    divergent = (
        (matched["home_score_summary"] != matched["silver_home_goals"])
        | (matched["away_score_summary"] != matched["silver_away_goals"])
    ).sum()
    coverage_share = float(usable.sum()) / max(len(evaluated), 1)
    paired = paired_with_bonferroni(reference, shadow)
    result = {
        "liga": code,
        "variante": VARIANT_NAME[variant],
        "corte": CUTOFF.isoformat(),
        "openfootball_2026": openfootball_info,
        "cobertura": {
            "jogos_avaliados": len(evaluated),
            "summary_2026_no_acervo": len(summaries.get(SEASON, {})),
            "summary_2026_casados_com_placar": len(matched),
            "com_sog_utilizavel": int(usable.sum()),
            "inaptos": int(len(evaluated) - usable.sum()),
            "fracao_utilizavel": coverage_share,
            "placar_openfootball_x_espn_divergente": int(divergent),
        },
        "sanidades": {"S1_reproducao_h013b": reproduction, "S2_leituras_posteriores": gap_later},
        "referencia": summarize_full(reference, [SEASON]),
        "sombra": summarize_full(shadow, [SEASON]),
        "pareado": paired,
        "calibracao": {"referencia": calibration(reference), "sombra": calibration(shadow)},
        "veredito": verdict(paired, coverage_share),
    }
    return LeagueRun(result, reference, shadow)


def run(acervo: Path, raw_dir: Path) -> dict[str, Any]:
    return {code: run_league(code, acervo, raw_dir).result for code in LEAGUES}


def jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    return value


__all__ = ["jsonable", "run"]
