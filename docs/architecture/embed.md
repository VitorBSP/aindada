# Widget embarcável `/embed/` (card #13)

Página leve para rodar dentro de `<iframe>` em sites de parceiros (primeiro alvo: FUTEZ, B2B #13). Fica em
`apps/web/embed/` (`index.html`, `embed.js`, `embed.css`) e é publicada junto com o site principal em
`https://vitorbsp.github.io/aindada/embed/`.

- **Sem backend e sem cálculo novo**: lê só os arquivos já publicados pelo `publish-site`.
  - Série A: `../data/api/seasons/2026/predictions.json`.
  - Série B: `../serie-b/data/forecast.json`.
  - Escudos: o `manifest.json` de cada competição.
- **Visual**: tokens do `../assets/styles.css` (DESIGN.md), assinatura oficial com link de volta ao site, nota
  "Probabilidade não é certeza" e créditos das fontes. Sem cabeçalho, navegação ou rodapé do site principal.
- **Largura**: de 300 a 720 px sem rolagem horizontal. Abaixo de 460 px a tabela usa as siglas dos clubes.

## Parâmetros (query string)

| Parâmetro | Valores | Padrão | Efeito |
|---|---|---|---|
| `comp` | `serie-a`, `serie-b` | `serie-a` | Competição. Valor desconhecido mostra a Série A com um aviso. |
| `clube` | `club_id` do arquivo publicado (ex.: `flamengo`, `vila-nova`) | nenhum | Cartão do clube (posição, pontos e probabilidades das disputas) e linha destacada na tabela. Clube que não está na competição: aviso e tabela. |
| `tema` | `dark`, `light` | preferência do sistema | Tema de cores. |
| `compact` | `1` | desligado | Com `clube`: só o cartão. Sem `clube`: as quatro maiores probabilidades de título e de rebaixamento. |

Disputas mostradas:

- Série A: Título, G4 e Rebaixamento.
- Série B: Título, Acesso e Rebaixamento.

As faixas continentais da Série A, que dependem de cenários, ficam fora do widget e continuam no site.

## Snippet para a FUTEZ

Tabela da Série A, tema claro:

```html
<iframe
  src="https://vitorbsp.github.io/aindada/embed/?comp=serie-a&tema=light"
  title="Probabilidades do Brasileirão · AInda dá?"
  width="100%" height="1040" loading="lazy"
  style="border:0;max-width:720px;width:100%"
  referrerpolicy="strict-origin-when-cross-origin"></iframe>
```

Cartão de um clube, compacto:

```html
<iframe
  src="https://vitorbsp.github.io/aindada/embed/?clube=palmeiras&compact=1&tema=dark"
  title="Probabilidades do Palmeiras · AInda dá?"
  width="100%" height="260" loading="lazy"
  style="border:0;max-width:720px;width:100%"></iframe>
```

Altura automática (opcional). O widget manda só a própria altura em `postMessage`, sem nenhum dado do visitante:

```html
<script>
  window.addEventListener("message", function (event) {
    if (event.origin !== "https://vitorbsp.github.io") return;
    if (!event.data || event.data.type !== "ainda-da:embed-height") return;
    document.querySelectorAll('iframe[src^="https://vitorbsp.github.io/aindada/embed/"]').forEach(function (frame) {
      if (frame.contentWindow === event.source) frame.style.height = event.data.height + "px";
    });
  });
</script>
```

## Limites e garantias

- **Dados estáticos**: os números mudam quando o `publish-site` publica uma nova edição. O widget mostra a data da
  edição e "temporada encerrada" quando não há jogos restantes. Não há placar ao vivo no widget.
- **Sem rastreamento**:
  - nenhum cookie, `localStorage` ou script/requisição de terceiros;
  - a CSP da página (`default-src 'self'`, `connect-src 'self'`, `script-src 'self'`) bloqueia qualquer tentativa;
  - os links abrem em nova aba com `rel="noopener"`;
  - `referrer` limitado à origem.
- **Atribuições**:
  - Série A: "Football data provided by the Football-Data.org API" e Adão Duque (Kaggle, v18, GPL-2.0);
  - Série B: openfootball (CC0) e Wikipédia (CC BY-SA 4.0);
  - créditos completos em "Como calculamos e créditos" no site.
  - O parceiro não deve remover nem cobrir o rodapé do widget.
- **Escudos**: só os do manifesto autorizado de cada competição, sem alteração. Sem escudo, entra um marcador neutro
  com a sigla. São marcas dos clubes, usadas só para identificar; o parceiro não deve extraí-los do widget.
- **Hospedagem**: GitHub Pages, sem SLA, sujeito aos limites de uso do serviço. Conferido em 06/12/2026 com `curl -I`:
  - O Pages não envia `X-Frame-Options` nem `frame-ancestors`, por isso o widget pode ser embutido em qualquer site.
  - Restringir a parceiros exigiria outra hospedagem.
- **Uso comercial**: as licenças das fontes (football-data.org, GPL-2.0 do conjunto do Kaggle, CC BY-SA da Wikipédia)
  e a trava do Mundial de LoL (ADR-0017) precisam ser revistas antes de um acordo pago. O LoL não está no widget.
