# DESIGN.md — AInda dá?

> Índice operacional do design system, consolidado em 2026-12-02 na branch de revisão da rodada decisiva.
> Não é uma nova identidade nem substitui o processo de aprovação de marca. As decisões registradas e o código vigente continuam sendo as fontes de verdade.

## 1. Produto e direção

O AInda dá? responde em probabilidades: mostra o que os resultados significam para o futuro de cada clube, não apenas o placar. O produto é independente, experimental e neutro entre clubes. Priorizar leitura de números, contexto, transparência e facilidade de uso durante uma rodada.

A estética vigente é a de **app esportivo mobile-first, escuro por padrão**, conforme D-051 e D-052. A seção histórica "Caderno de dados, não painel" de BRAND_GUIDELINES.md documenta a direção anterior (D-024/D-025); não deve ser aplicada literalmente contra o redesign posterior. Preservar o rigor editorial daquela direção, não seus componentes superados.

### Fontes de verdade e precedência

| Fonte | Responsabilidade |
|---|---|
| [BRAND_DECISIONS.md](docs/brand/BRAND_DECISIONS.md) | Registro de aprovações, incluindo D-046, D-051–D-055; decisões posteriores prevalecem quando explicitamente atualizam as anteriores |
| [BRAND_GUIDELINES.md](docs/brand/BRAND_GUIDELINES.md) | Nome, símbolo, assinatura, proteção, procedência e princípios de marca |
| [REDESIGN_SPEC.md](docs/ux/REDESIGN_SPEC.md) | Layout e jornadas aprovadas, v2.1/v2.2 |
| [CONTENT_GUIDELINES.md](docs/storytelling/CONTENT_GUIDELINES.md) | Linguagem, integridade editorial e comunicação de incerteza |
| [styles.css](apps/web/assets/styles.css) | Tokens CSS efetivamente carregados pelo site, inclusive tema claro |
| [frontend.md](docs/architecture/frontend.md) | Rotas, contratos de consumo e responsabilidades do frontend |
| [AGENTS.md](AGENTS.md) | Handoffs, revisão, qualidade, integridade e gate de publicação |

Se houver divergência, registrar o conflito no PR. Não alterar a identidade, a metodologia ou um contrato de dados para ajustar uma tela. As extensões P04–P20 desta branch são implementação em revisão; o registro de decisão de marca permanece sob governança do Agente 08/dono do produto.

## 2. Identidade visual

- Grafia: **AInda dá?**, A e I maiúsculos, acento e interrogação. Pronúncia natural, sem soletrar AI.
- Assinatura oficial em SVG: usar a variante compacta reversa no escuro e compacta principal no claro no cabeçalho. Não reconstruir a marca com texto e caractere de interrogação.
- Símbolo: completo >=64 px; compacto de 30 a 63 px; reduzido abaixo de 30 px. Preservar proporções, área de proteção e cores do SVG oficial.
- Papel da marca #F7F5EF, tinta #17191C, sinal #D9381E e sinal escuro #FF6A4D. Fundo claro da interface #FAFAF7 (diferente do papel da marca).
- Inter Tight é a fonte da UI (D-051), com numerais tabulares. Assinatura em Inter Tight 800 convertida em contorno. Não utilizar o token legado --serif como autorização para introduzir Georgia.
- Escudos e padrões de clube são dados identificadores, não elementos da marca. Usar o manifesto de escudos, marcador neutro quando faltar um arquivo autorizado. Duck apenas nos contextos de carregamento aprovados em D-053/D-054.

## 3. Tokens

A tabela é uma referência humana de styles.css; não criar um segundo arquivo de tokens divergente. Componentes devem usar variáveis CSS, não hexadecimais independentes (exceto exportações raster que precisam resolver a paleta).

| Token | Escuro (padrão) | Claro | Função |
|---|---|---|---|
| --paper | #17191C | #FAFAF7 | Fundo |
| --surface | #1D2024 | #FFFFFF | Cards |
| --surface-2 | #24282E | #F1F0EA | Controles e camadas secundárias |
| --surface-3 | #2C3138 | #E7E5DD | Estados de interação |
| --ink | #F7F5EF | #17191C | Texto e números principais |
| --ink-soft | #B9BBBF | #4A4E55 | Contexto |
| --ink-faint | #8D9198 | #6B6F76 | Metadados |
| --rule | #2D3138 | #E2E1DB | Bordas |
| --signal | #FF6A4D | #D9381E | Destaque de navegação/marca |
| --signal-fill / --on-signal-fill | #D9381E / #FFFFFF | idem | Botão primário |
| --live / --live-ink | #FF3B30 / #FF6B61 | #E0261B / #B81F16 | Estado esportivo ao vivo |
| --title | #F7F5EF | #17191C | Título |
| --libertadores / --positive | #8FB2EE | #1F4F99 | G4, Libertadores ou evolução favorável |
| --sudamericana | #E6AC58 | #8A5300 | Sul-Americana, avisos |
| --danger | #F08A82 | #B3261E | Rebaixamento / desfavorável |
| --draw | #8D9198 | #6B6F76 | Empate |
| --series-4 / --series-5 | #E48CC4 / #8FD18A | #A3307C / #3F7F3A | Comparações adicionais |

Raios aprovados: card 16 px, botão 12 px, controle 10 px. Bordas finas; sombra discreta apenas quando necessária para distinguir uma camada modal. Usar espaçamentos coerentes (4, 8, 12, 16, 24, 32 px como referência de implementação; não um novo token obrigatório). Texto normal >=4,5:1, grande e elementos gráficos >=3:1; evitar --signal como texto pequeno no claro quando o contraste não atingir AA. Validar contraste também sobre superfícies.

## 4. Componentes e hierarquia

| Componente | Comportamento e fonte |
|---|---|
| Cabeçalho | Assinatura, competição, edição e tema; shell.js e mobile-nav.js. Desktop >=900 px; mobile com navegação inferior de cinco itens |
| Cards | surface + rule, raio 16 px. Match card tocável, dados detalhados em folha/modal. Hierarquia por tamanho e peso, sem gradientes ou estética de aposta |
| Chips | Grupos de opções curtas, aria-pressed, foco visível e área de toque adequada. Não usar cor como único sinal |
| Seletores | Usar select nativo para listas longas de clubes ou métricas quando não houver o seletor em folha aprovado; manter rótulo e foco |
| Tabelas | Cabeçalhos semânticos, posições/placares/percentuais tabulares, nomes legíveis, rolagem horizontal restrita à tabela quando necessária |
| Gráficos | Eixo de probabilidade 0–100%, valores/horários visíveis, rótulos e marcadores além da cor. Não preencher lacunas. Faixa de cenários não é intervalo de confiança |
| Folhas | shell.js e live-ux.js: dialog nativo, fechar por botão/Esc, foco devolvido, conteúdo rolável, safe-area mobile; centralizado no desktop |
| Metodologia | Resumo contextual e detalhes expansíveis, mais página Como calculamos. Não remover limitações |
| Rodapé | P19: exploração, transparência, competições e créditos, com atribuições exatas no HTML estático; Gate G4 e ADR-0014 continuam válidos |
| Card social | P11: PNG quadrado 1080 x 1080, clube, disputa, probabilidade, referência, observação e nota provisória; sem apresentar estimativa como certeza |
| Card resumo da rodada | Card #85: PNG 1080 x 1350 (4:5) e 1080 x 1920 (9:16) gerado no navegador (round-summary-card.js); assinatura, rodada e data da edição, maiores altas e quedas em p.p., clube opcional, nota de incerteza e fontes; escudos só do manifesto |

Layout responsivo: mínimo funcional de 360 px, testar 375 px e 1280 px conforme frontend.md, além de 1920x1080 e 1280x720 para TV. A área de ação deve ser utilizável por toque e teclado. Usar 44 px como meta para controles novos, foco claro e respeitar prefers-reduced-motion. Não criar reprodução automática ou carrossel obrigatório.

## 5. Experiência Ao vivo (P04–P17)

- Estado de fonte, última observação, consulta e cálculo são conceitos distintos. Nunca confundir HTTP bem-sucedido com placar recente.
- Banner da rodada decisiva e promoção da navegação podem aparecer antes do início sem anunciar que já há jogo em andamento.
- Central personalizada: clube, disputa, probabilidade atual, comparação com a referência, posição provisória e curva temporal. Manter a edição oficial identificável.
- Atualização não apaga filtros, seletores, diálogos abertos ou o último resultado válido. Não desenhar dados ausentes nem 0 x 0 antes do início.
- Linha do tempo mostra observações e mudanças confirmadas, com correções identificadas; não atribui causalidade a um gol isolado.
- Radar usa amplitude de probabilidades condicionais por desfecho; explicitar amostra insuficiente e faixa parcial. Não usar midpoint para representar faixas continentais.
- Simulador condicionado preserva placares observados e jogos encerrados; hipótese não vira dado real. P14 lista desfechos favoráveis, não condições necessárias ou suficientes.
- Replay separado do estado atual; somente observações compatíveis com a versão e o snapshot. Distinguir histórico central, reconstrução amostral e sessão local.

## 6. Modo TV / segunda tela (P20)

Entrada na página Ao vivo; rota direta #/ao-vivo/tv com clube/disputa opcionais no hash. A rota continua consumindo o controlador e o motor da competição existente. Não cria outra fonte, outra regra de desempate nem outro ciclo de consulta na mesma aba.

O painel usa três regiões em telas grandes: placares da rodada, recorte da tabela provisória, clube/disputa em destaque com comparação e variações. Em telas menores, as regiões se empilham. Valores grandes, contraste e rótulos textuais. Não girar painéis automaticamente nem usar animações que atrapalhem a leitura. Estado da fonte permanece visível inclusive em caso de falha.

Abrir em outra aba mantém clube/disputa no endereço, não transmite dados privados. A segunda tela possui seu próprio navegador/controlador, não sincroniza escolhas de abas em tempo real. Fullscreen depende de clique e suporte do navegador; sair de fullscreen não precisa sair do painel. Quando indisponível, o painel continua utilizável. Não prometer tela sempre ligada. Tecla Esc e botão Voltar fecham o modo TV.

Série A usa live-round.js, com faixas externas e histórico quando disponível. Premier League/LaLiga usam league-live.js e as zonas do forecast de cada competição, sem transplantar as quatro vagas de rebaixamento ou regras brasileiras. A comparação europeia é com a edição publicada/modelo sem placares ao vivo; não necessariamente início exato da rodada. Não rotular horário de ingestão como observação da fonte.

## 7. Voz e integridade estatística

- D-046: preferir "probabilidade"; rótulos curtos (Título, G4, Queda) são válidos. Nunca linguagem de aposta ou certeza indevida.
- Usar pontos percentuais na comparação de probabilidades, não porcentagem relativa. Explicar p.p. na primeira menção ou legenda.
- 0%/100% estimados não significam impossível/garantido. Certeza matemática só quando comprovada. Com 20 mil simulações, o erro-padrão máximo de Monte Carlo é ~0,35 p.p., sem incluir erro de modelo.
- Faixas continentais são extremos entre cenários, não intervalos de confiança nem médias com pesos inventados.
- Cada dado deve ter referência temporal e procedência. Não mostrar dados sintéticos como reais; marcar previews e cards demonstrativos.
- Sem fotos/escudos sem licença, neon de aposta, gradientes decorativos, gritos ou marca de clube dominante.

## 8. Checklist de revisão (Agentes 05, 06, 08 e 00)

Antes de merge/deploy: validar tema escuro/claro, contraste WCAG AA, 360/375/768/1280/1920 px, navegação por teclado, foco em diálogos, reduzido movimento, falha/recuperação da fonte, estados agendado/ao vivo/intervalo/final, leitura do histórico quando a migração existir, versões incompatíveis, faixas, dados sintéticos isolados, atribuições e Gate G4. Rodar CI e testes JS; registrar evidência real em PR. A aprovação visual de um protótipo não equivale a validação de produção.

Novos componentes devem reaproveitar tokens e primitivas existentes; divergências exigem registro e revisão. Não alterar main ou publicar sem os gates de AGENTS.md.
