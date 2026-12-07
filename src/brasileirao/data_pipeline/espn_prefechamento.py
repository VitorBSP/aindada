"""Arquivo pré-fechamento da ESPN por rodada (card #96, contrato `docs/data-sources/espn-prefechamento.md`).

Termos da ESPN `[não lido]`: a captura é só pesquisa local. O JSON bruto e as três tabelas ficam em
`data/raw/espn_prefechamento/` (fora do Git, ADR-0007). Nada aqui agenda captura; o workflow é do 07.

Regras do contrato aplicadas no código:
- vínculo estável pelo `match_key` do AInda dá?, nunca pelo `event_id` (jogo adiado ganha `event_id` novo);
- `pre_close` só se a leitura veio antes do `kickoff_utc` lido e com `timeValid = true`; senão `post_kickoff`;
- a linha lida antes do jogo é `line_at_capture`, mesmo que a ESPN a rotule `close`; `final_close` só em `C4`;
- ausente é nulo, nunca 0: odds, escalação e horários que não vieram ficam `None`;
- cada captura é um pacote novo e imutável: nada é sobrescrito.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
import urllib.error
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from brasileirao.data_pipeline.clubs import ClubRegistry, load_club_registry
from brasileirao.data_pipeline.espn_shots import (
    ESPN_SITE,
    FINISHED_STATUSES,
    LEAGUE,
    Fetcher,
    resolve_club,
    summary_url,
    urllib_fetch,
)

COMPETITION_ID = "brasileirao_serie_a"
CAPTURE_KINDS = ("C1", "C2", "C3", "C4")
EVALUATION_ONLY_KIND = "C4"
BRASILIA = timezone(timedelta(hours=-3))
POSTPONED_STATUS = "STATUS_POSTPONED"
REQUEST_SPACING_SECONDS = 1.2
TRANSIENT_STATUSES = frozenset({408, 429})
TIMEOUT_STATUS = -1
REFUSED_STATUS = 0
DEFAULT_OUTPUT_DIR = Path("data/raw/espn_prefechamento")
PREDICTIONS_URL = "https://vitorbsp.github.io/aindada/data/api/seasons/2026/predictions.json"

LISTED, POSTPONED, MISSING_FROM_SOURCE, UNMAPPED_TEAM = "listed", "postponed", "missing_from_source", "unmapped_team"
PRE_CLOSE, POST_KICKOFF = "pre_close", "post_kickoff"


def match_key(season: int, home_club_id: str, away_club_id: str) -> str:
    return f"{COMPETITION_ID}:{season}:{home_club_id}:{away_club_id}"


def _format_utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(text: str | None) -> datetime | None:
    """Horário da ESPN (`2026-12-06T14:00Z`, UTC). Texto vazio ou inválido vira `None`."""
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


@dataclass(frozen=True)
class CalendarMatch:
    """Jogo do calendário do AInda dá? que a captura procura na ESPN."""

    season: int
    home_club_id: str
    away_club_id: str
    kickoff_utc: datetime
    round: int | None = None

    def __post_init__(self) -> None:
        if self.kickoff_utc.tzinfo is None:
            raise ValueError("kickoff_utc precisa de fuso (UTC)")

    @property
    def match_key(self) -> str:
        return match_key(self.season, self.home_club_id, self.away_club_id)


def scoreboard_dates(kickoffs: Iterable[datetime]) -> list[str]:
    """Dia do jogo em Brasília e o dia seguinte: o `dates=` da ESPN não é UTC (contrato, seção Fusos)."""
    days = set()
    for kickoff in kickoffs:
        local_day = kickoff.astimezone(BRASILIA).date()
        days.update({local_day, local_day + timedelta(days=1)})
    return [day.strftime("%Y%m%d") for day in sorted(days)]


def scoreboard_url(day: str, league: str = LEAGUE) -> str:
    return f"{ESPN_SITE}/{league}/scoreboard?dates={day}"


def parse_american_odds(value: Any) -> int | None:
    """Odds americanas como inteiro (`+125` → 125, `EVEN` → 100). Ausente ou inválida vira `None`, nunca 0."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().upper()
    if text in {"EVEN", "EVE", "EV"}:
        return 100
    try:
        number = float(text)
    except ValueError:
        return None
    if abs(number) < 100 or number != int(number):
        return None
    return int(number)


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


@dataclass(frozen=True)
class ScoreboardEvent:
    event_id: str
    kickoff_utc: str
    time_valid: bool | None
    espn_status: str
    home_name: str
    away_name: str
    home_club_id: str | None
    away_club_id: str | None

    @property
    def postponed(self) -> bool:
        return self.espn_status == POSTPONED_STATUS

    @property
    def mapped(self) -> bool:
        return self.home_club_id is not None and self.away_club_id is not None


def parse_scoreboard(payload: Mapping[str, Any], registry: ClubRegistry | None) -> list[ScoreboardEvent]:
    events = []
    for event in payload.get("events") or []:
        competition = (event.get("competitions") or [{}])[0]
        sides = {item.get("homeAway"): item for item in competition.get("competitors") or []}
        home_name = str((sides.get("home", {}).get("team") or {}).get("displayName", ""))
        away_name = str((sides.get("away", {}).get("team") or {}).get("displayName", ""))
        time_valid = competition.get("timeValid")
        events.append(
            ScoreboardEvent(
                event_id=str(event["id"]),
                kickoff_utc=str(event.get("date", "")),
                time_valid=time_valid if isinstance(time_valid, bool) else None,
                espn_status=str(((event.get("status") or {}).get("type") or {}).get("name", "")),
                home_name=home_name,
                away_name=away_name,
                home_club_id=resolve_club(registry, home_name),
                away_club_id=resolve_club(registry, away_name),
            )
        )
    return events


@dataclass(frozen=True)
class CaptureLogRow:
    capture_id: str
    capture_kind: str
    url: str
    requested_at_utc: str
    http_status: int | None
    bytes: int | None
    raw_sha256: str | None
    error: str | None


@dataclass(frozen=True)
class OddsSnapshotRow:
    match_key: str | None
    espn_event_id: str | None
    capture_id: str
    capture_kind: str
    captured_at_utc: str
    kickoff_utc: str | None
    kickoff_confirmed: bool | None
    kickoff_changed_from_previous_capture: bool | None
    minutes_to_kickoff: float | None
    status: str
    espn_status: str | None
    availability_status: str | None
    usable_as_feature: bool
    espn_home_name: str | None
    espn_away_name: str | None
    provider: str | None
    ml_home_open: int | None
    ml_draw_open: int | None
    ml_away_open: int | None
    ml_home_line_at_capture: int | None
    ml_draw_line_at_capture: int | None
    ml_away_line_at_capture: int | None
    final_close: bool
    over_under: float | None
    odds_available: bool
    roster_available: bool
    scoreboard_sha256: str | None
    raw_sha256: str | None


@dataclass(frozen=True)
class LineupSnapshotRow:
    match_key: str | None
    espn_event_id: str
    capture_id: str
    captured_at_utc: str
    side: str
    formation: str | None
    espn_athlete_id: str | None
    starter: bool | None
    subbed_in: bool | None
    subbed_out: bool | None
    position: str | None
    formation_place: int | None
    availability_status: str | None
    raw_sha256: str | None


@dataclass
class PrefechamentoCapture:
    capture_log: list[CaptureLogRow] = field(default_factory=list)
    odds_snapshots: list[OddsSnapshotRow] = field(default_factory=list)
    lineup_snapshots: list[LineupSnapshotRow] = field(default_factory=list)


def availability_status(captured_at: datetime, kickoff_utc: str | None, time_valid: bool | None) -> str:
    """`pre_close` só com horário confirmado e leitura estritamente antes dele; qualquer dúvida é `post_kickoff`."""
    kickoff = parse_utc(kickoff_utc)
    if kickoff is None or time_valid is not True or captured_at >= kickoff:
        return POST_KICKOFF
    return PRE_CLOSE


def _minutes_to_kickoff(captured_at: datetime, kickoff_utc: str | None) -> float | None:
    kickoff = parse_utc(kickoff_utc)
    return None if kickoff is None else round((kickoff - captured_at).total_seconds() / 60, 1)


@dataclass(frozen=True)
class MoneylineOdds:
    provider: str | None = None
    home_open: int | None = None
    draw_open: int | None = None
    away_open: int | None = None
    home_line: int | None = None
    draw_line: int | None = None
    away_line: int | None = None
    over_under: float | None = None

    @property
    def available(self) -> bool:
        return any(value is not None for value in (self.home_line, self.draw_line, self.away_line))


def parse_moneyline(summary: Mapping[str, Any]) -> MoneylineOdds:
    """Primeiro provedor do `pickcenter` que traz `moneyline`. Sem `pickcenter` ou sem `moneyline`, tudo nulo."""
    for pick in summary.get("pickcenter") or []:
        moneyline = pick.get("moneyline")
        if not moneyline:
            continue

        def odds(side: str, moment: str, line: Mapping[str, Any] = moneyline) -> int | None:
            return parse_american_odds(((line.get(side) or {}).get(moment) or {}).get("odds"))

        return MoneylineOdds(
            provider=(pick.get("provider") or {}).get("name"),
            home_open=odds("home", "open"),
            draw_open=odds("draw", "open"),
            away_open=odds("away", "open"),
            home_line=odds("home", "close"),
            draw_line=odds("draw", "close"),
            away_line=odds("away", "close"),
            over_under=_parse_float(pick.get("overUnder")),
        )
    return MoneylineOdds()


def _did_sub(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, Mapping) and isinstance(value.get("didSub"), bool):
        return bool(value["didSub"])
    return None


def _optional_int(value: Any) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def parse_lineups(summary: Mapping[str, Any]) -> list[tuple[str, str | None, Mapping[str, Any]]]:
    """(`side`, `formation`, atleta) de cada elenco publicado. Sem nome de atleta (ADR-0020)."""
    entries = []
    for roster in summary.get("rosters") or []:
        side = str(roster.get("homeAway", ""))
        formation = roster.get("formation")
        for athlete in roster.get("roster") or []:
            entries.append((side, str(formation) if formation else None, athlete))
    return entries


Clock = Callable[[], datetime]


def _now() -> datetime:
    return datetime.now(tz=UTC)


@dataclass
class CaptureSession:
    """Requisições de uma captura: espaçadas, sem nova tentativa em recusa, no máximo uma em falha transitória."""

    capture_id: str
    capture_kind: str
    fetch: Fetcher = urllib_fetch
    clock: Clock = _now
    sleep: Callable[[float], None] = time.sleep
    spacing_seconds: float = REQUEST_SPACING_SECONDS

    def __post_init__(self) -> None:
        if self.capture_kind not in CAPTURE_KINDS:
            raise ValueError(f"capture_kind deve ser um de {CAPTURE_KINDS}")
        self.log: list[CaptureLogRow] = []
        self.raw_payloads: dict[str, bytes] = {}
        self._requested = False

    def _attempt(self, url: str) -> tuple[int, bytes, str | None]:
        try:
            status, raw = self.fetch(url)
        except urllib.error.URLError as error:
            if isinstance(error.reason, TimeoutError):
                return TIMEOUT_STATUS, b"", "timeout"
            return REFUSED_STATUS, b"", f"refused: {error.reason}"
        except TimeoutError:
            return TIMEOUT_STATUS, b"", "timeout"
        except OSError as error:
            return REFUSED_STATUS, b"", f"refused: {error}"
        return status, raw, None if status == 200 else f"http {status}"

    def get_json(self, url: str, name: str) -> tuple[Any | None, datetime, str | None]:
        """JSON, instante da leitura e SHA-256 do bruto. Falha vira linha no log e `None`."""
        if self._requested:
            self.sleep(self.spacing_seconds)
        self._requested = True
        requested_at = self.clock()
        status, raw, error = self._attempt(url)
        if status == TIMEOUT_STATUS or status in TRANSIENT_STATUSES or status >= 500:
            self.sleep(self.spacing_seconds * 5)
            requested_at = self.clock()
            status, raw, error = self._attempt(url)
        payload, sha256 = None, None
        if status == 200 and raw:
            sha256 = hashlib.sha256(raw).hexdigest()
            try:
                payload = json.loads(raw)
                self.raw_payloads[name] = raw
            except ValueError:
                error = "invalid json"
        elif status == 200:
            error = "empty body"
        self.log.append(
            CaptureLogRow(
                capture_id=self.capture_id,
                capture_kind=self.capture_kind,
                url=url,
                requested_at_utc=_format_utc(requested_at),
                http_status=status if status > 0 else None,
                bytes=len(raw) if raw else None,
                raw_sha256=sha256,
                error=error,
            )
        )
        return payload, requested_at, sha256 if payload is not None else None


@dataclass(frozen=True)
class _EventSource:
    event: ScoreboardEvent
    scoreboard_sha256: str | None
    read_at: datetime


def _pick_event(candidates: Sequence[_EventSource]) -> _EventSource | None:
    """Evento não adiado tem prioridade; entre iguais, o de horário mais tarde (o remarcado)."""
    if not candidates:
        return None
    return max(candidates, key=lambda source: (not source.event.postponed, source.event.kickoff_utc))


def _odds_row(
    session: CaptureSession,
    key: str | None,
    source: _EventSource,
    status: str,
    previous_kickoffs: Mapping[str, str] | None,
) -> tuple[OddsSnapshotRow, list[LineupSnapshotRow]]:
    event = source.event
    summary, read_at, summary_sha256 = (None, source.read_at, None)
    if status != UNMAPPED_TEAM:
        summary, read_at, summary_sha256 = session.get_json(summary_url(event.event_id), f"summary_{event.event_id}")
        if summary is None:
            read_at = source.read_at
    odds = parse_moneyline(summary) if summary is not None else MoneylineOdds()
    lineups = parse_lineups(summary) if summary is not None else []
    availability = availability_status(read_at, event.kickoff_utc, event.time_valid)
    previous = (previous_kickoffs or {}).get(key) if key else None
    captured_at = _format_utc(read_at)
    row = OddsSnapshotRow(
        match_key=key,
        espn_event_id=event.event_id,
        capture_id=session.capture_id,
        capture_kind=session.capture_kind,
        captured_at_utc=captured_at,
        kickoff_utc=event.kickoff_utc or None,
        kickoff_confirmed=event.time_valid is True,
        kickoff_changed_from_previous_capture=None if previous is None else previous != event.kickoff_utc,
        minutes_to_kickoff=_minutes_to_kickoff(read_at, event.kickoff_utc),
        status=status,
        espn_status=event.espn_status or None,
        availability_status=availability,
        usable_as_feature=(
            status == LISTED and availability == PRE_CLOSE and session.capture_kind != EVALUATION_ONLY_KIND
        ),
        espn_home_name=event.home_name or None,
        espn_away_name=event.away_name or None,
        provider=odds.provider,
        ml_home_open=odds.home_open,
        ml_draw_open=odds.draw_open,
        ml_away_open=odds.away_open,
        ml_home_line_at_capture=odds.home_line,
        ml_draw_line_at_capture=odds.draw_line,
        ml_away_line_at_capture=odds.away_line,
        final_close=session.capture_kind == EVALUATION_ONLY_KIND and event.espn_status in FINISHED_STATUSES,
        over_under=odds.over_under,
        odds_available=odds.available,
        roster_available=bool(lineups),
        scoreboard_sha256=source.scoreboard_sha256,
        raw_sha256=summary_sha256,
    )

    def athlete_id(entry: Mapping[str, Any]) -> str | None:
        identifier = (entry.get("athlete") or {}).get("id")
        return str(identifier) if identifier else None

    lineup_rows = [
        LineupSnapshotRow(
            match_key=key,
            espn_event_id=event.event_id,
            capture_id=session.capture_id,
            captured_at_utc=captured_at,
            side=side,
            formation=formation,
            espn_athlete_id=athlete_id(athlete),
            starter=athlete.get("starter") if isinstance(athlete.get("starter"), bool) else None,
            subbed_in=_did_sub(athlete.get("subbedIn")),
            subbed_out=_did_sub(athlete.get("subbedOut")),
            position=((athlete.get("position") or {}).get("abbreviation")) or None,
            formation_place=_optional_int(athlete.get("formationPlace")),
            availability_status=availability,
            raw_sha256=summary_sha256,
        )
        for side, formation, athlete in lineups
    ]
    return row, lineup_rows


def _missing_row(session: CaptureSession, match: CalendarMatch) -> OddsSnapshotRow:
    """Jogo do calendário sem evento na ESPN: todos os campos da fonte nulos."""
    return OddsSnapshotRow(
        match_key=match.match_key,
        espn_event_id=None,
        capture_id=session.capture_id,
        capture_kind=session.capture_kind,
        captured_at_utc=_format_utc(session.clock()),
        kickoff_utc=None,
        kickoff_confirmed=None,
        kickoff_changed_from_previous_capture=None,
        minutes_to_kickoff=None,
        status=MISSING_FROM_SOURCE,
        espn_status=None,
        availability_status=None,
        usable_as_feature=False,
        espn_home_name=None,
        espn_away_name=None,
        provider=None,
        ml_home_open=None,
        ml_draw_open=None,
        ml_away_open=None,
        ml_home_line_at_capture=None,
        ml_draw_line_at_capture=None,
        ml_away_line_at_capture=None,
        final_close=False,
        over_under=None,
        odds_available=False,
        roster_available=False,
        scoreboard_sha256=None,
        raw_sha256=None,
    )


def capture_round(
    session: CaptureSession,
    calendar: Sequence[CalendarMatch],
    registry: ClubRegistry | None,
    previous_kickoffs: Mapping[str, str] | None = None,
) -> PrefechamentoCapture:
    """Uma captura (`C1`–`C4`) dos jogos do calendário: scoreboards dos dias, depois um `summary` por jogo.

    Evento com os dois clubes no cadastro mas fora do calendário pedido é de outra rodada e fica de fora.
    Evento com clube fora do cadastro vira linha `unmapped_team`, sem `match_key` e sem `summary`.
    """
    events_by_id: dict[str, _EventSource] = {}
    for day in scoreboard_dates(match.kickoff_utc for match in calendar):
        payload, read_at, sha256 = session.get_json(scoreboard_url(day), f"scoreboard_{day}")
        if payload is None:
            continue
        for event in parse_scoreboard(payload, registry):
            events_by_id.setdefault(event.event_id, _EventSource(event, sha256, read_at))

    by_pair: dict[tuple[str, str], list[_EventSource]] = {}
    unmapped: list[_EventSource] = []
    for source in events_by_id.values():
        event = source.event
        if event.home_club_id is not None and event.away_club_id is not None:
            by_pair.setdefault((event.home_club_id, event.away_club_id), []).append(source)
        else:
            unmapped.append(source)

    result = PrefechamentoCapture()
    for match in calendar:
        chosen = _pick_event(by_pair.get((match.home_club_id, match.away_club_id), []))
        if chosen is None:
            result.odds_snapshots.append(_missing_row(session, match))
            continue
        status = POSTPONED if chosen.event.postponed else LISTED
        row, lineup_rows = _odds_row(session, match.match_key, chosen, status, previous_kickoffs)
        result.odds_snapshots.append(row)
        result.lineup_snapshots.extend(lineup_rows)
    for source in unmapped:
        row, _ = _odds_row(session, None, source, UNMAPPED_TEAM, previous_kickoffs)
        result.odds_snapshots.append(row)
    result.capture_log = list(session.log)
    return result


def _write_csv(path: Path, row_type: type, rows: Iterable[Any]) -> None:
    columns = [column.name for column in fields(row_type)]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: "" if value is None else value for key, value in asdict(row).items()})


def write_capture(session: CaptureSession, result: PrefechamentoCapture, output_dir: Path = DEFAULT_OUTPUT_DIR) -> Path:
    """Grava o pacote da captura (bruto + três tabelas) numa pasta nova. Recusa sobrescrever (captura imutável)."""
    package_dir = output_dir / session.capture_id
    if package_dir.exists():
        raise FileExistsError(f"captura {session.capture_id} já gravada em {package_dir}")
    (package_dir / "raw").mkdir(parents=True)
    for name, raw in session.raw_payloads.items():
        (package_dir / "raw" / f"{name}.json").write_bytes(raw)
    _write_csv(package_dir / "espn_capture_log.csv", CaptureLogRow, result.capture_log)
    _write_csv(package_dir / "espn_odds_snapshots.csv", OddsSnapshotRow, result.odds_snapshots)
    _write_csv(package_dir / "espn_lineup_snapshots.csv", LineupSnapshotRow, result.lineup_snapshots)
    return package_dir


# --- Agenda das capturas (workflow `espn-prefechamento.yml`, card #96) --------------------------------------------

C1_BEFORE_FIRST = timedelta(hours=24)
C2_BEFORE_FIRST = timedelta(minutes=90)
C3_BEFORE_MATCH = timedelta(minutes=45)
C4_AFTER_LAST = timedelta(hours=3)
DEFAULT_LOOKBACK = timedelta(minutes=60)
C4_LOOKBACK = timedelta(hours=24)
CALENDAR_STATUSES = frozenset({"scheduled", "finished", "live", "in_play", "paused"})


@dataclass(frozen=True)
class PlannedCapture:
    capture_id: str
    capture_kind: str
    target_utc: datetime
    matches: tuple[CalendarMatch, ...]


def _round_label(season: int, round_number: int) -> str:
    return f"{season}-R{round_number:02d}"


def plan_captures(
    calendar: Sequence[CalendarMatch],
    now: datetime,
    captured: Iterable[str] = (),
    lookback: timedelta = DEFAULT_LOOKBACK,
) -> list[PlannedCapture]:
    """Capturas devidas agora e ainda não gravadas (contrato v0, seção "Quando capturar").

    Uma captura vale de `target_utc` até `target_utc + lookback`, e as de antes do jogo nunca passam do início dele
    (C1 e C2: primeiro jogo da rodada; C3: o próprio jogo). Atraso do agendador dentro da janela não perde captura;
    captura já gravada (`captured`) não se repete. Jogo sem rodada fica de fora.
    """
    done = set(captured)
    rounds: dict[tuple[int, int], list[CalendarMatch]] = {}
    for match in calendar:
        if match.round is not None:
            rounds.setdefault((match.season, match.round), []).append(match)
    due: list[PlannedCapture] = []

    def consider(
        capture_id: str, kind: str, target: datetime, deadline: datetime, matches: tuple[CalendarMatch, ...]
    ) -> None:
        if capture_id not in done and target <= now < deadline:
            due.append(PlannedCapture(capture_id, kind, target, matches))

    for (season, round_number), matches in sorted(rounds.items()):
        ordered = tuple(sorted(matches, key=lambda match: match.kickoff_utc))
        first, last = ordered[0].kickoff_utc, ordered[-1].kickoff_utc
        label = _round_label(season, round_number)
        for kind, target in (("C1", first - C1_BEFORE_FIRST), ("C2", first - C2_BEFORE_FIRST)):
            consider(f"{label}-{kind}", kind, target, min(target + lookback, first), ordered)
        for match in ordered:
            target = match.kickoff_utc - C3_BEFORE_MATCH
            capture_id = f"{label}-C3-{match.home_club_id}-{match.away_club_id}"
            consider(capture_id, "C3", target, min(target + lookback, match.kickoff_utc), (match,))
        target = last + C4_AFTER_LAST
        consider(f"{label}-C4", "C4", target, target + C4_LOOKBACK, ordered)
    return sorted(due, key=lambda capture: (capture.target_utc, capture.capture_id))


def calendar_from_predictions(payload: Mapping[str, Any]) -> list[CalendarMatch]:
    """Calendário a partir do `predictions.json` publicado: rodada, clubes e `kickoff_utc` confirmado.

    Jogo sem horário confirmado ou adiado sem data nova fica de fora: não há instante para agendar.
    """
    season = int(payload["season"])
    calendar = []
    for match in payload.get("matches") or []:
        kickoff = parse_utc(match.get("kickoff_utc"))
        if kickoff is None or str(match.get("status", "")).lower() not in CALENDAR_STATUSES:
            continue
        round_number = match.get("round")
        calendar.append(
            CalendarMatch(
                season=season,
                home_club_id=str(match["home_id"]),
                away_club_id=str(match["away_id"]),
                kickoff_utc=kickoff,
                round=int(round_number) if round_number is not None else None,
            )
        )
    return calendar


def captured_ids(store_dir: Path) -> set[str]:
    """Capturas já gravadas no destino (uma pasta por `capture_id`)."""
    return {path.name for path in store_dir.iterdir() if path.is_dir()} if store_dir.exists() else set()


def _read_predictions(location: str, fetch: Fetcher = urllib_fetch) -> Any:
    if location.startswith("https://"):
        status, raw = fetch(location)
        if status != 200 or not raw:
            raise RuntimeError(f"predictions.json indisponível (HTTP {status})")
        return json.loads(raw)
    return json.loads(Path(location).read_text(encoding="utf-8"))


def _parse_now(text: str | None) -> datetime:
    if not text:
        return _now()
    moment = parse_utc(text)
    if moment is None:
        raise ValueError(f"--now inválido: {text}")
    return moment


def run(arguments: argparse.Namespace) -> list[str]:
    """Planeja e, fora do `--dry-run`, captura e grava. Devolve linhas de resumo sem nenhum valor de odds."""
    now = _parse_now(arguments.now)
    store = Path(arguments.store)
    calendar = calendar_from_predictions(_read_predictions(arguments.predictions))
    planned = plan_captures(calendar, now, captured_ids(store), timedelta(minutes=arguments.lookback_minutes))
    lines = [f"agora: {_format_utc(now)}; jogos no calendário: {len(calendar)}; capturas devidas: {len(planned)}"]
    if not planned:
        return lines
    registry = None if arguments.dry_run else load_club_registry()
    for capture in planned:
        if arguments.dry_run:
            lines.append(f"- {capture.capture_id} ({len(capture.matches)} jogo(s)): só planejada (dry-run)")
            continue
        session = CaptureSession(capture.capture_id, capture.capture_kind)
        result = capture_round(session, capture.matches, registry)
        write_capture(session, result, store)
        failures = sum(1 for entry in result.capture_log if entry.error)
        statuses = sorted({row.status for row in result.odds_snapshots})
        lines.append(
            f"- {capture.capture_id}: {len(result.capture_log)} requisições ({failures} com erro), "
            f"{len(result.odds_snapshots)} linhas de jogo ({', '.join(statuses)}), "
            f"{len(result.lineup_snapshots)} linhas de escalação"
        )
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capturas pré-fechamento da ESPN devidas agora (card #96).")
    parser.add_argument("--predictions", default=PREDICTIONS_URL, help="predictions.json publicado (URL ou arquivo)")
    parser.add_argument("--store", default=str(DEFAULT_OUTPUT_DIR), help="destino privado, uma pasta por captura")
    parser.add_argument("--now", help="instante de referência em UTC (testes); padrão: agora")
    parser.add_argument("--lookback-minutes", type=int, default=int(DEFAULT_LOOKBACK.total_seconds() // 60))
    parser.add_argument("--dry-run", action="store_true", help="só planeja: nenhuma requisição à ESPN")
    parser.add_argument("--summary", help="arquivo para acrescentar o resumo (GITHUB_STEP_SUMMARY)")
    arguments = parser.parse_args(argv)
    lines = run(arguments)
    text = "\n".join(lines)
    print(text)
    if arguments.summary:
        with Path(arguments.summary).open("a", encoding="utf-8") as handle:
            handle.write("## ESPN pré-fechamento\n\n" + text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
