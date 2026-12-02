# Auditoria de transferência visual — Mita Aí → AInda dá?

Data: 2026-12-02. Propostas em revisão, não decisões de marca. Base: `codex/rodada-decisiva-ux-refinement` (PR #19), derivada da integração e da main 6f8d483c799e228dead0129c9a06f167bbf43ce5. A main não recebeu essas entregas; a branch separada preserva o trabalho de UX ao vivo. Não integra P18/P20 da outra branch.

## Fontes
- AInda dá?: AGENTS.md, agents/05-frontend.md, agents/08-brand-storytelling-ux.md, BRAND_GUIDELINES.md, BRAND_DECISIONS.md, BRAND_CONTEXT.md, REDESIGN_SPEC.md, UX_PRINCIPLES.md, USER_JOURNEYS.md, CONTENT_GUIDELINES.md, frontend.md; código de rounds.js/css, app.js, styles.css, shell.js, simulator.js e index.html.
- Mita Aí: [branch de referência](https://github.com/VitorBSP/cartola-robot/tree/codex/mitaai-fidelidade-html/frontend), componentes spark-chart.tsx, history.ts, motion.ts, effects.ts, landing.tsx, footer.tsx, metrics.tsx, results-plot.tsx, comparison-controls.tsx, details-sheet.tsx, GUIA_P11_2.md, DECISIONS.md; app/editorial.css e CSS de referência base, home, resultados, atletas e footer.
- Capturas inspecionadas: inicio-revisao-390.png, grafico-revisao-390.png, escalar-revisao-1440.png, rodape-revisao-1440.png em frontend/qa-fidelidade. O README registra as condições de captura (Edge/Chromium, fontes locais, recursos externos bloqueados).
- A revisão D-051/D-052 (v2.1/v2.2) prevalece sobre a estética editorial antiga D-024: UI Inter Tight, tema escuro, cards, navegação inferior, Home enxuta. Não recuperar Georgia nem o caderno antigo.

| Conceito | Como funciona no Mita Aí | Equivalente atual no AInda dá? | Ganho esperado | Conflitos | Decisão |
|---|---|---|---|---|---|
| Hierarquia de hero | Manchete curta, número dominante, CTA, contexto visível (inicio 390) | Home funcional por disputa/clube e mosaico | Maior clareza da pergunta principal | Não substituir os três blocos aprovados; não importar a paleta/Archivo | Refinar implementação atual, experimentar landing |
| Seleção temporal | SparkChart e ResultsPlot, slider ARIA, ponteiro capturado, Home/End/setas, valores sincronizados | seriesChart, focusChartIndex, bindCharts, comparação com slider já existente | Teclado, toque e destaque do ponto; leitura sincronizada | Não duplicar gráfico nem auto-escalar probabilidade | Refinar implementação atual |
| Lacunas | historySamples e splitChartLine preservam null | seriesChart inicia novo segmento depois de null | Não interpolar ausências, mostrar ponto isolado | Suavização cúbica do Mita Aí pode sugerir comportamento não observado | Reutilizar conceito existente; manter segmentos retos |
| Comparação | Até dois atletas, seleção contextual, chips removíveis | Até quatro clubes, seletor e tabela sincronizada | Resumo de valores junto ao gráfico, foco consistente | Não reduzir limite para dois; não criar outro comparador | Refinar implementação atual |
| Animação métrica | motion.ts, 420 ms cúbico, aria-hidden + sr-only | Números atualizados diretamente | Transições curtas e canceláveis para métricas escalares válidas | Não animar faixas nem inventar valores, respeitar reduced motion | Refinar implementação atual |
| Sheet de detalhe | Dialog nativo, estágios, grip, foco restaurado | shell.js e live-ux.js, sheets existentes | Melhor descoberta progressiva | Snap/arraste concorreria com rolagem; não criar novo sistema | Reutilizar conceito existente; preservar primitivas |
| Card 3D | P11.2 carta responde ao cursor | Match card D-051 | Personalidade em um cartão focal | v2.1 rejeita decoração excessiva, não deformar marca | Criar experimento isolado |
| Bilhete | P10 rodapé com ticket e três links | Rodapé estático e CTA de simulação | Composição editorial que ensina percurso | Não importar campo, brasão, verde/dourado, slogan | Criar experimento isolado |
| Revelação de resultado | P11.2 medalha/braçadeira | Simulação existente | Feedback curto após confirmação | Não associar resultado a prêmio/vitória, nem alterar números | Criar experimento isolado, sem medalha |
| Entrada de landing | Hero e amostra própria, rota separada | Home SPA funcional | Apresentar valor sem cadastro, SEO | Não trocar Home nem incluir amostra como dado real | Criar experimento isolado |
| Footer | Encerramento editorial, navegação e legal; versão mobile compacta | Rodapé v2 com créditos obrigatórios | Identidade e menos duplicação no mobile | Gate G4: texto exato, fontes e retirada de escudos | Refinar implementação atual, preservar atribuições |
| 3D permanente / gradientes / campo | Identidade de outro produto | Interface esportiva limpa | Sem ganho comprovado | Marca, custo e legibilidade | Não implementar |
| Sparklines em toda tabela | Histórico de atletas por linha | Mini-histórico já existe em Home/clube | Pouco ganho para navegação geral | Densidade e custo; série nem sempre existe | Não implementar indiscriminadamente |

## Implementação e revisão
Etapas independentes: A auditoria; B/C gráficos, motion e espaçamento com os tokens existentes; D seleção contextual/reuso de folhas; E landing e demonstração isolada; F efeitos opt-in; G evidências e gates. As variantes A/B usam a mesma fixture sintética explicitamente identificada quando não há snapshot disponível. Dados reais permanecem no produto. As capturas locais não devem ser apresentadas como capturas da produção. Acessibilidade e licenças precisam de homologação antes de publicação.
