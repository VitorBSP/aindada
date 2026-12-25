# ADR-0024 — Avaliação prospectiva da Série B sem calendário

- Status: **proposto pelo Agente 00** em 2026-12-25, a pedido do dono ("Escrever ADR"). Agente 06: quatro
  leituras; a última (detector reescrito) deu LIBERADO COM RESSALVAS, com as ressalvas R1–R3 incorporadas sem nova
  releitura. Aguarda o aceite do dono.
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

A Série B é gravada **a cada publicação** do `forecast.json` da Série B, só depois de o `gate` do workflow passar
(`publish-site.yml:183`), para gravar o que foi de fato publicado. O modelo é o publicado
(`serie-b-0.2.0+cmp-elo-ad-0.3.0`), sem sombra. A gravação guarda o `forecast.json` inteiro: a lista `remaining`
(jogos sem placar naquele momento, com as probabilidades), `played` por clube, `observed_matches`, `reference_date` e
as fontes com o oldid da página.

- **Tipo:** `kind = "official"`, como exceção ao ADR-0018 (seção 7).
- **Campo `round` do manifesto:** é a sequência da publicação na temporada (1, 2, 3...). O `ArchiveManifest` exige
  `round ≥ 1` (`prospective_archive.py:120` e `:147`), e o caminho `round-{NN}` passa a significar publicação NN na Série
  B. O 04 registra isso em `docs/architecture/prospective-registry.md`.
- **Duplicidade:** não grava se a gravação mais recente da temporada tiver o mesmo `data_version`. Uma recusa por
  duplicidade não falha o job. Uma edição da página que só muda o oldid gera uma gravação nova com o mesmo conteúdo,
  o que é aceitável: aumenta o volume, mas não vaza.

### 2. Elegibilidade por jogo

Um jogo é avaliado pela **última gravação em que ele ainda aparece em `remaining`, anterior à primeira gravação em que
ele tem placar**.

- O resultado do próprio jogo não vaza: quando a gravação foi feita, o jogo estava sem placar na fonte.
- Jogo que nunca aparece em `remaining` (resultado lançado antes da primeira gravação da temporada) fica fora, sem
  imputação.
- Jogo que volta a ficar sem placar depois de ter tido um (reversão ou vandalismo na página) é avaliado pela regra
  acima, e o caso é listado no relatório.
- Jogo sem placar `finished` no fim da temporada fica fora, como hoje. Um W.O. registrado como placar na matriz entra
  como `finished` normal. Um W.O. marcado só em nota, sem placar, fica fora.
- Jogo adiado continua `scheduled` e atravessa várias gravações. Isso é legítimo: o modelo é avaliado com o que sabia
  antes de o jogo acontecer.

### 3. Garantia temporal e defasagem da fonte

A garantia da Série B é **mais fraca** que a da Série A, e este ADR declara isso. Na Série A, a gravação oficial é
anterior ao primeiro pontapé da rodada (ADR-0018). Na Série B, ela é só **anterior à entrada do placar na fonte**. Se
a Wikipédia atrasa um placar, a gravação que avalia o jogo pode ser posterior ao pontapé. Há dois canais de vazamento
nesse caso (parecer do 06):

- se o mandante ou o visitante já jogou de novo e o placar entrou, os ratings desses clubes já incorporam um jogo
  posterior;
- os parâmetros globais da liga (`base` e `home_effect`) se movem com todo jogo lançado (`ratings/history.py:142-143`).

**Proteções pré-registradas, com o mesmo limiar T = 96 h.** O valor de T vem da duração típica de uma rodada da Série B,
de sexta a terça. Essa duração é inferida, não medida; o dono ou o Agente 00 pode ajustar T antes da primeira
gravação. A cobertura das duas proteções juntas depende de duas premissas, também inferidas e não medidas:
dois jogos do mesmo clube ficam a pelo menos ~72 h um do outro, e a maior parte da rodada entra na fonte em até ~72 h
depois do pontapé.

1. **Gravação recuada (sensibilidade principal).** Cada jogo também é avaliado pela última gravação feita pelo menos T
   antes da que o avalia, entre as gravações em que ele ainda estava em `remaining`. Se a gravação que avalia o jogo
   saiu menos de T depois do pontapé, a recuada é anterior ao pontapé, o que fecha os dois canais de vazamento. A
   recuada sabe menos, então o viés vai contra o modelo: a proteção é conservadora. Jogo sem gravação recuada fica fora
   só desta sensibilidade.
2. **Detector de persistência (atrasos de T ou mais).** O jogo X é marcado `possivelmente_atrasado` quando o mandante ou
   o visitante tem `played` abaixo da moda de `played` da liga na gravação que o avalia e em todas as gravações do
   intervalo [t_E − T, t_E], onde t_E é o `generated_at` da gravação que o avalia. A janela só conta se houver uma
   gravação feita T ou mais antes de t_E com a mesma condição. Sem essa gravação, o jogo é marcado e listado à parte. Com empate na moda, vale o maior valor, o que marca mais jogos. Uma rodada parcial não
   dispara o detector, porque dura menos que T. Um jogo adiado dispara, e isso é conservador. A sensibilidade exclui os
   jogos marcados.

**Regra de inconclusiva:**

- a temporada é **inconclusiva** se o sinal da diferença de log loss 1X2 entre o publicado e a taxa base mudar em
  qualquer uma das duas sensibilidades;
- também é inconclusiva se mais de 15% dos jogos avaliados forem marcados pelo detector, porque aí a garantia temporal
  fica fraca demais para sustentar o R4.

**Pontos cegos declarados:**

- atraso simultâneo de mais da metade da liga: a moda acompanha os clubes atrasados, e o detector não marca;
- canal dos parâmetros globais com atraso entre T e T + ~72 h: a gravação recuada pode já ser posterior ao pontapé, e
  o detector ainda não marca.

O relatório publica a contagem de jogos marcados, a de jogos sem gravação recuada e, por jogo, quantas gravações ele
atravessou em `remaining`.

### 4. Métricas de temporada sem rodada

As fases são **intervalos** de `observed_matches`, com 10 jogos por rodada nominal, para coincidir com as rodadas 1–12,
13–25 e 26–37 do critério do PR #94:

- fase 1: `observed_matches` em [0, 120);
- fase 2: em [120, 250);
- fase 3: em [250, 370).

Dentro de cada fase, para cada faixa de 10 jogos observados, entra a última gravação da faixa. Isso imita uma gravação
por rodada. Uma faixa sem nenhuma gravação, por falha de ingestão ou de publicação, fica fora da média da fase e é
listada no relatório. A cobertura da faixa de 90% dos pontos finais e o log loss da posição final da fase são as médias dessas
gravações.

Com uma temporada e 20 clubes por gravação, o R5 da Série B é **indicativo**. Com calibração perfeita, a chance de um
ponto isolado cair abaixo de 0,87 é cerca de 0,32 (binomial com n = 20 e p = 0,90, cálculo do 06; os clubes não são
independentes). Por isso o R5 usa a média da fase, não um ponto.

### 5. Intervalo de confiança

O bootstrap em blocos de rodada vira bootstrap em **blocos de semana ISO**, no horário de Brasília, da gravação que
avalia o jogo: 10.000 reamostragens, semente 2027. A publicação roda 3 vezes ao dia (`publish-site.yml:24-26`), o que dá
cerca de 30 blocos na temporada.

### 6. O que não muda

Continuam como no critério do PR #94:

- o modelo congelado e a ausência de sombra;
- a taxa base fixa de 2021 a 2026, calculada pelo 06 antes da primeira gravação;
- as métricas de partidas: log loss 1X2, RPS e as descritivas;
- o uso do resultado no R4 e no R5;
- o limite de 10% para inconclusiva, agora contado em jogos sem gravação elegível em vez de rodadas.

### 7. Exceção ao ADR-0018, só para a Série B

O ADR-0018 define "oficial" como uma gravação por rodada, imediatamente antes do primeiro jogo, e marca as gravações
diárias como `daily`. Na Série B, a partir de 2027, a gravação de cada publicação é `official`, e a data de
referência de cada jogo passa a ser o `generated_at` da gravação que o avalia, pela regra da seção 2. Essa é a "data
de referência" que a regra temporal do AGENTS.md exige. A Série A e as demais competições seguem o ADR-0018 sem
mudança.

## Consequências

- **Gravador (02):** uma versão de `record_serie_b_round` por publicação, sem `RoundSchedule`, com `round` = sequência
  da publicação, recusa por `data_version` repetido sem falhar o job e chamada só depois do `gate`. `_existing`
  (`prospective_run.py:126-132`) deduplica por rodada e não pode ser reaproveitado como está.
  "A gravação mais recente" e a sequência são decididas por `generated_at`, nunca pela ordem dos caminhos: com cerca de 3 publicações por dia,
  `round-100` fica antes de `round-11` na ordem textual de `entries()` (`prospective_archive.py:390`).
- **Elegibilidade (04):** uma função própria da Série B, ao lado de `eligible_by_round`, com testes de:
  - jogo que nunca aparece em `remaining`;
  - jogo atravessando várias gravações;
  - placar revertido;
  - a gravação recuada de T;
  - o detector de persistência, com rodada parcial (não marca) e jogo adiado (marca).
- **Gravação na publicação (07):** depende da mesma pendência 3 do ADR-0018 que a Série A: repositório privado,
  token e passo no `publish-site.yml`. Este ADR não a resolve.
- **Régua:**
  - o R6 da Série B fica vermelho até a primeira gravação real;
  - o R7 da Série B continua verde, com o critério alterado por este ADR antes de qualquer previsão de 2027;
  - o R4 da Série B **não é diretamente comparável** ao da Série A: a gravação que avalia cada jogo é a mais informada
    possível, e, quando a fonte atrasa, pode ser posterior ao pontapé. Isso favorece o modelo contra a taxa base fixa.
    A nota do R4 no ADR-0023 registra isso.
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
   custo; o preço é uma garantia temporal mais fraca que a da Série A, coberta pela gravação
   recuada e pelo detector de persistência, com regra de inconclusiva.
2. Encomendar o gravador por publicação (02) e a elegibilidade (04) depois da revisão do 06. Recomendação: sim, antes
   da primeira rodada de 2027.
