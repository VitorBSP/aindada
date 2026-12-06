"""Decisões do `offseason_keepalive.py` (R11) com HTTP falso e relógio injetado, sem rede."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "infrastructure" / "scripts" / "offseason_keepalive.py"
ROOT = Path(__file__).resolve().parents[2]


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("offseason_keepalive", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


KA = _load_script()

NOW = datetime(2099, 1, 10, 12, 0, tzinfo=UTC)
WORKFLOWS = [
    {"id": 1, "path": ".github/workflows/publish-site.yml", "state": "active"},
    {"id": 2, "path": ".github/workflows/watch-live-scores.yml", "state": "disabled_manually"},
    {"id": 3, "path": ".github/workflows/atualizar-rodada.yml", "state": "disabled_inactivity"},
    {"id": 4, "path": ".github/workflows/ci.yml", "state": "active"},
]
SCHEDULED = [
    ".github/workflows/atualizar-rodada.yml",
    ".github/workflows/publish-site.yml",
    ".github/workflows/watch-live-scores.yml",
]


class FakeHttp:
    def __init__(self, last_commit: datetime, supabase_status: int = 200, enable_status: int = 204) -> None:
        self.calls: list[tuple[str, str, dict[str, str]]] = []
        self.last_commit = last_commit
        self.supabase_status = supabase_status
        self.enable_status = enable_status

    def __call__(self, method: str, url: str, headers: Mapping[str, str]) -> Any:
        self.calls.append((method, url, dict(headers)))
        if "/commits?" in url:
            body = [{"commit": {"committer": {"date": self.last_commit.strftime("%Y-%m-%dT%H:%M:%SZ")}}}]
            return KA.Response(200, json.dumps(body).encode())
        if url.endswith("/actions/workflows?per_page=100"):
            return KA.Response(200, json.dumps({"workflows": WORKFLOWS}).encode())
        if url.endswith("/enable"):
            return KA.Response(self.enable_status, b"")
        if "/rest/v1/" in url:
            return KA.Response(self.supabase_status, b"[]")
        raise AssertionError(f"URL inesperada: {url}")

    def writes(self) -> list[str]:
        return [url for method, url, _ in self.calls if method != "GET"]


def _run(http: FakeHttp, mode: str = "on", supabase_url: str = "https://x.supabase.co", anon: str = "anon") -> Any:
    return KA.run(
        http,
        mode=mode,
        repository="owner/repo",
        branch="main",
        token="token",
        supabase_url=supabase_url,
        anon_key=anon,
        scheduled=SCHEDULED,
        now=NOW,
    )


def test_manually_disabled_workflow_is_never_touched() -> None:
    http = FakeHttp(NOW - timedelta(days=3))
    _run(http)
    assert not any(url.endswith("/workflows/2/enable") for url in http.writes())


def test_active_and_inactivity_disabled_workflows_are_enabled_in_on_mode() -> None:
    http = FakeHttp(NOW - timedelta(days=3))
    _run(http)
    assert sorted(url.rsplit("/", 2)[-2] for url in http.writes()) == ["1", "3"]


def test_unscheduled_workflow_is_ignored() -> None:
    actions = KA.plan_workflow_actions(WORKFLOWS, SCHEDULED)
    assert ".github/workflows/ci.yml" not in [action.path for action in actions]


def test_dry_run_makes_no_write() -> None:
    http = FakeHttp(NOW - timedelta(days=3))
    _run(http, mode="dry-run")
    assert http.writes() == []


def test_off_makes_no_request() -> None:
    http = FakeHttp(NOW - timedelta(days=3))
    _run(http, mode="off")
    assert http.calls == []


@pytest.mark.parametrize("raw", [None, "", "talvez", " DRY-RUN "])
def test_unknown_or_missing_mode_defaults_to_dry_run(raw: str | None) -> None:
    assert KA.resolve_mode(raw) == "dry-run"


def test_supabase_probe_is_a_read_with_the_public_key_only() -> None:
    http = FakeHttp(NOW - timedelta(days=3))
    _run(http, anon="public-anon")
    probe = [(method, headers) for method, url, headers in http.calls if "/rest/v1/sim_seasons" in url]
    assert probe == [
        ("GET", {"apikey": "public-anon", "Authorization": "Bearer public-anon", "Accept": "application/json"})
    ]


def test_supabase_is_skipped_without_url_or_key() -> None:
    http = FakeHttp(NOW - timedelta(days=3))
    report = _run(http, supabase_url="", anon="")
    assert "Supabase: pulado (SUPABASE_URL ou SUPABASE_ANON_KEY ausente)" in report.lines


def test_supabase_error_fails_the_run() -> None:
    assert _run(FakeHttp(NOW - timedelta(days=3), supabase_status=503)).failed


def test_recent_commit_does_not_fail() -> None:
    assert not _run(FakeHttp(NOW - timedelta(days=44))).failed


def test_commit_older_than_alert_threshold_fails_the_run() -> None:
    assert _run(FakeHttp(NOW - timedelta(days=45))).failed


def test_alert_names_the_deadline_sixty_days_after_the_last_commit() -> None:
    last = datetime(2099, 1, 1, tzinfo=UTC)
    alert = KA.commit_alert(last, last + timedelta(days=50))
    assert alert is not None and "antes de 2099-03-02" in alert


def test_failed_enable_fails_the_run() -> None:
    assert _run(FakeHttp(NOW - timedelta(days=3), enable_status=403)).failed


def test_scheduled_paths_come_from_the_checkout() -> None:
    paths = KA.scheduled_workflow_paths(ROOT / ".github" / "workflows")
    assert ".github/workflows/entressafra-keepalive.yml" in paths and ".github/workflows/ci.yml" not in paths
