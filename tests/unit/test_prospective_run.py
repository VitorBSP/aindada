"""Gravação local dos snapshots published, S0 e S1 (ADR-0018, card cerebro-operacao#185). Dados SINTÉTICOS
(tests/fixtures/synthetic.py): as finalizações são derivadas dos placares sintéticos, não vêm da ESPN."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from brasileirao import cli
from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import ClubStrengthVariance, RatingParams, ShotFeatures
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.team_shots import TeamShotData
from brasileirao.pipeline import ModelConfig, build_snapshot
from brasileirao.prospective_run import (
    PUBLISHED,
    SHADOW_S0,
    SHADOW_S1,
    SNAPSHOT_FILE,
    ProspectiveRunError,
    RoundInputs,
    entries_by_model,
    prospective_configs,
    record_prospective_round,
    reference_date_for,
    round_schedule,
    snapshot_bytes,
)
from brasileirao.storage.prospective_archive import ArchiveExistsError, ProspectiveArchive, eligible_by_round
from brasileirao.storage.schema import DataInfo
from brasileirao.validation import report as report_module
from brasileirao.validation.report import configuration_variants

SEASON, ROUND, SIMULATIONS, SEED = 2032, 20, 200, 11
DATA_INFO = DataInfo(
    source="synthetic-fixture",
    version="synthetic",
    license_status="synthetic",
    retrieved_at="2032-10-01T00:00:00",
    warnings=["dados sintéticos de teste"],
)
CONFIG = ModelConfig(
    "elo_attack_defense",
    RatingParams(),
    False,
    goal_dispersion=True,
    club_variance=ClubStrengthVariance(0.08, 0.5, 0.01),
    shot_features=ShotFeatures("espn_sog", 3.0, 8.0),
)


def _shots(matches: pd.DataFrame) -> TeamShotData:
    finished = matches[matches["status"] == "finished"].reset_index(drop=True)
    extra = (np.arange(len(finished)) % 3).astype(np.float64)
    linked = pd.DataFrame(
        {
            "match_id": finished["match_id"],
            "event_id": [f"synthetic-{index}" for index in range(len(finished))],
            "shots_home": finished["home_goals"].astype(float) * 3 + 5,
            "shots_away": finished["away_goals"].astype(float) * 3 + 4,
            "sog_home": finished["home_goals"].astype(float) + 2 + extra,
            "sog_away": finished["away_goals"].astype(float) + 2 + (2 - extra),
        }
    )
    return TeamShotData(linked, files=[{"file": "team_shots_synthetic.csv", "sha256": "0" * 64}])


def _inputs(
    matches: pd.DataFrame, rules: SeasonRules, registry: ClubRegistry, shots: TeamShotData | None
) -> RoundInputs:
    return RoundInputs(matches, rules, registry, CONFIG, DATA_INFO, None, shots)


def _record(root: Path, inputs: RoundInputs) -> dict[str, Path]:
    return record_prospective_round(ProspectiveArchive(root), inputs, SEASON, ROUND, SIMULATIONS, SEED)


def _tree(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _manifest(path: Path) -> dict[str, object]:
    manifest: dict[str, object] = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    return manifest


@pytest.fixture(scope="module")
def recorded(
    tmp_path_factory: pytest.TempPathFactory,
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> tuple[Path, dict[str, Path]]:
    root = tmp_path_factory.mktemp("prospective")
    inputs = _inputs(synthetic_matches, synthetic_rules, synthetic_registry, _shots(synthetic_matches))
    return root, _record(root, inputs)


# --- as três gravações --------------------------------------------------------------------------------------


def test_three_records_are_written(recorded: tuple[Path, dict[str, Path]]) -> None:
    _, paths = recorded
    assert set(paths) == {PUBLISHED, SHADOW_S0, SHADOW_S1} and all(path.is_dir() for path in paths.values())


def test_roles_are_published_and_shadow(recorded: tuple[Path, dict[str, Path]]) -> None:
    roles = {label: _manifest(path)["model_role"] for label, path in recorded[1].items()}
    assert roles == {PUBLISHED: "published", SHADOW_S0: "shadow", SHADOW_S1: "shadow"}


def test_shadows_carry_their_suffix(recorded: tuple[Path, dict[str, Path]]) -> None:
    versions = {label: str(_manifest(path)["model_version"]) for label, path in recorded[1].items()}
    assert (versions[SHADOW_S0].endswith("+shadow-s0"), versions[SHADOW_S1].endswith("+shadow-s1")) == (True, True)


def test_published_label_is_the_production_one(recorded: tuple[Path, dict[str, Path]]) -> None:
    assert _manifest(recorded[1][PUBLISHED])["model_version"] == "cmp-elo-ad-0.3.0+kalman-h003b+sog-h005b"


def test_s1_label_has_sog_and_no_kalman(recorded: tuple[Path, dict[str, Path]]) -> None:
    assert _manifest(recorded[1][SHADOW_S1])["model_version"] == "cmp-elo-ad-0.3.0+sog-h005b+shadow-s1"


def test_file_and_manifest_agree_on_the_model_version(recorded: tuple[Path, dict[str, Path]]) -> None:
    for path in recorded[1].values():
        snapshot = json.loads((path / SNAPSHOT_FILE).read_text(encoding="utf-8"))
        assert snapshot["model"]["model_version"] == _manifest(path)["model_version"]


def test_same_seed_simulations_and_run(recorded: tuple[Path, dict[str, Path]]) -> None:
    manifests = [_manifest(path) for path in recorded[1].values()]
    keys = {(m["seed"], m["n_simulations"], m["run_id"], m["reference_date"], m["round"]) for m in manifests}
    assert len(keys) == 1 and next(iter(keys))[:2] == (SEED, SIMULATIONS)


def test_shadows_differ_by_input_hashes(recorded: tuple[Path, dict[str, Path]]) -> None:
    hashes = {label: _manifest(path)["input_hashes"] for label, path in recorded[1].items()}
    assert hashes[SHADOW_S0] != hashes[SHADOW_S1] != hashes[PUBLISHED]


def test_only_sog_models_hash_the_espn_readings(recorded: tuple[Path, dict[str, Path]]) -> None:
    has_espn = {
        label: "espn_team_shots_linked" in dict(_manifest(path)["input_hashes"])  # type: ignore[call-overload]
        for label, path in recorded[1].items()
    }
    assert has_espn == {PUBLISHED: True, SHADOW_S0: False, SHADOW_S1: True}


def test_reference_date_is_the_eve_of_the_round(
    recorded: tuple[Path, dict[str, Path]], synthetic_matches: pd.DataFrame
) -> None:
    expected = reference_date_for(round_schedule(synthetic_matches, SEASON, ROUND)).isoformat()
    assert {_manifest(path)["reference_date"] for path in recorded[1].values()} == {expected}


def test_records_are_never_reconstructed(recorded: tuple[Path, dict[str, Path]]) -> None:
    assert all(_manifest(path)["reconstructed"] is False for path in recorded[1].values())


# --- aceite 1: sem sobrescrita ------------------------------------------------------------------------------


def test_second_run_of_the_same_round_is_refused(
    recorded: tuple[Path, dict[str, Path]],
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> None:
    root, _ = recorded
    inputs = _inputs(synthetic_matches, synthetic_rules, synthetic_registry, _shots(synthetic_matches))
    with pytest.raises(ArchiveExistsError):
        _record(root, inputs)


def test_refused_run_overwrites_nothing(
    recorded: tuple[Path, dict[str, Path]],
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> None:
    root, _ = recorded
    before = _tree(root)
    inputs = _inputs(synthetic_matches, synthetic_rules, synthetic_registry, _shots(synthetic_matches))
    with pytest.raises(ArchiveExistsError):
        _record(root, inputs)
    assert _tree(root) == before


# --- aceite 2: published idêntico ao pipeline ---------------------------------------------------------------


def test_published_is_byte_identical_to_the_pipeline(
    recorded: tuple[Path, dict[str, Path]],
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> None:
    path = recorded[1][PUBLISHED]
    archived = json.loads((path / SNAPSHOT_FILE).read_text(encoding="utf-8"))
    reference = date.fromisoformat(str(_manifest(path)["reference_date"]))
    pipeline_snapshot = build_snapshot(
        synthetic_matches,
        SEASON,
        reference,
        SIMULATIONS,
        SEED,
        synthetic_rules,
        synthetic_registry,
        CONFIG,
        DATA_INFO,
        shot_data=_shots(synthetic_matches),
    ).model_copy(update={"generated_at": archived["generated_at"]})
    expected = hashlib.sha256(snapshot_bytes(pipeline_snapshot)).hexdigest()
    assert _manifest(path)["files"] == {SNAPSHOT_FILE: expected}


# --- aceite 3: leitura de volta -----------------------------------------------------------------------------


def test_eligible_by_round_reads_back_the_three_records(
    recorded: tuple[Path, dict[str, Path]], synthetic_matches: pd.DataFrame
) -> None:
    root, paths = recorded
    schedule = round_schedule(synthetic_matches, SEASON, ROUND)
    chosen = {
        label: eligible_by_round(entries, [schedule]).get(ROUND)
        for label, entries in entries_by_model(ProspectiveArchive(root), SEASON).items()
    }
    assert {label: entry.path if entry else None for label, entry in chosen.items()} == paths


# --- aceite 4: zero vazamento -------------------------------------------------------------------------------


def _without_timestamp(path: Path) -> dict[str, object]:
    snapshot: dict[str, object] = json.loads((path / SNAPSHOT_FILE).read_text(encoding="utf-8"))
    snapshot.pop("generated_at")
    return snapshot


def test_future_results_change_nothing(
    tmp_path: Path,
    recorded: tuple[Path, dict[str, Path]],
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> None:
    reference = reference_date_for(round_schedule(synthetic_matches, SEASON, ROUND))
    altered = synthetic_matches.copy()
    future = (altered["match_date"].dt.date > reference) & (altered["status"] == "finished")
    assert future.any()
    altered.loc[future, "home_goals"] = altered.loc[future, "home_goals"] + 4
    shots = _shots(synthetic_matches)
    linked = shots.linked.copy()
    linked.loc[linked["match_id"].isin(altered.loc[future, "match_id"]), ["sog_home", "sog_away"]] = 30.0
    paths = _record(tmp_path, _inputs(altered, synthetic_rules, synthetic_registry, TeamShotData(linked, shots.files)))
    for label, path in paths.items():
        assert _without_timestamp(path) == _without_timestamp(recorded[1][label]), label


# --- recusas e subcomando -----------------------------------------------------------------------------------


def test_s1_without_espn_readings_is_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: ClubRegistry
) -> None:
    with pytest.raises(ProspectiveRunError, match="SOG"):
        _record(tmp_path, _inputs(synthetic_matches, synthetic_rules, synthetic_registry, None))


def test_refusal_writes_nothing(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: ClubRegistry
) -> None:
    with pytest.raises(ProspectiveRunError):
        _record(tmp_path, _inputs(synthetic_matches, synthetic_rules, synthetic_registry, None))
    assert _tree(tmp_path) == {}


def test_unknown_round_is_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: ClubRegistry
) -> None:
    inputs = _inputs(synthetic_matches, synthetic_rules, synthetic_registry, _shots(synthetic_matches))
    with pytest.raises(ProspectiveRunError, match="rodada"):
        record_prospective_round(ProspectiveArchive(tmp_path), inputs, SEASON, 99, SIMULATIONS, SEED)


def test_round_already_started_is_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: ClubRegistry
) -> None:
    inputs = _inputs(synthetic_matches, synthetic_rules, synthetic_registry, _shots(synthetic_matches))
    late = datetime(2040, 1, 1, tzinfo=UTC)
    with pytest.raises(ProspectiveRunError, match="começou"):
        record_prospective_round(
            ProspectiveArchive(tmp_path), inputs, SEASON, ROUND, SIMULATIONS, SEED, clock=lambda: late
        )


def test_command_is_registered() -> None:
    arguments = cli.build_parser().parse_args(["record-prospective", "--root", "x", "--season", "2027", "--round", "1"])
    assert (arguments.handler, arguments.root, arguments.season, arguments.round) == (
        cli.command_record_prospective,
        "x",
        2027,
        1,
    )


# --- fonte única das configurações (backtest de produção × registro prospectivo) ----------------------------

GATED = replace(
    CONFIG,
    club_variance=replace(CONFIG.club_variance, from_season=2027),
    shot_features=replace(CONFIG.shot_features, from_season=2027),
)


def test_prospective_configs_match_the_backtest_variants() -> None:
    variants = configuration_variants(GATED)
    assert prospective_configs(GATED) == {
        PUBLISHED: variants["production_2027"],
        SHADOW_S0: variants["reference_2026"],
        SHADOW_S1: variants["sog_only_2027"],
    }


def test_backtest_measures_the_same_variants_without_from_season() -> None:
    ungated = replace(
        GATED,
        club_variance=replace(GATED.club_variance, from_season=None),
        shot_features=replace(GATED.shot_features, from_season=None),
    )
    assert report_module._measured(GATED) == configuration_variants(ungated)


def test_s1_is_production_without_club_variance() -> None:
    s0, s1 = prospective_configs(GATED)[SHADOW_S0], prospective_configs(GATED)[SHADOW_S1]
    assert (s0.club_variance.enabled, s0.shot_features.enabled, s1.club_variance.enabled, s1.shot_features) == (
        False,
        False,
        False,
        GATED.shot_features,
    )
