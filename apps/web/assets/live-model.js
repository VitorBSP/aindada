/* Modelo dos gols que faltam no modo ao vivo (Série A em live-round.js; ligas em league-live.js).
   - "atual": Poisson com os gols esperados × fração linear do tempo restante, max(0,01, (95 − min(m, 95)) / 95),
     com m = 45 no intervalo; sem efeito de expulsão. Fica como rollback de um clique: `?modelo-ao-vivo=atual`.
   - "h011c" (o padrão desde a promoção decidida pelo dono em 2026-12-14): Variante C do H011 (notebooks/hipoteses/H011_ao_vivo_vermelho_e_ritmo.ipynb, aprovada em 2026-12-08):
     curva empírica da fração de gols restante minuto a minuto (H011c, ajuste de 2026, treino 2018–2025; 0,5538
     restante no intervalo) e efeito do cartão vermelho no saldo de expulsões: 0,665× para quem está com um a menos
     e 1,515× para o adversário; um de cada lado se anula. Estudo: notebooks/hipoteses/h011c_curva_por_minuto.py.
     Sem expulsões no feed (campo ausente), conta 0 e a conta vira a Variante A (só a curva).
     No acréscimo (minuto 45 ou 90 com `added` = k conhecido, coluna `added_minute` da migração 0012), a h011c usa a
     D2 do H011d (aprovada em 2026-12-14): fração restante em 45+k e 90+k, k = 0…15 (acima de 15, o valor de 15).
     Estudo: notebooks/hipoteses/h011d_acrescimos.py; tabela em notebooks/hipoteses/h011d_produto.json. Sem `added`,
     nada muda.
   A variante sai da flag: `?modelo-ao-vivo=atual` no endereço ou `window.AINDA_DA_LIVE_MODEL = "atual"` antes deste
   arquivo voltam à conta linear (rollback de um clique). Sem flag, ou com flag desconhecida, vale a h011c.
   Espelho em Python: src/brasileirao/live_model.py (mesmas constantes). */
(function (root) {
  "use strict";

  const MATCH_MINUTES = 95;
  const MIN_REMAINING_FRACTION = 0.01;
  const HALF_TIME_MINUTE = 45;
  // H011c, ajuste de 2026 (treino 2018–2025): fração de gols restante em cada minuto inteiro de 0 a 95 (curva
  // empírica, sem suavização; 90–95 linear do 89 até o piso de 0,01). Entre minutos, interpolação linear.
  const CURVE = [
    [0, 1.0], [1, 0.9965], [2, 0.9894], [3, 0.9814], [4, 0.9723], [5, 0.9656], [6, 0.9561], [7, 0.9487],
    [8, 0.9378], [9, 0.9282], [10, 0.9196], [11, 0.9103], [12, 0.9013], [13, 0.8925], [14, 0.883], [15, 0.8735],
    [16, 0.8669], [17, 0.8581], [18, 0.8495], [19, 0.8393], [20, 0.83], [21, 0.8226], [22, 0.8146], [23, 0.8054],
    [24, 0.7961], [25, 0.7857], [26, 0.7761], [27, 0.7694], [28, 0.7596], [29, 0.7509], [30, 0.7417], [31, 0.7336],
    [32, 0.7259], [33, 0.7168], [34, 0.7063], [35, 0.697], [36, 0.6873], [37, 0.6754], [38, 0.6661], [39, 0.656],
    [40, 0.6459], [41, 0.6356], [42, 0.6247], [43, 0.6167], [44, 0.6058], [45, 0.5538], [46, 0.5488], [47, 0.5418],
    [48, 0.5322], [49, 0.5217], [50, 0.512], [51, 0.5017], [52, 0.4884], [53, 0.4769], [54, 0.4656], [55, 0.4544],
    [56, 0.4424], [57, 0.4318], [58, 0.4226], [59, 0.4097], [60, 0.3978], [61, 0.3854], [62, 0.3736], [63, 0.3626],
    [64, 0.352], [65, 0.3411], [66, 0.3292], [67, 0.3177], [68, 0.3089], [69, 0.3003], [70, 0.2891], [71, 0.2776],
    [72, 0.2667], [73, 0.2566], [74, 0.2491], [75, 0.239], [76, 0.2291], [77, 0.2186], [78, 0.2063], [79, 0.1981],
    [80, 0.1867], [81, 0.175], [82, 0.1654], [83, 0.1539], [84, 0.1427], [85, 0.1324], [86, 0.1224], [87, 0.1106],
    [88, 0.1011], [89, 0.0896], [90, 0.0763], [91, 0.0631], [92, 0.0498], [93, 0.0365], [94, 0.0233],
    [95, MIN_REMAINING_FRACTION],
  ];
  // H011d, D2 (ajuste de 2026, treino 2018–2025): fração restante em 45+k e em 90+k, k = 0…15, 4 casas.
  const MAX_ADDED_MINUTE = 15;
  const STOPPAGE_FIRST_HALF = [0.5942, 0.5844, 0.5762, 0.5709, 0.5684, 0.5668, 0.5661, 0.5655, 0.5649, 0.567, 0.5682, 0.5679, 0.5705, 0.5724, 0.5706, 0.5832];
  const STOPPAGE_SECOND_HALF = [0.078, 0.0661, 0.0547, 0.0432, 0.0328, 0.0252, 0.0214, 0.0182, 0.0166, 0.0161, 0.016, 0.0175, 0.0172, 0.0183, 0.0187, 0.0241];
  const RED_DOWN = 0.665;
  const RED_UP = 1.515;
  const VARIANTS = new Set(["atual", "h011c"]);

  function variantFromFlag() {
    let flag = root.AINDA_DA_LIVE_MODEL;
    try {
      const query = root.location && new URLSearchParams(root.location.search).get("modelo-ao-vivo");
      if (query) flag = query;
    } catch (error) { /* sem endereço (Node): fica a flag global */ }
    return VARIANTS.has(flag) ? flag : "h011c";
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

  /* Fração da D2 no acréscimo: só com minuto 45 (ao vivo, não no intervalo) ou 90 e k inteiro ≥ 0; senão null. */
  function stoppageRemaining(minute, status, added) {
    if (status === "ht" || !Number.isInteger(added) || added < 0) return null;
    const table = minute === HALF_TIME_MINUTE ? STOPPAGE_FIRST_HALF : minute === 90 ? STOPPAGE_SECOND_HALF : null;
    return table ? table[Math.min(added, MAX_ADDED_MINUTE)] : null;
  }

  /* Contagem de expulsões do feed: ausente ou inválida conta 0 (retrocompatível com linhas e snapshots antigos). */
  const redCount = (value) => (Number.isInteger(value) && value > 0 ? value : 0);

  function redMultipliers(redsHome, redsAway) {
    const balance = Math.sign(redCount(redsHome) - redCount(redsAway));
    if (balance > 0) return [RED_DOWN, RED_UP];
    if (balance < 0) return [RED_UP, RED_DOWN];
    return [1, 1];
  }

  /* Gols esperados que faltam [mandante, visitante] no estado do jogo. `variant` padrão: a da flag (sem flag, h011c).
     Linha sem expulsões e sem `added_minute` (antes das migrações 0011/0012) dá a curva por minuto sem vermelho e sem
     acréscimo (não avaliada isoladamente no minuto 90; o 06 infere que fica pior que `atual` no 45+/90', por isso as
     migrações e as variáveis são pré-requisito do merge da promoção). */
  function remainingRates(rateHome, rateAway, state = {}, variant = variantFromFlag()) {
    if (variant !== "h011c") {
      const fraction = linearRemaining(state.minute, state.status);
      return { home: rateHome * fraction, away: rateAway * fraction, variant: "atual" };
    }
    const stoppage = stoppageRemaining(state.minute, state.status, state.added);
    const fraction = stoppage === null ? curveRemaining(state.minute, state.status) : stoppage;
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

  root.AIndaDaLiveModel = { CURVE, STOPPAGE_FIRST_HALF, STOPPAGE_SECOND_HALF, MAX_ADDED_MINUTE, stoppageRemaining, MAX_GOALS, outcomeProbabilities, RED_DOWN, RED_UP, MATCH_MINUTES, MIN_REMAINING_FRACTION, variantFromFlag, linearRemaining, curveRemaining, redMultipliers, remainingRates };
  if (typeof module !== "undefined" && module.exports) module.exports = root.AIndaDaLiveModel;
})(typeof window !== "undefined" ? window : globalThis);
