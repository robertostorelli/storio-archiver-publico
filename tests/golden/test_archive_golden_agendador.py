"""Golden do fluxo de gravação COM agendador: esperas de 5 s e 300 s, janela e as variantes de espera.

Com o agendador ligado o fluxo do legado é um laço sem fim. Cada cenário diz em qual espera o roteiro
termina (`end_at_sleep`): o relógio falso levanta a exceção sentinela nessa espera, igual no legado e no
app novo, e a comparação da lista inteira (eventos, chamadas, esperas, horas lidas e logs) vai até ali.
A hora do relógio começa em `start` e anda com as esperas e com a duração roteirizada de cada job.
"""

from __future__ import annotations

from typing import Any

import pytest

from .archive_support import END_OF_SCRIPT, at, compare, run_legacy, scenario, secrets_in
from .harness import create_sandbox

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
GAMA = "Y:\\PROJETOS\\260103_GAMA_ação"
CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
UM_ITEM = [[ALFA, "Processar", ""]]
TRES_ITENS = [[ALFA, "Processar", ""], [BETA, "AutoLogagem", ""], [GAMA, "Processar", ""]]
COM_LOGADO = [[ALFA, "Logado", ""], [BETA, "Processar", ""], [GAMA, "logado ", ""]]
CONCLUIDA = [[ALFA, "Concluido", "9"]]
NOITE = {"scheduler_enabled": True, "scheduler_start": "21:00", "scheduler_end": "06:00"}
DIA = {"scheduler_enabled": True, "scheduler_start": "08:00", "scheduler_end": "18:00"}
PLAIN = "espera"


def agendado(
    sleeps: list[float], waits: list[str], **changes: Any
) -> tuple[dict[str, Any], list[float], list[str]]:
    """Monta um cenário com agendador que termina na última espera de `sleeps` (a sentinela)."""
    config = {**NOITE, **changes.pop("config", {})}
    data = scenario(config=config, end_at_sleep=changes.pop("end_at_sleep", len(sleeps)), **changes)
    return data, sleeps, waits


# nome -> (cenário, esperas na ordem, variante de cada WAITING_SCHEDULE na ordem)
CASOS: dict[str, tuple[dict[str, Any], list[float], list[str]]] = {
    "fora_da_janela": agendado([5, 5, 5, 5], [PLAIN] * 4, start="12:00:00", grid=UM_ITEM),
    "entrada_na_janela": agendado(
        [5, 5, 300, 300, 300],
        [PLAIN, PLAIN, "cycle_complete", "idle_waiting", "idle_waiting"],
        start="20:59:52",
        grid=UM_ITEM,
    ),
    "exatamente_no_inicio": agendado([300], ["cycle_complete"], start="21:00:00", grid=UM_ITEM),
    "um_segundo_antes_do_inicio": agendado(
        [5, 300], [PLAIN, "cycle_complete"], start="20:59:59", grid=UM_ITEM
    ),
    "cruza_a_meia_noite": agendado(
        [300, 300], ["cycle_complete", "cycle_complete"], start="23:59:58", grid=TRES_ITENS, dry_run=True
    ),
    "exatamente_no_fim": agendado(
        [300, 5, 5], ["idle_waiting", PLAIN, PLAIN], start="06:00:00", grid=CONCLUIDA
    ),
    "um_segundo_depois_do_fim": agendado([5, 5], [PLAIN, PLAIN], start="06:00:01", grid=UM_ITEM),
    "inicio_igual_ao_fim": agendado(
        [300, 300],
        ["cycle_complete", "idle_waiting"],
        start="03:00:00",
        grid=UM_ITEM,
        config={"scheduler_start": "10:00", "scheduler_end": "10:00"},
    ),
    "janela_no_mesmo_dia_entrando": agendado(
        [5, 300], [PLAIN, "cycle_complete"], start="07:59:57", grid=UM_ITEM, config=DIA
    ),
    "janela_no_mesmo_dia_no_fim_exato": agendado(
        [300, 5], ["idle_waiting", PLAIN], start="18:00:00", grid=CONCLUIDA, config=DIA
    ),
    "janela_no_mesmo_dia_depois_do_fim": agendado(
        [5, 5], [PLAIN, PLAIN], start="18:00:01", grid=UM_ITEM, config=DIA
    ),
    "horario_de_inicio_invalido": agendado(
        [300, 300],
        ["cycle_complete", "idle_waiting"],
        start="12:00:00",
        grid=TRES_ITENS,
        config={"scheduler_start": "25:61"},
    ),
    "horario_de_fim_invalido": agendado(
        [300], ["cycle_complete"], start="12:00:00", grid=UM_ITEM, config={"scheduler_end": "seis horas"}
    ),
    "horario_com_segundos": agendado(
        [300], ["idle_waiting"], start="12:00:00", grid=CONCLUIDA, config={"scheduler_start": "21:00:00"}
    ),
    "horario_vazio": agendado(
        [300], ["idle_waiting"], start="12:00:00", grid=CONCLUIDA, config={"scheduler_start": ""}
    ),
    "horario_com_espacos": agendado(
        [5, 5], [PLAIN, PLAIN], start="12:00:00", grid=UM_ITEM, config={"scheduler_start": " 21 : 00 "}
    ),
    "fim_da_janela_no_meio_do_lote": agendado(
        [5, 5, 5], ["paused_in_loop", PLAIN, PLAIN, PLAIN], start="05:58:30", grid=TRES_ITENS
    ),
    "fim_da_janela_antes_do_primeiro_item": agendado(
        [5, 5],
        ["paused_in_loop", PLAIN, PLAIN],
        start="05:59:59",
        grid=TRES_ITENS,
        triggers=[at("event.START", 1, set={"scheduler_end": "05:00"})],
    ),
    "ciclo_completo_recomeca": agendado(
        [300, 300, 300], ["cycle_complete", "idle_waiting", "idle_waiting"], start="22:00:00", grid=TRES_ITENS
    ),
    # Pendência preservada: em simulação sem escrita a planilha não muda e o lote é refeito a cada 5 minutos.
    "reprocessamento_em_simulacao": agendado(
        [300, 300, 300], ["cycle_complete"] * 3, start="22:00:00", grid=UM_ITEM, dry_run=True
    ),
    "reprocessamento_quando_a_planilha_nao_grava": agendado(
        [300, 300],
        ["cycle_complete"] * 2,
        start="22:00:00",
        grid=UM_ITEM,
        script={"reader.update_status": {"*": False}},
    ),
    "simulacao_com_escrita_nao_reprocessa": agendado(
        [300, 300],
        ["cycle_complete", "idle_waiting"],
        start="22:00:00",
        grid=UM_ITEM,
        dry_run=True,
        sheet_write=True,
    ),
    "fila_vazia": agendado([300, 300, 300], ["idle_waiting"] * 3, start="22:00:00", grid=CONCLUIDA),
    "erro_de_conexao": agendado(
        [300, 300, 300, 300],
        ["connection_error", "connection_error", "cycle_complete", "idle_waiting"],
        start="22:00:00",
        grid=UM_ITEM,
        script={"writer.check_connection": {"1": False, "2": False}},
    ),
    "erro_de_conexao_em_simulacao": agendado(
        [300],
        ["cycle_complete"],
        start="22:00:00",
        grid=UM_ITEM,
        dry_run=True,
        script={"writer.check_connection": {"*": False}},
    ),
    "erro_de_conexao_ate_a_janela_fechar": agendado(
        [300, 300, 5],
        ["connection_error", "connection_error", PLAIN],
        start="05:52:00",
        grid=UM_ITEM,
        script={"writer.check_connection": {"*": False}},
    ),
    "planilha_none": agendado(
        [300, 300, 300],
        ["sheet_error", "sheet_error", "cycle_complete"],
        start="22:00:00",
        grid=UM_ITEM,
        script={"reader.read_data": {"1": "none", "2": "none"}},
    ),
    "planilha_invalida": agendado(
        [300, 300],
        ["sheet_error", "cycle_complete"],
        start="22:00:00",
        grid=UM_ITEM,
        script={"reader.validate_data": {"1": False}},
    ),
    "processar_logado_desligado": agendado(
        [300, 300], ["cycle_complete", "idle_waiting"], start="22:00:00", grid=COM_LOGADO
    ),
    "processar_logado_ligado": agendado(
        [300, 300],
        ["cycle_complete", "idle_waiting"],
        start="22:00:00",
        grid=COM_LOGADO,
        config={"processar_logado": True},
    ),
    "itens_com_erro_nao_voltam": agendado(
        [300, 300],
        ["cycle_complete", "idle_waiting"],
        start="22:00:00",
        grid=TRES_ITENS,
        script={"writer.check_tape_space": {"2": [False, "Pool desabilitado"]}},
    ),
    "fechamento_levanta_depois_da_espera": agendado(
        [300, 300],
        ["idle_waiting", "idle_waiting"],
        start="22:00:00",
        grid=CONCLUIDA,
        script={"writer.close": {"1": {"raise": "OSError: falha ao fechar"}}},
    ),
    "excecao_no_segundo_ciclo": agendado(
        [300],
        ["idle_waiting"],
        start="22:00:00",
        grid=CONCLUIDA,
        end_at_sleep=9,
        script={"reader.read_data": {"2": {"raise": "RuntimeError: API fora do ar"}}},
    ),
    "cliente_p5_real_em_simulacao": agendado(
        [0.5] * 11 + [300] + [0.5] * 3,
        ["cycle_complete"],
        start="22:00:00",
        grid=UM_ITEM,
        dry_run=True,
        writer="real",
    ),
}
NOMES = sorted(CASOS)


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários no legado, em UM subprocesso isolado."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("archive_agendador"), config_ini=CONFIG_INI)
    return run_legacy(sandbox, "legacy_flow_batch", {name: case[0] for name, case in CASOS.items()})


def variant(payload: dict[str, Any]) -> str:
    """Devolve a variante de um WAITING_SCHEDULE: o nome da flag, ou "espera" quando não há nenhuma."""
    flags = sorted(set(payload) - {"start", "end", "now", "active"})
    return flags[0] if flags else PLAIN


@pytest.mark.parametrize("name", NOMES)
def test_fluxo_com_agendador_igual_ao_legado(legacy: dict[str, Any], name: str) -> None:
    """Mesma lista de eventos, chamadas, esperas e logs; e as esperas e variantes que o cenário promete."""
    data, sleeps, waits = CASOS[name]
    run = compare(legacy, name, data)
    assert [entry[1] for entry in run.of("sleep")] == sleeps
    waiting = [payload for _type, payload in run.events("WAITING_SCHEDULE")]
    assert [variant(payload) for payload in waiting] == waits
    assert all(payload["active"] is False for payload in waiting)
    assert secrets_in(run.of("log")) == [] and secrets_in([e for e in run.of("event") if e[1] == "LOG"]) == []
    if name != "excecao_no_segundo_ciclo":
        assert run.report["outcome"] == END_OF_SCRIPT


def test_espera_da_janela_repete_o_evento_e_registra_uma_vez(legacy: dict[str, Any]) -> None:
    """Fora da janela: WAITING_SCHEDULE a cada 5 s com a hora andando, e o aviso no log uma única vez."""
    run = compare(legacy, "fora_da_janela", CASOS["fora_da_janela"][0])
    waiting = [payload for _type, payload in run.events("WAITING_SCHEDULE")]
    assert [payload["now"] for payload in waiting] == ["12:00:00", "12:00:05", "12:00:10", "12:00:15"]
    assert [payload["start"] + "-" + payload["end"] for payload in waiting] == ["21:00-06:00"] * 4
    avisos = [entry for entry in run.of("log") if entry[2].startswith("Agendador ativo: Fora do horário")]
    assert len(avisos) == 1 and avisos[0][1] == "INFO"
    assert avisos[0][3] == "Horário atual (12:00:00) - Janela configurada: 21:00 às 06:00"
    assert run.of("new") == []  # nada é criado antes de a janela abrir


def test_entrada_na_janela_registra_a_retomada(legacy: dict[str, Any]) -> None:
    """Ao entrar na janela depois de esperar, o legado registra a retomada (SUCCESS) e segue o ciclo."""
    run = compare(legacy, "entrada_na_janela", CASOS["entrada_na_janela"][0])
    retomadas = [entry for entry in run.of("log") if entry[2].startswith("Horário de agendamento alcançado")]
    assert [entry[1] for entry in retomadas] == ["SUCCESS"]
    assert retomadas[0][3] == "Horário atual (21:00:02) - Janela configurada: 21:00 às 06:00"
    direto = compare(legacy, "exatamente_no_inicio", CASOS["exatamente_no_inicio"][0])
    assert [e for e in direto.of("log") if e[2].startswith("Horário de agendamento alcançado")] == []


def test_um_leitor_e_um_cliente_novos_por_ciclo_com_close_depois_da_espera(legacy: dict[str, Any]) -> None:
    """Cada ciclo cria leitor e cliente novos; o close() vem depois da espera de 300 s feita dentro do try."""
    run = compare(legacy, "erro_de_conexao", CASOS["erro_de_conexao"][0])
    created = [entry[1:3] for entry in run.of("new")]
    assert created == [
        ["reader", 1],
        ["writer", 1],
        ["reader", 2],
        ["writer", 2],
        ["reader", 3],
        ["writer", 3],
    ] + [
        ["reader", 4],
        ["writer", 4],
    ]
    order = [entry for entry in run.entries if entry[0] == "sleep" or entry[2:3] == ["close"]]
    assert order[:6] == [
        ["sleep", 300],
        ["writer", 1, "close", [], {}],
        ["sleep", 300],
        ["writer", 2, "close", [], {}],
        ["sleep", 300],
        ["writer", 3, "close", [], {}],
    ]
    # A sentinela levantada dentro da 4ª espera também passa pelo finally: o cliente 4 é fechado.
    assert order[6:] == [["sleep", 300], ["writer", 4, "close", [], {}]]


def test_fim_da_janela_no_meio_do_lote_pausa_sem_abortar_o_job(legacy: dict[str, Any]) -> None:
    """A janela só é conferida entre itens: o job em andamento termina; o lote pausa e volta a esperar."""
    run = compare(legacy, "fim_da_janela_no_meio_do_lote", CASOS["fim_da_janela_no_meio_do_lote"][0])
    assert [payload["status"] for _type, payload in run.events("ITEM_COMPLETE")] == ["Concluido", "Concluido"]
    assert [payload["index"] for _type, payload in run.events("START_ITEM")] == [1, 2]
    pausa = [entry for entry in run.of("log") if entry[2].startswith("Horário limite do agendador alcançado")]
    assert [entry[1] for entry in pausa] == ["WARNING"]
    assert pausa[0][2].endswith("(06:00). Pausando gravação até o próximo período operacional (21:00).")
    resumo = [entry[2] for entry in run.of("log") if entry[2].startswith("Processamento interrompido")]
    assert resumo == [
        "Processamento interrompido pelo agendador. Itens processados neste ciclo: Sucesso=2 | Erro=0. "
        "Retornando ao modo de espera do agendador."
    ]
    assert run.events("FINISHED") == []


def test_reprocessamento_em_simulacao_e_preservado(legacy: dict[str, Any]) -> None:
    """Pendência do plano: em simulação com agendador o mesmo item é "gravado" de novo a cada ciclo."""
    run = compare(legacy, "reprocessamento_em_simulacao", CASOS["reprocessamento_em_simulacao"][0])
    assert [payload["path"] for _type, payload in run.events("START_ITEM")] == [ALFA] * 3
    assert [payload["job_id"] for _type, payload in run.events("JOB_SUBMITTED")] == [
        "50001",
        "50002",
        "50003",
    ]


def test_horario_invalido_libera_e_registra_em_debug(legacy: dict[str, Any]) -> None:
    """Horário que não é HH:MM libera a execução; cada checagem deixa uma linha DEBUG com a exceção."""
    run = compare(legacy, "horario_de_inicio_invalido", CASOS["horario_de_inicio_invalido"][0])
    erros = [entry for entry in run.of("log") if entry[2] == "Erro ao verificar horário do agendador"]
    assert len(erros) == 5  # espera do ciclo 1, um por item (3) e espera do ciclo 2
    assert {entry[1] for entry in erros} == {"DEBUG"}
    assert all(entry[3].startswith("exception=") for entry in erros)
