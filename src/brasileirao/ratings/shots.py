"""Estado de SOG por clube (H005b, ADR-0022): média com decaimento das finalizações no alvo feitas e sofridas.

Mesma política dos ratings: lote por data, com o estado da véspera; só jogos encerrados de datas anteriores entram.
Jogo sem leitura não entra na média (nunca vira 0). Não há reinício entre temporadas: o primeiro jogo de uma
temporada carrega só temporadas anteriores. Clube sem histórico fica com a variável nula (imputada pelo modelo
de gols com a média do treino).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from brasileirao.config import ShotFeatures
from brasileirao.ratings.history import finished_before

SOG_FOR_HOME, SOG_AGAINST_AWAY = "log_sog_for_home", "log_sog_against_away"
SOG_FOR_AWAY, SOG_AGAINST_HOME = "log_sog_for_away", "log_sog_against_home"
SOG_COLUMNS = (SOG_FOR_HOME, SOG_AGAINST_AWAY, SOG_FOR_AWAY, SOG_AGAINST_HOME)
SOG_MODEL_SUFFIX = "sog-h005b"


ClubShotLogs = tuple[float, float]


def _log(value: float | None) -> float:
    return float(np.log(value)) if value is not None and value > 0 else float("nan")


def pair_shot_features(home: ClubShotLogs, away: ClubShotLogs) -> dict[str, float]:
    """Variáveis do jogo a partir de (log SOG feito, log SOG sofrido) do mandante e do visitante."""
    return {SOG_FOR_HOME: home[0], SOG_AGAINST_AWAY: away[1], SOG_FOR_AWAY: away[0], SOG_AGAINST_HOME: home[1]}


def average_club_logs(logs: list[ClubShotLogs]) -> ClubShotLogs:
    """Clube médio: média dos logs conhecidos; nulo (imputado pelo modelo) se nenhum for conhecido."""
    values = np.array(logs, dtype=np.float64).reshape(-1, 2)
    known = ~np.isnan(values)
    means = [float(values[known[:, side], side].mean()) if known[:, side].any() else float("nan") for side in (0, 1)]
    return means[0], means[1]


@dataclass
class ShotState:
    h_for: float
    h_against: float
    made: dict[str, float] = field(default_factory=dict)
    conceded: dict[str, float] = field(default_factory=dict)

    def club_logs(self, club_id: str) -> ClubShotLogs:
        """(log SOG feito, log SOG sofrido) do clube; nulo sem histórico."""
        return _log(self.made.get(club_id)), _log(self.conceded.get(club_id))

    def pair_features(self, home_id: str, away_id: str) -> dict[str, float]:
        return pair_shot_features(self.club_logs(home_id), self.club_logs(away_id))

    def process_date(self, readings: list[tuple[str, str, float, float]]) -> None:
        """Atualiza com os jogos de uma data: (mandante, visitante, SOG do mandante, SOG do visitante)."""
        alpha_for = 1.0 - 0.5 ** (1.0 / self.h_for)
        alpha_against = 1.0 - 0.5 ** (1.0 / self.h_against)
        updates: list[tuple[dict[str, float], str, float, float]] = []
        for home_id, away_id, sog_home, sog_away in readings:
            updates += [
                (self.made, home_id, sog_home, alpha_for),
                (self.conceded, home_id, sog_away, alpha_against),
                (self.made, away_id, sog_away, alpha_for),
                (self.conceded, away_id, sog_home, alpha_against),
            ]
        for table, club_id, observed, alpha in updates:
            previous = table.get(club_id)
            table[club_id] = observed if previous is None else previous + alpha * (observed - previous)


def build_shot_state_as_of(
    matches_data: pd.DataFrame, linked_shots: pd.DataFrame, reference_date: date, params: ShotFeatures
) -> tuple[ShotState, pd.DataFrame]:
    """Estado na data de referência e variáveis pré-jogo de cada partida encerrada até ela (`match_id` + SOG)."""
    finished = finished_before(matches_data, reference_date)
    readings = linked_shots[["match_id", "sog_home", "sog_away"]]
    ordered = finished.merge(readings, on="match_id", how="left").sort_values(["match_date", "match_id"])
    state = ShotState(params.h_for, params.h_against)
    rows: list[dict[str, object]] = []
    for _, date_matches in ordered.groupby("match_date", sort=True):
        batch: list[tuple[str, str, float, float]] = []
        sog_home = date_matches["sog_home"].to_numpy(dtype=np.float64)
        sog_away = date_matches["sog_away"].to_numpy(dtype=np.float64)
        for position, match in enumerate(date_matches.itertuples(index=False)):
            home_id, away_id = str(match.home_id), str(match.away_id)
            rows.append({"match_id": match.match_id, **state.pair_features(home_id, away_id)})
            if not (np.isnan(sog_home[position]) or np.isnan(sog_away[position])):
                batch.append((home_id, away_id, float(sog_home[position]), float(sog_away[position])))
        state.process_date(batch)
    return state, pd.DataFrame(rows, columns=["match_id", *SOG_COLUMNS])
