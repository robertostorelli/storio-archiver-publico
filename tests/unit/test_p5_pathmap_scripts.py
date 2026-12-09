"""Unidade: conversão de caminho (p5/pathmap.py) e montagem dos comandos Tcl (p5/tcl/scripts.py)."""

from __future__ import annotations

import unicodedata

import pytest

from storio_archiver.p5 import pathmap
from storio_archiver.p5.tcl import scripts

VOLUME = "/Volumes/acervo"


@pytest.mark.parametrize(
    ("local_path", "converted"),
    [
        ("Y:\\01_CLIENTE\\PROJETO", "/Volumes/acervo/01_CLIENTE/PROJETO"),
        ("y:/x", "/Volumes/acervo/x"),
        ("Y:", "/Volumes/acervo"),
        ("Y:\\", "/Volumes/acervo/"),
        ("Y:\\a\\", "/Volumes/acervo/a/"),
        ("Y:x", "/Volumes/acervox"),
        ("Z:\\outra unidade", "/Volumes/acervo/outra unidade"),
        ("YY:\\x", "YY:/x"),
        ("1:\\x", "1:/x"),
        (" Y:\\x", " Y:/x"),
        ("\\\\servidor\\share\\pasta", "//servidor/share/pasta"),
        ("/Volumes/outro/pasta", "/Volumes/outro/pasta"),
        ("pasta\\sub", "pasta/sub"),
        ("", ""),
        ("Y:\\antes\ndepois", "/Volumes/acervo/antes"),
        ('Y:\\a{b}[c]$d;e|f"g', '/Volumes/acervo/a{b}[c]$d;e|f"g'),
        ("Y:\\\\a\\\\b", "/Volumes/acervo//a//b"),
    ],
)
def test_convert_path(local_path: str, converted: str) -> None:
    """Uma letra de unidade no começo vira o volume; todo o resto só troca "\\" por "/"."""
    assert pathmap.convert_path(local_path, VOLUME) == converted


@pytest.mark.parametrize(
    ("volume", "converted"),
    [
        ("/Volumes/acervo/", "/Volumes/acervo/a"),
        ("/Volumes/acervo///", "/Volumes/acervo/a"),
        ("", "/a"),
        ("/", "/a"),
        ("volume relativo", "volume relativo/a"),
    ],
)
def test_convert_path_tira_as_barras_finais_do_volume(volume: str, converted: str) -> None:
    """O volume perde as barras do fim antes de receber o resto do caminho."""
    assert pathmap.convert_path("Y:\\a", volume) == converted


def test_convert_path_nao_normaliza_acentos() -> None:
    """NFC e NFD passam como vieram (nenhuma normalização Unicode)."""
    nfc = unicodedata.normalize("NFC", "Y:\\Produção")
    nfd = unicodedata.normalize("NFD", nfc)
    assert pathmap.convert_path(nfc, VOLUME) == "/Volumes/acervo/" + nfc[3:]
    assert pathmap.convert_path(nfd, VOLUME) == "/Volumes/acervo/" + nfd[3:]
    assert pathmap.convert_path(nfc, VOLUME) != pathmap.convert_path(nfd, VOLUME)


def test_convert_path_so_le_o_volume_quando_ha_unidade() -> None:
    """Preservado: volume inválido (None) só quebra quando o caminho tem letra de unidade."""
    assert pathmap.convert_path("/a/b", None) == "/a/b"  # type: ignore[arg-type]
    with pytest.raises(AttributeError):
        pathmap.convert_path("Y:\\a", None)  # type: ignore[arg-type]


def test_has_drive_letter_e_normalize_slashes() -> None:
    """Os dois auxiliares seguem a mesma regra da conversão."""
    assert (
        pathmap.has_drive_letter("Y:")
        and pathmap.has_drive_letter("c:\\x")
        and pathmap.has_drive_letter("Y:x")
    )
    assert not pathmap.has_drive_letter("YY:\\x") and not pathmap.has_drive_letter("\\\\srv\\x")
    assert not pathmap.has_drive_letter("") and not pathmap.has_drive_letter(" Y:")
    assert pathmap.normalize_slashes("a\\b/c\\\\d") == "a/b/c//d"
    assert pathmap.DEFAULT_VOLUME == "/Volumes/volume_ocf"


def test_connection_commands() -> None:
    """O lote da verificação de conexão tem os três comandos do legado."""
    assert scripts.connection_commands() == [
        'set addr ""; catch {set addr [srvinfo address]}',
        "catch {puts $addr}",
        "set addr",
    ]


def test_tape_space_commands() -> None:
    """O lote da checagem de fita tem os onze comandos do legado, com o plano na primeira linha."""
    commands = scripts.tape_space_commands("10002")
    assert commands == [
        "set plan 10002",
        'set pool ""; catch {set pool [ArchivePlan $plan pool]}',
        'if {$pool eq "" || $pool eq "<empty>"} '
        "{ catch {set pnames [Pool names]; set pool [lindex $pnames 0]} }",
        'set en "1"; catch {set en [Pool $pool enabled]}',
        'set mt ""; catch {set mt [Pool $pool mediatype]}',
        'set us ""; catch {set us [Pool $pool usage]}',
        'set vols ""; catch {set vols [Pool $pool volumes]}',
        'set tsz "0"; catch {set tsz [Pool $pool totalsize]}',
        'set usz "0"; catch {set usz [Pool $pool usedsize]}',
        "catch {puts [list $pool $en $mt $us $vols $tsz $usz]}",
        "list $pool $en $mt $us $vols $tsz $usz",
    ]
    assert scripts.tape_space_commands("")[0] == "set plan "
    assert scripts.tape_space_commands(10005)[0] == "set plan 10005"  # type: ignore[arg-type]


def test_archive_commands_ordem_e_quoting() -> None:
    """create -> level -> addentry -> entries -> describe -> submit 1; caminho e descrição entre chaves."""
    commands = scripts.archive_commands("10002", "localhost", "/Volumes/acervo/01 CLIENTE/PASTA FINAL/")
    assert commands == [
        "set client localhost",
        "set plan 10002",
        "set src {/Volumes/acervo/01 CLIENTE/PASTA FINAL/}",
        "set sel [ArchiveSelection create $client $plan]",
        "catch {ArchiveSelection $sel level full}",
        "ArchiveSelection $sel addentry $src",
        "catch {ArchiveSelection $sel entries}",
        "catch {ArchiveSelection $sel describe {CLI - PASTA FINAL}}",
        "set job [ArchiveSelection $sel submit 1]",
        "catch {puts $job}",
        "set job",
    ]


def test_archive_commands_nao_escapa_o_caminho() -> None:
    """Preservado: chaves, colchetes e cifrão do caminho vão crus para dentro das chaves do Tcl."""
    commands = scripts.archive_commands("1", "c", "/v/a{b/[x] $y}")
    assert commands[2] == "set src {/v/a{b/[x] $y}}"
    assert commands[7] == "catch {ArchiveSelection $sel describe {CLI - [x] $y}}}"


@pytest.mark.parametrize(
    ("p5_path", "name"),
    [
        ("/Volumes/acervo/PASTA", "PASTA"),
        ("/Volumes/acervo/PASTA/", "PASTA"),
        ("/Volumes/acervo/PASTA///", "PASTA"),
        ("/", ""),
        ("", ""),
        ("PASTA", "PASTA"),
        ("/Volumes/acervo/a\\b", "b"),
        ("/Volumes/acervo/a\\b\\", ""),
        ("Y:PASTA", "PASTA"),
        ("/Volumes/acervo/hora 10:30", "hora 10:30"),
    ],
)
def test_archive_folder_name_segue_a_regra_do_windows(p5_path: str, name: str) -> None:
    """O nome na descrição é o os.path.basename do Windows (barra invertida e unidade também separam)."""
    assert scripts.archive_folder_name(p5_path) == name


def test_monitor_commands() -> None:
    """O lote do monitor consulta status, KB, arquivos e report e termina no format "P5_MON|..."."""
    commands = scripts.monitor_commands("12345")
    assert commands == [
        'set st "waiting"; catch {set st [Job 12345 status]}',
        "set kb 0; catch {set kb [Job 12345 totalkbytes]}",
        "set fl 0; catch {set fl [Job 12345 totalfiles]}",
        'set rep ""; catch {set rep [Job 12345 report]}',
        'format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\\n" " "} $rep]',
    ]
    assert commands[-1].count("\\n") == 1 and "\n" not in commands[-1]
    assert scripts.monitor_commands("")[0] == 'set st "waiting"; catch {set st [Job  status]}'


def test_is_monitor_batch() -> None:
    """Só o lote de telemetria (o que termina no format P5_MON) conta como lote do monitor."""
    assert scripts.is_monitor_batch(scripts.monitor_commands("1"))
    assert not scripts.is_monitor_batch(scripts.completion_commands("1"))
    assert not scripts.is_monitor_batch(scripts.connection_commands())
    assert not scripts.is_monitor_batch([])
    assert not scripts.is_monitor_batch([7])  # type: ignore[list-item]


def test_completion_commands() -> None:
    """A conclusão é um comando só."""
    assert scripts.completion_commands("12345") == ["Job 12345 completion"]


def test_catalog_commands() -> None:
    """A proc vem primeiro; cada caminho vira um check_entry com as chaves escapadas e o job só em dígitos."""
    paths = ["/v/a", "/v/b {x}", "/v/c"]
    commands = scripts.catalog_commands(paths, {"/v/a": "(Manual) 11267", "/v/b {x}": 11268.0, "/v/c": None})
    assert commands[0] == scripts.CHECK_ENTRY_PROC
    assert commands[1:] == [
        "check_entry {/v/a} {11267}",
        "check_entry {/v/b \\{x\\}} {112680}",
        "check_entry {/v/c} {}",
    ]
    assert scripts.catalog_commands([]) == [scripts.CHECK_ENTRY_PROC]
    assert scripts.catalog_commands(["/v/a"], None)[1] == "check_entry {/v/a} {}"
    assert scripts.catalog_commands(["/v/a"], {})[1] == "check_entry {/v/a} {}"
    assert scripts.catalog_commands(["/v/a"], {"/v/z": "9"})[1] == "check_entry {/v/a} {}"


def test_check_entry_proc_e_uma_linha_so() -> None:
    """A proc é um único comando Tcl de uma linha, com os nomes de catálogo literais do legado."""
    proc = scripts.CHECK_ENTRY_PROC
    assert "\n" not in proc and proc.startswith("proc check_entry {orig_p job_id} {") and proc.endswith("}")
    assert proc.count("{") == proc.count("}")
    assert '"Default Archive"' in proc and '"Default-Archive"' in proc and "localhost" in proc
    assert 'catch {puts "RESULT|$orig_p|$st|$vol|$btime|$sz"};' in proc
    assert 'return "RESULT|$orig_p|unknown|||0";' in proc
    assert scripts.MONITOR_PREFIX == "P5_MON|" and scripts.RESULT_PREFIX == "RESULT|"


def test_funcoes_devolvem_listas_novas() -> None:
    """Cada chamada devolve uma lista nova (quem recebe pode alterar sem afetar a próxima)."""
    first = scripts.connection_commands()
    first.append("alterado")
    assert scripts.connection_commands() == first[:-1]
