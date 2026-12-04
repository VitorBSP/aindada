# Levantamento de fontes gratuitas — fase 0 da entressafra (Agente 01, 2026-12-04)

**Situação: levantamento fechado em 2026-12-04.** Fechado quer dizer que cada fonte pedida tem um registro do que
foi lido, testado ou bloqueado. **Nenhuma fonte foi adotada nem descartada por este documento**, salvo onde o
próprio texto da licença, citado abaixo, elimina o uso. Adoção e descarte são decisão do Agente 00 e do dono
(perguntas numeradas no fim).

Pedido do dono (2026-12-04): dados gratuitos para Seleções, NBA, Estaduais, CBLOL e F1, além de cartões, xG,
odds e sinais contextuais para o futebol (ADR-0018). Na segunda passada entraram as fontes sugeridas por um
auxiliar do dono (Cartola, FBref, Sofascore, StatsBomb, ClubElo, odds da ESPN, API-Football).

## Legenda

- **Verificado (termo)**: termo aberto na fonte nesta data; trecho citado entre aspas, no original.
- **Verificado (teste)**: resposta baixada e campos conferidos nesta data.
- **Inferido**: conclusão a partir de evidência indireta; diz qual.
- **`[não lido]`**: o termo não foi aberto. Nada sobre ele é afirmado.
- **`declarado`**: número ou fato de terceiro sem fonte no repositório; diz quem declarou.

## Acesso (2026-12-04, segunda passada, ~04:30 UTC)

| Resultado | Hosts |
|---|---|
| Responderam | `www.sports-reference.com`, `the-odds-api.com`, `www.riotgames.com`, `www.nba.com`, `openf1.org`, `understat.com`, `www.fotmob.com`, `site.api.espn.com`, `raw.githubusercontent.com` |
| 403 do próprio site (anti-robô; vai se repetir no Actions) | `fbref.com`, `www.sofascore.com`, `www.api-football.com`, `oracleselixir.com` |
| Recusados pelo proxy desta sessão | `api.cartola.globo.com`, `www.cbf.com.br`, `api.clubelo.com`, `www.kaggle.com`, `web.archive.org`, `open-meteo.com`, `api.football-data.org`, `www.espn.com.br`, `disneytermsofuse.com` |
| DNS não resolve | `clubelo.com` |

## Fontes com termo lido

| Fonte | Necessidade | Trecho citado (fonte, data de leitura) | Efeito |
|---|---|---|---|
| `martj42/international_results` | Seleções | `LICENSE`: "CC0 1.0 Universal". `README.md`: "starting from the very first official match in 1872 up to 2024"; "gathered from several sources including but not limited to Wikipedia, rsssf.com, and individual football associations' websites" (raw.githubusercontent.com, 2026-12-04) | Sem restrição de uso. A data do último commit não foi conferida |
| Jolpica-F1 | F1 | `TERMS.md` ("Last updated: August 27, 2025"): "The API is freely available for **non-commercial use**"; "The data is licensed under Creative Commons Attribution-NonCommercial-ShareAlike 4.0"; "For commercial usage, please contact us" (2026-12-04) | Só uso não comercial (pergunta 1) |
| OpenF1 (repositório) | F1 | `LICENSE`: "Attribution-NonCommercial-ShareAlike 4.0 International" (2026-12-04). Termos da API no site: `[não lido]` | Só uso não comercial (pergunta 1) |
| NBA.com, seção "NBA Statistics" | NBA | "(ii) the NBA Statistics may only be used, displayed, or published for legitimate news reporting or private, non-commercial purposes"; "(v) ... may not be used in connection with any fantasy game or other commercial product or service"; "(vii) ... may not be used in connection with any website, product, or service that features a database (in any medium or format) of comprehensive, regularly updated statistics from NBA, WNBA or G-League games ... without the Operator's express prior consent" (<https://www.nba.com/termsofuse>, "LAST UPDATED: July 13, 2026", lido em 2026-12-04) | **O item (vii) elimina por escrito** publicar uma base de estatísticas da NBA atualizada sem autorização. Uso privado: pergunta 2 |
| `nba_api` (acesso ao NBA.com) | NBA | README: "`stats.nba.com` throttles rapid requests and does not respond to many cloud-hosting IP ranges (AWS, GCP, Azure, Colab, and others)"; "Data retrieved with this package comes from NBA.com and is subject to the NBA.com Terms of Use" (2026-12-04) | Risco operacional no Actions (Azure). Inferido: vai falhar lá; não testado |
| Riot, "Legal Jibber Jabber" | CBLOL | "strictly for noncommercial (except as specifically provided below) community use"; "You may not create commercial Projects, including any Project that crowdsources any portion of its funding, any Project that involves a business or legal entity, or any Project where you gate the content with a paywall"; "We permit individual players to promote their Projects ... and passively generate revenue through appropriate advertisements"; aviso obrigatório: "[The title of your Project] was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project." (<https://www.riotgames.com/en/legal>, "Last Updated: August 2018", lido em 2026-12-04) | Projeto ligado a empresa fica proibido por escrito. Pergunta 1 |
| The Odds API | Odds | "Do not resell, repackage, or redistribute our data as a standalone data product"; "Permitted uses include ... Storing our data and retaining it indefinitely ... Displaying our data in a UI, website, or mobile app, including for commercial use ... Calculating and displaying values you derive from our data ... Using our data to train statistical and machine learning models"; "Attribution to The Odds API is not required" (<https://the-odds-api.com/terms-and-conditions.html>, "Last updated: 31 August 2026", lido em 2026-12-04). Cota grátis e cobertura da Série A: `[não lido]` | Termo permite o uso que o modelo sombra faria. Adoção: pergunta 3 |
| Sports Reference (FBref) | xG, eventos por jogador | Termos de uso, seção 5: "you may not ... copy or use any material or Content from the Site, including without limitation any statistics, data, text, graphics, or images, for purposes of training, fine-tuning, prompting, or instructing artificial intelligence models or technologies in any manner, including without limitation for purposes of ... (ii) supporting machine learning methods used to predict, classify, label, or score inputs into the models" (<https://www.sports-reference.com/termsofuse.html>, "Last Updated: May 19, 2023"). Página de uso de dados: "you should not create websites or tools based on data you scrape from Sports Reference" (`/data_use.html`). Limite: "FBref and Stathead sites more often than ten requests in a minute" (`/bot-traffic.html`, "Update: May 29, 2024"). Lidos em 2026-12-04 | **Eliminada por escrito** para modelo e site. Cópia da Wayback Machine não muda o uso proibido |
| StatsBomb Open Data | Eventos para treinar xG | `LICENSE.pdf` ("last updated 8 September 2023"): "1.2. The User may not: 1.2.1. edit, distort, distribute, reproduce, sell or in any way provide the data to any external or third party; 1.2.2. commercially exploit the data or any analysis derived from the use of the Service"; "1.4. The User is required to accredit any publication of analysis formed from StatsBomb Data with the StatsBomb brand logo" (raw.githubusercontent.com, 2026-12-04) | Um xG treinado nesses dados herda a restrição comercial. Pergunta 1 |
| `henriquepgomide/caRtola` | Histórico do Cartola 2014–2026 | `LICENSE`: "The MIT License (MIT) ... Permission is hereby granted ... to any person obtaining a copy of this software and associated documentation files (the "Software")" (2026-12-04) | Inferido: o MIT cobre o software; os dados vêm da API da Globo, cujos termos são `[não lido]` |
| `adaoduque/Brasileirao_Dataset` (GitHub) | Resultados | `README.md`: "Dataset do Campeonato Brasileiro de Futebol - 2003 até 2024". `LICENSE`: 404 (não existe) (2026-12-04) | Sem licença no GitHub. A versão do Kaggle (v18, GPL-2.0 no catálogo) já está ingerida |

## Fontes testadas

| Fonte | O que foi conferido (2026-12-04) | Termos |
|---|---|---|
| ESPN `site.api.espn.com/.../soccer/bra.1/summary` | Jogo 401841341 (R38/2026): `rosters` com titular, entrou, saiu, posição (G, CD-L, CD-R…), camisa e posição na formação; por atleta, FC, FA, YC, RC, SHOT, SOG, SV, G, A, OFF; `keyEvents` com minuto de cartões e substituições; `boxscore` por time com posse, finalizações, no alvo, desarmes, interceptações, faltas, escanteios, defesas; `pickcenter` DraftKings com moneyline de abertura e fechamento. Jogos 732618 (2025), 699350 (2024), 665822 (2023) e 631140 (2022): escalações e 28 números por time presentes, `pickcenter` vazio. `officials` vazio no jogo de 2026. Sem xG | `[não lido]` (hosts de termos recusados pelo proxy). Catálogo: proprietária |
| Understat | Página inicial respondeu 200 com 38 caracteres de texto | Inferido: conteúdo montado em JavaScript. Cobertura do Brasil não confirmada. Termos `[não lido]` |

## Fontes sem termo lido

| Fonte | Necessidade | Estado | Termos |
|---|---|---|---|
| Sofascore | xG por finalização, escalações | 403 do próprio site | `[não lido]`. O catálogo já registra que o `brasileirao-dataset` 2024+ vem dele e ficou `research_only_unverified` |
| API-Football | Cartões, escalações, xG histórico | 403 do próprio site | `[não lido]`. O catálogo diz "proíbe revenda; termos não lidos (403)" |
| balldontlie | NBA | Não acessado | `[não lido]` |
| Oracle's Elixir | CBLOL por jogador | 403 do próprio site; o download já tinha falhado por cota do Google Drive (ADR-0013) | `[não lido]` |
| API do Cartola | Mercado, pontuados, status dos atletas | Recusado pelo proxy | `[não lido]` |
| CBF | Calendário oficial, súmulas | Recusado pelo proxy | `[não lido]`. Regra vigente: nenhum programa lê o site (pendência 5 do ADR-0008) |
| ClubElo | Força de clube pronta | DNS não resolve; API recusada pelo proxy | `[não lido]` |
| Open-Meteo | Clima | Recusado pelo proxy | `[não lido]` |
| Football-Data.co.uk | Odds históricas da Série A | Redireciona para host recusado | Catálogo: "My data is free", sem licença declarada; uso atual só local |
| Wikipédia | CBLOL (time), estaduais, troca de técnico | Não acessada nesta passada | CC BY-SA 4.0 (catálogo, já em uso no Mundial). Cobertura de estaduais e técnicos não medida |
| Wikidata | Estádios: coordenadas e altitude | Não acessada nesta passada | CC0 (catálogo, já em uso) |
| Calendário de Libertadores, Sul-Americana e Copa do Brasil | Dias de descanso | Não pesquisado nesta passada | `[não lido]` |
| Adão Duque (Kaggle v18) | Cartões 2014–2024, minuto dos gols | Já ingerido (cartões); `campeonato-brasileiro-gols.csv` fora da ingestão (catálogo) | GPL-2.0 (catálogo) |

## Sugestões do auxiliar do dono, conferidas

| Afirmação do auxiliar | O que foi conferido | Resultado |
|---|---|---|
| "FBref: uma requisição por segundo é tolerado" | Página de robôs da Sports Reference (citada acima) | **Divergente**: o limite publicado é 10 por minuto, e o uso em modelos é proibido |
| "FBref não tem xG" | Não conferido nesta passada (site recusa) | Inferido, coerente com a primeira passada (fonte secundária) |
| "Understat e StatsBomb não cobrem o Brasil" | README da StatsBomb não lista competições; Understat não conferido | Não verificado |
| "Sofascore: uso pessoal passa" | Termos `[não lido]` | Não verificado |
| "Modelo de xG próprio treinado no StatsBomb" | Licença citada acima | Possível só sem exploração comercial |
| "API-Football: backfill de xG histórico no plano grátis" | Site recusou; termos `[não lido]` | Não verificado |
| "Wayback Machine para backfill do FBref" | Proxy recusou | O termo do FBref proíbe o uso, não o acesso |
| "Odds de fechamento da ESPN (DraftKings)" | Teste citado acima | **Confirmado**, só na temporada corrente |
| "ClubElo cobre os 20 clubes da A e os 20 da B" | Não acessado | Não verificado |
| "status_id do Cartola: 7 provável, 2 dúvida, 3 suspenso, 5 contundido, 6 nulo" | Não acessado | Não verificado |
| "/atletas/pontuados só da rodada corrente; arquive" | Não acessado | Não verificado. A ESPN mostra o mesmo padrão para odds (teste acima) |

## Perguntas ao dono e ao Agente 00

1. **Uso comercial.** Jolpica, OpenF1, StatsBomb e Riot proíbem uso comercial (trechos acima); a Riot proíbe
   também projeto ligado a empresa. Recomendação: tratar o projeto como pessoal e não comercial enquanto F1, CBLOL
   ou xG da StatsBomb estiverem nele, e registrar no ADR-0018. Consequência: abrir empresa, cobrar ou buscar
   patrocínio exige trocar essas fontes ou pedir autorização antes.
2. **NBA em uso privado.** O item (vii) impede publicar uma base de estatísticas da NBA. Recomendação: NBA só
   no nível de time e resultado, com fonte a definir, e o NBA.com só em pesquisa local. Consequência: a nota por
   atleta da NBA (ADR-0018) fica sem fonte publicável.
3. **Odds.** Recomendação: arquivar já, em pesquisa local, as odds da ESPN (só existem no presente) e testar uma
   chave grátis da The Odds API, cujo termo permite treinar e exibir derivados. Consequência: sem arquivar,
   cada rodada passa sem odds registradas; a ESPN segue sem termo lido.
4. **ESPN para escalação e eventos.** É a fonte gratuita mais completa testada e responde de datacenter.
   Recomendação: o dono abre os termos da ESPN/Disney de outra máquina antes de qualquer uso além de pesquisa
   local. Consequência: sem isso, cartões 2025–2026 e escalações ficam só em pesquisa.
5. **xG.** Com FBref eliminado por escrito e Sofascore `[não lido]`, não há fonte gratuita de xG com termo que
   permita o uso. Recomendação: proxy por finalizações (SHOT, SOG) da ESPN no modelo sombra, se a pergunta 4
   for resolvida. Consequência: sem xG, o modelo de gols segue só com placares.
6. **Cartola no Ainda Dá.** O dono definiu que o cruzamento com o Cartola vem do MitaAI (ADR-0019).
   Recomendação: o Ainda Dá não coleta o Cartola. Consequência: o alinhamento com o calendário do jogo depende
   da entrega do MitaAI.
7. **ClubElo.** Recomendação: não priorizar, porque o Ainda Dá já calcula Elo desde 2003 e trata promovidos com
   a Série B (ADR-0010). Consequência: perde-se uma comparação externa barata.

## Pendências que dependem de outra máquina ou de cadastro

| Pendência | Quem | Como |
|---|---|---|
| Termos da ESPN/Disney, API-Football, Sofascore, API do Cartola, CBF, ClubElo, Open-Meteo, balldontlie, Oracle's Elixir | dono | Abrir de outra máquina e trazer URL, data e trecho |
| Chaves grátis da API-Football, balldontlie e The Odds API | dono (cadastro) e 01 (teste) | Cobertura da Série A e custo por rodada |
| Amostra de `officials` (árbitro) da ESPN numa rodada inteira | 01 | Uma requisição por jogo |
| Pedido de arquivos ao Oracle's Elixir e de autorização à Jolpica | dono | Comunicação externa; só com aprovação |
