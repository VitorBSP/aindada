"""Número Mágico probabilístico (card cerebro-operacao#124). Dados SINTÉTICOS (tests/fixtures/synthetic.py)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest

from brasileirao.competition_rules.scenarios import enumerate_external_scenarios
from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import RatingParams
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.pipeline import ModelConfig, build_snapshot, magic_numbers_info
from brasileirao.simulation.engine import SimulationResult
from brasileirao.simulation.magic_numbers import CUTS, LEVELS, compute_magic_numbers, magic_numbers_from
from brasileirao.storage.schema import DataInfo, MagicNumbersInfo, PredictionSnapshot

REFERENCE = date(2032, 10, 25)
DATA_INFO = DataInfo(
    source="synthetic-fixture",
    version="synthetic",
    license_status="synthetic",
    retrieved_at="2032-10-01T00:00:00",
    warnings=["dados sintéticos de teste"],
)
CONFIG = ModelConfig("elo_attack_defense", RatingParams(), False, goal_dispersion=True)
CLUBS = tuple(f"sintetico-{index:02d}" for index in range(1, 21))


@dataclass
class FakeResult:
    """Só os campos que o cálculo lê: classificação e pontos finais por simulação."""

    club_ids: tuple[str, ...]
    positions: npt.NDArray[np.int64]
    points: npt.NDArray[np.int64]

    @property
    def n_simulations(self) -> int:
        return int(self.points.shape[0])


def _finished_season(points: list[int], n_simulations: int = 50) -> SimulationResult:
    """Temporada encerrada: todas as simulações iguais; a ordem de `CLUBS` é a classificação final."""
    positions = np.tile(np.arange(len(points)), (n_simulations, 1))
    return cast(SimulationResult, FakeResult(CLUBS, positions, np.tile(np.array(points), (n_simulations, 1))))


def _levels(values: Any) -> tuple[int | None, int | None, int | None]:
    return values.p50, values.p80, values.p95


# --- regra básica -------------------------------------------------------------------------------------------


def test_clear_separation_gives_the_same_number_for_every_level() -> None:
    assert _levels(magic_numbers_from([10, 10, 20, 20], [False, False, True, True])) == (20, 20, 20)


def test_observed_bounds_mark_where_the_outcome_starts_and_stops_failing() -> None:
    result = magic_numbers_from([10, 15, 15, 20], [False, True, False, True])
    assert (result.min_points_observed, result.max_points_observed) == (15, 15)


def test_half_and_half_at_one_total_reaches_only_fifty_percent() -> None:
    assert _levels(magic_numbers_from([15, 15, 15, 15], [True, False, True, False])) == (15, None, None)


def test_a_failing_total_above_resets_the_number() -> None:
    assert magic_numbers_from([10, 11, 12], [True, False, True]).p50 == 12


def test_levels_use_the_fraction_at_each_total() -> None:
    points = [30] * 10 + [31] * 10 + [32] * 10
    achieved = [True] * 6 + [False] * 4 + [True] * 9 + [False] + [True] * 10
    assert _levels(magic_numbers_from(points, achieved)) == (30, 31, 32)


def test_outcome_never_reached_gives_nulls() -> None:
    result = magic_numbers_from([10, 20], [False, False])
    assert (result.p50, result.min_points_observed, result.max_points_observed) == (None, None, 20)


def test_outcome_always_reached_has_no_failing_total() -> None:
    result = magic_numbers_from([10, 20], [True, True])
    assert (result.p50, result.max_points_observed) == (10, None)


def test_empty_input_gives_nulls() -> None:
    assert _levels(magic_numbers_from([], [])) == (None, None, None)


def test_different_shapes_are_refused() -> None:
    with pytest.raises(ValueError, match="formatos"):
        magic_numbers_from([1, 2], [True])


def test_negative_points_are_refused() -> None:
    with pytest.raises(ValueError, match="negativos"):
        magic_numbers_from([-1, 2], [True, False])


@pytest.mark.parametrize("seed", range(20))
def test_levels_are_monotonic_on_random_data(seed: int) -> None:
    generator = np.random.default_rng(seed)
    points = generator.integers(20, 90, 4000)
    achieved = generator.random(4000) < 1 / (1 + np.exp(-(points - generator.uniform(40, 70)) / 4))
    values = [value for value in _levels(magic_numbers_from(points, achieved)) if value is not None]
    assert values == sorted(values)


@pytest.mark.parametrize("seed", range(10))
def test_a_null_level_implies_null_higher_levels(seed: int) -> None:
    generator = np.random.default_rng(seed)
    points = generator.integers(0, 5, 50)
    levels = _levels(magic_numbers_from(points, generator.random(50) < 0.6))
    first_null = next((index for index, value in enumerate(levels) if value is None), len(levels))
    assert all(value is None for value in levels[first_null:])


# --- temporada encerrada e empates --------------------------------------------------------------------------


# 16º e 17º empatados com 42: um escapa e o outro cai pelo desempate.
FINAL_POINTS = [80, 72, 70, 66, 60, 58, 57, 55, 53, 50, 49, 48, 47, 46, 45, 42, 42, 38, 35, 30]


def test_finished_season_title_needs_the_champion_points(synthetic_rules: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(synthetic_rules)
    result = compute_magic_numbers(_finished_season(FINAL_POINTS), synthetic_rules, scenarios)
    assert _levels(result.cuts["title"]) == (80, 80, 80)


def test_finished_season_tie_on_the_relegation_line_splits_the_total(synthetic_rules: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(synthetic_rules)
    result = compute_magic_numbers(_finished_season(FINAL_POINTS), synthetic_rules, scenarios)
    assert _levels(result.cuts["avoid_relegation"]) == (42, 45, 45)


def test_finished_season_relegation_bounds_are_the_tied_total(synthetic_rules: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(synthetic_rules)
    cut = compute_magic_numbers(_finished_season(FINAL_POINTS), synthetic_rules, scenarios).cuts["avoid_relegation"]
    assert (cut.min_points_observed, cut.max_points_observed) == (42, 42)


def test_finished_season_is_monotonic_in_every_cut(synthetic_rules: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(synthetic_rules)
    result = compute_magic_numbers(_finished_season(FINAL_POINTS), synthetic_rules, scenarios)
    for values in [*result.cuts.values(), *(cut for by_cut in result.by_scenario.values() for cut in by_cut.values())]:
        present = [value for value in _levels(values) if value is not None]
        assert present == sorted(present)


def test_cumulative_cuts_never_need_more_points_than_narrower_ones(synthetic_rules: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(synthetic_rules)
    cuts = compute_magic_numbers(_finished_season(FINAL_POINTS), synthetic_rules, scenarios).cuts
    order = [cuts[name].p95 for name in ("title", "libertadores_groups", "libertadores_prelim", "sudamericana")]
    assert order == sorted(order, reverse=True)


# --- simulação real (sintética) e cenários ------------------------------------------------------------------


@pytest.fixture(scope="module")
def snapshot(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: ClubRegistry
) -> PredictionSnapshot:
    return build_snapshot(
        synthetic_matches, 2032, REFERENCE, 400, 3, synthetic_rules, synthetic_registry, CONFIG, DATA_INFO
    )


def test_snapshot_carries_the_magic_numbers_block(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None and set(snapshot.magic_numbers.cuts) == set(CUTS)


def test_block_records_basis_and_simulations(snapshot: PredictionSnapshot) -> None:
    block = snapshot.magic_numbers
    assert block is not None and (block.basis, block.n_simulations) == ("monte_carlo_empirical", 400)


def test_block_records_the_scenario_count(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None and snapshot.magic_numbers.n_scenarios == len(snapshot.scenarios)


def test_snapshot_levels_are_monotonic(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None
    for cut in snapshot.magic_numbers.cuts.values():
        present = [value for value in (cut.p50, cut.p80, cut.p95) if value is not None]
        assert present == sorted(present)


def test_scenario_range_is_present_with_several_scenarios(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None and len(snapshot.scenarios) > 1
    assert all(cut.scenario_range is not None for cut in snapshot.magic_numbers.cuts.values())


def test_reference_needs_at_least_the_worst_scenario(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None
    for cut in snapshot.magic_numbers.cuts.values():
        assert cut.scenario_range is not None
        for name in LEVELS:
            value, bounds = getattr(cut, name), cut.scenario_range[name]
            if value is not None and bounds.max is not None:
                assert value >= bounds.max


def test_scenario_free_cuts_have_no_spread(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None
    for name in ("title", "avoid_relegation"):
        bounds = snapshot.magic_numbers.cuts[name].scenario_range
        assert bounds is not None and all(bound.min == bound.max for bound in bounds.values())


def test_single_scenario_has_no_range(synthetic_rules: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(synthetic_rules)[:1]
    block = magic_numbers_info(_finished_season(FINAL_POINTS), synthetic_rules, scenarios)
    assert all(cut.scenario_range is None for cut in block.cuts.values())


def test_computation_does_not_change_the_simulation(synthetic_rules: SeasonRules) -> None:
    result = _finished_season(FINAL_POINTS)
    before = (result.points.copy(), result.positions.copy())
    compute_magic_numbers(result, synthetic_rules, enumerate_external_scenarios(synthetic_rules))
    assert np.array_equal(before[0], result.points) and np.array_equal(before[1], result.positions)


def test_no_scenarios_is_refused(synthetic_rules: SeasonRules) -> None:
    with pytest.raises(ValueError, match="cenário"):
        compute_magic_numbers(_finished_season(FINAL_POINTS), synthetic_rules, [])


# --- compatibilidade de schema ------------------------------------------------------------------------------


def test_snapshot_without_the_block_still_validates(snapshot: PredictionSnapshot) -> None:
    legacy = snapshot.model_dump(mode="json")
    legacy.pop("magic_numbers")
    assert PredictionSnapshot.model_validate(legacy).magic_numbers is None


def test_block_is_optional_with_null_default() -> None:
    field = PredictionSnapshot.model_fields["magic_numbers"]
    assert (field.is_required(), field.default) == (False, None)


def test_only_one_top_level_key_is_added(snapshot: PredictionSnapshot) -> None:
    previous = set(PredictionSnapshot.model_fields) - {"magic_numbers"}
    assert set(snapshot.model_dump(mode="json")) - previous == {"magic_numbers"}


def test_block_round_trips_through_json(snapshot: PredictionSnapshot) -> None:
    assert snapshot.magic_numbers is not None
    payload = snapshot.model_dump(mode="json")["magic_numbers"]
    assert MagicNumbersInfo.model_validate(payload) == snapshot.magic_numbers


def test_block_values_are_integers_or_null(snapshot: PredictionSnapshot) -> None:
    payload = snapshot.model_dump(mode="json")["magic_numbers"]["cuts"]
    values = [cut[key] for cut in payload.values() for key in ("p50", "p80", "p95", "min_points_observed")]
    assert all(value is None or isinstance(value, int) for value in values)
