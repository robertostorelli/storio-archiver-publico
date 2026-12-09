// Região #anuncio (role="status", aria-live="polite"): avisa o leitor de tela da etapa atual e do
// percentual de dez em dez, nunca a cada evento. O vivo.js chama anunciar() depois de cada retrato.

/** Escreve a frase na região; esvazia antes para a mesma frase ser lida de novo. */
export function falar(texto) {
  const regiao = document.getElementById('anuncio');
  if (!regiao || !texto) return;
  regiao.textContent = '';
  window.requestAnimationFrame(() => { regiao.textContent = texto; });
}

/** Troca {nome} pelos valores (o modelo vem traduzido do servidor em data-t-*). */
function preencher(modelo, valores) {
  return String(modelo || '').replace(/\{(\w+)\}/g, (inteiro, nome) => (nome in valores ? String(valores[nome]) : inteiro));
}

/** Nome visível do passo atual de uma lista .passos (sem o "Falhou aqui" do leitor de tela). */
function nomeDoPasso(lista) {
  const atual = lista.querySelector('[data-passo].atual');
  if (!atual) return '';
  const nome = atual.querySelector('.passo-nome');
  return (nome || atual).textContent.replace(/\s+/g, ' ').trim();
}

/** Percentual de um <progress> (0 a 100). */
function percentual(elemento) {
  const maximo = Number(elemento.max) || 100;
  const valor = Number(elemento.value ?? elemento.getAttribute('value')) || 0;
  return Math.max(0, Math.min(100, (valor / maximo) * 100));
}

/** Frase do elemento, se mudou desde a última vez (a primeira leitura só guarda, não fala). */
export function fraseDe(elemento, modelos) {
  const tipo = elemento.getAttribute('data-anuncia');
  let chave = '';
  let frase = '';
  if (tipo === 'passo') {
    chave = nomeDoPasso(elemento);
    frase = chave ? preencher(modelos.passo, { passo: chave }) : '';
  } else if (tipo === 'percentual') {
    const pct = percentual(elemento);
    chave = String(Math.floor(pct / 10));
    const rotulo = elemento.getAttribute('data-anuncia-rotulo') || '';
    frase = preencher(modelos.percentual, { rotulo, pct: Math.floor(pct / 10) * 10 });
  }
  const anterior = elemento.dataset.anunciado;
  elemento.dataset.anunciado = chave;
  if (anterior === undefined || anterior === chave || !frase) return '';
  return frase;
}

/** Confere os elementos [data-anuncia] dentro da raiz e fala o que mudou. */
export function anunciar(raiz) {
  const regiao = document.getElementById('anuncio');
  if (!regiao || !raiz) return;
  const modelos = {
    passo: regiao.getAttribute('data-t-passo') || '{passo}',
    percentual: regiao.getAttribute('data-t-percentual') || '{rotulo}: {pct}%',
  };
  const frases = [];
  raiz.querySelectorAll('[data-anuncia]').forEach((elemento) => {
    const frase = fraseDe(elemento, modelos);
    if (frase) frases.push(frase);
  });
  if (frases.length) falar(frases.join('. '));
}
