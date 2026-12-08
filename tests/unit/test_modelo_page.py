"""Página /modelo/: a conta do navegador (modelo.js) é a mesma do motor Python."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from brasileirao.prediction.goals_model import score_matrix
from brasileirao.simulation.club_variance import _after_matches

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "apps" / "web" / "assets" / "modelo.js"
CASES = [(1.5, 1.05, 0.0173, 1.171), (0.6, 2.4, 0.02, 1.0), (2.9, 0.3, 0.0, 1.3), (1.0, 1.0, -0.05, 0.8)]

node_required = pytest.mark.skipif(shutil.which("node") is None, reason="node ausente")


def _node(expression: str) -> object:
    script = (
        f"require({json.dumps(str(SCRIPT))}); const m = globalThis.AIndaDaModelo; "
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
