// Página Log: com a página 1, sem filtro e no arquivo atual, o histórico fica ao vivo: cada
// LOG_LINE entra no topo (o mais novo primeiro), com o limite de 500 linhas na tela, a descrição do
// código em inglês e o mesmo Pausar/Continuar do console da Gravação.
import { criarConsole, ligarPausa } from './console.js';
import { carregarTextos, descricaoDoCodigo } from './textos.js';
import { ligarAoVivo, textosDaPagina } from './vivo.js';

const LIMITE_PADRAO = 500;

/** Liga a página Log aos eventos (o tópico log só vem quando a página está ao vivo). */
export function iniciarLog() {
  const pagina = document.getElementById('pagina');
  if (!pagina) return null;
  const aoVivo = String(pagina.dataset.topicos || '').split(',').includes('log');
  const catalogo = { atual: { lang: '', textos: {}, codigos: {} } };
  if (aoVivo && pagina.dataset.textosUrl) {
    carregarTextos(pagina.dataset.textosUrl).then((lido) => {
      catalogo.atual = lido;
    });
  }
  const opcoes = {
    rolagem: 'log-rolagem',
    caixa: 'log-rolagem',
    vazio: 'log-vazio',
    contagem: '',
    novas: 'log-novas',
    noTopo: true,
    descrever: (evento) => descricaoDoCodigo(catalogo.atual, String(evento.data?.code || '')),
  };
  const limite = Number(pagina.dataset.limiteLog) || LIMITE_PADRAO;
  const consoleDeLog = aoVivo ? criarConsole(textosDaPagina(pagina), limite, opcoes) : null;
  ligarPausa(consoleDeLog, '#log-rolagem');
  return ligarAoVivo({
    pagina,
    aoLog: (linhas) => consoleDeLog?.acrescentar(linhas),
  });
}
