"""Coletor de SHOT/SOG da ESPN para a Premier League e a LaLiga. Payloads e tabelas SINTÉTICOS (synthetic), sem rede."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry, load_club_registry
from brasileirao.data_pipeline.espn_shots import (
    LEAGUE_ESPN_ALIASES,
    Capture,
    Collector,
    EspnEvent,
    TeamShots,
    collect_season,
    raw_dir_for,
    resolve_club,
    write_season_tables,
)
from brasileirao.data_pipeline.team_shots import calendar_years, load_espn_team_shots, load_team_shot_data

SYNTHETIC_HOME, SYNTHETIC_AWAY = "synthetic-home", "synthetic-away"


class FakeFetch:
    def __init__(self, responses: dict[str, tuple[int, bytes]]) -> None:
        self.responses = responses
        self.urls: list[str] = []

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.urls.append(url)
        return next(response for key, response in self.responses.items() if key in url)


def _synthetic_scoreboard() -> dict[str, Any]:
    competitors = [
        {"homeAway": "home", "team": {"displayName": "Synthetic Home"}},
        {"homeAway": "away", "team": {"displayName": "Synthetic Away"}},
    ]
    return {
        "events": [
            {
                "id": "90",
                "date": "2099-01-01T20:00Z",
                "status": {"type": {"name": "STATUS_FULL_TIME"}},
                "competitions": [{"competitors": competitors}],
            }
        ]
    }


def _synthetic_summary() -> dict[str, Any]:
    roster = [{"stats": [{"abbreviation": "SHOT", "value": 5}, {"abbreviation": "SOG", "value": 2}]}]
    return {
        "boxscore": {
            "teams": [
                {"homeAway": "home", "team": {"displayName": "Synthetic Home"}, "statistics": []},
                {"homeAway": "away", "team": {"displayName": "Synthetic Away"}, "statistics": []},
            ]
        },
        "rosters": [{"homeAway": "home", "roster": roster}, {"homeAway": "away", "roster": roster}],
    }


def _collect(tmp_path: Path, league: str) -> FakeFetch:
    fetch = FakeFetch(
        {
            "scoreboard": (200, json.dumps(_synthetic_scoreboard()).encode()),
            "summary": (200, json.dumps(_synthetic_summary()).encode()),
        }
    )
    collector = Collector(tmp_path / "raw", fetch=fetch, sleep=lambda _seconds: None)
    collect_season(collector, 2099, None, league=league)
    return fetch


@pytest.mark.parametrize("league", ["eng.1", "esp.1"])
def test_collector_requests_the_league_scoreboard_and_summary(tmp_path: Path, league: str) -> None:
    assert _collect(tmp_path, league).urls == [
        f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard?dates=2099&limit=500",
        f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/summary?event=90",
    ]


def test_serie_a_raw_dir_is_unchanged() -> None:
    assert raw_dir_for() == PATHS.raw / "espn_shots"


def test_each_league_has_its_own_raw_dir() -> None:
    assert len({raw_dir_for(), raw_dir_for("eng.1"), raw_dir_for("esp.1")}) == 3


def test_european_season_reads_two_calendar_years() -> None:
    assert calendar_years([2025], "eng.1") == [2025, 2026]


def test_serie_a_season_reads_one_calendar_year() -> None:
    assert calendar_years([2025]) == [2025]


@pytest.fixture(scope="module")
def la_liga_registry() -> ClubRegistry:
    return load_club_registry(PATHS.reference / "clubs_la_liga.csv")


@pytest.mark.parametrize(("espn_name", "club_id"), sorted(LEAGUE_ESPN_ALIASES["esp.1"].items()))
def test_la_liga_alias_resolves_with_the_real_registry(
    la_liga_registry: ClubRegistry, espn_name: str, club_id: str
) -> None:
    assert resolve_club(la_liga_registry, espn_name, "esp.1") == club_id


def test_serie_a_alias_does_not_apply_to_la_liga(la_liga_registry: ClubRegistry) -> None:
    assert resolve_club(la_liga_registry, "América Mineiro", "esp.1") is None


def test_la_liga_alias_does_not_apply_to_serie_a(real_registry: ClubRegistry) -> None:
    assert resolve_club(real_registry, "Celta Vigo") is None


def _write_synthetic_tables(root: Path, kickoff_utc: str) -> None:
    def side(name: str, club_id: str, side_name: str) -> TeamShots:
        return TeamShots("90", side_name, name, club_id, 9, 4, 10, 4)

    write_season_tables(
        root,
        2099,
        [EspnEvent("90", kickoff_utc, "STATUS_FULL_TIME", "Synthetic Home", "Synthetic Away")],
        [side("Synthetic Home", SYNTHETIC_HOME, "home"), side("Synthetic Away", SYNTHETIC_AWAY, "away")],
        [Capture("synthetic-url", "2099-01-02T00:00:00Z", 200, "0" * 64, None)],
    )


def test_kickoff_date_uses_the_league_timezone(tmp_path: Path) -> None:
    _write_synthetic_tables(tmp_path, "2099-01-01T23:30Z")
    espn = load_espn_team_shots(tmp_path, [2099], None, "esp.1", "Europe/Madrid")
    assert espn["kickoff_date"].iloc[0] == pd.Timestamp("2099-01-02")


def _synthetic_league_matches() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "match_id": ["synthetic-2098-match"],
            "season": [2098],
            "home_id": [SYNTHETIC_HOME],
            "away_id": [SYNTHETIC_AWAY],
            "match_date": [pd.Timestamp("2099-01-01")],
            "status": ["finished"],
        }
    )


def test_written_tables_link_to_the_league_season_across_the_year(tmp_path: Path) -> None:
    _write_synthetic_tables(tmp_path, "2099-01-01T20:00Z")
    data = load_team_shot_data(_synthetic_league_matches(), None, tmp_path, "eng.1", "Europe/London")
    assert data.linked[["sog_home", "sog_away"]].iloc[0].tolist() == [4.0, 4.0]


def test_source_entry_names_the_league_summary(tmp_path: Path) -> None:
    _write_synthetic_tables(tmp_path, "2099-01-01T20:00Z")
    data = load_team_shot_data(_synthetic_league_matches(), None, tmp_path, "eng.1", "Europe/London")
    assert data.source_entry([2098])["url"] == "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary"
