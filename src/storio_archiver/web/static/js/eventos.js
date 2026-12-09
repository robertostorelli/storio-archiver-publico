// Cliente do cursor de eventos: SSE em /api/events/stream com retomada; se o SSE falhar,
// consulta /api/events a cada 1,5 s. Fecha quando a aba fica oculta por mais de 60 s e
// reabre ao voltar. Em um reset, busca /api/state e segue do cursor novo.

const CONSULTA_MS = 1500;
const OCULTA_MS = 60000;
const ESPERA_RETOMADA_MS = 4500;
const CONSULTAS_ATE_TENTAR_SSE = 20;
const LOTE_MS = 100;
// HTTP/1.1 dá 6 conexões por servidor e cada SSE prende uma: só 4 abas usam SSE (Web Locks), as outras consultam.
const VAGAS_SSE = 4;

/** Pede uma das vagas de SSE entre as abas; devolve a função que solta a vaga, ou null se não há. */
export async function pedirVagaSse(locks, total = VAGAS_SSE) {
  for (let i = 0; i < total; i += 1) {
    const soltar = await new Promise((avisar) => {
      locks.request(`storio-archiver-sse-${i}`, { ifAvailable: true }, (vaga) => {
        if (!vaga) return avisar(null);
        return new Promise((liberar) => avisar(liberar));
      }).catch(() => avisar(null));
    });
    if (soltar) return soltar;
  }
  return null;
}

/** Lê do corpo de um 401 se a sessão existia e expirou (o servidor manda "expired": true). */
async function lerExpirada(resposta) {
  try {
    return Boolean((await resposta.json()).expired);
  } catch {
    return false;
  }
}

export class ClienteEventos {
  /**
   * @param {object} opcoes
   * @param {string} [opcoes.cursor] cursor de onde começar ("<boot_id>:<seq>")
   * @param {string} [opcoes.topicos] tópicos separados por vírgula (vazio = todos)
   * @param {(eventos: object[]) => void} opcoes.aoReceber recebe os eventos em lote
   * @param {(estado: string, transporte: string, reconexoes: number) => void} [opcoes.aoMudarEstado]
   * @param {() => void} [opcoes.aoLimpar] chamado na hora de um reset, antes dos eventos reenviados
   * @param {(estado: object) => void} [opcoes.aoReiniciar] recebe o /api/state depois de um reset
   */
  constructor({ cursor = '', topicos = '', aoReceber, aoMudarEstado, aoLimpar, aoReiniciar }) {
    this.cursor = cursor;
    this.topicos = topicos;
    this.aoReceber = aoReceber;
    this.aoMudarEstado = aoMudarEstado || (() => {});
    this.aoLimpar = aoLimpar || (() => {});
    this.aoReiniciar = aoReiniciar || (() => {});
    this.reconexoes = 0;
    this.fonte = null;
    this.modo = 'parado';
    this.estado = 'parado';
    this.fila = [];
    this.relogios = { consulta: 0, oculta: 0, retomada: 0, lote: 0 };
    this.vaga = null;
    this.pedidoVaga = null;
    this.consultasBoas = 0;
    this.suspenso = false;
    this.aoMudarVisibilidade = () => this.conferirVisibilidade();
  }

  /** Abre a conexão e passa a acompanhar a visibilidade da aba. */
  iniciar() {
    document.addEventListener('visibilitychange', this.aoMudarVisibilidade);
    this.abrir();
  }

  /** Fecha tudo e deixa de acompanhar a aba. */
  parar() {
    document.removeEventListener('visibilitychange', this.aoMudarVisibilidade);
    this.fechar();
    this.avisar('parado', '');
  }

  /** Escolhe o transporte: SSE quando existe, consulta periódica no resto. */
  abrir() {
    this.suspenso = false;
    if ('EventSource' in window) this.abrirFluxo();
    else this.abrirConsulta();
  }

  /** Monta o endereço com o cursor e os tópicos. */
  endereco(base) {
    const parametros = new URLSearchParams();
    if (this.cursor) parametros.set('since', this.cursor);
    if (this.topicos) parametros.set('topics', this.topicos);
    const texto = parametros.toString();
    return texto ? `${base}?${texto}` : base;
  }

  /** Sem vaga de SSE entre as abas, consulta; com vaga (ou sem Web Locks, fora de contexto seguro), SSE. */
  pedirVaga() {
    const pedido = {};
    this.pedidoVaga = pedido;
    pedirVagaSse(navigator.locks).then((soltar) => {
      if (pedido !== this.pedidoVaga) return soltar?.();
      this.pedidoVaga = null;
      this.vaga = soltar;
      return soltar ? this.abrirFluxo() : this.abrirConsulta();
    });
  }

  /** Abre o EventSource; o navegador retoma sozinho com Last-Event-ID nas quedas curtas. */
  abrirFluxo() {
    if (navigator.locks && !this.vaga) {
      this.pedirVaga();
      return;
    }
    this.fecharFluxo(false);
    this.modo = 'sse';
    const fonte = new EventSource(this.endereco('/api/events/stream'));
    this.fonte = fonte;
    fonte.onopen = () => {
      this.cancelarRetomada();
      this.avisar('conectado', 'sse');
    };
    fonte.onmessage = (mensagem) => {
      if (mensagem.lastEventId) this.cursor = mensagem.lastEventId;
      this.enfileirar([JSON.parse(mensagem.data)]);
    };
    fonte.addEventListener('reset', (mensagem) => this.reiniciar(JSON.parse(mensagem.data).cursor));
    fonte.onerror = () => this.aoFalharFluxo(fonte);
    // fluxo pendente sem erro (conexões do navegador esgotadas) passa para a consulta periódica
    this.relogios.retomada = setTimeout(() => {
      this.relogios.retomada = 0;
      if (fonte === this.fonte && fonte.readyState !== EventSource.OPEN) this.abrirConsulta();
    }, ESPERA_RETOMADA_MS);
  }

  /** Queda do SSE: espera a retomada do navegador por alguns segundos; depois, consulta. */
  aoFalharFluxo(fonte) {
    if (fonte !== this.fonte) return;
    this.avisar('reconectando', 'sse');
    if (fonte.readyState === EventSource.CLOSED) {
      this.abrirConsulta();
      return;
    }
    if (this.relogios.retomada) return;
    this.relogios.retomada = setTimeout(() => {
      this.relogios.retomada = 0;
      if (fonte === this.fonte && fonte.readyState !== EventSource.OPEN) this.abrirConsulta();
    }, ESPERA_RETOMADA_MS);
  }

  /** Desiste de esperar a retomada do SSE. */
  cancelarRetomada() {
    clearTimeout(this.relogios.retomada);
    this.relogios.retomada = 0;
  }

  /** Fecha o EventSource atual, se houver, e solta a vaga de SSE (menos quando vai reabrir). */
  fecharFluxo(soltarVaga = true) {
    this.cancelarRetomada();
    if (this.fonte) this.fonte.close();
    this.fonte = null;
    if (!soltarVaga) return;
    this.pedidoVaga = null;
    this.vaga?.();
    this.vaga = null;
  }

  /** Passa a consultar /api/events a cada 1,5 s. */
  abrirConsulta() {
    this.fecharFluxo();
    this.modo = 'consulta';
    this.consultasBoas = 0;
    clearTimeout(this.relogios.consulta);
    this.consultar();
  }

  /** Uma consulta ao cursor; agenda a próxima enquanto o modo for consulta. */
  async consultar() {
    try {
      const resposta = await fetch(this.endereco('/api/events'), {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
        cache: 'no-store',
      });
      if (resposta.status === 401) {
        this.sessaoVencida(await lerExpirada(resposta));
        return;
      }
      if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
      const corpo = await resposta.json();
      this.cursor = corpo.cursor;
      if (corpo.reset) await this.reiniciar(corpo.cursor);
      this.enfileirar(corpo.events);
      this.consultasBoas += 1;
      this.avisar('conectado', 'consulta');
    } catch {
      this.consultasBoas = 0;
      this.avisar('reconectando', 'consulta');
    }
    this.agendarConsulta();
  }

  /** Agenda a próxima consulta ou, depois de um tempo estável, tenta o SSE de novo. */
  agendarConsulta() {
    if (this.modo !== 'consulta' || this.suspenso) return;
    if (this.consultasBoas >= CONSULTAS_ATE_TENTAR_SSE && 'EventSource' in window) {
      this.abrirFluxo();
      return;
    }
    this.relogios.consulta = setTimeout(() => this.consultar(), CONSULTA_MS);
  }

  /** Reset: o cursor não vale mais; limpa a tela na hora, busca o estado e segue do cursor novo. */
  async reiniciar(cursor) {
    if (cursor) this.cursor = cursor;
    // limpar antes de buscar o estado: os eventos reenviados chegam logo e não podem ser apagados depois
    this.fila = [];
    this.aoLimpar();
    try {
      const resposta = await fetch('/api/state', { credentials: 'same-origin', cache: 'no-store' });
      if (resposta.status === 401) {
        this.sessaoVencida(await lerExpirada(resposta));
        return;
      }
      if (resposta.ok) this.aoReiniciar(await resposta.json());
    } catch {
      this.avisar('reconectando', this.modo);
    }
  }

  /** Sessão vencida: para tudo e leva a pessoa para a entrada (com o aviso, se a sessão expirou). */
  sessaoVencida(expirada = false) {
    this.fechar();
    this.avisar('parado', '');
    window.location.assign(expirada ? '/entrar?expirou=1' : '/entrar');
  }

  /** Junta os eventos e entrega em lote (uma atualização de tela para várias linhas). */
  enfileirar(eventos) {
    if (!eventos || eventos.length === 0) return;
    this.fila.push(...eventos);
    if (this.relogios.lote) return;
    this.relogios.lote = setTimeout(() => {
      this.relogios.lote = 0;
      const lote = this.fila;
      this.fila = [];
      this.aoReceber(lote);
    }, LOTE_MS);
  }

  /** Aba oculta por mais de 60 s fecha a conexão; ao voltar, reabre do cursor. */
  conferirVisibilidade() {
    clearTimeout(this.relogios.oculta);
    if (document.hidden) {
      this.relogios.oculta = setTimeout(() => this.suspender(), OCULTA_MS);
    } else if (this.suspenso) {
      this.abrir();
    }
  }

  /** Fecha a conexão enquanto ninguém está olhando. */
  suspender() {
    this.suspenso = true;
    this.fechar();
    this.avisar('parado', '');
  }

  /** Fecha o SSE e cancela a consulta agendada. */
  fechar() {
    this.fecharFluxo();
    clearTimeout(this.relogios.consulta);
    this.modo = 'parado';
  }

  /** Conta a quem usa o cliente como está a conexão; voltar de uma queda soma uma reconexão. */
  avisar(estado, transporte) {
    if (estado === 'conectado' && this.estado === 'reconectando') this.reconexoes += 1;
    this.estado = estado;
    this.aoMudarEstado(estado, transporte, this.reconexoes);
  }
}

// ---------------------------------------------------------------- situação da conexão na tela

const SEM_RESPOSTA_MS = 30000;

/** Atualiza ponto, etiqueta e o data-conexao do <html> (a faixa de desconectado é do CSS). */
export function mostrarConexao(textos, estado) {
  document.querySelectorAll('[data-vivo]').forEach((alvo) => alvo.setAttribute('data-vivo', estado));
  document.querySelectorAll('[data-vivo-texto]').forEach((alvo) => {
    alvo.textContent = textos[estado] || textos.parado;
  });
  document.documentElement.setAttribute('data-conexao', estado);
}

/** Conta os 30 s seguidos em "reconectando" e troca para "sem-resposta". */
export function vigiarConexao(textos) {
  let relogio = 0;
  let anterior = '';
  return (estado) => {
    // a consulta avisa "reconectando" a cada 1,5 s: repetir o estado não zera a conta nem tira o sem-resposta
    if (estado === 'reconectando' && anterior === 'reconectando') return;
    anterior = estado;
    window.clearTimeout(relogio);
    mostrarConexao(textos, estado);
    if (estado !== 'reconectando') return;
    relogio = window.setTimeout(() => {
      document.documentElement.setAttribute('data-conexao', 'sem-resposta');
    }, SEM_RESPOSTA_MS);
  };
}

/** Liga os botões [data-tentar-agora]: fecha e abre de novo o cliente de eventos. */
export function ligarTentarAgora(cliente) {
  document.querySelectorAll('[data-tentar-agora]').forEach((botao) => {
    botao.addEventListener('click', () => {
      cliente.parar();
      cliente.iniciar();
    });
  });
}
