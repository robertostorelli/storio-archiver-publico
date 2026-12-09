"""Serviço de varredura: inclusão na planilha (gui.py:743-772 e 1111-1135) e concorrência (área B)."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import pytest
from scan_service_support import WAIT, Kit, make_kit, make_runtime

from storio_archiver.services import scan_state

TEXTO_SUCESSO = (
    "Sucesso! {count} pasta(s) foram adicionadas à planilha com status 'AutoLogagem'.\n\n"
    "O fluxo de gravação automática já pode iniciar o arquivamento dessas pastas!"
)


def pronto(root: Path) -> Kit:
    """Devolve o serviço com uma varredura concluída (4 linhas, a primeira marcada)."""
    kit = make_kit(root)
    kit.scan()
    kit.seen.clear()
    kit.factories.log.clear()
    return kit


def em_paralelo(quantas: int, acao) -> list[str]:  # noqa: ANN001
    """Solta `quantas` threads ao mesmo tempo na mesma ação e devolve os códigos."""
    barreira = threading.Barrier(quantas)
    codigos: list[str] = []

    def uma() -> None:
        barreira.wait(WAIT)
        codigos.append(acao())

    threads = [threading.Thread(target=uma) for _ in range(quantas)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT)
    return codigos


def test_inclusao_publica_insert_complete(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = pronto(tmp_path)
    assert kit.service.toggle(3, kit.rev()) == "ok"  # ALFA e delta marcadas
    kit.seen.clear()
    rev = kit.rev()
    registros = kit.factories.scripted.records
    with caplog.at_level(logging.DEBUG, logger="storio.archiver.services"):
        assert kit.service.insert_selected(rev, origin="janela") == "started"
        assert kit.service.join(WAIT) is True

    assert kit.seen.names() == ["INSERT_STARTED", "INSERT_COMPLETE"]
    inicio = kit.seen.last("INSERT_STARTED")
    assert "insert" not in inicio
    assert (inicio["scan"]["busy"], inicio["scan"]["inserting"]) == (True, True)
    assert inicio["scan"]["status_text"] == "Inserindo 2 linhas na planilha..."
    assert inicio["scan"]["can_insert"] is False and inicio["scan"]["rev"] == rev
    fim = kit.seen.last("INSERT_COMPLETE")
    assert fim["insert"] == {"success": True, "count": 2, "msg": "2 linhas adicionadas."}
    assert list(fim["insert"]) == ["success", "count", "msg"]  # as três chaves do legado
    assert (fim["scan"]["busy"], fim["scan"]["inserting"]) == (False, False)  # já com a marca solta
    assert fim["scan"] == kit.service.snapshot() and fim["scan"]["rev"] == rev + 1

    retrato = kit.service.snapshot()
    assert retrato["notice"] == {
        "level": "ok",
        "title": "AutoLogagem concluída",
        "text": TEXTO_SUCESSO.format(count=2),
    }
    assert retrato["status_text"] == "2 linhas inseridas com status AutoLogagem com sucesso."
    # Atualização otimista (gui.py:1126-1132): as incluídas constam na planilha e ficam desmarcadas.
    linhas = kit.service.rows()
    assert [linha["cells"][2] for linha in linhas] == [
        "AutoLogagem",
        "Concluido",
        "Não Cadastrado",
        "AutoLogagem",
    ]
    assert retrato["selected"] == 0 and retrato["can_insert"] is False
    assert retrato["counts"]["in_sheet"] == 3 and registros[0]["in_sheet"] is True
    # Foram os MESMOS registros marcados no aceite, uma chamada só, na thread da inclusão, sem OAuth.
    entregues = kit.sheet.appended()
    assert len(entregues) == 1 and len(entregues[0]) == 2
    assert entregues[0][0] is registros[0] and entregues[0][1] is registros[3]
    assert kit.sheet.threads == ["storio-varredura", "storio-inclusao"]
    assert kit.factories.made("reader") == [("reader", False, "Fila")]
    codigos = [getattr(registro, "code", "") for registro in caplog.records]
    assert codigos.count("SVC-INSERT-START") == 1 and codigos.count("SVC-INSERT-DONE") == 1
    inicio_log = next(r for r in caplog.records if getattr(r, "code", "") == "SVC-INSERT-START")
    assert inicio_log.dev == "origem=janela, linhas=2"


def test_falha_devolvida_pela_planilha(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = pronto(tmp_path)
    kit.sheet.append_result = (False, 0, "Planilha em modo somente leitura.")
    rev = kit.rev()
    with caplog.at_level(logging.DEBUG, logger="storio.archiver.services"):
        assert kit.service.insert_selected(rev) == "started"
        assert kit.service.join(WAIT)
    fim = kit.seen.last("INSERT_COMPLETE")
    assert fim["insert"] == {"success": False, "count": 0, "msg": "Planilha em modo somente leitura."}
    retrato = kit.service.snapshot()
    assert retrato["notice"] == {
        "level": "erro",
        "title": "Erro ao inserir",
        "text": "Falha ao adicionar linhas na planilha:\n\nPlanilha em modo somente leitura.",
    }
    assert retrato["status_text"] == "Falha na inserção: Planilha em modo somente leitura."
    assert (retrato["busy"], retrato["inserting"], retrato["rev"]) == (False, False, rev + 1)
    # Nada de atualização otimista: a linha continua marcada e fora da planilha, pronta para tentar de novo.
    assert kit.selected_names() == ["260105_ALFA"] and retrato["can_insert"] is True
    assert kit.service.rows()[0]["cells"][2] == "Não Cadastrado"
    codigos = [getattr(registro, "code", "") for registro in caplog.records]
    assert "SVC-INSERT-FAIL" in codigos and "SVC-INSERT-CRASH" not in codigos
    kit.sheet.append_result = None
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert kit.service.snapshot()["notice"]["level"] == "ok"


def test_excecao_vira_insert_complete_de_falha(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = pronto(tmp_path)
    kit.sheet.append_error = RuntimeError("cota da API esgotada")
    with caplog.at_level(logging.DEBUG, logger="storio.archiver.services"):
        assert kit.service.insert_selected(kit.rev()) == "started"
        assert kit.service.join(WAIT)
    fim = kit.seen.last("INSERT_COMPLETE")
    assert fim["insert"] == {"success": False, "count": 0, "msg": "cota da API esgotada"}  # gui.py:770
    assert (fim["scan"]["busy"], fim["scan"]["inserting"]) == (False, False)
    retrato = kit.service.snapshot()
    assert retrato["notice"]["title"] == "Erro ao inserir"
    assert retrato["notice"]["text"] == "Falha ao adicionar linhas na planilha:\n\ncota da API esgotada"
    assert retrato["status_text"] == "Falha na inserção: cota da API esgotada"
    assert kit.selected_names() == ["260105_ALFA"]
    quebra = [registro for registro in caplog.records if getattr(registro, "code", "") == "SVC-INSERT-CRASH"]
    assert len(quebra) == 1 and quebra[0].levelno == logging.ERROR and quebra[0].exc_info is not None

    # Falha ao CRIAR o leitor (credencial ausente, por exemplo) cai no mesmo caso, como no legado.
    kit.sheet.append_error = None
    kit.factories.reader_error = FileNotFoundError("credencial não encontrada")
    kit.seen.clear()
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert kit.seen.last("INSERT_COMPLETE")["insert"] == {
        "success": False,
        "count": 0,
        "msg": "credencial não encontrada",
    }
    assert kit.service.is_busy() is False and len(kit.sheet.appended()) == 1


def test_excecao_grave_ainda_solta_a_marca(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = pronto(tmp_path)
    kit.sheet.append_error = SystemExit(3)  # não é Exception: escapa da porta do legado
    with caplog.at_level(logging.ERROR, logger="storio.archiver.services"):
        assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert kit.seen.names() == ["INSERT_STARTED", "INSERT_COMPLETE"]
    assert kit.seen.last("INSERT_COMPLETE")["insert"] == {"success": False, "count": 0, "msg": "3"}
    assert [getattr(registro, "code", "") for registro in caplog.records].count("SVC-INSERT-CRASH") == 1
    assert kit.service.is_busy() is False and kit.service.snapshot()["inserting"] is False
    assert kit.service.snapshot()["notice"]["title"] == "Erro ao inserir"


def test_nenhuma_selecionada(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    assert kit.service.select("none") == "ok"
    kit.seen.clear()
    antes = kit.service.snapshot()
    assert kit.service.insert_selected(kit.rev()) == "none_selected"
    assert kit.service.snapshot() == antes and kit.seen.events == []
    assert kit.sheet.appended() == [] and kit.factories.made("reader") == []
    assert make_kit(tmp_path).service.insert_selected(0) == "none_selected"  # sem varredura nenhuma


def test_lista_vencida(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    confirmada = kit.rev()  # a pessoa abriu a confirmação com esta lista
    assert kit.service.toggle(1, confirmada) == "ok"  # outra aba marcou mais uma linha
    kit.seen.clear()
    assert kit.service.insert_selected(confirmada) == "stale"
    assert kit.sheet.appended() == [] and kit.seen.events == [] and kit.service.is_busy() is False
    assert kit.service.select("none") == "ok"
    assert kit.service.insert_selected(confirmada) == "stale"  # "stale" vem antes de "none_selected"
    assert kit.service.insert_selected(kit.rev()) == "none_selected"
    assert kit.service.sort("folder") == "ok" and kit.service.select("all") == "ok"
    assert kit.service.insert_selected(kit.rev() - 1) == "stale"  # ordenar e selecionar também vencem
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert len(kit.sheet.appended()) == 1 and len(kit.sheet.appended()[0]) == 4


def test_sem_config_nao_inclui(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    vazia = tmp_path / "sem-config"
    vazia.mkdir()
    kit.runtime.store = make_runtime(vazia, config=False).store
    assert kit.service.insert_selected(kit.rev() + 9) == "no_config"  # antes de "stale"
    assert kit.service.insert_selected(kit.rev()) == "no_config"
    assert kit.sheet.appended() == [] and kit.seen.events == []


def test_duas_inclusoes_simultaneas(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    kit.sheet.gate = threading.Event()
    codigos = em_paralelo(8, lambda: kit.service.insert_selected(rev))
    assert sorted(codigos) == ["busy"] * 7 + ["started"]
    assert kit.sheet.entered.wait(WAIT)
    assert kit.service.insert_selected(rev) == "busy" and kit.service.is_busy() is True
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)
    assert len(kit.sheet.appended()) == 1  # uma só chamada a append_autologagem_rows
    assert kit.seen.names().count("INSERT_STARTED") == 1 and kit.seen.names().count("INSERT_COMPLETE") == 1


def test_duas_varreduras_simultaneas(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    kit.sheet.gate = threading.Event()
    codigos = em_paralelo(8, lambda: kit.service.start("Y:\\01_PROJETOS", True))
    assert sorted(codigos) == ["busy"] * 7 + ["started"]
    assert kit.sheet.entered.wait(WAIT)
    assert kit.service.snapshot()["scan_no"] == 1 and kit.service.snapshot()["rev"] == 1
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)
    assert kit.factories.made("reader") == [("reader", False, "Fila")]
    assert len(kit.factories.scripted.calls) == 1
    assert kit.seen.names().count("SCAN_STARTED") == 1 and kit.seen.names().count("SCAN_ENDED") == 1


def test_varredura_e_inclusao_nunca_juntas(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    kit.sheet.gate = threading.Event()
    assert kit.service.insert_selected(rev) == "started"
    assert kit.sheet.entered.wait(WAIT)
    antes = kit.service.snapshot()
    assert kit.service.start("Y:\\OUTRA", True) == "busy"  # varredura durante a inclusão
    assert kit.service.snapshot() == antes and antes["text_input"] == "Y:\\01_PROJETOS"
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)

    kit.sheet.gate = threading.Event()
    kit.sheet.entered.clear()
    assert kit.service.select("all") == "ok"
    assert kit.service.start("Y:\\OUTRA", True) == "started"
    assert kit.sheet.entered.wait(WAIT)
    assert kit.service.insert_selected(kit.rev()) == "busy"  # inclusão durante a varredura
    assert kit.service.insert_selected(rev) == "busy"  # "busy" vem antes de "stale"
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)
    assert len(kit.sheet.appended()) == 1
    assert kit.seen.names().count("INSERT_STARTED") == 1


def test_falha_ao_criar_a_thread_da_inclusao(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kit = pronto(tmp_path)

    def sem_thread(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", sem_thread)
    with pytest.raises(RuntimeError, match="can't start new thread"):
        kit.service.insert_selected(kit.rev())
    monkeypatch.undo()
    retrato = kit.service.snapshot()
    assert (retrato["busy"], retrato["inserting"]) == (False, False)
    assert kit.seen.names() == ["INSERT_STARTED", "INSERT_COMPLETE"] and kit.sheet.appended() == []
    assert kit.seen.last("INSERT_COMPLETE")["insert"]["success"] is False
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert len(kit.sheet.appended()) == 1


def test_inclusao_interativa_so_quando_pedida(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    kit.factories.log.clear()
    assert kit.service.insert_selected(kit.rev(), interactive=True) == "started" and kit.service.join(WAIT)
    assert kit.factories.made("reader") == [("reader", True, "Fila")]


def test_reincluir_nao_filtra_nada(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert kit.service.toggle(0, kit.rev()) == "ok"  # a mesma pasta, já "AutoLogagem" (PEND-12 preservada)
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert [itens[0]["folder_name"] for itens in kit.sheet.appended()] == ["260105_ALFA", "260105_ALFA"]


@pytest.mark.parametrize("como", ["devolvida", "excecao"])
def test_mensagem_da_planilha_sai_mascarada(tmp_path: Path, como: str) -> None:
    kit = pronto(tmp_path)
    segredo = "ID-FALSO-0000000000000000"
    texto = f"Falha ao inserir linhas na planilha: <HttpError 400 spreadsheets/{segredo}/values>"
    if como == "devolvida":
        kit.sheet.append_result = (False, 0, texto)
    else:
        kit.sheet.append_error = RuntimeError(texto)
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    fim = kit.seen.last("INSERT_COMPLETE")
    assert fim["insert"]["success"] is False and fim["insert"]["msg"].startswith("Falha ao inserir linhas")
    assert "/values>" in fim["insert"]["msg"]  # o resto do texto do legado continua lá
    for publicado in (str(fim), str(kit.service.snapshot())):
        assert segredo not in publicado


def test_falha_ao_aplicar_o_resultado_solta_a_marca(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    kit = pronto(tmp_path)
    escapes: list[BaseException] = []
    monkeypatch.setattr(threading, "excepthook", lambda args: escapes.append(args.exc_value))

    def quebrada(state: object, payload: object) -> None:
        raise ValueError("registro torto")

    monkeypatch.setattr(scan_state, "apply_insert_result", quebrada)
    with caplog.at_level(logging.ERROR, logger="storio.archiver.services"):
        assert kit.service.insert_selected(kit.rev()) == "started" and kit.service.join(WAIT)
    assert escapes == []  # nada escapa da thread (iria para o stderr)
    assert kit.seen.names()[-1] == "INSERT_COMPLETE" and kit.service.is_busy() is False
    assert kit.service.snapshot()["inserting"] is False
    assert [getattr(r, "code", "") for r in caplog.records].count("SVC-INSERT-CRASH") == 1
