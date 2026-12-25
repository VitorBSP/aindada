# Validação e backtesting (Agente 06)

Relatório completo e reprodutível: `data/gold/backtest_report.json`, gerado por
`python -m brasileirao.cli backtest --simulations 10000` (semente 7) sobre o gold de **publicação**
do ADR-0008: `adaoduque_kaggle@kaggle-v18` (2003–2025) + `football_data_org@v4-20261027T205022Z`
(2026), 9.545 jogos. Modelo `cmp-elo-ad-0.3.0`. As tabelas de partidas e de temporadas abaixo são
desse relatório. As seções de 2026-10-26 e 2026-10-27 (etapa 2, deslocamento de data, dispersão)
foram medidas sobre os dados anteriores (`brasileirao_dataset`, 2.000 simulações) e ficam como
histórico. A comparação e as decisões novas estão em "Passo 11 do ADR-0008" (fim do arquivo).

## Desenho

| Etapa | Temporadas | Uso |
|---|---|---|
| Treino do modelo de gols | as 10 anteriores à temporada avaliada (a partir de 2006) | regressões Poisson e ρ de Dixon-Coles |
| Validação | 2013–2018 | escolha de hiperparâmetros dos ratings e do conjunto de variáveis |
| Teste | 2019–2025 (2.660 jogos) | métricas reportadas |

- As features pré-jogo vêm do processamento online: cada jogo só "vê" partidas anteriores.
- Jogos da mesma data usam o estado da véspera (sem vazamento intradia).
- Nenhuma divisão aleatória de partidas é usada.
- Seleção: menor log loss na validação. Diferenças de até 0,001 favorecem o modelo mais simples.

## Hiperparâmetros escolhidos (busca coordenada na validação)

| Parâmetro | Grade | Escolhido |
|---|---|---|
| Elo K | 6, 8, 10, 15, 20, 30 | 10 |
| Elo mando (pontos) | 50, 80 | 50 |
| Elo regressão entre temporadas | 0,15, 0,3, 0,5 | 0,3 |
| Ataque/defesa taxa de aprendizado | 0,015, 0,03, 0,05 | 0,015 |
| Ataque/defesa regressão entre temporadas | 0,15, 0,3, 0,5 | 0,15 |
| Forma (span em jogos) | 2, 3, 6, 12 | 2 |

As diferenças entre combinações vizinhas são pequenas (até ~0,002 de log loss). Por isso o modelo é
pouco sensível a esses parâmetros. No gold de publicação a escolha é a mesma, com os mesmos log loss
de validação até a 15ª casa (validação 2013–2018 tem os mesmos placares e datas nas duas fontes).

## Partidas — teste 2019–2025 (menor é melhor)

| Modelo | Log loss | Brier | RPS |
|---|---|---|---|
| Taxa-base (frequências 1X2 do treino) | 1,0610 | 0,6403 | 0,2210 |
| Poisson sem variáveis | 1,0601 | 0,6397 | 0,2207 |
| Elo | 1,0220 | 0,6131 | 0,2078 |
| Ataque/defesa | 1,0228 | 0,6135 | 0,2082 |
| **Elo + ataque/defesa (escolhido)** | **1,0213** | **0,6126** | **0,2078** |
| Elo + ataque/defesa + forma | 1,0208 | 0,6123 | 0,2076 |
| Escolhido sem Dixon-Coles | 1,0212 | 0,6126 | 0,2077 |

Leitura:
- Ganho claro sobre os benchmarks (−3,7% de log loss em relação à taxa-base).
- A variável de forma melhora 0,0005, abaixo da tolerância de parcimônia na validação. Ficou fora.
- Dixon-Coles não trouxe ganho (ρ estimado ≈ +0,02). Está mantido no código como Modelo B, mas não é
  justificável pelas métricas; ver ADR-0006.
- Empates: previstos 26,1% e observados 27,3%. Há uma leve subestimação de empates. A correção foi
  avaliada na etapa 2 (abaixo) e não foi adotada.

Por temporada (modelo escolhido):

| Temporada | Log loss | Brier | RPS |
|---|---|---|---|
| 2019 | 0,9804 | 0,5842 | 0,1976 |
| 2020 | 1,0427 | 0,6292 | 0,2119 |
| 2021 | 1,0391 | 0,6262 | 0,2085 |
| 2022 | 1,0253 | 0,6140 | 0,2067 |
| 2023 | 1,0364 | 0,6221 | 0,2161 |
| 2024 | 1,0235 | 0,6132 | 0,2096 |
| 2025 | 1,0020 | 0,5993 | 0,2038 |

Calibração (erro de calibração esperado, 10 faixas): mandante 1,4 p.p., empate 1,2 p.p.,
visitante 1,6 p.p.

## Temporadas — snapshots históricos (rodadas 10, 19 e 28, 10.000 simulações)

O estado de cada checkpoint é reconstruído do zero com `build_state_as_of`. A primeira versão
reaproveitava o estado entre checkpoints e, com jogos adiados (2021, 2024), incluía partidas futuras.
O defeito foi apontado na revisão do Agente 06, corrigido, e os números abaixo já são os corrigidos.
A escolha entre ratings dinâmicos e fixos é feita nas temporadas de **validação** e reportada no
teste.

| Métrica (média) | Validação 2013–2018: dinâmico | Validação: fixo | Teste 2019–2025: dinâmico | Teste: fixo |
|---|---|---|---|---|
| Brier título (por clube) | 0,0164 | 0,0154 | 0,0292 | 0,0294 |
| Brier G4 | 0,0554 | 0,0538 | 0,0685 | 0,0683 |
| Brier rebaixamento | 0,0934 | 0,0940 | 0,0897 | 0,0912 |
| Log loss da posição final | 2,265 | **2,257** | **2,213** | 2,232 |
| Erro absoluto médio dos pontos finais | 4,71 | 4,71 | 5,12 | 5,12 |
| Cobertura do intervalo de 90% dos pontos | **91,7%** | 87,5% | **86,4%** | 83,3% |

Leitura (gold de publicação, `cmp-elo-ad-0.3.0`): na validação, ratings **fixos** têm log loss de
posição menor; a regra do código (menor log loss de posição na validação) os escolhe, e a média de
seis sementes confirma o sinal (+0,0027 a favor dos fixos, erro-padrão 0,0016; ver "Passo 11").
Estão em produção (`dynamic_ratings_in_simulation: false`). O custo é conhecido: os ratings
dinâmicos cobrem melhor o intervalo de 90% nos dois períodos e têm log loss de posição menor no
teste. Com os dados anteriores e 2.000 simulações a escolha era a oposta (dinâmico 2,261 × fixo
2,268), o que mostra que a diferença está no nível do ruído de Monte Carlo. No teste, a cobertura
fica abaixo de 90% nos dois modos, o que indica excesso de confiança.

Limitação: o backtest de temporada avalia título, G4 e rebaixamento, que independem das regras
continentais. Para temporadas antigas foram usadas as regras de desempate de 2026.

## Etapa 2 (2026-10-26): inflação de empates e incerteza de parâmetros

Gerado por `python -m brasileirao.cli backtest` (2.000 simulações, semente 7). Mesmo desenho de
validação/teste, mesmos 18 checkpoints de validação e 21 de teste. Seções do relatório:
`season_simulation.draw_inflation` e `season_simulation.uncertainty`. Os critérios foram fixados
antes de rodar o relatório.

### Diagnóstico dos empates

Poisson independente subestima empates **dentro da própria amostra de treino** (taxa prevista
1,5–2 p.p. abaixo da observada em todas as janelas de 2013 a 2025). Não se trata, portanto, só de
mudança entre períodos. Correção avaliada: multiplicar a diagonal da matriz de placares por
`1 + δ` e renormalizar, com δ estimado por máxima verossimilhança do placar em cada janela de treino
(`GoalsModel.fit_draw_inflation`). Os δ estimados caíram de 0,13 (janela de 2013) para 0,01–0,07
(janelas de 2019–2025).

| Partidas, teste 2019–2025 | Log loss | Brier | RPS | Empates previstos |
|---|---|---|---|---|
| Modelo escolhido | 1,0213 | 0,6126 | 0,2077 | 26,1% |
| Modelo escolhido + inflação de empates | 1,0211 | 0,6125 | 0,2078 | 26,9% |
| Observado | | | | 27,3% |

Na validação, o log loss das partidas foi de 1,01324 para 1,01341 com a inflação (piora de
0,0002, dentro da tolerância).

| Temporadas, log loss da posição final | Validação | Teste |
|---|---|---|
| Sem inflação | **2,2614** | **2,2144** |
| Com inflação | 2,2665 | 2,2167 |

**Decisão: não adotada.** Regra: o log loss das partidas na validação não pode piorar mais que
0,001 e o log loss da posição na validação tem que melhorar mais que 0,001. A segunda condição
falhou. A inflação corrige o viés da **taxa média** de empates (−1,2 → −0,4 p.p.), mas não melhora
nenhuma métrica própria, nem de partidas nem de temporada. Conclusão: o empate a mais é
praticamente imprevisível jogo a jogo com estas variáveis. O resíduo de calibração de empates
(ECE 1,2 p.p.) permanece.

### Propagação de incerteza

Duas fontes, implementadas em `SimulationUncertainty` (`config.py`) e aplicadas por simulação:

- **Coeficientes do modelo de gols**: sorteio da normal assintótica (inversa da informação de
  Fisher da regressão Poisson, com a penalização L2). Os erros-padrão analíticos foram conferidos
  contra 200 reamostragens bootstrap (janela 2016–2025, 3.799 jogos) e ficaram de 5% a 20% acima
  dos bootstrap, ou seja, levemente conservadores.
- **Força latente por clube**: deslocamento N(0, sd²) na escala log dos gols, fixo ao longo da
  temporada simulada (`+s_mandante − s_visitante` no gol do mandante e o inverso no do visitante).
  Representa o erro do rating no início da simulação.

Os sorteios de incerteza usam geradores próprios derivados da semente. O fluxo dos placares é o
mesmo em todas as variantes (números aleatórios comuns), então as diferenças entre linhas não são
ruído de Monte Carlo independente. Para referência, o log loss de posição da configuração base
varia ~0,0025 entre sementes.

| Variante | Validação: log loss posição | Validação: cobertura 90% | Teste: log loss posição | Teste: cobertura 90% | Teste: Brier rebaixamento |
|---|---|---|---|---|---|
| **Sem incerteza (escolhida)** | **2,2614** | 91,7% | 2,2144 | 86,9% | 0,0892 |
| Coeficientes sorteados | 2,2701 | 91,7% | 2,2115 | 86,7% | 0,0894 |
| Força latente sd 0,025 | 2,2648 | 91,7% | 2,2138 | 87,9% | 0,0894 |
| Força latente sd 0,05 | 2,2768 | 92,2% | 2,2151 | 88,6% | 0,0888 |
| Força latente sd 0,075 | 2,2730 | 93,9% | 2,2140 | 90,0% | 0,0883 |
| Força latente sd 0,10 | 2,2875 | 94,4% | 2,2148 | 91,4% | 0,0881 |

**Decisão: nenhuma incerteza adicional em produção** (menor log loss de posição na validação, com
parcimônia). O que os números mostram:

- Na validação (2013–2018), o modelo **não** era excessivamente confiante: a cobertura já era
  91,7%. Qualquer incerteza extra piora o log loss de posição.
- No teste (2019–2025), a força latente com sd entre 0,075 e 0,10 levaria a cobertura para 90–91%
  **sem** piorar o log loss de posição (2,2140–2,2148 contra 2,2144) e com Brier de rebaixamento
  ligeiramente melhor. Adotar com base nisso seria escolher pelo teste, o que viola o protocolo.
- A incerteza dos coeficientes é pequena (com ~3.800 jogos de treino) e não muda a cobertura. O
  excesso de confiança de 2019–2025 vem da força dos clubes, não dos coeficientes, e parece ser uma
  mudança entre períodos (temporadas recentes menos previsíveis que 2013–2018).

### Origem móvel para a força latente (2026-10-26)

Para deixar o período recente informar a escolha sem usar o teste, cada temporada de teste S usou a
variante com menor log loss de posição nas 6 temporadas anteriores (S − 6 a S − 1), com a mesma regra
de parcimônia. As simulações são as mesmas da tabela acima (mesmos checkpoints e números aleatórios
comuns); só muda a regra de escolha. Relatório: `season_simulation.uncertainty.rolling_origin`.

| Temporada de teste | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Variante escolhida | nenhuma | nenhuma | sd 0,025 | nenhuma | coeficientes | coeficientes | sd 0,10 |

| Teste 2019–2025 | Log loss posição | Cobertura 90% | Brier título | Brier rebaixamento |
|---|---|---|---|---|
| Sem incerteza (validação fixa) | **2,2144** | 86,9% | 0,0288 | 0,0892 |
| Origem móvel (6 temporadas) | 2,2205 | 87,6% | 0,0289 | 0,0890 |

**Decisão: não adotada.** A escolha oscila de ano para ano, o log loss de posição piora 0,006 e a
cobertura sobe só 0,7 p.p. Com 3 checkpoints por temporada, as diferenças entre variantes dentro de
uma temporada (±0,03 de log loss) estão no nível do ruído, então a janela de 6 temporadas não
consegue distinguir as opções. Para 2026 a regra escolheria "coeficientes", o que não muda a
cobertura. Produção segue sem incerteza adicional.

Caminhos que ainda podem resolver o excesso de confiança de 2019–2025: mais checkpoints por
temporada (todas as rodadas, não só 10, 19 e 28) para reduzir o ruído da escolha, ou um modelo de
força com variância própria por clube (por exemplo, filtro de Kalman) em vez de um sd global.

## Deslocamento de data UTC na fonte atual (2026-10-27)

Achado do Agente 01 (`docs/data-sources/c1-fonte-licenciada.md`, seção 8): em 2024–2026 a fonte
atual grava a data do dia UTC do pontapé inicial. Jogos a partir das 21h de Brasília ficam com a
data do dia seguinte. Na base gold, 208 linhas estão deslocadas em +1 dia: 186 encerradas (71 em
2024, 67 em 2025 e 48 em 2026) e 22 agendadas de 2026. Nenhum jogo tem data armazenada **anterior**
à real. A reexecução foi feita localmente, com as datas corrigidas para `America/Sao_Paulo` fora do
repositório, sem alterar dados nem código.

**Vazamento: não há.** Todos os cortes usam `match_date <= data de referência`
(`ratings/history.py:221`, `simulation/engine.py:55`, `pipeline.py:306`,
`data_pipeline/ingest.py:133`, `simulation/round_review.py:142`). Como a data armazenada nunca é
anterior à real, um jogo dentro do corte sempre aconteceu de fato até aquela data. O erro só exclui
jogos ou atrasa o rótulo da data. Isso é conservador. Datas de referência derivadas da própria
coluna (`pipeline.py:397` e `:410`, `validation/backtest.py:214` e `round_review.py:120`) ficam um
dia depois do real, mas o conjunto observado continua consistente com o rótulo. Os ratings processam
cada data em lote com o estado da véspera (`ratings/history.py:186`), então mudar o dia de um jogo
não deixa outro jogo ver o resultado dele antes da hora.

| Efeito medido | 2024 | 2025 | 2026 |
|---|---|---|---|
| Checkpoints do backtest (rodadas 10, 19, 28) com data de referência +1 dia | 1 de 3 | 1 de 3 | — |
| Checkpoints com algum jogo do lado errado do corte | 0 | 0 | — |
| Visões do review-rounds com data de corte diferente | 4 | 4 | 3 |
| Visões que deixam de fora um jogo já disputado até a data do rótulo (jogos) | 5 (7) | 4 (5) | 3 (3) |
| Visões cujo conjunto de jogos muda após a correção | 2 | 0 | 0 |
| Pontos do probability-history com data diferente | 9 de 37 | 6 de 36 | 6 de 32 |
| Pontos do probability-history que deixam de fora um jogo já disputado | 2 | 1 | 0 |

Backtest completo reexecutado com as datas originais (reproduz o relatório gold) e com as
corrigidas, mesmas sementes:

- Validação 2013–2018, hiperparâmetros, conjunto de variáveis, inflação de empates e incerteza:
  **idênticos**. As decisões do modelo não mudam.
- Partidas, teste 2019–2025, modelo escolhido: log loss 1,02133 → 1,02134 (+0,000006) e RPS sem
  mudança na 5ª casa. Em 2024 o log loss vai de 1,02346 para 1,02348 e em 2025 de 1,00193 para
  1,00196. A maior mudança de probabilidade por jogo é 0,0013.
- Temporada (42 registros de checkpoint): log loss de posição 2,2144 → 2,2143, MAE de pontos
  5,111 → 5,115 e cobertura de 90% igual (86,9%). Os 12 registros de 2024–2025 variam até ±0,10 cada,
  em direções opostas. É ruído de Monte Carlo: os jogos restantes são ordenados por data
  (`simulation/engine.py:57`), e a ordem muda quais números aleatórios cada jogo recebe.

**Parecer: aprovado com ressalvas. Não bloqueia a migração de fontes.** O efeito nas métricas é
desprezível e não há vazamento. Ressalvas:

1. O `FootballDataOrgSource` não pode usar a data UTC (`data_pipeline/sources.py:218`). A conversão
   para `America/Sao_Paulo` é critério de aceite do adaptador. Com a fonte atual, 2026 seguiria
   deslocada até a troca.
2. Os rótulos de data errados aparecem para o usuário: datas de jogos na API/frontend, a data de
   referência do snapshot quando o último jogo é noturno e as datas do review-rounds e do
   probability-history. Depois da migração, o review-rounds e o probability-history de 2024–2026
   precisam ser regenerados.
3. Não foi verificado se a fonte de 2003–2023 tem o mesmo problema (validação 2013–2018 e teste
   2019–2023). O football-data.org só foi consultado para 2024–2026.

Teste de regressão pedido ao 01, junto com o adaptador:

- `utcDate` `2026-10-27T00:30:00Z` (21h30 de Brasília) gera `match_date` 2026-10-26, e
  `2026-10-26T23:00:00Z` (20h) também gera 2026-10-26.
- Um caso de horário de verão histórico (UTC−2, por exemplo novembro de 2018) converte corretamente.
- Na qualidade dos dados, nenhuma partida `finished` pode ter `match_date` posterior à data de coleta
  em Brasília, e um snapshot não pode ter jogo `finished` com data posterior à `reference_date`.
- Na conferência local de 2024–2025 entre a fonte nova e o football-data.org, deve haver zero
  divergências de data entre jogos encerrados.

## Testes automatizados

`pytest` (2026-10-27): 204 testes passando, nenhum pulado (regras, desempate, ratings, modelo, métricas,
invariantes da simulação, seleção de modelo, dados, pipeline, snapshots e API). Os invariantes cobertos incluem: 380 jogos por
temporada, posições como permutação, P(título) somando 1, P(rebaixamento) somando 4, 6 vagas de
Sul-Americana por cenário, reprodutibilidade por semente, independência da ordem de jogos
simultâneos e ausência de dados posteriores à data de referência. Na etapa 2 entraram: inflação
de empates, covariância e sorteio de coeficientes, incerteza desligada reproduzindo a execução
padrão, força latente ampliando a dispersão de pontos e regras de parcimônia.

## Distribuição de gols e dispersão (Agente 02, 2026-10-27)

Pedido do dono do produto: "inflar" o número de gols, porque o placar mais provável de quase todos
os jogos restantes é 1×0, 1×1 ou 0×1. O critério combinado com o 00: ajustar só se o backtest
mostrar viés, com parâmetro estimado nos dados, e só adotar se as métricas 1X2 não piorarem.

Gerado por `python -m brasileirao.cli backtest` (2.000 simulações, semente 7), seções
`goal_distribution` e `season_simulation.goal_dispersion` do relatório. A partir desta entrega o
relatório também traz `score_log_loss` (placar exato) e `total_goals_log_loss` (total de gols) em
todas as métricas de partidas. Os dados são os mesmos do snapshot publicado em 2026-10-27
(`brasileirao_dataset@838614d`). Previsões fora da amostra: a temporada S usa modelo treinado só
com S − 10 a S − 1, e as variáveis de cada jogo só veem jogos anteriores. Para 2026, o corte é
2026-10-26 (319 jogos).

### Diagnóstico: previsto × observado (modelo em produção até aqui, Poisson + Dixon-Coles)

Percentuais, exceto as médias e variâncias. "Pearson" é a média de (y − μ)² / Var prevista: abaixo
de 1, os gols variam menos que o modelo supõe.

| Medida | Validação 2013–2018 (2.279) | Teste 2019–2025 (2.660) | 2026 até 26/10 (319) |
|---|---|---|---|
| Gols por jogo, total | 2,485 / 2,350 | 2,381 / 2,406 | 2,546 / 2,661 |
| Gols do mandante | 1,518 / 1,434 | 1,414 / 1,403 | 1,480 / 1,527 |
| Gols do visitante | 0,967 / 0,916 | 0,967 / 1,003 | 1,067 / 1,135 |
| Variância do total | 2,52 / 2,38 | 2,42 / 2,33 | 2,57 / 2,19 |
| Pearson mandante / visitante / total | 0,85 / 0,94 / 0,95 | 0,88 / 0,99 / 0,96 | 0,81 / 0,89 / 0,90 |
| Total 0 gols | 8,9 / 9,0 | 9,3 / 8,3 | 7,7 / 5,3 |
| Total 1 gol | 19,8 / 24,1 | 22,3 / 21,9 | 20,4 / 16,6 |
| Total 2 gols | 26,1 / 24,9 | 25,9 / 25,8 | 25,1 / 27,3 |
| Total 3 gols | 21,2 / 21,4 | 20,6 / 23,5 | 21,4 / 25,4 |
| Total 4 gols | 13,2 / 11,9 | 12,3 / 11,7 | 13,7 / 12,9 |
| Total 5+ gols | 10,8 / 8,8 | 9,5 / 8,9 | 11,6 / 12,5 |
| Mais de 1,5 | 71,3 / 67,0 | 68,3 / 69,9 | 71,8 / 78,1 |
| Mais de 2,5 | 45,2 / 42,1 | 42,4 / 44,0 | 46,7 / 50,8 |
| Mais de 3,5 | 24,0 / 20,7 | 21,8 / 20,5 | 25,3 / 25,4 |
| 0×0 | 8,9 / 9,0 | 9,3 / 8,3 | 7,7 / 5,3 |
| 1×0 | 12,1 / 15,7 | 13,0 / 13,5 | 11,7 / 10,7 |
| 0×1 | 7,7 / 8,4 | 9,3 / 8,4 | 8,8 / 6,0 |
| 1×1 | 12,5 / 11,9 | 12,1 / 13,5 | 11,8 / 15,7 |
| 2×0 | 9,6 / 9,4 | 9,2 / 8,0 | 8,6 / 9,7 |
| 2×1 | 9,0 / 9,7 | 8,5 / 10,5 | 8,7 / 12,2 |
| 1×2 | 5,9 / 5,5 | 6,0 / 7,0 | 6,5 / 8,5 |
| 2×2 | 4,3 / 4,8 | 4,0 / 4,8 | 4,6 / 5,0 |
| Empates | 26,5 / 26,2 | 26,1 / 27,3 | 24,9 / 27,9 |

Por time, no teste (previsto / observado): mandante com 0, 1, 2, 3, 4 e 5+ gols em 25,5/23,4,
33,8/35,9, 23,4/24,7, 11,3/10,9, 4,3/3,8 e 1,9/1,3; visitante em 38,7/36,0, 36,1/37,9, 17,5/18,9,
5,8/5,1, 1,5/1,5 e 0,4/0,6.

Leitura:

- **Média de gols: sem viés sistemático.** No teste o modelo prevê 2,381 gols por jogo para 2,406
  observados (−1%, z = +0,86 com a variância do modelo). Na validação ele **superestima** (2,485 contra
  2,350). Em 2026 subestima 0,116 gol por jogo (−4%), mas com 319 jogos isso dá z = +1,29, e Mais de
  2,5 dá z = +1,47: dentro do ruído. De 2022 a 2025 o observado ficou acima do previsto em todas as
  temporadas (+0,03 a +0,08), cada uma com |z| < 1,1. É um sinal fraco de tendência, a acompanhar.
- **Não há superdispersão.** A variância observada é **menor** que a prevista nos três períodos, e
  a dispersão de Pearson fica abaixo de 1. A binomial negativa ajustada por máxima verossimilhança
  nas janelas de treino de 2013, 2019 e 2026 cai no limite α = 0 (Poisson). Gols por time são
  levemente **subdispersos**.
- **As caudas estão superestimadas, não subestimadas**: 5+ gols por time e 4+ no total saem acima do
  observado. Faltam jogos com 2 a 3 gols (2×1, 1×2, 1×1, 2×2) e sobram 0×0 e goleadas. É o padrão
  da subdispersão.

### Ajustes avaliados (mesmas temporadas, previsões de partidas)

Métricas: log loss 1X2, log loss do placar exato e log loss do total de gols.

| Ajuste (parâmetro escolhido nos dados) | Validação: 1X2 / placar / total | Teste: 1X2 / placar / total | Resultado |
|---|---|---|---|
| Nenhum (produção até aqui) | 1,01324 / 2,72522 / 1,79554 | 1,02133 / 2,73797 / 1,78224 | referência |
| Peso decrescente por temporada no treino, ξ = 0,05 a 1 | 1X2 piora em toda a grade (até 1,01707) | piora em todas | não adotado |
| Janela de treino de 3, 5, 7 ou 15 temporadas | 1X2 1,01320 a 1,01655 | 1X2 1,02116 a 1,02207 | sem ganho consistente |
| Taxa global de nível dos ratings, 0 a 0,016 | 1X2 1,01223 a 1,01324; placar piora | 1X2 1,02089 a 1,02141; placar piora | sem ganho consistente |
| Fator de escala fixo nos gols esperados | a validação pede **0,96** (menos gols) | 0,96 piora placar e total | rejeitado: "inflar" pioraria a validação |
| Inflação das células 1×0 e 0×1 (ML no treino) | 1,01286 / 2,72286 | 1,02174 / 2,73797 | 1X2 piora no teste |
| Inflação das células 2×1 e 1×2 (ML no treino) | 1,01309 / 2,72528 | 1,02172 / 2,73614 | 1X2 piora no teste |
| **Dispersão (Conway-Maxwell-Poisson, ν por ML no treino)** | **1,01303 / 2,72375 / 1,79575** | **1,02093 / 2,73443 / 1,78140** | **adotado** |

O ν estimado em cada janela de treino sobe de 1,05 (2013) para 1,17 (2025 e 2026). Teste de razão de
verossimilhança no treino: 2,5 (2013) a 29,3 (2026), significativo a 5% (3,84) a partir da janela
de 2015. Ganho pareado no log loss do placar exato: −0,0015 (erro-padrão 0,0007) na validação,
−0,0035 (0,0015) no teste e −0,016 (0,005) em 2026. Ganho no log loss 1X2: −0,0002 (0,0002),
−0,0004 (0,0003) e −0,0021 (0,0011).

| Partidas | Log loss 1X2 | Brier | RPS | Log loss placar | Log loss total |
|---|---|---|---|---|---|
| Validação, Poisson | 1,01324 | 0,60665 | 0,20691 | 2,72522 | 1,79554 |
| Validação, dispersão | **1,01303** | **0,60652** | **0,20685** | **2,72375** | 1,79575 |
| Teste, Poisson | 1,02133 | 0,61260 | 0,20775 | 2,73797 | 1,78224 |
| Teste, dispersão | **1,02093** | **0,61241** | **0,20768** | **2,73443** | **1,78140** |
| 2026 até 26/10, Poisson | 1,01371 | 0,60759 | 0,20289 | 2,78932 | 1,80967 |
| 2026 até 26/10, dispersão | **1,01158** | **0,60663** | **0,20252** | **2,77304** | **1,80443** |

Com a dispersão, a média prevista não muda (por construção), e a variância prevista do total fica
mais perto da observada. No teste vai de 2,42 para 2,25, contra 2,33 observado. As frequências por
total se aproximam do observado: no teste, 0 gols vai de 9,3 para 8,4 (observado 8,3), 3 gols de
20,6 para 21,4 (23,5) e 5+ de 9,5 para 8,8 (8,9). Mais de 1,5 passa de 68,3 para 69,5 (69,9) e Mais
de 2,5 de 42,4 para 42,7 (44,0). Placares: 1×1 de 12,1 para 13,1 (13,5), 2×1 de 8,5 para 9,2 (10,5)
e 0×0 de 9,3 para 8,4 (8,3). A taxa de empates prevista vai de 26,1% para 26,4% (27,3%).

### Regra de adoção e nível de temporada

Regra fixada no código antes de rodar o relatório (`select_goal_dispersion`). Na validação: o log
loss 1X2 não piora, o log loss do placar exato melhora mais que 0,001, e o log loss da posição final
(simulação da temporada) não piora mais que 0,001.

| Temporadas, ratings dinâmicos | Validação: log loss posição | Validação: cobertura 90% | Teste: log loss posição | Teste: cobertura 90% |
|---|---|---|---|---|
| Poisson, 2.000 simulações (relatório) | 2,2614 | 91,7% | 2,2144 | 86,9% |
| Dispersão, 2.000 simulações (relatório) | 2,2612 | 91,7% | 2,2277 | 86,9% |
| Diferença com 10.000 simulações, semente 7 | −0,0052 (ep 0,0017) | | +0,0053 (ep 0,0029) | |
| Diferença com 10.000 simulações, semente 11 | +0,0004 (ep 0,0027) | | −0,0007 (ep 0,0019) | |

Entre as variantes, os Brier de título, G4 e rebaixamento mudam no máximo 0,0007 e o erro médio dos
pontos no máximo 0,01.

**Decisão: adotada** (`model_config.json`: `goal_dispersion: true`; `MODEL_VERSION` =
`cmp-elo-ad-0.2.0`). As três condições valem na validação. No teste, todas as métricas de partidas
melhoram. No nível de temporada a diferença é ruído de Monte Carlo. Com 2.000 simulações o teste
mostrou +0,013, mas com 10.000 simulações e duas sementes a média é +0,002 no teste e −0,002 na
validação, com erros-padrão de 0,002 a 0,003. Com 2.000 simulações, só trocar a semente ou a ordem
dos sorteios já desloca o log loss de posição em até ~0,015.

As linhas de 10.000 simulações foram rodadas fora do comando `backtest`, com os checkpoints do
relatório. Rodaram sobre o gold de publicação (mesmos placares, ver abaixo), então não somam com as
linhas de 2.000.

O que **não** foi feito: nenhum fator para aumentar a média de gols. A validação pede o contrário
(escala 0,96), e no teste a média já está calibrada. A dispersão não aumenta os gols esperados. Ela
tira probabilidade de 0×0, de jogos de 1 gol e das goleadas e a passa para 1×1, 2×1, 1×2 e totais de
2 a 3 gols. Por isso o placar mais provável continua baixo e fica **mais vezes** 1×1. Nos 61 jogos
restantes de 2026, a moda 1×1 passa de 31 para 43 jogos. A probabilidade da moda fica entre 11% e
14%.

### Achado lateral: rerun sobre a ingestão de publicação

O backtest também foi rodado sobre o gold novo do ADR-0008 (Adão Duque v18 + football-data.org),
gravado durante esta sessão pelo 01. Os placares são os mesmos, mas `match_id` e algumas datas
mudaram. As métricas de partidas ficaram iguais até a 5ª casa. As decisões de temporada com 2.000
simulações **mudaram**:

- dinâmico × fixo na validação: 2,2708 × 2,2538, o que inverteria para ratings fixos;
- a dispersão falharia na terceira condição (2,2619 × 2,2538, com ratings fixos);
- a origem móvel passaria a escolher força latente sd 0,075 para 2023–2026.

A causa é a ordem dos sorteios (`remaining` é ordenado por data e `match_id`), não a informação dos
dados. Esse relatório **não** foi adotado: `data/gold/` ficou com o relatório dos dados do snapshot
publicado, que reproduz exatamente as decisões anteriores. A cópia do rerun ficou fora do
repositório. Antes do passo 11 do ADR-0008, as escolhas de temporada precisam de mais simulações (ou
mais checkpoints) para que a decisão não dependa da ordem dos IDs (ver `status.md`). Feito no passo 11
(seção abaixo): 10.000 simulações e seis sementes.

## Passo 11 do ADR-0008: backtest sobre o gold de publicação (Agente 02, 2026-10-28)

O `data/gold/backtest_report.json` versionado (que vira o `metrics.json` do site) ainda era o
relatório sobre os dados do `brasileirao_dataset`. Ele foi refeito sobre o gold de publicação
(Adão Duque v18 2003–2025 + football-data.org 2026, `sources.json` em `mode: publication`, 9.545
jogos). Comandos, com `BRASILEIRAO_ROOT` apontando para uma cópia dos dados fora do repositório:

- `python -m brasileirao.cli backtest --rules-season 2026 --simulations 2000` (mesmo número de
  simulações do relatório anterior);
- `python -m brasileirao.cli backtest --rules-season 2026 --simulations 10000` (relatório adotado);
- seis sementes (7, 11, 13, 17, 19 e 23) com 10.000 simulações nos 18 checkpoints de validação,
  fora do comando `backtest`, com `prepare_checkpoints` e `score_simulation_variants` e os
  hiperparâmetros do relatório. A semente 7 reproduz exatamente os números do relatório de 10.000.

### Comparação com o relatório anterior

| Item | Anterior (`brasileirao_dataset`, 2.000) | Publicação, 2.000 | Publicação, 10.000 (adotado) |
|---|---|---|---|
| Hiperparâmetros dos ratings | K 10, mando 50, regr. 0,3; A/D 0,015 e 0,15; forma 2 | iguais | iguais |
| Conjunto de variáveis | Elo + ataque/defesa | igual | igual |
| Log loss de validação (escolhido) | 1,013239 | 1,013239 | 1,013239 |
| Teste: log loss / Brier / RPS | 1,02133 / 0,61260 / 0,20775 | 1,02134 / 0,61261 / 0,20775 | 1,02134 / 0,61261 / 0,20775 |
| Teste com dispersão: log loss / placar exato | 1,02093 / 2,73443 | 1,02093 / 2,73441 | 1,02093 / 2,73441 |
| ECE mandante / empate / visitante (p.p.) | 1,55 / 1,17 / 1,57 | 1,44 / 1,17 / 1,56 | 1,44 / 1,17 / 1,56 |
| Validação: log loss posição, dinâmico × fixo | **2,2614** × 2,2681 | 2,2708 × **2,2538** | 2,2651 × **2,2571** |
| Ratings na simulação | dinâmicos | fixos | fixos |
| Dispersão de gols (regra `select_goal_dispersion`) | adotada | rejeitada (2,2619 × 2,2538) | adotada (2,2561 × 2,2571) |
| Inflação de empates / incerteza extra | não / nenhuma | não / nenhuma | não / nenhuma |
| Configuração escolhida, validação: log loss posição / cobertura 90% / MAE pontos | 2,2612 / 91,7% / 4,70 | 2,2538 / 87,5% / 4,70 | 2,2561 / 87,2% / 4,70 |
| Configuração escolhida, teste: log loss posição / cobertura 90% / MAE pontos | 2,2277 / 86,9% / 5,12 | 2,2323 / 83,6% / 5,12 | 2,2411 / 83,1% / 5,12 |
| Configuração escolhida, teste: Brier título / G4 / rebaixamento | 0,0288 / 0,0688 / 0,0899 | 0,0293 / 0,0681 / 0,0909 | 0,0293 / 0,0688 / 0,0915 |

Por que mudou:

- **Partidas: nada relevante.** Os placares de 2003–2025 coincidem nas duas fontes. A diferença na
  5ª casa vem das 138 datas de 2024–2025 que agora estão um dia antes (fuso de Brasília em vez de UTC).
  É o mesmo efeito medido na seção "Deslocamento de data UTC" (+0,000006 de log loss). Uma
  probabilidade de mandante que cruza o limite de uma faixa de calibração muda a contagem de duas
  faixas (613 → 611 e 815 → 817 jogos), e o ECE do mandante cai 0,1 p.p.
- **Temporadas: ruído de Monte Carlo.** Na validação (2013–2018), placares e datas são idênticos.
  Só o `match_id` mudou, e os jogos restantes são ordenados por data e `match_id`
  (`simulation/engine.py:57`). A ordem muda quais números aleatórios cada jogo recebe (N9). Com
  2.000 simulações essa troca sozinha inverteu as três decisões de temporada.

### Sensibilidade à semente (validação 2013–2018, 10.000 simulações por semente)

| Semente | Dinâmico | Fixo | Dinâmico + dispersão | Fixo + dispersão |
|---|---|---|---|---|
| 7 | 2,26509 | 2,25711 | 2,25990 | 2,25608 |
| 11 | 2,26466 | 2,26031 | 2,26507 | 2,25536 |
| 13 | 2,26315 | 2,25759 | 2,26038 | 2,25874 |
| 17 | 2,26362 | 2,26468 | 2,26670 | 2,26620 |
| 19 | 2,26415 | 2,26371 | 2,26696 | 2,26155 |
| 23 | 2,26029 | 2,26167 | 2,25987 | 2,26408 |
| **Média (60.000)** | 2,26349 | **2,26085** | 2,26315 | **2,26033** |
| Cobertura 90%, média | 91,9% | 87,4% | 91,9% | 87,3% |

Diferenças pareadas de log loss de posição (média e erro-padrão entre sementes): dinâmico − fixo
= +0,0027 (0,0016); fixo + dispersão − fixo = −0,0005 (0,0011); dinâmico + dispersão − dinâmico =
−0,0003 (0,0013).

### Decisões

Regra fixada antes de ver as sementes: aplicar as mesmas regras do código à média das seis sementes.

- **Ratings fixos na simulação** (`dynamic_ratings_in_simulation: false`). A média favorece os
  fixos em 0,0027, 1,7 erro-padrão e acima da tolerância de 0,001. O relatório de 10.000 simulações
  chega à mesma escolha.
- **Dispersão de gols mantida** (`goal_dispersion: true`). As condições de partidas valem
  (1X2 1,01324 → 1,01303; placar 2,72522 → 2,72375), e a posição não piora (−0,0005 com fixos).
- **Sem inflação de empates e sem incerteza extra**, como antes. No relatório de 10.000, "sem
  incerteza" (2,2561) empata com a força latente sd 0,05 (2,2566), e a parcimônia escolhe a mais
  simples. A origem móvel escolheria sd 0,10 para 2026 e segue não adotada.
- **Hiperparâmetros dos ratings e conjunto de variáveis: inalterados.**
- **`MODEL_VERSION` = `cmp-elo-ad-0.3.0`.** Muda o comportamento da simulação (fixos em vez de
  dinâmicos) e muda a base de dados (N9). O backtest rodou antes da troca da constante. Por isso o
  rótulo `model_version` do relatório e do `model_config.json` foi trocado à mão, como no
  `cmp-elo-ad-0.2.0`. Os números são do mesmo código.

**Custo da escolha (para a revisão do 06 e do 00).** A diferença na validação está perto do ruído.
Os ratings dinâmicos cobrem melhor o intervalo de 90% nos dois períodos (validação 91,9% × 87,4%;
teste 86,4% × 83,3%) e têm log loss de posição menor no **teste** (2,2133 × 2,2321 na semente 7). A
configuração em produção piora no teste em relação à anterior: log loss de posição 2,2277 → 2,2411
e cobertura de 90% 86,9% → 83,1%. As métricas de partidas não mudam. Escolher dinâmicos olhando o
teste violaria o protocolo. Se o 06 ou o 00 preferirem priorizar a cobertura, o caminho é mudar o
critério antes de rodar de novo, por exemplo com a cobertura como restrição ou com mais
checkpoints por temporada. Não é trocar o resultado à mão.

Limitações: as sementes cobrem só a validação de dinâmico × fixo e da dispersão. A escolha da
incerteza usa uma semente (7) com 10.000 simulações. O teste da configuração final não foi repetido
com outras sementes.

### Revalidação do Agente 06 (passo 12, 2026-10-28): aceito com ressalvas

- **Reprodução**: `python -m brasileirao.cli backtest --rules-season 2026 --simulations 10000`
  (semente 7) num clone limpo da branch `model/backtest-publicacao` (`b656b31`), sobre o gold de
  publicação (`matches_model.csv` SHA-256 `2bfaa90d…0902`, 9.545 jogos). Todas as métricas de partidas e
  de temporada e todas as seleções são idênticas ao relatório versionado. As únicas diferenças (até
  7e-11) estão no ajuste do parâmetro de dispersão (`fitted_nu_by_season`) e nas distribuições de gols
  previstas de 2026, por ponto flutuante.
- **Sementes**: recalculadas dos seis arquivos (10.000 simulações cada). Dinâmico − fixo = +0,0027
  (EP 0,0016), fixo + dispersão − fixo = −0,0005 (0,0011), dinâmico + dispersão − dinâmico = −0,0003
  (0,0013). Sem a semente 7 (já vista antes da regra): dinâmico − fixo = +0,0016 (0,0014). A escolha
  dos fixos não depende dela.
- **Protocolo**: escolha só na validação 2013–2018, sem dado posterior à data de cada checkpoint. A
  regra da média das sementes foi definida depois de o relatório de 10.000 (que já trazia o teste) estar
  pronto. A regra é a do código, e o resultado vai contra o teste, o que afasta escolha guiada pelo
  teste. A regra dinâmico × fixo do código não tem tolerância. Os fixos também são o modo mais simples.
- **Relatórios versionados**: só agregados. Nenhum identificador de clube ou de jogo do gold aparece em
  `backtest_report.json` nem em `model_config.json`.
- **Métricas aceitas (`cmp-elo-ad-0.3.0`: ratings fixos, dispersão de gols, sem inflação de empates, sem
  incerteza extra)**: partidas, teste 2019–2025: log loss 1,0213, Brier 0,6126, RPS 0,2078. Temporadas,
  validação: log loss de posição 2,2561, cobertura do intervalo de 90% 87,2%, MAE dos pontos 4,70.
  Teste: 2,2411, 83,1%, 5,12.
- **Ressalva (integridade da interface)**: o intervalo rotulado como 90% cobriu 83,1% no teste.
  Antes de publicar com esta versão, "Como calculamos" precisa dizer que o modo em produção é o de
  ratings fixos, dar a cobertura medida dele e usar o MAE dele (`season_simulation.overall.fixed`). Hoje
  usa o dinâmico.
- **Critério**: não muda nesta versão. Um critério que leve em conta a cobertura (restrição ou
  calibração do intervalo) tem de ser registrado aqui antes da próxima rodada do backtest. Se for adotado
  agora, depois de ver estes resultados, fica marcado como decisão a posteriori, e a confirmação passa a
  ser prospectiva (rodadas de 2026 em diante).

## Histórico publicado e `MODEL_VERSION` (Agente 00, 2026-10-28)

Registro pedido pela Decisão 3 do ADR-0008 (adendo confirmado, ajuste 1). O site é reconstruído do zero a
cada execução do `publish-site.yml`, com `simulate --history-from-round 1`. Por isso:

- **Um `MODEL_VERSION` novo implica recálculo da história publicada.** Na execução seguinte, todos os
  pontos de `probability-history.json` são refeitos com o modelo novo. O commit que muda
  `MODEL_VERSION` (`src/brasileirao/config.py`) registra nesta seção a versão antiga, a nova e o motivo,
  e avisa que a curva do site vai mudar inteira.
- **Cada ponto declara a origem**: `generated_at` (ISO com fuso), `model_version` e `reconstructed`. O
  `seasons.json` traz `history_mode` (`reconstructed` ou `recorded`). Regra e contrato: ADR-0008,
  "Implementação do ajuste 1".
- **O que o 06 audita**: no modo `reconstructed`, nenhum ponto pode usar partida posterior à sua
  `reference_date` (já coberto pelos testes de validação temporal), e todos os pontos de uma mesma
  execução têm o mesmo `model_version`. Um ponto com `model_version` diferente indica mistura de
  execuções, e a interface mostra o aviso B de D-034.

| Data | `MODEL_VERSION` anterior | Novo | Motivo | História recalculada |
|---|---|---|---|---|
| — | — | `cmp-elo-ad-0.2.0` (vigente em 2026-10-28) | linha de base do registro | sim, a cada execução |
| 2026-10-28 | `cmp-elo-ad-0.2.0` | `cmp-elo-ad-0.3.0` | backtest sobre o gold de publicação (passo 11 do ADR-0008); ratings fixos na simulação (validação, média de 6 sementes) | sim, a curva inteira muda na execução seguinte |

## Série B (ADR-0010, 2026-10-29)

Modelo `serie-b-0.1.0+cmp-elo-ad-0.3.0`: o modelo e os hiperparâmetros da Série A, sem ajuste próprio.
Ratings só com jogos da Série B desde 2018; modelo de gols treinado com as temporadas anteriores à de
teste, a partir de 2019. Relatório: `data/gold/serie_b_backtest_report.json`
(`python -m brasileirao.serie_b.cli backtest`, 28 s).

Partidas, walk-forward 2021–2025 (1.900 jogos):

| Modelo | Log loss | Brier | RPS | Log loss do placar |
|---|---|---|---|---|
| Taxa base | 1,0545 | 0,6363 | 0,2142 | 2,6875 |
| `elo_attack_defense` | **1,0404** | **0,6264** | **0,2096** | **2,5955** |

Log loss por temporada (modelo x taxa base): 2021 1,0644 x 1,0753; 2022 1,0271 x 1,0406;
2023 1,0453 x 1,0628; 2024 1,0136 x 1,0324; 2025 1,0516 x 1,0612. O modelo ganha em todas. O ganho é
menor que na Série A, o que é coerente com uma divisão mais equilibrada.

Temporadas, checkpoints nas rodadas 19, 28 e 33 de 2021–2025 (2.000 simulações, semente 7, ratings
fixos). "4 primeiros" era o acesso nessas temporadas; o chute fixo dá Brier 0,16:

| Rodada | Brier 4 primeiros | Brier rebaixamento | Log loss da posição | MAE dos pontos | Cobertura do IC 90% |
|---|---|---|---|---|---|
| 19 | 0,1058 | 0,0965 | 2,4817 | 5,05 | 0,84 |
| 28 | 0,1031 | 0,0851 | 2,1794 | 3,90 | 0,86 |
| 33 | 0,0632 | 0,0547 | 1,7266 | 2,32 | 0,93 |

Limitações: datas de 2025 vêm do calendário do openfootball (aproximadas); 2026 não pode ser testado
(ordem imputada); o intervalo de 90% é estreito no meio da temporada (0,84 na rodada 19); o backtest por
temporada treina a partir de 2018 (`prepare_checkpoints` fixa 2006 como primeira temporada), enquanto o
de partidas e a previsão começam em 2019. Quem não jogou a Série B no ano anterior (rebaixados da
Série A e promovidos da Série C) começa com a força média de quem deixou a divisão, o que tende a
subestimar os rebaixados da A no início da temporada. O W.O. de 2019 (Cuiabá 3 x 0 Figueirense) entra
nos ratings como placar. Parecer do 06: aprovado com condições, resolvidas (status.md).

### Série B: hiperparâmetros próprios (`serie-b-0.2.0`, 2026-10-29)

Protocolo do ADR-0006: escolha nas temporadas de validação 2020–2022 e teste só relatado em 2023–2025
(`python -m brasileirao.serie_b.cli tune`, 3 min; relatório `data/gold/serie_b_tuning_report.json`,
configuração `data/gold/serie_b_model_config.json`).

| Parâmetros | Log loss validação | Log loss teste |
|---|---|---|
| Série A (`cmp-elo-ad-0.3.0`) | 1,0486 | 1,0369 |
| **Série B calibrados** (adotados) | **1,0474** | **1,0365** |

Mudanças: regressão do Elo entre temporadas 0,30 → 0,15; aprendizado de ataque/defesa 0,015 → 0,03 e
regressão 0,15 → 0,50; janela da forma 2 → 12 jogos. K = 10 e mando 50 iguais. O ganho no teste é
pequeno (0,0004), mas a escolha seguiu a regra fixada antes de rodar.

Incerteza da simulação (mesma grade da Série A, checkpoints nas rodadas 19, 28 e 33, 2.000
simulações): na validação, sem incerteza teve o menor log loss da posição (2,0711; força 0,1: 2,0798),
então fica sem incerteza extra. No teste, com a variante escolhida, a cobertura do intervalo de 90% é
0,93 (rodada 19), 0,92 (28) e 0,92 (33). A sub-cobertura de 0,84 da versão 0.1.0 na rodada 19 foi medida
em 2021–2025, e estes números em 2023–2025: as bases diferem, então a comparação é indicativa, não prova
que o problema sumiu.

Backtest exibido no site (só 2023–2025, porque 2020–2022 entraram na calibração): log loss 1,0365 contra
1,0521 da taxa base em 1.140 jogos; na rodada 33, Brier de "4 primeiros" 0,089 e de rebaixamento 0,069
(chute fixo 0,16), cobertura 0,92.

## Premier League e LaLiga (ADR-0011, 2026-10-29)

Modelo `ligas-0.1.0+cmp-elo-ad-0.3.0`. Protocolo do ADR-0006: validação 2020/21–2022/23, teste só relatado
2023/24–2025/26 (`python -m brasileirao.leagues.cli <liga> tune`; relatórios
`data/gold/league_tuning_report_<liga>.json`). A primeira temporada do histórico só aquece os ratings.

| Liga | Log loss validação (Série A / calibrados) | Teste (Série A / calibrados) | Taxa base no teste | RPS teste (taxa base) |
|---|---|---|---|---|
| Premier League | 0,9877 / 0,9874 | **0,9821** / 0,9810 | 1,0729 | 0,2012 (0,2323) |
| LaLiga | 1,0003 / 0,9994 | **0,9683** / 0,9680 | 1,0652 | 0,1933 (0,2253) |

Os calibrados ganharam por menos que a tolerância de parcimônia (0,001) na validação, então ficam os
parâmetros da Série A nas duas ligas. Incerteza da simulação escolhida pelo log loss da posição na validação:
força latente 0,1 na PL (1,8326 contra 1,8906 sem incerteza) e 0,025 na LaLiga (1,9023 contra 1,9070).

Teste por checkpoint (variante escolhida, 2.000 simulações):

| Liga | Rodada | Brier título | Brier top 4 | Log loss da posição | MAE pontos | Cobertura IC 90% |
|---|---|---|---|---|---|---|
| PL | 10 | 0,020 | 0,068 | 2,369 | 7,39 | 0,90 |
| PL | 19 | 0,013 | 0,037 | 2,014 | 5,34 | 0,88 |
| PL | 28 | 0,014 | 0,040 | 1,896 | 3,79 | 0,92 |
| LaLiga | 10 | 0,026 | 0,018 | 2,155 | 5,34 | 0,87 |
| LaLiga | 19 | 0,021 | 0,024 | 2,148 | 4,92 | 0,85 |
| LaLiga | 28 | 0,002 | 0,027 | 1,832 | 3,58 | 0,88 |

Limitações: na LaLiga o intervalo de 90% cobre 85–88% (estreito); o backtest por temporada ordena com os
critérios da Série A (só empates exatos mudam) e não mede rebaixamento (o helper conta 4 rebaixados);
ratings fixos no que falta da temporada.

### Remedição com as zonas e o desempate da própria liga (ADR-0023, R3; 2026-12-23)

Relato, não reescolha: a configuração congelada (`league_model_config_<liga>.json`, incerteza escolhida no
`league_tuning_report_<liga>.json`) foi medida de novo. Nada disso muda: o `MODEL_VERSION`, o `model_config`, o
relatório de tuning e o que está publicado (ADR-0018). Relatórios novos em
`data/gold/league_backtest_zones_<liga>.json` (`python -m brasileirao.leagues.cli <liga> backtest-zones`; mesmas
2.000 simulações e semente 7).

- **O que estava errado** (verificado no código):
  - `_score_checkpoint` contava os 4 últimos como rebaixados em qualquer competição;
  - a classificação real (`actual_final_order` → `rank_table`) e a simulada (`SeasonSimulator`) usavam a ordem da
    Série A, sem o `tiebreak_order` da liga.
- **Correção:**
  - a zona vem de `SeasonRules.relegation_count` (3 na PL e na LaLiga, 4 na Série A);
  - com a ordem no vocabulário das ligas, a classificação real usa `leagues.ranking.resolve_order` e a simulação usa
    o `LeagueSimulator`, o mesmo motor da produção das ligas;
  - Série A e Série B seguem pelo caminho antigo, sem mudança de número (teste de igualdade em
    `tests/unit/test_backtest_zones.py`).
- **Reprodução:** com a régua antiga (ordem da Série A e 4 rebaixados), o código corrigido reproduz o teste do
  relatório de tuning com diferença máxima 0,0 nas duas ligas.

| Liga | Rodada | Brier título | Brier top 4 | Brier rebaixamento (3) | Log loss da posição | MAE pontos | Cobertura IC 90% |
|---|---|---|---|---|---|---|---|
| PL | 10 | 0,020 | 0,068 | 0,043 | 2,326 | 7,39 | 0,90 |
| PL | 19 | 0,013 | 0,036 | 0,018 | 1,952 | 5,34 | 0,88 |
| PL | 28 | 0,014 | 0,040 | 0,007 | 1,783 | 3,79 | 0,92 |
| LaLiga | 10 | 0,027 | 0,019 | 0,055 | 2,197 | 5,34 | 0,87 |
| LaLiga | 19 | 0,021 | 0,004 | 0,080 | 2,202 | 4,92 | 0,85 |
| LaLiga | 28 | 0,002 | 0,003 | 0,059 | 1,871 | 3,58 | 0,88 |

- **Brier de rebaixamento no teste (média dos 9 checkpoints):**

  | Liga | Antes (4 últimos, ordem da Série A) | Agora (3 últimos, ordem da liga) | Validação, agora |
  |---|---|---|---|
  | Premier League | 0,0633 | **0,0225** | 0,0566 |
  | LaLiga | 0,0897 | **0,0648** | 0,0768 |

  Referência (prever só a proporção 3/20): 0,1275.
- **Outras métricas:**
  - MAE e cobertura não mudam, porque não dependem da ordem;
  - título, top 4 e log loss da posição mudam pouco, pela ordem de desempate (LaLiga: confronto direto antes do
    saldo).
- **R5:** a cobertura da LaLiga segue 0,85–0,88, então o R5 continua amarelo pelos limiares propostos do ADR-0023.
- **Entrada:** histórico openfootball fixado nos pins (commit e SHA-256), lido pelo mesmo `history_records` da
  produção. Não havia silver local, porque falta a ingestão do football-data.org da temporada corrente, que o
  backtest não usa.

## Champions League (ADR-0012, 2026-10-29)

Modelo `champions-0.1.0+cmp-elo-ad-0.3.0`: Elo único entre ligas e modelo de gols `elo_only` com dispersão,
treinado só com jogos das copas europeias das 4 temporadas anteriores. Escolha na validação (Champions 2023/24),
teste só relatado (2024/25 e 2025/26). Relatório: `data/gold/champions_tuning_report.json`
(`python -m brasileirao.europe.cli tune`).

| Jogos da Champions | Taxa base | Modelo |
|---|---|---|
| Validação 2023/24 (125) | 1,0459 | 0,9286 |
| **Teste 2024/25–2025/26 (378)** | 1,0145 | **0,9186** (RPS 0,2021 contra 0,2374) |

Temporadas (corte depois das rodadas 4 e 6 da fase de liga, 20 mil simulações; referência = Brier de prever só a
proporção):

| Temporada | Rodada | Top 8 | Playoff | Eliminado | Quartas | Semi | Log loss do campeão (uniforme 3,58) |
|---|---|---|---|---|---|---|---|
| 2024/25 | 4 | 0,136 (0,173) | 0,183 (0,247) | 0,053 (0,222) | 0,154 (0,173) | 0,084 (0,099) | 3,64 |
| 2024/25 | 6 | 0,061 (0,173) | 0,079 (0,247) | 0,017 (0,222) | 0,128 (0,173) | 0,074 (0,099) | 3,75 |
| 2025/26 | 4 | 0,121 (0,173) | 0,257 (0,247) | 0,141 (0,222) | 0,086 (0,173) | 0,058 (0,099) | 1,86 |
| 2025/26 | 6 | 0,126 (0,173) | 0,277 (0,247) | 0,155 (0,222) | 0,083 (0,173) | 0,050 (0,099) | 1,96 |

Leitura: o modelo ganha da referência em quase tudo; em 2025/26 a faixa do playoff ficou pior que a referência,
numa fase de liga muito embolada (do 5º ao 8º com 16 pontos; Real Madrid 9º e Inter 10º). O campeão é um evento
por temporada: duas temporadas não medem esse número (2024/25 pior que o chute uniforme, 2025/26 bem melhor).
Limitações: parâmetros na borda da grade com superfície plana; clubes de fora das 7 ligas medidos só pelos jogos
europeus; EL e Conference de 2025/26 ausentes; ratings fixos no resto da competição.

## Mundial de LoL (ADR-0013, 2026-10-30)

Elo em dois níveis (liga + time), só com eventos internacionais. Escolha na validação (Mundial 2025 e MSI 2026),
teste nas séries já jogadas do Mundial 2026 (até 29/10). Log loss (menor é melhor; moeda = 0,693):

| Conjunto | Mapas | Séries | Por mapa | Por série |
|---|---|---|---|---|
| Validação (escolhido: `k_league` 24, `k_team` 8, regressão 1,0) | 155 | 61 | 0,632 | 0,668 |
| Teste, Mundial 2026 | 61 | 34 | 0,655 | 0,649 |
| Teste, só liga (`k_team` 0) | 61 | 34 | 0,654 | 0,640 |
| Elo só por time: validação 0,669 a 0,670; teste | 61 | — | 0,681 a 0,731 | — |

- O modelo supera a moeda no teste, mas a amostra é pequena (61 mapas): a diferença para "só liga" está dentro
  do ruído. O ganho vem quase todo da força da liga.
- Simulação com dados reais (20.000, semente 2026): somas 8, 4, 2 e 1 por fase; gate com 0 achados.
- `pytest tests/unit/test_esports.py`: 19 testes sintéticos (parser, Elo, série, simulação, gate).

## Critério de avaliação prospectiva de 2027 (ADR-0018, pendência 1; Agente 00, 2026-12-09) — revisado pelo 06 em 2026-12-10 (aprovado com ressalvas, ajustes aplicados)

Registrado **antes** de qualquer previsão de 2027. Vale para a Série A 2027. Nas outras competições, a avaliação
de 2027 é só descritiva (página de desempenho), sem decisão de modelo, salvo critério próprio registrado aqui
antes do início da temporada delas. Nenhum número abaixo foi calculado: é a regra, não o resultado.

**Modelos comparados** (mesma rodada, mesmos jogos, mesma semente e mesmo número de simulações):

| Papel | Configuração | Para quê |
|---|---|---|
| `published` | `cmp-elo-ad-0.3.0+kalman-h003b+sog-h005b` (ADR-0021 e ADR-0022) | o que o site mostrou |
| `shadow` S0 | `cmp-elo-ad-0.3.0` sem as duas chaves (produção de 2026) | "produção anterior" do ADR-0021; referência do SOG |
| `shadow` S1 | só o SOG (`shot_features` ligado, variância por clube zerada) | diagnóstico: isola o efeito do Kalman (não decide) |

Configurações de S0 e S1: `configuration_variants` em `src/brasileirao/validation/report.py` (`reference_2026` e
`sog_only_2027`), a mesma fonte usada por `src/brasileirao/prospective_run.py`.

Se o 02 precisar de menos simulações nos sombras (ADR-0018, item 3), registra antes o erro de Monte Carlo de cada
métrica de temporada. Diferença menor que duas vezes esse erro conta como empate.

**Unidade e elegibilidade**
- Uma gravação por rodada e modelo, escolhida pelas regras de `eligible_by_round`
  (`src/brasileirao/storage/prospective_archive.py`): `reconstructed = false`, `reference_date` antes do dia do
  primeiro jogo e `generated_at` antes do primeiro pontapé inicial. Além disso, a leitura exige `kind = official`
  e identifica S0 e S1 pelo sufixo `+shadow-s0`/`+shadow-s1` do `model_version` (o manifesto não tem campo próprio).
- O jogo é avaliado com a gravação da rodada dele, mesmo que tenha sido adiado. Jogo sem placar `finished` fica
  fora. Nenhum resultado é imputado.
- Comparação pareada: rodada sem gravação elegível de algum dos três modelos sai dos três. Se mais de 10% das
  rodadas saírem, a comparação da temporada é **inconclusiva**, e o 06 registra as lacunas.

**Métricas de partidas** (isolam o SOG: a variância do Kalman só vai para a simulação da temporada, nunca para as
probabilidades de partida; verificado pelo 06 em `src/brasileirao/pipeline.py:266,316` e `:507-571`)
- Log loss 1X2, log loss de placar e log loss de clean sheet (ADR-0022, item 9). Descritivas: Brier e RPS.
- Estatística: diferença média por jogo, `published − S0`, com IC 95% por bootstrap em blocos de rodada
  (10.000 reamostragens, semente 2027).
- Regra do SOG, transcrita do ADR-0022, item 9, e aplicada na virada para 2028: se o `published` for pior que S0 nas
  três métricas, a chave `shot_features` sai do `model_config.json`. Caso contrário, fica.
- O IC é informativo e não muda a regra. "Confirmado" (IC inteiro abaixo de 0 no 1X2) é só rótulo de relatório.

**Métricas de temporada** (isolam o Kalman: `published` × S1)
- Faixa de 90% dos pontos finais: coberta quando os pontos finais do clube ficam dentro da faixa publicada naquela
  rodada. Taxa pelas rodadas 1–37 × 20 clubes, no geral e por fase (1–12, 13–25, 26–37).
- Log loss da posição final; Brier de título, G4 e rebaixamento.
- IC 95% por bootstrap por clube: os 37 registros de um clube contam como um bloco, porque são correlacionados.
- Regra do ADR-0021, item 3, transcrita e aplicada na virada para 2028: comparação `published` × S0 ("produção
  anterior"). A variância volta a zero se a cobertura do `published` ficar **abaixo** da de S0, ou se o log loss de
  posição dele for **maior** que o de S0. Estimativa pontual, sem tolerância.
- `published` × S1 é diagnóstico: separa o efeito do Kalman do efeito do SOG nas métricas de temporada. Não decide.
- Definições: a faixa é um intervalo fechado de pontos inteiros (`points_interval_90`, extremos incluídos). O log loss
  de posição usa piso de probabilidade 1e-12.

**Critério da faixa de 90%** (integridade da interface, independente da troca de modelo)
- Alvo: 88–92% no geral e nas rodadas 1–12 (mesma faixa pré-registrada do H003b).
- Uma temporada não basta para um veredito firme. Estimativa do 06 (inferida, com a correlação entre registros do
  mesmo clube assumida, não medida): para firmar a faixa 88–92%, cerca de 12–20 temporadas; para detectar uma
  falha grosseira (cobertura ≤ 84%), cerca de 6–10. Os "2–3 temporadas" do ADR-0018 são otimistas. Antes do primeiro
  ensaio, o 06 mede essa correlação no backtest 2019–2025 e substitui a estimativa aqui.
- Com uma temporada, o IC por clube só descreve: ele depende da temporada observada e sai estreito demais para
  generalizar.
- Decisão do dono (2026-12-11): 12–20 temporadas é horizonte longo demais para decidir, e 2–3 é pouco. A avaliação
  da faixa trabalha com um horizonte maior que 2–3 temporadas, acumulado e reavaliado a cada virada. O número de
  temporadas fica em aberto até o 06 medir a correlação no backtest. Enquanto isso, nenhuma temporada isolada muda a
  faixa publicada, e as regras de virada do ADR-0021 e do ADR-0022 continuam valendo como estão.
- Ação durante a temporada, sem mudar o modelo congelado: se a cobertura acumulada do `published` ficar abaixo de
  88% em qualquer checkpoint a partir da rodada 13, "Como calculamos" e `/modelo/` passam a dar a cobertura medida
  ao lado do rótulo "90%". Isso é texto, não modelo.

**Proibido durante 2027**
- Trocar o `MODEL_VERSION` publicado por causa destes números (ADR-0018, item 2). Só bug justifica troca, com as
  duas versões gravadas.
- Mudar este critério depois da primeira gravação oficial. Qualquer mudança posterior fica marcada como a
  posteriori, e a confirmação passa para 2028.

## H010b: xG próprio por chute contra SOG (3, 8) (sem card, 2026-12-08) — rejeitada

Notebook `notebooks/hipoteses/H010b_xg_proprio_vs_sog.ipynb`, com detalhes em `notebooks/hipoteses/INDEX.md`. O
protocolo e o critério foram pré-registrados no commit `17c77b5`.

Dados:
- chutes e jogos do H010a (ESPN `commentary`, 2018–2026, fora do Git; uso autorizado só para pesquisa);
- gold `brasileirao_dataset@c12621a` (`2bdcddfd…b431f`).

Desenho:
- Nível 1: modelo de chute (alvo `is_goal`, sem `shot_type`), treinado só em temporadas anteriores. 48 jogos ficam
  excluídos (commentary < 80% do boxscore ou gols divergentes).
- Nível 2: xG somado por clube e jogo, com média até a véspera, no modelo de gols de produção.
- Linha de base: `cmp-elo-ad-0.3.0 + SOG (3, 8)`, com o SOG recalculado dos `summary` de 2018–2026. Os arquivos do
  H005, com SOG desde 2010, não estão neste ambiente.

As 4 sanidades deram 0,0:
- embaralhar o desfecho de chutes futuros;
- embaralhar o xG e o SOG de jogos futuros;
- corromper placares futuros;
- reproduzir a produção.

Resultados:
- Modelo de chute escolhido: logística L2 com zona, corpo, origem, pênalti, assistência, distância e ângulo.
  - Fora da amostra 2019–2026: AUC 0,828, Brier 0,0650, log loss 0,2335 (taxa-base 0,3085), ECE 0,0022.
  - Calibrado por decis em todas as temporadas.
  - O HGB calibrado empata (0,2336).
- Validação 2020–2021: as 6 variantes ficam piores que o `SOG (3, 8)`. Isso vale para o modo A (xG substitui) e para
  o modo B (xG somado), com meias-vidas (3, 8), (5, 5) e (5, 10).
  - Δ 1X2: de +0,0020 a +0,0047.
  - Δ placar: de +0,0033 a +0,0074.
  - Nenhuma variante foi elegível.
- Teste 2022–2025 (1.520 jogos), modo B (5, 10), só informativo:
  - 1X2: −0,0010 (IC 95% −0,0021 a +0,0002);
  - placar: −0,0003 (IC −0,0021 a +0,0017);
  - SG: casa +0,0005, fora −0,0003 (IC cruzando 0).
- 2026: todas as variantes ficam negativas no 1X2 (−0,0007 a −0,0022), sem IC fora do zero.

**Não adotar.** O xG não substitui o `SOG (3, 8)`.
- Somado ao SOG, o sinal no teste é pequeno e não significativo.
- Na validação, o coeficiente do xG foi estimado com só uma ou duas temporadas de xG. Esse é o principal limite deste
  teste.

## H011: ritmo de gols e cartão vermelho no modo ao vivo (card cerebro-operacao#89, 2026-12-08) — aprovada (pesquisa)

Notebook `notebooks/hipoteses/H011_ao_vivo_vermelho_e_ritmo.ipynb`, com detalhes em `notebooks/hipoteses/INDEX.md`.
Protocolo pré-registrado no commit `e9c8a76`.

Dados e desenho:
- `keyEvents` dos 3.419 `summary` da ESPN em cache (2018–2026, sem requisição nova; uso autorizado só para pesquisa).
  3.389 jogos são utilizáveis.
- λ pré-jogo de produção em walk-forward.
- Linha de base: o modelo do navegador, Poisson × (95 − m)/95, sem expulsão.
- Variantes: curva empírica da fração de gols restante (A), fator do vermelho (B) e os dois (C), estimados só em
  temporadas anteriores.
- Janelas: validação 2019–2021, teste 2022–2025, 2026 à parte; 2018 só serve de treino.
- As 3 sanidades deram 0,0.

Resultados no teste (média dos checkpoints 15/30/45/60/75 por jogo):

| Variante | Δ 1X2 (IC 95%) | Δ placar restante (IC 95%) | 2026 1X2 / placar |
|---|---|---|---|
| A: ritmo | −0,0024 (−0,0038 a −0,0010) | −0,0040 (−0,0076 a −0,0007) | −0,0027 / −0,0065 |
| B: vermelho | −0,0023 (−0,0055 a +0,0009) | −0,0059 (−0,0103 a −0,0015) | −0,0027 / −0,0015 |
| C: ritmo + vermelho | −0,0044 (−0,0081 a −0,0010) | −0,0087 (−0,0145 a −0,0031) | −0,0054 / −0,0080 |

- As 3 variantes foram aprovadas pela regra pré-registrada. Pela parcimônia, recomenda-se **C**: contra A, o placar
  restante melhora −0,0047 (IC −0,0087 a −0,0006).
- Fatores de 2026, estimados em 2018–2025:
  - fração restante no minuto 45 de 0,554, contra 0,526 do modelo atual; no minuto 75, 0,239 contra 0,211;
  - com um a menos, a taxa vira 0,69×; a do adversário, 1,56×.
- O modelo atual subestima os gols restantes em todos os checkpoints (no minuto 75, 0,51 previsto contra 0,58
  observado). A e C corrigem a média.

**Integração pendente de decisão** (Agentes 00 e 05; modelo sombra do ADR-0018). O feed ao vivo precisa trazer os
cartões vermelhos para B e C. `src/` e `apps/web/` não mudaram.

### H011c: curva de ritmo minuto a minuto na Variante C (card cerebro-operacao#89, 2026-12-09) — pré-registro

Escrito e versionado antes de rodar. Não reescolhe a variante: compara a Variante C como está na `main` com a mesma
Variante C usando a curva por minuto.

Dados:
- `keyEvents` dos `summary` da ESPN da Série A 2018–2026 (jogos encerrados). Recoleta do card #189, guardada fora do
  repositório no acervo privado. Leitura de gols e vermelhos, regra de jogo utilizável e λ pré-jogo de produção em
  walk-forward: iguais ao H011 (`notebooks/hipoteses/h011_ao_vivo.py`).
- Placar oficial: gold de pesquisa reconstruído do `brasileirao_dataset@c12621ae` com o código da `main` desta
  branch. O SHA-256 vai no notebook e pode diferir do gold do H011.

Modelos comparados (gols restantes ~ Poisson independente por lado):
- **C atual:** a curva da `main` (`apps/web/assets/live-model.js`). Os pontos 15/30/45/60/75 vêm da curva empírica do
  treino. As âncoras são 1,0 no minuto 0 e o piso de 0,01 no minuto 95, com interpolação linear entre os pontos.
- **C completa:** uma fração restante por minuto inteiro, de 0 a 95, tirada da mesma curva empírica do treino.
  - Minutos 1 a 89: a regra do checkpoint do H011, que inclui os gols com minuto-base ≤ m do seu tempo; no 45, entram
    os acréscimos do 1º tempo.
  - Minuto 0: 1,0.
  - Minutos 90 a 95: interpolação linear do valor do minuto 89 até o piso de 0,01 no 95, o mesmo fim da C atual. O
    feed da ESPN mostra todo o acréscimo do 2º tempo como 90', então zerar a curva no 90 exigiria uma regra nova.
  - Entre minutos inteiros: interpolação linear.
- **Suavização:** nenhuma além da própria acumulação. A curva é a distribuição acumulada empírica dos gols, monotônica
  por construção, sem parâmetro livre.
- **Vermelho:** κ re-estimado em cada variante com a própria curva como exposição, como na Variante C do H011.

Janelas (walk-forward):
- Treino 2018–2025. Curva e κ da temporada S usam só jogos utilizáveis de temporadas < S.
- Teste: 2022–2025. **2026** é a amostra nova, com a curva e os κ de 2018–2025.

Métricas:
- Log loss do 1X2 final e do placar restante exato.
- No minuto m, o estado (placar e vermelhos) só usa eventos até m, pela regra do checkpoint.
- **Métrica principal:** média por jogo nos minutos inteiros de 1 a 89, pareada C completa − C atual. IC 95% por
  reamostragem de 2.000 jogos, semente 2027.
- Relatados à parte: os checkpoints 15/30/45/60/75 do H011 e o minuto 90.

Sanidades (as duas têm de dar 0,0):
1. Corromper os eventos das temporadas ≥ S não muda a curva nem os κ de S.
2. Embaralhar os eventos depois de m não muda as taxas previstas em m.

Paridade: a curva e a probabilidade final do JS e do Python diferem no máximo 1e-9, conferido por teste.

Veredito:
- **APROVADA** se, no teste 2022–2025 e em 2026, a diferença média da C completa contra a C atual for ≤ +0,001 no log
  loss do 1X2 e também no do placar restante.
- **REJEITADA** caso contrário.
- O padrão da flag continua `atual`; trocar o padrão é decisão do dono.

#### H011c: resultado — aprovada

Script `notebooks/hipoteses/h011c_curva_por_minuto.py`; agregados em `notebooks/hipoteses/h011c_resultados.json`, sem ID
nem nome (B1).

Dados:
- Recoleta de 2026-12-09: 3.419 `summary` de 3.419 jogos esperados, sem falha. O hash concatenado está no JSON.
- 3.389 jogos utilizáveis, a mesma contagem do H011, e nenhum sem λ. A tabela de chutes dá 86.874 linhas, a mesma
  contagem do H010a.
- Gold de pesquisa com SHA-256 `1163f2d6…`. É diferente do gold do H011 (`2bdcddfd…`): mesma revisão da fonte, código
  mais novo.
- As 2 sanidades deram 0,0.
  - A sanidade 2 só cobre os vermelhos: as taxas previstas dependem do estado só pelo saldo de expulsões, então
    embaralhar gols futuros não a testa. O placar entra na probabilidade depois das taxas e não passa por ela.

Média por jogo nos minutos 1–89 (C completa − C atual, IC 95%):

| Janela | Jogos | Δ log loss 1X2 | Δ log loss placar restante |
|---|---|---|---|
| Teste 2022–2025 | 1.519 | −0,00026 (−0,00045 a −0,00007) | −0,00022 (−0,00072 a +0,00024) |
| 2026 (amostra nova) | 380 | −0,00040 (−0,00081 a +0,00003) | −0,00099 (−0,00207 a +0,00009) |

- Veredito: **APROVADA**. Nas duas janelas e nas duas métricas, a diferença fica abaixo do limite de +0,001.
- O ganho está entre os pontos de controle: no 1X2 do teste, −0,00082 nos minutos 31–44 e −0,00077 nos minutos
  76–89. Nos checkpoints 15/30/45/60/75 as duas variantes empatam (+0,00002 no 1X2 do teste).
  - As faixas 31–44 e 76–89 são análise a posteriori, só explicativa: não estavam no pré-registro e não entram no
    veredito (auditoria do Agente 06, 2026-12-14).
- **Minuto 90 (informativo):** a C completa piora, com +0,0078 no 1X2 do teste e +0,0091 em 2026, e +0,019 no placar
  restante do teste e +0,023 em 2026 (`h011c_resultados.json`, `informativo`). Nessa avaliação, o
  estado no 90 já inclui todos os gols do acréscimo, e a C completa deixa 0,0763 de fração restante, contra 0,0672 da
  C atual.
  - No feed ao vivo, porém, a ESPN mostra 90' durante todo o acréscimo, e essa amostra não diz qual fração vale no meio
    dele.
  - A regra de 90 a 95 foi a do pré-registro e não foi reajustada.
  - O produto chega aos minutos 46–48 e 91–95: o `clockMinute` de `apps/web/assets/live-round.js` e
    `league-live.js` avança o minuto pelo tempo desde a última atualização, com teto `FIRST_HALF_CAP = 48` e
    `SECOND_HALF_CAP = 95`. O H011c não avaliou esses minutos; o H011d trata o acréscimo.
- Ajuste de 2026 (treino 2018–2025, 3.009 jogos utilizáveis):
  - curva com 96 valores, um por minuto (0,5538 no intervalo);
  - κ com a curva por minuto como exposição: 0,665 com um a menos e 1,515 para o adversário. O comparador (C atual)
    reajustado no mesmo walk-forward dá 0,678 e 1,545 (`h011c_resultados.json`, `ajuste_2026.kappa`). A versão
    anterior deste texto citava 0,686 e 1,559, que não saem deste ajuste.

**Integração:**
- `apps/web/assets/live-model.js` e `src/brasileirao/live_model.py` passam a usar, só atrás da flag `h011c`, a curva
  por minuto arredondada a 4 casas, com os novos κ.
- A paridade JS × Python é de no máximo 1e-9 na curva e na probabilidade final, conferida por teste.
- O padrão da flag continua `atual`.

### H011d: acréscimos `45+` e `90+` no ao vivo (cards cerebro-operacao#206 e #89, 2026-12-14) — pré-registro

Escrito e versionado antes de rodar, também em `notebooks/hipoteses/H011d_acrescimos_ao_vivo.ipynb`. Não muda
`src/` nem `apps/web/`. Referência: a `h011c` da `main`, com a mesma curva por minuto e os mesmos κ, recalculados em
walk-forward como no H011c.

**Problema.** O feed da ESPN mostra `45'+k'` e `90'+k'`, e hoje o minuto ao vivo vira 45 e 90. Com isso, a `h011c`:
- no acréscimo do 1º tempo, usa a fração do intervalo (0,5538), como se os gols do acréscimo já tivessem acontecido;
- em todo o acréscimo do 2º tempo, usa a fração fixa do minuto 90 (0,0763).

Dados:
- Os 3.419 `summary` da ESPN 2018–2026 em cache, sem requisição nova.
- Eventos, jogo utilizável, λ pré-jogo de produção em walk-forward e gold de pesquisa: iguais ao H011c.
- Duração real do acréscimo: o `+k` do relógio dos `keyEvents` `Halftime` (1º tempo) e `End Regular Time` (2º
  tempo). Jogo sem esses eventos fica sem pontos de acréscimo; a contagem vai no resultado.

Pontos de avaliação de cada jogo (o estado só usa eventos com chave ≤ a do ponto):
- minutos 1–44 e 46–89, pela regra do checkpoint do H011;
- `45`: fim do minuto 45, sem gols do acréscimo;
- `45+k`, para k = 1…L₁, com L₁ a duração real do acréscimo do jogo;
- intervalo: fim do 1º tempo;
- `90`: fim do minuto 90, sem gols do acréscimo;
- `90+k`, para k = 1…L₂.

A duração real só escolhe quais pontos existem (o jogo estava no acréscimo); nunca entra na previsão.

Modelos (fração restante × λ × κ do vermelho; só muda a fração nos pontos `45`, `45+k`, `90` e `90+k`):
- **R0 (referência, a `h011c` de hoje):** minuto ao vivo 45 em `45`, `45+k` e no intervalo; 90 em `90` e `90+k`.
- **D1 (simples):** a fração restante empírica no próprio ponto, pela mesma distribuição acumulada de gols do
  H011, avaliada na chave do acréscimo (por exemplo, `45+3` → período 1, minuto 45, acréscimo 3).
- **D2 (ajustada):** a mesma fração depois do fim do tempo, mais os gols que faltam no acréscimo, dado que o jogo
  ainda está nele:
  `r(t, k) = r_fim(t) + g_t · E[L_t − k | L_t ≥ k]`.
  - `r_fim(1)` é a fração no intervalo; `r_fim(2) = 0`.
  - `g_t` é a fração dos gols do treino marcada no acréscimo do tempo t, dividida pela duração média do acréscimo
    desse tempo no treino.
  - O valor tem piso de 0,01.
- Tudo é estimado só com temporadas < S. Os κ são os da `h011c`, re-estimados em walk-forward, iguais nas três
  variantes.

Janelas:
- Validação 2019–2021, teste 2022–2025 e 2026 à parte. 2018 só serve de treino.
- **Escolha:** entre D1 e D2, na validação, pelo menor log loss global do 1X2 (empate: placar restante). Depois o
  teste fica congelado.

Métricas:
- Log loss do 1X2 final e do placar restante exato.
- **Global:** média por jogo sobre todos os pontos do jogo.
- **Recortes:** `45`, `45+`, `90`, `90+` e "minuto 90'" (`90` ∪ `90+`, tudo o que o feed mostra como 90').
- IC 95% por reamostragem de 2.000 jogos, semente 2027.

Sanidades (as três têm de dar 0,0):
1. Corromper os eventos das temporadas ≥ S não muda nada do que foi estimado para S.
2. Embaralhar os eventos posteriores ao ponto não muda as taxas previstas no ponto.
3. Nos minutos 1–44, 46–89 e no intervalo, a variante escolhida e a R0 dão a mesma previsão. Isso preserva os
   ganhos do H011c.

Veredito da variante escolhida, contra a R0:
- **APROVADA** se:
  - no teste 2022–2025, a diferença global for ≤ +0,001 no 1X2 e no placar restante;
  - no teste 2022–2025, a diferença no recorte "minuto 90'" for ≤ 0 nas duas métricas (não piora o 90');
  - em 2026, a diferença global for ≤ +0,001 nas duas métricas.
- **REJEITADA** caso contrário.
- A promoção da `h011c` e qualquer mudança no feed (ler o `+k`) continuam sendo decisão do dono e do Agente 06.

#### H011d: resultado — aprovada (variante D2)

Script `notebooks/hipoteses/h011d_acrescimos.py`; agregados em `notebooks/hipoteses/h011d_resultados.json`, sem ID nem
nome (B1). Rodado depois do pré-registro `8c947ae`, sem mudar o protocolo.

Dados:
- Os mesmos 3.419 `summary` em cache e os mesmos 3.389 jogos utilizáveis do H011c, sem requisição nova.
- Duração do acréscimo lida em todos os jogos utilizáveis, menos 4 no 1º tempo e 5 no 2º, que ficam sem pontos de
  acréscimo.
- As 3 sanidades deram 0,0: treino sem futuro, estado sem futuro, e minutos 1–89 e intervalo idênticos à R0.

Duração real do acréscimo (média em minutos, pelo `+k` dos `keyEvents`):

| Temporada | 1º tempo | 2º tempo |
|---|---|---|
| 2018 | 3,07 | 5,03 |
| 2019 | 3,72 | 5,74 |
| 2020 | 3,64 | 6,32 |
| 2021 | 3,67 | 6,31 |
| 2022 | 4,02 | 6,44 |
| 2023 | 5,49 | 7,87 |
| 2024 | 4,88 | 7,22 |
| 2025 | 4,49 | 6,76 |
| 2026 | 5,18 | 7,48 |

Validação 2019–2021, média por jogo: o log loss do 1X2 foi 0,76056 na R0, 0,76037 na D1 e **0,76028 na D2**.
Pela regra, a escolhida é a D2.

D2 − R0, média por jogo, IC 95% (as janelas e os recortes são os do pré-registro):

| Janela | Recorte | Jogos | Δ log loss 1X2 | Δ log loss placar restante |
|---|---|---|---|---|
| Teste 2022–2025 | global | 1.519 | −0,0007 (−0,0013 a −0,0001) | −0,0025 (−0,0032 a −0,0017) |
| Teste 2022–2025 | `45` | 1.516 | −0,0020 (−0,0035 a −0,0005) | −0,0036 (−0,0073 a +0,0002) |
| Teste 2022–2025 | `45+` | 1.515 | −0,0007 (−0,0015 a −0,0000) | −0,0005 (−0,0024 a +0,0013) |
| Teste 2022–2025 | `90` | 1.515 | −0,0002 (−0,0005 a +0,0001) | −0,0001 (−0,0005 a +0,0003) |
| Teste 2022–2025 | `90+` | 1.509 | −0,0173 (−0,0228 a −0,0115) | −0,0472 (−0,0549 a −0,0393) |
| Teste 2022–2025 | minuto 90' | 1.515 | −0,0144 (−0,0194 a −0,0093) | −0,0396 (−0,0462 a −0,0326) |
| 2026 | global | 380 | −0,0017 (−0,0025 a −0,0007) | −0,0043 (−0,0054 a −0,0032) |
| 2026 | minuto 90' | 380 | −0,0211 (−0,0288 a −0,0129) | −0,0541 (−0,0642 a −0,0428) |

- Veredito: **APROVADA**. Os 6 critérios passam: global ≤ +0,001 no teste e em 2026, e o minuto 90' não piora no
  teste, nas duas métricas.
- **Informativo:** a D1 também melhora no teste (global −0,0005 no 1X2 e −0,0023 no placar restante; minuto 90'
  −0,0134 e −0,0389), mas fica atrás da D2.
- Quase todo o ganho está no `90+`. Lá a R0 deixa 0,0763 de fração restante em todo o acréscimo; a D2 do ajuste de
  2026 vai de 0,0661 em `90+1` a 0,0252 em `90+5` e 0,0160 em `90+10`.
- No 1º tempo, a D2 deixa 0,5942 em `45` e 0,5668 em `45+5`; a R0 usa 0,5538, a fração do intervalo.
- Ajuste de 2026 (treino 2018–2025, 3.009 jogos):
  - gols por minuto de acréscimo: 0,0098 da fração total no 1º tempo e 0,0121 no 2º;
  - acréscimo restante esperado no 2º tempo: 6,47 minutos em k = 0, 2,09 em k = 5 e 1,32 em k = 10.
- **Limitações:**
  - Para usar a D2, o produto precisa saber o k. Hoje `scripts/update_live_scores.py` guarda só os dígitos iniciais
    do relógio: `90'+3'` vira 90.
  - O navegador avança o minuto pelo tempo desde a última atualização (`clockMinute`, com teto de 48 no 1º tempo e
    95 no 2º) e lê a curva da `h011c` entre 90 e 95. A R0 deste estudo é o valor do feed, preso em 45 e 90. Ela não
    reproduz esse avanço, e o estudo não mede o produto com ele.
  - A cauda de `E[L − k | L ≥ k]` volta a subir depois de k = 10 no 2º tempo, porque há poucos jogos tão longos. A
    regra não foi suavizada, porque o pré-registro não previa isso.
  - Estado em `45+k` e `90+k`: os eventos com chave ≤ (t, base, k), como no pré-registro; o minuto do evento é o do
    `keyEvent`.

#### Auditoria dos vermelhos de `scoreboard.details[]` (card cerebro-operacao#89, 2026-12-14)

Mesmos dados em cache, só contagens (no JSON do H011d, chave `auditoria_vermelhos`). Jogos encerrados de cada
temporada com `summary`; em 2020 entram os 268 jogos do calendário de 2020.

| Temporada | Vermelhos em `details[]` | Com atleta | `keyEvents` | Jogos divergentes sem filtro | Com filtro |
|---|---|---|---|---|---|
| 2018 | 104 | 100 | 100 | 4 | 0 |
| 2019 | 101 | 101 | 101 | 0 | 0 |
| 2020 | 88 | 87 | 87 | 1 | 0 |
| 2021 | 86 | 83 | 83 | 3 | 0 |
| 2022 | 117 | 110 | 110 | 7 | 0 |
| 2023 | 122 | 108 | 108 | 14 | 0 |
| 2024 | 138 | 128 | 128 | 10 | 0 |
| 2025 | 103 | 97 | 97 | 6 | 0 |
| 2026 | 107 | 95 | 95 | 11 | 0 |

- **Causa (verificada):** os 12 vermelhos a mais de 2026, em 11 jogos, têm `athletesInvolved` vazio. Com o filtro "só
  vermelho com atleta", a contagem bate com os `keyEvents` em todos os jogos e nos dois lados, de 2018 a 2026.
- **Natureza dos 12 de 2026:**
  - 1 coincide com "VAR Decision: No Red Card" de um jogador do mesmo time, 1 minuto antes. É um vermelho anulado pelo
    VAR que ficou no `details[]` sem atleta (verificado no texto da narração).
  - 1 está a 1 minuto de um vermelho com atleta do mesmo time, que já está nos `keyEvents`. Pode ser registro
    duplicado ou um segundo expulso (inferido, não verificado).
  - 10 não são citados na narração. Isso é compatível com banco ou comissão técnica (inferido, não verificado).
  - 7 caíram no acréscimo e 3 no minuto do apito final (nenhum depois dele). Não há indício de vermelho "pós-apito" no
    sentido de depois do fim registrado.
- **Filtro determinístico para `espn_red_cards`, adotado pelo dono em 2026-12-14:** só conta um item de
  `competitions[0].details[]` quando `redCard` é verdadeiro e `athletesInvolved` não está vazio; o lado vem de
  `team.id`. Implementado em `scripts/update_live_scores.py`, com testes sintéticos em
  `tests/unit/test_live_model.py` para três casos: vermelho com atleta, vermelho sem atleta e vermelho anulado pelo
  VAR sem atleta. Só passa a valer em produção quando a migração 0011 e `LIVE_WRITE_RED_CARDS=1` forem aplicadas.

## H006b: calendário de copas no modelo de gols (card cerebro-operacao#83, 2026-12-07) — rejeitada

Notebook `notebooks/hipoteses/H006b_backtest_calendario_copas.ipynb`, com detalhes em `notebooks/hipoteses/INDEX.md`.
A variante multiplica o xG de produção por um fator de calendário de dois estágios: Poisson com offset, ajustada só
em temporadas ≥ 2013 e < S. O calendário vem do H006 (ESPN, só datas e fase).

As 4 variantes combinam:
- descanso com teto de 7 dias;
- copa em até 3 dias;
- pré-mata-mata.

O protocolo e o critério foram pré-registrados no commit `1df106a`. Dados: pesquisa local
(`brasileirao_dataset@c12621a`, gold `2bdcddfd…b431f`). As 3 sanidades deram 0,0:
- a produção recalculada reproduz `walk_forward_predictions`;
- a variante é igual à produção em 2013;
- embaralhar os placares das temporadas > 2016 não muda as previsões de 2016.

Resultados:
- Na validação 2013–2018, só a variante "descanso" passou nas guardas. Log loss do placar: −0,0013; do 1X2:
  +0,0009 (IC 95% +0,0003 a +0,0015).
- Teste 2019–2025 (2.660 jogos), Δ da variante "descanso":
  - placar: +0,00010 (IC 95% −0,00060 a +0,00075);
  - 1X2: +0,00012;
  - SG do mandante: +0,00036 (IC +0,00003 a +0,00068);
  - SG do visitante: −0,00018.
- Teste, janela de copa (815 jogos): placar +0,00065 (IC −0,00058 a +0,00189).
- Teste, pré-mata-mata (397 jogos): placar −0,00035 (IC −0,00189 a +0,00120).
- 2026: Δ placar −0,00029 (IC −0,00175 a +0,00116).
- As variantes com copa em 3 dias ou pré-mata-mata pioram o teste em todos os subconjuntos (só informativo).
- O coeficiente do descanso encolhe para perto de zero e muda de sinal a partir de 2019.

**Não adotar.** Não repetir: um efeito fixo de descanso curto ou de proximidade de copa sobre os gols de times da
Série A, estimado só com datas.

## H003b: refino do H003, entressafra separada do ruído na temporada (card cerebro-operacao#87, 2026-12-06) — precisa de refino

Notebook `notebooks/hipoteses/H003b_incerteza_kalman_refino.ipynb`; detalhes em `notebooks/hipoteses/INDEX.md`.
Variância por clube com `s_off` (entressafra), `r` (informação de cada jogo) e `q_round` (ruído durante a temporada).
Critério pré-registrado (commit `8236996`): cobertura em 88–92% no geral e nas rodadas 1–12 já na seleção.

- Escolhido na validação 2013–2018: `s_off` = 0,08, `r` = 0,5, `q_round` = 0,01. Validação: cobertura 91,1% (rodadas
  1–12: 88,8%), log loss de posição 2,2173 → 2,2099.
- Teste 2019–2025: cobertura 82,95% → 87,34% (semente 11: 87,32%), rodadas 1–12 77,98% → 84,52%, log loss de
  posição 2,1780 → 2,1464 (−0,032), Brier de título, G4 e rebaixamento melhores. 2026: cobertura 82,8% → 86,9%.
- **Precisa de refino**: a cobertura do teste fica logo abaixo das faixas pré-registradas (geral 88%; fase inicial
  85%). Melhor que a produção e que o H003 em todas as métricas do teste. Adotar fora da faixa é decisão do dono, a
  registrar como tal, com confirmação prospectiva (ADR-0018, registro prospectivo; o número 0017 ficou com a trava Riot).
## H003: incerteza de força por clube com variância tipo Kalman (card cerebro-operacao#87, 2026-12-06) — precisa de refino

Notebook `notebooks/hipoteses/H003_incerteza_elo_kalman.ipynb`; resumo, premissas e o que não foi checado em
`notebooks/hipoteses/INDEX.md`. Força latente por clube `N(0, P_i)`, com `P` crescendo na entressafra (q) e
encolhendo a cada jogo (r). Checkpoints em todas as rodadas 1–37; escolha na validação 2013–2018; teste
2019–2025 só relatado; grade e critério pré-registrados (commit `4e5da81`). Dados de pesquisa local.

- Escolhido na validação: q = 0,06, r = 0,25, k = 1. Validação: cobertura 86,2% → 88,1% e log loss de posição
  2,2173 → 2,2104.
- Teste: cobertura 82,95% → 84,27% (semente 11: 83,0% → 84,3%), log loss de posição 2,1780 → 2,1617, Brier de
  título, G4 e rebaixamento iguais ou melhores. 2026: 82,8% → 84,6%.
- **Precisa de refino**: tudo melhora, mas a cobertura do teste não chega a 88–92%. A falta está nas rodadas 1–12
  (≈80%). Na grade do teste (informativa), as variantes com r = 1 entram na faixa; a escolha delas exige um novo
  critério pré-registrado (validação mais recente ou cobertura por fase), não o teste.
- Primeira variante de incerteza que melhora o log loss de posição na validação. O desvio único global (etapa 2)
  continua descartado.
## H002: Elo unificado Série A + Série B (card cerebro-operacao#88, 2026-12-05) — rejeitada

Notebook `notebooks/hipoteses/H002_elo_unificado_serie_a_b.ipynb`; resumo, premissas e o que não foi checado em
`notebooks/hipoteses/INDEX.md`. Recém-chegados à A herdando a força relativa da Série B
(`média de quem saiu + δ + β · desvio na B`) contra a produção (`média de quem saiu`). Dados de pesquisa local
(`brasileirao_dataset@c12621a` + `openfootball@f51b2dc`). Desvio registrado antes de rodar: β e δ escolhidos na
validação 2019–2021, porque a Série B começa em 2018; teste 2022–2025 só relatado.

- Todo β > 0 piorou o log loss dos recém-chegados (rodadas 1–10) na validação.
- O escolhido pela parcimônia (β = 0, δ = −25) piorou no teste: +0,00055 nos recém-chegados (IC 95% pareado
  −0,0022 a +0,0033) e +0,00034 no global. O Brier de rebaixamento na rodada 10 também piorou (+0,001 no teste).
- **Não adotar.** Não repetir: herdar o Elo da B por deslocamento relativo, ou só baixar o nível de quem sobe.

## ADR-0021: H003b no motor da Série A a partir de 2027 (decisão do dono, 2026-12-07)

O dono adotou a variância por clube do H003b (`s_off = 0,08`, `r = 0,5`, `q_round = 0,01`) para a Série A a partir de
2027, apesar do veredito `PRECISA_REFINO` (cobertura de 87,34% no teste, 0,66 p.p. abaixo do corte de 88%). **É uma
decisão tomada depois de ver o teste**: o critério e o veredito do H003b não mudam. A confirmação é prospectiva, pelo
registro das previsões publicadas em 2027 (ADR-0017). Se a cobertura publicada ou o log loss de posição forem piores
que os da produção anterior, a variância volta a zero na virada para 2028.

| Data | `MODEL_VERSION` | Rótulo dos snapshots | Motivo | História recalculada |
|---|---|---|---|---|
| 2026-12-07 | `cmp-elo-ad-0.3.0` (inalterado) | `cmp-elo-ad-0.3.0+kalman-h003b` só nas temporadas ≥ 2027 | ADR-0021 | não: 2026 idêntico (teste); 2027 nasce com o rótulo novo |

## ADR-0022: SOG (H005b) no motor da Série A a partir de 2027 (decisão do dono, 2026-12-07)

O dono promoveu o H005b (`APROVADA`) para o motor único da Série A (site e priors do MitaAI) a partir de 2027, atrás da
chave `shot_features` do `model_config.json` (`h_for = 3`, `h_against = 8`, `from_season = 2027`). Sem reinício entre
temporadas; clube sem histórico usa a média do treino.

| Verificação (2026-12-07) | Resultado |
|---|---|
| Código de produção nos dados reais, 1X2 2019–2025 (treino max(S−10, 2011)…S−1) | 1,02093 sem SOG → 1,01855 com SOG (igual ao notebook H005b) |
| Casamento ESPN × gold, 2010–2026 | 6.458 jogos casados, 12 com algum lado sem leitura, 0 sem par, 0 ambíguos |
| Flag antes de `from_season` × flag desligada | snapshot e priors idênticos (testes sintéticos); priors reais 2025–2026 (760 linhas) idênticos aos da `main` `a175906`, com `PYTHONHASHSEED=0` |
| Vazamento | leituras da data e posteriores não mudam as variáveis; leituras da rodada ≥ R não mudam os priors até R |

| Data | `MODEL_VERSION` | Rótulo | Motivo | História recalculada |
|---|---|---|---|---|
| 2026-12-07 | `cmp-elo-ad-0.3.0` (inalterado) | snapshots `…+kalman-h003b+sog-h005b`; priors `…+sog-h005b`, só nas temporadas ≥ 2027 com leituras | ADR-0022 | não: 2026 idêntico; 2027 nasce com o rótulo novo |

Ressalvas do Agente 06: o ganho medido vem de um teste já visto no H005, então a confirmação é prospectiva (ADR-0018);
o backtest de produção com a flag (seção própria no `backtest_report.json`) não foi rodado nesta entrega; sem leituras
da ESPN no ambiente, o motor cai no modelo base com aviso. Achado anterior a esta entrega: sem semente de hash fixa, o `export-match-priors` da própria `main` varia até ~3e-12
entre execuções (ordem de iteração de conjuntos de clubes nas somas), então "bit a bit" entre processos vale com
`PYTHONHASHSEED` fixo.

## Backtest de produção 2027: ADR-0021 + ADR-0022 (2026-12-09)

Medição, não seleção: os parâmetros congelados de `data/gold/model_config.json` foram medidos nas temporadas de teste
2019–2025, sem reescolher nada. O resultado está na seção nova `production_2027` do `backtest_report.json`; nenhuma
chave antiga mudou.

- **Referência 2026:** `elo_attack_defense`, dispersão, ratings fixos.
- **Produção 2027:** a mesma, mais o SOG (3, 8) e a variância por clube do H003b (0,08; 0,5; 0,01).
- **Treino:** max(S−10, 2011)…S−1. Ratings, SOG e variância usam só jogos encerrados até a data de referência.
- **Temporada:** rodadas 10, 19 e 28; 2.000 simulações; semente 7; `PYTHONHASHSEED=0`.
- **Código:** `production_backtest` em `src/brasileirao/validation/report.py`. Para refazer:
  `brasileirao backtest-production [--simulations 2000 --seed 7 --report data/gold/backtest_report.json]`.
  Sem o cache da ESPN, o comando recusa rodar e não grava nada.
- **S1 (`sog_only_2027`, 2026-12-09):** só o SOG, com a variância por clube zerada. É o sombra S1 do critério
  prospectivo de 2027. A configuração entra na mesma seção; refeitas com a mesma semente, `reference_2026` e
  `production_2027` saíram idênticas às do PR #63 (diferença 0 em 160 valores).

| Teste 2019–2025 | Número atual (fonte) | Referência 2026 (nesta medição) | Produção 2027 | Δ |
|---|---|---|---|---|
| log loss 1X2 (2.660 jogos) | 1,02093 sem SOG / 1,01855 com SOG (seção ADR-0022) | 1,02093 | 1,01855 | −0,00238 |
| Brier 1X2 | — | 0,61240 | 0,61086 | −0,00154 |
| RPS | — | 0,20766 | 0,20689 | −0,00077 |
| log loss de placar | — | 2,73445 | 2,73205 | −0,00239 |
| cobertura do IC 90% dos pontos | 83,1% (backtest curto do PR #62) | 83,1% | 86,4% | +3,3 p.p. |
| cobertura nas rodadas 10 / 19 / 28 | — | 77,9% / 81,4% / 90,0% | 82,1% / 87,1% / 90,0% | — |
| log loss de posição | — | 2,2419 | 2,2197 | −0,0222 |
| MAE dos pontos finais | — | 5,117 | 5,058 | −0,060 |
| Brier título / G4 / Z4 | — | 0,0293 / 0,0684 / 0,0915 | 0,0293 / 0,0684 / 0,0893 | +0,00004 / +0,00007 / −0,0022 |

- A medição reproduz os números já registrados: 1,02093 e 1,01855 do H005b e os 83,1% do backtest curto.
- O SOG mexe no 1X2 e no placar.
- A variância por clube, somada ao SOG, mexe na tabela final:
  - a cobertura sobe 3,3 p.p.;
  - o log loss de posição cai 0,022;
  - os Brier de título e G4 ficam iguais;
  - o de rebaixamento melhora.
- A cobertura continua abaixo de 90% na rodada 10 (82,1%).
- **Ressalvas:**
  - o teste do SOG já tinha sido visto no H005;
  - com 21 checkpoints e 2.000 simulações, a cobertura tem resolução de cerca de 1 p.p.;
  - a confirmação limpa é prospectiva (ADR-0018).
- A ressalva da seção ADR-0022, "o backtest de produção com a flag não foi rodado", fica atendida por esta medição.

**S1, só o SOG** (mesmo teste 2019–2025, mesma semente)

| Teste 2019–2025 | Referência 2026 | S1: só SOG | Produção 2027 (SOG + Kalman) |
|---|---|---|---|
| log loss 1X2 | 1,020926 | 1,018547 | 1,018547 |
| cobertura do IC 90% | 83,1% | 83,6% | 86,4% |
| log loss de posição | 2,2419 | 2,2373 | 2,2197 |
| MAE dos pontos | 5,117 | 5,063 | 5,058 |
| Brier título / G4 / Z4 | 0,0293 / 0,0684 / 0,0915 | 0,0299 / 0,0690 / 0,0913 | 0,0293 / 0,0684 / 0,0893 |

- **1X2:** o log loss do S1 e o da produção são iguais (1,018547012314348 nos dois). A variância por clube só entra
  na simulação da temporada, então a comparação do SOG nas partidas é `published` × S0, como previa o critério
  prospectivo.
- **Temporada, efeito de cada parte:**
  - SOG: −0,0046 no log loss de posição e +0,5 p.p. de cobertura;
  - Kalman: −0,0176 no log loss de posição, +2,9 p.p. de cobertura e Brier de título e G4 de volta ao nível da
    referência.

## H005: proxy de xG por finalizações SHOT/SOG da ESPN (card cerebro-operacao#93, 2026-12-07) — rejeitada (com sinal)

Notebook `notebooks/hipoteses/H005_xg_proxy_shot_sog.ipynb`; detalhes em `notebooks/hipoteses/INDEX.md`. Média com
decaimento de `SHOT`/`SOG` feitas e sofridas (soma por atleta da ESPN, 2010–2026, uso autorizado pelo dono só para
pesquisa e cálculo interno) como variáveis do modelo de gols. Pré-registro antes de qualquer resultado (commit
`8a3eae8` e emendas). Treino das variantes desde 2011.

- Validação 2013–2018: melhor variante SOG com meia-vida 5 (placar −0,0013, 1X2 −0,0010 contra a linha de base da mesma
  janela). O desempate pré-registrado (maior meia-vida entre os candidatos a até 0,001) levou a SOG com meia-vida 10,
  sem ganho acima da tolerância: a seleção ficou com a linha de base. **Rejeitada.**
- Informativo, sem decidir nada: no teste 2019–2025, SOG com meia-vida 5 tem 1X2 1,02093 → 1,01857 (IC 95% pareado
  inteiro abaixo de 0) e placar 2,73443 → 2,73189 (IC cruza 0).
- Não repetir: desempate por simplicidade combinado com a parcimônia sobre o desempatado. Proposta H005b: meias-vidas
  curtas (2–8), desempate pelo menor log loss e teste novo (origem móvel 2022–2026).

## H005b: SOG da ESPN para os priors do Cartola (card cerebro-operacao#93, 2026-12-07) — aprovada (pesquisa)

Notebook `notebooks/hipoteses/H005b_sog_para_cartola.ipynb`; detalhes em `notebooks/hipoteses/INDEX.md`. Correção do
H005: todas as meias-vidas têm a mesma complexidade e a parcimônia vale só contra a linha de base. Pré-registro no commit
`06cb5d2`.

- Escolhido na validação 2013–2018: `SOG` feito com meia-vida 3 e sofrido com meia-vida 8.
- Teste 2019–2025 contra a produção: 1X2 1,02093 → 1,01855 (IC 95% pareado −0,0041 a −0,0007), placar 2,73443 →
  2,73205, log loss do clean sheet em casa 0,64797 → 0,64750 e fora 0,52711 → 0,52591. 2026: 1X2 −0,0027, placar
  −0,0030. **Aprovada.** O teste não é cego (já visto no H005 para h = 5).
- Clean sheet em casa ainda 1,9 p.p. acima do observado no teste. A causa é o gol do visitante subestimado em 2019–2025
  (0,953 previsto × 1,003 observado), não a dispersão (o Poisson puro piora). Fica como hipótese nova (mando de campo
  que muda com o tempo).
- `src/` não mudou. Desenho de integração em `docs/methodology/h005b-integracao-proposta.md`, à espera da revisão do
  dono e de decisão sobre o uso das finalizações da ESPN em probabilidades publicadas.

## H007: mando variável por período e por clube, sobre SOG (3, 8) (card cerebro-operacao#92, 2026-12-07) — rejeitada

Notebook `notebooks/hipoteses/H007_mando_variavel_sg.ipynb`; detalhes em `notebooks/hipoteses/INDEX.md`. Pré-registro
`026d9c9`. 21 variantes sobre a linha de base do H005b: médias da liga com decaimento (A), mando por clube com
encolhimento (B), mando do Elo em 20 e 35 pontos (C) e A + B. Escolha pela soma do log loss do SG na validação.

- Nenhuma variante ganhou mais de 0,001 na validação (melhor −0,0002): **rejeitada**; a linha de base continua SOG (3, 8).
- Teste 2019–2025: o SG do mandante continua acima do observado (37,9% × 36,0%); a melhor variante informativa só o
  traz a 37,6%. O mando do Elo abaixo de 50 não muda o resultado (±0,0001).
- O viés é maior em 2019 (+3,0 p.p.) e em 2020–2021 sem público (+2,8 p.p.), menor em 2022–2025 (+1,1 p.p.), e tem sinal
  oposto em 2013–2018: desvio de nível do gol do visitante entre períodos. Não repetir: termo de mando por período ou
  por clube como correção do SG. Próximo passo sugerido: recalibrar o nível (interceptos) com temporadas recentes.

## H008: Kalman do H003b em PL, LaLiga e Série B e com ratings dinâmicos na Série A (card cerebro-operacao#87, 2026-12-07) — rejeitada

Notebook `notebooks/hipoteses/H008_kalman_ligas_e_dinamico.ipynb`; detalhes em `notebooks/hipoteses/INDEX.md`.
Pré-registro no commit `05adc9c`. `src/` intacto.

| Frente | Referência | Escolhida (validação) | Validação Δ log loss de posição | Teste Δ (s7 / s11) | Veredito |
|---|---|---|---|---|---|
| Premier League | força global 0,10 | Kalman `s_off` 0,04, `q_round` 0,02 | −0,0031 | +0,0041 / −0,0071 | REJEITADA |
| LaLiga | força global 0,025 | Kalman `s_off` 0,04, `q_round` 0 | +0,0041 | −0,0267 / −0,0190 | REJEITADA |
| Série B (teste 2023–24) | sem incerteza | H003b (0,08; 0,5; 0,01) | +0,0036 | −0,0042 / +0,0114 | REJEITADA |
| Série A: H003b + dinâmico | H003b fixo | — | +0,0138 (cobertura 94,4%) | −0,0026 / +0,0022 | REJEITADA |

- As configurações atuais das ligas e o H003b com ratings fixos na Série A (ADR-0021) continuam.
- Nas ligas, a diferença entre sementes é do tamanho dos efeitos: o protocolo do tuning (9 checkpoints, 2.000
  simulações) não separa configurações próximas.
- A LaLiga melhora no teste com o Kalman (informativo), mas não na validação.
- Na Série A, ratings dinâmicos e Kalman somam incerteza duas vezes e passam do IC 90% na validação.
- Não repetir: dinâmico + H003b com os parâmetros atuais.

## H010c: xG próprio sem pênaltis (npxG), com pré-treino em PL/LaLiga e Série A desde 2015 (card cerebro-operacao#209) — PRÉ-REGISTRO (2026-12-15)

**Pré-registro, gravado antes de qualquer dado real.** Este commit não traz código, resultado nem veredito. O
pipeline fica em `notebooks/hipoteses/h010c_xg_proprio.py`, validado só com dados sintéticos até a entrada chegar.
`src/` e a produção não mudam; a adoção é decisão do dono.

- **Hipótese:** com mais histórico de chutes, o xG próprio sem pênaltis melhora o modelo de gols de produção de 2027 no
  1X2 ou no placar. O histórico vem do pré-treino em PL e LaLiga desde 2014-15 e da Série A desde 2015. O H010b falhou
  com só uma ou duas temporadas de xG no treino do modelo de gols.
- **Referência:** `cmp-elo-ad-0.3.0 + SOG (3, 8)` (ADR-0022), com os parâmetros congelados de
  `data/gold/model_config.json`, dispersão e ratings fixos.
- **Governança:** a ESPN tem uso autorizado pelo dono (2026-12-07) só para pesquisa e cálculo interno; termos da
  ESPN `[não lido]`. Esta frente não faz coleta externa. Saídas só com agregados, sem nome ou ID de clube ou atleta
  (B1).

### Entrada
- Parquet de chutes publicado pelo chat de Dados no repositório privado `duckai-aindada-acervo`, branch
  `claude/h010c-tabelas`. O esquema é a tabela de chutes do H010a mais `league`, `season` e `match_date`.
- O manifesto da entrega traz o SHA-256 do parquet. O pipeline recalcula o SHA-256 e recusa a entrada se divergir, se
  faltar coluna ou se houver linha marcada `synthetic`.
- Ligas: Série A (`bra.1`, a avaliada), Premier League e LaLiga (só para o pré-treino do Nível 1).
- **Coordenadas:** a ESPN usa duas escalas (0–1 até maio de 2026 e 0–100 depois, com o y espelhado na 0–1). Toda
  coordenada é normalizada para o referencial Opta 0–100 pela regra do H010a. O pipeline recalcula a normalização a
  partir de `raw_x`, `raw_y` e `coord_scale` e recusa a entrada se ela divergir da que veio no parquet. Coordenada
  ausente recebe a mediana da zona **no treino**, mais um indicador.
- **Jogos da Série A excluídos** (fora do treino, da avaliação do Nível 1 e da leitura do Nível 2):
  - gols do `commentary` de um lado (chutes com `is_goal`) acima do placar oficial desse lado no gold (gol contra só
    soma, então mais gols no `commentary` é erro de dado);
  - chute de lado desconhecido;
  - se a entrega trouxer a tabela de jogos do H010a, também a regra dele (cobertura < 80% do boxscore ou gols
    divergentes).

  PL e LaLiga só entram no treino; nelas só sai o chute de lado desconhecido.

### Nível 1 — modelo de chute (npxG)
- **Alvo:** `is_goal` dos chutes **sem pênalti** (`is_penalty = 0`). O pênalti fica fora do modelo e é contado à
  parte, por clube e jogo (cobranças e gols). Ele não entra no Nível 2.
- **Corte temporal:** o xG dos chutes da temporada S da Série A vem de um modelo treinado só com chutes de
  `match_date` **anterior a D_S**. D_S é a data do primeiro jogo da Série A S no gold. O corte vale para todas as
  ligas.
- **Grade (4 = 2 × 2), todas com regressão logística L2 (`C = 1`, `max_iter = 2000`):**
  - P1 "serie_a": treino só com chutes da Série A anteriores a D_S;
  - P2 "cross_league": chutes de PL e LaLiga (2014-15 em diante) mais Série A, todos anteriores a D_S, com
    indicador de liga (a previsão usa a Série A);
  - × "base": `zone`, `body_part`, `origin` (one-hot), `has_assist`, `inside_box`, `distance_to_goal`, `shot_angle`
    e o indicador de coordenada ausente;
  - × "interações": a base mais cabeça × distância, cabeça × ângulo, bola parada × distância e bola parada × ângulo.
    Cabeça é `body_part = cabeca`; bola parada é `origin` ∈ {escanteio, falta_direta, bola_parada}.
  - `shot_type`, coordenadas brutas, minuto, período e lado são proibidos (`assert` no código, como no H010b).
- **Escolha (só validação):** log loss dos chutes sem pênalti da Série A 2018–2021, fora da amostra e sem os jogos
  excluídos. A ordem de complexidade é P1/base < P1/interações < P2/base < P2/interações; uma opção mais complexa só
  ganha se melhorar a log loss em mais de 0,0005 (regra do H010b).
- **Relatado** (sem decidir nada): AUC, Brier, log loss, ECE por decis e calibração por temporada, no teste 2022–2025 e
  em 2026.

### Nível 2 — modelo de gols
- **Leitura:** npxG somado por clube e jogo da Série A (só chutes sem pênalti). Jogo sem leitura fica nulo, nunca 0.
- **Variável:** média com decaimento exponencial só com jogos de datas anteriores (lote por data, estado da véspera,
  sem reinício entre temporadas). Mesmas variantes do H010b:
  - modo A: o npxG substitui o SOG;
  - modo B: npxG mais SOG;
  - meias-vidas (feito, sofrido) ∈ {(3, 8), (5, 5), (5, 10)}.
  - Total: 6 variantes.
- **Modelo de gols:** o de produção (`elo_attack_defense` mais as colunas da variante), com Dixon-Coles e dispersão.
  A janela de treino é max(S − 10, 2011)…S − 1, a mesma do backtest de produção. Variável nula é imputada com a média
  do treino da temporada.
- **SOG da referência:** a soma por atleta do `summary`, calculada pelo código de produção (`load_team_shot_data` e
  `build_shot_state_as_of`), sobre o cache local da ESPN de 2010–2026 já existente (fora do Git, coletado no H005).
  Não há coleta nova.
- **Períodos:** validação 2018–2021 (inteira), teste 2022–2025, 2026 à parte.

### Métricas, critério e veredito
- Métricas: log loss 1X2 e de placar exato, mais SG (clean sheet) por mando como guarda.
- IC 95% pareado por reamostragem dos mesmos jogos: 2.000 reamostragens, semente 2027.
- **Elegível na validação 2018–2021:** Δ 1X2 ≤ 0 e Δ placar ≤ 0 contra a referência. Entre as elegíveis, a escolhida é
  a de menor log loss de placar, depois de 1X2.
- **Veredito** (função `verdict` do H010b, inalterada):
  - `APROVADA` quando valem todos:
    - a escolhida é elegível;
    - no teste, Δ ≤ −0,001 (parcimônia) com IC 95% inteiro abaixo de 0 no 1X2 ou no placar, sem piorar o outro;
    - nenhuma métrica de SG piora com IC acima de 0, nem a log loss de SG sobe mais que 0,001;
    - 2026 tem a mesma direção.
  - `REJEITADA` se nenhuma variante for elegível ou se o teste não melhorar nem o 1X2 nem o placar.
  - `PRECISA_REFINO` nos demais casos.
- **Sanidades, todas com diferença exatamente 0,0:**
  1. embaralhar `is_goal` dos chutes com data ≥ D_S, em todas as ligas, não muda o xG da temporada S;
  2. alterar ou remover chutes de PL e LaLiga com data ≥ D_S não muda o xG da temporada S;
  3. embaralhar npxG e SOG de jogos com data ≥ D não muda as variáveis dos jogos da data D;
  4. corromper placares das temporadas > S não muda as previsões de S;
  5. o modelo sem finalizações reproduz a produção (`walk_forward_predictions`).
- **Reprodução esperada:** com a janela desde 2011, a referência dá log loss 1X2 2019–2025 = 1,01855 (ADR-0022).

## H012: pressão em jogo no ao vivo (card cerebro-operacao#190, 2026-12-15) — pré-registro

Escrito e versionado antes de rodar. Pesquisa: não muda `src/` nem `apps/web/`. Branch `feat/h012-pressao-ao-vivo`, a
partir de `ad9fe27`.

**Hipótese:** com o mesmo placar, o time que vem pressionando até o minuto t (mais finalizações, chutes no gol e
escanteios) faz mais gols no que resta do jogo. Somar essa pressão ao modelo ao vivo melhora a probabilidade durante o
jogo.

**Dados:**
- Os 3.419 `summary` da ESPN 2018–2026 em cache, sem requisição nova.
- Mesmos jogos utilizáveis, gols, vermelhos e λ pré-jogo de produção em walk-forward do H011c e do H011d. Jogo sem
  `commentary` sai da avaliação dos dois modelos; a contagem vai no resultado.
- Lances do `commentary` (`play.type.text`), com chave `event_key` do H011 a partir de `play.period` e
  `play.clock.displayValue`:
  - **finalização:** `Shot On Target`, `Shot Off Target`, `Shot Blocked`, `Shot Hit Woodwork`, os gols (`Goal`,
    `Goal - …`, `Penalty - Scored`) e `Penalty - Saved`, `Penalty - Missed` e `Penalty - Hit Woodwork`. Gol contra fica
    fora;
  - **chute no gol:** `Shot On Target`, os gols acima e `Penalty - Saved`;
  - **escanteio:** `Corner Awarded`.
- Lado:
  - finalização e chute no gol: o `play.team` comparado aos nomes dos dois times no `header`;
  - escanteio: o `play.team` não é confiável (às vezes é quem cedeu). O lado vem do texto `Corner, <time>.` quando o
    nome bate com um dos times do `header`; senão, do jogador em `Conceded by <jogador>`, procurado nos elencos
    (`rosters`) do próprio `summary`, e o escanteio vai para o outro lado;
  - lance sem lado resolvido é ignorado; a contagem vai no resultado.
- Posse de bola: fora. O histórico só tem a posse final, e usá-la no minuto t seria vazamento.

**Pontos de avaliação:** os checkpoints 15, 30, 45 (fim do 1º tempo, com acréscimo), 60 e 75 do H011. O estado
(placar, vermelhos e pressão) só usa lances com chave ≤ a do checkpoint.

**Modelos** (gols restantes ~ Poisson independente por lado):
- **R (referência):** o modelo da flag `h011c` na `main` (`ad9fe27`), com a curva por minuto e os κ do vermelho
  re-estimados em walk-forward como no H011c. A D2 do H011d só age no acréscimo, que não tem checkpoint; nestes pontos
  R é a `h011c`.
- **P1:** taxa restante do lado i = taxa de R × exp(β · log((SOT_i + 1)/(SOT_j + 1))), com SOT os chutes no gol até t
  e j o adversário.
- **P2:** como P1, com três termos: β₁ · log((F_i + 1)/(F_j + 1)) + β₂ · log((SOT_i + 1)/(SOT_j + 1)) +
  β₃ · log((C_i + 1)/(C_j + 1)), com F as finalizações e C os escanteios.
- β estimado por máxima verossimilhança de Poisson, com a taxa de R como offset. Amostra: os dois lados de cada jogo
  utilizável das temporadas < S, nos 5 checkpoints; a resposta são os gols do lado depois do checkpoint.

**Janelas (walk-forward):**
- Validação 2019–2021, teste 2022–2025 e 2026 à parte. O card pede validação 2018–2021; como o acervo começa em 2018,
  2018 não tem treino anterior e entra só como treino, como no H011d.
- **Escolha** na validação, pelo menor log loss do 1X2: P2 só fica se melhorar ≥ 0,001 sobre P1 (parcimônia); senão
  fica P1. Depois o teste fica congelado.

**Métricas:**
- Log loss do 1X2 final e do placar restante exato.
- Média por jogo nos 5 checkpoints, pareada (escolhida − R).
- IC 95% por reamostragem de 2.000 jogos, semente 2027.

**Sanidades** (as duas têm de dar 0,0):
1. Corromper gols, vermelhos e lances das temporadas ≥ S não muda nada do que foi estimado para S (curva, κ e β).
2. Embaralhar os lances e gols posteriores ao checkpoint não muda as taxas previstas no checkpoint.

**Veredito** da escolhida contra R:
- **APROVADA** se:
  - no teste 2022–2025, Δ 1X2 ≤ −0,001 (parcimônia) e Δ placar restante ≤ 0;
  - em 2026, Δ 1X2 ≤ 0 e Δ placar restante ≤ +0,001.
- **REJEITADA** caso contrário.
- Aprovar não muda o produto. O robô do ao vivo ler o `summary` durante os jogos (estimativa do card: cerca de 500
  requisições por rodada) é decisão do dono, e o modelo entra primeiro no sombra (ADR-0018).

### H012: resultado — rejeitada

Script `notebooks/hipoteses/h012_pressao_ao_vivo.py`; agregados em `notebooks/hipoteses/h012_resultados.json`, sem ID
nem nome (B1). Rodado depois do pré-registro `738014d`, sem mudar o protocolo.

Dados:
- Os 3.419 `summary` em cache, sem requisição nova. 3.389 jogos utilizáveis, todos com `commentary`; nenhum ficou de
  fora da avaliação.
- Por jogo: 25,4 finalizações, 8,0 chutes no gol e 8,6 escanteios. As finalizações batem com a tabela do H010a numa
  amostra de 200 jogos (4.545 contra 4.545).
- Ignorados: 581 escanteios sem lado resolvido (cerca de 2%) e 1 lance sem relógio.
- As 2 sanidades deram 0,0.

Validação 2019–2021, log loss do 1X2 (média dos checkpoints):

| R | P1 | P2 |
|---|---|---|
| 0,81698 | 0,81717 | 0,81575 |

A P2 melhora 0,0014 sobre a P1, acima da parcimônia de 0,001, então a escolhida é a P2.

P2 − R, média por jogo nos checkpoints 15/30/45/60/75, IC 95%:

| Janela | Jogos | Δ log loss 1X2 | Δ log loss placar restante |
|---|---|---|---|
| Teste 2022–2025 | 1.519 | −0,0013 (−0,0030 a +0,0005) | −0,0020 (−0,0039 a −0,0001) |
| 2026 (amostra nova) | 380 | +0,0009 (−0,0034 a +0,0052) | +0,0012 (−0,0034 a +0,0058) |

- Veredito: **REJEITADA**. O teste passa (−0,0013 no 1X2, além da parcimônia, e o placar restante não piora), mas 2026
  piora nas duas métricas: no 1X2 o limite era ≤ 0; no placar restante, ≤ +0,001.
- No teste, o ganho cai ao longo do jogo: −0,0027 no 1X2 aos 15', −0,0014 aos 30', −0,0009 aos 45', −0,0008 aos 60' e
  −0,0006 aos 75'. Nenhum IC por checkpoint exclui o zero.
- **Informativo:** a P1 (só chutes no gol) não muda nada: Δ 1X2 +0,0001 no teste e −0,0001 em 2026.
- Ajuste de 2026 (treino 2018–2025, 3.009 jogos), β da P2 por log-razão: finalizações +0,059, chutes no gol −0,042 e
  escanteios +0,032. O sinal negativo dos chutes no gol, com as finalizações positivas, aparece em todas as temporadas
  e indica colinearidade entre os dois termos. Não há leitura causal.
- **Leitura (inferida):** o efeito da pressão sobre o resto do jogo é pequeno (exp(0,059 · log 2) ≈ 1,04 para o dobro
  de finalizações) e não se repete na amostra nova. Não vale a coleta do `summary` durante os jogos.

## H013b: SOG da ESPN no modelo de gols da Premier League e da LaLiga (card cerebro-operacao#208, 2026-12-15) — pré-registro

Pré-registro escrito e commitado **antes** de qualquer ajuste ou métrica da H013b. Base: cobertura da H013a
(`notebooks/hipoteses/H013a_cobertura_sog_ligas_europeias.ipynb`, PR #79). Estilo do H005b. `src/` e a produção das
ligas não mudam; uma eventual adoção é decisão do dono.

- **Pergunta:** acrescentar ao modelo de gols de produção das ligas (`ligas-0.1.0+cmp-elo-ad-0.3.0`, conjunto
  `elo_attack_defense` com a configuração de `data/gold/league_model_config_<liga>.json`) o log da média com
  decaimento do `SOG` feito (meia-vida 3 jogos) e sofrido (meia-vida 8), como no ADR-0022, melhora o log loss 1X2?
- **Referência (produção):** walk-forward igual ao do tuning das ligas (`leagues/validation.py`): janela de 10
  temporadas, primeira de treino = primeira do histórico + 1, Dixon-Coles e dispersão de gols ligados, features de
  `compute_features` com os `rating_params` da produção. Sanidade de reprodução: o log loss 1X2 da referência no
  teste 2023–2025 tem de bater com o `league_tuning_report_<liga>.json` (0,98211 na Premier League e 0,96830 na
  LaLiga) com diferença absoluta < 1e-5. Se não bater, a H013b para e é relatada como bloqueada.
- **Variantes** (mesma complexidade entre si; meias-vidas fixas em 3 e 8, sem busca):
  - **A, soma de atletas:** `SOG` = soma de `SOG` por atleta (`parse_team_shots`, `athlete_shots_on_target`);
  - **B, SOG do time:** `shotsOnTarget` do time no boxscore; onde ele falta (ou é 0 contradito pela soma de atletas),
    usa a soma de atletas. Motivo fixado antes: na Premier League 2016-17 o do time falta em 99% dos jogos, e sem o
    preenchimento a variante B ficaria uma temporada inteira sem leitura.
  - A escolha de qual `SOG` vale em 2020-21 a 2024-25 (onde as duas contagens divergem em 21% a 63% dos jogos) não é
    feita à mão: sai da regra de seleção abaixo, na validação.
- **Temporadas (só as aptas pela H013a):**
  - leituras de `SOG` entram apenas das temporadas com SOG apto: Premier League 2010-11 e 2014-15 a 2025-26; LaLiga
    2012-13 a 2014-15, 2017-18 a 2021-22 e 2023-24 a 2025-26. Nas demais, a leitura é ausente (nunca 0): o estado do
    clube não é atualizado e a variável sem histórico é imputada com a média do **treino** da temporada (como no H005);
  - jogos avaliados: só os de temporadas aptas dentro de cada janela, com os mesmos jogos para referência e variantes.
- **Janelas** (as mesmas do protocolo das ligas, ADR-0011): validação 2020-21 a 2022-23 e teste 2023-24 a 2025-26.
  Na LaLiga a validação fica com 2020-21 e 2021-22 (2022-23 não é apta). A temporada 2026-27 fica de fora (sem silver
  local: o football-data.org exige token).
- **Seleção, por liga, só na validação:** `select_with_parsimony` do repositório sobre o log loss 1X2, com
  complexidade 0 para a produção e 1 para A e B. A produção fica se estiver a até +0,001 da melhor (parcimônia
  ≤ +0,001); entre A e B vence o menor log loss.
- **Teste e veredito, por liga** (o teste só é olhado depois da seleção):
  - diferença pareada (escolhida − produção) do log loss 1X2 por jogo, IC 95% por 2.000 reamostragens dos mesmos
    jogos, semente 2027;
  - **APROVADA** se a validação escolheu A ou B e o limite superior do IC 95% no teste é < 0;
  - **PRECISA_REFINO** se a validação escolheu A ou B, a média no teste é < 0 e o IC cruza 0;
  - **REJEITADA** se a validação ficou com a produção ou se a média no teste é ≥ 0.
  - Só relatados, sem decidir: log loss de placar e de clean sheet por mando, e as duas variantes no teste.
- **Sanidades anti-vazamento (têm de dar exatamente 0,0):**
  - S1: em 20 datas sorteadas (semente 2027) na validação e no teste, apagar toda leitura de `SOG` de jogos na própria
    data ou depois não muda nenhuma variável de `SOG` de jogos até a data: máxima diferença absoluta = 0,0;
  - S2: as probabilidades de cada temporada avaliada não mudam quando se apagam do conjunto as temporadas posteriores
    a ela: máxima diferença absoluta = 0,0.
- **Saídas:** `notebooks/hipoteses/h013b_sog_ligas.py`, notebook `H013b_sog_ligas_europeias.ipynb` e
  `h013b_resultados.json` só com agregados (B1: nenhum nome ou id de clube, atleta ou jogo). Cru da ESPN fora do Git
  (`data/raw/espn_shots_leagues/`, coleta da H013a).

### H013b — resultado (2026-12-15)

Notebook `notebooks/hipoteses/H013b_sog_ligas_europeias.ipynb`; agregados em `notebooks/hipoteses/h013b_resultados.json`.
Rodado depois do pré-registro `ab22484`, sem mudança nele.

| Liga | Validação (escolhida) | Teste Δ 1X2 (IC 95%) | Teste Δ placar (IC 95%) | Veredito |
|---|---|---|---|---|
| Premier League | B, SOG do time: −0,0022 | −0,0042 (−0,0082 a −0,00003) | −0,0071 (−0,0132 a −0,0007) | **APROVADA** |
| LaLiga | A, soma de atletas: −0,0026 | −0,0009 (−0,0030 a +0,0012) | +0,0009 (−0,0026 a +0,0045) | **PRECISA_REFINO** |

- A referência reproduz o log loss 1X2 do tuning de produção no teste (0,98211 e 0,96830); S1 e S2 = 0,0.
- A diferença entre A e B na validação (≈0,0005) é menor que a parcimônia: a contagem de SOG não é decidida pelos dados.
- O limite superior do IC da Premier League fica colado em 0. A produção das ligas não muda; adotar é decisão do dono.

## H010c: resultado contra o pré-registro (2026-12-15) — PRECISA_REFINO

Notebook: `notebooks/hipoteses/H010c_xg_proprio_npxg.ipynb` (etapas em `h010c_resultado.py`). Segue o pré-registro
acima sem mudar nada. `src/` e a produção não mudam. Só agregados (B1).

- **Entrada:**
  - `duckai-aindada-acervo`, branch `claude/h010c-tabelas`, commit `a47f439`, arquivo
    `tabelas_h010c/v1/shots_commentary.parquet`.
  - SHA-256 `606a134e…8fd27`, igual ao do manifesto (`manifest.json`, SHA-256 `37da412e…`). As coordenadas
    recalculadas conferem.
  - 339.645 chutes: Série A 114.582, Premier League 116.231, LaLiga 108.832.
  - Série A excluída: 7 jogos (207 chutes), todos por gols acima do placar.
  - A Série A 2015–2017 vem de coleta nova do chat de Dados, não do cache deste ambiente.
- **Ajuste no pipeline:** `expected_sha256` passou a ler também o formato `{arquivo: {sha256: …}}` do manifesto
  real. A conferência continua sendo de igualdade exata.

### Nível 1 (log loss dos chutes sem pênalti da Série A, 36.827 chutes na validação)

| Opção | Validação 2018–21 | Teste 2022–25 | AUC teste |
|---|---|---|---|
| P1 serie_a / base | 0,22449 | 0,23188 | 0,8119 |
| **P1 serie_a / interações (escolhida)** | **0,22399** | 0,23135 | 0,8129 |
| P2 cross_league / base | 0,22407 | 0,23136 | 0,8135 |
| P2 cross_league / interações | 0,22350 | 0,23073 | 0,8145 |

- **Escolha pela regra pré-registrada:** P1/interações ganha da P1/base por 0,00050 (acima da margem de 0,0005). A
  P2/base não ganha da P1/interações. A P2/interações ganha dela por 0,00049, abaixo da margem.
- As margens são de quinta casa decimal. O pré-treino em PL/LaLiga é a melhor opção em log loss e AUC, mas não passa
  a margem.
- **Calibração (escolhida):** ECE por decis de 0,0072 na validação, 0,0047 no teste e 0,0072 em 2026. No decil mais
  alto, o npxG médio é 0,385 no teste e a taxa de gol 0,368.
- **Pênaltis:** 1.327 chutes de pênalti na Série A sem jogos excluídos, nenhum com npxG. Foram contados à parte, por
  temporada, no notebook.

### Nível 2 (log loss, 1.520 jogos na validação e no teste, 380 em 2026)

| Configuração | Validação Δ 1X2 / Δ placar | Teste Δ 1X2 [IC 95%] | Teste Δ placar [IC 95%] | 2026 Δ 1X2 / Δ placar |
|---|---|---|---|---|
| Sem finalizações | +0,00303 / +0,00558 | +0,00209 | +0,00035 | +0,00270 / +0,00295 |
| **B: npxG + SOG (3, 8) (escolhida)** | −0,00038 / −0,00092 | **−0,00091 [−0,00185; −0,00002]** | −0,00004 [−0,00154; +0,00150] | −0,00005 / −0,00125 |
| B: npxG + SOG (5, 5) | −0,00004 / −0,00064 | −0,00094 [−0,00190; +0,00003] | −0,00083 [−0,00240; +0,00076] | −0,00064 / −0,00190 |
| B: npxG + SOG (5, 10) | −0,00023 / −0,00061 | −0,00088 [−0,00172; −0,00005] | −0,00018 [−0,00157; +0,00120] | −0,00067 / −0,00139 |
| A: npxG substitui (3, 8) | +0,00159 / +0,00229 | −0,00014 | −0,00005 | +0,00064 / −0,00230 |
| A: npxG substitui (5, 5) | +0,00190 / +0,00267 | −0,00006 | −0,00107 | −0,00058 / −0,00345 |
| A: npxG substitui (5, 10) | +0,00180 / +0,00276 | +0,00019 | −0,00005 | −0,00010 / −0,00243 |

- **Elegíveis:** as 3 variantes do modo B. A escolhida foi a de menor log loss de placar na validação: B (3, 8).
- No modo A, o npxG sozinho é pior que o SOG na validação.
- **Teste da escolhida:** 1X2 −0,00091, com IC 95% inteiro abaixo de 0, mas acima da parcimônia de −0,001. O placar
  fica em −0,00004, com IC cruzando 0.
- **SG:** nenhuma métrica piora com IC acima de 0. O 2026 tem a direção do 1X2 só no limite (−0,00005).

### Sanidades e reprodução
- Sanidades:
  1. Desfechos futuros em 2018, 2022 e 2026: 0,0.
  2. Corte cross-league em 2018 e 2022, nas duas variantes: 0,0.
  3. Leituras futuras (25 jogos desde 2018; npxG com meias-vidas 3 e 10, SOG com 8): 0,0.
  4. Placares futuros (S = 2022, B (3, 8)): 0,0.
  5. Produção sem finalizações igual a `walk_forward_predictions`: 0,0.
- As temporadas e as amostras das sanidades foram fixadas no código antes da execução. O pré-registro não as listava.
- **Reprodução:**
  - a referência é igual ao `walk_forward_predictions` de produção com `elo_attack_defense_sog` (diferença 0,0);
  - log loss 1X2 2019–2025 = 1,01855, igual ao ADR-0022;
  - sem finalizações = 1,02093.

### Veredito: `PRECISA_REFINO`
- **Critérios:**
  - elegível na validação: sim;
  - ganho consistente no teste: **não** (o 1X2 melhora com IC abaixo de 0, mas −0,00091 não passa a parcimônia de
    −0,001);
  - sem piora de SG: sim;
  - direção confirmada em 2026: não, porque nenhum critério de ganho se qualificou.
- **Leitura:**
  - O ganho do H010c sobre a referência é da ordem de 0,001 no 1X2, no limite da parcimônia.
  - As três variantes do modo B dão o mesmo sinal no teste.
  - Mais histórico de chutes não fez o npxG substituir o SOG.
- Não há recomendação de adoção. A decisão sobre um refinamento (novo pré-registro) é do dono.

## H013b — apêndice pedido pelo 06 (2026-12-16)

Só relato: **o veredito e o pré-registro da H013b não mudam.** Pedido pelo Agente 06 na auditoria da H013b (liberada
com ressalvas). Script `notebooks/hipoteses/h013b_apendice_06.py`; agregados em
`notebooks/hipoteses/h013b_apendice_06.json` (B1). Mesmas previsões walk-forward da H013b (reproduzidas: médias e IC
95% do teste inteiro iguais às de `h013b_resultados.json`), semente 2027, 2.000 reamostragens pareadas. Sem coleta nova.

**Teste inteiro (2023-24 a 2025-26), Δ = variante − produção, IC 95% e IC 97,5% (Bonferroni para 2 ligas):**

| Liga | Variante | Δ 1X2 | IC 95% | IC 97,5% | Δ placar | IC 97,5% placar |
|---|---|---|---|---|---|---|
| Premier League | A atletas | −0,00376 | [−0,00758; −0,00002] | [−0,00803; +0,00048] | −0,00612 | [−0,01277; +0,00035] |
| Premier League | **B time (escolhida)** | −0,00418 | [−0,00823; −0,00003] | [−0,00883; +0,00042] | −0,00710 | [−0,01422; +0,00012] |
| LaLiga | **A atletas (escolhida)** | −0,00090 | [−0,00303; +0,00115] | [−0,00333; +0,00149] | +0,00095 | [−0,00308; +0,00489] |
| LaLiga | B time | −0,00024 | [−0,00240; +0,00192] | [−0,00282; +0,00224] | +0,00119 | [−0,00255; +0,00500] |

**Por temporada de teste (380 jogos cada), Δ e IC 95%:**

| Liga | Temporada | A: Δ 1X2 | A: Δ placar | B: Δ 1X2 | B: Δ placar |
|---|---|---|---|---|---|
| Premier League | 2023-24 | −0,0055 [−0,0114; +0,0005] | −0,0072 [−0,0172; +0,0023] | −0,0059 [−0,0124; +0,0006] | −0,0134 [−0,0250; −0,0022] |
| Premier League | 2024-25 | −0,0026 [−0,0097; +0,0040] | −0,0043 [−0,0153; +0,0064] | −0,0029 [−0,0105; +0,0042] | −0,0004 [−0,0126; +0,0113] |
| Premier League | 2025-26 | −0,0032 [−0,0100; +0,0038] | −0,0069 [−0,0155; +0,0019] | −0,0038 [−0,0112; +0,0038] | −0,0075 [−0,0166; +0,0016] |
| LaLiga | 2023-24 | +0,0005 [−0,0029; +0,0039] | +0,0041 [−0,0016; +0,0099] | +0,0008 [−0,0029; +0,0044] | +0,0037 [−0,0024; +0,0093] |
| LaLiga | 2024-25 | −0,0033 [−0,0069; +0,0002] | −0,0009 [−0,0066; +0,0051] | −0,0024 [−0,0062; +0,0011] | −0,0006 [−0,0056; +0,0045] |
| LaLiga | 2025-26 | +0,0001 [−0,0040; +0,0043] | −0,0004 [−0,0076; +0,0064] | +0,0009 [−0,0034; +0,0050] | +0,0005 [−0,0063; +0,0069] |

O IC 97,5% por temporada está no JSON.

**Cobertura de SOG nas temporadas de teste:** leitura do próprio jogo em 100% dos jogos, nas duas variantes e nas duas
ligas; as quatro variáveis existem antes da imputação em 99,7% a 100% (a causa das faltas não foi
investigada).

**Calibração do 1X2 no teste (ECE de 10 faixas, `calibration_report`, em p.p.; mandante / empate / visitante):**

| Liga | Produção | A atletas | B time |
|---|---|---|---|
| Premier League | 2,40 / 1,80 / 2,52 | 4,65 / 1,63 / 2,05 | 3,71 / 1,86 / 1,50 |
| LaLiga | 3,84 / 3,48 / 2,62 | 4,74 / 3,74 / 3,52 | 5,02 / 3,69 / 3,50 |

ECE por temporada no JSON.

**Leitura (relato, sem decisão):**

- Com a correção de Bonferroni, nenhum IC do teste inteiro fica abaixo de 0: a variante B da Premier League passa a
  cruzar 0 (limite superior +0,00042).
- Na Premier League, o sinal do 1X2 é negativo nas três temporadas para A e B, sem IC por temporada abaixo de 0; no
  placar, só B em 2023-24 fica abaixo de 0.
- Na LaLiga, o sinal muda de temporada para temporada; só 2024-25 é negativo nas duas variantes.
- A ECE do mandante piora com o SOG na Premier League (2,40 → 3,71 em B) e nas duas variantes da LaLiga; a do visitante
  melhora na Premier League. A calibração de clean sheet, apontada pelo 06, está no `h013b_resultados.json`.

## Critério de avaliação prospectiva da Série B 2027 (ADR-0023, Onda 1, item 4; Agente 00, 2026-12-16) — proposto

Registrado **antes** de qualquer previsão da Série B 2027. Nenhum número abaixo foi calculado: é a regra, não o
resultado. O 06 revisa antes da primeira rodada; sem essa revisão, a avaliação de 2027 fica só descritiva.

**Modelo avaliado.** Só o publicado, `serie-b-0.2.0+cmp-elo-ad-0.3.0` (`data/gold/serie_b_model_config.json`),
congelado durante a temporada (ADR-0018, item 2). Não há modelo sombra na Série B em 2027. Uma hipótese da Onda 2 do
ADR-0023 (força inicial dos rebaixados da Série A) só vira sombra com pré-registro próprio, feito antes da primeira
rodada.

**Alteração aceita pelo ADR-0024 (2026-12-25), antes de qualquer previsão de 2027.** Sem calendário da Série B, a
unidade passa a ser a publicação. Cada jogo é avaliado pela última gravação em que ainda estava sem placar, com
gravação recuada de 96 h e detector de persistência. As fases passam a ser faixas de jogos observados ([0,120), [120,250) e
[250,370)), e o bootstrap usa blocos de semana. O texto abaixo vale onde o ADR-0024 não o altera.

**Unidade e elegibilidade.** As mesmas da Série A 2027 (seção "Critério de avaliação prospectiva de 2027"):
- uma gravação oficial por rodada, pelas regras de `eligible_by_round`
  (`src/brasileirao/storage/prospective_archive.py`);
- jogo avaliado com a gravação da rodada dele;
- jogo sem placar `finished` fica fora, e nenhum resultado é imputado.

Pré-requisito: a Série B precisa estar no registro prospectivo (R6 do ADR-0023). O gravador existe desde o PR #101
(`record_serie_b_round`), mas nenhum workflow o chama. Se mais de
10% das rodadas ficarem sem gravação elegível, a avaliação da temporada é **inconclusiva**.

**Referência fixa.** A taxa base é a frequência de vitória do mandante, empate e vitória do visitante na Série B de
2021 a 2026, só jogos `finished`. O 06 calcula esses valores do silver antes da primeira rodada e registra os três
números e o hash dos dados nesta seção. Nada de 2027 entra na referência.

**Métricas de partidas.**
- Log loss 1X2 e RPS, do publicado e da taxa base.
- Diferença média por jogo (publicado − taxa base), com IC 95% por bootstrap em blocos de rodada (10.000
  reamostragens, semente 2027). Descritivas: Brier e log loss de placar.

**Métricas de temporada** (rodadas 1 a 37, 20 clubes):
- cobertura da faixa de 90% dos pontos finais, no geral e por fase (1–12, 13–25, 26–37);
- log loss da posição final;
- Brier das zonas do TOML `serie_b_2027.toml`, que ainda não existe: acesso direto, playoff e rebaixamento. Sem o
  TOML aprovado antes da primeira rodada, só cobertura e log loss de posição contam.

**Uso do resultado** (só a régua do ADR-0023; nada muda no modelo durante 2027):
- R4: verde se o log loss 1X2 do publicado for menor que o da taxa base; senão, vermelho, e a Série B vira prioridade
  da Onda 2.
- R5: os limiares do ADR-0023 (0,87 e 0,83) aplicados à cobertura de cada fase.
- Troca de modelo para 2028 só por ADR, com backtest e este registro (ADR-0018, item 2).

## H014: incerteza da simulação da LaLiga com mais simulações e checkpoints (ADR-0023, Onda 1, R5) — PRÉ-REGISTRO (2026-12-23)

**Pré-registro, gravado antes de qualquer execução.** Este commit não traz código nem resultado.
- O código vai para `notebooks/hipoteses/h014_incerteza_laliga.py` e o notebook para `H014_incerteza_laliga.ipynb`.
- Os dois só rodam depois do merge do PR #95 (zonas e desempate da liga no backtest, ADR-0023 R3), sobre a `main`
  resultante.
- `src/` não muda. A adoção, se houver, vale só na temporada 2027/28 da LaLiga (ADR-0018) e é decisão do dono.

- **Motivo:**
  - Na LaLiga, o intervalo de 90% dos pontos finais cobre 0,85–0,88 no teste (`league_backtest_zones_la-liga.json`),
    abaixo da meta do R5.
  - O H008 mostrou que 9 checkpoints com 2.000 simulações não separam configurações de incerteza próximas.
- **Hipótese:** com mais simulações e mais checkpoints, a escolha da incerteza na validação leva a uma cobertura de
  90% no teste mais perto do nominal, sem piorar o log loss da posição.
- **Configuração atual (referência):** `forca_sd_0.025`, parâmetros de rating da Série A, `ligas-0.1.0+cmp-elo-ad-0.3.0`
  (`data/gold/league_model_config_la-liga.json`). Os parâmetros de rating e o modelo de gols ficam congelados: só a
  incerteza da simulação muda.

### Dados e protocolo
- **Entrada:** histórico openfootball fixado em `data/reference/league_source_pins.json` (commit e SHA-256), lido por
  `history_records`, o mesmo da produção.
- **Temporadas:** validação 2020/21–2022/23; teste 2023/24–2025/26 (`split_seasons(2026)`, ADR-0006/ADR-0011). O
  teste só é relatado.
- **Checkpoints:** rodadas 5, 10, 15, 20, 25, 30 e 35 de cada temporada, ou seja, 21 na validação e 21 no teste (eram 9
  e 9).
- **Simulações:** 20.000 por checkpoint e variante (eram 2.000).
- **Motor e régua:** `prepare_checkpoints` e `score_simulation_variants` da `main` depois do #95, com 3 rebaixados,
  desempate da LaLiga e `LeagueSimulator`. Ratings fixos no resto da temporada, como na produção.
- **Sementes:** 2027 para a escolha e as métricas relatadas; 2028 e 2029 só para a estabilidade da escolha.

### Grade (em ordem de complexidade)
1. `sem_incerteza`;
2. `coeficientes` (sorteio dos coeficientes do modelo de gols);
3. `forca_sd` ∈ {0,025; 0,05; 0,075; 0,1; 0,125; 0,15}, força latente por clube N(0, sd²) na escala log dos gols.

São 8 variantes, todas `SimulationUncertainty` já existentes. As duas últimas forças ampliam a grade atual (que vai até
0,1).

### Escolha e critério
- **Métrica de escolha (só validação):** log loss da posição final, média dos 21 checkpoints. Parcimônia de 0,001: uma
  variante mais complexa só ganha se melhorar o log loss em mais de 0,001 (`select_with_parsimony`, na ordem acima).
- **Estabilidade:** a escolha é refeita com as sementes 2028 e 2029. Ela é **estável** se pelo menos 2 das 3 sementes
  escolhem a mesma variante.
- **Relatado, sem decidir:**
  - no teste: log loss da posição, Brier de título, top 4 e rebaixamento (3), MAE dos pontos e cobertura do IC 90% por
    rodada e na média;
  - o mesmo para a configuração atual.
- **Veredito:**
  - `APROVADA` quando valem todos:
    1. a escolhida é diferente da atual;
    2. a escolha é estável;
    3. no teste, a cobertura média do IC 90% fica em [0,88; 0,92] e nenhuma rodada fica abaixo de 0,83 (limiares
       propostos do ADR-0023);
    4. o log loss da posição no teste não piora mais que 0,001 contra a atual.
  - `REJEITADA` se a escolhida for a atual, ou se a cobertura média no teste da escolhida não ficar mais perto de
    0,90 que a da atual.
  - `PRECISA_REFINO` nos demais casos (por exemplo, escolha instável, ou cobertura melhor mas fora de [0,88; 0,92]).

### Sanidades (antes do resultado)
1. **Reprodução:** com as rodadas 10/19/28, 2.000 simulações, semente 7 e `forca_sd_0.025`, o código do H014 reproduz
   as métricas de teste de `data/gold/league_backtest_zones_la-liga.json` com diferença 0,0. Sem isso, não há
   resultado.
2. **Sem vazamento:** o estado e o modelo de cada checkpoint vêm só de jogos até a data de referência
   (`build_state_as_of` e `training_window`). Corromper os placares posteriores à data de um checkpoint não muda as
   previsões dele (diferença 0,0, em 3 checkpoints sorteados com a semente 2027).

### Governança
- Só agregados (B1); nenhum relatório novo em `data/gold/` sem decisão de adoção.
- Não muda `league_model_config_la-liga.json`, `league_tuning_report_la-liga.json` nem `MODEL_VERSION`.

## H014: resultado contra o pré-registro (2026-12-23) — REJEITADA

Notebook: `notebooks/hipoteses/H014_incerteza_laliga.ipynb`. Código em `h014_incerteza_laliga.py` e agregados em
`h014_resultados.json`. A execução seguiu o pré-registro acima sem mudanças, sobre a `main` com o #95 (`a36c800`).
`src/` e o modelo publicado não mudam.

- **Sanidades:**
  - reprodução do `league_backtest_zones_la-liga.json` (rodadas 10/19/28, 2.000 simulações, semente 7): diferença 0,0;
  - placares posteriores a 3 checkpoints sorteados: diferença 0,0 nas simulações.
- **Validação** (log loss da posição e cobertura do IC 90%; 21 checkpoints; 20.000 simulações; semente 2027):

  | Variante | Log loss da posição | Cobertura |
  |---|---|---|
  | sem incerteza | 1,8122 | 0,914 |
  | coeficientes | 1,8122 | 0,914 |
  | **força 0,025 (atual, escolhida)** | **1,8103** | 0,917 |
  | força 0,05 | 1,8139 | 0,936 |
  | força 0,075 | 1,8215 | 0,940 |
  | força 0,1 | 1,8330 | 0,955 |
  | força 0,125 | 1,8482 | 0,971 |
  | força 0,15 | 1,8681 | 0,981 |

- **Estabilidade:** a semente 2027 escolhe força 0,025, a 2028 escolhe coeficientes e a 2029 escolhe sem incerteza. A
  escolha **não é estável**: as três primeiras variantes ficam dentro de 0,002 no log loss da posição, e o ruído das
  sementes basta para trocar a escolha.
- **Teste** (relatado; 21 checkpoints): a configuração atual cobre 0,893 em média e 0,85–0,97 por rodada.

  | Rodada | 5 | 10 | 15 | 20 | 25 | 30 | 35 |
  |---|---|---|---|---|---|---|---|
  | Cobertura | 0,883 | 0,867 | 0,917 | 0,850 | 0,900 | 0,867 | 0,967 |

  Log loss da posição 1,9731; Brier de rebaixamento (3) 0,0603.
- **Informativo, sem decidir nada:** no teste, força 0,075 tem log loss da posição 1,9612 e cobertura 0,905. É um teste
  já visto, então não sustenta uma troca.
- **Veredito: `REJEITADA`.** A escolhida na validação é a configuração atual. Critérios: escolhida diferente da atual,
  não; escolha estável, não; cobertura média no alvo, sim; nenhuma rodada abaixo de 0,83, sim; log loss sem piora, sim.
- **Leitura para o R5 (ADR-0023):**
  - Com 21 checkpoints e 20.000 simulações, a configuração atual da LaLiga cobre 0,893 no teste, dentro da meta de
    0,88–0,92.
  - A faixa de 0,85–0,88 vinha de 9 checkpoints com 2.000 simulações.
  - Pelos limiares propostos, o R5 continua amarelo: há rodadas entre 0,83 e 0,87 (10, 20 e 30). A classificação é do
    Agente 00.
- **Não repetir:** reescolher a força latente da LaLiga com 3 temporadas de validação. A diferença entre as variantes
  mais simples fica abaixo do ruído entre sementes.

## H013c: sombra do SOG nas ligas em 2026-27 (card cerebro-operacao#208) — PRÉ-REGISTRO (2026-12-25)

**Pré-registro, gravado antes de coletar ou rodar qualquer coisa de 2026-27.** Este commit não traz código nem
resultado. O código vai para `notebooks/hipoteses/h013c_sombra_sog_ligas.py`, com notebook
`H013c_sombra_sog_ligas.ipynb` e agregados em `h013c_resultados.json`. `src/` e o modelo publicado não mudam.

- **Decisão do dono:**
  - a H013b deu Premier League `APROVADA` (variante B, IC colado em 0) e LaLiga `PRECISA_REFINO`;
  - o dono decidiu não adotar agora e medir em sombra na temporada 2026-27, que nenhum teste viu, sem refazer o
    backtest.
- **Hipótese:** na temporada 2026-27, o modelo de gols com SOG (meias-vidas 3 e 8) tem log loss 1X2 menor que a
  produção das ligas.

### Modelos (congelados, sem novo ajuste)
- **Referência:** a produção das ligas, `elo_attack_defense` com os parâmetros de `league_model_config_<liga>.json`. A
  janela de treino e a dispersão são as de produção, como na H013b.
- **Premier League:** variante **B** da H013b, com o SOG do time e preenchimento pela soma de atletas
  (`elo_attack_defense_sog`).
- **LaLiga:** variante **A** da H013b, com o SOG pela soma de atletas.
- Meias-vidas 3 (feito) e 8 (sofrido), sem reinício entre temporadas. Variável nula imputada pela média do treino,
  como na H013b e no ADR-0022.
- Código: as mesmas funções da H013b (`h013b_sog_ligas.py`), sem mudar parâmetros.

### Dados
- **Placares até 2025-26:** openfootball fixado em `data/reference/league_source_pins.json` (commit e SHA-256), como na
  H013b.
- **Placares de 2026-27:** openfootball (CC0, a mesma fonte do histórico das ligas), fixado nos commits que existiam
  antes deste pré-registro:
  - Premier League: `openfootball/england@6e4993ec11ef5f5951ad0d6406f2c98eafa57c34` (2026-12-11),
    `2026-27/1-premierleague.txt`;
  - LaLiga: `openfootball/espana@2a585f770010c88d2bd9875f7ab9ecbcf8a9d5dd` (2026-12-10), `2026-27/1-liga.txt`.

  O SHA-256 de cada arquivo é gravado no resultado. Jogo sem placar no arquivo fica fora (nunca 0 x 0) e é contado.
- **Leituras de SOG:** `summary` da ESPN do acervo privado `duckai-aindada-acervo`, `espn_summary_ligas/v1`
  (capturas de 2026-12-14). Antes do uso, cada arquivo é conferido contra o SHA-256 do manifesto.
  - Se faltar o `summary` de algum jogo de 2026-27 até a data de corte, ele é coletado com o coletor do #90
    (`brasileirao.data_pipeline.espn_shots`, sem alteração).
  - Regra de rede: uma tentativa por host; falha passageira, no máximo uma repetição.
  - Uso interno de pesquisa, sem redistribuição; termos da ESPN `[não lido]`.
- **Data de corte:** **2026-12-07** nas duas ligas. Entram todos os jogos de 2026-27 com data até o corte e placar no
  arquivo fixado.
- **Cobertura relatada:**
  - jogos até o corte;
  - jogos com placar;
  - jogos com SOG utilizável (os dois lados lidos na variante da liga);
  - jogos inaptos, sem leitura ou com leitura contraditória;
  - divergências de placar entre openfootball e ESPN (só relatadas).

### Previsão
- Walk-forward da temporada 2026: o modelo é treinado só com temporadas anteriores (janela de produção) e as variáveis
  de cada jogo usam o estado da véspera (Elo e ataque/defesa pré-jogo e SOG com decaimento até a data anterior, em lote
  por data).
- Não há reajuste dentro da temporada. Nenhuma informação do dia do jogo ou posterior entra.

### Métricas e critério (por liga)
- **Log loss 1X2 e de placar exato:** diferença pareada (sombra − referência) nos mesmos jogos, com IC por reamostragem
  (2.000 reamostragens, semente 2027).
- **Bonferroni para 2 ligas:** o IC de decisão é o de **97,5%** (percentis 1,25 e 98,75), como no apêndice do #87. O IC
  de 95% também é relatado.
- **Calibração, só relatada:**
  - 1X2 por faixa de probabilidade prevista (10 faixas de 0,1), com a frequência observada;
  - clean sheet por mando, por faixa, contra a observada;
  - log loss de clean sheet pareado.
- **Critério** (só o 1X2 decide):
  - **confirma** se a diferença média for negativa e o IC de 97,5% ficar inteiro abaixo de 0;
  - **contraria** se a diferença média for positiva e o IC de 97,5% ficar inteiro acima de 0;
  - **inconclusiva** se o IC de 97,5% cruzar 0.
- **Dados:** se a cobertura de SOG utilizável ficar abaixo de 90% dos jogos avaliados de uma liga, o resultado dela é
  relatado como **inconclusivo por dados**, sem confirmar nem contrariar.
- **Uso:** a sombra informa a decisão do dono sobre adotar o SOG nas ligas na temporada 2027-28 (ADR-0018). Ela não
  muda nada publicado em 2026-27.

### Sanidades (exigidas antes do resultado)
1. **Reprodução:** com os dados até 2025-26, o código reproduz a H013b (`h013b_resultados.json`): log loss 1X2 do
   teste 2023–2025 da referência (0,98211 na PL e 0,96830 na LaLiga) e da variante de cada liga. A diferença tem de ser
   0,0 (tolerância de 1e-12, por arredondamento de ponto flutuante). Sem isso, não há resultado.
2. **Leituras posteriores:** apagar as leituras de SOG de jogos com data ≥ D não muda as variáveis de SOG dos jogos até
   D, em 20 datas de 2026-27 sorteadas com a semente 2027. A diferença tem de ser 0,0.

### Governança
- B1: só agregados, sem ID nem nome de clube ou jogo nas saídas.
- O bruto da ESPN fica no cache local, fora do Git.

## H013c: resultado contra o pré-registro (2026-12-25) — inconclusiva nas duas ligas

Notebook: `notebooks/hipoteses/H013c_sombra_sog_ligas.ipynb`. Código em `h013c_sombra_sog_ligas.py` e agregados em
`h013c_resultados.json`. A execução seguiu o pré-registro acima sem mudanças. `src/` e o modelo publicado não mudam.

- **Sanidades:**
  - S1, reprodução da H013b (referência e variante, teste 2023–2025): diferença 0,0 nas duas ligas;
  - S2, leituras posteriores (20 datas de 2026-27): diferença 0,0 nas duas ligas.
- **Placares de 2026-27 (limite da fonte fixada):** os arquivos do openfootball nos commits do pré-registro só trazem
  placar até a rodada 6 da Premier League (até 2026-10-12) e a rodada 7 da LaLiga (até 2026-09-20). Pela regra
  pré-registrada, os jogos seguintes até o corte ficaram fora, sem placar imputado.

  | Liga | Jogos até o corte | Com placar (avaliados) | Fora sem placar | SOG utilizável | Placar openfootball × ESPN divergente |
  |---|---|---|---|---|---|
  | Premier League | 140 | 60 | 80 | 60 (100%) | 0 |
  | LaLiga | 150 | 69 | 81 | 69 (100%) | 0 |

- **Antes × depois** (log loss na temporada 2026-27, jogos avaliados):

  | Liga | Referência 1X2 / placar | Sombra 1X2 / placar | Δ 1X2 [IC 97,5%] | Δ placar [IC 97,5%] |
  |---|---|---|---|---|
  | Premier League (B) | 1,0341 / 3,0713 | 1,0436 / 3,0753 | +0,0095 [−0,0094; +0,0279] | +0,0040 [−0,0296; +0,0358] |
  | LaLiga (A) | 0,9545 / 2,9980 | 0,9474 / 2,9770 | −0,0072 [−0,0172; +0,0027] | −0,0209 [−0,0420; −0,0002] |

- **Clean sheet:** nenhum IC de 97,5% exclui 0. A calibração por faixa está no notebook (só relatada).
- **Veredito, pelo critério do 1X2:** **inconclusiva** nas duas ligas, porque o IC de 97,5% cruza 0.
  - Na Premier League, a sombra fica pior em média (+0,0095).
  - Na LaLiga, fica melhor (−0,0072 no 1X2). O placar exato tem IC inteiro abaixo de 0, mas só relatado; não decide.
- **Leitura:**
  - **Falta de poder, não ausência de efeito.** A largura do IC de 97,5% do Δ 1X2 é de 0,0373 na PL e de 0,0199 na
    LaLiga, várias vezes o ganho da H013b (cerca de 0,004 no 1X2). Com 60 e 69 jogos, um efeito desse tamanho não
    poderia ser detectado; o resultado não mostra que o SOG não ajuda.
  - A limitação vem da fonte de placares fixada, não do SOG: a cobertura de SOG foi de 100%.
  - Uma remedição com mais jogos depende de uma fonte de placares de 2026-27 mais completa, com novo pré-registro
    ou emenda. Decisão do dono.

### H013c, emenda 1: placares do football-data.org — PRÉ-REGISTRO DA EMENDA (2026-12-25)

**Gravada antes de acessar a fonte nova.** O resultado acima continua registrado como está. Motivo: o openfootball
fixado só tinha placar até a rodada 6 (PL) e a 7 (LaLiga), e a medição ficou sem poder (largura do IC de 97,5% de
0,0373 e 0,0199). Pedido do dono no chat de Modelagem ("Remedir com emenda").

- **Muda só a fonte dos placares de 2026-27:** football-data.org v4, a mesma da produção das ligas.
  - Coleta pelo código de produção, sem alteração: `fetch_football_data`, `parse_football_data` e `current_records`,
    competições `PL` e `PD`, temporada 2026.
  - Termos conforme o catálogo, conferidos em 2026-10-29 por outra sessão; não relidos aqui.
  - Entram só jogos `finished` com data até o **mesmo corte, 2026-12-07**.
  - O SHA-256 do JSON baixado é gravado no resultado.
- **Fica igual ao pré-registro `1a94a72`:**
  - modelos congelados (PL B, LaLiga A, meias-vidas 3 e 8);
  - SOG do acervo, conferido pelo SHA-256;
  - walk-forward com o estado da véspera;
  - métricas, IC de 95% e de 97,5% (Bonferroni), semente e reamostragens;
  - critério confirma, inconclusiva ou contraria pelo 1X2;
  - cobertura mínima de 90% e as sanidades S1 e S2.
- **Conferência (só relatada):** jogo a jogo, os placares do football-data.org contra os do openfootball fixado e
  contra a ESPN, nos jogos em comum. Uma divergência é contada e relatada; não muda a regra.
- **Transparência:**
  - os jogos das rodadas 1 a 6 (PL) e 1 a 7 (LaLiga) já foram vistos na medição anterior e voltam a entrar;
  - o resultado desta emenda passa a ser a leitura principal da H013c, e o anterior fica como registro;
  - se o football-data.org não puder ser acessado nesta sessão, não há resultado da emenda e nada muda.
