// Extras do roteiro do M3 (item 9.2): zoom de 200 % (checagem 9), sete abas ao vivo (10), entrada pela
// rede como «somente acompanhar» (11) e os estados da vitrine (12), cada um num dev_app.py próprio
// (o PID de cada servidor é guardado e só ele é encerrado).
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { lerMarcas } from './checagens_m3.mjs';
import { PAGINAS, SAIDA, abrirContexto, capturar, conferirPagina } from './roteiro_m3.mjs';

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const PYTHON = path.join(RAIZ, '.venv', 'bin', 'python');
const ABAS = 7;
const AO_VIVO_MS = 10000;
const PORTA_ESTADOS = 8840;
const ESTADOS_PADRAO = 'ocioso,gravando,espera-retry,erro,somente-leitura,varredura-concluida';
const MARCA_POR_PAGINA = { gravacao: '#item-atual', varredura: '#pagina' };

/** Zoom de 200 %: 640x400 com escala 2 (gaveta, f2, altura baixa) e a letra do navegador em 32 px. */
async function zoom(navegador, opcoes) {
  const conf = { tamanho: '640x400', escala: 2, js: true, lang: 'pt-BR', rotulo: 'zoom 200%' };
  const contexto = await abrirContexto(navegador, opcoes, conf);
  const aba = await contexto.newPage();
  await aba.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
  const falhas = [];
  for (const [nome, endereco, botoes] of PAGINAS.slice(0, 6)) {
    await aba.goto(`${opcoes.url}${endereco}`);
    const achadas = await conferirPagina(aba, `${conf.rotulo} ${nome}`, botoes, { axe: null, primeiraTela: false, cortes: true });
    falhas.push(...achadas.filter((f) => !/letra </.test(f)));
    await aba.screenshot({ path: path.join(SAIDA, `zoom200-${nome}.png`) }).catch(() => {});
  }
  falhas.push(...await letraDoNavegador(contexto, opcoes));
  await contexto.close();
  return falhas;
}

/** (b) a raiz em % segue a letra padrão do navegador: com 32 px, o body dobra; sem CDP, «não conferido». */
async function letraDoNavegador(contexto, opcoes) {
  const aba = await contexto.newPage();
  await aba.goto(`${opcoes.url}/ajuda`);
  const antes = await aba.evaluate(() => parseFloat(getComputedStyle(document.body).fontSize));
  try {
    const cdp = await contexto.newCDPSession(aba);
    await cdp.send('Page.setFontSizes', { fontSizes: { standard: 32 } });
  } catch (erro) {
    process.stdout.write(`zoom (b): não conferido (${erro.message})\n`);
    return [];
  }
  await aba.reload();
  const depois = await aba.evaluate(() => parseFloat(getComputedStyle(document.body).fontSize));
  process.stdout.write(`zoom (b): body ${antes}px -> ${depois}px com a letra do navegador em 32 px\n`);
  return Math.abs(depois - 2 * antes) < 0.6 ? [] : [`zoom (b): body ${antes}px -> ${depois}px (esperado o dobro)`];
}

/** Sete abas na Gravação: todas ao vivo em 10 s e um «Simular gravação» numa aparece nas outras. */
async function abas(navegador, opcoes) {
  const conf = { tamanho: '1366x768', escala: 1, js: true, lang: 'pt-BR', rotulo: 'sete abas' };
  const contexto = await abrirContexto(navegador, opcoes, conf);
  const primeira = await contexto.newPage();
  await primeira.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
  const todas = [primeira];
  for (let i = 1; i < ABAS; i += 1) todas.push(await contexto.newPage());
  await Promise.all(todas.map((aba) => aba.goto(`${opcoes.url}/gravacao`)));
  const falhas = [];
  try {
    await Promise.all(todas.map((aba) => aba.waitForSelector('[data-vivo="conectado"]', { state: 'attached', timeout: AO_VIVO_MS })));
    await primeira.click('button[value="dryrun"]');
    await Promise.all(todas.slice(1).map((aba) => aba.waitForFunction(
      () => document.querySelector('button[value="live"]')?.disabled === true, null, { timeout: AO_VIVO_MS })));
  } catch (erro) {
    falhas.push(`sete abas: ${erro.message.split('\n')[0]}`);
  }
  await contexto.close();
  return falhas;
}

/** Entrada pela rede (IP que não é 127.0.0.1, com senha): papel «somente acompanhar», sem formulário de ação. */
async function rede(navegador, opcoes, axe) {
  const conf = { tamanho: '1366x768', escala: 1, js: true, lang: 'pt-BR', rotulo: 'rede' };
  const contexto = await abrirContexto(navegador, { ...opcoes, url: opcoes.rede }, conf);
  const aba = await contexto.newPage();
  await aba.goto(`${opcoes.rede}/entrar`);
  await aba.fill('input[name="senha"]', opcoes.senha);
  await Promise.all([aba.waitForNavigation(), aba.click('form button[type="submit"]')]);
  await aba.goto(`${opcoes.rede}/gravacao`);
  const falhas = await conferirPagina(aba, 'rede gravacao', [], { axe, primeiraTela: false, cortes: false });
  const acoes = await aba.locator('form[action="/gravacao/iniciar"], form[action="/gravacao/parar"], button[value="live"]').count();
  if (acoes) falhas.push(`rede: ${acoes} formulário(s) de ação para quem só acompanha`);
  await aba.screenshot({ path: path.join(SAIDA, 'rede-gravacao.png') });
  await contexto.close();
  return falhas;
}

/** Sobe o dev_app.py preso num estado e devolve {processo, url} quando ele avisa o endereço. */
function subirVitrine(estado, porta) {
  const processo = spawn(PYTHON, [path.join(RAIZ, 'tests', 'web', 'dev_app.py'), '--estado', estado,
    '--port', String(porta), '--quiet', '--debug'], { cwd: RAIZ, stdio: ['ignore', 'pipe', 'pipe'] });
  return new Promise((resolve, reject) => {
    const limite = setTimeout(() => reject(new Error(`dev_app ${estado} não subiu`)), 20000);
    processo.stdout.on('data', (dados) => {
      const achado = String(dados).match(/em (http:\/\/[^\s]+)/);
      if (achado) {
        clearTimeout(limite);
        resolve({ processo, url: achado[1] });
      }
    });
  });
}

/** Estados da vitrine: o data-* esperado no #item-atual/#pagina, as checagens e a captura. */
async function estados(navegador, opcoes, axe) {
  const lista = String(opcoes.estados === true ? ESTADOS_PADRAO : opcoes.estados).split(',').filter(Boolean);
  const falhas = [];
  for (const [ordem, estado] of lista.entries()) {
    const { processo, url } = await subirVitrine(estado, PORTA_ESTADOS + ordem);
    try {
      falhas.push(...await conferirEstado(navegador, { ...opcoes, url }, estado, axe));
    } finally {
      processo.kill('SIGTERM');
    }
  }
  return falhas;
}

/** Confere um estado em 1366x768 (com e sem JS) e grava a captura de cada página. */
async function conferirEstado(navegador, opcoes, estado, axe) {
  const falhas = [];
  for (const js of [true, false]) {
    const conf = { tamanho: '1366x768', escala: 1, js, lang: 'pt-BR', rotulo: `estado ${estado} ${js ? 'js' : 'sem js'}` };
    const contexto = await abrirContexto(navegador, opcoes, conf);
    const aba = await contexto.newPage();
    await aba.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
    const pagina = estado.startsWith('varredura') || estado === 'incluindo' || estado === 'varrendo' ? 'varredura' : 'gravacao';
    await aba.goto(`${opcoes.url}/${pagina}`);
    if (js) await aba.waitForTimeout(800);
    const marcas = await aba.evaluate(lerMarcas, MARCA_POR_PAGINA[pagina]);
    if (!marcas || !marcas['data-fase']) falhas.push(`${conf.rotulo}: sem data-fase em ${MARCA_POR_PAGINA[pagina]}`);
    process.stdout.write(`${conf.rotulo}: ${JSON.stringify(marcas)}\n`);
    falhas.push(...await conferirPagina(aba, conf.rotulo, [], { axe: js ? axe : null, primeiraTela: false, cortes: false }));
    await capturar(aba, { ...opcoes, capturas: '1366x768' }, { ...conf, lang: `${estado}-pt-BR` }, pagina);
    await contexto.close();
  }
  return falhas;
}

/** Roda os extras pedidos em --extras (e a rede e os estados quando informados). */
export async function rodarExtras(navegador, opcoes, axe) {
  const pedidos = String(opcoes.extras || '').split(',');
  const falhas = [];
  if (pedidos.includes('zoom')) falhas.push(...await zoom(navegador, opcoes));
  if (pedidos.includes('abas')) falhas.push(...await abas(navegador, opcoes));
  if (typeof opcoes.rede === 'string') falhas.push(...await rede(navegador, opcoes, axe));
  if (opcoes.estados) falhas.push(...await estados(navegador, opcoes, axe));
  return falhas;
}
