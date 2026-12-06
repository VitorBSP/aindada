# Acerto rodada a rodada (track record) — contrato de exibição

Card `VitorBSP/cerebro-operacao#82`. A página pública **Calibração e desempenho do modelo** (`#/desempenho`,
`apps/web/assets/track-record.js`) já tem o lugar do acerto rodada a rodada da temporada 2027. Ela lê
`data/api/models/track-record.json` (ou `/api/models/track-record`) **quando o arquivo existir**. Nesta entrega o
arquivo não é produzido: a página mostra um estado vazio explícito ("Ainda não há rodadas de 2027 avaliadas") e
nunca preenche zero.

## Formato esperado

```json
{
  "schema_version": "1.0",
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
      "baseline_log_loss": 1.06,
      "baseline_brier": 0.64
    }
  ]
}
```

- `log_loss` e `brier`: mesmas definições de `src/brasileirao/prediction/metrics.py` (1X2, Brier somado nos três
  desfechos), sobre os jogos encerrados da rodada.
- `baseline_*`: taxa-base (frequências 1X2 das temporadas de treino), como em `metrics.json`.
- Campo ausente é mostrado como "–". Rodada com `n_matches` 0 ou ausente não aparece. Arquivo de outra temporada é
  tratado como ausente.

## Regras de produção (para quem implementar, Agentes 02, 04 e 06)

- Só probabilidades **publicadas antes do jogo** (snapshot congelado pré-rodada); nunca as recalculadas depois com o
  modelo atual (a revisão de `rounds.json` não serve para isso).
- Sem vazamento: o snapshot avaliado tem `reference_date` anterior ao início dos jogos avaliados.
- Jogo sem placar continua `scheduled` e fica fora da conta; nada de 0 x 0 no lugar de placar desconhecido.
- Gerado no CI a partir dos snapshots arquivados, com versão de modelo e de dados registradas.
