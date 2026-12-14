"""Checagens de página da homologação: tema aplicado, vocabulário, rodapé e acessibilidade básica.

Separado do runner para ser testado sem navegador: o JS coleta os fatos, `page_problems` decide.
"""

from __future__ import annotations

import re
from typing import Any

APP_FOOTER = (
    "Football data provided by the Football-Data.org API",
    "Adão Duque",
    "Pedir a retirada",
    "Probabilidade não é certeza",
)
STATIC_FOOTER = (
    "Football data provided by the Football-Data.org API",
    "Adão Duque, Kaggle, versão 18",
    "Pedir a retirada",
    "Probabilidade não é certeza",
    "0% e 100% são estimativas",
)
# O widget credita as fontes lidas do próprio arquivo; no export sintético elas não são as reais.
EMBED_FOOTER = ("Probabilidade não é certeza", "0% e 100% são estimativas")

FORBIDDEN_WORD = re.compile(r"\bchances?\b", re.IGNORECASE)

PAGE_AUDIT_JS = r"""() => {
  const skip = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE']);
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => (skip.has(node.parentElement && node.parentElement.tagName)
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  const parts = [];
  while (walker.nextNode()) parts.push(walker.currentNode.nodeValue);
  const text = parts.join(' ').replace(/\s+/g, ' ');
  const shown = (el) => el.getClientRects().length > 0 && !el.closest('[hidden], [aria-hidden="true"]');
  const describe = (el) => `${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${
    el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : ''}`;
  const byIds = (ids) => (ids || '').split(/\s+/).map((id) => document.getElementById(id))
    .filter(Boolean).map((el) => el.textContent).join(' ');
  const nameOf = (el) => [
    el.getAttribute('aria-label'),
    byIds(el.getAttribute('aria-labelledby')),
    el.textContent,
    el.getAttribute('title'),
    ...[...el.querySelectorAll('img[alt], svg[aria-label]')]
      .map((img) => img.getAttribute('alt') || img.getAttribute('aria-label')),
  ].some((value) => value && value.trim());
  const labelled = (el) => Boolean(
    (el.getAttribute('aria-label') || '').trim()
    || byIds(el.getAttribute('aria-labelledby')).trim()
    || (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`))
    || el.closest('label')
    || (el.getAttribute('title') || '').trim()
  );
  const ids = [...document.querySelectorAll('[id]')].map((el) => el.id);
  const controls = 'input:not([type=hidden]):not([type=submit]):not([type=button]), select, textarea';
  return {
    theme: document.documentElement.dataset.theme || '',
    lang: document.documentElement.lang || '',
    text,
    h1: [...document.querySelectorAll('h1')].filter((h) => !h.closest('dialog')).length,
    duplicate_ids: [...new Set(ids.filter((id, i) => ids.indexOf(id) !== i))],
    unnamed_controls: [...document.querySelectorAll('a[href], button, [role=button]')]
      .filter(shown).filter((el) => !nameOf(el)).map(describe).slice(0, 10),
    images_without_alt: [...document.querySelectorAll('img:not([alt])')].map(describe).slice(0, 10),
    unlabelled_fields: [...document.querySelectorAll(controls)]
      .filter(shown).filter((el) => !labelled(el)).map(describe).slice(0, 10),
  };
}"""


def required_footer(route_path: str) -> tuple[str, ...]:
    if route_path.startswith("/embed/"):
        return EMBED_FOOTER
    if route_path.startswith(("/modelo/", "/conhecer/")):
        return STATIC_FOOTER
    return APP_FOOTER


def page_problems(info: dict[str, Any], *, theme: str, footer: tuple[str, ...]) -> list[str]:
    """Lista legível do que a página quebrou; vazia quando passa."""
    problems: list[str] = []
    if info.get("theme") != theme:
        problems.append(f"tema aplicado '{info.get('theme')}', esperado '{theme}'")
    if not str(info.get("lang", "")).startswith("pt"):
        problems.append(f"lang '{info.get('lang')}'")
    text = str(info.get("text", ""))
    found = sorted({match.group(0) for match in FORBIDDEN_WORD.finditer(text)})
    if found:
        problems.append(f"palavra proibida: {', '.join(found)}")
    problems.extend(f"rodapé sem '{item}'" for item in footer if item not in text)
    if info.get("h1") != 1:
        problems.append(f"{info.get('h1')} h1 fora de diálogo")
    for key, label in (
        ("duplicate_ids", "id duplicado"),
        ("unnamed_controls", "controle sem nome acessível"),
        ("images_without_alt", "imagem sem alt"),
        ("unlabelled_fields", "campo sem rótulo"),
    ):
        if info.get(key):
            problems.append(f"{label}: {', '.join(info[key])}")
    return problems
