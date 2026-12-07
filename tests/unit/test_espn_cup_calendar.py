"""Calendário de copas da ESPN (card #83, H006). Payloads SINTÉTICOS no formato do scoreboard, sem rede."""

from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest

from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.espn_cup_calendar import (
    CupAppearance,
    collect_cups,
    is_knockout,
    parse_cup_events,
    parse_league_events,
)
from brasileirao.data_pipeline.espn_shots import Collector, resolve_club


def _event(event_id: str, phase: str, status: str = "STATUS_FULL_TIME", home: str = "Sintético 01") -> dict[str, Any]:
    return {
        "id": event_id,
        "date": "2099-05-06T22:30Z",
        "season": {"year": 2099, "slug": phase},
        "status": {"type": {"name": status}},
        "competitions": [
            {
                "timeValid": True,
                "notes": [{"text": "2nd Leg - Sintético 01 win 3-1 on aggregate"}],
                "competitors": [
                    {"homeAway": "home", "score": "3", "winner": True, "team": {"id": "1", "displayName": home}},
                    {"homeAway": "away", "score": "1", "winner": False, "team": {"id": "2", "displayName": "Clube X"}},
                ],
            }
        ],
    }


def _payload(*events: dict[str, Any]) -> dict[str, Any]:
    return {"events": list(events)}


@pytest.mark.parametrize(
    ("phase", "expected"),
    [("group-stage", False), ("round-of-16", True), ("first-round", True), ("finals", True), ("", False)],
)
def test_knockout_is_every_phase_but_groups(phase: str, expected: bool) -> None:
    assert is_knockout(phase) is expected


def test_one_row_per_club_and_match(synthetic_registry: ClubRegistry) -> None:
    assert len(parse_cup_events(_payload(_event("1", "finals")), "copa_do_brasil", synthetic_registry)) == 2


def test_parser_never_keeps_score_winner_or_notes() -> None:
    assert {field.name for field in fields(CupAppearance)} & {"score", "winner", "notes", "series"} == set()


def test_rows_carry_no_score_value(synthetic_registry: ClubRegistry) -> None:
    rows = parse_cup_events(_payload(_event("1", "finals")), "copa_do_brasil", synthetic_registry)
    assert "aggregate" not in json.dumps([vars(row) for row in rows])


def test_known_club_is_mapped_and_unknown_stays_null(synthetic_registry: ClubRegistry) -> None:
    rows = parse_cup_events(_payload(_event("1", "finals")), "libertadores", synthetic_registry)
    assert [row.club_id for row in rows] == ["sintetico-01", None]


@pytest.mark.parametrize("status", ["STATUS_POSTPONED", "STATUS_CANCELED"])
def test_postponed_or_canceled_match_is_dropped(status: str, synthetic_registry: ClubRegistry) -> None:
    assert parse_cup_events(_payload(_event("1", "finals", status)), "libertadores", synthetic_registry) == []


def test_phase_comes_from_the_season_slug(synthetic_registry: ClubRegistry) -> None:
    row = parse_cup_events(_payload(_event("1", "group-stage")), "libertadores", synthetic_registry)[0]
    assert (row.phase, row.knockout) == ("group-stage", False)


def test_league_score_only_for_finished_matches(synthetic_registry: ClubRegistry) -> None:
    rows = parse_league_events(_payload(_event("1", "", "STATUS_SECOND_HALF")), synthetic_registry)
    assert (rows[0].home_score, rows[0].away_score) == (None, None)


def test_league_score_of_finished_match(synthetic_registry: ClubRegistry) -> None:
    rows = parse_league_events(_payload(_event("1", "")), synthetic_registry)
    assert (rows[0].home_score, rows[0].away_score) == (3, 1)


class _Fetch:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.urls: list[str] = []

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.urls.append(url)
        return 200, json.dumps(self.payload).encode()


def test_collect_requests_each_cup_once_per_year(tmp_path: Path, synthetic_registry: ClubRegistry) -> None:
    fetch = _Fetch(_payload(_event("1", "finals")))
    collect_cups(Collector(tmp_path, fetch=fetch, sleep=lambda _s: None), [2099], synthetic_registry)
    assert len(fetch.urls) == 3


def test_collect_deduplicates_event_and_club(tmp_path: Path, synthetic_registry: ClubRegistry) -> None:
    fetch = _Fetch(_payload(_event("1", "finals"), _event("1", "finals")))
    rows = collect_cups(Collector(tmp_path, fetch=fetch, sleep=lambda _s: None), [2099], synthetic_registry)
    assert len(rows) == 2


@pytest.mark.parametrize(
    ("espn_name", "club_id"),
    [("América (MG)", "america-mg"), ("Gremio Barueri", "gremio-barueri"), ("Guarani SP", "guarani")],
)
def test_h006_aliases_resolve_with_the_real_registry(real_registry: ClubRegistry, espn_name: str, club_id: str) -> None:
    assert resolve_club(real_registry, espn_name) == club_id
