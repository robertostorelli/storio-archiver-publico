import os
import sys
import argparse
import time
from datetime import datetime, time as dt_time
from pathlib import Path
from typing import Callable, Optional

# Adiciona o diretório src ao path
sys.path.append(str(Path(__file__).resolve().parent))

if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

from logger import logger
import config
from spreadsheet_reader import SpreadsheetReader
from lto_writer import LTOWriter, SSHState, LTOJobState

def get_local_folder_info(path_str: str, dry_run: bool, scan_callback: Optional[Callable[[int, int], None]] = None) -> tuple[bool, int, int, str]:
    """
    Verifica se o caminho existe localmente e calcula o tamanho e quantidade de arquivos.
    Em modo dryrun, se o caminho não existir, simula valores padrão para fins de teste.
    """
    folder_path = Path(path_str)
    
    if not folder_path.exists() or not folder_path.is_dir():
        if dry_run:
            mock_size = 250 * 1024 * 1024 * 1024  # 250 GB
            mock_files = 1500
            msg_simple = f"Caminho '{path_str}' não existe fisicamente. Simulando pasta com {mock_files} arquivos ({mock_size / (1024**3):.1f} GB)."
            msg_dev = f"dry_run=True, path='{path_str}', mock_files={mock_files}, mock_bytes={mock_size}"
            logger.info(msg_simple, msg_dev)
            if scan_callback:
                scan_callback(mock_files, mock_size)
            return True, mock_size, mock_files, ""
        
        msg_err_simple = f"Caminho local '{path_str}' não existe ou não é um diretório."
        msg_err_dev = f"path='{path_str}', exists={folder_path.exists()}, is_dir={folder_path.is_dir() if folder_path.exists() else False}"
        logger.error(msg_err_simple, msg_err_dev)
        return False, 0, 0, msg_err_simple

    total_size = 0
    file_count = 0
    last_update = 0
    
    logger.info(f"Escaneando pasta e calculando tamanho local: {path_str}", f"resolved_path='{folder_path.resolve()}'")
    for root, _, files in os.walk(folder_path):
        for file in files:
            f_path = Path(root) / file
            try:
                if f_path.exists() and not f_path.is_symlink():
                    total_size += f_path.stat().st_size
                    file_count += 1
            except Exception as e:
                logger.debug(f"Erro ao obter stat do arquivo '{f_path}'", f"exception={str(e)}")
            
            agora = time.time()
            if agora - last_update >= 1:
                sys.stdout.write(f"\r  Arquivos escaneados: {file_count} | Tamanho parcial: {total_size / (1024**2):.2f} MB")
                sys.stdout.flush()
                if scan_callback:
                    scan_callback(file_count, total_size)
                last_update = agora
                
    sys.stdout.write(f"\r  [OK] Varredura de arquivos locais: {file_count} arquivos | Tamanho total: {total_size / (1024**3):.2f} GB\n")
    sys.stdout.flush()
    if scan_callback:
        scan_callback(file_count, total_size)
        
    logger.success(f"Varredura local concluída. Total: {file_count} arquivos ({total_size / (1024**3):.2f} GB).", f"path='{path_str}', total_bytes={total_size}")
    return True, total_size, file_count, ""

def is_within_schedule(start_str: str, end_str: str) -> tuple[bool, str]:
    """
    Verifica se o horário atual está dentro da janela de agendamento.
    Retorna (esta_ativo, mensagem_formatada).
    """
    try:
        now = datetime.now().time()
        sh, sm = [int(x) for x in start_str.strip().split(':')]
        eh, em = [int(x) for x in end_str.strip().split(':')]
        start = dt_time(sh, sm)
        end = dt_time(eh, em)
        
        if start > end:
            active = now >= start or now <= end
        elif start < end:
            active = start <= now <= end
        else:
            active = True
            
        return active, f"Horário atual ({now.strftime('%H:%M:%S')}) - Janela configurada: {start_str} às {end_str}"
    except Exception as e:
        logger.debug("Erro ao verificar horário do agendador", f"exception={str(e)}")
        return True, "Erro na validação do horário, liberando execução."

def run_backup_flow(dry_run: bool, event_callback: Callable[[str, dict], None], sheet_write: bool = False, ignore_schedule: bool = False) -> None:
    """
    Executa o fluxo de backup principal e emite eventos para o callback e logger ingest.log.
    """
    def log(msg: str, complex_msg: str = "", level: str = "info"):
        logger.log(msg, complex_msg=complex_msg, level=level)
        event_callback("LOG", {"msg": msg, "level": level, "complex": complex_msg})

    mode_str = "PRODUÇÃO/LIVE"
    if dry_run:
        mode_str = "SIMULAÇÃO NA PLANILHA / DRYRUN-SHEET" if sheet_write else "SIMULAÇÃO/DRYRUN (Seguro)"
        
    log(f"Iniciando fluxo de gravação Planilha -> LTO (Modo: {mode_str})", f"dry_run={dry_run}, sheet_write={sheet_write}, ignore_schedule={ignore_schedule}", "info")
    
    while True:
        if config.SCHEDULER_ENABLED and not ignore_schedule:
            waiting_logged = False
            while config.SCHEDULER_ENABLED:
                active, sched_msg = is_within_schedule(config.SCHEDULER_START, config.SCHEDULER_END)
                if active:
                    if waiting_logged:
                        log("Horário de agendamento alcançado! Retomando execução.", sched_msg, "success")
                    break
                if not waiting_logged:
                    log(f"Agendador ativo: Fora do horário de gravação ({config.SCHEDULER_START} às {config.SCHEDULER_END}). Aguardando início...", sched_msg, "info")
                    waiting_logged = True
                event_callback("WAITING_SCHEDULE", {
                    "start": config.SCHEDULER_START,
                    "end": config.SCHEDULER_END,
                    "now": datetime.now().strftime('%H:%M:%S'),
                    "active": False
                })
                time.sleep(5)

        log("Carregando configurações do arquivo de ambiente.", f"config_path='{config.CONFIG_INI_PATH}', use_ssh={config.USE_SSH}, ssh_host='{config.SSH_HOST}', ssh_user='{config.SSH_USER}'", "info")
        log("Conectando à planilha do Google Sheets.", f"spreadsheet_id='{config.SPREADSHEET_ID}', page='{config.SPREADSHEET_PAGE}', creds_path='{config.GOOGLE_CREDS_PATH}'", "info")

        reader = SpreadsheetReader(
            spreadsheet_id=config.SPREADSHEET_ID,
            page_name=config.SPREADSHEET_PAGE,
            credentials_path=config.GOOGLE_CREDS_PATH
        )

        def update_sheet_status(path: str, status: str, row: int) -> bool:
            if dry_run and not sheet_write:
                log(f"[SIMULAÇÃO PLANILHA] Linha {row} - Caminho: '{path}' -> Status simulado para: '{status}'", f"row={row}, path='{path}', status='{status}'", "info")
                return True
            success = reader.update_status(path, status, row)
            if not success:
                log(f"Aviso: Não foi possível atualizar o status para '{status}' na planilha (linha {row}).", f"row={row}, path='{path}'", "warning")
            return success

        def update_sheet_job_id(job_id: str, row: int) -> bool:
            if dry_run and not sheet_write:
                log(f"[SIMULAÇÃO PLANILHA] Linha {row} -> Job ID simulado para: '{job_id}'", f"row={row}, job_id='{job_id}'", "info")
                return True
            success = reader.update_job_id(job_id, row)
            if not success:
                log(f"Aviso: Não foi possível atualizar o Job ID para '{job_id}' na planilha (linha {row}).", f"row={row}, job_id='{job_id}'", "warning")
            return success

        p5_config = {
            "ip": config.P5_IP,
            "user": config.P5_USER,
            "password": config.P5_PASSWORD,
            "volume": config.P5_VOLUME,
            "nsdchat_path": config.NSDCHAT_PATH,
            "use_ssh": config.USE_SSH,
            "ssh_host": config.SSH_HOST,
            "ssh_port": config.SSH_PORT,
            "ssh_user": config.SSH_USER,
            "ssh_password": config.SSH_PASSWORD,
            "ssh_key_path": config.SSH_KEY_PATH,
            "ssh_use_sudo": config.SSH_USE_SUDO,
            "ssh_use_awsock": config.SSH_USE_AWSOCK,
            "ssh_nsdchat_path": config.SSH_NSDCHAT_PATH
        }
        
        writer = LTOWriter(p5_config=p5_config, dry_run=dry_run, log_fn=None)

        try:
            log("Validando conectividade com o servidor Archiware P5...", f"p5_ip='{config.P5_IP}', use_ssh={config.USE_SSH}", "info")
            if not writer.check_connection():
                if not dry_run:
                    if config.SCHEDULER_ENABLED and not ignore_schedule:
                        log("Falha ao conectar ao servidor Archiware P5. Agendador ativo: tentando novamente em 5 minutos...", f"p5_config={p5_config}", "warning")
                        event_callback("WAITING_SCHEDULE", {
                            "start": config.SCHEDULER_START,
                            "end": config.SCHEDULER_END,
                            "now": datetime.now().strftime('%H:%M:%S'),
                            "active": False,
                            "connection_error": True
                        })
                        time.sleep(300)
                        continue
                    else:
                        log("Falha ao conectar ao servidor Archiware P5. Encerrando programa.", f"p5_config={p5_config}", "error")
                        event_callback("FINISHED", {"success_count": 0, "error_count": 0, "status": "critical_error"})
                        return
                else:
                    log("Aviso: Falha de conexão simulada, prosseguindo no modo Simulação.", "dry_run=True", "warning")

            log(f"Máquina de Estado SSH: {writer.ssh_state.value}", f"ssh_state={writer.ssh_state.name}", "info")

            log("Lendo dados da planilha Google Sheets...", f"spreadsheet_id='{config.SPREADSHEET_ID}'", "info")
            df = reader.read_data()
            if df is None or not reader.validate_data(df):
                if config.SCHEDULER_ENABLED and not ignore_schedule:
                    log("Planilha sem dados válidos ou falha na leitura. Agendador ativo: tentando novamente em 5 minutos...", f"df_is_none={df is None}", "warning")
                    event_callback("WAITING_SCHEDULE", {
                        "start": config.SCHEDULER_START,
                        "end": config.SCHEDULER_END,
                        "now": datetime.now().strftime('%H:%M:%S'),
                        "active": False,
                        "sheet_error": True
                    })
                    time.sleep(300)
                    continue
                else:
                    log("Planilha sem dados válidos ou ilegível. Encerrando programa.", f"df_is_none={df is None}", "error")
                    event_callback("FINISHED", {"success_count": 0, "error_count": 0, "status": "critical_error"})
                    return

            col_path_name = df.columns[0]
            col_status_name = df.columns[1]
            
            target_statuses = ["processar", "autologagem"]
            if config.PROCESSAR_LOGADO:
                target_statuses.append("logado")
                
            df_todo = df[df[col_status_name].astype(str).str.strip().str.lower().isin(target_statuses)]
            total_todo = len(df_todo)
            
            status_desc_parts = ["'Processar'", "'AutoLogagem'"]
            if config.PROCESSAR_LOGADO:
                status_desc_parts.append("'Logado'")
            status_desc = ", ".join(status_desc_parts[:-1]) + " ou " + status_desc_parts[-1]
            log(f"Encontrados {total_todo} arquivos/pastas pendentes com status {status_desc}.", f"total_rows={len(df)}, total_todo={total_todo}, processar_logado={config.PROCESSAR_LOGADO}", "info")
            
            if total_todo == 0:
                if config.SCHEDULER_ENABLED and not ignore_schedule:
                    log(f"Nenhum arquivo pendente na planilha neste momento. Agendador ativo: aguardando antes de verificar novamente na janela atual ou no próximo ciclo...", "total_todo=0, waiting", "info")
                    event_callback("WAITING_SCHEDULE", {
                        "start": config.SCHEDULER_START,
                        "end": config.SCHEDULER_END,
                        "now": datetime.now().strftime('%H:%M:%S'),
                        "active": False,
                        "idle_waiting": True
                    })
                    time.sleep(300)
                    continue
                else:
                    log("Nenhum arquivo para processar. Finalizando.", "total_todo=0", "success")
                    event_callback("FINISHED", {"success_count": 0, "error_count": 0, "status": "no_work"})
                    return

            event_callback("START", {"total_items": total_todo})

            plan_id = "10002"
            client_name = "localhost"
            
            success_count = 0
            error_count = 0
            paused_by_schedule = False

            for idx, (df_idx, row) in enumerate(df_todo.iterrows(), 1):
                if config.SCHEDULER_ENABLED and not ignore_schedule:
                    active, sched_msg = is_within_schedule(config.SCHEDULER_START, config.SCHEDULER_END)
                    if not active:
                        log(f"Horário limite do agendador alcançado ({config.SCHEDULER_END}). Pausando gravação até o próximo período operacional ({config.SCHEDULER_START}).", sched_msg, "warning")
                        paused_by_schedule = True
                        break

                local_path = str(row[col_path_name]).strip().strip('\'"').strip()
                spreadsheet_row = int(df_idx) + 2
                
                event_callback("START_ITEM", {
                    "index": idx,
                    "total": total_todo,
                    "path": local_path
                })
                
                log(f"Processando item [{idx}/{total_todo}]: '{local_path}'", f"spreadsheet_row={spreadsheet_row}", "info")
                
                if not local_path or local_path.lower() in ("nan", "none", "null", ""):
                    log(f"Caminho vazio ou inválido na linha [{spreadsheet_row}]. Marcando como erro.", f"invalid_path='{local_path}'", "error")
                    update_sheet_status(local_path, "erro", spreadsheet_row)
                    error_count += 1
                    event_callback("ITEM_COMPLETE", {"index": idx, "path": local_path, "status": "erro"})
                    continue

                # Validação em tempo real do status na planilha:
                # Se o usuário alterou o status da linha no Google Sheets após o início do lote
                # (ex: para 'Logado' com Processar Logado desativado, 'Concluido', 'Pausa', 'Cancelado'),
                # respeitamos a alteração manual e ignoramos a gravação deste item.
                current_target_statuses = ["processar", "autologagem"]
                if config.PROCESSAR_LOGADO:
                    current_target_statuses.append("logado")

                live_status = reader.get_status_of_row(spreadsheet_row)
                if live_status is not None and live_status != "":
                    live_status_clean = live_status.strip().lower()
                    if live_status_clean not in current_target_statuses:
                        log(f"Status da linha [{spreadsheet_row}] foi alterado na planilha para '{live_status}'. Ignorando gravação conforme alteração manual.", f"path='{local_path}', new_status='{live_status}'", "warning")
                        event_callback("ITEM_COMPLETE", {"index": idx, "path": local_path, "status": live_status})
                        continue

                log("Atualizando status na planilha para 'Processando'...", f"row={spreadsheet_row}", "info")
                update_sheet_status(local_path, "Processando", spreadsheet_row)
         
                def scan_cb(files, size):
                    event_callback("SCANNING", {"files": files, "size": size})
                    
                log("Escaneando arquivos locais...", f"local_path='{local_path}'", "info")
                success, size_bytes, file_count, err_msg = get_local_folder_info(local_path, dry_run, scan_cb)
                if not success:
                    log(f"Validação local falhou: {err_msg}", f"path='{local_path}', err='{err_msg}'", "error")
                    update_sheet_status(local_path, "Erro", spreadsheet_row)
                    error_count += 1
                    event_callback("ITEM_COMPLETE", {"index": idx, "path": local_path, "status": "Erro"})
                    continue
         
                log(f"Pasta escaneada com sucesso. Total: {file_count} arquivos | {size_bytes / (1024**3):.2f} GB", f"bytes={size_bytes}, files={file_count}", "success")
         
                p5_path = writer.convert_path(local_path)
                log(f"Caminho convertido para servidor P5: '{p5_path}'", f"windows_path='{local_path}', p5_path='{p5_path}'", "info")
         
                log("Validando espaço e status da fita no P5...", f"plan_id='{plan_id}', req_bytes={size_bytes}", "info")
                success, space_msg = writer.check_tape_space(plan_id, size_bytes)
                if not success:
                    log(f"Validação de espaço/fita falhou: {space_msg}", f"plan_id='{plan_id}', space_msg='{space_msg}'", "error")
                    update_sheet_status(local_path, "Erro", spreadsheet_row)
                    error_count += 1
                    event_callback("ITEM_COMPLETE", {"index": idx, "path": local_path, "status": "Erro"})
                    continue
                    
                log(f"Fita validada: {space_msg}", f"space_msg='{space_msg}'", "success")
         
                log("Submetendo gravação ao plano Archiware P5...", f"plan_id='{plan_id}', client='{client_name}', src='{p5_path}'", "info")
                success, job_id_or_err = writer.archive_folder(plan_id, client_name, p5_path)
                if not success:
                    log(f"Falha ao submeter arquivamento: {job_id_or_err}", f"err='{job_id_or_err}'", "error")
                    update_sheet_status(local_path, "Erro", spreadsheet_row)
                    error_count += 1
                    event_callback("ITEM_COMPLETE", {"index": idx, "path": local_path, "status": "Erro"})
                    continue
                
                job_id = job_id_or_err
                log(f"Gravação iniciada com sucesso. Job ID: {job_id}", f"job_id='{job_id}'", "success")
                event_callback("JOB_SUBMITTED", {"job_id": job_id})
                
                update_sheet_job_id(job_id, spreadsheet_row)
         
                def prog_cb(progress_data):
                    event_callback("JOB_PROGRESS", progress_data)
         
                success, final_status = writer.monitor_job(
                    job_id=job_id,
                    total_bytes=size_bytes,
                    file_count=file_count,
                    write_speed_mb=config.LTO_WRITE_SPEED_MB,
                    overhead_per_file=config.LTO_FILE_OVERHEAD,
                    progress_callback=prog_cb
                )
         
                log(f"Atualizando status na planilha para '{final_status}'...", f"row={spreadsheet_row}, final_status='{final_status}'", "success" if success else "error")
                update_sheet_status(local_path, final_status, spreadsheet_row)
                if success:
                    success_count += 1
                else:
                    error_count += 1
                event_callback("ITEM_COMPLETE", {"index": idx, "path": local_path, "status": final_status})
         
            if paused_by_schedule:
                log(f"Processamento interrompido pelo agendador. Itens processados neste ciclo: Sucesso={success_count} | Erro={error_count}. Retornando ao modo de espera do agendador.", f"success={success_count}, error={error_count}", "info")
                event_callback("WAITING_SCHEDULE", {
                    "start": config.SCHEDULER_START,
                    "end": config.SCHEDULER_END,
                    "now": datetime.now().strftime('%H:%M:%S'),
                    "active": False,
                    "paused_in_loop": True
                })
            else:
                log(f"Processamento concluído. Sucesso: {success_count} | Erro: {error_count}", f"total_processed={total_todo}, successes={success_count}, errors={error_count}", "success")
                if config.SCHEDULER_ENABLED and not ignore_schedule:
                    log(f"Agendador operacional permanente ATIVO: O lote foi concluído. Aguardando para a próxima verificação na janela ({config.SCHEDULER_START}-{config.SCHEDULER_END}) ou próximo ciclo.", "scheduler_continue=True", "info")
                    event_callback("WAITING_SCHEDULE", {
                        "start": config.SCHEDULER_START,
                        "end": config.SCHEDULER_END,
                        "now": datetime.now().strftime('%H:%M:%S'),
                        "active": False,
                        "cycle_complete": True
                    })
                    time.sleep(300)
                    continue
                else:
                    event_callback("FINISHED", {
                        "success_count": success_count,
                        "error_count": error_count,
                        "status": "success"
                    })
                    return
        finally:
            try:
                writer.close()
            except Exception:
                pass

def main():
    parser = argparse.ArgumentParser(description="Automação de Gravação de Planilha Google Sheets para LTO via Archiware P5.")
    parser.add_argument("--cli", action="store_true", help="Executa em modo linha de comando (CLI) puro.")
    parser.add_argument("--live", action="store_true", help="Executa o processo de gravação real (apenas para modo CLI).")
    parser.add_argument("--dryrun", action="store_true", default=None, help="Executa em modo simulação (apenas para modo CLI).")
    parser.add_argument("-sheet", "--sheet", "--dryrun-sheet", action="store_true", dest="dryrun_sheet", help="Executa um dry run que lê e escreve na planilha real (simulando a gravação LTO).")
    parser.add_argument("--ignore-schedule", action="store_true", help="Ignora o agendador de horário, forçando a execução imediata na CLI.")
    parser.add_argument("--scan", type=str, help="Executa a varredura e comparação de uma pasta base ou caminho com o P5 e a planilha.")
    parser.add_argument("--auto-add", action="store_true", help="Quando usado com --scan, insere automaticamente na planilha com status AutoLogagem os itens não logados.")
    
    args = parser.parse_args()
    
    if args.scan:
        from scanner import FolderScanner
        print("=" * 80)
        print(f" VARREDURA E COMPARAÇÃO P5 / PLANILHA: {args.scan}")
        print("=" * 80)
        reader = SpreadsheetReader(
            spreadsheet_id=config.SPREADSHEET_ID,
            page_name=config.SPREADSHEET_PAGE,
            credentials_path=config.GOOGLE_CREDS_PATH
        )
        df_sheet = reader.read_data()
        
        p5_config = {
            "ip": config.P5_IP,
            "user": config.P5_USER,
            "password": config.P5_PASSWORD,
            "volume": config.P5_VOLUME,
            "nsdchat_path": config.NSDCHAT_PATH,
            "use_ssh": config.USE_SSH,
            "ssh_host": config.SSH_HOST,
            "ssh_port": config.SSH_PORT,
            "ssh_user": config.SSH_USER,
            "ssh_password": config.SSH_PASSWORD,
            "ssh_key_path": config.SSH_KEY_PATH,
            "ssh_use_sudo": config.SSH_USE_SUDO,
            "ssh_use_awsock": config.SSH_USE_AWSOCK,
            "ssh_nsdchat_path": config.SSH_NSDCHAT_PATH
        }
        writer = LTOWriter(p5_config=p5_config, dry_run=args.dryrun if args.dryrun is not None else True)
        scanner = FolderScanner(writer=writer, dry_run=args.dryrun if args.dryrun is not None else False)
        
        try:
            results = scanner.scan_and_compare(args.scan, df_sheet=df_sheet)
        finally:
            writer.close()

        print(f"\nTotal de pastas analisadas: {len(results)}\n")
        print(f"{'Pasta':<45} | {'Status P5':<25} | {'Planilha':<20} | {'Tamanho':<10}")
        print("-" * 110)
        items_to_add = []
        for r in results:
            short_p = r['local_path'] if len(r['local_path']) <= 45 else '...' + r['local_path'][-42:]
            print(f"{short_p:<45} | {r['p5_status_str']:<25} | {r['sheet_status']:<20} | {r['size_gb']} GB")
            if r['selected']:
                items_to_add.append(r)
                
        if args.auto_add and items_to_add:
            print(f"\nInserindo {len(items_to_add)} itens na planilha como 'AutoLogagem'...")
            succ, added, msg = reader.append_autologagem_rows(items_to_add)
            print(f"Resultado: {msg}")
        return

    if args.cli:
        dry_run = True
        sheet_write = False
        
        if args.dryrun_sheet:
            dry_run = True
            sheet_write = True
        elif args.live:
            dry_run = False
            sheet_write = True
            
        header_text = f"INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: {'DRYRUN-SHEET' if args.dryrun_sheet else ('SIMULAÇÃO/DRYRUN' if dry_run else 'PRODUÇÃO/LIVE')})"
        logger.info(header_text, f"args={args}")
        print("=" * 80)
        print(f" {header_text}")
        print("=" * 80)
        
        def cli_callback(event_type: str, data: dict):
            if event_type == "LOG":
                level = data.get("level", "info").upper()
                msg = data.get("msg", "")
                print(f"[{level}] {msg}")
            elif event_type == "START":
                print(f"[CLI] Iniciando gravação de {data['total_items']} itens.")
            elif event_type == "START_ITEM":
                print(f"\n[CLI] Item {data['index']}/{data['total']}: {data['path']}")
            elif event_type == "SCANNING":
                sys.stdout.write(f"\r  Escaneando: {data['files']} arquivos | {data['size'] / (1024**2):.2f} MB")
                sys.stdout.flush()
            elif event_type == "JOB_PROGRESS":
                pct = data.get("pct", 0)
                elapsed = data.get("elapsed", 0)
                eta = data.get("eta", 0)
                speed = data.get("speed", 0.0)
                sys.stdout.write(f"\r  Gravação: {pct}% | Decorrido: {elapsed}s | Falta: {eta}s | Vel: {speed:.1f} MB/s")
                sys.stdout.flush()
            elif event_type == "ITEM_COMPLETE":
                print(f"\n[CLI] Concluído item {data['index']} com status: {data['status']}")
            elif event_type == "WAITING_SCHEDULE":
                sys.stdout.write(f"\r  [AGENDADOR] Fora da janela operacional ({data.get('start', '21:00')} - {data.get('end', '06:00')}). Aguardando... ({data.get('now', '')})")
                sys.stdout.flush()
            elif event_type == "FINISHED":
                print("\n" + "=" * 80)
                print(f" PROCESSAMENTO TERMINADO. Sucessos: {data['success_count']} | Erros: {data['error_count']}")
                print("=" * 80)

        run_backup_flow(dry_run=dry_run, event_callback=cli_callback, sheet_write=sheet_write, ignore_schedule=args.ignore_schedule)
    else:
        try:
            import gui
            gui.run_gui()
        except ImportError as e:
            logger.error(f"Falha ao carregar a interface gráfica.", f"exception={str(e)}")
            print(f"[ERRO CRÍTICO] Falha ao carregar a interface gráfica: {e}")
            print("Tente rodar com a flag --cli se preferir o terminal: python src/main.py --cli")
            sys.exit(1)

if __name__ == "__main__":
    main()
