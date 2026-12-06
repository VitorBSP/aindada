# Checklist técnico da virada de temporada 2027 (card #40)

Agente 00, 2026-12-06. Relacionados: R11 e R14 em `docs/project/risks.md`, adendo de 2026-12-06 do
[ADR-0007](../decisions/ADR-0007-deploy-estatico-github-pages.md), esqueleto
`src/brasileirao/competition_rules/seasons/serie_a_2027.toml` e validador
`src/brasileirao/competition_rules/season_transition.py`.

**Regra:** nenhum item que dependa da CBF é preenchido de memória nem copiado de 2026. Enquanto o
regulamento de 2027 não for lido (URL, data e artigo), o esqueleto mantém `PENDENTE_CBF` e
`load_season_rules(2027)` recusa o arquivo (`SeasonRulesPendingError`).

## Pendente da publicação oficial da CBF 2027

| # | Item | Responsável | O que destrava |
|---|---|---|---|
| C1 | Regulamento Específico da Série A 2027: número de clubes, pontos, desempate, rebaixados, vagas de Libertadores e Sul-Americana, redirecionamento da Copa do Brasil | dono (leitura; o site da CBF é recusado pelo proxy, 2026-12-04) → 03 (TOML) | trocar cada `PENDENTE_CBF` de `serie_a_2027.toml` pelo valor com artigo, e só então tirar `official = false` |
| C2 | Regulamento Específico da Série B 2027 | dono → 03 | criar `serie_b_2027.toml`, que ainda não existe; é proposta, não foi criado nesta sessão |
| C3 | Tabela básica (calendário) da Série A 2027 | 01 | calendário da temporada no gold; datas só da fonte catalogada, com `captured_at` |
| C4 | Lista oficial dos 20 participantes de 2027 | dono → 01 | `transition.clubs`; conferida pelo validador (item V2) |

## Derivado das regras de 2026, já publicadas

| # | Item | Responsável | Como |
|---|---|---|---|
| V1 | Rebaixados da A 2026 (Art. 8º: 4) e promovidos da B 2026 (Art. 5º: 2 diretos; Art. 13: vencedores de 3º × 6º e 4º × 5º) | 01 → 03 | `expected_transition(...)` com as classificações finais conferidas e os vencedores dos playoffs. A função recusa vencedor fora do grupo |
| V2 | A lista de 2027 fecha com a virada | 03 | `next_season_problems(...)`: faltando, sobrando, sem `club_id` em `data/reference/clubs.csv` e tamanho (só depois de C1) |
| V3 | Promovidos cadastrados na Série A | 01 | linha em `data/reference/clubs.csv` com aliases, escudo com proveniência em `crests_provenance_serie_a.json` |

## Operação (sem dependência da CBF)

| # | Item | Responsável | Onde |
|---|---|---|---|
| O1 | Trocar `SEASON` para 2027 | 07, num commit na virada | `atualizar-rodada.yml` (`SEASON: "2026"`), `publish-site.yml` (`inputs.season \|\| '2026'`, `SEED`), `init-live-round.yml` (padrão `"2026"`), espelhos em `infrastructure/github-workflows/` |
| O2 | Confirmar a fonte de publicação de 2027 | 01 → 00 | `PUBLICATION_SOURCE_BY_SEASON` em `src/brasileirao/config.py`: `(2026, None, "football_data_org")` é uma faixa aberta e já cobre 2027. Fechar a faixa só se a fonte mudar (depende de O6) |
| O3 | Modelo de 2027: treino nas 10 temporadas anteriores (2017–2026), com 2026 encerrada no gold | 02 → 06 | backtest registrado em `docs/methodology/validation.md` antes de publicar |
| O4 | Linha da temporada 2027 no simulador | 04 | `sim_seasons` (`classificacao_locks_at`) via `sync-simulator --season 2027` |
| O5 | Proteção de entressafra ligada | dono | variáveis `SUPABASE_ANON_KEY` e `OFFSEASON_KEEPALIVE` (runbook em `docs/architecture/deploy.md`) |
| O6 | Reler os termos do football-data.org (R14) | dono | `[não lido]` nesta sessão; registrar URL, data e trecho no catálogo |
| O7 | Fechar os externos de 2026 (`[external]` de `serie_a_2026.toml`, card #27) | 03, a pedido do dono | depois da final da Copa do Brasil em 06/12/2026 |

## Estado em 2026-12-06

- Feito: esqueleto 2027, recusa do carregador, validador da virada com testes sintéticos, proteção de
  entressafra em `dry-run` por padrão.
- Pendente: C1–C4, V1–V3 (dependem das classificações finais conferidas, fora deste ambiente) e O1–O7.
