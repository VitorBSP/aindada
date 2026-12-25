"""Sondagem do calendário da Série B na Wikipédia. Wikitext sintético (synthetic), sem clube real."""

from __future__ import annotations

from brasileirao.serie_b.sonda_calendario import probe, render

SYNTHETIC_PAGE = """
== 1ª rodada ==
{{Futebol caixa
|data = 21 de março de 2027
|hora = 16h00 ([[Horário de Brasília|BRT]])
|time1 = Sintético Um FC
|placar = 1–0
|time2 = Sintético Dois FC
}}
{{Futebol caixa
|data = 22 de março de 2027
|time1 = Sintético Três FC
|placar = 0–0
|time2 = Sintético Quatro FC
}}
== Segunda fase ==
{{Futebol caixa
|rodada = 2
|data = 28/03/2027
|time1 = Sintético Dois FC
|time2 = Sintético Um FC
}}
"""


def test_counts_boxes() -> None:
    assert probe(SYNTHETIC_PAGE).boxes == 3


def test_counts_boxes_with_date() -> None:
    assert probe(SYNTHETIC_PAGE).boxes_with_date == 3


def test_counts_boxes_with_time() -> None:
    assert probe(SYNTHETIC_PAGE).boxes_with_time == 1


def test_round_comes_from_parameter_or_heading() -> None:
    assert dict(probe(SYNTHETIC_PAGE).boxes_by_round) == {1: 2, 2: 1}


def test_detects_brasilia_timezone_note() -> None:
    assert probe(SYNTHETIC_PAGE).timezone_mentions == 2


def test_keeps_at_most_three_examples() -> None:
    page = SYNTHETIC_PAGE + SYNTHETIC_PAGE
    assert len(probe(page).examples) == 3


def test_page_without_boxes_falls_back_to_dated_lines() -> None:
    page = "== Jogos ==\n* 21 de março de 2027 — Sintético Um FC 1–0 Sintético Dois FC\n"
    assert probe(page).examples == ["* 21 de março de 2027 — Sintético Um FC 1–0 Sintético Dois FC"]


def test_render_carries_the_revision_id() -> None:
    summary = render("Página sintética", 123456, "2027-01-01T00:00:00Z", "0" * 64, probe(SYNTHETIC_PAGE))
    assert "revisão (oldid) 123456" in summary
