# Acerto rodada a rodada (track record) — contrato de exibição

Card `VitorBSP/cerebro-operacao#82`. A página pública **Calibração e desempenho do modelo** (`#/desempenho`,
`apps/web/assets/track-record.js`) já tem o lugar do acerto rodada a rodada da temporada 2027. Ela lê
`data/api/models/track-record.json` (ou `/api/models/track-record`) **quando o arquivo existir**. Sem arquivo, a página
mostra um estado vazio explícito ("Ainda não há rodadas de 2027 avaliadas") e nunca preenche zero.

Produtor: `src/brasileirao/exports/track_record.py`, chamado por `brasileirao export-web` (testes em
`tests/unit/test_track_record.py`).

## Formato esperado

```json
{
  "schema_version": "1.1",
  "season": 2027,
  "model_version": "cmp-elo-ad-0.3.0",
  "generated_at": "2027-02-02T10:00:00+00:00",
  "rounds": [
    {
      "round": 1,
      "reference_date": "2027-02-01",
      "partial": false,
      "n_matches": 10,
      "log_loss": 1.01,
      "brier": 0.60,
      "hit_rate": 0.5,
      "baseline_log_loss": 1.06,
      "baseline_brier": 0.64,
      "baseline_hit_rate": 0.45
    }
  ]
}
```

- `log_loss` e `brier`: mesmas definições de `src/brasileirao/prediction/metrics.py` (1X2, Brier somado nos três
  desfechos), sobre os jogos encerrados da rodada.
- `baseline_*`: taxa-base (frequências 1X2 das temporadas de treino), como em `metrics.json`.
- `hit_rate` (1.1): fração dos jogos avaliados em que o desfecho mais provável aconteceu. Em caso de empate de
  probabilidades, vale a ordem mandante, empate, visitante. `baseline_hit_rate` é o mesmo cálculo com a taxa-base,
  que sempre aponta o desfecho mais frequente. A 1.1 só acrescenta campos: um leitor da 1.0 continua válido, e a
  página ainda não mostra esses dois.
- Campo ausente é mostrado como "–". Rodada com `n_matches` 0 ou ausente não aparece. Arquivo de outra temporada é
  tratado como ausente.

## Regras de produção (para quem implementar, Agentes 02, 04 e 06)

- Só probabilidades **publicadas antes do jogo** (snapshot congelado pré-rodada); nunca as recalculadas depois com o
  modelo atual (a revisão de `rounds.json` não serve para isso).
- Sem vazamento: o snapshot avaliado tem `reference_date` anterior ao início dos jogos avaliados.
- Jogo sem placar continua `scheduled` e fica fora da conta; nada de 0 x 0 no lugar de placar desconhecido.
- Gerado no CI a partir dos snapshots arquivados, com versão de modelo e de dados registradas.

## Como o produtor aplica as regras

- **Snapshot da rodada.** É o último snapshot publicável da temporada que cumpre três condições:
  - `reconstructed` gravado como falso. Se for desconhecido, fica de fora;
  - `reference_date` anterior ao dia do primeiro jogo da rodada;
  - `generated_at` anterior ao primeiro pontapé inicial. Sem horário confirmado, vale o começo do dia em Brasília.
- **Jogo remarcado.** Continua avaliado com o snapshot de antes da rodada original.
- **Jogos que entram.** Só os `finished` com placar e com probabilidade no snapshot.
- **Rodada parcial.** A rodada que ainda tem jogo sem placar, ou sem previsão, sai com `partial: true`.
- **Rodada sem jogo avaliado.** Não entra.
- **Sem nenhuma rodada avaliada.** Vale para a entressafra e para o período antes do registro do ADR-0018. Nesse
  caso o arquivo não é escrito, e um arquivo antigo é removido.
- **Troca de versão.** `model_version` é a do snapshot da última rodada avaliada. Rodadas avaliadas com outra
  versão (exceção de bug do ADR-0018) ficam de fora, com aviso no log.
- **Limitação atual.** O CI reconstrói o banco de snapshots a cada execução, e só o último snapshot sai como não
  reconstruído. Na prática, o arquivo só aparece quando os snapshots gravados antes de cada rodada sobrevivem entre
  as execuções, isto é, com o registro prospectivo do ADR-0018.
