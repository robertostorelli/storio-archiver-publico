"""Regras do CSS do M3 (itens 2.3 e 9.1): cor só em tokens, letra por token, sem px nem !important."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

from ._comum import PACKAGE, local, relatorio, tree
from .test_css_camadas import APP_CSS, CSS_DIR, fim_do_bloco, imports_do_app_css, ler_css, linha

WEB = PACKAGE / "web"
TOKENS = CSS_DIR / "tokens.css"
Declaracao = tuple[Path, int, tuple[str, ...], str, str]  # arquivo, linha, preludios, propriedade, valor

HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
FUNCAO_DE_COR = re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", re.I)
NOMES_DE_COR = (
    "black white red green blue yellow orange purple gray grey silver maroon navy teal olive lime aqua "
    "fuchsia pink brown cyan magenta gold indigo violet crimson coral salmon tomato khaki beige ivory "
    "lavender plum orchid tan chocolate wheat turquoise azure snow linen"
).split()
NOME_DE_COR = re.compile(r"(?<![\w-])(?:" + "|".join(NOMES_DE_COR) + r")(?![\w-])", re.I)
CORES_DO_SISTEMA = re.compile(
    r"(?<![\w-])(?:Canvas|CanvasText|LinkText|VisitedText|ActiveText|ButtonFace|ButtonText|ButtonBorder|Field|"
    r"FieldText|Highlight|HighlightText|SelectedItem|SelectedItemText|Mark|MarkText|GrayText|AccentColor|"
    r"AccentColorText)(?![\w-])"
)
NOME_DE_VARIAVEL = re.compile(r"--[\w-]+")
PX = re.compile(r"(?<![\w.-])\d*\.?\d+px\b", re.I)
FISICAS = re.compile(
    r"^(?:width|height|min-width|max-width|min-height|max-height|top|left|right|bottom|"
    r"(?:margin|padding|border)-(?:left|right|top|bottom)(?:-\w+)?|"
    r"border-(?:top|bottom)-(?:left|right)-radius)$"
)
VALORES_FISICOS = {"text-align": ("left", "right"), "float": ("left", "right"), "clear": ("left", "right")}
RAIZ_DA_LETRA = "calc(100% * var(--ui-scale) * var(--degrau))"
ALVOS = (
    ".botao",
    ".marcar",
    ".entrada-texto",
    ".selecao",
    ".area-texto",
    ".menu-item",
    ".idioma-opcao",
    ".lateral-fechar",
    ".topo-botao",
    ".tabela-ordenar",
    ".tabela .marca-linha",
    ".linha-detalhe > summary",
)
QUEBRAM = (".botao", ".etiqueta", ".menu-nome", ".numero-rotulo", ".marcar")
CLASSE = re.compile(r"\.(-?[a-zA-Z_][\w-]*)")
CAMADAS_DO_CONTRATO = (
    ("reset.css", "reset"),
    ("tokens.css", "tokens"),
    ("base.css", "base"),
    ("acessibilidade.css", "base"),
    ("layout.css", "layout"),
    ("layout-gaveta.css", "layout"),
    ("bento.css", "layout"),
    ("bento-gravacao.css", "layout"),
    ("bento-varredura.css", "layout"),
    ("bento-paginas.css", "layout"),
    ("bento-ultrawide.css", "layout"),
    ("components/botoes.css", "components"),
    ("components/campos.css", "components"),
    ("components/painel.css", "components"),
    ("components/numero.css", "components"),
    ("components/etiqueta.css", "components"),
    ("components/aviso.css", "components"),
    ("components/dialogo.css", "components"),
    ("components/barra-uso.css", "components"),
    ("components/vazio.css", "components"),
    ("components/entrada.css", "components"),
    ("components/menu.css", "components"),
    ("components/menu-trilho.css", "components"),
    ("components/anel.css", "components"),
    ("components/console.css", "components"),
    ("components/tabela.css", "components"),
    ("components/tabela-prioridade.css", "components"),
    ("components/resultado.css", "components"),
    ("components/estados.css", "components"),
    ("components/paginas.css", "components"),
    ("components/manual.css", "components"),
    ("components/agendador.css", "components"),
    ("utilities.css", "utilities"),
)


def folhas() -> list[Path]:
    """Lista as folhas importadas pelo app.css (sem o próprio app.css)."""
    return sorted(p for p in CSS_DIR.rglob("*.css") if p != APP_CSS)


def _guardar(
    path: Path, css: str, trecho: tuple[int, int], contexto: tuple[str, ...], saida: list[Declaracao]
) -> None:
    """Guarda uma declaração "propriedade: valor" do trecho, se for uma."""
    texto = css[trecho[0] : trecho[1]]
    if ":" not in texto or texto.strip().startswith("@"):
        return
    propriedade, _, valor = texto.partition(":")
    inicio = trecho[0] + len(texto) - len(texto.lstrip())
    saida.append((path, linha(css, inicio), contexto, propriedade.strip().lower(), valor.strip()))


def _percorrer(
    path: Path, css: str, faixa: tuple[int, int], contexto: tuple[str, ...], saida: list[Declaracao]
) -> None:
    """Percorre um nível do CSS guardando as declarações com os prelúdios que as envolvem."""
    inicio, fim = faixa
    pos = comeco = inicio
    while pos < fim:
        letra = css[pos]
        if letra == "{":
            fecha = fim_do_bloco(css, pos, fim)
            preludio = " ".join(css[comeco:pos].split())
            _percorrer(path, css, (pos + 1, fecha), (*contexto, preludio), saida)
            pos = comeco = fecha + 1
            continue
        if letra == ";":
            _guardar(path, css, (comeco, pos), contexto, saida)
            comeco = pos + 1
        pos += 1
    _guardar(path, css, (comeco, fim), contexto, saida)


def declaracoes(path: Path) -> list[Declaracao]:
    """Devolve todas as declarações da folha, cada uma com os prelúdios (@media, seletor) que a envolvem."""
    css = ler_css(path)
    saida: list[Declaracao] = []
    _percorrer(path, css, (0, len(css)), (), saida)
    return saida


def todas() -> list[Declaracao]:
    """Declarações de todas as folhas."""
    return [item for path in folhas() for item in declaracoes(path)]


def seletores(contexto: tuple[str, ...]) -> list[str]:
    """Seletores da regra (o último prelúdio que não é @), separados pela vírgula."""
    regras = [p for p in contexto if not p.startswith("@")]
    return [" ".join(s.split()) for s in regras[-1].split(",")] if regras else []


def onde(item: Declaracao) -> str:
    """Devolve "arquivo:linha propriedade: valor" para o relatório."""
    path, numero, _contexto, propriedade, valor = item
    return f"{local(path, numero)} {propriedade}: {valor}"


def test_cor_so_em_tokens() -> None:
    """Nenhuma cor escrita fora de tokens.css; cor do sistema só dentro de forced-colors."""
    itens = []
    for item in todas():
        path, _numero, contexto, _propriedade, valor = item
        sem_variavel = NOME_DE_VARIAVEL.sub("", valor)
        forcado = any("forced-colors" in p for p in contexto)
        if path != TOKENS and (
            HEX.search(valor) or FUNCAO_DE_COR.search(valor) or NOME_DE_COR.search(sem_variavel)
        ):
            itens.append(onde(item))
        if CORES_DO_SISTEMA.search(sem_variavel) and not forcado:
            itens.append(onde(item))
    assert not itens, relatorio(
        "Cor fora de tokens.css", itens, "crie ou use um token de cor em tokens.css (área A)."
    )


def tamanho_em_rem(valor: str, tokens: dict[str, str]) -> float | None:
    """Converte o valor de um token de letra em rem (var() resolvida; clamp() vale pelo mínimo)."""
    valor = valor.strip()
    if valor.startswith("var("):
        return tamanho_em_rem(tokens.get(valor[4:-1].strip(), ""), tokens)
    if valor.startswith("clamp("):
        return tamanho_em_rem(valor[6:].split(",")[0], tokens)
    achado = re.fullmatch(r"(\d*\.?\d+)rem", valor)
    return float(achado.group(1)) if achado else None


def tokens_definidos() -> dict[str, str]:
    """Os tokens declarados em :root de tokens.css (a primeira definição de cada um)."""
    tokens: dict[str, str] = {}
    for _path, _n, contexto, propriedade, valor in declaracoes(TOKENS):
        if propriedade.startswith("--") and contexto and contexto[-1] == ":root":
            tokens.setdefault(propriedade, valor)
    return tokens


def test_letra_so_por_token_e_minimo_de_14px() -> None:
    """font-size só por var(--fs-*) (a raiz é a exceção) e todo --fs-* vale ao menos .875rem."""
    itens = []
    for item in todas():
        path, _n, _contexto, propriedade, valor = item
        if propriedade == "font" and valor != "inherit":
            itens.append(onde(item))
        if propriedade != "font-size":
            continue
        raiz = path.name == "base.css" and valor == RAIZ_DA_LETRA
        if not raiz and not re.fullmatch(r"var\(--fs-[\w-]+\)", valor):
            itens.append(onde(item))
    tokens = tokens_definidos()
    for nome, valor in tokens.items():
        if nome.startswith("--fs-"):
            rem = tamanho_em_rem(valor, tokens)
            if rem is None or rem < 0.875:
                itens.append(f"{local(TOKENS)} {nome}: {valor} (mínimo .875rem)")
    assert not itens, relatorio("Letra fora da regra", itens, "use var(--fs-*) e tokens de ao menos .875rem.")


def test_sem_important() -> None:
    """!important só no bloco de movimento reduzido de base.css e no [hidden] de reset.css."""
    itens = []
    for item in todas():
        path, _n, contexto, _propriedade, valor = item
        if "!important" not in valor.replace(" ", ""):
            continue
        movimento = path.name == "base.css" and any("prefers-reduced-motion" in p for p in contexto)
        escondido = path.name == "reset.css" and seletores(contexto) == ["[hidden]"]
        if not (movimento or escondido):
            itens.append(onde(item))
    assert not itens, relatorio("!important fora do lugar", itens, "resolva pela ordem das camadas.")


def test_sem_px() -> None:
    """Nenhuma medida em px (nem em @media): tudo em rem, em, %, fr, ch, cqi, vh/dvh."""
    itens = []
    for path in folhas():
        css = ler_css(path)
        itens += [f"{local(path, linha(css, m.start()))} {m.group(0)}" for m in PX.finditer(css)]
    assert not itens, relatorio("Medida em px", itens, "troque por rem (raiz em %) ou em.")


def test_propriedades_logicas() -> None:
    """Sem largura, altura, margem, recuo, borda ou posição físicas: só as lógicas."""
    itens = []
    for item in todas():
        _path, _n, _contexto, propriedade, valor = item
        fisico = valor.split()[0].lower() if valor else ""
        if FISICAS.match(propriedade) or fisico in VALORES_FISICOS.get(propriedade, ()):
            itens.append(onde(item))
    correcao = (
        "use inline-size, block-size, margin-inline, padding-block, inset-inline-start, text-align: start…"
    )
    assert not itens, relatorio("Propriedade física", itens, correcao)


def test_alvo_minimo() -> None:
    """Cada seletor da lista de alvos (item 6.2) tem min-block-size: var(--touch); .pequeno não encolhe."""
    com_alvo = {
        s
        for _p, _n, contexto, prop, valor in todas()
        if prop == "min-block-size" and valor == "var(--touch)"
        for s in seletores(contexto)
    }
    itens = [alvo for alvo in ALVOS if alvo not in com_alvo]
    for item in todas():
        _p, _n, contexto, propriedade, valor = item
        encolhe = (
            propriedade in ("min-block-size", "block-size", "max-block-size") and valor != "var(--touch)"
        )
        if encolhe and any(".botao.pequeno" in s or s.endswith(".pequeno") for s in seletores(contexto)):
            itens.append(onde(item))
    assert not itens, relatorio("Alvo menor que 42 px", itens, "acrescente min-block-size: var(--touch).")


def sujeito(seletor: str) -> str:
    """O último composto do seletor (o elemento que a regra pinta)."""
    return re.split(r"\s+|>|\+|~", seletor.strip())[-1]


def test_botoes_quebram_linha() -> None:
    """white-space: nowrap nunca em botão, etiqueta, nome do menu, rótulo de número ou caixa de marcar."""
    itens = []
    por_regra: dict[tuple[Path, tuple[str, ...]], list[Declaracao]] = {}
    for item in todas():
        por_regra.setdefault((item[0], item[2]), []).append(item)
    for (_path, contexto), itens_da_regra in por_regra.items():
        so_leitor = any(p == "clip-path" and "inset(50%)" in v for _a, _b, _c, p, v in itens_da_regra)
        alvo = any(c in sujeito(s) for s in seletores(contexto) for c in QUEBRAM)
        for item in itens_da_regra:
            if item[3] == "white-space" and "nowrap" in item[4] and alvo and not so_leitor:
                itens.append(onde(item))
    assert not itens, relatorio("Texto que não quebra linha", itens, "tire o nowrap: o inglês é mais longo.")


def classes_do_css() -> dict[str, str]:
    """Classe -> onde ela aparece pela primeira vez num seletor."""
    achadas: dict[str, str] = {}
    for item in todas():
        for preludio in item[2]:
            if preludio.startswith("@"):
                continue
            sem_pseudo = re.sub(r"\([^)]*\)", lambda m: m.group(0) if ":" not in m.group(0) else "", preludio)
            for nome in CLASSE.findall(sem_pseudo):
                achadas.setdefault(nome, local(item[0], item[1]))
    return achadas


def constante(path: Path, nome: str) -> Any:
    """Lê o valor literal de uma constante de módulo pelo código-fonte (sem importar o app)."""
    for node in tree(path).body:
        alvos = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        if isinstance(node, ast.Assign | ast.AnnAssign) and any(getattr(t, "id", "") == nome for t in alvos):
            return ast.literal_eval(node.value)
    raise LookupError(f"{nome} não está em {path}")


def geradas() -> set[str]:
    """Classes montadas a partir de um valor (as do contrato e a celula-<coluna> da tabela da varredura)."""
    escalas = constante(WEB / "templating.py", "SCALES")
    niveis = constante(WEB / "state.py", "LOG_LEVELS")
    resumo = PACKAGE / "scanner" / "summary.py"
    linhas = [constante(resumo, nome) for nome in ("ROW_INDEXED", "ROW_NOT_INDEXED", "ROW_ERROR")]
    nomes = {f"escala-{n}" for n in escalas} | {f"nivel-{str(n).lower()}" for n in niveis}
    nomes |= {f"col-p{n}" for n in range(1, 5)} | {f"celula-{k}" for k in constante(resumo, "TABLE_HEADINGS")}
    return nomes | {f"linha-{v}" for v in linhas}


def texto_de_uso() -> str:
    """Junta templates, scripts e o Python da web (onde as classes são escritas)."""
    partes = [p.read_text(encoding="utf-8") for p in sorted((WEB / "templates").glob("*.html"))]
    partes += [p.read_text(encoding="utf-8") for p in sorted((WEB / "static" / "js").glob("*.js"))]
    partes += [p.read_text(encoding="utf-8") for p in sorted(WEB.rglob("*.py"))]
    return "\n".join(partes)


def test_toda_classe_do_css_e_usada() -> None:
    """Toda classe de seletor aparece em template, JS ou Python da web, ou é gerada por valor."""
    uso = texto_de_uso()
    extras = geradas()
    itens = [
        f"{lugar} .{nome}"
        for nome, lugar in sorted(classes_do_css().items())
        if nome not in extras and not re.search(rf"(?<![\w-]){re.escape(nome)}(?![\w-])", uso)
    ]
    assert not itens, relatorio("Classe do CSS sem uso", itens, "apague a regra morta (ou use a classe).")


def test_camada_de_cada_arquivo() -> None:
    """O app.css importa exatamente a tabela do item 2.3, na ordem e cada arquivo na sua camada."""
    achados = [
        (path.relative_to(CSS_DIR.resolve()).as_posix(), camada) for _n, path, camada in imports_do_app_css()
    ]
    assert achados == list(CAMADAS_DO_CONTRATO)
