# Exportador de probabilidades pré-jogo (`export-match-priors`)

Contrato inicial da futura **Base Global de Partidas & Probabilidades** (multi-campeonatos, 2010+). Hoje cobre só a
Série A (`--competition serie_a`). Somente leitura: não escreve em `data/`, no banco nem nos snapshots.

```bash
python -m brasileirao.cli export-match-priors --competition serie_a --seasons 2024,2025,2026 \
  --output exports/match_priors_serie_a_2024_2026.parquet [--csv]
```

Gera `match_priors_serie_a_2024_2026.parquet` (e `.csv` com `--csv`) e
`match_priors_serie_a_2024_2026.manifest.json` ao lado. Requer `pip install -e ".[export]"` (pyarrow) e a ingestão
feita (`data/gold/matches_model.csv`, `data/silver/sources.json`). Sai com código 1 se qualquer regra abaixo falhar.

## Regra point-in-time (zero leakage)

- A previsão da rodada **R** usa só partidas **encerradas com data (Brasília) anterior ao primeiro jogo da rodada R**.
  Resultado de jogo posterior é apagado antes de chegar ao motor (`point_in_time_view`); o calendário (quem joga com
  quem) é público antes da temporada e fica.
- O modelo de gols (regressões, ρ de Dixon-Coles, dispersão) treina **só com temporadas anteriores à da partida**
  (janela e primeira temporada de `ModelTrainingConfig`: 10 temporadas, a partir de 2006), com os ratings de cada
  jogo já calculados antes dele. Os ratings (Elo e ataque/defesa) aquecem com todo o histórico da base (2003+).
- Jogo remarcado para depois do início da rodada vale com a informação do início da rodada, não da data nova.
- Além do corte por data, a rodada **R** ignora toda partida da mesma temporada com rodada **≥ R** (`round_view`),
  mesmo que tenha sido antecipada para antes do corte. Sem isso, um jogo adiantado de rodada futura entrava nos
  ratings de R. Na v1.0 isso deu 30 linhas com `as_of_round >= round` (10 em cada uma das R34, R35 e R36/2025),
  apontadas pelo MitaAI (card #61) e recontadas no parquet v1.0 em 2026-12-05.
- `as_of_round`: maior rodada da temporada entre as partidas usadas, sempre **menor que `round`** (0 = nenhuma da
  temporada, como na rodada 1).
- Mesmo motor dos snapshots (`RatingEngine`, `GoalsModel`, `data/gold/model_config.json`,
  `config.MODEL_VERSION`). Determinístico: não há sorteio, então não há semente (`seed: null` no manifesto).

## Schema (1 linha por partida)

`competition_id` (`brasileirao_serie_a`), `season`, `round`, `match_id` (`<temporada>-<home_club_id>-<away_club_id>`),
`kickoff_utc` (ISO 8601 UTC só com horário confirmado na fonte; senão nulo), `status` (`finished`, `scheduled`,
`postponed`), `home_club_id|name|short` e `away_club_id|name|short` (de `data/reference/clubs.csv`),
`home_score`, `away_score` (nulos fora de `finished`; nunca 0 x 0), `home_win_probability`, `draw_probability`,
`away_win_probability` (somam 1), `home_expected_goals`, `away_expected_goals` (λ pré-jogo), `home_clean_sheet_probability`
(= P(gols do visitante = 0)), `away_clean_sheet_probability` (= P(gols do mandante = 0)), `over_1_5_probability`,
`over_2_5_probability`, `under_2_5_probability` (= 1 − over 2,5), `model_version`, `as_of_round`,
`simulated_cutoff_date` (dia anterior ao primeiro jogo da rodada, Brasília), `availability_status`,
`prediction_generated_at_utc` e `first_available_at_utc`. As probabilidades de mercado saem da matriz de placares
(0 a 10 gols, normalizada) do mesmo modelo.

**Schema 1.3 (2026-12-05, cards #71 e #96, notebook `notebooks/hipoteses/H001_*.ipynb`).**
`availability_status` é `historical_reconstruction` em toda linha deste exportador: ele recalcula, não congela.
`pre_close` fica reservado para previsões gravadas antes do jogo (ADR-0018) e exige `first_available_at_utc`; a
validação recusa `pre_close` sem esse instante e reconstrução com ele preenchido.

## Validações (falham a exportação)

Colunas do schema; `match_id` único; `as_of_round < round` em toda linha; zero NaN em probabilidades e lambdas;
probabilidades em [0, 1]; resultado soma 1 (tolerância 1e-9); over 2,5 + under 2,5 = 1 e over 2,5 ≤ over 1,5; placar
nulo se e só se não `finished`; contagem por temporada (padrão 380; `--expected-matches-per-season 0` desliga); fonte do gold igual à composição
(`check_g1_gold_sources`: 2024–2025 `adaoduque_kaggle` v18, 2026 `football_data_org`).

## Manifesto

Fontes (versão, origem, licença, usos permitidos, atribuição, SHA-256 do manifesto raw), SHA-256 do gold, de
`clubs.csv`, de `model_config.json` e dos arquivos gerados, modelo e parâmetros, regra point-in-time, commit do
código, data de geração e o resumo de validação (com contagem por `availability_status`). Desde o schema 1.3:

- `frozen_parameters_provenance`: versão do modelo, temporadas de escolha e de teste, regra de seleção, variáveis,
  data do backtest e SHA-256 de `model_config.json` e `backtest_report.json`. Sem `backtest_report.json` ao lado do
  `model_config.json`, a exportação falha.
- `eligible_cut_assessment`: por temporada e rodada, `verified_capture_before_cutoff` só se toda fonte da
  composição tiver `retrieved_at` até o fim do dia do corte em Brasília; senão `unverified_capture_after_cutoff`
  (ou `unverified_no_capture_record`). Sem estimativa para dataset pós-temporada. `strict_gate_eligible_cuts`
  resume o gate estrito.

## Imutabilidade

A exportação recusa escrever se o parquet, o manifesto ou o CSV já existirem. Entrega nova é arquivo novo.

## Licença e uso

Os dados de partida são de terceiros (Adão Duque v18, GPL-2 declarada; football-data.org, sem redistribuição). O export
é **uso local/protótipo** do dono do produto e **não é redistribuível** sem ADR (ADR-0008); `exports/` está no
`.gitignore` (linha a linha de fonte restrita, ADR-0007). Ao exibir, manter a atribuição de cada fonte (no manifesto).

## Limitações

- Só Série A. Outras competições entram quando tiverem fonte, regras e `competition_id` registrados.
- Histórico anterior a 2010 aquece os ratings; o export em si cobre só as temporadas pedidas.
- Previsão de rodadas futuras usa o que já está encerrado hoje; muda quando a rodada anterior termina.

## Pacote de evidência versionado da ponte (card #139)

Gerador e verificador das entregas para o MitaAI (`duckai-match-priors`). **Não mudam o schema**: a tabela do pacote
é exatamente a saída do `export-match-priors` (as mesmas colunas, na mesma ordem), com as linhas ordenadas por `match_id`.
Código: `src/brasileirao/exports/evidence.py` (empacotar, verificar, comparar) e `src/brasileirao/exports/bridge_package.py`
(gerador do `match_priors`).

```bash
# gera <raiz>/packages/<package_id>/match_priors.parquet + manifest.json (imutável)
python -m brasileirao.cli export-evidence-package --seasons 2026 --root ponte --scope r38
# regera e compara com a entrega anterior (o resultado vai para o manifesto do pacote novo)
python -m brasileirao.cli export-evidence-package --seasons 2026 --root ponte --scope r38 \
  --reference ponte/packages/<package_id_anterior>
# compara dois pacotes quaisquer e confere um pacote contra o próprio manifesto
python -m brasileirao.cli compare-evidence --reference ponte/packages/<a> --candidate ponte/packages/<b>
python -m brasileirao.cli verify-evidence --package ponte/packages/<a>
```

- **`package_id`**: `aindada_match_priors_<competition_id>_<temporada(s)>_<escopo>_<AAAAMMDDTHHMMSSZ>` (contrato da
  ponte, v0), ou `--package-id`.
- **Imutável**: se a pasta do pacote já existe, o comando falha antes de escrever. A gravação acontece numa pasta
  temporária, que só é renomeada para o pacote no fim; uma falha não deixa pacote pela metade.
- **Mesmas regras do exportador**: checagem de fontes (`check_sources`, só com composição de publicação), validações
  e o manifesto de proveniência do exportador (`export_manifest`: fontes, licença, SHA-256 do gold, do
  `model_config.json` e de `clubs.csv`, modelo e commit).
- **Manifesto do pacote**: `evidence_format_version`, `package_id`, `schema_version` do exportador, `created_at`,
  `environment` (versões de Python, pandas e pyarrow, das quais os bytes do Parquet dependem), `comparison_policy`,
  `generator` (comando e commit), `supersedes`, `comparison_with_reference` e, por tabela, linhas, chaves, colunas e
  tipos e o SHA-256 do arquivo.

### Comparação por tolerância

O SHA-256 dos bytes muda com ruído de ponto flutuante (por exemplo, o motor recalculado em outra máquina) sem mudar
nenhuma probabilidade. A comparação alinha as linhas pela chave e classifica:

| Status | Quando | Código de saída |
|---|---|---|
| `identical` | mesmos valores (ou mesmo SHA-256) | 0 |
| `numeric_noise` | só colunas de ponto flutuante diferem, todas com diferença absoluta ≤ `--noise-tolerance` (padrão 1e-11) | 0 |
| `drift` | alguma diferença acima da tolerância, ou valor não numérico mudou (texto, inteiro, nulo ↔ valor, por exemplo placar nulo que vira 0) | 2 |
| `structural` | linhas, chaves, colunas, ordem das colunas ou tipos diferentes; tabela ausente | 2 |

O relatório traz a maior diferença por coluna e quantos valores passam da tolerância de ruído e de 1e-9
(`drift_report_tolerance`, a tolerância de soma do exportador).

### Limitações

- As entregas v1.1 e v1.2 já enviadas não foram regeradas com este comando. O schema 1.3 (`availability_status`,
  corte por linha, parâmetros congelados) ainda não está na `main`, e os arquivos das duas entregas ficam no
  repositório do MitaAI. Depois que o 1.3 entrar, o mesmo comando empacota a saída nova sem mudança. A comparação com
  a v1.2 precisa do pacote dela no formato acima (ou da tabela e de `--reference` apontando para ele).
- O gerador cobre a tabela `match_priors`. As tabelas `matches`, `match_predictions` e `fit_inputs` do contrato v0 da
  ponte entram quando o schema delas for fixado. O módulo `evidence` já empacota e compara qualquer tabela com chave.
