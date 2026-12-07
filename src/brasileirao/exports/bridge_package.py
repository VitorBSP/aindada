"""Gerador versionado do pacote `match_priors` da ponte (card #139): refaz a entrega e compara com a anterior.

Usa o mesmo caminho do `export-match-priors` (checagem de fontes, `build_match_priors`, validações e o manifesto de
proveniência do exportador). Não muda o schema: a tabela do pacote é exatamente a do exportador, com linhas
ordenadas por `match_id`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brasileirao.config import PATHS, ModelTrainingConfig
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.exports.evidence import (
    NOISE_TOLERANCE,
    EvidenceTable,
    canonical_frame,
    compare_frames,
    package_id_for,
    read_manifest,
    read_table,
    write_evidence_package,
)
from brasileirao.exports.match_priors import (
    COMPETITION_IDS,
    SCHEMA_VERSION,
    PriorInputs,
    _git_commit,
    build_manifest,
    build_match_priors,
    check_sources,
    shot_data_for_seasons,
    validate_match_priors,
)
from brasileirao.pipeline import ModelConfig
from brasileirao.provenance import read_composition

TABLE_NAME = "match_priors"
KEY_COLUMNS = ("match_id",)
# Schema 1.3: instante real da geração, igual em todas as linhas; muda a cada execução por desenho.
RUN_METADATA_COLUMNS = ("prediction_generated_at_utc",)


@dataclass(frozen=True)
class BridgeInputs:
    matches_data: Any
    registry: ClubRegistry
    model_config: ModelConfig
    gold_path: Path
    model_config_path: Path
    silver_dir: Path
    clubs_path: Path = PATHS.clubs_reference
    training: ModelTrainingConfig | None = None
    backtest_report_path: Path | None = None

    @property
    def backtest_report(self) -> Path:
        """Relatório do backtest que escolheu os parâmetros (schema 1.3); por padrão, ao lado do `model_config`."""
        return self.backtest_report_path or self.model_config_path.with_name("backtest_report.json")


def generate_match_priors_package(
    root: Path,
    competition: str,
    seasons: list[int],
    scope: str,
    inputs: BridgeInputs,
    reference: Path | None = None,
    expected_per_season: int | None = 380,
    package_id: str | None = None,
    generated_at: datetime | None = None,
    noise_tolerance: float = NOISE_TOLERANCE,
    command: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Gera `<root>/packages/<package_id>/` com a tabela e o manifesto; com `reference`, compara antes de gravar."""
    moment = (generated_at or datetime.now(tz=UTC)).astimezone(UTC)
    composition = read_composition(inputs.silver_dir)
    check_sources(inputs.matches_data, composition, seasons)
    prior_inputs = PriorInputs(
        inputs.matches_data,
        inputs.registry,
        inputs.model_config,
        inputs.training or ModelTrainingConfig(),
        shot_data_for_seasons(inputs.matches_data, inputs.registry, inputs.model_config, seasons),
    )
    frame = canonical_frame(build_match_priors(prior_inputs, seasons, competition, moment), KEY_COLUMNS)
    summary = validate_match_priors(frame, expected_per_season)
    export_manifest = build_manifest(
        frame,
        summary,
        prior_inputs,
        composition,
        seasons,
        competition,
        {},
        inputs.gold_path,
        inputs.model_config_path,
        inputs.clubs_path,
        moment,
        inputs.backtest_report,
    )
    comparison: dict[str, Any] | None = None
    if reference is not None:
        reference_manifest = read_manifest(reference)
        result = compare_frames(
            read_table(reference, TABLE_NAME), frame, KEY_COLUMNS, TABLE_NAME, noise_tolerance, RUN_METADATA_COLUMNS
        )
        comparison = {"reference_package_id": reference_manifest["package_id"], **result.as_dict()}
    identifier = package_id or package_id_for(
        "aindada", TABLE_NAME, COMPETITION_IDS[competition], seasons, scope, moment
    )
    metadata = {
        "producer": "aindada",
        "dataset": TABLE_NAME,
        "schema_version": SCHEMA_VERSION,
        "scope": scope,
        "generator": {
            "module": __name__,
            "command": command,
            "code_commit": _git_commit(),
        },
        "supersedes": comparison["reference_package_id"] if comparison else None,
        "comparison_with_reference": comparison,
        "export_manifest": export_manifest,
    }
    return write_evidence_package(
        root,
        identifier,
        [EvidenceTable(TABLE_NAME, frame, KEY_COLUMNS, RUN_METADATA_COLUMNS)],
        metadata,
        created_at=moment,
        noise_tolerance=noise_tolerance,
    )
