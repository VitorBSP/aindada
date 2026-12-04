# Levantamento de fontes gratuitas — fase 0 da entressafra (Agente 01, 2026-12-04)

Pedido do dono (2026-12-04): buscar de graça os dados para Seleções, NBA, Estaduais, CBLOL e F1, além de
cartões, xG, odds e sinais contextuais para o futebol (ADR-0018). **Nenhuma fonte abaixo foi adotada.** Este
documento só registra o que foi verificado e o que falta. A adoção de cada uma exige entrada no
`catalog.md`, manifesto de ingestão e o status de licença do ADR-0008.

## Legenda de evidência

- **Lido na fonte**: o texto da licença ou dos termos foi lido nesta sessão, na página ou arquivo do próprio
  mantenedor (URL e data na tabela).
- **Secundário**: só resumo de busca na web ou de terceiros. Não serve para adotar; precisa ser lido na fonte.
- **Bloqueado**: a rede desta sessão recusou o acesso ao site (proxy, 2026-12-04). Nada foi concluído.

Hosts recusados nesta sessão (para o dono liberar no ambiente ou para conferir de outra máquina):
`oracleselixir.com`, `www.football-data.co.uk`, `the-odds-api.com`, `www.nba.com`, `www.riotgames.com`,
`www.sports-reference.com`, `fbref.com`, `understat.com`, `www.sofascore.com`, `www.fotmob.com`,
`www.api-football.com`, `www.thesportsdb.com`, `www.wikidata.org`, `site.api.espn.com` e `openf1.org`.
`raw.githubusercontent.com` e `github.com` responderam.

## Resumo por necessidade

| Necessidade | Melhor candidata gratuita | Licença | Evidência | Situação |
|---|---|---|---|---|
| Resultados de seleções (Elo internacional) | `martj42/international_results` (GitHub) | **CC0 1.0** | Lido na fonte: `LICENSE` e `README.md` em raw.githubusercontent.com, 2026-12-04 | **Boa candidata.** O README diz "up to 2024"; a data do último commit não foi conferida (API do GitHub fora do escopo da sessão). Colunas: data, mandante, visitante, placar (com prorrogação, sem pênaltis), torneio, cidade, país, campo neutro; arquivos de pênaltis e de autores de gols. Fontes declaradas: Wikipédia, RSSSF e federações |
| F1: resultados, grid, voltas | Jolpica-F1 (sucessora do Ergast) | **CC BY-NC-SA 4.0**, uso **não comercial**; uso comercial "contact us" | Lido na fonte: `TERMS.md` em github.com/jolpica/jolpica-f1 (atualizado em 2025-08-27) | Candidata. Sem garantia de disponibilidade (projeto voluntário); tem limites de taxa |
| F1: telemetria e dados por sessão | OpenF1 | Repositório sob **CC BY-NC-SA 4.0** (`LICENSE` lido na fonte) | Lido na fonte (licença); Secundário: histórico desde 2023 grátis, tempo real pago | Candidata para histórico. Termos do site `openf1.org` bloqueados |
| NBA: jogos, box score, jogadores | `stats.nba.com` via `nba_api` | Código MIT; dados sujeitos aos Termos do NBA.com | Lido na fonte: README do `swar/nba_api` | **Risco operacional**: o README diz que o `stats.nba.com` "does not respond to many cloud-hosting IP ranges (AWS, GCP, Azure...)". Os runners do GitHub Actions rodam na Azure. Termos do NBA.com: Bloqueado |
| NBA: alternativa | balldontlie | Proprietária | Secundário: grátis com 5 requisições/min; fontes divergem se `/stats` entra no plano grátis; desfalques não confirmados | A testar com chave grátis |
| NBA: desfalques | Relatório oficial de lesões da NBA | não verificada | Não pesquisado nesta sessão | Pendente |
| CBLOL: partidas e jogadores | Oracle's Elixir | Secundário: download gratuito para uso **não comercial** (resumo da GRID, parceira) | Bloqueado (site) | Pendente; download já tinha falhado por cota do Google Drive (catálogo, ADR-0013) |
| CBLOL: resultados (sem jogador) | Wikipédia | CC BY-SA 4.0 | Já em uso no Mundial (catálogo) | Candidata imediata para o nível de time |
| CBLOL: política da Riot | "Legal Jibber Jabber" | Secundário: anúncios passivos permitidos para pessoas físicas; proíbe projeto ligado a empresa, financiamento coletivo e paywall; Riot pode encerrar a qualquer momento | Bloqueado (site) | Ler na fonte antes de publicar. Conflita com renda futura (o dono aceitou o risco) |
| Odds históricas (Série A) | Football-Data.co.uk (`BRA`) | "My data is free", sem licença declarada (catálogo) | Secundário: odds de fechamento (sufixo `C`); colunas atuais não conferidas | Só pesquisa local, nunca publicado (catálogo) |
| Odds atuais | The Odds API | Proprietária | Secundário: 500 créditos/mês grátis; histórico custa 10×; chave da Série A não confirmada | 500 créditos não sustentam todas as competições; dá para a próxima rodada da Série A no máximo. Termos de exibição: Bloqueado |
| Cartões, escalações, eventos (futebol) | API-Football | Proprietária; catálogo anterior: "proíbe revenda; termos não lidos (403)" | Secundário: grátis com 100 requisições/dia, "all competitions and endpoints", escalações e eventos no plano básico | Cobertura de estaduais não confirmada. Termos: Bloqueado. Pode ser a fonte de cartões e escalações se os termos permitirem exibir derivados |
| Cartões 2014–2024 | Adão Duque (Kaggle v18) | GPL-2.0 (catálogo) | Já ingerido com hash (`campeonato-brasileiro-cartoes.csv`, 20.953 cartões) | **Disponível.** Falta 2025–2026 |
| Minuto dos gols (histórico) | Adão Duque (Kaggle v18), `campeonato-brasileiro-gols.csv` | GPL-2.0 | Arquivo existe na fonte, ficou fora da ingestão (catálogo) | **Disponível** para calibrar o ao vivo |
| Cartões e escalações ao vivo | ESPN (já usada no ao vivo) | Proprietária (catálogo) | Bloqueado nesta sessão; não conferido se o endpoint `summary` traz expulsões e escalações | Conferir num runner do Actions (onde a ESPN responde) |
| xG do Brasileirão | FBref | Termos da Sports Reference: Bloqueado | Secundário: a Sports Reference retirou as estatísticas avançadas (inclusive xG) após disputa com a Opta, em 20 de janeiro (ano não confirmado) | **Provavelmente sem fonte gratuita com licença.** Understat, Sofascore e FotMob: Bloqueado; não foi confirmado xG do Brasileirão em nenhuma |
| Estádios: coordenadas e altitude | Wikidata | CC0 (catálogo, já usada para cores) | Já usada no projeto | **Disponível** para altitude e distância de viagem |
| Troca de técnico (datas) | Wikipédia (páginas de temporada dos clubes) | CC BY-SA 4.0 | Não pesquisado em detalhe | Candidata; precisa medir cobertura |
| Calendário de Libertadores, Sul-Americana e Copa do Brasil | Wikipédia; football-data.org (plano grátis cobre a Libertadores? a verificar) | CC BY-SA / termos da football-data.org | Não verificado | Pendente |
| Estaduais (resultados) | Wikipédia (página de cada estadual) | CC BY-SA 4.0 | Mesmo caminho da Série B (ADR-0010) | Candidata; cobertura e qualidade variam por estado |

## Dados cedidos

Pedir autorização por escrito a mantenedores (por exemplo Leaguepedia, Oracle's Elixir, Jolpica para uso
comercial futuro, autores de datasets). A autorização vale como licença se registrada no `catalog.md` com data,
escopo e cópia do texto. Nenhum pedido foi enviado: enviar exige aprovação do dono (é comunicação externa em
nome do projeto).

## Conclusões para o dono

1. **Seleções está desbloqueada do lado dos dados**: resultados internacionais em CC0, estádios em CC0.
2. **F1 e CBLOL têm dados gratuitos, mas com licença não comercial** (CC BY-NC-SA ou equivalente). Servem
   enquanto o projeto não gera renda; quando gerar, é preciso autorização ou outra fonte.
3. **NBA é o caso mais difícil de graça**: a fonte oficial bloqueia IPs de nuvem (o nosso Actions), e as
   alternativas gratuitas são limitadas. Desfalques, essenciais para a nota por atleta, ainda não têm fonte.
4. **xG gratuito do Brasileirão provavelmente não existe** hoje com licença clara. Plano B: modelo de
   "xG de chutes" se alguma fonte licenciada trouxer finalizações.
5. **Cartões**: histórico até 2024 já está em casa; 2025–2026 dependem de API-Football ou ESPN (termos a ler).

## Fontes consultadas (2026-12-04)

- Lido na fonte: <https://raw.githubusercontent.com/jolpica/jolpica-f1/main/TERMS.md>,
  <https://raw.githubusercontent.com/br-g/openf1/main/LICENSE>,
  <https://raw.githubusercontent.com/martj42/international_results/master/LICENSE>,
  <https://raw.githubusercontent.com/martj42/international_results/master/README.md>,
  <https://github.com/swar/nba_api>.
- Secundário (resultados de busca): <https://docs.balldontlie.io/>, <https://the-odds-api.com/manage/faqs.html>,
  <https://oddspapi.io/blog/the-odds-api-free-tier-limits>, <https://www.api-football.com/pricing>,
  <https://rapidapi.com/api-sports/api/api-football/pricing>,
  <https://grid.gg/oracles-elixir-brings-cutting-edge-valorant-stats-to-esports-fans/>,
  <https://www.riotgames.com/en/legal>,
  <https://awfulannouncing.com/soccer/sports-reference-pulls-advanced-data-agreement-violation-dispute.html>,
  <https://baselight.app/u/kaggle/dataset/felipebandeiraramos_brazilian_soccer_odds_data>.
