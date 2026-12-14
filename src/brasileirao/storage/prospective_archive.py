"""Registro prospectivo das previsões publicadas (ADR-0018, pendência 2): manifesto, pastas e gravação sem sobrescrita.

Layout, relativo à raiz do registro (no futuro, um repositório privado; aqui, qualquer pasta):

    {competition}/{season}/round-{round:02d}/{generated_at:%Y%m%dT%H%M%SZ}-{model_role}-{kind}/
        manifest.json
        <arquivos exportados, exatamente como publicados>

Cada gravação é uma pasta nova. Gravar um caminho que já existe levanta `ArchiveExistsError`, mesmo com conteúdo
idêntico ou com a pasta vazia (`ArchiveEmptyDirectoryError`): correção vira gravação nova com `supersedes`. A pasta é
montada num diretório temporário irmão; o caminho final é reservado com `mkdir` exclusivo e só recebe o conteúdo com
um `rename` atômico no fim. O leitor confere o SHA-256 de cada arquivo e escolhe, por rodada, o snapshot elegível
pelas 3 regras de `exports/round_eligibility.py`, a mesma fonte do `track_record`. O contrato está em
`docs/architecture/prospective-registry.md`.

Erros: tudo o que este módulo levanta herda de `ProspectiveArchiveError`. Contrato quebrado é `ArchiveError`
(`ValueError`); manifesto ilegível ou malformado, `ArchiveManifestError`; arquivo alterado ou faltando,
`ArchiveIntegrityError`; caminho já ocupado, `ArchiveExistsError` (`FileExistsError`); falha de disco ou de
permissão, `ArchiveIOError` (`OSError` e `ArchiveError`), com a exceção original encadeada.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from brasileirao.exports.round_eligibility import eligible_by_round, is_eligible

MANIFEST_NAME = "manifest.json"
MANIFEST_SCHEMA_VERSION = "1.0"
MODEL_ROLES = ("published", "shadow")
KINDS = ("official", "daily")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ProspectiveArchiveError(Exception):
    """Base de todos os erros do registro prospectivo."""


class ArchiveError(ProspectiveArchiveError, ValueError):
    """Gravação ou manifesto que quebraria o contrato do registro."""


class ArchiveExistsError(ProspectiveArchiveError, FileExistsError):
    """O caminho da gravação já existe; o registro nunca sobrescreve."""


class ArchiveEmptyDirectoryError(ArchiveExistsError):
    """O caminho da gravação existe como pasta vazia; não é reaproveitado.

    `in_progress` separa os dois casos: `True` quando outra gravação reservou a pasta e ainda está escrevendo (a pasta
    temporária dela, `.tmp-<destino>-<uuid>`, existe e foi mexida há menos de `RESERVATION_STALE_AFTER_SECONDS`);
    `False` quando a pasta ficou esquecida (sem temporária ao lado, ou com temporária antiga de processo que morreu).
    """

    def __init__(self, message: str, in_progress: bool) -> None:
        super().__init__(message)
        self.in_progress = in_progress


class ArchiveIntegrityError(ArchiveError):
    """Arquivo gravado cujo SHA-256 não confere com o manifesto, arquivo faltando ou pasta de gravação sem manifesto."""


class ArchiveManifestError(ArchiveError):
    """Manifesto ilegível (JSON inválido) ou com campos faltando, sobrando ou de tipo errado."""


class ArchiveIOError(OSError, ArchiveError):
    """Falha de disco ou de permissão ao gravar ou ler o registro (a exceção original fica em `__cause__`)."""


__all__ = [
    "ArchiveEmptyDirectoryError",
    "ArchiveError",
    "ArchiveExistsError",
    "ArchiveIOError",
    "ArchiveIntegrityError",
    "ArchiveManifest",
    "ArchiveManifestError",
    "ArchivedSnapshot",
    "ProspectiveArchive",
    "ProspectiveArchiveError",
    "eligible_by_round",
    "is_eligible",
    "sha256_hex",
]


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
    def from_json(cls, document: Any) -> ArchiveManifest:
        """Manifesto a partir do JSON lido; qualquer problema vira `ArchiveManifestError`."""
        if not isinstance(document, Mapping):
            raise ArchiveManifestError("o manifesto precisa ser um objeto JSON")
        if document.get("schema_version") != MANIFEST_SCHEMA_VERSION:
            raise ArchiveManifestError(f"schema_version desconhecido: {document.get('schema_version')!r}")
        if document.get("reconstructed") is not False:
            raise ArchiveManifestError("manifesto sem reconstructed=false explícito")
        missing = sorted(_REQUIRED_FIELDS - set(document))
        unknown = sorted(set(document) - _KNOWN_FIELDS)
        if missing or unknown:
            raise ArchiveManifestError(f"campos faltando {missing} ou desconhecidos {unknown}")
        _check_types(document)
        values = dict(document)
        try:
            values["reference_date"] = date.fromisoformat(document["reference_date"])
            values["generated_at"] = datetime.fromisoformat(document["generated_at"].replace("Z", "+00:00"))
            return cls(**values)
        except ArchiveManifestError:
            raise
        except (ArchiveError, ValueError, TypeError) as error:
            raise ArchiveManifestError(f"manifesto inválido: {error}") from error


_REQUIRED_FIELDS = frozenset(
    {
        "competition",
        "season",
        "round",
        "reference_date",
        "generated_at",
        "model_version",
        "data_version",
        "seed",
        "files",
        "reconstructed",
        "schema_version",
    }
)
_KNOWN_FIELDS = frozenset(field_name for field_name in ArchiveManifest.__dataclass_fields__)
_FIELD_TYPES: dict[str, tuple[type, ...]] = {
    "competition": (str,),
    "season": (int,),
    "round": (int,),
    "reference_date": (str,),
    "generated_at": (str,),
    "model_version": (str,),
    "data_version": (str,),
    "seed": (int,),
    "files": (dict,),
    "model_role": (str,),
    "kind": (str,),
    "n_simulations": (int, type(None)),
    "input_hashes": (dict,),
    "code_commit": (str, type(None)),
    "run_id": (str, type(None)),
    "supersedes": (str, type(None)),
    "reconstructed": (bool,),
    "schema_version": (str,),
}


def _check_types(document: Mapping[str, Any]) -> None:
    for name, value in document.items():
        expected = _FIELD_TYPES[name]
        if isinstance(value, bool) and bool not in expected:
            raise ArchiveManifestError(f"{name}: booleano onde se esperava {expected}")
        if not isinstance(value, expected):
            raise ArchiveManifestError(f"{name}: tipo {type(value).__name__}, esperado {expected}")
    for name in ("files", "input_hashes"):
        mapping = document.get(name, {})
        if not all(isinstance(key, str) and isinstance(value, str) for key, value in mapping.items()):
            raise ArchiveManifestError(f"{name}: só nomes e SHA-256 em texto")


RESERVATION_STALE_AFTER_SECONDS = 600


def _staging_prefix(target: Path) -> str:
    """Prefixo da pasta temporária de uma gravação: o nome do destino marca a reserva em andamento."""
    return f".tmp-{target.name}-"


def _active_staging(target: Path, own_staging: Path | None, now: float) -> Path | None:
    """Pasta temporária de outra gravação para o mesmo destino, mexida há menos de `RESERVATION_STALE_AFTER_SECONDS`."""
    try:
        siblings = sorted(target.parent.glob(f"{_staging_prefix(target)}*"))
    except OSError:
        return None
    for sibling in siblings:
        if own_staging is not None and sibling == own_staging:
            continue
        try:
            age = now - sibling.stat().st_mtime
        except OSError:
            continue
        if age < RESERVATION_STALE_AFTER_SECONDS:
            return sibling
    return None


def _exists_error(target: Path, relative: Path, own_staging: Path | None = None) -> ArchiveExistsError:
    try:
        empty = target.is_dir() and not any(target.iterdir())
    except OSError:
        empty = False
    if not empty:
        return ArchiveExistsError(f"gravação já existe: {relative}")
    if _active_staging(target, own_staging, time.time()) is not None:
        return ArchiveEmptyDirectoryError(
            f"gravação em andamento no mesmo caminho: {relative} (outra gravação reservou a pasta e ainda está "
            "escrevendo; não remova a pasta)",
            in_progress=True,
        )
    return ArchiveEmptyDirectoryError(
        f"pasta vazia esquecida no caminho da gravação: {relative} (resto de gravação interrompida ou criação manual; "
        "remova-a à mão)",
        in_progress=False,
    )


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
        relative = manifest.relative_path
        target = self.root / relative
        if target.exists():
            raise _exists_error(target, relative)
        staging = target.parent / f"{_staging_prefix(target)}{uuid.uuid4().hex}"
        claimed = False
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            staging.mkdir()
            for name, content in files.items():
                _write_new(staging / name, content)
            manifest_bytes = json.dumps(manifest.to_json(), ensure_ascii=False, indent=1).encode("utf-8") + b"\n"
            _write_new(staging / MANIFEST_NAME, manifest_bytes)
            _fsync_directory(staging)
            try:
                target.mkdir()
            except FileExistsError:
                raise _exists_error(target, relative, staging) from None
            claimed = True
            staging.rename(target)
            claimed = False
            _fsync_directory(target.parent)
        except ProspectiveArchiveError:
            raise
        except OSError as error:
            if error.errno in (errno.EEXIST, errno.ENOTEMPTY):
                raise ArchiveExistsError(f"gravação já existe: {relative}") from error
            raise ArchiveIOError(
                error.errno, f"falha de E/S ao gravar {relative}: {error.strerror or error}"
            ) from error
        finally:
            _cleanup(staging, target if claimed else None)
        return target

    def entries(
        self, competition: str, season: int, model_role: str = "published", verify: bool = True
    ) -> list[ArchivedSnapshot]:
        """Gravações da temporada com o papel pedido; pasta temporária de gravação interrompida fica fora."""
        season_dir = self.root / competition / str(season)
        found: list[ArchivedSnapshot] = []
        if verify:
            _check_recording_folders(season_dir)
        for manifest_path in sorted(season_dir.glob(f"round-*/*/{MANIFEST_NAME}")):
            if manifest_path.parent.name.startswith(".tmp-"):
                continue
            manifest = _read_manifest(manifest_path)
            if manifest.model_role != model_role:
                continue
            if manifest.relative_path != manifest_path.parent.relative_to(self.root):
                raise ArchiveIntegrityError(f"manifesto fora do caminho esperado: {manifest_path}")
            entry = ArchivedSnapshot(manifest, manifest_path.parent)
            if verify:
                entry.verify()
            found.append(entry)
        return found


def _cleanup(staging: Path, claimed: Path | None) -> None:
    """Remove a pasta temporária e a reserva vazia; falha de limpeza não esconde o erro original."""
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    if claimed is not None:
        with contextlib.suppress(OSError):
            claimed.rmdir()


def _read_manifest(manifest_path: Path) -> ArchiveManifest:
    try:
        text = manifest_path.read_text(encoding="utf-8")
    except OSError as error:
        raise ArchiveIOError(error.errno, f"falha de E/S ao ler {manifest_path}: {error.strerror or error}") from error
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        raise ArchiveManifestError(f"JSON inválido em {manifest_path}: {error}") from error
    try:
        return ArchiveManifest.from_json(document)
    except ArchiveManifestError as error:
        raise ArchiveManifestError(f"{manifest_path}: {error}") from error


def _check_recording_folders(season_dir: Path) -> None:
    """Pasta de gravação com arquivos e sem manifesto é corrupção; pasta vazia (reserva interrompida) é ignorada."""
    for folder in sorted(season_dir.glob("round-*/*")):
        if not folder.is_dir() or folder.name.startswith(".tmp-") or (folder / MANIFEST_NAME).exists():
            continue
        if any(folder.iterdir()):
            raise ArchiveIntegrityError(f"pasta de gravação sem manifesto: {folder}")


@dataclass(frozen=True)
class ArchivedSnapshot:
    manifest: ArchiveManifest
    path: Path

    @property
    def reconstructed(self) -> bool:
        return self.manifest.reconstructed

    @property
    def reference_date(self) -> date:
        return self.manifest.reference_date

    @property
    def generated_at(self) -> datetime:
        return self.manifest.generated_at

    def read(self, name: str) -> bytes:
        if name not in self.manifest.files:
            raise ArchiveError(f"arquivo fora do manifesto: {name!r}")
        try:
            content = (self.path / name).read_bytes()
        except FileNotFoundError as error:
            raise ArchiveIntegrityError(f"arquivo faltando: {self.path / name}") from error
        except OSError as error:
            raise ArchiveIOError(
                error.errno, f"falha de E/S ao ler {self.path / name}: {error.strerror or error}"
            ) from error
        if sha256_hex(content) != self.manifest.files[name]:
            raise ArchiveIntegrityError(f"SHA-256 não confere: {self.path / name}")
        return content

    def verify(self) -> None:
        for name in self.manifest.files:
            if not (self.path / name).is_file():
                raise ArchiveIntegrityError(f"arquivo faltando: {self.path / name}")
            self.read(name)
