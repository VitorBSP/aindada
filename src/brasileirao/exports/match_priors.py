"""Probabilidades pré-jogo por partida, point-in-time, para o contrato da futura Base Global de Partidas.

Cada linha é uma partida com a previsão que o modelo faria ANTES da rodada dela, usando só partidas
encerradas em datas anteriores ao primeiro jogo da rodada (zero leakage temporal, AGENTS.md). O motor é o
mesmo dos snapshots: ratings Elo e ataque/defesa (`RatingEngine`) e `GoalsModel` (Poisson/Dixon-Coles com
dispersão), com a configuração de `data/gold/model_config.json`. Nada aqui sorteia: o resultado é determinístico.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from brasileirao.config import MODEL_VERSION, PATHS, ModelTrainingConfig
from brasileirao.contracts import MatchStatus
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.ingest import confirmed_kickoff_utc, sha256_of
from brasileirao.data_pipeline.team_shots import TeamShotData, load_team_shot_data
from brasileirao.frame_values import as_int
from brasileirao.pipeline import ModelConfig, shot_features_active
from brasileirao.prediction.goals_model import (
    SHOT_FEATURE_SETS,
    GoalsModel,
    outcome_probabilities,
    total_goals_at_least,
)
from brasileirao.provenance import ProvenanceError, read_composition
from brasileirao.publication_gate import check_g1_gold_sources
from brasileirao.ratings.history import build_state_as_of
from brasileirao.ratings.shots import SOG_MODEL_SUFFIX, ShotState, build_shot_state_as_of
from brasileirao.validation.backtest import training_window

SCHEMA_VERSION = "1.3"
COMPETITION_IDS = {"serie_a": "brasileirao_serie_a"}
EXPORT_STATUSES = (MatchStatus.FINISHED.value, MatchStatus.SCHEDULED.value, MatchStatus.POSTPONED.value)

COLUMNS = [
    "competition_id",
    "season",
    "round",
    "match_id",
    "kickoff_utc",
    "status",
    "home_club_id",
    "home_club_name",
    "home_club_short",
    "away_club_id",
    "away_club_name",
    "away_club_short",
    "home_score",
    "away_score",
    "home_win_probability",
    "draw_probability",
    "away_win_probability",
    "home_expected_goals",
    "away_expected_goals",
    "home_clean_sheet_probability",
    "away_clean_sheet_probability",
    "over_1_5_probability",
    "over_2_5_probability",
    "under_2_5_probability",
    "model_version",
    "as_of_round",
    "simulated_cutoff_date",
    "availability_status",
    "prediction_generated_at_utc",
    "first_available_at_utc",
]
MODEL_COLUMNS = COLUMNS[COLUMNS.index("home_win_probability") : COLUMNS.index("model_version")]
PROBABILITY_COLUMNS = [column for column in MODEL_COLUMNS if column.endswith("_probability")]
SUM_TOLERANCE = 1e-9
PRE_CLOSE = "pre_close"
HISTORICAL_RECONSTRUCTION = "historical_reconstruction"
AVAILABILITY_STATUSES = {
    PRE_CLOSE: "previsão congelada e gravada antes do primeiro jogo da rodada; first_available_at_utc obrigatório",
    HISTORICAL_RECONSTRUCTION: (
        "previsão recalculada depois, com a regra point-in-time; serve para pesquisa e avaliação, nunca como "
        "prova do que era conhecido no corte; first_available_at_utc nulo"
    ),
}
BRASILIA_END_OF_DAY_UTC_OFFSET = timedelta(hours=27)


class ExportError(RuntimeError):
    """Entrada ou saída que violaria uma regra de integridade do export."""


def point_in_time_view(matches_data: pd.DataFrame, cutoff: date) -> pd.DataFrame:
    """Calendário completo, mas com placar e status de partida depois de `cutoff` apagados.

    O calendário (quem joga com quem) é público antes da temporada; o resultado de um jogo depois do corte
    nunca chega ao motor, mesmo que o chamador passe a base inteira.
    """
    view = matches_data.copy()
    hidden = view["match_date"].dt.date > cutoff
    view.loc[hidden, ["home_goals", "away_goals"]] = pd.NA
    view.loc[hidden & (view["status"] == MatchStatus.FINISHED.value), "status"] = MatchStatus.SCHEDULED.value
    return view


def round_view(matches_data: pd.DataFrame, cutoff: date, season: int, round_number: int) -> pd.DataFrame:
    """Visão point-in-time da rodada `round_number`: até `cutoff` e sem jogos da temporada com rodada >= a dela.

    Um jogo de rodada futura antecipado para antes do corte não entra nos ratings da rodada, e por isso
    `as_of_round < round` vale em toda linha.
    """
    view = point_in_time_view(matches_data, cutoff)
    later = (view["season"] == season) & (view["round"] >= round_number)
    view.loc[later, ["home_goals", "away_goals"]] = pd.NA
    view.loc[later & (view["status"] == MatchStatus.FINISHED.value), "status"] = MatchStatus.SCHEDULED.value
    return view


def round_cutoffs(season_matches: pd.DataFrame) -> dict[int, date]:
    """Para cada rodada, o último dia anterior ao primeiro jogo dela (data da base, em Brasília)."""
    first_days = season_matches.groupby("round")["match_date"].min()
    return {
        int(str(round_number)): first_day.date() - timedelta(days=1) for round_number, first_day in first_days.items()
    }


@dataclass(frozen=True)
class PriorInputs:
    matches_data: pd.DataFrame
    registry: ClubRegistry
    model_config: ModelConfig
    training: ModelTrainingConfig
    shot_data: TeamShotData | None = None

    def sog_active(self, season: int) -> bool:
        return shot_features_active(self.model_config, season, self.shot_data)

    def model_version(self, season: int) -> str:
        """`MODEL_VERSION`, com o sufixo do SOG (ADR-0022) nas temporadas em que ele vale."""
        return f"{MODEL_VERSION}+{SOG_MODEL_SUFFIX}" if self.sog_active(season) else MODEL_VERSION

    def shot_features(self, view: pd.DataFrame, cutoff: date) -> tuple[ShotState, pd.DataFrame]:
        if self.shot_data is None:
            raise ExportError("SOG ativo sem leituras da ESPN")
        return build_shot_state_as_of(view, self.shot_data.linked, cutoff, self.model_config.shot_features)


def _fit_season_model(inputs: PriorInputs, season: int, first_round: int, first_cutoff: date) -> tuple[GoalsModel, int]:
    """Modelo de gols da temporada: treina só com temporadas anteriores, com ratings até o corte da rodada 1."""
    view = round_view(inputs.matches_data, first_cutoff, season, first_round)
    _, features = build_state_as_of(view, first_cutoff, season, inputs.model_config.rating_params)
    feature_set = inputs.model_config.feature_set
    if inputs.sog_active(season):
        feature_set = SHOT_FEATURE_SETS[feature_set]
        _, shot_features = inputs.shot_features(view, first_cutoff)
        features = features.merge(shot_features, on="match_id", how="left")
    if features.empty:
        raise ExportError(f"temporada {season}: sem histórico anterior para treinar o modelo")
    training_features = training_window(
        features, season, inputs.training.training_seasons_window, inputs.training.first_training_season
    )
    if training_features.empty:
        raise ExportError(f"temporada {season}: sem histórico anterior para treinar o modelo")
    model = GoalsModel.fit(
        training_features,
        feature_set,
        alpha=inputs.training.poisson_alpha,
        max_goals=inputs.training.max_goals,
        draw_inflation=inputs.model_config.draw_inflation,
        goal_dispersion=inputs.model_config.goal_dispersion,
    )
    return model, int(features["season"].min())


def _as_of_round(view: pd.DataFrame, season: int, cutoff: date, round_number: int) -> int:
    used = view[
        (view["season"] == season)
        & (view["status"] == MatchStatus.FINISHED.value)
        & (view["match_date"].dt.date <= cutoff)
        & (view["round"] < round_number)
    ]
    return int(used["round"].max()) if len(used) else 0


def _round_rows(
    inputs: PriorInputs,
    model: GoalsModel,
    season: int,
    round_number: int,
    cutoff: date,
    round_matches: pd.DataFrame,
    competition_id: str,
    generated_at_utc: str,
) -> list[dict[str, Any]]:
    view = round_view(inputs.matches_data, cutoff, season, round_number)
    engine, _ = build_state_as_of(view, cutoff, season, inputs.model_config.rating_params)
    as_of_round = _as_of_round(view, season, cutoff, round_number)
    feature_rows = [
        engine.pre_match_features(str(match.home_id), str(match.away_id)) for match in round_matches.itertuples()
    ]
    if inputs.sog_active(season):
        shot_state, _ = inputs.shot_features(view, cutoff)
        feature_rows = [
            {**row, **shot_state.pair_features(str(match.home_id), str(match.away_id))}
            for row, match in zip(feature_rows, round_matches.itertuples(), strict=True)
        ]
    features = pd.DataFrame(feature_rows)
    matrices = model.score_probabilities(features)
    home_rate, away_rate = model.expected_goals(features)
    markets = market_probabilities(matrices)
    rows: list[dict[str, Any]] = []
    for position, match in enumerate(round_matches.itertuples()):
        home, away = inputs.registry.clubs[str(match.home_id)], inputs.registry.clubs[str(match.away_id)]
        finished = str(match.status) == MatchStatus.FINISHED.value
        rows.append(
            {
                "competition_id": competition_id,
                "season": season,
                "round": round_number,
                "match_id": f"{season}-{home.club_id}-{away.club_id}",
                "kickoff_utc": _kickoff_text(match),
                "status": str(match.status),
                "home_club_id": home.club_id,
                "home_club_name": home.display_name,
                "home_club_short": home.short_name,
                "away_club_id": away.club_id,
                "away_club_name": away.display_name,
                "away_club_short": away.short_name,
                "home_score": as_int(match.home_goals) if finished else None,
                "away_score": as_int(match.away_goals) if finished else None,
                "home_win_probability": float(markets["home_win"][position]),
                "draw_probability": float(markets["draw"][position]),
                "away_win_probability": float(markets["away_win"][position]),
                "home_expected_goals": float(home_rate[position]),
                "away_expected_goals": float(away_rate[position]),
                "home_clean_sheet_probability": float(markets["home_clean_sheet"][position]),
                "away_clean_sheet_probability": float(markets["away_clean_sheet"][position]),
                "over_1_5_probability": float(markets["over_1_5"][position]),
                "over_2_5_probability": float(markets["over_2_5"][position]),
                "under_2_5_probability": float(markets["under_2_5"][position]),
                "model_version": inputs.model_version(season),
                "as_of_round": as_of_round,
                "simulated_cutoff_date": cutoff.isoformat(),
                "availability_status": HISTORICAL_RECONSTRUCTION,
                "prediction_generated_at_utc": generated_at_utc,
                "first_available_at_utc": None,
            }
        )
    return rows


def market_probabilities(matrices: npt.NDArray[np.float64]) -> dict[str, npt.NDArray[np.float64]]:
    """Mercados derivados da matriz de placares (n, gols+1, gols+1), índice [mandante, visitante]."""
    outcome = outcome_probabilities(matrices)
    over_2_5 = total_goals_at_least(matrices, 3)
    return {
        "home_win": outcome[:, 0],
        "draw": outcome[:, 1],
        "away_win": outcome[:, 2],
        "home_clean_sheet": matrices[:, :, 0].sum(axis=1),
        "away_clean_sheet": matrices[:, 0, :].sum(axis=1),
        "over_1_5": total_goals_at_least(matrices, 2),
        "over_2_5": over_2_5,
        "under_2_5": 1.0 - over_2_5,
    }


def _kickoff_text(match: Any) -> str | None:
    kickoff = confirmed_kickoff_utc(getattr(match, "kickoff_utc", None), getattr(match, "kickoff_time_confirmed", None))
    if kickoff is None:
        return None
    return datetime.fromisoformat(kickoff).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_match_priors(
    inputs: PriorInputs,
    seasons: list[int],
    competition: str = "serie_a",
    generated_at: datetime | None = None,
) -> pd.DataFrame:
    """Uma linha por partida de `seasons`, com a previsão feita antes da rodada dela.

    Toda linha sai como `historical_reconstruction`: o exportador recalcula, não congela. `pre_close` só vale para
    previsões gravadas antes do jogo (registro prospectivo, ADR-0018), que este módulo não produz.
    """
    generated_at_utc = _utc_text(generated_at or datetime.now(tz=UTC))
    if competition not in COMPETITION_IDS:
        raise ExportError(f"competição desconhecida {competition!r}; disponíveis: {sorted(COMPETITION_IDS)}")
    competition_id = COMPETITION_IDS[competition]
    matches_data = inputs.matches_data
    all_rows: list[dict[str, Any]] = []
    for season in sorted(seasons):
        season_matches = matches_data[
            (matches_data["season"] == season) & matches_data["status"].isin(EXPORT_STATUSES)
        ].sort_values(["round", "match_date", "match_id"])
        if season_matches.empty:
            raise ExportError(f"temporada {season} sem partidas na base gold")
        if season_matches["round"].isna().any():
            raise ExportError(f"temporada {season} tem partidas sem rodada")
        cutoffs = round_cutoffs(season_matches)
        first_round = min(cutoffs)
        model, _ = _fit_season_model(inputs, season, first_round, cutoffs[first_round])
        for round_number, round_matches in season_matches.groupby("round", sort=True):
            number = int(str(round_number))
            all_rows.extend(
                _round_rows(
                    inputs, model, season, number, cutoffs[number], round_matches, competition_id, generated_at_utc
                )
            )
    frame = pd.DataFrame(all_rows, columns=COLUMNS)
    frame["season"] = frame["season"].astype("int64")
    frame["round"] = frame["round"].astype("int64")
    frame["as_of_round"] = frame["as_of_round"].astype("int64")
    frame["home_score"] = frame["home_score"].astype("Int64")
    frame["away_score"] = frame["away_score"].astype("Int64")
    return frame.sort_values(["season", "round", "kickoff_utc", "match_id"], na_position="last").reset_index(drop=True)


def _utc_text(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_match_priors(frame: pd.DataFrame, expected_per_season: int | None = None) -> dict[str, Any]:
    """Falha (`ExportError`) se o contrato for violado; devolve o resumo de validação."""
    problems: list[str] = []
    if list(frame.columns) != COLUMNS:
        problems.append("colunas diferentes do schema canônico")
    if frame["match_id"].duplicated().any():
        problems.append(f"{int(frame['match_id'].duplicated().sum())} match_id repetidos")
    numeric = frame[MODEL_COLUMNS]
    nan_count = int(numeric.isna().sum().sum())
    if nan_count:
        problems.append(f"{nan_count} NaN em probabilidades ou gols esperados")
    if ((frame[PROBABILITY_COLUMNS] < 0) | (frame[PROBABILITY_COLUMNS] > 1)).any().any():
        problems.append("probabilidade fora de [0, 1]")
    outcome_sum = frame[["home_win_probability", "draw_probability", "away_win_probability"]].sum(axis=1)
    if (np.abs(outcome_sum - 1.0) > SUM_TOLERANCE).any():
        problems.append("vitória/empate/derrota não somam 1")
    totals = frame["over_2_5_probability"] + frame["under_2_5_probability"]
    if (np.abs(totals - 1.0) > SUM_TOLERANCE).any():
        problems.append("over 2,5 e under 2,5 não somam 1")
    if (frame["over_2_5_probability"] > frame["over_1_5_probability"] + SUM_TOLERANCE).any():
        problems.append("over 2,5 maior que over 1,5")
    if (frame[["home_expected_goals", "away_expected_goals"]] <= 0).any().any():
        problems.append("gols esperados não positivos")
    finished = frame["status"] == MatchStatus.FINISHED.value
    if frame.loc[~finished, ["home_score", "away_score"]].notna().any().any():
        problems.append("partida não encerrada com placar")
    if frame.loc[finished, ["home_score", "away_score"]].isna().any().any():
        problems.append("partida encerrada sem placar")
    if not set(frame["status"]) <= set(EXPORT_STATUSES):
        problems.append("status fora de finished/scheduled/postponed")
    if not set(frame["availability_status"]) <= set(AVAILABILITY_STATUSES):
        problems.append("availability_status fora de pre_close/historical_reconstruction")
    pre_close = frame["availability_status"] == PRE_CLOSE
    if frame.loc[pre_close, "first_available_at_utc"].isna().any():
        problems.append("linha pre_close sem first_available_at_utc")
    if frame.loc[~pre_close, "first_available_at_utc"].notna().any():
        problems.append("reconstrução histórica com first_available_at_utc preenchido")
    if (frame["as_of_round"] >= frame["round"]).any():
        problems.append(f"{int((frame['as_of_round'] >= frame['round']).sum())} linhas com as_of_round >= round")
    counts = {int(str(season)): int(count) for season, count in frame.groupby("season").size().items()}
    if expected_per_season is not None:
        wrong = {season: count for season, count in counts.items() if count != expected_per_season}
        if wrong:
            problems.append(f"contagem por temporada diferente de {expected_per_season}: {wrong}")
    if problems:
        raise ExportError("; ".join(problems))
    return {
        "n_rows": len(frame),
        "rows_by_season": counts,
        "rows_by_status": {str(status): int(count) for status, count in frame.groupby("status").size().items()},
        "nan_in_model_columns": nan_count,
        "max_abs_outcome_sum_error": float(np.abs(outcome_sum - 1.0).max()),
        "duplicated_match_id": 0,
        "rows_by_availability_status": {
            str(status): int(count) for status, count in frame.groupby("availability_status").size().items()
        },
    }


def frozen_parameters_provenance(
    model_config_path: Path, backtest_report_path: Path, shot_features: dict[str, Any] | None = None
) -> dict[str, Any]:
    """De onde vêm os parâmetros usados: o backtest que os escolheu e o arquivo congelado, com hashes.

    `shot_features` (ADR-0022) só entra quando o SOG vale em alguma temporada exportada.
    """
    if not backtest_report_path.exists():
        raise ExportError(f"{backtest_report_path} ausente: sem ele não há como provar a origem dos parâmetros")
    report = json.loads(backtest_report_path.read_text(encoding="utf-8"))
    extra = {} if shot_features is None else {"shot_features": shot_features}
    return {
        "model_version": MODEL_VERSION,
        "report_model_version": report.get("model_version"),
        "model_version_matches_report": report.get("model_version") == MODEL_VERSION,
        "recalibrated_in_this_run": False,
        "selection_seasons": report.get("validation_seasons"),
        "test_seasons_out_of_sample": report.get("test_seasons"),
        "selection_rule": report.get("selection_rule"),
        "chosen_feature_set": report.get("chosen_feature_set"),
        "backtest_generated_at_utc": report.get("generated_at"),
        "model_config": {"path": _display_path(model_config_path), "sha256": sha256_of(model_config_path)},
        "backtest_report": {"path": _display_path(backtest_report_path), "sha256": sha256_of(backtest_report_path)},
        **extra,
    }


def _shot_features_record(inputs: PriorInputs, seasons: list[int]) -> dict[str, Any] | None:
    active = [season for season in sorted(seasons) if inputs.sog_active(season)]
    if not active:
        return None
    params = inputs.model_config.shot_features
    return {
        "source": params.source,
        "h_for": params.h_for,
        "h_against": params.h_against,
        "from_season": params.from_season,
        "active_seasons": active,
        "model_version_suffix": SOG_MODEL_SUFFIX,
        "selection": "H005b (notebooks/hipoteses/H005b_sog_para_cartola.ipynb); promoção pelo ADR-0022",
        "imputation": "clube sem histórico de SOG: média do treino da temporada",
    }


def _cutoff_end_utc(cutoff: date) -> datetime:
    """Fim do dia do corte em Brasília (UTC−3), em UTC."""
    return datetime(cutoff.year, cutoff.month, cutoff.day, tzinfo=UTC) + BRASILIA_END_OF_DAY_UTC_OFFSET


def eligible_cut_assessment(frame: pd.DataFrame, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Por corte (temporada e rodada), se a captura das fontes prova que os insumos já eram conhecidos.

    Prova só existe quando toda fonte usada foi capturada até o fim do dia do corte. Fonte baixada depois
    (dataset pós-temporada, API consultada hoje) deixa o corte `unverified_capture_after_cutoff`, sem estimativa.
    Evidência externa (snapshots publicados) pode promover um corte, mas não é lida aqui.
    """
    captures = [
        (str(entry.get("source_name")), datetime.fromisoformat(str(entry["retrieved_at"])))
        for entry in sources
        if entry.get("retrieved_at")
    ]
    cuts: list[dict[str, Any]] = []
    for (season, round_number), cut in frame.groupby(["season", "round"], sort=True):
        cutoff = date.fromisoformat(str(cut["simulated_cutoff_date"].iloc[0]))
        limit = _cutoff_end_utc(cutoff)
        late = sorted({name for name, moment in captures if moment.astimezone(UTC) > limit})
        if not captures:
            status = "unverified_no_capture_record"
        elif late:
            status = "unverified_capture_after_cutoff"
        else:
            status = "verified_capture_before_cutoff"
        cuts.append(
            {
                "season": int(str(season)),
                "round": int(str(round_number)),
                "simulated_cutoff_date": cutoff.isoformat(),
                "n_matches": len(cut),
                "status": status,
                "sources_captured_after_cutoff": late,
            }
        )
    by_status: dict[str, int] = {}
    for record in cuts:
        by_status[record["status"]] = by_status.get(record["status"], 0) + 1
    return {
        "method": (
            "um corte é verificado só se toda fonte da composição foi capturada (retrieved_at) até o fim do dia do "
            "corte em Brasília; sem estimativa de disponibilidade para dataset pós-temporada"
        ),
        "n_cuts": len(cuts),
        "cuts_by_status": by_status,
        "strict_gate_eligible_cuts": by_status.get("verified_capture_before_cutoff", 0),
        "cuts": cuts,
    }


def _git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(PATHS.root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() or None


def _source_entries(composition: dict[str, Any], seasons: list[int]) -> list[dict[str, Any]]:
    wanted = set(seasons)
    entries = []
    for entry in composition.get("sources") or []:
        covered = sorted(wanted & {int(season) for season in entry.get("seasons", [])})
        if covered:
            entries.append({**entry, "seasons": covered})
    return entries


def check_sources(matches_data: pd.DataFrame, composition: dict[str, Any], seasons: list[int]) -> None:
    findings = check_g1_gold_sources(matches_data, composition)
    if findings:
        raise ProvenanceError("; ".join(finding.detail for finding in findings))
    covered = {int(season) for season in (composition.get("seasons") or {})}
    missing = sorted(set(seasons) - covered)
    if missing:
        raise ProvenanceError(f"temporadas sem fonte na composição: {missing}")


def build_manifest(
    frame: pd.DataFrame,
    summary: dict[str, Any],
    inputs: PriorInputs,
    composition: dict[str, Any],
    seasons: list[int],
    competition: str,
    outputs: dict[str, Path],
    gold_path: Path,
    model_config_path: Path,
    clubs_path: Path,
    generated_at: datetime,
    backtest_report_path: Path,
) -> dict[str, Any]:
    sources = _source_entries(composition, seasons)
    shot_record = _shot_features_record(inputs, seasons)
    license_note = (
        "Uso local/protótipo do dono do produto. Dados de partida de terceiros (football-data.org, Adão Duque "
        "v18) não podem ser redistribuídos em lote sem decisão registrada (ADR-0008). Preservar a atribuição "
        "de cada fonte ao exibir."
    )
    model_versions = sorted({str(version) for version in frame["model_version"]}) or [MODEL_VERSION]
    model_extra: dict[str, Any] = {}
    if shot_record is not None and inputs.shot_data is not None:
        sources = [*sources, inputs.shot_data.source_entry(shot_record["active_seasons"])]
        license_note += (
            " Probabilidades das temporadas com SOG dependem de finalizações da ESPN usadas só no cálculo interno "
            "(ADR-0022); nenhum dado da ESPN, bruto ou por jogo, sai neste pacote."
        )
        model_extra = {
            "model_version_by_season": {str(season): inputs.model_version(season) for season in sorted(seasons)},
            "shot_features": shot_record,
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "export": "match_priors",
        "competition": competition,
        "competition_id": COMPETITION_IDS[competition],
        "seasons": sorted(seasons),
        "generated_at": _utc_text(generated_at),
        "columns": COLUMNS,
        "validation": summary,
        "availability_status_values": AVAILABILITY_STATUSES,
        "frozen_parameters_provenance": frozen_parameters_provenance(
            model_config_path, backtest_report_path, shot_record
        ),
        "eligible_cut_assessment": eligible_cut_assessment(frame, sources),
        "model": {
            "model_version": model_versions[-1] if shot_record is not None else MODEL_VERSION,
            "feature_set": inputs.model_config.feature_set,
            "goal_dispersion": inputs.model_config.goal_dispersion,
            "draw_inflation": inputs.model_config.draw_inflation,
            "rating_params": asdict(inputs.model_config.rating_params),
            "training": asdict(inputs.training),
            "seed": None,
            "seed_note": "determinístico: ratings e regressões não sorteiam nada; não há semente",
            "history_first_season": int(inputs.matches_data["season"].min()),
            **model_extra,
        },
        "point_in_time": {
            "rule": (
                "previsão da rodada R usa só partidas encerradas com data (Brasília) anterior ao primeiro jogo "
                "da rodada R; o modelo de gols treina só com temporadas anteriores à da partida"
            ),
            "as_of_round": (
                "maior rodada da temporada entre as partidas usadas, sempre < round (0 = nenhuma da temporada)"
            ),
            "simulated_cutoff_date": "dia anterior ao primeiro jogo da rodada (data da base, em Brasília)",
            "kickoff_utc": "só com horário confirmado na fonte; senão nulo",
        },
        "sources": sources,
        "license": {
            "most_restrictive_status": _most_restrictive(sources),
            "allowed_uses": _common_uses(sources),
            "redistribution": False,
            "note": license_note,
            "attribution": [entry["attribution"] for entry in sources if entry.get("attribution")],
        },
        "inputs": {
            "gold_matches_csv": {"path": _display_path(gold_path), "sha256": sha256_of(gold_path)},
            "clubs_reference": {
                "path": _display_path(PATHS.clubs_reference),
                "sha256": sha256_of(PATHS.clubs_reference),
            },
            "model_config": {"path": _display_path(model_config_path), "sha256": sha256_of(model_config_path)},
        },
        "code": {"git_commit": _git_commit()},
        "outputs": {kind: {"file": path.name, "sha256": sha256_of(path)} for kind, path in outputs.items()},
    }


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PATHS.root))
    except ValueError:
        return str(path)


def _most_restrictive(sources: list[dict[str, Any]]) -> str | None:
    from brasileirao.contracts import LicenseStatus, most_restrictive_license  # noqa: PLC0415

    if not sources:
        return None
    return most_restrictive_license(LicenseStatus(str(entry["license_status"])) for entry in sources).value


def _common_uses(sources: list[dict[str, Any]]) -> list[str]:
    if not sources:
        return []
    common = set(sources[0].get("allowed_uses", []))
    for entry in sources[1:]:
        common &= set(entry.get("allowed_uses", []))
    return sorted(common - {"redistribution"})


def write_match_priors(
    frame: pd.DataFrame,
    output: Path,
    write_csv: bool = False,
) -> dict[str, Path]:
    targets = [output, manifest_path_for(output)] + ([output.with_suffix(".csv")] if write_csv else [])
    existing = [str(path) for path in targets if path.exists()]
    if existing:
        raise ExportError(f"saída já existe e não é sobrescrita (entregas são imutáveis): {existing}")
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(output, index=False, engine="pyarrow")
    outputs = {"parquet": output}
    if write_csv:
        csv_path = output.with_suffix(".csv")
        frame.to_csv(csv_path, index=False)
        outputs["csv"] = csv_path
    return outputs


def manifest_path_for(output: Path) -> Path:
    return output.with_name(f"{output.stem}.manifest.json")


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shot_data_for_seasons(
    matches_data: pd.DataFrame, registry: ClubRegistry, model_config: ModelConfig, seasons: list[int]
) -> TeamShotData | None:
    """Leituras da ESPN só quando o SOG (ADR-0022) vale em alguma temporada pedida."""
    if not any(model_config.shot_features.applies_to(season) for season in seasons):
        return None
    return load_team_shot_data(matches_data, registry)


def export_match_priors(
    competition: str,
    seasons: list[int],
    output: Path,
    matches_data: pd.DataFrame,
    registry: ClubRegistry,
    model_config: ModelConfig,
    gold_path: Path,
    model_config_path: Path,
    silver_dir: Path,
    clubs_path: Path = PATHS.clubs_reference,
    training: ModelTrainingConfig | None = None,
    write_csv: bool = False,
    expected_per_season: int | None = 380,
    backtest_report_path: Path | None = None,
) -> tuple[dict[str, Path], dict[str, Any]]:
    report_path = backtest_report_path or model_config_path.with_name("backtest_report.json")
    composition = read_composition(silver_dir)
    check_sources(matches_data, composition, seasons)
    frozen_parameters_provenance(model_config_path, report_path)
    shot_data = shot_data_for_seasons(matches_data, registry, model_config, seasons)
    inputs = PriorInputs(matches_data, registry, model_config, training or ModelTrainingConfig(), shot_data)
    generated_at = datetime.now(tz=UTC)
    frame = build_match_priors(inputs, seasons, competition, generated_at)
    summary = validate_match_priors(frame, expected_per_season)
    outputs = write_match_priors(frame, output, write_csv)
    manifest = build_manifest(
        frame,
        summary,
        inputs,
        composition,
        seasons,
        competition,
        outputs,
        gold_path,
        model_config_path,
        clubs_path,
        generated_at,
        report_path,
    )
    destination = manifest_path_for(output)
    destination.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**outputs, "manifest": destination}, manifest
