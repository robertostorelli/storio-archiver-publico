"""Comandos Tcl enviados ao nsdchat: strings copiadas literalmente do legado, montadas por funções puras."""

from __future__ import annotations

import ntpath
import re
from collections.abc import Mapping
from typing import Any

MONITOR_PREFIX = "P5_MON|"
RESULT_PREFIX = "RESULT|"
_MONITOR_FORMAT_START = 'format "' + MONITOR_PREFIX

# scanner.py:265-305, cópia literal (um único comando Tcl, em uma linha).
CHECK_ENTRY_PROC = (
    "proc check_entry {orig_p job_id} {"
    ' set h "";'
    ' catch {set h [ArchiveEntry handle localhost $orig_p "Default Archive"]};'
    ' if {$h eq "" && ![string match "*/" $orig_p]} {'
    '   catch {set h [ArchiveEntry handle localhost "$orig_p/" "Default Archive"]};'
    " };"
    ' if {$h eq ""} {'
    '   catch {set h [ArchiveEntry handle localhost $orig_p "Default-Archive"]};'
    " };"
    ' set st ""; set vol ""; set btime ""; set sz 0;'
    ' if {$h ne ""} {'
    '   set st "indexed";'
    "   catch {set vol [ArchiveEntry $h volume]};"
    "   catch {set btime [ArchiveEntry $h btime]};"
    "   catch {"
    "     set direct_sz [ArchiveEntry $h size];"
    '     if {$direct_sz ne ""} {'
    "       set fsz [lindex $direct_sz 0];"
    '       if {$fsz ne "" && $fsz > 0} { set sz $fsz };'
    "     };"
    "   };"
    " };"
    ' if {$sz == 0 && $job_id ne ""} {'
    "   catch {"
    "     set j_kb [Job $job_id totalkbytes];"
    '     if {$j_kb ne "" && $j_kb > 0} {'
    "       set sz [expr {wide($j_kb) * 1024}];"
    '       if {$st eq ""} { set st "indexed" };'
    "     };"
    "   };"
    " };"
    ' if {$st ne "" && $st ne "unknown"} {'
    '   catch {puts "RESULT|$orig_p|$st|$vol|$btime|$sz"};'
    '   return "RESULT|$orig_p|$st|$vol|$btime|$sz";'
    " } else {"
    '   catch {puts "RESULT|$orig_p|unknown|||0"};'
    '   return "RESULT|$orig_p|unknown|||0";'
    " };"
    "}"
)


def connection_commands() -> list[str]:
    """Devolve o lote que pergunta o endereço do servidor P5 (lto_writer.py:397)."""
    return [
        'set addr ""; catch {set addr [srvinfo address]}',
        "catch {puts $addr}",
        "set addr",
    ]


def tape_space_commands(plan_id: str) -> list[str]:
    """Devolve o lote que consulta o pool do plano e os tamanhos dele (lto_writer.py:431)."""
    return [
        f"set plan {plan_id}",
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


def archive_folder_name(p5_path: str) -> str:
    """Devolve o nome da pasta usado na descrição do job (os.path.basename do legado, no Windows)."""
    return ntpath.basename(p5_path.rstrip("/"))


def archive_commands(plan_id: str, client_name: str, p5_path: str) -> list[str]:
    """Devolve o lote que cria a seleção, inclui a pasta e submete o job (lto_writer.py:515)."""
    folder_name = archive_folder_name(p5_path)
    return [
        f"set client {client_name}",
        f"set plan {plan_id}",
        f"set src {{{p5_path}}}",
        "set sel [ArchiveSelection create $client $plan]",
        "catch {ArchiveSelection $sel level full}",
        "ArchiveSelection $sel addentry $src",
        "catch {ArchiveSelection $sel entries}",
        f"catch {{ArchiveSelection $sel describe {{CLI - {folder_name}}}}}",
        "set job [ArchiveSelection $sel submit 1]",
        "catch {puts $job}",
        "set job",
    ]


def monitor_commands(job_id: str) -> list[str]:
    """Devolve o lote de telemetria do job, que termina na linha format "P5_MON|..." (lto_writer.py:594)."""
    return [
        f'set st "waiting"; catch {{set st [Job {job_id} status]}}',
        f"set kb 0; catch {{set kb [Job {job_id} totalkbytes]}}",
        f"set fl 0; catch {{set fl [Job {job_id} totalfiles]}}",
        f'set rep ""; catch {{set rep [Job {job_id} report]}}',
        'format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\\n" " "} $rep]',
    ]


def is_monitor_batch(commands: list[str]) -> bool:
    """Diz se o lote é o de telemetria do monitor (repetido a cada 5 s; a transcrição o resume)."""
    return bool(commands) and str(commands[-1]).startswith(_MONITOR_FORMAT_START)


def completion_commands(job_id: str) -> list[str]:
    """Devolve o lote que pergunta o código de conclusão do job (lto_writer.py:755)."""
    return [f"Job {job_id} completion"]


def catalog_commands(p5_paths: list[str], path_to_job: Mapping[str, Any] | None = None) -> list[str]:
    """Devolve a proc check_entry e uma chamada por caminho, como scanner.py:312-317."""
    tcl_commands = [CHECK_ENTRY_PROC]
    for p5_path in p5_paths:
        raw_jid = path_to_job.get(p5_path, "") if path_to_job else ""
        clean_jid = re.sub(r"[^0-9]", "", str(raw_jid))
        escaped_p = p5_path.replace("{", "\\{").replace("}", "\\}")
        tcl_commands.append(f"check_entry {{{escaped_p}}} {{{clean_jid}}}")
    return tcl_commands
