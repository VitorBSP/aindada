"""Número Mágico probabilístico (card cerebro-operacao#124): pontos finais que levam a cada desfecho.

Lido só das simulações já feitas (pontos finais e classificação de cada clube em cada simulação); não muda o
motor nem nenhuma probabilidade publicada. Para cada corte, junta todos os clubes e simulações e estima, por total
de pontos `q`, a fração das vezes em que quem terminou com `q` pontos alcançou o desfecho. O número para o nível
`t` (50%, 80% ou 95%) é o menor total a partir do qual essa fração fica >= `t` em todos os totais observados acima
dele. Assim `p50 <= p80 <= p95` sempre, e empates de pontos entram com a fração real decidida pelos critérios de
desempate simulados.

Cortes cumulativos ("pelo menos"): `title` (1º lugar), `libertadores_groups` (fase de grupos),
`libertadores_prelim` (qualquer vaga na Libertadores), `sudamericana` (qualquer vaga continental) e
`avoid_relegation` (fora da zona de rebaixamento). As vagas continentais seguem `allocate_slots` em cada cenário
externo. Sem pesos para cenários (AGENTS.md): o valor de referência conta o desfecho só quando ele vale em todos os
cenários; a faixa mínimo–máximo entre cenários acompanha quando há mais de um.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from brasileirao.competition_rules.scenarios import ExternalScenario
from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.simulation.engine import SimulationResult
from brasileirao.simulation.summary import _external_clubs, _slots_by_position

BoolArray = npt.NDArray[np.bool_]
IntArray = npt.NDArray[np.int64]

BASIS = "monte_carlo_empirical"
REFERENCE_ALL_SCENARIOS = "all_scenarios"
CUTS = ("title", "libertadores_groups", "libertadores_prelim", "sudamericana", "avoid_relegation")
LEVELS = {"p50": 0.50, "p80": 0.80, "p95": 0.95}


@dataclass(frozen=True)
class CutMagicNumbers:
    p50: int | None
    p80: int | None
    p95: int | None
    min_points_observed: int | None
    max_points_observed: int | None


def magic_numbers_from(points: npt.ArrayLike, achieved: npt.ArrayLike) -> CutMagicNumbers:
    """Números de um corte a partir de pares (pontos finais, desfecho alcançado), de qualquer formato igual.

    `min_points_observed`: menor total com que o desfecho foi alcançado em alguma simulação.
    `max_points_observed`: maior total com que ele **não** foi alcançado. Abaixo do primeiro o desfecho nunca
    ocorreu; acima do segundo, sempre. `None` quando não há caso do lado correspondente.
    """
    flat_points = np.asarray(points, dtype=np.int64).reshape(-1)
    flat_achieved = np.asarray(achieved, dtype=bool).reshape(-1)
    if flat_points.shape != flat_achieved.shape:
        raise ValueError("pontos e desfechos com formatos diferentes")
    if flat_points.size == 0:
        return CutMagicNumbers(None, None, None, None, None)
    if flat_points.min() < 0:
        raise ValueError("pontos finais negativos")
    totals = np.bincount(flat_points)
    hits = np.bincount(flat_points, weights=flat_achieved.astype(np.float64), minlength=len(totals))
    observed = np.flatnonzero(totals)
    rates = hits[observed] / totals[observed]
    values: dict[str, int | None] = {}
    for name, level in LEVELS.items():
        qualifies = rates >= level
        stays_above = np.logical_and.accumulate(qualifies[::-1])[::-1]
        values[name] = int(observed[np.argmax(stays_above)]) if stays_above.any() else None
    with_outcome = flat_points[flat_achieved]
    without_outcome = flat_points[~flat_achieved]
    return CutMagicNumbers(
        p50=values["p50"],
        p80=values["p80"],
        p95=values["p95"],
        min_points_observed=int(with_outcome.min()) if with_outcome.size else None,
        max_points_observed=int(without_outcome.max()) if without_outcome.size else None,
    )


def _continental_by_scenario(
    result: SimulationResult, rules: SeasonRules, scenarios: list[ExternalScenario]
) -> Iterator[tuple[BoolArray, BoolArray, BoolArray]]:
    """(grupos, qualquer Libertadores, qualquer vaga continental), cada um (n_simulações, n_clubes), por cenário."""
    special_clubs = _external_clubs(scenarios, result.club_ids)
    special_index = [result.club_ids.index(club_id) for club_id in special_clubs]
    if special_index:
        special_positions, arrangement_of = np.unique(result.positions[:, special_index], axis=0, return_inverse=True)
        arrangement_of = arrangement_of.reshape(-1)
    else:
        special_positions = np.zeros((1, 0), dtype=np.int64)
        arrangement_of = np.zeros(result.n_simulations, dtype=np.int64)
    groups, prelim, sudamericana = _slots_by_position(
        special_positions, special_clubs, result.club_ids, rules, scenarios
    )
    rows = arrangement_of[:, None]
    for position in range(len(scenarios)):
        in_groups = groups[rows, position, result.positions]
        any_libertadores = in_groups | prelim[rows, position, result.positions]
        yield in_groups, any_libertadores, any_libertadores | sudamericana[rows, position, result.positions]


@dataclass(frozen=True)
class MagicNumbers:
    n_simulations: int
    scenario_ids: list[str]
    cuts: dict[str, CutMagicNumbers]
    by_scenario: dict[str, dict[str, CutMagicNumbers]]

    def scenario_range(self, cut: str) -> dict[str, dict[str, int | None]] | None:
        """Mínimo e máximo de p50/p80/p95 entre cenários (sem os nulos); `None` com um cenário só."""
        if len(self.scenario_ids) <= 1:
            return None
        ranges: dict[str, dict[str, int | None]] = {}
        for name in LEVELS:
            values = [
                value
                for scenario_id in self.scenario_ids
                if (value := getattr(self.by_scenario[scenario_id][cut], name)) is not None
            ]
            ranges[name] = {"min": min(values) if values else None, "max": max(values) if values else None}
        return ranges


def compute_magic_numbers(
    result: SimulationResult, rules: SeasonRules, scenarios: list[ExternalScenario]
) -> MagicNumbers:
    """Números mágicos de todos os cortes: referência (todos os cenários) e valor de cada cenário."""
    if not scenarios:
        raise ValueError("ao menos um cenário externo é necessário")
    n_clubs = len(result.club_ids)
    points = result.points
    title = result.positions == 0
    avoid_relegation = result.positions < n_clubs - rules.relegation_count
    fixed = {
        "title": magic_numbers_from(points, title),
        "avoid_relegation": magic_numbers_from(points, avoid_relegation),
    }
    all_groups = np.ones_like(title)
    all_libertadores = np.ones_like(title)
    all_continental = np.ones_like(title)
    by_scenario: dict[str, dict[str, CutMagicNumbers]] = {}
    for scenario, (groups, libertadores, continental) in zip(
        scenarios, _continental_by_scenario(result, rules, scenarios), strict=True
    ):
        all_groups &= groups
        all_libertadores &= libertadores
        all_continental &= continental
        by_scenario[scenario.scenario_id] = {
            **fixed,
            "libertadores_groups": magic_numbers_from(points, groups),
            "libertadores_prelim": magic_numbers_from(points, libertadores),
            "sudamericana": magic_numbers_from(points, continental),
        }
    reference = {
        **fixed,
        "libertadores_groups": magic_numbers_from(points, all_groups),
        "libertadores_prelim": magic_numbers_from(points, all_libertadores),
        "sudamericana": magic_numbers_from(points, all_continental),
    }
    return MagicNumbers(
        n_simulations=result.n_simulations,
        scenario_ids=[scenario.scenario_id for scenario in scenarios],
        cuts={cut: reference[cut] for cut in CUTS},
        by_scenario={key: {cut: values[cut] for cut in CUTS} for key, values in by_scenario.items()},
    )
