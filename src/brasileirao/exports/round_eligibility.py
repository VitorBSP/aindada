"""Fonte única da elegibilidade por rodada (ADR-0018 e card #82): quais previsões valem para uma rodada.

Uma previsão vale para a rodada quando cumpre as 3 regras, todas estritas:

1. `reconstructed` é explicitamente `False` (desconhecido fica de fora);
2. `reference_date` é anterior ao dia do primeiro jogo da rodada;
3. `generated_at` é anterior ao primeiro pontapé inicial da rodada (comparação de instantes, em qualquer fuso).

Entre as que valem, fica a última: maior `reference_date`, depois maior `generated_at`. O `track_record`
(loja SQLite ou registro prospectivo) e o `ProspectiveArchive` usam estas funções; nenhum dos dois reescreve as regras.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any, Protocol, TypeVar
from zoneinfo import ZoneInfo

import pandas as pd

BRASILIA = ZoneInfo("America/Sao_Paulo")


class EligibilityError(ValueError):
    """Instante sem fuso horário: a regra 3 não pode ser decidida sem saber o fuso."""


@dataclass(frozen=True)
class RoundSchedule:
    round_number: int
    first_day: date
    first_kickoff: datetime
    match_ids: tuple[str, ...]


class Recording(Protocol):
    """O que a regra lê de uma previsão gravada (snapshot da loja ou gravação do registro)."""

    @property
    def reconstructed(self) -> bool | None: ...

    @property
    def reference_date(self) -> date: ...

    @property
    def generated_at(self) -> datetime: ...


RecordingT = TypeVar("RecordingT", bound=Recording)


def _aware(moment: datetime, what: str) -> datetime:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise EligibilityError(f"{what} sem fuso horário: {moment.isoformat()}")
    return moment


def is_eligible(recording: Recording, schedule: RoundSchedule) -> bool:
    """As 3 regras da rodada; instante sem fuso levanta `EligibilityError` em vez de decidir por palpite."""
    generated_at = _aware(recording.generated_at, "generated_at")
    first_kickoff = _aware(schedule.first_kickoff, "first_kickoff")
    return (
        recording.reconstructed is False
        and recording.reference_date < schedule.first_day
        and generated_at.astimezone(UTC) < first_kickoff.astimezone(UTC)
    )


def latest_eligible(recordings: Iterable[RecordingT], schedule: RoundSchedule) -> RecordingT | None:
    """A última previsão que vale para a rodada; `None` quando nenhuma vale."""
    eligible = [recording for recording in recordings if is_eligible(recording, schedule)]
    if not eligible:
        return None
    return max(eligible, key=lambda recording: (recording.reference_date, recording.generated_at.astimezone(UTC)))


def eligible_by_round(recordings: Sequence[RecordingT], schedules: Iterable[RoundSchedule]) -> dict[int, RecordingT]:
    """Por rodada, a previsão escolhida por `latest_eligible`; rodada sem previsão que vale fica fora."""
    chosen: dict[int, RecordingT] = {}
    for schedule in schedules:
        recording = latest_eligible(recordings, schedule)
        if recording is not None:
            chosen[schedule.round_number] = recording
    return chosen


def _kickoff(row: Any) -> datetime:
    """Pontapé inicial com fuso; sem horário, o começo do dia do jogo em Brasília (regra mais estrita)."""
    raw = getattr(row, "kickoff_utc", None)
    if isinstance(raw, str) and raw:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    day = pd.Timestamp(row.match_date).date()
    return datetime.combine(day, time.min, tzinfo=BRASILIA)


def round_schedules(season_matches: pd.DataFrame) -> list[RoundSchedule]:
    """Rodadas da temporada com o dia e o instante do primeiro jogo (pela base atual, com remarcações)."""
    schedules: list[RoundSchedule] = []
    rounds = season_matches.dropna(subset=["round"])
    for round_value, round_matches in rounds.groupby("round", sort=True):
        kickoffs = [_kickoff(row) for row in round_matches.itertuples(index=False)]
        schedules.append(
            RoundSchedule(
                round_number=int(str(round_value)),
                first_day=min(pd.Timestamp(value).date() for value in round_matches["match_date"]),
                first_kickoff=min(kickoffs),
                match_ids=tuple(str(match_id) for match_id in round_matches["match_id"]),
            )
        )
    return schedules
