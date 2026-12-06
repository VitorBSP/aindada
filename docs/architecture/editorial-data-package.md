# Pacote Dados & Licença Editorial/B2B (card #86)

Agente 00, com 01 (licença), 04 (export) e 07 (hospedagem). Rascunho de 2026-12-06.
Código: `src/brasileirao/exports/editorial_package.py`. Testes: `tests/unit/test_editorial_package.py`.

**Isto não é parecer jurídico.** O texto das licenças, os preços e a escolha da licença do plano gratuito dependem de
decisão do dono. Até essa decisão, o manifesto grava `license = "pending_owner_decision"`. Nenhum pacote é publicado
antes do aceite do 00 e do 06.

## Para quem

O pacote atende quatro públicos:

- criadores de conteúdo (vídeo, podcast, redes);
- newsletters;
- imprensa;
- parceiros B2B que querem os números do AInda dá? num formato estável, em vez de copiar da interface.

## Princípio: só números próprios (ADR-0008)

O pacote leva **apenas o que o modelo calcula**. Nunca leva os dados de terceiros que alimentam o modelo.

| Entra | Não entra (nunca) |
|---|---|
| Probabilidades de título, G4, rebaixamento, posição final e 1X2 dos jogos que faltam | Placares, tabela observada (pontos, vitórias, gols, saldo), cartões |
| Pontos esperados e intervalo de 90% | Datas e horários de jogos, identificadores de fonte (`source_match_id`, `match_id`) |
| Gols esperados e placar mais provável **previstos** | Distribuição completa de placares do simulador (`score_probabilities`) |
| Ratings Elo, de ataque e de defesa | Dados brutos ou normalizados de qualquer fonte (Adão Duque, football-data.org, ESPN, CBF) |
| Vagas continentais como **faixa** (mínimo e máximo entre cenários) | Probabilidade única para vaga que depende de torneio externo não resolvido |

Por que essa fronteira:

- A Decisão 3 do ADR-0008 proíbe redistribuir em lote dados de terceiros sem um ADR próprio.
- A cláusula 9.1 do football-data.org vale para o que o site referencia. Copiar placares para um arquivo de terceiros
  tornaria uma retirada impossível.
- Placar é fato, mas a compilação pode ser protegida. Probabilidade do modelo é obra própria do AInda dá?.

O jogo é identificado pelo `match_key` da ponte (`brasileirao_serie_a:<temporada>:<mandante>:<visitante>`) e pela
rodada. Não leva data nem horário. Quem publica consulta a tabela oficial da CBF.

**Decisão pendente do 00:** incluir ou não a data do jogo. Ela é um fato público da tabela da CBF, mas no pipeline vem
do football-data.org. A resposta conservadora, adotada no código, é não incluir.

## Camadas

| | Plano gratuito com atribuição (`free_attribution`) | Licença editorial/B2B (`editorial_license`) |
|---|---|---|
| Tabelas | `team_summary` | `team_summary`, `team_detail` (posição 1–20, ratings, gols esperados), `match_probabilities` |
| Atribuição | obrigatória, texto do manifesto | obrigatória, a mesma |
| Uso comercial | a decidir. Proposta: permitido em conteúdo editorial, vedada a revenda do arquivo | conforme contrato |
| Licença | proposta: CC BY 4.0 só sobre os números próprios (**pendente**) | contrato próprio (**pendente**) |
| Entrega | arquivo público estático | URL estática não listada ou envio direto (ver Hospedagem) |
| Edições | a cada snapshot publicado | idem, com histórico |

A atribuição tem duas partes, ambas no manifesto:

- `attribution.product`: "Probabilidades: AInda dá? (modelo próprio)."
- `attribution.upstream`: o texto **exato** de atribuição de cada fonte `licensed_with_attribution` usada pelo
  snapshot. É a mesma regra do gate G4. O pacote não carrega dados dessas fontes, mas os números derivam delas.

## Formato

Cada edição ocupa uma pasta, que é **imutável**: o gravador recusa sobrescrever.

```text
<raiz>/<temporada>/<data_da_edicao>/<camada>/
  manifest.json
  team_summary.csv   team_summary.json
  team_detail.csv    team_detail.json          (só editorial_license)
  match_probabilities.csv  match_probabilities.json   (só editorial_license)
```

- **CSV:** UTF-8, cabeçalho na primeira linha, `\n`, vazio para nulo (nunca 0).
- **JSON:** lista de objetos com as mesmas colunas, chaves ordenadas.
- **Arredondamento:** probabilidades com 4 casas, métricas com 2.
- `manifest.json` traz:
  - `package_schema_version` (hoje `0.1`), `product`, `tier` e `license`;
  - `edition_date`, que é a `reference_date` do snapshot, e `generated_at`;
  - `season`, `model_version`, `data_version`, `seed` e `n_simulations`, para reprodutibilidade;
  - `is_synthetic`;
  - `attribution_required` e `attribution`;
  - `limitations`: texto fixo, em que as faixas continentais são condicionais e o pacote não traz placares;
  - `files[]`: `path`, `sha256`, `bytes` e `rows` de cada arquivo.

### Colunas

`team_summary` tem as colunas abaixo:

- `club_id` e `club_name`;
- `expected_points`, `points_interval_90_low` e `points_interval_90_high`;
- `expected_position`;
- `title_probability`, `top4_probability` e `relegation_probability`;
- `libertadores_probability_min` e `libertadores_probability_max`;
- `sudamericana_probability_min` e `sudamericana_probability_max`.

`team_detail` tem estas:

- `club_id`;
- `expected_goals_for` e `expected_goals_against`;
- `elo_rating`, `attack_rating` e `defense_rating`;
- de `position_01_probability` a `position_20_probability`.

`match_probabilities` tem só jogos `scheduled`, com estas colunas:

- `match_key` e `round`;
- `home_club_id` e `away_club_id`;
- `home_win_probability`, `draw_probability` e `away_win_probability`;
- `home_expected_goals` e `away_expected_goals`;
- `three_plus_goals_probability`;
- `most_likely_score` e `most_likely_score_probability`.

## Gerador e validador

- `build_package(snapshot, tier)` recusa o snapshot em três casos:
  - `license_status` fora de `verified_open` ou `licensed_with_attribution`;
  - fonte `licensed_with_attribution` sem texto de atribuição;
  - snapshot sintético, salvo nos testes.
- `validate_package(package)` usa **lista branca**: cada arquivo só pode ter as colunas da sua tabela. Por
  redundância, também reprova os casos abaixo:
  - qualquer coluna de `FORBIDDEN_FIELDS` (placares, tabela, horários, ids de fonte);
  - tabela fora da camada;
  - SHA-256 divergente;
  - arquivo não listado no manifesto;
  - manifesto sem atribuição, sem data da edição ou sem limitações.
- `write_package` valida antes de gravar. Recusa pacote sintético e edição já existente.

Os testes cobrem:

- placar injetado reprovado;
- coluna nova fora da lista branca reprovada;
- hash adulterado reprovado;
- tabela editorial dentro do plano gratuito reprovada;
- licença não publicável recusada;
- atribuição ausente recusada;
- jogo encerrado sem vazar placar;
- faixas continentais;
- imutabilidade.

## Hospedagem (custo zero)

Os arquivos são estáticos e pequenos: em torno de 20 linhas por tabela, menos de 50 KB por edição. Por isso cabem em:

- **GitHub Pages**: a pasta do plano gratuito entra no artefato do site, ao lado do export atual. O gate G5 do ADR-0008
  hoje só aceita o site e os 6 JSON do export. Incluir o pacote exige o 07 estender o G5, com aceite do 06, para
  permitir só `editorial/**` validado por `validate_package`.
- **Cloudflare R2** (camada gratuita): bucket público para o plano gratuito; para a licença editorial, URLs pré-assinadas
  ou um bucket separado. As credenciais ficam só em segredo do Actions (mesmas regras da cláusula 6.1 do ADR-0008).
  Os limites gratuitos do R2 são **[não verificado]** nesta data.

Nada disso foi configurado. O workflow é do 07 e vem depois da decisão de licença.

## Pendências do dono

1. Licença do plano gratuito (a proposta é CC BY 4.0 sobre os números próprios) e termos da licença editorial/B2B.
2. Se a data do jogo entra em `match_probabilities`.
3. Se a licença editorial tem preço e contrato, ou só registro de uso.
4. Leitura jurídica da fronteira "número próprio × dado de terceiro", em particular se ratings e gols esperados
   derivados de placares licenciados podem ser relicenciados. Hoje o projeto assume que sim, por serem obra própria
   derivada. Essa premissa vem da Decisão 1 do ADR-0008 e da definição de `public_display_derived`.

## Próximos responsáveis

- **00:** aceitar ou ajustar este desenho e as pendências 2 e 4.
- **06:** auditar a lista branca e os testes.
- **07:** estender o G5 e a hospedagem, só depois do aceite.
- **08:** texto da página de licença e da atribuição.
- **05:** página de download, se aprovada.
