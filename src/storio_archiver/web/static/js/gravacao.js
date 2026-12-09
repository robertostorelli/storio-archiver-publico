// Página Gravação: retrato ao vivo (tópico state) e o console de log da execução (tópico log), com
// o botão Pausar/Continuar do console.
import { criarConsole, ligarPausa } from './console.js';
import { ligarAoVivo, textosDaPagina } from './vivo.js';

const LIMITE_PADRAO = 2000;

/** Liga a Gravação aos eventos: cada FLOW redesenha o estado e cada LOG_LINE entra no console. */
export function iniciarGravacao() {
  const pagina = document.getElementById('pagina');
  if (!pagina) return null;
  const consoleDeLog = criarConsole(textosDaPagina(pagina), Number(pagina.dataset.limiteConsole) || LIMITE_PADRAO);
  ligarPausa(consoleDeLog, '#console-rolagem');
  const execucao = document.querySelector('[data-run-no]')?.getAttribute('data-run-no') ?? '';
  return ligarAoVivo({
    pagina,
    runNo: execucao,
    aoLog: (linhas) => consoleDeLog?.acrescentar(linhas),
    aoLimpar: () => consoleDeLog?.limpar(),
  });
}
