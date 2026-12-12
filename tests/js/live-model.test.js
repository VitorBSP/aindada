"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const model = require("../../apps/web/assets/live-model.js");

const close = (actual, expected, tolerance = 1e-9) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} ≉ ${expected}`);

test("default variant is the current linear model", () => assert.equal(model.remainingRates(1, 1, { minute: 30 }).variant, "atual"));
test("current model keeps (95 − m) / 95", () => close(model.remainingRates(1.5, 1, { minute: 30 }).home, 1.5 * 65 / 95));
test("current model uses minute 45 at half-time", () => close(model.linearRemaining(70, "ht"), 50 / 95));

test("H011 C: 0-0 at half-time leaves 55.38% of the goals", () => {
  const rates = model.remainingRates(1.4, 1.1, { minute: 45, status: "ht", redsHome: 0, redsAway: 0 }, "h011c");
  close(rates.home, 1.4 * 0.5538);
  close(rates.away, 1.1 * 0.5538);
});
test("H011 C: home red card gives 0.665x home and 1.515x away", () => {
  const rates = model.remainingRates(1, 1, { minute: 60, redsHome: 1, redsAway: 0 }, "h011c");
  close(rates.home / model.curveRemaining(60), 0.665);
  close(rates.away / model.curveRemaining(60), 1.515);
});
test("H011 C: away red card mirrors the factors", () => {
  const rates = model.remainingRates(1, 1, { minute: 60, redsHome: 0, redsAway: 1 }, "h011c");
  assert.deepEqual([rates.home / model.curveRemaining(60), rates.away / model.curveRemaining(60)].map((x) => x.toFixed(3)), ["1.515", "0.665"]);
});
test("H011 C: one red card each side cancels out", () => assert.deepEqual(model.redMultipliers(1, 1), [1, 1]));
test("H011 C: two against one counts as one man down", () => assert.deepEqual(model.redMultipliers(2, 1), [0.665, 1.515]));
test("H011 C without red cards in the feed falls back to variant A", () => {
  const rates = model.remainingRates(1, 1, { minute: 75 }, "h011c");
  assert.equal(rates.variant, "h011a");
  close(rates.home, 0.239);
});
test("invalid red card values count as zero", () => assert.deepEqual(model.redMultipliers("2", -1), [1, 1]));
test("H011c: curve has one point per minute from 0 to 95", () => assert.deepEqual(model.CURVE.map(([minute]) => minute), [...Array(96).keys()]));
test("H011c: curve keeps the H011 checkpoints", () => {
  for (const [minute, share] of [[15, 0.8735], [30, 0.7417], [45, 0.5538], [60, 0.3978], [75, 0.239]]) close(model.curveRemaining(minute), share);
});
test("H011c: curve never increases", () => assert.ok(model.CURVE.every(([, share], index) => index === 0 || share <= model.CURVE[index - 1][1])));
test("H011c: curve interpolates between minutes", () => close(model.curveRemaining(52.5), (0.4884 + 0.4769) / 2));
test("H011c: stoppage time shown as 90 keeps some goals left", () => close(model.curveRemaining(90), 0.0763));
test("final probability sums to one", () => close(model.outcomeProbabilities(1.2, 0.8, 1, 1).reduce((a, b) => a + b, 0), 1));
test("final whistle keeps the scoreline", () => assert.deepEqual(model.outcomeProbabilities(0, 0, 2, 1), [1, 0, 0]));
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
test("league page with the flag applies curve and red card", () => close(leagueDistribution("h011c", htStart), 1.4 * 0.5538 * 0.665, 1e-6));
test("league page row without red cards is backward compatible", () => {
  const { homeReds, awayReds, ...old } = htStart;
  close(leagueDistribution("h011c", old), 1.4 * 0.5538, 1e-6);
});
