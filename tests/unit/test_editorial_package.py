"""Pacote editorial/B2B (card #86). Snapshot SINTÉTICO montado à mão; nenhum número real."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from brasileirao.exports.editorial_package import (
    COLUMNS_BY_TABLE,
    FORBIDDEN_FIELDS,
    EditorialPackage,
    EditorialPackageError,
    PackageTier,
    build_package,
    validate_package,
    write_package,
)
from brasileirao.storage.schema import PredictionSnapshot

ATTRIBUTION = "Synthetic data provided by a synthetic source"


def _range(value: float) -> dict[str, Any]:
    return {"min": value, "max": value + 0.1, "by_scenario": {"s1": value}}


def _team(club_id: str) -> dict[str, Any]:
    return {
        "club_id": club_id,
        "name": f"Sintético {club_id}",
        "short_name": club_id[:3].upper(),
        "current_position": 1,
        "current_points": 70,
        "played": 37,
        "expected_points": 71.234,
        "median_points": 71,
        "points_interval_90": (70, 73),
        "expected_goals_for": 60.1,
        "expected_goals_against": 30.2,
        "expected_position": 1.5,
        "position_probabilities": [0.5, 0.5] + [0.0] * 18,
        "title": 0.5,
        "runner_up": 0.5,
        "top4": 1.0,
        "relegation": 0.0,
        "libertadores_groups": _range(0.8),
        "libertadores_prelim": _range(0.1),
        "libertadores_total": _range(0.9),
        "sudamericana": _range(0.05),
        "ratings": {"elo": 1600.0, "attack": 0.2, "defense": -0.1, "form": 0.0},
    }


def _match(match_id: str, status: str, goals: int | None) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "round": 38,
        "match_date": "2099-12-01",
        "home_id": "sintetico-01",
        "away_id": "sintetico-02",
        "status": status,
        "home_goals": goals,
        "away_goals": goals,
        "p_home": 0.45,
        "p_draw": 0.3,
        "p_away": 0.25,
        "xg_home": 1.4,
        "xg_away": 1.0,
        "most_likely_score": "1-0",
        "most_likely_score_probability": 0.12,
        "p_three_plus_goals": 0.4,
        "kickoff_utc": "2099-12-01T22:00:00Z",
        "source_match_id": "999",
    }


def _snapshot(license_status: str = "licensed_with_attribution", attribution: str | None = ATTRIBUTION) -> Any:
    source = {
        "source_name": "synthetic_source",
        "origin": "tests",
        "version": "v0",
        "seasons": [2099],
        "retrieved_at": "2099-12-01",
        "license_status": license_status,
        "allowed_uses": ["public_display_derived"],
        "attribution": attribution,
    }
    return PredictionSnapshot.model_validate(
        {
            "schema_version": "synthetic",
            "season": 2099,
            "reference_date": "2099-12-01",
            "generated_at": "2099-12-01T12:00:00Z",
            "n_simulations": 100,
            "seed": 7,
            "dynamic_ratings": True,
            "observed_matches": 1,
            "remaining_matches": 1,
            "is_synthetic": True,
            "model": {
                "model_version": "synthetic-model",
                "feature_set": "synthetic",
                "rho": 0.0,
                "home_coefficients": [0.0],
                "away_coefficients": [0.0],
                "training_seasons": [2099],
                "rating_params": {},
            },
            "data": {
                "source": "synthetic_source",
                "version": "synthetic-data",
                "license_status": license_status,
                "retrieved_at": "2099-12-01",
                "warnings": [],
                "sources": [source],
            },
            "regulation": {},
            "external_context": {
                "as_of": "2099-12-01",
                "notes": [],
                "sources": [],
                "libertadores_finalists": [],
                "sudamericana_finalists": [],
                "cup_semifinals": [],
                "cup_redirect_policy": "equivalent_slot_only",
            },
            "scenarios": [],
            "standings": [],
            "teams": [_team("sintetico-01"), _team("sintetico-02")],
            "matches": [_match("m1", "finished", 2), _match("m2", "scheduled", None)],
        }
    )


def _package(tier: PackageTier = PackageTier.EDITORIAL_LICENSE) -> EditorialPackage:
    return build_package(_snapshot(), tier, allow_synthetic=True)


def _all_columns(package: EditorialPackage) -> set[str]:
    columns: set[str] = set()
    for path, content in package.files.items():
        if path.endswith(".json"):
            columns.update(key for row in json.loads(content) for key in row)
        else:
            columns.update(content.decode().splitlines()[0].split(","))
    return columns


def test_valid_package_has_no_problems() -> None:
    assert validate_package(_package()) == []


def test_no_forbidden_third_party_field_in_any_file() -> None:
    assert _all_columns(_package()) & FORBIDDEN_FIELDS == set()


def test_allowlists_never_contain_forbidden_fields() -> None:
    assert {column for columns in COLUMNS_BY_TABLE.values() for column in columns} & FORBIDDEN_FIELDS == set()


def test_scores_of_finished_matches_never_leak() -> None:
    package = _package()
    assert (
        b"999" not in package.files["match_probabilities.csv"]
        and len(json.loads(package.files["match_probabilities.json"])) == 1
    )


def test_only_scheduled_matches_are_exported() -> None:
    rows = json.loads(_package().files["match_probabilities.json"])
    assert [row["match_key"] for row in rows] == ["brasileirao_serie_a:2099:sintetico-01:sintetico-02"]


def test_free_tier_has_only_the_team_summary() -> None:
    assert sorted(_package(PackageTier.FREE_ATTRIBUTION).files) == ["team_summary.csv", "team_summary.json"]


def test_continental_probabilities_are_ranges() -> None:
    row = json.loads(_package().files["team_summary.json"])[0]
    assert (row["libertadores_probability_min"], row["libertadores_probability_max"]) == (0.9, 1.0)


def test_manifest_hashes_match_the_files() -> None:
    package = _package()
    assert all(
        entry["sha256"] == hashlib.sha256(package.files[entry["path"]]).hexdigest()
        for entry in package.manifest["files"]
    )


def test_manifest_carries_edition_date_attribution_and_limitations() -> None:
    manifest = _package().manifest
    assert (manifest["edition_date"], manifest["attribution"]["upstream"], bool(manifest["limitations"])) == (
        "2099-12-01",
        [ATTRIBUTION],
        True,
    )


def test_license_stays_pending_owner_decision() -> None:
    assert _package().manifest["license"] == "pending_owner_decision"


def test_injected_score_column_is_rejected() -> None:
    package = _package()
    rows = json.loads(package.files["match_probabilities.json"])
    rows[0]["home_goals"] = 2
    package.files["match_probabilities.json"] = json.dumps(rows).encode()
    assert any("campos proibidos" in problem for problem in validate_package(package))


def test_unlisted_column_is_rejected() -> None:
    package = _package()
    package.files["team_summary.csv"] = b"club_id,new_metric\nx,1\n"
    assert any("lista branca" in problem for problem in validate_package(package))


def test_tampered_file_fails_the_hash_check() -> None:
    package = _package()
    package.files["team_summary.csv"] += b"\n"
    assert any("SHA-256" in problem for problem in validate_package(package))


def test_editorial_table_in_free_tier_is_rejected() -> None:
    free = _package(PackageTier.FREE_ATTRIBUTION)
    free.files["match_probabilities.csv"] = _package().files["match_probabilities.csv"]
    assert any("fora da camada" in problem for problem in validate_package(free))


def test_unpublishable_license_is_refused() -> None:
    with pytest.raises(EditorialPackageError):
        build_package(_snapshot("research_only_unverified"), PackageTier.FREE_ATTRIBUTION, allow_synthetic=True)


def test_licensed_source_without_attribution_is_refused() -> None:
    with pytest.raises(EditorialPackageError):
        build_package(_snapshot(attribution=None), PackageTier.FREE_ATTRIBUTION, allow_synthetic=True)


def test_synthetic_snapshot_is_refused_by_default() -> None:
    with pytest.raises(EditorialPackageError):
        build_package(_snapshot(), PackageTier.FREE_ATTRIBUTION)


def test_synthetic_package_is_never_written(tmp_path: Path) -> None:
    with pytest.raises(EditorialPackageError):
        write_package(_package(), tmp_path)


def test_written_edition_is_immutable(tmp_path: Path) -> None:
    package = _package()
    package.manifest["is_synthetic"] = False
    write_package(package, tmp_path)
    with pytest.raises(FileExistsError):
        write_package(package, tmp_path)


def test_written_edition_has_manifest_and_files(tmp_path: Path) -> None:
    package = _package(PackageTier.FREE_ATTRIBUTION)
    package.manifest["is_synthetic"] = False
    edition = write_package(package, tmp_path)
    assert sorted(path.name for path in edition.iterdir()) == ["manifest.json", "team_summary.csv", "team_summary.json"]
