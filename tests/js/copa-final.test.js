"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const copa = require("../../apps/web/copa-do-brasil/final.js");

const close = (actual, expected, tolerance = 1e-3) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} ≉ ${expected}`);

test("minute 0 matches the official pre-match title within 0.1 p.p.", () => {
  close(copa.titleFrom(copa.outcome90(0, 0, 0)).palmeiras, copa.MODEL.pre.titlePalmeiras);
});
test("90-minute outcomes sum to one", () => {
  const result = copa.outcome90(1, 1, 37);
  close(result.palmeiras + result.draw + result.gremio, 1, 1e-9);
});
test("draw at minute 95 sends the title to penalties 50/50", () => {
  assert.deepEqual(copa.titleFrom(copa.outcome90(1, 1, 95)), { palmeiras: 0.5, gremio: 0.5 });
});
test("lead at minute 95 is decided", () => assert.equal(copa.outcome90(2, 1, 95).palmeiras, 1));
test("minutes beyond 95 count as no time left", () => assert.equal(copa.remainingFraction(120), 0));
test("remaining goals scale with remaining time", () => close(copa.remainingFraction(47.5), 0.5, 1e-9));
test("late Grêmio lead favours Grêmio", () => assert.ok(copa.probabilities({ phase: "live", palmeiras: 0, gremio: 1, minute: 85 }).title.gremio > 0.8));
test("pre-match uses the official model numbers", () => assert.equal(copa.probabilities({ phase: "pre" }).title.palmeiras, 0.706));
test("penalties are 50/50", () => assert.equal(copa.probabilities({ phase: "penalties", palmeiras: 1, gremio: 1 }).title.gremio, 0.5));
test("finished match follows the winner", () => assert.equal(copa.probabilities({ phase: "final", winner: "gremio" }).title.palmeiras, 0));
test("half-time uses minute 45", () => {
  const ht = copa.probabilities({ phase: "ht", palmeiras: 0, gremio: 0 }).title.palmeiras;
  close(ht, copa.titleFrom(copa.outcome90(0, 0, 45)).palmeiras, 1e-12);
});

const espn = (state, name, scores, clock = "34'", winners = [false, false]) => ({
  events: [{ id: "401913106", date: "2026-12-06T19:00Z", competitions: [{
    status: { displayClock: clock, type: { state, name, completed: state === "post" } },
    competitors: [
      { homeAway: "home", score: scores[0], winner: winners[0], team: { displayName: "Grêmio" } },
      { homeAway: "away", score: scores[1], winner: winners[1], team: { displayName: "Palmeiras" } },
    ],
  }] }],
});

test("ESPN pre-match never becomes a 0-0", () => assert.equal(copa.fromEspn(espn("pre", "STATUS_SCHEDULED", ["0", "0"]), "401913106").palmeiras, undefined));
test("ESPN sides follow club names, not home/away", () => {
  const state = copa.fromEspn(espn("in", "STATUS_IN_PROGRESS", ["1", "2"], "61'"), "401913106");
  assert.deepEqual([state.palmeiras, state.gremio, state.minute], [2, 1, 61]);
});
test("ESPN stoppage time clock keeps the base minute", () => assert.equal(copa.fromEspn(espn("in", "STATUS_IN_PROGRESS", ["0", "0"], "45'+2'"), "401913106").minute, 45));
test("ESPN half-time", () => assert.equal(copa.fromEspn(espn("in", "STATUS_HALFTIME", ["0", "0"]), "401913106").phase, "ht"));
test("ESPN final after penalties uses the winner flag", () => {
  const state = copa.fromEspn(espn("post", "STATUS_FINAL_PEN", ["1", "1"], "90'", [true, false]), "401913106");
  assert.deepEqual([state.phase, state.winner], ["final", "gremio"]);
});
test("unknown event returns null", () => assert.equal(copa.fromEspn(espn("in", "STATUS_IN_PROGRESS", ["0", "0"]), "999"), null));
