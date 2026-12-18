"""Códigos dos textos de estado: o português volta igual, todo texto dos serviços e do scanner tem modelo."""

from __future__ import annotations

import ast
import string
from pathlib import Path
from types import SimpleNamespace

import pytest

from storio_archiver.archive.flow import mode_label
from storio_archiver.scanner import catalog as scanner_catalog
from storio_archiver.scanner import export, summary
from storio_archiver.services import flow_texts as ft
from storio_archiver.services import monitor_service, text_codes
from storio_archiver.services.flow_reducers import inferred_text
from storio_archiver.services.settings_texts import ssh_text
from storio_archiver.services.state import FlowState, flow_to_dict

SCANNER = Path(text_codes.__file__).resolve().parents[1] / "scanner"
SAMPLE = {"error": "falhou: x", "message": "sem rede", "name": "PROJETO_B", "action": "Teste"}


def fields_of(text: str) -> list[str]:
    """Lista os campos {nome} de um modelo, na ordem."""
    return [name for _lit, name, _spec, _conv in string.Formatter().parse(text) if name]


def sample(template: str) -> str:
    """Preenche um modelo com valores de exemplo (números para os campos numéricos)."""
    return template.format(**{name: SAMPLE.get(name, "7") for name in fields_of(template)})


def field_of(code: str) -> str:
    """Devolve o primeiro campo cujos candidatos trazem o código."""
    return next(field for field, codes in text_codes.FIELDS.items() if code in codes)


@pytest.mark.parametrize("code", sorted(text_codes.TEMPLATES))
def test_cada_codigo_volta_o_texto_exato(code: str) -> None:
    """render_pt(match(campo, texto)) devolve o texto, e o código achado é o do modelo."""
    text = sample(text_codes.TEMPLATES[code])
    segments = text_codes.match(field_of(code), text)
    assert segments and segments[0][0] == code, (code, segments)
    assert text_codes.render_pt(segments) == text


def test_todo_codigo_esta_em_algum_campo_e_tem_nome_valido() -> None:
    """Nenhum código fica fora de FIELDS; nomes só com minúsculas, ponto e sublinhado."""
    listed = {code for codes in text_codes.FIELDS.values() for code in codes}
    assert listed == set(text_codes.TEMPLATES)
    for code in text_codes.TEMPLATES:
        assert code.split(".")[0] in ("flow", "scan", "settings", "connection", "monitor", "schedule"), code
        assert all(part.replace("_", "").isalpha() and part.islower() for part in code.split(".")), code


def produced_texts() -> list[tuple[str, str]]:
    """Os textos que os redutores e montadores dos serviços produzem, com o campo de cada um."""
    record = {"is_p5_indexed": True, "in_sheet": True, "selected": True}
    on = SimpleNamespace(use_ssh=True, ssh_user="operador", ssh_host="192.0.2.1")
    off = SimpleNamespace(use_ssh=False, ssh_user="", ssh_host="")
    idle = flow_to_dict(FlowState())
    texts = [(f"flow.{key}", idle[key]) for key in ("item_title", "status_text", "eta_text")]
    texts += [
        ("flow.mode_label", mode_label(*flags)) for flags in ((False, False), (True, False), (True, True))
    ]
    texts += [("flow.inferred_text", inferred_text(({"index": 1, "path": "Y:\\A\\B", "job_id": "9"},) * 2))]
    texts += [
        ("flow.status_text", text.format(start="21:00", end="06:00", now="14:05"))
        for text in ft.WAIT_TEXTS.values()
    ]
    texts += [("flow.size_text", ft.SIZE_TEXT.format(size="1.2 GB", files=3))]
    texts += [("scan.status_text", summary.summary_text([record, {}]))]
    texts += [
        ("scan.status_text", summary.scan_error_text("x")),
        ("scan.status_text", summary.insert_done_text(3)),
    ]
    texts += [
        ("scan.status_text", summary.insert_failed_text("y")),
        ("scan.selection_text", summary.selection_text([record])),
    ]
    texts += [
        ("scan.export_text", export.export_description([record])),
        ("scan.export_text", export.export_description([{}])),
    ]
    texts += [("settings.ssh_text", ssh_text(on)), ("connection.text", ssh_text(off))]
    texts += [("connection.action", scanner_catalog.action_text(4))]
    texts += [
        ("monitor.job_text", monitor_service.job_text("", {})),
        ("monitor.activity_text", monitor_service.activity_text("", "")),
    ]
    job = {"status": "running", "progress_pct": 12, "throughput_mb": 80}
    texts += [("monitor.job_text", monitor_service.job_text("10234", job))]
    texts += [("monitor.activity_text", monitor_service.activity_text("14:05:09", "OK"))]
    return texts


@pytest.mark.parametrize(("field", "text"), produced_texts())
def test_textos_dos_servicos_casam(field: str, text: str) -> None:
    """Cada texto que os serviços montam tem código e volta igual em português."""
    segments = text_codes.match(field, text)
    assert segments, (field, text)
    assert text_codes.render_pt(segments) == text


def fstring_sample(node: ast.JoinedStr) -> str:
    """Monta o texto de exemplo de uma f-string do scanner (action_text vira o texto de verdade)."""
    out = []
    for value in node.values:
        if isinstance(value, ast.Constant):
            out.append(str(value.value))
            continue
        call = value.value if isinstance(value, ast.FormattedValue) else None
        if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "action_text":
            out.append(scanner_catalog.action_text(7))
        else:
            out.append("7")
    return "".join(out)


def progress_texts() -> list[str]:
    """Lê o código-fonte de scanner/ e devolve o texto de cada aviso de progresso (literal ou f-string)."""
    found: list[str] = []
    for path in sorted(SCANNER.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", "") or getattr(node.func, "id", "")
            if name in ("_progress", "progress_callback") and len(node.args) == 3:
                found.append(_literal(node.args[2], path))
    return [text for text in found if text]


def _literal(arg: ast.expr, path: Path) -> str:
    """Texto de exemplo do argumento: literal, f-string ou a variável msg da mesma função."""
    if isinstance(arg, ast.Constant):
        return str(arg.value)
    if isinstance(arg, ast.JoinedStr):
        return fstring_sample(arg)
    if isinstance(arg, ast.Name):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        values = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == arg.id
            and isinstance(node.value, ast.JoinedStr)
        ]
        return "\n".join(fstring_sample(value) for value in values)
    return ""


def test_todo_texto_de_progresso_do_scanner_tem_modelo() -> None:
    """Cada aviso de progresso escrito em scanner/ (lido do código-fonte) casa com um modelo da varredura."""
    texts = [line for text in progress_texts() for line in text.split("\n")]
    assert len(texts) >= 5
    for text in texts:
        assert text_codes.match("scan.status_text", text), text


def action_texts() -> list[str]:
    """Lê o código-fonte de p5/ e devolve o texto de exemplo de cada set_action (literal ou f-string)."""
    found: list[str] = []
    for path in sorted((SCANNER.parent / "p5").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "set_action" and node.args:
                arg = node.args[0]
                found.append(fstring_sample(arg) if isinstance(arg, ast.JoinedStr) else _constant(arg, path))
    return [text for text in found if text]


def _constant(arg: ast.expr, path: Path) -> str:
    """Valor de um literal ou de uma constante de módulo (NOME = "...") do mesmo arquivo."""
    if isinstance(arg, ast.Constant):
        return str(arg.value)
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        alvo = node.targets[0] if isinstance(node, ast.Assign) else None
        if isinstance(alvo, ast.Name) and isinstance(arg, ast.Name) and alvo.id == arg.id:
            return str(getattr(node.value, "value", ""))
    return ""


def test_toda_acao_do_p5_tem_modelo() -> None:
    """Cada ação que o p5/ escreve no tracker (lida do código-fonte) tem modelo na conexão e no Monitor."""
    texts = action_texts()
    assert len(texts) >= 3
    for text in texts:
        assert text_codes.match("connection.action", text), text
        assert (
            text_codes.match("monitor.action_text", "Ação: " + text)[0][0] != "monitor.action_text.other"
        ), text


def test_texto_desconhecido_nao_tem_codigo() -> None:
    """Texto sem modelo, campo desconhecido e valor que não é texto devolvem lista vazia."""
    assert text_codes.match("flow.status_text", "Qualquer coisa") == []
    assert text_codes.match("flow.eta_text", "05:12") == []
    assert text_codes.match("flow.size_text", ft.SIZE_IDLE) == []
    assert text_codes.match("campo.que.nao.existe", ft.STATUS_IDLE) == []
    assert text_codes.match("flow.status_text", "") == []
    assert text_codes.match("flow.inferred_text", "Item 1: A (job 9)\nlinha torta") == []


def test_describe_da_parte() -> None:
    """describe devolve [código, parâmetros] por campo que casa, com o caminho sem a parte."""
    flow = {
        "status_text": "Item 2 de 5 sendo processado...",
        "result": {"title": ft.TITLE_SUCCESS, "text": "?"},
    }
    assert text_codes.describe("flow", flow) == {
        "status_text": [["flow.status_text.item", {"index": "2", "total": "5"}]],
        "result.title": [["flow.result.title.success", {}]],
    }
    assert text_codes.describe("scan", {}) == {}


def test_campo_repetido_no_modelo_precisa_do_mesmo_valor() -> None:
    """No modelo com {start} duas vezes, as duas partes do texto precisam ser iguais."""
    text = ft.WAIT_TEXTS[ft.WAIT_OUTSIDE]
    assert text_codes.match("flow.waiting.text", text.format(start="21:00", end="06:00", now="1"))
    assert not text_codes.match(
        "flow.waiting.text", "Fora da janela de gravação (21:00 às 06:00). Aguardando início às 22:00... (1)"
    )
