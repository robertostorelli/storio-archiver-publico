import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional, Callable
import concurrent.futures
import pandas as pd

from logger import logger
import config
from lto_writer import LTOWriter, P5Tracker

def parse_size_to_bytes(size_val: Any) -> Optional[int]:
    """
    Interpreta diferentes formatos de tamanho (ex: '152 GB', '51,4 GB', '1518.5', bytes brutos)
    e retorna o valor equivalente padronizado em Bytes (int).
    """
    if size_val is None:
        return None
    s = str(size_val).strip()
    if not s or s.lower() in ("nan", "none", "--", ""):
        return None

    s_upper = s.upper()
    if "TB" in s_upper:
        num_str = re.sub(r"[^\d.,]", "", s).replace(",", ".")
        try:
            return int(float(num_str) * (1024**4))
        except Exception:
            return None
    elif "GB" in s_upper:
        num_str = re.sub(r"[^\d.,]", "", s).replace(",", ".")
        try:
            return int(float(num_str) * (1024**3))
        except Exception:
            return None
    elif "MB" in s_upper:
        num_str = re.sub(r"[^\d.,]", "", s).replace(",", ".")
        try:
            return int(float(num_str) * (1024**2))
        except Exception:
            return None
    elif "KB" in s_upper:
        num_str = re.sub(r"[^\d.,]", "", s).replace(",", ".")
        try:
            return int(float(num_str) * 1024)
        except Exception:
            return None
    elif "B" in s_upper and not any(k in s_upper for k in ("GB", "MB", "TB", "KB")):
        num_str = re.sub(r"[^\d]", "", s)
        try:
            return int(num_str)
        except Exception:
            return None
    else:
        clean_num = s.replace(" ", "")
        if clean_num.isdigit():
            val = int(clean_num)
            if val < 50000:
                return int(val * (1024**3))
            return val
        else:
            try:
                val_float = float(clean_num.replace(",", "."))
                if val_float < 50000:
                    return int(val_float * (1024**3))
                return int(val_float)
            except Exception:
                return None

class FolderScanner:
    """
    Módulo responsável por escanear pastas locais, converter caminhos para P5,
    consultar o catálogo do Archiware P5 via nsdchat (Tcl) e cruzar informações
    com a planilha do Google Sheets.
    """

    def __init__(self, writer: Optional[LTOWriter] = None, dry_run: bool = False):
        self.writer = writer
        self.dry_run = dry_run

    @staticmethod
    def is_drive_root(path_str: str) -> bool:
        """Verifica se o caminho informado é a raiz de uma unidade (ex: Y:\, Y:/, Y:)."""
        clean = path_str.strip()
        return bool(re.match(r'^[a-zA-Z]:[\\/]*$', clean)) or clean in ("/", "\\")

    @staticmethod
    def is_project_folder(path_str: str) -> bool:
        """
        Determina se o caminho já representa um projeto individual direto.
        Critérios:
        1. O nome da pasta começa com data no formato YYMMDD_ (ex: 250315_PROGRAMA_Z_MARCO).
        2. Ou a profundidade a partir da unidade já possui 2 ou mais níveis abaixo da raiz
           (ex: Y:\00_NOVOS_NEGOCIOS\250315_PROGRAMA_Z_MARCO -> len(parts) >= 3).
        """
        p = Path(path_str)
        folder_name = p.name
        # Padrão típico de projetos: 6 dígitos seguidos de underscore (ex: 250315_...)
        if re.match(r'^\d{6}_', folder_name):
            return True
            
        parts = p.parts
        # parts ex: ('Y:\\', '00_NOVOS_NEGOCIOS', 'PROJETO') -> len >= 3
        if len(parts) >= 3:
            return True
            
        return False

    def resolve_single_path(self, path_str: str, expand_subdirs: bool = True) -> List[str]:
        """
        Resolve um caminho conforme a hierarquia da Bufalos:
        1. Se for Raiz de Unidade (ex: Y:\):
           Varre todas as pastas de categoria (nível 1: 00_NOVOS_NEGOCIOS, 01_CLIENTE_A, ...)
           e extrai todos os projetos contidos nelas (nível 2).
        2. Se for uma Pasta de Categoria (ex: Y:\00_NOVOS_NEGOCIOS):
           Extrai todas as pastas de projetos contidas nela.
        3. Se for um Projeto Direto (ex: Y:\00_NOVOS_NEGOCIOS\250315_PROGRAMA_Z_MARCO):
           Retorna diretamente esse projeto (sem entrar nas subpastas internas de material/edição).
        """
        clean_path = path_str.strip().strip('\'"').strip()
        if not clean_path:
            return []

        if not expand_subdirs:
            return [clean_path]

        # Caso 3: É um projeto direto
        if self.is_project_folder(clean_path):
            logger.info(f"Caminho identificado como Projeto individual: '{clean_path}'. Analisando projeto diretamente.", f"path='{clean_path}'")
            return [clean_path]

        p_obj = Path(clean_path)

        # Caso 1: É a raiz da unidade (ex: Y:\)
        if self.is_drive_root(clean_path):
            logger.info(f"Caminho identificado como Raiz de Unidade: '{clean_path}'. Varrendo categorias e projetos a partir do 1º nível...", f"root='{clean_path}'")
            if p_obj.exists() and p_obj.is_dir():
                found_projects = []
                try:
                    category_dirs = [
                        cat for cat in p_obj.iterdir()
                        if cat.is_dir() and not cat.name.startswith(('.', '$')) and cat.name not in ('System Volume Information', '$RECYCLE.BIN')
                    ]
                    for cat in sorted(category_dirs):
                        try:
                            proj_dirs = [
                                str(proj) for proj in cat.iterdir()
                                if proj.is_dir() and not proj.name.startswith(('.', '$'))
                            ]
                            found_projects.extend(sorted(proj_dirs))
                        except Exception as e_cat:
                            logger.warning(f"Não foi possível acessar a pasta de categoria '{cat.name}': {e_cat}", "")
                except Exception as e_root:
                    logger.error(f"Erro ao listar a raiz '{clean_path}': {e_root}", "")
                
                if found_projects:
                    logger.info(f"Varredura da raiz '{clean_path}' concluída: {len(found_projects)} projetos encontrados.", f"count={len(found_projects)}")
                    return found_projects
            return [clean_path]

        # Caso 2: É uma pasta de categoria (ex: Y:\00_NOVOS_NEGOCIOS)
        if p_obj.exists() and p_obj.is_dir():
            try:
                subdirs = [
                    str(p) for p in p_obj.iterdir()
                    if p.is_dir() and not p.name.startswith(('.', '$'))
                ]
                if subdirs:
                    logger.info(f"Pasta de categoria identificada: '{clean_path}'. Encontrados {len(subdirs)} projetos contidos.", f"category='{clean_path}', count={len(subdirs)}")
                    return sorted(subdirs)
            except Exception as e_sub:
                logger.warning(f"Erro ao listar subpastas de '{clean_path}': {e_sub}", "")

        # Se não tiver subpastas ou não existir fisicamente (offline/mock), mantém o caminho
        return [clean_path]

    def parse_input_paths(self, text_input: str, expand_subdirs: bool = True) -> List[str]:
        """
        Interpreta o texto inserido no textpad (uma pasta ou múltiplos caminhos linha a linha),
        aplicando a resolução inteligente da hierarquia.
        """
        raw_lines = [line.strip().strip('\'"').strip() for line in text_input.strip().splitlines() if line.strip()]
        if not raw_lines:
            return []

        resolved_paths: List[str] = []
        for line in raw_lines:
            resolved_paths.extend(self.resolve_single_path(line, expand_subdirs=expand_subdirs))

        # Remove duplicatas preservando a ordem
        unique_paths = list(dict.fromkeys(resolved_paths))
        logger.info(f"Lista final de projetos para varredura: {len(unique_paths)} item(ns).", f"paths_count={len(unique_paths)}")
        return unique_paths

    def convert_path(self, local_path: str) -> str:
        """
        Aplica a mesma regra de conversão de caminhos Windows para volume P5.
        Exemplo: 'Y:\01_CLIENTE_A\260922_CLIENTE_A_CAMPANHA' -> '/Volumes/volume_ocf/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA'
        """
        if self.writer:
            return self.writer.convert_path(local_path)
            
        normalized = local_path.replace("\\", "/")
        m = re.match(r'^[a-zA-Z]:(.*)', normalized)
        if m:
            p5_vol = config.P5_VOLUME.rstrip("/")
            path_part = m.group(1)
            return p5_vol + path_part
        return normalized

    def query_p5_indexing(
        self,
        p5_paths: List[str],
        path_to_job: Optional[Dict[str, str]] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Consulta o Archiware P5 em lote usando comandos Tcl do manual CLI (cli.pdf)
        para verificar se cada caminho já está indexado/arquivado no catálogo P5
        e obter o tamanho real em bytes gravados (via ArchiveEntry size ou Job totalkbytes).
        
        Comandos P5 utilizados:
        - ArchivePlan <plan> database
        - ArchiveEntry handle <client> <path> <database>
        - ArchiveEntry <handle> status  -> 'indexed' ou 'unknown'
        - ArchiveEntry <handle> volume  -> Lista de volumes/fitas LTO
        - ArchiveEntry <handle> size    -> Tamanho direto em bytes
        - Job <jobid> totalkbytes       -> Total gravado em KBytes (convertido para Bytes reais * 1024)
        """
        results: Dict[str, Dict[str, Any]] = {}
        P5Tracker.set_action(f"Consultando catálogo P5 para {len(p5_paths)} item(ns)")
        
        # Inicializa padrão como não indexado
        for p in p5_paths:
            results[p] = {
                "indexed": False,
                "status": "unknown",
                "volumes": [],
                "btime": "",
                "size": "",
                "error": ""
            }

        if self.dry_run or not self.writer:
            logger.info("Consulta P5 executada em modo Simulação/Mock.", f"total_paths={len(p5_paths)}")
            for p in p5_paths:
                jid = path_to_job.get(p, "") if path_to_job else ""
                # Simula que pastas contendo 'concluido' ou 'cliente_b' estão indexadas para testes
                is_mock_indexed = "cliente_b" in p.lower() or "concluido" in p.lower()
                results[p] = {
                    "indexed": is_mock_indexed,
                    "status": "indexed" if is_mock_indexed else "unknown",
                    "volumes": ["LTO_MOCK_001"] if is_mock_indexed else [],
                    "btime": "1758500000" if is_mock_indexed else "",
                    "size": "140660178944" if is_mock_indexed else "",
                    "error": ""
                }
            return results

        # Consulta real ao P5 via LTOWriter (nsdchat / SSH)
        # Executa todos os caminhos em UMA ÚNICA chamada contínua e direta (sem lotes),
        # estabelecendo apenas 1 sessão SSH para velocidade máxima (< 2s para centenas de itens).
        cmd_proc = (
            'proc check_entry {orig_p job_id} {'
            ' set h "";'
            ' catch {set h [ArchiveEntry handle localhost $orig_p "Default Archive"]};'
            ' if {$h eq "" && ![string match "*/" $orig_p]} {'
            '   catch {set h [ArchiveEntry handle localhost "$orig_p/" "Default Archive"]};'
            ' };'
            ' if {$h eq ""} {'
            '   catch {set h [ArchiveEntry handle localhost $orig_p "Default-Archive"]};'
            ' };'
            ' set st ""; set vol ""; set btime ""; set sz 0;'
            ' if {$h ne ""} {'
            '   set st "indexed";'
            '   catch {set vol [ArchiveEntry $h volume]};'
            '   catch {set btime [ArchiveEntry $h btime]};'
            '   catch {'
            '     set direct_sz [ArchiveEntry $h size];'
            '     if {$direct_sz ne ""} {'
            '       set fsz [lindex $direct_sz 0];'
            '       if {$fsz ne "" && $fsz > 0} { set sz $fsz };'
            '     };'
            '   };'
            ' };'
            ' if {$sz == 0 && $job_id ne ""} {'
            '   catch {'
            '     set j_kb [Job $job_id totalkbytes];'
            '     if {$j_kb ne "" && $j_kb > 0} {'
            '       set sz [expr {wide($j_kb) * 1024}];'
            '       if {$st eq ""} { set st "indexed" };'
            '     };'
            '   };'
            ' };'
            ' if {$st ne "" && $st ne "unknown"} {'
            '   catch {puts "RESULT|$orig_p|$st|$vol|$btime|$sz"};'
            '   return "RESULT|$orig_p|$st|$vol|$btime|$sz";'
            ' } else {'
            '   catch {puts "RESULT|$orig_p|unknown|||0"};'
            '   return "RESULT|$orig_p|unknown|||0";'
            ' };'
            '}'
        )

        total_paths = len(p5_paths)
        P5Tracker.set_action(f"Consultando catálogo P5 para {total_paths} item(ns)")
        if progress_callback:
            progress_callback(15, 100, f"Consultando catálogo P5 para {total_paths} item(ns)...")

        tcl_commands = [cmd_proc]
        for p in p5_paths:
            raw_jid = (path_to_job.get(p, "") if path_to_job else "")
            clean_jid = re.sub(r'[^0-9]', '', str(raw_jid))
            escaped_p = p.replace("{", "\\{").replace("}", "\\}")
            tcl_commands.append(f'check_entry {{{escaped_p}}} {{{clean_jid}}}')

        success, stdout = self.writer.run_commands(tcl_commands)
        if not success:
            logger.warning("Falha ao executar consulta de índices no P5.", f"output={stdout}")
            for p in p5_paths:
                results[p]["error"] = stdout
            return results

        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("%"):
                line = line[1:].strip()
            if line.startswith("RESULT|"):
                parts = line.split("|")
                if len(parts) >= 3:
                    res_path = parts[1].strip()
                    res_status = parts[2].strip().lower()
                    res_vol = parts[3].strip() if len(parts) > 3 else ""
                    res_btime = parts[4].strip() if len(parts) > 4 else ""
                    res_size = parts[5].strip() if len(parts) > 5 else ""
                    
                    folder_name = os.path.basename(res_path.replace("/", "\\"))
                    
                    if res_status == "error":
                        err_msg = parts[3].strip() if len(parts) > 3 else "Erro no P5"
                        logger.error(
                            f"P5 Consulta: '{folder_name}' -> ERRO: {err_msg}",
                            f"path='{res_path}'"
                        )
                        results[res_path] = {
                            "indexed": False,
                            "status": "error",
                            "volumes": [],
                            "btime": "",
                            "size": "",
                            "error": err_msg
                        }
                    else:
                        is_indexed = (res_status == "indexed")
                        vols = res_vol.split() if (is_indexed and res_vol) else []
                        
                        if is_indexed:
                            logger.info(
                                f"P5 Consulta: '{folder_name}' -> INDEXED, Bytes={res_size}, Fitas='{res_vol}'",
                                f"path='{res_path}'"
                            )
                        else:
                            logger.info(
                                f"P5 Consulta: '{folder_name}' -> NÃO ENCONTRADO NO CATÁLOGO (status={res_status})",
                                f"path='{res_path}'"
                            )
                            
                        results[res_path] = {
                            "indexed": is_indexed,
                            "status": res_status,
                            "volumes": vols,
                            "btime": res_btime,
                            "size": res_size,
                            "error": ""
                        }
            else:
                logger.debug(f"P5 saída nsdchat: {line}")

        logger.success(f"Consulta de índices no P5 concluída com sucesso para {len(p5_paths)} caminhos.", f"indexed_count={sum(1 for r in results.values() if r.get('indexed'))}")
        return results

    def get_quick_folder_stats(self, local_path_str: str, max_depth: int = 4) -> Tuple[int, int, float]:
        """
        Retorna (quantidade_arquivos, tamanho_em_bytes, tamanho_em_gb) de forma rápida.
        Se a pasta não existir localmente, retorna (0, 0, 0.0).
        Utiliza os.scandir com pilha iterativa e profundidade limitada para velocidade máxima em redes SMB.
        """
        if not os.path.isdir(local_path_str):
            return 0, 0, 0.0

        total_bytes = 0
        file_count = 0
        ignored_names = {".git", ".ds_store", ".trash", "render files", "cache", "peak files", ".tmp"}
        try:
            dirs = [(local_path_str, 0)]
            while dirs:
                curr, depth = dirs.pop()
                try:
                    with os.scandir(curr) as it:
                        for entry in it:
                            try:
                                name_lower = entry.name.lower()
                                if name_lower in ignored_names or name_lower.startswith("."):
                                    continue
                                if entry.is_dir(follow_symlinks=False):
                                    if depth < max_depth:
                                        dirs.append((entry.path, depth + 1))
                                elif entry.is_file(follow_symlinks=False):
                                    total_bytes += entry.stat(follow_symlinks=False).st_size
                                    file_count += 1
                            except (OSError, PermissionError):
                                pass
                except (OSError, PermissionError):
                    pass
        except Exception as e:
            logger.debug(f"Erro ao calcular estatísticas rápidas de '{local_path_str}'", f"exception={str(e)}")

        size_gb = round(total_bytes / (1024**3), 2)
        return file_count, total_bytes, size_gb

    def scan_and_compare(
        self,
        text_input: str,
        df_sheet: Optional[pd.DataFrame] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        expand_subdirs: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Executa a varredura completa:
        1. Parseia os caminhos informados no textpad (com opção de expandir subpastas de nível 1).
        2. Converte para o caminho de volume do P5.
        3. Consulta se já está indexado/logado no P5.
        4. Cruza com as linhas da planilha Google Sheets.
        5. Retorna uma lista de dicionários pronta para exibição e seleção na interface.
        """
        local_paths = self.parse_input_paths(text_input, expand_subdirs=expand_subdirs)
        if not local_paths:
            logger.warning("Nenhum caminho válido foi identificado no texto inserido.", "")
            return []

        # Mapa de caminhos e metadados da planilha atual (normalizado com NFC e suporte a caminhos e nomes de pastas)
        sheet_map: Dict[str, Dict[str, Any]] = {}
        sheet_folder_map: Dict[str, Dict[str, Any]] = {}
        if df_sheet is not None and not df_sheet.empty and len(df_sheet.columns) >= 2:
            cols = list(df_sheet.columns)
            col_path = cols[0]
            col_status = cols[1]
            col_job = cols[2] if len(cols) > 2 else None
            col_date = cols[3] if len(cols) > 3 else None
            col_size = cols[4] if len(cols) > 4 else None
            
            for _, row in df_sheet.iterrows():
                raw_path = str(row[col_path]).strip()
                clean_path = raw_path.strip('\'"').strip()
                val_status = str(row[col_status]).strip()
                
                val_job = str(row[col_job]).strip() if col_job and pd.notna(row[col_job]) else ""
                val_date = str(row[col_date]).strip() if col_date and pd.notna(row[col_date]) else ""
                val_size = str(row[col_size]).strip() if col_size and pd.notna(row[col_size]) else ""
                
                if val_job.lower() in ("nan", "none"): val_job = ""
                if val_date.lower() in ("nan", "none"): val_date = ""
                if val_size.lower() in ("nan", "none"): val_size = ""
                
                sheet_entry = {
                    "status": val_status,
                    "job_id": val_job,
                    "date": val_date,
                    "size": val_size
                }
                
                if clean_path and val_status and val_status.lower() not in ("nan", "none", ""):
                    # Normalização Unicode NFC para compatibilidade perfeita com acentos do Windows e Mac/Linux
                    norm_path = unicodedata.normalize('NFC', clean_path.replace("/", "\\").rstrip("\\").lower())
                    sheet_map[norm_path] = sheet_entry
                    
                    # Também indexa pelo nome puro da pasta do projeto (ex: '260922_cliente_a_campanha')
                    folder_name = unicodedata.normalize('NFC', Path(clean_path.replace("/", "\\")).name.rstrip("\\").lower())
                    if folder_name and folder_name not in sheet_folder_map:
                        sheet_folder_map[folder_name] = sheet_entry

        # Converte caminhos para o P5 e mapeia Job ID prévio da planilha
        path_pairs = []
        p5_paths_to_query = []
        path_to_job: Dict[str, str] = {}
        for lp in local_paths:
            p5_p = self.convert_path(lp)
            path_pairs.append((lp, p5_p))
            p5_paths_to_query.append(p5_p)
            
            norm_lp = unicodedata.normalize('NFC', lp.replace("/", "\\").rstrip("\\").lower())
            folder_clean = unicodedata.normalize('NFC', Path(lp.replace("/", "\\")).name.rstrip("\\").lower())
            s_info = sheet_map.get(norm_lp) or sheet_folder_map.get(folder_clean)
            if s_info and s_info.get("job_id"):
                path_to_job[p5_p] = str(s_info["job_id"]).strip()

        if progress_callback:
            progress_callback(10, 100, "Consultando catálogo do Archiware P5...")

        # Consulta P5 passando mapeamento de Job IDs e callback para acompanhar lotes
        p5_results = self.query_p5_indexing(p5_paths_to_query, path_to_job=path_to_job, progress_callback=progress_callback)

        total_items = len(path_pairs)

        # Coleta concorrente de estatísticas locais via ThreadPoolExecutor para aceleração em rede SMB
        if progress_callback:
            progress_callback(40, 100, f"Calculando tamanhos em disco para {total_items} pastas...")

        def _fetch_stats(lp_path):
            return lp_path, self.get_quick_folder_stats(lp_path)

        stats_map = {}
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
                stats_map = dict(executor.map(_fetch_stats, [lp for lp, _ in path_pairs]))
        except Exception:
            for lp, _ in path_pairs:
                stats_map[lp] = self.get_quick_folder_stats(lp)

        comparison_records: List[Dict[str, Any]] = []

        for idx, (lp, p5_p) in enumerate(path_pairs, 1):
            if progress_callback:
                pct = int(50 + (idx / total_items) * 48)
                progress_callback(pct, 100, f"Cruzando [{idx}/{total_items}]: {os.path.basename(lp)}")

            p5_info = p5_results.get(p5_p, {"indexed": False, "status": "unknown", "volumes": [], "btime": "", "size": "", "error": ""})
            is_indexed_p5 = p5_info.get("indexed", False)
            volumes_p5 = p5_info.get("volumes", [])
            vols_str = ", ".join(volumes_p5) if volumes_p5 else ""
            p5_err = p5_info.get("error", "")

            # Cruzamento com a planilha (por caminho absoluto E por nome puro de pasta do projeto)
            norm_lp = unicodedata.normalize('NFC', lp.replace("/", "\\").rstrip("\\").lower())
            folder_clean = unicodedata.normalize('NFC', Path(lp.replace("/", "\\")).name.rstrip("\\").lower())
            
            sheet_info = sheet_map.get(norm_lp)
            if not sheet_info:
                sheet_info = sheet_folder_map.get(folder_clean)
                
            in_sheet = bool(sheet_info)
            sheet_status = sheet_info["status"] if sheet_info else ""
            sheet_job = sheet_info["job_id"] if sheet_info else ""
            sheet_date = sheet_info["date"] if sheet_info else ""
            sheet_size = sheet_info["size"] if sheet_info else ""
            
            sheet_status_clean = sheet_status.strip().lower()
            is_concluded_sheet = sheet_status_clean in ("concluido", "concluído")
            is_logged_sheet = sheet_status_clean == "logado"

            # Parse de data de arquivamento (P5 btime com fallback para planilha)
            p5_btime = p5_info.get("btime", "")
            p5_date_str = ""
            if p5_btime:
                try:
                    ts = int(p5_btime.split()[0])
                    if ts > 0:
                        p5_date_str = datetime.fromtimestamp(ts).strftime("%d/%m/%Y")
                except Exception:
                    pass

            # Parse de tamanho real do archive em bytes retornado pelo P5 (catálogo ou Job totalkbytes)
            p5_size_raw = p5_info.get("size", "")
            p5_size_bytes = 0
            if p5_size_raw:
                try:
                    p5_size_bytes = int(p5_size_raw.split()[0])
                except Exception:
                    p5_size_bytes = 0

            # Determina status no P5 limpo e objetivo
            if is_indexed_p5:
                p5_status_str = f"Logado ({vols_str})" if vols_str else "Logado"
                is_final_logged = True
            elif is_concluded_sheet or is_logged_sheet:
                # Se está como Concluído ou Logado na planilha, o material foi com certeza arquivado
                if vols_str:
                    clean_vols = re.sub(r'^[()]+|[()]+$', '', vols_str.strip())
                    p5_status_str = f"Logado ({clean_vols})"
                elif sheet_job:
                    # Remove parênteses redundantes como '(Manual) 11267' -> 'Logado (Manual 11267)'
                    clean_job = re.sub(r'^\s*\(\s*manual\s*\)\s*', 'Manual ', sheet_job.strip(), flags=re.IGNORECASE)
                    clean_job = re.sub(r'^[()]+|[()]+$', '', clean_job.strip())
                    p5_status_str = f"Logado ({clean_job})"
                else:
                    p5_status_str = "Logado"
                is_final_logged = True
            elif p5_err:
                p5_status_str = f"Erro P5: {p5_err[:25]}"
                is_final_logged = False
            else:
                p5_status_str = "Não Logado"
                is_final_logged = False

            # Determina valores finais de Data, Tamanho Archive e Fita/Job
            if is_final_logged:
                final_archive_date = p5_date_str or sheet_date or "--"
                # Tamanho real do Archive vem ESTRITAMENTE do P5 (catálogo ou Job totalkbytes).
                # Se o P5 estiver offline ou não retornar o tamanho exato, NÃO usamos o valor aproximado
                # da planilha em GB como se fosse bytes exatos, evitando falsas discrepâncias.
                if p5_size_bytes > 0:
                    final_archive_bytes = p5_size_bytes
                else:
                    final_archive_bytes = 0
                final_tape_job = vols_str or sheet_job or "--"
            else:
                final_archive_date = sheet_date if sheet_date else "--"
                final_archive_bytes = 0
                final_tape_job = sheet_job if sheet_job else "--"

            # Estatísticas locais obtidas em paralelo (tamanho da pasta em disco em bytes)
            file_count, local_bytes, local_gb = stats_map.get(lp, (0, 0, 0.0))
            size_bytes = local_bytes

            # Formatação do tamanho do Archive (em Bytes reais do P5 ou indicação clara de offline/indisponível)
            if final_archive_bytes > 0:
                final_archive_size_str = f"{final_archive_bytes:,}".replace(",", ".") + " B"
            elif is_final_logged:
                if sheet_size:
                    final_archive_size_str = f"{sheet_size} (Planilha)"
                elif p5_err or "timeout" in str(p5_err).lower() or "erro" in p5_status_str.lower():
                    final_archive_size_str = "-- (P5 Offline)"
                else:
                    final_archive_size_str = "-- (Tam. P5 N/D)"
            else:
                final_archive_size_str = "--"

            local_size_str = f"{size_bytes:,}".replace(",", ".") + " B" if size_bytes > 0 else "--"

            # Sugestão de seleção automática: seleciona apenas se NÃO estiver arquivado/logado
            should_select = not is_final_logged

            record = {
                "selected": should_select,
                "local_path": lp,
                "p5_path": p5_p,
                "folder_name": os.path.basename(lp.rstrip("\\/")),
                "is_p5_indexed": is_final_logged,  # Usado pelo Treeview e seleções automáticas
                "p5_real_indexed": is_indexed_p5,   # Flag específico do catálogo P5
                "p5_status_str": p5_status_str,
                "p5_volumes": vols_str,
                "in_sheet": in_sheet,
                "sheet_status": sheet_status if in_sheet else "Não Cadastrado",
                "archive_date": final_archive_date,
                "archive_size": final_archive_size_str,
                "archive_size_bytes": final_archive_bytes,
                "lto_tape": final_tape_job,
                "file_count": file_count,
                "size": local_size_str,
                "size_bytes": size_bytes,
                "size_gb": local_gb,
            }
            comparison_records.append(record)

        if progress_callback:
            progress_callback(100, 100, "Varredura e comparação finalizadas!")

        logger.success(
            f"Varredura e comparação concluídas para {total_items} pastas.",
            f"p5_indexed={sum(1 for r in comparison_records if r['is_p5_indexed'])}, in_sheet={sum(1 for r in comparison_records if r['in_sheet'])}"
        )
        return comparison_records
