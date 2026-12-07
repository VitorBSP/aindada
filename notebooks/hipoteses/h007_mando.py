"""H007 — mando de campo variável por período e por clube, sobre o modelo com SOG (3, 8) do H005b (card #92). PESQUISA.

Todas as variáveis são calculadas em lote por data, com o estado da véspera: só jogos de datas anteriores entram.

- Família A (período): médias com decaimento, na liga inteira, dos gols do mandante e do visitante por jogo (meia-vida
  `H` jogos). Entram como log no modelo do mandante e do visitante: a queda recente do fator casa (e o período sem
  público de 2020–2021) muda essas médias antes de mudar os coeficientes treinados em 10 temporadas.
- Família B (clube): vantagem de mando de cada clube, `saldo médio em casa − saldo médio fora`, cada média com
  decaimento (meia-vida `h` jogos do clube) e encolhida para 0 com `k` jogos fictícios. Entra a do mandante nos dois
  modelos de gols.
- Família C (Elo): parâmetro de mando do Elo abaixo da grade original (20 e 35 pontos; produção = 50).
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

from brasileirao.contracts import MatchStatus
from brasileirao.frame_values import as_int
from brasileirao.prediction import goals_model as goals_module

BASE_FEATURE_SET = "h005_sog"


def _finished(gold: pd.DataFrame) -> pd.DataFrame:
    return gold[gold["status"] == MatchStatus.FINISHED.value].sort_values(["match_date", "match_id"])


def league_home_features(gold: pd.DataFrame, half_life: float) -> pd.DataFrame:
    """`log_lg_home_goals`, `log_lg_away_goals`: log das médias com decaimento da liga até a véspera."""
    alpha = 1.0 - 0.5 ** (1.0 / half_life)
    home_mean: float | None = None
    away_mean: float | None = None
    rows: list[dict[str, object]] = []
    for _, date_matches in _finished(gold).groupby("match_date", sort=True):
        for match_id in date_matches["match_id"]:
            rows.append(
                {
                    "match_id": match_id,
                    "log_lg_home_goals": np.log(home_mean) if home_mean else np.nan,
                    "log_lg_away_goals": np.log(away_mean) if away_mean else np.nan,
                }
            )
        for match in date_matches.itertuples(index=False):
            home_goals, away_goals = float(as_int(match.home_goals)), float(as_int(match.away_goals))
            home_mean = home_goals if home_mean is None else home_mean + alpha * (home_goals - home_mean)
            away_mean = away_goals if away_mean is None else away_mean + alpha * (away_goals - away_mean)
    return pd.DataFrame(rows)


def club_home_edge(gold: pd.DataFrame, half_life: float, shrinkage: float) -> pd.DataFrame:
    """`club_edge_home`: vantagem de mando do mandante (saldo em casa − saldo fora), encolhida, até a véspera."""
    decay = 0.5 ** (1.0 / half_life)
    sums: dict[tuple[str, str], float] = defaultdict(float)
    weights: dict[tuple[str, str], float] = defaultdict(float)

    def edge(club: str) -> float:
        home = sums[(club, "home")] / (weights[(club, "home")] + shrinkage)
        away = sums[(club, "away")] / (weights[(club, "away")] + shrinkage)
        return home - away

    rows: list[dict[str, object]] = []
    for _, date_matches in _finished(gold).groupby("match_date", sort=True):
        for match in date_matches.itertuples(index=False):
            rows.append({"match_id": match.match_id, "club_edge_home": edge(str(match.home_id))})
        for match in date_matches.itertuples(index=False):
            margin = float(as_int(match.home_goals)) - float(as_int(match.away_goals))
            for key, value in (((str(match.home_id), "home"), margin), ((str(match.away_id), "away"), -margin)):
                sums[key] = sums[key] * decay + value
                weights[key] = weights[key] * decay + 1.0
    return pd.DataFrame(rows)


def register(name: str, home_extra: tuple[str, ...], away_extra: tuple[str, ...]) -> str:
    """Conjunto de variáveis = SOG (3, 8) do H005b + as variáveis de mando da família."""
    home, away = goals_module.FEATURE_SETS[BASE_FEATURE_SET]
    goals_module.FEATURE_SETS[name] = (home + home_extra, away + away_extra)
    for column in home_extra + away_extra:
        goals_module.FEATURE_SCALES[column] = 1.0
    return name


FAMILY_A = (("log_lg_home_goals",), ("log_lg_away_goals",))
FAMILY_B = (("club_edge_home",), ("club_edge_home",))
