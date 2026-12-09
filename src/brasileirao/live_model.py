"""Gols que faltam no modo ao vivo: espelho em Python de `apps/web/assets/live-model.js` (mesmas constantes).

O cálculo roda no navegador; este módulo é a referência testável da Variante C do H011
(`notebooks/hipoteses/H011_ao_vivo_vermelho_e_ritmo.ipynb`, aprovada em 2026-12-08) e da conta atual.

- ``atual``: fração linear ``max(0,01, (95 − min(m, 95)) / 95)``, com ``m = 45`` no intervalo; sem expulsão.
- ``h011c``: curva empírica da fração de gols restante (pontos de controle do ajuste de 2026, treino 2018–2025,
  interpolados linearmente; âncoras 1,0 no minuto 0 e piso 0,01 no 95) e efeito do saldo de expulsões: 0,686× para
  quem está com um a menos e 1,559× para o adversário. Expulsões ausentes contam 0 (vira a Variante A).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise

MATCH_MINUTES = 95.0
MIN_REMAINING_FRACTION = 0.01
HALF_TIME_MINUTE = 45.0
CURVE: tuple[tuple[float, float], ...] = (
    (0.0, 1.0),
    (15.0, 0.873),
    (30.0, 0.742),
    (45.0, 0.554),
    (60.0, 0.398),
    (75.0, 0.239),
    (95.0, MIN_REMAINING_FRACTION),
)
RED_DOWN = 0.686
RED_UP = 1.559
VARIANTS = ("atual", "h011c")


@dataclass(frozen=True)
class RemainingRates:
    home: float
    away: float
    variant: str


def _minute(minute: float | None, status: str | None) -> float:
    value = HALF_TIME_MINUTE if status == "ht" else (minute if minute is not None else 0.0)
    return min(max(float(value), 0.0), MATCH_MINUTES)


def linear_remaining(minute: float | None, status: str | None = None) -> float:
    return max(MIN_REMAINING_FRACTION, (MATCH_MINUTES - _minute(minute, status)) / MATCH_MINUTES)


def curve_remaining(minute: float | None, status: str | None = None) -> float:
    value = _minute(minute, status)
    for (left_minute, left_share), (right_minute, right_share) in pairwise(CURVE):
        if value <= right_minute:
            share = left_share + (right_share - left_share) * (value - left_minute) / (right_minute - left_minute)
            return max(MIN_REMAINING_FRACTION, share)
    return MIN_REMAINING_FRACTION


def _red_count(value: int | None) -> int:
    return value if isinstance(value, int) and value > 0 else 0


def red_multipliers(reds_home: int | None, reds_away: int | None) -> tuple[float, float]:
    balance = _red_count(reds_home) - _red_count(reds_away)
    if balance > 0:
        return RED_DOWN, RED_UP
    if balance < 0:
        return RED_UP, RED_DOWN
    return 1.0, 1.0


def remaining_rates(
    rate_home: float,
    rate_away: float,
    *,
    minute: float | None,
    status: str | None = None,
    reds_home: int | None = None,
    reds_away: int | None = None,
    variant: str = "atual",
) -> RemainingRates:
    """Gols esperados que faltam (mandante, visitante). Sem expulsões no feed, a h011c vira a Variante A (``h011a``)."""
    if variant not in VARIANTS:
        raise ValueError(f"variante desconhecida: {variant!r}")
    if variant == "atual":
        fraction = linear_remaining(minute, status)
        return RemainingRates(rate_home * fraction, rate_away * fraction, "atual")
    fraction = curve_remaining(minute, status)
    home_factor, away_factor = red_multipliers(reds_home, reds_away)
    known = reds_home is not None or reds_away is not None
    return RemainingRates(
        rate_home * fraction * home_factor, rate_away * fraction * away_factor, "h011c" if known else "h011a"
    )


MAX_GOALS = 15


def _poisson_pmf(rate: float) -> list[float]:
    pmf = [math.exp(-rate)]
    for goals in range(1, MAX_GOALS + 1):
        pmf.append(pmf[goals - 1] * rate / goals)
    return pmf


def outcome_probabilities(
    remaining_home: float, remaining_away: float, goals_home: int = 0, goals_away: int = 0
) -> tuple[float, float, float]:
    """Probabilidade do resultado final (mandante, empate, visitante): placar atual + Poisson dos gols que faltam."""
    home_pmf, away_pmf = _poisson_pmf(remaining_home), _poisson_pmf(remaining_away)
    home = draw = away = 0.0
    for left in range(MAX_GOALS + 1):
        for right in range(MAX_GOALS + 1):
            probability = home_pmf[left] * away_pmf[right]
            difference = goals_home + left - goals_away - right
            if difference > 0:
                home += probability
            elif difference == 0:
                draw += probability
            else:
                away += probability
    total = home + draw + away
    return home / total, draw / total, away / total
