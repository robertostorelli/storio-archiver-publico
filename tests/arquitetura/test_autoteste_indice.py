"""Autoteste do gerador do índice: nada fica de fora, o texto sai legível e o --check acusa atraso."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from .test_autoteste import carregar_gerador

CONDICIONAIS = '''"""Módulo com definições dentro de blocos."""
import sys
if sys.platform == "win32":
    def travar() -> None:
        """Trava no Windows."""
else:
    def travar() -> None:
        """Trava no Unix."""
try:
    import fcntl
except ImportError:
    class SemTrava:
        """Usada onde não há fcntl."""
        if True:
            async def soltar(self) -> None:
                """Solta."""
def normal() -> None:
    """Fica no nível do módulo."""
    def interna() -> None:
        """Não entra no índice (e é proibida)."""
'''


def test_definicao_dentro_de_if_e_try_entra_no_indice() -> None:
    """Função e classe definidas dentro de if/else/try aparecem; função dentro de função, não."""
    gerador = carregar_gerador()
    nomes = [nome for nome, _, _ in gerador.iter_entries(ast.parse(CONDICIONAIS).body)]
    assert nomes == ["travar", "travar", "SemTrava", "SemTrava.soltar", "normal"]


def test_texto_do_resumo_nao_vira_html_nem_negrito() -> None:
    """<tag>, * e __x__ do resumo são escapados fora de `código`; o que está entre crases fica como é."""
    gerador = carregar_gerador()
    assert gerador.cell("Abre o <dialog> e lê `<boot_id>:<seq>` | fim") == (
        "Abre o &lt;dialog&gt; e lê `<boot_id>:<seq>` \\| fim"
    )
    assert gerador.cell('Troca por "***" quando __str__ falha em path_map_x') == (
        'Troca por "\\*\\*\\*" quando \\_\\_str\\_\\_ falha em path_map_x'
    )
    secao = gerador.module_section(Path("/r/src/p/m.py"), Path("/r/src/p"), ast.parse('"""Lê <area>."""\n'))
    assert secao[2] == "Lê &lt;area&gt;."


def test_rota_com_caminho_importado_nao_some() -> None:
    """Rota cujo caminho vem de outro módulo aparece com o nome entre chaves, em vez de sumir do índice."""
    gerador = carregar_gerador()
    codigo = (
        "from .caminhos import LOGIN\nimport caminhos\n"
        '@router.get(LOGIN)\ndef a():\n    """Entra."""\n'
        '@router.post(caminhos.SAIR)\ndef b():\n    """Sai."""\n'
        '@router.get()\ndef c():\n    """Sem caminho não é rota."""\n'
        '@lru_cache(maxsize=1)\ndef d():\n    """Decorador comum não é rota."""\n'
    )
    assert gerador.routes_of(ast.parse(codigo), "m") == [
        ("GET", "{LOGIN}", "m.a", "Entra."),
        ("POST", "{caminhos.SAIR}", "m.b", "Sai."),
    ]


def test_metodo_javascript_com_parenteses_no_parametro_entra(tmp_path: Path) -> None:
    """Método cujo parâmetro tem valor padrão com parênteses aparece; chamada dentro do método, não."""
    gerador = carregar_gerador()
    js = tmp_path / "x.js"
    js.write_text(
        "class Painel {\n  /** Abre o painel. */\n  abrir(quando = Date.now(), { a = f() } = {}) {\n"
        "    lista.forEach(function (item) {\n    });\n    if (a) {\n    }\n  }\n\n"
        "  static async *ler(fonte) {\n  }\n}\n\nfunction solta() {\n  rodar(() => {\n  });\n}\n",
        encoding="utf-8",
    )
    assert gerador.js_functions(js) == [
        ("Painel", gerador.SEM_RESUMO),
        ("Painel.abrir", "Abre o painel."),
        ("Painel.ler", gerador.SEM_RESUMO),
        ("solta", gerador.SEM_RESUMO),
    ]


PACOTE_PLANTADO = {
    "__init__.py": '"""Pacote."""\n',
    "zeta.py": '"""Último módulo."""\ndef z(a: int = 1) -> str:\n    """Faz z."""\n',
    "alfa.py": '"""Primeiro."""\nclass A:\n    """Classe A."""\n    def m(self) -> None:\n        ...\n',
    "web/__init__.py": '"""Web."""\n',
    "web/rotas.py": (
        '"""Rotas."""\n@router.get("/b")\ndef b():\n    """B."""\n@router.get("/a")\ndef a():\n    """A."""\n'
    ),
}


def plantar_pacote(raiz: Path, ordem: list[str]) -> Path:
    """Cria um pacote pequeno, gravando os módulos na ordem pedida; devolve a pasta do pacote."""
    pacote = raiz / "src" / "storio_archiver"
    (pacote / "web").mkdir(parents=True)
    for nome in ordem:
        (pacote / nome).write_text(PACOTE_PLANTADO[nome], encoding="utf-8")
    return pacote


def test_indice_e_deterministico_e_em_ordem_alfabetica(tmp_path: Path) -> None:
    """A mesma árvore de arquivos dá o mesmo texto, seja qual for a ordem em que os arquivos nasceram."""
    gerador = carregar_gerador()
    nomes = ["zeta.py", "web/rotas.py", "__init__.py", "alfa.py", "web/__init__.py"]
    um = gerador.build_index(plantar_pacote(tmp_path / "um", nomes))
    outro = gerador.build_index(plantar_pacote(tmp_path / "outro", sorted(nomes)))
    assert um == outro == gerador.build_index(tmp_path / "um" / "src" / "storio_archiver")
    titulos = [linha for linha in um.splitlines() if linha.startswith("### ")]
    assert titulos == [
        "### `storio_archiver`",
        "### `storio_archiver.alfa`",
        "### `storio_archiver.web`",
        "### `storio_archiver.web.rotas`",
        "### `storio_archiver.zeta`",
    ]
    assert um.index("| `GET` | `/a` |") < um.index("| `GET` | `/b` |")
    assert "| `A.m` | `def m(self) -> None` | (sem resumo) |" in um
    assert "Arquivo gerado" in um and "python scripts/gerar_indice.py" in um
    assert um.endswith("\n") and not um.endswith("\n\n")


def test_check_acusa_indice_atrasado(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--check devolve 1 e mostra o diff quando o arquivo está atrasado ou não existe; em dia, devolve 0."""
    gerador = carregar_gerador()
    saida = tmp_path / "indice.md"
    assert gerador.check("linha nova\n", saida) == 1
    saida.write_text("linha velha\n", encoding="utf-8")
    assert gerador.check("linha nova\n", saida) == 1
    mostrado = capsys.readouterr()
    assert "-linha velha" in mostrado.out and "+linha nova" in mostrado.out
    assert "python scripts/gerar_indice.py" in mostrado.err
    assert saida.read_text(encoding="utf-8") == "linha velha\n"
    saida.write_text("linha nova\n", encoding="utf-8")
    assert gerador.check("linha nova\n", saida) == 0


def test_main_com_check_nao_grava(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """main(["--check"]) sai com 1 diante de um índice atrasado e deixa o arquivo como estava."""
    gerador = carregar_gerador()
    saida = tmp_path / "indice.md"
    saida.write_text("atrasado\n", encoding="utf-8")
    monkeypatch.setattr(gerador, "OUTPUT", saida)
    assert gerador.main(["--check"]) == 1
    assert saida.read_text(encoding="utf-8") == "atrasado\n"


def test_eventos_publicados_e_do_fluxo_entram() -> None:
    """O gerador acha `.publish(tipo, dados, tópico)` com nome importado e a tupla EVENT_TYPES do fluxo."""
    gerador = carregar_gerador()
    modulos = {
        "p.core.events": ast.parse('TOPIC_LOG = "log"\n'),
        "p.svc": ast.parse(
            'from p.core.events import TOPIC_LOG\nKIND = "SCAN"\n'
            "def f(bus):\n    bus.publish(KIND, {})\n    bus.publish('LINHA', {}, TOPIC_LOG)\n"
            "    bus.publish('X', topic='tick')\n    self.publish()\n"
        ),
        "p.archive.events": ast.parse('A = "START"\nB = "FINISHED"\nEVENT_TYPES = (A, B)\n'),
    }
    assert gerador.events_part.__module__ == "indice_extras"
    linhas = "\n".join(gerador.events_part(modulos))
    assert "| `SCAN` | `state` | `p.svc` |" in linhas and "| `LINHA` | `log` | `p.svc` |" in linhas
    assert "| `X` | `tick` | `p.svc` |" in linhas
    assert "| `START` | `p.archive.events` |" in linhas and "| `FINISHED` | `p.archive.events` |" in linhas


def test_indice_real_cobre_rotas_javascript_eventos_e_todos_os_codigos() -> None:
    """O índice gerado tem as quatro seções extras e todos os códigos, inclusive os de logs/codes_*.py."""
    indice = Path(__file__).resolve().parents[2] / "docs" / "indice-de-funcoes.md"
    texto = indice.read_text(encoding="utf-8")
    for secao in ("## Rotas web", "## Funções JavaScript", "## Eventos", "## Códigos de log"):
        assert secao in texto, secao
    assert "| `GET` | `/ajuda` |" in texto and "| `FLOW` | `state` |" in texto
    codigos = texto.split("## Códigos de log", 1)[1]
    assert "`SVC-CONFIG-LOG-REVERT`" in codigos and "`APP-INSTANCE-BUSY`" in codigos
