# Análise do legado: marca-storio

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

## 1. Ativos a copiar

Base: `/home/user/storio-backend/src/storio_backend/static/`

| Ativo | Caminho | Tamanho | Uso |
|---|---|---|---|
| Logo horizontal | `static/storio-logo-app.png` | 33.011 B, PNG RGBA 529×150 | Barra lateral (38 px de altura, site.css:250), entrada (46 px, :168; 38 px em `.center`, :222), celular (26 px, :999), gaveta (30 px, :1011), páginas públicas/Termos (30 px, :866/:1066). O fundo `#020d1f` está dentro do PNG, então ele só funciona sobre azul-noite (guia:23). |
| Ícone / favicon | `static/icon.png` | 4.708 B, PNG 512×512 (colormap) | `<link rel="icon">` (base.html:8). Também serve de ícone de janela do app. |
| Sora | `static/fonts/sora.woff2` | 25.240 B | Fonte variável, pesos 600–700 |
| IBM Plex Sans | `static/fonts/plexsans.woff2` | 40.240 B | Fonte variável, pesos 400–600 |
| IBM Plex Mono 400 | `static/fonts/plexmono-400.woff2` | 10.052 B | |
| IBM Plex Mono 500 | `static/fonts/plexmono-500.woff2` | 10.060 B | |
| IBM Plex Mono 600 | `static/fonts/plexmono-600.woff2` | 10.120 B | |
| Ícones SVG | `templates/_icons.html` | 23 linhas | Macro Jinja, veja a seção 3 |
| Ícones de tipo de arquivo | `templates/_arquivo.html` | macros `file_kind`, `file_icon`, `ui_icon` | `ui_icon` tem: back, check, clock, download, edit, lock, play, unlink, warn. Os tipos de arquivo são folder, video, audio, image, doc, archive e file. |

Não levar: `ia.js`, `pagar.js`, `review.js` e `terms-of-use.pdf` (232 KB), que servem só ao painel web.

**@font-face exatas** (site.css:6-10). Todas são `font-style: normal` e `font-display: swap`. **Nenhuma usa `unicode-range`.**
```css
@font-face { font-family:'Sora'; font-weight:600 700; src:url('fonts/sora.woff2') format('woff2'); }
@font-face { font-family:'IBM Plex Sans'; font-weight:400 600; src:url('fonts/plexsans.woff2') format('woff2'); }
@font-face { font-family:'IBM Plex Mono'; font-weight:400; src:url('fonts/plexmono-400.woff2') format('woff2'); }
@font-face { font-family:'IBM Plex Mono'; font-weight:500; src:url('fonts/plexmono-500.woff2') format('woff2'); }
@font-face { font-family:'IBM Plex Mono'; font-weight:600; src:url('fonts/plexmono-600.woff2') format('woff2'); }
```
- O preload só vale para plexsans e sora, com `crossorigin` (base.html:9-10).
- Meta `theme-color #020d1f` (base.html:6).
- O guia cita capturas em `docs/identidade-visual/*.png`. **Essa pasta não existe** nem em `/home/user/storio-backend/docs/` nem em `/home/user/storio-archiver/docs/`.

## 2. Estrutura do CSS (`site.css`, 1317 linhas, um arquivo só e sem camadas)

O arquivo é organizado por seções comentadas, mas foi crescendo por acréscimos datados ("11/11", "24/11"…), e várias regras são sobrescritas mais abaixo.

1. **Fontes**: :6-10.
2. **Tokens `:root`**: :12-59. São iguais aos do guia, seção 14, e ainda têm `--accent-bright: #5fd4c9` (:27). Os tokens cobrem cores de superfície, texto, acento e estados (cheio/soft/line), barra lateral (`--side-*`, `--side-width: 248px`), raios 8/12/16, 3 sombras, 3 famílias de fonte e `color-scheme: dark`.
3. **Reset e base**: :61-80.
   - `* { box-sizing: border-box }`.
   - `body` com 14px, line-height 1.55 e antialiased.
   - `h1-h3` em Sora com `letter-spacing: -.015em` e `text-wrap: balance`.
   - Utilitários `.mono` (12.5px), `.dim`, `.faint`, `.small`, `.nowrap`, `.sr-only`.
   - `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }`.
4. **Botões e campos**: :90-133.
5. **Avisos e etiquetas**: :135-157.
6. **Entrada (auth)**: :159-235.
7. **Casca do painel e sidebar**: :237-303.
8. **Números de destaque**: :305-325.
9. **Painéis e tabelas**: :327-352.
10. **Wizard, cota e workspaces**: :354-440.
11. Atividade, `dl.kv`, details, preços e uso: :441-548.
12. Acessos, combo e dialog: :550-632.
13. **Progresso**: :634-681.
14. Responsivo geral: :716-724.
15. **fit-page**: :805-826.
16. Termos, admin, ajuda, idioma: :863-970.
17. Gaveta do celular: :983-1031.
18. Tour: :1033-1054.
19. Páginas públicas, tipos de arquivo, revisão: :1056-1217.
20. Chat da IA: :1226-1317.

**Componentes centrais**

- **Botões** (:91-108). `.btn` e `button` compartilham a mesma regra: inline-flex, gap 6px, `padding:8px 14px`, 13px peso 500, fundo `--surface-2`, borda `--border-strong`, transição .15s. O hover deixa borda `--accent`, texto `--accent-strong` e fundo `--accent-soft`.
  - Variantes: `.primary` (fundo `--accent-fill`, texto #fff, peso 600), `.danger` (transparente com `--danger-line`), `.ghost` (sem borda, `--text-dim`), `.sm` (5×10, 12.5px), `.block` (width 100%, padding 11px, 14px).
  - Desabilitado: `opacity:.5; pointer-events:none`.
  - Ícone dentro do botão: `.btn svg` com 15px e stroke 2 (:1088-1090).
  - Atenção: a regra estiliza **todo** `<button>`. Botões especiais como `.side-exit`, `.sort-btn{all:unset}` e `.lang-switch button` precisam desfazer esse estilo.
- **Campos** (:110-133).
  - `label` é block, 12.5px peso 500, `--text-dim`, margem `16px 0 6px`.
  - Os inputs text/email/password/number/search, `select` e `.fld` usam fundo `--field`, borda forte, raio 8 e `padding:9px 11px`. No foco ganham borda accent e `box-shadow:0 0 0 3px var(--accent-soft)`.
  - `select` não tem aparência nativa: a seta é feita com dois `linear-gradient`.
  - Outros: `.hint`, `.inline-form`, `.form-row` (grid `auto-fit minmax(190px,1fr)`), `.form-actions`, `.check` (pílula; `:has(input:checked)` fica teal suave), `.check-line`, e checkbox próprio com `clip-path` (:605-611).
  - `.field-msg` com `.err`, `.ok` (prefixo "✓ ") e `.wait` (:376-381).
- **Painel** (:328-337). `.panel` usa surface, borda, raio 12, `overflow:hidden` e `--shadow-card`. Partes:
  - `.panel-head`: flex, padding 14px 20px, borda inferior, `h2/h3` Sora 15px/600, `.right` com margin-left auto.
  - `.panel-body`: 18px 20px.
  - `.panel-foot`: 12px 20px, fundo surface-2, 12.5px, faint.
  - `.panel.danger-zone`: borda vermelha.
  - `details.panel > summary` com +/– (:457-461).
- **Cartão de número** (:305-321).
  - `.metrics-grid` com `repeat(4, minmax(0,1fr))` e gap 14.
  - `.metric-card`: padding 18px 20px 16px; `a.metric-card:hover` sobe 1px e ganha `--shadow-hover`.
  - `.lbl`: 11px, CAIXA ALTA, `.09em`, com `::before` 7×7 raio 2 teal.
  - `.val`: Sora 700 28px, `-.02em`, `tabular-nums`. Variantes `.val.text` (19px), `.val.danger` e `.val.small-val` (16px, :893).
  - `.foot`.
  - Estados `.metric-card.warn`/`.err` (gradiente da cor `soft` → surface 70%) e `.attention` (:891).
- **Tabela** (:339-352, 544, 842).
  - `th`: 11px, CAIXA ALTA, `.08em`, faint, 600, padding 10px 20px, fundo surface-2.
  - `td`: 12px 20px, borda inferior. Hover da linha `tbody tr:hover td { background: surface-2 }`.
  - `td .sub` para a segunda linha; `td.actions` à direita; `th.num`/`td.num` à direita com tabular-nums.
  - `.table-wrap { overflow-x:auto }`.
  - `tfoot .total-row td { position:sticky; bottom:0; background:surface-2 }`.
  - Ordenação visual em :746-756: `.sort-btn`, e `.sort-arrow::after` com ↕ ↑ ↓ conforme `th[aria-sort]`.
- **Tag** (:148-157). `.tag` é inline-flex, 12px, `2px 9px`, raio 20, fundo surface-3. Variantes `.accent`, `.good`, `.warn`, `.danger`; `.tag .dot` é um ponto de 6px em currentColor. Relacionados:
  - `.pill-dot` com `.warn`/`.danger`/`.idle` (7px com anel de 3px, :259-262).
  - `.count-badge` (:704).
  - `.chip`/`.chip.on` (:909-911).
  - `.side-badge` "BETA" (:1227).
- **Alert** (:136-146). `.alert` tem raio 12, padding 12px 16px, 13.5px e `border:1px solid; border-left-width:4px`. Variantes `.ok`, `.warn`, `.error`, `.info`, com texto claro #b4f1cb / #f8d993 / #fab3be / #bdeee9; `.alert-actions` fica abaixo do texto. Relacionados: `.info-note` + `.info-icon` (:829-831) e `.region-tip` (:382-387).
- **Barra de uso** (:531-540). `.usage` é coluna com gap 5. `.usage-bar` tem 6px, fundo surface-3, raio 3; o preenchimento `i` é accent, `i.warn` usa **#e0a100** escrito direto e `i.full` usa danger. `.usage.big` tem 10px; `.usage .sub`, `.usage-text strong` em mono 600. HTML no macro `_estimate.html:52-64`: `<div class="usage"><div class="usage-bar"><i style="width:N%" class="warn|full"></i></div><span class="sub">X de Y</span></div>`.
- **Dialog** (:574-589, 619, 732-736).
  - `dialog.modal`: `width:min(560px, calc(100vw - 32px))`, `max-height:min(640px, calc(100vh - 48px))`, raio 16, `--shadow-pop`. `[open]` é flex e `::backdrop` é `rgba(4,8,18,.72)`.
  - Estrutura: `.modal-head` (h2 17px, borda inferior), `.modal-body` (16px 22px 18px), `.modal-foot` (flex-end, gap 8, borda superior).
  - `.confirm-modal` tem 420px; `.calc-modal`, 500px. Com `> form` em flex coluna, só a lista rola (`.grant-rows`).
- **Janela em passos** (:357-375).
  - `dialog.modal.wizard` com 520px e `margin-top:max(24px,16vh)`.
  - `.wizard-steps li`: flex:1 e `border-top:2px solid surface-3`. A bolinha `span` tem 18px; o estado `.active` fica com borda accent e bolinha accent-fill; `.done` fica accent-line/soft.
  - `.wizard-step` é um fieldset. Com `.is-stepped .wizard-step { min-height:156px; animation: step-in .22s }`, e `@keyframes step-in` vai de opacity 0 + `translateX(10px)`. Sem JS, os passos aparecem empilhados com borda entre eles.
  - Cartões de escolha `.region-card` / `.choice-grid` (rádio próprio com `border:4px solid accent` quando marcado) e `.storage-card.disabled` (opacity .55).
- **Progresso com anel** (:634-681; HTML em `templates/workspace.html:14-35`).
  - `.create-progress`: max 520px, padding 40px 36px 32px, borda accent-line, raio 16. O `::before` é um brilho radial teal com `animation: glow 3.2s`.
  - `.cp-ring`: 132px. O SVG está `rotate(-90deg)`, com `circle r=52 pathLength="100"` e stroke-width 7. `.cp-ring-fg` usa `stroke-dasharray:100`, e o progresso é feito trocando `stroke-dashoffset`; leva `drop-shadow` teal.
  - `.cp-pct`: Sora 28 centralizado. `.cp-check` é um ✓ que entra com `cubic-bezier(.3,1.6,.5,1)`.
  - `.cp-title` (22px), `.cp-sub`, `.cp-when-busy`/`.cp-when-done`.
  - `.cp-steps li` com `.cp-dot` de 18px e linha vertical `::after` de 2px. `.active` aplica `pulse 1.2s`; `.done` deixa a bolinha accent-fill com ✓ em clip-path.
  - `.cp-actions` só aparece com `.is-done`, que também deixa anel, bolinhas e borda verdes.
- **Vazio** (:351-352). `.empty` tem padding 28px 20px, faint, centralizado; `.empty strong` é block, `--text-dim`, 14px. Para listas filtradas sem resultado há a linha `tr.grant-none`/`.grant-none`.
- **Barra lateral** (:238-293). Detalhada na seção 4.
- **fit-page** (:805-826). Detalhado na seção 4.
- Outros reaproveitáveis:
  - `.activity` (lista com `time` em mono 11px, :441-445).
  - `dl.kv` (grid `max-content 1fr`, :447-449).
  - `.plain-list` (:463-464).
  - `.combo`/`.combo-list` (select com busca, :557-567).
  - `.ws-grid` (`auto-fill minmax(270px,1fr)`) e `.ws-card` com `.ws-icon` 38px em side-bg (:428-439); `.ws-card-link::after` estica o link sobre o cartão (:789-794).
  - `.fi-*` cores por tipo de arquivo (:1092-1105).
  - Quadrados de ícone `.est-icon` / `.sh-badge`.

## 3. Ícones

- **Formato:** `_icons.html` é um **macro Jinja** `icon(name)`, um `if/elif` que devolve um `<svg viewBox="0 0 24 24" aria-hidden="true">` inline com `<path>`/`<rect>`/`<circle>`. **Não é sprite `<symbol>`.** Uso: `{% from "_icons.html" import icon %}` + `{{ icon("painel") }}` (app.html:3, 65).
- **Ids, 20 no total** (:2-21): `painel`, `workspaces`, `acessos`, `usuarios`, `compartilhamentos`, `atividade`, `pagamento`, `organizacoes`, `download`, `tour`, `ajuda`, `comeco`, `valores`, `prazos`, `mac`, `windows`, `conta`, `suporte`, `ia`, `sair`.
- **Estilo:** os SVGs não trazem fill nem stroke. O estilo vem do CSS do contexto, por exemplo `.side-link svg { width:18px; height:18px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round }` (:272), e regras parecidas em `.ws-icon svg`, `.est-icon svg`, `.fi svg`, `.sh-badge svg`. A exceção é `.btn svg`, com stroke 2.
- **Outros SVGs inline** fora do macro: hambúrguer e X da gaveta (app.html:23, :32, com stroke 2 inline), anel e ✓ do progresso (workspace.html:16-21), `ui_icon` e `file_icon` em `_arquivo.html`, o "G" colorido do Google em `_google_logo.html`.
- **Como reutilizar em HTML puro:**
  - Converter cada ramo em `<symbol id="i-painel" viewBox="0 0 24 24">…</symbol>` num `icons.svg`, ou inline no topo do `index.html`.
  - Usar `<svg class="ic" aria-hidden="true"><use href="#i-painel"/></svg>`.
  - Ter uma única regra `.ic { width:1.125em; height:1.125em; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round }`.
  - O archiver vai precisar de ícones novos no mesmo traço 24×24 / 1.8: fita, drive, job, log, planilha.

## 4. Layout do console

**Shell** (app.html:16-107):
```html
<div class="app-shell">
  <aside class="sidebar">
    <button class="side-toggle" data-menu-toggle aria-expanded aria-controls="side-panel">☰</button> <!-- só celular -->
    <a class="side-brand"><img src="storio-logo-app.png" alt="Storio"></a>
    <span class="side-top-org"><span class="pill-dot …"></span><span>Org</span></span>           <!-- só celular -->
    <div class="side-panel" id="side-panel" data-menu-panel>   <!-- display:contents no desktop -->
      <div class="side-panel-head"><img><button class="side-close" data-menu-close>×</button></div>
      <div class="side-org"><span class="side-label">Organização</span><span class="side-org-name">…</span>
        <div class="side-status"><span class="pill-dot"></span>Organização ativa</div></div>
      <nav class="side-menu" aria-label="Principal">
        <a class="side-link active" aria-current="page" data-tour="…">{svg}<span>Painel</span></a>…
        <span class="side-label side-sep">Suporte</span><a class="side-link support">…</a></nav>
      <nav class="side-menu side-help">download / ajuda / <button class="side-link side-tour" data-tour-start></nav>
      {lang-switch .side-lang}
      <div class="side-user"><a class="side-who"><span class="side-avatar">A</span>
        <span class="side-who-text"><strong>Nome</strong><small>Dispositivos e senha</small></span></a>
        <form><button class="side-exit">{sair}</button></form></div>
    </div>
    <div class="side-backdrop" data-menu-close></div>
  </aside>
  <div class="main"><main class="content fit-page">{flash .alert}{conteúdo}</main></div>
</div>
```

**Regras da casca:**
- `.app-shell { display:grid; grid-template-columns: var(--side-width) minmax(0,1fr); min-height:100vh }` (:238).
- `.sidebar`: sticky top 0, `height:100vh`, `overflow-y:auto`, flex coluna com gap 18, padding 22px 14px 14px, e brilho `radial-gradient(420px 320px at 0% 100%, rgba(95,212,201,.12), transparent 70%)` sobre `--side-bg` (:240-247).
- `.side-link.active::before`: filete de 3px em `left:-14px` (:278).
- `.side-help { margin-top:auto }` empurra ajuda e usuário para baixo (:946).
- No desktop, o fundo da coluna é pintado no `.app-shell` com `linear-gradient(90deg…)` para cobrir páginas longas e impressão (:975-981).

**Conteúdo e cabeçalho de página:**
- `.content`: flex coluna, gap 22, padding `34px 40px 64px`, `max-width:1180px; margin:0 auto` (:296).
- `.page-head`: flex com `align-items:flex-end` e wrap. Dentro: `h1` 700 26px; `.sub` 14px dim com `max-width:72ch`; `.head-actions` (botões abaixo do texto) ou `.actions` (margin-left auto); `.crumbs` (:297-303).
- Grades: `.split-2` (`1.45fr 1fr`, :323), `.split-even` (`1fr 1fr`, :834), `.stack`.

**fit-page** (:805-826 + site.js:548-623). Classe padrão: app.html:102 usa `{% block content_class %} fit-page{% endblock %}`.
- O `.content.fit-page` tem `height:100vh` e é flex coluna. Todo filho é `flex:none`.
- Só encolhem os painéis que contêm lista: `.panel:has(> .table-wrap, > [data-max-rows]) { flex:0 1 auto; min-height:140px; display:flex; flex-direction:column }`. Dentro deles, `.table-wrap` / `[data-max-rows]` ficam `flex:0 1 auto; min-height:0; overflow-y:auto`.
- Também encolhem `.ws-grid` (rola por dentro) e `.split-2` (`grid-template-rows:minmax(0,1fr)`, com painéis `max-height:100%`).
- O cabeçalho fica preso: `[data-max-rows] thead th { position:sticky; top:0; z-index:1 }` (:730). A linha Total também: `tfoot .total-row td { sticky; bottom:0 }`.
- `.fit-tight` deixa a página mais compacta (gap 10).
- Para desligar: `@media (max-width:1080px)` o split-2 rola por si; `@media (max-width:900px) { .content.fit-page { height:auto } … flex:none !important }`.
- **Parte em JS:**
  - `fitMaxRows()` limita `[data-max-rows="N"]` a N linhas visíveis, medindo `getBoundingClientRect`.
  - `snapRows()` corta para mostrar só linhas inteiras, descontando o `tfoot`.
  - Roda de novo em `resize`, `load`, `document.fonts.ready`, na busca (`data-filter-rows`) e via `ResizeObserver` (conteúdo dos quadros e irmãos), e preserva o `scrollTop`.

## 5. Responsivo

**Media queries existentes** (todas `max-width`, exceto duas `min-width`):

| Breakpoint | Linha | Efeito |
|---|---|---|
| `min-width:861px` | :215 | Entrar: cartão centralizado sobre a tela, coluna da marca `clamp(240px,23vw,320px)` |
| `max-width:860px` | :228 | Auth vira uma coluna; marca vira faixa com logo de 34px; some o pitch e o `.auth-mark` |
| 1240 | :308 | `.metrics-grid` 4 → 2 |
| 1080 | :325, :825, :839, :1200 | `split-2`/`split-even` → 1 coluna; fit-page do split rola; revisão de vídeo em 1 coluna |
| 900 | :717, :826, :989-1028 | Shell em 1 coluna; content 22px 16px; h1 22px; padding de th/td/painel 14px; fit-page desligado; **sidebar vira barra de 58px + gaveta** `min(310px,86vw)` com `transform` .22s; some o Download; tabelas com 5+ colunas ganham `min-width:640px` (`:has(thead th:nth-child(5))`) |
| `min-width:901px` | :975 | Fundo da coluna lateral pintado no shell |
| 640 | :1204, :1294, :1305 | Páginas públicas e chat |
| 600 | :624, :680, :711, :784, :954 | `.access-list` vira blocos; progresso compacto; buscas em 100% |
| 520 | :309, :424, :613, :714 | Métricas em 1 coluna; região e escolha em 1 coluna; grade de concessões estreita |
| `(max-width:900px), (pointer:coarse)` | :1298 | Chat da IA sem altura presa; textarea com 16px |
| `prefers-reduced-motion` | :681, :1029, :1054, :1292 | Remove animações e `* { transition:none !important }` |
| `(hover:none)` | :1247 | Botão copiar visível |

**Técnicas fluidas em uso:**
- `clamp()` só em 3 lugares: `.auth-wrap` (`clamp(300px,36vw,480px)`), `.auth-wrap.center` e `.terms-top` padding (`clamp(16px,4vw,40px)`).
- `min()`/`max()` em dialog, wizard e gaveta.
- Grids `auto-fit`/`auto-fill minmax(...)` em `.form-row`, `.ws-grid` e `.estimate-items`.
- `aspect-ratio:16/9` no player.
- `100dvh` só no chat.
- **Nenhuma** `@container` / `container-type`. Tipografia toda em px fixo.

**O que não existe:**
- **Telas grandes (4K/8K/ultrawide):**
  - `.content` trava em 1180px centralizado, então a tela fica com faixas vazias enormes.
  - A fonte fica em 14px sem escala, minúscula em 4K/8K se o app não usar o zoom do sistema.
  - A sidebar fica fixa em 248px.
  - A grade de números para em 4 colunas.
  - Nada usa `min-width` acima de 1240.
- **800×600:** 800px está abaixo de 900, então cai no layout de celular (barra de topo + gaveta) e o `fit-page` desliga. Na altura, nada é tratado: com 600px de altura, `fit-page` (`height:100vh`) e `.panel min-height:140px` deixam pouquíssima lista. Não há queries de `max-height`.

**Recomendações (mantendo a marca):**
1. **Escala de raiz fluida e com limite:** `html { font-size: clamp(14px, 0.55vw + 9px, 22px) }`, convertendo os px do site.css para `rem`. 14px vira 0.875rem, e o mesmo para 12.5, 11, 26 e 28. Em 8K (7680px) a escala trava em ~22px; o resto vai junto, inclusive raios, paddings e `--side-width: clamp(220px, 14vw, 360px)`. Isso preserva as proporções do guia.
2. **Largura do conteúdo:** trocar o `max-width:1180px` por `max-width: min(100%, 120rem)` e, acima de ~2560px, deixar o bento ocupar a largura. No ultrawide (`@media (min-aspect-ratio: 21/9)`), usar duas zonas: bento à esquerda e uma coluna fixa de log/fila à direita, no estilo `.rv` com coluna de 380px.
3. **Bento com grid nomeado e densidade crescente:**
   - `.bento { display:grid; grid-template-columns: repeat(auto-fill, minmax(clamp(16rem, 18vw, 26rem), 1fr)); grid-auto-rows: minmax(8rem, auto); grid-auto-flow: dense; gap: clamp(12px, 1vw, 24px) }`.
   - Cartões com `span` via classes `.b-w2`, `.b-h2`.
   - Breakpoints `min-width` extras: 1600 (6 colunas), 2560 (8) e 3840+ (12). Respeitar a regra "nunca 3+1" para os números: grade 4 → 2 → 1, e 8 em ultrawide.
4. **Container queries:** `.panel, .metric-card { container-type:inline-size }` e `@container (max-width: 28rem)` para tabela→lista, esconder colunas e reduzir paddings. Assim os cartões se adaptam ao tamanho do bloco do bento, não da janela. É o substituto natural de `:has(thead th:nth-child(5))` e `.access-list` @600.
5. **800×600:**
   - Baixar o ponto da gaveta de 900 para ~760, ou usar no lugar dela um **trilho de ícones** de 64px (o "app de computador denso com trilho de ícones" do guia, :11-14) entre 760 e 1100px. Assim 800px continua sendo desktop.
   - Acrescentar `@media (max-height: 700px)`: content com padding 12px, gap 12, `.panel min-height: 6rem`, `page-head h1` 20px.
   - Manter o `fit-page` com `height:100dvh`.
6. Trocar todos os `100vh` por `100dvh`, e trocar os tons escritos direto (`#e0a100`, `#f8d27a`, `#f0546a`) por tokens, como o próprio guia pede no item 13.
7. **Organização:** separar em `tokens.css`, `base.css`, `layout.css` (shell, bento, fit-page), `components/*.css` e `utilities.css`, usando `@layer reset, tokens, base, layout, components, utilities`.

## 6. JS progressivo que vale reaproveitar (`site.js`, 1009 linhas, IIFEs sem dependências)

- **`t(key)`** (:2-5): textos traduzidos lidos de `data-t-*` no `<body>`.
- **Confirmação** (:9-38): `form[data-confirm]` abre `dialog#confirmar`. Os atributos `data-confirm-title`, `-ok` e `-kind` mudam título, botão e tipo (danger/primary). Usa `returnValue === "ok"` e depois `requestSubmit()`. Se o navegador não tiver `<dialog>`, cai em `window.confirm`. Útil para "Ejetar fita", "Cancelar job" etc.
- **Dialog genérico** (:200-215, 250-255): `[data-dialog="id"]` faz `showModal()`; `[data-close]`, Esc ou clique no fundo fecham. Um `dialog.modal[open]` vindo do servidor é convertido em modal.
- **`setupWizard(form, hooks)`** (:262-338): passos `.wizard-step` com marcas `.wizard-steps li`, botões `[data-wizard-back|next|submit|cancel]` e hooks `validate(n)` (pode devolver Promise), `skip(n)` e `reset()`. Enter avança; ao fechar, reseta. Encaixa num assistente de "Novo arquivamento": pasta → fita/pool → confirmação.
- **Progresso** (:65-111): `[data-provisioning=url]`. Anima o anel com uma curva assintótica até 92% (`92*(1-exp(-t/2600))`), consulta `/status` a cada 1.2s (3s se der erro), só fecha 100% com `ready`, respeita reduced-motion e garante um mínimo de 3.8s. No archiver, trocar a curva falsa pela porcentagem real do job do P5.
- **Ordenação de tabela** (:628-662): `table[data-sortable]` + `th[aria-sort] .sort-btn[data-sort=num]` (macro `_sort.html`). O valor vem de `data-v`; `localeCompare("pt-BR", {sensitivity:"base", numeric:true})`; número do maior para o menor no 1º clique; `data-sort-limit`; a linha `.grant-none` fica sempre no fim. Para cartões, `[data-sort-cards]` (:667-691).
- **Busca sem acento** (:228-248): `[data-filter-rows="id"]` filtra `[data-search]` usando `normalize("NFD")` e mostra `.grant-none` quando não sobra nada. Há também o combo pesquisável `select[data-searchable]` (:115-197).
- **fit-page** (`fitMaxRows`, :548-623), descrito na seção 4.
- **Tour** (:803-898): sombra com "buraco" via `box-shadow:0 0 0 9999px` em `.tour-ring`, passos em `<ol data-tour-steps><li data-target>` e alvos `[data-tour]`. O cartão é posicionado à direita do alvo ou embaixo, sempre dentro da tela. Tem `data-auto`, chama `POST /tour/visto` ao fechar e devolve o foco a quem abriu.
- **Gaveta do menu** (:983-1009): `window.storioMenu` com `open`, `close` e `isMobile` (pela visibilidade do botão), trava a rolagem com `html.menu-locked`, fecha com Esc e no resize.
- **Visão em quadrados/lista** guardada no navegador (:694-712) e `data-autosubmit` (:56-60).
- **Não levar:** a marcação `_conta` (:42-53), que é específica de organização no painel web.

## 7. Componentes do guia que servem ao arquivamento em fita

| Necessidade do archiver | Componente Storio | Observação |
|---|---|---|
| Job em andamento (arquivar pasta) | `.create-progress` + `.cp-ring` + `.cp-steps` (workspace.html:14-35) | Passos sugeridos: Conectando ao P5 → Criando o job → Gravando na fita → Verificando → Pronto. `.is-done` verde; para falha, criar `.is-failed` com a lógica do verde trocada por `--danger`. Hoje só há sucesso. |
| Status geral (P5 on-line, fitas livres, jobs ativos, GB arquivados) | `.metrics-grid` + `.metric-card` (`.warn`/`.err`) | Ideal como linha de topo do bento |
| Capacidade da fita/pool | `.usage` / `.usage.big` + `.usage-text` em mono | warn perto do limite, full cheio |
| Lista de pastas da planilha, histórico de jobs, fitas | `.panel` + `.table-wrap[data-max-rows]` + `table[data-sortable]` + `thead th` sticky + `tfoot .total-row` sticky + busca `data-filter-rows` | Dentro de `fit-page` |
| Log do nsdchat/SSH | `.activity` (com `time` em mono 11px) ou um bloco novo `pre.log` baseado em `.mail pre` (:227: mono 12.5px, `pre-wrap`, `--text-dim`) | Níveis com as cores de estado (`--danger`/`--warn`/`--accent`) e cabeçalho do painel com filtros `.chip` |
| Situação de job ou fita | `.tag.good/.warn/.danger/.accent` + `.dot`; `.pill-dot` para P5 conectado/desconectado | |
| Configuração (host P5, modo local/SSH, planilha) | `.form-row`, `label`/`input`/`select`, `.check`, `.field-msg`, `.choice-grid .region-card` (escolher Local × SSH) | Formulários não encolhem no fit-page |
| Confirmações (arquivar, apagar, cancelar) | `dialog#confirmar` + `data-confirm`; ações graves digitando o nome (`excluir-workspace`, workspace.html:124-137) | |
| Assistente de novo arquivamento | `dialog.modal.wizard` + `setupWizard` | |
| Sem itens / sem conexão | `.empty` (com `strong`) e `.alert.info|warn|error` com `.alert-actions` ("Tentar de novo") | |
| Primeiro uso | Tour (`#tour`) | |
| Detalhe de job | `dl.kv` | Campos: ID do job, fita, pool, início, bytes |
