"""Registro prospectivo das previsões publicadas (ADR-0018, pendência 2): manifesto, pastas e gravação sem sobrescrita.

Layout, relativo à raiz do registro (no futuro, um repositório privado; aqui, qualquer pasta):

    {competition}/{season}/round-{round:02d}/{generated_at:%Y%m%dT%H%M%SZ}-{model_role}-{kind}/
        manifest.json
        <arquivos exportados, exatamente como publicados>

Cada gravação é uma pasta nova. Gravar um caminho que já existe levanta `ArchiveExistsError`, mesmo com conteúdo
idêntico: correção vira gravação nova com `supersedes`. A pasta é montada num diretório temporário irmão e só vira
definitiva com um `rename` atômico no fim. O leitor confere o SHA-256 de cada arquivo e escolhe, por rodada, o
snapshot elegível com as mesmas 3 regras do `track_record` (`exports/track_record.py`). O contrato está em
`docs/architecture/prospective-registry.md`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from brasileirao.exports.track_record import RoundSchedule

MANIFEST_NAME = "manifest.json"
MANIFEST_SCHEMA_VERSION = "1.0"
MODEL_ROLES = ("published", "shadow")
KINDS = ("official", "daily")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ArchiveError(ValueError):
    """Gravação ou manifesto que quebraria o contrato do registro."""


class ArchiveExistsError(FileExistsError):
    """O caminho da gravação já existe; o registro nunca sobrescreve."""


class ArchiveIntegrityError(ArchiveError):
    """Arquivo gravado cujo SHA-256 não confere com o manifesto (ou arquivo faltando)."""


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ArchiveError("generated_at precisa de fuso horário")
    return moment.astimezone(UTC)


@dataclass(frozen=True)
class ArchiveManifest:
    """Manifesto de uma gravação. `files` mapeia nome do arquivo → SHA-256 do conteúdo gravado."""

    competition: str
    season: int
    round: int
    reference_date: date
    generated_at: datetime
    model_version: str
    data_version: str
    seed: int
    files: Mapping[str, str]
    model_role: str = "published"
    kind: str = "official"
    n_simulations: int | None = None
    input_hashes: Mapping[str, str] = field(default_factory=dict)
    code_commit: str | None = None
    run_id: str | None = None
    supersedes: str | None = None
    reconstructed: bool = False
    schema_version: str = MANIFEST_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "generated_at", _utc(self.generated_at))
        if self.reconstructed is not False:
            raise ArchiveError("o registro prospectivo só aceita reconstructed=false")
        if not _SLUG.match(self.competition):
            raise ArchiveError(f"competição inválida: {self.competition!r}")
        if self.model_role not in MODEL_ROLES:
            raise ArchiveError(f"model_role inválido: {self.model_role!r}")
        if self.kind not in KINDS:
            raise ArchiveError(f"kind inválido: {self.kind!r}")
        if self.season < 1900 or self.round < 1:
            raise ArchiveError("temporada ou rodada inválida")
        if not self.model_version or not self.data_version:
            raise ArchiveError("model_version e data_version são obrigatórios")
        if not self.files:
            raise ArchiveError("a gravação precisa de pelo menos um arquivo")
        for name, digest in {**self.files, **self.input_hashes}.items():
            if not _SHA256.match(digest):
                raise ArchiveError(f"SHA-256 inválido para {name!r}")
        for name in self.files:
            if not _FILE_NAME.match(name) or name == MANIFEST_NAME:
                raise ArchiveError(f"nome de arquivo inválido: {name!r}")

    @property
    def relative_path(self) -> Path:
        stamp = self.generated_at.strftime("%Y%m%dT%H%M%SZ")
        return (
            Path(self.competition)
            / str(self.season)
            / f"round-{self.round:02d}"
            / f"{stamp}-{self.model_role}-{self.kind}"
        )

    def to_json(self) -> dict[str, Any]:
        document = asdict(self)
        document["reference_date"] = self.reference_date.isoformat()
        document["generated_at"] = self.generated_at.isoformat().replace("+00:00", "Z")
        document["files"] = dict(sorted(self.files.items()))
        document["input_hashes"] = dict(sorted(self.input_hashes.items()))
        return document

    @classmethod
    def from_json(cls, document: Mapping[str, Any]) -> ArchiveManifest:
        if document.get("schema_version") != MANIFEST_SCHEMA_VERSION:
            raise ArchiveError(f"schema_version desconhecido: {document.get('schema_version')!r}")
        if document.get("reconstructed") is not False:
            raise ArchiveError("manifesto sem reconstructed=false explícito")
        values = dict(document)
        values["reference_date"] = date.fromisoformat(str(document["reference_date"]))
        values["generated_at"] = datetime.fromisoformat(str(document["generated_at"]).replace("Z", "+00:00"))
        return cls(**values)


def _write_new(path: Path, content: bytes) -> None:
    with path.open("xb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class ProspectiveArchive:
    """Raiz do registro: grava pastas novas e lê os manifestos de volta."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def record(
        self,
        files: Mapping[str, bytes],
        *,
        competition: str,
        season: int,
        round_number: int,
        reference_date: date,
        generated_at: datetime,
        model_version: str,
        data_version: str,
        seed: int,
        **optional: Any,
    ) -> Path:
        """Grava os arquivos e o manifesto numa pasta nova; levanta `ArchiveExistsError` se ela já existir."""
        manifest = ArchiveManifest(
            competition=competition,
            season=season,
            round=round_number,
            reference_date=reference_date,
            generated_at=generated_at,
            model_version=model_version,
            data_version=data_version,
            seed=seed,
            files={name: sha256_hex(content) for name, content in files.items()},
            **optional,
        )
        target = self.root / manifest.relative_path
        if target.exists():
            raise ArchiveExistsError(f"gravação já existe: {manifest.relative_path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = target.parent / f".tmp-{uuid.uuid4().hex}"
        staging.mkdir()
        try:
            for name, content in files.items():
                _write_new(staging / name, content)
            manifest_bytes = json.dumps(manifest.to_json(), ensure_ascii=False, indent=1).encode("utf-8") + b"\n"
            _write_new(staging / MANIFEST_NAME, manifest_bytes)
            _fsync_directory(staging)
            if target.exists():
                raise ArchiveExistsError(f"gravação já existe: {manifest.relative_path}")
            staging.rename(target)
            _fsync_directory(target.parent)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        return target

    def entries(
        self, competition: str, season: int, model_role: str = "published", verify: bool = True
    ) -> list[ArchivedSnapshot]:
        """Gravações da temporada com o papel pedido; pasta temporária de gravação interrompida fica fora."""
        season_dir = self.root / competition / str(season)
        found: list[ArchivedSnapshot] = []
        for manifest_path in sorted(season_dir.glob(f"round-*/*/{MANIFEST_NAME}")):
            if manifest_path.parent.name.startswith(".tmp-"):
                continue
            manifest = ArchiveManifest.from_json(json.loads(manifest_path.read_text(encoding="utf-8")))
            if manifest.model_role != model_role:
                continue
            if manifest.relative_path != manifest_path.parent.relative_to(self.root):
                raise ArchiveIntegrityError(f"manifesto fora do caminho esperado: {manifest_path}")
            entry = ArchivedSnapshot(manifest, manifest_path.parent)
            if verify:
                entry.verify()
            found.append(entry)
        return found


@dataclass(frozen=True)
class ArchivedSnapshot:
    manifest: ArchiveManifest
    path: Path

    def read(self, name: str) -> bytes:
        if name not in self.manifest.files:
            raise ArchiveError(f"arquivo fora do manifesto: {name!r}")
        content = (self.path / name).read_bytes()
        if sha256_hex(content) != self.manifest.files[name]:
            raise ArchiveIntegrityError(f"SHA-256 não confere: {self.path / name}")
        return content

    def verify(self) -> None:
        for name in self.manifest.files:
            if not (self.path / name).is_file():
                raise ArchiveIntegrityError(f"arquivo faltando: {self.path / name}")
            self.read(name)


def is_eligible(entry: ArchivedSnapshot, schedule: RoundSchedule) -> bool:
    """As 3 regras do `track_record`: não reconstruído, referência antes do dia do 1º jogo e gravação antes do
    1º pontapé inicial."""
    manifest = entry.manifest
    return (
        manifest.reconstructed is False
        and manifest.reference_date < schedule.first_day
        and manifest.generated_at < schedule.first_kickoff
    )


def eligible_by_round(
    entries: Sequence[ArchivedSnapshot], schedules: Iterable[RoundSchedule]
) -> dict[int, ArchivedSnapshot]:
    """Por rodada, a última gravação elegível (maior `reference_date`, depois maior `generated_at`), como no
    `frozen_for_round`; rodada sem gravação elegível fica fora do dicionário."""
    chosen: dict[int, ArchivedSnapshot] = {}
    for schedule in schedules:
        eligible = [entry for entry in entries if is_eligible(entry, schedule)]
        if eligible:
            chosen[schedule.round_number] = max(
                eligible, key=lambda entry: (entry.manifest.reference_date, entry.manifest.generated_at)
            )
    return chosen
