# Índice de hipóteses e testes

Um notebook por hipótese ou teste, em `notebooks/hipoteses/H<NNN>_<slug>.ipynb`, com card do Kanban
(`VitorBSP/cerebro-operacao`), versão dos dados, commit e semente, protocolo walk-forward, tabela antes × depois,
veredito (`APROVADA`, `REJEITADA` ou `PRECISA_REFINO`), "O que assumi" e "O que não chequei".

| Id | Hipótese | Cards | Veredito | Notebook | Data |
|---|---|---|---|---|---|
| H004 | O `summary` da ESPN traz `totalShots` e `shotsOnTarget` por time em ≥ 95% dos jogos encerrados de cada temporada 2022–2026, com nomes mapeáveis para `club_id`, ausente nulo e alcance até 2013–2018 | #93 | `REJEITADA` pela regra fixada antes: a leitura por time cobre 95,00% (2022), 95,00% (2023), 97,63% (2024), **88,95% (2025)** e 100% (2026). A falha vem da fonte, que grava 0 quando falta o boxscore; o coletor anula esse zero. Achado não pré-registrado: a soma por atleta (`SHOT`/`SOG`) cobre 100%, mas diverge do total do time em 2022–2024 (proposta H005). Faltam 2 aliases no cadastro (`america-mg`, `atletico-go`); amostra de 2013 e 2016 com 100% | [`H004_cobertura_shot_sog_espn.ipynb`](H004_cobertura_shot_sog_espn.ipynb) | 2026-12-06 |

O H001 (cards #71 e #96) está na branch `plan/fase-0-entressafra`; a linha entra quando as duas branches se juntarem.
