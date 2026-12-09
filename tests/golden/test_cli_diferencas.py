"""Diferenças declaradas da linha de comando: cada uma é medida no legado e no app novo, lado a lado.

Tudo o que NÃO está aqui é igual ao legado e está provado em test_cli_golden_tabela_verdade.py e
test_cli_golden_terminal.py. Cada teste roda o mesmo roteiro nos dois lados e afirma os dois comportamentos.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.app import cli, cli_modes
from storio_archiver.app.cli_output import RULE, Terminal
from storio_archiver.core.stop import StopToken

from . import cli_support as support
from .harness import REPO_ROOT, create_sandbox

FOLDER = "Y:\\01_PROJETOS\\260105_ALFA"
STOPPED = [
    ["START", {"total_items": 2}],
    ["ITEM_COMPLETE", {"index": 1, "path": FOLDER, "status": "Concluido"}],
    ["FINISHED", {"success_count": 1, "error_count": 0, "status": "stopped"}],
]
WITH_DEBUG = [
    ["@LOG", "info", "Linha comum", "a=1"],
    ["@LOG", "debug", "Linha de diagnóstico", "b=2"],
    ["SCANNING", {"files": 1, "size": 1024}],
    ["@LOG", "debug", "Outra linha de diagnóstico", ""],
    ["@LOG", "warning", "Aviso", ""],
]
CRASH = [
    ["START", {"total_items": 3}],
    ["ITEM_COMPLETE", {"index": 1, "path": FOLDER, "status": "Concluido"}],
    ["ITEM_COMPLETE", {"index": 2, "path": FOLDER, "status": "Pausa"}],
    ["@RAISE", "falha sintética no meio do fluxo"],
]
CRASH_AFTER_END = [
    ["FINISHED", {"success_count": 2, "error_count": 0, "status": "success"}],
    ["@RAISE", "falha sintética depois do fim"],
]


def scenarios() -> dict[str, dict[str, Any]]:
    """Roteiros das diferenças (os mesmos nos dois lados)."""
    scenario = support.scenario
    grid = [[FOLDER, "Processar", ""], ["Y:\\01_PROJETOS\\260105_BETA", "Processar", ""]]
    return {
        "sem_terminal": scenario(no_terminal=True),
        "debug": scenario(events=WITH_DEBUG),
        "parada": scenario(events=STOPPED),
        "quebra": scenario(events=CRASH),
        "interrompe": scenario(events=[CRASH[0], ["@INTERRUPT"]]),
        "quebra_depois_do_fim": scenario(events=CRASH_AFTER_END),
        "quebra_na_planilha": scenario(grid=grid, raise_at_row=3),
        "varredura_quebra": scenario(
            argv=["--scan", "Y:\\01_PROJETOS"], results="falha sintética na varredura"
        ),
        "sem_conexao": scenario(argv=["--cli", "--live"], writer="scripted", connection=False),
        "simulacao": scenario(),
        "job_deduzido": scenario(
            argv=["--cli", "--sheet"],
            writer="scripted",
            items={"1": {"submit": [True, "2024"], "inferred": True}},
        ),
    }


@pytest.fixture(scope="module")
def legacy_run(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """Roda os roteiros no legado (um subprocesso) e devolve o resultado inteiro do harness."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("cli-diferencas"), config_ini=support.config_text())
    return support.run_legacy(sandbox, "legacy_terminal", scenarios(), full=True)


@pytest.fixture(scope="module")
def legacy(legacy_run: Any) -> dict[str, Any]:
    """O relato do legado por roteiro."""
    return legacy_run.value


@pytest.fixture
def new(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    """Devolve a função que roda um roteiro no app novo."""
    side = support.NewSide(monkeypatch, tmp_path / "dados")
    return lambda name: side.terminal(scenarios()[name], capsys)


# ---------------------------------------------------------------- 1. Ctrl+C


def test_diferenca_ctrl_c_primeiro_pede_parada_e_segundo_encerra_na_hora() -> None:
    """O primeiro Ctrl+C chama stop.request (parada no próximo ponto seguro); o segundo levanta na hora."""
    stop, written, spawned = StopToken(), [], []
    handler = cli_modes.InterruptStop(stop, Terminal(written.append), spawn=spawned.append)
    handler(signal.SIGINT, None)
    assert not stop.requested and len(spawned) == 1  # o tratador de sinal só agenda: não espera trava
    spawned[0]()
    assert stop.requested and stop.reason == cli_modes.STOP_REASON
    assert "Parada pedida (Ctrl+C)" in "".join(written) and "Ctrl+C de novo" in "".join(written)
    with pytest.raises(KeyboardInterrupt):
        handler(signal.SIGINT, None)
    assert len(spawned) == 1


def test_diferenca_ctrl_c_segundo_pedido_sai_com_130_e_avisa(legacy: dict[str, Any], new: Any) -> None:
    """Interrupção imediata: aviso no terminal e código 130, no lugar do traceback do legado."""
    old, report = legacy["interrompe"], new("interrompe")
    assert old["ended"] == "KeyboardInterrupt"  # no legado a exceção sobe até o Python (traceback)
    assert (report["exit"], report["ended"]) == (cli_modes.EXIT_INTERRUPTED, support.RETURNED)
    tail = report["out"][len(old["out"]) :] if report["out"].startswith(old["out"]) else report["out"]
    assert "\n[CLI] Encerrado por Ctrl+C.\n" in tail
    assert "[WARNING] Linha de comando encerrada por Ctrl+C. | [DEV: code=CLI-INTERRUPTED | modo=cli]" in tail
    assert "Traceback" not in report["out"] and "PROCESSAMENTO" not in report["out"]


@pytest.mark.skipif(os.name == "nt", reason="enviar Ctrl+C a outro processo só é simples fora do Windows")
def test_diferenca_ctrl_c_de_verdade_para_o_fluxo_na_espera_do_agendador(tmp_path: Path) -> None:
    """De ponta a ponta: SIGINT na espera do agendador encerra com FINISHED "stopped" e código 130."""
    now = datetime.now()
    start, end = (now + timedelta(hours=2)).strftime("%H:%M"), (now + timedelta(hours=3)).strftime("%H:%M")
    data_dir = tmp_path / "dados"
    data_dir.mkdir()
    (data_dir / "config.ini").write_bytes(support.config_text(True, start, end).encode("utf-8"))
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
    command = [sys.executable, "-m", "storio_archiver", "--cli", "--data-dir", str(data_dir)]
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # noqa: S603
    try:
        deadline = time.monotonic() + 60
        log = data_dir / "ingest.log"
        while time.monotonic() < deadline and not (log.exists() and "SCHED-" in log.read_text("utf-8")):
            time.sleep(0.1)
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()  # só o processo que este teste criou
            process.communicate()
    text = out.decode("utf-8", "replace")
    assert process.returncode == 130, err.decode("utf-8", "replace")[-2000:]
    assert "[CLI] Parada pedida (Ctrl+C)." in text
    assert " PROCESSAMENTO INTERROMPIDO A PEDIDO. Sucessos: 0 | Erros: 0\n" in text
    assert "Traceback" not in text and b"Traceback" not in err


# ---------------------------------------------------------------- 2. sem terminal


def test_diferenca_sem_terminal_nada_quebra(legacy: dict[str, Any], new: Any) -> None:
    """Com sys.stdout None o legado quebra ao escrever o progresso; o app novo roda até o fim."""
    assert legacy["sem_terminal"]["exit"] == 1
    assert legacy["sem_terminal"]["ended"].startswith("AttributeError: 'NoneType' object has no attribute")
    report = new("sem_terminal")
    assert (report["exit"], report["ended"], report["out"]) == (0, support.RETURNED, "")
    assert report["grid"] == [[FOLDER, "Processar", ""]]  # simulação: nada gravado, mas o fluxo foi até o fim
    assert report["sleeps"] == [0.5] * 11


def test_diferenca_escrita_no_terminal_que_falha_nao_derruba(monkeypatch: pytest.MonkeyPatch) -> None:
    """Terminal fechado no meio (erro de escrita) é contado e ignorado; o legado propagaria o erro."""

    class Closed:
        encoding = "utf-8"

        def write(self, text: str) -> int:
            raise OSError("terminal fechado")

        def flush(self) -> None:
            raise OSError("terminal fechado")

    monkeypatch.setattr(sys, "stdout", Closed())
    terminal = Terminal(cli.write_out)
    terminal.line("x")
    assert terminal.failures == 1


# ---------------------------------------------------------------- 3. DEBUG fora do terminal


def test_diferenca_linhas_debug_nao_vao_ao_terminal(legacy: dict[str, Any], new: Any) -> None:
    """O legado imprimia toda linha de log; o app novo imprime de INFO para cima (DEBUG fica nos arquivos)."""
    old, report = legacy["debug"], new("debug")
    assert old["out"].count("[DEBUG]") == 2 and "[DEBUG]" not in report["out"]
    assert "Linha de diagnóstico" in old["out"] and "diagnóstico" not in report["out"]
    support.assert_same_terminal("debug", old, report)  # tirando as linhas DEBUG, o resto é idêntico
    ingest = Path(report["config_path"]).with_name("ingest.log").read_text("utf-8")
    assert "[DEBUG] Linha de diagnóstico | [DEV: b=2]" in ingest  # no arquivo a linha continua


# ---------------------------------------------------------------- 4. FINISHED "stopped"


def test_diferenca_finished_stopped_tem_linha_propria(legacy: dict[str, Any], new: Any) -> None:
    """A parada pedida (evento novo) tem título próprio e código 130; os outros status não mudam."""
    old, report = legacy["parada"], new("parada")
    block = "\n" + RULE + "\n{title}\n" + RULE + "\n"
    assert old["out"].endswith(block.format(title=" PROCESSAMENTO TERMINADO. Sucessos: 1 | Erros: 0"))
    assert report["out"].endswith(
        block.format(title=" PROCESSAMENTO INTERROMPIDO A PEDIDO. Sucessos: 1 | Erros: 0")
    )
    assert (old["exit"], report["exit"]) == (0, 130)
    same = support.normalize_new(report).replace("INTERROMPIDO A PEDIDO", "TERMINADO")
    assert same == support.normalize_legacy(old)


# ---------------------------------------------------------------- 5. exceção


def test_diferenca_excecao_no_fluxo_vira_erro_no_log_e_finished(legacy: dict[str, Any], new: Any) -> None:
    """O legado morria com traceback; o app novo registra ERROR, emite FINISHED critical_error e sai com 1."""
    old, report = legacy["quebra"], new("quebra")
    assert (old["exit"], old["ended"]) == (1, "RuntimeError: falha sintética no meio do fluxo")
    assert "PROCESSAMENTO TERMINADO" not in old["out"]
    assert (report["exit"], report["ended"]) == (1, support.RETURNED)
    assert (
        "[ERROR] Erro inesperado no fluxo principal da CLI: falha sintética no meio do fluxo" in report["out"]
    )
    assert "    RuntimeError: falha sintética no meio do fluxo\n" in report["out"]  # traceback recuado
    # Contagem como a tela do legado (gui.py:950-952 e 1028): 1 sucesso, 1 "Pausa" contada como erro, +1.
    assert report["out"].endswith(RULE + "\n PROCESSAMENTO TERMINADO. Sucessos: 1 | Erros: 2\n" + RULE + "\n")
    head = support.normalize_new(report).split(support.STAMP + " -> [ERROR]")[0]
    assert support.normalize_legacy(old) == head  # até a exceção, o terminal é o mesmo


def test_diferenca_excecao_depois_do_fim_nao_repete_o_bloco_final(legacy: dict[str, Any], new: Any) -> None:
    """Se a exceção chega depois de um FINISHED já emitido, o bloco final não sai duas vezes."""
    old, report = legacy["quebra_depois_do_fim"], new("quebra_depois_do_fim")
    assert old["exit"] == 1 and report["exit"] == 1
    assert report["out"].count("PROCESSAMENTO TERMINADO") == old["out"].count("PROCESSAMENTO TERMINADO") == 1
    assert "[ERROR] Erro inesperado no fluxo principal da CLI: falha sintética depois do fim" in report["out"]


def test_diferenca_excecao_da_planilha_no_fluxo_de_verdade(legacy: dict[str, Any], new: Any) -> None:
    """Mesma diferença com o fluxo real: a planilha falha no 2º item; o cliente P5 é fechado nos dois."""
    old, report = legacy["quebra_na_planilha"], new("quebra_na_planilha")
    assert (old["exit"], old["ended"]) == (1, "RuntimeError: falha sintética da planilha")
    assert (report["exit"], report["ended"]) == (1, support.RETURNED)
    assert report["calls"] == old["calls"] and report["sleeps"] == old["sleeps"]
    assert report["out"].endswith(RULE + "\n PROCESSAMENTO TERMINADO. Sucessos: 1 | Erros: 1\n" + RULE + "\n")


def test_diferenca_excecao_na_varredura_vira_linha_de_erro(legacy: dict[str, Any], new: Any) -> None:
    """--scan: o legado morria com traceback (código 1); o app novo mostra a linha de erro e sai com 1."""
    old, report = legacy["varredura_quebra"], new("varredura_quebra")
    assert (old["exit"], old["ended"]) == (1, "RuntimeError: falha sintética na varredura")
    assert report["exit"] == 1 and report["calls"] == old["calls"]
    assert "[ERROR] Erro inesperado na linha de comando: falha sintética na varredura" in report["out"]
    assert "Total de pastas analisadas" not in old["out"] + report["out"]


# ---------------------------------------------------------------- 6. cabeçalho, código e segredos


def config_line(text: str, mark: str, config_path: str) -> list[str]:
    """As linhas de log que trazem `mark`, sem data, sem código e sem o caminho do config.ini."""
    lines = [support.STAMP_RE.sub("", line) for line in text.splitlines() if mark in line]
    return [support.CODE_PREFIX_RE.sub("[DEV: ", line).replace(config_path, "<CONFIG>") for line in lines]


def test_diferenca_cabecalho_da_sessao_no_lugar_da_linha_do_config(
    legacy_run: Any, legacy: dict[str, Any], new: Any
) -> None:
    """O app novo abre com o cabeçalho da sessão; a linha do config.ini do legado vem logo depois, igual."""
    mark = "Arquivo config.ini lido com sucesso."
    report = new("simulacao")
    lines = report["out"].split("\n")
    assert (
        "[INFO] Storio-Archiver " in lines[0] and "(modo: cli)" in lines[0] and "code=APP-START" in lines[0]
    )
    assert "[INFO] Configuração lida. | [DEV: code=CONFIG-LOADED | arquivo='" in lines[1]
    # Correção da revisão: a linha do legado (config.py:42) tinha sumido do terminal e do ingest.log, porque
    # o config.ini é lido antes de o log existir. O bootstrap guarda os registros dessa leitura e os
    # reemite com o log ligado: ela sai uma vez só, com o mesmo texto e o mesmo detalhe (seções e total
    # de chaves).
    old = config_line(legacy_run.stdout, mark, legacy["simulacao"]["config_path"])
    fresh = config_line(report["out"], mark, report["config_path"])
    assert len(old) == 1 and fresh == old and mark in lines[2]
    assert old[0].startswith("[INFO] " + mark + " | [DEV: path=<CONFIG>, sections=['P5', 'GoogleSheets', ")
    assert "INICIANDO FLUXO DE GRAVAÇÃO" in lines[3]
    ingest = (Path(report["config_path"]).parent / "ingest.log").read_text(encoding="utf-8")
    assert ingest.count(mark) == 1  # e volta ao ingest.log, onde o legado a gravava


def test_diferenca_config_ausente_aparece_no_terminal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sem config.ini o app novo avisa pelo cabeçalho e, em seguida, com a mesma frase do legado."""
    sandbox = create_sandbox(tmp_path / "legado-sem-config")
    old = sandbox.run("import config\ngolden_emit(str(config.CONFIG_INI_PATH))")
    side = support.NewSide(monkeypatch, tmp_path / "dados")
    side.install(support.World(support.scenario(events=[])))
    (side.data_dir / "config.ini").unlink()
    report = side.run_main(["--cli"], capsys)
    warning = (
        "[WARNING] Configuração não encontrada. O app está usando os valores padrão. | [DEV: code=CONFIG-MIS"
    )
    assert warning in report["out"].split("\n")[1] and report["exit"] == 0
    mark = "não foi encontrado."
    legacy_lines = config_line(old.stdout, mark, old.value)
    fresh = config_line(report["out"], mark, str(side.data_dir / "config.ini"))
    assert len(legacy_lines) == 1 and legacy_lines[0].startswith(
        "[WARNING] Arquivo de configuração '<CONFIG>' não foi encontrado. | [DEV: base_dir="
    )
    # A frase é a do legado (config.py:26); o detalhe "base_dir" é a pasta de cada um.
    assert len(fresh) == 1 and fresh[0].split(" | ")[0] == legacy_lines[0].split(" | ")[0]
    assert mark in report["out"].split("\n")[2]


BROKEN_CONFIG = "[P5]\nip = 203.0.113.9\nip = 203.0.113.10\n\n[Scheduler]\nscheduler_enabled = false\n"


def test_config_ilegivel_mostra_no_terminal_o_erro_que_o_legado_mostrava(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """config.ini que não pode ser lido (chave repetida na seção): o ERROR do legado aparece nos dois."""
    sandbox = create_sandbox(tmp_path / "legado-config-quebrado", config_ini=BROKEN_CONFIG)
    old = sandbox.run("import config\ngolden_emit([config.P5_IP, str(config.CONFIG_INI_PATH)])")
    mark = "Falha ao processar arquivo config.ini."
    legacy_ip, legacy_path = old.value
    legacy_lines = config_line(old.stdout, mark, legacy_path)
    assert len(legacy_lines) == 1
    assert legacy_lines[0].startswith("[ERROR] " + mark + " | [DEV: path=<CONFIG>, exception=")
    assert legacy_ip == "192.168.1.11"  # o legado segue com os valores padrão, e o app novo também
    side = support.NewSide(monkeypatch, tmp_path / "dados")
    side.install(support.World(support.scenario(events=[])))
    (side.data_dir / "config.ini").write_text(BROKEN_CONFIG, encoding="utf-8")
    report = side.run_main(["--cli"], capsys)
    fresh = config_line(report["out"], mark, str(side.data_dir / "config.ini"))
    # Sem a correção, o terminal dizia só "Configuração lida." e a falha não aparecia em lugar nenhum.
    assert len(fresh) == 1 and fresh[0].startswith("[ERROR] " + mark + " | [DEV: path=<CONFIG>, exception=")
    assert report["exit"] == 0 and "INICIANDO FLUXO DE GRAVAÇÃO" in report["out"]
    assert side.runtimes[-1].store.current().p5_ip == "192.168.1.11"
    assert mark in (side.data_dir / "ingest.log").read_text(encoding="utf-8")


def test_diferenca_linha_de_log_traz_o_codigo_no_bloco_dev(legacy: dict[str, Any], new: Any) -> None:
    """As linhas de log do terminal têm o formato do ingest.log novo: "code=X" abre o bloco DEV."""
    old, report = legacy["simulacao"], new("simulacao")
    assert "code=" not in old["out"]
    assert (
        "(Modo CLI: SIMULAÇÃO/DRYRUN) | [DEV: code=CLI-FLOW-START | args=Namespace(cli=True, "
        in report["out"]
    )
    assert (
        "[INFO] Conectividade com o servidor P5: OK (Simulado) | [DEV: code=P5-CONN-SIMULATED | "
        in report["out"]
    )
    support.assert_same_terminal("simulacao", old, report)


def test_diferenca_segredos_mascarados_no_terminal(legacy: dict[str, Any], new: Any) -> None:
    """O legado mostrava as senhas e o ID da planilha no terminal; o app novo mascara os dois."""
    old, report = legacy["sem_conexao"], new("sem_conexao")
    for secret in (support.P5_PASSWORD, support.SSH_PASSWORD, support.SHEET_ID):
        assert secret in old["out"] and secret not in report["out"], secret
    assert "'password': '***'" in report["out"] and "spreadsheet_id='ID-F***'" in report["out"]
    support.assert_same_terminal("sem_conexao", old, report)
    assert (old["exit"], report["exit"]) == (0, 0)  # critical_error continua saindo com 0 (pendência)


# ---------------------------------------------------------------- 7. o que vem de outras áreas


def test_diferenca_job_id_deduzido_aparece_como_aviso_no_terminal(legacy: dict[str, Any], new: Any) -> None:
    """Job ID deduzido por regex: o fluxo novo registra um aviso e o terminal mostra (o legado não)."""
    old, report = legacy["job_deduzido"], new("job_deduzido")
    lines = [line for line in report["out"].split("\n") if "code=FLOW-JOBID-INFERRED" in line]
    assert len(lines) == 1 and "[WARNING]" in lines[0] and "2024" in lines[0]
    assert (
        "[SUCCESS] Gravação iniciada com sucesso. Job ID: 2024" in old["out"] and "deduzido" not in old["out"]
    )
    without = dict(report, out=report["out"].replace(lines[0] + "\n", ""))
    support.assert_same_terminal("job_deduzido", old, without)  # sem a linha nova, o terminal é o do legado


def test_diferenca_progresso_da_leitura_local_sai_um_passo_depois() -> None:
    """A linha parcial da leitura local sai quando chega o passo seguinte (até 1 s depois do legado).

    O texto e a ordem são os do legado (provado no golden do terminal). O que muda é o instante: o legado
    escrevia de dentro de get_local_folder_info; o app novo só sabe se um SCANNING é parcial ou final pelo
    que vem depois dele.
    """
    written: list[str] = []
    output = cli_modes.CliOutput(Terminal(written.append))
    output.before_log("FLOW-SCAN-START")
    output("SCANNING", {"files": 1, "size": 0})
    assert written == []
    output("SCANNING", {"files": 2, "size": 0})
    assert written == [
        "\r  Arquivos escaneados: 1 | Tamanho parcial: 0.00 MB",
        "\r  Escaneando: 1 arquivos | 0.00 MB",
    ]
    output.before_log("FLOW-SCAN-OK")
    assert written[2:] == [
        "\r  [OK] Varredura de arquivos locais: 2 arquivos | Tamanho total: 0.00 GB\n",
        "\r  Escaneando: 2 arquivos | 0.00 MB",
    ]
