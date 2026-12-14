# Registro prospectivo: manifesto, pastas e gravação sem sobrescrita

- Decisão: [ADR-0018](../decisions/ADR-0018-registro-prospectivo-e-modelo-sombra.md), pendência 2 (Agente 04).
- Código: `src/brasileirao/storage/prospective_archive.py`; testes: `tests/unit/test_prospective_archive.py`.
- Regra de elegibilidade: `src/brasileirao/exports/round_eligibility.py`, fonte única usada pelo registro e pelo
  `track_record` (card [cerebro-operacao#185](https://github.com/VitorBSP/cerebro-operacao/issues/185), 2026-12-14).
- Consumidor: `src/brasileirao/exports/track_record.py`. O padrão continua sendo ler a loja SQLite
  (`export_track_record`); a leitura deste registro existe como alternativa (`export_track_record_from_archive`), e
  as duas dão o mesmo documento (testes de paridade em `tests/unit/test_track_record.py`).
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
2. se a pasta final já existe, levanta `ArchiveExistsError`, mesmo que o conteúdo seja idêntico. Se ela existe
   **vazia**, levanta `ArchiveEmptyDirectoryError` (subclasse de `ArchiveExistsError`), que pede a remoção manual;
3. escreve arquivos e manifesto numa pasta temporária irmã (`.tmp-<uuid>`), com `fsync`;
4. reserva o caminho final com `mkdir` exclusivo, que falha se qualquer coisa já estiver lá, inclusive uma pasta
   vazia criada depois do passo 2. Depois renomeia a temporária sobre a reserva vazia, que é dela (`rename` atômico no
   mesmo sistema de arquivos);
5. em qualquer falha, apaga a temporária e a reserva vazia. Uma gravação nunca fica pela metade. Se o processo morrer
   entre a reserva e a troca, sobra uma pasta vazia: o leitor a ignora e uma nova gravação no mesmo caminho a
   recusa com `ArchiveEmptyDirectoryError`.

### Pasta vazia no destino

A pasta temporária leva o nome do destino (`.tmp-<destino>-<uuid>`) e marca a reserva. Quando o destino existe vazio,
`ArchiveEmptyDirectoryError.in_progress` separa os dois casos:

| Caso | Como é reconhecido | `in_progress` | Mensagem |
|---|---|---|---|
| gravação em andamento | há `.tmp-<destino>-*` de outra gravação, mexida há menos de `RESERVATION_STALE_AFTER_SECONDS` (600 s) | `True` | "gravação em andamento … não remova a pasta" |
| pasta vazia esquecida | sem temporária ao lado, ou com temporária mais velha que o limite (processo que morreu) | `False` | "pasta vazia esquecida … remova-a à mão" |

A própria temporária de quem grava não conta. Os dois casos continuam sendo `ArchiveExistsError`.

Correção não sobrescreve: vira gravação nova com `supersedes` apontando para a anterior (ADR-0018).

## Leitura e elegibilidade por rodada

- `ProspectiveArchive.entries(competition, season, model_role="published")` lê os manifestos da temporada.
  - Ignora pastas `.tmp-*` e pastas de gravação vazias.
  - Confere se o manifesto está no caminho que ele mesmo descreve e recalcula o SHA-256 de cada arquivo.
  - Divergência, arquivo faltando ou pasta de gravação com arquivos e sem manifesto levantam `ArchiveIntegrityError`.
- A elegibilidade fica em `round_eligibility.py`, não neste módulo. `is_eligible` e `eligible_by_round` (importáveis
  daqui) e o `frozen_for_round` do `track_record` são a mesma função. As 3 regras, todas estritas:
  1. `reconstructed` é `false` (desconhecido fica de fora);
  2. `reference_date` é anterior ao dia do primeiro jogo da rodada;
  3. `generated_at` é anterior ao primeiro pontapé inicial da rodada. A comparação é entre instantes, em qualquer
     fuso: `2099-03-07T19:00-03:00` e `2099-03-07T22:00Z` são o mesmo instante, e gravar exatamente nele não vale.
     Instante sem fuso levanta `EligibilityError` em vez de ser interpretado. O registro exige fuso na gravação; a
     loja SQLite continua tratando `generated_at` sem fuso como UTC (snapshots antigos), antes de chegar à regra.

  Vale a última gravação elegível: maior `reference_date`, depois maior `generated_at`. Pontapé desconhecido conta
  como a meia-noite do dia do jogo em Brasília, a hipótese mais estrita.
- Os testes `test_changing_the_single_rule_changes_both_readers` e `test_reader_matches_the_track_record_choice`
  conferem que as duas escolhas não podem divergir.
- A rodada do manifesto é informativa; a escolha segue as datas, como no `track_record`. Assim, uma gravação feita
  para a rodada 7 que chegou atrasada pode valer para a rodada 8.

## Erros

Tudo o que o registro levanta herda de `ProspectiveArchiveError`. Os nomes antigos continuam valendo, então quem já
captura `ArchiveError` ou `ArchiveExistsError` não muda.

| Erro | Também é | Quando |
|---|---|---|
| `ArchiveError` | `ValueError` | manifesto que quebraria o contrato na gravação (nome de arquivo, papel, fuso, `reconstructed`) |
| `ArchiveManifestError` | `ArchiveError` | manifesto lido que não é JSON, não é objeto, tem campo faltando, sobrando ou de tipo errado, data inválida, sem fuso ou `schema_version` desconhecido; a mensagem cita o arquivo |
| `ArchiveIntegrityError` | `ArchiveError` | SHA-256 divergente, arquivo faltando, pasta de gravação com arquivos e sem manifesto |
| `ArchiveExistsError` | `FileExistsError` | o caminho da gravação já existe |
| `ArchiveEmptyDirectoryError` | `ArchiveExistsError` | o caminho existe como pasta vazia (resto de interrupção ou criação manual) |
| `ArchiveIOError` | `OSError` e `ArchiveError` | falha de disco ou de permissão ao gravar ou ler; `errno` preservado e a exceção original em `__cause__` |

O `track_record`, ao ler do registro, levanta `TrackRecordError` quando a gravação não tem `predictions.json` ou
quando o snapshot discorda do manifesto em temporada ou `reference_date`.

## Ressalvas da auditoria do PR #61

Fonte: auditoria do Agente 00 do PR #61, 2026-12-09. O texto foi recebido pela sessão do coordenador em 2026-12-14
(não há cópia dele no repositório):

2. Gravação simultânea: se duas gravações caírem no mesmo segundo, a segunda falha com uma mensagem confusa, em vez
   de "gravação já existe".
3. Manifesto com campo desconhecido: a leitura quebra com erro técnico do Python, e não com mensagem clara.
4. Regra de elegibilidade duplicada entre o arquivo e o `track_record`: unificar.

Como ficaram (card [cerebro-operacao#185](https://github.com/VitorBSP/cerebro-operacao/issues/185), PR #75):

- **2:** a segunda gravação recebe `ArchiveExistsError` ("gravação já existe"), seja na conferência inicial, seja na
  reserva com `mkdir` exclusivo. Se ela chegar enquanto a primeira só reservou a pasta (ainda vazia), o erro é
  `ArchiveEmptyDirectoryError` com `in_progress=True` e a mensagem "gravação em andamento … não remova a pasta"
  (resíduo corrigido em 2026-12-14, branch `fix/archive-reserva-em-andamento`). Veja "Pasta vazia no destino".
- **3:** resolvida com erro explícito. Um manifesto com campo novo **continua sendo recusado**, agora com
  `ArchiveManifestError` ("campos faltando … ou desconhecidos …"), que cita o arquivo. Aceitar campos novos exigiria
  subir o `schema_version`.
- **4:** a regra está só em `src/brasileirao/exports/round_eligibility.py` (seção "Leitura e elegibilidade por
  rodada").

## Limites conhecidos

- A biblioteca não guarda histórico do Git nem assina os arquivos. A imutabilidade contra exclusão depende do
  repositório privado e das regras de branch (pendência 3).
- O `track_record` publicado ainda lê a loja SQLite. Ligar o `export_track_record_from_archive` ao `publish-site.yml`
  depende da pendência 3 (repositório privado) e da decisão do Agente 00.
- A reserva com `mkdir` exclusivo vale para um sistema de arquivos local. Em pasta de rede sem semântica POSIX, a
  garantia não foi testada.
