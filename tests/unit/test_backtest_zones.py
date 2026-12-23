"""Zonas e desempate da própria competição no backtest de temporada (ADR-0023, R3). Dados sintéticos (synthetic)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from brasileirao.competition_rules.season_rules import load_season_rules
from brasileirao.config import RatingParams
from brasileirao.leagues.rules import load_league_rules
from brasileirao.leagues.simulator import LeagueSimulator
from brasileirao.simulation.engine import SeasonSimulator
from brasileirao.validation import backtest
from brasileirao.validation.backtest import SeasonCheckpoint, _score_checkpoint, actual_final_order
from tests.fixtures.synthetic import synthetic_history

SERIE_A = load_season_rules(2026)
LA_LIGA = load_league_rules("la-liga", 2026).league_rules()
PREMIER_LEAGUE = load_league_rules("premier-league", 2026).league_rules()
CHECKPOINT = SeasonCheckpoint(2030, 10, date(2030, 6, 1))
CLUBS = [f"syn-{index:02d}" for index in range(20)]


@dataclass(frozen=True)
class FakeResult:
    """Resultado sintético: cada simulação termina na ordem da lista (posição 0 = 1º)."""

    club_ids: tuple[str, ...]
    positions: np.ndarray
    points: np.ndarray


def _fake_result() -> FakeResult:
    positions = np.tile(np.arange(20), (10, 1))
    return FakeResult(tuple(CLUBS), positions, np.tile(np.arange(60, 40, -1), (10, 1)))


def _score(relegation_count: int, actual_order: list[str]) -> float:
    actual_points = {club: 60 - index for index, club in enumerate(CLUBS)}
    record = _score_checkpoint(
        CHECKPOINT, False, _fake_result(), actual_order, actual_points, relegation_count=relegation_count
    )
    return float(record["relegation_brier"])


SWAPPED = [*CLUBS[:16], CLUBS[19], CLUBS[17], CLUBS[18], CLUBS[16]]


def test_league_rules_relegate_three() -> None:
    assert (LA_LIGA.relegation_count, PREMIER_LEAGUE.relegation_count, SERIE_A.relegation_count) == (3, 3, 4)


def test_perfect_forecast_has_zero_relegation_brier() -> None:
    assert _score(3, CLUBS) == 0.0


def test_three_relegated_counts_the_17th_as_safe() -> None:
    """Simulação certa da ordem 1…20; no real, o 17º e o 20º trocaram: com 3 rebaixados, 2 clubes erram (2/20)."""
    assert _score(3, SWAPPED) == pytest.approx(0.1)


def test_four_relegated_does_not_see_the_swap() -> None:
    assert _score(4, SWAPPED) == 0.0


def _season(results: list[tuple[str, str, int, int]]) -> pd.DataFrame:
    """Temporada sintética (synthetic) só com jogos encerrados."""
    return pd.DataFrame(
        [
            {"home_id": home, "away_id": away, "home_goals": home_goals, "away_goals": away_goals, "status": "finished"}
            for home, away, home_goals, away_goals in results
        ]
    )


# Três clubes com 6 pontos e 2 vitórias: A (saldo −4), B (+6) e C (−2); cada um venceu os dois jogos contra um rival.
TIED_SEASON = _season(
    [
        ("A", "B", 1, 0),
        ("B", "A", 0, 1),
        ("C", "A", 3, 0),
        ("A", "C", 0, 3),
        ("B", "C", 4, 0),
        ("C", "B", 0, 4),
    ]
)


def test_serie_a_order_breaks_the_tie_by_goal_difference() -> None:
    assert actual_final_order(TIED_SEASON, replace(SERIE_A, n_clubs=3)) == ["B", "C", "A"]


def test_three_way_league_tie_goes_to_head_to_head_goal_difference() -> None:
    """LaLiga: mini-tabela de três (6, 6, 6 pontos entre eles), depois o saldo entre eles."""
    order = actual_final_order(TIED_SEASON, replace(LA_LIGA, n_clubs=3))
    assert order == ["B", "C", "A"]


def test_league_head_to_head_decides_two_tied_clubs() -> None:
    two = _season([("A", "B", 1, 0), ("B", "A", 1, 1), ("A", "C", 0, 1), ("C", "B", 0, 5)])
    # A: 4 pts (1 V, 1 E, 1 D), saldo 0; B: 4 pts (1 V, 1 E, 1 D), saldo +4. LaLiga: confronto direto (A 4 × 1 B).
    assert actual_final_order(two, replace(LA_LIGA, n_clubs=3))[:2] == ["A", "B"]


def test_serie_a_keeps_goal_difference_for_two_tied_clubs() -> None:
    two = _season([("A", "B", 1, 0), ("B", "A", 1, 1), ("A", "C", 0, 1), ("C", "B", 0, 5)])
    assert actual_final_order(two, replace(SERIE_A, n_clubs=3))[:2] == ["B", "A"]


@pytest.fixture(scope="module")
def synthetic_inputs() -> tuple[pd.DataFrame, RatingParams]:
    return synthetic_history(), RatingParams()


def test_backtest_uses_the_league_simulator_for_league_rules(
    synthetic_inputs: tuple[pd.DataFrame, RatingParams], monkeypatch: pytest.MonkeyPatch
) -> None:
    used: list[type] = []
    original = backtest._simulator

    def spy(*args: object) -> SeasonSimulator:
        simulator = original(*args)  # type: ignore[arg-type]
        used.append(type(simulator))
        return simulator

    monkeypatch.setattr(backtest, "_simulator", spy)
    matches, params = synthetic_inputs
    backtest.season_simulation_backtest(
        matches, params, replace(LA_LIGA, season=2031), [2031], [10], "elo_attack_defense", n_simulations=20
    )
    assert set(used) == {LeagueSimulator}


def test_backtest_keeps_the_serie_a_simulator_for_serie_a_rules(
    synthetic_inputs: tuple[pd.DataFrame, RatingParams], monkeypatch: pytest.MonkeyPatch
) -> None:
    used: list[type] = []
    original = backtest._simulator

    def spy(*args: object) -> SeasonSimulator:
        simulator = original(*args)  # type: ignore[arg-type]
        used.append(type(simulator))
        return simulator

    monkeypatch.setattr(backtest, "_simulator", spy)
    matches, params = synthetic_inputs
    backtest.season_simulation_backtest(
        matches, params, replace(SERIE_A, season=2031), [2031], [10], "elo_attack_defense", n_simulations=20
    )
    assert set(used) == {SeasonSimulator}


def test_serie_a_numbers_do_not_change(synthetic_inputs: tuple[pd.DataFrame, RatingParams]) -> None:
    """Série A: mesmo motor, mesma ordem e 4 rebaixados, igual ao cálculo explícito dos 4 últimos."""
    matches, params = synthetic_inputs
    rules = replace(SERIE_A, season=2031)
    prepared = backtest.prepare_checkpoints(matches, params, rules, [2031], [10], "elo_attack_defense")
    item = prepared[0]
    simulator = SeasonSimulator(
        item.season_matches, item.checkpoint.reference_date, item.state, item.models[(False, False)], params, rules
    )
    result = simulator.run(200, 7, True)
    record = backtest.score_simulation_variants(prepared, params, [backtest.SimulationVariant("v", True)], 200, 7)[0]
    club_ids = list(result.club_ids)
    actual = np.array([item.actual_order.index(club) for club in club_ids])
    n_clubs = len(club_ids)
    probability = (result.positions >= n_clubs - 4).mean(axis=0)
    expected = float(np.mean((probability - (actual >= n_clubs - 4)) ** 2))
    assert record["relegation_brier"] == pytest.approx(expected, abs=1e-15)


def test_zones_backtest_refuses_an_uncertainty_other_than_the_frozen_one() -> None:
    from brasileirao.leagues.validation import zones_backtest  # noqa: PLC0415
    from brasileirao.pipeline import load_model_config  # noqa: PLC0415

    rules = load_league_rules("la-liga", 2026)
    config = load_model_config()
    report = {"chosen_uncertainty": "x", "model_config": {"simulation_uncertainty": {"strength_sd": 99.0}}}
    with pytest.raises(ValueError, match="incerteza"):
        zones_backtest(pd.DataFrame({"season": []}), rules, config, report)
