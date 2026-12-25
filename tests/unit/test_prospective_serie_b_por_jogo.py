"""Série B sem calendário (ADR-0024): gravação por estado dos dados e avaliação por jogo.

Usa a temporada 2032 do fixture SINTÉTICO (tests/fixtures/synthetic.py) com o regulamento da Série B."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from brasileirao.config import RatingParams
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.pipeline import ModelConfig
from brasileirao.prospective_run import (
    SERIE_B,
    ProspectiveRunError,
    SerieBRoundInputs,
    entries_by_model,
    record_serie_b_publication,
    serie_b_data_state,
    serie_b_forecast_by_match,
)
from brasileirao.serie_b.rules import load_serie_b_rules
from brasileirao.storage.prospective_archive import ArchiveExistsError, ProspectiveArchive

SEASON, SIMULATIONS, SEED = 2032, 200, 11


def _inputs(matches: pd.DataFrame, registry: ClubRegistry) -> SerieBRoundInputs:
    finished = matches[(matches["season"] == SEASON) & (matches["status"] == "finished")]
    sources = {
        "reference_date": finished["match_date"].max().date().isoformat(),
        "sources": [
            {
                "tag": "synthetic@1",
                "source_name": "synthetic",
                "version": "1",
                "origin": "tests/fixtures",
                "retrieved_at": "2032-10-01",
                "license_status": "verified_open",
                "license_name": "synthetic",
                "allowed_uses": ["public_display_derived"],
                "attribution": "dados sintéticos",
            }
        ],
    }
    rules = replace(load_serie_b_rules(2026), season=SEASON)
    return SerieBRoundInputs(
        matches, sources, rules, registry, ModelConfig("elo_attack_defense", RatingParams(), False)
    )


def _first_scheduled(matches: pd.DataFrame) -> pd.Series:
    season_matches = matches[(matches["season"] == SEASON) & (matches["status"] == "scheduled")]
    return season_matches.sort_values("match_date").iloc[0]


def _finish(matches: pd.DataFrame, match_id: str) -> pd.DataFrame:
    """Encerra um jogo SINTÉTICO com placar 1 x 0."""
    updated = matches.copy()
    row = updated["match_id"] == match_id
    updated.loc[row, ["home_goals", "away_goals"]] = [1, 0]
    updated.loc[row, "status"] = "finished"
    return updated


@pytest.fixture(scope="module")
def two_publications(
    tmp_path_factory: pytest.TempPathFactory, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> tuple[Path, Path, Path, str, pd.DataFrame]:
    root = tmp_path_factory.mktemp("serie-b-por-jogo")
    first_inputs = _inputs(synthetic_matches, synthetic_registry)
    first = record_serie_b_publication(ProspectiveArchive(root), first_inputs, SEASON, SIMULATIONS, SEED)
    played = _first_scheduled(synthetic_matches)
    later_matches = _finish(synthetic_matches, str(played["match_id"]))
    later_inputs = replace(
        _inputs(later_matches, synthetic_registry),
        sources={**first_inputs.sources, "reference_date": played["match_date"].date().isoformat()},
    )
    second = record_serie_b_publication(ProspectiveArchive(root), later_inputs, SEASON, SIMULATIONS, SEED)
    return root, first, second, str(played["match_id"]), later_matches


def test_round_field_is_the_data_state(two_publications: tuple, synthetic_matches: pd.DataFrame) -> None:
    root, first, _, _, _ = two_publications
    entry = next(e for e in ProspectiveArchive(root).entries(SERIE_B, SEASON) if e.path == first)
    assert entry.manifest.round == serie_b_data_state(synthetic_matches, SEASON)


def test_new_finished_match_moves_the_state_by_one(two_publications: tuple) -> None:
    root, first, second, _, _ = two_publications
    rounds = {e.path: e.manifest.round for e in ProspectiveArchive(root).entries(SERIE_B, SEASON)}
    assert rounds[second] == rounds[first] + 1


def test_same_data_state_is_refused(two_publications: tuple, synthetic_registry: ClubRegistry) -> None:
    root, _, _, _, later_matches = two_publications
    inputs = _inputs(later_matches, synthetic_registry)
    with pytest.raises(ArchiveExistsError):
        record_serie_b_publication(ProspectiveArchive(root), inputs, SEASON, SIMULATIONS, SEED)


def test_finished_match_keeps_the_last_recording_before_its_result(two_publications: tuple) -> None:
    root, first, _, played_id, _ = two_publications
    chosen = serie_b_forecast_by_match(ProspectiveArchive(root).entries(SERIE_B, SEASON))
    assert chosen[played_id].recording.path == first


def test_remaining_match_uses_the_latest_recording(two_publications: tuple) -> None:
    root, _, second, played_id, _ = two_publications
    chosen = serie_b_forecast_by_match(ProspectiveArchive(root).entries(SERIE_B, SEASON))
    assert {item.recording.path for match_id, item in chosen.items() if match_id != played_id} == {second}


def test_every_match_without_score_in_the_first_recording_is_covered(
    two_publications: tuple, synthetic_matches: pd.DataFrame
) -> None:
    root, _, _, _, _ = two_publications
    season_matches = synthetic_matches[synthetic_matches["season"] == SEASON]
    scheduled = set(season_matches.loc[season_matches["status"] == "scheduled", "match_id"].astype(str))
    chosen = serie_b_forecast_by_match(ProspectiveArchive(root).entries(SERIE_B, SEASON))
    assert set(chosen) == scheduled


def test_serie_b_publication_does_not_touch_serie_a(two_publications: tuple) -> None:
    root, _, _, _, _ = two_publications
    assert all(entries == [] for entries in entries_by_model(ProspectiveArchive(root), SEASON).values())


def test_season_without_remaining_matches_is_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    finished = synthetic_matches.copy()
    season = finished["season"] == SEASON
    pending = season & (finished["status"] == "scheduled")
    finished.loc[pending, ["home_goals", "away_goals"]] = [1, 1]
    finished.loc[pending, "status"] = "finished"
    with pytest.raises(ProspectiveRunError, match="sem jogo restante"):
        record_serie_b_publication(
            ProspectiveArchive(tmp_path), _inputs(finished, synthetic_registry), SEASON, SIMULATIONS, SEED
        )


def test_rules_of_another_season_are_refused(
    tmp_path: Path, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> None:
    inputs = _inputs(synthetic_matches, synthetic_registry)
    other = replace(inputs, rules=replace(inputs.rules, season=SEASON + 1))
    with pytest.raises(ProspectiveRunError, match="regras da temporada"):
        record_serie_b_publication(ProspectiveArchive(tmp_path), other, SEASON, SIMULATIONS, SEED)


def _scheduled_ids(matches: pd.DataFrame, count: int) -> list[str]:
    season_matches = matches[(matches["season"] == SEASON) & (matches["status"] == "scheduled")]
    return [str(match_id) for match_id in season_matches.sort_values("match_date")["match_id"].head(count)]


def _record_at(root: Path, matches: pd.DataFrame, registry: ClubRegistry, reference: str) -> Path:
    base = _inputs(matches, registry)
    inputs = replace(base, sources={**base.sources, "reference_date": reference})
    return record_serie_b_publication(ProspectiveArchive(root), inputs, SEASON, SIMULATIONS, SEED)


@pytest.fixture(scope="module")
def reverted_score(
    tmp_path_factory: pytest.TempPathFactory, synthetic_matches: pd.DataFrame, synthetic_registry: ClubRegistry
) -> tuple[Path, Path, Path, str]:
    """Placar SINTÉTICO lançado e depois revertido: o jogo volta a `remaining` numa gravação posterior."""
    root = tmp_path_factory.mktemp("serie-b-revertido")
    reverted_id, other_a, other_b = _scheduled_ids(synthetic_matches, 3)
    before = _record_at(root, synthetic_matches, synthetic_registry, "2032-12-01")
    _record_at(root, _finish(synthetic_matches, reverted_id), synthetic_registry, "2032-12-02")
    after = _record_at(root, _finish(_finish(synthetic_matches, other_a), other_b), synthetic_registry, "2032-12-03")
    return root, before, after, reverted_id


def test_reverted_score_keeps_the_recording_before_the_first_score(reverted_score: tuple) -> None:
    root, before, _, reverted_id = reverted_score
    chosen = serie_b_forecast_by_match(ProspectiveArchive(root).entries(SERIE_B, SEASON))
    assert chosen[reverted_id].recording.path == before


def test_reverted_score_is_flagged(reverted_score: tuple) -> None:
    root, _, _, reverted_id = reverted_score
    chosen = serie_b_forecast_by_match(ProspectiveArchive(root).entries(SERIE_B, SEASON))
    assert chosen[reverted_id].reverted is True


def test_match_without_reversion_is_not_flagged(two_publications: tuple) -> None:
    root, _, _, _, _ = two_publications
    chosen = serie_b_forecast_by_match(ProspectiveArchive(root).entries(SERIE_B, SEASON))
    assert not any(item.reverted for item in chosen.values())
