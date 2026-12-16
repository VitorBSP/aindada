"""Virada A ↔ B e esqueleto 2027 (card #40). Classificações SINTÉTICAS: clubes `syn-a*` e `syn-b*`."""

from __future__ import annotations

import tomllib

import pytest

from brasileirao.competition_rules.season_rules import (
    PENDING_MARKER,
    SEASONS_DIR,
    SeasonRulesPendingError,
    load_season_rules,
)
from brasileirao.competition_rules.season_transition import (
    Transition,
    TransitionError,
    expected_transition,
    next_season_problems,
)
from brasileirao.data_pipeline.clubs import load_club_registry
from brasileirao.serie_b.rules import load_serie_b_rules

SYNTHETIC_A = [f"syn-a{position:02d}" for position in range(1, 21)]
SYNTHETIC_B = [f"syn-b{position:02d}" for position in range(1, 21)]
PLAYOFF_GROUPS = [(3, 6), (4, 5)]
KNOWN = SYNTHETIC_A + SYNTHETIC_B
# Itens da virada já preenchidos com fonte (card #40, run 49781798432 do serie-b-virada).
FILLED_TRANSITION = {("transition", "promoted_from_b"), ("transition", "promoted_from_b_revisions")}


def _transition(playoff_winners: list[str] | None = None) -> Transition:
    return expected_transition(
        SYNTHETIC_A,
        SYNTHETIC_B,
        playoff_winners or ["syn-b06", "syn-b04"],
        relegation_count=4,
        direct_promotion_count=2,
        playoff_groups=PLAYOFF_GROUPS,
    )


def _next_clubs() -> list[str]:
    return [*SYNTHETIC_A[:16], "syn-b01", "syn-b02", "syn-b06", "syn-b04"]


def test_relegated_are_the_last_four_of_serie_a() -> None:
    assert _transition().relegated_from_a == ("syn-a17", "syn-a18", "syn-a19", "syn-a20")


def test_promoted_are_the_top_two_plus_playoff_winners() -> None:
    assert _transition().promoted_from_b == ("syn-b01", "syn-b02", "syn-b06", "syn-b04")


def test_playoff_winner_outside_its_group_is_refused() -> None:
    with pytest.raises(TransitionError, match="não está no grupo"):
        _transition(["syn-b07", "syn-b04"])


def test_wrong_number_of_playoff_winners_is_refused() -> None:
    with pytest.raises(TransitionError, match="vencedores"):
        expected_transition(
            SYNTHETIC_A,
            SYNTHETIC_B,
            ["syn-b06"],
            relegation_count=4,
            direct_promotion_count=2,
            playoff_groups=PLAYOFF_GROUPS,
        )


def test_repeated_club_in_final_order_is_refused() -> None:
    with pytest.raises(TransitionError, match="repetido"):
        expected_transition(
            [*SYNTHETIC_A[:19], "syn-a01"],
            SYNTHETIC_B,
            ["syn-b06", "syn-b04"],
            relegation_count=4,
            direct_promotion_count=2,
            playoff_groups=PLAYOFF_GROUPS,
        )


def test_consistent_next_season_has_no_problem() -> None:
    assert next_season_problems(SYNTHETIC_A, _transition(), _next_clubs(), KNOWN, 20) == []


def test_relegated_club_kept_in_next_season_is_flagged() -> None:
    clubs = [*_next_clubs()[:-1], "syn-a17"]
    problems = next_season_problems(SYNTHETIC_A, _transition(), clubs, KNOWN, 20)
    assert problems == ["faltam na lista: ['syn-b04']", "sobram na lista (sem virada que explique): ['syn-a17']"]


def test_promoted_club_without_registry_entry_is_flagged() -> None:
    problems = next_season_problems(SYNTHETIC_A, _transition(), _next_clubs(), SYNTHETIC_A, 20)
    assert problems == [
        "club_id sem cadastro em data/reference/clubs.csv: ['syn-b01', 'syn-b02', 'syn-b04', 'syn-b06']"
    ]


def test_size_is_not_checked_while_the_regulation_is_pending() -> None:
    assert next_season_problems(SYNTHETIC_A, _transition(), _next_clubs(), KNOWN, None) == []


def test_2026_rules_give_four_relegated_and_four_promoted() -> None:
    serie_a, serie_b = load_season_rules(2026), load_serie_b_rules(2026)
    assert (serie_a.relegation_count, serie_b.promotion_count) == (4, 4)


def test_2026_playoff_groups_match_the_synthetic_scenario() -> None:
    assert list(load_serie_b_rules(2026).playoff_groups) == PLAYOFF_GROUPS


def test_2027_skeleton_is_refused_by_the_loader() -> None:
    with pytest.raises(SeasonRulesPendingError, match="2027"):
        load_season_rules(2027)


def test_2027_skeleton_copies_no_rule_value_from_2026() -> None:
    """Fora de identificação (temporada, nome, origem) e do bloco `status`, todo valor é o marcador."""
    raw = tomllib.loads((SEASONS_DIR / "serie_a_2027.toml").read_text(encoding="utf-8"))
    identity = {("competition", "season"), ("competition", "name"), ("transition", "from_season")}
    identity |= FILLED_TRANSITION
    values = {
        (section, key): value
        for section, table in raw.items()
        if section != "status"
        for key, value in table.items()
        if (section, key) not in identity
    }
    assert set(values.values()) == {PENDING_MARKER}


def _skeleton_2027() -> dict[str, dict[str, object]]:
    return tomllib.loads((SEASONS_DIR / "serie_a_2027.toml").read_text(encoding="utf-8"))


def test_2027_promoted_match_the_validator_on_the_read_standings() -> None:
    """Classificação final e vencedores dos playoffs lidos no run 49781798432 (Wikipédia, revisões fixadas)."""
    serie_b = load_serie_b_rules(2026)
    order = [
        "novorizontino", "juventude", "vila-nova", "fortaleza", "criciuma", "atletico-go", "crb", "goias",
        "sport", "operario-pr", "sao-bernardo", "botafogo-sp", "athletic-mg", "cuiaba", "nautico", "ceara",
        "avai", "londrina", "america-mg", "ponte-preta",
    ]  # fmt: skip
    transition = expected_transition(
        (), order, ["vila-nova", "fortaleza"],
        relegation_count=0,
        direct_promotion_count=serie_b.direct_promotion_count,
        playoff_groups=serie_b.playoff_groups,
    )  # fmt: skip
    assert list(transition.promoted_from_b) == _skeleton_2027()["transition"]["promoted_from_b"]


def test_2027_promoted_are_registered_in_serie_a() -> None:
    known = set(load_club_registry().clubs)
    assert set(_skeleton_2027()["transition"]["promoted_from_b"]) <= known  # type: ignore[arg-type]


def test_2027_filled_transition_is_no_longer_listed_as_pending() -> None:
    assert "transition.promoted_from_b" not in _skeleton_2027()["status"]["pending"]  # type: ignore[operator]
