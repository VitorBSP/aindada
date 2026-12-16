"""Item V3 da virada 2026→2027: os promovidos da Série B 2026 têm linha no cadastro da Série A. Sem rede.

Promovidos lidos pelo workflow `serie-b-virada` (run 49781798432, `main` 96d51b9), na revisão 73706949 da página da
temporada e 73578521 da predefinição de classificação da Wikipédia.
"""

from __future__ import annotations

import pytest

from brasileirao.competition_rules.season_transition import Transition, next_season_problems
from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry, load_club_registry

PROMOTED_2026 = ("novorizontino", "juventude", "vila-nova", "fortaleza")
SOURCE_NAMES = {
    "Grêmio Novorizontino": "novorizontino",
    "Novorizontino": "novorizontino",
    "Vila Nova-GO": "vila-nova",
    "Vila Nova": "vila-nova",
}


def test_promoted_have_a_serie_a_registry_line(real_registry: ClubRegistry) -> None:
    assert set(PROMOTED_2026) - set(real_registry.clubs) == set()


def test_promoted_keep_the_serie_b_club_ids(real_registry: ClubRegistry) -> None:
    serie_b = load_club_registry(PATHS.serie_b_clubs_reference)
    assert set(PROMOTED_2026) - set(serie_b.clubs) == set()


def test_transition_validator_accepts_the_four_promoted(real_registry: ClubRegistry) -> None:
    transition = Transition(relegated_from_a=(), promoted_from_b=PROMOTED_2026)
    problems = next_season_problems((), transition, PROMOTED_2026, real_registry.clubs, expected_n_clubs=None)
    assert problems == []


@pytest.mark.parametrize(("source_name", "club_id"), sorted(SOURCE_NAMES.items()))
def test_source_names_resolve_to_the_promoted(real_registry: ClubRegistry, source_name: str, club_id: str) -> None:
    assert real_registry.resolve(source_name) == club_id
