"""Rodada atual das ligas (apps/web/assets/league-round.js) no Node. Dados SINTÉTICOS (synthetic)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "apps" / "web" / "assets" / "league-round.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node indisponível")

HARNESS = """
const fs = require("fs"), vm = require("vm");
const context = { console, Math, Date, JSON, Map, Set, Intl };
context.window = context; vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const api = context.AIndaDaLeagueRound;
const info = api.prepare(input.forecast, input.payload);
const out = { info: info && { number: info.number, inProgress: info.inProgress, listed: info.listed.length,
  rescheduled: info.rescheduled.length, baseline: Boolean(info.baseline) } };
if (info && input.match) out.state = api.matchState(input.match, info, Date.parse(input.now)).kind;
process.stdout.write(JSON.stringify(out));
"""

FORECAST = {"model_version": "m1", "data_version": "d1", "generated_at": "2099-01-01T12:00:00Z"}


def _match(match_id: str, status: str = "scheduled", **extra: Any) -> dict[str, Any]:
    base = {
        "match_id": match_id,
        "round": 5,
        "match_date": "2099-01-01",
        "kickoff_utc": "2099-01-01T15:00:00Z",
        "status": status,
        "home_id": "a",
        "away_id": "b",
        "home_goals": None,
        "away_goals": None,
    }
    return {**base, **extra}


def _payload(**changes: Any) -> dict[str, Any]:
    matches = [_match("m1", "finished", home_goals=2, away_goals=1), _match("m2")]
    round_info = {
        "round_number": 5,
        "state": "in_progress",
        "starts_on": "2099-01-01",
        "ends_on": "2099-01-01",
        "match_ids": ["m1", "m2"],
        "rescheduled_match_ids": [],
        "matches": matches,
        "baseline": None,
    }
    payload = {"model_version": "m1", "data_version": "d1", "updated_at": "2099-01-01T12:00:00Z", "round": round_info}
    return {**payload, **changes}


def _run(
    payload: dict[str, Any], match: dict[str, Any] | None = None, now: str = "2099-01-01T16:00:00Z"
) -> dict[str, Any]:
    assert NODE is not None
    completed = subprocess.run(
        [NODE, "-e", HARNESS, str(SCRIPT)],
        input=json.dumps({"forecast": FORECAST, "payload": payload, "match": match, "now": now}),
        capture_output=True,
        text=True,
        check=True,
    )
    result: dict[str, Any] = json.loads(completed.stdout)
    return result


def test_prepare_accepts_a_round_of_the_same_edition() -> None:
    assert _run(_payload())["info"] == {
        "number": 5,
        "inProgress": True,
        "listed": 2,
        "rescheduled": 0,
        "baseline": False,
    }


def test_prepare_refuses_another_data_version() -> None:
    assert _run(_payload(data_version="outra"))["info"] is None


def test_prepare_refuses_a_file_without_round() -> None:
    assert _run(_payload(round=None))["info"] is None


def test_finished_match_with_score_is_finished() -> None:
    assert _run(_payload(), _match("m1", "finished", home_goals=0, away_goals=0))["state"] == "finished"


def test_started_match_without_score_waits_for_the_score() -> None:
    assert _run(_payload(), _match("m2"))["state"] == "waiting"


def test_match_that_has_not_started_is_upcoming() -> None:
    assert _run(_payload(), _match("m2"), now="2099-01-01T10:00:00Z")["state"] == "upcoming"


def test_postponed_match_is_never_shown_as_zero_zero() -> None:
    assert _run(_payload(), _match("m2", "postponed"))["state"] == "postponed"
