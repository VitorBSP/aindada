# Páginas estáticas indexáveis (card #132)

O app (`apps/web/index.html`) monta tudo no navegador a partir de rotas com `#`, e buscadores não
indexam o que fica depois do `#`. Este gerador cria quatro páginas HTML leves, com título, descrição,
`canonical` e Open Graph próprios, a partir do `predictions.json` **já publicado**:

| Página | Conteúdo | Leva ao app em |
|---|---|---|
| `/disputas/titulo/` | probabilidade de título de cada clube | `#/classificacao/titulo` |
| `/disputas/libertadores/` | G4 e faixa da Libertadores entre os cenários externos | `#/classificacao/libertadores` |
| `/disputas/rebaixamento/` | probabilidade de rebaixamento | `#/classificacao/rebaixamento` |
| `/rodada-atual/` | primeira rodada com jogo pendente (probabilidades 1-X-2) ou, com a temporada encerrada, os placares da última | `#/jogos` |

Também gera `sitemap.xml` na raiz do site, com a home e as quatro páginas.

## Regras

- **Paridade com a edição:** nenhum número é recalculado. As porcentagens saem dos campos do snapshot
  (`title`, `top4`, `libertadores_total.min/max`, `relegation`, `p_home/p_draw/p_away`) e são formatadas
  pelas mesmas regras de `pct` e `scenarioValue` do `app.js`. Um teste executa o `pct` do app com Node e
  compara com o do gerador.
- Libertadores em faixa ("X a Y"), nunca com probabilidade por cenário (regra de integridade do AGENTS.md).
- Texto: "probabilidade", nunca "chance" (D-046), e a nota "Probabilidade não é certeza".
- O rodapé repete as atribuições do app: football-data.org, Adão Duque v18 (GPL-2.0) e "Pedir a retirada" dos escudos.
- O estilo usa `styles.css` e `assets/seo.css`, este só com os tokens do DESIGN.md. O tema claro ou escuro vem de `theme.js`, a mesma chave do app.
- Um snapshot com `is_synthetic: true` é recusado.
- O gerador não altera `index.html`, `/conhecer/`, `embed/` nem os scripts do app. As rotas com `#` continuam como estão.

## Como gerar

```bash
python -m brasileirao.cli seo-pages \
  --predictions _site/data/api/seasons/$SEASON/predictions.json \
  --site-dir _site \
  --base-url https://vitorbsp.github.io/aindada/
```

`--base-url` é usada só no `canonical`, no `og:url` e no `sitemap.xml`. Os links internos são relativos.

## Integração com a publicação (ainda não ligada)

Para evitar conflito com outros PRs abertos, o `publish-site.yml` **não foi alterado**. Quando o dono
aprovar, a integração prevista é um passo logo depois de "Checagens do artefato", com o snapshot já
validado pelo gate G1–G5:

```yaml
      - name: Páginas estáticas indexáveis (card #132)
        run: >-
          python -m brasileirao.cli seo-pages
          --predictions "_site/data/api/seasons/$SEASON/predictions.json"
          --site-dir _site
```

O passo é barato (menos de 1 s) e não depende de rede.

## Limites conhecidos

- **Sem `robots.txt` próprio:** o site vive em `vitorbsp.github.io/aindada/`, e o `robots.txt` que vale é
  o da raiz do domínio, que o projeto não controla. O sitemap precisa ser enviado ao Search Console à mão.
- As páginas só mudam a cada nova publicação. Entre duas edições, mostram a edição anterior, e a data aparece no topo de cada página.
- Só cobre a Série A. Série B, ligas e Champions ficam para depois.
- Não há página por clube nem por rodada passada: só a rodada atual.
