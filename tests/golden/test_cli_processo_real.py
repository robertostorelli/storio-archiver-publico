"""A linha de comando de verdade, em subprocesso: "python -m storio_archiver --cli/--scan" sem rede.

Estes testes rodam o app novo como a pessoa roda (processo próprio, pasta de dados sintética apontando para
endereços ".invalid") e provam o que os goldens em processo não veem:

- termina sem traceback, com as mensagens de falha da planilha ou do P5 e com o código de saída do legado (0);
- não pega a trava de instância, não abre porta (nenhum servidor), não abre navegador e não chama o nsdchat;
- terminal que morre no meio (pipe fechado) não troca o código de saída.

A guarda é um `sitecustomize.py` posto no PYTHONPATH do subprocesso: ele liga um gancho de auditoria do
Python que BLOQUEIA rede (conexão e consulta de nome), navegador e processo filho, e ANOTA cada tentativa,
cada porta aberta e cada toque no arquivo de trava. Nenhuma conexão real sai daqui.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from .harness import REPO_ROOT

TIMEOUT = 120
NOTES_ENV = "STORIO_TESTE_GUARDA"
LOCK_NAME = ".storio-archiver.lock"
PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")
# Variáveis de quem roda o teste que mudariam o resultado. PYTHONUNBUFFERED esconderia o defeito do terminal
# morto: sem a memória de saída do Python não sobra nada para descarregar (e falhar) no fim do processo.
LEAKY_VARS = (
    "STORIO_ARCHIVER_HOME",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "NSDCHAT_PATH",
    "PYTHONSTARTUP",
    "PYTHONUNBUFFERED",
)
P5_PASSWORD = "senha-p5-sintetica"
SSH_PASSWORD = "senha-ssh-sintetica"
SHEET_ID = "ID-FALSO-PROCESSO-0123456789-abcdefghij"
CONFIG = (
    "[P5]\nip = p5.invalid\nuser = operador\npassword = " + P5_PASSWORD + "\nvolume = /Volumes/acervo\n"
    "use_ssh = true\nssh_host = ssh.invalid\nssh_password = " + SSH_PASSWORD + "\n\n"
    "[GoogleSheets]\nID = " + SHEET_ID + "\nPage = Aba de teste\n{credentials}\n"
    "[Scheduler]\nscheduler_enabled = false\n"
)
# Credencial sintética e inválida (nem é JSON): as três vias de autenticação falham sem abrir navegador.
BROKEN_CREDENTIALS = '{"isto": "não é uma credencial"'
GUARD = """\
import json, os, socket, sys

_NOTES = os.environ.get("STORIO_TESTE_GUARDA", "")
_LOCAL = ("", "localhost", "127.0.0.1", "::1", socket.gethostname())


def _note(kind, detail):
    with open(_NOTES, "a", encoding="utf-8") as handle:
        handle.write(json.dumps([kind, str(detail)]) + "\\n")


def _no_browser(url, *args, **kwargs):
    _note("navegador", url)
    raise RuntimeError("navegador bloqueado pelo teste")


def _audit(event, args):
    if event == "socket.connect":
        _note("rede", args[1])
        raise OSError("rede bloqueada pelo teste")
    if event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        host = args[0].decode("ascii", "replace") if isinstance(args[0], bytes) else args[0]
        if host is not None and host not in _LOCAL:
            _note("rede", host)
            raise OSError("consulta de nome bloqueada pelo teste")
    elif event == "socket.bind":
        # ("::1", 0) sem escuta é a sonda de IPv6 do urllib3 ao ser importado; não é servidor.
        if tuple(args[1][:2]) != ("::1", 0):
            _note("porta", args[1])
    elif event == "webbrowser.open":
        _no_browser(args[0])
    elif event == "subprocess.Popen":
        _note("processo", args[0])
        raise OSError("processo filho bloqueado pelo teste")
    elif event == "open" and ".storio-archiver.lock" in str(args[0]):
        _note("trava", args[0])


if _NOTES:
    import webbrowser

    webbrowser.open = _no_browser  # máquina sem navegador nem chega ao evento de auditoria
    sys.addaudithook(_audit)
"""


@dataclass(frozen=True)
class Finished:
    """O que sobrou de uma execução: código de saída, terminal, erros e as anotações da guarda."""

    code: int
    out: str
    err: str
    notes: list[list[str]]

    def noted(self, kind: str) -> list[str]:
        """Devolve o detalhe de cada anotação do tipo pedido."""
        return [detail for noted_kind, detail in self.notes if noted_kind == kind]


@dataclass(frozen=True)
class Stage:
    """Pasta de dados sintética, a guarda e o ambiente do subprocesso."""

    base: Path

    @property
    def data_dir(self) -> Path:
        """A pasta de dados (config.ini e logs)."""
        return self.base / "dados"

    @property
    def notes_file(self) -> Path:
        """O arquivo em que a guarda anota o que viu."""
        return self.base / "guarda.jsonl"

    def env(self) -> dict[str, str]:
        """Ambiente do subprocesso: o do teste, sem proxy nem variáveis do app, com a casa na pasta dele."""
        env = dict(os.environ)
        for name in [*PROXY_VARS, *(name.lower() for name in PROXY_VARS), *LEAKY_VARS]:
            env.pop(name, None)
        home = str(self.base / "casa")
        # Casa vazia: o gspread não acha credencial nem autorização guardada de quem roda o teste.
        env.update(HOME=home, USERPROFILE=home, APPDATA=home, LOCALAPPDATA=home, XDG_CONFIG_HOME=home)
        env["PYTHONPATH"] = os.pathsep.join([str(self.base / "guarda"), str(REPO_ROOT / "src")])
        env["PYTHONIOENCODING"] = "utf-8"
        env[NOTES_ENV] = str(self.notes_file)
        return env

    def command(self, *argv: str) -> list[str]:
        """O comando como a pessoa digita, mais a pasta de dados do teste."""
        return [sys.executable, "-m", "storio_archiver", *argv, "--data-dir", str(self.data_dir)]

    def notes(self) -> list[list[str]]:
        """Lê o que a guarda anotou até agora."""
        if not self.notes_file.exists():
            return []
        return [json.loads(line) for line in self.notes_file.read_text(encoding="utf-8").splitlines()]

    def run(self, *argv: str) -> Finished:
        """Roda o app até o fim e devolve o que sobrou (o terminal com as quebras do Windows normalizadas)."""
        done = subprocess.run(  # noqa: S603 - comando montado pelo teste
            self.command(*argv), env=self.env(), capture_output=True, timeout=TIMEOUT, check=False
        )
        out = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        return Finished(done.returncode, out, done.stderr.decode("utf-8", "replace"), self.notes())

    def ingest_log(self) -> str:
        """O ingest.log da pasta de dados."""
        return (self.data_dir / "ingest.log").read_text(encoding="utf-8")


def make_stage(tmp_path: Path, credentials: bool = True) -> Stage:
    """Monta a pasta de dados, a casa vazia e a guarda."""
    stage = Stage(tmp_path)
    for folder in (stage.data_dir, tmp_path / "casa", tmp_path / "guarda"):
        folder.mkdir()
    (tmp_path / "guarda" / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
    line = "json = credencial-sintetica.json\n" if credentials else ""
    (stage.data_dir / "config.ini").write_bytes(CONFIG.format(credentials=line).encode("utf-8"))
    if credentials:
        (stage.data_dir / "credencial-sintetica.json").write_text(BROKEN_CREDENTIALS, encoding="utf-8")
    return stage


def assert_stayed_in_the_terminal(stage: Stage, done: Finished) -> None:
    """Sem traceback, sem trava de instância, sem porta aberta, sem navegador, sem nsdchat e sem segredo."""
    assert "Traceback" not in done.out and "Traceback" not in done.err, done.err[-2000:]
    assert done.noted("trava") == [] and not list(stage.data_dir.glob(LOCK_NAME + "*"))
    assert done.noted("porta") == []  # nenhum servidor: o --cli e o --scan nunca escutam em porta alguma
    assert done.noted("navegador") == []
    assert not [detail for detail in done.noted("processo") if "nsdchat" in detail.lower()]
    for secret in (P5_PASSWORD, SSH_PASSWORD, SHEET_ID):
        assert secret not in done.out and secret not in stage.ingest_log()
    assert "code=APP-START" in done.out and "(modo: cli)" in done.out


def test_guarda_bloqueia_e_anota(tmp_path: Path) -> None:
    """A guarda funciona: rede, navegador e processo filho são barrados; porta e trava são anotadas."""
    stage = make_stage(tmp_path)
    probe = (
        "import socket, subprocess, webbrowser\n"
        "def tenta(acao):\n"
        "    try:\n        acao()\n"
        "    except (OSError, RuntimeError) as exc:\n        print('barrado:', exc)\n"
        "tenta(lambda: socket.create_connection(('192.0.2.1', 9), timeout=1))\n"
        "tenta(lambda: socket.getaddrinfo('exemplo.invalid', 80))\n"
        "tenta(lambda: webbrowser.open('http://exemplo.invalid/'))\n"
        "tenta(lambda: subprocess.run(['nsdchat']))\n"
        "alvo = socket.socket()\nalvo.bind(('127.0.0.1', 0))\nalvo.close()\n"
        "open(r'" + str(tmp_path / LOCK_NAME) + "', 'a').close()\n"
    )
    done = subprocess.run(  # noqa: S603 - comando montado pelo teste
        [sys.executable, "-c", probe], env=stage.env(), capture_output=True, timeout=TIMEOUT, check=False
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert done.stdout.decode("utf-8", "replace").count("barrado:") == 4
    kinds = [kind for kind, _detail in stage.notes()]
    assert kinds == ["rede", "rede", "navegador", "processo", "porta", "trava"]


def test_cli_de_verdade_em_simulacao_sem_rede_termina_sem_traceback(tmp_path: Path) -> None:
    """--cli --ignore-schedule: a planilha falha nas três vias, o fluxo encerra e o código é 0 (legado)."""
    stage = make_stage(tmp_path)
    done = stage.run("--cli", "--ignore-schedule")
    assert done.code == 0, done.err[-2000:]
    assert_stayed_in_the_terminal(stage, done)
    expected = (
        "[INFO] Arquivo config.ini lido com sucesso. | [DEV: code=CONFIG-LOADED | path=",  # linha do legado
        "ignore_schedule=True, scan=None, auto_add=False)]\n",
        "=" * 80 + "\n INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: SIMULAÇÃO/DRYRUN)\n" + "=" * 80 + "\n",
        "[INFO] Conectividade com o servidor P5: OK (Simulado)",
        "[WARNING] Falha na Conta de Serviço, tentando fluxo OAuth local...",
        "[ERROR] Falha de autenticação ou abertura da planilha Google Sheets.",
        "[INFO] Tentando leitura da planilha como documento público (modo somente leitura)...",
        "[ERROR] Falha na leitura da planilha pública CSV.",
        "\n[ERROR] Planilha sem dados válidos ou ilegível. Encerrando programa.\n",
    )
    position = 0
    for text in expected:  # as mensagens saem, e nesta ordem
        assert text in done.out[position:], text
        position = done.out.index(text, position) + len(text)
    assert done.out.endswith(
        "\n" + "=" * 80 + "\n PROCESSAMENTO TERMINADO. Sucessos: 0 | Erros: 0\n" + "=" * 80 + "\n"
    )
    assert done.noted("rede"), "a leitura pública tentou a rede e foi barrada (não pulada)"
    log = stage.ingest_log()
    assert "code=CLI-FLOW-END" in log and "code=APP-STOP" in log  # encerrou com o log gravado até o fim


def test_cli_de_verdade_no_modo_real_sem_rede_falha_na_conexao_e_sai_com_zero(tmp_path: Path) -> None:
    """--cli --live contra ssh.invalid: falha de conexão com o P5, bloco final e código 0 (como o legado)."""
    stage = make_stage(tmp_path)
    done = stage.run("--cli", "--live")
    assert done.code == 0, done.err[-2000:]
    assert_stayed_in_the_terminal(stage, done)
    assert " INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: PRODUÇÃO/LIVE)\n" in done.out
    assert "\n[ERROR] Falha ao conectar ao servidor Archiware P5. Encerrando programa.\n" in done.out
    assert " PROCESSAMENTO TERMINADO. Sucessos: 0 | Erros: 0\n" in done.out
    assert done.noted("rede") == ["ssh.invalid"]  # só o SSH foi tentado; a planilha nem chegou a ser lida
    assert "Lendo dados da planilha" not in done.out


def test_scan_de_verdade_sem_rede_mostra_a_tabela_e_nao_fala_com_o_p5(tmp_path: Path) -> None:
    """--scan PASTA --auto-add sem credencial: tabela, inclusão recusada, código 0 e nenhum toque no P5."""
    stage = make_stage(tmp_path, credentials=False)
    project = tmp_path / "acervo" / "260105_PROJETO"
    project.mkdir(parents=True)
    (project / "a.bin").write_bytes(b"x" * 2048)
    done = stage.run("--scan", str(project), "--auto-add")
    assert done.code == 0, done.err[-2000:]
    assert_stayed_in_the_terminal(stage, done)
    assert f" VARREDURA E COMPARAÇÃO P5 / PLANILHA: {project}\n" in done.out
    assert "[INFO] Nenhum arquivo JSON configurado. Iniciando fluxo OAuth padrão via navegador..." in done.out
    assert "\nTotal de pastas analisadas: 1\n\n" in done.out
    assert f"{'Pasta':<45} | {'Status P5':<25} | {'Planilha':<20} | {'Tamanho':<10}\n" + "-" * 110 in done.out
    assert f" | {'Não Logado':<25} | {'Não Cadastrado':<20} | 0.0 GB\n" in done.out
    assert "\nInserindo 1 itens na planilha como 'AutoLogagem'...\n" in done.out
    assert "\nResultado: Falha de autenticação no Google Sheets ao tentar adicionar linhas.\n" in done.out
    # O cliente P5 do --scan nasce em simulação (main.py:450): nem SSH nem nsdchat, só a planilha é tentada.
    assert "ssh.invalid" not in done.noted("rede") and "p5.invalid" not in done.noted("rede")
    assert done.noted("processo") == [] or os.name == "nt"


def test_pasta_de_dados_impossivel_de_verdade_sai_com_1_e_sem_traceback(tmp_path: Path) -> None:
    """--data-dir que não pode ser criada (é um arquivo): uma linha de aviso, código 1 e nenhum traceback."""
    stage = make_stage(tmp_path)
    blocker = tmp_path / "arquivo-no-lugar-da-pasta"
    blocker.write_text("x", encoding="utf-8")
    for argv in (["--cli", "--ignore-schedule"], ["--scan", str(tmp_path)]):
        done = subprocess.run(  # noqa: S603 - comando montado pelo teste
            [sys.executable, "-m", "storio_archiver", *argv, "--data-dir", str(blocker)],
            env=stage.env(),
            capture_output=True,
            timeout=TIMEOUT,
            check=False,
        )
        out, err = done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
        assert done.returncode == 1, err[-2000:]
        assert out.startswith("Não foi possível preparar a pasta de dados do Storio-Archiver: ")
        assert "Traceback" not in out + err and len(out.splitlines()) == 1
    assert blocker.read_text(encoding="utf-8") == "x"
    assert not [kind for kind, _detail in stage.notes() if kind in ("porta", "trava", "rede")]


@pytest.mark.skipif(
    os.name == "nt", reason="o erro do pipe fechado no Windows não foi conferido em máquina real"
)
def test_diferenca_terminal_que_morre_nao_muda_o_codigo_de_saida(tmp_path: Path) -> None:
    """Terminal ligado a um pipe sem leitor ("| true"): o fluxo vai até o fim e sai com 0, sem erro solto."""
    stage = make_stage(tmp_path)
    read_fd, write_fd = os.pipe()
    os.close(read_fd)  # o leitor já foi embora: a primeira escrita do app no terminal falha
    try:
        done = subprocess.run(  # noqa: S603 - comando montado pelo teste
            stage.command("--cli", "--ignore-schedule"),
            env=stage.env(),
            stdout=write_fd,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT,
            check=False,
        )
    finally:
        os.close(write_fd)
    err = done.stderr.decode("utf-8", "replace")
    # O legado morria com BrokenPipeError no meio do fluxo; sem a correção, o app novo ia até o fim mas o
    # Python saía com 120 e "Exception ignored ... BrokenPipeError" ao descarregar a saída.
    assert done.returncode == 0, err[-2000:]
    assert "BrokenPipeError" not in err and "Exception ignored" not in err and "Traceback" not in err
    log = stage.ingest_log()
    assert "code=FLOW-SHEET-INVALID-END" in log and "code=CLI-FLOW-END" in log and "code=APP-STOP" in log
