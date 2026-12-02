# Contrato do Modo Ao Vivo e Histórico Intrarrodada (P02 + P03)

Este documento define o contrato de dados entre a persistência (`live_round_scores` e `live_round_snapshots`) e o frontend (`apps/web/assets/live-round.js` e `league-live.js`), sem quebrar consumidores existentes.

## 1. Separação semântica de instantes (P02)

| Campo | Semântica | Onde nasce | Nulabilidade |
|---|---|---|---|
| `source_updated_at` | Instante informado pela fonte externa (`lastUpdated` da `football-data.org`) | Payload da fonte | **Nulo** quando a fonte não informa; nunca inventado |
| `observed_at` | Instante em que o monitor observou o estado da rodada | `scripts/update_live_scores.py` (UTC) | Obrigatório em `live_round_snapshots` |
| `ingested_at` | Instante em que o banco persistiu o registro (`updated_at` em `live_round_scores`) | Trigger `now()` no Postgres | Obrigatório |
| `fetched_at` | Instante da última consulta HTTP bem-sucedida do navegador | Frontend (memória do navegador) | Obrigatório após 1ª consulta |
| `calculated_at` | Instante em que as probabilidades foram calculadas | Central (`live_round_snapshots`) ou navegador | **Nulo** no histórico quando calculado só no navegador |

## 2. Critérios de estado da conexão e atualidade (P02)

Função de referência: `classify_freshness(...)` em `scripts/update_live_scores.py`.

| Estado | Critério objetivo | Indicação para a interface |
|---|---|---|
| `round_not_started` | Todos os jogos da rodada estão `scheduled` ou `postponed` | Aguardando início da rodada |
| `round_finished` | Todos os jogos estão `finished`, `cancelled` ou `postponed` (ao menos 1 `finished`) | Rodada encerrada |
| `connected_fresh` | Consulta ao servidor OK e `now - observed_at <= 180s` (ou `source_updated_at` recente) | Monitor conectado e dados recentes |
| `connected_stale_scores` | Consulta ao servidor OK (`fetched_at` recente), **mas** `now - observed_at > 180s` com jogos em andamento | Monitor conectado ao Supabase, porém placares sem atualização recente (mesmo sem gols) |
| `last_valid_cached` | Falha na consulta atual ao servidor, mas há última observação válida em memória/cache | Exibindo última informação válida disponível |
| `source_unavailable` | Falha na consulta atual e nenhuma observação válida disponível | Fonte temporariamente indisponível |

> **Por que `heartbeat` resolve placares inalterados:** mesmo quando não há gols, `RoundHistoryRecorder` grava uma observação `heartbeat` periódica (padrão a cada 60 s) com o novo `observed_at`. Assim, se o monitor parar, `observed_at` envelhece e o frontend detecta `connected_stale_scores` mesmo que o placar continue igual.

## 3. Histórico imutável intrarrodada (`live_round_snapshots`, P03)

Migração aditiva: `infrastructure/supabase/migrations/0010_live_round_history.sql`.
Leitura pública (`SELECT` para `anon` e `authenticated`); inserção exclusiva por `service_role`; `UPDATE` e `DELETE` bloqueados por trigger.

### Endpoints PostgREST (leitura paginada e incremental)

Base: `${SUPABASE_URL}/rest/v1/live_round_snapshots`

1. **Histórico completo desde o início da rodada (paginado):**
   `?competition=eq.serie-a&season=eq.2026&round=eq.38&order=id.asc&limit=100&offset=0`
2. **Incremental após o último estado conhecido (`last_id`):**
   `?competition=eq.serie-a&season=eq.2026&round=eq.38&id=gt.<last_id>&order=id.asc&limit=100`
3. **Último estado válido:**
   `?competition=eq.serie-a&season=eq.2026&round=eq.38&order=id.desc&limit=1`

### Esquema JSON de cada item

- `id` (`integer`, não nulo): identificador único, monotônico e ordenável.
- `idempotency_key` (`string`, não nulo): chave determinística SHA-256 para deduplicação.
- `competition` (`string`, não nulo): `'serie-a' | 'la-liga' | 'premier-league'`.
- `season` (`integer`, não nulo): temporada (ex.: `2026`).
- `round` (`integer`, não nulo): rodada (`1..38`).
- `observation_kind` (`string`, não nulo): `'baseline' | 'change' | 'heartbeat' | 'correction'`.
- `source` (`string`, não nulo): `'football-data' | 'manual' | 'mixed' | 'snapshot'`.
- `source_updated_at` (`string | null`): ISO 8601 UTC da fonte ou `null`.
- `observed_at` (`string`, não nulo): ISO 8601 UTC da observação do monitor.
- `ingested_at` (`string`, não nulo): ISO 8601 UTC da gravação no Postgres.
- `calculated_at` (`string | null`): ISO 8601 UTC do cálculo central, ou `null` quando calculado localmente no navegador.
- `data_version` (`string | null`): versão dos dados do `predictions.json`.
- `model_version` (`string | null`): versão do modelo do `predictions.json`.
- `snapshot_generated_at` (`string | null`): `generated_at` do `predictions.json` de referência.
- `n_simulations` (`integer | null`): número de simulações quando persistido centralmente.
- `seed` (`integer | null`): semente quando persistido centralmente.
- `matches` (`array<object>`, não nulo): ordenado por `match_id`, cada item com `match_id`, `status`, `home_goals`, `away_goals`, `minute`, `origin` (`'automatic' | 'manual' | 'snapshot'`), `source_updated_at`.
- `probabilities` (`object | null`): quando não nulo, contém probabilidades centrais por clube e faixas por cenário externo; quando `null`, o navegador calcula localmente a partir de `matches` + `predictions.json`.
- `state_hash` (`string`, não nulo): SHA-256 do estado esportivo canônico.
- `gap_seconds` (`integer | null`): segundos desde a observação anterior persistida (permite detectar lacunas quando `gap_seconds > 3 * intervalo`).

### Exemplo sintético de resposta (temporada 2099)

```json
[
  {
    "id": 42,
    "idempotency_key": "9f2b1c...",
    "competition": "serie-a",
    "season": 2099,
    "round": 38,
    "observation_kind": "change",
    "source": "football-data",
    "source_updated_at": "2099-12-02T23:42:10+00:00",
    "observed_at": "2099-12-02T23:42:30+00:00",
    "ingested_at": "2099-12-02T23:42:31.120455+00:00",
    "calculated_at": null,
    "data_version": "synthetic-v1",
    "model_version": "cmp-elo-ad-0.3.0",
    "snapshot_generated_at": "2099-12-02T10:00:00+00:00",
    "n_simulations": 100000,
    "seed": 2026,
    "matches": [
      {
        "match_id": "2099-sintetico-01-sintetico-02",
        "status": "live",
        "home_goals": 1,
        "away_goals": 0,
        "minute": 12,
        "origin": "automatic",
        "source_updated_at": "2099-12-02T23:42:10+00:00"
      }
    ],
    "probabilities": null,
    "state_hash": "e3b0c4...",
    "gap_seconds": 30
  }
]
```

## 4. Compatibilidade retroativa

- A tabela `live_round_scores` (migrações `0007` e `0009`) não sofreu nenhuma alteração incompatível.
- Consumidores atuais continuam lendo `live_round_scores` normalmente enquanto o novo frontend (P04–P08) passa a consumir `live_round_snapshots`.
