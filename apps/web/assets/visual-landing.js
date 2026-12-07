/* /conhecer/ — Mockup B, "Impacto por jogo da rodada" (decisão do dono, 2026-12-07).
   Mostra 1 número real da edição publicada (predictions.json) e, com a temporada em andamento, quanto cada resultado
   de 2 jogos da rodada mexe na probabilidade do clube escolhido, em p.p. O cálculo condicional roda no navegador com
   o mesmo motor da Home e do Ao vivo (LiveRound.simulate, exceção do ADR-0016), carregado só quando há jogos.
   Na entressafra, mostra como a edição final registrou título, G4 e rebaixamento, sem inventar cenário. */
(function landing(root) {
  "use strict";

  const SEASON = 2026;
  const FAVORITE_KEY = "ainda-da:meu-time:serie-a";
  const POSTPONED_AFTER_DAYS = 7;
  const MIN_SAMPLES = 300;
  const MIN_SWING = 0.01;
  const SHOWN = 2;
  const FETCH_TIMEOUT_MS = 12000;
  const ENGINE = ["../assets/simulator-logic.js", "../assets/simulator.js", "../assets/live-round.js"];
  const RACES = {
    title: { noun: "título", favorable: 1 },
    top4: { noun: "G4", favorable: 1 },
    relegation: { noun: "rebaixamento", favorable: -1 },
  };
  const ORDER = ["title", "top4", "relegation"];

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  const isProbability = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;

  /* Mesma regra do pct do app (app.js). */
  function pct(value) {
    if (value === null || value === undefined) return "–";
    if (value === 0) return "0%";
    if (value < 0.001) return "<0,1%";
    if (value < 0.01) return (value * 100).toFixed(1).replace(".", ",") + "%";
    if (value > 0.999 && value < 1) return ">99,9%";
    if (value > 0.99 && value < 1) return (value * 100).toFixed(1).replace(".", ",") + "%";
    return Math.round(value * 100) + "%";
  }

  /* Diferença de probabilidades em pontos percentuais, inteira e com sinal (− tipográfico). */
  function formatPp(delta) {
    const points = Math.round(delta * 100);
    if (points === 0) return "0 p.p.";
    return `${points > 0 ? "+" : "−"}${Math.abs(points)} p.p.`;
  }

  /* A disputa mais aberta do clube, com a regra do app (openRaceFor): maior p·(1−p); empate fica com a primeira. */
  function openRace(team) {
    const spread = (key) => (isProbability(team[key]) ? team[key] * (1 - team[key]) : -1);
    return ORDER.reduce((best, key) => (spread(key) > spread(best) + 1e-9 ? key : best), ORDER[0]);
  }

  const daysBetween = (from, to) => (new Date(to + "T12:00:00") - new Date(from + "T12:00:00")) / 86400000;

  /* A rodada em aberto: a menor com jogo agendado que não esteja adiado (mesma regra de adiamento do app). */
  function currentRound(snapshot) {
    const pending = (snapshot.matches || []).filter(
      (match) =>
        match.status === "scheduled" &&
        Number.isInteger(match.round) &&
        !(typeof match.match_date === "string" && daysBetween(match.match_date, snapshot.reference_date) > POSTPONED_AFTER_DAYS),
    );
    if (!pending.length) return null;
    const number = Math.min(...pending.map((match) => match.round));
    return { number, matches: pending.filter((match) => match.round === number) };
  }

  function defaultClub(snapshot, favorite) {
    const teams = snapshot.teams || [];
    if (favorite && teams.some((team) => team.club_id === favorite)) return favorite;
    const leader = [...teams].sort((left, right) => left.current_position - right.current_position)[0];
    return leader ? leader.club_id : "";
  }

  /* Para cada jogo acompanhado: a diferença entre a probabilidade condicionada a cada resultado e a probabilidade da
     mesma simulação sem condição. Só entram jogos com os três resultados amostrados o bastante. */
  function impactRows(track, matchesById, baseline, key) {
    if (!isProbability(baseline)) return [];
    return (track || [])
      .map((entry) => {
        const match = matchesById.get(entry.match_id);
        const outcomes = ["H", "D", "A"].map((code) => ({ code, bucket: entry.outcomes ? entry.outcomes[code] : null }));
        if (!match || outcomes.some(({ bucket }) => !bucket || bucket.n < MIN_SAMPLES || !isProbability(bucket[key]))) return null;
        const values = outcomes.map(({ code, bucket }) => ({ code, value: bucket[key], delta: bucket[key] - baseline }));
        const swing = Math.max(...values.map((item) => item.value)) - Math.min(...values.map((item) => item.value));
        return { match, outcomes: values, swing };
      })
      .filter((row) => row && row.swing >= MIN_SWING)
      .sort((left, right) => right.swing - left.swing)
      .slice(0, SHOWN);
  }

  /* Como a edição final registrou as disputas: só clubes com probabilidade exatamente 1 no arquivo publicado. */
  function finalSummary(snapshot) {
    const byPosition = [...(snapshot.teams || [])].sort((left, right) => left.current_position - right.current_position);
    return {
      champion: byPosition.find((team) => team.title === 1) || null,
      top4: byPosition.filter((team) => team.top4 === 1),
      relegated: byPosition.filter((team) => team.relegation === 1),
    };
  }

  function longDate(iso) {
    if (typeof iso !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return "";
    const [year, month, day] = iso.split("-").map(Number);
    return `${String(day).padStart(2, "0")}/${String(month).padStart(2, "0")}/${year}`;
  }

  const api = { pct, formatPp, openRace, currentRound, defaultClub, impactRows, finalSummary, longDate, MIN_SAMPLES, MIN_SWING };
  root.AIndaDaLanding = api;
  if (typeof document === "undefined") return;

  const $ = (id) => document.getElementById(id);
  let snapshot = null;
  let engine = null;
  let request = 0;

  const nameOf = (clubId) => (snapshot.teams.find((team) => team.club_id === clubId) || {}).name || clubId;
  const thousands = (value) => Number(value).toLocaleString("pt-BR");

  function failed(message) {
    $("cx-status").hidden = false;
    $("cx-status").innerHTML = message;
    $("cx-content").hidden = true;
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = () => reject(new Error("script " + src));
      document.body.append(script);
    });
  }

  function loadEngine() {
    if (!engine) {
      engine = ENGINE.reduce((chain, src) => chain.then(() => loadScript(src)), Promise.resolve()).then(() => {
        if (!root.LiveRound || typeof root.LiveRound.simulate !== "function") throw new Error("motor indisponível");
        return root.LiveRound;
      });
    }
    return engine;
  }

  function highlight(team, key) {
    const race = RACES[key];
    $("cx-highlight").innerHTML = `
      <p class="cx-hl-label">Probabilidade de ${esc(race.noun)} do ${esc(team.name)}</p>
      <p class="cx-hl-value">${esc(pct(team[key]))}</p>
      <p class="cx-hl-meta">${esc(team.current_position)}º lugar, ${esc(team.current_points)} pontos · edição de
        ${esc(longDate(snapshot.reference_date))}, ${esc(thousands(snapshot.n_simulations))} simulações</p>`;
  }

  function outcomeLabel(match, code) {
    if (code === "D") return "Empate";
    return `Vitória do ${nameOf(code === "H" ? match.home_id : match.away_id)}`;
  }

  function impactList(rows, key) {
    const favorable = RACES[key].favorable;
    return rows
      .map((row) => {
        const items = row.outcomes
          .map((item) => {
            const points = Math.round(item.delta * 100);
            const tone = points === 0 ? "" : points * favorable > 0 ? " is-good" : " is-bad";
            return `<li><span>${esc(outcomeLabel(row.match, item.code))}</span><strong class="cx-delta${tone}">${esc(formatPp(item.delta))}</strong></li>`;
          })
          .join("");
        return `<article class="cx-match">
          <div class="cx-match-head"><h3>${esc(nameOf(row.match.home_id))} × ${esc(nameOf(row.match.away_id))}</h3>
            <span class="cx-swing">Amplitude <strong>${esc(Math.round(row.swing * 100))} p.p.</strong></span></div>
          <ul class="cx-outcomes">${items}</ul>
        </article>`;
      })
      .join("");
  }

  async function renderSeason(clubId) {
    const ticket = ++request;
    const team = snapshot.teams.find((item) => item.club_id === clubId);
    const key = openRace(team);
    const round = currentRound(snapshot);
    highlight(team, key);
    $("cx-impact-title").textContent = `Rodada ${round.number}: quanto cada jogo mexe na probabilidade de ${RACES[key].noun} do ${team.name}`;
    $("cx-impact-body").innerHTML = `<p class="cx-note" role="status">Calculando no seu navegador os três resultados de cada jogo…</p>`;
    try {
      const live = await loadEngine();
      const model = live.prepare(snapshot, []);
      const result = await live.simulate(model, { track: { clubId, matchIds: round.matches.map((match) => match.match_id) } });
      if (ticket !== request) return;
      const baseline = result.clubs.get(clubId) ? result.clubs.get(clubId)[key] : null;
      const byId = new Map(snapshot.matches.map((match) => [match.match_id, match]));
      const rows = impactRows(result.track, byId, baseline, key);
      const explain = `<p class="cx-note">Diferença para a probabilidade sem condição, se o jogo terminar em cada resultado.
        Amplitude = melhor menos pior resultado. Calculado no seu navegador com ${esc(thousands(result.simulations))}
        simulações do restante do campeonato, com o mesmo motor do Ao vivo; diferenças de até 1 p.p. ficam dentro do
        ruído das simulações.</p>`;
      $("cx-impact-body").innerHTML = rows.length
        ? `<div class="cx-matches">${impactList(rows, key)}</div>${explain}`
        : `<p class="cx-note">Nenhum jogo da rodada ${esc(round.number)} muda a probabilidade de ${esc(RACES[key].noun)} do
            ${esc(team.name)} em 1 p.p. ou mais.</p>`;
    } catch (error) {
      if (ticket !== request) return;
      $("cx-impact-body").innerHTML = `<p class="cx-note">Não foi possível calcular o impacto dos jogos neste navegador.
        A probabilidade acima é a da edição publicada; a rodada completa está em <a href="../#/jogos">Jogos</a>.</p>`;
    }
  }

  function renderOffseason() {
    const summary = finalSummary(snapshot);
    const champion = summary.champion;
    $("cx-highlight").innerHTML = champion
      ? `<p class="cx-hl-label">Temporada ${esc(snapshot.season)} encerrada · ${esc(champion.name)} campeão com</p>
         <p class="cx-hl-value">${esc(champion.current_points)} <span>pontos</span></p>
         <p class="cx-hl-meta">Edição final de ${esc(longDate(snapshot.reference_date))}</p>`
      : `<p class="cx-hl-label">Temporada ${esc(snapshot.season)} sem jogos pendentes</p>
         <p class="cx-hl-meta">Edição de ${esc(longDate(snapshot.reference_date))}</p>`;
    const line = (label, teams) =>
      teams.length ? `<div><dt>${label}</dt><dd>${teams.map((team) => esc(team.name)).join(", ")}</dd></div>` : "";
    $("cx-impact-title").textContent = "Como terminaram as disputas";
    $("cx-impact-body").innerHTML = `<dl class="cx-final">
        ${champion ? line("Título", [champion]) : ""}${line("G4", summary.top4)}${line("Rebaixados", summary.relegated)}
      </dl>
      <p class="cx-note">Sem jogos restantes, não há impacto por jogo a mostrar. Quando a próxima temporada começar, este
        bloco volta a mostrar quanto cada resultado da rodada mexe na probabilidade do seu time.</p>`;
  }

  function start(data) {
    snapshot = data;
    $("cx-status").hidden = true;
    $("cx-content").hidden = false;
    if (!currentRound(snapshot)) {
      renderOffseason();
      return;
    }
    let favorite = "";
    try {
      favorite = root.localStorage.getItem(FAVORITE_KEY) || "";
    } catch (error) {
      favorite = "";
    }
    const select = $("cx-club");
    const sorted = [...snapshot.teams].sort((left, right) => left.name.localeCompare(right.name, "pt-BR"));
    select.innerHTML = sorted.map((team) => `<option value="${esc(team.club_id)}">${esc(team.name)}</option>`).join("");
    select.value = defaultClub(snapshot, favorite);
    select.addEventListener("change", () => renderSeason(select.value));
    $("cx-club-field").hidden = false;
    renderSeason(select.value);
  }

  function valid(data) {
    return (
      data &&
      data.is_synthetic !== true &&
      Array.isArray(data.teams) &&
      data.teams.length > 0 &&
      Array.isArray(data.matches) &&
      typeof data.reference_date === "string"
    );
  }

  async function load() {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS) : null;
    try {
      const response = await fetch(`../data/api/seasons/${SEASON}/predictions.json`, {
        cache: "no-store",
        signal: controller ? controller.signal : undefined,
      });
      const data = response.ok ? await response.json() : null;
      if (!valid(data)) throw new Error("edição indisponível");
      start(data);
    } catch (error) {
      failed(
        'Não conseguimos carregar a edição publicada agora. As probabilidades continuam no <a href="../#/classificacao">app</a>.',
      );
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  load();
})(typeof window !== "undefined" ? window : globalThis);
