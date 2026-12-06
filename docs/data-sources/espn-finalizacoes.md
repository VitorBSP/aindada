# Finalizações da ESPN (SHOT/SOG por time): coletor de pesquisa (card #93)

Agente 01, 2026-12-06. Código: `src/brasileirao/data_pipeline/espn_shots.py`. Testes:
`tests/unit/test_espn_shots.py`. Medição: `notebooks/hipoteses/H004_cobertura_shot_sog_espn.ipynb`.

## Licença e uso

- Termos da ESPN/Disney: `[não lido]`. Hosts de termos recusados pelo proxy em 2026-12-04.
- O catálogo (`catalog.md`, linha da ESPN) restringe a ESPN ao placar ao vivo provisório: "não nos snapshots,
  ratings ou histórico".
- Consequência: este coletor é **só pesquisa local**. O JSON bruto e a tabela por jogo ficam em
  `data/raw/espn_shots/`, que o `.gitignore` exclui (ADR-0007). No repositório entram só agregados de cobertura e
  qualidade. Usar finalizações num modelo publicado exige, antes, ler os termos e uma decisão do 00 no catálogo.

## Endpoints (verificados em 2026-12-06)

| Endpoint | Uso |
|---|---|
| `site.api.espn.com/apis/site/v2/sports/soccer/bra.1/scoreboard?dates=<ano>&limit=500` | calendário inteiro da temporada numa requisição (380 eventos em 2024) |
| `.../bra.1/summary?event=<id>` | `boxscore.teams[].statistics` (`totalShots`, `shotsOnTarget`) e `rosters[].roster[].stats` (`SHOT`, `SOG` por atleta) |

## Tabela `team_shots` (uma linha por time e jogo)

| Coluna | Origem | Ausente |
|---|---|---|
| `event_id`, `side` (`home`/`away`), `espn_team_name` | `summary` | — |
| `club_id` | `ClubRegistry.resolve(espn_team_name)` pelo `data/reference/clubs.csv`; se faltar, `ESPN_ALIASES` (só com clube no cadastro) | nulo (nunca palpite) |
| `team_shots`, `team_shots_on_target` | `boxscore.teams[].statistics` | nulo, inclusive o 0 contradito pelos atletas |
| `team_zero_contradicted` | regra acima | `false` |
| `athlete_shots`, `athlete_shots_on_target` | soma de `SHOT`/`SOG` dos atletas | nulo se nenhum atleta traz a estatística |
| `score` | `header.competitions[0].competitors[].score` | nulo |
| `athlete_goals`, `athlete_own_goals` | soma de `G`/`OG` dos atletas (gol contra conta para o adversário) | nulo se nenhum atleta traz a estatística |

Duas leituras independentes permitem auditar uma pela outra. Na primeira partida conferida (evento 699353, 2024),
a soma por atleta deu 11 finalizações e o total do time deu 10. O H004 mede a concordância em todos os jogos.

**Zero gravado pela fonte.** Quando falta o boxscore, a ESPN grava `0` no total do time. Em 2022–2025, todo
`totalShots = 0` veio com finalizações na soma dos atletas: 84 times-jogo em 2025, de 42 jogos. O coletor
anula o total 0 quando a soma dos atletas é maior que 0 e marca `team_zero_contradicted = true`. Zero confirmado pelos
atletas continua 0.

**Identificador.** Jogo adiado ganha `event_id` novo na ESPN, e o evento antigo fica `STATUS_POSTPONED` (3 casos
em 2026). O vínculo estável é o `match_key` do AInda dá?.

**Ano.** `dates=<ano>` traz o ano civil: `dates=2021` inclui o fim da temporada 2020.

## Coleta

- Uma requisição por URL, com 1,2 s entre elas.
- Sem nova tentativa em recusa (403, DNS). No máximo uma nova tentativa em 408, 429 ou 5xx (AGENTS.md).
- Cada resposta é gravada com SHA-256 em `data/raw/espn_shots/raw/` e reaproveitada do disco. O log vai em
  `captures.csv`.
- Volume da medição: 5 temporadas completas (2022–2026), mais amostras de 20 jogos em 2013, 2016, 2019 e 2021.

## Nomes da ESPN (H004b)

- O scoreboard e o `summary` nem sempre escrevem o nome do mesmo jeito: "Athletico-PR" no scoreboard e "Athletico
  Paranaense" no `summary` (2022–2024 e 2026). Este último não está no cadastro nem em `ESPN_ALIASES`.
- O vínculo estável é o `match_key` do scoreboard. Proposta pendente: tirar o `club_id` de cada lado pelo `match_key`
  em vez do nome do `summary`.
