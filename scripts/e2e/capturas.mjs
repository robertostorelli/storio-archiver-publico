// Capturas e checagens automáticas da página Início em várias resoluções (Playwright).
//
// Uso: node scripts/e2e/capturas.mjs [--url http://127.0.0.1:8799] [--token TOKEN]
//        [--so 800x600,1920x1080] [--paginas inicio,entrar,vitrine] [--sufixo -en] [--sem-js]
//        [--lang en-US] [--menu] [--passar SELETOR] [--inteira]
//
// O servidor precisa estar de pé (ex.: .venv/bin/python tests/web/dev_app.py --port 8799).
// Em cada resolução confere: sem rolagem horizontal, h1 visível e nenhum texto visível com
// letra computada menor que 12px. No Início, de 1024x768 para cima a página cabe na tela (quem
// rola é o console; vale para o tamanho da interface em 100%). Abaixo de 760px de largura, todo link e botão visível tem alvo de 42px.
// O seletor de idioma fica em uma linha só. Sai com código 1 se alguma checagem falhar.
import { mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const RESOLUCOES = [
  [784, 530], [800, 600], [1024, 768], [1366, 768], [1920, 1080], [2560, 1080],
  [3440, 1440], [5120, 1440], [3840, 2160], [7680, 4320], [390, 844],
];
const LETRA_MINIMA = 12;
const ALVO_MINIMO = 42;
const LARGURA_DE_TOQUE = 760;
const CABE_A_PARTIR_DE = [1024, 768];
const PASTA = path.join(path.dirname(fileURLToPath(import.meta.url)), 'saida');

/** Importa o Playwright; se o pacote só existir na instalação global, usa o require. */
async function carregarChromium() {
  try {
    return (await import('playwright')).chromium;
  } catch {
    return createRequire(import.meta.url)('playwright').chromium;
  }
}

/** Lê "--chave valor" e "--chave" da linha de comando. */
function lerArgumentos(argv) {
  const opcoes = { url: 'http://127.0.0.1:8799', token: 'token-de-desenvolvimento', paginas: 'inicio', sufixo: '' };
  for (let i = 0; i < argv.length; i += 1) {
    const chave = argv[i].replace(/^--/, '');
    const proximo = argv[i + 1];
    if (proximo === undefined || proximo.startsWith('--')) opcoes[chave] = true;
    else opcoes[chave] = argv[++i];
  }
  return opcoes;
}

/** Roda dentro da página: mede rolagem horizontal, h1 e a menor letra entre os textos visíveis. */
function medirPagina(letraMinima) {
  const raiz = document.documentElement;
  const h1 = document.querySelector('h1');
  const caixa = h1 ? h1.getBoundingClientRect() : null;
  const pequenos = [];
  const caminhante = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let no = caminhante.nextNode(); no; no = caminhante.nextNode()) {
    const elemento = no.parentElement;
    if (!elemento || !no.textContent.trim()) continue;
    if (elemento.closest('.sr-only') || !elemento.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
    const tamanho = parseFloat(getComputedStyle(elemento).fontSize);
    if (tamanho < letraMinima) pequenos.push(`${tamanho}px "${no.textContent.trim().slice(0, 40)}"`);
  }
  const principal = document.querySelector('.principal');
  const visiveis = [...document.querySelectorAll('a, button')].filter((alvo) => alvo.checkVisibility());
  const alvos = visiveis.map((alvo) => {
    const medida = alvo.getBoundingClientRect();
    const nome = (alvo.getAttribute('aria-label') || alvo.textContent.trim()).slice(0, 24);
    return { nome, largura: Math.round(medida.width), altura: Math.round(medida.height), emLinha: Boolean(alvo.closest('p, dd, .painel-rodape')) };
  });
  const idioma = [...document.querySelectorAll('.entrada-centro > .idioma > *, .lateral .idioma-longo')]
    .filter((item) => item.checkVisibility())
    .map((item) => Math.round(item.getBoundingClientRect().top + item.getBoundingClientRect().height / 2));
  return {
    sobraVertical: principal ? principal.scrollHeight - principal.clientHeight : 0,
    escalaPadrao: raiz.classList.contains('escala-100'),
    alvos,
    idiomaEmLinhas: idioma.length ? Math.max(...idioma) - Math.min(...idioma) : 0,
    larguraRolagem: raiz.scrollWidth,
    larguraJanela: window.innerWidth,
    h1Visivel: Boolean(caixa && caixa.width > 0 && caixa.height > 0 && caixa.bottom > 0 && caixa.top < window.innerHeight),
    letraRaiz: parseFloat(getComputedStyle(raiz).fontSize),
    pequenos: [...new Set(pequenos)].slice(0, 8),
  };
}

/** Abre uma página já logada, espera fontes e eventos, mede e salva a captura. */
async function capturar(navegador, opcoes, pagina, largura, altura) {
  const contexto = await navegador.newContext({
    viewport: { width: largura, height: altura },
    javaScriptEnabled: !opcoes['sem-js'],
    hasTouch: largura < LARGURA_DE_TOQUE,
    isMobile: largura < LARGURA_DE_TOQUE,
    locale: opcoes.lang || 'pt-BR',
  });
  const aba = await contexto.newPage();
  const erros = [];
  aba.on('console', (mensagem) => {
    if (mensagem.type() === 'error') erros.push(mensagem.text());
  });
  aba.on('pageerror', (erro) => erros.push(String(erro)));
  if (pagina !== 'entrar') await aba.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
  if (opcoes.lang) await aba.goto(`${opcoes.url}/entrar?idioma=${opcoes.lang}`);
  const caminho = { inicio: '/', entrar: '/entrar', vitrine: '/vitrine' }[pagina] || pagina;
  await aba.goto(`${opcoes.url}${caminho}`, { waitUntil: 'load' });
  await aba.evaluate(() => document.fonts.ready);
  await aba.waitForTimeout(opcoes['sem-js'] ? 300 : 2600);
  if (opcoes.menu) await aba.click('[data-menu-abrir]');
  if (opcoes.passar) await aba.hover(opcoes.passar);
  if (opcoes.menu || opcoes.passar) await aba.waitForTimeout(400);
  const medida = await aba.evaluate(medirPagina, LETRA_MINIMA);
  const arquivo = path.join(PASTA, `${pagina}-${largura}x${altura}${opcoes.sufixo}.png`);
  await aba.screenshot({ path: arquivo, fullPage: Boolean(opcoes.inteira) });
  await contexto.close();
  const falhas = [];
  if (medida.larguraRolagem > medida.larguraJanela) falhas.push(`rolagem horizontal (${medida.larguraRolagem} > ${medida.larguraJanela})`);
  if (!medida.h1Visivel) falhas.push('h1 não está visível');
  if (medida.pequenos.length) falhas.push(`letra menor que ${LETRA_MINIMA}px: ${medida.pequenos.join('; ')}`);
  if (erros.length) falhas.push(`erros no console: ${erros.slice(0, 3).join(' | ')}`);
  const cabe = pagina === 'inicio' && largura >= CABE_A_PARTIR_DE[0] && altura >= CABE_A_PARTIR_DE[1];
  if (cabe && medida.escalaPadrao && !opcoes.inteira && medida.sobraVertical > 1) falhas.push(`a página não cabe na tela (sobram ${medida.sobraVertical}px)`);
  const pequenos = medida.alvos.filter((alvo) => !alvo.emLinha && (alvo.altura < ALVO_MINIMO || alvo.largura < ALVO_MINIMO));
  if (largura < LARGURA_DE_TOQUE && pequenos.length) {
    falhas.push(`alvo de toque menor que ${ALVO_MINIMO}px: ${pequenos.map((alvo) => `${alvo.nome} ${alvo.largura}x${alvo.altura}`).join('; ')}`);
  }
  if (medida.idiomaEmLinhas > 12) falhas.push('o seletor de idioma quebrou em mais de uma linha');
  return { pagina, tamanho: `${largura}x${altura}`, letraRaiz: medida.letraRaiz, arquivo, falhas };
}

const opcoes = lerArgumentos(process.argv.slice(2));
const resolucoes = opcoes.so
  ? String(opcoes.so).split(',').map((item) => item.split('x').map(Number))
  : RESOLUCOES;
await mkdir(PASTA, { recursive: true });
const chromium = await carregarChromium();
const navegador = await chromium.launch();
let falhou = false;
for (const pagina of String(opcoes.paginas).split(',')) {
  for (const [largura, altura] of resolucoes) {
    const resultado = await capturar(navegador, opcoes, pagina, largura, altura);
    const situacao = resultado.falhas.length ? `FALHOU: ${resultado.falhas.join(' / ')}` : 'ok';
    console.log(`${resultado.pagina} ${resultado.tamanho} (raiz ${resultado.letraRaiz}px): ${situacao}`);
    falhou = falhou || resultado.falhas.length > 0;
  }
}
await navegador.close();
console.log(falhou ? 'Alguma checagem falhou.' : `Tudo certo. Capturas em ${PASTA}`);
process.exit(falhou ? 1 : 0);
