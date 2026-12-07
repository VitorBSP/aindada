"""Features de calendário multi-competição por clube (card #83, H006): descanso e proximidade de jogo de copa.

Só datas e fase entram aqui; o tipo `ClubFixture` não tem campo de placar. Para um jogo da Série A com início em
`kickoff`, olham-se:

- jogos do clube **antes** de `kickoff` (qualquer competição): descanso;
- jogos de copa do clube **depois** de `kickoff`: calendário público, conhecido antes da rodada.

Dias contam como diferença de datas em Brasília (UTC−3): quarta → sábado = 3. A janela de copa padrão é <= 3 dias,
como no critério do card #83.
"""

from __future__ import annotations

import bisect
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

BRASILIA = timezone(timedelta(hours=-3))
LEAGUE_COMPETITION = "serie_a"
DEFAULT_WINDOW_DAYS = 3


@dataclass(frozen=True)
class ClubFixture:
    club_id: str
    kickoff_utc: datetime
    competition: str
    knockout: bool = False

    def __post_init__(self) -> None:
        if self.kickoff_utc.tzinfo is None:
            raise ValueError("kickoff_utc precisa de fuso (UTC)")


@dataclass(frozen=True)
class CalendarFeatures:
    days_since_last_match: int | None
    days_since_last_cup_match: int | None
    days_to_next_cup_match: int | None
    is_pre_knockout_window: bool
    in_cup_window: bool


def brasilia_day(moment: datetime) -> date:
    return moment.astimezone(BRASILIA).date()


def _days_between(earlier: datetime, later: datetime) -> int:
    return (brasilia_day(later) - brasilia_day(earlier)).days


class CalendarIndex:
    """Jogos por clube, em ordem de início, para consultar descanso e próximo jogo de copa."""

    def __init__(self, fixtures: Iterable[ClubFixture]) -> None:
        by_club: dict[str, list[ClubFixture]] = {}
        for fixture in fixtures:
            by_club.setdefault(fixture.club_id, []).append(fixture)
        self._all = {club: sorted(items, key=lambda item: item.kickoff_utc) for club, items in by_club.items()}
        self._cups = {
            club: [item for item in items if item.competition != LEAGUE_COMPETITION]
            for club, items in self._all.items()
        }
        self._all_times = {club: [item.kickoff_utc for item in items] for club, items in self._all.items()}
        self._cup_times = {club: [item.kickoff_utc for item in items] for club, items in self._cups.items()}

    def _previous(self, club_id: str, kickoff: datetime, cups_only: bool) -> ClubFixture | None:
        items = (self._cups if cups_only else self._all).get(club_id, [])
        times = (self._cup_times if cups_only else self._all_times).get(club_id, [])
        position = bisect.bisect_left(times, kickoff)
        return items[position - 1] if position else None

    def _next_cup(self, club_id: str, kickoff: datetime) -> ClubFixture | None:
        items, times = self._cups.get(club_id, []), self._cup_times.get(club_id, [])
        position = bisect.bisect_right(times, kickoff)
        return items[position] if position < len(items) else None

    def features(self, club_id: str, kickoff: datetime, window_days: int = DEFAULT_WINDOW_DAYS) -> CalendarFeatures:
        """Features do clube para um jogo que começa em `kickoff`; ausência de jogo vira `None`, nunca 0."""
        if kickoff.tzinfo is None:
            raise ValueError("kickoff precisa de fuso (UTC)")
        last = self._previous(club_id, kickoff, cups_only=False)
        last_cup = self._previous(club_id, kickoff, cups_only=True)
        next_cup = self._next_cup(club_id, kickoff)
        since_last = _days_between(last.kickoff_utc, kickoff) if last else None
        since_cup = _days_between(last_cup.kickoff_utc, kickoff) if last_cup else None
        to_cup = _days_between(kickoff, next_cup.kickoff_utc) if next_cup else None
        near_next = to_cup is not None and to_cup <= window_days
        near_last = since_cup is not None and since_cup <= window_days
        return CalendarFeatures(
            days_since_last_match=since_last,
            days_since_last_cup_match=since_cup,
            days_to_next_cup_match=to_cup,
            is_pre_knockout_window=near_next and next_cup is not None and next_cup.knockout,
            in_cup_window=near_next or near_last,
        )
