// Roteiro do M2 no navegador (Playwright), com e sem JavaScript:
//   entrar pelo token -> Gravação -> «Simular gravação» -> anel em 100 % e o resultado (com JS sem
//   recarregar; sem JS pelo «Atualizar») -> iniciar de novo e «Parar» -> «Gravação parada» ->
//   Varredura: colar a pasta do acervo -> «Escanear e comparar» -> tabela -> «Selecionar não
//   cadastradas» -> «Exportar CSV» (BOM, ";" e 10 colunas) -> «Adicionar selecionadas na planilha»
//   -> confirmar -> «AutoLogagem concluída» e a linha como AutoLogagem. Sem erro de CSP no console.
//
// Uso: node scripts/e2e/roteiro_m2.mjs --url http://127.0.0.1:8799 --acervo 'Y:\ACERVO' --js sim|nao [--token T]
// O servidor é o de scripts/e2e/servidor_m2.py (ele mostra a URL, o token e a pasta do acervo).
// Rode cada modo (--js sim e --js nao) contra um servidor NOVO: a inclusão muda a planilha falsa, e
// numa segunda passada não sobra pasta «não cadastrada» para selecionar.
// Sai com código 1 se algo falhar.
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';

const ESPERA_MS = 60000;
const PASSO_MS = 500;
const COLUNAS_DO_CSV = 10;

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
  const opcoes = { url: 'http://127.0.0.1:8799', token: 'token-de-desenvolvimento', acervo: '', js: 'sim' };
  for (let i = 0; i < argv.length; i += 2) opcoes[argv[i].replace(/^--/, '')] = argv[i + 1];
  return opcoes;
}

/** Falha com uma mensagem clara. */
function exigir(condicao, mensagem) {
  if (!condicao) throw new Error(mensagem);
}

/** Espera uma condição na página; sem JavaScript, clica em «Atualizar» a cada volta. */
async function esperar(aba, comJs, condicao, descricao) {
  const limite = Date.now() + ESPERA_MS;
  while (Date.now() < limite) {
    if (await aba.evaluate(condicao).catch(() => false)) return;
    if (!comJs) await aba.click('.pagina-cabecalho a.so-sem-js');
    else await aba.waitForTimeout(PASSO_MS);
  }
  throw new Error(`não aconteceu a tempo: ${descricao}`);
}

/** Visível = existe e não está com hidden. */
function visivel(seletor) {
  const elemento = document.querySelector(seletor);
  return Boolean(elemento && !elemento.hidden);
}

/** Texto do resultado final, se a faixa está visível. */
function tituloDoResultado() {
  const faixa = document.getElementById('resultado');
  return faixa && !faixa.hidden ? document.getElementById('resultado-titulo').textContent : '';
}

/** Gravação: simular até o fim e depois simular de novo e parar. */
async function gravar(aba, opcoes, comJs) {
  await aba.goto(`${opcoes.url}/gravacao`);
  exigir(await aba.locator('button[value="dryrun"]').isVisible(), 'sem o botão Simular gravação (debug)');
  await aba.click('button[value="dryrun"]');
  await aba.waitForURL(/\/gravacao$/);
  if (comJs) await aba.evaluate(() => { window.semRecarregar = true; });
  await esperar(aba, comJs, () => document.querySelector('.anel-valor')?.textContent === '100%', 'anel em 100%');
  await esperar(aba, comJs, () => document.getElementById('resultado-titulo')?.textContent === 'Processo concluído'
    && !document.getElementById('resultado').hidden, 'resultado «Processo concluído»');
  if (comJs) exigir(await aba.evaluate(() => window.semRecarregar === true), 'a página recarregou no meio do fluxo');
  await esperar(aba, comJs, () => !document.querySelector('button[value="dryrun"]').disabled, 'botões livres');
  await aba.click('button[value="dryrun"]');
  await aba.waitForURL(/\/gravacao$/);
  await esperar(aba, comJs, () => !document.querySelector('form[action="/gravacao/parar"] button').disabled, 'Parar ligado');
  await aba.click('form[action="/gravacao/parar"] button');
  await aba.waitForURL(/\/gravacao$/);
  await esperar(aba, comJs, () => {
    const faixa = document.getElementById('resultado');
    return faixa && !faixa.hidden && document.getElementById('resultado-titulo').textContent === 'Gravação parada';
  }, 'resultado «Gravação parada»');
  const titulo = await aba.evaluate(tituloDoResultado);
  exigir(titulo === 'Gravação parada', `resultado inesperado: ${titulo}`);
}

/** Varredura: colar (com JS, pela área de transferência) e escanear até a tabela aparecer. */
async function escanear(aba, opcoes, comJs) {
  await aba.goto(`${opcoes.url}/varredura`);
  if (comJs) {
    await aba.evaluate((texto) => navigator.clipboard.writeText(texto), opcoes.acervo);
    await aba.click('[data-colar="#pastas"]');
    await aba.waitForFunction(() => document.getElementById('pastas').value.trim() !== '');
  } else {
    await aba.fill('#pastas', opcoes.acervo);
  }
  await aba.click('#form-escanear button.primario');
  await aba.waitForURL(/\/varredura/);
  await esperar(aba, comJs, () => document.querySelectorAll('#tabela-varredura tbody tr').length === 3, 'tabela com 3 linhas');
}

/** Seleciona as não cadastradas e confere o contador. */
async function selecionar(aba, comJs) {
  await aba.click('button[name="acao"][value="nao_cadastradas"]');
  await aba.waitForURL(/\/varredura/);
  await esperar(aba, comJs, () => /Selecionadas: 1 \/ 3/.test(document.body.textContent), 'uma selecionada');
}

/** Exporta o CSV e confere BOM, separador e as 10 colunas do cabeçalho. */
async function exportar(aba) {
  const [baixado] = await Promise.all([aba.waitForEvent('download'), aba.click('a[href="/varredura/exportar.csv"]')]);
  const conteudo = await readFile(await baixado.path());
  exigir(conteudo[0] === 0xef && conteudo[1] === 0xbb && conteudo[2] === 0xbf, 'CSV sem BOM');
  const cabecalho = conteudo.toString('utf-8').replace(/^﻿/, '').split(/\r?\n/)[0];
  exigir(cabecalho.split(';').length === COLUNAS_DO_CSV, `CSV com colunas erradas: ${cabecalho}`);
  exigir(/^varredura_storio_\d{8}_\d{6}\.csv$/.test(baixado.suggestedFilename()), 'nome do CSV fora do padrão');
}

/** Adiciona na planilha passando pela confirmação (diálogo com JS, página sem JS). */
async function adicionar(aba, comJs) {
  await aba.click('form[action="/varredura/adicionar"] button.primario');
  if (comJs) {
    await aba.waitForSelector('#confirmar[open]');
    await aba.click('#confirmar [data-confirma-ok]');
  } else {
    await aba.waitForURL(/confirmar-inclusao/);
    await aba.click('form[action="/varredura/adicionar"] button.primario');
  }
  await aba.waitForURL(/\/varredura/);
  await esperar(aba, comJs, () => document.getElementById('aviso-varredura-titulo')?.textContent === 'AutoLogagem concluída'
    && !document.getElementById('aviso-varredura').hidden, 'aviso «AutoLogagem concluída»');
  await esperar(aba, comJs, () => [...document.querySelectorAll('#tabela-varredura tbody td')]
    .some((celula) => celula.textContent.trim() === 'AutoLogagem'), 'linha como AutoLogagem');
}

/** Roda o roteiro inteiro em um contexto novo; devolve a lista de falhas. */
async function rodar(navegador, opcoes, comJs) {
  const contexto = await navegador.newContext({ javaScriptEnabled: comJs, acceptDownloads: true });
  if (comJs) await contexto.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: opcoes.url });
  const aba = await contexto.newPage();
  const erros = [];
  aba.on('console', (mensagem) => {
    if (mensagem.type() === 'error') erros.push(mensagem.text());
  });
  aba.on('pageerror', (erro) => erros.push(String(erro)));
  const falhas = [];
  try {
    await aba.goto(`${opcoes.url}/entrar?token=${opcoes.token}`);
    exigir(new URL(aba.url()).pathname === '/', 'a entrada pelo token não levou para a página inicial');
    exigir((await aba.textContent('h1')) === 'Gravação', 'a página inicial não é a Gravação');
    await gravar(aba, opcoes, comJs);
    await escanear(aba, opcoes, comJs);
    await selecionar(aba, comJs);
    await exportar(aba);
    await adicionar(aba, comJs);
  } catch (erro) {
    falhas.push(String(erro.stack || erro.message || erro));
  }
  const csp = erros.filter((texto) => /Content Security Policy|Refused to/i.test(texto));
  if (csp.length) falhas.push(`erros de CSP: ${csp.join(' | ')}`);
  if (comJs && erros.length) falhas.push(`erros no console: ${erros.join(' | ')}`);
  await contexto.close();
  return falhas;
}

/** Roda o roteiro no modo pedido (com ou sem JavaScript) e sai com 1 se algo falhou. */
async function principal() {
  const opcoes = lerArgumentos(process.argv.slice(2));
  exigir(opcoes.acervo, 'informe --acervo (a pasta que o servidor_m2.py mostra)');
  exigir(['sim', 'nao'].includes(opcoes.js), 'informe --js sim ou --js nao (um servidor novo para cada)');
  const chromium = await carregarChromium();
  const navegador = await chromium.launch();
  const comJs = opcoes.js === 'sim';
  const falhas = await rodar(navegador, opcoes, comJs);
  const rotulo = comJs ? 'com JavaScript' : 'sem JavaScript';
  process.stdout.write(falhas.length ? `FALHOU ${rotulo}:\n  ${falhas.join('\n  ')}\n` : `ok ${rotulo}\n`);
  await navegador.close();
  process.exit(falhas.length ? 1 : 0);
}

principal().catch((erro) => {
  process.stdout.write(`FALHOU: ${erro}\n`);
  process.exit(1);
});
