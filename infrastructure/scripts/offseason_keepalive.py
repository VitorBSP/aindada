"""Proteção de entressafra (R11): mantém o Supabase e os agendamentos do GitHub Actions vivos sem commit.

Rodado pelo `entressafra-keepalive.yml` com `python -I`, só com a biblioteca padrão. Sem segredo: usa o
`GITHUB_TOKEN` do próprio job (`actions: write`) e a chave `anon` do Supabase, pública por desenho.

1. Supabase: uma leitura REST de `sim_seasons` com a chave `anon` (só leitura, uma linha). Sem
   `SUPABASE_URL` ou sem `SUPABASE_ANON_KEY`, o passo é registrado como pulado.
2. GitHub Actions: lê o estado de cada workflow agendado do checkout.
   - `active`: pede `enable` pela API (efeito sobre o prazo de 60 dias não verificado; ver deploy.md);
   - `disabled_inactivity`: reativa (o GitHub desligou por inatividade);
   - `disabled_manually` ou qualquer outro estado: **nunca** mexe, só registra. Quem desligou à mão decidiu.
3. Alarme: com `ALERT_DAYS` dias ou mais desde o último commit da `main`, o job falha e o resumo diz até
   quando fazer um commit. A falha é o aviso que não depende de o `enable` renovar o prazo.

`OFFSEASON_KEEPALIVE`: `off` não faz nada; `on` faz as chamadas de escrita (`enable`); qualquer outro valor
(ausente, `dry-run`) faz só as leituras (Supabase incluído) e registra o que faria.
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
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

GITHUB_API = "https://api.github.com"
TIMEOUT_SECONDS = 30
ALERT_DAYS = 45
INACTIVITY_LIMIT_DAYS = 60
MODES = ("off", "dry-run", "on")
SUPABASE_PROBE = "/rest/v1/sim_seasons?select=season&limit=1"
SCHEDULE_PATTERN = re.compile(r"^\s+schedule:\s*$", flags=re.MULTILINE)

ENABLE = "enable"
REENABLE = "reenable"
LEAVE = "leave"


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes


Http = Callable[[str, str, Mapping[str, str]], Response]


@dataclass(frozen=True)
class WorkflowAction:
    path: str
    workflow_id: int
    state: str
    action: str


def http_request(method: str, url: str, headers: Mapping[str, str]) -> Response:
    request = urllib.request.Request(url, method=method, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return Response(response.status, response.read())
    except urllib.error.HTTPError as error:
        return Response(error.code, b"")


def resolve_mode(raw: str | None) -> str:
    value = (raw or "").strip().lower()
    return value if value in MODES else "dry-run"


def scheduled_workflow_paths(workflows_dir: Path) -> list[str]:
    """Caminhos `.github/workflows/<arquivo>` dos workflows do checkout que têm `schedule:`."""
    return sorted(
        f".github/workflows/{path.name}"
        for path in workflows_dir.glob("*.yml")
        if SCHEDULE_PATTERN.search(path.read_text(encoding="utf-8"))
    )


def plan_workflow_actions(workflows: Iterable[Mapping[str, Any]], scheduled: Iterable[str]) -> list[WorkflowAction]:
    """Ação por workflow agendado. Desligado à mão nunca é religado."""
    wanted = set(scheduled)
    actions = []
    for workflow in workflows:
        path = str(workflow.get("path", ""))
        if path not in wanted:
            continue
        state = str(workflow.get("state", ""))
        action = {"active": ENABLE, "disabled_inactivity": REENABLE}.get(state, LEAVE)
        actions.append(WorkflowAction(path, int(workflow["id"]), state, action))
    return sorted(actions, key=lambda item: item.path)


def days_since(moment: datetime, now: datetime) -> int:
    return (now - moment) // timedelta(days=1)


def commit_alert(last_commit_at: datetime, now: datetime, alert_days: int = ALERT_DAYS) -> str | None:
    """Mensagem de alarme quando faltam poucos dias para o prazo de inatividade; `None` se ainda há folga."""
    elapsed = days_since(last_commit_at, now)
    if elapsed < alert_days:
        return None
    deadline = (last_commit_at + timedelta(days=INACTIVITY_LIMIT_DAYS)).date().isoformat()
    return (
        f"{elapsed} dias sem commit na main (último em {last_commit_at.date().isoformat()}). "
        f"Faça um commit antes de {deadline} para os agendamentos não serem desativados."
    )


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "aindada-offseason-keepalive",
    }


def _json(response: Response, what: str) -> Any:
    if response.status != 200:
        raise RuntimeError(f"{what}: HTTP {response.status}")
    return json.loads(response.body)


def last_commit_at(http: Http, repository: str, branch: str, token: str) -> datetime:
    url = f"{GITHUB_API}/repos/{repository}/commits?sha={branch}&per_page=1"
    commits = _json(http("GET", url, _github_headers(token)), "último commit")
    return datetime.fromisoformat(str(commits[0]["commit"]["committer"]["date"]).replace("Z", "+00:00"))


def list_workflows(http: Http, repository: str, token: str) -> list[Mapping[str, Any]]:
    url = f"{GITHUB_API}/repos/{repository}/actions/workflows?per_page=100"
    return list(_json(http("GET", url, _github_headers(token)), "lista de workflows")["workflows"])


def enable_workflow(http: Http, repository: str, token: str, workflow_id: int) -> int:
    url = f"{GITHUB_API}/repos/{repository}/actions/workflows/{workflow_id}/enable"
    return http("PUT", url, _github_headers(token)).status


def ping_supabase(http: Http, supabase_url: str, anon_key: str) -> str:
    """Leitura de uma linha com a chave pública. Devolve o resultado para o resumo, nunca o conteúdo."""
    if not supabase_url or not anon_key:
        return "pulado (SUPABASE_URL ou SUPABASE_ANON_KEY ausente)"
    headers = {"apikey": anon_key, "Authorization": f"Bearer {anon_key}", "Accept": "application/json"}
    status = http("GET", supabase_url.rstrip("/") + SUPABASE_PROBE, headers).status
    return f"HTTP {status}"


@dataclass(frozen=True)
class Report:
    lines: tuple[str, ...]
    failed: bool


def run(
    http: Http,
    *,
    mode: str,
    repository: str,
    branch: str,
    token: str,
    supabase_url: str,
    anon_key: str,
    scheduled: list[str],
    now: datetime,
) -> Report:
    if mode == "off":
        return Report(("OFFSEASON_KEEPALIVE=off: nada feito.",), failed=False)
    lines = [f"Modo: {mode}"]
    failed = False
    supabase = ping_supabase(http, supabase_url, anon_key)
    lines.append(f"Supabase: {supabase}")
    if supabase.startswith("HTTP") and supabase != "HTTP 200":
        failed = True
    for action in plan_workflow_actions(list_workflows(http, repository, token), scheduled):
        if action.action == LEAVE:
            lines.append(f"{action.path}: {action.state}, não mexido")
            continue
        if mode != "on":
            lines.append(f"{action.path}: {action.state}, faria {action.action} (dry-run)")
            continue
        status = enable_workflow(http, repository, token, action.workflow_id)
        lines.append(f"{action.path}: {action.state}, {action.action} → HTTP {status}")
        failed = failed or status != 204
    last = last_commit_at(http, repository, branch, token)
    lines.append(f"Último commit na {branch}: {last.isoformat()} ({days_since(last, now)} dias)")
    alert = commit_alert(last, now)
    if alert:
        lines.append(f"ALERTA: {alert}")
        failed = True
    return Report(tuple(lines), failed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workflows-dir", type=Path, default=Path(".github/workflows"))
    parser.add_argument("--branch", default="main")
    parser.add_argument("--summary", type=Path)
    arguments = parser.parse_args(argv)
    report = run(
        http_request,
        mode=resolve_mode(os.environ.get("OFFSEASON_KEEPALIVE")),
        repository=os.environ["GITHUB_REPOSITORY"],
        branch=arguments.branch,
        token=os.environ["GH_TOKEN"],
        supabase_url=os.environ.get("SUPABASE_URL", ""),
        anon_key=os.environ.get("SUPABASE_ANON_KEY", ""),
        scheduled=scheduled_workflow_paths(arguments.workflows_dir),
        now=datetime.now(tz=UTC),
    )
    text = "\n".join(f"- {line}" for line in report.lines)
    print(text)
    if arguments.summary:
        with arguments.summary.open("a", encoding="utf-8") as summary:
            summary.write("## Proteção de entressafra (R11)\n\n" + text + "\n")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
