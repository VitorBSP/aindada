"""Pacotes de evidência versionados da ponte AInda dá? → MitaAI e comparação por tolerância numérica.

Um pacote é uma pasta imutável `<raiz>/packages/<package_id>/` com tabelas Parquet e um `manifest.json`. O gerador
nunca sobrescreve: se a pasta já existe, falha antes de escrever qualquer arquivo. A escrita é feita numa pasta
temporária ao lado e só vira o pacote no fim (renomeação), então uma falha não deixa pacote pela metade.

O SHA-256 dos bytes muda com ruído de ponto flutuante (por exemplo, o motor recalculado em outra máquina) sem que
nenhuma probabilidade mude de verdade. Por isso a comparação entre duas versões classifica a diferença:

- `identical`: mesmas chaves, colunas, tipos e valores exatamente iguais;
- `numeric_noise`: só colunas de ponto flutuante diferem, e nenhuma diferença absoluta passa de `noise_tolerance`
  (padrão 1e-11);
- `drift`: algum valor difere acima da tolerância, ou um valor não numérico (texto, inteiro, nulo) mudou;
- `structural`: linhas, chaves, colunas ou tipos diferentes.

Este módulo não define nem altera o schema de nenhuma tabela: ele empacota e compara o que o exportador produz.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

EVIDENCE_FORMAT_VERSION = "1.0"
NOISE_TOLERANCE = 1e-11
DRIFT_REPORT_TOLERANCE = 1e-9
STATUS_ORDER = ("identical", "numeric_noise", "drift", "structural")
MANIFEST_NAME = "manifest.json"


class EvidenceError(RuntimeError):
    pass


class EvidenceExistsError(EvidenceError, FileExistsError):
    pass


@dataclass(frozen=True)
class EvidenceTable:
    name: str
    frame: pd.DataFrame
    key_columns: tuple[str, ...]
    run_metadata_columns: tuple[str, ...] = ()


def worst_status(statuses: Iterable[str]) -> str:
    ranked = [STATUS_ORDER.index(status) for status in statuses]
    return STATUS_ORDER[max(ranked)] if ranked else "identical"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_frame(frame: pd.DataFrame, key_columns: Sequence[str]) -> pd.DataFrame:
    """Mesma tabela, linhas ordenadas pelas chaves (a ordem das colunas é a do schema e não muda)."""
    missing = [column for column in key_columns if column not in frame.columns]
    if missing:
        raise EvidenceError(f"colunas-chave ausentes: {missing}")
    if frame.duplicated(subset=list(key_columns)).any():
        raise EvidenceError(f"chave {list(key_columns)} repetida")
    return frame.sort_values(list(key_columns), kind="mergesort").reset_index(drop=True)


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    import pyarrow as pa  # noqa: PLC0415
    import pyarrow.parquet as pq  # noqa: PLC0415

    table = pa.Table.from_pandas(frame, preserve_index=False)
    pq.write_table(table, path, compression="zstd", write_statistics=True)


def _environment() -> dict[str, str]:
    import pyarrow as pa  # noqa: PLC0415

    return {"python": platform.python_version(), "pandas": pd.__version__, "pyarrow": pa.__version__}


def _column_types(frame: pd.DataFrame) -> list[dict[str, str]]:
    return [{"name": str(column), "dtype": str(dtype)} for column, dtype in frame.dtypes.items()]


def write_evidence_package(
    root: Path,
    package_id: str,
    tables: Sequence[EvidenceTable],
    metadata: Mapping[str, Any],
    created_at: datetime | None = None,
    noise_tolerance: float = NOISE_TOLERANCE,
) -> tuple[Path, dict[str, Any]]:
    """Grava `<root>/packages/<package_id>/` com uma tabela Parquet por entrada e o manifesto. Nunca sobrescreve."""
    if not package_id or "/" in package_id or package_id.startswith("."):
        raise EvidenceError(f"package_id inválido: {package_id!r}")
    packages_dir = root / "packages"
    destination = packages_dir / package_id
    if destination.exists():
        raise EvidenceExistsError(f"{destination} já existe: pacotes são imutáveis; gere um package_id novo")
    names = [table.name for table in tables]
    if len(set(names)) != len(names):
        raise EvidenceError(f"tabelas repetidas: {names}")
    packages_dir.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{package_id}.", dir=packages_dir))
    try:
        table_entries = []
        for table in tables:
            frame = canonical_frame(table.frame, table.key_columns)
            file_name = f"{table.name}.parquet"
            write_parquet(frame, staging / file_name)
            table_entries.append(
                {
                    "name": table.name,
                    "file": file_name,
                    "rows": len(frame),
                    "key_columns": list(table.key_columns),
                    "run_metadata_columns": list(table.run_metadata_columns),
                    "columns": _column_types(frame),
                    "sha256": sha256_of(staging / file_name),
                }
            )
        manifest = {
            "evidence_format_version": EVIDENCE_FORMAT_VERSION,
            "package_id": package_id,
            "created_at": (created_at or datetime.now(tz=UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "environment": _environment(),
            "comparison_policy": {
                "noise_tolerance": noise_tolerance,
                "drift_report_tolerance": DRIFT_REPORT_TOLERANCE,
                "note": (
                    "SHA-256 dos bytes muda com ruído de ponto flutuante; use compare-evidence para decidir se duas "
                    "versões têm o mesmo resultado"
                ),
            },
            **metadata,
            "tables": table_entries,
        }
        (staging / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=False) + "\n", encoding="utf-8"
        )
        if destination.exists():
            raise EvidenceExistsError(f"{destination} apareceu durante a gravação; nada foi sobrescrito")
        os.rename(staging, destination)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return destination, manifest


def read_manifest(package_dir: Path) -> dict[str, Any]:
    path = package_dir / MANIFEST_NAME
    if not path.exists():
        raise EvidenceError(f"{path} ausente")
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return payload


def read_table(package_dir: Path, name: str) -> pd.DataFrame:
    manifest = read_manifest(package_dir)
    entry = next((table for table in manifest["tables"] if table["name"] == name), None)
    if entry is None:
        raise EvidenceError(f"tabela {name} não está no manifesto de {package_dir}")
    return pd.read_parquet(package_dir / entry["file"])


def verify_package(package_dir: Path) -> list[str]:
    """Problemas encontrados (lista vazia = íntegro): arquivo ausente, SHA-256 ou contagem de linhas diferente."""
    manifest = read_manifest(package_dir)
    problems: list[str] = []
    for entry in manifest.get("tables", []):
        path = package_dir / entry["file"]
        if not path.exists():
            problems.append(f"{entry['name']}: arquivo {entry['file']} ausente")
            continue
        if sha256_of(path) != entry["sha256"]:
            problems.append(f"{entry['name']}: SHA-256 difere do manifesto")
        rows = len(pd.read_parquet(path))
        if rows != entry["rows"]:
            problems.append(f"{entry['name']}: {rows} linhas, manifesto diz {entry['rows']}")
    return problems


@dataclass
class TableComparison:
    name: str
    status: str
    reference_rows: int
    candidate_rows: int
    missing_keys: int = 0
    extra_keys: int = 0
    column_changes: list[str] = field(default_factory=list)
    max_abs_difference: dict[str, float] = field(default_factory=dict)
    values_above_noise: int = 0
    values_above_report_tolerance: int = 0
    changed_non_float: dict[str, int] = field(default_factory=dict)
    run_metadata_changes: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "reference_rows": self.reference_rows,
            "candidate_rows": self.candidate_rows,
            "missing_keys": self.missing_keys,
            "extra_keys": self.extra_keys,
            "column_changes": self.column_changes,
            "max_abs_difference": self.max_abs_difference,
            "values_above_noise": self.values_above_noise,
            "values_above_report_tolerance": self.values_above_report_tolerance,
            "changed_non_float": self.changed_non_float,
            "run_metadata_changes": self.run_metadata_changes,
        }


def _column_changes(reference: pd.DataFrame, candidate: pd.DataFrame) -> list[str]:
    changes = [f"removida: {column}" for column in reference.columns if column not in candidate.columns]
    changes += [f"nova: {column}" for column in candidate.columns if column not in reference.columns]
    for column in reference.columns:
        if column in candidate.columns and reference[column].dtype != candidate[column].dtype:
            changes.append(f"tipo: {column} {reference[column].dtype} → {candidate[column].dtype}")
    if not changes and list(reference.columns) != list(candidate.columns):
        changes.append("ordem das colunas")
    return changes


def compare_frames(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    key_columns: Sequence[str],
    name: str = "table",
    noise_tolerance: float = NOISE_TOLERANCE,
    run_metadata_columns: Sequence[str] = (),
) -> TableComparison:
    """Classifica a diferença entre duas versões da mesma tabela (chaves iguais, linha a linha).

    Colunas de metadado de execução (por exemplo, o instante em que a previsão foi gerada) mudam a cada execução:
    contam em `run_metadata_changes` e não entram no status.
    """
    keys = list(key_columns)
    comparison = TableComparison(name, "identical", len(reference), len(candidate))
    comparison.column_changes = _column_changes(reference, candidate)
    reference_keys = pd.MultiIndex.from_frame(reference[keys]) if keys else None
    candidate_keys = pd.MultiIndex.from_frame(candidate[keys]) if keys else None
    if (
        reference_keys is None
        or candidate_keys is None
        or reference_keys.has_duplicates
        or candidate_keys.has_duplicates
    ):
        comparison.column_changes.append("chave ausente ou repetida")
        comparison.status = "structural"
        return comparison
    comparison.missing_keys = int((~reference_keys.isin(candidate_keys)).sum())
    comparison.extra_keys = int((~candidate_keys.isin(reference_keys)).sum())
    if comparison.column_changes or comparison.missing_keys or comparison.extra_keys:
        comparison.status = "structural"
        return comparison
    aligned_reference = reference.set_index(keys).sort_index()
    aligned_candidate = candidate.set_index(keys).sort_index()
    statuses = ["identical"]
    for column in aligned_reference.columns:
        left, right = aligned_reference[column], aligned_candidate[column]
        if pd.api.types.is_float_dtype(left.dtype):
            left_values = left.to_numpy(dtype=np.float64)
            right_values = right.to_numpy(dtype=np.float64)
            left_null, right_null = np.isnan(left_values), np.isnan(right_values)
            null_mismatch = int((left_null != right_null).sum())
            both = ~left_null & ~right_null
            difference = np.abs(left_values[both] - right_values[both])
            max_difference = float(difference.max()) if difference.size else 0.0
            comparison.max_abs_difference[str(column)] = max_difference
            comparison.values_above_noise += int((difference > noise_tolerance).sum())
            comparison.values_above_report_tolerance += int((difference > DRIFT_REPORT_TOLERANCE).sum())
            if null_mismatch:
                comparison.changed_non_float[str(column)] = null_mismatch
                statuses.append("drift")
            elif max_difference > noise_tolerance:
                statuses.append("drift")
            elif max_difference > 0.0:
                statuses.append("numeric_noise")
        else:
            both_null = left.isna().to_numpy() & right.isna().to_numpy()
            same_value = (left == right).astype("boolean").fillna(False).to_numpy(dtype=bool)
            equal = same_value | both_null
            changed = int((~equal).sum())
            if changed and column in run_metadata_columns:
                comparison.run_metadata_changes[str(column)] = changed
            elif changed:
                comparison.changed_non_float[str(column)] = changed
                statuses.append("drift")
    comparison.status = worst_status(statuses)
    return comparison


def compare_packages(
    reference_dir: Path, candidate_dir: Path, noise_tolerance: float = NOISE_TOLERANCE
) -> dict[str, Any]:
    """Relatório auditável entre dois pacotes: status geral (o pior das tabelas) e o detalhe de cada tabela."""
    reference_manifest, candidate_manifest = read_manifest(reference_dir), read_manifest(candidate_dir)
    reference_tables = {entry["name"]: entry for entry in reference_manifest["tables"]}
    candidate_tables = {entry["name"]: entry for entry in candidate_manifest["tables"]}
    results: list[dict[str, Any]] = []
    for name in sorted(set(reference_tables) | set(candidate_tables)):
        if name not in reference_tables or name not in candidate_tables:
            side = "candidato" if name not in candidate_tables else "referência"
            results.append({"name": name, "status": "structural", "note": f"tabela ausente no {side}"})
            continue
        entry = reference_tables[name]
        if entry["sha256"] == candidate_tables[name]["sha256"]:
            results.append({"name": name, "status": "identical", "note": "mesmo SHA-256"})
            continue
        comparison = compare_frames(
            read_table(reference_dir, name),
            read_table(candidate_dir, name),
            entry["key_columns"],
            name,
            noise_tolerance,
            entry.get("run_metadata_columns", ()),
        )
        results.append(comparison.as_dict())
    return {
        "reference": reference_manifest["package_id"],
        "candidate": candidate_manifest["package_id"],
        "noise_tolerance": noise_tolerance,
        "drift_report_tolerance": DRIFT_REPORT_TOLERANCE,
        "status": worst_status(result["status"] for result in results),
        "tables": results,
    }


def package_id_for(
    producer: str, dataset: str, competition_id: str, seasons: Sequence[int], scope: str, at: datetime
) -> str:
    """`<produtor>_<conjunto>_<competição>_<temporada(s)>_<escopo>_<AAAAMMDDTHHMMSSZ>` (contrato da ponte, v0)."""
    span = f"{min(seasons)}" if len(set(seasons)) == 1 else f"{min(seasons)}-{max(seasons)}"
    stamp = at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{producer}_{dataset}_{competition_id}_{span}_{scope}_{stamp}"
