"""Integração do M2: o dublê FakeServices da web tem as mesmas chaves e métodos dos serviços reais."""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import apoio_servicos as fake
import pytest

from storio_archiver.core.awake import AwakeGuard
from storio_archiver.services.archive_service import ArchiveService
from storio_archiver.services.hub import Services
from storio_archiver.services.log_service import LogService
from storio_archiver.services.monitor_service import MonitorService
from storio_archiver.services.scan_service import ScanService
from storio_archiver.services.settings_service import SettingsService
from storio_archiver.services.sheet_watch import SheetWatch

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
PARES = [
    (fake.FakeArchive, ArchiveService),
    (fake.FakeScan, ScanService),
    (fake.FakeSettings, SettingsService),
    (fake.FakeMonitor, MonitorService),
    (fake.FakeLogs, LogService),
    (fake.FakeWatch, SheetWatch),
    (fake.FakeServices, Services),
]
REAIS = {
    "archive": ArchiveService,
    "scan": ScanService,
    "settings": SettingsService,
    "monitor": MonitorService,
    "logs": LogService,
    "watch": SheetWatch,
}
SO_DO_DUBLE = {"called"}  # o registro de chamadas do Recorder (não é método de serviço)
CHAMADA_DA_WEB = re.compile(r"services\.(archive|scan|settings|monitor|logs|watch)\.([a-z_]+)\(")
CHAMADA_DO_HUB = re.compile(r"services\.([a-z_]+)\(")


def chaves(valor: Any) -> Any:
    """Devolve a forma de um retrato: as chaves de cada dict, em qualquer profundidade."""
    if isinstance(valor, dict):
        return {chave: chaves(item) for chave, item in valor.items()}
    if isinstance(valor, list) and valor and isinstance(valor[0], dict):
        return [chaves(valor[0])]
    return None


def metodos_publicos(cls: type) -> dict[str, Any]:
    """Métodos públicos declarados pela classe (sem os herdados de object e do Recorder)."""
    return {
        nome: membro
        for nome, membro in inspect.getmembers(cls, inspect.isfunction)
        if not nome.startswith("_") and nome not in SO_DO_DUBLE
    }


def parametros(funcao: Any) -> list[tuple[str, Any, Any]]:
    """Nome, tipo de passagem e padrão de cada parâmetro (as anotações podem diferir no texto)."""
    return [(p.name, p.kind, p.default) for p in inspect.signature(funcao).parameters.values()]


def test_retrato_unico_tem_as_mesmas_chaves(real: SimpleNamespace) -> None:
    """flow, scan, settings, connection, warnings e listeners: a mesma forma no dublê e no real."""
    dublê = fake.FakeServices(store=real.runtime.store, config_file=real.runtime.paths.config_file)
    assert chaves(dublê.snapshot()) == chaves(real.services.snapshot())


@pytest.mark.parametrize("parte", ["flow", "scan", "settings", "connection", "warnings"])
def test_cada_parte_do_retrato_tem_as_mesmas_chaves(real: SimpleNamespace, parte: str) -> None:
    """Cada parte, conferida em separado para a falha dizer onde está a diferença."""
    dublê = fake.FakeServices(store=real.runtime.store, config_file=real.runtime.paths.config_file)
    assert sorted(dublê.snapshot()[parte]) == sorted(real.services.snapshot()[parte])


def test_retrato_do_monitor_e_da_conexao(real: SimpleNamespace) -> None:
    """O Monitor P5 e o resumo da conexão têm as chaves do dublê."""
    monitor = fake.FakeMonitor()
    assert sorted(monitor.snapshot()) == sorted(real.services.monitor.snapshot())
    assert sorted(monitor.connection()) == sorted(real.services.monitor.connection())


def test_colunas_historico_e_arquivos_de_log(real: SimpleNamespace) -> None:
    """Colunas da varredura, página do histórico e lista de arquivos têm a mesma forma."""
    scan, logs = fake.FakeScan(), fake.FakeLogs()
    assert chaves(scan.columns()) == chaves(real.services.scan.columns())
    assert [c["key"] for c in scan.columns()] == [c["key"] for c in real.services.scan.columns()]
    assert sorted(logs.history()) == sorted(real.services.logs.history())
    assert chaves(logs.files()) == chaves(real.services.logs.files())


def test_resultado_dos_metodos_que_devolvem_dict(real: SimpleNamespace, tmp_path: Path) -> None:
    """A importação do Bufalos devolve as mesmas chaves no dublê e no real (origem inexistente)."""
    feito = fake.FakeSettings().import_from_bufalos("x")
    real_feito = real.services.settings.import_from_bufalos(str(tmp_path / "nao-existe"))
    assert sorted(feito) == sorted(real_feito)


@pytest.mark.parametrize(("duble", "real_cls"), PARES, ids=[par[1].__name__ for par in PARES])
def test_metodos_do_duble_existem_no_real_com_os_mesmos_parametros(duble: type, real_cls: type) -> None:
    """Todo método do dublê existe no serviço real com os mesmos nomes, tipos de passagem e padrões."""
    reais = metodos_publicos(real_cls)
    faltam = sorted(set(metodos_publicos(duble)) - set(reais))
    assert not faltam, f"{real_cls.__name__} não tem {faltam}"
    diferentes = [
        nome
        for nome, funcao in metodos_publicos(duble).items()
        if parametros(funcao) != parametros(reais[nome])
    ]
    assert not diferentes, f"{real_cls.__name__}: parâmetros diferentes em {diferentes}"


def chamadas_da_web() -> tuple[set[tuple[str, str]], set[str]]:
    """Lê o código de web/ e devolve (parte, método) chamados em runtime.services e os métodos do hub."""
    partes: set[tuple[str, str]] = set()
    hub: set[str] = set()
    for arquivo in WEB.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        partes |= set(CHAMADA_DA_WEB.findall(texto))
        hub |= set(CHAMADA_DO_HUB.findall(texto))
    return partes, hub


def test_todo_metodo_que_as_rotas_chamam_existe_no_real() -> None:
    """Cada `services.<parte>.<método>(` e `services.<método>(` de web/ existe no serviço real."""
    partes, hub = chamadas_da_web()
    assert partes, "nenhuma chamada encontrada: a expressão regular ficou velha"
    faltam = [f"{parte}.{nome}" for parte, nome in sorted(partes) if not hasattr(REAIS[parte], nome)]
    faltam += [f"hub.{nome}" for nome in sorted(hub) if not hasattr(Services, nome)]
    assert not faltam, f"métodos chamados pela web que os serviços reais não têm: {faltam}"


def test_montagem_real_usa_as_classes_das_quatro_areas(real: SimpleNamespace) -> None:
    """build_services monta as classes reais, guarda em runtime.services e solta o console no fim."""
    services = real.services
    assert real.runtime.services is services
    assert isinstance(services.archive, ArchiveService)
    assert isinstance(services.scan, ScanService)
    assert isinstance(services.settings, SettingsService)
    assert isinstance(services.monitor, MonitorService)
    assert isinstance(services.logs, LogService)
    assert isinstance(services.watch, SheetWatch)
    assert services.snapshot()["listeners"] == []
    assert not services.quit.requested


def test_awake_padrao_e_o_guardiao_real() -> None:
    """O AwakeGuard de core atende o formato que o ArchiveService espera."""
    guard = AwakeGuard()
    assert callable(guard.acquire) and callable(guard.release)


def test_retrato_do_m3_tem_degraded_e_log_revert(real: SimpleNamespace) -> None:
    """M3: `degraded` no retrato e `log_revert` nas configurações, no dublê e no real."""
    dublê = fake.FakeServices(store=real.runtime.store, config_file=real.runtime.paths.config_file)
    feito, real_feito = dublê.snapshot(), real.services.snapshot()
    assert feito["degraded"] == real_feito["degraded"] == []
    assert feito["settings"]["log_revert"] == real_feito["settings"]["log_revert"] == {}
