"""Painel de frescor dos dados publicados: reescreve o corpo de uma issue fixa, sem comentar.

Rodado pelo `painel-frescor.yml` com `python -I`, só com a biblioteca padrão. Sem segredo: lê os JSON públicos do
GitHub Pages e usa o `GITHUB_TOKEN` do job (`issues: write`) para criar ou reescrever a issue
"[painel] frescor dos dados". Só metadados: nenhuma probabilidade, nome de clube ou atleta, nem dado bruto.

Estados por competição (do mais grave ao mais leve):
- `fora do ar`: o JSON não respondeu 200 ou não é JSON válido;
- `parada`: a reference_date tem mais de 3 dias e há jogo agendado entre ela e hoje (exclusive);
- `mantida do ar`: a reference_date é a mesma da execução anterior e há jogo agendado entre ela e hoje (exclusive),
  ou seja, jogos encerrados novos eram esperados e não entraram;
- `ok`: nenhum dos anteriores.
A execução anterior vem do próprio corpo da issue (comentário HTML com as reference_dates). Competição sem datas de
jogos no JSON (Série B) só pode ficar `ok` ou `fora do ar`.

`SIMULATED_TODAY` (AAAA-MM-DD) faz um ensaio: usa essa data como hoje e não escreve na issue (só o resumo).
`SIMULATED_PREVIOUS` (`same`) faz o ensaio supor que a execução anterior viu as mesmas reference_dates.
`SIMULATED_OFFLINE` (lista separada por vírgula) faz o ensaio tratar essas competições como sem JSON.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

GITHUB_API = "https://api.github.com"
TIMEOUT_SECONDS = 30
ISSUE_TITLE = "[painel] frescor dos dados"
STALE_DAYS = 3
BRASILIA = ZoneInfo("America/Sao_Paulo")
STATE_MARKER = "painel-frescor-estado"
STATE_PATTERN = re.compile(rf"<!-- {STATE_MARKER}: (\{{.*?\}}) -->", flags=re.DOTALL)

OK = "ok"
KEPT = "mantida do ar"
STALLED = "parada"
OFFLINE = "fora do ar"

COMPETITIONS = ("serie-a", "serie-b", "premier-league", "la-liga", "champions-league", "mundial-lol")
LABELS = {
    "serie-a": "Série A",
    "serie-b": "Série B",
    "premier-league": "Premier League",
    "la-liga": "LaLiga",
    "champions-league": "Champions League",
    "mundial-lol": "Mundial de LoL",
}


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes


Http = Callable[[str, str, Mapping[str, str], bytes | None], Response]


def http_request(method: str, url: str, headers: Mapping[str, str], body: bytes | None = None) -> Response:
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return Response(response.status, response.read())
    except urllib.error.HTTPError as error:
        return Response(error.code, b"")
    except (urllib.error.URLError, TimeoutError, OSError):
        return Response(0, b"")


@dataclass(frozen=True)
class Metadata:
    """Só metadados de um JSON publicado."""

    reference_date: str | None
    last_finished: str | None
    finished: int | None
    total: int | None
    generated_at: str | None
    model_version: str | None
    scheduled_dates: tuple[str, ...] = ()
    has_dates: bool = True


@dataclass(frozen=True)
class Row:
    competition: str
    state: str
    metadata: Metadata | None
    reasons: tuple[str, ...] = field(default_factory=tuple)


# ------------------------------------------------------------------------------------------------- leitura


def site_base(repository: str) -> str:
    owner, name = repository.split("/", 1)
    return f"https://{owner}.github.io/{name}/".lower()


def _day(value: Any) -> str | None:
    text = str(value or "")[:10]
    return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None


def _days(values: Iterable[Any]) -> list[str]:
    return sorted(day for day in (_day(value) for value in values) if day)


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _total(observed: int | None, remaining: int | None) -> int | None:
    return None if observed is None or remaining is None else observed + remaining


def metadata_serie_a(document: Mapping[str, Any]) -> Metadata:
    matches = [match for match in document.get("matches") or [] if isinstance(match, Mapping)]
    finished = [match for match in matches if match.get("status") == "finished"]
    scheduled = [match for match in matches if match.get("status") != "finished"]
    finished_days = _days(match.get("match_date") for match in finished)
    return Metadata(
        reference_date=_day(document.get("reference_date")),
        last_finished=finished_days[-1] if finished_days else None,
        finished=len(finished),
        total=len(matches),
        generated_at=str(document.get("generated_at") or "") or None,
        model_version=str((document.get("model") or {}).get("model_version") or "") or None,
        scheduled_dates=tuple(_days(match.get("match_date") for match in scheduled)),
    )


def metadata_forecast(competition: str, document: Mapping[str, Any]) -> Metadata:
    """Série B, ligas, Champions e Mundial de LoL: `forecast.json` de cada site."""
    observed, remaining = _count(document.get("observed_matches")), _count(document.get("remaining_matches"))
    scheduled: list[str] = []
    finished_days: list[str] = []
    has_dates = True
    if competition == "serie-b":
        has_dates = False
    elif competition in ("premier-league", "la-liga"):
        scheduled = _days(match.get("match_date") for match in document.get("remaining") or [])
    elif competition == "champions-league":
        scheduled = _days(match.get("match_date") for match in document.get("remaining") or [])
        for tie in document.get("knockout") or []:
            for leg in tie.get("legs") or []:
                (finished_days if leg.get("status") == "finished" else scheduled).append(leg.get("match_date"))
        scheduled, finished_days = _days(scheduled), _days(finished_days)
    elif competition == "mundial-lol":
        bracket = [series for series in document.get("bracket") or [] if isinstance(series, Mapping)]
        played = [series for series in bracket if series.get("score1") is not None]
        finished_days = _days(series.get("match_date") for series in played)
        scheduled = _days(
            [series.get("match_date") for series in bracket if series.get("score1") is None]
            + [series.get("match_date") for series in document.get("upcoming") or []]
        )
        observed, remaining = len(played), len(bracket) - len(played)
    return Metadata(
        reference_date=_day(document.get("reference_date")),
        last_finished=finished_days[-1] if finished_days else None,
        finished=observed,
        total=_total(observed, remaining),
        generated_at=str(document.get("generated_at") or "") or None,
        model_version=str(document.get("model_version") or "") or None,
        scheduled_dates=tuple(scheduled),
        has_dates=has_dates,
    )


def _get_json(http: Http, url: str) -> Any | None:
    response = http("GET", url, {"User-Agent": "aindada-painel-frescor", "Cache-Control": "no-cache"}, None)
    if response.status != 200:
        return None
    try:
        return json.loads(response.body)
    except ValueError:
        return None


def fetch_metadata(http: Http, base: str, competition: str) -> Metadata | None:
    if competition == "serie-a":
        seasons = _get_json(http, f"{base}data/api/seasons.json")
        if not isinstance(seasons, list) or not seasons:
            return None
        season = max(int(item["season"]) for item in seasons if isinstance(item, Mapping) and "season" in item)
        document = _get_json(http, f"{base}data/api/seasons/{season}/predictions.json")
        return metadata_serie_a(document) if isinstance(document, Mapping) else None
    document = _get_json(http, f"{base}{competition}/data/forecast.json")
    return metadata_forecast(competition, document) if isinstance(document, Mapping) else None


# -------------------------------------------------------------------------------------------------- estados


def classify(metadata: Metadata | None, today: date, previous_reference: str | None) -> tuple[str, tuple[str, ...]]:
    if metadata is None:
        return OFFLINE, ("JSON ausente ou inválido",)
    if metadata.reference_date is None:
        return OFFLINE, ("JSON sem reference_date",)
    reference = date.fromisoformat(metadata.reference_date)
    pending = [day for day in metadata.scheduled_dates if reference < date.fromisoformat(day) < today]
    if pending and (today - reference).days > STALE_DAYS:
        return STALLED, (
            f"{len(pending)} jogo(s) agendado(s) entre {reference} e hoje; reference_date há "
            f"{(today - reference).days} dias",
        )
    if pending and previous_reference == metadata.reference_date:
        return KEPT, (f"reference_date igual à da execução anterior com {len(pending)} jogo(s) esperado(s)",)
    return OK, ()


def previous_references(issue_body: str | None) -> dict[str, str]:
    found = STATE_PATTERN.search(issue_body or "")
    if not found:
        return {}
    try:
        state = json.loads(found.group(1))
    except ValueError:
        return {}
    references = state.get("reference_dates") if isinstance(state, Mapping) else None
    return {str(key): str(value) for key, value in (references or {}).items() if value}


def evaluate(metadata: Mapping[str, Metadata | None], today: date, previous: Mapping[str, str]) -> list[Row]:
    rows = []
    for competition in COMPETITIONS:
        item = metadata.get(competition)
        state, reasons = classify(item, today, previous.get(competition))
        rows.append(Row(competition, state, item, reasons))
    return rows


# ---------------------------------------------------------------------------------------------------- corpo


def _cell(value: Any) -> str:
    return "—" if value in (None, "") else str(value).replace("|", "/")


def render(rows: Iterable[Row], today: date, now: datetime, rehearsal: bool) -> str:
    rows = list(rows)
    lines = [
        "Painel automático (`painel-frescor.yml`). O corpo é reescrito a cada execução; não comente aqui.",
        "",
        f"Hoje (Brasília): **{today.isoformat()}**{' (ensaio)' if rehearsal else ''}. "
        f"Execução: {now.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}.",
        "",
        "| Competição | reference_date | último jogo finished | finished/total | generated_at | model_version "
        "| estado |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        meta = row.metadata
        if meta is None:
            cells = ["—"] * 5
        else:
            fraction = "—" if meta.finished is None or meta.total is None else f"{meta.finished}/{meta.total}"
            last = meta.last_finished if meta.has_dates or meta.last_finished else None
            cells = [
                _cell(meta.reference_date),
                _cell(last),
                fraction,
                _cell(meta.generated_at),
                _cell(meta.model_version),
            ]
        state = row.state if row.state == OK else f"**{row.state}**"
        lines.append(f"| {LABELS[row.competition]} | " + " | ".join(cells) + f" | {state} |")
    notes = [f"- {LABELS[row.competition]}: {'; '.join(row.reasons)}" for row in rows if row.reasons]
    lines += [
        "",
        "Estados: `ok`; `mantida do ar` (reference_date igual à da execução anterior com jogos encerrados",
        "novos esperados); `parada` (reference_date há mais de 3 dias com jogo agendado no intervalo);",
        "`fora do ar` (JSON ausente). Série B: a fonte não traz datas de jogos, então só `ok` ou `fora do ar`.",
        "`—` = o JSON não traz o campo.",
    ]
    if notes:
        lines += ["", "Motivos:", *notes]
    state = {
        "run_date": today.isoformat(),
        "reference_dates": {row.competition: row.metadata.reference_date for row in rows if row.metadata},
    }
    lines += ["", f"<!-- {STATE_MARKER}: {json.dumps(state, ensure_ascii=False, sort_keys=True)} -->"]
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------------------------------------- issue


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "aindada-painel-frescor",
        "Content-Type": "application/json",
    }


def find_issue(http: Http, repository: str, token: str) -> Mapping[str, Any] | None:
    """A issue de título exato, aberta ou fechada (a mais antiga, se houver mais de uma). Pull requests ficam fora."""
    found: list[Mapping[str, Any]] = []
    for page in range(1, 11):
        query = f"state=all&per_page=100&page={page}&sort=created&direction=asc"
        url = f"{GITHUB_API}/repos/{repository}/issues?{query}"
        response = http("GET", url, _github_headers(token), None)
        if response.status != 200:
            raise RuntimeError(f"lista de issues: HTTP {response.status}")
        items = json.loads(response.body)
        found += [item for item in items if item.get("title") == ISSUE_TITLE and "pull_request" not in item]
        if found or len(items) < 100:
            break
    return found[0] if found else None


def write_issue(http: Http, repository: str, token: str, issue: Mapping[str, Any] | None, body: str) -> int:
    """Reescreve o corpo (e reabre, se fechada) ou cria a issue. Nunca comenta."""
    headers = _github_headers(token)
    if issue is None:
        payload = json.dumps({"title": ISSUE_TITLE, "body": body}).encode()
        response = http("POST", f"{GITHUB_API}/repos/{repository}/issues", headers, payload)
        if response.status != 201:
            raise RuntimeError(f"criar issue: HTTP {response.status}")
        return int(json.loads(response.body)["number"])
    number = int(issue["number"])
    payload = json.dumps({"body": body, "state": "open"}).encode()
    response = http("PATCH", f"{GITHUB_API}/repos/{repository}/issues/{number}", headers, payload)
    if response.status != 200:
        raise RuntimeError(f"reescrever issue #{number}: HTTP {response.status}")
    return number


# ------------------------------------------------------------------------------------------------------ main


def resolve_today(simulated: str | None, now: datetime) -> tuple[date, bool]:
    value = (simulated or "").strip()
    if value:
        return date.fromisoformat(value), True
    return now.astimezone(BRASILIA).date(), False


def run(
    http: Http, environ: Mapping[str, str], now: datetime, summary_path: str | None = None
) -> tuple[list[Row], str]:
    repository = environ["GITHUB_REPOSITORY"]
    token = environ.get("GH_TOKEN", "")
    today, rehearsal = resolve_today(environ.get("SIMULATED_TODAY"), now)
    base = site_base(repository)
    offline = {item.strip() for item in environ.get("SIMULATED_OFFLINE", "").split(",") if item.strip()}
    metadata = {
        competition: None if rehearsal and competition in offline else fetch_metadata(http, base, competition)
        for competition in COMPETITIONS
    }
    issue = find_issue(http, repository, token)
    previous = previous_references(str(issue.get("body") or "") if issue else None)
    if rehearsal and environ.get("SIMULATED_PREVIOUS", "").strip() == "same":
        previous = {key: item.reference_date for key, item in metadata.items() if item and item.reference_date}
    rows = evaluate(metadata, today, previous)
    body = render(rows, today, now, rehearsal)
    if rehearsal:
        print("ensaio (SIMULATED_TODAY): a issue não é escrita")
    else:
        number = write_issue(http, repository, token, issue, body)
        print(f"issue #{number} reescrita")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write("### painel-frescor\n\n" + body)
    return rows, body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    arguments = parser.parse_args()
    rows, _ = run(http_request, os.environ, datetime.now(tz=UTC), arguments.summary)
    failing = [row for row in rows if row.state != OK]
    for row in failing:
        print(f"::error title=painel-frescor::{LABELS[row.competition]}: {row.state}")
    for row in rows:
        print(f"{row.competition}: {row.state}")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
