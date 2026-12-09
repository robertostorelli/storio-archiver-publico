"""Golden do fluxo de gravação por SORTEIO: cenários aleatórios (com semente fixa) no legado e no app novo.

Os outros goldens têm cenários escolhidos a dedo; este sorteia combinações que ninguém escolheu: grade
com caminhos e status variados, respostas roteirizadas de falha em pontos diferentes, exceções, janela e
hora de início nas bordas, e gatilhos que trocam a configuração (a do agendador e a que não é dele),
editam a planilha ou levantam exceção em qualquer evento, espera, chamada ou criação. A semente é fixa
(o sorteio é o mesmo em todo sistema e toda execução) e a comparação é a da lista inteira, como nos
outros goldens. Todo cenário tem sentinela (`end_at_sleep`), então nenhum fica sem fim.
"""

from __future__ import annotations

import random
from typing import Any

import pytest

from .archive_support import END_OF_SCRIPT, RETURNED, at, compare, run_legacy, scenario
from .harness import create_sandbox

CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
SEMENTES = (20260105, 31337)
POR_SEMENTE = 150
CAMINHOS = [
    "Y:\\P\\A",
    "Y:\\P\\B com espaço",
    '"Y:\\P\\C"',
    " 'Y:\\P\\D' ",
    "",
    "nan",
    None,
    "NULL",
    "\\\\srv\\compartilhado\\E",
    "  ",
]
STATUS = [
    "Processar",
    " processar ",
    "AutoLogagem",
    "Logado",
    "LOGADO ",
    "Concluido",
    "",
    None,
    "Erro",
    "Pausa",
]
STATUS_VIVO = [None, "", "  ", "Processar", "Logado", "Concluido", " AUTOLOGAGEM ", "Cancelado", "logado"]
HORARIOS = ["21:00", "06:00", "08:00", "18:00", "10:00", "25:61", "", " 21 : 00 ", "00:00", "23:59", "x"]
INICIOS = [
    "12:00:00",
    "20:59:52",
    "20:59:58",
    "21:00:00",
    "05:58:30",
    "05:59:58",
    "06:00:00",
    "06:00:01",
    "23:59:57",
    "07:59:58",
    "17:59:00",
    "18:00:00",
    "00:00:00",
]
PONTOS = [
    "event",
    "sleep",
    "reader",
    "writer",
    "local",
    "new.reader",
    "new.writer",
    "event.LOG",
    "event.START_ITEM",
    "event.ITEM_COMPLETE",
    "event.WAITING_SCHEDULE",
    "event.JOB_PROGRESS",
    "event.SCANNING",
    "reader.get_status_of_row",
    "writer.monitor_job",
]
EXCECOES = ["RuntimeError: caiu", "OSError: rede", "ValueError: estranho", "KeyError: chave"]
# Chaves que não são do agendador: o legado também as relê a cada uso (ver test_archive_golden_bordas.py).
FORA_DO_AGENDADOR: dict[str, Any] = {
    "p5_ip": "198.51.100.7",
    "p5_user": "fulano",
    "p5_volume": "/Volumes/outro",
    "use_ssh": True,
    "ssh_host": "198.51.100.8",
    "ssh_user": "outro",
    "spreadsheet_id": "OUTRO-ID-FALSO-PLANILHA-9876543210",
    "spreadsheet_page": "Outra aba",
    "google_creds_path": "C:\\Storio\\dados\\outra-chave-sintetica.json",
    "lto_write_speed_mb": 80.0,
    "lto_file_overhead": 0.5,
}


def chance(rng: random.Random, probability: float) -> bool:
    """Sorteia verdadeiro com a probabilidade dada."""
    return rng.random() < probability


def drawn_config(rng: random.Random) -> dict[str, Any]:
    """Sorteia uma troca de configuração: agendador, Processar Logado e, às vezes, uma chave de fora dele."""
    changes: dict[str, Any] = {}
    if chance(rng, 0.6):
        changes["scheduler_enabled"] = chance(rng, 0.6)
    if chance(rng, 0.4):
        changes["scheduler_start"] = rng.choice(HORARIOS)
    if chance(rng, 0.4):
        changes["scheduler_end"] = rng.choice(HORARIOS)
    if chance(rng, 0.4):
        changes["processar_logado"] = chance(rng, 0.5)
    if chance(rng, 0.5):
        key = rng.choice(sorted(FORA_DO_AGENDADOR))
        changes[key] = FORA_DO_AGENDADOR[key]
    return changes


def drawn_failures(rng: random.Random) -> dict[str, Any]:
    """Sorteia falhas roteirizadas do P5 e da planilha (em qual chamada cada uma acontece)."""
    script: dict[str, Any] = {}
    when = ["1", "2", "3", "*"]
    if chance(rng, 0.2):
        script["writer.check_connection"] = {rng.choice(when): False}
    if chance(rng, 0.12):
        script["reader.read_data"] = {rng.choice(when): rng.choice(["none", {"raise": rng.choice(EXCECOES)}])}
    if chance(rng, 0.12):
        script["reader.validate_data"] = {rng.choice(when): False}
    if chance(rng, 0.2):
        script["local.info"] = {rng.choice(when): {"result": [False, 0, 0, "sumiu"], "ticks": []}}
    if chance(rng, 0.2):
        script["writer.check_tape_space"] = {rng.choice(when): [False, "cheio"]}
    if chance(rng, 0.2):
        script["writer.archive_folder"] = {rng.choice(when): [False, "sem job"]}
    if chance(rng, 0.2):
        script["reader.update_status"] = {rng.choice(when): False}
    if chance(rng, 0.1):
        script["reader.update_job_id"] = {rng.choice(when): False}
    if chance(rng, 0.08):
        script["writer.close"] = {rng.choice(when): {"raise": "OSError: fechar"}}
    return script


def drawn_script(rng: random.Random) -> dict[str, Any]:
    """Sorteia o roteiro: as falhas, o status vivo de algumas linhas, o fim do job e exceções do P5."""
    script = drawn_failures(rng)
    when = ["1", "2", "3", "*"]
    if chance(rng, 0.4):
        script["reader.get_status_of_row"] = {
            rng.choice(when): rng.choice(STATUS_VIVO) for _ in range(rng.randint(1, 3))
        }
    if chance(rng, 0.4):
        result = rng.choice([[True, "Concluido"], [False, "Erro"], [True, "Concluido com Alerta"]])
        took = rng.choice([1, 60, 100, 4000])  # 4000 s atravessa o fim da janela no meio do lote
        script["writer.monitor_job"] = {rng.choice(when): {"result": result, "took": took}}
    if chance(rng, 0.06):
        method = rng.choice(["writer.convert_path", "writer.check_tape_space", "writer.archive_folder"])
        script[method] = {rng.choice(when): {"raise": rng.choice(EXCECOES)}}
    return script


def drawn_triggers(rng: random.Random) -> list[dict[str, Any]]:
    """Sorteia gatilhos: troca de configuração, edição da planilha ou exceção em um ponto qualquer."""
    triggers = []
    for _ in range(rng.choice([0, 0, 1, 1, 2, 3])):
        kind = rng.choice(PONTOS)
        count = rng.randint(1, 12 if kind in ("event", "event.LOG") else 4)
        roll = rng.random()
        if roll < 0.75:
            triggers.append(at(kind, count, set=drawn_config(rng)))
        elif roll < 0.92:
            triggers.append(at(kind, count, grid=[[rng.randint(2, 6), rng.choice(STATUS[:6])]]))
        else:
            triggers.append(at(kind, count, **{"raise": rng.choice(EXCECOES)}))
    return triggers


def drawn_scenario(rng: random.Random) -> dict[str, Any]:
    """Sorteia um cenário completo (sempre com sentinela, para o fluxo com agendador terminar)."""
    grid = [[rng.choice(CAMINHOS), rng.choice(STATUS), ""] for _ in range(rng.choice([0, 1, 1, 2, 3, 4]))]
    usual = HORARIOS[:5]
    config = {
        "scheduler_enabled": chance(rng, 0.6),
        "scheduler_start": rng.choice(usual if chance(rng, 0.8) else HORARIOS),
        "scheduler_end": rng.choice(usual if chance(rng, 0.8) else HORARIOS),
        "processar_logado": chance(rng, 0.3),
    }
    dry_run = chance(rng, 0.3)
    return scenario(
        dry_run=dry_run,
        sheet_write=chance(rng, 0.3),
        ignore_schedule=chance(rng, 0.2),
        config=config,
        start=rng.choice(INICIOS),
        grid=grid,
        script=drawn_script(rng),
        triggers=drawn_triggers(rng),
        end_at_sleep=rng.randint(1, 6),
        # O cliente P5 de verdade só entra em simulação (fora dela ele tentaria abrir o nsdchat).
        writer="real" if dry_run and chance(rng, 0.15) else "scripted",
    )


def drawn_scenarios(seed: int) -> dict[str, dict[str, Any]]:
    """Devolve os cenários de uma semente (os mesmos em toda execução)."""
    rng = random.Random(seed)
    return {f"s{seed}_{index:03d}": drawn_scenario(rng) for index in range(POR_SEMENTE)}


@pytest.mark.parametrize("seed", SEMENTES)
def test_cenarios_sorteados_iguais_ao_legado(tmp_path_factory: pytest.TempPathFactory, seed: int) -> None:
    """Cada cenário sorteado dá, no legado e no app novo, a mesma lista de eventos, chamadas e logs."""
    scenarios = drawn_scenarios(seed)
    sandbox = create_sandbox(tmp_path_factory.mktemp("archive_sorteio"), config_ini=CONFIG_INI)
    legacy = run_legacy(sandbox, "legacy_flow_batch", scenarios)
    outcomes: dict[str, int] = {}
    waits = 0
    for name, data in scenarios.items():
        run = compare(legacy, name, data)
        kind = run.report["outcome"].split(":")[0].split(" ")[0]
        outcomes[kind] = outcomes.get(kind, 0) + 1
        waits += len(run.of("sleep"))
    # O sorteio precisa passar pelos três desfechos e por esperas de verdade (senão ele não prova nada).
    assert outcomes.get(RETURNED, 0) >= 30 and outcomes.get(END_OF_SCRIPT, 0) >= 30
    assert outcomes.get("exceção", 0) >= 5 and waits >= 100


def test_o_sorteio_e_o_mesmo_em_toda_execucao() -> None:
    """Semente fixa: os cenários não mudam entre execuções nem entre sistemas (o teste não é loteria)."""
    first, second = drawn_scenarios(SEMENTES[0]), drawn_scenarios(SEMENTES[0])
    assert first == second and len(first) == POR_SEMENTE
    assert drawn_scenarios(SEMENTES[1]) != first
    assert all(data["end_at_sleep"] for data in first.values())
    assert not any(data["writer"] == "real" and not data["dry_run"] for data in first.values())
