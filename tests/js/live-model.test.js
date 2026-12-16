"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const model = require("../../apps/web/assets/live-model.js");

const close = (actual, expected, tolerance = 1e-9) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} ≉ ${expected}`);

test("default variant is h011c", () => assert.equal(model.variantFromFlag(), "h011c"));
test("default without red cards nor added minute is exactly variant A (curve only)", () => {
  const rates = model.remainingRates(1.5, 1, { minute: 30 });
  assert.deepEqual([rates.variant, rates.home, rates.away], ["h011a", 1.5 * model.curveRemaining(30), model.curveRemaining(30)]);
});
test("rollback flag atual keeps (95 − m) / 95", () => close(model.remainingRates(1.5, 1, { minute: 30 }, "atual").home, 1.5 * 65 / 95));
test("rollback flag atual is read from the global flag", () => {
  globalThis.AINDA_DA_LIVE_MODEL = "atual";
  const rates = model.remainingRates(1.5, 1, { minute: 30, redsHome: 1, redsAway: 0, added: 3 });
  delete globalThis.AINDA_DA_LIVE_MODEL;
  assert.deepEqual([rates.variant, rates.home], ["atual", 1.5 * 65 / 95]);
});
test("unknown flag falls back to h011c", () => {
  globalThis.AINDA_DA_LIVE_MODEL = "h011b";
  const variant = model.variantFromFlag();
  delete globalThis.AINDA_DA_LIVE_MODEL;
  assert.equal(variant, "h011c");
});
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
test("league page without the flag applies curve and red card", () => close(leagueDistribution(undefined, htStart), 1.4 * 0.5538 * 0.665, 1e-6));
test("league page with the rollback flag keeps the linear model", () => close(leagueDistribution("atual", htStart), 1.4 * 50 / 95, 1e-6));
test("league page with the flag applies curve and red card", () => close(leagueDistribution("h011c", htStart), 1.4 * 0.5538 * 0.665, 1e-6));
test("league page row without red cards is backward compatible", () => {
  const { homeReds, awayReds, ...old } = htStart;
  close(leagueDistribution("h011c", old), 1.4 * 0.5538, 1e-6);
});

/* H011d, D2: fração restante no acréscimo (45+k e 90+k) só com a flag h011c e o k conhecido (migração 0012). */
test("H011d: stoppage tables have k = 0…15", () => assert.deepEqual([model.STOPPAGE_FIRST_HALF.length, model.STOPPAGE_SECOND_HALF.length], [16, 16]));
test("H011d: 90+3 uses the second-half table", () => close(model.remainingRates(1, 1, { minute: 90, added: 3 }, "h011c").home, 0.0432));
test("H011d: 45+2 uses the first-half table", () => close(model.remainingRates(1, 1, { minute: 45, status: "live", added: 2 }, "h011c").home, 0.5762));
test("H011d: half-time ignores the stoppage minute", () => close(model.remainingRates(1, 1, { minute: 45, status: "ht", added: 4 }, "h011c").home, 0.5538));
test("H011d: minute outside 45/90 keeps the curve", () => close(model.remainingRates(1, 1, { minute: 60, added: 0 }, "h011c").home, model.curveRemaining(60)));
test("H011d: stoppage beyond 15 uses k = 15", () => close(model.stoppageRemaining(90, "live", 23), model.STOPPAGE_SECOND_HALF[15]));
test("H011d: without k the stoppage keeps the h011c curve", () => close(model.remainingRates(1, 1, { minute: 90 }, "h011c").home, 0.0763));
test("H011d: rollback model ignores the stoppage minute", () => close(model.remainingRates(1, 1, { minute: 90, added: 3 }, "atual").home, 5 / 95));
test("H011d: default model uses the stoppage minute", () => close(model.remainingRates(1, 1, { minute: 90, added: 3 }).home, 0.0432));

/* clockMinute/clockAdded nas duas páginas: sem k (ou sem a flag), o relógio de hoje; com k, o minuto fica e o k anda. */
const UPDATED = "2026-12-14T20:00:00Z";
const THREE_MINUTES_LATER = Date.parse(UPDATED) + 3 * 60000;
function pageClock(file, exported, flag, row, now = THREE_MINUTES_LATER) {
  delete require.cache[require.resolve(file)];
  globalThis.AINDA_DA_LIVE_MODEL = flag;
  globalThis.AIndaDaLiveModel = model;
  require(file);
  const page = globalThis[exported];
  const result = [page.clockMinute(row, now), page.clockAdded(row, now)];
  delete globalThis.AINDA_DA_LIVE_MODEL;
  return result;
}
for (const [file, exported] of [["../../apps/web/assets/league-live.js", "AIndaDaLeagueLive"], ["../../apps/web/assets/live-round.js", "LiveRound"]]) {
  const name = exported === "LiveRound" ? "round page" : "league page";
  test(`H011d ${name}: row without added_minute keeps today's clock`, () => {
    const row = { minute: 90, updated_at: UPDATED };
    assert.deepEqual(pageClock(file, exported, "h011c", row), [pageClock(file, exported, undefined, row)[0], null]);
  });
  test(`H011d ${name}: today's clock drifts to 93`, () => assert.deepEqual(pageClock(file, exported, "h011c", { minute: 90, updated_at: UPDATED }), [93, null]));
  test(`H011d ${name}: with the rollback flag added_minute is ignored`, () => assert.deepEqual(pageClock(file, exported, "atual", { minute: 90, added_minute: 2, updated_at: UPDATED }), [93, null]));
  test(`H011d ${name}: without a flag the stoppage clock advances k`, () => assert.deepEqual(pageClock(file, exported, undefined, { minute: 90, added_minute: 2, updated_at: UPDATED }), [90, 5]));
  test(`H011d ${name}: with the flag the stoppage clock advances k`, () => assert.deepEqual(pageClock(file, exported, "h011c", { minute: 90, added_minute: 2, updated_at: UPDATED }), [90, 5]));
  test(`H011d ${name}: stoppage clock stops at 15`, () => assert.deepEqual(pageClock(file, exported, "h011c", { minute: 45, added_minute: 14, updated_at: UPDATED }), [45, 15]));
  test(`H011d ${name}: added_minute outside 45/90 keeps today's clock`, () => assert.deepEqual(pageClock(file, exported, "h011c", { minute: 67, added_minute: 0, updated_at: UPDATED }), [70, null]));
}
