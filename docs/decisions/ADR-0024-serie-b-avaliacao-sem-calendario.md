# ADR-0024 — Avaliação prospectiva da Série B sem calendário

- Status: **proposto pelo Agente 00** em 2026-12-25, a pedido do dono ("Escrever ADR"). Aguarda a revisão do Agente 06
  e o aceite do dono.
- Responsáveis: Agente 00 (decisão), 02 (gravador), 04 e 07 (passo de gravação na publicação), 06 (auditoria).
- Relacionados: ADR-0010 (Série B), ADR-0018 (registro prospectivo e modelo congelado), ADR-0023 (régua, R6 e R7).
  Altera a seção "Critério de avaliação prospectiva da Série B 2027" do `validation.md` (PR #94).

## Contexto

O critério da Série B 2027 (PR #94) usa a unidade da Série A: uma gravação oficial por rodada, e cada jogo avaliado
pela gravação da sua rodada. O gravador do PR #101 (`record_serie_b_round`) segue esse desenho e recebe o calendário
da rodada (primeiro dia e primeiro pontapé) de quem o chama.

Esse calendário não existe:

- o silver da Série B não traz rodada nem horário, porque as datas são imputadas pela matriz da Wikipédia (ADR-0010,
  Decisão 1);
- a página da Wikipédia em português da Série B 2026 não tem rodada, data nem horário em nenhum dos 380 jogos da fase de
  pontos. Só as 4 caixas dos playoffs trazem data e hora (PR #105, run `51697097379`, oldid `73706949`);
- o TheSportsDB tem o calendário, mas só no plano pago, e 3 de 15 horários vieram incoerentes (PR #102). O dono
  descartou a assinatura;
- a CBF é recusada pela rede, a ESPN `bra.2` devolve 400 e o football-data.org devolve 403 para `BSB` no plano
  grátis (AGENTS.md e catálogo).

Sem calendário, a gravação por rodada não roda, e pelo próprio critério a temporada fica inconclusiva.

## Decisão

### 1. Unidade: a publicação, não a rodada

A Série B é gravada **a cada publicação** do `forecast.json` da Série B, com `kind = "official"` e o modelo publicado
(`serie-b-0.2.0+cmp-elo-ad-0.3.0`), sem sombra. A gravação guarda o `forecast.json` inteiro. A lista `remaining` é a
dos jogos sem placar naquele momento, com as probabilidades de cada um.

### 2. Elegibilidade por jogo

Um jogo é avaliado pela **última gravação em que ele ainda aparece em `remaining`**. A gravação seguinte, a primeira
em que o jogo tem placar, só serve para confirmar que o resultado apareceu depois.

- Não há vazamento do resultado do próprio jogo: quando a gravação foi feita, o jogo ainda estava sem placar na fonte.
  O modelo nunca viu esse resultado.
- Jogo que nunca aparece em `remaining` numa gravação (resultado lançado antes da primeira gravação da temporada) fica
  fora, sem imputação.
- Jogo sem placar `finished` no fim da temporada fica fora, como hoje.

### 3. Defasagem da fonte

A matriz da Wikipédia pode demorar a receber um placar. Nesse caso, a gravação que avalia o jogo pode ter sido feita
depois de o jogo acontecer e incluir resultados de jogos posteriores de outros clubes, ou do mesmo. O resultado do
próprio jogo continua fora, mas a forma recente pode entrar. O risco fica registrado, não escondido:

- cada gravação guarda `generated_at`, `observed_matches` e o oldid da revisão da página lida;
- o relatório da temporada publica, por jogo, quantas gravações ele atravessou em `remaining` e o intervalo entre a
  gravação que o avalia e a primeira com placar;
- sem data de jogo, a defasagem não pode ser detectada jogo a jogo. Por isso há uma **análise de sensibilidade**
  fixada agora: cada jogo também é avaliado pela última gravação feita pelo menos 24 h antes da que o avalia e em que
  ele ainda estava em `remaining`. Se o sinal da diferença de log loss 1X2 entre o publicado e a taxa base mudar entre
  as duas avaliações, a avaliação da temporada é **inconclusiva**. Jogo sem gravação 24 h antes fica fora só da
  sensibilidade.

### 4. Métricas de temporada sem rodada

Os marcos de fase deixam de ser rodadas e passam a ser jogos observados, com 10 jogos por rodada nominal:

- fase 1: primeira gravação com `observed_matches` ≥ 120;
- fase 2: primeira com `observed_matches` ≥ 250;
- fase 3: primeira com `observed_matches` ≥ 370.

A cobertura da faixa de 90% dos pontos finais e o log loss da posição final são medidos nessas três gravações.

### 5. Intervalo de confiança

O bootstrap em blocos de rodada vira bootstrap em **blocos de semana ISO** da gravação que avalia o jogo: 10.000
reamostragens, semente 2027.

### 6. O que não muda

Continuam como no critério do PR #94:

- o modelo congelado e a ausência de sombra;
- a taxa base fixa de 2021 a 2026, calculada pelo 06 antes da primeira gravação;
- as métricas de partidas: log loss 1X2, RPS e as descritivas;
- o uso do resultado no R4 e no R5;
- o limite de 10% para inconclusiva, agora contado em jogos sem gravação elegível em vez de rodadas.

## Consequências

- **Gravador (02):** `record_serie_b_round` precisa de uma versão por publicação, sem `RoundSchedule`, que recuse
  quando a gravação mais recente da temporada já tiver o mesmo `data_version`. O que ele recusa hoje continua valendo:
  dados do futuro e gravação repetida.
- **Elegibilidade (04):** uma função própria da Série B, ao lado de `eligible_by_round`, com testes de jogo nunca em
  `remaining`, jogo atravessando várias gravações e a gravação da sensibilidade (24 h antes).
- **Gravação na publicação (07):** depende da mesma pendência 3 do ADR-0018 que a Série A: repositório privado,
  token e passo no `publish-site.yml`. Este ADR não a resolve.
- **Régua:** o R6 da Série B fica vermelho até a primeira gravação real. O R7 da Série B continua verde, com o
  critério alterado por este ADR antes de qualquer previsão de 2027.
- **Série A:** sem mudança. Ela continua por rodada, com o calendário do football-data.org.

## Alternativas descartadas

- **Assinar o TheSportsDB:** descartada pelo dono. Além disso, os horários vieram incoerentes.
- **Imputar o calendário de 2027 pela ordem da matriz:** ADR-0010, Decisão 1. A ordem imputada serve para simular,
  não para provar que a gravação é anterior ao jogo.
- **Avaliar só no fim da temporada, com o último snapshot antes de cada resultado tirado do histórico de revisões da
  Wikipédia:** o histórico tem a data de cada placar, mas o modelo não foi gravado naquelas datas. Seria uma
  reconstrução, não um registro prospectivo.

## Decisões pendentes do dono

1. Aceitar a unidade por publicação. Recomendação: aceitar. Consequência: a Série B 2027 pode ser avaliada sem
   custo; o preço é o risco de defasagem, coberto pela
   sensibilidade de 24 h.
2. Encomendar o gravador por publicação (02) e a elegibilidade (04) depois da revisão do 06. Recomendação: sim, antes
   da primeira rodada de 2027.
