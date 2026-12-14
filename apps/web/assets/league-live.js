/* Ao vivo das ligas europeias (#/ao-vivo em /la-liga/ e /premier-league/), pedido do dono em 2026-11-30.
   Lê o forecast.json publicado e os placares de `live_round_scores` (Supabase, migrações 0007 e 0009, coluna
   `competition`) e recalcula no navegador a tabela de agora e as chances de cada zona do regulamento (título, vagas,
   queda). O forecast publicado continua o oficial; aqui é uma leitura provisória enquanto a rodada acontece.
   - Jogo ao vivo: placar atual + gols que faltam, Poisson com os gols esperados do modelo × tempo que resta.
   - Jogo que não começou: Poisson com os gols esperados do modelo.
   - Desempate: pontos, saldo e gols pró; o confronto direto não está no forecast, então o que sobra é sorteado. */
(function (root) {
  "use strict";

  const LIVE_STATUSES = new Set(["live", "ht"]);
  const KNOWN_STATUSES = new Set(["scheduled", "live", "ht", "finished"]);
  const SIMULATIONS = 20000;
  const CHUNK = 2000;
  const SEED = 2026;
  const POLL_MS = 15000;
  const MATCH_MINUTES = 95;
  const MIN_REMAINING_FRACTION = 0.01;
  const MAX_EXTRA_GOALS = 10;
  const HALF_TIME_MINUTE = 45;
  const MAX_CLOCK_DRIFT = 20;
  const FIRST_HALF_CAP = 48;
  const SECOND_HALF_CAP = 95;
  const STALE_LIVE_MINUTES = 40;

  /* ---------------------------------------------------------------- Cálculo (sem DOM, testado no Node) */

  function mulberry32(seed) {
    let value = seed >>> 0;
    return function random() {
      value = (value + 0x6d2b79f5) >>> 0;
      let mixed = value;
      mixed = Math.imul(mixed ^ (mixed >>> 15), mixed | 1);
      mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
      return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
    };
  }

  function poissonPmf(rate, maximum) {
    const values = [Math.exp(-rate)];
    for (let goals = 1; goals <= maximum; goals += 1) values.push(values[goals - 1] * rate / goals);
    return values;
  }

  const remainingFraction = (minute) => Math.max(MIN_REMAINING_FRACTION, (MATCH_MINUTES - Math.min(minute, MATCH_MINUTES)) / MATCH_MINUTES);

  /* Placar final como distribuição {cells: [[acumulado, mandante, visitante]], total}. */
  function distribution(match, start) {
    const rateHome = Math.max(0, match.expected_home_goals);
    const rateAway = Math.max(0, match.expected_away_goals);
    // live-model.js decide a variante (flag; padrão "atual", igual à conta linear). Sem ele, a conta de sempre.
    const model = root.AIndaDaLiveModel;
    const fraction = start ? remainingFraction(start.status === "ht" ? HALF_TIME_MINUTE : start.minute || 0) : 1;
    const left = start && model
      ? model.remainingRates(rateHome, rateAway, { minute: start.status === "ht" ? HALF_TIME_MINUTE : start.minute || 0, status: start.status, redsHome: start.homeReds, redsAway: start.awayReds, added: start.added })
      : { home: rateHome * fraction, away: rateAway * fraction };
    const home = poissonPmf(left.home, MAX_EXTRA_GOALS);
    const away = poissonPmf(left.away, MAX_EXTRA_GOALS);
    const baseHome = start ? start.homeGoals : 0;
    const baseAway = start ? start.awayGoals : 0;
    const cells = [];
    let total = 0;
    home.forEach((homeProbability, homeGoals) => away.forEach((awayProbability, awayGoals) => {
      const probability = homeProbability * awayProbability;
      if (probability > 0) { total += probability; cells.push([total, baseHome + homeGoals, baseAway + awayGoals]); }
    }));
    return { cells, total };
  }

  function draw(dist, random) {
    const target = random() * dist.total;
    let low = 0;
    let high = dist.cells.length - 1;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (dist.cells[middle][0] < target) low = middle + 1; else high = middle;
    }
    return [dist.cells[low][1], dist.cells[low][2]];
  }

  function outcomeChances(dist) {
    const chances = { H: 0, D: 0, A: 0 };
    let previous = 0;
    dist.cells.forEach(([cumulative, home, away]) => {
      chances[home > away ? "H" : home < away ? "A" : "D"] += cumulative - previous;
      previous = cumulative;
    });
    return { H: chances.H / dist.total, D: chances.D / dist.total, A: chances.A / dist.total };
  }

  function isStaleRow(row, now = Date.now()) {
    const updated = Date.parse(row.updated_at || "");
    return !Number.isNaN(updated) && now - updated > STALE_LIVE_MINUTES * 60000;
  }

  /* Acréscimo conhecido (H011d, migração 0012): só com `?modelo-ao-vivo=h011c`, minuto 45 ou 90 e `added_minute`
     inteiro. Aí o minuto fica no 45/90 e o relógio anda no k; sem isso, tudo como antes. */
  const STOPPAGE_BASES = new Set([45, 90]);
  const MAX_ADDED_MINUTE = 15;
  function knowsStoppage(row) {
    const model = root.AIndaDaLiveModel;
    if (!model || model.variantFromFlag() !== "h011c") return false;
    return Number.isInteger(row.added_minute) && row.added_minute >= 0 && STOPPAGE_BASES.has(row.minute);
  }

  function clockAdded(row, now) {
    if (!knowsStoppage(row)) return null;
    const updated = Date.parse(row.updated_at || "");
    if (Number.isNaN(updated)) return Math.min(row.added_minute, MAX_ADDED_MINUTE);
    const elapsed = Math.max(0, Math.floor((now - updated) / 60000));
    return Math.min(row.added_minute + Math.min(elapsed, MAX_CLOCK_DRIFT), MAX_ADDED_MINUTE);
  }

  function clockMinute(row, now) {
    if (!Number.isInteger(row.minute)) return null;
    if (knowsStoppage(row)) return row.minute;
    const updated = Date.parse(row.updated_at || "");
    if (Number.isNaN(updated)) return row.minute;
    const elapsed = Math.max(0, Math.floor((now - updated) / 60000));
    const cap = row.minute <= HALF_TIME_MINUTE ? FIRST_HALF_CAP : SECOND_HALF_CAP;
    return Math.max(row.minute, Math.min(row.minute + Math.min(elapsed, MAX_CLOCK_DRIFT), cap));
  }

  function validRow(row) {
    if (!row || typeof row.match_id !== "string" || !KNOWN_STATUSES.has(row.status)) return false;
    if (row.status === "scheduled") return true;
    return Number.isInteger(row.home_goals) && Number.isInteger(row.away_goals) && row.home_goals >= 0 && row.away_goals >= 0;
  }

  /* Junta o forecast e os placares. A rodada mostrada é a que tem mais jogos com placar ao vivo; sem nenhum, a próxima. */
  function prepare(data, liveRows, now = Date.now()) {
    const remaining = data.remaining.filter((match) => match.status !== "cancelled");
    const known = new Map(remaining.map((match) => [match.match_id, match]));
    const rows = new Map();
    let ignored = 0;
    (liveRows || []).forEach((row) => {
      if (!validRow(row) || !known.has(row.match_id)) { ignored += 1; return; }
      rows.set(row.match_id, row);
    });
    const counts = new Map();
    remaining.forEach((match) => {
      const row = rows.get(match.match_id);
      if (row && row.status !== "scheduled" && Number.isInteger(match.round)) counts.set(match.round, (counts.get(match.round) || 0) + 1);
    });
    const rounds = remaining.map((match) => match.round).filter(Number.isInteger);
    const round = counts.size
      ? [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0] - right[0])[0][0]
      : rounds.length ? Math.min(...rounds) : null;
    const items = remaining.map((match) => {
      const row = rows.get(match.match_id);
      if (!row || row.status === "scheduled") return { match, state: "scheduled", homeGoals: null, awayGoals: null, minute: null, stale: false, updatedAt: null };
      const stale = LIVE_STATUSES.has(row.status) && isStaleRow(row, now);
      const minute = row.status === "live" ? clockMinute(row, now) : Number.isInteger(row.minute) ? row.minute : null;
      const added = row.status === "live" ? clockAdded(row, now) : null;
      // Expulsões (migração 0011): opcionais; ausentes ficam null e a conta trata como 0.
      const homeReds = Number.isInteger(row.home_red_cards) ? row.home_red_cards : null;
      const awayReds = Number.isInteger(row.away_red_cards) ? row.away_red_cards : null;
      return { match, state: row.status, homeGoals: row.home_goals, awayGoals: row.away_goals, minute, homeReds, awayReds, added, stale, updatedAt: row.updated_at };
    });
    // Ao vivo primeiro (o sem atualização logo depois), quem ainda vai jogar por horário e os encerrados por último.
    const group = (item) => (LIVE_STATUSES.has(item.state) ? (item.stale ? 1 : 0) : item.state === "scheduled" ? 2 : 3);
    const when = (item) => Date.parse(item.match.kickoff_utc || `${item.match.match_date}T23:59:00Z`) || Number.MAX_SAFE_INTEGER;
    const roundItems = items.filter((item) => item.match.round === round || item.state !== "scheduled")
      .sort((left, right) => group(left) - group(right) || when(left) - when(right));
    const live = roundItems.filter((item) => LIVE_STATUSES.has(item.state) && !item.stale).length;
    const scored = roundItems.filter((item) => item.state !== "scheduled").length;
    return { data, round, items, roundItems, live, scored, ignored };
  }

  function blankRow(team) {
    return { club_id: team.club_id, points: team.points, played: team.played, wins: team.wins, goals_for: team.goals_for, goals_against: team.goals_against };
  }

  function addResult(rows, homeId, awayId, homeGoals, awayGoals) {
    const home = rows.get(homeId), away = rows.get(awayId);
    home.played += 1; away.played += 1;
    home.goals_for += homeGoals; home.goals_against += awayGoals;
    away.goals_for += awayGoals; away.goals_against += homeGoals;
    if (homeGoals > awayGoals) { home.points += 3; home.wins += 1; } else if (homeGoals < awayGoals) { away.points += 3; away.wins += 1; } else { home.points += 1; away.points += 1; }
  }

  const compare = (left, right) => right.points - left.points || (right.goals_for - right.goals_against) - (left.goals_for - left.goals_against)
    || right.goals_for - left.goals_for;

  /* Tabela "como está agora": a do forecast mais os placares de agora (parcial conta como se o jogo acabasse assim). */
  function tableNow(model) {
    const rows = new Map(model.data.teams.map((team) => [team.club_id, blankRow(team)]));
    model.items.filter((item) => item.state !== "scheduled")
      .forEach((item) => addResult(rows, item.match.home_id, item.match.away_id, item.homeGoals, item.awayGoals));
    const before = new Map(model.data.teams.map((team) => [team.club_id, team.position]));
    const names = new Map(model.data.teams.map((team) => [team.club_id, team.name]));
    return [...rows.values()]
      .sort((left, right) => compare(left, right) || String(names.get(left.club_id)).localeCompare(String(names.get(right.club_id)), "pt-BR"))
      .map((row, index) => ({ ...row, position: index + 1, before: before.get(row.club_id) }));
  }

  /* Monte Carlo do que falta. Com `baseline`, todo jogo volta ao início (chances antes dos placares de agora). */
  async function simulate(model, options = {}) {
    const { data } = model;
    const simulations = options.simulations || SIMULATIONS;
    const random = mulberry32(options.seed === undefined ? SEED : options.seed);
    const clubIds = data.teams.map((team) => team.club_id);
    const size = clubIds.length;
    const index = new Map(clubIds.map((clubId, position) => [clubId, position]));
    const basePoints = new Float64Array(size), baseDiff = new Float64Array(size), baseScored = new Float64Array(size);
    data.teams.forEach((team, position) => { basePoints[position] = team.points; baseDiff[position] = team.goals_for - team.goals_against; baseScored[position] = team.goals_for; });
    const draws = [];
    model.items.forEach((item) => {
      if (!options.baseline && item.state === "finished") {
        const h = index.get(item.match.home_id), a = index.get(item.match.away_id);
        const hg = item.homeGoals, ag = item.awayGoals;
        basePoints[h] += hg > ag ? 3 : hg === ag ? 1 : 0; basePoints[a] += ag > hg ? 3 : hg === ag ? 1 : 0;
        baseDiff[h] += hg - ag; baseDiff[a] += ag - hg; baseScored[h] += hg; baseScored[a] += ag;
        return;
      }
      const start = !options.baseline && LIVE_STATUSES.has(item.state) ? { status: item.state, minute: item.minute, homeGoals: item.homeGoals, awayGoals: item.awayGoals, homeReds: item.homeReds, awayReds: item.awayReds, added: item.added } : null;
      draws.push({ home: index.get(item.match.home_id), away: index.get(item.match.away_id), dist: distribution(item.match, start) });
    });
    const zones = data.zones.map((zone) => ({ id: zone.zone_id, first: zone.first, last: zone.last }));
    const tally = clubIds.map(() => new Float64Array(zones.length));
    const points = new Float64Array(size), diff = new Float64Array(size), scored = new Float64Array(size), luck = new Float64Array(size);
    const order = Array.from({ length: size }, (unused, club) => club);
    for (let simulation = 0; simulation < simulations; simulation += 1) {
      points.set(basePoints); diff.set(baseDiff); scored.set(baseScored);
      for (const item of draws) {
        const [hg, ag] = draw(item.dist, random);
        points[item.home] += hg > ag ? 3 : hg === ag ? 1 : 0; points[item.away] += ag > hg ? 3 : hg === ag ? 1 : 0;
        diff[item.home] += hg - ag; diff[item.away] += ag - hg; scored[item.home] += hg; scored[item.away] += ag;
      }
      for (let club = 0; club < size; club += 1) luck[club] = random();
      order.sort((left, right) => points[right] - points[left] || diff[right] - diff[left] || scored[right] - scored[left] || luck[left] - luck[right]);
      order.forEach((club, position) => {
        zones.forEach((zone, zoneIndex) => { if (position + 1 >= zone.first && position + 1 <= zone.last) tally[club][zoneIndex] += 1; });
      });
      if (options.yieldEvery !== false && simulation % CHUNK === CHUNK - 1) await new Promise((resolve) => setTimeout(resolve));
    }
    const result = new Map();
    clubIds.forEach((clubId, club) => {
      result.set(clubId, Object.fromEntries(zones.map((zone, zoneIndex) => [zone.id, tally[club][zoneIndex] / simulations])));
    });
    return { simulations, clubs: result };
  }

  /* ---------------------------------------------------------------- Página */

  const config = () => root.AINDA_DA_SIMULATOR || {};

  async function fetchLiveRows(competition, season) {
    const { supabaseUrl, supabaseAnonKey } = config();
    if (!supabaseUrl || !supabaseAnonKey) throw new Error("sem servidor");
    const query = `competition=eq.${encodeURIComponent(competition)}&season=eq.${encodeURIComponent(season)}&select=*`;
    const response = await fetch(`${supabaseUrl.replace(/\/$/, "")}/rest/v1/live_round_scores?${query}`, {
      cache: "no-store", headers: { apikey: supabaseAnonKey, Authorization: `Bearer ${supabaseAnonKey}`, Accept: "application/json" },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const rows = await response.json();
    if (!Array.isArray(rows)) throw new Error("resposta inesperada");
    return rows;
  }

  const brasiliaTime = (stamp, withSeconds = true) => new Date(stamp).toLocaleTimeString("pt-BR", {
    hour: "2-digit", minute: "2-digit", ...(withSeconds ? { second: "2-digit" } : {}), timeZone: "America/Sao_Paulo",
  });

  let active = null;

  /* Ao vivo na aba (D-055): `data-live-count` no <html> acende a pílula "Ao vivo" do menu (mobile-nav.js). */
  function setTab(model) {
    if (model && model.live > 0) document.documentElement.dataset.liveCount = String(model.live);
    else delete document.documentElement.dataset.liveCount;
  }

  /* Em qualquer aba do site: a cada minuto, com a página visível, enquanto algum jogo pode estar rolando. */
  const TAB_POLL_MS = 60000;
  const PLAY_WINDOW_MS = 3 * 60 * 60 * 1000;
  function mayBePlaying(data, now = Date.now()) {
    return data.remaining.some((match) => {
      const kickoff = Date.parse(match.kickoff_utc || "");
      return !Number.isNaN(kickoff) && now >= kickoff - 15 * 60000 && now <= kickoff + PLAY_WINDOW_MS;
    });
  }
  function watchTab(data) {
    const tick = async () => {
      if (document.hidden || !mayBePlaying(data)) return;
      try { setTab(prepare(data, await fetchLiveRows(data.competition, data.season))); } catch (error) { /* sem rede: a pílula fica como estava */ }
    };
    tick();
    setInterval(tick, TAB_POLL_MS);
  }

  function route(S) {
    const { escapeHtml, pct } = S;
    const KIND_CLASS = { title: "prob-title", up: "prob-lib", down: "prob-danger" };

    function render() {
      return `<section class="ll" aria-labelledby="ll-title">
        <h1 class="race-heading" id="ll-title">Ao vivo</h1>
        <p class="ll-lede">Os placares entram na tabela na hora e as probabilidades de cada zona são recalculadas aqui no seu navegador.</p>
        <div class="ll-toolbar"><span class="ll-stamp" id="ll-stamp" aria-live="polite">Buscando os placares…</span>
          <div class="ll-head-actions"><button type="button" class="ll-refresh" data-open-live-tv>Modo TV</button><button type="button" class="ll-refresh" id="ll-refresh">Atualizar agora</button></div></div>
        <div id="ll-body" aria-busy="true"><div class="skeleton-page"><span class="skeleton sk-card"></span><span class="skeleton sk-card"></span></div></div>
        <p class="note ll-method">Provisório: o oficial continua sendo a edição publicada. Jogo em andamento termina no sorteio com o placar atual mais os gols que faltam (Poisson com os gols esperados do modelo, proporcional ao tempo que resta, ${MATCH_MINUTES} minutos com acréscimos); jogo que não começou usa os gols esperados do modelo. ${SIMULATIONS.toLocaleString("pt-BR")} simulações com semente fixa. Desempate aproximado: pontos, saldo e gols pró; o confronto direto não está nesta conta. As variações comparam com o mesmo cálculo sem os placares de agora.</p>
      </section>`;
    }

    function after(data, main) {
      if (active) active.stop();
      const body = main.querySelector("#ll-body");
      const stamp = main.querySelector("#ll-stamp");
      const button = main.querySelector("#ll-refresh");
      const controller = { stopped: false, signature: null, baseline: null, run: 0, rows: [], updatedAt: null, error: "", refreshing: false, result: null };
      active = controller;
      controller.stop = () => { controller.stopped = true; controller.tv?.dispose(); clearInterval(controller.timer); document.removeEventListener("visibilitychange", controller.onVisibility); };
      const zones = data.zones;
      const tvMetrics = zones.map((zone) => ({ key: zone.zone_id, label: zone.label, first: zone.first, last: zone.last, kind: zone.kind, color: zone.kind === "down" ? "--danger" : zone.kind === "title" ? "--title" : "--libertadores" }));
      const relegation = zones.find((zone) => zone.kind === "down");
      if (relegation) tvMetrics.push({ key: "permanence", label: "Permanência", first: relegation.first, last: relegation.last, kind: "up", color: "--positive" });
      const getRange = (club, key) => key === "permanence" && relegation && Number.isFinite(club?.[relegation.zone_id]) ? 1 - club[relegation.zone_id] : club?.[key];
      /* Disputa mais indefinida do clube na edição publicada (mais perto de 50%); o líder não abre em "Permanência >99,9%". */
      const openestMetric = (team) => tvMetrics
        .map((metric) => ({ key: metric.key, value: metric.key === "permanence" ? 1 - team?.zones?.[relegation?.zone_id] : team?.zones?.[metric.key] }))
        .filter(({ value }) => Number.isFinite(value))
        .sort((left, right) => Math.abs(left.value - 0.5) - Math.abs(right.value - 0.5))[0]?.key || "";
      const favorite = () => { try { return root.localStorage.getItem(`ainda-da:meu-time:${data.competition}`) || ""; } catch (error) { return ""; } };
      controller.tv = root.AIndaDaLiveTV?.create({ document, host: main, competition: data.competition_name, teams: data.teams, metrics: tvMetrics, escapeHtml, pct, crest: S.crest,
        getRange, selectedClub: favorite, selectedMetric: () => openestMetric(data.teams.find((team) => team.club_id === favorite()) || data.teams[0]), referenceLabel: "Referência da edição publicada" });


      function badge(item) {
        if (item.state === "finished") return `<span class="mc-badge is-final">Fim · provisório</span>`;
        if (item.stale) return `<span class="mc-badge is-alert">Sem atualização desde ${brasiliaTime(item.updatedAt, false)}</span>`;
        if (item.state === "ht") return `<span class="mc-badge is-live is-ht"><span class="live-dot" aria-hidden="true"></span>Intervalo</span>`;
        if (item.state === "live") {
          const label = item.minute === null ? "Ao vivo" : `${item.minute}'`;
          return `<span class="mc-badge is-live" aria-label="Ao vivo${item.minute === null ? "" : `, ${item.minute} minutos`}"><span class="live-dot" aria-hidden="true"></span>${label}</span>`;
        }
        return "";
      }

      function kickoffText(match) {
        const stampText = match.kickoff_utc || `${match.match_date}T12:00:00Z`;
        const day = new Date(stampText).toLocaleDateString("pt-BR", { timeZone: "America/Sao_Paulo", weekday: "short", day: "2-digit", month: "2-digit" }).replace(".", "").replace(",", "");
        return match.kickoff_utc ? `${day} ${brasiliaTime(match.kickoff_utc, false)}` : day;
      }

      function card(item) {
        const { match } = item;
        const scoredGame = item.state !== "scheduled";
        const center = scoredGame
          ? `<div class="mc-result"><span class="mc-center">${item.homeGoals} × ${item.awayGoals}</span>${badge(item)}</div>`
          : `<span class="mc-center is-vs">VS</span>`;
        let odds = "";
        if (item.state !== "finished") {
          const isLive = LIVE_STATUSES.has(item.state);
          const chances = outcomeChances(distribution(match, isLive ? { status: item.state, minute: item.minute, homeGoals: item.homeGoals, awayGoals: item.awayGoals, homeReds: item.homeReds, awayReds: item.awayReds, added: item.added } : null));
          const top = Math.max(chances.H, chances.D, chances.A);
          const pill = (value, label) => `<span class="mc-odd${value === top ? " is-top" : ""}"><strong>${pct(value)}</strong><span>${escapeHtml(label)}</span></span>`;
          odds = `<p class="mc-caption">${isLive ? "Probabilidade de agora (placar e tempo que falta)" : "Probabilidade do modelo"}</p>
            <div class="mc-odds">${pill(chances.H, S.shortOf(match.home_id))}${pill(chances.D, "Empate")}${pill(chances.A, S.shortOf(match.away_id))}</div>`;
        }
        const side = (clubId) => `<span class="mc-team">${S.crest(clubId, 38)}<span class="mc-team-name">${escapeHtml(S.shortOf(clubId))}</span></span>`;
        return `<li class="mc live-mc is-${item.state}">
          <div class="mc-top"><span>${match.round ? `R${match.round} · ` : ""}${escapeHtml(kickoffText(match))}</span></div>
          <div class="mc-teams" aria-label="${escapeHtml(S.nameOf(match.home_id))} ${scoredGame ? `${item.homeGoals} a ${item.awayGoals}` : "contra"} ${escapeHtml(S.nameOf(match.away_id))}">${side(match.home_id)}${center}${side(match.away_id)}</div>
          ${odds}</li>`;
      }

      function movement(row) {
        if (row.before === undefined || row.before === row.position) return `<span class="live-move same" aria-label="mesma posição">=</span>`;
        const up = row.before > row.position;
        const steps = Math.abs(row.before - row.position);
        return `<span class="live-move ${up ? "up" : "down"}" aria-label="${up ? "subiu" : "caiu"} ${steps}">${up ? "▲" : "▼"}${steps}</span>`;
      }

      function delta(now, before, inverse) {
        if (before === undefined) return "";
        const change = now - before;
        if (Math.abs(change) < 0.01) return "";
        const good = inverse ? change < 0 : change > 0;
        return `<span class="live-delta ${good ? "change-up" : "change-down"}">${change > 0 ? "+" : "−"}${Math.round(Math.abs(change) * 100)}</span>`;
      }

      const zoneRowClass = (position) => {
        const zone = zones.find((item) => item.kind !== "title" && position >= item.first && position <= item.last);
        return zone ? (zone.kind === "down" ? "zone-z4" : "zone-lib") : "";
      };

      function tableHtml(rows, result, baseline) {
        const head = zones.map((zone) => `<th scope="col">${escapeHtml(zone.label)}</th>`).join("");
        const cells = (clubId) => zones.map((zone) => {
          if (!result) return `<td>…</td>`;
          const value = result.clubs.get(clubId)[zone.zone_id];
          const before = baseline ? baseline.clubs.get(clubId)[zone.zone_id] : undefined;
          return `<td><span class="prob ${KIND_CLASS[zone.kind] || ""}" style="--p:${Math.min(1, value)}">${pct(value)}</span>${delta(value, before, zone.kind === "down")}</td>`;
        }).join("");
        return `<div class="ll-table-wrap"><table class="live-table ll-table">
          <caption class="visually-hidden">Tabela e probabilidades com os placares de agora</caption>
          <thead><tr><th scope="col">#</th><th scope="col" class="left">Clube</th><th scope="col">Pts</th><th scope="col">SG</th>${head}</tr></thead>
          <tbody>${rows.map((row) => `<tr class="${zoneRowClass(row.position)}">
            <td class="pos"><span>${row.position}</span> ${movement(row)}</td>
            <td class="left club">${S.crest(row.club_id, 18)} <span class="ll-name-long">${escapeHtml(S.nameOf(row.club_id))}</span><span class="ll-name-short" aria-hidden="true">${escapeHtml(S.shortOf(row.club_id))}</span></td>
            <td><strong>${row.points}</strong></td><td>${row.goals_for - row.goals_against}</td>${cells(row.club_id)}</tr>`).join("")}</tbody>
        </table></div>`;
      }

      async function paint(model) {
        const run = ++controller.run;
        const rows = tableNow(model);
        const ended = model.roundItems.filter((item) => item.state === "finished").length;
        const waiting = model.roundItems.filter((item) => item.state === "scheduled").length;
        const tally = [model.live ? `${model.live} ao vivo` : "", ended ? `${ended} ${ended === 1 ? "encerrado" : "encerrados"}` : "", waiting ? `${waiting} a jogar` : ""].filter(Boolean).join(" · ");
        const title = main.querySelector("#ll-title");
        if (title) title.textContent = model.round ? `Ao vivo · R${model.round}` : "Ao vivo";
        const notices = [];
        if (!model.live) notices.push(`<p class="live-empty" role="status"><strong>Sem jogos ao vivo no momento.</strong> ${model.scored ? "A tabela abaixo já tem os placares que ainda não estão na edição publicada." : "Quando a bola rolar, os placares aparecem aqui sozinhos (a página confere a cada 15 segundos)."}</p>`);
        body.innerHTML = `${notices.join("")}
          <h2 class="live-h">Jogos <span>${model.live ? '<span class="live-dot" aria-hidden="true"></span>' : ""}${escapeHtml(tally)}</span></h2>
          <ul class="mc-list live-matches">${model.roundItems.map(card).join("")}</ul>
          <h2 class="live-h">Tabela agora <span>${model.scored ? "se terminasse assim" : "antes da rodada"}</span></h2>
          <p class="note">▲▼ = posições ganhas ou perdidas desde a edição publicada. O número pequeno é a variação em pontos percentuais.</p>
          <div id="ll-table">${tableHtml(rows, null, null)}</div>`;
        body.setAttribute("aria-busy", "true");
        if (!controller.baseline) controller.baseline = await simulate(model, { baseline: true });
        const result = await simulate(model);
        if (controller.stopped || run !== controller.run) return;
        controller.result = result;
        controller.tv?.update({ round: model.round, rows, matches: model.roundItems, result, baseline: controller.baseline, calculatedAt: Date.now(), ended: false });
        body.querySelector("#ll-table").innerHTML = tableHtml(rows, result, model.scored ? controller.baseline : null);
        body.setAttribute("aria-busy", "false");
      }

      async function refresh(force) {
        if (controller.stopped || controller.refreshing) return;
        controller.refreshing = true;
        button.disabled = true;
        try {
        try {
          controller.rows = await fetchLiveRows(data.competition, data.season);
          controller.updatedAt = Date.now();
          controller.error = "";
        } catch (error) {
          controller.error = error && error.message === "sem servidor"
            ? "Ao vivo sem servidor configurado: mostrando só a edição publicada."
            : "Não deu para buscar os placares agora. Tentando de novo em 15 segundos.";
        }
        if (controller.stopped) return;
        stamp.innerHTML = controller.updatedAt
          ? `<span class="live-badge">${brasiliaTime(controller.updatedAt)} · a cada 15 s</span> <span class="note">Placar com atraso de alguns minutos (fonte gratuita).</span>${controller.error ? ` <span class="ll-warning">${escapeHtml(controller.error)}</span>` : ""}`
          : `<span class="ll-warning">${escapeHtml(controller.error)}</span>`;
        const model = prepare(data, controller.rows);
        setTab(model);
        const latestRecord = model.roundItems.map((item) => Date.parse(item.updatedAt || "")).filter(Number.isFinite).sort((a,b) => b-a)[0] ?? null;
        const stale = model.roundItems.some((item) => item.stale);
        const status = controller.error ? (controller.result ? "Falha na consulta · última projeção válida" : "Fonte indisponível") : stale ? "Há placares desatualizados" : "Consulta concluída · observação da fonte não confirmada";
        controller.tv?.update({ status, warning: Boolean(controller.error || stale), freezeLive: Boolean(controller.error), fetchedAt: controller.updatedAt, recordedAt: latestRecord });
        if (controller.error && controller.result) return;
        if (model.round === null) {
          controller.tv?.update({ ended: true, result: null, round: null, status: "Temporada encerrada" });
          body.innerHTML = `<p class="live-empty" role="status"><strong>Temporada encerrada.</strong> Não há mais jogos para acompanhar ao vivo.</p>`;
          body.setAttribute("aria-busy", "false");
          return;
        }
        const signature = JSON.stringify([model.round, ...model.roundItems.map((item) => [item.match.match_id, item.state, item.homeGoals, item.awayGoals, item.minute, item.stale])]);
        if (!force && signature === controller.signature) return;
        controller.signature = signature;
        await paint(model);
        } catch (error) {
          if (!controller.stopped) {
            controller.signature = null;
            stamp.textContent = "Não foi possível atualizar o cálculo.";
            controller.tv?.update({ status: "Falha no cálculo · última projeção disponível", warning: true });
            body.setAttribute("aria-busy", "false");
          }
        } finally {
          controller.refreshing = false;
          if (!controller.stopped) button.disabled = false;
        }
      }

      controller.onVisibility = () => { if (!document.hidden) refresh(false); };
      button.addEventListener("click", () => refresh(false));
      document.addEventListener("visibilitychange", controller.onVisibility);
      controller.timer = setInterval(() => {
        if (!location.hash.startsWith("#/ao-vivo")) { controller.stop(); return; }
        if (!document.hidden) refresh(false);
      }, POLL_MS);
      refresh(true);
    }

    return { id: "ao-vivo", label: "Ao vivo", render, after };
  }

  function stop() { if (active) active.stop(); }

  root.AIndaDaLeagueLive = { route, stop, watchTab, mayBePlaying, prepare, tableNow, simulate, distribution, outcomeChances, clockMinute, clockAdded, isStaleRow, fetchLiveRows };
})(typeof window !== "undefined" ? window : globalThis);
