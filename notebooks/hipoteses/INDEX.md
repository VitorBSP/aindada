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
| H005 | Médias com decaimento de `SHOT`/`SOG` feitas e sofridas (soma por atleta da ESPN, até a véspera) no modelo de gols | [cerebro-operacao#93](https://github.com/VitorBSP/cerebro-operacao/issues/93) | **REJEITADA** pela regra pré-registrada (desempate levou à variante sem ganho); sinal informativo forte em SOG com meia-vida 5 (teste 1X2 −0,0024, IC inteiro abaixo de 0) → propõe H005b | [`H005_xg_proxy_shot_sog.ipynb`](H005_xg_proxy_shot_sog.ipynb) |
| H005b | `SOG` feito e sofrido (soma por atleta da ESPN, meias-vidas próprias) no modelo de gols, medido em 1X2, placar, clean sheet e xG para os priors do Cartola | [cerebro-operacao#93](https://github.com/VitorBSP/cerebro-operacao/issues/93) | **APROVADA** (`h_for` = 3, `h_against` = 8; teste 1X2 −0,0024 com IC abaixo de 0; SG casa e fora melhores). Diagnóstico: SG em casa ainda 1,9 p.p. acima do observado no teste (precisa de ajuste). `src/` intacto até a revisão do dono | [`H005b_sog_para_cartola.ipynb`](H005b_sog_para_cartola.ipynb) |
| H007 | Mando variável por período (médias da liga com decaimento), por clube (com encolhimento) e no Elo (20/35), sobre o modelo com SOG (3, 8), para corrigir o SG do mandante | [cerebro-operacao#92](https://github.com/VitorBSP/cerebro-operacao/issues/92) | **REJEITADA**: nenhuma das 21 variantes ganhou mais de 0,001 na soma do log loss do SG na validação (melhor −0,0002); no teste, o viés do SG do mandante cai no máximo 0,5 p.p. | [`H007_mando_variavel_sg.ipynb`](H007_mando_variavel_sg.ipynb) |
| H008 | Variância por clube do H003b (Kalman) na Premier League, LaLiga e Série B; e H003b com ratings dinâmicos na simulação da Série A | [cerebro-operacao#87](https://github.com/VitorBSP/cerebro-operacao/issues/87) | **REJEITADA** nas quatro frentes: PL, LaLiga e Série B não passam a regra de validação contra a configuração atual; na Série A, dinâmico + Kalman piora o log loss de posição na validação (+0,0138) e passa do IC 90% (94,4%) | [`H008_kalman_ligas_e_dinamico.ipynb`](H008_kalman_ligas_e_dinamico.ipynb) |
| H009 | Sondagem: o `summary` da ESPN (`bra.1`) traz o tipo e o local de cada finalização, com cobertura em 2018–2026, para um xG próprio acima do `SOG` | sem card (pedido direto do dono, 2026-12-07) | **VIÁVEL**: 80 jogos (20 por temporada em 2018, 2022, 2024 e 2026), todos com finalizações no `commentary`; commentary ÷ boxscore de 0,943 a 0,991; dentro ou fora da área pelo texto em ≥ 99,6%; parte do corpo em ≥ 99,3%. As coordenadas mudam de escala no meio de 2026 | [`H009_sondagem_xg_proprio_espn.ipynb`](H009_sondagem_xg_proprio_espn.ipynb) |

## H009 — Sondagem de dados de finalização na ESPN para xG próprio (2026-12-07)

- **Pergunta**: o `summary` da ESPN (`bra.1`) tem dados por finalização (tipo, zona, parte do corpo, pênalti,
  coordenadas) com cobertura em 2018–2026?
- **Amostra**: 20 jogos encerrados por temporada (2018, 2022, 2024 e 2026), sorteados com semente 2027.
  - 2022, 2024 e 2026 vieram do cache do H004b.
  - 2018 exigiu 20 requisições novas, todas com HTTP 200.
  - O hash combinado dos 80 JSON está no notebook. Nada de `src/` mudou.
- **Onde estão os dados**: em `commentary[].play`, no texto da Opta, por exemplo "right footed shot from the centre
  of the box is saved… Assisted by…". `plays` e `shots` não existem no JSON. `keyEvents` só traz gols, cartões e
  substituições.
  - O tipo do lance distingue: chute para fora, no alvo, bloqueado, na trave, gol, gol de cabeça, gol de voleio, gol
    de falta e pênalti (convertido, perdido ou defendido).
  - O texto dá:
    - a zona: pequena área; centro, esquerda ou direita da área; muito perto; ângulo difícil; fora da área; mais de
      N jardas;
    - a parte do corpo: pé direito, pé esquerdo ou cabeça;
    - a origem: escanteio, falta ou contra-ataque;
    - se houve assistência.
  - `fieldPositionX/Y` trazem coordenadas em 94% a 100% das finalizações.
- **Resultado** (critério fixado antes das tabelas, depois de uma olhada exploratória):

| Temporada | Finalizações/jogo | Commentary ÷ boxscore | Dentro/fora da área | Parte do corpo | Cabeçadas | Pênaltis | Com coordenadas |
|---|---|---|---|---|---|---|---|
| 2018 | 23,8 | 0,943 | 99,8% | 99,8% | 89 | 6 | 93,9% |
| 2022 | 25,4 | 0,973 | 100,0% | 99,8% | 100 | 6 | 96,3% |
| 2024 | 27,4 | 0,979 | 99,8% | 99,5% | 110 | 1 | 96,7% |
| 2026 | 27,4 | 0,991 | 99,6% | 99,3% | 104 | 3 | 99,6% |

- **Veredito**: **VIÁVEL** para abrir a hipótese de xG próprio. Os 4 critérios passaram nas 4 temporadas.
- **Ressalvas para a hipótese**:
  1. As coordenadas trocam de escala em 2026. Até 24/05 vêm em 0–1 (x parece a distância à linha de fundo atacada
     sobre meio campo). De 09/08 em diante vêm em 0–100, no padrão Opta. Pelas medianas por zona, a conversão parece
     ser `x_0–1 ≈ (100 − x_0–100)/50` e `y_0–1 ≈ y_0–100/100`, mas isso é inferido, não documentado. Um modelo com
     coordenadas precisa normalizar e validar essa conversão. Um modelo só com a zona do texto não depende dela.
  2. Em 2018 o `commentary` tem 5,7% menos finalizações que o boxscore (0,943). O xG por jogo ficaria um pouco
     abaixo nessa temporada, e a hipótese deve medir e corrigir isso.
  3. O alvo do treino (gol ou não) está no próprio lance. O xG só pode ser usado como feature pré-jogo
     (média móvel dos jogos anteriores), nunca do jogo previsto.
- **O que assumi**:
  - que 20 jogos por temporada representam a temporada inteira. O padrão foi uniforme nas 80 partidas;
  - que o texto da Opta mantém o mesmo vocabulário em todos os anos (as zonas classificadas passam de 99% em todos);
  - que a soma por atleta do boxscore (H004b) é a referência certa de finalizações;
  - que os termos da ESPN permitem esse uso interno. Eles estão `[não lido]`; vale a decisão do dono de 2026-12-07.
- **O que não chequei**:
  - as temporadas 2019–2021, 2023 e 2025, e jogos fora da amostra;
  - se o `commentary` vem completo em todos os jogos: só o total por jogo foi comparado ao boxscore, não lance a
    lance;
  - a conversão entre as duas escalas de coordenadas, nem o lado do campo (se x muda com o tempo de jogo);
  - a qualidade de um xG treinado com esses dados contra o `SOG (3, 8)` atual: isso é a próxima hipótese;
  - o custo de coletar as 380 partidas por temporada de 2018 a 2026 (cerca de 3.400 requisições espaçadas).
| H010a | Dataset de finalizações do `commentary` da ESPN (bra.1, 2018–2026) para xG próprio: extração, normalização das coordenadas e conferência com o boxscore e com o placar oficial | sem card (pedido do dono, 2026-12-08; sequência do H009) | **APROVADO**: 86.874 finalizações em 3.419 jogos (100% com `summary`); commentary ÷ boxscore de 0,938 a 0,990; gols = placar oficial em 98,9% a 100% dos jogos por temporada; distância mediana por zona igual nas duas escalas (diferença ≤ 0,7 m); nenhuma troca de lado entre os tempos | [`H010a_dataset_chutes_xg_espn.ipynb`](H010a_dataset_chutes_xg_espn.ipynb) |

## H010a — Dataset de finalizações da ESPN para xG próprio (2026-12-08)

- **Coleta**:
  - Antes de baixar: 1.960 dos 3.419 jogos encerrados de 2018–2026 já estavam no cache (2022–2026 completos, mais 60
    de 2018–2021).
  - Novas: 1.459 requisições espaçadas (1,2 s), uma por jogo, todas com HTTP 200; nenhuma recusa.
  - O log da primeira execução foi perdido em 77 requisições: elas foram registradas pelo horário e pelo hash do
    arquivo (`captures_h010a.csv`, fora do Git).
- **Tabelas** (fora do Git, em `data/raw/espn_shots/tables/`):
  - `shots_commentary_2018_2026.parquet`: 86.874 finalizações, SHA-256 `b90ea1b0…`. Colunas: `season`, `match_key`,
    `event_id`, `period`, `minute`, `team_side`, `is_goal`, `shot_type`, `zone`, `inside_box`, `body_part`, `origin`,
    `is_penalty`, `has_assist`, `raw_x`, `raw_y`, `coord_scale`, `norm_x`, `norm_y`, `distance_to_goal` (m) e
    `shot_angle` (graus).
  - `games_commentary_2018_2026.parquet`: por jogo, a contagem do commentary, do boxscore e o placar oficial,
    SHA-256 `d9bdbf2e…`.
  - Gol contra fica fora da tabela de finalizações e só entra na conferência dos gols.
- **Coordenadas**:
  - A troca de escala aconteceu em **31/05/2026**. A escala 0–1 vai de 28/01 a 31/05 (4.531 finalizações); a 0–100,
    de 31/05 a 03/12 (6.009). As temporadas de 2018 a 2025 estão todas em 0–1.
  - Conversão validada: `norm_x = 100 − 50·x₀₋₁` e `norm_y = 100 − 100·y₀₋₁`. O y da escala 0–1 é espelhado.
    - Lado do texto "left": mediana de `norm_y` 67,3 (0–1) e 67,2 (0–100). Lado "right": 33,0 e 32,7.
    - Distância mediana por zona: diferença de 0,0 m (pênalti) a 0,7 m (longa distância).
  - O lado do campo **não muda** entre os tempos. As coordenadas já vêm no sentido do ataque: só 0,11% a 0,12% das
    finalizações ficam no campo de defesa, contra 0% na escala 0–1.
  - Distância e ângulo usam campo de 105 × 68 m e gol de 7,32 m. O pênalti fica a 12,08 m, e não a 11 m: a escala x
    da Opta não é métrica.
- **Conferência por jogo** (taxas por temporada):

| Temporada | Finalizações/jogo | Commentary ÷ boxscore | Jogos com razão < 0,8 | Gols = placar oficial | Com coordenadas |
|---|---|---|---|---|---|
| 2018 | 23,7 | 0,938 | 32 | 99,7% | 95,0% |
| 2019 | 26,2 | 0,964 | 1 | 98,9% | 100,0% |
| 2020 | 24,5 | 0,964 | 1 | 100,0% | 100,0% |
| 2021 | 24,2 | 0,956 | 4 | 99,7% | 96,9% |
| 2022 | 25,8 | 0,968 | 0 | 99,7% | 96,4% |
| 2023 | 25,5 | 0,961 | 1 | 100,0% | 96,2% |
| 2024 | 25,7 | 0,966 | 2 | 100,0% | 96,7% |
| 2025 | 25,3 | 0,972 | 0 | 99,7% | 97,9% |
| 2026 | 27,8 | 0,990 | 0 | 100,0% | 99,6% |

  - 8 jogos têm gols diferentes do placar oficial. Em 3, faltam gols no commentary; em 5, sobram (4 deles em 2019,
    provável gol anulado pelo VAR e registrado como gol, hipótese não conferida).
  - O placar da ESPN é igual ao oficial nos 3.419 jogos.
  - O `commentary` registra de 1% a 6% menos finalizações que o boxscore em todas as temporadas.
- **Veredito**: **APROVADO** pelo critério pré-registrado no commit `269103f`, antes das tabelas finais. Os 5 itens
  passam.
- **Para o H010b (treino do xG)**:
  1. Excluir ou marcar os 8 jogos com gols divergentes e os jogos com commentary ÷ boxscore < 0,8 (32 em 2018).
  2. O vocabulário da Opta muda ao longo dos anos. `Goal - Volley` só aparece a partir de 2020. A falta direta cai de
     111 (2018) para cerca de 40 (2019–2024) e sobe para cerca de 150 em 2025–2026. Usar `is_goal` como alvo e não
     usar `shot_type` como feature.
  3. 1% a 5% das finalizações não têm coordenadas (2018, 2021–2025). Para elas, a zona do texto serve de fallback.
  4. O treino só usa finalizações de jogos anteriores à data prevista. O xG entra no modelo como média móvel
     pré-jogo.
- **O que assumi**:
  - que o placar da base de pesquisa (`brasileirao_dataset@c12621a`) é o placar oficial;
  - que o boxscore somado por atleta (H004b) é a referência de finalizações. O commentary fica sempre um pouco
    abaixo dele; não sei qual dos dois está certo lance a lance;
  - que "following a corner" e "set piece" descrevem a origem da jogada, mesmo quando aparecem na assistência ("with a
    cross following a corner");
  - que um campo de 105 × 68 m serve para converter as coordenadas em metros.
- **O que não chequei**:
  - a conferência lance a lance contra outra fonte de eventos (não há fonte livre e aberta para isso);
  - por que o commentary tem menos finalizações que o boxscore (lances sem texto? chutes bloqueados contados de forma
    diferente?);
  - os 8 jogos com gols divergentes, um a um;
  - o único jogo com as duas escalas no mesmo `summary` (conferido depois da execução: 1 jogo). A conversão vale por
    finalização, então ele fica correto, mas a causa não foi vista.
  - termos da ESPN `[não lido]`; vale a decisão do dono de 2026-12-07.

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

## H005 — Proxy de xG por finalizações SHOT/SOG da ESPN (2026-12-07)

- **Hipótese**: acrescentar ao modelo de gols (Elo + ataque/defesa) o log da média com decaimento (meia-vida `h` jogos)
  de finalizações (`SHOT`) e finalizações no alvo (`SOG`) feitas e sofridas, pela soma por atleta do `summary` da ESPN,
  só com jogos de datas anteriores, melhora o log loss do placar exato e do 1X2.
- **Governança**: uso da ESPN autorizado pelo dono em 2026-12-07 só para pesquisa e cálculo interno, sem
  redistribuição (`catalog.md`). Dados brutos em `data/raw/espn_shots/` (fora do Git). O notebook só traz agregados e
  não tem identificadores de clube (decisão B1).
- **Dados**: 6.458 eventos da ESPN de 2010 a 2026 (6.458 requisições de `summary`, com cache e 1,2 s entre elas),
  todos casados com o gold (`brasileirao_dataset@c12621a`). Leitura presente em 97,4%–100% dos jogos por temporada;
  as 48 leituras ausentes ficaram nulas (nunca 0). Antes de 2010 a ESPN não traz estatística por atleta.
- **Pré-registro**: commit `8a3eae8` (grade e critério), emendas `cd7972b` (casamento a até 30 dias e aliases de
  nomes antigos), `a8bc31f` (alias) e `d9c14c5` (governança), todas antes de qualquer resultado.
- **Protocolo**: grade {SOG, SHOT, SHOT+SOG} × meia-vida {5, 10, 20, 40}; escolha na validação 2013–2018, teste
  2019–2025 relatado, 2026 à parte. Treino das variantes em max(S − 10, 2011) a S − 1 (2010 aquece as médias),
  comparado com a linha de base na mesma janela e com a produção. Sanidades: o walk-forward reproduz a produção
  (diferença 0,0; teste 1,02093 / 2,73443); features idênticas recalculadas com o gold truncado na data de 25 jogos;
  0,23% dos jogos com feature nula imputada pela média do treino.

| Período | Métrica | Produção | Linha de base (mesma janela) | SOG, h = 5 (melhor da validação) |
|---|---|---|---|---|
| Validação 2013–18 | log loss 1X2 / placar | 1,01303 / 2,72375 | 1,01429 / 2,72122 | 1,01325 / 2,71992 |
| Teste 2019–25 | log loss 1X2 / placar | 1,02093 / 2,73443 | 1,02093 / 2,73445 | **1,01857 / 2,73189** |
| 2026 | log loss 1X2 / placar | 1,00851 / 2,80110 | 1,00851 / 2,80110 | 1,00494 / 2,79848 |
| Teste, diferença pareada vs produção | 1X2 / placar (IC 95%) | — | — | −0,0024 (−0,0039 a −0,0007) / −0,0025 (−0,0056 a +0,0003) |

- **Veredito**: **REJEITADA** pela regra pré-registrada. Na validação, a melhor variante (SOG, h = 5) ganhou 0,0013 no
  placar e 0,0010 no 1X2 contra a linha de base da mesma janela. Mas o desempate pré-registrado manda ficar com o "mais
  simples" entre os candidatos a até 0,001 do melhor, preferindo o maior `h`: ficou SOG com h = 10, que só ganha
  0,0006 / 0,0003 e cai na parcimônia. A seleção voltou à linha de base. `src/` não muda.
- **Leitura (informativa, não decide nada)**:
  1. A regra tem um defeito de desenho: o desempate por simplicidade e a exigência de ganho > 0,001 sobre a linha de
     base podem descartar uma variante que, sozinha, passa nos dois critérios. Está registrado para não repetir.
  2. O sinal é real no 1X2: no teste, SOG com h = 5 melhora 0,0024 contra a produção, com IC 95% pareado inteiro abaixo
     de 0, e também melhora em 2026. No placar exato, o ganho de 0,0025 tem IC que cruza 0.
  3. Meias-vidas curtas são melhores e h = 5 está na borda da grade: o ótimo pode estar abaixo de 5.
- **Proposta H005b** (a pré-registrar antes de rodar): meia-vida ∈ {2, 3, 5, 8}, só SOG e SHOT+SOG, desempate pelo
  **menor log loss** (sem preferência por `h`), parcimônia aplicada ao próprio melhor, e uma nova janela de teste (por
  exemplo, origem móvel 2022–2026) para não reutilizar o teste 2019–2025 já visto.
- **O que assumi**:
  - que a soma de `SHOT`/`SOG` por atleta da ESPN mede as finalizações de forma consistente de 2010 a 2026 (o H004b só
    conferiu a coerência com o placar em 2022–2026);
  - que a base de pesquisa equivale à de publicação;
  - que carregar as médias entre temporadas (sem zerar) é o tratamento certo para o primeiro jogo da temporada;
  - que imputar a média do treino nos 0,23% de jogos sem histórico não enviesa o resultado.
- **O que não chequei**:
  - meias-vidas abaixo de 5 e outras formas da variável (razão SOG/SHOT, finalizações contra a força do adversário);
  - o efeito na simulação da temporada (só partidas);
  - a captura pré-fechamento da ESPN no dia do jogo (a produção precisaria dela para prever a rodada seguinte);
  - a coerência dos dados da ESPN antes de 2022.

## H005b — SOG da ESPN para os priors do Cartola: 1X2, placar, clean sheet e xG (2026-12-07)

- **Hipótese**: o log da média com decaimento de `SOG` **feito** (meia-vida `h_for`) e **sofrido** (meia-vida
  `h_against`), pela soma por atleta da ESPN e só com jogos de datas anteriores, melhora o modelo de gols no 1X2 e no
  placar sem piorar o clean sheet (SG).
- **Correção do H005**: todas as meias-vidas têm a mesma complexidade (os mesmos 4 coeficientes); a parcimônia é
  aplicada só contra a linha de base. Pré-registro: commit `06cb5d2`, antes de rodar.
- **Dados e protocolo**: os do H005 (6.458 eventos da ESPN 2010–2026, todos casados; uso autorizado pelo dono só para
  pesquisa e cálculo interno; dados brutos fora do Git; notebook sem identificadores de clube). Grade `h_for` ×
  `h_against` ∈ {3, 5, 8, 12}²; escolha na validação 2013–2018; teste 2019–2025; 2026 à parte. Sanidades: o
  walk-forward reproduz a produção (diferença 0,0) e as features são idênticas com o gold truncado na data do jogo (25
  jogos × 2 meias-vidas, diferença 0,0). **Ressalva**: o teste 2019–2025 e 2026 já tinham sido vistos no H005 para
  `SOG` com h = 5; a confirmação limpa é a prospectiva (registro de 2027, ADR-0017).
- **Escolhido** (menor log loss do placar na validação; todas as 16 variantes eram elegíveis): `h_for` = 3,
  `h_against` = 8. Na validação, contra a linha de base da mesma janela: placar −0,0017, 1X2 −0,0011, SG casa −0,0012,
  SG fora −0,0005.

| Período | Métrica | Produção | SOG (3, 8) | Δ |
|---|---|---|---|---|
| Validação 2013–18 | log loss 1X2 / placar exato | 1,01303 / 2,72375 | 1,01320 / 2,71953 | +0,0002 / −0,0042 |
| Validação 2013–18 | SG casa: Brier / log loss | 0,23793 / 0,66850 | 0,23764 / 0,66799 | −0,0003 / −0,0005 |
| Validação 2013–18 | SG fora: Brier / log loss | 0,17150 / 0,52469 | 0,17117 / 0,52375 | −0,0003 / −0,0009 |
| Validação 2013–18 | xG casa / fora: média prevista × observada | 1,518 / 0,967 × 1,434 / 0,916 | 1,444 / 0,931 × 1,434 / 0,916 | viés −0,074 / −0,036 |
| **Teste 2019–25** | log loss 1X2 / placar exato | 1,02093 / 2,73443 | **1,01855 / 2,73205** | **−0,0024 / −0,0024** |
| Teste 2019–25 | IC 95% pareado vs produção: 1X2 / placar | — | −0,0041 a −0,0007 / −0,0055 a +0,0007 | — |
| Teste 2019–25 | SG casa: Brier / log loss (IC do log loss) | 0,22803 / 0,64797 | 0,22780 / 0,64750 (−0,0017 a +0,0008) | −0,0002 / −0,0005 |
| Teste 2019–25 | SG fora: Brier / log loss (IC do log loss) | 0,17368 / 0,52711 | 0,17310 / 0,52591 (−0,0028 a +0,0004) | −0,0006 / −0,0012 |
| Teste 2019–25 | SG casa: previsto × observado (erro de calibração) | 37,35% × 35,98% (2,07 p.p.) | 37,85% × 35,98% (1,99 p.p.) | — |
| Teste 2019–25 | SG fora: previsto × observado (erro de calibração) | 23,87% × 23,35% (1,56 p.p.) | 24,19% × 23,35% (0,84 p.p.) | — |
| Teste 2019–25 | xG casa: média prevista × observada / RMSE / desvio | 1,414 × 1,403 / 1,1166 / 1,0416 | 1,402 × 1,403 / 1,1141 / 1,0374 | melhor |
| Teste 2019–25 | xG fora: média prevista × observada / RMSE / desvio | 0,967 × 1,003 / 0,9817 / 1,0970 | 0,953 × 1,003 / 0,9815 / 1,0969 | viés maior (−0,050) |
| 2026 | log loss 1X2 / placar | 1,00851 / 2,80110 | 1,00581 / 2,79815 | −0,0027 / −0,0030 |
| 2026 | SG casa / fora: log loss | 0,60508 / 0,46167 | 0,60434 / 0,46021 | −0,0007 / −0,0015 |

- **Veredito**: **APROVADA** pela regra pré-registrada. Contra a produção, o 1X2 melhora 0,0024 com IC 95% pareado
  inteiro abaixo de 0; o placar melhora 0,0024; o SG não piora (melhora em casa e fora); e nada piora contra a linha de
  base da mesma janela. **`src/` não mudou**: a integração espera a revisão do dono (desenho em
  `docs/methodology/h005b-integracao-proposta.md`).
- **Diagnóstico do clean sheet (item 3, regra pré-registrada): precisa de ajuste.** No teste, o SG em casa sai 1,9 p.p.
  acima do observado (a produção já errava 1,4 p.p. no mesmo sentido). A causa não é a dispersão nem os empates:
  - o SG em casa é P(visitante não marcar). No teste, os visitantes marcaram 1,003 gol por jogo e o modelo previu 0,953,
    então ele subestima o visitante e superestima o SG do mandante. Na validação (2013–2018) acontecia o contrário
    (SG em casa 1,2 p.p. abaixo do observado com SOG). É mudança de período no mando de campo, não forma da distribuição;
  - o Poisson puro (sem a dispersão de produção) piora o SG nos dois mandos (casa 39,2% previsto × 36,0% observado) e
    não ajuda o empate (26,2% previsto × 27,3% observado). A dispersão de produção continua sendo o melhor dos dois;
  - o SG fora fica calibrado com SOG (erro de calibração 0,84 p.p.).
  - Próximo passo sugerido (hipótese nova, a pré-registrar): mando de campo que se atualiza com o tempo (ou por
    temporada recente), medido pelo viés de gols do visitante e pelo SG em casa.
- **O que assumi**:
  - que a soma de `SOG` por atleta da ESPN é consistente de 2010 a 2026 (a coerência com o placar só foi conferida em
    2022–2026, no H004b);
  - que a base de pesquisa equivale à de publicação;
  - que carregar as médias entre temporadas é o tratamento certo para o primeiro jogo (nada da temporada atual, nada do
    próprio jogo) e que a imputação pela média do treino nos 0,23% de jogos sem histórico não enviesa;
  - que P(gols sofridos = 0) da matriz de placares do modelo é o SG que o MitaAI usa (contrato da ponte, `clean_sheet`).
- **O que não chequei**:
  - a captura pré-fechamento da ESPN no dia do jogo, que a produção precisaria para prever a rodada seguinte com `SOG`
    atualizado;
  - o efeito na simulação da temporada (só partidas);
  - meias-vidas fora da grade (`h_for` = 3 está na borda) e `SOG` relativo à força do adversário;
  - o teste cego: 2019–2025 e 2026 já tinham sido vistos no H005;
  - o efeito no MitaAI (#62): o ganho no SG por jogo é pequeno (−0,0005 a −0,0012 de log loss), e o impacto na pontuação
    do Cartola não foi medido.

## H007 — Mando variável por período e por clube, sobre SOG (3, 8) (2026-12-07)

- **Hipótese**: o SG do mandante superestimado no H005b (37,9% × 36,0% no teste) vem de um mando de campo que não
  acompanha o período (queda recente do fator casa, jogos sem público em 2020–2021) ou o clube. Variáveis de mando
  calculadas só com jogos de datas anteriores corrigem o SG sem piorar 1X2 e placar.
- **Pré-registro**: commit `026d9c9`, antes de rodar. **Ressalva de origem**: a pergunta nasceu do teste do H005b; a
  escolha continua só na validação, mas o teste não é cego para ela.
- **Grade (21 variantes) sobre a linha de base SOG (3, 8)**: A — log das médias com decaimento da liga dos gols do
  mandante e do visitante, meia-vida `H` ∈ {190, 380, 760} jogos; B — vantagem de mando do mandante (saldo em casa −
  saldo fora, com decaimento `h` ∈ {19, 38} jogos e encolhimento `k` ∈ {10, 30}); C — mando do Elo em {20, 35} pontos
  (produção 50, a ponta de baixo da grade original); A + B — 12 combinações.
- **Seleção** (validação 2013–2018): elegíveis com 1X2 e placar até 0,001 piores que a base; objetivo, a menor soma do
  log loss do SG em casa e fora; parcimônia de 0,001 contra a base.
- **Sanidades**: a linha de base reproduz o H005b (teste 1X2 1,01855; placar 2,73205); as variáveis de mando são
  idênticas recalculadas com o gold truncado na data do jogo (25 jogos × 2 famílias, diferença 0,0). Notebook sem
  identificadores de clube (decisão B1).
- **Resultado**: 10 de 21 variantes elegíveis; a melhor no SG (A, `H` = 190) ganhou só 0,0002 na validação. **Veredito
  REJEITADA**: a seleção ficou com a linha de base SOG (3, 8). O mando do Elo em 20 ou 35 pontos não muda nada
  (±0,0001).

| Período | Métrica | Produção | SOG (3, 8) | A, `H` = 190 (melhor SG, informativo) |
|---|---|---|---|---|
| Validação 2013–18 | log loss 1X2 / placar | 1,01303 / 2,72375 | 1,01320 / 2,71953 | 1,01325 / 2,72002 |
| Validação 2013–18 | SG casa: Brier / log loss / previsto × observado | 0,23793 / 0,66850 / 37,8% × 40,7% | 0,23764 / 0,66799 / 38,7% × 40,7% | 0,23767 / 0,66807 / 38,8% × 40,7% |
| Validação 2013–18 | SG fora: Brier / log loss / previsto × observado | 0,17150 / 0,52469 / 21,7% × 22,5% | 0,17117 / 0,52375 / 23,0% × 22,5% | 0,17106 / 0,52344 / 22,6% × 22,5% |
| Teste 2019–25 | log loss 1X2 / placar | 1,02093 / 2,73443 | 1,01855 / 2,73205 | 1,01890 / 2,73200 |
| Teste 2019–25 | SG casa: Brier / log loss / previsto × observado / ECE | 0,22803 / 0,64797 / 37,3% × 36,0% / 2,07 p.p. | 0,22780 / 0,64750 / 37,9% × 36,0% / 1,99 p.p. | 0,22780 / 0,64752 / 37,6% × 36,0% / 2,10 p.p. |
| Teste 2019–25 | SG fora: Brier / log loss / previsto × observado / ECE | 0,17368 / 0,52711 / 23,9% × 23,3% / 1,56 p.p. | 0,17310 / 0,52591 / 24,2% × 23,3% / 0,84 p.p. | 0,17301 / 0,52566 / 24,0% × 23,3% / 0,85 p.p. |
| Teste 2019–25 | xG casa / fora: previsto × observado | 1,414 / 0,967 × 1,403 / 1,003 | 1,402 / 0,953 × 1,403 / 1,003 | 1,409 / 0,960 × 1,403 / 1,003 |
| Teste 2019–25 | IC 95% pareado vs SOG (3, 8): soma do SG / 1X2 | — | — | −0,0002 (−0,0008 a +0,0003) / +0,0004 (−0,0001 a +0,0008) |
| 2026 | 1X2 / placar / SG casa / SG fora (log loss) | 1,00851 / 2,80110 / 0,60508 / 0,46167 | 1,00581 / 2,79815 / 0,60434 / 0,46021 | 1,00741 / 2,79814 / 0,60415 / 0,46105 |
| 2020–21 (sem público) | log loss 1X2 / placar | 1,04113 / 2,72575 | 1,03736 / 2,71973 | 1,03750 / 2,72003 |
| 2020–21 (sem público) | SG casa: previsto × observado / xG fora previsto × observado | 38,1% × 36,4% / 0,948 × 1,009 | 39,3% × 36,4% / 0,919 × 1,009 | 39,2% × 36,4% / 0,921 × 1,009 |

- **Leitura**:
  1. O viés do SG do mandante não é de mando de campo que um termo de período ou de clube corrija. No teste, a melhor
     variante (A + B, `H` = 760, `h` = 19, `k` = 10, informativa) só traz o SG em casa de 37,9% para 37,6%.
  2. O viés existe em todo o teste, mas é maior em 2019 (+3,0 p.p.) e em 2020–2021 (+2,8 p.p., sem público) e menor em
     2022–2025 (+1,1 p.p.; o gol do visitante 0,987 previsto × 1,020 observado). Na validação 2013–2018 ele tem o sinal
     oposto (SG em casa abaixo do observado). Parece um desvio de nível do gol do visitante entre períodos, que o
     intercepto treinado em 10 temporadas segue com atraso.
  3. O mando do Elo abaixo de 50 não muda nada: o mando que importa para os gols está no intercepto das regressões e
     no efeito de mando do ataque/defesa, não no Elo.
- **Próximo passo sugerido** (hipótese nova, a pré-registrar): recalibrar só o nível (interceptos) do modelo de gols
  com as temporadas mais recentes, ou com peso que decai por temporada, mantendo os coeficientes das 10 temporadas.
  O "peso decrescente por temporada" já foi descartado antes para o 1X2; aqui a métrica seria o SG e o viés de nível.
- **O que assumi**:
  - que a soma de log loss do SG em casa e fora é o objetivo certo para o Cartola (não foi medido na pontuação);
  - que as médias da liga e o saldo por clube capturam o mando sem informação de público (o card pedia indicador "sem
    público" só se a informação era pública antes do jogo; não foi montado);
  - que a base de pesquisa equivale à de publicação e que a ESPN segue a autorização de 2026-12-07.
- **O que não chequei**:
  - indicador explícito de jogos sem público em 2020–2021 (precisa de fonte datada);
  - mando por altitude e distância de viagem (`sinais-contextuais.md`);
  - recalibração do nível do modelo de gols (proposta acima);
  - mais sementes ou reamostragem por temporada: os ICs são pareados por jogo.

## H008 — Kalman do H003b em outras ligas e com ratings dinâmicos na Série A (2026-12-07)

- **Hipóteses**:
  1. **Frente 1.** A variância por clube do H003b (`club_strength_sd` de produção) calibra melhor a tabela final que
     a configuração atual: PL com força global 0,10, LaLiga com 0,025 e Série B sem incerteza extra.
  2. **Frente 2.** Na Série A, ratings dinâmicos somados ao H003b melhoram o H003b com ratings fixos (produção a
     partir de 2027).
- **Pré-registro**: commit `05adc9c`, antes de rodar; execução no commit `19da78d`. Código de pesquisa em
  `h008_kalman_ligas.py`, com o simulador de produção. `src/` intacto.
- **Dados**:
  - PL 2010–2025 e LaLiga 2012–2025: openfootball fixado nos pins (commit e SHA-256 conferidos), montados com o
    `history_records` de produção.
  - Série B: cópia de pesquisa do H002 (2025 com 57 jogos, então o teste é 2023–2024).
  - Série A: gold de produção.
  - Notebook sem identificadores de clube (decisão B1).
- **Protocolo**:
  - Frente 1: os checkpoints e períodos do tuning de produção de cada liga (PL e LaLiga nas rodadas 10, 19 e 28;
    Série B nas rodadas 19, 28 e 33; validação 2020–2022).
  - Grade de 9 configurações (`s_off` ∈ {0,04; 0,08; 0,12} × `q_round` ∈ {0; 0,01; 0,02}, `r` = 0,5). A escolha
    olha só a validação, com parcimônia de 0,001 contra a referência.
  - Frente 2: rodadas 1–37; validação 2013–2018; teste 2019–2025; 2026 à parte.
  - 2.000 simulações por checkpoint; semente 7, e semente 11 no teste.
- **Sanidades**:
  - O caminho das ligas reproduz o relatório de produção da PL (log loss de posição 1,8326 na validação e 2,0931 no
    teste).
  - `h003b_fixo` reproduz o H003b no teste (cobertura 0,8734; log loss 2,1464).
  - Ratings dinâmicos mudam o resultado.

**Frente 1** (log loss de posição; cobertura do IC 90%; Δ = escolhida − referência)

| Liga | Referência | Escolhida na validação | Validação: Δ log loss | Teste s7: Δ log loss / cobertura ref. → escolhida | Teste s11: Δ log loss | Veredito |
|---|---|---|---|---|---|---|
| Premier League | força global 0,10 | `s_off` 0,04, `q_round` 0,02 | −0,0031 | +0,0041 / 90,0% → 90,0% | −0,0071 | REJEITADA (teste s7 > +0,001) |
| LaLiga | força global 0,025 | `s_off` 0,04, `q_round` 0 | +0,0041 | −0,0267 / 86,7% → 88,3% | −0,0190 | REJEITADA (não ganha na validação) |
| Série B | sem incerteza | `s_off` 0,08, `q_round` 0,01 (= H003b) | +0,0036 | −0,0042 / 92,5% → 92,5% | +0,0114 | REJEITADA (não ganha na validação) |

**Frente 2 — Série A** (referência: H003b com ratings fixos)

| Período | Métrica | Produção 2026 | Dinâmico | H003b fixo | H003b dinâmico | Δ (dinâmico − fixo, H003b) |
|---|---|---|---|---|---|---|
| Validação 2013–18 | cobertura IC 90% (geral / rodadas 1–12) | 86,2% / 79,0% | 90,8% / 88,2% | 91,1% / 88,8% | 94,4% / 93,7% | +3,2 / +4,9 p.p. |
| Validação 2013–18 | log loss de posição | 2,2173 | 2,2140 | 2,2099 | 2,2237 | +0,0138 |
| Teste 2019–25 (s7) | cobertura IC 90% (geral / rodadas 1–12) | 83,0% / 78,0% | 87,8% / 84,5% | 87,3% / 84,5% | 92,0% / 91,7% | +4,6 / +7,1 p.p. |
| Teste 2019–25 (s7) | log loss de posição | 2,1780 | 2,1489 | 2,1464 | 2,1438 | −0,0026 |
| Teste 2019–25 (s11) | log loss de posição | — | — | 2,1469 | 2,1491 | +0,0022 |
| Teste 2019–25 (s7) | Brier título / G4 / Z4 | 0,0267 / 0,0695 / 0,0908 | 0,0266 / 0,0695 / 0,0892 | 0,0266 / 0,0690 / 0,0889 | 0,0267 / 0,0698 / 0,0879 | +0,0001 / +0,0008 / −0,0010 |
| Teste 2019–25 (s7) | largura média do IC (pontos) | 15,9 | 18,5 | 18,4 | 21,6 | +3,3 |
| 2026 | cobertura (geral / rodadas 1–12) / log loss | 82,8% / 78,3% / 2,2515 | 87,0% / 87,5% / 2,2178 | 86,9% / 87,9% / 2,2191 | 91,6% / 95,0% / 2,2180 | +4,7 / +7,1 p.p. / −0,0011 |

- **Veredito**: **REJEITADA** nas quatro frentes, pela regra pré-registrada.
- **Leitura**:
  1. **Ruído de amostra.** Nas ligas, a validação tem só 9 checkpoints (180 clube-temporadas por período). A
     diferença entre as sementes 7 e 11 no teste (PL: +0,0041 × −0,0071; Série B: −0,0042 × +0,0114) é do tamanho dos
     efeitos medidos. Com 2.000 simulações e 3 rodadas por temporada, o protocolo do tuning das ligas não separa
     configurações próximas.
  2. **LaLiga (informativo, não muda o veredito).** No teste, o Kalman com `s_off` = 0,04 ganha −0,027 e −0,019 nas
     duas sementes e leva a cobertura de 86,7% para 88,3%. Mas perde na validação (+0,0041), e a regra escolhe só na
     validação.
  3. **Série A: dinâmico e Kalman somam incerteza duas vezes.** Os ratings dinâmicos já alargam a faixa (o dinâmico
     sozinho cobre quase o mesmo que o H003b fixo). Somados, passam do alvo: 94,4% de cobertura na validação, com
     log loss pior. No teste a cobertura cai para 92,0%, mas o ganho de log loss muda de sinal entre as sementes.
- **Próximo passo sugerido** (não executado): se a cobertura da LaLiga (86,7% no teste) for prioridade, repetir a
  comparação com mais checkpoints (todas as rodadas) e mais simulações, para reduzir o ruído antes de qualquer regra
  de escolha. Na Série A, dinâmico com Kalman menor (`s_off` e `q_round` reduzidos) seria uma hipótese nova, lembrando
  que a produção usa ratings fixos (`dynamic_ratings_in_simulation: false`).
- **O que assumi**:
  - que a configuração atual de cada liga (força global ou nenhuma) é a referência certa, e que o Kalman substitui a
    força global em vez de se somar a ela;
  - que a cópia de pesquisa da Série B (openfootball, H002) equivale à base de produção nas temporadas 2018–2024;
  - que o "Z4" das métricas são os 4 últimos em todas as ligas (PL e LaLiga rebaixam 3), como no tuning de produção;
  - que os parâmetros de ratings e do modelo de gols de cada liga ficam congelados.
- **O que não chequei**:
  - a Série B em 2025 (57 jogos na cópia local; a produção usa outra composição, com a Wikipédia);
  - o Kalman somado à força global atual das ligas;
  - mais simulações, mais sementes ou todas as rodadas nas ligas (o ruído domina);
  - o custo de execução no runner do Actions.
| H010b | xG próprio por chute (walk-forward em dois níveis sobre o dataset do H010a) contra `cmp-elo-ad-0.3.0 + SOG (3, 8)` do ADR-0022, substituindo (A) ou somado (B) ao SOG | sem card (pedido do dono, 2026-12-08; sequência do H010a) | **REJEITADA**: o modelo de chute é bom (logística com distância e ângulo, AUC 0,828 e log loss 0,2335 fora da amostra em 2019–2026), mas nenhuma das 6 variantes empatou com o `SOG (3, 8)` na validação 2020–2021 (Δ 1X2 de +0,0020 a +0,0047). No teste 2022–2025, o modo B ganha cerca de −0,0010 no 1X2 com IC 95% cruzando 0 | [`H010b_xg_proprio_vs_sog.ipynb`](H010b_xg_proprio_vs_sog.ipynb) |

## H010b — xG próprio contra `SOG (3, 8)` (2026-12-08)

- **Pré-registro:** commit `17c77b5`, com o notebook ainda não executado e o código em `h010b_xg_proprio.py`. Dados:
  - tabelas do H010a: chutes `b90ea1b0…` e jogos `d9bdbf2e…`;
  - gold de pesquisa `brasileirao_dataset@c12621a` (`2bdcddfd…b431f`);
  - semente 2027, scikit-learn 1.9.1.
- **Exclusões:** 48 jogos ficam fora do treino e da avaliação do nível 1, e sem leitura de xG no nível 2. Isso cobre
  953 chutes.
  - Commentary ÷ boxscore < 0,8: 41 jogos, sendo 32 de 2018.
  - Gols divergentes do placar: 8 jogos.
  - *Desvio declarado:* o pedido citava "32 + 8". A regra de 80% foi aplicada a todas as temporadas.
- **Nível 1:** o modelo de chute tem alvo `is_goal` e não usa `shot_type`. O treino usa só temporadas anteriores a S
  (2019 ← 2018; …; 2026 ← 2018–2025). Resultados fora da amostra, sem os jogos excluídos:

| Modelo | AUC 2019–26 | Brier | Log loss | ECE | Log loss validação 2019–21 |
|---|---|---|---|---|---|
| Logística, só zona/corpo/origem | 0,794 | 0,0676 | 0,2452 | 0,0030 | 0,2402 |
| **Logística + distância e ângulo (escolhido)** | **0,828** | **0,0650** | **0,2335** | 0,0022 | **0,2299** |
| HGB calibrado, só zona | 0,793 | 0,0677 | 0,2459 | 0,0021 | 0,2409 |
| HGB calibrado + distância e ângulo | 0,829 | 0,0652 | 0,2336 | 0,0017 | 0,2319 |
| Taxa-base do treino | 0,500 | 0,0840 | 0,3085 | 0,0030 | 0,3049 |

  - A AUC do escolhido fica entre 0,820 (2026) e 0,837 (2019).
  - Calibração por decis: o xG previsto acompanha a taxa observada em todos os decis e temporadas. No decil 10, a
    média de 2019–26 é 0,431 prevista e 0,429 observada. As curvas estão no notebook.
  - As coordenadas valem cerca de 0,012 de log loss. O HGB não supera a logística.
- **Nível 2:**
  - O xG OOS somado por clube e jogo cobre 3.024 jogos (2019–2026). O SOG por soma de atletas cobre 3.419 jogos
    (2018–2026).
  - As médias usam só jogos de data anterior.
  - Modelo de gols de produção, com treino em max(S − 10, 2006) a S − 1 e imputação pela média do treino.
  - Validação 2020–2021, teste 2022–2025, 2026 à parte. *Desvio declarado:* 2019 não tem xG no treino.
  - *Desvio de dados:* o `SOG (3, 8)` foi recalculado dos `summary` de 2018–2026. Os `events_{ano}.csv` do H005, com
    SOG desde 2010, não estão neste ambiente. Os números absolutos não são os do ADR-0022.
- **Sanidades, todas iguais a 0,0:**
  - embaralhar `is_goal` das temporadas ≥ S não muda o xG de S;
  - embaralhar xG e SOG dos jogos com data ≥ D não muda as features de D (25 jogos × 3 séries);
  - corromper os placares das temporadas > 2022 não muda as previsões de 2022;
  - o walk-forward reproduz a produção sem finalizações.
  - B1: nenhum ID, nome ou apelido de `clubs.csv` aparece nas saídas (busca por palavra inteira); nenhuma coluna de
    atleta é lida.
- **Resultados (Δ contra `SOG (3, 8)`; negativo é melhor):**

| Variante | Validação 1X2 | Validação placar | Teste 1X2 (IC 95%) | Teste placar (IC 95%) | 2026 1X2 | 2026 placar |
|---|---|---|---|---|---|---|
| A: xG substitui (3, 8) | +0,0045 | +0,0073 | −0,0005 (−0,0028 a +0,0020) | −0,0006 (−0,0047 a +0,0037) | −0,0007 | −0,0023 |
| A: xG substitui (5, 5) | +0,0047 | +0,0074 | −0,0005 (−0,0029 a +0,0021) | −0,0015 (−0,0056 a +0,0029) | −0,0022 | −0,0029 |
| A: xG substitui (5, 10) | +0,0043 | +0,0068 | −0,0002 (−0,0025 a +0,0023) | −0,0005 (−0,0045 a +0,0036) | −0,0015 | −0,0024 |
| B: xG + SOG (3, 8) | +0,0022 | +0,0035 | −0,0011 (−0,0022 a +0,0001) | −0,0003 (−0,0021 a +0,0017) | −0,0011 | −0,0004 |
| B: xG + SOG (5, 5) | +0,0025 | +0,0038 | −0,0011 (−0,0023 a +0,0003) | −0,0007 (−0,0028 a +0,0015) | −0,0019 | −0,0005 |
| B: xG + SOG (5, 10) (informativa) | +0,0020 | +0,0033 | −0,0010 (−0,0021 a +0,0002) | −0,0003 (−0,0021 a +0,0017) | −0,0016 | −0,0002 |
| Sem finalizações (referência) | +0,0027 | +0,0062 | +0,0024 (−0,0002 a +0,0051) | +0,0010 | +0,0028 | +0,0022 |

  - SG da variante informativa no teste:
    - casa: log loss +0,0005, Brier +0,0003;
    - fora: log loss −0,0003, Brier −0,0001;
    - todos os IC 95% cruzam 0.
  - Desvio de Poisson do xG do jogo: casa −0,0009, fora +0,0003.
- **Veredito:** **REJEITADA**, pela regra pré-registrada.
  - Nenhuma variante foi elegível na validação, que exige Δ ≤ 0 no 1X2 e no placar.
  - Para a variante informativa, também não há ganho consistente no teste: IC do 1X2 de −0,0021 a +0,0002.
- **Leitura (inferida, não testada):**
  - Na validação, o coeficiente do xG do modelo de gols é estimado com uma ou duas temporadas de xG (2019; 2019–2020)
    contra nove imputadas. O sinal muda no teste (Δ 1X2 próximo de −0,001 nos três modos B) e em 2026 (todas as
    variantes negativas).
  - Esse padrão é compatível com "o xG ajuda quando há histórico suficiente". Mas foi visto depois do pré-registro e
    não vale como evidência.
  - O xG sozinho (modo A) não supera o SOG no 1X2.
- **O que assumi:**
  - que o placar da base de pesquisa é o oficial;
  - que o SOG de 2018–2026 recalculado dos `summary` representa a linha de base de produção para a pergunta "xG em vez
    de SOG ou além dele". A produção de 2027 tem SOG desde 2010; a comparação aqui é com a mesma cobertura dos dois
    lados;
  - que a mediana da zona no treino é um preenchimento razoável para 1% a 5% de chutes sem coordenada.
- **O que não chequei:**
  - o desempenho com o SOG desde 2010, porque os arquivos do H005 não estão no ambiente;
  - modelos de chute com tipo de jogada (cruzamento, contra-ataque etc.) além de `origin`, e interações;
  - a sensibilidade a `C`, à profundidade do HGB e à calibração sigmoide;
  - se as 4 temporadas do teste mudam de sinal com mais anos de xG no treino. Isso só se vê prospectivamente ou com
    um novo pré-registro.

| H011 | Modo ao vivo: ritmo de gols por minuto (A), fator do cartão vermelho (B) e os dois juntos (C) contra o modelo atual do navegador (Poisson × (95 − m)/95, sem expulsão), com os `keyEvents` da ESPN em cache (2018–2026) | [cerebro-operacao#89](https://github.com/VitorBSP/cerebro-operacao/issues/89) | **APROVADA (A, B e C); recomendada C**. Teste 2022–2025, média dos checkpoints 15/30/45/60/75: Δ 1X2 −0,0044 (IC 95% −0,0081 a −0,0010) e placar restante −0,0087 (IC −0,0145 a −0,0031). Com um a menos, o time faz 0,69 da taxa e o adversário 1,56 | [`H011_ao_vivo_vermelho_e_ritmo.ipynb`](H011_ao_vivo_vermelho_e_ritmo.ipynb) |
| H011d | Modo ao vivo: fração restante de gols nos acréscimos `45`, `45+k`, `90` e `90+k` (D1 empírica, D2 pela duração esperada do acréscimo) contra a `h011c` com o minuto preso em 45/90; e auditoria dos vermelhos do `scoreboard` | [cerebro-operacao#206](https://github.com/VitorBSP/cerebro-operacao/issues/206), [#89](https://github.com/VitorBSP/cerebro-operacao/issues/89) | **APROVADA (D2)**. Teste 2022–2025, global: Δ 1X2 −0,0007 (IC −0,0013 a −0,0001) e placar restante −0,0025 (IC −0,0032 a −0,0017); minuto 90': −0,0144 e −0,0396. Vermelhos: só os com atleta batem com os `keyEvents` em 2018–2026 | [`H011d_acrescimos_ao_vivo.ipynb`](H011d_acrescimos_ao_vivo.ipynb) |
| H012 | Modo ao vivo: pressão até o minuto t (finalizações, chutes no gol e escanteios do `commentary` da ESPN) somada à `h011c` | [cerebro-operacao#190](https://github.com/VitorBSP/cerebro-operacao/issues/190) | **REJEITADA (P2)**. Teste 2022–2025: Δ 1X2 −0,0013 (IC −0,0030 a +0,0005) e placar restante −0,0020; 2026: +0,0009 e +0,0012, piora na amostra nova | [`h012_pressao_ao_vivo.py`](h012_pressao_ao_vivo.py) |

## H011 — Modo ao vivo: ritmo de gols e cartão vermelho (2026-12-08)

- **Pré-registro:** commit `e9c8a76`, com o notebook ainda não executado e o código em `h011_ao_vivo.py`. Fontes:
  - `keyEvents` de 3.419 `summary` da ESPN já em cache, sem nenhuma requisição nova;
  - λ pré-jogo do modelo de produção sem SOG, em walk-forward, igual à produção (diferença 0,0);
  - gold `brasileirao_dataset@c12621a`.
- **Desvio de fonte:** o card previa a base do Kaggle (cartões 2014–2024). O Kaggle está bloqueado na rede, e o pedido
  do dono trocou a fonte pela ESPN.
- **Desvio de janela:** os eventos começam em 2018, então 2018 só serve de treino. Validação 2019–2021, teste
  2022–2025, 2026 à parte.
- **Dados:** 8.310 gols e 935 vermelhos. 3.389 jogos são utilizáveis.
  - Os 30 restantes têm gols dos eventos diferentes do placar oficial: 20 em 2019 (provável VAR, não conferido), 6 em
    2020, 3 em 2021 e 1 em 2025.
  - Nenhum evento ficou sem relógio ou lado.
  - Há 0,22 a 0,34 vermelho por jogo, e 17% a 26% dos jogos têm vermelho.
- **Onde saem os gols** (por temporada):
  - 39% a 42% no 1º tempo regulamentar e 3% a 5% nos acréscimos do 1º tempo;
  - 45% a 52% no 2º tempo regulamentar e **6% a 9% nos acréscimos do 2º tempo**.
- **Fatores estimados** (treino 2018–2025, usados em 2026):
  - fração de gols que ainda falta no minuto 15/30/45/60/75: atual 0,842/0,684/0,526/0,368/0,211; empírico (A)
    0,873/0,742/0,554/0,398/0,239;
  - com um a menos: **κ = 0,73** (B) ou **0,69** (C), com 154 gols;
  - o adversário: **κ = 1,67** (B) ou **1,56** (C), com 387 gols;
  - os fatores são estáveis de 2020 a 2026, entre 0,63 e 0,80 e entre 1,26 e 1,67.
- **Sanidades, todas iguais a 0,0:**
  - corromper os eventos das temporadas ≥ S não muda a curva nem os fatores de S;
  - embaralhar os eventos depois do checkpoint não muda as taxas previstas (200 jogos × 5 × 4);
  - o λ é igual ao da produção.
  - B1: nenhum ID, nome ou apelido de `clubs.csv` aparece nas saídas (busca por palavra inteira).
- **Resultados** (Δ contra o atual, média por jogo dos 5 checkpoints; negativo é melhor):

| Variante | Validação 1X2 | Validação placar | Teste 1X2 (IC 95%) | Teste placar restante (IC 95%) | 2026 1X2 | 2026 placar |
|---|---|---|---|---|---|---|
| A: ritmo | −0,0018 | −0,0031 | **−0,0024 (−0,0038 a −0,0010)** | **−0,0040 (−0,0076 a −0,0007)** | −0,0027 | −0,0065 |
| B: vermelho | −0,0017 | −0,0024 | −0,0023 (−0,0055 a +0,0009) | **−0,0059 (−0,0103 a −0,0015)** | −0,0027 | −0,0015 |
| C: ritmo + vermelho | −0,0032 | −0,0051 | **−0,0044 (−0,0081 a −0,0010)** | **−0,0087 (−0,0145 a −0,0031)** | −0,0054 | −0,0080 |

  - **Por checkpoint (C, teste):** o 1X2 vai de +0,0003 no minuto 15 a −0,0086 no minuto 75. O placar restante vai de
    −0,0047 a −0,0101. O ganho cresce com o minuto.
  - **Só checkpoints com vermelho já ocorrido** (informativo; 463 no teste, 126 em 2026):
    - B e C ganham cerca de −0,037 a −0,040 no 1X2 nos dois períodos;
    - A sozinho não ajuda nesses casos em 2026.
  - **Calibração (teste):**
    - O atual subestima os gols restantes em todos os checkpoints. No minuto 75 prevê 0,51 gol e observa 0,58; no
      minuto 30, 1,64 contra 1,80.
    - A e C acertam a média de gols restantes do minuto 30 em diante: 0,58 e 0,59 contra 0,58 no minuto 75.
    - P(≥ 1 gol restante) continua de 2 a 3 pontos abaixo do observado em todas as variantes.
- **Veredito:** **APROVADA para A, B e C**, pela regra pré-registrada. Cada uma é elegível na validação, ganha
  ≤ −0,001 com IC abaixo de 0 no teste e mantém a direção em 2026.
- **Parcimônia:**
  - A melhor variante simples é A (maior ganho no 1X2).
  - C contra A, no teste: placar −0,0047 (IC −0,0087 a −0,0006); 1X2 −0,0021 (IC −0,0051 a +0,0011). Pela regra,
    **recomenda-se C**.
  - C contra B, no teste: 1X2 −0,0021 (IC −0,0035 a −0,0009).
- **Para integrar** (proposta, não executada; é decisão do 00 e do dono e cabe ao 05, em `live-round.js` e
  `league-live.js`, ou ao modelo sombra do ADR-0018):
  - trocar `(95 − m)/95` pela tabela empírica da fração restante, com chave por tempo, minuto e acréscimo;
  - multiplicar por κ = 0,69 a taxa de quem tem mais expulsos e por 1,56 a do adversário;
  - para isso, o feed ao vivo precisa trazer os vermelhos. Hoje a consulta ao Supabase em `league-live.js` só lê placar, minuto e status; o `live-round.js` não foi conferido.
- **O que assumi:**
  - que o λ do walk-forward representa o λ do snapshot que o navegador usa;
  - que o placar do gold é o oficial;
  - que o minuto de exibição da ESPN corresponde ao minuto que o feed ao vivo mostra;
  - que dois vermelhos de diferença valem como um (são raros).
- **O que não chequei:**
  - se o feed ao vivo de produção traz cartões vermelhos e acréscimos com a mesma marcação;
  - a dependência do ritmo em relação ao placar (quem lidera desacelera) e ao λ do jogo;
  - a correlação entre os gols dos dois times (o Poisson é independente, como no navegador);
  - os 20 jogos de 2019 com gols divergentes (VAR?);
  - os checkpoints a cada 5 minutos que o card sugeria: aqui são 5, de 15 em 15, pelo pedido do dono.

## H011d — Acréscimos `45+` e `90+` no ao vivo (2026-12-14)

- **Pergunta:** o feed mostra `45'+k'` e `90'+k'`, e a `h011c` trata o acréscimo como minuto 45 ou 90. Uma fração
  restante própria do acréscimo prevê melhor, sem mexer nos minutos 1–89?
- **Protocolo:** pré-registro em `docs/methodology/validation.md` (seção H011d, commit `8c947ae`), antes de rodar.
  Validação 2019–2021 para escolher entre D1 e D2; teste 2022–2025; 2026 à parte. Tudo estimado com temporadas < S.
- **Dados:** os 3.419 `summary` da ESPN 2018–2026 em cache (3.389 jogos utilizáveis), sem requisição nova. A duração
  do acréscimo vem do `+k` de `Halftime` e `End Regular Time`.
- **Resultado:** **APROVADA, variante D2**. As 3 sanidades deram 0,0. O ganho está no `90+`: no teste, −0,0173 no 1X2 e
  −0,0472 no placar restante. Os minutos 1–89 e o intervalo ficam idênticos aos da `h011c`. Tabelas em
  `validation.md`; agregados em `h011d_resultados.json`, sem ID nem nome (B1).
- **Acréscimo real:** a média sobe de 3,1/5,0 minutos (1º/2º tempo) em 2018 para 5,2/7,5 em 2026.
- **Auditoria dos vermelhos (#89):** os 12 vermelhos a mais de 2026 no `scoreboard.details[]` não têm atleta. Com o
  filtro "só vermelho com atleta", o `scoreboard` bate com os `keyEvents` em todos os jogos de 2018–2026. Um deles é
  um vermelho anulado pelo VAR (verificado na narração); 10 não são citados, o que é compatível com banco ou comissão
  técnica (inferido).
- **O que assumi:** que o `+k` dos `keyEvents` de fim de tempo é a duração real do acréscimo, e que o minuto dos gols
  nos `keyEvents` é o do relógio.
- **O que não chequei:**
  - o produto com o avanço do minuto pelo `clockMinute` (até 95), porque a R0 usa o valor do feed;
  - se o feed de produção traz o `+k` em todos os jogos ao vivo;
  - uma suavização da cauda de `E[L − k | L ≥ k]` para acréscimos acima de 10 minutos.
| H013a | Cobertura de `SHOT`/`SOG` pela soma de atletas e do `commentary[].play` (zona e `fieldPositionX/Y`) da ESPN na Premier League (`eng.1`, 2010-11 a 2026-27) e na LaLiga (`esp.1`, 2012-13 a 2026-27), contra o silver de produção; mais uma sonda do `commentary` da Série A 2015–2017 | [cerebro-operacao#208](https://github.com/VitorBSP/cerebro-operacao/issues/208), [#209](https://github.com/VitorBSP/cerebro-operacao/issues/209) | **APROVADA, com recorte de temporadas (critérios a posteriori, limiares do H004b/H010a)**: SOG apto na Premier League em 2010-11 e 2014-15 a 2025-26 (13 de 16) e na LaLiga em 2012-13 a 2014-15, 2017-18 a 2021-22 e 2023-24 a 2025-26 (11 de 14); `commentary` apto para um H010c de 2014-15 a 2026-27 nas duas ligas; sonda da Série A 2015–2017: sim, 45/45 jogos com finalizações, zona e x/y | [`H013a_cobertura_sog_ligas_europeias.ipynb`](H013a_cobertura_sog_ligas_europeias.ipynb) |

## H013a — Cobertura de SOG e do `commentary` nas ligas europeias e sonda da Série A 2015–2017 (2026-12-14)

- **Pedido:** dono, em 2026-12-14, cards #208 e #209. Branch `feat/h013a-sog-pl-laliga-e-sonda-2015`, a partir de
  `origin/main` (`6b2e376`). `src/` e `apps/web/` não mudam.
- **Dados e versões:**
  - ESPN `site.api.espn.com`, termos `[não lido]`, só pesquisa local. 11.774 requisições, todas HTTP 200 (2 com
    segunda tentativa por falha passageira, nenhuma recusa), de 2026-12-14T03:31Z a 11:17Z, com 1,2 s entre
    requisições. O cru fica em `data/raw/espn_shots_leagues/`, fora do Git, com SHA-256 por resposta em
    `tables/captures_*.csv`.
  - Antes da coleta não havia nenhum `summary` histórico de `eng.1` ou `esp.1` em cache: os 3.459 do H004/H010a
    são todos de `bra.1`.
  - Silver de produção: histórico do openfootball nos commits fixados em `data/reference/league_source_pins.json`
    (`england@9ee7a0c35180`, `espana@80035a93dd49`), baixado com SHA-256 conferido. São 6.080 jogos da Premier
    League e 5.320 da LaLiga. A temporada 2026-27 vem em produção do football-data.org, que exige token ausente
    nesta sessão: ali a cobertura contra o silver fica `n/d`.
  - Código: `h013a_cobertura_ligas.py` (coleta, casamento e métricas), que reaproveita `parse_team_shots` de
    `src/` e a extração do `commentary` do H010a.
- **Mapeamento e casamento:**
  - 100% dos clubes com `club_id`: 42 nomes da ESPN na Premier League pelo cadastro e 34 na LaLiga, 3 deles por
    alias local do estudo.
  - 100% dos jogos do silver casados com a ESPN pelos dois `club_id` e data a até 1 dia.
  - O calendário da ESPN deixa como `STATUS_SCHEDULED` 5 jogos da LaLiga 2022-23 que têm placar. O `summary` deles
    vem vazio.
  - 1 jogo da LaLiga 2014-15 tem placar diferente entre a ESPN e o openfootball. Não arbitrado.
- **Critérios:** escritos depois de olhar a sonda e 184 jogos da Premier League 2010-11, com os limiares do H004b
  e do H010a, e registrados no notebook antes das tabelas. As colunas de auditoria pelo `SOG` do time no boxscore
  foram acrescentadas a posteriori e não entram no veredito.
- **Resultado (a), (b) e (c):**
  - (a) Cobertura de `SHOT` e `SOG` pela soma de atletas: 100% do silver em 26 das 30 temporadas. Ficam abaixo a
    Premier League 2011-12 (54,47%: 173 `summary` sem nenhuma estatística), a Premier League 2014-15 e a LaLiga
    2017-18 (99,74%) e a LaLiga 2022-23 (98,68%).
  - (b) Gol acima do `SOG`: 4 jogos em 11.530, um em cada uma destas temporadas: Premier League 2012-13 e 2013-14,
    LaLiga 2015-16 e 2016-17. Nos quatro, o `SOG` do time cobre o placar. `SOG` acima de `SHOT`: zero.
  - (c) `commentary`:
    - na Premier League, sem finalizações em 2010-11 e 2011-12;
    - em 2012-13 e 2013-14, nas duas ligas, a zona aparece em 59% a 77% das finalizações e o gol bate com o
      placar em 55% a 90% dos jogos;
    - de 2014-15 em diante, nas duas ligas: 98% a 100% dos jogos com finalizações, zona em ≥ 99,5% e x/y em ≥ 95,6%
      das finalizações, `commentary ÷ SHOT` de 0,955 a 1,000 e gols iguais ao placar em ≥ 98,1% dos jogos;
    - escala 0–1 até 2025-26 e 0–100 em 2026-27, como na Série A do H010a.
  - Sonda da Série A (15 jogos encerrados por temporada; 2016 do cache do H004, 2015 e 2017 coletados): 45/45 com
    `commentary[].play` com finalizações (mediana de 22 a 27 por jogo), zona em ≥ 95% e x/y em 100% (escala 0–1);
    `SHOT`/`SOG` em 45/45; gols do `commentary` iguais ao placar em 45/45.
- **Veredito:** **APROVADA, com recorte de temporadas** (tabela no notebook).
- **Achado a posteriori, para o Agente 02:** em 2020-21 a 2024-25, nas duas ligas, o `SOG` da soma de atletas
  difere do `SOG` do time em 21% a 63% dos jogos (entre os que têm o do time), na maioria para menos. Antes de usar
  o `SOG (3, 8)` do ADR-0022 nas ligas, é preciso decidir qual leitura vale nessas temporadas.
- **O que assumi:**
  - que o placar do openfootball fixado é o oficial;
  - que "Deportivo" na ESPN é o Deportivo La Coruña: o Alavés tem nome próprio, e as temporadas e todos os jogos
    casam com o silver;
  - que 15 jogos por temporada bastam como sonda: é amostra, não cobertura.
- **O que não chequei:**
  - a temporada 2026-27 contra o silver (sem token do football-data.org);
  - qual `SOG` está certo quando atletas e time divergem;
  - se a Série A 2015–2017 inteira tem a mesma cobertura da amostra;
  - a Série A antes de 2015.
| H010c | xG próprio sem pênaltis (npxG), com pré-treino em PL/LaLiga 2014-15+ e Série A desde 2015, no modelo de gols de produção contra `cmp-elo-ad-0.3.0 + SOG (3, 8)`; validação 2018–2021, teste 2022–2025, 2026 à parte | [cerebro-operacao#209](https://github.com/VitorBSP/cerebro-operacao/issues/209) | **PRECISA_REFINO.** Nível 1: P1/interações. Nível 2: B npxG + SOG (3, 8). Teste: Δ 1X2 −0,00091 [−0,00185; −0,00002] (não passa a parcimônia de −0,001), Δ placar −0,00004. Sanidades 0,0; reprodução 1,01855 | [`H010c_xg_proprio_npxg.ipynb`](H010c_xg_proprio_npxg.ipynb) |

## H010c — xG próprio sem pênaltis com pré-treino cross-league (2026-12-15) — PRECISA_REFINO

- **Pré-registro:** seção H010c de `docs/methodology/validation.md`, commit `eb20a9a`, anterior ao código e a qualquer
  dado real.
- **Pipeline:** `h010c_xg_proprio.py`; checagem com dados sintéticos em `h010c_checagem_sintetica.py`. Sem coleta
  externa. `src/` não muda.
- **Entrada:**
  - `duckai-aindada-acervo` `a47f439`, com SHA-256 conferido contra o manifesto;
  - 339.645 chutes; 7 jogos da Série A excluídos.
- **Nível 1:** P1 serie_a/interações (log loss de validação 0,22399). O pré-treino em PL/LaLiga dá 0,22350, mas não
  passa a margem de 0,0005 na ordem de complexidade.
- **Nível 2:**
  - escolhida B npxG + SOG (3, 8), elegível;
  - teste: Δ 1X2 −0,00091 [−0,00185; −0,00002] e Δ placar −0,00004 [−0,00154; +0,00150];
  - SG sem piora;
  - 2026: Δ 1X2 −0,00005.
- **Veredito `PRECISA_REFINO`:** ganho no limite da parcimônia. O npxG sozinho (modo A) não substitui o SOG.
  Sanidades 0,0; reprodução 1,01855. Notebook: [`H010c_xg_proprio_npxg.ipynb`](H010c_xg_proprio_npxg.ipynb).

## H012 — Pressão em jogo no ao vivo (2026-12-15)

- **Pergunta:** com o mesmo placar, o time que vem pressionando até o minuto t faz mais gols no resto do jogo? Somar a
  pressão à `h011c` melhora a probabilidade ao vivo?
- **Protocolo:** pré-registro em `docs/methodology/validation.md` (seção H012, commit `738014d`), antes de rodar.
  Validação 2019–2021 (2018 só treino), teste 2022–2025 e 2026 à parte. Checkpoints 15/30/45/60/75. Parcimônia de
  0,001. Posse de bola fora.
- **Dados:** os 3.419 `summary` da ESPN em cache (3.389 jogos utilizáveis, todos com `commentary`), sem requisição
  nova. Escanteio com lado pelo texto e pelo elenco, porque o `play.team` dos escanteios às vezes é o time que cedeu.
- **Resultado:** **REJEITADA**. A P2 (finalizações, chutes no gol e escanteios) melhora no teste (Δ 1X2 −0,0013, com o
  IC cruzando o zero) e piora em 2026 (+0,0009 no 1X2 e +0,0012 no placar restante). A P1 (só chutes no gol) não muda
  nada. As 2 sanidades deram 0,0. Agregados em `h012_resultados.json`, sem ID nem nome (B1).
- **O que assumi:** que o minuto dos lances no `commentary` é o do relógio, e que o `play.team` das finalizações é o
  time que finalizou (os nomes nos textos conferem, com variação de grafia).
- **O que não chequei:**
  - pressão recente (janelas, por exemplo, dos últimos 15 minutos) no lugar da acumulada;
  - interação da pressão com o placar;
  - xG por lance (H010a) no lugar das contagens;
  - os 581 escanteios sem lado (cerca de 2%).

| H013b | SOG da ESPN (`elo_attack_defense_sog`, meias-vidas 3 e 8 do ADR-0022) no modelo de gols da Premier League e da LaLiga contra a produção das ligas, com duas contagens: soma de atletas (A) e SOG do time (B) | [cerebro-operacao#208](https://github.com/VitorBSP/cerebro-operacao/issues/208) | **Premier League: APROVADA** (B; teste 2023–2025 Δ 1X2 −0,0042, IC 95% −0,0082 a −0,00003). **LaLiga: PRECISA_REFINO** (A; Δ 1X2 −0,0009, IC −0,0030 a +0,0012). Sanidades S1 e S2 = 0,0 | [`H013b_sog_ligas_europeias.ipynb`](H013b_sog_ligas_europeias.ipynb) |
| H014 | Incerteza da simulação da LaLiga (força latente, coeficientes) escolhida com 21 checkpoints por período e 20.000 simulações (ADR-0023, R5) | ADR-0023 (Onda 1) | **REJEITADA**: a escolhida na validação é a atual (força 0,025), instável entre as sementes 2027/2028/2029. No teste, a atual cobre 0,893 (0,85–0,97 por rodada). Sanidades 0,0 | [`H014_incerteza_laliga.ipynb`](H014_incerteza_laliga.ipynb) |
| H013c | Sombra do SOG nas ligas em 2026-27 (PL variante B, LaLiga variante A da H013b), contra a produção das ligas, com IC pareado e Bonferroni | [cerebro-operacao#208](https://github.com/VitorBSP/cerebro-operacao/issues/208) | **Inconclusiva nas duas ligas.** PL: 60 jogos, Δ 1X2 +0,0095 [−0,0094; +0,0279]. LaLiga: 69 jogos, Δ 1X2 −0,0072 [−0,0172; +0,0027]. Amostra limitada pelos placares do openfootball fixado (até a rodada 6 da PL e a 7 da LaLiga). Sanidades 0,0 | [`H013c_sombra_sog_ligas.ipynb`](H013c_sombra_sog_ligas.ipynb) |

## H013b — SOG da ESPN nas ligas europeias (2026-12-15)

- **Pedido:** dono, em 2026-12-15 (pelo Coordenador). Branch `feat/h013b-sog-ligas`, a partir de `origin/main`
  (`ad9fe27`). Pré-registro em `docs/methodology/validation.md` (seção H013b, commit `ab22484`), antes de rodar.
  `src/` e a produção das ligas não mudam.
- **Desenho:**
  - referência: produção das ligas (`elo_attack_defense`, `rating_params` de `league_model_config_<liga>.json`);
    reproduzida nas cinco casas (0,98211 e 0,96830);
  - variantes: `elo_attack_defense_sog` com leituras só das temporadas aptas pela H013a;
  - validação 2020-21 a 2022-23 (LaLiga sem 2022-23), teste 2023-24 a 2025-26;
  - parcimônia de +0,001 no 1X2, IC pareado com 2.000 reamostragens e semente 2027.
- **Resultado:**
  - Premier League: validação escolhe B (−0,0022). Teste 1X2 0,98211 → 0,97792, placar −0,0071 (IC −0,0132 a
    −0,0007), SG fora −0,0023 (IC cruza 0). **APROVADA**, com o limite superior do IC colado em 0;
  - LaLiga: validação escolhe A (−0,0026). Teste 1X2 −0,0009 com IC cruzando 0 e placar +0,0009. **PRECISA_REFINO**;
  - A e B diferem ≈0,0005 na validação, abaixo da parcimônia: os dados não decidem a contagem.
- **Sanidades:** S1 (apagar leituras na data e depois não muda o SOG até a data) e S2 (sem temporadas futuras, as
  probabilidades não mudam) = 0,0 nas duas ligas.
- **O que assumi:**
  - que as meias-vidas da Série A (3 e 8) valem nas ligas, sem ajuste;
  - que o preenchimento da variante B pela soma de atletas, onde falta o SOG do time, é neutro.
- **O que não chequei:**
  - a temporada 2026-27 (sem silver local);
  - o efeito no nível de temporada (título, vaga, rebaixamento), porque só o 1X2 por jogo decide aqui;
  - meias-vidas próprias para as ligas.

## H014 — incerteza da simulação da LaLiga com mais simulações e checkpoints (2026-12-23) — REJEITADA

- **Pré-registro:** seção H014 de `docs/methodology/validation.md`, commit `e270d63`.
- **Resultado:**
  - a escolhida na validação é a configuração atual (força 0,025);
  - a escolha é instável entre as sementes (0,025 / coeficientes / sem incerteza);
  - no teste, a atual cobre 0,893, entre 0,85 e 0,97 por rodada.
- **Não repetir:** reescolher a incerteza da LaLiga com 3 temporadas de validação; o ruído supera a diferença.

## H013c — sombra do SOG nas ligas em 2026-27 (2026-12-25) — inconclusiva

- **Pré-registro:** seção H013c de `docs/methodology/validation.md`, commit `1a94a72`.
- **Resultado:** inconclusiva nas duas ligas, porque o IC de 97,5% do 1X2 cruza 0.
  - Na PL a sombra fica pior em média.
  - Na LaLiga fica melhor no 1X2 e no placar exato (o placar só é relatado).
- **Limite:** só 60 (PL) e 69 (LaLiga) jogos com placar no openfootball fixado; SOG utilizável em 100% deles. É falta de
  poder, não ausência de efeito: o IC de 97,5% tem largura 0,0373 (PL) e 0,0199 (LaLiga), contra um ganho esperado de
  cerca de 0,004.
- **Próximo passo:** remedir com uma fonte de placares de 2026-27 mais completa, com emenda ao pré-registro. Decisão do
  dono.
