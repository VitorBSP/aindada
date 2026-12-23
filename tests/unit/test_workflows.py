"""Invariantes dos workflows do GitHub Actions (ADR-0008: cláusula 6.1, Decisão 3 e G5). Checagem textual."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ACTIVE = ROOT / ".github" / "workflows"
COPIES = ROOT / "infrastructure" / "github-workflows"
WORKFLOWS = sorted(ACTIVE.glob("*.yml"))
PUBLISH = ACTIVE / "publish-site.yml"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_copies_match_active_workflows() -> None:
    copies = {path.name: _text(path) for path in COPIES.glob("*.yml")}
    assert copies == {path.name: _text(path) for path in WORKFLOWS}


@pytest.mark.parametrize("workflow", [path for path in WORKFLOWS if "secrets." in _text(path)], ids=str)
def test_workflow_with_secrets_never_runs_on_pull_requests(workflow: Path) -> None:
    assert re.search(r"^\s*pull_request", _text(workflow), flags=re.MULTILINE) is None


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_no_workflow_uploads_data_files(workflow: Path) -> None:
    assert re.search(r"\.sqlite|\.csv|data/(raw|silver|gold|snapshots)/", _upload_paths(_text(workflow))) is None


def _upload_paths(text: str) -> str:
    """Linhas de cada passo `actions/upload-*`, do `uses:` até o próximo passo."""
    selected: list[str] = []
    inside = False
    for line in text.splitlines():
        if re.match(r"\s*- ", line):
            inside = False
        if "uses: actions/upload-" in line:
            inside = True
        if inside:
            selected.append(line)
    return "\n".join(selected)


def test_deploy_requires_publish_switch() -> None:
    deploy = _text(PUBLISH).split("\n  deploy:\n", 1)[1]
    assert "if: vars.PUBLISH_ENABLED == 'true'" in deploy


def test_publish_runs_gate_with_explicit_season() -> None:
    assert 'publication-gate --season "$SEASON"' in _text(PUBLISH)


def test_token_is_scoped_to_ingest_steps() -> None:
    """ADR-0008, cláusula 6.1, generalizada no ADR-0011: o token só aparece em passos de ingestão."""
    steps = _text(PUBLISH).split("      - name: ")
    with_token = [step.splitlines()[0] for step in steps if "secrets.FOOTBALL_DATA_ORG_TOKEN" in step]
    assert with_token == ["Ingestão de publicação", "Ingestão das ligas europeias"]


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_no_workflow_depends_on_event_repository_payload(workflow: Path) -> None:
    """`github.event.repository.*` pode vir vazio no `schedule` (ajuste 3 do 00)."""
    code = "\n".join(line for line in _text(workflow).splitlines() if not line.lstrip().startswith("#"))
    assert "github.event.repository" not in code


def test_live_url_is_built_from_github_repository() -> None:
    expected = 'live_url="https://${GITHUB_REPOSITORY%%/*}.github.io/${GITHUB_REPOSITORY#*/}/data/api/seasons/'
    assert expected in _text(PUBLISH)


def test_artifact_check_receives_the_live_url() -> None:
    assert '--live-url "${live_url,,}"' in _text(PUBLISH)


def test_upload_requires_publish_switch_or_private_repository_from_api() -> None:
    upload_step = re.compile(
        r"if: vars\.PUBLISH_ENABLED == 'true' \|\| steps\.visibility\.outputs\.private == 'true'\n"
        r"\s+uses: actions/upload-pages-artifact@"
    )
    assert upload_step.search(_text(PUBLISH)) is not None


def test_private_visibility_defaults_to_false_when_the_api_fails() -> None:
    assert '[ "$private" = "true" ] || private=false' in _text(PUBLISH)


def test_snapshot_database_lives_outside_the_checkout() -> None:
    publish = _text(PUBLISH)
    isolation = publish.index('BRASILEIRAO_SNAPSHOT_DB=$RUNNER_TEMP/snapshots/snapshots.sqlite" >> "$GITHUB_ENV"')
    assert isolation < publish.index("brasileirao.cli simulate")


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_actions_are_pinned_by_commit_sha(workflow: Path) -> None:
    references = re.findall(r"uses:\s*(\S+)", _text(workflow))
    assert [ref for ref in references if re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref) is None] == []


def test_schedule_avoids_minute_zero() -> None:
    crons = re.findall(r'cron:\s*"(\S+) ', _text(PUBLISH))
    assert crons and "0" not in crons


def test_summary_lists_sha256_of_exported_json() -> None:
    assert "xargs sha256sum" in _text(PUBLISH)


# --- ADR-0009: atualizar-rodada.yml e inputs do publish-site ---------------------------------------

MATCH_UPDATES = ACTIVE / "atualizar-rodada.yml"


def test_match_updates_crons_are_12_37_and_18_37_brasilia() -> None:
    assert re.findall(r'cron:\s*"([^"]+)"', _text(MATCH_UPDATES)) == ["37 15 * * *", "37 21 * * *"]


def test_match_updates_requires_publish_switch_and_not_off() -> None:
    job = _text(MATCH_UPDATES).split("\n  watch:\n", 1)[1]
    assert all(clause in job for clause in ("vars.PUBLISH_ENABLED == 'true'", "vars.MATCH_UPDATES != 'off'"))


def test_match_updates_has_no_workflow_level_permissions() -> None:
    assert "\npermissions: {}\n" in _text(MATCH_UPDATES)


def test_match_updates_job_permissions_are_minimal() -> None:
    assert "    permissions:\n      contents: read\n      actions: write\n    steps:" in _text(MATCH_UPDATES)


def test_match_updates_job_fits_in_six_hours() -> None:
    assert "timeout-minutes: 360" in _text(MATCH_UPDATES)


def test_match_updates_uses_the_token_once() -> None:
    assert _text(MATCH_UPDATES).count("secrets.FOOTBALL_DATA_ORG_TOKEN") == 1


def test_match_updates_runs_script_isolated() -> None:
    assert "python -I infrastructure/scripts/match_updates.py" in _text(MATCH_UPDATES)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_inputs_never_interpolated_inside_run(workflow: Path) -> None:
    """Inputs só entram nos scripts por variável de ambiente (ADR-0009, "Como publica")."""
    run_blocks = re.findall(r"run: [|>]-?\n((?:\s{10,}.*\n?)+)|run: (.*)", _text(workflow))
    code = "\n".join(block or line for block, line in run_blocks)
    assert "${{ inputs." not in code


def test_publish_site_has_trigger_and_match_ids_inputs() -> None:
    publish = _text(PUBLISH)
    assert all(name in publish for name in ("      trigger:\n", "      match_ids:\n", "run-name:"))


def test_publish_site_checks_match_ids_with_a_regex() -> None:
    assert '[[ "$MATCH_IDS" =~ ^([0-9]' in _text(PUBLISH)


def test_publish_site_keeps_its_concurrency_group() -> None:
    assert "concurrency:\n  group: publish-site\n  cancel-in-progress: false" in _text(PUBLISH)


# --- ADR-0010: Série B no mesmo artefato do Pages ----------------------------------------------------


def test_serie_b_failure_never_blocks_serie_a() -> None:
    assert re.search(r"id: serie_b\n\s+continue-on-error: true", _text(PUBLISH)) is not None


def test_serie_b_runs_its_gate_before_entering_the_artifact() -> None:
    text = _text(PUBLISH)
    assert text.index("brasileirao.serie_b.cli gate") < text.index('cp -r "$RUNNER_TEMP/serie-b" _site/serie-b')


def test_serie_b_steps_come_after_the_serie_a_artifact_check() -> None:
    text = _text(PUBLISH)
    assert text.index("check_site_artifact.py") < text.index("brasileirao.serie_b.cli ingest")


def test_serie_b_ingest_uses_no_secret() -> None:
    step = _text(PUBLISH).split("id: serie_b", 1)[1].split("- name:", 1)[0]
    assert "secrets." not in step


# --- ADR-0011: ligas europeias no mesmo artefato do Pages -------------------------------------------


def test_league_failures_never_block_the_rest() -> None:
    text = _text(PUBLISH)
    ingest = re.search(r"id: leagues_ingest\n\s+continue-on-error: true", text)
    forecast = re.search(r"id: leagues\n\s+continue-on-error: true", text)
    assert ingest is not None and forecast is not None


def test_league_forecast_step_uses_no_secret() -> None:
    step = _text(PUBLISH).split("id: leagues\n", 1)[1].split("- name:", 1)[0]
    assert "secrets." not in step


def test_league_fallback_runs_the_standalone_gate() -> None:
    step = _text(PUBLISH).split("Ligas europeias — incluir no artefato", 1)[1].split("- name:", 1)[0]
    assert 'brasileirao.leagues.cli "$league" gate --standalone' in step


# --- ADR-0013: Mundial de LoL no mesmo artefato do Pages ---------------------------------------------


def test_lol_failure_never_blocks_the_rest() -> None:
    assert re.search(r"id: lol\n\s+continue-on-error: true", _text(PUBLISH)) is not None


def test_lol_step_uses_no_secret() -> None:
    step = _text(PUBLISH).split("id: lol\n", 1)[1].split("- name:", 1)[0]
    assert "secrets." not in step


def test_lol_runs_its_gate_before_entering_the_artifact() -> None:
    text = _text(PUBLISH)
    assert text.index("brasileirao.esports.cli gate") < text.index(
        'cp -r "$RUNNER_TEMP/site-mundial-lol" _site/mundial-lol'
    )


def test_lol_fallback_runs_the_gate() -> None:
    step = _text(PUBLISH).split("Mundial de LoL — incluir no artefato", 1)[1].split("- name:", 1)[0]
    assert "brasileirao.esports.cli gate --site-dir _site/mundial-lol" in step


def test_supabase_key_is_scoped_to_the_simulator_sync() -> None:
    """ADR-0015: a chave de serviço do Supabase só aparece no passo de sincronização do simulador."""
    steps = _text(PUBLISH).split("      - name: ")
    with_key = [step.splitlines()[0] for step in steps if "secrets.SUPABASE_SERVICE_ROLE_KEY" in step]
    assert with_key == ["Simulador — sincronizar com o Supabase"]


def test_simulator_sync_requires_publish_switch() -> None:
    """O ensaio (workflow_dispatch sem PUBLISH_ENABLED) não escreve no banco do simulador."""
    step = next(step for step in _text(PUBLISH).split("      - name: ") if step.startswith("Simulador — sincronizar"))
    assert "if: vars.PUBLISH_ENABLED == 'true'" in step


# --- R11: proteção de entressafra (card #40, adendo de 2026-12-06 do ADR-0007) ----------------------

KEEPALIVE = ACTIVE / "entressafra-keepalive.yml"


def test_keepalive_uses_no_secret() -> None:
    assert "secrets." not in _text(KEEPALIVE)


def test_keepalive_has_no_workflow_level_permissions() -> None:
    assert "\npermissions: {}\n" in _text(KEEPALIVE)


def test_keepalive_job_permissions_never_write_contents() -> None:
    assert "    permissions:\n      contents: read\n      actions: write\n    steps:" in _text(KEEPALIVE)


def test_keepalive_runs_at_most_four_days_apart() -> None:
    """Segunda e quinta: o maior intervalo (quinta → segunda) é de 4 dias, abaixo da semana do Supabase."""
    assert re.findall(r'cron:\s*"([^"]+)"', _text(KEEPALIVE)) == ["23 11 * * 1,4"]


def test_keepalive_requires_switch_not_off_and_main() -> None:
    job = _text(KEEPALIVE).split("\n  keepalive:\n", 1)[1]
    assert all(clause in job for clause in ("vars.OFFSEASON_KEEPALIVE != 'off'", "github.ref == 'refs/heads/main'"))


def test_keepalive_uses_the_github_token_once() -> None:
    assert _text(KEEPALIVE).count("github.token") == 1


def test_keepalive_runs_script_isolated() -> None:
    assert "python3 -I infrastructure/scripts/offseason_keepalive.py" in _text(KEEPALIVE)


def test_keepalive_never_pushes() -> None:
    assert re.search(r"git (push|commit)", _text(KEEPALIVE)) is None


# --- #96: arquivo pré-fechamento da ESPN, desligado por padrão ------------------------------------------------

ESPN_PRECLOSE = ACTIVE / "espn-prefechamento.yml"


def test_espn_preclose_job_only_starts_when_switched_on_or_dry_run() -> None:
    job = _text(ESPN_PRECLOSE).split("\n  capture:\n", 1)[1]
    assert (
        "(vars.ESPN_PRECLOSE_ENABLED == 'on' || vars.ESPN_PRECLOSE_ENABLED == 'dry-run')" in job
        and "github.ref == 'refs/heads/main'" in job
    )


def test_espn_preclose_has_no_workflow_level_permissions() -> None:
    assert "\npermissions: {}\n" in _text(ESPN_PRECLOSE)


def test_espn_preclose_job_never_writes_this_repository() -> None:
    assert "    permissions:\n      contents: read\n    env:" in _text(ESPN_PRECLOSE)


def test_espn_preclose_never_uploads_artifacts() -> None:
    assert "actions/upload-" not in _text(ESPN_PRECLOSE)


def test_espn_preclose_refuses_this_public_repository_as_store() -> None:
    assert '[[ "$STORE_REPO" != "$GITHUB_REPOSITORY" ]]' in _text(ESPN_PRECLOSE)


def test_espn_preclose_checks_the_store_is_private_before_cloning() -> None:
    text = _text(ESPN_PRECLOSE)
    assert text.index("--jq '.private'") < text.index("repository: ${{ vars.ESPN_PRECLOSE_STORE_REPO }}")


def test_espn_preclose_store_steps_only_run_when_on() -> None:
    steps = _text(ESPN_PRECLOSE).split("\n    steps:\n", 1)[1].split("\n      - ")
    with_store = [step for step in steps if "ESPN_PRECLOSE_STORE_TOKEN" in step or "working-directory: store" in step]
    assert with_store and all("if: env.MODE == 'on'" in step for step in with_store)


def test_espn_preclose_dry_run_makes_no_espn_request() -> None:
    assert '[[ "$MODE" == "dry-run" ]] && flags+=(--dry-run)' in _text(ESPN_PRECLOSE)


def test_espn_preclose_runs_the_collector_module_isolated() -> None:
    assert "python -I -m brasileirao.data_pipeline.espn_prefechamento" in _text(ESPN_PRECLOSE)


def test_espn_preclose_cron_avoids_minute_zero_every_15_minutes() -> None:
    assert re.findall(r'cron:\s*"([^"]+)"', _text(ESPN_PRECLOSE)) == ["7,22,37,52 * * * *"]


# --- Painel de frescor dos dados: issue fixa reescrita, sem segredo ------------------------------------------

FRESHNESS = ACTIVE / "painel-frescor.yml"
FRESHNESS_SCRIPT = ROOT / "infrastructure" / "scripts" / "painel_frescor.py"


def test_freshness_uses_no_secret() -> None:
    assert "secrets." not in _text(FRESHNESS)


def test_freshness_has_no_workflow_level_permissions() -> None:
    assert "\npermissions: {}\n" in _text(FRESHNESS)


def test_freshness_job_permissions_are_read_contents_and_write_issues() -> None:
    assert "    permissions:\n      contents: read\n      issues: write\n    steps:" in _text(FRESHNESS)


def test_freshness_runs_after_publish_site_daily_and_on_demand() -> None:
    text = _text(FRESHNESS)
    expected = ("  workflow_run:\n    workflows: [publish-site]\n    types: [completed]\n", "  workflow_dispatch:\n")
    assert all(trigger in text for trigger in expected)


def test_freshness_cron_is_daily_and_avoids_minute_zero() -> None:
    crons = re.findall(r'cron:\s*"([^"]+)"', _text(FRESHNESS))
    assert [cron.split()[0] != "0" and cron.endswith(" * * *") for cron in crons] == [True]


def test_freshness_runs_script_isolated() -> None:
    assert "python3 -I infrastructure/scripts/painel_frescor.py" in _text(FRESHNESS)


def test_freshness_never_dispatches_publish_site() -> None:
    code = _text(FRESHNESS) + _text(FRESHNESS_SCRIPT)
    assert re.search(r"dispatches|actions: write|gh workflow run", code) is None


def test_freshness_script_never_comments() -> None:
    assert "/comments" not in _text(FRESHNESS_SCRIPT)


# --- ADR-0023, Onda 1, item 5: ao vivo das ligas no agendamento -----------------------------------

LIVE_SCORES = ACTIVE / "watch-live-scores.yml"
LEAGUES_ONLY_CRON = "*/15 11-12 * * *"


def test_live_scores_keeps_serie_a_crons_and_adds_leagues_morning() -> None:
    crons = re.findall(r'cron:\s*"([^"]+)"', _text(LIVE_SCORES))
    assert crons == ["*/15 13-23 * * *", "*/15 0-3 * * *", LEAGUES_ONLY_CRON]


def test_live_scores_morning_cron_leaves_serie_a_out() -> None:
    assert f"github.event.schedule == '{LEAGUES_ONLY_CRON}' && '[\"PL\",\"PD\"]'" in _text(LIVE_SCORES)


def test_live_scores_schedule_watches_the_three_leagues() -> None:
    assert '\'["BSA","PL","PD"]\'' in _text(LIVE_SCORES)


def test_live_scores_queue_is_per_league() -> None:
    assert "    concurrency:\n      group: watch-live-scores-${{ matrix.competition }}\n" in _text(LIVE_SCORES)


def test_live_scores_league_failure_does_not_cancel_serie_a() -> None:
    assert "      fail-fast: false\n" in _text(LIVE_SCORES)


def test_live_scores_serie_a_window_command_is_unchanged() -> None:
    assert 'minutes="$(python -I -u scripts/update_live_scores.py --plan-window)"' in _text(LIVE_SCORES)
