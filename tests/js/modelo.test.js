"use strict";

/* /modelo/ ("Por dentro do modelo"). Entradas ilustrativas, sem dados reais; a paridade numérica com o Python fica em
   tests/unit/test_modelo_page.py. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

require("../../apps/web/assets/track-record.js");
require("../../apps/web/assets/modelo.js");

const modelo = globalThis.AIndaDaModelo;
const html = fs.readFileSync(path.join(__dirname, "../../apps/web/modelo/index.html"), "utf8");
const script = fs.readFileSync(path.join(__dirname, "../../apps/web/assets/modelo.js"), "utf8");
const css = fs.readFileSync(path.join(__dirname, "../../apps/web/assets/modelo.css"), "utf8");
const close = (left, right, tolerance = 1e-9) => Math.abs(left - right) < tolerance;
const total = (matrix) => matrix.flat().reduce((sum, value) => sum + value, 0);

test("score matrix covers 0 to 10 goals per side", () => assert.equal(modelo.scoreMatrix(1.5, 1.0).length, 11));
test("score matrix sums to one", () => assert.ok(close(total(modelo.scoreMatrix(1.5, 1.0, 0.02, 1.17)), 1)));
test("dispersion keeps the expected goals", () => {
  const summary = modelo.summarize(modelo.scoreMatrix(1.5, 1.0, 0, 1.17));
  assert.ok(close(summary.homeGoals, 1.5, 1e-3));
});
test("dispersion lowers the probability of 0x0", () =>
  assert.ok(modelo.scoreMatrix(1.5, 1.0, 0, 1.17)[0][0] < modelo.scoreMatrix(1.5, 1.0, 0, 1)[0][0]));
test("1X2 probabilities add up to one", () => {
  const summary = modelo.summarize(modelo.scoreMatrix(1.4, 1.1, 0.02, 1.17));
  assert.ok(close(summary.home + summary.draw + summary.away, 1));
});
test("a stronger home side wins more often", () => {
  const summary = modelo.summarize(modelo.scoreMatrix(2.0, 0.8));
  assert.ok(summary.home > summary.away);
});
test("over and under 2.5 are complementary", () => {
  const summary = modelo.summarize(modelo.scoreMatrix(1.3, 1.2));
  assert.ok(close(summary.over25 + summary.under25, 1));
});
test("home clean sheet is the column of zero away goals", () => {
  const matrix = modelo.scoreMatrix(1.3, 1.2);
  assert.ok(close(modelo.summarize(matrix).homeCleanSheet, matrix.reduce((sum, row) => sum + row[0], 0)));
});

test("offseason grows the doubt", () => {
  const [start, end] = modelo.kalmanSd([0, 38]);
  assert.ok(start > end);
});
test("each match shrinks the doubt", () => {
  const values = modelo.kalmanSd([0, 1, 5, 10, 19, 38]);
  assert.ok(values.every((value, index) => index === 0 || value < values[index - 1]));
});
test("one match follows the Kalman update", () =>
  assert.ok(close(modelo.afterMatches(0.01, 1), (0.01 * 0.25) / (0.01 + 0.25) + 0.0001)));
test("zero matches keep the variance", () => assert.equal(modelo.afterMatches(0.02, 0), 0.02));

test("half-life 3 gives alpha near 0.206", () => assert.ok(close(modelo.smoothingAlpha(3), 0.2063, 1e-4)));
test("half-life 8 gives alpha near 0.083", () => assert.ok(close(modelo.smoothingAlpha(8), 0.0830, 1e-4)));
test("equal Elo at home expects 57.2%", () => assert.ok(close(modelo.eloExpected(0), 0.5715, 1e-4)));
test("goal margin multiplier follows the engine", () =>
  assert.deepEqual([1, 2, 3, 5].map(modelo.goalMultiplier), [1, 1.5, 1.75, 2]));

test("tiny shares are not rounded to zero", () => assert.equal(modelo.share(0.0004), "<0,1%"));
test("near certainty is not rounded to 100", () => assert.equal(modelo.share(0.9995), ">99,9%"));

test("page explains every production variable by its code name", () => {
  const names = ["elo_diff", "ad_log_home", "ad_log_away", "log_sog_for_home", "log_sog_against_away", "log_sog_for_away", "log_sog_against_home", "GoalsModel", "goal_dispersion"];
  assert.ok(names.every((name) => html.includes(name)));
});
test("page lists the production parameters", () => {
  const values = ["k_factor = 10", "home_advantage = 50", "season_regression = 0,30", "initial_rating = 1500", "learning_rate = 0,015", "season_regression = 0,15", "global_learning_rate = 0,002", "h_for = 3", "h_against = 8", "s_off = 0,08", "r = 0,5", "q_round = 0,01"];
  assert.ok(values.every((value) => html.includes(value)));
});
test("page lists what entered and what was discarded", () => {
  const ideas = ["Elo + ataque/defesa", "goal_dispersion", "Kalman H003b", "SOG H005b", "Forma recente", "Dixon-Coles", "Inflação de empates", "strength_sd", "Ratings dinâmicos", "H002", "H006b", "H007", "H008", "H010b"];
  assert.ok(ideas.every((idea) => html.includes(idea)));
});
test("H008 and H010b are listed as discarded", () => {
  const rows = ["H008", "H010b"].map((id) => html.split("\n").find((line) => line.includes(`>${id}:`)) || "");
  assert.ok(rows.every((row) => row.includes('md-chip is-out">Descartada')));
});
test("H008 row states the double-counted uncertainty in Série A", () =>
  assert.match(html, /H008[^\n]*somam a incerteza duas vezes \(cobertura de 94,4%/));
test("H010b row states the shot model numbers and the SOG (3, 8) baseline", () =>
  assert.match(html, /H010b[^\n]*86\.874 finalizações, AUC 0,828[^\n]*SOG \(3, 8\) na validação \(2020–21\)[^\n]*teste \(2022–25\)/));
test("page covers the other competitions", () =>
  assert.ok(["Série B", "Premier League e LaLiga", "Champions League", "Mundial de LoL", "elo_only"].every((name) => html.includes(name))));
test("illustrative example is labeled as such", () => assert.match(html, /Ilustrativo: os gols esperados abaixo são escolhidos por você/));
test("page and script never say chance", () => assert.doesNotMatch(html + script + css, /chance/i));
test("footer keeps the mandatory attributions", () => {
  const required = ["Football data provided by the Football-Data.org API", "Adão Duque, Kaggle, versão 18, sob a licença GPL-2.0", "Pedir a retirada", "Probabilidade não é certeza", "0% e 100% são estimativas"];
  assert.ok(required.every((text) => html.includes(text)));
});
test("stylesheet uses no gradients", () => assert.doesNotMatch(css, /gradient\(/i));
test("stylesheet uses tokens instead of raw colors", () => assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i));
test("negative numbers use the typographic minus", () => assert.equal(modelo.decimal(-0.075, 3), "−0,075"));
test("page documents the 11x11 score matrix from max_goals", () => assert.ok(html.includes("max_goals = 10") && html.includes("11×11")));
test("page documents the main simulation count", () => assert.ok(html.includes("n_simulations = 100_000")));
test("round review count appears only with its explanation", () =>
  assert.match(html, /revisão do impacto de cada rodada[^<]*<code>round_review_simulations = 20_000<\/code>/));
test("page never claims a 15x15 matrix", () => assert.doesNotMatch(html + script, /15×15|15x15/));
test("Dixon-Coles is documented as active in the engine", () => assert.match(html, /Dixon-Coles \(ρ\)<\/th><td class="left"><span class="md-chip is-in">No motor/));
test("page explains the low scores adjusted by Dixon-Coles", () => assert.ok(html.includes("0×0, 0×1, 1×0 e 1×1")));

/* Relatório sintético (synthetic) no formato de data/api/models/metrics.json. */
const metricsFixture = {
  synthetic: true,
  model_version: "synthetic-model-1",
  generated_at: "2099-01-02T03:04:05+00:00",
  test_seasons: [2090, 2091, 2092],
  chosen_feature_set: "elo_attack_defense",
  test_metrics: {
    base_rate: { n_matches: 1140, log_loss: 1.06012345, brier: 0.64, hit_rate: 0.5 },
    elo_only: { n_matches: 1140, log_loss: 1.02345678, brier: 0.61, hit_rate: 0.5 },
    attack_defense_only: { n_matches: 1140, log_loss: 1.02987654, brier: 0.61, hit_rate: 0.5 },
    elo_attack_defense: { n_matches: 1140, log_loss: 1.01999999, brier: 0.61, hit_rate: 0.5 },
    full: { n_matches: 1140, log_loss: 1.0101, brier: 0.6, hit_rate: 0.5 },
  },
};
const validation = (metrics) => modelo.validationTable(metrics);

test("validation table renders the log loss from metrics.json", () => {
  const rendered = Object.fromEntries(validation(metricsFixture).rows.map((row) => [row.key, row.logLoss]));
  const expected = Object.fromEntries(modelo.VALIDATION_ROWS.map(([key]) => [key, metricsFixture.test_metrics[key].log_loss.toFixed(4).replace(".", ",")]));
  assert.deepEqual(rendered, expected);
});
test("validation table keeps the published order", () =>
  assert.deepEqual(validation(metricsFixture).rows.map((row) => row.key), ["base_rate", "elo_only", "attack_defense_only", "elo_attack_defense"]));
test("validation caption comes from the report", () =>
  assert.equal(validation(metricsFixture).caption, "Log loss 1X2 no teste 2090–2092, 1.140 jogos (menor é melhor)"));
test("validation source names the report date and version", () =>
  assert.equal(validation(metricsFixture).source, "gerado em 02/01/2099, versão synthetic-model-1"));
test("validation table never shows hit_rate", () => assert.doesNotMatch(JSON.stringify(validation(metricsFixture)) + script, /hit_rate|0,5000/));
test("validation skips a row without a numeric log loss", () => {
  const metrics = { ...metricsFixture, test_metrics: { ...metricsFixture.test_metrics, elo_only: { log_loss: "1.02" } } };
  assert.deepEqual(validation(metrics).rows.map((row) => row.key), ["base_rate", "attack_defense_only", "elo_attack_defense"]);
});
test("validation is empty without metrics", () => assert.equal(validation(null), null));
test("validation is empty without the base rate", () => {
  const { base_rate: _dropped, ...rest } = metricsFixture.test_metrics;
  assert.equal(validation({ ...metricsFixture, test_metrics: rest }), null);
});
test("validation is empty without the chosen model", () => assert.equal(validation({ ...metricsFixture, chosen_feature_set: "missing" }), null));
test("validation is empty for a report without test_metrics", () => assert.equal(validation({ model_version: "x" }), null));
test("page has no hard-coded log loss cells", () => assert.doesNotMatch(html, /<td>1,0\d{3}<\/td>/));
test("page starts the validation slot in a loading state", () => assert.match(html, /id="validation-table"[^>]*><p class="md-empty">Buscando o relatório de validação…<\/p>/));
test("page loads the shared metrics loader before modelo.js", () =>
  assert.ok(html.indexOf("../assets/track-record.js") > 0 && html.indexOf("../assets/track-record.js") < html.indexOf("../assets/modelo.js")));
test("empty state says no number is shown", () => assert.match(script, /Nenhum número é mostrado no lugar/));

/* Seção production_2027 sintética (synthetic), no formato do backtest_report do PR #63. As chaves vêm fora de ordem de
   propósito: a página lê pelas chaves explícitas. */
const productionSection = () => ({
  model_version: "synthetic-model-1+kalman-h003b+sog-h005b",
  test_seasons: [2090, 2091, 2092],
  match_level: {
    production_2027: { n_matches: 1140, log_loss: 1.01855555 },
    unknown_config: { n_matches: 1140, log_loss: 0.5 },
    reference_2026: { n_matches: 1140, log_loss: 1.02093333 },
  },
  season_level: { overall: { coverage_reference_2026: 0.8295, coverage_production_2027: 0.8634 } },
});
const withProduction = (section = productionSection()) => ({ ...metricsFixture, production_2027: section });
const rowsOf = (metrics) => Object.fromEntries(validation(metrics).rows.map((row) => [row.label, row.logLoss]));

test("production rows render the two log losses from the fixture", () => {
  const rows = rowsOf(withProduction());
  assert.deepEqual([rows["+ dispersão de gols (produção 2026)"], rows["+ SOG (motor de 2027)"]], ["1,0209", "1,0186"]);
});
test("production rows come after the base models, by key and not by order", () =>
  assert.deepEqual(validation(withProduction()).rows.map((row) => row.key).slice(-2), ["reference_2026", "production_2027"]));
test("production rows ignore configs outside the two explicit keys", () =>
  assert.equal(validation(withProduction()).rows.length, 6));
test("without the section the table keeps only the base models", () =>
  assert.deepEqual(validation(metricsFixture).rows.map((row) => row.key), ["base_rate", "elo_only", "attack_defense_only", "elo_attack_defense"]));
test("production rows stay out when the test seasons differ", () =>
  assert.equal(modelo.productionRows(withProduction({ ...productionSection(), test_seasons: [2090, 2091] })).length, 0));
test("production rows stay out without match_level", () =>
  assert.equal(modelo.productionRows(withProduction({ test_seasons: [2090, 2091, 2092] })).length, 0));
test("a production row without a numeric log loss is skipped alone", () => {
  const section = productionSection();
  section.match_level.reference_2026 = { log_loss: "1.02" };
  assert.deepEqual(modelo.productionRows(withProduction(section)).map((row) => row.key), ["production_2027"]);
});
test("the coverage comparison is never shown", () =>
  assert.doesNotMatch(JSON.stringify(validation(withProduction())) + script, /82,9|86,3|coverage_/));
test("the current note stays in the page for reports without the section", () =>
  assert.match(html, /<span id="validation-outside">A dispersão de gols \(produção 2026, 1,02093\) e o SOG \(motor de 2027, 1,01855\) não estão nesse arquivo/));
test("production note uses reader language", () =>
  assert.equal(modelo.PRODUCTION_NOTE, "As duas últimas linhas vêm do mesmo relatório, medidas nas mesmas temporadas de teste."));
test("production note shows no technical key", () => assert.doesNotMatch(modelo.PRODUCTION_NOTE, /production_2027|_|seção/));
test("script no longer writes the technical key into the note", () => assert.doesNotMatch(script, /seção production_2027 do mesmo arquivo/));
