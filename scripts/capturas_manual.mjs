// Capturas do manual (docs/manual-de-uso.md e docs/user-guide.md), geradas sem rede e sem P5 de verdade.
//
// Uso (na raiz do repositório):
//   NODE_PATH=$(npm root -g) node scripts/capturas_manual.mjs          -> docs/img/*.png (português)
//   NODE_PATH=$(npm root -g) node scripts/capturas_manual.mjs --en     -> docs/img/en/*.png (inglês)
//   Opções: --python CAMINHO (padrão .venv/bin/python) e --porta N (padrão 8831).
//
// O script sobe o app real com scripts/e2e/servidor_m3.py (config.ini sintético, planilha e P5 falsos),
// guarda o PID desse servidor e encerra só ele no fim. Os caminhos da pasta temporária aparecem na tela
// como uma pasta de dados de exemplo do Windows. Nomes de arquivo estáveis: rodar de novo sobrescreve.
// PNG em 1366x768 (escala 1), mais 800x600 e 390x844. Sai com 1 se algo falhar.
import { spawn } from 'node:child_process';
import { mkdir, readdir, stat } from 'node:fs/promises';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const TOKEN = 'token-de-desenvolvimento';
const ACERVO = 'Y:\\ACERVO';
const PASTA_DE_DADOS = 'C:\\Users\\operador\\AppData\\Roaming\\Storio-Archiver';
const VOLUME_DE_EXEMPLO = '/Volumes/EXEMPLO';
const LIMITE_TOTAL = 8 * 1024 * 1024;
const NORMAL = { width: 1366, height: 768 };

/** Lê "--chave valor" e "--chave" da linha de comando. */
function lerArgumentos(argv) {
  const opcoes = { python: path.join(RAIZ, '.venv', 'bin', 'python'), porta: '8831', en: false };
  for (let i = 0; i < argv.length; i += 1) {
    const chave = argv[i].replace(/^--/, '');
    const proximo = argv[i + 1];
    if (proximo === undefined || proximo.startsWith('--')) opcoes[chave] = true;
    else opcoes[chave] = argv[++i];
  }
  return opcoes;
}

/** Sobe o servidor do e2e e espera a última linha que ele escreve ao subir; devolve o filho e as linhas. */
function subirServidor(opcoes, lang, porta, rede = false) {
  const script = path.join(RAIZ, 'scripts', 'e2e', 'servidor_m3.py');
  const argumentos = [script, '--port', String(porta), '--lang', lang, ...(rede ? ['--rede'] : [])];
  const filho = spawn(opcoes.python, argumentos, { cwd: RAIZ });
  const ultima = rede ? 'SENHA' : 'ACERVO';
  return new Promise((resolver, recusar) => {
    let saida = '';
    const prazo = setTimeout(() => recusar(new Error(`o servidor não respondeu: ${saida}`)), 30000);
    filho.stdout.on('data', (pedaco) => {
      saida += pedaco;
      if (!new RegExp(`^${ultima} `, 'm').test(saida)) return;
      clearTimeout(prazo);
      const linhas = Object.fromEntries([...saida.matchAll(/^([A-Z]+) (.+)$/gm)].map((m) => [m[1], m[2].trim()]));
      resolver({ filho, url: linhas.URL, rede: linhas.REDE, senha: linhas.SENHA });
    });
    filho.stderr.on('data', (pedaco) => { saida += pedaco; });
    filho.on('exit', (codigo) => recusar(new Error(`o servidor saiu (${codigo}): ${saida}`)));
  });
}

/** Encerra só o servidor que este script subiu (pelo PID dele) e espera ele sair. */
function derrubarServidor(filho) {
  return new Promise((resolver) => {
    if (filho.exitCode !== null) return resolver();
    filho.once('exit', () => resolver());
    process.kill(filho.pid, 'SIGTERM');
  });
}

/** Roda dentro da página: troca a pasta temporária do e2e por caminhos de exemplo, em todo texto visível. */
function trocarCaminhos([dados, volume]) {
  const temporaria = /\/tmp\/storio-archiver-e2e-m3-[^/\s"'\]]+/g;
  const trocar = (texto) => texto
    .replace(/\/tmp\/storio-archiver-e2e-m3-[^/\s"'\]]+\/dados([^\s"',\]]*)/g, (_, resto) => dados + resto.replaceAll('/', '\\'))
    .replace(temporaria, volume);
  // caminho com <wbr> (filtro caminho() dos templates): troca o texto inteiro e devolve as quebras
  for (const caixa of document.querySelectorAll('dd.quebra-tudo')) {
    if (!caixa.textContent.includes('/tmp/') || !caixa.querySelector('wbr')) continue;
    const partes = trocar(caixa.textContent).split(/(?<=[\\/])/);
    caixa.replaceChildren(...partes.flatMap((parte) => [document.createTextNode(parte), document.createElement('wbr')]));
  }
  const caminhante = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let no = caminhante.nextNode(); no; no = caminhante.nextNode()) {
    if (!no.textContent.includes('/tmp/')) continue;
    no.textContent = trocar(no.textContent);
  }
  for (const campo of document.querySelectorAll('textarea, input[type="text"]')) {
    campo.value = campo.value.replace(temporaria, volume);
  }
}

/** Grava a captura da tela visível com o nome estável pedido. */
async function fotografar(aba, saida, nome) {
  await aba.evaluate(trocarCaminhos, [PASTA_DE_DADOS, VOLUME_DE_EXEMPLO]);
  await aba.waitForTimeout(150);
  await aba.screenshot({ path: path.join(saida, `${nome}.png`) });
  process.stdout.write(`  ${nome}.png\n`);
}

/** Abre um contexto com tamanho, idioma (cookie) e, se pedido, já com a sessão local. */
async function abrirContexto(navegador, base, lang, tamanho, { movel = false, entrar = true } = {}) {
  const contexto = await navegador.newContext({
    viewport: tamanho, deviceScaleFactor: 1, isMobile: movel, hasTouch: movel, locale: lang,
  });
  await contexto.addCookies([{ name: 'idioma', value: lang, url: base }]);
  const aba = await contexto.newPage();
  if (entrar) await aba.goto(`${base}/entrar?token=${TOKEN}`);
  return { contexto, aba };
}

/** Vai para a página e espera as fontes e o primeiro retrato ao vivo. */
async function ir(aba, base, caminho, espera = 1500) {
  await aba.goto(`${base}${caminho}`, { waitUntil: 'load' });
  await aba.evaluate(() => document.fonts.ready);
  await aba.waitForTimeout(espera);
}

/** Rola a página até o elemento ficar no topo da área visível. */
async function rolarAte(aba, seletor) {
  await aba.evaluate((s) => {
    const alvo = document.querySelector(s);
    if (alvo) alvo.scrollIntoView({ block: 'start' });
  }, seletor);
  await aba.waitForTimeout(400);
}

/** Abre o diálogo de confirmação do botão, fotografa e cancela (nada é confirmado). */
async function fotografarConfirmacao(aba, saida, seletor, nome) {
  await aba.click(seletor);
  await aba.waitForSelector('#confirmar[open]');
  await aba.waitForTimeout(300);
  await fotografar(aba, saida, nome);
  await aba.click('#confirmar button[value="cancelar"]');
  await aba.waitForTimeout(300);
}

/** Gravação: parada, as duas confirmações, simulando, resultado e o agendador com o console. */
async function capturarGravacao(aba, base, saida) {
  await ir(aba, base, '/gravacao');
  await fotografar(aba, saida, 'gravacao');
  await fotografarConfirmacao(aba, saida, 'button[value="live"]:not([hidden])', 'gravacao-confirmar-real');
  await fotografarConfirmacao(aba, saida, 'button[value="dryrun_sheet"]', 'gravacao-confirmar-planilha');
  await aba.click('button[value="dryrun"]');
  await aba.waitForTimeout(3500);
  await fotografar(aba, saida, 'gravacao-simulando');
  await aba.waitForSelector('#resultado:not([hidden])', { timeout: 60000 });
  await aba.waitForTimeout(800);
  await fotografar(aba, saida, 'gravacao-resultado');
  await rolarAte(aba, '.area-console');
  await fotografar(aba, saida, 'gravacao-console');
}

/** Uma janela do agendador que começa daqui a 3 h e acaba daqui a 9 h (o agora fica fora dela). */
function janelaFechada() {
  const hora = new Date().getHours();
  const texto = (h) => `${String(h % 24).padStart(2, '0')}:00`;
  return [texto(hora + 3), texto(hora + 9)];
}

/** Agendador: a pergunta de programar, o bloco programado (frase e linha do tempo) e o cancelamento. */
async function capturarAgendador(aba, base, saida) {
  await ir(aba, base, '/gravacao');
  const [inicio, fim] = janelaFechada();
  await aba.check('[data-agendador-caixa]');
  await aba.fill('#inicio', inicio);
  await aba.fill('#fim', fim);
  await aba.click('[data-agendador-salvar]');
  await aba.waitForSelector('#agendador-programar[open]');
  await aba.waitForTimeout(300);
  await fotografar(aba, saida, 'gravacao-agendador-programar');
  await Promise.all([aba.waitForNavigation({ waitUntil: 'load' }), aba.click('#agendador-programar button[value="programar"]')]);
  await aba.waitForSelector('.agendador[data-agenda="armed"]', { timeout: 20000 });
  await aba.waitForTimeout(800);
  await rolarAte(aba, '.area-acoes');
  await fotografar(aba, saida, 'gravacao-agendador');
  await Promise.all([aba.waitForNavigation({ waitUntil: 'load' }), aba.click('form[action="/gravacao/parar"] button.perigo')]);
  await aba.waitForSelector('#resultado:not([hidden])', { timeout: 30000 });
  await aba.uncheck('[data-agendador-caixa]');
  await Promise.all([aba.waitForNavigation({ waitUntil: 'load' }), aba.click('[data-agendador-salvar]')]);
  await Promise.all([aba.waitForNavigation({ waitUntil: 'load' }), aba.click('form[action="/gravacao/dispensar"] button')]);
}

/** Varredura: entrada, resultado, tabela e a confirmação de inclusão na planilha. */
async function capturarVarredura(aba, base, saida) {
  await ir(aba, base, '/varredura');
  await aba.fill('#pastas', ACERVO);
  await aba.check('input[name="subpastas"]');
  await aba.click('#form-escanear button.primario');
  await aba.waitForSelector('#tabela-varredura', { timeout: 60000 });
  await aba.waitForTimeout(1500);
  await fotografar(aba, saida, 'varredura-resultado');
  await rolarAte(aba, '.area-acoes');
  await fotografar(aba, saida, 'varredura-tabela');
  await fotografarConfirmacao(aba, saida, 'form[action="/varredura/adicionar"] button.primario', 'varredura-confirmar-inclusao');
}

/** Monitor P5, Log, Configurações, Ajuda e o diálogo de atalhos. */
async function capturarDemais(aba, base, saida) {
  await ir(aba, base, '/monitor');
  await fotografar(aba, saida, 'monitor');
  await ir(aba, base, '/log');
  await fotografar(aba, saida, 'log');
  await ir(aba, base, '/configuracoes');
  await fotografar(aba, saida, 'configuracoes');
  await rolarAte(aba, '.area-rede');
  await fotografar(aba, saida, 'configuracoes-rede');
  await ir(aba, base, '/ajuda');
  await fotografar(aba, saida, 'ajuda');
  await ir(aba, base, '/gravacao');
  await aba.locator('body').press('?');
  await aba.waitForSelector('#atalhos[open]');
  await aba.waitForTimeout(300);
  await fotografar(aba, saida, 'atalhos');
}

/** Tamanhos menores: a entrada, o trilho em 800x600 e a gaveta do celular em 390x844. */
async function capturarTamanhos(navegador, base, lang, saida) {
  const anonimo = await abrirContexto(navegador, base, lang, NORMAL, { entrar: false });
  await ir(anonimo.aba, base, '/entrar', 500);
  await fotografar(anonimo.aba, saida, 'entrar');
  await anonimo.contexto.close();
  const pequeno = await abrirContexto(navegador, base, lang, { width: 800, height: 600 });
  await ir(pequeno.aba, base, '/gravacao');
  await fotografar(pequeno.aba, saida, 'gravacao-800x600');
  await pequeno.contexto.close();
  const celular = await abrirContexto(navegador, base, lang, { width: 390, height: 844 }, { movel: true });
  await ir(celular.aba, base, '/gravacao');
  await fotografar(celular.aba, saida, 'gravacao-390x844');
  await celular.aba.click('[data-menu-abrir]');
  await celular.aba.waitForTimeout(500);
  await fotografar(celular.aba, saida, 'menu-390x844');
  await ir(celular.aba, base, '/varredura');
  await rolarAte(celular.aba, '.area-tabela');
  await fotografar(celular.aba, saida, 'varredura-390x844');
  await celular.contexto.close();
}

/** Acesso pela rede «somente acompanhar»: outro servidor, com senha, visto por um endereço que não é o local. */
async function capturarRede(navegador, opcoes, lang, saida) {
  const servidor = await subirServidor(opcoes, lang, Number(opcoes.porta) + 10, true);
  try {
    if (!servidor.rede || servidor.rede.includes('127.0.0.1')) {
      process.stdout.write('  (sem endereço de rede nesta máquina: captura do acesso pela rede pulada)\n');
      return;
    }
    const { contexto, aba } = await abrirContexto(navegador, servidor.rede, lang, NORMAL, { entrar: false });
    await ir(aba, servidor.rede, '/entrar', 500);
    await fotografar(aba, saida, 'entrar-senha');
    await aba.fill('#senha', servidor.senha);
    await aba.click('button.primario');
    await aba.waitForURL((endereco) => !endereco.pathname.startsWith('/entrar'));
    await ir(aba, servidor.rede, '/gravacao');
    await fotografar(aba, saida, 'gravacao-somente-acompanhar');
    await contexto.close();
  } finally {
    await derrubarServidor(servidor.filho);
  }
}

/** Soma o tamanho dos PNG da pasta de imagens (com a subpasta en/). */
async function tamanhoTotal(pasta) {
  let total = 0;
  for (const item of await readdir(pasta, { withFileTypes: true })) {
    const caminho = path.join(pasta, item.name);
    if (item.isDirectory()) total += await tamanhoTotal(caminho);
    else if (item.name.endsWith('.png')) total += (await stat(caminho)).size;
  }
  return total;
}

/** Sobe o servidor, tira todas as capturas no idioma pedido e encerra o servidor. */
async function principal() {
  const opcoes = lerArgumentos(process.argv.slice(2));
  const lang = opcoes.en ? 'en-US' : 'pt-BR';
  const pastaImagens = path.join(RAIZ, 'docs', 'img');
  const saida = opcoes.en ? path.join(pastaImagens, 'en') : pastaImagens;
  await mkdir(saida, { recursive: true });
  const { filho, url } = await subirServidor(opcoes, lang, Number(opcoes.porta));
  process.stdout.write(`servidor de pé (PID ${filho.pid}) em ${url}; capturas em ${saida}\n`);
  const chromium = createRequire(import.meta.url)('playwright').chromium;
  const navegador = await chromium.launch();
  try {
    const { contexto, aba } = await abrirContexto(navegador, url, lang, NORMAL);
    await capturarGravacao(aba, url, saida);
    await capturarVarredura(aba, url, saida);
    await capturarDemais(aba, url, saida);
    await contexto.close();
    await capturarTamanhos(navegador, url, lang, saida);
    const agenda = await abrirContexto(navegador, url, lang, NORMAL);  // por último: a espera muda o retrato
    await capturarAgendador(agenda.aba, url, saida);
    await agenda.contexto.close();
    await capturarRede(navegador, opcoes, lang, saida);
  } finally {
    await navegador.close();
    await derrubarServidor(filho);
  }
  const total = await tamanhoTotal(pastaImagens);
  process.stdout.write(`total das imagens em docs/img: ${(total / 1024 / 1024).toFixed(2)} MB\n`);
  if (total > LIMITE_TOTAL) throw new Error('as imagens passaram de 8 MB');
}

principal().catch((erro) => {
  process.stdout.write(`FALHOU: ${erro.stack || erro}\n`);
  process.exit(1);
});
