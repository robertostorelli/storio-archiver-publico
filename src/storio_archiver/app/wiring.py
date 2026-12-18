"""Montagem dos serviços: o único lugar do app que conhece as classes das quatro áreas do M2."""

from __future__ import annotations

from storio_archiver.app.bootstrap import Runtime
from storio_archiver.app.factories import build_factories
from storio_archiver.core.awake import AwakeGuard
from storio_archiver.core.stop import StopToken
from storio_archiver.services.archive_service import ArchiveService
from storio_archiver.services.console import RunConsole
from storio_archiver.services.hub import Services
from storio_archiver.services.log_service import LogService
from storio_archiver.services.monitor_service import MonitorService
from storio_archiver.services.runtime import AwakeLike, FactoriesLike
from storio_archiver.services.scan_service import ScanService
from storio_archiver.services.schedule_service import ScheduleService
from storio_archiver.services.settings_service import SettingsService
from storio_archiver.services.sheet_watch import SheetWatch

WINDOW_MODE = "window"


def build_services(
    runtime: Runtime, factories: FactoriesLike | None = None, awake: AwakeLike | None = None
) -> Services:
    """Monta os serviços desta execução com UMA fábrica só e os guarda em `runtime.services`."""
    made = (
        factories
        if factories is not None
        else build_factories(runtime, allow_interactive=runtime.mode == WINDOW_MODE)
    )  # a ÚNICA AppFactories da execução
    watch = SheetWatch(runtime.clock)
    console = RunConsole(runtime.bus)
    console.attach()
    archive = ArchiveService(runtime, made, awake if awake is not None else AwakeGuard(), console, watch)
    settings = SettingsService(runtime)
    services = Services(
        runtime=runtime,
        archive=archive,
        scan=ScanService(runtime, made, watch),
        settings=settings,
        monitor=MonitorService(runtime),
        logs=LogService(runtime),
        watch=watch,
        quit=StopToken(),
        schedule=ScheduleService(runtime, archive, settings, watch),
    )
    watch.set_listener(services.publish_warnings)
    settings.attach()
    services.schedule.attach()
    runtime.services = services
    return services
