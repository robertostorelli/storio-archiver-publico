"""Regras de código do contrato aplicadas à web: resumo de uma linha, tamanho, sem aninhar, sem print."""

from __future__ import annotations

import ast
import importlib
import re
import sys
import threading
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
MAX_FUNCTION_LINES = 45
MAX_FILE_LINES = 320
ALLOWED_LAYERS = ("core", "config", "logs", "services", "web")
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def modules() -> list[tuple[Path, ast.Module, str]]:
    """Lê e analisa cada módulo Python da web."""
    found = []
    for path in sorted(WEB.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        found.append((path, ast.parse(source), source))
    return found


def test_resumo_de_uma_linha_em_tudo() -> None:
    """Módulo, classe, função e método têm docstring de uma linha."""
    problems = []
    for path, tree, _source in modules():
        nodes = [tree, *[n for n in ast.walk(tree) if isinstance(n, (*DEFS, ast.ClassDef))]]
        for node in nodes:
            doc = ast.get_docstring(node)
            name = getattr(node, "name", "módulo")
            if not doc or "\n" in doc.strip():
                problems.append(f"{path.name}: {name}")
    assert problems == []


def test_limites_de_tamanho_e_sem_funcao_aninhada() -> None:
    """Função com até 45 linhas, arquivo com até 320 e nenhuma função dentro de outra."""
    problems = []
    for path, tree, source in modules():
        if len(source.splitlines()) > MAX_FILE_LINES:
            problems.append(f"{path.name}: arquivo longo")
        for node in ast.walk(tree):
            if not isinstance(node, DEFS):
                continue
            if node.end_lineno - node.lineno + 1 > MAX_FUNCTION_LINES:
                problems.append(f"{path.name}: {node.name} longa")
            inner = [n for n in ast.walk(node) if n is not node and isinstance(n, DEFS)]
            problems.extend(f"{path.name}: {n.name} aninhada em {node.name}" for n in inner)
    assert problems == []


def test_tipos_anotados_e_future_annotations() -> None:
    """Toda assinatura é anotada e todo módulo com código começa com o import do futuro."""
    problems = []
    for path, tree, source in modules():
        if len(tree.body) > 1 and "from __future__ import annotations" not in source:
            problems.append(f"{path.name}: sem from __future__")
        for node in ast.walk(tree):
            if not isinstance(node, DEFS):
                continue
            args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
            missing = [a.arg for a in args if a.annotation is None and a.arg not in ("self", "cls")]
            if missing or node.returns is None:
                problems.append(f"{path.name}: {node.name} {missing}")
    assert problems == []


def test_sem_print_e_sem_stdout() -> None:
    """A web nunca escreve no terminal: usa o log."""
    for path, _tree, source in modules():
        assert not re.search(r"\bprint\(|sys\.stdout|sys\.stderr", source), path.name


def test_web_so_importa_as_camadas_permitidas() -> None:
    """A web fala com core, config, logs e services; nunca direto com p5, sheets, scanner ou archive."""
    for path, tree, _source in modules():
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            for name in names:
                if name.startswith("storio_archiver."):
                    assert name.split(".")[1] in ALLOWED_LAYERS, f"{path.name}: {name}"


def test_importar_a_web_nao_faz_nada() -> None:
    """Importar os módulos da web não cria thread nem depende de arquivo aberto."""
    before = threading.active_count()
    for path, _tree, _source in modules():
        relative = path.relative_to(WEB.parents[1]).with_suffix("")
        name = ".".join(relative.parts).removesuffix(".__init__")
        sys.modules.pop(name, None)
        importlib.import_module(name)
    assert threading.active_count() == before


def test_javascript_sem_atalhos_perigosos() -> None:
    """O JS é módulo ES, sem biblioteca, sem innerHTML, eval ou escrita de HTML."""
    for path in sorted((WEB / "static" / "js").glob("*.js")):
        source = path.read_text(encoding="utf-8")
        assert not re.search(
            r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function", source
        )
        assert "http://" not in source and "https://" not in source, path.name
    live = (WEB / "static" / "js" / "vivo.js").read_text(encoding="utf-8")
    events = (WEB / "static" / "js" / "eventos.js").read_text(encoding="utf-8")
    assert re.search(r"import \{ ClienteEventos(, \w+)* \} from './eventos\.js';", live)
    assert "/api/events/stream" in events and "/api/state" in events and "CONSULTA_MS = 1500" in events
    assert "OCULTA_MS = 60000" in events and "visibilitychange" in events


def test_javascript_do_m2_tem_os_modulos_do_contrato() -> None:
    """Cada arquivo do item 7.10 existe e exporta as funções escritas no contrato."""
    expected = {
        "vivo.js": (
            "export function aplicarRetrato(",
            "export function lerCaminho(",
            "export function ligarAoVivo(",
        ),
        "formularios.js": (
            "export function confirmarEnvio(",
            "export function enviarAoMudar(",
            "export function mascararHorario(",
        ),
        "area.js": (
            "export async function copiarTexto(",
            "export async function colarEm(",
            "export function iniciarCopiaECola(",
        ),
        "console.js": ("export function criarConsole(",),
        "gravacao.js": ("export function iniciarGravacao(",),
        "varredura.js": ("export function iniciarVarredura(",),
        "monitor.js": ("export function iniciarMonitor(",),
    }
    for name, exports in expected.items():
        source = (WEB / "static" / "js" / name).read_text(encoding="utf-8")
        for export in exports:
            assert export in source, f"{name}: {export}"
    app = (WEB / "static" / "js" / "app.js").read_text(encoding="utf-8")
    for module in ("area", "formularios", "gravacao", "monitor", "varredura", "vivo"):
        assert f"from './{module}.js';" in app, module
    assert "criarConsole" not in app


def test_javascript_do_m3_tem_os_modulos_do_contrato() -> None:
    """Os módulos novos do M3 existem com as exportações do contrato e entram onde o contrato diz."""
    expected = {
        "textos.js": (
            "export async function carregarTextos(url)",
            "export function textoDe(app, caminho, catalogo)",
            "export function formatar(modelo, args)",
            "export function descricaoDoCodigo(catalogo, codigo)",
            "export function formatarDataHora(iso, lang)",
        ),
        "anuncio.js": ("export function anunciar(raiz)",),
        "teclado.js": ("export function iniciarTeclado(raiz)",),
        "log.js": ("export function iniciarLog(",),
    }
    for name, exports in expected.items():
        source = (WEB / "static" / "js" / name).read_text(encoding="utf-8")
        for export in exports:
            assert export in source, f"{name}: {export}"
    live = (WEB / "static" / "js" / "vivo.js").read_text(encoding="utf-8")
    for module in ("anuncio", "textos"):
        assert f"from './{module}.js';" in live, module
    for attribute in ("'data-marca'", "'data-data-hora'", "data-traduz", "data-conexao", "textosUrl"):
        assert attribute in live + (WEB / "static" / "js" / "eventos.js").read_text(encoding="utf-8"), (
            attribute
        )
    app = (WEB / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "from './teclado.js';" in app and "iniciarTeclado(document)" in app
    keys = (WEB / "static" / "js" / "teclado.js").read_text(encoding="utf-8")
    assert "storio-archiver.atalhos" in keys and keys.count("try {") >= 2


def test_reset_limpa_a_tela_antes_de_buscar_o_estado() -> None:
    """No reset o cliente esvazia a fila e limpa o console na hora; o /api/state só reaplica o retrato."""
    events = (WEB / "static" / "js" / "eventos.js").read_text(encoding="utf-8")
    reset = events[
        events.index("async reiniciar(cursor)") : events.index("sessaoVencida(expirada = false) {")
    ]
    steps = [reset.index(step) for step in ("this.fila = [];", "this.aoLimpar();", "fetch('/api/state'")]
    assert steps == sorted(steps)
    live = (WEB / "static" / "js" / "vivo.js").read_text(encoding="utf-8")
    assert "aoLimpar: () => aoLimpar?.()," in live
    after_state = live[
        live.index("const reiniciar = (estado) => {") : live.index("const cliente = new ClienteEventos(")
    ]
    assert "aoLimpar" not in after_state and "window.location.reload();" in after_state
    recording = (WEB / "static" / "js" / "gravacao.js").read_text(encoding="utf-8")
    assert "aoLimpar: () => consoleDeLog?.limpar()," in recording


def test_sessao_expirada_leva_para_a_entrada_com_aviso() -> None:
    """Um 401 com "expired" leva para /entrar?expirou=1; sem ele, para /entrar."""
    for name in ("eventos.js", "monitor.js"):
        source = (WEB / "static" / "js" / name).read_text(encoding="utf-8")
        assert "'/entrar?expirou=1'" in source and "'/entrar'" in source and ".expired" in source, name
