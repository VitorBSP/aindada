"""Script do modo Ao vivo (scripts/update_live_scores.py). Sem rede: o envio HTTP é trocado por um falso.

Jogos e IDs SINTÉTICOS (synthetic), temporada 2099; nada aqui é placar real.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "update_live_scores.py"
MATCH = "2099-sintetico-01-sintetico-02"
ENVIRON = {
    "SUPABASE_URL": "https://exemplo.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "chave-sintetica",
    # Os testes antigos cobrem o caminho da football-data; a ESPN como principal tem testes próprios.
    "LIVE_SOURCE": "football-data",
}


@pytest.fixture(autouse=True)
def _isolated_state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(ENVIRON, "LIVE_STATE_FILE", str(tmp_path / "live_manual_locks.json"))


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("update_live_scores", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


live = _load_script()


class FakeSender:
    def __init__(self, response: Any, status: int = 200) -> None:
        self.calls: list[tuple[str, str, dict[str, str], Any]] = []
        self.response = response
        self.status = status

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        self.calls.append((method, url, headers, None if body is None else json.loads(body)))
        return self.status, json.dumps(self.response)


def _run(argv: list[str], sender: FakeSender) -> list[str]:
    result: list[str] = live.run(live.build_parser().parse_args(argv), ENVIRON, sender)
    return result


def _row(**values: Any) -> dict[str, Any]:
    return {"round": 38, "match_id": MATCH, "status": "live", "home_goals": 1, "away_goals": 0, "minute": 34, **values}


def test_score_accepts_x_separator() -> None:
    assert live.parse_score("2 x 1") == (2, 1)


def test_scheduled_never_gets_a_score() -> None:
    with pytest.raises(live.LiveScoreError):
        live.build_score(MATCH, "scheduled", "0-0")


def test_scheduled_row_has_no_goals() -> None:
    row = live.build_score(MATCH, "scheduled", round_number=38).as_row()
    assert (row["home_goals"], row["away_goals"]) == (None, None)


def test_live_needs_minute() -> None:
    with pytest.raises(live.LiveScoreError):
        live.build_score(MATCH, "live", "1-0")


def test_half_time_defaults_to_minute_45() -> None:
    assert live.build_score(MATCH, "ht", "1-0").minute == 45


def test_started_match_needs_score() -> None:
    with pytest.raises(live.LiveScoreError):
        live.build_score(MATCH, "finished")


def test_invalid_match_id_rejected() -> None:
    with pytest.raises(live.LiveScoreError):
        live.build_score("Palmeiras x Flamengo", "live", "1-0", 10)


def test_season_comes_from_match_id() -> None:
    assert live.build_score(MATCH, "live", "1-0", 10).as_row()["season"] == 2099


def test_single_update_without_round_uses_patch() -> None:
    sender = FakeSender([_row()])
    _run(["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "34"], sender)
    assert sender.calls[0][0] == "PATCH"


def test_patch_filters_by_match_id() -> None:
    sender = FakeSender([_row()])
    _run(["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "34"], sender)
    assert f"match_id=eq.{MATCH}" in sender.calls[0][1]


def test_service_key_sent_as_bearer() -> None:
    sender = FakeSender([_row()])
    _run(["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "34"], sender)
    assert sender.calls[0][2]["Authorization"] == "Bearer chave-sintetica"


def test_unknown_match_without_round_explains_fix() -> None:
    with pytest.raises(live.LiveScoreError, match="--round"):
        _run(["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "3"], FakeSender([]))


def test_update_with_round_upserts() -> None:
    sender = FakeSender([_row()])
    _run(["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "34", "--round", "38"], sender)
    assert "resolution=merge-duplicates" in sender.calls[0][2]["Prefer"]


def test_json_document_with_round_and_matches(tmp_path: Path) -> None:
    document = {"round": 38, "matches": [{"match_id": MATCH, "score": "2-2", "status": "finished"}]}
    path = tmp_path / "placares.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    sender = FakeSender([_row(status="finished", home_goals=2, away_goals=2, minute=None)])
    _run(["--from-json", str(path)], sender)
    assert sender.calls[0][3][0]["home_goals"] == 2


def test_json_list_needs_round() -> None:
    with pytest.raises(live.LiveScoreError, match="rodada"):
        live.scores_from_document([{"match_id": MATCH, "status": "scheduled"}])


def test_json_rejects_repeated_match() -> None:
    item = {"match_id": MATCH, "status": "scheduled"}
    with pytest.raises(live.LiveScoreError, match="repete"):
        live.scores_from_document({"round": 38, "matches": [item, item]})


def test_init_round_keeps_existing_rows(tmp_path: Path) -> None:
    predictions = {"matches": [{"match_id": MATCH, "round": 38, "status": "scheduled"}]}
    path = tmp_path / "predictions.json"
    path.write_text(json.dumps(predictions), encoding="utf-8")
    sender = FakeSender([])
    _run(["--init-round", "38", "--predictions", str(path)], sender)
    assert "resolution=ignore-duplicates" in sender.calls[0][2]["Prefer"]


def test_init_round_skips_finished_matches() -> None:
    predictions = {
        "matches": [
            {"match_id": MATCH, "round": 38, "status": "scheduled"},
            {"match_id": "2099-sintetico-03-sintetico-04", "round": 38, "status": "finished"},
        ]
    }
    assert [score.match_id for score in live.round_from_predictions(predictions, 38)] == [MATCH]


def test_dry_run_sends_nothing() -> None:
    sender = FakeSender([])
    _run(["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "3", "--dry-run"], sender)
    assert sender.calls == []


def test_http_error_is_reported() -> None:
    with pytest.raises(RuntimeError, match="HTTP 401"):
        _run(["--list"], FakeSender({"message": "invalid"}, status=401))


def test_missing_credentials_rejected() -> None:
    arguments = live.build_parser().parse_args(["--list"])
    with pytest.raises(live.LiveScoreError, match="SUPABASE_URL"):
        live.run(arguments, {}, FakeSender([]))


def test_env_file_does_not_override_environment(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "SUPABASE_URL=https://do-arquivo\n# comentário\nSUPABASE_SERVICE_ROLE_KEY='chave'\n", encoding="utf-8"
    )
    environ = {"SUPABASE_URL": "https://do-ambiente"}
    live.load_env_file(path, environ)
    assert environ == {"SUPABASE_URL": "https://do-ambiente", "SUPABASE_SERVICE_ROLE_KEY": "chave"}


SOURCE_NOW = datetime(2099, 11, 27, 23, 30, tzinfo=UTC)
SYNTHETIC_PREDICTIONS = {
    "matches": [
        {"match_id": MATCH, "round": 37, "status": "scheduled", "source_match_id": "900"},
        {"match_id": "2099-sintetico-03-sintetico-04", "round": 37, "status": "finished", "source_match_id": "901"},
    ]
}


def _source_match(status: str, score: dict[str, Any] | None, **extra: Any) -> dict[str, Any]:
    return {
        "id": extra.pop("match_id", 900),
        "status": status,
        "utcDate": "2099-11-27T23:00:00Z",
        "homeTeam": {"name": "Sintético 1"},
        "awayTeam": {"name": "Sintético 2"},
        "score": {"fullTime": score or {"home": None, "away": None}},
        **extra,
    }


def _source_scores(*matches: dict[str, Any]) -> list[Any]:
    scores, _ = live.football_data_scores({"matches": list(matches)}, SYNTHETIC_PREDICTIONS, SOURCE_NOW)
    return list(scores)


def test_first_half_minute_from_kickoff() -> None:
    assert live.estimate_minute(datetime(2099, 1, 1, 20, 0, tzinfo=UTC), datetime(2099, 1, 1, 20, 23, tzinfo=UTC)) == 24


def test_second_half_minute_discounts_break() -> None:
    assert live.estimate_minute(datetime(2099, 1, 1, 20, 0, tzinfo=UTC), datetime(2099, 1, 1, 21, 20, tzinfo=UTC)) == 63


def test_source_in_play_becomes_live_row() -> None:
    score = _source_scores(_source_match("IN_PLAY", {"home": 1, "away": 0}))[0]
    assert (score.match_id, score.status, score.home_goals, score.round) == (MATCH, "live", 1, 37)


def test_source_minute_preferred_over_estimate() -> None:
    assert _source_scores(_source_match("IN_PLAY", {"home": 0, "away": 0}, minute="45+2"))[0].minute == 45


def test_source_paused_is_half_time() -> None:
    assert _source_scores(_source_match("PAUSED", {"home": 0, "away": 0}))[0].status == "ht"


def test_source_without_score_is_skipped() -> None:
    assert _source_scores(_source_match("IN_PLAY", None)) == []


def test_source_not_started_is_skipped() -> None:
    assert _source_scores(_source_match("TIMED", None)) == []


def test_source_match_already_official_is_skipped() -> None:
    assert _source_scores(_source_match("FINISHED", {"home": 2, "away": 2}, match_id=901)) == []


def test_watch_reads_source_then_writes_supabase() -> None:
    source = {"matches": [_source_match("IN_PLAY", {"home": 1, "away": 0}, minute=30)]}

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        calls.append(method)
        return 200, json.dumps(source if "football-data" in url else [])

    calls: list[str] = []
    arguments = live.build_parser().parse_args(["--watch", "--once", "--predictions", "unused"])
    environ = {**ENVIRON, "FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"}
    original = live.read_json
    live.read_json = lambda source_path: SYNTHETIC_PREDICTIONS
    try:
        live.watch(arguments, environ, sender, clock=lambda: SOURCE_NOW, output=lambda line: None)
    finally:
        live.read_json = original
    assert calls == ["GET", "GET", "POST"]


NOW = datetime(2099, 11, 28, 23, 0, tzinfo=UTC)


def _predictions(*kickoffs: str, status: str = "scheduled") -> dict[str, Any]:
    return {
        "matches": [
            {"match_id": f"m{index}", "status": status, "kickoff_utc": kickoff}
            for index, kickoff in enumerate(kickoffs)
        ]
    }


def test_window_is_zero_without_matches_nearby() -> None:
    assert live.watch_minutes(_predictions("2099-11-29T19:00:00Z"), NOW) == 0


def test_window_opens_fifteen_minutes_before_kickoff() -> None:
    assert live.watch_minutes(_predictions("2099-11-28T23:15:00Z"), NOW) == 166


def test_window_covers_match_in_progress() -> None:
    assert live.watch_minutes(_predictions("2099-11-28T22:00:00Z"), NOW) == 91


def test_window_closes_after_150_minutes() -> None:
    assert live.watch_minutes(_predictions("2099-11-28T20:29:00Z"), NOW) == 0


def test_window_follows_the_last_kickoff() -> None:
    assert live.watch_minutes(_predictions("2099-11-28T22:00:00Z", "2099-11-28T23:10:00Z"), NOW) == 161


def test_window_ignores_finished_matches() -> None:
    assert live.watch_minutes(_predictions("2099-11-28T22:30:00Z", status="finished"), NOW) == 0


def test_window_never_exceeds_limit() -> None:
    late = {"matches": [{"match_id": "m", "status": "scheduled", "kickoff_utc": "2099-11-29T01:14:00Z"}]}
    assert live.watch_minutes(late, datetime(2099, 11, 29, 1, 0, tzinfo=UTC)) <= live.WATCH_MAX_MINUTES


def _league_forecast(kickoff: str, status: str = "scheduled") -> dict[str, Any]:
    """forecast.json de liga sintético (synthetic): jogos pendentes em `remaining`, horário no formato do pandas."""
    return {
        "synthetic": True,
        "remaining": [{"match_id": "2099-sintetico-a-sintetico-b", "status": status, "kickoff_utc": kickoff}],
    }


def _plan_arguments(*argv: str) -> Any:
    return live.build_parser().parse_args(["--plan-window", *argv])


def test_window_reads_league_forecast_remaining() -> None:
    assert live.watch_minutes(_league_forecast("2099-11-28 22:00:00+00:00"), NOW) == 91


def test_window_treats_league_kickoff_without_offset_as_utc() -> None:
    assert live.watch_minutes(_league_forecast("2099-11-28T22:00:00"), NOW) == 91


def test_window_ignores_postponed_league_match() -> None:
    assert live.watch_minutes(_league_forecast("2099-11-28 22:00:00+00:00", status="postponed"), NOW) == 0


def test_plan_window_of_serie_a_keeps_the_published_predictions() -> None:
    assert live.plan_window_source(_plan_arguments()) == live.PREDICTIONS_URL


def test_plan_window_of_premier_league_reads_its_forecast() -> None:
    assert live.plan_window_source(_plan_arguments("--competition", "PL")).endswith(
        "/premier-league/data/forecast.json"
    )


def test_plan_window_of_la_liga_reads_its_forecast() -> None:
    assert live.plan_window_source(_plan_arguments("--competition", "PD")).endswith("/la-liga/data/forecast.json")


def test_plan_window_rejects_league_without_snapshot() -> None:
    with pytest.raises(live.LiveScoreError, match="BSA, PL e PD"):
        live.plan_window_source(_plan_arguments("--competition", "SA"))


def test_plan_window_prints_league_minutes(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    sources: list[str] = []
    kickoff = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
    monkeypatch.setattr(live, "read_json", lambda source: sources.append(source) or _league_forecast(kickoff))
    live.main(["--plan-window", "--competition", "PD"])
    assert (sources[0].endswith("/la-liga/data/forecast.json"), int(capsys.readouterr().out) > 0) == (True, True)


def _reading(score: str, status: str = "live", minute: int | None = 70) -> Any:
    return live.build_score(MATCH, status, score, minute if status == "live" else None, 37)


# Padrão visto na fonte em 2026-11-28 (oscilação entre respostas novas e antigas), com IDs sintéticos.
FLAPPING_SOURCE = [
    ("0-1", "live"),
    ("1-1", "live"),
    ("0-1", "live"),
    ("1-1", "live"),
    ("1-2", "live"),
    ("0-1", "live"),
    ("1-2", "finished"),
    ("0-1", "live"),
    ("1-2", "finished"),
]


def _accepted_sequence(readings: list[tuple[str, str]]) -> list[tuple[str, str]]:
    stabilizer = live.ScoreStabilizer()
    accepted = []
    for score, status in readings:
        kept = stabilizer.accept(_reading(score, status))
        if kept is not None:
            accepted.append((f"{kept.home_goals}-{kept.away_goals}", kept.status))
    return accepted


def test_stale_source_answers_are_held() -> None:
    assert _accepted_sequence(FLAPPING_SOURCE) == [
        ("0-1", "live"),
        ("1-1", "live"),
        ("1-1", "live"),
        ("1-2", "live"),
        ("1-2", "finished"),
        ("1-2", "finished"),
    ]


def test_disallowed_goal_enters_after_three_readings() -> None:
    readings = [("1-0", "live"), ("0-0", "live"), ("0-0", "live"), ("0-0", "live")]
    assert _accepted_sequence(readings)[-1] == ("0-0", "live")


def test_minute_never_goes_back_while_live() -> None:
    stabilizer = live.ScoreStabilizer()
    stabilizer.accept(live.replace(_reading("0-0", minute=80), source="espn"))
    kept = stabilizer.accept(live.replace(_reading("0-0", minute=46), source="espn"))
    assert kept is not None and kept.minute == 80


def test_minute_can_go_back_when_source_changes() -> None:
    stabilizer = live.ScoreStabilizer()
    stabilizer.accept(live.replace(_reading("0-0", minute=59), source="football-data"))
    kept = stabilizer.accept(live.replace(_reading("0-0", minute=52), source="espn"))
    assert kept is not None and kept.minute == 52


def test_seeded_minute_does_not_hold_back_the_source() -> None:
    stabilizer = live.ScoreStabilizer()
    row = {"match_id": MATCH, "status": "live", "home_goals": 0, "away_goals": 0, "minute": 59, "round": 37}
    stabilizer.seed([row])
    kept = stabilizer.accept(live.replace(_reading("0-0", minute=52), source="espn"))
    assert kept is not None and kept.minute == 52


def test_seed_from_table_blocks_old_answer_after_restart() -> None:
    stabilizer = live.ScoreStabilizer()
    stabilizer.seed([{"match_id": MATCH, "status": "finished", "home_goals": 1, "away_goals": 2, "round": 37}])
    assert stabilizer.accept(_reading("0-1")) is None


def _rehearsal_run(responses: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    calls: list[str] = []
    lines: list[str] = []
    answers = iter(responses)

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        calls.append(f"{method} {url.split('?', maxsplit=1)[0]}")
        return 200, json.dumps(next(answers))

    arguments = live.build_parser().parse_args(["--watch", "--competition", "SA"])
    arguments.once = False
    rounds = iter(range(len(responses)))

    def sleep(seconds: float) -> None:
        if next(rounds, None) == len(responses) - 1:
            raise KeyboardInterrupt

    environ = {"FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"}
    with pytest.raises(KeyboardInterrupt):
        live.watch(arguments, environ, sender, sleep=sleep, clock=lambda: SOURCE_NOW, output=lines.append)
    return calls, lines


def _pd_payload(score: dict[str, Any]) -> dict[str, Any]:
    return {"matches": [_source_match("IN_PLAY", score, minute=60)]}


def test_rehearsal_only_reads_the_source() -> None:
    calls, _ = _rehearsal_run([_pd_payload({"home": 1, "away": 0})])
    assert calls == ["GET https://api.football-data.org/v4/competitions/SA/matches"]


def test_rehearsal_reports_held_stale_answer() -> None:
    payloads = [_pd_payload({"home": 1, "away": 0}), _pd_payload({"home": 0, "away": 0})]
    _, lines = _rehearsal_run(payloads)
    assert any(line.startswith("segurado") and "Sintético 1 x Sintético 2" in line for line in lines)


LEAGUE_FORECAST = {
    "season": 2099,
    "remaining": [
        {"match_id": "2099-sintetico-a-sintetico-b", "round": 14, "home_id": "sintetico-a", "away_id": "sintetico-b"}
    ],
}
LEAGUE_ALIASES = {"Sintético A CF": "sintetico-a", "Sintético B": "sintetico-b"}


def _league_match(home: str = "Sintético A CF", away: str = "Sintético B", **extra: Any) -> dict[str, Any]:
    match = _source_match("IN_PLAY", {"home": 2, "away": 1}, minute=55)
    match.update({"homeTeam": {"name": home}, "awayTeam": {"name": away}}, **extra)
    return match


def _league_scores(*matches: dict[str, Any]) -> tuple[list[Any], list[str]]:
    scores, notes = live.league_scores(
        {"matches": list(matches)}, LEAGUE_FORECAST, LEAGUE_ALIASES, "la-liga", SOURCE_NOW
    )
    return list(scores), list(notes)


def test_league_match_found_by_club_names() -> None:
    score = _league_scores(_league_match())[0][0]
    assert (score.match_id, score.round, score.home_goals) == ("2099-sintetico-a-sintetico-b", 14, 2)


def test_league_row_carries_competition() -> None:
    assert _league_scores(_league_match())[0][0].as_row()["competition"] == "la-liga"


def test_serie_a_row_has_no_competition_column() -> None:
    assert "competition" not in live.build_score(MATCH, "live", "1-0", 10, 37).as_row()


def test_league_unknown_club_is_reported() -> None:
    scores, notes = _league_scores(_league_match(home="Clube Desconhecido"))
    assert scores == [] and "fora do forecast" in notes[0]


def test_stabilizer_keeps_competition_when_holding_minute() -> None:
    stabilizer = live.ScoreStabilizer()
    first = _league_scores(_league_match())[0][0]
    stabilizer.accept(live.replace(first, minute=80))
    kept = stabilizer.accept(first)
    assert kept is not None and kept.competition == "la-liga"


def test_league_aliases_cover_source_names() -> None:
    aliases = live.load_aliases(Path(live.ROOT) / "data" / "reference" / "clubs_la_liga.csv")
    assert (aliases["RCD Espanyol de Barcelona"], aliases["Getafe CF"]) == ("espanyol", "getafe")


def test_league_watch_reads_and_writes_with_competition(tmp_path: Path) -> None:
    forecast = tmp_path / "forecast.json"
    forecast.write_text(json.dumps(LEAGUE_FORECAST), encoding="utf-8")
    calls: list[tuple[str, str, Any]] = []

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        calls.append((method, url, None if body is None else json.loads(body)))
        return 200, json.dumps({"matches": [_league_match()]} if "football-data" in url else [])

    arguments = live.build_parser().parse_args(
        ["--watch", "--once", "--competition", "PD", "--predictions", str(forecast)]
    )
    environ = {**ENVIRON, "FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"}
    original = live.load_aliases
    live.load_aliases = lambda path: LEAGUE_ALIASES
    try:
        live.watch(arguments, environ, sender, clock=lambda: SOURCE_NOW, output=lambda line: None)
    finally:
        live.load_aliases = original
    listed, written = calls[0], calls[-1]
    assert ("competition=eq.la-liga" in listed[1], written[0], written[2][0]["competition"]) == (
        True,
        "POST",
        "la-liga",
    )


def test_replay_20_payloads_rejects_regression_after_goal() -> None:
    payloads = [
        ("0-0", "live", 5),
        ("0-0", "live", 12),
        ("1-0", "live", 18),
        ("0-0", "live", 19),
        ("1-0", "live", 25),
        ("1-0", "live", 33),
        ("1-0", "ht", None),
        ("0-0", "live", 45),
        ("1-0", "ht", None),
        ("1-0", "live", 47),
        ("1-1", "live", 58),
        ("1-0", "live", 59),
        ("1-1", "live", 64),
        ("2-1", "live", 77),
        ("1-1", "live", 78),
        ("2-1", "live", 84),
        ("2-1", "live", 90),
        ("2-1", "finished", None),
        ("2-1", "live", 90),
        ("2-1", "finished", None),
    ]
    assert len(payloads) == 20
    stabilizer = live.ScoreStabilizer()
    accepted = [stabilizer.accept(_reading(score, status, minute)) for score, status, minute in payloads]
    accepted_scores = [(item.home_goals, item.away_goals, item.status) for item in accepted if item is not None]
    assert (0, 0, "live") not in accepted_scores[3:]
    assert accepted_scores[-1] == (2, 1, "finished")


def test_goal_confirmation_window_holds_single_reading() -> None:
    stabilizer = live.ScoreStabilizer(goal_confirmations=2, goal_window_seconds=90)
    t0 = SOURCE_NOW
    assert stabilizer.accept(_reading("0-0", "live", 10), now=t0) is not None
    assert stabilizer.accept(_reading("1-0", "live", 15), now=t0 + timedelta(seconds=30)) is None
    confirmed = stabilizer.accept(_reading("1-0", "live", 16), now=t0 + timedelta(seconds=60))
    assert confirmed is not None and (confirmed.home_goals, confirmed.away_goals) == (1, 0)


def test_manual_origin_blocks_watch_until_release(tmp_path: Path) -> None:
    state_file = tmp_path / "manual_locks.json"
    predictions = tmp_path / "predictions.json"
    predictions.write_text(json.dumps(SYNTHETIC_PREDICTIONS), encoding="utf-8")
    sender = FakeSender([_row(round=37, score=None, home_goals=1, away_goals=0)])
    manual_args = live.build_parser().parse_args(
        ["--match", MATCH, "--score", "1-0", "--status", "live", "--minute", "34", "--state-file", str(state_file)]
    )
    manual_out = live.run(manual_args, ENVIRON, sender)
    assert "[origin: manual]" in manual_out[0]

    watch_calls: list[str] = []
    watch_lines: list[str] = []

    def watch_sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        watch_calls.append(method)
        if "football-data" in url:
            return 200, json.dumps({"matches": [_source_match("IN_PLAY", {"home": 0, "away": 0}, minute=40)]})
        return 200, json.dumps([])

    watch_args = live.build_parser().parse_args(
        ["--watch", "--once", "--predictions", str(predictions), "--state-file", str(state_file)]
    )
    live.watch(
        watch_args,
        {**ENVIRON, "FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"},
        watch_sender,
        clock=lambda: SOURCE_NOW,
        output=watch_lines.append,
    )
    assert "POST" not in watch_calls
    assert any("bloqueado (origin: manual)" in line for line in watch_lines)

    release_args = live.build_parser().parse_args(["--release", MATCH, "--state-file", str(state_file)])
    release_out = live.run(release_args, ENVIRON, sender)
    assert "trava manual liberada" in release_out[0]


def test_live_source_kill_switch_stops_watch() -> None:
    lines: list[str] = []
    called = False

    def fail_sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        nonlocal called
        called = True
        return 200, "{}"

    arguments = live.build_parser().parse_args(["--watch", "--once"])
    live.watch(arguments, {"LIVE_SOURCE": "off"}, fail_sender, output=lines.append)
    assert called is False
    assert "fonte automática desligada" in lines[0]


def test_espn_scores_skips_pre_game_and_parses_live_and_finished() -> None:
    espn_payload = {
        "events": [
            {
                "id": "9901",
                "date": "2099-11-27T23:00Z",
                "competitions": [
                    {
                        "status": {"displayClock": "0'", "type": {"state": "pre", "name": "STATUS_SCHEDULED"}},
                        "competitors": [
                            {"homeAway": "home", "team": {"displayName": "Sintético A CF"}, "score": "0"},
                            {"homeAway": "away", "team": {"displayName": "Sintético B"}, "score": "0"},
                        ],
                    }
                ],
            },
            {
                "id": "9902",
                "date": "2099-11-27T20:00Z",
                "competitions": [
                    {
                        "status": {"displayClock": "67'", "type": {"state": "in", "name": "STATUS_SECOND_HALF"}},
                        "competitors": [
                            {"homeAway": "home", "team": {"displayName": "Sintético A CF"}, "score": "2"},
                            {"homeAway": "away", "team": {"displayName": "Sintético B"}, "score": "1"},
                        ],
                    }
                ],
            },
        ]
    }
    scores, notes = live.espn_scores(espn_payload, LEAGUE_FORECAST, LEAGUE_ALIASES, "premier-league", SOURCE_NOW)
    assert notes == []
    assert len(scores) == 1
    assert (scores[0].match_id, scores[0].status, scores[0].home_goals, scores[0].away_goals, scores[0].minute) == (
        "2099-sintetico-a-sintetico-b",
        "live",
        2,
        1,
        67,
    )


def test_watch_shadow_espn_logs_without_writing_to_supabase(tmp_path: Path) -> None:
    forecast = tmp_path / "forecast.json"
    forecast.write_text(json.dumps(LEAGUE_FORECAST), encoding="utf-8")
    writes: list[str] = []
    lines: list[str] = []

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        if method == "POST":
            writes.append(url)
        if "espn.com" in url:
            return 200, json.dumps(
                {
                    "events": [
                        {
                            "id": "9902",
                            "date": "2099-11-27T20:00Z",
                            "competitions": [
                                {
                                    "status": {
                                        "displayClock": "72'",
                                        "type": {"state": "in", "name": "STATUS_SECOND_HALF"},
                                    },
                                    "competitors": [
                                        {"homeAway": "home", "team": {"displayName": "Sintético A CF"}, "score": "2"},
                                        {"homeAway": "away", "team": {"displayName": "Sintético B"}, "score": "1"},
                                    ],
                                }
                            ],
                        }
                    ]
                }
            )
        return 200, json.dumps({"matches": []})

    arguments = live.build_parser().parse_args(
        [
            "--watch",
            "--once",
            "--competition",
            "PL",
            "--source",
            "football-data",
            "--shadow-espn",
            "--dry-run",
            "--predictions",
            str(forecast),
        ]
    )
    original = live.load_aliases
    live.load_aliases = lambda path: LEAGUE_ALIASES
    try:
        live.watch(arguments, {}, sender, clock=lambda: SOURCE_NOW, output=lines.append)
    finally:
        live.load_aliases = original
    assert writes == []
    assert any("[sombra ESPN]" in line and "2-1 live" in line for line in lines)


ESPN_PREDICTIONS = {
    "season": 2099,
    "matches": [
        {
            "match_id": MATCH,
            "round": 38,
            "status": "scheduled",
            "home_id": "sintetico-01",
            "away_id": "sintetico-02",
            "source_match_id": "900",
        }
    ],
}
ESPN_ALIASES_SYNTHETIC = {"Sintético 1": "sintetico-01", "Sintético 2": "sintetico-02"}


def _espn_payload(state: str, name: str, clock: str, home: int, away: int) -> dict[str, Any]:
    return {
        "events": [
            {
                "id": "7001",
                "date": "2099-11-27T23:00Z",
                "competitions": [
                    {
                        "status": {"displayClock": clock, "type": {"state": state, "name": name, "completed": False}},
                        "competitors": [
                            {"homeAway": "home", "score": str(home), "team": {"displayName": "Sintético 1"}},
                            {"homeAway": "away", "score": str(away), "team": {"displayName": "Sintético 2"}},
                        ],
                    }
                ],
            }
        ]
    }


def _espn_watch(
    espn: tuple[int, dict[str, Any]], tmp_path: Path, extra_env: dict[str, str] | None = None
) -> tuple[list[Any], list[str]]:
    forecast = tmp_path / "predictions.json"
    forecast.write_text(json.dumps(ESPN_PREDICTIONS), encoding="utf-8")
    writes: list[Any] = []
    lines: list[str] = []

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        if "espn" in url:
            return espn[0], json.dumps(espn[1])
        if "football-data" in url:
            return 200, json.dumps({"matches": [_source_match("IN_PLAY", {"home": 0, "away": 1}, minute=30)]})
        if method == "POST":
            writes.extend(json.loads(body or b"[]"))
        return 200, "[]"

    environ = {k: v for k, v in ENVIRON.items() if k != "LIVE_SOURCE"} | {"FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"}
    environ |= extra_env or {}
    arguments = live.build_parser().parse_args(["--watch", "--once", "--predictions", str(forecast)])
    original = live.load_aliases
    live.load_aliases = lambda path: ESPN_ALIASES_SYNTHETIC
    try:
        live.watch(arguments, environ, sender, clock=lambda: SOURCE_NOW, output=lines.append)
    finally:
        live.load_aliases = original
    return writes, lines


def test_espn_is_the_default_source(tmp_path: Path) -> None:
    writes, _ = _espn_watch((200, _espn_payload("in", "STATUS_IN_PROGRESS", "67'", 2, 1)), tmp_path)
    assert (writes[0]["home_goals"], writes[0]["away_goals"], writes[0]["minute"]) == (2, 1, 67)


def test_espn_half_time_is_recorded(tmp_path: Path) -> None:
    writes, _ = _espn_watch((200, _espn_payload("in", "STATUS_HALFTIME", "45'", 1, 0)), tmp_path)
    assert writes[0]["status"] == "ht"


def test_football_data_covers_when_espn_fails(tmp_path: Path) -> None:
    writes, lines = _espn_watch((503, {}), tmp_path)
    assert (writes[0]["away_goals"], any("ESPN falhou" in line for line in lines)) == (1, True)


def _espn_with_red_card() -> dict[str, Any]:
    payload = _espn_payload("in", "STATUS_IN_PROGRESS", "61'", 0, 0)
    comp = payload["events"][0]["competitions"][0]
    comp["competitors"][0]["team"]["id"] = "10"
    comp["competitors"][1]["team"]["id"] = "20"
    comp["details"] = [
        {"redCard": True, "team": {"id": "10"}, "clock": {"displayValue": "58'"}, "athletesInvolved": [{"id": "901"}]}
    ]
    return payload


def test_red_cards_not_written_without_the_flag(tmp_path: Path) -> None:
    writes, _ = _espn_watch((200, _espn_with_red_card()), tmp_path)
    assert "home_red_cards" not in writes[0]


def test_red_cards_written_with_the_flag(tmp_path: Path) -> None:
    writes, _ = _espn_watch((200, _espn_with_red_card()), tmp_path, {"LIVE_WRITE_RED_CARDS": "1"})
    assert (writes[0]["home_red_cards"], writes[0]["away_red_cards"]) == (1, 0)


def test_added_minute_not_written_without_the_flag(tmp_path: Path) -> None:
    writes, _ = _espn_watch((200, _espn_payload("in", "STATUS_IN_PROGRESS", "90'+3'", 2, 1)), tmp_path)
    assert "added_minute" not in writes[0]


def test_added_minute_written_with_the_flag(tmp_path: Path) -> None:
    payload = _espn_payload("in", "STATUS_IN_PROGRESS", "90'+3'", 2, 1)
    writes, _ = _espn_watch((200, payload), tmp_path, {"LIVE_WRITE_ADDED_MINUTE": "1"})
    assert (writes[0]["minute"], writes[0]["added_minute"]) == (90, 3)


def _mixed_batch(**live_extra: Any) -> list[Any]:
    return [
        live.LiveScore("2099-mix-1", "live", 1, 0, 90, round=38, added_minute=3, **live_extra),
        live.LiveScore("2099-mix-2", "ht", 0, 0, 45, round=38, home_red_cards=1, away_red_cards=0),
        live.LiveScore("2099-mix-3", "finished", 2, 2, None, round=38),
    ]


def _upsert_calls(scores: list[Any], response: Any = None) -> tuple[list[dict[str, Any]], FakeSender]:
    sender = FakeSender([] if response is None else response)
    written = live.LiveClient("https://sintetico.supabase.co", "chave-sintetica", sender).upsert(scores)
    return written, sender


def test_mixed_batch_posts_have_equal_keys_inside_each_post() -> None:
    _, sender = _upsert_calls(_mixed_batch())
    assert all(len({tuple(sorted(row)) for row in call[3]}) == 1 for call in sender.calls)


def test_mixed_batch_writes_no_null_red_cards() -> None:
    _, sender = _upsert_calls(_mixed_batch())
    rows = [row for call in sender.calls for row in call[3]]
    assert [row.get("home_red_cards", "omitida") for row in rows] == ["omitida", 1, "omitida"]


def test_mixed_batch_keeps_every_row() -> None:
    _, sender = _upsert_calls(_mixed_batch())
    assert sorted(row["match_id"] for call in sender.calls for row in call[3]) == [
        "2099-mix-1",
        "2099-mix-2",
        "2099-mix-3",
    ]


def test_mixed_batch_returns_rows_of_every_post() -> None:
    written, _ = _upsert_calls(_mixed_batch(), [_row()])
    assert len(written) == 3


def test_batch_without_new_columns_is_one_post_as_before() -> None:
    scores = [
        live.LiveScore("2099-mix-1", "live", 1, 0, 90, round=38),
        live.LiveScore("2099-mix-3", "finished", 2, 2, None, round=38),
    ]
    _, sender = _upsert_calls(scores)
    assert [call[3] for call in sender.calls] == [[score.as_row() for score in scores]]


def test_patch_update_body_is_unchanged() -> None:
    sender = FakeSender([_row()])
    score = live.LiveScore(MATCH, "ht", 0, 0, 45)
    live.LiveClient("https://sintetico.supabase.co", "chave-sintetica", sender).update(score)
    assert sender.calls[0][3] == {"status": "ht", "home_goals": 0, "away_goals": 0, "minute": 45}
