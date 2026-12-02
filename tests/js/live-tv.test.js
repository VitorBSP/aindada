"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
require("../../apps/web/assets/live-tv.js");

const tv = globalThis.AIndaDaLiveTV;
const rows = Array.from({ length: 20 }, (_, index) => ({ club_id: `club-${index + 1}`, position: index + 1 }));
const title = { key: "title", first: 1, last: 1, kind: "title" };
const relegation = { key: "relegation", first: 18, last: 20, kind: "down" };
const permanence = { key: "permanence", first: 18, last: 20, kind: "up" };
const scheduled = { state: "scheduled", match: {}, homeGoals: null, awayGoals: null };
const live = { state: "live", match: {}, homeGoals: 1, awayGoals: 0, minute: 32 };
const current = { clubs: new Map([["club-1", { relegation: .2 }], ["club-2", { relegation: .6 }]]) };
const baseline = { clubs: new Map([["club-1", { relegation: .5 }], ["club-2", { relegation: .4 }]]) };

test("second-screen link preserves encoded club and dispute", () => assert.deepEqual(tv.parseHash(tv.tvHash("São Paulo", "permanence")), { club: "São Paulo", metric: "permanence" }));
test("ordinary live route does not open the TV automatically", () => assert.equal(tv.parseHash("#/ao-vivo"), null));
test("invalid hash encoding falls back safely", () => assert.deepEqual(tv.parseHash("#/ao-vivo/tv?clube=%&disputa=title"), { club: "", metric: "title" }));
test("rejects unsupported routes", () => assert.equal(tv.parseHash("#/ao-vivo/tv/other"), null));
test("preserves probability ranges instead of averaging scenarios", () => assert.deepEqual(tv.safeRange({ min: .2, max: .6 }), { min: .2, max: .6 }));
test("does not create a scalar change for a range", () => assert.equal(tv.scalarDelta({ min: .2, max: .6 }, { min: .1, max: .3 }), null));
test("rejects invalid probabilities", () => assert.equal(tv.safeRange({ min: .7, max: .1 }), null));
test("selects the bottom of the table for relegation", () => assert.equal(tv.standingsSlice(rows, relegation, "club-18").at(-1).position, 20));
test("uses competition-defined relegation boundaries for permanence", () => assert.equal(tv.standingsSlice(rows, permanence, "club-18")[0].position, 13));
test("includes the selected club outside the zone", () => assert.equal(tv.standingsSlice(rows, title, "club-20").some((row) => row.club_id === "club-20"), true));
test("does not mutate the source standings", () => assert.equal(rows[7].club_id, "club-8"));
test("does not invent a pre-match 0-0", () => assert.equal(tv.matchPresentation(scheduled).score, "–"));
test("keeps the observed live score", () => assert.equal(tv.matchPresentation(live).score, "1 × 0"));
test("marks stale scores as warnings", () => assert.equal(tv.matchPresentation({ ...live, stale: true }).tone, "warning"));
test("distinguishes provisional results from official results", () => assert.equal(tv.matchPresentation({ ...live, state: "finished" }).label, "Fim · provisório"));
test("keeps official finished matches distinct", () => assert.equal(tv.matchPresentation({ ...live, state: "finished", official: true }).label, "Encerrado"));
test("treats decreasing relegation probability as favorable", () => assert.equal(tv.movements(rows, relegation, current, baseline, (club, key) => club?.[key])[0].favorable, true));
test("falls back to a supported competition metric", () => assert.equal(tv.chooseMetric([title, permanence], "unknown").key, "permanence"));
