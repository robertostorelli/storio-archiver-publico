// Checagens do roteiro do M3 que rodam DENTRO da página (page.evaluate): cada função é autossuficiente.

/**
 * Mede a página: rolagem horizontal, letra visível abaixo do mínimo, alvo de toque pequeno, um h1, um
 * main, ids repetidos, texto cortado e os botões principais (existe, visível, inteiro na largura e se
 * termina dentro da primeira tela).
 * @param {{letra: number, alvo: number, botoes: string[]}} limites
 */
export function medirPagina(limites) {
  const visivel = (el) => el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const raiz = document.documentElement;
  const principal = document.querySelector('main');
  const largura = window.innerWidth;
  const resultado = {
    rolagem: raiz.scrollWidth > largura + 1 || (principal ? principal.scrollWidth > principal.clientWidth + 1 : false),
    letras: [], alvos: [], cortados: [], botoes: {},
    h1: document.querySelectorAll('h1').length, main: document.querySelectorAll('main').length,
    ids: [],
  };
  const vistos = new Set();
  document.querySelectorAll('[id]').forEach((el) => {
    if (vistos.has(el.id)) resultado.ids.push(el.id);
    vistos.add(el.id);
  });
  const caminhante = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let no = caminhante.nextNode(); no; no = caminhante.nextNode()) {
    const el = no.parentElement;
    if (!el || !no.textContent.trim() || el.closest('.sr-only') || !visivel(el)) continue;
    const tamanho = parseFloat(getComputedStyle(el).fontSize);
    if (tamanho + 0.01 < limites.letra) resultado.letras.push(`${tamanho}px «${no.textContent.trim().slice(0, 30)}»`);
  }
  const fraseComLink = (el) => el.tagName === 'A' && !el.classList.contains('botao')
    && el.parentElement && /\S/.test([...el.parentElement.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(''));
  const alvos = 'a, button, summary, select, input, textarea, label.marcar';
  document.querySelectorAll(alvos).forEach((el) => {
    if (!visivel(el) || el.closest('.sr-only') || el.matches('.pular, input[type=hidden], label.marcar input')) return;
    if (fraseComLink(el)) return;
    const caixa = el.getBoundingClientRect();
    if (caixa.width + 0.5 < limites.alvo || caixa.height + 0.5 < limites.alvo) {
      const nome = (el.textContent || el.getAttribute('aria-label') || el.name || el.type || '').trim().slice(0, 30);
      resultado.alvos.push(`${el.tagName.toLowerCase()}.${[...el.classList].join('.')} ${Math.round(caixa.width)}x${Math.round(caixa.height)} «${nome}»`);
    }
  });
  document.querySelectorAll('body *').forEach((el) => {
    if (!el.childNodes.length || el.closest('.sr-only') || !visivel(el)) return;
    const estilo = getComputedStyle(el);
    const corta = ['hidden', 'clip'].includes(estilo.overflowX);
    const temTexto = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (corta && temTexto && el.scrollWidth > el.clientWidth + 1) resultado.cortados.push(el.textContent.trim().slice(0, 30));
  });
  for (const seletor of limites.botoes) {
    const el = [...document.querySelectorAll(seletor)].find((b) => !b.hidden) || null;
    const caixa = el ? el.getBoundingClientRect() : null;
    resultado.botoes[seletor] = {
      existe: Boolean(el),
      visivel: Boolean(el && visivel(el)),
      inteiro: Boolean(caixa && caixa.left >= -0.5 && caixa.right <= largura + 0.5),
      primeiraTela: Boolean(caixa && caixa.bottom <= window.innerHeight + 0.5),
    };
  }
  return resultado;
}

/** Lê, no elemento pedido, os atributos data-* que o servidor e o vivo.js gravam. */
export function lerMarcas(seletor) {
  const el = document.querySelector(seletor);
  return el ? Object.fromEntries([...el.attributes].filter((a) => a.name.startsWith('data-')).map((a) => [a.name, a.value])) : null;
}
