"""Pacotes de evidência da ponte (card #139). Dados SINTÉTICOS: tabelas inventadas e tests/fixtures/synthetic.py."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from brasileirao import cli
from brasileirao.config import ModelTrainingConfig, RatingParams
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.exports.bridge_package import BridgeInputs, generate_match_priors_package
from brasileirao.exports.evidence import (
    EvidenceError,
    EvidenceExistsError,
    EvidenceTable,
    compare_frames,
    compare_packages,
    package_id_for,
    read_manifest,
    verify_package,
    write_evidence_package,
)
from brasileirao.pipeline import ModelConfig
from tests.fixtures.synthetic import SYNTHETIC_SOURCE
from tests.unit.test_match_priors import _write_workspace

KEYS = ("match_id",)
SEASONS = [2031, 2032]
TRAINING = ModelTrainingConfig(first_training_season=2030)
CONFIG = ModelConfig("elo_attack_defense", RatingParams(), dynamic_ratings=False, goal_dispersion=True)


def _frame(n_rows: int = 6) -> pd.DataFrame:
    generator = np.random.default_rng(3)
    probability = generator.uniform(0.1, 0.6, n_rows)
    return pd.DataFrame(
        {
            "match_id": [f"2031-sintetico-{index:02d}" for index in range(n_rows)],
            "status": ["finished"] * (n_rows - 1) + ["scheduled"],
            "home_score": pd.array([1] * (n_rows - 1) + [None], dtype="Int64"),
            "home_win_probability": probability,
            "home_expected_goals": generator.uniform(0.5, 2.0, n_rows),
        }
    )


def _package(root: Path, package_id: str, frame: pd.DataFrame) -> Path:
    path, _ = write_evidence_package(root, package_id, [EvidenceTable("t", frame, KEYS)], {"producer": "teste"})
    return path


def _with_noise(frame: pd.DataFrame, size: float) -> pd.DataFrame:
    noisy = frame.copy()
    noisy["home_win_probability"] = noisy["home_win_probability"] + size
    return noisy


def test_same_table_gives_same_bytes(tmp_path: Path) -> None:
    first = read_manifest(_package(tmp_path, "a", _frame()))
    second = read_manifest(_package(tmp_path, "b", _frame()))
    assert first["tables"][0]["sha256"] == second["tables"][0]["sha256"]


def test_row_order_of_the_input_does_not_change_the_bytes(tmp_path: Path) -> None:
    first = read_manifest(_package(tmp_path, "a", _frame()))
    second = read_manifest(_package(tmp_path, "b", _frame().iloc[::-1]))
    assert first["tables"][0]["sha256"] == second["tables"][0]["sha256"]


def test_identical_packages_compare_as_identical(tmp_path: Path) -> None:
    report = compare_packages(_package(tmp_path, "a", _frame()), _package(tmp_path, "b", _frame()))
    assert report["status"] == "identical"


def test_noise_up_to_the_tolerance_changes_the_hash_but_is_numeric_noise(tmp_path: Path) -> None:
    reference, candidate = _package(tmp_path, "a", _frame()), _package(tmp_path, "b", _with_noise(_frame(), 5e-12))
    assert read_manifest(reference)["tables"][0]["sha256"] != read_manifest(candidate)["tables"][0]["sha256"]
    assert compare_packages(reference, candidate)["status"] == "numeric_noise"


def test_difference_above_the_tolerance_is_drift() -> None:
    comparison = compare_frames(_frame(), _with_noise(_frame(), 2e-11), KEYS)
    assert comparison.status == "drift"


def test_tolerance_is_configurable() -> None:
    comparison = compare_frames(_frame(), _with_noise(_frame(), 1e-10), KEYS, noise_tolerance=1e-9)
    assert comparison.status == "numeric_noise"


def test_real_change_is_counted_above_the_report_tolerance() -> None:
    comparison = compare_frames(_frame(), _with_noise(_frame(), 1e-6), KEYS)
    assert comparison.values_above_report_tolerance == len(_frame())


def test_changed_text_value_is_drift() -> None:
    candidate = _frame()
    candidate.loc[0, "status"] = "postponed"
    assert compare_frames(_frame(), candidate, KEYS).changed_non_float == {"status": 1}


def test_score_filled_where_it_was_null_is_drift() -> None:
    candidate = _frame()
    candidate.loc[5, "home_score"] = 0
    assert compare_frames(_frame(), candidate, KEYS).status == "drift"


def test_nan_in_the_same_place_is_not_a_difference() -> None:
    reference, candidate = _frame(), _frame()
    reference.loc[2, "home_expected_goals"] = np.nan
    candidate.loc[2, "home_expected_goals"] = np.nan
    assert compare_frames(reference, candidate, KEYS).status == "identical"


def test_missing_row_is_structural() -> None:
    assert compare_frames(_frame(), _frame().iloc[:-1], KEYS).status == "structural"


def test_new_column_is_structural() -> None:
    assert compare_frames(_frame(), _frame().assign(extra=1.0), KEYS).status == "structural"


def test_changed_type_is_structural() -> None:
    candidate = _frame().astype({"home_expected_goals": "float32"})
    assert compare_frames(_frame(), candidate, KEYS).status == "structural"


def test_existing_package_is_never_overwritten(tmp_path: Path) -> None:
    path = _package(tmp_path, "a", _frame())
    before = (path / "t.parquet").read_bytes()
    with pytest.raises(EvidenceExistsError):
        _package(tmp_path, "a", _with_noise(_frame(), 1e-3))
    assert (path / "t.parquet").read_bytes() == before


def test_failed_write_leaves_no_package_or_staging_folder(tmp_path: Path) -> None:
    duplicated = pd.concat([_frame(), _frame().iloc[:1]])
    with pytest.raises(EvidenceError):
        _package(tmp_path, "a", duplicated)
    assert list((tmp_path / "packages").iterdir()) == []


def test_verify_detects_a_modified_file(tmp_path: Path) -> None:
    path = _package(tmp_path, "a", _frame())
    _package(tmp_path, "b", _with_noise(_frame(), 1e-3))
    (path / "t.parquet").write_bytes((tmp_path / "packages" / "b" / "t.parquet").read_bytes())
    assert verify_package(path) == ["t: SHA-256 difere do manifesto"]


def test_verify_accepts_an_untouched_package(tmp_path: Path) -> None:
    assert verify_package(_package(tmp_path, "a", _frame())) == []


def test_package_id_follows_the_bridge_contract() -> None:
    moment = pd.Timestamp("2026-12-04T12:00:00Z").to_pydatetime()
    identifier = package_id_for("aindada", "match_priors", "brasileirao_serie_a", [2026], "r38", moment)
    assert identifier == "aindada_match_priors_brasileirao_serie_a_2026_r38_20261204T120000Z"


def _bridge_inputs(tmp_path: Path, synthetic_matches: pd.DataFrame, registry: ClubRegistry) -> BridgeInputs:
    from brasileirao.data_pipeline.ingest import read_matches  # noqa: PLC0415
    from tests.fixtures.synthetic import SYNTHETIC_CLUBS_CSV  # noqa: PLC0415

    tmp_path.mkdir(parents=True)
    paths = _write_workspace(tmp_path, synthetic_matches, SYNTHETIC_CLUBS_CSV)
    return BridgeInputs(
        read_matches(paths["gold"]),
        registry,
        CONFIG,
        paths["gold"],
        paths["config"],
        paths["silver"],
        paths["clubs"],
        TRAINING,
    )


def test_generator_is_reproducible_and_records_the_comparison(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    inputs = _bridge_inputs(tmp_path / "w", synthetic_matches, synthetic_registry)
    moment = datetime(2099, 1, 1, tzinfo=UTC)
    first, _ = generate_match_priors_package(
        tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, None, None, "v1", moment
    )
    _, manifest = generate_match_priors_package(
        tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, first, None, "v2", moment
    )
    assert manifest["comparison_with_reference"]["status"] == "identical"
    assert read_manifest(first)["tables"][0]["sha256"] == manifest["tables"][0]["sha256"]


def test_generation_instant_alone_is_not_drift(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    """Schema 1.3 grava o instante da geração em cada linha; gerar de novo em outro instante não é deriva."""
    inputs = _bridge_inputs(tmp_path / "w", synthetic_matches, synthetic_registry)
    first, _ = generate_match_priors_package(
        tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, None, None, "v1", datetime(2099, 1, 1, tzinfo=UTC)
    )
    _, manifest = generate_match_priors_package(
        tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, first, None, "v2", datetime(2099, 1, 2, tzinfo=UTC)
    )
    comparison = manifest["comparison_with_reference"]
    assert (comparison["status"], list(comparison["run_metadata_changes"])) == (
        "identical",
        ["prediction_generated_at_utc"],
    )


def test_run_metadata_column_must_be_declared_to_be_ignored() -> None:
    reference = pd.DataFrame({"match_id": ["a"], "generated_at": ["t1"]})
    candidate = pd.DataFrame({"match_id": ["a"], "generated_at": ["t2"]})
    assert compare_frames(reference, candidate, ["match_id"]).status == "drift"


def test_generator_manifest_keeps_the_export_provenance(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    inputs = _bridge_inputs(tmp_path / "w", synthetic_matches, synthetic_registry)
    _, manifest = generate_match_priors_package(
        tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, None, None, "v1"
    )
    assert manifest["export_manifest"]["sources"][0]["source_name"] == SYNTHETIC_SOURCE


def test_generator_refuses_an_existing_package_id(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    inputs = _bridge_inputs(tmp_path / "w", synthetic_matches, synthetic_registry)
    generate_match_priors_package(tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, None, None, "v1")
    with pytest.raises(EvidenceExistsError):
        generate_match_priors_package(tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, None, None, "v1")


def test_compare_cli_returns_2_on_drift(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reference, candidate = _package(tmp_path, "a", _frame()), _package(tmp_path, "b", _with_noise(_frame(), 1e-6))
    with pytest.raises(SystemExit) as raised:
        cli.main(["compare-evidence", "--reference", str(reference), "--candidate", str(candidate)])
    assert raised.value.code == 2 and json.loads(capsys.readouterr().out)["status"] == "drift"


def test_compare_cli_returns_0_on_numeric_noise(tmp_path: Path) -> None:
    reference, candidate = _package(tmp_path, "a", _frame()), _package(tmp_path, "b", _with_noise(_frame(), 1e-12))
    cli.main(["compare-evidence", "--reference", str(reference), "--candidate", str(candidate)])


def test_verify_cli_fails_cleanly_without_manifest(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        cli.main(["verify-evidence", "--package", str(tmp_path)])
    assert raised.value.code == 1


def test_generator_refuses_research_sources_like_the_exporter(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    from brasileirao.provenance import ProvenanceError  # noqa: PLC0415

    inputs = _bridge_inputs(tmp_path / "w", synthetic_matches, synthetic_registry)
    sources_path = tmp_path / "w" / "silver" / "sources.json"
    sources_path.write_text(json.dumps({**json.loads(sources_path.read_text()), "mode": "research"}), encoding="utf-8")
    with pytest.raises(ProvenanceError):
        generate_match_priors_package(tmp_path / "ponte", "serie_a", SEASONS, "full", inputs, None, None, "v1")
