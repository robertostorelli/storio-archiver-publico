# Identidade visual e UI/UX do Storio

Levantado em 27/11/2026 a partir do painel web (`painel.storiocloud.com`): CSS em
[`static/site.css`](../src/storio_backend/static/site.css), telas em
[`templates/`](../src/storio_backend/templates/), comportamento em
[`static/site.js`](../src/storio_backend/static/site.js), e-mails em
[`email_layout.py`](../src/storio_backend/email_layout.py). Serve de base para novas
aplicações da marca (a primeira: **storio-archiver**). As capturas estão em
[`identidade-visual/`](identidade-visual/).

Regra de origem: **mesma marca do app, outra cara.** O app de computador (Windows e Mac)
é denso, com um trilho de ícones; o painel tem barra lateral com nomes, conteúdo
centralizado e letras maiores. Uma aplicação nova escolhe a densidade conforme o uso, mas
mantém cores, fontes, logo, ícones e voz.

## 1. Marca

| Item | Valor |
|---|---|
| Nome | **Storio** (sempre assim; nunca traduzir). Domínio `storiocloud.com` |
| Assinatura do logo | `COLLABORATIVE CLOUD STORAGE`, caixa alta, bem espaçada, em teal |
| Símbolo | Três linhas, cada uma com um **ponto** e uma **barra**. A linha do meio é invertida (barra à esquerda, ponto à direita). Lembra uma lista de arquivos ou discos numa prateleira |
| Logo horizontal | [`static/storio-logo-app.png`](../src/storio_backend/static/storio-logo-app.png), 529×150: símbolo teal + "STORIO" branco em negrito geométrico, sobre fundo `#020d1f` (o fundo faz parte do PNG: use só sobre azul-noite) |
| Ícone do app / favicon | [`static/icon.png`](../src/storio_backend/static/icon.png), 512×512: só o símbolo, centralizado em `#020d1f` |
| Teal do logo | `#39bcb7` (medido no PNG). Na interface o teal é `#5fd4c9` (texto/ícone) e `#0c8a7f` (fundo de botão) |
| `theme-color` | `#020d1f` |
| Tamanhos do logo | 46 px de altura na tela de entrada, 38 px na barra lateral, 30 px nas páginas públicas e nos Termos, 26 px no celular, 150 px de largura no e-mail |

Uso decorativo do símbolo: na coluna da marca da tela de entrada, o símbolo é redesenhado
em CSS (círculos de 50 px + barras), gigante, a 7% de opacidade, saindo pela direita
(`.auth-mark`).

## 2. Cores

Tema **escuro apenas** (`color-scheme: dark`). Não existe tema claro no painel. O único
lugar claro é o e-mail.

### Fundos, do mais fundo ao mais alto

| Token | Hex | Onde |
|---|---|---|
| `--side-bg` | `#020d1f` | Azul-noite da marca: barra lateral, coluna da marca, topo das páginas públicas, fundo do logo |
| `--field` | `#0f1522` | Campos de formulário (afundados no cartão) |
| `--bg` | `#121826` | Área de trabalho (é a cor da coluna de ícones do app) |
| `--surface` | `#1a2233` | Cartões, painéis, janelas |
| `--surface-2` | `#212b40` | Cabeçalho de tabela, rodapé de painel, botões, linha em hover |
| `--surface-3` | `#2b3650` | Trilho de barras de uso, etiquetas neutras, contadores |

### Texto e linhas

| Token | Valor |
|---|---|
| `--text` | `#e6eaf2` |
| `--text-dim` | `#a4aec3` (secundário, rótulos de campo) |
| `--text-faint` | `#7f8aa2` (dicas, rodapés, títulos de coluna) |
| `--border` | `rgba(148,163,184,.16)` |
| `--border-strong` | `rgba(148,163,184,.30)` (campos, botões) |
| Barra lateral | texto `#d5ddec`, apagado `#8492ae`, linha `rgba(148,163,184,.16)`, hover `rgba(255,255,255,.06)` |

### Teal (acento) e estados

Cada cor de estado tem três tons: cheio, `-soft` (fundo, 13% de opacidade) e `-line`
(borda, ~34%).

| Papel | Cheio | Soft | Line |
|---|---|---|---|
| Acento (links, ícones, barras, foco) | `#5fd4c9`; hover/forte `#8ae6dd` | `rgba(95,212,201,.13)` | `rgba(95,212,201,.34)` |
| Botão principal (fundo, texto branco) | `#0c8a7f`; hover `#0fa093` | | |
| Sucesso | `#4ade80` | `rgba(74,222,128,.13)` | `rgba(74,222,128,.32)` |
| Atenção | `#f0b429` | `rgba(240,180,41,.13)` | `rgba(240,180,41,.34)` |
| Perigo | `#f4677b` | `rgba(240,84,106,.13)` | `rgba(240,84,106,.38)` |

Texto dentro de avisos (`.alert`) usa um tom claro da própria cor: ok `#b4f1cb`, atenção
`#f8d993`, erro `#fab3be`, info `#bdeee9`.

O amarelo também marca tudo que é **do suporte** (item "Organizações" do menu, selo
"Visão do cliente · somente leitura").

### Cores por tipo de arquivo (páginas de compartilhamento)

Quadrado de 34 px com cantos de 10 px, fundo translúcido e ícone na cor:

| Tipo | Fundo | Ícone |
|---|---|---|
| Pasta | `rgba(95,212,201,.14)` | teal `#5fd4c9` |
| Vídeo | `rgba(124,140,255,.16)` | `#a5b0ff` |
| Áudio | `rgba(240,180,41,.14)` | `#f5c75a` |
| Imagem | `rgba(244,103,123,.14)` | `#ff97a6` |
| Documento | `rgba(74,222,128,.12)` | `#7fe3a4` |
| Compactado | `rgba(196,140,255,.14)` | `#d2a8ff` |
| Outro | `rgba(148,163,184,.12)` | `#c3cbe0` |

Tamanhos: 34 px (lista), 52 px (cabeçalho), 76 px (arquivo único).

### Brilhos de fundo

O azul-noite nunca fica chapado: leva um brilho teal radial vindo do canto de baixo à
esquerda (barra lateral 12%, tela de entrada 22%). As páginas públicas têm dois brilhos:
teal em cima à esquerda (16%) e um azul `rgba(80,120,255,.10)` em cima à direita.

## 3. Tipografia

Fontes locais em [`static/fonts/`](../src/storio_backend/static/fonts/) (woff2,
`font-display: swap`, Plex Sans e Sora com preload).

| Papel | Fonte | Pesos |
|---|---|---|
| Títulos, números grandes, nome da organização, valores | **Sora** | 600, 700 |
| Texto, botões, campos | **IBM Plex Sans** | 400–600 |
| Tamanhos, códigos, horários, valores em tabelas e calculadora | **IBM Plex Mono** | 400, 500, 600 |

Escala (px): corpo **14**, line-height 1.55. Pequeno 12.5 · rótulos de seção 10.5–11 em
CAIXA ALTA com espaçamento 0.08–0.12em · título de painel 15 · título de janela 17 ·
título de página 26 (22 no celular) · cartão da entrada 24 · número de destaque 28 · valor
mensal 40 (34 no celular).

Detalhes que fazem a cara:

- Títulos com `letter-spacing: -.015em` e `text-wrap: balance`; números grandes com -.02 a -.03em.
- Todo número que se compara usa `font-variant-numeric: tabular-nums`.
- Tamanhos de arquivo em mono e sem espaço ("0GB usados", "1,2TB").
- Rótulo de cartão de número: CAIXA ALTA pequena com um quadradinho teal de 7 px antes.

## 4. Forma, profundidade e espaço

- Raios: 8 px (botões, campos), 12 px (cartões, painéis, avisos), 16 px (janelas, cartão de
  entrada, chat), 20 px (cartões públicos), 999 px (etiquetas, chips).
- Sombras escuras e curtas: cartão `0 1px 2px rgba(0,0,0,.22)`; hover
  `0 8px 22px rgba(0,0,0,.34)` + sobe 1 px; janela `0 22px 56px rgba(0,0,0,.42)`.
- Bordas finas de 1 px em quase tudo; a profundidade vem do degrau de cor das superfícies,
  não de sombra.
- Fundo atrás de janelas e do tour: `rgba(4,8,18,.72)` / `rgba(2,8,20,.72)`.
- Espaços: painel 18–20 px por dentro, cabeçalho de painel 14×20, conteúdo da página
  34×40 (22×16 no celular), 22 px entre blocos, 14–16 px entre cartões.
- Conteúdo com largura máxima de 1180 px, centralizado.

## 5. Ícones

SVG próprios em [`templates/_icons.html`](../src/storio_backend/templates/_icons.html):
caixa 24×24, só traço (`fill: none; stroke: currentColor; stroke-width: 1.8`, pontas e
junções arredondadas), desenhados a 15–18 px. Estilo próximo ao Lucide/Feather, mas os
desenhos são da casa:

Painel (linha de pulso) · Workspaces (três camadas empilhadas) · Acessos (quatro quadrados,
um com "+") · Usuários (duas pessoas) · Compartilhamentos (três nós ligados) · Atividade
(relógio) · Pagamento (cartão) · Organizações (prédio) · Download · Ajuda (?) · Tour
(bússola) · IA (brilhos) · Sair (porta com seta).

Ícone dentro de um quadrado: o símbolo vai em teal sobre `#020d1f`, quadrado de 34–38 px com
cantos de 9–10 px (cartão de workspace, itens do valor mensal). A única exceção ao traço é o
"G" colorido do Google.

## 6. Layouts

![Entrar](identidade-visual/entrar.png)

**Entrada (login, cadastro, senha, 2FA)**: duas colunas. À esquerda a coluna da marca
(azul-noite com brilho teal, logo no topo, frase no rodapé: "O painel da sua organização /
Workspaces, pessoas, acessos e pagamento do Storio em um só lugar."); à direita o cartão do
formulário (até 430 px; 340 px e centralizado na tela inteira em "Entrar"). Seletor
"Português · English" logo abaixo do cartão. No celular a coluna vira uma faixa com o logo.

![Painel](identidade-visual/painel.png)

**Console (todas as páginas logadas)**: barra lateral fixa de 248 px em azul-noite, de cima
para baixo:

1. logo;
2. caixa da organização: rótulo ORGANIZAÇÃO, nome em Sora branco (ou seletor, se a pessoa
   tem várias) e a situação com um ponto colorido (verde ativa/período grátis, amarelo
   pagamento pendente, vermelho suspensa, cinza aguardando);
3. menu principal com ícone + nome; o item ativo tem fundo teal 14%, ícone teal e um
   filete teal de 3 px colado na borda esquerda; selo "BETA" em pílula teal;
4. embaixo: Download do App, Ajuda, Tour, seletor de idioma e a pessoa (avatar redondo com
   a inicial em Sora teal, nome e "Dispositivos e senha") com o botão Sair ao lado.

Página: cabeçalho com título grande + subtítulo em cinza (até 72 caracteres por linha) e os
botões; depois avisos, cartões de números, painéis.

**Páginas que cabem na tela** (`fit-page`, padrão): a página tem a altura da janela e
quem rola são as listas dentro dos painéis, com o cabeçalho da tabela preso no topo e a
linha Total presa embaixo. Formulários nunca encolhem.

**Páginas públicas** (link de compartilhamento `/s/...`, revisão de vídeo): topo
translúcido com desfoque sobre azul-noite, cartão central com 20 px de raio; revisão de
vídeo em duas colunas (player 16:9 + coluna de 380 px com comentários).

**Celular e tablet (até 900 px)**: a barra lateral vira uma barra de topo de 58 px (botão
de menu, logo, nome da organização) e o menu abre como gaveta pela esquerda (até 310 px,
fundo escuro atrás, fecha no X, no fundo e no Esc, a página não rola). "Download do App"
some (o app é só para computador). Tabelas com 5+ colunas rolam para o lado.

Pontos de quebra: 1240 (números 4 → 2), 1080 (duas colunas → uma), 900 (menu vira
gaveta), 640/600/520 (ajustes finos e números um por linha).

## 7. Componentes

| Componente | Como é |
|---|---|
| Botão padrão | `surface-2`, borda forte, 8×14 px, 13 px peso 500. Hover: borda e texto teal, fundo teal 13% |
| Botão principal | Fundo `#0c8a7f`, texto branco 600. Um por tela/janela |
| Botão perigo | Transparente, borda e texto vermelhos; hover com fundo vermelho suave |
| Botão fantasma | Sem borda, texto apagado, hover teal |
| Tamanhos | `sm` 5×10 px 12.5; `block` largura total 11 px |
| Campo | Fundo `#0f1522`, borda forte, 9×11 px, 14 px. Foco: borda teal + anel de 3 px teal 13%. Rótulo acima, 12.5 cinza |
| Select | Sem aparência nativa; seta desenhada com dois gradientes |
| Caixa de marcar | Em "pílula" com borda; marcada fica teal suave |
| Aviso (`.alert`) | Raio 12, borda de 1 px e **borda esquerda de 4 px** na cor do estado; ações em botões abaixo do texto |
| Etiqueta (`.tag`) | Pílula 12 px com ponto colorido opcional: "● Pronto" (verde), "Dono" (teal) |
| Cartão de número | Rótulo em caixa alta com quadradinho teal, número em Sora 28, nota em cinza. Clicável (sobe 1 px). Versões atenção/erro com gradiente da cor no topo. Grade 4 → 2 → 1, **nunca 3 + 1** |
| Painel | `surface`, cabeçalho com título Sora 15 e ações à direita, corpo, rodapé em `surface-2`. "Zona de perigo" com borda vermelha |
| Tabela | Títulos de coluna em CAIXA ALTA 11 px sobre `surface-2`; linhas 12×20; hover em `surface-2`; números à direita; setas ↕ ↑ ↓ para ordenar |
| Barra de uso | 6 px (10 px na versão grande), trilho `surface-3`, teal; amarelo perto do limite; vermelho cheia. Texto "0 GB de 100 GB" embaixo |
| Cartão de workspace | Quadrado do ícone + nome Sora + meta ("América do Sul · 1 usuário"), barra de uso, etiqueta de situação. O cartão todo é o link. Alterna entre quadrados e lista (a escolha fica no navegador) |
| Janela (`dialog`) | Até 560 px, raio 16, cabeçalho com linha embaixo, corpo, rodapé com botões à direita (Cancelar / ação) |
| Janela em passos | Passos numerados em cima (bolinha + nome + filete de 2 px que fica teal); um passo por vez com entrada deslizando 10 px; "Voltar" a partir do 2º; no último, o botão de enviar no lugar de "Próximo" |
| Cartões de escolha | Rádio próprio (anel teal de 4 px) dentro de um cartão; marcado fica teal suave. Opção indisponível a 55% com "Disponível em breve." em itálico |
| Tela de progresso | Anel com a porcentagem (traço teal com brilho), título "Criando …", lista de passos ligados por linha vertical (feito ✓, atual pulsando, futuro apagado). No fim o anel fica verde com ✓ e aparecem os próximos passos |
| Vazio | Texto centralizado com uma linha forte ("Nenhum workspace ainda") e uma explicação |
| Confirmação | Sempre na janela do Storio, nunca a do navegador. Ações graves pedem para digitar o nome |
| Tour | Fundo escuro com um "buraco" iluminado e contorno teal no item do menu; cartão com "1 de 4", texto, Fechar / Próximo → Concluir |
| Chat da IA | Balões: pessoa em teal cheio com texto branco à direita, IA em `surface-2` à esquerda, um canto mais reto (4 px) do lado de quem fala; sugestões em chips; microfone redondo que pulsa em vermelho gravando |
| Revisão de vídeo | Código de tempo em mono teal; comentários com avatar e horário clicável; situação "Aprovado" (verde) / "Pedir ajustes" (amarelo) |

![Janela em passos](identidade-visual/janela-em-passos.png)
![Progresso](identidade-visual/progresso.png)
![Pagamento](identidade-visual/pagamento.png)

## 8. Movimento

Discreto e curto: transições de .15 s em cor, borda e sombra; .22 s na gaveta e nos passos;
.25 s no tour. Animações só para estado vivo: brilho que respira na tela de progresso (3.2 s),
pulso no passo atual (1.2 s), "pensando" da IA, microfone gravando. A marca de ✓ entra com
um leve quique. **Tudo respeita `prefers-reduced-motion`** (animações e transições somem).

## 9. Padrões de UX

- **Funciona sem JavaScript.** Janelas abertas por endereço (`?novo=1`) recarregam com a
  janela aberta; passos aparecem um embaixo do outro; o JS só melhora.
- **Uma organização por vez**, sempre visível na barra lateral com a situação. Formulários
  levam a organização da página: se outra aba trocou, o servidor recusa.
- **Primeiro acesso guiado**: tour de 4–5 passos que abre sozinho uma vez e fica no menu;
  painel vazio mostra o aviso "Comece criando um workspace" com as duas ações.
- **Período grátis e cobrança à vista**: faixa no topo do Painel e do Pagamento dizendo
  até quando, o que inclui e quanto custa depois, com "Cadastrar cartão".
- **Números primeiro**: o Painel abre com quatro cartões (Situação, Valor, Workspaces,
  Usuários), cada um levando à sua página.
- **Prazos ditos com honestidade**: "Um acesso liberado chega ao app em até 30 minutos."
- **Mensagens de retorno** (flash) no topo do conteúdo, com `role="alert"` só para erro.
- **Busca sem acento e sem maiúscula**; ordenar por coluna (1º clique: texto A→Z, número do
  maior para o menor).
- **Suporte enxerga como o cliente**, com selo amarelo de somente leitura e "Voltar à
  administração".
- **Papéis**: Dono, Administrador, Usuário; acesso por workspace: Leitura ou Leitura e
  escrita.
- Preço sempre em **US$**, inclusive em português.

## 10. Voz e texto

- Português do Brasil é o original; inglês americano é a tradução, com a mesma voz.
  Detalhes e glossário em [`traducao.md`](traducao.md).
- Trata por **você**. Frases curtas e diretas, sem jargão técnico ("bucket" não aparece
  para o cliente: é "workspace", e no app vira "volume").
- Títulos e botões com só a primeira letra maiúscula ("Convidar usuário", "Criar
  workspace"). Há exceções antigas como "Novo Workspace" e "Política de Valores"; numa
  aplicação nova, seguir o padrão.
- Datas: `27/11/2026 às 14:05` (horário de Brasília) em português; `Nov 27, 2026, 17:05 UTC`
  em inglês. Números `1.234,50` / `1,234.50`.
- Nomes próprios não se traduzem (Storio, Premiere, DaVinci Resolve, Finder).
- Exemplos do tom: "Costuma levar poucos segundos." · "Storio não armazena dados de
  cartão." · "Ficou com alguma dúvida? É só perguntar para a nossa IA".

## 11. E-mail

Texto puro com versão HTML feita a partir dele. Visual claro, ao contrário do painel:
página `#f1f5f9`, cartão branco de 560 px com raio 12 e borda `#e5e7eb`, faixa do topo em
`#020d1f` com o logo (150 px), texto 15 px `#1f2937`, botão teal `#0f8f86` com texto
branco ("Abrir no Storio"), endereço por extenso embaixo do botão, assinatura **"Equipe
Storio"** + `storiocloud.com`, e a nota "Este é um e-mail automático do Storio…". Fonte do
sistema (sem fonte da marca, por causa dos programas de e-mail).

## 12. Acessibilidade

Foco visível em todo lugar (contorno teal de 2 px, afastado 2 px); textos só para leitor de
tela (`.sr-only`); `aria-current` no menu; `aria-sort` nas tabelas; ícones com
`aria-hidden`; campo de texto a 16 px no celular (o iPhone não dá zoom); área de toque de
42 px nos botões do celular.

## 13. Pequenas diferenças a acertar numa aplicação nova

- O teal aparece em quatro valores: `#39bcb7` (logo), `#5fd4c9` (interface), `#0c8a7f`
  (botão do painel) e `#0f8f86` (botão do e-mail).
- O vermelho cheio é `#f4677b` nos tokens, mas os fundos e o ponto de situação usam
  `#f0546a`.
- Alguns tons estão escritos direto em vez de usar o token (`#e0a100` na barra de uso,
  `#f8d27a` no selo do suporte).

## 14. Tokens prontos

```css
:root {
  --bg: #121826; --surface: #1a2233; --surface-2: #212b40; --surface-3: #2b3650; --field: #0f1522;
  --border: rgba(148,163,184,.16); --border-strong: rgba(148,163,184,.30);
  --text: #e6eaf2; --text-dim: #a4aec3; --text-faint: #7f8aa2;
  --accent: #5fd4c9; --accent-strong: #8ae6dd; --accent-fill: #0c8a7f; --accent-fill-hover: #0fa093;
  --accent-soft: rgba(95,212,201,.13); --accent-line: rgba(95,212,201,.34);
  --good: #4ade80; --good-soft: rgba(74,222,128,.13); --good-line: rgba(74,222,128,.32);
  --warn: #f0b429; --warn-soft: rgba(240,180,41,.13); --warn-line: rgba(240,180,41,.34);
  --danger: #f4677b; --danger-soft: rgba(240,84,106,.13); --danger-line: rgba(240,84,106,.38);
  --side-bg: #020d1f; --side-text: #d5ddec; --side-dim: #8492ae;
  --side-line: rgba(148,163,184,.16); --side-hover: rgba(255,255,255,.06); --side-width: 248px;
  --radius-sm: 8px; --radius-md: 12px; --radius-lg: 16px;
  --shadow-card: 0 1px 2px rgba(0,0,0,.22); --shadow-hover: 0 8px 22px rgba(0,0,0,.34); --shadow-pop: 0 22px 56px rgba(0,0,0,.42);
  --font-display: 'Sora', system-ui, sans-serif;
  --font-body: 'IBM Plex Sans', system-ui, -apple-system, sans-serif;
  --font-mono: 'IBM Plex Mono', ui-monospace, Menlo, monospace;
  color-scheme: dark;
}
```

Arquivos para levar: `static/storio-logo-app.png`, `static/icon.png`, `static/fonts/*.woff2`,
`templates/_icons.html` (desenhos dos ícones) e, como referência de componentes,
`static/site.css`.

![Menu no celular](identidade-visual/celular-menu.png)
