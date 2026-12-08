"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
require("../../apps/web/assets/track-record.js");

const tr = globalThis.AIndaDaTrackRecord;

/* Relatório sintético (synthetic): números fictícios no formato de data/api/models/metrics.json. */
const scores = (logLoss, brier) => ({ n_matches: 760, log_loss: logLoss, brier, rps: 0.2 });
const metrics = {
  synthetic: true,
  generated_at: "2026-10-28T06:22:52+00:00",
  model_version: "synthetic-v1",
  validation_seasons: [2013, 2014],
  test_seasons: [2019, 2020],
  chosen_feature_set: "elo_attack_defense",
  test_metrics: { base_rate: scores(1.06, 0.64), elo_attack_defense: scores(1.02, 0.61) },
  test_metrics_by_season: { 2020: scores(1.04, 0.63), 2019: scores(0.98, 0.58) },
  draw_rate: { predicted: 0.26, observed: 0.27 },
  calibration: {
    home: {
      ece: 0.0144,
      bins: [
        { bin_low: 0.1, bin_high: 0.2, n: 7, mean_predicted: 0.17, observed_rate: 0 },
        { bin_low: 0.4, bin_high: 0.5, n: 817, mean_predicted: 0.45, observed_rate: 0.4529 },
        { bin_low: 0.5, bin_high: 0.6, n: 678, mean_predicted: 0.55, observed_rate: 0.54 },
      ],
    },
    draw: { ece: 0.0117, bins: [{ bin_low: 0.2, bin_high: 0.3, n: 900, mean_predicted: 0.26, observed_rate: 0.27 }] },
    away: { ece: 0.02, bins: [{ bin_low: 0.2, bin_high: 0.3, n: 500, mean_predicted: 0.25, observed_rate: 0.24 }] },
  },
  season_simulation: {
    n_simulations: 10000,
    summary_by_round: [
      { dynamic_ratings: false, round: 10, points_mae: 7, points_interval_90_coverage: 0.79, title_brier: 0.03, top4_brier: 0.09, relegation_brier: 0.12 },
      { dynamic_ratings: false, round: 28, points_mae: 3.5, points_interval_90_coverage: 0.89, title_brier: 0.03, top4_brier: 0.05, relegation_brier: 0.07 },
      { dynamic_ratings: true, round: 10, points_mae: 7, points_interval_90_coverage: 0.82, title_brier: 0.03, top4_brier: 0.09, relegation_brier: 0.12 },
    ],
  },
};
const snapshot = { model: { model_version: "synthetic-v1" }, dynamic_ratings: false };
const escapeHtml = (value) => String(value).replace(/[&<>"]/g, (character) => `&#${character.charCodeAt(0)};`);
const page = (overrides = {}) => {
  const main = { innerHTML: "" };
  tr.render(main, { metrics, snapshot, trackRecord: null, escapeHtml, ...overrides });
  return main.innerHTML;
};
const visibleText = (html) => html.replace(/<[^>]+>/g, " ");

test("reads the chosen model's out-of-sample log loss", () => assert.equal(tr.buildView(metrics).chosen.log_loss, 1.02));
test("compares with the base-rate benchmark", () => assert.equal(tr.buildView(metrics).baseline.brier, 0.64));
test("expresses the gain as a reduction of the base rate's error", () => assert.ok(Math.abs(tr.relativeGain(1.02, 1.06) - 0.04 / 1.06) < 1e-12));
test("does not claim a gain when the model is worse", () => assert.match(page({ metrics: { ...metrics, test_metrics: { ...metrics.test_metrics, elo_attack_defense: scores(1.1, 0.7) } } }), /não ficou abaixo da taxa-base/));
test("orders the seasons chronologically", () => assert.deepEqual(tr.buildView(metrics).seasons.map((row) => row.season), [2019, 2020]));
test("keeps only the simulation mode used on the site", () => assert.deepEqual(tr.buildView(metrics, { dynamicRatings: false }).simulationRounds.map((row) => row.round), [10, 28]));
test("flags a report from another model version", () => assert.equal(tr.buildView(metrics, { modelVersion: "other" }).sameModel, false));
test("refuses a report without the base rate", () => assert.equal(tr.buildView({ ...metrics, test_metrics: { elo_attack_defense: scores(1, 0.6) } }), null));
test("picks the busiest calibration bin for the headline sentence", () => assert.equal(tr.highlightBin(metrics.calibration.home.bins).n, 817));
test("ignores bins with fewer than 30 matches for the headline", () => assert.equal(tr.highlightBin([metrics.calibration.home.bins[0]]), null));
test("writes the calibration sentence from the published bin", () =>
  assert.equal(tr.calibrationSentence("home", metrics.calibration.home.bins[1]), "Quando o modelo deu entre 40% e 50% de probabilidade de vitória ao mandante (817 jogos, média prevista de 45,0%), o mandante venceu em 45,3% deles."));
test("draws one marker per calibration bin", () =>
  assert.equal((tr.calibrationChart(tr.buildView(metrics).calibration).match(/class="tr-point"/g) || []).length, 5));
test("draws small samples hollow", () => assert.match(tr.calibrationChart(tr.buildView(metrics).calibration), /fill="none" stroke="currentColor"/));
test("reads the 90% band as too narrow when coverage falls short", () => assert.match(tr.coverageNote(metrics.season_simulation.summary_by_round.slice(0, 2)), /^A partir da rodada 10, ficou abaixo disso/));
test("reads the 90% band as fine when coverage is close", () => assert.equal(tr.coverageNote([{ round: 19, points_interval_90_coverage: 0.9 }]), "Nos testes ficou perto disso."));
test("shows an honest empty state without a 2027 track record", () => assert.equal(tr.trackRecordView(null).state, "empty"));
test("treats a track record from another season as empty", () => assert.equal(tr.trackRecordView({ season: 2026, rounds: [{ round: 1, n_matches: 10 }] }).state, "empty"));
test("treats rounds without finished matches as empty", () => assert.equal(tr.trackRecordView({ season: 2027, rounds: [{ round: 1, n_matches: 0 }] }).state, "empty"));
test("lists the 2027 rounds in order once published", () =>
  assert.deepEqual(tr.trackRecordView({ season: 2027, rounds: [{ round: 2, n_matches: 10 }, { round: 1, n_matches: 10 }] }).rows.map((row) => row.round), [1, 2]));
test("never prints zero for a 2027 round metric that is missing", () =>
  assert.match(page({ trackRecord: { season: 2027, rounds: [{ round: 1, n_matches: 10, log_loss: 1.01 }] } }), /<td>1,0100<\/td><td>–<\/td><td>–<\/td><td>–<\/td>/));
test("says the 2027 history is empty instead of zero", () => assert.match(page(), /Ainda não há rodadas de 2027 avaliadas/));
test("renders the empty states when the report is missing", () => assert.match(page({ metrics: null }), /não está disponível agora/));
test("never says \"chance\" on the page", () => assert.equal(/chance/i.test(visibleText(page())), false));
test("never says \"chance\" with the 2027 table", () =>
  assert.equal(/chance/i.test(visibleText(page({ trackRecord: { season: 2027, rounds: [{ round: 1, n_matches: 10 }] } }))), false));
test("explains the walk-forward test", () => assert.match(page(), /walk-forward/));
test("states that 0% and 100% are estimates", () => assert.match(page(), /0% e 100% são estimativas da simulação/));
test("links back to the methodology", () => assert.match(page(), /href="#\/metodologia"/));
test("uses only design tokens for chart colors", () =>
  assert.equal(/#[0-9a-f]{3,6}/i.test(tr.calibrationChart(tr.buildView(metrics).calibration)), false));
test("writes numeric SVG path coordinates for triangle markers", () => {
  const chart = tr.calibrationChart(tr.buildView(metrics).calibration);
  const paths = [...chart.matchAll(/<path d="([^"]+)"/g)].map((match) => match[1]);
  assert.ok(paths.length > 0 && paths.every((d) => /^M-?[\d.]+ -?[\d.]+L-?[\d.]+ -?[\d.]+L-?[\d.]+ -?[\d.]+Z$/.test(d)));
});

const reply = (status, body) => async () => ({ ok: status >= 200 && status < 300, status, json: async () => (typeof body === "function" ? body() : body) });
test("loader returns the published report", async () => assert.equal((await tr.fetchMetrics("m.json", reply(200, { model_version: "v1" }))).model_version, "v1"));
test("loader returns null on 404", async () => assert.equal(await tr.fetchMetrics("m.json", reply(404, null)), null));
test("loader returns null on invalid JSON", async () =>
  assert.equal(await tr.fetchMetrics("m.json", reply(200, () => { throw new SyntaxError("Unexpected token"); })), null));
test("loader returns null on a network error", async () =>
  assert.equal(await tr.fetchMetrics("m.json", async () => { throw new TypeError("Failed to fetch"); }), null));
test("loader returns null for a synthetic report", async () => assert.equal(await tr.fetchMetrics("m.json", reply(200, { synthetic: true })), null));
test("loader returns null for a JSON array", async () => assert.equal(await tr.fetchMetrics("m.json", reply(200, [])), null));
test("testMetric needs a numeric log loss", () => assert.equal(tr.testMetric({ test_metrics: { a: { log_loss: "1" } } }, "a"), null));
