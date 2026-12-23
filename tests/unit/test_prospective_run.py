"""Gravação local dos snapshots published, S0 e S1 (ADR-0018, card cerebro-operacao#185). Dados SINTÉTICOS
(tests/fixtures/synthetic.py): as finalizações são derivadas dos placares sintéticos, não vêm da ESPN."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from brasileirao import cli
from brasileirao import pipeline as pipeline_module
from brasileirao import prospective_run as prospective_module
from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import ClubStrengthVariance, RatingParams, ShotFeatures
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.team_shots import TeamShotData
from brasileirao.exports.round_eligibility import RoundSchedule, round_schedules
from brasileirao.pipeline import ModelConfig, build_snapshot
from brasileirao.prospective_run import (
    PUBLISHED,
    SERIE_B,
    SERIE_B_FILE,
    SHADOW_S0,
    SHADOW_S1,
    SNAPSHOT_FILE,
    ProspectiveRunError,
    RoundInputs,
    SerieBRoundInputs,
    entries_by_model,
    prospective_configs,
    record_prospective_round,
    record_serie_b_round,
    reference_date_for,
    round_schedule,
    serie_b_forecast_bytes,
    snapshot_bytes,
)
from brasileirao.serie_b.forecast import SERIE_B_MODEL_VERSION
from brasileirao.serie_b.rules import load_serie_b_rules
from brasileirao.serie_b.schema import SerieBForecast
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


# --- Série B (ADR-0023, R6 e R7) e Série A inalterada --------------------------------------------------------


def _frozen_clock(monkeypatch: pytest.MonkeyPatch, start: datetime) -> Callable[[], datetime]:
    """Relógio e `run_id` fixos: cada leitura do relógio avança 1 segundo a partir de `start`."""
    ticks = {"n": 0}

    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Frozen:  # type: ignore[override]
            ticks["n"] += 1
            moment = start + timedelta(seconds=ticks["n"])
            return cls.fromtimestamp(moment.timestamp(), tz=tz)

    monkeypatch.setattr(pipeline_module, "datetime", Frozen)
    monkeypatch.setattr(prospective_module.uuid, "uuid4", lambda: uuid.UUID(int=7))
    return lambda: Frozen.now(UTC)


def _serie_b_inputs(matches: pd.DataFrame, registry: ClubRegistry) -> SerieBRoundInputs:
    """Série B SINTÉTICA: a temporada 2032 do fixture com o regulamento da Série B (temporada trocada)."""
    finished = matches[(matches["season"] == SEASON) & (matches["status"] == "finished")]
    sources = {
        "reference_date": finished["match_date"].max().date().isoformat(),
        "sources": [
            {
                "tag": "synthetic@1",
                "source_name": "synthetic",
                "version": "1",
                "origin": "tests/fixtures",
                "retrieved_at": "2032-10-01",
                "license_status": "verified_open",
                "license_name": "synthetic",
                "allowed_uses": ["public_display_derived"],
                "attribution": "dados sintéticos",
            }
        ],
    }
    rules = replace(load_serie_b_rules(2026), season=SEASON)
    return SerieBRoundInputs(
        matches, sources, rules, registry, ModelConfig("elo_attack_defense", RatingParams(), False)
    )


def _next_round(matches: pd.DataFrame, reference: date) -> RoundSchedule:
    schedules = [schedule for schedule in round_schedules(matches[matches["season"] == SEASON])]
    return min((schedule for schedule in schedules if schedule.first_day > reference), key=lambda s: s.first_day)


@pytest.fixture(scope="module")
def serie_b_recorded(
    tmp_path_factory: pytest.TempPathFactory, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> tuple[Path, Path, SerieBRoundInputs, RoundSchedule]:
    root = tmp_path_factory.mktemp("prospective-serie-b")
    inputs = _serie_b_inputs(synthetic_matches, synthetic_registry)
    schedule = _next_round(synthetic_matches, date.fromisoformat(str(inputs.sources["reference_date"])))
    path = record_serie_b_round(ProspectiveArchive(root), inputs, SEASON, schedule, SIMULATIONS, SEED)
    return root, path, inputs, schedule


def test_serie_a_recording_is_byte_identical_with_serie_b_in_the_archive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> None:
    """Mesmo relógio e mesmo `run_id`: a Série A grava os mesmos bytes, com ou sem Série B no registro."""
    start = round_schedule(synthetic_matches, SEASON, ROUND).first_kickoff.astimezone(UTC) - timedelta(days=2)
    trees = []
    for name, with_serie_b in (("so-a", False), ("com-b", True)):
        root = tmp_path / name
        if with_serie_b:
            inputs_b = _serie_b_inputs(synthetic_matches, synthetic_registry)
            schedule = _next_round(synthetic_matches, date.fromisoformat(str(inputs_b.sources["reference_date"])))
            record_serie_b_round(ProspectiveArchive(root), inputs_b, SEASON, schedule, SIMULATIONS, SEED)
        clock = _frozen_clock(monkeypatch, start)
        inputs = _inputs(synthetic_matches, synthetic_rules, synthetic_registry, _shots(synthetic_matches))
        record_prospective_round(ProspectiveArchive(root), inputs, SEASON, ROUND, SIMULATIONS, SEED, clock=clock)
        trees.append({key: value for key, value in _tree(root).items() if key.startswith("serie-a/")})
    assert trees[0] == trees[1] and len(trees[0]) == 6


def test_serie_b_record_is_under_its_own_competition(serie_b_recorded: tuple) -> None:
    _, path, _, _ = serie_b_recorded
    assert _manifest(path)["competition"] == SERIE_B and path.parts[-4] == SERIE_B


def test_serie_b_records_only_the_published_model(serie_b_recorded: tuple) -> None:
    root, _, _, _ = serie_b_recorded
    archive = ProspectiveArchive(root)
    published, shadows = archive.entries(SERIE_B, SEASON, "published"), archive.entries(SERIE_B, SEASON, "shadow")
    assert (len(published), len(shadows), published[0].manifest.model_version) == (1, 0, SERIE_B_MODEL_VERSION)


def test_serie_b_reference_date_comes_from_the_snapshot(serie_b_recorded: tuple) -> None:
    _, path, inputs, _ = serie_b_recorded
    forecast = json.loads((path / SERIE_B_FILE).read_text(encoding="utf-8"))
    assert _manifest(path)["reference_date"] == forecast["reference_date"] == inputs.sources["reference_date"]


def test_serie_b_file_is_the_published_serialization(serie_b_recorded: tuple) -> None:
    _, path, _, _ = serie_b_recorded
    content = (path / SERIE_B_FILE).read_bytes()
    forecast = SerieBForecast.model_validate_json(content)
    assert content == serie_b_forecast_bytes(forecast)


def test_serie_b_record_is_eligible_for_its_round(serie_b_recorded: tuple) -> None:
    root, path, _, schedule = serie_b_recorded
    chosen = eligible_by_round(ProspectiveArchive(root).entries(SERIE_B, SEASON, "published"), [schedule])
    assert chosen[schedule.round_number].path == path


def test_serie_b_manifest_has_no_club_names(serie_b_recorded: tuple, synthetic_registry: ClubRegistry) -> None:
    _, path, _, _ = serie_b_recorded
    text = (path / "manifest.json").read_text(encoding="utf-8")
    assert not [club.display_name for club in synthetic_registry.clubs.values() if club.display_name in text]


def test_serie_b_does_not_touch_serie_a_entries(serie_b_recorded: tuple) -> None:
    root, _, _, _ = serie_b_recorded
    assert all(entries == [] for entries in entries_by_model(ProspectiveArchive(root), SEASON).values())


def test_serie_b_second_run_of_the_round_is_refused(serie_b_recorded: tuple) -> None:
    root, _, inputs, schedule = serie_b_recorded
    with pytest.raises(ArchiveExistsError):
        record_serie_b_round(ProspectiveArchive(root), inputs, SEASON, schedule, SIMULATIONS, SEED)


def test_serie_b_data_not_older_than_the_round_is_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    inputs = _serie_b_inputs(synthetic_matches, synthetic_registry)
    schedule = _next_round(synthetic_matches, date.fromisoformat(str(inputs.sources["reference_date"])))
    late = replace(inputs, sources={**inputs.sources, "reference_date": schedule.first_day.isoformat()})
    with pytest.raises(ProspectiveRunError, match="não é prospectivo"):
        record_serie_b_round(ProspectiveArchive(tmp_path), late, SEASON, schedule, SIMULATIONS, SEED)


def test_serie_b_round_already_started_is_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    inputs = _serie_b_inputs(synthetic_matches, synthetic_registry)
    schedule = _next_round(synthetic_matches, date.fromisoformat(str(inputs.sources["reference_date"])))
    after = schedule.first_kickoff + timedelta(minutes=1)
    with pytest.raises(ProspectiveRunError, match="já começou"):
        record_serie_b_round(
            ProspectiveArchive(tmp_path), inputs, SEASON, schedule, SIMULATIONS, SEED, clock=lambda: after
        )
    assert not any(tmp_path.rglob("*"))
