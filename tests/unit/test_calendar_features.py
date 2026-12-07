"""Features de calendário de copas (card #83, H006). Jogos SINTÉTICOS, sem placar."""

from __future__ import annotations

from dataclasses import fields
from datetime import UTC, datetime

import pytest

from brasileirao.prediction.calendar_features import CalendarIndex, ClubFixture


def _at(day: int, hour: int = 22) -> datetime:
    return datetime(2099, 5, day, hour, 0, tzinfo=UTC)


LEAGUE = _at(10, 19)
FIXTURES = [
    ClubFixture("c01", _at(3), "serie_a"),
    ClubFixture("c01", _at(7), "libertadores", knockout=False),
    ClubFixture("c01", _at(13), "copa_do_brasil", knockout=True),
    ClubFixture("c01", _at(17), "serie_a"),
    ClubFixture("c02", _at(1), "serie_a"),
]


def _features(club: str = "c01", fixtures: list[ClubFixture] = FIXTURES) -> object:
    return CalendarIndex(fixtures).features(club, LEAGUE)


def test_fixture_has_no_score_field() -> None:
    assert {field.name for field in fields(ClubFixture)} == {"club_id", "kickoff_utc", "competition", "knockout"}


def test_days_since_last_match_counts_brasilia_days() -> None:
    assert _features().days_since_last_match == 3


def test_days_since_last_cup_match() -> None:
    assert _features().days_since_last_cup_match == 3


def test_days_to_next_cup_match() -> None:
    assert _features().days_to_next_cup_match == 3


def test_pre_knockout_window_when_next_cup_match_is_knockout_within_3_days() -> None:
    assert _features().is_pre_knockout_window is True


def test_group_stage_next_match_is_not_pre_knockout() -> None:
    fixtures = [ClubFixture("c01", _at(12), "libertadores", knockout=False)]
    assert CalendarIndex(fixtures).features("c01", LEAGUE).is_pre_knockout_window is False


def test_next_cup_match_beyond_window_is_outside() -> None:
    fixtures = [ClubFixture("c01", _at(20), "copa_do_brasil", knockout=True)]
    features = CalendarIndex(fixtures).features("c01", LEAGUE)
    assert (features.is_pre_knockout_window, features.in_cup_window) == (False, False)


def test_cup_window_counts_last_cup_match_too() -> None:
    fixtures = [ClubFixture("c01", _at(8), "sudamericana", knockout=True)]
    assert CalendarIndex(fixtures).features("c01", LEAGUE).in_cup_window is True


def test_club_without_matches_has_null_features_never_zero() -> None:
    features = _features("c99")
    assert (features.days_since_last_match, features.days_to_next_cup_match) == (None, None)


def test_future_league_match_never_changes_rest_days() -> None:
    without_future = [fixture for fixture in FIXTURES if fixture.kickoff_utc <= LEAGUE]
    assert _features(fixtures=without_future).days_since_last_match == _features().days_since_last_match


def test_the_match_itself_is_not_its_own_last_match() -> None:
    fixtures = [*FIXTURES, ClubFixture("c01", LEAGUE, "serie_a")]
    assert _features(fixtures=fixtures).days_since_last_match == 3


def test_night_kickoff_counts_by_brasilia_date() -> None:
    fixtures = [ClubFixture("c01", datetime(2099, 5, 8, 0, 30, tzinfo=UTC), "libertadores")]
    assert CalendarIndex(fixtures).features("c01", LEAGUE).days_since_last_cup_match == 3


def test_naive_kickoff_is_refused() -> None:
    with pytest.raises(ValueError):
        ClubFixture("c01", datetime(2099, 5, 1), "serie_a")
