// Gera os ícones do executável a partir do SVG da marca (packaging/icone/storio-archiver.svg).
//
// Uso: NODE_PATH=$(npm root -g) node scripts/gerar_icone.mjs
//
// O Chromium do Playwright desenha o SVG em PNG em cada tamanho; este script monta, sem nenhuma
// biblioteca de imagem, o .ico do Windows (16 a 256, entradas em PNG), o .icns do Mac (16 a 1024,
// entradas em PNG, com margem no padrão da Apple) e o PNG de 512. Os três ficam versionados em
// packaging/icone/; o storio-archiver.spec só os usa. Rode de novo quando o SVG mudar.
import { readFile, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PASTA = path.join(RAIZ, 'packaging', 'icone');
const SVG = path.join(PASTA, 'storio-archiver.svg');
const TAMANHOS_ICO = [16, 24, 32, 48, 64, 128, 256];
const PEQUENO_ATE = 32;
// tipo do .icns -> tamanho em pixels (os "@2x" usam o mesmo desenho do tamanho dobrado)
const TIPOS_ICNS = [
  ['icp4', 16], ['ic11', 32], ['icp5', 32], ['ic12', 64], ['icp6', 64], ['ic07', 128],
  ['ic13', 256], ['ic08', 256], ['ic14', 512], ['ic09', 512], ['ic10', 1024],
];
const FUNDO_CHEIO = '<rect width="512" height="512" rx="112"';
const FUNDO_PEQUENO = '<rect x="96" y="96" width="320" height="320" rx="48"';

/** Importa o Playwright; se o pacote só existir na instalação global, usa o require. */
async function carregarChromium() {
  try {
    return (await import('playwright')).chromium;
  } catch {
    return createRequire(import.meta.url)('playwright').chromium;
  }
}

/** Monta a variante do SVG: "cheio" (Windows), "pequeno" (símbolo maior, até 32 px) ou "mac" (com margem). */
function variante(svg, tipo, tamanho) {
  let saida = svg.replace(/ width="512" height="512">/, ` width="${tamanho}" height="${tamanho}">`);
  if (tipo === 'pequeno') {
    saida = saida.replace('viewBox="0 0 512 512"', 'viewBox="96 96 320 320"').replace(FUNDO_CHEIO, FUNDO_PEQUENO);
  } else if (tipo === 'mac') {
    saida = saida.replace('viewBox="0 0 512 512"', 'viewBox="-56 -56 624 624"');
  }
  return saida;
}

/** Desenha um SVG em PNG do tamanho dado, com fundo transparente. */
async function desenhar(pagina, svg, tamanho) {
  await pagina.setViewportSize({ width: tamanho, height: tamanho });
  await pagina.setContent(`<!doctype html><html><body style="margin:0;background:transparent">${svg}</body></html>`);
  return pagina.screenshot({ omitBackground: true, clip: { x: 0, y: 0, width: tamanho, height: tamanho } });
}

/** Monta um .ico com as imagens PNG dadas (cabeçalho, diretório e os PNG em seguida). */
function montarIco(imagens) {
  const cabecalho = Buffer.alloc(6);
  cabecalho.writeUInt16LE(0, 0);
  cabecalho.writeUInt16LE(1, 2);
  cabecalho.writeUInt16LE(imagens.length, 4);
  const diretorio = Buffer.alloc(16 * imagens.length);
  let deslocamento = 6 + diretorio.length;
  imagens.forEach(([tamanho, png], i) => {
    const base = i * 16;
    diretorio.writeUInt8(tamanho >= 256 ? 0 : tamanho, base);
    diretorio.writeUInt8(tamanho >= 256 ? 0 : tamanho, base + 1);
    diretorio.writeUInt16LE(1, base + 4);
    diretorio.writeUInt16LE(32, base + 6);
    diretorio.writeUInt32LE(png.length, base + 8);
    diretorio.writeUInt32LE(deslocamento, base + 12);
    deslocamento += png.length;
  });
  return Buffer.concat([cabecalho, diretorio, ...imagens.map(([, png]) => png)]);
}

/** Monta um .icns com as entradas (tipo de 4 letras, PNG), cada uma com tipo e tamanho na frente. */
function montarIcns(entradas) {
  const blocos = entradas.map(([tipo, png]) => {
    const cabeca = Buffer.alloc(8);
    cabeca.write(tipo, 0, 'ascii');
    cabeca.writeUInt32BE(png.length + 8, 4);
    return Buffer.concat([cabeca, png]);
  });
  const corpo = Buffer.concat(blocos);
  const cabeca = Buffer.alloc(8);
  cabeca.write('icns', 0, 'ascii');
  cabeca.writeUInt32BE(corpo.length + 8, 4);
  return Buffer.concat([cabeca, corpo]);
}

/** Desenha todos os tamanhos e grava o .ico, o .icns e o PNG de 512 em packaging/icone/. */
async function principal() {
  const svg = await readFile(SVG, 'utf-8');
  const chromium = await carregarChromium();
  const navegador = await chromium.launch();
  try {
    const pagina = await navegador.newPage({ deviceScaleFactor: 1 });
    const ico = [];
    for (const tamanho of TAMANHOS_ICO) {
      const tipo = tamanho <= PEQUENO_ATE ? 'pequeno' : 'cheio';
      ico.push([tamanho, await desenhar(pagina, variante(svg, tipo, tamanho), tamanho)]);
    }
    const mac = new Map();
    for (const tamanho of new Set(TIPOS_ICNS.map(([, t]) => t))) {
      mac.set(tamanho, await desenhar(pagina, variante(svg, 'mac', tamanho), tamanho));
    }
    const png = await desenhar(pagina, variante(svg, 'cheio', 512), 512);
    await writeFile(path.join(PASTA, 'storio-archiver.ico'), montarIco(ico));
    await writeFile(path.join(PASTA, 'storio-archiver.icns'), montarIcns(TIPOS_ICNS.map(([tipo, t]) => [tipo, mac.get(t)])));
    await writeFile(path.join(PASTA, 'storio-archiver.png'), png);
    console.log(`Ícones gravados em ${path.relative(RAIZ, PASTA)}`);
  } finally {
    await navegador.close();
  }
}

await principal();
