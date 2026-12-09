"""Paridade com o legado: a matriz cobre tudo, toda evidência existe e os documentos batem com o código.

O que este arquivo confere:

- `docs/paridade-legado.md`: numeração, evidência em toda linha, testes citados que existem de verdade,
  e cobertura de TODO o legado (cada função e classe dos sete módulos, cada argumento da linha de
  comando, cada chave de configuração e variável de ambiente, cada texto de botão, caixa, rótulo,
  coluna e diálogo de `gui.py`), sempre com a linha certa do arquivo do legado;
- `docs/protocolo-p5.md`: cada bloco de comandos Tcl é igual ao que `p5/tcl/scripts.py` gera para o
  exemplo do marcador; cada valor de tabela é o do código; os exemplos de conversão de caminho conferem;
- `docs/pendencias.md`: toda seção tem os seis campos e todo link `#pend-NN` leva a uma seção que existe.

O legado é lido só como texto (ast), nunca importado.
"""

from __future__ import annotations

import ast
import importlib
import re
import sys
import warnings
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from ._comum import ROOT, definicoes, relatorio

DOCS = ROOT / "docs"
MATRIZ = DOCS / "paridade-legado.md"
PROTOCOLO = DOCS / "protocolo-p5.md"
PENDENCIAS = DOCS / "pendencias.md"
DOCUMENTOS = (MATRIZ, PROTOCOLO, PENDENCIAS, DOCS / "plano-de-log.md", ROOT / "CHANGELOG.md")
HOMOLOGACAO = DOCS / "homologacao.md"
LEGADO = ROOT / "legado" / "Bufalos" / "src"
MODULOS = (
    "lto_writer.py",
    "scanner.py",
    "spreadsheet_reader.py",
    "main.py",
    "config.py",
    "logger.py",
    "gui.py",
)
TELA = "gui.py"

CELULA = re.compile(r"(?<!\\)\|")
REFERENCIA = re.compile(r"(?<![\w/.])([a-z_]+\.py):(\d+)(?:-(\d+))?")
TESTE_CITADO = re.compile(r"(tests/[\w/]+\.py)::(test_\w+)")
PASSO_DE_HOMOLOGACAO = re.compile(r"\bHOM-\d{3}\b")
PENDENTE = re.compile(r"\bpendente\b", re.IGNORECASE)
DIFERENCA_CITADA = re.compile(r"(?<![\w-])D-(\d{2})\b")
PENDENCIA_CITADA = re.compile(r"\bPEND-(\d{2})\b")
ABRE, FECHA = "«", "»"
CAMPOS_DA_PENDENCIA = (
    "**Hoje:**",
    "**Evidência:**",
    "**Risco:**",
    "**App novo:**",
    "**Recomendação:**",
    "**O que mudaria:**",
)
PACOTES = ("p5.", "archive.", "scanner.", "sheets.", "config.", "core.", "logs.")
WIDGETS_DE_LAYOUT = ("ttk.Frame", "ttk.Style", "tk.Tk")
FUNCOES_DE_SCRIPT = (
    "connection_commands",
    "tape_space_commands",
    "archive_commands",
    "monitor_commands",
    "completion_commands",
    "catalog_commands",
)


@dataclass(frozen=True)
class Linha:
    """Uma linha da matriz de paridade, já separada em colunas."""

    numero: int
    ident: str
    legado: str
    novo: str
    evidencia: str
    observacao: str

    def referencias(self) -> list[tuple[str, int, int]]:
        """Devolve as referências "arquivo.py:linha[-linha]" da coluna do legado: (arquivo, de, até)."""
        return [(a, int(de), int(ate or de)) for a, de, ate in REFERENCIA.findall(self.legado)]

    def cobre(self, arquivo: str, linha: int) -> bool:
        """Diz se alguma referência desta linha da matriz inclui a linha dada do arquivo do legado."""
        return any(a == arquivo and de <= linha <= ate for a, de, ate in self.referencias())

    def comeca_em(self, arquivo: str, linha: int) -> bool:
        """Diz se alguma referência desta linha da matriz começa exatamente na linha dada."""
        return any(a == arquivo and de == linha for a, de, _ in self.referencias())


@cache
def texto(path: Path) -> str:
    """Lê um documento ou arquivo do legado como texto (uma vez por sessão de testes)."""
    return path.read_text(encoding="utf-8")


@cache
def matriz() -> tuple[Linha, ...]:
    """Lê as linhas `| PAR-nnn | ... |` de docs/paridade-legado.md."""
    linhas = []
    for numero, bruta in enumerate(texto(MATRIZ).splitlines(), 1):
        if not bruta.startswith("| PAR-"):
            continue
        celulas = [celula.strip() for celula in CELULA.split(bruta.strip())[1:-1]]
        assert len(celulas) == 5, f"docs/paridade-legado.md:{numero}: a linha deveria ter 5 colunas."
        linhas.append(Linha(numero, *celulas))
    return tuple(linhas)


@cache
def arvore_do_legado(nome: str) -> ast.Module:
    """Analisa um módulo do legado com ast, sem importar (uma vez por sessão de testes)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)  # o legado tem "\," e "\)" dentro de docstrings
        return ast.parse(texto(LEGADO / nome), filename=nome)


def escrito(valor: str) -> str:
    """Devolve o texto como é escrito na matriz: quebra de linha vira \\n e a barra vertical é escapada."""
    return valor.replace("\n", "\\n").replace("|", "\\|")


def modelo(node: ast.expr) -> str | None:
    """Devolve o texto de um literal; em f-string, cada valor vira `{expressão}`. None se não for texto."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp):
        return texto_montado(node)
    if not isinstance(node, ast.JoinedStr):
        return None
    partes = []
    for parte in node.values:
        if isinstance(parte, ast.Constant):
            partes.append(str(parte.value))
        elif isinstance(parte, ast.FormattedValue):
            formato = ":" + (modelo(parte.format_spec) or "") if parte.format_spec is not None else ""
            partes.append("{" + ast.unparse(parte.value) + formato + "}")
    return "".join(partes)


def texto_montado(node: ast.BinOp) -> str | None:
    """Devolve o texto de uma soma ou repetição só de literais (`"-" * 70 + "\\n"`); None nos outros casos."""
    esquerda = modelo(node.left)
    if esquerda is None:
        return None
    if isinstance(node.op, ast.Add):
        direita = modelo(node.right)
        return None if direita is None else esquerda + direita
    vezes = node.right.value if isinstance(node.right, ast.Constant) else None
    return esquerda * vezes if isinstance(node.op, ast.Mult) and isinstance(vezes, int) else None


def textos_da_chamada(node: ast.Call) -> Iterator[ast.expr]:
    """Percorre os argumentos de uma chamada de gui.py que são texto mostrado na tela."""
    nome = ast.unparse(node.func)
    yield from (k.value for k in node.keywords if k.arg in ("text", "title", "initialfile"))
    for tipos in (k.value for k in node.keywords if k.arg == "filetypes"):
        yield from (par.elts[0] for par in getattr(tipos, "elts", []) if isinstance(par, ast.Tuple))
    if nome.startswith("messagebox.") or nome.endswith(".title"):
        yield from node.args
    elif nome.endswith(".log_message") or nome.startswith("logger."):
        yield from node.args[:1]
    elif nome.endswith(".insert") and len(node.args) >= 2 and ast.unparse(node.args[0]) == "tk.END":
        yield node.args[1]


def textos_das_listas(node: ast.Assign) -> Iterator[ast.expr]:
    """Percorre os títulos de coluna de gui.py: tree_headings, columns e os cabeçalhos do CSV."""
    alvo = ast.unparse(node.targets[0])
    if alvo not in ("self.tree_headings", "columns", "headers"):
        return
    if isinstance(node.value, ast.Dict):
        yield from node.value.values
    elif isinstance(node.value, ast.List | ast.Tuple):
        yield from node.value.elts


@cache
def textos_da_tela() -> tuple[tuple[int, str], ...]:
    """Extrai de gui.py cada texto de widget, diálogo, mensagem e coluna: (linha, texto), em ordem."""
    achados: set[tuple[int, int, str]] = set()
    for node in ast.walk(arvore_do_legado(TELA)):
        valores: Iterator[ast.expr] = iter(())
        if isinstance(node, ast.Call):
            valores = textos_da_chamada(node)
        elif isinstance(node, ast.Assign):
            valores = textos_das_listas(node)
        for valor in valores:
            lido = modelo(valor)
            if lido and lido.strip():
                achados.add((valor.lineno, valor.col_offset, lido))
    return tuple(dict.fromkeys((linha, lido) for linha, _, lido in sorted(achados)))


def widgets_obrigatorios() -> list[tuple[int, str]]:
    """Lista os textos de Button, Checkbutton e messagebox de gui.py (o mínimo que a matriz precisa ter)."""
    achados = []
    for node in ast.walk(arvore_do_legado(TELA)):
        if not isinstance(node, ast.Call):
            continue
        nome = ast.unparse(node.func)
        if nome in ("ttk.Button", "ttk.Checkbutton"):
            achados += [(k.value.lineno, modelo(k.value) or "") for k in node.keywords if k.arg == "text"]
        elif nome.startswith("messagebox."):
            achados += [(a.lineno, modelo(a) or "") for a in node.args]
    return [(linha, lido) for linha, lido in achados if lido]


def funcoes_de_topo(arvore: ast.Module) -> Iterator[ast.FunctionDef]:
    """Percorre as funções e os métodos de primeiro nível de um módulo (as internas ficam dentro deles)."""
    for node in arvore.body:
        if isinstance(node, ast.FunctionDef):
            yield node
        elif isinstance(node, ast.ClassDef):
            yield from (filho for filho in node.body if isinstance(filho, ast.FunctionDef))


def literais(node: ast.expr) -> Iterator[ast.expr]:
    """Percorre os textos fixos de um valor: os dois lados de `a if c else b` e o padrão de `.get`."""
    if isinstance(node, ast.IfExp):
        yield from literais(node.body)
        yield from literais(node.orelse)
    elif isinstance(node, ast.Call) and ast.unparse(node.func).endswith(".get") and len(node.args) == 2:
        yield from literais(node.args[1])
    elif modelo(node) is not None:
        yield node


def valores_mostrados(funcao: ast.FunctionDef) -> tuple[set[str], list[ast.expr]]:
    """Acha, em uma função da tela, as variáveis postas em textos mostrados e as células de `values=`."""
    nomes: set[str] = set()
    celulas: list[ast.expr] = []
    for node in ast.walk(funcao):
        if not isinstance(node, ast.Call):
            continue
        for valor in textos_da_chamada(node):
            for parte in valor.values if isinstance(valor, ast.JoinedStr) else [valor]:
                interno = parte.value if isinstance(parte, ast.FormattedValue) else parte
                if isinstance(interno, ast.Name):
                    nomes.add(interno.id)
        for linha in (k.value for k in node.keywords if k.arg == "values"):
            celulas += list(getattr(linha, "elts", []))
    nomes |= {celula.id for celula in celulas if isinstance(celula, ast.Name)}
    return nomes, [celula for celula in celulas if not isinstance(celula, ast.Name)]


@cache
def textos_indiretos_da_tela() -> tuple[tuple[int, str], ...]:
    """Extrai de gui.py os textos que chegam à tela por variável ou por padrão: (linha, texto), em ordem."""
    achados: set[tuple[int, str]] = set()
    for funcao in funcoes_de_topo(arvore_do_legado(TELA)):
        nomes, valores = valores_mostrados(funcao)
        for node in ast.walk(funcao):
            alvo = node.targets[0] if isinstance(node, ast.Assign) else None
            if isinstance(node, ast.Assign) and isinstance(alvo, ast.Name) and alvo.id in nomes:
                valores.append(node.value)
        for literal in (literal for valor in valores for literal in literais(valor)):
            lido = modelo(literal)
            if lido and lido.strip():
                achados.add((literal.lineno, lido))
    return tuple(sorted(achados))


def ligacoes_da_tela() -> list[tuple[int, str]]:
    """Lista de gui.py cada evento ligado a um widget e cada temporizador: (linha, marca na matriz)."""
    achados = []
    for node in ast.walk(arvore_do_legado(TELA)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args):
            continue
        primeiro = node.args[0].value if isinstance(node.args[0], ast.Constant) else None
        if node.func.attr == "bind" and isinstance(primeiro, str):
            achados.append((node.lineno, f"`{primeiro}`"))
        elif node.func.attr == "after" and isinstance(primeiro, int):
            achados.append((node.lineno, f"{primeiro} ms"))
        elif node.func.attr == "trace_add":
            achados.append((node.lineno, "`trace_add`"))
    return achados


def widgets_da_tela() -> list[tuple[int, str]]:
    """Lista cada widget criado em gui.py, menos os de layout e de estilo: (linha, classe)."""
    achados = []
    for node in ast.walk(arvore_do_legado(TELA)):
        nome = ast.unparse(node.func) if isinstance(node, ast.Call) else ""
        if nome.startswith(("ttk.", "tk.", "scrolledtext.")) and nome not in WIDGETS_DE_LAYOUT:
            achados.append((node.lineno, nome))
    return sorted(achados)


def argumentos_da_cli() -> list[tuple[int, str]]:
    """Extrai de main.py cada nome de argumento da linha de comando: (linha, "--nome")."""
    achados = []
    for node in ast.walk(arvore_do_legado("main.py")):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "parser.add_argument":
            achados += [
                (node.lineno, modelo(a) or "") for a in node.args if (modelo(a) or "").startswith("-")
            ]
    return achados


def chaves_de_configuracao() -> list[tuple[str, int, str]]:
    """Extrai as chaves lidas do config.ini e as variáveis de ambiente: (arquivo, linha, nome)."""
    achados = []
    for nome in ("config.py", "lto_writer.py", "spreadsheet_reader.py"):
        for node in ast.walk(arvore_do_legado(nome)):
            if not (isinstance(node, ast.Call) and node.args):
                continue
            funcao = ast.unparse(node.func)
            if funcao in ("APP_CONFIG.get", "os.getenv") and modelo(node.args[0]):
                achados.append((nome, node.lineno, modelo(node.args[0]) or ""))
    return achados


def falta_na_matriz(arquivo: str, linha: int, trecho: str) -> bool:
    """Diz se nenhuma linha da matriz traz o trecho junto de uma referência que inclui a linha do legado."""
    return not any(trecho in item.legado and item.cobre(arquivo, linha) for item in matriz())


@cache
def funcoes_de_teste(caminho: str) -> frozenset[str]:
    """Devolve os nomes das funções de teste de um arquivo (vazio se o arquivo não existir)."""
    path = ROOT / caminho
    if not path.is_file():
        return frozenset()
    arvore = ast.parse(texto(path), filename=caminho)
    funcoes = (ast.FunctionDef, ast.AsyncFunctionDef)
    return frozenset(node.name for node in ast.walk(arvore) if isinstance(node, funcoes))


def diferencas_com_teste() -> dict[str, str]:
    """Lista todo `test_diferenca_*` que existe em tests/: nome -> arquivo."""
    achados: dict[str, str] = {}
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        caminho = path.relative_to(ROOT).as_posix()
        for nome in funcoes_de_teste(caminho):
            if nome.startswith("test_diferenca_"):
                achados[nome] = caminho
    return achados


def pacote(modulo: str) -> Any:
    """Importa um módulo do app novo (import sem efeito colateral, pela regra 4 do contrato)."""
    origem = str(ROOT / "src")
    if origem not in sys.path:
        sys.path.insert(0, origem)
    return importlib.import_module(f"storio_archiver.{modulo}")


def valor_do_codigo(caminho: str) -> Any:
    """Resolve "p5.ops.monitor.POLL_SECONDS" (módulo mais atributos) para o valor que está no código."""
    partes = caminho.split(".")
    for corte in range(len(partes) - 1, 0, -1):
        try:
            valor = pacote(".".join(partes[:corte]))
        except ModuleNotFoundError:
            continue
        for atributo in partes[corte:]:
            valor = getattr(valor, atributo)
        return valor
    raise AssertionError(f"docs/protocolo-p5.md cita {caminho}, que não existe no código.")


def blocos(marcador: str) -> list[tuple[str, list[str]]]:
    """Acha em protocolo-p5.md os blocos `<!-- marcador: exemplo -->`: (exemplo, linhas do bloco)."""
    padrao = rf"<!-- {re.escape(marcador)}: (.+?) -->\n```[a-z]*\n(.*?)\n```"
    return [
        (exemplo, corpo.split("\n")) for exemplo, corpo in re.findall(padrao, texto(PROTOCOLO), flags=re.S)
    ]


def comandos_do_exemplo(exemplo: str) -> list[str]:
    """Roda a função de p5/tcl/scripts.py escrita no marcador, com os argumentos literais dele."""
    chamada = ast.parse(exemplo, mode="eval").body
    scripts = pacote("p5.tcl.scripts")
    if isinstance(chamada, ast.Name):
        return [getattr(scripts, chamada.id)]
    assert isinstance(chamada, ast.Call) and isinstance(chamada.func, ast.Name), (
        f"Exemplo inválido: {exemplo}"
    )
    assert chamada.func.id in FUNCOES_DE_SCRIPT, f"Função fora de p5/tcl/scripts.py no marcador: {exemplo}"
    argumentos = [ast.literal_eval(argumento) for argumento in chamada.args]
    return list(getattr(scripts, chamada.func.id)(*argumentos))


def conferir_blocos(marcador: str, esperado: Callable[[str], list[str]]) -> list[str]:
    """Compara cada bloco do marcador com o que o código gera; devolve os exemplos que divergem."""
    return [
        f"<!-- {marcador}: {exemplo} -->: o bloco deveria ser:\n" + "\n".join(esperado(exemplo))
        for exemplo, linhas in blocos(marcador)
        if linhas != esperado(exemplo)
    ]


def secao_da_matriz(titulo: str) -> str:
    """Devolve o texto de uma seção `## titulo` de docs/paridade-legado.md (até a próxima seção)."""
    return texto(MATRIZ).split(f"## {titulo}", 1)[1].split("\n## ", 1)[0]


def diferencas_declaradas() -> dict[str, str]:
    """Lê a tabela de diferenças declaradas: "D-nn" -> a linha inteira (área, o que muda e testes)."""
    linhas = [linha for linha in secao_da_matriz("Diferenças declaradas").splitlines() if linha[:4] == "| D-"]
    return {CELULA.split(linha)[1].strip(): linha for linha in linhas}


def secoes_de_pendencia() -> dict[str, str]:
    """Separa docs/pendencias.md pelas âncoras `<a id="pend-NN"></a>`: âncora -> texto da seção."""
    partes = re.split(r'<a id="(pend-\d{2})"></a>', texto(PENDENCIAS))
    return dict(zip(partes[1::2], partes[2::2], strict=True))


# ----------------------------------------------------------------------------- matriz de paridade


def test_matriz_numerada_em_sequencia() -> None:
    """Falha se a matriz estiver vazia ou se a numeração PAR-001, PAR-002… tiver salto ou repetição."""
    idents = [item.ident for item in matriz()]
    esperado = [f"PAR-{numero:03d}" for numero in range(1, len(idents) + 1)]
    erros = [
        f"docs/paridade-legado.md:{i.numero}: {i.ident} (esperado {e})"
        for i, e in zip(matriz(), esperado, strict=True)
        if i.ident != e
    ]
    assert idents, "docs/paridade-legado.md não tem nenhuma linha PAR-nnn."
    assert not erros, relatorio(
        "Numeração da matriz fora de sequência", erros[:10], "renumere as linhas em ordem."
    )


def test_toda_linha_tem_item_equivalente_e_evidencia() -> None:
    """Falha se uma linha não citar o legado, não disser o equivalente novo ou não tiver evidência."""
    erros = []
    for item in matriz():
        onde = f"docs/paridade-legado.md:{item.numero}: {item.ident}"
        if not item.referencias():
            erros.append(f"{onde}: o item do legado não tem arquivo.py:linha")
        if not item.novo:
            erros.append(f"{onde}: sem equivalente novo")
        provas = (TESTE_CITADO.search(item.evidencia), PASSO_DE_HOMOLOGACAO.search(item.evidencia))
        if not any(provas):
            erros.append(f"{onde}: sem evidência (teste ou HOM-nnn)")
    correcao = (
        "cada linha precisa de: item do legado com arquivo.py:linha; equivalente novo; e evidência, que é "
        "o caminho do teste e `::nome` ou um passo HOM-nnn de docs/homologacao.md."
    )
    assert not erros, relatorio("Linha da matriz incompleta", erros, correcao)


def test_referencias_ao_legado_existem() -> None:
    """Falha se um documento citar arquivo.py:linha de um módulo do legado além do fim do arquivo."""
    erros = []
    for documento in DOCUMENTOS:
        for arquivo, de, ate in REFERENCIA.findall(texto(documento)):
            if not (LEGADO / arquivo).is_file():
                continue
            total = len(texto(LEGADO / arquivo).splitlines())
            fim = int(ate or de)
            if not 1 <= int(de) <= fim <= total:
                faixa = f"{de}-{ate}" if ate else de
                erros.append(f"{documento.name}: {arquivo}:{faixa} (o arquivo tem {total} linhas)")
    assert not erros, relatorio(
        "Referência ao legado fora do arquivo", sorted(set(erros)), "acerte a linha citada."
    )


def test_todo_teste_citado_existe() -> None:
    """Falha se um documento citar `tests/arquivo.py::test_nome` que não existe (arquivo ou função)."""
    erros = []
    for documento in DOCUMENTOS:
        for caminho, nome in sorted(set(TESTE_CITADO.findall(texto(documento)))):
            if nome not in funcoes_de_teste(caminho):
                erros.append(f"{documento.name}: {caminho}::{nome}")
    correcao = "corrija o nome do teste (ou do arquivo) no documento; a evidência precisa existir de verdade."
    assert not erros, relatorio("Teste citado não existe", erros, correcao)


def test_todo_passo_de_homologacao_citado_existe() -> None:
    """Falha se a matriz citar um passo HOM-nnn que não está em docs/homologacao.md."""
    roteiro = set(PASSO_DE_HOMOLOGACAO.findall(texto(HOMOLOGACAO)))
    citados = {passo for item in matriz() for passo in PASSO_DE_HOMOLOGACAO.findall(item.evidencia)}
    faltando = sorted(citados - roteiro)
    assert not faltando, relatorio(
        "Passo de homologação inexistente", faltando, "use um passo de docs/homologacao.md."
    )


def test_toda_funcao_do_legado_esta_na_matriz() -> None:
    """Falha se uma função, método ou classe dos sete módulos do legado não tiver linha na matriz."""
    faltas = []
    for nome in MODULOS:
        for qualificado, node in definicoes(arvore_do_legado(nome)):
            curto = qualificado.rsplit(".", 1)[-1]
            achou = any(item.comeca_em(nome, node.lineno) and curto in item.legado for item in matriz())
            if not achou:
                faltas.append(f"{nome}:{node.lineno} {qualificado}")
    correcao = (
        "acrescente uma linha na matriz com `arquivo.py:linha` (a linha do def ou class) e o nome, o "
        "equivalente novo e a evidência. Vale para função aninhada e para método privado."
    )
    assert not faltas, relatorio("Função do legado fora da matriz de paridade", faltas, correcao)


def test_todo_argumento_da_cli_esta_na_matriz() -> None:
    """Falha se um argumento da linha de comando do legado (main.py) não estiver na matriz."""
    faltas = [
        f"main.py:{linha} {nome}"
        for linha, nome in argumentos_da_cli()
        if falta_na_matriz("main.py", linha, f"`{nome}`")
    ]
    correcao = (
        "acrescente o argumento entre crases na linha da matriz que cita main.py:<linha do add_argument>."
    )
    assert argumentos_da_cli() and not faltas, relatorio("Argumento da CLI fora da matriz", faltas, correcao)


def test_toda_chave_de_configuracao_esta_na_matriz() -> None:
    """Falha se uma chave do config.ini ou variável de ambiente lida pelo legado não estiver na matriz."""
    faltas = [
        f"{arquivo}:{linha} {nome}"
        for arquivo, linha, nome in chaves_de_configuracao()
        if falta_na_matriz(arquivo, linha, f"`{nome}`")
    ]
    correcao = (
        "acrescente a chave entre crases em uma linha da matriz que cite arquivo.py:<linha da leitura>."
    )
    assert chaves_de_configuracao() and not faltas, relatorio(
        "Chave de configuração fora da matriz", faltas, correcao
    )


def test_todo_botao_caixa_e_dialogo_esta_na_matriz() -> None:
    """Falha se o texto de um Button, Checkbutton ou messagebox de gui.py não estiver na matriz."""
    faltas = [
        f"gui.py:{linha} {ABRE}{escrito(lido)}{FECHA}"
        for linha, lido in widgets_obrigatorios()
        if falta_na_matriz(TELA, linha, ABRE + escrito(lido) + FECHA)
    ]
    correcao = (
        "copie o texto exato para a coluna do legado, entre « e », em uma linha que cite gui.py com a "
        "faixa de linhas que inclui o widget (quebra de linha se escreve \\n; barra vertical, \\|)."
    )
    assert len(widgets_obrigatorios()) > 30 and not faltas, relatorio(
        "Botão, caixa ou diálogo fora da matriz", faltas, correcao
    )


def test_todo_texto_e_coluna_da_tela_esta_na_matriz() -> None:
    """Falha se um rótulo, mensagem, título de coluna ou texto do Monitor de gui.py não estiver na matriz."""
    faltas = [
        f"gui.py:{linha} {ABRE}{escrito(lido)}{FECHA}"
        for linha, lido in textos_da_tela()
        if falta_na_matriz(TELA, linha, ABRE + escrito(lido) + FECHA)
    ]
    correcao = "copie o texto exato, entre « e », para a linha da matriz que cobre aquela faixa de gui.py."
    assert len(textos_da_tela()) > 100 and not faltas, relatorio(
        "Texto da tela fora da matriz", faltas, correcao
    )


def test_todo_texto_indireto_da_tela_esta_na_matriz() -> None:
    """Falha se um texto que a tela monta por variável (`Ativado`, `[✓]`, `--`…) não estiver na matriz."""
    faltas = [
        f"gui.py:{linha} {ABRE}{escrito(lido)}{FECHA}"
        for linha, lido in textos_indiretos_da_tela()
        if falta_na_matriz(TELA, linha, ABRE + escrito(lido) + FECHA)
    ]
    correcao = (
        "o texto chega à tela por uma variável (ou é o padrão de um `.get`): copie cada valor possível, "
        "entre « e », para a linha da matriz que cobre a linha de gui.py onde o valor é escrito."
    )
    assert len(textos_indiretos_da_tela()) > 15 and not faltas, relatorio(
        "Texto montado por variável fora da matriz", faltas, correcao
    )


def test_todo_evento_e_temporizador_da_tela_esta_na_matriz() -> None:
    """Falha se um `bind`, `after` ou `trace_add` de gui.py não estiver na linha da matriz que o cobre."""
    faltas = [
        f"gui.py:{linha} {marca}"
        for linha, marca in ligacoes_da_tela()
        if falta_na_matriz(TELA, linha, marca)
    ]
    correcao = (
        "escreva a marca (o evento entre crases, como `<Return>`, ou o tempo, como `800 ms`) na coluna "
        "do legado da linha da matriz cuja faixa de gui.py inclui a chamada."
    )
    assert len(ligacoes_da_tela()) >= 10 and not faltas, relatorio(
        "Evento ou temporizador da tela fora da matriz", faltas, correcao
    )


def test_todo_widget_da_tela_esta_em_uma_faixa_da_matriz() -> None:
    """Falha se um widget criado em gui.py ficar fora de todas as faixas de linhas citadas na matriz."""
    faltas = [
        f"gui.py:{linha} {classe}"
        for linha, classe in widgets_da_tela()
        if not any(item.cobre(TELA, linha) for item in matriz())
    ]
    correcao = "estenda a faixa `gui.py:de-até` da linha da matriz que descreve o widget (ou crie a linha)."
    assert len(widgets_da_tela()) > 80 and not faltas, relatorio(
        "Widget da tela fora das faixas da matriz", faltas, correcao
    )


def test_toda_diferenca_declarada_esta_na_matriz() -> None:
    """Falha se existir um `test_diferenca_*` em tests/ fora da seção "Diferenças declaradas"."""
    secao = secao_da_matriz("Diferenças declaradas")
    faltas = [
        f"{caminho}::{nome}"
        for nome, caminho in sorted(diferencas_com_teste().items())
        if f"`{caminho}::{nome}`" not in secao
    ]
    correcao = (
        'acrescente a diferença (e o teste) na seção "Diferenças declaradas" de docs/paridade-legado.md.'
    )
    assert not faltas, relatorio("Diferença declarada com teste e fora do documento", faltas, correcao)


def test_diferencas_declaradas_numeradas_e_com_teste() -> None:
    """Falha se a lista D-01, D-02… tiver salto ou repetição, ou se uma diferença não citar nenhum teste."""
    declaradas = diferencas_declaradas()
    esperado = [f"D-{numero:02d}" for numero in range(1, len(declaradas) + 1)]
    erros = [
        f"{ident}: sem teste citado" for ident, linha in declaradas.items() if not TESTE_CITADO.search(linha)
    ]
    if list(declaradas) != esperado:
        erros.append(f"numeração fora de sequência: {list(declaradas)} (esperado D-01, D-02… sem saltos)")
    correcao = "numere as diferenças em ordem e cite, em cada uma, ao menos um teste que existe."
    assert len(declaradas) >= 40 and not erros, relatorio("Diferença declarada incompleta", erros, correcao)


def test_toda_diferenca_citada_esta_declarada() -> None:
    """Falha se um documento citar um `D-nn` que não está na lista de diferenças declaradas."""
    declaradas = set(diferencas_declaradas())
    erros = [
        f"{documento.name}: D-{numero}"
        for documento in DOCUMENTOS
        for numero in sorted(set(DIFERENCA_CITADA.findall(texto(documento))))
        if f"D-{numero}" not in declaradas
    ]
    correcao = (
        'a diferença citada precisa de uma linha na seção "Diferenças declaradas" de '
        "docs/paridade-legado.md (com teste); ou acerte o número na citação."
    )
    assert not erros, relatorio("Diferença citada e não declarada", erros, correcao)


def test_so_a_tela_pode_ficar_sem_teste() -> None:
    """Falha se uma linha que não é de gui.py tiver só passo de homologação, sem teste."""
    erros = [
        f"docs/paridade-legado.md:{item.numero}: {item.ident}"
        for item in matriz()
        if not TESTE_CITADO.search(item.evidencia) and not any(a == TELA for a, _, _ in item.referencias())
    ]
    correcao = "backend, linha de comando, configuração e log já estão prontos no M1: cite o teste que prova."
    assert not erros, relatorio("Linha de backend sem teste como evidência", erros, correcao)


def test_codigo_morto_listado_nao_existe_no_app_novo() -> None:
    """Falha se um nome da coluna "ausente em src/" da lista de código morto existir no pacote novo."""
    secao = secao_da_matriz("Código morto removido")
    nomes = sorted(
        {
            nome
            for linha in secao.splitlines()
            if linha.startswith("| MOR-")
            for nome in re.findall(r"`(\w+)`", CELULA.split(linha)[5])
        }
    )
    fontes = [path for path in (ROOT / "src").rglob("*.py")]
    achados = [
        f"{nome}: {path.relative_to(ROOT).as_posix()}"
        for nome in nomes
        for path in fontes
        if re.search(rf"\b{nome}\b", texto(path))
    ]
    assert nomes, "A seção de código morto perdeu a coluna com os nomes conferidos."
    assert not achados, relatorio(
        "Nome listado como removido existe em src/", achados, "tire o nome da lista ou do código."
    )


def test_matriz_fechada_sem_pendentes() -> None:
    """Falha se alguma linha ainda tiver `pendente` na evidência: no M4 a matriz está fechada."""
    pendentes = [
        f"docs/paridade-legado.md:{item.numero}: {item.ident}"
        for item in matriz()
        if PENDENTE.search(item.evidencia)
    ]
    provadas = sum(1 for item in matriz() if TESTE_CITADO.search(item.evidencia))
    so_homologacao = len(matriz()) - provadas
    print(f"\nMatriz de paridade: {len(matriz())} linhas; {provadas} com teste; {so_homologacao} só com HOM.")
    correcao = "troque o pendente pelo teste que prova ou pelo passo HOM-nnn de docs/homologacao.md."
    assert not pendentes, relatorio("Linha da matriz ainda pendente", pendentes, correcao)


# ----------------------------------------------------------------------------- protocolo do P5


def test_blocos_de_comandos_do_protocolo_batem_com_o_codigo() -> None:
    """Falha se um bloco Tcl de docs/protocolo-p5.md diferir do que p5/tcl/scripts.py gera para o exemplo."""
    stdin = pacote("p5.transport.base").build_stdin
    erros = conferir_blocos("tcl", comandos_do_exemplo)
    erros += conferir_blocos("tcl-tail", lambda exemplo: comandos_do_exemplo(exemplo)[1:])
    erros += conferir_blocos("stdin", lambda exemplo: stdin(comandos_do_exemplo(exemplo)).split("\n")[:-1])
    correcao = "copie para o bloco exatamente os comandos mostrados acima (ou corrija o exemplo do marcador)."
    assert not erros, relatorio("Bloco de comandos do protocolo diferente do código", erros, correcao)


def test_proc_do_catalogo_no_protocolo_e_a_do_codigo() -> None:
    """Falha se as linhas da proc check_entry, juntadas sem nada entre elas, não derem o comando enviado."""
    achados = blocos("tcl-concat")
    assert achados, "docs/protocolo-p5.md perdeu o bloco <!-- tcl-concat: CHECK_ENTRY_PROC -->."
    for exemplo, linhas in achados:
        assert "".join(linhas) == comandos_do_exemplo(exemplo)[0], (
            f"O bloco <!-- tcl-concat: {exemplo} --> não bate com o código."
        )
    assert comandos_do_exemplo("catalog_commands([])") == comandos_do_exemplo("CHECK_ENTRY_PROC")


def test_protocolo_mostra_todas_as_operacoes() -> None:
    """Falha se alguma função de p5/tcl/scripts.py não tiver um bloco de comandos no documento."""
    exemplos = " ".join(
        exemplo for marcador in ("tcl", "tcl-tail", "stdin") for exemplo, _ in blocos(marcador)
    )
    faltas = [nome for nome in FUNCOES_DE_SCRIPT if f"{nome}(" not in exemplos]
    assert not faltas, relatorio(
        "Operação sem bloco de comandos no protocolo", faltas, "acrescente o bloco marcado."
    )


def test_listas_do_protocolo_batem_com_o_codigo() -> None:
    """Falha se uma lista marcada com `<!-- lista: caminho -->` diferir da tupla que está no código."""
    achados = blocos("lista")
    erros = [exemplo for exemplo, linhas in achados if linhas != [str(v) for v in valor_do_codigo(exemplo)]]
    assert achados and not erros, relatorio(
        "Lista do protocolo diferente do código", erros, "copie os valores do código."
    )


def test_valores_do_protocolo_batem_com_o_codigo() -> None:
    """Falha se uma linha de tabela `| caminho.do.VALOR | valor |` do protocolo diferir do código."""
    linhas = re.findall(r"^\| `([\w.]+)` \| `(.+?)` \|", texto(PROTOCOLO), flags=re.M)
    linhas = [(caminho, valor) for caminho, valor in linhas if caminho.startswith(PACOTES)]
    erros = [
        f"{caminho}: no documento {valor}, no código {valor_do_codigo(caminho)!r}"
        for caminho, valor in linhas
        if valor.replace("\\|", "|") != repr(valor_do_codigo(caminho))
    ]
    assert len(linhas) > 40 and not erros, relatorio(
        "Valor do protocolo diferente do código", erros, "acerte a tabela."
    )


def test_protocolo_lista_todos_os_estados() -> None:
    """Falha se um estado de SSHState ou LTOJobState não estiver na tabela de estados do protocolo."""
    estados = pacote("p5.states")
    nomes = [
        f"p5.states.{classe.__name__}.{membro.name}.value"
        for classe in (estados.SSHState, estados.LTOJobState)
        for membro in classe
    ]
    faltas = [nome for nome in nomes if f"| `{nome}` |" not in texto(PROTOCOLO)]
    assert not faltas, relatorio(
        "Estado fora do protocolo", faltas, "acrescente a linha na tabela de estados."
    )


def test_conversoes_de_caminho_do_protocolo_batem_com_o_codigo() -> None:
    """Falha se um exemplo da tabela de conversão de caminho diferir de p5.pathmap.convert_path."""
    achado = re.search(r"<!-- conversao: (\S+) -->\n((?:\|.*\n)+)", texto(PROTOCOLO))
    assert achado, "docs/protocolo-p5.md perdeu a tabela marcada com <!-- conversao: volume -->."
    converter = pacote("p5.pathmap").convert_path
    pares = re.findall(r"^\| `(.+?)` \| `(.+?)` \|", achado.group(2), flags=re.M)
    erros = [
        f"{entrada} -> {converter(entrada, achado.group(1))} (documento: {saida})"
        for entrada, saida in pares
        if converter(entrada, achado.group(1)) != saida
    ]
    assert len(pares) >= 5 and not erros, relatorio(
        "Conversão de caminho diferente do código", erros, "acerte a tabela."
    )


# ----------------------------------------------------------------------------- pendências


def test_pendencias_numeradas_e_completas() -> None:
    """Falha se uma seção PEND-NN estiver fora de sequência ou sem algum dos campos obrigatórios."""
    secoes = secoes_de_pendencia()
    esperado = [f"pend-{numero:02d}" for numero in range(1, len(secoes) + 1)]
    erros = [
        f"{ancora}: falta o campo {campo}"
        for ancora, corpo in secoes.items()
        for campo in CAMPOS_DA_PENDENCIA
        if campo not in corpo
    ]
    if list(secoes) != esperado:
        erros.append(f"âncoras fora de sequência: {list(secoes)[:5]}… (esperado pend-01, pend-02…)")
    correcao = 'cada seção começa com <a id="pend-NN"></a> e traz: ' + ", ".join(CAMPOS_DA_PENDENCIA) + "."
    assert len(secoes) >= 20 and not erros, relatorio("Seção de pendência incompleta", erros, correcao)


def test_links_para_pendencias_existem() -> None:
    """Falha se um documento apontar para `pendencias.md#pend-NN` (ou `#pend-NN`) que não existe."""
    ancoras = set(secoes_de_pendencia())
    erros = []
    for documento in DOCUMENTOS:
        padrao = r"\(#(pend-\d+)\)" if documento == PENDENCIAS else r"pendencias\.md#(pend-\d+)"
        erros += [
            f"{documento.name}: #{alvo}"
            for alvo in sorted(set(re.findall(padrao, texto(documento))))
            if alvo not in ancoras
        ]
    assert not erros, relatorio(
        "Link para pendência que não existe", erros, "acerte o número da pendência no link."
    )


def test_toda_pendencia_citada_existe() -> None:
    """Falha se um documento citar `PEND-nn` (com ou sem link) e docs/pendencias.md não tiver essa seção."""
    ancoras = set(secoes_de_pendencia())
    erros = [
        f"{documento.name}: PEND-{numero}"
        for documento in DOCUMENTOS
        for numero in sorted(set(PENDENCIA_CITADA.findall(texto(documento))))
        if f"pend-{numero}" not in ancoras
    ]
    assert not erros, relatorio(
        "Pendência citada que não existe", erros, "acerte o número ou escreva a seção em docs/pendencias.md."
    )


def test_resumo_das_pendencias_lista_todas() -> None:
    """Falha se a tabela "Resumo" de docs/pendencias.md não tiver uma linha por seção, na mesma ordem."""
    resumo = texto(PENDENCIAS).split("## Resumo", 1)[1].split("\n## ", 1)[0]
    listadas = re.findall(r"^\| \[PEND-(\d{2})\]\(#pend-(\d{2})\) \|", resumo, flags=re.M)
    esperado = [(ancora[5:], ancora[5:]) for ancora in secoes_de_pendencia()]
    correcao = (
        "acrescente ao Resumo a linha `| [PEND-nn](#pend-nn) | título | gravidade | aviso |` que falta."
    )
    assert listadas == esperado, relatorio(
        "Resumo das pendências diferente das seções",
        [f"PEND-{a}" for a, b in set(listadas) ^ set(esperado)] or ["ordem ou link diferente do número"],
        correcao,
    )


def test_titulo_da_pendencia_bate_com_a_ancora() -> None:
    """Falha se o título `### PEND-nn` logo depois da âncora `pend-NN` tiver outro número."""
    erros = [
        ancora
        for ancora, corpo in secoes_de_pendencia().items()
        if not corpo.lstrip().startswith(f"### PEND-{ancora[5:]} ")
    ]
    assert not erros, relatorio(
        "Âncora e título de pendência com números diferentes", erros, "acerte o número do título."
    )
