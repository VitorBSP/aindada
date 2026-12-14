"""Registro prospectivo (ADR-0018, pendência 2). Dados sintéticos (synthetic), temporada 2099."""

from __future__ import annotations

import errno
import json
import os
import time
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from brasileirao.exports import round_eligibility
from brasileirao.exports import track_record as track_record_module
from brasileirao.exports.round_eligibility import EligibilityError, RoundSchedule
from brasileirao.exports.track_record import FrozenSnapshot, frozen_for_round, round_schedules
from brasileirao.storage import prospective_archive as archive_module
from brasileirao.storage.prospective_archive import (
    ArchivedSnapshot,
    ArchiveEmptyDirectoryError,
    ArchiveError,
    ArchiveExistsError,
    ArchiveIntegrityError,
    ArchiveIOError,
    ArchiveManifest,
    ArchiveManifestError,
    ProspectiveArchive,
    ProspectiveArchiveError,
    eligible_by_round,
    is_eligible,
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


# --- fonte única da elegibilidade (card #185) ---------------------------------------------------------------


def test_archive_uses_the_single_eligibility_rule() -> None:
    assert (archive_module.is_eligible, archive_module.eligible_by_round) == (
        round_eligibility.is_eligible,
        round_eligibility.eligible_by_round,
    )


def test_track_record_uses_the_single_selection() -> None:
    assert track_record_module.latest_eligible is round_eligibility.latest_eligible


def test_changing_the_single_rule_changes_both_readers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive)
    candidate = FrozenSnapshot(
        SnapshotRecord(1, SEASON, "2099-03-06", "2099-03-06T12:00:00+00:00", "m", "d", 10, False),
        PredictionSnapshot.model_construct(season=SEASON),
    )
    schedule = round_schedules(_results())[0]
    monkeypatch.setattr(round_eligibility, "is_eligible", lambda _recording, _schedule: False)
    assert (
        eligible_by_round(archive.entries("serie-a", SEASON), [schedule]),
        frozen_for_round([candidate], schedule),
    ) == (
        {},
        None,
    )


# --- bordas de horário e fuso -------------------------------------------------------------------------------


def _schedule(first_kickoff: datetime, first_day: str = "2099-03-07") -> RoundSchedule:
    return RoundSchedule(1, date.fromisoformat(first_day), first_kickoff, ("r1-1",))


def _entry(tmp_path: Path, generated_at: datetime, reference_date: str = "2099-03-06") -> ArchivedSnapshot:
    archive = ProspectiveArchive(tmp_path)
    _record(archive, reference_date=reference_date, generated_at=generated_at)
    return archive.entries("serie-a", SEASON)[0]


KICKOFF = datetime(2099, 3, 7, 22, 0, tzinfo=UTC)


def test_recording_one_microsecond_before_the_kickoff_is_eligible(tmp_path: Path) -> None:
    assert is_eligible(_entry(tmp_path, KICKOFF - timedelta(microseconds=1)), _schedule(KICKOFF))


def test_recording_exactly_at_the_kickoff_is_not_eligible(tmp_path: Path) -> None:
    assert not is_eligible(_entry(tmp_path, KICKOFF), _schedule(KICKOFF))


def test_kickoff_in_brasilia_time_is_compared_as_the_same_instant(tmp_path: Path) -> None:
    same_instant = KICKOFF.astimezone(timezone(timedelta(hours=-3)))
    assert not is_eligible(_entry(tmp_path, KICKOFF), _schedule(same_instant))


def test_recording_in_another_offset_one_second_earlier_is_eligible(tmp_path: Path) -> None:
    earlier = (KICKOFF - timedelta(seconds=1)).astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert is_eligible(_entry(tmp_path, earlier), _schedule(KICKOFF))


def test_reference_date_on_the_eve_is_eligible(tmp_path: Path) -> None:
    assert is_eligible(_entry(tmp_path, datetime(2099, 3, 6, 12, tzinfo=UTC)), _schedule(KICKOFF))


def test_reference_date_on_the_round_day_is_not_eligible(tmp_path: Path) -> None:
    entry = _entry(tmp_path, datetime(2099, 3, 7, 1, tzinfo=UTC), reference_date="2099-03-07")
    assert not is_eligible(entry, _schedule(KICKOFF))


def test_naive_kickoff_is_refused_instead_of_guessed(tmp_path: Path) -> None:
    with pytest.raises(EligibilityError):
        is_eligible(_entry(tmp_path, datetime(2099, 3, 6, 12, tzinfo=UTC)), _schedule(datetime(2099, 3, 7, 22, 0)))


def test_unknown_kickoff_uses_midnight_in_brasilia(tmp_path: Path) -> None:
    results = _results()
    results.loc[results["match_id"] == "r1-1", "kickoff_utc"] = None
    schedule = round_schedules(results)[0]
    assert schedule.first_kickoff == datetime(2099, 3, 7, 3, 0, tzinfo=UTC)


# --- erros tipados: manifesto inválido ----------------------------------------------------------------------


def _corrupt_manifest(tmp_path: Path, change: Any) -> ProspectiveArchive:
    archive = ProspectiveArchive(tmp_path)
    path = _record(archive)
    manifest_path = path / "manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_path.write_text(change(document), encoding="utf-8")
    return archive


@pytest.mark.parametrize(
    "change",
    [
        lambda document: "{ não é json",
        lambda document: json.dumps([document]),
        lambda document: json.dumps({key: value for key, value in document.items() if key != "seed"}),
        lambda document: json.dumps({**document, "campo_novo": 1}),
        lambda document: json.dumps({**document, "season": "2099"}),
        lambda document: json.dumps({**document, "seed": True}),
        lambda document: json.dumps({**document, "files": {"snapshot.json": 1}}),
        lambda document: json.dumps({**document, "reference_date": "06/03/2099"}),
        lambda document: json.dumps({**document, "generated_at": "2099-03-06T12:00:00"}),
        lambda document: json.dumps({**document, "schema_version": "9.9"}),
    ],
    ids=[
        "json",
        "nao-objeto",
        "campo-faltando",
        "campo-desconhecido",
        "tipo-texto",
        "booleano",
        "hash-nao-texto",
        "data-invalida",
        "sem-fuso",
        "schema",
    ],
)
def test_invalid_manifest_raises_a_typed_error(tmp_path: Path, change: Any) -> None:
    archive = _corrupt_manifest(tmp_path, change)
    with pytest.raises(ArchiveManifestError):
        archive.entries("serie-a", SEASON)


def test_manifest_error_names_the_file(tmp_path: Path) -> None:
    archive = _corrupt_manifest(tmp_path, lambda document: "{ não é json")
    with pytest.raises(ArchiveManifestError, match=r"manifest\.json"):
        archive.entries("serie-a", SEASON)


def test_manifest_error_is_still_an_archive_error(tmp_path: Path) -> None:
    archive = _corrupt_manifest(tmp_path, lambda document: "{ não é json")
    with pytest.raises(ArchiveError):
        archive.entries("serie-a", SEASON)


# --- erros tipados: pasta e E/S -----------------------------------------------------------------------------


def _target(archive: ProspectiveArchive) -> Path:
    return archive.root / "serie-a/2099/round-01/20990306T120000Z-published-official"


def test_pre_existing_empty_folder_is_refused_explicitly(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _target(archive).mkdir(parents=True)
    with pytest.raises(ArchiveEmptyDirectoryError):
        _record(archive)


def test_refused_empty_folder_stays_empty(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _target(archive).mkdir(parents=True)
    with pytest.raises(ArchiveExistsError):
        _record(archive)
    assert list(_target(archive).iterdir()) == []


def test_empty_folder_created_during_the_write_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A corrida citada no PR #61: a pasta final aparece vazia entre a conferência e a troca."""
    archive = ProspectiveArchive(tmp_path)
    original = archive_module._fsync_directory

    def creating_target(path: Path) -> None:
        original(path)
        if path.name.startswith(".tmp-"):
            _target(archive).mkdir()

    monkeypatch.setattr(archive_module, "_fsync_directory", creating_target)
    with pytest.raises(ArchiveEmptyDirectoryError):
        _record(archive)
    assert (list(_target(archive).iterdir()), list(tmp_path.rglob(".tmp-*"))) == ([], [])


def test_rename_failure_raises_an_io_error_and_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = ProspectiveArchive(tmp_path)

    def failing_rename(self: Path, target: Path) -> Path:
        raise OSError(errno.EIO, "falha de disco (simulada)")

    monkeypatch.setattr(Path, "rename", failing_rename)
    with pytest.raises(ArchiveIOError):
        _record(archive)
    assert [path.name for path in (tmp_path / "serie-a/2099/round-01").iterdir()] == []


def test_io_error_is_both_an_os_error_and_an_archive_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(path: Path, content: bytes) -> None:
        raise PermissionError(errno.EACCES, "sem permissão (simulado)")

    monkeypatch.setattr(archive_module, "_write_new", failing)
    with pytest.raises(ArchiveIOError) as raised:
        _record(ProspectiveArchive(tmp_path))
    error = raised.value
    assert (isinstance(error, OSError), isinstance(error, ArchiveError), error.errno, type(error.__cause__)) == (
        True,
        True,
        errno.EACCES,
        PermissionError,
    )


def test_unreadable_manifest_raises_an_io_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive)
    original = Path.read_text

    def failing_read(self: Path, *args: Any, **kwargs: Any) -> str:
        if self.name == "manifest.json":
            raise PermissionError(errno.EACCES, "sem permissão (simulado)")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", failing_read)
    with pytest.raises(ArchiveIOError):
        archive.entries("serie-a", SEASON)


def test_missing_file_raises_an_integrity_error(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    path = _record(archive)
    (path / "snapshot.json").unlink()
    with pytest.raises(ArchiveIntegrityError):
        archive.entries("serie-a", SEASON)


def test_recording_folder_with_files_and_no_manifest_is_corruption(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    folder = _target(archive)
    folder.mkdir(parents=True)
    (folder / "snapshot.json").write_bytes(PAYLOAD)
    with pytest.raises(ArchiveIntegrityError, match="sem manifesto"):
        archive.entries("serie-a", SEASON)


def test_left_over_empty_folder_is_skipped_by_the_reader(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _record(archive, generated_at=datetime(2099, 3, 6, 13, tzinfo=UTC))
    _target(archive).mkdir()
    assert len(archive.entries("serie-a", SEASON)) == 1


def test_missing_season_folder_reads_as_empty(tmp_path: Path) -> None:
    assert ProspectiveArchive(tmp_path).entries("serie-a", SEASON) == []


@pytest.mark.parametrize(
    "error",
    [
        ArchiveError,
        ArchiveExistsError,
        ArchiveEmptyDirectoryError,
        ArchiveIntegrityError,
        ArchiveManifestError,
        ArchiveIOError,
    ],
)
def test_every_archive_error_shares_one_base(error: type[Exception]) -> None:
    assert issubclass(error, ProspectiveArchiveError)


# --- reserva em andamento × pasta vazia esquecida (resíduo da ressalva 2 do PR #61) -------------------------


def _empty_target_error(archive: ProspectiveArchive) -> ArchiveEmptyDirectoryError:
    with pytest.raises(ArchiveEmptyDirectoryError) as raised:
        _record(archive)
    return raised.value


def _staging_sibling(archive: ProspectiveArchive, age_seconds: float = 0.0) -> Path:
    target = _target(archive)
    sibling = target.parent / f".tmp-{target.name}-outra-gravacao"
    sibling.mkdir(parents=True)
    moment = time.time() - age_seconds
    os.utime(sibling, (moment, moment))
    return sibling


def test_empty_folder_with_a_fresh_reservation_is_a_recording_in_progress(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _staging_sibling(archive)
    _target(archive).mkdir()
    assert _empty_target_error(archive).in_progress is True


def test_recording_in_progress_message_says_not_to_remove_the_folder(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _staging_sibling(archive)
    _target(archive).mkdir()
    message = str(_empty_target_error(archive))
    assert "em andamento" in message and "não remova" in message


def test_empty_folder_without_a_reservation_is_forgotten(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _target(archive).mkdir(parents=True)
    assert _empty_target_error(archive).in_progress is False


def test_forgotten_folder_message_says_to_remove_it(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _target(archive).mkdir(parents=True)
    message = str(_empty_target_error(archive))
    assert "esquecida" in message and "remova-a à mão" in message


def test_empty_folder_with_a_stale_reservation_is_forgotten(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    _staging_sibling(archive, age_seconds=archive_module.RESERVATION_STALE_AFTER_SECONDS + 60)
    _target(archive).mkdir()
    assert _empty_target_error(archive).in_progress is False


def test_reservation_for_another_path_does_not_count(tmp_path: Path) -> None:
    archive = ProspectiveArchive(tmp_path)
    target = _target(archive)
    target.parent.mkdir(parents=True)
    (target.parent / ".tmp-20990306T130000Z-published-official-outra").mkdir()
    target.mkdir()
    assert _empty_target_error(archive).in_progress is False


def test_own_staging_folder_is_not_mistaken_for_another_recording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = ProspectiveArchive(tmp_path)
    original = archive_module._fsync_directory

    def creating_target(path: Path) -> None:
        original(path)
        if path.name.startswith(".tmp-"):
            _target(archive).mkdir()

    monkeypatch.setattr(archive_module, "_fsync_directory", creating_target)
    assert _empty_target_error(archive).in_progress is False


def test_staging_folder_name_carries_the_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = ProspectiveArchive(tmp_path)
    seen: list[str] = []
    original = archive_module._fsync_directory

    def recording_names(path: Path) -> None:
        original(path)
        seen.append(path.name)

    monkeypatch.setattr(archive_module, "_fsync_directory", recording_names)
    _record(archive)
    assert seen[0].startswith(f".tmp-{_target(archive).name}-")


def test_second_writer_during_the_first_rename_sees_a_recording_in_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Corrida real: a segunda gravação chega depois da reserva da primeira e antes da troca."""
    archive = ProspectiveArchive(tmp_path)
    original_rename = Path.rename
    errors: list[ArchiveEmptyDirectoryError] = []

    def rename_after_a_competing_write(self: Path, target: Path) -> Path:
        if not errors:
            with pytest.raises(ArchiveEmptyDirectoryError) as raised:
                _record(archive)
            errors.append(raised.value)
        return original_rename(self, target)

    monkeypatch.setattr(Path, "rename", rename_after_a_competing_write)
    _record(archive)
    assert errors[0].in_progress is True


def test_first_writer_finishes_after_the_competing_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = ProspectiveArchive(tmp_path)
    original_rename = Path.rename
    competed: list[bool] = []

    def rename_after_a_competing_write(self: Path, target: Path) -> Path:
        if not competed:
            competed.append(True)
            with pytest.raises(ArchiveExistsError):
                _record(archive)
        return original_rename(self, target)

    monkeypatch.setattr(Path, "rename", rename_after_a_competing_write)
    path = _record(archive)
    assert (path / "snapshot.json").read_bytes() == PAYLOAD and not list(tmp_path.rglob(".tmp-*"))


@pytest.mark.parametrize("in_progress", [True, False])
def test_both_empty_folder_cases_are_still_exists_errors(tmp_path: Path, in_progress: bool) -> None:
    archive = ProspectiveArchive(tmp_path)
    if in_progress:
        _staging_sibling(archive)
    _target(archive).mkdir(parents=True, exist_ok=True)
    with pytest.raises(ArchiveExistsError):
        _record(archive)
