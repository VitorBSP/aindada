"""Virada de temporada A ↔ B: quem cai, quem sobe e se a lista da temporada seguinte fecha.

Usa só as regras da temporada que termina (`serie_a_<ano>.toml` e `serie_b_<ano>.toml`), que já têm
regulamento publicado. A lista da temporada seguinte é a da CBF; aqui ela só é conferida, nunca deduzida.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass


class TransitionError(ValueError):
    """Entrada incoerente (classificação incompleta, vencedor de playoff fora do grupo)."""


@dataclass(frozen=True)
class Transition:
    relegated_from_a: tuple[str, ...]
    promoted_from_b: tuple[str, ...]


def expected_transition(
    serie_a_final_order: Sequence[str],
    serie_b_final_order: Sequence[str],
    playoff_winners: Sequence[str],
    *,
    relegation_count: int,
    direct_promotion_count: int,
    playoff_groups: Sequence[tuple[int, int]],
) -> Transition:
    """Rebaixados (últimos `relegation_count` da A) e promovidos (diretos + um vencedor por grupo de playoff).

    `playoff_groups` traz posições 1-based da classificação final da B, como no `serie_b_<ano>.toml`.
    """
    for label, order in (("Série A", serie_a_final_order), ("Série B", serie_b_final_order)):
        if len(set(order)) != len(order):
            raise TransitionError(f"{label}: classificação final com clube repetido")
    if relegation_count > len(serie_a_final_order):
        raise TransitionError("Série A: classificação final menor que o número de rebaixados")
    if len(playoff_winners) != len(playoff_groups):
        raise TransitionError(f"são {len(playoff_groups)} grupos de playoff e {len(playoff_winners)} vencedores")
    for winner, group in zip(playoff_winners, playoff_groups, strict=True):
        members = {serie_b_final_order[position - 1] for position in group}
        if winner not in members:
            raise TransitionError(f"vencedor {winner!r} não está no grupo de playoff {group} ({sorted(members)})")
    relegated = tuple(serie_a_final_order[len(serie_a_final_order) - relegation_count :])
    promoted = tuple(serie_b_final_order[:direct_promotion_count]) + tuple(playoff_winners)
    return Transition(relegated, promoted)


def next_season_problems(
    previous_serie_a_clubs: Iterable[str],
    transition: Transition,
    next_serie_a_clubs: Sequence[str],
    known_club_ids: Iterable[str],
    expected_n_clubs: int | None,
) -> list[str]:
    """Problemas da lista da temporada seguinte frente à virada calculada. Lista vazia = fecha.

    `expected_n_clubs = None` quando o regulamento seguinte ainda não definiu o tamanho (pendente da CBF).
    """
    problems: list[str] = []
    next_set = set(next_serie_a_clubs)
    if len(next_set) != len(next_serie_a_clubs):
        problems.append("lista da temporada seguinte com clube repetido")
    expected = (set(previous_serie_a_clubs) - set(transition.relegated_from_a)) | set(transition.promoted_from_b)
    if missing := sorted(expected - next_set):
        problems.append(f"faltam na lista: {missing}")
    if extra := sorted(next_set - expected):
        problems.append(f"sobram na lista (sem virada que explique): {extra}")
    if unknown := sorted(next_set - set(known_club_ids)):
        problems.append(f"club_id sem cadastro em data/reference/clubs.csv: {unknown}")
    if expected_n_clubs is not None and len(next_set) != expected_n_clubs:
        problems.append(f"{len(next_set)} clubes; o regulamento pede {expected_n_clubs}")
    return problems
