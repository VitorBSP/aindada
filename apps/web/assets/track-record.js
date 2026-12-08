/* Calibração e desempenho do modelo (#/desempenho, card #82). Só apresenta o que já está publicado em
   data/api/models/metrics.json (backtesting walk-forward) e, quando existir, data/api/models/track-record.json
   (acerto rodada a rodada da temporada em curso, contrato em docs/methodology/track-record.md). Não recalcula
   métrica nenhuma: as únicas contas daqui são a diferença relativa entre dois números publicados e as referências
   matemáticas de "1/3 para cada desfecho" (ln 3 e 2/3). */
(function (root) {
  "use strict";

  const OUTCOMES = {
    home: { label: "Vitória do mandante", short: "Mandante", marker: "circle", color: "var(--signal)" },
    draw: { label: "Empate", short: "Empate", marker: "square", color: "var(--draw)" },
    away: { label: "Vitória do visitante", short: "Visitante", marker: "triangle", color: "var(--libertadores)" },
  };
  const SMALL_SAMPLE = 30;
  const UNIFORM = { log_loss: Math.log(3), brier: 2 / 3 };
  const TRACK_SEASON = 2027;

  const finite = (value) => typeof value === "number" && Number.isFinite(value);
  const decimal = (value, digits) =>
    value.toLocaleString("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const fixed = (value, digits = 4) => (finite(value) ? decimal(value, digits) : "–");
  const percent = (value, digits = 1) => (finite(value) ? `${decimal(value * 100, digits)}%` : "–");
  const integer = (value) => (finite(value) ? Math.round(value).toLocaleString("pt-BR") : "–");
  const range = (seasons) => (Array.isArray(seasons) && seasons.length ? `${seasons[0]}–${seasons[seasons.length - 1]}` : "");
  const isoDay = (iso) => {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return match ? `${match[3]}/${match[2]}/${match[1]}` : "";
  };

  function relativeGain(model, baseline) {
    if (!finite(model) || !finite(baseline) || baseline <= 0) return null;
    return (baseline - model) / baseline;
  }

  /* Ponto de calibração mais representativo para a frase "quando o modelo diz X%…": a faixa com mais jogos. */
  function highlightBin(bins) {
    const usable = (bins || []).filter((bin) => finite(bin.n) && bin.n >= SMALL_SAMPLE && finite(bin.mean_predicted) && finite(bin.observed_rate));
    return usable.sort((left, right) => right.n - left.n)[0] || null;
  }

  function calibrationSentence(outcomeKey, bin) {
    if (!bin) return "";
    const subject = { home: "vitória ao mandante", draw: "empate", away: "vitória ao visitante" }[outcomeKey];
    const happened = { home: "o mandante venceu", draw: "o jogo terminou empatado", away: "o visitante venceu" }[outcomeKey];
    return `Quando o modelo deu entre ${percent(bin.bin_low, 0)} e ${percent(bin.bin_high, 0)} de probabilidade de ${subject} (${integer(bin.n)} jogos, média prevista de ${percent(bin.mean_predicted)}), ${happened} em ${percent(bin.observed_rate)} deles.`;
  }

  /* Carrega o metrics.json publicado. Devolve null com 404, erro de rede, tempo esgotado, JSON inválido ou relatório
     sintético: quem chama mostra estado vazio, nunca um número no lugar. */
  async function fetchMetrics(url, fetchImpl = root.fetch, timeoutMs = 10000) {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
    try {
      const response = await fetchImpl(url, { cache: "no-store", signal: controller ? controller.signal : undefined });
      if (!response || !response.ok) return null;
      const metrics = await response.json();
      return metrics && typeof metrics === "object" && !Array.isArray(metrics) && metrics.synthetic !== true ? metrics : null;
    } catch (error) {
      return null;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  /* Uma linha de test_metrics com log loss numérico; null se não existe. */
  function testMetric(metrics, key) {
    const row = metrics && metrics.test_metrics && typeof metrics.test_metrics === "object" ? metrics.test_metrics[key] : null;
    return row && finite(row.log_loss) ? row : null;
  }

  /* Tudo o que a página mostra, já resolvido a partir do metrics.json; null se o relatório não serve. */
  function buildView(metrics, site = {}) {
    const chosen = testMetric(metrics, metrics && metrics.chosen_feature_set);
    const baseline = testMetric(metrics, "base_rate");
    if (!chosen || !baseline) return null;
    const calibration = Object.keys(OUTCOMES)
      .filter((key) => metrics.calibration && metrics.calibration[key] && Array.isArray(metrics.calibration[key].bins))
      .map((key) => ({ key, ...OUTCOMES[key], ece: metrics.calibration[key].ece, bins: metrics.calibration[key].bins }));
    const simulation = metrics.season_simulation;
    const simulationRows =
      simulation && Array.isArray(simulation.summary_by_round)
        ? simulation.summary_by_round.filter((row) => row.dynamic_ratings === Boolean(site.dynamicRatings))
        : [];
    return {
      modelVersion: metrics.model_version || "",
      sameModel: !site.modelVersion || metrics.model_version === site.modelVersion,
      generatedAt: isoDay(metrics.generated_at),
      testSeasons: range(metrics.test_seasons),
      validationSeasons: range(metrics.validation_seasons),
      nMatches: chosen.n_matches,
      chosen: { log_loss: chosen.log_loss, brier: chosen.brier },
      baseline: { log_loss: baseline.log_loss, brier: baseline.brier },
      uniform: UNIFORM,
      gain: { log_loss: relativeGain(chosen.log_loss, baseline.log_loss), brier: relativeGain(chosen.brier, baseline.brier) },
      seasons: Object.entries(metrics.test_metrics_by_season || {})
        .map(([season, values]) => ({ season: Number(season), n: values.n_matches, log_loss: values.log_loss, brier: values.brier }))
        .sort((left, right) => left.season - right.season),
      calibration,
      highlight: calibration.length ? { key: calibration[0].key, sentence: calibrationSentence(calibration[0].key, highlightBin(calibration[0].bins)) } : null,
      drawRate: metrics.draw_rate && finite(metrics.draw_rate.predicted) ? metrics.draw_rate : null,
      simulationRounds: simulationRows,
      simulationRuns: simulation ? simulation.n_simulations : null,
    };
  }

  /* Acerto rodada a rodada da temporada em curso. Estado vazio quando o arquivo não existe, é de outra
     temporada ou ainda não tem rodada com jogo encerrado: nunca mostra zero no lugar de um número inexistente. */
  function trackRecordView(document, season = TRACK_SEASON) {
    if (!document || document.season !== season || !Array.isArray(document.rounds)) return { state: "empty", season, rows: [] };
    const rows = document.rounds
      .filter((row) => row && Number.isInteger(row.round) && finite(row.n_matches) && row.n_matches > 0)
      .sort((left, right) => left.round - right.round);
    return rows.length
      ? { state: "ready", season, rows, modelVersion: document.model_version || "", generatedAt: isoDay(document.generated_at) }
      : { state: "empty", season, rows: [] };
  }

  /* Leitura da cobertura da faixa de 90% a partir dos números publicados (abaixo de 87% ou acima de 93%). */
  function coverageNote(rows) {
    const valid = rows.filter((row) => finite(row.points_interval_90_coverage));
    if (!valid.length) return "";
    const list = (items) => items.map((row) => row.round).join(items.length === 2 ? " e " : ", ");
    const below = valid.filter((row) => row.points_interval_90_coverage < 0.87);
    const above = valid.filter((row) => row.points_interval_90_coverage > 0.93);
    const parts = [];
    if (below.length) parts.push(`A partir ${below.length > 1 ? "das rodadas" : "da rodada"} ${list(below)}, ficou abaixo disso: a faixa é mais estreita do que deveria, e a incerteza real é maior do que ela sugere.`);
    if (above.length) parts.push(`A partir ${above.length > 1 ? "das rodadas" : "da rodada"} ${list(above)}, ficou acima: a faixa é mais larga do que precisaria.`);
    return parts.length ? parts.join(" ") : "Nos testes ficou perto disso.";
  }

  function markerPath(kind, centerX, centerY, radius) {
    const round = (value) => Math.round(value * 10) / 10;
    const [x, y, size] = [Number(centerX), Number(centerY), Number(radius)];
    if (![x, y, size].every(Number.isFinite)) return "";
    if (kind === "triangle") return `<path d="M${round(x)} ${round(y - size * 1.2)}L${round(x + size * 1.1)} ${round(y + size * 0.8)}L${round(x - size * 1.1)} ${round(y + size * 0.8)}Z"/>`;
    if (kind === "square") return `<rect x="${round(x - size)}" y="${round(y - size)}" width="${round(size * 2)}" height="${round(size * 2)}"/>`;
    return `<circle cx="${round(x)}" cy="${round(y)}" r="${round(size)}"/>`;
  }

  /* Diagrama de confiabilidade: x = probabilidade média prevista na faixa, y = frequência observada. */
  function calibrationChart(series) {
    const size = 320;
    const pad = { left: 58, right: 12, top: 12, bottom: 40 };
    const plot = size - pad.left - pad.right;
    const px = (value) => pad.left + value * plot;
    const py = (value) => pad.top + (1 - value) * plot;
    const ticks = [0, 0.25, 0.5, 0.75, 1];
    const grid = ticks
      .map((tick) => `<line x1="${px(0)}" x2="${px(1)}" y1="${py(tick)}" y2="${py(tick)}" class="tr-grid"/><text x="${pad.left - 8}" y="${py(tick) + 4}" text-anchor="end" class="tr-axis">${tick * 100}%</text><text x="${px(tick)}" y="${py(0) + 18}" text-anchor="middle" class="tr-axis">${tick * 100}%</text>`)
      .join("");
    const points = series
      .flatMap((outcome) =>
        outcome.bins
          .filter((bin) => finite(bin.mean_predicted) && finite(bin.observed_rate) && finite(bin.n))
          .map((bin) => {
            const radius = Math.max(3, Math.min(9, Math.sqrt(bin.n) / 3));
            const small = bin.n < SMALL_SAMPLE;
            return `<g class="tr-point" style="color:${outcome.color}" ${small ? 'fill="none" stroke="currentColor" stroke-width="1.5"' : 'fill="currentColor"'}>${markerPath(outcome.marker, px(bin.mean_predicted), py(bin.observed_rate), radius)}</g>`;
          }),
      )
      .join("");
    const label = `Diagrama de calibração: probabilidade prevista no eixo horizontal e frequência observada no eixo vertical, para ${series.map((item) => item.label.toLowerCase()).join(", ")}. Pontos perto da diagonal indicam boa calibração.`;
    return `<svg class="tr-chart" viewBox="0 0 ${size} ${size}" role="img" aria-label="${label}">
      ${grid}
      <line x1="${px(0)}" y1="${py(0)}" x2="${px(1)}" y2="${py(1)}" class="tr-diagonal"/>
      ${points}
      <text x="${px(0.5)}" y="${size - 4}" text-anchor="middle" class="tr-axis-title">Probabilidade prevista</text>
      <text transform="rotate(-90)" x="${-py(0.5)}" y="14" text-anchor="middle" class="tr-axis-title">Frequência observada</text>
    </svg>`;
  }

  function legend(series) {
    const swatch = (outcome) =>
      `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" style="color:${outcome.color}" fill="currentColor">${markerPath(outcome.marker, 8, 8, 5)}</svg>`;
    return `<ul class="tr-legend">${series.map((outcome) => `<li>${swatch(outcome)}${outcome.label}</li>`).join("")}<li><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="5" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>Vazado: menos de ${SMALL_SAMPLE} jogos</li></ul>`;
  }

  function calibrationTable(outcome, escapeHtml) {
    const rows = outcome.bins
      .map((bin) => `<tr><td class="left">${percent(bin.bin_low, 0)} a ${percent(bin.bin_high, 0)}</td><td>${integer(bin.n)}</td><td>${percent(bin.mean_predicted)}</td><td>${percent(bin.observed_rate)}</td><td>${bin.n < SMALL_SAMPLE ? "amostra pequena" : ""}</td></tr>`)
      .join("");
    return `<details class="tr-details"><summary>${escapeHtml(outcome.label)} · erro médio de calibração ${finite(outcome.ece) ? `${decimal(outcome.ece * 100, 1)} p.p.` : "–"}</summary>
      <div class="table-scroll"><table><thead><tr><th class="left">Faixa prevista</th><th>Jogos</th><th>Previsto (média)</th><th>Aconteceu</th><th></th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
  }

  function trackRecordSection(track) {
    if (track.state !== "ready") {
      return `<div class="tr-empty" role="status"><p><strong>Ainda não há rodadas de ${track.season} avaliadas.</strong> Quando a temporada começar, cada rodada encerrada aparece aqui com o log loss e o Brier das probabilidades publicadas antes dos jogos, ao lado da taxa-base.</p><p class="note">Até lá, esta parte fica vazia de propósito: não mostramos zero no lugar de um número que ainda não existe.</p></div>`;
    }
    const rows = track.rows
      .map((row) => `<tr><td class="left">Rodada ${row.round}${row.partial ? " (parcial)" : ""}</td><td>${isoDay(row.reference_date) || "–"}</td><td>${integer(row.n_matches)}</td><td>${fixed(row.log_loss)}</td><td>${fixed(row.baseline_log_loss)}</td><td>${fixed(row.brier)}</td><td>${fixed(row.baseline_brier)}</td></tr>`)
      .join("");
    return `<div class="table-scroll"><table><thead><tr><th class="left">Rodada</th><th>Data</th><th>Jogos</th><th>Log loss</th><th>Taxa-base</th><th>Brier</th><th>Taxa-base</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="note">Modelo ${track.modelVersion || "–"}${track.generatedAt ? ` · atualizado em ${track.generatedAt}` : ""}. Probabilidades congeladas antes de cada jogo; valores menores são melhores.</p>`;
  }

  function render(main, { metrics, snapshot, trackRecord, escapeHtml }) {
    const view = buildView(metrics, {
      modelVersion: snapshot && snapshot.model ? snapshot.model.model_version : "",
      dynamicRatings: Boolean(snapshot && snapshot.dynamic_ratings),
    });
    const track = trackRecordView(trackRecord);
    const header = `<span class="kicker">Transparência</span>
      <h1>Calibração e desempenho do modelo</h1>
      <p class="lede">Como o modelo se saiu quando foi testado em temporadas que ele não tinha visto, e quanto dá para confiar nas porcentagens. Probabilidade não é certeza: medir isso é a forma honesta de mostrar o quanto ela vale.</p>
      <p><a class="block-link" href="modelo/">Por dentro do modelo: variáveis, validação e o que descartamos ›</a></p>`;
    if (!view) {
      main.innerHTML = `${header}<div class="tr-empty" role="status"><p>O relatório de testes do modelo não está disponível agora. Nenhum número é mostrado no lugar dele.</p></div>
        <h2>Acerto rodada a rodada em ${track.season}</h2>${trackRecordSection(track)}`;
      return;
    }
    const gain = (value) => (value === null ? "" : value > 0 ? `${decimal(value * 100, 1)}% menor que a taxa-base` : "não ficou abaixo da taxa-base");
    const card = (title, metricKey, digits, explanation) => `<article class="tr-card">
        <h3>${title}</h3>
        <p class="tr-value">${fixed(view.chosen[metricKey], digits)}</p>
        <p class="tr-compare">Taxa-base: ${fixed(view.baseline[metricKey], digits)} · ${gain(view.gain[metricKey])}</p>
        <p class="tr-explain">${explanation}</p>
      </article>`;
    const seasonRows = view.seasons
      .map((row) => `<tr><td class="left">${row.season}</td><td>${integer(row.n)}</td><td>${fixed(row.log_loss)}</td><td>${fixed(row.brier)}</td></tr>`)
      .join("");
    const simulationRows = view.simulationRounds
      .map((row) => `<tr><td class="left">Rodada ${row.round}</td><td>${finite(row.points_mae) ? decimal(row.points_mae, 1) : "–"}</td><td>${percent(row.points_interval_90_coverage)}</td><td>${fixed(row.title_brier, 3)}</td><td>${fixed(row.top4_brier, 3)}</td><td>${fixed(row.relegation_brier, 3)}</td></tr>`)
      .join("");
    main.innerHTML = `${header}
      ${view.sameModel ? "" : `<div class="warning">Este relatório é da versão ${escapeHtml(view.modelVersion)} do modelo, e o site usa outra versão. Os números de teste da versão em uso ainda não foram publicados.</div>`}
      <p class="note">Modelo ${escapeHtml(view.modelVersion)} · relatório gerado em ${view.generatedAt} · ${integer(view.nMatches)} jogos de teste (${view.testSeasons}) · <a href="#/metodologia">Como calculamos</a></p>

      <h2>Como o teste foi feito</h2>
      <p>Cada temporada de teste (${view.testSeasons}) foi prevista só com as temporadas anteriores, como se estivéssemos no começo dela. O modelo nunca viu os jogos em que foi avaliado. As escolhas de ajuste foram feitas antes, em outras temporadas (${view.validationSeasons}). Esse método se chama <em>walk-forward</em> e evita que informação do futuro vaze para a previsão.</p>
      <p>A comparação principal é com a <strong>taxa-base</strong>: dar a todo jogo as mesmas probabilidades de vitória do mandante, empate e vitória do visitante, iguais às frequências das temporadas anteriores. Um modelo só serve se fizer melhor do que isso.</p>

      <h2>Acerto das probabilidades jogo a jogo</h2>
      <div class="tr-cards">
        ${card("Log loss", "log_loss", 4, `Mede a surpresa: quanto menor a probabilidade que o modelo deu ao resultado que aconteceu, maior a punição. Menor é melhor. Dar 1/3 para cada desfecho daria ${fixed(view.uniform.log_loss)}.`)}
        ${card("Brier", "brier", 4, `Distância entre as probabilidades e o que aconteceu (1 para o resultado real, 0 para os outros), somada nos três desfechos. 0 seria acertar tudo com 100%. Dar 1/3 para cada desfecho daria ${fixed(view.uniform.brier)}.`)}
      </div>
      <p class="note">Futebol tem muito acaso: nenhum modelo chega perto de 0. A diferença entre modelos honestos costuma estar na segunda ou terceira casa decimal.</p>
      ${view.drawRate ? `<p>Empates: o modelo previu ${percent(view.drawRate.predicted)} dos jogos empatados em média, e ${percent(view.drawRate.observed)} terminaram empatados.</p>` : ""}
      ${seasonRows ? `<h3>Temporada a temporada</h3><div class="table-scroll"><table><thead><tr><th class="left">Temporada</th><th>Jogos</th><th>Log loss</th><th>Brier</th></tr></thead><tbody>${seasonRows}</tbody></table></div><p class="note">Modelo escolhido. Valores menores são melhores; a variação entre temporadas mostra o quanto o acaso pesa.</p>` : ""}

      ${view.calibration.length ? `<h2>Calibração: quando o modelo diz 70%, acontece cerca de 70% das vezes?</h2>
      <p>Juntamos os jogos de teste em faixas pela probabilidade prevista e conferimos com que frequência o desfecho aconteceu. Se o modelo estiver bem calibrado, os pontos ficam perto da diagonal.</p>
      ${view.highlight && view.highlight.sentence ? `<p class="tr-highlight">${view.highlight.sentence}</p>` : ""}
      <figure class="tr-figure">${calibrationChart(view.calibration)}<figcaption>${legend(view.calibration)}</figcaption></figure>
      <p class="note">Erro médio de calibração: distância média, em pontos percentuais (p.p.), entre o previsto e o observado, pesada pelo número de jogos de cada faixa. Faixas com poucos jogos oscilam muito e não dizem muito.</p>
      ${view.calibration.map((outcome) => calibrationTable(outcome, escapeHtml)).join("")}` : ""}

      ${simulationRows ? `<h2>Projeção da temporada</h2>
      <p>Também refizemos temporadas de teste a partir de rodadas intermediárias, com ${integer(view.simulationRuns)} simulações cada e o mesmo modo de simulação usado no site, e comparamos com a tabela final.</p>
      <div class="table-scroll"><table><thead><tr><th class="left">A partir da</th><th>Erro médio de pontos</th><th>Final dentro da faixa de 90%</th><th>Brier título</th><th>Brier G4</th><th>Brier rebaixamento</th></tr></thead><tbody>${simulationRows}</tbody></table></div>
      <p class="note">A faixa provável de pontos é onde terminam 90% das simulações. Se ela estivesse certa, a pontuação final cairia dentro dela 90% das vezes. ${coverageNote(view.simulationRounds)}</p>` : ""}

      <h2>Acerto rodada a rodada em ${track.season}</h2>
      ${trackRecordSection(track)}

      <h2>Limitações</h2>
      <ul>
        <li>Os números acima vêm de temporadas passadas (${view.testSeasons}). Eles indicam o comportamento esperado, não garantem o desempenho deste ano.</li>
        <li>Calibração boa não quer dizer acertar o resultado: um jogo com 45% de vitória do mandante termina sem vitória do mandante na maioria das vezes, e isso é coerente com a previsão.</li>
        <li>0% e 100% são estimativas da simulação, não impossibilidade nem garantia.</li>
        <li>O modelo não conhece lesões, suspensões, troca de treinador nem rodízio por outras competições.</li>
      </ul>`;
  }

  root.AIndaDaTrackRecord = { fetchMetrics, testMetric, buildView, trackRecordView, coverageNote, calibrationSentence, highlightBin, calibrationChart, render, relativeGain, SMALL_SAMPLE, TRACK_SEASON };
})(typeof window !== "undefined" ? window : globalThis);
