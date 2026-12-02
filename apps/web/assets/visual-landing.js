(function landing(root) {
  "use strict";
  const names = ["card", "ticket", "scenario", "hero"];
  const $ = (id) => document.getElementById(id);
  const visual = root.AIndaDaVisual;
  const metrics = { title: "Título", top4: "G4", relegation: "Rebaixamento" };
  const colors = ["--libertadores", "--signal", "--sudamericana", "--series-4"];
  const dashes = ["", "8 4", "2 4", "9 3 2 3"];
  const esc = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char],
    );
  const pct = visual.formatProbability;
  const range = (value) =>
    visual.probability(value)
      ? pct(value)
      : visual.probability(value?.min) && visual.probability(value?.max) && value.min <= value.max
        ? value.min === value.max
          ? pct(value.min)
          : `${pct(value.min)} – ${pct(value.max)}`
        : "–";
  const params = new URLSearchParams(root.location.search);
  const fixture = root.AINDA_DA_VISUAL_FIXTURE;
  const experiments = Boolean(fixture) || params.get("experimentos") === "1";
  function effectSet(value) {
    const parts = (value || "").split(",");
    return new Set(parts.includes("todos") ? names : names.filter((name) => parts.includes(name)));
  }
  let activeEffects = experiments ? effectSet(params.get("efeitos")) : new Set();
  let data = null,
    clubId = "",
    metric = "title",
    selected = [],
    roundIndex = 0,
    lastValue = null,
    lastScenario = null,
    pointer = null,
    touchStart = null,
    chartWidth = 0;
  let chartGeometry = { width: 640, left: 44, right: 20 };
  function effects(next) {
    activeEffects = new Set(next);
    for (const name of names) {
      document.body.classList.toggle("effect-" + name, activeEffects.has(name));
      const control = document.querySelector(`[data-effect="${name}"]`);
      if (control) control.checked = activeEffects.has(name);
    }
    $("variant-a").setAttribute("aria-pressed", String(activeEffects.size === 0));
    $("variant-b").setAttribute("aria-pressed", String(activeEffects.size === names.length));
    $("variant-status").textContent =
      activeEffects.size === 0
        ? "A · sem profundidade"
        : activeEffects.size === names.length
          ? "B · quatro efeitos"
          : "Experimento · " + activeEffects.size + " efeito(s)";
    if (experiments && !fixture) {
      try {
        const url = new URL(location.href);
        url.searchParams.set("efeitos", [...activeEffects].join(",") || "nenhum");
        history.replaceState(null, "", url);
      } catch (error) {}
    }
  }
  /* A revisão por rodada roda com menos simulações que a edição. Na rodada da edição publicada, o gráfico mostra o
     mesmo número do destaque (decisão do dono, 2026-12-02), e não um segundo valor para a mesma data. */
  function withEditionValues(row, referenceDate, lookup) {
    if (row.reference_date !== referenceDate) return row;
    const teams = Object.fromEntries(
      Object.entries(row.teams).map(([clubId, values]) => {
        const edition = lookup.get(clubId);
        if (!edition) return [clubId, values];
        const metricValues = Object.fromEntries(
          Object.keys(metrics)
            .filter((key) => visual.probability(edition[key]))
            .map((key) => [key, edition[key]]),
        );
        return [clubId, { ...values, ...metricValues }];
      }),
    );
    return { ...row, teams };
  }
  function normalize(snapshot, review) {
    if (
      !snapshot ||
      !Array.isArray(snapshot.teams) ||
      !snapshot.teams.length ||
      !snapshot.model?.model_version ||
      !snapshot.reference_date
    )
      return null;
    const teams = snapshot.teams
      .filter((team) => typeof team.club_id === "string" && typeof team.name === "string")
      .map((team) => ({ ...team, libertadores: team.libertadores_total }));
    if (!teams.length) return null;
    const lookup = new Map(teams.map((team) => [team.club_id, team]));
    const compatible =
      review?.model_version === snapshot.model.model_version &&
      review?.data_until === snapshot.reference_date &&
      (!review.data_version || !snapshot.data_version || review.data_version === snapshot.data_version);
    return {
      synthetic: false,
      season: snapshot.season,
      model_version: snapshot.model.model_version,
      reference: snapshot.reference_date,
      simulations: snapshot.n_simulations,
      teams,
      rounds:
        compatible && Array.isArray(review.rounds)
          ? review.rounds
              .filter((row) => Number.isInteger(row.round_number) && row.teams)
              .sort((a, b) => a.round_number - b.round_number)
              .map((row) => withEditionValues(row, snapshot.reference_date, lookup))
          : [],
      matches: (snapshot.matches || [])
        .filter((match) => match.status === "scheduled")
        .map((match) => ({
          ...match,
          home_name: lookup.get(match.home_id)?.name || match.home_id,
          away_name: lookup.get(match.away_id)?.name || match.away_id,
          H: match.p_home,
          D: match.p_draw,
          A: match.p_away,
        })),
    };
  }
  function team() {
    return data.teams.find((team) => team.club_id === clubId);
  }
  function getRound() {
    return data.rounds[roundIndex];
  }
  function match() {
    return data.matches.find((match) => [match.home_id, match.away_id].includes(clubId));
  }
  function updateHero(animate = true) {
    const current = team(),
      value = current[metric];
    $("edition").textContent = data.synthetic
      ? "DEMONSTRAÇÃO · TEMPORADA FICTÍCIA 2099"
      : `SÉRIE A · EDIÇÃO ${data.reference}`;
    $("hero-team").textContent = current.name;
    $("hero-metric").textContent = metrics[metric];
    visual.animate($("hero-number"), visual.probability(value) ? value : null, pct, {
      from: lastValue,
      enabled: animate,
    });
    lastValue = visual.probability(value) ? value : null;
    $("hero-facts").innerHTML =
      `<div><small>Libertadores</small><strong>${range(current.libertadores)}</strong></div><div><small>Rebaixamento</small><strong>${pct(current.relegation)}</strong></div><div><small>Posição projetada</small><strong>${Number.isFinite(current.expected_position) ? current.expected_position.toFixed(1).replace(".", ",") + "º" : "–"}</strong></div>`;
    $("hero-position").textContent = Number.isInteger(current.current_position)
      ? `${current.current_position}º lugar · ${current.current_points ?? "–"} pontos`
      : "Classificação indisponível";
    $("data-note").textContent =
      `${data.synthetic ? "Amostra fictícia · " : ""}Modelo ${data.model_version} · ${Number.isFinite(data.simulations) ? data.simulations.toLocaleString("pt-BR") + " simulações" : "Simulações não informadas"} · ${data.reference}`;
    const next = match();
    $("match-name").textContent = next ? `${next.home_name} × ${next.away_name}` : "Nenhuma partida disponível";
    $("match-open").disabled = !next;
    $("match-status").textContent = next
      ? data.synthetic
        ? "R38 fictícia · A jogar"
        : `Rodada ${next.round ?? "–"} · A jogar`
      : "Sem jogos em aberto";
    $("scenario-panel").hidden = !data.synthetic;
    $("scenario-real").hidden = data.synthetic;
    $("scenario-result").textContent = "Selecione um resultado e confirme.";
    lastScenario = null;
    if (next) {
      $("scenario-choice").innerHTML =
        `<option value="H">${esc(next.home_name)} vence</option><option value="D">Empate</option><option value="A">${esc(next.away_name)} vence</option>`;
    }
    $("scenario-run").disabled = !next || !data.scenarios?.[clubId];
  }
  function renderComparison() {
    $("comparison-options").innerHTML = data.teams
      .map(
        (current) =>
          `<label><input type="checkbox" data-club="${esc(current.club_id)}" ${selected.includes(current.club_id) ? "checked" : ""} ${current.club_id === clubId ? "disabled" : ""}>${esc(current.name)}</label>`,
      )
      .join("");
    $("compare-count").textContent = `${selected.length}/4 clubes`;
    $("comparison-options")
      .querySelectorAll("input")
      .forEach((control) =>
        control.addEventListener("change", () => {
          if (control.checked && selected.length === 4) {
            control.checked = false;
            $("compare-count").textContent = "Limite de quatro clubes";
            return;
          }
          const focused = control.dataset.club;
          selected = control.checked ? [...selected, focused] : selected.filter((id) => id !== focused);
          renderComparison();
          [...$("comparison-options").querySelectorAll("input")]
            .find((input) => input.dataset.club === focused)
            ?.focus({ preventScroll: true });
          drawChart();
        }),
      );
  }
  function series() {
    return selected.map((id, index) => ({
      id,
      index,
      name: data.teams.find((team) => team.club_id === id)?.name || id,
      values: data.rounds.map((row) => (visual.probability(row.teams?.[id]?.[metric]) ? row.teams[id][metric] : null)),
    }));
  }
  function drawChart(animate = false) {
    const rows = data.rounds,
      svg = $("history-chart");
    if (!rows.length) {
      $("history-empty").hidden = false;
      $("history-content").hidden = true;
      return;
    }
    $("history-empty").hidden = true;
    $("history-content").hidden = false;
    const w = Math.max(240, Math.round(svg.clientWidth || 640)),
      h = w < 480 ? 190 : 240,
      left = w < 480 ? 36 : 44,
      right = 18,
      top = 16,
      bottom = 28;
    chartWidth = w;
    chartGeometry = { width: w, left, right };
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    const x = (index) => left + (w - left - right) * (rows.length === 1 ? 0.5 : index / (rows.length - 1)),
      y = (value) => top + (1 - value) * (h - top - bottom);
    const lines = series(),
      current = getRound(),
      previous = rows[roundIndex - 1];
    const previousValues = [...$("chart-values").querySelectorAll("[data-series]")].map((node) => [
        node.dataset.series,
        node.dataset.value === "" ? null : Number(node.dataset.value),
      ]),
      before = new Map(previousValues);
    $("chart-round").textContent =
      `Rodada ${current.round_number}${data.synthetic ? " · fictícia" : current.reference_date ? " · " + current.reference_date : ""}`;
    $("chart-values").innerHTML = lines
      .map((line) => {
        const value = line.values[roundIndex],
          prior = previous ? line.values[roundIndex - 1] : null;
        const delta = previous
          ? visual.comparableDelta(
              value,
              prior,
              current.model_version || data.model_version,
              previous.model_version || data.model_version,
              current.round_number,
              previous.round_number,
            )
          : null;
        const swatch = `<svg width="24" height="12" aria-hidden="true"><path d="M1 6H23" stroke="var(${colors[line.index]})" stroke-width="3" stroke-dasharray="${dashes[line.index]}"/></svg>`;
        const deltaText =
          delta === null
            ? "Sem comparação válida"
            : `${delta > 0 ? "+" : ""}${delta.toFixed(1).replace(".", ",")} p.p. vs R${previous.round_number}`;
        return [
          `<div class="landing-reading"><span>${swatch}${esc(line.name)}</span>`,
          `<strong data-series="${esc(line.id)}" data-value="${value ?? ""}">`,
          `<span aria-hidden="true" data-metric-visible>${pct(value)}</span>`,
          `<span class="visually-hidden" data-metric-final>${pct(value)}</span>`,
          `</strong><small>${deltaText}</small></div>`,
        ].join("");
      })
      .join("");
    if (animate)
      $("chart-values")
        .querySelectorAll("[data-series]")
        .forEach((el) => {
          const line = lines.find((line) => line.id === el.dataset.series);
          const value = line.values[roundIndex];
          if (Number.isFinite(before.get(line.id))) visual.animate(el, value, pct, { from: before.get(line.id) });
        });
    const grid = [0, 0.25, 0.5, 0.75, 1]
      .map(
        (v) =>
          `<line x1="${left}" x2="${w - right}" y1="${y(v)}" y2="${y(v)}" class="landing-axis"/><text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${Math.round(v * 100)}%</text>`,
      )
      .join("");
    const paths = lines
      .map((line) =>
        visual
          .split(line.values)
          .map((segment) =>
            segment.length === 1
              ? `<circle cx="${x(segment[0].index)}" cy="${y(segment[0].value)}" r="3" fill="var(${colors[line.index]})"/>`
              : `<polyline points="${segment.map((p) => `${x(p.index)},${y(p.value)}`).join(" ")}" fill="none" stroke="var(${colors[line.index]})" stroke-width="3" stroke-dasharray="${dashes[line.index]}" stroke-linejoin="round"/>`,
          )
          .join(""),
      )
      .join("");
    const tickStep = Math.max(1, Math.ceil((rows.length - 1) / (w < 360 ? 4 : w < 480 ? 5 : 7)));
    const ticks = rows
      .map((row, i) =>
        i === 0 || i === rows.length - 1 || (i % tickStep === 0 && rows.length - 1 - i >= tickStep * 0.65)
          ? `<text x="${x(i)}" y="${h - 9}" text-anchor="middle">R${row.round_number}</text>`
          : "",
      )
      .join("");
    const dots = lines
      .map((line) =>
        visual.probability(line.values[roundIndex])
          ? `<circle cx="${x(roundIndex)}" cy="${y(line.values[roundIndex])}" r="5" stroke="var(${colors[line.index]})" stroke-width="3" fill="var(--surface)"/>`
          : "",
      )
      .join("");
    svg.innerHTML =
      grid +
      ticks +
      paths +
      `<line x1="${x(roundIndex)}" x2="${x(roundIndex)}" y1="${top}" y2="${h - bottom}" class="landing-cross"/>` +
      dots;
    const description = `Rodada ${current.round_number} · ${lines.map((line) => `${line.name}: ${pct(line.values[roundIndex])}`).join(" · ")}`;
    svg.setAttribute("aria-valuemax", String(rows.length - 1));
    svg.setAttribute("aria-valuenow", String(roundIndex));
    svg.setAttribute("aria-valuetext", description);
    $("round-range").max = String(rows.length - 1);
    $("round-range").value = String(roundIndex);
    $("round-range").setAttribute("aria-valuetext", description);
  }
  function chooseRound(index, animate = false) {
    const next = Math.max(0, Math.min(data.rounds.length - 1, index));
    if (next === roundIndex) return;
    roundIndex = next;
    drawChart(animate);
  }
  function choosePointer(event) {
    const svg = $("history-chart");
    const bounds = svg.getBoundingClientRect();
    const { width, left, right } = chartGeometry;
    if (bounds.width)
      chooseRound(
        Math.round(
          ((((event.clientX - bounds.left) / bounds.width) * width - left) / (width - left - right)) *
            (data.rounds.length - 1),
        ),
      );
  }
  function init(dataset) {
    data = dataset;
    clubId = data.teams[0].club_id;
    selected = [clubId];
    roundIndex = Math.max(0, data.rounds.length - 1);
    $("loading").hidden = true;
    $("demo").hidden = false;
    $("club-select").innerHTML = data.teams
      .map((current) => `<option value="${esc(current.club_id)}">${esc(current.name)}</option>`)
      .join("");
    $("club-select").addEventListener("change", () => {
      clubId = $("club-select").value;
      selected = [clubId, ...selected.filter((id) => id !== clubId)].slice(0, 4);
      updateHero();
      renderComparison();
      drawChart();
    });
    $("metric-select").addEventListener("change", () => {
      metric = $("metric-select").value;
      lastValue = null;
      updateHero(false);
      drawChart();
    });
    const svg = $("history-chart");
    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      pointer = event.pointerId;
      if (event.pointerType === "touch") {
        touchStart = { x: event.clientX, y: event.clientY, dragging: false };
        return;
      }
      svg.setPointerCapture?.(pointer);
      choosePointer(event);
    });
    svg.addEventListener("pointermove", (event) => {
      if (event.pointerType === "mouse") {
        choosePointer(event);
        return;
      }
      if (event.pointerId !== pointer) return;
      if (touchStart && !touchStart.dragging) {
        const dx = Math.abs(event.clientX - touchStart.x);
        if (dx < 8 || dx < Math.abs(event.clientY - touchStart.y)) return;
        touchStart.dragging = true;
        svg.setPointerCapture?.(pointer);
      }
      choosePointer(event);
    });
    svg.addEventListener("pointerup", (event) => {
      if (
        touchStart &&
        !touchStart.dragging &&
        event.pointerId === pointer &&
        Math.abs(event.clientX - touchStart.x) < 8 &&
        Math.abs(event.clientY - touchStart.y) < 8
      )
        choosePointer(event);
    });
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
      svg.addEventListener(type, () => {
        pointer = null;
        touchStart = null;
      });
    svg.addEventListener("keydown", (event) => {
      const next = {
        ArrowLeft: roundIndex - 1,
        ArrowDown: roundIndex - 1,
        ArrowRight: roundIndex + 1,
        ArrowUp: roundIndex + 1,
        Home: 0,
        End: data.rounds.length - 1,
      }[event.key];
      if (next !== undefined) {
        event.preventDefault();
        chooseRound(next, true);
      }
    });
    $("round-range").addEventListener("input", () => chooseRound(Number($("round-range").value), true));
    $("match-open").addEventListener("click", () => {
      const next = match();
      if (!next) return;
      $("match-dialog-title").textContent = `${next.home_name} × ${next.away_name}`;
      $("match-dialog-values").innerHTML = [
        ["H", "Mandante vence"],
        ["D", "Empate"],
        ["A", "Visitante vence"],
      ]
        .map(
          ([key, label]) =>
            `<div class="landing-reading"><span>${label}</span><strong>${pct(next[key])}</strong></div>`,
        )
        .join("");
      $("match-dialog").showModal();
    });
    $("match-close").addEventListener("click", () => $("match-dialog").close());
    $("match-dialog").addEventListener("close", () => $("match-open").focus({ preventScroll: true }));
    $("match-dialog").addEventListener("click", (event) => {
      if (event.target !== $("match-dialog")) return;
      const box = event.target.getBoundingClientRect();
      if (
        event.clientX < box.left ||
        event.clientX > box.right ||
        event.clientY < box.top ||
        event.clientY > box.bottom
      )
        event.target.close();
    });
    $("scenario-run").addEventListener("click", () => {
      const value = data.scenarios?.[clubId]?.[$("scenario-choice").value]?.[metric];
      $("scenario-result").innerHTML =
        `<small>Probabilidade de ${metrics[metric].toLowerCase()} no cenário fictício</small><strong id="scenario-number"><span aria-hidden="true" data-metric-visible>${range(value)}</span><span class="visually-hidden" data-metric-final>${range(value)}</span></strong><span>Referência: ${pct(team()[metric])} · hipótese, não previsão oficial.</span>`;
      if (visual.probability(value))
        visual.animate($("scenario-number"), value, pct, { from: lastScenario ?? team()[metric] });
      lastScenario = visual.probability(value) ? value : null;
      $("scenario-result").classList.remove("is-revealing");
      if (activeEffects.has("scenario") && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        requestAnimationFrame(() => requestAnimationFrame(() => $("scenario-result").classList.add("is-revealing")));
      }
    });
    $("scenario-choice").addEventListener("change", () => {
      $("scenario-result").textContent = "Confirme a hipótese para ver o resultado.";
    });
    const card = $("match-open");
    card.addEventListener("pointermove", (event) => {
      if (
        !activeEffects.has("card") ||
        event.pointerType !== "mouse" ||
        !matchMedia("(hover: hover) and (min-width: 721px) and (prefers-reduced-motion: no-preference)").matches
      )
        return;
      const box = card.getBoundingClientRect();
      card.style.setProperty("--tilt-x", `${((event.clientY - box.top - box.height / 2) / box.height) * -6}deg`);
      card.style.setProperty("--tilt-y", `${((event.clientX - box.left - box.width / 2) / box.width) * 6}deg`);
    });
    card.addEventListener("pointerleave", () => {
      card.style.removeProperty("--tilt-x");
      card.style.removeProperty("--tilt-y");
    });
    updateHero();
    renderComparison();
    drawChart();
    if (root.ResizeObserver) {
      const observer = new ResizeObserver(() => {
        const width = Math.round(svg.clientWidth);
        if (width >= 240 && width !== chartWidth && data.rounds.length) drawChart();
      });
      observer.observe(svg);
    }
  }
  $("effect-toolbar").hidden = !experiments;
  $("variant-a").addEventListener("click", () => effects([]));
  $("variant-b").addEventListener("click", () => effects(names));
  document
    .querySelectorAll("[data-effect]")
    .forEach((control) =>
      control.addEventListener("change", () =>
        effects(
          control.checked
            ? [...activeEffects, control.dataset.effect]
            : [...activeEffects].filter((name) => name !== control.dataset.effect),
        ),
      ),
    );
  function theme(value) {
    document.documentElement.dataset.theme = value;
    $("landing-theme").setAttribute("aria-pressed", String(value === "light"));
    $("landing-theme").textContent = value === "light" ? "Tema escuro" : "Tema claro";
  }
  try {
    theme(root.localStorage.getItem("ainda-da:tema") === "light" ? "light" : "dark");
  } catch (error) {
    theme("dark");
  }
  $("landing-theme").addEventListener("click", () => {
    const value = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    theme(value);
    if (!fixture) {
      try {
        root.localStorage.setItem("ainda-da:tema", value);
      } catch (error) {}
    }
  });
  effects(activeEffects);
  if (fixture?.synthetic === true) init(fixture);
  else {
    const read = async (path) => {
      try {
        const response = await fetch(path, { cache: "no-store" });
        return response.ok ? await response.json() : null;
      } catch (error) {
        return null;
      }
    };
    Promise.all([read("../data/api/seasons/2026/predictions.json"), read("../data/api/seasons/2026/rounds.json")]).then(
      ([snapshot, review]) => {
        const normalized = normalize(snapshot, review);
        if (normalized) init(normalized);
        else {
          $("loading").textContent =
            "Não conseguimos carregar a edição agora. As probabilidades continuam disponíveis no app.";
          const explore = document.querySelector('a[href="#explorar"]');
          explore.href = "../#/classificacao";
          explore.textContent = "Abrir as probabilidades ›";
          $("match-name").textContent = "Edição indisponível";
          $("match-open").disabled = true;
        }
      },
    );
  }
})(window);
