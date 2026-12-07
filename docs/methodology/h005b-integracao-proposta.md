# Proposta de integração do H005b (SOG da ESPN no modelo de gols) — à espera da revisão do dono

Agente 00 com 02, 01, 04 e 06, 2026-12-07. Origem: H005b `APROVADA` (`notebooks/hipoteses/INDEX.md`,
`docs/methodology/validation.md`), card [cerebro-operacao#93](https://github.com/VitorBSP/cerebro-operacao/issues/93).
**Atualização (2026-12-07):** o dono aprovou a integração em motor único (site e priors), a partir de 2027. A decisão
e a implementação estão em `docs/decisions/ADR-0022-sog-producao-2027.md`. O texto abaixo é a proposta original.

## O que entraria

Duas variáveis por lado no modelo de gols de produção, como no H005b: log da média com decaimento de finalizações no
alvo (`SOG`, soma por atleta do `summary` da ESPN) **feitas** (meia-vida 3 jogos) e **sofridas** (meia-vida 8 jogos),
só com jogos de datas anteriores à data de referência. Gols do mandante ~ Elo + ataque/defesa + log(SOG feito pelo
mandante) + log(SOG sofrido pelo visitante); simétrico para o visitante. Dixon-Coles e dispersão como hoje.

## Desenho por camada

| Camada (agente) | Mudança proposta | Arquivo |
|---|---|---|
| Dados (01) | Tabela silver `team_shots` (uma linha por jogo e lado, `match_id`, SOG e SHOT por soma de atletas, `event_id`, `captured_at`, SHA-256 do bruto), a partir do coletor que já existe. Manifesto com a licença do catálogo (decisão de 2026-12-07: pesquisa e cálculo interno, sem redistribuição). Ausente = nulo; zero só quando a fonte registra 0 | `src/brasileirao/data_pipeline/espn_shots.py` (já existe), novo `data_pipeline/team_shots.py` |
| Features (02) | Estado de `SOG` por clube com o mesmo lote por data e estado da véspera dos ratings (`RatingEngine`); colunas `log_sog_for_*`/`log_sog_against_*`; conjunto `elo_attack_defense_sog` em `FEATURE_SETS`; sem histórico, nulo imputado com a média do treino da temporada | novo `ratings/shots.py`, `prediction/goals_model.py` |
| Configuração (00) | **Flag explícita**: chave `shot_features` no `model_config.json` (`{"source": "espn_sog", "h_for": 3, "h_against": 8}`); ausente = desligada, comportamento idêntico ao atual (teste de igualdade bit a bit, como no ADR-0021) | `config.py`, `pipeline.py` |
| Simulação (02) | Com ratings fixos (produção), as variáveis de SOG ficam fixas na data de referência para os jogos simulados, como o Elo e o ataque/defesa. Nada muda no simulador | — |
| `export-match-priors` (04) | **Schema 1.3 sem mudança de colunas**: `home_expected_goals`, `away_expected_goals`, `*_clean_sheet_probability` e 1X2 já saem da matriz de placares do modelo. Mudam o valor de `model_version` (sufixo `+sog-h005b` quando a flag estiver ligada), o manifesto (ESPN em `sources`, com a licença e a nota "sem redistribuição"; meias-vidas em `frozen_parameters_provenance`) e a regra de disponibilidade (`pre_close` exige que o SOG dos jogos da rodada anterior tenha sido capturado antes do corte) | `exports/match_priors.py` |
| Validação (06) | Backtest de produção com a flag (seção própria em `backtest_report.json`); teste de que a flag desligada reproduz o snapshot e os priors atuais; teste de vazamento (features com o gold truncado); auditoria prospectiva em 2027 pelo registro do ADR-0017 | `validation/`, `tests/` |
| Operação (07) | Coleta do `summary` dos jogos encerrados antes de cada rodada (no máximo ~10 jogos por rodada, 1,2 s entre requisições). Se a ESPN recusar o runner do Actions, o modelo cai na imputação (perde o ganho, sem quebrar) e o manifesto registra a falha | `.github/workflows/` |

## Ordem sugerida

1. Decisões do dono (abaixo).
2. Dados (01) e features (02) atrás da flag, com testes de igualdade com a flag desligada.
3. Backtest de produção e revisão do 06.
4. `export-match-priors` com a flag e o manifesto novo; entrega à ponte só depois do aceite do MitaAI (#61/#62).
5. Ligar a flag no `model_config.json` na virada para 2027, com registro em `validation.md`.

## Decisões pendentes do dono

1. **Uso das finalizações da ESPN em probabilidades publicadas.** A decisão de 2026-12-07 cobre "pesquisa e cálculo
   interno do modelo". Os priors para o MitaAI são projeto do próprio dono; o site público mostra probabilidades que
   dependeriam dessas variáveis. Recomendo decidir explicitamente se o site também pode usar o modelo com SOG.
   Consequência do "não": a flag fica ligada só no `export-match-priors` e o site continua com o modelo atual (dois
   modelos em produção).
2. **Momento de ligar.** Recomendo ligar só na virada para 2027, junto com o ADR-0021. Consequência de ligar antes: os
   priors e a história de 2026 seriam recalculados com outro modelo.
3. **Mando de campo.** O clean sheet em casa continua 1,9 p.p. acima do observado em 2019–2025. Recomendo uma hipótese
   própria (mando de campo que muda com o tempo) antes de qualquer ajuste manual. Consequência de não tratar: o SG do
   mandante segue levemente otimista para o Cartola.

## Premissas e limites

- O ganho medido (1X2 −0,0024, placar −0,0024, SG −0,0005 a −0,0012 em log loss) é de um teste já visto no H005; a
  confirmação limpa é prospectiva.
- A coerência das finalizações da ESPN antes de 2022 não foi conferida.
- O impacto na pontuação do Cartola não foi medido.
