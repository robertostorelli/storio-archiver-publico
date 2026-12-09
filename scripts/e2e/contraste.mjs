// Verificador de contraste próprio (o recuo quando o axe-core não está instalado em scripts/e2e).
// verificarContraste() roda DENTRO da página (page.evaluate): para cada nó de texto visível, compõe a
// cor do texto e a do fundo subindo pelos ancestrais (com alfa) e cobra 4,5:1, ou 3:1 para letra de
// 24 px ou mais (18,66 px em negrito). Ignora texto de controle desligado (WCAG 1.4.3) e .sr-only.
// Não enxerga imagem de fundo nem gradiente: onde houver, usa a cor de fundo declarada por baixo.

/** Roda na página: devolve [{texto, razao, minimo, cor, fundo}] para cada texto abaixo do mínimo. */
export function verificarContraste() {
  const lerCor = (valor) => {
    const numeros = String(valor).match(/[\d.]+/g);
    if (!numeros || numeros.length < 3) return [0, 0, 0, 0];
    const alfa = numeros.length > 3 ? Number(numeros[3]) : 1;
    return [Number(numeros[0]), Number(numeros[1]), Number(numeros[2]), /transparent/.test(valor) ? 0 : alfa];
  };
  const compor = (frente, fundo) => {
    const a = frente[3];
    return [0, 1, 2].map((i) => frente[i] * a + fundo[i] * (1 - a)).concat(1);
  };
  const luz = (c) => {
    const canal = (v) => {
      const x = v / 255;
      return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * canal(c[0]) + 0.7152 * canal(c[1]) + 0.0722 * canal(c[2]);
  };
  const fundoDe = (elemento) => {
    const camadas = [];
    for (let atual = elemento; atual; atual = atual.parentElement) {
      const estilo = getComputedStyle(atual);
      const cor = lerCor(estilo.backgroundColor);
      if (cor[3] > 0) camadas.push(cor);
      if (cor[3] >= 1) break;
    }
    let fundo = lerCor(getComputedStyle(document.documentElement).backgroundColor);
    if (fundo[3] < 1) fundo = [255, 255, 255, 1];
    for (const camada of camadas.reverse()) fundo = compor(camada, fundo);
    return fundo;
  };
  const opacidade = (elemento) => {
    let total = 1;
    for (let atual = elemento; atual; atual = atual.parentElement) total *= Number(getComputedStyle(atual).opacity);
    return total;
  };
  const falhas = [];
  const caminhante = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let no = caminhante.nextNode(); no; no = caminhante.nextNode()) {
    const elemento = no.parentElement;
    if (!elemento || !no.textContent.trim() || elemento.closest('.sr-only, [aria-hidden="true"]')) continue;
    if (!elemento.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
    if (elemento.closest(':disabled, [aria-disabled="true"]')) continue;
    const estilo = getComputedStyle(elemento);
    const fundo = fundoDe(elemento);
    const letra = lerCor(estilo.color);
    letra[3] *= opacidade(elemento);
    const cor = compor(letra, fundo);
    const [claro, escuro] = [luz(cor), luz(fundo)].sort((a, b) => b - a);
    const razao = (claro + 0.05) / (escuro + 0.05);
    const tamanho = parseFloat(estilo.fontSize);
    const grande = tamanho >= 24 || (tamanho >= 18.66 && Number(estilo.fontWeight) >= 700);
    const minimo = grande ? 3 : 4.5;
    if (razao + 0.005 < minimo) {
      falhas.push({ texto: no.textContent.trim().slice(0, 50), razao: Number(razao.toFixed(2)), minimo,
        cor: estilo.color, fundo: `rgb(${fundo.slice(0, 3).map(Math.round).join(', ')})` });
    }
  }
  return falhas;
}
