/* Página da final da Copa do Brasil 2026: liga o motor (final.js) ao placar da ESPN, ao controle manual, à curva da
   sessão, ao "E se sair gol agora?" e ao bloco de vagas na Libertadores 2027. */
(function () {
  "use strict";

  const copa = window.AIndaDaCopaFinal;
  const EVENT_ID = "401913106";
  const ESPN_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/bra.copa_do_brazil/scoreboard?dates=20261206";
  const KICKOFF_FALLBACK = "2026-12-06T19:00:00Z";
  const POLL_MS = 30000;
  const STALE_MS = 3 * 60 * 1000;
  const CLUBS = { palmeiras: { name: "Palmeiras", short: "PAL" }, gremio: { name: "Grêmio", short: "GRE" } };

  const $ = (selector) => document.querySelector(selector);
  const escapeHtml = (text) => String(text).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  const brasilia = (stamp, seconds = true) => new Date(stamp).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}), timeZone: "America/Sao_Paulo" });

  function pct(value) {
    if (value === 0) return "0%";
    if (value === 1) return "100%";
    if (value < 0.001) return "<0,1%";
    if (value > 0.999) return ">99,9%";
    if (value < 0.01 || value > 0.99) return `${(value * 100).toFixed(1).replace(".", ",")}%`;
    return `${Math.round(value * 100)}%`;
  }
  function pp(delta) {
    const value = Math.round(delta * 1000) / 10;
    if (Math.abs(value) < 0.1) return "0 p.p.";
    return `${value > 0 ? "+" : "−"}${Math.abs(value).toFixed(1).replace(".", ",")} p.p.`;
  }

  const state = { espn: null, manual: null, fetchedAt: null, error: "", hypothesis: null, history: [], kickoff: KICKOFF_FALLBACK };
  const current = () => state.manual || state.espn || { phase: "pre" };

  /* ---------------------------------------------------------------- Placar e probabilidade */

  function statusText(game) {
    if (game.phase === "pre") {
      const when = new Date(state.kickoff);
      return `A jogar · 06/12 · ${brasilia(when, false)}`;
    }
    if (game.phase === "ht") return "Intervalo";
    if (game.phase === "ft") return "Fim do tempo normal";
    if (game.phase === "penalties") return "Pênaltis";
    if (game.phase === "final") return "Encerrado";
    return `${game.minute}'`;
  }

  function renderScore(game) {
    const scored = game.phase !== "pre";
    $("#cf-score").innerHTML = scored
      ? `<span>${game.palmeiras}</span><span class="cf-x" aria-hidden="true">×</span><span>${game.gremio}</span>`
      : `<span class="cf-vs">VS</span>`;
    $("#cf-score").setAttribute("aria-label", scored ? `Palmeiras ${game.palmeiras}, Grêmio ${game.gremio}` : "Jogo ainda não começou");
    const live = game.phase === "live" || game.phase === "ht" || game.phase === "penalties";
    $("#cf-status").innerHTML = `${live ? '<span class="live-dot" aria-hidden="true"></span>' : ""}${escapeHtml(statusText(game))}`;
    $("#cf-status").className = `mc-badge ${live ? "is-live" : game.phase === "final" ? "is-final" : ""}`;
  }

  function renderTitle(result, game) {
    const pre = copa.MODEL.pre.titlePalmeiras;
    const p = result.title.palmeiras, g = result.title.gremio;
    $("#cf-title-pal").textContent = pct(p);
    $("#cf-title-gre").textContent = pct(g);
    $("#cf-bar-pal").style.width = `${(p * 100).toFixed(2)}%`;
    $("#cf-bar").setAttribute("aria-label", `Probabilidade de título agora: Palmeiras ${pct(p)}, Grêmio ${pct(g)}`);
    const delta = p - pre;
    $("#cf-delta-pal").textContent = game.phase === "pre" ? "pré-jogo" : pp(delta);
    $("#cf-delta-gre").textContent = game.phase === "pre" ? "pré-jogo" : pp(-delta);
    $("#cf-title-label").textContent = result.kind === "final" ? "Resultado da final" : "Probabilidade de título agora";
    const ninety = $("#cf-ninety");
    if (result.ninety) {
      ninety.hidden = false;
      const top = Math.max(result.ninety.palmeiras, result.ninety.draw, result.ninety.gremio);
      const pill = (value, label) => `<span class="mc-odd${value === top ? " is-top" : ""}"><strong>${pct(value)}</strong><span>${label}</span></span>`;
      $("#cf-ninety-odds").innerHTML = pill(result.ninety.palmeiras, "Palmeiras") + pill(result.ninety.draw, "Empate") + pill(result.ninety.gremio, "Grêmio");
      $("#cf-ninety-caption").textContent = result.kind === "pre" ? "Tempo normal · pré-jogo do modelo" : "Tempo normal · placar e tempo que falta";
    } else {
      ninety.hidden = true;
    }
  }

  /* ---------------------------------------------------------------- Curva da sessão */

  function record(result, game) {
    const value = result.title.palmeiras;
    const last = state.history[state.history.length - 1];
    if (last && Math.abs(last.value - value) < 1e-6 && last.label === statusText(game)) return;
    state.history.push({ at: Date.now(), value, label: statusText(game) });
    if (state.history.length > 400) state.history.shift();
  }

  function renderCurve() {
    const points = [{ at: null, value: copa.MODEL.pre.titlePalmeiras, label: "pré-jogo" }, ...state.history];
    const width = 320, height = 120, left = 34, right = 8, top = 8, bottom = 22;
    const x = (index) => left + (points.length === 1 ? 0 : index * (width - left - right) / (points.length - 1));
    const y = (value) => top + (1 - value) * (height - top - bottom);
    const path = points.map((point, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(point.value).toFixed(1)}`).join(" ");
    const grid = [0, 0.5, 1].map((value) => `<line x1="${left}" x2="${width - right}" y1="${y(value)}" y2="${y(value)}" class="cf-grid"/><text x="${left - 6}" y="${y(value) + 4}" text-anchor="end" class="cf-axis">${value * 100}%</text>`).join("");
    const lastPoint = points[points.length - 1];
    const firstStamp = state.history[0] ? brasilia(state.history[0].at, false) : "";
    const lastStamp = lastPoint.at ? brasilia(lastPoint.at, false) : "";
    $("#cf-curve").innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Probabilidade de título do Palmeiras nesta sessão: começou em ${pct(points[0].value)} no pré-jogo, agora ${pct(lastPoint.value)}">
      ${grid}<path d="${path}" class="cf-line"/>
      <circle cx="${x(points.length - 1)}" cy="${y(lastPoint.value)}" r="3.5" class="cf-dot"/>
      <text x="${left}" y="${height - 6}" class="cf-axis">pré-jogo${firstStamp ? ` · ${firstStamp}` : ""}</text>
      <text x="${width - right}" y="${height - 6}" text-anchor="end" class="cf-axis">${lastStamp}</text></svg>`;
  }

  /* ---------------------------------------------------------------- E se sair gol agora? */

  function renderHypothesis(game, result) {
    const box = $("#cf-whatif-result");
    const closed = game.phase === "final" || game.phase === "penalties";
    document.querySelectorAll("[data-goal]").forEach((button) => { button.disabled = closed; });
    if (!state.hypothesis || closed) {
      box.innerHTML = closed ? "O jogo já está decidido no tempo normal; não há gol a simular." : "Toque em um botão para ver o que um gol agora faria com a probabilidade de título.";
      return;
    }
    const base = game.phase === "pre" ? { phase: "live", palmeiras: 0, gremio: 0, minute: 0 } : { ...game, phase: game.phase === "ft" ? "live" : game.phase };
    const hypo = { ...base, palmeiras: base.palmeiras + state.hypothesis.palmeiras, gremio: base.gremio + state.hypothesis.gremio };
    if (hypo.phase === "ht") hypo.minute = 45;
    const after = copa.probabilities(hypo);
    const delta = after.title.palmeiras - result.title.palmeiras;
    box.innerHTML = `<p class="cf-hypo-score"><strong>Hipótese:</strong> Palmeiras ${hypo.palmeiras} × ${hypo.gremio} Grêmio${game.phase === "pre" ? " no início do jogo" : ` aos ${statusText(game)}`}</p>
      <p>Título: Palmeiras <strong>${pct(after.title.palmeiras)}</strong> (${pp(delta)}) · Grêmio <strong>${pct(after.title.gremio)}</strong> (${pp(-delta)})</p>
      <p class="note">Não é o placar real; nada é gravado.</p>`;
  }

  /* ---------------------------------------------------------------- Libertadores 2027 */

  async function renderLibertadores() {
    const box = $("#cf-lib");
    try {
      if (!window.LiveRound) throw new Error("sem motor de vagas");
      const response = await fetch("../data/api/seasons/2026/predictions.json", { cache: "no-cache" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const snapshot = await response.json();
      const names = new Map(snapshot.teams.map((team) => [team.club_id, team.name]));
      const { result } = copa.libertadoresByCupChampion(snapshot, window.LiveRound.allocateSlots, window.LiveRound.parseScenario);
      const sets = (champion) => result[champion].map((item) => new Set(item.clubs));
      const always = (champion) => sets(champion).reduce((acc, set) => new Set([...acc].filter((club) => set.has(club))));
      if (!result.palmeiras.length || !result.gremio.length) throw new Error("cenários ausentes");
      const pal = always("palmeiras"), gre = always("gremio");
      const onlyPal = [...pal].filter((club) => !gre.has(club));
      const onlyGre = [...gre].filter((club) => !pal.has(club));
      const list = (clubs) => clubs.length ? clubs.map((club) => escapeHtml(names.get(club) || club)).join(", ") : "nenhum clube a mais";
      const open = result.palmeiras.length > 1 ? ` Em ${result.palmeiras.length} cenários dos outros torneios ainda registrados no snapshot, a lista vale para todos.` : "";
      const all = (set) => [...set].map((club) => escapeHtml(names.get(club) || club)).join(", ");
      const same = !onlyPal.length && !onlyGre.length;
      box.innerHTML = `<ul class="cf-lib-list">
          <li><strong>Se o Palmeiras for campeão:</strong> ${all(pal)}${onlyPal.length ? ` (só nessa hipótese: ${list(onlyPal)})` : ""}.</li>
          <li><strong>Se o Grêmio for campeão:</strong> ${all(gre)}${onlyGre.length ? ` (só nessa hipótese: ${list(onlyGre)})` : ""}.</li>
        </ul>
        ${same ? `<p class="note">Os mesmos clubes vão à Libertadores nos dois casos; muda só quem entra pela Copa e quem entra pela tabela.</p>` : ""}
        <p class="note">Vagas pelo Art. 6º do regulamento da Série A 2026, com a tabela final e a mesma regra do resto do site.${open} Edição de ${escapeHtml(snapshot.reference_date)}.</p>`;
    } catch (error) {
      box.innerHTML = `<p class="note">Não deu para carregar as vagas agora. Elas estão em <a href="../#/classificacao">Tabela</a>.</p>`;
    }
  }

  /* ---------------------------------------------------------------- Fonte, manual e laço */

  function renderSource() {
    const parts = [];
    if (state.manual) parts.push("Placar manual (só neste aparelho)");
    else if (state.espn && state.espn.phase !== "pre") parts.push(`Fonte: ESPN · observação ${brasilia(state.espn.observedAt)}`);
    else parts.push("Fonte: ESPN");
    if (state.fetchedAt) parts.push(`consulta ${brasilia(state.fetchedAt)}`);
    const stale = !state.manual && state.fetchedAt && Date.now() - state.fetchedAt > STALE_MS;
    $("#cf-source").innerHTML = `${escapeHtml(parts.join(" · "))}${state.error ? ` <span class="cf-warning">${escapeHtml(state.error)}</span>` : ""}${stale ? ' <span class="cf-warning">Sem consulta recente.</span>' : ""}`;
  }

  function paint() {
    const game = current();
    const result = copa.probabilities(game);
    renderScore(game);
    renderTitle(result, game);
    if (game.phase !== "pre") record(result, game);
    renderCurve();
    renderHypothesis(game, result);
    renderSource();
  }

  async function poll() {
    if (document.hidden && state.fetchedAt) return;
    try {
      const response = await fetch(ESPN_URL, { cache: "no-store", headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = await response.json();
      const game = copa.fromEspn(payload, EVENT_ID);
      if (!game) throw new Error("jogo não encontrado na fonte");
      if (game.kickoff) state.kickoff = game.kickoff;
      state.espn = game;
      state.error = "";
    } catch (error) {
      state.error = "Não deu para ler o placar agora; mostrando o último válido. Tentando de novo em 30 s.";
    }
    state.fetchedAt = Date.now();
    paint();
  }

  function bindManual() {
    const form = $("#cf-manual-form");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const phase = form.elements.phase.value;
      const palmeiras = Math.max(0, Number.parseInt(form.elements.palmeiras.value, 10) || 0);
      const gremio = Math.max(0, Number.parseInt(form.elements.gremio.value, 10) || 0);
      const minute = Math.min(95, Math.max(1, Number.parseInt(form.elements.minute.value, 10) || 1));
      state.manual = phase === "pre" ? { phase: "pre" } : phase === "final"
        ? { phase: palmeiras === gremio ? "penalties" : "final", palmeiras, gremio, winner: palmeiras > gremio ? "palmeiras" : palmeiras < gremio ? "gremio" : null }
        : { phase, palmeiras, gremio, minute: phase === "ht" ? 45 : minute };
      state.manual.observedAt = Date.now();
      $("#cf-manual-reset").hidden = false;
      paint();
    });
    $("#cf-manual-reset").addEventListener("click", () => {
      state.manual = null;
      $("#cf-manual-reset").hidden = true;
      paint();
    });
  }

  function bindWhatIf() {
    document.querySelectorAll("[data-goal]").forEach((button) => button.addEventListener("click", () => {
      const hypo = state.hypothesis || { palmeiras: 0, gremio: 0 };
      hypo[button.dataset.goal] += 1;
      state.hypothesis = hypo;
      paint();
    }));
    $("#cf-whatif-reset").addEventListener("click", () => { state.hypothesis = null; paint(); });
  }

  bindManual();
  bindWhatIf();
  paint();
  renderLibertadores();
  poll();
  setInterval(poll, POLL_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
})();
