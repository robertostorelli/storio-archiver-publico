"""Autenticação no Google Sheets, nas 3 vias do legado: conta de serviço, OAuth com arquivo e navegador."""

from __future__ import annotations

from typing import Any

from storio_archiver.sheets.calls import api_call
from storio_archiver.sheets.masking import NO_EMAIL
from storio_archiver.sheets.state import SheetState

SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
)
ENV_CREDENTIALS = "GOOGLE_APPLICATION_CREDENTIALS"
ROUTE_SERVICE_ACCOUNT = "conta de serviço"
ROUTE_OAUTH_FILE = "OAuth com o arquivo informado"
ROUTE_OAUTH_BROWSER = "OAuth pelo navegador"


def authenticate(state: SheetState) -> bool:
    """Autentica pela primeira via que funcionar e abre a aba; devolve False em qualquer falha."""
    scopes = list(SCOPES)
    creds_file = state.credentials_path or state.deps.env.get(ENV_CREDENTIALS)
    state.mask.track_id(state.spreadsheet_id)
    state.log.info(
        "Iniciando autenticação no Google Sheets...",
        state.mask.text(
            f"spreadsheet_id={state.spreadsheet_id}, page={state.page_name}, creds_file={creds_file}"
        ),
        code="SHEETS-AUTH-START",
    )
    try:
        if creds_file and state.deps.exists(creds_file):
            from_credentials_file(state, creds_file, scopes)
        elif not interactive_oauth(state, creds_file, scopes):
            return False
        open_sheet(state)
        return True
    except Exception as exc:
        state.log.error(
            "Falha de autenticação ou abertura da planilha Google Sheets.",
            state.mask.text(f"exception={str(exc)}"),
            code="SHEETS-AUTH-FAIL",
        )
        return False


def from_credentials_file(state: SheetState, creds_file: str, scopes: list[str]) -> None:
    """Tenta a conta de serviço; se ela falhar, tenta o OAuth com o mesmo arquivo (1ª e 2ª vias)."""
    log, deps = state.log, state.deps
    try:
        log.info(
            "Carregando credenciais de Conta de Serviço (JSON)...",
            f"path={creds_file}",
            code="SHEETS-AUTH-SA",
        )
        loader = deps.credentials_cls.from_service_account_file
        creds = api_call(state, "Credentials.from_service_account_file", loader, creds_file, scopes=scopes)
        state.client = api_call(state, "gspread.authorize", deps.gspread.authorize, creds)
        email = masked_email(state, creds)
        log.success(
            "Autenticação via Conta de Serviço (JSON) concluída.",
            f"client_email={email}",
            code="SHEETS-AUTH-SA-OK",
        )
        log_route(state, ROUTE_SERVICE_ACCOUNT)
    except Exception as service_account_err:
        log.warning(
            "Falha na Conta de Serviço, tentando fluxo OAuth local...",
            state.mask.text(f"error={service_account_err}"),
            code="SHEETS-AUTH-SA-FAIL",
        )
        oauth = deps.gspread.oauth
        state.client = api_call(state, "gspread.oauth", oauth, scopes=scopes, credentials_filename=creds_file)
        log.success(
            "Autenticação OAuth efetuada com sucesso usando credencial informada.",
            f"path={creds_file}",
            code="SHEETS-AUTH-OAUTH-FILE-OK",
        )
        log_route(state, ROUTE_OAUTH_FILE)


def masked_email(state: SheetState, creds: Any) -> str:
    """Devolve o e-mail da conta de serviço já mascarado ("N/A" quando a credencial não informa)."""
    email = f"{getattr(creds, 'service_account_email', NO_EMAIL)}"
    state.mask.add_email(email)
    return state.mask.text(email)


def interactive_oauth(state: SheetState, creds_file: str | None, scopes: list[str]) -> bool:
    """Abre o OAuth pelo navegador (3ª via); devolve False sem tentar quando o modo não permite."""
    log = state.log
    if not state.deps.allow_interactive:
        log.warning(
            "Autenticação pelo navegador desativada neste modo: a planilha não foi autenticada.",
            f"motivo={'arquivo de credenciais não existe' if creds_file else 'nenhum arquivo de credenciais'}"
            f", creds_file={creds_file}",
            code="SHEETS-AUTH-INTERACTIVE-OFF",
        )
        return False
    if creds_file:
        log.warning(
            f"Arquivo JSON de credenciais '{creds_file}' não existe fisicamente. Acionando navegador...",
            f"specified_path={creds_file}",
            code="SHEETS-AUTH-FILE-MISSING",
        )
    else:
        log.info(
            "Nenhum arquivo JSON configurado. Iniciando fluxo OAuth padrão via navegador...",
            "",
            code="SHEETS-AUTH-NO-FILE",
        )
    state.client = api_call(state, "gspread.oauth", state.deps.gspread.oauth, scopes=scopes)
    log.success("Autenticação OAuth via navegador efetuada.", "", code="SHEETS-AUTH-OAUTH-BROWSER-OK")
    log_route(state, ROUTE_OAUTH_BROWSER)
    return True


def open_sheet(state: SheetState) -> None:
    """Abre a planilha pelo ID e a aba pelo nome; a aba só é guardada quando as duas chamadas dão certo."""
    book = api_call(state, "open_by_key", state.client.open_by_key, state.spreadsheet_id)
    state.sheet = api_call(state, "worksheet", book.worksheet, state.page_name)
    state.log.success(
        f"Conexão estabelecida com a aba '{state.page_name}' da planilha.",
        state.mask.text(f"spreadsheet_id={state.spreadsheet_id}"),
        code="SHEETS-AUTH-OK",
    )


def log_route(state: SheetState, route: str) -> None:
    """Registra qual via de autenticação funcionou (DEBUG, SHEETS-AUTH-ROUTE)."""
    state.log.debug(
        f"Via de autenticação usada: {route}.", f"route={route}", code="SHEETS-AUTH-ROUTE", route=route
    )
