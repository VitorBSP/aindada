"""Estados e issue do `painel_frescor.py` com HTTP falso e JSON SINTÉTICOS (synthetic), sem rede."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "infrastructure" / "scripts" / "painel_frescor.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("painel_frescor", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


PF = _load_script()

REPO = "Dono/Repo"
BASE = "https://dono.github.io/repo/"
NOW = datetime(2099, 3, 10, 15, 0, tzinfo=UTC)
TODAY = date(2099, 3, 10)


def _serie_a(reference: str = "2099-03-09", scheduled: str = "2099-03-12") -> dict[str, Any]:
    return {
        "synthetic": True,
        "reference_date": reference,
        "generated_at": "2099-03-09T22:00:00+00:00",
        "model": {"model_version": "sintetico-1"},
        "matches": [
            {"match_date": "2099-03-08", "status": "finished", "p_home": 0.5},
            {"match_date": reference, "status": "finished", "p_home": 0.4},
            {"match_date": scheduled, "status": "scheduled", "p_home": 0.3},
        ],
    }


def _forecast(reference: str = "2099-03-09", scheduled: str = "2099-03-12") -> dict[str, Any]:
    return {
        "synthetic": True,
        "reference_date": reference,
        "generated_at": "2099-03-09T22:00:00+00:00",
        "model_version": "sintetico-2",
        "observed_matches": 10,
        "remaining_matches": 2,
        "remaining": [{"match_date": scheduled, "status": "scheduled", "p_home": 0.5}],
        "teams": [{"name": "Clube Sintético", "p_title": 0.9}],
    }


def _site(**overrides: Any) -> dict[str, Any]:
    site: dict[str, Any] = {
        f"{BASE}data/api/seasons.json": [{"season": 2098}, {"season": 2099}],
        f"{BASE}data/api/seasons/2099/predictions.json": _serie_a(),
        f"{BASE}serie-b/data/forecast.json": _forecast(),
        f"{BASE}premier-league/data/forecast.json": _forecast(),
        f"{BASE}la-liga/data/forecast.json": _forecast(),
        f"{BASE}champions-league/data/forecast.json": _forecast(),
        f"{BASE}mundial-lol/data/forecast.json": {
            "synthetic": True,
            "reference_date": "2099-03-09",
            "generated_at": "2099-03-09T22:00:00+00:00",
            "model_version": "sintetico-3",
            "bracket": [{"match_date": "2099-03-09", "score1": 3}, {"match_date": "2099-03-12", "score1": None}],
            "upcoming": [],
        },
    }
    site.update(overrides)
    return site


class FakeGitHub:
    """Pages + API de issues em memória; registra cada chamada."""

    def __init__(self, site: Mapping[str, Any], issues: list[dict[str, Any]] | None = None) -> None:
        self.site = dict(site)
        self.issues = issues if issues is not None else []
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> Any:
        self.calls.append((method, url))
        if url.startswith(BASE):
            document = self.site.get(url)
            return PF.Response(200, json.dumps(document).encode()) if document is not None else PF.Response(404, b"")
        if method == "GET" and "/issues?" in url:
            return PF.Response(200, json.dumps(self.issues).encode())
        payload = json.loads(body or b"{}")
        if method == "POST":
            issue = {"number": len(self.issues) + 1, **payload}
            self.issues.append(issue)
            return PF.Response(201, json.dumps(issue).encode())
        number = int(url.rsplit("/", 1)[1])
        issue = next(item for item in self.issues if item["number"] == number)
        issue.update(payload)
        return PF.Response(200, json.dumps(issue).encode())


def _run(fake: FakeGitHub, **environ: str) -> tuple[list[Any], str]:
    rows, body = PF.run(fake, {"GITHUB_REPOSITORY": REPO, "GH_TOKEN": "x", **environ}, NOW)
    return rows, body


def _states(rows: list[Any]) -> dict[str, str]:
    return {row.competition: row.state for row in rows}


def test_everything_fresh_is_ok() -> None:
    rows, _ = _run(FakeGitHub(_site()))
    assert set(_states(rows).values()) == {"ok"}


def test_missing_json_is_offline() -> None:
    site = _site()
    del site[f"{BASE}la-liga/data/forecast.json"]
    rows, _ = _run(FakeGitHub(site))
    assert _states(rows)["la-liga"] == "fora do ar"


def test_invalid_json_is_offline() -> None:
    fake = FakeGitHub(_site())
    original = fake.__call__

    def broken(method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> Any:
        if url.endswith("premier-league/data/forecast.json"):
            return PF.Response(200, b"<html>")
        return original(method, url, headers, body)

    rows, _ = PF.run(broken, {"GITHUB_REPOSITORY": REPO, "GH_TOKEN": "x"}, NOW)
    assert _states(rows)["premier-league"] == "fora do ar"


def test_old_reference_with_game_in_between_is_stalled() -> None:
    site = _site(**{f"{BASE}champions-league/data/forecast.json": _forecast("2099-03-02", "2099-03-05")})
    rows, _ = _run(FakeGitHub(site))
    assert _states(rows)["champions-league"] == "parada"


def test_old_reference_without_games_in_between_is_ok() -> None:
    site = _site(**{f"{BASE}champions-league/data/forecast.json": _forecast("2099-03-02", "2099-03-20")})
    rows, _ = _run(FakeGitHub(site))
    assert _states(rows)["champions-league"] == "ok"


def test_game_today_is_not_yet_expected() -> None:
    site = _site(**{f"{BASE}la-liga/data/forecast.json": _forecast("2099-03-08", "2099-03-10")})
    previous = PF.render(
        PF.evaluate({"la-liga": PF.metadata_forecast("la-liga", _forecast("2099-03-08"))}, TODAY, {}), TODAY, NOW, False
    )
    rows, _ = _run(FakeGitHub(site, [{"number": 7, "title": PF.ISSUE_TITLE, "body": previous}]))
    assert _states(rows)["la-liga"] == "ok"


def test_same_reference_as_previous_run_with_expected_games_is_kept() -> None:
    site = _site(**{f"{BASE}la-liga/data/forecast.json": _forecast("2099-03-08", "2099-03-09")})
    previous = f"<!-- painel-frescor-estado: {json.dumps({'reference_dates': {'la-liga': '2099-03-08'}})} -->"
    rows, _ = _run(FakeGitHub(site, [{"number": 7, "title": PF.ISSUE_TITLE, "body": previous}]))
    assert _states(rows)["la-liga"] == "mantida do ar"


def test_new_reference_since_previous_run_is_ok() -> None:
    site = _site(**{f"{BASE}la-liga/data/forecast.json": _forecast("2099-03-08", "2099-03-09")})
    previous = f"<!-- painel-frescor-estado: {json.dumps({'reference_dates': {'la-liga': '2099-03-07'}})} -->"
    rows, _ = _run(FakeGitHub(site, [{"number": 7, "title": PF.ISSUE_TITLE, "body": previous}]))
    assert _states(rows)["la-liga"] == "ok"


def test_serie_b_without_dates_is_never_stalled() -> None:
    site = _site(**{f"{BASE}serie-b/data/forecast.json": _forecast("2099-01-01", "2099-01-05")})
    rows, _ = _run(FakeGitHub(site))
    assert _states(rows)["serie-b"] == "ok"


def test_serie_a_uses_the_latest_season() -> None:
    rows, _ = _run(FakeGitHub(_site()))
    assert rows[0].metadata.finished == 2


def test_serie_a_last_finished_date() -> None:
    rows, _ = _run(FakeGitHub(_site()))
    assert rows[0].metadata.last_finished == "2099-03-09"


def test_lol_counts_bracket_series() -> None:
    rows, _ = _run(FakeGitHub(_site()))
    lol = next(row for row in rows if row.competition == "mundial-lol")
    assert (lol.metadata.finished, lol.metadata.total) == (1, 2)


def test_issue_is_created_when_missing() -> None:
    fake = FakeGitHub(_site())
    _run(fake)
    assert [issue["title"] for issue in fake.issues] == [PF.ISSUE_TITLE]


def test_existing_issue_body_is_rewritten_not_commented() -> None:
    fake = FakeGitHub(_site(), [{"number": 7, "title": PF.ISSUE_TITLE, "body": "antigo", "state": "closed"}])
    _run(fake)
    writes = [(method, url) for method, url in fake.calls if method != "GET"]
    assert writes == [("PATCH", "https://api.github.com/repos/Dono/Repo/issues/7")]


def test_closed_issue_is_reopened() -> None:
    fake = FakeGitHub(_site(), [{"number": 7, "title": PF.ISSUE_TITLE, "body": "antigo", "state": "closed"}])
    _run(fake)
    assert fake.issues[0]["state"] == "open"


def test_pull_request_with_the_same_title_is_ignored() -> None:
    fake = FakeGitHub(_site(), [{"number": 3, "title": PF.ISSUE_TITLE, "pull_request": {}}])
    _run(fake)
    assert [issue["number"] for issue in fake.issues if "pull_request" not in issue] == [2]


def test_rehearsal_never_writes_the_issue() -> None:
    fake = FakeGitHub(_site())
    _run(fake, SIMULATED_TODAY="2099-04-30")
    assert [method for method, _ in fake.calls if method != "GET"] == []


def test_rehearsal_date_drives_the_states() -> None:
    rows, _ = _run(FakeGitHub(_site()), SIMULATED_TODAY="2099-04-30")
    assert _states(rows)["premier-league"] == "parada"


def test_rehearsal_previous_same_shows_kept() -> None:
    site = _site(**{f"{BASE}premier-league/data/forecast.json": _forecast("2099-03-11", "2099-03-12")})
    rows, _ = _run(FakeGitHub(site), SIMULATED_TODAY="2099-03-13", SIMULATED_PREVIOUS="same")
    assert _states(rows)["premier-league"] == "mantida do ar"


def test_rehearsal_offline_list() -> None:
    rows, _ = _run(FakeGitHub(_site()), SIMULATED_TODAY="2099-03-10", SIMULATED_OFFLINE="mundial-lol")
    assert _states(rows)["mundial-lol"] == "fora do ar"


def test_offline_list_is_ignored_outside_rehearsal() -> None:
    rows, _ = _run(FakeGitHub(_site()), SIMULATED_OFFLINE="mundial-lol")
    assert _states(rows)["mundial-lol"] == "ok"


@pytest.mark.parametrize("forbidden", ["p_home", "p_title", "Clube Sintético", "0.9"])
def test_body_carries_only_metadata(forbidden: str) -> None:
    _, body = _run(FakeGitHub(_site()))
    assert forbidden not in body


def test_body_keeps_previous_reference_dates_for_the_next_run() -> None:
    _, body = _run(FakeGitHub(_site()))
    assert PF.previous_references(body)["serie-a"] == "2099-03-09"


def test_failing_state_makes_main_exit_red(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    site = _site()
    del site[f"{BASE}la-liga/data/forecast.json"]
    monkeypatch.setattr(PF, "http_request", FakeGitHub(site))
    monkeypatch.setattr(sys, "argv", ["painel_frescor.py", "--summary", ""])
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("SIMULATED_TODAY", "2099-03-10")
    code = PF.main()
    assert (code, "::error title=painel-frescor::LaLiga: fora do ar" in capsys.readouterr().out) == (1, True)


def test_site_base_is_lowercase_pages_url() -> None:
    assert PF.site_base("VitorBSP/aindada") == "https://vitorbsp.github.io/aindada/"
