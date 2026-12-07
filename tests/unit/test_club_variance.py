"""Variância por clube da força latente (ADR-0021, H003b). Dados SINTÉTICOS (tests/fixtures/synthetic.py)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import ClubStrengthVariance, RatingParams, SimulationUncertainty
from brasileirao.pipeline import (
    ModelConfig,
    build_snapshot,
    load_model_config,
    metrics_for_snapshot,
    prepare_simulation,
    snapshot_model_version,
)
from brasileirao.simulation.club_variance import club_strength_sd
from brasileirao.storage.schema import DataInfo

H003B = ClubStrengthVariance(s_off=0.08, r=0.5, q_round=0.01)
PRODUCTION_RATING_PARAMS = json.loads(Path("data/gold/model_config.json").read_text(encoding="utf-8"))["rating_params"]
REFERENCE = date(2032, 10, 25)
DATA_INFO = DataInfo(
    source="synthetic-fixture",
    version="synthetic",
    license_status="synthetic",
    retrieved_at="2032-10-01T00:00:00",
    warnings=["dados sintéticos de teste"],
)


OFF = ClubStrengthVariance()


def _config(club_variance: ClubStrengthVariance = OFF, strength_sd: float = 0.0) -> ModelConfig:
    return ModelConfig(
        "elo_attack_defense",
        RatingParams(),
        False,
        uncertainty=SimulationUncertainty(strength_sd=strength_sd),
        goal_dispersion=True,
        club_variance=club_variance,
    )


@pytest.fixture(scope="module")
def prepared(synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules) -> object:
    return prepare_simulation(synthetic_matches, 2032, REFERENCE, synthetic_rules, _config(H003B))


def test_disabled_variance_returns_no_club_sd(synthetic_matches: pd.DataFrame) -> None:
    assert club_strength_sd(synthetic_matches, REFERENCE, 2032, ClubStrengthVariance()) == {}


def test_from_season_turns_the_variance_off_before_it(synthetic_matches: pd.DataFrame) -> None:
    gated = ClubStrengthVariance(s_off=0.08, r=0.5, q_round=0.01, from_season=2033)
    assert club_strength_sd(synthetic_matches, REFERENCE, 2032, gated) == {}


def test_zero_club_sd_reproduces_the_run_without_it(prepared: object) -> None:
    simulator = prepared.simulator  # type: ignore[attr-defined]
    before = simulator.run(400, 7, False, SimulationUncertainty())
    after = simulator.run(400, 7, False, SimulationUncertainty(), dict.fromkeys(simulator.club_ids, 0.0))
    assert (before.positions == after.positions).all() and (before.points == after.points).all()


def test_constant_club_sd_reproduces_the_global_strength_sd(prepared: object) -> None:
    simulator = prepared.simulator  # type: ignore[attr-defined]
    global_sd = simulator.run(400, 7, False, SimulationUncertainty(strength_sd=0.07))
    per_club = simulator.run(400, 7, False, SimulationUncertainty(), dict.fromkeys(simulator.club_ids, 0.07))
    assert (global_sd.points == per_club.points).all()


def test_global_and_club_sd_combine_in_quadrature(prepared: object) -> None:
    simulator = prepared.simulator  # type: ignore[attr-defined]
    combined = simulator.run(
        400, 7, False, SimulationUncertainty(strength_sd=0.03), dict.fromkeys(simulator.club_ids, 0.04)
    )
    single = simulator.run(400, 7, False, SimulationUncertainty(strength_sd=0.05))
    assert (combined.points == single.points).all()


def test_same_seed_reproduces_the_run_with_club_sd(prepared: object) -> None:
    simulator, club_sd = prepared.simulator, prepared.club_sd  # type: ignore[attr-defined]
    first = simulator.run(400, 11, False, SimulationUncertainty(), club_sd)
    second = simulator.run(400, 11, False, SimulationUncertainty(), club_sd)
    assert (first.points == second.points).all()


def test_club_sd_widens_the_points_distribution(prepared: object) -> None:
    simulator, club_sd = prepared.simulator, prepared.club_sd  # type: ignore[attr-defined]
    plain = simulator.run(2000, 5, False, SimulationUncertainty())
    widened = simulator.run(2000, 5, False, SimulationUncertainty(), club_sd)
    assert widened.points.std(axis=0).mean() > plain.points.std(axis=0).mean()


def test_every_club_of_the_season_gets_a_positive_sd(prepared: object) -> None:
    simulator, club_sd = prepared.simulator, prepared.club_sd  # type: ignore[attr-defined]
    assert set(club_sd) == set(simulator.club_ids) and min(club_sd.values()) > 0


def test_sd_shrinks_as_the_season_is_played(synthetic_matches: pd.DataFrame) -> None:
    early = club_strength_sd(synthetic_matches, date(2032, 4, 2), 2032, H003B)
    late = club_strength_sd(synthetic_matches, REFERENCE, 2032, H003B)
    assert np.mean(list(late.values())) < np.mean(list(early.values()))


def test_sd_uses_only_match_counts_not_results(synthetic_matches: pd.DataFrame) -> None:
    changed = synthetic_matches.copy()
    finished = changed["status"] == "finished"
    changed.loc[finished, "home_goals"] = changed.loc[finished, "away_goals"]
    assert club_strength_sd(changed, REFERENCE, 2032, H003B) == club_strength_sd(
        synthetic_matches, REFERENCE, 2032, H003B
    )


def test_sd_ignores_matches_after_the_reference_date(synthetic_matches: pd.DataFrame) -> None:
    observed = synthetic_matches[synthetic_matches["match_date"].dt.date <= REFERENCE]
    assert club_strength_sd(observed, REFERENCE, 2032, H003B) == club_strength_sd(
        synthetic_matches, REFERENCE, 2032, H003B
    )


def test_model_version_gets_the_suffix_only_where_the_variance_applies() -> None:
    gated = _config(ClubStrengthVariance(s_off=0.08, r=0.5, q_round=0.01, from_season=2027))
    assert (snapshot_model_version(gated, 2026), snapshot_model_version(gated, 2027)) == (
        "cmp-elo-ad-0.3.0",
        "cmp-elo-ad-0.3.0+kalman-h003b",
    )


def test_snapshot_before_from_season_is_identical_to_the_disabled_one(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: object
) -> None:
    gated = ClubStrengthVariance(s_off=0.08, r=0.5, q_round=0.01, from_season=2033)
    args = (synthetic_matches, 2032, REFERENCE, 300, 3, synthetic_rules, synthetic_registry)
    disabled = build_snapshot(*args, _config(), DATA_INFO).model_dump(exclude={"generated_at"})  # type: ignore[arg-type]
    before = build_snapshot(*args, _config(gated), DATA_INFO).model_dump(exclude={"generated_at"})  # type: ignore[arg-type]
    assert disabled == before


def test_snapshot_records_the_variance_where_it_applies(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: object
) -> None:
    snapshot = build_snapshot(
        synthetic_matches,
        2032,
        REFERENCE,
        300,
        3,
        synthetic_rules,
        synthetic_registry,
        _config(H003B),
        DATA_INFO,  # type: ignore[arg-type]
    )
    assert snapshot.model.simulation_uncertainty["club_variance_s_off"] == 0.08


def test_model_config_reads_the_club_variance(tmp_path: Path) -> None:
    payload = {
        "feature_set": "elo_attack_defense",
        "rating_params": json.loads(Path("data/gold/model_config.json").read_text())["rating_params"],
    }
    payload["club_strength_variance"] = {"s_off": 0.08, "r": 0.5, "q_round": 0.01, "from_season": 2027}
    (tmp_path / "model_config.json").write_text(json.dumps(payload), encoding="utf-8")
    assert load_model_config(tmp_path).club_variance == ClubStrengthVariance(0.08, 0.5, 0.01, 2027)


def test_model_config_without_the_key_keeps_the_variance_off(tmp_path: Path) -> None:
    payload = {
        "feature_set": "elo_attack_defense",
        "rating_params": json.loads(Path("data/gold/model_config.json").read_text())["rating_params"],
    }
    (tmp_path / "model_config.json").write_text(json.dumps(payload), encoding="utf-8")
    assert not load_model_config(tmp_path).club_variance.enabled


def test_production_config_turns_the_variance_on_from_2027() -> None:
    assert load_model_config().club_variance == ClubStrengthVariance(0.08, 0.5, 0.01, 2027)


def test_metrics_take_the_snapshot_label_and_keep_the_backtest_one() -> None:
    report = metrics_for_snapshot({"model_version": "cmp-elo-ad-0.3.0"}, "cmp-elo-ad-0.3.0+kalman-h003b")
    assert (report["model_version"], report["backtest_model_version"]) == (
        "cmp-elo-ad-0.3.0+kalman-h003b",
        "cmp-elo-ad-0.3.0",
    )


def test_metrics_are_untouched_when_the_label_is_the_same() -> None:
    report = {"model_version": "cmp-elo-ad-0.3.0"}
    assert metrics_for_snapshot(report, "cmp-elo-ad-0.3.0") is report
