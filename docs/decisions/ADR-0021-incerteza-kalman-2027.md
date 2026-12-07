# ADR-0021 — Incerteza de força por clube (Kalman, H003b) no motor da Série A a partir de 2027

- Status: **aceito pelo dono do produto** (2026-12-07, chat: "Decisão do dono registrada para o motor de 2027:
  promover a variante de incerteza por clube tipo Kalman do H003b").
- Responsáveis: Agente 00 (decisão e registro), 02 (implementação), 06 (validação e auditoria prospectiva).
- Card: [VitorBSP/cerebro-operacao#87](https://github.com/VitorBSP/cerebro-operacao/issues/87).
- Evidência: `notebooks/hipoteses/H003b_incerteza_kalman_refino.ipynb` (PR #33) e `docs/methodology/validation.md`
  (H003 e H003b).

## Contexto

Com ratings fixos, o intervalo de 90% dos pontos finais da Série A cobre só ~83% no teste 2019–2025: o modelo é
confiante demais na temporada. O H003b dá a cada clube uma força latente `N(0, P_i)`, fixa na temporada simulada, com
`P` crescendo na entressafra (`s_off`), encolhendo a cada jogo (`r`) e com ruído durante a temporada (`q_round`).
Escolhido na validação 2013–2018: `s_off = 0,08`, `r = 0,5`, `q_round = 0,01`.

| Teste 2019–2025 (semente 7) | Produção | H003b |
|---|---|---|
| Cobertura IC 90% (geral / rodadas 1–12) | 82,95% / 77,98% | 87,34% / 84,52% |
| Log loss de posição | 2,1780 | 2,1464 (−0,0316) |
| Brier título / G4 / rebaixamento | 0,0267 / 0,0695 / 0,0908 | 0,0266 / 0,0690 / 0,0889 |
| Semente 11: cobertura / log loss | 83,03% / 2,1772 | 87,32% / 2,1469 |
| 2026: cobertura (geral / rodadas 1–12) / log loss | 82,8% / 78,3% / 2,2515 | 86,9% / 87,9% / 2,2191 |

Pela regra pré-registrada, o veredito foi `PRECISA_REFINO`: a cobertura do teste ficou **0,66 p.p. abaixo** do corte
de 88% (e 0,48 p.p. abaixo dos 85% da fase inicial).

## Decisão

1. **Adotar o H003b no motor da Série A a partir da temporada 2027**, apesar do corte não atingido. Justificativa do
   dono: o H003b é melhor que a produção em **todas** as métricas do teste (cobertura, log loss de posição e os três
   Brier), nas duas sementes, e também em 2026; a diferença para o corte é pequena e a confirmação será prospectiva.
2. **É uma decisão tomada depois de ver o teste**, registrada como tal (ressalva do Agente 06 em `validation.md`). Ela
   não muda o critério nem o veredito do H003b, que continua `PRECISA_REFINO`.
3. **Confirmação prospectiva em 2027**: o registro de previsões publicadas (ADR-0017) mede a cobertura do intervalo de
   90% rodada a rodada. Se, ao fim de 2027, a cobertura publicada ficar abaixo da produção anterior, ou se o log loss
   de posição piorar, a variância volta a zero na virada para 2028 (basta tirar a chave `club_strength_variance`).
4. **Alcance**: só a Série A (`data/gold/model_config.json`, `club_strength_variance` com `from_season: 2027`). Série
   B, ligas europeias, Champions, LoL e o `export-match-priors` (schema intacto) não mudam.
5. **Rótulo do modelo**: o `MODEL_VERSION` global continua `cmp-elo-ad-0.3.0`, porque trocá-lo relabelaria produtos
   cujos números não mudam (Série B, ligas, `match_priors` da ponte) e marcaria a história de 2026 como recalculada.
   Os snapshots e a revisão rodada a rodada das temporadas em que a variância vale saem com
   `cmp-elo-ad-0.3.0+kalman-h003b`, e o `simulation_uncertainty` do snapshot traz `club_variance_s_off`, `_r` e
   `_q_round`. O `metrics.json` do site leva o mesmo rótulo e guarda o do backtest em `backtest_model_version`.

## Implementação

- `config.ClubStrengthVariance(s_off, r, q_round, from_season)`; `ModelConfig.club_variance`, lido da chave
  `club_strength_variance` do `model_config.json` (ausente = desligado).
- `simulation/club_variance.py`: desvio `√P` de cada clube na data de referência, só com a **contagem** de jogos
  encerrados até ela (nenhum resultado entra; nenhum dado posterior).
- `SeasonSimulator.run(..., club_strength_sd)`: `sd_i = √(strength_sd² + club_sd_i²)`, mesmo gerador `(seed, 2)`.
  Vazio ou zeros reproduz exatamente a execução anterior (teste).
- `pipeline.prepare_simulation` calcula o desvio; `build_snapshot` e `build_round_review` o usam (a simulação
  intermediária da revisão usa o desvio da visão anterior, junto com a força anterior).
- O backtest (`validation/report.py`) preserva a chave ao reescrever o `model_config.json`.

## Custo medido (2026-12-07, 4 CPUs x86_64 deste ambiente, base de pesquisa)

| Momento (temporada 2026) | 20.000 simulações sem variância | com variância H003b |
|---|---|---|
| Pré-temporada (380 jogos restantes) | 18,6–19,0 s | 19,5–20,3 s |
| Rodada 19 (~190 restantes) | 9,3–9,5 s | 9,6–10,0 s |

Acréscimo de 3% a 5%. O cálculo do desvio custa menos de 0,1 s. O snapshot publicado usa 100 mil simulações (`publish-site.yml`): por extrapolação linear, a pré-temporada passaria
de ~93 s para ~98 s. Não foi medido no runner do Actions; a medição fica para a primeira execução de 2027.

## Consequências

- 2026 não muda: com `from_season: 2027`, o snapshot de 2026 é idêntico ao sem a variância (teste).
- O intervalo de 90% publicado em 2027 deve ficar mais largo (no teste, cerca de +2,5 pontos na largura média).
- A seção "Como calculamos" precisa explicar a incerteza por clube antes da primeira publicação de 2027 (Agentes 05 e
  08).
