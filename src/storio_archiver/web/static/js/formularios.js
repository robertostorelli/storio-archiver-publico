// Formulários: confirmação no diálogo do Storio (data-confirma), envio ao mudar uma caixa
// (data-envia-ao-mudar) e a máscara rica HH:MM dos campos do agendador (data-horario): 21h30,
// "9" vira "09:", completa ao sair, setas mexem na hora ou no minuto e horário inválido mostra o erro.

/** Quem pediu a confirmação: o botão que enviou ou o próprio formulário (o botão ganha). */
function origemDaConfirmacao(formulario, botao) {
  if (botao && botao.hasAttribute('data-confirma')) return botao;
  return formulario.hasAttribute('data-confirma') ? formulario : null;
}

/** Abre o <dialog id="confirmar">; ao confirmar, habilita os campos [data-confirmado] e envia. */
export function confirmarEnvio(evento) {
  const formulario = evento.target;
  if (!(formulario instanceof HTMLFormElement)) return;
  const botao = evento.submitter || null;
  const origem = origemDaConfirmacao(formulario, botao);
  const dialogo = document.getElementById('confirmar');
  if (!origem || !dialogo || typeof dialogo.showModal !== 'function') return;
  if (formulario.dataset.confirmadoJs === '1') {
    delete formulario.dataset.confirmadoJs;
    return;
  }
  evento.preventDefault();
  dialogo.querySelector('[data-confirma-texto]').textContent = origem.dataset.confirma;
  dialogo.querySelector('[data-confirma-titulo]').textContent = origem.dataset.confirmaTitulo || '';
  dialogo.querySelector('[data-confirma-ok]').textContent = origem.dataset.confirmaOk || '';
  dialogo.returnValue = 'cancelar';
  dialogo.addEventListener(
    'close',
    () => {
      if (dialogo.returnValue !== 'ok') return;
      formulario.querySelectorAll('[data-confirmado]').forEach((campo) => {
        campo.disabled = false;
      });
      formulario.dataset.confirmadoJs = '1';
      formulario.requestSubmit(botao || undefined);
    },
    { once: true },
  );
  dialogo.showModal();
}

/** Desfaz uma confirmação que sobrou (a página voltou do histórico com os campos habilitados). */
export function esquecerConfirmacoes(raiz) {
  raiz.querySelectorAll('[data-confirmado]').forEach((campo) => {
    campo.disabled = true;
  });
  raiz.querySelectorAll('form[data-confirmado-js]').forEach((formulario) => {
    delete formulario.dataset.confirmadoJs;
  });
}

/** Ao mudar a caixa, envia o formulário pelo botão indicado no atributo. */
export function enviarAoMudar(raiz) {
  raiz.querySelectorAll('[data-envia-ao-mudar]').forEach((campo) => {
    campo.addEventListener('change', () => {
      const botao = document.querySelector(campo.getAttribute('data-envia-ao-mudar'));
      if (campo.form) campo.form.requestSubmit(botao || undefined);
    });
  });
}

const HORARIO_VALIDO = /^([01]\d|2[0-3]):[0-5]\d$/;

/** Separa o que foi digitado em hora e minuto (h, H, ponto e vírgula valem como dois-pontos). */
function partesDoHorario(texto) {
  const limpo = String(texto || '').replace(/[hH.,]/g, ':').replace(/[^\d:]/g, '');
  const corte = limpo.indexOf(':');
  if (corte < 0) {
    const primeiro = limpo.charAt(0);
    const largo = primeiro !== '' && Number(primeiro) >= 3;
    const hora = largo ? `0${primeiro}` : limpo.slice(0, 2);
    return { hora, minuto: limpo.slice(largo ? 1 : 2), doisPontos: false };
  }
  let hora = limpo.slice(0, corte);
  let minuto = limpo.slice(corte + 1).replace(/:/g, '');
  if (hora.length > 2) {
    minuto = hora.slice(2) + minuto;
    hora = hora.slice(0, 2);
  }
  if (hora.length === 1) hora = `0${hora}`;
  return { hora, minuto, doisPontos: true };
}

/** Máscara do horário: "21h30" vira "21:30", "9" vira "09:" e o ":" entra depois da hora (menos apagando). */
export function formatarHorario(texto, apagando = false) {
  const { hora, minuto, doisPontos } = partesDoHorario(texto);
  if (hora === '') return '';
  if (hora.length < 2) return hora;
  if (apagando && !doisPontos && minuto === '') return hora;
  return `${hora}:${minuto.slice(0, 2)}`;
}

/** Completa ao sair do campo: H vira 0H:00, HH vira HH:00 e HH:M vira HH:M0. */
export function completarHorario(texto) {
  const valor = formatarHorario(texto);
  if (valor === '') return '';
  const [hora, minuto = ''] = valor.split(':');
  return `${hora.padStart(2, '0')}:${minuto.padEnd(2, '0')}`;
}

/** Soma `passo` à hora (0 a 23) ou ao minuto (0 a 59), com volta. */
export function somarHorario(texto, parte, passo) {
  const [hora, minuto] = (HORARIO_VALIDO.test(texto) ? texto : '00:00').split(':').map(Number);
  const nova = parte === 'hora' ? (hora + passo + 24) % 24 : hora;
  const novoMinuto = parte === 'hora' ? minuto : (((minuto + passo) % 60) + 60) % 60;
  return `${String(nova).padStart(2, '0')}:${String(novoMinuto).padStart(2, '0')}`;
}

/** Marca o campo como válido ou não e mostra a dica de erro ligada por aria-describedby. */
function marcarHorario(campo, valido) {
  if (valido) campo.removeAttribute('aria-invalid');
  else campo.setAttribute('aria-invalid', 'true');
  const dica = document.getElementById(`${campo.id}-erro`);
  if (dica) dica.hidden = valido;
}

/** Confere o campo: vazio ou HH:MM válido passa; o resto marca aria-invalid e mostra a dica. */
function conferirHorario(campo) {
  const valido = campo.value === '' || HORARIO_VALIDO.test(campo.value);
  marcarHorario(campo, valido);
  return valido;
}

/** Enter: envia pelo primeiro botão visível do próprio formulário ("Salvar"), se o horário é válido. */
function enviarHorario(campo) {
  if (!campo.form || !conferirHorario(campo) || campo.value === '') return;
  campo.form.requestSubmit(campo.form.querySelector('button[type="submit"]:not([hidden])') || undefined);
}

/** Setas: soma ou subtrai 1 na parte do cursor (com Shift, 10 minutos); nunca envia sozinho. */
function moverHorario(campo, evento) {
  evento.preventDefault();
  const parte = evento.shiftKey || (campo.selectionStart ?? 0) > 2 ? 'minuto' : 'hora';
  const passo = (evento.key === 'ArrowUp' ? 1 : -1) * (evento.shiftKey ? 10 : 1);
  const cursor = campo.selectionStart ?? 0;
  campo.value = somarHorario(completarHorario(campo.value), parte, passo);
  campo.setSelectionRange(cursor, cursor);
  campo.dataset.alterado = '1';
  marcarHorario(campo, true);
}

/** Teclas do campo: Enter envia, setas mexem no horário. */
function teclaDoHorario(campo, evento) {
  if (evento.key === 'Enter') {
    evento.preventDefault();
    campo.value = completarHorario(campo.value);
    enviarHorario(campo);
  } else if (evento.key === 'ArrowUp' || evento.key === 'ArrowDown') {
    moverHorario(campo, evento);
  }
}

/** Digitando ou colando: aplica a máscara e marca o erro quando os 5 caracteres não formam um horário. */
function digitarHorario(campo, evento) {
  const apagando = String(evento.inputType || '').startsWith('delete');
  const formatado = formatarHorario(campo.value, apagando);
  if (formatado !== campo.value) campo.value = formatado;
  campo.dataset.alterado = '1';
  const completo = formatado.length === 5;
  marcarHorario(campo, !completo || HORARIO_VALIDO.test(formatado));
}

/**
 * Liga a máscara a um campo de horário: completa e confere ao sair; só o Enter envia (pelo "Salvar").
 * Nada é enviado sozinho: o formulário do agendador grava caixa e horário juntos no botão Salvar.
 */
export function mascararHorario(campo) {
  campo.dataset.original = campo.value;
  campo.addEventListener('focus', () => {
    if (campo.dataset.alterado !== '1') campo.dataset.original = campo.value;
  });
  campo.addEventListener('input', (evento) => digitarHorario(campo, evento));
  campo.addEventListener('blur', () => {
    campo.value = completarHorario(campo.value);
    conferirHorario(campo);
  });
  campo.addEventListener('keydown', (evento) => teclaDoHorario(campo, evento));
}

/** Liga tudo o que os formulários da página precisam. */
export function iniciarFormularios(raiz) {
  document.addEventListener('submit', confirmarEnvio);
  enviarAoMudar(raiz);
  raiz.querySelectorAll('[data-horario]').forEach(mascararHorario);
  window.addEventListener('pageshow', () => esquecerConfirmacoes(raiz));
}
