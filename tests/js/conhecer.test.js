"use strict";

/* /conhecer/ (Mockup B). Dados sintéticos (synthetic), só para as funções puras de visual-landing.js. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

require("../../apps/web/assets/visual-landing.js");

const landing = globalThis.AIndaDaLanding;
const html = fs.readFileSync(path.join(__dirname, "../../apps/web/conhecer/index.html"), "utf8");
const script = fs.readFileSync(path.join(__dirname, "../../apps/web/assets/visual-landing.js"), "utf8");
const css = fs.readFileSync(path.join(__dirname, "../../apps/web/assets/visual-landing.css"), "utf8");

const team = (club_id, position, values) => ({ club_id, name: club_id.toUpperCase(), current_position: position, current_points: 70 - position, ...values });
const match = (match_id, round, status, match_date = "2099-11-20") => ({ match_id, round, status, match_date, home_id: "a", away_id: "b" });
const bucket = (n, title) => ({ n, title, top4: title, relegation: 1 - title });

test("formats a positive change in percentage points with sign", () => assert.equal(landing.formatPp(0.034), "+3 p.p."));
test("formats a negative change with the typographic minus", () => assert.equal(landing.formatPp(-0.12), "−12 p.p."));
test("formats a change below half a point as zero", () => assert.equal(landing.formatPp(0.004), "0 p.p."));
test("keeps the app rule for tiny probabilities", () => assert.equal(landing.pct(0.0004), "<0,1%"));
test("keeps the app rule for near certainty", () => assert.equal(landing.pct(0.9995), ">99,9%"));
test("keeps a true zero as zero", () => assert.equal(landing.pct(0), "0%"));

test("picks the most open race of the club", () =>
  assert.equal(landing.openRace({ title: 0.01, top4: 0.45, relegation: 0 }), "top4"));
test("prefers the title race on a tie", () => assert.equal(landing.openRace({ title: 0, top4: 0, relegation: 0 }), "title"));

test("current round is the smallest round with a scheduled match", () => {
  const snapshot = { reference_date: "2099-11-20", matches: [match("x", 30, "finished"), match("y", 31, "scheduled"), match("z", 32, "scheduled")] };
  assert.equal(landing.currentRound(snapshot).number, 31);
});
test("a match far past its date counts as postponed", () => {
  const snapshot = { reference_date: "2099-11-20", matches: [match("y", 20, "scheduled", "2099-10-01"), match("z", 32, "scheduled")] };
  assert.equal(landing.currentRound(snapshot).number, 32);
});
test("a finished season has no current round", () => {
  assert.equal(landing.currentRound({ reference_date: "2099-12-02", matches: [match("x", 38, "finished")] }), null);
});

test("uses the favorite club when it is in the edition", () =>
  assert.equal(landing.defaultClub({ teams: [team("a", 1, {}), team("b", 2, {})] }, "b"), "b"));
test("falls back to the leader", () =>
  assert.equal(landing.defaultClub({ teams: [team("b", 2, {}), team("a", 1, {})] }, "zz"), "a"));

test("impact rows report the three outcomes against the baseline", () => {
  const matches = new Map([["m1", match("m1", 31, "scheduled")]]);
  const track = [{ match_id: "m1", outcomes: { H: bucket(5000, 0.6), D: bucket(5000, 0.5), A: bucket(5000, 0.4) } }];
  const rows = landing.impactRows(track, matches, 0.5, "title");
  assert.deepEqual(rows[0].outcomes.map((item) => landing.formatPp(item.delta)), ["+10 p.p.", "0 p.p.", "−10 p.p."]);
});
test("amplitude is the best minus the worst outcome", () => {
  const matches = new Map([["m1", match("m1", 31, "scheduled")]]);
  const track = [{ match_id: "m1", outcomes: { H: bucket(5000, 0.6), D: bucket(5000, 0.5), A: bucket(5000, 0.45) } }];
  assert.ok(Math.abs(landing.impactRows(track, matches, 0.5, "title")[0].swing - 0.15) < 1e-12);
});
test("skips a match with an undersampled outcome", () => {
  const matches = new Map([["m1", match("m1", 31, "scheduled")]]);
  const track = [{ match_id: "m1", outcomes: { H: bucket(5000, 0.6), D: bucket(10, 0.5), A: bucket(5000, 0.4) } }];
  assert.equal(landing.impactRows(track, matches, 0.5, "title").length, 0);
});
test("skips a match that moves less than one point", () => {
  const matches = new Map([["m1", match("m1", 31, "scheduled")]]);
  const track = [{ match_id: "m1", outcomes: { H: bucket(5000, 0.503), D: bucket(5000, 0.5), A: bucket(5000, 0.498) } }];
  assert.equal(landing.impactRows(track, matches, 0.5, "title").length, 0);
});
test("shows at most two matches, the largest amplitude first", () => {
  const matches = new Map(["m1", "m2", "m3"].map((id) => [id, match(id, 31, "scheduled")]));
  const spread = (high) => ({ H: bucket(5000, high), D: bucket(5000, 0.5), A: bucket(5000, 0.5) });
  const track = [{ match_id: "m1", outcomes: spread(0.55) }, { match_id: "m2", outcomes: spread(0.7) }, { match_id: "m3", outcomes: spread(0.6) }];
  assert.deepEqual(landing.impactRows(track, matches, 0.5, "title").map((row) => row.match.match_id), ["m2", "m3"]);
});
test("no baseline means no impact rows", () => assert.deepEqual(landing.impactRows([], new Map(), null, "title"), []));

test("final summary uses only what the edition settled", () => {
  const summary = landing.finalSummary({ teams: [team("b", 2, { title: 0, top4: 1, relegation: 0 }), team("a", 1, { title: 1, top4: 1, relegation: 0 }), team("z", 20, { title: 0, top4: 0, relegation: 1 })] });
  assert.deepEqual([summary.champion.club_id, summary.top4.map((t) => t.club_id), summary.relegated.map((t) => t.club_id)], ["a", ["a", "b"], ["z"]]);
});
test("final summary has no champion when the title is still open", () =>
  assert.equal(landing.finalSummary({ teams: [team("a", 1, { title: 0.9, top4: 1, relegation: 0 })] }).champion, null));

test("page title asks the approved question", () => assert.match(html, /<h1 id="cx-title">Ainda dá para o seu time\?<\/h1>/));
test("page never uses the rejected wording", () => assert.doesNotMatch(html + script, /Seu time ainda dá/i));
test("page and script never say chance", () => assert.doesNotMatch(html + script + css, /chance/i));
test("old numbered uppercase kickers are gone", () => assert.doesNotMatch(html, /\d{2} · [A-Z]/));
test("footer keeps the mandatory attributions", () => {
  const required = ["Football data provided by the Football-Data.org API", "Adão Duque, Kaggle, versão 18, sob a licença GPL-2.0", "Pedir a retirada", "Probabilidade não é certeza", "0% e 100% são estimativas"];
  assert.ok(required.every((text) => html.includes(text)));
});
test("uses the official signature for both themes", () =>
  assert.ok(html.includes("ainda-da-assinatura-compacta.svg") && html.includes("ainda-da-assinatura-compacta-reversa.svg")));
test("lists the five active competitions", () =>
  assert.ok(["Série A", "Série B", "Premier League", "LaLiga", "Champions"].every((name) => html.includes(`>${name}</a>`))));
test("stylesheet uses no gradients", () => assert.doesNotMatch(css, /gradient\(/i));
test("stylesheet uses tokens instead of raw colors", () => assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i));
test("edition dates use two-digit day and month", () => assert.equal(landing.longDate("2026-12-02"), "02/12/2026"));
