"""Variante C do H011 no ao vivo: espelho Python de apps/web/assets/live-model.js e leitura das expulsões da ESPN.

Placares e clubes SINTÉTICOS (synthetic).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from itertools import pairwise
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from brasileirao import live_model

ROOT = Path(__file__).resolve().parents[2]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("update_live_scores_h011", ROOT / "scripts" / "update_live_scores.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


live = _script()


def test_half_time_leaves_55_38_percent() -> None:
    rates = live_model.remaining_rates(1.4, 1.1, minute=45, status="ht", reds_home=0, reds_away=0, variant="h011c")
    assert (rates.home, rates.away) == pytest.approx((1.4 * 0.5538, 1.1 * 0.5538))


def test_home_red_card_factors() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=60, reds_home=1, reds_away=0, variant="h011c")
    share = live_model.curve_remaining(60)
    assert (rates.home / share, rates.away / share) == pytest.approx((0.665, 1.515))


def test_away_red_card_factors() -> None:
    assert live_model.red_multipliers(0, 1) == (1.515, 0.665)


def test_one_red_card_each_side_cancels() -> None:
    assert live_model.red_multipliers(1, 1) == (1.0, 1.0)


def test_missing_red_cards_fall_back_to_variant_a() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=75, variant="h011c")
    assert (rates.variant, rates.home) == ("h011a", pytest.approx(0.239))


def test_rollback_model_is_the_old_linear_rule() -> None:
    assert live_model.remaining_rates(1.5, 1.0, minute=30, variant="atual").home == pytest.approx(1.5 * 65 / 95)


def test_default_variant_is_h011c() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=60, reds_home=1, reds_away=0)
    assert rates.variant == "h011c"


def test_default_without_new_columns_is_exactly_variant_a() -> None:
    rates = live_model.remaining_rates(1.5, 1.0, minute=30)
    share = live_model.curve_remaining(30)
    assert (rates.variant, rates.home, rates.away) == ("h011a", 1.5 * share, 1.0 * share)


def test_unknown_variant_rejected() -> None:
    with pytest.raises(ValueError, match="variante"):
        live_model.remaining_rates(1.0, 1.0, minute=10, variant="h011b")


GRID = [0, 0.5, 1, 7, 14.25, 15, 44, 44.5, 45, 52.5, 89, 89.9, 90, 93, 95, 120]
STATES = [(0.0, 0.0, 0, 0), (1.43, 1.07, 0, 0), (0.62, 0.41, 1, 0), (0.09, 0.05, 2, 2), (0.3, 0.9, 0, 3)]


def _node(script: str) -> Any:
    node = shutil.which("node")
    assert node is not None
    completed = subprocess.run(
        [node, "-e", script, str(ROOT / "apps" / "web" / "assets" / "live-model.js")],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(completed.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_constants_match_python() -> None:
    js = _node(
        "const m = require(process.argv[1]);"
        "process.stdout.write(JSON.stringify({curve: m.CURVE, down: m.RED_DOWN, up: m.RED_UP}));"
    )
    js_values = [value for point in js["curve"] for value in point] + [js["down"], js["up"]]
    python_values = [value for point in live_model.CURVE for value in point] + [live_model.RED_DOWN, live_model.RED_UP]
    assert js_values == python_values


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_curve_matches_python_within_1e_9() -> None:
    js = _node(
        "const m = require(process.argv[1]);"
        f"process.stdout.write(JSON.stringify({GRID}.map((x) => m.curveRemaining(x))));"
    )
    gap = max(abs(a - live_model.curve_remaining(x)) for a, x in zip(js, GRID, strict=True))
    assert gap <= 1e-9


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_final_probability_matches_python_within_1e_9() -> None:
    cases = [(minute, *state) for minute in GRID for state in STATES]
    js = _node(
        "const m = require(process.argv[1]);"
        f"const cases = {json.dumps(cases)};"
        "process.stdout.write(JSON.stringify(cases.map(([minute, rh, ra, gh, ga]) => {"
        " const r = m.remainingRates(rh, ra, {minute, redsHome: gh % 2, redsAway: 0}, 'h011c');"
        " return m.outcomeProbabilities(r.home, r.away, gh, ga); })));"
    )
    gap = 0.0
    for probabilities, (minute, rate_home, rate_away, goals_home, goals_away) in zip(js, cases, strict=True):
        rates = live_model.remaining_rates(
            rate_home, rate_away, minute=minute, reds_home=goals_home % 2, reds_away=0, variant="h011c"
        )
        python = live_model.outcome_probabilities(rates.home, rates.away, goals_home, goals_away)
        gap = max(gap, *(abs(a - b) for a, b in zip(probabilities, python, strict=True)))
    assert gap <= 1e-9


def test_curve_is_the_study_fit_rounded() -> None:
    study = json.loads((ROOT / "notebooks" / "hipoteses" / "h011c_resultados.json").read_text(encoding="utf-8"))
    fitted = [
        max(round(share, 4), live_model.MIN_REMAINING_FRACTION)
        for share in study["ajuste_2026"]["C_completa_por_minuto"]
    ]
    assert [share for _, share in live_model.CURVE] == fitted


def test_curve_has_one_point_per_minute() -> None:
    assert [minute for minute, _ in live_model.CURVE] == [float(minute) for minute in range(96)]


def test_curve_never_increases() -> None:
    shares = [share for _, share in live_model.CURVE]
    assert all(left >= right for left, right in pairwise(shares))


def test_outcome_probabilities_sum_to_one() -> None:
    assert sum(live_model.outcome_probabilities(1.2, 0.8, 1, 1)) == pytest.approx(1.0)


def test_final_whistle_keeps_the_scoreline() -> None:
    assert live_model.outcome_probabilities(0.0, 0.0, 2, 1) == (1.0, 0.0, 0.0)


def _competition(details: list[dict[str, Any]] | None) -> dict[str, Any]:
    comp: dict[str, Any] = {
        "competitors": [
            {"homeAway": "home", "team": {"id": "10"}},
            {"homeAway": "away", "team": {"id": "20"}},
        ]
    }
    if details is not None:
        comp["details"] = details
    return comp


def _red(team: str, athlete: str | None, **extra: Any) -> dict[str, Any]:
    """Vermelho sintético (synthetic) do `details[]`; `athlete=None` deixa `athletesInvolved` vazio."""
    involved = [{"id": athlete, "displayName": "Atleta Sintético"}] if athlete else []
    return {"redCard": True, "team": {"id": team}, "athletesInvolved": involved, **extra}


def test_espn_red_cards_counted_by_side() -> None:
    details = [
        _red("20", "901"),
        {"redCard": False, "yellowCard": True, "team": {"id": "10"}, "athletesInvolved": [{"id": "902"}]},
        _red("20", "903"),
    ]
    assert live.espn_red_cards(_competition(details)) == (0, 2)


def test_espn_red_card_with_athlete_counts() -> None:
    assert live.espn_red_cards(_competition([_red("10", "904")])) == (1, 0)


def test_espn_red_card_without_athlete_is_ignored() -> None:
    assert live.espn_red_cards(_competition([_red("10", None)])) == (0, 0)


def test_espn_red_card_overturned_by_var_without_athlete_is_ignored() -> None:
    details = [_red("20", None, clock={"displayValue": "58'"}), {"type": {"text": "VAR Decision: No Red Card"}}]
    assert live.espn_red_cards(_competition(details)) == (0, 0)


def test_espn_without_details_is_unknown() -> None:
    assert live.espn_red_cards(_competition(None)) is None


def test_row_without_red_cards_keeps_old_columns() -> None:
    row = live.build_score("2099-sintetico-a-sintetico-b", "live", "1-0", 30, 38).as_row()
    assert "home_red_cards" not in row


def test_row_with_red_cards_sends_both_columns() -> None:
    score = live.replace(
        live.build_score("2099-sintetico-a-sintetico-b", "live", "1-0", 30, 38), home_red_cards=1, away_red_cards=0
    )
    assert (score.as_row()["home_red_cards"], score.as_row()["away_red_cards"]) == (1, 0)


# ---------------------------------------------------------------------------- H011d, D2 no acréscimo (migração 0012)


def _h011d(name: str) -> Any:
    return json.loads((ROOT / "notebooks" / "hipoteses" / name).read_text(encoding="utf-8"))


def test_stoppage_tables_are_the_product_fit_rounded() -> None:
    product = _h011d("h011d_produto.json")
    fitted = [round(share, 4) for share in product["fracao_D2_45_mais_k"] + product["fracao_D2_90_mais_k"]]
    assert list(live_model.STOPPAGE_FIRST_HALF + live_model.STOPPAGE_SECOND_HALF) == fitted


def test_stoppage_tables_match_the_approved_study() -> None:
    study = _h011d("h011d_resultados.json")["ajuste_2026"]
    first = list(live_model.STOPPAGE_FIRST_HALF[: len(study["fracao_D2_45_mais_k"])])
    assert first + list(live_model.STOPPAGE_SECOND_HALF) == study["fracao_D2_45_mais_k"] + study["fracao_D2_90_mais_k"]


def test_stoppage_ninety_plus_three() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=90, added=3, variant="h011c")
    assert rates.home == pytest.approx(live_model.STOPPAGE_SECOND_HALF[3])


def test_stoppage_ignored_at_half_time() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=45, status="ht", added=4, variant="h011c")
    assert rates.home == pytest.approx(0.5538)


def test_stoppage_ignored_outside_45_and_90() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=60, added=0, variant="h011c")
    assert rates.home == pytest.approx(live_model.curve_remaining(60))


def test_stoppage_ignored_by_the_rollback_model() -> None:
    assert live_model.remaining_rates(1.0, 1.0, minute=90, added=3, variant="atual").home == pytest.approx(5 / 95)


def test_stoppage_beyond_fifteen_uses_fifteen() -> None:
    assert live_model.stoppage_remaining(90, "live", 23) == live_model.STOPPAGE_SECOND_HALF[15]


ADDED = [None, 0, 1, 3, 7, 15, 20]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_stoppage_tables_match_python() -> None:
    js = _node(
        "const m = require(process.argv[1]);"
        "process.stdout.write(JSON.stringify([m.STOPPAGE_FIRST_HALF, m.STOPPAGE_SECOND_HALF, m.MAX_ADDED_MINUTE]));"
    )
    python = [list(live_model.STOPPAGE_FIRST_HALF), list(live_model.STOPPAGE_SECOND_HALF), live_model.MAX_ADDED_MINUTE]
    assert js == python


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_stoppage_probability_matches_python_within_1e_9() -> None:
    cases = [
        (minute, status, added, *state)
        for minute in (44, 45, 60, 89, 90, 93)
        for status in ("live", "ht")
        for added in ADDED
        for state in STATES
    ]
    js = _node(
        "const m = require(process.argv[1]);"
        f"const cases = {json.dumps(cases)};"
        "process.stdout.write(JSON.stringify(cases.map(([minute, status, added, rh, ra, gh, ga]) => {"
        " const r = m.remainingRates(rh, ra, {minute, status, added: added === null ? undefined : added,"
        " redsHome: gh % 2, redsAway: 0}, 'h011c');"
        " return m.outcomeProbabilities(r.home, r.away, gh, ga); })));"
    )
    gap = 0.0
    for probabilities, (minute, status, added, rate_home, rate_away, goals_home, goals_away) in zip(
        js, cases, strict=True
    ):
        rates = live_model.remaining_rates(
            rate_home,
            rate_away,
            minute=minute,
            status=status,
            reds_home=goals_home % 2,
            reds_away=0,
            variant="h011c",
            added=added,
        )
        python = live_model.outcome_probabilities(rates.home, rates.away, goals_home, goals_away)
        gap = max(gap, *(abs(a - b) for a, b in zip(probabilities, python, strict=True)))
    assert gap <= 1e-9


@pytest.mark.parametrize(
    ("clock", "expected"), [("90'+3'", 3), ("45'+2'", 2), ("67'", 0), ("90'+28'", 15), ("HT", None), ("", None)]
)
def test_espn_added_minute(clock: str, expected: int | None) -> None:
    assert live.espn_added_minute({"displayClock": clock}) == expected


def test_added_minute_only_in_the_row_when_known() -> None:
    row = live.build_score("2099-sintetico-a-sintetico-b", "live", "1-0", 90, 38).as_row()
    assert "added_minute" not in row


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_default_matches_python_default_within_1e_9() -> None:
    """Padrão novo (sem flag) nos dois lados, com e sem expulsões e acréscimo."""
    cases = [
        (minute, status, added, reds, *state)
        for minute in (0, 15, 44.5, 45, 60, 89, 90, 93, 120)
        for status in ("live", "ht")
        for added in (None, 0, 3, 20)
        for reds in (None, 1)
        for state in STATES
    ]
    js = _node(
        "const m = require(process.argv[1]);"
        f"const cases = {json.dumps(cases)};"
        "process.stdout.write(JSON.stringify(cases.map(([minute, status, added, reds, rh, ra, gh, ga]) => {"
        " const state = {minute, status};"
        " if (added !== null) state.added = added;"
        " if (reds !== null) { state.redsHome = reds; state.redsAway = 0; }"
        " const r = m.remainingRates(rh, ra, state);"
        " return [r.variant, ...m.outcomeProbabilities(r.home, r.away, gh, ga)]; })));"
    )
    gap = 0.0
    variants_match = True
    for (variant, *probabilities), (minute, status, added, reds, rate_home, rate_away, goals_home, goals_away) in zip(
        js, cases, strict=True
    ):
        rates = live_model.remaining_rates(
            rate_home,
            rate_away,
            minute=minute,
            status=status,
            reds_home=reds,
            reds_away=None if reds is None else 0,
            added=added,
        )
        variants_match = variants_match and variant == rates.variant
        python = live_model.outcome_probabilities(rates.home, rates.away, goals_home, goals_away)
        gap = max(gap, *(abs(a - b) for a, b in zip(probabilities, python, strict=True)))
    assert (variants_match, gap <= 1e-9) == (True, True)
