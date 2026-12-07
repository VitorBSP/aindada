"""Pacote Dados & Licença Editorial/B2B (card #86, `docs/architecture/editorial-data-package.md`).

O pacote leva só números próprios do modelo (probabilidades, pontos esperados, ratings) tirados de um
snapshot publicável. Nada de placar, tabela observada, horário ou identificador de fonte de terceiros
(ADR-0008, Decisão 3: nada é redistribuído em lote sem ADR próprio). A regra é de lista branca: cada
tabela tem as colunas declaradas aqui e nenhuma outra; o validador reprova qualquer coluna fora dela
e, por redundância, qualquer coluna da lista de campos proibidos.

Saída estática e versionada (R2/GitHub Pages, custo zero): uma pasta por edição com CSV e JSON de
cada tabela e um `manifest.json` com SHA-256, data da edição, limitações e atribuições.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from brasileirao.contracts import PUBLISHABLE_LICENSE_STATUSES, LicenseStatus
from brasileirao.storage.schema import MatchPrediction, PredictionSnapshot, TeamPrediction

PACKAGE_SCHEMA_VERSION = "0.1"
PRODUCT_NAME = "AInda dá?"
LICENSE_PENDING = "pending_owner_decision"
PROBABILITY_DIGITS = 4
METRIC_DIGITS = 2


class PackageTier(StrEnum):
    """Camadas do pacote. A licença de cada uma é decisão do dono (`LICENSE_PENDING` até lá)."""

    FREE_ATTRIBUTION = "free_attribution"
    EDITORIAL_LICENSE = "editorial_license"


# Campos de terceiros que nunca entram no pacote, mesmo que alguém os acrescente a uma lista branca.
FORBIDDEN_FIELDS = frozenset(
    {
        "home_goals",
        "away_goals",
        "home_score",
        "away_score",
        "score",
        "played",
        "wins",
        "draws",
        "losses",
        "goals_for",
        "goals_against",
        "goal_difference",
        "points",
        "current_points",
        "current_position",
        "position",
        "match_date",
        "kickoff_utc",
        "source_match_id",
        "match_id",
        "status",
        "red_cards",
        "yellow_cards",
        "score_probabilities",
    }
)

TEAM_SUMMARY_COLUMNS = (
    "club_id",
    "club_name",
    "expected_points",
    "points_interval_90_low",
    "points_interval_90_high",
    "expected_position",
    "title_probability",
    "top4_probability",
    "relegation_probability",
    "libertadores_probability_min",
    "libertadores_probability_max",
    "sudamericana_probability_min",
    "sudamericana_probability_max",
)
TEAM_DETAIL_COLUMNS = (
    "club_id",
    "expected_goals_for",
    "expected_goals_against",
    "elo_rating",
    "attack_rating",
    "defense_rating",
    *(f"position_{place:02d}_probability" for place in range(1, 21)),
)
MATCH_COLUMNS = (
    "match_key",
    "round",
    "home_club_id",
    "away_club_id",
    "home_win_probability",
    "draw_probability",
    "away_win_probability",
    "home_expected_goals",
    "away_expected_goals",
    "three_plus_goals_probability",
    "most_likely_score",
    "most_likely_score_probability",
)

TABLES_BY_TIER: Mapping[PackageTier, tuple[str, ...]] = {
    PackageTier.FREE_ATTRIBUTION: ("team_summary",),
    PackageTier.EDITORIAL_LICENSE: ("team_summary", "team_detail", "match_probabilities"),
}
COLUMNS_BY_TABLE: Mapping[str, tuple[str, ...]] = {
    "team_summary": TEAM_SUMMARY_COLUMNS,
    "team_detail": TEAM_DETAIL_COLUMNS,
    "match_probabilities": MATCH_COLUMNS,
}

LIMITATIONS = (
    "Probabilidades do modelo do AInda dá?, não previsões certas: eventos com 10% acontecem uma em cada dez vezes.",
    "Vagas na Libertadores e na Sul-Americana dependem de torneios externos e saem como faixa (mínimo e máximo "
    "entre os cenários), nunca como valor único.",
    "Sem placares, tabela observada, horários nem identificadores de terceiros; consulte a fonte oficial (CBF).",
    "Números de uma edição valem para a data da edição; não são atualizados retroativamente.",
)


class EditorialPackageError(ValueError):
    """O snapshot ou o pacote não cumpre as regras de publicação."""


@dataclass(frozen=True)
class PackageFile:
    path: str
    sha256: str
    bytes: int
    rows: int


@dataclass(frozen=True)
class EditorialPackage:
    manifest: dict[str, Any]
    files: dict[str, bytes]


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(float(value), digits)


def _team_summary(team: TeamPrediction) -> dict[str, Any]:
    return {
        "club_id": team.club_id,
        "club_name": team.name,
        "expected_points": _round(team.expected_points, METRIC_DIGITS),
        "points_interval_90_low": _round(team.points_interval_90[0], METRIC_DIGITS),
        "points_interval_90_high": _round(team.points_interval_90[1], METRIC_DIGITS),
        "expected_position": _round(team.expected_position, METRIC_DIGITS),
        "title_probability": _round(team.title, PROBABILITY_DIGITS),
        "top4_probability": _round(team.top4, PROBABILITY_DIGITS),
        "relegation_probability": _round(team.relegation, PROBABILITY_DIGITS),
        "libertadores_probability_min": _round(team.libertadores_total.min, PROBABILITY_DIGITS),
        "libertadores_probability_max": _round(team.libertadores_total.max, PROBABILITY_DIGITS),
        "sudamericana_probability_min": _round(team.sudamericana.min, PROBABILITY_DIGITS),
        "sudamericana_probability_max": _round(team.sudamericana.max, PROBABILITY_DIGITS),
    }


def _team_detail(team: TeamPrediction) -> dict[str, Any]:
    row: dict[str, Any] = {
        "club_id": team.club_id,
        "expected_goals_for": _round(team.expected_goals_for, METRIC_DIGITS),
        "expected_goals_against": _round(team.expected_goals_against, METRIC_DIGITS),
        "elo_rating": _round(team.ratings.elo, METRIC_DIGITS),
        "attack_rating": _round(team.ratings.attack, PROBABILITY_DIGITS),
        "defense_rating": _round(team.ratings.defense, PROBABILITY_DIGITS),
    }
    for place in range(1, 21):
        index = place - 1
        value = team.position_probabilities[index] if index < len(team.position_probabilities) else None
        row[f"position_{place:02d}_probability"] = _round(value, PROBABILITY_DIGITS)
    return row


def _match_row(match: MatchPrediction, season: int) -> dict[str, Any]:
    return {
        "match_key": f"brasileirao_serie_a:{season}:{match.home_id}:{match.away_id}",
        "round": match.round,
        "home_club_id": match.home_id,
        "away_club_id": match.away_id,
        "home_win_probability": _round(match.p_home, PROBABILITY_DIGITS),
        "draw_probability": _round(match.p_draw, PROBABILITY_DIGITS),
        "away_win_probability": _round(match.p_away, PROBABILITY_DIGITS),
        "home_expected_goals": _round(match.xg_home, METRIC_DIGITS),
        "away_expected_goals": _round(match.xg_away, METRIC_DIGITS),
        "three_plus_goals_probability": _round(match.p_three_plus_goals, PROBABILITY_DIGITS),
        "most_likely_score": match.most_likely_score,
        "most_likely_score_probability": _round(match.most_likely_score_probability, PROBABILITY_DIGITS),
    }


def _table_rows(table: str, snapshot: PredictionSnapshot) -> list[dict[str, Any]]:
    if table == "team_summary":
        return [_team_summary(team) for team in snapshot.teams]
    if table == "team_detail":
        return [_team_detail(team) for team in snapshot.teams]
    if table == "match_probabilities":
        pending = [match for match in snapshot.matches if match.status == "scheduled" and match.p_home is not None]
        return [_match_row(match, snapshot.season) for match in pending]
    raise EditorialPackageError(f"tabela desconhecida: {table}")


def _csv_bytes(columns: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: "" if row[column] is None else row[column] for column in columns})
    return buffer.getvalue().encode("utf-8")


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def upstream_attributions(snapshot: PredictionSnapshot) -> list[str]:
    """Texto exato de atribuição das fontes `licensed_with_attribution` (gate G4 do ADR-0008)."""
    texts = [source.attribution for source in snapshot.data.sources if source.attribution]
    return sorted(set(texts))


def check_snapshot_is_publishable(snapshot: PredictionSnapshot, allow_synthetic: bool = False) -> None:
    status = LicenseStatus(snapshot.data.license_status)
    if status not in PUBLISHABLE_LICENSE_STATUSES:
        raise EditorialPackageError(f"snapshot com licença {status.value}: não publicável (ADR-0008)")
    missing = [
        source.source_name
        for source in snapshot.data.sources
        if LicenseStatus(source.license_status) is LicenseStatus.LICENSED_WITH_ATTRIBUTION and not source.attribution
    ]
    if missing:
        raise EditorialPackageError(f"fontes sem texto de atribuição: {', '.join(missing)}")
    if snapshot.is_synthetic and not allow_synthetic:
        raise EditorialPackageError("snapshot sintético não vira pacote publicável")


def build_package(snapshot: PredictionSnapshot, tier: PackageTier, allow_synthetic: bool = False) -> EditorialPackage:
    """Pacote de uma edição (= `reference_date` do snapshot) na camada pedida."""
    check_snapshot_is_publishable(snapshot, allow_synthetic)
    files: dict[str, bytes] = {}
    entries: list[PackageFile] = []
    for table in TABLES_BY_TIER[tier]:
        columns = COLUMNS_BY_TABLE[table]
        rows = _table_rows(table, snapshot)
        for path, content in (
            (f"{table}.csv", _csv_bytes(columns, rows)),
            (f"{table}.json", _json_bytes([{column: row[column] for column in columns} for row in rows])),
        ):
            files[path] = content
            entries.append(PackageFile(path, _sha256(content), len(content), len(rows)))
    manifest: dict[str, Any] = {
        "package_schema_version": PACKAGE_SCHEMA_VERSION,
        "product": PRODUCT_NAME,
        "tier": tier.value,
        "license": LICENSE_PENDING,
        "edition_date": snapshot.reference_date,
        "season": snapshot.season,
        "generated_at": snapshot.generated_at,
        "is_synthetic": snapshot.is_synthetic,
        "model_version": snapshot.model.model_version,
        "data_version": snapshot.data.version,
        "seed": snapshot.seed,
        "n_simulations": snapshot.n_simulations,
        "attribution_required": True,
        "attribution": {
            "product": f"Probabilidades: {PRODUCT_NAME} (modelo próprio).",
            "upstream": upstream_attributions(snapshot),
        },
        "limitations": list(LIMITATIONS),
        "files": [entry.__dict__ for entry in entries],
    }
    return EditorialPackage(manifest=manifest, files=files)


def _columns_of(path: str, content: bytes) -> set[str]:
    if path.endswith(".csv"):
        header = content.decode("utf-8").splitlines()[0] if content else ""
        return set(header.split(",")) if header else set()
    rows = json.loads(content)
    return {key for row in rows for key in row}


def validate_package(package: EditorialPackage) -> list[str]:
    """Problemas do pacote; lista vazia quando ele pode ser publicado."""
    problems: list[str] = []
    manifest = package.manifest
    tier = PackageTier(manifest["tier"])
    allowed_tables = set(TABLES_BY_TIER[tier])
    listed = {entry["path"]: entry for entry in manifest.get("files", [])}
    if set(listed) != set(package.files):
        problems.append("arquivos do pacote diferem dos listados no manifesto")
    for path, content in package.files.items():
        table = path.rsplit(".", 1)[0]
        if table not in allowed_tables:
            problems.append(f"{path}: tabela fora da camada {tier.value}")
            continue
        entry = listed.get(path)
        if entry is not None and entry["sha256"] != _sha256(content):
            problems.append(f"{path}: SHA-256 não confere")
        columns = _columns_of(path, content)
        forbidden = columns & FORBIDDEN_FIELDS
        if forbidden:
            problems.append(f"{path}: campos proibidos de terceiros {sorted(forbidden)}")
        extra = columns - set(COLUMNS_BY_TABLE[table])
        if extra:
            problems.append(f"{path}: colunas fora da lista branca {sorted(extra)}")
    attribution = manifest.get("attribution") or {}
    if not manifest.get("attribution_required") or not attribution.get("product"):
        problems.append("manifesto sem atribuição obrigatória")
    if not manifest.get("edition_date"):
        problems.append("manifesto sem data da edição")
    if not manifest.get("limitations"):
        problems.append("manifesto sem limitações")
    return problems


def write_package(package: EditorialPackage, output_dir: Path) -> Path:
    """Grava `<saida>/<season>/<edition_date>/<tier>/`. Edição publicada é imutável: recusa sobrescrever."""
    problems = validate_package(package)
    if problems:
        raise EditorialPackageError("; ".join(problems))
    manifest = package.manifest
    if manifest["is_synthetic"]:
        raise EditorialPackageError("pacote sintético não é gravado como edição")
    edition_dir = output_dir / str(manifest["season"]) / str(manifest["edition_date"]) / str(manifest["tier"])
    if edition_dir.exists():
        raise FileExistsError(f"edição já gravada em {edition_dir}")
    edition_dir.mkdir(parents=True)
    for path, content in package.files.items():
        (edition_dir / path).write_bytes(content)
    (edition_dir / "manifest.json").write_bytes(_json_bytes(manifest))
    return edition_dir
