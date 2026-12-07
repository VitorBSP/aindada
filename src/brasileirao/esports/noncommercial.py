"""Isolamento não comercial do Mundial de LoL (ADR-0017).

O conteúdo de LoL usa a política de fãs da Riot Games, tratada aqui como estritamente não comercial. Duas travas:

1. Enquanto `/mundial-lol/` estiver no ar, a página só carrega arquivos do próprio site, com CSP restritiva, e
   nenhum arquivo que ela carrega (inclusive os compartilhados em `assets/`) pode ter anúncio, rastreador ou
   afiliado (`check_noncommercial`).
2. Com a monetização ligada no domínio principal, o LoL sai do artefato e todo link para ele é removido
   (`strip_league_links` + `league_references`).
"""

from __future__ import annotations

import re
from pathlib import Path

LOL_SLUG = "mundial-lol"

REQUIRED_CSP_DIRECTIVES = (
    "default-src 'self'",
    "script-src 'self'",
    "connect-src 'self'",
    "frame-src 'none'",
    "object-src 'none'",
    "form-action 'none'",
)

COMMERCIAL_MARKERS = (
    "adsbygoogle",
    "googlesyndication",
    "doubleclick",
    "googletagmanager",
    "google-analytics",
    "gtag(",
    "amazon-adsystem",
    "taboola",
    "outbrain",
    "data-ad-client",
    "data-ad-slot",
    "affiliate",
    "afiliado",
    "patrocinado",
    "patrocinador",
)

_ASSET_PATTERN = re.compile(r"""<(?:script|link)\b[^>]*?\b(?:src|href)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_CSP_PATTERN = re.compile(
    r"""<meta\b[^>]*http-equiv\s*=\s*["']Content-Security-Policy["'][^>]*content\s*=\s*(["'])(.*?)\1""",
    re.IGNORECASE,
)


def _league_link_pattern(slug: str) -> re.Pattern[str]:
    return re.compile(rf"""<a\b[^>]*\bdata-league\s*=\s*["']{re.escape(slug)}["'][^>]*>.*?</a>\s*""", re.DOTALL)


def _league_reference_pattern(slug: str) -> re.Pattern[str]:
    escaped = re.escape(slug)
    return re.compile(rf"""(?:href\s*=\s*["'](?:\.\./|\./)?{escaped}/|data-league\s*=\s*["']{escaped}["'])""")


def loaded_assets(index_html: str) -> list[str]:
    return _ASSET_PATTERN.findall(index_html)


def _resolve(asset: str, site_dir: Path, shared_root: Path) -> Path:
    if asset.startswith("../"):
        return shared_root / asset.removeprefix("../")
    return site_dir / asset


def check_noncommercial(site_dir: Path, shared_root: Path) -> list[str]:
    """Achados que impedem publicar o LoL como conteúdo não comercial; lista vazia aprova."""
    index_path = site_dir / "index.html"
    if not index_path.exists():
        return [f"{index_path} ausente"]
    index_html = index_path.read_text(encoding="utf-8")
    findings: list[str] = []
    csp = _CSP_PATTERN.search(index_html)
    if csp is None:
        findings.append("index.html sem Content-Security-Policy")
    else:
        directives = {part.strip() for part in csp.group(2).split(";")}
        findings.extend(f"CSP sem {required}" for required in REQUIRED_CSP_DIRECTIVES if required not in directives)
    scanned = {index_path}
    for asset in loaded_assets(index_html):
        if re.match(r"^(?:[a-z]+:)?//", asset, re.IGNORECASE):
            findings.append(f"arquivo de outro domínio: {asset}")
            continue
        path = _resolve(asset, site_dir, shared_root)
        if not path.exists():
            findings.append(f"arquivo carregado ausente: {asset}")
            continue
        if path.suffix in {".js", ".css", ".html"}:
            scanned.add(path)
    app_js = site_dir / "app.js"
    if app_js.exists():
        scanned.add(app_js)
    for path in sorted(scanned):
        text = path.read_text(encoding="utf-8").lower()
        findings.extend(f"marca comercial '{marker}' em {path.name}" for marker in COMMERCIAL_MARKERS if marker in text)
    return findings


def strip_league_links(site_root: Path, slug: str = LOL_SLUG) -> int:
    """Remove os links `data-league=slug` de todos os HTML do artefato (fora da pasta da própria competição)."""
    pattern = _league_link_pattern(slug)
    removed = 0
    for path in sorted(site_root.rglob("*.html")):
        if slug in path.relative_to(site_root).parts:
            continue
        text = path.read_text(encoding="utf-8")
        new_text, count = pattern.subn("", text)
        if count:
            path.write_text(new_text, encoding="utf-8")
            removed += count
    return removed


def league_references(site_root: Path, slug: str = LOL_SLUG) -> list[str]:
    """Arquivos do artefato (HTML e JS) que ainda apontam para a competição."""
    pattern = _league_reference_pattern(slug)
    found = []
    for path in sorted([*site_root.rglob("*.html"), *site_root.rglob("*.js")]):
        if slug in path.relative_to(site_root).parts:
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            found.append(str(path.relative_to(site_root)))
    return found
