"""Sondagem: a página da temporada da Série B na Wikipédia (pt) traz rodada, data e horário por jogo?

Pedido do Agente 00 (ADR-0023, R6 e R7 da Série B; proposta de fonte do calendário no PR #102). Reaproveita a leitura
da página do `serie_b.virada` sem mudá-la. Só leitura: imprime um resumo agregado (contagens, nomes de predefinições,
títulos ligados e 3 trechos de exemplo). Não grava nada no repositório, não publica artefato e não toca o
publish-site. Licença: CC BY-SA 4.0 (catálogo, seção da Série B).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from brasileirao.serie_b.sources import _fetch_revision, sha256_bytes, wikipedia_title
from brasileirao.serie_b.virada import (
    BOX_START_PATTERN,
    DATE_KEYS,
    HEADING_PATTERN,
    _parameters,
    _template_body,
)

TIME_KEYS = ("hora", "horário", "horario", "time")
ROUND_KEYS = ("rodada", "round")
ROUND_IN_HEADING = re.compile(r"(\d{1,2})\s*ª?\s*rodada|rodada\s*(\d{1,2})", re.IGNORECASE)
TIME_PATTERN = re.compile(r"\b\d{1,2}\s*(?:h|:)\s*\d{2}\b")
TIMEZONE_PATTERN = re.compile(r"Bras[ií]lia|\bBRT\b|UTC\s*[−–-]\s*0?3", re.IGNORECASE)
LONG_DATE_PATTERN = re.compile(r"\b\d{1,2}º? de [a-zç]+ de \d{4}\b", re.IGNORECASE)
SHORT_DATE_PATTERN = re.compile(r"\b\d{1,2}/\d{1,2}/\d{4}\b")
TEMPLATE_NAME_PATTERN = re.compile(r"\{\{\s*([^|{}\n]+?)\s*[|}]")
TRANSCLUSION_PATTERN = re.compile(r"\{\{\s*:([^|{}]+)")
SEASON_LINK_PATTERN = re.compile(r"\[\[([^|\]]*Série B[^|\]]*)")
EXAMPLE_CHARACTERS = 300


@dataclass
class CalendarProbe:
    boxes: int = 0
    boxes_with_date: int = 0
    boxes_with_time: int = 0
    boxes_with_round: int = 0
    boxes_by_round: Counter[int] = field(default_factory=Counter)
    round_headings: int = 0
    timezone_mentions: int = 0
    lines_with_long_date: int = 0
    lines_with_short_date: int = 0
    lines_with_time: int = 0
    templates: Counter[str] = field(default_factory=Counter)
    transclusions: list[str] = field(default_factory=list)
    season_links: list[str] = field(default_factory=list)
    examples: list[str] = field(default_factory=list)


def _first(parameters: dict[str, str], keys: Sequence[str]) -> str:
    return next((parameters[key] for key in keys if parameters.get(key, "").strip()), "")


def _heading_round(wikitext: str, position: int) -> int | None:
    headings = [match for match in HEADING_PATTERN.finditer(wikitext) if match.start() < position]
    if not headings:
        return None
    found = ROUND_IN_HEADING.search(headings[-1].group(2))
    return int(found.group(1) or found.group(2)) if found else None


def probe(wikitext: str) -> CalendarProbe:
    """Contagens agregadas do que a página traz por jogo; nada além de 3 trechos de exemplo."""
    result = CalendarProbe()
    for match in BOX_START_PATTERN.finditer(wikitext):
        body = _template_body(wikitext, match.start())
        parameters = {key.lower(): value for key, value in _parameters(body).items()}
        date_value = _first(parameters, DATE_KEYS)
        time_value = _first(parameters, TIME_KEYS)
        round_text = _first(parameters, ROUND_KEYS)
        round_number = int(round_text) if round_text.strip().isdigit() else _heading_round(wikitext, match.start())
        result.boxes += 1
        result.boxes_with_date += bool(date_value)
        result.boxes_with_time += bool(time_value or TIME_PATTERN.search(date_value))
        if round_number is not None:
            result.boxes_with_round += 1
            result.boxes_by_round[round_number] += 1
        if len(result.examples) < 3:
            result.examples.append(body[:EXAMPLE_CHARACTERS])
    for heading in HEADING_PATTERN.finditer(wikitext):
        result.round_headings += bool(ROUND_IN_HEADING.search(heading.group(2)))
    lines = wikitext.splitlines()
    result.timezone_mentions = len(TIMEZONE_PATTERN.findall(wikitext))
    result.lines_with_long_date = sum(bool(LONG_DATE_PATTERN.search(line)) for line in lines)
    result.lines_with_short_date = sum(bool(SHORT_DATE_PATTERN.search(line)) for line in lines)
    result.lines_with_time = sum(bool(TIME_PATTERN.search(line)) for line in lines)
    result.templates = Counter(name.strip().lower() for name in TEMPLATE_NAME_PATTERN.findall(wikitext))
    result.transclusions = sorted({title.strip() for title in TRANSCLUSION_PATTERN.findall(wikitext)})
    result.season_links = sorted({title.strip() for title in SEASON_LINK_PATTERN.findall(wikitext)})
    if not result.examples:
        result.examples = [line[:EXAMPLE_CHARACTERS] for line in lines if LONG_DATE_PATTERN.search(line)][:3]
    return result


def render(title: str, revision_id: int, timestamp: str, sha256: str, result: CalendarProbe) -> str:
    lines = [
        "# Sondagem do calendário da Série B na Wikipédia (pt)",
        "",
        "Fonte: Wikipédia em português, CC BY-SA 4.0 (colaboradores da Wikipédia). Só leitura, sem artefato.",
        "",
        f"- Página: {title}, revisão (oldid) {revision_id} de {timestamp}, SHA-256 `{sha256}`",
        f"- Caixas de jogo (futebol caixa / football box): {result.boxes}",
        f"- com data: {result.boxes_with_date}; com horário: {result.boxes_with_time}; "
        f"com rodada (parâmetro ou título da seção): {result.boxes_with_round}",
        f"- caixas por rodada: {dict(sorted(result.boxes_by_round.items()))}",
        f"- títulos de seção com rodada: {result.round_headings}",
        f"- menções a fuso (Brasília, BRT, UTC−3): {result.timezone_mentions}",
        f"- linhas com data por extenso: {result.lines_with_long_date}; com dd/mm/aaaa: "
        f"{result.lines_with_short_date}; com horário: {result.lines_with_time}",
        f"- predefinições mais usadas: {result.templates.most_common(15)}",
        f"- transclusões: {result.transclusions[:10]}",
        f"- links para páginas com 'Série B': {result.season_links[:10]}",
        "",
        "## Exemplos (até 3, cortados)",
        "",
    ]
    lines += [f"```\n{example}\n```" for example in result.examples] or ["(nenhum)"]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sonda rodada, data e horário por jogo na página da Série B.")
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--page-revision", type=int, default=None)
    parser.add_argument("--title", default=None, help="outra página (por exemplo, uma subpágina de jogos)")
    arguments = parser.parse_args(argv)
    title = arguments.title or wikipedia_title(arguments.season)
    revision = _fetch_revision(None if arguments.page_revision else title, arguments.page_revision)
    content = str(revision["slots"]["main"]["content"])
    summary = render(
        title,
        int(revision["revid"]),
        str(revision["timestamp"]),
        sha256_bytes(content.encode("utf-8")),
        probe(content),
    )
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(summary)
    sys.stdout.write(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
