"""Painel de frescor dos dados publicados: uma issue fixa reescrita a cada execução (`painel-frescor.yml`).

Rodado com `python -I`, só com a biblioteca padrão e o `GITHUB_TOKEN` do job (`issues: write`). Lê os JSON públicos do
site (github.io) e escreve SÓ metadados: datas, contagens, versão do modelo e estado. Nenhuma probabilidade, nenhum
nome de clube ou atleta, nenhum dado bruto vai para a issue.

Estados por competição (o pior manda, nesta ordem):
- `fora do ar`: JSON ausente ou ilegível;
- `parada`: `reference_date` há mais de 3 dias e algum jogo agendado entre ela e hoje;
- `mantida do ar`: `reference_date` igual à da execução anterior (guardada na própria issue) e algum jogo agendado
  entre ela e ontem, ou seja, jogo encerrado novo esperado que não entrou;
- `ok`: nenhum dos anteriores.
"Jogo agendado" é o que o próprio JSON lista com status `scheduled` (ou na lista de pendentes), com data; adiado e
cancelado não contam. A Série B não traz datas no JSON
(`remaining` sem `match_date`), então ali só `fora do ar` e `ok` são avaliáveis. Isso aparece no painel.

Qualquer estado diferente de `ok` faz o script sair com código 1 (o job fica vermelho) e imprime `::error`.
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
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

GITHUB_API = "https://api.github.com"
TIMEOUT_SECONDS = 30
ISSUE_TITLE = "[painel] frescor dos dados"
STALE_DAYS = 3
STATE_MARKER = re.compile(r"<!-- painel-estado: (\{.*?\}) -->", flags=re.DOTALL)
OK, KEPT, STALE, OFFLINE = "ok", "mantida do ar", "parada", "fora do ar"
NOT_AVAILABLE = "n/d"
COMPETITIONS = (
    ("serie-a", "Série A", "data/api/seasons/{season}/predictions.json"),
    ("serie-b", "Série B", "serie-b/data/forecast.json"),
    ("premier-league", "Premier League", "premier-league/data/forecast.json"),
    ("la-liga", "LaLiga", "la-liga/data/forecast.json"),
    ("champions-league", "Champions League", "champions-league/data/forecast.json"),
    ("mundial-lol", "Mundial de LoL", "mundial-lol/data/forecast.json"),
)

Fetcher = Callable[[str, str], "dict[str, Any] | None"]


@dataclass(frozen=True)
class Row:
    key: str
    label: str
    reference_date: str
    last_finished: str
    finished_total: str
    generated_at: str
    model_version: str
    state: str
    detail: str


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _scheduled_dates(key: str, document: Mapping[str, Any]) -> list[date] | None:
    """Datas dos jogos ainda não encerrados que o JSON lista; `None` quando o JSON não traz datas."""
    if key == "serie-a":
        items = [m for m in document.get("matches") or [] if m.get("status") == "scheduled"]
    elif key in ("premier-league", "la-liga"):
        items = [m for m in document.get("remaining") or [] if m.get("status", "scheduled") == "scheduled"]
    elif key == "champions-league":
        legs = [leg for tie in document.get("knockout") or [] for leg in tie.get("legs") or []]
        items = list(document.get("remaining") or []) + [leg for leg in legs if leg.get("status") == "scheduled"]
    elif key == "mundial-lol":
        items = list(document.get("upcoming") or [])
    else:
        return None
    return sorted(day for item in items if (day := _day(item.get("match_date"))) is not None)


def _finished(key: str, document: Mapping[str, Any]) -> tuple[str, str]:
    """(data do último jogo encerrado, encerrados/total) com o que o JSON traz."""
    if key == "serie-a":
        matches = document.get("matches") or []
        finished = [m for m in matches if m.get("status") == "finished"]
        last = max((str(m.get("match_date"))[:10] for m in finished), default=NOT_AVAILABLE)
        return last, f"{len(finished)}/{len(matches)}"
    if key == "champions-league":
        legs = [leg for tie in document.get("knockout") or [] for leg in tie.get("legs") or []]
        dates = [str(leg.get("match_date"))[:10] for leg in legs if leg.get("status") == "finished"]
        last = max(dates, default=NOT_AVAILABLE)
    elif key == "mundial-lol":
        dates = [str(s.get("match_date"))[:10] for s in document.get("bracket") or [] if s.get("score1") is not None]
        last = max(dates, default=NOT_AVAILABLE)
    else:
        last = NOT_AVAILABLE
    observed, remaining = document.get("observed_matches"), document.get("remaining_matches")
    if isinstance(observed, int) and isinstance(remaining, int):
        return last, f"{observed}/{observed + remaining}"
    return last, NOT_AVAILABLE


def _model_version(document: Mapping[str, Any]) -> str:
    model = document.get("model")
    if isinstance(model, Mapping) and model.get("model_version"):
        return str(model["model_version"])
    return str(document.get("model_version") or NOT_AVAILABLE)


def evaluate(
    key: str, label: str, document: Mapping[str, Any] | None, today: date, previous_reference: str | None
) -> Row:
    if document is None:
        return Row(key, label, "—", "—", "—", "—", "—", OFFLINE, "JSON ausente ou ilegível")
    reference_text = str(document.get("reference_date") or "")
    reference = _day(reference_text)
    last, counts = _finished(key, document)
    generated = str(document.get("generated_at") or NOT_AVAILABLE)
    row = Row(key, label, reference_text or NOT_AVAILABLE, last, counts, generated, _model_version(document), OK, "")
    if reference is None:
        return Row(**{**asdict(row), "state": OFFLINE, "detail": "JSON sem reference_date"})
    scheduled = _scheduled_dates(key, document)
    if scheduled is None:
        return Row(**{**asdict(row), "detail": "JSON sem datas de jogo: só fora do ar é avaliável"})
    pending = [day for day in scheduled if reference < day <= today]
    if (today - reference).days > STALE_DAYS and pending:
        detail = f"{(today - reference).days} dias sem atualizar; {len(pending)} jogo(s) agendado(s) desde então"
        return Row(**{**asdict(row), "state": STALE, "detail": detail})
    expected = [day for day in scheduled if reference < day < today]
    if previous_reference == reference_text and expected:
        detail = f"reference_date igual à da execução anterior; {len(expected)} jogo(s) esperado(s) encerrado(s)"
        return Row(**{**asdict(row), "state": KEPT, "detail": detail})
    return row


def previous_references(body: str | None) -> dict[str, str]:
    match = STATE_MARKER.search(body or "")
    if match is None:
        return {}
    try:
        stored = json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}
    return {str(key): str(value) for key, value in stored.items()} if isinstance(stored, dict) else {}


def render(rows: Iterable[Row], today: date, run_url: str | None, simulated: bool) -> str:
    rows = list(rows)
    lines = [
        f"Atualizado em {today.isoformat()}"
        + (" (data simulada; ensaio)" if simulated else "")
        + (f" pela [execução]({run_url})." if run_url else "."),
        "",
        "Só metadados dos JSON publicados no site. Issue reescrita a cada execução (`painel-frescor.yml`); "
        "não comentar aqui.",
        "",
        "| Competição | reference_date | Último jogo encerrado | Encerrados/total | generated_at | model_version "
        "| Estado |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        state = row.state if row.state == OK else f"**{row.state}**"
        lines.append(
            f"| {row.label} | {row.reference_date} | {row.last_finished} | {row.finished_total} | "
            f"{row.generated_at} | {row.model_version} | {state} |"
        )
    notes = [f"- {row.label}: {row.detail}" for row in rows if row.detail]
    if notes:
        lines += ["", *notes]
    lines += [
        "",
        "Estados: `ok`; `mantida do ar` (reference_date igual à da execução anterior com jogo encerrado novo "
        f"esperado); `parada` (reference_date há mais de {STALE_DAYS} dias com jogo agendado no intervalo); "
        "`fora do ar` (JSON ausente). `n/d`: o JSON da competição não traz o dado.",
        "",
        "<!-- painel-estado: "
        + json.dumps({row.key: row.reference_date for row in rows if row.state != OFFLINE}, sort_keys=True)
        + " -->",
    ]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------------------- I/O


def http_json(url: str, token: str | None = None, method: str = "GET", payload: Any = None) -> Any:
    headers = {"Accept": "application/json", "User-Agent": "painel-frescor"}
    if token:
        headers |= {"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"}
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def site_fetcher(base_url: str) -> Fetcher:
    def fetch(key: str, path: str) -> dict[str, Any] | None:
        try:
            document = http_json(f"{base_url.rstrip('/')}/{path}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
            return None
        return document if isinstance(document, dict) else None

    return fetch


def fixture_fetcher(directory: Path) -> Fetcher:
    """Ensaio: lê `<competição>.json` de uma pasta local; arquivo ausente = fora do ar."""

    def fetch(key: str, path: str) -> dict[str, Any] | None:
        target = directory / f"{key}.json"
        if not target.is_file():
            return None
        document = json.loads(target.read_text(encoding="utf-8"))
        return document if isinstance(document, dict) else None

    return fetch


def find_issue(repository: str, token: str) -> dict[str, Any] | None:
    issues = http_json(f"{GITHUB_API}/repos/{repository}/issues?state=open&per_page=100", token)
    for issue in issues:
        if issue.get("title") == ISSUE_TITLE and "pull_request" not in issue:
            return dict(issue)
    return None


def collect(fetch: Fetcher, season: str, today: date, previous: Mapping[str, str]) -> list[Row]:
    return [
        evaluate(key, label, fetch(key, pattern.format(season=season)), today, previous.get(key))
        for key, label, pattern in COMPETITIONS
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default=os.environ.get("SITE_URL", ""))
    parser.add_argument("--season", default=os.environ.get("SEASON", "2026"))
    parser.add_argument("--today", default="", help="data simulada (AAAA-MM-DD); vazio = hoje em UTC")
    parser.add_argument("--fixtures", default="", help="pasta com JSON sintéticos (ensaio)")
    parser.add_argument("--previous", default="", help="JSON {competição: reference_date} anterior (ensaio)")
    parser.add_argument("--write-issue", action="store_true", help="reescreve a issue fixa (precisa de GH_TOKEN)")
    parser.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    args = parser.parse_args(argv)

    simulated = bool(args.today or args.fixtures or args.previous)
    today = date.fromisoformat(args.today) if args.today else date.today()
    repository, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", "")
    issue = find_issue(repository, token) if args.write_issue else None
    previous = json.loads(args.previous) if args.previous else previous_references((issue or {}).get("body"))
    fetch = fixture_fetcher(Path(args.fixtures)) if args.fixtures else site_fetcher(args.site)
    rows = collect(fetch, args.season, today, previous)
    run_url = None
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repository}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    body = render(rows, today, run_url, simulated)
    print(body)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write("### Painel de frescor\n\n" + body)
    if args.write_issue and not simulated:
        if issue is None:
            http_json(f"{GITHUB_API}/repos/{repository}/issues", token, "POST", {"title": ISSUE_TITLE, "body": body})
        else:
            http_json(f"{GITHUB_API}/repos/{repository}/issues/{issue['number']}", token, "PATCH", {"body": body})
    bad = [row for row in rows if row.state != OK]
    for row in bad:
        print(f"::error title=Painel de frescor::{row.label}: {row.state} ({row.detail})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
