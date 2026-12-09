"""Autoteste dos fiscais de código: casos difíceis (async, apelido, import dinâmico) em código plantado."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from . import test_camadas, test_css_camadas, test_docstrings, test_limites, test_sem_aninhadas, test_tipos
from ._comum import PACKAGE
from .test_css_camadas import inline_no_html
from .test_segredos import achados_no_conteudo
from .test_sem_print import usos_na_arvore
from .test_versao import itens_da_secao, versao_final, versao_na_arvore

FALSO = PACKAGE / "config" / "plantado.py"


def plantar(monkeypatch: pytest.MonkeyPatch, modulo: object, codigo: str) -> None:
    """Faz o fiscal ler o código dado no lugar do arquivo (nada é gravado no repositório)."""
    monkeypatch.setattr(modulo, "tree", lambda _path: ast.parse(codigo))


def achados(itens: list[str]) -> list[str]:
    """Tira o "arquivo:linha: " do começo de cada item, para comparar só o texto."""
    return [item.split(": ", 1)[1] for item in itens]


SEM_RESUMO = '''"""   """
class Fora:
    """Tem resumo."""
    class Dentro:
        async def assincrono(self): ...
    @property
    def propriedade(self):
        """ """
    @staticmethod
    def segunda_linha():
        """
        O resumo ficou na segunda linha.
        """
    def formatado(self):
        f"""Texto formatado não é docstring."""
    def vazio(self):
        ""
if True:
    def condicional(): ...
ok = lambda: 1
'''


def test_docstring_vazio_ou_fora_da_primeira_linha_e_acusado(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resumo só com espaços, na segunda linha, em f-string ou ausente conta como falta; lambda não."""
    plantar(monkeypatch, test_docstrings, SEM_RESUMO)
    assert achados(test_docstrings.sem_resumo(FALSO)) == [
        "o módulo não tem resumo",
        "a classe Fora.Dentro não tem resumo",
        "a função Fora.Dentro.assincrono não tem resumo",
        "a função Fora.propriedade não tem resumo",
        "a função Fora.segunda_linha não tem resumo",
        "a função Fora.formatado não tem resumo",
        "a função Fora.vazio não tem resumo",
        "a função condicional não tem resumo",
    ]


ANINHADAS = """
class Classe:
    def metodo(self):
        class Local:
            def do_local(self): ...
        async def assincrona(): ...
        curto = lambda: (lambda: 1)
    @property
    def propriedade(self):
        def auxiliar(): ...
async def fora():
    def dentro(): ...
def limpa():
    return [x for x in map(lambda y: y, [])]
"""


def test_aninhada_em_metodo_async_e_property_e_acusada(monkeypatch: pytest.MonkeyPatch) -> None:
    """Def em método, em async, em property e em classe local são acusadas; lambda passa."""
    plantar(monkeypatch, test_sem_aninhadas, ANINHADAS)
    assert achados(test_sem_aninhadas.aninhadas(FALSO)) == [
        "do_local está dentro de metodo",
        "assincrona está dentro de metodo",
        "auxiliar está dentro de propriedade",
        "dentro está dentro de fora",
    ]


def funcao_com(linhas: int, cabecalho: str = "def f():") -> str:
    """Monta uma função com o total de linhas pedido (do def ao fim), mais um docstring de três linhas."""
    corpo = "\n".join(f"    v{i} = {i}" for i in range(linhas - 1))
    return f'@decorada(\n    1,\n)\n{cabecalho}\n    """Resumo.\n\n    Mais.\n    """\n{corpo}\n'


def test_limite_de_linhas_da_funcao(monkeypatch: pytest.MonkeyPatch) -> None:
    """45 linhas passam e 46 não, também em async e em método; decorador e docstring não contam."""
    plantar(monkeypatch, test_limites, funcao_com(45) + funcao_com(46, "async def g():"))
    assert test_limites.funcoes_grandes(FALSO) == {"config/plantado.py::g": (56, 46)}
    metodo = "class C:\n" + "".join(f"    {linha}\n" for linha in funcao_com(46, "def m(self):").splitlines())
    plantar(monkeypatch, test_limites, metodo)
    assert list(test_limites.funcoes_grandes(FALSO)) == ["config/plantado.py::C.m"]


def test_limite_de_linhas_do_arquivo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Um arquivo com 321 linhas é acusado, com a mensagem dizendo como corrigir; com 320, passa."""
    monkeypatch.setattr(test_limites, "source", lambda _path: "x = 1\n" * 320)
    test_limites.test_arquivo_no_limite(FALSO)
    monkeypatch.setattr(test_limites, "source", lambda _path: "x = 1\n" * 321)
    with pytest.raises(AssertionError, match="321 linhas"):
        test_limites.test_arquivo_no_limite(FALSO)


SEM_TIPO = '''"""Módulo plantado."""
class Publica:
    """Classe."""
    def __init__(self, valor):
        """Guarda."""
    async def ler(self, *partes, limite: int = 1, **extras) -> str:
        """Lê."""
    def _interno(self, x):
        """De uso interno."""
def solta(a: int, b=2):
    """Solta."""
def certa(a: int, *b: str, c: bool = False, **d: object) -> None:
    """Certa."""
'''


def test_assinatura_publica_sem_tipo_e_acusada(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parâmetro, *args, **kwargs e retorno sem tipo são acusados em função pública; a interna passa."""
    plantar(monkeypatch, test_tipos, SEM_TIPO)
    assert achados(test_tipos.faltas_de_tipo(FALSO)) == [
        'falta "from __future__ import annotations"',
        "Publica.__init__ está sem tipo em: valor, retorno",
        "Publica.ler está sem tipo em: partes, extras",
        "solta está sem tipo em: b, retorno",
    ]
    plantar(monkeypatch, test_tipos, '"""Só a versão."""\n__version__ = "3.0.0"\n')
    assert test_tipos.faltas_de_tipo(FALSO) == []


TERMINAL = """
import sys as s
import builtins
import traceback
from sys import stderr as erro
from pprint import pprint
def f(processo):
    s.stdout.write("x")
    builtins.print("x")
    getattr(s, "__stderr__").write("x")
    list(map(print, []))
    traceback.print_exc()
    return processo.stdout, self.stderr, print_exc
"""


def test_saida_no_terminal_por_apelido_e_por_referencia_e_acusada() -> None:
    """sys com apelido, builtins.print, getattr, print passado adiante e traceback.print_exc são acusados."""
    assert usos_na_arvore(ast.parse(TERMINAL)) == [
        (5, "importa stderr para escrever no terminal"),
        (6, "importa pprint para escrever no terminal"),
        (8, "usa sys.stdout"),
        (9, "usa builtins.print"),
        (10, 'usa getattr(sys, "__stderr__")'),
        (11, "usa print como valor"),
        (12, "usa traceback.print_exc (escreve em sys.stderr)"),
    ]


def test_saida_de_subprocesso_nao_e_confundida_com_terminal() -> None:
    """processo.stdout e self.stderr não são sys.stdout: não podem ser acusados."""
    codigo = "import sys\ndef f(feito):\n    return feito.stdout + feito.stderr, sys.platform\n"
    assert usos_na_arvore(ast.parse(codigo)) == []


CAMADAS = """
import storio_archiver.p5.client as cliente
from storio_archiver import archive as arquivo
from ... import services
from ...scanner import catalog
from .. import loader
from . import irmao
import importlib
importlib.import_module("storio_archiver.sheets.reader")
__import__("storio_archiver.web")
importlib.import_module("...app.cli", __package__)
def tardio():
    from storio_archiver.app import cli
if TYPE_CHECKING:
    from storio_archiver.p5 import tracker
from storio_archiver.__main__ import main
"""


def test_camadas_com_apelido_relativo_dinamico_e_tardio(monkeypatch: pytest.MonkeyPatch) -> None:
    """Import com apelido, relativo, dinâmico, dentro de função e sob TYPE_CHECKING segue a tabela."""
    plantar(monkeypatch, test_camadas, CAMADAS)
    vistos = achados(test_camadas.fora_do_contrato(PACKAGE / "config" / "sub" / "plantado.py"))
    assert [texto.split(" (")[0] for texto in vistos] == [
        "'config' importa 'p5'",
        "'config' importa 'archive'",
        "'config' importa 'services'",
        "'config' importa 'scanner'",
        "'config' importa 'sheets'",
        "'config' importa 'web'",
        "'config' importa 'app'",
        "'config' importa 'app'",
        "'config' importa 'p5'",
        "importa o __main__ do pacote",
    ]


def test_modulo_solto_na_raiz_nao_vira_atalho_entre_camadas(monkeypatch: pytest.MonkeyPatch) -> None:
    """Módulo solto na raiz do pacote só usa a biblioteca padrão; o __main__ é livre."""
    plantar(monkeypatch, test_camadas, "import requests\nfrom storio_archiver.p5 import client\n")
    solto = PACKAGE / "atalho.py"
    assert achados(test_camadas.fora_do_contrato(solto)) == [
        "'storio_archiver' importa 'p5' (pode: só a biblioteca padrão)"
    ]
    with pytest.raises(AssertionError, match="requests"):
        test_camadas.test_core_so_usa_biblioteca_padrao(solto)
    assert test_camadas.fora_do_contrato(PACKAGE / "__main__.py") == []
    test_camadas.test_core_so_usa_biblioteca_padrao(PACKAGE / "__main__.py")


def test_estilo_e_script_inline_em_template() -> None:
    """style= depois de marca do Jinja, on...=, javascript: e <script> sem src são acusados."""
    html = (
        '<div {% if a %}style="x"{% endif %}>\n<a onclick="f()">\n<a href="javascript:f()">\n'
        '<p class="{{ "a" if x > 1 }}" STYLE = "y">\n<script data-src="x"></script>\n<style>\n'
    )
    assert [numero for numero, _ in inline_no_html(html)] == [1, 2, 3, 4, 5, 6]
    limpo = (
        '<p data-style="x" class="a">style= e onclick= no texto</p>\n{# <style> #}\n'
        '{% set only = "x" %}<form action="/x"><script type="module" src="{{ url }}"></script>\n'
    )
    assert inline_no_html(limpo) == []


def test_import_antes_da_ordem_das_camadas_e_acusado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No app.css, um @import antes de '@layer ...;' deixaria a ordem das camadas por conta dos imports."""
    ordem = "@layer reset, tokens, base, layout, components, utilities;\n"
    (tmp_path / "base.css").write_text("a { top: 0; }\n", encoding="utf-8")
    app = tmp_path / "app.css"
    monkeypatch.setattr(test_css_camadas, "CSS_DIR", tmp_path)
    monkeypatch.setattr(test_css_camadas, "APP_CSS", app)
    monkeypatch.setattr(test_css_camadas, "local", lambda path, linha=0: f"{path.name}:{linha}")
    app.write_text(ordem + '@import url("base.css") layer(base);\n', encoding="utf-8")
    test_css_camadas.test_app_css_so_tem_layer_e_import()
    app.write_text('@import url("base.css") layer(base);\n' + ordem, encoding="utf-8")
    with pytest.raises(AssertionError, match="@import antes"):
        test_css_camadas.test_app_css_so_tem_layer_e_import()


def test_versao_com_anotacao_de_tipo_e_lida() -> None:
    """__version__ é achado com e sem anotação; versão montada por expressão não vale."""
    assert versao_na_arvore(ast.parse('__version__: str = "3.0.0a1"\n')) == "3.0.0a1"
    assert versao_na_arvore(ast.parse('"""Doc."""\n__version__ = "3.0.0"\n')) == "3.0.0"
    assert versao_na_arvore(ast.parse('__version__ = ".".join(["3", "0"])\n')) == ""
    assert versao_final("3.0.0") and not versao_final("3.0.0.dev0") and not versao_final("3.0.0rc1")


def test_secao_do_changelog_nao_pega_itens_da_secao_seguinte() -> None:
    """Seção vazia continua vazia mesmo com itens depois; seção ausente é diferente de vazia."""
    vazio = "# Changelog\n\n## [Não lançado]\n\n### Adicionado\n\n## Sem versão\n\n- Item de outra seção.\n"
    assert itens_da_secao(vazio, "Não lançado") == []
    assert itens_da_secao("# Changelog\n\nCite `## [Não lançado]` no texto.\n", "Não lançado") is None
    cheio = (
        "## [Não lançado]\n\n### Corrigido\n\n- Um item.\n  continua\n\n## [3.0.0] - 2026-12-01\n\n- Outro.\n"
    )
    assert itens_da_secao(cheio, "Não lançado") == ["- Um item."]
    assert itens_da_secao(cheio, "3.0.0") == ["- Outro."]


def test_chave_privada_e_acusada_sem_mostrar_o_conteudo() -> None:
    """Cabeçalho PEM (qualquer tipo) e campo de conta de serviço são acusados só por arquivo:linha."""
    marca = b"-----BEGIN RSA PRIV" + b"ATE KEY-----"
    campo = b'{"private' + b'_key": "valor-sintetico"}'
    dados = b"linha comum\n" + marca + b"\n" + campo + b"\nchave_publica = 1\n"
    assert achados_no_conteudo("x.json", dados) == [
        "x.json:2: tem o cabeçalho de uma chave privada",
        "x.json:3: tem o campo de chave privada de uma conta de serviço",
    ]
    assert achados_no_conteudo("x.py", b"BEGIN PUBLIC KEY\nprivate_key_path = 1\n") == []
