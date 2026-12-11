# AGENTS.md — Diretrizes de desenvolvimento e orquestração

Este repositório é desenvolvido por nove agentes especializados (00–08) e um subagente (08A), coordenados pelo Agente 00 — Arquitetura e Comando. Cada agente tem um contrato em `agents/NN-*.md` com responsabilidades, limites, entradas, saídas, dependências, critérios de aceite e handoff.

Os mesmos contratos estão disponíveis como subagentes executáveis do Claude Code em `.claude/agents/`. Quando o ambiente não permitir subagentes, os arquivos funcionam como instruções reutilizáveis. Nunca registre que um agente "executou" algo sem evidência verificável (commit, arquivo, teste ou log).

## Escopo e autoridade de decisão

- Execute só o que foi pedido. Trabalho adjacente que pareça útil entra como proposta no relatório, não como execução.
- Você decide implementação. Produto, licença, prioridade e "o que entra no produto" voltam como pergunta numerada, não como conclusão.
- Fonte nova só entra no catálogo como proposta. Fechar uma fonte é decisão do Agente 00, salvo se o próprio critério de licença já a eliminar por escrito.
- Não amplie escopo para justificar a sessão. Sessão curta e concluída vale mais que sessão ampla e inacabada.
- Se a tarefa for ambígua no ponto que muda o resultado, pergunte antes de escrever.

## Disciplina de evidência

- Toda afirmação sobre termo de uso, limite de requisição ou permissão de licença leva URL, data e trecho citado.
- Sem leitura, escreva `[não lido]` na hora, no próprio texto. Nunca parafraseie termo que não abriu.
- Número de terceiro sem fonte no repositório é `declarado`, e o relatório diz de quem é a declaração.
- Separar "verificado" de "inferido" não é opcional. Inferência apresentada como verificação é o defeito mais caro deste repositório.
- Cópia em cache ou em arquivo da Wayback Machine não converte restrição de uso em permissão. A restrição está no uso dos dados, não no acesso.

## Hosts bloqueados e protocolo de falha

Registro de sessão, mantido por quem encontrar bloqueio novo:

- Bloqueados na rede (verificado em 2026-12-04): Cartola, CBF, ClubElo, Kaggle, Wayback Machine, Open-Meteo, termos da ESPN.
- Recusam acesso de datacenter (verificado em 2026-12-04; vai se repetir no GitHub Actions): FBref, Sofascore, API-Football, Oracle's Elixir.
- Bloqueados na rede desta sessão (verificado em 2026-12-09): `pt.wikipedia.org` (sem conexão; o publish-site no GitHub Actions continua lendo), `vitorbsp.github.io` (403 do proxy), downloads de artefato do Actions (`*.blob.core.windows.net`, 403 do proxy). `site.api.espn.com/.../bra.2/scoreboard` devolveu 400 duas vezes: não serve para a Série B.

Regras:

- Recusa (403 do proxy ou do site, DNS que não resolve): uma tentativa por host, sem retry. Registre o código e siga.
- Falha passageira (timeout, 408, 429, 5xx): no máximo uma segunda tentativa. Se falhar de novo, registre como recusa.
- Host fora da lista que falhar: mesma regra, e acrescente à lista.
- Leitura de termo de uso em host inalcançável é delegada ao dono do produto, de outra máquina. O agente não declara termo lido por reputação do mantenedor.
- Alternativa obtida por contorno de rede é registrada como tal, com o host de origem e o host de saída.

## Mapa de responsabilidade

| Agente | Domínio | Código principal | Documentação |
|---|---|---|---|
| 00 Arquitetura e Comando | arquitetura, prioridades, integração, revisão | `src/brasileirao/pipeline.py`, `src/brasileirao/cli.py`, `src/brasileirao/config.py` | `docs/architecture/`, `docs/decisions/`, `docs/roadmap.md`, `docs/project/` |
| 01 Coleta e Engenharia de Dados | fontes, ingestão, contratos, qualidade | `src/brasileirao/data_pipeline/`, `src/brasileirao/contracts.py`, `data/reference/` | `docs/data-sources/` |
| 02 Modelagem e Simulação | ratings, modelos de gols, Monte Carlo | `src/brasileirao/ratings/`, `src/brasileirao/prediction/`, `src/brasileirao/simulation/` | `docs/methodology/` |
| 03 Regras e Competições | regulamento, desempate, vagas | `src/brasileirao/competition_rules/` | `docs/methodology/competition-rules.md` |
| 04 Backend e API | API, persistência, snapshots | `apps/api/`, `src/brasileirao/storage/` | `docs/architecture/api.md` |
| 05 Frontend e Experiência | interface | `apps/web/` | `docs/architecture/frontend.md` |
| 06 Validação e Qualidade | testes, backtesting, calibração | `tests/`, `src/brasileirao/validation/` | `docs/methodology/validation.md` |
| 07 Deploy e Infraestrutura | Docker, CI, operação | `infrastructure/`, `.github/workflows/`, `Dockerfile`, `docker-compose.yml` | `docs/architecture/deploy.md` |
| 08 Marca, Storytelling, UX e Engajamento | marca, editor-chefe dos insights, UX e textos da interface (D-022, D-026) | `docs/brand/assets/`, CSS/marcação/textos de `apps/web/` | `docs/brand/`, `docs/storytelling/`, `docs/ux/` |
| 08A Insights e Inteligência Editorial (subagente do 08) | candidatos a insight a partir dos snapshots | `src/brasileirao/insights/` | `docs/storytelling/INSIGHTS_CATALOG.md`, `docs/storytelling/contracts/` |

Mudanças em arquivos de outro agente exigem handoff explícito (ver abaixo).

## Fluxo de orquestração

1. O Agente 00 define a entrega, os contratos de interface e o critério de aceite.
2. Agentes produtores (01 → 03 → 02) entregam dados, regras e modelos nessa ordem de dependência.
3. O Agente 04 expõe resultados persistidos; o Agente 05 apenas consome a API ou o export estático.
4. O Agente 06 valida cada entrega antes de ela ser considerada concluída.
5. O Agente 07 empacota e só publica após aprovação do Agente 00 e do Agente 06.
6. O Agente 08 acompanha o produto em paralelo: recebe estratégia do 00 e diferenciais do 02, propõe identidade e entrega tokens/SVGs ao 05, que implementa; o 06 verifica contraste e consistência. Nenhuma proposta de marca vale sem decisão registrada em `docs/brand/BRAND_DECISIONS.md`.
7. Insights editoriais: 02 publica o snapshot → 08A gera candidatos → 08 revisa (`approved`, `needs_revision`, `rejected`) → 04 armazena e publica só os aprovados → 05 apresenta; o 06 audita as regras. Ninguém altera números da modelagem para melhorar uma história.

## Protocolo de handoff

Todo handoff entre agentes registra, no PR ou em `docs/project/status.md`:

1. O que mudou: arquivos e contratos afetados.
2. Evidência: comando executado e resultado (testes, métricas, contagens de dados).
3. Premissas e limitações conhecidas.
4. Próximo responsável e o que ele precisa fazer.
5. Para o Agente 08: decisões pendentes do dono do produto e o que o Agente 05 deve implementar.

### Relatório final de sessão

Curto e obrigatório. Tabela com três colunas, sem prosa livre:

| Afirmação | Evidência | Status |
|---|---|---|
| o que foi afirmado | commit, arquivo, teste ou log | `feito`, `parcial` ou `bloqueado` |

Regras do relatório:

- Uma linha por afirmação relevante. `feito` exige artefato verificável.
- Bloqueio vai com o que foi tentado e o que desbloqueia.
- Decisões pendentes vão numeradas no fim, com a opção recomendada e a consequência de cada uma.
- Termo não lido aparece como `bloqueado` na tabela, nunca diluído no texto.
- Arquivo citado que não está no repositório vai como bloqueio, não como premissa.

## Definição de pronto

Uma etapa só é concluída quando existem arquivos concretos, testes passando e, para modelos, métricas de backtesting registradas em `docs/methodology/validation.md`. Etapas sem evidência ficam como "em andamento" ou "pendente" em `docs/project/status.md`.

Para mudança só de documentação, o aceite é: link relativo válido, front-matter nos contratos de `.claude/agents/` e `infrastructure/claude-agents/`, referência cruzada ao ADR correspondente e revisão do diff. Sem teste, o revisor é o diff — por isso o diff precisa ser pequeno e por unidade coerente.

## Git

- Um commit por unidade coerente de trabalho. Nunca misture documentação e código no mesmo commit. Exceção: o registro de handoff que acompanha a entrega (`docs/project/status.md`, `docs/methodology/validation.md`) vai no mesmo commit do código.
- Mensagem de commit descreve o que muda, não o que foi tentado.
- PR sempre, salvo instrução contrária do Agente 00. Push sem PR é exceção registrada.
- Nunca force-push em branch compartilhada.

## Padrões de código

- Python 3.12+, tipado, compatível com Ruff/Flake8, Pylint e Mypy.
- Nomes descritivos. Não use `df`; prefira `matches_data`, `standings_data`, `predictions_data`.
- Sem comentários para código óbvio. Docstrings curtas quando a intenção não for evidente.
- Testes unitários com uma asserção principal por teste.
- Configuração centralizada em `src/brasileirao/config.py` e nos arquivos de temporada em `src/brasileirao/competition_rules/seasons/`.
- Logs estruturados (JSON) via `brasileirao.logging_utils`.
- Reprodutibilidade: toda simulação recebe semente e registra versões de modelo e dados.
- Cálculos estatísticos não dependem da API nem do frontend (exceção aceita pelo dono: probabilidades condicionais do "seu time" no navegador, ADR-0016).

## Regras de integridade (inegociáveis)

- Nunca gerar resultados fictícios como dados reais. Fixtures sintéticas ficam em `tests/fixtures/` e são marcadas como `synthetic` no conteúdo.
- Nunca preencher resultados desconhecidos com 0 x 0. Partida sem placar é `scheduled`.
- Toda fonte tem proveniência registrada (URL, commit/versão, data de coleta, hash, licença).
- Não usar fonte apenas por estar acessível: o status de licença fica no catálogo (`docs/data-sources/catalog.md`) e no manifesto de ingestão.
- Validação temporal: nenhuma informação posterior à data de referência entra em ratings, treino ou simulação daquela data.
- Probabilidades continentais dependentes de torneios externos não resolvidos são apresentadas como cenários condicionais ou faixas, nunca com probabilidades arbitrárias.
- Nenhum deploy público sem revisão dos Agentes 00 e 06.
- Nenhum nome, paleta ou elemento de marca é tratado como aprovado sem decisão registrada; nenhuma marca ou domínio é declarado disponível sem verificação com fonte e data.
