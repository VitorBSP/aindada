"""Automated Chromium + WebKit homologation runner for AInda dá? (synthetic fixtures only)."""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "apps" / "web"
LAB_PATH = ROOT / "previews" / "visual-evolution" / "index.html"
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "visual_lab_synthetic.json"
OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/qa-homologation")

ALL_WIDTHS = [320, 360, 375, 390, 412, 430, 768, 1024, 1080, 1280, 1440, 1920]
THEMES = ["dark", "light"]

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


def build_synthetic_api(fixture: dict[str, Any]) -> dict[str, Any]:
    teams_src = fixture["teams"]
    n_teams = len(teams_src)
    teams = []
    standings = []
    for idx, t in enumerate(teams_src, start=1):
        cid = t["club_id"]
        other_prob = 0.75 / max(1, n_teams - 1)
        pos_probs = [0.25 if p == idx else other_prob for p in range(1, n_teams + 1)]
        teams.append(
            {
                "club_id": cid,
                "name": t["name"],
                "short_name": t["short_name"],
                "points": 65 - idx * 3,
                "played": 37,
                "wins": 19 - idx,
                "draws": 8,
                "losses": 10 + idx,
                "goals_for": 55 - idx * 2,
                "goals_against": 32 + idx,
                "goal_difference": 23 - idx * 3,
                "position": idx,
                "expected_points": 67.5 - idx * 3,
                "expected_points_p05": 65.0 - idx * 3,
                "expected_points_p95": 68.0 - idx * 3,
                "expected_position": float(idx),
                "title_probability": max(0.01, 0.55 - idx * 0.12),
                "top4_probability": max(0.05, 0.92 - idx * 0.15),
                "relegation_probability": min(0.9, 0.01 + (idx - 1) * 0.04),
                "libertadores_groups_probability": max(0.05, 0.85 - idx * 0.15),
                "libertadores_total_probability": max(0.08, 0.9 - idx * 0.14),
                "sudamericana_probability": 0.15,
                "libertadores_groups": {
                    "min": max(0.02, 0.8 - idx * 0.15),
                    "max": max(0.06, 0.88 - idx * 0.15),
                    "by_scenario": {"s1": max(0.05, 0.85 - idx * 0.15)},
                },
                "libertadores_total": {
                    "min": max(0.05, 0.85 - idx * 0.14),
                    "max": max(0.1, 0.93 - idx * 0.14),
                    "by_scenario": {"s1": max(0.08, 0.9 - idx * 0.14)},
                },
                "sudamericana": {"min": 0.1, "max": 0.2, "by_scenario": {"s1": 0.15}},
                "libertadores_groups_range": [max(0.02, 0.8 - idx * 0.15), max(0.06, 0.88 - idx * 0.15)],
                "libertadores_total_range": [max(0.05, 0.85 - idx * 0.14), max(0.1, 0.93 - idx * 0.14)],
                "sudamericana_range": [0.1, 0.2],
                "position_probabilities": pos_probs,
                "elo": 1620 - idx * 20,
                "attack": 0.25 - idx * 0.04,
                "defense": -0.15 + idx * 0.03,
            }
        )
        standings.append(
            {
                "position": idx,
                "club_id": cid,
                "name": t["name"],
                "short_name": t["short_name"],
                "points": 65 - idx * 3,
                "played": 37,
                "wins": 19 - idx,
                "draws": 8,
                "losses": 10 + idx,
                "goals_for": 55 - idx * 2,
                "goals_against": 32 + idx,
                "goal_difference": 23 - idx * 3,
            }
        )
    mat = [[0.0] * 11 for _ in range(11)]
    mat[1][0], mat[2][1], mat[1][1], mat[0][1], mat[0][0] = 0.28, 0.18, 0.22, 0.17, 0.15
    matches = [
        {
            "match_id": f"2099-{teams_src[0]['club_id']}-{teams_src[1]['club_id']}",
            "round": 38,
            "match_date": "2099-12-02",
            "kickoff_utc": "2099-12-03T00:30:00Z",
            "home_id": teams_src[0]["club_id"],
            "away_id": teams_src[1]["club_id"],
            "home_name": teams_src[0]["name"],
            "away_name": teams_src[1]["name"],
            "status": "scheduled",
            "home_goals": None,
            "away_goals": None,
            "p_home": 0.46,
            "p_draw": 0.37,
            "p_away": 0.17,
            "expected_home_goals": 1.45,
            "expected_away_goals": 0.95,
            "top_scores": [{"home": 1, "away": 0, "probability": 0.28}],
            "score_probabilities": mat,
        },
        {
            "match_id": f"2099-{teams_src[2]['club_id']}-{teams_src[3]['club_id']}",
            "round": 38,
            "match_date": "2099-12-02",
            "kickoff_utc": "2099-12-03T00:30:00Z",
            "home_id": teams_src[2]["club_id"],
            "away_id": teams_src[3]["club_id"],
            "home_name": teams_src[2]["name"],
            "away_name": teams_src[3]["name"],
            "status": "scheduled",
            "home_goals": None,
            "away_goals": None,
            "p_home": 0.46,
            "p_draw": 0.37,
            "p_away": 0.17,
            "expected_home_goals": 1.35,
            "expected_away_goals": 1.05,
            "top_scores": [{"home": 1, "away": 1, "probability": 0.22}],
            "score_probabilities": mat,
        },
    ]
    scenario = {
        "id": "s1",
        "label": "Cenário sintético 1",
        "cup_champion": teams_src[0]["club_id"],
        "cup_runner_up": teams_src[1]["club_id"],
        "libertadores_champion": "foreign:Outro",
        "sudamericana_champion": "foreign:Outro2",
    }
    predictions = {
        "schema_version": "1.3",
        "season": 2099,
        "reference_date": "2099-12-02",
        "generated_at": "2099-12-02T12:00:00+00:00",
        "n_simulations": 20000,
        "seed": 2026,
        "observed_matches": 370,
        "remaining_matches": 2,
        "is_synthetic": True,
        "model": {"model_version": "cmp-elo-ad-0.3.0"},
        "data": {"version": "synthetic-homologation-v1", "retrieved_at": "2099-12-02T11:55:00+00:00"},
        "scenarios": [scenario],
        "standings": standings,
        "teams": teams,
        "matches": matches,
    }
    views = []
    for r in fixture["rounds"]:
        rnum = r["round_number"]
        r_teams = []
        for idx, t in enumerate(teams_src, start=1):
            cid = t["club_id"]
            vals = r["teams"].get(cid, {})
            r_teams.append(
                {
                    "club_id": cid,
                    "position": idx,
                    "points": 50 + rnum - idx,
                    "expected_points": 55.0 + rnum - idx,
                    "expected_position": float(idx),
                    "title": vals.get("title"),
                    "top4": vals.get("top4"),
                    "relegation": vals.get("relegation"),
                }
            )
        views.append(
            {
                "round": rnum,
                "round_number": rnum,
                "reference_date": r.get("reference_date") or f"2099-11-{min(28, max(1, rnum - 10)):02d}",
                "label": f"Rodada {rnum}",
                "model_version": "cmp-elo-ad-0.3.0",
                "teams": r_teams,
                "matches": [],
            }
        )
    rounds_doc = {
        "season": 2099,
        "model_version": "cmp-elo-ad-0.3.0",
        "data_version": "synthetic-homologation-v1",
        "generated_at": "2099-12-02T12:00:00+00:00",
        "rounds": views,
        "views": views,
    }
    seasons_doc = {"seasons": [{"season": 2099, "latest_reference_date": "2099-12-02", "snapshots": 1}]}
    return {
        "seasons": seasons_doc,
        "predictions": predictions,
        "rounds": rounds_doc,
        "insights": {"season": 2099, "reference_date": "2099-12-02", "insights": []},
        "metrics": {"model_version": "cmp-elo-ad-0.3.0", "seasons": [2099], "metrics": {}},
    }


def stage_synthetic_site(api_data: dict[str, Any]) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="aindada_homolog_"))
    web = tmp / "web"
    shutil.copytree(WEB_DIR, web, dirs_exist_ok=True)
    webm = web / "assets" / "media" / "duck-simulador-loading.webm"
    if webm.exists():
        webm.unlink()
    api_dir = web / "data" / "api"
    for season_str in ("2099", "2026"):
        sdir = api_dir / "seasons" / season_str
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "predictions.json").write_text(json.dumps(api_data["predictions"]), encoding="utf-8")
        (sdir / "rounds.json").write_text(json.dumps(api_data["rounds"]), encoding="utf-8")
        (sdir / "insights.json").write_text(json.dumps(api_data["insights"]), encoding="utf-8")
    (api_dir / "seasons.json").write_text(json.dumps(api_data["seasons"]), encoding="utf-8")
    (api_dir / "models").mkdir(parents=True, exist_ok=True)
    (api_dir / "models" / "metrics.json").write_text(json.dumps(api_data["metrics"]), encoding="utf-8")
    return tmp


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
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    api_data = build_synthetic_api(fixture)
    staged_tmp = stage_synthetic_site(api_data)
    server, port = start_server(staged_tmp / "web")
    base_url = f"http://127.0.0.1:{port}"
    report: dict[str, Any] = {"lab": [], "app": [], "perf": {}, "failures": []}

    m0_id = api_data["predictions"]["matches"][0]["match_id"]
    m1_id = api_data["predictions"]["matches"][1]["match_id"]
    live_rows = [
        {
            "season": 2099,
            "round": 38,
            "match_id": m0_id,
            "home_goals": 1,
            "away_goals": 0,
            "minute": 34,
            "status": "live",
            "updated_at": "2099-12-03T01:04:00+00:00",
        },
        {
            "season": 2099,
            "round": 38,
            "match_id": m1_id,
            "home_goals": None,
            "away_goals": None,
            "minute": None,
            "status": "scheduled",
            "updated_at": "2099-12-03T01:04:00+00:00",
        },
    ]
    history_rows = [
        {
            "id": 1,
            "competition": "serie-a",
            "season": 2099,
            "round": 38,
            "observation_kind": "change",
            "source": "football-data",
            "source_updated_at": None,
            "observed_at": "2099-12-03T01:04:00+00:00",
            "ingested_at": "2099-12-03T01:04:01+00:00",
            "data_version": "synthetic-homologation-v1",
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

    t0 = fixture["teams"][0]["club_id"]
    t1 = fixture["teams"][1]["club_id"]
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
    ]

    try:
        with sync_playwright() as p:
            for browser_name in ("chromium", "webkit"):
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
                        else [375, 1280]
                    )
                    for w in app_widths:
                        theme_list = ["dark", "light"] if w in (375, 1280) else ["dark"]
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
                                    theme_js = f"window.localStorage.setItem('ainda-da:theme', {json.dumps(theme)});"
                                    page.add_init_script(f"{PERF_OBS_JS}\n{theme_js}{sim_cfg}")
                                    r_errs: list[str] = []
                                    page.on("pageerror", lambda e, bucket=r_errs: bucket.append(str(e)))
                                    try:
                                        page.goto(base_url + r_path, wait_until="load", timeout=15000)
                                        page.wait_for_timeout(450)
                                        ov = page.evaluate(
                                            "() => document.documentElement.scrollWidth - window.innerWidth"
                                        )
                                        has_0x0_scheduled = False
                                        if r_name == "ao-vivo":
                                            text = page.locator("main").inner_text()
                                            has_0x0_scheduled = "0 × 0" in text and "Agendado" in text
                                        shot_routes = ("home", "ao-vivo", "ao-vivo-tv", "conhecer")
                                        if (
                                            browser_name == "webkit"
                                            and w in (375, 1280)
                                            and theme == "dark"
                                            and r_name in shot_routes
                                        ):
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
                                        ok = ov <= 1 and not r_errs and not has_0x0_scheduled
                                        entry = {
                                            "browser": browser_name,
                                            "route": r_name,
                                            "width": w,
                                            "theme": theme,
                                            "overflow": ov,
                                            "errors": r_errs,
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
