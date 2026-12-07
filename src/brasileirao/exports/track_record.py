"""Acerto rodada a rodada da temporada (`data/api/models/track-record.json`, card #82).

Contrato: `docs/methodology/track-record.md`; quem lê: `apps/web/assets/track-record.js`.

Regras:

- só entra snapshot gravado **antes** da rodada: `reconstructed` explicitamente falso (desconhecido fica de fora),
  `reference_date` anterior ao dia do primeiro jogo da rodada e `generated_at` anterior ao primeiro pontapé inicial;
- por rodada vale o último snapshot que cumpre essas regras, para todos os jogos da rodada (jogo remarcado para
  depois continua com a previsão de antes da rodada);
- só jogo `finished` com placar entra na conta; jogo sem placar fica de fora, nunca vira 0 x 0. Rodada com jogo da
  rodada ainda sem placar sai como `partial`;
- rodada sem jogo avaliado não aparece. Sem nenhuma rodada avaliada (entressafra, ou antes do registro prospectivo
  do ADR-0018), não há documento: o arquivo não é escrito e a página mostra o estado vazio.
- taxa-base: frequências 1X2 dos jogos encerrados das temporadas de treino do modelo do snapshot, como no
  `metrics.json`.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from brasileirao.contracts import MatchStatus
from brasileirao.logging_utils import get_logger
from brasileirao.prediction.metrics import brier_score, log_loss, outcome_index
from brasileirao.storage.schema import PredictionSnapshot
from brasileirao.storage.snapshots import SnapshotRecord, SnapshotStore

LOGGER = get_logger(__name__)
SCHEMA_VERSION = "1.1"
TRACK_RECORD_PATH = Path("api/models/track-record.json")
BRASILIA = ZoneInfo("America/Sao_Paulo")


class TrackRecordError(ValueError):
    """Entrada que quebraria as regras do contrato (previsão inválida, temporada trocada)."""


@dataclass(frozen=True)
class FrozenSnapshot:
    """Snapshot candidato, com o instante de gravação (`generated_at`) e a marca de reconstrução do banco."""

    record: SnapshotRecord
    snapshot: PredictionSnapshot

    @property
    def generated_at(self) -> datetime:
        moment = datetime.fromisoformat(self.record.generated_at)
        return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)

    @property
    def reference_date(self) -> date:
        return date.fromisoformat(self.record.reference_date)


@dataclass(frozen=True)
class RoundSchedule:
    round_number: int
    first_day: date
    first_kickoff: datetime
    match_ids: tuple[str, ...]


def _kickoff(row: Any) -> datetime:
    """Pontapé inicial com fuso; sem horário, o começo do dia do jogo em Brasília (regra mais estrita)."""
    raw = getattr(row, "kickoff_utc", None)
    if isinstance(raw, str) and raw:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    day = pd.Timestamp(row.match_date).date()
    return datetime.combine(day, time.min, tzinfo=BRASILIA)


def round_schedules(season_matches: pd.DataFrame) -> list[RoundSchedule]:
    """Rodadas da temporada com o dia e o instante do primeiro jogo (pela base atual, com remarcações)."""
    schedules: list[RoundSchedule] = []
    rounds = season_matches.dropna(subset=["round"])
    for round_value, round_matches in rounds.groupby("round", sort=True):
        kickoffs = [_kickoff(row) for row in round_matches.itertuples(index=False)]
        schedules.append(
            RoundSchedule(
                round_number=int(str(round_value)),
                first_day=min(pd.Timestamp(value).date() for value in round_matches["match_date"]),
                first_kickoff=min(kickoffs),
                match_ids=tuple(str(match_id) for match_id in round_matches["match_id"]),
            )
        )
    return schedules


def frozen_for_round(candidates: Sequence[FrozenSnapshot], schedule: RoundSchedule) -> FrozenSnapshot | None:
    """Último snapshot não reconstruído, com data de referência e gravação anteriores ao início da rodada."""
    eligible = [
        candidate
        for candidate in candidates
        if candidate.record.reconstructed is False
        and candidate.reference_date < schedule.first_day
        and candidate.generated_at < schedule.first_kickoff
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda candidate: (candidate.reference_date, candidate.generated_at))


def baseline_frequencies(matches_data: pd.DataFrame, training_seasons: Iterable[int]) -> np.ndarray | None:
    """Frequências 1X2 dos jogos encerrados das temporadas de treino; `None` sem jogo encerrado."""
    finished = matches_data[
        matches_data["season"].isin(list(training_seasons))
        & (matches_data["status"] == MatchStatus.FINISHED.value)
        & matches_data["home_goals"].notna()
        & matches_data["away_goals"].notna()
    ]
    if finished.empty:
        return None
    outcomes = outcome_index(
        finished["home_goals"].to_numpy(dtype=np.int64), finished["away_goals"].to_numpy(dtype=np.int64)
    )
    frequencies: np.ndarray = np.bincount(outcomes, minlength=3) / len(outcomes)
    return frequencies


def _probabilities(snapshot: PredictionSnapshot, match_ids: Sequence[str]) -> dict[str, np.ndarray]:
    by_id = {match.match_id: match for match in snapshot.matches}
    found: dict[str, np.ndarray] = {}
    for match_id in match_ids:
        match = by_id.get(match_id)
        if match is None or match.p_home is None or match.p_draw is None or match.p_away is None:
            continue
        values = np.array([match.p_home, match.p_draw, match.p_away], dtype=np.float64)
        if not np.all(np.isfinite(values)) or np.any(values < 0) or abs(values.sum() - 1.0) > 1e-6:
            raise TrackRecordError(f"probabilidades inválidas no snapshot para {match_id}")
        found[match_id] = values
    return found


def _hit_rate(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    """Fração de jogos em que o desfecho mais provável aconteceu (empate de probabilidades: o primeiro, 1 > X > 2)."""
    return float(np.mean(np.argmax(probabilities, axis=1) == outcomes))


def round_entry(
    schedule: RoundSchedule, frozen: FrozenSnapshot, season_matches: pd.DataFrame, matches_data: pd.DataFrame
) -> dict[str, Any] | None:
    """Métricas da rodada com as probabilidades congeladas; `None` se nenhum jogo da rodada foi avaliado."""
    round_matches = season_matches[season_matches["match_id"].astype(str).isin(schedule.match_ids)]
    finished = round_matches[
        (round_matches["status"] == MatchStatus.FINISHED.value)
        & round_matches["home_goals"].notna()
        & round_matches["away_goals"].notna()
    ]
    predicted = _probabilities(frozen.snapshot, [str(match_id) for match_id in finished["match_id"]])
    evaluated = finished[finished["match_id"].astype(str).isin(predicted)]
    if evaluated.empty:
        return None
    probabilities = np.vstack([predicted[str(match_id)] for match_id in evaluated["match_id"]])
    outcomes = outcome_index(
        evaluated["home_goals"].to_numpy(dtype=np.int64), evaluated["away_goals"].to_numpy(dtype=np.int64)
    )
    entry: dict[str, Any] = {
        "round": schedule.round_number,
        "reference_date": frozen.snapshot.reference_date,
        "partial": len(evaluated) < len(round_matches),
        "n_matches": len(evaluated),
        "log_loss": log_loss(probabilities, outcomes),
        "brier": brier_score(probabilities, outcomes),
        "hit_rate": _hit_rate(probabilities, outcomes),
    }
    baseline = baseline_frequencies(matches_data, frozen.snapshot.model.training_seasons)
    if baseline is not None:
        baseline_probabilities = np.tile(baseline, (len(outcomes), 1))
        entry["baseline_log_loss"] = log_loss(baseline_probabilities, outcomes)
        entry["baseline_brier"] = brier_score(baseline_probabilities, outcomes)
        entry["baseline_hit_rate"] = _hit_rate(baseline_probabilities, outcomes)
    return entry


def build_track_record(
    candidates: Sequence[FrozenSnapshot], matches_data: pd.DataFrame, season: int, generated_at: datetime
) -> dict[str, Any] | None:
    """Documento do contrato, ou `None` quando não há rodada avaliada (nunca um documento com zeros)."""
    if any(candidate.snapshot.season != season for candidate in candidates):
        raise TrackRecordError("snapshot de outra temporada entre os candidatos")
    season_matches = matches_data[matches_data["season"] == season]
    entries: list[tuple[dict[str, Any], str]] = []
    for schedule in round_schedules(season_matches):
        frozen = frozen_for_round(candidates, schedule)
        if frozen is None:
            continue
        entry = round_entry(schedule, frozen, season_matches, matches_data)
        if entry is not None:
            entries.append((entry, frozen.snapshot.model.model_version))
    if not entries:
        return None
    model_version = entries[-1][1]
    rounds = [entry for entry, version in entries if version == model_version]
    skipped = sorted(entry["round"] for entry, version in entries if version != model_version)
    if skipped:
        LOGGER.warning("track_record_other_model_version", extra={"rounds": skipped, "model_version": model_version})
    return {
        "schema_version": SCHEMA_VERSION,
        "season": season,
        "model_version": model_version,
        "generated_at": generated_at.astimezone(UTC).isoformat(),
        "rounds": rounds,
    }


def load_candidates(store: SnapshotStore, season: int) -> list[FrozenSnapshot]:
    """Todos os snapshots publicáveis da temporada (o filtro de publicação e de sintéticos é o da loja)."""
    return [FrozenSnapshot(record, store.load(record.snapshot_id)) for record in store.list_records(season)]


def export_track_record(
    store: SnapshotStore, matches_data: pd.DataFrame, season: int, output_dir: Path, now: datetime | None = None
) -> Path | None:
    """Escreve o arquivo quando há rodada avaliada; senão remove um arquivo antigo e devolve `None`."""
    target = output_dir / TRACK_RECORD_PATH
    document = build_track_record(load_candidates(store, season), matches_data, season, now or datetime.now(tz=UTC))
    if document is None:
        target.unlink(missing_ok=True)
        LOGGER.info("track_record_empty", extra={"season": season})
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return target
