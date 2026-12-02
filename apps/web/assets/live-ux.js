(function liveUX(root) {
  "use strict";
  const FINAL_ROUND = 38;
  const FEATURE_WINDOW = 24 * 60 * 60 * 1000;
  const MAX_HISTORY = 240;
  const validProbability = (value) => Number.isFinite(value) && value >= 0 && value <= 1;
  const validRange = (value) => value && validProbability(value.min) && validProbability(value.max) && value.min <= value.max;
  const timeLabel = (value) => new Date(value).toLocaleTimeString("pt-BR", { timeZone: "America/Sao_Paulo", hour: "2-digit", minute: "2-digit" });
  const dateLabel = (value) => new Date(value).toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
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
    const byId = new Map((rows || []).filter((row) => row && (row.season === undefined || Number(row.season) === Number(snapshot.season))).map((row) => [row.match_id, row]));
    const observed = pending.map((match) => byId.get(match.match_id)).filter(Boolean);
    const live = observed.filter((row) => ["live", "ht"].includes(row.status) && !isStale(row, now)).length;
    const completed = observed.filter((row) => row.status === "finished").length;
    const starts = pending.filter((match) => byId.get(match.match_id)?.status !== "finished")
      .map((match) => Date.parse(match.kickoff_utc || "")).filter(Number.isFinite).sort((a, b) => a - b);
    const next = starts.find((start) => start > now);
    if (live) return { state: "live", live, next };
    if (completed === pending.length) return { state: "final", live: 0, next };
    if (observed.some((row) => ["live", "ht"].includes(row.status)) || starts.some((start) => start <= now) || completed) {
      return { state: "waiting", live: 0, next };
    }
    return next !== undefined && next - now <= FEATURE_WINDOW ? { state: "pre", live: 0, next } : null;
  }
  function countdown(start, now = Date.now()) {
    const seconds = Math.max(0, Math.ceil((start - now) / 1000));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds % 3600 / 60);
    return `${String(hours).padStart(2, "0")}h ${String(minutes).padStart(2, "0")}min ${String(seconds % 60).padStart(2, "0")}s`;
  }
  function bannerMarkup(presentation, favorite, escapeHtml, now = Date.now()) {
    if (!presentation) return "";
    const labels = {
      pre: ["A rodada decisiva vem aí", "Veja como os resultados mudam as chances do seu time.", "Acompanhar a rodada"],
      live: ["A rodada decisiva está acontecendo", `${presentation.live} ${presentation.live === 1 ? "jogo em andamento" : "jogos em andamento"} · acompanhe as chances.`, "Acompanhar ao vivo"],
      waiting: ["A rodada decisiva", "Aguardando placares ou novas atualizações da fonte.", "Acompanhar a rodada"],
      final: ["Últimos jogos encerrados", "Confira as projeções provisórias enquanto a edição oficial é atualizada.", "Ver resultados provisórios"],
    };
    const [title, description, action] = labels[presentation.state];
    const remaining = presentation.state === "pre" && presentation.next
      ? `<p class="decisive-countdown"><strong data-round-countdown>${countdown(presentation.next, now)}</strong><span> · início previsto ${dateLabel(presentation.next)} (Brasília)</span></p>` : "";
    const follow = favorite && presentation.state === "live" ? `Acompanhar ${favorite} ao vivo` : action;
    return `<section class="decisive-banner" aria-label="Última rodada do Brasileirão">
      <div><p class="decisive-kicker">${presentation.state === "live" ? '<span class="live-tab-dot" aria-hidden="true"></span> ' : ""}Brasileirão · Rodada ${FINAL_ROUND}</p>
      <h2>${escapeHtml(title)}</h2><p>${escapeHtml(description)}</p>${remaining}</div>
      <a class="btn-primary decisive-action" href="#/ao-vivo">${escapeHtml(follow)} ›</a>
    </section>`;
  }
  function metricRange(club, key) {
    if (!club) return null;
    if (key === "permanence") return validProbability(club.relegation) ? { min: 1 - club.relegation, max: 1 - club.relegation } : null;
    const value = club[key];
    if (validProbability(value)) return { min: value, max: value };
    return validRange(value) ? { min: value.min, max: value.max } : null;
  }
  function defaultMetric(club) {
    return ["permanence", "title", "top4", "libertadores", "sudamericana"]
      .map((key) => ({ key, range: metricRange(club, key) })).filter(({ range }) => range)
      .sort((left, right) => Math.abs((left.range.min + left.range.max) / 2 - 0.5) - Math.abs((right.range.min + right.range.max) / 2 - 0.5))[0]?.key || "permanence";
  }
  function historyKey(snapshot, round) {
    return `ainda-da:live-history:v1:${snapshot.season}:${round}:${snapshot.model?.model_version || ""}:${snapshot.data_version || snapshot.data?.version || ""}:${snapshot.generated_at || ""}`;
  }
  function loadHistory(storage, key) {
    try {
      const stored = JSON.parse(storage?.getItem(key) || "[]");
      return Array.isArray(stored) ? stored.filter((point) => Number.isFinite(point.at) && point.clubs && typeof point.clubs === "object").sort((a, b) => a.at - b.at).slice(-MAX_HISTORY) : [];
    } catch (error) { return []; }
  }
  function recordHistory(history, result, at = Date.now()) {
    if (!Number.isFinite(at) || !(result?.clubs instanceof Map)) return history;
    const last = history[history.length - 1];
    if (last && at <= last.at) return history;
    const clubs = Object.fromEntries([...result.clubs].map(([clubId, club]) => [clubId, Object.fromEntries(metrics.map(({ key }) => [key, metricRange(club, key)]))]));
    return [...history, { at, clubs }].slice(-MAX_HISTORY);
  }
  function saveHistory(storage, key, history) {
    try { storage?.setItem(key, JSON.stringify(history)); } catch (error) { /* O gráfico continua em memória. */ }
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
    if (!series.length) return '<p class="live-history-empty">A curva será preenchida após a primeira atualização válida.</p>';
    if (series.length === 1) return `<p class="live-history-empty">Primeiro registro às ${timeLabel(series[0].at)}: ${escapeHtml(valueText(series[0], pct))}. A curva começa na próxima atualização.</p>`;
    const left = 40, right = 312, top = 10, bottom = 126;
    const first = series[0], last = series[series.length - 1];
    const span = Math.max(1, last.at - first.at);
    const x = (point) => left + (right - left) * (point.at - first.at) / span;
    const y = (value) => bottom - (bottom - top) * value;
    const groups = [];
    for (const point of series) {
      const group = groups[groups.length - 1];
      if (!group || point.at - group[group.length - 1].at > 180000) groups.push([point]);
      else group.push(point);
    }
    const ranged = series.some((point) => point.max !== point.min);
    const coords = (key, points) => points.map((point) => `${x(point).toFixed(1)},${y(point[key]).toFixed(1)}`).join(" ");
    const traces = groups.map((points) => {
      if (points.length === 1) return `<circle cx="${x(points[0])}" cy="${y(points[0].min)}" r="2.5" fill="currentColor"/>${ranged ? `<line x1="${x(points[0])}" x2="${x(points[0])}" y1="${y(points[0].min)}" y2="${y(points[0].max)}" stroke="currentColor"/>` : ""}`;
      const band = ranged ? `<polygon points="${coords("min", points)} ${coords("max", [...points].reverse())}" fill="currentColor" opacity=".12"/><polyline points="${coords("max", points)}" fill="none" stroke="currentColor" stroke-width="1.5"/>` : "";
      return `${band}<polyline points="${coords("min", points)}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>`;
    }).join("");
    const ticks = [0, .25, .5, .75, 1].map((value) => `<line class="live-chart-grid" x1="${left}" x2="${right}" y1="${y(value)}" y2="${y(value)}"/><text x="${left - 5}" y="${y(value) + 3}" text-anchor="end">${value * 100}%</text>`).join("");
    const label = `${metric.label}: de ${valueText(first, pct)} às ${timeLabel(first.at)} para ${valueText(last, pct)} às ${timeLabel(last.at)}`;
    return `<svg class="live-history-chart" viewBox="0 0 320 148" role="img" aria-label="${escapeHtml(label)}" style="color:${metric.color}">
      ${ticks}${traces}<circle cx="${x(last)}" cy="${y(last.min)}" r="3" fill="currentColor"/><text x="${left}" y="144">${timeLabel(first.at)}</text><text x="${right}" y="144" text-anchor="end">${timeLabel(last.at)}</text></svg>
      ${ranged ? '<p class="note">A faixa representa os cenários dos outros torneios, não um intervalo de confiança.</p>' : ""}`;
  }
  root.AIndaDaLiveUX = { metrics, roundPresentation, countdown, bannerMarkup, metricRange, defaultMetric, historyKey, loadHistory, recordHistory, saveHistory, historySeries, valueText, chartMarkup, timeLabel };
})(typeof window !== "undefined" ? window : globalThis);

(function additions(root) {
  "use strict";
  const ux = root.AIndaDaLiveUX;
  const MIN_OUTCOME_SAMPLES = 100;
  const MAX_EVENTS = 40;
  const PREFERRED_METRICS = ["title", "top4", "permanence", "relegation"];
  const names = { scheduled: "Aguardando início", live: "Em andamento", ht: "Intervalo", finished: "Encerrado", postponed: "Adiado", cancelled: "Cancelado" };
  const isScored = (match) => Number.isInteger(match?.home_goals) && Number.isInteger(match?.away_goals);
  const scalar = (value) => Number.isFinite(value) && value >= 0 && value <= 1;
  function historyMatches(snapshot, row) {
    return row && Number(row.season) === Number(snapshot.season) &&
      row.competition === "serie-a" && row.model_version === snapshot.model?.model_version &&
      Number.isFinite(Date.parse(snapshot.generated_at)) && Date.parse(row.snapshot_generated_at) === Date.parse(snapshot.generated_at) &&
      (!snapshot.data_version || row.data_version === snapshot.data_version);
  }
  function mergeHistoryRows(previous, incoming) {
    const byId = new Map(previous.map((row) => [row.id, row]));
    for (const row of incoming) {
      if (Number.isSafeInteger(row.id) && Number.isFinite(Date.parse(row.observed_at)) && Array.isArray(row.matches)) byId.set(row.id, row);
    }
    return [...byId.values()].sort((left, right) => left.id - right.id);
  }
  function historicalRows(row) {
    return row.matches.filter((match) => ["scheduled", "live", "ht", "finished"].includes(match.status)).map((match) => ({
      ...match, season: row.season, round: row.round, updated_at: row.observed_at,
    }));
  }
  function timeline(rows, clubId = "", matches = new Map()) {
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
        const changedScore = isScored(match) && isScored(old) && (match.home_goals !== old.home_goals || match.away_goals !== old.away_goals);
        if (changedScore) {
          const corrected = row.observation_kind === "correction" || match.home_goals < old.home_goals || match.away_goals < old.away_goals;
          events.push({ at, matchId: match.match_id, type: corrected ? "correction" : "score", label: corrected ? "Correção de placar" : "Mudança de placar", score: `${match.home_goals} × ${match.away_goals}`, minute: match.minute });
        }
        if (match.status !== old.status && names[match.status]) events.push({ at, matchId: match.match_id, type: "status", label: names[match.status], score: isScored(match) ? `${match.home_goals} × ${match.away_goals}` : "", minute: match.minute });
      }
    }
    return events.slice(-MAX_EVENTS).reverse();
  }
  function radar(track, metric, matches) {
    if (!PREFERRED_METRICS.includes(metric)) return [];
    return (track || []).flatMap((entry) => {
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
      return [{ match, options, spread: sorted[sorted.length - 1].value - sorted[0].value, partial: options.length < 3 }];
    }).sort((left, right) => right.spread - left.spread);
  }
  function observationSample(rows, limit = 16) {
    if (rows.length <= limit) return rows;
    const positions = new Set([0, rows.length - 1]);
    for (let i = 1; i < limit - 1; i += 1) positions.add(Math.round(i * (rows.length - 1) / (limit - 1)));
    return [...positions].sort((a, b) => a - b).map((index) => rows[index]);
  }
  function mergeProbabilityHistory(left, right) {
    const byTime = new Map([...left, ...right].map((point) => [point.at, point]));
    return [...byTime.values()].sort((a,b) => a.at-b.at).slice(-240);
  }
  function freshness(latest, fetchedAt, error, now = Date.now()) {
    if (error) return fetchedAt ? "last_valid_cached" : "source_unavailable";
    if (!latest) return "history_unavailable";
    const stamp = Date.parse(latest.observed_at);
    if (!Number.isFinite(stamp)) return "history_unavailable";
    const statuses = latest.matches.map((match) => match.status);
    if (statuses.length && statuses.every((status) => ["scheduled", "postponed"].includes(status))) return "round_not_started";
    if (statuses.includes("finished") && statuses.every((status) => ["finished", "cancelled", "postponed"].includes(status))) return "round_finished";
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
    drawText(`BRASILEIRÃO · R${data.round}${data.synthetic ? " · DEMONSTRAÇÃO" : ""}`, 68, 190, "600 30px sans-serif", "#FF6A4D");
    drawText(data.club, 68, 325, "700 68px sans-serif", "#F7F5EF");
    drawText(data.metric, 68, 405, "600 43px sans-serif", "#B9BAB9");
    drawText(data.value, 68, 610, "800 150px sans-serif", "#F7F5EF");
    drawText(`Antes da rodada: ${data.before}`, 68, 710, "600 40px sans-serif", "#B9BAB9");
    if (data.observed) drawText(`Observação: ${data.observed}`, 68, 810, "500 32px sans-serif", "#B9BAB9");
    drawText("Estimativa provisória. Probabilidade não é certeza.", 68, 938, "500 30px sans-serif", "#F7F5EF");
    drawText("vitorbsp.github.io/aindada/", 68, 1000, "500 30px sans-serif", "#FF6A4D");
    return new Promise((resolve, reject) => canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("Não foi possível gerar o card")), "image/png"));
  }
  Object.assign(ux, { historyMatches, mergeHistoryRows, historicalRows, timeline, radar, observationSample, mergeProbabilityHistory, freshness, shareText, shareCard, MIN_OUTCOME_SAMPLES });
})(typeof window !== "undefined" ? window : globalThis);
