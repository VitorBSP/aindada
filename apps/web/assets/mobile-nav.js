"use strict";

/* Barra de navegação no pé da tela, no celular (D-048). Usada pelos sites de todas as competições: lê os links do menu
   do cabeçalho (.masthead nav), mostra até quatro com ícone e põe o resto em "Mais", junto com as outras competições.
   No computador o menu de cima continua igual; a barra só aparece abaixo de 900 px (styles.css). REDESIGN_SPEC v2.1
   §2.2: na Série A a ordem é sempre Início · Tabela · Jogos · Simular · Mais, seja qual for a ordem do menu; Ao vivo,
   Rodadas, Clubes, "Trocar competição" e Método vão para a folha "Mais".
   Ao vivo na aba (D-055): quando o site marca `data-live-count` (> 0) no <html>, o link "Ao vivo" do menu de cima vira
   pílula vermelha com a bolinha e o número de jogos, e no celular "Ao vivo" ocupa o lugar do último item da barra
   (na Série A, "Simular", que vai para o topo da folha "Mais"). Sem jogo rolando, tudo volta ao normal. */
(function () {
  const ICONS = {
    home: '<path d="M4 11l8-7 8 7v9h-5v-6h-6v6H4z"/>',
    table: '<path d="M4 5h16M4 10h16M4 15h16M4 20h16M9 5v15"/>',
    games: '<circle cx="12" cy="12" r="8"/><path d="M12 8l3 2.5-1.2 3.5h-3.6L9 10.5z"/>',
    simulator: '<path d="M5 6h14M5 12h14M5 18h14"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="10" cy="18" r="2"/>',
    clubs: '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/>',
    rounds: '<path d="M4 19V9M10 19V5M16 19v-7M22 19H2"/>',
    bracket: '<path d="M4 5h5v6h6M4 19h5v-6M15 11v2h5"/>',
    method: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
    more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
    live: '<circle cx="12" cy="12" r="3"/><path d="M6.3 6.3a8 8 0 0 0 0 11.4M17.7 6.3a8 8 0 0 1 0 11.4"/>',
    swap: '<path d="M4 8h13l-3-3M20 16H7l3 3"/>',
  };
  const iconFor = (label, route) => {
    const text = `${route || ""} ${label}`.toLowerCase();
    if (/home|início|inicio/.test(text) || route === "") return "home";
    if (/simul/.test(text)) return "simulator";
    if (/ao-vivo|ao vivo/.test(text)) return "live";
    if (/tabela|classifica|fase de liga|times/.test(text)) return "table";
    if (/jogos|partidas/.test(text)) return "games";
    if (/clube/.test(text)) return "clubs";
    if (/rodada/.test(text)) return "rounds";
    if (/chave|ligas/.test(text)) return "bracket";
    if (/calcul|metodolog/.test(text)) return "method";
    return "more";
  };
  const svg = (name) => `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
  const SHORT = { "Rodada a rodada": "Rodadas", "Como calculamos": "Método", "Chave provável": "Chave", "Força das ligas": "Ligas", Simulador: "Simular" };
  const MAX_ITEMS = 4;

  function build() {
    const nav = document.querySelector(".masthead nav");
    if (!nav || document.querySelector(".tabbar")) return false;
    const links = [...nav.querySelectorAll("a")];
    if (!links.length) return false;
    // Os mais usados no polegar: início, tabela, jogos e simulador; o resto vai para "Mais".
    const PRIORITY = { home: 0, table: 1, games: 2, simulator: 3, bracket: 4, clubs: 5, rounds: 6, live: 7, more: 7, method: 8 };
    const rank = (link) => PRIORITY[iconFor(link.textContent.trim(), link.dataset.route)];
    // Quatro itens mais "Mais" (que também leva às outras competições): cinco alvos de toque no máximo.
    const chosen = links.length <= MAX_ITEMS ? links : [...links].sort((left, right) => rank(left) - rank(right)).slice(0, MAX_ITEMS);
    const primary = [...chosen].sort((left, right) => rank(left) - rank(right));
    const MORE_ORDER = { live: 0, rounds: 1, clubs: 2, bracket: 3, table: 4, games: 4, more: 5, method: 7 };
    const moreRank = (link) => MORE_ORDER[iconFor(link.textContent.trim(), link.dataset.route)] ?? 5;
    const extra = links.filter((link) => !chosen.includes(link)).sort((left, right) => moreRank(left) - moreRank(right));
    const beforeMethod = extra.filter((link) => moreRank(link) < 7);
    const methodLinks = extra.filter((link) => moreRank(link) >= 7);
    const leagues = [...document.querySelectorAll(".leagues a")];
    const item = (link) => {
      const label = link.textContent.trim();
      return `<a class="tabbar-item" href="${link.getAttribute("href")}" data-mirror="${link.getAttribute("href")}">${svg(iconFor(label, link.dataset.route))}<span>${SHORT[label] || label}</span></a>`;
    };
    const row = (link) => `<a href="${link.getAttribute("href")}" data-mirror="${link.getAttribute("href")}">${svg(iconFor(link.textContent, link.dataset.route))}<span>${link.textContent.trim()}</span></a>`;
    // Ao vivo na aba: o item "Ao vivo" já fica pronto (escondido) na barra, e o item que ele substitui, na folha.
    const liveLink = links.find((link) => iconFor(link.textContent.trim(), link.dataset.route) === "live") || null;
    const swapOut = liveLink && extra.includes(liveLink) && primary.length === MAX_ITEMS ? primary[primary.length - 1] : null;
    const barItems = primary.map((link) => (link === swapOut
      ? item(link) + item(liveLink).replace('class="tabbar-item"', 'class="tabbar-item tabbar-live" hidden data-live-item')
      : item(link)));
    const swapRow = swapOut ? row(swapOut).replace("<a ", "<a hidden data-swap-row ") : "";
    const bar = document.createElement("nav");
    bar.className = "tabbar";
    bar.setAttribute("aria-label", "Navegação principal");
    bar.innerHTML = barItems.join("")
      + (extra.length || leagues.length ? `<button type="button" class="tabbar-item" aria-expanded="false" aria-controls="tabbar-more">${svg("more")}<span>Mais</span></button>` : "");
    const sheet = document.createElement("div");
    sheet.className = "tabbar-sheet";
    sheet.id = "tabbar-more";
    sheet.hidden = true;
    const swap = leagues.length ? `<button type="button" data-swap-league>${svg("swap")}<span>Trocar competição</span></button>` : "";
    sheet.innerHTML = `<div class="tabbar-sheet-panel" role="dialog" aria-modal="true" aria-label="Mais">
        <div class="tabbar-sheet-links">${swapRow}${beforeMethod.map(row).join("")}${swap}${methodLinks.map(row).join("")}</div>
      </div>`;
    document.body.append(bar, sheet);
    document.body.classList.add("has-tabbar");

    const more = bar.querySelector("button");
    const close = () => { sheet.hidden = true; if (more) more.setAttribute("aria-expanded", "false"); };
    if (more) more.addEventListener("click", () => {
      const open = sheet.hidden;
      sheet.hidden = !open;
      more.setAttribute("aria-expanded", String(open));
    });
    sheet.addEventListener("click", (event) => {
      if (event.target.closest("[data-swap-league]")) {
        close();
        if (window.AIndaDaShell) window.AIndaDaShell.openCompetitions();
        return;
      }
      if (event.target === sheet || event.target.closest("a")) close();
    });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });

    // O item ativo segue o menu de cima, que cada site já atualiza a cada troca de página.
    const sync = () => {
      const current = nav.querySelector('[aria-current="page"]');
      const href = current ? current.getAttribute("href") : null;
      document.querySelectorAll("[data-mirror]").forEach((element) => {
        if (element.dataset.mirror === href) element.setAttribute("aria-current", "page"); else element.removeAttribute("aria-current");
      });
      const inSheet = promoted() && swapOut ? [...extra.filter((link) => link !== liveLink), swapOut] : extra;
      if (more) more.classList.toggle("is-active", Boolean(href) && inSheet.some((link) => link.getAttribute("href") === href));
    };
    new MutationObserver(sync).observe(nav, { subtree: true, attributes: true, attributeFilter: ["aria-current"] });

    const liveCount = () => Number(document.documentElement.dataset.liveCount) || 0;
    const promoted = () => liveCount() > 0 || document.documentElement.dataset.liveFeatured === "true";
    const showLive = () => {
      const count = liveCount();
      const live = count > 0;
      const featured = promoted();
      if (liveLink) {
        liveLink.classList.toggle("is-live", live);
        liveLink.classList.toggle("is-featured-live", featured && !live);
        liveLink.querySelectorAll(".live-tab-dot, .live-tab-count").forEach((element) => element.remove());
        if (live) {
          liveLink.insertAdjacentHTML("afterbegin", '<span class="live-tab-dot" aria-hidden="true"></span>');
          liveLink.insertAdjacentHTML("beforeend", `<span class="live-tab-count" aria-hidden="true">· ${count} ${count === 1 ? "jogo" : "jogos"}</span>`);
          liveLink.setAttribute("aria-label", `Ao vivo, ${count} ${count === 1 ? "jogo" : "jogos"} agora`);
        } else liveLink.removeAttribute("aria-label");
      }
      document.querySelectorAll(".tabbar [data-mirror]").forEach((element) => {
        if (liveLink && element.dataset.mirror === liveLink.getAttribute("href")) {
          element.classList.toggle("is-live", live);
          element.classList.toggle("is-featured-live", featured && !live);
          if (live) element.setAttribute("aria-label", `Ao vivo, ${count} ${count === 1 ? "jogo" : "jogos"} agora`); else element.removeAttribute("aria-label");
        }
      });
      if (swapOut) {
        bar.querySelector("[data-live-item]").hidden = !featured;
        const out = [...bar.querySelectorAll("[data-mirror]")].find((element) => element.dataset.mirror === swapOut.getAttribute("href") && !element.hasAttribute("data-live-item"));
        if (out) out.hidden = featured;
        sheet.querySelector("[data-swap-row]").hidden = !featured;
        const liveRow = [...sheet.querySelectorAll("[data-mirror]")].find((element) => element.dataset.mirror === liveLink.getAttribute("href"));
        if (liveRow) liveRow.hidden = featured;
      }
      sync();
    };
    new MutationObserver(showLive).observe(document.documentElement, { attributes: true, attributeFilter: ["data-live-count", "data-live-featured"] });
    showLive();
    return true;
  }

  // Nos sites das outras competições o menu é montado por script: tenta de novo até ele existir.
  if (!build()) {
    const observer = new MutationObserver(() => { if (build()) observer.disconnect(); });
    observer.observe(document.body, { childList: true, subtree: true });
  }
})();
