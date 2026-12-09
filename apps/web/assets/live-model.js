/* Modelo dos gols que faltam no modo ao vivo (Série A em live-round.js; ligas em league-live.js).
   - "atual": Poisson com os gols esperados × fração linear do tempo restante, max(0,01, (95 − min(m, 95)) / 95),
     com m = 45 no intervalo; sem efeito de expulsão. É o padrão.
   - "h011c": Variante C do H011 (notebooks/hipoteses/H011_ao_vivo_vermelho_e_ritmo.ipynb, aprovada em 2026-12-08):
     curva empírica da fração de gols restante por minuto (pontos de controle do ajuste de 2026, treinado em
     2018–2025, interpolados linearmente; 0,554 restante no intervalo) e efeito do cartão vermelho no saldo de
     expulsões: 0,686× para quem está com um a menos e 1,559× para o adversário; um de cada lado se anula.
     Sem expulsões no feed (campo ausente), conta 0 e a conta vira a Variante A (só a curva).
   A variante sai da flag explícita: `?modelo-ao-vivo=h011c` no endereço ou `window.AINDA_DA_LIVE_MODEL = "h011c"`
   antes deste arquivo. Sem flag, nada muda. Espelho em Python: src/brasileirao/live_model.py (mesmas constantes). */
(function (root) {
  "use strict";

  const MATCH_MINUTES = 95;
  const MIN_REMAINING_FRACTION = 0.01;
  const HALF_TIME_MINUTE = 45;
  // H011, ajuste de 2026 (treino 2018–2025): fração de gols restante em cada ponto de controle. Os pontos 0 (1,0) e
  // 95 (piso de 0,01, o mesmo fim do modelo atual) são âncoras; entre os pontos, interpolação linear.
  const CURVE = [
    [0, 1.0],
    [15, 0.873],
    [30, 0.742],
    [45, 0.554],
    [60, 0.398],
    [75, 0.239],
    [95, MIN_REMAINING_FRACTION],
  ];
  const RED_DOWN = 0.686;
  const RED_UP = 1.559;
  const VARIANTS = new Set(["atual", "h011c"]);

  function variantFromFlag() {
    let flag = root.AINDA_DA_LIVE_MODEL;
    try {
      const query = root.location && new URLSearchParams(root.location.search).get("modelo-ao-vivo");
      if (query) flag = query;
    } catch (error) { /* sem endereço (Node): fica a flag global */ }
    return VARIANTS.has(flag) ? flag : "atual";
  }

  const clampMinute = (minute, status) => {
    const value = status === "ht" ? HALF_TIME_MINUTE : Number.isFinite(minute) ? minute : 0;
    return Math.min(Math.max(value, 0), MATCH_MINUTES);
  };

  function linearRemaining(minute, status) {
    return Math.max(MIN_REMAINING_FRACTION, (MATCH_MINUTES - clampMinute(minute, status)) / MATCH_MINUTES);
  }

  function curveRemaining(minute, status) {
    const value = clampMinute(minute, status);
    for (let index = 1; index < CURVE.length; index += 1) {
      const [rightMinute, rightShare] = CURVE[index];
      if (value <= rightMinute) {
        const [leftMinute, leftShare] = CURVE[index - 1];
        const share = leftShare + (rightShare - leftShare) * (value - leftMinute) / (rightMinute - leftMinute);
        return Math.max(MIN_REMAINING_FRACTION, share);
      }
    }
    return MIN_REMAINING_FRACTION;
  }

  /* Contagem de expulsões do feed: ausente ou inválida conta 0 (retrocompatível com linhas e snapshots antigos). */
  const redCount = (value) => (Number.isInteger(value) && value > 0 ? value : 0);

  function redMultipliers(redsHome, redsAway) {
    const balance = Math.sign(redCount(redsHome) - redCount(redsAway));
    if (balance > 0) return [RED_DOWN, RED_UP];
    if (balance < 0) return [RED_UP, RED_DOWN];
    return [1, 1];
  }

  /* Gols esperados que faltam [mandante, visitante] no estado do jogo. `variant` padrão: a da flag. */
  function remainingRates(rateHome, rateAway, state = {}, variant = variantFromFlag()) {
    if (variant !== "h011c") {
      const fraction = linearRemaining(state.minute, state.status);
      return { home: rateHome * fraction, away: rateAway * fraction, variant: "atual" };
    }
    const fraction = curveRemaining(state.minute, state.status);
    const known = Number.isInteger(state.redsHome) || Number.isInteger(state.redsAway);
    const [homeFactor, awayFactor] = redMultipliers(state.redsHome, state.redsAway);
    return { home: rateHome * fraction * homeFactor, away: rateAway * fraction * awayFactor, variant: known ? "h011c" : "h011a" };
  }

  /* Probabilidade do resultado final [mandante, empate, visitante] dado o placar atual e os gols esperados que faltam
     (Poisson independente por lado, até MAX_GOALS gols restantes, renormalizada). */
  const MAX_GOALS = 15;

  function poissonPmf(rate) {
    const pmf = [Math.exp(-rate)];
    for (let goals = 1; goals <= MAX_GOALS; goals += 1) pmf.push(pmf[goals - 1] * rate / goals);
    return pmf;
  }

  function outcomeProbabilities(remainingHome, remainingAway, goalsHome = 0, goalsAway = 0) {
    const homePmf = poissonPmf(remainingHome);
    const awayPmf = poissonPmf(remainingAway);
    let home = 0;
    let draw = 0;
    let away = 0;
    for (let left = 0; left <= MAX_GOALS; left += 1) {
      for (let right = 0; right <= MAX_GOALS; right += 1) {
        const probability = homePmf[left] * awayPmf[right];
        const difference = goalsHome + left - goalsAway - right;
        if (difference > 0) home += probability;
        else if (difference === 0) draw += probability;
        else away += probability;
      }
    }
    const total = home + draw + away;
    return [home / total, draw / total, away / total];
  }

  root.AIndaDaLiveModel = { CURVE, MAX_GOALS, outcomeProbabilities, RED_DOWN, RED_UP, MATCH_MINUTES, MIN_REMAINING_FRACTION, variantFromFlag, linearRemaining, curveRemaining, redMultipliers, remainingRates };
  if (typeof module !== "undefined" && module.exports) module.exports = root.AIndaDaLiveModel;
})(typeof window !== "undefined" ? window : globalThis);
