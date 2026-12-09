// Teclado: atalhos de uma tecla (?, /, g + letra), que a pessoa pode desligar no diálogo #atalhos,
// e a tabela [data-navegavel] com uma parada de tabulação e setas. Nenhum atalho inicia, para ou grava.

const CHAVE_LIGADOS = 'storio-archiver.atalhos';
const ESPERA_G = 1000;
const SALTO = 10;
const DESTINOS = { g: '/gravacao', v: '/varredura', l: '/log', c: '/configuracoes', a: '/ajuda', m: '/monitor' };
const MOVIMENTOS = { ArrowUp: -1, ArrowDown: 1, PageUp: -SALTO, PageDown: SALTO };

/** Lê se os atalhos de uma tecla estão ligados neste navegador (sem armazenamento, ligados). */
export function atalhosLigados() {
  try {
    return window.localStorage.getItem(CHAVE_LIGADOS) !== 'desligados';
  } catch {
    return true;
  }
}

/** Guarda a escolha da caixa «Atalhos de uma tecla ligados». */
function guardarLigados(ligados) {
  try {
    window.localStorage.setItem(CHAVE_LIGADOS, ligados ? 'ligados' : 'desligados');
  } catch {
    // sem armazenamento a escolha vale só até recarregar a página
  }
}

/** Diz se o foco está num lugar em que a tecla é texto (campo, seleção, área de texto, editável). */
export function digitando(alvo) {
  if (!(alvo instanceof Element)) return false;
  if (alvo.isContentEditable) return true;
  if (alvo instanceof HTMLTextAreaElement || alvo instanceof HTMLSelectElement) return true;
  if (!(alvo instanceof HTMLInputElement)) return false;
  return !['checkbox', 'radio', 'button', 'submit', 'reset', 'range', 'color', 'file'].includes(alvo.type);
}

/** Endereço do menu para a letra depois do "g"; só se o item existe e está ligado (o Monitor, só com debug). */
export function destinoDe(letra, raiz) {
  const href = DESTINOS[letra];
  if (!href) return '';
  const item = raiz.querySelector(`#menu a[href="${href}"]:not([aria-disabled="true"])`);
  return item ? href : '';
}

/** Abre o diálogo de atalhos (a caixa de desligar mora nele). */
function abrirAtalhos(raiz) {
  const dialogo = raiz.getElementById ? raiz.getElementById('atalhos') : document.getElementById('atalhos');
  if (dialogo && typeof dialogo.showModal === 'function' && !dialogo.open) dialogo.showModal();
}

/** Trata a tecla de atalho; devolve true se usou a tecla. */
function tratarAtalho(evento, raiz, estado) {
  const agora = Date.now();
  if (estado.g && agora - estado.g <= ESPERA_G) {
    estado.g = 0;
    const destino = destinoDe(evento.key.toLowerCase(), raiz);
    if (destino) window.location.assign(destino);
    return Boolean(destino);
  }
  estado.g = 0;
  if (evento.key === '?') {
    abrirAtalhos(raiz);
    return true;
  }
  if (evento.key === '/') {
    const busca = raiz.querySelector('[data-foco-busca]');
    if (busca) busca.focus();
    return Boolean(busca);
  }
  if (evento.key === 'g') {
    estado.g = agora;
    return true;
  }
  return false;
}

/** Liga os atalhos de uma tecla no documento. */
function ligarAtalhos(raiz) {
  const estado = { g: 0 };
  const caixa = raiz.querySelector('[data-atalhos-ligados]');
  if (caixa) {
    caixa.checked = atalhosLigados();
    caixa.addEventListener('change', () => guardarLigados(caixa.checked));
  }
  raiz.addEventListener('keydown', (evento) => {
    if (evento.defaultPrevented || evento.ctrlKey || evento.altKey || evento.metaKey) return;
    if (digitando(evento.target) || document.querySelector('dialog[open]') || !atalhosLigados()) return;
    if (tratarAtalho(evento, raiz, estado)) evento.preventDefault();
  });
}

/** Botões de seleção das linhas da tabela, na ordem. */
function botoesDaTabela(tabela) {
  return [...tabela.querySelectorAll('tbody tr .marca-linha')];
}

/** Põe a parada de tabulação (e, se pedido, o foco) no botão escolhido. */
export function focarLinha(tabela, indice, focar = true) {
  const botoes = botoesDaTabela(tabela);
  if (!botoes.length) return;
  const escolhido = Math.max(0, Math.min(botoes.length - 1, indice));
  botoes.forEach((botao, posicao) => botao.setAttribute('tabindex', posicao === escolhido ? '0' : '-1'));
  if (focar) botoes[escolhido].focus();
}

/** Próxima posição para a tecla (setas, PageUp/PageDown, Home e End), ou null se a tecla não é da tabela. */
export function proximaLinha(tecla, atual, total) {
  if (tecla === 'Home') return 0;
  if (tecla === 'End') return total - 1;
  if (!(tecla in MOVIMENTOS)) return null;
  return Math.max(0, Math.min(total - 1, atual + MOVIMENTOS[tecla]));
}

/** Marca a linha com foco (.linha-foco) e guarda a parada de tabulação nela. */
function marcarFoco(tabela, evento) {
  const botao = evento.target instanceof Element ? evento.target.closest('.marca-linha') : null;
  tabela.querySelectorAll('.linha-foco').forEach((linha) => linha.classList.remove('linha-foco'));
  if (!botao) return;
  botao.closest('tr')?.classList.add('linha-foco');
  focarLinha(tabela, botoesDaTabela(tabela).indexOf(botao), false);
}

/** Foco no botão da âncora só depois da carga: o navegador, ao ir até a âncora, tira o foco dado antes. */
function focarDepoisDaCarga(botao) {
  const focar = () => window.setTimeout(() => botao.focus(), 0);
  if (document.readyState === 'complete') focar();
  else window.addEventListener('load', focar, { once: true });
}

/** Liga uma tabela [data-navegavel]: uma parada de tabulação e as teclas de movimento. */
export function ligarTabela(tabela) {
  const botoes = botoesDaTabela(tabela);
  if (!botoes.length) return;
  const ancora = window.location.hash.slice(1);
  // CSS.escape só no nome: escapar o "#" junto vira seletor de tipo e nunca acha a linha
  const alvo = ancora ? tabela.querySelector(`#${CSS.escape(ancora)} .marca-linha`) : null;
  focarLinha(tabela, alvo ? botoes.indexOf(alvo) : 0, false);
  if (alvo) focarDepoisDaCarga(alvo);
  tabela.addEventListener('focusin', (evento) => marcarFoco(tabela, evento));
  tabela.addEventListener('focusout', () => tabela.querySelectorAll('.linha-foco').forEach((l) => l.classList.remove('linha-foco')));
  tabela.addEventListener('keydown', (evento) => {
    const botao = evento.target instanceof Element ? evento.target.closest('.marca-linha') : null;
    if (!botao || evento.ctrlKey || evento.altKey || evento.metaKey) return;
    const todos = botoesDaTabela(tabela);
    const proxima = proximaLinha(evento.key, todos.indexOf(botao), todos.length);
    if (proxima === null) return;
    evento.preventDefault();
    focarLinha(tabela, proxima);
  });
}

/** Liga os atalhos e a navegação por teclado dentro da raiz (o documento). */
export function iniciarTeclado(raiz) {
  if (!raiz) return;
  ligarAtalhos(raiz);
  raiz.querySelectorAll('[data-navegavel]').forEach((tabela) => ligarTabela(tabela));
}
