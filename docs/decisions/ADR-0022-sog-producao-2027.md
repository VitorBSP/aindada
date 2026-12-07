# ADR-0022 — SOG da ESPN (H005b) no modelo de gols da Série A a partir de 2027

- Status: **aceito pelo dono do produto** (2026-12-07, chat: "Decisão do dono aprovada após auditoria do H005b (já na
  `main`): implementar o `SOG` por atleta (`h_for = 3`, `h_against = 8`) em `src/`", com "um único motor (site
  público + priors MitaAI)").
- Responsáveis: Agente 00 (decisão e registro), 01 (leitura das finalizações), 02 (variáveis e modelo), 04
  (`export-match-priors`), 06 (validação e auditoria prospectiva).
- Card: [VitorBSP/cerebro-operacao#93](https://github.com/VitorBSP/cerebro-operacao/issues/93).
- Evidência: `notebooks/hipoteses/H005b_sog_para_cartola.ipynb`, `docs/methodology/validation.md` (H005b) e o desenho
  em `docs/methodology/h005b-integracao-proposta.md`.
- Relacionados: ADR-0008 (fontes e licenças), ADR-0018 (registro prospectivo), ADR-0020 (ponte MitaAI), ADR-0021
  (variância por clube, mesmo padrão de flag).

## Contexto

O H005b acrescentou ao modelo de gols o log da média com decaimento das finalizações no alvo (`SOG`, soma por atleta do
`summary` da ESPN), feitas (meia-vida 3 jogos) e sofridas (meia-vida 8). No teste 2019–2025: 1X2 1,02093 → 1,01855
(IC 95% da diferença −0,0041 a −0,0007), placar 2,73443 → 2,73205, clean sheet do mandante 0,64797 → 0,64750 e do
visitante 0,52711 → 0,52591 (log loss). O teste já tinha sido visto no H005, então a confirmação limpa é prospectiva.

O catálogo de fontes (`docs/data-sources/catalog.md`, decisão de 2026-12-07) exige ADR próprio antes de uma variável
derivada da ESPN entrar em modelo publicado. Este é esse ADR.

## Decisão

1. **Um único motor** para o site público e para os priors do MitaAI: o modelo de gols da Série A usa o conjunto
   `elo_attack_defense_sog` a partir da temporada 2027.
2. **Flag explícita** em `data/gold/model_config.json`:
   `"shot_features": {"source": "espn_sog", "h_for": 3, "h_against": 8, "from_season": 2027}`. Sem a chave, ou em
   temporada anterior a `from_season`, a produção de 2026 se repete bit a bit (testes de igualdade do snapshot e dos
   priors).
3. **Estado entre temporadas**: não há reinício. O primeiro jogo de 2027 carrega o SOG de 2026 e anteriores, com o mesmo
   decaimento. Clube sem histórico (recém-chegado sem jogo lido) fica com a variável nula, imputada com a média do
   treino daquela temporada, guardada no modelo (`GoalsModel.imputation`). Leitura ausente nunca vira 0.
4. **Ponto no tempo**: mesma política dos ratings, em lote por data com o estado da véspera. Nos snapshots, o SOG é o
   da data de referência e fica fixo nos jogos simulados, como o Elo e o ataque/defesa. No `export-match-priors`, o SOG
   da rodada R usa só jogos da visão point-in-time da rodada (data anterior ao primeiro jogo dela e rodada < R).
5. **Rótulos**: o `MODEL_VERSION` global continua `cmp-elo-ad-0.3.0`. Os snapshots e a revisão por rodada das
   temporadas com SOG saem com `cmp-elo-ad-0.3.0+kalman-h003b+sog-h005b` (o sufixo do ADR-0021 vem antes). O
   `export-match-priors` não usa a variância por clube, então as linhas saem com `cmp-elo-ad-0.3.0+sog-h005b`.
6. **Contrato da ponte**: schema 1.3 sem nenhuma coluna nova ou removida. Mudam só o valor de `model_version` nas
   temporadas com SOG e o manifesto:
   - a fonte `espn_summary_athlete_shots` entra em `sources`, com `license_status = research_only_unverified`,
     `redistribution = false`, a nota da decisão de 2026-12-07, a data da última captura e os hashes dos arquivos;
   - meias-vidas, temporadas ativas e regra de imputação ficam em `frozen_parameters_provenance.shot_features`;
   - `model.model_version_by_season` registra o rótulo de cada temporada.
   Nenhum dado da ESPN, bruto ou por jogo, sai no pacote: as colunas continuam as do schema.
7. **Sem leituras, sem SOG**: se a flag vale mas não há leitura da ESPN disponível (por exemplo, o runner do Actions
   sem `data/raw/espn_shots/`), o motor usa o modelo base, sem o sufixo, e o snapshot leva o aviso "finalizações no
   alvo (ESPN) indisponíveis". O rótulo diz sempre qual modelo calculou o número.
8. **Alcance**: só a Série A. Série B, ligas europeias, Champions e LoL não recebem as leituras e não mudam.
9. **Confirmação prospectiva em 2027**: pelo registro do ADR-0018, compara-se o log loss 1X2, o de placar e o de clean
   sheet publicados em 2027 com os do modelo sem SOG, recalculados com os mesmos cortes. Se, ao fim de 2027, o modelo
   com SOG for pior nas três métricas, a chave `shot_features` sai do `model_config.json` na virada para 2028.

## Implementação

- `config.ShotFeatures(source, h_for, h_against, from_season)`; `ModelConfig.shot_features` lido da chave
  `shot_features` (ausente = desligado). O backtest (`validation/report.py`) preserva a chave ao reescrever o arquivo.
- `data_pipeline/team_shots.py`: lê `events_{ano}.csv` e `team_shots_{ano}.csv` de `data/raw/espn_shots/`, completa
  `club_id` pelos aliases da ESPN e casa com o gold (mesmo mandante e visitante, data mais próxima até 30 dias;
  ambíguo fica de fora).
- `ratings/shots.py`: estado de SOG por clube (`ShotState`) e `build_shot_state_as_of`.
- `prediction/goals_model.py`: conjunto `elo_attack_defense_sog`, escala 1 e imputação pela média do treino.
- `pipeline.py`, `simulation/engine.py`, `prediction/schedule.py`: SOG nas regressões, nos jogos simulados, na tabela
  de dificuldade (o clube médio usa a média dos logs conhecidos) e nas previsões por jogo do snapshot.
- `exports/match_priors.py` e `exports/bridge_package.py`: rótulo por temporada, fonte e proveniência no manifesto.

## Verificação feita nesta entrega

- O código de produção reproduz o H005b nos dados reais: 1X2 2019–2025 de 1,02093 (base) para 1,01855 (com SOG), igual
  ao notebook nas cinco casas.
- Igualdade bit a bit com a flag antes de `from_season`, nos snapshots e nos priors (testes sintéticos), e nos priors
  reais de 2025–2026 contra a `main` (`a175906`, 760 linhas, com `PYTHONHASHSEED=0`: sem semente de hash fixa, a
  própria `main` varia até ~3e-12 entre execuções, achado anterior a este ADR).
- Testes de vazamento: leituras da própria data ou posteriores à referência não mudam as variáveis, e leituras da
  rodada R em diante não mudam os priors até a rodada R.

## Consequências

- 2026 não muda; 2027 nasce com o rótulo novo.
- **A publicação depende de as leituras chegarem ao ambiente que gera os snapshots.** Hoje o bruto fica fora do Git e
  o Actions não coleta a ESPN, então o site cairia no modelo base (com aviso) até a operação (Agente 07) coletar o
  `summary` dos jogos encerrados antes de cada rodada.
- O status `pre_close` do `export-match-priors` exige o SOG capturado antes do corte. Com a ESPN na lista de fontes,
  cortes com captura posterior ficam `unverified_capture_after_cutoff` na avaliação de elegibilidade.
- Os termos de uso da ESPN continuam `[não lido]`; o risco foi assumido pelo dono na decisão de 2026-12-07.
- A seção "Como calculamos" precisa citar as finalizações no alvo e o crédito "Dados: ESPN" antes da primeira
  publicação de 2027 (Agentes 05 e 08).
