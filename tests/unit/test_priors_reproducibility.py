"""`export-match-priors` idêntico entre processos (card cerebro-operacao#151). Dados SINTÉTICOS.

A semente de hash muda a ordem de iteração de `frozenset`; somas e médias sobre clubes na virada de temporada não
podem depender dela.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
EXPORT_SCRIPT = """
import sys
from datetime import UTC, datetime
from brasileirao.config import ModelTrainingConfig, RatingParams
from brasileirao.data_pipeline.clubs import load_club_registry
from brasileirao.exports.match_priors import PriorInputs, build_match_priors
from brasileirao.pipeline import ModelConfig
from tests.fixtures.synthetic import SYNTHETIC_CLUBS_CSV, synthetic_history

config = ModelConfig("elo_attack_defense", RatingParams(), dynamic_ratings=False, goal_dispersion=True)
registry = load_club_registry(SYNTHETIC_CLUBS_CSV)
inputs = PriorInputs(synthetic_history(), registry, config, ModelTrainingConfig(first_training_season=2030))
build_match_priors(inputs, [2031, 2032], generated_at=datetime(2033, 1, 1, tzinfo=UTC)).to_parquet(sys.argv[1])
"""


def _export_in_subprocess(output: Path, hash_seed: str) -> pd.DataFrame:
    environment = {
        **os.environ,
        "PYTHONHASHSEED": hash_seed,
        "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), str(ROOT / "src"), os.environ.get("PYTHONPATH", "")])),
    }
    subprocess.run(
        [sys.executable, "-c", EXPORT_SCRIPT, str(output)], cwd=ROOT, env=environment, check=True, timeout=600
    )
    return pd.read_parquet(output)


@pytest.fixture(scope="module")
def exports(tmp_path_factory: pytest.TempPathFactory) -> tuple[pd.DataFrame, pd.DataFrame]:
    directory = tmp_path_factory.mktemp("priors_reproducibility")
    return (
        _export_in_subprocess(directory / "seed_1.parquet", "1"),
        _export_in_subprocess(directory / "seed_2.parquet", "2"),
    )


def test_export_is_identical_across_hash_seeds(exports: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    first, second = exports
    assert first.equals(second)


def test_exports_are_not_empty(exports: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    assert len(exports[0]) == 760
