"""Atualiza os placares do modo Ao vivo (`live_round_scores`, migração 0007) durante a rodada.

Lê SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY do ambiente ou do `.env` da raiz do repositório. A chave de serviço
fica só na máquina do dono: nunca vai para o navegador nem para o repositório.

Exemplos:
  python scripts/update_live_scores.py --init-round 38 --predictions https://vitorbsp.github.io/aindada/data/api/seasons/2026/predictions.json
  python scripts/update_live_scores.py --match 2026-palmeiras-flamengo --score 1-0 --status live --minute 34
  python scripts/update_live_scores.py --match 2026-palmeiras-flamengo --score 1-0 --status ht
  python scripts/update_live_scores.py --match 2026-palmeiras-flamengo --score 2-1 --status finished
  python scripts/update_live_scores.py --from-json placares.json
  python scripts/update_live_scores.py --list
  python scripts/update_live_scores.py --watch          # placares automáticos da football-data.org (Ctrl+C para parar)

--watch lê também FOOTBALL_DATA_ORG_TOKEN e confere a fonte a cada 30 s (o plano gratuito aceita 10 chamadas por
minuto). Jogo da fonte vira linha pelo `source_match_id` do predictions.json publicado. O minuto vem da fonte quando
ela informa; senão é estimado pelo horário do pontapé (1º tempo até 48', depois 15 min de intervalo).

JSON aceito: {"round": 38, "matches": [{"match_id": "...", "score": "1-0", "status": "live", "minute": 34}, ...]}
ou uma lista desses objetos, cada um com "round". Jogo que não começou vai como "scheduled", sem placar.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TABLE = "live_round_scores"
HISTORY_TABLE = "live_round_snapshots"
STATUSES = ("scheduled", "live", "ht", "finished")
MATCH_ID = re.compile(r"^(\d{4})-[a-z0-9-]+$")
SCORE = re.compile(r"^\s*(\d{1,2})\s*[-x×:]\s*(\d{1,2})\s*$", re.IGNORECASE)
MAX_GOALS = 30
MAX_MINUTE = 130
# Acréscimo (H011d): a coluna `added_minute` da migração 0012 aceita 0–15; acima disso grava 15.
MAX_ADDED_MINUTE = 15
ESPN_CLOCK = re.compile(r"^(\d{1,3})'?(?:\s*\+\s*(\d{1,2})'?)?$")
MAX_ROUND = 38
HALF_TIME_MINUTE = 45
BRASILIA_OFFSET = timezone(timedelta(hours=-3))
TIMEOUT_SECONDS = 15
FOOTBALL_DATA_URL = "https://api.football-data.org/v4/competitions/{competition}/matches"
SITE_URL = "https://vitorbsp.github.io/aindada"
# Ligas com página ao vivo: código na fonte → (código no site e no banco, arquivo de clubes com os nomes da fonte).
LIVE_LEAGUES = {
    "PD": ("la-liga", "clubs_la_liga.csv"),
    "PL": ("premier-league", "clubs_premier_league.csv"),
}
REHEARSAL_COMPETITIONS = ("BSA", "PL", "PD", "SA", "BL1", "FL1", "CL", "DED", "PPL", "ELC")
PREDICTIONS_URL = "https://vitorbsp.github.io/aindada/data/api/seasons/2026/predictions.json"
SOURCE_STATUS = {"IN_PLAY": "live", "LIVE": "live", "PAUSED": "ht", "FINISHED": "finished"}
NON_PLAYING_SOURCE_STATUS = {
    "POSTPONED": "postponed",
    "SUSPENDED": "suspended",
    "CANCELLED": "cancelled",
}
FIRST_HALF_END = 48
HALF_TIME_BREAK = 15
LAST_MINUTE = 95
LIVE_SOURCES = ("espn", "football-data", "off", "manual")
DEFAULT_STATE_FILE = ROOT / "data" / "snapshots" / "live_manual_locks.json"
DEFAULT_HISTORY_DIR = ROOT / "data" / "snapshots"
DEFAULT_GOAL_WINDOW_SECONDS = 90
DEFAULT_HEARTBEAT_SECONDS = 60
DEFAULT_STALE_AFTER_SECONDS = 180
FRESHNESS_STATES = (
    "connected_fresh",
    "connected_stale_scores",
    "source_unavailable",
    "last_valid_cached",
    "round_not_started",
    "round_finished",
)
ESPN_LEAGUES = {"BSA": "bra.1", "PL": "eng.1", "PD": "esp.1"}
ESPN_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard"
ESPN_ALIASES = {
    "Atlético-MG": "atletico-mg",
    "Athletico-PR": "athletico-pr",
    "Bragantino": "bragantino",
    "Red Bull Bragantino": "bragantino",
    "Vasco da Gama": "vasco",
    "Vasco": "vasco",
    "Botafogo": "botafogo",
    "Man United": "manchester-united",
    "Man City": "manchester-city",
    "Tottenham": "tottenham",
    "Tottenham Hotspur": "tottenham",
    "Wolverhampton": "wolverhampton",
    "Wolves": "wolverhampton",
    "Newcastle": "newcastle-united",
    "West Ham": "west-ham",
    "Nottm Forest": "nottingham-forest",
    "Nottingham Forest": "nottingham-forest",
    "Brighton": "brighton",
    "Bournemouth": "bournemouth",
    "Ipswich": "ipswich-town",
    "Coventry": "coventry-city",
    "Leicester": "leicester-city",
    "Leeds": "leeds-united",
}


class LiveScoreError(ValueError):
    """Entrada inválida: a mensagem diz o que corrigir."""


@dataclass(frozen=True)
class LiveScore:
    match_id: str
    status: str
    home_goals: int | None = None
    away_goals: int | None = None
    minute: int | None = None
    round: int | None = None
    competition: str = "serie-a"
    # De onde veio a leitura (espn, football-data); não vai ao banco. Serve para o minuto poder descer quando a fonte
    # muda (a estimativa da football-data pode estar à frente do relógio real da ESPN).
    source: str = field(default="", compare=False)
    # Expulsões por lado (H011, migração 0011). Opcionais: None = a fonte não informou; a página conta como 0.
    home_red_cards: int | None = None
    away_red_cards: int | None = None
    # Acréscimo do relógio da ESPN (H011d, migração 0012): o k de `90'+k'` e `45'+k'`, 0 fora do acréscimo, até
    # MAX_ADDED_MINUTE. None = a fonte não informou (football-data, intervalo, gravação desligada).
    added_minute: int | None = None

    @property
    def season(self) -> int:
        return int(self.match_id[:4])

    def as_row(self) -> dict[str, Any]:
        """Linha para o PostgREST; sem `round` quando ele não foi informado (atualização de linha existente)."""
        row: dict[str, Any] = {
            "season": self.season,
            "match_id": self.match_id,
            "status": self.status,
            "home_goals": self.home_goals,
            "away_goals": self.away_goals,
            "minute": self.minute,
        }
        if self.round is not None:
            row["round"] = self.round
        if self.competition != "serie-a":
            # Só as ligas mandam a coluna (migração 0009): a Série A grava igual a antes da migração.
            row["competition"] = self.competition
        # Só com valor: sem expulsões lidas (ou com a gravação desligada) a linha fica igual à de antes da 0011.
        if self.home_red_cards is not None and self.away_red_cards is not None:
            row["home_red_cards"] = self.home_red_cards
            row["away_red_cards"] = self.away_red_cards
        # Só com valor: sem acréscimo lido (ou com a gravação desligada) a linha fica igual à de antes da 0012.
        if self.added_minute is not None:
            row["added_minute"] = self.added_minute
        return row


def batches_by_keys(rows: Sequence[Mapping[str, Any]]) -> list[list[dict[str, Any]]]:
    """Lote dividido por conjunto de chaves: o PostgREST recusa lote com chaves diferentes (PGRST102).

    Chave ausente continua a querer dizer "manter o valor do banco"; lote homogêneo segue em um só grupo.
    """
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(tuple(sorted(row)), []).append(dict(row))
    return list(groups.values())


def parse_score(text: str) -> tuple[int, int]:
    match = SCORE.match(text)
    if not match:
        raise LiveScoreError(f"placar inválido: {text!r} (use 1-0)")
    home, away = int(match.group(1)), int(match.group(2))
    if home > MAX_GOALS or away > MAX_GOALS:
        raise LiveScoreError(f"placar fora do limite: {text!r}")
    return home, away


def build_score(
    match_id: str,
    status: str,
    score: str | None = None,
    minute: int | None = None,
    round_number: int | None = None,
) -> LiveScore:
    """Valida como o banco (0007): sem placar antes do jogo, placar obrigatório depois do início, minuto ao vivo."""
    if not MATCH_ID.match(match_id):
        raise LiveScoreError(f"match_id inválido: {match_id!r} (ex.: 2026-palmeiras-flamengo)")
    if status not in STATUSES:
        raise LiveScoreError(f"status inválido: {status!r} (use {', '.join(STATUSES)})")
    if round_number is not None and not 1 <= round_number <= MAX_ROUND:
        raise LiveScoreError(f"rodada fora de 1–{MAX_ROUND}: {round_number}")
    if minute is not None and not 0 <= minute <= MAX_MINUTE:
        raise LiveScoreError(f"minuto fora de 0–{MAX_MINUTE}: {minute}")
    if status == "scheduled":
        if score is not None:
            raise LiveScoreError("jogo que não começou não tem placar (status scheduled sem --score)")
        return LiveScore(match_id, status, round=round_number)
    if score is None:
        raise LiveScoreError(f"status {status} precisa de --score")
    home, away = parse_score(score)
    if status == "live" and minute is None:
        raise LiveScoreError("status live precisa de --minute")
    if status == "ht" and minute is None:
        minute = HALF_TIME_MINUTE
    return LiveScore(match_id, status, home, away, minute, round_number)


def scores_from_document(document: Any) -> list[LiveScore]:
    """Lê o JSON local: objeto com `round` e `matches`, ou lista de jogos com `round` em cada um."""
    if isinstance(document, Mapping):
        default_round = document.get("round")
        items = document.get("matches")
    else:
        default_round, items = None, document
    if not isinstance(items, list) or not items:
        raise LiveScoreError("o JSON precisa de uma lista de jogos (ou {'round': N, 'matches': [...]})")
    scores = []
    for position, item in enumerate(items, start=1):
        if not isinstance(item, Mapping) or "match_id" not in item:
            raise LiveScoreError(f"jogo {position}: objeto sem match_id")
        score = item.get("score")
        if score is None and item.get("home_goals") is not None and item.get("away_goals") is not None:
            score = f"{item['home_goals']}-{item['away_goals']}"
        round_number = item.get("round", default_round)
        if round_number is None:
            raise LiveScoreError(f"jogo {position} ({item['match_id']}): falta a rodada (round)")
        try:
            scores.append(
                build_score(
                    str(item["match_id"]),
                    str(item.get("status", "scheduled")),
                    None if score is None else str(score),
                    None if item.get("minute") is None else int(item["minute"]),
                    int(round_number),
                )
            )
        except LiveScoreError as error:
            raise LiveScoreError(f"jogo {position} ({item['match_id']}): {error}") from error
    if len({score.match_id for score in scores}) != len(scores):
        raise LiveScoreError("o JSON repete um match_id")
    return scores


def round_from_predictions(predictions: Mapping[str, Any], round_number: int) -> list[LiveScore]:
    """Linhas iniciais (scheduled, sem placar) dos jogos da rodada que ainda não terminaram no snapshot."""
    pending = [
        match
        for match in predictions.get("matches", [])
        if match.get("round") == round_number and match.get("status") not in ("finished", "cancelled")
    ]
    if not pending:
        raise LiveScoreError(f"nenhum jogo pendente da rodada {round_number} no predictions.json")
    return [build_score(str(match["match_id"]), "scheduled", round_number=round_number) for match in pending]


def load_env_file(path: Path, environ: dict[str, str]) -> None:
    """`.env` simples (CHAVE=valor); não sobrescreve o que já está no ambiente."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in environ:
            environ[key] = value


Sender = Callable[[str, str, dict[str, str], bytes | None], tuple[int, str]]


def urllib_sender(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return int(response.status), response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return int(error.code), error.read().decode("utf-8", "replace")


@dataclass(frozen=True)
class LiveClient:
    base_url: str
    service_key: str
    send: Sender = urllib_sender

    def _headers(self, prefer: str) -> dict[str, str]:
        return {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": prefer,
        }

    def _url(self, query: Mapping[str, str]) -> str:
        return f"{self.base_url.rstrip('/')}/rest/v1/{TABLE}?{urllib.parse.urlencode(query)}"

    def _call(self, method: str, query: Mapping[str, str], prefer: str, payload: Any = None) -> Any:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        status, text = self.send(method, self._url(query), self._headers(prefer), body)
        if status >= 300:
            raise RuntimeError(f"{TABLE}: HTTP {status}: {text[:300]}")
        return json.loads(text) if text.strip() else None

    def upsert(self, scores: Sequence[LiveScore], keep_existing: bool = False) -> list[dict[str, Any]]:
        """Grava linhas completas (com rodada). `keep_existing` não mexe em jogo que já está na tabela."""
        if any(score.round is None for score in scores):
            raise LiveScoreError("gravar linha nova exige a rodada (--round)")
        resolution = "ignore-duplicates" if keep_existing else "merge-duplicates"
        written: list[dict[str, Any]] = []
        for batch in batches_by_keys([score.as_row() for score in scores]):
            rows = self._call(
                "POST", {"on_conflict": "match_id"}, f"resolution={resolution},return=representation", batch
            )
            written.extend(rows or [])
        return written

    def update(self, score: LiveScore) -> dict[str, Any]:
        """Atualiza um jogo já na tabela (sem precisar repetir a rodada)."""
        row = {key: value for key, value in score.as_row().items() if key not in ("season", "match_id")}
        rows = self._call("PATCH", {"match_id": f"eq.{score.match_id}"}, "return=representation", row)
        if not rows:
            raise LiveScoreError(
                f"{score.match_id} ainda não está na tabela: informe --round N (ou rode --init-round antes)"
            )
        return dict(rows[0])

    def list(self, season: int, competition: str | None = None) -> list[dict[str, Any]]:
        query = {"season": f"eq.{season}", "select": "*", "order": "round.asc,match_id.asc"}
        if competition is not None:
            query["competition"] = f"eq.{competition}"
        return list(self._call("GET", query, "count=none") or [])


def read_json(source: str) -> Any:
    if source.startswith(("https://", "http://")):
        with urllib.request.urlopen(source, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    return json.loads(Path(source).read_text(encoding="utf-8"))


WATCH_BEFORE_KICKOFF = timedelta(minutes=15)
WATCH_AFTER_KICKOFF = timedelta(minutes=150)
WATCH_MAX_MINUTES = 300


def watch_minutes(predictions: Mapping[str, Any], now: datetime) -> int:
    """Minutos de monitoramento a partir de agora: até 150 min depois do último início de jogo sem placar oficial
    que já começou ou começa em até 15 min. Zero quando nenhum jogo está nessa janela (o agendamento encerra cedo)."""
    ends: list[datetime] = []
    # Série A: `matches` do predictions.json; ligas: `remaining` do forecast.json (só jogos sem placar oficial).
    for match in [*predictions.get("matches", []), *predictions.get("remaining", [])]:
        if match.get("status") in ("finished", "postponed", "cancelled") or not match.get("kickoff_utc"):
            continue
        kickoff = datetime.fromisoformat(str(match["kickoff_utc"]).replace("Z", "+00:00"))
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=UTC)
        if kickoff - WATCH_BEFORE_KICKOFF <= now <= kickoff + WATCH_AFTER_KICKOFF:
            ends.append(kickoff + WATCH_AFTER_KICKOFF)
    if not ends:
        return 0
    minutes = int((max(ends) - now).total_seconds() // 60) + 1
    return max(1, min(WATCH_MAX_MINUTES, minutes))


def plan_window_source(arguments: argparse.Namespace) -> str:
    """Snapshot publicado que define a janela: o predictions.json da Série A ou o forecast.json da liga."""
    if arguments.predictions:
        return str(arguments.predictions)
    if arguments.competition == "BSA":
        return PREDICTIONS_URL
    league = LIVE_LEAGUES.get(arguments.competition)
    if league is None:
        raise LiveScoreError(f"--plan-window não tem snapshot para {arguments.competition} (só BSA, PL e PD)")
    return f"{SITE_URL}/{league[0]}/data/forecast.json"


def describe(row: Mapping[str, Any]) -> str:
    score = "—" if row.get("home_goals") is None else f"{row['home_goals']}-{row['away_goals']}"
    minute = f" {row['minute']}'" if row.get("minute") is not None else ""
    return f"r{row.get('round')} {row['match_id']}: {score} {row['status']}{minute} ({row.get('updated_at', '')})"


def estimate_minute(kickoff: datetime, now: datetime) -> int:
    """Minuto aproximado de um jogo em andamento pelo horário do pontapé (sem o minuto da fonte)."""
    elapsed = max(1, int((now - kickoff).total_seconds() // 60) + 1)
    if elapsed <= FIRST_HALF_END:
        return elapsed
    return max(HALF_TIME_MINUTE + 1, min(elapsed - HALF_TIME_BREAK - (FIRST_HALF_END - HALF_TIME_MINUTE), LAST_MINUTE))


def _source_minute(match: Mapping[str, Any]) -> int | None:
    value = match.get("minute")
    try:
        minute = int(str(value).split("+", 1)[0])
    except (TypeError, ValueError):
        return None
    return minute if 0 <= minute <= MAX_MINUTE else None


def football_data_scores(
    payload: Mapping[str, Any], predictions: Mapping[str, Any], now: datetime
) -> tuple[list[LiveScore], list[str]]:
    """Jogos em andamento ou encerrados da fonte, já com o `match_id` e a rodada do snapshot publicado.

    Jogo que não começou não vira linha; jogo sem placar na fonte é pulado (nunca 0 x 0 inventado).
    """
    by_source = {
        str(match["source_match_id"]): match
        for match in predictions.get("matches", [])
        if match.get("source_match_id") is not None
    }
    scores: list[LiveScore] = []
    notes: list[str] = []
    for match in payload.get("matches", []):
        raw_status = str(match.get("status") or "")
        known = by_source.get(str(match.get("id")))
        non_playing = NON_PLAYING_SOURCE_STATUS.get(raw_status)
        if non_playing is not None:
            if known is not None:
                notes.append(f"{known['match_id']}: fonte informou status {non_playing} (sem placar fabricado)")
            continue
        status = SOURCE_STATUS.get(raw_status)
        if status is None:
            continue
        label = f"{(match.get('homeTeam') or {}).get('name')} x {(match.get('awayTeam') or {}).get('name')}"
        if known is None or known.get("round") is None:
            notes.append(f"fonte {match.get('id')} ({label}): fora do snapshot publicado, ignorado")
            continue
        if known.get("status") == "finished":
            continue
        full_time = (match.get("score") or {}).get("fullTime") or {}
        home, away = full_time.get("home"), full_time.get("away")
        if home is None or away is None:
            notes.append(f"{known['match_id']}: fonte ainda sem placar, aguardando")
            continue
        minute = None
        if status == "live":
            minute = _source_minute(match)
            if minute is None and match.get("utcDate"):
                kickoff = datetime.fromisoformat(str(match["utcDate"]).replace("Z", "+00:00"))
                minute = estimate_minute(kickoff, now)
            minute = 1 if minute is None else minute
        scores.append(build_score(str(known["match_id"]), status, f"{home}-{away}", minute, int(known["round"])))
    return scores, notes


def fetch_football_data(
    token: str, now: datetime, send: Sender = urllib_sender, competition: str = "BSA"
) -> dict[str, Any]:
    window = {"dateFrom": (now - timedelta(days=1)).date(), "dateTo": (now + timedelta(days=1)).date()}
    query = urllib.parse.urlencode({key: day.isoformat() for key, day in window.items()})
    headers = {"X-Auth-Token": token, "Accept": "application/json", "Cache-Control": "no-cache"}
    url = FOOTBALL_DATA_URL.format(competition=competition)
    status, text = send("GET", f"{url}?{query}", headers, None)
    if status >= 300:
        raise RuntimeError(f"football-data.org: HTTP {status}: {text[:200]}")
    payload: dict[str, Any] = json.loads(text)
    return payload


STATUS_RANK = {"scheduled": 0, "live": 1, "ht": 1, "finished": 2}
REGRESSION_CONFIRMATIONS = 3


class ScoreStabilizer:
    """Filtro contra a oscilação da fonte: a football-data.org às vezes devolve uma resposta antiga entre duas novas
    (gol que some e volta, jogo encerrado que volta a "ao vivo"). Avanço (gol a mais, status à frente) entra na hora
    por padrão, ou após `goal_confirmations` leituras iguais dentro de `goal_window_seconds` quando configurado;
    recuo só entra depois de aparecer igual em 3 leituras seguidas (gol anulado de verdade)."""

    def __init__(
        self,
        goal_confirmations: int = 1,
        goal_window_seconds: int = DEFAULT_GOAL_WINDOW_SECONDS,
    ) -> None:
        self.accepted: dict[str, LiveScore] = {}
        self._pending: dict[str, tuple[LiveScore, int]] = {}
        self._pending_goals: dict[str, tuple[LiveScore, int, datetime | None]] = {}
        self.goal_confirmations = max(1, goal_confirmations)
        self.goal_window_seconds = max(1, goal_window_seconds)

    def seed(self, rows: Sequence[Mapping[str, Any]]) -> None:
        for row in rows:
            if row.get("status") in STATUS_RANK and row.get("status") != "scheduled":
                self.accepted[str(row["match_id"])] = LiveScore(
                    str(row["match_id"]),
                    str(row["status"]),
                    row.get("home_goals"),
                    row.get("away_goals"),
                    row.get("minute"),
                    row.get("round"),
                    str(row.get("competition") or "serie-a"),
                )

    @staticmethod
    def _regresses(previous: LiveScore, reading: LiveScore) -> bool:
        goals_back = (reading.home_goals or 0) < (previous.home_goals or 0) or (reading.away_goals or 0) < (
            previous.away_goals or 0
        )
        return goals_back or STATUS_RANK[reading.status] < STATUS_RANK[previous.status]

    @staticmethod
    def _goal_advances(previous: LiveScore, reading: LiveScore) -> bool:
        return (reading.home_goals or 0) > (previous.home_goals or 0) or (reading.away_goals or 0) > (
            previous.away_goals or 0
        )

    def accept(self, reading: LiveScore, *, now: datetime | None = None, confirmed: bool = False) -> LiveScore | None:
        """A leitura que pode ser gravada, ou None se ela parece resposta antiga ou gol ainda não confirmado."""
        previous = self.accepted.get(reading.match_id)
        if previous is not None and self._regresses(previous, reading):
            seen, count = self._pending.get(reading.match_id, (reading, 0))
            same = (seen.status, seen.home_goals, seen.away_goals) == (
                reading.status,
                reading.home_goals,
                reading.away_goals,
            )
            count = count + 1 if same else 1
            self._pending[reading.match_id] = (reading, count)
            if count < REGRESSION_CONFIRMATIONS:
                return None
        if (
            previous is not None
            and not confirmed
            and self.goal_confirmations > 1
            and self._goal_advances(previous, reading)
        ):
            pending_entry = self._pending_goals.get(reading.match_id)
            if pending_entry is not None:
                seen_goal, count_goal, first_seen = pending_entry
                same_goal = (seen_goal.home_goals, seen_goal.away_goals) == (reading.home_goals, reading.away_goals)
                in_window = (
                    first_seen is None or now is None or (now - first_seen).total_seconds() <= self.goal_window_seconds
                )
                if same_goal and in_window:
                    count_goal += 1
                else:
                    count_goal = 1
                    first_seen = now
            else:
                count_goal = 1
                first_seen = now
            self._pending_goals[reading.match_id] = (reading, count_goal, first_seen)
            if count_goal < self.goal_confirmations:
                return None
        same_source = previous is not None and previous.source == reading.source and reading.source != ""
        if (
            previous is not None
            and same_source
            and previous.status == reading.status == "live"
            and previous.minute
            and reading.minute
        ):
            minute = max(previous.minute, reading.minute)
            added = reading.added_minute
            if minute != reading.minute:
                added = previous.added_minute
            elif previous.minute == minute and previous.added_minute is not None and added is not None:
                added = max(previous.added_minute, added)
            reading = replace(reading, minute=minute, added_minute=added)
        self._pending.pop(reading.match_id, None)
        self._pending_goals.pop(reading.match_id, None)
        self.accepted[reading.match_id] = reading
        return reading


def resolve_state_file(arguments: argparse.Namespace, environ: Mapping[str, str]) -> Path:
    explicit = getattr(arguments, "state_file", None) or environ.get("LIVE_STATE_FILE")
    return Path(explicit) if explicit else DEFAULT_STATE_FILE


def load_manual_locks(path: Path) -> dict[str, dict[str, Any]]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, Mapping):
        return {}
    return {
        str(match_id): dict(entry)
        for match_id, entry in data.items()
        if isinstance(entry, Mapping) and entry.get("origin") == "manual"
    }


def save_manual_locks(path: Path, locks: Mapping[str, Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(locks), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def mark_manual_lock(path: Path, score: LiveScore, now: datetime) -> None:
    locks = load_manual_locks(path)
    locks[score.match_id] = {
        "origin": "manual",
        "status": score.status,
        "home_goals": score.home_goals,
        "away_goals": score.away_goals,
        "locked_at": now.isoformat(),
    }
    save_manual_locks(path, locks)


def release_manual_lock(path: Path, target: str) -> list[str]:
    locks = load_manual_locks(path)
    if target == "all":
        released = sorted(locks)
        save_manual_locks(path, {})
        return released
    if target in locks:
        locks.pop(target)
        save_manual_locks(path, locks)
        return [target]
    return []


def load_aliases(path: Path) -> dict[str, str]:
    """Nome na fonte → club_id, como `ClubRegistry` (aliases, nome de exibição e o próprio ID)."""
    index: dict[str, str] = {}
    with path.open(encoding="utf-8") as clubs_file:
        for row in csv.DictReader(clubs_file):
            names = [alias.strip() for alias in row["aliases"].split("|") if alias.strip()]
            for name in (*names, row["display_name"], row["club_id"]):
                index[name.strip()] = row["club_id"]
    return index


def league_scores(
    payload: Mapping[str, Any], forecast: Mapping[str, Any], aliases: Mapping[str, str], competition: str, now: datetime
) -> tuple[list[LiveScore], list[str]]:
    """Jogos em andamento ou encerrados de uma liga europeia, com o `match_id` e a rodada do forecast publicado.

    A fonte não traz o nosso ID: o jogo é achado pelos dois clubes (nomes da fonte → club_id pelo arquivo de clubes).
    Mesmas regras da Série A: jogo sem placar na fonte é pulado, nunca 0 x 0 inventado.
    """
    by_pair = {(str(match["home_id"]), str(match["away_id"])): match for match in forecast.get("remaining", [])}
    scores: list[LiveScore] = []
    notes: list[str] = []
    for match in payload.get("matches", []):
        status = SOURCE_STATUS.get(str(match.get("status")))
        if status is None:
            continue
        home_name = str((match.get("homeTeam") or {}).get("name", "")).strip()
        away_name = str((match.get("awayTeam") or {}).get("name", "")).strip()
        home_id, away_id = aliases.get(home_name), aliases.get(away_name)
        known = by_pair.get((home_id, away_id)) if home_id and away_id else None
        if known is None:
            notes.append(f"fonte {match.get('id')} ({home_name} x {away_name}): fora do forecast publicado, ignorado")
            continue
        full_time = (match.get("score") or {}).get("fullTime") or {}
        home, away = full_time.get("home"), full_time.get("away")
        if home is None or away is None:
            notes.append(f"{known['match_id']}: fonte ainda sem placar, aguardando")
            continue
        minute = None
        if status == "live":
            minute = _source_minute(match)
            if minute is None and match.get("utcDate"):
                kickoff = datetime.fromisoformat(str(match["utcDate"]).replace("Z", "+00:00"))
                minute = estimate_minute(kickoff, now)
            minute = 1 if minute is None else minute
        score = build_score(str(known["match_id"]), status, f"{home}-{away}", minute, known.get("round"))
        scores.append(replace(score, competition=competition))
    return scores, notes


def rehearsal_scores(payload: Mapping[str, Any], now: datetime) -> tuple[list[LiveScore], dict[str, str]]:
    """Ensaio com qualquer liga da fonte: as mesmas leituras e o mesmo filtro, sem snapshot nem gravação.

    O `match_id` é só um rótulo local (`<ano>-fd-<id da fonte>`), nunca vai para o banco.
    """
    scores: list[LiveScore] = []
    labels: dict[str, str] = {}
    for match in payload.get("matches", []):
        status = SOURCE_STATUS.get(str(match.get("status")))
        full_time = (match.get("score") or {}).get("fullTime") or {}
        home, away = full_time.get("home"), full_time.get("away")
        if status is None or home is None or away is None or not match.get("utcDate"):
            continue
        kickoff = datetime.fromisoformat(str(match["utcDate"]).replace("Z", "+00:00"))
        match_id = f"{kickoff.year}-fd-{match.get('id')}"
        minute = None
        if status == "live":
            minute = _source_minute(match) or estimate_minute(kickoff, now)
        scores.append(build_score(match_id, status, f"{home}-{away}", minute))
        labels[match_id] = f"{(match.get('homeTeam') or {}).get('name')} x {(match.get('awayTeam') or {}).get('name')}"
    return scores, labels


def _espn_minute(status_obj: Mapping[str, Any], kickoff_raw: str | None, now: datetime) -> int:
    clock_text = str(status_obj.get("displayClock") or "").strip()
    match = re.match(r"^(\d{1,3})", clock_text)
    if match:
        minute = int(match.group(1))
        if 1 <= minute <= MAX_MINUTE:
            return minute
    if kickoff_raw:
        kickoff = datetime.fromisoformat(kickoff_raw.replace("Z", "+00:00"))
        return estimate_minute(kickoff, now)
    return 1


def espn_added_minute(status_obj: Mapping[str, Any]) -> int | None:
    """O k do relógio da ESPN (`90'+3'` → 3; `67'` → 0), limitado a MAX_ADDED_MINUTE; None sem relógio legível."""
    clock_text = str(status_obj.get("displayClock") or "").strip()
    match = ESPN_CLOCK.match(clock_text)
    if not match:
        return None
    return min(int(match.group(2) or 0), MAX_ADDED_MINUTE)


def fetch_espn(
    competition: str,
    send: Sender = urllib_sender,
) -> dict[str, Any]:
    espn_league = ESPN_LEAGUES.get(competition)
    if espn_league is None:
        raise LiveScoreError(f"ESPN sombra não configurada para {competition}")
    url = ESPN_URL.format(league=espn_league)
    headers = {"Accept": "application/json", "User-Agent": "ainda-da/1.0", "Cache-Control": "no-cache"}
    status, text = send("GET", url, headers, None)
    if status >= 300:
        raise RuntimeError(f"espn ({espn_league}): HTTP {status}: {text[:200]}")
    payload: dict[str, Any] = json.loads(text)
    return payload


def _espn_match_status(status_type: Mapping[str, Any]) -> str | None:
    state = str(status_type.get("state") or "").lower()
    name = str(status_type.get("name") or "").upper()
    if state == "pre" or name == "STATUS_SCHEDULED":
        return None
    if state == "post" or status_type.get("completed") is True or name in ("STATUS_FULL_TIME", "STATUS_FINAL"):
        return "finished"
    if state == "in":
        if name == "STATUS_HALFTIME":
            return "ht"
        return "live"
    return None


def _resolve_espn_club(competitor: Mapping[str, Any], aliases: Mapping[str, str]) -> tuple[str | None, str]:
    team = competitor.get("team") or {}
    candidates = [
        str(team.get("displayName") or "").strip(),
        str(team.get("shortDisplayName") or "").strip(),
        str(team.get("name") or "").strip(),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        club_id = aliases.get(candidate) or ESPN_ALIASES.get(candidate)
        if club_id:
            return club_id, candidate
    return None, candidates[0] if candidates else ""


def espn_red_cards(comp: Mapping[str, Any]) -> tuple[int, int] | None:
    """Expulsões por lado nos `details` do scoreboard da ESPN (`redCard: true`, inclui o segundo amarelo).

    Só conta o vermelho com `athletesInvolved` preenchido: sem atleta, a ESPN registra banco, comissão técnica e
    vermelho anulado pelo VAR, que não tiram jogador de campo (auditoria H011d, `docs/methodology/validation.md`).
    None quando o jogo não traz `details` (a fonte não informou); (0, 0) quando traz e não há vermelho.
    """
    details = comp.get("details")
    if not isinstance(details, list):
        return None
    sides = {
        str((item.get("team") or {}).get("id")): str(item.get("homeAway")) for item in comp.get("competitors") or []
    }
    counts = {"home": 0, "away": 0}
    for detail in details:
        if isinstance(detail, Mapping) and detail.get("redCard") is True and detail.get("athletesInvolved"):
            side = sides.get(str((detail.get("team") or {}).get("id")))
            if side in counts:
                counts[side] += 1
    return counts["home"], counts["away"]


def espn_scores(
    payload: Mapping[str, Any],
    snapshot: Mapping[str, Any],
    aliases: Mapping[str, str],
    competition: str,
    now: datetime,
    *,
    rehearsal: bool = False,
) -> tuple[list[LiveScore], list[str]]:
    """Lê placares do JSON público da ESPN para modo sombra (nunca grava 0x0 antes do início)."""
    entries = snapshot.get("matches", []) if competition == "serie-a" else snapshot.get("remaining", [])
    by_pair = {
        (str(entry["home_id"]), str(entry["away_id"])): entry
        for entry in entries
        if entry.get("home_id") and entry.get("away_id")
    }
    scores: list[LiveScore] = []
    notes: list[str] = []
    for event in payload.get("events", []):
        comp = (event.get("competitions") or [{}])[0]
        status_obj = comp.get("status") or {}
        status = _espn_match_status(status_obj.get("type") or {})
        if status is None:
            continue
        competitors = comp.get("competitors") or []
        home_comp = next((item for item in competitors if item.get("homeAway") == "home"), None)
        away_comp = next((item for item in competitors if item.get("homeAway") == "away"), None)
        if not home_comp or not away_comp:
            continue
        try:
            home_goals = int(home_comp["score"])
            away_goals = int(away_comp["score"])
        except (KeyError, TypeError, ValueError):
            continue
        home_id, home_name = _resolve_espn_club(home_comp, aliases)
        away_id, away_name = _resolve_espn_club(away_comp, aliases)
        kickoff_raw = str(event.get("date") or "") or None
        added: int | None = None
        if status == "live":
            minute: int | None = _espn_minute(status_obj, kickoff_raw, now)
            added = espn_added_minute(status_obj)
        elif status == "ht":
            minute = HALF_TIME_MINUTE
        else:
            minute = None
        if rehearsal:
            year = kickoff_raw[:4] if kickoff_raw and kickoff_raw[:4].isdigit() else str(now.year)
            match_id = f"{year}-espn-{event.get('id')}"
            rehearsal_score = build_score(match_id, status, f"{home_goals}-{away_goals}", minute)
            scores.append(replace(rehearsal_score, competition=competition))
            continue
        known = by_pair.get((home_id, away_id)) if home_id and away_id else None
        if known is None:
            notes.append(f"espn {event.get('id')} ({home_name} x {away_name}): fora do snapshot publicado")
            continue
        score = build_score(str(known["match_id"]), status, f"{home_goals}-{away_goals}", minute, known.get("round"))
        reds = espn_red_cards(comp)
        scores.append(
            replace(
                score,
                competition=competition,
                home_red_cards=reds[0] if reds else None,
                away_red_cards=reds[1] if reds else None,
                added_minute=added,
            )
        )
    return scores, notes


def compare_shadow_sources(
    fd_scores: Sequence[LiveScore],
    espn_list: Sequence[LiveScore],
    now: datetime,
) -> list[str]:
    """Compara football-data vs ESPN sem alterar o fluxo principal."""
    fd_by_id = {score.match_id: score for score in fd_scores}
    espn_by_id = {score.match_id: score for score in espn_list}
    lines: list[str] = []
    stamp = now.astimezone(BRASILIA_OFFSET).strftime("%H:%M:%S")
    for match_id in sorted(set(fd_by_id) | set(espn_by_id)):
        fd_row = fd_by_id.get(match_id)
        espn_row = espn_by_id.get(match_id)
        fd_desc = "ausente" if fd_row is None else f"{fd_row.home_goals}-{fd_row.away_goals} {fd_row.status}"
        espn_desc = "ausente" if espn_row is None else f"{espn_row.home_goals}-{espn_row.away_goals} {espn_row.status}"
        if fd_row is None and espn_row is not None:
            delta = "ESPN adiantada (fd ainda sem jogo)"
        elif espn_row is None and fd_row is not None:
            delta = "só football-data"
        elif fd_row == espn_row or (
            fd_row is not None
            and espn_row is not None
            and (fd_row.status, fd_row.home_goals, fd_row.away_goals)
            == (espn_row.status, espn_row.home_goals, espn_row.away_goals)
        ):
            delta = "igual"
        else:
            delta = "DIFERENÇA"
        lines.append(f"{stamp} [sombra ESPN] {match_id}: fd={fd_desc} | espn={espn_desc} | {delta}")
    return lines


def _parse_iso_utc(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def extract_source_updated_at(payload: Mapping[str, Any], source_ids: set[str] | None = None) -> str | None:
    """Maior `lastUpdated` válido informado pela fonte para os jogos da rodada; nunca inventa horário."""
    stamps: list[datetime] = []
    for match in payload.get("matches", []):
        if source_ids is not None and str(match.get("id")) not in source_ids:
            continue
        parsed = _parse_iso_utc(match.get("lastUpdated"))
        if parsed is not None:
            stamps.append(parsed.astimezone(UTC))
    if not stamps:
        return None
    return max(stamps).isoformat()


def extract_snapshot_metadata(predictions: Mapping[str, Any]) -> dict[str, Any]:
    """Extrai versões de dados/modelo e parâmetros do snapshot publicado para rastreabilidade (P03)."""
    model_raw = predictions.get("model")
    data_raw = predictions.get("data")
    model_info = model_raw if isinstance(model_raw, Mapping) else {}
    data_info = data_raw if isinstance(data_raw, Mapping) else {}
    return {
        "data_version": predictions.get("data_version") or data_info.get("version"),
        "model_version": predictions.get("model_version") or model_info.get("model_version"),
        "snapshot_generated_at": predictions.get("generated_at"),
        "n_simulations": predictions.get("n_simulations"),
        "seed": predictions.get("seed"),
    }


def classify_freshness(
    round_matches: Sequence[Mapping[str, Any]],
    *,
    observed_at: datetime | None,
    fetched_at: datetime | None,
    source_ok: bool,
    now: datetime,
    stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS,
) -> str:
    """Critério explícito de estado de conexão e atualidade dos placares (P02)."""
    statuses = [str(item.get("status") or "scheduled") for item in round_matches]
    if not source_ok:
        return "last_valid_cached" if observed_at is not None else "source_unavailable"
    if statuses and all(status in ("scheduled", "postponed") for status in statuses):
        return "round_not_started"
    if (
        statuses
        and all(status in ("finished", "cancelled", "postponed") for status in statuses)
        and any(status == "finished" for status in statuses)
    ):
        return "round_finished"
    if observed_at is None or fetched_at is None:
        return "connected_stale_scores"
    age_seconds = (now - observed_at).total_seconds()
    if age_seconds > stale_after_seconds:
        return "connected_stale_scores"
    return "connected_fresh"


@dataclass(frozen=True)
class HistoryClient:
    base_url: str
    service_key: str
    send: Sender = urllib_sender

    def _headers(self, prefer: str) -> dict[str, str]:
        return {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": prefer,
        }

    def _url(self, query: Mapping[str, str]) -> str:
        return f"{self.base_url.rstrip('/')}/rest/v1/{HISTORY_TABLE}?{urllib.parse.urlencode(query)}"

    def insert(self, snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Insere observação imutável de forma idempotente (`on_conflict=idempotency_key`)."""
        body = json.dumps(dict(snapshot), ensure_ascii=False).encode("utf-8")
        status, text = self.send(
            "POST",
            self._url({"on_conflict": "idempotency_key"}),
            self._headers("resolution=ignore-duplicates,return=representation"),
            body,
        )
        if status >= 300:
            raise RuntimeError(f"{HISTORY_TABLE}: HTTP {status}: {text[:300]}")
        return list(json.loads(text) or []) if text.strip() else []

    def fetch_history(
        self,
        competition: str,
        season: int,
        round_number: int,
        *,
        after_id: int = 0,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        query: dict[str, str] = {
            "competition": f"eq.{competition}",
            "season": f"eq.{season}",
            "round": f"eq.{round_number}",
            "order": "id.asc",
            "limit": str(limit),
            "offset": str(offset),
        }
        if after_id > 0:
            query["id"] = f"gt.{after_id}"
        status, text = self.send("GET", self._url(query), self._headers("count=none"), None)
        if status >= 300:
            raise RuntimeError(f"{HISTORY_TABLE}: HTTP {status}: {text[:300]}")
        return list(json.loads(text) or []) if text.strip() else []

    def fetch_latest(self, competition: str, season: int, round_number: int) -> dict[str, Any] | None:
        query = {
            "competition": f"eq.{competition}",
            "season": f"eq.{season}",
            "round": f"eq.{round_number}",
            "order": "id.desc",
            "limit": "1",
        }
        status, text = self.send("GET", self._url(query), self._headers("count=none"), None)
        if status >= 300:
            raise RuntimeError(f"{HISTORY_TABLE}: HTTP {status}: {text[:300]}")
        rows = list(json.loads(text) or []) if text.strip() else []
        return dict(rows[0]) if rows else None


class RoundHistoryRecorder:
    """Constrói observações imutáveis, deduplicadas e idempotentes do estado intrarrodada (P03)."""

    def __init__(
        self,
        competition: str,
        season: int,
        round_number: int,
        snapshot_meta: Mapping[str, Any],
        *,
        heartbeat_seconds: int = DEFAULT_HEARTBEAT_SECONDS,
        history_file: Path | None = None,
    ) -> None:
        self.competition = competition
        self.season = season
        self.round_number = round_number
        self.snapshot_meta = dict(snapshot_meta)
        self.heartbeat_seconds = max(1, heartbeat_seconds)
        self.history_file = history_file
        self.last_state_hash: str | None = None
        self.last_observed_at: datetime | None = None
        self.last_matches: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _canonical_matches(matches: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        normalized = [
            {
                "match_id": str(item["match_id"]),
                "status": str(item.get("status") or "scheduled"),
                "home_goals": item.get("home_goals"),
                "away_goals": item.get("away_goals"),
                "minute": item.get("minute"),
                "origin": str(item.get("origin") or "automatic"),
                "source_updated_at": item.get("source_updated_at"),
            }
            for item in matches
        ]
        return sorted(normalized, key=lambda item: item["match_id"])

    @staticmethod
    def _sporting_hash(canonical: Sequence[Mapping[str, Any]]) -> str:
        core = [
            {
                "match_id": item["match_id"],
                "status": item["status"],
                "home_goals": item["home_goals"],
                "away_goals": item["away_goals"],
                "minute": item["minute"],
                "origin": item["origin"],
            }
            for item in canonical
        ]
        encoded = json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _is_correction(self, canonical: Sequence[Mapping[str, Any]]) -> bool:
        for item in canonical:
            prev = self.last_matches.get(item["match_id"])
            if prev is None:
                continue
            prev_rank = STATUS_RANK.get(str(prev.get("status")), 0)
            curr_rank = STATUS_RANK.get(str(item.get("status")), 0)
            if curr_rank < prev_rank:
                return True
            if (item.get("home_goals") or 0) < (prev.get("home_goals") or 0) or (item.get("away_goals") or 0) < (
                prev.get("away_goals") or 0
            ):
                return True
        return False

    def build_observation(
        self,
        matches: Sequence[Mapping[str, Any]],
        *,
        observed_at: datetime,
        source: str = "football-data",
        source_updated_at: str | None = None,
        kind: str | None = None,
        probabilities: Mapping[str, Any] | None = None,
        calculated_at: datetime | None = None,
    ) -> dict[str, Any] | None:
        canonical = self._canonical_matches(matches)
        state_hash = self._sporting_hash(canonical)
        if kind == "baseline":
            obs_kind = "baseline"
            bucket = "baseline"
        elif self.last_state_hash is None or state_hash != self.last_state_hash:
            obs_kind = kind or ("correction" if self._is_correction(canonical) else "change")
            bucket = observed_at.astimezone(UTC).isoformat()
        else:
            if (
                self.last_observed_at is not None
                and (observed_at - self.last_observed_at).total_seconds() < self.heartbeat_seconds
            ):
                return None
            obs_kind = "heartbeat"
            bucket = str(int(observed_at.timestamp() // self.heartbeat_seconds))
        key_raw = f"{self.competition}:{self.season}:{self.round_number}:{obs_kind}:{state_hash}:{bucket}"
        idempotency_key = hashlib.sha256(key_raw.encode("utf-8")).hexdigest()
        gap_seconds = (
            max(0, int((observed_at - self.last_observed_at).total_seconds()))
            if self.last_observed_at is not None
            else None
        )
        record: dict[str, Any] = {
            "idempotency_key": idempotency_key,
            "competition": self.competition,
            "season": self.season,
            "round": self.round_number,
            "observation_kind": obs_kind,
            "source": source,
            "source_updated_at": source_updated_at,
            "observed_at": observed_at.astimezone(UTC).isoformat(),
            "calculated_at": calculated_at.astimezone(UTC).isoformat() if calculated_at else None,
            "data_version": self.snapshot_meta.get("data_version"),
            "model_version": self.snapshot_meta.get("model_version"),
            "snapshot_generated_at": self.snapshot_meta.get("snapshot_generated_at"),
            "n_simulations": self.snapshot_meta.get("n_simulations"),
            "seed": self.snapshot_meta.get("seed"),
            "matches": canonical,
            "probabilities": dict(probabilities) if probabilities is not None else None,
            "state_hash": state_hash,
            "gap_seconds": gap_seconds,
        }
        self.last_state_hash = state_hash
        self.last_observed_at = observed_at
        self.last_matches = {item["match_id"]: item for item in canonical}
        if self.history_file is not None:
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            with self.history_file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record


def watch(
    arguments: argparse.Namespace,
    environ: Mapping[str, str],
    send: Sender = urllib_sender,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    output: Callable[[str], None] = print,
) -> None:
    """Confere a fonte a cada `--interval` segundos e grava só o que mudou. `--once` faz uma volta só."""
    # Decisão do dono (2026-12-02, depois da medição da rodada 38): ESPN é a fonte principal do ao vivo, porque a
    # football-data.org gratuita chegou 11–20 min atrás nos gols e não marcou o intervalo. A football-data fica de
    # reserva, usada só quando a ESPN falha numa consulta. LIVE_SOURCE=football-data volta ao modo anterior.
    live_source = (getattr(arguments, "source", None) or environ.get("LIVE_SOURCE") or "espn").strip().lower()
    if live_source in ("off", "manual"):
        output(f"fonte automática desligada (LIVE_SOURCE={live_source}): usando apenas placares manuais")
        return
    if live_source not in ("espn", "football-data"):
        raise LiveScoreError(f"LIVE_SOURCE desconhecido: {live_source!r} (use espn, football-data ou off)")
    espn_primary = live_source == "espn" and arguments.competition in ESPN_LEAGUES
    # Expulsões (H011) só vão ao banco depois da migração 0011: LIVE_WRITE_RED_CARDS=1. Sem a variável, a linha gravada
    # é a mesma de antes (sem as colunas novas), então o monitor funciona com ou sem a migração aplicada.
    write_red_cards = environ.get("LIVE_WRITE_RED_CARDS") == "1"
    # Acréscimo (H011d) só vai ao banco depois da migração 0012: LIVE_WRITE_ADDED_MINUTE=1, no mesmo padrão.
    write_added_minute = environ.get("LIVE_WRITE_ADDED_MINUTE") == "1"
    shadow_espn = (
        bool(getattr(arguments, "shadow_espn", False) or environ.get("ESPN_SHADOW") == "1") and not espn_primary
    )
    token = environ.get("FOOTBALL_DATA_ORG_TOKEN", "")
    if not token and not espn_primary and not (shadow_espn and arguments.dry_run):
        raise LiveScoreError("--watch precisa de FOOTBALL_DATA_ORG_TOKEN (ambiente ou .env)")
    league = LIVE_LEAGUES.get(arguments.competition)
    rehearsal = arguments.competition != "BSA" and league is None
    if rehearsal:
        arguments.dry_run = True
        output(f"ensaio com {arguments.competition}: só leitura e filtro, nada é gravado")
    base_url = environ.get("SUPABASE_URL", "")
    service_key = environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not (base_url and service_key) and not arguments.dry_run:
        raise LiveScoreError("defina SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY (ambiente ou .env)")
    client = LiveClient(base_url, service_key, send)
    if league is not None:
        site_code, clubs_file = league
        predictions: Mapping[str, Any] = read_json(
            arguments.predictions or f"{SITE_URL}/{site_code}/data/forecast.json"
        )
        aliases = load_aliases(ROOT / "data" / "reference" / clubs_file)
        output(f"ao vivo de {site_code}: grava em live_round_scores com competition={site_code}")
    else:
        site_code = "serie-a"
        predictions = {} if rehearsal else read_json(arguments.predictions or PREDICTIONS_URL)
        clubs_path = ROOT / "data" / "reference" / "clubs.csv"
        aliases = load_aliases(clubs_path) if ((shadow_espn or espn_primary) and clubs_path.is_file()) else {}
    if espn_primary:
        output(f"fonte principal: ESPN ({ESPN_LEAGUES[arguments.competition]}); reserva: football-data.org")
    state_file = resolve_state_file(arguments, environ)
    goal_confirmations = int(getattr(arguments, "confirm_goals", None) or environ.get("LIVE_GOAL_CONFIRMATIONS") or 1)
    goal_window = int(
        getattr(arguments, "goal_window", None)
        or environ.get("LIVE_GOAL_WINDOW_SECONDS")
        or DEFAULT_GOAL_WINDOW_SECONDS
    )
    labels: dict[str, str] = {}
    stabilizer = ScoreStabilizer(goal_confirmations=goal_confirmations, goal_window_seconds=goal_window)
    season = int(predictions.get("season", arguments.season))
    if not arguments.dry_run:
        stabilizer.seed(client.list(season, league[0] if league else None))
    sent: dict[str, dict[str, Any]] = {key: score.as_row() for key, score in stabilizer.accepted.items()}
    seen_notes: set[str] = set()
    history_enabled = bool(getattr(arguments, "history", False) or environ.get("LIVE_HISTORY_ENABLED") == "1")
    history_file_arg = getattr(arguments, "history_file", None) or environ.get("LIVE_HISTORY_FILE")
    history_heartbeat = int(
        getattr(arguments, "history_heartbeat", None)
        or environ.get("LIVE_HISTORY_HEARTBEAT_SECONDS")
        or DEFAULT_HEARTBEAT_SECONDS
    )
    history_client = HistoryClient(base_url, service_key, send) if (history_enabled and not arguments.dry_run) else None
    round_entries = predictions.get("remaining", []) if league is not None else predictions.get("matches", [])
    open_rounds = [
        int(entry["round"])
        for entry in round_entries
        if entry.get("round") is not None and entry.get("status") not in ("finished", "cancelled")
    ]
    active_round = min(open_rounds) if open_rounds else None
    history_file = (
        Path(history_file_arg)
        if history_file_arg
        else (
            DEFAULT_HISTORY_DIR / f"live_history_{site_code}_{season}_r{active_round}.jsonl"
            if (history_enabled and active_round is not None)
            else None
        )
    )
    recorder: RoundHistoryRecorder | None = None
    if (history_enabled or history_file is not None) and active_round is not None and not rehearsal:
        try:
            recorder = RoundHistoryRecorder(
                site_code,
                season,
                active_round,
                extract_snapshot_metadata(predictions),
                heartbeat_seconds=history_heartbeat,
                history_file=history_file,
            )
        except Exception as history_error:
            output(f"aviso (histórico desligado): {history_error}")
    while True:
        now = clock()
        try:
            fd_scores: list[LiveScore] = []
            payload: Mapping[str, Any] = {}
            from_espn = False
            if espn_primary and not rehearsal:
                try:
                    espn_payload = fetch_espn(arguments.competition, send)
                    fd_scores, espn_notes = espn_scores(espn_payload, predictions, aliases, site_code, now)
                    fd_scores = [replace(score, source="espn") for score in fd_scores]
                    if not write_red_cards:
                        fd_scores = [replace(score, home_red_cards=None, away_red_cards=None) for score in fd_scores]
                    if not write_added_minute:
                        fd_scores = [replace(score, added_minute=None) for score in fd_scores]
                    from_espn = True
                    for note in espn_notes:
                        if note not in seen_notes:
                            seen_notes.add(note)
                            output(f"aviso (ESPN): {note}")
                except (LiveScoreError, RuntimeError, OSError, json.JSONDecodeError) as espn_error:
                    output(f"aviso (ESPN falhou, usando a football-data nesta consulta): {espn_error}")
            if token and not from_espn:
                payload = fetch_football_data(token, now, send, arguments.competition)
                if rehearsal:
                    fd_scores, labels = rehearsal_scores(payload, now)
                    notes: list[str] = []
                elif league is not None:
                    fd_scores, notes = league_scores(payload, predictions, aliases, league[0], now)
                else:
                    fd_scores, notes = football_data_scores(payload, predictions, now)
                fd_scores = [replace(score, source="football-data") for score in fd_scores]
                for note in notes:
                    if note not in seen_notes:
                        seen_notes.add(note)
                        output(f"aviso: {note}")
            manual_locks = load_manual_locks(state_file)
            stable: list[LiveScore] = []
            for reading in fd_scores:
                if reading.match_id in manual_locks:
                    output(f"bloqueado (origin: manual): {reading.match_id} (use --release para devolver)")
                    continue
                score = stabilizer.accept(reading, now=now)
                if score is None:
                    label = f" [{labels[reading.match_id]}]" if reading.match_id in labels else ""
                    output(f"segurado (parece resposta antiga da fonte): {describe(reading.as_row())}{label}")
                else:
                    stable.append(score)
            changed = [score for score in stable if sent.get(score.match_id) != score.as_row()]
            if changed and not arguments.dry_run:
                client.upsert(changed)
            for score in changed:
                sent[score.match_id] = score.as_row()
                label = f" [{labels[score.match_id]}]" if score.match_id in labels else ""
                output(f"{now.astimezone(BRASILIA_OFFSET):%H:%M:%S} {describe(score.as_row())}{label}")
            if (token or from_espn) and not fd_scores:
                output(
                    f"{now.astimezone(BRASILIA_OFFSET):%H:%M:%S} nenhum jogo de {arguments.competition} em andamento"
                )
            if recorder is not None:
                try:
                    source_by_match_id = _per_match_source_updated(payload, round_entries, active_round)
                    round_snapshot_matches = _build_round_history_matches(
                        round_entries,
                        active_round,
                        stabilizer.accepted,
                        manual_locks,
                        source_by_match_id,
                    )
                    source_updated = extract_source_updated_at(payload)
                    obs_source = "mixed" if manual_locks else ("espn" if from_espn else "football-data")
                    obs = recorder.build_observation(
                        round_snapshot_matches,
                        observed_at=now,
                        source=obs_source,
                        source_updated_at=source_updated,
                    )
                    if obs is not None and history_client is not None:
                        try:
                            history_client.insert(obs)
                        except RuntimeError as history_error:
                            output(f"aviso (histórico Supabase): {history_error}")
                except Exception as history_error:
                    output(f"aviso (histórico): {type(history_error).__name__}: {history_error}")
            if shadow_espn and arguments.competition in ESPN_LEAGUES:
                try:
                    espn_payload = fetch_espn(arguments.competition, send)
                    espn_list, espn_notes = espn_scores(
                        espn_payload,
                        predictions,
                        aliases,
                        site_code,
                        now,
                        rehearsal=rehearsal or not predictions,
                    )
                    for note in espn_notes:
                        if note not in seen_notes:
                            seen_notes.add(note)
                            output(f"aviso (sombra ESPN): {note}")
                    for line in compare_shadow_sources(fd_scores, espn_list, now):
                        output(line)
                    if not espn_list:
                        stamp_br = now.astimezone(BRASILIA_OFFSET).strftime("%H:%M:%S")
                        output(f"{stamp_br} [sombra ESPN] nenhum jogo de {arguments.competition} em andamento")
                except (LiveScoreError, RuntimeError, OSError, json.JSONDecodeError) as shadow_error:
                    output(f"aviso (sombra ESPN): {shadow_error}")
        except (RuntimeError, OSError, json.JSONDecodeError) as error:
            output(f"erro (tento de novo em {arguments.interval} s): {error}")
        if arguments.once:
            return
        sleep(arguments.interval)


def _per_match_source_updated(
    payload: Mapping[str, Any],
    round_entries: Sequence[Mapping[str, Any]],
    active_round: int | None,
) -> dict[str, str | None]:
    if active_round is None or not payload:
        return {}
    by_source_id = {
        str(entry["source_match_id"]): str(entry["match_id"])
        for entry in round_entries
        if entry.get("round") == active_round and entry.get("source_match_id") is not None
    }
    result: dict[str, str | None] = {}
    for match in payload.get("matches", []):
        match_id = by_source_id.get(str(match.get("id")))
        if match_id is None:
            continue
        parsed = _parse_iso_utc(match.get("lastUpdated"))
        result[match_id] = parsed.astimezone(UTC).isoformat() if parsed is not None else None
    return result


def _build_round_history_matches(
    round_entries: Sequence[Mapping[str, Any]],
    active_round: int | None,
    accepted: Mapping[str, LiveScore],
    manual_locks: Mapping[str, Mapping[str, Any]],
    source_by_match_id: Mapping[str, str | None],
) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for entry in round_entries:
        if entry.get("round") != active_round:
            continue
        match_id = str(entry["match_id"])
        if entry.get("status") == "finished":
            matches.append(
                {
                    "match_id": match_id,
                    "status": "finished",
                    "home_goals": entry.get("home_goals"),
                    "away_goals": entry.get("away_goals"),
                    "minute": None,
                    "origin": "snapshot",
                    "source_updated_at": None,
                }
            )
            continue
        lock = manual_locks.get(match_id)
        if lock is not None:
            matches.append(
                {
                    "match_id": match_id,
                    "status": lock.get("status", "scheduled"),
                    "home_goals": lock.get("home_goals"),
                    "away_goals": lock.get("away_goals"),
                    "minute": None,
                    "origin": "manual",
                    "source_updated_at": None,
                }
            )
            continue
        live_row = accepted.get(match_id)
        if live_row is not None:
            matches.append(
                {
                    "match_id": match_id,
                    "status": live_row.status,
                    "home_goals": live_row.home_goals,
                    "away_goals": live_row.away_goals,
                    "minute": live_row.minute,
                    "origin": "automatic",
                    "source_updated_at": source_by_match_id.get(match_id),
                }
            )
            continue
        matches.append(
            {
                "match_id": match_id,
                "status": str(entry.get("status") or "scheduled"),
                "home_goals": None,
                "away_goals": None,
                "minute": None,
                "origin": "snapshot",
                "source_updated_at": source_by_match_id.get(match_id),
            }
        )
    return matches


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Placares do modo Ao vivo (live_round_scores).")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--match", help="match_id do snapshot, ex.: 2026-palmeiras-flamengo")
    action.add_argument("--release", help="libera trava manual (origin: manual) de um match_id ou 'all'")
    action.add_argument("--backfill-history", help="reenvia arquivo JSONL de histórico para live_round_snapshots")
    action.add_argument("--from-json", help="arquivo JSON local com vários jogos")
    action.add_argument(
        "--init-round", type=int, help="cria a rodada inteira como scheduled (precisa de --predictions)"
    )
    action.add_argument("--list", action="store_true", help="mostra o que está na tabela")
    action.add_argument("--watch", action="store_true", help="placares automáticos da football-data.org")
    action.add_argument(
        "--plan-window", action="store_true", help="imprime quantos minutos vigiar agora (0 = nenhum jogo na janela)"
    )
    parser.add_argument("--interval", type=int, default=30, help="segundos entre consultas no --watch (mín. 15)")
    parser.add_argument("--once", action="store_true", help="no --watch, faz uma consulta só")
    parser.add_argument(
        "--competition",
        choices=REHEARSAL_COMPETITIONS,
        default="BSA",
        help="no --watch, código da liga na fonte; fora da Série A (BSA) é ensaio: só lê e filtra, não grava",
    )
    parser.add_argument(
        "--source",
        choices=LIVE_SOURCES,
        help="fonte automática do --watch (padrão: LIVE_SOURCE ou espn; off desliga)",
    )
    parser.add_argument(
        "--shadow-espn",
        action="store_true",
        help="no --watch, consulta a ESPN em paralelo apenas para log comparativo (não grava)",
    )
    parser.add_argument(
        "--confirm-goals",
        type=int,
        help="leituras iguais na janela para aceitar gol novo no --watch (padrão: 1; use 2 para dupla leitura)",
    )
    parser.add_argument(
        "--goal-window",
        type=int,
        help="janela em segundos para confirmação de gol no --watch (padrão: 90)",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="no --watch, grava histórico imutável intrarrodada (live_round_snapshots + JSONL local)",
    )
    parser.add_argument("--history-file", help="arquivo JSONL local para histórico intrarrodada")
    parser.add_argument(
        "--history-heartbeat",
        type=int,
        help="segundos mínimos entre observações repetidas sem mudança de estado (padrão: 60)",
    )
    parser.add_argument("--state-file", help="arquivo local de travas manuais (origin: manual)")
    parser.add_argument("--score", help="placar mandante-visitante, ex.: 1-0")
    parser.add_argument("--status", choices=STATUSES, help="scheduled, live, ht (intervalo) ou finished")
    parser.add_argument("--minute", type=int, help="minuto do jogo (obrigatório com live)")
    parser.add_argument("--round", type=int, help="rodada (só para criar a linha do jogo)")
    parser.add_argument("--predictions", help="predictions.json (arquivo ou URL); padrão no --watch: o publicado")
    parser.add_argument("--season", type=int, default=2026, help="temporada para --list")
    parser.add_argument("--dry-run", action="store_true", help="mostra o que seria enviado, sem enviar")
    return parser


def planned_scores(arguments: argparse.Namespace) -> tuple[list[LiveScore], bool]:
    """Jogos a gravar e se a gravação preserva linhas existentes (só no --init-round)."""
    if arguments.match:
        if not arguments.status:
            raise LiveScoreError("--match precisa de --status")
        return [
            build_score(arguments.match, arguments.status, arguments.score, arguments.minute, arguments.round)
        ], False
    if arguments.from_json:
        return scores_from_document(read_json(arguments.from_json)), False
    if not arguments.predictions:
        raise LiveScoreError("--init-round precisa de --predictions (arquivo ou URL do predictions.json)")
    return round_from_predictions(read_json(arguments.predictions), arguments.init_round), True


def backfill_history(path: Path, client: HistoryClient) -> int:
    if not path.is_file():
        raise LiveScoreError(f"arquivo de histórico não encontrado: {path}")
    sent_count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        record = json.loads(stripped)
        client.insert(record)
        sent_count += 1
    return sent_count


def run(arguments: argparse.Namespace, environ: Mapping[str, str], send: Sender = urllib_sender) -> list[str]:
    state_file = resolve_state_file(arguments, environ)
    if getattr(arguments, "release", None):
        released = release_manual_lock(state_file, str(arguments.release))
        return (
            [f"trava manual liberada (origin: automatic): {', '.join(released)}"]
            if released
            else [f"nenhuma trava manual ativa para {arguments.release}"]
        )
    backfill_path = getattr(arguments, "backfill_history", None)
    scores: list[LiveScore] = []
    keep_existing = False
    if not arguments.list and not backfill_path:
        scores, keep_existing = planned_scores(arguments)
        if arguments.dry_run:
            return [json.dumps(score.as_row(), ensure_ascii=False) for score in scores]
    base_url = environ.get("SUPABASE_URL", "")
    service_key = environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not base_url or not service_key:
        raise LiveScoreError("defina SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY (ambiente ou .env)")
    if backfill_path:
        count = backfill_history(Path(backfill_path), HistoryClient(base_url, service_key, send))
        return [f"{count} observação(ões) reenviada(s) para {HISTORY_TABLE}"]
    client = LiveClient(base_url, service_key, send)
    if arguments.list:
        return [describe(row) for row in client.list(arguments.season)] or ["(tabela vazia)"]
    if len(scores) == 1 and scores[0].round is None:
        line = describe(client.update(scores[0]))
        if arguments.match:
            mark_manual_lock(state_file, scores[0], datetime.now(UTC))
            line = f"{line} [origin: manual]"
        return [line]
    written = client.upsert(scores, keep_existing=keep_existing)
    if arguments.match and written:
        mark_manual_lock(state_file, scores[0], datetime.now(UTC))
        lines = [f"{describe(row)} [origin: manual]" for row in written]
    else:
        lines = [describe(row) for row in written]
        if keep_existing and len(written) < len(scores):
            lines.append(f"{len(scores) - len(written)} jogo(s) já estavam na tabela e não foram alterados")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    environ = dict(os.environ)
    load_env_file(ROOT / ".env", environ)
    try:
        if arguments.plan_window:
            print(watch_minutes(read_json(plan_window_source(arguments)), datetime.now(UTC)))
            return 0
        if arguments.watch:
            arguments.interval = max(15, arguments.interval)
            watch(arguments, environ)
            return 0
        for line in run(arguments, environ):
            print(line)
    except KeyboardInterrupt:
        print("parado")
    except (LiveScoreError, RuntimeError, OSError, json.JSONDecodeError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
