# ADR-0023 — Régua comum de qualidade entre competições

- Status: **proposto pelo Agente 00**. Direção aceita pelo dono do produto em 2026-12-16 (chat do Coordenador: "Régua e
  Onda 1"). Os limiares numéricos da seção 2 aguardam confirmação do dono (decisão pendente 1).
- Responsáveis: Agente 00 (régua e acompanhamento), 01 (fontes), 02 (modelos e backtests), 03 (regras), 04 e 07
  (registro e painel), 06 (auditoria de cada item).
- Relacionados: ADR-0006 (protocolo validação/teste), ADR-0008 (fontes e licenças), ADR-0010 (Série B), ADR-0011
  (Premier League e LaLiga), ADR-0012 (Champions League), ADR-0013 (Mundial de LoL), ADR-0018 (registro prospectivo e
  modelo congelado), ADR-0021 e ADR-0022 (motor da Série A 2027).

## Contexto

A Série A tem o processo completo: ajuste próprio, H003b e SOG no motor de 2027 (ADR-0021 e ADR-0022), critério
prospectivo registrado antes da temporada (`docs/methodology/validation.md`, "Critério de avaliação prospectiva de
2027") e o modo ao vivo validado (H011c e H011d). As demais competições ficaram com a versão de entrada. Pelas próprias
seções do `validation.md`:

- **Série B** (ADR-0010): hiperparâmetros próprios (`serie-b-0.2.0`), sem SOG (a ESPN devolve 400 para `bra.2`,
  `AGENTS.md`). Rebaixados da Série A começam com a força média de quem deixou a divisão.
- **Premier League e LaLiga** (ADR-0011): parâmetros da Série A. Na LaLiga, o intervalo de 90% cobre 85–88%. O
  backtest de temporada não mede o rebaixamento de 3 clubes. Verificado em `src/brasileirao/validation/backtest.py:510`
  e `:522`: o código conta os 4 últimos como rebaixados.
- **Champions League** (ADR-0012): só 2 temporadas de teste; a faixa do playoff de 2025/26 ficou pior que a
  referência.

"Qualidade parecida" não quer dizer o mesmo modelo, porque dados e regulamentos diferem. Quer dizer que todas as
competições passam pela mesma régua de processo, com o estado de cada uma visível.

## Decisão

### 1. A régua (itens verificáveis por competição)

| Item | Critério | Evidência exigida |
|---|---|---|
| R1 Fonte | licença registrada no catálogo e proveniência no manifesto de ingestão | `docs/data-sources/catalog.md` e o manifesto |
| R2 Regras | TOML da temporada com desempate e zonas do regulamento, com URL e data | `competition_rules/seasons/*.toml` e os testes |
| R3 Backtest | protocolo do ADR-0006, com a ordem de desempate e as zonas da própria competição | relatório em `data/gold/` e a seção no `validation.md` |
| R4 Ganho | modelo melhor que a taxa base no teste, em log loss 1X2 e RPS | relatório do R3 |
| R5 Calibração | cobertura do intervalo de 90% dos pontos finais no teste, em cada checkpoint (limiares na seção 2) | relatório do R3 |
| R6 Registro | gravação oficial por rodada no registro prospectivo (ADR-0018) | manifesto do registro |
| R7 Critério prospectivo | regra registrada no `validation.md` antes do início da temporada; sem ela, a avaliação é só descritiva | commit anterior à primeira gravação |
| R8 Frescor | estado `ok` no painel (issue #73) | `painel-frescor.yml` |
| R9 Ao vivo | só onde houver fonte; modelo do ao vivo validado por hipótese pré-registrada | seção H011 ou equivalente |

Toda mudança de modelo continua passando por hipótese pré-registrada e pela auditoria do 06. O congelamento do
ADR-0018 vale: uma mudança aprovada no meio da temporada de uma competição entra só na temporada seguinte dela.

### 2. Estado por item (limiares propostos, aguardam o dono)

- **Verde**: critério cumprido com evidência.
- **Amarelo**: cumprido em parte, ou R5 com algum checkpoint entre 0,83 e 0,87.
- **Vermelho**: não cumprido, ou R5 com algum checkpoint abaixo de 0,83.
- **A verificar**: o Agente 00 ainda não conferiu. Nunca vira verde sem evidência.

### 3. Estado em 2026-12-16 (conferência do Agente 00, só leitura)

| Competição | R1 | R2 | R3 | R4 | R5 | R6 | R7 | R8 | R9 |
|---|---|---|---|---|---|---|---|---|---|
| Série A | verde | verde | verde | verde | verde | a verificar | verde (2027) | verde | verde |
| Série B | a verificar | verde | verde | verde | verde (0,92–0,93) | a verificar | vermelho | verde | vermelho (sem fonte ao vivo) |
| Premier League | a verificar | verde | verde (PR #95) | verde | verde (0,88–0,92) | a verificar | vermelho | verde | amarelo (ver nota do R9) |
| LaLiga | a verificar | verde | verde (PR #95) | verde | amarelo (0,85–0,88) | a verificar | vermelho | verde | amarelo (ver nota do R9) |
| Champions League | a verificar | verde (Art. 18 e 19) | amarelo (2 temporadas) | verde | não se aplica (ver nota) | a verificar | vermelho | verde | vermelho (sem ao vivo na página) |

Notas:

- **R3 de PL e LaLiga**: o PR #95 (merge `a36c800`) passou o backtest a usar 3 rebaixados e o desempate da própria
  liga. Brier de rebaixamento no teste: PL 0,0225 e LaLiga 0,0648, contra 0,1275 da referência
  (`data/gold/league_backtest_zones_*.json`). Tuning, `model_config` e `MODEL_VERSION` não mudaram.
- **R5 da LaLiga**: o H014 (PR #97, merge `e271f68`) foi REJEITADO contra o pré-registro `e270d63`. A configuração
  atual segue a escolhida; nenhuma alternativa foi estável entre sementes. No teste, a cobertura média é 0,893, mas as
  rodadas 10, 20 e 30 ficam em 0,867, 0,850 e 0,867. O R5 segue amarelo; a Onda 1 não resolve esse item.
- **R5 da PL**: os três checkpoints ficam entre 0,88 e 0,92, dentro do verde proposto.
- **R2 da Champions**: fase de liga pelo Art. 18 e mata-mata pelo Art. 19 e Anexo B do regulamento 2026/27
  (`src/brasileirao/europe/simulation.py:1` e `:157`, `src/brasileirao/europe/knockout.py:1`, ADR-0012).
- **R5 da Champions**: não há pontos finais de liga inteira para medir a faixa de 90%. O substituto é o Brier por
  faixa contra a referência (`data/gold/champions_tuning_report.json`, `season_level`). Em 2025/26, a faixa do
  playoff ficou pior que a referência (0,257 e 0,277 contra 0,247).
- **R9 de PL e LaLiga**: a página das ligas carrega o ao vivo (`apps/web-ligas/index.html:59`, `league-live.js`), e
  o gravador escreve para `PL` e `PD` (`scripts/update_live_scores.py:61-62` e `:1187`). Mas o agendamento do
  `watch-live-scores.yml` só roda a Série A: sem `inputs`, a competição é `BSA` (`:79` e `:98`), e a janela
  automática lê só o snapshot da Série A (`:80-90`). Entre 2026-12-13 e 2026-12-16, as execuções do workflow foram
  todas `schedule`, nenhuma com PL ou PD (`gh api .../watch-live-scores.yml/runs`). A captura das ligas depende
  de disparo manual.

Os números de R4 e R5 são os do `validation.md` (seções do ADR-0010, ADR-0011 e ADR-0012). R8 vem do painel de
2026-12-16. "A verificar" em R1 e R6 quer dizer que o Agente 00 não abriu o catálogo nem o registro por competição.
Não é afirmação de falha. O Mundial de LoL fica fora desta régua (outro esporte, ADR-0013).

### 4. Ondas

- **Onda 0**: este ADR.
- **Onda 1** (barata, sem mudar o que está publicado):
  1. Backtest com zonas e desempate da própria competição (R3), no repositório. Relatório novo das ligas, sem alterar
     `model_config` nem a versão publicada.
  2. LaLiga, R5: pré-registro de um reajuste da incerteza com mais simulações e checkpoints (o H008 mostrou que o
     protocolo atual não separa configurações próximas). Adoção só na temporada 2027/28.
  3. Inventário R1 e R6 por competição, só leitura, pelo Agente 01.
  4. R7 da Série B 2027: critério prospectivo registrado pelo Agente 00 antes da primeira rodada.
  5. R9 de PL e LaLiga: janela automática e agendamento da captura ao vivo das ligas, sem mudar o comportamento da
     Série A (Agentes 04 e 07, pelo chat Ao Vivo).
- **Onda 2** (depende de dado): SOG na Premier League com o coletor do PR #90 em produção e nova hipótese pré-registrada
  (IC com correção de Bonferroni); força inicial dos rebaixados da Série A na Série B como hipótese nova. Não repetir o
  Elo unificado (H002, rejeitada).
- **Onda 3** (depende de tempo): Champions League com mais temporadas de teste; ratings das ligas nacionais como ponto
  de partida, como hipótese própria.

## Consequências

- A tabela da seção 3 é atualizada pelo Agente 00 a cada entrega que muda um item, sempre com a evidência.
- Nenhum item vira verde por inferência.
- A régua não autoriza mudar modelo publicado no meio de temporada (ADR-0018).

## Decisões pendentes do dono

1. Limiares do R5 (0,87 e 0,83). Recomendação: aceitar. Consequência: a LaLiga fica amarela; o reajuste da Onda 1
   (H014) foi rejeitado.
2. O painel #73 deve mostrar o estado da régua por competição (trabalho do 07)? Recomendação: depois da Onda 1.
   Consequência: até lá, o estado fica só neste ADR.
