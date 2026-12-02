(function liveUX(root) {
  "use strict";
  const FINAL_ROUND = 38;
  const FEATURE_WINDOW = 24 * 60 * 60 * 1000;
  const MAX_HISTORY = 240;
  const validProbability = (value) => Number.isFinite(value) && value >= 0 && value <= 1;
  const validRange = (value) =>
    value && validProbability(value.min) && validProbability(value.max) && value.min <= value.max;
  const timeLabel = (value) =>
    new Date(value).toLocaleTimeString("pt-BR", { timeZone: "America/Sao_Paulo", hour: "2-digit", minute: "2-digit" });
  const dateLabel = (value) =>
    new Date(value).toLocaleString("pt-BR", {
      timeZone: "America/Sao_Paulo",
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  const metrics = Object.freeze([
    { key: "permanence", label: "Permanência", color: "var(--positive)" },
    { key: "title", label: "Título", color: "var(--ink)" },
    { key: "top4", label: "G4", color: "var(--libertadores)" },
    { key: "libertadores", label: "Libertadores", color: "var(--libertadores)" },
    { key: "sudamericana", label: "Sul-Americana", color: "var(--sudamericana)" },
    { key: "relegation", label: "Rebaixamento", color: "var(--danger)" },
  ]);
  function roundPresentation(snapshot, rows, now = Date.now(), isStale = () => false) {
    if (!snapshot || !Array.isArray(snapshot.matches)) return null;
    const matches = snapshot.matches.filter((match) => match.round === FINAL_ROUND && match.status !== "cancelled");
    const pending = matches.filter((match) => match.status !== "finished");
    if (!pending.length) return null;
    const byId = new Map(
      (rows || [])
        .filter((row) => row && (row.season === undefined || Number(row.season) === Number(snapshot.season)))
        .map((row) => [row.match_id, row]),
    );
    const observed = pending.map((match) => byId.get(match.match_id)).filter(Boolean);
    const live = observed.filter((row) => ["live", "ht"].includes(row.status) && !isStale(row, now)).length;
    const completed = observed.filter((row) => row.status === "finished").length;
    const starts = pending
      .filter((match) => byId.get(match.match_id)?.status !== "finished")
      .map((match) => Date.parse(match.kickoff_utc || ""))
      .filter(Number.isFinite)
      .sort((a, b) => a - b);
    const next = starts.find((start) => start > now);
    if (live) return { state: "live", live, next };
    if (completed === pending.length) return { state: "final", live: 0, next };
    if (
      observed.some((row) => ["live", "ht"].includes(row.status)) ||
      starts.some((start) => start <= now) ||
      completed
    ) {
      return { state: "waiting", live: 0, next };
    }
    return next !== undefined && next - now <= FEATURE_WINDOW ? { state: "pre", live: 0, next } : null;
  }
  function countdown(start, now = Date.now()) {
    const seconds = Math.max(0, Math.ceil((start - now) / 1000));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    return `${String(hours).padStart(2, "0")}h ${String(minutes).padStart(2, "0")}min ${String(seconds % 60).padStart(2, "0")}s`;
  }
  function bannerMarkup(presentation, favorite, escapeHtml, now = Date.now()) {
    if (!presentation) return "";
    const labels = {
      pre: [
        "A rodada decisiva vem aí",
        "Veja como os resultados mudam as probabilidades do seu time.",
        "Acompanhar a rodada",
      ],
      live: [
        "A rodada decisiva está acontecendo",
        `${presentation.live} ${presentation.live === 1 ? "jogo em andamento" : "jogos em andamento"} · acompanhe as probabilidades.`,
        "Acompanhar ao vivo",
      ],
      waiting: ["A rodada decisiva", "Aguardando placares ou novas atualizações da fonte.", "Acompanhar a rodada"],
      final: [
        "Últimos jogos encerrados",
        "Confira as projeções provisórias enquanto a edição oficial é atualizada.",
        "Ver resultados provisórios",
      ],
    };
    const [title, description, action] = labels[presentation.state];
    const remaining =
      presentation.state === "pre" && presentation.next
        ? `<p class="decisive-countdown"><strong data-round-countdown>${countdown(presentation.next, now)}</strong><span> · início previsto ${dateLabel(presentation.next)} (Brasília)</span></p>`
        : "";
    const follow = favorite && presentation.state === "live" ? `Acompanhar ${favorite} ao vivo` : action;
    return `<section class="decisive-banner" aria-label="Última rodada do Brasileirão">
      <div><p class="decisive-kicker">${presentation.state === "live" ? '<span class="live-tab-dot" aria-hidden="true"></span> ' : ""}Brasileirão · Rodada ${FINAL_ROUND}</p>
      <h2>${escapeHtml(title)}</h2><p>${escapeHtml(description)}</p>${remaining}</div>
      <a class="btn-primary decisive-action" href="#/ao-vivo">${escapeHtml(follow)} ›</a>
    </section>`;
  }
  function metricRange(club, key) {
    if (!club) return null;
    if (key === "permanence")
      return validProbability(club.relegation) ? { min: 1 - club.relegation, max: 1 - club.relegation } : null;
    const value = club[key];
    if (validProbability(value)) return { min: value, max: value };
    return validRange(value) ? { min: value.min, max: value.max } : null;
  }
  function defaultMetric(club) {
    return (
      ["permanence", "title", "top4", "libertadores", "sudamericana"]
        .map((key) => ({ key, range: metricRange(club, key) }))
        .filter(({ range }) => range)
        .sort(
          (left, right) =>
            Math.abs((left.range.min + left.range.max) / 2 - 0.5) -
            Math.abs((right.range.min + right.range.max) / 2 - 0.5),
        )[0]?.key || "permanence"
    );
  }
  function historyKey(snapshot, round) {
    return `ainda-da:live-history:v1:${snapshot.season}:${round}:${snapshot.model?.model_version || ""}:${snapshot.data_version || snapshot.data?.version || ""}:${snapshot.generated_at || ""}`;
  }
  function loadHistory(storage, key) {
    try {
      const stored = JSON.parse(storage?.getItem(key) || "[]");
      return Array.isArray(stored)
        ? stored
            .filter((point) => Number.isFinite(point.at) && point.clubs && typeof point.clubs === "object")
            .sort((a, b) => a.at - b.at)
            .slice(-MAX_HISTORY)
        : [];
    } catch (error) {
      return [];
    }
  }
  function recordHistory(history, result, at = Date.now()) {
    if (!Number.isFinite(at) || !(result?.clubs instanceof Map)) return history;
    const last = history[history.length - 1];
    if (last && at <= last.at) return history;
    const clubs = Object.fromEntries(
      [...result.clubs].map(([clubId, club]) => [
        clubId,
        Object.fromEntries(metrics.map(({ key }) => [key, metricRange(club, key)])),
      ]),
    );
    return [...history, { at, clubs }].slice(-MAX_HISTORY);
  }
  function saveHistory(storage, key, history) {
    try {
      storage?.setItem(key, JSON.stringify(history));
    } catch (error) {
      /* O gráfico continua em memória. */
    }
  }
  function historySeries(history, clubId, metric) {
    return history.flatMap((point) => {
      const range = point.clubs?.[clubId]?.[metric];
      return Number.isFinite(point.at) && validRange(range) ? [{ at: point.at, ...range }] : [];
    });
  }
  function valueText(range, pct) {
    if (!range) return "–";
    return range.max - range.min < 0.000001 ? pct(range.min) : `${pct(range.min)} – ${pct(range.max)}`;
  }
  function chartMarkup(series, metric, pct, escapeHtml) {
    if (!series.length)
      return '<p class="live-history-empty">A curva será preenchida após a primeira atualização válida.</p>';
    if (series.length === 1)
      return `<p class="live-history-empty">Primeiro registro às ${timeLabel(series[0].at)}: ${escapeHtml(valueText(series[0], pct))}. A curva começa na próxima atualização.</p>`;
    const left = 40,
      right = 312,
      top = 10,
      bottom = 126;
    const first = series[0],
      last = series[series.length - 1];
    const span = Math.max(1, last.at - first.at);
    const x = (point) => left + ((right - left) * (point.at - first.at)) / span;
    const y = (value) => bottom - (bottom - top) * value;
    const groups = [];
    for (const point of series) {
      const group = groups[groups.length - 1];
      if (!group || point.at - group[group.length - 1].at > 180000) groups.push([point]);
      else group.push(point);
    }
    const ranged = series.some((point) => point.max !== point.min);
    const coords = (key, points) =>
      points.map((point) => `${x(point).toFixed(1)},${y(point[key]).toFixed(1)}`).join(" ");
    const traces = groups
      .map((points) => {
        if (points.length === 1)
          return `<circle cx="${x(points[0])}" cy="${y(points[0].min)}" r="2.5" fill="currentColor"/>${ranged ? `<line x1="${x(points[0])}" x2="${x(points[0])}" y1="${y(points[0].min)}" y2="${y(points[0].max)}" stroke="currentColor"/>` : ""}`;
        const band = ranged
          ? `<polygon points="${coords("min", points)} ${coords("max", [...points].reverse())}" fill="currentColor" opacity=".12"/><polyline points="${coords("max", points)}" fill="none" stroke="currentColor" stroke-width="1.5"/>`
          : "";
        return `${band}<polyline points="${coords("min", points)}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>`;
      })
      .join("");
    const ticks = [0, 0.25, 0.5, 0.75, 1]
      .map(
        (value) =>
          `<line class="live-chart-grid" x1="${left}" x2="${right}" y1="${y(value)}" y2="${y(value)}"/><text x="${left - 5}" y="${y(value) + 3}" text-anchor="end">${value * 100}%</text>`,
      )
      .join("");
    const label = `${metric.label}: de ${valueText(first, pct)} às ${timeLabel(first.at)} para ${valueText(last, pct)} às ${timeLabel(last.at)}`;
    return `<svg class="live-history-chart" viewBox="0 0 320 148" role="img" aria-label="${escapeHtml(label)}" style="color:${metric.color}">
      ${ticks}${traces}<circle cx="${x(last)}" cy="${y(last.min)}" r="3" fill="currentColor"/><text x="${left}" y="144">${timeLabel(first.at)}</text><text x="${right}" y="144" text-anchor="end">${timeLabel(last.at)}</text></svg>
      ${ranged ? '<p class="note">A faixa representa os cenários dos outros torneios, não um intervalo de confiança.</p>' : ""}`;
  }
  root.AIndaDaLiveUX = {
    metrics,
    roundPresentation,
    countdown,
    bannerMarkup,
    metricRange,
    defaultMetric,
    historyKey,
    loadHistory,
    recordHistory,
    saveHistory,
    historySeries,
    valueText,
    chartMarkup,
    timeLabel,
  };
})(typeof window !== "undefined" ? window : globalThis);

(function additions(root) {
  "use strict";
  const ux = root.AIndaDaLiveUX;
  const MIN_OUTCOME_SAMPLES = 100;
  const MAX_EVENTS = 40;
  const PREFERRED_METRICS = ["title", "top4", "permanence", "relegation"];
  const names = {
    scheduled: "Aguardando início",
    live: "Em andamento",
    ht: "Intervalo",
    finished: "Encerrado",
    postponed: "Adiado",
    cancelled: "Cancelado",
  };
  const isScored = (match) => Number.isInteger(match?.home_goals) && Number.isInteger(match?.away_goals);
  const scalar = (value) => Number.isFinite(value) && value >= 0 && value <= 1;
  function historyMatches(snapshot, row) {
    return (
      row &&
      Number(row.season) === Number(snapshot.season) &&
      row.competition === "serie-a" &&
      row.model_version === snapshot.model?.model_version &&
      Number.isFinite(Date.parse(snapshot.generated_at)) &&
      Date.parse(row.snapshot_generated_at) === Date.parse(snapshot.generated_at) &&
      (!snapshot.data_version || row.data_version === snapshot.data_version)
    );
  }
  function mergeHistoryRows(previous, incoming) {
    const byId = new Map(previous.map((row) => [row.id, row]));
    for (const row of incoming) {
      if (Number.isSafeInteger(row.id) && Number.isFinite(Date.parse(row.observed_at)) && Array.isArray(row.matches))
        byId.set(row.id, row);
    }
    return [...byId.values()].sort((left, right) => left.id - right.id);
  }
  function historicalRows(row) {
    return row.matches
      .filter((match) => ["scheduled", "live", "ht", "finished"].includes(match.status))
      .map((match) => ({
        ...match,
        season: row.season,
        round: row.round,
        updated_at: row.observed_at,
      }));
  }
  function timeline(rows, clubId = "", matches = new Map(), limit = MAX_EVENTS) {
    const events = [];
    const previous = new Map();
    for (const row of rows) {
      const at = Date.parse(row.observed_at);
      if (!Number.isFinite(at)) continue;
      for (const match of row.matches || []) {
        const old = previous.get(match.match_id);
        previous.set(match.match_id, match);
        const metadata = matches.get(match.match_id);
        if (clubId && (!metadata || ![metadata.home_id, metadata.away_id].includes(clubId))) continue;
        if (!old) continue;
        const changedScore =
          isScored(match) &&
          isScored(old) &&
          (match.home_goals !== old.home_goals || match.away_goals !== old.away_goals);
        if (changedScore) {
          const corrected =
            row.observation_kind === "correction" ||
            match.home_goals < old.home_goals ||
            match.away_goals < old.away_goals;
          events.push({
            at,
            matchId: match.match_id,
            type: corrected ? "correction" : "score",
            label: corrected ? "Correção de placar" : "Mudança de placar",
            score: `${match.home_goals} × ${match.away_goals}`,
            minute: match.minute,
          });
        }
        if (match.status !== old.status && names[match.status])
          events.push({
            at,
            matchId: match.match_id,
            type: "status",
            label: names[match.status],
            score: isScored(match) ? `${match.home_goals} × ${match.away_goals}` : "",
            minute: match.minute,
          });
      }
    }
    return events.reverse().slice(0, limit);
  }
  function radar(track, metric, matches) {
    if (!PREFERRED_METRICS.includes(metric)) return [];
    return (track || [])
      .flatMap((entry) => {
        const match = matches.get(entry.match_id);
        if (!match) return [];
        const options = ["H", "D", "A"].flatMap((outcome) => {
          const bucket = entry.outcomes?.[outcome];
          const key = metric === "permanence" ? "relegation" : metric;
          if (!bucket || bucket.n < MIN_OUTCOME_SAMPLES || !scalar(bucket[key])) return [];
          return [{ outcome, n: bucket.n, value: metric === "permanence" ? 1 - bucket[key] : bucket[key] }];
        });
        if (options.length < 2) return [];
        const sorted = [...options].sort((a, b) => a.value - b.value);
        return [
          { match, options, spread: sorted[sorted.length - 1].value - sorted[0].value, partial: options.length < 3 },
        ];
      })
      .sort((left, right) => right.spread - left.spread);
  }
  function observationSample(rows, limit = 16) {
    if (rows.length <= limit) return rows;
    const positions = new Set([0, rows.length - 1]);
    for (let i = 1; i < limit - 1; i += 1) positions.add(Math.round((i * (rows.length - 1)) / (limit - 1)));
    return [...positions].sort((a, b) => a - b).map((index) => rows[index]);
  }
  function mergeProbabilityHistory(left, right) {
    const byTime = new Map([...left, ...right].map((point) => [point.at, point]));
    return [...byTime.values()].sort((a, b) => a.at - b.at).slice(-240);
  }
  function freshness(latest, fetchedAt, error, now = Date.now()) {
    if (error) return fetchedAt ? "last_valid_cached" : "source_unavailable";
    if (!latest) return "history_unavailable";
    const stamp = Date.parse(latest.observed_at);
    if (!Number.isFinite(stamp)) return "history_unavailable";
    const statuses = latest.matches.map((match) => match.status);
    if (statuses.length && statuses.every((status) => ["scheduled", "postponed"].includes(status)))
      return "round_not_started";
    if (
      statuses.includes("finished") &&
      statuses.every((status) => ["finished", "cancelled", "postponed"].includes(status))
    )
      return "round_finished";
    return now - stamp > 180000 ? "connected_stale_scores" : "connected_fresh";
  }
  function shareText({ club, metric, value, before, observed, round, url, synthetic = false }) {
    return `${synthetic ? "DEMONSTRAÇÃO · dados fictícios\n" : ""}AInda dá? · Brasileirão · R${round}\n${club} · ${metric}: ${value}\nAntes da rodada: ${before}\n${observed ? `Observação: ${observed}\n` : ""}Estimativa provisória, não é certeza.\n${url}`;
  }
  function shareCard(document, data) {
    const canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 1080;
    const ctx = canvas.getContext("2d");
    if (!ctx) return Promise.reject(new Error("Canvas indisponível"));
    const drawText = (value, x, y, font, color) => {
      ctx.fillStyle = color;
      ctx.font = font;
      ctx.fillText(value, x, y, 944);
    };
    ctx.fillStyle = "#17191C";
    ctx.fillRect(0, 0, 1080, 1080);
    drawText("AInda dá?", 68, 116, "800 70px sans-serif", "#F7F5EF");
    drawText(
      `BRASILEIRÃO · R${data.round}${data.synthetic ? " · DEMONSTRAÇÃO" : ""}`,
      68,
      190,
      "600 30px sans-serif",
      "#FF6A4D",
    );
    drawText(data.club, 68, 325, "700 68px sans-serif", "#F7F5EF");
    drawText(data.metric, 68, 405, "600 43px sans-serif", "#B9BAB9");
    drawText(data.value, 68, 610, "800 150px sans-serif", "#F7F5EF");
    drawText(`Antes da rodada: ${data.before}`, 68, 710, "600 40px sans-serif", "#B9BAB9");
    if (data.observed) drawText(`Observação: ${data.observed}`, 68, 810, "500 32px sans-serif", "#B9BAB9");
    drawText("Estimativa provisória. Probabilidade não é certeza.", 68, 938, "500 30px sans-serif", "#F7F5EF");
    drawText("vitorbsp.github.io/aindada/", 68, 1000, "500 30px sans-serif", "#FF6A4D");
    return new Promise((resolve, reject) =>
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Não foi possível gerar o card"))), "image/png"),
    );
  }
  Object.assign(ux, {
    historyMatches,
    mergeHistoryRows,
    historicalRows,
    timeline,
    radar,
    observationSample,
    mergeProbabilityHistory,
    freshness,
    shareText,
    shareCard,
    MIN_OUTCOME_SAMPLES,
  });
})(typeof window !== "undefined" ? window : globalThis);

(function advanced(root) {
  "use strict";
  const ux = root.AIndaDaLiveUX;
  function conditionDistribution(distribution, outcome) {
    if (!distribution || !Array.isArray(distribution.cells) || !(distribution.total > 0)) return null;
    if (!outcome) return { ...distribution, mass: 1 };
    if (!["H", "D", "A"].includes(outcome)) throw new RangeError("Desfecho inválido");
    let previous = 0,
      total = 0;
    const cells = [];
    for (const [cumulative, home, away] of distribution.cells) {
      const mass = cumulative - previous;
      previous = cumulative;
      const actual = home > away ? "H" : home < away ? "A" : "D";
      if (actual === outcome && mass > 0) {
        total += mass;
        cells.push([total, home, away]);
      }
    }
    if (total <= 0) return null;
    return { cells, total, mass: total / distribution.total };
  }
  function selectedConditions(items, requested) {
    const byId = new Map(items.map((item) => [item.match.match_id, item]));
    const conditions = {};
    for (const [matchId, outcome] of Object.entries(requested || {})) {
      if (!outcome) continue;
      const item = byId.get(matchId);
      if (!item || item.state === "finished" || !["H", "D", "A"].includes(outcome))
        throw new RangeError("O cenário contém partida indisponível ou desfecho inválido.");
      conditions[matchId] = outcome;
    }
    return conditions;
  }
  function needs(track, metric, matches, clubId) {
    const unfavorable = metric === "relegation";
    return ux
      .radar(track, metric, matches)
      .filter((item) => item.spread >= 0.01)
      .map((item) => {
        const sorted = [...item.options].sort((left, right) =>
          unfavorable ? left.value - right.value : right.value - left.value,
        );
        return {
          ...item,
          own: [item.match.home_id, item.match.away_id].includes(clubId),
          best: sorted[0],
          worst: sorted[sorted.length - 1],
        };
      })
      .sort((left, right) => Number(right.own) - Number(left.own) || right.spread - left.spread);
  }
  function replayObservations(history, snapshot, round) {
    return history
      .filter((row) => row.round === round && ux.historyMatches(snapshot, row))
      .sort((left, right) => left.id - right.id);
  }
  function openDialog(document, { id, title, content, onReady }) {
    const existing = document.getElementById(id);
    if (existing) existing.remove();
    const opener = document.activeElement;
    const dialog = document.createElement("dialog");
    dialog.id = id;
    dialog.className = "live-dialog";
    dialog.setAttribute("aria-labelledby", id + "-title");
    const panel = document.createElement("div");
    panel.className = "live-dialog-panel";
    const heading = document.createElement("h2");
    heading.id = id + "-title";
    heading.textContent = title;
    const header = document.createElement("div");
    header.className = "live-dialog-head";
    const close = document.createElement("button");
    close.className = "live-refresh";
    close.type = "button";
    close.textContent = "Fechar";
    close.addEventListener("click", () => dialog.close());
    header.append(heading, close);
    const body = document.createElement("div");
    body.className = "live-dialog-body";
    body.innerHTML = content;
    panel.append(header, body);
    dialog.append(panel);
    document.body.append(dialog);
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener(
      "close",
      () => {
        dialog.remove();
        if (opener?.isConnected) opener.focus({ preventScroll: true });
      },
      { once: true },
    );
    if (onReady) onReady(dialog);
    dialog.showModal();
    return dialog;
  }
  const methodology = [
    [
      "Por que as probabilidades mudam?",
      "O modelo simula os jogos restantes. Nos jogos em andamento, o placar observado é mantido e os gols futuros seguem uma distribuição de Poisson com intensidade proporcional ao tempo restante. Não usamos uma projeção de placar como resultado confirmado.",
    ],
    [
      "O que significa 0% ou 100%?",
      "São estimativas de Monte Carlo. Com 20 mil simulações independentes, o erro-padrão amostral máximo é cerca de 0,35 ponto percentual; isso não inclui erro do modelo. Um evento não observado nas simulações não é necessariamente impossível.",
    ],
    [
      "Por que algumas probabilidades aparecem como intervalo?",
      "As vagas continentais dependem de cenários dos outros torneios. Os extremos representam o menor e o maior valor entre cenários; não são intervalo de confiança nem média ponderada.",
    ],
    [
      "Qual é a referência temporal?",
      "O horário de observação é o do monitor. O horário da consulta é o do navegador. O histórico reconstruído usa a edição compatível do modelo, e lacunas não significam ausência de acontecimentos.",
    ],
    [
      "O que o simulador e o radar mostram?",
      "O simulador restringe os sorteios aos desfechos escolhidos, preservando o placar parcial e as partidas encerradas. O radar mostra probabilidades condicionais por jogo, não causalidade nem condições matemáticas necessárias ou suficientes.",
    ],
  ];
  Object.assign(ux, { conditionDistribution, selectedConditions, needs, replayObservations, openDialog, methodology });
})(typeof window !== "undefined" ? window : globalThis);

(function refinement(root) {
  "use strict";
  const ux = root.AIndaDaLiveUX;
  const editorialThreshold = 0.05;
  const z = 1.96;

  function wilson(option) {
    const n = option.n;
    const p = option.value;
    if (!Number.isFinite(n) || n <= 0 || !Number.isFinite(p) || p < 0 || p > 1) return null;
    const correction = (z * z) / n;
    const center = (p + correction / 2) / (1 + correction);
    const radius = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / (1 + correction);
    return { min: Math.max(0, center - radius), max: Math.min(1, center + radius) };
  }

  function guidance(track, metric, matches, clubId) {
    const down = metric === "relegation";
    return ux
      .radar(track, metric, matches)
      .map((item) => {
        const options = item.options
          .map((option) => ({ ...option, interval: wilson(option) }))
          .filter((option) => option.interval);
        const ordered = [...options].sort((a, b) => (down ? a.value - b.value : b.value - a.value));
        const best = ordered[0];
        const worst = ordered[ordered.length - 1];
        const favorable = ordered.filter((option) =>
          down ? option.interval.min <= best.interval.max : option.interval.max >= best.interval.min,
        );
        const separated = down ? best.interval.max < worst.interval.min : best.interval.min > worst.interval.max;
        const own = [item.match.home_id, item.match.away_id].includes(clubId);
        return {
          ...item,
          options,
          best,
          favorable,
          own,
          separated,
          highlighted: separated && item.spread >= editorialThreshold,
        };
      })
      .sort((left, right) => right.spread - left.spread);
  }

  function roundPhase(items) {
    if (!items?.length) return "empty";
    if (items.every((item) => item.state === "finished")) return "final";
    if (items.every((item) => item.state === "scheduled")) return "pre";
    return "active";
  }

  function standingsWindow(rows, selected, metric, limit = 6) {
    const ordered = [...rows].sort((a, b) => a.position - b.position);
    if (ordered.length <= limit) return ordered;
    const boundary =
      {
        title: 1,
        top4: 4,
        libertadores: 5,
        sudamericana: 11,
        permanence: ordered.length - 4 + 1,
        relegation: ordered.length - 4 + 1,
      }[metric] || 1;
    const start = Math.max(0, Math.min(ordered.length - limit, boundary - Math.ceil(limit / 2)));
    const window = ordered.slice(start, start + limit);
    const own = ordered.find((row) => row.club_id === selected);
    if (own && !window.some((row) => row.club_id === selected)) {
      window[own.position < window[0].position ? 0 : window.length - 1] = own;
    }
    return window.sort((a, b) => a.position - b.position);
  }

  function precisePercent(value) {
    if (!Number.isFinite(value) || value < 0 || value > 1) return "–";
    if (value > 0 && value < 0.001) return "<0,1%";
    if (value < 1 && value > 0.999) return ">99,9%";
    return (value * 100).toFixed(1).replace(".", ",") + "%";
  }

  function timelineMessage(events, available, phase, filtered) {
    if (events.length) return "";
    if (!available) return "Histórico indisponível no momento.";
    if (filtered) return "Nenhum acontecimento observado para este clube.";
    if (phase === "pre") return "Aguardando o início dos jogos.";
    return "Nenhuma mudança registrada até agora.";
  }

  Object.assign(ux, { wilson, guidance, roundPhase, standingsWindow, precisePercent, timelineMessage });
})(typeof window !== "undefined" ? window : globalThis);
