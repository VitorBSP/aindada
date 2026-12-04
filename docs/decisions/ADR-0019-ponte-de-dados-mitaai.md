# ADR-0019 — Ponte de dados com o MitaAI (Parquet + manifesto versionado)

- Status: **proposto** (2026-12-04). O desenho geral (base comum, Parquet + manifesto, DuckDB, divisão de
  papéis, piloto da R38/2026) foi trazido pelo dono no chat; o detalhamento abaixo é do Agente 00 e espera o
  aceite do dono nos itens da seção "Decisões pendentes". **Nada implementado.**
- Responsáveis: 00 (decisão e contrato), 01 (pacotes de partidas e evidência de disponibilidade), 02 (previsões
  e insumos do ajuste), 04 (formato e gravação, junto com o ADR-0017), 06 (auditoria do piloto e do gate
  estrito).
- Relacionados: ADR-0004 (snapshots imutáveis), ADR-0008 (fontes licenciadas), ADR-0010 (Série B), ADR-0017
  (registro prospectivo), `docs/architecture/match-priors-export.md`, contrato em
  `docs/data-sources/ponte-mitaai.md`, levantamento em `docs/data-sources/levantamento-fase-0.md`.

## Contexto

O dono mantém dois projetos de futebol brasileiro: o AInda dá? (partidas, ratings e probabilidades por clube) e
o MitaAI (Cartola, dados por atleta, extração de súmulas). Os dois coletam partes das mesmas coisas (calendário,
placares, IDs de clubes e partidas) e cada um tem algo que falta ao outro:

- o MitaAI precisa de contexto de confronto (gols esperados, probabilidade de sair sem sofrer gol) para testar
  SG, projeção do técnico e blocos defensivos;
- o AInda dá? precisa alinhar as previsões ao calendário do Cartola (rodadas com jogos antecipados, adiados ou
  excluídos) e, depois, testar se desfalques, rotação e descanso acrescentam sinal ao modelo de gols.

O AInda dá? já tem um exportador somente leitura de probabilidades pré-jogo em Parquet com manifesto
(`export-match-priors`), com regra point-in-time. Ele é o ponto de partida do lado do AInda dá?.

### O problema que a ponte precisa resolver

`declarado` (dono, chat de 2026-12-04, citando a auditoria da v1.2 do AInda dá? feita no MitaAI): na R38/2026,
370/370 placares dos ratings com evidência no limite auditado e 10/10 partidas cruzadas com o Cartola, mas **a
disponibilidade histórica dos 3.799 jogos declarados no treino de 2026 ficou sem comprovação** e o gate estrito
ficou em zero. **Bloqueio**: a auditoria (`docs/aindada_v12_auditoria_20261201.md`, no repositório do MitaAI na
máquina do dono) não está neste repositório e não foi lida (pergunta 3).

Inferido do código e do catálogo, sem recontar os dados (a base bruta não está neste ambiente): o modelo de
2026 treina com as 10 temporadas anteriores (`ModelTrainingConfig.training_seasons_window = 10`), 2016–2025, com
380 jogos cada e 379 em 2016 (exceção conhecida no catálogo), o que dá 3.799.

Inferido: o gate fica em zero por construção, não por defeito. A fonte histórica (Kaggle v18) foi baixada em 2026 e o
`retrieved_at` dela é o horário do download (catálogo, achado N7 do 06). Nada no projeto prova **quando** cada
placar ficou disponível. O export point-in-time garante que nenhum jogo posterior ao corte entra, mas assume
que todo jogo encerrado antes do corte já era conhecido no corte. Essa premissa é razoável para placar final
de Série A, mas é premissa, não evidência.

## Decisão

### 1. Cada projeto mantém modelo e base de produção

Nenhum banco é compartilhado e nenhuma API é construída. A troca acontece por **pacotes imutáveis**: arquivos
Parquet mais um `manifest.json`, lidos com DuckDB dos dois lados. Um pacote nunca é editado; correção é pacote
novo que aponta para o anterior (`supersedes`).

### 2. Quem lidera o quê

| Quem fornece | Primeira entrega | Uso do outro lado |
|---|---|---|
| AInda dá? → MitaAI | Calendário e reagendamentos, placares finais, mando, ratings (Elo, ataque e defesa), gols esperados dos dois lados e probabilidade de SG por clube. Cada previsão leva versão do modelo, corte e referência aos insumos do ajuste | Contexto de confronto para SG, gols esperados, projeção do técnico e blocos defensivos |
| MitaAI → AInda dá? | Mapeamento revisado de clubes e partidas CBF ↔ Cartola ↔ AInda dá?, horário de fechamento do mercado, validade das partidas no Cartola e resultados oficiais reconciliados | Alinhar previsões ao calendário do jogo, inclusive rodadas com jogos antecipados, adiados ou excluídos |
| MitaAI → AInda dá? (segunda entrega) | Titularidade, minutos, substituições e carga entre competições, só onde o vínculo for confiável, agregados por clube ou grupo de posição, com cobertura explícita | Testar no modelo sombra (ADR-0017) se desfalques, rotação e descanso acrescentam sinal |
| Ambos | Inventário de fontes, qualidade, permissões de redistribuição e divergências por partida | Uma divergência reconciliada e documentada serve aos dois |

Divisão definida pelo dono: o AInda dá? lidera partidas e projeções por clube; o MitaAI devolve o cruzamento com
o Cartola e os dados por atleta. Proposta de implementação: IDs canônicos de clube e partida são os do AInda dá?
(`data/reference/clubs.csv` e `match_key`, contrato); o MitaAI é dono do lado Cartola e CBF do mapeamento; o
AInda dá? não coleta o Cartola (pergunta 6 do levantamento).

### 3. Tempo: o que era conhecido em cada corte

Todo fato versionado guarda três instantes:

- `event_at`: quando aconteceu (início do jogo; fim do jogo para o placar);
- `available_at`: desde quando o valor estava **comprovadamente** disponível, com `availability_evidence`
  (`captured`, `archived`, `presumed` ou nulo) e `evidence_ref` (o que comprova);
- `captured_at`: quando o projeto que fornece gravou o valor.

Toda previsão guarda também `cutoff_at` (último instante de informação admitida), `generated_at` e
`first_published_at` (nulo se não houve publicação registrada), além de `fit_id`, que aponta para a lista de
partidas, com versão de cada linha, efetivamente usadas no ajuste.

### 4. Elegibilidade

- **Treino e ratings de um corte**: só entra a linha com `available_at ≤ cutoff_at`. O **gate estrito** conta só
  `captured` e `archived`. `presumed` (placar final de jogo encerrado, assumido disponível no fim do jogo) fica
  num nível separado, declarado, que é o que o modelo publicado usa hoje.
- **Rótulo de avaliação**: um placar descoberto depois do corte serve para avaliar a previsão daquele corte, mas
  não entra em treino nem em ratings históricos daquele corte.
- **Só pesquisa**: linha sem evidência, sem licença que permita o uso ou com vínculo não revisado.
- Cada linha do pacote diz em qual nível está e por quê (`eligibility`, `eligibility_reason`).
- **O modelo publicado não muda por causa desta ponte** durante a temporada (ADR-0017). O gate estrito é uma
  métrica de auditoria; trocar a regra de treino só entre temporadas, por ADR, com o 06.

### 5. Correções e ausências

Correção acrescenta versão (`row_version`, `supersedes_row_version`); nada é sobrescrito. Valor desconhecido é
nulo. Placar desconhecido nunca vira 0 x 0 (AGENTS.md).

### 6. Licença (proposta; perguntas 1, 4 e 5)

- Os pacotes não são públicos. Ficam num repositório privado do dono (decisão pendente 1) ou na máquina dele.
- Cada tabela carrega `source_name` e `allowed_use` por linha; o manifesto repete a licença de cada fonte.
- Linhas de fonte sem redistribuição (football-data.org) só circulam entre os dois projetos do mesmo dono e
  nunca são publicadas por nenhum deles.
- Dados do Cartola recebidos pelo AInda dá? servem só para alinhamento e validação; não são exibidos no site
  (API não oficial, sem termos conhecidos).
- Previsões do AInda dá? no MitaAI seguem a atribuição do AInda dá? e das fontes de partida.

### 7. Coleta da pré-temporada 2027

1. **AInda dá?**: calendário versionado (uma captura por dia, com `captured_at` e hash, das fontes já
   catalogadas; a CBF continua sem leitura automática, pendência 5 do ADR-0008, e o 01 confere divergências).
   Série B já existe (ADR-0010); falta o 02 e o 06 medirem como o histórico da B se transfere para a A nos
   promovidos, com a competição de origem sempre identificada.
2. **MitaAI**: aprovar os vínculos da Série A 2024–2026 e auditar uma amostra de titularidade, minutos e
   substituições contra as súmulas antes de ampliar volume. Copa do Brasil e Série B entram primeiro em testes
   de carga e de promovidos, com a origem explícita.
3. **Os dois, desde a rodada 1 de 2027**: pacote pré-fechamento de verdade. Antes do corte, congelar calendário,
   mercado, status dos atletas e previsões dos dois projetos; depois, anexar placares e scouts finais em outro
   pacote. Do lado do AInda dá?, a gravação é a mesma do registro prospectivo (ADR-0017), com um pacote da ponte
   gerado a partir dela. Odds de abertura e fechamento da ESPN entram no mesmo pacote, em pesquisa local, até os
   termos serem lidos (levantamento).

### 8. Piloto: R38/2026

Primeira entrega conjunta: um pacote com as dez partidas da R38/2026, os IDs cruzados, as previsões, a
evidência disponível e os resultados finais verificados.

**Aceite**: os dois projetos leem os mesmos arquivos com DuckDB, reconciliam os mesmos dez confrontos e cada
linha explica por que é elegível para treino, só avaliação ou só pesquisa. O 06 audita.

Limitação conhecida, a declarar no pacote: a previsão da R38 do lado do AInda dá? será **reconstruída**
(`history_mode: reconstructed`), porque o registro prospectivo ainda não existia; `first_published_at` fica nulo.

## Decisões pendentes do dono

1. Onde ficam os pacotes: repositório privado novo (sugestão do 00, sem custo), o mesmo repositório do registro
   prospectivo do ADR-0017, ou só na máquina do dono.
2. Aceite do nível `presumed` como nível declarado e separado do gate estrito (sem ele, todo o histórico anterior a
   2027 fica só em pesquisa e nenhum modelo treina).
3. Copiar para este repositório (em `docs/project/`) a auditoria da v1.2 feita no MitaAI, para que a evidência
   citada aqui possa ser lida e conferida. Sem isso, os números da seção "Contexto" continuam `declarado`.
4. Linhas do football-data.org (termo sem redistribuição, catálogo) podem circular entre os dois projetos do dono?
   Recomendação: sim, só entre eles e nunca publicadas. Consequência do não: os placares de 2026 saem do pacote e o
   MitaAI usa a reconciliação própria.
5. Dados do Cartola recebidos pelo AInda dá? ficam fora do site? Recomendação: sim, só alinhamento e validação,
   porque os termos da API são `[não lido]`. Consequência do não: exige ler os termos antes de exibir.

## Consequências

- O AInda dá? ganha o calendário do Cartola e, depois, sinais de elenco sem coletar dado por atleta.
- O MitaAI ganha contexto de confronto sem treinar outro modelo de partida.
- Custo: adaptar o `export-match-priors` (instantes, evidência, `fit_id`, elegibilidade) e um leitor DuckDB dos
  pacotes do MitaAI. Nenhum serviço novo.
- Risco: o mapeamento errado gera junção "plausível" e errada sem erro visível. Por isso só vínculo com
  `review_status = approved` entra em qualquer uso fora de pesquisa, e o piloto confere os dez jogos à mão.

## Implementação (depois do aceite, em ordem)

1. 00: aceite das pendências; contrato fechado em `docs/data-sources/ponte-mitaai.md`.
2. 01 e 02: estender o `export-match-priors` com as colunas do contrato e gerar `fit_inputs`.
3. 04: layout de pastas, manifesto e teste de que nada é sobrescrito (mesmo formato do ADR-0017).
4. MitaAI: pacote de mapeamento, mercado, validade e resultados da R38/2026.
5. 06: auditoria do piloto e registro do resultado em `validation.md`.
