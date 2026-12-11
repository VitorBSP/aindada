/* /modelo/ — "Por dentro do modelo". Funções puras portadas do motor Python, sem nenhum número inventado:
   - scoreMatrix/goalPmf: prediction/goals_model.py (score_matrix, goal_pmf, Dixon-Coles); conferido contra o Python
     por tests/unit/test_modelo_page.py;
   - kalmanSd: simulation/club_variance.py (_after_matches), com os parâmetros do ADR-0021;
   - smoothingAlpha: ratings/shots.py (α = 1 − 0,5^(1/h)).
   O exemplo do jogo usa gols esperados ILUSTRATIVOS (escolhidos pelo leitor) e o ν, o ρ e os coeficientes reais da
   edição publicada (predictions.json). Sem a edição, o exemplo avisa e usa Poisson pura (ν = 1, ρ = 0). */
(function modelo(root) {
  "use strict";

  const MAX_GOALS = 10;
  const GRID = Array.from({ length: 7001 }, (_, index) => -8 + (14 * index) / 7000);
  const LOG_FACTORIAL = (() => {
    const values = [0];
    for (let k = 1; k <= MAX_GOALS; k += 1) values.push(values[k - 1] + Math.log(k));
    return values;
  })();
  const KALMAN = { s_off: 0.08, r: 0.5, q_round: 0.01 };

  function poissonPmf(rate, maxGoals) {
    return Array.from({ length: maxGoals + 1 }, (_, k) => Math.exp(-rate + k * Math.log(rate) - LOG_FACTORIAL[k]));
  }

  function interp(x, xs, ys) {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[xs.length - 1]) return ys[ys.length - 1];
    let low = 0;
    let high = xs.length - 1;
    while (high - low > 1) {
      const middle = (low + high) >> 1;
      if (xs[middle] <= x) low = middle;
      else high = middle;
    }
    return ys[low] + ((ys[high] - ys[low]) * (x - xs[low])) / (xs[high] - xs[low]);
  }

  const gridMeansCache = new Map();
  function gridMeans(nu, maxGoals) {
    const key = `${nu}|${maxGoals}`;
    if (gridMeansCache.has(key)) return gridMeansCache.get(key);
    const means = GRID.map((logLambda) => {
      const logits = Array.from({ length: maxGoals + 1 }, (_, k) => logLambda * k - nu * LOG_FACTORIAL[k]);
      const top = Math.max(...logits);
      const weights = logits.map((value) => Math.exp(value - top));
      const total = weights.reduce((sum, value) => sum + value, 0);
      return weights.reduce((sum, value, k) => sum + value * k, 0) / total;
    });
    gridMeansCache.set(key, means);
    return means;
  }

  /* P(k gols), k = 0..maxGoals. ν = 1: Poisson; ν ≠ 1: Conway-Maxwell-Poisson com média (truncada) igual a `rate`. */
  function goalPmf(rate, nu = 1, maxGoals = MAX_GOALS) {
    if (nu === 1) return poissonPmf(rate, maxGoals);
    const logLambda = interp(rate, gridMeans(nu, maxGoals), GRID);
    const logits = Array.from({ length: maxGoals + 1 }, (_, k) => logLambda * k - nu * LOG_FACTORIAL[k]);
    const top = Math.max(...logits);
    const weights = logits.map((value) => Math.exp(value - top));
    const total = weights.reduce((sum, value) => sum + value, 0);
    return weights.map((value) => value / total);
  }

  /* matrix[h][a] = P(mandante h gols, visitante a gols), normalizada, com o ajuste de Dixon-Coles nas 4 células. */
  function scoreMatrix(homeRate, awayRate, rho = 0, nu = 1, maxGoals = MAX_GOALS) {
    const home = goalPmf(homeRate, nu, maxGoals);
    const away = goalPmf(awayRate, nu, maxGoals);
    const matrix = home.map((ph) => away.map((pa) => ph * pa));
    if (rho !== 0) {
      matrix[0][0] *= Math.max(1 - homeRate * awayRate * rho, 1e-9);
      matrix[0][1] *= Math.max(1 + homeRate * rho, 1e-9);
      matrix[1][0] *= Math.max(1 + awayRate * rho, 1e-9);
      matrix[1][1] *= Math.max(1 - rho, 1e-9);
    }
    const total = matrix.reduce((sum, row) => sum + row.reduce((inner, value) => inner + value, 0), 0);
    return matrix.map((row) => row.map((value) => value / total));
  }

  function summarize(matrix) {
    let home = 0, draw = 0, away = 0, homeGoals = 0, awayGoals = 0, over25 = 0, over15 = 0;
    let best = { home: 0, away: 0, value: -1 };
    matrix.forEach((row, h) =>
      row.forEach((value, a) => {
        if (h > a) home += value;
        else if (h === a) draw += value;
        else away += value;
        homeGoals += h * value;
        awayGoals += a * value;
        if (h + a >= 3) over25 += value;
        if (h + a >= 2) over15 += value;
        if (value > best.value) best = { home: h, away: a, value };
      }),
    );
    const homeCleanSheet = matrix.reduce((sum, row) => sum + row[0], 0);
    const awayCleanSheet = matrix[0].reduce((sum, value) => sum + value, 0);
    return { home, draw, away, homeGoals, awayGoals, over15, over25, under25: 1 - over25, homeCleanSheet, awayCleanSheet, best };
  }

  /* simulation/club_variance.py: P ← P·r²/(P + r²) + q² a cada jogo encerrado; na entressafra, P ← P + s_off². */
  function afterMatches(variance, nMatches, params = KALMAN) {
    const r2 = params.r ** 2;
    const q2 = params.q_round ** 2;
    let current = variance;
    for (let index = 0; index < nMatches; index += 1) current = (current * r2) / (current + r2) + q2;
    return current;
  }

  /* Desvio √P de um clube que joga a Série A há várias temporadas (a recursão converge em poucas), por jogos disputados. */
  function kalmanSd(matchCounts, params = KALMAN, seasonLength = 38, seasons = 12) {
    const s2 = params.s_off ** 2;
    let end = 0;
    let start = s2;
    for (let season = 0; season < seasons; season += 1) {
      start = end + s2;
      end = afterMatches(start, seasonLength, params);
    }
    return matchCounts.map((count) => Math.sqrt(afterMatches(start, count, params)));
  }

  const smoothingAlpha = (halfLife) => 1 - 0.5 ** (1 / halfLife);
  const eloExpected = (difference, homeAdvantage = 50) => 1 / (1 + 10 ** (-(difference + homeAdvantage) / 400));
  const goalMultiplier = (difference) => {
    const absolute = Math.abs(difference);
    return absolute <= 1 ? 1 : absolute === 2 ? 1.5 : (11 + absolute) / 8;
  };

  const decimal = (value, digits = 1) => value.toFixed(digits).replace(".", ",").replace(/^-/, "−");
  function share(value) {
    if (value <= 0) return "0%";
    if (value < 0.001) return "<0,1%";
    if (value >= 1) return "100%";
    if (value > 0.999) return ">99,9%";
    return decimal(value * 100) + "%";
  }

  /* Tabela de validação lida do metrics.json (via AIndaDaTrackRecord.testMetric). null quando o relatório não serve:
     a página mostra estado vazio, nunca número copiado ou inventado. */
  const VALIDATION_ROWS = [
    ["base_rate", "Taxa-base (frequências do treino)"],
    ["elo_only", "Elo"],
    ["attack_defense_only", "Ataque/defesa"],
    ["elo_attack_defense", "Elo + ataque/defesa"],
  ];
  /* Linhas de produção (dispersão de 2026 e SOG de 2027), lidas pelas chaves explícitas de
     production_2027.match_level. Sem a seção, ou com outras temporadas de teste, nenhuma das duas aparece. */
  const PRODUCTION_ROWS = [
    ["reference_2026", "+ dispersão de gols (produção 2026)"],
    ["production_2027", "+ SOG (motor de 2027)"],
  ];
  const PRODUCTION_NOTE = "As duas últimas linhas vêm do mesmo relatório, medidas nas mesmas temporadas de teste.";
  const sameSeasons = (left, right) =>
    Array.isArray(left) && Array.isArray(right) && left.length > 0 && left.length === right.length && left.every((season, index) => season === right[index]);
  function productionRows(metrics) {
    const section = metrics && metrics.production_2027;
    const level = section && typeof section === "object" ? section.match_level : null;
    if (!level || typeof level !== "object" || !sameSeasons(section.test_seasons, metrics.test_seasons)) return [];
    return PRODUCTION_ROWS.flatMap(([key, label]) => {
      const row = level[key];
      return row && typeof row.log_loss === "number" && Number.isFinite(row.log_loss) ? [{ key, label, logLoss: decimal(row.log_loss, 4) }] : [];
    });
  }
  function validationTable(metrics, trackRecord = root.AIndaDaTrackRecord) {
    if (!trackRecord || !metrics) return null;
    const baseline = trackRecord.testMetric(metrics, "base_rate");
    const chosen = trackRecord.testMetric(metrics, metrics.chosen_feature_set);
    if (!baseline || !chosen) return null;
    const rows = VALIDATION_ROWS.flatMap(([key, label]) => {
      const row = trackRecord.testMetric(metrics, key);
      return row ? [{ key, label, logLoss: decimal(row.log_loss, 4) }] : [];
    });
    rows.push(...productionRows(metrics));
    const seasons = Array.isArray(metrics.test_seasons) && metrics.test_seasons.length ? metrics.test_seasons : null;
    const period = seasons ? ` ${seasons[0]}–${seasons[seasons.length - 1]}` : "";
    const games = Number.isFinite(chosen.n_matches) ? `, ${chosen.n_matches.toLocaleString("pt-BR")} jogos` : "";
    const day = /^(\d{4})-(\d{2})-(\d{2})/.exec(metrics.generated_at || "");
    return {
      caption: `Log loss 1X2 no teste${period}${games} (menor é melhor)`,
      rows,
      source: [day ? `gerado em ${day[3]}/${day[2]}/${day[1]}` : "", metrics.model_version ? `versão ${metrics.model_version}` : ""].filter(Boolean).join(", "),
    };
  }

  const api = { MAX_GOALS, KALMAN, goalPmf, scoreMatrix, summarize, afterMatches, kalmanSd, smoothingAlpha, eloExpected, goalMultiplier, share, decimal, VALIDATION_ROWS, PRODUCTION_ROWS, PRODUCTION_NOTE, productionRows, validationTable };
  root.AIndaDaModelo = api;
  if (typeof document === "undefined") return;

  const $ = (id) => document.getElementById(id);
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  const params = { nu: 1, rho: 0, real: false };
  const SHOWN = 6;

  function renderExample() {
    const homeRate = Number($("lambda-home").value);
    const awayRate = Number($("lambda-away").value);
    $("lambda-home-out").textContent = decimal(homeRate, 2);
    $("lambda-away-out").textContent = decimal(awayRate, 2);
    const matrix = scoreMatrix(homeRate, awayRate, params.rho, params.nu);
    const summary = summarize(matrix);
    const peak = summary.best.value;
    const head = `<tr><th scope="col"><span class="visually-hidden">Gols do mandante por gols do visitante</span></th>${Array.from({ length: SHOWN }, (_, a) => `<th scope="col">${a}</th>`).join("")}</tr>`;
    const rows = Array.from({ length: SHOWN }, (_, h) => {
      const cells = Array.from({ length: SHOWN }, (_, a) => {
        const value = matrix[h][a];
        const weight = Math.round((value / peak) * 40);
        const mark = h === summary.best.home && a === summary.best.away ? " is-peak" : "";
        return `<td class="mx-cell${mark}" style="--w:${weight}%">${share(value)}</td>`;
      }).join("");
      return `<tr><th scope="row">${h}</th>${cells}</tr>`;
    }).join("");
    $("matrix").innerHTML = `<caption class="visually-hidden">Probabilidade de cada placar, mandante nas linhas e visitante nas colunas</caption><thead>${head}</thead><tbody>${rows}</tbody>`;
    const rest = 1 - matrix.slice(0, SHOWN).reduce((sum, row) => sum + row.slice(0, SHOWN).reduce((inner, value) => inner + value, 0), 0);
    $("matrix-rest").textContent = `Placares com 6 gols ou mais de um lado (fora do recorte acima, mas dentro da matriz ${MAX_GOALS + 1}×${MAX_GOALS + 1}, de 0 a ${MAX_GOALS} gols): ${share(rest)}.`;
    $("example-outputs").innerHTML = [
      ["Vitória do mandante", share(summary.home)],
      ["Empate", share(summary.draw)],
      ["Vitória do visitante", share(summary.away)],
      ["Placar mais provável", `${summary.best.home}×${summary.best.away} (${share(summary.best.value)})`],
      ["Mandante sem sofrer gol (SG)", share(summary.homeCleanSheet)],
      ["Visitante sem sofrer gol (SG)", share(summary.awayCleanSheet)],
      ["Mais de 2,5 gols", share(summary.over25)],
      ["Gols esperados (média da matriz)", `${decimal(summary.homeGoals, 2)} × ${decimal(summary.awayGoals, 2)}`],
    ]
      .map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`)
      .join("");
  }

  function renderKalman() {
    const counts = [0, 1, 5, 10, 19, 38];
    const values = kalmanSd(counts);
    const top = Math.max(...values);
    $("kalman-rows").innerHTML = counts
      .map((count, index) => {
        const label = count === 0 ? "Início da temporada (depois das férias)" : `Depois de ${count} ${count === 1 ? "jogo" : "jogos"}`;
        const width = Math.round((values[index] / top) * 100);
        return `<tr><th scope="row">${label}</th><td>${decimal(values[index], 3)}</td><td class="bar-cell"><span class="bar" style="width:${width}%"></span></td></tr>`;
      })
      .join("");
    $("sog-alpha").textContent = `α = ${decimal(smoothingAlpha(3), 3)} para as feitas (meia-vida 3) e ${decimal(smoothingAlpha(8), 3)} para as sofridas (meia-vida 8)`;
    $("elo-example").textContent = `${decimal(eloExpected(0) * 100, 1)}%`;
  }

  function renderEdition(snapshot) {
    const model = snapshot.model || {};
    const nu = Number(model.goal_dispersion);
    const rho = Number(model.rho);
    if (Number.isFinite(nu) && nu > 0 && Number.isFinite(rho)) {
      params.nu = nu;
      params.rho = rho;
      params.real = true;
    }
    const seasons = Array.isArray(model.training_seasons) ? model.training_seasons : [];
    const home = Array.isArray(model.home_coefficients) ? model.home_coefficients : [];
    const away = Array.isArray(model.away_coefficients) ? model.away_coefficients : [];
    $("edition-params").innerHTML = params.real
      ? `Parâmetros reais da edição de ${esc(snapshot.reference_date)} (<code>${esc(model.model_version)}</code>): ν = ${decimal(nu, 3)}, ρ = ${decimal(rho, 3)}, treino ${esc(seasons[0])}–${esc(seasons[seasons.length - 1])}.`
      : "Edição publicada indisponível: o exemplo usa Poisson pura (ν = 1, ρ = 0).";
    if (home.length >= 1 && away.length >= 1) {
      const homeEffect = (Math.exp(home[0]) - 1) * 100;
      const awayEffect = (Math.exp(away[0]) - 1) * 100;
      $("coefficients").innerHTML = `Na edição publicada, o coeficiente de <code>elo_diff</code> (em centenas de pontos) é
        ${decimal(home[0], 3)} na regressão do mandante e ${decimal(away[0], 3)} na do visitante: 100 pontos de Elo a mais
        para o mandante multiplicam os gols esperados dele por ${decimal(Math.exp(home[0]), 3)}
        (${homeEffect >= 0 ? "+" : "−"}${decimal(Math.abs(homeEffect), 1)}%) e os do visitante por
        ${decimal(Math.exp(away[0]), 3)} (${awayEffect >= 0 ? "+" : "−"}${decimal(Math.abs(awayEffect), 1)}%), com o resto fixo.`;
    }
    if (Number.isFinite(snapshot.n_simulations)) {
      $("edition-sims").textContent = `A edição publicada usa ${Number(snapshot.n_simulations).toLocaleString("pt-BR")} simulações, semente ${snapshot.seed}, e ${Array.isArray(snapshot.scenarios) ? snapshot.scenarios.length : "–"} cenários externos.`;
    }
  }

  async function load() {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 10000) : null;
    try {
      const response = await fetch("../data/api/seasons/2026/predictions.json", { cache: "no-store", signal: controller ? controller.signal : undefined });
      const snapshot = response.ok ? await response.json() : null;
      if (snapshot && snapshot.is_synthetic !== true && snapshot.model) renderEdition(snapshot);
      else renderEdition({});
    } catch (error) {
      renderEdition({});
    } finally {
      if (timer) clearTimeout(timer);
      renderExample();
    }
  }

  function renderValidation(metrics) {
    const table = validationTable(metrics);
    const slot = $("validation-table");
    if (!table) {
      slot.innerHTML = `<p class="md-empty">Relatório de validação indisponível agora (<code>data/api/models/metrics.json</code>). Nenhum número é mostrado no lugar.</p>`;
      return;
    }
    const body = table.rows.map((row) => `<tr><th scope="row" class="left">${esc(row.label)}</th><td>${row.logLoss}</td></tr>`).join("");
    slot.innerHTML = `<table>
        <caption class="left">${esc(table.caption)}</caption>
        <thead><tr><th scope="col" class="left">Modelo</th><th scope="col">Log loss</th></tr></thead>
        <tbody>${body}</tbody>
      </table>`;
    $("validation-source").textContent = table.source ? ` (${table.source})` : "";
    if (table.rows.some((row) => PRODUCTION_ROWS.some(([key]) => key === row.key))) {
      $("validation-outside").textContent = PRODUCTION_NOTE;
    }
  }

  async function loadValidation() {
    const trackRecord = root.AIndaDaTrackRecord;
    renderValidation(trackRecord ? await trackRecord.fetchMetrics("../data/api/models/metrics.json") : null);
  }

  ["lambda-home", "lambda-away"].forEach((id) => $(id).addEventListener("input", renderExample));
  renderKalman();
  renderExample();
  load();
  loadValidation();
})(typeof window !== "undefined" ? window : globalThis);
