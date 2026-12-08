from __future__ import annotations

from dataclasses import replace

from brasileirao.competition_rules.scenarios import enumerate_external_scenarios
from brasileirao.competition_rules.season_rules import SeasonRules


def test_2026_closed_externals_resolve_to_single_scenario(rules_2026: SeasonRules) -> None:
    scenarios = enumerate_external_scenarios(rules_2026)
    assert len(scenarios) == 1
    assert scenarios[0].outcome.libertadores_champion == "palmeiras"
    assert scenarios[0].outcome.cup_champion == "palmeiras"
    assert scenarios[0].outcome.cup_runner_up == "gremio"


def test_open_externals_expand_to_4_scenarios(rules_2026: SeasonRules) -> None:
    open_external = replace(
        rules_2026.external,
        libertadores_champion="",
        cup_champion="",
        cup_runner_up="",
    )
    assert len(enumerate_external_scenarios(replace(rules_2026, external=open_external))) == 4


def test_cup_champion_and_runner_up_come_from_different_semifinals(rules_2026: SeasonRules) -> None:
    open_external = replace(rules_2026.external, cup_champion="", cup_runner_up="")
    open_rules = replace(rules_2026, external=open_external)
    pairs = {frozenset(pair) for pair in open_rules.external.cup_semifinals}
    finals = {
        frozenset((s.outcome.cup_champion, s.outcome.cup_runner_up)) for s in enumerate_external_scenarios(open_rules)
    }
    assert not finals & pairs


def test_foreign_champion_maps_to_none(rules_2026: SeasonRules) -> None:
    open_external = replace(rules_2026.external, libertadores_champion="")
    open_rules = replace(rules_2026, external=open_external)
    champions = {s.outcome.libertadores_champion for s in enumerate_external_scenarios(open_rules)}
    assert champions == {"palmeiras", None}


def test_known_champions_collapse_scenarios(rules_2026: SeasonRules) -> None:
    external = replace(
        rules_2026.external,
        libertadores_champion="palmeiras",
        sudamericana_champion="foreign:Boca Juniors",
        cup_champion="vasco",
        cup_runner_up="gremio",
    )
    assert len(enumerate_external_scenarios(replace(rules_2026, external=external))) == 1
