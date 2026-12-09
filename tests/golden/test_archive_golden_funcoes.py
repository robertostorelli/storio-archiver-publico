"""Golden das funções de apoio do fluxo: is_within_schedule, get_local_folder_info e as assinaturas."""

from __future__ import annotations

import inspect
import os
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.archive.flow import run_backup_flow
from storio_archiver.archive.local_scan import get_local_folder_info
from storio_archiver.archive.schedule import is_within_schedule

from .archive_support import (
    DEFAULT,
    describe_signature,
    first_difference,
    run_legacy,
    run_new_local,
    run_new_schedule,
)
from .harness import create_sandbox

CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
JANELAS = {
    "noite": ("21:00", "06:00"),
    "dia": ("08:00", "18:00"),
    "igual": ("10:00", "10:00"),
    "minuto": ("23:59", "00:00"),
    "dia_inteiro": ("00:00", "23:59"),
    "com_espacos": (" 21:00 ", "\t06:00\n"),
    "um_digito": ("9:5", "17:30"),
}
HORAS = (
    "00:00:00",
    "00:00:01",
    "05:59:59",
    "06:00:00",
    "06:00:01",
    "07:59:59",
    "08:00:00",
    "09:05:00",
    "10:00:00",
    "12:00:00",
    "17:30:00",
    "18:00:00",
    "18:00:01",
    "20:59:59",
    "21:00:00",
    "23:59:00",
    "23:59:59",
)
INVALIDOS: dict[str, tuple[Any, Any]] = {
    "inicio_vazio": ("", "06:00"),
    "fim_vazio": ("21:00", ""),
    "sem_minutos": ("21", "06:00"),
    "com_segundos": ("21:00:00", "06:00"),
    "hora_24": ("24:00", "06:00"),
    "minuto_60": ("21:60", "06:00"),
    "letras": ("vinte:uma", "06:00"),
    "negativo": ("-1:00", "06:00"),
    "ponto": ("21.00", "06.00"),
    "none": (None, "06:00"),
    "numero": (2100, 600),
    "fim_invalido_inicio_valido": ("21:00", "6h"),
}


def schedule_cases() -> dict[str, list[Any]]:
    """Monta a matriz de casos: cada janela em cada hora, mais os horários inválidos ao meio-dia."""
    cases: dict[str, list[Any]] = {}
    for window, (start, end) in JANELAS.items():
        for hour in HORAS:
            cases[f"{window}@{hour}"] = [start, end, hour]
    for name, (start, end) in INVALIDOS.items():
        cases[f"invalido_{name}"] = [start, end, "12:00:00"]
    return cases


def make_tree(root: Path) -> dict[str, str]:
    """Cria as pastas dos casos e devolve nome -> caminho (atalhos só onde o sistema permite)."""
    folder = root / "260110 PASTA ação"
    (folder / "sub" / "mais fundo").mkdir(parents=True)
    (folder / "vazia").mkdir()
    sizes = {
        "a.mov": 1500,
        "b.wav": 0,
        "c.txt": 10,
        "sub/d ç.mxf": 4096,
        "sub/e.bin": 1,
        "sub/mais fundo/f.txt": 7,
    }
    for name, size in sizes.items():
        (folder / name).write_bytes(b"x" * size)
    paths = {
        "pasta": str(folder),
        "pasta_com_barra_final": str(folder) + os.sep,
        # Caminho não normalizado: o log do legado mostra o caminho RESOLVIDO (folder_path.resolve()).
        "pasta_por_ponto_ponto": str(folder / "sub" / ".."),
        "vazia": str(folder / "vazia"),
        "arquivo": str(folder / "a.mov"),
        "ausente": str(root / "não existe"),
    }
    links = root / "com atalhos"
    links.mkdir()
    (links / "real.bin").write_bytes(b"y" * 300)
    try:
        (links / "atalho_para_arquivo").symlink_to(links / "real.bin")
        (links / "atalho_quebrado").symlink_to(root / "sumiu.bin")
        (links / "atalho_para_pasta").symlink_to(folder, target_is_directory=True)
    except (OSError, NotImplementedError):
        return paths  # sem permissão para criar atalhos (Windows sem modo desenvolvedor): caso fica de fora
    paths["atalhos"] = str(links)
    return paths


def local_cases(paths: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Monta os casos da leitura local: cada pasta em produção e em simulação, e os passos do relógio."""
    cases: dict[str, dict[str, Any]] = {}
    for name, path in paths.items():
        for dry_run in (False, True):
            cases[f"{name}/{'simulacao' if dry_run else 'producao'}"] = {"path": path, "dry_run": dry_run}
    for step in (0.2, 0.4, 0.5, 1.0, 2.5):
        cases[f"pasta/relogio_{step}"] = {"path": paths["pasta"], "dry_run": False, "time_step": step}
    cases["pasta/sem_callback"] = {"path": paths["pasta"], "dry_run": False, "callback": False}
    cases["ausente/simulacao_sem_callback"] = {"path": paths["ausente"], "dry_run": True, "callback": False}
    return cases


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda no legado, em subprocessos isolados (um por vez), a matriz do agendador e a leitura local."""
    root = tmp_path_factory.mktemp("archive_funcoes")
    cases = local_cases(make_tree(root))
    sandbox = create_sandbox(root, config_ini=CONFIG_INI)
    return {
        "schedule": run_legacy(sandbox, "legacy_schedule_batch", schedule_cases()),
        "local_cases": cases,
        "local": run_legacy(sandbox, "legacy_local_batch", cases),
        "api": run_legacy(sandbox, "legacy_api", {}),
    }


@pytest.mark.parametrize("name", sorted(schedule_cases()))
def test_is_within_schedule_igual_ao_legado(golden: dict[str, Any], name: str) -> None:
    """Mesmo (ativo, mensagem), mesma leitura da hora e mesma linha DEBUG nos horários inválidos."""
    start, end, now = schedule_cases()[name]
    difference = first_difference(golden["schedule"][name], run_new_schedule(start, end, now))
    assert not difference, f"caso {name!r}: legado e novo divergem em {difference}"


def test_matriz_do_agendador_cobre_dentro_fora_e_invalido(golden: dict[str, Any]) -> None:
    """A matriz tem janelas ativas, inativas e horários inválidos (que liberam a execução)."""
    results = {name: case["result"] for name, case in golden["schedule"].items()}
    assert results["noite@23:59:59"] == [
        True,
        "Horário atual (23:59:59) - Janela configurada: 21:00 às 06:00",
    ]
    assert results["noite@06:00:00"][0] is True and results["noite@06:00:01"][0] is False
    assert results["dia@18:00:00"][0] is True and results["dia@18:00:01"][0] is False
    assert all(results[f"igual@{hour}"][0] is True for hour in HORAS)
    invalid = [value for name, value in results.items() if name.startswith("invalido_")]
    assert invalid == [[True, "Erro na validação do horário, liberando execução."]] * len(INVALIDOS)
    assert sum(1 for value in results.values() if value[0] is False) > 20


def test_leitura_local_igual_ao_legado(golden: dict[str, Any]) -> None:
    """Mesmo retorno, mesmos avisos de progresso (pelo relógio), mesmas leituras do relógio e mesmos logs."""
    assert len(golden["local_cases"]) >= 17
    for name, case in golden["local_cases"].items():
        new = run_new_local(case)
        new.pop("records")
        difference = first_difference(golden["local"][name], new)
        assert not difference, f"caso {name!r}: legado e novo divergem em {difference}"


def test_leitura_local_resultados_esperados(golden: dict[str, Any]) -> None:
    """Os casos exercitam o que prometem: soma, simulação de 250 GB, erro e avisos a cada segundo."""
    results = golden["local"]
    assert results["pasta/producao"]["result"] == [True, 5614, 6, ""]
    assert results["pasta_com_barra_final/producao"]["result"] == [True, 5614, 6, ""]
    assert results["pasta_por_ponto_ponto/producao"]["result"] == [True, 5614, 6, ""]
    resolved = [e[3] for e in results["pasta_por_ponto_ponto/producao"]["entries"] if e[0] == "log"][0]
    assert (
        resolved.startswith("resolved_path='") and ".." not in resolved
    )  # o detalhe traz o caminho resolvido
    assert results["vazia/producao"]["result"] == [True, 0, 0, ""]
    assert results["ausente/simulacao"]["result"] == [True, 250 * 1024**3, 1500, ""]
    assert results["arquivo/simulacao"]["result"] == [True, 250 * 1024**3, 1500, ""]
    path = golden["local_cases"]["ausente/producao"]["path"]
    error = f"Caminho local '{path}' não existe ou não é um diretório."
    assert results["ausente/producao"]["result"] == [False, 0, 0, error]
    assert [e for e in results["ausente/simulacao"]["entries"] if e[0] == "callback"] == [
        ["callback", 1500, 250 * 1024**3]
    ]
    ticks = {name: sum(1 for e in results[name]["entries"] if e[0] == "callback") for name in results}
    # Relógio parado: só o primeiro arquivo avisa (a conta parte de zero) e há o aviso final.
    assert ticks["pasta/producao"] == 2
    assert ticks["pasta/relogio_0.5"] == 3 + 1  # 6 arquivos: avisam o 1º, o 3º e o 5º, mais o aviso final
    assert ticks["pasta/relogio_2.5"] == 6 + 1  # todo arquivo avisa
    assert ticks["pasta/sem_callback"] == 0
    assert sum(1 for e in results["pasta/producao"]["entries"] if e[0] == "time") == 6
    if "atalhos/producao" in results:
        assert results["atalhos/producao"]["result"] == [True, 300, 1, ""]


def test_assinaturas_espelham_o_legado(golden: dict[str, Any]) -> None:
    """Os parâmetros do legado continuam com o mesmo nome, ordem e padrão; os novos vêm depois."""
    api = golden["api"]
    flow = describe_signature(run_backup_flow)
    assert flow[: len(api["run_backup_flow"])] == api["run_backup_flow"]
    assert flow[len(api["run_backup_flow"]) :] == [["deps", "KEYWORD_ONLY", DEFAULT]]
    local = describe_signature(get_local_folder_info)
    assert local[: len(api["get_local_folder_info"])] == api["get_local_folder_info"]
    assert [item[:2] for item in local[3:]] == [["clock", "KEYWORD_ONLY"], ["path_map", "KEYWORD_ONLY"]]
    schedule = describe_signature(is_within_schedule)
    assert schedule[:2] == api["is_within_schedule"]
    assert schedule[2:] == [["now", "POSITIONAL_OR_KEYWORD", DEFAULT]]
    assert inspect.signature(run_backup_flow).return_annotation in ("None", None)
