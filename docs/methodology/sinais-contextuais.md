# Sinais contextuais ("fatores subjetivos" medidos) — plano (Agente 02, 2026-12-04)

Pedido do dono (2026-12-04): medir fatores que parecem subjetivos, como "se esse time ganhar, prejudica
outro", troca de técnico, time sem nada em jogo, jogo no meio da semana, altitude, distância de viagem e odds.
**Nada implementado.** Este é o desenho do teste. Cada sinal entra primeiro no **modelo sombra**
(ADR-0017) e só passa ao modelo publicado entre temporadas, se ganhar na validação.

## Regras que valem para todos

1. **Sem ajuste manual.** Nenhum número é mexido "no olho": isso quebraria a reprodutibilidade e abriria espaço
   para melhorar a história (AGENTS.md).
2. **Só informação disponível antes da data de referência.** Um sinal calculado com dado posterior é vazamento
   e reprova o teste.
3. **Critério fixado antes de rodar** (protocolo do ADR-0006): escolha na validação (2013–2018), teste só
   relatado (2019–2025), tolerância de parcimônia de 0,001 no log loss. O 06 audita.
4. **Proveniência**: cada dado novo (técnicos, calendários, estádios, odds) entra no catálogo com licença.

## Sinais

| Sinal | Como medir | Dado | Notas |
|---|---|---|---|
| **O que está em jogo** (motivação) | Pela própria simulação, na data de referência: `stakes(time) = Σ_objetivos peso × [P(objetivo \| vitória) − P(objetivo \| derrota)]`, com objetivos título, Libertadores, Sul-Americana e permanência. Perto de zero = "nada em jogo" | Nenhum novo; a revisão rodada a rodada já calcula P(X \| resultado) (`simulation/round_review.py`) | Os pesos entre objetivos são hiperparâmetros (escolha na validação). Custo: uma simulação por checkpoint e por jogo da rodada; no backtest, usar menos simulações e registrar o erro |
| **"Se ele ganhar, prejudica outro"** | Mesma conta para um terceiro: `interesse(C, jogo) = P(objetivo de C \| resultado) − P(objetivo de C)` | Nenhum novo | Primeiro uso é editorial (08A); como variável de previsão, testar a hipótese "time sem objetivo contra rival de um time interessado" |
| **Assimetria de motivação** | `stakes(mandante) − stakes(visitante)` como variável das regressões de gols | Nenhum novo | É o teste principal da hipótese de "time sem nada em jogo" |
| **Troca de técnico** | Dias desde a troca e jogos do técnico novo (variável que decai) | Datas das trocas (Wikipédia, a levantar) | Cuidado com regressão à média: o time troca de técnico depois de uma fase ruim, então o "efeito" pode ser só a volta ao normal. O Elo já captura parte disso |
| **Calendário** (meio de semana, Libertadores, Copa do Brasil) | Dias de descanso de cada time e jogos nos últimos 7 e 14 dias, contando outras competições | Calendário das outras competições (a levantar) | Datas na hora de Brasília (mesmo cuidado do deslocamento UTC já documentado em `validation.md`) |
| **Altitude** | Altitude do estádio − altitude da sede do visitante (só a parte positiva) | Wikidata (CC0) | Pouco relevante na Série A; importante nas Seleções (La Paz, Quito, Bogotá) |
| **Distância de viagem** | Distância geodésica entre as sedes | Wikidata (CC0) | Na Série A o mando já captura a maior parte; testar se distância adiciona algo |
| **Odds** | Probabilidade implícita sem a margem (normalização proporcional, ou Shin) | Histórico: Football-Data.co.uk (só pesquisa local); atuais: ESPN (abertura e fechamento, a arquivar desde já; termos a ler) ou The Odds API (termos permitem treinar e exibir derivados), ver `levantamento-fase-0.md` | Ver salvaguardas abaixo |
| **Árbitro** | Média de cartões e faltas do árbitro nos jogos anteriores à data de referência, com encolhimento para a média da liga | Sem fonte confirmada: o `officials` da ESPN veio vazio no jogo testado (`levantamento-fase-0.md`) | Mais útil para cartões e para o MitaAI do que para o placar |
| **Clima no apito** | Chuva e temperatura previstas para o horário do jogo (só previsão disponível antes do corte, nunca o observado) | Open-Meteo (licença a ler na fonte) | Testar como ajuste do λ no modelo sombra |
| **Desfalques, rotação e descanso do elenco** | Agregados por clube e grupo de posição recebidos do MitaAI (`club_squad_aggregates`, ADR-0019), com cobertura explícita | MitaAI (segunda entrega da ponte) | Só com vínculo revisado; linha com cobertura baixa fica fora do teste |
| **Cartão vermelho (ao vivo)** | Taxa de gols de cada lado multiplicada por um fator estimado após a expulsão, conforme o minuto | Cartões 2014–2024 e minuto dos gols (Kaggle v18, GPL-2.0, já catalogados) | Para o modelo ao vivo do navegador (ADR-0016). Exige fonte ao vivo de expulsões (ESPN, a conferir) |
| **Minutos no ao vivo** | Validar o `xG × tempo restante / 95` contra o histórico de minutos dos gols; testar distribuição de gols não uniforme no tempo (mais gols no fim) | Kaggle v18 (gols com minuto) | Hoje o modelo ao vivo nunca foi validado |

## Salvaguardas das odds

1. **Validação temporal na simulação da temporada**: na data de referência não existem odds dos jogos de
   rodadas futuras. Odds só podem entrar na previsão da **próxima rodada**; os outros jogos seguem com o modelo.
2. **Fechamento × momento da previsão**: as odds de fechamento já sabem a escalação. Como variável, só valem as
   odds disponíveis no instante da previsão (registradas no manifesto). As de fechamento ficam como régua de
   comparação (benchmark), nunca como variável.
3. **Publicação**: o histórico do Football-Data.co.uk não tem licença declarada e fica só em pesquisa local.
   Se um modelo com odds for adotado, precisa de fonte de odds atuais com termos que permitam exibir o
   resultado derivado.
4. **Leitura correta**: com odds, o modelo se aproxima do mercado. Isso tende a melhorar a métrica, mas reduz o
   "nosso" sinal. O 06 deve relatar as duas versões (com e sem odds).

## Ordem sugerida dos testes

1. Benchmark de odds de fechamento (só régua): mostra quanto ainda falta ganhar.
2. Cartão vermelho e minutos no ao vivo (dados já em casa).
3. O que está em jogo e assimetria de motivação (sem dado novo).
4. Calendário, altitude e distância (dados abertos).
5. Troca de técnico (depende da coleta).
6. Odds como variável da próxima rodada.
