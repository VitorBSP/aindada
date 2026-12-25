"""Gravação local dos três snapshots do critério prospectivo de 2027 (ADR-0018, card cerebro-operacao#185).

Para uma rodada, a mesma semente e o mesmo número de simulações:

- `published`: a configuração de produção (`model_config.json`), exatamente como o pipeline gera;
- S0 (`shadow`, sufixo `+shadow-s0`): a produção de 2026, sem variância por clube e sem SOG (`reference_2026`);
- S1 (`shadow`, sufixo `+shadow-s1`): só o SOG, com a variância por clube zerada (`sog_only_2027`).

Cada um vira uma gravação do `ProspectiveArchive`. O snapshot usa só jogos encerrados até a data de referência (a
véspera do primeiro jogo da rodada); nada depois dela entra. Gravar de novo a mesma rodada levanta
`ArchiveExistsError` antes de simular: correção é gravação nova com `supersedes`, fora deste comando.
Não está ligado ao `publish-site.yml` (pendência 3 do ADR-0018, aguarda o dono).

Série B (ADR-0023, R6): `record_serie_b_round` grava só o modelo publicado (`serie-b-0.2.0+cmp-elo-ad-0.3.0`), sem
sombra, com a `reference_date` do próprio snapshot (data dos dados). O calendário da rodada (primeiro dia e primeiro
pontapé) vem de quem chama: o silver da Série B não traz rodada nem horário. Sem calendário de fonte, a Série B usa
`record_serie_b_publication` (ADR-0024): uma gravação por estado dos dados e avaliação por jogo.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import PATHS
from brasileirao.contracts import MatchStatus
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.team_shots import TeamShotData
from brasileirao.exports.round_eligibility import RoundSchedule, round_schedules
from brasileirao.pipeline import ModelConfig, build_snapshot
from brasileirao.serie_b.forecast import build_forecast
from brasileirao.serie_b.rules import SerieBRules
from brasileirao.serie_b.schema import RemainingMatch, SerieBForecast
from brasileirao.storage.prospective_archive import ArchivedSnapshot, ArchiveExistsError, ProspectiveArchive
from brasileirao.storage.schema import DataInfo, PredictionSnapshot
from brasileirao.validation.report import configuration_variants

COMPETITION = "serie-a"
SERIE_B = "serie-b"
SNAPSHOT_FILE = "predictions.json"
SERIE_B_FILE = "forecast.json"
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


def _existing(archive: ProspectiveArchive, season: int, round_number: int, competition: str = COMPETITION) -> list[str]:
    found = []
    for role in ("published", "shadow"):
        for entry in archive.entries(competition, season, role, verify=False):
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


def entries_by_model(
    archive: ProspectiveArchive, season: int, competition: str = COMPETITION
) -> dict[str, list[ArchivedSnapshot]]:
    """Gravações separadas por modelo: `eligible_by_round` escolhe uma por rodada, então cada sombra vai à parte."""
    shadows = archive.entries(competition, season, "shadow")
    return {
        PUBLISHED: archive.entries(competition, season, "published"),
        **{
            label: [entry for entry in shadows if entry.manifest.model_version.endswith(suffix)]
            for label, suffix in SHADOW_SUFFIXES.items()
        },
    }


# --- Série B (ADR-0023, R6 e R7) -----------------------------------------------------------------------------


@dataclass(frozen=True)
class SerieBRoundInputs:
    """Entradas do snapshot publicado da Série B; `sources` é o `sources.json` do silver (traz `reference_date`)."""

    matches_data: pd.DataFrame
    sources: Mapping[str, object]
    rules: SerieBRules
    registry: ClubRegistry
    model_config: ModelConfig
    backtest_summary: Mapping[str, object] | None = None
    input_files: Mapping[str, Path] | None = None


def serie_b_forecast_bytes(forecast: SerieBForecast) -> bytes:
    """Mesma serialização do `forecast.json` publicado (`brasileirao.serie_b.cli forecast`)."""
    return (forecast.model_dump_json(indent=1) + "\n").encode("utf-8")


def record_serie_b_round(
    archive: ProspectiveArchive,
    inputs: SerieBRoundInputs,
    season: int,
    schedule: RoundSchedule,
    n_simulations: int,
    seed: int,
    clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
) -> Path:
    """Grava o snapshot publicado da Série B para a rodada de `schedule`; devolve o caminho da gravação.

    Recusa antes de simular quando a data dos dados não é anterior ao primeiro dia da rodada, quando a rodada já
    começou ou quando ela já foi gravada (correção é gravação nova com `supersedes`, fora deste comando).
    """
    reference_date = date.fromisoformat(str(inputs.sources["reference_date"]))
    if reference_date >= schedule.first_day:
        raise ProspectiveRunError(
            f"dados de {reference_date.isoformat()} não são anteriores à rodada {schedule.round_number} "
            f"({schedule.first_day.isoformat()}): não é prospectivo"
        )
    if clock() >= schedule.first_kickoff:
        raise ProspectiveRunError(
            f"rodada {schedule.round_number} já começou ({schedule.first_kickoff.isoformat()}): não é prospectivo"
        )
    existing = _existing(archive, season, schedule.round_number, SERIE_B)
    if existing:
        raise ArchiveExistsError(f"rodada {schedule.round_number} de {season} já gravada: {existing}")
    if inputs.rules.season != season:
        raise ProspectiveRunError(f"regras da temporada {inputs.rules.season}, gravação de {season}")
    forecast = build_forecast(
        inputs.matches_data,
        dict(inputs.sources),
        inputs.rules,
        inputs.registry,
        inputs.model_config,
        n_simulations,
        seed,
        dict(inputs.backtest_summary) if inputs.backtest_summary is not None else None,
    )
    hashes = {name: _sha256_file(path) for name, path in (inputs.input_files or {}).items() if path.exists()}
    effective = json.dumps(asdict(inputs.model_config), sort_keys=True, default=str).encode("utf-8")
    hashes["effective_model_config"] = hashlib.sha256(effective).hexdigest()
    return archive.record(
        {SERIE_B_FILE: serie_b_forecast_bytes(forecast)},
        competition=SERIE_B,
        season=season,
        round_number=schedule.round_number,
        reference_date=reference_date,
        generated_at=datetime.fromisoformat(forecast.generated_at),
        model_version=forecast.model_version,
        data_version=forecast.data_version,
        seed=seed,
        model_role="published",
        kind="official",
        n_simulations=n_simulations,
        input_hashes=hashes,
        code_commit=git_commit(),
        run_id=uuid.uuid4().hex,
    )


# --- Série B sem calendário (ADR-0024): gravação por publicação, avaliação por jogo -----------------------------


def serie_b_data_state(matches_data: pd.DataFrame, season: int) -> int:
    """Estado dos dados da temporada: jogos encerrados mais 1. Vai no campo `round` do manifesto da Série B."""
    season_matches = matches_data[matches_data["season"] == season]
    return int((season_matches["status"].astype(str) == MatchStatus.FINISHED.value).sum()) + 1


def record_serie_b_publication(
    archive: ProspectiveArchive,
    inputs: SerieBRoundInputs,
    season: int,
    n_simulations: int,
    seed: int,
) -> Path:
    """Grava o snapshot publicado da Série B para o estado atual dos dados; devolve o caminho da gravação.

    Recusa antes de simular quando o mesmo estado já foi gravado (os dados não mudaram) ou quando não há jogo
    restante. Não precisa de calendário: a avaliação é por jogo (`serie_b_forecast_by_match`, ADR-0024).

    Quem ligar esta gravação ao publish trata `ArchiveExistsError` como "nada a gravar": pelo ADR-0024, seção 1, a
    recusa por estado repetido não pode falhar o job.
    """
    if inputs.rules.season != season:
        raise ProspectiveRunError(f"regras da temporada {inputs.rules.season}, gravação de {season}")
    state = serie_b_data_state(inputs.matches_data, season)
    if state > int((inputs.matches_data["season"] == season).sum()):
        raise ProspectiveRunError(f"Série B {season} sem jogo restante: não há o que prever")
    existing = _existing(archive, season, state, SERIE_B)
    if existing:
        raise ArchiveExistsError(f"estado {state} da Série B {season} já gravado: {existing}")
    forecast = build_forecast(
        inputs.matches_data,
        dict(inputs.sources),
        inputs.rules,
        inputs.registry,
        inputs.model_config,
        n_simulations,
        seed,
        dict(inputs.backtest_summary) if inputs.backtest_summary is not None else None,
    )
    if not forecast.remaining:
        raise ProspectiveRunError(f"Série B {season} sem jogo restante: não há o que prever")
    if forecast.observed_matches + 1 != state:
        raise ProspectiveRunError(
            f"estado {state} não confere com {forecast.observed_matches} jogos observados na previsão"
        )
    hashes = {name: _sha256_file(path) for name, path in (inputs.input_files or {}).items() if path.exists()}
    effective = json.dumps(asdict(inputs.model_config), sort_keys=True, default=str).encode("utf-8")
    hashes["effective_model_config"] = hashlib.sha256(effective).hexdigest()
    return archive.record(
        {SERIE_B_FILE: serie_b_forecast_bytes(forecast)},
        competition=SERIE_B,
        season=season,
        round_number=state,
        reference_date=date.fromisoformat(forecast.reference_date),
        generated_at=datetime.fromisoformat(forecast.generated_at),
        model_version=forecast.model_version,
        data_version=forecast.data_version,
        seed=seed,
        model_role="published",
        kind="official",
        n_simulations=n_simulations,
        input_hashes=hashes,
        code_commit=git_commit(),
        run_id=uuid.uuid4().hex,
    )


@dataclass(frozen=True)
class SerieBMatchForecast:
    """A previsão que vale para um jogo, a gravação de onde ela veio e se o placar foi revertido depois."""

    match: RemainingMatch
    recording: ArchivedSnapshot
    reverted: bool = False


def serie_b_forecast_by_match(recordings: Sequence[ArchivedSnapshot]) -> dict[str, SerieBMatchForecast]:
    """Por jogo, a última gravação em que ele aparece em `remaining`, anterior à primeira em que tem placar.

    Regra do ADR-0024, seção 2. As gravações são ordenadas por `reference_date` e, no empate, por `generated_at`; só
    entram as oficiais e não reconstruídas. Jogo que nunca aparece em `remaining` fica fora. Jogo que volta a
    `remaining` depois de ter tido placar fica com a gravação anterior ao primeiro placar e é marcado `reverted`.
    """
    official = [
        recording
        for recording in recordings
        if recording.manifest.kind == "official" and recording.reconstructed is False
    ]
    ordered = sorted(official, key=lambda recording: (recording.reference_date, recording.generated_at))
    chosen: dict[str, SerieBMatchForecast] = {}
    scored: set[str] = set()
    for recording in ordered:
        forecast = SerieBForecast.model_validate_json(recording.read(SERIE_B_FILE))
        remaining = {match.match_id: match for match in forecast.remaining}
        for match_id in chosen.keys() - remaining.keys():
            scored.add(match_id)
        for match_id, match in remaining.items():
            if match_id in scored:
                chosen[match_id] = replace(chosen[match_id], reverted=True)
            else:
                chosen[match_id] = SerieBMatchForecast(match, recording)
    return chosen
