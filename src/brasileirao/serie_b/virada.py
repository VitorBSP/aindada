"""Leitor da virada da Série B (card #40): classificação final e playoffs do Art. 13, com proveniência.

Lê duas revisões da Wikipédia em português (CC BY-SA 4.0, ADR-0010): a predefinição de classificação
(`Sports table`) e a página da temporada, de onde saem os jogos da seção de playoffs. Resultado desconhecido
fica desconhecido: sem placar não há vencedor, e classificação incompleta não vira "final".

Os parsers não acessam a rede. `fetch_revisions` baixa as duas revisões (fixadas ou as mais recentes) e grava o
bruto fora do Git. `python -m brasileirao.serie_b.virada` escreve um resumo em Markdown (no Actions, em
`GITHUB_STEP_SUMMARY`): não grava nada no repositório e não publica artefato.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import urllib.parse
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path

from brasileirao.competition_rules.season_transition import TransitionError, expected_transition
from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry, UnknownClubError, load_club_registry
from brasileirao.serie_b.rules import SerieBRules, load_serie_b_rules
from brasileirao.serie_b.sources import (
    WIKI_NAME_PATTERN,
    WIKI_UPDATE_PATTERN,
    SourceFormatError,
    _fetch_revision,
    _strip_wiki_markup,
    _wiki_team_name,
    sha256_bytes,
    standings_title,
    wikipedia_title,
)

WIKIPEDIA_PAGE = "https://pt.wikipedia.org/wiki/"
STAT_FIELDS = ("win", "draw", "loss", "gf", "ga")
STAT_PATTERN = re.compile(r"\|(win|draw|loss|gf|ga|adjust_points)_([A-Z0-9]+)\s*=\s*([-+]?\d+)")
TEAM_ORDER_PATTERN = re.compile(r"\|\s*team_order\s*=\s*([^|}]+)")
TEAM_NUMBERED_PATTERN = re.compile(r"\|\s*team(\d+)\s*=\s*([A-Z0-9]+)\b")
HEADING_PATTERN = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.MULTILINE)
PLAYOFF_HEADING_PATTERN = re.compile(r"play-?offs?|fase final|mata-mata|acesso", re.IGNORECASE)
BOX_START_PATTERN = re.compile(r"\{\{\s*(futebol\s*caixa|futebolcaixa|football\s*box|footballbox)[^|}]*", re.IGNORECASE)
SCORE_PATTERN = re.compile(r"^(\d+)\s*[–—-]\s*(\d+)")
PENALTIES_IN_SCORE_PATTERN = re.compile(r"\((\d+)\s*[–—-]\s*(\d+)\s*(?:pên|pen|p\.)", re.IGNORECASE)
TEAM_KEYS = (("time1", "team1", "equipe1", "casa"), ("time2", "team2", "equipe2", "visitante"))
SCORE_KEYS = ("placar", "score", "resultado")
DATE_KEYS = ("data", "date")
PENALTY_KEYS = ("pênaltis", "penaltis", "penalties", "penaltyscore", "penalidades")


@dataclass(frozen=True)
class Revision:
    """Proveniência de uma revisão lida."""

    title: str
    revision_id: int
    timestamp: str
    sha256: str

    @property
    def url(self) -> str:
        return f"{WIKIPEDIA_PAGE}{urllib.parse.quote(self.title.replace(' ', '_'))}?oldid={self.revision_id}"


@dataclass(frozen=True)
class StandingRow:
    position: int
    name: str
    played: int
    points: int
    wins: int
    draws: int
    losses: int
    goals_for: int
    goals_against: int

    @property
    def goal_difference(self) -> int:
        return self.goals_for - self.goals_against


@dataclass(frozen=True)
class FinalStandings:
    rows: tuple[StandingRow, ...]
    updated: str
    complete: bool
    problems: tuple[str, ...]

    @property
    def order(self) -> tuple[str, ...]:
        return tuple(row.name for row in self.rows)


@dataclass(frozen=True)
class Leg:
    home: str
    away: str
    home_goals: int | None
    away_goals: int | None
    date: str
    penalties: tuple[int, int] | None = None

    @property
    def played(self) -> bool:
        return self.home_goals is not None and self.away_goals is not None


@dataclass(frozen=True)
class PlayoffGroup:
    better_position: int
    worse_position: int
    better: str
    worse: str
    legs: tuple[Leg, ...]
    winner: str | None
    decided_by: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Playoffs:
    section_found: bool
    groups: tuple[PlayoffGroup, ...]
    extra_matches: tuple[Leg, ...]
    warnings: tuple[str, ...]


@dataclass
class ViradaReport:
    season: int
    page: Revision | None
    standings_revision: Revision | None
    standings: FinalStandings | None
    playoffs: Playoffs | None
    promoted: tuple[str, ...] = ()
    problems: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------- classificação


def _team_order(wikitext: str) -> list[str]:
    explicit = TEAM_ORDER_PATTERN.search(wikitext)
    if explicit:
        return [code.strip() for code in explicit.group(1).split(",") if code.strip()]
    numbered = sorted((int(number), code) for number, code in TEAM_NUMBERED_PATTERN.findall(wikitext))
    return [code for _, code in numbered]


def parse_final_standings(wikitext: str, season: int, rules: SerieBRules) -> FinalStandings:
    """Ordem da predefinição (`team_order` ou `team1…teamN`), com estatísticas por clube.

    `complete` só é verdadeiro com `n_clubs` clubes, todos com `2 × (n_clubs − 1)` jogos. A ordem é conferida
    contra os critérios do Art. 12 que a tabela permite checar (pontos, vitórias, saldo, gols pró).
    """
    if "{{#invoke:Sports table" not in wikitext:
        raise SourceFormatError(f"{season}: predefinição de classificação sem o módulo Sports table")
    order = _team_order(wikitext)
    if not order:
        raise SourceFormatError(f"{season}: classificação sem ordem explícita (team_order ou teamN)")
    if len(set(order)) != len(order):
        raise SourceFormatError(f"{season}: clube repetido na ordem da classificação")
    names = {code: _wiki_team_name(value) for code, value in WIKI_NAME_PATTERN.findall(wikitext)}
    values: dict[str, dict[str, int]] = {}
    for stat, code, value in STAT_PATTERN.findall(wikitext):
        values.setdefault(code, {})[stat] = int(value)
    missing = [code for code in order if code not in names or not set(STAT_FIELDS) <= set(values.get(code, {}))]
    if missing:
        raise SourceFormatError(f"{season}: classificação sem nome ou estatística para {missing}")
    rows = []
    for position, code in enumerate(order, start=1):
        stats = values[code]
        wins, draws, losses = stats["win"], stats["draw"], stats["loss"]
        rows.append(
            StandingRow(
                position=position,
                name=names[code],
                played=wins + draws + losses,
                points=rules.points_win * wins + rules.points_draw * draws + stats.get("adjust_points", 0),
                wins=wins,
                draws=draws,
                losses=losses,
                goals_for=stats["gf"],
                goals_against=stats["ga"],
            )
        )
    games = 2 * (rules.n_clubs - 1)
    problems = []
    if len(rows) != rules.n_clubs:
        problems.append(f"{len(rows)} clubes na classificação; o regulamento tem {rules.n_clubs}")
    if unfinished := [row.position for row in rows if row.played != games]:
        problems.append(f"posições com jogos diferentes de {games}: {unfinished}")
    for above, below in pairwise(rows):
        key_above = (above.points, above.wins, above.goal_difference, above.goals_for)
        key_below = (below.points, below.wins, below.goal_difference, below.goals_for)
        if key_above < key_below:
            problems.append(f"ordem diverge do Art. 12 entre a {above.position}ª e a {below.position}ª posição")
    update = WIKI_UPDATE_PATTERN.search(wikitext)
    return FinalStandings(
        rows=tuple(rows),
        updated=update.group(1) if update else "",
        complete=not problems,
        problems=tuple(problems),
    )


# ---------------------------------------------------------------------------------------------------- playoffs


def _playoff_sections(wikitext: str) -> list[str]:
    """Texto de cada seção cujo título fala de playoffs, até o próximo título de mesmo nível ou acima."""
    headings = list(HEADING_PATTERN.finditer(wikitext))
    sections = []
    for index, heading in enumerate(headings):
        if not PLAYOFF_HEADING_PATTERN.search(heading.group(2)):
            continue
        level = len(heading.group(1))
        end = len(wikitext)
        for later in headings[index + 1 :]:
            if len(later.group(1)) <= level:
                end = later.start()
                break
        sections.append(wikitext[heading.end() : end])
    return sections


def _template_body(text: str, start: int) -> str:
    """Corpo de `{{ … }}` a partir de `start`, respeitando chaves aninhadas."""
    depth, index = 0, start
    while index < len(text) - 1:
        pair = text[index : index + 2]
        if pair == "{{":
            depth += 1
            index += 2
            continue
        if pair == "}}":
            depth -= 1
            index += 2
            if depth == 0:
                return text[start:index]
            continue
        index += 1
    raise SourceFormatError("predefinição de jogo sem fechamento")


def _parameters(body: str) -> dict[str, str]:
    """Parâmetros nomeados do nível de cima da predefinição (`|nome = valor`)."""
    inner = body[2:-2]
    parts: list[str] = []
    depth, current = 0, []
    index = 0
    while index < len(inner):
        pair = inner[index : index + 2]
        if pair in ("{{", "[["):
            depth += 1
            current.append(pair)
            index += 2
            continue
        if pair in ("}}", "]]"):
            depth -= 1
            current.append(pair)
            index += 2
            continue
        if inner[index] == "|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(inner[index])
        index += 1
    parts.append("".join(current))
    parameters = {}
    for part in parts[1:]:
        if "=" in part:
            key, value = part.split("=", 1)
            parameters[key.strip().lower()] = value.strip()
    return parameters


def _first(parameters: dict[str, str], keys: Sequence[str]) -> str:
    return next((parameters[key] for key in keys if key in parameters), "")


def _score(value: str, season: int) -> tuple[int | None, int | None, tuple[int, int] | None]:
    text = _strip_wiki_markup(value)
    if not text or text.lower() in {"v", "x", "vs", "-", "–"}:
        return None, None, None
    score = SCORE_PATTERN.match(text)
    if score is None:
        raise SourceFormatError(f"{season}: placar de playoff ilegível: {text!r}")
    penalties = PENALTIES_IN_SCORE_PATTERN.search(text)
    shootout = (int(penalties.group(1)), int(penalties.group(2))) if penalties else None
    return int(score.group(1)), int(score.group(2)), shootout


def parse_legs(section: str, season: int) -> list[Leg]:
    legs = []
    for start in BOX_START_PATTERN.finditer(section):
        parameters = _parameters(_template_body(section, start.start()))
        home = _wiki_team_name(_first(parameters, TEAM_KEYS[0]))
        away = _wiki_team_name(_first(parameters, TEAM_KEYS[1]))
        if not home or not away:
            raise SourceFormatError(f"{season}: jogo de playoff sem os dois clubes")
        home_goals, away_goals, shootout = _score(_first(parameters, SCORE_KEYS), season)
        penalty_text = _strip_wiki_markup(_first(parameters, PENALTY_KEYS))
        if penalty_text:
            parsed = SCORE_PATTERN.match(penalty_text)
            if parsed is None:
                raise SourceFormatError(f"{season}: pênaltis ilegíveis: {penalty_text!r}")
            shootout = (int(parsed.group(1)), int(parsed.group(2)))
        legs.append(
            Leg(
                home=home,
                away=away,
                home_goals=home_goals,
                away_goals=away_goals,
                date=_strip_wiki_markup(_first(parameters, DATE_KEYS)),
                penalties=shootout,
            )
        )
    return legs


def decide_group(
    better: str, worse: str, legs: Sequence[Leg], points_win: int, points_draw: int
) -> tuple[str | None, str]:
    """Art. 13: pontos nos dois jogos, depois saldo, depois a melhor posição. Sem pênaltis."""
    if len(legs) != 2 or not all(leg.played for leg in legs):
        return None, "pendente"
    points = {better: 0, worse: 0}
    goals = {better: 0, worse: 0}
    for leg in legs:
        home_goals, away_goals = int(leg.home_goals or 0), int(leg.away_goals or 0)
        goals[leg.home] += home_goals - away_goals
        goals[leg.away] += away_goals - home_goals
        if home_goals > away_goals:
            points[leg.home] += points_win
        elif home_goals < away_goals:
            points[leg.away] += points_win
        else:
            points[leg.home] += points_draw
            points[leg.away] += points_draw
    if points[better] != points[worse]:
        return (better if points[better] > points[worse] else worse), "pontos"
    if goals[better] != goals[worse]:
        return (better if goals[better] > goals[worse] else worse), "saldo"
    return better, "melhor posição"


def parse_playoffs(
    wikitext: str,
    season: int,
    standings: FinalStandings,
    rules: SerieBRules,
    canonical: Callable[[str], str] | None = None,
) -> Playoffs:
    """Jogos das seções de playoffs entre os pares do Art. 13, com o vencedor pelo regulamento.

    `canonical` leva o nome do jogo ao nome da classificação (por exemplo, pelos aliases do cadastro). Jogo fora
    dos pares (uma final, por exemplo) é listado à parte e não decide nada.
    """
    sections = _playoff_sections(wikitext)
    to_standings = canonical or (lambda name: name)
    legs = [
        replace(leg, home=to_standings(leg.home), away=to_standings(leg.away))
        for section in sections
        for leg in parse_legs(section, season)
    ]
    order = standings.order
    groups = []
    used: set[int] = set()
    warnings = []
    for better_position, worse_position in rules.playoff_groups:
        better, worse = order[better_position - 1], order[worse_position - 1]
        indices = [index for index, leg in enumerate(legs) if {leg.home, leg.away} == {better, worse}]
        used.update(indices)
        group_legs = tuple(legs[index] for index in indices)
        group_warnings = []
        if len(group_legs) > 2:
            group_warnings.append(f"{len(group_legs)} jogos entre {better} e {worse}; o Art. 13 prevê 2")
        if any(leg.penalties is not None for leg in group_legs):
            group_warnings.append("a página traz pênaltis, que o Art. 13 não prevê; vale o regulamento")
        if len(group_legs) == 2 and group_legs[-1].home != better:
            group_warnings.append(f"a volta deveria ser na casa de {better} (Art. 13, § 2º)")
        winner, decided_by = decide_group(better, worse, group_legs, rules.points_win, rules.points_draw)
        groups.append(
            PlayoffGroup(
                better_position=better_position,
                worse_position=worse_position,
                better=better,
                worse=worse,
                legs=group_legs,
                winner=winner,
                decided_by=decided_by,
                warnings=tuple(group_warnings),
            )
        )
    extra = tuple(leg for index, leg in enumerate(legs) if index not in used)
    if not sections:
        warnings.append("seção de playoffs não encontrada na página")
    if extra:
        warnings.append(f"{len(extra)} jogo(s) na seção de playoffs fora dos pares do Art. 13 (ignorados)")
    return Playoffs(section_found=bool(sections), groups=tuple(groups), extra_matches=extra, warnings=tuple(warnings))


# ------------------------------------------------------------------------------------------------------ leitura


def build_report(
    season: int,
    page_text: str,
    standings_text: str,
    rules: SerieBRules,
    registry: ClubRegistry,
    page: Revision | None = None,
    standings_revision: Revision | None = None,
    serie_a_club_ids: frozenset[str] | None = None,
) -> ViradaReport:
    """Classificação, playoffs e promovidos conferidos pelo validador da virada (`expected_transition`)."""
    report = ViradaReport(season, page, standings_revision, None, None)
    standings = parse_final_standings(standings_text, season, rules)
    report.standings = standings
    report.problems.extend(standings.problems)
    if not standings.complete:
        report.problems.append("classificação não é final: playoffs e promovidos não são lidos")
        return report
    standings_by_id = {registry.alias_index[name]: name for name in standings.order if name in registry.alias_index}

    def canonical(name: str) -> str:
        club_id = registry.alias_index.get(name.strip())
        return standings_by_id.get(club_id, name) if club_id else name

    playoffs = parse_playoffs(page_text, season, standings, rules, canonical)
    report.playoffs = playoffs
    report.problems.extend(playoffs.warnings)
    winners = [group.winner for group in playoffs.groups]
    if any(winner is None for winner in winners):
        report.problems.append("playoff sem vencedor conhecido: promovidos não calculados")
        return report
    try:
        ids = registry.resolve_many(standings.order)
    except UnknownClubError as error:
        report.problems.append(f"clubes sem cadastro em clubs_serie_b.csv: {error.unknown_names}")
        return report
    try:
        transition = expected_transition(
            serie_a_final_order=(),
            serie_b_final_order=[ids[name] for name in standings.order],
            playoff_winners=[ids[str(winner)] for winner in winners],
            relegation_count=0,
            direct_promotion_count=rules.direct_promotion_count,
            playoff_groups=rules.playoff_groups,
        )
    except TransitionError as error:
        report.problems.append(f"validador da virada: {error}")
        return report
    report.promoted = transition.promoted_from_b
    if serie_a_club_ids is not None and (unknown := sorted(set(report.promoted) - serie_a_club_ids)):
        report.problems.append(f"promovidos sem linha em data/reference/clubs.csv (item V3): {unknown}")
    return report


def fetch_revisions(
    season: int, raw_dir: Path, page_revision: int | None = None, standings_revision: int | None = None
) -> tuple[tuple[str, Revision], tuple[str, Revision]]:
    """Baixa a página da temporada e a predefinição de classificação; grava o bruto em `raw_dir`."""
    fetched = []
    for title, revision_id, file_name in (
        (wikipedia_title(season), page_revision, "page.wikitext"),
        (standings_title(season), standings_revision, "standings.wikitext"),
    ):
        revision = _fetch_revision(title, revision_id)
        content = str(revision["slots"]["main"]["content"])
        raw = content.encode("utf-8")
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / file_name).write_bytes(raw)
        fetched.append(
            (content, Revision(title, int(revision["revid"]), str(revision["timestamp"]), sha256_bytes(raw)))
        )
    return fetched[0], fetched[1]


# ----------------------------------------------------------------------------------------------------- resumo


def _score_text(leg: Leg) -> str:
    if not leg.played:
        return "sem placar"
    text = f"{leg.home_goals}–{leg.away_goals}"
    return text + (f" (pênaltis {leg.penalties[0]}–{leg.penalties[1]})" if leg.penalties else "")


def render_summary(report: ViradaReport, registry: ClubRegistry | None = None) -> str:
    lines = [f"# Virada da Série B {report.season} (card #40)", ""]
    lines.append("Fonte: Wikipédia em português, CC BY-SA 4.0 (colaboradores da Wikipédia). Só leitura, sem commit.")
    lines.append("")
    for label, revision in (("Página da temporada", report.page), ("Classificação", report.standings_revision)):
        if revision is not None:
            lines.append(
                f"- {label}: [{revision.title}]({revision.url}), revisão {revision.revision_id} de "
                f"{revision.timestamp}, SHA-256 `{revision.sha256}`"
            )
    standings = report.standings
    if standings is not None:
        status = "final" if standings.complete else "NÃO final"
        lines += ["", f"## Classificação ({status}; atualização da página: {standings.updated or 'sem data'})", ""]
        lines += ["| Pos. | Clube | J | P | V | E | D | GP | GC | SG |", "|---|---|---|---|---|---|---|---|---|---|"]
        for row in standings.rows:
            lines.append(
                f"| {row.position} | {row.name} | {row.played} | {row.points} | {row.wins} | {row.draws} | "
                f"{row.losses} | {row.goals_for} | {row.goals_against} | {row.goal_difference} |"
            )
    playoffs = report.playoffs
    if playoffs is not None:
        lines += ["", "## Playoffs (Art. 13)", ""]
        for group in playoffs.groups:
            winner = group.winner or "desconhecido"
            lines.append(
                f"- {group.better_position}º {group.better} × {group.worse_position}º {group.worse}: "
                f"vencedor **{winner}** ({group.decided_by})"
            )
            for leg in group.legs:
                lines.append(f"  - {leg.date or 'sem data'}: {leg.home} {_score_text(leg)} {leg.away}")
            lines += [f"  - aviso: {warning}" for warning in group.warnings]
        for leg in playoffs.extra_matches:
            lines.append(f"- fora dos pares do Art. 13: {leg.home} {_score_text(leg)} {leg.away}")
    if report.promoted:
        names = [registry.display_name(club) if registry else club for club in report.promoted]
        lines += ["", "## Promovidos à Série A (validador da virada)", ""]
        lines += [f"- `{club}` ({name})" for club, name in zip(report.promoted, names, strict=True)]
    lines += ["", "## Problemas", ""]
    lines += [f"- {problem}" for problem in report.problems] or ["- nenhum"]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lê a classificação final e os playoffs da Série B (card #40).")
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--page-revision", type=int, default=None, help="revisão fixada da página da temporada")
    parser.add_argument("--standings-revision", type=int, default=None, help="revisão fixada da classificação")
    parser.add_argument("--raw-dir", type=Path, default=None, help="onde gravar o bruto (padrão: pasta temporária)")
    arguments = parser.parse_args(argv)
    raw_dir = arguments.raw_dir or Path(tempfile.mkdtemp(prefix="serie-b-virada-"))
    rules = load_serie_b_rules(arguments.season)
    registry = load_club_registry(PATHS.serie_b_clubs_reference)
    serie_a = load_club_registry(PATHS.clubs_reference)
    (page_text, page), (standings_text, standings) = fetch_revisions(
        arguments.season, raw_dir, arguments.page_revision, arguments.standings_revision
    )
    report = build_report(
        arguments.season, page_text, standings_text, rules, registry, page, standings, frozenset(serie_a.clubs)
    )
    summary = render_summary(report, registry)
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(summary)
    sys.stdout.write(summary)
    return 1 if report.problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
