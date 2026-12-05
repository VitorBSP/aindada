# Contrato v0: arquivo pré-fechamento da ESPN por rodada (card #96)

Agente 01, 2026-12-05. Relacionados: ADR-0017 (registro prospectivo), ADR-0019 (ponte com o MitaAI),
`docs/data-sources/levantamento-fase-0.md`, notebook `notebooks/hipoteses/H001_contrato_priors_e_piloto_espn_prefechamento.ipynb`.
**Desenho, nada agendado.** O workflow fica com o 07, depois do aceite do 00 e do 06.

## Termos e licença

- Termos de uso da ESPN/Disney: `[não lido]`. Os hosts `disneytermsofuse.com` e `www.espn.com.br` foram recusados pelo
  proxy em 2026-12-04. O catálogo registra a ESPN como proprietária.
- Consequência: a captura é **só pesquisa local e privada**. O JSON bruto nunca entra neste repositório (público), nem
  no site. Linhas derivadas ficam `research_only` no pacote da ponte até o dono ler os termos.

## O que a fonte entrega (verificado em 2026-12-04 e 2026-12-05)

| Endpoint | Campos usados | Evidência |
|---|---|---|
| `site.api.espn.com/apis/site/v2/sports/soccer/bra.1/scoreboard?dates=AAAAMMDD` | `events[].id`, `date` (UTC, sufixo `Z`), `competitions[0].timeValid`, `status.type.name`, `competitors[].homeAway` e `team.displayName` | R38/2026: 10 eventos em `dates=20261202`, todos com `date = 2026-12-03T00:30Z`; `dates=20261203` devolveu 0 eventos |
| `.../summary?event=<id>` | `pickcenter[]` (provedor, `moneyline.{home,draw,away}.{open,close}.odds`, total, handicap); `rosters[]` (`homeAway`, `formation`, `roster[]` com `starter`, `subbedIn`, `subbedOut`, `position.abbreviation`, `formationPlace`, `athlete.id`) | Jogo 401841341: DraftKings com abertura e fechamento; jogos de 2022–2025 com `pickcenter` vazio |

A ESPN não informa a rodada. O vínculo com a rodada vem do `match_key` do AInda dá?.

## Quando capturar

O instante da rodada é o primeiro `kickoff_utc` dela no calendário do AInda dá?. Cada captura é um pacote novo; nada
é sobrescrito.

| Captura | Quando | Para quê |
|---|---|---|
| `C1` | 24 h antes do primeiro jogo da rodada | odds de abertura e linha vigente de todos os jogos |
| `C2` | 90 min antes do primeiro jogo da rodada | linha vigente e escalações já publicadas |
| `C3` (por jogo) | 45 min antes de cada jogo | escalação confirmada daquele jogo |
| `C4` | depois do último jogo | fechamento final e escalação real; **só avaliação** |

A linha lida antes do jogo se chama `line_at_capture`, mesmo que a ESPN a rotule `close`: o fechamento só é
fechamento depois do início do jogo. Só `C4` grava `final_close`.

## Disponibilidade de cada linha

- `pre_close`: `captured_at_utc < kickoff_utc` daquele jogo. É a única que pode virar variável de previsão.
- `post_kickoff`: capturada depois do início. Serve de régua e rótulo, nunca de variável. Corresponde a
  `historical_reconstruction` do lado dos priors.
- O status vem **por jogo**, não por rodada: uma captura `C2` é `pre_close` para os jogos que ainda não começaram e
  `post_kickoff` para um jogo antecipado que já começou.

## Casos de borda

| Caso | Tratamento |
|---|---|
| Jogo `STATUS_POSTPONED` | Linha com `status = postponed`, odds e escalação gravadas como vieram, `usable_as_feature = false`. Nova captura quando houver data nova; o `match_key` não muda |
| Jogo do calendário ausente do scoreboard | Linha `missing_from_source`, todos os campos da ESPN nulos. Nunca preencher com outra fonte na mesma linha |
| Horário mudou entre capturas | Cada captura guarda o `kickoff_utc` lido; `kickoff_changed_from_previous_capture = true`. O status pre/post usa o horário da própria captura |
| `timeValid = false` | `kickoff_confirmed = false`; a linha não pode ser `pre_close` (sem horário confirmado não há como provar que a captura veio antes) |
| Nome de clube sem alias em `clubs.csv` | Linha `unmapped_team`, sem palpite. Corrige-se o alias com handoff do 01 |
| `pickcenter` vazio ou sem `moneyline` | Campos de odds nulos, `odds_available = false`. Nunca zero |
| Escalação ainda não publicada | `roster_available = false`, sem linhas de atleta |
| Falha de requisição | Linha em `espn_capture_log` com o código. Sem nova tentativa em 403 ou DNS; no máximo uma segunda tentativa em timeout, 408, 429 ou 5xx (AGENTS.md) |

## Fusos

- `date` da ESPN é UTC (`Z`). Grava-se como veio, em `kickoff_utc`.
- O parâmetro `dates` do scoreboard **não é UTC**: jogos de 00:30Z de 3/12 saíram em `dates=20261202`. Se é o horário
  de Brasília ou o de Nova York não foi distinguido. Por isso a coleta consulta o dia do jogo em Brasília e o dia
  seguinte, e deduplica por `events[].id`.
- Brasília = UTC−3 o ano todo (premissa: sem horário de verão desde 2019). O corte da rodada continua sendo o dia
  anterior ao primeiro jogo, em Brasília, como no `export-match-priors`.

## Tabelas do pacote

**`espn_capture_log`**: `capture_id`, `capture_kind` (`C1`–`C4`), `url`, `requested_at_utc`, `http_status`,
`bytes`, `raw_sha256`, `error`.

**`espn_odds_snapshots`**: `match_key`, `espn_event_id`, `capture_id`, `captured_at_utc`, `kickoff_utc`,
`kickoff_confirmed`, `minutes_to_kickoff`, `status`, `availability_status` (`pre_close`, `post_kickoff`),
`usable_as_feature`, `provider`, `ml_home_open`, `ml_draw_open`, `ml_away_open`, `ml_home_line_at_capture`,
`ml_draw_line_at_capture`, `ml_away_line_at_capture`, `final_close` (bool, só `C4`), `over_under`, `odds_available`,
`raw_sha256`.

**`espn_lineup_snapshots`**: `match_key`, `espn_event_id`, `capture_id`, `captured_at_utc`, `side` (`home`, `away`),
`formation`, `espn_athlete_id`, `starter`, `subbed_in`, `subbed_out`, `position`, `formation_place`,
`availability_status`, `raw_sha256`. Sem nome de atleta (o vínculo com o Cartola é do MitaAI, ADR-0019).

O manifesto segue o da ponte (`docs/data-sources/ponte-mitaai.md`): SHA-256 de cada arquivo, `source_inventory` com
termos `[não lido]` e `redistribution = none`.

## Volume

Uma rodada de 10 jogos: um scoreboard por dia consultado mais um `summary` por jogo, perto de 12 requisições por
captura `C1`, `C2` e `C4`, e 1 por jogo em `C3`. Em torno de 50 requisições por rodada, em sequência, com pelo menos
1 s entre elas.
