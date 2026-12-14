"""Regras da homologação sobre fatos coletados da página (dados synthetic, sem navegador)."""

from __future__ import annotations

from typing import Any

from tests.browser.page_checks import APP_FOOTER, EMBED_FOOTER, STATIC_FOOTER, page_problems, required_footer


def clean_page(**overrides: Any) -> dict[str, Any]:
    page: dict[str, Any] = {
        "theme": "light",
        "lang": "pt-BR",
        "text": " ".join(STATIC_FOOTER) + " Adão Duque",
        "h1": 1,
        "duplicate_ids": [],
        "unnamed_controls": [],
        "images_without_alt": [],
        "unlabelled_fields": [],
    }
    page.update(overrides)
    return page


def test_clean_page_passes() -> None:
    assert page_problems(clean_page(), theme="light", footer=APP_FOOTER) == []


def test_flags_theme_that_did_not_apply() -> None:
    assert page_problems(clean_page(theme="dark"), theme="light", footer=()) == [
        "tema aplicado 'dark', esperado 'light'"
    ]


def test_flags_forbidden_word() -> None:
    assert page_problems(clean_page(text="Qual a Chance do time?"), theme="light", footer=()) == [
        "palavra proibida: Chance"
    ]


def test_does_not_flag_word_inside_another() -> None:
    assert page_problems(clean_page(text="chanceler"), theme="light", footer=()) == []


def test_flags_missing_footer_attribution() -> None:
    assert page_problems(clean_page(text="Probabilidade não é certeza"), theme="light", footer=EMBED_FOOTER) == [
        "rodapé sem '0% e 100% são estimativas'"
    ]


def test_flags_page_without_heading_level_one() -> None:
    assert page_problems(clean_page(h1=0), theme="light", footer=()) == ["0 h1 fora de diálogo"]


def test_flags_unnamed_control() -> None:
    assert page_problems(clean_page(unnamed_controls=["button.x"]), theme="light", footer=()) == [
        "controle sem nome acessível: button.x"
    ]


def test_embed_route_uses_widget_footer() -> None:
    assert required_footer("/embed/?tema=dark&compact=1") == EMBED_FOOTER


def test_model_page_uses_static_footer() -> None:
    assert required_footer("/modelo/") == STATIC_FOOTER


def test_app_route_uses_app_footer() -> None:
    assert required_footer("/#/simular") == APP_FOOTER
