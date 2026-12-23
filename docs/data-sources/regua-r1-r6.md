# Régua comum: inventário de R1 (fonte) e R6 (registro) por competição

- Pedido: ADR-0023, Onda 1, item 3 (Agente 01). A tabela do ADR é atualizada pelo Agente 00; este arquivo só traz a
  evidência.
- Data: 2026-12-23, na `main` em `e271f68`. Só leitura do repositório: sem coleta e sem requisição às fontes.
- Convenção: `arquivo:linha` é relativo à raiz do repositório. "Verificado" quer dizer lido no código ou no catálogo
  nesta data. Nada aqui é afirmação sobre termo de uso que não esteja no catálogo.

## Critérios (ADR-0023, seção 1)

- **R1 Fonte**: licença registrada em [`catalog.md`](catalog.md) e proveniência no manifesto de ingestão (URL, versão,
  data, hash).
- **R6 Registro**: gravação oficial por rodada no registro prospectivo do
  [ADR-0018](../decisions/ADR-0018-registro-prospectivo-e-modelo-sombra.md).

## Como a proveniência é gravada (vale para todas as competições)

- Cada ingestão grava um `manifest.json` com `source_name`, `origin` (URL), `version`, `retrieved_at`, `files` (SHA-256
  por arquivo), `license_status`, `allowed_uses` e `attribution` (`src/brasileirao/contracts.py:136-151`). O contrato
  recusa uso público sem licença verificada ou com atribuição (`src/brasileirao/contracts.py:154-158`).
- Os arquivos são conferidos contra o manifesto antes da composição (`verify_files`: Série B
  `src/brasileirao/serie_b/ingest.py:347`, `:364` e `:380`; ligas `src/brasileirao/leagues/ingest.py:208` e `:220`;
  Champions `src/brasileirao/europe/ingest.py:119`). Os históricos do openfootball também são conferidos contra o
  SHA-256 fixado no repositório (`data/reference/*_source_pins.json`).
- A composição de cada competição grava um `sources.json` no silver com fonte, versão, data e licença. Só a da
  Série A guarda também o caminho e o SHA-256 do manifesto (`src/brasileirao/data_pipeline/composition.py:111-112`).
  As outras guardam só fonte, origem, versão, data e licença (`src/brasileirao/serie_b/ingest.py:418-428`,
  `src/brasileirao/leagues/ingest.py:189-200`, `src/brasileirao/europe/ingest.py:278-289`).
- **Os manifestos não são guardados.** O `publish-site` reconstrói tudo num runner efêmero, sem cache nem artefato de
  dados (`.github/workflows/publish-site.yml:3-5`). O manifesto existe durante a execução e some com ela. Do lado de
  fora fica só o que o log do job imprime (por exemplo, o evento `raw_ingested` da Série A, com o SHA-256 de cada
  arquivo).

## Tabela

| Competição | R1 | R6 | Evidência | Lacuna |
|---|---|---|---|---|
| Série A | **Resultados**: 2003–2025 do `adaoduque_kaggle` v18 (`licensed_with_attribution`, GPL-2 declarada, lida em 2026-10-27) e 2026 do `football_data_org` (`licensed_with_attribution`, termos lidos em 2026-10-27). **Calendário**: `football_data_org`. **Ao vivo**: ESPN como principal (`proprietaria-uso-nao-comercial`, decisão do dono de 2026-12-02, termos `[não lido]`), com o football-data.org de reserva. Manifesto com hash por arquivo e hash do manifesto na composição | Gravador pronto e testado, **sem gravação oficial**. `record-prospective` existe (`src/brasileirao/cli.py:191` e `:641-646`) e grava só `serie-a` (`src/brasileirao/prospective_run.py:39`), mas nenhum workflow o chama | catálogo `docs/data-sources/catalog.md:18`, `:19`, `:24` e `:98`; pins `data/reference/source_pins.json`; ao vivo `scripts/update_live_scores.py:89`; registro `docs/architecture/prospective-registry.md:10-11` | R1: manifesto não persistido fora do job. R6: falta o repositório privado, o token e o passo no `publish-site.yml` (ADR-0018, pendência 3 do 07) |
| Série B | **Resultados**: 2025 e 2026 da Wikipédia em português (`wikipedia_pt`, CC BY-SA 4.0, rodapé conferido em 2026-10-29) e 2018–2024 do `openfootball` (CC0-1.0 declarada, procedência não informada, risco aceito). **Calendário de 2026**: ordem imputada (ADR-0010, Decisão 1); o football-data.org devolve 403 para `BSB`. **Ao vivo**: não há | **Não há.** O gravador só aceita `serie-a` (`src/brasileirao/prospective_run.py:39`) | catálogo `docs/data-sources/catalog.md:298`, `:299`, `:301-305` e `:315`; pins `data/reference/serie_b_source_pins.json` | R1: a composição não guarda hash do manifesto; data e rodada de 2026 imputadas; manifesto não persistido. R6: sem gravação e sem suporte a outra competição no `prospective_run` |
| Premier League | **Resultados**: histórico do `openfootball/england` no commit `9ee7a0c35180` (CC0-1.0 declarada, procedência não informada, risco aceito) e 2026/27 do `football_data_org` `PL` (mesma licença da Série A). **Calendário**: `football_data_org`. **Ao vivo**: ESPN `eng.1` no gravador (`scripts/update_live_scores.py:61-62` e `:89`), mesma licença da linha da ESPN | **Não há** | catálogo `docs/data-sources/catalog.md:321-329` e `:24`; pins `data/reference/league_source_pins.json` | R1: composição sem hash do manifesto; manifesto não persistido; a captura ao vivo das ligas depende de disparo manual (ADR-0023, nota do R9). R6: sem gravação |
| LaLiga | Igual à Premier League, com `openfootball/espana` no commit `80035a93dd49`, `football_data_org` `PD` e ESPN `esp.1` | **Não há** | catálogo `docs/data-sources/catalog.md:321-329` e `:24`; pins `data/reference/league_source_pins.json` | Iguais às da Premier League |
| Champions League | **Resultados**: histórico do `openfootball` (deutschland, italy, europe, champions-league, england e espana, CC0 declarada; 48 arquivos de 2021/22 a 2025/26) e temporada corrente do `football_data_org` `CL` (mesma licença da Série A). **Calendário**: `football_data_org`. **Ao vivo**: não há na página | **Não há** | catálogo `docs/data-sources/catalog.md:331-341`; pins `data/reference/europe_source_pins.json` | R1: a seção da Champions no catálogo não tem a tabela de licença por fonte das outras (status lido por referência às seções do openfootball e do football-data.org); composição sem hash do manifesto; manifesto não persistido. R6: sem gravação |

## R6: o que foi verificado

- O código do registro existe: `src/brasileirao/storage/prospective_archive.py` (layout
  `{competition}/{season}/round-NN/...`, sem sobrescrita) e o comando `record-prospective`
  (`src/brasileirao/cli.py:641-646`). Entraram nos PRs #61 (`641f0b9c`) e #69 (`6a240266`)
  (`docs/project/status.md:5339` e `:5343`).
- Nenhum workflow chama `record-prospective`: a busca em `.github/`, `infrastructure/` e `scripts/` não encontra o
  comando.
- O contrato diz que ligar o gravador ao repositório privado é a pendência 3 do Agente 07 e depende do dono
  (`docs/architecture/prospective-registry.md:10-11`).
- Nenhum repositório com o registro aparece entre os que esta sessão consegue listar. Isso não prova que ele não
  exista. Se existir, a leitura está **bloqueada**: desbloqueia o dono informar o repositório e dar acesso de leitura a
  esta sessão.

## Resumo para a tabela do ADR-0023 (sugestão; quem decide a cor é o Agente 00)

- R1: a licença está registrada no catálogo para todas as fontes de publicação das 5 competições. A proveniência existe
  no manifesto de cada execução, mas não é guardada depois do job. Só a Série A liga a composição ao hash do manifesto.
- R6: nenhuma competição tem gravação oficial por rodada. A Série A tem o gravador pronto. As outras quatro não têm
  suporte no `prospective_run`.
