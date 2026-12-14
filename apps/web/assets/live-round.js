/* Modo Ao vivo (#/ao-vivo). Aplica os placares parciais de `live_round_scores` (Supabase, migração 0007) sobre o
   snapshot publicado e recalcula, no navegador, a tabela e as chances de título, G4, Libertadores, Sul-Americana e
   rebaixamento. Não depende do publish-site.yml: o snapshot continua o oficial; este modo é uma leitura provisória.
   - Jogo encerrado no snapshot vale sempre (o placar oficial ganha do ao vivo).
   - Jogo ao vivo: placar atual + gols que faltam, Poisson com o xG do modelo proporcional ao tempo que resta.
   - Jogo que não começou: o placar sorteado da matriz que o Python publica (`score_probabilities`).
   - Sorteio, tabela e desempate vêm do simulador (window.Simulator.engine); vagas pelo Art. 6º–8º, igual a
     competition_rules/qualification.py, em cada cenário externo do snapshot (faixa, sem probabilidade arbitrária). */
(function (root) {
  "use strict";

  // serie_a_2026.toml: [libertadores], [sudamericana] e [relegation].
  const RULES = {
    leagueSlots: ["groups", "groups", "groups", "groups", "prelim"],
    cupChampionPhase: "groups",
    cupRunnerUpPhase: "prelim",
    continentalTitlePhase: "groups",
    cupRedirectPolicy: "equivalent_slot_only",
    sudamericanaCount: 6,
    relegationCount: 4,
  };
  const PHASE_RANK = { groups: 0, prelim: 1 };
  const TOP4 = 4;
  const LIVE_STATUSES = new Set(["live", "ht"]);
  const KNOWN_STATUSES = new Set(["scheduled", "live", "ht", "finished"]);
  const SIMULATIONS = 20000;
  const CHUNK = 2000;
  const SEED = 2026;
  const POLL_MS = 15000;
  // Minutos de um jogo com os acréscimos médios; depois disso sobra um resto mínimo de tempo.
  const MATCH_MINUTES = 95;
  const MIN_REMAINING_FRACTION = 0.01;
  const MAX_EXTRA_GOALS = 10;
  const HALF_TIME_MINUTE = 45;
  // Relógio: entre duas atualizações o minuto anda sozinho (a probabilidade muda com o tempo, mesmo sem gol). Para não
  // inventar jogo, o relógio para 3 minutos depois do fim de cada tempo e nunca anda mais de 20 minutos sem dado novo.
  const MAX_CLOCK_DRIFT = 20;
  const FIRST_HALF_CAP = 48;
  const SECOND_HALF_CAP = 95;
  // Placar "ao vivo" sem nenhuma gravação nova há mais que isso (o intervalo dura ~20 min): o monitor parou ou a fonte
  // sumiu. A página deixa de chamar de ao vivo e mostra desde quando não há atualização.
  const STALE_LIVE_MINUTES = 40;
  const FOREIGN_PREFIX = "foreign:";

  const engine = () => root.Simulator && root.Simulator.engine;

  /* ---------------------------------------------------------------- Vagas (qualification.py) */

  const sortedSlots = (slots) => [...slots].sort((left, right) => PHASE_RANK[left] - PHASE_RANK[right]);

  function leagueAllocation(order, slots, excluded) {
    const remaining = [...slots];
    const allocation = new Map();
    for (const clubId of order) {
      if (!remaining.length) break;
      if (excluded.has(clubId)) continue;
      allocation.set(clubId, remaining.shift());
    }
    return allocation;
  }

  function allocateSlots(order, outcome, rules = RULES) {
    const inLeague = new Set(order);
    const continental = new Map();
    for (const champion of [outcome.libertadores_champion, outcome.sudamericana_champion]) {
      if (champion && inLeague.has(champion)) continental.set(champion, rules.continentalTitlePhase);
    }
    const leagueSlots = [...rules.leagueSlots];
    const extraSlots = [];
    const cupHolders = new Map();
    const relegated = new Set(order.slice(order.length - rules.relegationCount));
    const champion = inLeague.has(outcome.cup_champion) ? outcome.cup_champion : null;
    const runnerUp = inLeague.has(outcome.cup_runner_up) ? outcome.cup_runner_up : null;
    let runnerUpPhase = rules.cupRunnerUpPhase;

    if (outcome.cup_champion) {
      const tentative = leagueAllocation(order, leagueSlots, new Set(continental.keys()));
      const broad = rules.cupRedirectPolicy === "any_other_qualification";
      const championLeaguePhase = champion ? tentative.get(champion) : undefined;
      if (champion && continental.has(champion)) {
        if (broad) {
          runnerUpPhase = rules.cupChampionPhase;
          extraSlots.push(rules.cupRunnerUpPhase);
        } else extraSlots.push(rules.cupChampionPhase);
      } else if (
        champion &&
        championLeaguePhase !== undefined &&
        PHASE_RANK[championLeaguePhase] <= PHASE_RANK[rules.cupChampionPhase]
      ) {
        runnerUpPhase = rules.cupChampionPhase;
        extraSlots.push(rules.cupRunnerUpPhase);
      } else if (champion && relegated.has(champion)) {
        extraSlots.push(rules.cupChampionPhase);
      } else if (champion) {
        cupHolders.set(champion, rules.cupChampionPhase);
      }
    }

    if (runnerUp) {
      if (continental.has(runnerUp) || relegated.has(runnerUp)) {
        extraSlots.push(runnerUpPhase);
      } else {
        const tentative = leagueAllocation(order, leagueSlots, new Set([...continental.keys(), ...cupHolders.keys()]));
        const leaguePhase = tentative.get(runnerUp);
        if (leaguePhase === undefined || PHASE_RANK[runnerUpPhase] < PHASE_RANK[leaguePhase])
          cupHolders.set(runnerUp, runnerUpPhase);
        else extraSlots.push(runnerUpPhase);
      }
    }

    const excluded = new Set([...continental.keys(), ...cupHolders.keys()]);
    const libertadores = new Map([
      ...leagueAllocation(order, sortedSlots([...leagueSlots, ...extraSlots]), excluded),
      ...continental,
      ...cupHolders,
    ]);
    const sudamericana = [];
    for (const clubId of order) {
      if (sudamericana.length === rules.sudamericanaCount) break;
      if (!libertadores.has(clubId)) sudamericana.push(clubId);
    }
    return { libertadores, sudamericana, relegated: order.slice(order.length - rules.relegationCount) };
  }

  /* scenario_id = "libertadores|sul-americana|campeão da Copa|vice da Copa" (scenarios.py); "none" ou estrangeiro = fora. */
  function parseScenario(scenarioId) {
    const asClub = (reference) =>
      !reference || reference === "none" || reference.startsWith(FOREIGN_PREFIX) ? null : reference;
    const [libertadores, sudamericana, cupChampion, cupRunnerUp] = String(scenarioId).split("|");
    return {
      libertadores_champion: asClub(libertadores),
      sudamericana_champion: asClub(sudamericana),
      cup_champion: asClub(cupChampion),
      cup_runner_up: asClub(cupRunnerUp),
    };
  }

  /* ---------------------------------------------------------------- Distribuições de placar */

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
    for (let goals = 1; goals <= maximum; goals += 1) values.push((values[goals - 1] * rate) / goals);
    return values;
  }

  function expectedGoals(match) {
    if (Number.isFinite(match.xg_home) && Number.isFinite(match.xg_away)) return [match.xg_home, match.xg_away];
    const matrix = match.score_probabilities;
    if (!Array.isArray(matrix) || !matrix.length) return null;
    let home = 0,
      away = 0,
      total = 0;
    matrix.forEach((row, homeGoals) =>
      row.forEach((probability, awayGoals) => {
        home += homeGoals * probability;
        away += awayGoals * probability;
        total += probability;
      }),
    );
    return total > 0 ? [home / total, away / total] : null;
  }

  const remainingFraction = (minute) =>
    Math.max(MIN_REMAINING_FRACTION, (MATCH_MINUTES - Math.min(minute, MATCH_MINUTES)) / MATCH_MINUTES);
  const liveMinute = (row) => (row.status === "ht" ? HALF_TIME_MINUTE : Number.isFinite(row.minute) ? row.minute : 0);

  /* Placar final a partir do parcial: gols que faltam com Poisson independente (xG × fração do tempo que resta). */
  function liveDistribution(match, row) {
    const rates = expectedGoals(match);
    if (!rates) return null;
    // live-model.js decide a variante (flag; padrão "atual", igual à conta abaixo). Sem ele, a conta linear de sempre.
    const model = root.AIndaDaLiveModel;
    const fraction = remainingFraction(liveMinute(row));
    const left = model
      ? model.remainingRates(rates[0], rates[1], { minute: liveMinute(row), status: row.status, redsHome: row.home_red_cards, redsAway: row.away_red_cards, added: row.added_minute })
      : { home: rates[0] * fraction, away: rates[1] * fraction };
    const homeExtra = poissonPmf(left.home, MAX_EXTRA_GOALS);
    const awayExtra = poissonPmf(left.away, MAX_EXTRA_GOALS);
    const cells = [];
    let total = 0;
    homeExtra.forEach((homeProbability, home) =>
      awayExtra.forEach((awayProbability, away) => {
        const probability = homeProbability * awayProbability;
        if (probability > 0) {
          total += probability;
          cells.push([total, row.home_goals + home, row.away_goals + away]);
        }
      }),
    );
    return total > 0 ? { cells, total } : null;
  }

  function preMatchDistribution(match) {
    const sampler = engine().scoreSampler(match);
    if (sampler) return sampler;
    const rates = expectedGoals(match);
    return rates ? liveDistribution(match, { status: "live", minute: 0, home_goals: 0, away_goals: 0 }) : null;
  }

  function outcomeChances(distribution) {
    const chances = { H: 0, D: 0, A: 0 };
    let previous = 0;
    distribution.cells.forEach(([cumulative, home, away]) => {
      chances[engine().outcomeOf(home, away)] += cumulative - previous;
      previous = cumulative;
    });
    return { H: chances.H / distribution.total, D: chances.D / distribution.total, A: chances.A / distribution.total };
  }

  /* ---------------------------------------------------------------- Estado da rodada */

  function validRow(row) {
    if (!row || typeof row.match_id !== "string" || !KNOWN_STATUSES.has(row.status)) return false;
    if (row.status === "scheduled") return true;
    return (
      Number.isInteger(row.home_goals) && Number.isInteger(row.away_goals) && row.home_goals >= 0 && row.away_goals >= 0
    );
  }

  function currentRoundNumber(snapshot, rowsById) {
    const open = snapshot.matches.filter(
      (match) => match.status !== "finished" && match.status !== "cancelled" && Number.isInteger(match.round),
    );
    const counts = new Map();
    open.forEach((match) => {
      const row = rowsById.get(match.match_id);
      if (row && row.status !== "scheduled") counts.set(match.round, (counts.get(match.round) || 0) + 1);
    });
    if (counts.size) return [...counts.entries()].sort((left, right) => right[1] - left[1] || left[0] - right[0])[0][0];
    return open.length ? Math.min(...open.map((match) => match.round)) : null;
  }

  /* Junta snapshot e placares ao vivo. `round` é a rodada mostrada; `fixed` são os jogos com placar conhecido fora
     dela; `roundMatches` traz o estado de cada jogo da rodada; `future` são os outros jogos ainda por jogar. */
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

  function prepare(snapshot, liveRows, now = Date.now()) {
    const known = new Map(snapshot.matches.map((match) => [match.match_id, match]));
    const rowsById = new Map();
    let ignored = 0;
    (liveRows || []).forEach((row) => {
      if (
        !validRow(row) ||
        !known.has(row.match_id) ||
        (row.season !== undefined && Number(row.season) !== Number(snapshot.season))
      ) {
        ignored += 1;
        return;
      }
      rowsById.set(row.match_id, row);
    });
    const round = currentRoundNumber(snapshot, rowsById);
    const fixed = [];
    const future = [];
    const roundMatches = [];
    snapshot.matches.forEach((match) => {
      if (match.status === "cancelled") return;
      if (match.round === round) {
        const row = rowsById.get(match.match_id);
        let state = "scheduled",
          homeGoals = null,
          awayGoals = null,
          minute = null,
          homeReds = null,
          awayReds = null,
          added = null,
          official = false;
        if (match.status === "finished") {
          state = "finished";
          homeGoals = match.home_goals;
          awayGoals = match.away_goals;
          official = true;
        } else if (row && row.status !== "scheduled") {
          state = row.status;
          homeGoals = row.home_goals;
          awayGoals = row.away_goals;
          minute = row.status === "live" ? clockMinute(row, now) : Number.isInteger(row.minute) ? row.minute : null;
          added = row.status === "live" ? clockAdded(row, now) : null;
          // Expulsões (migração 0011): opcionais; ausentes ficam null e a conta trata como 0.
          homeReds = Number.isInteger(row.home_red_cards) ? row.home_red_cards : null;
          awayReds = Number.isInteger(row.away_red_cards) ? row.away_red_cards : null;
        }
        const stale = Boolean(row) && LIVE_STATUSES.has(state) && isStaleRow(row, now);
        roundMatches.push({
          match,
          state,
          homeGoals,
          awayGoals,
          minute,
          homeReds,
          awayReds,
          added,
          official,
          stale,
          updatedAt: row ? row.updated_at : null,
        });
      } else if (match.status === "finished") {
        fixed.push(match);
      } else {
        future.push(match);
      }
    });
    const live = roundMatches.filter((item) => LIVE_STATUSES.has(item.state) && !item.stale).length;
    const liveFinished = roundMatches.filter((item) => item.state === "finished" && !item.official).length;
    return { snapshot, round, fixed, future, roundMatches, live, liveFinished, ignored };
  }

  const resultOf = (homeId, awayId, homeGoals, awayGoals) => ({
    home: homeId,
    away: awayId,
    outcome: engine().outcomeOf(homeGoals, awayGoals),
    homeGoals,
    awayGoals,
  });

  function rankedTable(clubIds, matches) {
    const rows = engine().newRows(clubIds);
    const results = matches.map((item) => resultOf(item.home_id, item.away_id, item.home_goals, item.away_goals));
    results.forEach((result) => engine().addResult(rows, result));
    return engine().rankRows(rows, results);
  }

  /* Tabela antes da rodada e tabela "como está agora" (parciais contam como se o jogo acabasse assim). */
  function tables(model) {
    const clubIds = model.snapshot.teams.map((team) => team.club_id);
    const before = rankedTable(clubIds, model.fixed);
    const played = model.roundMatches
      .filter((item) => item.state !== "scheduled")
      .map((item) => ({
        home_id: item.match.home_id,
        away_id: item.match.away_id,
        home_goals: item.homeGoals,
        away_goals: item.awayGoals,
      }));
    const now = rankedTable(clubIds, [...model.fixed, ...played]);
    const beforePosition = new Map(before.map((row) => [row.club_id, row.position]));
    return now.map((row) => ({ ...row, before: beforePosition.get(row.club_id) }));
  }

  /* ---------------------------------------------------------------- Monte Carlo */

  /* Jogos a sortear. Com `baseline`, toda a rodada volta ao início (chances antes da rodada). */
  function plan(model, baseline) {
    const draws = [];
    const settled = [
      ...model.fixed.map((match) => ({
        home_id: match.home_id,
        away_id: match.away_id,
        home_goals: match.home_goals,
        away_goals: match.away_goals,
      })),
    ];
    model.roundMatches.forEach((item) => {
      if (!baseline && item.state === "finished") {
        settled.push({
          home_id: item.match.home_id,
          away_id: item.match.away_id,
          home_goals: item.homeGoals,
          away_goals: item.awayGoals,
        });
        return;
      }
      const isLive = !baseline && LIVE_STATUSES.has(item.state);
      const distribution = isLive
        ? liveDistribution(item.match, {
            status: item.state,
            minute: item.minute,
            home_goals: item.homeGoals,
            away_goals: item.awayGoals,
            home_red_cards: item.homeReds,
            away_red_cards: item.awayReds,
            added_minute: item.added,
          })
        : preMatchDistribution(item.match);
      if (distribution) draws.push({ match: item.match, distribution });
    });
    model.future.forEach((match) => {
      const distribution = preMatchDistribution(match);
      if (distribution) draws.push({ match, distribution });
    });
    return { settled, draws };
  }

  async function simulate(model, options = {}) {
    const baseline = Boolean(options.baseline);
    const simulations = options.simulations || SIMULATIONS;
    const random = mulberry32(options.seed === undefined ? SEED : options.seed);
    const clubIds = model.snapshot.teams.map((team) => team.club_id);
    const size = clubIds.length;
    const index = new Map(clubIds.map((clubId, position) => [clubId, position]));
    const scenarios = (
      model.snapshot.scenarios && model.snapshot.scenarios.length
        ? model.snapshot.scenarios
        : [{ scenario_id: "none|none|none|none" }]
    ).map((scenario) => ({ id: scenario.scenario_id, outcome: parseScenario(scenario.scenario_id) }));
    const { settled, draws } = plan(model, baseline);
    const constraints = options.conditions || {};
    const conditioned = [];
    if (Object.keys(constraints).length) {
      if (baseline) throw new RangeError("Cenários condicionais não podem alterar a linha de base.");
      const allowed = new Set(draws.map((item) => item.match.match_id));
      for (const [matchId, outcome] of Object.entries(constraints)) {
        if (!allowed.has(matchId)) throw new RangeError("Partida não disponível para simulação.");
        const item = draws.find((entry) => entry.match.match_id === matchId);
        const restricted = root.AIndaDaLiveUX.conditionDistribution(item.distribution, outcome);
        if (!restricted) throw new RangeError("Desfecho sem massa de probabilidade no modelo.");
        item.distribution = restricted;
        conditioned.push({ match_id: matchId, outcome, mass: restricted.mass });
      }
    }

    const basePoints = new Float64Array(size),
      baseWins = new Float64Array(size),
      baseBalance = new Float64Array(size),
      baseScored = new Float64Array(size);
    const duel = new Map();
    const duelKey = (left, right) => (left < right ? `${left}|${right}` : `${right}|${left}`);
    const applyDuel = (entry, home, away, homeGoals, awayGoals) => {
      const points = homeGoals > awayGoals ? [3, 0] : homeGoals < awayGoals ? [0, 3] : [1, 1];
      entry[home].points += points[0];
      entry[away].points += points[1];
      entry[home].goals += homeGoals - awayGoals;
      entry[away].goals += awayGoals - homeGoals;
    };
    const emptyDuel = (first, second) => ({ [first]: { points: 0, goals: 0 }, [second]: { points: 0, goals: 0 } });
    const addTo = (points, wins, balance, scored, home, away, homeGoals, awayGoals) => {
      if (homeGoals > awayGoals) {
        points[home] += 3;
        wins[home] += 1;
      } else if (homeGoals < awayGoals) {
        points[away] += 3;
        wins[away] += 1;
      } else {
        points[home] += 1;
        points[away] += 1;
      }
      balance[home] += homeGoals - awayGoals;
      balance[away] += awayGoals - homeGoals;
      scored[home] += homeGoals;
      scored[away] += awayGoals;
    };
    settled.forEach((match) => {
      addTo(
        basePoints,
        baseWins,
        baseBalance,
        baseScored,
        index.get(match.home_id),
        index.get(match.away_id),
        match.home_goals,
        match.away_goals,
      );
      const key = duelKey(match.home_id, match.away_id);
      if (!duel.has(key)) duel.set(key, emptyDuel(match.home_id, match.away_id));
      applyDuel(duel.get(key), match.home_id, match.away_id, match.home_goals, match.away_goals);
    });
    const drawsByPair = new Map();
    draws.forEach((item, position) => {
      const key = duelKey(item.match.home_id, item.match.away_id);
      drawsByPair.set(key, [...(drawsByPair.get(key) || []), position]);
    });

    const tally = clubIds.map(() => ({
      title: 0,
      top4: 0,
      relegation: 0,
      positions: new Float64Array(size),
      libertadores: new Float64Array(scenarios.length),
      sudamericana: new Float64Array(scenarios.length),
    }));
    // `track` (Home do seu time, ADR-0016): para cada jogo acompanhado e cada resultado sorteado nele, conta em quantas
    // simulações o clube acompanhado terminou campeão, no G4 ou rebaixado. Só lê o sorteio; não muda o resultado.
    const trackedClub = options.track && index.has(options.track.clubId) ? index.get(options.track.clubId) : null;
    const trackedIds = new Set(trackedClub === null ? [] : options.track.matchIds || []);
    const emptyOutcome = () => ({ n: 0, title: 0, top4: 0, relegation: 0 });
    const tracked = draws
      .map((item, position) => ({ position, item }))
      .filter(({ item }) => trackedIds.has(item.match.match_id))
      .map(({ position, item }) => ({
        position,
        matchId: item.match.match_id,
        outcomes: { H: emptyOutcome(), D: emptyOutcome(), A: emptyOutcome() },
      }));
    const drawn = new Array(draws.length);
    const points = new Float64Array(size),
      wins = new Float64Array(size),
      balance = new Float64Array(size),
      scored = new Float64Array(size),
      luck = new Float64Array(size);
    const sample = engine().draw;

    for (let simulation = 0; simulation < simulations; simulation += 1) {
      points.set(basePoints);
      wins.set(baseWins);
      balance.set(baseBalance);
      scored.set(baseScored);
      draws.forEach((item, position) => {
        const [home, away] = sample(item.distribution, random);
        drawn[position] = [home, away];
        addTo(points, wins, balance, scored, index.get(item.match.home_id), index.get(item.match.away_id), home, away);
      });
      for (let club = 0; club < size; club += 1) luck[club] = random();
      const main = (left, right) =>
        points[right] - points[left] ||
        wins[right] - wins[left] ||
        balance[right] - balance[left] ||
        scored[right] - scored[left];
      const order = Array.from({ length: size }, (unused, club) => club).sort(
        (left, right) => main(left, right) || luck[left] - luck[right],
      );
      for (let start = 0; start < size; ) {
        let end = start + 1;
        while (end < size && main(order[start], order[end]) === 0) end += 1;
        if (end - start === 2) {
          const first = clubIds[order[start]],
            second = clubIds[order[start + 1]];
          const key = duelKey(first, second);
          const settledDuel = duel.get(key);
          const head = emptyDuel(first, second);
          if (settledDuel)
            [first, second].forEach((clubId) => {
              head[clubId].points += settledDuel[clubId].points;
              head[clubId].goals += settledDuel[clubId].goals;
            });
          (drawsByPair.get(key) || []).forEach((position) => {
            const match = draws[position].match;
            applyDuel(head, match.home_id, match.away_id, drawn[position][0], drawn[position][1]);
          });
          const edge = head[first].points - head[second].points || head[first].goals - head[second].goals;
          if (edge < 0) [order[start], order[start + 1]] = [order[start + 1], order[start]];
        }
        start = end;
      }
      if (tracked.length) {
        const rank = order.indexOf(trackedClub);
        tracked.forEach((entry) => {
          const [home, away] = drawn[entry.position];
          const bucket = entry.outcomes[engine().outcomeOf(home, away)];
          bucket.n += 1;
          if (rank === 0) bucket.title += 1;
          if (rank < TOP4) bucket.top4 += 1;
          if (rank >= size - RULES.relegationCount) bucket.relegation += 1;
        });
      }
      const finalOrder = order.map((club) => clubIds[club]);
      order.forEach((club, position) => {
        const entry = tally[club];
        entry.positions[position] += 1;
        if (position === 0) entry.title += 1;
        if (position < TOP4) entry.top4 += 1;
        if (position >= size - RULES.relegationCount) entry.relegation += 1;
      });
      scenarios.forEach((scenario, scenarioIndex) => {
        const slots = allocateSlots(finalOrder, scenario.outcome);
        slots.libertadores.forEach((phase, clubId) => {
          tally[index.get(clubId)].libertadores[scenarioIndex] += 1;
        });
        slots.sudamericana.forEach((clubId) => {
          tally[index.get(clubId)].sudamericana[scenarioIndex] += 1;
        });
      });
      if (simulation % CHUNK === CHUNK - 1 && options.yieldEvery !== false)
        await new Promise((resolve) => setTimeout(resolve));
    }

    const range = (values) => {
      const shares = Array.from(values, (value) => value / simulations);
      return { min: Math.min(...shares), max: Math.max(...shares) };
    };
    const result = new Map();
    clubIds.forEach((clubId, club) => {
      const entry = tally[club];
      result.set(clubId, {
        title: entry.title / simulations,
        top4: entry.top4 / simulations,
        relegation: entry.relegation / simulations,
        libertadores: range(entry.libertadores),
        sudamericana: range(entry.sudamericana),
      });
    });
    const track = tracked.map((entry) => ({
      match_id: entry.matchId,
      outcomes: Object.fromEntries(
        Object.entries(entry.outcomes).map(([outcome, bucket]) => [
          outcome,
          {
            n: bucket.n,
            title: bucket.n ? bucket.title / bucket.n : null,
            top4: bucket.n ? bucket.top4 / bucket.n : null,
            relegation: bucket.n ? bucket.relegation / bucket.n : null,
          },
        ]),
      ),
    }));
    return { simulations, scenarios: scenarios.length, clubs: result, track, conditioned };
  }

  /* ---------------------------------------------------------------- Página */

  const config = () => root.AINDA_DA_SIMULATOR || {};
  let active = null;

  async function fetchLiveRows(season) {
    const { supabaseUrl, supabaseAnonKey } = config();
    if (!supabaseUrl || !supabaseAnonKey) throw new Error("sem servidor");
    const url = `${supabaseUrl.replace(/\/$/, "")}/rest/v1/live_round_scores?season=eq.${encodeURIComponent(season)}&competition=eq.serie-a&select=*`;
    const response = await fetch(url, {
      cache: "no-store",
      headers: { apikey: supabaseAnonKey, Authorization: `Bearer ${supabaseAnonKey}`, Accept: "application/json" },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const rows = await response.json();
    if (!Array.isArray(rows)) throw new Error("resposta inesperada");
    return rows;
  }

  async function fetchHistoryPage(season, round, lastId = 0) {
    const { supabaseUrl, supabaseAnonKey } = config();
    if (!supabaseUrl || !supabaseAnonKey) throw new Error("sem servidor");
    const query = new URLSearchParams({
      competition: "eq.serie-a",
      season: `eq.${season}`,
      round: `eq.${round}`,
      id: `gt.${lastId}`,
      order: "id.asc",
      limit: "100",
    });
    const response = await fetch(`${supabaseUrl.replace(/\/$/, "")}/rest/v1/live_round_snapshots?${query}`, {
      cache: "no-store",
      headers: { apikey: supabaseAnonKey, Authorization: `Bearer ${supabaseAnonKey}`, Accept: "application/json" },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data)) throw new Error("resposta inesperada");
    return data;
  }

  const brasiliaTime = (stamp, withSeconds = true) =>
    new Date(stamp).toLocaleTimeString("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
      ...(withSeconds ? { second: "2-digit" } : {}),
      timeZone: "America/Sao_Paulo",
    });

  function render(main, context) {
    if (active) active.stop();
    const { snapshot, escapeHtml, pct, crest } = context;
    const teamOf = new Map(snapshot.teams.map((team) => [team.club_id, team]));
    const longName = (clubId) => escapeHtml((teamOf.get(clubId) || { name: clubId }).name);
    const shortName = (clubId) =>
      escapeHtml((teamOf.get(clubId) || {}).short_name || (teamOf.get(clubId) || { name: clubId }).name);
    const clubName = (clubId) =>
      `<span class="live-name-long">${longName(clubId)}</span><span class="live-name-short" aria-hidden="true">${shortName(clubId)}</span>`;
    const ux = root.AIndaDaLiveUX;
    const controller = {
      timer: null,
      stopped: false,
      signature: null,
      baseline: null,
      run: 0,
      rows: [],
      updatedAt: null,
      error: "",
      refreshing: false,
      historyRows: [],
      history: [],
      historyAvailable: false,
      historyRound: null,
      reconstructed: new Set(),
      selected: "",
      metric: "",
      result: null,
      model: null,
      historyBusy: false,
      calculatedAt: null,
      trackedClub: "",
    };
    const matchById = new Map(snapshot.matches.map((match) => [match.match_id, match]));
    const storage = (() => {
      try {
        return context.synthetic ? null : root.sessionStorage;
      } catch (error) {
        return null;
      }
    })();
    active = controller;
    controller.stop = () => {
      controller.stopped = true;
      controller.tv?.dispose();
      const dialog = document.getElementById("live-analysis-dialog");
      if (dialog?.open) dialog.close();
      if (controller.timer) clearInterval(controller.timer);
      document.removeEventListener("visibilitychange", controller.onVisibility);
    };

    main.innerHTML = `
      <section class="live" aria-labelledby="live-title">
        <div class="live-head">
          <h1 id="live-title">Ao vivo</h1>
          <div class="live-head-actions"><button type="button" class="live-refresh" data-open-live-tv>Modo TV</button><button type="button" class="live-refresh" id="live-refresh">Atualizar</button></div>
        </div>
        <p class="live-stamp" id="live-stamp" aria-live="polite">Buscando os placares…</p>
        <section id="live-personal" class="live-personal" aria-labelledby="live-personal-title">
          <div class="live-personal-head"><h2 id="live-personal-title">Seu time agora</h2><span id="live-personal-status" class="live-local-note"></span></div>
          <div class="live-personal-controls">
            <label>Clube <select id="live-club"></select></label>
            <label>Disputa <select id="live-metric"></select></label>
          </div>
          <div id="live-personal-values"><p class="note">Calculando as probabilidades…</p></div>
          <div class="live-primary-actions">
            <button type="button" class="btn-primary live-refresh" id="live-scenario" disabled>Simular cenários</button>
            <button type="button" class="live-refresh" id="live-share" disabled>Compartilhar</button>
          </div>
          <p id="live-share-status" class="live-local-note" role="status"></p>
        </section>
        <div id="live-body" aria-busy="true">
          <div class="live-overview-grid">
            <section class="live-panel live-scoreboard" aria-labelledby="live-games-title">
              <h2 class="live-h" id="live-games-title">Jogos da rodada <span id="live-games-tally"></span></h2>
              <ul class="live-score-list" id="live-games"><li class="note">Buscando jogos…</li></ul>
            </section>
            <div class="live-sidebar">
            <section class="live-panel live-guidance" id="live-guidance" aria-labelledby="live-guidance-title">
              <h2 class="live-h" id="live-guidance-title">Para quem torcer?</h2>
              <p id="live-guidance-context" class="live-panel-context"></p>
              <div id="live-radar"><p class="note">Calculando…</p></div>
              <button type="button" class="live-text-action" id="live-needs" hidden disabled>Comparar todos os resultados <span aria-hidden="true">›</span></button>
            </section>
            <section class="live-panel live-standings" aria-labelledby="live-now-title">
              <h2 class="live-h" id="live-now-title">Tabela provisória</h2>
              <p class="live-panel-context" id="live-table-context"></p>
              <div id="live-now"></div>
            </section>
            </div>
          </div>
          <div class="live-secondary-grid">
            <section class="live-panel live-activity" aria-labelledby="live-timeline-title">
              <h2 class="live-h" id="live-timeline-title">Últimos acontecimentos</h2>
              <div id="live-timeline"><p class="note">Buscando observações…</p></div>
              <div class="live-history-actions">
                <button type="button" class="live-text-action" id="live-history" hidden>Ver histórico <span aria-hidden="true">›</span></button>
                <button type="button" class="live-text-action" id="live-replay" hidden disabled>Replay da rodada <span aria-hidden="true">›</span></button>
              </div>
            </section>
          <section class="live-panel live-movements" id="live-movements" aria-labelledby="live-impact-title" hidden>
            <h2 class="live-h" id="live-impact-title">O que mudou <span>desde o início da rodada</span></h2>
            <div id="live-impact-preview"></div>
            <details id="live-impact-options" class="live-disclosure">
              <summary>Todas as mudanças e filtros</summary>
              <div class="live-chips" role="group" aria-label="Mostrar mudanças de" id="live-filters"></div>
              <div id="live-impact"></div>
            </details>
          </section>
          </div>
          <details class="live-full live-disclosure" id="live-full-table"><summary>Tabela completa e todas as probabilidades</summary>
            <div class="legend"><span class="l-lib">Libertadores (1º–5º)</span><span class="l-sula">Sul-Americana (6º–11º)</span><span class="l-z4">Rebaixamento</span></div>
            <div id="live-table-full"></div>
            <h3>Probabilidades agora</h3><p class="note" id="live-chances-note"></p><div id="live-chances"></div>
          </details>
        </div>
        <p class="live-empty" id="live-season-ended" role="status" hidden><strong>Temporada encerrada.</strong> Não há mais jogos para acompanhar ao vivo.</p>
        <details class="live-data-details live-disclosure"><summary>Atualização e qualidade dos dados</summary><div id="live-diagnostics"><p class="note">Buscando placares…</p></div></details>
        <p class="live-foot">Calculado no seu navegador com os placares de agora · ${SIMULATIONS.toLocaleString("pt-BR")} simulações · não é a edição oficial</p>
        <details class="live-method"><summary>Como é calculado</summary>
          <div class="live-method-questions">${ux.methodology.map(([question, answer]) => `<details><summary>${escapeHtml(question)}</summary><p class="note">${escapeHtml(answer)}</p></details>`).join("")}</div><p class="note">Provisório: o oficial continua sendo a edição publicada. Jogo em andamento termina no sorteio com o placar atual mais os gols que faltam (Poisson com o xG do modelo, proporcional ao tempo que resta, ${MATCH_MINUTES} minutos com acréscimos); jogo que não começou usa as probabilidades de placar da edição. ${SIMULATIONS.toLocaleString("pt-BR")} simulações com semente fixa; empate que os critérios do Art. 15 não desfazem (cartões, sorteio) é sorteado. Libertadores e Sul-Americana aparecem como faixa entre os cenários dos outros torneios ainda em aberto. As variações comparam com o mesmo cálculo antes da rodada.</p></details>
      </section>`;
    const body = main.querySelector("#live-body");
    const stamp = main.querySelector("#live-stamp");
    const favorite = teamOf.has(context.favorite) ? context.favorite : "";
    controller.selected = favorite || snapshot.teams[0]?.club_id || "";
    controller.filter = "all";
    const clubSelect = main.querySelector("#live-club");
    const metricSelect = main.querySelector("#live-metric");
    const share = main.querySelector("#live-share");
    clubSelect.innerHTML = [...snapshot.teams]
      .sort((left, right) => left.name.localeCompare(right.name, "pt-BR"))
      .map((team) => `<option value="${escapeHtml(team.club_id)}">${escapeHtml(team.name)}</option>`)
      .join("");
    clubSelect.value = controller.selected;
    metricSelect.innerHTML = ux.metrics
      .map((metric) => `<option value="${metric.key}">${metric.label}</option>`)
      .join("");
    const selectedMetric = () => ux.metrics.find((metric) => metric.key === controller.metric) || ux.metrics[0];
    const tvZones = {
      title: [1, 1],
      top4: [1, 4],
      libertadores: [1, 5],
      sudamericana: [6, 11],
      permanence: [17, 20],
      relegation: [17, 20],
    };
    const tvMetrics = ux.metrics.map((metric) => ({
      ...metric,
      color: metric.color.replace(/^var\((--[^)]+)\)$/, "$1"),
      first: tvZones[metric.key]?.[0],
      last: tvZones[metric.key]?.[1],
      kind: metric.key === "relegation" ? "down" : "up",
    }));
    controller.tv = root.AIndaDaLiveTV?.create({
      document,
      host: main,
      competition: "Brasileirão Série A",
      teams: snapshot.teams,
      metrics: tvMetrics,
      escapeHtml,
      pct,
      crest,
      getRange: ux.metricRange,
      selectedClub: () => controller.selected,
      selectedMetric: () => controller.metric,
      synthetic: Boolean(context.synthetic),
      chart: (clubId, metric) =>
        ux.chartMarkup(
          ux.historySeries(controller.history, clubId, metric.key),
          ux.metrics.find((item) => item.key === metric.key),
          pct,
          escapeHtml,
        ),
    });

    function currentShareData() {
      const result = controller.result;
      const baseline = controller.baseline;
      if (!result || !baseline || !controller.model) return null;
      const metric = selectedMetric();
      const range = ux.metricRange(result.clubs.get(controller.selected), metric.key);
      if (!range) return null;
      const before = ux.metricRange(baseline.clubs.get(controller.selected), metric.key);
      const latest = controller.historyRows[controller.historyRows.length - 1];
      return {
        club: teamOf.get(controller.selected)?.name || controller.selected,
        metric: metric.label,
        value: ux.valueText(range, pct),
        before: ux.valueText(before, pct),
        observed: latest ? `${brasiliaTime(latest.observed_at)} (Brasília)` : "",
        round: controller.model.round,
        url: root.location.href,
        synthetic: Boolean(context.synthetic),
      };
    }

    function updatePersonal() {
      const result = controller.result;
      const baseline = controller.baseline;
      if (!result || !baseline || !controller.model) return;
      const club = result.clubs.get(controller.selected);
      if (!club) return;
      if (!controller.metric) controller.metric = ux.defaultMetric(club);
      metricSelect.value = controller.metric;
      const metric = selectedMetric();
      const range = ux.metricRange(club, metric.key);
      const before = ux.metricRange(baseline.clubs.get(controller.selected), metric.key);
      const series = ux.historySeries(controller.history, controller.selected, metric.key);
      const position = (controller.tableRows || tables(controller.model)).find(
        (row) => row.club_id === controller.selected,
      );
      const phase = ux.roundPhase(controller.model.roundMatches);
      const isScalar = range && before && range.min === range.max && before.min === before.max;
      const delta = isScalar ? (range.min - before.min) * 100 : null;
      const deltaText = delta === null ? "" : `${delta > 0 ? "+" : ""}${delta.toFixed(1).replace(".", ",")} p.p.`;
      const observations = controller.reconstructed.size;
      const historyLabel = observations
        ? `${observations} observações reconstruídas + sessão local.`
        : "Registros desta sessão; histórico parcial.";
      main.querySelector("#live-personal-title").textContent =
        phase === "pre"
          ? "Seu time antes da rodada"
          : phase === "final"
            ? "Seu time ao fim da rodada"
            : "Seu time agora";
      main.querySelector("#live-personal-status").textContent = controller.calculatedAt
        ? `Cálculo ${brasiliaTime(controller.calculatedAt)}`
        : "";
      const summaryBlock = `<div class="live-personal-summary"><div>${phase === "pre" ? "Posição atual" : "Posição provisória"}<strong>${position ? position.position + "º" : "–"}</strong></div><div>${phase === "pre" ? "Pontos atuais" : "Pontos se acabar assim"}<strong>${position ? position.points : "–"}</strong></div></div><p>${((note) => note.charAt(0).toUpperCase() + note.slice(1))(gameNote(controller.model, controller.selected))}</p>`;
      const emptyNote = `<div class="live-personal-chart is-empty"><p class="note">${phase === "pre" ? "A evolução começa com as atualizações da rodada." : "Aguardando registros suficientes para mostrar a evolução."}</p></div>`;
      main.querySelector("#live-personal-values").innerHTML = `<div class="live-personal-grid">
        <div><div class="live-hero-label">${crest(controller.selected, 30)} ${longName(controller.selected)} · ${metric.label}</div>
          <div class="live-hero-value" style="color:${metric.color}">${escapeHtml(ux.valueText(range, pct))}</div>
          ${phase !== "pre" ? `<p>Antes da rodada: <strong>${escapeHtml(ux.valueText(before, pct))}</strong>${deltaText ? ` · ${deltaText}` : ""}</p>` : ""}
          ${series.length >= 2 ? summaryBlock : ""}
        </div>${series.length >= 2 ? `<div class="live-personal-chart"><strong>Evolução na rodada</strong>${ux.chartMarkup(series, metric, pct, escapeHtml)}<p class="live-local-note">${historyLabel}${controller.historyBusy ? " Recuperando histórico…" : ""}</p></div>` : `<div class="live-personal-aside">${summaryBlock}${emptyNote}</div>`}</div><p class="live-local-note">Probabilidade não é certeza; 0% e 100% são estimativas.</p>`;
      share.disabled = !range;
      const scenario = main.querySelector("#live-scenario");
      scenario.hidden = phase === "final";
      scenario.disabled = phase === "final";
      updateReplayAvailability();
      updateRadar();
      updateStandings();
      controller.tv?.update({});
    }

    function eventList(events) {
      return `<ul class="live-event-list">${events
        .map((event) => {
          const match = matchById.get(event.matchId);
          if (!match) return "";
          return `<li><time datetime="${new Date(event.at).toISOString()}">${brasiliaTime(event.at)}${Number.isInteger(event.minute) ? ` · ${event.minute}'` : ""}</time><strong>${longName(match.home_id)} × ${longName(match.away_id)}${event.score ? ` · ${escapeHtml(event.score)}` : ""}</strong><span>${escapeHtml(event.label)}</span></li>`;
        })
        .join("")}</ul>`;
    }

    function updateTimeline() {
      const events = ux
        .timeline(controller.historyRows, "", matchById, Infinity)
        .filter((event) => matchById.has(event.matchId));
      const latest = controller.historyRows[controller.historyRows.length - 1];
      const phase = controller.model
        ? ux.roundPhase(controller.model.roundMatches)
        : ux.roundPhase(latest?.matches.map((match) => ({ state: match.status })));
      const slot = main.querySelector("#live-timeline");
      const message = ux.timelineMessage(events, controller.historyAvailable, phase, false);
      const markup = events.length
        ? eventList(events.slice(0, 3)) +
          (!controller.historyAvailable ? '<p class="live-local-note">Último histórico disponível.</p>' : "")
        : `<p class="note">${escapeHtml(message)}</p>`;
      if (controller.timelineMarkup !== markup) {
        slot.innerHTML = markup;
        controller.timelineMarkup = markup;
      }
      main.querySelector("#live-history").hidden = !events.length;
      updateReplayAvailability();
    }

    function guidanceItems() {
      if (!controller.result || controller.trackedClub !== controller.selected) return [];
      return ux.guidance(controller.result.track, selectedMetric().key, matchById, controller.selected);
    }

    function guidanceLabel(item) {
      if (item.favorable.length === 1) return "Resultado mais favorável";
      return "Resultados sem separação clara";
    }

    function guidanceRow(item, full = false) {
      const options = full
        ? ["H", "D", "A"].map((key) => ({ key, option: item.options.find((entry) => entry.outcome === key) }))
        : item.favorable.map((option) => ({ key: option.outcome, option }));
      const outcomes = options
        .map(
          ({ key, option }) =>
            `<span><span>${outcomeLabel(item.match, key)}</span><strong>${option ? escapeHtml(ux.precisePercent(option.value)) : "–"}</strong>${full && option ? `<small>${option.n.toLocaleString("pt-BR")} sim.</small>` : ""}</span>`,
        )
        .join("");
      return `<li class="live-guidance-item"><div class="live-guidance-match"><strong>${longName(item.match.home_id)} × ${longName(item.match.away_id)}</strong>${item.own ? '<span class="live-own-label">Seu clube</span>' : ""}</div>
        <p class="live-guidance-label">${full ? `Amplitude${item.partial ? " parcial" : ""}: ${(item.spread * 100).toFixed(1).replace(".", ",")} p.p.` : guidanceLabel(item)}</p>
        <div class="live-guidance-outcomes${full ? " is-full" : ""}">${outcomes}</div>
        ${item.partial ? '<p class="live-local-note">Comparação parcial: desfecho com poucas simulações.</p>' : ""}${full && !item.separated ? '<p class="live-local-note">A diferença pode refletir ruído da simulação.</p>' : ""}</li>`;
    }

    function updateRadar() {
      const section = main.querySelector("#live-guidance");
      const slot = main.querySelector("#live-radar");
      const button = main.querySelector("#live-needs");
      const metric = selectedMetric();
      const phase = ux.roundPhase(controller.model?.roundMatches);
      section.hidden = phase === "final" || phase === "empty";
      main.querySelector("#live-guidance-context").textContent =
        `${teamOf.get(controller.selected)?.name || ""} · ${metric.label}`;
      button.hidden = true;
      button.disabled = true;
      if (section.hidden) return;
      if (controller.trackedClub !== controller.selected) {
        slot.innerHTML = '<p class="note">Calculando para este clube…</p>';
        return;
      }
      if (["libertadores", "sudamericana"].includes(metric.key)) {
        slot.innerHTML =
          '<p class="note">Esta vaga depende de cenários externos. Use o simulador para comparar hipóteses.</p>';
        return;
      }
      const items = guidanceItems();
      const highlights = items.filter((item) => item.highlighted).slice(0, 2);
      slot.innerHTML = highlights.length
        ? `<ol class="live-guidance-list">${highlights.map((item) => guidanceRow(item)).join("")}</ol><p class="live-local-note">Probabilidade do objetivo se esse resultado acontecer, um jogo por vez.</p>`
        : '<p class="note">Nenhum desfecho se destaca com diferença relevante e amostra suficiente.</p>';
      button.hidden = !items.length;
      button.disabled = !items.length;
    }

    function updateReplayAvailability() {
      const round = controller.model?.round ?? controller.historyRound;
      const replay = main.querySelector("#live-replay");
      const available = ux.replayObservations(controller.historyRows, snapshot, round).length > 1;
      replay.hidden = !available;
      replay.disabled = !available;
    }

    function showTimeline() {
      const rows = [...controller.historyRows];
      const clubId = controller.selected;
      showAnalysis(
        "Acontecimentos da rodada",
        `<p class="note">Horários de observação do monitor, em Brasília; não são horários exatos dos gols. Registros disponíveis até a abertura desta análise.</p><label class="live-history-filter"><input type="checkbox" data-history-mine> Apenas jogos de ${longName(clubId)}</label><div data-history-events></div>`,
        (dialog) => {
          const filter = dialog.querySelector("[data-history-mine]");
          const slot = dialog.querySelector("[data-history-events]");
          const paint = () => {
            const events = ux
              .timeline(rows, filter.checked ? clubId : "", matchById, Infinity)
              .filter((event) => matchById.has(event.matchId));
            slot.innerHTML = events.length
              ? eventList(events)
              : `<p class="note">${escapeHtml(ux.timelineMessage(events, controller.historyAvailable, ux.roundPhase(controller.model?.roundMatches), filter.checked))}</p>`;
          };
          filter.addEventListener("change", paint);
          paint();
        },
      );
    }

    const outcomeLabel = (match, outcome) =>
      outcome === "H"
        ? `${shortName(match.home_id)} vence`
        : outcome === "A"
          ? `${shortName(match.away_id)} vence`
          : "Empate";
    const dialogId = "live-analysis-dialog";
    const showAnalysis = (title, content, onReady) =>
      ux.openDialog(document, { id: dialogId, title, content, onReady });

    function showScenario() {
      const model = controller.model;
      const metric = selectedMetric();
      const clubId = controller.selected;
      if (!model || !controller.result) return;
      const currentRange = ux.metricRange(controller.result.clubs.get(clubId), metric.key);
      const current = ux.valueText(currentRange, pct);
      let previousScalar = currentRange?.min === currentRange?.max ? currentRange?.min : null;
      const calculated = controller.calculatedAt;
      const open = model.roundMatches.filter((item) => item.state !== "finished");
      if (!open.length) return;
      const chipOptions = (item) => {
        const matchId = escapeHtml(item.match.match_id);
        const choices = [
          ["", "Modelo atual"],
          ["H", shortName(item.match.home_id)],
          ["D", "Empate"],
          ["A", shortName(item.match.away_id)],
        ];
        return `<div class="live-scenario-match" data-condition-group="${matchId}" data-condition-value=""><span><strong>${longName(item.match.home_id)} × ${longName(item.match.away_id)}</strong><small>${item.state === "scheduled" ? "A jogar" : `${item.homeGoals} × ${item.awayGoals} · ${item.minute ?? "–"}'`}</small></span><div class="live-scenario-chips" role="group" aria-label="Resultado hipotético de ${longName(item.match.home_id)} × ${longName(item.match.away_id)}">${choices.map(([val, label]) => `<button type="button" class="live-scenario-chip" data-chip-value="${val}" aria-pressed="${val === "" ? "true" : "false"}">${label}</button>`).join("")}</div></div>`;
      };
      const options = open.map(chipOptions).join("");
      showAnalysis(
        "Simular cenários da rodada",
        `<p class="note">Cenário hipotético de ${longName(clubId)} · ${metric.label}. Estado congelado às ${brasiliaTime(calculated)}. Partidas encerradas e gols já observados são preservados; somente os desfechos dos jogos em aberto podem ser condicionados.</p><div class="live-scenario-form">${options}</div><button type="button" class="btn-primary live-dialog-action" data-run-scenario>Calcular cenário</button><div class="live-dialog-result" data-scenario-result role="status">Probabilidade atual: <strong>${escapeHtml(current)}</strong></div>`,
        (dialog) => {
          const action = dialog.querySelector("[data-run-scenario]");
          const output = dialog.querySelector("[data-scenario-result]");
          dialog.querySelectorAll("[data-condition-group]").forEach((group) => {
            group.querySelectorAll("[data-chip-value]").forEach((btn) => {
              btn.addEventListener("click", () => {
                group.dataset.conditionValue = btn.dataset.chipValue || "";
                group
                  .querySelectorAll("[data-chip-value]")
                  .forEach((other) => other.setAttribute("aria-pressed", String(other === btn)));
              });
            });
          });
          action.addEventListener("click", async () => {
            action.disabled = true;
            output.textContent = "Calculando…";
            try {
              const conditions = ux.selectedConditions(
                open,
                Object.fromEntries(
                  [...dialog.querySelectorAll("[data-condition-group]")].map((group) => [
                    group.dataset.conditionGroup,
                    group.dataset.conditionValue || "",
                  ]),
                ),
              );
              if (!Object.keys(conditions).length) {
                output.textContent = `Sem restrições: ${current}`;
                return;
              }
              const result = await simulate(model, { conditions });
              if (!dialog.open) return;
              const resultRange = ux.metricRange(result.clubs.get(clubId), metric.key);
              const probability = ux.valueText(resultRange, pct);
              const scalar = resultRange?.min === resultRange?.max ? resultRange?.min : null;
              const rare = result.conditioned.some((item) => item.mass < 0.01);
              output.innerHTML = `<span>Probabilidade no cenário</span><strong class="live-hero-value" data-animated-scenario><span aria-hidden="true" data-metric-visible>${escapeHtml(probability)}</span><span class="visually-hidden" data-metric-final>${escapeHtml(probability)}</span></strong><p>Probabilidade na referência: ${escapeHtml(current)} · ${Object.keys(conditions).length} ${Object.keys(conditions).length === 1 ? "jogo condicionado" : "jogos condicionados"}</p><p class="note">Probabilidade condicional, não probabilidade de o cenário acontecer. ${rare ? "Ao menos um desfecho tem menos de 1% de massa no modelo. " : ""}O painel Ao vivo permanece inalterado.</p>`;
              if (Number.isFinite(scalar))
                root.AIndaDaVisual?.animate(output.querySelector("[data-animated-scenario]"), scalar, pct, {
                  from: previousScalar,
                });
              previousScalar = scalar;
            } catch (error) {
              output.textContent =
                error instanceof RangeError ? error.message : "Não foi possível calcular este cenário.";
            } finally {
              if (dialog.open) action.disabled = false;
            }
          });
        },
      );
    }

    function showNeeds() {
      const metric = selectedMetric();
      const items = guidanceItems();
      const list = items.length
        ? `<ol class="live-guidance-list">${items.map((item) => guidanceRow(item, true)).join("")}</ol>`
        : '<p class="note">Não há resultados com amostra suficiente para comparar nesta disputa.</p>';
      showAnalysis(
        "Para quem torcer?",
        `<p><strong>${longName(controller.selected)} · ${metric.label}</strong></p><p class="note">Cada coluna mostra a probabilidade desse objetivo condicionada ao resultado de uma partida, sem combinar outros resultados. Não são condições necessárias ou suficientes. O resumo destaca amplitudes de pelo menos 5 pontos percentuais com extremos separados por intervalos de Wilson de 95% para o ruído de Monte Carlo; essa triagem não é um teste formal nem mede a incerteza do modelo. Desfechos com menos de ${ux.MIN_OUTCOME_SAMPLES} simulações aparecem como “–”.</p>${list}<p class="note">Para combinar resultados de partidas diferentes, use Simular cenários.</p>`,
      );
    }

    function showReplay() {
      const round = controller.model?.round ?? controller.historyRound;
      const observations = ux.replayObservations(controller.historyRows, snapshot, round);
      if (!observations.length) return;
      const clubId = controller.selected;
      const metric = selectedMetric();
      showAnalysis(
        "Replay da rodada",
        `<p class="note">${longName(clubId)} · ${metric.label}. Navegue pelas observações compatíveis. Horários em Brasília; resultados reconstruídos, não previsões registradas no instante original.</p><label class="live-replay-control">Observação <input type="range" min="0" max="${observations.length - 1}" value="0" step="1" data-replay-range></label><div class="live-replay-buttons"><button type="button" class="live-refresh" data-replay-prev>Anterior</button><button type="button" class="live-refresh" data-replay-next>Próxima</button><button type="button" class="live-refresh" data-replay-last>Última</button></div><div class="live-dialog-result" data-replay-result aria-live="polite"></div>`,
        (dialog) => {
          const slider = dialog.querySelector("[data-replay-range]");
          const output = dialog.querySelector("[data-replay-result]");
          const previous = dialog.querySelector("[data-replay-prev]");
          const next = dialog.querySelector("[data-replay-next]");
          const last = dialog.querySelector("[data-replay-last]");
          const cache = new Map();
          let generation = 0;
          async function paintReplay() {
            const request = ++generation;
            const index = Number(slider.value);
            const row = observations[index];
            previous.disabled = index === 0;
            next.disabled = index >= observations.length - 1;
            last.disabled = next.disabled;
            output.innerHTML = `<p>${index + 1}/${observations.length} · ${brasiliaTime(row.observed_at)}</p><p>Recalculando observação…</p>`;
            try {
              const model = prepare(snapshot, ux.historicalRows(row), Date.parse(row.observed_at));
              if (model.round !== round) throw new RangeError("Observação incompatível com a rodada.");
              if (!cache.has(row.id))
                cache.set(row.id, simulate(model, { baseline: row.observation_kind === "baseline" }));
              const result = await cache.get(row.id);
              if (!dialog.open || request !== generation) return;
              const range = ux.metricRange(result.clubs.get(clubId), metric.key);
              const games = model.roundMatches
                .map(
                  (item) =>
                    `<li>${longName(item.match.home_id)} × ${longName(item.match.away_id)} <strong>${item.state === "scheduled" ? "–" : `${item.homeGoals} × ${item.awayGoals}`}</strong></li>`,
                )
                .join("");
              output.innerHTML = `<p>${index + 1}/${observations.length} · ${brasiliaTime(row.observed_at)} · ${row.observation_kind === "baseline" ? "Antes da rodada" : "Observação do monitor"}</p><strong class="live-hero-value">${escapeHtml(ux.valueText(range, pct))}</strong><ul class="live-replay-games">${games}</ul>${row.gap_seconds > 180 ? '<p class="note">Há uma lacuna de coleta antes deste registro.</p>' : ""}`;
            } catch (error) {
              if (dialog.open && request === generation)
                output.textContent = "Não foi possível reconstruir esta observação.";
            }
          }
          slider.addEventListener("change", paintReplay);
          previous.addEventListener("click", () => {
            slider.value = String(Math.max(0, Number(slider.value) - 1));
            paintReplay();
          });
          next.addEventListener("click", () => {
            slider.value = String(Math.min(observations.length - 1, Number(slider.value) + 1));
            paintReplay();
          });
          last.addEventListener("click", () => {
            slider.value = String(observations.length - 1);
            paintReplay();
          });
          queueMicrotask(paintReplay);
        },
      );
    }

    main.querySelector("#live-scenario").addEventListener("click", showScenario);
    main.querySelector("#live-needs").addEventListener("click", showNeeds);
    main.querySelector("#live-history").addEventListener("click", showTimeline);
    main.querySelector("#live-replay").addEventListener("click", showReplay);

    clubSelect.addEventListener("change", () => {
      controller.selected = clubSelect.value;
      controller.metric = "";
      controller.signature = null;
      updatePersonal();
      updateTimeline();
      refresh(true);
    });
    metricSelect.addEventListener("change", () => {
      controller.metric = metricSelect.value;
      updatePersonal();
    });
    main.querySelector("#live-games").addEventListener("click", (event) => {
      const button = event.target.closest("[data-live-match]");
      if (button) showMatch(button.dataset.liveMatch);
    });
    share.addEventListener("click", async () => {
      const data = currentShareData();
      if (!data) return;
      const status = main.querySelector("#live-share-status");
      share.disabled = true;
      try {
        const blob = await ux.shareCard(document, data);
        if (controller.stopped) return;
        const file = new File([blob], "ainda-da-probabilidades.png", { type: "image/png" });
        if (navigator.canShare?.({ files: [file] })) {
          await navigator.share({ files: [file], text: ux.shareText(data) });
          status.textContent = "Card compartilhado.";
        } else {
          const url = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = file.name;
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
          status.textContent = "Card gerado.";
        }
      } catch (error) {
        if (error.name !== "AbortError") status.textContent = "Não foi possível compartilhar o card.";
      } finally {
        if (!controller.stopped) share.disabled = false;
      }
    });

    async function syncHistory(round) {
      if (controller.historyRound !== round) {
        controller.historyRound = round;
        controller.historyRows = [];
        controller.history = ux.loadHistory(storage, ux.historyKey(snapshot, round));
        controller.reconstructed = new Set();
        controller.baseline = null;
        controller.result = null;
        controller.historyAvailable = false;
      }
      try {
        for (let page = 0; page < 12; page += 1) {
          const lastId = controller.historyRows[controller.historyRows.length - 1]?.id || 0;
          const incoming = await fetchHistoryPage(snapshot.season, round, lastId);
          if (controller.stopped || controller.historyRound !== round) return;
          controller.historyRows = ux.mergeHistoryRows(controller.historyRows, incoming);
          controller.historyAvailable = true;
          if (incoming.length < 100 || controller.historyRows[controller.historyRows.length - 1]?.id === lastId) break;
        }
      } catch (error) {
        controller.historyAvailable = false;
      }
      if (!controller.stopped) updateTimeline();
    }

    async function reconstructHistory(model) {
      if (controller.historyBusy || controller.stopped) return;
      const compatible = controller.historyRows.filter(
        (row) => ux.historyMatches(snapshot, row) && row.round === model.round,
      );
      const selected = ux.observationSample(compatible).filter((row) => !controller.reconstructed.has(row.id));
      if (!selected.length) return;
      controller.historyBusy = true;
      try {
        for (const row of selected) {
          if (controller.stopped || controller.historyRound !== model.round) break;
          const at = Date.parse(row.observed_at);
          const historicModel = prepare(snapshot, ux.historicalRows(row), at);
          if (historicModel.round !== model.round) continue;
          const result = await simulate(historicModel, { baseline: row.observation_kind === "baseline" });
          if (controller.stopped || controller.historyRound !== model.round) break;
          controller.history = ux.mergeProbabilityHistory(controller.history, ux.recordHistory([], result, at));
          controller.reconstructed.add(row.id);
          ux.saveHistory(storage, ux.historyKey(snapshot, model.round), controller.history);
          updatePersonal();
        }
      } catch (error) {
        if (!controller.stopped)
          main.querySelector("#live-personal-status").textContent = "Histórico parcialmente recuperado";
      } finally {
        controller.historyBusy = false;
        if (!controller.stopped) updatePersonal();
      }
    }

    function updateScoreboard(model) {
      const list = main.querySelector("#live-games");
      const focused = document.activeElement?.dataset?.liveMatch;
      const rolling = model.roundMatches.filter((item) => LIVE_STATUSES.has(item.state) && !item.stale).length;
      const ended = model.roundMatches.filter((item) => item.state === "finished").length;
      const waiting = model.roundMatches.filter((item) => item.state === "scheduled").length;
      const frozen = Boolean(controller.error || controller.freshness === "connected_stale_scores");
      const staleCount = model.roundMatches.filter(
        (item) => LIVE_STATUSES.has(item.state) && (item.stale || frozen),
      ).length;
      const tally = [
        rolling && !frozen ? `${rolling} em jogo` : "",
        ended ? `${ended} encerrados` : "",
        waiting ? `${waiting} sem placar` : "",
        staleCount ? `${staleCount} desatualizados` : "",
      ]
        .filter(Boolean)
        .join(" · ");
      main.querySelector("#live-games-tally").textContent = tally;
      const ownFirst = [...model.roundMatches].sort(
        (left, right) =>
          Number([right.match.home_id, right.match.away_id].includes(controller.selected)) -
          Number([left.match.home_id, left.match.away_id].includes(controller.selected)),
      );
      const markup = ownFirst
        .map((item) => {
          const match = item.match;
          const own = [match.home_id, match.away_id].includes(controller.selected);
          const scored =
            item.state !== "scheduled" && Number.isInteger(item.homeGoals) && Number.isInteger(item.awayGoals);
          const score = scored ? `${item.homeGoals} × ${item.awayGoals}` : "–";
          const waitingScore = Date.parse(match.kickoff_utc || "") <= Date.now();
          const status =
            item.state === "scheduled"
              ? `${escapeHtml(kickoffText(match))} · ${waitingScore ? "Aguardando placar" : "A jogar"}`
              : item.state === "finished"
                ? item.official
                  ? "Encerrado"
                  : "Fim · provisório"
                : item.stale || frozen
                  ? "Último placar · desatualizado"
                  : item.state === "ht"
                    ? "Intervalo"
                    : Number.isInteger(item.minute)
                      ? `${item.minute}' · Em jogo`
                      : "Em jogo";
          const tone =
            item.stale || (frozen && LIVE_STATUSES.has(item.state))
              ? "is-warning"
              : LIVE_STATUSES.has(item.state)
                ? "is-live"
                : "";
          return `<li><button type="button" class="live-score-row${own ? " is-own" : ""}" data-live-match="${escapeHtml(match.match_id)}"><span class="live-score-team">${crest(match.home_id, 24)}<span>${shortName(match.home_id)}</span></span><span class="live-score-center"><strong>${score}</strong><small class="${tone}">${status}</small></span><span class="live-score-team">${crest(match.away_id, 24)}<span>${shortName(match.away_id)}</span></span><span class="live-score-chevron" aria-hidden="true">›</span></button></li>`;
        })
        .join("");
      if (controller.scoreboardMarkup !== markup) {
        list.innerHTML = markup;
        controller.scoreboardMarkup = markup;
        if (focused)
          [...list.querySelectorAll("[data-live-match]")]
            .find((button) => button.dataset.liveMatch === focused)
            ?.focus({ preventScroll: true });
      }
    }

    function showMatch(matchId) {
      const item = controller.model?.roundMatches.find((entry) => entry.match.match_id === matchId);
      if (!item) return;
      const frozen = controller.error || controller.freshness === "connected_stale_scores" || item.stale;
      const detail = matchCard(item);
      const effects = controller.result ? effectLine(item.match, controller.result) : "";
      showAnalysis(
        `${longName(item.match.home_id)} × ${longName(item.match.away_id)}`,
        `<p class="note">${frozen ? "Última projeção disponível. Placares podem estar desatualizados." : "Probabilidade do resultado final desta partida, considerando o placar observado e o tempo restante."}</p><ul class="mc-list live-detail-match">${detail}</ul>${effects ? `<div class="live-match-season"><strong>Probabilidades na temporada</strong><p class="note">${effects}</p><p class="live-local-note">Não são probabilidades condicionadas ao resultado desta partida.</p></div>` : ""}`,
      );
    }

    const kickoffText = (match) => {
      if (match.kickoff_utc) {
        const when = new Date(match.kickoff_utc);
        const day = when
          .toLocaleDateString("pt-BR", {
            timeZone: "America/Sao_Paulo",
            weekday: "short",
            day: "2-digit",
            month: "2-digit",
          })
          .replace(".", "")
          .replace(",", "");
        return `${day.charAt(0).toUpperCase()}${day.slice(1)} ${brasiliaTime(match.kickoff_utc, false)}`;
      }
      return match.match_date
        ? new Date(`${match.match_date}T12:00:00`).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })
        : "";
    };

    function badge(item) {
      if (item.state === "finished")
        return `<span class="mc-badge is-final">${item.official ? "Encerrado" : "Fim · provisório"}</span>`;
      if (item.stale)
        return `<span class="mc-badge is-alert">Sem atualização desde ${brasiliaTime(item.updatedAt, false)}</span>`;
      if (item.state === "ht")
        return `<span class="mc-badge is-live is-ht"><span class="live-dot" aria-hidden="true"></span>Intervalo</span>`;
      if (item.state === "live") {
        const label = item.minute === null ? "Ao vivo" : `${item.minute}'`;
        return `<span class="mc-badge is-live" aria-label="Ao vivo${item.minute === null ? "" : `, ${item.minute} minutos`}"><span class="live-dot" aria-hidden="true"></span>${label}</span>`;
      }
      return "";
    }

    // Match Card v2.1 (F1): placar no centro, probabilidade de agora em pílulas e, quando a conta termina, o efeito do jogo.
    function matchCard(item) {
      const { match } = item;
      const scored = item.state !== "scheduled";
      const center = scored
        ? `<div class="mc-result"><span class="mc-center">${item.homeGoals} × ${item.awayGoals}</span>${badge(item)}</div>`
        : `<span class="mc-center is-vs">VS</span>`;
      let odds = "";
      if (item.state !== "finished") {
        const isLive = LIVE_STATUSES.has(item.state);
        const distribution = isLive
          ? liveDistribution(match, {
              status: item.state,
              minute: item.minute,
              home_goals: item.homeGoals,
              away_goals: item.awayGoals,
              home_red_cards: item.homeReds,
              away_red_cards: item.awayReds,
              added_minute: item.added,
            })
          : preMatchDistribution(match);
        if (distribution) {
          const chances = outcomeChances(distribution);
          const top = Math.max(chances.H, chances.D, chances.A);
          const pill = (value, label) =>
            `<span class="mc-odd${value === top ? " is-top" : ""}"><strong>${pct(value)}</strong><span>${label}</span></span>`;
          odds = `<p class="mc-caption">${isLive ? "Probabilidade de agora (placar e tempo que falta)" : "Probabilidade do modelo"}</p>
            <div class="mc-odds">${pill(chances.H, shortName(match.home_id))}${pill(chances.D, "Empate")}${pill(chances.A, shortName(match.away_id))}</div>`;
        }
      }
      const team = (clubId) =>
        `<span class="mc-team">${crest(clubId, 38)}<span class="mc-team-name">${shortName(clubId)}</span></span>`;
      return `<li class="mc live-mc is-${item.state}">
        <div class="mc-top"><span>R${roundShown} · ${escapeHtml(kickoffText(match))}</span></div>
        <div class="mc-teams" aria-label="${longName(match.home_id)} ${scored ? `${item.homeGoals} a ${item.awayGoals}` : "contra"} ${longName(match.away_id)}">${team(match.home_id)}${center}${team(match.away_id)}</div>
        ${odds}
        <p class="live-effect" data-effect="${escapeHtml(match.match_id)}" hidden></p>
      </li>`;
    }
    let roundShown = "";

    function movement(row) {
      if (row.before === undefined || row.before === row.position)
        return `<span class="live-move same" aria-label="mesma posição">=</span>`;
      const up = row.before > row.position;
      const steps = Math.abs(row.before - row.position);
      return `<span class="live-move ${up ? "up" : "down"}" aria-label="${up ? "subiu" : "caiu"} ${steps}">${up ? "▲" : "▼"}${steps}</span>`;
    }

    const zoneClass = (position, total) =>
      position <= 5
        ? "zone-lib"
        : position <= 11
          ? "zone-sula"
          : position > total - RULES.relegationCount
            ? "zone-z4"
            : "";

    function tableHtml(rows) {
      return `<table class="live-table">
        <caption class="visually-hidden">Tabela com os placares de agora</caption>
        <thead><tr><th scope="col">#</th><th scope="col"><span class="visually-hidden">Variação desde antes da rodada</span>±</th><th scope="col" class="left">Clube</th><th scope="col">Pts</th><th scope="col">J</th><th scope="col">V</th><th scope="col">SG</th></tr></thead>
        <tbody>${rows
          .map(
            (row) => `<tr class="${zoneClass(row.position, rows.length)}">
          <td class="pos">${row.position}</td><td>${movement(row)}</td>
          <td class="left club">${crest(row.club_id, 18)} ${clubName(row.club_id)}</td>
          <td><strong>${row.points}</strong></td><td>${row.played}</td><td>${row.wins}</td><td>${row.goals_for - row.goals_against}</td></tr>`,
          )
          .join("")}</tbody>
      </table>`;
    }

    function deltaHtml(now, before, inverse = false) {
      if (before === undefined) return "";
      const delta = now - before;
      if (Math.abs(delta) < 0.01) return "";
      const good = inverse ? delta < 0 : delta > 0;
      return `<span class="live-delta ${good ? "change-up" : "change-down"}">${delta > 0 ? "+" : "−"}${Math.round(Math.abs(delta) * 100)}</span>`;
    }

    function chancesHtml(rows, result, baseline) {
      const cell = (clubId, key, kind, inverse = false) => {
        const value = result.clubs.get(clubId)[key];
        const before = baseline ? baseline.clubs.get(clubId)[key] : undefined;
        if (typeof value === "number")
          return `<td><span class="prob prob-${kind}" style="--p:${Math.min(1, value)}">${pct(value)}</span>${deltaHtml(value, before, inverse)}</td>`;
        return `<td><span class="live-range-value">${escapeHtml(ux.valueText(value, pct))}</span></td>`;
      };
      return `<table class="live-table live-chances">
        <caption class="visually-hidden">Probabilidades com os placares de agora, em ${result.simulations.toLocaleString("pt-BR")} simulações</caption>
        <thead><tr><th scope="col" class="left">Clube</th><th scope="col">Título</th><th scope="col">G4</th><th scope="col"><abbr title="Libertadores">Liberta.</abbr></th><th scope="col"><abbr title="Sul-Americana">Sul-Am.</abbr></th><th scope="col"><abbr title="Rebaixamento">Queda</abbr></th></tr></thead>
        <tbody>${rows
          .map(
            (row) => `<tr>
          <td class="left club">${crest(row.club_id, 18)} ${clubName(row.club_id)}</td>
          ${cell(row.club_id, "title", "title")}${cell(row.club_id, "top4", "lib")}${cell(row.club_id, "libertadores", "lib")}${cell(row.club_id, "sudamericana", "sula")}${cell(row.club_id, "relegation", "danger", true)}
        </tr>`,
          )
          .join("")}</tbody>
      </table>`;
    }

    /* ---- F2: o que está mudando agora (só dados: variação desde antes da rodada, sem adjetivo) */
    const METRICS = [
      { key: "title", filter: "title", label: "título", short: "Título" },
      { key: "top4", filter: "top4", label: "G4", short: "G4" },
      { key: "relegation", filter: "z4", label: "queda", short: "Queda" },
    ];
    const FILTERS = [
      ["all", "Tudo"],
      ["title", "Título"],
      ["top4", "G4"],
      ["z4", "Z4"],
      ["libertadores", "Libertadores"],
      ["sudamericana", "Sul-Americana"],
      ["mine", "Clube selecionado"],
    ];

    // O que o jogo do clube está fazendo, em palavras: vence/empata/perde (passado se acabou), ou ainda não jogou.
    function gameNote(model, clubId) {
      const item = model.roundMatches.find((entry) => entry.match.home_id === clubId || entry.match.away_id === clubId);
      if (!item || item.state === "scheduled") return "ainda não jogou na rodada";
      const home = item.match.home_id === clubId;
      const own = home ? item.homeGoals : item.awayGoals;
      const other = home ? item.awayGoals : item.homeGoals;
      const rival = longName(home ? item.match.away_id : item.match.home_id);
      const done = item.state === "finished";
      if (own > other) return `${done ? "venceu" : "vence"} o ${rival} por ${own} × ${other}`;
      if (own < other) return `${done ? "perdeu" : "perde"} para o ${rival} por ${own} × ${other}`;
      return `${done ? "empatou" : "empata"} com o ${rival} por ${own} × ${other}`;
    }

    function impactHtml(model, result, baseline, filter = controller.filter, limit = 6) {
      if (filter === "mine" && !controller.selected)
        return `<p class="live-impact-empty">Selecione um clube acima.</p>`;
      if (["libertadores", "sudamericana"].includes(filter)) {
        const changes = [...result.clubs]
          .map(([clubId, club]) => {
            const now = ux.metricRange(club, filter);
            const before = ux.metricRange(baseline.clubs.get(clubId), filter);
            return {
              clubId,
              now,
              before,
              distance: now && before ? Math.max(Math.abs(now.min - before.min), Math.abs(now.max - before.max)) : 0,
            };
          })
          .filter((item) => item.distance >= 0.01)
          .sort((a, b) => b.distance - a.distance)
          .slice(0, limit);
        return changes.length
          ? `<ul class="live-impact-list">${changes.map((item) => `<li>${crest(item.clubId, 28)}<span class="live-impact-text"><strong>${longName(item.clubId)}</strong><span>Antes: ${escapeHtml(ux.valueText(item.before, pct))}</span></span><span class="live-impact-value"><strong>${escapeHtml(ux.valueText(item.now, pct))}</strong><span>até ${Math.round(item.distance * 100)} p.p.</span></span></li>`).join("")}</ul>`
          : '<p class="live-impact-empty">Nenhuma faixa mudou 1 p.p. ou mais.</p>';
      }
      const moves = [];
      result.clubs.forEach((now, clubId) => {
        if (filter === "mine" && clubId !== controller.selected) return;
        const before = baseline.clubs.get(clubId);
        METRICS.forEach((metric) => {
          if (filter !== "all" && filter !== "mine" && metric.filter !== filter) return;
          const delta = now[metric.key] - before[metric.key];
          if (filter !== "mine" && Math.abs(delta) < 0.01) return;
          const settledValue = (value) => value < 0.005 || value > 0.995;
          if (settledValue(now[metric.key]) && settledValue(before[metric.key])) return;
          moves.push({ clubId, metric, now: now[metric.key], before: before[metric.key], delta });
        });
      });
      moves.sort((left, right) => Math.abs(right.delta) - Math.abs(left.delta));
      const shown = moves.slice(0, Math.min(limit, filter === "all" ? 5 : 6));
      if (!shown.length)
        return `<p class="live-impact-empty">Nenhuma probabilidade mudou 1 ponto percentual ou mais desde o início da rodada${filter === "all" ? "" : " neste filtro"}.</p>`;
      return `<ul class="live-impact-list">${shown
        .map((move) => {
          const points = Math.round(Math.abs(move.delta) * 100);
          const arrow = Math.abs(move.delta) < 0.005 ? "=" : move.delta > 0 ? "▲" : "▼";
          const bad = move.metric.key === "relegation" ? move.delta > 0 : move.delta < 0;
          return `<li>${crest(move.clubId, 28)}
          <span class="live-impact-text"><strong>${longName(move.clubId)} · ${move.metric.label}</strong><span>${escapeHtml(gameNote(model, move.clubId))} · era ${pct(move.before)}</span></span>
          <span class="live-impact-value"><strong>${pct(move.now)}</strong><span class="${Math.abs(move.delta) < 0.005 ? "" : bad ? "change-down" : "change-up"}">${arrow} ${points} p.p.</span></span></li>`;
        })
        .join("")}</ul>`;
    }

    function chipsHtml() {
      return FILTERS.map(
        ([key, label]) =>
          `<button type="button" class="chip" data-live-filter="${key}" aria-pressed="${controller.filter === key}">${label}</button>`,
      ).join("");
    }

    // Por clube, a disputa mais aberta entre título, G4 e queda (a mais longe de 0% e de 100%).
    function effectLine(match, result) {
      const groups = new Map();
      [match.home_id, match.away_id].forEach((clubId) => {
        const values = result.clubs.get(clubId);
        const metric = METRICS.map((item) => ({ item, value: values[item.key] }))
          .filter((entry) => entry.value >= 0.01 && entry.value <= 0.99)
          .sort((left, right) => Math.min(right.value, 1 - right.value) - Math.min(left.value, 1 - left.value))[0];
        if (!metric) return;
        if (!groups.has(metric.item.short)) groups.set(metric.item.short, []);
        groups.get(metric.item.short).push(`${shortName(clubId)} ${pct(metric.value)}`);
      });
      return [...groups.entries()]
        .map(([label, parts]) => `<span><b>${label}:</b> ${parts.join(" · ")}</span>`)
        .join("");
    }

    function updateStandings() {
      const result = controller.result;
      const model = controller.model;
      if (!result || !model) return;
      const rows = controller.tableRows || tables(model);
      const metric = selectedMetric();
      const phase = ux.roundPhase(model.roundMatches);
      const shown = ux.standingsWindow(rows, controller.selected, metric.key);
      main.querySelector("#live-now-title").textContent =
        phase === "pre" ? "Tabela antes da rodada" : "Tabela provisória";
      main.querySelector("#live-table-context").textContent =
        `${metric.label} · ${shown.length} de ${rows.length} clubes${phase === "pre" ? "" : " · se terminasse assim"}`;
      const markup = `<table class="live-table live-compact live-focused-table">
        <caption class="visually-hidden">Recorte da classificação por disputa, com o clube selecionado</caption>
        <thead><tr><th scope="col">#</th><th scope="col" class="left">Clube</th><th scope="col">Pts</th><th scope="col">${metric.label}</th></tr></thead>
        <tbody>${shown.map((row) => `<tr${row.club_id === controller.selected ? ' class="is-own"' : ""}><td class="pos">${row.position}</td><td class="left club">${crest(row.club_id, 18)} ${clubName(row.club_id)}</td><td><strong>${row.points}</strong></td><td>${escapeHtml(ux.valueText(ux.metricRange(result.clubs.get(row.club_id), metric.key), pct))}</td></tr>`).join("")}</tbody></table>`;
      if (controller.standingsMarkup !== markup) {
        main.querySelector("#live-now").innerHTML = markup;
        controller.standingsMarkup = markup;
      }
      updateScoreboard(model);
    }

    function updateMovements(model, result, baseline) {
      const section = main.querySelector("#live-movements");
      section.hidden = ux.roundPhase(model.roundMatches) === "pre";
      if (section.hidden) return;
      main.querySelector("#live-impact-preview").innerHTML = impactHtml(model, result, baseline, "all", 3);
      const filters = main.querySelector("#live-filters");
      if (!filters.children.length) {
        filters.innerHTML = chipsHtml();
        filters.querySelectorAll("[data-live-filter]").forEach((button) =>
          button.addEventListener("click", () => {
            controller.filter = button.dataset.liveFilter;
            filters
              .querySelectorAll("[data-live-filter]")
              .forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
            if (controller.result && controller.model && controller.baseline)
              main.querySelector("#live-impact").innerHTML = impactHtml(
                controller.model,
                controller.result,
                controller.baseline,
              );
          }),
        );
      }
      main.querySelector("#live-impact").innerHTML = impactHtml(model, result, baseline);
    }

    async function draw(model) {
      const run = ++controller.run;
      const rows = tables(model);
      const hasScores = model.roundMatches.some((item) => item.state !== "scheduled");
      const trackedClub = controller.selected;
      body.setAttribute("aria-busy", "true");
      const track = {
        clubId: trackedClub,
        matchIds: model.roundMatches.filter((item) => item.state !== "finished").map((item) => item.match.match_id),
      };
      if (!controller.baseline) {
        controller.baseline = await simulate(model, { baseline: true, ...(!hasScores ? { track } : {}) });
        controller.baselineTrackedClub = !hasScores ? trackedClub : "";
      }
      const result =
        !hasScores && controller.baselineTrackedClub === trackedClub
          ? controller.baseline
          : await simulate(model, { baseline: !hasScores, track });
      if (controller.stopped || run !== controller.run) return;
      controller.result = result;
      controller.model = model;
      controller.trackedClub = trackedClub;
      controller.calculatedAt = Date.now();
      if (hasScores && !controller.error && controller.freshness !== "connected_stale_scores") {
        controller.history = ux.recordHistory(controller.history, result, controller.calculatedAt);
        ux.saveHistory(storage, ux.historyKey(snapshot, model.round), controller.history);
      }
      controller.tableRows = rows;
      controller.tv?.update({
        round: model.round,
        rows,
        matches: model.roundMatches,
        result,
        baseline: controller.baseline,
        calculatedAt: controller.calculatedAt,
        ended: false,
      });
      roundShown = model.round;
      main.querySelector("#live-title").textContent = `Ao vivo · R${model.round}`;
      main.querySelector("#live-personal").hidden = false;
      main.querySelector("#live-season-ended").hidden = true;
      body.hidden = false;
      updatePersonal();
      updateTimeline();
      updateMovements(model, result, controller.baseline);
      main.querySelector("#live-table-full").innerHTML = tableHtml(rows);
      main.querySelector("#live-chances-note").textContent =
        `${result.simulations.toLocaleString("pt-BR")} simulações. Variação escalar em pontos percentuais desde antes da rodada; vagas continentais em faixa entre ${result.scenarios} cenários externos.`;
      main.querySelector("#live-chances").innerHTML = chancesHtml(rows, result, controller.baseline);
      body.setAttribute("aria-busy", "false");
    }

    async function refresh(force) {
      if (controller.stopped) return;
      if (controller.refreshing) {
        if (force) controller.pendingRefresh = true;
        return;
      }
      controller.refreshing = true;
      const button = main.querySelector("#live-refresh");
      if (button) button.disabled = true;
      try {
        try {
          const rows = await fetchLiveRows(snapshot.season);
          if (controller.stopped) return;
          controller.rows = rows;
          if (window.AIndaDaLiveTab) window.AIndaDaLiveTab(rows);
          controller.updatedAt = Date.now();
          controller.error = "";
        } catch (error) {
          controller.error =
            error && error.message === "sem servidor"
              ? "Modo ao vivo sem servidor configurado: mostrando só a edição publicada."
              : "Não deu para buscar os placares agora. Tentando de novo em 15 segundos.";
        }
        if (controller.stopped) return;
        let model = prepare(snapshot, controller.rows);
        if (model.round !== null && (!controller.error || controller.historyRound !== model.round))
          await syncHistory(model.round);
        if (controller.stopped) return;
        const latest = controller.historyRows[controller.historyRows.length - 1];
        let freshness = ux.freshness(
          controller.historyAvailable ? latest : null,
          controller.updatedAt,
          controller.error,
        );
        const phase = ux.roundPhase(model.roundMatches);
        if (
          !controller.error &&
          ((freshness === "round_not_started" && phase !== "pre") ||
            (freshness === "round_finished" && phase !== "final"))
        )
          freshness = "history_unavailable";
        controller.freshness = freshness;
        if (controller.error && controller.result) {
          model = controller.model;
        } else if (freshness === "connected_stale_scores" && latest) {
          model = prepare(snapshot, controller.rows, Date.parse(latest.observed_at));
        }
        const messages = {
          connected_fresh: "Dados recentes",
          connected_stale_scores: "Placares desatualizados",
          last_valid_cached: "Exibindo última informação válida",
          source_unavailable: "Fonte indisponível",
          history_unavailable: "Horário da fonte não confirmado",
          round_not_started: "Aguardando início",
          round_finished: "Rodada encerrada · provisório",
        };
        const invalidKnown = controller.rows.some(
          (row) =>
            row &&
            matchById.has(row.match_id) &&
            matchById.get(row.match_id).status !== "finished" &&
            (!validRow(row) || (row.season !== undefined && Number(row.season) !== Number(snapshot.season))),
        );
        const warning =
          invalidKnown ||
          ["connected_stale_scores", "last_valid_cached", "source_unavailable", "history_unavailable"].includes(
            freshness,
          );
        const statusText =
          invalidKnown && !controller.error ? "Dados incompletos · confira a atualização" : messages[freshness];
        const statusMarkup = `<span class="live-badge${warning ? " is-warning" : ""}">${escapeHtml(statusText)}</span>${latest ? ` <span class="note">Observação: ${brasiliaTime(latest.observed_at)}</span>` : controller.updatedAt ? ` <span class="note">Consulta: ${brasiliaTime(controller.updatedAt)}</span>` : ""}`;
        if (controller.statusMarkup !== statusMarkup) {
          stamp.innerHTML = statusMarkup;
          controller.statusMarkup = statusMarkup;
        }
        main.querySelector("#live-diagnostics").innerHTML =
          `<p class="note">${latest ? `Última observação do monitor: ${brasiliaTime(latest.observed_at)}. ` : "Sem horário de observação confirmado. "}${controller.updatedAt ? `Última consulta: ${brasiliaTime(controller.updatedAt)}. ` : ""}Consulta automática a cada 15 segundos. A fonte pode ter atraso. ${controller.error ? escapeHtml(controller.error) : ""}</p>${model.ignored ? `<p class="note">${model.ignored} registro(s) de placar não utilizado(s): identificador desconhecido, temporada diferente ou registro inválido. Confira a cobertura da rodada.</p>` : ""}`;
        controller.tv?.update({
          status: statusText,
          warning,
          freezeLive: ["connected_stale_scores", "last_valid_cached", "source_unavailable"].includes(freshness),
          observedAt: latest?.observed_at ?? null,
          fetchedAt: controller.updatedAt,
        });
        const signature = JSON.stringify([
          model.round,
          model.ignored,
          controller.selected,
          freshness,
          ...model.roundMatches.map((item) => [
            item.match.match_id,
            item.state,
            item.homeGoals,
            item.awayGoals,
            item.minute,
            item.stale,
          ]),
        ]);
        if (controller.error && controller.result && controller.trackedClub === controller.selected) {
          updateScoreboard(controller.model);
          updateTimeline();
          return;
        }
        if (!force && signature === controller.signature) {
          reconstructHistory(model);
          return;
        }
        controller.signature = signature;
        if (model.round === null) {
          controller.tv?.update({ ended: true, result: null, round: null, status: "Temporada encerrada" });
          main.querySelector("#live-personal").hidden = true;
          body.hidden = true;
          main.querySelector("#live-season-ended").hidden = false;
          body.setAttribute("aria-busy", "false");
          return;
        }
        await draw(model);
        reconstructHistory(model);
      } catch (error) {
        if (!controller.stopped) {
          controller.signature = null;
          body.setAttribute("aria-busy", "false");
          stamp.textContent = "Não foi possível atualizar o cálculo. A última projeção válida permanece na tela.";
          controller.statusMarkup = null;
          controller.tv?.update({ status: "Falha no cálculo · última projeção válida", warning: true });
        }
      } finally {
        controller.refreshing = false;
        if (button && !controller.stopped) button.disabled = false;
        if (!controller.stopped && controller.pendingRefresh) {
          controller.pendingRefresh = false;
          refresh(true);
        }
      }
    }

    controller.onVisibility = () => {
      if (!document.hidden) refresh(false);
    };
    main.querySelector("#live-refresh").addEventListener("click", () => refresh(false));
    document.addEventListener("visibilitychange", controller.onVisibility);
    controller.timer = setInterval(() => {
      if (!location.hash.startsWith("#/ao-vivo")) {
        controller.stop();
        return;
      }
      if (!document.hidden) refresh(false);
    }, POLL_MS);
    refresh(true);
  }

  function stop() {
    if (active) active.stop();
  }

  root.LiveRound = {
    render,
    stop,
    fetchLiveRows,
    fetchHistoryPage,
    clockMinute,
    clockAdded,
    isStaleRow,
    prepare,
    tables,
    simulate,
    allocateSlots,
    parseScenario,
    liveDistribution,
    outcomeChances,
    RULES,
  };
})(typeof window !== "undefined" ? window : globalThis);
