"""Páginas estáticas indexáveis (card #132): disputas da Série A e resumo da rodada atual.

Gera HTML leve a partir do `predictions.json` já publicado, sem recalcular nada: cada número é o valor da edição
formatado com as mesmas regras do app (`pct` e `scenarioValue` em `apps/web/assets/app.js`). Cada página leva ao
app interativo (rotas hash `#/...`) e repete as atribuições do rodapé do site.
"""

from __future__ import annotations

import html
import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

SITE_NAME = "AInda dá?"
SCENARIO_TOLERANCE = 0.005
MONTHS = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
FINISHED = "finished"


def pct(value: float | None) -> str:  # noqa: PLR0911 - espelha os ramos do pct do app
    """Mesma regra do `pct` do app (app.js)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if value == 0:
        return "0%"
    if value < 0.001:
        return "<0,1%"
    if value < 0.01:
        return f"{value * 100:.1f}".replace(".", ",") + "%"
    if 0.999 < value < 1:
        return ">99,9%"
    if 0.99 < value < 1:
        return f"{value * 100:.1f}".replace(".", ",") + "%"
    return f"{_round_half_up(value * 100)}%"


def _round_half_up(number: float) -> int:
    """`Math.round` do JavaScript (meio arredonda para cima), não o arredondamento bancário do Python."""
    return math.floor(number + 0.5)


def scenario_value(scenario_range: Mapping[str, Any]) -> str:
    """Mesma regra do `scenarioValue` do app sem cenário escolhido: faixa entre o mínimo e o máximo."""
    low, high = float(scenario_range["min"]), float(scenario_range["max"])
    if abs(high - low) < SCENARIO_TOLERANCE:
        return pct(high)
    return f"{pct(low)} a {pct(high)}"


def scenario_mid(scenario_range: Mapping[str, Any]) -> float:
    return (float(scenario_range["min"]) + float(scenario_range["max"])) / 2


def long_date(iso_day: str) -> str:
    parsed = date.fromisoformat(iso_day[:10])
    return f"{parsed.day} de {MONTHS[parsed.month - 1]} de {parsed.year}"


def short_date(iso_day: str) -> str:
    parsed = date.fromisoformat(iso_day[:10])
    return f"{parsed.day:02d}/{parsed.month:02d}/{parsed.year}"


def thousands(number: int) -> str:
    return f"{int(number):,}".replace(",", ".")


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


@dataclass(frozen=True)
class Column:
    head: str
    cell: Callable[[Mapping[str, Any]], str]


@dataclass(frozen=True)
class Race:
    slug: str
    title: str
    noun: str
    app_route: str
    description: str
    columns: tuple[Column, ...]
    sort_key: Callable[[Mapping[str, Any]], tuple[float, ...]]
    lead: Callable[[Mapping[str, Any]], str]


RACES: tuple[Race, ...] = (
    Race(
        slug="titulo",
        title="Probabilidade de título do Brasileirão",
        noun="título",
        app_route="#/classificacao/titulo",
        description="probabilidade de cada clube ser campeão da Série A",
        columns=(Column("Título", lambda team: pct(team["title"])),),
        sort_key=lambda team: (-float(team["title"]), float(team["current_position"])),
        lead=lambda team: f"{pct(team['title'])} de probabilidade de título",
    ),
    Race(
        slug="libertadores",
        title="Probabilidade de vaga na Libertadores pelo Brasileirão",
        noun="Libertadores",
        app_route="#/classificacao/libertadores",
        description="probabilidade de cada clube terminar no G4 e de ir à Libertadores pela Série A",
        columns=(
            Column("G4", lambda team: pct(team["top4"])),
            Column("Libertadores", lambda team: scenario_value(team["libertadores_total"])),
        ),
        sort_key=lambda team: (
            -scenario_mid(team["libertadores_total"]),
            -float(team["top4"]),
            float(team["current_position"]),
        ),
        lead=lambda team: f"{scenario_value(team['libertadores_total'])} de probabilidade de Libertadores",
    ),
    Race(
        slug="rebaixamento",
        title="Probabilidade de rebaixamento no Brasileirão",
        noun="rebaixamento",
        app_route="#/classificacao/rebaixamento",
        description="probabilidade de cada clube cair para a Série B",
        columns=(Column("Rebaixamento", lambda team: pct(team["relegation"])),),
        sort_key=lambda team: (-float(team["relegation"]), -float(team["current_position"])),
        lead=lambda team: f"{pct(team['relegation'])} de probabilidade de rebaixamento",
    ),
)

FOOTER = """<footer class="wrap site-footer seo-footer">
    <p class="footer-principle"><strong>Probabilidade não é certeza.</strong>
      As porcentagens vêm de simulações e mudam a cada edição;
      0% e 100% são estimativas, não impossibilidade nem garantia.</p>
    <dl class="footer-facts">
      <div><dt>Dados</dt><dd>
        <a href="https://www.football-data.org/" lang="en">Football data provided by the Football-Data.org API</a> ·
        <a href="https://www.kaggle.com/datasets/adaoduque/campeonato-brasileiro-de-futebol">Dados históricos
        (2003–2025): "Campeonato Brasileiro de Futebol", de Adão Duque, Kaggle, versão 18, sob a licença GPL-2.0</a>
        (<a href="https://www.gnu.org/licenses/old-licenses/gpl-2.0.html" hreflang="en">licença</a>)</dd></div>
      <div><dt>Escudos</dt><dd>Marcas dos clubes, usadas sem alteração só para identificá-los, num projeto
        gratuito de fãs. <a href="https://github.com/VitorBSP/aindada/issues">Pedir a retirada</a>.</dd></div>
    </dl>
    <p class="footer-small">Projeto independente, sem relação com a CBF nem com os clubes.
      <a href="{root}#/metodologia">Como calculamos</a> · <a href="{root}#/privacidade">Privacidade</a></p>
  </footer>"""


def _crest(crests: Mapping[str, Any], club_id: str, root: str) -> str:
    entry = crests.get(club_id) if isinstance(crests, Mapping) else None
    file_name = entry.get("file") if isinstance(entry, Mapping) else None
    if isinstance(file_name, str) and file_name.replace("-", "").replace(".", "").isalnum():
        return (
            f'<img class="crest" src="{root}assets/crests/{_esc(file_name)}" alt="" width="20" height="20" '
            'loading="lazy" decoding="async">'
        )
    return '<span class="crest-spacer" style="width:20px" aria-hidden="true"></span>'


def _edition_line(snapshot: Mapping[str, Any]) -> str:
    total = int(snapshot["observed_matches"]) + int(snapshot["remaining_matches"])
    status = (
        "temporada encerrada: as porcentagens refletem a tabela final"
        if int(snapshot["remaining_matches"]) == 0
        else f"{snapshot['observed_matches']} de {total} jogos disputados"
    )
    return (
        f"Edição de {long_date(snapshot['reference_date'])} · {status} · "
        f"{thousands(snapshot['n_simulations'])} simulações do resto do campeonato"
    )


def _page(
    *,
    title: str,
    description: str,
    canonical: str,
    image: str,
    root: str,
    body: str,
    app_href: str,
    app_label: str,
) -> str:
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)} · {SITE_NAME}</title>
  <meta name="description" content="{_esc(description)}">
  <link rel="canonical" href="{_esc(canonical)}">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="pt_BR">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:title" content="{_esc(title)}">
  <meta property="og:description" content="{_esc(description)}">
  <meta property="og:url" content="{_esc(canonical)}">
  <meta property="og:image" content="{_esc(image)}">
  <meta name="twitter:card" content="summary">
  <meta name="theme-color" content="#17191c">
  <script src="{root}assets/theme.js"></script>
  <link rel="icon" href="{root}assets/brand/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="{root}assets/styles.css">
  <link rel="stylesheet" href="{root}assets/seo.css">
</head>
<body>
  <header class="masthead">
    <div class="wrap masthead-inner">
      <a class="brand" href="{root}" aria-label="{SITE_NAME}, página inicial">
        <img class="logo-light" src="{root}assets/brand/ainda-da-assinatura-compacta.svg" alt="{SITE_NAME}"
          width="188" height="36">
        <img class="logo-dark" src="{root}assets/brand/ainda-da-assinatura-compacta-reversa.svg" alt="{SITE_NAME}"
          width="188" height="36">
      </a>
      <nav aria-label="Páginas">
        <a href="{root}disputas/titulo/">Título</a>
        <a href="{root}disputas/libertadores/">Libertadores</a>
        <a href="{root}disputas/rebaixamento/">Rebaixamento</a>
        <a href="{root}rodada-atual/">Rodada</a>
      </nav>
    </div>
  </header>
  <main id="main" class="wrap seo-main">
{body}
    <p class="seo-cta"><a class="btn-primary" href="{_esc(app_href)}">{_esc(app_label)}
      <span aria-hidden="true">›</span></a></p>
  </main>
  {FOOTER.format(root=root)}
</body>
</html>
"""


def race_page(snapshot: Mapping[str, Any], race: Race, crests: Mapping[str, Any], base_url: str) -> str:
    root = "../../"
    teams = sorted(snapshot["teams"], key=race.sort_key)
    leader = teams[0]
    heads = "".join(f'<th scope="col">{_esc(column.head)}</th>' for column in race.columns)
    rows = "".join(
        f'<tr><td class="pos">{team["current_position"]}º</td>'
        f'<th scope="row" class="left club"><a class="club-cell" href="{root}#/clubes/{_esc(team["club_id"])}">'
        f"{_crest(crests, team['club_id'], root)}<span>{_esc(team['name'])}</span></a></th>"
        f"<td>{team['current_points']}</td>"
        + "".join(f"<td>{_esc(column.cell(team))}</td>" for column in race.columns)
        + "</tr>"
        for team in teams
    )
    edition = _edition_line(snapshot)
    scenario_note = ""
    if race.slug == "libertadores":
        notes = " ".join(_esc(note) for note in snapshot.get("external_context", {}).get("notes", []))
        scenario_note = (
            '<p class="note">G4 = terminar entre os quatro primeiros. '
            "A coluna Libertadores inclui as vagas que dependem de "
            f"quem vence a Libertadores, a Sul-Americana e a Copa do Brasil: mostramos a faixa entre os "
            f"{len(snapshot.get('scenarios', []))} cenários possíveis, sem estimar a probabilidade de cada um. "
            f"Situação em {_esc(short_date(snapshot['external_context']['as_of']))}: {notes}</p>"
            if snapshot.get("external_context", {}).get("as_of")
            else ""
        )
    description = (
        f"{race.description.capitalize()}, edição de {short_date(snapshot['reference_date'])}: "
        f"{leader['name']} lidera com {race.lead(leader)}. Probabilidade não é certeza."
    )
    body = f"""    <p class="kicker">Brasileirão Série A {snapshot["season"]}</p>
    <h1>{_esc(race.title)}</h1>
    <p class="seo-edition">{_esc(edition)}</p>
    <p class="lede">{_esc(leader["name"])} lidera, com {_esc(race.lead(leader))}.
      A tabela abaixo traz a {_esc(race.description)},
      calculada com {thousands(snapshot["n_simulations"])} simulações do que falta do campeonato.</p>
    <div class="table-scroll"><table class="seo-table">
      <caption class="sr-only">{_esc(race.title)}, edição de {_esc(short_date(snapshot["reference_date"]))}</caption>
      <thead><tr><th scope="col">Pos.</th><th scope="col" class="left">Clube</th>
        <th scope="col">Pts</th>{heads}</tr></thead>
      <tbody>{rows}</tbody>
    </table></div>
    {scenario_note}"""
    return _page(
        title=race.title,
        description=description,
        canonical=f"{base_url}disputas/{race.slug}/",
        image=f"{base_url}assets/brand/ainda-da-icone-512.png",
        root=root,
        body=body,
        app_href=f"{root}{race.app_route}",
        app_label=f"Ver a disputa de {race.noun} no app interativo",
    )


def current_round(matches: list[Mapping[str, Any]]) -> tuple[int, bool]:
    """Rodada com jogo ainda não encerrado (a menor); sem nenhuma, a última rodada, marcada como encerrada."""
    pending = [int(match["round"]) for match in matches if match.get("status") != FINISHED]
    if pending:
        return min(pending), False
    return max(int(match["round"]) for match in matches), True


def _match_row(match: Mapping[str, Any], names: Mapping[str, str], root: str, crests: Mapping[str, Any]) -> str:
    home, away = match["home_id"], match["away_id"]

    def side(club_id: str) -> str:
        return f"{_crest(crests, club_id, root)}<span>{_esc(names.get(club_id, club_id))}</span>"

    status = match.get("status")
    if status == FINISHED and match.get("home_goals") is not None and match.get("away_goals") is not None:
        result = f'<span class="seo-score">{match["home_goals"]} × {match["away_goals"]}</span>'
        detail = "Encerrado"
    elif status == "postponed":
        result = '<span class="seo-score">×</span>'
        detail = "Adiado"
    else:
        result = '<span class="seo-score">×</span>'
        probabilities = (match.get("p_home"), match.get("p_draw"), match.get("p_away"))
        detail = (
            f"Mandante {pct(probabilities[0])} · Empate {pct(probabilities[1])} · Visitante {pct(probabilities[2])}"
            if all(isinstance(value, (int, float)) for value in probabilities)
            else "Agendado"
        )
    when = short_date(match["match_date"]) if match.get("match_date") else "data a definir"
    return (
        f'<li class="seo-match"><div class="seo-teams"><span class="seo-side">{side(home)}</span>{result}'
        f'<span class="seo-side seo-away">{side(away)}</span></div>'
        f'<p class="seo-detail">{_esc(when)} · {_esc(detail)}</p></li>'
    )


def round_page(snapshot: Mapping[str, Any], crests: Mapping[str, Any], base_url: str) -> str:
    root = "../"
    matches = list(snapshot["matches"])
    number, finished = current_round(matches)
    in_round = sorted(
        (match for match in matches if int(match["round"]) == number),
        key=lambda match: (match.get("match_date") or "9999", match["match_id"]),
    )
    names = {team["club_id"]: team["name"] for team in snapshot["teams"]}
    title = f"Rodada {number} do Brasileirão: {'resultados' if finished else 'probabilidades de cada jogo'}"
    intro = (
        f"A rodada {number} foi a última da temporada; todos os jogos estão encerrados. "
        "Abaixo, os placares registrados na edição."
        if finished
        else f"Probabilidade de vitória do mandante, empate e vitória do visitante em cada jogo da rodada {number}, "
        "segundo a edição publicada. Jogos já encerrados mostram o placar."
    )
    items = "".join(_match_row(match, names, root, crests) for match in in_round)
    body = f"""    <p class="kicker">Brasileirão Série A {snapshot["season"]}</p>
    <h1>{_esc(title)}</h1>
    <p class="seo-edition">{_esc(_edition_line(snapshot))}</p>
    <p class="lede">{_esc(intro)}</p>
    <ul class="seo-matches">{items}</ul>"""
    description = (
        f"Rodada {number} do Brasileirão Série A {snapshot['season']}, "
        f"edição de {short_date(snapshot['reference_date'])}: "
        + ("placares da última rodada." if finished else "probabilidades de cada jogo.")
        + " Probabilidade não é certeza."
    )
    return _page(
        title=title,
        description=description,
        canonical=f"{base_url}rodada-atual/",
        image=f"{base_url}assets/brand/ainda-da-icone-512.png",
        root=root,
        body=body,
        app_href=f"{root}#/jogos",
        app_label="Ver os jogos no app interativo",
    )


def sitemap(base_url: str, paths: list[str], last_modified: str) -> str:
    entries = "".join(
        f"<url><loc>{_esc(base_url + path)}</loc><lastmod>{_esc(last_modified[:10])}</lastmod></url>" for path in paths
    )
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>\n'


def build_pages(snapshot: Mapping[str, Any], crests: Mapping[str, Any], base_url: str) -> dict[str, str]:
    """Caminho relativo à raiz do site → conteúdo. Recusa snapshot sintético."""
    if snapshot.get("is_synthetic"):
        raise ValueError("snapshot sintético não vira página pública")
    if not base_url.endswith("/"):
        base_url += "/"
    pages = {f"disputas/{race.slug}/index.html": race_page(snapshot, race, crests, base_url) for race in RACES}
    pages["rodada-atual/index.html"] = round_page(snapshot, crests, base_url)
    paths = ["", *[path.removesuffix("index.html") for path in pages]]
    pages["sitemap.xml"] = sitemap(base_url, paths, str(snapshot["reference_date"]))
    return pages


def write_pages(predictions_path: Path, site_dir: Path, base_url: str) -> list[Path]:
    snapshot = json.loads(predictions_path.read_text(encoding="utf-8"))
    manifest_path = site_dir / "assets" / "crests" / "manifest.json"
    crests = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    written = []
    for relative, content in build_pages(snapshot, crests, base_url).items():
        target = site_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written
