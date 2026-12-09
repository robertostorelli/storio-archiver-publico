"""Prova de que o golden do fluxo "morde": cada alteração pequena no app novo aparece como diferença.

Cada mutante troca UMA coisa do pacote archive (uma espera, um texto, uma regra, uma ordem de chaves) só
durante o teste, em processo (monkeypatch). Para cada mutante, pelo menos um cenário do conjunto abaixo
precisa divergir do legado. Os mutantes não tiram esperas nem criam laços: todo cenário com agendador
termina na sentinela, e o mundo do cenário ainda tem teto de esperas e de registros.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.archive import (
    context,
    cycle,
    endings,
    events,
    flow,
    flowlog,
    item,
    local_scan,
    schedule,
    sheet_updater,
)

from .archive_support import first_difference, normalize_legacy, run_legacy, run_new, scenario
from .harness import create_sandbox

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
GAMA = "Y:\\PROJETOS\\260103_GAMA_ação"
CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
NOITE = {"scheduler_enabled": True, "scheduler_start": "21:00", "scheduler_end": "06:00"}
ITENS = [[ALFA, "Processar", ""], ['"' + BETA + '"', "AutoLogagem", ""], ["nan", "Processar", ""]]


def build_scenarios(root: Path) -> dict[str, dict[str, Any]]:
    """Monta o conjunto compacto de cenários que os mutantes precisam atravessar."""
    folder = root / "pasta real"
    folder.mkdir()
    for index in range(6):
        (folder / f"{index}.bin").write_bytes(b"x" * (index + 1))
    missing = str(root / "não existe")
    return {
        "itens": scenario(grid=ITENS),
        "ignorado": scenario(grid=ITENS[:1], config=NOITE, ignore_schedule=True),
        "simulacao": scenario(grid=ITENS, dry_run=True),
        "vivo_logado": scenario(grid=ITENS[:1], script={"reader.get_status_of_row": {"1": "Logado"}}),
        "com_logado": scenario(grid=[[ALFA, "Logado", ""], [GAMA, "Processar", ""]]),
        "agendador": scenario(config=NOITE, start="20:59:52", grid=ITENS[:2], end_at_sleep=4),
        "borda_da_janela": scenario(
            config=NOITE, start="06:00:00", grid=[[ALFA, "Concluido", "1"]], end_at_sleep=2
        ),
        "pausa": scenario(config=NOITE, start="05:58:30", grid=[[ALFA, "Processar", ""]] * 3, end_at_sleep=2),
        "sem_conexao": scenario(
            config=NOITE,
            start="22:00:00",
            grid=ITENS[:1],
            end_at_sleep=2,
            script={"writer.check_connection": {"1": False}},
        ),
        "sem_conexao_senha_curta": scenario(
            grid=ITENS[:1],
            config={"p5_password": "q7!", "ssh_password": "z9"},
            script={"writer.check_connection": {"1": False}},
        ),
        "disco": scenario(grid=[[str(folder), "Processar", ""]], local="real", time_step=0.4),
        "disco_ausente": scenario(grid=[[missing, "Processar", ""]], local="real", dry_run=True),
    }


def reordered_waiting(start: str, end: str, now: Any, flag: str | None = None) -> dict[str, Any]:
    """Mutante: o mesmo payload de WAITING_SCHEDULE com as chaves em outra ordem."""
    original = events.__dict__["_original_waiting"](start, end, now, flag)
    return dict(reversed(list(original.items())))


def exclusive_rule(start: Any, end: Any, current: Any) -> tuple[bool, str]:
    """Mutante: a janela deixa de incluir o instante exato do fim."""
    if start > end:
        return current >= start or current < end, schedule.RULE_OVERNIGHT
    return start <= current < end, schedule.RULE_SAME_DAY


def strip_only(cell: object) -> str:
    """Mutante: a limpeza do caminho deixa de tirar as aspas."""
    return str(cell).strip()


def always_with_logado(processar_logado: bool) -> list[str]:
    """Mutante: "logado" sempre é alvo, com ou sem Processar Logado."""
    return ["processar", "autologagem", "logado"]


def extra_key_complete(index: int, path: str, status: str) -> dict[str, Any]:
    """Mutante: ITEM_COMPLETE ganha uma chave a mais."""
    return {"index": index, "path": path, "status": status, "extra": True}


def do_nothing(*args: Any, **kwargs: Any) -> None:
    """Mutante: a etapa não faz nada."""


Patch = Callable[[pytest.MonkeyPatch], None]
MUTANTES: dict[str, Patch] = {
    "espera_de_4s": lambda mp: mp.setattr(schedule, "WAIT_POLL_SECONDS", 4),
    "espera_de_299s": lambda mp: mp.setattr(endings, "RETRY_SECONDS", 299),
    "linha_da_planilha_mais_1": lambda mp: mp.setattr(cycle, "ROW_OFFSET", 1),
    "nan_deixa_de_ser_invalido": lambda mp: mp.setattr(item, "INVALID_PATHS", ("none", "null", "")),
    "erro_com_maiuscula": lambda mp: mp.setattr(item, "ERRO_CAMINHO_INVALIDO", "Erro"),
    "processando_em_minusculas": lambda mp: mp.setattr(item, "PROCESSANDO", "processando"),
    "ordem_das_chaves_do_waiting": lambda mp: mp.setattr(events, "waiting_payload", reordered_waiting),
    "chave_a_mais_no_item_complete": lambda mp: mp.setattr(
        events, "item_complete_payload", extra_key_complete
    ),
    "simulacao_ignora_sheet_write": lambda mp: mp.setattr(
        sheet_updater.SheetUpdater, "simulated", property(lambda self: False)
    ),
    "progresso_a_cada_2s": lambda mp: mp.setattr(local_scan, "PROGRESS_INTERVAL_SECONDS", 2),
    "pasta_simulada_com_1000_arquivos": lambda mp: mp.setattr(local_scan, "MOCK_FILE_COUNT", 1000),
    "fim_da_janela_exclusivo": lambda mp: mp.setattr(schedule, "window_rule", exclusive_rule),
    "sem_close_do_cliente": lambda mp: mp.setattr(cycle, "_close_quietly", do_nothing),
    "texto_do_modo": lambda mp: mp.setattr(flow, "MODE_DRYRUN", "SIMULAÇÃO"),
    "filtro_sempre_com_logado": lambda mp: mp.setattr(cycle, "target_statuses", always_with_logado),
    "revalidacao_sempre_com_logado": lambda mp: mp.setattr(item, "target_statuses", always_with_logado),
    "ignore_schedule_nao_vale": lambda mp: mp.setattr(
        context.FlowRun, "scheduler_on", lambda self: bool(self.settings().scheduler_enabled)
    ),
    "senha_sem_mascara": lambda mp: mp.setattr(
        flowlog.FlowMasker, "p5_config", lambda self, config: dict(config)
    ),
    "caminho_sem_tirar_aspas": lambda mp: mp.setattr(cycle, "clean_path", strip_only),
    "texto_dos_status": lambda mp: mp.setattr(cycle, "STATUS_LABELS", ("'Processar'", "'Autologagem'")),
    "sem_marcar_processando": lambda mp: mp.setattr(item, "_mark_processing", do_nothing),
    "gb_decimal": lambda mp: mp.setattr(item, "GIB", 1000**3),
    "sem_evento_de_job": lambda mp: mp.setattr(events, "job_submitted_payload", lambda job_id, inferred: {}),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda o conjunto compacto no legado, em UM subprocesso isolado."""
    root = tmp_path_factory.mktemp("archive_sensibilidade")
    scenarios = build_scenarios(root)
    sandbox = create_sandbox(root, config_ini=CONFIG_INI)
    return scenarios, run_legacy(sandbox, "legacy_flow_batch", scenarios)


def differing(golden: tuple[dict[str, Any], dict[str, Any]]) -> list[str]:
    """Devolve os cenários em que o app novo (como estiver agora) diverge do legado."""
    scenarios, legacy = golden
    found = []
    for name, data in scenarios.items():
        old = normalize_legacy(legacy[name], data)
        if first_difference(old, run_new(data).report):
            found.append(name)
    return found


def test_sem_mutante_nenhum_cenario_diverge(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Ponto de partida: com o código como está, o conjunto compacto é idêntico ao legado."""
    assert differing(golden) == []


@pytest.mark.parametrize("name", sorted(MUTANTES))
def test_mutante_e_pego_pelo_golden(
    golden: tuple[dict[str, Any], dict[str, Any]], monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Uma alteração pequena no app novo faz pelo menos um cenário divergir do legado."""
    monkeypatch.setitem(events.__dict__, "_original_waiting", events.waiting_payload)
    MUTANTES[name](monkeypatch)
    assert differing(golden), f"o mutante {name!r} passou sem nenhuma diferença: falta cenário para ele"
