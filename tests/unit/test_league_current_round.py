"""Rodada atual das ligas (`current-round.json`). Dados SINTÉTICOS (fixtures de test_leagues.py)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from brasileirao.leagues.current_round import build_current_round
from brasileirao.leagues.gate import check_artifact, check_current_round
from brasileirao.leagues.schema import CompetitionHistory, LeagueCurrentRound, LeagueForecast
from tests.unit.test_leagues import TODAY, _site, history_inputs  # noqa: F401

Inputs = tuple[LeagueForecast, CompetitionHistory, pd.DataFrame]


def _now(forecast: LeagueForecast) -> datetime:
    return datetime.combine(date.fromisoformat(forecast.reference_date), datetime.min.time(), tzinfo=UTC) + timedelta(
        hours=12
    )


def _build(inputs: Inputs, history: bool = True, now: datetime | None = None) -> LeagueCurrentRound:
    forecast, competition_history, matches = inputs
    return build_current_round(matches, forecast, competition_history if history else None, now or _now(forecast))


def _next_round_day(inputs: Inputs) -> datetime:
    forecast, _, _ = inputs
    first = min(match.match_date for match in forecast.remaining if match.round)
    return datetime.fromisoformat(f"{first}T15:00:00+00:00")


def test_last_round_is_finished_before_the_next_one_starts(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs).round
    assert info is not None and info.state == "finished" and info.round_number == 30


def test_round_is_in_progress_on_its_first_day(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs, now=_next_round_day(history_inputs)).round
    assert info is not None and (info.state, info.round_number) == ("in_progress", 31)


def test_finished_matches_carry_scores_and_pending_ones_probabilities(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs).round
    assert info is not None
    assert all(match.home_goals is not None and match.p_home is None for match in info.matches)


def test_pending_matches_carry_probabilities_and_no_score(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs, now=_next_round_day(history_inputs)).round
    assert info is not None
    assert all(match.home_goals is None and match.p_home is not None for match in info.matches)


def test_pending_matches_never_show_zero_zero(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs, now=_next_round_day(history_inputs)).round
    assert info is not None
    assert not [match for match in info.matches if match.status != "finished" and match.home_goals == 0]


def test_baseline_is_a_history_point_before_the_round_starts(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs).round
    assert info is not None and info.baseline is not None
    assert info.baseline.reference_date < info.starts_on


def test_baseline_is_absent_without_history(history_inputs: Inputs) -> None:  # noqa: F811
    info = _build(history_inputs, history=False).round
    assert info is not None and info.baseline is None


def test_future_results_after_the_edition_are_not_exposed(history_inputs: Inputs) -> None:  # noqa: F811
    forecast, history, matches = history_inputs
    altered = matches.copy()
    late = (altered["season"] == forecast.season) & (
        altered["match_date"].dt.date > date.fromisoformat(forecast.reference_date)
    )
    altered.loc[late, ["status", "home_goals", "away_goals"]] = ["finished", 5, 5]
    current = build_current_round(altered, forecast, history, _now(forecast))
    assert current == _build(history_inputs)


def test_a_stale_pending_match_stops_holding_the_round(history_inputs: Inputs) -> None:  # noqa: F811
    forecast, history, matches = history_inputs
    far = _now(forecast) + timedelta(days=30)
    current = build_current_round(matches, forecast, history, far)
    assert current.round is not None and current.round.state == "finished"


def test_gate_accepts_the_generated_file(history_inputs: Inputs) -> None:  # noqa: F811
    forecast, _, _ = history_inputs
    for now in (_now(forecast), _next_round_day(history_inputs)):
        assert check_current_round(_build(history_inputs, now=now), forecast, forecast.competition) == []


def test_gate_rejects_score_on_unfinished_match(history_inputs: Inputs) -> None:  # noqa: F811
    forecast, _, _ = history_inputs
    current = _build(history_inputs, now=_next_round_day(history_inputs))
    assert current.round is not None
    pending = next(match for match in current.round.matches if match.status != "finished")
    pending.home_goals, pending.away_goals = 0, 0
    assert any("placar e status" in item for item in check_current_round(current, forecast, forecast.competition))


def test_gate_rejects_another_data_version(history_inputs: Inputs) -> None:  # noqa: F811
    forecast, _, _ = history_inputs
    current = _build(history_inputs).model_copy(update={"data_version": "outra"})
    assert any(
        "diferentes do forecast" in item for item in check_current_round(current, forecast, forecast.competition)
    )


def test_artifact_with_current_round_passes_the_gate(history_inputs: Inputs, tmp_path: Path) -> None:  # noqa: F811
    forecast, history, _ = history_inputs
    site = _site(tmp_path, forecast, history)
    (site / "data" / "current-round.json").write_text(_build(history_inputs).model_dump_json(), encoding="utf-8")
    assert check_artifact(site, None, TODAY, forecast.competition) == []


def test_artifact_with_unreadable_current_round_is_rejected(history_inputs: Inputs, tmp_path: Path) -> None:  # noqa: F811
    forecast, history, _ = history_inputs
    site = _site(tmp_path, forecast, history)
    (site / "data" / "current-round.json").write_text("{}", encoding="utf-8")
    assert any(
        "current-round.json fora do esquema" in item for item in check_artifact(site, None, TODAY, forecast.competition)
    )
