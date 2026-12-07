"""Produtor do `track-record.json` (card #82). Dados sintéticos (synthetic), temporada 2099."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest

from brasileirao.exports.track_record import (
    FrozenSnapshot,
    TrackRecordError,
    build_track_record,
    export_track_record,
)
from brasileirao.storage.schema import MatchPrediction, ModelInfo, PredictionSnapshot
from brasileirao.storage.snapshots import SnapshotRecord, SnapshotStore

SEASON = 2099
NOW = datetime(2099, 3, 20, 12, 0, tzinfo=UTC)
CONTRACT_ROUND_KEYS = {
    "round",
    "reference_date",
    "partial",
    "n_matches",
    "log_loss",
    "brier",
    "baseline_log_loss",
    "baseline_brier",
}
PROBABILITIES = {"r1-1": (0.5, 0.3, 0.2), "r1-2": (0.2, 0.3, 0.5), "r2-1": (0.4, 0.4, 0.2), "r2-2": (0.6, 0.2, 0.2)}


def _results(statuses: dict[str, str] | None = None, kickoffs: dict[str, str | None] | None = None) -> pd.DataFrame:
    """Rodada 1 (07–08/03) e 2 (14–15/03) de 2099, mais duas temporadas de treino (synthetic)."""
    rows: list[dict[str, Any]] = [
        {"match_id": "r1-1", "round": 1, "match_date": "2099-03-07", "home_goals": 2, "away_goals": 0},
        {"match_id": "r1-2", "round": 1, "match_date": "2099-03-08", "home_goals": 1, "away_goals": 1},
        {"match_id": "r2-1", "round": 2, "match_date": "2099-03-14", "home_goals": 0, "away_goals": 1},
        {"match_id": "r2-2", "round": 2, "match_date": "2099-03-15", "home_goals": 3, "away_goals": 1},
    ]
    for row in rows:
        row.update(season=SEASON, status="finished", kickoff_utc=f"{row['match_date']}T22:00:00+00:00")
        status = (statuses or {}).get(row["match_id"])
        if status is not None:
            row.update(status=status, home_goals=None, away_goals=None)
        if kickoffs and row["match_id"] in kickoffs:
            row["kickoff_utc"] = kickoffs[row["match_id"]]
    training = [
        {
            "match_id": f"t{index}",
            "season": 2098,
            "round": 1,
            "match_date": "2098-05-01",
            "status": "finished",
            "home_goals": home,
            "away_goals": away,
            "kickoff_utc": None,
        }
        for index, (home, away) in enumerate([(1, 0), (1, 0), (0, 0), (0, 1)])
    ]
    frame = pd.DataFrame([*rows, *training])
    frame["match_date"] = pd.to_datetime(frame["match_date"])
    return frame


def _candidate(
    reference_date: str = "2099-03-06",
    generated_at: str = "2099-03-06T12:00:00+00:00",
    reconstructed: bool | None = False,
    model_version: str = "synthetic-model",
    season: int = SEASON,
    probabilities: dict[str, tuple[float, float, float]] | None = None,
    snapshot_id: int = 1,
) -> FrozenSnapshot:
    values = PROBABILITIES if probabilities is None else probabilities
    matches = [
        MatchPrediction.model_construct(match_id=match_id, p_home=home, p_draw=draw, p_away=away)
        for match_id, (home, draw, away) in values.items()
    ]
    snapshot = PredictionSnapshot.model_construct(
        season=season,
        reference_date=reference_date,
        generated_at=generated_at,
        is_synthetic=True,
        model=ModelInfo.model_construct(model_version=model_version, training_seasons=[2098]),
        matches=matches,
    )
    record = SnapshotRecord(
        snapshot_id, season, reference_date, generated_at, model_version, "synthetic", 10, reconstructed
    )
    return FrozenSnapshot(record, snapshot)


def _rounds(candidates: list[FrozenSnapshot], results: pd.DataFrame | None = None) -> list[dict[str, Any]]:
    document = build_track_record(candidates, _results() if results is None else results, SEASON, NOW)
    return [] if document is None else document["rounds"]


def test_log_loss_uses_the_frozen_probability_of_each_outcome() -> None:
    expected = -np.mean(np.log([0.5, 0.3]))
    assert _rounds([_candidate()])[0]["log_loss"] == pytest.approx(expected)


def test_brier_sums_the_three_outcomes() -> None:
    expected = np.mean([(0.5 - 1) ** 2 + 0.3**2 + 0.2**2, 0.2**2 + (0.3 - 1) ** 2 + 0.5**2])
    assert _rounds([_candidate()])[0]["brier"] == pytest.approx(expected)


def test_hit_rate_counts_the_most_likely_outcome() -> None:
    assert _rounds([_candidate()])[0]["hit_rate"] == pytest.approx(0.5)


def test_baseline_uses_training_season_frequencies() -> None:
    expected = -np.mean(np.log([0.5, 0.25]))
    assert _rounds([_candidate()])[0]["baseline_log_loss"] == pytest.approx(expected)


def test_round_carries_every_contract_field() -> None:
    assert set(_rounds([_candidate()])[0]) >= CONTRACT_ROUND_KEYS


def test_document_header_follows_the_contract() -> None:
    document = build_track_record([_candidate()], _results(), SEASON, NOW)
    assert document is not None and (document["season"], document["model_version"]) == (SEASON, "synthetic-model")


def test_reconstructed_snapshot_is_never_used() -> None:
    assert _rounds([_candidate(reconstructed=True)]) == []


def test_snapshot_without_reconstruction_flag_is_not_used() -> None:
    assert _rounds([_candidate(reconstructed=None)]) == []


def test_snapshot_generated_after_the_first_kickoff_is_not_used() -> None:
    late = _candidate(reference_date="2099-03-06", generated_at="2099-03-07T22:30:00+00:00")
    assert [row["round"] for row in _rounds([late])] == [2]


def test_snapshot_with_reference_date_on_round_day_is_not_used() -> None:
    on_round_day = _candidate(reference_date="2099-03-07", generated_at="2099-03-07T10:00:00+00:00")
    assert [row["round"] for row in _rounds([on_round_day])] == [2]


def test_unknown_kickoff_requires_a_snapshot_from_the_day_before_in_brasilia() -> None:
    results = _results(kickoffs={"r1-1": None, "r1-2": None})
    same_day = _candidate(reference_date="2099-03-06", generated_at="2099-03-07T04:00:00+00:00")
    assert [row["round"] for row in _rounds([same_day], results)] == [2]


def test_latest_eligible_snapshot_is_chosen_per_round() -> None:
    earlier = _candidate(reference_date="2099-03-05", generated_at="2099-03-05T12:00:00+00:00", snapshot_id=1)
    later = _candidate(reference_date="2099-03-13", generated_at="2099-03-13T12:00:00+00:00", snapshot_id=2)
    assert [row["reference_date"] for row in _rounds([earlier, later])] == ["2099-03-05", "2099-03-13"]


def test_match_without_score_is_left_out_and_marks_the_round_partial() -> None:
    row = _rounds([_candidate()], _results(statuses={"r1-2": "scheduled"}))[0]
    assert (row["n_matches"], row["partial"]) == (1, True)


def test_off_season_without_finished_matches_produces_no_document() -> None:
    every_match = {match_id: "scheduled" for match_id in PROBABILITIES}
    assert build_track_record([_candidate()], _results(statuses=every_match), SEASON, NOW) is None


def test_no_snapshot_produces_no_document() -> None:
    assert build_track_record([], _results(), SEASON, NOW) is None


def test_match_missing_from_the_frozen_snapshot_is_not_counted() -> None:
    partial_snapshot = _candidate(probabilities={"r1-1": (0.5, 0.3, 0.2)})
    assert _rounds([partial_snapshot])[0]["n_matches"] == 1


def test_rounds_of_an_older_model_version_are_dropped() -> None:
    old = _candidate(reference_date="2099-03-05", generated_at="2099-03-05T12:00:00+00:00", model_version="old")
    new = _candidate(reference_date="2099-03-13", generated_at="2099-03-13T12:00:00+00:00", snapshot_id=2)
    assert [row["round"] for row in _rounds([old, new])] == [2]


def test_snapshot_of_another_season_is_refused() -> None:
    with pytest.raises(TrackRecordError):
        build_track_record([_candidate(season=2098)], _results(), SEASON, NOW)


def test_invalid_probabilities_are_refused() -> None:
    broken = _candidate(probabilities={"r1-1": (0.5, 0.5, 0.5)})
    with pytest.raises(TrackRecordError):
        build_track_record([broken], _results(), SEASON, NOW)


class _FakeStore:
    def __init__(self, candidates: list[FrozenSnapshot]) -> None:
        self.candidates = {candidate.record.snapshot_id: candidate for candidate in candidates}

    def list_records(self, season: int | None = None) -> list[SnapshotRecord]:
        return [candidate.record for candidate in self.candidates.values() if candidate.record.season == season]

    def load(self, snapshot_id: int) -> PredictionSnapshot:
        return self.candidates[snapshot_id].snapshot


def test_export_writes_the_document_under_api_models(tmp_path: Path) -> None:
    path = export_track_record(cast(SnapshotStore, _FakeStore([_candidate()])), _results(), SEASON, tmp_path, NOW)
    assert path is not None and json.loads(path.read_text(encoding="utf-8"))["season"] == SEASON


def test_export_without_rounds_removes_a_stale_file(tmp_path: Path) -> None:
    stale = tmp_path / "api/models/track-record.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}", encoding="utf-8")
    export_track_record(cast(SnapshotStore, _FakeStore([])), _results(), SEASON, tmp_path, NOW)
    assert not stale.exists()
