"""Gols que faltam no modo ao vivo: espelho em Python de `apps/web/assets/live-model.js` (mesmas constantes).

O cálculo roda no navegador; este módulo é a referência testável da Variante C do H011
(`notebooks/hipoteses/H011_ao_vivo_vermelho_e_ritmo.ipynb`, aprovada em 2026-12-08) e da conta atual.

- ``atual``: fração linear ``max(0,01, (95 − min(m, 95)) / 95)``, com ``m = 45`` no intervalo; sem expulsão. Fica
  como rollback (``?modelo-ao-vivo=atual`` no navegador).
- ``h011c`` (padrão desde a promoção decidida pelo dono em 2026-12-14): curva empírica da fração de gols restante
  minuto a minuto (H011c, ajuste de 2026, treino 2018–2025; 1,0 no minuto 0 e piso 0,01 no 95; interpolação linear
  entre minutos) e efeito do saldo de expulsões: 0,665× para quem está com um a menos e 1,515× para o adversário.
  Expulsões ausentes contam 0 (vira a Variante A).
  No acréscimo (minuto 45 ao vivo ou 90, com ``added`` = k conhecido), usa a D2 do H011d (aprovada em 2026-12-14):
  fração restante em 45+k e 90+k, k = 0…15 (acima de 15, o valor de 15). Sem ``added``, nada muda.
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
    (1.0, 0.9965),
    (2.0, 0.9894),
    (3.0, 0.9814),
    (4.0, 0.9723),
    (5.0, 0.9656),
    (6.0, 0.9561),
    (7.0, 0.9487),
    (8.0, 0.9378),
    (9.0, 0.9282),
    (10.0, 0.9196),
    (11.0, 0.9103),
    (12.0, 0.9013),
    (13.0, 0.8925),
    (14.0, 0.883),
    (15.0, 0.8735),
    (16.0, 0.8669),
    (17.0, 0.8581),
    (18.0, 0.8495),
    (19.0, 0.8393),
    (20.0, 0.83),
    (21.0, 0.8226),
    (22.0, 0.8146),
    (23.0, 0.8054),
    (24.0, 0.7961),
    (25.0, 0.7857),
    (26.0, 0.7761),
    (27.0, 0.7694),
    (28.0, 0.7596),
    (29.0, 0.7509),
    (30.0, 0.7417),
    (31.0, 0.7336),
    (32.0, 0.7259),
    (33.0, 0.7168),
    (34.0, 0.7063),
    (35.0, 0.697),
    (36.0, 0.6873),
    (37.0, 0.6754),
    (38.0, 0.6661),
    (39.0, 0.656),
    (40.0, 0.6459),
    (41.0, 0.6356),
    (42.0, 0.6247),
    (43.0, 0.6167),
    (44.0, 0.6058),
    (45.0, 0.5538),
    (46.0, 0.5488),
    (47.0, 0.5418),
    (48.0, 0.5322),
    (49.0, 0.5217),
    (50.0, 0.512),
    (51.0, 0.5017),
    (52.0, 0.4884),
    (53.0, 0.4769),
    (54.0, 0.4656),
    (55.0, 0.4544),
    (56.0, 0.4424),
    (57.0, 0.4318),
    (58.0, 0.4226),
    (59.0, 0.4097),
    (60.0, 0.3978),
    (61.0, 0.3854),
    (62.0, 0.3736),
    (63.0, 0.3626),
    (64.0, 0.352),
    (65.0, 0.3411),
    (66.0, 0.3292),
    (67.0, 0.3177),
    (68.0, 0.3089),
    (69.0, 0.3003),
    (70.0, 0.2891),
    (71.0, 0.2776),
    (72.0, 0.2667),
    (73.0, 0.2566),
    (74.0, 0.2491),
    (75.0, 0.239),
    (76.0, 0.2291),
    (77.0, 0.2186),
    (78.0, 0.2063),
    (79.0, 0.1981),
    (80.0, 0.1867),
    (81.0, 0.175),
    (82.0, 0.1654),
    (83.0, 0.1539),
    (84.0, 0.1427),
    (85.0, 0.1324),
    (86.0, 0.1224),
    (87.0, 0.1106),
    (88.0, 0.1011),
    (89.0, 0.0896),
    (90.0, 0.0763),
    (91.0, 0.0631),
    (92.0, 0.0498),
    (93.0, 0.0365),
    (94.0, 0.0233),
    (95.0, MIN_REMAINING_FRACTION),
)
# H011d, D2 (ajuste de 2026, treino 2018–2025; notebooks/hipoteses/h011d_produto.json): fração restante em 45+k e
# em 90+k, k = 0…15, 4 casas.
MAX_ADDED_MINUTE = 15
STOPPAGE_FIRST_HALF: tuple[float, ...] = (
    0.5942,
    0.5844,
    0.5762,
    0.5709,
    0.5684,
    0.5668,
    0.5661,
    0.5655,
    0.5649,
    0.567,
    0.5682,
    0.5679,
    0.5705,
    0.5724,
    0.5706,
    0.5832,
)
STOPPAGE_SECOND_HALF: tuple[float, ...] = (
    0.078,
    0.0661,
    0.0547,
    0.0432,
    0.0328,
    0.0252,
    0.0214,
    0.0182,
    0.0166,
    0.0161,
    0.016,
    0.0175,
    0.0172,
    0.0183,
    0.0187,
    0.0241,
)
RED_DOWN = 0.665
RED_UP = 1.515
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


def stoppage_remaining(minute: float | None, status: str | None, added: int | None) -> float | None:
    """Fração da D2 no acréscimo; None fora dele (minuto diferente de 45/90, intervalo ou k desconhecido)."""
    if status == "ht" or not isinstance(added, int) or isinstance(added, bool) or added < 0:
        return None
    if minute == HALF_TIME_MINUTE:
        return STOPPAGE_FIRST_HALF[min(added, MAX_ADDED_MINUTE)]
    if minute == 90:
        return STOPPAGE_SECOND_HALF[min(added, MAX_ADDED_MINUTE)]
    return None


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
    variant: str = "h011c",
    added: int | None = None,
) -> RemainingRates:
    """Gols esperados que faltam (mandante, visitante). Padrão ``h011c``; ``atual`` é o rollback linear.

    Sem expulsões e sem ``added`` (linha anterior às migrações 0011/0012), a h011c dá a curva por minuto sem vermelho
    e sem acréscimo (rótulo ``h011a``). Não foi avaliada isoladamente no minuto 90; o 06 infere que fica pior que
    ``atual`` no 45+/90', por isso as migrações e as variáveis são pré-requisito do merge da promoção.
    """
    if variant not in VARIANTS:
        raise ValueError(f"variante desconhecida: {variant!r}")
    if variant == "atual":
        fraction = linear_remaining(minute, status)
        return RemainingRates(rate_home * fraction, rate_away * fraction, "atual")
    stoppage = stoppage_remaining(minute, status, added)
    fraction = curve_remaining(minute, status) if stoppage is None else stoppage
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
