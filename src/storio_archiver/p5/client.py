"""Cliente do Archiware P5: equivalente ao LTOWriter do legado (um por ciclo do fluxo e um por varredura)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from storio_archiver.logs.context import log_context
from storio_archiver.p5 import pathmap
from storio_archiver.p5.deps import P5Deps
from storio_archiver.p5.journal import P5Log
from storio_archiver.p5.ops import connection, monitor, submit, tape_space
from storio_archiver.p5.ops.base import OpContext
from storio_archiver.p5.states import LTOJobState, SSHState
from storio_archiver.p5.tcl.parsers import clean_tcl_output
from storio_archiver.p5.transcript import Transcript
from storio_archiver.p5.transport.base import Transport
from storio_archiver.p5.transport.detect import detect_nsdchat
from storio_archiver.p5.transport.local import LocalTransport
from storio_archiver.p5.transport.ssh import SshTransport

__all__ = ["MOCK_OUTPUT", "P5Client", "P5Deps"]

MOCK_OUTPUT = "Mock output for dry run"
_DRY_RUN_SKIP = "Execução de comandos Tcl ignorada (Modo Simulação/Dry Run)."


class P5Client:
    """Conversa com o P5 pelo nsdchat (local ou SSH) com os mesmos métodos públicos do LTOWriter."""

    def __init__(
        self, p5_config: dict[str, Any], dry_run: bool = False, *, deps: P5Deps | None = None
    ) -> None:
        """Guarda a configuração, detecta o nsdchat local e começa em DISCONNECTED/IDLE (sem conectar)."""
        self.config = p5_config
        self.dry_run = dry_run
        self.deps = deps if deps is not None else P5Deps()
        self.last_job_id_inferred = False
        self._log = P5Log(p5_config)
        nsdchat = detect_nsdchat(p5_config, self.deps.env, self.deps.exists, self.deps.os_name)
        self._local = LocalTransport(
            p5_config,
            self.deps.runner,
            nsdchat_path=nsdchat,
            encoding=self.deps.encoding,
            os_name=self.deps.os_name,
        )
        self._ssh = SshTransport(p5_config, self.deps.ssh_module, self._on_ssh_state, exists=self.deps.exists)
        self._transcript = Transcript(mask=self._log.mask)
        self.ssh_state = SSHState.DISCONNECTED
        self._job_state = LTOJobState.IDLE
        self._ctx = OpContext(
            config=p5_config,
            dry_run=dry_run,
            clock=self.deps.clock,
            tracker=self.deps.tracker,
            log=self._log,
            run=lambda commands: self.run_commands(commands),
            set_job_state=self._set_job_state,
        )

    @property
    def nsdchat_path(self) -> str:
        """Devolve o executável nsdchat local em uso (detectado na criação do cliente)."""
        return self._local.nsdchat_path

    @nsdchat_path.setter
    def nsdchat_path(self, value: str) -> None:
        """Troca o executável nsdchat local usado nos próximos lotes."""
        self._local.nsdchat_path = value

    @property
    def job_state(self) -> LTOJobState:
        """Devolve a etapa atual da gravação."""
        return self._job_state

    @job_state.setter
    def job_state(self, state: LTOJobState) -> None:
        """Troca a etapa atual da gravação e registra a mudança."""
        self._set_job_state(state)

    def run_commands(self, commands: list[str]) -> tuple[bool, str]:
        """Executa um lote de comandos Tcl em um processo nsdchat e devolve (sucesso, saída limpa)."""
        tracker = self.deps.tracker
        batch = self._transcript.next_batch()
        if self.dry_run:
            self._log.inherited("debug", _DRY_RUN_SKIP, f"commands={commands}", code="P5-BATCH-SIMULATED")
            tracker.record_execution(
                commands, True, MOCK_OUTPUT, action=f"[Simulação] {tracker.current_action}"
            )
            self._note(self._transcript.record_simulated, batch, commands)
            return True, MOCK_OUTPUT
        transport: Transport = self._ssh if self.config.get("use_ssh") else self._local
        success, stdout = transport.run(commands)
        self._note(self._note_batch, batch, commands, transport, success)
        if success:
            stdout = self._clean(stdout)
        tracker.record_execution(commands, success, stdout)
        return success, stdout

    def convert_path(self, local_path: str) -> str:
        """Converte o caminho do Windows para o caminho do volume no servidor P5."""
        volume = self.config.get("volume", pathmap.DEFAULT_VOLUME)
        converted = pathmap.convert_path(local_path, volume)
        if pathmap.has_drive_letter(local_path):
            dev = f"original='{local_path}', P5='{converted}'"
            self._log.inherited(
                "debug", "Conversão de caminho efetuada com sucesso.", dev, code="P5-PATH-CONVERTED"
            )
        else:
            msg = "Caminho sem letra de unidade mantido como relativo/absoluto P5."
            self._log.inherited("debug", msg, f"path='{converted}'", code="P5-PATH-KEPT")
        return converted

    def check_connection(self) -> bool:
        """Verifica a conexão com o servidor P5."""
        with self._log.timed("Verificação de conexão com o P5", code="P5-STEP", step="connection"):
            return connection.check_connection(self._ctx)

    def check_tape_space(self, plan_id: str, required_bytes: int) -> tuple[bool, str]:
        """Valida fita e espaço no pool do plano; aprova quando não consegue consultar (como o legado)."""
        with self._log.timed("Checagem de fita e espaço", code="P5-STEP", step="tape_space"):
            return tape_space.check_tape_space(self._ctx, plan_id, required_bytes)

    def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> tuple[bool, str]:
        """Submete o arquivamento de uma pasta e devolve (sucesso, Job ID ou mensagem de erro)."""
        self.last_job_id_inferred = False
        with self._log.timed("Submissão do arquivamento", code="P5-STEP", step="submit"):
            result = submit.archive_folder(self._ctx, plan_id, client_name, p5_path)
        self.last_job_id_inferred = result.inferred
        return result.success, result.value

    def monitor_job(
        self,
        job_id: str,
        total_bytes: int,
        file_count: int,
        write_speed_mb: float,
        overhead_per_file: float,
        progress_callback: Callable[[dict], None] | None = None,
    ) -> tuple[bool, str]:
        """Monitora o job até o fim e devolve (sucesso, status final que vai para a planilha)."""
        timed = self._log.timed("Monitoramento do job", code="P5-STEP", step="monitor")
        with log_context(job_id=job_id), timed:
            return monitor.monitor_job(
                self._ctx,
                job_id,
                total_bytes,
                file_count,
                write_speed_mb,
                overhead_per_file,
                progress_callback,
            )

    def close(self) -> None:
        """Fecha recursos abertos (a conexão SSH, se houver)."""
        self._ssh.close()
        self._local.close()

    def _clean(self, stdout: str) -> str:
        """Limpa os prompts "%" da saída e registra quando a limpeza mudou alguma coisa."""
        cleaned = clean_tcl_output(stdout)
        if cleaned != stdout:
            dev = f"caracteres_antes={len(stdout)}, caracteres_depois={len(cleaned)}"
            self._log.extra("trace", "Prompts do nsdchat removidos da saída.", dev, code="P5-OUTPUT-CLEAN")
        return cleaned

    def _note(self, record: Callable[..., None], batch: int, *args: Any) -> None:
        """Chama um registro novo (log ou transcrição); falha do registro nunca muda o resultado do lote."""
        try:
            record(batch, *args)
        except Exception as exc:
            dev = f"lote={batch}, erro={type(exc).__name__}: {exc}"
            msg = "O registro do lote falhou; o lote segue normalmente."
            self._log.extra("debug", msg, dev, code="P5-BATCH-NOTE-FAIL", batch=batch)

    def _note_batch(self, batch: int, commands: list[str], transport: Transport, success: bool) -> None:
        """Registra a chamada externa (transporte, duração, resultado) e grava a transcrição do lote."""
        exchange = transport.last_exchange
        duration = exchange.duration_ms if exchange is not None else None
        exit_code = exchange.exit_code if exchange is not None else None
        name = exchange.transport if exchange is not None else "desconhecido"
        dev = (
            f"lote={batch}, transporte={name}, comandos={len(commands)}, sucesso={success}, saida={exit_code}"
        )
        self._log.extra(
            "debug",
            "Lote de comandos Tcl executado no nsdchat.",
            dev,
            code="P5-BATCH",
            batch=batch,
            transport=name,
            duration_ms=duration,
            success=success,
        )
        self._transcript.record(batch, commands, exchange)

    def _on_ssh_state(self, state: SSHState) -> None:
        """Recebe do transporte SSH cada troca de estado da conexão."""
        self.ssh_state = state

    def _set_job_state(self, state: LTOJobState) -> None:
        """Troca a etapa da gravação e registra a mudança (só quando o valor muda)."""
        previous = self._job_state
        self._job_state = state
        if previous is not state:
            dev = f"{previous.value} -> {state.value}"
            self._log.extra(
                "debug", "Etapa da gravação mudou.", dev, code="P5-STATE-JOB", job_state=state.value
            )
