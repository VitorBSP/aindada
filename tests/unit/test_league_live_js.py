"""Ao vivo das ligas europeias (apps/web/assets/league-live.js) no Node. Clubes e placares SINTÉTICOS (synthetic)."""

from __future__ import annotations

import json
import shutil
import subprocess
from functools import cache
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "apps" / "web" / "assets" / "league-live.js"
NODE = shutil.which("node")
CLUBS = [f"sintetico-{index:02d}" for index in range(1, 21)]

HARNESS = """
const fs = require("fs");
const vm = require("vm");
const context = { setTimeout, console, Math, Date, JSON, Map, Set, Float64Array };
context.window = context;
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const live = context.AIndaDaLeagueLive;
const input = JSON.parse(fs.readFileSync(0, "utf8"));
(async () => {
  const model = live.prepare(input.data, input.rows, Date.parse(input.now));
  const result = await live.simulate(model, { simulations: input.simulations, yieldEvery: false });
  process.stdout.write(JSON.stringify({
    round: model.round, live: model.live, ignored: model.ignored,
    states: model.roundItems.map((item) => [item.match.match_id, item.state, item.minute, item.stale]),
    table: live.tableNow(model).map((row) => [row.club_id, row.position, row.points, row.before]),
    result: Object.fromEntries([...result.clubs]),
  }));
})();
"""

pytestmark = pytest.mark.skipif(NODE is None, reason="Node indisponível")


def _forecast() -> dict[str, Any]:
    teams = [
        {
            "club_id": club,
            "name": f"Clube {index:02d}",
            "short_name": f"C{index:02d}",
            "position": index + 1,
            "points": 80 - 3 * index,
            "played": 37,
            "wins": 25 - index,
            "goals_for": 60 - index,
            "goals_against": 30 + index,
        }
        for index, club in enumerate(CLUBS)
    ]
    remaining = [
        {
            "match_id": f"2099-{CLUBS[2 * pair]}-{CLUBS[2 * pair + 1]}",
            "round": 38,
            "match_date": "2099-12-01",
            "kickoff_utc": "2099-12-01T20:00:00Z",
            "status": "scheduled",
            "home_id": CLUBS[2 * pair],
            "away_id": CLUBS[2 * pair + 1],
            "expected_home_goals": 1.4,
            "expected_away_goals": 1.1,
        }
        for pair in range(10)
    ]
    zones = [
        {"zone_id": "title", "label": "Título", "first": 1, "last": 1, "kind": "title"},
        {"zone_id": "top4", "label": "Top 4", "first": 1, "last": 4, "kind": "up"},
        {"zone_id": "relegation", "label": "Rebaixamento", "first": 18, "last": 20, "kind": "down"},
    ]
    return {"competition": "la-liga", "season": 2099, "teams": teams, "remaining": remaining, "zones": zones}


def _run(rows: list[dict[str, Any]], now: str = "2099-12-01T20:40:00Z") -> dict[str, Any]:
    assert NODE is not None
    payload = {"data": _forecast(), "rows": rows, "now": now, "simulations": 2000}
    completed = subprocess.run(
        [NODE, "-e", HARNESS, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True, check=True
    )
    result: dict[str, Any] = json.loads(completed.stdout)
    return result


def _row(match_index: int, status: str, home: int, away: int, minute: int | None = 30, **extra: Any) -> dict[str, Any]:
    home_id, away_id = CLUBS[2 * match_index], CLUBS[2 * match_index + 1]
    return {
        "match_id": f"2099-{home_id}-{away_id}",
        "status": status,
        "home_goals": home,
        "away_goals": away,
        "minute": minute,
        "updated_at": extra.get("updated_at", "2099-12-01T20:35:00Z"),
    }


@cache
def _settled() -> dict[str, Any]:
    return _run([_row(index, "finished", 0, 3, None) for index in range(10)])


def test_no_rows_shows_next_round_without_live() -> None:
    result = _run([])
    assert (result["round"], result["live"]) == (38, 0)


def test_live_rows_counted() -> None:
    assert _run([_row(0, "live", 1, 0), _row(1, "ht", 0, 0, 45)])["live"] == 2


def test_unknown_match_ignored() -> None:
    row = {"match_id": "2099-x-y", "status": "live", "home_goals": 0, "away_goals": 0, "minute": 5}
    assert _run([row])["ignored"] == 1


def test_clock_advances_from_last_update() -> None:
    assert _run([_row(0, "live", 1, 0, 30)])["states"][0][2] == 35


def test_old_live_row_is_stale() -> None:
    row = _row(0, "live", 1, 0, 90, updated_at="2099-12-01T18:00:00Z")
    assert _run([row])["states"][0][3] is True


def test_partial_score_moves_table() -> None:
    table = {club: (position, before) for club, position, _, before in _run([_row(0, "live", 0, 3)])["table"]}
    assert table[CLUBS[1]] == (1, 2)


def test_settled_round_gives_title_to_leader() -> None:
    leader = next(club for club, position, _, _ in _settled()["table"] if position == 1)
    assert _settled()["result"][leader]["title"] == 1


def test_zone_probabilities_sum_to_zone_size() -> None:
    result = _run([_row(0, "live", 1, 1)])["result"]
    assert sum(value["top4"] for value in result.values()) == pytest.approx(4)


def _may_have_started(now: str) -> bool:
    assert NODE is not None
    script = (
        'const fs=require("fs"),vm=require("vm");const c={setTimeout,console,Math,Date,JSON,Map,Set,Float64Array};'
        "c.window=c;vm.createContext(c);vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c);"
        "const i=JSON.parse(fs.readFileSync(0,'utf8'));"
        "process.stdout.write(JSON.stringify(c.AIndaDaLeagueLive.mayHaveStarted(i.data,Date.parse(i.now))));"
    )
    completed = subprocess.run(
        [NODE, "-e", script, str(SCRIPT)],
        input=json.dumps({"data": _forecast(), "now": now}),
        capture_output=True,
        text=True,
        check=True,
    )
    return bool(json.loads(completed.stdout))


def test_tab_watcher_waits_for_the_day_of_the_first_pending_match() -> None:
    assert _may_have_started("2099-11-30T12:00:00Z") is False


def test_tab_watcher_starts_on_the_match_day() -> None:
    assert _may_have_started("2099-12-01T15:00:00Z") is True
