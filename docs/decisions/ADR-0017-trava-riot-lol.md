# ADR-0017 — Trava Riot: Mundial de LoL isolado antes de monetizar o domínio principal

- Status: **proposto** (2026-12-05); parecer jurídico declarado pelo dono no adendo de 2026-12-07. Card `VitorBSP/cerebro-operacao#8` (P0, `onda:dezembro`). Decisão final do
  dono do produto; revisão dos Agentes 00 e 06 pendente (AGENTS.md).
- Responsáveis: 00 (decisão), 07 (publicação), 05 (página do LoL), 06 (validação), 08 (textos e marca).
- Complementa o ADR-0013 (Decisão 1, política "Legal Jibber Jabber") e o ADR-0014 (item 7, logos dos times).

## Contexto

O Mundial de LoL (`/mundial-lol/`) usa nomes e marcas sob a política de fãs da Riot Games. O card trata essa
política como **estritamente não comercial**. O aviso obrigatório diz que "AInda dá? foi criado sob a política…",
ou seja, cita o projeto inteiro, não só a página. Uma monetização futura no domínio principal (anúncio,
afiliado, patrocínio, assinatura) poderia ser lida como uso comercial do conteúdo de LoL publicado no mesmo
domínio e com a mesma marca.

Auditoria (2026-12-05, `main` em `98238f0`):

| Achado | Risco | Tratamento |
|---|---|---|
| `/mundial-lol/` carrega `shell.js`, `theme.js`, `competition.js`, `methods.js`, `match-popup.js`, `mobile-nav.js` e os CSS de `../assets/`, compartilhados com o site principal | um anúncio ou rastreador colocado nesses arquivos apareceria também na página do LoL | CSP restritiva na página e gate que procura marcas comerciais em todo arquivo que ela carrega (Decisão 1) |
| links "Mundial de LoL" no seletor de competições dos 5 outros sites e no rodapé do site principal | com monetização ligada, o site comercial continuaria levando ao conteúdo de LoL | passo do `publish-site` que tira `/mundial-lol` e todos os links (Decisão 2) |
| logos dos times em `apps/web-lol/assets/crests/` | marcas dos times, não da Riot (ADR-0014, item 7); nenhum logo da Riot | sem mudança; canal de retirada no rodapé mantido |
| aviso da Riot no `forecast.json` e no rodapé (`#notice`) | já checado pelo gate do ADR-0013 | sem mudança |
| `.rivals` com `minmax(300px, 1fr)` rolava 11 px na horizontal em 320 px (também no site no ar) | layout | `minmax(min(300px, 100%), 1fr)` em `competition.css` |

## Decisão 1 — Enquanto o LoL estiver no ar, a página é não comercial por construção

- `apps/web-lol/index.html` declara a CSP `default-src 'self'; script-src 'self'; connect-src 'self';
  img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; frame-src 'none'; object-src 'none';
  base-uri 'self'; form-action 'none'`. Script, iframe ou requisição de outro domínio (rede de anúncio,
  rastreador, widget de afiliado) é bloqueado pelo navegador mesmo que entre num arquivo compartilhado.
- `brasileirao.esports.noncommercial.check_noncommercial` entra no `gate` do LoL (`--shared-root apps/web`) e
  reprova: CSP ausente ou sem as diretivas obrigatórias; `<script>`/`<link>` de outro domínio; arquivo carregado
  ausente; e qualquer marca comercial (`adsbygoogle`, `googlesyndication`, `doubleclick`, `googletagmanager`,
  `google-analytics`, `gtag(`, `amazon-adsystem`, `taboola`, `outbrain`, `data-ad-client`, `data-ad-slot`,
  `affiliate`, `afiliado`, `patrocinado`, `patrocinador`) no `index.html`, no `app.js` ou em qualquer JS/CSS que
  a página carrega, inclusive os compartilhados. Gate reprovado: o LoL não entra no artefato (falha isolada do
  ADR-0013, as outras competições seguem).

## Decisão 2 — Monetização ligada no domínio principal tira o LoL do site

- Variável do repositório `MONETIZATION_ENABLED` (Settings → Variables). Com `true`, o `publish-site` não roda os
  passos do LoL e roda `python -m brasileirao.esports.cli remove-from-site --site-root _site`, que apaga
  `_site/mundial-lol`, remove os links `data-league="mundial-lol"` de todos os HTML (o rodapé do site principal
  ganhou o atributo) e **falha a publicação** se sobrar qualquer `href` ou `data-league` para `/mundial-lol/`.
- O resumo do `publish-site` mostra "monetização ligada: true/false".
- Ordem obrigatória antes de monetizar: (1) ligar `MONETIZATION_ENABLED=true`; (2) publicar e conferir que
  `/mundial-lol/` responde 404 e que o seletor não mostra o LoL; (3) só então colocar qualquer anúncio,
  afiliado ou patrocínio. Para voltar a ter o LoL num lugar não comercial, a alternativa é um site separado,
  sem a marca monetizada (decisão futura do dono, fora deste card).

## Arquivos tocados

- `apps/web-lol/index.html` (CSP), `apps/web/index.html` (`data-league` no link do rodapé),
  `apps/web/assets/competition.css` (`.rivals` em 320 px).
- `src/brasileirao/esports/noncommercial.py` (novo), `src/brasileirao/esports/cli.py` (`gate --shared-root`,
  comando `remove-from-site`).
- `.github/workflows/publish-site.yml` e a cópia em `infrastructure/github-workflows/`.
- `tests/unit/test_lol_noncommercial.py` (novo).

## Limites

- O texto atual da política da Riot não foi relido nesta entrega (o host da Riot não abre neste ambiente). A
  leitura "estritamente não comercial" vem do card #8 e do ADR-0013; o dono confirma antes de monetizar.
- A lista de marcas comerciais pega as redes mais comuns, não todas; a CSP é a trava principal.
- Não é parecer jurídico.

## Adendo de 2026-12-07 — Parecer jurídico da Riot (2026-12-06)

- **Fonte**: o dono do produto declara ter recebido, em 2026-12-06, um parecer jurídico sobre a Riot. O documento
  **não está no repositório**, e o texto da política da Riot continua `[não lido]` neste ambiente. O que segue é o
  conteúdo **declarado** pelo dono, não uma leitura verificada.
- **Conteúdo declarado**:
  1. A rota de menor risco é a da Decisão 2: `MONETIZATION_ENABLED=true` tira `/mundial-lol/` do domínio comercial
     antes de qualquer monetização. Nenhuma mudança de código é necessária.
  2. O widget embarcável (`/embed/`, card #13) e o pacote editorial/B2B de futebol (#86) ficam **fora do escopo da
     Riot**: não usam nome, marca nem dados de LoL. O widget já não inclui o LoL (`docs/architecture/embed.md`).
  3. Manter o LoL depois de monetizar exige **projeto separado**, sem a marca monetizada, e registro do projeto no
     Riot Developer Portal. É decisão futura do dono, fora deste card.
  4. Ainda segundo o parecer declarado, o *Legal Jibber Jabber* admite publicidade passiva apropriada. O que cria
     ambiguidade é dividir cabeçalho e marca com uma área PRO, patrocínio ou funil comercial. A documentação atual de
     LoL exige registro no Developer Portal para produto voltado a jogadores, mesmo sem uso da API oficial.
- **Política lida?** Não. As quatro camadas citadas no parecer (*Legal Jibber Jabber*, Termos de Serviço Brasil,
  *Developer Portal General Policies* e documentação de LoL) seguem `[não lido]` neste ambiente.
- **Consequência**: nenhuma mudança de código. O status continua **proposto**: aceitar o ADR é decisão do dono, e a
  revisão dos Agentes 00 e 06 segue pendente (AGENTS.md). O dono confirma a política vigente da Riot antes de
  monetizar.

