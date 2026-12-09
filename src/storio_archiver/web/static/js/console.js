// Console de log da página: insere em lote, mantém no máximo `limite` linhas e segue a ponta (o fim
// no console da Gravação, o topo no histórico do Log) quando a pessoa já está nela. Pausado, as
// linhas novas esperam numa fila (até o limite) e o contador «{n} linhas novas» aparece; Continuar
// despeja a fila na ordem. Rolar para longe da ponta não pausa sozinho.

const NIVEIS = new Set(['trace', 'debug', 'info', 'success', 'warning', 'error', 'critical']);
const PERTO_DA_PONTA = 48;
const PADRAO = {
  rolagem: 'console-rolagem',
  caixa: 'console-linhas',
  vazio: 'console-vazio',
  contagem: 'console-contagem',
  novas: 'console-novas',
  noTopo: false,
  descrever: null,
};

/** 1.234 em português, 1,234 em inglês (o idioma vem do <html lang>). */
export function formatarNumero(valor) {
  const texto = String(Math.trunc(valor)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return document.documentElement.lang === 'en-US' ? texto : texto.replace(/,/g, '.');
}

/** Troca o texto de um elemento, se ele existir e o texto for outro. */
function escrever(alvo, texto) {
  if (alvo && alvo.textContent !== texto) alvo.textContent = texto;
}

/** Monta uma linha com a classe do nível (nível desconhecido vira info) e, se houver, a descrição. */
function novaLinha(evento, descrever) {
  const linha = document.createElement('div');
  const nivel = String(evento.data?.level || 'info').toLowerCase();
  linha.className = `log-linha nivel-${NIVEIS.has(nivel) ? nivel : 'info'}`;
  linha.textContent = String(evento.data?.line ?? '');
  const sobre = descrever ? descrever(evento) : '';
  if (sobre) {
    const extra = document.createElement('span');
    extra.className = 'log-descricao';
    extra.textContent = sobre;
    linha.append(extra);
  }
  return linha;
}

/** Tira as linhas que passaram do limite, do lado oposto à ponta. */
function aparar(caixa, limite, noTopo) {
  const excesso = caixa.childElementCount - limite;
  if (excesso <= 0) return;
  const corte = document.createRange();
  if (noTopo) {
    corte.setStartBefore(caixa.children[limite]);
    corte.setEndAfter(caixa.lastElementChild);
  } else {
    corte.setStartBefore(caixa.firstElementChild);
    corte.setEndBefore(caixa.children[excesso]);
  }
  corte.deleteContents();
}

/** Diz se a rolagem está na ponta (fim ou topo). */
function naPonta(rolagem, noTopo) {
  if (noTopo) return rolagem.scrollTop < PERTO_DA_PONTA;
  return rolagem.scrollHeight - rolagem.scrollTop - rolagem.clientHeight < PERTO_DA_PONTA;
}

/** Leva a rolagem até a ponta. */
function irParaPonta(rolagem, noTopo) {
  rolagem.scrollTop = noTopo ? 0 : rolagem.scrollHeight;
}

/** Um console na página: as linhas, a fila da pausa, a contagem e o aviso de linhas novas. */
class ConsoleDeLog {
  constructor(textos, limite, ajuste, rolagem, caixa) {
    this.textos = textos;
    this.limite = limite;
    this.ajuste = ajuste;
    this.rolagem = rolagem;
    this.caixa = caixa;
    this.novas = document.getElementById(ajuste.novas);
    this.emPausa = false;
    this.fila = [];
    irParaPonta(rolagem, ajuste.noTopo);
  }

  /** Atualiza a contagem de linhas e o estado vazio. */
  contar() {
    const total = this.caixa.childElementCount;
    const { linha, linhas } = this.textos;
    escrever(document.getElementById(this.ajuste.contagem), total === 1 ? linha : linhas.replace('{n}', formatarNumero(total)));
    const vazio = document.getElementById(this.ajuste.vazio);
    if (vazio) vazio.hidden = total > 0;
  }

  /** Mostra (ou esconde) «{n} linhas novas» com o tamanho da fila. */
  mostrarFila() {
    if (!this.novas) return;
    const n = this.fila.length;
    this.novas.hidden = n === 0;
    const modelo = n === 1 ? this.novas.dataset.tNova : this.novas.dataset.tNovas;
    escrever(this.novas, String(modelo || '{n}').replace('{n}', formatarNumero(n)));
  }

  /** Põe um lote de linhas na ponta, apara o excesso e segue a ponta se a pessoa estava nela. */
  inserir(eventos) {
    const lote = eventos.slice(-this.limite);
    if (lote.length === 0) return;
    const { noTopo, descrever } = this.ajuste;
    const seguir = naPonta(this.rolagem, noTopo);
    const pedaco = document.createDocumentFragment();
    for (const evento of noTopo ? [...lote].reverse() : lote) pedaco.append(novaLinha(evento, descrever));
    if (noTopo) this.caixa.prepend(pedaco);
    else this.caixa.append(pedaco);
    aparar(this.caixa, this.limite, noTopo);
    if (seguir) irParaPonta(this.rolagem, noTopo);
    this.contar();
  }

  /** Recebe linhas novas: na tela ou, pausado, na fila (as mais antigas da fila saem no limite). */
  acrescentar(eventos) {
    if (!this.emPausa) {
      this.inserir(eventos);
      return;
    }
    this.fila.push(...eventos);
    if (this.fila.length > this.limite) this.fila.splice(0, this.fila.length - this.limite);
    this.mostrarFila();
  }

  /** Esvazia a tela e a fila (nova execução ou reset). */
  limpar() {
    this.caixa.replaceChildren();
    this.fila = [];
    this.mostrarFila();
    this.contar();
  }

  /** Para de pôr linhas na tela. */
  pausar() {
    this.emPausa = true;
  }

  /** Despeja a fila na ordem e volta para a ponta. */
  continuar() {
    this.emPausa = false;
    const fila = this.fila;
    this.fila = [];
    this.mostrarFila();
    this.inserir(fila);
    irParaPonta(this.rolagem, this.ajuste.noTopo);
  }

  /** Diz se está pausado. */
  pausado() {
    return this.emPausa;
  }
}

/** Cria o console sobre os ids da página; devolve null se a página não tem console. */
export function criarConsole(textos, limite, opcoes = {}) {
  const ajuste = { ...PADRAO, ...opcoes };
  const rolagem = document.getElementById(ajuste.rolagem);
  const caixa = document.getElementById(ajuste.caixa);
  if (!rolagem || !caixa) return null;
  return new ConsoleDeLog(textos, limite, ajuste, rolagem, caixa);
}

/** Liga o botão [data-pausa="#id"] ao console: alterna pausar/continuar, com aria-pressed e o rótulo. */
export function ligarPausa(consoleDeLog, seletor) {
  const botao = consoleDeLog ? document.querySelector(`[data-pausa="${seletor}"]`) : null;
  if (!botao) return;
  const rotulo = botao.querySelector('.pausa-rotulo');
  botao.addEventListener('click', () => {
    if (consoleDeLog.pausado()) consoleDeLog.continuar();
    else consoleDeLog.pausar();
    const pausado = consoleDeLog.pausado();
    botao.setAttribute('aria-pressed', String(pausado));
    if (rotulo) rotulo.textContent = pausado ? botao.dataset.tContinuar : botao.dataset.tPausar;
  });
}
