/* Card "Resumo da rodada" (card #85): PNG 1080 x 1350 (4:5, WhatsApp e feed) e 1080 x 1920 (9:16, Stories)
   gerado no navegador. Só apresenta o que já vem publicado em rounds.json (variações da rodada, já filtradas
   pelo ruído da simulação) e predictions.json (fontes, modelo, marcação de dados sintéticos): não calcula
   probabilidade. Escudos só do manifesto autorizado; sem escudo, marcador neutro com a sigla. */
(function (root) {
  "use strict";

  const WIDTH = 1080;
  const FORMATS = {
    "4:5": { width: WIDTH, height: 1350, top: 72, bottom: 64, rows: 3, rowsWithClub: 2, space: { signature: 300, afterSignature: 48, afterKicker: 40, afterEdition: 70, afterHeadline: 26, section: 44, row: 88, club: 30 }, slug: "4x5", label: "4:5 · WhatsApp e feed" },
    "9:16": { width: WIDTH, height: 1920, top: 220, bottom: 220, rows: 4, rowsWithClub: 3, space: { signature: 380, afterSignature: 58, afterKicker: 46, afterEdition: 70, afterHeadline: 34, section: 56, row: 96, club: 40 }, slug: "9x16", label: "9:16 · Stories" },
  };
  /* Paleta de marca resolvida para exportação raster (DESIGN.md, tema escuro). */
  const PALETTE = {
    paper: "#17191C",
    surface: "#1D2024",
    surface2: "#24282E",
    rule: "#2D3138",
    ink: "#F7F5EF",
    soft: "#B9BBBF",
    faint: "#8D9198",
    signal: "#FF6A4D",
    positive: "#8FB2EE",
    danger: "#F08A82",
  };
  const FONT = '"Inter Tight", "Helvetica Neue", Arial, sans-serif';
  const METRICS = ["title", "top4", "relegation"];
  const METRIC_LABELS = { title: "Título", top4: "G4", relegation: "Rebaixamento" };
  const MIN_DELTA = 0.0005;
  const SOURCE_LABELS = {
    football_data_org: "Football-Data.org API",
    adaoduque_kaggle: "Adão Duque (Kaggle, v18, GPL-2.0)",
  };
  const SITE_URL = "vitorbsp.github.io/aindada";
  const NOTE = "Probabilidade não é certeza · 0% e 100% são estimativas";
  const PP_NOTE = "p.p. = pontos percentuais, variação desde a rodada anterior";
  const SIGNATURE_URL = "assets/brand/ainda-da-assinatura-compacta-reversa.svg";
  const SIGNATURE_RATIO = 449.45 / 86;
  const CLUB_ID = /^[a-z0-9-]+$/;

  const decimal = (value, digits = 1) =>
    value.toLocaleString("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits });

  function formatProbability(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) return "–";
    if (value <= 0) return "0%";
    if (value >= 1) return "100%";
    if (value < 0.001) return "<0,1%";
    if (value > 0.999) return ">99,9%";
    return `${decimal(value * 100)}%`;
  }

  function formatDelta(delta) {
    if (typeof delta !== "number" || !Number.isFinite(delta) || Math.abs(delta) < MIN_DELTA) return "sem variação";
    return `${delta > 0 ? "+" : "−"}${decimal(Math.abs(delta) * 100)} p.p.`;
  }

  function formatIsoDate(iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return match ? `${match[3]}/${match[2]}/${match[1]}` : "";
  }

  const favorable = (metric, delta) => (metric === "relegation" ? delta < 0 : delta > 0);

  function sourceLine(predictions) {
    const raw = (predictions && predictions.data && predictions.data.source) || "";
    const ids = raw
      .split("+")
      .map((part) => part.trim().split(/\s|\(/)[0])
      .filter(Boolean);
    const labels = [...new Set(ids.map((id) => SOURCE_LABELS[id] || id))];
    return labels.length ? `Dados: ${labels.join(" · ")}` : "";
  }

  function movers(view, direction, limit) {
    const summary = view.summary || {};
    const bucket = summary[direction === "up" ? "risers" : "fallers"] || {};
    return METRICS.flatMap((metric) =>
      (bucket[metric] || [])
        .filter((entry) => entry && typeof entry.delta === "number" && Math.abs(entry.delta) >= MIN_DELTA)
        .filter((entry) => (direction === "up" ? entry.delta > 0 : entry.delta < 0))
        .map((entry) => ({ clubId: entry.club_id, metric, delta: entry.delta })),
    )
      .sort((left, right) => Math.abs(right.delta) - Math.abs(left.delta))
      .slice(0, limit);
  }

  /* Dados prontos para o desenho; null quando a rodada não tem variação publicada (pré-temporada). */
  function buildSummary(predictions, rounds, options = {}) {
    if (!rounds || !Array.isArray(rounds.rounds) || !rounds.rounds.length) return null;
    const views = rounds.rounds;
    const view =
      options.round === undefined || options.round === null
        ? views[views.length - 1]
        : views.find((item) => item.round_number === Number(options.round));
    if (!view || !view.summary || view.round_number === 0) return null;
    const format = FORMATS[options.format] || FORMATS["4:5"];
    const clubs = rounds.clubs || {};
    const clubId = options.clubId && view.teams && view.teams[options.clubId] ? options.clubId : null;
    const limit = clubId ? format.rowsWithClub : format.rows;
    const describe = (entry) => ({
      ...entry,
      name: (clubs[entry.clubId] && clubs[entry.clubId].name) || entry.clubId,
      short: (clubs[entry.clubId] && clubs[entry.clubId].short_name) || entry.clubId.slice(0, 3).toUpperCase(),
      value: view.teams && view.teams[entry.clubId] ? view.teams[entry.clubId][entry.metric] : null,
      favorable: favorable(entry.metric, entry.delta),
    });
    const club = clubId
      ? {
          clubId,
          name: (clubs[clubId] && clubs[clubId].name) || clubId,
          short: (clubs[clubId] && clubs[clubId].short_name) || clubId.slice(0, 3).toUpperCase(),
          metrics: METRICS.map((metric) => {
            const delta = view.changes && view.changes[clubId] ? view.changes[clubId][metric] : null;
            return {
              metric,
              label: METRIC_LABELS[metric],
              value: view.teams[clubId][metric],
              delta,
              favorable: typeof delta === "number" && favorable(metric, delta),
            };
          }),
        }
      : null;
    const simulations = rounds.n_simulations || (predictions && predictions.n_simulations);
    return {
      season: rounds.season || (predictions && predictions.season),
      round: view.round_number,
      partial: Boolean(view.partial),
      editionDate: formatIsoDate(view.reference_date),
      risers: movers(view, "up", limit).map(describe),
      fallers: movers(view, "down", limit).map(describe),
      club,
      synthetic: Boolean((predictions && predictions.is_synthetic) || rounds.synthetic || rounds.is_synthetic),
      sources: sourceLine(predictions),
      model: [
        rounds.model_version ? `Modelo ${rounds.model_version}` : "",
        simulations ? `${decimal(simulations / 1000, 0)} mil simulações por rodada` : "",
      ]
        .filter(Boolean)
        .join(" · "),
    };
  }

  function fileName(summary, formatKey) {
    const format = FORMATS[formatKey] || FORMATS["4:5"];
    return `ainda-da-resumo-${summary.season || "temporada"}-r${summary.round}-${format.slug}.png`;
  }

  /* Todas as frases visíveis do card, na ordem do desenho (também usadas nos testes editoriais). */
  function cardTexts(summary) {
    const roundText = `Rodada ${summary.round}${summary.partial ? " (parcial)" : ""}`;
    return {
      kicker: `Brasileirão Série A · ${roundText}${summary.synthetic ? " · Demonstração" : ""}`.toUpperCase(),
      edition: `Edição de ${summary.editionDate}`,
      headline: "Quem mais subiu e caiu na rodada",
      risersTitle: "Maiores altas de probabilidade",
      fallersTitle: "Maiores quedas de probabilidade",
      empty: "Sem variação acima do ruído da simulação.",
      clubTitle: summary.club ? `Destaque · ${summary.club.name}` : "",
      note: NOTE,
      ppNote: PP_NOTE,
      sources: summary.sources,
      model: summary.model,
      synthetic: summary.synthetic ? "DEMONSTRAÇÃO · dados fictícios" : "",
      url: SITE_URL,
    };
  }

  function wrapLines(ctx, text, maxWidth) {
    const words = String(text).split(/\s+/).filter(Boolean);
    const lines = [];
    let line = "";
    for (const word of words) {
      const candidate = line ? `${line} ${word}` : word;
      if (line && ctx.measureText(candidate).width > maxWidth) {
        lines.push(line);
        line = word;
      } else line = candidate;
    }
    if (line) lines.push(line);
    return lines;
  }

  function roundedRect(ctx, x, y, width, height, radius) {
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.lineTo(x + width - radius, y);
    ctx.arcTo(x + width, y, x + width, y + radius, radius);
    ctx.lineTo(x + width, y + height - radius);
    ctx.arcTo(x + width, y + height, x + width - radius, y + height, radius);
    ctx.lineTo(x + radius, y + height);
    ctx.arcTo(x, y + height, x, y + height - radius, radius);
    ctx.lineTo(x, y + radius);
    ctx.arcTo(x, y, x + radius, y, radius);
    ctx.closePath();
  }

  function drawCrest(ctx, image, short, x, y, size) {
    if (image) {
      const ratio = image.width && image.height ? image.width / image.height : 1;
      const width = ratio >= 1 ? size : size * ratio;
      const height = ratio >= 1 ? size / ratio : size;
      ctx.drawImage(image, x + (size - width) / 2, y + (size - height) / 2, width, height);
      return;
    }
    ctx.fillStyle = PALETTE.surface2;
    ctx.beginPath();
    ctx.arc(x + size / 2, y + size / 2, size / 2, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = PALETTE.rule;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = PALETTE.soft;
    ctx.font = `700 ${Math.round(size * 0.3)}px ${FONT}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(short, x + size / 2, y + size / 2 + 1, size - 8);
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
  }

  /* Desenha num contexto 2D (canvas real ou dublê de teste). assets: { signature, crests: { clubId: imagem } }. */
  function drawCard(ctx, summary, formatKey, assets = {}) {
    const format = FORMATS[formatKey] || FORMATS["4:5"];
    const texts = cardTexts(summary);
    const crests = assets.crests || {};
    const left = 72;
    const right = format.width - 72;
    const contentWidth = right - left;
    const text = (value, x, y, size, weight, color, align = "left", maxWidth = contentWidth) => {
      ctx.font = `${weight} ${size}px ${FONT}`;
      ctx.fillStyle = color;
      ctx.textAlign = align;
      ctx.fillText(value, x, y, maxWidth);
      ctx.textAlign = "left";
    };

    ctx.fillStyle = PALETTE.paper;
    ctx.fillRect(0, 0, format.width, format.height);

    let y = format.top;
    const space = format.space;
    const signatureWidth = space.signature;
    const signatureHeight = signatureWidth / SIGNATURE_RATIO;
    if (assets.signature) ctx.drawImage(assets.signature, left, y, signatureWidth, signatureHeight);
    else text("AInda dá?", left, y + signatureHeight - 8, 64, 800, PALETTE.ink);
    y += signatureHeight + space.afterSignature;
    text(texts.kicker, left, y, 28, 700, PALETTE.signal);
    y += space.afterKicker;
    text(texts.edition, left, y, 30, 500, PALETTE.soft);
    y += space.afterEdition;
    text(texts.headline, left, y, 54, 800, PALETTE.ink);
    y += space.afterHeadline;

    const rowHeight = space.row;
    const section = (title, rows) => {
      y += space.section;
      text(title.toUpperCase(), left, y, 24, 700, PALETTE.faint);
      y += 18;
      ctx.fillStyle = PALETTE.rule;
      ctx.fillRect(left, y, contentWidth, 2);
      if (!rows.length) {
        y += 56;
        text(texts.empty, left, y, 30, 500, PALETTE.soft);
        y += 16;
        return;
      }
      rows.forEach((row) => {
        const top = y + Math.round((rowHeight - 60) / 2);
        drawCrest(ctx, crests[row.clubId] || null, row.short, left, top, 60);
        text(row.name, left + 84, top + 28, 38, 700, PALETTE.ink, "left", 520);
        text(`${METRIC_LABELS[row.metric]} · agora ${formatProbability(row.value)}`, left + 84, top + 66, 27, 500, PALETTE.soft, "left", 520);
        text(formatDelta(row.delta), right, top + 46, 46, 800, row.favorable ? PALETTE.positive : PALETTE.danger, "right", 330);
        y += rowHeight;
      });
    };
    section(texts.risersTitle, summary.risers);
    section(texts.fallersTitle, summary.fallers);

    if (summary.club) {
      y += space.club;
      const boxHeight = 196;
      roundedRect(ctx, left, y, contentWidth, boxHeight, 16);
      ctx.fillStyle = PALETTE.surface;
      ctx.fill();
      ctx.strokeStyle = PALETTE.rule;
      ctx.lineWidth = 2;
      ctx.stroke();
      drawCrest(ctx, crests[summary.club.clubId] || null, summary.club.short, left + 28, y + 24, 44);
      text(texts.clubTitle, left + 88, y + 56, 30, 700, PALETTE.ink, "left", contentWidth - 116);
      const column = (contentWidth - 56) / 3;
      summary.club.metrics.forEach((entry, index) => {
        const x = left + 28 + index * column;
        text(entry.label.toUpperCase(), x, y + 108, 22, 700, PALETTE.faint, "left", column - 16);
        text(formatProbability(entry.value), x, y + 152, 44, 800, PALETTE.ink, "left", column - 16);
        const quiet = typeof entry.delta !== "number" || Math.abs(entry.delta) < MIN_DELTA;
        text(formatDelta(entry.delta), x, y + 182, 24, 600, quiet ? PALETTE.faint : entry.favorable ? PALETTE.positive : PALETTE.danger, "left", column - 16);
      });
      y += boxHeight;
    }

    const footer = [];
    if (texts.synthetic) footer.push({ value: texts.synthetic, size: 26, weight: 800, color: PALETTE.signal });
    footer.push({ value: texts.note, size: 28, weight: 700, color: PALETTE.ink });
    footer.push({ value: texts.ppNote, size: 23, weight: 500, color: PALETTE.soft });
    ctx.font = `500 21px ${FONT}`;
    [texts.sources, texts.model]
      .filter(Boolean)
      .forEach((line) => wrapLines(ctx, line, contentWidth).forEach((part) => footer.push({ value: part, size: 21, weight: 500, color: PALETTE.faint })));
    footer.push({ value: texts.url, size: 28, weight: 700, color: PALETTE.signal });
    const lineGap = (entry) => Math.round(entry.size * 1.45);
    let footerY = format.height - format.bottom - footer.slice(1).reduce((total, entry) => total + lineGap(entry), 0);
    footer.forEach((entry, index) => {
      if (index) footerY += lineGap(entry);
      text(entry.value, left, footerY, entry.size, entry.weight, entry.color);
    });
    return { contentBottom: y, footerTop: format.height - format.bottom - footer.slice(1).reduce((total, entry) => total + lineGap(entry), 0) - footer[0].size };
  }

  function loadImage(documentRef, url) {
    return new Promise((resolve) => {
      const ImageCtor = documentRef.defaultView && documentRef.defaultView.Image;
      if (!ImageCtor) return resolve(null);
      const image = new ImageCtor();
      image.decoding = "async";
      image.onload = () => resolve(image);
      image.onerror = () => resolve(null);
      image.src = url;
    });
  }

  async function loadAssets(documentRef, summary, manifest) {
    const clubIds = [...new Set([...summary.risers, ...summary.fallers].map((row) => row.clubId).concat(summary.club ? [summary.club.clubId] : []))];
    const entries = await Promise.all(
      clubIds.map(async (clubId) => {
        const entry = manifest && manifest[clubId];
        if (!entry || typeof entry.file !== "string" || !CLUB_ID.test(clubId)) return [clubId, null];
        return [clubId, await loadImage(documentRef, `assets/crests/${encodeURIComponent(entry.file)}`)];
      }),
    );
    return { signature: await loadImage(documentRef, SIGNATURE_URL), crests: Object.fromEntries(entries) };
  }

  async function renderBlob(documentRef, summary, formatKey, manifest) {
    const format = FORMATS[formatKey] || FORMATS["4:5"];
    if (documentRef.fonts && documentRef.fonts.load) {
      try {
        await Promise.all([500, 700, 800].map((weight) => documentRef.fonts.load(`${weight} 40px "Inter Tight"`)));
      } catch (error) { /* sem a fonte da marca: o card usa a alternativa do sistema */ }
    }
    const canvas = documentRef.createElement("canvas");
    canvas.width = format.width;
    canvas.height = format.height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas indisponível neste navegador");
    drawCard(ctx, summary, formatKey, await loadAssets(documentRef, summary, manifest));
    return new Promise((resolve, reject) =>
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Não foi possível gerar o card"))), "image/png"),
    );
  }

  const escapeHtml = (value) =>
    String(value).replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);

  function panelHtml(summary, clubs, selectedClub) {
    const options = Object.entries(clubs || {})
      .sort((left, right) => String(left[1].name).localeCompare(String(right[1].name), "pt-BR"))
      .map(([clubId, club]) => `<option value="${escapeHtml(clubId)}"${clubId === selectedClub ? " selected" : ""}>${escapeHtml(club.name || clubId)}</option>`)
      .join("");
    return `<details class="round-card-share">
      <summary>Baixar resumo da rodada (4:5 / 9:16)</summary>
      <div class="round-card-body">
        <p class="round-card-help">Imagem PNG com as maiores altas e quedas de probabilidade da rodada ${summary.round}${summary.synthetic ? " (demonstração, dados fictícios)" : ""}, gerada no seu navegador.</p>
        <label class="round-card-club">Destacar clube (opcional)
          <select data-round-card-club><option value="">Nenhum</option>${options}</select>
        </label>
        <div class="round-card-actions">
          <button type="button" class="btn-secondary" data-round-card-format="4:5">Baixar 4:5 <span>WhatsApp e feed</span></button>
          <button type="button" class="btn-secondary" data-round-card-format="9:16">Baixar 9:16 <span>Stories</span></button>
        </div>
        <p class="round-card-status" role="status" aria-live="polite"></p>
      </div>
    </details>`;
  }

  async function fetchManifest(win) {
    try {
      const response = await win.fetch("assets/crests/manifest.json", { headers: { Accept: "application/json" } });
      return response.ok ? await response.json() : {};
    } catch (error) {
      return {};
    }
  }

  /* Monta o botão num contêiner da aba Rodadas. options: { predictions, rounds, round, favorite } */
  function mount(container, options) {
    if (!container || !options || !options.rounds) return false;
    const first = buildSummary(options.predictions, options.rounds, { round: options.round });
    if (!first) {
      container.innerHTML = "";
      return false;
    }
    const documentRef = container.ownerDocument;
    const win = documentRef.defaultView;
    const favorite = options.favorite && options.rounds.clubs && options.rounds.clubs[options.favorite] ? options.favorite : "";
    container.innerHTML = panelHtml(first, options.rounds.clubs, favorite);
    const status = container.querySelector(".round-card-status");
    const select = container.querySelector("[data-round-card-club]");
    let manifest = null;
    container.querySelectorAll("[data-round-card-format]").forEach((button) =>
      button.addEventListener("click", async () => {
        const formatKey = button.getAttribute("data-round-card-format");
        const summary = buildSummary(options.predictions, options.rounds, { round: options.round, clubId: select.value || null, format: formatKey });
        if (!summary) return;
        button.disabled = true;
        status.textContent = "Gerando a imagem…";
        try {
          if (!manifest) manifest = await fetchManifest(win);
          const blob = await renderBlob(documentRef, summary, formatKey, manifest);
          const url = win.URL.createObjectURL(blob);
          const link = documentRef.createElement("a");
          link.href = url;
          link.download = fileName(summary, formatKey);
          documentRef.body.appendChild(link);
          link.click();
          link.remove();
          win.setTimeout(() => win.URL.revokeObjectURL(url), 4000);
          status.textContent = `Imagem ${FORMATS[formatKey].label} pronta: ${link.download}`;
        } catch (error) {
          status.textContent = "Não foi possível gerar a imagem neste navegador.";
        } finally {
          button.disabled = false;
        }
      }),
    );
    return true;
  }

  root.AIndaDaRoundCard = {
    FORMATS,
    PALETTE,
    buildSummary,
    cardTexts,
    drawCard,
    fileName,
    formatDelta,
    formatProbability,
    formatIsoDate,
    sourceLine,
    panelHtml,
    renderBlob,
    mount,
  };
})(typeof window !== "undefined" ? window : globalThis);
