"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const model = require("../../apps/web/assets/live-model.js");

const close = (actual, expected, tolerance = 1e-9) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} ≉ ${expected}`);

test("default variant is the current linear model", () => assert.equal(model.remainingRates(1, 1, { minute: 30 }).variant, "atual"));
test("current model keeps (95 − m) / 95", () => close(model.remainingRates(1.5, 1, { minute: 30 }).home, 1.5 * 65 / 95));
test("current model uses minute 45 at half-time", () => close(model.linearRemaining(70, "ht"), 50 / 95));

test("H011 C: 0-0 at half-time leaves 55.4% of the goals", () => {
  const rates = model.remainingRates(1.4, 1.1, { minute: 45, status: "ht", redsHome: 0, redsAway: 0 }, "h011c");
  close(rates.home, 1.4 * 0.554);
  close(rates.away, 1.1 * 0.554);
});
test("H011 C: home red card gives 0.69x home and 1.56x away", () => {
  const rates = model.remainingRates(1, 1, { minute: 60, redsHome: 1, redsAway: 0 }, "h011c");
  close(rates.home / model.curveRemaining(60), 0.686);
  close(rates.away / model.curveRemaining(60), 1.559);
});
test("H011 C: away red card mirrors the factors", () => {
  const rates = model.remainingRates(1, 1, { minute: 60, redsHome: 0, redsAway: 1 }, "h011c");
  assert.deepEqual([rates.home / model.curveRemaining(60), rates.away / model.curveRemaining(60)].map((x) => x.toFixed(3)), ["1.559", "0.686"]);
});
test("H011 C: one red card each side cancels out", () => assert.deepEqual(model.redMultipliers(1, 1), [1, 1]));
test("H011 C: two against one counts as one man down", () => assert.deepEqual(model.redMultipliers(2, 1), [0.686, 1.559]));
test("H011 C without red cards in the feed falls back to variant A", () => {
  const rates = model.remainingRates(1, 1, { minute: 75 }, "h011c");
  assert.equal(rates.variant, "h011a");
  close(rates.home, 0.239);
});
test("invalid red card values count as zero", () => assert.deepEqual(model.redMultipliers("2", -1), [1, 1]));
test("curve hits every published checkpoint", () => {
  for (const [minute, share] of [[15, 0.873], [30, 0.742], [45, 0.554], [60, 0.398], [75, 0.239]]) close(model.curveRemaining(minute), share);
});
test("curve interpolates between checkpoints", () => close(model.curveRemaining(52.5), (0.554 + 0.398) / 2));
test("curve never goes below the floor at the end", () => close(model.curveRemaining(120), 0.01));

/* league-live.js usa o módulo: com a flag desligada, a conta é a de antes; ligada, aplica a Variante C. */
function leagueDistribution(flag, start) {
  delete require.cache[require.resolve("../../apps/web/assets/league-live.js")];
  globalThis.AINDA_DA_LIVE_MODEL = flag;
  globalThis.AIndaDaLiveModel = model;
  require("../../apps/web/assets/league-live.js");
  const match = { expected_home_goals: 1.4, expected_away_goals: 1.1 };
  const dist = globalThis.AIndaDaLeagueLive.distribution(match, start);
  let previous = 0, home = 0;
  dist.cells.forEach(([cumulative, homeGoals]) => { home += homeGoals * (cumulative - previous); previous = cumulative; });
  delete globalThis.AINDA_DA_LIVE_MODEL;
  return home / dist.total;
}
const htStart = { status: "ht", minute: 45, homeGoals: 0, awayGoals: 0, homeReds: 1, awayReds: 0 };
test("league page without the flag keeps the linear model", () => close(leagueDistribution(undefined, htStart), 1.4 * 50 / 95, 1e-6));
test("league page with the flag applies curve and red card", () => close(leagueDistribution("h011c", htStart), 1.4 * 0.554 * 0.686, 1e-6));
test("league page row without red cards is backward compatible", () => {
  const { homeReds, awayReds, ...old } = htStart;
  close(leagueDistribution("h011c", old), 1.4 * 0.554, 1e-6);
});
