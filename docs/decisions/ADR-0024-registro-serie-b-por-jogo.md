# ADR-0024 — Registro prospectivo da Série B sem calendário: gravação por publicação, avaliação por jogo

- Status: **proposto**. A direção foi escolhida pelo dono do produto em 2026-12-25, no chat desta sessão: "Construir
  sem calendário". O texto aguarda a revisão do Agente 00 e a do Agente 06, que audita o critério.
- Responsáveis: Agente 00 (decisão), 02 (gravador), 06 (critério e auditoria), 04 e 07 (ligação ao publish, ADR-0018,
  pendência 3).
- Relacionados:
  - [ADR-0010](ADR-0010-serie-b.md): Série B, com datas imputadas;
  - [ADR-0018](ADR-0018-registro-prospectivo-e-modelo-sombra.md): registro prospectivo;
  - [ADR-0023](ADR-0023-regua-comum-entre-competicoes.md): R6 e R7 da Série B.

## Contexto

O R6 pede uma gravação oficial por rodada, e a elegibilidade (`exports/round_eligibility.py`) precisa, para cada
rodada, do primeiro dia e do primeiro pontapé. A Série B não tem esse calendário de fonte utilizável:

- o silver não traz rodada nem horário; as datas de 2026 são imputadas (ADR-0010, Decisão 1);
- não há fonte gratuita que sirva (`docs/data-sources/catalog.md`, seção "Calendário da Série B 2027", PR #102):
  - a CBF proíbe copiar os dados;
  - a ESPN devolve 400 para `bra.2`;
  - o openfootball não publicou a Série B 2026;
  - a Wikipédia (pt) de 2026 só tem data e horário nos 4 jogos dos playoffs (sondagem do PR #105, oldid 73706949);
  - a TheSportsDB exige plano pago, e o dono decidiu não assinar nada (2026-12-23).

## Decisão (proposta)

1. **Gravação por publicação.**
   - A Série B grava o snapshot publicado sempre que os dados mudam, sem depender de calendário.
   - No manifesto da Série B, o campo `round` guarda o **estado dos dados**: o número de jogos encerrados da temporada
     mais 1, de 1 a 381. Não é a rodada do campeonato.
   - Uma segunda gravação com o mesmo estado é recusada (`ArchiveExistsError`): os dados não mudaram, então a previsão
     seria a mesma. Correção continua sendo gravação nova com `supersedes`.
   - Sem jogo restante não há o que prever, e a gravação é recusada.
2. **Avaliação por jogo.** Cada jogo é avaliado com a **última gravação em que ele ainda aparece sem placar** (em
   `remaining`). A última é a de maior `reference_date` e, no empate, a de maior `generated_at`.
   - **Garantia verificável:** o resultado do jogo não entra no modelo que o previu, porque o jogo estava entre os
     restantes nos dados daquela gravação.
   - **Limitação aceita:** sem horário do pontapé, não há como provar que a gravação veio antes do início do jogo. Uma
     gravação feita com o jogo em andamento não vê o placar: o jogo está em `remaining`, logo o modelo o tratou como
     não jogado, e a Série B não tem modo ao vivo (ADR-0023, R9 vermelho). Por isso a previsão continua sem informação
     do resultado. O que se perde é a
     garantia de horário da regra 3 da elegibilidade.
3. **Critério de 2027 (R7).** O critério registrado no `validation.md` (PR #94) troca "uma gravação por rodada" por
   esta regra por jogo. O resto não muda: métricas, referência fixa e uso do resultado. O teste de cobertura deixa de
   contar rodadas e passa a contar jogos: se mais de 10% dos jogos encerrados não tiverem gravação que os preveja, a
   avaliação é **inconclusiva**. As métricas de temporada usam a gravação de estado 1, feita antes de qualquer jogo
   encerrado.
4. **Série A sem mudança.** A Série A mantém a gravação por rodada com calendário. O `record_serie_b_round` continua
   disponível para quando a Série B tiver calendário de fonte.

## Consequências

- O R6 da Série B deixa de depender de fonte de calendário. Ainda falta ligar a gravação ao publish, no repositório
  privado (ADR-0018, pendência 3).
- O registro da Série B cresce com o número de publicações que mudam os dados: no máximo 381 por temporada.
- Os resultados da Série B não são comparáveis um a um com os da Série A, que usam a regra de horário. A régua do
  ADR-0023 diz qual regra cada competição usa.
