"""Painel de frescor (`infrastructure/scripts/painel_frescor.py`) com JSON sintéticos e HTTP falso, sem rede."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infrastructure" / "scripts" / "painel_frescor.py"
FIXTURES = ROOT / "tests" / "fixtures" / "painel_frescor"
TODAY = date(2099, 3, 20)


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("painel_frescor", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


PF = _load_script()


def _states(previous: dict[str, str] | None = None) -> dict[str, str]:
    previous = json.loads((FIXTURES / "previous.json").read_text()) if previous is None else previous
    rows = PF.collect(PF.fixture_fetcher(FIXTURES), "2099", TODAY, previous)
    return {row.key: row.state for row in rows}


def test_trial_fixtures_show_the_four_states() -> None:
    assert set(_states().values()) == {"ok", "mantida do ar", "parada", "fora do ar"}


def test_missing_json_is_offline() -> None:
    assert _states()["mundial-lol"] == "fora do ar"


def test_old_reference_with_scheduled_match_in_between_is_stale() -> None:
    assert _states()["premier-league"] == "parada"


def test_same_reference_as_previous_run_with_expected_match_is_kept() -> None:
    assert _states()["la-liga"] == "mantida do ar"


def test_without_previous_run_the_same_json_is_ok() -> None:
    assert _states(previous={})["la-liga"] == "ok"


def test_postponed_match_does_not_count_as_scheduled() -> None:
    document = {"reference_date": "2099-03-10", "matches": [{"match_date": "2099-03-12", "status": "postponed"}]}
    assert PF.evaluate("serie-a", "Série A", document, TODAY, None).state == "ok"


def test_reference_three_days_old_is_not_yet_stale() -> None:
    document = {"reference_date": "2099-03-17", "matches": [{"match_date": "2099-03-18", "status": "scheduled"}]}
    assert PF.evaluate("serie-a", "Série A", document, TODAY, None).state == "ok"


def test_matches_scheduled_today_do_not_trigger_stale_before_kickoff() -> None:
    document = {
        "reference_date": "2099-03-14",
        "remaining": [{"match_date": "2099-03-20", "status": "scheduled"}],
    }
    assert PF.evaluate("premier-league", "Premier League", document, TODAY, None).state == "ok"


def test_serie_b_without_dates_is_only_checked_for_presence() -> None:
    document = json.loads((FIXTURES / "serie-b.json").read_text())
    document["reference_date"] = "2099-01-01"
    assert PF.evaluate("serie-b", "Série B", document, TODAY, "2099-01-01").state == "ok"


def test_serie_a_counts_finished_over_total() -> None:
    rows = {row.key: row for row in PF.collect(PF.fixture_fetcher(FIXTURES), "2099", TODAY, {})}
    assert (rows["serie-a"].last_finished, rows["serie-a"].finished_total) == ("2099-03-18", "2/4")


def test_rendered_body_carries_only_metadata() -> None:
    body = PF.render(PF.collect(PF.fixture_fetcher(FIXTURES), "2099", TODAY, {}), TODAY, None, True)
    assert not any(token in body for token in ("p_home", "p_draw", "p_away", "probab", "home_id", "team1"))


def test_previous_state_round_trips_through_the_issue_body() -> None:
    rows = PF.collect(PF.fixture_fetcher(FIXTURES), "2099", TODAY, {})
    assert PF.previous_references(PF.render(rows, TODAY, None, False))["la-liga"] == "2099-03-18"


def test_main_fails_when_any_state_is_not_ok(capsys: pytest.CaptureFixture[str]) -> None:
    code = PF.main(["--fixtures", str(FIXTURES), "--today", "2099-03-20", "--summary", ""])
    assert code == 1 and "::error" in capsys.readouterr().out


class _FakeGitHub:
    def __init__(self, issues: list[dict[str, Any]]) -> None:
        self.issues = issues
        self.calls: list[tuple[str, str]] = []

    def __call__(self, url: str, token: str | None = None, method: str = "GET", payload: Any = None) -> Any:
        self.calls.append((method, url))
        if method == "GET" and "/issues?" in url:
            return self.issues
        if "github.io" in url or url.startswith("https://site.invalid"):
            raise PF.urllib.error.URLError("sem rede no teste")
        return {}


def _run_live(monkeypatch: pytest.MonkeyPatch, issues: list[dict[str, Any]]) -> list[tuple[str, str]]:
    fake = _FakeGitHub(issues)
    monkeypatch.setattr(PF, "http_json", fake)
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo")
    monkeypatch.setenv("GH_TOKEN", "x")
    PF.main(["--site", "https://site.invalid", "--write-issue", "--summary", ""])
    return [(method, url) for method, url in fake.calls if "api.github.com" in url and method != "GET"]


def test_existing_issue_is_rewritten_never_commented(monkeypatch: pytest.MonkeyPatch) -> None:
    writes = _run_live(monkeypatch, [{"number": 7, "title": PF.ISSUE_TITLE, "body": ""}])
    assert writes == [("PATCH", "https://api.github.com/repos/dono/repo/issues/7")]


def test_missing_issue_is_created_once(monkeypatch: pytest.MonkeyPatch) -> None:
    writes = _run_live(monkeypatch, [{"number": 3, "title": "outra", "body": ""}])
    assert writes == [("POST", "https://api.github.com/repos/dono/repo/issues")]


def test_trial_never_writes_the_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeGitHub([{"number": 7, "title": PF.ISSUE_TITLE, "body": ""}])
    monkeypatch.setattr(PF, "http_json", fake)
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo")
    PF.main(["--fixtures", str(FIXTURES), "--today", "2099-03-20", "--write-issue", "--summary", ""])
    assert [method for method, _ in fake.calls if method != "GET"] == []
