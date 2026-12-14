/* Widget embarcável do AInda dá? (/embed/, card #13). Página leve para <iframe> em sites de parceiros.
   Lê só os JSONs já publicados do site (Série A: predictions.json; Série B: forecast.json) e não calcula nada.
   Parâmetros: comp (serie-a | serie-b), clube (club_id), tema (dark | light), compact (1). Sem cookie, sem
   armazenamento, sem script ou requisição de terceiros (CSP no index.html). */
(function (root) {
  "use strict";

  const SEASON = 2026;
  const COMPETITIONS = {
    "serie-a": {
      name: "Brasileirão Série A",
      data: `../data/api/seasons/${SEASON}/predictions.json`,
      crests: "../assets/crests/",
      site: "../",
      clubPath: (clubId) => `../#/clubes/${encodeURIComponent(clubId)}`,
      metrics: [
        { key: "title", label: "Título" },
        { key: "top4", label: "G4" },
        { key: "relegation", label: "Rebaixamento", short: "Queda", unfavorable: true },
      ],
    },
    "serie-b": {
      name: "Brasileirão Série B",
      data: "../serie-b/data/forecast.json",
      crests: "../serie-b/assets/crests/",
      site: "../serie-b/",
      clubPath: () => "../serie-b/",
      metrics: [
        { key: "title", label: "Título" },
        { key: "promotion", label: "Acesso" },
        { key: "relegation", label: "Rebaixamento", short: "Queda", unfavorable: true },
      ],
    },
  };
  const DEFAULT_COMPETITION = "serie-a";
  const CLUB_ID = /^[a-z0-9-]{2,40}$/;
  const COMPACT_ROWS = 4;
  const SOURCE_NAMES = {
    football_data_org: "Football data provided by the Football-Data.org API",
    adaoduque_kaggle: "Adão Duque (Kaggle, v18, GPL-2.0)",
    openfootball: "openfootball",
    wikipedia_pt: "Wikipédia em português",
  };

  function parseParams(search) {
    const params = new URLSearchParams(search || "");
    const comp = params.get("comp");
    const clube = (params.get("clube") || "").trim().toLowerCase();
    const tema = params.get("tema");
    return {
      comp: Object.prototype.hasOwnProperty.call(COMPETITIONS, comp) ? comp : DEFAULT_COMPETITION,
      unknownComp: Boolean(comp) && !Object.prototype.hasOwnProperty.call(COMPETITIONS, comp),
      clube: CLUB_ID.test(clube) ? clube : "",
      tema: tema === "light" || tema === "dark" ? tema : "",
      compact: params.get("compact") === "1",
    };
  }

  function pct(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) return "–";
    if (value <= 0) return "0%";
    if (value >= 1) return "100%";
    if (value < 0.001) return "<0,1%";
    if (value < 0.01) return `${(value * 100).toFixed(1).replace(".", ",")}%`;
    if (value > 0.999) return ">99,9%";
    if (value > 0.99) return `${(value * 100).toFixed(1).replace(".", ",")}%`;
    return `${Math.round(value * 100)}%`;
  }

  function formatIsoDate(iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return match ? `${match[3]}/${match[2]}/${match[1]}` : "";
  }

  function sourceCredits(compKey, document) {
    if (compKey === "serie-a") {
      const list = (document.data && Array.isArray(document.data.sources) && document.data.sources) || [];
      const names = list.map((source) => SOURCE_NAMES[source.source_name] || source.source_name).filter(Boolean);
      return [...new Set(names)];
    }
    const list = Array.isArray(document.sources) ? document.sources : [];
    return [
      ...new Set(
        list.map((source) => {
          const name = SOURCE_NAMES[source.source_name] || source.source_name;
          return source.license_name ? `${name} (${source.license_name})` : name;
        }),
      ),
    ].filter(Boolean);
  }

  /* Formato comum às duas competições; null se o documento não serve. */
  function normalize(compKey, document) {
    const config = COMPETITIONS[compKey];
    if (!config || !document || !Array.isArray(document.teams) || !document.teams.length) return null;
    const teams = document.teams
      .map((team) => ({
        clubId: team.club_id,
        name: team.name || team.club_id,
        short: team.short_name || String(team.club_id).slice(0, 3).toUpperCase(),
        position: compKey === "serie-a" ? team.current_position : team.position,
        points: compKey === "serie-a" ? team.current_points : team.points,
        played: team.played,
        values: Object.fromEntries(config.metrics.map((metric) => [metric.key, team[metric.key]])),
      }))
      .filter((team) => typeof team.clubId === "string" && Number.isFinite(team.position))
      .sort((left, right) => left.position - right.position);
    if (!teams.length) return null;
    return {
      compKey,
      competition: config.name,
      season: document.season || SEASON,
      referenceDate: formatIsoDate(document.reference_date),
      remaining: Number.isFinite(document.remaining_matches) ? document.remaining_matches : null,
      synthetic: Boolean(document.is_synthetic || document.synthetic),
      modelVersion: (document.model && document.model.model_version) || document.model_version || "",
      simulations: document.n_simulations,
      metrics: config.metrics,
      teams,
      sources: sourceCredits(compKey, document),
    };
  }

  const escapeHtml = (value) =>
    String(value).replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);

  function crest(config, manifest, team, size) {
    const entry = manifest && manifest[team.clubId];
    if (entry && typeof entry.file === "string" && /^[a-z0-9-]+\.(svg|png)$/.test(entry.file)) {
      return `<img class="em-crest" src="${config.crests}${encodeURIComponent(entry.file)}" alt="" width="${size}" height="${size}" loading="lazy" decoding="async">`;
    }
    return `<span class="em-crest em-crest-none em-size-${size}" aria-hidden="true">${escapeHtml(team.short.slice(0, 3))}</span>`;
  }

  const external = (href, text, extra = "") => `<a href="${escapeHtml(href)}" target="_blank" rel="noopener"${extra}>${text}</a>`;

  function edition(view) {
    const parts = [view.competition, view.season];
    const date = view.referenceDate ? `edição de ${view.referenceDate}` : "";
    const status = view.remaining === 0 ? "temporada encerrada" : "";
    return [parts.join(" "), date, status].filter(Boolean).join(" · ");
  }

  function clubCard(view, config, manifest, team) {
    const cells = view.metrics
      .map((metric) => `<div class="em-stat"><span class="em-stat-label"><span class="em-full">${escapeHtml(metric.label)}</span><span class="em-short" aria-hidden="true">${escapeHtml(metric.short || metric.label)}</span></span><strong class="em-stat-value">${pct(team.values[metric.key])}</strong></div>`)
      .join("");
    const standing = Number.isFinite(team.points) ? `${team.position}º lugar · ${team.points} pontos` : `${team.position}º lugar`;
    return `<section class="em-club" aria-label="${escapeHtml(team.name)}">
      <div class="em-club-head">${crest(config, manifest, team, 40)}<div><h2>${external(config.clubPath(team.clubId), escapeHtml(team.name))}</h2><p>${standing}</p></div></div>
      <div class="em-stats">${cells}</div>
    </section>`;
  }

  function table(view, config, manifest, highlightId) {
    const head = view.metrics.map((metric) => `<th scope="col">${escapeHtml(metric.short || metric.label)}</th>`).join("");
    const rows = view.teams
      .map((team) => {
        const cells = view.metrics.map((metric) => `<td>${pct(team.values[metric.key])}</td>`).join("");
        return `<tr${team.clubId === highlightId ? ' class="is-highlight"' : ""}><td class="em-pos">${team.position}</td><th scope="row" class="em-name">${crest(config, manifest, team, 18)}<span class="em-full">${escapeHtml(team.name)}</span><span class="em-short" aria-hidden="true">${escapeHtml(team.short)}</span></th><td class="em-pts">${Number.isFinite(team.points) ? team.points : "–"}</td>${cells}</tr>`;
      })
      .join("");
    return `<div class="em-table-wrap"><table class="em-table"><caption class="em-sr">Probabilidades por clube, ${escapeHtml(view.competition)}</caption><thead><tr><th scope="col" class="em-pos">#</th><th scope="col" class="em-name">Clube</th><th scope="col" class="em-pts">Pts</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  /* Versão compacta sem clube: os maiores de cada disputa (título e queda), na ordem do arquivo publicado. */
  function races(view, config, manifest) {
    const list = (metric) => {
      const ranked = view.teams
        .filter((team) => typeof team.values[metric.key] === "number" && team.values[metric.key] > 0)
        .sort((left, right) => right.values[metric.key] - left.values[metric.key] || left.position - right.position)
        .slice(0, COMPACT_ROWS);
      const items = ranked.length
        ? ranked.map((team) => `<li>${crest(config, manifest, team, 18)}<span class="em-race-name">${escapeHtml(team.name)}</span><strong>${pct(team.values[metric.key])}</strong></li>`).join("")
        : `<li class="em-race-empty">Nenhum clube com probabilidade acima de 0%.</li>`;
      return `<section class="em-race"><h2>${escapeHtml(metric.label)}</h2><ol>${items}</ol></section>`;
    };
    return `<div class="em-races">${list(view.metrics[0])}${list(view.metrics[view.metrics.length - 1])}</div>`;
  }

  function footer(view, config) {
    const credits = view.sources.length ? `Dados: ${view.sources.map(escapeHtml).join(" · ")}.` : "";
    const model = view.simulations ? ` ${Number(view.simulations).toLocaleString("pt-BR")} simulações.` : "";
    return `<footer class="em-footer">
      <p class="em-note"><strong>Probabilidade não é certeza.</strong> 0% e 100% são estimativas da simulação, não garantias.</p>
      <p class="em-credits">${credits}${model} ${external(config.site + (view.compKey === "serie-a" ? "#/metodologia" : ""), "Como calculamos e créditos")}.</p>
    </footer>`;
  }

  /* HTML completo do widget. params vem de parseParams; manifest é o dos escudos da competição. */
  function buildHtml(view, params, manifest) {
    const config = COMPETITIONS[view.compKey];
    const club = params.clube ? view.teams.find((team) => team.clubId === params.clube) : null;
    const notices = [];
    if (params.unknownComp) notices.push(`Competição não disponível no widget; mostrando ${escapeHtml(view.competition)}.`);
    if (params.clube && !club) notices.push("Clube não encontrado nesta competição; mostrando a tabela.");
    if (view.synthetic) notices.push("Demonstração: dados fictícios.");
    const body = club
      ? `${clubCard(view, config, manifest, club)}${params.compact ? "" : table(view, config, manifest, club.clubId)}`
      : params.compact
        ? races(view, config, manifest)
        : table(view, config, manifest, "");
    return `<h1 class="em-sr">Probabilidades, ${escapeHtml(view.competition)}</h1><header class="em-head">
        ${external(config.site, `<img class="logo-dark" src="../assets/brand/ainda-da-assinatura-compacta-reversa.svg" alt="AInda dá?" width="125" height="24"><img class="logo-light" src="../assets/brand/ainda-da-assinatura-compacta.svg" alt="AInda dá?" width="125" height="24">`, ' class="em-brand" aria-label="AInda dá?, abrir o site em nova aba"')}
        <p class="em-edition">${escapeHtml(edition(view))}</p>
      </header>
      ${notices.map((text) => `<p class="em-notice" role="status">${text}</p>`).join("")}
      ${body}
      ${footer(view, config)}`;
  }

  function errorHtml(params) {
    const config = COMPETITIONS[params.comp];
    return `<h1 class="em-sr">AInda dá? · Probabilidades</h1><header class="em-head">${external(config.site, "AInda dá?", ' class="em-brand em-brand-text"')}</header>
      <p class="em-notice" role="alert">Não deu para carregar as probabilidades agora. ${external(config.site, "Abrir o AInda dá?")}</p>`;
  }

  async function start(win) {
    const documentRef = win.document;
    const params = parseParams(win.location.search);
    const prefersLight = win.matchMedia && win.matchMedia("(prefers-color-scheme: light)").matches;
    documentRef.documentElement.dataset.theme = params.tema || (prefersLight ? "light" : "dark");
    if (params.compact) documentRef.documentElement.classList.add("em-compact");
    const target = documentRef.getElementById("embed");
    const config = COMPETITIONS[params.comp];
    const read = async (url) => {
      try {
        const response = await win.fetch(url, { headers: { Accept: "application/json" } });
        return response.ok ? await response.json() : null;
      } catch (error) {
        return null;
      }
    };
    const [document, manifest] = await Promise.all([read(config.data), read(`${config.crests}manifest.json`)]);
    const view = normalize(params.comp, document);
    target.innerHTML = view ? buildHtml(view, params, manifest || {}) : errorHtml(params);
    target.setAttribute("aria-busy", "false");
    /* Altura para o site parceiro ajustar o iframe; não manda nenhum dado do visitante. */
    const report = () => {
      if (win.parent && win.parent !== win) win.parent.postMessage({ type: "ainda-da:embed-height", height: documentRef.documentElement.scrollHeight }, "*");
    };
    report();
    if (win.ResizeObserver) new win.ResizeObserver(report).observe(documentRef.body);
  }

  root.AIndaDaEmbed = { COMPETITIONS, parseParams, normalize, buildHtml, errorHtml, pct, sourceCredits, start };
  if (typeof window !== "undefined" && window.document && window.document.getElementById("embed")) start(window);
})(typeof window !== "undefined" ? window : globalThis);
