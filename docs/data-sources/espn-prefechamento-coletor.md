# Coletor pré-fechamento da ESPN: implementação do contrato v0 (card #96)

Agente 01, 2026-12-06. Código: `src/brasileirao/data_pipeline/espn_prefechamento.py`. Testes:
`tests/unit/test_espn_prefechamento.py`, com 42 testes sintéticos e sem rede. Contrato: `docs/data-sources/espn-prefechamento.md`, que está na
branch `plan/fase-0-entressafra`.

**Nada é agendado.** O workflow fica com o 07 e depende de três passos, nesta ordem: o dono lê os termos da ESPN, hoje
`[não lido]`; o 00 e o 06 dão o aceite; só então o workflow é criado.

## Uso

```python
session = CaptureSession(capture_id="2027-R01-C2", capture_kind="C2")
result = capture_round(session, calendar, registry, previous_kickoffs)
write_capture(session, result)  # data/raw/espn_prefechamento/2027-R01-C2/, recusa sobrescrever
```

- `calendar` traz os `CalendarMatch` do AInda dá?, com `kickoff_utc` em UTC. Um jogo só, se a captura for `C3`.
- `previous_kickoffs` mapeia `match_key` → `kickoff_utc` da captura anterior.

## Decisões de implementação

- **Status de disponibilidade.** O status pre/post fica em `availability_status`, como no contrato. A coluna `status`
  descreve a linha:
  - `listed`: o jogo está na fonte;
  - `postponed`: o jogo está na fonte como adiado;
  - `missing_from_source`: o jogo não está na fonte;
  - `unmapped_team`: um dos clubes não está no cadastro.
- **Instante da captura.** `captured_at_utc` é o instante da leitura do `summary`, de onde vêm as odds e a escalação.
  Sem `summary`, vale o instante do scoreboard.
- **Quando a linha é `pre_close`.** Só com `timeValid = true` e leitura estritamente antes do `kickoff_utc` lido na
  mesma captura. Sem `timeValid`, ou sem horário, a linha é `post_kickoff`.
- **Uso como variável.** `usable_as_feature` exige três condições: `listed`, `pre_close` e captura diferente de `C4`.
- **Jogo adiado.** Quando há mais de um evento para o mesmo `match_key`, vence o não adiado. Entre eventos do mesmo
  tipo, vence o de horário mais tarde. O evento adiado só aparece se for o único.
- **Evento de outra rodada.** Evento com os dois clubes no cadastro, mas fora do calendário pedido, é ignorado. O
  dia seguinte consultado traz jogos de outras rodadas.
- **Clube sem cadastro.** Evento `unmapped_team` não tem `match_key` e não gera requisição de `summary`. Guarda os
  nomes da ESPN para o 01 corrigir o alias.
- **Odds.** As odds americanas viram inteiro: `+125` dá 125 e `EVEN` dá 100. Valor ausente, ou com módulo abaixo de
  100, vira nulo. Só o primeiro provedor do `pickcenter` com `moneyline` é lido.
- **Requisições.** São feitas 1,2 s uma depois da outra. Recusa (HTTP 4xx ou DNS) não tem nova tentativa. Timeout,
  408, 429 e 5xx têm uma nova tentativa, no máximo. Toda requisição gera uma linha no log, com o SHA-256 do bruto.

## Colunas além do contrato v0

| Tabela | Coluna | Motivo |
|---|---|---|
| `espn_odds_snapshots` | `capture_kind` | filtrar `C4` sem cruzar com o log |
| `espn_odds_snapshots` | `kickoff_changed_from_previous_capture` | já previsto nos casos de borda do contrato |
| `espn_odds_snapshots` | `espn_status` | status bruto da ESPN, como `STATUS_SCHEDULED` |
| `espn_odds_snapshots` | `espn_home_name`, `espn_away_name` | diagnóstico de `unmapped_team`; são nomes de clube, não de atleta |
| `espn_odds_snapshots` | `roster_available` | previsto nos casos de borda do contrato |
| `espn_odds_snapshots` | `scoreboard_sha256` | o horário e o `timeValid` vêm do scoreboard; `raw_sha256` é o do `summary` |

## Smoke real (2026-12-06)

R38/2026 com captura `C4`. O calendário foi tirado do próprio scoreboard da ESPN.

- 12 requisições, todas com HTTP 200.
- 10/10 jogos `listed`, `post_kickoff` e `final_close`, com odds e escalação.
- 220 titulares, ou seja, 22 × 10.
- O bruto ficou fora do repositório. Nenhum valor de odds é publicado aqui.

## Agenda e workflow (2026-12-07)

O workflow `.github/workflows/espn-prefechamento.yml` (com espelho em `infrastructure/github-workflows/`) roda a cada
15 min e chama `python -m brasileirao.data_pipeline.espn_prefechamento`.

**Agenda.** `plan_captures` lê o `predictions.json` publicado da temporada, de onde vêm a rodada e o `kickoff_utc`
confirmado.

| Captura | Quando vale | Até quando |
|---|---|---|
| C1 | 24 h antes do primeiro jogo | 60 min depois, sem passar do início do primeiro jogo |
| C2 | 90 min antes do primeiro jogo | 60 min depois, sem passar do início do primeiro jogo |
| C3 | 45 min antes de cada jogo | o início do jogo |
| C4 | 3 h depois do último jogo | 24 h depois |

- Captura já gravada no destino não se repete.
- Jogo sem horário confirmado fica de fora.

**Interruptor `ESPN_PRECLOSE_ENABLED`.**

| Valor | Efeito |
|---|---|
| ausente ou `off` (padrão) | o job não começa |
| `dry-run` | só planeja; nenhuma requisição à ESPN |
| `on` | captura e grava |

**Configuração com `on`.**
- `ESPN_PRECLOSE_SEASON` (variável): a temporada do calendário.
- `ESPN_PRECLOSE_STORE_REPO` (variável): repositório privado de destino.
- `ESPN_PRECLOSE_STORE_TOKEN` (segredo): escrita só nesse repositório.

**Travas.** O workflow falha antes de qualquer requisição nestes casos:
- o destino não é privado, conferido pela API;
- o destino é este repositório público;
- falta o segredo.

O workflow nunca envia artefato. O resumo do job só traz contagens, nunca odds.

**Para ligar na R1/2027**, em ordem:
1. Criar o repositório privado e o token restrito a ele.
2. Definir `ESPN_PRECLOSE_SEASON=2027`.
3. Rodar uma vez com `dry-run` e conferir as capturas planejadas.
4. Trocar para `on`.
