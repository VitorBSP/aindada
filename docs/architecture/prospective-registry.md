# Registro prospectivo: manifesto, pastas e gravação sem sobrescrita

- Decisão: [ADR-0018](../decisions/ADR-0018-registro-prospectivo-e-modelo-sombra.md), pendência 2 (Agente 04).
- Código: `src/brasileirao/storage/prospective_archive.py`; testes: `tests/unit/test_prospective_archive.py`.
- Consumidor futuro: `src/brasileirao/exports/track_record.py`. Ele usa as mesmas 3 regras de elegibilidade e hoje
  ainda lê a loja SQLite.
- Fora deste passo (pendência 3, Agente 07, depende do dono): o repositório privado, o token restrito, o passo no
  `publish-site.yml` e o ensaio. A biblioteca grava em qualquer pasta local; quem a liga ao repositório privado é o
  workflow.

## Layout de pastas

```
{competition}/{season}/round-{round:02d}/{generated_at:%Y%m%dT%H%M%SZ}-{model_role}-{kind}/
    manifest.json
    <arquivos exportados, exatamente como publicados>
```

Exemplo: `serie-a/2026/round-07/20260510T094512Z-published-official/`.

| Campo do caminho | Valores |
|---|---|
| `competition` | slug minúsculo (`serie-a`, `serie-b`, `premier-league` …) |
| `round` | rodada que a gravação antecede (inteiro ≥ 1) |
| `generated_at` | horário da execução, em UTC, com resolução de segundos |
| `model_role` | `published` (o que foi ao ar) ou `shadow` (modelo sombra, nunca exibido) |
| `kind` | `official` (gravação da rodada) ou `daily` (opcional, ADR-0018) |

Cada gravação é uma pasta nova. Duas gravações no mesmo segundo, com o mesmo papel e o mesmo tipo, colidem: a segunda
é recusada.

## Manifesto (`manifest.json`, `schema_version` 1.0)

| Campo | Tipo | Obrigatório | Observação |
|---|---|---|---|
| `schema_version` | texto | sim | `"1.0"`; o leitor recusa outro valor |
| `competition` | texto | sim | igual ao do caminho |
| `season` | inteiro | sim | |
| `round` | inteiro | sim | |
| `reference_date` | data ISO | sim | data de referência do snapshot |
| `generated_at` | data e hora ISO, UTC (`Z`) | sim | horário com fuso é convertido para UTC; sem fuso, a gravação é recusada |
| `model_version` | texto | sim | |
| `data_version` | texto | sim | |
| `seed` | inteiro | sim | |
| `files` | objeto nome → SHA-256 | sim | um item por arquivo gravado (sem o próprio manifesto) |
| `reconstructed` | `false` | sim | o registro só aceita `false`; o leitor recusa manifesto sem `false` explícito |
| `model_role` | texto | sim (padrão `published`) | |
| `kind` | texto | sim (padrão `official`) | |
| `n_simulations` | inteiro ou nulo | não | |
| `input_hashes` | objeto nome → SHA-256 | não | dados de entrada (gold, configuração) |
| `code_commit` | texto ou nulo | não | |
| `run_id` | texto ou nulo | não | ID da execução do Actions |
| `supersedes` | texto ou nulo | não | caminho relativo da gravação que esta corrige |

Nomes de arquivo aceitos: letras, dígitos, `.`, `_` e `-`, sem pasta, sem começar com ponto e diferentes de
`manifest.json`.

## Gravação

`ProspectiveArchive(root).record(files, competition=…, season=…, round_number=…, reference_date=…, generated_at=…,
model_version=…, data_version=…, seed=…, **opcionais)`:

1. calcula o SHA-256 de cada arquivo e valida o manifesto;
2. se a pasta final já existe, levanta `ArchiveExistsError`, mesmo que o conteúdo seja idêntico;
3. escreve arquivos e manifesto numa pasta temporária irmã (`.tmp-<uuid>`), com `fsync`;
4. confere de novo se a pasta final existe e renomeia a temporária para a final (`rename` atômico no mesmo sistema de
   arquivos);
5. em qualquer falha, apaga a temporária. Uma gravação nunca fica pela metade.

Correção não sobrescreve: vira gravação nova com `supersedes` apontando para a anterior (ADR-0018).

## Leitura e elegibilidade por rodada

- `ProspectiveArchive.entries(competition, season, model_role="published")` lê os manifestos da temporada. Ignora
  pastas `.tmp-*`, confere se o manifesto está no caminho que ele mesmo descreve e recalcula o SHA-256 de cada
  arquivo. Divergência ou arquivo faltando levanta `ArchiveIntegrityError`.
- `eligible_by_round(entries, schedules)` aplica as 3 regras do `track_record` a cada rodada (`RoundSchedule` de
  `round_schedules`):
  1. `reconstructed` é `false`;
  2. `reference_date` é anterior ao dia do primeiro jogo da rodada;
  3. `generated_at` é anterior ao primeiro pontapé inicial da rodada.

  Vale a última gravação elegível (maior `reference_date`, depois maior `generated_at`), como em `frozen_for_round`.
  O teste `test_reader_matches_the_track_record_choice` confere que as duas escolhas coincidem.
- A rodada do manifesto é informativa; a escolha segue as datas, como no `track_record`. Assim, uma gravação feita
  para a rodada 7 que chegou atrasada pode valer para a rodada 8.

## Limites conhecidos

- O `rename` não recusa uma pasta final vazia criada entre a conferência e a troca. Isso só acontece por
  interferência manual, porque uma gravação nunca deixa pasta vazia.
- A biblioteca não guarda histórico do Git nem assina os arquivos. A imutabilidade contra exclusão depende do
  repositório privado e das regras de branch (pendência 3).
- O `track_record` ainda lê os snapshots da loja SQLite. Trocar a fonte para este registro é uma mudança posterior,
  fora deste passo.
