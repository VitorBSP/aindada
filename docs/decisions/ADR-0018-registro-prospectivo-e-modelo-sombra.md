# ADR-0018 — Registro prospectivo das previsões, modelo congelado na temporada e modelo sombra

- Status: **aceito pelo dono do produto** (2026-12-04, chat). Itens 1 e 2: "Sim" (repositório privado no GitHub,
  sem custo). Item 3 (congelamento): "O que você achar melhor mas me justifique"; a proposta abaixo é a do Agente
  00 e foi justificada no chat. **Nada implementado.** A implementação passa pela revisão do Agente 06 antes de
  ligar.
- Responsáveis: Agente 00 (decisão), 04 (formato e gravação), 07 (workflow e credencial), 02 (modelo sombra),
  06 (avaliação e auditoria).
- Relacionados: ADR-0004 (snapshots imutáveis), ADR-0006 (seleção do modelo), ADR-0008 Decisão 3 e adendo
  (`history_mode`), `docs/methodology/validation.md` (ressalva do 06 sobre a cobertura do intervalo de 90%).

## Contexto

Hoje nada do que o site publicou sobrevive à execução seguinte:

- o `publish-site.yml` reconstrói toda a história a cada execução (SQLite em `$RUNNER_TEMP`, apagado no fim);
- o artefato do Pages fica guardado 1 dia (`retention-days: 1`);
- um `MODEL_VERSION` novo recalcula a curva inteira (`history_mode: reconstructed`).

Consequência: não existe avaliação **prospectiva** de 2026 (o que dissemos em cada rodada contra o que
aconteceu). O backtest mede o modelo, mas não o produto publicado. A ressalva do 06 sobre a faixa de 90%
(cobertura de 83,1% no teste) só pode ser confirmada ou descartada com previsões registradas antes dos jogos.

## Decisão

### 1. Registro prospectivo (append-only)

- **Onde**: repositório **privado** no GitHub (sem custo), separado do público. É a Decisão 3 original do
  ADR-0008, agora com escopo menor: guarda só o que já foi publicado, nunca dados brutos das fontes.
- **O quê**, por competição e por gravação:
  - o JSON exportado exatamente como foi publicado (snapshot, partidas da rodada, `probability-history`);
  - manifesto: `competition`, `season`, `reference_date`, `generated_at` (ISO com fuso), `model_version`,
    `model_role` (`published` ou `shadow`), hashes SHA-256 dos dados de entrada e de cada arquivo gravado,
    semente, número de simulações, commit do código, ID da execução do Actions.
- **Quando**: uma gravação **oficial por rodada**, feita pela execução imediatamente anterior ao primeiro jogo
  da rodada (a regra exata de "anterior" fica com o 04 e o 07; o horário real da execução vai no manifesto).
  Gravações diárias são opcionais e ficam marcadas como `daily`.
- **Imutável**: cada gravação é um arquivo novo; nada é sobrescrito nem apagado. Correção vira gravação nova
  que aponta para a anterior (`supersedes`).
- **Licença**: só entra o que já é exibido publicamente (`public_display_derived`). O repositório é privado
  para não virar redistribuição em lote (ADR-0008, Decisão 3).
- **Credencial**: token de escrita restrito a esse repositório, guardado como secret do repositório público
  (detalhe com o 07). Se a gravação falhar, a publicação segue e o log registra a falha (o registro nunca
  bloqueia o site).
- **Tamanho**: ainda não medido. Estimativa a confirmar no primeiro ensaio: algumas centenas de KB por
  snapshot, dezenas de MB por ano no total, bem abaixo dos limites gratuitos.

### 2. Modelo publicado congelado durante a temporada

- O `MODEL_VERSION` publicado de cada competição **não muda durante a temporada** dela.
- Única exceção: **bug** (erro de código ou de dado, não "o modelo errou"). A correção grava as duas versões,
  com o motivo no manifesto e uma entrada em `validation.md`.
- "Temporada" por competição: ligas = a temporada; NBA = outubro a junho; estaduais = cada estadual;
  eliminatórias de seleções = ano-calendário, troca só entre datas FIFA e com aviso.
- A troca de versão acontece **entre temporadas**, por ADR, com base no backtest **e** no registro.

### 3. Modelo sombra (challenger)

- Ao lado do publicado roda um modelo sombra com as novidades em teste (cartão vermelho no ao vivo, sinais
  contextuais, odds etc.). Ele é **calculado e gravado** no registro (`model_role: shadow`), mas **não aparece
  no site**.
- Pode rodar com menos simulações (o 02 define quantas, com o erro de Monte Carlo registrado).
- No fim da temporada, o 06 compara publicado × sombra nas mesmas rodadas. Só o que ganhar com critério
  definido **antes** da temporada vira a versão seguinte.

## Justificativa do congelamento (registrada a pedido do dono)

1. Um registro só mede algo se o modelo medido não mudar. Mudar no meio da temporada mistura versões e nenhuma
   pode ser avaliada.
2. Mudar depois de ver resultados é escolher pelo resultado. É o mesmo problema que o 06 apontou no critério do
   intervalo de 90%.
3. O sombra mantém o aprendizado: as ideias novas são testadas com previsões feitas antes dos jogos, sem
   contaminar o que foi publicado.
4. Custo zero: o Actions é gratuito no repositório público; o sombra pode usar menos simulações.

## Quanto histórico de registro é preciso

- **Partidas** (1X2, placar): uma temporada já dá evidência útil (380 jogos na Série A; mais de 1.500 somando
  as ligas).
- **Temporada** (título, rebaixamento, cobertura da faixa de 90%): os clubes de uma rodada são muito
  correlacionados. Uma temporada é pouco; 2 a 3 temporadas, juntando as ligas, devem bastar para uma resposta
  firme sobre a cobertura. O número exato fica com o 06, que deve registrar o cálculo do tamanho de amostra
  antes da avaliação.

## Consequências

- Rollback real: dá para servir exatamente o que estava no ar numa data.
- A curva do site continua reconstruída (`history_mode: reconstructed`). O registro é a fonte da avaliação
  prospectiva, não do site. Mostrar no site a curva registrada fica para decisão futura (00 e 08).
- Riscos: token com escrita no repositório privado (escopo mínimo); crescimento do repositório (medir no
  ensaio); esquecer de gravar antes da rodada (o 06 audita lacunas por rodada).

## Pendências para implementar (em ordem)

1. 00 e 06: critério de avaliação prospectiva e critério da faixa de 90% registrados em `validation.md`
   **antes** de 2027.
2. 04: formato do manifesto e do layout de pastas; teste de que nada é sobrescrito.
3. 07: repositório privado, token restrito, passo no `publish-site.yml`, ensaio com `PUBLISH_ENABLED` desligado.
4. 02: execução do sombra (configuração separada, sem tocar no publicado).
5. 06: auditoria do primeiro ensaio e da primeira rodada real.

## Adendo (2026-12-08): Variante C do H011 no ao vivo, atrás de flag

- **Contexto**: o H011 (PR #56, card cerebro-operacao#89) aprovou a Variante C para os gols que faltam no ao vivo:
  curva empírica de ritmo (0,554 restante no intervalo) e efeito do saldo de expulsões (0,686× / 1,559×). Teste:
  Δ 1X2 −0,0044 e Δ placar restante −0,0087, com IC 95% inteiro negativo.
- **Decisão**: a Variante C entra no código como modelo sombra, desligada por padrão. `apps/web/assets/live-model.js`
  (espelho em `src/brasileirao/live_model.py`) só aplica a C com `?modelo-ao-vivo=h011c` no endereço ou
  `window.AINDA_DA_LIVE_MODEL = "h011c"`. Sem a flag, a conta do navegador continua idêntica à anterior.
- **Expulsões**: o scoreboard da ESPN traz `details[].redCard` (conferido em 2026-12-08 em jogos da Série A e da
  LaLiga). O monitor lê as contagens por lado; elas só vão ao banco com `LIVE_WRITE_RED_CARDS=1`, depois da migração
  `0011_live_red_cards.sql`. Sem o dado (coluna ausente, linha antiga, outra fonte), a página conta 0 expulsões, e a
  C vira a Variante A (só a curva).
- **Para virar padrão**: decisão dos Agentes 00 e 05 (e do dono) depois de comparar a C com a conta atual em jogos
  reais, com o registro prospectivo deste ADR.
