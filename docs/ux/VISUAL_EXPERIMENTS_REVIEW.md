# Guia de avaliação — evolução visual inspirada no Mita Aí

## Acesso e segurança
- Branch: `codex/mitaai-visual-evolution`, base `codex/rodada-decisiva-ux-refinement` (PR #19).
- Abra [previews/visual-evolution/index.html](../../previews/visual-evolution/index.html), baixe o HTML e abra no navegador. É autocontido, inclui a assinatura SVG aprovada e a fonte local Inter Tight (OFL incorporada), não consulta API nem depende de HTMLPreview. A demo usa a fixture sintética gerada com o motor existente; não é uma temporada real.
- Landing separada: `apps/web/conhecer/index.html` quando servida com os arquivos estáticos. Busca o snapshot e a revisão publicados, valida versões e datas; se indisponíveis, informa o estado vazio. Não substitui a Home, e nenhum deploy foi iniciado.
- A landing real direciona a simulação ao fluxo existente. A demonstração de cenário com valores condicionais pré-calculados é exclusiva do laboratório fictício.

## Roteiro A/B
| Avaliação | Onde e como testar | Resultado esperado |
|---|---|---|
| A | Botão A · sem 3D | Mesmos dados, gráficos e interações, sem profundidade |
| B | Botão B · profundidade | Quatro efeitos experimentais; números idênticos |
| Card | Controle Partida / `?efeitos=card` | Desktop: tilt discreto no hover; mobile: entrada curta e card estático, toque abre sheet |
| Bilhete | Controle Bilhete / `?efeitos=ticket` | Camadas de papel e leve perspectiva no desktop; sombras contidas no mobile |
| Cenário | Controle Cenário / `?efeitos=scenario` | Confirme hipótese na demo: transição curta, resultado permanece legível |
| Abertura | Controle Abertura / `?efeitos=hero` | Entrada curta no painel; sem alterar assinatura ou números |
| Animação numérica | Alterne clube, selecione rodada pelo teclado ou confirme hipótese | Até 380 ms, valor final acessível imediatamente; ausências e faixas não interpoladas |
| Gráfico | Escolha disputa; toque, arraste, use setas/Home/End; abra comparação | Escala 0–100%, leitura sincronizada, traços distintos, até quatro clubes |
| Sheet | Abra e feche partida; use Escape/fechar | Detalhes, foco de volta ao botão; no celular a folha abre embaixo |
| Tema | Botão Tema claro/escuro | Mesmo conteúdo e controles em ambos os temas |
| Dados | Escolha G4 e compare Aurora na R33 | Lacuna sintética proposital: travessão, sem zero artificial |
| Rodapé | Role até o final; abra fontes e licenças | Links reais, atribuições intactas, composição compacta no mobile |

No laboratório os controles estão sempre disponíveis; na landing real os flags só são habilitados por `?experimentos=1&efeitos=card,ticket,scenario,hero`. Use `efeitos=nenhum` ou `efeitos=todos`. Nenhum efeito experimental está habilitado no produto principal.

## Comparação da aplicação existente
Sirva a versão base e a branch com os mesmos snapshots (não misture dados reais e fixtures). Em `#/rodadas/time`, `#/rodadas/comparar` e `#/rodadas`, observe o gráfico antigo versus readout novo, seleção por teclado/ponteiro, pontos isolados, data, versão e p.p. quando a comparação é válida. Em `#/clubes/{id}`, verifique que a série de uma edição ausente não vira zero e o link leva à evolução interativa. Em `#/ao-vivo`, compare resultado de cenário escalar; faixas continuam sem interpolação. Home mantém seus blocos aprovados. Rodapé usa assinatura oficial e preserva o gate G4.

## QA e homologação
- Execute `node --test tests/js/*.test.js` e comandos de CI do projeto.
- A suíte `tests/browser/visual-lab.cjs` cobre 320/375/390/768/1080/1280/1440 px, dois temas, A/B, teclado, toque e arraste, seleção de quatro clubes, lacunas, abertura/fechamento de sheet, foco, invariância estatística, movimento reduzido, overflow e alvos principais. O workflow `visual-qa` armazena capturas e relatório de cada caso como artefato, mesmo em falha. Dependência Playwright somente no runner de teste.
- 22 asserções unitárias novas executadas em runtime JS com asserções equivalentes às de node:test: aprovadas. Sintaxe dos módulos alterados e suíte de navegador verificada.
- O checkout do GitHub no ambiente local falhou por DNS. Não há evidência de execução de Chromium nesta branch ou de WCAG AA integral, CI Python ou capturas antes/depois do app completo no momento do commit. A suíte browser precisa ser executada e seu resultado inspecionado antes de aprovar. Não confundir script implementado com teste aprovado.
- Não aplicar merge/deploy até revisão 00/06 e licença G4. Não declarar experimento aprovado. Agente 08: revisar linguagem/editorial e variantes. Agente 05: rever integração e navegação mobile. Agente 06: executar CI, browser real e acessibilidade, medir desempenho comparável. Agente 00: aceitar/rejeitar variantes e coordenar integração com PR #19 e P18/P20.

## Escopo
Refinamentos seguros de leitura e apresentação, sem alteração do motor, API ou fonte de dados. Não há migração de arquitetura. O trabalho não cobre ainda uma reformulação global de todos os componentes em todas as competições; as outras competições não receberam alterações diretas de HTML ou lógica. A reprodução local em aparelho iOS/Android e a validação visual da aplicação inteira são gates pendentes.
