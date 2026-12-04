# Levantamento de fontes gratuitas — fase 0 da entressafra (Agente 01, 2026-12-04)

**Situação: fechado em 2026-12-04 (segunda passada).** O que ainda não pôde ser lido na fonte virou pendência
com responsável na última seção; nenhuma linha fica "a pesquisar" sem dono.

Pedido do dono (2026-12-04): buscar de graça os dados para Seleções, NBA, Estaduais, CBLOL e F1, além de
cartões, xG, odds e sinais contextuais para o futebol (ADR-0018). Na segunda passada entraram também as fontes
sugeridas para a ponte com o MitaAI (ADR-0019) e para dados por atleta (Cartola, FBref, Sofascore, StatsBomb,
ClubElo). **Nenhuma fonte abaixo foi adotada.** A adoção de cada uma exige entrada no `catalog.md`, manifesto
de ingestão e o status de licença do ADR-0008.

## Legenda de evidência

- **Lido na fonte**: o texto da licença ou dos termos foi lido nesta sessão, na página ou arquivo do próprio
  mantenedor (URL e data na tabela).
- **Testado**: a resposta da fonte foi baixada e os campos conferidos nesta sessão.
- **Secundário**: só resumo de busca na web ou de terceiros. Não serve para adotar; precisa ser lido na fonte.
- **Bloqueado (proxy)**: a rede desta sessão recusou o host. Nada foi concluído.
- **Recusado pelo site**: o próprio site respondeu 403 ao acesso de datacenter (anti-robô). Não é falha do nosso
  ambiente e vai se repetir no GitHub Actions.

### Acesso na segunda passada (2026-12-04, ~04:30 UTC)

| Resultado | Hosts |
|---|---|
| Responderam | `www.sports-reference.com`, `the-odds-api.com`, `www.riotgames.com`, `www.nba.com`, `openf1.org`, `understat.com`, `www.fotmob.com`, `site.api.espn.com`, `raw.githubusercontent.com` |
| Recusado pelo site (403 do servidor de origem) | `fbref.com`, `www.sofascore.com`, `www.api-football.com`, `oracleselixir.com` |
| Bloqueado (proxy) | `api.cartola.globo.com`, `www.cbf.com.br`, `clubelo.com` (nem resolve DNS), `api.clubelo.com`, `www.kaggle.com`, `web.archive.org`, `open-meteo.com`, `api.football-data.org`, `www.espn.com.br`, `disneytermsofuse.com` |

## Resumo por necessidade

| Necessidade | Melhor candidata gratuita | Licença | Evidência | Situação |
|---|---|---|---|---|
| Resultados de seleções (Elo internacional) | `martj42/international_results` (GitHub) | **CC0 1.0** | Lido na fonte: `LICENSE` e `README.md` em raw.githubusercontent.com, 2026-12-04 | **Boa candidata.** O README diz "up to 2024"; a data do último commit não foi conferida. Colunas: data, mandante, visitante, placar (com prorrogação, sem pênaltis), torneio, cidade, país, campo neutro; arquivos de pênaltis e de autores de gols |
| F1: resultados, grid, voltas | Jolpica-F1 (sucessora do Ergast) | **CC BY-NC-SA 4.0**, uso **não comercial**; uso comercial "contact us" | Lido na fonte: `TERMS.md` (atualizado em 2025-08-27) | Candidata. Projeto voluntário, com limites de taxa |
| F1: telemetria e dados por sessão | OpenF1 | Repositório sob **CC BY-NC-SA 4.0** | Lido na fonte (licença do repositório) | Candidata para histórico. O site respondeu na segunda passada; termos da API ficam para quando a F1 entrar (fase 12, última da fila) |
| NBA: jogos, box score, jogadores | `stats.nba.com` via `nba_api` | **Termos do NBA.com, seção "NBA Statistics"**: atribuição visível ao NBA.com; só notícia ou uso **privado e não comercial**; proibido em jogo de fantasia, aposta, patrocínio, play-by-play (ao vivo ou arquivado) e em site com **base abrangente e atualizada** de estatísticas sem autorização | Lido na fonte: <https://www.nba.com/termsofuse> (última atualização 2026-07-13); README do `nba_api` | **Não serve para publicação.** Uso privado só para pesquisa. Além disso, o `stats.nba.com` recusa IPs de nuvem (README do `nba_api`) |
| NBA: alternativa | balldontlie | Proprietária | Secundário | A testar com chave grátis (01; precisa de cadastro do dono) |
| NBA: desfalques | Relatório oficial de lesões da NBA | Mesmos termos do NBA.com | Não pesquisado | Fica para quando a NBA entrar (fase 12) |
| CBLOL: partidas e jogadores | Oracle's Elixir | Secundário: não comercial | Recusado pelo site (403) | Pendente; o download já tinha falhado por cota do Google Drive (ADR-0013). Pedir os arquivos ao mantenedor (seção "Dados cedidos") |
| CBLOL: resultados (sem jogador) | Wikipédia | CC BY-SA 4.0 | Já em uso no Mundial (catálogo) | Candidata imediata para o nível de time |
| CBLOL: política da Riot | "Legal Jibber Jabber" | Licença pessoal, **não comercial**, revogável a qualquer momento. Proibido: projeto ligado a empresa ou pessoa jurídica, financiamento coletivo, paywall, app em loja, logos e marcas da Riot (inclusive em domínio, rede social e palavra-chave). Permitido: **anúncio passivo por pessoa física**. Aviso obrigatório: "[título] was created under Riot Games' 'Legal Jibber Jabber' policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project." | Lido na fonte: <https://www.riotgames.com/en/legal> ("Last Updated: August 2018") | O secundário da primeira passada está confirmado. Abrir empresa para o projeto quebra a licença: o 00 registra isso no ADR-0018 |
| Odds históricas (Série A) | Football-Data.co.uk (`BRA`) | "My data is free", sem licença declarada (catálogo) | Bloqueado na segunda passada (redireciona para host recusado) | Só pesquisa local, nunca publicado (catálogo) |
| Odds atuais (abertura e fechamento) | **ESPN `summary`**, bloco `pickcenter` | Proprietária; termos da ESPN/Disney bloqueados (proxy) | **Testado** (R38/2026, jogo 401841341): DraftKings, moneyline de **abertura e fechamento** (mandante, empate, visitante), total e handicap. Nos jogos de 2022–2025 testados o bloco vem **vazio** | **Arquivar a partir de agora**: a ESPN não guarda odds de jogos passados. Serve como régua (benchmark) em pesquisa local até os termos serem lidos |
| Odds atuais (alternativa com termos claros) | The Odds API | Proprietária. **Permite**: guardar indefinidamente, exibir (inclusive com uso comercial), **exibir valores derivados** e **treinar modelos estatísticos e de aprendizado de máquina**. **Proíbe**: revender ou redistribuir como dado bruto (API, feed, arquivo para download). Atribuição não exigida | Lido na fonte: <https://the-odds-api.com/terms-and-conditions.html> ("Last updated: 31 August 2026"); cota grátis: secundário (500 créditos/mês) | **Melhor candidata para odds como variável publicada**: os termos são os mais claros do levantamento. Falta confirmar a chave da Série A e o custo por rodada com uma chave grátis |
| Cartões, escalações, finalizações (futebol, por jogo) | **ESPN `summary`** | Proprietária (catálogo) | **Testado**: `rosters` com titular, entrou e saiu, posição (G, CD-L, CD-R…), camisa, posição na formação e, por atleta, FC, FA, YC, RC, SHOT, SOG, SV, G, A, OFF; `keyEvents` com minuto de cartões e substituições; `boxscore` por time com posse, finalizações, no alvo, desarmes certos e totais, interceptações, faltas, escanteios, defesas. Escalações e números por time também em 2022, 2023, 2024 e 2025 (um jogo de cada, abril). Sem xG. Árbitro: `officials` vazio no jogo testado | **Melhor fonte gratuita de escalação e eventos encontrada.** Responde de datacenter (ao contrário de FBref e Sofascore). Bloqueio: termos não lidos. Até lá, só pesquisa local; nada exibido |
| Cartões 2014–2024 | Adão Duque (Kaggle v18) | GPL-2.0 (catálogo) | Já ingerido com hash (20.953 cartões) | **Disponível.** Falta 2025–2026 (ESPN, acima) |
| Minuto dos gols (histórico) | Adão Duque (Kaggle v18), `campeonato-brasileiro-gols.csv` | GPL-2.0 | Arquivo na fonte, fora da ingestão (catálogo) | **Disponível** para calibrar o ao vivo |
| xG do Brasileirão | — | — | FBref: recusado pelo site; os termos da Sports Reference (abaixo) proíbem o uso de qualquer forma. Understat respondeu, mas a página é montada em JavaScript; cobertura do Brasil não confirmada. Sofascore: recusado pelo site. StatsBomb: sem Brasileirão no repositório aberto e termos proibitivos (abaixo) | **Não há fonte gratuita com licença utilizável.** Caminho: proxy por finalizações (SHOT e SOG da ESPN), que já é um preditor razoável; xG fica fora até existir fonte licenciada |
| FBref / Sports Reference (qualquer dado) | — | **Proíbe** usar conteúdo do site, "including statistics or data", para treinar ou **apoiar métodos de aprendizado de máquina que prevejam, classifiquem ou pontuem**; proíbe base que concorra com o site; robôs só sem prejudicar o site, com limite de **10 requisições por minuto** no FBref (bloqueio de até um dia). A página de uso de dados diz: "you should not create websites or tools based on data you scrape from Sports Reference" | Lido na fonte: <https://www.sports-reference.com/termsofuse.html> (última atualização 2023-05-19), `/data_use.html` e `/bot-traffic.html` (atualizada 2024-05-29) | **Descartado** para o modelo e para o site. A Wayback Machine não muda isso: a restrição está no uso, não no acesso. A sugestão de "1 requisição por segundo tolerada" está errada (o limite publicado é 10 por minuto) |
| Eventos com coordenadas (para treinar xG) | StatsBomb Open Data | **StatsBomb Public Data User Agreement**: proíbe distribuir a terceiros e **explorar comercialmente os dados "or any analysis derived"**; exige o logo da StatsBomb em qualquer publicação | Lido na fonte: `README.md` e `LICENSE.pdf` (versão de 2023-09-08) | Só pesquisa não comercial. Um xG treinado nesses dados herda a restrição: não entra no produto, que pode vir a ter renda (ADR-0017) |
| Dados por atleta do Cartola (mercado, pontuados, status) | API do Cartola (`api.cartola.globo.com`) | Não oficial, sem termos de API conhecidos | Bloqueado (proxy) | **Fica com o MitaAI** (ADR-0019): o Ainda Dá recebe o mapeamento e as janelas de mercado, não coleta o Cartola |
| Histórico do Cartola 2014–2026 | `henriquepgomide/caRtola` (GitHub) | MIT, mas a licença cobre o **software** do repositório; os dados vêm da API da Globo e o MIT não concede direito sobre eles | Lido na fonte: `LICENSE` e `README.md` (ramos `master` e `main`) | Pesquisa local, no MitaAI. Não é fonte publicável |
| Força de clube pronta (prior) | ClubElo (`clubelo.com/BRA`) | Não verificada | Bloqueado (proxy; DNS não resolve) | **Não priorizado**: o Ainda Dá já calcula Elo próprio desde 2003 e trata promovidos com a Série B (ADR-0010). Útil só como comparação; licença a ler antes |
| Calendário oficial, súmulas, mando, horários | CBF | Termos a verificar | Bloqueado (proxy) | Mantém a regra do ADR-0008 (pendência 5): nenhum programa lê o site da CBF; o 01 confere divergências com evidência pontual. O MitaAI, que já extrai súmulas, pode devolver a reconciliação (ADR-0019) |
| Clima no apito | Open-Meteo | Secundário: CC BY 4.0 nos dados | Bloqueado (proxy) | Candidata para o modelo sombra; ler a licença na fonte quando o sinal entrar na fila |
| Estádios: coordenadas e altitude | Wikidata | CC0 (catálogo) | Já usada no projeto | **Disponível** para altitude e distância de viagem |
| Troca de técnico (datas) | Wikipédia | CC BY-SA 4.0 | Não pesquisado em detalhe | Candidata; medir cobertura quando o sinal entrar na fila (`sinais-contextuais.md`) |
| Calendário de Libertadores, Sul-Americana e Copa do Brasil | ESPN (ligas `conmebol.libertadores`, `conmebol.sudamericana`, `bra.copa_do_brazil`); Wikipédia | Proprietária / CC BY-SA 4.0 | Não testado | Para dias de descanso; o mesmo bloqueio de termos da ESPN vale aqui |
| Estaduais (resultados) | Wikipédia (página de cada estadual) | CC BY-SA 4.0 | Mesmo caminho da Série B (ADR-0010) | Candidata; cobertura e qualidade variam por estado |

## Sugestões externas avaliadas (2026-12-04)

O dono trouxe uma lista de ideias de um auxiliar. O que foi conferido:

| Afirmação | Verificação | Conclusão |
|---|---|---|
| "FBref: 1 requisição por segundo é tolerado; cacheie" | Termos lidos: 10 por minuto e proibição de uso em modelos de previsão | **Não usar FBref.** A cache não resolve uma restrição de uso |
| "FBref não tem xG" | Coerente com a retirada das estatísticas avançadas (secundário, primeira passada) | Sem efeito: o FBref já está descartado |
| "Understat e StatsBomb não cobrem o Brasil" | StatsBomb: o repositório aberto não lista o Brasileirão no README; Understat não confirmado | Sem fonte gratuita de xG |
| "Sofascore: 403 de datacenter; uso pessoal passa" | 403 confirmado (servidor de origem). Os termos não foram lidos | **Descartado.** "Passa" não é licença, e o projeto publica. A primeira passada já tinha registrado que o `brasileirao-dataset` 2024+ vem do Sofascore, e por isso ficou `research_only_unverified` |
| "Modelo de xG próprio treinado no StatsBomb" | Termos lidos: análise derivada não pode ser explorada comercialmente | Só pesquisa não comercial; fora do produto |
| "API-Football em modo backfill para xG histórico" | Site recusou o acesso (403); termos não lidos; xG no plano grátis não confirmado | Pendente de chave grátis e leitura dos termos de outra máquina |
| "Wayback Machine para backfill do FBref" | Proxy bloqueou | Mesmo com acesso, a restrição de uso do FBref vale para cópias arquivadas |
| "Odds de fechamento da ESPN (DraftKings)" | **Testado**: abertura e fechamento, só na temporada corrente | Arquivar desde já. Também resolve a régua do `sinais-contextuais.md` sem Football-Data.co.uk, se os termos permitirem |
| "ClubElo como prior para promovidos" | Bloqueado | Não priorizado: o Ainda Dá já tem Elo e a Série B |
| "Árbitro, dias de descanso, viagem, chuva" | ESPN `officials` vazio no jogo testado; descanso e viagem já estão no plano | Entram no `sinais-contextuais.md`; árbitro sem fonte confirmada |
| "status_id do Cartola e fechamento do mercado como variáveis de primeira classe" | Bloqueado | Domínio do MitaAI. O Ainda Dá só recebe o horário de fechamento por rodada (ADR-0019) |
| "Cartola como mochila (programação inteira), otimizar P(pontos > limiar)" | Fora do escopo do Ainda Dá | Registrado para o MitaAI; não muda nada aqui |
| "Brasileirao_Dataset (GitHub/Kaggle) para resultados" | `adaoduque/Brasileirao_Dataset`: README diz 2003–2024 e **não tem `LICENSE`** no GitHub (404). A versão do Kaggle (v18, GPL-2.0) já está ingerida | Nada a fazer: o Ainda Dá já usa a versão com licença declarada |
| "Archive antes de qualquer outra coisa" | Confirmado na ESPN: odds não ficam para jogos passados | Concordo. Vira o registro prospectivo do ADR-0017 e o pacote pré-fechamento do ADR-0019 |

## Dados cedidos

Pedir autorização por escrito a mantenedores (por exemplo Leaguepedia, Oracle's Elixir, Jolpica para uso
comercial futuro, autores de datasets). A autorização vale como licença se registrada no `catalog.md` com data,
escopo e cópia do texto. Nenhum pedido foi enviado: enviar exige aprovação do dono (é comunicação externa em
nome do projeto).

## Conclusões para o dono

1. **Seleções está desbloqueada do lado dos dados**: resultados internacionais em CC0, estádios em CC0.
2. **F1, CBLOL e NBA têm dados gratuitos só para uso não comercial.** A Riot proíbe expressamente projeto ligado a
   empresa; o NBA.com proíbe uso em site com base abrangente de estatísticas. Servem enquanto o projeto for
   pessoal e sem renda além de anúncio passivo (Riot); a NBA nem isso, para dado por atleta publicado.
3. **xG gratuito e licenciado do Brasileirão não existe hoje.** FBref e StatsBomb proíbem o uso que faríamos;
   Sofascore recusa o acesso e não tem termos que permitam. Proxy por finalizações (ESPN) é o caminho.
4. **A ESPN é a fonte gratuita mais completa por jogo** (escalação, posição, substituições com minuto, cartões,
   finalizações, desarmes, odds de abertura e fechamento) e responde do Actions. O único bloqueio é ler os
   termos de uso; até lá, só pesquisa local.
5. **Odds para publicação**: The Odds API tem os termos mais claros (permite treinar e exibir derivados).
6. **Archive já**: odds da ESPN e mercado do Cartola só existem no presente. Cada rodada não gravada é perdida.
7. **Dados por atleta do Cartola ficam com o MitaAI** (ADR-0019). O Ainda Dá não duplica essa coleta.

## Pendências com responsável (fecham o levantamento)

| Pendência | Responsável | Como |
|---|---|---|
| Ler os termos da ESPN (`disneytermsofuse.com`, `espn.com.br`) | 01, com o dono | Liberar os hosts no ambiente ou abrir de outra máquina; registrar no catálogo |
| Ler os termos da API-Football e da balldontlie; testar chave grátis | 01, com o dono (cadastro) | Abrir de outra máquina; site da API-Football recusa datacenter |
| Ler a licença da ClubElo e da Open-Meteo | 01 | Só quando o sinal correspondente entrar na fila do modelo sombra |
| Confirmar se o Understat cobre o Brasil | 01 | Abrir no navegador; baixa prioridade |
| Testar se a ESPN preenche `officials` (árbitro) em outros jogos | 01 | Amostra de uma rodada inteira |
| Registrar no ADR-0018 que abrir empresa quebra a licença da Riot | 00 | Emenda ao ADR |
| Pedir arquivos ao Oracle's Elixir e autorização à Jolpica | dono | Comunicação externa; só com aprovação |

## Fontes consultadas (2026-12-04)

- Lido na fonte (primeira passada): <https://raw.githubusercontent.com/jolpica/jolpica-f1/main/TERMS.md>,
  <https://raw.githubusercontent.com/br-g/openf1/main/LICENSE>,
  <https://raw.githubusercontent.com/martj42/international_results/master/LICENSE>,
  <https://raw.githubusercontent.com/martj42/international_results/master/README.md>,
  <https://github.com/swar/nba_api>.
- Lido na fonte (segunda passada): <https://www.sports-reference.com/termsofuse.html>,
  <https://www.sports-reference.com/data_use.html>, <https://www.sports-reference.com/bot-traffic.html>,
  <https://the-odds-api.com/terms-and-conditions.html>, <https://www.riotgames.com/en/legal>,
  <https://www.nba.com/termsofuse>, <https://raw.githubusercontent.com/statsbomb/open-data/master/README.md>,
  <https://raw.githubusercontent.com/statsbomb/open-data/master/LICENSE.pdf>,
  <https://raw.githubusercontent.com/henriquepgomide/caRtola/master/LICENSE>,
  <https://raw.githubusercontent.com/adaoduque/Brasileirao_Dataset/master/README.md> (e `LICENSE`: 404).
- Testado: `https://site.api.espn.com/apis/site/v2/sports/soccer/bra.1/scoreboard?dates=20261202` e `summary`
  dos jogos 401841341 (2026), 732618 (2025), 699350 (2024), 665822 (2023) e 631140 (2022).
- Secundário (resultados de busca, primeira passada): <https://docs.balldontlie.io/>,
  <https://the-odds-api.com/manage/faqs.html>, <https://www.api-football.com/pricing>,
  <https://grid.gg/oracles-elixir-brings-cutting-edge-valorant-stats-to-esports-fans/>,
  <https://awfulannouncing.com/soccer/sports-reference-pulls-advanced-data-agreement-violation-dispute.html>,
  <https://baselight.app/u/kaggle/dataset/felipebandeiraramos_brazilian_soccer_odds_data>.
