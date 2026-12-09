// Página Monitor P5: consulta /api/monitor a cada 1 s com a aba visível. As quatro linhas de
// status são trocadas sempre (no idioma da página, pelo i18n do retrato); os três blocos de texto,
// só quando a impressão do conteúdo muda. O job ativo vai em #pagina[data-job] (o CSS desenha).
import { carregarTextos, textoDe } from './textos.js';
import { ligarAoVivo } from './vivo.js';

const INTERVALO_MS = 1000;
const LINHAS = new Set(['action_text', 'server_text', 'activity_text', 'job_text']);

/** Texto de uma das quatro linhas no idioma da página (sem tradução, o português do retrato). */
function textoDaLinha(retrato, chave, catalogo) {
  const traduzido = catalogo ? textoDe({ monitor: retrato }, `monitor.${chave}`, catalogo) : null;
  return traduzido ?? String(retrato[chave] ?? '');
}

/** Aplica o retrato do monitor nos elementos [data-monitor]; os blocos só se o conteúdo mudou. */
export function aplicarMonitor(pagina, retrato, catalogo = null) {
  const mudou = String(retrato.fingerprint ?? '') !== pagina.dataset.fingerprint;
  pagina.dataset.job = String(retrato.active_job_id ?? '');
  document.querySelectorAll('[data-monitor]').forEach((elemento) => {
    const chave = elemento.getAttribute('data-monitor');
    if (!(chave in retrato) || (!LINHAS.has(chave) && !mudou)) return;
    const texto = LINHAS.has(chave) ? textoDaLinha(retrato, chave, catalogo) : String(retrato[chave] ?? '');
    if ('value' in elemento && elemento.tagName === 'TEXTAREA') elemento.value = texto;
    else if (elemento.textContent !== texto) elemento.textContent = texto;
  });
  if (mudou) pagina.dataset.fingerprint = String(retrato.fingerprint ?? '');
}

/** Consulta o monitor uma vez; 401 leva para a entrada e 404 (debug desligado) para de consultar. */
async function consultar(pagina, endereco, catalogo) {
  const resposta = await fetch(endereco, {
    headers: { Accept: 'application/json' },
    credentials: 'same-origin',
    cache: 'no-store',
  });
  if (resposta.status === 401) {
    let expirada = false;
    try {
      expirada = Boolean((await resposta.json()).expired);
    } catch {
      expirada = false;
    }
    window.location.assign(expirada ? '/entrar?expirou=1' : '/entrar');
    return false;
  }
  if (resposta.status === 404) return false;
  if (resposta.ok) aplicarMonitor(pagina, await resposta.json(), catalogo.atual);
  return true;
}

/** Liga o Monitor P5: eventos de estado para o menu e a consulta de 1 s enquanto a aba está visível. */
export function iniciarMonitor() {
  const pagina = document.getElementById('pagina');
  if (!pagina) return null;
  const endereco = pagina.dataset.monitorUrl || '/api/monitor';
  const catalogo = { atual: null };
  if (pagina.dataset.textosUrl) {
    carregarTextos(pagina.dataset.textosUrl).then((lido) => {
      catalogo.atual = lido;
    });
  }
  let relogio = 0;
  const agendar = () => {
    clearTimeout(relogio);
    if (!document.hidden) relogio = setTimeout(rodar, INTERVALO_MS);
  };
  const rodar = async () => {
    let seguir = true;
    try {
      seguir = await consultar(pagina, endereco, catalogo);
    } catch {
      seguir = true;
    }
    if (seguir) agendar();
  };
  document.addEventListener('visibilitychange', agendar);
  agendar();
  return ligarAoVivo({ pagina });
}
