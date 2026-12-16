"""Leitor da virada da Série B (card #40). Todo wikitext aqui é sintético (synthetic); o regulamento é o versionado."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from brasileirao.contracts import Club
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.serie_b import virada
from brasileirao.serie_b.rules import load_serie_b_rules
from brasileirao.serie_b.sources import SourceFormatError

ROOT = Path(__file__).resolve().parents[2]
RULES = load_serie_b_rules(2026)
CODES = [f"S{index:02d}" for index in range(1, 21)]
NAMES = {code: f"Sintético {code}" for code in CODES}
REGISTRY = ClubRegistry(
    clubs={
        f"sintetico-{code.lower()}": Club(
            club_id=f"sintetico-{code.lower()}", display_name=name, short_name=code, state="XX", aliases=()
        )
        for code, name in NAMES.items()
    },
    alias_index={name: f"sintetico-{code.lower()}" for code, name in NAMES.items()}
    | {"Sintético Três FC": "sintetico-s03"},
)


def standings_text(played_override: dict[str, int] | None = None, order: list[str] | None = None) -> str:
    """Classificação sintética (synthetic): pontos estritamente decrescentes, 38 jogos por clube."""
    lines = ["Predefinição sintética (synthetic).", "{{#invoke:Sports table|main|style=WDL", "|update=7 de dezembro"]
    lines.append("|team_order=" + ", ".join(order or CODES))
    for index, code in enumerate(CODES):
        wins, draws = 25 - index, 8
        losses = 38 - wins - draws - (played_override or {}).get(code, 0)
        lines.append(f"|name_{code}={{{{Futebol {NAMES[code]}|estado=antes}}}}")
        lines.append(f"|win_{code}={wins} |draw_{code}={draws} |loss_{code}={losses}")
        lines.append(f"|gf_{code}={50 - index} |ga_{code}={20 + index}")
    lines.append("}}")
    return "\n".join(lines) + "\n"


def box(home: str, score: str, away: str, date: str = "1 de dezembro", extra: str = "") -> str:
    return (
        "{{Futebol caixa\n"
        f"|data = {date}\n|time1 = {home}\n|placar = {score}\n|time2 = {away}\n{extra}"
        "|estádio = [[Estádio Sintético]]\n}}\n"
    )


def page_text(*boxes: str, heading: str = "== Playoffs ==") -> str:
    """Página sintética (synthetic) com uma seção de playoffs e outra depois dela."""
    return (
        "Página sintética (synthetic).\n== Classificação ==\nTexto.\n"
        + f"{heading}\n"
        + "".join(boxes)
        + "== Artilharia ==\n"
        + box(NAMES["S01"], "9–0", NAMES["S02"])
    )


def regular_playoffs(group_a: tuple[str, str] = ("0–1", "2–0"), group_b: tuple[str, str] = ("1–1", "2–1")) -> str:
    """Ida na casa do pior colocado, volta na casa do melhor (Art. 13, § 2º)."""
    return page_text(
        box(NAMES["S06"], group_a[0], NAMES["S03"]),
        box(NAMES["S03"], group_a[1], NAMES["S06"]),
        box(NAMES["S05"], group_b[0], NAMES["S04"]),
        box(NAMES["S04"], group_b[1], NAMES["S05"]),
    )


def report_for(page: str, standings: str | None = None) -> virada.ViradaReport:
    return virada.build_report(2026, page, standings or standings_text(), RULES, REGISTRY)


def test_final_standings_keep_the_page_order() -> None:
    standings = virada.parse_final_standings(standings_text(), 2026, RULES)
    assert standings.order == tuple(NAMES[code] for code in CODES) and standings.complete


def test_standings_with_a_missing_game_are_not_final() -> None:
    standings = virada.parse_final_standings(standings_text({"S07": 1}), 2026, RULES)
    assert not standings.complete


def test_standings_out_of_article_12_order_are_flagged() -> None:
    swapped = [*CODES[:2], CODES[3], CODES[2], *CODES[4:]]
    standings = virada.parse_final_standings(standings_text(order=swapped), 2026, RULES)
    assert any("Art. 12" in problem for problem in standings.problems)


def test_standings_without_explicit_order_are_refused() -> None:
    text = re.sub(r"\|team_order=[^\n]*\n", "", standings_text())
    with pytest.raises(SourceFormatError):
        virada.parse_final_standings(text, 2026, RULES)


def test_incomplete_standings_leave_promotion_unknown() -> None:
    report = report_for(regular_playoffs(), standings_text({"S07": 1}))
    assert report.playoffs is None and report.promoted == ()


def test_points_decide_the_group() -> None:
    group = report_for(regular_playoffs()).playoffs.groups[0]  # type: ignore[union-attr]
    assert (group.winner, group.decided_by) == (NAMES["S03"], "pontos")


def test_goal_difference_breaks_a_points_tie() -> None:
    group = report_for(regular_playoffs(group_a=("3–0", "1–0"))).playoffs.groups[0]  # type: ignore[union-attr]
    assert (group.winner, group.decided_by) == (NAMES["S06"], "saldo")


def test_full_tie_goes_to_the_better_position() -> None:
    playoffs = report_for(regular_playoffs(group_b=("1–1", "1–1"))).playoffs
    assert playoffs is not None and (playoffs.groups[1].winner, playoffs.groups[1].decided_by) == (
        NAMES["S04"],
        "melhor posição",
    )


def test_penalties_on_the_page_do_not_override_article_13() -> None:
    page = page_text(
        box(NAMES["S06"], "1–1", NAMES["S03"]),
        box(NAMES["S03"], "0–0", NAMES["S06"], extra="|pênaltis = 3–5\n"),
        box(NAMES["S05"], "0–1", NAMES["S04"]),
        box(NAMES["S04"], "1–0", NAMES["S05"]),
    )
    group = report_for(page).playoffs.groups[0]  # type: ignore[union-attr]
    assert group.winner == NAMES["S03"] and any("pênaltis" in warning for warning in group.warnings)


def test_penalties_written_inside_the_score_are_read() -> None:
    page = page_text(box(NAMES["S06"], "1–1", NAMES["S03"]), box(NAMES["S03"], "0–0 (4–2 pên.)", NAMES["S06"]))
    playoffs = report_for(page).playoffs
    assert playoffs is not None and playoffs.groups[0].legs[1].penalties == (4, 2)


def test_leg_without_score_leaves_the_winner_unknown() -> None:
    report = report_for(regular_playoffs(group_b=("1–1", "")))
    assert report.playoffs is not None and report.playoffs.groups[1].winner is None and report.promoted == ()


def test_promoted_are_the_top_two_plus_group_winners() -> None:
    report = report_for(regular_playoffs())
    assert report.promoted == ("sintetico-s01", "sintetico-s02", "sintetico-s03", "sintetico-s04")


def test_report_without_problems_on_a_clean_page() -> None:
    assert report_for(regular_playoffs()).problems == []


def test_missing_playoff_section_is_reported() -> None:
    report = report_for(page_text(heading="== Estatísticas =="))
    assert "seção de playoffs não encontrada na página" in report.problems and report.promoted == ()


def test_extra_match_in_the_section_is_listed_and_ignored() -> None:
    page = regular_playoffs().replace(
        "== Artilharia ==", "=== Final ===\n" + box(NAMES["S03"], "2–0", NAMES["S04"]) + "== Artilharia =="
    )
    report = report_for(page)
    assert report.playoffs is not None and len(report.playoffs.extra_matches) == 1 and len(report.promoted) == 4


def test_regular_season_boxes_outside_the_section_are_ignored() -> None:
    playoffs = report_for(regular_playoffs()).playoffs
    assert playoffs is not None and playoffs.extra_matches == ()


def test_alias_on_the_game_box_is_matched_to_the_standings() -> None:
    page = regular_playoffs().replace(f"time2 = {NAMES['S03']}", "time2 = [[Sintético Três FC]]", 1)
    playoffs = report_for(page).playoffs
    assert playoffs is not None and len(playoffs.groups[0].legs) == 2


def test_return_leg_away_from_the_better_club_is_warned() -> None:
    page = page_text(
        box(NAMES["S03"], "1–0", NAMES["S06"]),
        box(NAMES["S06"], "0–1", NAMES["S03"]),
        box(NAMES["S05"], "1–1", NAMES["S04"]),
        box(NAMES["S04"], "2–1", NAMES["S05"]),
    )
    playoffs = report_for(page).playoffs
    assert playoffs is not None and any("volta" in warning for warning in playoffs.groups[0].warnings)


def test_illegible_playoff_score_is_refused() -> None:
    with pytest.raises(SourceFormatError):
        report_for(regular_playoffs(group_a=("W.O.", "2–0")))


def test_unknown_club_blocks_the_promotion() -> None:
    registry = ClubRegistry(clubs={}, alias_index={})
    report = virada.build_report(2026, regular_playoffs(), standings_text(), RULES, registry)
    assert report.promoted == () and any("sem cadastro" in problem for problem in report.problems)


def test_promoted_without_serie_a_registry_line_is_flagged() -> None:
    report = virada.build_report(
        2026, regular_playoffs(), standings_text(), RULES, REGISTRY, serie_a_club_ids=frozenset({"sintetico-s01"})
    )
    assert any("V3" in problem for problem in report.problems)


def test_summary_carries_provenance_and_attribution() -> None:
    revision = virada.Revision("Página sintética", 123, "2026-12-07T00:00:00Z", "0" * 64)
    report = virada.build_report(2026, regular_playoffs(), standings_text(), RULES, REGISTRY, revision, revision)
    summary = virada.render_summary(report)
    assert "oldid=123" in summary and "CC BY-SA 4.0" in summary


def test_main_writes_the_job_summary_and_exits_zero(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    revision = virada.Revision("Página sintética", 1, "2026-12-07T00:00:00Z", "0" * 64)
    monkeypatch.setattr(
        virada, "fetch_revisions", lambda *_: ((regular_playoffs(), revision), (standings_text(), revision))
    )
    monkeypatch.setattr(virada, "load_club_registry", lambda _path: REGISTRY)
    summary_path = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_path))
    code = virada.main(["--season", "2026", "--raw-dir", str(tmp_path / "raw")])
    assert code == 0 and "Promovidos" in summary_path.read_text(encoding="utf-8")


def test_main_exits_nonzero_when_something_is_unknown(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    revision = virada.Revision("Página sintética", 1, "2026-12-07T00:00:00Z", "0" * 64)
    page = regular_playoffs(group_b=("1–1", ""))
    monkeypatch.setattr(virada, "fetch_revisions", lambda *_: ((page, revision), (standings_text(), revision)))
    monkeypatch.setattr(virada, "load_club_registry", lambda _path: REGISTRY)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert virada.main(["--season", "2026", "--raw-dir", str(tmp_path / "raw")]) == 1


WORKFLOW = ROOT / ".github" / "workflows" / "serie-b-virada.yml"


def _workflow_code() -> str:
    return "\n".join(
        line for line in WORKFLOW.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")
    )


def test_workflow_runs_only_on_manual_dispatch() -> None:
    triggers = _workflow_code().split("\non:\n", 1)[1].split("\n\n", 1)[0]
    assert re.findall(r"^  (\w+):", triggers, flags=re.MULTILINE) == ["workflow_dispatch"]


def test_workflow_neither_commits_nor_uploads() -> None:
    code = _workflow_code()
    assert re.search(r"git (commit|push)|actions/upload-|contents: write|publish-site", code) is None


def test_workflow_writes_the_step_summary() -> None:
    assert "python -m brasileirao.serie_b.virada" in _workflow_code()
