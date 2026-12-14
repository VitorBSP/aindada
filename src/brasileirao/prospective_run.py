"""Gravação local dos três snapshots do critério prospectivo de 2027 (ADR-0018, card cerebro-operacao#185).

Para uma rodada, a mesma semente e o mesmo número de simulações:

- `published`: a configuração de produção (`model_config.json`), exatamente como o pipeline gera;
- S0 (`shadow`, sufixo `+shadow-s0`): a produção de 2026, sem variância por clube e sem SOG (`reference_2026`);
- S1 (`shadow`, sufixo `+shadow-s1`): só o SOG, com a variância por clube zerada (`sog_only_2027`).

Cada um vira uma gravação do `ProspectiveArchive`. O snapshot usa só jogos encerrados até a data de referência (a
véspera do primeiro jogo da rodada); nada depois dela entra. Gravar de novo a mesma rodada levanta
`ArchiveExistsError` antes de simular: correção é gravação nova com `supersedes`, fora deste comando.
Não está ligado ao `publish-site.yml` (pendência 3 do ADR-0018, aguarda o dono).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.team_shots import TeamShotData
from brasileirao.exports.round_eligibility import RoundSchedule, round_schedules
from brasileirao.pipeline import ModelConfig, build_snapshot
from brasileirao.storage.prospective_archive import ArchivedSnapshot, ArchiveExistsError, ProspectiveArchive
from brasileirao.storage.schema import DataInfo, PredictionSnapshot
from brasileirao.validation.report import configuration_variants

COMPETITION = "serie-a"
SNAPSHOT_FILE = "predictions.json"
PUBLISHED, SHADOW_S0, SHADOW_S1 = "published", "shadow-s0", "shadow-s1"
SHADOW_SUFFIXES = {SHADOW_S0: "+shadow-s0", SHADOW_S1: "+shadow-s1"}


class ProspectiveRunError(ValueError):
    """A rodada não pode ser gravada (rodada inexistente, leituras de SOG ausentes)."""


@dataclass(frozen=True)
class RoundInputs:
    """Tudo o que entra nos três snapshots; `input_files` são hasheados no manifesto (`input_hashes`)."""

    matches_data: pd.DataFrame
    rules: SeasonRules
    registry: ClubRegistry
    model_config: ModelConfig
    data_info: DataInfo
    cards_by_match: pd.DataFrame | None = None
    shot_data: TeamShotData | None = None
    input_files: Mapping[str, Path] | None = None


VARIANT_OF = {PUBLISHED: "production_2027", SHADOW_S0: "reference_2026", SHADOW_S1: "sog_only_2027"}


def prospective_configs(model_config: ModelConfig) -> dict[str, ModelConfig]:
    """`published`, S0 e S1: as mesmas configurações do backtest de produção (`configuration_variants`)."""
    variants = configuration_variants(model_config)
    return {label: variants[variant] for label, variant in VARIANT_OF.items()}


def snapshot_bytes(snapshot: PredictionSnapshot) -> bytes:
    """Mesma serialização do `predictions.json` do export estático (`export_static_api`)."""
    return json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def round_schedule(matches_data: pd.DataFrame, season: int, round_number: int) -> RoundSchedule:
    schedules = {
        schedule.round_number: schedule for schedule in round_schedules(matches_data[matches_data["season"] == season])
    }
    if round_number not in schedules:
        raise ProspectiveRunError(f"temporada {season} sem rodada {round_number}")
    return schedules[round_number]


def reference_date_for(schedule: RoundSchedule) -> date:
    """Véspera do primeiro jogo da rodada: a regra de elegibilidade exige `reference_date` antes desse dia."""
    return schedule.first_day - timedelta(days=1)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _input_hashes(inputs: RoundInputs, config: ModelConfig, uses_shots: bool) -> dict[str, str]:
    hashes = {name: _sha256_file(path) for name, path in (inputs.input_files or {}).items() if path.exists()}
    effective = json.dumps(asdict(config), sort_keys=True, default=str).encode("utf-8")
    hashes["effective_model_config"] = hashlib.sha256(effective).hexdigest()
    if uses_shots and inputs.shot_data is not None:
        readings = json.dumps(sorted(entry["sha256"] for entry in inputs.shot_data.files)).encode("utf-8")
        linked = inputs.shot_data.linked.sort_values("match_id").to_csv(index=False).encode("utf-8")
        hashes["espn_team_shots_files"] = hashlib.sha256(readings).hexdigest()
        hashes["espn_team_shots_linked"] = hashlib.sha256(linked).hexdigest()
    return hashes


def git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(PATHS.root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() or None


def _existing(archive: ProspectiveArchive, season: int, round_number: int) -> list[str]:
    found = []
    for role in ("published", "shadow"):
        for entry in archive.entries(COMPETITION, season, role, verify=False):
            if entry.manifest.round == round_number and entry.manifest.kind == "official":
                found.append(str(entry.manifest.relative_path))
    return found


def _wait_for_new_second(previous: datetime | None, clock: Callable[[], datetime]) -> None:
    """A pasta da gravação tem resolução de segundo: duas sombras no mesmo segundo cairiam no mesmo caminho.
    Espera o relógio virar o segundo, sem inventar horário."""
    if previous is None:
        return
    while clock().replace(microsecond=0) <= previous.replace(microsecond=0):
        time.sleep(0.05)


def record_prospective_round(
    archive: ProspectiveArchive,
    inputs: RoundInputs,
    season: int,
    round_number: int,
    n_simulations: int,
    seed: int,
    clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
) -> dict[str, Path]:
    """Gera e grava os três snapshots da rodada; devolve o caminho de cada gravação."""
    schedule = round_schedule(inputs.matches_data, season, round_number)
    reference_date = reference_date_for(schedule)
    if clock() >= schedule.first_kickoff:
        raise ProspectiveRunError(
            f"rodada {round_number} já começou ({schedule.first_kickoff.isoformat()}): não é prospectivo"
        )
    existing = _existing(archive, season, round_number)
    if existing:
        raise ArchiveExistsError(f"rodada {round_number} de {season} já gravada: {existing}")
    configs = prospective_configs(inputs.model_config)
    if configs[SHADOW_S1].shot_features.applies_to(season) and not (
        inputs.shot_data is not None and inputs.shot_data.available
    ):
        raise ProspectiveRunError("S1 exige as leituras de SOG da ESPN, ausentes neste ambiente")
    run_id = uuid.uuid4().hex
    commit = git_commit()
    snapshots: dict[str, PredictionSnapshot] = {}
    previous: datetime | None = None
    for label, config in configs.items():
        _wait_for_new_second(previous, clock)
        uses_shots = config.shot_features.applies_to(season)
        snapshot = build_snapshot(
            inputs.matches_data,
            season,
            reference_date,
            n_simulations,
            seed,
            inputs.rules,
            inputs.registry,
            config,
            inputs.data_info,
            inputs.cards_by_match,
            shot_data=inputs.shot_data if uses_shots else None,
        )
        if label in SHADOW_SUFFIXES:
            model = snapshot.model.model_copy(
                update={"model_version": snapshot.model.model_version + SHADOW_SUFFIXES[label]}
            )
            snapshot = snapshot.model_copy(update={"model": model})
        snapshots[label] = snapshot
        previous = datetime.fromisoformat(snapshot.generated_at)
    paths: dict[str, Path] = {}
    for label, snapshot in snapshots.items():
        config = configs[label]
        paths[label] = archive.record(
            {SNAPSHOT_FILE: snapshot_bytes(snapshot)},
            competition=COMPETITION,
            season=season,
            round_number=round_number,
            reference_date=reference_date,
            generated_at=datetime.fromisoformat(snapshot.generated_at),
            model_version=snapshot.model.model_version,
            data_version=inputs.data_info.version,
            seed=seed,
            model_role="published" if label == PUBLISHED else "shadow",
            kind="official",
            n_simulations=n_simulations,
            input_hashes=_input_hashes(inputs, config, config.shot_features.applies_to(season)),
            code_commit=commit,
            run_id=run_id,
        )
    return paths


def entries_by_model(archive: ProspectiveArchive, season: int) -> dict[str, list[ArchivedSnapshot]]:
    """Gravações separadas por modelo: `eligible_by_round` escolhe uma por rodada, então cada sombra vai à parte."""
    shadows = archive.entries(COMPETITION, season, "shadow")
    return {
        PUBLISHED: archive.entries(COMPETITION, season, "published"),
        **{
            label: [entry for entry in shadows if entry.manifest.model_version.endswith(suffix)]
            for label, suffix in SHADOW_SUFFIXES.items()
        },
    }
