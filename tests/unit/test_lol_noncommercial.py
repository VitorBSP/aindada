"""Trava Riot do Mundial de LoL (ADR-0017): página não comercial e saída do site com monetização ligada."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from brasileirao.esports.cli import main as lol_cli
from brasileirao.esports.noncommercial import check_noncommercial, league_references, strip_league_links

ROOT = Path(__file__).resolve().parents[2]
APPS = ROOT / "apps"
SITES = {
    ".": "web",
    "serie-b": "web-serie-b",
    "premier-league": "web-ligas",
    "la-liga": "web-ligas",
    "champions-league": "web-champions",
    "mundial-lol": "web-lol",
}


@pytest.fixture
def lol_site(tmp_path: Path) -> tuple[Path, Path]:
    shared = tmp_path / "shared"
    shutil.copytree(APPS / "web", shared)
    site = tmp_path / "mundial-lol"
    shutil.copytree(APPS / "web-lol", site)
    return site, shared


@pytest.fixture
def full_artifact(tmp_path: Path) -> Path:
    site_root = tmp_path / "_site"
    for target, source in SITES.items():
        shutil.copytree(APPS / source, site_root / target, dirs_exist_ok=True)
    return site_root


def test_published_lol_page_is_noncommercial() -> None:
    assert check_noncommercial(APPS / "web-lol", APPS / "web") == []


def test_ad_script_in_shared_asset_blocks_lol(lol_site: tuple[Path, Path]) -> None:
    site, shared = lol_site
    shell = shared / "assets" / "shell.js"
    shell.write_text(shell.read_text(encoding="utf-8") + "\n(window.adsbygoogle = []).push({});\n", encoding="utf-8")
    assert "marca comercial 'adsbygoogle' em shell.js" in check_noncommercial(site, shared)


def test_third_party_script_blocks_lol(lol_site: tuple[Path, Path]) -> None:
    site, shared = lol_site
    index = site / "index.html"
    index.write_text(
        index.read_text(encoding="utf-8").replace(
            "</head>", '<script src="https://cdn.exemplo.invalid/tag.js"></script></head>'
        ),
        encoding="utf-8",
    )
    assert "arquivo de outro domínio: https://cdn.exemplo.invalid/tag.js" in check_noncommercial(site, shared)


def test_lol_page_without_csp_is_blocked(lol_site: tuple[Path, Path]) -> None:
    site, shared = lol_site
    index = site / "index.html"
    lines = [line for line in index.read_text(encoding="utf-8").splitlines() if "Content-Security-Policy" not in line]
    index.write_text("\n".join(lines), encoding="utf-8")
    assert "index.html sem Content-Security-Policy" in check_noncommercial(site, shared)


def test_strip_removes_every_lol_link(full_artifact: Path) -> None:
    strip_league_links(full_artifact)
    assert league_references(full_artifact) == []


def test_strip_keeps_other_competitions(full_artifact: Path) -> None:
    strip_league_links(full_artifact)
    assert '<a href="premier-league/">Premier League</a>' in (full_artifact / "index.html").read_text(encoding="utf-8")


def test_remove_from_site_drops_lol_directory(full_artifact: Path) -> None:
    lol_cli(["remove-from-site", "--site-root", str(full_artifact)])
    assert not (full_artifact / "mundial-lol").exists()


def _step_condition(workflow: str, name: str) -> str | None:
    block = workflow.split(f"- name: {name}", 1)[1].split("\n      - name:", 1)[0]
    match = re.search(r"^\s+if:\s*(.+)$", block, re.MULTILINE)
    return match.group(1).strip() if match else None


def test_publish_skips_lol_when_monetization_is_on() -> None:
    workflow = (ROOT / ".github" / "workflows" / "publish-site.yml").read_text(encoding="utf-8")
    conditions = {
        _step_condition(workflow, "Mundial de LoL — ingestão, previsão e gate"),
        _step_condition(workflow, "Mundial de LoL — incluir no artefato"),
        _step_condition(workflow, "Mundial de LoL — fora do site com monetização ligada"),
    }
    assert conditions == {"env.MONETIZATION_ENABLED != 'true'", "env.MONETIZATION_ENABLED == 'true'"}
