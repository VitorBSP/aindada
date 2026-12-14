"""Produtor do `track-record.json` (card #82). Dados sintéticos (synthetic), temporada 2099."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest

from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import RatingParams
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.exports.round_eligibility import round_schedules
from brasileirao.exports.track_record import (
    ARCHIVE_COMPETITION,
    ARCHIVE_SNAPSHOT_FILE,
    FrozenSnapshot,
    TrackRecordError,
    build_track_record,
    export_track_record,
    export_track_record_from_archive,
    load_archive_candidates,
    load_candidates,
)
from brasileirao.pipeline import ModelConfig, build_snapshot
from brasileirao.prospective_run import snapshot_bytes
from brasileirao.storage.prospective_archive import ArchiveIntegrityError, ProspectiveArchive
from brasileirao.storage.schema import DataInfo, MatchPrediction, ModelInfo, PredictionSnapshot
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


# --- leitor do registro prospectivo (card #185): paridade com a loja SQLite ---------------------------------
# Snapshots completos, gerados pelo pipeline sobre a fixture sintética de 2032 (tests/fixtures/synthetic.py).

ARCHIVE_SEASON = 2032
ARCHIVE_NOW = datetime(2033, 1, 1, tzinfo=UTC)
ARCHIVE_ROUNDS = (27, 28, 29, 30)
ARCHIVE_CONFIG = ModelConfig("elo_attack_defense", RatingParams(), False, goal_dispersion=True)
ARCHIVE_DATA = DataInfo(
    source="synthetic-fixture",
    version="synthetic",
    license_status="synthetic",
    retrieved_at="2032-10-01T00:00:00",
    warnings=["dados sintéticos de teste"],
)


@pytest.fixture(scope="module")
def archived_snapshots(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, synthetic_registry: ClubRegistry
) -> list[PredictionSnapshot]:
    """Um snapshot na véspera de cada rodada, gravado ao meio-dia UTC da véspera (horário fixo, sem relógio)."""
    schedules = {
        schedule.round_number: schedule
        for schedule in round_schedules(synthetic_matches[synthetic_matches["season"] == ARCHIVE_SEASON])
    }
    snapshots = []
    for round_number in ARCHIVE_ROUNDS:
        eve = schedules[round_number].first_day - timedelta(days=1)
        snapshot = build_snapshot(
            synthetic_matches,
            ARCHIVE_SEASON,
            eve,
            100,
            5,
            synthetic_rules,
            synthetic_registry,
            ARCHIVE_CONFIG,
            ARCHIVE_DATA,
        )
        generated_at = datetime.combine(eve, datetime.min.time(), tzinfo=UTC) + timedelta(hours=12)
        snapshots.append(snapshot.model_copy(update={"generated_at": generated_at.isoformat()}))
    return snapshots


def _sources(
    tmp_path: Path, snapshots: list[PredictionSnapshot], round_numbers: tuple[int, ...] = ARCHIVE_ROUNDS
) -> tuple[SnapshotStore, ProspectiveArchive]:
    store = SnapshotStore(tmp_path / "snapshots.sqlite", include_research=True)
    archive = ProspectiveArchive(tmp_path / "registro")
    for round_number, snapshot in zip(round_numbers, snapshots, strict=True):
        store.save(snapshot, reconstructed=False)
        archive.record(
            {ARCHIVE_SNAPSHOT_FILE: snapshot_bytes(snapshot)},
            competition=ARCHIVE_COMPETITION,
            season=snapshot.season,
            round_number=round_number,
            reference_date=date.fromisoformat(snapshot.reference_date),
            generated_at=datetime.fromisoformat(snapshot.generated_at),
            model_version=snapshot.model.model_version,
            data_version=snapshot.data.version,
            seed=snapshot.seed,
        )
    return store, archive


def _both(tmp_path: Path, snapshots: list[PredictionSnapshot], matches: pd.DataFrame, **kwargs: Any) -> tuple[Any, Any]:
    store, archive = _sources(tmp_path, snapshots, **kwargs)
    from_store = build_track_record(load_candidates(store, ARCHIVE_SEASON), matches, ARCHIVE_SEASON, ARCHIVE_NOW)
    from_archive = build_track_record(
        load_archive_candidates(archive, ARCHIVE_SEASON), matches, ARCHIVE_SEASON, ARCHIVE_NOW
    )
    return from_store, from_archive


def test_archive_and_store_give_the_same_document(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    from_store, from_archive = _both(tmp_path, archived_snapshots, synthetic_matches)
    assert from_store is not None and from_archive == from_store


def test_parity_covers_every_recorded_round(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    _, from_archive = _both(tmp_path, archived_snapshots, synthetic_matches)
    assert [entry["round"] for entry in from_archive["rounds"]] == list(ARCHIVE_ROUNDS)


def test_archive_and_store_export_byte_identical_files(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    store, archive = _sources(tmp_path, archived_snapshots)
    from_store = export_track_record(store, synthetic_matches, ARCHIVE_SEASON, tmp_path / "loja", ARCHIVE_NOW)
    from_archive = export_track_record_from_archive(
        archive, synthetic_matches, ARCHIVE_SEASON, tmp_path / "arquivo", ARCHIVE_NOW
    )
    assert from_store is not None and from_archive is not None
    assert from_archive.read_bytes() == from_store.read_bytes()


def test_late_snapshot_falls_back_to_the_previous_one_in_both_readers(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    schedule = {
        item.round_number: item
        for item in round_schedules(synthetic_matches[synthetic_matches["season"] == ARCHIVE_SEASON])
    }[28]
    late = archived_snapshots[1].model_copy(update={"generated_at": schedule.first_kickoff.astimezone(UTC).isoformat()})
    snapshots = [archived_snapshots[0], late, *archived_snapshots[2:]]
    from_store, from_archive = _both(tmp_path, snapshots, synthetic_matches)
    round_28 = next(entry for entry in from_archive["rounds"] if entry["round"] == 28)
    assert from_archive == from_store and round_28["reference_date"] == archived_snapshots[0].reference_date


def test_parity_holds_with_offsets_other_than_utc(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    brasilia = timezone(timedelta(hours=-3))
    shifted = [
        snapshot.model_copy(
            update={"generated_at": datetime.fromisoformat(snapshot.generated_at).astimezone(brasilia).isoformat()}
        )
        for snapshot in archived_snapshots
    ]
    from_store, from_archive = _both(tmp_path, shifted, synthetic_matches)
    assert from_archive == from_store


def test_parity_holds_when_two_recordings_compete_for_a_round(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    later = archived_snapshots[0].model_copy(
        update={
            "generated_at": (
                datetime.fromisoformat(archived_snapshots[0].generated_at) + timedelta(hours=3)
            ).isoformat()
        }
    )
    snapshots = [archived_snapshots[0], later, *archived_snapshots[1:]]
    rounds = (ARCHIVE_ROUNDS[0], ARCHIVE_ROUNDS[0], *ARCHIVE_ROUNDS[1:])
    from_store, from_archive = _both(tmp_path, snapshots, synthetic_matches, round_numbers=rounds)
    assert from_archive == from_store


def test_empty_archive_gives_no_document(tmp_path: Path, synthetic_matches: pd.DataFrame) -> None:
    candidates = load_archive_candidates(ProspectiveArchive(tmp_path), ARCHIVE_SEASON)
    assert build_track_record(candidates, synthetic_matches, ARCHIVE_SEASON, ARCHIVE_NOW) is None


def test_archive_reader_skips_shadow_recordings(tmp_path: Path, archived_snapshots: list[PredictionSnapshot]) -> None:
    archive = ProspectiveArchive(tmp_path)
    snapshot = archived_snapshots[0]
    archive.record(
        {ARCHIVE_SNAPSHOT_FILE: snapshot_bytes(snapshot)},
        competition=ARCHIVE_COMPETITION,
        season=ARCHIVE_SEASON,
        round_number=ARCHIVE_ROUNDS[0],
        reference_date=date.fromisoformat(snapshot.reference_date),
        generated_at=datetime.fromisoformat(snapshot.generated_at),
        model_version="m+shadow-s0",
        data_version="synthetic",
        seed=1,
        model_role="shadow",
    )
    assert load_archive_candidates(archive, ARCHIVE_SEASON) == []


def test_archive_candidate_disagreeing_with_its_manifest_is_refused(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot]
) -> None:
    archive = ProspectiveArchive(tmp_path)
    snapshot = archived_snapshots[0]
    archive.record(
        {ARCHIVE_SNAPSHOT_FILE: snapshot_bytes(snapshot)},
        competition=ARCHIVE_COMPETITION,
        season=ARCHIVE_SEASON,
        round_number=1,
        reference_date=date.fromisoformat(snapshot.reference_date) - timedelta(days=1),
        generated_at=datetime.fromisoformat(snapshot.generated_at),
        model_version="m",
        data_version="synthetic",
        seed=1,
    )
    with pytest.raises(TrackRecordError, match="discordam"):
        load_archive_candidates(archive, ARCHIVE_SEASON)


def test_archive_recording_without_the_snapshot_file_is_refused(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    archive.record(
        {"outro.json": b"{}"},
        competition=ARCHIVE_COMPETITION,
        season=ARCHIVE_SEASON,
        round_number=1,
        reference_date=date(2032, 4, 1),
        generated_at=datetime(2032, 4, 1, 12, tzinfo=UTC),
        model_version="m",
        data_version="synthetic",
        seed=1,
    )
    with pytest.raises(TrackRecordError, match=r"predictions\.json"):
        load_archive_candidates(archive, ARCHIVE_SEASON)


def test_tampered_archive_snapshot_is_refused(
    tmp_path: Path, archived_snapshots: list[PredictionSnapshot], synthetic_matches: pd.DataFrame
) -> None:
    _, archive = _sources(tmp_path, archived_snapshots)
    next(archive.root.rglob(ARCHIVE_SNAPSHOT_FILE)).write_bytes(b"{}")
    with pytest.raises(ArchiveIntegrityError):
        load_archive_candidates(archive, ARCHIVE_SEASON)


def test_sqlite_reader_still_accepts_naive_timestamps_as_utc() -> None:
    naive = _candidate(generated_at="2099-03-06T12:00:00")
    assert naive.generated_at == datetime(2099, 3, 6, 12, tzinfo=UTC)


def test_frozen_snapshot_exposes_the_reconstruction_flag() -> None:
    assert (_candidate(reconstructed=None).reconstructed, _candidate().reconstructed) == (None, False)
