// Checagens de comportamento no navegador (Playwright), além das capturas:
//   1. sem JavaScript: a gaveta abre e fecha por #menu, a página mostra "Atualizar" e o console
//      já vem com as linhas do momento;
//   2. com JavaScript: a gaveta abre no botão e fecha no Esc;
//   3. depois de um reset do cursor, as linhas reenviadas continuam no console mesmo quando o
//      /api/state demora a responder.
//
// Uso: node scripts/e2e/comportamento.mjs [--url http://127.0.0.1:8799] [--token TOKEN]
// O servidor precisa estar de pé (ex.: .venv/bin/python tests/web/dev_app.py --port 8799).
// Sai com código 1 se alguma checagem falhar.
import { createRequire } from 'node:module';

const CELULAR = { width: 390, height: 844 };
const MESA = { width: 1366, height: 768 };
const ATRASO_DO_ESTADO_MS = 700;
const LINHAS_MINIMAS = 20;

/** Importa o Playwright; se o pacote só existir na instalação global, usa o require. */
async function carregarChromium() {
  try {
    return (await import('playwright')).chromium;
  } catch {
    return createRequire(import.meta.url)('playwright').chromium;
  }
}

/** Lê "--chave valor" da linha de comando. */
function lerArgumentos(argv) {
  const opcoes = { url: 'http://127.0.0.1:8799', token: 'token-de-desenvolvimento' };
  for (let i = 0; i < argv.length; i += 2) opcoes[argv[i].replace(/^--/, '')] = argv[i + 1];
  return opcoes;
}

/** Abre o Início já logado em um contexto novo. */
async function abrirInicio(navegador, opcoes, viewport, javaScriptEnabled, preparar) {
  const contexto = await navegador.newContext({ viewport, javaScriptEnabled });
  const aba = await contexto.newPage();
  await aba.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
  if (preparar) await preparar(aba);
  await aba.goto(`${opcoes.url}/`, { waitUntil: 'load' });
  return { contexto, aba };
}

/** Diz se a gaveta está visível e encostada na borda. */
function gavetaAberta(aba) {
  return aba.evaluate(() => {
    const gaveta = document.querySelector('.lateral');
    return getComputedStyle(gaveta).visibility === 'visible' && gaveta.getBoundingClientRect().left >= 0;
  });
}

/** Sem JavaScript: gaveta por :target, link "Atualizar" e console com o estado do momento. */
async function conferirSemJs(navegador, opcoes) {
  const { contexto, aba } = await abrirInicio(navegador, opcoes, CELULAR, false);
  const falhas = [];
  if (await gavetaAberta(aba)) falhas.push('a gaveta já abriu sozinha');
  await aba.click('[data-menu-abrir]');
  await aba.waitForTimeout(400);
  if (!(await gavetaAberta(aba))) falhas.push('a gaveta não abriu sem JavaScript');
  await aba.click('.lateral-fechar');
  await aba.waitForTimeout(400);
  if (await gavetaAberta(aba)) falhas.push('a gaveta não fechou sem JavaScript');
  const estado = await aba.evaluate(() => ({
    atualizar: [...document.querySelectorAll('.so-sem-js')].every((item) => item.checkVisibility()),
    aoVivo: [...document.querySelectorAll('.so-com-js')].some((item) => item.checkVisibility()),
    linhas: document.querySelectorAll('.log-linha').length,
  }));
  if (!estado.atualizar) falhas.push('o "Atualizar" não aparece sem JavaScript');
  if (estado.aoVivo) falhas.push('texto de "ao vivo" aparece sem JavaScript');
  if (estado.linhas === 0) falhas.push('o console veio vazio sem JavaScript');
  await contexto.close();
  return falhas;
}

/** Com JavaScript: o botão abre a gaveta e o Esc fecha. */
async function conferirGaveta(navegador, opcoes) {
  const { contexto, aba } = await abrirInicio(navegador, opcoes, CELULAR, true);
  const falhas = [];
  await aba.click('[data-menu-abrir]');
  await aba.waitForTimeout(400);
  if (!(await gavetaAberta(aba))) falhas.push('a gaveta não abriu no botão');
  await aba.keyboard.press('Escape');
  await aba.waitForTimeout(400);
  if (await gavetaAberta(aba)) falhas.push('o Esc não fechou a gaveta');
  await contexto.close();
  return falhas;
}

/** Força um cursor inválido no SSE e atrasa o /api/state: as linhas reenviadas têm de ficar na tela. */
async function prepararReset(aba) {
  await aba.route('**/api/events/stream*', (rota) => {
    const endereco = new URL(rota.request().url());
    endereco.searchParams.set('since', 'cursor-de-outra-execucao:1');
    rota.continue({ url: endereco.toString() });
  });
  await aba.route('**/api/state', async (rota) => {
    await new Promise((resolver) => setTimeout(resolver, ATRASO_DO_ESTADO_MS));
    await rota.continue();
  });
}

/** Reset do cursor com /api/state lento: o console não pode ficar vazio depois. */
async function conferirReset(navegador, opcoes) {
  const { contexto, aba } = await abrirInicio(navegador, opcoes, MESA, true, prepararReset);
  await aba.waitForTimeout(ATRASO_DO_ESTADO_MS + 800);
  const linhas = await aba.evaluate(() => document.querySelectorAll('.log-linha').length);
  await contexto.close();
  if (linhas >= LINHAS_MINIMAS) return [];
  return [`depois do reset sobraram ${linhas} linhas no console (esperado: pelo menos ${LINHAS_MINIMAS})`];
}

const opcoes = lerArgumentos(process.argv.slice(2));
const chromium = await carregarChromium();
const navegador = await chromium.launch();
const checagens = [
  ['sem JavaScript', conferirSemJs],
  ['gaveta com JavaScript', conferirGaveta],
  ['reset do cursor', conferirReset],
];
let falhou = false;
for (const [nome, conferir] of checagens) {
  const falhas = await conferir(navegador, opcoes);
  console.log(`${nome}: ${falhas.length ? `FALHOU: ${falhas.join(' / ')}` : 'ok'}`);
  falhou = falhou || falhas.length > 0;
}
await navegador.close();
process.exit(falhou ? 1 : 0);
