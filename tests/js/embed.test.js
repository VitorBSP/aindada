"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
require("../../apps/web/embed/embed.js");

const embed = globalThis.AIndaDaEmbed;

/* Documentos sintéticos (synthetic) no formato dos arquivos publicados. */
const team = (club_id, name, position, values) => ({ club_id, name, short_name: name.slice(0, 3).toUpperCase(), current_position: position, current_points: 70 - position, position, points: 70 - position, played: 30, ...values });
const serieA = {
  is_synthetic: true,
  season: 2026,
  reference_date: "2026-11-20",
  remaining_matches: 40,
  n_simulations: 100000,
  model: { model_version: "synthetic-v1" },
  data: { sources: [{ source_name: "adaoduque_kaggle" }, { source_name: "football_data_org" }] },
  teams: [
    team("beta", "Beta EC", 2, { title: 0.3, top4: 0.9, relegation: 0 }),
    team("alfa", "Alfa <FC>", 1, { title: 0.7, top4: 0.995, relegation: 0 }),
    team("gama", "Gama SC", 3, { title: 0, top4: 0.0004, relegation: 0.62 }),
  ],
};
const serieB = {
  synthetic: true,
  season: 2026,
  reference_date: "2026-11-28",
  remaining_matches: 0,
  sources: [{ source_name: "openfootball", license_name: "CC0-1.0" }, { source_name: "wikipedia_pt", license_name: "CC BY-SA 4.0" }, { source_name: "wikipedia_pt", license_name: "CC BY-SA 4.0" }],
  teams: [team("delta", "Delta AC", 1, { title: 1, promotion: 1, relegation: 0 })],
};
const viewA = embed.normalize("serie-a", serieA);
const html = (search, view = viewA, manifest = {}) => embed.buildHtml(view, embed.parseParams(search), manifest);
const text = (markup) => markup.replace(/<[^>]+>/g, " ");

test("defaults to the Série A", () => assert.equal(embed.parseParams("").comp, "serie-a"));
test("accepts the Série B", () => assert.equal(embed.parseParams("?comp=serie-b").comp, "serie-b"));
test("falls back to the Série A for an unknown competition", () => assert.equal(embed.parseParams("?comp=premier").unknownComp, true));
test("rejects a club id with markup", () => assert.equal(embed.parseParams("?clube=%3Cscript%3E").clube, ""));
test("accepts only dark and light themes", () => assert.equal(embed.parseParams("?tema=neon").tema, ""));
test("reads the compact flag", () => assert.equal(embed.parseParams("?compact=1").compact, true));
test("orders the table by current position", () => assert.deepEqual(viewA.teams.map((row) => row.clubId), ["alfa", "beta", "gama"]));
test("reads the Série B promotion probability", () => assert.equal(embed.normalize("serie-b", serieB).teams[0].values.promotion, 1));
test("refuses a document without teams", () => assert.equal(embed.normalize("serie-a", { teams: [] }), null));
test("credits the Série A sources with the required wording", () =>
  assert.deepEqual(embed.sourceCredits("serie-a", serieA), ["Adão Duque (Kaggle, v18, GPL-2.0)", "Football data provided by the Football-Data.org API"]));
test("credits the Série B sources with their licenses, once each", () =>
  assert.deepEqual(embed.sourceCredits("serie-b", serieB), ["openfootball (CC0-1.0)", "Wikipédia em português (CC BY-SA 4.0)"]));
test("keeps near-certain estimates off 100%", () => assert.equal(embed.pct(0.9995), ">99,9%"));
test("keeps tiny estimates off 0%", () => assert.equal(embed.pct(0.0004), "<0,1%"));
test("shows a dash, never zero, for a missing value", () => assert.equal(embed.pct(undefined), "–"));
test("shows the uncertainty note", () => assert.match(html(""), /Probabilidade não é certeza\./));
test("never says \"chance\" in any layout", () =>
  assert.equal(["", "?compact=1", "?clube=alfa", "?clube=alfa&compact=1", "?clube=zeta"].some((search) => /chance/i.test(text(html(search)))), false));
test("opens every link in a new tab with rel=noopener", () =>
  assert.ok([...html("?clube=alfa").matchAll(/<a [^>]*>/g)].every((match) => /target="_blank"/.test(match[0]) && /rel="noopener"/.test(match[0]))));
test("links the official signature back to the site", () => assert.match(html(""), /<a href="\.\.\/" target="_blank" rel="noopener" class="em-brand"/));
test("escapes club names", () => assert.equal(html("").includes("Alfa <FC>"), false));
test("highlights the chosen club in the table", () => assert.match(html("?clube=beta"), /<tr class="is-highlight"><td class="em-pos">2<\/td>/));
test("shows only the club card in compact mode", () => assert.equal(html("?clube=alfa&compact=1").includes("em-table"), false));
test("explains when the club is not in the competition", () => assert.match(html("?clube=zeta"), /Clube não encontrado/));
test("lists the title and relegation races in compact mode", () => assert.equal((html("?compact=1").match(/class="em-race"/g) || []).length, 2));
test("leaves clubs at 0% out of the compact races", () => assert.equal(/Gama SC/.test(html("?compact=1").split("Rebaixamento")[0]), false));
test("marks synthetic data as a demonstration", () => assert.match(html(""), /Demonstração: dados fictícios/));
test("says when the season is over", () => assert.match(html("", embed.normalize("serie-b", serieB)), /temporada encerrada/));
test("uses the crest from the manifest", () => assert.match(html("", viewA, { alfa: { file: "alfa.svg" } }), /src="\.\.\/assets\/crests\/alfa\.svg"/));
test("ignores a manifest entry with an unsafe file name", () => assert.equal(html("", viewA, { alfa: { file: "../x.svg" } }).includes("x.svg"), false));
test("draws a neutral marker without a crest", () => assert.match(html(""), /em-crest-none em-size-18/));
test("does not use inline styles (strict CSP)", () => assert.equal(/style=/.test(html("?clube=alfa")), false));
test("shows an error state with a link to the site", () => assert.match(embed.errorHtml(embed.parseParams("")), /Não deu para carregar as probabilidades agora/));
test("gives the widget a single heading level one", () => assert.equal((html("").match(/<h1\b/g) || []).length, 1));
test("gives the error state a heading level one", () => assert.match(embed.errorHtml(embed.parseParams("")), /<h1 class="em-sr">/));
