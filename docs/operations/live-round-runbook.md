# Procedimento Operacional — Modo Ao Vivo (P01)

Guia operacional para iniciar, monitorar, intervir, recuperar e encerrar o acompanhamento da última rodada do Brasileirão (`live_round_scores` + `live_round_snapshots`).

## 1. Limites da API, custo e concorrência

- **Fonte primária:** `football-data.org` API v4 (plano gratuito: 10 chamadas/minuto).
- **Frequência padrão:** 1 chamada a cada `30 s` (`2 chamadas/min`), usando apenas **20% do limite gratuito**, com custo **zero**.
- **Concorrência no GitHub Actions:** `watch-live-scores.yml` roda um job por liga (matriz `BSA`, `PL`, `PD` no agendamento; só a liga informada no disparo manual ou do Supabase), cada um com `concurrency.group: watch-live-scores-${{ matrix.competition }}` e `cancel-in-progress: false`. Apenas uma instância por liga roda por vez. O cron `*/15 11-12 * * *` (8h às 9h45 de Brasília) roda só `PL` e `PD`.
- **Disparo automático:** `pg_cron` no Supabase (migração `0008`) verifica a cada 5 min se há jogo na janela (`-15 min` a `+150 min`) e dispara `workflow_dispatch`, complementado pelo `schedule` de 15 em 15 min.
- **Credenciais:** `SUPABASE_SERVICE_ROLE_KEY` e `FOOTBALL_DATA_ORG_TOKEN` ficam apenas nos Secrets do GitHub Actions / `.env` local. O navegador usa exclusivamente a chave `anon` com RLS restritiva (somente `SELECT`).

## 2. Checklist pré-rodada (T-30 min)

1. Confirmar que o `predictions.json` publicado contém todos os jogos da rodada com `source_match_id` e `kickoff_utc`:
   ```bash
   python3 scripts/update_live_scores.py --plan-window
   ```
2. (Se a migração `0010_live_round_history.sql` já estiver aplicada no Supabase) Confirmar leitura da tabela `live_round_snapshots` ou inicializar a rodada:
   ```bash
   python3 scripts/update_live_scores.py --init-round 38 --predictions https://vitorbsp.github.io/aindada/data/api/seasons/2026/predictions.json
   ```

## 3. Iniciar e monitorar

Para rodar localmente com histórico imutável (Supabase + backup JSONL local), confirmação anti-oscilação e modo sombra ESPN opcional:

```bash
python3 scripts/update_live_scores.py \
  --watch \
  --competition BSA \
  --interval 30 \
  --history \
  --confirm-goals 2 \
  --goal-window 90 \
  --shadow-espn
```

- O histórico local é gravado em `data/snapshots/live_history_serie-a_2026_r38.jsonl` (ignorado pelo git).
- No GitHub Actions (`watch-live-scores.yml`) esse JSONL fica só no runner e é descartado ao fim: o histórico
  durável é a tabela `live_round_snapshots` do Supabase. Nenhum arquivo de dados vai para artefato (ADR-0008).
- Se a tabela `live_round_snapshots` ainda não existir no Supabase, o monitor registra um aviso e **continua atualizando `live_round_scores` e o JSONL local sem interromper a rodada**.

## 4. Intervenção manual (`origin: manual` e `--release`)

Se a fonte externa atrasar um gol ou travar em algum jogo:

```bash
# 1. Lançar placar manual (cria trava local origin: manual; o --watch não sobrescreve)
python3 scripts/update_live_scores.py --match 2026-palmeiras-coritiba --status live --score 1-0 --minute 23

# 2. Devolver o jogo ao monitor automático depois que a fonte normalizar
python3 scripts/update_live_scores.py --release 2026-palmeiras-coritiba
```

## 5. Recuperação após falha de rede, queda da fonte ou reinício

- **Queda temporária da rede/fonte:** o `--watch` captura `(RuntimeError, OSError, json.JSONDecodeError)`, registra o erro e tenta novamente no próximo `--interval`.
- **Reinício do monitor:** `ScoreStabilizer.seed(...)` lê o estado atual de `live_round_scores` no Supabase ao iniciar, evitando regressão de placar ou de minuto.
- **Reenvio de histórico local para o Supabase (backfill idempotente):**
  ```bash
  python3 scripts/update_live_scores.py --backfill-history data/snapshots/live_history_serie-a_2026_r38.jsonl
  ```

## 6. Kill switch e rollback

- **Desligar a fonte automática imediatamente (mantendo placares manuais):**
  ```bash
  LIVE_SOURCE=off python3 scripts/update_live_scores.py --watch
  ```
- **Rollback de código:** reverter o PR na branch `main` ou rodar o `watch-live-scores.yml` sem `--history`; as migrações `0007`–`0010` são aditivas e não alteram tabelas anteriores.
