/* Rodada atual das ligas europeias (#/rodada em /la-liga/ e /premier-league/), versão enxuta da aba da Série A.
   Só apresenta o que vem em data/current-round.json (jogos, placares e o ponto de partida das zonas) e em forecast.json
   (probabilidades de agora): não calcula probabilidade. O relógio do aparelho só troca "a jogar" por "aguardando placar". */
(function (root) {
  "use strict";

  const TIME_ZONE = "America/Sao_Paulo";
  const HOUR_MS = 3600000;
  const OVERDUE_HOURS = 4;
  const NOISE_FLOOR = 0.01;
  const MOVEMENT_MIN = 0.02;
  const MOVEMENTS_SHOWN = 6;
  const MINUS = "−";
  const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;
  const STATES = { in_progress: "Rodada atual", finished: "Última rodada" };

  const isNumber = (value) => typeof value === "number" && Number.isFinite(value);
  const isProbability = (value) => isNumber(value) && value >= 0 && value <= 1;
  const stampOf = (value) => { const stamp = typeof value === "string" ? Date.parse(value) : NaN; return Number.isNaN(stamp) ? null : stamp; };
  const hasScore = (match) => match.status === "finished" && Number.isInteger(match.home_goals) && Number.isInteger(match.away_goals);
  const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);
  const clock = (stamp) => new Date(stamp).toLocaleTimeString("pt-BR", { timeZone: TIME_ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const longDay = (day) => new Date(`${day}T12:00:00Z`).toLocaleDateString("pt-BR", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long" });

  /* Junta current-round.json ao forecast. null quando não há rodada ou o arquivo não é desta edição (a aba mostra o aviso). */
  function prepare(forecast, payload) {
    if (!forecast || !payload || typeof payload !== "object") return null;
    const round = payload.round;
    if (!round || !STATES[round.state] || !Number.isInteger(round.round_number) || !Array.isArray(round.matches)) return null;
    if (payload.model_version !== forecast.model_version || payload.data_version !== forecast.data_version) return null;
    const byId = new Map(round.matches.map((match) => [match.match_id, match]));
    const rescheduledIds = new Set((round.rescheduled_match_ids || []).filter((id) => byId.has(id)));
    const listed = (round.match_ids || []).filter((id) => !rescheduledIds.has(id)).map((id) => byId.get(id)).filter(Boolean);
    const rescheduled = [...rescheduledIds].map((id) => byId.get(id));
    if (!listed.length && !rescheduled.length) return null;
    return {
      number: round.round_number,
      inProgress: round.state === "in_progress",
      label: STATES[round.state],
      updatedAt: stampOf(payload.updated_at) ?? stampOf(forecast.generated_at),
      listed, rescheduled, rescheduledIds,
      baseline: round.baseline && round.baseline.zones && round.baseline.n_simulations > 0 ? round.baseline : null,
    };
  }

  function matchState(match, info, now) {
    if (hasScore(match)) return { kind: "finished", text: "encerrado" };
    if (info.rescheduledIds.has(match.match_id) || match.status === "postponed" || match.status === "cancelled") return { kind: "postponed", text: "adiado" };
    const kickoff = stampOf(match.kickoff_utc);
    if (kickoff !== null && now >= kickoff) return { kind: "waiting", text: "aguardando placar", overdue: now - kickoff >= OVERDUE_HOURS * HOUR_MS };
    return { kind: "upcoming", text: "a jogar" };
  }

  function route(S) {
    const { escapeHtml, pct } = S;
    const signed = (delta) => `${delta > 0 ? "+" : MINUS}${Math.round(Math.abs(delta) * 100)}`;
    const changeClass = (zone, delta) => ((zone.kind === "down") === (delta > 0) ? "change-down" : "change-up");

    function matchRow(match, info, now) {
      const status = matchState(match, info, now);
      const kickoff = stampOf(match.kickoff_utc);
      const meta = [];
      if (Number.isInteger(match.round) && match.round !== info.number) meta.push(`Jogo atrasado da rodada ${match.round}.`);
      let center = "×";
      if (status.kind === "finished") center = `${match.home_goals} × ${match.away_goals}`;
      else if (status.kind === "postponed") { center = "adiado"; meta.push(ISO_DAY.test(match.match_date) && info.rescheduledIds.has(match.match_id) ? `Remarcado para ${escapeHtml(longDay(match.match_date))}.` : "Data a definir."); }
      else if (status.kind === "waiting") meta.push(status.overdue ? "O placar ainda não chegou da fonte de dados. Até chegar, as probabilidades tratam este jogo como não disputado." : `Começou às ${clock(kickoff)}. O placar entra depois do fim do jogo, com atraso.`);
      const badgeClass = status.kind === "postponed" || status.overdue ? " is-alert" : "";
      const team = (clubId) => `<span class="mc-team">${S.crest(clubId, 36)}<span>${escapeHtml(S.nameOf(clubId))}</span></span>`;
      const odds = status.kind === "finished" || status.kind === "postponed" || ![match.p_home, match.p_draw, match.p_away].every(isProbability) ? "" : (() => {
        const top = Math.max(match.p_home, match.p_draw, match.p_away);
        const pill = (value, label) => `<span class="mc-odd${value === top ? " is-top" : ""}"><strong>${pct(value)}</strong><span>${escapeHtml(label)}</span></span>`;
        return `<div class="mc-odds">${pill(match.p_home, S.shortOf(match.home_id))}${pill(match.p_draw, "Empate")}${pill(match.p_away, S.shortOf(match.away_id))}</div>`;
      })();
      return `<li class="mc round-mc is-${status.kind}"><div class="mc-top"><span class="rm-time">${kickoff === null ? "a definir" : clock(kickoff)}</span><span class="mc-badge${badgeClass}">${status.text}</span></div>
        <div class="mc-teams">${team(match.home_id)}<span class="mc-center${status.kind === "finished" ? "" : " is-vs"}">${center}</span>${team(match.away_id)}</div>
        ${odds}${meta.length ? `<p class="rm-meta">${meta.join(" ")}</p>` : ""}</li>`;
    }

    function matchesBlock(info, now) {
      const days = new Map();
      info.listed.forEach((match) => {
        const day = ISO_DAY.test(match.match_date) ? match.match_date : "";
        if (!days.has(day)) days.set(day, []);
        days.get(day).push(match);
      });
      const byKickoff = (left, right) => (stampOf(left.kickoff_utc) ?? Infinity) - (stampOf(right.kickoff_utc) ?? Infinity);
      const sections = [...days.keys()].sort().map((day) => `<section class="round-day"><h3>${day ? escapeHtml(capitalize(longDay(day))) : "Data a definir"}</h3><ol class="round-matches mc-list">${days.get(day).slice().sort(byKickoff).map((match) => matchRow(match, info, now)).join("")}</ol></section>`);
      if (info.rescheduled.length) sections.push(`<section class="round-day"><h3>Fora das datas da rodada</h3><ol class="round-matches mc-list">${info.rescheduled.map((match) => matchRow(match, info, now)).join("")}</ol></section>`);
      return `<h2>Jogos</h2><p class="note">Horários de Brasília.</p>${sections.join("")}`;
    }

    /* Variações por clube e zona: só se subtrai e se aplica o limiar de ruído; valor nenhum é alterado. */
    function comparison(info, forecast) {
      if (!info.baseline) return null;
      const rows = forecast.teams.slice().sort((left, right) => left.position - right.position).map((team) => {
        const before = info.baseline.zones[team.club_id] || {};
        const cells = forecast.zones.map((zone) => {
          const now = team.zones[zone.zone_id];
          const start = isProbability(before[zone.zone_id]) ? before[zone.zone_id] : null;
          const delta = start === null || !isNumber(now) ? null : now - start;
          const noise = delta === null ? 0 : 2 * Math.sqrt(start * (1 - start) / info.baseline.n_simulations + now * (1 - now) / forecast.n_simulations);
          return { zone, now, start, delta, shown: delta !== null && Math.abs(delta) >= Math.max(NOISE_FLOOR, noise) };
        });
        return { team, cells };
      });
      const movements = rows.flatMap((row) => row.cells.filter((cell) => cell.shown).map((cell) => ({ team: row.team, ...cell })))
        .sort((left, right) => Math.abs(right.delta) - Math.abs(left.delta));
      return { rows, movements };
    }

    function changesBlock(info, forecast, anyFinished) {
      const compared = comparison(info, forecast);
      if (!compared) return "";
      const withVariation = anyFinished;
      const top = compared.movements[0];
      const lede = !withVariation ? "Nenhum jogo da rodada terminou ainda, então as probabilidades não mudaram."
        : top ? `${info.inProgress ? "Até agora, a maior mudança é" : "A maior mudança foi"}: ${escapeHtml(top.team.name)}, ${escapeHtml(top.zone.label)}, de ${pct(top.start)} para ${pct(top.now)}.`
          : "Nenhuma probabilidade mudou além do ruído das simulações.";
      const list = withVariation ? compared.movements.filter((item) => Math.abs(item.delta) >= MOVEMENT_MIN).slice(0, MOVEMENTS_SHOWN) : [];
      const rows = compared.rows.map((row) => `<tr><th scope="row" class="left club"><span class="club-cell" title="${escapeHtml(row.team.name)}">${S.crest(row.team.club_id, 20)}<span>${escapeHtml(row.team.short_name || row.team.name)}</span></span></th>${row.cells.map((cell) => {
        if (!isNumber(cell.now)) return "<td>–</td>";
        if (withVariation && cell.start === 0 && cell.now === 0) return "<td>–</td>";
        const variation = !withVariation || cell.start === null ? "" : cell.shown
          ? `<span class="range"><span class="visually-hidden">variação: </span><span class="${changeClass(cell.zone, cell.delta)}">${signed(cell.delta)}</span></span>`
          : `<span class="range"><span aria-hidden="true">=</span><span class="visually-hidden">sem variação além do ruído</span></span>`;
        return `<td>${pct(cell.now)}${variation}</td>`;
      }).join("")}</tr>`).join("");
      return `<h2>O que mudou desde o início da rodada</h2>
        <p class="note">${lede} Início da rodada = probabilidades com os resultados conhecidos antes do primeiro jogo, recalculadas com o modelo de hoje (${escapeHtml(forecast.model_version)}); não é necessariamente o que o site mostrava naquela hora.</p>
        ${list.length ? `<ul class="changes">${list.map((item) => `<li>${S.crest(item.team.club_id, 20)} ${escapeHtml(item.team.name)}: ${escapeHtml(item.zone.label)} de ${pct(item.start)} para ${pct(item.now)} (<span class="${changeClass(item.zone, item.delta)}">${signed(item.delta)} p.p.</span>)</li>`).join("")}</ul>` : ""}
        <div class="table-scroll"><table class="round-changes"><caption>Probabilidades agora</caption>
          <thead><tr><th scope="col" class="left">Clube</th>${forecast.zones.map((zone) => `<th scope="col">${escapeHtml(zone.label)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
        ${withVariation ? `<p class="note">Embaixo de cada probabilidade, a variação desde o início da rodada em pontos percentuais; "=" quando a diferença fica dentro do ruído das simulações.</p>` : ""}`;
    }

    function headline(info) {
      const own = info.listed.filter((match) => match.round === info.number);
      const counted = own.filter((match) => matchState(match, info, 0).kind !== "postponed");
      const finished = counted.filter(hasScore).length;
      if (!info.inProgress) return `Rodada ${info.number} encerrada`;
      return finished ? `Rodada ${info.number}: ${finished} de ${counted.length} jogos encerrados` : `Rodada ${info.number}: nenhum jogo encerrado ainda`;
    }

    function render() {
      return `<section class="lr" aria-labelledby="lr-title"><h1 class="race-heading" id="lr-title">Rodada atual</h1><div id="lr-body" aria-busy="true"><div class="skeleton-page"><span class="skeleton sk-card"></span><span class="skeleton sk-card"></span></div></div></section>`;
    }

    async function after(data, main) {
      const body = main.querySelector("#lr-body");
      let info = null;
      try {
        const response = await fetch("data/current-round.json", { cache: "no-cache" });
        if (response.ok) info = prepare(data, await response.json());
      } catch (error) { info = null; }
      if (!main.contains(body)) return;
      body.setAttribute("aria-busy", "false");
      if (!info) { body.innerHTML = `<p class="live-empty" role="status"><strong>Sem rodada para mostrar agora.</strong> Quando houver uma rodada em andamento ou encerrada nesta edição, ela aparece aqui.</p>`; return; }
      const title = main.querySelector("#lr-title");
      if (title) title.textContent = info.label;
      const anyFinished = [...info.listed, ...info.rescheduled].some(hasScore);
      const stamp = info.updatedAt === null ? "" : `<p class="note round-updated"><strong>Atualizado às ${clock(info.updatedAt)} de ${escapeHtml(new Date(info.updatedAt).toLocaleDateString("pt-BR", { timeZone: TIME_ZONE, weekday: "long", day: "numeric", month: "long" }).replace("-feira", ""))} (horário de Brasília).</strong></p>`;
      // No celular a explicação longa fica recolhida (D-048); a frase curta "não é ao vivo" continua à vista.
      const note = info.inProgress
        ? `<details class="note round-howto"><summary>Não é ao vivo: cada placar entra algumas horas depois do apito.</summary>
          <p class="note">O placar aparece na atualização seguinte do site, quando a fonte de dados registra o resultado e as simulações são refeitas. Recarregue a página para ver a mais recente. Para o placar em tempo real, veja a aba Ao vivo.</p></details>`
        : `<p class="note">Esta rodada não muda mais, a não ser que a fonte corrija um placar.</p>`;
      const analysis = !info.inProgress && info.baseline
        ? `<p class="note"><a href="#/rodadas/${info.number}">Análise completa da rodada ${info.number} em Rodadas</a> (recalculada com os resultados até a véspera de cada rodada; os números podem diferir um pouco dos daqui).</p>` : "";
      body.innerHTML = `<h2 class="race-heading">${escapeHtml(headline(info))}</h2>${stamp}${note}${matchesBlock(info, Date.now())}${changesBlock(info, data, anyFinished)}${analysis}`;
    }

    return { id: "rodada", label: "Rodada atual", render, after };
  }

  root.AIndaDaLeagueRound = { route, prepare, matchState };
})(typeof window !== "undefined" ? window : globalThis);
