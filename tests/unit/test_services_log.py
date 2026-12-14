"""Histórico do ingest.log (paginação, filtro, busca, traceback colado) e o .zip de suporte sem segredo."""

from __future__ import annotations

import functools
import json
import threading
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from settings_service_support import (
    ID_PLANILHA,
    SENHA_P5,
    SENHA_SSH,
    FakeRuntime,
    captured_logs,
    make_runtime,
)

from storio_archiver.logs.formatters import INGEST_LINE_RE
from storio_archiver.services.log_service import PAGE_SIZE, LogService

NIVEIS = ("INFO", "DEBUG", "SUCCESS", "WARNING", "ERROR")
TRACEBACK = ["    Traceback (most recent call last):", '      File "x.py", line 1', "    ValueError: quebrou"]


def linha(numero: int, nivel: str = "INFO", msg: str = "") -> str:
    """Monta uma linha no formato oficial do ingest.log."""
    texto = msg or f"linha {numero}"
    hora = f"21-{numero // 60 % 60:02d}-{numero % 60:02d}"
    feita = f"28-11-2026 - {hora} -> [{nivel}] {texto} | [DEV: code=T-{numero}]"
    assert INGEST_LINE_RE.match(feita), feita
    return feita


def gravar(path: Path, linhas: list[str]) -> None:
    """Grava as linhas no arquivo de log."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def com_log(tmp_path: Path, total: int = 1203, **options: bool) -> tuple[FakeRuntime, LogService]:
    """Monta o serviço sobre um ingest.log com `total` linhas, alternando os níveis."""
    runtime = make_runtime(tmp_path, **options)
    gravar(runtime.paths.ingest_log, [linha(n, NIVEIS[n % len(NIVEIS)]) for n in range(total)])
    return runtime, LogService(runtime)


def test_paginacao_das_mais_novas_para_as_mais_antigas(tmp_path: Path) -> None:
    _runtime, service = com_log(tmp_path)
    assert PAGE_SIZE == 500
    first = service.history()
    assert set(first) == {"lines", "page", "pages", "total", "file_index", "level", "query"}
    assert (first["page"], first["pages"], first["total"]) == (1, 3, 1203)
    assert (first["file_index"], first["level"], first["query"]) == (0, "", "")
    assert len(first["lines"]) == 500 and set(first["lines"][0]) == {"line", "level"}
    assert first["lines"][0]["line"] == linha(1202, "SUCCESS") and first["lines"][0]["level"] == "SUCCESS"
    assert first["lines"][-1]["line"] == linha(703, NIVEIS[703 % 5])
    second, third = service.history(page=2), service.history(page=3)
    assert second["lines"][0]["line"] == linha(702, NIVEIS[702 % 5]) and len(second["lines"]) == 500
    assert len(third["lines"]) == 203 and third["lines"][-1]["line"] == linha(0, "INFO")
    todas = [item["line"] for page in (first, second, third) for item in page["lines"]]
    assert len(set(todas)) == 1203  # nada repetido nem perdido entre as páginas
    json.dumps(first)


@pytest.mark.parametrize(("pedida", "vale"), [(0, 1), (-5, 1), (99, 3), ("x", 1), (None, 1), (3, 3)])
def test_pagina_fora_do_intervalo_vale_a_mais_proxima(tmp_path: Path, pedida: object, vale: int) -> None:
    _runtime, service = com_log(tmp_path)
    assert service.history(page=pedida)["page"] == vale  # type: ignore[arg-type]


def test_filtro_por_nivel_exato(tmp_path: Path) -> None:
    _runtime, service = com_log(tmp_path, total=100)
    erros = service.history(level="ERROR")
    assert erros["total"] == 20 and erros["level"] == "ERROR" and erros["pages"] == 1
    assert {item["level"] for item in erros["lines"]} == {"ERROR"}
    assert service.history(level="error")["total"] == 20  # caixa não importa
    assert (
        service.history(level="CRITICAL")["total"] == 0 and service.history(level="CRITICAL")["lines"] == []
    )
    desconhecido = service.history(level="BARULHO")
    assert desconhecido["total"] == 100 and desconhecido["level"] == ""  # desconhecido vale "todos"


def test_trace_so_aparece_com_debug(tmp_path: Path) -> None:
    linhas = [linha(1, "TRACE"), linha(2, "INFO"), linha(3, "TRACE")]
    sem = make_runtime(tmp_path)
    gravar(sem.paths.ingest_log, linhas)
    service = LogService(sem)
    assert [item["level"] for item in service.history()["lines"]] == ["INFO"]
    pedido = service.history(level="TRACE")
    assert pedido["level"] == "" and pedido["total"] == 1  # TRACE sem debug vale "todos" (sem TRACE)
    sem.store.set_debug(True)
    assert [item["level"] for item in service.history()["lines"]] == ["TRACE", "INFO", "TRACE"]
    assert service.history(level="TRACE")["total"] == 2 and service.history(level="TRACE")["level"] == "TRACE"


def test_busca_sem_maiusculas_nem_acentos(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    gravar(
        runtime.paths.ingest_log,
        [
            linha(1, "INFO", "Gravação concluída na fita LTO001"),
            linha(2, "ERROR", "Falha na conexão"),
            linha(3, "INFO", "GRAVACAO iniciada"),
        ],
    )
    service = LogService(runtime)
    achadas = service.history(query="  gravacao ")
    assert achadas["total"] == 2 and achadas["query"] == "gravacao"
    assert [item["line"].split("] ")[1][:8] for item in achadas["lines"]] == ["GRAVACAO", "Gravação"]
    assert service.history(query="CONEXÃO")["total"] == 1
    assert service.history(query="gravação", level="ERROR")["total"] == 0  # busca e nível juntos
    assert service.history(query="code=T-2")["total"] == 1  # o bloco DEV também é texto
    assert service.history(query="nada disso")["lines"] == []


def test_linha_de_traceback_fica_colada_na_anterior(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    gravar(
        runtime.paths.ingest_log,
        [linha(1), linha(2, "ERROR", "quebrou feio"), *TRACEBACK, linha(3, "SUCCESS")],
    )
    service = LogService(runtime)
    todas = service.history()
    assert todas["total"] == 3 and [item["level"] for item in todas["lines"]] == ["SUCCESS", "ERROR", "INFO"]
    assert todas["lines"][1]["line"] == "\n".join([linha(2, "ERROR", "quebrou feio"), *TRACEBACK])
    assert service.history(level="SUCCESS")["total"] == 1  # o traceback não vira linha de outro nível
    assert service.history(query="valueerror")["lines"][0]["level"] == "ERROR"  # a busca olha o traceback


def test_arquivo_que_comeca_no_meio_de_um_registro(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    gravar(runtime.paths.ingest_log, ["    resto de um traceback", linha(1)])
    service = LogService(runtime)
    todas = service.history()["lines"]
    assert [item["level"] for item in todas] == ["INFO", ""]
    assert service.history(level="INFO")["total"] == 1


def test_arquivos_girados_e_indice_fora_da_lista(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    base = runtime.paths.ingest_log
    gravar(base, [linha(30)])
    gravar(base.with_name("ingest.log.1"), [linha(20), linha(21)])
    gravar(base.with_name("ingest.log.2"), [linha(10)])
    gravar(base.with_name("ingest.log.10"), [linha(1)])
    gravar(base.with_name("ingest.log.rotating"), [linha(99)])  # resto de rotação: não entra
    gravar(base.with_name("ingest.log.bak"), [linha(98)])
    service = LogService(runtime)
    files = service.files()
    assert [item["name"] for item in files] == ["ingest.log", "ingest.log.1", "ingest.log.2", "ingest.log.10"]
    assert [item["index"] for item in files] == [0, 1, 2, 3]
    assert all(set(item) == {"index", "name", "size", "modified"} for item in files)
    assert files[1]["size"] == base.with_name("ingest.log.1").stat().st_size and "T" in files[1]["modified"]
    assert str(tmp_path) not in json.dumps(files)  # nunca o caminho
    assert service.history(file_index=1)["total"] == 2 and service.history(file_index=1)["file_index"] == 1
    assert service.history(file_index=3)["lines"][0]["line"] == linha(1)
    for fora in (4, -1, 99, "x", None):
        result = service.history(file_index=fora)  # type: ignore[arg-type]
        assert result["file_index"] == 0 and result["lines"][0]["line"] == linha(30)


def test_sem_arquivo_de_log_nao_levanta(tmp_path: Path) -> None:
    service = LogService(make_runtime(tmp_path))
    assert service.files() == [{"index": 0, "name": "ingest.log", "size": 0, "modified": ""}]
    vazio = service.history(file_index=2, level="x", query="y", page=7)
    assert vazio == {
        "lines": [],
        "page": 1,
        "pages": 1,
        "total": 0,
        "file_index": 0,
        "level": "",
        "query": "y",
    }


def test_historico_mascara_segredo_que_entrou_depois(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    novo = "segredo-sintetico-novo-123"
    gravar(runtime.paths.ingest_log, [linha(1, "INFO", f"valor {novo}")])
    runtime.redactor.add(novo)
    assert novo not in LogService(runtime).history()["lines"][0]["line"]


def preparar_suporte(tmp_path: Path) -> FakeRuntime:
    """Monta a pasta de dados com os três logs, cópias giradas e os arquivos que não podem entrar."""
    runtime = make_runtime(tmp_path)
    paths = runtime.paths
    gravar(paths.ingest_log, [linha(2), linha(3, "ERROR", f"senha {SENHA_P5} vazou"), *TRACEBACK])
    gravar(
        paths.ingest_log.with_name("ingest.log.1"), [linha(1, "INFO", f"awsock://operador:{SENHA_P5}@h x")]
    )
    gravar(paths.logs_dir / "storio-archiver.jsonl", ['{"msg": "ok", "dev": "' + SENHA_SSH + '"}'])
    gravar(paths.logs_dir / "storio-archiver.jsonl.1", ['{"msg": "antigo ' + ID_PLANILHA + '"}'])
    gravar(paths.logs_dir / "p5-transcricao.log", ["> srvinfo hostname"])
    gravar(paths.logs_dir / "outro.log", ["não é log do app"])
    (tmp_path / ".env").write_text("SEGREDO=valor-do-env-sintetico\n", encoding="utf-8")
    (tmp_path / "chave-google.json").write_text('{"chave": "conteudo-da-chave-sintetica"}', encoding="utf-8")
    (tmp_path / "tls").mkdir()
    (tmp_path / "tls" / "storio-archiver-key.pem").write_text("chave-tls-sintetica", encoding="utf-8")
    return runtime


def test_zip_de_suporte_sem_config_sem_chave_e_sem_segredo(tmp_path: Path) -> None:
    runtime = preparar_suporte(tmp_path)
    service = LogService(runtime)
    with captured_logs() as logs:
        name, path = service.support_zip(origin="janela")
    assert name == "storio-archiver-suporte-20261128-210005.zip"
    assert path == runtime.paths.logs_dir / "suporte" / name and path.is_file()
    assert runtime.logging.flushes  # descarregou o log antes de copiar
    with zipfile.ZipFile(path) as archive:
        names = sorted(archive.namelist())
        content = {entry: archive.read(entry).decode("utf-8") for entry in names}
    assert names == [
        "configuracao.txt",
        "ingest.log",
        "ingest.log.1",
        "logs/p5-transcricao.log",
        "logs/storio-archiver.jsonl",
        "logs/storio-archiver.jsonl.1",
        "versao.txt",
    ]
    tudo = "\n".join(content.values())
    for segredo in (SENHA_P5, SENHA_SSH, ID_PLANILHA, "valor-do-env", "conteudo-da-chave", "chave-tls"):
        assert segredo not in tudo, segredo
    assert "vazou" in content["ingest.log"] and "ValueError: quebrou" in content["ingest.log"]
    assert "awsock://operador:***@h" in content["ingest.log.1"]
    assert content["ingest.log"].count("\n") == 5  # linha a linha, sem juntar nem duplicar
    config = dict(item.split(" = ", 1) for item in content["configuracao.txt"].splitlines())
    assert (
        config["p5_password"] == "***" and config["ssh_password"] == "***" and config["p5_ip"] == "192.0.2.1"
    )
    assert config["spreadsheet_id"] == "ID-F***" and list(config) == sorted(config)
    assert "versao = 0.0.0-teste" in content["versao.txt"] and "modo = window" in content["versao.txt"]
    assert "python = " in content["versao.txt"] and "sistema = " in content["versao.txt"]
    assert logs.codes().count("SVC-SUPPORT-ZIP") == 1 and str(tmp_path) not in logs.everything()


def test_so_o_ultimo_zip_fica(tmp_path: Path) -> None:
    runtime = preparar_suporte(tmp_path)
    service = LogService(runtime)
    _name, first = service.support_zip()
    (first.parent / "anotacao.txt").write_text("não é zip de suporte", encoding="utf-8")
    (first.parent / "storio-archiver-suporte-antigo.zip.parcial").write_text("resto", encoding="utf-8")
    runtime.clock.advance(timedelta(minutes=3).total_seconds())
    name, second = service.support_zip()
    assert name == "storio-archiver-suporte-20261128-210305.zip"
    assert sorted(p.name for p in first.parent.iterdir()) == ["anotacao.txt", name]
    with zipfile.ZipFile(second) as archive:
        assert not [entry for entry in archive.namelist() if "suporte" in entry]  # um zip não entra no outro
    assert service.support_zip()[1] == second and second.is_file()  # mesmo segundo: regrava


def test_zip_sem_nenhum_log_ainda(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    _name, path = LogService(runtime).support_zip()
    with zipfile.ZipFile(path) as archive:
        assert sorted(archive.namelist()) == ["configuracao.txt", "versao.txt"]


def test_falha_ao_gravar_o_zip_nao_deixa_resto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime = preparar_suporte(tmp_path)
    runtime.redactor = Quebrado()  # type: ignore[assignment]
    with pytest.raises(RuntimeError):
        LogService(runtime).support_zip()
    assert list((runtime.paths.logs_dir / "suporte").iterdir()) == []


class Quebrado:
    """Mascarador que falha: o zip não pode sair sem mascarar."""

    def redact(self, text: str) -> str:
        """Sempre levanta."""
        raise RuntimeError("falha ao mascarar")


def test_zips_pedidos_juntos_saem_inteiros(tmp_path: Path) -> None:
    runtime = preparar_suporte(tmp_path)
    service = LogService(runtime)
    barrier = threading.Barrier(4)
    results: list[tuple[str, Path]] = []
    workers = [threading.Thread(target=PedidoDeZip(barrier, service, results)) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(30)
    assert len(results) == 4  # nenhum pedido quebrou com o arquivo do outro
    folder = runtime.paths.logs_dir / "suporte"
    assert [p.name for p in folder.iterdir()] == [results[0][0]]  # mesmo segundo: um zip só, sem resto
    with zipfile.ZipFile(results[-1][1]) as archive:
        assert archive.testzip() is None and "ingest.log" in archive.namelist()


class PedidoDeZip:
    """Pede o zip de suporte depois que todas as threads estiverem prontas."""

    def __init__(
        self, barrier: threading.Barrier, service: LogService, results: list[tuple[str, Path]]
    ) -> None:
        """Guarda a barreira, o serviço e a lista de resultados."""
        self.barrier, self.service, self.results = barrier, service, results

    def __call__(self) -> None:
        """Espera a barreira e pede o zip."""
        self.barrier.wait(10)
        self.results.append(self.service.support_zip())


def test_zip_antigo_preso_nao_impede_o_novo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime = preparar_suporte(tmp_path)
    service = LogService(runtime)
    _name, first = service.support_zip()
    monkeypatch.setattr(Path, "unlink", functools.partialmethod(preso, first, Path.unlink))
    runtime.clock.advance(60)
    name, second = service.support_zip()
    assert second.is_file() and first.is_file() and name != first.name


def preso(path: Path, locked: Path, real: Any, missing_ok: bool = False) -> None:
    """Path.unlink que recusa apagar um arquivo (no Windows, um download em curso o prende)."""
    if path == locked:
        raise PermissionError("arquivo em uso por outro processo")
    real(path, missing_ok=missing_ok)


def test_log_inteiro_vem_completo_na_ordem_do_arquivo(tmp_path: Path) -> None:
    """O Copiar log inteiro leva o arquivo todo, na ordem em que foi gravado, mascarado."""
    runtime, service = com_log(tmp_path, total=1203)
    texto = service.full_text()
    linhas = texto.splitlines()
    assert len(linhas) == 1203 and linhas[0] == linha(0, NIVEIS[0])
    assert linhas[-1] == linha(1202, NIVEIS[1202 % 5])
    assert service.full_text(99) == texto  # índice fora do intervalo vale o arquivo mais próximo
    runtime.paths.ingest_log.unlink()
    assert service.full_text() == ""


def test_zip_de_suporte_leva_o_falhas_log(tmp_path: Path) -> None:
    """A pilha de uma queda nativa (logs/falhas.log) vai junto no .zip de suporte."""
    runtime = preparar_suporte(tmp_path)
    gravar(runtime.paths.logs_dir / "falhas.log", ["Windows fatal exception: access violation"])
    _name, path = LogService(runtime).support_zip(origin="janela")
    with zipfile.ZipFile(path) as archive:
        assert "logs/falhas.log" in archive.namelist()
        assert "access violation" in archive.read("logs/falhas.log").decode("utf-8")
