"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

const defaultWidths = [320, 360, 375, 390, 412, 430, 768, 1024, 1080, 1280, 1440, 1920];
const widths = process.env.VISUAL_LAB_WIDTHS
  ? process.env.VISUAL_LAB_WIDTHS.split(",").map(Number).filter(Boolean)
  : defaultWidths;
const themes = ["dark", "light"];
const output = path.resolve(process.argv[2] || "qa-visual-lab");
const fixture = require("../fixtures/visual_lab_synthetic.json");
const records = [];
let current = "";

async function check(label, verify) {
  try {
    assert.ok(await verify(), label);
    records.push({ case: current, check: label, passed: true });
  } catch (error) {
    records.push({ case: current, check: label, passed: false, error: String(error) });
  }
}

async function touchDrag(page, locator) {
  await locator.scrollIntoViewIfNeeded();
  const bounds = await locator.boundingBox();
  const client = await page.context().newCDPSession(page);
  const y = Math.round(bounds.y + bounds.height * .45);
  const x = Math.round(bounds.x + bounds.width * .12);
  const end = Math.round(bounds.x + bounds.width * .87);
  await client.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
  for (let step = 1; step <= 8; step++) {
    await client.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: Math.round(x + (end - x) * step / 8), y }] });
  }
  await client.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await client.detach();
}

async function inspectLayout(page) {
  return page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    controls: [...document.querySelectorAll(".vl-btn, #club-select, #metric-select, #scenario-choice, #round-range, .vl-match, summary")].filter(node => node.getClientRects().length && !node.closest("[hidden]")).map(node => ({ name: node.id || node.textContent.trim().slice(0, 50), height: node.getBoundingClientRect().height })),
    fontLoaded: document.fonts.check('800 20px "Inter Tight"'),
    chartFont: parseFloat(getComputedStyle(document.querySelector("#history-chart text")).fontSize),
  }));
}

async function capture(page, file) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(output, file + ".png"), fullPage: true, animations: "disabled" });
}

async function labCase(browser, width, theme) {
  current = `lab-${width}-${theme}`;
  const mobile = width <= 768;
  const context = await browser.newContext({ viewport: { width, height: mobile ? 844 : 900 }, deviceScaleFactor: 1, isMobile: mobile, hasTouch: mobile, reducedMotion: "reduce" });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await page.route(/^https?:\/\//, route => route.abort());
  try {
    await page.goto(pathToFileURL(path.resolve("previews/visual-evolution/index.html")).href);
    await page.locator("#demo").waitFor({ state: "visible" });
    await page.evaluate(() => document.fonts.ready);
    if (theme === "light") await page.locator("#landing-theme").click();
    await page.locator("#variant-a").click();
    const layout = await inspectLayout(page);
    await check("no horizontal document overflow in A", () => layout.overflow <= 1);
    await check("primary touch targets at least 44px", () => layout.controls.every(control => control.height >= 43.9));
    await check("local brand font available", () => layout.fontLoaded);
    await check("chart labels at least 11 CSS px", () => layout.chartFont >= 11);
    await check("selected theme applied", async () => await page.locator("html").getAttribute("data-theme") === theme);
    const chart = page.locator("#history-chart");
    await chart.focus();
    await chart.press("Home");
    await check("keyboard selects first round", async () => await chart.getAttribute("aria-valuenow") === "0");
    await chart.press("End");
    await check("keyboard selects last round", async () => await chart.getAttribute("aria-valuenow") === String(fixture.rounds.length - 1));
    await check("accessible slider exposes selected round", async () => (await chart.getAttribute("aria-valuetext")).includes("Rodada " + fixture.rounds.at(-1).round_number));
    if (mobile) {
      await chart.scrollIntoViewIfNeeded();
      const bounds = await chart.boundingBox();
      await page.touchscreen.tap(bounds.x + 12, bounds.y + bounds.height * .5);
      await check("touch selects a different round", async () => Number(await chart.getAttribute("aria-valuenow")) < fixture.rounds.length - 1);
      const firstIndex = Number(await chart.getAttribute("aria-valuenow"));
      await touchDrag(page, chart);
      await check("horizontal touch drag changes selected round", async () => Number(await chart.getAttribute("aria-valuenow")) > firstIndex);
    }
    await page.locator("#history-content details summary").click();
    for (const team of fixture.teams.slice(1)) await page.locator(`[data-club="${team.club_id}"]`).check();
    await check("comparison retains four selected clubs", async () => await page.locator("#chart-values [data-series]").count() === 4);
    await check("comparison stays within viewport", async () => (await inspectLayout(page)).overflow <= 1);
    await page.locator("#metric-select").selectOption("top4");
    await chart.focus();
    await chart.press("Home");
    for (let i = 0; i < 2; i++) await chart.press("ArrowRight");
    const nullClub = fixture.teams.find(team => fixture.rounds[2].teams[team.club_id]?.top4 === null);
    if (nullClub) await check("missing probability remains unavailable", async () => await page.locator(`[data-series="${nullClub.club_id}"] [data-metric-visible]`).innerText() === "–");
    await check("chart has no invalid numeric geometry", async () => !/NaN|Infinity/.test(await chart.innerHTML()));
    await page.locator("#metric-select").selectOption("title");
    await chart.focus();
    await chart.press("End");
    await page.locator("#match-open").click();
    await check("match detail dialog opens", async () => await page.locator("#match-dialog").evaluate(node => node.open));
    await check("sheet fits viewport", async () => (await page.locator("#match-dialog").boundingBox()).height <= 844);
    if (mobile) await page.locator("#match-close").tap();
    else await page.keyboard.press("Escape");
    await check("match detail closes", async () => !await page.locator("#match-dialog").evaluate(node => node.open));
    await check("focus returns to trigger", async () => await page.locator("#match-open").evaluate(node => node === document.activeElement));
    await page.locator("#scenario-choice").selectOption("A");
    await page.locator("#scenario-run").click();
    const result = await page.locator("#scenario-number [data-metric-final]").textContent();
    const graph = await chart.innerHTML();
    const expected = fixture.scenarios[fixture.teams[0].club_id].A.title;
    const format = value => (value * 100).toFixed(1).replace(".", ",") + "%";
    await check("scenario shows true fixture result", () => result === format(expected));
    // Capture A and B in identical state (same club, metric, round, 4-club comparison, scenario A, reducedMotion).
    await page.locator("#variant-a").click();
    const stateA = await page.evaluate(() => ({
      club: document.querySelector("#club-select").value,
      metric: document.querySelector("#metric-select").value,
      round: document.querySelector("#history-chart").getAttribute("aria-valuenow"),
      scenario: document.querySelector("#scenario-number [data-metric-final]").textContent,
    }));
    await capture(page, current + "-A");
    await page.locator("#variant-b").click();
    await check("B activates exactly four effects", async () => await page.locator("[data-effect]:checked").count() === 4);
    await check("scenario invariant between A and B", async () => await page.locator("#scenario-number [data-metric-final]").textContent() === result);
    await check("graph invariant between A and B", async () => await chart.innerHTML() === graph);
    await check("reduced motion removes animation", async () => await page.locator("#demo").evaluate(node => getComputedStyle(node).animationName === "none"));
    await check("no horizontal document overflow in B", async () => (await inspectLayout(page)).overflow <= 1);
    const stateB = await page.evaluate(() => ({
      club: document.querySelector("#club-select").value,
      metric: document.querySelector("#metric-select").value,
      round: document.querySelector("#history-chart").getAttribute("aria-valuenow"),
      scenario: document.querySelector("#scenario-number [data-metric-final]").textContent,
    }));
    await check("A/B captures share identical state", () => JSON.stringify(stateA) === JSON.stringify(stateB));
    await capture(page, current + "-B");
    await page.locator("#variant-a").click();
    await page.locator('[data-effect="ticket"]').check();
    await check("individual flag activates only its own effect", async () => await page.locator("[data-effect]:checked").count() === 1);
    await check("no JavaScript exceptions", () => errors.length === 0);
  } catch (error) {
    records.push({ case: current, check: "case completion", passed: false, error: String(error) });
    await page.screenshot({ path: path.join(output, current + "-failure.png"), fullPage: true }).catch(() => {});
  } finally {
    await context.close();
  }
}

async function main() {
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  try {
    for (const width of widths) for (const theme of themes) await labCase(browser, width, theme);
  } finally {
    await browser.close();
    await fs.writeFile(path.join(output, "report.json"), JSON.stringify(records, null, 2));
  }
  const failures = records.filter(item => !item.passed);
  console.log(JSON.stringify({ passed: records.length - failures.length, failed: failures.length, failures }, null, 2));
  process.exitCode = failures.length ? 1 : 0;
}

main().catch(error => { console.error(error); process.exitCode = 1; });
