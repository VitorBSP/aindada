# Índice de hipóteses

Protocolo (dono do produto, 2026-12-05): um notebook reproduzível por hipótese em
`notebooks/hipoteses/H<NNN>_<slug>.ipynb`, com card, versão dos dados, commit e semente, walk-forward sem
vazamento, tabela antes × depois e veredito `APROVADA`, `REJEITADA` ou `PRECISA_REFINO`. Os dados ficam fora do
git (`data/raw/`, `data/silver/`, `data/gold/`). Para reproduzir, refaça a ingestão indicada no notebook com o
mesmo commit e confira os SHA-256 da célula de proveniência. Identificadores de clube ou de jogo da base de
pesquisa não entram nos notebooks (decisão B1).

| ID | Hipótese | Card | Veredito | Notebook |
|---|---|---|---|---|
| H001 | reservado pelo chat de dados | — | — | — |
| H002 | Elo unificado Série A + Série B para promovidos e rebaixados | [cerebro-operacao#88](https://github.com/VitorBSP/cerebro-operacao/issues/88) | **REJEITADA** | [`H002_elo_unificado_serie_a_b.ipynb`](H002_elo_unificado_serie_a_b.ipynb) |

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
