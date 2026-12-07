"""Coletor pré-fechamento da ESPN (card #96). Payloads SINTÉTICOS no formato do scoreboard/summary, sem rede."""

from __future__ import annotations

import json
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.espn_prefechamento import (
    CalendarMatch,
    CaptureSession,
    PrefechamentoCapture,
    availability_status,
    capture_round,
    parse_american_odds,
    scoreboard_dates,
    write_capture,
)

KICKOFF = datetime(2099, 5, 3, 0, 30, tzinfo=UTC)
KICKOFF_TEXT = "2099-05-03T00:30Z"
HOME, AWAY = "Sintético 01", "Sintético 02"
MATCH = CalendarMatch(2099, "sintetico-01", "sintetico-02", KICKOFF)


def _event(event_id: str, status: str = "STATUS_SCHEDULED", date: str = KICKOFF_TEXT, **options: Any) -> dict[str, Any]:
    competition: dict[str, Any] = {
        "competitors": [
            {"homeAway": "home", "team": {"displayName": options.get("home", HOME)}},
            {"homeAway": "away", "team": {"displayName": options.get("away", AWAY)}},
        ]
    }
    competition["timeValid"] = options.get("time_valid", True)
    return {"id": event_id, "date": date, "status": {"type": {"name": status}}, "competitions": [competition]}


def _moneyline(home: str | None = "+125", draw: str | None = "+225", away: str | None = "+235") -> dict[str, Any]:
    def side(close: str | None) -> dict[str, Any]:
        return {"open": {"odds": "+130"}, "close": {"odds": close}}

    return {"home": side(home), "draw": side(draw), "away": side(away)}


def _summary(
    pickcenter: list[dict[str, Any]] | None = None, rosters: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    if pickcenter is None:
        pickcenter = [{"provider": {"name": "Synthetic Book"}, "overUnder": 2.5, "moneyline": _moneyline()}]
    return {"pickcenter": pickcenter, "rosters": rosters or []}


def _athlete(athlete_id: str, starter: bool) -> dict[str, Any]:
    return {
        "starter": starter,
        "subbedIn": {"didSub": False},
        "subbedOut": {"didSub": not starter},
        "formationPlace": "1" if starter else "0",
        "position": {"abbreviation": "G"},
        "athlete": {"id": athlete_id, "displayName": "Nome Que Não Entra"},
    }


class FakeFetch:
    """Responde por trecho da URL; `responses[key]` pode ser exceção."""

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.urls: list[str] = []

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.urls.append(url)
        for key, response in self.responses.items():
            if key in url:
                if isinstance(response, Exception):
                    raise response
                if isinstance(response, tuple):
                    return response
                return 200, json.dumps(response).encode()
        return 200, json.dumps({"events": []}).encode()


def _session(fetch: FakeFetch, captured_at: datetime, kind: str = "C2") -> CaptureSession:
    return CaptureSession("cap-1", kind, fetch=fetch, clock=lambda: captured_at, sleep=lambda _seconds: None)


def _capture(
    registry: ClubRegistry,
    responses: dict[str, Any],
    captured_at: datetime = KICKOFF - timedelta(minutes=90),
    kind: str = "C2",
    previous: dict[str, str] | None = None,
) -> PrefechamentoCapture:
    return capture_round(_session(FakeFetch(responses), captured_at, kind), [MATCH], registry, previous)


def _listed(summary: dict[str, Any] | None = None, **event_options: Any) -> dict[str, Any]:
    return {"dates=20990502": {"events": [_event("100", **event_options)]}, "event=100": summary or _summary()}


def test_dates_query_brasilia_day_and_the_next() -> None:
    assert scoreboard_dates([KICKOFF]) == ["20990502", "20990503"]


def test_dates_are_deduplicated_across_matches() -> None:
    assert scoreboard_dates([KICKOFF, KICKOFF + timedelta(hours=2)]) == ["20990502", "20990503"]


def test_calendar_kickoff_without_timezone_is_refused() -> None:
    with pytest.raises(ValueError):
        CalendarMatch(2099, "a", "b", datetime(2099, 5, 3))


def test_event_returned_on_both_days_gives_one_row(synthetic_registry: ClubRegistry) -> None:
    responses = _listed()
    responses["dates=20990503"] = {"events": [_event("100")]}
    assert len(_capture(synthetic_registry, responses).odds_snapshots) == 1


def test_row_is_keyed_by_match_key(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed()).odds_snapshots[0]
    assert row.match_key == "brasileirao_serie_a:2099:sintetico-01:sintetico-02"


def test_capture_before_kickoff_is_pre_close(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed()).odds_snapshots[0]
    assert (row.availability_status, row.usable_as_feature) == ("pre_close", True)


def test_capture_at_kickoff_is_post_kickoff(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed(), captured_at=KICKOFF).odds_snapshots[0]
    assert (row.availability_status, row.usable_as_feature) == ("post_kickoff", False)


def test_capture_after_kickoff_is_post_kickoff(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed(), captured_at=KICKOFF + timedelta(minutes=1)).odds_snapshots[0]
    assert row.availability_status == "post_kickoff"


def test_time_not_valid_is_never_pre_close(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed(time_valid=False)).odds_snapshots[0]
    assert (row.kickoff_confirmed, row.availability_status, row.usable_as_feature) == (False, "post_kickoff", False)


def test_missing_time_valid_is_never_pre_close() -> None:
    assert availability_status(KICKOFF - timedelta(hours=1), KICKOFF_TEXT, None) == "post_kickoff"


def test_minutes_to_kickoff_uses_the_capture_time(synthetic_registry: ClubRegistry) -> None:
    assert _capture(synthetic_registry, _listed()).odds_snapshots[0].minutes_to_kickoff == 90.0


def test_odds_read_before_kickoff_are_line_at_capture(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed()).odds_snapshots[0]
    assert (row.ml_home_line_at_capture, row.ml_draw_line_at_capture, row.ml_away_line_at_capture) == (125, 225, 235)


def test_final_close_only_in_c4_for_finished_match(synthetic_registry: ClubRegistry) -> None:
    after = KICKOFF + timedelta(hours=3)
    finished = _listed(status="STATUS_FULL_TIME")
    c2 = _capture(synthetic_registry, finished, captured_at=after).odds_snapshots[0]
    c4 = _capture(synthetic_registry, finished, captured_at=after, kind="C4").odds_snapshots[0]
    assert (c2.final_close, c4.final_close) == (False, True)


def test_c4_is_never_usable_as_feature(synthetic_registry: ClubRegistry) -> None:
    assert not _capture(synthetic_registry, _listed(), kind="C4").odds_snapshots[0].usable_as_feature


def test_unknown_capture_kind_is_refused() -> None:
    with pytest.raises(ValueError):
        CaptureSession("cap-1", "C9")


def test_empty_pickcenter_gives_null_odds_never_zero(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed(_summary(pickcenter=[]))).odds_snapshots[0]
    assert (row.ml_home_open, row.ml_home_line_at_capture, row.over_under, row.odds_available) == (
        None,
        None,
        None,
        False,
    )


def test_pickcenter_without_moneyline_gives_null_odds(synthetic_registry: ClubRegistry) -> None:
    summary = _summary(pickcenter=[{"provider": {"name": "Synthetic Book"}, "overUnder": 2.5}])
    assert _capture(synthetic_registry, _listed(summary)).odds_snapshots[0].odds_available is False


def test_missing_side_odds_stay_null(synthetic_registry: ClubRegistry) -> None:
    summary = _summary(pickcenter=[{"provider": {"name": "B"}, "moneyline": _moneyline(draw=None)}])
    assert _capture(synthetic_registry, _listed(summary)).odds_snapshots[0].ml_draw_line_at_capture is None


@pytest.mark.parametrize(
    ("text", "expected"), [("+125", 125), ("-160", -160), ("EVEN", 100), ("0", None), ("", None), (None, None)]
)
def test_american_odds_parsing(text: str | None, expected: int | None) -> None:
    assert parse_american_odds(text) == expected


def test_postponed_match_with_new_event_id_keeps_the_match_key(synthetic_registry: ClubRegistry) -> None:
    old = _event("100", status="STATUS_POSTPONED")
    new = _event("200", date="2099-05-03T01:00Z")
    responses = {"dates=20990502": {"events": [old, new]}, "event=200": _summary()}
    row = _capture(synthetic_registry, responses).odds_snapshots[0]
    assert (row.match_key, row.espn_event_id, row.status) == (MATCH.match_key, "200", "listed")


def test_postponed_only_event_is_recorded_but_not_usable(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed(status="STATUS_POSTPONED")).odds_snapshots[0]
    assert (row.status, row.usable_as_feature, row.odds_available) == ("postponed", False, True)


def test_match_absent_from_source_has_every_espn_field_null(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, {}).odds_snapshots[0]
    assert (row.status, row.espn_event_id, row.kickoff_utc, row.availability_status, row.raw_sha256) == (
        "missing_from_source",
        None,
        None,
        None,
        None,
    )


def test_unmapped_team_has_no_match_key_and_no_guess(synthetic_registry: ClubRegistry) -> None:
    responses = {"dates=20990502": {"events": [_event("300", home="Clube Sem Cadastro")]}}
    rows = _capture(synthetic_registry, responses).odds_snapshots
    unmapped = next(row for row in rows if row.status == "unmapped_team")
    assert (unmapped.match_key, unmapped.espn_home_name, unmapped.usable_as_feature) == (
        None,
        "Clube Sem Cadastro",
        False,
    )


def test_mapped_event_outside_the_calendar_is_ignored(synthetic_registry: ClubRegistry) -> None:
    responses = _listed()
    responses["dates=20990503"] = {"events": [_event("400", home="Sintético 03", away="Sintético 04")]}
    assert [row.espn_event_id for row in _capture(synthetic_registry, responses).odds_snapshots] == ["100"]


def test_kickoff_change_from_previous_capture_is_flagged(synthetic_registry: ClubRegistry) -> None:
    previous = {MATCH.match_key: "2099-05-02T22:00Z"}
    row = _capture(synthetic_registry, _listed(), previous=previous).odds_snapshots[0]
    assert row.kickoff_changed_from_previous_capture is True


def test_same_kickoff_as_previous_capture_is_not_flagged(synthetic_registry: ClubRegistry) -> None:
    row = _capture(synthetic_registry, _listed(), previous={MATCH.match_key: KICKOFF_TEXT}).odds_snapshots[0]
    assert row.kickoff_changed_from_previous_capture is False


def test_lineup_rows_carry_no_athlete_name(synthetic_registry: ClubRegistry) -> None:
    rosters = [{"homeAway": "home", "formation": "4-3-3", "roster": [_athlete("9", True), _athlete("10", False)]}]
    capture = _capture(synthetic_registry, _listed(_summary(rosters=rosters)))
    assert "Nome Que Não Entra" not in json.dumps([vars(row) for row in capture.lineup_snapshots])


def test_lineup_rows_keep_starter_and_substitution_flags(synthetic_registry: ClubRegistry) -> None:
    rosters = [{"homeAway": "home", "formation": "4-3-3", "roster": [_athlete("9", True), _athlete("10", False)]}]
    lineups = _capture(synthetic_registry, _listed(_summary(rosters=rosters))).lineup_snapshots
    assert [(row.espn_athlete_id, row.starter, row.subbed_out, row.formation_place) for row in lineups] == [
        ("9", True, False, 1),
        ("10", False, True, 0),
    ]


def test_no_published_roster_means_roster_unavailable(synthetic_registry: ClubRegistry) -> None:
    capture = _capture(synthetic_registry, _listed())
    assert (capture.odds_snapshots[0].roster_available, capture.lineup_snapshots) == (False, [])


def test_rows_carry_the_summary_hash(synthetic_registry: ClubRegistry) -> None:
    capture = _capture(synthetic_registry, _listed())
    summary_log = next(entry for entry in capture.capture_log if "summary" in entry.url)
    assert capture.odds_snapshots[0].raw_sha256 == summary_log.raw_sha256 and summary_log.raw_sha256 is not None


def test_failed_summary_is_logged_and_odds_stay_null(synthetic_registry: ClubRegistry) -> None:
    responses = _listed()
    responses["event=100"] = (404, b"")
    capture = _capture(synthetic_registry, responses)
    summary_log = next(entry for entry in capture.capture_log if "summary" in entry.url)
    assert (summary_log.http_status, summary_log.error, capture.odds_snapshots[0].odds_available) == (
        404,
        "http 404",
        False,
    )


def test_refusal_is_not_retried(synthetic_registry: ClubRegistry) -> None:
    fetch = FakeFetch({"scoreboard": urllib.error.URLError("dns")})
    capture_round(_session(fetch, KICKOFF - timedelta(hours=2)), [MATCH], synthetic_registry)
    assert len(fetch.urls) == 2


def test_transient_failure_is_retried_once(synthetic_registry: ClubRegistry) -> None:
    fetch = FakeFetch({"scoreboard": (503, b"")})
    capture_round(_session(fetch, KICKOFF - timedelta(hours=2)), [MATCH], synthetic_registry)
    assert len(fetch.urls) == 4


def test_timeout_is_retried_once(synthetic_registry: ClubRegistry) -> None:
    fetch = FakeFetch({"scoreboard": TimeoutError()})
    capture_round(_session(fetch, KICKOFF - timedelta(hours=2)), [MATCH], synthetic_registry)
    assert len(fetch.urls) == 4


def test_package_is_written_once_and_never_overwritten(tmp_path: Path, synthetic_registry: ClubRegistry) -> None:
    session = _session(FakeFetch(_listed()), KICKOFF - timedelta(hours=2))
    capture = capture_round(session, [MATCH], synthetic_registry)
    write_capture(session, capture, tmp_path)
    with pytest.raises(FileExistsError):
        write_capture(session, capture, tmp_path)


def test_package_has_the_three_tables_and_the_raw_payloads(tmp_path: Path, synthetic_registry: ClubRegistry) -> None:
    session = _session(FakeFetch(_listed()), KICKOFF - timedelta(hours=2))
    package = write_capture(session, capture_round(session, [MATCH], synthetic_registry), tmp_path)
    assert sorted(path.name for path in package.rglob("*") if path.is_file()) == [
        "espn_capture_log.csv",
        "espn_lineup_snapshots.csv",
        "espn_odds_snapshots.csv",
        "scoreboard_20990502.json",
        "scoreboard_20990503.json",
        "summary_100.json",
    ]


def test_null_is_written_as_empty_never_zero(tmp_path: Path, synthetic_registry: ClubRegistry) -> None:
    session = _session(FakeFetch(_listed(_summary(pickcenter=[]))), KICKOFF - timedelta(hours=2))
    package = write_capture(session, capture_round(session, [MATCH], synthetic_registry), tmp_path)
    header, row = (package / "espn_odds_snapshots.csv").read_text(encoding="utf-8").splitlines()
    assert dict(zip(header.split(","), row.split(","), strict=True))["ml_home_line_at_capture"] == ""


# --- Agenda das capturas (workflow, card #96) -------------------------------------------------------------------

from brasileirao.data_pipeline.espn_prefechamento import (  # noqa: E402
    calendar_from_predictions,
    main,
    plan_captures,
)

FIRST = datetime(2099, 5, 2, 19, 0, tzinfo=UTC)
ROUND = [
    CalendarMatch(2099, "sintetico-01", "sintetico-02", FIRST, 1),
    CalendarMatch(2099, "sintetico-03", "sintetico-04", FIRST + timedelta(hours=3), 1),
]


def _planned(now: datetime, captured: tuple[str, ...] = ()) -> list[str]:
    return [capture.capture_id for capture in plan_captures(ROUND, now, captured)]


def test_c1_is_due_24h_before_the_first_match() -> None:
    assert _planned(FIRST - timedelta(hours=24)) == ["2099-R01-C1"]


def test_c2_is_due_90_minutes_before_the_first_match() -> None:
    assert _planned(FIRST - timedelta(minutes=80)) == ["2099-R01-C2"]


def test_c3_is_due_45_minutes_before_each_match() -> None:
    assert _planned(FIRST + timedelta(hours=3) - timedelta(minutes=40)) == ["2099-R01-C3-sintetico-03-sintetico-04"]


def test_c3_is_never_planned_after_its_kickoff() -> None:
    assert "2099-R01-C3-sintetico-01-sintetico-02" not in _planned(FIRST + timedelta(minutes=1))


def test_c2_window_closes_at_the_first_kickoff_even_with_long_lookback() -> None:
    planned = plan_captures(ROUND, FIRST, lookback=timedelta(hours=5))
    assert "2099-R01-C2" not in [capture.capture_id for capture in planned]


def test_c4_is_due_after_the_last_match() -> None:
    assert _planned(FIRST + timedelta(hours=6, minutes=5)) == ["2099-R01-C4"]


def test_capture_already_stored_is_not_repeated() -> None:
    assert _planned(FIRST - timedelta(hours=24), ("2099-R01-C1",)) == []


def test_nothing_is_due_in_the_offseason() -> None:
    assert _planned(FIRST - timedelta(days=60)) == []


def test_scheduler_delay_inside_the_lookback_still_captures() -> None:
    assert _planned(FIRST - timedelta(hours=24) + timedelta(minutes=50)) == ["2099-R01-C1"]


def test_c2_carries_every_match_of_the_round() -> None:
    capture = plan_captures(ROUND, FIRST - timedelta(minutes=80))[0]
    assert len(capture.matches) == 2


def _predictions() -> dict[str, Any]:
    def match(home: str, status: str, kickoff: str | None, round_number: int | None = 1) -> dict[str, Any]:
        return {
            "home_id": home,
            "away_id": "sintetico-09",
            "status": status,
            "kickoff_utc": kickoff,
            "round": round_number,
        }

    return {
        "season": 2099,
        "matches": [
            match("sintetico-01", "scheduled", "2099-05-02T19:00:00Z"),
            match("sintetico-02", "postponed", None),
            match("sintetico-03", "scheduled", None),
            match("sintetico-04", "finished", "2099-05-01T19:00:00Z"),
        ],
    }


def test_calendar_keeps_only_matches_with_confirmed_kickoff() -> None:
    calendar = calendar_from_predictions(_predictions())
    assert [match.home_club_id for match in calendar] == ["sintetico-01", "sintetico-04"]


def test_calendar_keeps_the_round() -> None:
    assert calendar_from_predictions(_predictions())[0].round == 1


def test_dry_run_plans_without_any_request(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    predictions = tmp_path / "predictions.json"
    predictions.write_text(json.dumps(_predictions()), encoding="utf-8")
    main(
        [
            "--predictions",
            str(predictions),
            "--store",
            str(tmp_path / "store"),
            "--now",
            "2099-04-30T19:05Z",
            "--dry-run",
        ]
    )
    assert "2099-R01-C1" in capsys.readouterr().out and not (tmp_path / "store").exists()


def test_summary_never_carries_odds(tmp_path: Path) -> None:
    predictions = tmp_path / "predictions.json"
    predictions.write_text(json.dumps(_predictions()), encoding="utf-8")
    summary = tmp_path / "summary.md"
    arguments = ["--predictions", str(predictions), "--store", str(tmp_path / "s"), "--now", "2099-05-01T19:05Z"]
    main([*arguments, "--dry-run", "--summary", str(summary)])
    assert "ml_" not in summary.read_text(encoding="utf-8")
