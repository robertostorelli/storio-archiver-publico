// Área de transferência: Colar e Limpar da Varredura, Copiar como tabela e Copiar comandos Tcl.
// Sem área de transferência (rede em HTTP), cai para o caminho sem JavaScript.

/** Copia o texto; devolve true se a área de transferência aceitou. */
export async function copiarTexto(texto) {
  try {
    if (!navigator.clipboard || !window.isSecureContext) return false;
    await navigator.clipboard.writeText(String(texto ?? ''));
    return true;
  } catch {
    return false;
  }
}

/** Cola no fim do campo o texto da área de transferência, seguido de uma quebra de linha (gui.py:497-498). */
export async function colarEm(campo) {
  try {
    if (!navigator.clipboard || !window.isSecureContext) return;
    const texto = await navigator.clipboard.readText();
    campo.value = `${campo.value}${texto}\n`;
    campo.dispatchEvent(new Event('input', { bubbles: true }));
    campo.focus();
  } catch {
    // a leitura falhou (permissão negada ou sem área de transferência): não faz nada, como o legado
  }
}

/** Mostra a mensagem de "copiado" na região de status indicada. */
function avisarCopia(regiao) {
  if (regiao) regiao.textContent = regiao.dataset.tCopiado || '';
}

/** Copia o texto de uma URL; sem área de transferência, segue o link (a página de copiar). */
async function copiarDaUrl(evento, link) {
  evento.preventDefault();
  try {
    const resposta = await fetch(link.getAttribute('data-copiar-de'), { credentials: 'same-origin' });
    if (resposta.ok && (await copiarTexto(await resposta.text()))) {
      avisarCopia(document.getElementById(link.getAttribute('data-copiar-aviso') || 'copia-estado'));
      return;
    }
  } catch {
    // sem rede ou sem permissão: cai para a página de copiar
  }
  window.location.assign(link.href);
}

/** Copia o texto de um elemento; sem área de transferência, mostra e seleciona o campo. */
async function copiarDoElemento(botao) {
  const origem = document.querySelector(botao.getAttribute('data-copiar-texto'));
  if (!origem) return;
  const texto = 'value' in origem ? origem.value : origem.textContent;
  if (await copiarTexto(texto)) {
    avisarCopia(document.querySelector(botao.getAttribute('data-copiar-aviso')));
    return;
  }
  origem.hidden = false;
  origem.focus();
  if (typeof origem.select === 'function') origem.select();
}

/** Liga os botões de colar, limpar e copiar da página. */
export function iniciarCopiaECola(raiz) {
  raiz.querySelectorAll('[data-colar]').forEach((botao) => {
    botao.addEventListener('click', () => {
      const campo = document.querySelector(botao.getAttribute('data-colar'));
      if (campo) colarEm(campo);
    });
  });
  raiz.querySelectorAll('[data-limpar]').forEach((botao) => {
    botao.addEventListener('click', () => {
      const campo = document.querySelector(botao.getAttribute('data-limpar'));
      if (campo) campo.value = '';
    });
  });
  raiz.querySelectorAll('[data-copiar-de]').forEach((link) => {
    link.addEventListener('click', (evento) => copiarDaUrl(evento, link));
  });
  raiz.querySelectorAll('[data-copiar-texto]').forEach((botao) => {
    botao.addEventListener('click', () => copiarDoElemento(botao));
  });
}
