// Roteiro do M3 no navegador (Playwright, Chromium): a matriz de resoluções do contrato (item 9.2),
// com e sem JavaScript, em português e em inglês, e as checagens 1 a 7 em cada página; depois os
// extras (zoom de 200 %, sete abas, entrada pela rede e os estados da vitrine) de roteiro_m3_extras.mjs.
//
// Uso (servidor de pé: .venv/bin/python scripts/e2e/servidor_m3.py --port 8799):
//   NODE_PATH=$(npm root -g) node scripts/e2e/roteiro_m3.mjs --url http://127.0.0.1:8799
//     [--js sim,nao] [--lang pt-BR,en-US] [--so 800x600,1366x768] [--alongar] [--extras zoom,abas]
//     [--rede http://IP:PORTA --senha S] [--estados ocioso,gravando] [--capturas 800x600,390x844]
//     [--motor chromium|webkit] [--contraste proprio]
// --alongar: o servidor subiu com --alongar; roda só 800x600, 1366x768 e 390x844, em inglês.
// Contraste: axe-core de scripts/e2e/node_modules (npm install --no-save axe-core, só ali); sem ele, o
// verificador próprio contraste.mjs. O relatório diz qual rodou. Sai com 1 se alguma checagem falhar.
import { mkdir, readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { medirPagina } from './checagens_m3.mjs';
import { verificarContraste } from './contraste.mjs';
import { rodarExtras } from './roteiro_m3_extras.mjs';

const AQUI = path.dirname(fileURLToPath(import.meta.url));
export const SAIDA = path.join(AQUI, 'saida', 'm3');
export const LETRA = 14;
export const ALVO = 42;
export const MATRIZ = [
  ['784x530', 1], ['800x600', 1], ['1024x768', 1], ['1280x600', 1], ['1366x768', 1],
  ['1920x1080', 1], ['1920x800', 1], ['2560x1080', 1], ['3440x1440', 1], ['5120x1440', 1],
  ['3840x2160', 1], ['3840x2160', 2], ['7680x4320', 1], ['390x844', 3, true], ['844x390', 3, true],
];
const SEM_PRIMEIRA_TELA = new Set(['390x844', '844x390', '640x400']);
export const PAGINAS = [
  ['gravacao', '/gravacao', ['button[value="live"]:not([hidden])', 'form[action="/gravacao/parar"] button.perigo']],
  ['varredura', '/varredura', ['#form-escanear button.primario, button[form="form-escanear"]']],
  ['monitor', '/monitor', []],
  ['log', '/log', ['.pagina-log form button.primario']],
  ['configuracoes', '/configuracoes', ['.pagina-configuracoes button.botao[type="submit"]']],
  ['ajuda', '/ajuda', []],
  ['404', '/pagina-que-nao-existe', []],
  ['confirmar', '/gravacao/confirmar?modo=live&inicio=21:00&fim=06:00&ativo=', []],
  ['agendador', '/gravacao/agendador/confirmar?tipo=programar&inicio=21:00&fim=06:00&ativo=1', []],
];

/** Importa o navegador do Playwright global (NODE_PATH) ou local. */
export async function carregarMotor(nome) {
  let modulo;
  try {
    modulo = await import('playwright');
  } catch {
    modulo = createRequire(import.meta.url)('playwright');
  }
  return modulo[nome] || modulo.chromium;
}

/** Lê "--chave valor" e "--chave" da linha de comando. */
function lerArgumentos(argv) {
  const opcoes = { url: 'http://127.0.0.1:8799', token: 'token-de-desenvolvimento', js: 'sim,nao',
    lang: 'pt-BR,en-US', motor: 'chromium', extras: 'zoom,abas', estados: '', capturas: '800x600,1366x768,1920x1080,3440x1440,390x844' };
  for (let i = 0; i < argv.length; i += 1) {
    const chave = argv[i].replace(/^--/, '');
    const proximo = argv[i + 1];
    if (proximo === undefined || proximo.startsWith('--')) opcoes[chave] = true;
    else opcoes[chave] = argv[++i];
  }
  return opcoes;
}

/** Lê o axe-core instalado só em scripts/e2e/node_modules; null se não estiver lá. */
async function lerAxe() {
  try {
    return await readFile(path.join(AQUI, 'node_modules', 'axe-core', 'axe.min.js'), 'utf-8');
  } catch {
    return null;
  }
}

/** Contraste AA e as regras WCAG A/AA: axe-core se houver, senão o verificador próprio. */
export async function conferirContraste(aba, axe) {
  if (!axe) {
    const falhas = await aba.evaluate(verificarContraste);
    return falhas.map((f) => `contraste ${f.razao}:1 < ${f.minimo} «${f.texto}» (${f.cor} sobre ${f.fundo})`);
  }
  aba.axeRodando = true; // o axe põe estilo na página e o CSP recusa: daqui em diante (a aba fecha logo) o console não conta
  await aba.evaluate(axe);
  const resultado = await aba.evaluate(() => window.axe.run(document, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] },
    resultTypes: ['violations'],
    // sem preload: o preload do axe relê as folhas e resolve os @import aninhados contra o endereço da
    // página (GET /gravacao/components/*.css, 404 no log); o navegador de verdade resolve certo
    preload: false,
  }));
  return resultado.violations
    .filter((v) => ['serious', 'critical'].includes(v.impact))
    .map((v) => `axe ${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join(' | ')}`);
}

/** Abre um contexto com viewport, escala, JS e idioma; registra erros de console, página e CSP. */
export async function abrirContexto(navegador, opcoes, conf) {
  const [largura, altura] = conf.tamanho.split('x').map(Number);
  const contexto = await navegador.newContext({
    viewport: { width: largura, height: altura }, deviceScaleFactor: conf.escala,
    isMobile: Boolean(conf.movel), hasTouch: Boolean(conf.movel), javaScriptEnabled: conf.js,
  });
  await contexto.addCookies([{ name: 'idioma', value: conf.lang, url: opcoes.url }]);
  if (opcoes.sessao && !conf.anonimo) await contexto.addCookies(opcoes.sessao);
  await contexto.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => console.error(`CSP ${e.violatedDirective} ${e.blockedURI}`));
  });
  contexto.erros = [];
  contexto.on('page', (aba) => {
    aba.on('console', (m) => { if (m.type() === 'error' && !aba.axeRodando) contexto.erros.push(m.text()); });
    aba.on('pageerror', (e) => { if (!aba.axeRodando) contexto.erros.push(String(e)); });
  });
  return contexto;
}

/** Confere uma página aberta (checagens 1 a 7) e devolve a lista de falhas. */
export async function conferirPagina(aba, rotulo, botoes, ctx) {
  const medida = await aba.evaluate(medirPagina, { letra: LETRA, alvo: ALVO, botoes });
  const falhas = [];
  if (medida.rolagem) falhas.push('rolagem horizontal');
  if (medida.h1 !== 1 || medida.main !== 1) falhas.push(`h1=${medida.h1} main=${medida.main}`);
  if (medida.ids.length) falhas.push(`ids repetidos: ${medida.ids.join(', ')}`);
  if (medida.letras.length) falhas.push(`letra < ${LETRA}px: ${medida.letras.slice(0, 4).join('; ')}`);
  if (medida.alvos.length) falhas.push(`alvo < ${ALVO}px: ${medida.alvos.slice(0, 4).join('; ')}`);
  if (ctx.cortes && medida.cortados.length) falhas.push(`texto cortado: ${medida.cortados.slice(0, 3).join('; ')}`);
  for (const [seletor, b] of Object.entries(medida.botoes)) {
    if (!b.existe || !b.visivel || !b.inteiro) falhas.push(`botão principal fora: ${seletor} ${JSON.stringify(b)} em ${aba.url()}`);
    else if (ctx.primeiraTela && !b.primeiraTela) falhas.push(`botão fora da primeira tela: ${seletor}`);
  }
  falhas.push(...await conferirContraste(aba, ctx.axe));
  return falhas.map((f) => `${rotulo}: ${f}`);
}

/** Confere a página de entrada num contexto sem sessão (o resto da combinação usa a sessão única). */
async function conferirEntrada(navegador, opcoes, conf, ctx) {
  const contexto = await abrirContexto(navegador, opcoes, { ...conf, anonimo: true });
  const aba = await contexto.newPage();
  await aba.goto(`${opcoes.url}/entrar`);
  const falhas = await conferirPagina(aba, `${conf.rotulo} entrar`, [], { ...ctx, primeiraTela: false });
  await capturar(aba, opcoes, conf, 'entrar');
  await contexto.close();
  return falhas;
}

/**
 * Entra uma vez pelo token e guarda o cookie de sessão para todas as combinações: com uma entrada por
 * combinação (centenas de sessões), o servidor passou a recusar a sessão recém-aberta no meio do roteiro.
 */
async function entrarUmaVez(navegador, opcoes) {
  const contexto = await navegador.newContext();
  const aba = await contexto.newPage();
  await aba.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
  if (new URL(aba.url()).pathname === '/entrar') throw new Error('a entrada pelo token falhou');
  const cookies = (await contexto.cookies()).filter((c) => c.name.startsWith('storio_archiver_sessao'));
  await contexto.close();
  return cookies;
}

/** Grava a captura quando o tamanho está na lista pedida. */
export async function capturar(aba, opcoes, conf, nome) {
  if (!String(opcoes.capturas).split(',').includes(conf.tamanho)) return;
  const arquivo = `${nome}-${conf.tamanho}${conf.escala > 1 ? `@${conf.escala}` : ''}-${conf.lang}-${conf.js ? 'js' : 'semjs'}${opcoes.alongar ? '-alongado' : ''}.png`;
  await aba.screenshot({ path: path.join(SAIDA, arquivo), fullPage: false });
}

/** Roda todas as páginas em uma combinação de tamanho, JavaScript e idioma. */
async function rodarCombinacao(navegador, opcoes, conf, axe) {
  const contexto = await abrirContexto(navegador, opcoes, conf);
  // sem JavaScript os temporizadores da página não andam e o axe.run nunca termina: vale o verificador próprio
  const ctx = { axe: conf.js ? axe : null, primeiraTela: !SEM_PRIMEIRA_TELA.has(conf.tamanho), cortes: false };
  const falhas = await conferirEntrada(navegador, opcoes, conf, ctx);
  for (const [nome, endereco, botoes] of PAGINAS) {
    const aba = await contexto.newPage();
    await aba.goto(`${opcoes.url}${endereco}`);
    await aba.waitForLoadState('load');
    const primeiraTela = ctx.primeiraTela && nome === 'gravacao';
    falhas.push(...await conferirPagina(aba, `${conf.rotulo} ${nome}`, botoes, { ...ctx, primeiraTela }));
    await capturar(aba, opcoes, conf, nome);
    await aba.close();
  }
  const erros = contexto.erros.filter((e) => !/status of 404/.test(e));
  if (erros.length) falhas.push(`${conf.rotulo}: erros no console: ${erros.slice(0, 3).join(' | ')}`);
  await contexto.close();
  return falhas;
}

/** Lista as combinações pedidas (tamanho, escala, JS, idioma). */
function combinacoes(opcoes) {
  const tamanhos = opcoes.alongar ? ['800x600', '1366x768', '390x844'] : null;
  const so = typeof opcoes.so === 'string' ? opcoes.so.split(',') : tamanhos;
  const langs = opcoes.alongar ? ['en-US'] : String(opcoes.lang).split(',');
  const lista = [];
  for (const [tamanho, escala, movel] of MATRIZ) {
    if (so && !so.includes(tamanho)) continue;
    for (const js of String(opcoes.js).split(',')) {
      for (const lang of langs) {
        const rotulo = `${tamanho}@${escala} ${lang} ${js === 'sim' ? 'js' : 'sem js'}`;
        lista.push({ tamanho, escala, movel, js: js === 'sim', lang, rotulo });
      }
    }
  }
  return lista;
}

/** Roda a matriz e os extras; escreve o relatório e sai com 1 se algo falhou. */
async function principal() {
  const opcoes = lerArgumentos(process.argv.slice(2));
  await mkdir(SAIDA, { recursive: true });
  const motor = await carregarMotor(opcoes.motor);
  const navegador = await motor.launch();
  const axe = opcoes.contraste === 'proprio' ? null : await lerAxe();
  opcoes.sessao = await entrarUmaVez(navegador, opcoes);
  process.stdout.write(`contraste: ${axe ? 'axe-core (scripts/e2e/node_modules) com JS; verificador próprio (contraste.mjs) sem JS' : 'verificador próprio (contraste.mjs)'}\n`);
  const falhas = [];
  for (const conf of combinacoes(opcoes)) {
    const achadas = await rodarCombinacao(navegador, opcoes, conf, axe);
    process.stdout.write(`${achadas.length ? 'FALHOU' : 'ok'} ${conf.rotulo}\n`);
    falhas.push(...achadas);
  }
  if (!opcoes.alongar) falhas.push(...await rodarExtras(navegador, opcoes, axe));
  await navegador.close();
  process.stdout.write(falhas.length ? `\n${falhas.length} falha(s):\n  ${falhas.join('\n  ')}\n` : '\ntudo ok\n');
  process.exit(falhas.length ? 1 : 0);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  principal().catch((erro) => {
    process.stdout.write(`FALHOU: ${erro.stack || erro}\n`);
    process.exit(1);
  });
}
