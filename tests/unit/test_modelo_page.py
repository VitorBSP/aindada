"""Página /modelo/: a conta do navegador (modelo.js) é a mesma do motor Python."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import cast

import numpy as np
import pytest

from brasileirao.prediction.goals_model import score_matrix
from brasileirao.simulation.club_variance import _after_matches

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "apps" / "web" / "assets" / "modelo.js"
TRACK_RECORD = ROOT / "apps" / "web" / "assets" / "track-record.js"
REPORT = ROOT / "data" / "gold" / "backtest_report.json"
CASES = [(1.5, 1.05, 0.0173, 1.171), (0.6, 2.4, 0.02, 1.0), (2.9, 0.3, 0.0, 1.3), (1.0, 1.0, -0.05, 0.8)]

node_required = pytest.mark.skipif(shutil.which("node") is None, reason="node ausente")


def _node(expression: str) -> object:
    script = (
        f"require({json.dumps(str(TRACK_RECORD))}); require({json.dumps(str(SCRIPT))}); "
        "const m = globalThis.AIndaDaModelo; "
        f"console.log(JSON.stringify({expression}));"
    )
    output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(output)


@node_required
def test_score_matrix_matches_the_engine() -> None:
    browser = np.asarray(_node(f"{json.dumps(CASES)}.map(([h, a, rho, nu]) => m.scoreMatrix(h, a, rho, nu))"))
    engine = np.stack([score_matrix(np.float64(h), np.float64(a), rho, 10, 0.0, nu) for h, a, rho, nu in CASES])
    assert np.max(np.abs(browser - engine)) < 1e-9


@node_required
def test_kalman_update_matches_the_engine() -> None:
    browser = _node("[0, 1, 5, 38].map((n) => m.afterMatches(0.0125, n))")
    engine = [_after_matches(0.0125, n, 0.5**2, 0.01**2) for n in (0, 1, 5, 38)]
    assert np.allclose(browser, engine, rtol=0, atol=1e-15)


@node_required
@pytest.mark.skipif(not REPORT.exists(), reason="relatório de backtest ausente")
def test_validation_table_shows_the_published_log_loss() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    published = {
        key: report[key]
        for key in ("model_version", "generated_at", "test_seasons", "chosen_feature_set", "test_metrics")
    }
    keys = [key for key, _label in cast(list[list[str]], _node("m.VALIDATION_ROWS"))]
    rows = cast(list[dict[str, str]], _node(f"m.validationTable({json.dumps(published)}).rows"))
    expected = {key: _comma(report["test_metrics"][key]["log_loss"]) for key in keys}
    assert {row["key"]: row["logLoss"] for row in rows} == expected


@node_required
@pytest.mark.skipif(not REPORT.exists(), reason="relatório de backtest ausente")
def test_production_rows_show_the_published_section() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    section = report.get("production_2027")
    if not isinstance(section, dict):
        pytest.skip("relatório sem a seção production_2027")
    keys = [key for key, _label in cast(list[list[str]], _node("m.PRODUCTION_ROWS"))]
    published = {"test_seasons": report["test_seasons"], "production_2027": section}
    rows = cast(list[dict[str, str]], _node(f"m.productionRows({json.dumps(published)})"))
    expected = {key: _comma(section["match_level"][key]["log_loss"]) for key in keys}
    assert {row["key"]: row["logLoss"] for row in rows} == expected


def _comma(value: float) -> str:
    return f"{value:.4f}".replace(".", ",")
