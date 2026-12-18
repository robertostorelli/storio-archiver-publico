// Ao vivo: aplica o retrato do app (o "app" de /api/state e dos eventos FLOW, SCAN, SETTINGS,
// WARNINGS e SCHEDULE) nos elementos marcados com data-* (contrato do item 7.1). Não conhece chave nenhuma
// dos retratos por nome: só segue os caminhos escritos no HTML.
import { anunciar } from './anuncio.js';
import { ClienteEventos, ligarTentarAgora, vigiarConexao } from './eventos.js';
import { carregarTextos, formatarDataHora, textoDe } from './textos.js';

const PARTES = { FLOW: 'flow', SCAN: 'scan', SETTINGS: 'settings', WARNINGS: 'warnings', SCHEDULE: 'schedule' };
const ATRIBUTOS = [
  'data-texto', 'data-valor', 'data-anel', 'data-mostra', 'data-esconde', 'data-mostra-igual',
  'data-liga', 'data-desliga', 'data-marcado', 'data-campo', 'data-estado', 'data-passos', 'data-recarrega',
  'data-marca', 'data-data-hora',
];
const CHAVE_PRESERVA = 'storio-preserva';
const NOME_DE_MARCA = /^[a-z][a-z-]*$/;

/** Lê "flow.result.title" dentro do app; undefined se a parte não veio, null se o caminho passa por null. */
export function lerCaminho(app, caminho) {
  const pedacos = String(caminho || '').split('.');
  if (!app || !(pedacos[0] in app)) return undefined;
  let valor = app;
  for (const pedaco of pedacos) {
    if (valor === null || typeof valor !== 'object' || !(pedaco in valor)) return null;
    valor = valor[pedaco];
  }
  return valor === undefined ? null : valor;
}

/** Regra de "verdadeiro" das convenções: null, false, 0, "", lista vazia e objeto vazio são falsos. */
export function verdadeiro(valor) {
  if (Array.isArray(valor)) return valor.length > 0;
  if (valor && typeof valor === 'object') return Object.keys(valor).length > 0;
  return Boolean(valor);
}

/** Texto de um valor do retrato (vazio para null). */
function comoTexto(valor) {
  return valor === null || valor === undefined ? '' : String(valor);
}

/** Texto comparado pelo data-recarrega: null vale "false" (aviso sem leitura e aviso falso desenham igual). */
function textoDeRecarga(valor) {
  return valor === null ? 'false' : comoTexto(valor);
}

/** Anel de progresso: deslocamento do traço e o número no meio. */
function aplicarAnel(elemento, valor) {
  const numero = Math.min(100, Math.max(0, Number(valor) || 0));
  elemento.querySelector('.anel-frente')?.setAttribute('stroke-dashoffset', String(100 - numero));
  const texto = elemento.querySelector('.anel-valor');
  if (texto) texto.textContent = `${Math.round(numero)}%`;
}

/** Passos do item: feitos antes do atual, o atual e o que falhou. */
function aplicarPassos(lista, app) {
  const atual = comoTexto(lerCaminho(app, lista.getAttribute('data-passos')));
  const falhou = comoTexto(lerCaminho(app, lista.getAttribute('data-passos-falhou')));
  const itens = [...lista.querySelectorAll('[data-passo]')];
  const posicao = itens.findIndex((item) => item.dataset.passo === atual);
  itens.forEach((item, indice) => {
    const nome = item.dataset.passo;
    item.classList.toggle('falhou', nome !== '' && nome === falhou);
    item.classList.toggle('atual', indice === posicao && nome !== falhou);
    item.classList.toggle('feito', posicao >= 0 && indice < posicao && nome !== falhou);
  });
}

/** Depois de fechar o diálogo: confirmado, o formulário já está indo (a página nova chega); senão, recarrega. */
function recarregarDepoisDoDialogo(evento) {
  if (evento.target.returnValue === 'ok') return;
  recarregarPreservando();
}

/** Tira a marca de recarga pendente do diálogo que fechou. */
function limparPendencia(evento) {
  delete evento.target.dataset.recargaPendente;
}

/** Guarda os campos [data-preserva] e recarrega quando nenhum diálogo estiver aberto. */
export function recarregarPreservando() {
  const aberto = document.querySelector('dialog[open]');
  if (aberto) {
    if (aberto.dataset.recargaPendente === '1') return;
    aberto.dataset.recargaPendente = '1';
    aberto.addEventListener('close', limparPendencia, { once: true });
    aberto.addEventListener('close', recarregarDepoisDoDialogo, { once: true });
    return;
  }
  const guardados = {};
  document.querySelectorAll('[data-preserva]').forEach((campo) => {
    if (campo.id) guardados[campo.id] = campo.value;
  });
  try {
    window.sessionStorage.setItem(CHAVE_PRESERVA, JSON.stringify(guardados));
  } catch {
    // sem sessionStorage a recarga segue; o campo volta com o valor do servidor
  }
  window.location.reload();
}

/** Devolve aos campos [data-preserva] o que foi guardado antes da recarga. */
export function devolverPreservados() {
  let guardados = null;
  try {
    guardados = JSON.parse(window.sessionStorage.getItem(CHAVE_PRESERVA) || 'null');
    window.sessionStorage.removeItem(CHAVE_PRESERVA);
  } catch {
    return;
  }
  if (!guardados) return;
  for (const [id, valor] of Object.entries(guardados)) {
    const campo = document.getElementById(id);
    if (campo && campo.hasAttribute('data-preserva')) campo.value = valor;
  }
}

/** Valor de data-<nome> para data-marca: texto como está, true/false, "" para null. */
export function valorDeMarca(valor) {
  if (valor === null || valor === undefined) return '';
  if (typeof valor === 'boolean') return valor ? 'true' : 'false';
  return typeof valor === 'object' ? JSON.stringify(valor) : String(valor);
}

/** data-marca="nome:caminho …": grava data-<nome> com o valor de cada caminho (parte ausente fica). */
export function aplicarMarca(elemento, app) {
  for (const par of String(elemento.getAttribute('data-marca') || '').trim().split(/\s+/)) {
    const corte = par.indexOf(':');
    const nome = par.slice(0, corte);
    if (corte < 1 || !NOME_DE_MARCA.test(nome)) continue;
    const valor = lerCaminho(app, par.slice(corte + 1));
    if (valor !== undefined) elemento.setAttribute(`data-${nome}`, valorDeMarca(valor));
  }
}

/** Texto de data-texto: traduzido pelo catálogo quando há data-traduz e código; senão, o cru. */
function textoDoElemento(elemento, app, caminho, valor, catalogo) {
  if (!elemento.hasAttribute('data-traduz')) return comoTexto(valor);
  if (!catalogo) return null;
  return textoDe(app, caminho, catalogo) ?? comoTexto(valor);
}

/** Aplica um atributo em um elemento; caminho de parte que não veio fica como está. */
function aplicarAtributo(elemento, atributo, app, catalogo) {
  const escrito = elemento.getAttribute(atributo);
  if (atributo === 'data-marca') {
    aplicarMarca(elemento, app);
    return;
  }
  if (atributo === 'data-passos') {
    if (lerCaminho(app, escrito) !== undefined) aplicarPassos(elemento, app);
    return;
  }
  if (atributo === 'data-mostra-igual') {
    const corte = escrito.indexOf(':');
    const valor = lerCaminho(app, escrito.slice(0, corte));
    if (valor !== undefined) elemento.hidden = comoTexto(valor) !== escrito.slice(corte + 1);
    return;
  }
  const valor = lerCaminho(app, escrito);
  if (valor === undefined) return;
  if (atributo === 'data-texto') {
    const texto = textoDoElemento(elemento, app, escrito, valor, catalogo);
    if (texto !== null && elemento.textContent !== texto) elemento.textContent = texto;
    return;
  }
  if (atributo === 'data-data-hora') {
    elemento.textContent = formatarDataHora(valor, document.documentElement.lang);
    return;
  }
  aplicarValor(elemento, atributo, valor);
}

/** O efeito de cada atributo do contrato. */
function aplicarValor(elemento, atributo, valor) {
  const focado = elemento === document.activeElement;
  switch (atributo) {
    case 'data-valor': elemento.value = Number(valor) || 0; break;
    case 'data-anel': aplicarAnel(elemento, valor); break;
    case 'data-mostra': elemento.hidden = !verdadeiro(valor); break;
    case 'data-esconde': elemento.hidden = verdadeiro(valor); break;
    case 'data-liga': elemento.disabled = !verdadeiro(valor); break;
    case 'data-desliga': elemento.disabled = verdadeiro(valor); break;
    case 'data-marcado': if (!focado && elemento.dataset.alterado !== '1') elemento.checked = verdadeiro(valor); break;
    case 'data-campo': if (!focado && elemento.dataset.alterado !== '1') elemento.value = comoTexto(valor); break;
    case 'data-estado': elemento.setAttribute('data-estado-valor', comoTexto(valor)); break;
    case 'data-recarrega':
      if (textoDeRecarga(valor) !== elemento.getAttribute('data-recarrega-valor')) recarregarPreservando();
      break;
    default: break;
  }
}

/**
 * Aplica o retrato em todos os elementos marcados dentro da raiz (as partes ausentes ficam como estão).
 * Sem catálogo, os elementos com data-traduz ficam com o texto que o servidor já traduziu.
 */
export function aplicarRetrato(raiz, app, catalogo = null) {
  if (!raiz || !app) return;
  for (const atributo of ATRIBUTOS) {
    raiz.querySelectorAll(`[${atributo}]`).forEach((elemento) => aplicarAtributo(elemento, atributo, app, catalogo));
  }
}

/** Textos da conexão lidos da raiz da página (data-t-*). */
export function textosDaPagina(pagina) {
  const dados = pagina.dataset;
  return {
    conectado: dados.tConectado,
    reconectando: dados.tReconectando,
    parado: dados.tParado,
    linhas: dados.tLinhas || '{n}',
    linha: dados.tLinha || '1',
  };
}

/** Separa um lote: o último retrato de cada parte (com o seq do FLOW que trocou de execução) e as linhas. */
export function separarLote(eventos, runNo) {
  const app = {};
  const linhas = [];
  let novaExecucao = null;
  for (const evento of eventos) {
    const parte = PARTES[evento.type];
    if (evento.type === 'LOG_LINE') linhas.push(evento);
    if (!parte || !evento.data || !(parte in evento.data)) continue;
    app[parte] = evento.data[parte];
    const numero = parte === 'flow' ? evento.data.flow?.run_no : undefined;
    if (numero !== undefined && String(numero) !== String(runNo) && novaExecucao === null) {
      novaExecucao = { seq: evento.seq, runNo: numero };
    }
  }
  return { app, linhas, novaExecucao };
}

/**
 * Liga a página aos eventos: aplica cada retrato, entrega as linhas de log e cuida do reset.
 * @param {object} opcoes { pagina, aoLog(linhas), aoLimpar(), aoAplicar(app), runNo }
 */
export function ligarAoVivo({ pagina, aoLog, aoLimpar, aoAplicar, runNo = '' }) {
  const textos = textosDaPagina(pagina);
  const cursor = String(pagina.dataset.cursor || '');
  const bootId = cursor.slice(0, Math.max(0, cursor.lastIndexOf(':')));
  let execucao = runNo;
  let catalogo = null;
  let ultimo = {};
  const aplicar = (app) => {
    ultimo = { ...ultimo, ...app };
    aplicarRetrato(document, app, catalogo);
    anunciar(document);
    aoAplicar?.(app, catalogo);
  };
  carregarTextos(pagina.dataset.textosUrl).then((lido) => {
    catalogo = lido;
    aplicarRetrato(document, ultimo, catalogo);
  });
  const receber = (eventos) => {
    const lote = separarLote(eventos, execucao);
    let linhas = lote.linhas;
    if (lote.novaExecucao) {
      execucao = lote.novaExecucao.runNo;
      aoLimpar?.();
      linhas = linhas.filter((evento) => evento.seq > lote.novaExecucao.seq);
    }
    aplicar(lote.app);
    if (linhas.length) aoLog?.(linhas);
  };
  const reiniciar = (estado) => {
    if (bootId && estado.boot_id && estado.boot_id !== bootId) {
      window.location.reload();
      return;
    }
    if (estado.app?.flow) execucao = estado.app.flow.run_no;
    aplicar(estado.app || {});
  };
  const cliente = new ClienteEventos({
    cursor: pagina.dataset.cursor || '',
    topicos: pagina.dataset.topicos || 'state',
    aoReceber: receber,
    aoMudarEstado: vigiarConexao(textos),
    aoLimpar: () => aoLimpar?.(),
    aoReiniciar: reiniciar,
  });
  cliente.aplicarApp = aplicar; // quem precisa aplicar um retrato lido à parte (ex.: o minuto do agendador)
  cliente.iniciar();
  ligarTentarAgora(cliente);
  window.addEventListener('pagehide', () => cliente.parar());
  window.addEventListener('pageshow', (evento) => {
    if (evento.persisted) cliente.iniciar();
  });
  return cliente;
}
