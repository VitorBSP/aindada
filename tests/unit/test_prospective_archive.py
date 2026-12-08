"""Registro prospectivo (ADR-0018, pendência 2). Dados sintéticos (synthetic), temporada 2099."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from brasileirao.exports.track_record import FrozenSnapshot, frozen_for_round, round_schedules
from brasileirao.storage import prospective_archive as archive_module
from brasileirao.storage.prospective_archive import (
    ArchiveError,
    ArchiveExistsError,
    ArchiveIntegrityError,
    ArchiveManifest,
    ProspectiveArchive,
    eligible_by_round,
    sha256_hex,
)
from brasileirao.storage.schema import PredictionSnapshot
from brasileirao.storage.snapshots import SnapshotRecord

SEASON = 2099
PAYLOAD = b'{"synthetic": true}\n'
REQUIRED_KEYS = {
    "season",
    "round",
    "reference_date",
    "generated_at",
    "model_version",
    "data_version",
    "seed",
    "files",
    "reconstructed",
}


def _record(
    archive: ProspectiveArchive,
    reference_date: str = "2099-03-06",
    generated_at: datetime = datetime(2099, 3, 6, 12, 0, tzinfo=UTC),
    files: dict[str, bytes] | None = None,
    round_number: int = 1,
    **optional: Any,
) -> Path:
    return archive.record(
        {"snapshot.json": PAYLOAD} if files is None else files,
        competition="serie-a",
        season=SEASON,
        round_number=round_number,
        reference_date=date.fromisoformat(reference_date),
        generated_at=generated_at,
        model_version="synthetic-model",
        data_version="synthetic-data",
        seed=2099,
        **optional,
    )


def _manifest(path: Path) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    return document


def _results() -> pd.DataFrame:
    """Rodada 1 (07–08/03, 1º pontapé 22h UTC) e rodada 2 (14–15/03) de 2099 (synthetic)."""
    rows = [
        ("r1-1", 1, "2099-03-07"),
        ("r1-2", 1, "2099-03-08"),
        ("r2-1", 2, "2099-03-14"),
        ("r2-2", 2, "2099-03-15"),
    ]
    frame = pd.DataFrame(
        [
            {
                "match_id": match_id,
                "season": SEASON,
                "round": round_number,
                "match_date": day,
                "status": "scheduled",
                "home_goals": None,
                "away_goals": None,
                "kickoff_utc": f"{day}T22:00:00+00:00",
            }
            for match_id, round_number, day in rows
        ]
    )
    frame["match_date"] = pd.to_datetime(frame["match_date"])
    return frame


def _chosen_dirs(archive: ProspectiveArchive) -> dict[int, str]:
    entries = archive.entries("serie-a", SEASON)
    return {
        round_number: entry.path.name
        for round_number, entry in eligible_by_round(entries, round_schedules(_results())).items()
    }


def test_manifest_carries_every_required_field(tmp_path: Path) -> None:
    assert set(_manifest(_record(ProspectiveArchive(tmp_path)))) >= REQUIRED_KEYS


def test_manifest_hashes_each_file(tmp_path: Path) -> None:
    assert _manifest(_record(ProspectiveArchive(tmp_path)))["files"] == {"snapshot.json": sha256_hex(PAYLOAD)}


def test_manifest_is_never_reconstructed(tmp_path: Path) -> None:
    assert _manifest(_record(ProspectiveArchive(tmp_path)))["reconstructed"] is False


def test_generated_at_is_stored_in_utc(tmp_path: Path) -> None:
    brasilia = datetime(2099, 3, 6, 9, 0, tzinfo=timezone(timedelta(hours=-3)))
    assert (
        _manifest(_record(ProspectiveArchive(tmp_path), generated_at=brasilia))["generated_at"]
        == "2099-03-06T12:00:00Z"
    )


def test_layout_follows_competition_season_round_and_timestamp(tmp_path: Path) -> None:
    path = _record(ProspectiveArchive(tmp_path))
    assert path.relative_to(tmp_path).as_posix() == "serie-a/2099/round-01/20990306T120000Z-published-official"


def test_recording_the_same_path_twice_is_refused_even_with_identical_content(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive)
    with pytest.raises(ArchiveExistsError):
        _record(archive)


def test_refused_second_recording_keeps_the_first_content(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    path = _record(archive)
    with pytest.raises(ArchiveExistsError):
        _record(archive, files={"snapshot.json": b"outro"})
    assert (path / "snapshot.json").read_bytes() == PAYLOAD


def test_failed_write_leaves_no_recording_and_no_temporary_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = archive_module._write_new

    def failing(path: Path, content: bytes) -> None:
        if path.name == "manifest.json":
            raise OSError("disco cheio (simulado)")
        original(path, content)

    monkeypatch.setattr(archive_module, "_write_new", failing)
    with pytest.raises(OSError):
        _record(ProspectiveArchive(tmp_path))
    assert [path.name for path in (tmp_path / "serie-a/2099/round-01").iterdir()] == []


def test_successful_write_leaves_no_temporary_folder(tmp_path: Path) -> None:
    _record(ProspectiveArchive(tmp_path))
    assert not list(tmp_path.rglob(".tmp-*"))


def test_reconstructed_recording_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ArchiveError):
        _record(ProspectiveArchive(tmp_path), reconstructed=True)


def test_naive_generated_at_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ArchiveError):
        _record(ProspectiveArchive(tmp_path), generated_at=datetime(2099, 3, 6, 12, 0))


@pytest.mark.parametrize("name", ["../fora.json", "manifest.json", "sub/arquivo.json", ".oculto"])
def test_unsafe_file_name_is_refused(tmp_path: Path, name: str) -> None:
    with pytest.raises(ArchiveError):
        _record(ProspectiveArchive(tmp_path), files={name: PAYLOAD})


def test_manifest_round_trips(tmp_path: Path) -> None:
    path = _record(ProspectiveArchive(tmp_path), n_simulations=10, supersedes="x")
    manifest = ArchiveManifest.from_json(_manifest(path))
    assert manifest.to_json() == _manifest(path)


def test_reader_refuses_a_tampered_file(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    path = _record(archive)
    (path / "snapshot.json").write_bytes(b"alterado")
    with pytest.raises(ArchiveIntegrityError):
        archive.entries("serie-a", SEASON)


def test_reader_skips_shadow_recordings_for_the_published_role(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive, model_role="shadow")
    assert archive.entries("serie-a", SEASON) == []


def test_latest_eligible_recording_is_chosen_per_round(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive, reference_date="2099-03-05", generated_at=datetime(2099, 3, 5, 12, tzinfo=UTC))
    _record(archive, reference_date="2099-03-06", generated_at=datetime(2099, 3, 6, 12, tzinfo=UTC))
    assert _chosen_dirs(archive)[1] == "20990306T120000Z-published-official"


def test_recording_with_reference_date_on_the_round_day_is_not_eligible(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive, reference_date="2099-03-07", generated_at=datetime(2099, 3, 7, 10, tzinfo=UTC))
    assert sorted(_chosen_dirs(archive)) == [2]


def test_recording_after_the_first_kickoff_is_not_eligible(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive, reference_date="2099-03-06", generated_at=datetime(2099, 3, 7, 22, 30, tzinfo=UTC))
    assert sorted(_chosen_dirs(archive)) == [2]


def test_reader_matches_the_track_record_choice(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    moments = [
        ("2099-03-05", datetime(2099, 3, 5, 12, tzinfo=UTC)),
        ("2099-03-06", datetime(2099, 3, 7, 22, 30, tzinfo=UTC)),
        ("2099-03-07", datetime(2099, 3, 7, 10, tzinfo=UTC)),
        ("2099-03-13", datetime(2099, 3, 13, 12, tzinfo=UTC)),
    ]
    for reference_date, generated_at in moments:
        _record(archive, reference_date=reference_date, generated_at=generated_at)
    entries = archive.entries("serie-a", SEASON)
    candidates = [
        FrozenSnapshot(
            SnapshotRecord(index, SEASON, reference_date, generated_at.isoformat(), "m", "d", 10, False),
            PredictionSnapshot.model_construct(season=SEASON),
        )
        for index, (reference_date, generated_at) in enumerate(moments)
    ]
    schedules = round_schedules(_results())
    expected = {
        schedule.round_number: (chosen.record.reference_date, chosen.generated_at)
        for schedule in schedules
        if (chosen := frozen_for_round(candidates, schedule)) is not None
    }
    found = {
        round_number: (entry.manifest.reference_date.isoformat(), entry.manifest.generated_at)
        for round_number, entry in eligible_by_round(entries, schedules).items()
    }
    assert found == expected
