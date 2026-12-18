// Agendador da Gravação: o Salvar pergunta antes de programar a gravação real ou de desligar com
// gravação programada esperando (diálogos #agendador-programar e #agendador-desligar), os atalhos de
// horário e a linha do tempo de 24 h (redesenhada a cada retrato e com o "agora" movido a cada minuto).
// Sem este arquivo, o servidor mostra a página de confirmação: nada depende dele para funcionar.

const MINUTO_MS = 60000;
const DIA_MINUTOS = 1440;
const ESCOLHAS = {
  programar: ['programar', 'so_salvar'],
  desligar: ['cancelar_programacao', 'gravar_agora'],
};

/** Qual pergunta o Salvar faz: "programar" (ligado sem nada rodando), "desligar" (com programação esperando) ou "". */
export function perguntaDoSalvar(ligado, marcas) {
  if (ligado) return marcas.ocupado === 'true' ? '' : 'programar';
  return marcas.esperando === 'true' ? 'desligar' : '';
}

/** Lê "21:00-06:00" em [início, fim]; texto torto devolve null. */
export function lerAtalho(texto) {
  const achado = /^(\d{2}:\d{2})-(\d{2}:\d{2})$/.exec(String(texto || ''));
  return achado ? [achado[1], achado[2]] : null;
}

/** Posição do "agora" na linha (0 a 1439), com volta depois da meia-noite. */
export function minutoSeguinte(minuto, passo = 1) {
  return (((Number(minuto) || 0) + passo) % DIA_MINUTOS + DIA_MINUTOS) % DIA_MINUTOS;
}

/** Move a linha do "agora" (atributos x1 e x2; o CSP não deixa usar style). */
export function moverAgora(svg, minuto) {
  const linha = svg?.querySelector('[data-agora]');
  if (!linha) return;
  linha.setAttribute('x1', String(minuto));
  linha.setAttribute('x2', String(minuto));
  linha.setAttribute('data-agora', String(minuto));
}

/** Redesenha os trechos da janela a partir de schedule.segments ([[início, largura], ...]). */
export function desenharJanela(svg, trechos) {
  if (!svg || !Array.isArray(trechos)) return;
  svg.querySelectorAll('[data-trecho]').forEach((velho) => velho.remove());
  const antes = svg.querySelector('.linha-tempo-marca');
  for (const [x, largura] of trechos) {
    const retangulo = document.createElementNS(svg.namespaceURI, 'rect');
    const valores = { class: 'linha-tempo-janela', x, y: 0, width: largura, height: 24, 'data-trecho': '' };
    Object.entries(valores).forEach(([nome, valor]) => retangulo.setAttribute(nome, String(valor)));
    svg.insertBefore(retangulo, antes);
  }
}

/** Aplica a parte "schedule" de um retrato na linha do tempo. */
export function aplicarAgenda(agenda) {
  const svg = document.querySelector('[data-linha-tempo]');
  if (!svg || !agenda) return;
  desenharJanela(svg, agenda.segments);
  if (agenda.now_minute !== undefined) moverAgora(svg, agenda.now_minute);
}

/** Abre o diálogo da pergunta; a escolha vai no campo "acao" e o formulário segue já confirmado. */
function perguntar(formulario, pergunta) {
  const dialogo = document.getElementById(`agendador-${pergunta}`);
  if (!dialogo || typeof dialogo.showModal !== 'function') return false;
  const inicio = formulario.querySelector('#inicio')?.value || '';
  const fim = formulario.querySelector('#fim')?.value || '';
  dialogo.querySelectorAll('[data-dialogo-inicio]').forEach((campo) => { campo.textContent = inicio; });
  dialogo.querySelectorAll('[data-dialogo-fim]').forEach((campo) => { campo.textContent = fim; });
  dialogo.returnValue = 'voltar';
  dialogo.addEventListener('close', () => {
    if (!ESCOLHAS[pergunta].includes(dialogo.returnValue)) return;
    formulario.querySelector('[data-agendador-acao]').value = dialogo.returnValue;
    formulario.querySelectorAll('[data-confirmado]').forEach((campo) => { campo.disabled = false; });
    formulario.dataset.agendadorOk = '1';
    formulario.requestSubmit();
  }, { once: true });
  dialogo.showModal();
  return true;
}

/** Envio do formulário do agendador: só o Salvar pergunta (os botões de início usam o mesmo formulário). */
export function aoEnviarAgendador(evento) {
  const formulario = evento.target;
  if (!(formulario instanceof HTMLFormElement) || !formulario.hasAttribute('data-agendador')) return;
  if (formulario.dataset.agendadorOk === '1') {
    delete formulario.dataset.agendadorOk;
    return;
  }
  if (!evento.submitter?.hasAttribute('data-agendador-salvar') || !formulario.checkValidity()) return;
  const caixa = formulario.querySelector('[data-agendador-caixa]');
  const secao = formulario.closest('[data-marca]');
  const pergunta = perguntaDoSalvar(Boolean(caixa?.checked), secao?.dataset || {});
  if (pergunta && perguntar(formulario, pergunta)) evento.preventDefault();
}

/** Atalhos "Noite" e "Madrugada": preenchem De e Até (não salvam: o Salvar é que grava). */
function ligarAtalhos(raiz) {
  raiz.querySelectorAll('[data-preenche-horario]').forEach((botao) => {
    botao.addEventListener('click', () => {
      const valores = lerAtalho(botao.getAttribute('data-preenche-horario'));
      const formulario = botao.closest('form');
      if (!valores || !formulario) return;
      ['#inicio', '#fim'].forEach((seletor, indice) => {
        const campo = formulario.querySelector(seletor);
        if (!campo) return;
        campo.value = valores[indice];
        campo.dataset.alterado = '1';
        campo.removeAttribute('aria-invalid');
        const dica = document.getElementById(`${campo.id}-erro`);
        if (dica) dica.hidden = true;
      });
    });
  });
}

/** Volta o formulário ao estado inicial quando a página sai do histórico. */
function esquecerEscolha(raiz) {
  raiz.querySelectorAll('[data-agendador-acao]').forEach((campo) => { campo.value = 'salvar'; });
  raiz.querySelectorAll('form[data-agendador]').forEach((formulario) => { delete formulario.dataset.agendadorOk; });
}

/** A cada minuto: lê o estado do servidor (frase e "agora"); sem resposta, só anda o "agora" um minuto. */
async function aCadaMinuto(cliente) {
  const svg = document.querySelector('[data-linha-tempo]');
  try {
    const resposta = await fetch('/api/state', { credentials: 'same-origin', cache: 'no-store' });
    const estado = resposta.ok ? await resposta.json() : null;
    if (estado?.app?.schedule) {
      cliente?.aplicarApp?.({ schedule: estado.app.schedule });
      aplicarAgenda(estado.app.schedule);
      return;
    }
  } catch {
    // sem rede: segue com a hora deste navegador
  }
  const atual = svg?.querySelector('[data-agora]')?.getAttribute('data-agora');
  if (svg && atual !== undefined) moverAgora(svg, minutoSeguinte(atual));
}

/** Liga o agendador da página Gravação (cliente: o do ao vivo, para aplicar o retrato do minuto). */
export function iniciarAgendador(raiz, cliente) {
  if (!raiz.querySelector('[data-linha-tempo]') && !raiz.querySelector('form[data-agendador]')) return;
  document.addEventListener('submit', aoEnviarAgendador);
  ligarAtalhos(raiz);
  window.addEventListener('pageshow', () => esquecerEscolha(raiz));
  if (raiz.querySelector('[data-linha-tempo]')) setInterval(() => aCadaMinuto(cliente), MINUTO_MS);
}
