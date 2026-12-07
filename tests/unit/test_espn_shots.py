"""Parser de SHOT/SOG da ESPN (card #93). Payloads SINTÉTICOS no formato do `summary`, sem rede."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.espn_shots import (
    ESPN_ALIASES,
    Collector,
    collect_season,
    parse_season_events,
    parse_team_shots,
    resolve_club,
)


def _statistic(name: str, value: str) -> dict[str, str]:
    return {"name": name, "displayValue": value}


def _athlete(shots: int | None, on_target: int | None) -> dict[str, Any]:
    stats = []
    if shots is not None:
        stats.append({"abbreviation": "SHOT", "value": shots})
    if on_target is not None:
        stats.append({"abbreviation": "SOG", "value": on_target})
    return {"stats": stats}


def _summary(home_stats: list[dict[str, str]], home_roster: list[dict[str, Any]] | None) -> dict[str, Any]:
    rosters = [{"homeAway": "away", "roster": [_athlete(4, 2), _athlete(1, 0)]}]
    if home_roster is not None:
        rosters.append({"homeAway": "home", "roster": home_roster})
    return {
        "boxscore": {
            "teams": [
                {"homeAway": "home", "team": {"displayName": "Synthetic Home"}, "statistics": home_stats},
                {
                    "homeAway": "away",
                    "team": {"displayName": "Clube Sem Cadastro"},
                    "statistics": [_statistic("totalShots", "5"), _statistic("shotsOnTarget", "2")],
                },
            ]
        },
        "rosters": rosters,
    }


def _row(summary: dict[str, Any], side: str, registry: ClubRegistry | None = None) -> Any:
    return next(row for row in parse_team_shots(summary, "1", registry) if row.side == side)


def test_team_statistics_are_read_as_integers() -> None:
    summary = _summary([_statistic("totalShots", "10"), _statistic("shotsOnTarget", "3")], [_athlete(6, 2)])
    row = _row(summary, "home")
    assert (row.team_shots, row.team_shots_on_target) == (10, 3)


def test_missing_team_statistic_is_null_never_zero() -> None:
    row = _row(_summary([_statistic("totalShots", "10")], [_athlete(6, 2)]), "home")
    assert row.team_shots_on_target is None


def test_non_numeric_value_is_null() -> None:
    row = _row(_summary([_statistic("totalShots", "--"), _statistic("shotsOnTarget", "")], None), "home")
    assert (row.team_shots, row.team_shots_on_target) == (None, None)


def test_athlete_sum_adds_every_athlete() -> None:
    row = _row(_summary([], [_athlete(6, 2), _athlete(3, 1), _athlete(None, None)]), "home")
    assert (row.athlete_shots, row.athlete_shots_on_target) == (9, 3)


def test_team_without_roster_has_null_athlete_sum() -> None:
    row = _row(_summary([_statistic("totalShots", "10")], None), "home")
    assert (row.athlete_shots, row.athlete_shots_on_target) == (None, None)


def test_roster_without_shot_stats_has_null_athlete_sum() -> None:
    row = _row(_summary([], [_athlete(None, None)]), "home")
    assert row.athlete_shots is None


def test_team_zero_contradicted_by_athletes_becomes_null() -> None:
    summary = _summary([_statistic("totalShots", "0"), _statistic("shotsOnTarget", "0")], [_athlete(6, 2)])
    row = _row(summary, "home")
    assert (row.team_shots, row.team_shots_on_target, row.team_zero_contradicted) == (None, None, True)


def test_team_zero_confirmed_by_athletes_stays_zero() -> None:
    summary = _summary([_statistic("totalShots", "0"), _statistic("shotsOnTarget", "0")], [_athlete(0, 0)])
    row = _row(summary, "home")
    assert (row.team_shots, row.team_shots_on_target, row.team_zero_contradicted) == (0, 0, False)


def test_summary_without_boxscore_gives_no_rows() -> None:
    assert parse_team_shots({"rosters": []}, "1", None) == []


def test_known_name_resolves_to_club_id(synthetic_registry: ClubRegistry) -> None:
    name = synthetic_registry.display_name(next(iter(synthetic_registry.clubs)))
    summary = _summary([], None)
    summary["boxscore"]["teams"][0]["team"]["displayName"] = name
    assert _row(summary, "home", synthetic_registry).club_id == next(iter(synthetic_registry.clubs))


def test_unknown_name_stays_unmapped(synthetic_registry: ClubRegistry) -> None:
    assert _row(_summary([], None), "away", synthetic_registry).club_id is None


def _scoreboard() -> dict[str, Any]:
    def event(event_id: str, status: str) -> dict[str, Any]:
        return {
            "id": event_id,
            "date": "2099-05-01T19:00Z",
            "status": {"type": {"name": status}},
            "competitions": [
                {
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "Synthetic Home"}},
                        {"homeAway": "away", "team": {"displayName": "Clube Sem Cadastro"}},
                    ]
                }
            ],
        }

    return {"events": [event("10", "STATUS_FULL_TIME"), event("11", "STATUS_SCHEDULED")]}


def test_season_events_keep_status_and_names() -> None:
    events = parse_season_events(_scoreboard())
    assert [(event.event_id, event.finished, event.home_name) for event in events] == [
        ("10", True, "Synthetic Home"),
        ("11", False, "Synthetic Home"),
    ]


class FakeFetch:
    def __init__(self, responses: dict[str, tuple[int, bytes]]) -> None:
        self.responses = responses
        self.urls: list[str] = []

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.urls.append(url)
        return next(response for key, response in self.responses.items() if key in url)


def _collector(tmp_path: Path, fetch: FakeFetch) -> Collector:
    return Collector(tmp_path / "raw", fetch=fetch, sleep=lambda _seconds: None)


def test_only_finished_matches_are_requested(tmp_path: Path) -> None:
    summary = json.dumps(_summary([_statistic("totalShots", "1")], None)).encode()
    fetch = FakeFetch({"scoreboard": (200, json.dumps(_scoreboard()).encode()), "summary": (200, summary)})
    collect_season(_collector(tmp_path, fetch), 2099, None)
    assert [url for url in fetch.urls if "summary" in url] == [
        "https://site.api.espn.com/apis/site/v2/sports/soccer/bra.1/summary?event=10"
    ]


def test_refusal_is_not_retried(tmp_path: Path) -> None:
    fetch = FakeFetch({"scoreboard": (403, b"")})
    collect_season(_collector(tmp_path, fetch), 2099, None)
    assert len(fetch.urls) == 1


def test_transient_failure_is_retried_once(tmp_path: Path) -> None:
    fetch = FakeFetch({"scoreboard": (503, b"")})
    collect_season(_collector(tmp_path, fetch), 2099, None)
    assert len(fetch.urls) == 2


def test_raw_payload_is_cached_with_its_hash(tmp_path: Path) -> None:
    fetch = FakeFetch({"scoreboard": (200, json.dumps({"events": []}).encode())})
    collector = _collector(tmp_path, fetch)
    collect_season(collector, 2099, None)
    collect_season(collector, 2099, None)
    assert len(fetch.urls) == 1 and collector.captures[0].raw_sha256 == collector.captures[1].raw_sha256


@pytest.mark.parametrize(("espn_name", "club_id"), sorted(ESPN_ALIASES.items()))
def test_espn_alias_resolves_with_the_real_registry(real_registry: ClubRegistry, espn_name: str, club_id: str) -> None:
    assert resolve_club(real_registry, espn_name) == club_id


@pytest.mark.parametrize("club_id", sorted(set(ESPN_ALIASES.values())))
def test_espn_alias_targets_exist_in_the_registry(real_registry: ClubRegistry, club_id: str) -> None:
    assert club_id in real_registry.clubs


def test_espn_alias_without_club_in_registry_stays_unmapped(synthetic_registry: ClubRegistry) -> None:
    assert resolve_club(synthetic_registry, "América Mineiro") is None


def _with_goals(summary: dict[str, Any], home_score: str | None) -> dict[str, Any]:
    competitor = {"homeAway": "home"} if home_score is None else {"homeAway": "home", "score": home_score}
    summary["header"] = {"competitions": [{"competitors": [competitor, {"homeAway": "away", "score": "0"}]}]}
    return summary


def test_score_comes_from_the_header() -> None:
    assert _row(_with_goals(_summary([], None), "2"), "home").score == 2


def test_missing_score_is_null_never_zero() -> None:
    assert _row(_with_goals(_summary([], None), None), "home").score is None


def test_athlete_goals_and_own_goals_are_summed() -> None:
    roster = [
        {"stats": [{"abbreviation": "G", "value": 1}, {"abbreviation": "OG", "value": 0}]},
        {"stats": [{"abbreviation": "G", "value": 1}, {"abbreviation": "OG", "value": 1}]},
    ]
    row = _row(_summary([], roster), "home")
    assert (row.athlete_goals, row.athlete_own_goals) == (2, 1)


def test_athletico_name_from_the_summary_resolves(real_registry: ClubRegistry) -> None:
    """O `summary` escreve "Athletico Paranaense"; o scoreboard, "Athletico-PR" (H004b, C2)."""
    assert resolve_club(real_registry, "Athletico Paranaense") == "athletico-pr"
