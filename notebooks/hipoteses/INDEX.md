# Índice de hipóteses e testes

Um notebook por hipótese ou teste, em `notebooks/hipoteses/H<NNN>_<slug>.ipynb`, com card do Kanban
(`VitorBSP/cerebro-operacao`), versão dos dados, commit e semente, protocolo walk-forward, tabela antes × depois,
veredito (`APROVADA`, `REJEITADA` ou `PRECISA_REFINO`), "O que assumi" e "O que não chequei".

| Id | Hipótese | Cards | Veredito | Notebook | Data |
|---|---|---|---|---|---|
| H001 | O produtor dos priors entrega SHA-256, `as_of_round`, `availability_status` (`pre_close` × `historical_reconstruction`), `frozen_parameters_provenance` e `eligible_cut_assessment` sem vazamento, e a ESPN (`pickcenter` + `rosters`) pode ser capturada por jogo e mapeada ao `match_key` | #71, #96 | `PRECISA_REFINO`: C1–C5 passaram (schema 1.3 com 36 testes; hashes divergentes documentados com originais preservados; zero vazamento em 1.140 previsões, 4.559 jogos de treino e 1.110 insumos de rating; R38 publicada antes do jogo = reconstrução até 3e-12 no 1X2; ESPN 10/10 mapeados). Falta captura ESPN `pre_close` real (R1/2027) e regerar a entrega com o schema 1.3 na máquina do dono | [`H001_contrato_priors_e_piloto_espn_prefechamento.ipynb`](H001_contrato_priors_e_piloto_espn_prefechamento.ipynb) | 2026-12-05 |
