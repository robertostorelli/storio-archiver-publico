// Textos de estado no idioma da página: o catálogo de /api/textos e o "i18n" (código + parâmetros)
// que o servidor põe em cada parte do retrato. Sem catálogo ou sem código, vale o texto cru.

const VAZIO = Object.freeze({ lang: '', textos: {}, codigos: {} });
const MESES_EN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/**
 * Endereço do catálogo com o idioma da página: a resposta fica um dia no cache do navegador e o idioma
 * vem da sessão, então sem ele a troca de idioma traria o catálogo velho na mesma URL.
 */
export function enderecoDosTextos(url, lang) {
  if (!lang) return url;
  const separador = String(url).includes('?') ? '&' : '?';
  return `${url}${separador}lang=${encodeURIComponent(lang)}`;
}

/** Lê o catálogo de textos (uma vez por página); falha de rede ou resposta torta dá o catálogo vazio. */
export async function carregarTextos(url) {
  if (!url) return { ...VAZIO };
  try {
    const lang = globalThis.document?.documentElement?.lang || '';
    const resposta = await fetch(enderecoDosTextos(url, lang), { credentials: 'same-origin', headers: { Accept: 'application/json' } });
    if (!resposta.ok) return { ...VAZIO };
    const corpo = await resposta.json();
    return {
      lang: String(corpo.lang || ''),
      textos: corpo.textos && typeof corpo.textos === 'object' ? corpo.textos : {},
      codigos: corpo.codigos && typeof corpo.codigos === 'object' ? corpo.codigos : {},
    };
  } catch {
    return { ...VAZIO };
  }
}

/** Troca cada {nome} pelo valor; nome sem valor fica como está. */
export function formatar(modelo, args) {
  const valores = args || {};
  return String(modelo ?? '').replace(/\{(\w+)\}/g, (inteiro, nome) => (
    Object.prototype.hasOwnProperty.call(valores, nome) ? String(valores[nome]) : inteiro
  ));
}

/**
 * Texto traduzido de um caminho do retrato ("flow.result.title" lê app.flow.i18n["result.title"]),
 * ou null se não há i18n para ele ou o catálogo não traz o modelo.
 */
export function textoDe(app, caminho, catalogo) {
  const [parte, ...resto] = String(caminho || '').split('.');
  const segmentos = app?.[parte]?.i18n?.[resto.join('.')];
  const textos = catalogo?.textos;
  if (!Array.isArray(segmentos) || !segmentos.length || !textos) return null;
  const linhas = [];
  for (const segmento of segmentos) {
    const modelo = Array.isArray(segmento) ? textos[segmento[0]] : undefined;
    if (modelo === undefined) return null;
    linhas.push(formatar(modelo, segmento[1]));
  }
  return linhas.join('\n');
}

/** Descrição de um código de log no catálogo ("" se não houver). */
export function descricaoDoCodigo(catalogo, codigo) {
  const descricao = catalogo?.codigos?.[codigo];
  return typeof descricao === 'string' ? descricao : '';
}

/** Dois dígitos. */
function doisDigitos(numero) {
  return String(numero).padStart(2, '0');
}

/** Data e hora de um valor ISO: "27/11/2026 às 14:05" ou "Nov 27, 2026, 2:05 PM"; inválido volta como veio. */
export function formatarDataHora(iso, lang) {
  const texto = String(iso || '');
  const momento = new Date(texto);
  if (!texto || Number.isNaN(momento.getTime())) return texto;
  const hora = momento.getHours();
  const minuto = doisDigitos(momento.getMinutes());
  if (String(lang).toLowerCase().startsWith('en')) {
    const meio = hora < 12 ? 'AM' : 'PM';
    const data = `${MESES_EN[momento.getMonth()]} ${momento.getDate()}, ${momento.getFullYear()}`;
    return `${data}, ${hora % 12 || 12}:${minuto} ${meio}`;
  }
  const data = `${doisDigitos(momento.getDate())}/${doisDigitos(momento.getMonth() + 1)}/${momento.getFullYear()}`;
  return `${data} às ${doisDigitos(hora)}:${minuto}`;
}
