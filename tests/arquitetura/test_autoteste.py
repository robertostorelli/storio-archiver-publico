"""Autoteste dos fiscais: cada verificador precisa acusar um erro plantado (fiscal mudo não protege)."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from . import test_camadas, test_docstrings, test_sem_aninhadas, test_sem_print
from ._comum import PACKAGE, ROOT, local
from .test_camadas import base_do_import
from .test_css_camadas import CAMADA_DO_IMPORT, IMPORT, fora_de_camada
from .test_limites import linhas_da_funcao
from .test_versao import PEP_440


def carregar_gerador() -> ModuleType:
    """Carrega scripts/gerar_indice.py como módulo, sem rodar o main."""
    spec = importlib.util.spec_from_file_location("gerar_indice", ROOT / "scripts" / "gerar_indice.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_css_acusa_regra_fora_de_camada() -> None:
    """O leitor de CSS precisa separar o que está em @layer do que está solto."""
    css = "@layer base { a { color: red; } @media (width > 1px) { b { top: 0; } } }\n.solta { top: 0; }\n"
    css += "@media print { .tambem { top: 0; } @layer base { .ok { top: 0; } } }\n@font-face { x: y; }\n"
    assert [regra for _, regra in fora_de_camada(css, 0, len(css))] == [".solta", ".tambem", "@font-face"]
    achado = IMPORT.search('@import url("components/botoes.css") layer(components);')
    assert achado is not None and achado.group("alvo") == "components/botoes.css"
    camada = CAMADA_DO_IMPORT.search(achado.group("resto"))
    assert camada is not None and camada.group(1) == "components"


def test_limite_nao_conta_o_docstring() -> None:
    """A contagem de linhas vai do def ao fim e desconta o docstring."""
    funcao = ast.parse('def f():\n    """Resumo.\n\n    Mais.\n    """\n    a = 1\n    return a\n').body[0]
    assert isinstance(funcao, ast.FunctionDef)
    assert linhas_da_funcao(funcao) == 3


def test_import_relativo_e_resolvido() -> None:
    """Um import relativo precisa virar o nome completo do módulo para a regra de camadas valer."""
    arvore = ast.parse("from ..p5 import client\nfrom . import pages\nfrom .x import y\n")
    de_modulo = [base_do_import(n, PACKAGE / "web" / "routes" / "api.py") for n in arvore.body]  # type: ignore[arg-type]
    de_pacote = [base_do_import(n, PACKAGE / "web" / "__init__.py") for n in arvore.body]  # type: ignore[arg-type]
    assert de_modulo == [
        "storio_archiver.web.p5",
        "storio_archiver.web.routes",
        "storio_archiver.web.routes.x",
    ]
    assert de_pacote == ["storio_archiver.p5", "storio_archiver.web", "storio_archiver.web.x"]


def test_pep_440_aceita_e_recusa() -> None:
    """A expressão de versão aceita as formas do PEP 440 e recusa as outras."""
    aceitas = ("3.0.0", "3.0.0.dev0", "3.0.0a1", "3.0.0b1", "3.0.0rc1", "3.0.0.post1")
    recusadas = ("", "3.0.0-alfa", "v3", "3.0.0 dev", "três")
    assert all(PEP_440.fullmatch(v) for v in aceitas)
    assert not any(PEP_440.fullmatch(v) for v in recusadas)


def test_gerador_le_rotas_javascript_e_codigos(tmp_path: Path) -> None:
    """O gerador do índice precisa achar rotas por decorador, funções JS com resumo e códigos de log."""
    gerador = carregar_gerador()
    rotas = gerador.routes_of(
        ast.parse(
            'r = APIRouter(prefix="/api")\nL = "/entrar"\n@r.get("/x")\ndef a():\n    """Lê x."""\n'
            '@r.api_route(L, methods=["GET", "POST"])\nasync def b():\n    """Entra."""\n'
        ),
        "m",
    )
    assert sorted(rotas) == [("GET", "/api/x", "m.a", "Lê x."), ("GET, POST", "/api/entrar", "m.b", "Entra.")]
    js = tmp_path / "app.js"
    js.write_text(
        "/** Liga o SSE. */\nfunction ligar(url) {\n  const dentro = () => {};\n}\n\n/**\n * Mostra.\n"
        " * @param {object} e\n */\nconst mostrar = (e) => {};\n// solto\nasync function semResumo() {}\n"
        "const x = (1 + 2);\nexport class Cliente {\n  /** @param {object} o */\n  constructor(o) {\n"
        "    if (o) {\n    }\n  }\n\n  /** Abre. */\n  async abrir() {\n  }\n}\n",
        encoding="utf-8",
    )
    vazio = gerador.SEM_RESUMO
    assert gerador.js_functions(js) == [
        ("ligar", "Liga o SSE."),
        ("mostrar", "Mostra."),
        ("semResumo", vazio),
        ("Cliente", vazio),
        ("Cliente.constructor", vazio),
        ("Cliente.abrir", "Abre."),
    ]
    codigos = gerador.log_codes(
        ast.parse('CODES = {"A-B": _info("INFO", "Abriu.", "Opened."), "C": "Só texto."}')
    )
    assert codigos == [("A-B", "INFO", "Abriu."), ("C", "", "Só texto.")]


CODIGO_RUIM = (
    "import sys\n"
    "import requests\n"
    "from storio_archiver.p5 import client\n"
    "from storio_archiver import web\n"
    "class SemResumo:\n"
    "    def metodo(self) -> None:\n"
    "        ...\n"
    "def fora() -> None:\n"
    '    """Tem resumo."""\n'
    "    def dentro() -> None:\n"
    '        """Também tem."""\n'
    "    print('oi')\n"
    "    sys.stderr.write('x')\n"
)


def test_fiscais_de_codigo_acusam_erros_plantados(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resumo ausente, função aninhada, print e import fora da camada precisam ser acusados."""
    falso = PACKAGE / "core" / "plantado.py"
    for modulo in (test_docstrings, test_sem_aninhadas, test_sem_print, test_camadas):
        monkeypatch.setattr(modulo, "tree", lambda _path: ast.parse(CODIGO_RUIM))
    sem = test_docstrings.sem_resumo(falso)
    assert [item.split(": ", 1)[1] for item in sem] == [
        "o módulo não tem resumo",
        "a classe SemResumo não tem resumo",
        "a função SemResumo.metodo não tem resumo",
    ]
    assert test_sem_aninhadas.aninhadas(falso) == [f"{local(falso, 10)}: dentro está dentro de fora"]
    assert [item.split(": ", 1)[1] for item in test_sem_print.usos_de_terminal(falso)] == [
        "chama print(...)",
        "usa sys.stderr",
    ]
    camadas = [item.split(": ", 1)[1] for item in test_camadas.fora_do_contrato(falso)]
    assert camadas == [
        "'core' importa 'p5' (pode: core)",
        "'core' importa 'web' (pode: core)",
    ]
    terceiros = test_camadas.fora_da_biblioteca_padrao(falso)
    assert [item.split(": ", 1)[1] for item in terceiros] == [
        "importa 'requests', que não é da biblioteca padrão"
    ]
