/* Final da Copa do Brasil 2026 (06/12, jogo único, campo neutro): probabilidade de título ao vivo.
   Modelo experimental: gols esperados em campo neutro (média das duas ordens de mando, ratings finais da Série A 2026,
   modelo de gols 2016–2025). Gols que faltam por Poisson independente, proporcional ao tempo que resta (95 min);
   empate aos 90' vai aos pênaltis, tratados como 50/50 (sem prorrogação). Placar ao vivo: scoreboard público da ESPN
   (decisão do dono de 2026-12-02, docs/data-sources/catalog.md), lido direto no navegador; sem ele, fica o último placar válido. */
(function (root) {
  "use strict";

  const MODEL = {
    lambdaPalmeiras: 1.7283,
    lambdaGremio: 0.8259,
    // Pré-jogo oficial do modelo (matriz de placares média das duas ordens de mando).
    pre: { palmeiras90: 0.5909, draw90: 0.2302, gremio90: 0.1789, titlePalmeiras: 0.706, titleGremio: 0.294 },
  };
  const MATCH_MINUTES = 95;
  const MAX_GOALS = 15;

  /* ---------------------------------------------------------------- Matemática (sem DOM, testada no Node) */

  function poissonPmf(rate, maximum = MAX_GOALS) {
    const values = [Math.exp(-rate)];
    for (let goals = 1; goals <= maximum; goals += 1) values.push(values[goals - 1] * rate / goals);
    return values;
  }

  const remainingFraction = (minute) => {
    const played = Math.min(Math.max(Number(minute) || 0, 0), MATCH_MINUTES);
    return (MATCH_MINUTES - played) / MATCH_MINUTES;
  };

  /* Desfecho dos 90' a partir do placar e do minuto: { palmeiras, draw, gremio }. */
  function outcome90(palmeirasGoals, gremioGoals, minute, model = MODEL) {
    const fraction = remainingFraction(minute);
    const left = poissonPmf(model.lambdaPalmeiras * fraction);
    const right = poissonPmf(model.lambdaGremio * fraction);
    let palmeiras = 0, draw = 0, gremio = 0, total = 0;
    left.forEach((pLeft, extraP) => right.forEach((pRight, extraG) => {
      const probability = pLeft * pRight;
      total += probability;
      const diff = palmeirasGoals + extraP - (gremioGoals + extraG);
      if (diff > 0) palmeiras += probability; else if (diff < 0) gremio += probability; else draw += probability;
    }));
    return { palmeiras: palmeiras / total, draw: draw / total, gremio: gremio / total };
  }

  /* Título: vitória nos 90' mais metade do empate (pênaltis 50/50). */
  const titleFrom = (result) => ({ palmeiras: result.palmeiras + result.draw / 2, gremio: result.gremio + result.draw / 2 });

  /* Estado do jogo → probabilidades. Antes do início vale o pré-jogo oficial; encerrado com vencedor é 100%/0%
     do resultado (não é estimativa); disputa de pênaltis é 50/50. */
  function probabilities(state, model = MODEL) {
    if (!state || state.phase === "pre") {
      return { ninety: { palmeiras: model.pre.palmeiras90, draw: model.pre.draw90, gremio: model.pre.gremio90 },
        title: { palmeiras: model.pre.titlePalmeiras, gremio: model.pre.titleGremio }, kind: "pre" };
    }
    if (state.phase === "final" && state.winner) {
      const palmeiras = state.winner === "palmeiras" ? 1 : 0;
      return { ninety: null, title: { palmeiras, gremio: 1 - palmeiras }, kind: "final" };
    }
    if (state.phase === "penalties") return { ninety: null, title: { palmeiras: 0.5, gremio: 0.5 }, kind: "penalties" };
    const minute = state.phase === "ht" ? 45 : state.phase === "ft" ? MATCH_MINUTES : state.minute;
    const ninety = outcome90(state.palmeiras, state.gremio, minute, model);
    return { ninety, title: titleFrom(ninety), kind: "live" };
  }

  /* ESPN (scoreboard da Copa do Brasil) → estado do jogo. A ESPN lista o Grêmio como mandante; aqui o lado vem pelo
     nome do clube, nunca pela posição. Antes do início não há placar (a ESPN manda "0", que não é 0 x 0 real). */
  function fromEspn(payload, eventId) {
    const event = (payload && payload.events || []).find((item) => String(item.id) === String(eventId));
    if (!event) return null;
    const comp = (event.competitions || [])[0] || {};
    const status = comp.status || {};
    const type = status.type || {};
    const side = (pattern) => (comp.competitors || []).find((item) => pattern.test(String((item.team || {}).displayName || "")));
    const palmeiras = side(/palmeiras/i);
    const gremio = side(/gr[eê]mio/i);
    if (!palmeiras || !gremio) return null;
    const name = String(type.name || "").toUpperCase();
    const base = { kickoff: event.date || null, observedAt: Date.now() };
    if (type.state === "pre" || name === "STATUS_SCHEDULED") return { ...base, phase: "pre" };
    const goals = (item) => Number.parseInt(item.score, 10);
    const pal = goals(palmeiras), gre = goals(gremio);
    if (!Number.isInteger(pal) || !Number.isInteger(gre)) return null;
    if (type.state === "post" || type.completed) {
      const winner = palmeiras.winner ? "palmeiras" : gremio.winner ? "gremio" : pal > gre ? "palmeiras" : pal < gre ? "gremio" : null;
      return { ...base, phase: winner ? "final" : "ft", palmeiras: pal, gremio: gre, winner };
    }
    if (/SHOOTOUT|PENALT/.test(name)) return { ...base, phase: "penalties", palmeiras: pal, gremio: gre };
    if (name === "STATUS_HALFTIME") return { ...base, phase: "ht", palmeiras: pal, gremio: gre, minute: 45 };
    if (name === "STATUS_END_OF_REGULATION" || name === "STATUS_FULL_TIME") return { ...base, phase: "ft", palmeiras: pal, gremio: gre, minute: MATCH_MINUTES };
    const clock = /^(\d{1,3})/.exec(String(status.displayClock || ""));
    const minute = clock ? Math.min(Number(clock[1]), MATCH_MINUTES) : 1;
    return { ...base, phase: "live", palmeiras: pal, gremio: gre, minute };
  }

  /* Vagas na Libertadores 2027 (Art. 6º) para cada campeão da Copa, entre os cenários da Libertadores 2026 ainda
     registrados no snapshot. Usa a alocação da Série A (window.LiveRound.allocateSlots, igual a qualification.py). */
  function libertadoresByCupChampion(snapshot, allocateSlots, parseScenario) {
    const order = [...snapshot.teams].sort((left, right) => left.current_position - right.current_position).map((team) => team.club_id);
    const result = {};
    ["palmeiras", "gremio"].forEach((champion) => {
      const scenarios = (snapshot.scenarios || []).filter((scenario) => parseScenario(scenario.scenario_id).cup_champion === champion);
      result[champion] = scenarios.map((scenario) => {
        const slots = allocateSlots(order, parseScenario(scenario.scenario_id));
        return { scenario, clubs: [...slots.libertadores.keys()] };
      });
    });
    return { order, result };
  }

  const api = { MODEL, poissonPmf, remainingFraction, outcome90, titleFrom, probabilities, fromEspn, libertadoresByCupChampion };
  root.AIndaDaCopaFinal = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
