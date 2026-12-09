import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
import os
from pathlib import Path
from typing import Optional

from logger import logger

class SpreadsheetReader:
    """
    Classe responsável por ler e atualizar a planilha de controle no Google Sheets.
    Suporta autenticação por conta de serviço ou OAuth e fallback para URL pública.
    Registra detalhadamente cada etapa no logger central (ingest.log).
    """
    
    def __init__(self, spreadsheet_id: str, page_name: str, credentials_path: Optional[str] = None):
        self.spreadsheet_id = spreadsheet_id
        self.page_name = page_name
        self.credentials_path = credentials_path
        self.client = None
        self.sheet = None

    def authenticate(self) -> bool:
        """
        Autentica com a API do Google Sheets usando conta de serviço ou OAuth.
        """
        scopes = [
            'https://www.googleapis.com/auth/spreadsheets',
            'https://www.googleapis.com/auth/drive'
        ]
        
        creds_file = self.credentials_path or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        
        logger.info("Iniciando autenticação no Google Sheets...", f"spreadsheet_id={self.spreadsheet_id}, page={self.page_name}, creds_file={creds_file}")

        try:
            if creds_file and os.path.exists(creds_file):
                try:
                    logger.info("Carregando credenciais de Conta de Serviço (JSON)...", f"path={creds_file}")
                    creds = Credentials.from_service_account_file(creds_file, scopes=scopes)
                    self.client = gspread.authorize(creds)
                    logger.success("Autenticação via Conta de Serviço (JSON) concluída.", f"client_email={getattr(creds, 'service_account_email', 'N/A')}")
                except Exception as service_account_err:
                    logger.warning("Falha na Conta de Serviço, tentando fluxo OAuth local...", f"error={service_account_err}")
                    self.client = gspread.oauth(scopes=scopes, credentials_filename=creds_file)
                    logger.success("Autenticação OAuth efetuada com sucesso usando credencial informada.", f"path={creds_file}")
            else:
                if creds_file:
                    logger.warning(f"Arquivo JSON de credenciais '{creds_file}' não existe fisicamente. Acionando navegador...", f"specified_path={creds_file}")
                else:
                    logger.info("Nenhum arquivo JSON configurado. Iniciando fluxo OAuth padrão via navegador...", "")
                self.client = gspread.oauth(scopes=scopes)
                logger.success("Autenticação OAuth via navegador efetuada.", "")

            self.sheet = self.client.open_by_key(self.spreadsheet_id).worksheet(self.page_name)
            logger.success(f"Conexão estabelecida com a aba '{self.page_name}' da planilha.", f"spreadsheet_id={self.spreadsheet_id}")
            return True
        except Exception as e:
            logger.error(f"Falha de autenticação ou abertura da planilha Google Sheets.", f"exception={str(e)}")
            return False

    def read_data(self) -> Optional[pd.DataFrame]:
        """
        Lê os dados da planilha e retorna um DataFrame do pandas.
        """
        if not self.sheet:
            self.authenticate()
            
        if self.sheet:
            try:
                logger.info(f"Lendo linhas da planilha '{self.page_name}'...", f"spreadsheet_id={self.spreadsheet_id}")
                rows = self.sheet.get_all_values()
                if rows:
                    headers = rows[0]
                    data = rows[1:]
                    df = pd.DataFrame(data, columns=headers)
                    logger.success(f"Planilha lida com sucesso. Total de linhas: {len(df)}.", f"columns={list(df.columns)}")
                    return df
                else:
                    logger.warning("A planilha consultada está vazia.", f"page={self.page_name}")
            except Exception as e:
                logger.error("Falha ao ler dados da planilha autenticada.", f"exception={str(e)}")
                
        # Fallback público
        logger.info("Tentando leitura da planilha como documento público (modo somente leitura)...", f"spreadsheet_id={self.spreadsheet_id}")
        url = f"https://docs.google.com/spreadsheets/d/{self.spreadsheet_id}/gviz/tq?tqx=out:csv&sheet={self.page_name.replace(' ', '%20')}"
        try:
            df = pd.read_csv(url)
            logger.success(f"Planilha pública lida com sucesso via CSV fallback. Linhas: {len(df)}.", f"url={url}")
            return df
        except Exception as e:
            logger.error("Falha na leitura da planilha pública CSV.", f"exception={str(e)}, url={url}")
            return None

    def update_status(self, folder_path: str, status: str, row_number: Optional[int] = None) -> bool:
        """
        Atualiza a coluna de Status (Coluna B) para a linha especificada.
        """
        if not self.sheet:
            if not self.authenticate():
                logger.warning(f"Sem credenciais para atualizar status para '{status}' na planilha.", f"folder='{folder_path}', row={row_number}")
                return False
                
        try:
            if not hasattr(self, "_status_col_idx"):
                try:
                    headers = self.sheet.row_values(1)
                    if "Status" in headers:
                        self._status_col_idx = headers.index("Status") + 1
                    else:
                        self._status_col_idx = 2
                except Exception:
                    self._status_col_idx = 2

            if row_number is not None:
                self.sheet.update_cell(row_number, self._status_col_idx, status)
                logger.success(f"Status atualizado na planilha para '{status}' (Linha {row_number}).", f"col_idx={self._status_col_idx}, path='{folder_path}'")
                return True

            rows = self.sheet.get_all_values()
            for idx, row in enumerate(rows):
                if idx == 0:
                    continue
                if row[0].strip() == folder_path.strip():
                    target_row = idx + 1
                    self.sheet.update_cell(target_row, self._status_col_idx, status)
                    logger.success(f"Status atualizado para '{status}' na linha {target_row}.", f"folder='{folder_path}'")
                    return True

            logger.warning(f"Caminho '{folder_path}' não foi localizado na planilha.", f"searched_rows={len(rows)}")
            return False
        except Exception as e:
            logger.error(f"Falha ao atualizar status na planilha.", f"folder='{folder_path}', target_status='{status}', exception={str(e)}")
            return False

    def get_status_of_row(self, row_number: int) -> Optional[str]:
        """
        Consulta o status atual de uma linha diretamente na planilha (Coluna B).
        Permite validar em tempo real se o usuário alterou o status (ex: para 'Logado',
        'Pausa' ou 'Concluído') durante a execução do lote de gravação.
        """
        if not self.sheet:
            if not self.authenticate():
                return None
        try:
            if not hasattr(self, "_status_col_idx"):
                try:
                    headers = self.sheet.row_values(1)
                    if "Status" in headers:
                        self._status_col_idx = headers.index("Status") + 1
                    else:
                        self._status_col_idx = 2
                except Exception:
                    self._status_col_idx = 2

            val = self.sheet.cell(row_number, self._status_col_idx).value
            return str(val).strip() if val is not None else ""
        except Exception as e:
            logger.warning(f"Não foi possível consultar o status em tempo real da linha {row_number}: {e}", f"row={row_number}")
            return None

    def update_job_id(self, job_id: str, row_number: int) -> bool:
        """
        Atualiza a coluna de Job ID para a linha especificada.
        """
        if not self.sheet:
            if not self.authenticate():
                logger.warning(f"Sem credenciais para atualizar Job ID para '{job_id}' na planilha.", f"row={row_number}")
                return False
        try:
            if not hasattr(self, "_job_id_col_idx"):
                try:
                    headers = self.sheet.row_values(1)
                    if "Job ID" in headers:
                        self._job_id_col_idx = headers.index("Job ID") + 1
                    else:
                        self._job_id_col_idx = 3
                except Exception:
                    self._job_id_col_idx = 3

            self.sheet.update_cell(row_number, self._job_id_col_idx, str(job_id))
            logger.success(f"Job ID '{job_id}' registrado na planilha (Linha {row_number}).", f"col_idx={self._job_id_col_idx}")
            return True
        except Exception as e:
            logger.error(f"Falha ao gravar Job ID '{job_id}' na planilha.", f"row={row_number}, exception={str(e)}")
            return False

    def validate_data(self, df: pd.DataFrame) -> bool:
        """
        Valida se o DataFrame possui as colunas necessárias para processamento.
        """
        if df is None or df.empty:
            logger.warning("Validação da planilha falhou: DataFrame é Nulo ou Vazio.", "")
            return False
        valid = len(df.columns) >= 2
        if valid:
            logger.info("Estrutura da planilha validada com sucesso.", f"total_cols={len(df.columns)}, col_names={list(df.columns)[:3]}")
        else:
            logger.error("Estrutura da planilha inválida: requer pelo menos 2 colunas (Caminho e Status).", f"found_cols={len(df.columns)}")
        return valid

    def find_next_available_row(self) -> int:
        """
        Localiza a primeira linha realmente disponível (vazia) na tabela da planilha.
        Ignora linhas que possuem formatação ou bordas mas estão com as células de dados vazias.
        A busca inicia a partir da linha 2 (após o cabeçalho).
        """
        if not self.sheet:
            self.authenticate()
        if not self.sheet:
            return 2

        try:
            all_rows = self.sheet.get_all_values()
            if not all_rows or len(all_rows) <= 1:
                return 2

            # Percorre a partir da linha 2 (índice 1 de all_rows)
            for idx, row in enumerate(all_rows[1:], start=2):
                col_a = row[0].strip() if len(row) > 0 else ""
                col_b = row[1].strip() if len(row) > 1 else ""
                # Se a coluna A (Caminho) e a coluna B (Status) estiverem vazias, esta é uma linha disponível
                if not col_a and not col_b:
                    logger.info(f"Primeira linha disponível identificada na planilha: Linha {idx}.", f"total_rows_read={len(all_rows)}")
                    return idx

            next_row = len(all_rows) + 1
            logger.info(f"Nenhuma linha vazia encontrada no intervalo existente. Próxima linha disponível: Linha {next_row}.", "")
            return next_row
        except Exception as e:
            logger.warning(f"Erro ao buscar próxima linha disponível: {e}. Usando fallback para o final da planilha.", "")
            try:
                col_a = self.sheet.col_values(1)
                return len(col_a) + 1
            except Exception:
                return 2

    def append_autologagem_rows(self, items: list) -> tuple[bool, int, str]:
        """
        Adiciona uma lista de pastas selecionadas à planilha do Google Sheets com o status 'AutoLogagem'.
        Grava a partir da primeira linha realmente disponível da tabela (evitando pular para o fim das bordas vazias).
        Formata colunas padrão:
        - Coluna A: Caminho no Servidor
        - Coluna B: Status ('AutoLogagem')
        - Coluna C: Job ID (vazio)
        - Coluna D: Data da Logagem (dd/mm/aaaa)
        - Coluna E: Tamanho do Material no Servidor (em Bytes)
        """
        if not items:
            return True, 0, "Nenhum item selecionado para inserção."

        if not self.sheet:
            if not self.authenticate():
                msg_err = "Falha de autenticação no Google Sheets ao tentar adicionar linhas."
                logger.error(msg_err, "")
                return False, 0, msg_err

        from datetime import datetime
        data_hoje = datetime.now().strftime("%d/%m/%Y")
        
        rows_to_insert = []
        for item in items:
            path = item.get("local_path", "")
            # Tamanho no formato byte
            size_bytes = item.get("size_bytes", "")
            if size_bytes == "" or size_bytes is None:
                size_bytes = item.get("size_gb", "")
            size_str = str(size_bytes) if size_bytes else ""
            
            # Linha alinhada às colunas da aba Ingest
            row = [
                path,               # Coluna A: Caminho no Servidor
                "AutoLogagem",      # Coluna B: Status
                "",                 # Coluna C: Job ID
                data_hoje,          # Coluna D: Data da Logagem
                size_str,           # Coluna E: Tamanho (em Bytes)
                "",                 # Coluna F: Responsável Logagem
                "",                 # Coluna G: Responsável Conferência
                ""                  # Coluna H: Responsável Arquivamento
            ]
            rows_to_insert.append(row)

        try:
            start_row = self.find_next_available_row()
            end_row = start_row + len(rows_to_insert) - 1
            
            # Garante que a planilha possui linhas suficientes no grid
            if end_row > self.sheet.row_count:
                rows_needed = end_row - self.sheet.row_count
                logger.info(f"Expandindo grid da planilha em {rows_needed} linha(s)...", f"current_rows={self.sheet.row_count}, needed={end_row}")
                self.sheet.add_rows(rows_needed)

            logger.info(f"Gravando {len(rows_to_insert)} novas linhas na aba '{self.page_name}' a partir da Linha {start_row}...", f"items_count={len(rows_to_insert)}, range=A{start_row}:H{end_row}")
            self.sheet.update(values=rows_to_insert, range_name=f"A{start_row}", value_input_option='USER_ENTERED')
            
            msg_succ = f"{len(rows_to_insert)} linha(s) adicionada(s) com sucesso à planilha (Linha {start_row}{f' a {end_row}' if len(rows_to_insert) > 1 else ''}) com status 'AutoLogagem'."
            logger.success(msg_succ, f"page='{self.page_name}', start_row={start_row}, end_row={end_row}, date='{data_hoje}'")
            return True, len(rows_to_insert), msg_succ
        except Exception as e:
            msg_fail = f"Falha ao inserir linhas na planilha: {str(e)}"
            logger.error(msg_fail, f"exception={str(e)}")
            return False, 0, msg_fail


