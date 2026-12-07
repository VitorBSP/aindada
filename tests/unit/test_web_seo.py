"""Páginas estáticas indexáveis (card #132): paridade com a edição publicada, links, textos e atribuições."""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from brasileirao.cli import main as cli_main
from brasileirao.web_seo import RACES, build_pages, current_round, pct, scenario_value, write_pages

ROOT = Path(__file__).resolve().parents[2]
BASE_URL = "https://exemplo.invalid/aindada/"


def _team(
    club_id: str, name: str, position: int, title: float, top4: float, relegation: float, lib: tuple[float, float]
) -> dict[str, Any]:
    return {
        "club_id": club_id,
        "name": name,
        "short_name": name[:3].upper(),
        "current_position": position,
        "current_points": 60 - position,
        "title": title,
        "top4": top4,
        "relegation": relegation,
        "libertadores_total": {"min": lib[0], "max": lib[1], "by_scenario": {}},
    }


def _match(match_id: str, round_number: int, status: str, **extra: Any) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "round": round_number,
        "match_date": "2026-11-20",
        "home_id": "alfa",
        "away_id": "beta",
        "status": status,
        **extra,
    }


@pytest.fixture
def snapshot() -> dict[str, Any]:
    """Edição sintética (synthetic) no formato do predictions.json; is_synthetic fica falso só para gerar as páginas."""
    return {
        "synthetic_fixture": True,
        "is_synthetic": False,
        "season": 2026,
        "reference_date": "2026-11-20",
        "observed_matches": 300,
        "remaining_matches": 80,
        "n_simulations": 100000,
        "scenarios": [{"scenario_id": "a"}, {"scenario_id": "b"}],
        "external_context": {"as_of": "2026-11-18", "notes": ["Final da Libertadores em <28/11>."]},
        "teams": [
            _team("beta", "Beta & Cia", 2, 0.125, 0.875, 0.0, (0.9, 0.95)),
            _team("alfa", "Alfa FC", 1, 0.8, 0.9995, 0.0, (1.0, 1.0)),
            _team("gama", "Gama SC", 3, 0.0004, 0.004, 0.62, (0.0, 0.3)),
        ],
        "matches": [
            _match("m1", 33, "finished", home_goals=2, away_goals=1),
            _match("m2", 34, "scheduled", p_home=0.5, p_draw=0.25, p_away=0.25),
            _match("m3", 35, "scheduled", p_home=0.4, p_draw=0.3, p_away=0.3),
        ],
    }


@pytest.fixture
def pages(snapshot: dict[str, Any]) -> dict[str, str]:
    return build_pages(snapshot, {"alfa": {"file": "alfa.svg"}}, BASE_URL)


def _cells(page: str) -> list[list[str]]:
    rows = re.findall(r"<tr><td class=\"pos\">.*?</tr>", page)
    return [[html.unescape(cell) for cell in re.findall(r"<td>([^<]*)</td>", row)] for row in rows]


def test_generates_the_three_races_and_the_round(pages: dict[str, str]) -> None:
    assert set(pages) == {
        "disputas/titulo/index.html",
        "disputas/libertadores/index.html",
        "disputas/rebaixamento/index.html",
        "rodada-atual/index.html",
        "sitemap.xml",
    }


def test_title_table_matches_the_edition_numbers(pages: dict[str, str]) -> None:
    assert _cells(pages["disputas/titulo/index.html"]) == [["59", "80%"], ["58", "13%"], ["57", "<0,1%"]]


def test_libertadores_shows_the_scenario_range(pages: dict[str, str]) -> None:
    assert ["58", "88%", "90% a 95%"] in _cells(pages["disputas/libertadores/index.html"])


def test_relegation_orders_by_risk(pages: dict[str, str]) -> None:
    assert _cells(pages["disputas/rebaixamento/index.html"])[0] == ["57", "62%"]


def test_near_certainty_is_not_rounded_to_100(pages: dict[str, str]) -> None:
    assert ["59", ">99,9%", "100%"] in _cells(pages["disputas/libertadores/index.html"])


def test_round_page_uses_the_first_round_with_pending_matches(pages: dict[str, str]) -> None:
    assert "Rodada 34 do Brasileirão" in pages["rodada-atual/index.html"]


def test_round_page_shows_the_published_match_probabilities(pages: dict[str, str]) -> None:
    assert "Mandante 50% · Empate 25% · Visitante 25%" in pages["rodada-atual/index.html"]


def test_finished_season_shows_the_last_round() -> None:
    assert current_round([_match("a", 37, "finished"), _match("b", 38, "finished")]) == (38, True)


def test_every_page_links_to_the_interactive_app(pages: dict[str, str]) -> None:
    expected = {
        "disputas/titulo/index.html": 'href="../../#/classificacao/titulo"',
        "disputas/libertadores/index.html": 'href="../../#/classificacao/libertadores"',
        "disputas/rebaixamento/index.html": 'href="../../#/classificacao/rebaixamento"',
        "rodada-atual/index.html": 'href="../#/jogos"',
    }
    assert all(link in pages[path] for path, link in expected.items())


def test_pages_never_say_chance(pages: dict[str, str]) -> None:
    assert not any(re.search("chance", page, re.IGNORECASE) for page in pages.values())


def test_pages_carry_the_uncertainty_note(pages: dict[str, str]) -> None:
    assert all("Probabilidade não é certeza" in pages[path] for path in pages if path.endswith(".html"))


def test_pages_keep_the_footer_attributions(pages: dict[str, str]) -> None:
    required = (
        "Football data provided by the Football-Data.org API",
        "Adão Duque, Kaggle, versão 18, sob a licença GPL-2.0",
        "Pedir a retirada",
    )
    assert all(text in page for page in pages.values() if "<html" in page for text in required)


def test_pages_have_canonical_and_open_graph(pages: dict[str, str]) -> None:
    page = pages["disputas/titulo/index.html"]
    assert f'<link rel="canonical" href="{BASE_URL}disputas/titulo/">' in page and '<meta property="og:title"' in page


def test_names_and_notes_are_escaped(pages: dict[str, str]) -> None:
    page = pages["disputas/libertadores/index.html"]
    assert "Beta &amp; Cia" in page and "&lt;28/11&gt;" in page


def test_unknown_crest_gets_a_neutral_spacer(pages: dict[str, str]) -> None:
    assert 'class="crest-spacer"' in pages["disputas/titulo/index.html"]


def test_sitemap_lists_home_and_pages(pages: dict[str, str]) -> None:
    assert re.findall(r"<loc>([^<]+)</loc>", pages["sitemap.xml"]) == [
        BASE_URL,
        f"{BASE_URL}disputas/titulo/",
        f"{BASE_URL}disputas/libertadores/",
        f"{BASE_URL}disputas/rebaixamento/",
        f"{BASE_URL}rodada-atual/",
    ]


def test_refuses_a_synthetic_snapshot(snapshot: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        build_pages({**snapshot, "is_synthetic": True}, {}, BASE_URL)


def test_scenario_range_collapses_when_equal() -> None:
    assert scenario_value({"min": 0.501, "max": 0.503}) == "50%"


def test_write_pages_keeps_the_app_untouched(tmp_path: Path, snapshot: dict[str, Any]) -> None:
    site = tmp_path / "_site"
    shutil.copytree(ROOT / "apps" / "web", site)
    before = (site / "index.html").read_bytes()
    predictions = tmp_path / "predictions.json"
    predictions.write_text(json.dumps(snapshot), encoding="utf-8")
    write_pages(predictions, site, BASE_URL)
    assert (site / "index.html").read_bytes() == before


def test_cli_writes_the_pages(tmp_path: Path, snapshot: dict[str, Any]) -> None:
    predictions = tmp_path / "predictions.json"
    predictions.write_text(json.dumps(snapshot), encoding="utf-8")
    cli_main(
        ["seo-pages", "--predictions", str(predictions), "--site-dir", str(tmp_path / "_site"), "--base-url", BASE_URL]
    )
    assert (tmp_path / "_site" / "disputas" / "rebaixamento" / "index.html").exists()


def test_every_race_has_a_distinct_slug() -> None:
    assert len({race.slug for race in RACES}) == len(RACES)


@pytest.mark.skipif(shutil.which("node") is None, reason="node ausente")
def test_pct_matches_the_app_formatting() -> None:
    source = (ROOT / "apps" / "web" / "assets" / "app.js").read_text(encoding="utf-8")
    function = re.search(r"  function pct\(value\) \{.*?\n  \}", source, re.DOTALL)
    assert function is not None
    values = [0, 0.0004, 0.001, 0.0049, 0.005, 0.0099, 0.01, 0.125, 0.135, 0.5, 0.835, 0.985, 0.9905, 0.9995, 1]
    script = f"{function.group(0)}\nconsole.log(JSON.stringify({json.dumps(values)}.map(pct)));"
    output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    assert json.loads(output) == [pct(value) for value in values]
