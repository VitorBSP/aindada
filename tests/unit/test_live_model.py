"""Variante C do H011 no ao vivo: espelho Python de apps/web/assets/live-model.js e leitura das expulsões da ESPN.

Placares e clubes SINTÉTICOS (synthetic).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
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


def test_half_time_leaves_55_4_percent() -> None:
    rates = live_model.remaining_rates(1.4, 1.1, minute=45, status="ht", reds_home=0, reds_away=0, variant="h011c")
    assert (rates.home, rates.away) == pytest.approx((1.4 * 0.554, 1.1 * 0.554))


def test_home_red_card_factors() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=60, reds_home=1, reds_away=0, variant="h011c")
    share = live_model.curve_remaining(60)
    assert (rates.home / share, rates.away / share) == pytest.approx((0.686, 1.559))


def test_away_red_card_factors() -> None:
    assert live_model.red_multipliers(0, 1) == (1.559, 0.686)


def test_one_red_card_each_side_cancels() -> None:
    assert live_model.red_multipliers(1, 1) == (1.0, 1.0)


def test_missing_red_cards_fall_back_to_variant_a() -> None:
    rates = live_model.remaining_rates(1.0, 1.0, minute=75, variant="h011c")
    assert (rates.variant, rates.home) == ("h011a", pytest.approx(0.239))


def test_current_model_is_unchanged() -> None:
    assert live_model.remaining_rates(1.5, 1.0, minute=30).home == pytest.approx(1.5 * 65 / 95)


def test_unknown_variant_rejected() -> None:
    with pytest.raises(ValueError, match="variante"):
        live_model.remaining_rates(1.0, 1.0, minute=10, variant="h011b")


@pytest.mark.skipif(shutil.which("node") is None, reason="Node indisponível")
def test_javascript_constants_match_python() -> None:
    script = (
        "const m = require(process.argv[1]);"
        "process.stdout.write(JSON.stringify({curve: m.CURVE, down: m.RED_DOWN, up: m.RED_UP,"
        " samples: [0, 7, 15, 44, 45, 52.5, 89, 95].map((x) => m.curveRemaining(x))}));"
    )
    node = shutil.which("node")
    assert node is not None
    completed = subprocess.run(
        [node, "-e", script, str(ROOT / "apps" / "web" / "assets" / "live-model.js")],
        capture_output=True,
        text=True,
        check=True,
    )
    js = json.loads(completed.stdout)
    js_values = [value for point in js["curve"] for value in point] + [js["down"], js["up"], *js["samples"]]
    python_values = (
        [value for point in live_model.CURVE for value in point]
        + [live_model.RED_DOWN, live_model.RED_UP]
        + [live_model.curve_remaining(x) for x in (0, 7, 15, 44, 45, 52.5, 89, 95)]
    )
    assert js_values == pytest.approx(python_values)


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


def test_espn_red_cards_counted_by_side() -> None:
    details = [
        {"redCard": True, "team": {"id": "20"}},
        {"redCard": False, "yellowCard": True, "team": {"id": "10"}},
        {"redCard": True, "team": {"id": "20"}},
    ]
    assert live.espn_red_cards(_competition(details)) == (0, 2)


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
