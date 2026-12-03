"""Testes de P01, P02 e P03: ensaio com 10 jogos simultâneos, timestamps, freshness e histórico imutável.

Todos os dados aqui são SINTÉTICOS (temporada 2099, IDs fictícios). Sem rede.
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
ENVIRON = {
    "SUPABASE_URL": "https://exemplo.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "chave-sintetica",
    # Estes testes cobrem o histórico com a football-data como fonte (a ESPN virou o padrão em 2026-12-02).
    "LIVE_SOURCE": "football-data",
}
T0 = datetime(2099, 12, 2, 21, 30, tzinfo=UTC)


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("update_live_scores", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


live = _load_script()


@pytest.fixture(autouse=True)
def _isolated_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(ENVIRON, "LIVE_STATE_FILE", str(tmp_path / "manual_locks.json"))


def _ten_match_predictions() -> dict[str, Any]:
    return {
        "season": 2099,
        "generated_at": "2099-12-02T10:00:00+00:00",
        "n_simulations": 100000,
        "seed": 2026,
        "model": {"model_version": "cmp-elo-ad-0.3.0"},
        "data": {"version": "synthetic-v1"},
        "matches": [
            {
                "match_id": f"2099-clube-{i:02d}a-clube-{i:02d}b",
                "round": 38,
                "status": "scheduled",
                "source_match_id": str(9000 + i),
                "kickoff_utc": "2099-12-02T21:30:00Z",
            }
            for i in range(1, 11)
        ],
    }


def _fd_match(
    source_id: int,
    status: str,
    home: int | None,
    away: int | None,
    minute: int | None = None,
    last_updated: str | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": source_id,
        "status": status,
        "utcDate": "2099-12-02T21:30:00Z",
        "homeTeam": {"name": f"Clube {source_id}A"},
        "awayTeam": {"name": f"Clube {source_id}B"},
        "score": {"fullTime": {"home": home, "away": away}},
    }
    if minute is not None:
        item["minute"] = minute
    if last_updated is not None:
        item["lastUpdated"] = last_updated
    return item


def test_postponed_and_suspended_are_noted_without_fabricating_score() -> None:
    predictions = _ten_match_predictions()
    payload = {
        "matches": [
            _fd_match(9001, "POSTPONED", None, None),
            _fd_match(9002, "SUSPENDED", 1, 0),
        ]
    }
    scores, notes = live.football_data_scores(payload, predictions, T0)
    assert scores == [] and any("postponed" in n for n in notes) and any("suspended" in n for n in notes)


def test_extract_source_updated_at_returns_none_when_absent() -> None:
    payload = {"matches": [_fd_match(9001, "IN_PLAY", 1, 0, minute=10)]}
    assert live.extract_source_updated_at(payload) is None


def test_extract_source_updated_at_picks_latest_valid_timestamp() -> None:
    payload = {
        "matches": [
            _fd_match(9001, "IN_PLAY", 1, 0, minute=10, last_updated="2099-12-02T21:40:00Z"),
            _fd_match(9002, "IN_PLAY", 0, 0, minute=11, last_updated="2099-12-02T21:42:15Z"),
        ]
    }
    assert live.extract_source_updated_at(payload) == "2099-12-02T21:42:15+00:00"


def test_extract_snapshot_metadata_reads_nested_versions() -> None:
    meta = live.extract_snapshot_metadata(_ten_match_predictions())
    assert (meta["model_version"], meta["data_version"], meta["n_simulations"]) == (
        "cmp-elo-ad-0.3.0",
        "synthetic-v1",
        100000,
    )


def test_classify_freshness_detects_stale_scores_even_when_fetch_succeeds() -> None:
    state = live.classify_freshness(
        [{"status": "live"}],
        observed_at=T0,
        fetched_at=T0 + timedelta(minutes=5),
        source_ok=True,
        now=T0 + timedelta(minutes=5),
        stale_after_seconds=180,
    )
    assert state == "connected_stale_scores"


def test_classify_freshness_distinguishes_cached_from_unavailable() -> None:
    cached = live.classify_freshness(
        [{"status": "live"}],
        observed_at=T0,
        fetched_at=T0,
        source_ok=False,
        now=T0 + timedelta(seconds=30),
    )
    unavailable = live.classify_freshness(
        [{"status": "live"}],
        observed_at=None,
        fetched_at=None,
        source_ok=False,
        now=T0 + timedelta(seconds=30),
    )
    assert (cached, unavailable) == ("last_valid_cached", "source_unavailable")


def test_classify_freshness_round_not_started_and_finished() -> None:
    not_started = live.classify_freshness(
        [{"status": "scheduled"}, {"status": "postponed"}],
        observed_at=T0,
        fetched_at=T0,
        source_ok=True,
        now=T0,
    )
    finished = live.classify_freshness(
        [{"status": "finished"}, {"status": "postponed"}],
        observed_at=T0,
        fetched_at=T0,
        source_ok=True,
        now=T0,
    )
    assert (not_started, finished) == ("round_not_started", "round_finished")


def test_recorder_deduplicates_within_heartbeat_and_emits_after_interval(tmp_path: Path) -> None:
    history_file = tmp_path / "history.jsonl"
    recorder = live.RoundHistoryRecorder(
        "serie-a",
        2099,
        38,
        live.extract_snapshot_metadata(_ten_match_predictions()),
        heartbeat_seconds=60,
        history_file=history_file,
    )
    matches = [
        {"match_id": "2099-clube-01a-clube-01b", "status": "live", "home_goals": 1, "away_goals": 0, "minute": 10}
    ]
    first = recorder.build_observation(matches, observed_at=T0)
    dup = recorder.build_observation(matches, observed_at=T0 + timedelta(seconds=30))
    heartbeat = recorder.build_observation(matches, observed_at=T0 + timedelta(seconds=65))
    assert (first["observation_kind"], dup, heartbeat["observation_kind"]) == ("change", None, "heartbeat")


def test_recorder_marks_score_correction_without_erasing_history() -> None:
    recorder = live.RoundHistoryRecorder(
        "serie-a",
        2099,
        38,
        live.extract_snapshot_metadata(_ten_match_predictions()),
    )
    m_before = [
        {"match_id": "2099-clube-01a-clube-01b", "status": "live", "home_goals": 1, "away_goals": 0, "minute": 20}
    ]
    m_after = [
        {"match_id": "2099-clube-01a-clube-01b", "status": "live", "home_goals": 0, "away_goals": 0, "minute": 22}
    ]
    obs1 = recorder.build_observation(m_before, observed_at=T0)
    obs2 = recorder.build_observation(m_after, observed_at=T0 + timedelta(seconds=90))
    assert (obs1["observation_kind"], obs2["observation_kind"], obs2["gap_seconds"]) == ("change", "correction", 90)


def test_history_client_idempotency_and_pagination() -> None:
    calls: list[tuple[str, str, dict[str, str]]] = []

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        calls.append((method, url, headers))
        return 200, json.dumps([{"id": 11}])

    client = live.HistoryClient("https://exemplo.supabase.co", "chave-sintetica", sender)
    client.insert({"idempotency_key": "k1", "matches": []})
    rows = client.fetch_history("serie-a", 2099, 38, after_id=10, limit=50, offset=0)
    latest = client.fetch_latest("serie-a", 2099, 38)
    assert (
        "on_conflict=idempotency_key" in calls[0][1]
        and "ignore-duplicates" in calls[0][2]["Prefer"]
        and "id=gt.10" in calls[1][1]
        and "order=id.desc" in calls[2][1]
        and len(rows) == 1
        and latest == {"id": 11}
    )


def test_ten_simultaneous_matches_rehearsal_with_outage_and_recovery(tmp_path: Path) -> None:
    predictions_path = tmp_path / "predictions.json"
    predictions_path.write_text(json.dumps(_ten_match_predictions()), encoding="utf-8")
    history_file = tmp_path / "r38_history.jsonl"

    # 5 ciclos: início dos 10 jogos, gols em jogos diferentes + HT, queda 503 da fonte, recuperação, encerramento.
    step1 = {"matches": [_fd_match(9000 + i, "IN_PLAY", 0, 0, minute=10) for i in range(1, 11)]}
    step2 = {
        "matches": [
            _fd_match(9001, "IN_PLAY", 2, 1, minute=44, last_updated="2099-12-02T22:14:00Z"),
            _fd_match(9002, "PAUSED", 1, 1, minute=45),
            *[_fd_match(9000 + i, "IN_PLAY", 0, 0, minute=44) for i in range(3, 11)],
        ]
    }
    step4 = {
        "matches": [
            _fd_match(9001, "FINISHED", 2, 1, last_updated="2099-12-02T23:25:00Z"),
            *[_fd_match(9000 + i, "FINISHED", 1, 0) for i in range(2, 11)],
        ]
    }
    fd_responses: list[tuple[int, Any]] = [(200, step1), (200, step2), (503, {"error": "temp"}), (200, step4)]
    fd_iter = iter(fd_responses)
    history_posts: list[dict[str, Any]] = []
    score_upserts = 0

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        nonlocal score_upserts
        if "football-data" in url:
            status, payload = next(fd_iter)
            return status, json.dumps(payload)
        if method == "GET":
            return 200, json.dumps([])
        if live.HISTORY_TABLE in url:
            assert body is not None
            history_posts.append(json.loads(body))
            return 201, json.dumps([{"id": len(history_posts)}])
        score_upserts += 1
        return 201, json.dumps(json.loads(body or "[]"))

    clocks = iter(
        [
            T0 + timedelta(minutes=10),
            T0 + timedelta(minutes=44),
            T0 + timedelta(minutes=60),
            T0 + timedelta(minutes=115),
        ]
    )
    sleeps = 0

    def sleep(_: float) -> None:
        nonlocal sleeps
        sleeps += 1
        if sleeps >= 4:
            raise KeyboardInterrupt

    args = live.build_parser().parse_args(
        [
            "--watch",
            "--predictions",
            str(predictions_path),
            "--history",
            "--history-file",
            str(history_file),
            "--history-heartbeat",
            "30",
        ]
    )
    args.once = False
    lines: list[str] = []
    with pytest.raises(KeyboardInterrupt):
        live.watch(
            args,
            {**ENVIRON, "FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"},
            sender,
            sleep=sleep,
            clock=lambda: next(clocks),
            output=lines.append,
        )

    assert len(history_posts) == 3
    assert score_upserts == 3
    assert any("HTTP 503" in line for line in lines)
    assert len(history_file.read_text(encoding="utf-8").splitlines()) == 3


def test_watch_with_history_degrades_gracefully_if_table_missing(tmp_path: Path) -> None:
    predictions_path = tmp_path / "predictions.json"
    predictions_path.write_text(json.dumps(_ten_match_predictions()), encoding="utf-8")
    history_file = tmp_path / "fallback.jsonl"
    score_writes = 0

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        nonlocal score_writes
        if "football-data" in url:
            return 200, json.dumps({"matches": [_fd_match(9001, "IN_PLAY", 1, 0, minute=15)]})
        if method == "GET":
            return 200, json.dumps([])
        if live.HISTORY_TABLE in url:
            return 404, json.dumps({"code": "PGRST205", "message": "table not found"})
        score_writes += 1
        return 201, json.dumps(json.loads(body or "[]"))

    args = live.build_parser().parse_args(
        ["--watch", "--once", "--predictions", str(predictions_path), "--history", "--history-file", str(history_file)]
    )
    lines: list[str] = []
    live.watch(
        args, {**ENVIRON, "FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"}, sender, clock=lambda: T0, output=lines.append
    )
    assert score_writes == 1 and history_file.is_file() and any("aviso (histórico Supabase)" in line for line in lines)


def test_watch_keeps_writing_scores_if_history_build_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    predictions_path = tmp_path / "predictions.json"
    predictions_path.write_text(json.dumps(_ten_match_predictions()), encoding="utf-8")
    score_writes = 0

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        nonlocal score_writes
        if "football-data" in url:
            return 200, json.dumps({"matches": [_fd_match(9001, "IN_PLAY", 1, 0, minute=15)]})
        if method == "GET":
            return 200, json.dumps([])
        score_writes += 1
        return 201, json.dumps(json.loads(body or "[]"))

    def broken(*_: object, **__: object) -> None:
        raise KeyError("campo inesperado")

    monkeypatch.setattr(live, "_build_round_history_matches", broken)
    args = live.build_parser().parse_args(["--watch", "--once", "--predictions", str(predictions_path), "--history"])
    lines: list[str] = []
    live.watch(
        args, {**ENVIRON, "FOOTBALL_DATA_ORG_TOKEN": "token-sintetico"}, sender, clock=lambda: T0, output=lines.append
    )
    assert score_writes == 1 and any("aviso (histórico): KeyError" in line for line in lines)


def test_backfill_history_replays_jsonl_to_supabase(tmp_path: Path) -> None:
    history_file = tmp_path / "replay.jsonl"
    history_file.write_text(
        json.dumps({"idempotency_key": "k1", "matches": []})
        + "\n"
        + json.dumps({"idempotency_key": "k2", "matches": []})
        + "\n",
        encoding="utf-8",
    )
    posted: list[str] = []

    def sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        posted.append(json.loads(body or "{}")["idempotency_key"])
        return 201, json.dumps([{"id": len(posted)}])

    args = live.build_parser().parse_args(["--backfill-history", str(history_file)])
    out = live.run(args, ENVIRON, sender)
    assert posted == ["k1", "k2"] and "2 observação" in out[0]
