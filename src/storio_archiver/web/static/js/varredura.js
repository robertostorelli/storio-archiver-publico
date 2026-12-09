// Página Varredura: retrato ao vivo (a tabela recarrega quando scan.rev muda) e o duplo clique
// na linha, que aciona o botão de seleção dela (gui.py:462).
import { devolverPreservados, ligarAoVivo } from './vivo.js';

/** Duplo clique em uma linha da tabela aciona o botão de seleção da própria linha. */
function ligarDuploClique(tabela) {
  tabela.addEventListener('dblclick', (evento) => {
    const alvo = evento.target instanceof Element ? evento.target : null;
    const linha = alvo?.closest('tr');
    if (!linha || alvo.closest('button')) return;
    const botao = linha.querySelector('button[form="form-selecao"]');
    if (botao && !botao.disabled) botao.click();
  });
}

/** Liga a Varredura aos eventos e devolve o texto que a pessoa digitava antes de uma recarga. */
export function iniciarVarredura() {
  const pagina = document.getElementById('pagina');
  if (!pagina) return null;
  devolverPreservados();
  const tabela = document.getElementById('tabela-varredura');
  if (tabela) ligarDuploClique(tabela);
  return ligarAoVivo({ pagina });
}
