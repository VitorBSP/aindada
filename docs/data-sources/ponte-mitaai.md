# Contrato da ponte AInda dá? ↔ MitaAI (rascunho v0, 2026-12-04)

Decisão e contexto: ADR-0020 (proposto). Este documento fixa os nomes de pasta, tabela e coluna para o piloto
da R38/2026. Muda por versão (`schema_version`), nunca no lugar.

## Layout

```text
<raiz da ponte>/
  packages/
    <package_id>/
      manifest.json
      <tabela>.parquet
```

`package_id = <produtor>_<conjunto>_<competição>_<temporada>_<escopo>_<AAAAMMDDTHHMMSSZ>`, por exemplo
`aindada_matches_brasileirao_serie_a_2026_r38_20261204T120000Z`. O produtor é `aindada` ou `mitaai`.

## Chaves comuns

- `club_id`: o `club_id` de `data/reference/clubs.csv` do AInda dá?.
- `match_key`: `<competition_id>:<season>:<home_club_id>:<away_club_id>`, por exemplo
  `brasileirao_serie_a:2026:flamengo:chapecoense`. Única
  porque a Série A é turno e returno. Para copas, o contrato ganha `leg` antes de valer.
- `aindada_match_id`: o `match_id` do `export-match-priors` (`<temporada>-<home_club_id>-<away_club_id>`).

## Colunas presentes em toda tabela versionada

| Coluna | Tipo | Regra |
|---|---|---|
| `row_version` | int | começa em 1; correção acrescenta linha com versão maior |
| `supersedes_row_version` | int, nulo | versão corrigida |
| `event_at` | timestamp UTC | quando o fato aconteceu |
| `available_at` | timestamp UTC, nulo | desde quando estava comprovadamente disponível |
| `availability_evidence` | `captured`, `archived`, `presumed`, nulo | `captured`: captura própria antes do corte; `archived`: registro datado de terceiro (commit, arquivo da web); `presumed`: placar final assumido disponível no fim do jogo |
| `evidence_ref` | texto, nulo | hash da captura, URL com data, commit |
| `captured_at` | timestamp UTC | quando o produtor gravou |
| `source_name` | texto | nome do catálogo do produtor |
| `allowed_use` | texto | `AllowedUse` do AInda dá? ou equivalente do MitaAI |
| `eligibility` | `training`, `evaluation_only`, `research_only` | ADR-0020, seção 4 |
| `eligibility_reason` | texto | por que a linha está nesse nível |

## AInda dá? → MitaAI

**`matches`**: `match_key`, `aindada_match_id`, `competition_id`, `season`, `round`, `home_club_id`,
`away_club_id`, `kickoff_utc` (nulo sem horário confirmado), `status` (`finished`, `scheduled`, `postponed`),
`home_score`, `away_score` (nulos fora de `finished`), `rescheduled_from_utc` (nulo), mais as colunas comuns.

**`match_predictions`**: `match_key`, `model_version`, `model_role` (`published`, `shadow`), `history_mode`
(`registered`, `reconstructed`), `cutoff_at`, `generated_at`, `first_published_at` (nulo), `as_of_round`,
`fit_id`, `home_elo`, `away_elo`, `home_attack`, `home_defense`, `away_attack`, `away_defense`,
`home_expected_goals`, `away_expected_goals`, `home_win_probability`, `draw_probability`,
`away_win_probability`, `home_clean_sheet_probability`, `away_clean_sheet_probability`. As probabilidades vêm
da mesma matriz de placares do `export-match-priors`.

**`fit_inputs`**: `fit_id`, `match_key`, `row_version` usada, `availability_evidence` daquela versão, `role`
(`goals_model_training`, `ratings_warmup`). Uma lista por ajuste, não por previsão.

## MitaAI → AInda dá?

**`club_id_map`**: `club_id`, `cartola_clube_id`, `cbf_club_ref`, `valid_from`, `valid_to`, `review_status`
(`approved`, `pending`, `rejected`), `reviewed_at`.

**`match_id_map`**: `match_key`, `cartola_rodada`, `cartola_partida_id`, `cbf_match_ref`, `review_status`,
`reviewed_at`, `evidence_ref`.

**`market_windows`**: `season`, `cartola_rodada`, `market_close_at`, `captured_at`, `evidence_ref`.

**`match_validity`**: `match_key`, `cartola_rodada`, `valid_for_cartola` (bool), `reason` (`antecipada`,
`adiada`, `excluida`, nulo), `captured_at`.

**`results_reconciled`**: `match_key`, `home_score`, `away_score`, `sources_checked` (lista),
`divergence_id` (nulo), mais as colunas comuns.

**Segunda entrega, `club_squad_aggregates`**: `match_key`, `club_id`, `position_group` (`GOL`, `LAT`, `ZAG`,
`MEI`, `ATA`), `starters_changed_vs_previous`, `minutes_share_regulars`, `rest_days`, `minutes_last_7d_all_comps`,
`link_coverage` (fração do elenco com vínculo revisado), `origin_competitions` (lista). Sem coluna por atleta.

## Ambos

**`source_inventory`**: `producer`, `source_name`, `version`, `url`, `retrieved_at`, `sha256`, `license`,
`allowed_use`, `redistribution` (`allowed`, `owner_projects_only`, `none`).

**`divergences`**: `divergence_id`, `match_key`, `field`, `values_by_source`, `resolution`, `resolved_by`,
`resolved_at`, `evidence_ref`.

## Manifesto

`package_id`, `producer`, `schema_version`, `created_at`, `code_commit`, `cutoff_at` (nulo se não se aplica),
`supersedes` (nulo), `tables` (nome, linhas, SHA-256 do arquivo, colunas e tipos), `sources` (linhas do
`source_inventory`), `model` (versão, `fit_id`, SHA-256 de `model_config.json`; só AInda dá?), `validation`
(regras e resultado), `limitations` (texto).

## Validações mínimas do pacote

`match_key` único por (`match_key`, `row_version`); placar nulo se e só se não `finished`; nenhum 0 x 0
preenchido; `available_at ≤ captured_at` quando os dois existirem; linha `training` com `available_at ≤
cutoff_at`; vínculo `pending` ou `rejected` nunca em linha `training`; SHA-256 de cada Parquet igual ao do
manifesto.

## Leitura com DuckDB (piloto)

```sql
-- ilustrativo: pacotes do piloto na pasta atual
SELECT p.match_key, p.home_expected_goals, p.away_clean_sheet_probability,
       m.cartola_partida_id, v.valid_for_cartola, w.market_close_at,
       r.home_score, r.away_score, p.history_mode, p.cutoff_at
FROM 'packages/aindada_predictions_*/match_predictions.parquet' p
JOIN 'packages/mitaai_ids_*/match_id_map.parquet' m USING (match_key)
JOIN 'packages/mitaai_ids_*/match_validity.parquet' v USING (match_key)
JOIN 'packages/mitaai_ids_*/market_windows.parquet' w
  ON w.season = 2026 AND w.cartola_rodada = m.cartola_rodada
LEFT JOIN 'packages/mitaai_results_*/results_reconciled.parquet' r USING (match_key)
WHERE m.review_status = 'approved';
```

## Piloto R38/2026: o que cada lado entrega

| Lado | Tabelas | Observação |
|---|---|---|
| AInda dá? | `matches`, `match_predictions`, `fit_inputs`, `source_inventory` | Previsão reconstruída (`history_mode = reconstructed`, `first_published_at` nulo). Placares de 2026 vêm do football-data.org: `redistribution = owner_projects_only` |
| MitaAI | `club_id_map`, `match_id_map`, `market_windows`, `match_validity`, `results_reconciled`, `source_inventory` | Só vínculos `approved` entram no aceite |
| Ambos | `divergences` | Uma linha por diferença encontrada nos dez jogos, mesmo resolvida |
