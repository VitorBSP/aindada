"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
require("../../apps/web/assets/round-summary-card.js");

const card = globalThis.AIndaDaRoundCard;

/* Dados sintéticos (synthetic): clubes e números fictícios só para os testes. */
const team = (title, top4, relegation) => ({ title, top4, relegation, played: 10, position: 1, points: 20 });
const rounds = {
  synthetic: true,
  season: 2026,
  model_version: "synthetic-v1",
  n_simulations: 20000,
  clubs: {
    alfa: { name: "Alfa FC", short_name: "ALF" },
    beta: { name: "Beta EC", short_name: "BET" },
    gama: { name: "Gama SC", short_name: "GAM" },
    delta: { name: "Delta AC", short_name: "DEL" },
  },
  rounds: [
    { round_number: 0, reference_date: "2026-01-20", partial: false, teams: { alfa: team(0.2, 0.5, 0.1) }, summary: null },
    {
      round_number: 10,
      reference_date: "2026-04-10",
      partial: false,
      teams: { alfa: team(0.3, 0.6, 0.05), beta: team(0.1, 0.3, 0.2), gama: team(0, 0.02, 0.9995), delta: team(0.2, 0.4, 0.1) },
      changes: { alfa: { title: 0.05, top4: 0.11, relegation: -0.0001 }, beta: { title: -0.02, top4: -0.1, relegation: 0.07 } },
      summary: {
        risers: {
          title: [{ club_id: "alfa", delta: 0.05 }],
          top4: [{ club_id: "alfa", delta: 0.11 }, { club_id: "delta", delta: 0.0002 }],
          relegation: [{ club_id: "beta", delta: 0.07 }, { club_id: "gama", delta: 0.09 }],
        },
        fallers: {
          title: [{ club_id: "beta", delta: -0.02 }],
          top4: [{ club_id: "beta", delta: -0.1 }],
          relegation: [{ club_id: "alfa", delta: -0.0001 }],
        },
      },
    },
  ],
};
const predictions = {
  is_synthetic: true,
  data: { source: "adaoduque_kaggle (https://example.invalid/a) + football_data_org (https://example.invalid/b)" },
};

function fakeContext() {
  const calls = [];
  const ctx = {
    calls,
    font: "",
    fillStyle: "",
    strokeStyle: "",
    textAlign: "left",
    textBaseline: "alphabetic",
    lineWidth: 1,
    fillRect: (...args) => calls.push({ op: "fillRect", args, fillStyle: ctx.fillStyle }),
    fillText: (value, x, y, maxWidth) => calls.push({ op: "fillText", value, x, y, maxWidth, font: ctx.font, fillStyle: ctx.fillStyle, textAlign: ctx.textAlign }),
    measureText: (value) => ({ width: String(value).length * (Number(/(\d+)px/.exec(ctx.font)?.[1]) || 20) * 0.55 }),
    drawImage: (...args) => calls.push({ op: "drawImage", args }),
    beginPath() {},
    moveTo() {},
    lineTo() {},
    arcTo() {},
    arc() {},
    closePath() {},
    fill: () => calls.push({ op: "fill", fillStyle: ctx.fillStyle }),
    stroke() {},
  };
  return ctx;
}
const drawnTexts = (ctx) => ctx.calls.filter((call) => call.op === "fillText").map((call) => call.value);
const summary = (options = {}) => card.buildSummary(predictions, rounds, { round: 10, ...options });

test("uses the latest round by default", () => assert.equal(card.buildSummary(predictions, rounds).round, 10));
test("has no card for the preseason view", () => assert.equal(card.buildSummary(predictions, rounds, { round: 0 }), null));
test("has no card without rounds", () => assert.equal(card.buildSummary(predictions, null), null));
test("orders the risers by size of change across disputes", () =>
  assert.deepEqual(summary().risers.map((row) => [row.clubId, row.metric]), [["alfa", "top4"], ["gama", "relegation"], ["beta", "relegation"]]));
test("drops changes below 0.05 p.p.", () => assert.deepEqual(summary().fallers.map((row) => row.clubId), ["beta", "beta"]));
test("marks a rise in relegation probability as unfavorable", () => assert.equal(summary().risers[1].favorable, false));
test("shows two rows per list in 4:5 when a club is highlighted", () => assert.equal(summary({ clubId: "alfa" }).risers.length, 2));
test("shows up to three rows per list in 9:16 with a club", () => assert.equal(summary({ clubId: "alfa", format: "9:16" }).risers.length, 3));
test("ignores an unknown club", () => assert.equal(summary({ clubId: "zeta" }).club, null));
test("reads the club change straight from the published round", () => assert.equal(summary({ clubId: "alfa" }).club.metrics[1].delta, 0.11));
test("carries the synthetic flag to the card", () => assert.equal(card.cardTexts(summary()).synthetic, "DEMONSTRAÇÃO · dados fictícios"));
test("names the data sources without URLs", () => assert.equal(card.sourceLine(predictions), "Dados: Adão Duque (Kaggle, v18, GPL-2.0) · Football-Data.org API"));
test("formats the edition date as dd/mm/aaaa", () => assert.equal(summary().editionDate, "10/04/2026"));
test("formats changes in percentage points with a real minus sign", () => assert.equal(card.formatDelta(-0.1), "−10,0 p.p."));
test("does not round a near-certain estimate up to 100%", () => assert.equal(card.formatProbability(0.9995), ">99,9%"));
test("does not round a tiny estimate down to 0%", () => assert.equal(card.formatProbability(0.0004), "<0,1%"));
test("names the file by season, round and format", () => assert.equal(card.fileName(summary(), "9:16"), "ainda-da-resumo-2026-r10-9x16.png"));
test("defines the 4:5 canvas as 1080 x 1350", () => assert.deepEqual([card.FORMATS["4:5"].width, card.FORMATS["4:5"].height], [1080, 1350]));
test("defines the 9:16 canvas as 1080 x 1920", () => assert.deepEqual([card.FORMATS["9:16"].width, card.FORMATS["9:16"].height], [1080, 1920]));

const crowded = (() => {
  const list = (sign) => Object.fromEntries(["title", "top4", "relegation"].map((metric) => [metric, ["alfa", "beta", "gama"].map((club_id, index) => ({ club_id, delta: sign * (0.3 - index * 0.05) }))]));
  return { ...rounds, rounds: [{ ...rounds.rounds[1], summary: { risers: list(1), fallers: list(-1) } }] };
})();
const crowdedSummary = (format, clubId) => card.buildSummary(predictions, crowded, { format, clubId });

for (const format of ["4:5", "9:16"]) {
  for (const clubId of [null, "alfa"]) {
    const label = `${format}${clubId ? " with a club" : ""}`;
    test(`draws the uncertainty note in ${label}`, () => {
      const ctx = fakeContext();
      card.drawCard(ctx, summary({ format, clubId }), format);
      assert.ok(drawnTexts(ctx).includes("Probabilidade não é certeza · 0% e 100% são estimativas"));
    });
    test(`draws the data attribution in ${label}`, () => {
      const ctx = fakeContext();
      card.drawCard(ctx, summary({ format, clubId }), format);
      assert.ok(drawnTexts(ctx).some((value) => value.includes("Football-Data.org API")));
    });
    test(`never says "chance" in ${label}`, () => {
      const ctx = fakeContext();
      card.drawCard(ctx, summary({ format, clubId }), format);
      assert.equal(drawnTexts(ctx).some((value) => /chance/i.test(value)), false);
    });
    test(`keeps the content above the footer with full lists in ${label}`, () => {
      const ctx = fakeContext();
      const layout = card.drawCard(ctx, crowdedSummary(format, clubId), format);
      assert.ok(layout.contentBottom < layout.footerTop);
    });
    test(`keeps every text inside the side margins in ${label}`, () => {
      const ctx = fakeContext();
      card.drawCard(ctx, summary({ format, clubId }), format);
      assert.ok(ctx.calls.filter((call) => call.op === "fillText").every((call) => call.x >= 72 && call.x <= 1008));
    });
    test(`uses only the official palette in ${label}`, () => {
      const ctx = fakeContext();
      card.drawCard(ctx, summary({ format, clubId }), format);
      const palette = new Set(Object.values(card.PALETTE));
      assert.ok(ctx.calls.filter((call) => call.fillStyle).every((call) => palette.has(call.fillStyle)));
    });
  }
}

test("draws a neutral marker when the crest is missing", () => {
  const ctx = fakeContext();
  card.drawCard(ctx, summary(), "4:5", { crests: {} });
  assert.ok(drawnTexts(ctx).includes("GAM"));
});
test("draws the crest image when the manifest has one", () => {
  const ctx = fakeContext();
  card.drawCard(ctx, summary(), "4:5", { crests: { alfa: { width: 10, height: 10 } } });
  assert.equal(ctx.calls.filter((call) => call.op === "drawImage").length, 1);
});
test("draws the official signature when it loads", () => {
  const ctx = fakeContext();
  const signature = { width: 449, height: 86 };
  card.drawCard(ctx, summary(), "4:5", { signature });
  assert.equal(ctx.calls.find((call) => call.op === "drawImage").args[0], signature);
});
test("writes an empty-state line when no change passes the noise floor", () => {
  const quiet = { ...rounds, rounds: [{ ...rounds.rounds[1], summary: { risers: {}, fallers: {} } }] };
  const ctx = fakeContext();
  card.drawCard(ctx, card.buildSummary(predictions, quiet), "4:5");
  assert.ok(drawnTexts(ctx).includes("Sem variação acima do ruído da simulação."));
});
test("labels the download button with both formats", () => assert.match(card.panelHtml(summary(), rounds.clubs, ""), /Baixar resumo da rodada \(4:5 \/ 9:16\)/));
test("escapes club names in the panel", () =>
  assert.equal(card.panelHtml(summary(), { x: { name: "<b>" } }, "").includes("<b>"), false));
