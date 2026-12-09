// Storio-Archiver: a casca do JavaScript da interface. Gaveta do menu, dicas do trilho, diálogos,
// atalhos de teclado e a escolha da página (cada página liga o próprio "ao vivo"). Tudo o mais é
// HTML e CSS: sem este arquivo a interface continua funcionando por formulário.
import { iniciarCopiaECola } from './area.js';
import { iniciarFormularios } from './formularios.js';
import { iniciarGravacao } from './gravacao.js';
import { iniciarLog } from './log.js';
import { iniciarMonitor } from './monitor.js';
import { iniciarTeclado } from './teclado.js';
import { iniciarVarredura } from './varredura.js';
import { ligarAoVivo } from './vivo.js';

const raiz = document.documentElement;
const FAIXA_LARGA = '(min-width: 47.5em)';
const PAGINAS = {
  gravacao: iniciarGravacao,
  varredura: iniciarVarredura,
  monitor: iniciarMonitor,
  log: iniciarLog,
};

raiz.classList.replace('sem-js', 'com-js');

// ---------------------------------------------------------------- gaveta do menu

/** A gaveta abre sem JS por #menu; com JS, abre por classe, trava a rolagem e fecha no Esc. */
function iniciarGaveta() {
  const gaveta = document.getElementById('menu');
  const abrir = document.querySelector('[data-menu-abrir]');
  if (!gaveta || !abrir) return;
  const larga = window.matchMedia(FAIXA_LARGA);

  const mudar = (aberta) => {
    raiz.classList.toggle('menu-aberto', aberta);
    raiz.classList.toggle('menu-travado', aberta);
    abrir.setAttribute('aria-expanded', String(aberta));
    const foco = aberta ? gaveta.querySelector('[data-menu-fechar]') : abrir;
    if (foco && !larga.matches) foco.focus();
  };

  if (window.location.hash === '#menu') {
    window.history.replaceState(null, '', window.location.pathname + window.location.search);
    if (!larga.matches) mudar(true);
  }
  abrir.setAttribute('role', 'button');
  abrir.setAttribute('aria-expanded', 'false');
  abrir.addEventListener('click', (evento) => {
    evento.preventDefault();
    mudar(true);
  });
  document.querySelectorAll('[data-menu-fechar]').forEach((fechar) => {
    fechar.addEventListener('click', (evento) => {
      evento.preventDefault();
      mudar(false);
    });
  });
  document.addEventListener('keydown', (evento) => {
    if (evento.key === 'Escape' && raiz.classList.contains('menu-aberto')) mudar(false);
  });
  larga.addEventListener('change', () => {
    if (larga.matches && raiz.classList.contains('menu-aberto')) mudar(false);
  });
}

/** No trilho de ícones, alinha a dica ao item mesmo quando o trilho está rolado. */
function iniciarDicas() {
  const lateral = document.getElementById('menu');
  if (!lateral) return;
  const alinhar = (evento) => {
    const alvo = evento.target instanceof Element ? evento.target.closest('.menu-item, .estado-caixa') : null;
    const dica = alvo?.querySelector('.menu-nome, .estado-detalhe');
    if (!dica) return;
    const caixa = alvo.getBoundingClientRect();
    dica.style.setProperty('--dica-topo', `${caixa.top + caixa.height / 2}px`);
    dica.style.setProperty('--dica-desvio', '-50%');
  };
  lateral.addEventListener('pointerover', alinhar);
  lateral.addEventListener('focusin', alinhar);
}

// ---------------------------------------------------------------- diálogos

/** Abre e fecha <dialog> por atributo (data-abre-dialogo, data-fecha-dialogo, clique no fundo); ao fechar, o foco volta a quem abriu. */
function iniciarDialogos() {
  let quemAbriu = null;
  document.addEventListener('close', (evento) => {
    if (evento.target instanceof HTMLDialogElement && quemAbriu?.isConnected) quemAbriu.focus();
    quemAbriu = null;
  }, true);
  document.addEventListener('click', (evento) => {
    const alvo = evento.target instanceof Element ? evento.target : null;
    if (!alvo) return;
    const abre = alvo.closest('[data-abre-dialogo]');
    if (abre) {
      const dialogo = document.getElementById(abre.getAttribute('data-abre-dialogo'));
      if (dialogo && typeof dialogo.showModal === 'function' && !dialogo.open) {
        evento.preventDefault();
        quemAbriu = abre;
        dialogo.showModal();
      }
      return;
    }
    const fecha = alvo.closest('[data-fecha-dialogo]');
    if (fecha) fecha.closest('dialog')?.close();
    else if (alvo instanceof HTMLDialogElement) alvo.close();
  });
}

// ---------------------------------------------------------------- páginas

/** Escolhe a página pela raiz (#pagina[data-pagina]); as demais só ligam o estado ao vivo. */
function iniciarPagina() {
  const pagina = document.getElementById('pagina');
  if (!pagina) return;
  const iniciar = PAGINAS[pagina.dataset.pagina];
  if (iniciar) iniciar();
  else ligarAoVivo({ pagina });
}

iniciarGaveta();
iniciarDicas();
iniciarDialogos();
iniciarFormularios(document);
iniciarCopiaECola(document);
iniciarTeclado(document);
iniciarPagina();
