"""SOG da ESPN no modelo de gols (ADR-0022, H005b). Dados SINTÉTICOS (tests/fixtures/synthetic.py): as
finalizações abaixo são derivadas dos placares sintéticos, não vêm da ESPN."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import ClubStrengthVariance, ModelTrainingConfig, RatingParams, ShotFeatures
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.team_shots import TeamShotData, link_to_gold
from brasileirao.exports.match_priors import (
    COLUMNS,
    MODEL_COLUMNS,
    PriorInputs,
    build_manifest,
    build_match_priors,
    frozen_parameters_provenance,
    validate_match_priors,
)
from brasileirao.pipeline import (
    ModelConfig,
    build_snapshot,
    load_model_config,
    prepare_simulation,
    snapshot_model_version,
)
from brasileirao.prediction.goals_model import GoalsModel, training_imputation
from brasileirao.ratings.shots import SOG_COLUMNS, ShotState, average_club_logs, build_shot_state_as_of
from brasileirao.storage.schema import DataInfo

H005B = ShotFeatures(source="espn_sog", h_for=3.0, h_against=8.0)
GATED = replace(H005B, from_season=2033)
REFERENCE = date(2032, 10, 25)
SEASONS = [2031, 2032]
TRAINING = ModelTrainingConfig(first_training_season=2030)
GENERATED_AT = datetime(2033, 1, 1, tzinfo=UTC)
DATA_INFO = DataInfo(
    source="synthetic-fixture",
    version="synthetic",
    license_status="synthetic",
    retrieved_at="2032-10-01T00:00:00",
    warnings=["dados sintéticos de teste"],
)


OFF = ShotFeatures()


def _config(shot_features: ShotFeatures = OFF) -> ModelConfig:
    return ModelConfig("elo_attack_defense", RatingParams(), False, goal_dispersion=True, shot_features=shot_features)


def _synthetic_shots(matches: pd.DataFrame) -> pd.DataFrame:
    """SOG sintético: gols + 2 + (posição % 3); uma em cada 17 partidas sem leitura (nulo)."""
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
    missing = np.arange(len(linked)) % 17 == 5
    linked.loc[missing, ["sog_home", "sog_away"]] = np.nan
    return linked


@pytest.fixture(scope="module")
def shot_data(synthetic_matches: pd.DataFrame) -> TeamShotData:
    return TeamShotData(
        _synthetic_shots(synthetic_matches),
        files=[{"file": "team_shots_synthetic.csv", "sha256": "0" * 64}],
        retrieved_at="2033-01-01T00:00:00+00:00",
    )


# --- configuração -------------------------------------------------------------------------------------------


def test_shot_features_are_off_by_default() -> None:
    assert not ShotFeatures().applies_to(2032)


def test_from_season_gates_the_shot_features() -> None:
    gated = replace(H005B, from_season=2027)
    assert (gated.applies_to(2026), gated.applies_to(2027)) == (False, True)


def test_model_config_without_the_key_keeps_the_shot_features_off(tmp_path: Path) -> None:
    payload = {
        "feature_set": "elo_attack_defense",
        "rating_params": json.loads(Path("data/gold/model_config.json").read_text())["rating_params"],
    }
    (tmp_path / "model_config.json").write_text(json.dumps(payload), encoding="utf-8")
    assert not load_model_config(tmp_path).shot_features.enabled


def test_production_config_turns_the_shot_features_on_from_2027() -> None:
    assert load_model_config().shot_features == ShotFeatures("espn_sog", 3, 8, 2027)


def test_model_version_gets_the_sog_suffix_after_the_kalman_one() -> None:
    config = replace(_config(H005B), club_variance=ClubStrengthVariance(s_off=0.08, q_round=0.01))
    assert snapshot_model_version(config, 2027, True) == "cmp-elo-ad-0.3.0+kalman-h003b+sog-h005b"


def test_model_version_without_active_sog_has_no_suffix() -> None:
    assert snapshot_model_version(_config(H005B), 2027, False) == "cmp-elo-ad-0.3.0"


# --- estado de SOG ------------------------------------------------------------------------------------------


def test_club_without_history_has_null_features() -> None:
    assert np.isnan(list(ShotState(3.0, 8.0).pair_features("a", "b").values())).all()


def test_first_reading_becomes_the_state() -> None:
    state = ShotState(3.0, 8.0)
    state.process_date([("a", "b", 6.0, 2.0)])
    assert state.club_logs("a") == (np.log(6.0), np.log(2.0))


def test_made_and_conceded_use_their_own_half_lives() -> None:
    state = ShotState(3.0, 8.0)
    state.process_date([("a", "b", 6.0, 2.0)])
    state.process_date([("a", "b", 2.0, 6.0)])
    alpha_for, alpha_against = 1 - 0.5 ** (1 / 3), 1 - 0.5 ** (1 / 8)
    expected = (np.log(6.0 + alpha_for * (2.0 - 6.0)), np.log(2.0 + alpha_against * (6.0 - 2.0)))
    assert np.allclose(state.club_logs("a"), expected)


def test_average_club_ignores_unknown_logs() -> None:
    assert average_club_logs([(1.0, 2.0), (float("nan"), 4.0)]) == (1.0, 3.0)


def test_missing_reading_does_not_move_the_state(synthetic_matches: pd.DataFrame, shot_data: TeamShotData) -> None:
    without = shot_data.linked.copy()
    target = without["match_id"] == without["match_id"].iloc[40]
    zeroed = without.copy()
    without.loc[target, ["sog_home", "sog_away"]] = np.nan
    zeroed.loc[target, ["sog_home", "sog_away"]] = 0.0
    dropped = without[~target]
    state_missing, _ = build_shot_state_as_of(synthetic_matches, without, REFERENCE, H005B)
    state_dropped, _ = build_shot_state_as_of(synthetic_matches, dropped, REFERENCE, H005B)
    state_zero, _ = build_shot_state_as_of(synthetic_matches, zeroed, REFERENCE, H005B)
    assert state_missing.made == state_dropped.made and state_missing.made != state_zero.made


def test_features_ignore_readings_after_the_reference_date(
    synthetic_matches: pd.DataFrame, shot_data: TeamShotData
) -> None:
    altered = shot_data.linked.copy()
    dates = altered.merge(synthetic_matches[["match_id", "match_date"]], on="match_id")["match_date"].dt.date
    altered.loc[(dates > REFERENCE).to_numpy(), ["sog_home", "sog_away"]] = 99.0
    _, before = build_shot_state_as_of(synthetic_matches, shot_data.linked, REFERENCE, H005B)
    _, after = build_shot_state_as_of(synthetic_matches, altered, REFERENCE, H005B)
    pd.testing.assert_frame_equal(before, after, check_exact=True)


def test_same_date_readings_do_not_enter_that_date_features(
    synthetic_matches: pd.DataFrame, shot_data: TeamShotData
) -> None:
    finished = synthetic_matches[synthetic_matches["status"] == "finished"]
    day = finished["match_date"].sort_values().iloc[200]
    same_day = set(finished.loc[finished["match_date"] == day, "match_id"])
    altered = shot_data.linked.copy()
    altered.loc[altered["match_id"].isin(same_day), ["sog_home", "sog_away"]] = 99.0
    _, before = build_shot_state_as_of(synthetic_matches, shot_data.linked, day.date(), H005B)
    _, after = build_shot_state_as_of(synthetic_matches, altered, day.date(), H005B)
    pd.testing.assert_frame_equal(before, after, check_exact=True)


def test_state_carries_over_between_seasons(synthetic_matches: pd.DataFrame, shot_data: TeamShotData) -> None:
    _, features = build_shot_state_as_of(synthetic_matches, shot_data.linked, REFERENCE, H005B)
    first_2032 = synthetic_matches[synthetic_matches["season"] == 2032].sort_values("match_date").iloc[0]
    row = features[features["match_id"] == first_2032["match_id"]]
    assert row[list(SOG_COLUMNS)].notna().all(axis=None)


# --- casamento ESPN × gold ----------------------------------------------------------------------------------


def test_link_keeps_null_readings_null(synthetic_matches: pd.DataFrame) -> None:
    match = synthetic_matches[synthetic_matches["status"] == "finished"].iloc[0]
    espn = pd.DataFrame(
        {
            "event_id": ["e1"],
            "club_id_home": [match["home_id"]],
            "club_id_away": [match["away_id"]],
            "kickoff_date": [match["match_date"]],
            "shots_home": [10.0],
            "shots_away": [8.0],
            "sog_home": [np.nan],
            "sog_away": [3.0],
        }
    )
    linked, _, _ = link_to_gold(espn, synthetic_matches)
    assert np.isnan(linked["sog_home"].iloc[0])


def test_link_drops_events_farther_than_the_window(synthetic_matches: pd.DataFrame) -> None:
    match = synthetic_matches[synthetic_matches["status"] == "finished"].iloc[0]
    espn = pd.DataFrame(
        {
            "event_id": ["e1"],
            "club_id_home": [match["home_id"]],
            "club_id_away": [match["away_id"]],
            "kickoff_date": [match["match_date"] + pd.Timedelta(days=400)],
            "shots_home": [10.0],
            "shots_away": [8.0],
            "sog_home": [4.0],
            "sog_away": [3.0],
        }
    )
    linked, unmatched, _ = link_to_gold(espn, synthetic_matches)
    assert (len(linked), unmatched) == (0, 1)


def test_empty_readings_are_not_available() -> None:
    assert not TeamShotData(pd.DataFrame(columns=["match_id", "sog_home", "sog_away"])).available


# --- modelo de gols -----------------------------------------------------------------------------------------


def _sog_training(synthetic_matches: pd.DataFrame, shot_data: TeamShotData) -> pd.DataFrame:
    from brasileirao.ratings.history import build_state_as_of  # noqa: PLC0415

    _, features = build_state_as_of(synthetic_matches, REFERENCE, 2032, RatingParams())
    _, shots = build_shot_state_as_of(synthetic_matches, shot_data.linked, REFERENCE, H005B)
    merged = features.merge(shots, on="match_id", how="left")
    return merged[merged["season"] < 2032]


def test_imputation_is_the_training_mean(synthetic_matches: pd.DataFrame, shot_data: TeamShotData) -> None:
    training = _sog_training(synthetic_matches, shot_data)
    model = GoalsModel.fit(training, "elo_attack_defense_sog", goal_dispersion=True)
    assert model.imputation["log_sog_for_home"] == pytest.approx(training["log_sog_for_home"].mean(), abs=0)


def test_null_feature_predicts_like_the_training_mean(synthetic_matches: pd.DataFrame, shot_data: TeamShotData) -> None:
    model = GoalsModel.fit(_sog_training(synthetic_matches, shot_data), "elo_attack_defense_sog")
    base = {"elo_diff": [30.0], "ad_log_home": [0.3], "ad_log_away": [0.1]}
    null_row = pd.DataFrame({**base, **{column: [np.nan] for column in SOG_COLUMNS}})
    mean_row = pd.DataFrame({**base, **{column: [model.imputation[column]] for column in SOG_COLUMNS}})
    assert np.array_equal(model.expected_goals(null_row)[0], model.expected_goals(mean_row)[0])


def test_training_without_any_reading_fails() -> None:
    training = pd.DataFrame({"log_sog_for_home": [np.nan, np.nan]})
    with pytest.raises(ValueError, match="sem nenhuma leitura"):
        training_imputation(training, ("log_sog_for_home",))


def test_base_feature_set_has_no_imputation(synthetic_matches: pd.DataFrame, shot_data: TeamShotData) -> None:
    model = GoalsModel.fit(_sog_training(synthetic_matches, shot_data), "elo_attack_defense")
    assert model.imputation == {}


# --- paridade com a flag desligada e uso com a flag ligada ----------------------------------------------------


def _snapshot(
    matches: pd.DataFrame,
    rules: SeasonRules,
    registry: ClubRegistry,
    config: ModelConfig,
    shot_data: TeamShotData | None,
) -> dict[str, object]:
    snapshot = build_snapshot(matches, 2032, REFERENCE, 300, 3, rules, registry, config, DATA_INFO, shot_data=shot_data)
    return snapshot.model_dump(exclude={"generated_at"})


def test_snapshot_before_from_season_is_identical_to_the_disabled_one(
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
    shot_data: TeamShotData,
) -> None:
    disabled = _snapshot(synthetic_matches, synthetic_rules, synthetic_registry, _config(), None)
    gated = _snapshot(synthetic_matches, synthetic_rules, synthetic_registry, _config(GATED), shot_data)
    assert disabled == gated


def test_snapshot_with_the_flag_and_no_readings_falls_back_to_the_base_model(
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
) -> None:
    empty = TeamShotData(pd.DataFrame(columns=["match_id", "sog_home", "sog_away"]))
    snapshot = build_snapshot(
        synthetic_matches,
        2032,
        REFERENCE,
        300,
        3,
        synthetic_rules,
        synthetic_registry,
        _config(H005B),
        DATA_INFO,
        shot_data=empty,
    )
    assert (snapshot.model.model_version, snapshot.model.feature_set) == ("cmp-elo-ad-0.3.0", "elo_attack_defense")


@pytest.fixture(scope="module")
def sog_snapshot(
    synthetic_matches: pd.DataFrame,
    synthetic_rules: SeasonRules,
    synthetic_registry: ClubRegistry,
    shot_data: TeamShotData,
) -> object:
    return build_snapshot(
        synthetic_matches,
        2032,
        REFERENCE,
        300,
        3,
        synthetic_rules,
        synthetic_registry,
        _config(H005B),
        DATA_INFO,
        shot_data=shot_data,
    )


def test_snapshot_with_sog_uses_the_sog_feature_set(sog_snapshot: object) -> None:
    model = sog_snapshot.model  # type: ignore[attr-defined]
    assert (model.model_version, model.feature_set) == ("cmp-elo-ad-0.3.0+sog-h005b", "elo_attack_defense_sog")


def test_snapshot_with_sog_has_four_coefficients_per_side(sog_snapshot: object) -> None:
    assert len(sog_snapshot.model.home_coefficients) == 4  # type: ignore[attr-defined]


def test_simulated_matches_use_sog_fixed_at_the_reference_date(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, shot_data: TeamShotData
) -> None:
    prepared = prepare_simulation(
        synthetic_matches, 2032, REFERENCE, synthetic_rules, _config(H005B), shot_data=shot_data
    )
    state, _ = build_shot_state_as_of(synthetic_matches, shot_data.linked, REFERENCE, H005B)
    club = prepared.simulator.club_ids[0]
    assert prepared.club_shots is not None and prepared.club_shots[club] == state.club_logs(club)


def test_simulation_with_sog_is_reproducible(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, shot_data: TeamShotData
) -> None:
    prepared = prepare_simulation(
        synthetic_matches, 2032, REFERENCE, synthetic_rules, _config(H005B), shot_data=shot_data
    )
    first, second = prepared.simulator.run(200, 11, False), prepared.simulator.run(200, 11, False)
    assert (first.points == second.points).all()


# --- export-match-priors ------------------------------------------------------------------------------------


def _priors(
    matches: pd.DataFrame, registry: ClubRegistry, config: ModelConfig, shot_data: TeamShotData | None
) -> pd.DataFrame:
    inputs = PriorInputs(matches, registry, config, TRAINING, shot_data)
    return build_match_priors(inputs, SEASONS, generated_at=GENERATED_AT)


def test_priors_before_from_season_are_identical_to_the_disabled_ones(
    synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry, shot_data: TeamShotData
) -> None:
    disabled = _priors(synthetic_matches, synthetic_registry, _config(), None)
    gated = _priors(synthetic_matches, synthetic_registry, _config(GATED), shot_data)
    pd.testing.assert_frame_equal(disabled, gated, check_exact=True)


@pytest.fixture(scope="module")
def sog_priors(
    synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry, shot_data: TeamShotData
) -> pd.DataFrame:
    return _priors(synthetic_matches, synthetic_registry, _config(replace(H005B, from_season=2032)), shot_data)


def test_priors_with_sog_keep_the_schema_columns(sog_priors: pd.DataFrame) -> None:
    assert list(sog_priors.columns) == COLUMNS


def test_priors_with_sog_pass_the_contract_validation(sog_priors: pd.DataFrame) -> None:
    assert validate_match_priors(sog_priors)["nan_in_model_columns"] == 0


def test_priors_label_only_the_sog_seasons(sog_priors: pd.DataFrame) -> None:
    labels = sog_priors.groupby("season")["model_version"].unique().map(list).to_dict()
    assert labels == {2031: ["cmp-elo-ad-0.3.0"], 2032: ["cmp-elo-ad-0.3.0+sog-h005b"]}


def test_priors_with_sog_change_the_probabilities(
    synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry, sog_priors: pd.DataFrame
) -> None:
    disabled = _priors(synthetic_matches, synthetic_registry, _config(), None)
    season = sog_priors["season"] == 2032
    assert not np.allclose(disabled.loc[season, MODEL_COLUMNS], sog_priors.loc[season, MODEL_COLUMNS])


def test_priors_ignore_readings_of_the_round_and_later(
    synthetic_matches: pd.DataFrame,
    synthetic_registry: ClubRegistry,
    shot_data: TeamShotData,
    sog_priors: pd.DataFrame,
) -> None:
    later = synthetic_matches[(synthetic_matches["season"] == 2032) & (synthetic_matches["round"] >= 12)]
    altered = shot_data.linked.copy()
    altered.loc[altered["match_id"].isin(later["match_id"]), ["sog_home", "sog_away"]] = 99.0
    config = _config(replace(H005B, from_season=2032))
    after = _priors(synthetic_matches, synthetic_registry, config, replace(shot_data, linked=altered))
    selected = (sog_priors["season"] == 2032) & (sog_priors["round"] <= 12)
    pd.testing.assert_frame_equal(
        sog_priors.loc[selected, MODEL_COLUMNS], after.loc[selected, MODEL_COLUMNS], check_exact=True
    )


def test_espn_source_entry_forbids_redistribution(shot_data: TeamShotData) -> None:
    entry = shot_data.source_entry([2027])
    assert (entry["redistribution"], entry["license_status"]) == (False, "research_only_unverified")


def test_provenance_records_the_half_lives(tmp_path: Path) -> None:
    config_path, report_path = tmp_path / "model_config.json", tmp_path / "backtest_report.json"
    config_path.write_text("{}", encoding="utf-8")
    report_path.write_text(json.dumps({"model_version": "cmp-elo-ad-0.3.0"}), encoding="utf-8")
    provenance = frozen_parameters_provenance(config_path, report_path, {"h_for": 3.0, "h_against": 8.0})
    assert provenance["shot_features"] == {"h_for": 3.0, "h_against": 8.0}


def test_provenance_without_sog_has_no_shot_key(tmp_path: Path) -> None:
    config_path, report_path = tmp_path / "model_config.json", tmp_path / "backtest_report.json"
    config_path.write_text("{}", encoding="utf-8")
    report_path.write_text(json.dumps({"model_version": "cmp-elo-ad-0.3.0"}), encoding="utf-8")
    assert "shot_features" not in frozen_parameters_provenance(config_path, report_path)


@pytest.fixture(scope="module")
def sog_manifest(
    tmp_path_factory: pytest.TempPathFactory,
    synthetic_matches: pd.DataFrame,
    synthetic_registry: ClubRegistry,
    shot_data: TeamShotData,
    sog_priors: pd.DataFrame,
) -> dict[str, object]:
    from tests.fixtures.synthetic import SYNTHETIC_CLUBS_CSV, SYNTHETIC_SOURCE  # noqa: PLC0415

    root = tmp_path_factory.mktemp("sog_manifest")
    gold, config_path, report_path = root / "matches.csv", root / "model_config.json", root / "backtest_report.json"
    gold.write_text("sintetico\n", encoding="utf-8")
    config_path.write_text("{}", encoding="utf-8")
    report_path.write_text(json.dumps({"model_version": "cmp-elo-ad-0.3.0"}), encoding="utf-8")
    source = {
        "source_name": SYNTHETIC_SOURCE,
        "license_status": "licensed_with_attribution",
        "allowed_uses": ["research_local", "prototype_local"],
        "seasons": SEASONS,
    }
    inputs = PriorInputs(
        synthetic_matches, synthetic_registry, _config(replace(H005B, from_season=2032)), TRAINING, shot_data
    )
    return build_manifest(
        sog_priors,
        validate_match_priors(sog_priors),
        inputs,
        {"sources": [source]},
        SEASONS,
        "serie_a",
        {},
        gold,
        config_path,
        SYNTHETIC_CLUBS_CSV,
        GENERATED_AT,
        report_path,
    )


def test_manifest_lists_the_espn_source_only_for_sog_seasons(sog_manifest: dict[str, object]) -> None:
    sources = {entry["source_name"]: entry["seasons"] for entry in sog_manifest["sources"]}  # type: ignore[attr-defined]
    assert sources["espn_summary_athlete_shots"] == [2032]


def test_manifest_takes_the_most_restrictive_license_with_espn(sog_manifest: dict[str, object]) -> None:
    assert sog_manifest["license"]["most_restrictive_status"] == "research_only_unverified"  # type: ignore[index]


def test_manifest_records_the_model_version_per_season(sog_manifest: dict[str, object]) -> None:
    assert sog_manifest["model"]["model_version_by_season"] == {  # type: ignore[index]
        "2031": "cmp-elo-ad-0.3.0",
        "2032": "cmp-elo-ad-0.3.0+sog-h005b",
    }


def test_manifest_records_the_half_lives_in_the_provenance(sog_manifest: dict[str, object]) -> None:
    shot = sog_manifest["frozen_parameters_provenance"]["shot_features"]  # type: ignore[index]
    assert (shot["h_for"], shot["h_against"], shot["active_seasons"]) == (3.0, 8.0, [2032])


def test_manifest_with_sog_marks_late_espn_capture_as_unverified(sog_manifest: dict[str, object]) -> None:
    by_status = sog_manifest["eligible_cut_assessment"]["cuts_by_status"]  # type: ignore[index]
    assert by_status.get("verified_capture_before_cutoff", 0) == 0
