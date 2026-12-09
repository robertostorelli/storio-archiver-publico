"""Testes das fábricas do app: um só rastreador P5 e um só ambiente para tudo o que é criado."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.app import factories
from storio_archiver.app.bootstrap import Runtime, build_runtime, shutdown_runtime
from storio_archiver.p5.client import P5Client
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.sheets.client import SheetClient

CONFIG = (
    "[P5]\nip = 203.0.113.9\nuser = operador\nvolume = /Volumes/acervo\npath_map_y = /Volumes/acervo\n\n"
    "[GoogleSheets]\nID = ID-FALSO-FABRICAS-0123456789-abcdefgh\nPage = Aba de teste\n"
    "json = chave-falsa.json\n"
)


@pytest.fixture
def runtime(tmp_path: Path) -> Iterator[Runtime]:
    """Runtime de verdade sobre uma pasta de dados sintética (com .env)."""
    (tmp_path / "config.ini").write_text(CONFIG, encoding="utf-8")
    (tmp_path / ".env").write_text("LTO_WRITE_SPEED_MB=77\nSO_NO_DOTENV=sim\n", encoding="utf-8")
    env = {"HOME": str(tmp_path), "SO_NO_PROCESSO": "1"}
    built = build_runtime("cli", str(tmp_path), env=env)
    yield built
    shutdown_runtime(built)


def test_tudo_o_que_fala_com_o_p5_usa_o_mesmo_rastreador(runtime: Runtime) -> None:
    made = factories.build_factories(runtime, env={})
    first = made.writer_factory(runtime.store.current().p5_config(), True)
    second = made.writer_factory(runtime.store.current().p5_config(), False)
    assert isinstance(first, P5Client) and first is not second
    assert first.deps.tracker is second.deps.tracker is made.tracker
    assert first.deps.clock is runtime.clock and (first.dry_run, second.dry_run) == (True, False)
    scanner = made.scanner(first, False)
    assert isinstance(scanner, FolderScanner) and scanner.tracker is made.tracker
    assert made.scanner(None, True).tracker is made.tracker  # sem cliente P5, o da varredura é o mesmo
    flow_writer = made.flow_deps().writer_factory(runtime.store.current().p5_config(), True)
    assert flow_writer.deps.tracker is made.tracker
    first.check_connection()
    assert made.tracker.get_snapshot()["current_action"] == "Validando conectividade com o servidor P5"


def test_rastreador_e_ambiente_vem_do_runtime(runtime: Runtime) -> None:
    assert factories.runtime_tracker(runtime) is runtime.tracker is factories.runtime_tracker(runtime)
    assert factories.runtime_env(runtime) is runtime.env
    made = factories.build_factories(runtime)
    assert made.tracker is runtime.tracker and made.env is runtime.env
    assert factories.build_factories(runtime).tracker is made.tracker  # um rastreador só por execução
    other = P5Tracker(runtime.clock)
    assert factories.build_factories(runtime, tracker=other, env={}).tracker is other


def test_ambiente_do_runtime_e_o_dado_ao_bootstrap_mais_o_dotenv(runtime: Runtime) -> None:
    env = factories.runtime_env(runtime)
    assert env["SO_NO_PROCESSO"] == "1"  # o que foi dado ao bootstrap
    assert env["SO_NO_DOTENV"] == "sim" and env["LTO_WRITE_SPEED_MB"] == "77"  # o .env completa


def test_leitor_da_planilha_com_os_valores_da_configuracao(runtime: Runtime) -> None:
    settings = runtime.store.current()
    made = factories.build_factories(runtime, env={"X": "1"}, allow_interactive=False)
    reader = made.reader_factory(settings)
    assert isinstance(reader, SheetClient)
    assert (reader.spreadsheet_id, reader.page_name) == (
        "ID-FALSO-FABRICAS-0123456789-abcdefgh",
        "Aba de teste",
    )
    assert (
        reader.credentials_path == settings.google_creds_path
        and "chave-falsa.json" in reader.credentials_path
    )
    assert reader.deps.env == {"X": "1"} and reader.deps.clock is runtime.clock
    assert reader.deps.allow_interactive is False
    assert factories.build_factories(runtime, env={}).reader_factory(settings).deps.allow_interactive is True


def test_dependencias_do_fluxo_e_da_varredura(runtime: Runtime, tmp_path: Path) -> None:
    made = factories.build_factories(runtime, env={})
    deps = factories.build_flow_deps(runtime, made)
    assert deps.store is runtime.store and deps.clock is runtime.clock and deps.stop is runtime.stop
    assert deps.config_path == runtime.paths.config_file
    assert isinstance(deps.reader_factory(runtime.store.current()), SheetClient)
    scanner = factories.build_scanner(runtime, None, True, made)
    assert scanner.dry_run is True and scanner.writer is None
    assert scanner.deps.volume == "/Volumes/acervo" and scanner.deps.clock is runtime.clock
    assert dict(scanner.deps.path_map) == dict(runtime.store.current().path_map) != {}
    assert scanner.convert_path("Y:\\01_PROJETOS\\X") == "/Volumes/acervo/01_PROJETOS/X"
    assert isinstance(factories.build_flow_deps(runtime).local_info, object)
    assert factories.build_scanner(runtime, None, False).dry_run is False


def test_leitura_local_pelas_fabricas(runtime: Runtime, tmp_path: Path) -> None:
    folder = tmp_path / "pasta"
    folder.mkdir()
    (folder / "a.bin").write_bytes(b"x" * 10)
    (folder / "b.bin").write_bytes(b"y" * 5)
    seen: list[tuple[int, int]] = []
    made = factories.build_factories(runtime, env={})
    assert made.local_info(str(folder), False, lambda files, size: seen.append((files, size))) == (
        True,
        15,
        2,
        "",
    )
    assert seen[-1] == (2, 15)
    assert made.local_info(str(tmp_path / "ausente"), False)[0] is False
    assert made.flow_deps().local_info(str(folder), False, None) == (True, 15, 2, "")


def test_fabricas_registram_o_que_criam(runtime: Runtime) -> None:
    made = factories.build_factories(runtime, env={})
    made.reader_factory(runtime.store.current())
    made.writer_factory(runtime.store.current().p5_config(), True)
    made.scanner(None, False)
    made.flow_deps()
    runtime.logging.flush()
    text = (runtime.paths.logs_dir / "storio-archiver.jsonl").read_text(encoding="utf-8")
    for code in ("APP-FACTORIES", "APP-FACTORY-READER", "APP-FACTORY-WRITER", "APP-FACTORY-SCANNER"):
        assert f'"code": "{code}"' in text, code
    assert '"code": "APP-FACTORY-FLOW"' in text and "ID-FALSO-FABRICAS-0123456789-abcdefgh" not in text


def test_fabricas_sao_imutaveis(runtime: Runtime) -> None:
    made: Any = factories.build_factories(runtime, env={})
    with pytest.raises(AttributeError):
        made.tracker = P5Tracker(runtime.clock)
