"""Seção `production_2027` do backtest_report.json (ADR-0021 + ADR-0022). Dados SINTÉTICOS: o relatório e as
finalizações abaixo são inventados para o teste (tests/fixtures/synthetic.py), não vêm do backtest real."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from brasileirao import cli
from brasileirao.competition_rules.season_rules import SeasonRules
from brasileirao.config import ClubStrengthVariance, RatingParams, ShotFeatures
from brasileirao.data_pipeline.team_shots import TeamShotData
from brasileirao.pipeline import ModelConfig
from brasileirao.validation.report import (
    PRODUCTION_SECTION,
    add_production_section,
    kept_production_section,
    production_backtest,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ModelConfig(
    "elo_attack_defense",
    RatingParams(),
    False,
    goal_dispersion=True,
    club_variance=ClubStrengthVariance(0.08, 0.5, 0.01, 2027),
    shot_features=ShotFeatures("espn_sog", 3.0, 8.0, 2027),
)
MATCH_KEYS = {"n_matches", "log_loss", "brier", "rps", "home_goal_deviance", "away_goal_deviance"}
SEASON_KEYS = {
    "title_brier",
    "top4_brier",
    "relegation_brier",
    "position_log_loss",
    "points_mae",
    "points_interval_90_coverage",
}


def _metrics(log_loss: float) -> dict[str, float]:
    return {"n_matches": 380, "log_loss": log_loss, "brier": 0.6, "rps": 0.2}


def _legacy_report() -> dict[str, Any]:
    """Relatório no formato atual, só com as chaves que o site lê (valores inventados)."""
    return {
        "generated_at": "2032-01-01T00:00:00+00:00",
        "model_version": "cmp-elo-ad-0.3.0",
        "validation_seasons": [2028, 2029],
        "test_seasons": [2030, 2031],
        "chosen_feature_set": "elo_attack_defense",
        "test_metrics": {
            "base_rate": _metrics(1.07),
            "elo_only": _metrics(1.03),
            "attack_defense_only": _metrics(1.04),
            "elo_attack_defense": _metrics(1.02),
        },
        "test_metrics_by_season": {"2030": _metrics(1.02), "2031": _metrics(1.03)},
        "calibration": {
            outcome: {"ece": 0.01, "bins": [{"predicted": 0.4, "observed": 0.41, "n": 100}]}
            for outcome in ("home", "draw", "away")
        },
        "draw_rate": {"predicted": 0.27, "observed": 0.28},
        "season_simulation": {
            "n_simulations": 2000,
            "summary_by_round": [{"dynamic_ratings": False, "round": 10, "position_log_loss": 2.5}],
        },
    }


def _synthetic_shots(matches: pd.DataFrame) -> TeamShotData:
    finished = matches[matches["status"] == "finished"].reset_index(drop=True)
    extra = (np.arange(len(finished)) % 3).astype(np.float64)
    linked = pd.DataFrame(
        {
            "match_id": finished["match_id"],
            "event_id": [f"synthetic-{index}" for index in range(len(finished))],
            "shots_home": finished["home_goals"].astype(float) * 3 + 5,
            "shots_away": finished["away_goals"].astype(float) * 3 + 4,
            "sog_home": finished["home_goals"].astype(float) + 2 + extra,
            "sog_away": finished["away_goals"].astype(float) + 2 + (2 - extra),
        }
    )
    return TeamShotData(linked)


def _section(matches: pd.DataFrame, rules: SeasonRules, shots: TeamShotData) -> dict[str, Any]:
    return production_backtest(matches, rules, CONFIG, shots, seasons=(2031,), rounds=(10, 28), n_simulations=200)


@pytest.fixture(scope="module")
def section(synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules) -> dict[str, Any]:
    return _section(synthetic_matches, synthetic_rules, _synthetic_shots(synthetic_matches))


# --- contrato com o site ------------------------------------------------------------------------------------

NODE_SCRIPT = """
const fs = require("node:fs");
require(process.argv[1] + "/apps/web/assets/track-record.js");
require(process.argv[1] + "/apps/web/assets/modelo.js");
const out = {};
for (const name of ["legacy", "extended"]) {
  const metrics = JSON.parse(fs.readFileSync(process.argv[2] + "/" + name + ".json", "utf8"));
  out[name] = {
    view: globalThis.AIndaDaTrackRecord.buildView(metrics),
    table: globalThis.AIndaDaModelo.validationTable(metrics),
  };
}
process.stdout.write(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def site_views(tmp_path_factory: pytest.TempPathFactory, section: dict[str, Any]) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node indisponível")
    directory = tmp_path_factory.mktemp("site_contract")
    (directory / "legacy.json").write_text(json.dumps(_legacy_report()), encoding="utf-8")
    (directory / "extended.json").write_text(
        json.dumps({**_legacy_report(), PRODUCTION_SECTION: section}), encoding="utf-8"
    )
    completed = subprocess.run(
        [node, "-e", NODE_SCRIPT, str(ROOT), str(directory)], check=True, capture_output=True, text=True, timeout=60
    )
    views: dict[str, Any] = json.loads(completed.stdout)
    return views


def test_legacy_report_still_builds_the_performance_view(site_views: dict[str, Any]) -> None:
    assert site_views["legacy"]["view"] is not None


def test_legacy_report_still_builds_the_validation_table(site_views: dict[str, Any]) -> None:
    assert site_views["legacy"]["table"] is not None


def test_new_section_does_not_change_the_performance_view(site_views: dict[str, Any]) -> None:
    assert site_views["extended"]["view"] == site_views["legacy"]["view"]


def test_new_section_does_not_change_the_validation_table(site_views: dict[str, Any]) -> None:
    assert site_views["extended"]["table"] == site_views["legacy"]["table"]


def test_adding_the_section_keeps_every_existing_key(tmp_path: Path, section: dict[str, Any]) -> None:
    path = tmp_path / "backtest_report.json"
    path.write_text(json.dumps(_legacy_report()), encoding="utf-8")
    updated = add_production_section(path, section)
    assert {key: updated[key] for key in _legacy_report()} == _legacy_report()


def test_adding_the_section_adds_only_one_key(tmp_path: Path, section: dict[str, Any]) -> None:
    path = tmp_path / "backtest_report.json"
    path.write_text(json.dumps(_legacy_report()), encoding="utf-8")
    assert set(add_production_section(path, section)) - set(_legacy_report()) == {PRODUCTION_SECTION}


def test_rewriting_the_report_keeps_the_section(tmp_path: Path, section: dict[str, Any]) -> None:
    path = tmp_path / "backtest_report.json"
    path.write_text(json.dumps({**_legacy_report(), PRODUCTION_SECTION: section}, default=str), encoding="utf-8")
    assert PRODUCTION_SECTION in kept_production_section(path)


def test_report_without_the_section_keeps_nothing(tmp_path: Path) -> None:
    path = tmp_path / "backtest_report.json"
    path.write_text(json.dumps(_legacy_report()), encoding="utf-8")
    assert kept_production_section(path) == {}


# --- conteúdo da seção --------------------------------------------------------------------------------------


def test_section_compares_the_three_configurations(section: dict[str, Any]) -> None:
    assert (
        set(section["match_level"])
        == set(section["season_level"]["overall"])
        == {
            "reference_2026",
            "sog_only_2027",
            "production_2027",
        }
    )


def test_match_level_has_the_backtest_metrics(section: dict[str, Any]) -> None:
    assert set(section["match_level"]["production_2027"]) >= MATCH_KEYS


def test_season_level_has_the_simulation_metrics(section: dict[str, Any]) -> None:
    assert set(section["season_level"]["overall"]["production_2027"]) == SEASON_KEYS


def test_section_records_the_2027_label(section: dict[str, Any]) -> None:
    assert section["model_version"] == "cmp-elo-ad-0.3.0+kalman-h003b+sog-h005b"


def test_section_records_the_frozen_half_lives(section: dict[str, Any]) -> None:
    assert section["configs"]["production_2027"]["shot_features"] == {
        "source": "espn_sog",
        "h_for": 3.0,
        "h_against": 8.0,
    }


def test_section_records_the_training_window(section: dict[str, Any]) -> None:
    assert section["training_window"] == "max(S - 10, 2011) .. S - 1"


def test_sog_changes_the_match_level_numbers(section: dict[str, Any]) -> None:
    levels = section["match_level"]
    assert levels["production_2027"]["log_loss"] != levels["reference_2026"]["log_loss"]


def test_section_has_only_aggregates(section: dict[str, Any], synthetic_matches: pd.DataFrame) -> None:
    text = json.dumps(section)
    clubs = set(synthetic_matches["home_id"]) | set(synthetic_matches["away_id"])
    assert not any(club in text for club in clubs)


def test_section_is_plain_json(section: dict[str, Any]) -> None:
    assert json.loads(json.dumps(section)) == section


def test_missing_shot_data_is_refused(synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules) -> None:
    empty = TeamShotData(pd.DataFrame(columns=["match_id", "sog_home", "sog_away"]))
    with pytest.raises(ValueError, match="SOG"):
        production_backtest(synthetic_matches, synthetic_rules, CONFIG, empty, seasons=(2031,), rounds=(10,))


# --- vazamento temporal -------------------------------------------------------------------------------------


def test_later_season_changes_nothing_in_the_tested_season(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, section: dict[str, Any]
) -> None:
    altered = synthetic_matches.copy()
    later = (altered["season"] == 2032) & (altered["status"] == "finished")
    altered.loc[later, "home_goals"] = altered.loc[later, "home_goals"] + 3
    shots = _synthetic_shots(synthetic_matches)
    linked = shots.linked.copy()
    linked.loc[linked["match_id"].isin(altered.loc[later, "match_id"]), ["sog_home", "sog_away"]] = 40.0
    after = _section(altered, synthetic_rules, replace(shots, linked=linked))
    assert (after["match_level"], after["season_level"]["overall"]) == (
        section["match_level"],
        section["season_level"]["overall"],
    )


# --- S1: só o SOG (critério prospectivo, commit 5dee9b4) ----------------------------------------------------


def test_sog_only_has_the_same_match_level_as_production(section: dict[str, Any]) -> None:
    assert section["match_level"]["sog_only_2027"] == section["match_level"]["production_2027"]


def test_sog_only_has_the_same_match_level_by_season_as_production(section: dict[str, Any]) -> None:
    by_season = section["match_level_by_season"]
    assert by_season["sog_only_2027"] == by_season["production_2027"]


def test_sog_only_has_no_club_variance(section: dict[str, Any]) -> None:
    assert section["configs"]["sog_only_2027"]["club_strength_variance"] is None


def test_sog_only_keeps_the_shot_features(section: dict[str, Any]) -> None:
    configs = section["configs"]
    assert configs["sog_only_2027"]["shot_features"] == configs["production_2027"]["shot_features"]


def test_kalman_changes_only_the_season_level(section: dict[str, Any]) -> None:
    overall = section["season_level"]["overall"]
    assert overall["sog_only_2027"] != overall["production_2027"]


def test_sog_only_adds_nothing_to_the_existing_configurations(
    synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules, section: dict[str, Any]
) -> None:
    labels = {"reference_2026", "production_2027"}
    overall = section["season_level"]["overall"]
    rerun = _section(synthetic_matches, synthetic_rules, _synthetic_shots(synthetic_matches))["season_level"]["overall"]
    assert {label: overall[label] for label in labels} == {label: rerun[label] for label in labels}


# --- subcomando backtest-production -------------------------------------------------------------------------


def _cli_arguments(report: Path) -> Any:
    return cli.argparse.Namespace(report=str(report), rules_season=2026, simulations=10, seed=7)


def test_command_refuses_without_the_espn_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules
) -> None:
    from brasileirao.data_pipeline import team_shots  # noqa: PLC0415

    report = tmp_path / "backtest_report.json"
    report.write_text(json.dumps(_legacy_report()), encoding="utf-8")
    monkeypatch.setattr(cli, "read_matches", lambda _path: synthetic_matches)
    monkeypatch.setattr(cli, "load_model_config", lambda: CONFIG)
    monkeypatch.setattr(cli, "load_season_rules", lambda _season: synthetic_rules)
    empty = TeamShotData(pd.DataFrame(columns=["match_id", "sog_home", "sog_away"]))
    monkeypatch.setattr(team_shots, "load_team_shot_data", lambda _matches, _registry: empty)
    assert cli.command_backtest_production(_cli_arguments(report)) == 1


def test_refused_command_leaves_the_report_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synthetic_matches: pd.DataFrame, synthetic_rules: SeasonRules
) -> None:
    from brasileirao.data_pipeline import team_shots  # noqa: PLC0415

    report = tmp_path / "backtest_report.json"
    report.write_text(json.dumps(_legacy_report()), encoding="utf-8")
    monkeypatch.setattr(cli, "read_matches", lambda _path: synthetic_matches)
    monkeypatch.setattr(cli, "load_model_config", lambda: CONFIG)
    monkeypatch.setattr(cli, "load_season_rules", lambda _season: synthetic_rules)
    empty = TeamShotData(pd.DataFrame(columns=["match_id", "sog_home", "sog_away"]))
    monkeypatch.setattr(team_shots, "load_team_shot_data", lambda _matches, _registry: empty)
    cli.command_backtest_production(_cli_arguments(report))
    assert json.loads(report.read_text(encoding="utf-8")) == _legacy_report()


def test_command_refuses_without_a_report(tmp_path: Path) -> None:
    assert cli.command_backtest_production(_cli_arguments(tmp_path / "ausente.json")) == 1


def test_command_is_registered() -> None:
    parser = cli.build_parser()
    arguments = parser.parse_args(["backtest-production", "--simulations", "50"])
    assert (arguments.handler, arguments.simulations, arguments.seed) == (cli.command_backtest_production, 50, 7)
