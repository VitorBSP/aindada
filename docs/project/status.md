# Status do projeto — iteração 1 (2026-10-26)

Responsável pelo registro: Agente 00. Todo o trabalho desta iteração foi executado em uma única
sessão, seguindo os contratos dos agentes. A única execução como subagente separado foi a revisão
independente do Agente 06.

## Implementado (com evidência)

| Agente | Entrega | Evidência |
|---|---|---|
| 00 | Estrutura, AGENTS.md, 8 contratos, subagentes, 6 ADRs, roadmap, riscos, CLI e pipeline | `python -m brasileirao.cli --help`; `docs/` |
| 01 | Contratos Pydantic, registro de 46 clubes, ingestão raw/silver/gold com manifesto (SHA-256, commit, licença), log de mudanças, validação com exceções conhecidas, adaptador football-data.org | 9.545 jogos 2003–2026; `data/gold/quality_report.json` sem erros; testes `test_data_pipeline.py` |
| 03 | Regulamento 2026 versionado em TOML, desempate do Art. 15, vagas do Art. 6º §§1–5, Art. 7º e 8º, 32 cenários externos | 26 testes em `test_qualification.py`, `test_standings.py` e `test_scenarios.py` |
| 02 | Elo, ataque/defesa, forma, Poisson (A), Dixon-Coles (B), Monte Carlo vetorizado com ratings dinâmicos e fixos | 10 mil simulações em ~3 s; `test_simulation.py`, `test_ratings.py` |
| 06 | Backtesting temporal (partidas e temporadas), ajuste de hiperparâmetros, calibração, seleção de modelo, revisão independente | `data/gold/backtest_report.json`; `docs/methodology/validation.md` |
| 04 | Esquema do snapshot, SQLite, API FastAPI com 8 rotas, espelho estático | `test_pipeline_and_storage.py`; `test_api.py` (pulado aqui, sem FastAPI) |
| 05 | Interface: início, classificação com seletor de cenários, clubes, partidas, metodologia | capturas em 1280 e 375 px, sem erros de JS nem rolagem horizontal |
| 07 | Dockerfile, compose (API + pipeline), CI (ruff, mypy, pytest), workflow de atualização desativado, `.env.example` | arquivos em `.github/` e na raiz; **Docker não executado neste ambiente** |

Validação final: `ruff check`, `ruff format --check` e `mypy --strict` sem erros em 33 arquivos.
`pytest`: 88 passaram e 1 módulo foi pulado (API).

## Resultado atual (snapshot de 2026-10-18, 308/380 jogos, 10.000 simulações, semente 2026)

Probabilidades por clube (título e rebaixamento): retiradas deste arquivo pela decisão B1
(2026-10-27); ficam no registro local `data/editorial/status_numeros_reais.md`, não versionado.
Libertadores em faixa, por depender de três torneios em aberto.
Dados da fonte até 18/10. Os 12 jogos com data passada sem placar foram simulados.

## Parecer do Agente 06: aprovado com ressalvas

| Achado | Severidade | Situação |
|---|---|---|
| Backtest de temporada reaproveitava estado entre checkpoints e, com jogos adiados, via partidas futuras | Alta | **Corrigido** (estado reconstruído por checkpoint); relatório regenerado; conclusão mantida |
| Vice da Copa fora da Série A gerava vaga extra | Média | **Corrigido**, com 2 testes novos |
| Vagas liberadas ordenadas por fase vs. leitura literal "ainda não classificado" | Baixa–média (interpretação) | Documentado, fixado em teste, consulta à CBF pendente |
| Escolha dinâmico/fixo feita nas temporadas de teste | Baixa | **Corrigido**: agora escolhida na validação |
| Cartões não simulados no desempate | Baixa | Documentado. Em 2026 a cobertura de cartões é parcial (185/308), então o critério de cartões é substituído por sorteio, com aviso |
| Empate total na tabela observada exibido em ordem alfabética | Baixa | Pendente (só afeta exibição) |

## Pendências e próximos passos (por responsável)

1. **01**: obter token da football-data.org e validar o adaptador com a API real. Conferir com a
   CBF os 12 jogos sem placar e a duplicidade de 2009. Resolver a licença de 2024+ (bloqueia a
   publicação).
2. **03**: consultar a DCO/CBF sobre o § 5º e a ordem das vagas liberadas. Atualizar o TOML quando
   saírem os campeões (Sul-Americana em 21/11, Libertadores em 28/11, Copa do Brasil em 06/12).
3. **02**: ~~modelar empates e propagar incerteza~~ (avaliados na iteração 3; nenhum dos dois
   adotado pela validação). Falta: escolher `strength_sd` por origem móvel e criar o Modelo C
   (multiclasse calibrado).
4. **06**: benchmark com odds de fechamento (Football-Data.co.uk) e monitoramento de drift por rodada.
5. **04/07**: ~~rodar `pytest` com FastAPI instalado~~ (feito na iteração 2). Falta
   `docker compose up`. Migrar para PostgreSQL quando houver deploy.
6. **05**: migrar para Next.js/TypeScript (ADR-0005) e adicionar teste de interface automatizado.

## Limitações do ambiente desta iteração

Os registros PyPI e npm e os sites externos estavam bloqueados no shell. Só o GitHub estava
acessível. Por isso não foram executados aqui: FastAPI, Docker, Next.js e as fontes CBF,
football-data.org e Football-Data.co.uk.

## Iteração 2 (2026-10-26) — ambiente local com dependências completas

Responsável pelo registro: Agente 00. Handoff para 04, 06 e 07.

- **O que mudou**: Python 3.12.10 instalado na máquina local; `.venv` com
  `pip install -e ".[api,sources,dev]"` (FastAPI 0.162, pandas 3.1, pandas-stubs 3.0.5, mypy 2.4).
  `scripts/install_claude_agents.py` instalou os 8 subagentes em `.claude/agents/` e os workflows
  em `.github/workflows/`. Novo módulo `src/brasileirao/frame_values.py` (`as_int`, `as_timestamp`)
  usado em `pipeline.py`, `ratings/history.py`, `data_pipeline/validation.py`,
  `validation/backtest.py` e `validation/report.py`: com o pandas-stubs atual, o `mypy --strict`
  acusava 14 erros de tipagem em valores lidos via `itertuples`/`groupby`. Sem mudança de
  comportamento.
- **Evidência**: `pytest` → 95 passaram, 0 pulados (inclui `test_api.py`); `ruff check`,
  `ruff format --check` e `mypy` sem erros em 34 arquivos. `uvicorn apps.api.main:app` respondeu
  200 nas 8 rotas (`/api/health`, `/api/seasons` → 27 snapshots até 2026-10-18, standings, matches,
  predictions, teams/flamengo, probability-history, models/metrics) e em `/` (interface, sem erros
  de console).
- **Premissas e limitações**: a porta 8000 estava ocupada por outro processo local; a API foi
  verificada na porta 8001. Docker não foi executado. Aviso de depreciação do Starlette sobre
  `httpx` no `TestClient` (não afeta os testes).
- **Próximo responsável**: 07 (`docker compose up`), 06 (pendências do item 4), 02 (item 3).

## Adição — Agente 08 Brand Manager & Identidade Visual (2026-10-26)

O projeto passa a ter nove agentes (00–08).

- **O que mudou**: `agents/08-brand-manager.md`; subagente `brand-manager` em `.claude/agents/` e
  `infrastructure/claude-agents/`; `docs/brand/` (CONTEXT, EXPLORATION, DECISIONS, GUIDELINES);
  `AGENTS.md`, `README.md`, `docs/roadmap.md` (trilha de marca M1–M5), contratos 00, 02, 05 e 06 e
  `docs/architecture/frontend.md` atualizados com as responsabilidades e handoffs do 08.
- **Evidência**: arquivos acima. Contrastes WCAG das 3 paletas preliminares calculados pela fórmula
  de luminância relativa (valores em `BRAND_EXPLORATION.md`). Nenhum código alterado.
- **Premissas e limitações**: público-alvo é hipótese. Nenhum nome teve domínio, INPI ou perfis
  sociais verificados. Nenhum elemento de marca está aprovado; "Brasileirão em Probabilidades"
  segue como nome de trabalho.
- **Próximo responsável**: **00 / dono do produto** responde às questões Q1–Q9 e escolhe 1–2
  direções em `docs/brand/BRAND_DECISIONS.md`. Depois, **08** aprofunda nomes e faz a verificação
  formal da lista curta. O **05** não muda a interface até haver decisão.

## Agente 08 — aprofundamento das direções A e B (2026-10-26)

- **O que mudou**: decisão D-003 registrada; `BRAND_EXPLORATION.md` (iteração 2: variações de nome,
  verificação de domínios, símbolos, paletas, voz, comparação, descartes); 7 esboços SVG em
  `docs/brand/exploration/svg/`; quadro `docs/brand/exploration/board.html`; `.claude/launch.json`
  com o servidor `brand-board`; contexto, decisões (Q10, Q11) e roadmap atualizados.
- **Evidência**: consultas ao Registro.br e ao RDAP Verisign registradas com resultado; quadro
  aberto no navegador e símbolos inspecionados de 16 a 128 px. Dois problemas encontrados: A3
  confundido com ícone de menu (registrado) e B1 lido como "2" em 16 px (corrigido e reverificado).
- **Premissas e limitações**: INPI e perfis sociais não verificados; wordmarks usam fontes do
  sistema; contrastes calculados, não medidos em tela.
- **Próximo responsável**: dono do produto (Q1–Q11); depois, o Agente 08 na Etapa 3.

## Agente 08 — nome decidido e 8 estilos de símbolo (2026-10-26)

- **O que mudou**: decisões D-004 (nome "Ainda dá?"), D-005 (paleta principal Papel e tinta com
  vermelho-sinal) e D-006 (símbolo em exploração) registradas; Q4, Q8, Q10 e Q11 resolvidas ou sem
  objeto; Q12 (domínio) aberta. 8 SVGs em `docs/brand/exploration/svg/simbolos/` e quadro
  `docs/brand/exploration/simbolos.html`; `BRAND_EXPLORATION.md` (iteração 3), contexto, roadmap e
  `docs/architecture/frontend.md` atualizados.
- **Evidência**: quadro aberto no navegador; símbolos conferidos em 96, 48, 32 e 16 px e como ícone
  de app na paleta principal; console sem erros.
- **Premissas e limitações**: versões reversa e mono geradas, mas não inspecionadas visualmente;
  texto do selo e wordmark em fontes do sistema; INPI não verificado; domínios `aindada.com.br` e
  `aindada.com` com terceiros.
- **Próximo responsável**: dono do produto escolhe 2–3 estilos; o Agente 05 só troca o nome na
  interface depois do kit da Etapa 4.
- **Atualização**: questões Q1–Q12 respondidas no app e registradas como D-007 a D-014 (torcedor
  engajado; expansão além da Série A; odds só como referência; provocação leve; gratuito; Instagram,
  X e WhatsApp; sem orçamento; domínio preferido `aindada.app.br`, não registrado). Aberta: Q13
  (estilos de símbolo a refinar).
- **Rodada 2 de símbolos (D-015)**: 8 SVGs em `docs/brand/exploration/svg/simbolos-r2/` e quadro
  `simbolos-r2.html` com teste de avatar redondo. Conferidos visualmente: visão geral, 32/16 px e
  avatares; reversa e mono não. Aberta: Q14 (base do símbolo final).

## Iteração 3 (2026-10-26): empates e incerteza de parâmetros (Agente 02, gate do 06)

- **O que mudou**: `GoalsModel` ganhou `draw_inflation` (diagonal × (1 + δ), δ por MV),
  covariância dos coeficientes (`home_covariance`/`away_covariance`), `sample_parameters` e
  `expected_goals_by_draw`. Novo `SimulationUncertainty` em `config.py`; `SeasonSimulator.run`
  aceita `uncertainty` (coeficientes sorteados e força latente por clube, com geradores próprios
  derivados da semente). O backtest foi refatorado em `prepare_checkpoints` +
  `score_simulation_variants`. O relatório seleciona inflação e incerteza na validação e grava
  `draw_inflation` e `simulation_uncertainty` em `model_config.json`. O pipeline lê os dois campos.
  `ModelInfo` (snapshot) ganhou `draw_inflation` e `simulation_uncertainty`, opcionais e com
  padrão, portanto compatíveis com snapshots antigos (handoff para o 04).
- **Evidência**: `pytest` → 111 passaram (16 novos); `ruff`, `ruff format --check` e `mypy` sem
  erros. `python -m brasileirao.cli backtest` (10 min 51 s) regenerou `data/gold/backtest_report.json`
  e `model_config.json`. Resultados em `docs/methodology/validation.md`, etapa 2.
- **Resultado**: inflação de empates **não adotada** (corrige a taxa média de empates, 26,1% → 26,9%
  contra 27,3% observados, mas o log loss de posição na validação piora: 2,2614 → 2,2665). Incerteza
  **não adotada** (validação já tinha cobertura de 91,7%; toda incerteza extra piorou o log loss de
  posição). No teste, a força latente com sd entre 0,075 e 0,10 corrigiria a cobertura (86,9% →
  90–91%) sem piorar o log loss. Isso foi registrado, mas não foi usado para escolher.
- **Efeito em produção**: nenhum. `model_config.json` mantém a mesma configuração (inflação e
  incerteza desligadas) e a simulação sem incerteza é idêntica à anterior para a mesma semente;
  `MODEL_VERSION` não mudou e os snapshots publicados continuam válidos.
- **Premissas e limitações**: avaliação com 2.000 simulações por checkpoint; regras de 2026 aplicadas
  a temporadas antigas no backtest de temporada.
- **Próximo responsável**: 06 revisar a etapa 2. 02 avaliar `strength_sd` por origem móvel. 04
  expor os novos campos de `ModelInfo` na interface, se desejado.
- **Rodada 3 de símbolos (D-016)**: dono do produto escolheu as linhas R5, R4 e R8 (ordem %?); o
  descarte de R5 foi revertido. 7 variações novas em `docs/brand/exploration/svg/simbolos-r3/` e
  quadro `simbolos-r3.html`. Achado: R5c falha na versão mono. Reversa e mono de R4c e R8a–c não
  conferidas visualmente. Aberta: Q15 (variante e papel de cada símbolo).

## Agente 08 — símbolo aprovado (2026-10-26)

- **O que mudou**: D-017 registrada (símbolo = R5 com % claro no preenchimento). Arquivos em
  `docs/brand/assets/simbolo/`: principal, reverso, mono e mono reverso (% vazado por máscara),
  reduzido para menos de 48 px, `favicon.svg` com troca para tema escuro, prévia `index.html` e
  `previa.png`. Seções de nome, símbolo e paleta no `BRAND_GUIDELINES.md`. Servidor `brand-assets`
  (porta 8092) em `.claude/launch.json`.
- **Evidência**: prévia renderizada com o Edge em modo headless (`previa.png`), mostrando as quatro
  versões em 192/96/48/32 px, a reduzida de 40 a 16 px, o avatar e a assinatura provisória. Depois do
  ajuste D-018 (% cerca de 25% menor), o % vira um ponto em 48 px; daí o limite de 64 px para a
  versão completa.
- **Premissas e limitações**: troca do favicon no tema escuro não verificada visualmente; tipografia
  da assinatura em aberto (Q16); ícone de app não definido; a interface ainda usa o nome antigo.
- **Próximo responsável**: dono do produto (Q16, tipografia); depois, o Agente 08 (assinatura e
  tokens) e o Agente 05 (aplicação na interface após o kit).
- **Assinatura (D-019)**: o "?" do nome passa a ser o símbolo. Estudo com Archivo, Inter Tight,
  Space Grotesk e Fraunces em `docs/brand/exploration/assinatura.html`, renderizado com o Edge em
  modo headless (`assinatura-previa.png`). Aberta: Q16 (fonte).
- **Grafia (D-020)**: nome corrigido para "AInda dá?" (A e I maiúsculos = "AI") nos documentos de
  referência e nos arquivos do símbolo. Estudo de assinatura refeito: nas fontes sem serifa o "I"
  se confunde com "l" ("Alnda"); Fraunces ou "AI" em vermelho resolvem. Aberta: Q16 (fonte e destaque).
- **Tipografia (D-021)**: Inter Tight 800, sem destaque no "AI"; regras no guia. Pendente: converter
  a assinatura em contorno (requer baixar a fonte e a biblioteca fontTools, com autorização).
- **Assinatura entregue**: 6 SVGs em contorno em `docs/brand/assets/assinatura/` (principal,
  reversa, mono, mono reversa, reduzida e reduzida reversa). Fonte Inter Tight e `OFL.txt` baixados
  com autorização do dono do produto (procedência e SHA-256 em `docs/brand/assets/fontes/PROVENIENCIA.md`);
  `fonttools` 4.67.0 instalado no `.venv`. Conferência: largura do texto em contorno 382,01 contra
  382,02 medidos no Edge com a mesma fonte. Prévia renderizada em `previa.png`.

## Agente 08 — ícone de app e delegação de frontend/UX (2026-10-26)

- **Decisões**: D-022 (dono do produto delega ao Agente 08 as decisões de marca, frontend e UX, com
  revisão posterior) e D-023 (ícone de app: símbolo reverso sobre tinta). Ícone em
  `docs/brand/assets/icone/` (SVG + PNG 512, 192 e 180, exportados com o Edge em modo headless).
- **Em andamento**: redesenho do frontend com a marca. Linha de base capturada em 1280 px. Os arquivos
  `apps/web/index.html`, `assets/styles.css` e `assets/app.js` foram alterados às 18:43 por outra
  sessão ("Instalação e testes do projeto", nova página "Rodadas"); mensagem de coordenação enviada.
  **Nenhuma alteração no frontend foi feita pelo Agente 08 ainda.**
- **Próximo passo**: após a resposta da outra sessão, aplicar tokens, cabeçalho com a assinatura,
  favicon e ajustes de UX; verificar em 1280 e 375 px.

## Iteração 4 (2026-10-26): origem móvel e revisão rodada a rodada (Agentes 02, 04, 05, gate do 06)

- **Origem móvel** (`strength_sd` escolhido nas 6 temporadas anteriores): avaliada no relatório
  (`rolling_origin_selection`) e **não adotada**: log loss de posição no teste 2,2205 contra 2,2144,
  cobertura 87,6% contra 86,9%. Detalhes em `docs/methodology/validation.md`. Produção inalterada.
- **Revisão rodada a rodada**: `simulation/round_review.py` (cortes por rodada, impacto por jogo,
  decomposição resultados/força, resíduo e ruído esperado); `prepare_simulation` e
  `build_round_review` em `pipeline.py`; tabela `round_reviews` e esquema `RoundReview` (Agente 04);
  CLI `review-rounds`; rota `GET /api/seasons/{season}/rounds`; espelho estático
  `apps/web/data/api/seasons/2026/rounds.json`; aba "Rodadas" na interface (Agente 05).
- **Diagnóstico do histórico anterior**: começava na rodada 6 e usava "último jogo da rodada" como
  data, o que, com jogos adiados (rodada 4 até 02/09, rodada 21 até 03/10), suprimia ou deslocava
  visões. O histórico de snapshots (`probability-history`) não foi alterado; a revisão por rodada é
  um artefato separado.
- **Evidência**: `pytest` → 135 passaram (20 novos nesta iteração); `ruff`, `ruff format --check` e
  `mypy` sem erros. `review-rounds --simulations 20000` gerou 32 visões (rodadas 0 a 31, a 31
  parcial). Interface verificada no navegador (rodadas 17 e 23), sem erros de console.
- **Limitações**: resíduo de atribuição acima do ruído no rebaixamento no início da temporada
  (interação entre jogos); o JSON tem ~1,1 MB; a execução com 20.000 simulações levou 21 min (com outro processo concorrente).
- **Próximo responsável**: 06 revisar a decomposição; 05/08 aplicar a marca à aba "Rodadas"
  (coordenado com a sessão do Agente 08); 04 avaliar enxugar o JSON (impactos abaixo do ruído).
- **Interface com a marca (D-024)**: `apps/web/index.html` (título, meta, favicon, ícones, manifest,
  assinatura no cabeçalho, rodapé), `assets/styles.css` (reescrito com tokens claros/escuros, mesmos
  nomes de classe) e textos de `assets/app.js` (início, tabela, jogos, metodologia, aviso de jogos
  sem placar recolhível). Arquivos novos: `manifest.webmanifest`, `assets/fonts/` (Inter Tight WOFF
  + OFL), `assets/brand/` (assinaturas, favicon, ícones). Lógica de dados e aba "Rodadas" intactas.
- **Evidência**: capturas em 1280 px (Edge headless) das 5 rotas principais; no navegador do app em
  375 px, as 6 rotas sem rolagem horizontal (`scrollWidth = 375`), fonte carregada, tema escuro
  conferido; console só com os 404 esperados de `/api/*` no servidor estático. `pytest`: 135 passaram.
  Servido pela API (TestClient do FastAPI 0.162): `/`, `manifest.webmanifest`, fonte, assinatura,
  favicon e `/api/seasons/2026/predictions` respondem 200.
- **Próximo responsável**: dono do produto revisa o visual (D-022); Agente 06 confere contraste.

## Iteração 5 (2026-10-26): avaliação por rodada, por time e comparativo (Agentes 02, 05)

- **O que mudou**: a aba "Rodada a rodada" saiu de `app.js` para `apps/web/assets/rounds.js` e
  `rounds.css` (combinado com o Agente 08; `app.js` só delega a rota e `index.html` inclui os dois
  arquivos). Três visões: por rodada (agora com a tabela real da data e a "Avaliação de todas as
  rodadas", com intensidade calma/normal/agitada pelos quartis do movimento), por time (gráficos de
  chances e posição, momentos que mais mudaram a temporada, tabela rodada a rodada com os jogos do
  time) e comparativo (até 3 times, 6 métricas, tabela de valores e a tabela de todos os times em
  qualquer rodada). `team_metrics` passou a gravar a tabela real (posição, pontos, jogos, saldo) em
  cada visão; revisão regenerada com 20.000 simulações.
- **Escudos**: sessão separada "Escudos dos clubes da Série A 2026" busca os escudos com licença
  registrada em `apps/web/assets/crests/manifest.json`; a interface já os exibe quando o manifest
  existe e funciona sem ele.
- **Evidência**: `pytest` → 136 passaram; ruff e mypy sem erros. Paleta de séries validada com o
  validador de paleta do skill de visualização (vermelho e âmbar juntos falham para deuteranopia,
  ΔE 1,4, por isso o limite de 3 séries). Navegador: as três visões em 1024 px e em 375 px no tema
  escuro, sem rolagem horizontal e sem erros de console.
- **Próximo responsável**: Agente 08 revisar o visual da aba; integrar os escudos quando a sessão
  de escudos entregar o manifest (nenhuma mudança de código necessária).

## Agente 08 — seletor corrigido, interface mais calma e novo papel (2026-10-26)

- **Seletor de cenários (D-025)**: as escolhas parciais eram apagadas a cada redesenho, então o
  seletor não funcionava. Agora as escolhas ficam guardadas, a faixa estreita (32 → 16 → 4 → 2 → 1
  cenário no teste), cada seletor só oferece combinações possíveis, o foco volta ao seletor e há
  "Limpar escolhas". Evidência: teste por JavaScript no navegador do app, rota `#/classificacao`.
- **Menos "cara de IA" (D-025)**: serifa no texto corrido, fim dos rótulos em maiúsculas espaçadas
  (`styles.css` e `.intensity` em `rounds.css`, com aval da sessão da aba de rodadas), pesos
  menores. Evidência: capturas em 1280 px; 7 rotas em 375 px sem rolagem horizontal; console sem
  erros além dos 404 esperados de `/api/*` no servidor estático.
- **Novo papel (D-026)**: `agents/08-brand-storytelling-ux.md` (substitui `08-brand-manager.md`,
  com anexo da Fase A), `agents/08A-insights-intelligence.md`, subagentes em `.claude/agents/` e
  `infrastructure/claude-agents/`; `docs/storytelling/` (estratégia, catálogo com 18 regras,
  validação, guia de conteúdo, contrato `contracts/insight.schema.json` e critérios
  `contracts/insight-criteria.toml`); `docs/ux/` (princípios, jornadas, engajamento); fixture
  `tests/fixtures/insights/insight_batch.synthetic.json`. `AGENTS.md`, README, roadmap e contratos
  02, 04, 05 e 06 atualizados.
- **Verificação**: schema e TOML carregam sem erro; a fixture tem aritmética conferida (Δ 12 p.p.,
  limiar de ruído 1,84 p.p. com z = 3, pontuação 0,84). **Não validada formalmente contra o
  schema**: `jsonschema` não está instalado (instalar exige autorização).
- **Pendências**: módulo `src/brasileirao/insights/` (08A) e testes (06); armazenamento e endpoints
  editoriais (04); dados pedidos ao 02 (pontos esperados pela força; simulação condicional por
  jogo). Nenhum insight publicado.

## Subagente 08A implementado: 4 regras e fluxo editorial (2026-10-26)

- **O que mudou**: módulo `src/brasileirao/insights/` (contratos, critérios, regras, portões,
  gerador, registro editorial); `INSIGHT_RULES_VERSION` e caminhos `editorial`/`insight_criteria`
  em `config.py`; comandos `insights-generate`, `insights-list`, `insights-review` e
  `insights-publish` em `cli.py` (arquivo do Agente 00); rota `GET /api/seasons/{s}/insights` em
  `apps/api/main.py` (arquivo do Agente 04); `rule_id` acrescentado ao `published_insight` do
  contrato; `tests/unit/test_insights.py` (21 testes, dados sintéticos).
- **Evidência**: `ruff check` e `ruff format --check` sem apontamentos; `mypy --strict` sem erros
  em 42 arquivos; `pytest`: 157 passaram. Execução real (lote `2026-s27-rules-2026.10.1-743786ab`):
  2 candidatos, nenhum reprovado nos portões; números conferidos direto nos arquivos de dados
  (valores por clube no registro local `data/editorial/status_numeros_reais.md`, decisão B1). Revisados e aprovados pelo Agente 08, publicados e servidos pela API (200, 2 itens).
- **Premissas e limitações**: o snapshot anterior (13/10) tem 2.000 simulações e o atual 10.000; o
  teste de ruído considera os dois. A decomposição resultados × força só é citada quando a revisão
  por rodada cobre o mesmo intervalo (não foi o caso). O armazenamento editorial é em arquivos
  JSON, não no SQLite. O título e o texto no terminal do Windows aparecem com acentos trocados
  (codificação do console; os arquivos são UTF-8).
- **Próximo responsável**: **05/08** exibir os insights publicados na home e na aba de rodadas;
  **04** avaliar mover o registro editorial para o SQLite e incluir `insights.json` no
  `export-web`; **06** auditar as regras; **02** dados pedidos no catálogo.

## Escudos dos 20 clubes da Série A 2026 (Agente 01, 2026-10-26)

- **O que mudou**: escudos novos em `apps/web/assets/crests/` (16 SVG e 4 PNG, um por `club_id` da
  temporada 2026 de `data/gold/matches_model.csv`) e `manifest.json` no formato combinado (`file`,
  `source_url`, `file_page_url`, `author`, `license`, `license_status`, `retrieved_at`, `sha256`).
  Nova linha "Escudos de clubes" em `docs/data-sources/catalog.md`. Nenhum arquivo de interface foi
  editado.
- **Fontes**: 17 escudos do Wikimedia Commons sob PD-textlogo, com aviso Trademarked (Mirassol e São
  Paulo também PD-shape). Os arquivos foram escolhidos pela imagem principal da página do clube na
  pt.wikipedia. Bragantino, Corinthians e Vasco não têm escudo atual livre no Commons; os arquivos
  vieram da pt.wikipedia, onde estão como "conteúdo restrito" (© dos clubes). A lista de URLs foi
  aprovada pelo usuário antes do download. Arquivos descartados: o "Official Logo … Corinthians …
  crest 2026.png" do Commons, que diz ser "obra própria" sob CC BY-SA mas reproduz o escudo oficial,
  e os arquivos de Vasco no Commons, que são bandeiras de fantasia ou escudos históricos.
- **Evidência**: o SHA-1 de cada download foi conferido com o da API da Wikimedia, e o SHA-256 do
  manifest foi recalculado sobre os arquivos entregues (20/20 iguais; 20 clubes, 20 arquivos, nenhum
  extra). Cada SVG foi analisado como XML, sem script, eventos, `foreignObject` ou `href` externo. O
  do Fluminense tem só o DOCTYPE público padrão do SVG 1.0, sem entidades. Cada PNG tem canal alfa,
  cantos transparentes e pelo menos 323 px no menor lado. Os 20 renderizam em `<img>` a 64 px
  servidos por `http://127.0.0.1:8001/assets/crests/`.
- **Premissas e limitações**: `botafogo.svg` e `chapecoense.svg` receberam um atributo `viewBox`
  (sem mudança no desenho) para escalar dentro de `<img>`. O manifest guarda `source_sha256` e
  `modification` nesses dois. PD-textlogo é uma avaliação dos editores do Commons, não do clube.
  Domínio público de direito autoral não autoriza uso como marca: os escudos só podem identificar o
  clube como dado (BRAND_GUIDELINES, princípio 4). Os escudos atuais podem mudar (estrelas, redesenho);
  a coleta vale para 2026-10-26.
- **Pendências de licença**: `bragantino`, `corinthians` e `vasco` estão como
  `nao_livre_uso_local`. Antes de qualquer deploy público é preciso obter autorização dos clubes,
  avaliar juridicamente o uso nominativo ou trocar por um marcador neutro (sigla). Revisão dos
  Agentes 00 e 06 obrigatória.
- **Próximo responsável**: a sessão da aba "Rodadas" (05) lê o manifest e exibe os escudos; **08**
  define tamanho e tratamento visual; **06** confere o manifest; **00/07** decidem como tratar os
  três não livres num deploy público (por exemplo, filtrar `license_status != "livre"` no export).

## Escudos: status de licença alterado por decisão do dono do produto (2026-10-26)

- **O que mudou**: em `apps/web/assets/crests/manifest.json`, `bragantino`, `corinthians` e
  `vasco` passaram de `nao_livre_uso_local` para `livre` por decisão explícita do dono do produto.
  Cada um ganhou um campo `license_status_override` com quem decidiu, a data e o status anterior.
- **Limitação**: a decisão não muda a licença real. Os três escudos continuam © dos clubes e sem
  licença livre (o campo `license` não foi alterado). Antes de um deploy público, os Agentes 00 e 06
  devem considerar `license_status_override` e não só `license_status`.

## Escudos: procedência fora do frontend (2026-10-26)

- **O que mudou**: a pedido do dono do produto, a procedência completa dos escudos (fonte, autor,
  licença, `license_status`, `license_status_override`, SHA-256) saiu de
  `apps/web/assets/crests/manifest.json` e foi para `data/reference/crests_provenance.json`, fora da
  pasta servida pelo site. O manifest da web ficou só com `{"<club_id>": {"file": "..."}}`, que é
  o único campo lido por `rounds.js`.
- **Próximo responsável**: **06/00** fazem auditoria e revisão de licença pelo arquivo em
  `data/reference/`. **07** não precisa empacotar esse arquivo no site.

## Insights publicados na interface (2026-10-26)

- **O que mudou**: `apps/web/assets/app.js` (carrega `/insights`; manchete e destaques na home;
  bloco "Destaques desta rodada" via `highlights(view)`), `assets/styles.css` (`.highlights`,
  `.highlight`, `.highlight-links`) e uma linha em `assets/rounds.js` (gancho opcional
  `helpers.highlights`, combinado com a sessão dona da aba).
- **Evidência**: capturas em 1280 px (Edge headless) da home e da aba; no navegador do app, em 375 px
  e tema escuro: home com manchete e 1 destaque; aba com 2 destaques só na rodada 31; 0 na rodada 30
  e em "Por time"; o bloco continua depois de trocar a métrica; sem rolagem horizontal; console sem
  erros além dos 404 esperados de `/api/*` no servidor estático.
- **Premissas**: só aparecem insights do snapshot exibido; sem manchete aprovada, a home volta ao
  layout anterior. O snapshot citado (nº 27, 18/10) segue o mais recente depois da regeneração da
  revisão por rodada, e os números do jogo citado não mudaram.
- **Próximo responsável**: **04** incluir `insights.json` no `export-web`; **08A/08** mais regras.

## Atualização de dados (2026-10-26, noite): rodada 32 (Agentes 01, 02, 04)

- **O que mudou**: `brasileirao.cli ingest --fetch` trouxe o commit `838614d` do brasileirao-dataset
  (atualização automática de 26/10 18:45 -04). Entraram 10 resultados: 1 jogo atrasado da
  rodada 31 e 9 jogos da rodada 32. Um deles era placar parcial, corrigido depois (ver "Conferência
  com o ge.globo"); placares no registro local `data/editorial/status_numeros_reais.md`. Total de 2026:
  318 jogos com placar (antes, 308). Restam 2 jogos com data passada sem placar na fonte:
  Chapecoense × Vasco (30/07) e Flamengo × Atlético-MG (26/10, ainda não registrado), ambos
  simulados. `validate`: sem erros.
- **Snapshot**: id 28, data de referência 2026-10-26, 10.000 simulações, semente 2026, mesmo modelo
  (`poisson-elo-ad-0.1.0`). O líder da tabela não era o favorito ao título, porque o segundo tinha
  um jogo a menos. Pontos, probabilidades e variações por clube no registro local
  `data/editorial/status_numeros_reais.md` (decisão B1). O snapshot 28 usou um placar parcial errado
  e foi substituído pelo 29.
- **Revisão rodada a rodada**: regenerada com os dados novos (20.000 simulações por visão).
- **Escudos**: 20 de 20 clubes em `apps/web/assets/crests/` (sessão "Escudos dos clubes da Série A
  2026"; procedência em `data/reference/crests_provenance.json`), exibidos na aba Rodadas.
- **Pendente**: novo lote de insights editoriais para o snapshot 28 (fluxo 08A/08; os insights
  publicados eram do snapshot de 18/10 e deixam de aparecer).

## Proposta de deploy gratuito (Agente 07, 2026-10-26) — pendente

- **O que mudou**: só documentação. Nova seção "Proposta: deploy gratuito" em
  `docs/architecture/deploy.md` (status: proposta, pendente de aprovação 00/06 e do dono do
  produto). Nenhum workflow, código, conta ou publicação.
- **Recomendação**: site estático (`apps/web` + export JSON) gerado por GitHub Actions agendado.
  GitHub Pages se o repositório for público; Cloudflare Pages se for privado. API em free tier
  (Render, Cloud Run, Fly.io, Koyeb, HF Spaces) descartada por hibernação, cold start, SQLite
  efêmero e, em alguns casos, cartão obrigatório, sem ganho para a interface.
- **Evidência**: `git status` → "not a git repository". `fetchJson` (`apps/web/assets/app.js`) cai em
  `data/api/*.json` quando `/api` não responde JSON. As 5 rotas usadas existem no export. `apps/web`:
  42 arquivos, 2,34 MB; export 1,58 MB (`rounds.json` 1,18 MB, 169 KB com gzip -9);
  `snapshots.sqlite` 11 MB; `data/raw` 106 MB. Arquivos lidos: `agents/07-deploy.md`,
  `docs/architecture/deploy.md`, `docs/data-sources/catalog.md`, ADR-0002, ADR-0005, os dois
  workflows, `Dockerfile`, `docker-compose.yml`, `.gitignore`, `apps/api/main.py`, `index.html`,
  `export_static_api` (`pipeline.py`) e `cli.py`.
- **Premissas e limitações**: limites dos provedores vêm de conhecimento prévio, sem consulta às
  páginas oficiais; ficaram marcados "a verificar". O tempo de `review-rounds` no runner não foi
  medido (localmente usou 20.000 simulações por visão).
- **Lacunas encontradas**: o workflow agendado não roda `review-rounds`; o SQLite (estado do
  histórico) não persiste entre execuções do Actions; `backtest_report.json` não é gerado no
  workflow; o `.gitignore` deixaria `data/silver/`, `data/gold/matches_model.csv` e o SQLite
  versionados; o rodapé diz "pesquisa local".
- **Bloqueios**: licença dos dados de 2024+ (ADR-0002); 3 escudos não livres e marcas registradas;
  gate 00/06; diretório sem git.
- **Decisões pendentes do dono do produto**: repositório público ou privado (define Pages ou
  Cloudflare); aceitar subdomínio gratuito (D-013); frequência do agendamento.
- **Próximo responsável**: **00/06** revisam a proposta e decidem o que pode ser versionado e
  publicado. **01** resolve a licença de 2024+. **08** revisa o texto do rodapé. **04/05** avaliam o
  modo estático explícito. **07** implementa o workflow só depois dessas aprovações.

## Símbolo compacto com % no cabeçalho e correção do 08A (2026-10-26)

- **O que mudou (D-027)**: `ainda-da-simbolo-compacto(-reverso).svg` e
  `ainda-da-assinatura-compacta(-reversa).svg` em `docs/brand/assets/` e cópias em
  `apps/web/assets/brand/`; cabeçalho de `apps/web/index.html` usa a compacta (36 px; 32 px no
  celular). Guia atualizado com as faixas de tamanho.
- **Evidência**: comparação renderizada (Edge headless) de reduzida, compacta e completa em 30 e
  40 px com densidade 1 e 2: o % da compacta é legível em 40 px (densidade 1) e em 30 px
  (densidade 2). No navegador do app, em 375 px: logo de 32 px, densidade 2, sem rolagem horizontal.
- **08A**: `MATCH_MOVED_MOST` agora exige revisão por rodada com a mesma data do snapshot. Antes,
  com um snapshot novo e a revisão ainda antiga, a regra republicaria o jogo da rodada anterior.
  Novo teste; `pytest`: 158 passaram; ruff e mypy sem apontamentos.
- **Dados novos (sessão "Instalação e testes")**: snapshot 28 (26/10). Os insights de 18/10 saíram
  da home e da aba automaticamente. Novo lote editorial: pendente até a revisão por rodada ser
  regenerada com os dados de 26/10.

## Revisão visual da aba Rodada a rodada com escudos (Agente 08, 2026-10-26)

- **Parecer**: aprovada com ajustes. Escudos como dado (16–20 px em listas e tabelas, 48 px no título
  do time, sem moldura), 20/20 carregando, sem rolagem horizontal em 375 px nas três visões, tema
  escuro conferido.
- **Corrigido pelo 08**: `select` com largura total restrito a `.scenario-panel` (o seletor de
  rodada ficava desalinhado por causa da regra global); `.compare-picker` em rounds.css sem caixas,
  com sublinhado no selecionado.
- **Pedido à sessão dona da aba (rounds.js)**: rebaixamento em --danger na visão do time; métrica
  padrão pela disputa relevante do clube e limiar de ruído nos "momentos"; esconder clubes sem
  chance na tabela da rodada; trocar "@" por "fora".
- **Ainda não feito**: novo lote editorial para 26/10, que depende da regeneração da revisão por
  rodada.

## Revisão do Agente 00: deploy gratuito no GitHub Pages (2026-10-26) — ADR-0007 proposto

- **Decisão do dono do produto (chat, 2026-10-26)**: repositório **público** e deploy no **GitHub
  Pages** (site estático gerado por Actions agendado, sem API no ar). Ainda não confirmados: o
  subdomínio `<usuario>.github.io/<repo>` (D-013) e a frequência do agendamento.
- **Parecer do 00 sobre a proposta do 07**: **aprovada com condições**. A arquitetura estática
  (opção A1) e a preparação com o deploy desligado estão liberadas. **A publicação pública continua
  bloqueada** (ADR-0002) até C1–C6 do ADR-0007 e os pareceres finais do 00 e do 06.
- **O que mudou**: novo `docs/decisions/ADR-0007-deploy-estatico-github-pages.md` (status
  "proposto"), com a tabela do que pode ser versionado no repositório público, a persistência do
  SQLite (asset de release `snapshots-db` + artefato + cópia local), métricas, `review-rounds`,
  insights, gate, alternativas descartadas e condições C1–C6. Riscos R10–R12 em
  `docs/project/risks.md`. Linha da fase 7 em `docs/roadmap.md`. Nenhum código, workflow,
  `.gitignore` ou arquivo de outro agente foi alterado; nenhum repositório git foi criado.
- **Ajustes do 00 à proposta do 07**:
  1. Também **não** versionar `apps/web/data/` (o export tem placares e probabilidades),
     `data/gold/quality_report.json`, `data/editorial/` (até C1) e os 3 escudos não livres. O 07
     propunha versionar `data/editorial/` e não citava o export nem os escudos.
  2. O asset de release do SQLite é público num repositório público: só pode existir depois de C1.
  3. A licença de 2003–2023 também precisa ser registrada (o repositório de origem não tem LICENSE).
  4. O repositório no GitHub nasce **privado** e só fica público depois da auditoria de
     `git ls-files` pelo 06 (C4), porque o histórico não pode ser limpo com segurança depois do push.
  5. Gate com consistência de datas e `model_version` entre `predictions`, `rounds` e `metrics`, e
     sem escudos não livres no artefato.
- **Evidência**:
  - `pytest` com `BRASILEIRAO_ROOT` apontando para uma cópia com só `data/reference/`,
    `data/gold/model_config.json`, `data/gold/backtest_report.json` e
    `docs/storytelling/contracts/` (simula o checkout público): **158 passaram**. Com a raiz vazia,
    houve 23 erros e 1 falha, todos por `FileNotFoundError` em `data/reference/clubs.csv` e nos
    contratos do 08A. Isso confirma que esses arquivos precisam ser versionados.
  - `data/gold/backtest_report.json`: chaves de nível superior só com métricas agregadas,
    calibração, parâmetros e registros de ajuste; a busca por `match_id` e por campos de clube
    não encontrou nada.
  - Tamanhos: `data/raw` 106 MB, `data/snapshots` 11 MB, `data/silver` 1,5 MB, `apps/web/data`
    1,6 MB (6 JSON). O `.gitignore` atual só exclui `data/raw/_sources/` e os JSON brutos.
  - Textos de licença a revisar: `apps/web/index.html:44` (rodapé) e `apps/web/assets/app.js:421`
    ("Uso restrito a pesquisa local").
  - Nenhum segredo encontrado fora de `.venv`/`data` (`.env.example` tem só o nome da variável do
    token). `git` 2.56 disponível; `gh` não está instalado.
- **Premissas e limitações**: os limites do GitHub (Pages, artefatos, cache, desativação após 60
  dias) não foram consultados nas páginas oficiais e seguem "a verificar". O tempo de
  `review-rounds` no runner não foi medido. O Agente 06 revisa em paralelo e seu parecer ainda não
  está registrado aqui.
- **Ordem das entregas e responsáveis**:
  1. **06**: parecer sobre o ADR-0007 (tabela de versionamento, gate e C1–C6).
  2. **07**: `.gitignore` conforme a tabela do ADR-0007; `git init` local; primeiro commit **sem**
     os caminhos excluídos; repositório GitHub **privado**. Atualizar `docs/architecture/deploy.md`
     com os ajustes do 00.
  3. **06**: auditoria de `git ls-files` contra a tabela (C4).
  4. **07**: workflow `publish-site.yml` com `workflow_dispatch`, `schedule` comentado e o job de
     deploy desligado; restauração e checagem do SQLite; `review-rounds`; gate. Uma execução que
     só gera o artefato e mede os tempos (C5). Sem release `snapshots-db` antes de C1.
  5. **01**: C1. Token da football-data.org, termos verificados, adaptador validado contra a API
     real, ratings e treino de 2024+ sem dados do Sofascore, licença de 2003–2023 no catálogo,
     conferência com a CBF. **02** recalcula o snapshot e **06** revalida o backtest com a nova fonte.
  6. **08**: C2 (rodapé e parágrafo de fonte com a atribuição exigida) e C6 (busca no INPI). **05**
     implementa os textos.
  7. **01/05**: C3. Retirar os 3 escudos não livres do repositório e do build e usar marcador com a
     sigla. **04/05** (recomendado): modo estático explícito em `fetchJson`.
  8. **00 + 06**: parecer final. Só então o ADR-0007 passa a "aceito", o repositório fica público,
     o deploy e o `schedule` são ligados e a release `snapshots-db` é criada.
- **Decisões pendentes do dono do produto**: confirmar o subdomínio gratuito e o nome do
  repositório/usuário (definem a URL); frequência do agendamento; aceitar o marcador com sigla para
  Bragantino, Corinthians e Vasco ou pedir autorização aos clubes; se aceita publicar antes do kit
  de marca M4 e da busca no INPI; se quer uma página só com marca e metodologia, sem dados, antes
  de C1 (não recomendado).

## Parecer do Agente 06: deploy gratuito no GitHub Pages (2026-10-26)

Registrado pelo orquestrador a partir do relatório do 06, que revisou sem editar arquivos.

- **Parecer**: arquitetura estática no GitHub Pages **aprovada com condições**; publicação pública
  **reprovada no estado atual**.
- **Evidência**:
  - `pytest -q`: 158 passed, 1 warning (depreciação httpx/TestClient).
  - Fallback estático de `fetchJson` e subcaminho `/web/` servidos via `http.server`: todos os
    assets e os 5 JSON retornaram 200, e `/api/...` deu 404, o que aciona o fallback.
  - Invariantes conferidas à mão no export atual, todas OK:
    - 20 clubes; 380 jogos, sendo 318 `finished` e 62 `scheduled`.
    - Soma de P(título) = 1, de P(rebaixamento) = 4 e de top-4 = 4. Linhas e colunas de posição
      somam 1. 1X2 = 1.
    - Placares batem com o bruto e o silver (0 divergências). Jogos sem placar seguem `scheduled`.
    - Libertadores = 9 e Sul-Americana = 6 nos 32 cenários.
  - A simulação do `.gitignore` atual versionaria 273 arquivos, entre eles cerca de 13,5 MB em
    `data/`, o export `apps/web/data/api/` e os 20 escudos. Nenhum segredo.
  - Tamanhos: `apps/web` tem 44 arquivos e 2,37 MB; o export tem 1,58 MB.
- **Bloqueantes**:
  - **B1, licença**: 2024+ é Sofascore, `research_only_unverified`, com `allowed_uses` só local.
  - **B2, `.gitignore` antes do primeiro commit**: incluir `apps/web/data/api/` e
    `quality_report.json`; reavaliar `data/editorial/`.
  - **B3, escudos**: Bragantino, Corinthians e Vasco não são livres; os outros 17 são marcas.
  - **B4, gate do workflow**: invariantes do export; integridade de placar contra o bruto e
    `reference_date`; proveniência e `is_synthetic`; coerência de versões entre
    `predictions`/`rounds`/insights; seed e versões em `probability-history`; lista permitida de
    `license_status`; smoke test em subcaminho. O SQLite não fica em artefato nem em release
    públicos antes de B1.
- **Não bloqueantes**:
  - **C1**: modo estático explícito (`/api` absoluto aponta para a raiz de `*.github.io`).
  - **C2**: textos do rodapé e da metodologia.
  - **C3**: `review-rounds` e métricas na mesma versão de dados.
  - **C4**: fixar a versão da fonte por execução.
  - **C5**: conferir nas páginas oficiais os limites marcados "a verificar".
  - **C6**: Docker sem execução.
- **Convergência com o ADR-0007**: as exclusões, o repositório privado até a auditoria e a release
  `snapshots-db` só depois de C1 (ADR) / B1 (06) são as mesmas nos dois pareceres. A lista B4 do
  06 é mais detalhada que o gate do ADR e deve ser incorporada pelo 07 no `publish-site.yml`.
- **Próximo responsável**: 07, para o `.gitignore`, o `git init` e o primeiro commit privado, e
  depois o 06, para auditar `git ls-files`.
- **Ajustes da aba conferidos (08)**: cores fixas na visão do time; métrica inicial pela disputa em
  aberto (Inter: Rebaixamento; Flamengo: Título) e limiar de 2 erros-padrão nos "momentos"; tabela
  da rodada com 2 linhas mais o resumo dos outros 18; "(fora)" no lugar de "@". Aprovados. O 404
  de `/api/seasons/{s}/insights` em 127.0.0.1:8001 vinha de um processo uvicorn iniciado antes da
  rota existir; a rota responde 200 no código atual.

## Agente 07: `.gitignore` do ADR-0007, `git init` e primeiro commit local (2026-10-26)

A pedido do dono do produto (chat). Repositório **só local**: sem remote, sem push, sem
repositório no GitHub.

- **O que mudou**:
  - `.gitignore` reescrito pela tabela do ADR-0007 (item 3) e pelo parecer do 06 (B2, B3). Fora do
    git: `data/raw/` inteiro (inclusive manifestos), `data/silver/`, `data/gold/*` com exceção de
    `model_config.json` e `backtest_report.json` (sai `matches_model.csv` e `quality_report.json`),
    `data/snapshots/` e `*.sqlite`/`*.sqlite3`/`*.db`, `data/editorial/` (até C1),
    `apps/web/data/` (export), os 3 escudos não livres (`apps/web/assets/crests/bragantino.png`,
    `corinthians.png`, `vasco.svg`), `.venv/`, caches, `.env`/`.env.*` (exceto `.env.example`),
    `*.pem`, `*.key`, `.claude/settings.local.json`, `*.log`.
  - Novo `.gitattributes` (`* text=auto`; imagens, fontes e SQLite como binários).
  - `git init -b main` e primeiro commit local. Identidade: a configuração global já existente
    (`user.email` vitorpereira3115@gmail.com); nada foi alterado no git config.
  - `docs/architecture/deploy.md`: status da proposta, ajustes do 00 (exclusões, release
    `snapshots-db` só depois de C1, repositório nasce privado), gate com a lista B4 do 06 e nova
    seção "Repositório git local".
- **Evidência** (antes do commit):
  - `git check-ignore -v` confirmou a regra para cada caminho excluído (ver `.gitignore`); as
    negações `!data/gold/model_config.json` e `!data/gold/backtest_report.json` os mantêm.
  - Itens versionados: 252 arquivos, ~2,7 MB; maior arquivo `docs/brand/assets/fontes/InterTight[wght].ttf`
    (582 KB, OFL). Nenhum arquivo acima de 1 MB.
  - Busca de segredos (padrões de chave/token/senha atribuídos, `ghp_`, `github_pat_`, `sk-`,
    `AKIA`, chaves privadas) nos arquivos versionados: nada. Ocorrências de "token" são nomes de
    variável (`FOOTBALL_DATA_ORG_TOKEN=` vazio em `.env.example`, `api_token` em `sources.py`) e
    tokens numéricos do 08A.
  - Primeiro commit `682e1fb` (252 arquivos, 2.698.659 bytes). `git clone` local num diretório
    temporário, só com os arquivos versionados (`data/` contém apenas `reference/` e
    `gold/{model_config,backtest_report}.json`; 17 escudos + `manifest.json`), com
    `BRASILEIRAO_ROOT` e `PYTHONPATH` apontando para o clone (conferido que `brasileirao.config` e
    `apps.api.main` foram importados do clone): `pytest -q` **158 passed, 1 warning** (depreciação
    httpx/TestClient).
- **Premissas e limitações**:
  - Os 3 escudos não livres **continuam no disco local** e em
    `apps/web/assets/crests/manifest.json` (versionado). Num checkout limpo, `rounds.js` monta
    `<img>` para arquivos que não existem (404, imagem quebrada). Os 17 outros escudos estão
    versionados, condicionados a C3.
  - `crests_provenance.json` marca os 3 como `license_status: "livre"` por override do dono do
    produto; o campo `license` diz "Não livre". O `.gitignore` segue o ADR-0007, não o override.
  - O texto do repositório (docs, status) cita números agregados derivados da fonte restrita
    (ex.: contagens, métricas de backtest). A auditoria C4 do 06 deve conferir isso também.
- **Próximo responsável**:
  - **06**: auditoria de `git ls-files` contra a tabela do ADR-0007 (C4), antes de qualquer remote.
  - **05** (C3): marcador com a sigla para Bragantino, Corinthians e Vasco e retirada das 3 entradas
    do `manifest.json` (ou `file: null`) para o build público.
  - **07**: depois do C4, repositório GitHub **privado** e `publish-site.yml` com deploy desligado (C5).

## Auditoria C4 do Agente 06: repositório git local (2026-10-27)

Registrado pelo orquestrador a partir do relatório do 06, que auditou sem editar arquivos.

- **Parecer**:
  - Push de `main` para um repositório GitHub **privado**: **aprovado**.
  - Tornar o repositório **público**: **reprovado por enquanto**.
- **Evidência**:
  - Commits 682e1fb e 3f935bf; 252 arquivos; um único ref.
  - `git rev-list --objects --all` não traz nenhum caminho proibido pelo ADR-0007.
  - A busca por segredos em todo o histórico não achou nada.
  - `backtest_report.json` só tem agregados. As fixtures são sintéticas e marcadas como tal.
  - pytest num clone limpo: 158 passed.
- **Bloqueios para tornar público**:
  - **B1, números da fonte restrita em docs versionados** (decisão do 00):
    - Resultados por jogo e probabilidades de snapshots aparecem em:
      - `docs/project/status.md`, linhas 25–26, 295 e 377–385;
      - `docs/methodology/model.md:80`;
      - `docs/storytelling/INSIGHTS_VALIDATION.md:63-64`;
      - `docs/brand/BRAND_EXPLORATION.md`;
      - `docs/brand/exploration/board.html:71`;
      - `data/reference/known_exceptions.csv:2`.
    - Opções: retirar e reescrever o histórico (barato antes do push) ou fazer adendo ao ADR-0007.
    - `status.md:378` registrava o placar parcial de um jogo da rodada 32, não o final, segundo
      `manual_corrections.csv`. Corrigido no registro local pelo 00 (ver "Decisão B1" abaixo).
  - **B2, escudos (C3)**:
    - O `manifest.json` ainda lista os 3 escudos excluídos. O 05 precisa implementar o marcador
      com a sigla.
    - Em `crests_provenance.json`, o campo `license_status` desses 3 escudos diz "livre", contra
      a licença real. O 01 corrige e registra a decisão do dono num campo à parte.
    - A atribuição dos escudos ainda não aparece na interface.
  - **B3, workflow**: `update-predictions.yml` publica o SQLite e o export como artifact. Não deve
    ser disparado antes de C1. O gate do C5 ainda não existe.
- **Observações**:
  - Não há LICENSE do projeto na raiz; a escolha é do dono do produto.
  - Há trabalho não versionado na árvore: `cli.py` e `ingest.py` alterados;
    `manual_corrections.csv` e `corrections.py` novos. O CSV tem `match_id` e placares da fonte e
    precisa passar pelo critério do B1 antes de ser commitado.
- **Próximo responsável**:
  - 00: decidir o B1.
  - 07: push privado de `main`, depois da decisão do B1.
  - 01: corrigir os escudos e o placar.
  - 05: implementar o marcador.

## Conferência com o ge.globo e correções manuais (2026-10-27, Agente 01)

- **Achado**: tabela e placares conferidos com o ge.globo. Rodadas 31 e 32 e a tabela acumulada dos
  20 clubes batiam, exceto dois jogos de 26/10: um jogo estava com o placar parcial na fonte (o gol
  saiu nos acréscimos) e outro não tinha placar; placares no registro local. Causa: a atualização
  da fonte de 26/10 (commit `838614d`, 18:45 -04 = 19:45 em Brasília) capturou o jogo das 19:30 em
  andamento e o gravou como encerrado.
- **O que mudou**: novo `src/brasileirao/data_pipeline/corrections.py` (`ManualCorrection`,
  `apply_corrections`, `load_corrections`); `write_silver` aplica as correções e registra no
  `changes.jsonl` (com `origin`, `evidence_url` e `checked_at`); a CLI `ingest` lê
  `data/reference/manual_corrections.csv`. Arquivo criado com as 2 correções e as URLs das páginas
  dos jogos no ge.globo. Política no catálogo de fontes (item 5).
- **Evidência**: `pytest` → 172 passaram (14 novos em `test_corrections.py`); ruff e mypy sem
  erros. Reingestão do mesmo commit: 2 correções aplicadas e 4 linhas de mudança no `changes.jsonl`.
  `validate` sem erros. Snapshot 29 (2026-10-26, 319 jogos, 10.000 simulações, semente 2026): tabela
  idêntica à do ge.globo nas 20 linhas, na mesma ordem. Probabilidades e variações por clube
  em relação ao snapshot 28 (errado) no registro local `data/editorial/status_numeros_reais.md`. O snapshot
  28 continua no banco, mas não é exibido (o 29 é o mais recente para a mesma data).
- **Revisão rodada a rodada**: regenerada sobre o snapshot corrigido (33 visões, rodadas 0 a 32, 20.000 simulações). Regra de "parcial" corrigida em `round_cutoffs`: a última visão só é parcial se ainda faltar jogo da própria rodada (a 32, completa, aparecia como parcial). `pytest`: 173 passaram.
- **Próximo responsável**: 08/08A rodar o lote editorial de 26/10 sobre o snapshot 29; 01 remover
  as correções quando a fonte passar a concordar (a ingestão as reporta como redundantes).

## Decisão B1 do Agente 00: números reais fora do git e histórico reescrito (2026-10-27)

- **Decisão do dono do produto** (2026-10-27, no chat), executada pelo 00:
  - retirar dos docs versionados os placares e as probabilidades reais derivados da fonte restrita;
  - trocá-los por exemplos marcados como ilustrativos ("Clube A", "Clube B");
  - corrigir o registro de Coritiba x Grêmio (era captura parcial da fonte);
  - reescrever o histórico git local antes de qualquer push. Não há remote.
- **Registro local dos números reais**: `data/editorial/status_numeros_reais.md`, ignorado pelo
  `.gitignore` (`data/editorial/`). Tem os trechos originais, literais, com caminho e linha, e o
  placar de Coritiba x Grêmio já corrigido conforme `data/reference/manual_corrections.csv`.
- **O que mudou** (os números saíram; o sentido técnico ficou):
  - `docs/project/status.md`: "Resultado atual", 08A, "Atualização de dados (rodada 32)", auditoria
    C4 e "Conferência com o ge.globo" apontam para o registro local.
  - `docs/methodology/model.md` (02): a rodada 17 fica sem o jogo e o placar; os agregados em p.p.
    ficam.
  - `docs/storytelling/INSIGHTS_VALIDATION.md` (08): o histórico de revisões mantém lote, IDs e
    decisões, sem clubes nem números.
  - `docs/storytelling/CONTENT_GUIDELINES.md` (08): exemplos com Clube A/B/C.
  - `docs/brand/BRAND_EXPLORATION.md` (08): exemplos com Clube A/B/C.
  - `docs/brand/exploration/board.html` (08): cartões com Clube A/B/C, marcados como ilustrativos.
  - `data/reference/known_exceptions.csv` (01): a nota de 2009 fica sem IDs da fonte (`bds-*`) e
    sem placares. As chaves (`season`, `code`) não mudaram.
  - `.gitignore`: passa a ignorar `data/reference/manual_corrections.csv`, que tem `match_id` e
    placares da fonte.
- **known_exceptions.csv continua versionado.** Quem lê: `load_known_exceptions` em
  `cli.py validate` e em `pipeline.py`. O arquivo ausente vira `{}`, e aí as exceções de 2009 e 2016
  deixariam de ser rebaixadas, mudando o `quality_report` num clone limpo. A opção mais conservadora
  é limpar só o texto da nota: código e testes ficam como estão, e a modelagem não muda.
- **Histórico**: os commits 682e1fb e 3f935bf foram substituídos por um novo commit raiz com a árvore
  limpa. Refs antigas, reflog e objetos soltos foram apagados (`reflog expire` + `gc --prune=now`).
  Hash e evidência ficam na seção seguinte.
- **Fora do commit, intacto na árvore** (trabalho do 01, ainda não versionado): `cli.py` e
  `ingest.py` alterados; `corrections.py`, `test_corrections.py` e `manual_corrections.csv` novos;
  `docs/data-sources/catalog.md` alterado. A alteração do catálogo cita placares reais de 26/10.
  Por isso ficou fora do commit e precisa da mesma limpeza antes de ser commitada. A seção
  "Conferência com o ge.globo" descreve esse código, que só vai para o git com o commit do 01.
- **Próximo responsável**:
  - **01**:
    - limpar os placares da alteração de `catalog.md` antes de commitá-la;
    - versionar `corrections.py` e os testes com um `manual_corrections.example.csv` marcado como
      `synthetic`, com o código aceitando a falta do CSV real (hoje ignorado);
    - corrigir o `license_status` dos 3 escudos (B2), com a decisão do dono num campo à parte;
    - confirmar o novo texto de `known_exceptions.csv`.
  - **02**: revisar o parágrafo da rodada 17 em `model.md` e não citar jogo, placar nem
    probabilidade por clube em docs versionados.
  - **08/08A**:
    - revisar os exemplos ilustrativos (`CONTENT_GUIDELINES.md`, `BRAND_EXPLORATION.md`,
      `board.html`) e o histórico de `INSIGHTS_VALIDATION.md`;
    - de agora em diante, números reais só em `data/editorial/`.
  - **06**: refazer a auditoria do B1 sobre o novo histórico: `git grep` em todos os commits,
    `git fsck` e `git rev-list --objects --all`.
  - **07**: o `.gitignore` ganhou uma linha (`manual_corrections.csv`). O push privado depende da
    reauditoria do 06.

## Evidência da reescrita do histórico (Agente 00, 2026-10-27)

- **Novo histórico**: o commit raiz `5bd17d0` ("Commit inicial do brasileirao-predictions (histórico
  reescrito, decisão B1)"), mais este commit de evidência. Os commits 682e1fb e 3f935bf foram
  apagados, sem remote e sem push.
- **Evidência**:
  - Depois de `git reflog expire --expire=now --all` e `git gc --prune=now --aggressive`:
    - `git rev-list --all` lista só `5bd17d0`;
    - `git cat-file -t 682e1fb` e `git cat-file -t 3f935bf` respondem "Not a valid object name";
    - `git fsck --unreachable --no-reflogs` não lista nada;
    - `git rev-list --objects --all` e `git cat-file --batch-all-objects` contam o mesmo número
      de objetos (272), ou seja, não sobrou objeto fora do histórico;
    - os blobs antigos dos 7 arquivos limpos não existem mais no repositório.
  - A varredura com `git grep` em todos os commits não encontra nenhum desses padrões:
    - clube real seguido de placar, %, pontos ou p.p.;
    - os valores retirados;
    - `bds-<n>`.
  - pytest num clone limpo (PYTHONPATH e BRASILEIRAO_ROOT apontando para o clone; o import vem do
    clone): **158 passed**.
  - pytest na árvore de trabalho, com o trabalho do 01 ainda fora do git: 173 passed em 4 de 5
    execuções. A primeira teve 1 falha intermitente, que não se repetiu e não foi identificada. O
    06 deve acompanhar.
  - `sha256sum -c`: os 6 arquivos não versionados ou alterados do 01 estão idênticos ao backup
    feito antes da reescrita.
- **Backup do histórico antigo**: fica só fora do repositório, no scratchpad da sessão do 00, e
  contém os números reais. Não deve ser publicado. Apagar depois da reauditoria do 06.

## Reauditoria B1 do Agente 06 (2026-10-27)

Registrado pelo orquestrador a partir do relatório do 06, que auditou sem editar arquivos.

- **Parecer**:
  - Push de `main` para um repositório GitHub **privado**: **aprovado**.
  - **B1 resolvido**.
  - Tornar **público**: ainda **reprovado**. Faltam B2 (escudos), B3 (workflow), um LICENSE na raiz
    e C1 (licença da fonte de 2024+).
- **Evidência**:
  - O único ref é `refs/heads/main` (3c368c0). `fsck --unreachable` não lista nada.
  - Há 277 objetos, iguais ao que `rev-list --objects --all` alcança.
  - Os commits 682e1fb e 3f935bf não existem mais.
  - A varredura de todos os blobs e mensagens deu 62 ocorrências, todas aceitáveis: falsos
    positivos, agregados sem clube e nomes sem resultado.
  - pytest: 158 passed num clone limpo; 173 passed três vezes na árvore de trabalho.
- **Achados de baixa severidade**:
  1. **Edição sem handoff em `round_review.py` e `test_round_review.py`** (domínio do 02). Ela
     explica a falha intermitente: houve uma corrida com o teste antigo. O 02 precisa registrar o
     handoff.
  2. **`model.md:79-81`**: "confronto direto" permite deduzir qual foi o jogo, mas não o placar. A
     remoção é opcional (02).
  3. **`CONTENT_GUIDELINES.md:17,19` e `BRAND_EXPLORATION.md:195`**: faltam a marca "ilustrativo" e
     a troca de um clube real por "Clube X". Retoque opcional (08).
  4. **`catalog.md:27-29`**, só na árvore de trabalho: tem placares reais. O 01 limpa antes de
     commitar.
- **Próximos responsáveis**:
  - 07: push privado.
  - 02: handoff de `round_review`.
  - 01: `catalog.md`, `corrections` com exemplo sintético e B2.
  - 05: marcador e atribuição dos escudos.
  - Dono do produto: LICENSE e C1.

## Agente 08: marcador neutro para os 3 escudos não livres (2026-10-27)

- **Decisão**: D-028 (conceito, aprovado pelo dono do produto no chat em 2026-10-27). Red Bull
  Bragantino, Corinthians e Vasco passam a usar um círculo com sigla e cores do clube; os outros 17
  mantêm os escudos do Commons. D-029 é a especificação, proposta do Agente 08 e aberta à revisão do
  dono (Q17). A especificação completa está em `docs/brand/BRAND_DECISIONS.md`, seção "Marcador
  neutro dos clubes sem escudo livre".
- **O que mudou**: só `docs/brand/BRAND_DECISIONS.md` e esta seção. Nenhum arquivo de `apps/web/`
  foi editado.
- **Evidência**: as siglas RBB, COR e VAS são o `short_name` de `data/reference/clubs.csv` e
  aparecem assim no export `apps/web/data/api/seasons/2026/rounds.json`. Os contrastes foram
  calculados pela luminância relativa WCAG: texto 5,88:1 (RBB) e 21:1 (COR, VAS); fio do círculo
  4,63:1 no tema claro e 5,57:1 no escuro. Não houve renderização nem medição em tela.
- **Próximo responsável**:
  - **05**:
    - trocar as 3 entradas do `manifest.json` para `badge`;
    - fazer `crest()` em `rounds.js` aceitar `badge` (inicial abaixo de 32 px, sigla a partir de 32 px,
      `aria-hidden`, validação de hex);
    - adicionar `.crest-badge` em `rounds.css`;
    - colocar a frase de atribuição no rodapé e a seção "Escudos" em "Como calculamos";
    - conferir em 375 e 1280 px, nos temas claro e escuro, nos tamanhos 16, 18, 20 e 48 px.
  - **01**: remover `bragantino.png`, `corinthians.png` e `vasco.svg` de `apps/web/assets/crests/`;
    atualizar as 3 entradas de `data/reference/crests_provenance.json` (marcador próprio, sem fonte
    externa; corrigir o `license_status` conforme B2).
  - **06**: conferir o contraste na tela, o `aria-hidden`, o modo `forced-colors` e a ausência dos 3
    arquivos no build (B2/C3).
  - **Dono do produto**: revisar as siglas e as cores (Q17).

## Escudos não livres substituídos por marcador neutro — B2, parte do 01 (2026-10-27)

- **O que mudou**: em `data/reference/crests_provenance.json`, `bragantino`, `corinthians` e
  `vasco` agora têm `license_status: "nao_livre"`, `used: false` e
  `replacement: "marcador_neutro"`. O `license_status_override` ("livre", de 2026-10-26) saiu e foi
  para `license_status_history`, junto com a nova decisão do dono do produto (2026-10-27): os três
  escudos não serão usados. URL, licença original e SHA-256 continuam no arquivo. O campo
  `research_2026_10_27` registra a pesquisa: o Commons não tem versão livre do escudo atual de
  nenhum dos três. Corinthians e Vasco já tiveram arquivos apagados de lá por copyright. Do
  Bragantino só existe a versão 1995–2020, de antes da Red Bull, com PD-textlogo em revisão. O
  escudo do Vasco de 1920 (domínio público por idade) foi avaliado e descartado por uniformidade.
- **Evidência**: `python -m json.tool data/reference/crests_provenance.json` deu OK. O pytest está
  na resposta do 01 ao orquestrador. Nenhum código em `src/`, `tests/`, `apps/` ou `.github/` lê
  `crests_provenance.json`.
- **Premissas e limitações**: os arquivos locais `apps/web/assets/crests/bragantino.png`,
  `corinthians.png` e `vasco.svg` foram mantidos (são ignorados pelo git). O
  `apps/web/assets/crests/manifest.json` (do 05) ainda pode apontar para eles. As menções ao
  override em `docs/architecture/deploy.md` e no ADR-0007 (do 00/07) estão desatualizadas.
- **Próximo responsável**: **08** decide a forma do marcador (sigla e cores). **05** tira as
  entradas dos três do manifest da web e implementa o marcador. **00/07** atualizam
  `deploy.md` e o ADR-0007. **06** revalida o B2.

## Agente 05: marcador neutro e atribuição dos escudos (D-028, D-029) (2026-10-27)

- **O que mudou** (só em `apps/web/`):
  - `assets/crests/manifest.json`: `bragantino`, `corinthians` e `vasco` passaram a usar `badge`
    (RBB `#C8102E`/`#FFFFFF`, COR `#FFFFFF`/`#000000`, VAS `#000000`/`#FFFFFF`), sem `file`;
  - `assets/rounds.js`: `crest()` lê `file`, depois `badge` e só então cai no comportamento sem
    entrada. Valida `bg`/`fg` com `/^#[0-9A-Fa-f]{6}$/` e `label` com `/^[A-Z]{2,4}$/`, passa o texto
    por `escapeHtml` e usa `aria-hidden="true"`. Abaixo de 32 px mostra a inicial (corpo
    `round(size × 0.6)`); a partir de 32 px mostra a sigla (corpo `round(size × 0.32)`);
  - `assets/rounds.css`: `.crest-badge` conforme D-029;
  - `index.html`: linha de atribuição dos escudos no rodapé. O texto de licença dos dados (C2)
    continua igual;
  - `assets/app.js`: seção "Escudos" em "Como calculamos".
- **Evidência**: com o site servido por `http.server` e aberto no Chrome headless, o DOM mostra os
  marcadores com 16 px/10 px (chips da rodada 3), 18 px/11 px (lista de times e comparativo),
  20 px/12 px (tabelas) e 48 px/15 px ("VAS" no título da página do time). Há capturas a 1280 px
  nos temas claro e escuro. O servidor não recebeu nenhum pedido dos 3 arquivos antigos e não
  houve 404 de escudo (os únicos 404 foram as rotas `/api/...`, que são o fallback esperado do
  site estático). O console ficou sem mensagens: a captura do console foi testada antes com uma
  mensagem de prova. `grep` em `apps/` e `src/` não acha referência a `bragantino.png`,
  `corinthians.png` ou `vasco.svg`. `pytest`: 173 passaram.
- **Limitações**: não houve conferência visual real em 375 px, porque o Chrome headless no
  Windows não renderiza viewport menor que cerca de 500 px. O marcador tem tamanho fixo e
  `flex: none`, então a largura da página não deveria mudar sua aparência, mas isso não foi
  confirmado. O modo `forced-colors` não foi testado. Os 3 arquivos continuam em
  `apps/web/assets/crests/`, ignorados pelo git e sem uso. Se o build copiar a pasta inteira,
  eles vão junto, e a remoção cabe ao 01 (B2/C3).
- **Próximo responsável**:
  - **06**: conferir o contraste na tela, o `forced-colors`, 375 px num navegador real e a
    ausência dos 3 arquivos no build;
  - **01**: remover os arquivos locais;
  - **Dono do produto**: Q17 (siglas e cores).

## Parecer do Agente 06: marcador neutro, B2 (2026-10-27)

Registrado pelo orquestrador a partir do relatório do 06, que verificou sem editar arquivos.

- **Parecer**: B2 **resolvido com condições**.
- **Evidência**:
  - **`crest()`**: valida cor e sigla, passa o texto por `escapeHtml` e segue a ordem
    `file` → `badge` → fallback.
  - **Contraste**: os valores recalculados conferem com a D-029. O fio do círculo tem razão de pelo
    menos 4,63 com o fundo.
  - **`forced-colors`**: o marcador continua visível, sem precisar de CSS próprio.
  - **Escudos**: nenhum dos 3 está em arquivo versionado ou no histórico, e o `manifest.json` só tem
    `badge` para eles.
  - **Atribuição**: os textos conferem com `crests_provenance.json`.
  - **pytest**: 173 passed.
  - **Visual em 375 px**: conferido pelo orquestrador no navegador, nos temas claro e escuro, sem
    rolagem horizontal.
- **Ressalvas tratadas**:
  - R1: criado o `.dockerignore`, que exclui os 3 arquivos locais e os dados não versionáveis.
  - Notas de resolução no ADR-0007 e no `deploy.md`.
- **Pendências**:
  - **01**: `catalog.md:14` ainda descreve o override antigo. É uma alteração não commitada, que
    também precisa ter os placares retirados.
  - **06**: teste `test_crests_manifest.py`.
  - **Dono do produto**: Q17 (siglas e cores).

## Agente 08: mosaico, cabeçalho de edição e anotações (D-030, 2026-10-27)

- **O que mudou**: `apps/web/assets/app.js` (`titleMosaic`/`allocateDots`; `renderReferenceBar` como
  cabeçalho de edição com `editionRound`; `lineChart` com rótulos diretos e anotações via
  `chartAnnotations`/`openMetric`; `signedPercent` corrige "-0%" em ataque e defesa) e
  `apps/web/assets/styles.css` (seções de edição, mosaico e anotações). Na home com mosaico, a lista
  de chance de título sai e o risco de queda vira seção própria.
- **Evidência**: capturas em 1280 px (home, dois clubes) e 520 px no tema escuro, com o Edge em modo
  headless; navegador do app em 375 px: 6 rotas sem rolagem horizontal, mosaico com exatamente 1.000
  pontos, anotações presentes nas páginas de clube, console sem erros além dos 404 esperados de
  `/api/*` no servidor estático. Valores exibidos no registro local (decisão B1).
- **Premissas**: o mosaico representa a probabilidade agregada do snapshot (pontos alocados pelo maior
  resto), não sorteios individuais; a legenda diz isso. As anotações são fatos do histórico e não
  passam pelo fluxo editorial, porque não atribuem causa.
- **Observação para o 00/02**: rótulos "100%" aparecem quando o desfecho ocorre em todas as
  simulações, o que não é certeza matemática; avaliar exibir ">99,9%" nesses casos.

## Agente 01: proposta de fonte licenciada para C1 (2026-10-27)

- **O que mudou**: criado `docs/data-sources/c1-fonte-licenciada.md`, com status **proposta**.
  Nenhum código, dado ou manifesto foi alterado e nenhuma conta foi criada.
- **Proposta**:
  - Histórico de 2003 a 2025: dataset de Adão Duque, versão 18 no Kaggle, sob GPL 2 declarada.
  - Temporada corrente: football-data.org no plano gratuito, competição BSA, com a atribuição
    obrigatória da cláusula 7.1.
  - Wikipédia (pt), `brasileirao-dataset` e CBF entram só como conferência local ou manual.
- **Evidência**: páginas oficiais acessadas em 2026-10-27 (URLs e trechos na proposta):
  - `/coverage` e `/pricing` do football-data.org: "Serie A" do Brasil entre as 12 competições
    gratuitas, com limite de 10 chamadas por minuto.
  - T&C do football-data.org, cláusulas 2.3, 6.1, 7.1 e 9.1.
  - Metadados do Kaggle: `licenseNameNullable: "GPL 2"` e versão 18, cobrindo 2003 a 2025.
  - API do GitHub: o repositório do Adão Duque não tem `license`, e o openfootball tem CC0.
  - O openfootball Brasil recente vem do football-data.org (README `yorobot/fbup` e gem
    `footballdata-api` com `bin/fbdat`). Ele está 5 semanas atrasado: 277 placares em 2026.
  - Wikidata: 0 partidas da Série A, segundo consulta SPARQL.
- **Premissas e limitações**:
  - Não há parecer jurídico.
  - Ainda não se sabe quais temporadas o plano gratuito devolve.
  - Os termos da CBF não foram lidos (falha de TLS) e os da API-Football também não (403).
  - O `FootballDataOrgSource` atual tira a data em UTC. Os jogos das 21h30 de Brasília caem no dia
    seguinte, e isso precisa ser corrigido antes do uso.
- **Próximos responsáveis**:
  - **Dono do produto**: os itens 1 a 7 da seção 6 da proposta. O principal é criar a conta, gerar o
    token, guardá-lo em segredo e rodar a sondagem das temporadas.
  - **00**: aprovar a combinação e o novo valor de `LicenseStatus`.
  - **00 e 07**: decidir a persistência do SQLite, já que o asset público redistribuiria placares.
  - **01**: implementar o adaptador e a ingestão por precedência depois da aprovação.
  - **02 e 06**: recalcular ratings, treino e backtest sem os dados do Sofascore.
  - **08 e 05**: texto de atribuição (C2).

### Handoff do Agente 01: consulta de teste do football-data.org (2026-10-27)

- **O que mudou**: `docs/data-sources/c1-fonte-licenciada.md` ganhou a seção 8, "Consulta de teste
  (2026-10-27)", e os itens de temporadas e atraso saíram de "a verificar". Nenhum código, dado,
  manifesto ou `clubs.csv` foi alterado. As respostas brutas ficaram fora do repositório.
- **Evidência**: 4 chamadas locais autorizadas pelo dono, todas com HTTP 200 e sem erro:
  - `/v4/competitions/BSA`: temporada corrente de 2026-01-28 a 2026-12-02, rodada atual 33.
  - BSA 2024: 380 partidas, todas `FINISHED`.
  - BSA 2025: 380 partidas, todas `FINISHED`.
  - BSA 2026: 380 partidas (319 `FINISHED`, 40 `SCHEDULED`, 20 `TIMED`, 1 `POSTPONED`).
  - Todo `FINISHED` tem placar `fullTime`. O limite ficou entre 9 e 7 requisições livres por minuto.
- **Comparação local** com `data/silver/matches.csv`: os 1.140 pares casam e há 0 divergências de
  placar em 1.079 jogos encerrados. O atraso em 2026 é de horas: nenhum jogo disputado está faltando.
- **Problema de qualidade aberto (01, 06)**: em 207 jogos de 2024 a 2026, a fonte atual
  (`brasileirao-dataset`/Sofascore) grava a data do dia UTC, um dia depois da data de Brasília (71,
  67 e 69 por temporada). A validação temporal desses jogos fica deslocada em um dia. O
  `FootballDataOrgSource` atual repetiria o erro (usa a data UTC), então a conversão para
  `America/Sao_Paulo` passa a ser obrigatória.
- **Premissas e limitações**:
  - Não foram consultadas temporadas anteriores a 2024.
  - O atraso foi medido num único ponto.
  - Os 27 nomes de clubes da API não têm alias no `clubs.csv`. A lista está na seção 8.4 e entra
    junto com o adaptador.
- **Próximos responsáveis**:
  - **00**: aprovar a combinação (Adão Duque até 2025, football-data.org de 2026 em diante, e o
    football-data.org 2024–2025 como conferência local), além do valor de `LicenseStatus`.
  - **01**: depois da aprovação, implementar o adaptador com a correção de fuso e os aliases.
  - **06**: avaliar o impacto do deslocamento de data de 2024 a 2026 no backtest.

## Decisão do Agente 00: fontes licenciadas para C1, ADR-0008 (2026-10-27)

- **O que mudou** (só documentação; nenhum código, dado ou contrato foi alterado ainda):
  - `docs/decisions/ADR-0008-fontes-licenciadas-c1.md` criado, com status **aceito com condições**;
  - adendos nos ADR-0002 e ADR-0007 (C1, itens 4 e 8);
  - `docs/project/risks.md`: R1 e R12 atualizados, R13 a R16 novos.
- **Decisão 1, combinação aprovada com ajustes:**
  - publicação: Adão Duque, versão 18 no Kaggle, para 2003–2025, e football-data.org para 2026+;
  - conferência local: football-data.org 2024–2025 e `brasileirao-dataset`;
  - conferência manual: CBF;
  - sem fallback silencioso, e fonte de conferência nunca entra no gold;
  - riscos 9.1, 11.1, 6.1 (segredo do Actions aceito), 2.3 (`github.io` aceito como domínio único) e
    GPL-2 com coleta "de páginas do Google": avaliados com condições no ADR.
- **Decisão 2, contrato:**
  - `LicenseStatus.LICENSED_WITH_ATTRIBUTION = "licensed_with_attribution"`;
  - `AllowedUse` fechado: `research_local`, `prototype_local`, `public_display_derived`,
    `redistribution`;
  - `SourceManifest` ganha `license_name`, `terms_url`, `terms_checked_at` e `attribution`, com
    validador;
  - `DataInfo.sources` no snapshot;
  - gate com as regras G1 a G5.
- **Decisão 3, persistência:**
  - SQLite e Adão Duque v18 vão para um repositório **privado** de estado, gratuito;
  - o asset público `snapshots-db` foi revogado;
  - nenhum SQLite, raw ou silver em artefato público;
  - a história publicada recomeça com fontes licenciadas, com reconstrução identificada como tal.
- **Evidência:**
  - leitura da proposta do 01 (seções 1 a 8) e do `catalog.md` versionado (`git show HEAD:`);
  - leitura de `contracts.py` (hoje com 4 valores de `LicenseStatus` e `allowed_uses` como strings
    livres) e de `sources.py` (o `FootballDataOrgSource` tira `.date()` de `utcDate` em UTC);
  - leitura de `storage/schema.py` (`MatchPrediction` e `MatchImpactInfo` têm placares) e de
    `snapshots.py` (o payload é o snapshot inteiro);
  - `update-predictions.yml` envia `snapshots.sqlite` como artefato;
  - o export atual só tem a temporada 2026 e as métricas.
- **Premissas e limitações:**
  - não é parecer jurídico;
  - "a verificar": validade máxima da credencial do repositório privado e visibilidade dos artefatos
    do Actions em repositório público (07);
  - a premissa de que a data do Adão Duque está no fuso de Brasília será testada no relatório de
    conferência.
- **Dependência em aberto:** a avaliação do 06 sobre o deslocamento de data de 2024–2026, já em
  andamento. Não bloqueia o 01, mas é entrada obrigatória da revalidação do backtest, e o
  `model_version` novo só é aceito depois dela.
- **Próximos responsáveis**, na ordem do plano do ADR-0008:
  1. **01**, passos 1 a 9:
     - contrato;
     - fuso `America/Sao_Paulo` no `FootballDataOrgSource`;
     - `AdaoDuqueSource` com fixture sintética;
     - 27 aliases e os do Adão Duque;
     - precedência por temporada em `config.py` (autorizada só essa constante);
     - `sources.json`;
     - correções manuais migradas;
     - relatório de conferência;
     - catálogo e testes.
     - Fora do escopo: corrigir a data do `BrasileiraoDatasetSource`, cartões de 2026, Wikipédia
       automatizada e redistribuição.
  2. **00 e 04:** `DataInfo.sources`, `schema_version` e `load_inputs` com várias fontes.
  3. **02:** recalcular sem o Sofascore, com `model_version` e `data_version` novos, revisão por
     rodada e reconstrução da história de 2026.
  4. **06:** revalidar o backtest (`validation.md`), a validação temporal e as regras G1 a G5.
  5. **07:** repositório privado de estado, segredos, gate e remoção do SQLite do artefato.
  6. **08 e 05:** atribuição (C2).
  7. **03:** confirmar o desempate por cartões com cobertura zero em 2026.
- **Pendências do dono do produto:**
  - baixar o Kaggle v18 (exige conta);
  - aceitar os riscos por escrito;
  - criar o repositório privado, a credencial e os segredos;
  - aprovar a atribuição;
  - ler os termos da CBF e definir quem faz a conferência;
  - confirmar o domínio único;
  - aceitar o recomeço ou a reconstrução da história publicada;
  - opcional: escrever ao autor do dataset.
- **Estado de C1:** em andamento. A publicação continua bloqueada.

### Handoff do Agente 06: impacto do deslocamento de data UTC (2026-10-27)

- **Parecer: aprovado com ressalvas. Não bloqueia a migração de fontes.** Não há vazamento e o
  efeito nas métricas é desprezível. A correção de fuso no adaptador é critério de aceite.
- **O que mudou**: `docs/methodology/validation.md` ganhou a seção "Deslocamento de data UTC na
  fonte atual (2026-10-27)", e a contagem de testes foi atualizada. Código, dados e relatórios gold
  não foram tocados. A reexecução com datas corrigidas ficou fora do repositório.
- **Evidência**:
  - Na gold há 208 linhas com data +1 dia: 186 encerradas (71, 67 e 48) e 22 agendadas de 2026.
  - Nenhuma linha tem data anterior à real. Como todos os cortes usam `<=`, isso só pode excluir
    jogos, nunca vazar.
  - Backtest completo com datas originais e corrigidas, mesmas sementes. A versão original reproduz
    os registros gold.
  - Validação, hiperparâmetros e escolhas do modelo ficaram idênticos.
  - Teste de partidas: log loss 1,02133 → 1,02134. Temporada: log loss de posição 2,2144 → 2,2143
    e cobertura de 90% igual. Os registros de 2024–2025 só mostram ruído de Monte Carlo.
  - Checkpoints: 2 dos 6 de 2024–2025 têm data de referência +1 dia e 0 têm jogo do lado errado.
  - Review-rounds: 5, 4 e 3 visões (2024, 2025 e 2026) deixam de fora um jogo já disputado até a
    data do rótulo. Só 2 visões de 2024 mudam de conjunto de jogos depois da correção.
  - Probability-history: 9, 6 e 6 pontos mudam de data.
  - `pytest`: 204 passaram.
- **Premissas e limitações**:
  - A referência de data correta é o football-data.org convertido para Brasília (seção 8 da proposta
    C1).
  - Não foi verificado se 2003–2023 tem o mesmo problema.
- **Próximos responsáveis**:
  - **01**: no `FootballDataOrgSource` (`data_pipeline/sources.py:218`), converter `utcDate` para
    `America/Sao_Paulo` e incluir os testes de regressão listados em `validation.md`. São eles:
    21h30 fica no mesmo dia, horário de verão histórico, nenhum jogo `finished` com data posterior
    à coleta em Brasília e zero divergências de data na conferência de 2024–2025. Também verificar
    o problema em 2003–2023, se houver fonte com horário.
  - **02/04**: depois da migração, regenerar review-rounds, probability-history e snapshots de
    2024–2026.
  - **06**: reexecutar o backtest e validar quando a nova base estiver ingerida.

## Agente 02: corrida pela Sul-Americana, 100 mil simulações e dificuldade da tabela (2026-10-27)

- **O que mudou** (nada commitado):
  - `simulation/summary.py`: vagas continentais agregadas por arranjo de posições dos clubes citados
    nos cenários externos (resultado idêntico ao cálculo direto, ~9× mais rápido); novas
    `sudamericana_all_scenarios`/`sudamericana_any_scenario` e `sudamericana_race` (classificação
    da corrida sem pesos para os cenários). Método: `docs/methodology/sudamericana-race.md`.
  - `prediction/schedule.py` (novo): pontos esperados nos jogos restantes (total, casa, fora) e
    índice de dificuldade 0–100 (50 = tabela média da liga), com ranking e força do adversário por
    jogo. Método e escala: `docs/methodology/schedule-difficulty.md`.
  - `ratings/history.py`: `match_features` e `average_rating` extraídos (sem mudança de resultado).
  - `simulation/engine.py`: sorteio de placares em blocos de 100 mil jogos simulados; mesma semente,
    mesmo resultado (teste com blocos de 7 linhas).
  - `config.py` (Agente 00): `SimulationConfig.n_simulations = 100_000`, novo
    `round_review_simulations = 20_000`, `SNAPSHOT_SCHEMA_VERSION = "1.1"`. `cli.py` (Agente 00): os
    padrões de `simulate` e `review-rounds` passam a vir de `SimulationConfig`.
  - `pipeline.py` (Agente 00): `build_snapshot` publica `teams[].sudamericana_race`,
    `teams[].schedule` e `schedule_scale`.
  - `storage/schema.py` (**handoff ao Agente 04**): novos `SudamericanaRace`, `ScheduleInfo`,
    `ScheduleMatchInfo` e `ScheduleScaleInfo`; campos opcionais em `TeamPrediction` e
    `PredictionSnapshot`, então os snapshots antigos continuam válidos. A API (`apps/api`) não
    precisou mudar: devolve `TeamPrediction` inteiro.
  - `competition_rules/` (Agente 03) **não foi alterado**. A agregação supõe que `allocate_slots`
    só distingue os clubes citados nos cenários; se isso mudar, ajustar `_external_clubs`.
  - Testes novos: `tests/unit/test_schedule.py`, `tests/unit/test_sudamericana_race.py`,
    `tests/integration/test_snapshot_schedule_and_race.py` (dados sintéticos).
- **Evidência**:
  - `.venv/Scripts/python.exe -m pytest -q`: 204 passed; `-m ruff check .`: ok;
    `-m ruff format --check .`: ok; `-m mypy src`: sem erros em 43 arquivos.
  - Equivalência da agregação na base real, 10 mil simulações: diferença máxima 0 em grupos,
    preliminar e Sul-Americana, nos 32 cenários.
  - Snapshot de 2026-10-26 regenerado com `simulate --season 2026 --reference-date 2026-10-26`
    (100 mil, semente 2026, schema 1.1, mesma versão de dados) e reexportado com
    `export-web --season 2026`. `build_snapshot`: ~4 s com 10 mil e ~20 s com 100 mil; pico de
    working set de ~380 MiB para ~700 MiB; `simulate` completo em ~22 s.
  - `predictions.json`: de ~293 kB para ~348 kB (gzip: ~24 kB para ~38 kB). O aumento vem dos campos
    novos, não do número de simulações.
- **Decisões**:
  - Snapshots históricos não foram reprocessados (seguem com 2 mil e 10 mil); o `n_simulations` de
    cada ponto está no `probability-history.json`.
  - `review-rounds` fica em 20 mil (o valor da revisão publicada). Com 10 mil a revisão completa levou
    ~25 min; com 100 mil seriam ~4 h estimadas.
- **Premissas e limitações**:
  - O centro da faixa (`midpoint`) só ordena; não é probabilidade e não deve ser exibido como chance.
  - A dificuldade usa ratings congelados na data e uma escala recalculada a cada data; o ranking é a
    leitura mais estável entre datas.
  - O jogo adiado sem data entra na tabela restante e na simulação como os demais.
- **Próximos responsáveis**:
  - **04**: revisar e aceitar as mudanças em `storage/schema.py`.
  - **06**: auditar os testes novos e a equivalência da agregação; avaliar se o índice de dificuldade
    precisa de registro em `validation.md` (não é modelo preditivo novo).
  - **08/05**: exibir a classificação da Sul-Americana com a faixa `min`–`max` e ordenar por
    `sudamericana_race.rank`, e a tabela restante por `schedule`. Campos em
    `docs/methodology/sudamericana-race.md` e `docs/methodology/schedule-difficulty.md`.
  - **00**: ciente das mudanças em `config.py`, `cli.py` e `pipeline.py`.

## Agente 08: revisão do front, home por disputa, tabela por visões e dificuldade (D-031, 2026-10-27)

- **O que mudou**: `apps/web/assets/app.js`, `apps/web/assets/styles.css`, `apps/web/index.html` (cor de tema e
  texto "100 mil simulações"), `docs/architecture/frontend.md`, `docs/brand/BRAND_DECISIONS.md` (D-031) e
  `docs/brand/BRAND_GUIDELINES.md`. Fundo da interface `#FAFAF7`; home `#/inicio/{titulo,g4,rebaixamento}`
  com destaque automático (disputa que mais mudou ou mais aberta); mosaico por vagas; escudos em todas as
  páginas (`crest()` próprio em `app.js`, mesma regra do marcador neutro); tabela `#/classificacao/{visão}`
  com colunas fixas e grupos Título, Libertadores, Sul-Americana (ordenada por `sudamericana_race.rank`),
  Rebaixamento, Força e Dificuldade (ordenada por `schedule.difficulty_rank`); grade e faixa de escudos em
  Clubes; seção "Dificuldade do que falta" na página do clube; jogo sem placar há mais de 7 dias da data de
  referência aparece como "adiado, data a definir". Consome os campos `schedule` e `sudamericana_race`
  entregues pelo Agente 02 (schema 1.1); `midpoint` não é exibido.
- **Evidência**: navegador do app em 1280 px e 375 px: 15 rotas sem rolagem horizontal e com conteúdo,
  console só com os 404 esperados de `/api/*` no servidor estático; contraste WCAG das cores de texto sobre
  `#FAFAF7` entre 4,8:1 e 16,8:1 (vermelho-sinal 4,4:1, só texto grande, como antes).
- **Premissas**: a regra "adiado" do front é provisória.
- **Próximo responsável**: Agente 01 deve marcar `postponed` na fonte/contrato para o jogo adiado (hoje
  `scheduled` com data antiga); Agente 06 deve auditar contraste do novo fundo e a leitura do índice de
  dificuldade; a aba Rodada a rodada (sessão parceira) ainda trata o adiado pela própria regra.

## Agente 01: migração de fontes do ADR-0008, passos 1 a 9 (2026-10-27) — implementado, ingestão real pendente

- **O que mudou** (nada commitado; só fixtures sintéticas, nenhuma chamada real à API, nenhum dado
  real versionado):
  - **Passo 1, contrato** (`contracts.py`): `LicenseStatus.LICENSED_WITH_ATTRIBUTION`; `AllowedUse`
    fechado; `SourceManifest` com `allowed_uses: list[AllowedUse]`, `license_name`, `terms_url`,
    `terms_checked_at`, `attribution` e validador da Decisão 2 (para `verified_open` e
    `licensed_with_attribution` exige nome, URL e data dos termos; para `licensed_with_attribution`,
    também a atribuição). Novos `most_restrictive_license` e `SourceManifest.allows_public_display`,
    para o passo 10. Manifestos antigos do `brasileirao_dataset` continuam válidos.
  - **Passo 2**, `data_pipeline/football_data_org.py` (novo; a classe saiu de `sources.py`):
    - data = `utcDate` → America/Sao_Paulo → `.date()`;
    - token só por `FOOTBALL_DATA_ORG_TOKEN`, com `repr` mascarado e fora de log e de mensagens;
    - ≥ 6 s entre chamadas e espera de `X-RequestCounter-Reset` em 429;
    - `IN_PLAY`, `PAUSED` e `LIVE` → `scheduled`; status desconhecido ou duração diferente de
      `REGULAR` falham;
    - `AWARDED` só com placar em `known_exceptions.csv`, senão `AwardedMatchError` antes de gravar;
    - payload bruto byte a byte em `data/raw/football_data_org/v4-<UTC>/matches_<temporada>.json`,
      mais `requests.json` (`retrieved_at` por requisição) e manifesto com SHA-256.
  - **Passo 3**, `data_pipeline/adaoduque.py` (novo):
    - lê `data/raw/adaoduque/v18/` (`campeonato-brasileiro-full.csv` e `-cartoes.csv`) e confere o
      SHA-256 contra `data/reference/source_pins.json` (novo, versionado, hashes ainda vazios);
    - falha com mensagem clara se faltam arquivos, hashes ou se o hash diverge;
    - `brasileirao pin-adaoduque` fixa os hashes, passo humano depois de conferir com o espelho;
    - data dd/mm/aaaa tratada como Brasília; temporada pelo ano, com 2020 indo até fevereiro de 2021;
    - sem placar → `scheduled`;
    - fixture sintética em `tests/fixtures/adaoduque_synthetic/`.
  - **Passo 4**: os 27 aliases da seção 8.4 em `data/reference/clubs.csv`. Os 45 nomes do formato
    Adão Duque (2003–2023) já resolviam. Os de 2024–2025 da v18 só se confirmam depois do download.
  - **Passo 5**:
    - `config.PUBLICATION_SOURCE_BY_SEASON`: só essa constante em `config.py`, autorizada pelo 00;
    - `data_pipeline/composition.py` (novo) monta a composição por temporada sem fallback e grava
      `data/silver/sources.json`;
    - G1 na ingestão: fonte sem `public_display_derived` falha;
    - partida `finished` com data posterior ao dia de coleta em Brasília falha;
    - `match_id` estável `<temporada>-<mandante>-<visitante>`, com sufixo `-r<rodada>` para par
      repetido (2009), documentado no catálogo; ele substitui `bds-<id>`;
    - `ingest_raw` mantém o manifesto se os hashes não mudaram (reingestão idêntica);
    - CLI: `ingest` é publicação por padrão. O `brasileirao_dataset` só roda com
      `--research-source brasileirao_dataset` e grava `sources.json` com `mode: research`.
  - **Passo 6**:
    - `corrections.py` grava a fonte-base na coluna `source`
      (`<fonte>+manual_correction@<evidência>:<data>`, G2);
    - correção redundante vai para o `changes.jsonl` (`manual_correction_redundant`);
    - `manual_corrections.example.csv` (sintético) versionado;
    - o `manual_corrections.csv` local (ignorado) foi migrado para os IDs estáveis
      `2026-coritiba-gremio` e `2026-flamengo-atletico-mg`. Elas ficam até a primeira ingestão
      real registrá-las como redundantes; depois o 01 as remove.
    - O trabalho não commitado anterior do 01 (`corrections.py`, `test_corrections.py`, `ingest.py`,
      `cli.py`) foi integrado.
  - **Passo 7**, `data_pipeline/conference.py` (novo) e `brasileirao conference`:
    - pares football-data.org × Adão Duque (2024–2025, tolerância 0) e Adão Duque ×
      `brasileirao_dataset` (2003–2023, ±1 dia);
    - detalhe em `data/silver/conference_report.json` e divergências no `changes.jsonl`;
    - só contagens na saída e no catálogo.
  - **Qualidade** (`validation.py`): erro `finished_after_reference`, pedido pelo 06;
    `load_awarded_results`; `known_exceptions.csv` ganhou as colunas `source_name`,
    `source_match_id`, `home_goals` e `away_goals` (vazias nas 4 linhas atuais). `validate` usa o
    dia de Brasília como referência padrão.
  - **Passo 8**:
    - `catalog.md` reescrito: linha do Adão Duque, papéis da Decisão 1, composição, `match_id`,
      conferência e política 6 (W.O.);
    - os placares reais da alteração não commitada saíram (B1);
    - a linha dos escudos reflete `nao_livre`, `used: false` e marcador neutro;
    - `c1-fonte-licenciada.md` marcada "aprovada com ajustes (ADR-0008)".
- **Evidência**:
  - `.venv/Scripts/python.exe -m pytest -q`: **374 passed** (eram 204). São 170 testes novos:
    `test_license_contract.py` 15, `test_football_data_org.py` 28, `test_adaoduque.py` 16,
    `test_club_aliases.py` 78, `test_composition.py` 19, `test_conference.py` 8, mais 4 em
    `test_data_pipeline.py` e 2 em `test_corrections.py`.
  - Os testes de regressão do 06 estão cobertos:
    - `2026-10-27T00:30Z` → 26/10;
    - `2026-10-26T23:00Z` → 26/10;
    - `2018-11-11T02:30Z` → 11/11 (UTC−2);
    - partida `finished` posterior à coleta ou à referência falha.
  - `ruff check src apps tests scripts`: ok. `ruff format --check`: ok. `mypy`: sem erros em 48
    arquivos. Antes da mudança, os três já estavam verdes (204 passed), então não há erro
    preexistente a separar.
  - `brasileirao ingest` sem os arquivos da v18 sai com a mensagem de arquivos ausentes, e
    `data/silver` não muda. `brasileirao conference` sai com "nenhum par de fontes disponível".
  - Caminho de pesquisa rodado numa cópia em scratchpad, fora de `data/` do projeto:
    - 9.545 partidas de 2003 a 2026 com `match_id` único;
    - só os 2 jogos de 2009 recebem sufixo (`-r12` e `-r31`);
    - `quality_report` sem erros, com 1 aviso de 2026 como antes;
    - segunda escrita byte a byte idêntica.
- **Decisões onde o ADR deixava margem**:
  - hashes da v18 fixados em `data/reference/source_pins.json` (versionado; hashes não são dados);
  - bronze do Adão Duque copiado para `data/raw/adaoduque_kaggle/v18/`, com a pasta de entrada do
    dono separada;
  - `retrieved_at` do Adão Duque = maior mtime dos arquivos baixados;
  - football-data.org 2024–2025 baixado no mesmo `--fetch`, 3 chamadas, para a conferência;
  - atribuição do Adão Duque provisória até o C2;
  - status desconhecido e duração diferente de `REGULAR` falham, em vez de virar `scheduled`;
  - colunas novas em `known_exceptions.csv` para o placar de W.O.
- **Premissas e limitações**:
  - Nomes dos arquivos da v18 supostos iguais aos do espelho do GitHub (conferido em 2026-10-27).
  - `data/raw/adaoduque/v18/` vazio; contagens reais por temporada e fonte e a conferência
    **pendentes** (passo 9, parte real).
  - `pipeline.load_inputs` ainda lê só o manifesto do `brasileirao_dataset` (passo 10, 00/04).
    `DataInfo.sources`, workflow e `storage/schema.py` não foram tocados.
  - `zoneinfo` no Windows depende do pacote `tzdata` (instalado no `.venv`, 2026.5, mas não
    declarado no `pyproject.toml`). No Linux do CI usa a base do sistema.
  - Alterações não commitadas de outro agente, **não tocadas**: `src/brasileirao/simulation/round_review.py`
    e `tests/unit/test_round_review.py` (domínio do 02, sem handoff registrado). O `cli.py` também
    tem as mudanças do 00/02 em `simulate` e `review-rounds`, preservadas.
  - Pedido do 08 (jogo adiado como `postponed`): o football-data.org já devolve `POSTPONED`, então
    resolve com a migração. O `brasileirao_dataset` não distingue adiado.
- **Próximos responsáveis**:
  - **Dono do produto**:
    - baixar a v18 do Kaggle para `data/raw/adaoduque/v18/`;
    - rodar `brasileirao pin-adaoduque`, conferir os hashes contra o espelho e versionar
      `source_pins.json`;
    - depois rodar `brasileirao ingest --fetch` com o token no `.env`.
  - **01**:
    - rodar a ingestão real e `brasileirao conference`;
    - registrar no catálogo as contagens por temporada e fonte e as contagens da conferência;
    - remover as 2 correções redundantes;
    - confirmar os nomes de 2024–2025 da v18.
  - **00/04**: passo 10 (`DataInfo.sources`, `load_inputs` lendo `data/silver/sources.json`,
    `data_version` composto). Avaliar se `tzdata` entra no `pyproject.toml` (00/07).
  - **02**: o `match_id` mudou de formato; snapshots e revisão por rodada precisam ser regerados
    (passo 11).
  - **06**: auditar contrato, fuso, G1/G2 na ingestão e os testes novos; a conferência real entra no
    passo 12.


## Parecer do Agente 06: entrega do 01, passos 1–9 do ADR-0008 (2026-10-27)

Registrado pelo orquestrador a partir do relatório do 06, que auditou sem editar arquivos.

- **Parecer**: **aprovado com condições** para commit e push no repositório privado.
- **Evidência**:
  - **Checagens**: pytest com 374 passed; `ruff check` e `ruff format --check` sem erros; mypy sem
    erros em 48 arquivos.
  - **Regressão numa cópia**: o pipeline atual com o gold antigo continua funcionando. O `ingest` de
    publicação sem a v18 falha sem gravar nada. O `ingest --research-source brasileirao_dataset` é
    idempotente, e `simulate` e `export-web` funcionam com os IDs novos.
  - **`.gitignore`**: cobre os dados brutos e derivados das novas fontes.
  - **Arquivos versionados**: nenhum placar real nem ID da fonte.
  - **Fixtures**: marcadas `synthetic`.
  - **Token**: só no header, e o `repr` aparece mascarado.
- **Condições**:
  1. O commit leva só o escopo do 01. Ficam fora `round_review.py`, `test_round_review.py`,
     `.claude/launch.json`, `apps/web/assets/app.js` e `apps/web/assets/styles.css`, que são
     alterações paralelas sem handoff.
  2. Não rodar `simulate` nem `export-web` sobre a ingestão nova antes do passo 10 (00/04). O
     `DataInfo` ainda aponta para o `brasileirao_dataset`.
  3. Não disparar o `update-predictions.yml` antes do passo 13 (07).
- **Não bloqueantes**:
  - **N1, 00/07**: declarar `tzdata` nas dependências.
  - **N2, 01**: `validate --reference-date` com data passada agora dá erro em jogos reais.
  - **N3, 01**: o `changes.jsonl` acumula entradas repetidas a cada ingestão.
  - **N4, 01**: testes fracos (log com `extra`; teste de correção que passa sem verificar no CI).
  - **N5, 01**: `SourceManifest` sem `frozen`.
  - **N6, 01**: `compose` não confere o nome do manifesto.
  - **N7, 01**: `retrieved_at` do Adão Duque vem do mtime dos arquivos.
  - **N8, 07**: o gate deve rejeitar `sources.json` com `mode` diferente de `publication`.
  - **N9, 02**: o `match_id` novo muda a ordem dos sorteios; exige `data_version` e `model_version`
    novos.
  - **N10, 07**: passar `--season` explicitamente no workflow.
  - **N11, 00**: confirmar a menção a IDs de confrontos, sem placar, neste arquivo.


## Handoff do Agente 01: primeira ingestão real de publicação (2026-10-27)

- **O que mudou**:
  - Ingestão de publicação executada com a v18 do Adão Duque (baixada pelo orquestrador a pedido do
    dono) e o football-data.org (3 chamadas, 2024–2026, ≥ 6 s entre elas). Antes de gravar, a silver
    e o gold anteriores (pesquisa, `brasileirao_dataset`) foram copiados para fora do repositório.
  - `data/silver/` e `data/gold/matches_model.csv` (não versionados) agora vêm da composição do
    ADR-0008 (`sources.json` com `mode: publication`). `quality_report.json` regerado.
  - Testes: `tests/unit/test_adaoduque.py` ganhou o teste do cabeçalho da v18 (coluna `arrecadacao`,
    CRLF). `tests/unit/test_club_aliases.py`: comentário atualizado; a lista de 46 nomes é exatamente
    a da v18 (nenhum alias novo foi preciso). Nenhuma mudança de código de produção.
  - `data/reference/known_exceptions.csv`: nota de 2009 atualizada (erro de mando confirmado).
  - `data/reference/manual_corrections.csv` (ignorado): as 2 correções saíram como
    `manual_correction_redundant` e foram removidas; o arquivo ficou só com o cabeçalho.
  - `data/reference/source_pins.json`: hashes fixados pelo `pin-adaoduque`. O campo `note` antigo
    ("Vazio: a ingestão de publicação falha") ficou obsoleto e não voltou; a proveniência está no
    catálogo e no manifesto.
  - `docs/data-sources/catalog.md`: proveniência da v18, partidas por temporada e fonte, conferência
    com o espelho do GitHub e com as fontes de conferência, problemas de qualidade.
- **Evidência**:
  - `ingest --fetch --season 2026`: 2003–2025 `adaoduque_kaggle` (9.165 partidas), 2026
    `football_data_org` (380: 319 `finished`, 60 `scheduled`, 1 `postponed`). Total 9.545.
  - Reexecução sem `--fetch`: silver, gold, `sources.json` e manifesto idênticos por SHA-256.
  - `conference`: football-data.org × Adão Duque 2024–2025, 760 casadas e zero divergência de data,
    status, placar ou rodada; Adão Duque × brasileirao-dataset 2003–2023, 8.405 casadas e zero
    divergência.
  - `validate`: 24 temporadas, sem erros; 4 avisos `info` de exceções conhecidas (2009, 2016) e 1
    `warning` (1 jogo de 2026 adiado, sem placar, tratado como não disputado).
  - Espelho do GitHub × v18: 4 diferenças (2 placares errados na v18, 1 placar de campo × tribunal,
    1 mando invertido na v18), classificadas no catálogo; detalhe só fora do repositório.
  - pytest 393 passed; `ruff check` e `ruff format --check` sem erros; mypy sem erros em 48 arquivos.
- **Mudanças desde a última ingestão** (silver de pesquisa `838614d` × publicação, por temporada,
  mandante e visitante): nenhum placar mudou; 1 status (o adiado de 2026 passou de `scheduled` a
  `postponed`); datas: 71 (2024), 67 (2025) e 70 (2026) recuaram 1 dia (fim do dia UTC), e 30 de
  2026 mudaram mais de 1 dia (calendário). O `changes.jsonl` recebeu 9.545 `new_match` porque o
  formato do `match_id` mudou (`bds-N` → estável); é efeito único da migração.
- **Premissas e limitações**:
  - Cartões: a v18 cobre 2014–2024. 2025 e 2026 ficam sem cartões; em 2026 o desempate por cartões
    cai no sorteio com aviso (já previsto no ADR-0008).
  - As 4 diferenças da v18 seguem como na fonte. `manual_corrections.csv` não corrige mando, e o
    caso de 2005 exige decidir entre placar de campo e de tribunal.
- **Próximos responsáveis**:
  - **00**: decidir o tratamento das 4 diferenças da v18 (corrigir 2003/2004 por correção manual
    com evidência; mando de 2009; campo × tribunal em 2005) e se `manual_corrections` passa a
    aceitar troca de mando. Passo 10 com 04.
  - **02**: depois do passo 10, regerar snapshots e revisão por rodada com os IDs e a fonte novos
    (não rodei `simulate` nem `export-web`, condição 2 do 06).
  - **06**: auditar a ingestão real (passo 12) e as contagens do catálogo.


## Agente 02: diagnóstico de gols e dispersão Conway-Maxwell-Poisson (2026-10-27) — modelo adotado, snapshot pendente

Pedido do dono do produto: "inflar de forma científica o número de gols", porque o placar mais
provável de quase todos os jogos é 0×0, 1×0, 0×1 ou 1×1. Detalhes e tabelas: `validation.md`, seção
"Distribuição de gols e dispersão".

- **Diagnóstico** (fora da amostra, mesma divisão validação/teste, 2026 até 26/10):
  - O modelo **não** subestima gols. No teste 2019–2025 prevê 2,38 gols por jogo para 2,41
    observados (−1%, z = 0,9). Na validação 2013–2018 superestima (2,49 × 2,35).
  - Em 2026 fica −4% (2,55 × 2,66), mas com z = 1,3: dentro do ruído.
  - **Não há superdispersão.** A variância observada fica abaixo da prevista e a binomial negativa
    cai no limite (Poisson).
  - As caudas (5+ gols) estão **superestimadas**. Faltam 1×1, 2×1, 1×2 e totais de 2 a 3 gols, e
    sobram 0×0 e goleadas. É subdispersão.
- **Ajuste adotado**: marginais Conway-Maxwell-Poisson com média preservada (`goal_dispersion`,
  ν por máxima verossimilhança na janela de treino; ν = 1,17 para 2026).
  - Fator de escala, peso temporal, janela, taxa de nível e inflação de placares específicos foram
    testados e não passaram (tabela em `validation.md`).
  - Nenhum fator "infla" a média: a validação pediria escala 0,96.
- **O que mudou**:
  - `prediction/goals_model.py`: `goal_pmf`; `score_matrix(..., goal_dispersion=1.0)`;
    `GoalsModel.goal_dispersion`; `fit(..., goal_dispersion=False)`; `fit_goal_dispersion`. Com ν = 1
    o resultado é idêntico ao anterior.
  - `simulation/engine.py`: o sorteio de placares usa o ν do modelo.
  - `pipeline.py`: `ModelConfig.goal_dispersion`, lido de `model_config.json` (ausente = `false`).
  - `storage/schema.py` (**04**): campo novo e opcional `ModelInfo.goal_dispersion: float = 1.0`.
    Snapshots antigos continuam válidos. O `SNAPSHOT_SCHEMA_VERSION` não mudou.
  - `config.py` (**00**): `MODEL_VERSION` = `cmp-elo-ad-0.2.0`.
  - `validation/backtest.py` e `validation/report.py` (**06**):
    - métricas de partidas com `score_log_loss` e `total_goals_log_loss`;
    - `goal_distribution_diagnostic` (previsto × observado);
    - variante de temporada `goal_dispersion`;
    - regra `select_goal_dispersion`;
    - seções `goal_distribution` e `season_simulation.goal_dispersion` no relatório.
  - `data/gold/model_config.json`: `goal_dispersion: true`.
  - `data/gold/backtest_report.json`: regerado sobre os dados do snapshot publicado. Reproduz as
    seções anteriores sem diferença e acrescenta as novas. O rótulo `model_version` foi trocado à mão
    para `cmp-elo-ad-0.2.0`, porque o backtest rodou antes da troca da constante. Os números são do
    mesmo código.
  - Docs: `model.md` (método e "por que o placar mais provável é baixo") e `validation.md` (seção
    nova, só acrescentada).
  - Testes: `tests/unit/test_goal_dispersion.py`, 18 testes com dados synthetic.
- **Evidência**:
  - `python -m brasileirao.cli backtest` (2.000 simulações, semente 7): `goal_dispersion.selected =
    true`.
  - Validação: log loss 1X2 1,01324 → 1,01303; placar exato 2,72522 → 2,72375; total 1,79554 →
    1,79575; posição final 2,2614 → 2,2612.
  - Teste: 1X2 1,02133 → 1,02093, Brier 0,61260 → 0,61241, RPS 0,20775 → 0,20768, placar 2,73797 →
    2,73443, total 1,78224 → 1,78140.
  - Nível de temporada com 10.000 simulações, duas sementes: diferença de −0,002 na validação e
    +0,002 no teste, com erros-padrão de 0,002 a 0,003 (ruído).
  - Simulação de 100 mil temporadas sem gravar: ~20 s → ~24 s. A média de gols simulada não muda
    (2,57) e a variância cai de 2,63 para 2,40.
  - Checagens: `pytest -q` com 393 passed; `ruff check .` e `ruff format --check` sem erros; `mypy
    src` sem erros.
- **Premissas e limitações**:
  - O ν é global (o mesmo para mandante e visitante, sem variar por jogo) e é estimado com médias e ρ
    fixos.
  - O ganho em 1X2 é pequeno (−0,0004 no teste). O ganho claro é no placar exato e no total de
    gols.
  - O placar mais provável continua baixo e fica **mais vezes** 1×1: nos 61 jogos restantes de 2026,
    31 → 43. Isso é correto estatisticamente. A queixa do dono se resolve na apresentação, não no
    modelo.
  - **Snapshot de 2026-10-26 não regerado e `export-web` não rodado.** Durante a sessão o 01 gravou o
    gold de publicação do ADR-0008, e a condição 2 do parecer do 06 proíbe `simulate`/`export-web`
    sobre ele antes do passo 10. O gold antigo de pesquisa ficou fora do repositório. O
    `apps/web/data/` continua com o snapshot `poisson-elo-ad-0.1.0`.
  - **Achado para 06/00**: o mesmo backtest sobre o gold de publicação (mesmos placares, `match_id` e
    datas novos) inverteu, só pela ordem dos sorteios com 2.000 simulações, a escolha dinâmico × fixo
    (validação 2,2708 × 2,2538). A dispersão falharia a terceira condição, e a origem móvel mudaria.
    Esse relatório não foi adotado (cópia fora do repositório). As decisões de temporada estão no
    nível do ruído de Monte Carlo.
- **Próximos responsáveis**:
  - **06**:
    - auditar `goal_pmf` (inversão da média por grade), a regra `select_goal_dispersion` e as
      métricas novas do backtest;
    - definir o número de simulações ou checkpoints das escolhas de temporada (dinâmico × fixo,
      inflação, incerteza, dispersão) para que não dependam da ordem dos IDs, antes de rerodar o
      `backtest` sobre o gold de publicação.
  - **00/04**:
    - passo 10 do ADR-0008;
    - aceitar o campo `ModelInfo.goal_dispersion` (opcional) e a nova `MODEL_VERSION`;
    - decidir se o `backtest` é rerodado no gold novo antes do passo 11.
  - **02** (depois do passo 10 e do parecer do 06):
    - `python -m brasileirao.cli simulate --season 2026 --reference-date 2026-10-26` (semente 2026,
      100 mil, padrão de config);
    - `python -m brasileirao.cli export-web --season 2026`, que leva o `metrics.json` com as seções
      novas;
    - revisão por rodada.
  - **05/08**:
    - nada é obrigatório: `model.goal_dispersion` é opcional e a nota de versão do rodapé já mostra
      `model_version`;
    - para o pedido do dono, sugestão de apresentação: mostrar os 3 placares mais prováveis com
      probabilidade, a chance de Mais de 2,5 gols ou os gols esperados (já no snapshot) em vez de só a
      moda. A probabilidade da moda fica entre 11% e 14%;
    - os 3 placares mais prováveis e Mais de 2,5 exigem um campo novo no snapshot. Pedir ao 02/04.
  - **08A**: os insights publicados citam `poisson-elo-ad-0.1.0`. O próximo snapshot vem com a versão
    nova.


## Agente 02: 3 placares mais prováveis e chance de 3+ gols por jogo (2026-10-27) — handoff de schema ao 04

Pedido do dono do produto: mostrar na página de jogos os 3 placares mais prováveis e a chance de 3
ou mais gols, no lugar do placar mais provável.

- **O que mudou**:
  - `storage/schema.py` (**04**): modelo novo `ScoreProbability` (`home_goals: int`,
    `away_goals: int`, `probability: float`). Em `MatchPrediction` entram dois campos opcionais:
    - `top_scores: list[ScoreProbability] | None = None`;
    - `p_three_plus_goals: float | None = None`.

    Snapshots antigos continuam válidos (`null`). O `SNAPSHOT_SCHEMA_VERSION` não mudou.
  - `prediction/goals_model.py`: funções puras `top_scores(matrix, n_scores=3)` e
    `total_goals_at_least(matrix, minimum_goals)`. A ordem é decrescente de probabilidade. Em empate
    exato, prevalece a ordem da matriz (menos gols do mandante, depois do visitante), a mesma do
    `argmax`.
  - `pipeline.py` (`_match_predictions`): os campos saem da mesma matriz de `p_home`/`p_draw`/`p_away`,
    e o 1X2 agora é calculado direto dessa matriz.
    - `most_likely_score` continua no snapshot e é igual a `top_scores[0]`.
    - Jogos encerrados ficam com `null`.
  - `docs/methodology/model.md`: tabela com os campos por partida.
  - Testes:
    - `tests/unit/test_top_scores.py` (9): P(≥3) = 1 − P(0) − P(1) − P(2), ordem, desempate, coerência
      com o `argmax` e schema antigo válido;
    - `tests/integration/test_match_score_fields.py` (6): snapshot synthetic com dispersão, 3 placares
      por jogo restante, `most_likely_score` igual a `top_scores[0]`, soma < 1 e `null` em encerrados.
- **Exemplo ilustrativo** (synthetic: 1,45 × 1,05 gols esperados, ρ = 0,02, ν = 1,17; não é jogo
  real):

  ```json
  "top_scores": [{"home_goals": 1, "away_goals": 1, "probability": 0.134},
                 {"home_goals": 1, "away_goals": 0, "probability": 0.121},
                 {"home_goals": 2, "away_goals": 1, "probability": 0.101}],
  "p_three_plus_goals": 0.46
  ```

- **Evidência**: `pytest -q` com 408 passed; `ruff check .` e `ruff format --check` sem erros; `mypy
  src` sem erros.
- **Premissas e limitações**:
  - O snapshot não foi regerado. Continua valendo a condição 2 do parecer do 06 (nada de
    `simulate`/`export-web` no gold de publicação antes do passo 10), então o `apps/web/data/` segue
    sem os campos.
  - Para conferir o layout, foi gerada uma amostra fora do repositório, sem rodar `simulate` nem ler
    o gold novo. Ela usa só as partidas restantes do snapshot publicado de 2026-10-26, com os gols
    esperados e o ρ do próprio snapshot e o ν da janela 2016–2025 do relatório sobre os mesmos dados.
    O resultado é a matriz do `cmp-elo-ad-0.2.0`. Nos 61 jogos, P(3+) vai de 0,41 a 0,75 (média 0,48).
- **Próximos responsáveis**:
  - **04**: aceitar `ScoreProbability`, `top_scores` e `p_three_plus_goals`. A API já serializa o
    `MatchPrediction` inteiro, então não há mudança de rota.
  - **05/08**: na página de jogos, trocar o placar mais provável por `top_scores` (3 placares com
    probabilidade) e `p_three_plus_goals`, tratando `null` em snapshots antigos. As probabilidades
    dos 3 placares não somam 100%.
  - **02**: regerar o snapshot e rodar `export-web` depois do passo 10 e do parecer do 06 (ver seção
    anterior).
  - **06**: auditar os testes e a regra de desempate.

## Agente 08: bolinhas por clube e placares na página de jogos (D-032, 2026-10-27)

- **O que mudou**: `apps/web/assets/app.js` e `styles.css`. O mosaico da home usa a bolinha de cada clube
  (`CLUB_DOTS`, especificação do dono do produto, D-032) em vez da cor da disputa; a legenda usa a mesma
  bolinha e deixou de quebrar nomes. Cada jogo da página de jogos mostra os 3 placares mais prováveis e a
  chance de 3 gols ou mais (`top_scores`, `p_three_plus_goals`, entregues pelo Agente 02), no lugar do
  placar mais provável; sem esses campos, a página volta ao formato anterior.
- **Evidência**: navegador do app em 1280 px e 375 px, temas claro e escuro: as 20 bolinhas conferidas em
  tamanho ampliado; páginas da home sem rolagem horizontal. Os placares foram conferidos numa cópia do site
  fora do repositório, com a amostra do 02 mesclada (61 jogos); `apps/web/data/` não foi alterado.
- **Pendência**: os placares só aparecem no site quando o 02 regerar o snapshot e exportar, depois da
  liberação do gold novo (condição 2 do parecer do 06). Flamengo e Vitória têm bolinhas iguais pela
  especificação; diferenciar é decisão do dono do produto.


## Agente 00: passo 10 do ADR-0008, snapshot com várias fontes e gate G1–G5 (2026-10-27) — implementado, revisão do 04 e auditoria do 06 pendentes

Feito numa worktree isolada a partir de `bd68933` (branch `worktree-agent-a269986379fe0e877`,
commit `bbf2a92`), sem push e sem tocar `data/` da pasta principal.

- **O que mudou**:
  - **Contrato do snapshot** (`storage/schema.py`, interface do 00; `SNAPSHOT_SCHEMA_VERSION` 1.1 → 1.2):
    - `DataSourceInfo` novo: `source_name`, `origin`, `version`, `seasons`, `retrieved_at`,
      `license_status`, `allowed_uses`, `attribution` (texto exato do manifesto), `license_name`, `terms_url`;
    - `DataInfo` ganha `sources: list[DataSourceInfo]` e `composition_mode` (`publication`/`research`).
      `source` (nomes unidos com " + "), `version` (composta, `<fonte>@<versão>+...`, que vira o
      `data_version` do SQLite e da revisão por rodada) e `license_status` (o mais restritivo,
      **validado** contra as fontes quando há `composition_mode`) continuam;
    - `retrieved_at` = coleta mais recente entre as fontes;
    - leitura tolerante: payload sem `sources` (schema ≤ 1.1) ganha uma entrada única derivada dos
      campos legados, **sem temporadas** e com `composition_mode` nulo, e por isso reprova no G3.
  - **`brasileirao.provenance`** (novo, 00): lê `data/silver/sources.json`, confere cada manifesto
    listado (existe, SHA-256 igual ao da composição, nome e versão iguais) e monta o `DataInfo`.
    `ProvenanceError` com mensagem clara se faltar `sources.json`, se o modo for desconhecido ou se
    um manifesto mudou ou sumiu.
  - **`pipeline.load_inputs(season, mode=publication)`**: sai `latest_raw_dir('brasileirao_dataset')`
    (condição 2 do 06, linhas 95 e 379 antigas). Em modo publicação falha com composição ausente,
    `mode != publication` (N8) ou gold com linha fora da composição (G1). `run_season_snapshots` e
    `run_round_review` recebem `mode`.
  - **CLI**: `simulate --research` e `review-rounds --research` (só pesquisa local; o snapshot leva
    o aviso "Composição de PESQUISA ... nunca publicável" em `data.warnings`). Sem a opção, o padrão
    é publicação. `ProvenanceError` vira `SystemExit` sem salvar snapshot.
  - **Gate** `brasileirao.publication_gate` (novo) e comando `brasileirao publication-gate`
    (`--gold`, `--composition`, `--predictions`, `--artifact-dir`; código de saída 1 se reprovar):
    - G1: modo da composição; linha do gold de fonte fora da composição, sem `public_display_derived`
      ou licença não publicável, ou de fonte diferente da composição da temporada; temporada sem fonte;
    - G2: correção manual sem URL `http(s)` e data;
    - G3: `data.composition_mode`, `data.license_status` publicável, `data.sources` cobrindo
      `model.training_seasons` e a temporada exibida;
    - G4: atribuição de cada fonte `licensed_with_attribution` presente em `data.sources` **e** no
      texto visível dos `*.html` do artefato (marcação removida, entidades resolvidas);
    - G5: nenhum `*.sqlite`, `*.sqlite3`, `*.db`, `*.csv`, `*.parquet`, `*.jsonl`, `*.env`, nem pasta
      `raw/`, `silver/`, `gold/`, `snapshots/` ou `editorial/` no artefato.
    - As mensagens levam só contagens, nomes de fonte e até 5 `match_id`, sem placar.
  - **Export e API**: `predictions.json` e `GET /api/seasons/{s}/predictions` passam a levar
    `data.sources` com a atribuição exata (vem do modelo; `export_static_api` e `apps/api/main.py`
    não precisaram mudar).
  - **N1**: `tzdata>=2024.1` nas dependências do `pyproject.toml` (sem marcador de plataforma, para
    imagens Linux sem base de fusos).
- **Evidência**:
  - `pytest -q`: **431 passed** (eram 374 em `bd68933` nesta worktree; 57 novos:
    `tests/unit/test_provenance.py` 22, `tests/unit/test_publication_gate.py` 27,
    `tests/integration/test_multi_source_pipeline.py` 8). Fixtures em `tests/fixtures/provenance.py`,
    marcadas como sintéticas; usam os nomes de fonte e os textos de atribuição reais (contrato), com
    origem, versões e temporadas 2030–2032 sintéticas.
  - `ruff check src apps tests scripts` e `ruff format --check`: sem erros. `mypy`: sem erros em 50 arquivos.
  - Fumaça numa **cópia** de `data/silver`, `data/gold`, `data/raw/adaoduque_kaggle` e
    `data/raw/football_data_org` no scratchpad, com `BRASILEIRAO_ROOT` apontando para ela:
    - `load_inputs(2026)`: 2 fontes, `adaoduque_kaggle` (`kaggle-v18`, 23 temporadas, 2003–2025) e
      `football_data_org` (`v4-20261027T205022Z`, 2026), as duas `licensed_with_attribution`; G1 passou
      sobre o gold real;
    - `data_version` = `adaoduque_kaggle@kaggle-v18+football_data_org@v4-20261027T205022Z`;
    - `simulate --simulations 300` (só fumaça; números não usados nem registrados): snapshot com
      `schema_version` 1.2, export com as duas atribuições exatas em `data.sources`;
    - `publication-gate`: G1, G2, G3 e G5 aprovados; **G4 reprovado** (as duas atribuições ausentes do
      HTML), como esperado até o rodapé existir. `check_g5_artifact(apps/web)` da worktree: sem achados.
- **Premissas e limitações**:
  - G4 procura a atribuição no HTML estático. Texto montado só por JavaScript não conta: o rodapé tem
    de estar no `index.html` (ou outro `*.html` do artefato).
  - O gate confia no `sources.json` para os usos e a licença de cada fonte; quem confere os manifestos
    contra a composição é o `load_inputs` (SHA-256). O 07 pode chamar os dois no workflow.
  - `MODEL_VERSION` **não** mudou: é do 02, no passo 11 (N9).
  - Snapshots antigos (1 a 29, Sofascore) continuam legíveis, mas reprovam no G3 por não terem temporadas.
  - A atribuição do Adão Duque é a provisória do manifesto (C2 pendente com o 08 e o dono).
- **Conflitos prováveis com a sessão paralela do dono** (sem commit, na pasta principal): ela mexe
  em `goal_dispersion` em `pipeline.py` (linhas 77, 91, 147 e 264 da base) e em `ModelInfo` no
  `schema.py`. Os trechos alterados aqui (imports, `latest_raw_dir`, `load_inputs`,
  `run_season_snapshots`, `run_round_review` e `DataInfo`) não se sobrepõem: o merge deve ser
  automático. Semanticamente, `goal_dispersion` muda o modelo e reforça a necessidade de
  `model_version` novo (passo 11).
- **Próximos responsáveis**:
  - **04**: revisar `storage/schema.py` (`DataSourceInfo`, leitura tolerante) e a API. Avaliar se
    `GET /api/seasons` ou um endpoint próprio deve expor as fontes, e se o SQLite precisa de uma
    coluna de modo ou de licença para filtrar snapshots de pesquisa (hoje só pelo payload).
  - **02 (passo 11)**: regenerar snapshots e revisão por rodada com `simulate`/`review-rounds` no modo
    publicação. `model_version` novo (N9, `goal_dispersion`) e `data_version` composto já saem do
    `load_inputs`. A história de 2026 é reconstruída e identificada como reconstrução.
  - **05/08 (G4, C2)**: rodapé no `index.html` com o texto exato de cada `data.sources[].attribution`
    (`Football data provided by the Football-Data.org API` e o texto do Adão Duque aprovado no C2).
    Em `apps/web/assets/app.js:766`:
    - "Uso restrito a pesquisa local até a licença ser verificada" fica errado para
      `licensed_with_attribution`;
    - `data.version.slice(0, 12)` corta a versão composta;
    - o ideal é listar `data.sources`.
    O 00 não editou `apps/web`.
  - **07 (passo 13)**: no `update-predictions.yml`, chamar `brasileirao publication-gate --season <s>
    --artifact-dir <pasta do artefato>` depois do `export-web` e antes do upload. Se sair com código ≠ 0,
    não publica. Passar `--season` explícito (N10).
  - **06**: auditar o contrato 1.2, a leitura tolerante, as regras do gate e os testes novos.

## Agente 04: revisão do passo 10 do ADR-0008, storage e API (2026-10-27) — aprovado com ajustes, auditoria do 06 pendente

- **O que mudou** (na mesma branch da worktree):
  - `storage/snapshots.py`: colunas `composition_mode` e `license_status` em `snapshots` e `round_reviews`,
    com migração idempotente (`ALTER TABLE` só se faltar a coluna; preenchimento por `json_extract` do
    payload só onde `license_status` é nulo) e índices `idx_snapshots_publication` e
    `idx_round_reviews_publication`. `SnapshotStore(path, include_research=False)`: por padrão
    `list_records`, `latest`, `latest_per_reference_date` e `latest_round_review` só veem
    `composition_mode = 'publication'` com licença publicável. Com isso a API, o `probability-history`,
    o `export_static_api` e o gerador de insights ignoram snapshots de pesquisa e os legados (≤ 1.1).
    `load(snapshot_id)` continua sem filtro.
  - `RoundReview` ganha `composition_mode` e `license_status` (opcionais); `ROUND_REVIEW_SCHEMA_VERSION`
    1.0 → 1.1 (aditivo; o 05 não precisa mudar).
  - `provenance.load_data_info`: em modo pesquisa o snapshot sai `composition_mode = research` mesmo sobre
    composição de publicação. Antes, `simulate --research` pulava o G1 e gravava o snapshot como `publication`
    (reproduzido na fumaça: snapshot 32). `RESEARCH_WARNING` reescrito para cobrir os dois casos.
  - CLI: `simulate --research` e `review-rounds --research` não regeneram `apps/web/data`.
  - Testes: `tests/integration/test_snapshot_visibility.py` (16). Os testes antigos com `DataInfo` sintético
    sem modo usam `include_research=True`.
- **Evidência**: `pytest -q` 447 passed; `ruff check`, `ruff format --check` e `mypy` (pacote, mais
  `apps/api/main.py`) sem erros. Fumaça numa cópia do `snapshots.sqlite` real (30 snapshots 1.0/1.1, 5 revisões),
  `BRASILEIRAO_ROOT` no scratchpad: todos os 30 payloads validam no schema 1.2 (uma fonte, sem temporadas); a migração
  preencheu `research_only_unverified` nos 30 e deixou as 5 revisões sem modo; a API respondeu `[]` em `/api/seasons`
  e 404 em `/predictions`. Depois de `simulate --simulations 300` (fumaça, números não usados): 1 snapshot de
  publicação, `data.sources` com as duas atribuições, `probability-history` com 1 data, export sem caminho local.
- **Premissas e limitações**: até o passo 11, a API e o export da pasta principal ficam vazios (os 30 snapshots
  são `research_only_unverified`); é o comportamento pedido pelo ADR-0008. Não criei `/api/sources`: `data.sources`
  já sai em `/predictions` e no `predictions.json`, e o G4 exige o texto no HTML. As revisões por rodada antigas
  ficam ocultas até o 02 regerar com `review-rounds`.
- **Próximos responsáveis**: **02** (passo 11) regera snapshots e revisão no modo publicação; **06** audita a
  migração e o filtro; **05** pode ler `composition_mode` e `license_status` em `rounds.json`.

## Agente 08: textos de fonte, atribuição e licença, condição C2 (2026-10-27) — texto decidido (D-033), implementação do 05 pendente

- **O que mudou**: só documentação. `docs/brand/BRAND_DECISIONS.md` ganhou D-033, a questão Q18, uma linha no
  "Estado atual" e a seção "Textos de fonte, atribuição e licença (D-033)", com os trechos exatos (antes → depois)
  para `apps/web/index.html` (rodapé) e `apps/web/assets/app.js` (seção "Dados" de "Como calculamos" e versão dos
  dados). O 08 não editou `apps/web`, código nem manifestos. Nada foi commitado.
- **Decisão**: D-033, do Agente 08 sob D-022. A atribuição do Adão Duque que estava provisória em `adaoduque.py`
  passa a ser a final, **sem mudar o texto**, para não mexer no manifesto nem no `sources.json`.
- **Evidência e critérios**:
  - As duas atribuições do rodapé são cópias literais de `AdaoDuqueSource.attribution` e
    `FootballDataOrgSource.attribution`, dentro de `<a>` que envolvem o texto inteiro. Pela regra de
    `publication_gate._visible_text` (tag vira espaço, entidades resolvidas, espaços juntados), o texto visível
    contém as duas strings exatas. É o mesmo caso de `test_g4_accepts_attribution_split_by_markup`. **Não
    rodei o gate**: o 08 não tem execução neste ambiente. Quem confere é o 05/06 (abaixo).
  - Afirmações conferidas contra o ADR-0008 (temporadas por fonte, sem fallback, sem redistribuição, G5) e
    contra `c1-fonte-licenciada.md` (cláusula 7.1, GPL-2 no Kaggle v18). URL da GPL-2.0 conferida por busca em
    2026-10-27 (página oficial da GNU). Nada sobre conferência com a CBF nem sobre exatidão dos dados.
  - Tom: `docs/storytelling/CONTENT_GUIDELINES.md` (frases curtas, sem "IA" na vitrine, sem promessa).
- **Premissas e limitações**:
  - O rodapé é estático. Se um manifesto mudar o texto de `attribution`, o `index.html` tem de mudar junto, e o
    G4 reprova até isso acontecer (comportamento desejado).
  - "Jogos de 2026 em diante" segue verdadeiro enquanto a precedência da Decisão 1 do ADR-0008 valer.
  - O `license_notes` do Adão Duque ainda diz "Texto de atribuição provisório até a aprovação do C2". Não
    afeta o gate. Mudá-lo altera o manifesto e o SHA-256 da composição, então fica para a próxima ingestão.
- **Próximos responsáveis**:
  - **05**: aplicar os trechos da seção D-033 em `index.html`, `app.js` (troca da linha da seção "Dados",
    funções `isPublishable`, `seasonRange`, `sourceItem` e constantes) e `styles.css`
    (`code.data-version { overflow-wrap: anywhere; word-break: break-word; }`). Conferir em 375 px e 1280 px,
    claro e escuro, sem rolagem horizontal. Rodar `check_g4_attribution` contra o `index.html` novo com um
    `predictions.json` de publicação (ou o `publication-gate` completo na fumaça do 00) e registrar o resultado.
  - **06**: auditar o G4 com o HTML novo, o contraste dos links do rodapé e a ausência de afirmações sem
    evidência.
  - **01**: na próxima ingestão, tirar "provisório até a aprovação do C2" do `license_notes` de `adaoduque.py`.
  - **03**: confirmar o desempate por cartões com cobertura zero em 2026. Depois disso, o 08 revisa a frase
    "os critérios de cartões usam apenas jogos já disputados" em "Limitações".
  - **00**: registrar se D-033 (sob D-022) cumpre a pendência 4 do ADR-0008 ou se o dono dá o OK explícito (Q18).
    Atualizar o item 6 de `docs/architecture/deploy.md` quando o 05 implementar.
- **Decisões pendentes do dono do produto**: só revisar D-033 depois, como em D-022 (Q18). As pendências 2
  (aceitar os riscos) e 6 (domínio) do ADR-0008 continuam só dele e não são cobertas por este texto.

## Agente 05: implementação de D-033 (textos de fonte, atribuição e licença) (2026-10-28) — implementado, aguarda auditoria do 06

- **O que mudou**: `apps/web/index.html` (rodapé: as duas atribuições exatas, aviso de projeto independente),
  `apps/web/assets/app.js` (`renderMethodology`: lista de `data.sources`, versão composta inteira, aviso para dados
  não publicáveis; `PUBLISHABLE_LICENSES`, `LICENSE_LABELS`, `SOURCE_LINKS`, `isPublishable`, `seasonRange`,
  `sourceItem`) e `apps/web/assets/styles.css` (`code.data-version`). Trechos conforme a seção D-033 de
  `docs/brand/BRAND_DECISIONS.md`, com um acréscimo: `dataSources(data)` monta um item legado a partir de
  `data.source` quando o snapshot não tem `sources`, para snapshots antigos do export estático.
- **Evidência**:
  - G4: `check_g4_attribution` com o `predictions.json` de publicação da fumaça do 00/04 (scratchpad, fora do repo)
    sobre o `index.html` novo: 0 achados; sobre o `index.html` do `origin/main`: 2 achados (as duas atribuições
    ausentes). As atribuições exigidas pelo snapshot são iguais a `AdaoDuqueSource.attribution` e
    `FootballDataOrgSource.attribution`. `publication-gate` completo (gold, `sources.json` e predictions da fumaça,
    `--artifact-dir apps/web` da worktree): "gate de publicação: aprovado (0 achados)".
  - Visual (Chrome headless, iframe de 375 px e 1280 px, temas claro e escuro, rotas metodologia e início, snapshot
    com `sources` e cópia legada sem `sources`/`composition_mode`): sem rolagem horizontal, nenhum elemento além da
    largura, console sem erros nem avisos nas 16 combinações. Snapshot de publicação não mostra o aviso de pesquisa;
    o legado mostra. Capturas no scratchpad da sessão (`a05_d033/shots`).
  - `pytest`: 481 passed; `ruff check src tests apps`: ok; `mypy src apps`: sem erros.
- **Premissas e limitações**: navegação por teclado e leitor de tela (pronúncia do `lang="en"`) não foram testados;
  contraste dos links do rodapé não foi medido (cores herdadas, sem mudança de token). No snapshot legado o item
  diz "Temporadas usadas: temporadas não informadas" (texto do 08 para `seasons` ausente).
- **Próximos responsáveis**: **06** auditar G4 e contraste dos links do rodapé; **00** atualizar o item 6 de
  `docs/architecture/deploy.md` e registrar Q18; **08** revisar o texto do item legado se quiser.

## Agente 07: passo 13 do ADR-0008, workflow `publish-site.yml` sem repositório de estado (2026-10-28) — implementado, nunca executado no GitHub; confirmação do 00 e auditoria do 06 pendentes

Branch `deploy/publish-site` (a partir de `origin/main` `e2eefae`), enviada ao repositório privado; sem merge.

- **O que mudou**:
  - `.github/workflows/publish-site.yml` (novo) e cópia em `infrastructure/github-workflows/`: reconstrução
    completa a cada execução (download da v18 do Adão Duque com SHA-256 → `ingest --fetch` → `validate` →
    `simulate --history-from-round 1` → `review-rounds` → `export-web` → `publication-gate` → checagens do
    artefato → Pages). Diário às 09:00 UTC e `workflow_dispatch`; só na `main`; `contents: read`, e
    `pages: write`/`id-token: write` só no deploy; `concurrency`; token só no passo de ingestão. Interruptor
    `vars.PUBLISH_ENABLED == 'true'` para agendamento, upload e deploy; sem ele, o dispatch é ensaio.
  - `update-predictions.yml` **removido** (as duas cópias): enviava o SQLite como artefato (Decisão 3).
  - `ci.yml`: `permissions: contents: read`, `persist-credentials: false`, `concurrency`, `timeout-minutes`,
    `ruff` também sobre `infrastructure/`. Continua sem segredos e sem dados reais.
  - `infrastructure/scripts/fetch_adaoduque_v18.py`: baixa o zip público do Kaggle, extrai só os arquivos
    fixados em `source_pins.json` e falha com hash divergente.
  - `infrastructure/scripts/check_site_artifact.py`: itens 5, 6 e 8 do ADR-0007 que o `publication-gate` não
    cobre (JSON obrigatórios, `model_version`/`data_version` coerentes, `rounds.data_until`, histórico sem data
    futura, escudos não livres, `reference_date` não regressiva contra o site no ar).
  - Testes (handoff ao 06): `tests/unit/test_workflows.py` (cópias iguais; workflow com segredo sem
    `pull_request`; nenhum upload de SQLite/CSV/`data/`; deploy atrás do interruptor; gate com `--season`;
    token num passo só) e `tests/unit/test_fetch_adaoduque_script.py` (zip sintético, sem rede).
  - `docs/architecture/deploy.md`: runbook, tempos, rollback e riscos. ADR-0008: **adendo proposto** à
    Decisão 3 (sem repositório de estado nem `STATE_REPO_TOKEN`), aguardando o 00.
- **Evidência**:
  - Reconstrução do zero numa cópia dos dados reais (código de `e44ea6a`; `e2eefae` não muda `src/`):
    `ingest` 3 s, `validate` 2 s, `simulate` 379 s (31 pontos × 10 mil + atual × 100 mil), `review-rounds`
    1.231 s (20 mil), export e gates ~10 s. Total ~27 min locais; estimativa no runner 30–45 min.
  - `publication-gate` sobre o artefato montado como no workflow: **aprovado (0 achados)**;
    `check_site_artifact.py`: aprovado (0 achados; 32 pontos no histórico, 33 visões). Artefato: 40 arquivos,
    2,4 MB, sem SQLite nem CSV.
  - Reexecução de um ponto do histórico: probabilidades de título e rebaixamento idênticas; demais números
    com diferença máxima de 5e-13.
  - `fetch_adaoduque_v18.py`: download real em 2026-10-27, sem login, hashes iguais aos fixados; com hash
    adulterado, sai com código 1 e não grava nada.
  - `actionlint` 1.7.12: sem achados nos 2 workflows. `pytest -q`: 492 passed. `ruff check`,
    `ruff format --check` e `mypy` (50 arquivos; e `--strict` nos 2 scripts): sem erros.
- **Premissas e limitações**:
  - Nunca rodou no GitHub (C5 pendente). O tempo no runner é estimativa.
  - Toda a história publicada é reconstrução com o modelo do dia; não há campo "reconstrução" no schema.
  - Sem `insights.json` no site (nenhum job aprova insight, D-026).
  - Temporada fixa em `2026` no workflow (N10); a troca de temporada é uma linha (`SEASON`) ou a entrada do
    dispatch.
  - Agendamentos em repositório público são desativados após 60 dias sem commit (a verificar).
- **Próximos responsáveis**:
  - **00**: confirmar ou recusar o adendo da Decisão 3; se confirmar, atualizar R12 em `risks.md` e o item 4
    do ADR-0007; revisar e mergear a branch.
  - **06**: auditar o workflow, os scripts e os testes novos; N8 e N10 estão cobertos (gate com `--season`
    explícito; `load_inputs` e o G1 rejeitam `mode != publication`); acompanhar o ensaio C5.
  - **08/05**: dizer na interface que a evolução das probabilidades é recalculada com o modelo atual.
  - **Dono do produto**: os passos da seção "O que o dono do produto faz" abaixo.

### O que o dono do produto faz (cliques no GitHub, `VitorBSP/aindada`)

1. Agora: Settings → Secrets and variables → Actions → aba Secrets → New repository secret → nome
   `FOOTBALL_DATA_ORG_TOKEN`, valor da chave.
2. Depois do merge da branch na `main`: Actions → publish-site → Run workflow (ensaio C5, ~40 min; no
   repositório privado consome minutos da cota gratuita).
3. Depois do parecer final 00/06: Settings → General → Danger Zone → Change visibility → Public.
4. Settings → Pages → Build and deployment → Source → **GitHub Actions**.
5. Settings → Secrets and variables → Actions → aba Variables → New repository variable → nome
   `PUBLISH_ENABLED`, valor `true`.
6. Actions → publish-site → Run workflow (primeira publicação, sem esperar as 09:00 UTC).

Rollback: Settings → Pages → Unpublish site (tira do ar) e `PUBLISH_ENABLED` = `false` (para o agendamento).

## Agente 00: adendo da Decisão 3, revisão do `publish-site.yml`, Q18 e parecer de publicação (2026-10-28) — publicação **não aprovada**; ensaio C5 liberado

Feito na branch `deploy/publish-site`, sobre `f4c3837` do 07. Só documentação: o 00 não mudou código, workflow,
scripts nem testes, para não alterar o que o 06 está auditando em paralelo. Sem merge no `main` e sem mudar
configurações do repositório.

- **O que mudou**:
  - `docs/decisions/ADR-0008-fontes-licenciadas-c1.md`:
    - adendo do 07 **confirmado com ajustes** ("Decisão do 00 sobre o adendo"); aviso de substituição na Decisão 3;
      passo 13 atualizado;
    - pendência 3 reduzida a um segredo; pendências 4 e 5 registradas como resolvidas ("Registro do 00 sobre as
      pendências 4 e 5").
  - `docs/decisions/ADR-0007-deploy-estatico-github-pages.md`: adendo de 2026-10-28 que muda os itens 2, 4, 8 e 9, o
    sentido de "conferência com a CBF" no C1 e a consequência dos 60 dias.
  - `docs/project/risks.md`: R11 vira risco aceito, sem keepalive; R12 encerrado; R17 (endpoint do Kaggle) e R18
    (história reconstruída) novos.
  - `docs/brand/BRAND_DECISIONS.md`: Q18 com o enquadramento do 00.
- **Decisões**:
  1. **Adendo da Decisão 3: confirmado.** Não há repositório de estado nem `STATE_REPO_TOKEN`. Três ajustes:
     - **ajuste 1, bloqueia:** a reconstrução é identificada nos dados e na interface. Cada ponto de
       `probability-history` ganha `generated_at`, `model_version` e `reconstructed`, e `seasons.json` ganha
       `history_mode` (`reconstructed`/`recorded`). É aditivo, e o schema do snapshot não muda. O 00 implementa
       depois da auditoria do 06; o 08 escreve o texto e o 05 o implementa;
     - **ajuste 2, não bloqueia:** o resumo de cada execução registra as versões e o SHA-256 dos JSON do export;
     - **ajuste 3, bloqueia ligar `PUBLISH_ENABLED`:** `LIVE_URL` deixa de depender de
       `github.event.repository.name`, que pode vir vazio no `schedule` (a verificar). Hoje isso faria a checagem de
       não regressão ser pulada em silêncio em toda execução agendada.
     Um `MODEL_VERSION` novo passa a ser registrado em `validation.md` como recálculo da história publicada.
  2. **Revisão do `publish-site.yml`: aprovado do ponto de vista de arquitetura, com o ajuste 3.**
     - Diário às 09:00 UTC (06:00 em Brasília): ok, porque os jogos noturnos terminam por volta das 02:30 UTC e o
       Brasil está sem horário de verão.
     - `SEASON` fixa em 2026: ok. Trocar de temporada exige o TOML do 03 e a releitura dos termos (R14), e esse
       commit também renova o prazo de 60 dias.
     - Insights fora do site: ok (D-026). A home fica sem manchete.
     - Permissões, `concurrency`, interruptor, segredo num passo só e `persist-credentials: false`: ok.
     - 60 dias sem atividade: **risco aceito, sem keepalive**. Um keepalive exigiria `contents: write` ou
       `actions: write` no workflow que usa o segredo.
     - Sugestão ao 07, não bloqueia: tirar o cron do minuto 0 (por exemplo, `17 9 * * *`), porque o GitHub atrasa ou
       pula execuções agendadas na virada da hora (a verificar).
  3. **Q18: D-033 cumpre a pendência 4 do ADR-0008.** A Q18 fica aberta só como revisão posterior do dono.
  4. **Pendência 5 (CBF): decidida pelo 00.** Nenhum programa lê o site da CBF; quem confere é o 01, com evidência
     pontual nas divergências; ler os termos deixa de ser pré-requisito.
- **Evidência**:
  - `pytest -q`: 492 passed;
  - `ruff check src apps tests scripts infrastructure` e `ruff format --check`: sem erros;
  - `mypy src apps`: sem erros em 52 arquivos.
  - Rodados com o `.venv` da pasta principal e `PYTHONPATH` na worktree; `brasileirao` importado da worktree.
  - A conclusão sobre `LIVE_URL` vem da leitura de `publish-site.yml` e de `check_site_artifact.py`, que imprime
    "checagem de regressão pulada" quando a URL não responde. Não foi executado no GitHub.
- **Parecer final do 00 sobre a publicação: NÃO aprovada ainda.** O que falta, por responsável:
  1. **C1, passos 11 e 12 do ADR-0008:**
     - **02**: refazer o backtest e as escolhas de temporada sobre o gold de publicação, com simulações suficientes
       para que a decisão não dependa da ordem dos IDs (`validation.md`, "Achado lateral"). Hoje
       `data/gold/backtest_report.json` (que vira o `metrics.json` do site) ainda é o relatório sobre os dados do
       Sofascore;
     - **06**: revalidar e registrar as métricas em `validation.md`.
  2. **C1, conferência:** o **01** roda a conferência de 2026 da pendência 5 e registra as contagens no catálogo.
  3. **Ajuste 1:**
     - **00**: campos no export;
     - **08**: texto;
     - **05**: implementação;
     - **07**: checagem no `check_site_artifact.py`;
     - **06**: auditoria.
  4. **Ajuste 3:** o **07** corrige `LIVE_URL` e cobre com teste. Precisa estar pronto antes de `PUBLISH_ENABLED`.
  5. **Auditorias do 06:**
     - passo 10 e revisão do 04;
     - D-033 (G4 e contraste dos links do rodapé);
     - `publish-site.yml`, scripts e testes (em curso);
     - C4 de novo: `git ls-files` e histórico do `main` final, com o repositório ainda privado.
  6. **C5:** primeira execução real (`workflow_dispatch`, ensaio) depois do merge desta branch, com o 06
     acompanhando: tempo no runner, gate aprovado e artefato conferido. **Depende do dono cadastrar o segredo.**
  7. **C6:** busca gratuita no INPI e kit M4 registrados pelo 08 sob D-022, **ou** uma frase do dono aceitando
     publicar sem isso.
  8. **Pareceres finais** do 00 e do 06 registrados aqui. Depois disso, o ADR-0007 passa a "aceito".
  - Não bloqueiam: ajuste 2; cron fora do minuto 0; modo estático explícito em `fetchJson`; `license_notes`
    "provisório" no `adaoduque.py` (01, próxima ingestão); cartões com cobertura zero (03); Q18; pendência 8.
- **Premissas e limitações**:
  - O comportamento do `github.event` no `schedule` e o aviso por e-mail antes de desativar o cron estão "a
    verificar". O ajuste 3 elimina a dependência do primeiro.
  - O 00 não editou `docs/architecture/deploy.md` (do 07, em auditoria). O 07 atualiza o "a confirmar pelo 00" e o
    item 6 da proposta histórica.
- **Próximos responsáveis**:
  - **06**: terminar a auditoria; o delta desta entrega é só documentação;
  - **07**: ajuste 3 (bloqueia), ajuste 2, minuto do cron e `deploy.md`;
  - **00**: ajuste 1 no export, depois do 06; parecer final quando os itens 1 a 7 tiverem evidência;
  - **02 e 06**: passos 11 e 12;
  - **01**: conferência de 2026;
  - **08 e 05**: texto da reconstrução;
  - **08**: C6, ou levar a frase ao dono.
- **Ações do dono do produto (lista mínima e exata, repositório `VitorBSP/aindada`)**:
  1. **Agora:** Settings → Secrets and variables → Actions → Secrets → New repository secret → nome
     `FOOTBALL_DATA_ORG_TOKEN`, valor da chave do football-data.org. É o único segredo: não há `STATE_REPO_TOKEN`.
  2. **Só se o 08 não registrar a busca no INPI e o kit M4:** escrever no chat "aceito publicar sem a busca no INPI
     e sem o kit M4" (C6).
  3. **Depois do merge desta branch:** Actions → publish-site → Run workflow, que é o ensaio C5 (~40 min, sem
     publicar). Um agente pode disparar com `gh workflow run` se o dono autorizar.
  4. **Só depois do parecer final 00 + 06:** Settings → General → Change visibility → Public; Settings → Pages →
     Source → GitHub Actions; Settings → Secrets and variables → Actions → Variables → `PUBLISH_ENABLED` = `true`;
     Actions → publish-site → Run workflow.

## Parecer do Agente 06: workflow `publish-site` e publicação (2026-10-28)

Registrado pelo orquestrador a partir do relatório do 06, que auditou sem editar arquivos.

- **Parecer**:
  - Merge na `main` para o ensaio C5, com o repositório privado: **aprovado**.
  - Tornar o repositório público e ligar o Pages: **reprovado no estado atual**. Converge com o
    parecer do 00 em `f0d6eca`.
- **Evidência**:
  - pytest com 492 passed; `ruff` e `mypy` sem erros.
  - `actionlint` 1.7.12 com 0 achados.
  - `fetch_adaoduque_v18.py` rodado de verdade: confere os hashes e, com um pin adulterado, falha
    sem gravar.
  - G4 e G5 com 0 achados.
  - O C4 na branch não acha caminhos proibidos nem placares.
  - Os pontos reconstruídos do histórico respeitam a data de referência, e as sementes são fixas.
  - Contraste dos links do rodapé: 4,83:1 no tema claro e 5,57:1 no escuro.
- **Bloqueios**:
  1. **C1**: passo 11 (02) e passo 12 (06). O `backtest_report.json` e o `model_config.json` ainda
     vêm dos dados antigos.
  2. **Ajuste 1** do 00, valendo também para a aba Rodada a rodada:
     - `rounds.js:617`, `:294` e `:299`, e `app.js:739` apresentam a reconstrução como o que o
       modelo dizia na época;
     - os campos `reconstructed` e `history_mode` precisam entrar no export.
  3. **C5**: primeira execução real, que depende do secret do dono.
  4. **C6**: busca no INPI e kit M4, ou a frase de aceite do dono.
  5. **Ajuste 3** (`LIVE_URL` e `github.event.repository.*` no `schedule`): bloqueia ligar
     `PUBLISH_ENABLED`.
  6. **C4**: refazer no `main` final. Apagar as branches extras antes de tornar o repositório
     público.
- **Não bloqueantes**:
  - testes para `check_site_artifact.py`;
  - corrigir a docstring sobre a semente;
  - isolar o SQLite criado pelo pytest;
  - fixar as actions por SHA e travar as dependências;
  - automatizar as invariantes do export (B4);
  - atualizar o `deploy.md`.
- **Próximos**:
  - 07: ajuste 3 e os não bloqueantes.
  - 02/06: passos 11 e 12.
  - 00/08/05/07: ajuste 1.
  - 01: conferência de 2026.
  - 08 ou dono: C6.
  - Dono: secret e C5.

## Busca de marca no INPI, C6 (orquestrador, 2026-10-28)

O 08 não conseguiu consultar o INPI, porque a busca exige sessão. O orquestrador fez a consulta no
navegador embutido, em modo anônimo.

- **Busca**: pePI, Marcas, pesquisa básica por radical, em 28/10/2026 às 02:28. Os termos "ainda da" e
  "aindada" deram o mesmo resultado: 3 processos.
  - **931297427**: "Ainda dá Tempo", prioridade 26/07/2023, registro em vigor, classe NCL(12) 16.
    Titular: pessoa física.
  - **931297460**: "Ainda dá Tempo", prioridade 26/07/2023, registro em vigor, classe **NCL(12) 41**
    (educação, entretenimento e atividades esportivas e culturais). Titular: pessoa física.
  - **941919234**: "Projeto: AINDA DÁ TEMPO", prioridade 17/11/2025, aguardando exame de mérito,
    classe **NCL(12) 41**. Titular: empresa.
- **Não encontrado**: nenhum registro de "Ainda dá" isolado nem de "AInda dá?".
- **Web aberta** (busca do 08, 2026-10-28): nenhum uso de "Ainda dá"/"aindada" por terceiros em
  esportes ou apps. WIPO não verificado (CAPTCHA).
- **Leitura (não é parecer jurídico)**: há uma marca em vigor parecida na classe 41, a mesma de um site
  de informação esportiva. "Ainda dá" é expressão comum, e as marcas encontradas têm o elemento
  distintivo "Tempo". Publicar com o nome atual é decisão de risco do dono do produto (C6, Q19).

## C6 resolvido: aceite do dono para publicar com o nome atual (2026-10-28)

- **Aceite do dono**, literal: "Aceito publicar o AInda dá? sem a busca no INPI concluída e com o kit de
  marca mínimo que já está no site, ciente das marcas "Ainda dá Tempo" na classe 41."
- **Registro**: D-034 e Q19 (fechada) em `docs/brand/BRAND_DECISIONS.md`, com os textos e a
  especificação do 08 para o histórico reconstruído (ajuste 1). A gravação foi feita pelo
  orquestrador, porque a worktree do 08 tinha sido removida.
- **Próximos**: o 00 implementa `history_mode` e os campos por ponto; o 05 implementa os textos de
  D-034, inclusive os da aba Rodada a rodada; o 06 audita.

## Agente 07: ajuste 3 e não bloqueantes do parecer do 06 (2026-10-28) — implementado na branch `deploy/ajustes-06`, nunca executado no GitHub; auditoria do 06 pendente

- **O que mudou** (commit `646d1c7`, sobre `e8bd2d3`):
  - `publish-site.yml`:
    - **ajuste 3**: nenhuma expressão lê `github.event.repository.*`. A URL do site no ar sai de
      `GITHUB_REPOSITORY`. "Repositório privado" vem do passo `Visibilidade do repositório`, que faz
      `gh api repos/$GITHUB_REPOSITORY` com o `GITHUB_TOKEN` só de leitura. Erro ou valor diferente de
      `true` contam como público, e o upload só acontece com `PUBLISH_ENABLED`;
    - `BRASILEIRAO_SNAPSHOT_DB` em `$RUNNER_TEMP/snapshots/`, e `data/snapshots/` é apagado antes da
      ingestão;
    - actions fixadas por SHA, com a tag em comentário: `checkout` v4.4.0, `setup-python` v5.6.0,
      `upload-pages-artifact` v3.0.1 e `deploy-pages` v4.0.5. Os SHAs saíram de `git ls-remote` em
      `github.com/actions/*` e são iguais às tags major `v4`, `v5`, `v3` e `v4`. O `ci.yml` usa os mesmos;
    - cron `17 9 * * *`;
    - **ajuste 2**: o resumo traz commit, `reference_date`, `model_version`, `data_version` e o SHA-256 de
      cada JSON exportado.
  - `check_site_artifact.py`:
    - novo `--seed`, que confere a semente de `predictions` e `rounds` e a dos pontos do histórico, se
      algum dia vierem no export;
    - docstring corrigida: os pontos não trazem semente.
  - Testes: `tests/unit/test_check_site_artifact.py` (novo, 19 testes; export sintético, rede bloqueada,
    URL ao vivo simulada) e 11 casos novos em `tests/unit/test_workflows.py`.
  - `docs/architecture/deploy.md`: runbook atualizado, "a confirmar pelo 00" removido, item 6 da proposta
    histórica remetido a D-033, pendência do lock de dependências registrada.
  - `infrastructure/github-workflows/` continua idêntico a `.github/workflows/`.
- **Evidência**:
  - `pytest -q`: 522 passed;
  - `ruff check` e `ruff format --check` em `src apps tests scripts infrastructure`: sem erros;
  - `mypy`: sem erros em 50 arquivos, e também no script e nos dois testes;
  - `actionlint` 1.7.12: 0 achados;
  - `diff -r .github/workflows infrastructure/github-workflows`: sem diferenças;
  - expansão da URL conferida em bash: com `VitorBSP/aindada` dá
    `https://vitorbsp.github.io/aindada/data/api/seasons/2026/predictions.json`.
  - Rodado com o `.venv` da pasta principal e `PYTHONPATH` na worktree; `brasileirao` importado da worktree.
- **Premissas e limitações**:
  - Nada disso rodou no GitHub. O passo de visibilidade e o resumo com `jq`/`sha256sum` são conferidos no
    ensaio C5.
  - Se o repositório se chamar `<dono>.github.io`, a URL muda; não é o caso de `aindada`.
  - Não feito, fica pendente no 07: dependências Python travadas com hashes. Pede um lock gerado em Linux
    e a escolha da ferramenta (`pip-compile` ou `uv`).
- **Próximo responsável**:
  - **06**: auditar este delta. Com isso, o bloqueio 5 do parecer (ajuste 3) pode ser encerrado.
  - **00**: merge da branch na `main` antes do C5.

## Ajuste 1 no export: histórico reconstruído (Agente 00, 2026-10-28)

Branch `feat/historico-reconstruido`, a partir de `origin/main` em `b97caad`. Sem merge no `main`.

- **O que mudou**:
  - `src/brasileirao/storage/snapshots.py` (04, aditivo): coluna `reconstructed` na migração
    idempotente, `save(snapshot, reconstructed=False)` e `SnapshotRecord.reconstructed`;
  - `src/brasileirao/pipeline.py`: `is_reconstruction`, `reconstruction_flags`, `history_mode` e
    `aware_timestamp`; os pontos do histórico ganham `generated_at`, `model_version` e `reconstructed`;
    `seasons.json` ganha `history_mode`;
  - `apps/api/main.py` (04, aditivo): `SeasonInfo.history_mode` em `GET /api/seasons`, espelhando o
    `seasons.json`;
  - testes em `tests/integration/test_history_reconstruction.py` (18) e `tests/integration/test_api.py` (1);
  - regra e contrato registrados no ADR-0008 ("Implementação do ajuste 1"); a relação entre
    `MODEL_VERSION` e o recálculo da história está em `validation.md`.
- **Evidência**:
  - `pytest -q`: 511 passed;
  - `ruff check` e `ruff format --check` sem erros; `mypy src apps` sem erros em 52 arquivos;
  - os comandos usaram o `.venv` da pasta principal, com `PYTHONPATH` na worktree e `brasileirao`
    importado dela;
  - fumaça com dados reais numa cópia do ensaio do 07 (`simulate --season 2026 --history-from-round 28`,
    com 200 e 300 simulações): 5 pontos, os 4 de histórico com `reconstructed: true` e o de 26/10 com
    `false`, todos em `cmp-elo-ad-0.2.0`; `seasons.json` com `history_mode: "reconstructed"`;
  - num banco antigo, sem a coluna, a migração rodou duas vezes sem erro e a regra de datas marcou 31 de
    32 pontos.
- **Premissas e limitações**:
  - `rounds.json` não ganhou campo novo: os textos E de D-034 se guiam pelo `history_mode` da temporada;
  - **ajuste para o 08 e o 05 sobre a condição do texto A de D-034.** No CI, o último ponto é sempre
    `reconstructed: false`, porque é o snapshot atual. Por isso a condição "todos os pontos com
    `reconstructed === true`" nunca seria cumprida. Recomendação do 00: texto A quando
    `history_mode === "reconstructed"` e todos os pontos têm o `model_version` do snapshot; texto B
    quando algum `model_version` difere. O 08 confirma.
- **Próximos responsáveis**:
  - **05**: implementar D-034 (`app.js` e `rounds.js`) lendo `history_mode` em `/seasons` e os três
    campos por ponto, com a condição acima;
  - **07**: fazer o `check_site_artifact.py` exigir `history_mode` em `seasons.json` e `generated_at`
    (com fuso), `model_version` e `reconstructed` (booleano) em todo ponto de `probability-history.json`.
    Depois do merge, conferir no ensaio C5;
  - **04**: revisar as duas mudanças aditivas nos seus arquivos e acrescentar `history_mode` e os campos
    por ponto a `docs/architecture/api.md`;
  - **06**: auditar a regra e os testes;
  - **08**: confirmar a condição do texto A.


## Handoff do Agente 01: conferência local de 2026 e achados N2–N7 do 06 (2026-10-28)

- **O que mudou**:
  - `conference.py` ganhou o par `football_data_org` × `brasileirao_dataset`, só 2026, com ±1 dia. A
    divergência de rodada passa a entrar no detalhe.
  - N3: correções redundantes ou em conflito e divergências de conferência são estados e entram no
    `changes.jsonl` uma vez, de novo só se mudarem (`ingest.append_new_states`). Diferenças entre
    ingestões continuam como eventos.
  - N4: o teste de token confere o log JSON formatado, com os campos de `extra`. O teste do
    `manual_corrections.csv` local é pulado de forma visível quando o arquivo não existe (CI), e o teste
    do exemplo exige pelo menos uma linha.
  - N5: `SourceManifest` é `frozen`.
  - N6: `compose` falha se o nome da fonte não for igual ao `source_name` do manifesto.
  - `license_notes` do Adão Duque perdeu a frase da atribuição provisória; a atribuição não mudou (D-033).
    O `ingest_raw` agora regrava o manifesto quando só os termos do adaptador mudam, e mantém a data de
    coleta.
  - N2: a ajuda de `validate --reference-date` explica o comportamento (sem mudança de código).
  - N7: avaliado e documentado no catálogo, sem mudança de código.
  - `docs/data-sources/catalog.md` recebeu a seção "Conferência de 2026" (só contagens), a linha da ESPN
    como evidência pontual, e as notas de `retrieved_at`, `license_notes` e da política do `changes.jsonl`.
- **Evidência**:
  - Conferência rodada numa cópia dos dados reais, fora do repositório e sem chamada à API: 380 casadas,
    0 só numa fonte, 280 com a mesma data, 75 a ±1 dia, 25 fora da tolerância, 2 status diferentes,
    318 encerradas nas duas, 1 placar diferente e 0 rodadas diferentes.
  - **Jogos encerrados divergentes (2)**: os dois de 26/10 já registrados como captura durante o jogo na
    fonte de pesquisa. Nos dois, a ESPN e a matriz da Wikipédia confirmam o football-data.org, e nenhuma
    correção é necessária.
  - **Jogos não encerrados (1 status, 25 datas)**:
    - o adiado aparece como `postponed`, e a ESPN confirma;
    - 4 remarcações (a ESPN confirma 3);
    - 20 datas provisórias das rodadas 36 e 37.
  - **Checagem extra**: os 319 encerrados do football-data.org batem com a matriz da Wikipédia (0
    divergências).
  - N3 com dados reais: `conference` e `ingest` repetidos não acrescentam linhas ao `changes.jsonl` (9.617
    antes e depois).
  - Duas reingestões seguidas dão SHA-256 iguais. Contra a silver da pasta principal, `matches.csv`,
    `cards_by_match.csv` e `matches_model.csv` são idênticos; no `sources.json` só muda o
    `manifest_sha256` do Adão Duque.
  - `validate`: 24 temporadas, sem erros.
  - Checagens:
    - pytest: 500 passed, 1 skipped (o `manual_corrections.csv` local, ausente na worktree);
    - `ruff check` e `ruff format --check`: sem erros;
    - mypy: sem erros em 52 arquivos.
- **Premissas e limitações**:
  - A conferência usa o `brasileirao_dataset` de 27/10 (`838614d`), que é fonte de pesquisa: a
    concordância dela não é evidência de publicação. As evidências pontuais foram ESPN e Wikipédia;
    ge.globo não pôde ser lido daqui.
  - O wikitexto da página da Wikipédia foi baixado uma vez para ler a matriz, fora do repositório.
  - O ge.globo continua citado no catálogo como evidência de correções.
  - A pasta principal ainda tem o manifesto antigo do Adão Duque. A próxima ingestão local (ou o
    workflow, que reconstrói do zero) grava o novo, e com ele muda o `manifest_sha256` do `sources.json`.
  - `docs/architecture/frontend.md` (do 05) ainda chama de provisória a seção "Adiado, data a definir"
    "até o Agente 01 marcar `postponed` na fonte". O football-data.org já marca o adiado de 2026 como
    `postponed`.
- **Próximos responsáveis**:
  - **06**: auditar a conferência de 2026 e as correções N3–N6.
  - **00**: considerar cumprido o item 2 do parecer final ("C1, conferência").
  - **05**: avaliar a nota de `frontend.md`.

### Handoff 05 → 08, 06 e 00: D-034 implementado na interface (2026-10-28, branch `web/d034-reconstrucao`)

- **O que mudou** (`apps/web/assets/app.js`, `apps/web/assets/rounds.js`):
  - `start()` lê `history_mode` da temporada em `/seasons` e guarda em `state.historyMode`;
    `reconstructionInfo()` devolve `null` fora do modo reconstruído ou `{consistent, modelVersion,
    generatedAt}` (data do `generated_at` mais recente, pt-BR, `America/Sao_Paulo`, tudo por `escapeHtml`);
  - clube: texto A (todos os pontos com o `model_version` do snapshot) ou B em `<p class="note">` depois
    do gráfico; `aria-label` do gráfico com " (curva recalculada com o modelo atual)";
  - home: texto C em `changesSinceLast` e no `raceSwitch`; "Como calculamos": seção D depois de
    "Validação"; Rodada a rodada: as três frases E, via `reconstructed` no contexto passado a `rounds.js`.
- **Evidência**:
  - export com os campos novos gerado por `export-web` numa cópia do ensaio do 00 (`seasons.json` com
    `history_mode: "reconstructed"`, 5 pontos em `cmp-elo-ad-0.2.0`, o último com `reconstructed: false`);
  - Chrome headless em clube, home, Como calculamos, rodada 32 e comparar, a 375 e 1280 px, claro e
    escuro: textos A, C, D e E presentes, sem rolagem horizontal e sem erros no console (40 combinações);
    export antigo (sem `history_mode` e sem os campos por ponto): textos atuais, nenhum texto novo, sem
    erros; variante B (um ponto com outra versão e um `model_version` com HTML): texto B, sem HTML injetado;
  - `publication-gate` e `check_site_artifact.py` sobre o artefato: aprovados (0 achados);
  - `pytest -q`: 541 passed; `ruff check` e `mypy src apps/api` sem erros.
- **Premissas e limitações**:
  - **para o 08 confirmar**: D-034 não traz texto para C quando os dois pontos comparados têm modelos
    diferentes. A interface usa "Comparado a {data}, na curva recalculada." seguido do texto B, e no
    `raceSwitch` só ", na curva recalculada". O título "O que mudou em … desde a última atualização"
    ficou igual;
  - no texto B a seção D continua citando a versão do snapshot como "versão do modelo da curva atual".
- **Próximos responsáveis**: **08** confirma as variantes acima; **06** audita os textos e a condição
  A/B; **00** faz o merge.

## Ajuste 1 no check_site_artifact.py (Agente 07, 2026-10-28)

Branch `deploy/check-reconstrucao`, a partir de `origin/main` em `a2df5a7`. Sem merge no `main`.

- **O que mudou**:
  - `infrastructure/scripts/check_site_artifact.py` reprova:
    - `seasons.json` sem a temporada ou sem `history_mode` em `reconstructed`/`recorded`;
    - ponto de `probability-history` sem `generated_at` com fuso, sem `model_version` ou sem
      `reconstructed` booleano;
    - `model_version` do histórico diferente do de `predictions` (curva de um único modelo);
    - último ponto com `reconstructed` diferente de `false`.
  - `tests/unit/test_check_site_artifact.py`: export sintético com os campos novos e 17 casos novos
    (36 no arquivo); `docs/architecture/deploy.md` atualizado. Workflows não mudaram.
- **Evidência**:
  - `pytest -q`: 558 passed; `ruff check` e `ruff format --check` sem erros; `mypy src apps` sem
    erros em 52 arquivos, e também no script e no teste. `.venv` da pasta principal com `PYTHONPATH`
    na worktree; `brasileirao` importado da worktree.
  - Export real numa cópia nova do ensaio (`simulate --history-from-round 28`, 300/200 simulações,
    `review-rounds` com 200, `export-web`, `data/snapshots/` apagado antes): 5 pontos em
    `cmp-elo-ad-0.2.0`, 4 com `reconstructed: true` e o de 26/10 com `false`, `history_mode:
    "reconstructed"`. O script aprovou (0 achados, saída 0).
  - Na mesma cópia, adulterada (sem `history_mode`, um ponto em outro modelo, um `generated_at` sem
    fuso, último ponto reconstruído), o script reprovou com os 4 achados esperados (saída 1).
- **Premissas e limitações**:
  - A exigência de modelo único vale para o site publicado, porque o workflow reconstrói a história
    inteira. Um export local com snapshots antigos de outro modelo é reprovado de propósito.
  - Nada rodou no GitHub; a conferência fica para o ensaio C5.
- **Próximo responsável**:
  - **06**: auditar o delta;
  - **00**: merge da branch na `main` antes do C5.

## Agente 02: passo 11 do ADR-0008, backtest sobre o gold de publicação (2026-10-28) — entregue, aguarda revalidação do 06 (passo 12)

- **O que mudou** (branch `model/backtest-publicacao`, sem merge):
  - `data/gold/backtest_report.json` (vira o `api/models/metrics.json` do site): refeito sobre o gold de publicação
    (Adão Duque v18 2003–2025 + football-data.org 2026, `sources.json` em `mode: publication`, 9.545 jogos), com
    `backtest --rules-season 2026 --simulations 10000`, semente 7. Só agregados: conferido sem `match_id`, sem os
    46 identificadores de clube do gold e sem chaves de placar por jogo.
  - `data/gold/model_config.json`: `dynamic_ratings_in_simulation: true → false`. `goal_dispersion: true`, sem
    inflação de empates e sem incerteza extra (iguais). Hiperparâmetros dos ratings e conjunto de variáveis iguais.
  - `src/brasileirao/config.py` (**00**): `MODEL_VERSION` `cmp-elo-ad-0.2.0 → cmp-elo-ad-0.3.0` (N9 e troca de
    dinâmico para fixo). O rótulo `model_version` dos dois JSON foi trocado à mão, como no 0.2.0, porque o backtest
    rodou antes da troca da constante.
  - `docs/methodology/validation.md`: cabeçalho, tabelas de partidas e temporadas com os números novos, e a seção
    nova "Passo 11 do ADR-0008" (comparação, sementes, decisões e custo). `docs/methodology/model.md`: item 4 da
    simulação (modo fixo em produção).
- **Evidência**:
  - Partidas, teste 2019–2025: log loss 1,02133 → 1,02134, Brier 0,61260 → 0,61261, RPS 0,20775 (igual); ECE
    mandante 1,55 → 1,44 p.p. Vem das 138 datas de 2024–2025 um dia antes.
  - Temporadas, validação: com 2.000 simulações, a ordem dos sorteios (o `match_id` mudou) inverteu as três decisões
    (fixos, sem dispersão). Com 10.000: fixos 2,2571 × dinâmicos 2,2651 e dispersão adotada. Seis sementes × 10.000
    simulações (regra fixada antes de ver os resultados: as regras do código sobre a média): dinâmico − fixo =
    +0,0027 (erro-padrão 0,0016) e dispersão com fixos −0,0005 (0,0011). A semente 7 reproduz o relatório.
  - Configuração em produção, teste: log loss de posição 2,2277 → 2,2411, cobertura de 90% 86,9% → 83,1%, MAE dos
    pontos 5,12 (igual).
  - `pytest`: 481 passed. `ruff check src tests` e `ruff format --check`: ok. `mypy`: sem erros (50 arquivos).
- **Premissas e limitações**:
  - A escolha entre fixos e dinâmicos está perto do ruído (1,7 erro-padrão). Os dinâmicos cobrem melhor o intervalo de
    90% nos dois períodos e são melhores no teste. Escolhê-los olhando o teste violaria o protocolo. Se o critério
    mudar (por exemplo, cobertura como restrição ou mais checkpoints), isso tem que ser decidido antes de rodar de novo.
  - As sementes cobrem só a validação de dinâmico × fixo e da dispersão. A incerteza usa uma semente (empate entre
    "sem incerteza" 2,2561 e sd 0,05 2,2566, resolvido por parcimônia).
  - Achado para o **01** (não bloqueia): a coluna `source` do gold grava `football_data_org@v4-20261027T`,
    truncada, enquanto o `sources.json` tem `v4-20261027T205022Z`.
  - O resto do passo 11 **não** foi feito: regenerar os snapshots, a revisão por rodada e a história de 2026 com
    `cmp-elo-ad-0.3.0` e ratings fixos.
- **Próximos responsáveis**:
  - **06 (passo 12)**: revalidar o relatório (reproduzir com o comando acima e conferir as sementes), auditar a regra
    de agregação das sementes e a escolha de ratings fixos com o custo em cobertura, e aceitar ou não o
    `cmp-elo-ad-0.3.0`.
  - **00**: revisar a troca de `MODEL_VERSION` no `config.py` e decidir se a escolha fixo × dinâmico mantém o
    critério atual. Merge só depois do 06.
  - **02**: depois do aceite, regenerar os snapshots, o `review-rounds` e a história de 2026 em modo publicação.
  - **05**: `apps/web/assets/app.js:862` mostra `dynamic.points_mae` como "erro médio da pontuação final projetada".
    Com ratings fixos em produção, deve usar `fixed`, ou o modo do snapshot (`snapshot.dynamic_ratings`).

## D-035: faixa provável e modo de simulação na interface (Agente 08, 2026-10-28)

Registrado pelo orquestrador a partir do relatório do 08.

- **O que mudou**: D-035 em `docs/brand/BRAND_DECISIONS.md`. Na interface, "intervalo de 90%" passa a
  "faixa provável". "Como calculamos" passa a dizer o modo em produção e o acerto medido da faixa.
- **Campos certos para a cobertura e o erro médio**: `uncertainty.{test,validation}[uncertainty.selected]`
  no `metrics.json`, e não `season_simulation.overall.fixed`, que mede fixos sem dispersão (83,3%). Os
  valores aceitos pelo 06 são 83,1% no teste e 87,2% na validação.
- **Outros textos que ficaram falsos com ratings fixos**: `app.js:881`, `:882` e `:911`. Passam a
  depender de `snapshot.dynamic_ratings`.
- **N1 confirmado**: os textos E de D-034 em `rounds.js` valem sempre, porque a revisão por rodada é
  sempre uma reconstrução.
- **Pendências do 05 sobre D-034**: (a) e (b) confirmadas; (c) ajustada.
- **Próximos**:
  - 05 implementa D-035.
  - 06 confirma a troca de campo e avalia uma checagem no artefato.
  - 00/02, opcional: modo de simulação no `metrics.json`.
  - 08: alinhar o `INSIGHTS_CATALOG.md`.

## D-035 implementado na interface (Agente 05, 2026-10-28)

- **O que mudou**: `apps/web/assets/app.js` e `apps/web/assets/rounds.js`. Tabela e página do clube dizem
  "faixa provável" (`title="Faixa provável"` na faixa da tabela); "Como calculamos" lê o modo de
  `snapshot.dynamic_ratings` e o acerto de `season_simulation.uncertainty.{test,validation}[selected]`
  (nada de `overall`), com veredito por faixa (<0,87 / >0,93 / entre) e nota quando `metrics.model_version`
  difere do snapshot; textos de ratings fixos/dinâmicos (descrição, nota técnica, Limitações); seção D com
  a frase da aba Rodada a rodada, variante (c) e a versão sem curva reconstruída; `rounds.js` sempre com o
  texto recalculado e a frase da versão (`review.model_version`, por `escapeHtml`). O parâmetro
  `reconstructed` saiu da chamada do `Rounds.render`.
- **Evidência**: export real do código atual (`cmp-elo-ad-0.3.0`, fixos) numa cópia de dados nova (semente
  2026, `--history-from-round 28`, 2.000/500 simulações, `review-rounds` com 300, `metrics.json` do
  `data/gold/backtest_report.json` versionado): `publication-gate` aprovado (0 achados);
  `check_site_artifact.py --seed 2026` aprovado (0 achados). Chrome headless, 375 e 1280 px, claro e escuro,
  início/tabela/clube/Como calculamos/Rodada a rodada: sem rolagem horizontal, sem erro de JS (só os 404 de
  sondagem de `/api` e de `insights.json`, que já existiam). Texto lido: "5,1 pontos", "83% … e 87% …
  (2013–2018): ela é mais estreita do que deveria…", "ratings na simulação: fixos". Exports antigos
  (`cmp-elo-ad-0.2.0` dinâmico; um sem `uncertainty`, `model_version`, `dynamic_ratings` e `history_mode`;
  relatório de outra versão; curva com versões misturadas) renderizam sem erro e com o texto previsto.
  pytest 566 passaram, 1 pulado; ruff e mypy limpos.
- **Premissas e limitações**: snapshot sem `dynamic_ratings` é tratado como fixo (como a variável da D-035).
  A nota da tabela ainda contém "90%" (texto da D-035, fora de "Como calculamos"); a checagem pedida ao 06
  deve aceitar essa frase. A frase "ficou dentro dela menos vezes que isso" é fixa e só vale enquanto a
  cobertura medida ficar abaixo de 90%. Com cobertura entre 86,5% e 87% o texto mostra "87%" e o veredito
  "mais estreita" (visto no export 0.2.0, 86,9%).
- **Próximo responsável**: 06 revisa a entrega e a checagem do artefato; 00 decide o merge da branch
  `web/d035-faixa-provavel`; 08 avalia as duas ressalvas de texto acima.

## Agente 08: legenda do mosaico, tabela ordenável e comparativo com 5 times (D-036, 2026-10-28)

- **O que mudou**: `apps/web/assets/app.js`, `styles.css`, `rounds.js` e `rounds.css` (com aviso à sessão
  "Instalação e testes do projeto", que liberou os arquivos). Legenda do mosaico sem escudo e aro do
  Corinthians mais fino; tabela ordenável por qualquer coluna; comparativo com até 5 times; dica dos gráficos
  rodada a rodada com jogo e placar de cada time.
- **Evidência**: navegador do app em 1280 px e 375 px: ordenação conferida em Pts (nos dois sentidos), Em casa,
  Clube e Elo; comparativo com 5 times e dica com os 5 jogos da rodada; página do time com o jogo da rodada; em
  375 px sem rolagem horizontal e com a dica dentro da tela. Paleta de 5 séries validada (contraste e simulação
  de daltonismo, ver D-036).
- **Observação para quem cuida do servidor local**: a API em `127.0.0.1:8001` roda desde 26/10 sem recarregar
  o código; o `response_model` antigo descarta `schedule`, `sudamericana_race` e os campos novos, por isso a
  dificuldade da tabela aparece vazia por ela. Reiniciar o uvicorn resolve; o arquivo exportado e o snapshot
  mais recente no banco já trazem os campos.


## Parecer final do Agente 06: publicação (repositório público e Pages), 2026-10-28

- **Veredito**: **aprovado com condições** para tornar `VitorBSP/aindada` público e ligar o Pages (`PUBLISH_ENABLED=true`), sobre `origin/main` = `94a1a10`.
- **Condições**:
  1. Ordem dos passos: primeiro tornar público; depois Pages com Source = "GitHub Actions" e `PUBLISH_ENABLED=true`; por último `workflow_dispatch` do `publish-site` na `main`. Nenhum commit novo na `main` sem passar pelo 06.
  2. C4: o remoto tem só `refs/heads/main` (`94a1a10`), conferido num mirror novo depois de apagadas as 10 branches extras, todas já contidas no `main`. Qualquer ref nova antes de tornar público exige refazer o C4.
  3. Primeira publicação: `build` e `deploy` verdes, e o 06 confere o site no ar (SHA-256 do `predictions.json` igual ao do resumo; rotas sem erro de JS). Se falhar, desligar `PUBLISH_ENABLED` e devolver ao 07.
  4. Registrar o tempo total e o do `review-rounds` da execução C5 verde de `94a1a10`, como pede o ADR-0007. Não bloqueia.
- **Evidência**: delta `87c1885..94a1a10` auditado (D-035 lê `season_simulation.uncertainty.{test,validation}[selected]`, 83,1% / 87,2%, MAE 5,1, sem nenhum uso de `overall`; textos dependem de `snapshot.dynamic_ratings`; `escapeHtml`; `rounds.js` sempre "recalculado"; correção do C5 igual nas duas cópias do workflow). Reprodução local do `publish-site` com o código de `94a1a10` e menos simulações: `publication-gate` e `check_site_artifact` aprovados (0 achados); Chrome headless 375/1280, claro e escuro, sem erro de JS nem rolagem horizontal. pytest 566 passaram e 1 pulado; ruff, mypy e actionlint limpos. C4 sobre o mirror: 784 objetos, 319 caminhos, nenhum caminho proibido, nenhum segredo; só os falsos positivos já aceitos. C5: o resumo da execução verde prova que o gate e as checagens do artefato passaram.
- **Limitações**: `deploy-pages` e upload com o repositório público ainda não exercitados; visibilidade e tempo não estão no resumo; a reprodução local usou menos simulações e o football-data já baixado.
- **Ressalvas que não bloqueiam**: (R1) nota da tabela com "menos vezes que isso" fixa no texto, a condicionar à cobertura (05/08); (R2) checar `metrics.model_version == predictions.model.model_version` no `check_site_artifact` (07/06); (R3) visibilidade e durações no resumo do `publish-site` (07).

## Parecer final do Agente 00: publicação (repositório público e Pages), 2026-10-28 — **aprovado com condições**

Branch `docs/parecer-final`, sobre `origin/main` = `94a1a10`. Só documentação: este registro, o status dos
ADR-0007 e ADR-0008 e o roadmap. Nenhum código, workflow ou dado mudou.

- **Veredito**: **aprovado com condições** para tornar `VitorBSP/aindada` público, ligar o GitHub Pages
  (Source = GitHub Actions) e definir `PUBLISH_ENABLED=true`. Converge com o parecer final do 06 acima, cujas
  condições 1 a 4 o 00 adota sem mudança. Com os dois pareceres registrados, o ADR-0007 passa a **aceito** e o
  ADR-0008 a **aceito, implementado** (C1 cumprida).
- **Avaliação das condições do ADR-0007**:

  | Condição | Situação | Evidência |
  |---|---|---|
  | C1, licença dos dados (ADR-0008) | cumprida | passos 1–9 (01, auditados pelo 06); passo 10 (00, revisão do 04 e auditoria do 06); passo 11: backtest sobre o gold de publicação (`bd8456a`), e snapshots, `review-rounds` e história de 2026 regenerados pelo próprio `publish-site` com `cmp-elo-ad-0.3.0` (execução C5 verde: `model_version cmp-elo-ad-0.3.0`, `data_version adaoduque_kaggle@kaggle-v18+football_data_org@v4-20261028T162209Z`); passo 12: revalidação do 06 em `validation.md` ("aceito com ressalvas"), e a ressalva de integridade resolvida por D-035 (`5f8b9a8`) e auditada no parecer final do 06; avaliação do deslocamento de data feita (handoff do 06 de 2026-10-27); passo 13: `publish-site.yml` sem estado; passo 14: D-033; conferência de 2026 pelo 01 (`cf00a9a`); pendências do dono 1–7 resolvidas (8 é opcional) |
  | C2, textos de fonte e licença | cumprida | D-033 implementada pelo 05; G4 confere as atribuições no export e no HTML (0 achados no C5) |
  | C3, escudos | cumprida | D-028/D-029; `git ls-files` em `94a1a10` sem `bragantino.png`, `corinthians.png` nem `vasco.svg` |
  | C4, repositório limpo | cumprida em `94a1a10` | mirror do 06 (784 objetos, 319 caminhos, só `refs/heads/main`); conferência do 00 em `94a1a10`: `git ls-files` (297 arquivos) sem `data/raw/`, `data/silver/`, `data/snapshots/`, `data/editorial/`, `apps/web/data/`, `matches_model.csv`, `quality_report.json` nem os 3 escudos (0 ocorrências); `git ls-remote origin` só com `HEAD` e `refs/heads/main` = `94a1a10`. **A branch desta entrega é uma ref nova**: ver condição 5 abaixo |
  | C5, workflow verificado | cumprida, com o registro de tempo pendente | segunda execução do `publish-site` em `94a1a10` verde: temporada 2026, semente 2026, 100000/10000/20000 simulações, `reference_date` 2026-10-26, publicação desligada, SHA-256 dos 5 JSON no resumo (metrics `dce030a1…`, seasons `08d03748…`, predictions `9e3b3e38…`, probability-history `7cf47821…`, rounds `d2827372…`). Falta o tempo do `review-rounds`, que o texto do C5 pede: não bloqueia (condição 4 do 06), porque os tempos da reconstrução já foram medidos pelo 07 (`f4c3837`) e a execução terminou dentro do `timeout-minutes: 180` |
  | C6, marca | cumprida por aceite do dono | D-034 e Q19 (fechada), com a busca no INPI registrada |

- **ADR-0007, itens da decisão revistos**: arquitetura estática sem API (1), fluxo sem estado (2, adendo de
  2026-10-28), versionamento (3, conferido no C4), persistência substituída (4), métricas do relatório versionado
  com o mesmo `model_version` do snapshot (5: `config.py`, `backtest_report.json` e `model_config.json` em
  `cmp-elo-ad-0.3.0`), `review-rounds` no workflow (6), insights fora do site (7, D-026), gate e
  `check_site_artifact` (8), agendamento diário `17 9 * * *` só com `PUBLISH_ENABLED` (9). Nada pendente de
  arquitetura.
- **Condições do 00 (somam-se às do 06)**:
  5. **Esta branch é uma ref e um commit novos.** Antes de tornar público: o orquestrador faz o merge de
     `docs/parecer-final` na `main` e **apaga a branch remota**; o 06 refaz o C4 só sobre o delta, com dois
     comandos: `git ls-remote origin` deve listar só `HEAD` e `refs/heads/main`, e
     `git diff --name-only 94a1a10..origin/main` deve listar só `docs/project/status.md`, `docs/roadmap.md`,
     `docs/decisions/ADR-0007-deploy-estatico-github-pages.md` e `docs/decisions/ADR-0008-fontes-licenciadas-c1.md`.
     Isso cumpre as condições 1 e 2 do 06 sem nova auditoria de código, porque o delta é só documentação.
  6. **SHA-256 da condição 3 do 06**: compara o `predictions.json` servido pelo Pages com o SHA-256 do resumo
     **da própria execução de publicação**, não com o do C5. O `generated_at` e, possivelmente, os dados do
     football-data.org mudam entre as execuções, então o hash do C5 (`9e3b3e38…`) não se repete.
  7. **Logs e artefatos ficam públicos.** Ao tornar público, os logs das execuções anteriores do Actions passam
     a ser visíveis. O segredo é mascarado e o C5 não publicou dados além dos que o site vai mostrar; o artefato
     do Pages do C5 tem `retention-days: 1`. Não bloqueia; o 06 olha o log do C5 ao conferir a primeira
     publicação.
- **Pós-publicação (backlog, não bloqueia)**:
  - **06**: conferir o site no ar depois do primeiro `deploy` (condição 3 do 06 e condição 6 do 00) e registrar
    aqui. Se reprovar, o dono põe `PUBLISH_ENABLED=false` e o 07 corrige.
  - **07**: registrar o tempo total e o do `review-rounds` da execução C5 verde (condição 4 do 06); R3
    (visibilidade e durações no resumo).
  - **07/06**: R2 (`metrics.model_version == predictions.model.model_version` no `check_site_artifact`).
  - **05/08**: R1 (frase "menos vezes que isso" condicionada à cobertura medida).
  - Já registrados e ainda abertos: Q18 (revisão posterior do dono), pendência 8 do ADR-0008 (opcional), modo
    estático explícito em `fetchJson`, R11 (60 dias sem atividade, risco aceito), R17 (endpoint do Kaggle).
- **Evidência do 00**:
  - `git ls-remote origin`: `94a1a10…` em `HEAD` e `refs/heads/main`, nenhuma outra ref (antes do push desta
    branch).
  - `git ls-files` em `94a1a10`: 297 arquivos; 0 caminhos proibidos pela tabela do item 3 do ADR-0007.
  - `src/brasileirao/config.py`: `MODEL_VERSION = "cmp-elo-ad-0.3.0"`; `data/gold/backtest_report.json` e
    `data/gold/model_config.json` com o mesmo `model_version`.
  - `.github/workflows/publish-site.yml` em `94a1a10`: `build` só na `main`; agendamento e `deploy` só com
    `PUBLISH_ENABLED == 'true'`; upload do artefato em repositório público só quando publica; permissões mínimas.
  - Delta `87c1885..94a1a10`: `publish-site.yml` (nas duas cópias), `app.js`, `rounds.js`, `BRAND_DECISIONS.md`,
    `status.md` e um teste de integração, o mesmo conjunto auditado pelo 06.
  - O 00 **não** rodou `pytest` nesta entrega: o isolamento da worktree impediu usar o `.venv` da pasta principal.
    Vale a execução do 06 sobre `94a1a10` (566 passaram, 1 pulado), e o delta desta entrega é só documentação.
- **Premissas e limitações**:
  - O resumo do C5 foi recebido do orquestrador; o 00 não abriu a execução no GitHub.
  - `deploy-pages`, a criação do ambiente `github-pages` e o comportamento do upload com o repositório público
    não foram exercitados (limitação já registrada pelo 06).
- **Próximos responsáveis**:
  - **Orquestrador**: merge desta branch na `main` e remoção da branch remota (condição 5);
  - **06**: C4 do delta (condição 5) e, depois do primeiro deploy, a conferência do site no ar;
  - **dono do produto**: os quatro passos de configuração abaixo, só depois do C4 do delta;
  - **07, 05/08**: itens do backlog acima.
- **Ações do dono do produto (lista mínima e exata, na ordem)**, depois de o 06 confirmar o C4 do delta:
  1. Settings → General → Danger Zone → Change repository visibility → **Public**.
  2. Settings → Pages → Build and deployment → Source → **GitHub Actions**.
  3. Settings → Secrets and variables → Actions → Variables → New repository variable → nome
     `PUBLISH_ENABLED`, valor `true`.
  4. Actions → publish-site → Run workflow → branch `main` (temporada em branco) → Run. Quando terminar, passar o
     link da execução ao 06. Se `build` ou `deploy` falhar, ou se o 06 reprovar o site, mudar `PUBLISH_ENABLED`
     para `false`.

## Agente 08: aba da rodada na home (D-037, 2026-10-28) — especificação decidida, contrato do 00 e implementação do 05 pendentes

- **O que mudou**: só `docs/brand/BRAND_DECISIONS.md` (linha D-037 e seção "Aba da rodada (D-037)"). Nenhum
  código, dado ou número da modelagem. Sem commit.
- **Decisão**: home com "Rodada atual · Título · G4 · Rebaixamento" durante a rodada e "Última rodada · …" depois
  (rota única `#/inicio/rodada`); padrão = rodada em andamento, ou encerrada até o fim do dia seguinte ao último
  jogo, senão `featuredRace`; grade de duas linhas até 560 px. Status em texto ("a jogar", "aguardando placar",
  "encerrado", "adiado"), sem placar parcial, sem "ao vivo" e sem chance de jogo iniciado; "Atualizado às" com
  o aviso do atraso; início da rodada contra agora com regra de ruído; continentais só em faixa.
- **Evidência**: leitura de `app.js` (`renderHome`, `raceSwitch`, `changesSinceLast`, `featuredRace`, mosaico),
  `rounds.js` (`matchCard`, `noiseFloor`), `styles.css` (`.segmented`, cores) e D-029 a D-036. Largura da
  escolha em uma linha estimada em ~356 px contra 343 px úteis em 375 px (estimativa, não medida em tela).
- **Critérios**: CONTENT_GUIDELINES, D-022, D-029, D-031, D-034/D-035 (comparação só entre pontos do mesmo
  modelo), regra de integridade das vagas continentais em faixa.
- **Pendências**: (00) contrato da rodada — todos os campos estão marcados ‹prov.›; pedido do 08: rodada
  encerrada quando todos os jogos estão encerrados, adiados, suspensos ou cancelados, e ponto de partida
  recalculado com o mesmo `model_version`. (05) implementar a seção 6 de D-037 depois do contrato. (06) conferir
  375/1280, claro/escuro, AA e os estados listados. (08) copiar a jornada J8 para `docs/ux/USER_JOURNEYS.md`.
  Revisão posterior do dono (D-022).
- **Próximo responsável**: Agente 00 (contrato), depois 05.

## Aba da rodada: versão enxuta escolhida pelo dono (2026-10-28)

- **Decisão do dono**: "Versão enxuta". Da D-037 entram na v1 as abas Rodada atual / Última rodada, os
  jogos da rodada com horário, situação e placar, a tabela do que mudou desde o início da rodada e o
  aviso de atraso.
- **Fica para depois**: o efeito por jogo (`match.impact`), a chance antes do jogo exibida como
  "aparecia com X%", as faixas de Libertadores e Sul-Americana do início contra as de agora, e o bloco da
  próxima rodada.
- **Workflow**: também por pedido do dono, o desenho foi simplificado. São 2 disparos por dia que
  esperam até 2h10 depois do início de cada jogo, sem vigia frequente (ADR-0009).

## Agente 00: ADR-0009, atualização depois de cada jogo e aba "Rodada atual" (2026-10-28) — desenho aceito, nada implementado

- **O que mudou** (só documentação, branch `docs/adr-atualizacao-por-partida`):
  - `docs/decisions/ADR-0009-atualizacao-por-partida.md` (novo, **aceito** como desenho);
  - `docs/project/risks.md`: R19 (atraso dos agendamentos), R20 (atraso da fonte), R21 (`actions: write`);
  - `docs/roadmap.md`: linha 4b.
- **Decisão, em resumo:**
  - um workflow `atualizar-rodada.yml` com dois disparos por dia (12:37 e 18:37 em Brasília). Cada um faz uma
    chamada ao football-data.org, agrupa os jogos do dia por `check_at = kickoff + 2 h 10`, dorme até cada
    grupo e, se o jogo acabou e o site ainda não o mostra como encerrado, dispara o `publish-site` com
    `workflow_dispatch`. Se o jogo não acabou, tenta de novo em 30 min, dentro do prazo do disparo. A publicação
    diária das 06:17 continua como rede de segurança;
  - sem vigia frequente nem `schedule.json`: o primeiro desenho foi recusado pelo dono por excesso de
    infraestrutura (correção registrada no ADR);
  - sem cache entre execuções (Decisão 4); a otimização O1, paralela e sem estado, é opcional;
  - "Rodada atual", "Última rodada" e o contrato do `current-round.json` estão na Decisão 3 do ADR, na
    **versão enxuta da D-037** decidida pelo dono. Entram:
    - as abas;
    - os jogos por dia, com horário de Brasília e status;
    - a tabela "O que mudou desde o início da rodada", com o limiar de ruído e sem variação se o
      `model_version` mudar;
    - o aviso de atualização.

    Ficam fora: efeito por jogo, chance antes do jogo, faixas continentais e próxima rodada.
  - Contrato mínimo:
    - `kickoff_utc` (só com horário confirmado) e `source_match_id` em cada partida do `predictions.json`;
    - `current-round.json` com `updated_at`, `round.state` (`in_progress` ou `finished`), `starts_on`,
      `ends_on`, `match_ids`, `rescheduled_match_ids` e `baseline`. O `baseline` é a visão do `rounds.json`
      na véspera da rodada, com `model_version`, `n_simulations`, `reconstructed` e os valores por clube.
  - A rodada que começa hoje já aparece como "Rodada atual" na publicação das 06:17.
- **Evidência:** ADR com contexto, quatro decisões, contrato com exemplo fictício, alternativas e consequências.
  Desenho conferido contra o código do `main` em `c0310f8`:
  - mapa de status do adaptador (`football_data_org.py`: `IN_PLAY`, `PAUSED` e `LIVE` → `scheduled`);
  - `MatchRecord` só com `match_date` (`contracts.py`);
  - `round_cutoffs` (véspera de cada rodada) e `RoundViewInfo` (`partial`, `changes`) para a base da variação;
  - `publish-site.yml` (agendamento `17 9 * * *`, `concurrency: publish-site`);
  - tempos de `docs/architecture/deploy.md`.
  Nenhum teste foi rodado: a entrega é só documentação.
- **Premissas e limitações:**
  - **a verificar pelo 07**: `workflow_dispatch` disparado pelo `GITHUB_TOKEN` inicia o `publish-site`;
    filtros de data da API (UTC) cobrindo o dia em Brasília; leitura de caches por pull requests (só reforça
    a Decisão 4);
  - **a medir pelo 01**: o atraso do placar no plano gratuito (R20);
  - a promessa de 30 a 60 min é estimativa, a confirmar no ensaio.
- **Próximos responsáveis, na ordem:**
  1. **01**: `kickoff_utc` e `kickoff_time_confirmed` no silver e no gold (Decisão 2);
  2. **04**: campos novos no `MatchPrediction`, `current-round.json`, rota na API e constantes em `config.py`
     (Decisões 2 e 3; o 04 tem handoff explícito para editar `export_static_api` e esse trecho de `config.py`);
  3. **06**: auditoria de 1 e 2;
  4. **07**: `atualizar-rodada.yml`, `inputs` e `run-name` do `publish-site`, `check_site_artifact.py` e ensaio em
     `dry-run`;
  - **08**, já, em paralelo: revisar a D-037 para o escopo v1. Trocar os campos provisórios pelos do contrato
    (mapeamento na Decisão 3) e tirar `pre_match`, `match.impact`, as faixas continentais e a próxima rodada;
  - **05**: escopo v1 da Decisão 3 sobre uma fixture sintética, com merge depois do export do 04;
  - **06** e **00**: pareceres antes de o dono criar `MATCH_UPDATES = on`.
- **Ação do dono do produto:** nenhuma agora. No fim, criar a variável `MATCH_UPDATES = on`.

## Agente 01: horário do jogo no silver e no gold, passo 1 do ADR-0009 (2026-10-28) — entregue, aguarda auditoria do 06

- **O que mudou** (branch `data/kickoff`, a partir de `02eb123`):
  - `contracts.py`: `MatchRecord` ganha `kickoff_utc: datetime | None` (convertido para UTC; sem fuso é
    recusado) e `kickoff_time_confirmed: bool | None`. O validador exige que `match_date` seja a data de
    `kickoff_utc` em America/Sao_Paulo, que `kickoff_utc` venha com a confirmação e que `True` venha com
    horário. Sem os dois campos, o registro continua válido;
  - `data_pipeline/sources.py`: `RawMatch` com os dois campos (padrão `None`);
  - `data_pipeline/football_data_org.py`: `kickoff_of(utcDate, status)`. Horário confirmado com `TIMED`,
    `IN_PLAY`, `PAUSED`, `LIVE` e `FINISHED`. `SCHEDULED`, `POSTPONED`, `SUSPENDED` e `CANCELLED` às
    00:00:00Z são jogos **só com data**: sem `kickoff_utc`, confirmação `False`, e `match_date` = dia do
    `utcDate`, sem conversão. Com outro horário, ou `AWARDED`: `kickoff_utc` provisório e `False`;
  - `data_pipeline/ingest.py`: duas colunas novas no fim da silver e do gold (`SILVER_MATCH_COLUMNS`);
    `with_kickoff_columns` (tipos estáveis; silver antiga sem as colunas fica com NA); `read_matches` as
    cria. `detect_changes` registra mudança de horário só quando a versão anterior já o tinha.
    `confirmed_kickoff_utc(kickoff_utc, kickoff_time_confirmed) -> str | None` é a regra do
    `MatchPrediction.kickoff_utc` do 04;
  - `data_pipeline/validation.py`: `kickoff_issues` (`kickoff_date_mismatch`, erro) dentro do
    `run_quality_checks`;
  - `tests/unit/test_kickoff.py` (31 testes) e 2 jogos `SCHEDULED` na fixture sintética
    `tests/fixtures/football_data_org_synthetic.json`: um só com data às 00:00Z e um com horário provisório.
    O jogo `TIMED` às 00:30Z (21h30 em Brasília, vira o dia em UTC) já estava lá;
  - `docs/data-sources/catalog.md`: seção "Horário do jogo" e linha do football-data.org.
- **Achado de dados (corrigido aqui)**: o football-data.org devolve `SCHEDULED` com `utcDate` às 00:00:00Z
  (só a data). A conversão para Brasília punha esses jogos **um dia antes**. Na ingestão de 2026-10-27
  são 41 jogos: os 40 das rodadas 35 a 38 e o adiado da rodada 21. As datas do marcador batem com a
  tabela básica da CBF (21: 29/07; 35: 18/11; 36: 21/11; 37: 28/11; 38: 02/12). Com a correção, os 41
  avançam 1 dia e o `changes.jsonl` registra 41 linhas `match_date`. Nenhum jogo encerrado ou com
  horário confirmado muda.
- **Evidência** (Python da `.venv` da pasta principal, com `PYTHONPATH` da worktree; o import resolve para
  `.../worktrees/agent-adf2c37338c729fa2/src/brasileirao/__init__.py`):
  - `pytest -q`: 597 passed, 1 skipped (eram 566 passed antes da mudança);
  - `ruff check .`: All checks passed. `ruff format --check .`: 165 files already formatted. `mypy`:
    Success, no issues found in 50 source files;
  - ingestão real `brasileirao ingest --season 2026` (sem `--fetch`, raw `v4-20261027T205022Z` e
    Adão Duque v18) com `BRASILEIRAO_ROOT` numa cópia dos dados no scratchpad (a pasta principal não foi
    tocada). Resultado: 9.545 partidas. Em 2026: 319 `finished` e 20 `scheduled` com horário confirmado,
    40 `scheduled` e 1 `postponed` só com data. **0 violações do invariante em 339 jogos com horário.**
    Nenhuma partida de 2003–2025 tem horário. A diferença para a silver anterior são só 41 células
    `match_date`;
  - idempotência: a segunda ingestão sobre a mesma entrada deixou `matches.csv`, `changes.jsonl`,
    `sources.json`, `cards_by_match.csv` e `matches_model.csv` com o mesmo SHA-256 (`sha256sum -c` OK);
  - `brasileirao validate --reference-date 2026-10-27`: erros False, sem `kickoff_date_mismatch`.
    Continua o aviso já conhecido do adiado da rodada 21, agora com a data 2026-07-29;
  - `hora` do Adão Duque contra o football-data.org em 2024–2025: a até 5 min em 755 de 760 jogos.
- **Premissas e limitações:**
  - **Atraso da fonte no plano gratuito: não medido; fica para o ensaio (`dry-run`).** Nenhuma chamada à API
    foi feita. Às 18h59 em Brasília nenhum jogo do dia tinha começado, e uma chamada só não mede atraso.
    O `lastUpdated` não serve de medida, porque há atualizações em lote: 12 jogos com o mesmo
    `2026-10-26T20:20:24Z`. Os 2 jogos encerrados mais recentes têm `lastUpdated` 3 h 30 a 4 h depois do
    fim estimado. Isso é só um limite superior, mas, se for o atraso real, a checagem às 2 h 10 quase
    nunca acha o jogo encerrado (R20). A página de preços diz só "Scores delayed" e "Schedules delayed",
    sem números;
  - a regra das 00:00Z vale para jogo sem horário. Um jogo realmente marcado para 21h em Brasília e depois
    adiado ficaria com o dia UTC (+1). O risco é aceito porque o jogo adiado não tem data válida;
  - a contagem "Datas fora da tolerância" da conferência de 2026 no catálogo foi feita com as datas
    antigas. Os 41 jogos mudaram, então o 01 precisa refazer a conferência na próxima ingestão (o raw do
    `brasileirao-dataset` não foi copiado para o scratchpad);
  - a silver e o gold reais da pasta principal **não** foram regravados. A próxima ingestão de publicação
    faz isso e registra os 41 `match_date` no `changes.jsonl`;
  - `hora` do Adão Duque não usada (motivos no catálogo).
- **Próximos responsáveis:**
  - **06**: auditar o passo 1. Conferir o invariante, a regra das 00:00Z e a idempotência, e se a validação
    temporal continua por `match_date`;
  - **04**: no `_match_predictions` (com handoff do 00 para o `pipeline.py`) e no export, preencher
    `MatchPrediction.kickoff_utc` com `confirmed_kickoff_utc(match.kickoff_utc, match.kickoff_time_confirmed)`
    e `source_match_id` com a coluna do gold que já existe. As colunas chegam pelo `read_matches` do
    `matches_model.csv`;
  - **07/01**: no ensaio, registrar para cada jogo a hora em que o `FINISHED` aparece pela primeira vez
    (medida do R20);
  - **00**: ciente da mudança de data dos 41 jogos (rodadas 35 a 38 e o adiado da 21), que afeta o
    `round_cutoffs` e a janela da rodada do ADR-0009 (agora no dia certo).

## Agente 04: horário no export e `current-round.json`, passo 2 do ADR-0009 (2026-10-28) — entregue, aguarda auditoria do 06

Branch `api/current-round` (sobre `data/kickoff` do 01). Sem merge na `main`.

- **O que mudou:**
  - `storage/schema.py`: `MatchPrediction.kickoff_utc` (ISO 8601 UTC, só confirmado) e `source_match_id`,
    opcionais; modelos `CurrentRound`, `CurrentRoundInfo` e `RoundBaseline`. `SNAPSHOT_SCHEMA_VERSION` 1.3
    (aditivo; snapshot 1.2 continua legível, com os campos `null`);
  - `pipeline.py` (handoff do ADR): `_match_predictions` preenche os dois campos e mantém `postponed` e
    `cancelled` no `status` de jogo sem resultado (antes saía sempre `scheduled`; o `app.js` só compara
    com `finished`, então nada quebra). `export_static_api(..., now=None)` grava
    `data/api/seasons/{s}/current-round.json`;
  - `config.py`: `CURRENT_ROUND_SCHEMA_VERSION = "1.0"`, `ROUND_WINDOW_DAYS = 4`, `STALE_RESULT_HOURS = 48`;
  - `storage/current_round.py` (novo): regras da Decisão 3; rota `GET /api/seasons/{s}/current-round`;
  - testes: `tests/unit/test_current_round.py` (25) e `tests/integration/test_current_round_export.py` (17),
    sintéticos, mais 2 na `test_api.py`. `test_provenance.py`: a checagem do schema passou de `== "1.2"` para
    `>= 1.2` (consequência direta do 1.3; o 06 confere);
  - `docs/architecture/api.md`.
- **Evidência** (Python da `.venv` da pasta principal, `PYTHONPATH` da worktree; o import resolve para a
  worktree): `pytest -q` 641 passed, 1 skipped; `ruff check` e `ruff format --check` OK; `mypy` sem erros em
  51 arquivos. Fumaça com a ingestão do 01 copiada para o scratchpad (`a04_current_round`), 2.000/500/500
  simulações: `simulate --history-from-round 28`, `review-rounds`, `export-web` às 19h10 de 28/10 em
  Brasília → rodada 33 `in_progress`, 2026-10-28 a 2026-10-31, 10 jogos com horário, nenhum remarcado,
  ponto de partida 2026-10-26 (visão da rodada 32), 20 clubes. Regras do contrato conferidas por script:
  ids existem, listas disjuntas, versões iguais às do `predictions.json`, `baseline.teams` = clubes e
  valores da visão citada, nenhum placar fora de `finished`. `publication-gate`: 0 achados.
  `check_site_artifact.py --seed 2026`: 0 achados. Com outros relógios sobre o mesmo snapshot: 27/10 →
  rodada 32 `finished`; 28/10 às 23h de 27/10 em Brasília → 32; 03/11 → 34 `in_progress`. A rodada 21 fica
  com 3 jogos em `rescheduled_match_ids`, e o adiado (data original) conta como resolvido.
- **Premissas e limitações:**
  - jogo sem `kickoff_utc` conta como iniciado no fim do dia em Brasília (hipótese mais tardia) para a regra
    das 48 h;
  - "jogo atrasado de outra rodada" = jogo fora da janela da própria rodada; jogos de outra rodada dentro da
    janela dela não entram (rodadas sobrepostas não se misturam). Jogos com `round` nulo não entram;
  - `baseline.teams` traz só `title`, `top4` e `relegation` (a visão tem também pontos e posição);
  - `baseline` é `null` se a revisão for de outro `data_version`; clubes diferentes fazem o export falhar;
  - **para o 00:** a revisão tem a visão da pré-temporada (rodada 0, véspera da rodada 1). Pela regra geral
    ("maior `reference_date` anterior a `starts_on`"), a rodada 1 **tem** ponto de partida quando o
    `rounds.json` existe; o `baseline: null` só ocorre sem revisão ou sem visão anterior. O ADR cita "rodada
    1" como o caso sem ponto de partida; se a intenção for `null` sempre na rodada 1, é uma decisão nova;
  - a API calcula a rodada com o relógio da requisição; o export, com o do `export-web`.
- **Próximos responsáveis:**
  - **06**: auditar o passo 2 (regras do contrato, `status` `postponed`, campos novos, teste do schema);
  - **07**: estender o `check_site_artifact.py` ao `current-round.json` e usar `source_match_id`/`kickoff_utc`;
  - **05**: o export real existe nesta branch; ler `current-round.json` e os campos novos do `predictions.json`;
  - **00**: decidir o caso da rodada 1 acima e o merge depois do 06.

## Agente 05: aba da rodada, versão enxuta (ADR-0009, Decisão 3; D-037) (2026-10-28) — implementada contra fixture sintética, aguardando o export do 04

- **O que mudou** (branch `web/aba-rodada`, sem merge):
  - `apps/web/assets/current-round.js` (novo): junta `current-round.json` ao `predictions.json`, regra da aba
    padrão, status dos jogos, tabela "O que mudou desde o início da rodada" com o limiar de ruído da D-037
    (`n0` = `baseline.n_simulations`, `n1` = `predictions.n_simulations`), sem variação se o `model_version` difere;
  - `app.js`: aba "Rodada atual"/"Última rodada" antes de Título, G4 e Rebaixamento (`#/inicio/rodada`);
    `overdueWarning` passa a usar o dia de Brasília do `generated_at` (antes, o dia UTC: publicações depois das
    21:00 marcariam jogos do próprio dia como atrasados) e só conta jogos `scheduled`;
  - `styles.css`: grade de duas linhas até 560 px, `.visually-hidden`, linha do jogo; `index.html`: o script novo;
  - `docs/architecture/frontend.md`: uma frase.
- **Evidência:** Chrome headless (CDP), fuso do aparelho forçado em `Asia/Tokyo` e relógio fixado por estado:
  rodada em andamento, rodada que começa hoje, última rodada, rodada 1 sem `baseline` e pré-temporada
  (`round: null`, sem aba), em 375 e 1280 px, claro e escuro: 20 capturas, rolagem horizontal 0, nenhum erro de
  JS (só os 404 já existentes das sondas `/api/...` do site estático). Extras: regra 2 da aba padrão (02/11 23:00 →
  "Última rodada"; 03/11 00:30 → disputa em destaque), `model_version` diferente (nota da D-037, sem variação),
  `#/inicio/rodada` sem rodada (cai na disputa em destaque). Export real atual (sem `current-round.json`): HTML de
  `main` e da barra de referência idêntico ao do `main` (`02eb123`) em `#/`, `#/inicio/{titulo,g4,rebaixamento,rodada}`,
  `#/classificacao`, `#/partidas` e `#/metodologia`, em 375 e 1280 px. `pytest` 566 passed, 1 skipped; `ruff` e
  `mypy` sem erros. Fixtures sintéticas e capturas só no scratchpad (não versionadas).
- **Premissas e limitações:**
  - textos sem definição na D-037, a revisar pelo 08: título do grupo "Fora das datas da rodada" (jogos de
    `rescheduled_match_ids`), "Remarcado e disputado em {dia}." (remarcado já encerrado), legenda da tabela
    ("Embaixo de cada chance, a variação… "=" quando a diferença fica dentro do ruído…"), linha fina da rodada
    sem `baseline` ("Cada placar entra depois do apito final, com atraso.", sem "As chances abaixo…");
  - rodada 1 sem `baseline`: sem bloco "O que mudou" (pedido do 00); a lista "Maiores movimentos" da D-037 entrou;
  - com nenhum jogo encerrado, a tabela mostra os valores de agora sem variação (mesmos resultados do início);
  - "do/da {Clube}": só `chapecoense` usa "da";
  - `kickoff_utc` ausente vira "a definir"; `current-round.json` com `model_version`/`data_version` diferentes do
    `predictions.json` esconde a aba (tratado como erro de carga, D-037 item 3).
- **Próximo responsável:** 04 (export `current-round.json` e campos `kickoff_utc`/`source_match_id`); depois o 05
  repete a conferência com o export real e só então pede merge; 08 revisa os textos acima; 06 audita.

## Agente 07: `atualizar-rodada.yml` e inputs do `publish-site` (ADR-0009, Decisão 1; 2026-10-28) — em andamento: código e testes prontos, ensaio pendente

- **O que mudou** (branch `deploy/atualizar-rodada`, a partir de `02eb123`; nada na `main`):
  - `.github/workflows/atualizar-rodada.yml` (cópia idêntica em `infrastructure/github-workflows/`):
    crons `37 15 * * *` e `37 21 * * *` (12:37 e 18:37 em Brasília) e `workflow_dispatch` com a
    janela (`auto`, `tarde`, `noite`). Só na `main`, com `PUBLISH_ENABLED == 'true'` e
    `MATCH_UPDATES != 'off'`. `permissions: {}` no workflow; `contents: read` e `actions: write` só no
    job. `timeout-minutes: 360`. O token do football-data.org e o `GH_TOKEN` só no passo que chama as
    APIs.
  - `infrastructure/scripts/match_updates.py` (biblioteca padrão, `python -I`): 1 chamada por disparo
    (`dateFrom = dia`, `dateTo = dia + 2`, filtro local pelo dia em `America/Sao_Paulo`),
    `check_at = início + 2 h 10`, agrupamento por `check_at`, sono até cada grupo, 1 chamada por grupo,
    nova tentativa em 30 min dentro do prazo de 5 h 50, `POSTPONED`/`SUSPENDED`/`CANCELLED`/`AWARDED`
    para a publicação diária, janela da tarde (`check_at` antes de 18:30) e da noite (o dia inteiro,
    o que recolhe os jogos da tarde não publicados). `MATCH_UPDATES`: `off` não faz nada, `on`
    dispara, o resto (ausente, `dry-run`) só registra no log e no resumo. A função de decisão e o laço
    recebem relógio, sono e chamadas externas injetados.
  - `.github/workflows/publish-site.yml`: inputs `trigger` (`manual`/`match`) e `match_ids`, `run-name`
    com o gatilho, passo `Conferir os inputs` (expressão regular, só por variável de ambiente) e
    gatilho no resumo. `concurrency: publish-site` mantido.
  - `tests/unit/test_match_updates.py` (51 testes, sintéticos, sem rede) e 13 casos novos em
    `tests/unit/test_workflows.py`.
  - `docs/architecture/deploy.md`: runbook "Atualização depois de cada jogo" (como funciona,
    interruptores, como ver o dry-run, custo).
- **Evidência** (Windows, `.venv` da pasta principal com `PYTHONPATH` apontando para o `src` da
  worktree; import conferido em `.claude/worktrees/agent-a06ff014f24f95ef2/src/brasileirao`):
  - `pytest -q`: 634 passed, 1 skipped;
  - `ruff check src apps tests scripts infrastructure`: sem achados; `ruff format --check`: 108 arquivos
    formatados; `mypy` (pacote): sem achados; `mypy --strict` no script e nos dois testes: sem achados;
  - `actionlint` nos 3 workflows: código de saída 0;
  - `MATCH_UPDATES=off python -I infrastructure/scripts/match_updates.py --site-url ...`: termina sem
    chamada, resumo "nada a fazer"; sem `FOOTBALL_DATA_ORG_TOKEN` em `dry-run`: código de saída 1.
  - Documentação do GitHub ("Triggering a workflow from a workflow",
    <https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow>,
    consultada em 2026-10-28): eventos do `GITHUB_TOKEN` não criam execuções, exceto
    "`workflow_dispatch` and `repository_dispatch` events always create workflow runs".
- **Premissas e limitações:**
  - **a verificar no ensaio**: o `gh workflow run` com o `GITHUB_TOKEN` de fato inicia o `publish-site`
    (a documentação diz que sim; só a primeira execução com `MATCH_UPDATES = on` prova);
  - **depende do 04**: sem `source_match_id` no `predictions.json` publicado, o estado do site é
    "desconhecido" e todo jogo `FINISHED` conta como "publicar" (a noite pede uma publicação extra para
    os jogos da tarde já publicados). Com o campo, a regra "já publicado" passa a valer sem mudar o
    script;
  - **pendente (07)**: estender o `check_site_artifact.py` ao `current-round.json` (regras do contrato
    do ADR-0009), depois de o 04 criar o export; O1 (paralelismo) não feito;
  - semântica do `dateTo` da API (inclusivo ou exclusivo) não confirmada na documentação do
    football-data.org; o pedido até `dia + 2` com filtro local cobre os dois casos;
  - jogo `SCHEDULED` (sem horário confirmado) com início no futuro não entra na fila; se o horário for
    confirmado no mesmo dia, só a execução seguinte o vê;
  - se a publicação disparada falhar, o GitHub avisa por e-mail e a publicação diária refaz tudo; falha
    do `gh workflow run` fica registrada no log e a execução continua.
- **Próximo responsável:**
  - **06**: auditar o script e os testes (decisão, janela, prazo, nada de placar no log) e os inputs do
    `publish-site`;
  - **00**: revisar e decidir o merge na `main` (o 07 não fez merge);
  - **04**: `source_match_id` e `kickoff_utc` no `predictions.json` e o `current-round.json`;
  - **07**, depois do 04: `check_site_artifact.py` com o `current-round.json`; depois do merge, ensaio
    de um dia de jogos com `MATCH_UPDATES` ausente, comparando o resumo com os horários reais;
  - **dono do produto**: nada agora. Depois do ensaio e dos pareceres, criar `MATCH_UPDATES = on`.

## Agente 07: `check_site_artifact.py` com o `current-round.json` (ADR-0009; 2026-10-28) — entregue na branch `deploy/check-current-round`, aguarda auditoria do 06

- **O que mudou:**
  - `infrastructure/scripts/check_site_artifact.py`: reprova placar em jogo não `finished` no
    `predictions.json` e checa o `current-round.json` (exigido quando o snapshot tem jogos):
    `schema_version` em `("1.0",)`; `season`, `updated_at` (= `generated_at`), `model_version` e
    `data_version` iguais aos do `predictions.json`; ids de `match_ids` e `rescheduled_match_ids` no
    `predictions.json` e listas disjuntas; `baseline` (se não nulo) com o `model_version` do snapshot,
    exatamente os clubes de `predictions.teams`, `reference_date < starts_on` e `title`/`top4`/`relegation`
    iguais aos da visão do `rounds.json` com a mesma data. `round` nulo passa. A saída só tem ids,
    datas e versões; a linha de resumo ganhou "rodada atual: N (estado)";
  - `tests/unit/test_check_site_artifact.py`: export sintético com `current-round.json` e 30 casos
    novos; `tests/unit/test_match_updates.py`: 2 casos com um `predictions.json` no formato 1.3;
  - `docs/architecture/deploy.md`: regras novas do item G5.
- **`match_updates.py` (sem mudança):** "já publicado" = `source_match_id` do `predictions.json` publicado
  com status `finished`; jogo sem `source_match_id` é ignorado; o export do 04 traz o campo, então a
  regra vale sem mudar o script. No export de fumaça, os 380 jogos de 2026 têm `source_match_id` do
  football-data.org (fonte da temporada em `sources.json`), o mesmo id que o script lê da API.
- **Evidência:**
  - `pytest -q`: 740 passed, 1 skipped; `ruff check`/`ruff format --check`: ok; `mypy`: 51 arquivos, sem
    erros; workflows não mudaram (actionlint não se aplica);
  - fumaça: cópia nova do export de fumaça do 04, `export-web --season 2026` com o código desta branch
    (`PYTHONPATH` na worktree, import confirmado), `_site` = `apps/web` da branch + export, e
    `python -I check_site_artifact.py --site-dir _site --season 2026 --seed 2026`: "snapshot
    2026-10-26 | modelo cmp-elo-ad-0.3.0 | pontos no histórico: 5 | visões por rodada: 33 | rodada
    atual: 33 (in_progress)", aprovada, 0 achados (rodada 33: 10 jogos, 0 remarcados, baseline de
    2026-10-26 com 20 clubes).
- **Premissas e limitações:** valores do baseline comparados por igualdade exata (os dois vêm do mesmo
  float serializado); com várias visões na mesma data, basta uma coincidir; `schema_version` novo do
  `current-round.json` exige atualizar `CURRENT_ROUND_SCHEMA_VERSIONS`; se uma temporada vier de fonte
  com outro id (Adão Duque), o "já publicado" não casa e o jogo é republicado (erro seguro).
- **Próximo responsável:** **06** audita as regras e os testes; **00** decide o merge em `integ/rodada`
  (o 07 não fez merge); **07** segue com o ensaio de um dia de jogos depois do merge na `main`.

## Auditoria do Agente 06 do ADR-0009 (integ/rodada c71fca3), 2026-10-29

Registrado pelo orquestrador a partir do relatório do 06, que auditou sem editar arquivos.

- **Veredito**: aprovado com condições.
- **Evidência**:
  - **Checagens**: pytest 740 passed / 1 skipped; ruff e format ok; mypy sem erro em 53 arquivos;
    actionlint 0 erros (sem shellcheck).
  - **Export reproduzido** com o código da branch (raw v4-20261027T205022Z, semente 2026,
    100k/10k/20k):
    - publication-gate aprovado (0 achados) e check_site_artifact aprovado (0 achados);
    - rodada atual 33 in_progress, baseline 2026-10-26 igual ao rounds.json.
  - **Sem regressão contra o main** na mesma semente: as chances são idênticas, com diferenças de no
    máximo 3e-12. As únicas mudanças são as esperadas:
    - schema 1.3;
    - `kickoff_utc` e `source_match_id` nos jogos;
    - um jogo `postponed` preservado;
    - o current-round.json novo.
  - **Datas**: as 41 datas que avançam um dia foram reproduzidas (rodada 21 adiada; rodadas 35 a 38,
    10 jogos cada; quarta e sábado).
  - **Placar parcial**: nenhum (IN_PLAY → scheduled; 0 placares fora de finished).
  - **C4**: sem achados.
  - **`source_match_id` público**: aceito. É ID opaco da fonte atribuída (ADR-0009) e fica fora do
    git.
- **Condições, resolvidas pelo orquestrador nesta branch**:
  - **C1**: o aviso de atraso em `apps/web/assets/current-round.js` dizia "em geral de 30 minutos a 1
    hora", o que é falso com `MATCH_UPDATES` em dry-run e não foi medido. Agora diz "na atualização
    seguinte do site […]. Isso pode levar algumas horas.". O 08 revê o texto depois do dry-run.
  - **C2**: a regex do trigger no `publish-site` passou a `^(manual|match)?$`, portável e com a mesma
    semântica. As duas cópias do workflow foram atualizadas.
- **Menor resolvido**: `http.client.HTTPException` agora é capturada em `match_updates.py`, nas duas
  consultas.
- **Pendentes, não bloqueiam**:
  - possível dispatch duplicado tarde/noite com `on`;
  - `overdueWarning` usa `window.CurrentRound` sem checar se o script carregou.
- **Dry-run de um dia, a observar**:
  - horário real dos crons;
  - plano com `início + 2h10`;
  - **atraso do FINISHED na fonte** (medida principal): primeiro "publicar" de cada jogo contra o
    apito final real;
  - nenhum `trigger=match` disparado;
  - logs sem placar e sem token;
  - o diário das 06:17 do dia seguinte passa no "Conferir os inputs".
- **Próximo**: o 07 acompanha o dry-run. Depois, o 00 e o 06 dão o parecer para ligar
  `MATCH_UPDATES=on`.

## Agente 08: mosaico em bolinhas de 1%, quadros de 100 (D-037, 2026-10-29)

- **O que mudou**: `apps/web/assets/app.js` (`raceMosaic` e `allocateDots` passam a usar 1 bolinha = 1 ponto
  percentual, 100 por vaga, em quadros de 10 × 10) e `styles.css`. Uma versão com uma linha por clube foi testada
  e descartada a pedido do dono do produto.
- **Evidência**: capturas do Edge headless em 1280 px (rebaixamento: 4 quadros, 400 bolinhas; título: 1 quadro) e
  520 px (G4 em 2 × 2), sem rolagem horizontal.
- **Observação**: a API local em 127.0.0.1:8001 foi religada com o código atual (venv do projeto); ela só entrega
  snapshots publicáveis (ADR-0008), então o site usa o JSON estático até haver um.

## Série B: fontes, regras com playoffs, simulação e site em `/serie-b/` (ADR-0010; 2026-10-29)

Registrado pelo orquestrador (00), que implementou na sessão as partes de 01, 03, 02, 04/05 e 07 seguindo
os contratos. Nenhum subagente executou nada. O desenho e as limitações estão no ADR-0010.

- **O que mudou:**
  - fontes e composição: `src/brasileirao/serie_b/` (`sources.py`, `ingest.py`),
    `data/reference/clubs_serie_b.csv` e `data/reference/serie_b_source_pins.json`;
  - regras: `competition_rules/seasons/serie_b_2026.toml` e `serie_b/rules.py`;
  - modelo: `serie_b/playoffs.py`, `forecast.py` e `backtest.py`;
  - export, gate e CLI: `schema.py`, `gate.py` e `cli.py` (`python -m brasileirao.serie_b.cli ingest|backtest|forecast|export-web|gate`);
  - `config.py` ganhou só caminhos novos;
  - site: `apps/web-serie-b/` (página única com o mesmo nome e a mesma paleta aprovados);
  - workflow: `publish-site.yml` (as duas cópias), com os passos da Série B depois das checagens da Série A e `continue-on-error`;
  - `.gitignore`: `data/serie_b/` e `apps/web-serie-b/data/` ignorados; exceção para `data/gold/serie_b_backtest_report.json`;
  - testes: `tests/unit/test_serie_b.py` (34, sintéticos) e 4 casos em `test_workflows.py`;
  - docs: ADR-0010, catálogo, regras, validação e roadmap (fase 8).
- **Evidência:**
  - `serie_b.cli ingest --fetch`: 3.420 jogos (9 temporadas); 2026 com 350 encerrados, 30 sem placar e
    corte em 2026-10-27; conferência de 2025 com 57 jogos e 0 divergências;
  - backtest: log loss 1,0404 contra 1,0545 da taxa base (2021–2025);
  - `forecast` com 100 mil simulações e semente 2026 em 11 s; `gate`: aprovado, 0 achados;
  - interface conferida no navegador a 375 px (sem rolagem horizontal, sem erro de console);
  - `pytest -q`: 779 passaram; `ruff check`, `ruff format --check` e `mypy` (60 arquivos) sem achados;
  - YAML do workflow válido; **actionlint não executado** (não instalado nesta máquina).
- **Premissas e limitações:** a Wikipédia não traz data nem rodada, então a ordem de 2026 é imputada e o
  restante da temporada é simulado com ratings fixos, num lote só. A procedência dos resultados do
  openfootball é de segunda mão (risco aceito pelo dono). Não há cartões. Os hiperparâmetros vêm da Série A.
- **Próximo responsável:**
  - **06**: parecer (fontes, imputação, playoffs, gate, workflow) antes do deploy;
  - **08**: textos da página e, se for o caso, cor própria da Série B;
  - **01**: fonte de datas de 2026;
  - **07**: acompanhar a primeira execução com `/serie-b`;
  - **dono do produto**: autorizar o push e a execução do `publish-site`.

### Auditoria do 06 (subagente, sem edição) e resolução das condições, 2026-10-29

- **Veredito do 06**: aprovado com condições; nada bloqueante. Checagens reproduzidas pelo 06: pytest 768,
  ruff, format, mypy, `serie_b.cli gate` (0 achados), C4 do delta (`git check-ignore` em `data/serie_b/` e
  `apps/web-serie-b/data/`; relatório de backtest sem `club_id`).
- **Resolvido pelo orquestrador:**
  - **M1** (Wikipédia sem conferência; data de corte sem limite):
    - a ingestão confere a matriz contra a predefinição de classificação (V/E/D/GP/GC por clube e mesmo `update`);
    - falha com ajuste de pontos;
    - a data de corte não pode passar da data da coleta;
    - o gate reprova `reference_date` no futuro ou posterior à coleta.
  - **M2**: o gate confere todas as marcações aritméticas (`promoted_direct`, `top6`, `out_of_top2`,
    `out_of_top6`, `relegated`, `safe`) contra as simulações.
  - **M3**: o `forecast.json` antigo só volta ao ar se passar no `gate --standalone` com o app novo; senão
    `/serie-b` sai do artefato.
  - **M4**: texto do método corrigido (vale para todo clube que não jogou a B no ano anterior) e limitação
    registrada no ADR-0010 e em validation.md.
  - **Baixos**:
    - B1: divergência na conferência de 2025 faz a ingestão falhar;
    - B5: testes do mando, de `clinched_flags` positivo, do gate e da conferência;
    - B6: atribuição "colaboradores da Wikipédia" com links das licenças e "melhor posição na
      classificação final";
    - B7: aviso quando não há forecast no ar.
  - O próprio gate pegou um erro meu na soma de playoff (esperava 6 em vez de 4), corrigido.
- **Ficam registrados, sem mudança:**
  - B2: pins conferidos só no fetch, e o workflow sempre faz fetch;
  - B3: backtest por temporada desde 2018;
  - B4: W.O. nos ratings;
  - B8: valores fixos residuais;
  - actionlint não executado nesta máquina;
  - falha de teste da Série B bloqueia a Série A pelo `pytest` do workflow (aceito).
- **Evidência:**
  - `serie_b.cli ingest --fetch`: conferência de 2026 ok, matriz igual à classificação;
  - gate: 0 achados, e `gate --standalone` também 0;
  - `pytest -q`: 779 passaram; ruff, format e mypy sem achados.
- **Reauditoria do 06** (mesma data): **aprovado para o commit e o deploy**. Repetiu pytest (779), ruff, format, mypy, `gate` e `gate --standalone` (0 achados) e o C4 do delta. Risco residual do regex de `adjust_points` com sinal "+" corrigido pelo orquestrador, com teste. Pendentes: actionlint antes do push (não instalado nesta máquina) e a primeira execução com `workflow_dispatch`, conferida pelo 07 no resumo (linha da Série B e `outcome` do passo).

## Pendências do ADR-0010 (2026-10-29, segunda rodada)

Registrado pelo orquestrador (00), que executou as partes de 02, 08 e 01 seguindo os contratos.

- **O que mudou:**
  - **02:** `serie_b/tuning.py` e o comando `serie_b.cli tune`; o modelo passa a `serie-b-0.2.0` com
    `data/gold/serie_b_model_config.json` (versionado, só hiperparâmetros) e
    `data/gold/serie_b_tuning_report.json` (só agregados). `forecast` e `backtest` exigem essa
    configuração. O backtest do site passa a 2023–2025. `pipeline.load_model_config` ganhou o parâmetro
    opcional `file_name`, e a Série A não muda;
  - **08:** D-038 (layout próprio só da Série B; regras de tipografia, cor funcional e voz mantidas; sem
    cor de destaque própria). `apps/web-serie-b`: sobretítulo em serifa itálica cinza, sem maiúsculas
    espaçadas, barra 1X2 na convenção da Série A (o vermelho-sinal saiu do dado), "sobe em N% das
    simulações", "não dá mais", "não cai mais", "subiu" e "caiu" só com certeza aritmética, e método
    atualizado;
  - **01:** catálogo com a CBF `blocked` (termos de uso) e a proposta das páginas de clube da Wikipédia
    em inglês, que não foi adotada.
- **Evidência:**
  - `tune`: os parâmetros da Série B foram escolhidos na validação; sem incerteza extra;
  - `backtest`: log loss 1,0365 contra 1,0521;
  - `forecast` com 100 mil simulações e `gate`: aprovado, 0 achados;
  - página conferida no navegador, sem erro de console;
  - pytest, ruff e mypy: ver a auditoria abaixo.
- **Próximo:**
  - **06** audita esta rodada;
  - **00 e dono** decidem a proposta de datas do 01;
  - **07** roda o actionlint.
- **Auditoria do 06 (segunda rodada)**: aprovado para commit e push, sem achados bloqueantes ou médios. Os três baixos foram resolvidos pelo orquestrador:
  - a cobertura de 0,84 e a de agora usam bases diferentes, e o texto passou a dizer isso;
  - "não dá mais" no acesso direto virou "só pelo playoff" quando o clube ainda pode chegar ao 6º;
  - o gate confere o `model_version` do backtest exibido, com teste.
- **07, actionlint 1.7.7**: release oficial; SHA-256 `7f12f180…` conferido contra o arquivo de checksums da release; baixado no scratchpad com autorização do dono. Rodado com `-shellcheck=` nos workflows de `.github/workflows/` e de `infrastructure/github-workflows/`: exit 0 nos dois. Shellcheck não rodou.
- **Decisões do dono (chat, 2026-10-29)**: manter a ordem imputada de 2026, sem adotar as páginas de clube da Wikipédia em inglês.
- **Evidência final**: `pytest -q` com 781 passando; ruff, format e mypy (61 arquivos) sem achados; `serie_b.cli gate` com 0 achados; página sem erro de console.

## Seletor de competições e ligas europeias (ADR-0011; 2026-10-29)

Registrado pelo orquestrador (00), que executou as partes de 01, 03, 02, 04/05, 07 e 08 seguindo os contratos.

- **O que mudou:**
  - seletor de competições (D-039) em `apps/web/index.html` (Série A), `apps/web-serie-b/` e `apps/web-ligas/`;
  - `src/brasileirao/leagues/`: `ranking.py` (desempate configurável), `simulator.py`, `rules.py`, `sources.py`
    (openfootball e football-data.org), `ingest.py` (composição e conferência), `forecast.py`, `schema.py`,
    `validation.py`, `gate.py`, `cli.py`;
  - regulamentos `premier_league_2026.toml` e `la_liga_2026.toml`; cadastros de clubes; `league_source_pins.json`;
  - `config.py` ganhou só caminhos;
  - `data/gold/league_model_config_*.json` e `league_tuning_report_*.json` (só agregados);
  - `apps/web-ligas/` (app único, publicado em `/premier-league/` e `/la-liga/`);
  - `publish-site.yml` (as duas cópias): passos de ingestão (com token), previsão/gate (sem token) e
    inclusão no artefato, com falha isolada por liga. O teste do token passou a exigir que ele só apareça
    nos dois passos de ingestão;
  - testes: `tests/unit/test_leagues.py` (17) e 3 casos em `test_workflows.py`.
- **Evidência:**
  - `leagues.cli <liga> ingest --fetch --conference`: PL com 6.460 jogos (17 temporadas) e LaLiga com 5.700
    (15); conferência 2023/24–2025/26 com 1.140 de 1.140 jogos iguais em cada liga;
  - `tune`: log loss no teste de 0,9821 (PL) e 0,9683 (LaLiga) contra 1,0729 e 1,0652 da taxa base;
  - `forecast` com 100 mil simulações e `gate`: aprovado, 0 achados nas duas;
  - páginas conferidas no navegador num artefato combinado (Série A, Série B, PL, LaLiga), sem erro de console;
  - `pytest -q`: 801 passaram; ruff, format e mypy (72 arquivos) sem achados; actionlint sem achados.
- **Premissas e limitações:**
  - procedência do openfootball não informada (risco aceito), mitigada pela conferência;
  - na PL, o C.17 é aplicado a todos os empates;
  - fair play da LaLiga vira sorteio;
  - cobertura do IC 90% de 85–88% na LaLiga.
- **Próximo:**
  - **06** audita;
  - **03** confere o Handbook da PL 2026/27;
  - **00 e dono** decidem o desenho da Champions League (seção final do ADR-0011).
- **Auditoria do 06 (ADR-0011)**: commit aprovado; push e deploy condicionados ao M1, sem nada bloqueante.
  - **M1** (tabela atual da LaLiga aplicava o Art. 10 em plena temporada): resolvido. Com a temporada em andamento, a tabela atual usa só pontos, saldo e gols; o confronto direto continua em toda simulação. Teste novo; o Deportivo volta ao 11º, à frente do Osasuna.
  - **Baixos resolvidos:**
    - aviso de sorteio próprio de cada liga (`lot_note` no TOML; a PL não tem fair play);
    - `model_version_base` corrigido no código e nos 4 JSON de `data/gold/league_*` (só o metadado; nenhum número mudou);
    - leitura do Art. 10 (b) registrada em `competition-rules.md`.
  - **Baixos registrados, sem mudança:**
    - `[awarded]` do openfootball entra como placar;
    - intervalo entre as chamadas das duas ligas (o retry em 429 cobre);
    - força 0,1 da PL no limite da grade (o 02 amplia na próxima calibração);
    - link do seletor quebrado se uma liga sair do artefato;
    - jogo em andamento aparece na próxima rodada com a chance de antes do jogo.
  - **Evidência final**: `pytest -q` com 802 passando; ruff, format e mypy sem achados; gates da PL e da LaLiga com 0 achados.

## Champions League (ADR-0012; 2026-10-29)

Registrado pelo orquestrador (00), que executou as partes de 01, 03, 02, 04/05 e 07 seguindo os contratos.

- **O que mudou:**
  - `src/brasileirao/europe/`: `sources.py` (parser das copas), `ingest.py`, `ratings.py` (Elo único),
    `simulation.py` (fase de liga e mata-mata), `forecast.py`, `validation.py`, `gate.py`, `cli.py`;
  - `data/reference/clubs_europe.csv` (304 clubes) e `europe_source_pins.json` (48 arquivos);
  - `data/gold/champions_model_config.json` e `champions_tuning_report.json` (só agregados);
  - `apps/web-champions/` em `/champions-league/`;
  - seletor (D-039) com a Champions em todos os sites;
  - a API local monta `/champions-league/`;
  - `publish-site.yml` (as duas cópias) com ingestão, previsão, gate e fallback da Champions;
  - `leagues/sources.py` passa a ignorar jogo "[cancelled]" do openfootball;
  - testes: `tests/unit/test_champions.py` (11).
- **Evidência:**
  - ingestão real: 16.413 jogos e Champions com 54 de 144 jogos;
  - log loss no teste de 0,919, contra 1,015 da taxa base;
  - previsão com 100 mil simulações em cerca de 13 s;
  - gate e `gate --standalone` com 0 achados;
  - página conferida no navegador (36 clubes, rodada 4, sem erro de console);
  - `pytest -q`: 814 passaram; ruff, format e mypy (81 arquivos) sem achados; actionlint sem achados.
- **Próximo:**
  - **06** audita;
  - **03** confere o Art. 21;
  - **dono do produto** autoriza o push.
- **Auditoria do 06 (ADR-0012)**: commit aprovado; push e deploy condicionados a M1 e M2, ambos resolvidos.
  - **M1** (mata-mata real sem trava): `ensure_league_phase_only` faz a previsão falhar quando existe jogo da Champions fora da fase de liga. O workflow então mantém a versão no ar até o mata-mata real ser modelado. Teste novo.
  - **M2** (coluna Playoff mostrava "fora" para quem já garantiu o top 8): agora mostra "já nas oitavas" ou "eliminado".
  - **Baixos resolvidos:**
    - siglas repetidas (Bayern BAY, Bodø/Glimt BOD; 36 siglas únicas na edição);
    - Champions montada na API local mesmo sem o app das ligas;
    - arredondamento (1,86) em `validation.md`.
  - **Baixos registrados:**
    - mando da volta pela posição herdada e Art. 21 (o 03 confere no texto oficial);
    - tabela atual só por pontos, saldo e gols;
    - cerca de 10 chamadas por minuto (o retry em 429 cobre).
  - **Evidência final**: `pytest -q` com 815 passando; ruff, format e mypy sem achados; gate com 0 achados.

## Elo explicado e abas por competição (D-040) e CI com o pandas-stubs novo (2026-10-29)

- **CI:** o `pandas-stubs` 3.1.0.261029, lançado em 2026-10-29, mudou a tipagem de `pd.isna`. O mypy do CI passou a
  falhar em 5 pontos (inclusive em código antigo da Série A), a partir do commit `35fadd6`. O novo `optional_int` em
  `frame_values.py` corrige os 5, com teste, e o `.venv` local foi atualizado para as mesmas versões do CI.
- **D-040:**
  - `src/brasileirao/methods.py` gera `apps/web/assets/methods.json` a partir das configurações e relatórios versionados;
  - `apps/web/assets/methods.js` mostra a explicação do Elo e as abas nos 5 sites;
  - `tests/unit/test_methods.py` reprova arquivo desatualizado.
- **Evidência:** as 5 páginas foram conferidas no navegador num artefato combinado, com a aba da página atual aberta e os
  links entre competições funcionando; os testes passam (contagem no commit).

## Agente 02: exemplos do Elo com dados reais em "Como calculamos" (2026-10-29) — entregue, sem commit; aguarda 08, 07 e 06

- **Pedido do dono do produto:** exemplos de como o Elo é calculado e atualizado, com dois clubes populares de
  desempenho díspar na temporada anterior, em cada competição.
- **O que mudou:**
  - `src/brasileirao/ratings/examples.py` (novo): reproduz o estado do motor com subclasses instrumentadas de
    `RatingEngine` e `GlobalElo` e gera, por competição, a virada de temporada (regressão ou regra de clube novo), a
    trajetória da temporada anterior e o último jogo até a data de referência, com a conta conferida contra o motor;
  - um `elo-examples.json` por site, só com a competição daquele site, ao lado do `forecast.json`:
    `data/` na raiz (Série A), `serie-b/data/`, `premier-league/data/`, `la-liga/data/` e `champions-league/data/`;
  - geração no `forecast` da Série B, das ligas e da Champions e no `export-web` da Série A
    (`src/brasileirao/cli.py`, do 00); cópia no `export-web` de cada competição;
  - os gates `serie_b/gate.py`, `leagues/gate.py` e `europe/gate.py` aceitam `elo-examples.json` em `data/` e
    reprovam o arquivo se ele for de outra competição ou de outra data de referência que o `forecast.json`;
  - clubes fixados em `EXAMPLE_CLUBS`: Série A, Internacional e Flamengo; Série B, Sport (rebaixado da Série A, mostra a
    regra de clube novo) e Goiás; Premier League, Liverpool e Manchester United; LaLiga, Barcelona e Sevilla;
    Champions, Bayern de Munique e Liverpool (no lugar de PSG e Manchester City, que tiveram trajetórias de Elo
    parecidas na temporada anterior);
  - `docs/methodology/model.md`: subseção sobre os exemplos.
  - `methods.py`, `methods.json`, `methods.js` e os `app.js` não foram tocados.
- **Evidência:**
  - `pytest -q`: todos passam, inclusive os 27 de `tests/unit/test_elo_examples.py` (sintéticos); ruff, format e mypy
    sem achados;
  - com os dados locais, os 5 arquivos foram gerados, `export-web --target` e `gate` de Série B, Premier League,
    LaLiga e Champions rodaram num artefato de ensaio com 0 achados, e a API local serve os 5 caminhos com HTTP 200.
- **Premissas e limitações:**
  - Série B de 2026 sem datas nem rodadas na fonte: o jogo do exemplo segue a ordem aproximada do motor
    (`date_is_approximate`);
  - clube vindo de outra divisão não tem trajetória anterior no motor da competição (`previous_season: null`): a Série
    B não usa jogos da Série A, por isso o rebaixado entra com a mesma regra de quem sobe da Série C;
  - posição final calculada pelos critérios da competição (Série A e B: pontos, vitórias, saldo, gols e confronto
    direto); na Champions não há posição nem pontos, porque a temporada mistura liga nacional e copas;
  - falha nos exemplos não derruba a previsão: o arquivo não é gravado e a interface precisa tratar a ausência
    (inclusive no fallback do workflow, que só recupera o `forecast.json` no ar).
- **Próximo:**
  - **08**: interface em `methods.js`, lendo `data/elo-examples.json` relativo à página;
  - **07**: o `publish-site.yml` não precisou de mudança (os passos de `forecast` e `export-web` de cada competição já
    geram e copiam); revisar e decidir se o fallback deve recuperar também o `elo-examples.json` no ar;
  - **06**: auditar os gates novos e a conferência contra o motor;
  - **00**: revisar a mudança em `cli.py` (`_export_elo_examples`).

## Agente 08: exemplos do Elo na interface (D-041, 2026-10-29)

- **O que mudou**: `apps/web/assets/methods.js` lê `data/elo-examples.json` (schema 2.0) do site de cada aba, sob
  demanda, e mostra o confronto direto do par: para cada lado, temporada anterior, virada de temporada, saldo até o
  jogo (lista recolhível) e peso de cada temporada (recolhível); depois a conta do jogo. Estilos dos exemplos em
  `apps/web/assets/styles.css`, `apps/web-serie-b/styles.css`, `apps/web-ligas/styles.css` e
  `apps/web-champions/styles.css`, com valores de reserva para tokens que esses sites não definem. Aviso prévio à
  sessão "Versão série B", que liberou `methods.js`.
- **Evidência**: API local em 127.0.0.1:8001 servindo os cinco `elo-examples.json`; no navegador do app, as cinco
  abas mostram o confronto, os dois históricos e a conta; na Série A a soma ponderada fecha com o Elo exato antes do
  jogo; sem erros no console. Sem arquivo, a aba fica só com a explicação, como antes.

## Agente 02: exemplos do Elo como confronto direto e histórico do número (2026-10-29) — entregue, sem commit; aguarda 08 e 06

- **Pedido** (aprovado pelo dono do produto, decisão editorial do 08): mostrar de onde vem o Elo de cada clube antes do
  jogo do exemplo, com um confronto direto por competição.
- **O que mudou:**
  - `src/brasileirao/ratings/examples.py`, esquema 2.0 do `elo-examples.json`:
    - `EXAMPLE_CLUBS` virou pares;
    - o exemplo é o confronto mais recente entre os dois (na temporada atual ou na anterior; na Champions, só jogos
      da Champions);
    - cada lado traz `previous_season` e `ledger` (`seasons`, `current`, `weights`);
  - os gates continuam aceitando o arquivo, agora com `schema_version` 2.0;
  - `docs/methodology/model.md` foi atualizado.
- **Pares:**
  - Série A: Internacional e Flamengo;
  - Série B: Sport e Goiás;
  - Premier League: Liverpool e Manchester United (o confronto é da temporada anterior: ainda não se enfrentaram na
    atual);
  - LaLiga: Barcelona e Sevilla;
  - Champions: Manchester City e Paris Saint-Germain (confronto entre países na fase de liga atual, entre o finalista
    e um eliminado nas oitavas da edição anterior).
- **Evidência:**
  - `pytest -q`: todos passam, inclusive os 44 de `tests/unit/test_elo_examples.py` (sintéticos); ruff, format e mypy
    sem achados;
  - com os dados locais, os 5 arquivos foram gerados, e `export-web --target` mais `gate` de Série B, Premier League,
    LaLiga e Champions deram 0 achados no artefato de ensaio;
  - nas ligas, a decomposição por pesos fecha com o Elo do motor (diferença abaixo de 0,01); na Champions, fica em
    alguns pontos, pela média de cada país.
- **Premissas e limitações:**
  - na Série B de 2026, datas e ordem são aproximadas;
  - o clube que entra como novo perde o histórico anterior no motor da competição;
  - se não houver confronto na temporada atual nem na anterior, o arquivo da competição não é gravado (aviso no log).
- **Próximo:**
  - **08/05**: interface em `methods.js`;
  - **06**: auditar;
  - **07**: nada muda no workflow.

## Mundial de LoL (ADR-0013; 2026-10-30)

- **O que mudou:**
  - `src/brasileirao/esports/` (fontes, modelo, simulação, previsão, gate e CLI);
  - `data/reference/lol_teams.csv` e `lol_source_pins.json`; `data/gold/lol_model_config.json` e
    `lol_tuning_report.json` (só métricas agregadas);
  - `apps/web-lol/` em `/mundial-lol/`; seletor com "Mundial de LoL" em todos os sites (D-042); API local monta
    `/mundial-lol/`;
  - `publish-site.yml` (as duas cópias) com passo próprio, sem segredo, falha isolada e fallback com gate.
- **Evidência:**
  - ingestão real: 126 séries; Mundial 2026 com 34 de 46 séries jogadas;
  - calibração: teste 0,655 por mapa (moeda 0,693), 61 mapas;
  - previsão real: Dplus KIA 32%, Gen.G 30%, T1 20%; gate com 0 achados no artefato de ensaio;
  - `pytest -q`, ruff, format, mypy e actionlint sem achados.
- **Premissas e limitações:** só eventos internacionais; teste curto; mapas independentes; regras do artigo da
  Wikipédia, não do regulamento oficial; política da Riot revogável (risco aceito pelo dono).
- **Próximo:**
  - **06**: auditar antes do push;
  - **08**: decidir se o LoL ganha aba em "Como calculamos" (D-040);
  - **01**: Oracle's Elixir, se os CSVs forem baixados.
- **Auditoria do 06 (ADR-0013)**: na primeira rodada, commit aprovado com ressalvas e push reprovado por B1. Depois das correções, commit aprovado e push/deploy aprovados com ressalvas, sem bloqueantes nem médios.
  - **B1** (série com placar parcial ao vivo tratada como encerrada): `worlds.complete_only` devolve a série a agendada até o vencedor chegar às vitórias do formato. Teste novo.
  - **M1** (resultado real do mata-mata dependia da ordem na página): a série é procurada pelos dois times em toda a fase, e a semi definida manda no pareamento.
  - **M2** (quartas definidas em parte eram descartadas): passaram a ser mantidas.
  - **M3** (`set -e` sem efeito dentro de `if ( ... )`): o passo do LoL foi encadeado com `&&` nas duas cópias.
  - Menores corrigidos: formato das séries pela regra da fase, erro para grupo ímpar ou total diferente de 8 classificados, gate com [0, 1], `n_simulations` e times de `upcoming`, e texto da regressão.
  - Ressalvas abertas (02/03):
    - pareamento das semis segue a ordem das quartas na página enquanto as semis estiverem indefinidas;
    - nas quartas definidas em parte, o resto é sorteado sem a regra 3–0 contra 3–2;
    - o play-in do evento atual é tratado como melhor de 5.
  - Para o 08: rótulo de time eliminado no mata-mata.
  - Evidência: `pytest -q` com 894 testes passando; ruff, format, mypy e actionlint sem achados; gate com 0 achados.

## Jogos de 02/11 fora do site (Agente 07; 2026-11-03)

- **Sintomas:** Série A, Série B, Premier League, LaLiga e Mundial de LoL sem os jogos de ontem.
- **Causas:**
  - O GitHub atrasou os agendamentos em horas. A janela da noite do `atualizar-rodada` (18:37) começou às 00:03 de
    03/11; o script tomou 03/11 como "dia" e não olhou o jogo da Série A de 02/11 à noite. A publicação diária
    (06:17) vinha rodando entre 12:19 e 16:29, e as outras competições só atualizam por ela.
  - O passo do LoL falhava desde 01/11: a Wikipédia passou a grafar o Los Grandes como "LØS", e time fora do
    cadastro faz a ingestão falhar (de propósito). O fallback manteve a versão de 31/10.
- **O que mudou:**
  - `match_updates.py` olha também os jogos de ontem; o jogo já encerrado no site não é publicado de novo
    (4 testes novos);
  - `publish-site.yml` (as duas cópias) ganhou um segundo horário diário, 01:47 em Brasília;
  - `lol_teams.csv`: o Los Grandes passa a se chamar "LØS", com "Los Grandes" como grafia antiga;
  - `deploy.md` e o risco R19 foram atualizados.
- **Evidência:**
  - `pytest -q`: 898 testes passam;
  - ruff, mypy e actionlint sem achados;
  - LoL local: 39 de 46 séries, quartas definidas (TES × IG em 03/11).
- **Próximo:** 07 dispara o `publish-site` depois do push e acompanha.

## Sites das outras competições no desenho da Série A (D-043; 2026-11-04)

- **O que mudou:**
  - base comum `apps/web/assets/competition.js` e `competition.css` (cabeçalho, abas por rota, barra de edição,
    escudos, barras de chance, tabela, jogos e chave);
  - `apps/web-serie-b/`, `apps/web-ligas/`, `apps/web-champions/` e `apps/web-lol/` reescritos sobre a base, com
    "Como calculamos" em aba própria e a fonte e o estilo vindos de `../assets/`;
  - escudos: `src/brasileirao/crests.py`, `data/reference/crest_sources.csv`, `crests_provenance_*.json` e
    `apps/<site>/assets/crests/`;
  - Mundial de LoL: `forecast.json` ganha `bracket` (séries do mata-mata com placar ou chance), conferido no gate.
- **Evidência:**
  - `pytest -q` passa, com os testes novos de `test_crests.py` e da chave em `test_esports.py`; ruff e mypy sem achados;
  - os 5 gates (Série B, Premier League, LaLiga, Champions e LoL) deram 0 achados no artefato de ensaio montado com
    os `forecast.json` publicados (o do LoL gerado localmente com `bracket`);
  - conferido no navegador, em desktop e celular (375 px): sem rolagem lateral na página, e a chave rola dentro da
    própria caixa.
- **Premissas e limitações:**
  - poucos escudos livres na Inglaterra e na Espanha;
  - a chave da Champions é estrutural (seções do Art. 19 e posições), não um sorteio simulado de confrontos.
- **Próximo:**
  - **06**: auditar;
  - **08**: revisão do dono sobre D-043.
- **Auditoria do 06 (D-043):**
  - **Primeira rodada:** commit aprovado com ressalvas; push bloqueado por três problemas:
    - **B1:** na Champions, um clube que garantiu o top 8 aparecia como "eliminado". Agora aparece "já nas oitavas".
    - **M1:** a página do LoL quebrava no fallback, com um `forecast.json` sem `bracket`.
    - **M2:** a página do LoL quebrava com as quartas ainda não sorteadas.
  - **Menores corrigidos:**
    - fase alcançada por resultado aparece como "classificado" ou "campeão";
    - `safeUrl` nos links;
    - `thumb_url` na proveniência;
    - testes de SHA e licença dos escudos;
    - nota sobre PD-textlogo no catálogo.
  - **Reauditoria:** aprovado para commit e push.
  - **Ressalva aberta:** a página do LoL supõe que as quartas 1 e 2 formam a semifinal 1.

## Escudos oficiais (ADR-0014, D-044; 2026-11-04)

- **O que mudou:**
  - `src/brasileirao/crests.py` busca o escudo oficial da infobox quando não há escudo livre;
  - `crest_sources.csv` ganhou Bragantino, Corinthians e Vasco (Série A);
  - os manifestos de cada site passam a apontar para os escudos oficiais;
  - `.gitignore` deixa de esconder os escudos da Série A;
  - `check_site_artifact.py` passa a exigir que todo escudo esteja no manifesto;
  - rodapés e "Como calculamos" da Série A trazem o aviso de marca e o link de retirada.
- **Cobertura:** 168 de 170 times; o LØS vem do artigo da Wikipédia em português (coluna `wiki`). LYON e Team Secret
  Whales seguem com a sigla. A Leaguepedia não é usada (termos da Fandom).
- **Evidência:**
  - folha de contato dos 170 arquivos conferida no navegador: todos os escudos são dos times certos;
  - `pytest -q` passa; ruff e mypy sem achados.
- **Premissa:** risco aceito pelo dono do produto; retirada a pedido.
- **Próximo:** 06 audita; 07 publica.
- **Auditoria do 06 (ADR-0014):** commit e push aprovados com ressalvas, sem nenhum ponto bloqueante.
  - Três pontos médios corrigidos:
    - **M1:** o `.dockerignore` excluía os escudos de Bragantino e Corinthians da imagem Docker;
    - **M2:** os registros antigos da Série A em `crests_provenance.json` agora apontam para a proveniência nova;
    - **M3:** os textos diziam 128 px, mas a API entrega miniaturas de 250 px.
  - Ressalvas menores:
    - no CI, `check_site_artifact` só confere os escudos da Série A; os outros sites são cobertos pelo teste unitário;
    - o merge do manifesto não remove times que saíram do cadastro;
    - `vasco.svg` continua só na cópia local.
- **Adendo (2026-11-04):**
  - os logos de LYON e Team Secret Whales vêm do egamersworld, a pedido do dono, com o risco dos termos do site
    aceito; a origem e a atribuição estão no cadastro, e o crédito está no rodapé do LoL;
  - o coletor ganhou `--only` e as colunas `wiki`, `image_url`, `image_page`, `image_attribution` e
    `dark_background`;
  - o CSV foi reescrito com o módulo `csv`, porque uma nota com vírgulas quebrava a linha do LYON;
  - cobertura: 170 de 170 times.

## Agente 08: site no celular (D-045, 2026-11-05)

- **O que mudou**: bloco "Celular" no fim de `apps/web/assets/styles.css` (vale para os seis sites), gráficos na
  largura do celular em `apps/web/assets/app.js` (`lineChart`, `positionChart`) e `apps/web/assets/rounds.js`
  (gráfico de movimento e de séries), e o item ativo das faixas de navegação mantido à vista em `app.js` e
  `apps/web/assets/competition.js`. Desktop sem mudança, exceto o contorno atrás dos textos de anotação.
- **Evidência**: navegador do app em 375 px: 12 rotas da Série A e 21 das outras competições sem rolagem
  horizontal; cabeçalho de cerca de 380 px para 221 px de altura; tabela com posição e clube fixos ao rolar;
  gráficos com texto legível. Em 1024 px, páginas iguais às de antes.

## Simulador do usuário, fase 1 (ADR-0015, 2026-11-07)

- **Pedido do dono**: seção de simulação com modos, salvamento, média dos usuários e ranking opcional. Decidido
  no chat: fases (fase 1 sem servidor), só Série A, modos **Classificação · Vencedor · Placar exato** e
  **"Completar com o modelo"** nos dois últimos.
- **O que mudou**: `MatchPrediction.score_probabilities` (`storage/schema.py`) preenchido em
  `pipeline._match_predictions`; `apps/web/assets/simulator.js` e `simulator.css`; rota `#/simular` e item
  "Simulador" (`app.js`, `index.html`); ADR-0015; seções em `docs/architecture/frontend.md` e `api.md`.
- **Evidência**: testes novos em `tests/integration/test_match_score_fields.py` (matriz quadrada, soma 1, diagonal
  igual a `p_draw`); `pytest`, ruff e mypy (resultado no commit). No navegador, com um snapshot local de 26/10
  (banco temporário, 10 mil simulações): sem palpites, tabela igual a `standings` nas 20 posições e pontos;
  "Completar com o modelo" sem palpites a até 1,2 p.p. do oficial em título, G4 e queda; link de compartilhamento
  ida e volta sem sobrescrever a simulação salva; 375 px sem rolagem horizontal nos três modos.
- **Premissas e limitações**: no navegador a força dos clubes fica fixa e o desempate depois de gols marcados é
  sorteado (declarado na página); vagas de copas não são redistribuídas (aviso na página).
- **Próximo**: 08 revisa textos e forma (nomes dos modos já decididos pelo dono); 06 valida; 07 publica com o
  próximo snapshot (o `predictions.json` publicado só terá a matriz depois da próxima execução do workflow).
  Fase 2 (conta, média dos usuários, ranking) espera decisão de provedor, regras e LGPD.

## Simulador do usuário, fase 2 no Supabase (ADR-0015, 2026-11-07)

- **Decisão do dono**: Supabase; entrada anônima com e-mail opcional; apelido como única identificação pública.
  Pontuação: bolão clássico (recomendação; o dono não escolheu outra).
- **O que mudou**: migração `infrastructure/supabase/migrations/0001_simulador.sql`;
  `src/brasileirao/storage/supabase_sync.py` e o comando `sync-simulator`; passo no `publish-site.yml` (as duas
  cópias); `apps/web/assets/simulator-config.js` (vazio), `simulator-cloud.js`, participação, média dos visitantes,
  ranking e apagar a conta em `simulator.js`; `docs/architecture/simulator-supabase.md`,
  `docs/project/privacidade-simulador.md` (rascunho) e ADR-0015.
- **Evidência**: `tests/unit/test_supabase_sync.py` (9) e 2 testes novos em `test_workflows.py` (a chave de serviço
  só no passo do simulador; o passo exige `PUBLISH_ENABLED`). No navegador: com a configuração vazia, o simulador
  fica igual à fase 1 (sem aba Ranking, sem painel de conta); com um servidor simulado, participar, apelido
  (recusa @ e apelido repetido), salvamento por modo, média dos visitantes, ranking e apagar a participação
  funcionam; 375 px sem rolagem horizontal.
- **Limitações**: o SQL não foi executado (sem Postgres local), e não houve teste contra um Supabase real. Ranking
  da Classificação 2026 só com uma trava definida pelo dono (o padrão, o primeiro jogo, já passou).
- **Próximo**: dono cria o projeto e segue `docs/architecture/simulator-supabase.md`; 06 roda a migração num projeto
  de teste e confere as regras de acesso com duas contas; 08 revisa os textos; página de privacidade antes de
  ligar.
- **Projeto no ar (2026-11-07)**: projeto `tdrevgnfqmbwguqkcpvf` (região us-east-1, plano gratuito), criado pelo dono.
  Migração rodada no SQL Editor (conferida por SHA-256 antes de rodar), com dois ajustes incorporados ao arquivo
  (`citext` no schema `extensions`; permissões explícitas e retirada das concedidas a `anon` por padrão).
  Login anônimo ligado, e-mail com confirmação, Site URL `https://vitorbsp.github.io/aindada/`, retornos para o
  site e `http://localhost:8080/**`. URL e chave `anon` em `simulator-config.js`.
- **Evidência no projeto real**: com a chave pública, sem conta: perfis e simulações negados (42501), visão
  `sim_scores` negada, escrita em jogos e temporadas negada pelo RLS, `sim_delete_me` negada. Com duas contas
  anônimas: B não lê nem altera o perfil de A, não cria perfil em nome de A, não repete o apelido (sem diferenciar
  maiúsculas), apelido com @ e ranking sem apelido recusados; `sim_delete_me` apagou as duas contas (0 usuários,
  perfis e simulações no fim).
- **Primeira sincronização (2026-11-07, dono)**: `sim_seasons: 1, sim_matches: 380, sim_standings: 20`, a partir
  do export local de 26/10 (a próxima publicação atualiza). Correção no caminho padrão do `predictions.json`
  (`apps/web/data/api/...`), com teste.
- **Ponta a ponta no site local com o Supabase real**: participar (conta anônima), apelido, salvamento dos três
  modos; o servidor descartou o palpite de um jogo já iniciado e não marcou `ranked_order` (trava de 2026 já
  passada); palpites voltaram do servidor com o navegador limpo; ranking abre. Pontuação numa competição de teste
  (`teste-pontos`, apagada depois): Placar exato 8 pontos (5 + 3), Vencedor 1, com palpites de jogo iniciado,
  inexistente e inválido descartados. "Apagar minha participação" removeu a conta. Estado final: 0 usuários, 0
  perfis, 0 simulações, 380 jogos, 1 temporada.
- **GitHub (2026-11-07)**: `main` com o simulador e a correção de lint da `corrige-lint-ci` (`ab6d08d`), CI #39
  verde, nenhum PR aberto. Variável `SUPABASE_URL` cadastrada; segredo `SUPABASE_SERVICE_ROLE_KEY` cadastrado pelo
  dono. Com `PUBLISH_ENABLED=true`, a próxima publicação sincroniza o Supabase e põe o simulador no ar.
- **Falta**: página de privacidade; revisão do 06 (o simulador vai ao ar sem ela, por decisão do dono de "fazer
  funcionar"); decidir a trava da Classificação 2026.

## Pareceres do simulador do usuário (ADR-0015, 2026-11-07)

Pedidos pelo dono, com o run publish-site #38 em andamento. Os dois agentes só leram e testaram (nada editado,
nada escrito no Supabase). Ambos rodaram `pytest` (944 passaram), `ruff` e `mypy` sem erros e sondaram o projeto
real com a chave anon: perfis, simulações, `sim_scores` e `sim_my_scores` negados (42501).

- **Agente 00: aprovado com condições.** Nada a reverter no run #38. Para manter a fase 2 ligada até a próxima
  publicação: **B1** página e aviso de privacidade (controlador, contato, transferência para os EUA; o rascunho
  erra ao dizer que nada vai ao servidor sem "Participar", pois abrir `#/simular` já carrega a biblioteca do
  jsDelivr e consulta `sim_community`); **B2** parecer do 06. Importantes: CAPTCHA nas contas anônimas,
  moderação de apelidos, SMTP padrão do Supabase pode não enviar ao público, ranking da Classificação 2026
  prometido e inexistente, biblioteca sem SRI, falha silenciosa da sincronização (`continue-on-error`, antes do
  deploy). Menores: tamanho do `predictions.json` (~340 KB com 380 jogos, não ~70 KB), saldo incompleto no modo
  Vencedor sem completar, regras do Art. 15 duplicadas no JS, projeto pausado sem CI.
- **Agente 06: reprovado na fase 2; fase 1 aprovada com ressalvas menores.** Bloqueante: a política de UPDATE de
  `sim_simulations` permite trocar `mode`, `competition` e `season`, e o trigger não limpa `picks` no modo
  Classificação; uma linha de Classificação com placares reais de jogos encerrados, mudada para `placar`, mantém os
  palpites forjados (`old_picks`) e pontua; um `ranked_order` forjado entra no ranking da Classificação; um palpite
  `["x","y"]` derruba `sim_ranking`, `sim_my_scores` e `sim_community` (cast para int). Confirmado na leitura do SQL
  pelo orquestrador. Importantes: a média dos visitantes permite deduzir a escolha de uma pessoa (contas próprias +
  contagem exata; Vencedor e Placar somados); a interface diz "Salvo no servidor" quando o trigger descartou o
  palpite e não mostra a trava às 00:00. Menores: jogo adiado depois do pontapé destrava; cancelado impede
  `final_at`; sem SRI; link de Classificação com clube repetido; a frase "a até X p.p." mistura método e ruído.
  Matemática da fase 1 conferida (sorteio condicionado, Art. 15, matriz igual a `p_home/p_draw/p_away`, diferença
  máxima 4,8e-6). Lacunas: nenhum teste automático de JS nem de SQL.
- **Situação**: ranking e média vazios (nenhum participante); o furo vale a partir do primeiro. **Próximo**: 04/00
  migração `0002` com os achados 1 a 3 do 06 e revalidação do 06, ou esvaziar `simulator-config.js` (fase 1) até lá;
  B1 com o dono e o 08.
- **Correção (2026-11-07, decisão do dono: "Fix now")**: migração
  `infrastructure/supabase/migrations/0002_simulador_integridade.sql`, aplicada no projeto real (conferida por
  SHA-256): chaves da simulação imutáveis (trocar `mode`, `competition`, `season` ou dono é recusado com 42501);
  cada modo guarda só as próprias chaves; `sim_valid_pick` valida o formato antes de qualquer conversão em
  pontuação e média; média com uma voz por pessoa e jogo, mínimo de 20, frações arredondadas a 5 p.p. e contagem
  em faixas de 10; jogo travado não destrava se o horário mudar depois (`sim_keep_match_lock`). Interface: cada
  jogo mostra até quando vale para o ranking (ou que não conta mais); depois de salvar, a página diz quantos
  palpites o servidor descartou; aviso de que não há ranking da Classificação em 2026; link de Classificação com
  clube repetido recusado; texto da distância para o oficial corrigido (simplificação + acaso do sorteio); aviso
  de armazenamento diz que abrir o simulador consulta o Supabase e o jsDelivr. `supabase_sync`: jogo cancelado
  não impede `final_at`.
- **Evidência da correção**: os cenários do 06 repetidos no projeto real com uma conta anônima descartável
  (apagada no fim): ordem com picks e `ranked_order` forjados guardada só com `order`; troca de modo recusada
  (403/42501); palpites de jogos encerrados descartados e o futuro mantido; palpite `["x","y"]` descartado;
  `sim_ranking` (três modos), `sim_community` (mínimo 20) e `sim_my_scores` respondem. Pontuação direta: 5, 3, 5,
  2, 0, 0 (malformado), 1, 0. No site local: 21 de 61 jogos marcados como travados, aviso de palpite descartado e
  aviso da Classificação 2026. `pytest` 945 passaram; ruff e mypy sem erros. Há 1 participante real (anônimo,
  criado às 03:02 de 07/11), com payloads já no formato novo; não foi tocado.
- **Pendente**: revalidação do 06; B1 do 00 (página de privacidade) com o dono e o 08; CAPTCHA, moderação de
  apelidos, SMTP e SRI (itens importantes do 00).

## Simulador do usuário, versão 2 (ADR-0015, 2026-11-07)

- **Revalidação do 06 sobre a `0002`**: aprovado com ressalvas (bloqueante resolvido). Ressalvas: média com 20
  pessoas ainda permite deduzir um voto com 19 contas próprias (mínimo subiu para 30 na `0003`); aviso de trava
  pode divergir do servidor em jogo remarcado (o servidor avisa depois de salvar); jogo adiado depois da trava fica
  travado (conservador); palpites forjados antes da `0002` não são detectáveis (1 participante); SRI e testes de
  JS/SQL pendentes.
- **Pedido do dono**: versão 2 (ver ADR-0015, "Versão 2"). Decisões: até 3 simulações por pessoa e modo no
  ranking, cada uma com ID; sorteio do modelo vale pontos.
- **O que mudou**: `apps/web/assets/simulator.js` reescrito (início com os modos, editor por modo, várias
  simulações, chave do modelo, pontuação atual e máxima, ranking por simulação, página "Visitantes"),
  `simulator-cloud.js` (insert/update por ID, `deleteSimulation`, `consensus`, `contact`/`saveContact`),
  `simulator.css`; migração `infrastructure/supabase/migrations/0003_simulador_varias_simulacoes.sql`;
  `supabase_sync` envia `points` e `max_points` por clube e ganhou `fetch_notification_list`; comando
  `simulator-notifications`.
- **Evidência**: testes de `supabase_sync` (13); no navegador local (só no aparelho): 3 modos, sorteio do modelo
  (61 jogos), palpite próprio substitui o sorteado, "Salvar simulação" e "Salvar como nova" com IDs diferentes,
  rascunho volta ao começo, Classificação impossível com o botão desligado, lista com pontuação, 375 px sem
  rolagem horizontal nas 5 telas.
- **`0003` aplicada** (autorizada pelo dono depois do bloqueio da checagem automática; conferida por SHA-256). As 3
  simulações do participante real ganharam ID. Pontuação no banco para o resultado 2x1: 10, 7, 6, 5, 5, 2 (e 6 para
  1x1 contra 2x2; Vencedor 4).
- **Ponta a ponta no banco real** (conta de teste, apagada no fim): 3 simulações de Placar exato no servidor (#4,
  #5, #6) e a 4ª recusada pelo limite e mantida só no aparelho; Classificação #8 enviada com o aviso de que 2026 não
  tem ranking; e-mail de avisos salvo e lido só pela própria conta; excluir a #5 tirou do servidor; Ranking e
  Visitantes respondem (Visitantes pede 30 pessoas). Sem conta: `sim_contacts` e `sim_simulations` negados (42501),
  `sim_notification_list` negada. Depois de apagar a conta: 1 usuário (o real), 3 simulações, 0 contatos.
- **Falta**: a próxima publicação envia `points` e `max_points` por clube (até lá o banco não recusa ordem
  impossível, só o navegador); envio de e-mails (provedor e confirmação de endereço); revalidação do 06 da `0003`.

## Simulador do usuário, versão 3 (ADR-0015, 2026-11-07)

- **Revalidação do 06 da `0003`/v2**: aprovado com ressalvas, nada bloqueante. Pontuação SQL x JS idêntica; tetos
  válidos; `sim_valid_order` sem falso positivo; limite de 3 sem herança de palpites. Importantes: A (média e
  consenso deduzíveis com 29 contas falsas), B (`sim_contacts` aceita e-mail de terceiros, sem confirmação; texto de
  privacidade não cita os avisos). Menores: C (limite furável com envios simultâneos), D (cancelado no máximo de
  pontos), E (pontuação local com palpites descartados), F (média com jogos sorteados).
- **Pedido do dono**: um modo por vez, passo a passo, e simulador agregado (ver ADR-0015, "Versão 3").
- **O que mudou**: `simulator.js` (página reescrita: sessão única, passo a passo, página da simulação salva,
  Agregado "As minhas" e "Todas"); `simulator.css`; migração `0004_simulador_agregado.sql` (consenso com todas as
  simulações, C e F); D e E no navegador.
- **Evidência**: navegador local com o Supabase real em leitura (sem criar conta): trocar de modo pelo endereço volta
  ao início com o aviso e 2 cartões travados; "Eu preencho e o modelo completa" sorteia os 61 jogos e o palpite
  próprio substitui o sorteado; rodadas 21 a 38 navegáveis; revisar e salvar levam à página da simulação; sair e
  voltar retoma no mesmo passo; Classificação ordenar → revisar → salvar; "As minhas" com 2 simulações completas;
  375 px sem rolagem horizontal nas 6 telas.
- **No ar (2026-11-07)**: `0004` aplicada com autorização do dono (conferida por SHA-256; `sim_consensus` devolve
  `simulations_at_least`, mínimo 30); push de `e579530`; publish-site #40 com sucesso (sincronização e deploy); o
  site publicado serve o `simulator.js` da versão 3.
- **Pendente**: ressalvas A e B do 06; revalidação do 06 da versão 3.
- **Revalidação do 06 da versão 3**: aprovado com ressalvas, nada bloqueante. C e F fechados; sem regressão de
  pontuação ou trava entre `0003` e `0004`; anon negado em contatos, simulações, perfis, `sim_scores` e
  `sim_notification_list`. Importantes: (1) a cópia local passa a ser o payload do servidor e apaga palpites de jogos
  já travados que a pessoa digitou (tabela final some de "As minhas"); (2) salvar não é desativado durante o envio
  (clique duplo cria duas simulações e gasta o limite). Menores: (3) link compartilhado se perde com sessão aberta;
  (4) duas abas se sobrescrevem no localStorage; (5) sair sem e-mail deixa simulações órfãs no servidor, contadas
  como outra pessoa; (6) `final_order` de Vencedor e Placar não é conferido contra os palpites no consenso. Abertos:
  A, B, SRI, testes de JS e SQL.

## Simulador do usuário, versão 4: cartões (ADR-0015, 2026-11-07)

- **Pedido do dono**: UX mais bonita, escolhendo por cartões, com mensagens diferentes (ADR-0015, "Versão 4").
- **O que mudou**: `simulator.js` (cartão por jogo, Classificação por cartões, destaques, comemoração, Minhas
  simulações em cartões, achados 1, 2, 3 e 5 do 06) e `simulator.css`. Sem mudança no banco.
- **Evidência**: navegador local, sem criar conta: Vencedor com escolha que avança sozinha, "Sortear este", "Pular",
  mapa com 61 jogos, revisão com 4 destaques, clique duplo em salvar gera 1 simulação; Placar exato com + e −
  (2 x 0, "O modelo dá 5%") e atalho de placar; Classificação com 16 clubes desativados no título, G4 e rebaixados por
  cartões e ajuste que bloqueia ordem impossível; 375 px sem rolagem horizontal nas 7 telas. `pytest` e checagens no
  commit.
- **No ar**: publish-site #41 com sucesso (sincronização e deploy), autorizado pelo dono; o site serve o `simulator.js`
  da versão 4.
- **Pendente**: achados 4 (duas abas) e 6 (`final_order` não conferido) do 06; A e B. (4, 6 e A tratados depois: ver
  "Hardening do consenso (0008) e testes de JS do simulador".)

## Agente 08: rodapé enxuto e textos do simulador (D-047, 2026-11-07)

- **O que mudou**: rodapé dos seis sites (`apps/web/index.html`, `apps/web-serie-b/index.html`,
  `apps/web-ligas/index.html`, `apps/web-champions/index.html`, `apps/web-lol/index.html`), prefixo "Fontes:" fora dos
  `footer()` de Série B, ligas e Champions, estilos em `apps/web/assets/styles.css`; textos do simulador em
  `apps/web/assets/simulator.js` (nota curta e aviso de privacidade recolhido) com estilo em `simulator.css`.
- **Evidência**: `check_g4_attribution` sem achados no `index.html` da Série A; navegador do app em 1024 px
  (Série A e simulador) e 375 px (Mundial de LoL) sem rolagem horizontal; `pytest -q`: 947 passando.
- **Para o 06 e o dono do produto (ADR-0015)**: o aviso de privacidade do simulador não mudou de conteúdo, só passou a
  ficar recolhido; confirmar que isso basta para o modelo de consentimento enquanto a página de privacidade não sai.

## Agente 08: simulador versão 5 (ADR-0015, 2026-11-07)

- **O que mudou**: `infrastructure/supabase/migrations/0005_simulador_eventos.sql` (trava 30 min antes do jogo,
  evento, limite de 10 por pessoa desde o último evento, simulação antiga fechada), `apps/web/assets/simulator.js`
  (mesmas regras na página, clubes travados pela matemática ou por 100% das simulações na Classificação, chance de tudo junto e caminho possível,
  "Revisar" no último placar, volta para "Minhas simulações"), `simulator-cloud.js` (mensagens e `created_at`) e
  `simulator.css`; `src/brasileirao/storage/supabase_sync.py` (jogo adiado vai como `postponed`, sem horário, com 3
  testes novos); ADR-0015 (versão 5) e `docs/architecture/simulator-supabase.md`.
- **Evidência**: navegador do app (1024 e 375 px): com o Palmeiras campeão, o Flamengo entra travado no G4;
  simulação de 01/10 aparece "fechada" e sem "Editar"; cartão de jogo travado sem botões; último cartão do Placar
  exato com "Revisar" levando à revisão; chance de tudo junto nos três modos (título do Flamengo 67% nos sorteios
  contra 66% oficial); "← Minhas simulações" volta à lista; console sem erros; `pytest -q` verde.
- **Pendente**:
  - ~~Dono do produto: aplicar a `0005`~~ **aplicada em 2026-11-07** pelo dono no SQL Editor (texto colado conferido
    por SHA-256 `d773c11b…` contra o arquivo; a execução automática foi bloqueada e o dono clicou em Run). Conferido
    depois: `sim_lock_margin` = 00:30:00, limite de 10 ativo, limite de 3 removido, `sim_keep_match_lock` com a exceção
    de jogo adiado. Chapecoense × Vasco no banco: `scheduled`, 2026-11-14 23:30 UTC (data nova), sem trava.
  - **Agente 06**: revisar a `0005` num projeto de teste (limite com envios simultâneos, simulação fechada, trava com
    margem) e a chance de tudo junto calculada no navegador.

## Agente 08: ranking da Classificação com deflator e pontuação nova (ADR-0015, item 10; 2026-11-07)

- **O que mudou**: migração `infrastructure/supabase/migrations/0006_simulador_classificacao_por_jogos.sql` (sem trava
  da temporada; Classificação com bônus de G4 e rebaixado a 5, máximo 102, × jogos que faltavam; Vencedor 3/5;
  Placar exato com empate 5 e só o vencedor 3; `sim_pick_max`); `apps/web/assets/simulator.js` (mesmas regras,
  deflator ÷ jogos da temporada na página e no ranking, textos da pontuação, fim do aviso da trava).
- **Evidência**: navegador local: Classificação igual à tabela de hoje salva em 27/10 mostra "102 pontos [...] ×
  61/380 jogos que faltavam = 16,4 no ranking"; textos novos nos três modos; `pytest -q` verde.
- **No ar (2026-11-07)**: `0006` aplicada pelo dono no SQL Editor (texto conferido por SHA-256 `8f4ad360…`). Conferido
  depois: `sim_pick_max` existe; Vencedor empate 5 e vitória 3; Placar empate sem placar 5 e só o vencedor 3; view com
  máximo 102; trava da temporada fora de `sim_lock_picks`.
- **Pendente**: 06 revisa (pontuação SQL x JS e deflator).

## Agente 08: UX para o celular (D-048, 2026-11-08)

- **Referências** vistas no navegador do app em 375 px: Sofascore (barra no pé, filtros, favoritos), OneFootball
  (barra, seguir times), wcpredictor (uma ação principal por tela), ge (abas e simulador), Kick Pay (cartões).
- **O que mudou**: `apps/web/assets/mobile-nav.js` (novo; incluído nos seis `index.html`), `apps/web/assets/app.js`
  (Seu time, Continue explorando, página do clube com Seguir e atalhos, próximos jogos mais para cima),
  `apps/web/assets/current-round.js` (explicação da rodada em andamento recolhida, "Não é ao vivo" à vista) e
  `apps/web/assets/styles.css`.
- **Evidência**: 375 px: 9 rotas da Série A sem rolagem horizontal e com o item certo ativo na barra; Série B,
  Premier League, Champions e Mundial de LoL com a barra (4 itens + Mais) e o menu de cima escondido; seguir o Inter
  leva o cartão dele para a home; folha "Mais" com o resto do menu e as competições. 1280 px: barra escondida, menu de
  cima e "Continue explorando" em uma linha.

## Agente 08: refinos de UX (D-049, 2026-11-08)

- **O que mudou**: `apps/web/assets/match-popup.js` (novo; popup `<dialog>` de jogo, incluído nos seis sites),
  `apps/web/assets/app.js` (seguir com texto explícito, cartão "Seu time" com disputas em ordem, popup de jogo em
  Clubes e "Últimos resultados"), `apps/web/assets/rounds.js` (botão "Ver o que aconteceu" em cada jogo da rodada),
  `apps/web/assets/simulator.js` e `simulator.css` (legenda de origem, lista jogo a jogo na revisão, resumo e fim
  de simulação), `apps/web/assets/styles.css`.
- **Evidência**: navegador local em 375 px: cinco rotas com `scrollWidth` 375; popup de jogo ainda não jogado e de
  jogo encerrado (resultado, palpite antes do jogo, efeito nos dois clubes e nos outros que mais mexeram); simulador
  de Vencedor com "O modelo sorteia, eu reviso": legenda, 61 jogos na lista com "sorteado pelo modelo".
- **Pendente**: revisar com o visitante real o botão "Tornar este o meu time" e a lista de quem decidiu.

## Agente 08: segunda rodada de UX (D-050, 2026-11-08)

- **O que mudou**: `apps/web/assets/match-popup.js` (dica de gráfico com `data-tip`, mouse e toque), `app.js` (aba
  Tabela pela disputa do time, dica em posição final e evolução, cartões do "Seu time" com link para a aba),
  `rounds.js` (dica nas barras de movimento), `simulator.js` e `simulator.css` ("O que a sua simulação tem de mais
  ousado" na revisão e na simulação salva), `styles.css` (lista de explorar no celular, balão da dica).
- **Evidência**: navegador local (375 px): aba Tabela abre em Rebaixamento para o Internacional, com aviso; dica
  na evolução do clube aparece com data e valores; simulação de Vencedor (modelo sorteia) mostra 32 de 61 jogos
  seguindo o favorito e os cinco palpites mais arriscados; lista de explorar com 343 px de largura.
- **Pendente**: as dicas de gráficos da Rodada atual (home) ainda não têm o balão; o simulador não foi refeito fluxo
  a fluxo (Classificação e Placar exato seguem como estavam, só com a legenda e o resumo novos).

## Grêmio na final da Copa do Brasil e vaga de rebaixado (2026-11-10)

- **Pedido do dono**: Grêmio está na final da Copa; se cair, a vaga da Copa não fica com ele. Confirmado depois, com
  a resposta do dono: "de acordo com novo regulamento da CBF, a vaga do Grêmio iria para o brasileirão". Ou seja, a
  vaga vai à tabela do Brasileirão, ao próximo clube sem vaga continental.
- **O que mudou**: `competition_rules/qualification.py` (campeão e vice da Copa rebaixados passam a vaga à tabela);
  `serie_a_2026.toml` (semifinal Grêmio já decidida, `cup_semifinals = [["palmeiras","vasco"],["gremio"]]`);
  `season_rules.py` aceita semifinal com um só clube; testes em `test_qualification.py` e `test_scenarios.py`
  (16 cenários externos); `docs/methodology/competition-rules.md` (item 5 e tabela de cenários).
- **Substitui a regra anterior** (item 5 documentado: "rebaixado com vaga continental é permitido"). Encaminhar ao
  Agente 03 para confirmar com o texto do regulamento.
- **Final confirmada**: Palmeiras x Grêmio (informado pelo dono, 2026-11-10).
- **Efeito em Grêmio** (snapshot de teste, 10 mil simulações): rebaixamento 62,8%; vaga da Libertadores pela tabela
  37,2%, sem variar entre os cenários da Copa.
- **Evidência**: `pytest` passou (ver commit); ruff e mypy sem erros.

## Campeão da Sul-Americana 2026 definido (2026-11-23)

- **O que mudou**: `src/brasileirao/competition_rules/seasons/serie_a_2026.toml` atualizado com
  `sudamericana_champion = "foreign:Boca Juniors"` (2 x 0 sobre o Atlético-MG em 21/11/2026,
  Barranquilla; fontes Agência Brasil e CBF) e `as_of = "2026-11-23"`. `tests/unit/test_scenarios.py`
  atualizado para 4 cenários externos (Libertadores × Copa do Brasil).
- **Evidência**: `enumerate_external_scenarios(load_season_rules(2026))` retorna exatamente 4 cenários
  com `sudamericana_champion = None` (clube estrangeiro); `ruff check` e `ruff format --check` sem achados.
  Validação completa no CI após push.



## Agente 05 + 08: Redesign v2, fatia T4 — base dark-first, Home, Jogos e navegação (2026-11-24)

Branch `feat/redesign-v2`, separada da T1 (Última Rodada Ao Vivo) para não conflitar. Executa só a Fatia T4 de
`docs/ux/REDESIGN_SPEC.md`; a T5 (simulador) não foi tocada.

- **O que mudou**:
  - `apps/web/assets/theme.js` (novo): tema escuro por padrão; botão Sol/Lua de 44 × 44 px no cabeçalho; escolha
    salva em `localStorage` (`ainda-da:tema`) e aplicada no `<head>` antes da primeira pintura, nos seis sites;
    atualiza `theme-color`. A assinatura troca pelo CSS: compacta reversa no escuro, compacta no claro.
  - `apps/web/assets/styles.css`: `:root` com os tokens escuros oficiais (`--paper #17191C`, `--surface #1D2024`,
    `--surface-2 #24282E`, `--ink #F7F5EF`, `--signal #FF6A4D`, `--signal-fill #D9381E`) e `[data-theme="light"]`
    com os claros; saiu a dependência de `prefers-color-scheme`. Cabeçalho de 56 px no celular (assinatura 32 px,
    rodada e data da edição à direita, botão de tema); competições em pílulas roláveis (44 px de toque); barra
    inferior de 60 px + área segura, translúcida com `backdrop-filter`, itens ≥ 44 × 44 px; Match Card v2; card
    "Seu Time"; skeleton, vazio e erro; seletor segmentado com raio de 10 px; popup de jogo na escada de
    superfícies. `.wrap` passa a 1080 px. Sem sombras, degradês, fotos nem verde.
  - `apps/web/assets/app.js`: Match Card v2 em Jogos e Clubes (escudos de 36 px, placar ou horário central em
    `tabular-nums`, 3 pílulas 1X2 com a maior em borda `--signal`; em jogo encerrado, as pílulas só aparecem com o
    "antes do jogo" da revisão da rodada); card inteiro abre o `<dialog>` de detalhes; card "Seu Time" (escudo,
    posição e pontos, Título · G4 · Queda com barra fina na cor funcional, próximo jogo, CTA "Simular os jogos do
    <Time>"); seletor de um toque quando ainda não há time; skeleton por rota durante o carregamento; erro com
    "Tentar novamente" que refaz o `fetch` sem recarregar; vazio em Jogos e Tabela; rota `#/jogos` como apelido de
    `#/partidas`; a contagem de palpites (prova social) **não** aparece, porque esse dado não existe no export.
  - `apps/web/assets/current-round.js`: jogos da rodada (aba da home) no mesmo Match Card v2, com o selo de estado
    (encerrado, a jogar, aguardando placar, adiado) e as pílulas 1X2 dos jogos ainda não disputados.
  - `apps/web/assets/mobile-nav.js`: rótulo "Simular", folha "Mais" com `aria-modal`.
  - `apps/web/index.html` e `index.html` de `web-serie-b`, `web-ligas`, `web-champions`, `web-lol`: carregam
    `theme.js` no `<head>`; Série A ganha o espaço da data no cabeçalho.
  - Contratos JSON, modelo, simulação e regras: **sem mudança**.
- **Evidência**:
  - `ruff check`: sem achados; `ruff format --check`: 232 arquivos ok; `mypy`: sem erros em 93 arquivos;
    `pytest -q`: 933 passaram, 6 pulados.
  - Navegador (Chromium/Playwright), servindo `apps/web` com os sub-sites nos caminhos publicados e export
    **sintético** das fixtures de teste (temporada 2032 renomeada só localmente; nada disso foi versionado):
    rotas `#/`, `#/classificacao`, `#/partidas`, `#/jogos`, `#/rodadas`, `#/simular`, `#/ao-vivo`,
    `#/metodologia`, `#/clubes/<id>` e os sites `serie-b/`, `premier-league/`, `la-liga/`, `champions-league/`,
    `mundial-lol/` em 375 e 1280 px, nos dois temas: `scrollWidth` 375 (celular) e 1280 (desktop) em todas, zero
    erro de JS no console. Série B testada com forecast sintético; Premier, LaLiga, Champions e LoL abriram sem
    dados locais (estado de erro deles), sem erro e sem rolagem lateral.
  - Fluxos: tema claro → `data-theme="light"`, assinatura normal visível e reversa oculta, `theme-color #fafaf7`,
    preferência mantida ao abrir `serie-b/`; toque no card abre o popup; falha do `predictions.json` mostra o erro e
    "Tentar novamente" carrega a tabela (20 linhas) sem recarregar a página; skeletons de Home, Tabela e Jogos com
    resposta atrasada em 3 s; toque mínimo medido: itens da barra 73 × 59, pílulas 44 de altura, tema 44 × 44.
  - Contraste (WCAG, calculado): escuro — `--ink-soft` sobre `--surface-2` 7,7:1; `--ink-faint` sobre `--surface`
    5,2:1; Sul-Americana sobre o fundo suave 6,8:1; borda `--signal` sobre `--surface-2` 5,2:1. Claro — `--ink-soft`
    sobre `--surface-2` 7,4:1; `--ink-faint` sobre `--surface` 5,1:1; borda `--signal` 4,1:1 (≥ 3:1 de gráfico).
    `--ink-faint` sobre `--surface-2` no claro dá 4,46:1, e por isso nenhum texto usa esse par.
- **Premissas e limitações**:
  - Texto do botão primário em branco `#FFFFFF` (`--on-signal-fill`): sobre `#D9381E` dá 4,63:1 (AA em texto
    normal). O `#F7F5EF` da spec dá 4,25:1, que só vale para texto grande.
  - O selo vermelho `AO VIVO · 34'` (`.mc-badge.is-live`) ficou pronto no CSS, mas quem o usa é a T1.
  - O "Seletor horizontal de rodadas" (§3.3) fica em `rounds.js`, fora dos arquivos-alvo da T4; não mudou. A
    página Rodada a rodada e os sub-sites seguem com a linha de jogo antiga (`.match`), já no tema novo.
  - Validação visual feita com dados sintéticos (o GitHub Pages está bloqueado neste ambiente); falta conferir com o
    snapshot real e escudos reais.
- **Decisões pendentes do dono / Agente 08**: registrar em `docs/brand/BRAND_DECISIONS.md` (1) o tema escuro como
  padrão e os cards com raio (14/10 px), que substituem "sem cartões em caixa nem cantos arredondados" da D-024;
  (2) o branco no texto do botão vermelho, no lugar do `#F7F5EF`.
- **Próximo responsável**: Agente 06 (revisão independente de contraste e dos fluxos acima no snapshot real);
  Agente 00 (aprovar o merge depois da T1); Agente 05 na T5 (simulador).

## Agente 05 + 08: Redesign v2.1 na T4 — app esportivo enxuto (D-051, 2026-11-24)

Branch `feat/redesign-v2`, com `origin/main` mesclada (REDESIGN_SPEC v2.1 e D-051). Substitui a primeira entrega da
T4 (`2bdf09a`), que só pintou o layout antigo de escuro.

- **O que mudou**:
  - `apps/web/assets/shell.js` (novo, nos seis sites): cabeçalho de um andar (56 px no celular, 64 px no computador)
    com a assinatura (26 px até 560 px, 32 px no computador), chip da competição atual (`Série A ▾`) que abre a folha
    com as 6 competições em grade de 2 colunas, botão `(i)` com a edição completa, jogos, simulações e
    "Como calculamos ›", e o botão de tema. `.leagues`, `#reference-bar` e a etiqueta da liga continuam no HTML como
    fonte, mas saem da tela; a data fica numa linha curta abaixo do cabeçalho (`Rodada 25 · dados até 20/09`).
  - `apps/web/assets/mobile-nav.js`: barra inferior abaixo de 900 px (64 px + área segura, blur 12 px), sempre na
    ordem por prioridade (Série A: **Início · Tabela · Jogos · Simular · Mais**). A folha "Mais" traz Ao vivo (quando
    existir), Rodadas, Clubes, "Trocar competição" (abre a folha de competições) e Como calculamos.
  - `apps/web/assets/app.js`:
    - **Home** com 3 blocos: "Seu Time" (escudo 40 px, `15º lugar · 24 pts`, chip `Trocar` com folha de clubes,
      Título · G4 · Queda com fundo suave funcional, botão primário de 44 px `Simular jogos do <Time>`), ou "Escolha
      seu time" numa linha; a rodada (em andamento ou a próxima) com até 4 Match Cards e `Ver todos ›`; e as Disputas
      (chips Título · G4 · Z4, top 5 com barra de 6 px, `Tabela ›`, mosaico recolhido em "Ver o mosaico").
    - Saíram da Home a manchete e o texto, o insight principal, o "O que mudou", a faixa de Libertadores e o bloco
      "Continue explorando". A análise da rodada continua em `#/inicio/rodada` (link "O que mudou na rodada N ›").
    - **Tabela**: chips Geral · Título · Libertadores · Sul-Americana · Z4 · Força · Dificuldade (abre em Geral).
      Cenários externos em chips (Liberta, Copa BR, Vice Copa BR; só os torneios em aberto), sem `<select>`. As
      legendas foram para a folha `(i)`. Faixa lateral de 3 px nas zonas, tabela em card e sigla do clube no celular.
    - **Jogos** (`#/jogos/<rodada>`): faixa rolável de chips de rodada, cards da rodada escolhida, sem `.lede`.
    - **Match Card v2.1**: `R26 · Qui 23/09` e `›`, escudos de 38 px, placar 24 px/900 ou pílula `VS`, e pílulas 1X2
      com a sigla (`S16 · Empate · S03`), a maior com borda `--signal`. Saíram a linha de gols esperados e o botão
      "Ver detalhes". O card inteiro (clique, Enter ou espaço) abre o detalhe com xG, placares, 3+ gols, impacto e os
      links dos clubes.
    - "Tentar novamente" refaz o `fetch` sem recarregar a página.
  - `apps/web/assets/styles.css`: tokens da v2.1 (`--surface-3`, `--rule #2D3138`, suaves em rgba, raios 16/12/10/999);
    `--serif` aponta para Inter Tight e o itálico saiu da interface; folhas inferiores no celular e caixa central no
    computador; menu em linha a partir de 900 px; rodapé compacto (texto intacto). No claro, os links curtos ficam em
    tinta com sublinhado vermelho, porque `#D9381E` sobre o fundo dá 4,43:1.
  - `current-round.js`: pílulas com a sigla. Textos com "chance" trocados por "probabilidade" (D-046) em `app.js`,
    `match-popup.js` e `rounds.js`. Os `index.html` dos 5 sub-sites carregam `shell.js`; o da Série A tem o menu na
    ordem nova (`#/jogos`, "Simular", "Rodadas").
  - Contratos JSON, modelo, simulação e regras: sem mudança. O `<footer>` do HTML estático não mudou.
- **Evidência**:
  - `ruff check` sem achados; `ruff format --check` com 232 arquivos ok; `mypy` sem erros em 93 arquivos;
    `pytest -q` com 933 passados e 6 pulados.
  - Gate G4: `check_g4_attribution` sobre o `apps/web/index.html` novo, com as atribuições exatas do
    football-data.org e do Adão Duque v18 (`licensed_with_attribution`), retornou `[]`. O link "Pedir a retirada"
    está presente.
  - Playwright com export **sintético** (não versionado): 15 rotas (`#/`, `#/classificacao`, `#/jogos`,
    `#/partidas`, `#/rodadas`, `#/simular`, `#/ao-vivo`, `#/inicio/rodada`, `#/metodologia`, `#/clubes/<id>` e os
    sites `serie-b/`, `premier-league/`, `la-liga/`, `champions-league/`, `mundial-lol/`) × 375 e 1280 px × 2 temas
    = 60 telas, todas com `scrollWidth` igual à largura e zero erro no console.
  - Fluxos verificados: folha de clubes → "Seu Time" preenchido; chip Z4; folhas de competições, `(i)` e "Mais";
    "Trocar competição" abre a folha; barra = `Início · Tabela · Jogos · Simular · Mais`; `#/jogos/27` ativa
    "Rodada 27" (10 cards); Enter no card abre o detalhe; chips de cenário mudam o status ("Faixa entre 8 cenários")
    com zero `<select>` em `main`; erro com "Tentar novamente" recarrega 10 cards.
  - Contraste (WCAG): escuro — `--signal` sobre `--paper` 6,2:1; G4 sobre fundo suave 5,8:1; Queda 5,3:1; rótulo de
    card 5,2:1. Claro — G4 6,6:1; Queda 5,2:1; `--ink-soft` sobre `--surface-2` 7,3:1.
- **Premissas e limitações**:
  - Os cenários do export não dizem quantas vagas a tabela ganha. Para o card de cenários mostrar "G4/G5/G6" sem
    aplicar o regulamento no navegador, o export precisa de um campo por cenário (ex.: `table_libertadores_spots`),
    a cargo dos Agentes 03 e 04. Hoje o card mostra o cenário ativo e quantos cenários restam.
  - `#/ao-vivo` é da T1: aqui cai na Home. O selo `AO VIVO` (`.mc-badge.is-live`) está pronto no CSS.
  - Nos sub-sites, a linha de data é o texto da edição de cada um, cortado com reticências no celular (texto inteiro
    no `(i)`). As telas internas deles (barras, chaves) não mudaram, só cabeçalho, tema e barra inferior.
  - "Chance" continua visível em `simulator.js` (T5) e em `web-lol/app.js`.
  - Faltam o snapshot real e os escudos reais na validação visual (GitHub Pages bloqueado neste ambiente).
- **Próximo responsável**: Agente 06 (revisar no snapshot real o contraste, os toques ≥ 44 px e o G4 do artefato
  completo); Agentes 03 e 04 (campo de vagas por cenário, se o dono quiser o selo G4/G5/G6); Agente 00 (aprovar o
  merge depois da T1); Agente 05 na T5.

## T1 — Última rodada ao vivo (#/ao-vivo), para 02/12/2026 (2026-11-24)

- **O que mudou**:
  - `infrastructure/supabase/migrations/0007_live_round.sql` (nova, **não aplicada**): tabela `live_round_scores`
    (season, round, match_id PK, home_goals, away_goals, minute, status `scheduled|live|ht|finished`, updated_at
    pelo relógio do servidor). Checks de integridade: `scheduled` sem placar (nunca 0 x 0 inventado), demais status
    com os dois placares, `live` com minuto, temporada igual ao prefixo do `match_id`. RLS: SELECT para `anon` e
    `authenticated`; escrita revogada desses papéis e bloqueada também por políticas restritivas; só `service_role`
    escreve. SHA-256 `3ecd8bfe2297c44130463d366f63e210a7689b032ad593b868d0eb846f9d46e5`.
  - `scripts/update_live_scores.py` (novo, só biblioteca padrão): lê `SUPABASE_URL` e `SUPABASE_SERVICE_ROLE_KEY` do
    ambiente ou do `.env`; `--init-round 38 --predictions <arquivo|URL>` cria a rodada como `scheduled` sem apagar o
    que já existe; `--match ID --score 1-0 --status live --minute 34` atualiza um jogo; `--from-json`, `--list` e
    `--dry-run`.
  - `apps/web/assets/live-round.js` e `live-round.css` (novos), rota `#/ao-vivo` em `app.js`, link "Ao vivo" em
    `index.html`, ícone na barra do celular (`mobile-nav.js`, fica em "Mais"). `simulator.js` passa a expor o motor
    (`window.Simulator.engine`: sorteio, tabela, desempate do Art. 15) e `draw` aceita um gerador com semente.
  - O modo lê o `predictions.json` publicado + `live_round_scores` a cada 15 s (pausa com a aba escondida e ao sair
    da rota), com "Atualizar agora" e selo "Atualizado às HH:MM:SS" (Brasília). Sem jogo `live`/`ht`: aviso "Sem
    jogos ao vivo no momento". Com placares: tabela "como está agora" com ▲▼ vs. antes da rodada e chances de
    título, G4, Libertadores e Sul-Americana (faixa entre os cenários externos do snapshot, regra de vagas portada de
    `qualification.py`) e rebaixamento, em 20 mil simulações com semente fixa; variações contra o mesmo cálculo antes
    da rodada. Jogo ao vivo: placar atual + gols restantes Poisson(xG × tempo que resta / 95 min). Jogo encerrado no
    snapshot sempre ganha do placar ao vivo.
- **Evidência**:
  - `ruff check src apps tests scripts infrastructure`, `ruff format --check` e `mypy`: sem achados.
    `pytest -q`: 985 passaram, 1 pulado. Novos: `tests/unit/test_update_live_scores.py` (22, envio HTTP falso) e
    `tests/unit/test_live_round_js.py` (13, roda o JS no Node: 400 alocações de vaga idênticas às do Python, regras
    iguais ao `serie_a_2026.toml`, placar parcial nunca diminui, rodada liquidada dá título 100% ao líder, semente
    reproduzível, placar oficial ganha do ao vivo).
  - Migração aplicada num PostgreSQL 16 local descartável (com papéis `anon`, `authenticated`, `service_role` e os
    privilégios padrão do Supabase): idempotente; `service_role` insere e faz upsert; `anon`/`authenticated` leem e
    recebem "permission denied" em INSERT/UPDATE/DELETE; com GRANT e política permissiva devolvidos de propósito, a
    política restritiva continua negando; os seis checks de integridade recusam as linhas inválidas.
  - Navegador (Playwright, snapshot SINTÉTICO gerado pelo pipeline com as regras de 2026, Supabase interceptado):
    375 px e 1280 px, `scrollWidth` igual à largura em todos os passos; sem jogos → aviso; 10 jogos ao vivo aos 12',
    intervalo e 4 encerrados + 6 aos 78' → tabela, movimentos e chances atualizados; um placar mudado sem clique
    entrou no ciclo seguinte de 15 s (1 requisição); depois de sair da rota, 0 requisições em 16 s. Únicos erros de
    console: 404 das tentativas de `/api/...` no servidor estático local (comportamento já existente de `fetchJson`).
- **Premissas e limitações**: chances ao vivo são provisórias e mais simples que as oficiais (sem incerteza de
  rating; Poisson independente para o resto do jogo; cartões e sorteio viram sorteio). Vagas usam as regras de
  2026 fixas no JS (teste falha se o TOML mudar). O `match_id` digitado no script tem de ser o do snapshot
  (`<temporada>-<mandante>-<visitante>`).
- **Migração `0007` aplicada** pelo dono no SQL Editor do Supabase (informado em 2026-11-24; a verificação pela API
  pública não foi feita deste ambiente, que não alcança o Supabase).
- **Próximo responsável**: dono do produto — antes de 02/12, `python scripts/update_live_scores.py --init-round 38 --predictions <URL do predictions.json>`.
  Agente 06 — revisão independente antes do deploy. Agente 08 — decidir se "Ao vivo" sobe para a barra do celular
  no dia da rodada (hoje fica em "Mais").

## Agente 05: T4 v2.1 — Ao vivo no menu e colunas da disputa primeiro na Tabela (2026-11-24)

- **O que mudou**:
  - Mesclada a `origin/main` com a T1 (`#/ao-vivo`, `live-round.js` e `live-round.css`). Conflito em
    `apps/web/index.html` resolvido mantendo o menu da v2.1 e acrescentando "Ao vivo" depois de Rodadas. A
    folha "Mais" do celular fica Ao vivo · Rodadas · Clubes · Trocar competição · Como calculamos. Conflito em
    `docs/project/status.md` resolvido mantendo as duas seções.
  - `apps/web/assets/app.js` (Tabela): as colunas da visão entram logo depois de `Pts`, antes de
    `J · V · SG · Pts proj. · Pos. média`. A visão Geral passa a ter `Título · G4 · Z4`. `styles.css`: fio fino no
    começo da visão e do resto; células de percentual mais estreitas abaixo de 560 px.
- **Evidência**:
  - Colunas visíveis sem rolar, no Chromium, em 375 e em 390 px: Geral `# · Clube · Pts · Título · G4 · Z4`;
    Título `… · Pts · Título`; Libertadores `… · Pts · G4 · Liberta. grupos`; Z4 `… · Pts · Rebaix.`.
  - 18 rotas (Série A com `#/ao-vivo`, Tabela em Geral, Título, Sul-Americana e Dificuldade, mais os 5 sub-sites),
    em 375 e 1280 px e nos dois temas, com dados sintéticos: 72 de 72 telas com `scrollWidth` igual à largura e
    zero erro de JS.
  - `ruff check` sem achados; `mypy` sem erros; `pytest -q` com 968 passados e 6 pulados.
- **Próximo responsável**: Agente 06 (revisar no snapshot real); Agente 00 (merge).

## Agente 05: clareza dos Match Cards, palpite do visitante e jogos por dia (2026-11-25)

Branch `feat/clareza-cards-jogos-por-dia`, criada a partir da `main` (que já tinha a T4 v2.1 e o Ao vivo). Antes de
começar, conferido que nada disto já existia: os cards não liam o simulador e a aba Jogos ainda era por rodada.

- **O que mudou**:
  - **Match Card (Home, Jogos e Clubes, `app.js`)**: cada número tem o próprio rótulo.
    - Realizado: placar com selo logo abaixo — `Final` (placar oficial do snapshot), `Ao vivo · 34'` /
      `Ao vivo · Intervalo`, `Fim · placar provisório`, `Aguardando placar` (jogo começou e não há placar) ou `Adiado`.
    - Modelo: rótulo acima das pílulas 1X2 — `Probabilidade do modelo` (jogo futuro) ou `Antes do jogo · modelo`
      (encerrado ou já começado).
    - Palpite: rodapé `Seu palpite (Placar) 2 × 1` ou `Seu palpite (Vencedor) PAL`, com `sorteado pelo modelo` quando
      veio de `entry.sampled`. Em jogo encerrado, o resultado: `Acertou o placar (+10)`, `Acertou o vencedor (+N)`,
      `Acertou o empate (+5)`, `Placar invertido (+2)` ou `Errou`. Em jogo ao vivo ou sem placar oficial:
      `em andamento` ou `aguarda o placar oficial`.
  - **Qual simulação**: o card lê `ainda-da:simulador:serie-a:<season>:v2`, só para leitura. Usa a simulação de Placar
    ou Vencedor mais recente (`updated_at`/`created_at` das salvas e `started_at` do rascunho ativo). Classificação é
    ignorada. Uma linha acima dos cards diz qual simulação está em uso ("simulação de Placar de 14/09 · abrir ›"). Sem
    simulação, os cards não mudam e Jogos mostra um link discreto "Fazer meus palpites ›".
  - **Pontuação**: `simulator.js` agora exporta `matchPoints` em `window.Simulator.engine`; os cards chamam essa mesma
    função (igual a `sim_match_points`, migração 0006), sem regra duplicada.
  - **Placar ao vivo**: `live-round.js` exporta `fetchLiveRows`. O `app.js` faz uma única busca em `live_round_scores`
    depois da primeira pintura, e só quando algum jogo sem placar oficial já pode ter começado. Se falhar, os cards
    ficam só com a edição publicada. O placar oficial do snapshot sempre vence o ao vivo.
  - **Jogos por dia**:
    - `#/jogos` (e `#/partidas`) com os chips `Próximos · Encerrados`. Próximos: todos os jogos sem placar oficial, em
      ordem cronológica real, agrupados por dia (`Hoje · Qui 23/09`, `Amanhã · Sex 24/09`, `Qui 30/09`…). No mesmo
      dia, ordenados por horário, com os sem horário no fim. A rodada aparece como `R27` no topo de cada card; jogo
      atrasado entra no dia em que cai, e adiado sem data fica num grupo próprio no fim.
    - Encerrados (`#/jogos/encerrados`): do mais recente para o mais antigo, por dia, com "Mostrar mais 30 jogos".
    - Home: bloco "Próximos jogos" com os 4 mais cedo, agrupados por dia; no fim da temporada vira "Últimos
      resultados". A faixa de chips por número de rodada saiu.
  - D-046: em `live-round.js`, "Chances agora", "as chances de título…" e a legenda da tabela viraram "probabilidades".
  - `styles.css`: rótulos, selo `Final`, rodapé do palpite (acerto em `--libertadores`, erro em `--ink-faint`) e
    títulos de dia.
  - Contratos JSON, modelo, regras do simulador e `<footer>` (G4): sem mudança.
- **Evidência**:
  - Playwright, export sintético (não versionado) com relógio fixo em 23/09/2032 e `live_round_scores` simulado
    (um jogo ao vivo 1×0 aos 34', outro encerrado 2×2 sem placar oficial), em 375 e 1280 px, com 5 estados do
    `localStorage` (sem simulação; Placar mais recente; Vencedor mais recente com Placar e Classificação mais
    antigos; só Classificação; rascunho de Vencedor mais recente que um Placar salvo):
    - Classificação ignorada (0 rodapés de palpite) e a mais recente escolhida em cada caso.
    - Placar 2×0 em 2×0 = `Acertou o placar (+10)`; 2×1 em 1×2 = `Placar invertido (+2)`; 1×0 em 2×0 =
      `Acertou o vencedor (+5)`; 1×2 em 0×0 = `Errou`.
    - Vencedor: empate certo +5; vitória certa +3; errado `Errou`.
    - Palpite sorteado marcado como `sorteado pelo modelo`.
    - "Hoje" traz primeiro o jogo atrasado da R27 (16:00) e depois os da R26 (19:00), com `Ao vivo · 34'` e
      `Fim · placar provisório`.
    - `scrollWidth` igual à largura em todas as telas; zero erro de JS.
  - Regressão: 19 rotas (Série A com `#/jogos/encerrados` e `#/ao-vivo`, mais os 5 sub-sites) × 375/1280 px × 2
    temas = 76 de 76 telas sem rolagem lateral e sem erro.
  - `ruff check` sem achados; `ruff format --check` com 235 arquivos ok; `mypy` sem erros; `pytest -q` com 973
    passados e 6 pulados. `check_g4_attribution` sobre o `index.html` com as atribuições exatas: `[]`.
- **Premissas e limitações**:
  - O placar ao vivo nos cards é buscado uma vez por carga (sem atualização a cada 15 s); a atualização contínua
    continua no `#/ao-vivo`.
  - O resultado do palpite usa a regra do simulador sobre o placar oficial do snapshot. O ranking do servidor pode
    diferir se a simulação não foi enviada antes da trava de 30 minutos.
  - Validação visual com dados sintéticos; falta conferir com o snapshot real.
- **Próximo responsável**: Agente 06 (revisar no snapshot real, com uma simulação real no aparelho); Agente 00
  (merge).

## Agente 05 + 08: opções de UI escolhidas — Home do seu time, agenda de dias e classificação por disputa (2026-11-25)

Branch `feat/ui-agenda-time-disputas`, empilhada sobre `feat/clareza-cards-jogos-por-dia` (ainda fora da `main`),
porque reaproveita o Match Card com rótulos, o palpite e o placar ao vivo de lá. As opções vêm do canvas de UI
(https://claude.ai/artifact/NpfnKcW15a8gT52mPbXXYD), em que o dono escolheu A1 + agenda do B2 (Jogos), B3 (Home) e
C2 (Tabela).

- **O que mudou (`apps/web/assets/app.js`, `styles.css`)**:
  - **Home (B3), com time escolhido**:
    - Card do time com escudo 44 px, posição, pontos, jogos que faltam e `Trocar`.
    - Chips `Título · G4 · Queda` (`#/inicio/<disputa>`). Abre na disputa mais aberta para o time (maior p·(1−p),
      título no empate).
    - Probabilidade em 52 px, na cor funcional, com a variação desde a atualização anterior do
      `probability-history` (ex.: `−9 p.p. desde 13/09`; azul quando melhora, vermelho quando piora).
    - Curva das últimas 10 atualizações, na escala de 0 a 100%, com descrição em texto para leitor de tela.
    - Próximo jogo do time num Match Card (com palpite e placar ao vivo), botão `Simular jogos do <Time>` e os
      próximos jogos por dia.
  - **Home sem time**: card "Escolha seu time", próximos jogos e Disputas, como antes.
  - **Jogos (A1 + agenda do B2)**:
    - Faixa de dias com jogo (dia da semana ou "Hoje", número, mês, "ao vivo" com ponto vermelho). Dias já
      encerrados ficam mais apagados, e um botão "Adiados" aparece quando há jogo sem data.
    - Rotas: `#/jogos/<AAAA-MM-DD>`, `#/jogos/adiados` e `#/jogos/encerrados` (vai ao último dia encerrado).
    - Abre em hoje ou no próximo dia com jogo a disputar; o dia escolhido sempre aparece na faixa.
    - Os cards são os A1, com "Final", "Ao vivo", "Probabilidade do modelo" e "Seu palpite". Saíram os chips
      `Próximos · Encerrados`.
  - **Tabela (C2)**:
    - `#/classificacao` abre a classificação por disputa: chips `Título · G4 · Z4 · Tabela completa`
      (`#/classificacao/briga-titulo|briga-g4|briga-z4`).
    - Grupos: "em quase todas as simulações" (99% ou mais), "na briga" (1% a 99%, com vagas ou quedas em aberto e
      número de clubes) e um grupo recolhido abaixo de 1%.
    - Cada linha mostra posição, escudo, nome, pontos e a faixa de pontos (`points_interval_90`) ou o próximo
      adversário, além da probabilidade e de uma barra na cor da disputa. O seu time fica destacado.
    - O botão `(i)` explica os limites; "99%" não é certeza matemática.
    - A tabela antiga continua em `#/classificacao/geral` e nas outras visões, com o chip "‹ Disputas".
  - Saíram `nextMatchOf` e a abertura automática da tabela pela disputa do time, que ficaram sem uso.
- **Evidência**:
  - Playwright, export sintético (não versionado), com relógio fixo em 23/09/2032, placar ao vivo simulado e um
    histórico sintético de 8 pontos (só na cópia local), em 375 e 1280 px e nos dois temas:
    - Home com time: "Probabilidade de queda 26% · −9 p.p. desde 13/09", curva presente, próximo jogo com
      `Seu palpite (Placar) 2 × 1`.
    - Jogos: 39 dias na faixa, abre em "Hoje · Qui 23/09" (10 jogos, com jogo ao vivo), dia ativo visível na faixa;
      `#/jogos/2032-09-16` mostra `Final` e `Acertou o placar (+10)`.
    - Classificação: abre em Z4 para o time em 15º, com o time marcado "seu time". `#/classificacao/geral` mantém
      20 linhas e o chip "‹ Disputas".
  - Regressão: 21 rotas (Série A com `#/classificacao/briga-z4`, `#/jogos/<dia>` e `#/ao-vivo`, mais os 5 sub-sites)
    × 375/1280 px × 2 temas = 84 de 84 telas sem rolagem lateral e sem erro de JS. Os testes de palpite da branch
    anterior continuam passando.
  - `ruff check` sem achados; `ruff format --check` com 235 arquivos ok; `mypy` sem erros; `pytest -q` com 973
    passados e 6 pulados; `check_g4_attribution` sobre o `index.html`: `[]`.
- **Pendente (decisão do dono)**: no canvas, a B3 também tinha "se terminar assim, o título fica em ≈ 55%" e "O que
  mais mexe no seu título". Esses números condicionais não existem no export. Há dois caminhos: um campo novo
  calculado em Python (muda o contrato do JSON; Agentes 02 e 04) ou um cálculo no navegador com o motor do Ao vivo
  (contraria "cálculos estatísticos não dependem do frontend" do AGENTS.md). Não implementado até a escolha.
- **Próximo responsável**: Agente 06 (revisar no snapshot real); Agente 00 (merge, depois da
  `feat/clareza-cards-jogos-por-dia`).

## Agente 05: "E se…" do seu time calculado no navegador (ADR-0016, 2026-11-25)

Branch `feat/ui-agenda-time-disputas`. O dono escolheu calcular no navegador (opção 2) os blocos condicionais da
Home B3, em vez de um campo novo no snapshot.

- **O que mudou**:
  - `apps/web/assets/live-round.js`: `simulate(model, { track: { clubId, matchIds } })` conta, por jogo acompanhado e
    resultado sorteado, as simulações em que o clube terminou em 1º, no G4 ou no Z4, e devolve `result.track`. Sem
    `track`, o retorno é igual ao anterior (com `track: []`).
  - `apps/web/assets/app.js` (Home com time):
    - "Se o jogo terminar em… · probabilidade de <disputa>": vitória, empate e derrota no próximo jogo; o resultado
      de agora fica marcado ("como está") em jogo ao vivo.
    - "O que mais mexe na sua probabilidade de <disputa>": 3 jogos entre os próximos 20, com o melhor e o pior
      resultado para o time (diferença mínima de 1 p.p.); `(i)` com a explicação.
    - Skeleton enquanto calcula; resultado em cache por time, edição e placar ao vivo (trocar a disputa nos chips
      não recalcula).
  - `styles.css`: blocos `whatif` e `impact`.
  - `tests/unit/test_live_round_js.py`: 4 testes do `track` (soma por resultado = total de simulações; lei da
    probabilidade total; jogo encerrado fora; sem `track`, nada muda).
  - `docs/decisions/ADR-0016-probabilidades-condicionais-no-navegador.md` (novo) e uma referência a ele na regra do
    `AGENTS.md`.
- **Evidência**:
  - Playwright, export sintético (não versionado), relógio fixo em 23/09/2032 e placar ao vivo simulado, em 375 e
    1280 px, nos dois temas:
    - Sintético 07, disputa Z4: número publicado 26%; se vencer 13%, empatar 25%, perder 34%.
    - Sintético 16, disputa G4, jogo ao vivo 1×0 aos 34': vitória 12% "como está", empate 7%, derrota "–" (menos de
      300 simulações).
    - "O que mais mexe" com 3 jogos e a nota de 20.000 simulações; cálculo pronto em cerca de 3 s, página incluída.
  - Regressão: 84 de 84 telas sem rolagem lateral e sem erro; os roteiros de palpite e de Home/Jogos/Tabela continuam
    sem falha.
  - `ruff check` sem achados; `ruff format --check` com 235 arquivos ok; `mypy` sem erros; `pytest -q` com 977
    passados e 6 pulados (4 novos).
- **Limitações**: os condicionais vêm de outra rodada de simulações, e por isso podem diferir um pouco do número
  publicado (dito no `(i)`). Faltam o snapshot real e uma medição de tempo num celular de entrada.
- **Próximo responsável**: Agente 06 (revisar o método e os textos no snapshot real); Agente 00 (merge, depois da
  `feat/clareza-cards-jogos-por-dia`).

## Agente 05: telas D0 (Simulador), F0 (Ao vivo) e E0 (Rodada a rodada) (2026-11-25)

Branch `feat/telas-simulador-aovivo-rodadas`, criada a partir de `feat/ui-agenda-time-disputas`. O dono aprovou as telas
D0, E0 e F0 do canvas de opções de UI. Contratos JSON, modelo, pontuação e regras do Simulador ficaram iguais.

- **O que mudou**:
  - **D0, Simulador** (`simulator.js`, `simulator.css`):
    - Passo 2 com barra de progresso ("N de M · X seus · Y do modelo"), "1 · Seu palpite neste jogo" e
      "2 · Jogos da rodada N" agrupados por dia.
    - Placar com setas ↑/↓ na vertical (52 × 44 px), escudo e número grande; pílulas "Probabilidade do modelo" com a
      sigla dos clubes e "Mais provável a × b (p) · o seu x × y: q%".
    - "Sortear" e "Próximo jogo →" no card; "← Anterior" e "Pular".
    - No Vencedor, cada linha da lista vira 3 botões (palpite direto, sem mudar o card); "Sortear o resto (N)";
      "Revisar →".
    - Passo 3 começa pelo card grande "Probabilidade de tudo junto", com o mesmo cálculo de antes (campeão, G4 e
      rebaixados contados juntos nas simulações, não a multiplicação). Depois vêm "Como termina a sua tabela",
      "mais ousado" e destaques; a lista jogo a jogo fica recolhida.
    - D-046: as quatro ocorrências de "chance" no texto visível viraram "probabilidade".
  - **F0, Ao vivo** (`live-round.js`, `live-round.css`, `app.js` passa o time favorito):
    - Título "Ao vivo · RN" e chips Tudo/Título/G4/Z4/Seu time.
    - "O que está mudando agora · desde o início da rodada": maiores variações (≥ 1 p.p.) contra o mesmo cálculo
      antes da rodada, com o jogo do clube em palavras ("vence o X por 1 × 0 · era 37%").
    - Match Cards v2.1 com selo "Ao vivo · 34'", "Intervalo" ou "Fim · provisório"; "Probabilidade de agora (placar
      e tempo que falta)" ou "Probabilidade do modelo"; e uma linha de efeito por jogo (a disputa mais aberta de cada
      clube).
    - "Tabela agora · se terminasse assim" compacta (#, ▲▼, Pts, Título e Z4 com variação). A tabela completa e
      todas as probabilidades, incluindo as faixas de Libertadores e Sul-Americana, estão em "Tabela completa".
    - Rodapé "calculado no seu navegador · não é a edição oficial"; método em "Como é calculado".
    - O motor (`prepare`, `simulate`, `liveDistribution`) não mudou.
  - **E0, Rodada a rodada** (`rounds.js`, `rounds.css`, `app.js` passa o time favorito):
    - `#/rodadas` vira a visão geral: título + (i), com a explicação na folha; chips Título/G4/Z4; "Como a temporada
      mudou" com as barras por rodada.
    - Linha do tempo com a rodada mais recente e as 4 que mais mexeram. Os rótulos vêm só da soma de p.p. ("maior
      mudança da temporada", "segunda maior mudança"…), com o jogo de maior efeito acima do ruído.
    - "Ver todas as N rodadas ›" abre a lista completa e a avaliação de todas as rodadas.
    - "Por time": chips com escudo, curvas de título/G4/queda e "Momentos que mudaram a temporada" (as 3 maiores
      variações acima do ruído, com o placar do time).
    - `#/rodadas/N` mantém o detalhe da rodada.
    - Os dois `<select>` (`round-select` e `compare-round`) viraram chips de rodada; os botões de métrica viraram
      chips.
    - O nome do clube não invade mais a coluna Pts no celular.
- **Evidência**:
  - Playwright no export sintético (não versionado), em 375 e 1280 px, nos dois temas, sem erro de console e com
    `scrollWidth` igual à largura:
    - Simulador nos modos Vencedor e Placar, passos 2 e 3: 8 de 8; "Probabilidade de tudo junto" calculada.
    - Ao vivo com 2 jogos rolando, 1 no intervalo e 1 encerrado, e sem placares: 6 de 6; o filtro Z4 e "Seu time"
      responderam.
    - Rodada a rodada: visão geral, rodada 12, Por time e Comparar, 16 de 16; nenhum `<select>` na página; a folha
      (i) abriu.
  - `check_g4_attribution` sem achados; nenhuma ocorrência nova de "chance" no texto visível.
  - `ruff check` sem achados; `ruff format --check` com 236 arquivos ok; `mypy` sem erros; `pytest -q` com 977
    passados e 6 pulados.
- **Premissas e limitações**:
  - A "probabilidade de tudo junto até agora" do topo da D0 não foi implementada: o cálculo só existe com a tabela
    completa. A tela mostra que o número aparece na revisão.
  - O "o que está mudando" compara duas rodadas de 20.000 simulações com semente fixa; variações abaixo de 1 p.p.
    não aparecem.
  - Faltam o snapshot real e um celular de entrada.
- **Próximo responsável**: Agente 06 (auditar os rótulos da linha do tempo e o filtro de 1 p.p. no snapshot real);
  Agente 08 (revisar os textos novos); Agente 00 (merge, nesta ordem: `feat/clareza-cards-jogos-por-dia` →
  `feat/ui-agenda-time-disputas` → esta).

## Agente 05: paridade v2.1 nas outras 5 competições (D-051, 2026-11-25)

Branch `feat/paridade-outras-competicoes`, a partir da `main` (`76faed7`). Para não conflitar com
`feat/clareza-cards-jogos-por-dia` e `feat/ui-agenda-time-disputas` (ainda fora da `main`), tudo ficou em
`competition.js`, `competition.css` e nos `app.js` dos sub-sites; `styles.css` e `app.js` da Série A não mudaram.

- **O que mudou**:
  - `apps/web/assets/competition.js` (base dos 5 sites):
    - **Match Card v2.1** (`matchCard`): rodada e horário, escudos ou siglas, "VS", 3 pílulas 1X2 rotuladas
      "Probabilidade do modelo" com a sigla do clube e a maior em borda `--signal`. O card inteiro (toque, Enter ou
      espaço) abre o detalhe (`match-popup.js`) com as probabilidades e os gols esperados quando a fonte traz.
    - `matchesByDay`: jogos agrupados por dia real (`Hoje`, `Amanhã`, `Qui 28/10`).
    - Card **"Seu Time"** (`yourTeam`): um clube por competição em `localStorage` (`ainda-da:meu-time:<competição>`);
      o chip `Trocar` abre a folha de clubes (`AIndaDaShell.openSheet`); 3 blocos com as disputas da liga e o próximo
      jogo quando há data.
    - `screenHead` e `raceCard`: título curto com o botão `(i)`; as explicações saem do corpo e vão para a folha.
    - `teamCell`: nome no computador e sigla no celular nas tabelas. Isso corrige o nome do clube que invadia a coluna
      `Pts` em 375 px, defeito que já existia.
    - Skeleton no carregamento; erro com "Tentar novamente" que refaz o `fetch` sem recarregar a página.
  - **Série B**:
    - Seu Time: Acesso · Playoff · Queda.
    - Home: disputas e chave do playoff em cards com `(i)`.
    - Tabela: `# · Clube · Pts · Sobe direto · Playoff · Sobe · Cai · J · V · E · D · SG · Pts proj. · posição final`.
    - Jogos: cards e o aviso de uma linha "Sem datas na fonte: jogos na ordem da tabela" (a fonte não traz datas).
  - **Premier League e LaLiga**:
    - Seu Time: Título · vaga europeia · Queda, mais o próximo jogo.
    - Home: próximos 4 jogos por dia e disputas em cards.
    - Tabela: zonas logo depois de `Pts`.
    - Jogos: as 2 próximas rodadas por dia, com aviso curto de adiados.
  - **Champions**:
    - Seu Time: Top 8 · Playoff · Título.
    - Home: próximos jogos por dia, disputas em cards e chips para Chave e Fase de liga.
    - Chave provável e Fase de liga: explicações e legendas no `(i)`; Top 8 · Playoff · Eliminado depois de `Pts`.
    - Jogos: por dia.
  - **Mundial de LoL** (sem Seu Time, por não ser futebol):
    - Home: introdução e notas no `(i)`; chave, título e possíveis adversários em cards.
    - Times: Quartas · Semi · Final · Título logo depois do V–D da fase suíça.
    - Força das ligas: explicação no `(i)`.
    - D-046: a classe `.chance` virou `.series-prob`; não sobrou "chance" visível em nenhum sub-site.
  - `apps/web/assets/competition.css`: disputas em cards, títulos de dia, aviso curto, links em chips e o
    acabamento do Seu Time. Sem itálico nem serifa na chave.
  - "Como calculamos" de cada site continua completa. Contratos JSON, modelos e regras: sem mudança.
- **Evidência**:
  - Playwright com previsões **sintéticas** dos 5 sites (Série B e ligas pelo `build_forecast` de produção sobre o
    histórico sintético; Champions e LoL montadas pelos esquemas pydantic). Nada foi versionado.
  - Troca de competição: o chip passou pelos 6 sites em ciclo (Série A → B → Premier → LaLiga → Champions → LoL →
    Série A), com URL, rótulo do chip e item atual da folha corretos em todos, inclusive Premier League e LaLiga.
    "Mais → Trocar competição" funcionou a partir de cada um dos 6.
  - Seu Time: salvo por competição (o da Premier não aparece na LaLiga). Blocos conferidos: PL "Título · Top 4 ·
    Queda", Champions "Top 8 · Playoff · Título", Série B "Acesso · Playoff · Queda". O toque no card abre o detalhe
    com gols esperados.
  - Tabelas em 375 px, colunas visíveis sem rolar: Série B `# · Clube · Pts · Sobe direto · Playoff`; Premier
    `# · Clube · Pts · Título · Top 4`; Champions `# · Clube · Pts · Top 8 · Playoff · Eliminado · J`; LoL
    `Time · Suíça · Quartas · Semi · Final · Título`.
  - 5 sites × todas as abas × 375/1280 px × 2 temas = 84 de 84 telas carregadas, com chip, sem rolagem lateral e sem
    erro de JS. A bateria da Série A (rotas e sub-sites) passou sem falha.
  - `ruff check` sem achados; `ruff format --check` com 235 arquivos ok; `mypy` sem erros; `pytest -q` com 973
    passados e 6 pulados. O `index.html` da Série A não mudou (G4 inalterado).
- **Limitações**: os sub-sites só listam jogos por disputar (o export não traz resultados), então o card não tem
  placar, "Final" nem palpite (o simulador só existe na Série A). Falta validar com as previsões reais.
- **Próximo responsável**: Agente 06 (revisar com as previsões reais); Agente 00 (merge, junto com as branches de
  clareza e de UI).

## Agentes 04/06/07: hardening do consenso (0008) e testes de JS do simulador (Kanban #37, 2026-11-26)

Traz para a `main` as branches antigas `cloud/sql-hardening` (2195b23) e `cloud/js-tests` (86a6deb), adaptadas ao que
mudou desde então (a `0007_live_round.sql` e o Simulador D0).

- **O que mudou (SQL)**:
  - `infrastructure/supabase/migrations/0008_simulador_consenso.sql`: é a `0007_simulador_consenso.sql` da branch
    antiga, **renumerada** porque a `0007_live_round.sql` já está aplicada em produção. O conteúdo é byte a byte o
    mesmo. Sobe o mínimo para 50 pessoas, põe ruído fixo e secreto, cria `sim_final_order_ok` e deixa só os
    privilégios mínimos. Não toca na `live_round_scores`.
  - `infrastructure/supabase/tests/`: stub do Supabase, TAP próprio, fixtures sintéticas e `run.sh`.
    - O `run.sh` aplica `0001` a `0007` (com a `0007_live_round`), mede o ataque, aplica a `0008` e roda os testes.
    - Teste novo `15_live_round.sql`, com 8 asserts: depois da `0008`, o Ao vivo continua com leitura pública,
      escrita só pela `service_role`, `TRUNCATE` negado a anon e sem placar inventado.
  - Referências de `0007` → `0008` em `docs/architecture/simulator-supabase.md` e no ADR-0015 (seção
    "Endurecimento do consenso").
- **O que mudou (JS)**:
  - `apps/web/assets/simulator-logic.js` (da branch antiga, mais a exportação de `compareMain`, que o Ao vivo usa via
    `Simulator.engine`). É a lógica pura: pontuação, `rankRows` (Art. 15), links (`encodeLink`/`decodeLink`, com a
    validação), sorteio, pontuação de Classificação e `mergeStores`.
  - `apps/web/assets/simulator.js`: só sai a cópia dessas funções e entram a mescla entre abas e a lápide ao excluir.
    O redesign D0 não foi tocado (deck, steppers, lista do dia, revisão).
  - Mescla entre abas: `writeStore` relê o `localStorage` e mescla pelo `local_id` (vale o `updated_at` maior).
    Excluir grava a lápide em `store.removed`. O evento `storage` atualiza Início e Minhas simulações.
  - `index.html` carrega `simulator-logic.js` antes do `simulator.js`. O harness de `tests/unit/test_live_round_js.py`
    também passou a carregá-lo.
  - `tests/js/simulator-logic.test.js`: os 54 testes da branch antiga, mais 2 novos (`compareMain` e uma guarda que
    falha se o `simulator.js` voltar a ter cópia própria da lógica).
  - CI: `node --test tests/js/*.test.js` em `.github/workflows/ci.yml` e na cópia `infrastructure/github-workflows/ci.yml`,
    que continuam idênticas.
- **Evidência**:
  - `infrastructure/supabase/tests/run.sh` (Postgres 16.15 descartável): **120 testes, 0 falhas** (112 da branch antiga
    + 8 do Ao vivo). Ataque A: 100% (40/40) antes da `0008` e 59% (234/400) depois, contra o limite de 65% e os 50% do chute.
    O sal e os votos são sorteados a cada execução; a branch antiga mediu 61%.
  - `node --test tests/js/*.test.js`: 56 testes passam.
  - `ruff check` e `ruff format --check` sem achados; `mypy` sem erros; `pytest -q` com 977 passados e 6 pulados
    (`tests/unit/test_workflows.py` incluído).
  - Chromium, site sintético fora do repositório:
    - duas abas no mesmo navegador: a A salva, a B salva, a A salva de novo sem recarregar, e as três ficam;
    - a B exclui uma da A, a A grava de novo, e a excluída não volta;
    - regressão do D0 (Vencedor e Placar × 375/1280 × 2 temas): 8 de 8 sem rolagem lateral, sem erro de JS e sem
      "chance" visível;
    - Ao vivo: 6 de 6.
- **SHA-256 da `0008_simulador_consenso.sql`**: `62e5eb21480cc498980dede83163f1720f890c874c9efd8192cb40c2186867e2`
  (12.924 bytes).
- **Limitações**:
  - O stub não é o Supabase: não testa PostgREST nem Auth real.
  - O CI ainda não roda o `run.sh` (precisaria de Postgres no runner).
  - `node --test tests/js/` (diretório) falha no Node 22; o CI usa o glob do shell.
- **Pendente**:
  - **Dono**: rodar a `0008` inteira no SQL Editor depois de conferir o SHA-256; decidir CAPTCHA ou e-mail confirmado.
  - **Agente 05**: dizer "aproximado" na média dos visitantes (a resposta traz `noise_people`).
  - **Agente 06**: revisar.
  - Nada foi aplicado em produção.

## Agentes 04/05/08: privacidade publicada e segurança do simulador antes de escalar (Kanban #27 + #38, 2026-11-26)

- **O que mudou**:
  - **Página `#/privacidade`** (`apps/web/assets/privacy.js`, estilos em `styles.css`): versão publicada do rascunho de
    `docs/project/privacidade-simulador.md`, que agora aponta para ela.
    - Texto conferido com o código atual: chaves do `localStorage`, GitHub Pages, Supabase `us-east-1` (art. 33),
      jsDelivr, o que vai ao clicar em Participar, quem vê o quê, apagar na hora.
    - Atende ao parecer do 00: diz que abrir o Simulador consulta a média no Supabase e baixa a biblioteca do jsDelivr,
      e que em dia de jogo as páginas da Série A (e o Ao vivo a cada 15 s) consultam os placares parciais.
    - Controlador **Vítor Pereira (Duck AI Labs)** e contato parametrizados em `CONTROLLER`, no topo do arquivo.
      `email` está vazio, então a página indica o repositório e pede para não escrever dado pessoal na issue.
    - O parágrafo da Cloudflare só aparece com o Turnstile ligado.
    - A página abre mesmo se as probabilidades não carregarem (`renderPrivacy` antes da checagem do snapshot).
  - **Links**: rodapé da Série A e dos 4 sub-sites (`../#/privacidade`), aviso recolhido do Simulador, e uma linha de
    consentimento sob o botão Participar. O `storageNote` deixou de dizer "ligadas só ao seu apelido": são ligadas a
    uma conta sem nome.
  - **SRI no SDK** (`simulator-cloud.js`): `integrity="sha384-0w2KAL2YHP6wKOkUDzkCDGgVvfmHnj02DHeQ6XcHOgTfFsGyonKOpShMH1x6nk9o"`
    e `crossorigin="anonymous"` para `@supabase/supabase-js@2.45.4/dist/umd/supabase.js`.
    - O hash foi calculado sobre o arquivo do tarball do npm, conferido com o `sha512` que o registro publica.
    - O jsDelivr está bloqueado pelo proxy deste ambiente, então a igualdade com o arquivo servido por ele **não foi
      vista daqui**. O jsDelivr `/npm/` serve o arquivo do pacote sem alteração.
    - Se vier diferente, o navegador não executa a biblioteca e o simulador fica só no aparelho, com aviso.
  - **Filtro de apelidos** (`nicknameProblem`): palavrões, ofensas comuns e nomes que imitam o site.
    - Pega acentos, números no lugar de letras e letras repetidas. Termos curtos só como palavra inteira ("Cuca",
      "Computador", "Picanha" e "Iporá" passam).
    - Apelido já salvo não passa de novo pelo filtro, para conta antiga não quebrar ao mudar só o ranking.
    - Sugestão de trava no banco em `infrastructure/supabase/sugestoes/apelidos_bloqueados.sql`, **não aplicada**: só
      confere apelido novo ou trocado (`AIN01`) e traz a consulta de revisão manual.
  - **Gancho do Turnstile**: `turnstileSiteKey: ""` em `simulator-config.js`. Vazio, o fluxo é o de hoje e nada carrega
    da Cloudflare. Preenchido, o token vai em `signInAnonymously` e `signInWithOtp`. O script da Cloudflare não aceita
    SRI (ela o atualiza na mesma URL).
- **Evidência**:
  - **G4**: `check_g4_attribution` com as atribuições reais dos adaptadores (Adão Duque v18 e football-data.org) sobre
    `apps/web/index.html` deu OK; o link "Pedir a retirada" está presente.
  - **Página de privacidade**: Playwright 375/1280 × 2 temas, 4 de 4 sem rolagem lateral, sem erro de JS, sem
    "chance", e sem frase do tipo "nada vai/sai".
  - **Links**: rodapé → `#/privacidade` em todas as telas, e também a partir de `/la-liga/`. No Simulador, os links de
    consentimento e do aviso estão presentes.
  - **SDK**: carregado com o `integrity` certo (arquivo do npm servido no lugar do jsDelivr); o arquivo adulterado
    (1 linha a mais) foi bloqueado e o simulador mostrou "Servidor indisponível… continuam salvas neste aparelho".
  - **Turnstile**: com site key de teste, o pedido `/auth/v1/signup` levou `gotrue_meta_security.captcha_token`, e a
    página de privacidade passou a citar a Cloudflare. Nos testes do Turnstile e da privacidade, nenhuma chamada foi ao
    Supabase de produção (interceptadas).
  - **D0**: regressão em 8 de 8 combinações.
  - **Trava SQL**: Postgres 16 descartável (UTF8) com `0001`–`0007` e o stub de testes. Recusa "C4R4LH0 fc",
    "Pútaaaa" e "cu de mae"; aceita "Computador" e "Cuca 10"; conta antiga muda o ranking e regrava o mesmo apelido,
    mas não troca por outro ruim; reaplicar o arquivo não dá erro.
  - **Python**: `tests/unit/test_simulator_cloud_js.py` com 20 testes (apelidos, mesma lista no navegador e no SQL,
    SDK com versão e SRI, CAPTCHA desligado em produção). `ruff check` e `ruff format --check` sem achados, `mypy`
    sem erros, `pytest -q` com 997 passados e 6 pulados.
- **Limitações**:
  - A página não é parecer jurídico: base legal (art. 7º, I e art. 33, VIII) e o "sem prazo para contas sem uso"
    pedem revisão de alguém com LGPD.
  - O filtro de apelidos é deliberadamente curto e não pega tudo.
  - A região `us-east-1` vem do rascunho e do dono (não aparece no código).
- **Pendente**:
  - **Dono**: preencher `CONTROLLER.email` com um e-mail público, se quiser; conferir o SRI em produção (abrir
    `#/simular` e ver que não há erro de "integrity" no console); decidir aplicar a trava SQL; se ligar o Turnstile,
    site key primeiro e Supabase depois.
  - **Agente 08**: revisar os textos.
  - **Agente 06**: revisar.

## Agentes 01/02/04/05/06: mata-mata real da Champions League (Kanban #26, ADR-0012 Decisão 5, 2026-11-26)

- **O que mudou**:
  - **Ingestão** (`europe/ingest.py`):
    - confronto sem os dois clubes definidos sai, porque não é jogo marcado;
    - `decided_score` tira o placar de 90 minutos de `regularTime` quando houve prorrogação ou pênaltis, e guarda o
      total dos 120 minutos e os pênaltis em colunas próprias;
    - duração desconhecida ou campo ausente dá `SourceFormatError`.
  - **Leitura e validação do mata-mata** (novo `europe/knockout.py`): fases suportadas `PLAYOFFS`, `LAST_16`,
    `QUARTER_FINALS`, `SEMI_FINALS` e `FINAL`. Confere:
    - mando invertido na volta;
    - agregado sem gol fora, prorrogação só com empate e pênaltis só com empate depois da prorrogação;
    - progressão entre fases (só passa quem venceu a anterior; nas oitavas, o top 8 não aparece no playoff);
    - chave do Art. 19: 12 sorteios binários e só as configurações que batem com os confrontos reais.
  - **Trava**: `ensure_league_phase_only` saiu. Formato fora do conhecido continua parando a previsão com
    `KnockoutFormatError`:
    - fase desconhecida;
    - mata-mata durante a fase de liga;
    - chave impossível;
    - empate em todos os critérios até o 24º.
  - **Simulação** (`europe/simulation.py`):
    - `run_knockout` parte do estado real: confronto decidido não é sorteado, a ida real entra com o placar, e o mando
      é o da fonte;
    - o caminho da fase de liga não mudou (mesma sequência de sorteios); `final_league_order` aplica o Art. 18 com a
      fase de liga encerrada.
  - **Previsão** (`europe/forecast.py`, schema 1.1): `phase`, `current_stage` e `knockout`. Cada confronto traz os
    jogos (placar só se encerrado; probabilidade só se por disputar), o agregado, o vencedor e a probabilidade de
    cada clube passar. Mais duas advertências na metodologia.
  - **Gate** (`europe/gate.py`, `check_knockout`):
    - mata-mata só com a fase de liga encerrada;
    - jogo encerrado sem probabilidade, jogo por disputar sem placar e com 1X2 que soma 1;
    - avanço que soma 1 e é igual à tabela fase a fase, e vencedor com avanço certo;
    - o `summary_line` diz a fase atual.
  - **Site** (`apps/web-champions/app.js` e `styles.css`, v2.1):
    - Início e Chave mostram os confrontos reais em cards, com agregado, placares de ida e volta (prorrogação e
      pênaltis com a sigla de cada lado) e "passa" ou "título" em porcentagem;
    - fases ainda sem confronto mostram quem chega lá;
    - os jogos por disputar do mata-mata entram em Próximos jogos e no "Seu time".
    - "garantido", "campeão" e "—" na tabela fase a fase vêm só de fatos (confronto decidido, top 8, eliminado),
      nunca de 100% ou 0% da simulação.
    - O item do menu passou de "Chave provável" para "Chave".
- **Evidência**:
  - **Testes**: `tests/unit/test_champions.py` com 41 testes, todos sintéticos:
    - fase de liga (os antigos, mais a previsão completa passando no gate);
    - meio dos playoffs com a ida disputada: totais 16/8/4/2/1; top 8 com 100% nas oitavas; do 25º ao 36º com 0%;
      0 x 4 na ida dá mais de 95% ao 9º; 256 chaves possíveis;
    - oitavas: decisão nos pênaltis; playoff decidido vira 1 ou 0; confronto decidido não é simulado;
    - final: só os dois finalistas somam o título; final nos pênaltis com 1 campeão; com as semifinais conhecidas
      sobram só as 2 chaves espelhadas;
    - recusas de formato;
    - ingestão do v4.
  - **Previsão completa**: `build_forecast` sintético na fase de liga e no meio dos playoffs passa em
    `check_forecast_core`, e o gate pega placar num jogo por disputar.
  - **Fase de liga intacta**: o resultado da simulação na fase de liga é idêntico byte a byte antes e depois da
    mudança (hash `218dbc9956838c47` nos dois).
  - **Site**: Playwright no site da Champions (fora do repositório), com previsões sintéticas de 4 estados (fase de
    liga, meio dos playoffs, oitavas, final) × Início, Chave, Jogos e Fase de liga × 375/1280 px × 2 temas. Sem erro
    de JS, sem rolagem lateral, sem "chance", sem NaN ou undefined.
  - **Código**: `ruff check`, `ruff format --check` e `mypy` sem achados; `pytest -q` com 1006 passados e 6 pulados.
- **Limitações**:
  - Os nomes das fases do football-data.org (`PLAYOFFS`, `LAST_16`…) seguem a documentação do v4. Não vi um payload
    real do mata-mata, porque a API não é alcançável deste ambiente. Um nome diferente cai na trava, não em número
    errado.
  - O lado da chave sorteado pela UEFA não vem na fonte. Até as fases seguintes aparecerem, a simulação sorteia entre
    as chaves compatíveis.
  - Perna com resultado dado pela organização (W.O.) continua fora, como antes.
- **Próximo responsável**:
  - **Agente 06**: revisar as regras do mata-mata e as recusas.
  - **Agente 03**: conferir o Art. 21 no texto oficial.
  - **Agente 07**: nada muda no workflow (mesmos comandos).
  - **Agente 00**: decidir se vale um arquivo de referência com a chave oficial.

## Agentes 05/08: polimento UI Série A — Desktop 1280 px, Simulador e Rodada a rodada (Kanban #43, D-052, 2026-11-26)

- **O que mudou**:
  - **Desktop `1C` (`apps/web/assets/app.js`, `apps/web/assets/styles.css`)**:
    - Home no PC (`>= 900 px`) em faixa Hero panorâmica (`.team-hero` à esquerda, `Próximo jogo` + CTA `Simular` à direita) e 2 colunas abaixo (`Impacto + Disputas` | `Próximos jogos`); Home sem time em 2 colunas (`Próximos jogos` | `Disputas`); removidas travas legadas de `620/720 px` e grade de 2 colunas na Tabela `C2` (`.rg-list`).
    - Home mobile (`< 900 px`) preservada intacta conforme aprovação do dono do produto.
  - **Simulador `2C` e `3B` (`apps/web/assets/simulator.js`, `apps/web/assets/simulator.css`)**:
    - Cabeçalho v2.1 (`Simulador` + sheet `(i)` + pílula de conta abrindo sheet modal com fluxo completo de participação/Turnstile/apelido/avisos/exclusão) e tabs em chips.
    - Início `2C` em 2 colunas no PC com preview interativo do próximo jogo (`Placar exato`, `Vencedor` 1X2 e resumo `Classificação`) levando o 1º palpite direto ao Passo 2 (`.sim-deck-grid` em 2 colunas no PC), nota inline de rascunho e lista compacta `Minhas simulações`.
    - Ranking e Agregado `3B` com pódio top 3 / cards "Onde a torcida mais discorda do modelo" (3 colunas no PC, carrossel snap no celular), tabela `.table-card` com pílulas `vs. Modelo` e estados vazios `.state`.
  - **Rodada a rodada `4A`, `5B + Jornada` e `6C expandida` (`apps/web/assets/rounds.js`, `apps/web/assets/rounds.css`)**:
    - Cabeçalho com chips `Visão geral · Por time · Comparar`.
    - `4A`: gráfico padrão "Corrida rodada a rodada" (top 4 clubes por pico na disputa, rótulos coloridos diretos no fim das linhas e barra de leitura viva) com alternância `Corrida | Agito` (1 cor `--libertadores` + destaque `--signal` só no pico) e rodadas decisivas em 2 colunas no PC.
    - `5B + Jornada`: seletor `[escudo] Nome ▾` em sheet, 4 cards de resumo, grid 2 colunas no PC com gráfico unificado (`Probabilidades | Posição`) + tabela completa recolhível à esquerda, e `Momentos decisivos` (2 extremos) + `Jornada na temporada` (linha do tempo cronológica clicável sincronizada com o gráfico) à direita.
    - `6C expandida`: chips de até 4 clubes com aro colorido + sheet de adição, playback `▶ Evoluir` + slider sincronizados ao vivo com a `Foto da Rodada` ao lado (`Comparados | Tabela`, com setas `▲/▼` de posição).
  - **Documentação**: `docs/brand/BRAND_DECISIONS.md` (D-052) e `docs/ux/REDESIGN_SPEC.md` (§6 v2.2).
- **Evidência**:
  - `node --check apps/web/assets/app.js apps/web/assets/simulator.js apps/web/assets/rounds.js` sem erros.
  - `node --test tests/js/*.test.js`: **56/56 passaram** (incluindo invariante de não duplicação da lógica pura em `simulator.js`).
  - Playwright (Firefox headless, com JSONs reais da temporada 2026 servidos em overlay fora do repositório): **17 visões auditadas** em `1280×800` e `375×812` (escuro e claro), `overflow: false` em 17/17 (`scrollWidth === innerWidth`), 4 folhas CSS carregadas, zero ocorrências de "chance" no diff (D-046), e fluxos interativos validados (preview `2C` → Passo 2, `4A` Corrida/Agito, `5B` Jornada clicável, `6C` Tabela + slider R15).
- **Premissas e limitações**:
  - `pytest` completo da suíte Python roda no CI do GitHub Actions ao abrir o PR (VM local sem `pandas` instalado no ambiente padrão).
- **Próximo responsável**:
  - **Agente 06 / dono do produto**: revisão visual do PR da branch `feat/polimento-ui-serie-a` e merge após CI verde.

## Outras competições v2: paridade com a Série A e histórico rodada a rodada (Kanban #44, 2026-11-26)

- **O que mudou**:
  - **Seu Time só na Série B**: o card saiu do Início da Premier League, da LaLiga e da Champions; a Home delas abre
    em próximos jogos e disputas (ou chave). O Mundial de LoL não tinha o card.
  - **`apps/web/assets/competition.js` e `.css`** (compartilhados pelos 5 sub-sites):
    - classificação por disputa (C2 da Série A) com chips (`Título · Top 4 · Rebaixamento · Tabela completa` nas ligas;
      `Sobe direto · Sobe · Playoff · Cai · Tabela completa` na Série B; `Título · Top 8 · Playoff · Eliminado · Tabela
      completa` na fase de liga da Champions), grupos "garantido / na briga / fora (recolhido)" e barras, em duas
      colunas a partir de 900 px;
    - agenda por dia (faixa de dias + lista do dia, adiados em chip à parte) na Premier League, LaLiga e Champions; a
      Série B 2026 segue com o aviso honesto de jogos sem data;
    - folha do clube (`AIndaDaShell.openSheet`) ao tocar num clube na tabela, nas barras ou nos cards de jogo: posição,
      pontos, probabilidades, faixa de 90% de pontos, próximos jogos e a curva de evolução quando há histórico;
    - aba **Rodadas** (só quando existe `data/history.json` com 2 ou mais pontos): "Por rodada" (chips de rodada e
      disputa, variação em p.p. contra a rodada anterior) e "Por time" (curva e início/pico/agora). Sem o arquivo, ou com
      ele quebrado, a aba não aparece e o resto do site fica igual.
  - **Histórico** (`src/brasileirao/leagues/history.py`, `europe/history.py`, comando `history` das duas CLIs):
    - cada rodada já disputada vira um ponto, refeito como se a edição fosse o último jogo dela, com 5.000 simulações e
      a semente do `forecast.json`, e o modelo de gols treinado uma vez (ele só usa temporadas anteriores);
    - o último ponto é a própria edição publicada (mesmos números do `forecast.json`, sem recalcular) e só entra uma
      vez: se não houve jogo depois do último dia de rodada, o ponto da edição é o da rodada;
    - todo ponto anterior leva `reconstructed: true` e o arquivo `history_mode: "reconstructed"` (R18);
    - Champions: só a fase de liga (rodadas 1 a 8); no mata-mata a história termina na rodada 8.
  - **Gates** (`leagues/gate.py`, `europe/gate.py`): `history.json` é arquivo permitido em `data/` e, se existir, é
    conferido (esquema; competição; modelo e dados iguais aos do forecast; datas crescentes e não futuras; termina na
    edição; ponto anterior sem a marca de reconstrução reprova; `history_mode` coerente; clubes iguais; posições 1 a N;
    soma de cada zona e do título). Sem o arquivo, o gate aprova como antes.
  - **Workflow** (`publish-site.yml` e a cópia em `infrastructure/github-workflows/`): passo `history` por liga com
    `timeout 720` e `|| warning`: se falhar ou estourar, o site sai sem a aba Rodadas. `COMPETITION_HISTORY_SIMULATIONS`
    = 5000. No fallback (liga que falhou), o histórico do site no ar não é reaproveitado: a aba some até a próxima
    execução.
- **Evidência**:
  - `ruff check`, `ruff format --check`, `mypy` sem achados; `pytest -q` com 1103 passados e 1 pulado (a falha de
    `test_match_priors` era `pyarrow` ausente neste ambiente; é dependência `dev` e passou depois de instalada).
  - Testes novos: 22 em `tests/unit/test_leagues.py` (rodadas, ponto final igual ao forecast, reprodutível com a
    semente, `reconstructed`, 9 reprovações do gate, artefato com e sem `history.json`) e 13 em
    `tests/unit/test_champions.py` (inclui mata-mata e título somando 1 a cada rodada).
  - Tempo (sintético, 20 clubes, 30 rodadas, 5.000 simulações por rodada): Premier League 98 s e LaLiga 109 s; com
    380 jogos reais por temporada e 38 rodadas deve ficar na mesma ordem. Champions não foi medida com 5.000.
  - Playwright (Chromium, fora do repositório) nos 5 sub-sites (`serie-b`, `premier-league`, `la-liga`,
    `champions-league`, `mundial-lol`) × 375 e 1280 px × tema escuro e claro: 88 rotas e todas as trocas de chip, clube,
    dia, Rodadas, teclado (Enter) e folha, com chip de competição presente, **zero rolagem lateral e zero erro de JS**;
    Seu Time só na Série B; sem `history.json` (404, 1 ponto ou JSON quebrado) a aba Rodadas some sem erro.
  - Revisão de integração (Agente 00/06/08, 2026-11-26): verificada ausência de vazamento temporal em
    `leagues/history.py` e `europe/history.py` (`goals_model` treinado só em temporadas anteriores) e corrigidos 5 textos
    visíveis que usavam "chance" em vez de "probabilidade" (D-046) em `competition.js`, `web-ligas/app.js` e
    `web-champions/app.js`.
- **Limitações**:
  - **Não rodei com dados reais**: o ambiente não tem as fontes. Os dados do navegador e dos testes são sintéticos
    (`tests/fixtures`), sem escudos (aparecem como círculos). Falta o 06 ver as curvas com os dados reais de uma
    execução do workflow.
  - O histórico é reconstrução com o modelo de hoje: muda inteiro quando o modelo, um placar passado ou o calendário
    mudam (R18). A página diz isso em cada vista.
  - A Série B 2026 e o Mundial de LoL não têm histórico (sem datas por rodada na fonte); a Série B só ganhou os chips de
    disputa e a folha do clube (sem "próximos jogos", pelo mesmo motivo).
  - O toque no escudo ou nome dentro do card de jogo abre o clube; o resto do card abre o jogo. Por teclado só a tabela
    e as barras abrem o clube (o card é um botão só, para não aninhar botões).
- **Próximo responsável**:
  - **Agente 06**: rodar o `history` com dados reais, conferir a curva da primeira rodada em diante e o tempo do passo
    no `publish-site.yml`.
  - **Agente 07**: observar a duração do passo `history` nas primeiras execuções (limite de 12 min por competição).
  - **Agente 08**: revisar os textos curtos (grupos "garantido / na briga / fora", aviso de reconstrução).

## Polimento pós-revisão dos 6 sites publicados (2026-11-26)

Responsável pelo registro: Agente 00 (integração 01 / 05 / 06 / 08).

- **O que mudou**:
  1. **Série B 2026 com fase regular encerrada (`src/brasileirao/serie_b/ingest.py`, `apps/web-serie-b/app.js`,
     `tests/unit/test_serie_b.py`)**: `current_season_from_matrix` e `compose` passaram a aceitar a matriz da temporada
     corrente marcada com `|update=complete` **somente quando todos os pares têm placar**, derivando `reference_date`
     da data da classificação, do campo `término`/`fim` da infobox ou da data de coleta (sempre `<= collected_on`), e
     mantendo a conferência integral (V/E/D/GP/GC) contra `standings.wikitext`. Na interface da Série B, `remaining == 0`
     exibe `"fase regular encerrada · playoffs"` na barra de edição e estado vazio orientado para a chave do playoff em `#/jogos`.
  2. **Home desktop lado a lado nas ligas europeias e Champions (`apps/web-ligas/app.js`, `apps/web-champions/app.js`,
     `apps/web/assets/competition.css`)**: `.comp-home-grid` (`>= 900 px`) coloca `Próximos jogos` à esquerda e `Disputas`
     à direita, deixando ambas as seções visíveis acima da dobra e eliminando o espaço vazio de dias com jogo único. Mobile
     (`< 900 px`) inalterado.
  3. **`Rodadas` nas ligas europeias e Champions (`apps/web/assets/competition.js`, `apps/web/assets/competition.css`)**:
     adicionado modo padrão **`Corrida`** (4 maiores picos na temporada, paleta acessível a daltonismo, rótulos diretos com
     afastamento por passo reverso e cartões clicáveis dos 4 líderes) e scrubber interativo por ponteiro/toque com barra
     `.rr-readout` viva tanto em **`Corrida`** quanto em **`Por time`**.
  4. **Champions `Chave` v2.1 (`apps/web-champions/app.js`, `apps/web/assets/competition.css`)**: removidas as bordas
     superiores brancas herdadas dos `<h2>` legados (`comp-section-h`), seções A–D em cartões `.section-card` em grade 2×2
     e `"Mais prováveis nas semifinais"` em `S.raceCard`.
- **Evidência**:
  - `node --check` nos 4 scripts alterados e `node --test tests/js/*.test.js` (56/56 passaram).
  - `ruff check` e `ruff format --check` limpos em `src/brasileirao/serie_b/ingest.py` e `tests/unit/test_serie_b.py`.
  - Playwright (Firefox) sobre o artefato real publicado (Premier League, LaLiga, Champions e Série B com `remaining=0`,
    1280×800 e 375×812): `0` erros de console/página, `0 px` de overflow horizontal, scrubber vivo verificado em `Corrida`
    e `Por time`, `thick_h2=0` em Champions `Chave`.
  - CI `quality` (`ruff`, `mypy`, `pytest -q`, `node --test`) validado no PR.
- **Próximo responsável**: **Agente 07** acompanha o disparo de `publish-site.yml` em `main` e confirma a atualização da
  Série B 2026 com a fase regular encerrada e os playoffs.


## Ao vivo: placar automático, relógio e bolinha de "ao vivo" (2026-11-27)

- **O que mudou**: `scripts/update_live_scores.py --watch` lê a football-data.org (`FOOTBALL_DATA_ORG_TOKEN`) a cada
  30 s e grava em `live_round_scores` só o que mudou, casando pelo `source_match_id` do `predictions.json` publicado.
  `IN_PLAY`/`LIVE` → live, `PAUSED` → intervalo, `FINISHED` → encerrado; jogo sem placar na fonte é pulado (nunca 0 x 0
  inventado); minuto da fonte quando há, senão estimado pelo pontapé. `live-round.js`: entre atualizações o minuto
  anda sozinho (para 3 min após o fim de cada tempo e nunca anda mais de 20 min sem dado novo), e a página recalcula
  quando o minuto muda; selo com bolinha vermelha pulsando (sem animação com `prefers-reduced-motion`).
- **Evidência**: `ruff`, `ruff format --check`, `mypy` sem achados; `pytest -q` 1121 passaram, 1 falhou
  (`test_match_priors::test_export_writes_parquet_csv_and_manifest`, que falha igual na `main` neste ambiente por falta
  do motor de parquet). Navegador 375 px com snapshot sintético: 30' gravado há 7 min aparece como 37', animação
  `live-pulse` ativa, `scrollWidth` 375.
- **Limitações**: o `--watch` roda na máquina do dono (este ambiente não alcança a fonte nem o Supabase); o minuto
  estimado ignora acréscimos reais.

## Agentes 05/08: carregamento do Simulador com o Duck (D-053, 2026-11-27)

- **O que mudou**
  - `apps/web/assets/duck-loading.js` (novo): `window.AIndaDaLoading.html(texto, { compact, page, detail })`, incluído em `index.html` antes dos scripts que o usam.
  - Estilos `.duck-*` no fim de `simulator.css`.
  - `app.js`: o `skeleton("simular")` mostra o Duck com "Carregando o simulador…" enquanto o snapshot carrega.
  - `simulator.js`: Ranking ("Carregando o ranking…"), Agregado ("Calculando o consenso…") e `jointSlot` compacto ("Sorteando 20.000 campeonatos…"). Sem `AIndaDaLoading`, volta o skeleton antigo.
  - Decisão D-053 em `docs/brand/BRAND_DECISIONS.md`.
  - Nenhum contrato JSON, regra do modelo ou pontuação mudou. `simulator-logic.js` não foi tocado.
- **Assets** (`apps/web/assets/media/`)
  - Origem: vídeo e imagem do dono do produto, gerados no Google Flow, marca Duck AI, direitos do dono.
  - Vídeo: recorte quadrado 1080×1080 (x=540) escalado para 400×400, 24 fps, sem áudio.
    - `duck-simulador-loading.webm`: VP9, 123.947 B.
    - `duck-simulador-loading.mp4`: H.264 `yuv420p`, `+faststart`, 125.960 B.
  - `duck-simulador-loading.webp`: 1º quadro do vídeo, 13.552 B. É o pôster (sem salto ao começar) e a imagem do movimento reduzido.
  - `duck-simulador-loading-compacto.webp`: 192×192 da imagem do dono, 6.850 B. O compacto usa só a imagem parada, por escolha do dono.
- **Comportamento**
  - Sem atraso artificial: o bloco entra com `opacity: 0` e só aparece após 300 ms (CSS), então espera curta não pisca.
  - Some assim que o dado chega, porque o conteúdo real substitui o bloco.
  - Com `prefers-reduced-motion: reduce`, mostra só a imagem.
  - O vídeo tem `muted playsinline` e `aria-hidden`. O bloco tem `role="status"`.
- **Evidência**
  - `node --check` em `app.js`, `simulator.js` e `duck-loading.js`: ok.
  - `node --test tests/js/*.test.js`: 56/56.
  - `ruff check`: ok. `ruff format --check`: ok. `mypy`: 98 arquivos, sem problemas.
  - `pytest -q`: 1109 passed, 6 skipped e 1 falha, que é ambiental. `test_match_priors` exige `pyarrow`, que faltava no contêiner e também falha no `main`. Instalado o `pyarrow`, os 25 testes do arquivo passam.
  - `check_g5_artifact` sobre uma cópia de `apps/web`: sem achados. O gate não filtra `.webm`, `.mp4` nem `.webp`.
  - Playwright em 375×812 e 1280×800, escuro e claro, com site sintético local e Supabase de teste interceptado (zero chamada à produção). Respostas atrasadas só no teste.
    - O Duck aparece (opacity 1, vídeo tocando via `.webm`) na abertura de `#/simular`, no Ranking e no Agregado, e some quando o dado chega.
    - Compacto na probabilidade conjunta (CPU 20× mais lenta): imagem de 72 px no celular e 88 px no PC.
    - Movimento reduzido: só `.webp`.
    - Nenhum texto do bloco contém "chance".
    - Varredura de `#/`, `#/classificacao`, `#/jogos`, `#/simular`, `/ranking`, `/agregado`, `/minhas`, `#/rodadas`, `#/metodologia` e `#/privacidade`: `scrollWidth` igual à largura e 0 erro de console.
- **Limitações**
  - O pipeline completo `publish-site.yml` não foi executado: rodei só a checagem G5 e os testes do `check_site_artifact`.
  - Safari/iOS real não foi testado. O `.mp4` H.264 com `playsinline` é o caminho previsto para ele.
- **Próximo responsável**: 06, para revisar contraste e consistência dos estados. 07 não precisa mudar nada no workflow.

## Agentes 05/08: Duck em todo carregamento real da Home e do Simulador, 1 s mínimo (D-054, 2026-11-28)

- **O que mudou**
  - `duck-loading.js`: `painted()` devolve o instante em que o Duck foi pintado (rAF + `setTimeout 0`, com teto de 100 ms em aba oculta).
  - `hold(instante)` garante 1.000 ms (`MIN_VISIBLE_MS`) de Duck na tela.
  - O CSS deixa de esconder o bloco nos primeiros 300 ms. Agora ele entra com um fade de 200 ms (sem animação com movimento reduzido).
- **Home** (`app.js`)
  - Abertura direta de `#/` ou `#/inicio` com o Duck da página ("Carregando as probabilidades…").
  - `start()` segura o resultado e o erro até completar 1 s.
  - `primeWhatIf()` marca o cálculo como em andamento antes do 1º desenho. Antes, o "E se…" e "O que mais mexe" nunca chegavam a mostrar o carregamento.
  - O Duck compacto aparece nos dois blocos. `computeWhatIf` espera a pintura antes do cálculo pesado e segura o resultado ou o erro por 1 s.
- **Simulador** (`simulator.js`)
  - Ranking e Agregado ("Visitantes") seguram o resultado e o erro por 1 s. A busca começa em paralelo, sem atraso.
  - "As minhas", que não tem espera, não mostra o Duck.
  - A probabilidade conjunta espera a pintura do Duck compacto e segura 1 s.
  - Nenhum contrato, modelo, pontuação ou `simulator-logic.js` mudou.
- **Evidência**
  - `node --check`: ok. `node --test tests/js/*.test.js`: 56/56.
  - `ruff check`, `ruff format --check` e `mypy` (98 arquivos): ok.
  - `pytest -q`: 1110 passed, 6 skipped, com `pyarrow` instalado no contêiner.
  - Playwright em 375×812 e 1280×800, escuro e claro, com site sintético e Supabase de teste interceptado (zero chamada à produção). Um `MutationObserver` mediu quanto tempo cada Duck ficou no DOM:
    - página da Home: 1.026–1.027 ms;
    - "E se…" e "O que mais mexe": 1.094–1.264 ms;
    - Ranking e Agregado: 1.002 ms;
    - "As minhas": sem Duck.
  - O compacto da probabilidade conjunta, o movimento reduzido (só `.webp`), "chance" ausente e o vídeo tocando foram reconferidos.
  - `scrollWidth` ficou igual à largura em `#/`, `#/classificacao`, `#/jogos`, `#/simular`, `/ranking`, `/agregado`, `/minhas`, `#/rodadas`, `#/metodologia` e `#/privacidade`, com 0 erro de console.
- **Limitações**
  - Com placar ao vivo mudando, o "E se…" é recalculado, e o Duck compacto volta por 1 s a cada recálculo.
  - Safari/iOS real não foi testado.
- **Próximo responsável**: 06, para revisar.

## Agentes 05/08: Ao vivo na aba (D-055, 2026-11-28)

- **O que mudou**
  - `app.js`: conta os jogos da edição sem placar oficial com status `live` ou `ht` em `live_round_scores` e grava em `data-live-count` no `<html>`.
    - A contagem acontece na carga e depois a cada 60 s, só com a aba visível e enquanto há jogo do dia sem placar final.
    - O intervalo só atualiza o aviso, sem redesenhar a página.
    - Expõe `window.AIndaDaLiveTab(rows)`, que `live-round.js` chama a cada busca de 15 s na página Ao vivo.
  - `mobile-nav.js` (compartilhado pelas competições) reage a `data-live-count`:
    - no menu do PC, o link vira pílula com bolinha e "· N jogos", e o `aria-label` passa a ser "Ao vivo, N jogos agora";
    - no celular, "Ao vivo" (já montado e escondido) ocupa o lugar do último item da barra, "Simular" na Série A, e esse item vai para o topo de "Mais";
    - "Mais" fica marcado como ativo quando a página atual está nele.
    - Sites que não marcam o atributo não mudam.
  - `styles.css`: tokens `--live`, `--live-ink` e `--live-wash` nos dois temas, mais a pílula, o item vermelho com bolinha e o pulso. Com movimento reduzido, sem animação.
  - Nenhum contrato, modelo ou número mudou.
- **Evidência**
  - `node --check`: ok. `node --test tests/js/*.test.js`: 56/56.
  - `ruff check`, `ruff format --check` e `mypy` (98 arquivos): ok.
  - `pytest -q`: 1110 passed, 6 skipped.
  - Playwright em 1280×800 e 390×844, escuro e claro, com relógio fixo num dia de jogo sintético e `live_round_scores` de teste interceptado (zero chamada à produção):
    - **2 jogos (1 `live`, 1 `ht`)**: PC mostra "Ao vivo · 2 jogos"; a barra fica Início, Tabela, Jogos, Ao vivo, Mais; "Mais" abre com Simular primeiro.
    - **Navegação**: tocar em Simular dentro de "Mais" leva a `#/simular` com "Mais" ativo; tocar em Ao vivo leva a `#/ao-vivo` com o item ativo.
    - **Sem jogo, ou quando os jogos acabam**: tudo volta ao normal.
    - **Movimento reduzido**: `animation: none`.
    - **Série B** (mesmo menu): barra sem mudança.
    - `scrollWidth` igual à largura e 0 erro de console.
  - Achado e corrigido durante o teste: uma variável usada antes de existir quebrava a barra do celular em todas as páginas. O teste pegou isso antes do commit.
- **Limitações**
  - O aviso depende do `live_round_scores`, alimentado pelo `--watch` ou pelo workflow `watch-live-scores.yml`. Sem ele, o aviso não aparece.
  - Atraso máximo de cerca de 1 min fora da página Ao vivo.

## Agente 07: placar ao vivo automático nos horários de jogo (2026-11-29)

- **O que mudou**
  - `watch-live-scores.yml` (e a cópia em `infrastructure/github-workflows/`) ganhou `schedule`: a cada 15 min, das 10h à 0h45 de Brasília (`*/15 13-23` e `*/15 0-3` UTC).
  - No agendamento, o novo passo `--plan-window` de `scripts/update_live_scores.py` lê o `predictions.json` publicado e calcula quantos minutos vigiar.
    - A janela vai de 15 min antes do início até 130 min depois do último jogo sem placar oficial, com no máximo 300 min.
    - Sem jogo na janela, o workflow sai em segundos.
  - O disparo manual continua igual. A `concurrency` impede dois monitoramentos ao mesmo tempo.
- **Motivo**: o aviso de ao vivo na aba (D-055) e os placares dos cards dependiam de alguém disparar o workflow à mão. No jogo do Botafogo, em 28/11, ninguém disparou.
- **Evidência**
  - 7 testes novos de `watch_minutes` em `tests/unit/test_update_live_scores.py` cobrem: sem jogo, 15 min antes, jogo em andamento, fim aos 130 min, último início e jogo encerrado.
  - O limite de 300 min também é testado.
  - `pytest -q`: 1117 passed, 6 skipped. `ruff check`, `ruff format --check` e `mypy`: ok.
- **Limitações**
  - O GitHub pode atrasar o agendamento em alguns minutos.
  - Jogo sem `kickoff_utc` no snapshot não abre a janela: use o disparo manual.
  - A janela segue o horário publicado no snapshot. Se um jogo for remarcado sem nova publicação, use o disparo manual.

## Ao vivo: correções depois dos jogos de 27–29/11 (2026-11-29)

- **Diagnóstico (logs do watch-live-scores)**:
  1. *Gatilho*: o `schedule` do GitHub Actions (a cada 15 min) rodou só 2 vezes em dois dias; em 29/11 os jogos
     das 16h só começaram a ser vigiados às 18h01, nos acréscimos.
  2. *Fonte*: a football-data.org (plano gratuito) alterna respostas novas e antigas. No Botafogo x Bahia (28/11)
     o placar gravado foi 0-1 → 1-1 → 0-1 → 1-1 → 1-2 → 0-1 → 1-2 (encerrado) → 0-1 (ao vivo) …; a página
     mostrava gol sumindo e jogo encerrado voltando a ao vivo. Entre as leituras, o jogo também some da fonte.
- **O que mudou**:
  - `scripts/update_live_scores.py`: `ScoreStabilizer` no `--watch`. Avanço (gol a mais, status à frente) grava na
    hora; recuo só depois de 3 leituras iguais seguidas (~90 s, gol anulado de verdade); minuto não volta. Ao
    começar, lê a tabela para não aceitar resposta antiga depois de um reinício. Pedido à fonte com
    `Cache-Control: no-cache`.
  - `infrastructure/supabase/migrations/0008_live_watch_dispatch.sql` (**não aplicada**; SHA-256
    `bc57037681ac4ebd0b0cc21608acbde1cfd512da1eff598d0ead9de46236f803`): `pg_cron` a cada 5 min confere
    `sim_matches`; com jogo na janela (15 min antes a 150 min depois do início, sem placar oficial), dispara o
    `watch-live-scores.yml` pela API do GitHub (`workflow_dispatch`, `auto=true`), no máximo a cada 20 min. Token do
    GitHub no Vault. O `schedule` do GitHub fica como reserva.
  - `watch-live-scores.yml` (e a cópia em `infrastructure/github-workflows/`): input `auto` usa a janela calculada.
- **Evidência**: `ruff`, `ruff format --check`, `mypy` sem achados; `pytest -q` 1137 passaram, 1 falhou
  (`test_match_priors::test_export_writes_parquet_csv_and_manifest`, igual na `main` neste ambiente, sem motor de
  parquet). Testes novos reproduzem a oscilação de 28/11 (IDs sintéticos). Migração 0008 num PostgreSQL 16 local com
  `cron`, `net` e `vault` simulados: idempotente; sem jogo, jogo encerrado e jogo de 2h20 atrás não disparam; sem
  token avisa; com token dispara a URL e o corpo certos; trava de 20 min; `anon` não executa nem lê.
- **Limitações**: a fonte gratuita continua com algum atraso e o minuto é estimado. Sem o token no Vault, só o
  `schedule` do GitHub dispara (pouco confiável).
- **Próximo responsável**: dono — criar o token, guardar no Vault e aplicar a 0008 antes de 02/12.
- **Ensaio com outra liga (2026-11-29)**: `--watch --competition PD` (ou PL, SA, BL1, FL1, CL; também no
  `watch-live-scores.yml`, campo `competition`) lê a mesma fonte e passa pelo mesmo filtro, sem snapshot e sem
  gravar nada; o log mostra cada placar aceito e cada resposta antiga segurada. Serve para ensaiar fonte, filtro,
  minuto estimado e o Actions antes de 02/12. A página e o disparo pelo Supabase continuam só da Série A.
- **Ajustes de 2026-11-30**: (1) placar "ao vivo" sem gravação nova há mais de 40 min passa a aparecer como
  "Sem atualização desde HH:MM", sem bolinha e fora da contagem de jogos ao vivo (em 29/11 o Coritiba x Flamengo
  ficou "ao vivo 95'" porque o monitor encerrou antes do fim); (2) janela do monitor e do disparo vai de 130 para 150
  min depois do início. Publicação 121 (29/11) reprovada pela checagem do artefato: a fonte devolveu dados antigos
  (snapshot 27/11 contra 28/11 no ar); nova publicação manual disparada.

## Ao vivo nas ligas europeias: LaLiga e Premier League (2026-11-30)

- **Pedido do dono**: página ao vivo da LaLiga para Espanyol x Getafe (30/11, 17h de Brasília).
- **O que mudou**:
  - `infrastructure/supabase/migrations/0009_live_competition.sql` (**não aplicada**; SHA-256
    `e69e598524c84246b6cfdcdd130314fbe0a904900d63ae4a95b146fbcdc1dd73`): coluna `competition` em
    `live_round_scores` (padrão `serie-a`; aceita `serie-a`, `la-liga`, `premier-league`) e índice por liga.
  - `scripts/update_live_scores.py`: `--watch --competition PD|PL` grava de verdade, com `competition`; acha o jogo no
    `forecast.json` publicado pelos dois clubes (nomes da fonte → `club_id` por `data/reference/clubs_*.csv`, igual ao
    `ClubRegistry`). A Série A grava sem a coluna (funciona antes e depois da 0009). Outras ligas continuam ensaio.
  - `apps/web/assets/league-live.js` e `league-live.css`; aba "Ao vivo" em `apps/web-ligas` (`index.html`, `app.js`):
    placares com bolinha e relógio, tabela de agora e chances de cada zona do regulamento recalculadas no navegador
    (20 mil simulações com semente), variação contra o mesmo cálculo sem os placares de agora.
- **Evidência**: `ruff`, `ruff format --check`, `mypy` sem achados; `pytest -q` 1156 passaram, 1 falhou
  (`test_match_priors::test_export_writes_parquet_csv_and_manifest`, igual na `main` neste ambiente). Testes novos:
  8 do `league-live.js` no Node e 8 do monitor das ligas. 0009 num PostgreSQL 16 local por cima da 0007: idempotente;
  linha antiga vira `serie-a`; gravação da Série A sem a coluna continua; `la-liga` grava; liga desconhecida
  recusada; `anon` lê e não escreve. Navegador (forecast sintético, Supabase simulado), 375 e 1280 px: sem rolagem
  horizontal; sem jogos → aviso; 10 ao vivo → bolinha, minuto, tabela com ▲▼ e chances; encerrados → "Fim · provisório".
- **Limitações**: desempate aproximado (pontos, saldo, gols pró; o confronto direto não está no forecast); gols
  restantes por Poisson com os gols esperados do modelo; a página fica no forecast da última publicação.
- **Próximo responsável**: dono — aplicar a 0009 antes das 17h; Agente 06 — revisão.
- **Ajuste da revisão (2026-11-30)**: o avaliador do dono apontou que rodar PD com `auto=true` usaria a janela da
  Série A, e que um monitor ativo seguraria os outros. Agora a fila do `watch-live-scores.yml` é uma por liga
  (`watch-live-scores-<liga>`) e a janela automática só vale para BSA; nas outras ligas vale a duração informada.

## Homologação da evolução visual (PR #22): revisão e correções da etapa 1 (2026-12-02)

- **Pedido do dono**: avaliar a branch `homologacao/evolucao-visual-mobile` (originalidade, funcionalidade, código e
  beleza) e dividir as correções em 3 etapas: esta (código e integridade), depois ajuste visual com verificação no
  navegador, depois legibilidade do JavaScript e CI.
- **O que mudou (etapa 1)**:
  - `live-round.css`: o visitante encostava no placar (`row-reverse` com `flex-end` empurra para a esquerda); agora o
    placar fica simétrico na lista do Ao vivo e no Modo TV.
  - `rounds.js`, `visual-landing.js` e o laboratório: no toque, a rodada só muda num arraste horizontal ou num toque
    parado; deslizar na vertical sobre o gráfico rola a página sem trocar a rodada. Mouse e teclado sem mudança.
  - `/conhecer/` sem edição: o card de partida não fica mais em "Carregando…", o CTA vira "Abrir as probabilidades ›"
    e o texto deixa de falar em "ambiente"; "Queda" passa a "Rebaixamento", como no resto do produto.
  - `league-live.js`: "chances" → "probabilidades" no texto visível e na legenda para leitor de tela (D-046); o Modo
    TV das ligas abre na disputa mais indefinida do clube na edição publicada (o líder não abre em "Permanência >99,9%").
  - Textos: "Simular cenários da rodada" no título do diálogo; "Ainda não jogou na rodada" com maiúscula.
- **Evidência**: `node --test tests/js/*.test.js` 152/152; `tests/browser/visual-lab.cjs` 628/0; Playwright (dados
  sintéticos, Supabase simulado): placar do visitante a 584–609 px numa coluna de 429–638 px (antes 429–453); deslize
  vertical em 320 e 390 px rola 185 px sem trocar a rodada (antes trocava em 320 px), arraste horizontal e toque
  continuam escolhendo a rodada; zero erro de console.
- **Pendências do dono**:
  - `/conhecer/` mostra Título da edição (20 mil simulações) ao lado do gráfico por rodada (`rounds.json`, menos
    simulações) com valores diferentes para a mesma data: usar o valor da edição no último ponto ou explicar.
  - Direção visual da `/conhecer/` (manchete gigante, rótulos numerados, gráfico decorativo): pede mockup A/B.
  - Atribuições do G4 agora ficam dentro de um `<details>` fechado no rodapé; o gate passa (texto no HTML), mas deixam
    de ficar visíveis.
  - Rodapé editorial, landing, Modo TV e destaque da aba ainda sem registro em `docs/brand/BRAND_DECISIONS.md`.
- **Próximos responsáveis**: etapa 2 (ajuste visual verificado no navegador) e etapa 3 (legibilidade do JS novo e
  suíte WebKit no CI), na ordem, sobre esta branch; Agente 06 revisa ao fim.

## Homologação da evolução visual (PR #22): etapa 2 e CI verde (2026-12-02)

- **Etapa 2 (commit `0c35d80`, do dono)**: card "Seu time agora" em duas colunas no PC (sem vazio à direita); diálogo
  "Simular cenários da rodada" com chips (Modelo atual, mandante, Empate, visitante) no lugar de 10 `<select>`, sem a
  barra branca no título; selects do Modo TV sem corte no celular; seta em "Como é calculado"; rodapé do celular volta
  a mostrar Explore, Transparência e Competições em duas colunas.
  - **Evidência**: Playwright em 1280, 390 e 320 px, claro e escuro (dados sintéticos, Supabase simulado): sem rolagem
    horizontal, zero erro de console; colunas do card 599/399 px no PC; 40 chips, marcar um chip e calcular devolve o
    resultado; foco volta a "Simular cenários" ao fechar; selects da TV sem corte. `node --test` 152/152;
    `visual-lab.cjs` 628/0.
  - **Pendente da etapa 2**: mockups A/B da `/conhecer/` (não feitos); no celular os chips ficam 2×2 e "Modelo atual"
    marcado pinta os 10 jogos de vermelho; o rótulo do chip passa duas vezes por `escapeHtml`; a caixa vazia do
    gráfico no PC é grande para uma frase.
- **CI do PR #22 (falhava desde `f472a70`)**:
  - `visual-qa.yml` copiado para `infrastructure/github-workflows/` (`test_copies_match_active_workflows`).
  - `watch-live-scores.yml`: removido o envio de `data/snapshots/live_history_*.jsonl` como artefato
    (`test_no_workflow_uploads_data_files`, ADR-0008). Decisão do dono: o histórico durável fica só no Supabase
    (`live_round_snapshots`); o JSONL continua sendo escrito no runner como reserva local e é descartado ao fim.
    Runbook atualizado.
  - **Evidência**: `pytest -q tests/unit/test_workflows.py` 62 passaram; `pytest -q tests` 1163 passaram, 6 pulados
    (sem `fastapi` neste ambiente e CSV local).
- **Próximos responsáveis**: Antigravity — pendências da etapa 2 e mockups A/B; GPT/Codex — etapa 3 (legibilidade do
  JS e suíte WebKit no CI); Agente 06 — revisão final antes de sair do rascunho.

## Homologação da evolução visual (PR #22): pendências da etapa 2 e mockups A/B de `/conhecer/` (2026-12-02)

- **Pedido do dono**: corrigir detalhes visuais no diálogo "Simular cenários da rodada" e no card "Seu time agora"
  (`apps/web/assets/live-round.js` e `live-round.css`), sem alterar `/conhecer/`, e entregar 2 mockups (A e B) lado a
  lado em 390 px e 1280 px (claro e escuro) com dados fictícios para decisão.
- **O que mudou (Parte A)**:
  - `apps/web/assets/live-round.css`: no celular (`<= 600 px`), os chips do diálogo "Simular cenários da rodada" deixam
    "Modelo atual" numa linha própria (`grid-column: 1 / -1`) e `Mandante / Empate / Visitante` numa linha de 3 colunas.
  - `apps/web/assets/live-round.css`: o estado neutro marcado (`Modelo atual` com `aria-pressed="true"`) usa destaque
    discreto (`--surface-3` e borda `--ink-faint`); o vermelho (`--signal-fill`) aparece apenas quando o usuário escolhe
    um desfecho (`H`, `D` ou `A`).
  - `apps/web/assets/live-round.js`: removido o `escapeHtml()` duplicado nos rótulos dos chips em `showScenario()`, já
    que `shortName()` devolve HTML escapado.
  - `apps/web/assets/live-round.js` e `live-round.css`: no desktop, quando ainda não há curva temporal no card "Seu time
    agora", a coluna direita passa a agrupar posição/pontos e nota da partida (que já existiam no card) acima de um aviso
    compacto de evolução (altura ~39 px em vez de caixa tracejada esticada).
- **Parte B (`/conhecer/`)**: `apps/web/conhecer/` **não foi alterado**. Gerados mockups A ("Cartão direto do clube") e
  B ("Impacto por jogo da rodada") fora do código publicado, marcados como dados fictícios, exibindo **AInda dá?**, a
  pergunta **"Seu time ainda dá?"** e probabilidade em destaque, com capturas lado a lado em 390 px e 1280 px nos temas
  escuro e claro.
- **Evidência**:
  - `node --test tests/js/*.test.js`: 152/152 passaram (0 falhas).
  - `node tests/browser/visual-lab.cjs` (Chromium headless): 628/628 passaram (0 falhas).
  - Playwright WebKit (`apps/web` com dados sintéticos e Supabase simulado) em `320`, `390` e `1280 px`, temas claro e
    escuro: rolagem horizontal `0 px` na página e no diálogo; `0` erros de JavaScript; `0` ocorrências de "chance";
    `0` escapes duplicados nos chips; em `320` e `390 px`, "Modelo atual" ocupa a primeira linha inteira (`44 px` de
    altura) e os 3 desfechos ficam alinhados na segunda linha; estado padrão neutro sem vermelho (`rgb(44, 49, 56)` no
    escuro, `rgb(231, 229, 221)` no claro) e vermelho (`rgb(217, 56, 30)`) só ao selecionar um resultado; caixa vazia de
    evolução no desktop com `39 px` de altura.
- **Pendente**:
  - Escolha do dono entre Mockup A e Mockup B antes de implementar qualquer mudança em `apps/web/conhecer/`.
  - Validação em aparelhos físicos Android e iOS (os testes acima são emulação Playwright).
  - Registro das evoluções visuais pendentes em `docs/brand/BRAND_DECISIONS.md`, etapa 3 (legibilidade do JS novo e suíte
    WebKit no CI) e revisão final do Agente 06 antes de merge na `main` ou deploy.

## Homologação da evolução visual (PR #22): etapa 3 (2026-12-02)

- **Contexto**: o Codex não conseguiu clonar o repositório (falha de DNS no ambiente dele); a etapa foi feita aqui.
- **O que mudou**: `live-ux.js`, `live-round.js`, `visual-landing.js` e `live-tv.js` formatados com Prettier 3.3.3
  (`--print-width 120`), um commit por arquivo; no Modo TV os painéis (jogos, tabela, destaque) e na landing a leitura
  do gráfico foram divididos em partes nomeadas. `visual-qa.yml` ganhou o job `homologation` (Chromium + WebKit,
  Playwright 1.51.0 isolado), espelhado em `infrastructure/github-workflows/`.
- **Evidência de que nada mudou**: minificado pelo esbuild idêntico antes/depois em `live-ux.js` e `live-round.js`;
  DOM de 26 cenários (Ao vivo 1280/390, troca de disputa, Modo TV pelo botão e pela rota, cenário com chip calculado,
  falha 503, `/conhecer/` com e sem edição, Ao vivo e TV da Premier League e da LaLiga) idêntico byte a byte ao de
  antes; `node --test` 152/152; `visual-lab.cjs` 628/0; CI `quality` e `visual-lab` verdes.
- **Job `homologation` vermelho (54 falhas) — falha da suíte, não do site**: `build_synthetic_api` monta uma API falsa
  fora do contrato (sem `points_interval_90` nos times, sem `clubs` no `rounds.json`, campos do simulador ausentes,
  que viram "undefined"). Com o export real as mesmas rotas não têm erro nem rolagem horizontal em 320 e 375 px.
  Até a suíte usar dados no formato do export, ela não serve de evidência de Safari/WebKit.
- **Pendente**: corrigir os dados da suíte; decisões do dono listadas na entrada anterior; revisão dos Agentes 00 e 06
  antes de publicar.

## Homologação da evolução visual (PR #22): decisões do dono e suíte WebKit no contrato (2026-12-02)

- **Decisões do dono** (registradas em `docs/brand/BRAND_DECISIONS.md`): publicar hoje, com cuidado, só depois do
  fim dos jogos do dia e com o CI verde; D-056 (rodapé editorial, atribuições recolhidas em "Fontes dos dados,
  licenças e escudos"); D-057 (Modo TV e chips no diálogo de cenários); D-058 (gráfico da `/conhecer/` usa o valor da
  edição na rodada da edição); D-059 (mockup B da `/conhecer/` escolhido, implementação pendente das capturas).
  Migração 0010 (histórico do Ao vivo) confirmada pelo dono como aplicada no Supabase.
- **O que mudou**:
  - `apps/web/assets/visual-landing.js` (`fa7410c`): `withEditionValues` troca, só na rodada com a data da edição, os
    valores de título, G4 e rebaixamento pelos da edição.
  - `tests/browser/homologation_suite.py` (`5c9a2bc`): sai a API falsa escrita à mão; a suíte gera os dados com
    `build_snapshot`, `build_round_review` e `export_static_api` sobre a história sintética de `tests/fixtures`
    (400 e 120 simulações, cerca de 15 s) e passa a reprovar "undefined" e "NaN" no texto da página. O job
    `homologation` instala o pacote (`pip install -e .`) e roda a suíte como módulo; espelhado em `infrastructure/`.
- **Evidência local**: `/conhecer/` em 320/390/1280 px, escuro e claro, nas três disputas: destaque e último ponto do
  gráfico iguais (69,6%, >99,9%, 0,0% no clube sintético), sem rolagem horizontal nem erro; `node --test` 152/152;
  `ruff` e `pytest -q` 1163 passados; site montado pela suíte percorrido em Chromium (11 rotas, 320 a 1920 px,
  88 verificações, 0 falhas). WebKit não roda neste ambiente: a evidência de Safari é o job `homologation` do CI.
- **CI em `5c9a2bc`**: `quality`, `visual-lab` e `homologation` verdes. A suíte de homologação passou em 198/198
  rotas do app (Chromium e WebKit, 320 a 1920 px, escuro e claro) e 36/36 no laboratório, com 0 falhas.
- **Pendente**: revisão dos Agentes 00 e 06; publicação depois dos jogos do dia (a `publish-site` roda sozinha às
  04:47 e 09:17 UTC a partir da `main`, então o merge só entra depois do fim da rodada); implementação do mockup B
  quando o dono mandar as capturas.

## Publicação do PR #22 (2026-12-02, antes da rodada final)

- **Decisão do dono**: publicar antes da rodada final (jogos simultâneos às 21h30 de Brasília), com o histórico
  intrarrodada ligado e rollback se preciso.
- **O que mudou antes do merge**: `scripts/update_live_scores.py` (`aa8809e`) — qualquer exceção ao montar ou gravar o
  histórico vira aviso no log e a gravação em `live_round_scores` continua; teste novo falha sem a proteção e passa
  com ela (`tests/unit/test_live_round_history.py`, 14/14; com `test_update_live_scores.py`, 71/71).
- **Evidência**: CI verde em `aa8809e` (`quality`, `visual-lab`, `homologation` com Chromium e WebKit); merge
  `a81994f` na `main`; `quality` verde na `main`; `publish-site` (run 46996342722) com build e deploy em sucesso,
  23:37–23:54 UTC, pytest do runner 1181 passados.
- **Limitações**: o site novo só foi conferido aqui com dados sintéticos no formato real; github.io não abre neste
  ambiente, e a conferência com dados reais ficou com o dono. O monitor da rodada final é o primeiro uso real do
  histórico intrarrodada.
- **Rollback**: `git revert -m 1 a81994f` na `main` e novo `publish-site` (cerca de 25 min).
- **Pendente**: revisão dos Agentes 00 e 06 (AGENTS.md exige antes de deploy público; ficou para depois, por
  decisão do dono de publicar hoje); conferir no log do `watch-live-scores` da rodada final se houve
  "aviso (histórico)"; mockup B da `/conhecer/`.
## Primeiro jogo real com placar ao vivo gravado: Espanyol x Getafe, LaLiga (2026-11-30)

- **Execução**: `watch-live-scores` 46497904077 (PD, `auto=false`, 150 min, 30 s), disparada às 16h41 de Brasília;
  terminou com sucesso às 19h11.
- **Evidência (log)**: 87 gravações em `live_round_scores` com `competition=la-liga`, nenhum erro do Supabase.
  Primeira leitura às 17h06 (fonte só mostrou o jogo ~6 min depois do pontapé das 17h); 0-0 do 7' ao 48';
  intervalo gravado às 17h55; 2º tempo de 46' a 95'; `finished` 0-0 às 19h02. Nenhum recuo de placar para o filtro
  segurar (o jogo terminou 0-0). A fonte sumiu com o jogo em 17 consultas espalhadas (ex.: 17h11, 17h53, 18h32,
  18h56); como o monitor não grava nada nessas leituras, a página não piscou. Maior intervalo sem gravação: 10 min
  (95' até o fim), abaixo dos 40 min do "sem atualização".
- **Pendente**: confirmar com print do dono que a aba `la-liga/#/ao-vivo` mostrou o jogo (o teste só fecha com banco
  e página). Avisos "fora do forecast" de 4 jogos já encerrados de 29/11 são esperados (a janela da fonte pega
  ontem e amanhã) e não afetam nada.

## Segundo jogo real: Coventry x Ipswich, Premier League (2026-12-01)

- **Execução**: `watch-live-scores` 46729110959 (PL, `auto=false`, 150 min, 30 s), 16h41–19h11 de Brasília, sucesso.
- **Evidência (log)**: 85 gravações com `competition=premier-league`, nenhum erro. Primeira leitura às 17h05 (6' estimado;
  mesmo atraso de ~5–6 min da LaLiga). 0-0 até 17h47; 1-0 às 17h49 (acréscimos do 1º tempo); 2º tempo a partir de
  18h06; 2-0 às 18h55 (já no limite de 95' da estimativa); `finished` 2-0 às 19h02. Nenhuma resposta antiga segurada
  (a fonte não voltou placar desta vez). O intervalo não chegou como `PAUSED`: entre 17h49 e 18h06 a fonte não trouxe
  o jogo, e a página ficou com 48' (o relógio para no limite do 1º tempo). Não conferido: minuto real dos gols.
- **Comparação com a LaLiga (30/11)**: mesmo atraso inicial, mesma oscilação (o jogo some da fonte em várias leituras),
  gravação e encerramento corretos nos dois.
- **Pendente**: print da aba Ao vivo durante um jogo (nenhum recebido até agora).

## Ao vivo das ligas: confirmado na página e ajustes (2026-12-02)

- **Confirmação**: print do dono com Real Sociedad x Real Madrid (R23, adiado) em `la-liga/#/ao-vivo`: placar 0 x 0,
  54', probabilidade de agora; fecha o teste de ponta a ponta (fonte → monitor → Supabase → página).
- **O que mudou** (`apps/web/assets/league-live.js`, `apps/web-ligas/app.js`): jogos da aba em ordem (ao vivo,
  sem atualização, próximos por horário, encerrados); `data-live-count` no `<html>` acende a pílula "Ao vivo" do menu
  em qualquer aba do site da liga (mesmo mecanismo da Série A, D-055), com consulta a cada minuto só enquanto algum
  jogo pode estar rolando (15 min antes até 3 h depois do início).
- **Evidência**: teste novo no Node (ao vivo primeiro, encerrado por último); `pytest -q` 1163 passaram, 1 falhou
  (`test_match_priors`, igual na `main` neste ambiente); navegador 375 e 1280 px: pílula na página inicial e ordem certa.

## Ao vivo: ESPN como fonte principal (2026-12-02, decisão do dono)

- **Medição (rodada 38, Série A)**: workflow temporário leu o scoreboard público da ESPN a cada 20 s e o Supabase a
  cada 30 s. Gols na ESPN x gravação da football-data: Bahia 1-1 22h09 x 22h29 (~20 min), Athletico 1-1 22h11 x 22h29
  (~18 min), Vasco 2-0 22h18 x 22h29 (~11 min); a football-data gravou os 10 jogos em blocos (22h17:19 e 22h29:37) e
  não marcou o intervalo (ESPN: 10 jogos em HT às 22h27; Supabase: "ao vivo 48'").
- **Decisão do dono**: "vamos alterar para ESPN". Registrada em `docs/data-sources/catalog.md` (uso só no ao vivo
  provisório; licença proprietária e risco de bloqueio assumidos).
- **O que mudou** (`scripts/update_live_scores.py`): `LIVE_SOURCE` padrão `espn` (BSA, PL, PD); a football-data
  entra só quando a consulta à ESPN falha; `LIVE_SOURCE=football-data` volta ao modo anterior. Intervalo vem do
  `STATUS_HALFTIME` e o minuto do relógio da ESPN.
- **Evidência**: 3 testes novos (ESPN padrão, intervalo, reserva da football-data); nomes da ESPN dos 20 clubes da
  Série A 2026 resolvem para os `club_id`.

## Rodada 38 da Série A com a ESPN como fonte (2026-12-02)

- **Execução**: `watch-live-scores` 47014356481 (BSA, ESPN principal), 22h46–23h46 de Brasília, sucesso. Disparada à
  mão depois do merge do PR #21, parando o monitor da football-data (47001689172) e o disparo na fila.
- **Evidência (log)**: 325 gravações; nenhuma consulta em que a ESPN falhou (a football-data não precisou entrar);
  nenhuma leitura sem jogo (com a football-data foram dezenas por jogo). Gols gravados no minuto seguinte ao da ESPN,
  ex.: Cruzeiro 1-1 (22h57), 2-1 (23h06), 2-2 (23h13), 3-2 (23h29); Bahia 2-2 às 23h26 voltou a 2-1 às 23h28
  (a ESPN corrigiu; o filtro aceitou o recuo depois de 3 leituras iguais). Os 10 jogos encerrados entre 23h25 e 23h35.
- **Pendente**: o minuto ficou preso em 59–60' de 22h46 a ~22h56 porque o filtro nunca deixa o minuto voltar e a
  estimativa antiga da football-data estava à frente do relógio real; na troca de fonte o minuto deve poder descer.
- **Ajuste (2026-12-03)**: `LiveScore.source` (fora do banco) marca de onde veio a leitura; o `ScoreStabilizer` só
  segura o maior minuto quando a fonte é a mesma. Na troca de fonte (ou depois de reiniciar a partir da tabela) o minuto
  pode descer para o relógio real. 2 testes novos.
- **Avaliação (2026-12-03)**: ESPN como fonte fixa funciona bem (rodada 38 sem falhas), mas é endpoint não documentado,
  sem contrato nem garantia, com licença proprietária; mantida com reserva automática. Ordem proposta: ESPN →
  football-data.org (reserva; plano pago com placar sem atraso a confirmar) → API-Football como terceira (plano grátis
  com 100 chamadas/dia não sustenta consulta a cada 30 s; plano pago necessário para uso contínuo). Preços e termos
  vieram de fontes secundárias e precisam ser conferidos nas páginas oficiais antes de contratar.

## Fase 0 da entressafra: registro prospectivo, plataforma multiesporte e levantamento de fontes (2026-12-04)

- **Decisões do dono (chat, 2026-12-04)**: registro das previsões publicadas em repositório privado no GitHub;
  custo zero até gerar renda; Supabase segue no plano gratuito; congelamento do modelo delegado ao 00 com
  justificativa (adotado: congelado na temporada + modelo sombra); ordem Seleções (com cartão vermelho e minutos
  no ao vivo, odds e sinais contextuais) → NBA → Estaduais (estados com clubes na A ou na B) → CBLOL → F1;
  restrições de licença e de marca não mudam a prioridade; nota por atleta e escalação primeiro em NBA, CBLOL e
  F1; buscar cartões e xG gratuitos; odds entram como sinal.
- **O que mudou (só documentação, nenhum código)**:
  - `docs/decisions/ADR-0018-registro-prospectivo-e-modelo-sombra.md` (aceito pelo dono);
  - `docs/decisions/ADR-0019-plataforma-multiesporte.md` (proposto; ordem e dados decididos pelo dono);
  - `docs/data-sources/levantamento-fase-0.md` (Agente 01) e aviso no topo do `catalog.md`;
  - `docs/methodology/sinais-contextuais.md` (Agente 02) e `docs/methodology/eliminatorias-2030.md` (Agente 03);
  - `docs/roadmap.md`: fases 11 e 12.
- **Evidência**: licenças lidas na fonte nesta sessão: Jolpica-F1 `TERMS.md` (CC BY-NC-SA 4.0, não comercial),
  OpenF1 `LICENSE` (CC BY-NC-SA 4.0), `martj42/international_results` `LICENSE` (CC0 1.0) e README do
  `nba_api` (dados sujeitos aos termos do NBA.com; `stats.nba.com` não responde a muitos IPs de nuvem). O resto
  é secundário (busca na web) e está marcado assim.
- **Limitações**: o proxy desta sessão recusou 15 hosts (lista no levantamento), entre eles os termos da Riot,
  do Oracle's Elixir, do NBA.com, da API-Football, do Football-Data.co.uk, da The Odds API, da FIFA e a ESPN.
  Nenhuma fonte foi adotada. As vagas da CONMEBOL e o formato das eliminatórias de 2030 não estão definidos em
  fonte oficial lida.
- **Próximos responsáveis**:
  - **00 e 06**: registrar em `validation.md`, antes de 2027, o critério da avaliação prospectiva e o da faixa
    de 90%; o 06 revisa os ADRs 0017 e 0018.
  - **01**: ler na fonte os termos bloqueados (liberar os hosts no ambiente ou conferir de outra máquina);
    conferir num runner do Actions se a ESPN traz expulsões e escalações; testar chaves grátis da
    API-Football e da balldontlie.
  - **03**: acompanhar o regulamento oficial das eliminatórias de 2030 e levantar os estaduais de 2027.
  - **04 e 07**: implementar o ADR-0018 quando o dono pedir.
  - **08**: nomes e avisos de F1 e CBLOL (marcas de terceiros; aviso de fã da Riot).

## Fase 0 fechada: segunda passada do levantamento e ponte com o MitaAI (2026-12-04)

- **Pedido do dono (chat, 2026-12-04)**: fechar o levantamento de fontes da fase 0 e trabalhar a proposta de base
  comum com o MitaAI (Parquet + manifesto, DuckDB, piloto da R38/2026). Avaliar a lista de fontes trazida por um
  auxiliar (Cartola, FBref, Sofascore, StatsBomb, ClubElo, odds da ESPN, API-Football).
- **O que mudou (só documentação, nenhum código)**:
  - `docs/data-sources/levantamento-fase-0.md`: marcado como fechado; termos lidos na fonte; ESPN testada;
    tabela das sugestões externas; pendências com responsável;
  - `docs/decisions/ADR-0020-ponte-de-dados-mitaai.md` (proposto) e `docs/data-sources/ponte-mitaai.md`
    (contrato v0);
  - `docs/methodology/sinais-contextuais.md`: árbitro, clima e agregados de elenco do MitaAI; fontes de odds;
  - `docs/data-sources/catalog.md` (aviso no topo) e `docs/roadmap.md` (fase 13).
- **Evidência**:
  - Termos lidos na fonte: Sports Reference (proíbe uso dos dados para apoiar modelos que prevejam ou pontuem;
    10 requisições/min no FBref), StatsBomb Open Data (proíbe explorar comercialmente os dados e análises
    derivadas; exige logo), The Odds API (permite guardar, exibir derivados e treinar modelos; proíbe revender
    dado bruto), Riot "Legal Jibber Jabber" (não comercial; proíbe projeto ligado a empresa), NBA.com seção
    "NBA Statistics" (só notícia ou uso privado não comercial), `caRtola` (MIT cobre o código, não os dados).
  - ESPN `summary` testada (jogo 401841341, R38/2026): escalação com posição, substituições com minuto, cartões,
    finalizações, desarmes e posse; odds DraftKings de abertura e fechamento só na temporada corrente;
    escalações e números por time também em jogos de 2022 a 2025.
  - 3.799 jogos do treino de 2026 = temporadas 2016–2025 (janela de 10; 2016 com 379), coerente com o código.
- **Limitações**: hosts bloqueados pelo proxy nesta sessão: Cartola, CBF, ClubElo, Kaggle, Wayback Machine,
  Open-Meteo, football-data.org e os termos da ESPN/Disney. FBref, Sofascore, API-Football e Oracle's Elixir
  recusam datacenter (403 do próprio site). A auditoria da v1.2 do MitaAI está na máquina do dono e não foi lida;
  os números dela entram no ADR-0020 como declaração do dono.
- **Decisões pendentes do dono**: onde ficam os pacotes da ponte; aceite do nível `presumed` separado do gate
  estrito; copiar a auditoria da v1.2 para `docs/project/`; ler (de outra máquina) os termos da ESPN.
- **Próximos responsáveis**:
  - **00**: aceite do ADR-0020; emenda ao ADR-0019 (empresa quebra a licença da Riot).
  - **01**: termos da ESPN e da API-Football; amostra de `officials` da ESPN; arquivar odds da ESPN desde já
    em pesquisa local.
  - **01 e 02**: estender o `export-match-priors` com instantes, evidência, `fit_id` e elegibilidade.
  - **04**: layout e manifesto dos pacotes junto com o ADR-0018.
  - **06**: revisar ADR-0020 e auditar o piloto da R38/2026.

### Exceção à regra "PR sempre": branch `plan/fase-0-entressafra` (2026-12-04)

- **Decisão do dono (chat, 2026-12-04)**: sem PR por enquanto. A branch abriga um trabalho extenso que não deve
  afetar a `main`; os commits seguem por push direto nela até o dono pedir o PR.
- **Commits cobertos até agora**: `31fca65`, `6796e46`, `1e85877`, `aa088ab`, `9af7b81` e o commit deste registro.

## Revisão da fase 0 pelas regras novas do AGENTS.md (2026-12-04)

- **Pedido do dono**: refazer o pedido inicial (levantamento da fase 0 e proposta de ponte com o MitaAI) e
  reavaliar a entrega pelas regras novas de escopo e evidência.
- **O que mudou**:
  - `docs/data-sources/levantamento-fase-0.md`: termos com URL, data e trecho no original; `[não lido]` no lugar
    de paráfrases de fonte secundária (Open-Meteo, Oracle's Elixir, Sofascore, API-Football, balldontlie); o
    documento deixa de adotar ou descartar fontes. Só FBref (uso em modelos) e o item (vii) do NBA.com
    (base publicada) ficam eliminados por escrito. Sete perguntas numeradas ao dono e ao 00.
  - `docs/decisions/ADR-0020-ponte-de-dados-mitaai.md`: números da auditoria v1.2 marcados `declarado` (dono);
    auditoria ausente do repositório registrada como bloqueio; 3.799 marcado como inferido; licença como
    perguntas 4 e 5.
  - Desfeitas as edições fora do pedido em `docs/methodology/sinais-contextuais.md` (02) e `docs/roadmap.md`
    (fase 13, 00).
- **Correções em relação à entrega anterior**: Sofascore tinha sido "descartado" sem termo lido; ClubElo, The Odds
  API e ESPN tinham recomendações de produto escritas como conclusão; os termos estavam parafraseados.
- **Propostas (não executadas)**:
  - 02: acrescentar ao `sinais-contextuais.md` árbitro (sem fonte confirmada), clima no apito (Open-Meteo,
    `[não lido]`) e agregados de elenco do MitaAI (ADR-0020, segunda entrega).
  - 00: fase 13 no roadmap para a ponte com o MitaAI, depois do aceite do ADR-0020.
- **Próximo responsável**: dono (perguntas 1–7 do levantamento e 1–5 do ADR-0020; termos de outra máquina).

## Onda 1 da ponte: contrato dos priors (#71) e arquivo pré-fechamento da ESPN (#96) (2026-12-05)

- **Pedido do dono**: auditar o manifesto e o schema do lado produtor contra os requisitos do MitaAI (#61) e
  corrigir lacunas; desenhar a captura pré-fechamento da ESPN. Notebook H001 obrigatório.
- **O que mudou**:
  - `src/brasileirao/exports/match_priors.py` (schema 1.3) e `tests/unit/test_match_priors.py` (commit `1673e5e`);
  - `notebooks/hipoteses/H001_contrato_priors_e_piloto_espn_prefechamento.ipynb` e `INDEX.md` (`3029f34`);
  - `docs/architecture/match-priors-export.md` e `docs/data-sources/espn-prefechamento.md` (`d5624d9`);
  - `VitorBSP/duckai-match-priors`, branch `claude/integridade-v1-2-1` (`57c7ba1`): originais restaurados em
    `archive/`, adendo de integridade v1.2.1 e README. Nenhum arquivo existente alterado; sem PR.
- **Evidência**: `pytest tests/unit/test_match_priors.py` 36 passaram; suíte completa 1.180 passaram, 6 pulados,
  1 desmarcado (`test_supabase_sync` falha sem a mudança, por falta de `httpx` no ambiente); ruff e mypy limpos.
  Notebook executado de ponta a ponta: C1–C5 passaram, veredito `PRECISA_REFINO`.
- **Achados**: o commit `5a9c60a` do `duckai-match-priors` regravou o parquet verificado da v1.1 (perdeu as quatro
  colunas de relógio) e o parquet e o manifesto da v1.0 (só ruído < 1e-11); 3 de 10 hashes declarados não batem.
  A R38/2026 publicada antes do jogo é igual à reconstrução até 3e-12 (1X2) e 1,4e-6 (SG).
- **Limitações**: entrega não regerada com o schema 1.3 (gold e silver fora deste ambiente); nenhuma captura ESPN
  `pre_close` real (temporada encerrada); termos da ESPN `[não lido]`.
- **Próximos responsáveis**: dono (regerar a entrega 1.3 na própria máquina; decidir se a branch de integridade entra
  na `main` do `duckai-match-priors`); 07 (agendar C1–C4 para a R1/2027 depois do aceite do 00 e do 06); 06
  (revisar H001 e o schema 1.3).

### Correção: `as_of_round < round` em toda linha (2026-12-05, exigência do MitaAI no #61)

- **O que mudou**: `src/brasileirao/exports/match_priors.py`. O corte da rodada R (`round_view`) passa a ignorar
  partidas da mesma temporada com rodada ≥ R, mesmo antecipadas para antes do corte. `_as_of_round` também filtra
  `round < R`. `validate_match_priors` recusa qualquer linha com `as_of_round >= round`. Três testes novos em
  `tests/unit/test_match_priors.py`; `docs/architecture/match-priors-export.md` atualizado.
- **Evidência**:
  - O parquet v1.0 do `duckai-match-priors` (arquivo da raiz e `archive/a6c0a03/`) tem 30 linhas com
    `as_of_round >= round`, 10 em cada uma das R34, R35 e R36/2025. O 2026 verificado e o de quarentena têm 0.
  - Os três testes novos falham no código anterior e passam no novo.
  - `pytest tests/unit/test_match_priors.py`: 39 passaram. suíte sem `test_supabase_sync.py` (falta `httpx`): 1.168 passaram, 6 pulados. ruff e `ruff format` limpos. mypy limpo no módulo; no
    arquivo de teste restam 2 erros que já existiam (linhas 98 e 461).
- **Limitação**: a correção não foi aplicada aos dados reais aqui (gold fora deste ambiente). Ela muda as previsões
  das rodadas que tinham jogo antecipado de rodada futura antes do corte; as demais não mudam.
- **Próximo responsável**: o dono regera o bundle 1.3 na própria máquina e confere 0 violações; depois, o 06 revisa.
## Virada 2027 e insumo SHOT/SOG da ESPN (cards #40 e #93, 2026-12-06)

Branch `feat/virada-2027-e-shot-sog`, a partir de `origin/main`. `match_priors.py` e o frontend não foram tocados.

- **O que mudou**
  - **R11, proteção de entressafra.** Novo `.github/workflows/entressafra-keepalive.yml`, espelhado em
    `infrastructure/github-workflows/`, e o script `infrastructure/scripts/offseason_keepalive.py`.
    - O workflow não usa segredo, não tem `contents: write` e nunca religa workflow desligado à mão. Vem em `dry-run`
      por padrão.
    - Testes em `tests/unit/test_workflows.py` e `tests/unit/test_offseason_keepalive.py`.
    - Adendo de 2026-12-06 no ADR-0007, linha R11 em `risks.md` e runbook em `deploy.md`.
  - **Virada 2027.** Esqueleto `serie_a_2027.toml`: todo valor que depende da CBF está como `PENDENTE_CBF`.
    - `load_season_rules` passa a recusar temporada pendente (`SeasonRulesPendingError`).
    - O validador `season_transition.py` calcula rebaixados e promovidos pelas regras de 2026 e confere a lista
      seguinte.
    - Testes em `tests/unit/test_season_transition.py`. Checklist em `docs/project/virada-2027.md`.
  - **#93, insumo de dados.** Coletor de pesquisa `src/brasileirao/data_pipeline/espn_shots.py`, testes em
    `tests/unit/test_espn_shots.py`, contrato em `docs/data-sources/espn-finalizacoes.md`.
    - Notebook `notebooks/hipoteses/H004_cobertura_shot_sog_espn.ipynb` e `INDEX.md`.
    - O bruto (1.993 respostas, todas HTTP 200) fica em `data/raw/espn_shots/`, fora do Git.
- **Evidência**
  - Suíte completa: 1.225 passaram, 6 pulados, 1 falha que já existia (`test_supabase_sync`, falta `httpx`).
  - `ruff check .` limpo; `mypy src` limpo (99 arquivos).
  - H004 executado de ponta a ponta.
- **Resultado do H004: `REJEITADA`**, pela regra fixada antes. A leitura por time cobre 88,95% dos jogos de 2025.
  - A ESPN grava 0 quando falta o boxscore: 84 times-jogo em 2025. O coletor anula esse zero.
  - A soma por atleta cobre 100%, mas é achado não pré-registrado.
- **Hosts recusados nesta sessão** (DNS, 2026-12-06, sem nova tentativa): `docs.github.com` e `supabase.com`.
  - Os prazos de 60 dias (GitHub) e de uma semana (Supabase) continuam "a verificar".
  - Também não foi verificado se o `enable` renova o prazo do GitHub nem se a leitura com a chave `anon` conta como
    uso do Supabase.
- **Limitações**
  - Os termos da ESPN continuam `[não lido]`.
  - A lista de clubes de 2027 e as classificações finais de 2026 não estão neste ambiente; V1 a V3 do checklist
    seguem pendentes.
- **Próximos responsáveis**
  - Dono: criar `SUPABASE_ANON_KEY`, conferir uma execução do keepalive em `dry-run` e ligar `on`; ler o regulamento
    da CBF de 2027 quando sair.
  - 01: aliases "América Mineiro" → `america-mg` e "Atlético Goianiense" → `atletico-go`.
  - 02 e 06: decidir sobre a hipótese H005 (soma por atleta, com auditoria contra súmulas) antes do backtest do #93.
  - 06: revisar o PR.

## H004b: SHOT/SOG pela soma de atletas (card #93, 2026-12-06)

Branch `feat/h004b-shot-sog-atletas`, empilhada sobre `feat/virada-2027-e-shot-sog`, porque o PR #29 ainda não entrou na `main` e é ele que traz o coletor.

- **O que mudou**
  - `src/brasileirao/data_pipeline/espn_shots.py`:
    - `ESPN_ALIASES` com "América Mineiro" → `america-mg` e "Atlético Goianiense" → `atletico-go`. O alias só vale se o clube estiver no cadastro.
    - Novos campos `score`, `athlete_goals` e `athlete_own_goals`, todos nulos quando ausentes.
  - `tests/unit/test_espn_shots.py`: 24 testes.
  - `notebooks/hipoteses/H004b_shot_sog_soma_atletas.ipynb` e `INDEX.md`.
- **Evidência**
  - H004b executado sobre o mesmo bruto do H004, sem requisição nova.
  - Veredito `PRECISA_REFINO`: C1, C3, C4 e C5 passam; C2 falha.
  - O `summary` escreve "Athletico Paranaense" em 2022–2024 e 2026, e o scoreboard escreve "Athletico-PR".
- **Limitações**
  - Os termos da ESPN continuam `[não lido]`; o insumo é só de pesquisa local.
  - Não houve comparação com a súmula (card #141).
- **Próximo responsável**
  - Dono: decidir entre alias novo e `club_id` pelo lado do `match_key`.
  - 06: revisar o PR.

## Alias "Athletico Paranaense" e coletor pré-fechamento da ESPN (cards #93 e #96, 2026-12-06)

Branch `feat/coletor-espn-prefechamento-e-alias`, empilhada sobre `feat/h004b-shot-sog-atletas` (PR #31), porque nem o
PR #29 nem o #31 entraram na `main` e é deles que vem `espn_shots.py`.

- **O que mudou**
  - `src/brasileirao/data_pipeline/espn_shots.py`: alias "Athletico Paranaense" → `athletico-pr` (#93).
  - `src/brasileirao/data_pipeline/espn_prefechamento.py` (#96): `CalendarMatch`, `CaptureSession`, `capture_round` e
    `write_capture`. Gera `espn_capture_log`, `espn_odds_snapshots` e `espn_lineup_snapshots` conforme o contrato v0.
    - O vínculo é pelo `match_key` e nunca pelo `event_id`.
    - `availability_status` vale `pre_close` só quando `captured_at_utc < kickoff_utc` e `timeValid = true`.
    - `final_close` só em `C4` com jogo encerrado.
    - Odds ausentes ficam nulas.
    - Casos `postponed`, `missing_from_source` e `unmapped_team` tratados.
    - O pacote é imutável e vai para `data/raw/espn_prefechamento/` (fora do Git).
  - Testes:
    - `tests/unit/test_espn_shots.py`: 27 testes.
    - `tests/unit/test_espn_prefechamento.py`: 42 testes sintéticos.
  - Nenhum workflow criado ou agendado.
- **Evidência**
  - `ruff check` e `ruff format --check` limpos no escopo do CI; `mypy` sem erros em 101 arquivos.
  - `pytest`: 1265 passaram e 6 foram pulados. Ficaram de fora `test_supabase_sync.py` e um teste de `test_cli.py`,
    porque falta `httpx` neste ambiente (falha anterior a esta branch).
  - Os 31 nomes de clube da ESPN de 2022–2026 (scoreboard e `summary`) resolvem pelo cadastro; antes havia 1 sem
    mapeamento.
  - Smoke local na R38/2026, captura `C4`: 12 requisições, todas com HTTP 200.
    - 10/10 jogos `listed`, `post_kickoff` e `final_close`.
    - Odds e escalação presentes; 220 titulares, ou seja, 22 × 10.
    - O bruto ficou fora do repositório.
- **Premissas e limitações**
  - Os termos da ESPN continuam `[não lido]`; o uso é só pesquisa local.
  - O calendário do smoke veio da própria ESPN (`events.csv` do #93), não do calendário oficial do AInda dá?.
  - Nenhuma captura real antes do jogo foi feita com este módulo; o teste de Fulham × Everton usou o script do
    scratchpad.
- **Próximo responsável**
  - Dono: ler os termos da ESPN.
  - 07: workflow agendado, só depois do aceite do 00 e do 06.
  - 06: revisar o PR.
## Calibração e desempenho do modelo, página pública (card #82, 2026-12-06)

- **O que mudou**: rota `#/desempenho` (`apps/web/assets/track-record.js`, novo), com link em "Como calculamos"
  (seção Validação) e no rodapé (Transparência → "Desempenho do modelo"). A página lê `data/api/models/metrics.json`
  já publicado, sem recalcular métrica:
  - log loss e Brier fora da amostra (walk-forward, teste 2019–2025) do modelo escolhido contra a taxa-base, com
    explicação curta e a referência matemática de "1/3 para cada desfecho";
  - tabela temporada a temporada;
  - diagrama de calibração por desfecho (mandante, empate e visitante, com marcadores de forma diferente e faixas com
    menos de 30 jogos vazadas), frase "quando o modelo deu entre 40% e 50%…" escrita a partir da faixa com mais jogos,
    erro médio de calibração em p.p. e tabelas por faixa;
  - projeção da temporada (erro de pontos e cobertura da faixa de 90% a partir das rodadas 10, 19 e 28, no modo de
    simulação usado no site), com a leitura da cobertura tirada dos próprios números;
  - acerto rodada a rodada de 2027 lido de `data/api/models/track-record.json` quando existir; sem arquivo, estado vazio
    explícito, nunca zero. Contrato em `docs/methodology/track-record.md`.
  Também `app.js` (rota e busca do track record só nessa página), `styles.css` (tokens) e `index.html`. Sem mudança em
  `/conhecer/`, `match_priors.py`, contratos JSON, modelo ou simulação.
- **Evidência**: `node --test tests/js/*.test.js` 181/181 (29 novos em `tests/js/track-record.test.js`);
  `pytest` 1170 passed. Chromium com o `metrics.json` publicado: `#/desempenho`, `#/metodologia` e `#/` em 320/390/1280 px,
  claro e escuro, 0 overflow, 0 erro de JavaScript, nenhuma "chance", atribuições do rodapé presentes; mais o estado com
  2 rodadas de 2027 sintéticas (injetadas no teste, não publicadas). A primeira rodada achou um erro real (coordenadas do
  triângulo como texto no SVG), corrigido e coberto por teste.
- **Premissas e limitações**: o arquivo de 2027 ainda não é gerado (fica para 02/04/06, conforme o contrato); enquanto
  não existir, a página pede `track-record` e recebe 404, como já acontece com `insights`. A comparação é só com a
  taxa-base e a referência uniforme; o mercado de apostas não entra.
- **Próximo responsável**: 06 (revisão do texto estatístico), 08 (revisão editorial), 00 (decisão de merge); 02/04 para
  o produtor do `track-record.json` antes da rodada 1 de 2027.
## Card "Resumo da rodada" 4:5 e 9:16 no navegador (card #85, 2026-12-06)

- **O que mudou**: `apps/web/assets/round-summary-card.js` (novo) gera um PNG de 1080 x 1350 (4:5, WhatsApp e feed)
  e outro de 1080 x 1920 (9:16, Stories, conteúdo dentro de 220 px de margem em cima e embaixo) a partir de
  `rounds.json` (variações da rodada já filtradas pelo ruído em `summary.risers/fallers`, probabilidade atual e
  variação do clube) e de `predictions.json` (fontes, marcação `is_synthetic`). Não calcula probabilidade. O card mostra
  a assinatura oficial em contorno, a rodada e a data da edição, as maiores altas e quedas em `p.p.` (azul quando
  favorável, vermelho quando desfavorável, sempre com sinal), um destaque opcional do clube escolhido (pré-selecionado
  o "meu time"), a nota "Probabilidade não é certeza · 0% e 100% são estimativas", a legenda de `p.p.`, as fontes, o
  modelo e o endereço. Paleta de marca do `DESIGN.md` resolvida para raster; escudos só do manifesto, marcador neutro
  com a sigla quando faltar. Botão recolhido "Baixar resumo da rodada (4:5 / 9:16)" na aba Rodadas (visão geral, última
  rodada; detalhe `#/rodadas/N`, aquela rodada). `rounds.js` (+ slot), `app.js` (`snapshot` no contexto das Rodadas),
  `rounds.css` e `index.html`. Sem mudança em `/conhecer/`, `live-round.*`, contratos JSON, modelo ou simulação.
- **Evidência**: `node --test tests/js/*.test.js` 201/201 (47 novos em `tests/js/round-summary-card.test.js`:
  ordenação e limites das listas, piso de 0,05 p.p., nota, atribuição, nenhuma "chance", conteúdo acima do rodapé com
  listas cheias, margens, só a paleta oficial, marcador neutro, assinatura); `pytest` 1170 passed. Navegador (Chromium,
  dados publicados da rodada 38 e da rodada 10): 18 combinações de rota (`#/`, `#/rodadas`, `#/rodadas/10`) × 320/390/
  1280 px × claro/escuro com 0 overflow, 0 erro de console e atribuições do rodapé presentes; 8 downloads (2 rodadas ×
  com e sem clube × 2 formatos) com as dimensões certas e inspeção visual.
- **Premissas e limitações**: as variações vêm da revisão rodada a rodada (modelo atual, 20 mil simulações por visão),
  não das edições publicadas na época; o card diz o modelo e o número de simulações. Fonte Inter Tight carregada antes
  do desenho, com alternativa do sistema se falhar. Compartilhamento direto (Web Share) fica fora; só download.
- **Próximo responsável**: 06 (revisão e WebKit/Safari real), 08 (revisão editorial do card), 00 (decisão de merge).
## Onda de dezembro: trava Riot do LoL (card #8) e privacidade LGPD do Simulador (card #27, frontend) (2026-12-05)

- **Branch**: `feat/dezembro-lol-lgpd` a partir da `main` em `98238f0`; sem merge. Não toca `/conhecer/`,
  `live-round.*` nem `serie_a_2026.toml`.
- **Card #8**: ADR-0017. `/mundial-lol/` ganhou CSP restritiva; o gate do LoL reprova script de outro domínio e
  marcas de anúncio, rastreador ou afiliado em qualquer arquivo que a página carrega, inclusive os compartilhados;
  `MONETIZATION_ENABLED=true` no `publish-site` tira `/mundial-lol` e todos os links (6 removidos no artefato de
  teste, 0 referências restantes) e falha se sobrar algum. `.rivals` deixou de rolar 11 px em 320 px (já rolava no
  site no ar).
- **Card #27 (frontend)**: `#/privacidade` passou a listar o `sessionStorage` do Ao vivo
  (`ainda-da:live-history:…`), a dizer que o site não grava cookies, a citar o histórico de placares pedido ao
  Supabase e a ter a seção "Base legal (LGPD)" (legítimo interesse para os dados técnicos de acesso; consentimento
  para Participar, com revogação por "Apagar minha participação"). Links no rodapé dos 6 sites e no Simulador
  conferidos. Falta só o update dos externos da Copa do Brasil em `serie_a_2026.toml`, depois de 06/12 (chat de
  dados).
- **Evidência**: `node --test tests/js/*.test.js` 152/152; `pytest -q` 1178 passados; `ruff` e `mypy` limpos;
  `tests/unit/test_lol_noncommercial.py` 8/8; navegador (Chromium) em 320, 390 e 1280 px, claro e escuro: LoL
  (início e método) 12/12 e privacidade, início e Simulador 18/18, com 0 rolagem horizontal, 0 erro de console,
  0 "chance" no texto visível e as atribuições do rodapé presentes; página do LoL sem nenhum bloqueio da CSP.
- **Premissas e limitações**: a política da Riot não foi relida (host bloqueado neste ambiente); a base legal
  "legítimo interesse" para os dados técnicos é leitura técnica, não parecer jurídico; WebKit não rodou aqui.
- **Próximo responsável**: dono do produto (confirmar a leitura da política da Riot e a base legal); 00 e 06
  (revisão); 07 (CI no PR).
## Final da Copa do Brasil 2026 ao vivo: Palmeiras × Grêmio (2026-12-06)

- **O que mudou**: `apps/web/copa-do-brasil/` (nova página: `index.html`, `final.js` com a matemática, `page.js` com a
  interface, `final.css` só com tokens de `styles.css`); link discreto "Final da Copa do Brasil" na barra de
  competições da Home (`apps/web/index.html`); `tests/js/copa-final.test.js`. Sem mudança em `live-round.js` (só é
  carregado para reaproveitar `allocateSlots`), em `/conhecer/` nem no banco.
- **Modelo**: gols esperados em campo neutro (média das duas ordens de mando; Palmeiras 1,7283, Grêmio 0,8259); pré-jogo
  oficial 59,09/23,02/17,89% nos 90' e título 70,60/29,40%. Ao vivo: Poisson independente com λ × tempo restante/95;
  empate aos 90' → pênaltis 50/50. No minuto 0 o Poisson dá 70,58% (0,02 p.p. do oficial).
- **Fonte ao vivo**: ESPN `bra.copa_do_brazil/scoreboard?dates=20261206`, evento 401913106 ("Palmeiras at Grêmio",
  19:00 UTC, Arena BRB Mané Garrincha), lido no navegador a cada 30 s (CORS `*` conferido no Actions); lados pelo nome
  do clube (a ESPN lista o Grêmio como mandante); antes do início não mostra 0 × 0; falha mantém o último válido.
- **Evidência**: `node --test tests/js/*.test.js` 169 passaram (17 novos); Playwright 320, 390 e 1280 px, claro e
  escuro, estados a jogar / ao vivo / intervalo / encerrado nos pênaltis: sem rolagem horizontal, sem erro de console;
  `pytest -q` 1186 passaram, 1 falhou (`test_match_priors`, igual na `main` neste ambiente).
- **Limitações**: campeão da Libertadores 2026 ainda em aberto no `serie_a_2026.toml`, então o bloco de vagas usa os
  cenários do snapshot; a página não grava nada no Supabase (sem histórico central do jogo).
- **Ajuste (2026-12-06)**: removido o controle manual de placar e minuto, a pedido do dono.

## Páginas estáticas indexáveis por disputa e rodada (card #132, 2026-12-06)

- **O que mudou:**
  - `src/brasileirao/web_seo.py` (novo) e o comando `seo-pages` em `cli.py`. O `export-web` não mudou.
  - `apps/web/assets/seo.css` (novo).
  - `tests/unit/test_web_seo.py` (novo).
  - `docs/architecture/seo-pages.md` (novo).
  - O gerador cria `/disputas/{titulo,libertadores,rebaixamento}/`, `/rodada-atual/` e `sitemap.xml` a partir do `predictions.json` publicado.
  - Contratos, modelo, simulação, `/conhecer/`, `embed/`, `track-record.js`, `live-round.js` e `publish-site.yml` não foram tocados.
- **Evidência:**
  - `pytest`: 1192 passaram e 6 foram pulados, incluindo 22 testes novos. Um deles compara o `pct` do `app.js`, executado com Node, com o do gerador.
  - `node --test`: 169 passaram.
  - `ruff check`, `ruff format --check` e `mypy` sem erros.
  - Playwright com o `predictions.json` publicado: 4 páginas mais a home do app, em 320, 390 e 1280 px, nos temas claro e escuro. São 30 combinações, todas com 0 overflow, 0 erros de console e nenhum "chance". A nota, as atribuições, o canonical, o Open Graph e o link para o app estão presentes em todas.
- **Premissas:**
  - A "rodada atual" é a menor rodada com jogo não encerrado.
  - Com a temporada encerrada, a página mostra os placares da rodada 38.
- **Limitações:**
  - A integração ao `publish-site.yml` não foi ligada. O passo proposto está documentado.
  - Sem `robots.txt`, porque o projeto não controla a raiz do domínio. O sitemap vai ao Search Console à mão.
- **Próximo responsável:**
  - 00: aprovar e ligar o passo no `publish-site.yml`.
  - 06: revisar antes do deploy.
  - 08: revisar os textos das páginas.
## Externos de 2026 e pacote editorial/B2B (cards #27 e #86, 2026-12-06)

Branch `feat/externos-2026-e-pacote-b2b`, a partir da `main`.

- **#27, externos de 2026: pendente, `serie_a_2026.toml` não foi alterado.**
  - Os hosts oficiais foram recusados nesta sessão, com uma tentativa cada, às 20:41Z de 2026-12-06:
    - `agenciabrasil.ebc.com.br` e `www.cbf.com.br`: proxy com HTTP 403;
    - `www.conmebol.com`: proxy com HTTP 403;
    - pelo leitor web, os três falharam por DNS (`ENOTFOUND`).
  - Falta confirmar:
    - o campeão da Libertadores (final de 28/11/2026, Palmeiras × Estudiantes). Na `main`, `libertadores_champion`
      ainda está vazio;
    - campeão e vice da Copa do Brasil (final de 06/12/2026, Palmeiras × Grêmio).
  - Nenhum resultado foi inferido de fonte não oficial.
- **#86, pacote editorial/B2B**
  - O que mudou:
    - `src/brasileirao/exports/editorial_package.py`: gerador, validador por lista branca e gravador imutável;
    - `tests/unit/test_editorial_package.py`: 20 testes com snapshot sintético;
    - `docs/architecture/editorial-data-package.md`: especificação técnica e de licença.
  - Evidência: `ruff check` e `ruff format --check` passaram no escopo do CI, `mypy` passou, e o `pytest` completo
    está no PR.
  - Limitações: nenhum snapshot real neste ambiente, então não houve pacote real gerado. A licença das duas camadas
    está como `pending_owner_decision`. Nada foi publicado e nenhum workflow foi criado.
- **Próximos responsáveis**
  - Dono: liberar um host oficial ou informar o resultado com URL oficial (#27); decidir as licenças (#86).
  - 03: atualizar o `[external]` e rodar `test_qualification.py` e `test_scenarios.py` quando houver fonte.
  - 00 e 06: revisar o desenho do #86.
  - 07: estender o G5 só depois do aceite.
## Widget embarcável `/embed/` para parceiros B2B (card #13, 2026-12-06)

- **O que mudou**: `apps/web/embed/` (novo: `index.html`, `embed.js`, `embed.css`) e `docs/architecture/embed.md`.
  - O widget lê só os arquivos já publicados: `predictions.json` da Série A, `forecast.json` da Série B e os manifestos
    de escudos.
  - Parâmetros: `comp` (`serie-a`/`serie-b`), `clube`, `tema`, `compact`. Mostra o cartão do clube, a tabela com
    posição, pontos e Título/G4 (ou Acesso)/Rebaixamento, ou as maiores probabilidades de título e queda.
  - Assinatura com link de volta, nota "Probabilidade não é certeza", créditos das fontes e marcador neutro sem escudo.
  - CSP `default-src 'self'` sem estilo inline. Sem cookie nem armazenamento; altura enviada ao site parceiro por
    `postMessage`.
  - Sem mudança em `/conhecer/`, `live-round.js`, contratos JSON, modelo ou simulação.
- **Evidência**: `node --test tests/js/*.test.js` 200/200 (31 novos em `tests/js/embed.test.js`); `pytest` 1170 passed.
  Chromium com os arquivos publicados: 56 combinações (300/320/390/720 px × claro/escuro × 7 variantes de parâmetros),
  com 0 overflow, 0 erro de console, 0 requisição fora da própria origem, 0 número cortado, nenhuma "chance" e a nota
  presente. Página de parceiro em outra origem com o `<iframe>` recebe a altura (1037 px).
- **Premissas e limitações**: só Série A e Série B; faixas continentais e LoL fora. Dados mudam no ritmo do
  `publish-site`. GitHub Pages não restringe quem embute (sem `frame-ancestors`). Licenças das fontes para uso comercial
  ainda precisam de revisão antes de um acordo pago.
- **Próximo responsável**: 06 (revisão), 08 (marca e textos), 00 (decisão de merge e conversa com a FUTEZ).

## /conhecer/ no Mockup B, "Impacto por jogo da rodada" (decisão do dono, 2026-12-07)

- **O que mudou:**
  - `apps/web/conhecer/index.html`, `apps/web/assets/visual-landing.css` e `apps/web/assets/visual-landing.js` foram reescritos.
  - `tests/js/conhecer.test.js` é novo.
  - Saiu o padrão antigo: manchete gigante, rótulos numerados em caixa alta, gráfico decorativo, laboratório de efeitos e "amostra fictícia".
  - **Topo:** assinatura SVG oficial (compacta reversa no escuro, compacta no claro), botão "Ver probabilidades" e o seletor de tema do `theme.js`.
  - **Card "Ainda dá para o seu time?":**
    - Destaque com 1 número da edição publicada (`predictions.json`).
    - Com a temporada em andamento: probabilidade da disputa mais aberta do clube (mesma regra do app) e os 2 jogos da rodada com maior amplitude, com os 3 desfechos em p.p.
    - O cálculo condicional roda no navegador com o motor da Home e do Ao vivo (`LiveRound.simulate`, ADR-0016). O motor é carregado só quando há jogos; `live-round.js` não foi alterado.
    - Na entressafra: campeão e pontos, G4 e rebaixados, só com os clubes que a edição final registra com probabilidade 1.
  - **Faixa de competições:** Série A, Série B, Premier League, LaLiga e Champions, com os CTAs "Abrir Ao vivo" e "Tabela completa".
  - **Rodapé:** atribuições completas e a nota "Probabilidade não é certeza · 0% e 100% são estimativas".
  - `embed/`, `live-round.js` e `previews/visual-evolution/` (o laboratório que o visual-lab testa) não foram tocados.
- **Evidência:**
  - `node --test tests/js/*.test.js`: 231 passaram, sendo 31 novos.
  - `pytest`: 1195 passaram e 6 foram pulados.
  - Playwright em 320, 390 e 1280 px, temas claro e escuro, em 3 estados, totalizando 18 combinações. Todas tiveram 0 overflow, 0 erro de JS e nenhum "chance", "Carregando", "undefined" ou "NaN", com botões de pelo menos 44 px.
    - Edição real publicada (temporada encerrada).
    - Export sintético da suíte de homologação com rodada em aberto, só no staging local: o cálculo terminou em cerca de 1,2 s.
    - Falha do `predictions.json` com 404 simulado: a mensagem honesta aparece em menos de 0,1 s. O único erro de console é o próprio 404 provocado.
- **Premissas:**
  - O clube padrão é o salvo como "meu time" no app; sem ele, é o líder.
  - A disputa mostrada é a mais aberta para o clube.
  - O `noindex` da página foi mantido.
- **Limitações:**
  - O impacto por jogo usa 20 mil simulações no navegador, então diferenças de até cerca de 1 p.p. são ruído (está dito na página).
  - A temporada está fixa em 2026, como no app.
- **Próximo responsável:**
  - 06: revisar.
  - 08: revisar os textos.
  - 00: decidir o merge.

## Integração da `plan/fase-0-entressafra` na `main` (2026-12-07)

A branch foi atualizada com `origin/main` por merge. Os conflitos ficaram só em `docs/project/status.md` e em `notebooks/hipoteses/INDEX.md`:

- **`status.md`:** as seções dos dois lados foram mantidas, em ordem cronológica.
- **`INDEX.md`:** valeu a versão da `main`, com a linha detalhada do H001. Os notebooks H001, H002, H003, H003b, H004 e H004b ficam no mesmo índice.

- **Atrito entre o schema 1.3 de `export-match-priors` e a ponte (#139), corrigido**
  - `bridge_package.py` chamava `build_manifest` sem `backtest_report_path`, argumento que o 1.3 exige. Agora ele vem de `BridgeInputs.backtest_report_path`. Quando o campo falta, usa o `backtest_report.json` ao lado do `model_config`, como no CLI de priors.
  - A ponte não repassava o próprio instante a `build_match_priors`. O manifesto e as linhas de `prediction_generated_at_utc` podiam divergir.
  - `prediction_generated_at_utc` muda a cada execução, por desenho do 1.3. Com isso, a comparação acusava `drift` entre duas gerações iguais. A coluna passou a ser declarada como metadado de execução (`EvidenceTable.run_metadata_columns`, registrada no manifesto da tabela):
    - não entra no status;
    - é contada em `run_metadata_changes`;
    - uma coluna não declarada continua dando `drift`.
  - O teste de reprodutibilidade agora fixa o instante de geração, porque o SHA-256 da tabela inclui essa coluna. Há 2 testes novos.
- **Evidência:**
  - `ruff` e `mypy` sem erros.
  - `pytest tests/unit/test_match_priors.py tests/unit/test_evidence_package.py`: 66 passaram.
- **Próximo responsável:** o 06 revisa o PR, e o CI oficial roda no PR.

## H006: calendário de copas pela ESPN para desgaste e titulares poupados (card #83, 2026-12-07)

Branch `feat/h006-calendario-copas-espn`, a partir de `origin/main` (`731b9de`).

- **O que mudou**
  - `src/brasileirao/data_pipeline/espn_cup_calendar.py` (01): calendário da Libertadores, da Sul-Americana e da Copa do Brasil por ano civil.
    - Cada linha tem `(club_id, kickoff_utc, competição, fase, mata-mata)`.
    - O coletor não lê placar, vencedor nem notas, e descarta jogos adiados ou cancelados.
    - Também traz a Série A (`bra.1`), cujo placar serve só à análise descritiva.
  - `src/brasileirao/prediction/calendar_features.py` (02): `CalendarIndex` calcula `days_since_last_match`, `days_since_last_cup_match`, `days_to_next_cup_match`, `is_pre_knockout_window` e `in_cup_window`.
    - Os dias são contados como datas de Brasília, com janela de até 3 dias.
    - O tipo `ClubFixture` não tem campo de placar.
  - `espn_shots.ESPN_ALIASES` ganhou três aliases da Copa do Brasil de 2013, conferidos à mão contra o cadastro:
    - "América (MG)" → `america-mg`;
    - "Gremio Barueri" → `gremio-barueri`;
    - "Guarani SP" → `guarani`.
  - Testes: `tests/unit/test_espn_cup_calendar.py` (19) e `tests/unit/test_calendar_features.py` (13).
- **Evidência**
  - Coleta de 2013–2026: 56 requisições, todas com HTTP 200.
    - 11.414 linhas de clube-jogo de copa e 5.323 jogos da Série A.
    - O bruto ficou em `data/raw/espn_cup_calendar/`, fora do Git.
  - Os 280 clube-temporadas da Série A resolvem para `club_id`.
  - `ruff` e `mypy` sem erros.
  - `pytest`: 1412 passaram e 6 foram pulados. Ficou de fora `test_supabase_sync.py`, porque falta `httpx`.
- **Limitações**
  - O horário usado é o da versão atual da ESPN, já com as remarcações.
  - Os termos da ESPN seguem `[não lido]`; o uso segue a decisão do dono de 2026-12-07.
  - A ESPN não traz nenhum jogo de copa do Mirassol em 2025. Não houve conferência com fonte oficial.
- **Próximo responsável**
  - 02 e 06: pré-registrar o backtest walk-forward de 2024–2026 com estas features (critério (d) do card).
  - 06: revisar o PR.
## Workflow do arquivo pré-fechamento da ESPN, desligado (card #96, 2026-12-07)

Branch `feat/decisoes-espn-riot-e-workflow-96`, criada a partir da `main` em `731b9de`.

**O que mudou**
- `.github/workflows/espn-prefechamento.yml`, com espelho em `infrastructure/github-workflows/`:
  - roda a cada 15 min e chama `python -I -m brasileirao.data_pipeline.espn_prefechamento`;
  - o interruptor `ESPN_PRECLOSE_ENABLED` vem ausente, o que equivale a `off`; os outros valores são `dry-run` e `on`;
  - com `on`, só grava num repositório privado, conferido pela API, e recusa este repositório público;
  - nunca envia artefato.
- `espn_prefechamento.py`:
  - `CalendarMatch.round`;
  - `plan_captures`, que agenda C1 (24 h antes), C2 (90 min antes), C3 (45 min antes de cada jogo) e C4 (3 h depois do último), com janela de atraso e sem repetir captura;
  - `calendar_from_predictions`, `captured_ids` e a CLI `main` com `--dry-run` e `--summary`. O resumo traz só contagens.
- Testes novos: 15 em `test_espn_prefechamento.py` e 10 em `test_workflows.py`.

**Evidência**
- `ruff` e `mypy` sem erros.
- `pytest`: 1404 passaram e 6 foram pulados. `test_supabase_sync.py` ficou de fora porque falta o `httpx`.

**Limitações**
- O `dry-run` real não rodou neste ambiente: o proxy recusou o `github.io` (403, uma tentativa).
- O repositório privado de destino e o token ainda não existem; a escolha é do dono.
- Os termos da ESPN continuam `[não lido]`. O uso interno está autorizado pela decisão do dono de 2026-12-07, registrada no catálogo.

**Próximos responsáveis**
- Dono: criar o destino privado e o token, e ligar o interruptor na R1/2027 seguindo o roteiro em `docs/data-sources/espn-prefechamento-coletor.md`.
- 06: revisar o PR.
- 07: acompanhar a primeira execução com `dry-run`.
- **Fusão com o PR #42 (2026-12-07):** outra sessão abriu o PR #42 na mesma branch, com o mesmo escopo. Por decisão do dono, as duas versões foram fundidas por merge, sem force-push.
  - Ficaram deste registro: o workflow com agenda automática e destino privado, a CLI do módulo e os testes.
  - Saíram `infrastructure/scripts/espn_preclose_capture.py` e os 5 testes do #42. A versão do #42 só rodava por disparo manual e gravava em `$RUNNER_TEMP`, que é apagado no fim do job, então a captura se perdia.
  - O catálogo e o ADR-0017 ficaram com um texto só. O parecer da Riot entra como **declarado** pelo dono, com as políticas em `[não lido]`, e não como revisão verificada.

## Card #82: produtor do `track-record.json` (2026-12-07)

Branch `feat/track-record-producer`, a partir de `origin/main` (`a175906`).

- **O que mudou**
  - `src/brasileirao/exports/track_record.py` (04, com as métricas do 02): gera `data/api/models/track-record.json` no formato de `docs/methodology/track-record.md`.
    - Para cada rodada, usa o último snapshot publicável que cumpre três condições:
      - `reconstructed` gravado como falso (se desconhecido, fica de fora);
      - `reference_date` anterior ao dia do primeiro jogo;
      - `generated_at` anterior ao primeiro pontapé inicial. Sem horário confirmado, vale o começo do dia em Brasília.
    - Só entram jogos `finished` com placar. A rodada que tem jogo sem placar sai com `partial: true`.
    - Calcula log loss e Brier (`prediction/metrics.py`) e a taxa de acerto (`hit_rate`, campo novo da versão 1.1).
    - A taxa-base usa as frequências 1X2 das temporadas de treino do snapshot.
    - Sem rodada avaliada, o arquivo não é escrito, e um arquivo antigo é removido.
  - `brasileirao export-web` chama o produtor depois do `export_static_api`.
  - `tests/unit/test_track_record.py`: 21 testes (synthetic).
- **Evidência**
  - `ruff` e `mypy` sem erros; 21 testes novos passam.
  - O documento gerado nos testes passa pelo `trackRecordView` da página (Node): estado `ready`, rodada parcial marcada. Com outra temporada, o estado é `empty`.
- **Limitações**
  - O CI reconstrói o banco a cada execução (ADR-0018, Contexto). Nele, só o último snapshot sai com `reconstructed` falso, e ele é posterior às rodadas encerradas. Por isso o arquivo só passa a existir com o registro prospectivo do ADR-0018 (pendências 2 e 3) ou com um banco local que persista entre as rodadas.
  - Não houve teste contra um banco real (`data/snapshots/snapshots.sqlite` não existe neste ambiente).
- **Próximo responsável**
  - 06: revisar as regras de elegibilidade.
  - 04 e 07: o registro prospectivo do ADR-0018. Este produtor deve ler os snapshots arquivados por ele.
  - 05: decidir se mostra `hit_rate` na página. Hoje ela ignora o campo.

## Página "Por dentro do modelo" (`/modelo/`, 2026-12-08)

- **O que mudou:**
  - `apps/web/modelo/index.html`, `apps/web/assets/modelo.css` e `apps/web/assets/modelo.js` são novos.
  - Links para a página a partir de `#/metodologia` (`app.js`), `#/desempenho` (`track-record.js`, no cabeçalho, nos dois estados) e do rodapé "Transparência" (`index.html`).
  - Testes novos: `tests/js/modelo.test.js` e `tests/unit/test_modelo_page.py`.
  - A página traz, com os nomes do código:
    - o dicionário das variáveis (`elo_diff`, `ad_log_*`, `log_sog_*`);
    - o `GoalsModel`;
    - a simulação e a variância por clube (ADR-0021);
    - o protocolo walk-forward;
    - a tabela do que entrou e do que foi descartado;
    - o comparativo entre as competições.
  - O exemplo do jogo é interativo e marcado como ilustrativo: λ escolhido pelo leitor, com ν, ρ e coeficientes reais lidos do `predictions.json`.
  - Motor, contratos e números não mudaram.
- **Evidência:**
  - `node --test tests/js/*.test.js`: 343 passaram.
  - `pytest`: 1521 passaram e 6 foram pulados. A paridade JS × Python ficou abaixo de 1e-9 na matriz de placares (4 casos, com e sem dispersão e ρ) e exata na recursão de Kalman.
  - `ruff` e `mypy` sem erros.
  - Playwright em 320, 390 e 1280 px, temas claro e escuro, com edição real e com 404 no `predictions.json`: 12 combinações, todas com 0 overflow e 0 erro de JS, sem "chance", "undefined" ou "NaN", com a nota e as atribuições.
  - Os links aparecem em `#/metodologia` e `#/desempenho`.
- **Decisões do dono (2026-12-08), aplicadas na página sem tocar em `src/`:**
  1. A especificação segue o código da `main`:
     - `max_goals = 10` (matriz 11×11, de 0 a 10 gols de cada lado);
     - `n_simulations = 100_000` na simulação principal da temporada;
     - `round_review_simulations = 20_000` citado só na explicação da revisão de impacto da rodada.
  2. O Dixon-Coles (`rho`) continua ativo no motor. A página o documenta ao lado da dispersão Conway-Maxwell-Poisson (`goal_dispersion`/ν) como ajuste leve de 0×0, 0×1, 1×0 e 1×1. Na tabela de decisões ele aparece como "No motor".
- **Limitações:**
  - As métricas da tabela de validação são estáticas, copiadas de `validation.md`.
  - A página não lê o `metrics.json`.
- **Próximo responsável:**
  - 06: conferir os números contra `validation.md` e os ADRs.
  - 08: revisar os textos.
  - 00: decidir o merge.

## H011 Variante C no ao vivo, atrás de flag (card cerebro-operacao#89, 2026-12-08)

- **Feed**: o scoreboard da ESPN traz as expulsões em `details[]` (`redCard: true` e o time); conferido em jogos da
  Série A (29/11 e 02/12) e da LaLiga (06/12), inclusive um vermelho de cada lado no mesmo jogo. Nenhuma requisição nova.
- **O que mudou**:
  - `scripts/update_live_scores.py`: `LiveScore.home_red_cards`/`away_red_cards` opcionais; `espn_red_cards` conta por
    lado (None sem `details`); gravação só com `LIVE_WRITE_RED_CARDS=1`; sem a variável a linha é a mesma de antes.
  - `infrastructure/supabase/migrations/0011_live_red_cards.sql` (**não aplicada**; SHA-256
    `3e63e4279eb2d07d6a9ddc087fe2df8fe4bb6811fa687908c7743fb37d388b72`): duas colunas opcionais, sem padrão (NULL).
  - `apps/web/assets/live-model.js` (novo) e `src/brasileirao/live_model.py` (espelho): conta atual e Variante C;
    `live-round.js` e `league-live.js` usam o módulo e leem as expulsões; a busca no Supabase passou a `select=*`
    (funciona com ou sem as colunas novas). Flag `?modelo-ao-vivo=h011c`; padrão `atual`.
- **Evidência**: `node --test tests/js/*.test.js` e `pytest -q` (números no PR); migração 0011 num PostgreSQL 16 local
  sobre a 0007 e a 0009: idempotente, linhas antigas ficam NULL, gravação antiga continua, só um lado ou negativo são
  recusados, `anon` lê e não escreve.
- **Limitação**: a curva por minuto do estudo só foi publicada nos pontos 15/30/45/60/75; entre eles (e de 75 a 95,
  com piso 0,01) a interpolação é linear. A curva completa exige rodar o ajuste com os `summary` em cache.

## Painel de frescor dos dados publicados (Agente 07, 2026-12-11)

- **O que mudou**:
  - `.github/workflows/painel-frescor.yml` e o espelho em `infrastructure/github-workflows/`. Gatilhos:
    `workflow_run` do `publish-site` (completed), cron `41 14 * * *` e `workflow_dispatch`.
  - `infrastructure/scripts/painel_frescor.py`: só biblioteca padrão.
  - `tests/unit/test_painel_frescor.py`: 15 testes.
  - `tests/fixtures/painel_frescor/`: JSON marcados `synthetic`, temporada 2099.
  - Seção "Painel de frescor" em `docs/architecture/deploy.md`.
  - A issue fixa `[painel] frescor dos dados` é reescrita a cada execução e nunca recebe comentário.
- **Evidência**:
  - espelhos idênticos (`diff -q`) e `yaml.safe_load` sem erro;
  - `pytest tests/unit/test_workflows.py tests/unit/test_painel_frescor.py` verde;
  - ensaio local do passo do workflow com `SIMULATED_TODAY=2099-03-20` e fonte `sinteticos`: Série A, Série B e
    Champions `ok`, Premier League `parada`, LaLiga `mantida do ar`, Mundial de LoL `fora do ar`, saída 1.
- **Limitações**:
  - o github.io é recusado pelo proxy deste ambiente (403, 2026-12-11), então a leitura real só foi testada com HTTP
    falso;
  - a Série B não traz datas no JSON (só `fora do ar` é avaliável);
  - nas ligas europeias não há data do último jogo encerrado (`n/d`);
  - jogo remarcado que fica `scheduled` com a data antiga pode acusar `parada`;
  - o `workflow_dispatch` só aparece no Actions depois do merge na `main`.
- **Próximo**:
  - dono: mergear e rodar o ensaio no Actions (`simulated_today = 2099-03-20`) e uma execução real;
  - Agente 06: revisar as regras dos estados;
  - Agente 01: se quiser `parada` na Série B, acrescentar `match_date` ao `remaining` do `forecast.json` da B
    (mudança de schema).

## Rodada de merges do Agente 00 (#60–#69) e auditoria do 06 (2026-12-09 a 2026-12-11)

1. **O que mudou** (merges autorizados pelo dono; detalhes de cada handoff no corpo do PR)

| PR | Entrega | Merge |
|---|---|---|
| #62 | priors reprodutíveis entre processos (ordem fixa dos clubes na virada) | `5ad7090f` |
| #61 | ADR-0018: manifesto, layout e gravador do registro prospectivo | `641f0b9c` |
| #60 | `/modelo/`: tabela de validação lida do `metrics.json` | `74aee059` |
| #63 | backtest de produção 2027 (ADR-0021 + ADR-0022) | `b340bb1d` |
| #65 | `backtest-production` na CLI e configuração S1 | `2dcbbd5f` |
| #69 | `record-prospective`: published, S0 e S1 numa pasta local | `6a240266` |
| #64 | `/modelo/`: linhas de dispersão e SOG lidas de `production_2027` | `080fef6e` |
| #66 | ao vivo: `LIVE_WRITE_RED_CARDS` vindo da variável do repositório | `961aadfd` |
| #67 | terceiro horário no `publish-site` e vigia de deploy com mais de 26 h | `a7ea972f` |

2. **Evidência**: na `main` em `a7ea972`, `pytest -q` deu 1679 passaram e 6 pulados; `node --test tests/js/*.test.js` deu
   412 passaram e 0 falhas; o CI `quality` passou. Cada PR teve CI verde no head antes do merge.
3. **Auditoria do 06 (2026-12-10, só leitura)**
   - PR #68 (H011c): aprovado com ressalvas. A flag pode entrar. O padrão `h011c` fica bloqueado até a avaliação dos
     acréscimos (o relógio do produto vai até 48 e 95, minutos nunca avaliados).
   - Critério prospectivo de 2027: aprovado com ressalvas. A ressalva bloqueante era a transcrição das regras do
     ADR-0021 e do ADR-0022, que o texto mudava. Ela foi corrigida em `62c0b8b`. A decisão do dono sobre o horizonte
     de avaliação está em `validation.md`.
   - A igualdade do log loss 1X2 entre S1 e produção no backtest acontece por construção e não serve de evidência.
     A evidência de que o Kalman não entra nas partidas está em `pipeline.py`.
4. **Premissas e limitações**: nenhuma publicação foi disparada pelo 00. O número de temporadas da avaliação da faixa
   de 90% depende de o 06 medir a correlação entre registros do mesmo clube no backtest 2019–2025.
5. **Próximos responsáveis**
   - 02 (chat Ao Vivo): ajustes de texto do H011c e pré-registro H011d (acréscimos).
   - 07 (chat Dados): painel de frescor das competições (`ops/painel-frescor`).
   - 06: medir a correlação para o tamanho de amostra.
   - Dono: migração `0011_live_red_cards.sql` e variável `LIVE_WRITE_RED_CARDS=1`; tolerância do SOG (sem decisão,
     vale o texto do ADR-0022).

## H013a: cobertura de SOG e do `commentary` da ESPN nas ligas europeias, mais a sonda da Série A 2015–2017 (cards cerebro-operacao#208 e #209, 2026-12-14)

1. **O que mudou** (só pesquisa; `src/` e `apps/web/` intactos):
   - `notebooks/hipoteses/h013a_cobertura_ligas.py`: coleta espaçada com cache gzip fora do Git, casamento com o
     silver do openfootball fixado e métricas;
   - `notebooks/hipoteses/H013a_cobertura_sog_ligas_europeias.ipynb`, executado;
   - a entrada H013a no `INDEX.md`.
2. **Evidência**:
   - coleta: 11.774 requisições à ESPN, todas HTTP 200; 2 com segunda tentativa por falha passageira e nenhuma
     recusa (`data/raw/espn_shots_leagues/tables/captures_*.csv`, fora do Git);
   - `summary` de todos os jogos do histórico: 6.229 da Premier League e 5.481 da LaLiga;
   - 100% dos clubes com `club_id` e 100% do silver casado;
   - veredito **APROVADA, com recorte de temporadas** (números no `INDEX.md`);
   - sonda da Série A 2015–2017: 45/45 jogos com finalizações, zona e x/y no `commentary`.
3. **Premissas e limitações**:
   - termos da ESPN `[não lido]`;
   - a temporada 2026-27 não foi comparada com o silver: falta token do football-data.org;
   - critérios escritos depois de um olhar parcial, registrado no notebook;
   - em 2020-21 a 2024-25, o `SOG` da soma de atletas difere do `SOG` do time em 21% a 63% dos jogos (a posteriori);
   - os aliases das 3 equipes da LaLiga ficam no código de pesquisa, não em `src/` nem em `data/reference/`.
4. **Próximos responsáveis**:
   - 06: auditar o PR;
   - 02: decidir qual leitura do `SOG` vale em 2020-21 a 2024-25 antes de levar o `SOG (3, 8)` às ligas, e se um
     H010c usa o `commentary` das ligas a partir de 2014-15;
   - 01: levar os aliases para `data/reference/` se o SOG das ligas entrar no produto.

## H011d D2 no ao vivo, atrás da flag `h011c` (cards cerebro-operacao#206 e #89, 2026-12-14)

- **Decisão:** o dono aprovou em 2026-12-14 implementar a D2 do H011d atrás da flag (VitorBSP/aindada#77, decisões 2
  e 3). O padrão continua `atual`; o produto sem flag não muda.
- **O que mudou:**
  - `infrastructure/supabase/migrations/0012_live_added_minute.sql` (**não aplicada**; SHA-256
    `acae13c34c7cf8f6cf0119fe3f950d5ac1dfa511ac9fc07563902649165f26a9`): coluna opcional `added_minute` (smallint,
    0–15, NULL por padrão) em `live_round_scores`.
  - `scripts/update_live_scores.py`: lê o k de `90'+k'` e `45'+k'` no relógio da ESPN (0 fora do acréscimo; acima de
    15 grava 15) e grava `added_minute` só com `LIVE_WRITE_ADDED_MINUTE=1`. Sem a variável, a linha é a de antes.
  - `.github/workflows/watch-live-scores.yml` e o espelho em `infrastructure/github-workflows/` recebem a variável
    `LIVE_WRITE_ADDED_MINUTE` (variável do repositório, sem segredo).
  - `apps/web/assets/live-model.js` e `src/brasileirao/live_model.py`: na `h011c`, minuto 45 ao vivo ou 90 com k
    conhecido usa a tabela da D2 (k = 0…15, 4 casas). A tabela vem de `notebooks/hipoteses/h011d_produto.json`, gerado
    por `python notebooks/hipoteses/h011d_acrescimos.py --produto` (ajuste de 2026, treino 2018–2025).
  - `live-round.js` e `league-live.js`: com a flag `h011c` e `added_minute` em 45/90, o `clockMinute` fica no 45/90 e
    o novo `clockAdded` avança o k pelo tempo desde a atualização (teto 15). Sem `added_minute` ou sem a flag, o
    relógio é o de hoje.
- **Evidência:**
  - testes ligam a tabela ao JSON do produto e ao `h011d_resultados.json` aprovado;
  - paridade JS × Python ≤ 1e-9 na tabela e na probabilidade final com acréscimo;
  - relógio de hoje idêntico sem `added_minute` (teste nas duas páginas);
  - gravação só com a variável (teste);
  - migração 0012 num PostgreSQL 16 local sobre a 0007, 0009, 0010 e 0011: idempotente, linha antiga fica NULL,
    gravação antiga continua, 16 e −1 recusados, `anon` não escreve;
  - números de `pytest -q` e `node --test` no PR.
- **O que o dono precisa aplicar para ir ao ar** (nada disso foi aplicado ou criado por esta sessão):
  1. migração `0011_live_red_cards.sql`;
  2. migração `0012_live_added_minute.sql`;
  3. variável do repositório `LIVE_WRITE_RED_CARDS=1`;
  4. variável do repositório `LIVE_WRITE_ADDED_MINUTE=1`.
  - Mesmo com as quatro, a D2 só aparece com `?modelo-ao-vivo=h011c`.
- **Limitações:** a tela segue mostrando "90'" no acréscimo (texto da interface é do 08); a tabela não suaviza a cauda
  acima de k = 10, como no estudo.
- **Próximo responsável:** 06 audita a paridade e o relógio; 00 decide o merge; o dono aplica os itens acima.

## H010c: pré-registro e pipeline do xG próprio sem pênaltis, sem coleta externa (card cerebro-operacao#209, 2026-12-15)

Pedido do Agente 00, confirmado pelo dono no chat de Modelagem: pré-registro e pipeline, sem coleta externa e sem
merge. O resultado e o veredito ficam para quando o parquet do acervo chegar.

1. **O que mudou**
   - `docs/methodology/validation.md` (commit `eb20a9a`, antes de qualquer código ou dado real): seção do
     pré-registro, com entrada, exclusões, grade do nível 1, variantes do nível 2, períodos, critério e sanidades.
   - `notebooks/hipoteses/h010c_xg_proprio.py`: o pipeline.
     - Entrada com SHA-256 do manifesto e checagem de esquema, liga, marca `synthetic` e coordenadas.
     - Exclusões da Série A e corte D_S por temporada.
     - Nível 1: npxG com os pools `serie_a` e `cross_league`, nas variantes base e com interações.
     - Pênaltis contados à parte.
     - Nível 2: com o decaimento do H010b.
     - Sanidades.
     - Gerador de chutes sintéticos.
   - `notebooks/hipoteses/h010c_checagem_sintetica.py`: roda o caminho inteiro sobre a fixture sintética.
   - `src/`, `.github/` e o `record-prospective` não mudaram.
2. **Evidência** (dados sintéticos de `tests/fixtures/synthetic.py`, sem significado estatístico)
   - Sanidades pré-registradas, todas 0,0:
     - desfechos futuros no nível 1;
     - corte cross-league;
     - leituras futuras de npxG e SOG;
     - placares futuros no modelo de gols.
   - Controles mostram que as sanidades não são vazias:
     - alterar desfechos do passado muda o npxG (diferença máxima 0,78);
     - tirar chutes estrangeiros anteriores ao corte muda o npxG (0,015).
   - Entregas recusadas com erro claro: marca `synthetic` sem permissão, coordenada divergente, coluna faltando e
     SHA-256 divergente.
   - Exclusões e pênaltis:
     - o jogo com gols acima do placar é excluído;
     - os 379 chutes de pênalti ficam sem npxG e são contados à parte.
   - O esquema e a normalização também conferem com a saída real do parser do H010a (cache local): 169 chutes na
     escala 0–1 e 111 na 0–100. Nenhum resultado foi calculado com eles.
   - `ruff check` e `ruff format --check` limpos nos dois arquivos.
3. **Premissas e limitações**
   - A entrada esperada é o parquet do chat de Dados, com o esquema da tabela de chutes do H010a mais `league`,
     `season` e `match_date`. A liga pode vir como código da ESPN (`bra.1`, `eng.1`, `esp.1`) ou como slug do
     projeto.
   - Sem a tabela de jogos do H010a na entrega, a regra de cobertura < 80% não é aplicada (previsto no pré-registro).
   - O SOG da referência vem do cache local da ESPN de 2010–2026 (fora do Git, coletado no H005). O resultado precisa
     rodar num ambiente com esse cache.
   - O cache local já tem `commentary` com x/y na Série A 2015–2017 (amostra de 15 jogos por temporada). O Agente 00 foi
     avisado; a entrada continua sendo o parquet do acervo.
4. **Próximo responsável**
   - Chat de Dados: publicar o parquet e o manifesto no `duckai-aindada-acervo`, branch `claude/h010c-tabelas`.
   - Agente 02: rodar o notebook do resultado quando o parquet chegar, conferindo o SHA-256.
   - Agente 06: auditar o pré-registro antes do resultado.
5. **Para o Agente 08:** nada a implementar; a adoção, se houver, é decisão do dono.

## H013b: SOG da ESPN no modelo de gols das ligas europeias (card cerebro-operacao#208, 2026-12-15)

1. **O que mudou** (só pesquisa; `src/` e a produção das ligas intactos):
   - pré-registro e resultado em `docs/methodology/validation.md` (seção H013b, pré-registro em `ab22484`);
   - `notebooks/hipoteses/h013b_sog_ligas.py`, o notebook `H013b_sog_ligas_europeias.ipynb` e
     `h013b_resultados.json` (só agregados);
   - a entrada H013b no `INDEX.md`.
2. **Evidência**:
   - a referência reproduz o tuning de produção das ligas (0,98211 e 0,96830 no teste);
   - S1 e S2 = 0,0;
   - **Premier League: APROVADA** (variante B, SOG do time: Δ 1X2 −0,0042, IC 95% −0,0082 a −0,00003);
   - **LaLiga: PRECISA_REFINO** (variante A, soma de atletas: Δ −0,0009, IC cruza 0).
3. **Premissas e limitações**:
   - meias-vidas da Série A (3 e 8) sem ajuste;
   - o IC da Premier League encosta em 0;
   - as contagens A e B não se distinguem na validação;
   - 2026-27 fora (sem token do football-data.org);
   - termos da ESPN `[não lido]`.
4. **Próximos responsáveis**:
   - 06: auditar o PR;
   - dono: decidir se o SOG entra na produção da Premier League, o que exige ADR próprio, como o ADR-0022, porque o
     ADR-0022 limita o SOG à Série A;
   - 02: se a LaLiga for refinada, pré-registrar meias-vidas próprias.

## H010c: resultado contra o pré-registro, veredito PRECISA_REFINO (card cerebro-operacao#209, 2026-12-15)

1. **O que mudou:**
   - `notebooks/hipoteses/H010c_xg_proprio_npxg.ipynb` e `h010c_resultado.py` são novos;
   - `h010c_xg_proprio.py`: o manifesto aninhado `{arquivo: {sha256}}` passou a ser lido;
   - `docs/methodology/validation.md` ganhou a seção do resultado.
   - `src/` não mudou.
2. **Evidência:**
   - Entrada: parquet do acervo `a47f439`, com SHA-256 igual ao do manifesto.
   - Nível 1: escolhido P1/interações (log loss de validação 0,22399).
   - Nível 2: escolhida B npxG + SOG (3, 8). No teste, Δ 1X2 −0,00091 [−0,00185; −0,00002] e Δ placar −0,00004.
   - Cinco sanidades em 0,0; reprodução de 1,01855.
3. **Premissas e limitações:**
   - O SOG da referência vem do cache local da ESPN, fora do Git.
   - Termos da ESPN `[não lido]`.
   - As temporadas das sanidades foram fixadas no código, porque o pré-registro não as listava.
   - Margens do Nível 1 na quinta casa decimal.
4. **Próximo responsável:**
   - Agente 06: auditar o resultado.
   - Dono: decidir se há um refinamento (novo pré-registro) ou o encerramento da linha xG.
5. **Para o Agente 08:** nada a implementar.

## H013b: apêndice pedido pelo 06 (2026-12-16)

Pedido do Agente 00 após a decisão do dono de não adotar o SOG na Premier League agora; confirmado pelo dono no chat.

1. **O que mudou:** `notebooks/hipoteses/h013b_apendice_06.py`, `h013b_apendice_06.json` (só agregados) e a seção
   "H013b — apêndice pedido pelo 06" no fim de `docs/methodology/validation.md`. `src/` não mudou.
2. **Evidência:**
   - `PYTHONPATH=notebooks/hipoteses:src python notebooks/hipoteses/h013b_apendice_06.py` (2 min 47 s);
   - médias e IC 95% do teste inteiro iguais às de `h013b_resultados.json`;
   - com IC 97,5% (Bonferroni), a B da Premier League cruza 0 (Δ 1X2 −0,00418 [−0,00883; +0,00042]).
3. **Premissas e limitações:** ECE pelo `calibration_report` do repositório (10 faixas por resultado); sem coleta
   nova; termos da ESPN `[não lido]`.
4. **Próximo responsável:** Agente 06 confere o apêndice; o veredito da H013b não muda.
5. **Para o Agente 08:** nada a implementar.

## Card #40, desbloqueio B: leitor da Série B 2026 e workflow manual `serie-b-virada` (2026-12-16)

1. **O que mudou:**
   - `src/brasileirao/serie_b/virada.py` (novo) lê da Wikipédia (pt):
     - a classificação final, pela predefinição `Sports table`, na ordem `team_order` ou `team1…teamN`;
     - os jogos dos playoffs do Art. 13, pela seção de playoffs da página da temporada.
   - Decide os vencedores pelo regulamento (`serie_b_2026.toml`) e confere os promovidos com `expected_transition`.
   - Grava a proveniência: URL com `oldid`, `revision_id`, data da revisão e SHA-256.
   - `.github/workflows/serie-b-virada.yml` (novo, espelho em `infrastructure/github-workflows/`): só
     `workflow_dispatch`, `contents: read`. Escreve no `GITHUB_STEP_SUMMARY`, sem commit, sem artefato e sem
     tocar o `publish-site`.
   - Testes em `tests/unit/test_serie_b_virada.py`.
   - `serie_a_2027.toml` não mudou.
2. **Evidência:** `pytest -q` com 1.840 passando e 6 pulados; ruff e mypy limpos; 448 testes JS passando.
3. **Premissas e limitações:**
   - A Wikipédia é inalcançável nesta sessão, então o leitor só foi testado com wikitext sintético.
   - O formato dos jogos de playoff é suposto: `Futebol caixa`/`Football box` com `time1`, `placar` e `time2`,
     numa seção cujo título fala de playoffs, mata-mata, fase final ou acesso.
   - Se a página real usar outro formato, o resumo diz "seção não encontrada" ou "sem vencedor" e não preenche
     nada.
   - Pênaltis na página viram aviso: o Art. 13 não os prevê.
   - Sem o gold no runner, o lado da Série A (rebaixados) não entra; o validador roda só com o lado da B.
   - O repositório é público, então o resumo do job é visível a qualquer pessoa. Ele traz só a classificação,
     os placares e a atribuição CC BY-SA.
4. **Próximo responsável:**
   - Dono: disparar o workflow no Actions e conferir o resumo.
   - Agente 03: depois disso, preencher o `serie_a_2027.toml` em PR posterior, com as revisões fixadas.
5. **Para o Agente 08:** nada.

## Coletor do `summary` da ESPN para a Premier League e a LaLiga (2026-12-16)

Pedido do Agente 00 após a auditoria do 06 sobre a H013b (ressalva alta: produção sem coletor do `summary` das ligas);
confirmado pelo dono no chat. Só o coletor: nada ligado a workflow, ao publish-site ou ao modelo das ligas.

1. **O que mudou:**
   - `src/brasileirao/data_pipeline/espn_shots.py`: `league=` em `resolve_club`, `parse_team_shots` e `collect_season`
     (padrão `bra.1`); aliases da ESPN por liga (`LEAGUE_ESPN_ALIASES`, os da LaLiga vêm da H013a);
     `raw_dir_for(league)` (Série A continua em `data/raw/espn_shots`); `write_season_tables` grava
     `events_/team_shots_/captures_<ano>.csv` no formato que `team_shots` lê;
   - `src/brasileirao/data_pipeline/team_shots.py`: `league=` e `timezone=` em `load_espn_team_shots` e
     `load_team_shot_data` (padrões da Série A); `calendar_years` lê os dois anos civis de uma temporada europeia;
     `TeamShotData.league` define a URL da proveniência;
   - `tests/unit/test_espn_shots_leagues.py`: 14 testes com payloads e tabelas sintéticos.
2. **Evidência:**
   - os 177 testes existentes de `test_espn_shots`, `test_shot_features`, `test_espn_prefechamento`,
     `test_espn_cup_calendar` e `test_validation_report_production` passam iguais antes e depois, sem alteração;
   - `ruff check`/`ruff format --check` (src apps tests scripts infrastructure), `mypy src` (116 arquivos) e
     `pytest -q`: 1822 passed, 6 skipped; o teste de `test_supabase_sync` que falta `httpx` ficou de fora (falha
     anterior, só local);
   - nenhuma requisição à ESPN nesta entrega.
3. **Premissas e limitações:**
   - calendário da ESPN por ano civil (`dates=<ano>&limit=500`); um ano civil das ligas tem ~380 jogos;
   - termos da ESPN `[não lido]`; uso só de pesquisa e cálculo interno, como na Série A;
   - os aliases da LaLiga foram conferidos à mão na H013a e agora têm teste contra `clubs_la_liga.csv`.
4. **Próximo responsável:** Agente 07, com o 00, para uma rodada em sombra; Agente 06 confere que a Série A não mudou.
5. **Para o Agente 08:** nada a implementar.

## Virada 2026→2027, item V3: promovidos no cadastro da Série A (2026-12-16)

Pedido do Agente 00 (`docs/project/virada-2027.md`, linha V3, dono 01), confirmado pelo dono no chat.

1. **O que mudou:**
   - `data/reference/clubs.csv`: linhas `novorizontino` (Novorizontino, NOV, SP; aliases "Grêmio Novorizontino" e
     "Grêmio Novorizontino SP") e `vila-nova` (Vila Nova, VIL, GO; aliases "Vila Nova-GO" e "Vila Nova GO"). O nome
     de exibição também resolve ("Novorizontino", "Vila Nova"). Os `club_id` são os de `clubs_serie_b.csv`;
   - `tests/unit/test_virada_v3_cadastro.py`: os 4 promovidos têm linha no cadastro, mantêm o id da Série B, o
     validador da virada (`next_season_problems`) não aponta problema e os nomes da fonte resolvem. Sem rede.
2. **Evidência:**
   - run 49781798432 do `serie-b-virada` (`main` 96d51b9), lida pelo log do job: promovidos `novorizontino`,
     `juventude`, `vila-nova` e `fortaleza`; único problema "promovidos sem linha em data/reference/clubs.csv (item
     V3): ['novorizontino', 'vila-nova']";
   - o teste novo falha sem as duas linhas (6 de 7) e passa com elas (7 de 7);
   - `ruff check`/`format --check` (src apps tests scripts infrastructure), `mypy src` (117 arquivos) e `pytest -q`:
     1860 passed, 6 skipped; ficou de fora o teste de `test_supabase_sync` que falha só localmente por falta de `httpx`.
3. **Premissas e limitações:**
   - **Escudo: bloqueado.** Os dois clubes ficam sem escudo e sem entrada em `crests_provenance_serie_a.json`.
     `en.wikipedia.org` recusado pelo proxy desta sessão (403, uma tentativa, 2026-12-16); licença do arquivo
     `[não lido]`. Desbloqueia: rodar `python -m brasileirao.crests` (as linhas já existem em `crest_sources.csv`,
     hoje só para `serie-b`) de uma máquina com acesso, ou liberar o host;
   - os nomes desses clubes no football-data.org (fonte de publicação da Série A) não foram vistos: se vierem
     diferentes, faltará alias quando a temporada 2027 começar.
4. **Próximo responsável:** Agente 01, escudos com proveniência; Agente 03, V2 quando o regulamento de 2027 sair.
   Rerrodar o `serie-b-virada` deve terminar sem problemas.
5. **Para o Agente 08:** nada a implementar agora; escudo dos dois clubes pendente.

## Upsert do ao vivo com as mesmas chaves em cada POST, PR sem merge (ressalva R1 do 06, 2026-12-16)

Pedido do Agente 00 a partir do parecer do 06 no card cerebro-operacao#89; confirmado pelo dono no chat. Ajustado na
auditoria do 00 ao VitorBSP/aindada#93: em vez de preencher com `null`, o lote é dividido por conjunto de chaves.

1. **O que mudou:** `scripts/update_live_scores.py` ganhou `batches_by_keys`. O `upsert` faz um POST por conjunto de
   chaves e devolve as linhas de todos os POSTs. Chave ausente continua a querer dizer "manter o valor do banco".
   Lote homogêneo (flags desligadas, ou tudo com as mesmas colunas) segue em um POST igual ao de hoje. Lote vazio não
   faz POST. O `update` (PATCH de uma linha) não mudou. Testes novos em `tests/unit/test_update_live_scores.py`.
2. **Evidência:** pytest, ruff (check e format), mypy e CI; números no PR.
3. **Premissas e limitações:**
   - o problema é inferido, não testado contra o Supabase: com `LIVE_WRITE_RED_CARDS=1` ou
     `LIVE_WRITE_ADDED_MINUTE=1`, um lote misto teria chaves diferentes por linha, e o PostgREST recusa isso com
     PGRST102 ("All object keys must match");
   - nenhuma expulsão vira `null`: leitura sem `details` não manda a coluna e o banco mantém a contagem;
   - `added_minute` antigo pode ficar no banco em linha de intervalo ou encerrada (opção ii do 00). A página só lê
     `added_minute` com `status` ao vivo e minuto 45 ou 90 (`knowsStoppage` e `row.status === "live"` em
     `apps/web/assets/live-round.js` e `apps/web/assets/league-live.js`), e a ESPN com a gravação ligada manda o `k`
     em toda leitura ao vivo (0 fora do acréscimo);
   - caso residual: se a ESPN falhar e a football-data ler o jogo ao vivo no minuto 45 ou 90, a página usa o último
     `k` gravado, que pode ser de outro momento do jogo (até do 1º tempo, se a ESPN falhar o 2º tempo inteiro).
4. **Próximo responsável:** 06 (revisão); 00 (merge antes de criar as variáveis `LIVE_WRITE_*`, conforme a ordem
   proposta; o VitorBSP/aindada#88 fica por último).
5. **Para o Agente 08:** nada a implementar.

## ADR-0023, Onda 1, tarefa 1.1 (R3): zonas e desempate da própria competição no backtest (2026-12-23)

1. **O que mudou:**
   - `src/brasileirao/validation/backtest.py`:
     - `_score_checkpoint` usa `relegation_count` das `SeasonRules`;
     - `actual_final_order` e a simulação seguem o `tiebreak_order` da liga, quando ele está no vocabulário das ligas
       (`leagues.ranking`, `LeagueSimulator`).
   - `src/brasileirao/validation/report.py` passa a zona da Série A (4).
   - `src/brasileirao/leagues/validation.py` ganhou `zones_backtest`, e `leagues/cli.py` o subcomando
     `backtest-zones`.
   - Relatórios novos: `data/gold/league_backtest_zones_{premier-league,la-liga}.json`.
   - Testes em `tests/unit/test_backtest_zones.py`.
   - Relato em `docs/methodology/validation.md`, na seção do ADR-0011.
   - Não mudaram: `league_tuning_report_*`, `league_model_config_*`, `MODEL_VERSION` e o que está publicado.
2. **Evidência:**
   - Reprodução do relatório antigo com a régua antiga: diferença máxima 0,0 nas duas ligas.
   - Brier de rebaixamento no teste: PL 0,0633 → 0,0225; LaLiga 0,0897 → 0,0648.
   - Série A: o teste de igualdade passa.
   - `pytest -q` completo, ruff e mypy: ver o PR.
3. **Premissas e limitações:**
   - Entrada: histórico openfootball fixado, porque não há silver local (falta o football-data.org da temporada
     corrente, que não entra no backtest).
   - A cobertura da LaLiga segue 0,85–0,88.
4. **Próximo responsável:**
   - Agente 06: auditar.
   - Agente 00: atualizar o R3 da PL e da LaLiga no ADR-0023.
   - A tarefa 1.2 (pré-registro do H014) vem em seguida, noutra branch.

## Card #40: V3 e promovidos no `serie_a_2027.toml` (2026-12-16)

1. **O que mudou:**
   - O cadastro de `novorizontino` e `vila-nova` no `data/reference/clubs.csv` (V3) veio do #91, do chat de Dados.
     Este PR não mexe nele.
   - No `serie_a_2027.toml`, `transition.promoted_from_b` ficou `["novorizontino", "juventude", "vila-nova",
     "fortaleza"]`, com as revisões da Wikipédia fixadas (página 73706949, classificação 73578521). O item saiu
     da lista `pending`.
   - `official = false` não mudou, e o carregador segue recusando 2027.
   - Testes novos em `tests/unit/test_season_transition.py`: o validador sobre a classificação lida bate com o
     TOML, e os promovidos estão no cadastro da Série A.
2. **Evidência:**
   - Run 49781798432 do `serie-b-virada`.
   - `pytest -q` com 1.857 passando e 6 pulados; ruff e mypy limpos.
3. **Premissas e limitações:**
   - Os números da Série B são os da Wikipédia, sem segunda fonte.
   - Os aliases de fonte da Série A (football-data.org, ESPN) para os dois clubes não foram conferidos. Se o
     nome vier diferente, a ingestão falha com `UnknownClubError`, sem chutar.
   - Os escudos da Série A para os dois clubes não foram gerados: a Wikipédia e o Commons estão bloqueados
     nesta sessão.
   - `transition.relegated_from_a` continua pendente. O gold local de 2026 vem de uma fonte só de pesquisa,
     com licença não conferida (`brasileirao_dataset`), e não foi usado para preencher o arquivo.
4. **Próximo responsável:**
   - Dono ou Agente 01: rebaixados da A 2026 por fonte catalogada para publicação.
   - Agente 01: escudos dos dois promovidos, pelo `python -m brasileirao.crests` com rede.
   - Agente 03: `transition.clubs` quando a CBF publicar a lista (C4).
5. **Para o Agente 08:** nada.

## ADR-0023, Onda 1, H014: incerteza da LaLiga, resultado REJEITADA (2026-12-23)

1. **O que mudou:**
   - Novos: `notebooks/hipoteses/h014_incerteza_laliga.py`, `H014_incerteza_laliga.ipynb` e `h014_resultados.json`.
   - Resultado em `docs/methodology/validation.md`.
   - Não mudaram `src/` e o modelo publicado.
2. **Evidência:**
   - Sanidades 0,0.
   - Escolhida na validação: a configuração atual (força 0,025), sem estabilidade entre as sementes (0,025 /
     coeficientes / sem incerteza).
   - No teste, a configuração atual cobre 0,893 em média e 0,85–0,97 por rodada.
3. **Premissas e limitações:**
   - São 3 temporadas de validação. A separação entre variantes próximas é menor que o ruído das sementes.
4. **Próximo responsável:**
   - Agente 00: atualizar o R5 da LaLiga no ADR-0023 com a cobertura nova (média 0,893; rodadas 10, 20 e 30 entre 0,83
     e 0,87).
   - Agente 06: auditar.
5. **Para o Agente 08:** nada.

## Régua comum (ADR-0023), Onda 1, item 3: inventário de R1 e R6 (2026-12-23)

Pedido do Agente 00, confirmado pelo dono no chat. Só leitura e documentação: sem `src/`, sem coleta e sem requisição
às fontes. O ADR-0023 não foi editado.

1. **O que mudou:** `docs/data-sources/regua-r1-r6.md`, com a tabela Competição | R1 | R6 | Evidência | Lacuna para
   Série A, Série B, Premier League, LaLiga e Champions League, com as citações `arquivo:linha`.
2. **Evidência:** leitura de `docs/data-sources/catalog.md`, dos `data/reference/*_source_pins.json`, dos adaptadores
   e composições (`contracts.py`, `data_pipeline/composition.py`, `serie_b/ingest.py`, `leagues/ingest.py`,
   `europe/ingest.py`), do `publish-site.yml`, de `scripts/update_live_scores.py` e do código do registro
   (`storage/prospective_archive.py`, `prospective_run.py`, `cli.py`). Os links relativos do arquivo novo foram
   conferidos.
3. **Achados:**
   - R1: licença registrada no catálogo para todas as fontes de publicação. O manifesto com hash existe em cada
     execução do `publish-site`, mas não é guardado depois dela. Só a composição da Série A guarda o hash do manifesto;
   - R6: nenhuma competição tem gravação oficial por rodada. O `record-prospective` existe, só para `serie-a`, e
     nenhum workflow o chama;
   - termos da ESPN seguem `[não lido]` (decisões do dono no catálogo).
4. **Premissas e limitações:** se o repositório privado do registro já existir, esta sessão não o vê. A leitura dele
   fica bloqueada até o dono informar o repositório e dar acesso.
5. **Próximo responsável:** Agente 00 atualiza R1 e R6 na tabela do ADR-0023; 07, com o dono, a pendência 3 do
   ADR-0018; 06 confere as citações.

## Ao vivo das ligas no agendamento, PR sem merge (ADR-0023, Onda 1, item 5; 2026-12-23)

Pedido do Agente 00 após a aprovação da Onda 1 pelo dono; confirmado pelo dono no chat.

1. **O que mudou:**
   - `scripts/update_live_scores.py`: `--plan-window --competition PL|PD` lê o `forecast.json` publicado da liga
     (`plan_window_source`); `watch_minutes` aceita também a lista `remaining` do forecast das ligas, com a mesma
     regra da Série A. Horário sem fuso conta como UTC. Competição sem snapshot (SA, BL1...) falha com erro claro.
   - `.github/workflows/watch-live-scores.yml` e o espelho em `infrastructure/github-workflows/`: matriz por liga.
     - Agendamento: BSA, PL e PD nos crons de antes; um cron novo (`*/15 11-12 * * *`, 8h às 9h45 de Brasília) roda
       só PL e PD, para os jogos das 12h30 UTC na Inglaterra e das 12h UTC na Espanha no verão europeu.
     - Disparo manual ou do Supabase: só a liga informada (padrão BSA), como antes.
     - `concurrency` por job, `watch-live-scores-<liga>`, sem cancelar o que está rodando; `fail-fast: false`.
   - A Série A segue igual: mesmos crons, mesmo comando (`--plan-window` sem `--competition`), mesma janela e mesma
     fila. Testes textuais novos em `tests/unit/test_workflows.py` e de janela em `test_update_live_scores.py`.
2. **Evidência:** pytest, ruff (check e format), mypy, actionlint e CI; números no PR.
3. **Orçamento de Actions (estimativa, não medição):**
   - Calendário da ESPN (`scoreboard?dates=2026` e `dates=2027`, `eng.1` e `esp.1`), lido em 2026-12-23; o pedido
     por intervalo (`dates=20261223-20270131`) voltou 400. Simulação de 28 dias a partir de 2026-12-23 com os crons
     acima, a janela de `watch_minutes` e a fila por liga; cada execução conta como os minutos vigiados + 1.
   - PL: 50 jogos, ~413 execuções por semana, ~1.360 min por semana. PD: 30 jogos, ~430 execuções, ~1.120 min.
     Somando: ~2.480 min por semana a mais. Mais da metade são execuções sem jogo, que encerram em segundos e
     contam 1 min cada.
   - É teto: supõe que o snapshot não marque o jogo como encerrado antes dos 150 min.
   - O repositório é público; runners padrão em repositório público não são cobrados, segundo a GitHub
     (`declarado`, documentação `[não lido]` nesta sessão).
   - Todos os jogos do período ficam cobertos desde 15 min antes do início. Sem o cron da manhã, os 3 jogos das
     12h30 UTC da PL começariam a ser vigiados só às 13h UTC.
4. **Premissas e limitações:**
   - football-data só é chamada quando a ESPN falha. No pior caso (ESPN fora para as três ligas ao mesmo tempo), são
     até 6 chamadas por minuto no mesmo token, abaixo das 10 do plano gratuito (`declarado` no cabeçalho do script
     e no catálogo). O intervalo de ≥ 6 s vale dentro de cada job; entre jobs, chamadas podem coincidir.
   - A janela depende do `forecast.json` publicado das ligas; com `kickoff_utc` nulo, o jogo não abre janela.
   - Não disparei o workflow; o comportamento agendado só é verificável na `main`.
   - As flags `LIVE_WRITE_*` e a reserva da ESPN não mudaram.
5. **Próximo responsável:** 06 (revisão); 00 (merge); 07 (acompanhar as primeiras execuções agendadas das ligas).
6. **Para o Agente 08:** nada a implementar.

## ADR-0023, R6/R7 da Série B: registro prospectivo da Série B (2026-12-23)

1. **O que mudou:**
   - `src/brasileirao/prospective_run.py`:
     - `entries_by_model` e `_existing` recebem a competição (padrão `serie-a`);
     - `record_serie_b_round` (novo) grava só o modelo publicado da Série B (`serie-b-0.2.0+cmp-elo-ad-0.3.0`),
       sem sombra, em `serie-b/`, com a `reference_date` do próprio snapshot;
     - a gravação é recusada se os dados não forem anteriores ao primeiro dia da rodada, se a rodada já tiver
       começado ou se já tiver sido gravada.
   - Testes em `tests/unit/test_prospective_run.py`.
   - Não mudaram: workflows, migrações, variáveis e `cli.py`.
2. **Evidência:**
   - A gravação da Série A sai byte a byte igual entre o módulo da `main` (`0c8d9dc`) e o da branch, com relógio e
     `run_id` fixos (6 arquivos).
   - Teste novo: a Série A grava os mesmos bytes com ou sem Série B no registro.
   - `pytest -q` com 1.893 passando e 6 pulados; ruff e mypy limpos.
3. **Premissas e limitações (pendências do dono e do 01):**
   - O silver da Série B não tem rodada nem horário: as datas da temporada corrente são imputadas pela matriz da
     Wikipédia. Por isso o calendário da rodada (`RoundSchedule`: primeiro dia e primeiro pontapé) vem de quem chama.
   - Sem uma fonte catalogada do calendário da Série B 2027, a gravação por rodada não tem como rodar sozinha, e a
     elegibilidade (`eligible_by_round`) não tem com que se conferir.
   - Falta o comando na CLI (`record-prospective --competition serie-b` com o calendário) e o agendamento. Os dois
     ficam fora deste PR, que não pode mexer em `cli.py` nem em workflows.
4. **Próximo responsável:**
   - Agente 01: fonte catalogada do calendário da Série B 2027 (rodada, data e horário).
   - Agente 00: CLI e agendamento, depois da fonte.
   - Agente 06: auditar.
5. **Para o Agente 08:** nada.

## Disparo do ao vivo das ligas pelo Supabase, PR sem merge (ADR-0023, R9; 2026-12-23)

Pedido do Agente 00; confirmado pelo dono no chat, com a opção "disparo sem calendário" escolhida por ele.

1. **O que mudou:** migração `infrastructure/supabase/migrations/0013_live_watch_dispatch_ligas.sql` (SHA-256
   `f0cc9dba3a34419a3c9d40827b6d1759133a77919529acc05a99a8b34a41e3d3`), não aplicada.
   - Cria a tabela `live_watch_league_dispatches`, a função `live_watch_dispatch_leagues()` e o job
     `live-watch-dispatch-leagues`.
   - O job roda a cada 15 min. Das 11h às 21h45 UTC (8h às 18h45 de Brasília), dispara o `watch-live-scores.yml`
     para PL e PD com `auto=true` e `competition`, no máximo uma vez por liga a cada 14 min. O horário é conferido
     em UTC dentro da função, sem depender do fuso do pg_cron.
   - Testes textuais em `tests/unit/test_live_watch_dispatch_migrations.py`.
2. **Evidência:**
   - A 0008 só dispara a Série A (`m.competition = 'serie-a'`, corpo sem `competition`).
   - `sim_matches` só recebe a Série A (`publish-site.yml:165`), por isso o disparo das ligas é sem calendário.
   - Execuções `schedule` do `watch-live-scores.yml` desde 2026-12-16: 28. A última foi o run 51252076605, criado
     em 2026-12-23T05:00:31Z, fora das horas dos crons, e terminou em 12 s. O #100 entrou na `main` em
     2026-12-23T16:03:41Z; nenhuma execução agendada depois disso até 2026-12-23T18:21Z.
   - Disparos `workflow_dispatch` até 2026-12-03 em minutos :10:01, :35:01, :50:01, :55:01: padrão do pg_cron a
     cada 5 min, o que indica a 0008 ativa em produção (inferido pelo horário, não verificado no banco).
   - Postgres 16 local, com stubs de `cron`, `net` e `vault`: 0008 e 0013 aplicadas, a 0013 duas vezes.
     - Sem token: nada é disparado.
     - Com token: corpos `{"ref": "main", "inputs": {"auto": "true", "competition": "PL"}}` e o mesmo com `"PD"`.
     - Segunda chamada no mesmo minuto: nada é disparado.
     - O job não duplica.
     - A 0008 continua disparando a Série A com o corpo de antes (`{"auto": "true"}`), mesmo logo depois dos
       disparos das ligas.
     - Servidor parado e diretório removido no fim.
   - O disparo da Série A não mudou: a 0008 está igual byte a byte. O SHA-256 dela fica fixado em teste, e a 0013
     não usa a tabela, a função nem o job da 0008.
3. **Orçamento (estimativa):**
   - 44 disparos por liga por dia (11h às 21h45 UTC, a cada 15 min), 88 no total, ~616 por semana. São 88 chamadas
     por dia à API do GitHub, contra o limite de 5.000 por hora do token (`declarado` pela GitHub, `[não lido]`
     nesta sessão).
   - Execução sem jogo: segundos, conta ~1 min. Cerca de 308 execuções por liga por semana a mais que o agendamento
     do GitHub, quando ele roda; com jogo, os minutos vigiados são os da estimativa do #100.
   - ESPN e football-data: chamadas só dentro da janela de jogo, como antes; o disparo em si não chama nenhuma das
     duas.
4. **Premissas e limitações:**
   - Jogo que comece depois das 21h45 UTC ou antes das 11h15 UTC fica só com o agendamento do GitHub. Nenhum jogo
     de PL ou LaLiga no calendário da ESPN lido em 2026-12-23 está fora dessa faixa (o último começa às 20h15 UTC).
   - A janela depende do `forecast.json` publicado das ligas, como no #100.
   - Disparos com uma execução da mesma liga em andamento ficam na fila do GitHub (concurrency por liga); um
     disparo novo substitui o pendente.
5. **Pendências do dono:**
   - conferir que a 0008 está aplicada e que o segredo `github_actions_dispatch_token` existe no Vault;
   - aplicar a 0013 no SQL Editor;
   - conferir com `select jobname, schedule from cron.job;` e, depois do primeiro horário das ligas,
     `select * from public.live_watch_league_dispatches order by id desc limit 4;`.
6. **Próximo responsável:** 06 (revisão); 00 (merge); dono (aplicar a migração); 07 (acompanhar os primeiros
   disparos das ligas).
7. **Para o Agente 08:** nada a implementar.

## H013c: sombra do SOG nas ligas em 2026-27, inconclusiva nas duas ligas (card cerebro-operacao#208, 2026-12-25)

1. **O que mudou:**
   - Pré-registro em `docs/methodology/validation.md` (commit `1a94a72`) e resultado na mesma seção.
   - Novos: `notebooks/hipoteses/h013c_sombra_sog_ligas.py`, `H013c_sombra_sog_ligas.ipynb` e `h013c_resultados.json`.
   - Não mudaram `src/` e o modelo publicado.
2. **Evidência:**
   - S1 (reprodução da H013b) e S2 (leituras posteriores): 0,0.
   - PL: 60 jogos avaliados, Δ 1X2 +0,0095 [−0,0094; +0,0279].
   - LaLiga: 69 jogos avaliados, Δ 1X2 −0,0072 [−0,0172; +0,0027].
   - SOG utilizável em 100% dos jogos avaliados.
3. **Premissas e limitações:**
   - Os placares de 2026-27 vêm do openfootball nos commits fixados (PL até 2026-10-12, LaLiga até 2026-09-20).
     Ficaram fora 80 e 81 jogos até o corte de 2026-12-07.
   - O SOG vem do acervo (capturas de 2026-12-14). Não houve coleta nova na ESPN.
   - Termos da ESPN `[não lido]`.
4. **Próximo responsável:**
   - Dono: decidir se remede com uma fonte de placares mais completa (por exemplo, o football-data.org da produção, no
     Actions), com emenda ao pré-registro.
   - Agente 06: auditar.
5. **Para o Agente 08:** nada.

## Série B sem calendário: gravação por publicação e avaliação por jogo (código do ADR-0024, 2026-12-25)

Decisão do dono no chat ("Construir sem calendário"), depois de a TheSportsDB (paga) e a Wikipédia (sem datas da fase de
pontos, PR #105) não servirem.

1. **O que mudou:**
   - o ADR e a emenda ao critério valem pelo [ADR-0024](../decisions/ADR-0024-serie-b-avaliacao-sem-calendario.md)
     da main (PR #106). O ADR e a emenda que este PR propunha foram retirados para não duplicar o número;
   - commit de código em `src/brasileirao/prospective_run.py`: `serie_b_data_state`, `record_serie_b_publication` e
     `serie_b_forecast_by_match`. O `record_serie_b_round` e a Série A não mudam;
   - `tests/unit/test_prospective_serie_b_por_jogo.py`: 12 testes com o fixture sintético;
   - conciliação com o ADR-0024 da main: `serie_b_forecast_by_match` usa a última gravação em `remaining` anterior à
     primeira com placar e marca o jogo `reverted` quando o placar volta. O docstring do gravador diz que a recusa por
     estado repetido não pode falhar o job.
2. **Evidência:** ruff e format limpos; mypy limpo em 117 arquivos; `pytest`: 1928 passed, 6 skipped, 1 deselected
   (`test_supabase_sync`, sem `httpx` local). Com a regra antiga, os 2 testes de placar revertido falham.
3. **Premissas e limitações:**
   - no manifesto da Série B, `round` passa a ser o estado dos dados (jogos encerrados mais 1), não a rodada do
     campeonato;
   - sem horário do pontapé, não há prova de que a gravação veio antes do início do jogo. A garantia que fica é que o
     jogo estava sem placar nos dados da gravação;
   - nada chama a gravação ainda: ligá-la ao publish continua com a pendência 3 do ADR-0018.
4. **Próximo responsável:**
   - o 06 revisa o código contra o ADR-0024, seção 2;
   - a gravação recuada e o detector de persistência (seção 3) ficam para o PR de elegibilidade;
   - o 04 e o 07 ligam `record_serie_b_publication` ao publish quando o repositório privado existir.
5. **Para o Agente 08:** nada.
