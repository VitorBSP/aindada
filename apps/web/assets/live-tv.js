(function liveTV(root) {
  "use strict";
  const isProbability = (value) => Number.isFinite(value) && value >= 0 && value <= 1;
  const safeRange = (value) =>
    isProbability(value)
      ? { min: value, max: value }
      : value && isProbability(value.min) && isProbability(value.max) && value.min <= value.max
        ? { min: value.min, max: value.max }
        : null;
  const formatRange = (range, pct) =>
    !range ? "–" : range.min === range.max ? pct(range.min) : `${pct(range.min)} – ${pct(range.max)}`;
  const scalarDelta = (current, previous) =>
    current && previous && current.min === current.max && previous.min === previous.max
      ? (current.min - previous.min) * 100
      : null;
  const pp = (value) => (value === null ? "–" : `${value > 0 ? "+" : ""}${value.toFixed(1).replace(".", ",")} p.p.`);
  const validTime = (stamp) =>
    stamp !== null && stamp !== undefined && stamp !== "" && Number.isFinite(new Date(stamp).getTime());
  const timestamp = (stamp) =>
    validTime(stamp)
      ? new Date(stamp).toLocaleString("pt-BR", {
          timeZone: "America/Sao_Paulo",
          day: "2-digit",
          month: "2-digit",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })
      : "–";
  const timeOnly = (stamp) =>
    validTime(stamp)
      ? new Date(stamp).toLocaleTimeString("pt-BR", {
          timeZone: "America/Sao_Paulo",
          hour: "2-digit",
          minute: "2-digit",
        })
      : "–";
  const colors = new Set(["--title", "--ink", "--positive", "--libertadores", "--sudamericana", "--danger"]);
  const metricColor = (metric) => (colors.has(metric.color) ? `var(${metric.color})` : "var(--ink)");
  function parseHash(hash) {
    const match = /^#\/ao-vivo\/tv(?:\?([^#]*))?$/.exec(hash || "");
    if (!match) return null;
    const params = {};
    for (const pair of (match[1] || "").split("&")) {
      const [key, value = ""] = pair.split("=");
      if (!["clube", "disputa"].includes(key)) continue;
      try {
        params[key] = decodeURIComponent(value.replace(/\+/g, " "));
      } catch (error) {
        params[key] = "";
      }
    }
    return { club: params.clube || "", metric: params.disputa || "" };
  }
  const tvHash = (club, metric) =>
    `#/ao-vivo/tv?clube=${encodeURIComponent(club)}&disputa=${encodeURIComponent(metric)}`;
  const chooseMetric = (metrics, requested) =>
    metrics.find((metric) => metric.key === requested) ||
    metrics.find((metric) => metric.key === "permanence") ||
    metrics[0];
  function standingsSlice(rows, metric, clubId, maxRows = 8) {
    const ordered = [...rows].sort((left, right) => left.position - right.position);
    if (ordered.length <= maxRows) return ordered;
    const selected = ordered.find((row) => row.club_id === clubId);
    const first = Number.isInteger(metric.first) ? metric.first : 1;
    const last = Number.isInteger(metric.last) ? metric.last : first;
    const anchor = metric.kind === "down" || metric.key === "permanence" ? first : last;
    const start = Math.max(0, Math.min(ordered.length - maxRows, anchor - Math.ceil(maxRows / 2)));
    const window = ordered.slice(start, start + maxRows);
    if (selected && !window.some((row) => row.club_id === clubId)) {
      window[selected.position < window[0].position ? 0 : window.length - 1] = selected;
    }
    return window.sort((left, right) => left.position - right.position);
  }
  function matchPresentation(item) {
    if (item.state === "scheduled")
      return {
        score: "–",
        label: validTime(item.match.kickoff_utc) ? `${timeOnly(item.match.kickoff_utc)} · A jogar` : "A jogar",
        tone: "neutral",
      };
    if (!Number.isInteger(item.homeGoals) || !Number.isInteger(item.awayGoals))
      return { score: "–", label: "Sem placar válido", tone: "warning" };
    const score = `${item.homeGoals} × ${item.awayGoals}`;
    if (item.stale) return { score, label: "Placar desatualizado", tone: "warning" };
    if (item.state === "finished")
      return { score, label: item.official ? "Encerrado" : "Fim · provisório", tone: "neutral" };
    if (item.state === "ht") return { score, label: "Intervalo", tone: "live" };
    if (item.state === "live")
      return { score, label: Number.isInteger(item.minute) ? `${item.minute}' · Em jogo` : "Em jogo", tone: "live" };
    return { score, label: "Estado não confirmado", tone: "warning" };
  }
  function movements(rows, metric, current, baseline, getRange) {
    return rows
      .flatMap((row) => {
        const now = safeRange(getRange(current?.clubs.get(row.club_id), metric.key));
        const before = safeRange(getRange(baseline?.clubs.get(row.club_id), metric.key));
        const delta = scalarDelta(now, before);
        if (delta === null || Math.abs(delta) < 1) return [];
        return [{ clubId: row.club_id, delta, favorable: metric.kind === "down" ? delta < 0 : delta > 0 }];
      })
      .sort((left, right) => Math.abs(right.delta) - Math.abs(left.delta))
      .slice(0, 4);
  }
  function create(options) {
    const {
      document,
      host,
      competition,
      teams,
      metrics,
      escapeHtml,
      pct,
      crest,
      getRange,
      selectedClub,
      selectedMetric,
      chart,
      referenceLabel = "Antes da rodada",
    } = options;
    const opener = host.querySelector("[data-open-live-tv]");
    if (!opener || !teams.length || !metrics.length) return null;
    const teamById = new Map(teams.map((team) => [team.club_id, team]));
    const name = (id) => escapeHtml(teamById.get(id)?.name || id);
    const short = (id) => escapeHtml(teamById.get(id)?.short_name || teamById.get(id)?.name || id);
    const route = parseHash(root.location.hash);
    let clubId = teamById.has(route?.club)
      ? route.club
      : teamById.has(selectedClub?.())
        ? selectedClub()
        : teams[0].club_id;
    let metric = chooseMetric(metrics, route?.metric || selectedMetric?.());
    let data = {};
    let disposed = false;
    let lastMarkup = "";
    let previousFocus = null;
    let hasOpened = false;
    let openedByRoute = Boolean(route);
    const dialog = document.createElement("dialog");
    dialog.className = "live-tv";
    dialog.setAttribute("aria-labelledby", "live-tv-title");
    dialog.innerHTML = `<div class="tv-shell"><header class="tv-header"><div class="tv-heading"><div class="tv-brand-slot" data-tv-brand></div><p class="tv-eyebrow">${escapeHtml(competition)} · Segunda tela${options.synthetic ? " · DEMONSTRAÇÃO" : ""}</p><h1 id="live-tv-title">Modo TV</h1><p class="tv-status" data-tv-status role="status">Buscando placares…</p></div>
      <div class="tv-toolbar"><label>Clube<select data-tv-club>${[...teams]
        .sort((a, b) => a.name.localeCompare(b.name, "pt-BR"))
        .map((team) => `<option value="${escapeHtml(team.club_id)}">${escapeHtml(team.name)}</option>`)
        .join(
          "",
        )}</select></label><label>Disputa<select data-tv-metric>${metrics.map((item) => `<option value="${escapeHtml(item.key)}">${escapeHtml(item.label)}</option>`).join("")}</select></label>
      <a class="tv-button" data-tv-link target="_blank" rel="noopener noreferrer">Outra tela ↗</a><button type="button" class="tv-button" data-tv-full>Tela cheia</button><button type="button" class="tv-button tv-exit" data-tv-exit>Voltar</button></div></header>
      <div class="tv-grid" data-tv-content aria-busy="true"><p>Carregando as probabilidades…</p></div>
      <footer class="tv-footer"><span>Projeções provisórias · probabilidade não é certeza · p.p. = pontos percentuais</span><span data-tv-reference>Horários de Brasília</span></footer></div>`;
    if (!options.synthetic) {
      const brand = document.querySelector(".masthead .brand");
      if (brand)
        brand
          .querySelectorAll("img.logo-light, img.logo-dark")
          .forEach((image) => dialog.querySelector("[data-tv-brand]").append(image.cloneNode(true)));
    }
    document.body.append(dialog);
    const clubSelect = dialog.querySelector("[data-tv-club]");
    const metricSelect = dialog.querySelector("[data-tv-metric]");
    const link = dialog.querySelector("[data-tv-link]");
    const full = dialog.querySelector("[data-tv-full]");
    const fullscreenTarget = dialog.querySelector(".tv-shell");
    const content = dialog.querySelector("[data-tv-content]");
    const status = dialog.querySelector("[data-tv-status]");
    const reference = dialog.querySelector("[data-tv-reference]");
    function updateLink() {
      link.href = root.location.href.split("#")[0] + tvHash(clubId, metric.key);
      if (openedByRoute && parseHash(root.location.hash)) {
        try {
          root.history.replaceState(root.history.state, "", link.href);
        } catch (error) {
          /* O link ainda está disponível. */
        }
      }
    }
    function updateStatus() {
      const parts = [data.status || "Buscando placares…"];
      if (validTime(data.observedAt)) parts.push(`Observação: ${timestamp(data.observedAt)}`);
      else if (validTime(data.recordedAt)) parts.push(`Registro do placar: ${timestamp(data.recordedAt)}`);
      if (validTime(data.fetchedAt)) parts.push(`Consulta: ${timestamp(data.fetchedAt)}`);
      if (validTime(data.calculatedAt)) parts.push(`Cálculo: ${timestamp(data.calculatedAt)}`);
      const text = parts.join(" · ");
      if (status.textContent !== text) status.textContent = text;
      status.classList.toggle("is-warning", Boolean(data.warning));
      reference.textContent = `${data.round != null ? `Rodada ${data.round} · ` : ""}${data.result?.simulations ? `${data.result.simulations.toLocaleString("pt-BR")} simulações · ` : ""}Horários de Brasília`;
    }
    function paint() {
      if (!dialog.open) return;
      updateStatus();
      if (!data.result || !Array.isArray(data.rows) || !Array.isArray(data.matches)) {
        if (data.ended) {
          content.textContent = "Temporada encerrada. Não há jogos restantes para acompanhar.";
          lastMarkup = "";
          content.setAttribute("aria-busy", "false");
        }
        return;
      }
      const current = safeRange(getRange(data.result.clubs.get(clubId), metric.key));
      const previous = safeRange(getRange(data.baseline?.clubs.get(clubId), metric.key));
      const delta = scalarDelta(current, previous);
      const row = data.rows.find((item) => item.club_id === clubId);
      const visible = standingsSlice(data.rows, metric, clubId);
      const games = data.matches
        .map((item) => {
          const presentation = matchPresentation(
            data.freezeLive && ["live", "ht"].includes(item.state) ? { ...item, stale: true } : item,
          );
          const own = [item.match.home_id, item.match.away_id].includes(clubId);
          const side = (clubId) => `<span>${crest(clubId, 26)}${short(clubId)}</span>`;
          const otherRound = item.match.round !== data.round ? ` · R${escapeHtml(item.match.round ?? "–")}` : "";
          return [
            `<li class="tv-game${own ? " is-own" : ""}">`,
            `<div class="tv-game-score">${side(item.match.home_id)}<strong>${escapeHtml(presentation.score)}</strong>${side(item.match.away_id)}</div>`,
            `<small class="tv-game-state is-${presentation.tone}">${escapeHtml(presentation.label)}${otherRound}</small>`,
            "</li>",
          ].join("");
        })
        .join("");
      const tableRows = visible
        .map((item) => {
          const value = safeRange(getRange(data.result.clubs.get(item.club_id), metric.key));
          const move = Number.isInteger(item.before) ? item.before - item.position : 0;
          const moveMarkup = move
            ? `<small aria-label="${move > 0 ? "subiu" : "caiu"} ${Math.abs(move)}">${move > 0 ? "▲" : "▼"}${Math.abs(move)}</small>`
            : "";
          return [
            `<tr${item.club_id === clubId ? ' class="is-own"' : ""}>`,
            `<td>${item.position}${moveMarkup}</td>`,
            `<td>${crest(item.club_id, 25)}<span>${short(item.club_id)}</span></td>`,
            `<td>${item.points}</td>`,
            `<td><strong>${escapeHtml(formatRange(value, pct))}</strong></td>`,
            "</tr>",
          ].join("");
        })
        .join("");
      const moveItem = (item) =>
        `<li><span>${name(item.clubId)}</span><strong class="${item.favorable ? "is-favorable" : "is-unfavorable"}">${pp(item.delta)}</strong></li>`;
      const changes = movements(data.rows, metric, data.result, data.baseline, getRange);
      const changeMarkup = changes.length
        ? `<ul class="tv-moves">${changes.map(moveItem).join("")}</ul>`
        : '<p class="tv-note">Nenhuma variação escalar de 1 p.p. ou mais.</p>';
      const chartMarkup = chart ? chart(clubId, metric) : "";
      const gamesPanel = [
        '<section class="tv-panel tv-games-panel" aria-labelledby="tv-games-title">',
        `<h2 id="tv-games-title">Jogos <small>${data.matches.length} partidas</small></h2>`,
        games ? `<ul class="tv-games">${games}</ul>` : '<p class="tv-note">Sem jogos nesta rodada.</p>',
        "</section>",
      ].join("");
      const tableHead = [
        '<thead><tr><th scope="col">#</th><th scope="col">Clube</th><th scope="col">Pts</th>',
        `<th scope="col">${escapeHtml(metric.label)}</th></tr></thead>`,
      ].join("");
      const standingsPanel = [
        '<section class="tv-panel tv-standings" aria-labelledby="tv-table-title">',
        '<h2 id="tv-table-title">Tabela provisória</h2>',
        `<p class="tv-note">Recorte: ${visible.length} de ${data.rows.length} clubes · se os placares observados terminassem assim</p>`,
        `<div class="tv-table-scroll"><table>${tableHead}<tbody>${tableRows}</tbody></table></div>`,
        '<p class="tv-note">Probabilidades: todos os jogos restantes, não apenas a tabela parcial.</p>',
        "</section>",
      ].join("");
      const summary = row
        ? `<div class="tv-summary"><span>Posição provisória<strong>${row.position}º</strong></span><span>Pontos<strong>${row.points}</strong></span></div>`
        : "";
      const featurePanel = [
        '<section class="tv-panel tv-feature" aria-labelledby="tv-club-title">',
        `<div class="tv-club">${crest(clubId, 44)}<h2 id="tv-club-title">${name(clubId)}</h2></div>`,
        `<span class="tv-note">${escapeHtml(metric.label)}</span>`,
        `<strong class="tv-probability" style="color:${metricColor(metric)}">${escapeHtml(formatRange(current, pct))}</strong>`,
        `<p class="tv-comparison">${escapeHtml(referenceLabel)}: <strong>${escapeHtml(formatRange(previous, pct))}</strong>${delta === null ? "" : ` · ${pp(delta)}`}</p>`,
        summary,
        chartMarkup ? `<div class="tv-chart">${chartMarkup}</div>` : "",
        `<h3>O que mudou</h3>${changeMarkup}`,
        current && current.min !== current.max
          ? '<p class="tv-note">Faixa entre cenários externos, não intervalo de confiança.</p>'
          : "",
        "</section>",
      ].join("");
      const markup = [gamesPanel, standingsPanel, featurePanel].join("\n        ");
      if (markup !== lastMarkup) {
        const scrolls = [...content.querySelectorAll(".tv-panel")].map((panel) => panel.scrollTop);
        content.innerHTML = markup;
        [...content.querySelectorAll(".tv-panel")].forEach((panel, index) => {
          panel.scrollTop = scrolls[index] || 0;
        });
        lastMarkup = markup;
      }
      content.setAttribute("aria-busy", "false");
    }
    function choose() {
      if (teamById.has(clubSelect.value)) clubId = clubSelect.value;
      metric = chooseMetric(metrics, metricSelect.value);
      updateLink();
      paint();
    }
    function updateFullscreen() {
      full.textContent = document.fullscreenElement === fullscreenTarget ? "Sair da tela cheia" : "Tela cheia";
    }
    function open() {
      if (disposed || dialog.open) return;
      if (!openedByRoute && !hasOpened) {
        const requested = selectedClub?.();
        if (teamById.has(requested)) clubId = requested;
        metric = chooseMetric(metrics, selectedMetric?.() || metric.key);
      }
      hasOpened = true;
      previousFocus = document.activeElement;
      clubSelect.value = clubId;
      metricSelect.value = metric.key;
      updateLink();
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
      paint();
    }
    function onClose() {
      if (document.fullscreenElement === fullscreenTarget && document.exitFullscreen)
        document.exitFullscreen().catch(() => {});
      if (!disposed && openedByRoute && parseHash(root.location.hash)) {
        try {
          root.history.replaceState(root.history.state, "", "#/ao-vivo");
        } catch (error) {
          /* Sem efeito na leitura. */
        }
      }
      openedByRoute = false;
      if (!disposed && previousFocus?.isConnected) previousFocus.focus({ preventScroll: true });
    }
    function close() {
      if (document.fullscreenElement === fullscreenTarget && document.exitFullscreen)
        document.exitFullscreen().catch(() => {});
      if (dialog.open && typeof dialog.close === "function") dialog.close();
      else if (dialog.open) {
        dialog.removeAttribute("open");
        onClose();
      }
    }
    opener.addEventListener("click", open);
    clubSelect.addEventListener("change", choose);
    metricSelect.addEventListener("change", choose);
    dialog.querySelector("[data-tv-exit]").addEventListener("click", close);
    dialog.addEventListener("close", onClose);
    document.addEventListener("fullscreenchange", updateFullscreen);
    full.hidden = !fullscreenTarget.requestFullscreen || !document.fullscreenEnabled;
    full.addEventListener("click", async () => {
      try {
        if (document.fullscreenElement === fullscreenTarget) await document.exitFullscreen();
        else await fullscreenTarget.requestFullscreen();
        updateFullscreen();
      } catch (error) {
        full.textContent = "Tela cheia indisponível";
      }
    });
    if (openedByRoute) open();
    return {
      update(patch) {
        if (!disposed) {
          data = { ...data, ...patch };
          paint();
        }
      },
      dispose() {
        disposed = true;
        close();
        document.removeEventListener("fullscreenchange", updateFullscreen);
        opener.removeEventListener("click", open);
        dialog.remove();
      },
    };
  }
  root.AIndaDaLiveTV = {
    create,
    parseHash,
    tvHash,
    safeRange,
    scalarDelta,
    standingsSlice,
    matchPresentation,
    movements,
    chooseMetric,
  };
})(typeof window !== "undefined" ? window : globalThis);
