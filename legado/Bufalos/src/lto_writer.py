import os
import re
import sys
import time
import subprocess
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Any, List, Tuple, Optional, Callable, Dict

from logger import logger

class SSHState(Enum):
    DISCONNECTED = "Desconectado"
    CONNECTING = "Conectando"
    CONNECTED_USER = "Conectado (Usuário Comum)"
    CONNECTED_ROOT = "Conectado (ROOT)"

class LTOJobState(Enum):
    IDLE = "Ocioso"
    CHECKING_CONNECTION = "Verificando Conexão P5"
    CHECKING_SPACE = "Verificando Espaço em Fita"
    SUBMITTING = "Submetendo Gravação"
    MONITORING = "Monitorando Gravação"
    COMPLETED = "Concluído"
    ERROR = "Erro"

class P5Tracker:
    """
    Rastreia em tempo real os comandos enviados ao Archiware P5,
    o que está sendo feito no momento, e as respostas obtidas.
    Permite à interface exibir um monitor ao vivo sob demanda.
    """
    current_action: str = "Ocioso (Aguardando tarefas)"
    active_job_id: Optional[str] = None
    active_job_info: Dict[str, Any] = {}
    last_commands: List[str] = []
    last_command_time: str = ""
    last_output: str = ""
    last_status: str = "OK"
    history: List[Dict[str, Any]] = []

    @classmethod
    def set_action(cls, action: str):
        cls.current_action = action

    @classmethod
    def record_execution(cls, commands: List[str], success: bool, output: str, action: Optional[str] = None):
        if action:
            cls.current_action = action
        cls.last_commands = list(commands)
        now_str = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
        cls.last_command_time = now_str
        cls.last_output = output
        cls.last_status = "Sucesso" if success else "Erro"
        
        cls.history.insert(0, {
            "time": now_str,
            "action": cls.current_action,
            "commands": list(commands),
            "success": success,
            "output": output
        })
        if len(cls.history) > 30:
            cls.history = cls.history[:30]

    @classmethod
    def update_job(cls, job_id: str, status: str, pct: float, throughput_mb: float = 0.0, volume: str = ""):
        cls.active_job_id = job_id
        cls.active_job_info = {
            "job_id": job_id,
            "status": status,
            "progress_pct": pct,
            "throughput_mb": throughput_mb,
            "volume": volume,
            "updated_at": datetime.now().strftime("%H:%M:%S")
        }
        cls.current_action = f"Monitorando Job {job_id} ({status} - {pct:.1f}%)"

    @classmethod
    def clear_job(cls):
        cls.active_job_id = None
        cls.active_job_info = {}
        cls.current_action = "Ocioso (Aguardando tarefas)"

    @classmethod
    def get_snapshot(cls) -> Dict[str, Any]:
        return {
            "current_action": cls.current_action,
            "active_job_id": cls.active_job_id,
            "active_job_info": dict(cls.active_job_info),
            "last_commands": list(cls.last_commands),
            "last_command_time": cls.last_command_time,
            "last_output": cls.last_output,
            "last_status": cls.last_status,
            "history_count": len(cls.history),
            "history": list(cls.history)
        }

class LTOWriter:
    """
    Classe responsável por gerenciar a gravação de arquivos na fita LTO usando Archiware P5.
    Comunica-se com o P5 via utilitário nsdchat executando scripts Tcl.
    Gerencia máquina de estados SSH (verificando estado ROOT para ignorar sudo redundante).
    """
    
    def __init__(self, p5_config: dict, dry_run: bool = False, log_fn: Optional[Callable[[str, str], None]] = None):
        self.config = p5_config
        self.dry_run = dry_run
        self.log_fn = log_fn
        self.nsdchat_path = self._detect_nsdchat()
        self._ssh_client = None
        self.ssh_state = SSHState.DISCONNECTED
        self.job_state = LTOJobState.IDLE

    def _log(self, simple_msg: str, complex_msg: str = "", level: str = "info"):
        """
        Registra log no logger central (ingest.log) e invoca callback se fornecido.
        """
        logger.log(simple_msg, complex_msg, level=level)
        if self.log_fn:
            # Envia mensagem simplificada ou formatada para callbacks herdados
            if complex_msg:
                self.log_fn(f"{simple_msg} ({complex_msg})", level)
            else:
                self.log_fn(simple_msg, level)

    def _detect_nsdchat(self) -> str:
        """
        Detecta o executável nsdchat no sistema local.
        """
        config_path = self.config.get("nsdchat_path")
        if config_path and os.path.exists(config_path):
            logger.info("Executável nsdchat local encontrado pelo caminho configurado.", f"path={config_path}")
            return config_path

        env_path = os.getenv("NSDCHAT_PATH")
        if env_path and os.path.exists(env_path):
            logger.info("Executável nsdchat local encontrado via variável de ambiente NSDCHAT_PATH.", f"path={env_path}")
            return env_path
            
        if os.name == 'nt':  # Windows
            paths = [
                r"C:\Program Files\ARCHIWARE\Data_Lifecycle_Management_Suite\bin\nsdchat.exe",
                r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe",
                r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat-64.exe"
            ]
            for p in paths:
                if os.path.exists(p):
                    logger.info("Executável nsdchat local detectado em caminho padrão do Windows.", f"path={p}")
                    return p
        else:  # macOS/Linux
            paths = [
                "/usr/local/aw/bin/nsdchat",
                "/usr/local/bin/nsdchat"
            ]
            for p in paths:
                if os.path.exists(p):
                    logger.info("Executável nsdchat local detectado em caminho padrão Unix.", f"path={p}")
                    return p
                    
        logger.warning("Utilitário nsdchat local não foi encontrado em caminhos padrão.", "Fallback usando 'nsdchat' genérico no PATH")
        return "nsdchat"

    def run_commands(self, commands: List[str]) -> Tuple[bool, str]:
        """
        Executa uma lista de comandos Tcl no nsdchat dentro da mesma sessão.
        """
        if self.dry_run:
            logger.debug("Execução de comandos Tcl ignorada (Modo Simulação/Dry Run).", f"commands={commands}")
            mock_out = "Mock output for dry run"
            P5Tracker.record_execution(commands, True, mock_out, action=f"[Simulação] {P5Tracker.current_action}")
            return True, mock_out

        if self.config.get("use_ssh"):
            success, stdout = self._run_commands_ssh(commands)
        else:
            success, stdout = self._run_commands_local(commands)

        if success:
            stdout = self._clean_tcl_output(stdout)

        P5Tracker.record_execution(commands, success, stdout)
        return success, stdout

    def _clean_tcl_output(self, stdout: str) -> str:
        lines = []
        for line in stdout.splitlines():
            cleaned = line.strip()
            if cleaned == "%":
                continue
            if cleaned.startswith("%"):
                cleaned = cleaned[1:].strip()
            lines.append(cleaned)
        return "\n".join(lines).strip()

    def _run_commands_local(self, commands: List[str]) -> Tuple[bool, str]:
        cmd_args = [self.nsdchat_path]
        ip = self.config.get("ip")
        user = self.config.get("user")
        password = self.config.get("password")
        
        if ip and user and password and ip not in ("localhost", "127.0.0.1"):
            cmd_args.extend(["-s", f"awsock://{user}:{password}@{ip}"])

        try:
            commands_input = "\n".join(commands) + "\nexit\n"
            logger.debug("Executando nsdchat localmente.", f"cmd_args={cmd_args}, input_length={len(commands_input)}")
            result = subprocess.run(
                cmd_args,
                input=commands_input,
                capture_output=True,
                text=True,
                check=True
            )
            return True, result.stdout
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr or e.stdout
            logger.error("Erro na execução do nsdchat local.", f"returncode={e.returncode}, error={error_msg}")
            return False, error_msg
        except Exception as e:
            logger.error("Exceção ao executar nsdchat local.", f"exception={str(e)}")
            return False, str(e)

    def _get_ssh_client(self):
        """
        Retorna cliente SSH conectado.
        Gerencia Máquina de Estados SSH: verifica se a conexão é ou tornou-se ROOT.
        """
        if self._ssh_client is not None:
            try:
                transport = self._ssh_client.get_transport()
                if transport and transport.is_active():
                    return self._ssh_client
            except Exception:
                pass
            
            try:
                self._ssh_client.close()
            except Exception:
                pass
            self._ssh_client = None
            self.ssh_state = SSHState.DISCONNECTED

        import paramiko
        host = self.config.get("ssh_host") or self.config.get("ip") or "192.168.1.11"
        port = int(self.config.get("ssh_port") or 22)
        username = self.config.get("ssh_user") or self.config.get("user") or "administrador"
        password = self.config.get("ssh_password") or self.config.get("password") or ""
        key_path = self.config.get("ssh_key_path")
        
        self.ssh_state = SSHState.CONNECTING
        self._log("Estabelecendo conexão SSH com servidor remoto...", f"host={host}:{port}, user={username}, key={key_path}", "info")
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        key = None
        if key_path and os.path.exists(key_path):
            for key_class in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.DSSKey):
                try:
                    key = key_class.from_private_key_file(key_path, password=password)
                    break
                except Exception:
                    continue
            if not key:
                self.ssh_state = SSHState.DISCONNECTED
                raise Exception(f"Não foi possível carregar a chave privada de {key_path}")

        client.connect(
            hostname=host,
            port=port,
            username=username,
            password=password,
            pkey=key,
            timeout=15
        )
        self._ssh_client = client

        # MÁQUINA DE ESTADOS: Verifica se a sessão SSH já está em estado ROOT
        is_root = False
        if username.strip().lower() == "root":
            is_root = True
        else:
            try:
                # Executa verificação id -u no servidor para confirmar se o usuário é root
                stdin, stdout, stderr = client.exec_command("id -u")
                uid = stdout.read().decode('utf-8', errors='replace').strip()
                if uid == "0":
                    is_root = True
            except Exception as check_err:
                logger.debug("Não foi possível verificar UID do usuário SSH via id -u.", f"error={check_err}")

        nsdchat_bin = self.config.get("ssh_nsdchat_path", "/usr/local/aw/bin/nsdchat")

        if is_root:
            self.ssh_state = SSHState.CONNECTED_ROOT
            self._log("Conexão SSH estabelecida com sucesso. Estado: ROOT (Sudo desnecessário).", 
                      f"host={host}, user={username}, state={self.ssh_state.value}", "success")
        else:
            self.ssh_state = SSHState.CONNECTED_USER
            if self.config.get("ssh_use_sudo", False):
                self._log("Utilitário nsdchat conecta diretamente ao daemon P5 sem requerer sudo (sudo desativado para garantir integridade do canal stdin).", 
                          f"user={username}, nsdchat={nsdchat_bin}", "info")
            self._log("Conexão SSH estabelecida com sucesso. Estado: Usuário Comum.", 
                      f"host={host}, user={username}, state={self.ssh_state.value}", "success")

        return client

    def _run_commands_ssh(self, commands: List[str]) -> Tuple[bool, str]:
        try:
            client = self._get_ssh_client()
            
            nsdchat_cmd = self.config.get("ssh_nsdchat_path", "/usr/local/aw/bin/nsdchat")
            p5_user = self.config.get("user")
            p5_password = self.config.get("password")
            
            use_awsock = self.config.get("ssh_use_awsock", True)
            if p5_user and p5_password and use_awsock:
                nsdchat_cmd += f" -s awsock://{p5_user}:{p5_password}@127.0.0.1"
                
            commands_input = "\n".join(commands) + "\nexit\n"
            
            logger.debug("Executando nsdchat diretamente sem sudo (canal stdin íntegro).", f"cmd={nsdchat_cmd}")
            logger.debug("Enviando comandos Tcl via SSH.", f"nsdchat_cmd={nsdchat_cmd}, commands_count={len(commands)}")
            stdin, stdout, stderr = client.exec_command(nsdchat_cmd, timeout=30)
            
            stdin.write(commands_input)
            stdin.flush()
            
            stdout.channel.settimeout(30)
            stderr.channel.settimeout(30)
            
            stdout_str = stdout.read().decode('utf-8', errors='replace')
            stderr_str = stderr.read().decode('utf-8', errors='replace')
            
            exit_status = stdout.channel.recv_exit_status()
            stderr_sample = stderr_str.strip()[:200] if stderr_str.strip() else ""
            stdout_sample = stdout_str.strip()[:200] if stdout_str.strip() else ""
            logger.debug(
                "Retorno do comando SSH nsdchat.", 
                f"exit_status={exit_status}, stdout_len={len(stdout_str)}, stderr_len={len(stderr_str)}, stderr={repr(stderr_sample)}"
            )
            
            if exit_status != 0:
                return False, stderr_str.strip() or stdout_str.strip()
                
            return True, stdout_str
        except Exception as e:
            logger.error("Exceção na execução de comandos SSH.", f"error={str(e)}")
            if self._ssh_client is not None:
                try:
                    self._ssh_client.close()
                except Exception:
                    pass
            self._ssh_client = None
            self.ssh_state = SSHState.DISCONNECTED
            return False, f"Erro SSH: {str(e)}"

    def close(self):
        """
        Fecha recursos abertos (como conexões SSH).
        """
        if self._ssh_client is not None:
            try:
                self._ssh_client.close()
                self._log("Conexão SSH encerrada.", f"previous_state={self.ssh_state.value}", "info")
            except Exception:
                pass
            self._ssh_client = None
            self.ssh_state = SSHState.DISCONNECTED

    def convert_path(self, local_path: str) -> str:
        """
        Converte o caminho do Windows para o formato do volume no servidor P5.
        """
        normalized = local_path.replace("\\", "/")
        m = re.match(r'^[a-zA-Z]:(.*)', normalized)
        if m:
            p5_vol = self.config.get("volume", "/Volumes/volume_ocf").rstrip("/")
            path_part = m.group(1)
            converted = p5_vol + path_part
            logger.debug("Conversão de caminho efetuada com sucesso.", f"original='{local_path}', P5='{converted}'")
            return converted
        logger.debug("Caminho sem letra de unidade mantido como relativo/absoluto P5.", f"path='{normalized}'")
        return normalized

    def check_connection(self) -> bool:
        """
        Verifica a conexão com o servidor P5.
        """
        P5Tracker.set_action("Validando conectividade com o servidor P5")
        self.job_state = LTOJobState.CHECKING_CONNECTION
        if self.dry_run:
            self._log("Conectividade com o servidor P5: OK (Simulado)", "dry_run=True", "info")
            return True
            
        commands = [
            'set addr ""; catch {set addr [srvinfo address]}',
            'catch {puts $addr}',
            'set addr'
        ]
        success, stdout = self.run_commands(commands)
        if success and stdout.strip():
            clean_addr = ""
            for line in reversed(stdout.strip().splitlines()):
                l = line.strip()
                if l and not l.startswith("set ") and not l.startswith("catch ") and not l.startswith("if ") and l != "exit" and "can not find channel" not in l:
                    clean_addr = l
                    break
            if not clean_addr:
                clean_addr = stdout.strip().splitlines()[-1].strip()
            self._log(f"Conectado ao servidor P5 no endereço: {clean_addr}", f"raw_output={stdout.strip()}", "success")
            return True
        err_detail = stdout.strip() if stdout else "Sem resposta ou erro desconhecido"
        self._log(f"Não foi possível obter informações do servidor P5. Detalhes: {err_detail}", f"success={success}, stdout={stdout}", "error")
        return False

    def check_tape_space(self, plan_id: str, required_bytes: int) -> Tuple[bool, str]:
        """
        Valida se há fita online e espaço suficiente para gravação.
        Se o plano não reportar pool ou o pool for gerenciado dinamicamente pelo P5,
        o sistema realiza fallback seguro permitindo o início do Job.
        """
        P5Tracker.set_action(f"Validando fita e espaço em disco no Plano {plan_id}")
        self.job_state = LTOJobState.CHECKING_SPACE
        req_gb = required_bytes / (1024**3)
        if self.dry_run:
            self._log(f"Validando fita: Mock OK (Necessário: {req_gb:.2f} GB)", f"plan_id={plan_id}, req_bytes={required_bytes}", "info")
            return True, "Fita online e espaço suficiente (Simulado)."

        commands = [
            f"set plan {plan_id}",
            'set pool ""; catch {set pool [ArchivePlan $plan pool]}',
            'if {$pool eq "" || $pool eq "<empty>"} { catch {set pnames [Pool names]; set pool [lindex $pnames 0]} }',
            'set en "1"; catch {set en [Pool $pool enabled]}',
            'set mt ""; catch {set mt [Pool $pool mediatype]}',
            'set us ""; catch {set us [Pool $pool usage]}',
            'set vols ""; catch {set vols [Pool $pool volumes]}',
            'set tsz "0"; catch {set tsz [Pool $pool totalsize]}',
            'set usz "0"; catch {set usz [Pool $pool usedsize]}',
            'catch {puts [list $pool $en $mt $us $vols $tsz $usz]}',
            'list $pool $en $mt $us $vols $tsz $usz'
        ]

        success, stdout = self.run_commands(commands)
        if not success:
            logger.warning("Falha ao consultar pool do Archiware P5. Prosseguindo com delegação de mídia ao P5.", f"plan_id={plan_id}, raw_error={stdout}")
            return True, f"Pool delegado ao gerenciador do P5 (Aviso de consulta: {stdout[:80] if stdout else 'sem detalhes'})."

        pool_name = ""
        enabled = "1"
        mediatype = ""
        usage = ""
        volumes = []
        totalsize = 0
        usedsize = 0

        # Tenta interpretar saída da lista Tcl retornada
        lines = [l.strip() for l in stdout.splitlines() if l.strip() and not l.strip().startswith("%")]
        last_line = lines[-1] if lines else ""
        
        # Faz parse dos elementos retornados pelo 'list' do Tcl
        if last_line:
            parts = last_line.split()
            if len(parts) >= 1 and parts[0] != "<empty>" and parts[0] != '""':
                pool_name = parts[0]
            if len(parts) >= 2:
                enabled = parts[1]
            if len(parts) >= 3:
                mediatype = parts[2]
            if len(parts) >= 4:
                usage = parts[3]
            if len(parts) >= 6:
                try:
                    totalsize = int(parts[-2])
                    usedsize = int(parts[-1])
                except ValueError:
                    pass

        # Se mesmo com fallback nenhum pool foi nomeado, delega ao P5 Archive
        if not pool_name or pool_name in ("<empty>", '""'):
            logger.info("Pool de mídias não configurado explicitamente no plano; gerenciamento delegado ao P5.", f"plan_id={plan_id}")
            return True, f"Plano {plan_id} ativo com alocação dinâmica de mídia/fita pelo P5."

        if enabled == "0":
            logger.error(f"Pool '{pool_name}' está desabilitado no P5.", f"enabled_flag={enabled}")
            return False, f"O pool '{pool_name}' está desabilitado no P5."

        free_kb = totalsize - usedsize
        total_free_bytes = free_kb * 1024
        free_gb = total_free_bytes / (1024**3)

        # Se totalsize for informado e for insuficiente, alerta; se totalsize for 0 (fitas virtuais/sob demanda), aprova
        if totalsize > 0 and total_free_bytes < required_bytes:
            msg_err = f"Espaço insuficiente no pool '{pool_name}'. Livre: {free_gb:.2f} GB, Necessário: {req_gb:.2f} GB"
            logger.error(msg_err, f"pool={pool_name}, total_free_b={total_free_bytes}, req_b={required_bytes}")
            return False, msg_err

        msg_succ = f"Espaço verificado com sucesso no pool '{pool_name}'." + (f" Livre: {free_gb:.2f} GB" if totalsize > 0 else " Mídia LTO sob demanda.")
        logger.success(msg_succ, f"pool={pool_name}, mediatype={mediatype}")
        return True, msg_succ

    def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> Tuple[bool, str]:
        """
        Submete o arquivamento de uma pasta e retorna o ID do Job.
        """
        self.job_state = LTOJobState.SUBMITTING
        if self.dry_run:
            mock_job_id = "99999"
            self._log(f"Submetendo gravação da pasta '{p5_path}' no plano {plan_id} (Simulado)", f"mock_job={mock_job_id}", "info")
            return True, mock_job_id

        folder_name = os.path.basename(p5_path.rstrip("/"))
        P5Tracker.set_action(f"Submetendo arquivamento da pasta '{folder_name}' no Plano {plan_id}")
        commands = [
            f"set client {client_name}",
            f"set plan {plan_id}",
            f"set src {{{p5_path}}}",
            'set sel [ArchiveSelection create $client $plan]',
            'catch {ArchiveSelection $sel level full}',
            'ArchiveSelection $sel addentry $src',
            'catch {ArchiveSelection $sel entries}',
            f'catch {{ArchiveSelection $sel describe {{CLI - {folder_name}}}}}',
            'set job [ArchiveSelection $sel submit 1]',
            'catch {puts $job}',
            'set job'
        ]

        success, stdout = self.run_commands(commands)
        if not success:
            logger.error("Falha ao enviar comando de submissão de job ao nsdchat.", f"raw_output={stdout}")
            return False, f"Falha na comunicação com o nsdchat: {stdout}"

        # Lê a última linha não vazia do retorno, que contém o ID do Job gerado pelo submit
        job_lines = [l.strip() for l in stdout.splitlines() if l.strip() and not l.strip().startswith("%")]
        job_id = job_lines[-1] if job_lines else ""
        
        # Validação do Job ID (deve ser numérico ou conter ID de job P5)
        if job_id and (job_id.isdigit() or re.match(r'^\d+$', job_id)):
            logger.success(f"Job de arquivamento submetido com sucesso no P5. ID: {job_id}", f"folder={folder_name}, path={p5_path}")
            return True, job_id

        # Fallback caso haja prefixo ou texto na linha
        for line in reversed(job_lines):
            m = re.search(r'\b(\d{4,8})\b', line)
            if m:
                found_id = m.group(1)
                logger.success(f"Job de arquivamento identificado com sucesso no P5. ID: {found_id}", f"folder={folder_name}, path={p5_path}")
                return True, found_id

        logger.error("Job P5 não retornou ID válido.", f"raw_stdout={stdout}")
        return False, f"O Job não pôde ser iniciado. Detalhes: {stdout}"

    def monitor_job(self, job_id: str, total_bytes: int, file_count: int, write_speed_mb: float, overhead_per_file: float, progress_callback: Optional[Callable[[dict], None]] = None) -> Tuple[bool, str]:
        """
        Monitora o status de um Job ativo de arquivamento.
        """
        self.job_state = LTOJobState.MONITORING
        start_time = time.time()
        
        if self.dry_run:
            self._log(f"Iniciando gravação simulada do Job {job_id}", "dry_run=True", "info")
            for pct in range(0, 101, 10):
                elapsed = time.time() - start_time
                est_total = (total_bytes / (write_speed_mb * 1024 * 1024)) + (file_count * overhead_per_file)
                eta = (est_total * (100 - pct) / 100) if pct > 0 else est_total
                
                self._log(f"Progresso: [{pct}%] | Decorrido: {int(elapsed)}s | Falta: {int(eta)}s", f"speed={write_speed_mb}MB/s", "info")
                if progress_callback:
                    progress_callback({
                        "job_id": job_id,
                        "status": "running",
                        "pct": pct,
                        "elapsed": int(elapsed),
                        "eta": int(eta),
                        "speed": write_speed_mb if 0 < pct < 100 else 0.0,
                    })
                time.sleep(0.5)
            self._log("Gravação Simulada Concluída com Sucesso", f"job_id={job_id}", "success")
            self.job_state = LTOJobState.COMPLETED
            return True, "Concluido"

        self._log(f"Monitorando Job P5 {job_id} em tempo real", f"total_bytes={total_bytes}, files={file_count}", "info")
        
        last_kb: Optional[int] = None
        last_kb_time: Optional[float] = None
        unknown_retries = 0
        max_unknown_retries = 36  # 36 * 5s = 180 segundos (3 minutos) de tolerância enquanto o P5 monta fita/stream

        while True:
            # Consulta status, total gravado em KB, total de arquivos e report detalhado do Job
            # Utiliza retorno direto do interpretador Tcl REPL (format) sem invocar 'puts stdout',
            # prevenindo o erro 'can not find channel named "stdout"' em canais SSH não-interativos.
            commands = [
                f'set st "waiting"; catch {{set st [Job {job_id} status]}}',
                f"set kb 0; catch {{set kb [Job {job_id} totalkbytes]}}",
                f"set fl 0; catch {{set fl [Job {job_id} totalfiles]}}",
                f"set rep \"\"; catch {{set rep [Job {job_id} report]}}",
                f'format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {{"\\n" " "}} $rep]'
            ]
            success_mon, out_mon = self.run_commands(commands)
            if not success_mon:
                self._log(f"Falha ao ler telemetria do Job {job_id}. Tentando novamente em 5s...", f"raw_error={out_mon}", "warning")
                time.sleep(5)
                continue
                
            status = "waiting"
            current_kb = 0
            current_files = 0
            report_text = ""

            for line in out_mon.splitlines():
                line_s = line.strip()
                if line_s.startswith("%"):
                    line_s = line_s[1:].strip()
                if line_s.startswith("P5_MON|"):
                    parts = line_s.split("|", 4)
                    if len(parts) >= 2:
                        status = parts[1].strip().lower()
                    if len(parts) >= 3:
                        try:
                            current_kb = int(parts[2].strip())
                        except Exception:
                            current_kb = 0
                    if len(parts) >= 4:
                        try:
                            current_files = int(parts[3].strip())
                        except Exception:
                            current_files = 0
                    if len(parts) >= 5:
                        report_text = parts[4].strip()
                    break

            # Se não encontrou prefixo P5_MON, usa fallback com todo o out_mon
            if status in ("unknown", "waiting", ""):
                for line in out_mon.splitlines():
                    l_clean = line.strip().lower()
                    if l_clean in ("running", "completed", "finished", "started", "stopped", "canceled", "terminated", "waiting", "scheduled", "pending"):
                        status = l_clean
                        break
                report_text = out_mon

            now = time.time()
            elapsed = now - start_time
            base_duration = (total_bytes / (write_speed_mb * 1024 * 1024)) + (file_count * overhead_per_file)

            # 1. Extração de velocidade de gravação em MB/s
            # Prioridade 1: Leitura direta do report do P5 (ex: "198.38 MB/sec" ou "198.38 MB/s")
            p5_speed_mb = 0.0
            m_speed = re.search(r'([\d.,]+)\s*([KMG]B/(?:s|sec))', out_mon, re.IGNORECASE)
            if m_speed:
                try:
                    num_val = float(m_speed.group(1).replace(",", "."))
                    unit = m_speed.group(2).upper()
                    if "GB" in unit:
                        p5_speed_mb = num_val * 1024.0
                    elif "KB" in unit:
                        p5_speed_mb = num_val / 1024.0
                    else:
                        p5_speed_mb = num_val
                except Exception:
                    p5_speed_mb = 0.0

            # Prioridade 2: Cálculo dinâmico por delta de KB gravados entre ciclos de monitoramento
            if p5_speed_mb <= 0.0 and current_kb > 0:
                if last_kb is not None and last_kb_time is not None:
                    dt = now - last_kb_time
                    dkb = current_kb - last_kb
                    if dt > 0 and dkb > 0:
                        p5_speed_mb = (dkb / 1024.0) / dt
                if p5_speed_mb <= 0.0 and elapsed > 0:
                    p5_speed_mb = (current_kb / 1024.0) / elapsed

            if current_kb > 0:
                last_kb = current_kb
                last_kb_time = now

            # 2. Cálculo do progresso percentual (% do item atual)
            current_bytes = current_kb * 1024 if current_kb > 0 else 0
            if current_bytes == 0:
                # Fallback: extrai do texto do report (ex: "151.34 GB" ou "500 MB", excluindo unidades de velocidade como MB/sec)
                m_transf = re.search(r'([\d.,]+)\s*(TB|GB|MB)(?!\s*/(?:s|sec))', report_text, re.IGNORECASE)
                if m_transf:
                    try:
                        val_tr = float(m_transf.group(1).replace(",", "."))
                        u_tr = m_transf.group(2).upper()
                        if "TB" in u_tr:
                            current_bytes = int(val_tr * (1024**4))
                        elif "GB" in u_tr:
                            current_bytes = int(val_tr * (1024**3))
                        elif "MB" in u_tr:
                            current_bytes = int(val_tr * (1024**2))
                    except Exception:
                        pass

            pct = 0
            if total_bytes > 0 and current_bytes > 0:
                pct = int((current_bytes / total_bytes) * 100)
                pct = min(99, max(0, pct))

            # Verifica se há porcentagem explícita no report
            m_pct = re.search(r'(\d+)%', report_text) or re.search(r'percent\s+done:\s*(\d+)', report_text, re.IGNORECASE)
            if m_pct:
                pct = max(pct, int(m_pct.group(1)))

            if status in ("completed", "finished"):
                pct = 100

            # 3. Estimativa de tempo restante (ETA)
            if p5_speed_mb > 0 and total_bytes > 0:
                rem_bytes = max(0, total_bytes - current_bytes)
                eta = int(rem_bytes / (p5_speed_mb * 1024 * 1024))
            elif pct > 0 and elapsed > 0:
                eta = int((elapsed / pct) * (100 - pct))
            else:
                eta = max(0, int(base_duration - elapsed))

            # 4. Notifica interface gráfica e rastreador P5
            if progress_callback:
                progress_callback({
                    "job_id": job_id,
                    "status": status,
                    "pct": pct,
                    "elapsed": int(elapsed),
                    "eta": eta,
                    "speed": p5_speed_mb,
                })
            P5Tracker.update_job(job_id, status, pct, p5_speed_mb)
                
            if status in ("completed", "finished"):
                logger.info(f"Job P5 {job_id} atingiu estado terminal de conclusão: {status.upper()}", f"elapsed={int(elapsed)}s")
                break
            elif status in ("canceled", "terminated", "stopped"):
                logger.warning(f"Job P5 {job_id} foi finalizado ou cancelado no P5: {status.upper()}", f"elapsed={int(elapsed)}s")
                break
            elif status in ("running", "started"):
                unknown_retries = 0
                if int(elapsed) % 15 < 5:
                    logger.info(f"Gravando Job {job_id}: {pct}% | Velocidade: {p5_speed_mb:.1f} MB/s | Decorrido: {int(elapsed)}s | Falta: ~{int(eta)}s", f"report={report_text[:120]}")
            elif status in ("waiting", "pending", "scheduled", "queued", "hold") or "stream" in report_text.lower():
                unknown_retries = 0
                logger.info(f"Job P5 {job_id} na fila / aguardando fita e stream no P5... (Decorrido: {int(elapsed)}s)", f"report={report_text[:120]}")
            elif status == "unknown":
                unknown_retries += 1
                if unknown_retries <= max_unknown_retries:
                    logger.info(f"Job P5 {job_id} em inicialização no P5 ({unknown_retries}/{max_unknown_retries}). Aguardando daemon...", f"elapsed={int(elapsed)}s")
                else:
                    logger.error(f"Job {job_id} permaneceu em estado UNKNOWN por mais de {max_unknown_retries * 5}s no P5.", f"job_id={job_id}")
                    self.job_state = LTOJobState.ERROR
                    return False, "Estado não identificado"
                
            time.sleep(5)

        self._log(f"Verificando código de conclusão do Job {job_id}...", f"job_id={job_id}", "info")
        success_comp, out_comp = self.run_commands([f"Job {job_id} completion"])
        if not success_comp:
            logger.error(f"Falha ao consultar código de conclusão do Job {job_id}.", f"raw_output={out_comp}")
            self.job_state = LTOJobState.ERROR
            return False, "Estado não identificado"

        comp_lines = [l.strip() for l in out_comp.splitlines() if l.strip() and not l.strip().startswith("%")]
        completion_code = comp_lines[-1].lower() if comp_lines else "unknown"
        logger.info(f"Código de conclusão do Job {job_id}: {completion_code.upper()}", f"completion_raw={out_comp}")

        if completion_code == "success":
            self.job_state = LTOJobState.COMPLETED
            self._log(f"Job {job_id} concluído com sucesso total.", f"job_id={job_id}", "success")
            return True, "Concluido"
        elif completion_code == "warning":
            self.job_state = LTOJobState.COMPLETED
            self._log(f"Job {job_id} concluído com Alertas (warning).", f"job_id={job_id}", "warning")
            return True, "Concluido com Alerta"
        elif completion_code in ("exception", "failure"):
            self.job_state = LTOJobState.ERROR
            self._log(f"Job {job_id} falhou com erro: {completion_code.upper()}.", f"completion={completion_code}", "error")
            return False, "Erro"
        else:
            self.job_state = LTOJobState.ERROR
            self._log(f"Job {job_id} retornou código de conclusão não identificado: '{completion_code}'.", f"raw={completion_code}", "error")
            return False, "Estado não identificado"
