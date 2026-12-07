# Índice de hipóteses

Protocolo (dono do produto, 2026-12-05): um notebook reproduzível por hipótese em
`notebooks/hipoteses/H<NNN>_<slug>.ipynb`, com card, versão dos dados, commit e semente, walk-forward sem
vazamento, tabela antes × depois e veredito `APROVADA`, `REJEITADA` ou `PRECISA_REFINO`. Os dados ficam fora do
git (`data/raw/`, `data/silver/`, `data/gold/`). Para reproduzir, refaça a ingestão indicada no notebook com o
mesmo commit e confira os SHA-256 da célula de proveniência. Identificadores de clube ou de jogo da base de
pesquisa não entram nos notebooks (decisão B1).

| ID | Hipótese | Card | Veredito | Notebook |
|---|---|---|---|---|
| H001 | O produtor dos priors entrega SHA-256, `as_of_round`, `availability_status` (`pre_close` × `historical_reconstruction`), `frozen_parameters_provenance` e `eligible_cut_assessment` sem vazamento, e a ESPN (`pickcenter` + `rosters`) pode ser capturada por jogo e mapeada ao `match_key` | [cerebro-operacao#71](https://github.com/VitorBSP/cerebro-operacao/issues/71), [#96](https://github.com/VitorBSP/cerebro-operacao/issues/96) | **PRECISA_REFINO**: C1–C5 passaram (schema 1.3 com 36 testes; hashes divergentes documentados com originais preservados; zero vazamento em 1.140 previsões, 4.559 jogos de treino e 1.110 insumos de rating; R38 publicada antes do jogo = reconstrução até 3e-12 no 1X2; ESPN 10/10 mapeados). Falta captura ESPN `pre_close` real (R1/2027) e regerar a entrega com o schema 1.3 na máquina do dono | [`H001_contrato_priors_e_piloto_espn_prefechamento.ipynb`](H001_contrato_priors_e_piloto_espn_prefechamento.ipynb) |
| H002 | Elo unificado Série A + Série B para promovidos e rebaixados | [cerebro-operacao#88](https://github.com/VitorBSP/cerebro-operacao/issues/88) | **REJEITADA** | [`H002_elo_unificado_serie_a_b.ipynb`](H002_elo_unificado_serie_a_b.ipynb) |
| H003 | Incerteza de força por clube (variância tipo Kalman) para calibrar a faixa de 90% | [cerebro-operacao#87](https://github.com/VitorBSP/cerebro-operacao/issues/87) | **PRECISA_REFINO** | [`H003_incerteza_elo_kalman.ipynb`](H003_incerteza_elo_kalman.ipynb) |
| H003b | Refino do H003: entressafra separada do ruído na temporada e cobertura exigida também nas rodadas 1–12 | [cerebro-operacao#87](https://github.com/VitorBSP/cerebro-operacao/issues/87) | **PRECISA_REFINO** | [`H003b_incerteza_kalman_refino.ipynb`](H003b_incerteza_kalman_refino.ipynb) |
| H004 | Cobertura de `totalShots`/`shotsOnTarget` por time no `summary` da ESPN (2022–2026) | [cerebro-operacao#93](https://github.com/VitorBSP/cerebro-operacao/issues/93) | **REJEITADA** (88,95% em 2025 por zeros falsos; soma por atleta cobre 100%) | [`H004_cobertura_shot_sog_espn.ipynb`](H004_cobertura_shot_sog_espn.ipynb) |
| H004b | Finalizações `SHOT`/`SOG` pela soma por atleta (`rosters`), coerência com placar e aliases | [cerebro-operacao#93](https://github.com/VitorBSP/cerebro-operacao/issues/93) | **PRECISA_REFINO** (100% cobertura 1.900/1.900; alias "Athletico Paranaense" corrigido no PR #35; termos ESPN `[não lido]`) | [`H004b_shot_sog_soma_atletas.ipynb`](H004b_shot_sog_soma_atletas.ipynb) |
| H006 | Calendário de Libertadores, Sul-Americana e Copa do Brasil pela ESPN (2013–2026) como insumo de desgaste e titulares poupados: cobertura, mapeamento, zero vazamento e volume em janela de copa (≤ 3 dias) | [cerebro-operacao#83](https://github.com/VitorBSP/cerebro-operacao/issues/83) | **PRECISA_REFINO** (C1, C3 e C4 passam: 14/14 anos, 0 diferenças em 10.638 clube-jogos, 1.400 jogos em janela em 2013–2025 e 208 clube-jogos pré-mata-mata em 2024–2026; C2(b) falha só pelo homônimo paraguaio "Guaraní"; Série A 100% mapeada) | [`H006_cobertura_calendario_copas.ipynb`](H006_cobertura_calendario_copas.ipynb) |
| H006b | Features de calendário de copas (descanso com teto de 7 dias, copa em ≤ 3 dias, pré-mata-mata) num fator sobre o xG de produção melhoram 1X2, placar, SG e xG, no global e na janela de copa | [cerebro-operacao#83](https://github.com/VitorBSP/cerebro-operacao/issues/83) | **REJEITADA**: só a variante "descanso" passou na validação. No teste 2019–2025, Δ do log loss do placar +0,00010 (IC 95% −0,00060 a +0,00075) e +0,00065 na janela de copa; as variantes com copa ou pré-mata-mata pioram | [`H006b_backtest_calendario_copas.ipynb`](H006b_backtest_calendario_copas.ipynb) |

## H006b — Backtest das features de calendário de copas (2026-12-07)

- **Hipótese**: o calendário de copas do H006 melhora os priors pré-jogo do MitaAI (1X2, placar, SG e xG), no geral
  e nos jogos perto de copa, onde os clubes poupam titulares.
  - Forma: `gols de T = xG_produção(T) · exp(a · f(T) + d · f(adversário))`.
  - `f` combina descanso (`7 − min(dias, 7)`), copa em ≤ 3 dias e pré-mata-mata.
- **Dados e versões**:
  - Série A: `brasileirao_dataset@c12621ae86c9`, gold SHA-256 `2bdcddfd…b431f`, modelo `cmp-elo-ad-0.3.0`.
  - Calendário: tabelas do H006 (ESPN; `cup_appearances.csv` `c124d48e…`, `league_matches.csv` `f52f4b6f…`).
  - O horário de cada jogo da Série A vem da ESPN, ligado por (temporada, mandante, visitante): 5.319 de 5.319
    jogos de 2013–2026, com placares idênticos.
  - Bootstrap pareado por jogo: 2.000 reamostragens, semente 2027.
  - Código: `notebooks/hipoteses/h006b_backtest_calendario.py`.
- **Protocolo** (pré-registrado no commit `1df106a`, antes de rodar):
  - Fator ajustado em dois estágios: Poisson com offset `log xG_produção` e L2 (α = 0,001), só em temporadas ≥ 2013
    e < S. `rho` e a dispersão são os da produção.
  - Em 2013 a variante é igual à produção, então a validação efetiva é 2014–2018.
  - Seleção na validação 2013–2018 pelo log loss do placar exato. Guardas: 1X2 e SG de cada lado com piora ≤ +0,001.
  - Teste 2019–2025 só relatado; 2026 à parte.
  - Sanidades com diferença 0,0: produção recalculada, 2013 e placares futuros embaralhados.
- **Resultado** (escolhido: "descanso"; Δ = variante − produção, IC 95% pareado):

| Período | Subconjunto | n | Placar (log loss) | 1X2 (log loss) | SG casa (log loss) | SG fora (log loss) | xG casa / fora (desvio) |
|---|---|---|---|---|---|---|---|
| Validação 2013–18 | global | 2.279 | −0,00132 (−0,00349 a +0,00092) | +0,00091 | −0,00100 | +0,00001 | −0,00117 / −0,00128 |
| Validação 2013–18 | janela de copa | 585 | −0,00204 (−0,00643 a +0,00223) | +0,00150 | −0,00044 | −0,00067 | −0,00234 / −0,00153 |
| Teste 2019–25 | global | 2.660 | +0,00010 (−0,00060 a +0,00075) | +0,00012 | +0,00036 | −0,00018 | −0,00047 / +0,00068 |
| Teste 2019–25 | janela de copa | 815 | +0,00065 (−0,00058 a +0,00189) | +0,00006 | +0,00043 | −0,00027 | +0,00025 / +0,00096 |
| Teste 2019–25 | pré-mata-mata | 397 | −0,00035 (−0,00189 a +0,00120) | +0,00035 | −0,00027 | −0,00036 | −0,00023 / −0,00044 |
| 2026 | global | 380 | −0,00029 (−0,00175 a +0,00116) | −0,00007 | −0,00010 | −0,00034 | −0,00009 / −0,00047 |
| 2026 | janela de copa | 140 | −0,00083 (−0,00378 a +0,00210) | +0,00003 | −0,00105 | −0,00016 | +0,00095 / −0,00253 |

  Brier do SG no teste global: mandante +0,00016 (IC +0,00001 a +0,00031); visitante −0,00007.

- **Veredito**: **REJEITADA** pela regra pré-registrada: o Δ global do log loss do placar no teste é ≥ 0. A produção
  segue intacta; nenhum arquivo de `src/` mudou.
- **Leitura**:
  1. Na validação, o descanso curto parecia baixar o xG dos dois lados, e mais o do próprio time. A partir de 2019, o
     coeficiente encolhe para perto de zero e muda de sinal (próprio −0,013 em 2015, +0,005 em 2024–2025). O sinal
     não é estável.
  2. Proximidade de copa e pré-mata-mata, como indicadores, pioram o teste em todos os subconjuntos (informativo; por
     exemplo, as três juntas dão +0,0037 no placar na janela de copa). Datas sozinhas não dizem quem vai ser poupado.
  3. O único sinal favorável é pequeno e sem significância (pré-mata-mata no teste, 2026). Não sustenta adoção.
  4. Para o MitaAI, a informação útil é negativa: o calendário de copas, só por datas, não melhora os priors de SG,
     xG nem 1X2. O efeito de titulares poupados, se existe, precisa de escalação (ESPN `rosters`, pré-jogo) e não de
     calendário.
- **O que assumi**:
  - que a base de pesquisa equivale à de publicação (mesma ressalva do H002);
  - que as datas finais da ESPN, com remarcações, representam o calendário conhecido antes da rodada. A ESPN não
    guarda as versões anteriores;
  - que um fator multiplicativo comum (o mesmo para mandante e visitante, empilhados) e o teto de 7 dias
    representam bem o desgaste;
  - que manter `rho` e a dispersão da produção é neutro para a comparação;
  - que o bootstrap por jogo basta. Jogos da mesma rodada são correlacionados, então os IC devem ser um pouco
    estreitos demais; isso não muda um veredito que já é de rejeição.
- **O que não chequei**:
  - estaduais e jogos da Série A antes de 2013. O descanso do começo da temporada fica no teto e o treino de 2014 tem
    só 380 jogos com calendário;
  - outras formas: descanso por faixa, interação com a força do clube ou com a fase da temporada, efeito só no
    próprio ataque, e um teto diferente de 7 dias;
  - escalação e titulares poupados de fato (ESPN `rosters`) e viagem ou altitude das copas;
  - datas da ESPN contra CBF e CONMEBOL (hosts bloqueados) e horários com `time_valid` falso;
  - IC por temporada ou por rodada (bootstrap em bloco).

## H002 — Elo unificado Série A + Série B (2026-12-05)

- **Hipótese**: na virada de temporada, quem sobe para a A entra com
  `média de quem saiu + δ + β · (rating na B − média dos que subiram, na B)` (Elo, ataque e defesa; δ só no Elo),
  em vez de só `média de quem saiu` (produção). A B recebe a mesma regra para quem cai da A.
- **Dados**: Série A `brasileirao_dataset@c12621ae86c9` (pesquisa local, 9.545 jogos 2003–2026, gold SHA-256
  `2bdcddfd…b431f`). Série B `openfootball@f51b2dcf5e0f` (CC0, hashes fixados em
  `data/reference/serie_b_source_pins.json`), 2018–2024 completas e 2025 com 57 de 380 jogos (silver SHA-256
  `2e82a74b…24998`). Modelo `cmp-elo-ad-0.3.0` (A) e `serie-b-0.2.0` (B). Sementes: bootstrap 2027; simulações 7 e
  11 (10.000 cada). Código: `notebooks/hipoteses/h002_elo_unificado.py`.
- **Protocolo**: hiperparâmetros existentes congelados (escolhidos em 2013–2018). **Desvio registrado antes de
  rodar**: como a Série B só existe a partir de 2018, β e δ foram escolhidos na validação **2019–2021** e o teste
  **2022–2025** foi só relatado; 2026 vai à parte (B 2025 incompleta). Treino do modelo de gols com as 10
  temporadas anteriores, features online com o estado da véspera, sanidade: β = 0 e δ = 0 reproduzem as features
  de produção com diferença 0,0 nos 9.545 jogos.
- **Resultado** (log loss 1X2; Brier com ratings fixos, rodada 10):

| Período | Métrica | n | Produção | Melhor da validação (β=0, δ=−50) | Δ |
|---|---|---|---|---|---|
| Validação 2019–21 | log loss recém-chegados R1–10 | 111 | 0,98336 | 0,98215 | −0,00121 |
| Validação 2019–21 | log loss global | 1.140 | 1,02061 | 1,02136 | +0,00075 |
| Teste 2022–25 | log loss recém-chegados R1–10 | 145 | 1,04491 | 1,04614 | +0,00122 |
| Teste 2022–25 | log loss global | 1.520 | 1,02117 | 1,02181 | +0,00064 |
| 2026 (B 2025 incompleta) | log loss recém-chegados R1–10 | 37 | 1,07371 | 1,07507 | +0,00136 |
| Validação 2019–21 | Brier rebaixamento R10 | 3 temp. × 2 sementes | 0,11280 | 0,11764 | +0,00485 |
| Teste 2022–25 | Brier rebaixamento R10 | 4 temp. × 2 sementes | 0,13357 | 0,13458 | +0,00101 |

  Escolhido pela regra de parcimônia: β = 0, δ = −25. No teste, piorou os recém-chegados em +0,00055 (IC 95%
  pareado −0,0022 a +0,0033) e o global em +0,00034.
- **Leitura**:
  1. **A informação da Série B não ajudou.** Na validação, todo β > 0 piorou os recém-chegados, de forma monótona
     (β = 1 com δ = 0: +0,0064). Saber quem foi campeão ou 4º da B não melhorou a previsão dos jogos deles na A.
  2. O único sinal foi de **nível** (δ < 0, recém-chegados um pouco mais fracos que a média de quem caiu). Ele
     apareceu na validação, inverteu no teste e piorou o Brier de rebaixamento nos dois períodos. É ruído de
     amostra pequena (cerca de 35 jogos por temporada).
- **Veredito**: **REJEITADA** pela regra fixada antes do teste. A produção segue intacta: nenhum arquivo de
  `src/` mudou.
- **Impacto no MitaAI (#81, cold-start R1–R5)**: nenhum. O contrato de `duckai-match-priors` não muda e não há
  prior novo a publicar. A informação útil para o #81 é negativa: o Elo da B, levado para a A dessa forma, não
  melhora as rodadas iniciais. O cold-start do MitaAI deve partir das probabilidades do Ainda Dá como estão.
- **O que assumi**:
  - que `brasileirao_dataset@c12621a` equivale à fonte de publicação para 2003–2025. A conferência registrada no
    catálogo mostra 2003–2023 idênticos; 2024–2026 não foram conferidos nesta execução. O log loss global de teste
    2019–2025 da linha de base aqui (1,0209) difere um pouco do publicado (1,0213, Kaggle v18 + football-data);
  - que a forma da regra (deslocamento relativo à média dos que subiram, mesmo β para Elo e ataque/defesa, Série B
    com os parâmetros `serie-b-0.2.0`) representa bem a ideia de "Elo unificado". Sem jogos entre divisões, a
    diferença de nível entre A e B não é identificável pelos dados, por isso ficou como δ;
  - que rodadas 1–10 e "recém-chegado = não estava na A no ano anterior" capturam o efeito procurado;
  - que 2 sementes × 10.000 simulações bastam para comparar o Brier, com números aleatórios comuns entre as
    configurações.
- **O que não chequei**:
  - variantes de forma: β separado para Elo e para ataque/defesa, um K maior para recém-chegados nas primeiras
    rodadas, uso de mais de uma temporada da B, regressão diferente para quem sobe;
  - o lado da Série B (previsão dos rebaixados da A dentro da B). A regra foi aplicada, mas não foi avaliada;
  - 2026 com a Série B 2025 completa (Wikipédia bloqueada nesta sessão);
  - os jogos dos recém-chegados depois da rodada 10 e o Brier de rebaixamento em outras rodadas;
  - mais sementes no Brier e a sensibilidade à grade (δ além de ±50, β entre 0 e 0,25).

## H003 — Incerteza de força por clube, variância tipo Kalman (2026-12-06)

- **Hipótese**: cada clube recebe uma força latente `s_i ~ N(0, P_i)`, fixa na temporada simulada (escala log dos
  gols), com `P ← P + q²` na entressafra (recém-chegado `P ← k · (q² + média da liga)`) e `P ← 1/(1/P + 1/r²)` a
  cada jogo encerrado. Objetivo: levar a cobertura do intervalo de 90% dos pontos a 88%–92% sem piorar o log loss
  de posição em mais de 0,001.
- **Dados e versões**: `brasileirao_dataset@c12621ae86c9` (pesquisa local, gold SHA-256 `2bdcddfd…b431f`),
  modelo `cmp-elo-ad-0.3.0` (ratings fixos, dispersão de gols), regras de 2026 como molde, 2.000 simulações por
  checkpoint, sementes 7 (todas as configurações, números aleatórios comuns) e 11 (conferência no teste). Grade e
  critério pré-registrados no commit `4e5da81`, antes da execução. Código: `notebooks/hipoteses/h003_incerteza_kalman.py`.
- **Protocolo**: checkpoints em **todas** as rodadas 1–37; escolha na validação 2013–2018 (222 checkpoints),
  teste 2019–2025 só relatado (259), 2026 à parte (37). Sanidades: estados idênticos aos de `build_state_as_of`
  (diferença 0,0); variância zero e desvio constante idênticos à produção (posições e pontos iguais).
- **Escolhido na validação** (faixa 88–92% e menor log loss): q = 0,06, r = 0,25, k = 1 (desvio médio 0,046 na
  escala log dos gols, cerca de 0,08 no começo da temporada e 0,06 no fim).

| Período | Métrica | Produção | Escolhido | Δ |
|---|---|---|---|---|
| Validação 2013–18 | cobertura IC 90% | 86,24% | 88,11% | +1,87 p.p. |
| Validação 2013–18 | log loss de posição | 2,2173 | 2,2104 | −0,0069 |
| Teste 2019–25 (s7) | cobertura IC 90% | 82,95% | 84,27% | +1,32 p.p. |
| Teste 2019–25 (s7) | log loss de posição | 2,1780 | 2,1617 | −0,0163 |
| Teste 2019–25 (s7) | Brier título / G4 / rebaixamento | 0,0267 / 0,0695 / 0,0908 | 0,0267 / 0,0693 / 0,0900 | −0,0001 / −0,0003 / −0,0007 |
| Teste 2019–25 (s11) | cobertura / log loss de posição | 83,03% / 2,1772 | 84,31% / 2,1664 | +1,28 p.p. / −0,0109 |
| 2026 (s7) | cobertura / log loss de posição | 82,84% / 2,2515 | 84,59% / 2,2358 | +1,75 p.p. / −0,0156 |
| Teste, rodadas 1–12 | cobertura | 77,98% | 80,24% | +2,26 p.p. |
| Teste, rodadas 26–37 | cobertura | 90,54% | 90,95% | +0,41 p.p. |

- **Veredito**: **PRECISA_REFINO** pela regra pré-registrada. Tudo melhora no teste (cobertura, log loss de
  posição, os três Brier, nas duas sementes e em 2026), mas a cobertura do teste (84,3%) não entra na faixa de
  88–92%. A produção segue intacta: nenhum arquivo de `src/` mudou.
- **Leitura**:
  1. Pela primeira vez, uma incerteza extra **melhora** o log loss de posição na validação (−0,007; com o desvio
     único, todas as variantes pioravam). O desvio que diminui com os jogos é o que faz a diferença.
  2. A validação preferiu variância que encolhe rápido (r = 0,25). Na grade inteira do teste (informativa, não
     decide nada), as configurações com r = 1 (incerteza que encolhe devagar) entram na faixa (88%–90%) com log
     loss ainda melhor (2,142–2,145). É o mesmo padrão já visto: 2019–2025 é menos previsível que 2013–2018.
  3. A falta de cobertura está no começo da temporada (78%–80% nas rodadas 1–12); no fim, ela já fica em ~91%.
- **Refino sugerido** (critério a pré-registrar antes de rodar de novo): escolher r e q numa validação mais
  recente (por exemplo, origem móvel com todas as rodadas, que agora tem amostra para isso), ou uma restrição
  de cobertura por fase da temporada, ou um r próprio para a entressafra. Escolher r = 1 olhando o teste
  violaria o protocolo.
- **O que assumi**:
  - que a base de pesquisa equivale à de publicação (as métricas de produção aqui, 82,95% e 2,1780 no teste com
    todas as rodadas, ficam perto das publicadas com 3 checkpoints: 83,1% e 2,2411; os checkpoints diferem);
  - que a força latente na escala log dos gols, fixa na temporada simulada, representa o erro do rating (a mesma
    hipótese do `strength_sd` já existente) e que a recursão usa a contagem de jogos, não os resultados;
  - que 2.000 simulações por checkpoint bastam, porque a média sobre 222 e 259 checkpoints com números aleatórios
    comuns reduz o ruído (a semente 11 confirma o sinal no teste);
  - que as regras de 2026 servem de molde para todas as temporadas (como no backtest de produção).
- **O que não chequei**:
  - a combinação com ratings dinâmicos na simulação (a produção usa fixos);
  - um intervalo de confiança formal entre temporadas (reamostragem por temporada) para o ganho de log loss;
  - o efeito da incerteza sobre as vagas continentais e a Sul-Americana (só título, G4 e rebaixamento);
  - as outras competições (Série B, ligas europeias), onde a cobertura também fica abaixo de 90%;
  - o custo em produção (tempo de simulação com a incerteza por clube): não medido.

## H003b — Refino do H003: entressafra × ruído na temporada (2026-12-06)

- **Hipótese**: variância da força latente por clube com três parâmetros: `s_off` (somado na entressafra; recém-chegado
  recebe `s_off² + média da liga`), `r` (ruído de cada jogo, que reduz `P`) e `q_round` (ruído somado depois de cada
  jogo: a força real também muda na temporada). `q_round = 0` reproduz o H003; `s_off = q_round = 0`, a produção.
- **Critério novo** (pré-registrado no commit `8236996`, antes da execução): seleção na validação 2013–2018 exigindo
  cobertura em 88–92% **no geral e nas rodadas 1–12**; para `APROVADA` no teste, cobertura geral em 88–92% nas
  sementes 7 e 11, rodadas 1–12 em 85–95%, log loss de posição e Brier sem piora > 0,001.
- **Dados e protocolo**: os mesmos do H003 (base de pesquisa, 2.000 simulações por checkpoint, todas as rodadas 1–37,
  sementes 7 e 11). Grade: `s_off` ∈ {0,06; 0,08; 0,10; 0,12} × `r` ∈ {0,25; 0,5; 1} × `q_round` ∈ {0; 0,01; 0,02}.
  Sanidades: estados idênticos a `build_state_as_of`; variância zero idêntica à produção; `q_round = 0` igual ao H003
  (diferença < 1e-12). Código: `notebooks/hipoteses/h003b_incerteza_kalman_refino.py`.
- **Escolhido na validação** (8 configurações na faixa estrita; menor log loss): `s_off` = 0,08, `r` = 0,5,
  `q_round` = 0,01 (desvio médio 0,089).

| Período | Métrica | Produção | H003 | H003b |
|---|---|---|---|---|
| Validação 2013–18 | cobertura IC 90% (geral / rodadas 1–12) | 86,2% / 79,0% | 88,1% / 83,0% | 91,1% / 88,8% |
| Validação 2013–18 | log loss de posição | 2,2173 | 2,2104 | 2,2099 |
| Teste 2019–25 (s7) | cobertura IC 90% (geral / rodadas 1–12) | 82,95% / 77,98% | 84,27% / 80,24% | **87,34% / 84,52%** |
| Teste 2019–25 (s7) | log loss de posição | 2,1780 | 2,1617 | **2,1464** (−0,0316) |
| Teste 2019–25 (s7) | Brier título / G4 / rebaixamento | 0,0267 / 0,0695 / 0,0908 | 0,0267 / 0,0693 / 0,0900 | 0,0266 / 0,0690 / 0,0889 |
| Teste 2019–25 (s11) | cobertura geral / log loss de posição | 83,03% / 2,1772 | 84,31% / 2,1664 | 87,32% / 2,1469 |
| 2026 (s7) | cobertura (geral / rodadas 1–12) / log loss | 82,8% / 78,3% / 2,2515 | 84,6% / 83,3% / 2,2358 | 86,9% / 87,9% / 2,2191 |
| Teste, rodadas 13–25 | cobertura | 80,6% | 81,8% | 86,2% |
| Teste, rodadas 26–37 | cobertura | 90,5% | 91,0% | 91,4% |

- **Veredito**: **PRECISA_REFINO** pela regra pré-registrada. No teste, a cobertura geral ficou em 87,3% (faixa:
  88%–92%) e a das rodadas 1–12 em 84,5% (faixa: 85%–95%), as duas logo abaixo do limite. Todas as outras métricas
  melhoram em relação à produção e ao H003, nas duas sementes. Em 2026, o Brier de G4 e de rebaixamento piora
  +0,0005 e +0,0004, abaixo da tolerância. A produção segue intacta (nada em `src/`).
- **Leitura**:
  1. O ruído durante a temporada (`q_round`) resolve boa parte da falta de cobertura do meio da temporada (rodadas
     13–25: 80,6% → 86,2%) e da fase inicial (78,0% → 84,5%), e o log loss de posição cai o dobro do H003.
  2. O que falta parece ser mudança entre períodos, não forma do modelo: na validação o escolhido cobre 91%. Na grade
     do teste (informativa), as variantes com `r` = 1 e `s_off` ≥ 0,10 ficam na faixa estrita, mas na validação
     passam de 92% ou pioram o log loss.
- **Caminhos** (decisão do dono, com critério pré-registrado):
  - adotar o H003b como melhoria mesmo fora da faixa, porque ele é estritamente melhor que a produção em todas as
    métricas do teste. Seria uma decisão registrada como tal, com confirmação prospectiva em 2027 pelo registro
    do ADR-0018 (registro prospectivo, renumerado de 0017);
  - ou um H003c com validação mais recente (por exemplo 2016–2021, teste 2022–2026), aceitando menos temporadas de
    teste.
- **O que assumi**: o mesmo do H003 (base de pesquisa equivalente à de publicação; força latente na escala log dos
  gols, fixa na temporada simulada; 2.000 simulações por checkpoint com números aleatórios comuns; regras de 2026
  como molde). E também que um `q_round` por jogo, igual para todos os clubes, representa bem a mudança de força
  na temporada.
- **O que não chequei**: ratings dinâmicos na simulação; IC entre temporadas; vagas continentais e Sul-Americana;
  Série B e ligas europeias; custo de tempo em produção (só seria medido se aprovada); sensibilidade à grade
  (`q_round` entre 0,01 e 0,02; `r` entre 0,5 e 1).
