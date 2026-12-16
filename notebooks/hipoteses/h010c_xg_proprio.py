"""H010c — xG próprio sem pênaltis (npxG) com pré-treino em PL/LaLiga e Série A desde 2015 (card #209). PESQUISA.

Pré-registro: seção H010c de `docs/methodology/validation.md` (commit `eb20a9a`), anterior a este código e a qualquer
dado real. Reaproveita o H010b (decaimento por jogo, perdas pareadas e veredito) e o H010a (normalização das
coordenadas). Uso da ESPN autorizado pelo dono (2026-12-07) só para pesquisa e cálculo interno; termos `[não lido]`.
`src/` não muda. Saídas só com agregados (B1).

Entrada: parquet de chutes do repositório privado `duckai-aindada-acervo` (branch `claude/h010c-tabelas`), com o
esquema da tabela de chutes do H010a mais `league`, `season` e `match_date`, e o manifesto com o SHA-256 do arquivo.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from h010a_dataset_chutes import normalize
from h010b_xg_proprio import BASE_AWAY, BASE_HOME, decayed_features
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from brasileirao.contracts import MatchStatus
from brasileirao.prediction import goals_model as goals_module

SEED = 2027
SERIE_A = "serie_a"
LEAGUE_ALIASES = {
    "bra.1": SERIE_A,
    "serie_a": SERIE_A,
    "serie-a": SERIE_A,
    "eng.1": "premier_league",
    "premier_league": "premier_league",
    "premier-league": "premier_league",
    "esp.1": "la_liga",
    "la_liga": "la_liga",
    "la-liga": "la_liga",
}
SHOT_COLUMNS = (
    "league",
    "season",
    "match_date",
    "match_key",
    "event_id",
    "period",
    "minute",
    "team_side",
    "is_goal",
    "shot_type",
    "zone",
    "inside_box",
    "body_part",
    "origin",
    "is_penalty",
    "has_assist",
    "raw_x",
    "raw_y",
    "coord_scale",
    "norm_x",
    "norm_y",
    "distance_to_goal",
    "shot_angle",
)
VALIDATION, TEST, SEASON_2026 = range(2018, 2022), range(2022, 2026), range(2026, 2027)
POOLS = ("serie_a", "cross_league")
FEATURE_VARIANTS = ("base", "interacoes")
SHOT_MODELS = tuple((pool, variant) for pool in POOLS for variant in FEATURE_VARIANTS)
SELECTION_MARGIN = 0.0005
CATEGORICAL = ("zone", "body_part", "origin")
NUMERIC = ("has_assist", "inside_box", "distance_to_goal", "shot_angle", "coord_missing")
INTERACTIONS = ("head_x_distance", "head_x_angle", "set_piece_x_distance", "set_piece_x_angle")
SET_PIECES = frozenset({"escanteio", "falta_direta", "bola_parada"})
FORBIDDEN = ("shot_type", "raw_x", "raw_y", "norm_x", "norm_y", "minute", "period", "team_side", "is_penalty")
HALF_LIVES = ((3.0, 8.0), (5.0, 5.0), (5.0, 10.0))
SOG_HALF_LIVES = (3.0, 8.0)
COLUMNS = {
    stat: ((f"log_{stat}_for_home", f"log_{stat}_against_away"), (f"log_{stat}_for_away", f"log_{stat}_against_home"))
    for stat in ("sog", "npxg")
}
FEATURE_SETS = {"h010c_sog": ("sog",), "h010c_npxg": ("npxg",), "h010c_sog_npxg": ("sog", "npxg")}


class DeliveryError(ValueError):
    """Entrega do acervo que não pode ser usada (SHA-256, esquema, coordenadas ou marca sintética)."""


def register_feature_sets() -> None:
    """Acrescenta, só neste processo, os conjuntos da pesquisa ao dicionário do modelo de gols."""
    for name, stats in FEATURE_SETS.items():
        home = BASE_HOME + tuple(column for stat in stats for column in COLUMNS[stat][0])
        away = BASE_AWAY + tuple(column for stat in stats for column in COLUMNS[stat][1])
        goals_module.FEATURE_SETS[name] = (home, away)
    for stat in COLUMNS:
        for column in COLUMNS[stat][0] + COLUMNS[stat][1]:
            goals_module.FEATURE_SCALES[column] = 1.0


# ------------------------------------------------------------------------------------------------------- entrada


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_sha256(manifest: Mapping[str, Any], file_name: str) -> str:
    """SHA-256 do arquivo no manifesto: `files` como {nome: sha}, {nome: {sha256}} ou lista de {file|path, sha256}."""
    files = manifest.get("files")
    if isinstance(files, Mapping) and isinstance(files.get(file_name), str):
        return str(files[file_name])
    if isinstance(files, Mapping) and isinstance(files.get(file_name), Mapping):
        nested = files[file_name].get("sha256")
        if isinstance(nested, str):
            return nested
    if isinstance(files, list):
        for entry in files:
            name = entry.get("file") or entry.get("path") or ""
            if Path(str(name)).name == file_name and isinstance(entry.get("sha256"), str):
                return str(entry["sha256"])
    raise DeliveryError(f"{file_name} sem SHA-256 no manifesto")


def check_coordinates(shots: pd.DataFrame, tolerance: float = 1e-9) -> int:
    """Recalcula a normalização do H010a a partir de `raw_x/raw_y/coord_scale`; devolve quantas linhas conferiu."""
    checked = 0
    for row in shots[["raw_x", "raw_y", "coord_scale", "norm_x", "norm_y"]].itertuples(index=False):
        raw_x = None if pd.isna(row.raw_x) else float(row.raw_x)
        raw_y = None if pd.isna(row.raw_y) else float(row.raw_y)
        norm_x, norm_y = normalize(raw_x, raw_y, str(row.coord_scale))
        for expected, found in ((norm_x, row.norm_x), (norm_y, row.norm_y)):
            if expected is None:
                if not pd.isna(found):
                    raise DeliveryError("coordenada normalizada sem coordenada bruta")
            elif pd.isna(found) or not math.isclose(expected, float(found), abs_tol=tolerance):
                raise DeliveryError(f"normalização divergente na escala {row.coord_scale}: {expected} × {found}")
        checked += 1
    return checked


def prepare_delivery(shots: pd.DataFrame, allow_synthetic: bool = False) -> pd.DataFrame:
    """Valida o esquema, a liga, a marca sintética e as coordenadas; tipa as colunas."""
    missing = sorted(set(SHOT_COLUMNS) - set(shots.columns))
    if missing:
        raise DeliveryError(f"colunas faltando na entrega: {missing}")
    synthetic = shots["synthetic"].astype(bool).any() if "synthetic" in shots.columns else False
    if synthetic and not allow_synthetic:
        raise DeliveryError("entrega com linhas marcadas synthetic")
    unknown = sorted(set(shots["league"].astype(str)) - set(LEAGUE_ALIASES))
    if unknown:
        raise DeliveryError(f"liga desconhecida: {unknown}")
    prepared = shots.copy()
    prepared["league"] = prepared["league"].astype(str).map(LEAGUE_ALIASES)
    prepared["match_date"] = pd.to_datetime(prepared["match_date"]).dt.normalize()
    for column in ("season", "is_goal", "is_penalty", "has_assist"):
        prepared[column] = prepared[column].astype(int)
    prepared["inside_box"] = prepared["inside_box"].astype("boolean").fillna(False).astype(int)
    for column in CATEGORICAL:
        prepared[column] = prepared[column].astype(str)
    prepared["match_key"] = prepared["match_key"].astype(str)
    check_coordinates(prepared)
    return prepared.reset_index(drop=True)


def load_delivery(parquet_path: Path, manifest_path: Path, allow_synthetic: bool = False) -> pd.DataFrame:
    """Lê a entrega do acervo só se o SHA-256 do parquet bater com o manifesto (`allow_synthetic` só na checagem)."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = expected_sha256(manifest, parquet_path.name)
    found = sha256_file(parquet_path)
    if found != expected:
        raise DeliveryError(f"SHA-256 do parquet {found} difere do manifesto {expected}")
    return prepare_delivery(pd.read_parquet(parquet_path), allow_synthetic)


# ----------------------------------------------------------------------------------------------------- exclusões


def serie_a_exclusions(shots: pd.DataFrame, gold: pd.DataFrame, games: pd.DataFrame | None = None) -> pd.Series:
    """`match_key` excluído da Série A, com o motivo (pré-registro): gols acima do placar, lado desconhecido, H010a."""
    serie_a = shots[shots["league"] == SERIE_A]
    reasons: dict[str, str] = {}
    unknown = serie_a.loc[~serie_a["team_side"].isin(["home", "away"]), "match_key"]
    reasons.update(dict.fromkeys(unknown, "lado_desconhecido"))
    goals = serie_a[serie_a["team_side"].isin(["home", "away"])].pivot_table(
        index="match_key", columns="team_side", values="is_goal", aggfunc="sum", fill_value=0
    )
    official = gold.set_index("match_id")[["home_goals", "away_goals"]]
    for match_key, row in goals.iterrows():
        if match_key not in official.index:
            reasons.setdefault(str(match_key), "fora_do_gold")
            continue
        for side in ("home", "away"):
            scored = official.loc[match_key, f"{side}_goals"]
            if side in row and not pd.isna(scored) and row[side] > int(scored):
                reasons.setdefault(str(match_key), "gols_acima_do_placar")
    if games is not None:
        flagged = games[(games["shots_ratio"] < 0.8) | ~games["goals_match_official"].astype(bool)]
        for match_key in flagged["match_key"].astype(str):
            reasons.setdefault(match_key, "regra_h010a")
    return pd.Series(reasons, name="motivo", dtype=str)


def mark_excluded(shots: pd.DataFrame, excluded: pd.Series) -> pd.DataFrame:
    marked = shots.copy()
    unknown_side = ~marked["team_side"].isin(["home", "away"])
    marked["excluded"] = unknown_side | ((marked["league"] == SERIE_A) & marked["match_key"].isin(excluded.index))
    return marked


def season_cutoffs(gold: pd.DataFrame, seasons: Iterable[int]) -> dict[int, date]:
    """D_S: dia do primeiro jogo da Série A S no gold."""
    return {
        int(season): pd.Timestamp(gold.loc[gold["season"] == season, "match_date"].min()).date() for season in seasons
    }


# ------------------------------------------------------------------------------------------------------ nível 1


def _features(frame: pd.DataFrame, variant: str, pool: str) -> list[str]:
    columns = list(CATEGORICAL) + list(NUMERIC)
    if variant == "interacoes":
        columns += list(INTERACTIONS)
    if pool == "cross_league":
        columns.append("league")
    assert not set(columns) & set(FORBIDDEN)
    return columns


def _with_derived(training: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coordenada ausente: mediana da zona no TREINO (global se a zona não tiver leitura) e indicador; interações."""
    training, test = training.copy(), test.copy()
    for frame in (training, test):
        frame["coord_missing"] = frame["distance_to_goal"].isna().astype(int)
    for column in ("distance_to_goal", "shot_angle"):
        by_zone = training.groupby("zone")[column].median()
        overall = float(training[column].median()) if training[column].notna().any() else 0.0
        for frame in (training, test):
            frame[column] = frame[column].fillna(frame["zone"].map(by_zone)).fillna(overall)
    for frame in (training, test):
        head = (frame["body_part"] == "cabeca").astype(float)
        set_piece = frame["origin"].isin(SET_PIECES).astype(float)
        frame["head_x_distance"] = head * frame["distance_to_goal"]
        frame["head_x_angle"] = head * frame["shot_angle"]
        frame["set_piece_x_distance"] = set_piece * frame["distance_to_goal"]
        frame["set_piece_x_angle"] = set_piece * frame["shot_angle"]
    return training, test


def shot_pipeline(columns: list[str]) -> Pipeline:
    categorical = [column for column in columns if column in (*CATEGORICAL, "league")]
    numeric = [column for column in columns if column not in categorical]
    transformer = ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical),
            ("num", StandardScaler(), numeric),
        ]
    )
    return Pipeline([("features", transformer), ("model", LogisticRegression(C=1.0, max_iter=2000))])


def training_pool(shots: pd.DataFrame, cutoff: date, pool: str) -> pd.DataFrame:
    """Chutes sem pênalti, fora de jogo excluído, com data anterior a D_S (todas as ligas ou só a Série A)."""
    eligible = shots[(shots["is_penalty"] == 0) & ~shots["excluded"] & (shots["match_date"].dt.date < cutoff)]
    return eligible if pool == "cross_league" else eligible[eligible["league"] == SERIE_A]


def fit_predict_season(shots: pd.DataFrame, season: int, cutoff: date, pool: str, variant: str) -> pd.Series:
    """npxG dos chutes sem pênalti da Série A S (índice da tabela), com treino só antes de D_S."""
    training = training_pool(shots, cutoff, pool)
    test = shots[(shots["league"] == SERIE_A) & (shots["season"] == season) & (shots["is_penalty"] == 0)]
    if training.empty or training["is_goal"].nunique() < 2:
        raise ValueError(f"treino insuficiente antes de {cutoff} ({pool})")
    training, test = _with_derived(training, test)
    columns = _features(training, variant, pool)
    model = shot_pipeline(columns).fit(training[columns], training["is_goal"].to_numpy())
    test_inputs = test[columns].assign(league=SERIE_A) if pool == "cross_league" else test[columns]
    return pd.Series(model.predict_proba(test_inputs)[:, 1], index=test.index, dtype=float)


def walk_forward_npxg(
    shots: pd.DataFrame, cutoffs: Mapping[int, date], pool: str, variant: str, seasons: Iterable[int]
) -> pd.Series:
    """npxG fora da amostra por chute sem pênalti da Série A; temporada sem treino possível fica nula."""
    npxg = pd.Series(np.nan, index=shots.index, dtype=float)
    for season in seasons:
        try:
            predicted = fit_predict_season(shots, season, cutoffs[season], pool, variant)
        except ValueError:
            continue
        npxg.loc[predicted.index] = predicted
    return npxg


def choose_shot_model(validation_log_loss: Mapping[tuple[str, str], float]) -> tuple[str, str]:
    """Ordem de complexidade de `SHOT_MODELS`; a mais complexa só ganha melhorando mais que `SELECTION_MARGIN`."""
    chosen = SHOT_MODELS[0]
    for key in SHOT_MODELS[1:]:
        if validation_log_loss[chosen] - validation_log_loss[key] > SELECTION_MARGIN:
            chosen = key
    return chosen


# ------------------------------------------------------------------------------------------------------ nível 2


def penalty_counts(shots: pd.DataFrame) -> pd.DataFrame:
    """Cobranças e gols de pênalti por jogo e lado (relatados à parte; fora do npxG e do nível 2)."""
    penalties = shots[(shots["league"] == SERIE_A) & (shots["is_penalty"] == 1) & ~shots["excluded"]]
    return penalties.groupby(["season", "team_side"]).agg(cobrancas=("is_goal", "size"), gols=("is_goal", "sum"))


def match_npxg(shots: pd.DataFrame, npxg: pd.Series) -> pd.DataFrame:
    """npxG por lado e jogo da Série A; jogo excluído ou de temporada sem previsão fica fora (nulo, nunca 0)."""
    serie_a = shots[(shots["league"] == SERIE_A) & ~shots["excluded"]].assign(npxg=npxg)
    predicted = serie_a.loc[serie_a["npxg"].notna(), "season"].unique()
    readable = serie_a[serie_a["season"].isin(predicted)]
    sums = readable[readable["is_penalty"] == 0].pivot_table(
        index="match_key", columns="team_side", values="npxg", aggfunc="sum", fill_value=0.0
    )
    keys = sorted(readable["match_key"].unique())
    result = pd.DataFrame({"match_id": keys})
    for side in ("home", "away"):
        column = sums[side] if side in sums else pd.Series(dtype=float)
        result[f"npxg_{side}"] = result["match_id"].map(column).fillna(0.0)
    return result


def npxg_features(gold: pd.DataFrame, readings: pd.DataFrame, half_life: float) -> pd.DataFrame:
    """Média com decaimento do npxG até a véspera (mesma função do H010b)."""
    return decayed_features(gold, readings, "npxg", half_life)


def seasons_without_training_readings(
    table: pd.DataFrame, seasons: Iterable[int], columns: Iterable[str], first_training_season: int, window: int = 10
) -> list[int]:
    """Temporadas cujo treino (max(S − window, first)…S − 1) não tem nenhuma leitura numa das colunas.

    Nesses casos a imputação pela média do treino é indefinida: a temporada não pode ser avaliada e precisa ser
    declarada, nunca preenchida com 0.
    """
    missing = []
    for season in seasons:
        lower = max(first_training_season, season - window)
        training = table[(table["season"] >= lower) & (table["season"] < season)]
        if any(training[column].notna().sum() == 0 for column in columns):
            missing.append(int(season))
    return missing


def assemble(by_half_life: Mapping[float, pd.DataFrame], stat: str, h_for: float, h_against: float) -> pd.DataFrame:
    made = by_half_life[h_for][["match_id", f"log_{stat}_for_home", f"log_{stat}_for_away"]]
    conceded = by_half_life[h_against][["match_id", f"log_{stat}_against_home", f"log_{stat}_against_away"]]
    return made.merge(conceded, on="match_id", how="outer")


# ------------------------------------------------------------------------------------------- sanidades (iguais a 0,0)


def sanity_future_outcomes(
    shots: pd.DataFrame, cutoffs: Mapping[int, date], season: int, key: tuple[str, str]
) -> float:
    """Embaralha `is_goal` dos chutes com data ≥ D_S (todas as ligas); diferença máxima no npxG de S."""
    cutoff = cutoffs[season]
    shuffled = shots.copy()
    future = shuffled["match_date"].dt.date >= cutoff
    generator = np.random.default_rng(SEED)
    shuffled.loc[future, "is_goal"] = generator.permutation(shuffled.loc[future, "is_goal"].to_numpy())
    original = fit_predict_season(shots, season, cutoff, *key)
    again = fit_predict_season(shuffled, season, cutoff, *key)
    return float(np.abs(original.to_numpy() - again.loc[original.index].to_numpy()).max())


def sanity_cross_league_cut(shots: pd.DataFrame, cutoffs: Mapping[int, date], season: int, variant: str) -> float:
    """Remove e altera chutes de PL/LaLiga com data ≥ D_S; diferença máxima no npxG de S (pool cross-league)."""
    cutoff = cutoffs[season]
    foreign_late = (shots["league"] != SERIE_A) & (shots["match_date"].dt.date >= cutoff)
    removed = shots[~foreign_late]
    altered = shots.copy()
    altered.loc[foreign_late, "is_goal"] = 1 - altered.loc[foreign_late, "is_goal"]
    original = fit_predict_season(shots, season, cutoff, "cross_league", variant)
    gaps = [
        float(
            np.abs(
                original.to_numpy()
                - fit_predict_season(frame, season, cutoff, "cross_league", variant).loc[original.index].to_numpy()
            ).max()
        )
        for frame in (removed, altered)
    ]
    return max(gaps)


def sanity_future_readings(
    gold: pd.DataFrame, readings: pd.DataFrame, stat: str, half_life: float, sample: pd.DataFrame
) -> float:
    """Embaralha as leituras de jogos com data ≥ D; diferença máxima nas variáveis dos jogos de D."""
    generator = np.random.default_rng(SEED)
    base = decayed_features(gold, readings, stat, half_life).set_index("match_id")
    finished = gold[gold["status"] == MatchStatus.FINISHED.value]
    gap = 0.0
    for match in sample.itertuples(index=False):
        future_ids = set(finished.loc[finished["match_date"] >= match.match_date, "match_id"])
        corrupted = readings.copy()
        mask = corrupted["match_id"].isin(future_ids)
        for column in (f"{stat}_home", f"{stat}_away"):
            corrupted.loc[mask, column] = generator.permutation(corrupted.loc[mask, column].to_numpy()) * 3 + 1
        again = decayed_features(gold, corrupted, stat, half_life).set_index("match_id")
        left, right = base.loc[match.match_id].to_numpy(dtype=float), again.loc[match.match_id].to_numpy(dtype=float)
        both_nan = np.isnan(left) & np.isnan(right)
        gap = max(gap, float(np.nanmax(np.where(both_nan, 0.0, np.abs(left - right)))))
    return gap


# --------------------------------------------------------------------------------------------- dados sintéticos


@dataclass(frozen=True)
class SyntheticDelivery:
    shots: pd.DataFrame
    parquet: Path
    manifest: Path


def synthetic_shots(gold: pd.DataFrame, foreign_seasons: Iterable[int], seed: int = SEED) -> pd.DataFrame:
    """Chutes SINTÉTICOS (coluna `synthetic=True`): Série A coerente com o placar do gold, PL/LaLiga inventados.

    Só para validar o pipeline; nada aqui é dado real. Metade das coordenadas na escala 0–1 e metade na 0–100.
    """
    generator = np.random.default_rng(seed)
    zones = ("pequena_area", "centro_area", "lateral_area", "fora_area", "longa_distancia")
    bodies = ("pe_direito", "pe_esquerdo", "cabeca")
    origins = ("bola_rolando", "escanteio", "falta_direta", "contra_ataque")
    rows: list[dict[str, Any]] = []

    def shot(league: str, season: int, day: pd.Timestamp, key: str, side: str, goal: int, penalty: int) -> None:
        scale = "0-1" if generator.random() < 0.5 else "0-100"
        norm_x, norm_y = float(generator.uniform(60, 99)), float(generator.uniform(20, 80))
        raw_x, raw_y = ((100 - norm_x) / 50, (100 - norm_y) / 100) if scale == "0-1" else (norm_x, norm_y)
        recomputed_x, recomputed_y = normalize(raw_x, raw_y, scale)
        depth = (100 - recomputed_x) / 100 * 105
        lateral = (recomputed_y - 50) / 100 * 68
        rows.append(
            {
                "league": league,
                "season": season,
                "match_date": day,
                "match_key": key,
                "event_id": f"synthetic-{len(rows)}",
                "period": 1,
                "minute": 10,
                "team_side": side,
                "is_goal": goal,
                "shot_type": "synthetic",
                "zone": "penalti" if penalty else str(generator.choice(zones)),
                "inside_box": True,
                "body_part": str(generator.choice(bodies)),
                "origin": "penalti" if penalty else str(generator.choice(origins)),
                "is_penalty": penalty,
                "has_assist": int(generator.random() < 0.6),
                "raw_x": raw_x,
                "raw_y": raw_y,
                "coord_scale": scale,
                "norm_x": recomputed_x,
                "norm_y": recomputed_y,
                "distance_to_goal": math.hypot(depth, lateral),
                "shot_angle": float(generator.uniform(5, 60)),
                "synthetic": True,
            }
        )

    finished = gold[gold["status"] == MatchStatus.FINISHED.value]
    for match in finished.itertuples(index=False):
        for side, goals in (("home", int(match.home_goals)), ("away", int(match.away_goals))):
            for _ in range(goals):
                penalty = int(generator.random() < 0.1)
                shot(SERIE_A, int(match.season), match.match_date, str(match.match_id), side, 1, penalty)
            if generator.random() < 0.05:
                shot(SERIE_A, int(match.season), match.match_date, str(match.match_id), side, 0, 1)
            for _ in range(int(generator.integers(5, 12))):
                shot(SERIE_A, int(match.season), match.match_date, str(match.match_id), side, 0, 0)
    first_day = pd.Timestamp(finished["match_date"].min())
    for league in ("premier_league", "la_liga"):
        for season in foreign_seasons:
            for game in range(60):
                day = (
                    first_day
                    - pd.Timedelta(days=400)
                    + pd.Timedelta(days=int(season - min(foreign_seasons)) * 365 + game * 5)
                )
                key = f"synthetic-{league}-{season}-{game}"
                for side in ("home", "away"):
                    for _ in range(int(generator.integers(6, 12))):
                        shot(league, int(season), day, key, side, int(generator.random() < 0.11), 0)
    return pd.DataFrame(rows)


def write_synthetic_delivery(shots: pd.DataFrame, directory: Path) -> SyntheticDelivery:
    directory.mkdir(parents=True, exist_ok=True)
    parquet = directory / "h010c_shots_synthetic.parquet"
    shots.to_parquet(parquet, index=False)
    manifest = directory / "manifest.json"
    manifest.write_text(
        json.dumps({"synthetic": True, "files": {parquet.name: sha256_file(parquet)}}, indent=1), encoding="utf-8"
    )
    return SyntheticDelivery(shots, parquet, manifest)
