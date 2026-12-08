"use strict";

/* Card "Número mágico da temporada" (card #124). Blocos `magic_numbers` sintéticos (synthetic), só para as funções puras. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

require("../../apps/web/assets/magic-numbers.js");

const magic = globalThis.AIndaDaMagicNumbers;
const web = path.join(__dirname, "../../apps/web");
const script = fs.readFileSync(path.join(web, "assets/magic-numbers.js"), "utf8");
const css = fs.readFileSync(path.join(web, "assets/magic-numbers.css"), "utf8");
const indexHtml = fs.readFileSync(path.join(web, "index.html"), "utf8");
const app = fs.readFileSync(path.join(web, "assets/app.js"), "utf8");

const levels = (p50, p80, p95) => ({ p50, p80, p95 });
const syntheticBlock = () => ({
  synthetic: true,
  title: levels(78, 81, 85),
  libertadores_groups: levels(62, 65, 68),
  libertadores_prelim: levels(59, 62, 64.5),
  sudamericana: levels(50, 53, 56),
  avoid_relegation: levels(43, 45, 48),
});

test("renders the card when magic_numbers is present", () =>
  assert.match(magic.render({ magic_numbers: syntheticBlock() }), /<h2 id="magic-numbers-title">Número mágico da temporada<\/h2>/));
test("renders the card when cuts are nested under magic_numbers.cuts (backend schema)", () =>
  assert.match(
    magic.render({ magic_numbers: { basis: "monte_carlo_empirical", n_simulations: 100000, cuts: syntheticBlock() } }),
    /<th scope="row">Título<\/th><td>78<\/td><td>81<\/td><td>85<\/td>/,
  ));
test("renders one row per goal in the contract order", () => {
  const markup = magic.render({ magic_numbers: syntheticBlock() });
  const labels = [...markup.matchAll(/<th scope="row">([^<]+)<\/th>/g)].map((match) => match[1]);
  assert.deepEqual(labels, ["Título", "Libertadores, fase de grupos", "Libertadores, fase prévia", "Sul-Americana", "Escapar do rebaixamento"]);
});
test("renders p50, p80 and p95 in that order", () =>
  assert.match(magic.render({ magic_numbers: syntheticBlock() }), /<th scope="row">Título<\/th><td>78<\/td><td>81<\/td><td>85<\/td>/));
test("formats fractional points with a decimal comma", () => assert.equal(magic.formatPoints(64.5), "64,5"));
test("renders nothing when magic_numbers is absent", () => assert.equal(magic.render({ teams: [] }), ""));
test("renders nothing without a snapshot", () => assert.equal(magic.render(null), ""));
test("renders nothing when magic_numbers is not an object", () => assert.equal(magic.render({ magic_numbers: [1, 2] }), ""));
test("renders nothing when every goal is invalid", () =>
  assert.equal(magic.render({ magic_numbers: { title: levels(80, null, 90), sudamericana: "50" } }), ""));
test("skips a goal with a missing level", () => {
  const block = { ...syntheticBlock(), title: { p50: 78, p80: 81 } };
  assert.deepEqual(magic.normalize(block).map((row) => row.key), ["libertadores_groups", "libertadores_prelim", "sudamericana", "avoid_relegation"]);
});
test("skips a goal whose levels are out of order", () =>
  assert.equal(magic.normalize({ title: levels(85, 81, 78) }).length, 0));
test("skips negative or non-finite points", () =>
  assert.equal(magic.normalize({ title: levels(-1, 81, 85), sudamericana: levels(50, Infinity, 56) }).length, 0));
test("ignores keys outside the contract", () =>
  assert.deepEqual(magic.normalize({ title: levels(78, 81, 85), top4: levels(60, 63, 66) }).map((row) => row.key), ["title"]));
test("lede explains the levels as probabilities", () =>
  assert.match(magic.render({ magic_numbers: syntheticBlock() }), /com probabilidade de 50%, 80% e 95% nas simulações/));
test("never says chance", () => assert.doesNotMatch(script + css, /chance/i));
test("stylesheet uses tokens instead of raw colors", () => assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(|gradient\(/i));
test("home page loads the module and its stylesheet", () =>
  assert.ok(indexHtml.includes('src="assets/magic-numbers.js"') && indexHtml.includes('href="assets/magic-numbers.css"')));
test("home renders the card in both the empty and the club states", () =>
  assert.equal((app.match(/\$\{magicNumbersCard\(\)\}/g) || []).length, 2));
test("app tolerates the module being missing", () =>
  assert.match(app, /window\.AIndaDaMagicNumbers \? window\.AIndaDaMagicNumbers\.render\(state\.snapshot\) : ""/));
test("home keeps the mandatory footer attributions", () => {
  const required = ["Football-Data.org", "Adão Duque", "Pedir a retirada", "Probabilidade não é certeza"];
  assert.ok(required.every((text) => indexHtml.includes(text)));
});
