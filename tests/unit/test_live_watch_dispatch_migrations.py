"""Disparo do ao vivo pelo Supabase (0008 e 0013). Checagem textual: pg_cron e pg_net só existem no Supabase."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "infrastructure" / "supabase" / "migrations"
SERIE_A = MIGRATIONS / "0008_live_watch_dispatch.sql"
LEAGUES = MIGRATIONS / "0013_live_watch_dispatch_ligas.sql"
WORKFLOW = ROOT / ".github" / "workflows" / "watch-live-scores.yml"
# SHA-256 da 0008 como está aplicada; mudar o disparo da Série A exige trocar este valor de propósito.
SERIE_A_SHA256 = "bc57037681ac4ebd0b0cc21608acbde1cfd512da1eff598d0ead9de46236f803"


def _sql(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_serie_a_dispatch_is_unchanged() -> None:
    assert hashlib.sha256(SERIE_A.read_bytes()).hexdigest() == SERIE_A_SHA256


def _code(path: Path) -> str:
    """SQL sem as linhas de comentário."""
    return "\n".join(line for line in _sql(path).splitlines() if not line.lstrip().startswith("--"))


def test_leagues_never_touch_serie_a_objects() -> None:
    assert re.search(r"live_watch_dispatches\b|live_watch_dispatch\(\)|'live-watch-dispatch'", _code(LEAGUES)) is None


def test_leagues_fire_only_premier_league_and_la_liga() -> None:
    assert "foreach league in array array['PL', 'PD'] loop" in _sql(LEAGUES)


def test_leagues_send_competition_and_auto() -> None:
    assert "jsonb_build_object('auto', 'true', 'competition', league)" in _sql(LEAGUES)


def test_league_codes_are_workflow_choices() -> None:
    assert "options: [BSA, PL, PD, SA, BL1, FL1, CL]" in _sql(WORKFLOW)


def test_leagues_fire_between_11_and_21_utc() -> None:
    assert "if utc_hour < 11 or utc_hour > 21 then" in _sql(LEAGUES)


def test_leagues_throttle_is_per_competition() -> None:
    assert "where d.competition = league and d.dispatched_at > now() - interval '14 minutes'" in _sql(LEAGUES)


def test_leagues_job_has_its_own_name_and_is_not_duplicated() -> None:
    sql = _sql(LEAGUES)
    unschedule = "select cron.unschedule(jobid) from cron.job where jobname = 'live-watch-dispatch-leagues';"
    assert sql.index(unschedule) < sql.index("select cron.schedule('live-watch-dispatch-leagues', '*/15 * * * *'")


def test_leagues_token_comes_from_the_vault() -> None:
    assert "from vault.decrypted_secrets where name = 'github_actions_dispatch_token'" in _sql(LEAGUES)


def test_leagues_dispatch_log_is_closed_to_clients() -> None:
    assert "revoke all on public.live_watch_league_dispatches from public, anon, authenticated;" in _sql(LEAGUES)
