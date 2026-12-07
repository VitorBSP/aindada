# ADR-0019 — Plataforma multiesporte e ordem das próximas competições

- Status: **proposto** pelo Agente 00 (2026-12-04). A ordem das competições e as escolhas de dados foram
  **decididas pelo dono** no chat (2026-12-04); a arquitetura abaixo ainda precisa de revisão do 06 antes do
  primeiro código. **Nada implementado.**
- Responsáveis: Agente 00 (arquitetura), 01 (fontes), 02 (modelos), 03 (regulamentos), 04 (contrato do
  snapshot), 06 (validação).
- Relacionados: ADR-0010 (Série B), ADR-0011 (ligas europeias), ADR-0012 (Champions), ADR-0013 (Mundial de
  LoL), ADR-0018 (registro prospectivo), `docs/data-sources/levantamento-fase-0.md`,
  `docs/methodology/sinais-contextuais.md`, `docs/methodology/eliminatorias-2030.md`.

## Decisões do dono (2026-12-04)

1. **Ordem**: Seleções (Termômetro para a Copa de 2030) → NBA → Estaduais → CBLOL → Fórmula 1.
2. **Junto com Seleções, no futebol**: cartão vermelho e minutos no ao vivo, comparação com odds e teste dos
   sinais contextuais.
3. **Estaduais**: todos os estados com clubes na Série A ou na Série B.
4. **Restrições de licença** (Riot, marca Fórmula 1, licenças não comerciais): não mudam a prioridade.
5. **Custo zero** até o projeto gerar renda.
6. **Dados**: buscar cartões; medir os fatores "subjetivos" por sinais objetivos; testar nota individual e
   escalação real primeiro em NBA, CBLOL e F1 e levar o aprendizado ao futebol; xG de fonte gratuita; odds
   entram como sinal (com as salvaguardas de `sinais-contextuais.md`). Fontes gratuitas, incluindo dados
   cedidos com autorização por escrito.

## Contexto

Cada competição nova foi feita com um pacote próprio (`serie_b/`, `leagues/`, `europe/`, `esports/`), com
cópias parciais do motor da Série A. Para mais cinco competições, de quatro esportes, copiar de novo multiplica
a manutenção. O que muda de um esporte para outro é pouco e bem localizado.

## Proposta de arquitetura

Três camadas, com contratos tipados:

| Camada | O que faz | Exemplos |
|---|---|---|
| **Comum** | ratings da família Elo (com variância por participante quando o 02 adotar), registro prospectivo (ADR-0018), gate de publicação, proveniência, contrato do snapshot | já existe espalhado; consolidar sem mudar números |
| **Por esporte** (modelo de resultado) | transforma forças em probabilidade de resultado | futebol: gols (Poisson/COM-Poisson); basquete: margem de pontos; LoL: mapa e série MD1/MD3/MD5; F1: ordem de chegada (tipo Plackett-Luce) com abandono |
| **Por formato** (simulador) | sorteia a competição e aplica o regulamento | pontos corridos; grupos + mata-mata (ida e volta, pênaltis); temporada regular + play-in + playoffs; campeonato por pontos de corrida |

Nível de atleta (nota individual e escalação), primeiro em NBA, CBLOL e F1:

- **NBA**: força do time = soma ponderada pelos minutos esperados de cada jogador; desfalque conhecido antes da
  data de referência muda a força. Sem a lista de desfalques, o modelo fica só no nível do time.
- **CBLOL**: força do elenco a partir dos jogadores; troca de elenco entre etapas parte da força dos jogadores
  que chegaram, não da marca do time.
- **F1**: separar força do piloto e do carro (equipe); companheiros de equipe são a comparação direta.
- **Futebol**: só depois do aprendizado acima e com fonte de escalações e minutos com licença.

Regras que continuam valendo em todas as camadas: semente e versões registradas; validação temporal (nenhum
dado posterior à data de referência, inclusive escalações e desfalques); escolha de modelo só na validação;
nenhum resultado fictício; fonte só com licença registrada no catálogo.

## Consequências

- Primeiro passo de código (quando o dono pedir): extrair a camada comum **sem mudar nenhum número publicado**
  (o 06 compara snapshots antes e depois, byte a byte nos campos numéricos).
- Seleções usa a camada comum + futebol + pontos corridos (CONMEBOL); é o melhor primeiro caso porque
  reaproveita quase tudo.
- Calendário: os estaduais começam em janeiro. Com NBA antes na fila, os estaduais tendem a estrear com a
  competição em andamento; o site deve dizer desde quando as previsões existem.

## Pendências

1. 06: revisar esta proposta antes do primeiro código.
2. 01: fechar o levantamento de fontes (`levantamento-fase-0.md`), lendo os termos oficiais que ficaram
   bloqueados nesta sessão.
3. 03: regulamento das eliminatórias de 2030 (`eliminatorias-2030.md`) e dos estaduais de 2027.
4. 08: nome e apresentação de F1 e CBLOL (marcas de terceiros), e o aviso de fã da Riot.
