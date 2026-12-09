"""Golden do P5, teste de MUTAÇÃO: trocar ou tirar UM caractere do que vai ao nsdchat derruba o golden.

Prova que a comparação com o legado não é frouxa. Para cada função do app novo que monta o que é enviado
(lotes Tcl, o "exit" do stdin, o argv local, o comando remoto do SSH, o "id -u") o teste:

1. embrulha a função (em memória, com monkeypatch) e roda o cenário sem mexer em nada: tem de passar;
2. para CADA posição de CADA texto devolvido, troca o caractere (e, em outra rodada, apaga o caractere)
   e roda de novo a mesma comparação com o legado: tem de falhar. Posição que passa é golden frouxo.

O mesmo vale para as constantes que mandam no transporte e no laço (timeouts, esperas, limites, ordem dos
tipos de chave) e para a proc do catálogo, comparada com a lista que o scanner do legado monta.
"""

from __future__ import annotations

import functools
import itertools
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.p5 import client as client_module
from storio_archiver.p5 import tracker as tracker_module
from storio_archiver.p5.ops import completion, connection, monitor, submit, tape_space
from storio_archiver.p5.tcl import parsers, scripts
from storio_archiver.p5.transport import detect as detect_module
from storio_archiver.p5.transport import local as local_module
from storio_archiver.p5.transport import ssh as ssh_module
from storio_archiver.p5.transport.local import LocalTransport
from storio_archiver.p5.transport.ssh import SshTransport

from . import p5_support
from .p5_support import (
    KEY_FILE,
    REMOVE,
    call,
    compare,
    local_config,
    mon,
    run_legacy,
    run_legacy_catalog,
    run_new_catalog,
    scenario,
    ssh_config,
)

GIB = 1024**3
JOB = "12345"
ADDR = "% 203.0.113.9\n% \n"
POOL = "% pool1 1 LTO Archive {A001 A002} 2147483648 1024\n"
SRC = "/Volumes/acervo/01 CLIENTE/Ação {x} [y] $z;w"
CAT_A = "/Volumes/acervo/01_CLIENTE/260922_PROJETO"
CAT_B = "/Volumes/acervo/02 CLIENTE/a{b}c"
CONN = [call("check_connection")]
MONITOR = [call("monitor_job", JOB, GIB, 10, 120.0, 0.05, callback=True)]
# Decorrido dos três primeiros ciclos: 4,2 s, 10 s e 20,5 s (o log periódico sai com resto < 5 em 15 s).
TOOK = (4.2, 0.8, 5.5)
RUNNING = [
    {"stdout": mon("running", 1024 * n, n, "r" * 130), "took": TOOK[n - 1] if n <= len(TOOK) else 0.25}
    for n in range(1, 13)
]
DONE = [mon("completed", 2048, 2), "success\n"]
REPLACE, DELETE, DROP, SWAP = "troca", "apaga", "tira o item", "troca de lugar com o seguinte"

BASE: dict[str, dict[str, Any]] = {
    "conexao": scenario(CONN, [ADDR]),
    "fita": scenario([call("check_tape_space", "10002", GIB)], [POOL]),
    "submissao": scenario([call("archive_folder", "10002", "localhost", SRC)], ["% 12345\n"]),
    "monitor": scenario(MONITOR, [mon("waiting"), mon("running", 1024, 1), *DONE]),
}
CASOS: dict[str, dict[str, Any]] = {
    **BASE,
    **{name + "_ssh": {**case, "config": ssh_config()} for name, case in BASE.items()},
    "gravando": scenario(MONITOR, [*RUNNING, mon("waiting", 0, 0, "w" * 130), *DONE]),
    "unknown": scenario(MONITOR, [mon("unknown")] * 37),
    "conclusoes": scenario(
        MONITOR * 4,
        [
            *DONE,
            mon("finished", 1, 1),
            "warning\n",
            mon("stopped", 1, 1),
            "failure\n",
            mon("canceled"),
            "outro\n",
        ],
    ),
    "simulacao": scenario(
        [
            call("check_connection"),
            call("check_tape_space", "10002", GIB),
            call("archive_folder", "10002", "localhost", SRC),
            call("run_commands", ["x"]),
            call("monitor_job", "99999", GIB, 10, 120.0, 0.05, callback=True),
        ],
        dry_run=True,
    ),
    "chaves": scenario(CONN, [], ssh_config(ssh_key_path=KEY_FILE), existing=[KEY_FILE], ssh={"keys": {}}),
    "ssh_padroes": scenario(CONN, [ADDR], {"use_ssh": True}),
    "ssh_stderr_longo": scenario(CONN, [{"stdout": ADDR, "stderr": "aviso " * 60}], ssh_config()),
    "ecos": scenario(CONN, ["203.0.113.9\nif {1} {}\nexit\n"]),
    "prefixo_parecido": scenario(MONITOR, ["P5_MONITOR|running|1024|1|x\n", *DONE]),
    "prompt_colado": scenario(MONITOR, ["%P5_MON|running|1024|1|x\n", *DONE]),
    "ssh_sem_caminho_do_nsdchat": scenario(CONN, [ADDR], ssh_config(ssh_nsdchat_path=REMOVE)),
    "local_loopback": scenario(CONN * 2, [ADDR] * 2, local_config(ip="127.0.0.1")),
    "local_localhost": scenario(CONN, [ADDR], local_config(ip="localhost")),
    "nsdchat_no_windows": scenario(CONN, [ADDR], existing=[detect_module.WINDOWS_PATHS[2]], os_name="nt"),
    "nsdchat_no_unix": scenario(CONN, [ADDR], existing=[detect_module.UNIX_PATHS[1]], os_name="posix"),
    "nsdchat_pelo_ambiente": scenario(
        CONN, [ADDR], existing=["/opt/aw/nsdchat"], env={"NSDCHAT_PATH": "/opt/aw/nsdchat"}
    ),
    "historico": scenario([call("run_commands", [f"lote {n}"]) for n in range(32)], ["ok\n"] * 32),
    "caminhos": scenario(
        [call("convert_path", "Y:\\a\\b"), call("convert_path", "/Volumes/x")],
        config=local_config(volume=REMOVE),
    ),
}
CATALOGO: dict[str, dict[str, Any]] = {
    "consulta": {
        "paths": [CAT_A, CAT_B],
        "path_to_job": {CAT_A: "11267", CAT_B: "(Manual) 11268"},
        "stdout": f"RESULT|{CAT_A}|indexed|A001 A002|1758500000|100\nRESULT|{CAT_B}|unknown|||0\n",
        "success": True,
    }
}

# (cenário, dono do nome, nome): funções que devolvem o que é enviado; cada caractere é mutado.
FUNCOES: list[tuple[str, Any, str]] = [
    ("conexao", connection, "connection_commands"),
    ("conexao_ssh", connection, "connection_commands"),
    ("fita", tape_space, "tape_space_commands"),
    ("fita_ssh", tape_space, "tape_space_commands"),
    ("submissao", submit, "archive_commands"),
    ("submissao_ssh", submit, "archive_commands"),
    ("monitor", monitor, "monitor_commands"),
    ("monitor_ssh", monitor, "monitor_commands"),
    ("monitor", completion, "completion_commands"),
    ("monitor_ssh", completion, "completion_commands"),
    ("conexao", local_module, "build_stdin"),
    ("conexao_ssh", ssh_module, "build_stdin"),
    ("conexao", LocalTransport, "build_args"),
    ("conexao_ssh", SshTransport, "remote_command"),
]
# (cenário, dono, nome, valor mutado): constantes que mandam no transporte, no laço e nos retornos.
CONSTANTES: list[tuple[str, Any, str, Any]] = [
    ("conexao_ssh", ssh_module, "ROOT_CHECK_COMMAND", "id -U"),
    ("conexao_ssh", ssh_module, "ROOT_CHECK_COMMAND", "id  -u"),
    ("conexao_ssh", ssh_module, "CONNECT_TIMEOUT", 16),
    ("conexao_ssh", ssh_module, "CONNECT_TIMEOUT", 15.0),
    ("conexao_ssh", ssh_module, "EXEC_TIMEOUT", 29),
    ("conexao_ssh", ssh_module, "EXEC_TIMEOUT", 30.0),
    ("ssh_stderr_longo", ssh_module, "STDERR_SAMPLE", 199),
    ("ssh_stderr_longo", ssh_module, "STDERR_SAMPLE", 201),
    ("ssh_padroes", ssh_module, "DEFAULT_HOST", "192.168.1.12"),
    ("ssh_padroes", ssh_module, "DEFAULT_PORT", 2222),
    ("ssh_padroes", ssh_module, "DEFAULT_USER", "administrator"),
    ("ssh_padroes", ssh_module, "DEFAULT_NSDCHAT", "/usr/local/aw/bin/nsdchat "),
    ("ssh_sem_caminho_do_nsdchat", ssh_module, "DEFAULT_NSDCHAT", "/usr/local/bin/nsdchat"),
    ("conexao_ssh", ssh_module, "LOOPBACK", "localhost"),
    ("local_loopback", local_module, "LOCAL_HOSTS", ("localhost",)),
    ("local_localhost", local_module, "LOCAL_HOSTS", ("127.0.0.1",)),
    ("conexao", local_module, "LOCAL_HOSTS", ("localhost", "127.0.0.1", "203.0.113.9")),
    ("conexao", detect_module, "FALLBACK", "nsdchat.exe"),
    ("nsdchat_no_windows", detect_module, "WINDOWS_PATHS", detect_module.WINDOWS_PATHS[:2]),
    ("nsdchat_no_unix", detect_module, "UNIX_PATHS", detect_module.UNIX_PATHS[:1]),
    ("nsdchat_pelo_ambiente", detect_module, "ENV_VAR", "NSDCHAT"),
    ("monitor", monitor, "POLL_SECONDS", 6),
    ("monitor", monitor, "POLL_SECONDS", 5.0),
    ("simulacao", monitor, "SIMULATION_STEP_SECONDS", 1),
    ("simulacao", monitor, "SIMULATION_STEP_SECONDS", 0.25),
    ("unknown", monitor, "MAX_UNKNOWN_RETRIES", 35),
    ("unknown", monitor, "MAX_UNKNOWN_RETRIES", 37),
    ("gravando", monitor, "LOG_EVERY_SECONDS", 16),
    ("gravando", monitor, "LOG_WINDOW_SECONDS", 4),
    ("gravando", monitor, "LOG_WINDOW_SECONDS", 6),
    ("gravando", monitor, "REPORT_SAMPLE", 119),
    ("gravando", monitor, "REPORT_SAMPLE", 121),
    ("conclusoes", monitor, "DONE_STATUSES", ("completed",)),
    ("conclusoes", monitor, "STOPPED_STATUSES", ("canceled", "terminated")),
    ("conclusoes", monitor, "STOPPED_STATUSES", ("terminated", "stopped")),
    ("gravando", monitor, "RUNNING_STATUSES", ("started",)),
    ("gravando", monitor, "WAITING_STATUSES", ("pending", "scheduled", "queued", "hold")),
    ("conclusoes", completion, "STATUS_OK", "Concluído"),
    ("conclusoes", completion, "STATUS_WARNING", "Concluido com alerta"),
    ("conclusoes", completion, "STATUS_ERROR", "erro"),
    ("conclusoes", completion, "STATUS_UNKNOWN", "Estado nao identificado"),
    ("conclusoes", completion, "FAILURE_CODES", ("exception",)),
    ("unknown", monitor, "STATUS_UNKNOWN", "Estado nao identificado"),
    ("simulacao", monitor, "STATUS_OK", "Concluído"),
    ("simulacao", submit, "MOCK_JOB_ID", "99998"),
    ("simulacao", client_module, "MOCK_OUTPUT", "Mock output for dry run."),
    ("simulacao", tape_space, "SIMULATED_OK", "Fita online e espaço suficiente (Simulado)"),
    ("fita", tape_space, "GIB", 1000**3),
    ("conexao", connection, "ACTION", "Validando conectividade com o servidor P5."),
    ("historico", tracker_module, "HISTORY_LIMIT", 29),
    ("historico", tracker_module, "HISTORY_LIMIT", 31),
    ("historico", tracker_module, "COMMAND_TIME_FORMAT", "%d/%m/%Y %H:%M:%S"),
    ("monitor", tracker_module, "JOB_TIME_FORMAT", "%H-%M-%S"),
    ("simulacao", tracker_module, "IDLE_ACTION", "Ocioso"),
    ("caminhos", tracker_module, "INITIAL_STATUS", "Ok"),
    ("caminhos", client_module.pathmap, "DEFAULT_VOLUME", "/Volumes/volume_ocf2"),
    ("prefixo_parecido", parsers, "MONITOR_PREFIX", "P5_MON"),
    ("prompt_colado", parsers, "PROMPT", "% "),
    ("monitor", parsers, "FALLBACK_STATUSES", ("unknown", "")),
    ("ecos", parsers, "ECHO_PREFIXES", ("set ", "catch ")),
]


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_mutacao")
    return run_legacy(base, CASOS)


@pytest.fixture(scope="module")
def legado_catalogo(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda a consulta ao catálogo no scanner do legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_mutacao_catalogo")
    return run_legacy_catalog(base, CATALOGO)


def mutate_text(text: str, position: int, operation: str) -> str:
    """Troca (por um caractere garantidamente diferente) ou apaga o caractere da posição dada."""
    if operation == DELETE:
        return text[:position] + text[position + 1 :]
    return text[:position] + ("~" if text[position] != "~" else "^") + text[position + 1 :]


def texts_of(result: Any) -> list[str]:
    """Devolve os textos enviados que a função montou: a lista, o texto, ou o 1º item da tupla."""
    main = result[0] if isinstance(result, tuple) else result
    return [main] if isinstance(main, str) else list(main)


def rebuild(result: Any, texts: list[str]) -> Any:
    """Monta de volta o retorno da função, no mesmo formato, com os textos (mutados) dados."""
    main = result[0] if isinstance(result, tuple) else result
    changed: Any = texts[0] if isinstance(main, str) else texts
    return (changed, *result[1:]) if isinstance(result, tuple) else changed


class Mutavel:
    """Embrulha uma função do app novo e, quando armada, muta um caractere (ou um item) do que ela devolve."""

    def __init__(self, original: Any) -> None:
        """Guarda a função original; começa desarmada."""
        self.original = original
        self.calls: list[list[str]] = []
        self.edit: tuple[int, int, str] | None = None
        self.is_text = False

    def __get__(self, instance: Any, owner: Any = None) -> Any:
        """Permite embrulhar método: devolve a chamada já ligada à instância."""
        return self if instance is None else functools.partial(self, instance)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Chama a original, anota o que ela devolveu e aplica a mutação armada (em toda chamada)."""
        result = self.original(*args, **kwargs)
        texts = texts_of(result)
        self.calls.append(list(texts))
        self.is_text = isinstance(result[0] if isinstance(result, tuple) else result, str)
        if self.edit is None:
            return result
        item, position, operation = self.edit
        if operation == DROP:
            del texts[item]
        elif operation == SWAP:
            texts[item], texts[item + 1] = texts[item + 1], texts[item]
        elif position < len(texts[item]):
            texts[item] = mutate_text(texts[item], position, operation)
        return rebuild(result, texts)


def edits_for(texts: list[str], single: bool) -> list[tuple[int, int, str]]:
    """Lista toda mutação possível: cada caractere trocado e apagado; em listas, item tirado e trocado."""
    edits = [
        (item, position, operation)
        for item, text in enumerate(texts)
        for position in range(len(text))
        for operation in (REPLACE, DELETE)
    ]
    if not single:
        edits += [(item, 0, DROP) for item in range(len(texts))]
        edits += [(item, 0, SWAP) for item in range(len(texts) - 1) if texts[item] != texts[item + 1]]
    return edits


def golden_catches(legado: dict[str, Any], case: str) -> bool:
    """Roda a comparação com o legado e diz se ela acusou diferença."""
    try:
        compare(legado, case, CASOS[case])
    except AssertionError:
        return True
    return False


@pytest.mark.parametrize(("case", "owner", "name"), FUNCOES, ids=[f"{s[2]}:{s[0]}" for s in FUNCOES])
def test_mutacao_de_um_caractere_do_que_e_enviado_derruba_o_golden(
    case: str, owner: Any, name: str, legado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Qualquer caractere trocado ou apagado (e qualquer comando tirado ou fora de ordem) é pego."""
    wrapper = Mutavel(vars(owner)[name])
    monkeypatch.setattr(owner, name, wrapper)
    assert not golden_catches(legado, case), "sem mutação o cenário tem de ser igual ao legado"
    sent = wrapper.calls[0]
    edits = edits_for(sent, single=wrapper.is_text)
    assert len(edits) >= 2 * sum(len(text) for text in sent) > 0
    survivors = []
    for edit in edits:
        wrapper.edit = edit
        if not golden_catches(legado, case):
            survivors.append((edit, sent[edit[0]]))
    assert not survivors, f"golden frouxo: {len(survivors)} mutações passaram; a primeira: {survivors[0]}"


def test_mutacao_so_em_um_ciclo_do_monitor_tambem_e_pega(
    legado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Um caractere trocado só no lote de UM ciclo (do 1º ao último) já derruba o golden."""
    original = monitor.monitor_commands
    cycles = len(CASOS["gravando"]["responses"]) - 1
    for cycle in range(1, cycles + 1):
        counter = itertools.count(1)
        only = functools.partial(_mutate_one_call, original, counter, cycle)
        monkeypatch.setattr(monitor, "monitor_commands", only)
        assert golden_catches(legado, "gravando"), f"mutação só no ciclo {cycle} passou"
    monkeypatch.setattr(monitor, "monitor_commands", original)
    assert not golden_catches(legado, "gravando")


def _mutate_one_call(original: Any, counter: Any, target: int, job_id: str) -> list[str]:
    """Devolve o lote do monitor; só na chamada `target` troca o último caractere do último comando."""
    commands = original(job_id)
    if next(counter) == target:
        commands[-1] = mutate_text(commands[-1], len(commands[-1]) - 1, REPLACE)
    return commands


@pytest.mark.parametrize(
    ("case", "owner", "name", "value"), CONSTANTES, ids=[f"{c[2]}={c[3]!r}"[:60] for c in CONSTANTES]
)
def test_mutacao_de_constante_derruba_o_golden(
    case: str, owner: Any, name: str, value: Any, legado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Timeout, espera, limite, texto de retorno ou padrão diferente do legado é pego pelo golden."""
    assert vars(owner)[name] != value or type(vars(owner)[name]) is not type(value)
    assert not golden_catches(legado, case), "sem mutação o cenário tem de ser igual ao legado"
    monkeypatch.setattr(owner, name, value)
    assert golden_catches(legado, case), f"golden frouxo: {name}={value!r} passou no cenário {case!r}"


def test_mutacao_da_ordem_dos_tipos_de_chave_derruba_o_golden(
    legado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Só a ordem RSA, Ed25519, ECDSA, DSS do legado passa; qualquer outra ordem ou falta é pega."""
    original = ssh_module.KEY_CLASSES
    assert original == ("RSAKey", "Ed25519Key", "ECDSAKey", "DSSKey")
    assert not golden_catches(legado, "chaves")
    others = [order for order in itertools.permutations(original) if order != original]
    others += [original[:size] for size in range(len(original))] + [(*original, "RSAKey")]
    assert len(others) == 28
    for order in others:
        monkeypatch.setattr(ssh_module, "KEY_CLASSES", order)
        assert golden_catches(legado, "chaves"), f"ordem {order} passou"


def _catalog_catches(legado_catalogo: dict[str, Any]) -> bool:
    """Compara os comandos do catálogo (texto e bytes) com os do scanner do legado, como o golden faz."""
    legacy, new = legado_catalogo["consulta"], run_new_catalog(CATALOGO["consulta"])
    same = new["commands"] == legacy["commands"] and new["commands_hex"] == legacy["commands_hex"]
    return not same


def test_mutacao_de_um_caractere_da_proc_do_catalogo_derruba_o_golden(
    legado_catalogo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cada caractere da proc check_entry (trocado ou apagado) é pego pela comparação com o scanner."""
    proc = scripts.CHECK_ENTRY_PROC
    assert not _catalog_catches(legado_catalogo)
    survivors = []
    for position in range(len(proc)):
        for operation in (REPLACE, DELETE):
            monkeypatch.setattr(scripts, "CHECK_ENTRY_PROC", mutate_text(proc, position, operation))
            if not _catalog_catches(legado_catalogo):
                survivors.append((position, operation, proc[max(0, position - 20) : position + 20]))
    assert len(proc) > 1100 and not survivors, f"golden frouxo na proc do catálogo: {survivors[:3]}"


def test_mutacao_das_chamadas_check_entry_derruba_o_golden(
    legado_catalogo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cada caractere de cada "check_entry {caminho} {job}" (e a ordem das chamadas) é pego."""
    wrapper = Mutavel(scripts.catalog_commands)
    monkeypatch.setattr(p5_support, "catalog_commands", wrapper)
    assert not _catalog_catches(legado_catalogo)
    calls = wrapper.calls[0][1:]
    assert len(calls) == 2 and all(text.startswith("check_entry {") for text in calls)
    edits = [
        edit for edit in edits_for(wrapper.calls[0], single=False) if edit[0] > 0 or edit[2] in (DROP, SWAP)
    ]
    survivors = []
    for edit in edits:
        wrapper.edit = edit
        if not _catalog_catches(legado_catalogo):
            survivors.append(edit)
    assert len(edits) > 2 * sum(len(text) for text in calls) and not survivors, survivors[:3]
