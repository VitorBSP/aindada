/* Card "Número mágico da temporada" (card 124 do kanban). Lê o bloco opcional `magic_numbers` do snapshot; sem bloco válido,
   devolve marcação vazia e o card não ocupa espaço. Funções puras, testadas em tests/js/magic-numbers.test.js. */
(function (root) {
  "use strict";

  const GOALS = [
    { key: "title", label: "Título" },
    { key: "libertadores_groups", label: "Libertadores, fase de grupos" },
    { key: "libertadores_prelim", label: "Libertadores, fase prévia" },
    { key: "sudamericana", label: "Sul-Americana" },
    { key: "avoid_relegation", label: "Escapar do rebaixamento" },
  ];
  const LEVELS = ["p50", "p80", "p95"];

  const isPoints = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0;

  function normalize(block) {
    if (!block || typeof block !== "object" || Array.isArray(block)) return [];
    const source = block.cuts && typeof block.cuts === "object" && !Array.isArray(block.cuts) ? block.cuts : block;
    return GOALS.flatMap(({ key, label }) => {
      const entry = source[key];
      if (!entry || typeof entry !== "object" || !LEVELS.every((level) => isPoints(entry[level]))) return [];
      if (entry.p50 > entry.p80 || entry.p80 > entry.p95) return [];
      return [{ key, label, p50: entry.p50, p80: entry.p80, p95: entry.p95 }];
    });
  }

  function formatPoints(value) {
    return Number.isInteger(value) ? String(value) : value.toFixed(1).replace(".", ",");
  }

  function render(snapshot) {
    const rows = normalize(snapshot && snapshot.magic_numbers);
    if (!rows.length) return "";
    const body = rows.map((row) => `<tr><th scope="row">${row.label}</th>${LEVELS.map((level) => `<td>${formatPoints(row[level])}</td>`).join("")}</tr>`).join("");
    return `<section class="card home-block magic-numbers" aria-labelledby="magic-numbers-title">
      <div class="block-head"><h2 id="magic-numbers-title">Número mágico da temporada</h2></div>
      <p class="magic-lede">Pontos ao fim do campeonato para alcançar cada objetivo com probabilidade de 50%, 80% e 95% nas simulações.</p>
      <table class="magic-table">
        <thead><tr><th scope="col">Objetivo</th><th scope="col">50%</th><th scope="col">80%</th><th scope="col">95%</th></tr></thead>
        <tbody>${body}</tbody>
      </table>
    </section>`;
  }

  root.AIndaDaMagicNumbers = { GOALS, LEVELS, normalize, formatPoints, render };
})(typeof window !== "undefined" ? window : globalThis);
