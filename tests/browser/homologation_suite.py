"""Automated Chromium + WebKit homologation runner for AInda dá? (synthetic fixtures only)."""

from __future__ import annotations

import contextlib
import functools
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from tests.browser.page_checks import PAGE_AUDIT_JS, page_problems, required_footer
from tests.fixtures.synthetic import SYNTHETIC_CLUBS_CSV, synthetic_history

from brasileirao.competition_rules.season_rules import ExternalContext, load_season_rules
from brasileirao.config import RatingParams
from brasileirao.data_pipeline.clubs import load_club_registry
from brasileirao.data_pipeline.ingest import with_kickoff_columns
from brasileirao.pipeline import (
    ModelConfig,
    build_round_review,
    build_snapshot,
    export_static_api,
)
from brasileirao.storage.schema import DataInfo
from brasileirao.storage.snapshots import SnapshotStore

ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "apps" / "web"
LAB_PATH = ROOT / "previews" / "visual-evolution" / "index.html"
OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/qa-homologation")

ALL_WIDTHS = [320, 360, 375, 390, 412, 430, 768, 1024, 1080, 1280, 1440, 1920]
THEMES = ["dark", "light"]
# O CI roda os dois motores; localmente dá para restringir (ex.: HOMOLOGATION_BROWSERS=chromium).
BROWSERS = tuple(os.environ.get("HOMOLOGATION_BROWSERS", "chromium,webkit").split(","))

TARGET_CHECK_JS = """() => [
  ...document.querySelectorAll(
    '.vl-btn, #club-select, #metric-select, #scenario-choice, #round-range, .vl-match, summary'
  )
]
.filter(n => n.getClientRects().length && !n.closest('[hidden]'))
.map(n => ({
  name: n.id || n.textContent.trim().slice(0, 30),
  h: Math.round(n.getBoundingClientRect().height * 10) / 10
}))"""

PERF_OBS_JS = """
window.__qaPerf = { lcp: 0, cls: 0 };
try {
  new PerformanceObserver(list => {
    for (const e of list.getEntries()) window.__qaPerf.lcp = Math.round(e.startTime);
  }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver(list => {
    for (const e of list.getEntries()) {
      if (!e.hadRecentInput) window.__qaPerf.cls += e.value;
    }
  }).observe({ type: 'layout-shift', buffered: true });
} catch (_) {}
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


SYNTHETIC_SEASON = 2032
SYNTHETIC_REFERENCE_DATE = "2032-09-20"
APP_SEASON_DIR = "2026"


def build_synthetic_export(target: Path) -> Path:
    """Gera o export estático com o exportador real sobre a história SINTÉTICA de tests/fixtures.

    Um JSON escrito à mão fica fora do contrato quando o export muda; passar pelo exportador
    mantém a suíte no formato que o site realmente recebe.
    """
    external = ExternalContext(
        as_of="2032-10-01",
        libertadores_champion="",
        libertadores_finalists=("sintetico-03", "foreign:Estrangeiro FC"),
        sudamericana_champion="",
        sudamericana_finalists=(),
        cup_champion="",
        cup_runner_up="",
        cup_semifinals=(("sintetico-03", "sintetico-10"), ("sintetico-15", "sintetico-20")),
        notes=("cenário sintético",),
        sources=(),
    )
    rules = replace(load_season_rules(2026), season=SYNTHETIC_SEASON, external=external)
    registry = load_club_registry(SYNTHETIC_CLUBS_CSV)
    matches_data = with_kickoff_columns(synthetic_history())
    reference_date = date.fromisoformat(SYNTHETIC_REFERENCE_DATE)
    info = DataInfo(
        source="synthetic",
        version="synthetic-homologation",
        license_status="synthetic",
        retrieved_at=SYNTHETIC_REFERENCE_DATE,
        warnings=[],
    )
    config = ModelConfig("elo_only", RatingParams(), True)
    store = SnapshotStore(target / "snapshots.sqlite", include_research=True)
    store.save(build_snapshot(matches_data, SYNTHETIC_SEASON, reference_date, 400, 1, rules, registry, config, info))
    store.save_round_review(
        build_round_review(matches_data, SYNTHETIC_SEASON, reference_date, 120, 1, rules, registry, config, info)
    )
    export_static_api(
        store,
        SYNTHETIC_SEASON,
        target / "data",
        now=datetime.combine(reference_date, datetime.min.time(), tzinfo=UTC),
    )
    return target / "data" / "api"


def stage_synthetic_site() -> tuple[Path, dict[str, Any]]:
    tmp = Path(tempfile.mkdtemp(prefix="aindada_homolog_"))
    web = tmp / "web"
    shutil.copytree(WEB_DIR, web, dirs_exist_ok=True)
    webm = web / "assets" / "media" / "duck-simulador-loading.webm"
    if webm.exists():
        webm.unlink()
    exported = build_synthetic_export(tmp / "export")
    api_dir = web / "data" / "api"
    if api_dir.exists():
        shutil.rmtree(api_dir)
    shutil.copytree(exported, api_dir)
    season_dir = api_dir / "seasons" / str(SYNTHETIC_SEASON)
    app_season_dir = api_dir / "seasons" / APP_SEASON_DIR
    if not app_season_dir.exists():
        shutil.copytree(season_dir, app_season_dir)
    predictions = json.loads((season_dir / "predictions.json").read_text(encoding="utf-8"))
    return tmp, predictions


def start_server(directory: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def run_suite() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    staged_tmp, predictions = stage_synthetic_site()
    server, port = start_server(staged_tmp / "web")
    base_url = f"http://127.0.0.1:{port}"
    report: dict[str, Any] = {"lab": [], "app": [], "perf": {}, "failures": []}

    scheduled = [match for match in predictions["matches"] if match["status"] == "scheduled"]
    live_round = min(int(match["round"]) for match in scheduled)
    m0_id, m1_id = [match["match_id"] for match in scheduled if int(match["round"]) == live_round][:2]
    live_rows = [
        {
            "season": SYNTHETIC_SEASON,
            "round": live_round,
            "match_id": m0_id,
            "home_goals": 1,
            "away_goals": 0,
            "minute": 34,
            "status": "live",
            "updated_at": "2032-09-23T22:34:00+00:00",
        },
        {
            "season": SYNTHETIC_SEASON,
            "round": live_round,
            "match_id": m1_id,
            "home_goals": None,
            "away_goals": None,
            "minute": None,
            "status": "scheduled",
            "updated_at": "2032-09-23T22:34:00+00:00",
        },
    ]
    history_rows = [
        {
            "id": 1,
            "competition": "serie-a",
            "season": SYNTHETIC_SEASON,
            "round": live_round,
            "observation_kind": "change",
            "source": "football-data",
            "source_updated_at": None,
            "observed_at": "2032-09-23T22:34:00+00:00",
            "ingested_at": "2032-09-23T22:34:01+00:00",
            "data_version": "synthetic-homologation",
            "model_version": "cmp-elo-ad-0.3.0",
            "matches": [
                {"match_id": m0_id, "status": "live", "home_goals": 1, "away_goals": 0, "minute": 34},
                {"match_id": m1_id, "status": "scheduled", "home_goals": None, "away_goals": None, "minute": None},
            ],
        }
    ]

    def intercept_supabase(route: Any) -> None:
        url = route.request.url
        if "live_round_scores" in url:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(live_rows))
        elif "live_round_snapshots" in url:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(history_rows))
        else:
            route.abort()

    t0 = predictions["teams"][0]["club_id"]
    t1 = predictions["teams"][1]["club_id"]
    routes = [
        ("home", "/#/"),
        ("classificacao", "/#/classificacao"),
        ("clubes", "/#/clubes"),
        ("clube", f"/#/clubes/{t0}"),
        ("rodadas", "/#/rodadas"),
        ("rodadas-comparar", f"/#/rodadas/comparar/{t0},{t1}"),
        ("jogos", "/#/jogos"),
        ("simular", "/#/simular"),
        ("ao-vivo", "/#/ao-vivo"),
        ("ao-vivo-tv", "/#/ao-vivo/tv"),
        ("conhecer", "/conhecer/"),
        ("modelo", "/modelo/"),
        ("embed", "/embed/?tema={theme}"),
        ("embed-compact", "/embed/?tema={theme}&compact=1"),
    ]
    # Larguras de referência: celular (375 e 390) e desktop (1280), cada uma nos dois temas.
    themed_widths = (375, 390, 1280)

    try:
        with sync_playwright() as p:
            for browser_name in BROWSERS:
                launch_kwargs: dict[str, Any] = {"headless": True}
                if browser_name == "chromium":
                    launch_kwargs["channel"] = "chromium"
                    launch_kwargs["args"] = ["--disable-dev-shm-usage"]
                browser = getattr(p, browser_name).launch(**launch_kwargs)
                try:
                    lab_widths = ALL_WIDTHS if browser_name == "chromium" else [320, 375, 390, 768, 1280, 1440]
                    for w in lab_widths:
                        for theme in THEMES:
                            mobile = w <= 768
                            ctx = browser.new_context(
                                viewport={"width": w, "height": 844 if mobile else 900},
                                is_mobile=mobile if browser_name == "chromium" else False,
                                has_touch=mobile,
                                reduced_motion="reduce",
                            )
                            page = ctx.new_page()
                            errs: list[str] = []
                            page.on("pageerror", lambda e, bucket=errs: bucket.append(str(e)))
                            page.route("http*://**", lambda r: r.abort())
                            page.goto(LAB_PATH.as_uri())
                            page.locator("#demo").wait_for(state="visible")
                            page.evaluate("() => document.fonts.ready")
                            if theme == "light":
                                page.locator("#landing-theme").click()
                            page.locator("#variant-a").click()
                            page.locator("#scenario-choice").select_option("A")
                            page.locator("#scenario-run").click()
                            val_a = page.locator("#scenario-number [data-metric-final]").text_content()
                            ov_a = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                            targets = page.evaluate(TARGET_CHECK_JS)
                            small_targets = [t for t in targets if t["h"] < 43.9]
                            if browser_name == "chromium" and w in (375, 1280):
                                shot_a = str(OUT_DIR / f"ab-{w}-{theme}-A.png")
                                page.screenshot(path=shot_a, full_page=True, animations="disabled")
                            page.locator("#variant-b").click()
                            val_b = page.locator("#scenario-number [data-metric-final]").text_content()
                            ov_b = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                            if browser_name == "chromium" and w in (375, 1280):
                                shot_b = str(OUT_DIR / f"ab-{w}-{theme}-B.png")
                                page.screenshot(path=shot_b, full_page=True, animations="disabled")
                            ok = ov_a <= 1 and ov_b <= 1 and not small_targets and val_a == val_b and not errs
                            entry = {
                                "browser": browser_name,
                                "width": w,
                                "theme": theme,
                                "overflow_a": ov_a,
                                "overflow_b": ov_b,
                                "small_targets": small_targets,
                                "ab_equal": val_a == val_b,
                                "errors": errs,
                                "passed": ok,
                            }
                            report["lab"].append(entry)
                            if not ok:
                                report["failures"].append({"suite": "lab", **entry})
                            ctx.close()

                    app_widths = (
                        [320, 360, 375, 390, 412, 430, 768, 1024, 1080, 1280, 1440, 1920]
                        if browser_name == "webkit"
                        else list(themed_widths)
                    )
                    for w in app_widths:
                        theme_list = ["dark", "light"] if w in themed_widths else ["dark"]
                        for theme in theme_list:
                            mobile = w <= 768
                            for r_name, r_path in routes:
                                passed_attempt = False
                                last_err = ""
                                for _attempt in range(3):
                                    ctx = browser.new_context(
                                        viewport={"width": w, "height": 844 if mobile else 900},
                                        has_touch=mobile,
                                        reduced_motion="reduce",
                                    )
                                    page = ctx.new_page()
                                    page.route("https://synthetic.supabase.co/**", intercept_supabase)
                                    sim_cfg = (
                                        "window.AINDA_DA_SIMULATOR = "
                                        "{ supabaseUrl: 'https://synthetic.supabase.co', "
                                        "supabaseAnonKey: 'synthetic-anon' };"
                                    )
                                    theme_js = f"window.localStorage.setItem('ainda-da:tema', {json.dumps(theme)});"
                                    page.add_init_script(f"{PERF_OBS_JS}\n{theme_js}{sim_cfg}")
                                    r_errs: list[str] = []
                                    page.on("pageerror", lambda e, bucket=r_errs: bucket.append(str(e)))
                                    try:
                                        target_path = r_path.format(theme=theme)
                                        page.goto(base_url + target_path, wait_until="load", timeout=15000)
                                        page.wait_for_timeout(450)
                                        # As telas do app montam o h1 depois de ler os dados; sem ele a checagem acusa.
                                        with contextlib.suppress(PlaywrightTimeoutError):
                                            page.wait_for_function("() => document.querySelector('h1')", timeout=8000)
                                        page_issues = page_problems(
                                            page.evaluate(PAGE_AUDIT_JS),
                                            theme=theme,
                                            footer=required_footer(target_path),
                                        )
                                        ov = page.evaluate(
                                            "() => document.documentElement.scrollWidth - window.innerWidth"
                                        )
                                        text = page.locator("main").inner_text()
                                        has_0x0_scheduled = (
                                            r_name == "ao-vivo" and "0 × 0" in text and "Agendado" in text
                                        )
                                        broken_values = sorted(set(re.findall(r"\bundefined\b|\bNaN\b", text)))
                                        shot_routes = (
                                            "home",
                                            "ao-vivo",
                                            "ao-vivo-tv",
                                            "conhecer",
                                            "modelo",
                                            "embed",
                                        )
                                        if browser_name == "webkit" and w in themed_widths and r_name in shot_routes:
                                            shot_app = str(OUT_DIR / f"app-{r_name}-{w}-{theme}.png")
                                            page.screenshot(path=shot_app, full_page=False, animations="disabled")
                                        if (
                                            browser_name == "webkit"
                                            and theme == "dark"
                                            and w in (375, 1280)
                                            and r_name in ("home", "ao-vivo")
                                        ):
                                            perf = page.evaluate(
                                                """() => {
                                                  const nav = performance.getEntriesByType('navigation')[0];
                                                  const p = window.__qaPerf || { lcp: 0, cls: 0 };
                                                  return {
                                                    lcp_ms: p.lcp,
                                                    cls: Math.round(p.cls * 10000) / 10000,
                                                    load_ms: nav ? Math.round(nav.loadEventEnd) : 0,
                                                  };
                                                }"""
                                            )
                                            report["perf"][f"{r_name}-{w}"] = perf
                                        ok = (
                                            ov <= 1
                                            and not r_errs
                                            and not has_0x0_scheduled
                                            and not broken_values
                                            and not page_issues
                                        )
                                        entry = {
                                            "browser": browser_name,
                                            "route": r_name,
                                            "width": w,
                                            "theme": theme,
                                            "overflow": ov,
                                            "errors": r_errs,
                                            "broken_values": broken_values,
                                            "page_issues": page_issues,
                                            "passed": ok,
                                        }
                                        report["app"].append(entry)
                                        if not ok:
                                            report["failures"].append({"suite": "app", **entry})
                                        passed_attempt = True
                                        ctx.close()
                                        break
                                    except Exception as exc:
                                        last_err = str(exc)[:160]
                                        ctx.close()
                                if not passed_attempt:
                                    entry = {
                                        "browser": browser_name,
                                        "route": r_name,
                                        "width": w,
                                        "theme": theme,
                                        "overflow": -1,
                                        "errors": [last_err],
                                        "passed": False,
                                    }
                                    report["app"].append(entry)
                                    report["failures"].append({"suite": "app", **entry})

                    if browser_name == "chromium":
                        # Slow mobile CPU 4x + slow 3G network check on Visual Lab
                        try:
                            ctx = browser.new_context(viewport={"width": 375, "height": 844}, has_touch=True)
                            page = ctx.new_page()
                            cdp = ctx.new_cdp_session(page)
                            cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                            cdp.send(
                                "Network.emulateNetworkConditions",
                                {
                                    "offline": False,
                                    "latency": 200,
                                    "downloadThroughput": 400000,
                                    "uploadThroughput": 100000,
                                },
                            )
                            page.add_init_script(PERF_OBS_JS)
                            page.goto(LAB_PATH.as_uri(), wait_until="load")
                            page.wait_for_timeout(500)
                            report["perf"]["lab-375-throttled-4x"] = page.evaluate(
                                """() => {
                                  const nav = performance.getEntriesByType('navigation')[0];
                                  return {
                                    lcp_ms: window.__qaPerf ? window.__qaPerf.lcp : 0,
                                    cls: window.__qaPerf ? Math.round(window.__qaPerf.cls * 10000) / 10000 : 0,
                                    load_ms: nav ? Math.round(nav.loadEventEnd) : 0,
                                  };
                                }"""
                            )
                            ctx.close()
                        except Exception as exc:
                            report["perf"]["lab-375-throttled-4x"] = {"error": str(exc)[:120]}
                finally:
                    browser.close()
    finally:
        server.shutdown()
        shutil.rmtree(staged_tmp, ignore_errors=True)

    report_path = OUT_DIR / "homologation_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = {
        "lab_total": len(report["lab"]),
        "lab_passed": sum(1 for r in report["lab"] if r["passed"]),
        "app_total": len(report["app"]),
        "app_passed": sum(1 for r in report["app"] if r["passed"]),
        "perf": report["perf"],
        "failures_count": len(report["failures"]),
        "failures_sample": report["failures"][:10],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    res = run_suite()
    sys.exit(1 if res["failures"] else 0)
