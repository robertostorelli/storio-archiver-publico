# Arquitetura do Storio-Archiver

Este documento é o **contrato entre os módulos**. Quem mexe em um módulo segue as assinaturas daqui;
quem precisa mudar uma assinatura muda este arquivo no mesmo commit. O plano completo está em
[`plano-3.0.0.md`](plano-3.0.0.md).

## Visão geral

```
Janela pywebview ─┐
Navegador         ─┼─► web/ (FastAPI + Jinja2)  ─►  services/  ─►  archive/  p5/  sheets/  scanner/
CLI               ─┘                                    │
                                  core/ (caminhos, eventos, relógio, parada)   config/   logs/
```

- Pacote: `src/storio_archiver`. Python **3.12** (fixo; ver "Encoding" no plano).
- O app legado fica intacto em `legado/Bufalos` e **nunca é importado** pelo código novo (só pelos
  testes golden, a partir de uma cópia temporária).

## Camadas (contrato de import, cobrado em `tests/arquitetura`)

| Camada | Pode importar |
|---|---|
| `core` | só biblioteca padrão |
| `config` | `core` |
| `logs` | `core`, `config` |
| `p5`, `sheets` | `core`, `config`, `logs` |
| `scanner` | `core`, `config`, `logs`, `p5`, `sheets` |
| `archive` | `core`, `config`, `logs`, `p5`, `sheets` |
| `services` | tudo acima |
| `web` | `core`, `config`, `logs`, `services` (nunca `p5`, `sheets`, `scanner`, `archive` direto) |
| `app` | tudo |

## Regras de código (viram testes)

1. Toda função, método e classe tem docstring com **resumo de uma linha em português** na primeira linha.
2. Função com no máximo **45 linhas** e arquivo com no máximo **320 linhas** (exceções listadas e
   justificadas em `tests/arquitetura/test_limites.py`). Complexidade ≤ 10 (ruff C901).
3. **Sem função aninhada** (closures viram métodos ou funções de módulo; `lambda` curto é permitido).
4. **Importar um módulo não faz nada:** não lê nem grava arquivo, não abre conexão, não cria thread.
5. **Nenhum `print` nem `sys.stdout`/`sys.stderr` fora de `app/cli.py`.** O resto usa `logs`.
6. Dependências chegam por parâmetro (injeção). Nada de estado global de módulo, exceto constantes.
7. Tipos anotados em toda assinatura pública. `from __future__ import annotations` no topo.
8. Nomes de módulos, funções e variáveis em inglês técnico curto ou português, como já está neste
   documento; **textos para pessoas (docstrings, logs, mensagens) em português do Brasil**.

## core/

### `core/paths.py`

```python
@dataclass(frozen=True)
class AppPaths:
    data_dir: Path        # pasta gravável: config.ini, ingest.log, chave Google
    logs_dir: Path        # data_dir / "logs"
    resource_dir: Path    # recursos somente leitura do pacote (templates, static, locales)
    config_file: Path     # data_dir / "config.ini"
    ingest_log: Path      # data_dir / "ingest.log"
    lock_file: Path       # data_dir / ".storio-archiver.lock"
    portable: bool        # True quando data_dir é a pasta ao lado do executável

def is_frozen() -> bool
def resource_dir() -> Path                       # sys._MEIPASS/storio_archiver/web quando congelado; senão <pacote>/web
def executable_dir() -> Path                     # pasta do .exe; no Mac, a pasta que CONTÉM o .app
def user_data_dir(env: Mapping[str, str]) -> Path   # %APPDATA%\Storio-Archiver | ~/Library/Application Support/Storio-Archiver | ~/.local/share/storio-archiver
def dev_root() -> Path | None                    # raiz do repositório quando roda do código-fonte (tem pyproject.toml)
def resolve_data_dir(cli_value: str | None, env: Mapping[str, str]) -> tuple[Path, bool]
def build_paths(cli_value: str | None = None, env: Mapping[str, str] | None = None) -> AppPaths
def resolve_relative(base: Path, value: str) -> Path   # caminho relativo resolvido contra base; absoluto fica como está
def ensure_dirs(paths: AppPaths) -> None          # cria data_dir e logs_dir (único ponto que cria pastas)
```

Ordem de `resolve_data_dir`: (1) `cli_value` (`--data-dir`); (2) `env["STORIO_ARCHIVER_HOME"]`;
(3) congelado e existe `config.ini` em `executable_dir()` → portátil; (4) não congelado e `dev_root()`
existe → `dev_root()` (portátil); (5) `user_data_dir(env)`.

### `core/clock.py`

```python
class Clock(Protocol):
    def now(self) -> datetime            # hora local (equivale a datetime.now())
    def time(self) -> float              # equivale a time.time()
    def sleep(self, seconds: float, stop: StopToken | None = None) -> bool
        # dorme `seconds` no total; devolve False se `stop` foi pedido antes do fim

class SystemClock: ...                   # sleep em fatias de até 0,5 s contra um prazo fixo
class FakeClock:                         # para testes: avança o tempo sem dormir e registra as esperas
    sleeps: list[float]
    def advance(self, seconds: float) -> None
```

### `core/stop.py`

```python
class StopToken:
    def request(self, reason: str = "") -> None
    def clear(self) -> None
    @property
    def requested(self) -> bool
    @property
    def reason(self) -> str
    def wait(self, timeout: float) -> bool   # True se a parada foi pedida dentro do prazo
```

### `core/events.py`

```python
@dataclass(frozen=True)
class Event:
    seq: int            # crescente por barramento, começa em 1
    topic: str          # "state" | "log"
    type: str           # ex.: "START", "JOB_PROGRESS", "LOG_LINE", "TICK"
    data: dict[str, Any]
    ts: float           # clock.time()
    def to_dict(self) -> dict[str, Any]

class EventBus:
    def __init__(self, clock: Clock | None = None, capacity_state: int = 2000, capacity_log: int = 5000)
    boot_id: str                                   # identifica esta execução (hex aleatório)
    def publish(self, type: str, data: dict[str, Any] | None = None, topic: str = "state") -> Event
        # nunca bloqueia e nunca lança; exceção de assinante é engolida e contada em `dropped_errors`
    def subscribe(self, callback: Callable[[Event], None]) -> Callable[[], None]   # devolve o "cancelar"
    def cursor(self) -> str                        # "<boot_id>:<último seq>"
    def since(self, cursor: str | None, topics: Iterable[str] | None = None, limit: int = 500
              ) -> tuple[list[Event], str, bool]   # (eventos, novo cursor, reset)
        # reset=True quando o cursor é de outro boot_id ou já saiu do buffer: o cliente deve pedir /api/state
```

Buffers circulares separados por tópico (o log verboso não expulsa eventos de estado); `seq` é único
entre os dois tópicos.

### `core/formatting.py`

Formatações que o legado fazia na tela (ETA `HH:MM:SS`/`MM:SS`/"Finalizado", GB com 1 casa, bytes com
ponto de milhar). Entra no M1/M2; sem dependência de idioma (os textos da tela ficam em `web/i18n`).

## config/

O **mesmo `config.ini`** serve para o legado e para o app novo. Regras de leitura idênticas às de
`legado/Bufalos/src/config.py` (ver "Garantias" no plano):

- leitura **plana**: todas as seções viram um dicionário só; a seção não importa; a última ocorrência
  vence; chaves sem diferenciar maiúsculas (`ID`→`id`, `Page`→`page`, `processar_Logado`→`processar_logado`);
- `ConfigParser(interpolation=None)` **não** é usado para ler valores do legado: o legado usa a
  interpolação padrão, e um `%` solto derruba a leitura. O carregador novo reproduz o resultado do
  legado nos casos válidos e, no caso do `%`, lê o valor literal (diferença declarada, registrada em log);
- ausente ≠ vazio: chave ausente usa o padrão; chave presente e vazia vale `""`, exceto onde o legado usa
  `or` (ver tabela no docstring do carregador);
- `.env` (python-dotenv) e variáveis de ambiente como no legado.

```python
# config/model.py
@dataclass(frozen=True)
class Settings:
    # --- herdado do legado (mesmos padrões) ---
    debug: bool                      # [General] debug — padrão False
    p5_ip: str                       # "192.168.1.11"
    p5_user: str                     # "administrador"
    p5_password: str                 # ""
    p5_volume: str                   # "/Volumes/volume_ocf"
    nsdchat_path: str                # ""
    use_ssh: bool                    # False
    ssh_host: str                    # padrão = p5_ip
    ssh_port: int                    # 22
    ssh_user: str                    # padrão = p5_user
    ssh_password: str                # padrão = p5_password
    ssh_key_path: str                # ""
    ssh_use_sudo: bool               # False
    ssh_use_awsock: bool             # True
    ssh_nsdchat_path: str            # "/usr/local/aw/bin/nsdchat"
    spreadsheet_id: str              # "" (o legado embutia um ID real no código; o app novo não)
    spreadsheet_page: str            # "CLIENTE EXEMPLO"
    processar_logado: bool           # False
    scheduler_enabled: bool          # True
    scheduler_start: str             # "21:00"
    scheduler_end: str               # "06:00"
    google_creds_path: str | None    # credentials_path|credentials|json_path|json → env GOOGLE_APPLICATION_CREDENTIALS; relativo à pasta do config
    lto_write_speed_mb: float        # env LTO_WRITE_SPEED_MB, 120.0
    lto_file_overhead: float         # env LTO_FILE_OVERHEAD, 0.05
    env_nsdchat_path: str            # env NSDCHAT_PATH, ""
    # --- novo (nomes únicos; ausentes = padrão) ---
    p5_plan_id: str                  # "10002"
    p5_client: str                   # "localhost"
    web_port: int                    # 8765
    web_lan_access: bool             # False
    web_lan_allow_control: bool      # False
    web_password_hash: str           # ""
    web_https: bool                  # False
    web_language: str                # "pt-BR" | "en-US"
    web_ui_scale: int                # 100
    log_level_ingest: str            # "DEBUG"
    log_level_jsonl: str             # "DEBUG"
    log_level_transcript: str        # "DEBUG"
    log_max_mb: int                  # 10
    log_backups: int                 # 10
    path_map: dict[str, str]         # {"Y:": "/Volumes/volume_ocf"} a partir de chaves path_map_y = ...
    # --- situação ---
    config_exists: bool              # False quando não há config.ini
    def p5_config(self) -> dict[str, Any]     # as 14 chaves que o legado monta em main.py:163-178
    def masked(self) -> dict[str, Any]        # para log e tela: segredos trocados por "***"

# config/loader.py
def parse_ini_flat(path: Path) -> dict[str, str]
def parse_bool(value: str, extra_true: tuple[str, ...] = ()) -> bool      # "true"/"1"/"yes" (+ "on" no agendador)
def load_settings(paths: AppPaths, env: Mapping[str, str]) -> Settings
def load_dotenv_into(env: dict[str, str], paths: AppPaths) -> None         # .env da pasta de dados, sem sobrescrever

# config/writer.py
def set_ini_values(path: Path, section: str, values: Mapping[str, str]) -> None
    # editor de linhas: troca só a linha "chave = valor" (em qualquer seção onde a chave já exista; senão
    # acrescenta ao fim de `section`, criando-a se preciso). Preserva comentários, ordem, maiúsculas, BOM e
    # fim de linha. Grava em temporário + os.replace, com novas tentativas curtas para PermissionError.

# config/store.py
class ConfigStore:
    def __init__(self, paths: AppPaths, env: Mapping[str, str])
    def current(self) -> Settings                    # instantâneo imutável; barato; o fluxo chama a cada checagem
    def reload(self) -> Settings
    def set_processar_logado(self, enabled: bool) -> Settings
    def set_scheduler(self, enabled: bool, start: str | None = None, end: str | None = None) -> Settings
    def set_debug(self, enabled: bool) -> Settings
    def set_values(self, section: str, values: Mapping[str, str]) -> Settings   # chaves novas (web_*, log_*)
    def subscribe(self, callback: Callable[[Settings, Settings], None]) -> Callable[[], None]   # (antes, depois)

# config/redaction.py
class Redactor:
    def __init__(self, secrets: Iterable[str] = ())
    def add(self, secret: str) -> None               # ignora vazio e valores com menos de 4 caracteres
    def redact(self, text: str) -> str               # troca segredos por "***"; mascara awsock://u:senha@, chaves privadas
def redactor_for(settings: Settings) -> Redactor     # senhas, ID da planilha (mantém os 4 primeiros), hash da senha web
```

Chaves vivas (valem na hora para o fluxo em andamento): `scheduler_*`, `processar_logado`, `debug`. As
demais são lidas na abertura.

## logs/

```python
# logs/levels.py
TRACE = 5; SUCCESS = 25
def register_levels() -> None
def level_from_name(name: str) -> int               # aceita "trace", "SUCCESS", "warning"...

# logs/api.py  (o que os outros módulos usam)
class AppLogger:
    def trace / debug / info / success / warning / error / critical(
        self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None
    def exception(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None   # ERROR + traceback
def get_logger(area: str) -> AppLogger              # area: "p5", "ssh", "sheets", "scanner", "flow", "scheduler", "web", "config", "ui", "app"
```

`msg` é a mensagem simples (a do legado, quando houver); `dev` é o detalhe técnico (o `complex_msg` do
legado); `code` é o código estável do evento (`P5-SUBMIT-OK`); `fields` vão para o JSONL. Nunca há
formatação por `%`.

```python
# logs/context.py
def log_context(**fields: Any) -> ContextManager[None]     # contextvars: run_id, cycle, item, row, path, job_id, ssh_state, job_state
def current_context() -> dict[str, Any]

# logs/timing.py
def timed(logger: AppLogger, msg: str, *, code: str = "", level: str = "debug", **fields) -> ContextManager[None]
    # registra início, fim e duration_ms

# logs/formatters.py
class IngestFormatter(logging.Formatter)   # "dd-mm-aaaa - HH-MM-SS -> [NÍVEL] msg | [DEV: code=X | detalhe]"
class JsonlFormatter(logging.Formatter)    # uma linha JSON por registro
INGEST_LINE_RE: re.Pattern[str]            # regex oficial da linha do ingest.log

# logs/handlers.py
class TolerantRotatingFileHandler(RotatingFileHandler)   # falha de rotação não perde linha nem derruba
class EventBusHandler(logging.Handler)                   # publica topic="log", type="LOG_LINE", data={"line","level","code","area"}
class RedactingFilter(logging.Filter)                    # aplica Redactor em msg e dev

# logs/setup.py
@dataclass
class LoggingRuntime:
    def set_level(self, destination: str, level: str) -> None    # "ingest" | "jsonl" | "transcript" | "console" | "screen"
    def levels(self) -> dict[str, str]
    def shutdown(self) -> None                                    # para o gravador e faz flush
def setup_logging(paths: AppPaths, settings: Settings, bus: EventBus | None, redactor: Redactor,
                  console: bool = False) -> LoggingRuntime
```

Destinos: `ingest.log` (formato do legado), `logs/storio-archiver.jsonl`, `logs/p5-transcricao.log`
(logger `storio.archiver.p5.transcript`), tela (via `EventBusHandler`) e terminal (só com `console=True`).
Todos os emissores usam `QueueHandler`; um único `QueueListener` grava (o fluxo nunca espera disco).
A linha do `ingest.log` mantém o formato do legado; quando há `code`, ele entra no começo do bloco `[DEV: …]`.

## web/ e app/

```python
# app/bootstrap.py
@dataclass
class Runtime:
    version: str
    paths: AppPaths
    store: ConfigStore
    bus: EventBus
    clock: Clock
    stop: StopToken
    redactor: Redactor
    logging: LoggingRuntime
    local_token: str                 # token de uso da janela local, novo a cada abertura
    mode: str                        # "window" | "server" | "cli"
def build_runtime(mode: str, data_dir: str | None = None, env: Mapping[str, str] | None = None,
                  console: bool = False, argv: list[str] | None = None) -> Runtime
def shutdown_runtime(runtime: Runtime) -> None

# app/instance.py
class InstanceLock:
    def __init__(self, lock_file: Path)
    def acquire(self, info: dict[str, Any] | None = None) -> bool   # False se outra instância viva tem a trava
    def write_owner(self, info: dict[str, Any]) -> None             # grava a ficha (acrescenta o "pid")
    def read_owner(self) -> dict[str, Any] | None  # {"pid":..., "port":..., "url":..., "boot":...}
    def release(self) -> None

# web/server.py
def create_app(runtime: Runtime) -> FastAPI
def run_server(runtime: Runtime, host: str, port: int) -> ServerHandle   # uvicorn em thread; handle.stop()
def pick_port(preferred: int, host: str) -> int

# app/desktop.py
def open_window(url: str, title: str, on_closing: Callable[[], bool]) -> None   # importa pywebview só aqui
def webview_available() -> bool

# app/cli.py
def build_parser() -> argparse.ArgumentParser
def main(argv: list[str] | None = None) -> int
```

Rotas do M0: `GET /` (página Início), `GET /entrar` e `POST /entrar`, `POST /sair`, `POST /idioma`, `GET /health`
(só versão e `boot_id`, sem dados), `GET /api/state`, `GET /api/events?since=` (JSON) e
`GET /api/events/stream` (SSE sobre o mesmo cursor), `GET /static/...`.

Segurança (`web/security.py`): três papéis — `local` (loopback + `local_token`), `remote_view`,
`remote_control`. Toda rota exige papel, exceto `/health`, `/entrar` e `/static`. Sessão em memória,
cookie `HttpOnly` `SameSite=Strict`; CSRF por token em todo POST + conferência de `Origin`; checagem de
`Host`; limite de tentativas de senha; senha com `hashlib.scrypt`.

## Frontend

HTML renderizado no servidor (Jinja2), CSS em camadas, JS mínimo sem biblioteca. Sem estilo ou script
inline. Estrutura:

```
web/templates/   base.html  _icones.html  _menu.html  inicio.html  entrar.html  erro.html
web/static/css/  tokens.css  base.css  layout.css  bento.css  components/*.css  utilities.css  app.css (só @import e @layer)
web/static/js/   eventos.js (cursor + SSE)  app.js
web/static/fonts/  img/
web/locales/en/*.json   (português é a chave; inglês é a tradução, como no storio-backend)
```

Ordem das camadas: `@layer reset, tokens, base, layout, components, utilities;` — nenhuma regra fora de
camada. Tamanhos em `rem`; raiz em `%`. Guia de marca: [`identidade-visual.md`](identidade-visual.md).

## Notas de integração do M0

- `logs/`: `TolerantRotatingFileHandler` aceita `on_write_failure`; `RedactingFilter` também anexa o
  contexto; `LOG_LINE` leva `msg` e, com exceção, `traceback`. Thread nova começa **sem** contexto de
  log: quem cria a thread do fluxo abre o `log_context` dentro dela.
- `config/`: `ConfigStore.set_*` atualiza só as chaves gravadas; `reload()` relê tudo. O `bootstrap`
  assina o store para manter o mascarador em dia.
- `web/`: o uvicorn sobe com `log_config=None`; a sessão lê `web_password_hash` e
  `web_lan_allow_control` do store a cada requisição.
- `app/`: a trava de instância é pega **antes** de montar o log (duas instâncias nunca gravam o mesmo
  arquivo). A ficha da instância (`.storio-archiver.lock.json`, só do usuário) guarda o endereço local.
- O evento de relógio é `type="TICK"`, `topic="tick"`, publicado por `app/heartbeat.py`.

## M1 — backend (contratos)

Regra geral do M1: **cada módulo novo espelha um módulo do legado e mantém os mesmos nomes públicos e as
mesmas assinaturas**, para a paridade ser conferida função a função. O que muda é por dentro: funções
pequenas, dependências injetadas, relógio e parada injetáveis, log novo. Toda diferença de comportamento
é proibida, salvo as listadas em "Diferenças declaradas" de cada área (e cada uma tem teste).

### p5/ (espelha `legado/Bufalos/src/lto_writer.py`)

```python
# p5/states.py
class SSHState(Enum)        # mesmos nomes e valores do legado
class LTOJobState(Enum)     # idem

# p5/tracker.py
class P5Tracker:            # INSTÂNCIA (não mais estado de classe), com trava; mesmo snapshot do legado
    def set_action(self, action: str) -> None
    def record_execution(self, commands: list[str], success: bool, output: str, action: str | None = None) -> None
    def update_job(self, job_id: str, status: str, pct: float, throughput_mb: float = 0.0, volume: str = "") -> None
    def clear_job(self) -> None
    def get_snapshot(self) -> dict[str, Any]

# p5/transport/base.py
class Transport(Protocol):
    def run(self, commands: list[str]) -> tuple[bool, str]     # um lote = um processo nsdchat
    def close(self) -> None
# p5/transport/local.py   LocalTransport(config, runner=subprocess.run)        ← _run_commands_local
# p5/transport/ssh.py     SshTransport(config, ssh_module=paramiko, on_state=...)  ← _get_ssh_client + _run_commands_ssh
# p5/transport/detect.py  detect_nsdchat(config, env, exists=os.path.exists, os_name=os.name) -> str   ← _detect_nsdchat

# p5/tcl/scripts.py   funções puras que devolvem list[str] com as strings LITERAIS do legado:
#   connection_commands(), tape_space_commands(plan_id), archive_commands(plan_id, client_name, p5_path),
#   monitor_commands(job_id), completion_commands(job_id), catalog_commands(p5_paths, path_to_job)
# p5/tcl/parsers.py   funções puras: clean_tcl_output, parse_server_address, parse_pool_list, parse_job_id,
#   parse_monitor_output, parse_completion, parse_catalog_results

# p5/ops/*.py  uma operação por arquivo (connection, tape_space, submit, monitor, telemetry, completion)

# p5/pathmap.py
def convert_path(local_path: str, volume: str) -> str      # ← LTOWriter.convert_path

# p5/client.py   (equivale ao LTOWriter: UM por ciclo do fluxo e UM por varredura)
class P5Client:
    def __init__(self, p5_config: dict[str, Any], dry_run: bool = False, *, deps: P5Deps | None = None)
    ssh_state: SSHState
    job_state: LTOJobState
    def run_commands(self, commands: list[str]) -> tuple[bool, str]
    def convert_path(self, local_path: str) -> str
    def check_connection(self) -> bool
    def check_tape_space(self, plan_id: str, required_bytes: int) -> tuple[bool, str]
    def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> tuple[bool, str]
    def monitor_job(self, job_id: str, total_bytes: int, file_count: int, write_speed_mb: float,
                    overhead_per_file: float, progress_callback: Callable[[dict], None] | None = None,
                    ) -> tuple[bool, str]
    def close(self) -> None

@dataclass
class P5Deps:                 # tudo injetável; os padrões são os reais
    clock: Clock
    tracker: P5Tracker
    env: Mapping[str, str]
    runner: Callable[..., Any]        # subprocess.run
    ssh_module: Any                   # paramiko
    exists: Callable[[str], bool]
    os_name: str
    encoding: str | None              # encoding do nsdchat local (None = o do legado; ver plano, garantia 2)
```

Os sleeps do legado (`time.sleep(5)`, `0.5`) viram `deps.clock.sleep(...)` **sem** `StopToken` dentro do
monitor (o monitor não é interrompível na 3.0.0). `time.time()` vira `deps.clock.time()`.

### sheets/ (espelha `spreadsheet_reader.py`)

```python
# sheets/client.py
class SheetClient:            # mesmos métodos públicos do SpreadsheetReader
    def __init__(self, spreadsheet_id: str, page_name: str, credentials_path: str | None = None,
                 *, deps: SheetDeps | None = None)
    def authenticate(self) -> bool
    def read_data(self) -> pd.DataFrame | None
    def update_status(self, folder_path: str, status: str, row_number: int | None = None) -> bool
    def get_status_of_row(self, row_number: int) -> str | None
    def update_job_id(self, job_id: str, row_number: int) -> bool
    def validate_data(self, df: pd.DataFrame) -> bool
    def find_next_available_row(self) -> int
    def append_autologagem_rows(self, items: list) -> tuple[bool, int, str]
    read_only: bool           # novo: True quando os dados vieram do CSV público
@dataclass
class SheetDeps: gspread: Any; credentials_cls: Any; read_csv: Callable; env: Mapping[str, str]; clock: Clock
# sheets/statuses.py   constantes dos textos de status (iguais aos do legado, inclusive "erro" e "Erro")
```

### scanner/ (espelha `scanner.py` + as regras que estavam em `gui.py`)

```python
# scanner/service.py
class FolderScanner:          # mesmos métodos públicos do legado
    def __init__(self, writer: P5Client | None = None, dry_run: bool = False, *, deps: ScanDeps | None = None)
    @staticmethod is_drive_root(path_str) / is_project_folder(path_str)
    def resolve_single_path(self, path_str, expand_subdirs=True) -> list[str]
    def parse_input_paths(self, text_input, expand_subdirs=True) -> list[str]
    def convert_path(self, local_path) -> str
    def query_p5_indexing(self, p5_paths, path_to_job=None, progress_callback=None) -> dict[str, dict]
    def get_quick_folder_stats(self, local_path_str, max_depth=4) -> tuple[int, int, float]
    def scan_and_compare(self, text_input, df_sheet=None, progress_callback=None, expand_subdirs=True) -> list[dict]
# scanner/sorting.py   sort_records(records, column, descending) — mesmas chaves de gui.py:529-582
# scanner/export.py    build_csv_bytes(records) e build_tsv_text(records) — mesmo formato de gui.py:774-874
# scanner/summary.py   resumo e classe de cor da linha (gui.py:593-598, 1087-1100)
```

Caminhos vindos da planilha ou digitados são de Windows: nome e partes usam `core/winpath.py`
(`PureWindowsPath`/`ntpath`), para o resultado ser igual em qualquer sistema. Acesso a disco usa o
caminho local (com `path_map` no Mac).

### archive/ (espelha `main.run_backup_flow`)

```python
# archive/flow.py
def run_backup_flow(dry_run: bool, event_callback: Callable[[str, dict], None], sheet_write: bool = False,
                    ignore_schedule: bool = False, *, deps: FlowDeps) -> None
@dataclass
class FlowDeps:
    store: ConfigStore                      # lido AO VIVO nos mesmos pontos em que o legado lê config.*
    clock: Clock
    stop: StopToken
    reader_factory: Callable[[Settings], SheetClient]
    writer_factory: Callable[[dict[str, Any], bool], P5Client]
    local_info: Callable[..., tuple[bool, int, int, str]]      # ← get_local_folder_info
# archive/schedule.py     is_within_schedule(start_str, end_str, now) -> tuple[bool, str]
# archive/local_scan.py   get_local_folder_info(path_str, dry_run, scan_callback=None, *, clock, path_map) 
# archive/sheet_updater.py  SheetUpdater (dry run embutido, mesmos textos de log)
# archive/item.py         process_item(...)  e  archive/events.py (nomes e payloads dos eventos)
```

Eventos e payloads idênticos aos do legado. Único evento novo: `FINISHED` com `status="stopped"` quando a
parada é pedida. Pontos de parada: laço de espera do agendador, as quatro esperas de 300 s e o topo do
laço de itens (antes de `START_ITEM`). Nunca entre gravar `Processando` e o status final.

### core/ (acréscimos do M1)

```python
# core/winpath.py      win_name(path), win_parts(path), win_normkey(path)  — semântica de pathlib no Windows
# core/formatting.py   format_eta(seconds), format_gb(bytes), format_bytes_br(n)  — ver gui.py:957-964 e scanner.py
```

## Notas de integração do M1

- `app/bootstrap.py`: o `Runtime` guarda `env` (o ambiente dado ao bootstrap mais o `.env` da pasta de
  dados) e `tracker` (um `P5Tracker` só por execução, visto pelo fluxo e pela varredura). Os registros
  da leitura do `config.ini`, feitos antes de o log existir, são guardados (`EarlyRecords`) e reemitidos
  logo depois do cabeçalho da sessão; com leitura que falhou, o cabeçalho sai com `CONFIG-UNREADABLE`.
- `app/factories.py`: `AppFactories` (`reader_factory`, `writer_factory`, `local_info`, `flow_deps()`,
  `scanner(writer, dry_run)`), montadas por `build_factories(runtime)` com o rastreador e o ambiente do
  runtime. `services/` (M2) deve guardar **uma** `AppFactories` por execução.
- `app/cli_modes.py` e `app/cli_output.py`: modos `--cli` e `--scan`. O terminal é escrito por
  `cli_output.TerminalLogHandler` (síncrono, INFO ou acima), não pelo destino `console` do log.
- Quem chama `run_backup_flow` (hoje `cli_modes.run_flow_guarded`; no M2, `services/`): faz
  `stop.clear()` antes de iniciar, captura `Exception` e emite `FINISHED` com `critical_error` e log
  ERROR; uma `BaseException` do `close()` do cliente P5 pode chegar depois de um `FINISHED` já emitido.
- Quem chama `run_scan` abre o `log_context(run_id=...)`; a varredura não abre.
- A inclusão na planilha a partir da varredura (legado `gui.py:743-772`) ainda não tem orquestração
  fora da linha de comando: entra em `services/` no M2, com o evento `INSERT_COMPLETE`.
- `p5/`: o retorno dos métodos e `last_output`/`history` do rastreador são crus (paridade). Quem exibe
  (Monitor P5) mascara. `client.last_job_id_inferred` vale logo depois de `archive_folder`.
  `LocalTransport.text_encoding` usa `default_text_encoding(utf8_mode)`: o encoding implícito do Python.
- `sheets/`: `SheetDeps` tem `env`, `exists` e `allow_interactive`; `SheetMasker.track_id` acompanha o
  ID em uso. Módulos de apoio: `calls`, `deps`, `masking`, `state`.
- `core/winpath.py`: as chaves do `path_map` aceitam compartilhamento de rede com qualquer barra.
  `scanner.stats.collect_stats` leva o contexto de log às threads do pool.
- `archive/`: a parada vale antes da pausa do agendador; `JOB_SUBMITTED` leva `job_id_inferred`.
- `logs/`: o catálogo de códigos é a soma de `codes.py`, `codes_scanner.py`, `codes_archive.py` e
  `codes_cli.py`. Depois de acrescentar um código, rode
  `python -m tests.arquitetura.test_codigos_de_log --gravar` para atualizar `docs/plano-de-log.md`.

## M2 — serviços, ações e telas simples (contratos)

Regra geral do M2: **`services/` só orquestra** `archive/`, `scanner/`, `sheets/` e `p5/` pelas APIs
públicas do M1, sem mudar nenhuma delas; **`web/` só fala com `services/`** (e com `core`, `config`,
`logs`). Tudo o que a tela do legado fazia (`legado/Bufalos/src/gui.py`) ganha rota + serviço + teste.
As telas do M2 são funcionais e simples: HTML semântico com os componentes CSS que já existem,
formulário com POST → redirecionar → GET, e JavaScript só para o "ao vivo".

Convenções desta seção:

- "código" é um texto curto devolvido por um método de serviço (ex.: `"started"`, `"busy"`). Os serviços
  **não** devolvem objetos próprios nem conhecem HTTP: a web traduz o código em resposta. Porquê: nenhuma
  área precisa importar tipo de outra área.
- "retrato" é um `dict` pronto para JSON (só `str`, `int`, `float`, `bool`, `None`, listas e dicts). As
  chaves de cada retrato estão escritas aqui e **são contrato**: a web e o JavaScript leem só elas.
- Textos de estado herdados do legado ficam **em português, dentro do retrato**, com o texto exato de
  `gui.py` (a linha vem citada). A tradução deles para o inglês é do M3.
- `origin` é um texto livre para o log ("janela", "rede 192.168.0.7", "agendador"). Nunca decide nada.
- **Sem `config.ini` o app não opera** (plano, "Locais de arquivos": avisa e oferece importar, "em vez de
  operar com valores embutidos"). Enquanto `store.current().config_exists` for falso: `ArchiveService.start`
  e `auto_start`, `ScanService.start` e `insert_selected` e todo `set_*`/`save_*` do `SettingsService` que
  grava no `config.ini` devolvem o código **`"no_config"`** e não fazem nada (a web mostra «Configuração
  não encontrada» com o caminho para Configurações). Porquê: um `set_*` criaria um `config.ini` de uma
  chave só e a importação do Bufalos, que nunca sobrescreve, deixaria de ser possível; e o início
  automático gravaria em modo real com os padrões embutidos. Continuam valendo sem `config.ini`: ver as
  páginas, o idioma pelo menu (`POST /idioma`, que é cookie), níveis de log sem `guardar`, abrir a pasta
  de dados, importar do Bufalos, exportar para suporte e encerrar.
- **O estado é do servidor.** Fechar a aba, a janela do navegador ou perder a rede não para nem muda nada:
  fluxo, varredura, seleção e resultado continuam no processo e reaparecem em qualquer cliente.
- **"Verdadeiro" e "falso" de um valor de retrato**, para os atributos `data-*` do item 7.1 e para os
  `{% if %}` dos templates: são falsos `None`/`null`, `False`, `0`, `""`, lista vazia e dict vazio; o resto
  é verdadeiro. Um caminho que passa por `null` (ex.: `flow.result.title` sem resultado) vale `null`.

### 1. Escopo do M2 e o que fica para depois

**Entra no M2**

1. Camada `services/`: um fluxo, uma varredura e uma inclusão por vez, estado único no servidor.
2. Rotas de ação e de página; token de uso único por formulário; mensagens de retorno; resposta 409.
3. Eventos ao vivo (tópicos `state`, `log`, `tick`) com retrato completo a cada mudança.
4. Segurança de rede completa: senha criada na máquina local, papéis, sessão com expiração e aviso,
   HTTPS opcional com certificado local, teste que percorre todas as rotas com cada papel.
5. Páginas funcionais: **Gravação** (página inicial), **Varredura**, **Monitor P5** (só com `debug`),
   **Log** (histórico paginado, filtro por nível, busca, exportar para suporte), **Configurações**,
   **Ajuda** (versão, pasta de dados, o que cada página faz).
6. Parar, início automático único, encerrar com confirmação, computador acordado durante o fluxo.
7. Os três avisos de pendência na tela (PEND-01, PEND-02, PEND-03) e a confirmação extra do PEND-03.
8. Importar do Bufalos (`config.ini` + a chave que ele cita) e "Abrir pasta de dados".

**Fica para o M3** (não implementar agora, nem pela metade)

- Bento por página e por faixa, responsivo de 800×600 a 8K/ultrawide, tabela por prioridade de coluna,
  lista de cartões abaixo de 600 px, todos os estados **desenhados** (o M2 mostra cada estado com os
  componentes atuais: etiqueta, aviso, anel, passos).
- Tradução completa para o inglês: no M2 todo texto **da web** (templates e `N_()`) tem tradução; os
  textos de estado que vêm dos serviços (herdados do legado) ficam em português.
- Log: pausa, nível que volta ao padrão sozinho, descrição traduzida do código, coluna de log em ultrawide.
- Máscara do horário mais rica, atalhos de teclado, `aria-live` fino (a cada 10 %), axe, 7 abas, WebKit.
- Simulação com planilha (`dryrun_sheet`) e "ignorar agendador" **na tela** (PEND-48: o serviço aceita, a
  rota do M2 recusa).

**Fica para o M4**: manual (`docs/manual-de-uso.md`, `user-guide.md`) dentro da Ajuda, "Novidades" a partir
do `CHANGELOG.md`, capturas, ícones finais, homologação completa, paridade fechada.

### 2. `services/`

Arquivos e donos (a divisão completa está no item 8):

```
services/__init__.py          (A)  só docstring
services/runtime.py           (A)  Protocols: ServiceRuntime, FactoriesLike, AwakeLike
services/flow_texts.py        (A)  textos herdados de gui.py usados no estado do fluxo
services/state.py             (A)  FlowState + reduce_flow (função pura) + flow_to_dict
services/console.py           (A)  RunConsole (console da execução atual, 2.000 linhas)
services/sheet_watch.py       (A)  SheetWatch (planilha em somente leitura: último valor visto)
services/archive_service.py   (A)  ArchiveService
services/hub.py               (A)  Services (o que a web recebe) e o retrato único
services/scan_state.py        (B)  ScanState + funções puras
services/scan_service.py      (B)  ScanService (varredura, seleção, ordenação, exportação, inclusão)
services/settings_service.py  (C)  SettingsService
services/importer.py          (C)  importação do Bufalos
services/tls.py               (C)  certificado local do HTTPS
services/monitor_service.py   (C)  retrato mascarado do rastreador P5
services/log_service.py       (C)  histórico do ingest.log e .zip de suporte
```

Limite de 320 linhas por arquivo e 45 por função: `state.py` (dez eventos), `archive_service.py`,
`scan_service.py` e `settings_service.py` ficam perto do teto. Cada área **pode criar módulos de apoio só
dela**, com estes prefixos (ninguém mais usa o prefixo de outra área): A `services/flow_*.py`; B
`services/scan_*.py`; C `services/settings_*.py`, `services/monitor_*.py`, `services/log_*.py`,
`services/tls_*.py`, `services/importer_*.py`. Os nomes públicos desta seção continuam importáveis do
módulo em que estão escritos aqui (o módulo de apoio é detalhe interno).

#### 2.1 `services/runtime.py` — o que os serviços recebem (sem importar `app/`)

`services` não pode importar `app` (camadas). O `Runtime` e a `AppFactories` de `app/` chegam por
parâmetro e são vistos por **Protocol** (o mesmo jeito de `web/runtime.py`).

```python
class ServiceRuntime(Protocol):        # app.bootstrap.Runtime atende
    version: str
    paths: AppPaths
    store: ConfigStore
    bus: EventBus
    clock: Clock
    stop: StopToken                    # a parada do FLUXO (a mesma que vai no FlowDeps)
    redactor: Redactor
    logging: LoggingRuntime
    mode: str                          # "window" | "server" | "cli"
    env: Mapping[str, str]
    tracker: P5Tracker

class FactoriesLike(Protocol):         # app.factories.AppFactories atende; os testes usam dublê
    def reader_factory(self, settings: Settings) -> SheetClient: ...
    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> P5Client: ...
    def local_info(self, path_str: str, dry_run: bool,
                   scan_callback: Callable[[int, int], None] | None = None) -> tuple[bool, int, int, str]: ...
    def flow_deps(self) -> FlowDeps: ...
    def scanner(self, writer: P5Client | None, dry_run: bool) -> FolderScanner: ...
    def non_interactive(self) -> FactoriesLike: ...    # NOVO em AppFactories (ver 2.9)

class AwakeLike(Protocol):             # core.awake.AwakeGuard atende
    def acquire(self, reason: str) -> bool: ...
    def release(self) -> None: ...
```

Garantias:

1. **Uma única `AppFactories` por execução**, criada em `app/wiring.py` e entregue aos dois serviços que
   falam com o P5 e com a planilha (`ArchiveService`, `ScanService`). O rastreador (`runtime.tracker`) é
   um só: o Monitor P5 enxerga fluxo e varredura juntos, como no legado.
2. Os serviços nunca chamam `build_factories`; nunca criam `SheetClient` nem `P5Client` por conta própria:
   sempre `factories.reader_factory(store.current())` e
   `factories.writer_factory(store.current().p5_config(), dry_run)`. É o ponto de injeção dos testes e do
   e2e (planilha falsa, P5 em simulação, zero rede).
3. Nenhum serviço cria thread, abre arquivo ou assina o barramento no `__init__` além do que está escrito
   no seu contrato; importar o módulo não faz nada.
4. Nas assinaturas desta seção, `ServiceRuntime` e `FactoriesLike` nomeiam o **formato**. Só a área A
   importa `services/runtime.py`; as áreas B e C declaram, no próprio módulo, um Protocol com os campos e
   métodos que usam (mesmos nomes). Assim nenhum arquivo de uma área importa arquivo de outra.
5. **`flow_deps().stop` é o próprio `runtime.stop`** (em `AppFactories` já é; todo dublê de fábrica precisa
   respeitar: é por esse objeto que `request_stop` para o fluxo). `FlowDeps` é um dataclass comum (não
   congelado): o serviço troca `deps.reader_factory` por atribuição.
6. **Fluxo e varredura podem rodar ao mesmo tempo**, como no legado (PEND-17 preservada: duas threads,
   dois clientes P5, o mesmo rastreador). Não há trava entre `ArchiveService` e `ScanService`.
7. **Ninguém chama `store.reload()`** no M2, a não ser a importação do Bufalos (2.7, regra 10), que só
   roda sem `config.ini` e, portanto, sem fluxo nem varredura (PEND-51: nada de recarregar a configuração
   inteira com um fluxo em andamento). Editar o `config.ini` à mão com o app aberto não muda nada até a
   próxima abertura; as chaves vivas mudam pela tela (`ConfigStore.set_*`).

#### 2.2 `services/state.py` — estado do fluxo

```python
PHASE_IDLE = "idle"; PHASE_PREPARING = "preparing"; PHASE_RUNNING = "running"; PHASE_WAITING = "waiting"
STEPS: tuple[str, ...] = ("conexao", "planilha", "leitura_local", "fita", "envio", "gravando", "conclusao")
WAIT_OUTSIDE = "outside"; WAIT_PAUSED = "paused"; WAIT_IDLE = "idle"; WAIT_RETRY = "retry"
LEVEL_OK = "ok"; LEVEL_ALERT = "alerta"; LEVEL_ERROR = "erro"; LEVEL_INFO = "info"; LEVEL_STOPPED = "parado"

@dataclass(frozen=True)
class FlowState:
    active: bool = False               # a marca "há fluxo": do início aceito até a thread terminar
    phase: str = PHASE_IDLE
    mode: str = ""                     # "" | "live" | "dryrun" | "dryrun_sheet"
    mode_label: str = ""               # archive.flow.mode_label(dry_run, sheet_write)
    run_no: int = 0                    # sobe 1 a cada início aceito nesta abertura do app
    auto_started: bool = False
    started_at: str = ""               # ISO local, com segundos
    stop_requested: bool = False
    stop_text: str = ""
    item_active: bool = False          # entre START_ITEM e ITEM_COMPLETE
    total_items: int = 0
    item_index: int = 0
    item_path: str = ""
    item_title: str = TITLE_IDLE       # "Item Atual: Nenhum em execução"          (gui.py:276)
    status_text: str = STATUS_IDLE     # "Aguardando início do processo..."        (gui.py:279)
    step: str = ""
    step_failed: str = ""
    item_pct: float = 0.0              # a barra do item                            (gui.py:282)
    overall_done: int = 0
    overall_pct: int = 0
    overall_text: str = "0 / 0 (0%)"   #                                            (gui.py:289)
    size_bytes: int = 0
    file_count: int = 0
    size_text: str = "-- / --"         #                                            (gui.py:293)
    speed_mb: float = 0.0
    speed_text: str = "0.0 MB/s"       #                                            (gui.py:297)
    eta_seconds: float = 0.0
    eta_text: str = "Aguardando..."    #                                            (gui.py:301)
    elapsed_seconds: float = 0.0
    job_id: str = ""
    job_id_inferred: bool = False      # PEND-02, item atual
    inferred_jobs: tuple[dict[str, Any], ...] = ()   # PEND-02, a execução toda: {"index","path","job_id"}
    inferred_text: str = ""            # uma linha por job deduzido: "Item {index}: {win_name(path)} (job {job_id})"
    success_count: int = 0             # regra da tela do legado                    (gui.py:1028-1031)
    error_count: int = 0
    alert_count: int = 0               # itens "Concluido com Alerta" (só para a cor do resultado)
    last_item_status: str = ""
    waiting: dict[str, Any] | None = None   # {"variant","start","end","now","text"}
    result: dict[str, Any] | None = None    # fica até ser dispensado (ver ArchiveService.dismiss_result)

def begin_run(state: FlowState, mode: str, mode_label: str, auto: bool, now: datetime) -> FlowState
def reduce_flow(state: FlowState, event_type: str, data: dict[str, Any], *,
                processar_logado: bool, now: datetime) -> FlowState
def end_run(state: FlowState) -> FlowState                 # a thread terminou: active=False, phase="idle"
def flow_to_dict(state: FlowState) -> dict[str, Any]      # todas as chaves acima + "busy" (= active)
```

`flow_to_dict` devolve as chaves com os mesmos nomes dos campos (`inferred_jobs` vira lista) e mais
`busy`. **`busy` é a marca, não a fase:** depois do `FINISHED` a fase já é `idle`, mas o fluxo ainda fecha
o cliente P5; enquanto a thread não termina, `busy` segue verdadeiro e um novo `start` devolve `"busy"`.
É por `flow.busy` que a tela liga e desliga os botões. Exemplo (ocioso, antes de qualquer início):
`{"active": false, "busy": false, "phase": "idle", "mode": "", "run_no": 0, "item_title": "Item Atual:
Nenhum em execução", "status_text": "Aguardando início do processo...", "item_pct": 0.0, "overall_text":
"0 / 0 (0%)", "size_text": "-- / --", "speed_text": "0.0 MB/s", "eta_text": "Aguardando...", "step": "",
"job_id": "", "inferred_jobs": [], "inferred_text": "", "waiting": null, "result": null, ...}`.

`reduce_flow` é **função pura** (devolve um estado novo com `dataclasses.replace`; não lê relógio nem
configuração: recebe os dois). Evento desconhecido ou payload incompleto devolve o estado como está (o
legado usava `data.get(...)` com padrão; aqui vale o mesmo padrão de cada `get`). `reduce_flow` nunca
mexe em `active` (só `begin_run` e `end_run`). Ele **despacha por dicionário** (`evento -> função de
módulo`, uma função por linha da tabela): uma cadeia de `if`/`elif` com dez eventos estoura a complexidade
10 cobrada pelo `ruff` (C901) e as 45 linhas por função.

Tabela **evento → mudança de estado** (reproduz `gui.py:921-942` e `gui.py:977-1075`):

| Entrada | Mudança (com o texto exato) | `gui.py` |
|---|---|---|
| `begin_run` (início aceito) | `active=True`, `phase="preparing"`, `run_no+1`, `mode`, `mode_label`, `auto_started`, `started_at`; zera `total_items`, `success_count`, `error_count`, `alert_count`, `item_index`, `item_path`, `item_active`, `item_pct`, `overall_done`, `overall_pct`, `size_bytes`, `file_count`, `speed_mb`, `eta_seconds`, `elapsed_seconds`, `last_item_status`, `inferred_jobs`, `inferred_text`, `job_id`, `job_id_inferred`, `step_failed`, `waiting`, `stop_requested`, `stop_text`; `overall_text="0 / 0 (0%)"`, `eta_text="Aguardando..."`, `speed_text="0.0 MB/s"`, `size_text="-- / --"`; `result=None`; `step="conexao"`. **Não** mexe em `item_title` nem em `status_text` (o legado também não) | 921-942 |
| `LOG` | só o passo, pelo **começo** de `data["msg"]` (tabela abaixo). A tela do legado ignorava este evento; os textos não mudam. Único efeito a mais: o começo de `conexao` com `phase == "waiting"` (um ciclo novo começou depois de uma espera) faz `phase="preparing"` e `waiting=None`, para a etiqueta não dizer «Espera do agendador» enquanto o app conecta e lê a planilha | — |
| `START` | `total_items=data.get("total_items", 0)`; `overall_text=f"0 / {total} (0%)"`, `overall_done=0`, `overall_pct=0`; `phase="running"`; `waiting=None`; `step="planilha"` | 983-985 |
| `START_ITEM` | `idx=data.get("index", 0)`, `path=data.get("path", "")`, **`total=state.total_items`** (o do `START`, como o legado; o `total` do payload não é usado); `item_index=idx`, `item_path=path`, `item_active=True`; `item_title=f"Item Atual: {win_name(path)}"` (`core.winpath.win_name`); `status_text=f"Item {idx} de {total} sendo processado..."`; `item_pct=0`; `pct=int(((idx - 1) / total) * 100)` (com `total == 0`, `pct=0`: o legado dividia por zero); `overall_done=idx-1`, `overall_pct=pct`, `overall_text=f"{idx - 1} / {total} ({pct}%)"`; `job_id=""`, `job_id_inferred=False`, `step="planilha"`, `step_failed=""`. **Não** zera tamanho, velocidade nem tempo (como o legado) | 987-995 |
| `SCANNING` | `file_count=files`, `size_bytes=size`; `size_text=f"{format_gb(size)} / {files} arq"`; `status_text=f"Escaneando pasta local: {files} arquivos encontrados..."`; `step="leitura_local"` | 997-1002 |
| `JOB_SUBMITTED` | `job_id=data.get("job_id", "")`; `status_text=f"Arquivamento P5 iniciado. Monitorando Job: {job_id}"`; `job_id_inferred=bool(data.get("job_id_inferred"))` e, se verdadeiro, acrescenta `{"index","path","job_id"}` (do item atual) em `inferred_jobs` e refaz `inferred_text` (uma linha por job, separadas por `\n`); `step="gravando"` | 1004-1006 |
| `JOB_PROGRESS` | `item_pct=pct`, `elapsed_seconds=elapsed`, `eta_seconds=eta`, `speed_mb=speed`; `speed_text=f"{speed:.1f} MB/s"`; `eta_text=format_eta(eta)`; `status_text=f"Gravando para fita: {pct}% concluído (Decorridos: {elapsed}s)"`; `step="gravando"` | 1008-1017 |
| `ITEM_COMPLETE` | `idx=data.get("index", 0)`, `total=state.total_items`; `item_pct=100`, `speed_text="0.0 MB/s"`, `speed_mb=0`, `eta_text="Finalizado"`; `status in ("Concluido", "Concluido com Alerta")` soma `success_count` (e `alert_count` no segundo); **qualquer outro** soma `error_count` (item pulado também: PEND-36) e marca `step_failed=<passo em que estava>`; `pct=int((idx / total) * 100)` (`total == 0` → 0); `overall_done=idx`, `overall_pct=pct`, `overall_text=f"{idx} / {total} ({pct}%)"`; `last_item_status=status`; `item_active=False`; `step="conclusao"` | 1019-1034 |
| `WAITING_SCHEDULE` | `phase="waiting"`; `item_title="Item Atual: Agendador Ativo (Monitoramento 24/7)"`; `speed_text="Em Espera (Agendado)"`; `eta_text=f"Início/Checagem às {start}"`; `waiting={"variant", "start", "end", "now", "text"}` e `status_text=text`, com as 4 variantes da tabela abaixo; `start`/`end`/`now` com os padrões `"21:00"`, `"06:00"`, `""` | 1036-1056 |
| `FINISHED` | `phase="idle"`, `item_active=False`, `stop_requested=False`, `stop_text=""`, `waiting=None`; `status_text="Processamento finalizado."`; `item_title="Item Atual: Nenhum em execução"`; `result=` tabela abaixo. `status == "critical_error"` com passo em andamento marca `step_failed` | 1058-1075 |

Passo pelo evento `LOG` (os textos são os herdados do legado, congelados pelos testes golden do M1; o
serviço compara com `str.startswith`):

| Começo de `data["msg"]` | `step` | Origem no app novo |
|---|---|---|
| `Validando conectividade com o servidor Archiware P5...` | `conexao` | `archive/cycle.py` (`FLOW-CONN-START`) |
| `Lendo dados da planilha Google Sheets...` | `planilha` | `archive/cycle.py` (`FLOW-SHEET-READ`) |
| `Escaneando arquivos locais...` | `leitura_local` | `archive/item.py` (`FLOW-LOCAL-START`) |
| `Validando espaço e status da fita no P5...` | `fita` | `archive/item.py` (`FLOW-TAPE-START`) |
| `Submetendo gravação ao plano Archiware P5...` | `envio` | `archive/item.py` (`FLOW-SUBMIT-START`) |

Porquê: o legado não tinha evento por etapa e o M1 não pode ganhar evento novo. Se um texto desses mudar,
o passo só fica menos fino (os eventos `START`, `SCANNING`, `JOB_SUBMITTED` e `ITEM_COMPLETE` continuam
movendo o passo); nada mais depende disso. Um teste de `services` cobra que os cinco textos existem no
código de `archive/` (lendo o arquivo), para a quebra ser percebida.

As 4 variantes de espera (`gui.py:1047-1054`; a ordem dos `if` é a do legado):

| Condição no payload | `variant` | `text` |
|---|---|---|
| `paused_in_loop` | `paused` | `Horário limite ({end}) atingido. Aguardando retomada às {start}... ({now})` |
| `idle_waiting` ou `cycle_complete` | `idle` | `Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela {start}-{end} ({now}).` |
| `connection_error` ou `sheet_error` | `retry` | `Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... ({now})` |
| nenhuma flag | `outside` | `Fora da janela de gravação ({start} às {end}). Aguardando início às {start}... ({now})` |

Resultado final (`gui.py:1062-1072`), guardado em `result` até ser dispensado. `success` e `errors` vêm do
**payload** do `FINISHED` (`success_count`, `error_count`), como no legado:

| `status` | `level` | `title` | `text` |
|---|---|---|---|
| `success` | `ok` (ou `alerta` se `alert_count > 0`) | `Processo concluído` | `Gravação concluída com sucesso!\n\nItens arquivados: {success}\nErros encontrados: {errors}` |
| `no_work` | `info` | `Sem pendências` | `Não há nenhuma pasta ou arquivo pendente na planilha com status {status_desc}.`, com `status_desc` = `'Processar', 'AutoLogagem' ou 'Logado'` se `processar_logado` (lido na hora do evento), senão `'Processar' ou 'AutoLogagem'` |
| `stopped` (novo) | `parado` | `Gravação parada` | `A gravação foi parada a pedido.\n\nItens arquivados: {success}\nErros encontrados: {errors}` |
| qualquer outro (`critical_error`) | `erro` | `Erro crítico` | `Ocorreu um erro impeditivo no processo.\n\nItens salvos com sucesso: {success}\nItens com erro: {errors}` |

`result` = `{"status", "level", "title", "text", "success_count", "error_count", "finished_at", "mode"}`.
Os títulos seguem a marca (só a primeira letra maiúscula); o corpo é o do legado.

#### 2.3 `services/console.py` — console da execução atual

```python
CONSOLE_LIMIT = 2000

class RunConsole:
    def __init__(self, bus: EventBus, limit: int = CONSOLE_LIMIT) -> None      # não assina nada
    def attach(self) -> None           # assina o barramento (uma vez); guarda só topic="log", type="LOG_LINE"
    def detach(self) -> None
    def clear(self) -> int             # esvazia e devolve o seq do barramento a partir do qual vale
    def lines(self) -> list[dict[str, Any]]   # [{"seq", "line", "level"}], da mais antiga para a mais nova
    def start_seq(self) -> int         # seq a partir do qual as linhas pertencem à execução atual
```

Garantias: no máximo 2.000 linhas (as mais antigas saem); `clear()` é chamado pelo `ArchiveService` a
cada início aceito (o legado apagava o console em `gui.py:930-932`); a linha guardada é a mesma do
`ingest.log` (`data["line"]`), já mascarada; `seq` é o do evento no barramento e `level` vem em
maiúsculas (`"INFO"`, `"SUCCESS"`...). Antes do primeiro início, o console mostra o que foi registrado
desde a abertura (o legado também mostrava), e entre uma execução e outra continua recebendo tudo o que o
app registra (varredura, `[CONFIG]`...), como a caixa de log do legado. Exemplo de `lines()`:
`[{"seq": 41, "line": "28-11-2026 - 21-00-05 -> [INFO] Lendo dados da planilha Google Sheets... | [DEV: ...]", "level": "INFO"}]`.
O retorno é o `callback` do `EventBus`, chamado na thread que grava o log: `RunConsole` tem trava
própria e nunca levanta.

#### 2.4 `services/sheet_watch.py` — PEND-03

```python
class SheetWatch:
    def __init__(self, clock: Clock) -> None
    def set_listener(self, on_change: Callable[[], None]) -> None   # chamado quando o valor muda
    def note(self, read_only: bool, source: str) -> None    # source: "fluxo" | "varredura"
    def read_only(self) -> bool | None                      # None = nenhuma leitura feita nesta abertura
    def snapshot(self) -> dict[str, Any]                    # {"read_only", "source", "seen_at"}
```

Quem lê a planilha avisa, **só depois de uma leitura que devolveu dados** (um leitor novo nasce com
`read_only=False`; avisar antes da leitura apagaria o aviso a cada ciclo). Na varredura: dentro de
`read_sheet`, quando `read_data()` não devolve `None`. No fluxo, o `ArchiveService` troca
`deps.reader_factory` por um embrulho que devolve o **mesmo** leitor da fábrica e guarda a referência; a
cada evento do fluxo ele olha `reader.read_only` do último leitor criado: se for verdadeiro, chama
`watch.note(True, "fluxo")`; se for falso, só chama `watch.note(False, "fluxo")` nos eventos que provam
que a leitura deu certo (`START`, `WAITING_SCHEDULE` com `idle_waiting` e `FINISHED` com `no_work`). Isso não muda nenhuma chamada do fluxo. `note` só chama o
ouvinte quando o valor muda, fora da trava, e engole qualquer exceção dele. Exemplo de `snapshot()`:
`{"read_only": true, "source": "fluxo", "seen_at": "2026-11-28T21:00:07"}`; antes da primeira leitura,
`{"read_only": null, "source": "", "seen_at": ""}`.

**Limite conhecido (fica escrito para ninguém "consertar" por conta própria):** o app só sabe que a
planilha está em somente leitura **depois** de uma leitura. No primeiro início da abertura o valor é
`None` e a confirmação extra não aparece; o aviso vermelho surge assim que o fluxo lê a planilha (antes do
primeiro item) e o botão «Parar» fica ao lado dele. O serviço **não** para o fluxo sozinho nem faz uma
leitura extra antes de iniciar (seria mudar o comportamento preservado: decisão do dono, PEND-03).

#### 2.5 `services/archive_service.py`

```python
MODE_LIVE = "live"; MODE_DRYRUN = "dryrun"; MODE_DRYRUN_SHEET = "dryrun_sheet"
MODES: dict[str, tuple[bool, bool]] = {       # modo -> (dry_run, sheet_write) entregue a run_backup_flow
    MODE_LIVE: (False, False),                # como a tela do legado (gui.py:949 não passa sheet_write)
    MODE_DRYRUN: (True, False),
    MODE_DRYRUN_SHEET: (True, True),
}
EVENT_TYPE = "FLOW"                           # tipo publicado no barramento (tópico "state")

class ArchiveService:
    def __init__(self, runtime: ServiceRuntime, factories: FactoriesLike, awake: AwakeLike,
                 console: RunConsole, watch: SheetWatch) -> None
    def start(self, mode: str, *, origin: str = "", interactive: bool = False, auto: bool = False,
              confirm_read_only: bool = False, ignore_schedule: bool = False) -> str
    def request_stop(self, origin: str = "") -> str
    def dismiss_result(self, origin: str = "") -> str
    def auto_start(self, origin: str = "agendador") -> str
    def snapshot(self) -> dict[str, Any]              # flow_to_dict(estado atual)
    def console_lines(self) -> list[dict[str, Any]]   # RunConsole.lines()
    def is_running(self) -> bool                      # a marca "há fluxo" está presa (= flow.busy)
    def is_recording(self) -> bool                    # item em andamento (item_active)
    def join(self, timeout: float | None = None) -> bool   # espera a thread; True se ela terminou
```

Códigos devolvidos:

| Método | Código | Quando |
|---|---|---|
| `start` | `"started"` | marcou e criou a thread |
| | `"busy"` | já existe fluxo (a web responde **409** com o retrato atual) |
| | `"invalid_mode"` | `mode` fora de `MODES` |
| | `"no_config"` | não há `config.ini` (convenções desta seção). Nada é iniciado |
| | `"confirm_read_only"` | `mode == "live"`, `watch.read_only() is True` e `confirm_read_only` é falso (PEND-03). Nada é iniciado |
| `request_stop` | `"stopping"` | parada pedida agora |
| | `"already_stopping"` | já havia pedido pendente (não é erro) |
| | `"idle"` | não há fluxo |
| `dismiss_result` | `"dismissed"` / `"nothing"` | havia / não havia resultado guardado |
| `auto_start` | `"started"`, `"scheduler_off"`, `"no_config"`, `"already_tried"`, `"busy"` | ver regra 9 |

Ordem das recusas em `start`: `invalid_mode` → `no_config` → `busy` → `confirm_read_only`. As duas
últimas são conferidas **dentro** da trava (a marca só é presa se nenhuma recusa valer).

Regras (numeradas; cada uma tem teste na área A):

1. **Teste-e-marca atômico.** `start` confere "há fluxo?" e marca "há fluxo" dentro de uma única trava
   (`threading.Lock`), antes de criar a thread. Dois `start` simultâneos: um devolve `"started"`, o outro
   `"busy"`. A marca só sai no `finally` da thread. **Todo o estado** (`FlowState`, que é imutável e
   trocado por inteiro) é lido e trocado sob essa mesma trava, porque `_on_event` roda na thread do fluxo
   e `request_stop`/`dismiss_result`/`snapshot` rodam nas threads da web; a publicação no barramento e
   as linhas de log saem **depois** de soltar a trava.
2. **Antes de iniciar.** **Dentro da mesma seção crítica que prende a marca** (uma só entrada na trava):
   `runtime.stop.clear()` e `begin_run(...)`. Depois de soltar a trava, nesta ordem:
   `runtime.logging.flush(1.0)` (as linhas antigas ainda na fila do log não caem no console novo; nunca
   com a trava presa, porque espera até 1 s); `console.clear()`; publica `FLOW` com `event="STARTING"`;
   registra `SVC-FLOW-START` (INFO) com modo e origem; cria a thread `storio-fluxo` (daemon). Porquê do
   `clear()` junto com a marca: `request_stop` também pede a parada **dentro** da trava (regra 7); se o
   `clear()` ficasse fora, um «Parar» que chegasse entre a marca e o `clear()` seria apagado e a tela
   ficaria em «Parando...» para sempre. `"started"` só é devolvido com a thread criada: se
   `Thread.start()` falhar (`RuntimeError`), o serviço desfaz (`end_run`, publica `ENDED`), registra
   `SVC-FLOW-CRASH` e deixa a exceção subir para a rota (página de erro 500 do M0). A marca nunca fica
   presa sem thread.
3. **Dentro da thread:** `with log_context(run_id=<8 hex>, origin=origin)` (vale para as linhas `SVC-*`
   de antes e de depois; o próprio `run_backup_flow` abre por dentro o `run_id` dele, de 12 caracteres);
   `awake.acquire("gravação em andamento")`; chama
   `run_backup_flow(dry_run, self._on_event, sheet_write, ignore_schedule, deps=deps)` com
   `deps = factories.flow_deps()` (ou `factories.non_interactive().flow_deps()` quando `interactive` é
   falso) e `deps.reader_factory` embrulhado (2.4); no `finally`: `awake.release()` **na mesma thread**,
   `end_run` (solta a marca: `active=False`, `phase="idle"`) e publica `FLOW` com `event="ENDED"`. Só
   depois do `ENDED` um novo `start` é aceito.
4. **`Exception` no fluxo** (porta de `gui.py:950-952`): log ERROR com traceback,
   `Erro inesperado no fluxo principal da GUI: {e}` e detalhe `exception={e}` (código `SVC-FLOW-CRASH`);
   se ainda não chegou `FINISHED`, o serviço entrega a si mesmo
   `FINISHED {success_count: <success do estado>, error_count: <error do estado> + 1, status: "critical_error"}`.
5. **`BaseException`** (ex.: a que o `close()` do cliente P5 pode levantar depois de um `FINISHED` já
   emitido): é capturada, registrada como ERROR (`SVC-FLOW-ABORT`) e **não** sobe; se não houve
   `FINISHED`, vale a regra 4. A thread sempre termina com o estado em `idle`.
6. **Cada evento do fluxo** (`_on_event(event_type, data)`, chamado na thread do fluxo): aplica
   `reduce_flow` com `processar_logado` e a hora lidos **naquele instante**; confere `SheetWatch`; se o
   estado mudou, publica `FLOW`. Nunca levanta para dentro do fluxo (qualquer erro vira log ERROR
   `SVC-FLOW-EVENT-FAIL` e o evento é descartado). O dicionário do evento não é alterado nem guardado
   (o `JOB_PROGRESS` chega sem cópia).
7. **Parar.** `request_stop`, **em uma só entrada na trava**: confere a marca e a fase (códigos `idle`
   e `already_stopping`), chama `runtime.stop.request(f"pedido pela tela ({origin})")` (não bloqueia) e
   marca `stop_requested=True` e `stop_text` = `Vai parar depois deste item.` se `item_active`, senão
   `Parando no próximo ponto seguro...`; publica `FLOW` com `event="STOP_REQUESTED"`; registra
   `SVC-FLOW-STOP` (WARNING). Não envia nada ao P5 e não interrompe o monitor do job (o item em andamento
   vai até o status final na planilha). O fim chega pelo `FINISHED` de status `stopped` do próprio fluxo.
   Se o fluxo terminar por outro motivo antes do ponto seguro (era o último item, erro crítico), vale o
   `FINISHED` que vier. Com a fase já em `idle` (o fluxo só está fechando o cliente), devolve `"idle"`.
   Depois de parado, nada reinicia sozinho: o início automático é uma vez por processo (regra 9).
8. **Confirmação extra do PEND-03.** Só para `mode == "live"` e só quando a última leitura conhecida veio
   em somente leitura. `confirm_read_only=True` libera e registra `SVC-FLOW-READONLY-ACCEPTED` (WARNING).
   O início automático **não** passa por ela (PEND-47: mantém o comportamento do legado).
9. **Início automático único.** `auto_start` roda no máximo uma vez por processo: marca "já tentei"
   (sob a trava; a segunda chamada devolve `"already_tried"`); sem `config.ini` devolve `"no_config"` e
   registra `SVC-AUTOSTART-SKIP` (WARNING); com `store.current().scheduler_enabled` falso devolve
   `"scheduler_off"`; senão chama
   `start("live", auto=True, interactive=(runtime.mode == "window"))`; se o início foi aceito, registra
   em SUCCESS (código `SVC-AUTOSTART`) a mensagem do legado (`gui.py:81`):
   `[AGENDADOR 24/7] O agendador está ATIVO. O sistema entrou automaticamente em modo de vigilância e gravação LTO sem necessidade de clicar em 'Iniciar Gravação Real'.`
   A mensagem sai **depois** do início de propósito: no legado ela era apagada pela limpeza do console
   (`gui.py:930-932`) e não ia para o arquivo; agora fica na tela e no `ingest.log`. Quem chama
   `auto_start` é `app/cli.py`, uma vez, depois de o servidor estar de pé; **nunca** uma rota.
10. **Dispensar.** `dismiss_result` apaga `result` (para todos: o estado é do servidor) e publica `FLOW`
    com `event="DISMISSED"`. Um início novo também apaga.
11. **Computador acordado:** `awake.acquire` no começo da thread e `awake.release` no fim, sempre aos
    pares, inclusive com exceção. Falha de `acquire` vira aviso `SVC-AWAKE-FAIL` e o fluxo segue.

#### 2.6 `services/scan_state.py` e `services/scan_service.py`

```python
# services/scan_state.py
PHASE_IDLE = "idle"; PHASE_SCANNING = "scanning"; PHASE_DONE = "done"; PHASE_ERROR = "error"
STATUS_READY = "Pronto para escanear."                              # gui.py:408
STATUS_CONNECTING = "Conectando à planilha e catálogo P5..."        # gui.py:688

@dataclass
class ScanState:
    busy: bool = False                 # a marca "há varredura ou inclusão": até a thread terminar
    phase: str = PHASE_IDLE
    inserting: bool = False
    scan_no: int = 0                   # sobe 1 a cada varredura aceita
    rev: int = 0                       # sobe 1 a cada mudança de linhas, seleção ou ordem
    progress_pct: int = 0
    status_text: str = STATUS_READY
    text_input: str = ""               # o último texto enviado (a página devolve no campo)
    expand_subdirs: bool = True        # gui.py:374
    results: list[dict[str, Any]] = field(default_factory=list)   # os registros do scanner, sem cópia
    sort_column: str | None = None
    sort_descending: bool = False
    notice: dict[str, Any] | None = None    # {"level", "title", "text"}: o "diálogo" do legado

def scan_to_dict(state: ScanState) -> dict[str, Any]
def is_unproven(record: dict[str, Any]) -> bool      # PEND-01: "arquivado" sem fita nem data
def row_view(index: int, record: dict[str, Any]) -> dict[str, Any]
def column_views(state: ScanState) -> list[dict[str, Any]]

# services/scan_service.py
EVENT_TYPE = "SCAN"

class SheetNoteLike(Protocol):
    def note(self, read_only: bool, source: str) -> None: ...

class ScanService:
    def __init__(self, runtime: ServiceRuntime, factories: FactoriesLike,
                 watch: SheetNoteLike | None = None) -> None
    def start(self, text_input: str, expand_subdirs: bool, *, origin: str = "",
              interactive: bool = False) -> str
    def clear_input(self) -> str
    def toggle(self, index: int, rev: int) -> str
    def select(self, which: str, rev: int | None = None) -> str   # "unlogged_p5" | "not_in_sheet" | "all" | "none"
    def sort(self, column: str) -> str
    def export_csv(self, origin: str = "") -> tuple[str, bytes, int] | None    # (nome, bytes, linhas)
    def export_tsv(self) -> str | None
    def insert_selected(self, rev: int, *, origin: str = "", interactive: bool = False) -> str
    def dismiss_notice(self) -> str
    def snapshot(self) -> dict[str, Any]           # scan_to_dict (sem as linhas)
    def rows(self) -> list[dict[str, Any]]         # row_view de cada registro, na ordem atual
    def columns(self) -> list[dict[str, Any]]      # column_views
    def is_busy(self) -> bool                      # varrendo ou inserindo
    def join(self, timeout: float | None = None) -> bool
```

Retrato da varredura (`scan_to_dict`): `phase`, `busy` (a marca: verdadeira do aceite de `start` ou de
`insert_selected` até a thread terminar, inclusive enquanto o cliente P5 é fechado), `inserting`,
`scan_no`, `rev`, `progress_pct`, `status_text`, `text_input`, `expand_subdirs`, `total`, `selected`,
`selection_text` (`scanner.summary.selection_text`), `can_insert` (`selected > 0` e não `busy`),
`export_text` (`scanner.export.export_description(results)`, o texto que o legado punha no título do
"salvar como": `3 item(ns) selecionado(s)` ou `todos os 12 itens da varredura`; `""` sem resultado),
`sort_column` (`""` quando não há), `sort_descending`, `counts` (`scanner.summary.summary_counts`),
`unproven` (quantas linhas `is_unproven`), `notice`. Exemplo (antes de qualquer varredura):
`{"phase": "idle", "busy": false, "inserting": false, "scan_no": 0, "rev": 0, "progress_pct": 0,
"status_text": "Pronto para escanear.", "text_input": "", "expand_subdirs": true, "total": 0, "selected":
0, "selection_text": "Selecionadas: 0 / 0", "can_insert": false, "export_text": "", "sort_column": "",
"sort_descending": false, "counts": {"total": 0, "logged": 0, "pending": 0, "in_sheet": 0}, "unproven":
0, "notice": null}`.

`row_view` = `{"index", "selected", "cells", "row_class", "unproven"}`: `cells` são as 9 células de
`scanner.summary.row_cells(record)` **da 2ª à 9ª** (a 1ª, o símbolo `[✓]`, vira a caixa de seleção);
`row_class` é `scanner.summary.row_class(record)` (`indexed`, `error`, `not_indexed`). `is_unproven` =
`record.get("is_p5_indexed")` e `record.get("archive_date", "--") == "--"` e
`record.get("lto_tape", "--") == "--"`.

`column_views` = uma entrada por coluna de `scanner.sorting.COLUMNS`, na ordem:
`{"key", "title", "sort", "arrow"}`, com `title` de `scanner.summary.TABLE_HEADINGS[key]`, `sort` em
`""`, `"ascending"`, `"descending"` e `arrow` de `scanner.sorting.sort_arrow` (ou `""`). Exemplos:
`row_view` → `{"index": 0, "selected": true, "cells": ["260105_ALFA", "Não Logado", "Não Cadastrado",
"--", "--", "--", "1.234 B", "Y:\\01_PROJETOS\\260105_ALFA"], "row_class": "not_indexed", "unproven":
false}`; `column_views()[1]` → `{"key": "folder", "title": "Pasta / Projeto", "sort": "ascending",
"arrow": " ▲"}`.

Códigos: `start` → `"started"`, `"empty"` (texto vazio depois de `strip()`: `gui.py:680-683`),
`"no_config"`, `"busy"` (nessa ordem);
`toggle`/`select`/`sort` → `"ok"`, `"busy"`, `"stale"` (o `rev` enviado não é o atual), `"empty"` (sem
resultado; `sort` sem resultado não faz nada, como `gui.py:534`), `"invalid"` (índice, seletor ou coluna
desconhecidos); `insert_selected` → `"started"`, `"no_config"`, `"busy"`, `"stale"`,
`"none_selected"` (nessa ordem); `clear_input`/`dismiss_notice` → `"ok"` (`clear_input` só esvazia
`text_input`; não mexe no resultado e publica `SCAN` com `event="INPUT_CLEARED"`; `dismiss_notice`
publica `event="NOTICE_DISMISSED"`). `select` com `rev=None` não confere a lista (os quatro seletores
valem sobre a lista toda); com `rev` informado, confere como `toggle`.

Regras:

1. **Uma varredura e uma inclusão por vez, e nunca as duas juntas.** Uma única trava com teste-e-marca
   (`busy`): `start` e `insert_selected` devolvem `"busy"` se a outra operação está em curso. Enquanto
   `busy`, `toggle`, `select` e `sort` devolvem `"busy"` (o legado desabilitava só alguns botões; aqui a
   tabela fica parada até a operação terminar). Diferença declarada, a registrar na matriz. A marca só
   sai no `finally` da thread, que então publica `SCAN` com `event="SCAN_ENDED"` (varredura) ou o
   `INSERT_COMPLETE` (inclusão) **já com `busy` falso**. Todo o `ScanState` é lido e alterado sob a mesma
   trava (os registros são alterados no lugar, como no legado); publicação e log saem fora dela.
   Exceção que escape de `run_scan` ou do tratamento dos eventos nunca deixa a marca presa: vira
   `phase="error"`, aviso «Erro na varredura» e log ERROR `SVC-SCAN-CRASH`.
2. **Varredura** (porta de `gui.py:679-741`, usando `scanner.runner.run_scan` como está). Ao aceitar:
   `scan_no+1`, `rev+1`, `phase="scanning"`, `progress_pct=0`, `status_text=STATUS_CONNECTING`,
   `results=[]`, `text_input` e `expand_subdirs` guardados, `notice=None`; publica `SCAN`
   (`event="SCAN_STARTED"`); cria a thread `storio-varredura` (daemon) que roda, dentro de
   `log_context(run_id=<8 hex>, origin=origin)`:

   ```python
   run_scan(text_input, expand_subdirs, self._on_event,
            read_sheet=<lê com factories.reader_factory(store.current()).read_data() e avisa o SheetWatch>,
            writer_factory=<factories.writer_factory(store.current().p5_config(), False)>,
            scanner_cls=factories.scanner)
   ```

   `read_sheet` e `writer_factory` são objetos chamáveis de módulo (sem função aninhada), **sem
   argumentos** (`run_scan` chama `read_sheet()` e `writer_factory()`); o leitor é criado **dentro** de
   `read_sheet` (uma falha ao criar ou ler vira `SCAN_ERROR`, como no legado) e o `SheetWatch` só é
   avisado quando `read_data()` devolve dados. `run_scan` chama `scanner_cls(writer=writer,
   dry_run=False)`: `factories.scanner` aceita os dois por nome. Com `interactive=False`, tudo sai de
   `factories.non_interactive()` (2.9, regra 2). O cliente P5 nasce com `dry_run=False`, como na tela do
   legado (`gui.py:722`). A configuração (`store.current()`) é lida uma vez, na thread, no começo.
3. **Eventos da varredura** (`gui.py:1078-1109`): `SCAN_PROGRESS` → `progress_pct=pct`,
   `status_text=msg`; `SCAN_COMPLETE` → `results=data["results"]`, `progress_pct=100`,
   `status_text=scanner.summary.summary_text(results)`, `sort_column=None`, `sort_descending=False`,
   `phase="done"`, `rev+1`; `SCAN_ERROR` → `phase="error"`,
   `status_text=scanner.summary.scan_error_text(err)` com `err=data.get("error", "Erro desconhecido")`,
   `notice={"level": "erro", "title": "Erro na varredura", "text": f"Não foi possível completar a varredura:\n{err}"}`.
   Cada um publica `SCAN` com `event` = o nome do evento.
4. **Seleção** (sempre sobre `state.results`, alterando os próprios registros, como o legado):
   `toggle` → `scanner.summary.toggle_selection`; `select("unlogged_p5")` → `select_unlogged_p5`;
   `"not_in_sheet"` → `select_not_in_sheet`; `"all"`/`"none"` → `set_all_selected(True/False)`. Cada
   mudança soma `rev` e publica `SCAN` (`event="SELECTION"`).
5. **Ordenação:** `sort(column)` → `scanner.sorting.toggle_sort(sort_column, sort_descending, column)` e
   `scanner.sorting.sort_records(results, column, descending)`; soma `rev`; publica `SCAN`
   (`event="SORTED"`). O índice de `toggle` é a posição na ordem **atual**; por isso `toggle` exige o
   `rev` da página que a pessoa está vendo.
6. **Exportar CSV** (porta de `gui.py:774-874`): sem resultado → `None` (a web mostra o aviso). Com
   resultado: `rows = scanner.export.rows_to_export(results)`;
   `data = scanner.export.build_csv_bytes(rows)`;
   `name = scanner.export.default_csv_filename(clock.now())`; registra em SUCCESS, pelo logger `ui`,
   `scanner.export.export_log_message(len(rows), name)` (código `SVC-EXPORT-CSV`); devolve
   `(name, data, len(rows))`. Qualquer exceção ao montar: log ERROR com
   `scanner.export.export_error_message(e)` (código `SVC-EXPORT-FAIL`) e a exceção sobe para a rota
   responder com o aviso «Erro na exportação». **Copiar como tabela:**
   `export_tsv()` = `scanner.export.build_tsv_text(rows_to_export(results))`.
7. **Adicionar na planilha** (porta de `gui.py:743-772` e `1111-1135`). `rev` diferente do atual →
   `"stale"` (a pessoa confirmou outra lista); nenhuma selecionada → `"none_selected"`. Ao aceitar:
   `inserting=True`, `status_text=f"Inserindo {n} linhas na planilha..."`, publica `SCAN`
   (`event="INSERT_STARTED"`); thread `storio-inclusao` (daemon), em
   `log_context(run_id=<8 hex>, origin=origin)`:

   ```python
   try:
       reader = factories.reader_factory(store.current())       # (ou non_interactive(), ver 2.9)
       success, count, msg = reader.append_autologagem_rows(selected_items)
       payload = {"success": success, "count": count, "msg": msg}
   except Exception as e:
       payload = {"success": False, "count": 0, "msg": str(e)}  # + log ERROR SVC-INSERT-CRASH (novo)
   ```

   `selected_items` é a lista dos registros marcados **no momento do aceite** (os mesmos objetos). Depois:
   com `success`, `notice={"level": "ok", "title": "AutoLogagem concluída", "text": f"Sucesso! {count} pasta(s) foram adicionadas à planilha com status 'AutoLogagem'.\n\nO fluxo de gravação automática já pode iniciar o arquivamento dessas pastas!"}`,
   `status_text=scanner.summary.insert_done_text(count)` e `scanner.summary.mark_inserted(results)`; sem
   `success`, `notice={"level": "erro", "title": "Erro ao inserir", "text": f"Falha ao adicionar linhas na planilha:\n\n{msg}"}`
   e `status_text=scanner.summary.insert_failed_text(msg)`. Sempre: `inserting=False`, `rev+1`, publica
   `SCAN` com `event="INSERT_COMPLETE"` e `data["insert"]=payload` (as três chaves do legado).
8. As linhas duplicadas ao reincluir (PEND-12) e a pré-seleção de itens já na fila (PEND-40) ficam como
   estão: o serviço não filtra nada.

#### 2.7 `services/settings_service.py`, `services/importer.py`, `services/tls.py`

```python
# services/settings_service.py
class SettingsService:
    def __init__(self, runtime: ServiceRuntime, *, opener: Callable[[Path], None] | None = None,
                 addresses: Callable[[], list[str]] | None = None) -> None   # None = tls.local_addresses
    def snapshot(self) -> dict[str, Any]
    # --- papel de controle (valem na hora para o fluxo em andamento) ---
    def set_processar_logado(self, enabled: bool, origin: str = "") -> str
    def set_scheduler_enabled(self, enabled: bool, origin: str = "") -> str
    def save_scheduler(self, enabled: bool, start: str, end: str, origin: str = "") -> str
    def save_times_on_start(self, enabled: bool, start: str, end: str) -> str
    # --- só o papel local ---
    def set_debug(self, enabled: bool, origin: str = "") -> str
    def set_language(self, language: str, origin: str = "") -> str          # "pt-BR" | "en-US"
    def set_ui_scale(self, scale: int, origin: str = "") -> str             # 90 | 100 | 115 | 130 | 150
    def set_lan(self, access: bool, allow_control: bool, origin: str = "") -> str
    def set_password_hash(self, hashed: str, origin: str = "") -> str
    def clear_password(self, origin: str = "") -> str
    def set_https(self, enabled: bool, origin: str = "") -> str
    def set_log_level(self, destination: str, level: str, persist: bool = False, origin: str = "") -> str
    def open_data_folder(self, origin: str = "") -> str
    def import_from_bufalos(self, source: str, origin: str = "") -> dict[str, Any]
    def tls_files(self) -> TlsFiles | None
    def attach(self) -> None           # assina o ConfigStore: toda mudança publica "SETTINGS" (item 3)
    def detach(self) -> None
    def publish(self) -> None          # publica "SETTINGS" agora (nível de log ao vivo, endereços, certificado)

# services/importer.py
def import_bufalos(source: Path, paths: AppPaths) -> dict[str, Any]

# services/tls.py
@dataclass(frozen=True)
class TlsFiles:
    certfile: Path
    keyfile: Path
    fingerprint: str                   # SHA-256 do certificado, "AA:BB:..."
    not_after: datetime
def tls_dir(paths: AppPaths) -> Path                                   # paths.data_dir / "tls"
def local_addresses() -> list[str]     # IPv4 desta máquina que não são loopback ([] se não achar); nunca levanta
def local_names(hostname: str, addresses: Iterable[str]) -> list[str]  # localhost, 127.0.0.1, ::1, nome e IPs
def ensure_certificate(folder: Path, names: Iterable[str], now: datetime) -> TlsFiles
```

Códigos de todo `set_*`/`save_*`: `"saved"`, `"unchanged"` (nada mudou; nada é gravado nem registrado),
`"invalid"` (valor fora do domínio; nada muda), `"no_config"` (não há `config.ini`: nada é gravado; ver as
convenções desta seção), `"write_failed"` (valeu na memória, mas o `config.ini` não pôde ser gravado; a
web avisa «Valeu agora, mas não foi possível gravar no config.ini: vale só até fechar.», **sem** o texto
do erro, que tem caminho de arquivo e fica só no log). **Como o serviço sabe:** o `ConfigStore` não
levanta quando o disco falha (como o legado, o valor segue valendo); depois de cada `store.set_*` o
serviço olha `store.last_write_error` (`None` = gravou; texto = falhou). É esse mesmo campo que alimenta
`write_failed` no retrato. `set_log_level` com `persist=False` não grava e por isso nunca devolve
`no_config`. `"unchanged"` é decidido pelo serviço **antes** de chamar o `store` (comparando com
`store.current()`): o `store.set_*` grava o arquivo mesmo quando o valor é igual.

Retrato (`snapshot`): `config_exists`, `portable`, `p5_ip`, `p5_volume`, `use_ssh`, `ssh_text`,
`spreadsheet_page`, `spreadsheet_id` (mascarado por `Settings.masked()`: os 4 primeiros caracteres),
`processar_logado`, `scheduler_enabled`, `scheduler_start`, `scheduler_end`, `debug`, `language`,
`ui_scale`, `port`, `lan_access`, `lan_allow_control`, `password_set` (bool; o hash nunca sai), `https`,
`https_ready` (há certificado válido), `https_fingerprint` (`""` sem certificado), `lan_addresses` (lista
de `local_addresses()`, calculada em `attach()` e de novo em `set_lan` e `set_https`; nunca a cada
retrato, porque pode consultar o DNS), `log_levels` (`runtime.logging.levels()`, ex.:
`{"ingest": "DEBUG", "jsonl": "DEBUG", "transcript": "DEBUG", "screen": "DEBUG"}`), `write_failed` (bool:
a última gravação falhou). `ssh_text` é o do legado (`gui.py:219`): `Ativa ({ssh_user}@{ssh_host})` ou
`Inativa (Local / AWSock)`. **O retrato não leva caminho de arquivo nem texto de exceção**: ele vai a
todos os clientes por `/api/state` e por evento, inclusive a quem só acompanha pela rede. A pasta de
dados, o `config.ini` e a pasta de logs são lidos de `runtime.paths` pela rota e mostrados só ao papel
local (item 7.6).

Regras:

1. **Processar Logado** (`gui.py:884-888`): `store.set_processar_logado(enabled)` e, pelo logger `ui`
   (INFO, código `SVC-CONFIG-NOTE`), o texto do legado:
   `[CONFIG] Opção 'Processar Logado' alterada para: {enabled}. Status considerados: {log_status}.`, com
   `log_status` = `'Processar', 'AutoLogagem' e 'Logado'` ou `'Processar' e 'AutoLogagem'`.
2. **Agendador, liga/desliga** (`gui.py:890-894`): `store.set_scheduler(enabled)` e
   `[CONFIG] Agendador {Ativado|Desativado}. Janela: {start} às {end}.`
3. **Salvar horário** (`gui.py:899-907`): `start` e `end` sem espaços nas pontas. Os dois preenchidos e
   válidos → `store.set_scheduler(enabled, start, end)` e
   `[CONFIG] Horário do Agendador salvo no config.ini: {start} às {end} (Ativo: {enabled}).`. Um vazio,
   ou `ValueError` do `store` (fora de HH:MM: diferença D-51 do M1) → **nada é gravado**, WARNING
   `[CONFIG] Horário inválido fornecido para o agendador.` e código `"invalid"`. Uma gravação por
   mudança: valores iguais aos atuais devolvem `"unchanged"`.
4. **`save_times_on_start`** (`gui.py:925-928`: o legado salvava os campos ao iniciar): mesma regra do 3,
   **sem** as mensagens `[CONFIG]`; um campo vazio devolve `"unchanged"` sem gravar (o legado também
   pulava); `"invalid"` não impede o início (vale o horário anterior). `enabled` é o valor da caixa no
   formulário enviado (o que a pessoa vê na tela, como `var_scheduler_enabled.get()` no legado).
5. **Chaves novas** vão por `store.set_values(seção, {...})`: `debug` por `store.set_debug`; idioma
   `("Web", {"web_language": ...})`; tamanho `("Web", {"web_ui_scale": ...})`; rede
   `("Web", {"web_lan_access": ..., "web_lan_allow_control": ...})`; senha
   `("Web", {"web_password_hash": ...})`; HTTPS `("Web", {"web_https": ...})`; nível persistido
   `("Log", {"log_level_<destino>": ...})`. Booleanos gravados como `"true"`/`"false"`.
6. **Senha:** o serviço só recebe o **hash** (`scrypt$...`, gerado na web por
   `web.security.hash_password`, que já existe e é testado). A senha em claro nunca chega a `services/`,
   nem a log. `set_password_hash` confere o formato (6 partes, prefixo `scrypt`) → senão `"invalid"`.
   Sem senha, ninguém entra pela rede, mesmo com a rede ligada (o M0 já garante); `clear_password` não
   mexe em mais nada.
   Trocar ou apagar a senha derruba as sessões de rede na requisição seguinte (o M0 já faz: a sessão
   guarda o hash com que entrou).
7. **Rede:** `allow_control=True` com `access=False` é gravado como está (só passa a valer com a rede
   ligada). Ligar a rede **sem senha criada** devolve `"invalid"`. Ligar ou desligar a escuta na rede e o
   HTTPS valem **na próxima abertura** (o servidor escolhe o endereço ao subir); desligar a rede corta
   quem vem de fora na hora (o M0 já faz, em `web/middleware.py`).
8. **Níveis de log:** `runtime.logging.set_level(destination, level)` (vale na hora e registra
   `LOG-LEVEL-CHANGED`); `destination` em `ingest`, `jsonl`, `transcript`, `screen`; `level` em `TRACE`,
   `DEBUG`, `INFO`, `SUCCESS`, `WARNING`, `ERROR`, `CRITICAL`; `TRACE` só com `debug` ligado; destino ou
   nível fora da lista → `"invalid"` (o serviço confere antes: `set_level` levantaria `ValueError`);
   `persist=True` grava a chave (com `screen`, `persist` é ignorado: a chave não existe). Como não passa
   pelo `ConfigStore`, o serviço chama `publish()` depois de trocar.
9. **Abrir pasta de dados:** `opener(paths.data_dir)`; o padrão usa `os.startfile` (Windows),
   `open` (Mac) ou `xdg-open`; falha vira `"invalid"` e log WARNING. Só existe para o papel local.
10. **Importar do Bufalos** (`import_bufalos`): `source` é a pasta do Bufalos ou o caminho do `config.ini`
    dele, digitado pela pessoa. Só roda quando **não existe** `config.ini` na pasta de dados (senão
    `{"code": "exists"}`: nunca sobrescreve). Copia o `config.ini` (bytes idênticos); lê a credencial
    citada pelos 4 apelidos (`credentials_path`, `credentials`, `json_path`, `json`) com
    `config.loader.parse_ini_flat`; se o caminho é **relativo**, copia o arquivo para a mesma posição
    relativa na pasta de dados; se é absoluto, **ou relativo que sai da pasta** (tem `..` depois de
    normalizado), não copia (a referência continua valendo; o nome vai em `detail`); copia o `.env`
    vizinho, se houver e se a pasta de dados ainda não tiver um. Nada que já exista na pasta de dados é
    sobrescrito. Depois `store.reload()` (a única chamada do M2: 2.1, garantia 7). Devolve
    `{"code": "imported" | "exists" | "not_found" | "failed", "copied": [nomes], "detail": str}` e
    registra `SVC-IMPORT` (sem conteúdo dos arquivos). `not_found` = a origem não existe ou não tem
    `config.ini`; `failed` = erro de disco no meio (o que já foi copiado fica; `detail` diz o quê).
    Nunca lê `legado/` por conta própria. **O que vale depois de importar:** as chaves vivas e as da
    tela, na hora; o `.env` copiado, a porta e a escuta na rede, só na próxima abertura (a mensagem de
    retorno diz «Configuração importada. Feche e abra o Storio-Archiver para tudo valer.»).
11. **HTTPS** (`tls_files`): `None` se `web_https` ou `web_lan_access` estão desligados. Senão
    `ensure_certificate(tls_dir(paths), local_names(...), clock.now())`: certificado autoassinado
    (chave EC P-256, validade de 825 dias, nomes alternativos = `localhost`, `127.0.0.1`, `::1`, o nome
    da máquina e os IPs locais), gravado em `<pasta de dados>/tls/storio-archiver-cert.pem` e
    `storio-archiver-key.pem` (chave com permissão só do usuário). Reaproveita o que existe; gera de novo
    se faltar arquivo, se vencer em menos de 30 dias ou se os nomes mudaram. Falha ao gerar: log ERROR
    `SVC-TLS-FAIL` e `None` (a escuta na rede **não** sobe: falha fechada). Biblioteca: `cryptography`
    (já instalada, vem com o `paramiko` e o `google-auth`; passa a ser declarada em `requirements.txt` e
    no `pyproject.toml`).

**O que só o papel local faz** (a web cobra; ver item 4): tudo do bloco "só o papel local" acima, mais
encerrar o app e baixar o .zip de suporte. O `SettingsService` **não** confere papel (não conhece a web):
quem cobra é a rota, com `require_role`. O papel de controle faz: iniciar, parar, dispensar, Processar
Logado, agendador, varrer, selecionar, ordenar, adicionar. O papel de acompanhar só lê (inclusive
exportar CSV e copiar a tabela).

#### 2.8 `services/monitor_service.py` e `services/log_service.py`

```python
# services/monitor_service.py
class MonitorService:
    def __init__(self, runtime: ServiceRuntime) -> None
    def snapshot(self) -> dict[str, Any]
    def connection(self) -> dict[str, Any]

# services/log_service.py
PAGE_SIZE = 500
class LogService:
    def __init__(self, runtime: ServiceRuntime) -> None
    def files(self) -> list[dict[str, Any]]            # [{"index", "name", "size", "modified"}], 0 = atual
    def history(self, file_index: int = 0, level: str = "", query: str = "", page: int = 1) -> dict[str, Any]
    def support_zip(self, origin: str = "") -> tuple[str, Path]   # (nome sugerido, arquivo pronto no disco)
```

**Monitor P5** (porta de `gui.py:1137-1306`). `snapshot()` lê `runtime.tracker.get_snapshot()` e devolve
tudo **mascarado**: cada texto de `current_action`, `last_commands`, `last_output` e de `history`
(`action`, `commands`, `output`) passa por `p5.journal.mask_awsock(texto, p5_user, p5_password)` e por
`runtime.redactor.redact` (PEND-52: o rastreador guarda cru; quem exibe mascara). Chaves:

| Chave | Conteúdo (texto do legado) |
|---|---|
| `action_text` | `Ação: {current_action}` (antes do primeiro comando o rastreador já diz `Ocioso (Aguardando tarefas)`) |
| `server_text` | `Servidor: {p5_ip} \| Volume: {p5_volume}` |
| `activity_text` | `Última atividade: {last_command_time} \| Status: {last_status}`; sem comando ainda, `Aguardando primeira execução de comando P5...` |
| `job_text` | com job: `Job Ativo: #{id} \| Status: {status} \| Progresso: {progress_pct}% \| Velocidade: {throughput_mb} MB/s` (o texto de `gui.py:1259`, só sem o emoji do começo); sem job: `Nenhum Job de arquivamento gravando no momento.` |
| `commands_text` | `# Comandos Tcl enviados via nsdchat ({time}):\n\n{comandos, um por linha}\n`; vazio: `# Nenhum comando executado ainda nesta sessão.\n# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.\n` |
| `commands_plain` | `commands_text` sem espaços nem quebras nas pontas: é o que o botão Copiar copia (o legado copiava a caixa inteira, com a linha `# Comandos...`, `gui.py:1233`), já mascarado |
| `output_text` | `# Resposta recebida do P5 ({time}):\n\n{last_output}\n`; vazio: `# Nenhuma saída registrada ainda.\n` |
| `history_text` | por registro: `[{time}] Ação: {action} \| Status: {OK\|FALHA}\n`, até 5 linhas `    > {comando}\n`, `    ... (+{n} comandos)\n` se houver mais, e uma linha de 70 hifens; vazio: `# Histórico vazio.\n` |
| `history_count`, `last_command_time`, `last_status`, `active_job_id` | valores do rastreador (`active_job_id` vira `""` quando não há job) |
| `fingerprint` | 12 caracteres hexadecimais do SHA-1 de `commands_text + output_text + history_text` |

**Regra de redesenho (PEND-29) e decisão do M2.** No legado a janela só redesenhava comandos, resposta e
histórico quando `last_command_time` mudava, e essa hora tem precisão de 1 s: dois lotes no mesmo segundo
deixavam a tela mostrando o primeiro (`gui.py:1270`). **No M2 a página redesenha quando `fingerprint`
muda**, isto é, pelo conteúdo. O rastreador não muda (job antigo nunca limpo e `[Simulação]` acumulado
continuam aparecendo como são). É diferença declarada só de exibição, a registrar na matriz; a cadência
continua 1 s.

`connection()` = `{"mode": "ssh" | "local", "text": <ssh_text do legado>, "last_status", "last_command_time", "action": <current_action mascarado>}`,
ex.: `{"mode": "local", "text": "Inativa (Local / AWSock)", "last_status": "OK", "last_command_time": "",
"action": "Ocioso (Aguardando tarefas)"}`. No `job_text`, `status`, `progress_pct` e `throughput_mb` saem
de `active_job_info` com os padrões do legado (`None`, `0`, `0`). `server_text` e `ssh_text` leem a
configuração na hora do retrato.

**Log.** `history` lê o `ingest.log` (`file_index=0`) ou uma cópia girada (`ingest.log.1` …), do fim para
o começo, casando cada linha com `logs.formatters.INGEST_LINE_RE`; filtra por nível exato (`""` = todos;
`TRACE` só aparece com `debug`) e por busca sem diferenciar maiúsculas nem acentos; devolve
`{"lines": [{"line", "level"}], "page", "pages", "total", "file_index", "level", "query"}` com 500 linhas
por página, as mais novas primeiro. Linha que não casa com a regex (continuação de traceback) fica colada
à anterior. `file_index` fora da lista, `level` desconhecido ou `page` fora do intervalo não levantam:
valem o arquivo atual, "todos" e a página mais próxima. `files()` nunca devolve caminho, só o nome.
`support_zip` chama `runtime.logging.flush()` e grava **em disco**, linha a linha (os três logs com as
cópias giradas podem passar de 300 MB; nada disso vai inteiro para a memória),
`<pasta de logs>/suporte/storio-archiver-suporte-AAAAMMDD-HHMMSS.zip`, apagando antes os `.zip` antigos
dessa pasta (fica só o último). Conteúdo: `ingest.log*`, `logs/storio-archiver.jsonl*`,
`logs/p5-transcricao.log*`, `configuracao.txt` (`Settings.masked()`, uma chave por linha) e `versao.txt`
(versão, sistema, Python, modo). Os arquivos de log já são gravados mascarados; mesmo assim cada linha
passa de novo por `runtime.redactor.redact` antes de entrar no zip. O `config.ini`, a chave Google, o
`.env` e a pasta `tls/` **nunca** entram. Registra `SVC-SUPPORT-ZIP`. A rota responde com
`FileResponse` (download em pedaços).

#### 2.9 `services/hub.py` — o que a web recebe

```python
@dataclass
class Services:
    runtime: ServiceRuntime
    archive: ArchiveService
    scan: Any                          # ScanService           (área B)
    settings: Any                      # SettingsService       (área C)
    monitor: Any                       # MonitorService        (área C)
    logs: Any                          # LogService            (área C)
    watch: SheetWatch
    quit: StopToken                    # pedido de encerramento do app (não é a parada do fluxo)
    listeners: list[dict[str, Any]] = field(default_factory=list)
    def snapshot(self) -> dict[str, Any]
    def warnings(self) -> dict[str, Any]
    def publish_warnings(self) -> None                 # publica "WARNINGS" (ouvinte do SheetWatch); nunca levanta
    def set_listeners(self, listeners: list[dict[str, Any]]) -> None   # as escutas que subiram de verdade
    def interactive(self, is_local: bool) -> bool      # is_local and runtime.mode == "window"
    def shutdown(self, timeout: float = 5.0) -> None
```

Retrato único (`Services.snapshot()`, o que `GET /api/state` devolve em `"app"` e o que as páginas usam):

```python
{
  "flow": archive.snapshot(),
  "scan": scan.snapshot(),
  "settings": settings.snapshot(),
  "connection": monitor.connection(),
  "warnings": {
      "pend01": True,                              # aviso fixo da Varredura
      "pend02": bool(flow["inferred_jobs"]),       # Job ID deduzido nesta execução
      "pend03": watch.read_only(),                 # True | False | None (ainda não leu)
      "config_missing": not settings["config_exists"],
  },
  "listeners": [                                   # o que `start_web` informou; [] antes de o servidor subir
      {"scheme": "http", "host": "127.0.0.1", "port": 8765, "lan": False},
      {"scheme": "https", "host": "0.0.0.0", "port": 8766, "lan": True},
  ],
}
```

O evento `WARNINGS` só sai quando o `SheetWatch` muda. Por isso, **ao vivo**, a tela liga cada aviso à
parte que o publica: PEND-03 a `warnings.pend03`; PEND-02 a `flow.inferred_jobs` (vem em todo `FLOW`);
configuração ausente a `settings.config_exists` (vem em todo `SETTINGS`). `warnings.pend02` e
`warnings.config_missing` existem para a página renderizada no servidor e para `/api/state`.

Regras:

1. `Services.snapshot()` nunca levanta: parte que falhar vira `{}` e log ERROR `SVC-SNAPSHOT-FAIL`.
2. **OAuth nunca é disparado pela rede.** A fábrica única nasce com
   `allow_interactive = (runtime.mode == "window")`. Toda ação que cria leitor de planilha recebe
   `interactive`; a web passa `services.interactive(access.is_local)`. Com `interactive=False` o serviço
   usa `factories.non_interactive()`: em `AppFactories`, `dataclasses.replace(self, allow_interactive=False)`
   (mesmo rastreador, mesmo ambiente, mesmo runtime; não é uma segunda fábrica independente). É a mudança
   mínima em `app/factories.py` (área A): um método novo, nada alterado.
3. `shutdown`: pede a parada do fluxo (`archive.request_stop("encerramento")`) e espera até `timeout` as
   threads de fluxo, varredura e inclusão; se o fluxo está no meio de um item, **não** espera o item (as
   threads são daemon; o job já enviado segue no P5, como no legado). Registra `APP-CLOSE-WITH-FLOW`
   (WARNING) quando encerra com fluxo ativo. No fim chama `settings.detach()` e solta o `RunConsole`
   do barramento. Pode ser chamado duas vezes sem erro.
4. `set_listeners` é chamado uma vez por `start_web`, com uma entrada por escuta que subiu (`port` é a
   porta **real**, depois de `pick_port`; `lan` diz se a escuta atende a rede). A página Configurações
   monta o endereço para a outra máquina com `listeners` e `settings.lan_addresses`; nunca com
   `web_port + 1` calculado na tela.

### 3. Eventos ao vivo

O contrato base continua sendo o do M0: `GET /api/events?since=<cursor>&topics=` (JSON) e
`GET /api/events/stream` (SSE por cima do mesmo cursor). O M2 só acrescenta **tipos**.

| Tópico | `type` | `data` | Quem publica |
|---|---|---|---|
| `state` | `FLOW` | `{"event": <nome>, "flow": <retrato do fluxo>}` | `ArchiveService` |
| `state` | `SCAN` | `{"event": <nome>, "scan": <retrato da varredura>}` (+ `"insert": {"success", "count", "msg"}` no `INSERT_COMPLETE`) | `ScanService` |
| `state` | `SETTINGS` | `{"settings": <retrato das configurações>}` | `SettingsService` (assinante do `ConfigStore`) |
| `state` | `WARNINGS` | `{"warnings": <os quatro avisos de 2.9>}` | `Services.publish_warnings` |
| `log` | `LOG_LINE` | `{"line", "level", "code", "area", "msg"}` (+ `"traceback"`) | `logs.handlers.EventBusHandler` (M0) |
| `tick` | `TICK` | `{"now": ISO}` | `app/heartbeat.py` (M0) |

`event` em `FLOW`: os nomes do legado (`LOG`, `START`, `START_ITEM`, `SCANNING`, `JOB_SUBMITTED`,
`JOB_PROGRESS`, `ITEM_COMPLETE`, `WAITING_SCHEDULE`, `FINISHED`) mais `STARTING`, `STOP_REQUESTED`,
`DISMISSED` e `ENDED`. Em `SCAN`: `SCAN_STARTED`, `SCAN_PROGRESS`, `SCAN_COMPLETE`, `SCAN_ERROR`,
`SCAN_ENDED`, `SELECTION`, `SORTED`, `INSERT_STARTED`, `INSERT_COMPLETE`, `NOTICE_DISMISSED`,
`INPUT_CLEARED`. Exemplo de um evento como chega ao cliente:
`{"seq": 57, "topic": "state", "type": "FLOW", "ts": 1795993207.4, "data": {"event": "JOB_PROGRESS", "flow": {...}}}`.

Regras:

1. **Todo evento de estado leva o retrato inteiro da sua parte.** Quem perde um evento não perde nada:
   o seguinte traz tudo. Por isso não existe "evento de diferença" e a ordem entre partes não importa.
2. **Só se publica quando o retrato mudou** (um `LOG` do fluxo que não troca o passo não publica nada).
   `STARTING`, `ENDED`, `STOP_REQUESTED`, `DISMISSED`, `SCAN_ENDED` e `INSERT_COMPLETE` são publicados
   sempre.
   As linhas da tabela da varredura **não** vão em evento (podem ser milhares): a página busca de novo.
3. `publish` nunca bloqueia nem levanta (garantia do `EventBus`); os serviços publicam **fora** das suas
   travas.
4. **Cliente lento** (mudança em `web/sse.py`, área D): quando a fila do cliente SSE enche, a retomada
   pelo cursor passa a **compactar**: dos eventos dos tópicos `state` e `tick`, vai só o **último de cada
   `type`**; os de `log` vão todos, na ordem. Se o que falta já saiu do buffer, vale o `reset` do M0 (o
   cliente busca `/api/state`). `GET /api/events` não compacta (devolve até 500, como hoje).
5. **`GET /api/state`** mantém as chaves do M0 (`version`, `boot_id`, `cursor`, `mode`, `role`,
   `can_control`, `language`, `now`, `debug`, `config_exists`) e ganha `"app": services.snapshot()`.
6. **Sem JavaScript** a página é renderizada com `services.snapshot()` do instante do pedido e traz o link
   «Atualizar» (classe `so-sem-js`) para a própria página. Nada de `meta refresh` (apagaria o que a
   pessoa está digitando). **Ordem da leitura em toda página:** primeiro `runtime.bus.cursor()`, depois
   `services.snapshot()` e as linhas do console; a página leva esse cursor em `data-cursor` e só mostra
   as linhas de console com `seq` menor ou igual ao dele. Assim o cliente retoma dali sem perder nem
   repetir nada (um evento que chegue no meio é reaplicado, e os retratos são inteiros).
7. **O que o JavaScript lê** (e só isto): do envelope, `seq`, `topic`, `type`, `data`; de `data`, as
   chaves `flow`, `scan`, `settings`, `warnings`, `event`, `line`, `level`, `now`; de `/api/state`,
   `cursor` e `app`; de `/api/monitor`, as chaves da tabela do item 2.8. Dentro dos retratos ele não conhece chave nenhuma por nome: aplica os caminhos
   escritos nos atributos `data-*` do HTML (item 7.1), que são as chaves dos retratos do item 2. Trocar
   uma chave de retrato é mudança de contrato.
8. Em um lote (o cliente junta 100 ms), só o **último** `FLOW`, `SCAN`, `SETTINGS` e `WARNINGS` é
   aplicado; as linhas de log entram todas. **Console e início novo:** quando `flow.run_no` de um `FLOW`
   é diferente do que a página conhece, o console é limpo e, daquele lote, só entram as linhas de log com
   `seq` **maior** que o desse `FLOW` (as anteriores eram da execução passada).
9. Depois de um `reset` (cursor de outra execução ou fora do buffer), o cliente busca `/api/state`, aplica
   `app` e segue do `cursor` novo; o console é limpo (M0). Se o `boot_id` mudou (o app foi reaberto), a
   página é recarregada: os formulários antigos têm tokens que não valem mais.

### 4. Rotas

Todas as rotas declaram o papel com `Depends(require_role(...))` (ou `dependencies=[Depends(...)]`),
**sem exceção**: é assim que o teste de segurança descobre o papel mínimo de cada uma. Papéis:
`view` = `remote_view`, `control` = `remote_control`, `local`.

**Página inicial.** `GET /` passa a mostrar a **Gravação** (a mesma página de `/gravacao`; o menu aponta
para `/gravacao`). Porquê: a primeira aba do legado era a Gravação, e manter `/` respondendo 200 preserva
a entrada pelo token, a ficha da instância e os testes do M0. A página "Início" do M0 sai; o bloco "Este
aparelho" vai para Configurações.

**Ordem das conferências em um POST:** guardião do M0 (Host, rede, sessão, `Origin`, `csrf_token`) →
papel → **token de uso único** → serviço → mensagem de retorno → resposta.

**Token de uso único** (`web/forms.py`, área D):

```python
FORM_FIELD = "form_token"
class FormTokens:
    def __init__(self, clock: ClockLike, ttl: float = 43200.0, per_session: int = 4096) -> None
    def issue(self, session_id: str) -> str                         # "<aleatório>.<assinatura>"; NÃO guarda nada
    def consume(self, session_id: str, token: str | None) -> bool   # True só na primeira vez
class Flashes:
    def push(self, session_id: str, level: str, text: str, title: str = "") -> None
    def pop_all(self, session_id: str) -> list[dict[str, str]]      # [{"level", "title", "text"}]
```

- Cada `<form method="post">` de ação leva **dois** campos escondidos: `csrf_token` (o da sessão, M0) e
  `form_token` (um por formulário renderizado, `{{ token_unico() }}`).
- **O servidor guarda os tokens gastos, não os emitidos.** `issue` devolve um valor aleatório mais a
  assinatura HMAC-SHA256 dele com a sessão (chave sorteada em `create_app`, só em memória). `consume`
  confere a assinatura, a sessão e se o valor ainda não está na lista de **gastos** daquela sessão (até
  4.096, por 12 h, o prazo máximo de uma sessão de rede). Porquê: uma página pode ser renderizada
  centenas de vezes (várias abas, recarga a cada mudança da varredura); se o limite fosse de tokens
  emitidos, o «Parar» de uma aba aberta há mais tempo deixaria de funcionar em silêncio.
- A rota chama `consume`; se devolver falso (recarregou a página do POST, clicou duas vezes, voltou no
  histórico, token ausente, de outra sessão ou adulterado), **nenhuma ação é feita** e a resposta é `303`
  para a página, com a mensagem «Esse pedido já tinha sido enviado. A página mostra como ficou.» O token
  é gasto mesmo quando a ação é recusada (`busy`, `invalid`...). O `form_token` não é barreira de
  segurança (essa é o `csrf_token`); é só o "não repetir".
- `POST /entrar`, `/sair` e `/idioma` (M0) **não** usam `form_token`: repetir qualquer um deles não muda
  nada.
- Mensagens de retorno ficam na sessão (memória, no máximo 20 por sessão) e saem na próxima página
  renderizada para aquela sessão (`role="alert"` só para erro). Níveis: `ok`, `info`, `atencao`, `erro`.
  Texto e título são escritos pela rota com `N_()` e traduzidos na hora de mostrar.

**Respostas das ações** (todas as rotas POST da tabela):

| Resultado do serviço | Resposta |
|---|---|
| aceito (`started`, `saved`, `ok`, `stopping`, `already_stopping`, `dismissed`…) | `303` para a página (PRG) + mensagem de retorno |
| nada a fazer (`unchanged`, `nothing`, `idle`) | `303` para a página, sem mensagem |
| recusado por valor (`empty`, `invalid`, `invalid_mode`, `none_selected`) | `303` para a página + mensagem (nível `atencao`) |
| sem `config.ini` (`no_config`) | `303` para a página + «Configuração não encontrada» / «Coloque o config.ini na pasta de dados ou importe do Bufalos em Configurações.» (nível `atencao`) |
| gravou só na memória (`write_failed`) | `303` para a página + mensagem do item 2.7 (nível `atencao`) |
| precisa confirmar | `303` para a página de confirmação |
| **ocupado ou lista vencida** (`busy`, `stale`) | **`409`** com a própria página renderizada no estado atual e a mensagem; com `Accept: application/json`, `409` com `{"code": <código>, "app": <retrato>}` |
| token de uso único já gasto | `303` para a página + mensagem (nível `info`) |
| papel insuficiente | `403` (página de erro do M0); sem sessão, `303 /entrar` (ou `401` em `/api/`) |

Toda ação aceita ou recusada registra `WEB-ACTION` (INFO): `acao=<rota> papel=<papel> cliente=<ip>
resultado=<código>` (nunca o conteúdo dos campos: nem senha, nem pastas). `origin` entregue ao serviço:
`"janela"` para o papel local, `"rede <ip>"` no resto. `interactive` entregue ao serviço:
`services.interactive(acesso.is_local)`. Campo de formulário com valor fora do esperado (número que não
é número, `acao` desconhecida) responde `400` com a página de erro do M0, sem chamar o serviço.

**Mensagens de retorno das ações** (texto exato; a área D não inventa outras para estes códigos). As da
varredura estão no item 7.3 e as da senha na regra 3.

| Ação e código | Nível | Mensagem |
|---|---|---|
| iniciar, `started` | `ok` | «Gravação iniciada.» (`modo=dryrun`: «Simulação iniciada.») |
| iniciar, `busy` (409) | `atencao` | «Já existe uma gravação em andamento.» |
| iniciar, `invalid_mode` | `atencao` | «Modo de gravação desconhecido.» |
| parar, `stopping` / `already_stopping` | `info` | o `flow.stop_text` do retrato («Vai parar depois deste item.» ou «Parando no próximo ponto seguro...») |
| dispensar (`dismissed`, `ok`) | — | sem mensagem |
| Processar Logado, agendador, interface, debug, rede, HTTPS, nível de log: `saved` | `ok` | «Configuração salva.» (rede e HTTPS acrescentam «Vale na próxima abertura.») |
| os mesmos, `invalid` | `atencao` | agendador: «Horário inválido. Use HH:MM, de 00:00 a 23:59.»; rede: «Crie uma senha antes de ligar o acesso pela rede.»; nível de log: «Nível de log não aceito.»; demais: «Valor não aceito.» |
| varredura, `started` | — | sem mensagem (a página já mostra o progresso) |
| varredura ou inclusão, `busy` (409) | `atencao` | «Já existe uma varredura ou inclusão em andamento.» |
| seleção, ordenação ou inclusão, `stale` (409) | `atencao` | «A lista mudou depois que esta página foi aberta. Confira e tente de novo.» |
| inclusão, `started` | `info` | «Inclusão iniciada.» |
| abrir pasta, `ok` | — | sem mensagem; falha (`invalid`): «Não foi possível abrir a pasta de dados.» (`atencao`) |
| importar, `imported` | `ok` | «Configuração importada. Feche e abra o Storio-Archiver para tudo valer.» + a lista `copied` |
| importar, `exists` | `atencao` | «Já existe um config.ini na pasta de dados. Nada foi importado.» |
| importar, `not_found` | `atencao` | «Não achei um config.ini nesse lugar.» |
| importar, `failed` | `erro` | «A importação parou no meio.» + `detail` (rota só local) |
| importar com fluxo ou varredura em curso (409) | `atencao` | «Espere a gravação e a varredura terminarem para importar.» |

`open_data_folder` devolve `"ok"` quando abriu e `"invalid"` quando falhou (não grava nada, por isso
nunca `saved` nem `no_config`).

**Páginas e leituras (GET)**

| Caminho | Papel | Resposta | Observação |
|---|---|---|---|
| `/` e `/gravacao` | view | página Gravação | |
| `/gravacao/confirmar?modo=live&inicio=&fim=&ativo=` | control | confirmação da gravação real (sem JS) | repete `inicio`, `fim` e `ativo` (os da query, validados como texto curto) em campos escondidos; com `flow.busy`, `303 /gravacao` |
| `/varredura` | view | página Varredura | `?pagina=N` (500 linhas por página) |
| `/varredura/confirmar-inclusao` | control | confirmação da inclusão (sem JS) | mostra a quantidade e leva o `rev` |
| `/varredura/exportar.csv` | view | `200 text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="varredura_storio_AAAAMMDD_HHMMSS.csv"` | sem resultado: `303 /varredura` + aviso; erro: `303` + «Erro na exportação» |
| `/varredura/tabela.tsv` | view | `200 text/plain; charset=utf-8` com o texto tabulado | sem resultado: `404` |
| `/varredura/copiar` | view | página com o texto tabulado em `<textarea readonly>` para Ctrl+C | o caminho sem JS e pela rede em HTTP |
| `/monitor` | view | página Monitor P5 | `404` com `debug` desligado |
| `/api/monitor` | view | JSON de `MonitorService.snapshot()` | `404` com `debug` desligado |
| `/log` | view | página Log; `?arquivo=&nivel=&busca=&pagina=` | |
| `/log/suporte.zip` | local | `200 application/zip`, anexo (`FileResponse` do arquivo que `logs.support_zip` gravou) | |
| `/configuracoes` | view | página Configurações | quem não é local vê os valores em leitura, sem formulário e sem os caminhos de pasta |
| `/ajuda` | view | página Ajuda | |
| `/encerrar` | local | confirmação de encerramento (é também a página que a janela mostra quando a pessoa tenta fechá-la com gravação em andamento) | `404` fora do modo janela |
| `/encerrado` | local | página «O Storio-Archiver foi encerrado.» | destino do `303` de `POST /encerrar` |
| `/entrar`, `/health`, `/static/...` | público | M0 | |
| `/api/state`, `/api/events`, `/api/events/stream` | view | M0 (+ `"app"` em `/api/state`) | |

**Ações (POST; todas com `csrf_token` + `form_token`)**

| Caminho | Papel | Campos | Serviço | Volta para |
|---|---|---|---|---|
| `/gravacao/iniciar` | control | `modo` (`live` \| `dryrun`), `confirmado`, `ciente_somente_leitura`, `inicio`, `fim`, `ativo` (a caixa do agendador) | `settings.save_times_on_start(ativo, inicio, fim)` (só quando o início vai mesmo ser pedido: depois da confirmação) e `archive.start(modo, origin=..., interactive=..., confirm_read_only=...)` | `/gravacao`; `409` se `busy` |
| `/gravacao/parar` | control | — | `archive.request_stop` | `/gravacao` |
| `/gravacao/dispensar` | control | — | `archive.dismiss_result` | `/gravacao` |
| `/gravacao/processar-logado` | control | `ativo` (caixa) | `settings.set_processar_logado` | `/gravacao` |
| `/gravacao/agendador` | control | `acao` (`alternar` \| `salvar`; ausente vale `salvar`), `ativo` (caixa), `inicio`, `fim` | `alternar`: `settings.set_scheduler_enabled(ativo)`. `salvar`: se `ativo` difere de `settings.scheduler_enabled`, `settings.set_scheduler_enabled(ativo)`; depois `settings.save_scheduler(ativo, inicio, fim)` | `/gravacao` |
| `/varredura/escanear` | control | `pastas` (texto, até 1 MB: o limite de corpo do M0), `subpastas` (caixa) | `scan.start(pastas, subpastas, origin=..., interactive=...)` | `/varredura`; `409` se `busy` |
| `/varredura/limpar` | control | — | `scan.clear_input` | `/varredura` |
| `/varredura/selecao` | control | `acao` (`alternar` \| `nao_logadas` \| `nao_cadastradas` \| `todas` \| `nenhuma`), `indice`, `rev`, `pagina` | `scan.toggle` / `scan.select` | `/varredura?pagina=`; `409` se `busy` ou `stale` |
| `/varredura/ordenar` | control | `coluna` | `scan.sort` | `/varredura`; `409` se `busy` |
| `/varredura/adicionar` | control | `rev`, `confirmado` | `scan.insert_selected(rev, origin=..., interactive=...)` | `/varredura`; `409` se `busy` ou `stale` |
| `/varredura/dispensar` | control | — | `scan.dismiss_notice` | `/varredura` |
| `/configuracoes/interface` | local | `idioma`, `tamanho` | `settings.set_language`, `settings.set_ui_scale` | `/configuracoes` |
| `/configuracoes/debug` | local | `ativo` | `settings.set_debug` | `/configuracoes` |
| `/configuracoes/rede` | local | `acesso`, `controle` | `settings.set_lan` | `/configuracoes` |
| `/configuracoes/senha` | local | `acao` (`salvar` \| `remover`), `nova`, `repetir` | `settings.set_password_hash` / `clear_password` | `/configuracoes` |
| `/configuracoes/https` | local | `ativo` | `settings.set_https` | `/configuracoes` |
| `/configuracoes/log` | local | `destino`, `nivel`, `guardar` | `settings.set_log_level` | página de origem (`next` seguro: `/configuracoes` ou `/log`) |
| `/configuracoes/abrir-pasta` | local | — | `settings.open_data_folder` | `/configuracoes` |
| `/configuracoes/importar` | local | `origem` | `settings.import_from_bufalos`; antes, se `archive.is_running()` ou `scan.is_busy()`, `409` sem chamar | `/configuracoes` |
| `/encerrar` | local | `confirmado` | `services.quit.request("encerrar pela tela")` | `303 /encerrado`; `404` fora do modo janela |
| `/sair`, `/idioma`, `/entrar` | M0 | M0 (só `csrf_token`) | — | M0 |

Regras das ações:

1. **Gravação real pede confirmação sempre** (`gui.py:912-919`): `modo=live` sem `confirmado=1` →
   `303 /gravacao/confirmar?modo=live&inicio=…&fim=…&ativo=…` (os três campos recebidos, codificados na
   query), sem gravar horário e sem chamar o serviço. Com `confirmado=1`, a rota passa
   `confirm_read_only = (ciente_somente_leitura == "1")`; se o serviço devolver `confirm_read_only`
   (PEND-03), a resposta é `303` para a mesma página de confirmação, que então mostra o aviso vermelho e
   a caixa obrigatória `ciente_somente_leitura` (a página decide por `warnings.pend03`). `modo=dryrun` não
   pede confirmação e só existe com `debug` ligado (sem ele, `400`: o botão do legado nem aparecia).
   `modo=dryrun_sheet` e qualquer outro: `400`. O início pela tela nunca passa `ignore_schedule`.
2. **Adicionar na planilha pede confirmação sempre** (`gui.py:749-755`): sem `confirmado=1` →
   `303 /varredura/confirmar-inclusao`. A confirmação carrega o `rev`; se a seleção mudou entre confirmar
   e enviar, o serviço devolve `stale` e nada é incluído. É assim que "a lista confirmada no diálogo" é a
   que vai para a planilha.
3. **Senha** (rota, não serviço): `nova` com 8 a 1024 caracteres e igual a `repetir`
   (`web.security.validate_new_password`, que devolve um código); a rota gera o hash com
   `web.security.hash_password` e entrega **só o hash** ao serviço. A senha nunca vai para log, mensagem
   de retorno ou retrato. Mensagens (da rota): `short` → «A senha precisa ter pelo menos 8 caracteres.»;
   `long` → «A senha pode ter no máximo 1024 caracteres.»; `mismatch` → «As duas senhas não são
   iguais.»; aceito → «Senha criada.» ou «Senha trocada. Quem estava conectado pela rede precisa entrar
   de novo.»; `acao=remover` → «Senha removida. Ninguém entra pela rede sem senha.»
4. **Exportar CSV** é GET (não muda estado; a linha `[VARREDURA] ...` vai para o log). **Na janela**
   (pywebview) o download abre o "salvar como" do sistema: `app/desktop.py` já liga
   `ALLOW_DOWNLOADS`. No navegador é download comum. O diálogo «Exportação concluída» do legado não
   existe mais: o próprio navegador mostra o arquivo salvo; a linha do log usa o **nome sugerido** como
   destino (o servidor não sabe a pasta escolhida). Diferença declarada, a registrar na matriz.
5. **Copiar como tabela** (com JS): busca `/varredura/tabela.tsv` e copia; se a área de transferência não
   estiver disponível (rede em HTTP), abre `/varredura/copiar`. O legado copiava junto com a exportação;
   agora são dois botões, como no plano.
6. **Encerrar** só existe no modo janela e para o papel local. `GET /encerrar` é sempre a página de
   confirmação; `POST /encerrar` sem `confirmado=1` → `303 /encerrar`; com ele, pede o encerramento
   (`services.quit`) e responde `303 /encerrado`. Ninguém encerra o app pela rede; no `--server` o
   encerramento é Ctrl+C (as duas rotas respondem `404`).
7. As rotas de **exportação para suporte, senha, rede, HTTPS, debug, níveis de log, abrir pasta, importar
   e encerrar** respondem `403` a qualquer papel que não seja o local, mesmo com o controle liberado.
8. **Redirecionamento só para caminho fixo.** Toda resposta `303` desta seção vai para um caminho
   escrito na rota. Os dois únicos valores que vêm do formulário são `pagina` (inteiro; fora do intervalo
   vira a página mais próxima) e o `next` de `/configuracoes/log`, que só aceita exatamente
   `/configuracoes` ou `/log` (qualquer outro valor vira `/configuracoes`). Nada de `safe_next` aqui.
9. **Mensagem para quem vem da rede não leva caminho de arquivo nem texto de exceção**: as mensagens de
   retorno das ações de controle são textos fixos desta seção mais os textos de estado do legado. As
   únicas mensagens com detalhe (`detail` da importação, falha ao abrir a pasta) são de rotas só locais.
   A exceção é «Erro na exportação», que mostra `str(e)` de uma falha ao **montar** o CSV em memória
   (não há caminho: nada é gravado no servidor).

### 5. Segurança do acesso pela rede

**O que o M0 já tem** (conferido no código, não mexer no comportamento):

| Peça | Onde |
|---|---|
| Três papéis e `require_role`; papel de rede calculado **a cada requisição** (rede ligada, controle liberado, senha atual) | `web/security.py`, `web/middleware.py::session_role` |
| Nega por padrão: sem sessão, página → `303 /entrar`, API → `401`; quem não é loopback com a rede desligada → `403` | `web/middleware.py::deny` |
| Checagem de `Host` (loopback ou o IP do socket), de `Origin`/`Referer` e CSRF por sessão em todo POST (campo ou cabeçalho `X-CSRF-Token`); corpo limitado a 1 MB | `web/middleware.py`, `web/security.py` |
| Sessão em memória com expiração por inatividade e absoluta: anônima 2 h / 12 h, rede 30 min / 12 h, local 7 dias / 30 dias; teto de 512 sessões | `web/sessions.py::LIMITS` |
| Cookie `HttpOnly`, `SameSite=Strict`, `Secure` quando a conexão é HTTPS, com a porta no nome | `web/routes/auth.py` |
| Entrada local por token de uso da abertura (só loopback); entrada por senha com `scrypt` e limite de tentativas com espera crescente | `web/routes/auth.py`, `web/throttle.py` |
| Trocar ou apagar a senha, desligar a rede ou vencer a sessão derruba a sessão e fecha o SSE aberto | `web/middleware.py::live_role`, `web/routes/api.py::StreamAccess` |
| Cabeçalhos de segurança e CSP em toda resposta; token local fora do log | `web/security.py`, `web/server.py` |
| Aviso de senha sem criptografia na página de entrada | `web/templates/entrar.html` |

**O que falta e entra no M2**

1. **Criar, trocar e remover a senha pela tela local** (`/configuracoes/senha`, papel local; item 4,
   regra 3). `web/security.py` ganha (área C):

   ```python
   PASSWORD_MIN_CHARS = 8
   def validate_new_password(password: str, repeat: str) -> str   # "" se serve; "short" | "long" | "mismatch"
   def guard_of(route: object) -> str | None       # papel mínimo declarado pela rota (APIRoute), ou None
   ```

   `validate_new_password` devolve **código**, não texto: a área C não cria texto de tela (o catálogo de
   traduções é da área D). Ordem: `short` (menos de 8), `long` (mais de `PASSWORD_MAX_CHARS`),
   `mismatch`. `guard_of` recebe a rota do FastAPI (o objeto de `app.routes`; quem chama achata os
   roteadores incluídos pelo atributo `original_router`, como `web.server.iter_routes` faz, porque
   `iter_routes` só devolve caminho e métodos), percorre `route.dependant.dependencies` (cobre `Depends(require_role(...))`
   nos parâmetros **e** em `dependencies=[...]`) e devolve o `minimum` do primeiro `RoleGuard`; rota sem
   `dependant` (o `Mount` de `/static`) devolve `None`. É o que o teste de papéis usa.
2. **Sessão expirada com aviso** (`web/middleware.py`, área C): pedido de página que **traz o cookie de
   sessão** mas a sessão não existe mais, ou existe e perdeu o papel (senha trocada, prazo vencido) →
   `303 /entrar?expirou=1` (hoje vai para `/entrar` sem dizer nada); em `/api/`, `401` com
   `{"detail": "Entre para continuar.", "expired": true}`. Sem cookie nenhum continua como no M0
   (`303 /entrar`, e `401` sem `expired`). O JavaScript do M0 já leva para `/entrar` ao receber `401`; a
   área D passa a levar para `/entrar?expirou=1` quando vier `expired`. O teste do M0
   `test_toda_rota_sem_sessao_e_negada` continua valendo como está (ele não manda cookie).
3. **Somente acompanhar × controle.** Toda ação que muda algo declara `control` ou `local` (tabela do
   item 4). Nas páginas, quem não pode controlar **não recebe os formulários** (não é só desabilitar): vê
   a etiqueta «Somente acompanhar» e os estados. O teste garante que um POST forjado recebe `403`.
4. **HTTPS opcional, só para a rede.** A janela e o navegador desta máquina continuam em
   `http://127.0.0.1` (o loopback não sai do computador, e o WebView não aceita certificado
   autoassinado). Com `web_lan_access` e `web_https` ligados sobem **duas escutas** sobre o mesmo runtime:

   | Configuração | Escuta 1 | Escuta 2 |
   |---|---|---|
   | rede desligada | `127.0.0.1:<web_port>` HTTP | — |
   | rede ligada, HTTPS desligado | `0.0.0.0:<web_port>` HTTP (como no M0) | — |
   | rede ligada, HTTPS ligado | `127.0.0.1:<web_port>` HTTP | `0.0.0.0:<web_port + 1>` **HTTPS** |

   Cada escuta é um `create_app(runtime)` próprio (sessões, tokens de formulário e mensagens de retorno
   separados; os serviços são os mesmos, em `runtime.services`). Com HTTPS ligado **não existe** HTTP na
   rede. Quem está nesta máquina também pode abrir `https://127.0.0.1:<porta + 1>` (entra como loopback).
   A porta `web_port + 1` passa por `pick_port`: se estiver ocupada, a escuta sobe em outra, e é a porta
   **real** que vai para `services.set_listeners` e para a tela. Certificado e chave: item 2.7,
   regra 11 (`<pasta de dados>/tls/`). `web/server.py` (área D):

   ```python
   def run_server(runtime: RuntimeLike, host: str, port: int, tls: TlsLike | None = None) -> ServerHandle
   class TlsLike(Protocol):        # services.tls.TlsFiles atende
       certfile: Path
       keyfile: Path
   ```

   Com `tls`, o uvicorn recebe `ssl_certfile` e `ssl_keyfile` e `ServerHandle.url` passa a
   `https://127.0.0.1:<porta>`. A página Configurações mostra o endereço da rede e a impressão digital
   (SHA-256) do certificado, para a pessoa conferir no aviso do navegador da outra máquina.
5. **Avisos de senha em texto claro.** (a) `/entrar` já avisa (M0); (b) Configurações, bloco Rede: com a
   rede ligada e o HTTPS desligado, aviso de atenção fixo «Sem HTTPS, a senha e o que aparece na tela
   trafegam sem criptografia na rede local.»; com "permitir controle" ligado e HTTPS desligado, o mesmo
   aviso em vermelho recomendando ligar o HTTPS; (c) toda página aberta por quem não é loopback em HTTP
   leva a faixa «Conexão sem criptografia» no topo.
6. **Ninguém dispara OAuth pela rede** (2.9, regra 2) e **ninguém encerra o app pela rede** (item 4,
   regra 6). Porta, rede, senha e HTTPS só mudam pelo papel local; a porta continua sendo editada no
   `config.ini` (a tela só mostra).
7. **Teste que percorre todas as rotas** (área C, `tests/web/test_web_papeis.py`), genérico: para cada
   `(caminho, método)` de `iter_routes(app.routes)`:
   - rota sem `guard_of` precisa estar em `{"/health", "/entrar", "/static"}`; senão, falha
     ("rota sem papel declarado");
   - **sem sessão:** página → `303` para `/entrar`; `/api/` → `401`; nunca conteúdo;
   - **com cada papel** (`remote_view`, `remote_control`, `local`), GET e POST (com `Origin` e
     `csrf_token` válidos; sem `form_token` a resposta é o `303` do token gasto, que também serve): papel
     abaixo do mínimo → `403`; papel suficiente → qualquer coisa **menos** `401`, `403` e `5xx` (pode ser
     `200`, `303`, `404` do `debug`, `409`, `400`). Por isso nenhuma rota usa `403` para outra coisa que
     não seja papel, origem ou CSRF, e **toda rota POST tem padrão em todos os campos** (um campo
     ausente nunca vira erro antes da conferência do `form_token`);
   - **rede desligada:** todo pedido de fora do loopback → `403`, inclusive com cookie válido;
   - POST sem `csrf_token` → `403`; com `Origin` de outro site → `403`.
   Cuidados do teste (para ele não travar nem se sabotar): cada par (rota, papel) usa **cliente e sessão
   novos** (o `POST /sair` encerra a sessão); as rotas públicas (`/health`, `/entrar`, `/static`) só
   entram na conferência "tem ou não tem papel declarado"; `GET /api/events/stream` com papel suficiente
   **não é chamado** pelo `TestClient` (a resposta é um fluxo sem fim): para ele basta `guard_of` e o
   `401` sem sessão. O papel local só existe no loopback: `remote_*` é testado pelo cliente de rede
   (`lan_client`) com a rede ligada.
   O teste não tem lista de rotas: uma rota nova entra sozinha. Ele usa `make_runtime` de
   `tests/web/apoio_web.py` (área D). **Enquanto as áreas trabalham em paralelo ele só enxerga as rotas
   que já existem**; a área C o desenvolve contra as rotas do M0 mais duas rotas de teste (como
   `lan_app` em `test_web_seguranca.py`), e a cobertura das rotas novas fecha na integração.

### 6. `core/awake.py`, encerramento, início automático e montagem

#### 6.1 `core/awake.py` (área C)

```python
class AwakeBackend(Protocol):
    def start(self, reason: str) -> bool: ...     # True se conseguiu impedir a suspensão
    def stop(self) -> None: ...

class NullBackend:                                # Linux e qualquer sistema sem suporte: não faz nada
class WindowsBackend:
    def __init__(self, kernel32: Any = None) -> None      # None = ctypes.windll.kernel32, pego só em start()
    # start: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED); stop: SetThreadExecutionState(ES_CONTINUOUS)
class MacBackend:
    def __init__(self, popen: Callable[..., Any] = subprocess.Popen, pid: int | None = None) -> None
    # start: popen(["/usr/bin/caffeinate", "-i", "-w", str(pid)]); stop: terminate() do processo filho

def default_backend(platform: str = sys.platform) -> AwakeBackend

class AwakeGuard:
    def __init__(self, backend: AwakeBackend | None = None) -> None     # None = default_backend()
    def acquire(self, reason: str) -> bool        # nunca levanta; falha devolve False
    def release(self) -> None                     # nunca levanta; sem acquire antes, não faz nada
    @property
    def active(self) -> bool
```

Garantias: só biblioteca padrão; **importar não faz nada** (`ctypes.windll` e `subprocess` só são tocados
dentro de `start`); `acquire` e `release` são chamados **na mesma thread** (no Windows o estado vale para
a thread que chamou; por isso é a thread do fluxo que pede e devolve); só a suspensão do sistema é
impedida, a tela pode apagar; `-w <pid>` faz o `caffeinate` morrer junto com o app. **Teste sem o
sistema:** `WindowsBackend(kernel32=<dublê que anota as chamadas>)`, `MacBackend(popen=<dublê>)`,
`default_backend("win32" | "darwin" | "linux")` e `AwakeGuard(<dublê que levanta>)`.

#### 6.2 `app/` (área A)

```python
# app/bootstrap.py
@dataclass
class Runtime:
    ...                               # os campos de hoje, na mesma ordem
    services: Any = None              # services.hub.Services, posto por app/wiring.py (último campo)

# app/factories.py  (um método novo; nada mais muda)
class AppFactories:
    def non_interactive(self) -> AppFactories       # dataclasses.replace(self, allow_interactive=False)

# app/wiring.py  (novo)
def build_services(runtime: Runtime, factories: FactoriesLike | None = None,
                   awake: AwakeLike | None = None) -> Services

# app/desktop.py
def open_window(url: str, title: str, on_closing: Callable[[], bool],
                quit: StopToken | None = None, confirm_url: str = "") -> None
class CloseGuard:
    def __init__(self, services: Services) -> None
    def __call__(self) -> bool                      # True = pode fechar agora

# app/interface.py  (novo: sai de app/cli.py, que passaria de 320 linhas)
Emit = Callable[[str], None]
def run_interface(args: argparse.Namespace, raw: list[str], emit: Emit) -> int
def start_web(runtime: Runtime, port: int | None) -> list[ServerHandle]     # a 1ª é sempre a local, em HTTP
def local_url(runtime: Runtime, handle: ServerHandle) -> str
def serve(runtime: Runtime, handles: list[ServerHandle], no_browser: bool, emit: Emit) -> int
def wait_for_interrupt(quit: StopToken | None = None) -> int
def attach_to_running(lock: InstanceLock, mode: str, no_browser: bool, emit: Emit) -> int

# app/cli.py  (fica com os argumentos, o terminal e o despacho)
def run_interface(args: argparse.Namespace, raw: list[str]) -> int   # só chama interface.run_interface(args, raw, emit)
```

`app/cli.py` hoje tem 279 linhas; com as três escutas, o início automático e o encerramento ele passaria
do limite. Por isso `run_interface`, `start_web`, `local_url`, `serve`, `always_close`, `SignalStop`,
`wait_for_interrupt` e `attach_to_running` **mudam** para `app/interface.py`. A regra "nenhum `print` fora
de `app/cli.py`" continua valendo: `interface.py` escreve no terminal só pela função `emit` que recebe.
`cli.run_interface(args, raw)` continua existindo com a mesma assinatura (um teste golden a usa).
Regras da mudança, para nada do M1 quebrar:

- `interface.py` **não importa** `cli.py` (seria import circular). As constantes `APP_TITLE`, `EXIT_OK`,
  `EXIT_ERROR` e `EXIT_BUSY` passam a ser definidas em `interface.py` e `cli.py` as importa de lá (os
  nomes `cli.APP_TITLE`, `cli.EXIT_*` continuam existindo).
- Continuam sendo atributos de `app/cli.py`, porque os testes golden os trocam por `monkeypatch`:
  `build_runtime` (usado por `run_terminal`) e `run_interface`. `cli.main` chama `run_interface` e
  `run_terminal` pelo nome global do módulo, como hoje (é assim que a troca vale).
- `interface.run_interface` usa o `build_runtime`, o `build_services` e o `open_window` importados em
  `interface.py`: os testes da área A trocam esses nomes **em `interface`**.
- `tests/unit/test_app_cli_modes.py` troca hoje `cli.start_web`, que deixa de existir: a área A muda essa
  linha para `interface.start_web` (é um dos `test_app*.py` que ela pode ajustar). Os arquivos de
  `tests/golden/` não são tocados.

`app/wiring.py` é o **único** lugar que conhece as classes das quatro áreas. Conteúdo final (a área A
escreve assim, com os imports das áreas B e C **dentro** da função, para o módulo importar antes de elas
entregarem; o integrador sobe os imports para o topo no fim):

```python
def build_services(runtime, factories=None, awake=None):
    from storio_archiver.core.awake import AwakeGuard                       # área C
    from storio_archiver.services.log_service import LogService            # área C
    from storio_archiver.services.monitor_service import MonitorService    # área C
    from storio_archiver.services.scan_service import ScanService          # área B
    from storio_archiver.services.settings_service import SettingsService  # área C
    made = factories if factories is not None else build_factories(
        runtime, allow_interactive=runtime.mode == "window")      # a ÚNICA AppFactories da execução
    watch = SheetWatch(runtime.clock)
    console = RunConsole(runtime.bus)
    console.attach()
    archive = ArchiveService(runtime, made, awake if awake is not None else AwakeGuard(), console, watch)
    settings = SettingsService(runtime)
    services = Services(runtime=runtime, archive=archive, scan=ScanService(runtime, made, watch),
                        settings=settings, monitor=MonitorService(runtime), logs=LogService(runtime),
                        watch=watch, quit=StopToken())
    watch.set_listener(services.publish_warnings)
    settings.attach()
    runtime.services = services
    return services
```

Enquanto as áreas B e C não entregam, `build_services` não roda (o import falha). Por isso os testes da
área A **não chamam o `build_services` de verdade**: `Services` é testado com dublês das outras partes, e
`run_interface` com `build_services` trocado por um dublê (`monkeypatch`). A montagem real é conferida
pelo integrador (`tests/integracao/test_m2_retratos.py::test_montagem_real_usa_as_classes_das_quatro_areas` e o app real de `tests/integracao/test_m2_ponta_a_ponta.py`).

`run_interface` (ordem obrigatória): trava de instância → `build_runtime` → dentro do `try`:
`build_services(runtime)` → `start_web` → `runtime.services.set_listeners(...)` → ficha da instância (com
a escuta local) → `heartbeat.start()` → **`runtime.services.archive.auto_start()`** (uma vez; o serviço
confere `config.ini` e agendador) → `serve`. No `finally`: para cada escuta `handle.stop()`,
`runtime.services.shutdown()` (se os serviços chegaram a existir), solta a trava, `shutdown_runtime`.
Vale igual para a janela e para o `--server`. `--cli`, `--scan` e `--selftest` **não** chamam
`auto_start` (garantia 6 do plano). Abrir uma página, uma segunda janela (`attach_to_running`) ou outra
aba nunca inicia nada.

`start_web` segue a tabela do item 5 (ponto 4): sem rede, uma escuta local; com rede e sem HTTPS, uma
escuta em `0.0.0.0` (como hoje); com rede e HTTPS, a local em HTTP (`127.0.0.1`) mais a de rede com
`run_server(runtime, "0.0.0.0", pick_port(web_port + 1, "0.0.0.0"), tls=tls)`, onde
`tls = runtime.services.settings.tls_files()` (se vier `None`, só a local sobe e fica o erro no log: a
rede fica sem acesso, nunca em HTTP por engano). A opção `--port` vale para a escuta local e desloca a de
HTTPS junto (`porta + 1`). A porta de cada escuta passa por `pick_port`. Depois de subir, `start_web`
chama `runtime.services.set_listeners([{"scheme", "host", "port", "lan"}, ...])` com as portas reais.

**Encerramento com confirmação, sem diálogo nativo.** A confirmação é a página `/encerrar` (a mesma com
e sem JavaScript). Porquê: o manipulador de fechamento do pywebview roda na thread da interface, e pedir
um diálogo nativo de dentro dele pode travar a janela (no Mac o diálogo é agendado para a mesma thread
que ficaria esperando por ele); uma página não depende disso e é testável sem o pywebview. O pywebview
não está instalado no ambiente de desenvolvimento: `load_url` e `destroy` chamados de outra thread e o
retorno `False` do `closing` ficam para a homologação na janela real (Windows e Mac).

- `CloseGuard.__call__()` (o `on_closing` da janela): `services.quit.requested` (o encerramento veio da
  rota, já confirmado) → `True`; não há fluxo (`not services.archive.is_running()`) → `True`; senão →
  `False`, e registra `APP-CLOSE-ASKED` (INFO).
- `open_window`: liga ao evento `closing` um objeto sem parâmetros que chama `on_closing()`; se vier
  `False` e houver `confirm_url`, manda a janela para `confirm_url` (`window.load_url`, a partir de uma
  thread curta, para o manipulador voltar na hora) e devolve `False` (a janela fica aberta, mostrando
  «Encerrar o Storio-Archiver?»). Com `quit`, sobe a thread `storio-janela` que espera `quit.wait(0.5)`
  em laço e, quando o pedido chega, espera 0,3 s (a resposta do `POST` sair) e chama `window.destroy()`;
  o `closing` dispara de novo, `CloseGuard` vê `quit.requested` e deixa fechar. É assim que
  `POST /encerrar` fecha a janela.
- `serve`, no modo janela: `open_window(url, APP_TITLE, CloseGuard(runtime.services),
  quit=runtime.services.quit, confirm_url=f"{handles[0].url}/encerrar")`. Sem pywebview (navegador),
  `wait_for_interrupt(runtime.services.quit)` sai quando `quit` é pedido ou no Ctrl+C. No `--server`,
  `wait_for_interrupt()` só sai no Ctrl+C. Fechar uma aba nunca encerra nada.
- A janela aberta por `attach_to_running` (segunda abertura) continua com `always_close`: fechar essa
  janela só fecha ela.

Textos da página `/encerrar` (item 7.7): título `Encerrar o Storio-Archiver?`; com fluxo ativo,
`Há uma gravação em andamento. Se você encerrar agora, o Storio-Archiver deixa de acompanhar o job e a planilha não recebe o status final. O job já enviado ao P5 continua lá.`
e `Encerrar mesmo assim?`; sem fluxo, `O Storio-Archiver vai fechar neste computador.`

**Falha ao abrir** (linha PAR-096): qualquer exceção depois de `build_runtime` (montar os serviços, subir
o servidor, abrir a janela) registra `APP-ERROR`, escreve `Não foi possível abrir o Storio-Archiver:
{exc}` e sai com código 1 (já é assim para o servidor; o M2 põe `build_services` dentro do mesmo `try` e
acrescenta o teste).

**`app/selftest.py`:** passa a montar os serviços (`build_services(runtime)`, sem `auto_start`; no
`finally`, `runtime.services.shutdown()`) e a conferir também: `GET /gravacao` devolve página com `<h1`;
`GET /api/state` traz `app.flow.phase == "idle"`; `GET /varredura` responde `200`. Continua sem tocar em
rede, planilha ou P5. A pasta temporária do autoteste não tem `config.ini`: nada inicia (`no_config`).
Estas conferências dependem das quatro áreas: `tests/unit/test_app.py::test_autoteste_passa` só fecha
na integração (item 8).

### 7. Telas do M2

Todas as páginas estendem `base.html`, têm **um** `h1`, usam só componentes que já existem (`painel`,
`numero`, `etiqueta`, `aviso`, `tabela`, `dialogo`, `anel`, `passos`, `console`, `vazio`, `botao`,
`campo`, `pares`) e funcionam por formulário. A ordem do HTML é a ordem de leitura e de teclado.

**Textos.** A convenção de tradução é a do M0: **o texto em português é a chave** (`t("Texto")` no
template, `N_("Texto")` no Python) e a tradução mora em `web/locales/en/app.json`; campos variáveis são
`{nome}`. Não há chave por código. Todo texto novo da web entra no catálogo no mesmo commit. Os textos
que vêm dos retratos (estado do fluxo, da varredura, do monitor) são escritos direto (`{{ valor }}`), sem
`t()`. Botões e títulos seguem a marca: sem emoji e só a primeira letra maiúscula; por isso o texto do
legado é **adaptado** (a coluna "Texto no M2" abaixo é o texto exato; a matriz de paridade liga cada um
ao original). O corpo das mensagens e dos diálogos é o do legado, sem mudar.

#### 7.1 Atributos que o JavaScript usa (contrato entre template e JS)

O JavaScript não conhece as páginas: ele aplica o retrato (`app`) nos elementos marcados. `caminho` é uma
chave com pontos dentro de `app` (ex.: `flow.status_text`, `settings.scheduler_start`).

| Atributo | Efeito |
|---|---|
| `data-texto="caminho"` | `textContent` = valor (vazio para `null`) |
| `data-valor="caminho"` | propriedade `value` (para `<progress>`) |
| `data-anel="caminho"` | em `.anel`: `stroke-dashoffset` de `.anel-frente` = `100 - valor` (atributo) e texto de `.anel-valor` = `"{valor arredondado}%"` |
| `data-mostra="caminho"` / `data-esconde="caminho"` | `hidden` conforme o valor ser verdadeiro (a regra de "verdadeiro" é a das convenções: lista e objeto vazios são falsos) |
| `data-mostra-igual="caminho:valor"` | visível só quando `String(valor atual) == valor` |
| `data-liga="caminho"` / `data-desliga="caminho"` | `disabled` = valor falso / valor verdadeiro |
| `data-marcado="caminho"` | `checked` de uma caixa (se ela não está com o foco) |
| `data-campo="caminho"` | `value` de um campo de texto (se ele não está com o foco e não foi alterado) |
| `data-estado="caminho"` | grava o valor em `data-estado-valor` (gancho para o CSS) |
| `data-passos="caminho"` + `data-passos-falhou="caminho"` | em `<ol class="passos">` com `<li data-passo="...">`: classes `feito`, `atual`, `falhou` |
| `data-recarrega="caminho"` | recarrega a página quando o valor difere do que veio no HTML (`data-recarrega-valor`; `null` conta como `false`, porque o aviso ainda sem leitura e o aviso falso desenham a mesma página: sem isso a Gravação recarregava no meio da primeira execução, na primeira leitura da planilha); espera fechar um `<dialog>` aberto. Antes de recarregar, guarda em `sessionStorage` o valor dos campos `[data-preserva]` (pelo `id`) e devolve depois: o que a pessoa estava digitando não se perde |
| `data-preserva` | campo cujo valor atravessa a recarga de `data-recarrega` (só o `<textarea id="pastas">`) |
| `data-envia-ao-mudar="seletor do botão"` | ao mudar a caixa, envia o formulário por aquele botão |
| `data-horario` | máscara HH:MM (porta de `gui.py:84-106`) e envio ao completar 5 caracteres, ao sair do campo ou com Enter, **só se o valor mudou** |
| `data-confirma`, `data-confirma-titulo`, `data-confirma-ok` | no formulário **ou no botão que enviou**: abre o `<dialog id="confirmar">` (M0); ao confirmar, habilita os campos `[data-confirmado]` do formulário e envia |
| `data-colar="#id"`, `data-limpar="#id"` | cola o texto da área de transferência **no fim** do campo, seguido de uma quebra de linha (`gui.py:497-498`); se a leitura falhar, não faz nada / esvazia o campo e deixa o envio seguir (o servidor também esvazia `scan.text_input`) |
| `data-monitor="chave"` | só na página Monitor P5: `textContent` = a chave de `/api/monitor` (item 2.8); aplicado por `monitor.js`, não por `aplicarRetrato` |
| `data-copiar-de="url"` / `data-copiar-texto="#id"` | copia o texto da URL / do elemento; sem área de transferência, segue o `href` ou seleciona o campo |

Raiz de cada página: `<div id="pagina" data-pagina="gravacao|varredura|monitor|log|configuracoes|ajuda"
data-cursor="..." data-topicos="...">`, com os mesmos atributos de texto que a página Início do M0 tinha
(`data-t-conectado`, `data-t-reconectando`, `data-t-parado`, `data-t-sse`, `data-t-consulta`,
`data-t-linhas`, `data-t-linha`) e, onde há console, `data-limite-console="2000"`. O ponto "ao vivo" do
menu (`data-vivo`, `data-vivo-texto`) continua como no M0. Ids fixos: do console, os do M0
(`console-rolagem`, `console-linhas`, `console-vazio`, `console-contagem`); `faixa-desconectado`;
`confirmar` (diálogo); `pastas` (campo da varredura); `monitor-comandos` (texto que o Copiar copia);
`form-agendador`, `form-escanear`, `form-ordenar`, `form-selecao`. Todas as páginas ligam o cliente de
eventos (tópico `state`, para o menu e os avisos); Gravação pede também `log`.

`debug` ligado ou desligado muda o que a página **tem** (o botão «Simular gravação», o item Monitor P5 do
menu): vale na próxima página aberta; o JavaScript não cria nem remove esses elementos.

#### 7.2 Gravação (`gravacao.html`) — `data-topicos="state,log"`

Blocos, na ordem:

1. **Avisos** (`_avisos.html`): mensagens de retorno; faixa «Desconectado do servidor, tentando de novo…»
   (M0); aviso de configuração ausente com link para Configurações; os avisos de pendência do item 7.9;
   aviso do início automático (`data-mostra="flow.auto_started"`): «Esta gravação foi iniciada sozinha
   pelo agendador, em modo real.» (PEND-47).
2. **Resultado final** (faixa que fica até ser dispensada): `data-mostra="flow.result"`,
   `data-estado="flow.result.level"`, título `data-texto="flow.result.title"`, corpo
   `data-texto="flow.result.text"` (quebras de linha preservadas por CSS). Formulário
   `POST /gravacao/dispensar`, botão «Dispensar» (só para quem controla).
3. **Quatro números** (`numeros-grade`): «Progresso geral» `flow.overall_text`; «Tamanho / arquivos»
   `flow.size_text`; «Velocidade de gravação» `flow.speed_text`; «Tempo restante» `flow.eta_text`.
4. **Item atual:** `h2` `data-texto="flow.item_title"`; frase `data-texto="flow.status_text"`; anel
   `data-anel="flow.item_pct"` mais `<progress max="100" data-valor="flow.item_pct">`; etiqueta da fase
   (quatro `span` com `data-mostra-igual="flow.phase:idle|preparing|running|waiting"`: «Ocioso»,
   «Preparando», «Gravando», «Espera do agendador»); passos (`data-passos="flow.step"`,
   `data-passos-falhou="flow.step_failed"`) com os sete `li`: `conexao` «Conexão», `planilha` «Planilha»,
   `leitura_local` «Leitura local», `fita` «Fita», `envio` «Envio», `gravando` «Gravando», `conclusao`
   «Conclusão»; «Job» `data-texto="flow.job_id"` com a etiqueta «Job ID deduzido»
   (`data-mostra="flow.job_id_inferred"`); pedido de parada (`data-mostra="flow.stop_requested"`,
   `data-texto="flow.stop_text"`).
5. **Agendador:** `<form id="form-agendador" method="post" action="/gravacao/agendador">` com, **nesta
   ordem**: a caixa `ativo` «Agendador ativo» (`value="1"`, `data-marcado="settings.scheduler_enabled"`,
   `data-envia-ao-mudar="#agendador-alternar"`); os campos `inicio` «De» e `fim` «Até» (`type="text"`,
   `inputmode="numeric"`, `maxlength="5"`, `pattern="([01]?[0-9]|2[0-3]):[0-5][0-9]"`, `data-horario`,
   `data-campo="settings.scheduler_start"` / `settings.scheduler_end`);
   `<button type="submit" name="acao" value="salvar">` «Salvar horário»; e, por último,
   `<button type="submit" id="agendador-alternar" name="acao" value="alternar" hidden>` (sem texto
   visível; só o JavaScript o usa, ao mudar a caixa). «Salvar horário» precisa ser o **primeiro** botão
   de envio do formulário: é ele que o Enter em «De» ou «Até» aciona (com `acao=salvar`). Sem JavaScript,
   marcar ou desmarcar a caixa vale ao clicar em «Salvar horário» (a rota grava as duas coisas; item 4),
   com a dica «A caixa vale quando você salva.» (classe `so-sem-js`). Com JavaScript, `data-horario`
   envia pelo botão «Salvar horário» ao completar 5 caracteres, ao sair do campo ou com Enter, só se o
   valor mudou. Quem só acompanha vê os valores em texto, sem formulário.
6. **Ações** (só para quem controla):
   - «Iniciar gravação real»: `<button type="submit" form="form-agendador"
     formaction="/gravacao/iniciar" formnovalidate name="modo" value="live" data-desliga="flow.busy" data-confirma="..."
     data-confirma-titulo="Confirmação de execução real" data-confirma-ok="Iniciar gravação real">`. Ele
     envia o **formulário do agendador** (com `inicio`, `fim` e `ativo`) para a rota de início: é assim
     que "iniciar salva o horário dos campos" (`gui.py:925-928`) vale com e sem JavaScript. O botão fica
     **fora** do `<form>` (no bloco Ações, depois dele no HTML), para não virar o botão do Enter. O
     formulário traz `<input type="hidden" name="confirmado" value="1" disabled data-confirmado>` e,
     quando `warnings.pend03` é verdadeiro, também `ciente_somente_leitura` do mesmo jeito (campo
     `disabled` não é enviado: sem JavaScript o POST chega sem `confirmado` e cai na página de
     confirmação; com JavaScript o diálogo habilita os campos e envia). O servidor já renderiza o botão
     com `disabled` quando `flow.busy` (sem JavaScript não há como desligá-lo depois).
     Texto de `data-confirma` (o do legado, `gui.py:915-916`): «ATENÇÃO: Você está prestes a iniciar a
     gravação REAL no servidor LTO Archiware P5.\n\nDeseja prosseguir com a gravação LIVE?»; com
     `pend03`, acrescenta o parágrafo do aviso vermelho (7.9).
   - «Simular gravação» (só com `settings.debug`): mesmo formulário, `formaction="/gravacao/iniciar"`,
     `formnovalidate`, `name="modo" value="dryrun"`, `data-desliga="flow.busy"`, sem confirmação.
   - Os dois botões de início levam **`formnovalidate`**: os campos «De» e «Até» têm `pattern`, e sem
     isso um horário mal digitado faria o navegador barrar o **início** (no legado e no item 2.7, regra
     4, horário inválido não impede iniciar). O `pattern` só vale para «Salvar horário».
   - «Parar»: `<form method="post" action="/gravacao/parar">`, botão com `data-liga="flow.busy"`.
   - «Processar Logado»: `<form method="post" action="/gravacao/processar-logado">`, caixa `ativo`
     (`data-marcado="settings.processar_logado"`, `data-envia-ao-mudar`), botão «Aplicar» (`so-sem-js`).
   - «Encerrar» (só papel local e só no modo janela): link para `/encerrar` (a página de confirmação).
     É o «Fechar» do legado (`gui.py:314`).
7. **Configuração carregada** (`dl.pares`, `gui.py:204-226`; título «Configuração carregada»): «Servidor
   P5 (IP)» `settings.p5_ip`;
   «Volume de destino» `settings.p5_volume`; «Conexão SSH» `settings.ssh_text`; «Página da planilha»
   `settings.spreadsheet_page`; «ID da planilha» `settings.spreadsheet_id` (mascarado; o legado mostrava
   25 caracteres: diferença declarada).
8. **Console de log** (título «Console de log»; ids do M0; `data-limite-console="2000"`,
   `data-run-no="{flow.run_no}"`): as linhas de `archive.console_lines()` com `seq` até o cursor da
   página (item 3, regra 6), cada uma com a classe `nivel-{level em minúsculas}` (a cor por nível do
   legado, `gui.py:334-338`). O JS acrescenta cada `LOG_LINE` que chega depois do cursor e **limpa** o
   console quando `flow.run_no` muda (item 3, regra 8).

Confirmação sem JS (`gravacao_confirmar.html`): `h1` «Confirmação de execução real», o texto do legado,
o aviso vermelho e a caixa obrigatória (`required`, `value="1"`) «Entendi: a planilha não vai ser
atualizada» (`ciente_somente_leitura`) quando `warnings.pend03`; formulário `POST /gravacao/iniciar` com
`modo=live`, `confirmado=1` e os campos `inicio`, `fim` e `ativo` escondidos (os que vieram na query;
`ativo` só entra se veio marcado); botões «Iniciar gravação real» e «Cancelar» (link para `/gravacao`).
Com JavaScript e `pend03`, o diálogo acrescenta o parágrafo do aviso ao texto e o botão de confirmar
vira «Iniciar mesmo assim»; confirmar habilita os dois campos escondidos.

#### 7.3 Varredura (`varredura.html`) — `data-topicos="state"`

1. **Avisos:** mensagens de retorno; aviso fixo do PEND-01 e o do PEND-03 (7.9); o "diálogo" da última
   operação (`scan.notice`: título e texto) com `POST /varredura/dispensar`, botão «Dispensar».
2. **Pastas para comparar:** instrução «Cole uma pasta base (ex.: Y:\01_CLIENTE) para varrer todas as
   subpastas, ou cole caminhos diretos, um por linha.»;
   `<form id="form-escanear" method="post" action="/varredura/escanear">` com
   `<textarea id="pastas" name="pastas" rows="4" data-preserva>` (vem com `scan.text_input`); caixa `subpastas`
   «Varrer subpastas de 1º nível» (marcada conforme `scan.expand_subdirs`; padrão marcada) e a dica
   «Marcado: lista cada subpasta da pasta colada. Desmarcado: trata o caminho como a própria pasta do
   projeto.»; botões «Escanear e comparar» (`data-desliga="scan.busy"`), «Colar»
   (`type="button"`, `data-colar="#pastas"`, classe `so-com-js`; sem JS, a dica «Cole com Ctrl+V no
   campo.») e «Limpar» (`type="submit"`, `formaction="/varredura/limpar"`, `data-limpar="#pastas"`); com
   `debug`, o link «Ver comandos do P5» para `/monitor`. Só para quem controla.
3. **Progresso:** frase `data-texto="scan.status_text"` (começa «Pronto para escanear.»);
   `<progress max="100" data-valor="scan.progress_pct">`.
4. **Resultado da comparação** (`<section data-recarrega="scan.rev">`): tabela `tabela` com 9 colunas na
   ordem de `scan.columns()`; cada `th` leva `aria-sort` e
   `<button type="submit" form="form-ordenar" name="coluna" value="{key}" class="tabela-ordenar">` com o
   título e a seta (`<form id="form-ordenar" method="post" action="/varredura/ordenar">`). O título da 1ª
   coluna é «Sel.». Cada linha: classe `linha-{row_class}`; 1ª célula =
   `<button type="submit" form="form-selecao" name="indice" value="{index}" aria-pressed="true|false">`
   com «Selecionada» / «Não selecionada» em texto para leitor de tela
   (`<form id="form-selecao" method="post" action="/varredura/selecao">` com `acao=alternar`, `rev`,
   `pagina`); as outras 8 células são `cells`; linha `unproven` ganha a etiqueta «sem fita nem data» na
   célula do status no P5. Com JS, duplo clique na linha aciona o botão dela (`gui.py:462`). 500 linhas
   por página (`?pagina=`), com «Anterior» e «Próxima». Estados vazios: sem varredura, «Nenhuma varredura
   ainda» / «Cole as pastas acima e clique em Escanear e comparar.»; varredura sem pastas, «Nenhuma pasta
   encontrada».
5. **Ações da tabela:** `<form method="post" action="/varredura/selecao">` com quatro botões `name="acao"`:
   «Selecionar não logadas no P5» (`nao_logadas`), «Selecionar não cadastradas» (`nao_cadastradas`),
   «Marcar todas» (`todas`), «Desmarcar todas» (`nenhuma`); «Exportar CSV»
   (`<a class="botao" href="/varredura/exportar.csv" download>`), seguido do texto
   `data-texto="scan.export_text"` (o que vai sair: «3 item(ns) selecionado(s)» ou «todos os 12 itens da
   varredura», os textos que o legado punha no título do "salvar como", `gui.py:783-789`); «Copiar como
   tabela»
   (`<a class="botao" href="/varredura/copiar" data-copiar-de="/varredura/tabela.tsv">`); contador
   `data-texto="scan.selection_text"`; `<form method="post" action="/varredura/adicionar">` com `rev`,
   `confirmado` (`disabled data-confirmado`) e o botão «Adicionar selecionadas na planilha»
   (`data-liga="scan.can_insert"`, `data-confirma-titulo="Confirmação de inclusão"`,
   `data-confirma-ok="Adicionar"`, `data-confirma` = o texto do legado, `gui.py:751-752`: «Deseja
   adicionar {n} pasta(s) à planilha com status 'AutoLogagem'?\n\nElas ficarão disponíveis para o fluxo
   automático de gravação.»). Os botões de seleção, de **ordenação** e de inclusão (e os formulários
   `form-ordenar` e `form-selecao`) só existem para quem controla: quem só acompanha vê os títulos das
   colunas em texto, com a seta e o `aria-sort`, e a marca de seleção em texto.

Páginas de apoio: `varredura_confirmar.html` (título «Confirmação de inclusão», o mesmo texto, `rev`
escondido, botões «Adicionar» e «Cancelar») e `varredura_copiar.html` (o texto tabulado em
`<textarea readonly autofocus>` e a frase «Selecione tudo e copie (Ctrl+C).»).

Mensagens de retorno da varredura (título + texto, os do legado): «Entrada vazia» / «Por favor, cole uma
pasta base ou caminhos de pastas a verificar.»; «Nenhuma seleção» / «Nenhuma pasta foi selecionada para
inserção.»; «Aviso» / «Nenhum resultado de varredura disponível para exportar.»; «Erro na exportação» /
«Falha ao salvar o arquivo CSV:\n{erro}».

#### 7.4 Monitor P5 (`monitor.html`) — só com `debug`

`h1` «Monitor P5»; painel «Status do Archiware P5 em tempo real» com quatro linhas
(`data-monitor="action_text|server_text|activity_text|job_text"`); três painéis com `<pre>`: «Últimos
comandos gerados (Tcl / nsdchat)» (`data-monitor="commands_text"`), «Última resposta do P5 (stdout)»
(`output_text`), «Histórico recente de comandos» (`history_text`); `<textarea id="monitor-comandos"
readonly hidden>` com `commands_plain`; botão «Copiar comandos Tcl»
(`data-copiar-texto="#monitor-comandos"`) e, ao copiar, a mensagem «Copiado» / «Comandos Tcl copiados para
a área de transferência!» em uma região `role="status"`; nota «Atualização automática ativa (1 s)»
(`so-com-js`) e link «Atualizar» (`so-sem-js`). Raiz com `data-monitor-url="/api/monitor"` e
`data-fingerprint`. O JS consulta a URL a cada 1 s enquanto a aba está visível, troca as quatro linhas
sempre e os três `<pre>` **só quando `fingerprint` muda** (2.8). Não há botão «Fechar»: é uma página.

#### 7.5 Log (`log.html`)

`h1` «Log»; filtro `<form method="get" action="/log">` com `arquivo` (lista de `logs.files()`), `nivel`
(«Todos», `TRACE` só com `debug`, `DEBUG`, `INFO`, `SUCCESS`, `WARNING`, `ERROR`, `CRITICAL`), `busca` e
o botão «Filtrar»; as linhas no componente `console` (classe `nivel-…` por linha); «Página {n} de {m}»,
«Anterior», «Próxima»; vazio: «Nenhuma linha com esse filtro». Para o papel local: bloco «Nível do log»
(`POST /configuracoes/log`: `destino` com «Arquivo ingest.log», «Arquivo JSONL», «Transcrição do P5»,
«Tela»; `nivel`; caixa `guardar` «Guardar no config.ini»; botão «Aplicar») e o link «Exportar para
suporte» (`/log/suporte.zip`).

#### 7.6 Configurações (`configuracoes.html`)

Blocos (cada um um `painel` com seu formulário; quem não é local vê os valores sem formulário):

| Bloco | Conteúdo e botões |
|---|---|
| Este aparelho | pasta de dados, arquivo de configuração, pasta de logs, versão, modo; `POST /configuracoes/abrir-pasta` «Abrir pasta» |
| Configuração não encontrada (só sem `config.ini`) | aviso do M0 + `POST /configuracoes/importar`: campo `origem` «Pasta do Bufalos Archiver ou caminho do config.ini», botão «Importar do Bufalos» |
| Interface | `idioma` («Português», «English»), `tamanho` (90, 100, 115, 130, 150 %); «Salvar» |
| Rede | caixas `acesso` «Permitir acesso pela rede» e `controle` «Permitir controle pela rede»; «Salvar»; nota «Ligar ou desligar o acesso pela rede vale na próxima abertura.»; avisos do item 5 (ponto 5); endereço para a outra máquina |
| Senha | `nova` «Nova senha», `repetir` «Repetir a senha» (`type="password"`, `autocomplete="new-password"`, `minlength="8"`); botão `acao=salvar` «Criar senha» ou «Trocar senha»; botão `acao=remover` «Remover senha» (com `data-confirma`) |
| HTTPS | caixa `ativo` «Usar HTTPS na rede»; «Salvar»; endereço `https://…:<porta + 1>` e impressão digital do certificado |
| Log | o mesmo formulário de nível do Log |
| Depuração | caixa `ativo` «Modo debug» com a nota «Mostra Simular gravação e o Monitor P5.»; «Salvar» |
| Demais chaves | `dl.pares` em leitura (P5, SSH, planilha, agendador, porta); nota «Para mudar, edite o config.ini e abra o Storio-Archiver de novo.» |

#### 7.7 Ajuda, encerrar e entrada

`ajuda.html`: `h1` «Ajuda»; versão, modo, pasta de dados; lista «O que cada página faz» (uma frase por
página); nota «O manual chega com a versão 3.0.0.». `encerrar.html` (papel local, modo janela): `h1`
«Encerrar o Storio-Archiver?», com fluxo ativo o texto do item 6.2, formulário `POST /encerrar` com
`confirmado=1`, botões «Encerrar» e «Cancelar». `encerrado.html`: «O Storio-Archiver foi encerrado. Você
já pode fechar esta janela.». `entrar.html` (M0) só ganha o texto de sessão expirada que já existe
(`?expirou=1`).

#### 7.8 Estados mínimos (como cada um aparece no M2)

| Estado | De onde vem | Como aparece |
|---|---|---|
| Ocioso | `flow.phase == "idle"`, sem `flow.result` | etiqueta «Ocioso»; «Item Atual: Nenhum em execução» |
| Preparando | `flow.phase == "preparing"` | etiqueta «Preparando»; passo atual `conexao` ou `planilha` |
| Gravando | `flow.phase == "running"` | etiqueta «Gravando»; anel, passos e os quatro números ao vivo |
| Espera do agendador (4 variantes) | `flow.phase == "waiting"`, `flow.waiting.variant` | etiqueta «Espera do agendador»; `flow.status_text` com o texto da variante |
| Concluído | `flow.result.level == "ok"` | faixa de resultado com a classe `bom` |
| Concluído com alerta | `flow.result.level == "alerta"` | faixa com a classe `atencao` |
| Erro | `flow.result.level == "erro"`; `flow.step_failed` | faixa com a classe `erro`; passo com a classe `falhou` |
| Parado | `flow.result.level == "parado"`; antes disso, `flow.stop_requested` | faixa neutra «Gravação parada»; durante, a frase de `flow.stop_text` |
| Sem pendências | `flow.result.status == "no_work"` | faixa neutra «Sem pendências» |
| Vazio | console sem linhas; varredura sem resultado; log sem linhas | componente `vazio` |
| Desconectado | o cliente de eventos em `reconectando` | faixa `#faixa-desconectado` (M0) e ponto do menu |
| Sessão expirada | `401` na API ou cookie vencido | `/entrar?expirou=1` com «A página ficou aberta por muito tempo. Tente de novo.» |
| Somente acompanhar | `acesso.can_control` falso | etiqueta «Somente acompanhar» no topo da página; sem formulários de ação |
| Planilha em somente leitura | `warnings.pend03 is True` | aviso vermelho (7.9) |

#### 7.9 Os três avisos de pendência (texto exato, parcial `_avisos.html`)

| Pendência | Onde | Quando | Texto |
|---|---|---|---|
| PEND-01 | Varredura, sempre | fixo | «"Logado" aqui quer dizer que o P5 devolveu um identificador para a pasta. Isso não prova que ela está no catálogo. Confira as linhas marcadas "sem fita nem data" antes de apagar qualquer original.» |
| PEND-02 | Gravação | `warnings.pend02` (`data-mostra`); no item, a etiqueta «Job ID deduzido» | «O Job ID de pelo menos um item foi deduzido da resposta do P5 (não veio um número limpo). Confira o job no P5 antes de confiar no resultado.» + a lista de `flow.inferred_jobs` (item, pasta, job) |
| PEND-03 | Gravação e Varredura | `warnings.pend03 is True` (`data-mostra`), classe `erro` | «A planilha está em somente leitura. A gravação em fita acontece, mas a planilha não é atualizada: status e Job ID não são gravados, e com o agendador ligado o mesmo item pode ser gravado de novo.» |

Nenhum dos três muda comportamento; o único efeito é a confirmação extra do PEND-03 (item 4, regra 1).

#### 7.10 Arquivos da web (todos da área D)

```
templates/  base.html (edita)  _menu.html (edita)  _icones.html (acrescenta)  _avisos.html (novo)
            gravacao.html  gravacao_confirmar.html  varredura.html  varredura_confirmar.html
            varredura_copiar.html  monitor.html  log.html  configuracoes.html  ajuda.html
            encerrar.html  encerrado.html  entrar.html (M0)  erro.html (M0)     inicio.html SAI
static/css/ components/telas.css (novo, @layer components; importado em app.css)
static/js/  app.js (casca: gaveta, dicas, diálogos, escolhe a página)   eventos.js (M0, sem mudar a API)
            vivo.js        aplicarRetrato(raiz, app), lerCaminho(app, caminho), ligarAoVivo(opcoes)
            formularios.js confirmarEnvio(evento), enviarAoMudar(raiz), mascararHorario(campo)
            area.js        copiarTexto(texto), colarEm(campo), iniciarCopiaECola(raiz)
            console.js     criarConsole(textos, limite)   (sai de app.js, sem mudar o comportamento)
            gravacao.js    iniciarGravacao()
            varredura.js   iniciarVarredura()
            monitor.js     iniciarMonitor()
routes/     pages.py (Gravação, Ajuda)  archive.py  scan.py  monitor.py  logs.py  settings.py
            shutdown.py  api.py (edita)  auth.py (M0)
web/        server.py  context.py  runtime.py  state.py  templating.py  sse.py  forms.py (novo)
```

`web/runtime.py` ganha `services: Any` em `RuntimeLike`; `web/context.py` ganha `forms: FormTokens` e
`flashes: Flashes` em `WebContext`; `web/templating.py` tira «Início» do `MENU` (a Gravação fica ativa em
`/` e em `/gravacao`) e entrega aos templates `app` (o retrato), `token_unico` (função) e `mensagens`
(as mensagens de retorno da sessão). `telas.css` só traz o que os componentes atuais não cobrem: cor das
linhas da tabela por classe (`linha-indexed`, `linha-error`, `linha-not_indexed`), a faixa de resultado,
quebra de linha preservada nos textos do legado, `<pre>` do monitor e a linha de botões das ações.

### 8. Divisão em quatro áreas paralelas

Nenhum arquivo pertence a duas áreas. Cada área só consome as outras **pelo que está escrito nesta
seção** (nomes de método, códigos, chaves de retrato) e testa com dublês próprios.

| Área | Dono de (código) | Dono de (testes) |
|---|---|---|
| **A — fluxo, estado e montagem** | `services/__init__.py`, `runtime.py`, `flow_texts.py`, `state.py`, `console.py`, `sheet_watch.py`, `archive_service.py`, `hub.py`; `app/wiring.py` (novo), `app/interface.py` (novo), `app/bootstrap.py`, `app/factories.py`, `app/cli.py`, `app/desktop.py`, `app/selftest.py`; `logs/codes_services.py` | `tests/unit/services_support.py`, `test_services_state.py`, `test_services_console.py`, `test_services_archive.py`, `test_services_archive_concorrencia.py`, `test_services_hub.py`, `test_app_interface.py`, `test_app_desktop.py`; pode ajustar `tests/unit/test_app*.py` |
| **B — varredura e inclusão** | `services/scan_state.py`, `services/scan_service.py`; `logs/codes_scan_service.py` | `tests/unit/scan_service_support.py`, `test_services_scan.py`, `test_services_scan_selecao.py`, `test_services_scan_inclusao.py`, `test_services_scan_export.py` |
| **C — configurações, segurança e apoio** | `services/settings_service.py`, `importer.py`, `tls.py`, `monitor_service.py`, `log_service.py`; `core/awake.py`; `web/security.py`, `web/middleware.py`, `web/sessions.py`, `web/throttle.py`; `logs/codes_settings.py`; `requirements.txt` e `pyproject.toml` (declarar `cryptography>=42`) | `tests/unit/test_services_settings.py`, `test_services_importer.py`, `test_services_tls.py`, `test_services_monitor.py`, `test_services_log.py`, `test_core_awake.py`; `tests/web/test_web_papeis.py`, `test_web_sessao.py`; pode ajustar `tests/web/test_web_seguranca.py` e `test_web_revisao.py` |
| **D — web** | tudo o que está em 7.10 (rotas, templates, CSS, JS, `web/server.py`, `context.py`, `runtime.py`, `state.py`, `templating.py`, `sse.py`, `forms.py`); `web/locales/en/app.json`; `logs/codes_web.py`; `scripts/e2e/` | `tests/web/apoio_web.py`, `apoio_servicos.py` (novo), `conftest.py`, `dev_app.py`, `vitrine.html`, `test_web_paginas.py`, `test_web_eventos.py`, `test_web_i18n.py`, `test_web_css.py`, `test_web_regras.py` e os novos `test_web_gravacao.py`, `test_web_varredura.py`, `test_web_monitor_log.py`, `test_web_configuracoes.py`, `test_web_formularios.py` |

O que cada área consome das outras (só por contrato):

- **A** recebe `ScanService`, `SettingsService`, `MonitorService`, `LogService` e `AwakeGuard` só em
  `app/wiring.py`, com os imports dentro da função; nos testes usa dublês com `snapshot()`.
- **B** recebe `FactoriesLike`, `ServiceRuntime` e o `SheetWatch` por parâmetro; declara os Protocols de
  que precisa **no próprio arquivo** (não importa `services/runtime.py` nem `sheet_watch.py`).
- **C** idem para `ServiceRuntime` (Protocol próprio em cada arquivo, com só os campos usados). Em `web/`
  só **acrescenta** a `security.py` e a `middleware.py`; não muda assinatura que as rotas usam
  (`require_role`, `access_of`, `Access`, `safe_next`, `session_cookie_name`, `CSRF_FIELD`).
- **D** não importa nada de `services/`: chama `runtime.services.<parte>.<método>` e lê as chaves dos
  retratos. Nos testes usa `tests/web/apoio_servicos.py::FakeServices`, que implementa **todos** os
  métodos do item 2 (devolvendo códigos configuráveis) e retratos com **todas** as chaves, nos valores
  iniciais. `tests/web/apoio_web.py::make_runtime` passa a incluir `services=FakeServices()`; a
  assinatura de `make_runtime`, `client_for`, `login_local`, `login_password`, `csrf_of`, `origin_of` e
  `post_form` não muda (a área C usa essas funções).

Arquivos que seriam compartilhados, e a regra de cada um:

| Arquivo | Regra |
|---|---|
| `logs/codes.py` | um arquivo de códigos **por área** (`codes_services.py`, `codes_scan_service.py`, `codes_settings.py`, `codes_web.py`, no formato de `codes_cli.py`). Nome do dicionário de cada arquivo: `SERVICES_CODES` (A), `SCAN_SERVICE_CODES` (B), `SETTINGS_CODES` (C), `WEB_CODES` (D). Em `codes.py`, cada área acrescenta **só** as suas duas linhas (o `from storio_archiver.logs.codes_<x> import <X>_CODES` e a soma `**<X>_CODES,` logo antes do `}` que fecha `CODES`, com o comentário `# type: ignore[dict-item]` das linhas vizinhas), sem tocar nas dos outros. O `WEB-ACTION` fica onde está (`codes.py`); `codes_web.py` só traz códigos novos |
| prefixos de código | A: `SVC-FLOW-*`, `SVC-AUTOSTART`, `SVC-AWAKE-FAIL`, `SVC-SNAPSHOT-FAIL`, `APP-CLOSE-*`; B: `SVC-SCAN-*`, `SVC-INSERT-*`, `SVC-EXPORT-*`; C: `SVC-CONFIG-*`, `SVC-IMPORT*`, `SVC-TLS-*`, `SVC-SUPPORT-ZIP`, `SVC-MONITOR-*`; D: `WEB-*` (o `WEB-ACTION` já está catalogado). Cada área pode criar outros códigos **dentro do seu prefixo** |
| `web/locales/en/app.json` | só a área D escreve texto de tela; B e C não têm tradução (o que devolvem são códigos e retratos) |
| `web/server.py`, `static/css/app.css` | só a área D |
| `app/wiring.py` | só a área A (conteúdo no item 6.2) |
| `docs/*`, `CHANGELOG.md`, `docs/indice-de-funcoes.md`, `tests/arquitetura/*` | **ninguém**: são do integrador. Cada área entrega, no relatório final, as linhas do changelog, as diferenças novas (`D-nn`) e os nomes dos testes que provam cada linha `PAR` do item 10 |

**Teste de outra área que quebra por causa da sua mudança:** não edite o arquivo de teste de outra área.
Entregue no relatório final o nome do teste e a troca sugerida; o integrador aplica. (Conferido no código
de hoje: tirar a página Início só mexe em testes da própria área D; mover `start_web` só mexe em
`tests/unit/test_app_cli_modes.py`, da área A.)

"Pronto" para uma área = os testes dela verdes + `ruff` limpo + `tests/arquitetura` verde **menos** os
quatro que só fecham na integração: `test_indice.py::test_indice_esta_em_dia`,
`test_codigos_de_log.py::test_documento_traz_o_catalogo_inteiro`,
`test_codigos_de_log.py::test_documento_explica_cada_prefixo` e
`test_paridade.py::test_matriz_fechada_sem_pendentes`.

**Ordem de integração:** A → C → B → D (cada um roda os próprios testes sobre o que já entrou). **O
integrador, no fim:** (1) sobe para o topo os imports de `app/wiring.py`; (2) confere as quatro somas em
`logs/codes.py` e roda `python -m tests.arquitetura.test_codigos_de_log --gravar`; acrescenta o prefixo
`SVC` em `docs/plano-de-log.md`; (3) escreve `tests/integracao/test_m2_retratos.py` (as chaves dos
retratos de `FakeServices` são **iguais** às dos serviços reais, e todo método que as rotas chamam existe
nos serviços reais com os mesmos parâmetros) e `tests/integracao/test_m2_ponta_a_ponta.py` (app real com
fábricas falsas: iniciar em simulação, parar, varrer, adicionar, tudo por HTTP); (4) roda o roteiro
Playwright; (5) atualiza `docs/paridade-legado.md` com a tabela do item 10 e as diferenças novas,
`docs/pendencias.md` (campo "App novo" de PEND-01, 02, 03, 29 e 47), o `CHANGELOG.md`, o índice
(`python scripts/gerar_indice.py`) e esta seção, se alguma assinatura mudou; (6) roda `pytest` inteiro e
`ruff` em Linux, Windows e Mac.

### 9. Testes do M2

**Dublês.** Cada área tem os seus (nenhum arquivo de apoio é compartilhado). O padrão é o mesmo:
`FakeFactories` (atende `FactoriesLike`) com **planilha falsa em memória** (mesmos métodos públicos do
`SheetClient`, mais `read_only` ajustável e um registro das chamadas), **cliente P5 real em simulação**
(`archive.factories.make_writer(p5_config, True, clock=..., tracker=..., env={})`, que não abre conexão)
ou um cliente falso roteirizado, `local_info` que devolve tamanhos fixos, `core.clock.FakeClock`,
`EventBus` real e `ConfigStore` real sobre um `config.ini` sintético em `tmp_path`. Nenhum teste toca em
rede, no `legado/` nem em credencial real.

**A — fluxo e montagem**

- `test_services_state.py`: a tabela do item 2.2 linha por linha, com os textos exatos (parametrizado);
  as 4 variantes de espera; os 4 resultados finais; `total == 0` não divide por zero; payload incompleto
  não quebra; o `LOG` de conexão durante a espera volta a fase para `preparing` e apaga `waiting` (e
  nenhum outro `LOG` mexe na fase); os cinco começos de `LOG` existem em `archive/cycle.py` e `archive/item.py`.
- `test_services_archive.py`: simulação do começo ao fim (planilha falsa com 2 itens; estado final,
  eventos `FLOW` publicados, console limpo no início); os três modos viram `(dry_run, sheet_write)` da
  tabela `MODES`; `stop.clear()` antes de iniciar (um pedido antigo não mata o fluxo novo); exceção no
  fluxo → log ERROR com o texto do legado + `FINISHED critical_error` com `error_count + 1`;
  `BaseException` tardia depois de `FINISHED` não sobe e o estado termina `idle`; `awake` adquirido e
  solto na mesma thread, inclusive com exceção; resultado fica até `dismiss_result`; confirmação extra do
  PEND-03 (`confirm_read_only`); início automático: uma vez, com a mensagem do legado, só com o agendador
  ligado, nunca de novo depois de parar; `interactive=False` usa `non_interactive()`.
- `test_services_archive_concorrencia.py`: **dois inícios** simultâneos (uma barreira solta 8 threads:
  exatamente um `"started"`, um só `run_backup_flow`); **parar em cada ponto seguro**: na espera do
  agendador, em cada uma das quatro esperas de 300 s (falha de conexão, planilha ilegível, fila vazia,
  fim de ciclo) e antes do próximo item, sempre terminando em `FINISHED stopped`; parar durante um item
  só vale depois do status final (a planilha falsa registra `Processando` e o status final antes do
  `stopped`); parar duas vezes devolve `already_stopping`; **parar colado no início** (várias threads
  chamando `request_stop` enquanto outra chama `start`, repetido algumas centenas de vezes): toda vez que
  o retrato fica com `stop_requested` verdadeiro, `runtime.stop.requested` também é verdadeiro (o pedido
  nunca é apagado pelo `clear()` do início); falha ao criar a thread não deixa a marca presa.
- `test_services_console.py`, `test_services_hub.py` (retrato único, avisos, `publish_warnings`,
  `interactive`, `shutdown`), `test_app_interface.py` (ordem de `run_interface`, início automático só na
  subida, `--cli`/`--scan` sem início automático, as três configurações de escuta, falha ao abrir →
  mensagem e código 1), `test_app_desktop.py` (`CloseGuard` nos três casos, sem importar o pywebview).

**B — varredura e inclusão**

- `test_services_scan.py`: varredura do começo ao fim em uma pasta temporária (eventos na ordem do
  legado, resumo, `rev`); texto vazio; erro vira aviso com os textos do legado; `rows()` e `columns()`.
- `test_services_scan_selecao.py`: alternar, os quatro seletores, ordenar pelas 9 colunas (mesmo
  resultado de `scanner.sorting`), `rev` vencido, tudo recusado enquanto ocupado.
- `test_services_scan_inclusao.py`: inclusão com sucesso (as três chaves de `INSERT_COMPLETE`, atualização
  otimista, textos); falha devolvida pela planilha; **exceção** vira `INSERT_COMPLETE` de falha;
  nenhuma selecionada; lista vencida; **duas inclusões** simultâneas (uma só chamada a
  `append_autologagem_rows`); varredura durante inclusão e inclusão durante varredura devolvem `busy`;
  **duas varreduras** simultâneas.
- `test_services_scan_export.py`: CSV byte a byte igual a `scanner.export.build_csv_bytes`, nome,
  linha de log; selecionadas ou todas; sem resultado; falha registra a linha do legado; texto tabulado.

**C — configurações, segurança e apoio**

- `test_services_settings.py`: cada `set_*` (grava a chave certa na seção certa, vale na hora, mensagem
  do legado onde há); horário inválido e vazio; `unchanged` não grava (o arquivo não é tocado: confere
  a data de modificação); `write_failed` (com `store.last_write_error` preenchido); `TRACE` sem
  `debug`; ligar a rede sem senha; retrato sem segredo (o hash nunca aparece); `SETTINGS` publicado a
  cada mudança.
- `test_services_importer.py` (pasta sintética: copia `config.ini`, chave relativa e `.env`; não
  sobrescreve; origem inexistente), `test_services_tls.py` (gera, reaproveita, regenera perto de vencer e
  quando os nomes mudam; arquivos na pasta `tls/`; a chave nunca aparece em log),
  `test_services_monitor.py` (textos do legado, **senha do awsock mascarada** em comandos, resposta e
  histórico, `fingerprint` muda com dois lotes no mesmo segundo), `test_services_log.py` (paginação,
  filtro, busca, linha de traceback colada, zip sem `config.ini`, sem chave e sem segredo),
  `test_core_awake.py` (item 6.1).
- `tests/web/test_web_papeis.py` (item 5, ponto 7) e `test_web_sessao.py` (cookie vencido → `?expirou=1`;
  `401` com `expired`; trocar a senha derruba; `validate_new_password`).

**D — web** (TestClient, com `FakeServices`)

- `test_web_formularios.py`: token de uso único (o segundo POST com o mesmo `form_token` não chama o
  serviço e devolve `303`); POST sem `form_token`; PRG (`303` e a mensagem aparece uma vez); `409` em
  HTML e em JSON com o retrato; `WEB-ACTION` registrado.
- `test_web_gravacao.py`, `test_web_varredura.py`, `test_web_monitor_log.py`,
  `test_web_configuracoes.py`: cada rota da tabela do item 4 (campos → chamada ao serviço → resposta),
  cada estado do item 7.8 renderizado a partir de um retrato, os três avisos, as confirmações **sem
  JavaScript** (o caminho todo por formulário: iniciar real, adicionar, encerrar), os dois botões de
  início com `formnovalidate`, as mensagens de retorno da tabela do item 4, o que quem só acompanha
  não recebe (inclusive os botões de ordenar), HTML limpo (um `h1`, ids únicos, sem inline), todo atributo `data-*` do item 7.1 aponta para
  uma chave que existe no retrato de `FakeServices`.
- `test_web_eventos.py`: cliente lento recebe só o último estado e todas as linhas de log;
  `/api/state` com `app`.

**Navegador (Playwright), `scripts/e2e/roteiro_m2.mjs`**, com e sem JavaScript (`javaScriptEnabled`):
entrar pelo token → Gravação → «Simular gravação» → ver o anel chegar a 100 % e o resultado aparecer
(com JS, sem recarregar; sem JS, clicando em «Atualizar») → iniciar de novo e «Parar» → ver «Gravação
parada» → Varredura: colar uma pasta temporária com 3 subpastas → «Escanear e comparar» → ver a tabela →
«Selecionar não cadastradas» → «Exportar CSV» (confere o download: BOM, `;`, 10 colunas) → «Adicionar
selecionadas na planilha» → confirmar → ver «AutoLogagem concluída» e as linhas como `AutoLogagem`. Sai
com código 1 se algo falhar; sem erro de CSP no console do navegador. Cada modo roda contra um servidor **novo** (`--js sim` e `--js nao`):
a inclusão muda a planilha falsa, e numa segunda passada não sobraria pasta «não cadastrada».

**Como subir o app para o e2e, sem rede** (`scripts/e2e/servidor_m2.py`, área D; roda depois da
integração): pasta de dados temporária com um `config.ini` sintético (`debug = true`,
`scheduler_enabled = false`, ID de planilha falso, IP `192.0.2.1`), e

```python
runtime = build_runtime("server", pasta, env={})
runtime.local_token = "token-de-desenvolvimento"
services = build_services(runtime, factories=FabricasFalsas(runtime, planilha))   # <- o ponto de injeção
handle = run_server(runtime, "127.0.0.1", porta)
```

`FabricasFalsas` (`scripts/e2e/fabricas_falsas.py`) atende `FactoriesLike`: `reader_factory` devolve a
planilha falsa em memória (uma por execução, com 2 linhas `Processar`); `writer_factory` devolve
**sempre** um cliente P5 em simulação, qualquer que seja o `dry_run` pedido; `scanner` cria o
`FolderScanner` sempre com `dry_run=True` (catálogo simulado); `local_info` é a real;
`non_interactive()` devolve a própria. O parâmetro `factories` de `build_services` é o único ponto de
injeção: não existe variável de ambiente nem opção de linha de comando para isso no app.

### 10. Paridade: linhas `pendente M2` → dono no M2

Os testes citados são os nomes que as áreas **devem** entregar (o integrador troca `pendente M2` por
eles em `docs/paridade-legado.md`). `u/` = `tests/unit/`, `w/` = `tests/web/`.

| Linhas PAR | O que é no legado | Rota / serviço no M2 | Teste |
|---|---|---|---|
| 096 | sem `--cli` nem `--scan`, abre a tela; falha avisa e sai com 1 | `app.cli.run_interface` | `u/test_app_interface.py::test_falha_ao_abrir_avisa_e_sai_com_1` |
| 137, 153, 178, 211, 248 | log na tela (callback, console, cor por nível) | `services.console.RunConsole`; bloco Console da Gravação | `u/test_services_console.py::test_console_guarda_a_execucao_atual_e_limita_a_2000`; `w/test_web_gravacao.py::test_console_mostra_as_linhas_da_execucao` |
| 148, 149, 155, 156, 157, 201 | a classe da tela, a montagem, as duas abas | `app.wiring.build_services`; `base.html`, `_menu.html`, `/gravacao`, `/varredura` | `u/test_services_hub.py::test_montagem_dos_servicos`; `w/test_web_paginas.py::test_menu_e_pagina_inicial_sao_a_gravacao` |
| 150, 196, 197 | início automático com o agendador ativo | `ArchiveService.auto_start`, chamado por `run_interface` | `u/test_services_archive.py::test_inicio_automatico_uma_vez_com_a_mensagem_do_legado`; `u/test_app_interface.py::test_inicio_automatico_so_na_subida_do_backend` |
| 151, 152, 198 | máscara do horário | `formularios.js::mascararHorario`; campos `data-horario` | `w/test_web_formularios.py::test_campos_de_horario_tem_padrao_e_mascara`; roteiro Playwright |
| 158, 159, 216, 217 | Colar e Limpar | `area.js`; `POST /varredura/limpar` → `ScanService.clear_input` | `w/test_web_varredura.py::test_colar_e_limpar` |
| 160, 161, 162, 223, 232 | clique e duplo clique alternam a linha; símbolo de seleção | `POST /varredura/selecao` (`alternar`) → `ScanService.toggle` | `u/test_services_scan_selecao.py::test_alternar_linha_e_rev`; `w/test_web_varredura.py::test_alternar_linha_por_formulario` |
| 163, 221, 231 | tabela de 9 colunas, ordenar pelo título, seta | `POST /varredura/ordenar` → `ScanService.sort`; `ScanService.columns` | `u/test_services_scan_selecao.py::test_ordenar_alterna_e_muda_o_rev`; `w/test_web_varredura.py::test_tabela_tem_nove_colunas_e_ordena` |
| 165, 166 | preencher e atualizar as linhas | `ScanService.rows`; `varredura.html` | `u/test_services_scan.py::test_linhas_e_colunas_para_a_tela` |
| 167, 169, 170, 224, 225, 226, 227 | os quatro seletores em grupo | `POST /varredura/selecao` → `ScanService.select` | `u/test_services_scan_selecao.py::test_seletores_em_grupo`; `w/test_web_varredura.py::test_selecionar_em_grupo` |
| 171, 229 | contador «Selecionadas: X / Y» | `scan.selection_text`, `scan.can_insert` | `u/test_services_scan_selecao.py::test_contador_de_selecao` |
| 172, 212, 213, 214, 215, 219, 220, 234, 256, 257 | iniciar a varredura, entrada, opção de subpastas, progresso, resumo | `POST /varredura/escanear` → `ScanService.start` | `u/test_services_scan.py::test_varredura_do_comeco_ao_fim`; `w/test_web_varredura.py::test_escanear_e_ver_o_resultado` |
| 233 | «Entrada vazia» | `ScanService.start` devolve `empty` | `u/test_services_scan.py::test_texto_vazio_nao_inicia`; `w/test_web_varredura.py::test_entrada_vazia_avisa` |
| 258 | erro na varredura | `ScanService` (`SCAN_ERROR` → aviso) | `u/test_services_scan.py::test_erro_na_varredura_vira_aviso` |
| 175, 176, 230, 235, 236, 237, 259 | adicionar na planilha: seleção vazia, confirmação, inclusão, `INSERT_COMPLETE` | `POST /varredura/adicionar` → `ScanService.insert_selected` | `u/test_services_scan_inclusao.py::test_inclusao_publica_insert_complete`; `::test_excecao_vira_insert_complete_de_falha`; `::test_nenhuma_selecionada`; `w/test_web_varredura.py::test_adicionar_pede_confirmacao_e_inclui` |
| 177, 228, 238, 239, 241, 242 | exportar CSV, copiar a tabela, avisos | `GET /varredura/exportar.csv`, `/varredura/tabela.tsv`, `/varredura/copiar` → `ScanService.export_csv` / `export_tsv` | `u/test_services_scan_export.py::test_csv_nome_e_linha_de_log`; `::test_sem_resultado_nao_exporta`; `::test_falha_registra_a_linha_do_legado`; `w/test_web_varredura.py::test_exportar_csv_e_copiar` |
| 179, 203, 243 | Processar Logado | `POST /gravacao/processar-logado` → `SettingsService.set_processar_logado` | `u/test_services_settings.py::test_processar_logado_com_a_mensagem_do_legado`; `w/test_web_gravacao.py::test_processar_logado_por_formulario` |
| 180, 204, 244 | Agendador ativo | `POST /gravacao/agendador` (`alternar`) → `SettingsService.set_scheduler_enabled` | `u/test_services_settings.py::test_agendador_liga_e_desliga_com_a_mensagem_do_legado`; `w/test_web_gravacao.py::test_agendador_por_formulario` |
| 181, 182, 205, 245 | De, Até, Salvar horário | `POST /gravacao/agendador` (`salvar`) → `SettingsService.save_scheduler` | `u/test_services_settings.py::test_salvar_horario_valido_invalido_e_sem_mudanca`; `w/test_web_gravacao.py::test_agendador_por_formulario` |
| 183, 208 | Simular gravação (só com `debug`) | `POST /gravacao/iniciar` (`dryrun`) → `ArchiveService.start` | `u/test_services_archive.py::test_simulacao_do_comeco_ao_fim`; `w/test_web_gravacao.py::test_simular_so_com_debug` |
| 184, 209, 246 | Iniciar gravação real, com confirmação | `POST /gravacao/iniciar` (`live`), `GET /gravacao/confirmar` | `u/test_services_archive.py::test_modos_viram_os_argumentos_do_legado`; `w/test_web_gravacao.py::test_gravacao_real_pede_confirmacao` |
| 185, 247 | um fluxo por vez; zera contadores, limpa o console, salva o horário | `ArchiveService.start`, `state.begin_run`, `SettingsService.save_times_on_start` | `u/test_services_archive_concorrencia.py::test_dois_inicios_um_fluxo`; `u/test_services_state.py::test_inicio_zera_contadores_e_rotulos`; `w/test_web_gravacao.py::test_segundo_inicio_recebe_409_com_o_estado` |
| 186 | exceção do fluxo vira ERROR e `FINISHED` | `ArchiveService` (regra 4) | `u/test_services_archive.py::test_excecao_no_fluxo_vira_erro_e_finished_critico` |
| 187, 189, 260 | fila de eventos e leitura a cada 100 ms | `EventBus` + `FLOW`/`SCAN`; `/api/events`, SSE | `u/test_services_archive.py::test_cada_evento_publica_o_retrato`; `w/test_web_eventos.py::test_cliente_lento_recebe_so_o_ultimo_estado` |
| 190, 249, 250, 251, 252, 253, 254, 255 | o que a tela faz com cada evento do fluxo | `services.state.reduce_flow`; página Gravação | `u/test_services_state.py::test_tabela_evento_estado_com_os_textos_do_legado`; `::test_quatro_variantes_de_espera`; `::test_resultado_final_por_status`; `w/test_web_gravacao.py::test_pagina_mostra_o_estado_do_fluxo`; `::test_resultado_fica_ate_dispensar` |
| 202 | cartão «Configurações carregadas» | `SettingsService.snapshot`; bloco "Configuração carregada" | `u/test_services_settings.py::test_retrato_das_configuracoes`; `w/test_web_gravacao.py::test_configuracao_carregada` |
| 206, 207 | item atual e os quatro números | blocos 3 e 4 da Gravação (continua `pendente M3` pelo desenho) | `w/test_web_gravacao.py::test_pagina_mostra_o_estado_do_fluxo` |
| 210 | «Fechar» | `app.desktop.CloseGuard`; `GET`/`POST /encerrar` | `u/test_app_desktop.py::test_fechar_com_gravacao_pede_confirmacao`; `w/test_web_configuracoes.py::test_encerrar_so_local_e_so_na_janela` |
| 191, 192, 193, 200, 218, 261, 262, 263, 264, 265, 266, 267, 268 | Monitor P5: janela, cabeçalho, três áreas, Copiar, atualização a cada 1 s | `MonitorService.snapshot`; `/monitor`, `/api/monitor`, `monitor.js` (264 continua `pendente M3` pelo desenho; 267 não tem equivalente: é uma página) | `u/test_services_monitor.py::test_retrato_mascarado_com_os_textos_do_legado`; `::test_redesenho_pelo_conteudo`; `w/test_web_monitor_log.py::test_monitor_so_com_debug`; `::test_monitor_tem_os_blocos_e_o_copiar` |

**Diferenças novas** que o integrador registra na matriz (`D-nn`), cada uma com o teste da linha acima:
textos de botões e títulos adaptados à marca (sem emoji, só a primeira maiúscula) e o exemplo de pasta
neutro na instrução da varredura; ID da planilha mascarado na tela; resultado final como faixa (não
diálogo) e o resultado novo «Gravação parada»; `total == 0` não divide por zero; Monitor redesenha pelo
conteúdo (PEND-29); tabela da varredura travada enquanto há varredura ou inclusão, e as duas nunca
juntas; exportação sem o diálogo «Exportação concluída», com o nome sugerido como destino no log e a
cópia da tabela em botão separado; «Fechar» vira «Encerrar», com confirmação; o horário inválido não é
gravado ao iniciar; as linhas que o legado só escrevia na caixa de log da tela (`[CONFIG] ...`,
`[VARREDURA] ...`, `[ERRO] Falha ao exportar CSV...`, `[AGENDADOR 24/7] ...`) passam pelo log de verdade:
vão também para o `ingest.log` e aparecem no console com data, hora e nível na frente; o início
automático não regrava o `config.ini` (o legado regravava o mesmo horário ao iniciar; aqui valor igual
não é gravado); `Job Ativo` do Monitor sem o emoji; a etiqueta de fase volta a «Preparando» quando um
ciclo novo começa depois de uma espera (o legado não tinha etiqueta de fase).

**Continua `pendente M3`:** PAR-148 (a parte de interface final), PAR-154 (estilos), PAR-195 (janela e
tamanho mínimo), PAR-199 (cabeçalho com a marca e a versão), PAR-206 e PAR-207 (desenho do item atual e
dos números), PAR-221 (larguras, alinhamento e prioridade das colunas), PAR-222 (cor da linha) e PAR-264
(as três áreas de texto do Monitor).

## M3 — interface final (contratos)

Regra geral do M3: **é visual, estados, idioma e acessibilidade**. Nada muda em `p5/`, `sheets/`,
`scanner/`, `archive/`, `config/` nem em `tests/golden/`. Em `services/` entra só o que está escrito aqui
(o padrão por parte do retrato, o nível de log que volta sozinho e um módulo **novo e puro** que dá
código e parâmetros aos textos de estado); nenhum texto em português de nenhum retrato muda, e os testes
golden e de paridade continuam provando o texto do legado. **Nada se perde:** toda ação continua
funcionando sem JavaScript (formulário POST → `303` → GET, `form_token`, `409`), toda rota, código de
serviço e chave de retrato do M2 continua valendo, e o que for acrescentado é acréscimo.

Convenções desta seção (valem as do M2; estas se somam):

- "faixa" é a largura da **área principal** (container `principal`, em `rem`), não da janela. Os nomes
  são `f1` a `f5` (item 3). "Shell" é a barra lateral (gaveta, trilho ou barra completa), que segue a
  largura da **janela** (`@media`, em `em`).
- "área" é o nome de `grid-template-areas`. Cada bloco de página leva a classe `area-<nome>` e a raiz da
  página leva `bento pagina-<nome>`; o CSS de cada página só fala dessas classes.
- "código de texto" (item 5) é um identificador estável de um texto de estado, como
  `flow.status_text.item`. Não confundir com o código devolvido por um serviço (`"started"`) nem com o
  código de log (`SVC-FLOW-START`).
- `px` aparece neste documento só para explicar medida: no código tudo é `rem` (raiz em `%`), e
  "14 px" quer dizer "14 px CSS com o tamanho da interface em 100 % e sem zoom".

### 1. Escopo do M3 e o que fica para o M4

**Entra no M3 (3.0.0-beta.1)**

1. Sistema visual final: tokens com contraste AA conferido em números, letra mínima de 14 px, alvo de
   42 px em todo controle, CSS dividido em arquivos de até 320 linhas, CSS morto removido (item 2).
2. Shell e bento por página e por faixa, de 784×530 a 7680×4320, ultrawide com coluna de log e teto em
   32:9, altura baixa, tamanho da interface (item 3).
3. Todos os estados desenhados, bloco a bloco, com e sem JavaScript (item 4).
4. Inglês completo, inclusive os textos de estado que vêm dos serviços, as células da tabela da
   varredura e a descrição do código na página Log (item 5).
5. Acessibilidade: landmarks, um `h1`, `aria-sort`, `<dialog>`, `<progress>`, região `aria-live` fina,
   foco visível, movimento reduzido, alvo de 42 px, navegação da tabela por teclado e atalhos (item 6).
6. Tabela da varredura por prioridade de colunas, detalhe da linha e lista de cartões abaixo de 600 px
   (item 7).
7. As pendências que o M2 empurrou (item 8) e as linhas `pendente M3` da matriz de paridade (item 11).
8. Teste Python das regras de CSS e de idioma, e o roteiro Playwright com a matriz de resoluções
   (item 9).

**Fica para o M4 (3.0.0)** — não implementar agora, nem pela metade: manual (`docs/manual-de-uso.md`,
`docs/user-guide.md`) e a Ajuda mostrando o manual; «Novidades» a partir do `CHANGELOG.md`; ícone final
do app (`.ico`/`.icns` e o favicon definitivo: o M3 continua com `static/img/icon.png`); capturas do
manual geradas por script; homologação completa; paridade fechada. A página Ajuda do M3 continua com a
nota «O manual chega com a versão 3.0.0.» e ganha só o bloco «Atalhos de teclado».

**Decisões de escopo (com o porquê)**

- **Só tema escuro.** A marca não tem tema claro (guia, seção 2) e o app roda em sala de máquina. O app
  declara `color-scheme: dark`, ignora `prefers-color-scheme` e trata `forced-colors: active` (alto
  contraste do Windows) e `prefers-contrast: more` (item 6).
- **Coluna de log no ultrawide só na Gravação.** É a única página com console da execução; pôr um
  console em toda página duplicaria a página Log e obrigaria toda rota a ler o console. Nas outras páginas
  o ultrawide usa a faixa larga normal, com teto de largura (item 3).
- **O tamanho da interface vale só para o papel local.** Ele mora no `config.ini` (é do computador do
  app); quem entra pela rede usa o zoom do próprio navegador. Por isso `escala` é `100` para `remote_*`.
- **Gaveta sem JavaScript continua por `:target` (`#menu`)**, não por `<details>` nem caixa de marcar:
  já funciona e tem teste; `<details>` não convive com a barra fixa do trilho, e a caixa de marcar
  escondida não é acessível ao leitor de tela. Com JavaScript, a gaveta abre por classe (M2).
- **Letra mínima de 14 px** (pedido do plano para a verificação) vence a escala do guia (12,5 px e
  rótulos de 10,5 a 11 px): os rótulos em caixa alta passam a 14 px com espaçamento menor. Com o tamanho
  da interface em 90 % a letra fica abaixo de 14 px: é escolha da pessoa, e a verificação roda em 100 %.

### 2. Sistema visual

#### 2.1 Tokens (`static/css/tokens.css`, área A)

Os tokens da seção 14 do guia continuam, com os tons unificados da seção 13 (um vermelho só,
`244, 103, 123`; um teal de preenchimento só). **Mudanças do M3** (cada uma com o porquê):

| Token | M2 | M3 | Porquê |
|---|---|---|---|
| `--text-faint` | `#7f8aa2` | `#8893ab` | o tom do guia dá 4,08:1 sobre `--surface-2` (falha AA); o novo dá 4,59:1 e continua apagado |
| `--fs-2xs`, `--fs-xs` | `.75rem`, `.8125rem` | `--fs-min: .875rem` novo; `--fs-2xs` e `--fs-xs` **viram apelidos** (`var(--fs-min)`) durante o M3 | letra mínima de 14 px. Apelido e não remoção porque B (`tabela.css`) e A ainda usam os dois nomes enquanto as áreas andam em paralelo: tirar o token no meio deixa a letra de B sem valor. Cada área troca o uso nos seus arquivos por `--fs-min`; o integrador apaga os apelidos no fim, quando a busca não achar uso. **Feito na integração:** `--fs-2xs` e `--fs-xs` saíram de `tokens.css` e de `tests/web/apoio_css.py` |
| `--fs-mono` | `.78125rem` | `.875rem` | idem |
| `--fs-sm` (corpo) | `.875rem` | `.875rem` | o corpo do guia já é 14 px |
| `--fs-md` / `--fs-lg` | `.9375rem` / `1.0625rem` | `1rem` / `1.125rem` | degrau visível acima do corpo |
| `--fs-xl` (`h1`) | `1.625rem` | `1.75rem` | título de página com mais peso no bento |
| `--fs-num` | `1.75rem` | `1.875rem` | número de cartão |
| `--danger-ink` | — | `var(--danger-text)` (`#fab3be`) | texto vermelho **sobre fundo vermelho suave**: `--danger` sobre `--danger-soft` dá 4,02:1 em `--surface-2` (falha) |
| `--track` | — | `.04em` | espaçamento dos rótulos em caixa alta (era `.08em` a `.12em` com 11 px) |
| `--layout-max` | — | `200rem` | teto de largura do bento sem coluna de log (32:9 e páginas sem console) |
| `--log-col` | — | `minmax(28rem, 40rem)` | coluna de log do ultrawide |
| `--good-glow`, `--warn-glow`, `--danger-glow` | — | `rgba(74, 222, 128, .45)`, `rgba(240, 180, 41, .45)`, `rgba(244, 103, 123, .45)` | o brilho do anel por estado; hoje é `rgba()` escrito em `anel.css` (B), que a regra «cor só em `tokens.css`» proíbe. B só pode usar token que exista, e `tokens.css` é de A: a lista fica fechada aqui |
| `--accent-pulse`, `--accent-pulse-fim` | — | `rgba(95, 212, 201, .3)`, `rgba(95, 212, 201, .12)` | o pulso do passo atual (`anel.css`, B), pelo mesmo motivo |

Cores que hoje estão escritas fora de `tokens.css` nos arquivos de A (`menu.css`, `layout.css`,
`entrada.css`) viram tokens com nome livre, criados pela própria A. **B não cria token:** se precisar de
uma cor que não está nesta tabela nem no `tokens.css` do M2, usa a mais próxima que existe e põe o pedido
no relatório.

Ficam como estão (o teste `tests/web/test_web_css.py::test_tokens_do_guia_e_tons_unificados` cobra):
`--bg #121826`, `--surface #1a2233`, `--surface-2 #212b40`, `--surface-3 #2b3650`, `--field #0f1522`,
`--text #e6eaf2`, `--text-dim #a4aec3`, `--text-col #95a0b8`, `--accent #5fd4c9`, `--accent-strong
#8ae6dd`, `--accent-fill #0a7d73`, `--accent-fill-hover #0b8378`, `--on-accent #ffffff`, `--good
#4ade80`, `--warn #f0b429`, `--danger #f4677b`, `--side-bg #020d1f`, `--side-text #d5ddec`, `--side-dim
#8492ae`, `--touch 2.625rem`, `--rail-width 4rem`, `--side-width 15.5rem`, os raios (`.5`, `.75`, `1rem`,
pílula), as sombras, os espaços e os tempos de movimento (`.15s`, `.22s`).

**Contraste conferido (WCAG 2.x, razão calculada sobre a cor composta).** Esta tabela vira teste
(`tests/arquitetura/test_css_contraste.py`, item 9): cada par precisa continuar acima do mínimo.

| Texto | Fundo | Razão | Mínimo | Onde |
|---|---|---|---|---|
| `--text` | `--bg` / `--surface` / `--surface-2` / `--field` | 14,70 / 13,19 / 11,73 / 15,14 | 4,5 | corpo |
| `--text-dim` | `--surface` / `--surface-2` / `--surface-3` / `--field` | 7,13 / 6,35 / 5,40 / 8,19 | 4,5 | secundário, etiqueta neutra |
| `--text-faint` (novo) | `--bg` / `--surface` / `--surface-2` / `--field` | 5,75 / 5,16 / 4,59 / 5,92 | 4,5 | dicas, rodapés |
| `--text-col` | `--surface-2` | 5,39 | 4,5 | títulos de coluna |
| `--on-accent` | `--accent-fill` / `--accent-fill-hover` | 5,01 / 4,63 | 4,5 | botão principal |
| `--accent` | `--surface` / `--bg` / `--side-bg` | 8,90 / 9,92 / 10,88 | 4,5 | links, ícones ativos |
| `--accent-strong` | `--accent-soft` sobre `--surface-2` | 7,32 | 4,5 | hover, etiqueta teal |
| `--good` / `--warn` | sua cor `-soft` sobre `--surface-2` | 6,16 / 5,85 | 4,5 | etiquetas verde e amarela |
| `--danger` | `--surface` / `--field` | 5,36 / 6,15 | 4,5 | botão perigo, linha ERROR do console |
| `--danger-ink` | `--danger-soft` sobre `--surface-2` / `--field` | 6,97 / 9,03 | 4,5 | etiqueta e botão perigo em hover, aviso de erro |
| `--good-text` / `--warn-text` / `--danger-text` / `--info-text` | a `-soft` da própria cor sobre `--surface` | 9,45 / 8,96 / 7,82 / ≥ 9,4 | 4,5 | texto dentro de aviso |
| `--side-text` / `--side-dim` | `--side-bg` | 14,24 / 6,21 | 4,5 | barra lateral |
| `--on-accent` | `--side-active` sobre `--side-bg` | 15,08 | 4,5 | item ativo do menu |
| `--text-dim` | qualquer `-soft` sobre `--surface-2` | 4,78 a 5,36 | 4,5 | texto secundário dentro de linha colorida, aviso ou etiqueta |
| `--text` | `-soft` de verde / amarelo / vermelho / teal sobre `--surface` e sobre `--surface-2` | 10,04 / 10,17 / 11,11 / 9,98 e 8,91 / 9,04 / 9,90 / 8,83 | 4,5 | linha colorida da tabela (com hover em `--surface-2`) e linha selecionada |

Regras que viram teste: `--text-faint` **nunca** sobre `--surface-3` (dá 3,90:1) **nem sobre fundo
`-soft`** (dá 3,45 a 3,87:1 sobre `--surface-2`; use `--text-dim`); `--danger` **nunca** como cor de
texto sobre `--danger-soft` (usa `--danger-ink`) **nem sobre `--surface-3`** (dá 4,05:1); botão desligado
(`opacity: .5`) é isento (WCAG 1.4.3, componente inativo). **Esmaecer conteúdo nunca usa `opacity` em
texto** (com `.55`, `--text-dim` cai a 2,97:1 e `--text` a 4,64:1 sobre `--surface-2`: o axe acusa): o
bloco «desatualizado», «varrendo» ou «incluindo» troca a cor do texto por `--text-dim` (≥ 5,40:1 em
qualquer superfície) e ganha borda tracejada; `opacity < 1` só vale em `:disabled`, `[aria-disabled]`,
decoração (`aria-hidden`) e animação de entrada. Bordas e ícones não textuais seguem 3:1
(`--accent-line` e as `-line` são decorativas: o estado nunca depende só da cor; ver item 6).

#### 2.2 Tipografia, espaço, forma e movimento

- Fontes locais do M0 (Sora 600/700, IBM Plex Sans 400–600, IBM Plex Mono 400/500/600), `font-display:
  swap`, preload de Plex Sans e Sora. Títulos com `letter-spacing: -.015em` e `text-wrap: balance`;
  números com `tabular-nums`.
- Escala: corpo `--fs-sm` (14 px), rótulos de seção e de cartão em caixa alta `--fs-min` com
  `--track`, título de painel `--fs-md` (16 px), título de página `--fs-xl` (28 px; 22 px em altura
  baixa), número `--fs-num` (30 px; 24 px em altura baixa).
- Espaço, raios e sombras: os tokens do M2. A profundidade vem do degrau de superfície, não de sombra.
- Movimento: só para estado vivo (anel que respira gravando, passo atual pulsando, faixa de
  reconexão); tudo some com `prefers-reduced-motion: reduce` (regra global de `base.css`, M2).

#### 2.3 Camadas e arquivos CSS (lista final, com dono)

Ordem das camadas: `@layer reset, tokens, base, layout, components, utilities;` (sem mudança). O
`app.css` só declara a ordem e importa, **nesta ordem**, cada arquivo na camada escrita aqui. Nenhum
arquivo passa de 320 linhas (teste novo do item 9).

| Arquivo | Camada | Dono | Conteúdo |
|---|---|---|---|
| `reset.css` | reset | A | M0, sem mudança |
| `tokens.css` | tokens | A | tokens (2.1), escalas `.escala-*`, degraus por largura, altura baixa |
| `base.css` | base | A | fontes, raiz em `%`, texto, links, ícones, foco, movimento reduzido |
| `acessibilidade.css` | base | C | `forced-colors`, `prefers-contrast: more`, linha da tabela com foco, região `#anuncio` |
| `layout.css` | layout | A | casca (grade do shell), área principal, cabeçalho da página, páginas soltas |
| `layout-gaveta.css` | layout | A | barra de topo e gaveta (< 47.5em) |
| `bento.css` | layout | A | mecânica do bento, áreas comuns (`cab`, `avisos`), faixas `f1`–`f5` sem página |
| `bento-gravacao.css` | layout | A | áreas da Gravação por faixa (3.3) |
| `bento-varredura.css` | layout | A | áreas da Varredura |
| `bento-paginas.css` | layout | A | áreas de Monitor, Log, Configurações e Ajuda |
| `bento-ultrawide.css` | layout | A | 21:9 e 32:9 (3.4); importado **depois** dos outros `bento-*` |
| `components/botoes.css` | components | A | botões; alvo de 42 px sempre |
| `components/campos.css` | components | A | campos, seleção, caixa de marcar; alvo de 42 px |
| `components/painel.css` | components | A | painel, cabeçalho, rodapé, rolagem interna |
| `components/numero.css` | components | A | cartões de número e a grade 4 → 2 → 1 |
| `components/etiqueta.css` | components | A | etiquetas (texto vermelho em `--danger-ink`) |
| `components/aviso.css` | components | A | avisos e faixas |
| `components/dialogo.css` | components | A | `<dialog>` |
| `components/barra-uso.css` | components | A | `<progress>` |
| `components/vazio.css` | components | A | estado vazio |
| `components/entrada.css` | components | A | página de entrada e de erro |
| `components/menu.css` | components | A | marca, caixa de estado, itens do menu, idioma, sair |
| `components/menu-trilho.css` | components | A | o trilho de ícones (47.5em a 68.74em) e as dicas |
| `components/anel.css` | components | B | anel e passos, com as cores por estado (item 4) |
| `components/console.css` | components | B | console, pausa, descrição do código no Log |
| `components/tabela.css` | components | B | tabela base, cabeçalho preso, ordenar |
| `components/tabela-prioridade.css` | components | B | colunas por prioridade, detalhe da linha, cartões (item 7) |
| `components/resultado.css` | components | B | faixa de resultado e aviso da varredura (sai de `telas.css`) |
| `components/estados.css` | components | B | fase, espera, parando, ocupado, desatualizado, somente leitura |
| `components/paginas.css` | components | B | o que é só de uma página: monitor (três áreas), log, horário, linha de ações (sai de `telas.css`) |
| `utilities.css` | utilities | A | utilitários (sem os mortos) |

**Sai:** `components/telas.css` (dividido em `resultado.css`, `estados.css` e `paginas.css`, área B).
**CSS morto que sai** (área A, conferido com busca nos templates e no JS): `.bento-inicio` e tudo o que
o cita em `bento.css`, `numero.css` e `painel.css`; `.bento-cabecalho`, `.bento-numeros`,
`.bento-aparelho`, `.bento-conexao`, `.bento-console`; `.numero-valor.relogio`; `.numero-nota`;
`.uso-texto`, `.uso.grande`, `.uso.atencao`, `.uso.cheia`; `.apagado`, `.pequeno-texto`, `.sem-quebra`,
`.numeros-fixos`; `.tabela .num`, `.tabela td .sub`, `.tabela tfoot td`. O ícone `inicio` de
`_icones.html` fica (o teste de ícones do M2 o pede; custa duas linhas). O teste de CSS morto do item 9
impede que voltem.

**Regras de CSS que viram teste** (item 9): toda regra em camada; medidas em `rem`, `em`, `%`, `fr`, `ch`, `cqi`,
`vh`/`dvh`, `deg`, `s`/`ms` ou número sem unidade, nunca `px`; propriedades lógicas; **nenhuma cor fora de `tokens.css`** (nem hex,
nem `rgb()`, nem `hsl()`, nem nome de cor; valem `transparent`, `currentColor`, `inherit` e as cores de
sistema dentro de `@media (forced-colors: active)`); `font-size` só por `var(--fs-*)` (exceções: a regra
da raiz em `base.css`, `calc(100% * var(--ui-scale) * var(--degrau))`; os `clamp()` de hoje em
`numero.css`, `campos.css` e `entrada.css` viram tokens `--fs-*` em `tokens.css`, com o mínimo do
`clamp` ≥ `.875rem`); nenhum `!important` fora do bloco de movimento reduzido de `base.css` **e do
`[hidden] { display: none !important; }` de `reset.css`** (M0: é ele que faz o atributo `hidden` vencer
`display: grid`/`flex`; sem ele `data-mostra`/`data-esconde` param de esconder); nenhum
`white-space: nowrap` em `.botao`, `.etiqueta`, `.menu-nome`, `.numero-rotulo` e `.marcar` (os textos em
inglês e os 35 % a mais quebram linha), **menos** no padrão de texto só para leitor de tela (bloco com
`clip-path: inset(50%)`, como o `.menu-nome` do trilho); `dense` nunca; cada seletor da lista de alvos
(item 6) tem `min-block-size: var(--touch)`.

#### 2.4 Ícones (parcial `_icones.html`, área A)

Os oito ícones pedidos pelo plano **já existem** desde o M2 (`fita`, `gravacao`, `varredura`, `monitor`,
`log`, `planilha`, `play`, `parar`), na caixa 24×24, só traço 1.8, pontas e junções redondas, desenhados
a 18 px (`.icone`, 1.125rem; 20 px no trilho). O M3 acrescenta, no mesmo estilo e na mesma macro
`icone(nome)`: `pausa` (duas barras), `relogio` (já existe), `erro` (círculo com X), `info` (círculo com
i), `teclado` (retângulo com teclas, para «Atalhos de teclado»), `detalhe` (chevron para baixo, o
`summary` do detalhe da linha), `desconectado` (nuvem cortada), `cadeado` (somente leitura). Ícone é
sempre `aria-hidden="true"` e vem com texto (visível ou `.sr-only`). O uso de cada um está no item 4.

### 3. Layout

#### 3.1 Shell (barra lateral), pela largura da janela (área A)

| Faixa da janela | Shell | Conteúdo da barra |
|---|---|---|
| < 47.5em (760 px) | barra de topo de 3.625rem + **gaveta** (até 19.375rem, fundo escuro atrás); sem JS por `#menu:target`, com JS por classe (fecha no X, no fundo e no Esc; a página não rola) | logo, «Archiver», versão, caixa de estado, menu com nomes, idioma, sair |
| 47.5em a 68.74em (760 a 1099 px) | **trilho de ícones de 4rem (64 px)** com o símbolo do Storio | símbolo; ponto «ao vivo»; ícones do menu com dica no hover e no foco; idioma `PT`/`EN`; sair. Os nomes ficam para o leitor de tela |
| ≥ 68.75em (1100 px) | **barra completa de 15.5rem** | logo (2.375rem de altura), pílula «Archiver» e versão; caixa «Acesso» com o papel e o ponto ao vivo; menu; idioma; sair |

A caixa de estado (barra completa e gaveta) passa a mostrar, além do papel e do «ao vivo», duas linhas
de situação (item 4.7): **P5** (`settings.ssh_text`, ex.: «Inativa (Local / AWSock)»; é o mesmo texto
de `connection.text`, mas `connection` não tem evento ao vivo no M2 e `settings` tem, com o `SETTINGS`)
e **Agendador** («Agendador ligado, {inicio} às {fim}» ou «Agendador desligado», de
`settings.scheduler_*`: duas `span` com `data-mostra`/`data-esconde="settings.scheduler_enabled"`, e
`{inicio}`/`{fim}` como `span` com `data-texto` para o JavaScript atualizar). No trilho elas viram a dica
do ponto. Enquanto o passo 0 de C não chegou, A escreve `estado("settings.ssh_text") if estado is defined
else app.settings.ssh_text` (com `StrictUndefined`, chamar um global que ainda não existe dá 500 em toda
página). Janela mínima do app: 800×600 (`app/desktop.py`, `WINDOW_MIN_SIZE`, já é assim); 784×530 é a
área útil dessa janela no Windows e precisa funcionar.

#### 3.2 Faixas do bento (container `principal`, área A)

O bento é uma grade com áreas nomeadas, por página e por faixa, **sem `dense`**, com o HTML na ordem de
leitura e de teclado (3.3 dá a ordem do HTML de cada página). As faixas são da **largura da área
principal**, em `rem`, por container query (`@container principal`), com recuo por `@media` dentro de
`@supports not (container-type: inline-size)`. A coluna da tabela abaixo é só para orientar.

| Faixa | Largura da área principal | Colunas | Recuo `@media` (janela) | Exemplos (tamanho da interface 100 %) |
|---|---|---|---|---|
| `f1` | < 40rem | 1 | < 47.5em | 390×844, 800×600 com 150 % |
| `f2` | 40rem a 83.99rem | 2 | 47.5em a 99.99em | 784×530, 800×600, 1024×768, 1280×600, 1366×768, 844×390 (trilho: 844 ≥ 760 px), zoom 200 % de 1280×800 (640 px = 40rem exatos, gaveta) |
| `f3` | 84rem a 133.99rem | 3 | 100em a 159.99em | 1600×900, 1920×1080, 1920×800 |
| `f4` | 134rem a 195.99rem | 4 | 160em a 239.99em | 2560×1440, 3440×1440 (sem ultrawide) |
| `f5` | ≥ 196rem | 5 | ≥ 240em | 3840×2160, 7680×4320 |

As faixas foram escolhidas para casar com o plano (≥ 1600, ≥ 2560 e ≥ 3840 px de janela ganham mais
colunas) já contando a barra de 15.5rem e os degraus de letra (`--degrau` 1.0625 a partir de 160em,
1.125 a partir de 240em, 1.25 a partir de 400em). Como a faixa é da área principal, o tamanho da
interface e o zoom mudam a faixa sozinhos (1920×1080 em 150 % cai em `f2`).

Conta conferida (largura da área principal = janela − barra; `rem` do container = 16 px × escala ×
degrau): 784 → 45rem; 800 → 46rem; 1280 → 64,5rem; 1366 → 69,9rem; 1600 → 84,5rem (`f3` por pouco);
1920 → 104,5rem; 2560 (degrau 1.0625) → 135,1rem (`f4` por 1,1rem); 3440 → 186,9rem; 3840 (degrau
1.125) → 197,8rem (`f5` por 1,8rem); 7680 (1.25) → 368,5rem. Os limites de `f4` e `f5` ficam a menos de
2rem da janela-alvo: quem mudar `--side-width`, `--rail-width` ou os degraus refaz esta conta.

**Teto de largura:** `.bento { max-inline-size: var(--layout-max); margin-inline: auto; }` em **toda**
página e faixa (sem teto, 7680×4320 dá colunas de 70rem). A única exceção é a Gravação no 32:9 (3.4),
que centraliza pela própria grade e leva `max-inline-size: none`.

**Linhas.** Toda linha é `auto`, menos a do console (Gravação) e a do histórico (Log), que são
`minmax(var(--console-min), 1fr)`: em `f3` ou mais e altura ≥ 50em a página da Gravação cabe na janela e
quem rola é o console. Onde o console ocupa várias linhas (Gravação em `f4`, `f5` e ultrawide; Log em
`f4`/`f5`), o `1fr` vai na **última** linha que ele ocupa, o bento ganha `min-block-size: calc(100dvh -
2 * var(--pad-page-block))` (recuo `100vh`) e a janela do console `min-block-size: 0; overflow: auto`:
sem isso a grade cresce com as linhas do console e nada «cabe na altura». **Altura baixa** (`max-height: 43.75em`): tokens compactos (M2), `--console-min:
11rem`, painéis com rolagem interna (`.painel-corpo` com `max-block-size: 60dvh` e recuo `60vh`), e a
página rola inteira (nunca corta botão). **Avisos vazios:** a área `avisos` é uma pilha (`div.area-avisos`)
e some com `.area-avisos:not(:has(> :not([hidden])))` (`display: none`), para não sobrar o vão da grade.

#### 3.3 Áreas de cada página em cada faixa

Ordem do HTML = coluna de `f1` (é a ordem de leitura e de tabulação). O cabeçalho da página sai da
macro `cabecalho()` de `_pagina.html` (A) já com a classe `area-cab`; a pilha de avisos é um
`<div class="area-avisos">` que cada página (B) põe em volta do `{% include "_avisos.html" %}`; os
demais blocos levam `area-<nome>` no próprio `section`. Nas outras faixas as áreas só
põem blocos lado a lado; nenhuma inverte a ordem de cima para baixo. `.` é célula vazia. (Nenhuma área
se chama `texto`: `.area-texto` já é o `textarea` de `campos.css`; e nenhum CSS usa `[class*="area-"]`.)
Lido linha a linha, da esquerda para a direita, cada faixa segue a ordem do HTML, **menos** a coluna
lateral que desce várias linhas (console da Gravação em `f4`/`f5`/ultrawide, histórico do Log em
`f4`/`f5`): é o padrão «barra lateral» e fica assim de propósito (risco anotado no item 10).

**Gravação** (`bento pagina-gravacao`). HTML: `cab`, `avisos`, `resultado`, `numeros`, `item`, `acoes`,
`agendador`, `console`, `config`. (No M2 a ordem era agendador → ações → configuração → console; o M3
põe Ações logo depois do item e a configuração carregada no fim.) No M2 a seção Ações só existe para
quem controla; no M3 **`section.area-acoes` sempre existe**: sem o papel de controle ela traz só a
etiqueta «Somente acompanhar» e a frase «Quem só acompanha não inicia nem para a gravação.» (sem
formulário), para a grade não ganhar buraco ao lado do item. Os botões «Iniciar»/«Simular» usam
`form="form-agendador"`, que mora no bloco seguinte (`agendador`): o atributo `form` vale em qualquer
ordem do HTML, então a troca de ordem não quebra o envio sem JavaScript.

```
f1: "cab" "avisos" "resultado" "numeros" "item" "acoes" "agendador" "console" "config"
f2: "cab cab" "avisos avisos" "resultado resultado" "numeros numeros"
    "item acoes" "item agendador" "console console" "config config"
f3: "cab cab cab" "avisos avisos avisos" "resultado resultado resultado" "numeros numeros numeros"
    "item item acoes" "item item agendador" "console console config"
f4: "cab cab cab cab" "avisos avisos avisos avisos" "resultado resultado resultado resultado"
    "numeros numeros numeros numeros" "item item acoes console" "item item agendador console"
    "config config config console"
f5: "cab cab cab cab cab" "avisos avisos avisos avisos avisos"
    "resultado resultado resultado resultado resultado" "numeros numeros numeros numeros console"
    "item item acoes agendador console" "item item config config console"
```

**Varredura** (`bento pagina-varredura`). HTML: `cab`, `avisos`, `aviso-varredura` (o `scan.notice`),
`entrada`, `progresso`, `numeros` (novo: os quatro cartões de `scan.counts`), `acoes` (a barra de ações da
tabela, que **sobe para antes** da tabela), `tabela`. Sem o papel de controle, `entrada` não existe e o
HTML traz no lugar um `div.area-entrada` com a etiqueta «Somente acompanhar» e o texto colado
(`scan.text_input`, em leitura), para a grade não ganhar buraco.

```
f1: "cab" "avisos" "aviso-varredura" "entrada" "progresso" "numeros" "acoes" "tabela"
f2: "cab cab" "avisos avisos" "aviso-varredura aviso-varredura" "entrada progresso"
    "entrada numeros" "acoes acoes" "tabela tabela"
f3: "cab cab cab" "avisos avisos avisos" "aviso-varredura aviso-varredura aviso-varredura"
    "entrada entrada progresso" "entrada entrada numeros" "acoes acoes acoes" "tabela tabela tabela"
f4: "cab cab cab cab" "avisos avisos avisos avisos" "aviso-varredura aviso-varredura aviso-varredura aviso-varredura"
    "entrada entrada progresso numeros" "acoes tabela tabela tabela"
f5: "cab cab cab cab cab" "avisos avisos avisos avisos avisos"
    "aviso-varredura aviso-varredura aviso-varredura aviso-varredura aviso-varredura"
    "entrada entrada progresso numeros numeros" "acoes tabela tabela tabela tabela"
```

Em `f4` e `f5` a barra de ações vira uma coluna (botões empilhados, largura total) à esquerda da tabela.

**Monitor P5** (`bento pagina-monitor`). HTML: `cab`, `avisos`, `status`, `comandos`, `resposta`,
`historico`.

```
f1: "cab" "avisos" "status" "comandos" "resposta" "historico"
f2: "cab cab" "avisos avisos" "status status" "comandos resposta" "historico historico"
f3: "cab cab cab" "avisos avisos avisos" "status comandos resposta" "historico historico historico"
f4 e f5 (4 colunas, com o teto --layout-max): "cab cab cab cab" "avisos avisos avisos avisos"
    "status comandos resposta historico"
```

**Log** (`bento pagina-log`; com `sem-nivel` na raiz quando quem vê não é o papel local). HTML: `cab`,
`avisos`, `filtro`, `nivel` (só local), `historico`. (No M2 o nível vinha depois do histórico; ele sobe
para que `f3` — «filtro filtro nivel» em cima do histórico — não ponha na tela, antes do histórico, um
bloco que vem depois dele no HTML e na tabulação.)

```
f1: "cab" "avisos" "filtro" "nivel" "historico"
f2: "cab cab" "avisos avisos" "filtro nivel" "historico historico"   (.sem-nivel: "filtro filtro")
f3: "cab cab cab" "avisos avisos avisos" "filtro filtro nivel" "historico historico historico"
    (.sem-nivel: "filtro filtro filtro")
f4: "cab cab cab cab" "avisos avisos avisos avisos" "filtro historico historico historico"
    "nivel historico historico historico"          (.sem-nivel: ". historico historico historico")
f5: "cab cab cab cab cab" "avisos avisos avisos avisos avisos" "filtro historico historico historico historico"
    "nivel historico historico historico historico" (.sem-nivel: ". historico historico historico historico")
```

**Configurações** (`bento pagina-configuracoes`). HTML: `cab`, `avisos`, `aparelho` (um `div` que leva o
painel «Este aparelho» e, quando existe, «Importar do Bufalos», um embaixo do outro), `interface`,
`depuracao`, `rede`, `senha`, `https`, `nivel`, `demais`. **Toda área sempre existe:** quem não é local vê
`senha` em leitura («Senha criada» / «Sem senha», de `settings.password_set`) e `nivel` em leitura (os
níveis de `settings.log_levels`), sem formulário. Porquê: a grade não ganha buraco e quem acompanha pela
rede vê a situação (nenhum segredo: o retrato já leva esses dois valores).

```
f1: "cab" "avisos" "aparelho" "interface" "depuracao" "rede" "senha" "https" "nivel" "demais"
f2: "cab cab" "avisos avisos" "aparelho aparelho" "interface depuracao" "rede senha" "https nivel"
    "demais demais"
f3: "cab cab cab" "avisos avisos avisos" "aparelho aparelho interface" "depuracao rede senha"
    "https nivel demais"
f4 e f5 (4 colunas, com o teto --layout-max): "cab cab cab cab" "avisos avisos avisos avisos"
    "aparelho aparelho interface depuracao" "rede senha https nivel" "demais demais demais demais"
```

**Ajuda** (`bento pagina-ajuda`). HTML: `cab`, `avisos`, `sobre`, `paginas`, `atalhos` (novo).

```
f1: "cab" "avisos" "sobre" "paginas" "atalhos"
f2: "cab cab" "avisos avisos" "sobre paginas" "atalhos atalhos"
f3, f4 e f5 (3 colunas, com o teto --layout-max): "cab cab cab" "avisos avisos avisos" "sobre paginas atalhos"
```

**Páginas de um bloco só** (`gravacao_confirmar`, `varredura_confirmar`, `varredura_copiar`, `encerrar`,
`encerrado`): `bento pagina-solo`, áreas `"cab" "avisos" "conteudo"` em toda faixa, com o conteúdo até
`48rem` e centralizado. `entrar.html` e `erro.html` não usam o shell (M0).

**Cartões de número** (Gravação e Varredura): grade própria no container `numeros`, **4 → 2 → 1, nunca
3 + 1**: ≥ 48rem quatro colunas; 22rem a 47.99rem duas; < 22rem uma; recuo `@media` em 75em e 40em. Na
Gravação, em `f5` e no ultrawide, os quatro ficam em uma linha.

#### 3.4 Ultrawide e 32:9 (`bento-ultrawide.css`, área A)

Ativa com `@media (min-aspect-ratio: 21/9) and (min-width: 150em) and (min-height: 37.5em)`: proporção
de ao menos 21:9 **e** janela de ao menos 2400 px **e** altura de ao menos 600 px (não ativa em janela
baixa nem em celular deitado). Vem depois das faixas no `app.css` e vence `f4`/`f5`.

- **Gravação:** a coluna de log é a quarta coluna, de cima a baixo, e a página cabe na altura (o console
  rola por dentro):
  ```
  grid-template-columns: repeat(3, minmax(0, 1fr)) var(--log-col);
  "cab cab cab console" "avisos avisos avisos console" "resultado resultado resultado console"
  "numeros numeros numeros console" "item item acoes console" "item item agendador console"
  "config config config console"
  ```
- **32:9** (`min-aspect-ratio: 32/9`, mesmas outras condições): a coluna de log mantém o teto de
  `40rem` e o bento fica centralizado entre o menu e o log:
  ```
  grid-template-columns: minmax(0, 1fr) repeat(3, minmax(0, 36rem)) minmax(0, 1fr) var(--log-col);
  ". cab cab cab . console" ". avisos avisos avisos . console" ". resultado resultado resultado . console"
  ". numeros numeros numeros . console" ". item item acoes . console" ". item item agendador . console"
  ". config config config . console"
  ```
- **Demais páginas:** a faixa normal (`f4`/`f5`) com `max-inline-size: var(--layout-max)` e
  `margin-inline: auto` na raiz do bento.

#### 3.5 Tamanho da interface

`html { font-size: calc(100% * var(--ui-scale) * var(--degrau)); }` (M2, sem mudança). Opções 90, 100,
115, 130 e 150 % (classe `escala-<n>` no `<html>`), escolhidas em Configurações → Interface (só o papel
local grava). **Mudança do M3:** `web/templating.py` entrega `escala = ui_scale(settings.web_ui_scale)`
só quando `access.is_local`; para `remote_*` é sempre `100` (decisão do item 1). Tudo em `rem`, então a
escala muda letra, espaço, alvo e faixa juntos; zoom de 200 % do navegador dobra o texto porque a raiz
está em `%` (teste do item 9).

### 4. Estados desenhados

#### 4.1 Mecanismo: como o servidor e o JavaScript escolhem o estado

Atributos novos no contrato do item 7.1 do M2 (cada linha diz quem implementa):

| Atributo | Efeito | Quem implementa |
|---|---|---|
| `data-marca="nome:caminho nome2:caminho2 …"` | para cada par, grava no próprio elemento `data-<nome>="<valor>"`, com o valor do caminho no retrato: texto como está, `true`/`false` para booleano, `""` para `null`/ausente (inclusive caminho que passa por `null`, como `flow.result.level` sem resultado). É o gancho do CSS para estados que dependem de mais de um valor. **`nome` é só minúsculas ASCII e `-`, e nunca um atributo que já tem significado**: `texto`, `valor`, `anel`, `mostra`, `esconde`, `mostra-igual`, `liga`, `desliga`, `marcado`, `campo`, `estado`, `estado-valor`, `passos`, `passo`, `recarrega`, `preserva`, `vivo`, `pagina`, `cursor`, `topicos`, `marca`, `traduz`, `conexao`, `monitor`, `t-*` (o teste de B cobra) | `vivo.js` (C); no servidor, a macro `marca` (B) |
| `data-traduz` | junto com `data-texto`: o texto vem do código de texto (item 5), no idioma da página; sem código, vale o texto em português. **Enquanto o catálogo não chegou**, o `vivo.js` não toca no elemento (fica o texto que o servidor já traduziu), para a página não piscar em português | `vivo.js` (C) |
| `data-data-hora="caminho"` | `textContent` = data e hora do valor ISO, no formato do idioma (`27/11/2026 às 14:05` / `Nov 27, 2026, 2:05 PM`) | `vivo.js` (C) |
| `data-anuncia="passo\|percentual"` + `data-anuncia-rotulo` | o elemento avisa a região `#anuncio` (item 6.3) | `anuncio.js` (C) |
| `data-pausa="#id"` | botão que pausa e retoma o console `#id` (item 8, pendência 5) | `console.js`/`log.js` (B) |
| `data-navegavel` | tabela com navegação por setas (item 6.4) | `teclado.js` (C) |
| `data-foco-busca` | campo que recebe o foco com a tecla `/` (item 6.5) | `teclado.js` (C) |
| `data-tentar-agora` | botão da faixa de desconectado que chama de novo o servidor (4.7) | `vivo.js` (C) |

O servidor escreve os **mesmos** atributos `data-<nome>` já preenchidos (macro `marca(app, pares)` em
`_estados.html`, área B, que lê o caminho no retrato com a mesma regra), então **sem JavaScript a página
nasce no estado certo** e o CSS desenha igual. Com JavaScript, cada retrato novo reaplica. O CSS dos
estados (`estados.css`, `anel.css`, `resultado.css`, área B) só lê `data-<nome>`; nenhuma classe de estado
é trocada por JavaScript.

#### 4.2 Gravação: bloco «Item atual» (`section.area-item#item-atual`)

`data-marca="fase:flow.phase resultado:flow.result.level espera:flow.waiting.variant
parando:flow.stop_requested ocupado:flow.busy falhou:flow.step_failed"`.

| Estado | Condição (`data-*`) | Desenho |
|---|---|---|
| Ocioso | `fase="idle"`, `resultado=""` | etiqueta neutra «Ocioso»; anel cinza (`--surface-3`) em 0 %; passos apagados; frase `flow.status_text` («Aguardando início do processo...») |
| Preparando | `fase="preparing"` | etiqueta amarela «Preparando» com ponto pulsando; anel com traço teal parcial girando devagar (parado com movimento reduzido); passo atual (`conexao` ou `planilha`) pulsando |
| Gravando | `fase="running"` | etiqueta teal «Gravando»; anel teal com a porcentagem e brilho que respira; passos feitos com ✓ teal, atual pulsando, futuros apagados; `<progress>` do item |
| Espera do agendador | `fase="waiting"` + `espera` | etiqueta «Espera do agendador» e, abaixo da frase, o **cartão de espera** (`div.espera`) com ícone `relogio`, a janela «De {start} até {end}» e a hora da última checagem (`flow.waiting.now`). Por variante: `outside` neutro («Fora da janela»); `paused` amarelo («Horário limite atingido»); `idle` teal («Fila vazia, vigiando a planilha»); `retry` amarelo com ícone `desconectado` («Tentando reconectar em 5 minutos»). O texto longo do legado continua em `flow.status_text` |
| Parando | `parando="true"` | faixa amarela dentro do bloco com `flow.stop_text`; no bloco Ações, o botão «Parar» some e aparece «Parando…» desligado (item 4.3) |
| Concluído | `fase="idle"`, `resultado="ok"` | anel verde a 100 % com ícone `check` no lugar do número; passos todos ✓ verdes |
| Concluído com alerta | `resultado="alerta"` | anel amarelo com `alerta`; passos ✓ amarelos |
| Erro | `resultado="erro"` | anel vermelho com ícone `erro`; o passo de `falhou` com X vermelho e o rótulo «Falhou aqui» (`.sr-only` + visível); os seguintes apagados |
| Parado | `resultado="parado"` | anel cinza com ícone `parar`; passos como ficaram |
| Sem pendências | `resultado="info"` | anel cinza com `info`; passos apagados |

Abaixo do anel, a linha «Job» (`flow.job_id`, mono) com a etiqueta «Job ID deduzido» (M2) e o **modo**
da execução: etiqueta `flow.mode_label` (traduzida, item 5) com `data-mostra="flow.mode"`, vermelha para
`live`, teal para as simulações (`data-marca="modo:flow.mode"`).

#### 4.3 Gravação: Ações, agendador, números, console e configuração

- **Ações** (`section.area-acoes`, `data-marca="ocupado:flow.busy parando:flow.stop_requested
  somente-leitura:warnings.pend03"`): «Iniciar gravação real» (principal, ícone `play`) desligado com
  `flow.busy`; «Simular gravação» e «Simular gravando na planilha» (só `debug` e papel local, item 8.7);
  «Parar» (perigo, ícone `parar`, `data-liga="flow.busy"` e `data-esconde="flow.stop_requested"`) e,
  no mesmo lugar, `<button disabled data-mostra="flow.stop_requested">` «Parando…»; a caixa «Processar
  Logado»; «Encerrar» (local, janela). Com `somente-leitura="true"` o bloco ganha borda vermelha e a nota
  «Planilha em somente leitura: a confirmação pede um aviso a mais.» (ícone `cadeado`).
- **Agendador** (`section.area-agendador`, `data-marca="ativo:settings.scheduler_enabled"`): etiqueta
  «Ligado» (verde) / «Desligado» (neutra) no cabeçalho; os campos com a máscara rica (item 8.6) e o erro
  em linha («Use HH:MM, de 00:00 a 23:59.»). Quem só acompanha vê os valores (M2).
- **Números** (`section.area-numeros`): os quatro cartões do M2; com `fase="running"` o rótulo ganha o
  ponto teal pulsando; com `resultado="erro"` o cartão «Progresso geral» ganha a versão de erro do
  componente (`.numero.erro`, borda e gradiente vermelhos).
- **Console** (`section.area-console`): cabeçalho com a contagem, o botão «Pausar»/«Continuar»
  (`data-pausa="#console-rolagem"`, `aria-pressed`, `so-com-js`) e, pausado, a etiqueta «{n} linhas
  novas». Vazio: o `vazio` do M2.
- **Configuração carregada** (`section.area-config`): `dl.pares` do M2; `settings.ssh_text` traduzido.

#### 4.4 Faixa de resultado final (`section.area-resultado#resultado`)

Fica até ser dispensada (o estado é do servidor, M2). `data-marca="nivel:flow.result.level"`. Desenho:
ícone por nível (`check` ok, `alerta` alerta, `erro` erro, `parar` parado, `info` info), título
(`flow.result.title`, traduzido), corpo (`flow.result.text`, traduzido, quebras preservadas), linha
«Terminou em {data e hora}» (`data-data-hora="flow.result.finished_at"`), e, com `nivel="erro"` e
`flow.step_failed`, a linha «Passo que falhou: {passo}» (sete `span` com
`data-mostra-igual="flow.step_failed:<passo>"`, os nomes do M2). Botão «Dispensar» (só quem controla).
Cores: ok verde, alerta amarelo, erro vermelho, parado neutro (`--surface-2` e borda forte), info teal.
`role="status"` (nunca `alert`: aparece sozinho, sem ação da pessoa).

#### 4.5 Varredura

`#pagina` leva `data-marca="fase:scan.phase ocupado:scan.busy incluindo:scan.inserting"`.

| Estado | Condição | Desenho |
|---|---|---|
| Nunca varreu | `scan.scan_no == 0` | `vazio` «Nenhuma varredura ainda» (M2); números em «--» |
| Varrendo | `fase="scanning"` | barra de progresso animada; frase `scan.status_text` traduzida; tabela antiga esmaecida (texto em `--text-dim` e borda tracejada, **sem `opacity`**: com `.55` o texto cai abaixo de 4,5:1, item 2.1), `aria-busy="true"` na seção da tabela e os botões de seleção desligados (`data-desliga="scan.busy"`) |
| Concluída | `fase="done"` | barra cheia; números de `scan.counts`; tabela |
| Concluída sem pastas | `fase="done"` e `scan.total == 0` | `vazio` «Nenhuma pasta encontrada» |
| Erro | `fase="error"` | aviso da varredura vermelho (`scan.notice`), barra parada em vermelho |
| Incluindo | `incluindo="true"` | botão «Adicionar selecionadas na planilha» vira «Adicionando…» desligado; tabela travada como em «Varrendo» |
| Inclusão concluída / com erro | `scan.notice.level` `ok` / `erro` | aviso da varredura verde / vermelho, até dispensar |
| Linha sem prova (PEND-01) | `row.unproven` | etiqueta «sem fita nem data» (M2) e borda amarela tracejada |

#### 4.6 Monitor P5, Log, Configurações e Ajuda

- **Monitor:** o retrato do monitor não é `app`, então **não** usa `data-marca`: o servidor escreve
  `data-job="{{ monitor.active_job_id }}"` em `#pagina` (B) e `monitor.js` (B) regrava o mesmo atributo a
  cada `/api/monitor` (vazio = sem job). Com job, o painel de status ganha borda teal e a
  etiqueta «Job ativo». As três áreas (item 11, PAR-264): comandos em mono verde (`--good` sobre
  `--field`, 10,47:1), resposta em `--text`, histórico em `--text-dim`, cada uma com rolagem própria e
  altura da linha da grade. Vazio: os textos do serviço (M2).
- **Log:** ao vivo/pausado (item 8.5); filtro sem resultado: `vazio` «Nenhuma linha com esse filtro»;
  ao vivo só sem filtro (nota «Ao vivo só sem filtro» quando há filtro).
- **Configurações:** gravação só na memória (`settings.write_failed`) vira aviso amarelo no topo do
  bloco que gravou e na pilha de avisos; sem `config.ini`, `aparelho` traz o bloco de importação em
  destaque (borda amarela).
- **Ajuda:** sem estados.

#### 4.7 Estados globais (toda página)

| Estado | De onde vem | HTML / desenho | Quem escolhe |
|---|---|---|---|
| Desconectado, tentando de novo | cliente de eventos em `reconectando` (M0) | `<html data-conexao="reconectando">`; faixa `#faixa-desconectado` (M2, em `_avisos.html`, B) com ícone `desconectado` e duas `span`: `.faixa-curta` «Desconectado do servidor, tentando de novo…» e `.faixa-longa` «Sem conexão com o Storio-Archiver. A página volta sozinha quando ele responder.», mais `<button type="button" class="botao pequeno so-com-js" data-tentar-agora>` «Tentar agora». Depois de 30 s seguidos em `reconectando`, o valor vira `sem-resposta`: o CSS troca a curta pela longa e mostra o botão. Nos dois valores os blocos ao vivo ficam **esmaecidos sem `opacity` em texto** (2.1) e o cabeçalho mostra a etiqueta `span.etiqueta.atencao.etiqueta-desatualizado` «Desatualizado» (escrita por A em `cabecalho()`, escondida por padrão) | `vivo.js` (C) grava `data-conexao` no `<html>` (`conectado`, `reconectando`, `sem-resposta`, `parado`), conta os 30 s e liga `[data-tentar-agora]` (fecha e abre de novo o cliente de eventos); o `hidden` da faixa sai do M2 e quem mostra/esconde é o CSS de `estados.css` (B) por `html[data-conexao]` |
| Parte do retrato que falhou | `app.degraded` (item 8.1) | aviso amarelo na pilha: «Parte desta página não pôde ser lida agora. Os valores mostrados podem estar desatualizados; o detalhe ficou no log.» (`data-mostra="degraded"`). `degraded` só chega no retrato inteiro (página, `/api/state` e o reset do cliente), não nos eventos `FLOW`/`SCAN`/`SETTINGS`: com JavaScript, o aviso fica até a próxima recarga ou reset (limite aceito) | servidor (`Services.snapshot`) |
| Sessão expirada | `401` com `expired` na API, ou cookie vencido | `/entrar?expirou=1`: aviso amarelo com o título novo «Sua sessão expirou» e o texto que o M2 já mostra (`routes/auth.py::EXPIRED`, «A página ficou aberta por muito tempo. Tente de novo.», área C, **sem mudança**) no cartão de entrada | M2 (middleware); título e desenho em `entrar.html` (B) |
| Somente acompanhar (papel) | `acesso.can_control` falso | etiqueta «Somente acompanhar» no cabeçalho da página **e** na caixa de estado da barra; sem formulários de ação (M2) | servidor |
| Planilha em somente leitura (PEND-03) | `warnings.pend03 is True` | aviso vermelho (M2) com ícone `cadeado`; Ações com borda vermelha (4.3); confirmação com o aviso | servidor e `data-mostra` |
| Conexão sem criptografia | `inseguro` | faixa do M2 no topo | servidor |
| Configuração ausente | `settings.config_exists` falso | aviso do M2 com o link | servidor e `data-esconde` |
| Mensagem de retorno | sessão (M2) | aviso por nível, `role="alert"` só para erro | servidor |

#### 4.8 Quem escreve o quê

O HTML de cada estado (templates) e o CSS dos estados são da área B; `data-marca`, `data-traduz`,
`data-data-hora`, `data-anuncia`, `data-conexao` e o `vivo.js` são da área C; tokens, ícones e
componentes genéricos usados pelos estados (`.numero.erro`, `.etiqueta.*`, `.aviso.*`) são da área A.
Os retratos de exemplo de cada estado (para testes, `dev_app.py` e o roteiro) ficam em
`tests/web/estados_exemplo.py` (área B; é **dado de teste**, sem lógica: C e A só chamam `retrato`):
`ESTADOS: dict[str, dict]` com as chaves `ocioso`, `preparando`,
`gravando`, `espera-outside`, `espera-paused`, `espera-idle`, `espera-retry`, `parando`, `concluido`,
`alerta`, `erro`, `parado`, `sem-pendencias`, `varrendo`, `varredura-concluida`, `varredura-erro`,
`incluindo`, `somente-leitura`, `degradado`; cada valor é um `app` completo (todas as chaves do retrato de
`FakeServices`), e `retrato(nome: str) -> dict` devolve uma cópia.

### 5. Idioma

#### 5.1 Textos de estado: código + parâmetros, sem mudar o português

O português continua sendo a chave (M0) e os retratos continuam trazendo o texto exato do legado (os
golden e a paridade não mudam). O que o M3 acrescenta é um **par código + parâmetros** para cada texto de
estado, calculado **a partir do próprio texto** por um módulo puro de `services/`, e entregue pela web
numa chave nova `i18n` dentro de cada parte do retrato.

```python
# services/text_codes.py  (NOVO, área C; puro: só lê constantes, sem estado, sem log)
Segment = tuple[str, dict[str, str]]                     # (código, parâmetros já formatados)
TEMPLATES: dict[str, str]                                # código -> modelo em português (str.format)
FIELDS: dict[str, tuple[str, ...]]                       # "flow.status_text" -> códigos candidatos, na ordem
def match(field: str, text: str) -> list[Segment]        # [] se nenhum modelo casa; texto com "\n" entre
                                                         # segmentos só para os campos de várias linhas
def render_pt(segments: list[Segment]) -> str            # junta os modelos preenchidos com "\n"
def describe(part: str, value: dict[str, Any]) -> dict[str, list[list[Any]]]
    # {"status_text": [["flow.status_text.item", {"index": "2", "total": "5"}]], "result.title": [...]}
```

- **Como casa:** cada modelo vira uma regex na carga do módulo (constante de módulo, calculada sem
  efeito colateral), com `{nome}` → `(?P<nome>.+?)` e o resto escapado, ancorada no começo e no fim. Os
  candidatos de cada campo são testados na ordem de `FIELDS` (os textos fixos antes dos modelos com
  campo). Os parâmetros são **os pedaços do próprio texto**, como strings: `render_pt(match(f, t)) == t`
  para todo texto que casa (é a propriedade que o teste cobra; com isso o português nunca muda).
- **O que não casa** (um `format_eta` `"05:12"`, um número puro, um texto que o legado montou com dados
  da planilha) não tem código: a tela mostra o texto como veio. Isso vale também para os textos neutros
  (`overall_text`, `speed_text` com número, `size_text` `"-- / --"`).
- **Os modelos vêm das constantes**, nunca copiados à mão quando há constante: `services.flow_texts.*`,
  `services.scan_state.STATUS_*`/`TITLE_*`, `archive.flow.MODE_*`, `p5.tracker.IDLE_ACTION`; os textos
  que o `scanner/`, o `p5/tracker.py` («Monitorando Job …») e o `services/monitor_service.py` («Ação:
  …», «Servidor: …», «Última atividade: …», «Job Ativo: …») montam com f-string são reescritos
  como modelo em `text_codes.py`, e um teste lê o código-fonte de `scanner/` e confere que todo texto de
  progresso e de resumo de lá tem modelo (item 9).

`web/state_texts.py` (NOVO, área C) faz a ponte com a tela:

```python
def with_texts(app: dict[str, Any]) -> dict[str, Any]
    # cópia rasa de `app` em que flow, scan, settings e connection ganham "i18n" = describe(parte, valor);
    # parte vazia ou que já tem "i18n" fica como está (idempotente)
def part_with_texts(part: str, value: dict[str, Any]) -> dict[str, Any]   # o mesmo para uma parte só
def state_text(app: dict[str, Any], path: str, t: Texts) -> str
    # texto do caminho (ex.: "flow.status_text") no idioma de `t`: usa o i18n da parte se houver; sem
    # i18n, calcula na hora com match(); sem modelo que case, o valor cru (o português)
def cell_text(value: str, t: Texts) -> str        # células da tabela da varredura (5.2)
def log_code(line: str) -> str                    # código de uma linha do ingest.log ("" se não houver)
def code_description(code: str, lang: str) -> str # descrição do catálogo logs.codes no idioma ("" se não houver)
def catalog(lang: str, t: Texts) -> dict[str, Any]
    # {"lang", "textos": {código: modelo no idioma}, "codigos": {código de log: descrição}} (codigos só em en-US)
```

**Onde a web acrescenta `i18n`** (área C): `Pages.render` aplica `with_texts` ao `app` do contexto (o
lido no `_live` ou o que a rota passou); `GET /api/state` devolve `"app": with_texts(...)`; `web/sse.py`
aplica `part_with_texts` em `data.flow`, `data.scan` e `data.settings` dos eventos `FLOW`, `SCAN` e
`SETTINGS` ao serializar (cópia; o evento do barramento não é alterado), tanto no SSE quanto em
`GET /api/events`; `GET /api/monitor` e a página `/monitor` (`routes/monitor.py`, C) entregam
`part_with_texts("monitor", retrato)` (o retrato ganha a chave `i18n` no primeiro nível; a
`fingerprint` não muda, porque é calculada antes); o `409` em JSON (`web/actions.py`, área B) chama `with_texts`. **Nenhum serviço conhece
`i18n`**: é chave da web, acrescentada ao retrato de contrato. A tradução não depende do idioma de quem
publicou o evento: código e parâmetros são iguais para todos; cada cliente traduz no seu idioma.

**Tradução na tela:**

- **Globais de template** (área C, em `templating.py`, presos ao `app`, ao `t` e ao idioma do pedido):
  `estado(caminho, raiz=None) -> str` = `state_text(raiz or app, caminho, t)` e `descricao_codigo(linha) -> str` =
  `code_description(log_code(linha), lang)` (vazio em português).
- **Caminho de pasta** (M4, `templating.py`): o global `caminho(valor) -> Markup` = `path_breaks(valor)`
  escapa o caminho e põe `<wbr>` depois de cada `\` e `/`, para a linha quebrar no separador e não no meio
  de um nome (pasta de dados em Configurações e na Ajuda).
- **Sem JavaScript / página renderizada:** o global de template `estado(caminho)` (área C, em
  `templating.py`, já preso ao `app` e ao `t` do pedido) devolve `state_text(app, caminho, t)`. Os
  templates (área B) trocam `{{ flow.status_text }}` por `{{ estado("flow.status_text") }}` e marcam o
  elemento com `data-texto="flow.status_text" data-traduz`.
- **Com JavaScript:** `GET /api/textos` (área C, papel `view`, JSON `catalog(lang, t)`, cabeçalho
  `Cache-Control: private, max-age=86400`; a URL leva a versão) é lido uma vez por página pela URL de
  `#pagina[data-textos-url]` (`/api/textos?v={versao}`; o idioma é o da sessão). `textos.js` (área C):

  ```js
  export async function carregarTextos(url)            // Promise<{lang, textos, codigos}>; falha → catálogo vazio
  export function textoDe(app, caminho, catalogo)      // string traduzida, ou null se não há i18n para o caminho
  export function formatar(modelo, args)               // troca {nome}; nome sem valor fica como está
  export function descricaoDoCodigo(catalogo, codigo)  // "" se não houver
  export function formatarDataHora(iso, lang)          // Intl.DateTimeFormat no formato do guia
  ```

  `vivo.js` usa `textoDe` para todo `data-texto` com `data-traduz` (o caminho dentro de `i18n` é o
  caminho do texto sem a primeira parte: `flow.result.title` → `app.flow.i18n["result.title"]`); sem
  catálogo ou sem código, usa o texto cru (o português), como no M2. No Monitor, `monitor.js` (B) traduz
  as quatro linhas com `textoDe({monitor: retrato}, "monitor.<chave>", catalogo)` (o `i18n` vem em
  `/api/monitor`); a página renderizada usa `estado("monitor.<chave>", {"monitor": monitor})`.

**Códigos de texto** (nome: `<parte>.<campo>[.<variante>]`, só minúsculas ASCII, `_` dentro do segmento;
a parte é `flow`, `scan`, `settings`, `connection` ou `monitor`). Lista fechada do M3 (o modelo de cada
um é a constante citada ou o texto do legado do item 2 do M2):

| Campo | Códigos |
|---|---|
| `flow.item_title` | `flow.item_title.idle`, `.item` (`{name}`), `.scheduler` |
| `flow.status_text` e `flow.waiting.text` | `flow.status_text.idle`, `.item` (`{index}`, `{total}`), `.scanning` (`{files}`), `.job` (`{job_id}`), `.progress` (`{pct}`, `{elapsed}`), `.finished`; `flow.wait.outside`, `flow.wait.paused`, `flow.wait.idle`, `flow.wait.retry` (`{start}`, `{end}`, `{now}`) |
| `flow.size_text` | `flow.size_text.value` (`{size}`, `{files}`; o `arq` do legado vira `files`) |
| `flow.speed_text` | `flow.speed_text.waiting` |
| `flow.eta_text` | `flow.eta_text.idle`, `.done`, `.waiting` (`{start}`) |
| `flow.stop_text` | `flow.stop_text.after_item`, `.safe_point` |
| `flow.mode_label` | `flow.mode_label.live`, `.dryrun`, `.dryrun_sheet` |
| `flow.inferred_text` (várias linhas) | `flow.inferred.line` (`{index}`, `{name}`, `{job_id}`), um segmento por linha |
| `flow.result.title` | `flow.result.title.success`, `.no_work`, `.stopped`, `.critical` |
| `flow.result.text` | `flow.result.text.success`, `.no_work_logado`, `.no_work`, `.stopped`, `.critical` (`{success}`, `{errors}`) |
| `scan.status_text` | `scan.status_text.ready`, `.connecting`, `.querying`, `.catalog` (`{total}`), `.crossing` (`{index}`, `{total}`, `{name}`), `.finished`, `.summary` (`{total}`, `{logged}`, `{pending}`, `{in_sheet}`), `.error` (`{error}`), `.inserting` (`{n}`), `.inserted` (`{count}`), `.insert_failed` (`{message}`) |
| `scan.selection_text` | `scan.selection_text` (`{selected}`, `{total}`) |
| `scan.export_text` | `scan.export_text.selected` (`{n}`), `scan.export_text.all` (`{n}`) |
| `scan.notice.title` / `scan.notice.text` | `scan.notice.title.scan_error`, `.insert_done`, `.insert_error`; `scan.notice.text.scan_error` (`{error}`), `.insert_done` (`{count}`), `.insert_error` (`{message}`) |
| `settings.ssh_text` e `connection.text` | `settings.ssh_text.on` (`{user}`, `{host}`), `settings.ssh_text.off` |
| `connection.action` | `connection.action.idle` (`p5.tracker.IDLE_ACTION`), `.connect` (`p5.ops.connection.ACTION`), `.tape` (`{plan}`; o «Validando fita e espaço em disco no Plano …» de `p5/ops/tape_space.py`), `.submit` (`{folder}`, `{plan}`; o «Submetendo arquivamento da pasta … no Plano …» de `p5/ops/submit.py`; os três acrescentados pelo integrador, e `monitor.action_text` ganha os mesmos três com «Ação: » na frente), `.catalog` (`{total}`; `scanner.catalog.action_text`, «Consultando catálogo P5 para {total} item(ns)»), `.job` (`{job_id}`, `{status}`, `{pct}`; o «Monitorando Job …» de `p5/tracker.py`, com `{pct}` já formatado) |
| `monitor.action_text` | `monitor.action_text.idle`, `.catalog` (`{total}`), `.job` (`{job_id}`, `{status}`, `{pct}`), `.other` (`{action}`, o nome cru do P5; fica em português dentro da frase traduzida) |
| `monitor.server_text` | `monitor.server_text` (`{ip}`, `{volume}`) |
| `monitor.activity_text` | `monitor.activity_text.waiting`, `.last` (`{time}`, `{status}`) |
| `monitor.job_text` | `monitor.job_text.none`, `.active` (`{id}`, `{status}`, `{pct}`, `{speed}`) |

O que **não** é traduzido, de propósito: o conteúdo das três áreas do Monitor (`commands_text`,
`output_text`, `history_text`: são Tcl e saída crua do P5; o «Copiar» copia o que o P5 recebeu); as
linhas do log e do console (técnicas, em português, como diz o plano); dados da planilha (status
`Processar`, `Concluido`, `AutoLogagem`, nomes de pasta, caminhos); mensagens de exceção dentro de
`{error}`/`{message}`.

#### 5.2 Tabela, Log e mensagens

- **Títulos de coluna:** `t(coluna.title)` (os oito de `scanner.summary.TABLE_HEADINGS` fora o `sel`
  entram em `estados.json`; a 1ª coluna continua mostrando `t("Sel.")`, chave que **já existe** em
  `app.json` — o `"[✓] Sel"` do legado não aparece na tela e não entra no catálogo).
- **Células** (`cell_text`): tradução exata de `Não Logado` e `Não Cadastrado`; prefixo `Logado` (o resto
  fica: `Logado (VOL01)` → `Logged (VOL01)`) e prefixo `Erro P5: ` (o resto é a mensagem do P5). Todo o
  resto passa como veio. A tabela só é renderizada no servidor (as linhas não vão em evento, M2), então
  não há tradução de célula no JavaScript.
- **Página Log em inglês:** cada linha continua em português (técnica) e ganha, embaixo, a descrição do
  código (`code_description(log_code(linha), "en-US")`, das fichas `en` de `logs/codes.py`, que já
  existem para os 309 códigos) em `span.log-descricao`. Em português não há segunda linha. No ao vivo
  (`log.js`), o `LOG_LINE` já traz `code` e a descrição vem de `catalogo.codigos`.
- **Mensagens de retorno** que repetem texto de estado (o «Parar» mostra `flow.stop_text`): `t(texto)`
  já traduz, porque a chave em português entra no catálogo.

#### 5.3 Catálogo e regra de nomes

- **Um arquivo por área em `web/locales/en/`** (o `i18n.load_catalog` já junta todos os `*.json` da
  pasta e recusa a mesma chave com traduções diferentes): `app.json` (área B: tudo das páginas, o que já
  existe hoje; tem 297 linhas, então B abre `telas.json` — também dele — quando o `app.json` passaria de
  320), `casca.json` (área A: shell, menu, base, atalhos), `estados.json` (área C: os modelos de
  `TEMPLATES`, as palavras de `cell_text`, os títulos de coluna, os textos de acessibilidade e de
  `/api/textos`). **Uma chave mora em um arquivo só**: antes de acrescentar, procure na pasta; se já
  existe, use sem repetir. Chave que ficou sem uso sai do arquivo do dono; se o dono é outra área, vai
  no relatório para o integrador.
- **A chave é o português** (M0). Os modelos de estado entram no catálogo pelo **modelo em português**
  (ex.: `"Item {index} de {total} sendo processado..."` → `"Processing item {index} of {total}..."`);
  `/api/textos` devolve `{código: t(TEMPLATES[código])}`. Os campos `{nome}` da tradução são os mesmos
  do original (teste do M2, estendido a todos os arquivos).
- Voz: o glossário de `docs/traducao.md` do Storio e o guia (seção 10). «Job ID», «P5», «LTO»,
  «AutoLogagem», «Archiware», «Storio» não se traduzem. Só a primeira letra maiúscula também em inglês
  («Start real recording», «Scan and compare»).

**Chaves novas do M3** (texto em português, exato; a área dona escreve a tradução):

- **A (`casca.json`):** «Situação», «P5», «Agendador ligado, {inicio} às {fim}», «Agendador desligado»,
  «Atalhos de teclado», «Mostrar os atalhos», «Ir para a Gravação», «Ir para a Varredura», «Ir para o
  Log», «Ir para as Configurações», «Ir para a Ajuda», «Ir para o Monitor P5», «Ir para a busca», «Fechar
  o diálogo ou a gaveta», «Mover entre as linhas da tabela», «Primeira e última linha», «Marcar ou
  desmarcar a linha», «Etapa: {passo}», «{rotulo}: {pct}%», «Desatualizado», «Fechar» (o botão do
  diálogo `#atalhos`), «Atalhos de uma tecla ligados» (6.5).
- **B (`app.json`):** «Simular gravando na planilha», «Ignorar o agendador nesta simulação», «A
  simulação grava Processando, o job 99999 e Concluido de verdade na planilha. Use só em uma aba de
  teste.», «Entendi: a planilha vai ser alterada», «Parando…», «Adicionando…», «Ligado» («Desligado» já
  existe em `app.json`),
  «Fora da janela», «Horário limite atingido», «Fila vazia, vigiando a planilha», «Tentando reconectar em
  5 minutos», «De {inicio} até {fim}», «Última checagem: {hora}», «Terminou em {quando}», «Passo que
  falhou: {passo}», «Falhou aqui», «Planilha em somente leitura: a confirmação pede um aviso a mais.»,
  «Pausar», «Continuar», «{n} linhas novas», «1 linha nova», «Ao vivo só sem filtro», «Volta para {nivel}
  às {hora}», «Por quanto tempo», «Até fechar o app», «15 minutos», «1 hora», «4 horas», «Voltar ao padrão
  agora», «Total», «Já arquivadas ou logadas», «Pendentes», «Na planilha», «Detalhes», «Detalhes de
  {pasta}», «Job ativo», «Sua sessão expirou», «Item atual» (rótulo do anúncio, 6.3), «Ordenar por
  {coluna}» (6.1), «Os atalhos precisam de JavaScript.» (Ajuda), «Simulação na planilha iniciada.», «O
  agendador foi ignorado.» (8.7), «Quem só acompanha não inicia nem para a gravação.» (3.3),
  «Parte desta página não pôde ser lida agora. Os valores mostrados podem estar desatualizados; o
  detalhe ficou no log.», «Sem conexão com o Storio-Archiver. A página volta sozinha quando ele
  responder.», «Tentar agora», «Use HH:MM, de 00:00 a 23:59.», «Linha {n} de {total}».
- **C (`estados.json`):** um par por modelo de `TEMPLATES` (5.1); «Não Logado», «Não Cadastrado»,
  «Logado», «Erro P5: »; os oito títulos de `TABLE_HEADINGS` fora o `sel` (5.2); «Linha selecionada»,
  «Linha não selecionada». Como essas chaves não aparecem em `t("…")` de template nem em `N_("…")` de
  `web/`, o teste «toda chave do catálogo é usada» (`test_web_i18n.py`, C) passa a contar também os
  valores de `text_codes.TEMPLATES` e de `TABLE_HEADINGS` (as palavras de `cell_text` vão com `N_` em
  `state_texts.py`).

**Teste dos 35 % a mais** (item 9): um catálogo de teste em que toda tradução é o português alongado em
35 % (`texto + " " + "x" * ceil(0,35 × len)`, com os campos `{nome}` preservados), carregado por um
`Translator` apontado para uma pasta temporária; as páginas renderizam, e o roteiro Playwright roda com
esse catálogo (`--alongar`) sem rolagem horizontal e com os botões principais visíveis.

### 6. Acessibilidade

#### 6.1 Estrutura (áreas A e B; teste de HTML da área C)

- **Landmarks:** `header.topo` (só na faixa estreita) com `role="banner"`; `aside.lateral` com
  `aria-label="Menu"` e dentro `nav[aria-label="Principal"]`; `main#conteudo` (alvo do «Pular para o
  conteúdo», M0); nenhum outro `main`, `nav` principal ou `banner`. Cada bloco é `section` com
  `aria-labelledby` no seu `h2`.
- **Um `h1` por página** (o título do cabeçalho); `h2` por bloco; `h3` só dentro de bloco. Ids únicos.
- **`aria-current="page"`** no item ativo do menu (M2) e `aria-current="true"` no idioma ativo.
- **Tabela:** `th scope="col"`; `aria-sort` (`ascending`/`descending`) **só** na coluna ordenada; o
  botão do título diz «Ordenar por {coluna}» em `.sr-only`; a seta do legado (`▲`/`▼`, `coluna.arrow`)
  fica visível e `aria-hidden`; a seta neutra `↕` do CSS só aparece em coluna não ordenada (as duas setas
  juntas do M2 saem) e é escrita com texto alternativo vazio, `content: "↕" / ""`, para o leitor de tela
  não ler «seta para cima e para baixo». Na lista de cartões (item 7) o CSS troca `display` de `table`,
  `tr` e `td`, e o WebKit tira a semântica de tabela quando isso acontece: a tabela leva os papéis
  explícitos `role="table"`, `rowgroup`, `row`, `columnheader` e `cell` (redundantes no Chromium, não
  fazem mal).
- **`<dialog>`** para toda confirmação com JavaScript (`#confirmar`, M0) e para os atalhos (`#atalhos`,
  novo); foco vai para o botão de cancelar ao abrir e volta para quem abriu ao fechar; Esc fecha.
- **`<progress>`** com `aria-label` para o item e para a varredura (M2); o anel é `aria-hidden`.
- **Estado não depende só da cor:** toda cor de estado vem com texto ou ícone com texto
  (`.sr-only`), inclusive a cor da linha da tabela (o status está na célula) e o passo que falhou
  («Falhou aqui»).

#### 6.2 Foco, movimento, contraste do sistema e alvo

- **Foco visível** (`base.css`, A): `outline: .125rem solid var(--accent); outline-offset: .125rem` em
  todo `:focus-visible`; sobre o botão principal, `--accent-strong`; na barra lateral, o mesmo contorno.
  `acessibilidade.css` (C): em `@media (forced-colors: active)`, contorno em `Highlight`, bordas em
  `CanvasText`, `forced-color-adjust: none` só nos ícones de estado do anel; em `@media
  (prefers-contrast: more)`, `--text-faint` vale `var(--text-dim)`, `--border` vale
  `var(--border-strong)` e cada `-line` vale a cor cheia (`--accent-line: var(--accent)`,
  `--good-line: var(--good)`, …). Só `var()` de token existente: `acessibilidade.css` não escreve cor
  (regra «cor só em `tokens.css`»).
- **Movimento reduzido:** regra global do M2; o anel girando, o pulso e o brilho viram estáticos.
- **Alvo de 42 px** (`--touch`) **em todo ponteiro**, não só no toque: `.botao` (inclusive `.pequeno`),
  `.marcar`, `.entrada-texto`, `.selecao`, `.area-texto` (altura), `.menu-item`, `.idioma-opcao`,
  `.lateral-fechar`, `.topo-botao`, `.tabela-ordenar`, `.tabela .marca-linha`, `.linha-detalhe >
  summary`. (Não existe `.paginacao`: a paginação do Log e da Varredura já é `a.botao.pequeno`. E
  `.marca-linha` sozinho **não**: a classe também é a linha «Archiver + versão» da marca em
  `_menu.html`; o seletor de alvo é sempre `.tabela .marca-linha`.) Exceções (WCAG 2.5.8): link dentro
  de frase, o «Pular para o conteúdo» e a caixa `input[type=checkbox]` dentro de `label.marcar` (o alvo é
  o rótulo inteiro).

#### 6.3 Região `aria-live`

Uma só, em `base.html` (A): `<div id="anuncio" class="sr-only" role="status" aria-live="polite"
aria-atomic="true" data-t-passo="{{ t('Etapa: {passo}') }}" data-t-percentual="{{ t('{rotulo}:
{pct}%') }}"></div>`. `anuncio.js` (C), chamado por `vivo.js` depois de aplicar cada retrato:

- elemento com `data-anuncia="passo"` (a lista `.passos`): quando o passo atual muda, anuncia «Etapa:
  {nome do li atual}»;
- elemento com `data-anuncia="percentual"` e `data-anuncia-rotulo` (o `<progress>` do item, rótulo «Item
  atual»; o da varredura, rótulo «Varredura»): anuncia só quando `floor(valor / 10)` muda (0, 10, …,
  100 %), nunca a cada evento;
- a faixa de resultado e o aviso da varredura já são `role="status"` e se anunciam ao aparecer;
- o console e o histórico são `role="log"` com `aria-live="off"` (M2): linha de log nunca é anunciada.

#### 6.4 Tabela da varredura pelo teclado (`teclado.js`, área C)

Com JavaScript, a tabela `[data-navegavel]` tem **uma** parada de tabulação: o botão de seleção da linha
com foco (tabindex móvel; os outros ficam `-1`). Setas ↑/↓ movem uma linha, PageUp/PageDown dez, Home e
End a primeira e a última; Espaço ou Enter acionam o botão (alternar, por formulário). A linha com foco
ganha `.linha-foco` (contorno de `.125rem`, `acessibilidade.css`). Cada `tr` leva `id="linha-{{
linha.index }}"` (B; o `index` do retrato, que é o mesmo `indice` do formulário). Depois do `303`, a rota de seleção volta
para `/varredura?pagina=P#linha-I` (item 8.2) e `teclado.js` devolve o foco ao botão `#linha-I
.marca-linha`. Sem JavaScript, cada botão é uma parada de tabulação (M2) e a âncora rola até a linha.

#### 6.5 Atalhos de teclado (`teclado.js`, área C; lista no diálogo `#atalhos` e na Ajuda)

Só valem quando o foco **não** está em campo de texto, `select` ou `textarea`, e nenhum usa Ctrl, Alt
ou Cmd (não brigam com o navegador nem com o leitor de tela). Nenhum atalho inicia, para ou grava nada.
**Atalho de uma tecla precisa de desligamento** (WCAG 2.1.4, nível A; o axe não confere): o diálogo
`#atalhos` traz a caixa «Atalhos de uma tecla ligados» (marcada por padrão), guardada só neste navegador
em `localStorage` (`storio-archiver.atalhos`, leitura e escrita em `try/catch`; sem armazenamento, vale
ligado). Desligada, `?`, `/` e `g …` não fazem nada; as setas da tabela continuam (só valem com o foco
dentro dela).

| Tecla | Ação |
|---|---|
| `?` | abre «Atalhos de teclado» (`#atalhos`) |
| `g` depois `g` / `v` / `l` / `c` / `a` / `m` (em até 1 s) | vai para Gravação / Varredura / Log / Configurações / Ajuda / Monitor P5 (este só com `debug`) |
| `/` | foco no campo `[data-foco-busca]` da página (busca do Log; pastas da Varredura) |
| `Esc` | fecha diálogo ou gaveta (M2) |
| setas, PageUp/PageDown, Home/End, Espaço | tabela (6.4) |

A lista é um parcial `_atalhos.html` (área A) incluído no diálogo de `base.html` e no bloco `atalhos` da
Ajuda (B). Como entra duas vezes na página da Ajuda, o parcial é **só** a `<dl class="atalhos">`: sem
`id`, sem título e sem a caixa de desligar (essas ficam no diálogo, em `base.html`). Sem JavaScript o
diálogo fica fechado e nada o abre (o bloco da Ajuda continua, com a nota «Os atalhos precisam de
JavaScript.», em `.so-sem-js`).

### 7. Tabela da varredura por prioridade (área B)

**Prioridade de cada coluna** (chave de `scanner.sorting.COLUMNS` → prioridade; vai em
`routes/scan.py` como `PRIORIDADE` e em cada coluna do contexto como `prioridade`):

| Prioridade | Colunas |
|---|---|
| 1 (sempre) | `sel`, `folder`, `p5_status`, `sheet_status` |
| 2 | `size` (Tam. Origem), `tape` (Fita / Job) |
| 3 | `archive_date`, `archive_size` |
| 4 | `path` |

Cada `th` e `td` leva a classe `col-p<n>`. A tabela fica dentro de `div.tabela-caixa` com `container:
tabela / inline-size`. Faixas (largura da caixa, `tabela-prioridade.css`):

| Largura da caixa | Mostra | Recuo `@media` (janela) |
|---|---|---|
| < 37.5rem | **lista de cartões** (abaixo) | < 37.5em |
| 37.5rem a 51.99rem | prioridade 1 | 37.5em a 59.99em |
| 52rem a 67.99rem | 1 e 2 | 60em a 79.99em |
| 68rem a 89.99rem | 1, 2 e 3 | 80em a 109.99em |
| ≥ 90rem | todas | ≥ 110em |

**Detalhe da linha** (sem JavaScript): na célula da pasta, `<details class="linha-detalhe"><summary>`
com o ícone `detalhe` e «Detalhes» (`.sr-only` «Detalhes de {pasta}»), e dentro `dl` com as **oito**
células (título traduzido + valor), cada par em `div.col-p<n>`. O CSS esconde no detalhe o par cuja
coluna está visível; com todas visíveis, o `summary` some. **Cartões** (< 37.5rem): `table`, `tbody`,
`tr` e `td` viram blocos; cada `tr` é um cartão (`--surface-2`, borda esquerda de 4px na cor da linha);
cada `td` mostra o rótulo de `data-rotulo="{título traduzido}"` por `td::before { content:
attr(data-rotulo) }`; o `thead` vira só a barra de ordenação (botões em linha, com quebra); a seleção
fica no topo do cartão com alvo de 42 px; o detalhe some (tudo já está no cartão). **Cor da linha**
(PAR-222): borda esquerda de 4px e fundo `-soft` da cor (verde `indexed`, amarelo `not_indexed`,
vermelho `error`), texto em `--text` (≥ 10,0:1 sobre `--surface`, ≥ 8,9:1 sobre `--surface-2` no
hover; texto secundário em `--text-dim`, nunca `--text-faint`, item 2.1); selecionada, fundo `--accent-soft` e
marca `[✓]`. **Larguras e alinhamento** (PAR-221): pasta e caminho quebram (`overflow-wrap: anywhere`),
tamanhos e datas em mono com `tabular-nums` alinhados ao fim, status sem quebra no meio da palavra;
cabeçalho preso dentro de `.tabela-rolagem` com `max-block-size: max(20rem, 70dvh)` (recuo `70vh`).

### 8. Pendências que o M2 deixou: decisão e dono

#### 8.1 Parte do retrato que falha (dono: B)

**Hoje:** `Services.snapshot()` troca a parte que levantou por `{}`; com `StrictUndefined`, a página que lê
`app.flow.phase` dá 500. **Decisão:** a página sempre renderiza, com aviso.

```python
# services/hub.py
PARTS = ("flow", "scan", "settings", "connection")
def default_part(name: str, runtime: ServiceRuntime) -> dict[str, Any]
    # flow: flow_to_dict(FlowState()); scan: scan_to_dict(ScanState()); connection: {"mode": "", "text": "",
    # "last_status": "", "last_command_time": "", "action": ""}; settings: settings_support.base_snapshot(
    # store.current(), paths.portable) mais https_ready False, https_fingerprint "", lan_addresses [],
    # log_levels {}, log_revert {}, write_failed False; se até base_snapshot falhar, as mesmas chaves com
    # "" / False / 0 / [] / {} (ui_scale 100, config_exists False). Nunca levanta.
class Services:
    ...
    def snapshot(self) -> dict[str, Any]   # + "degraded": [nomes das partes que falharam], sempre presente
```

Regras: parte que levanta vira a **última leitura boa** dela nesta abertura (guardada em
`self._last_good[parte]`, cópia; campo novo do dataclass com `field(default_factory=dict, init=False,
repr=False)`, para nenhuma montagem do M2 mudar) ou, se nunca houve, `default_part(...)`; registra
`SVC-SNAPSHOT-FAIL` (já existe) e entra em `degraded`. `warnings()` usa a mesma regra. O retrato nunca
fica sem chave. `/api/state` leva `degraded` em `app`. O aviso é o do item 4.7 (`data-mostra="degraded"`).
O `FakeServices` (área B, `tests/web/apoio_servicos.py`) ganha `fail_parts: set[str]` e `degraded` no
retrato. Testes: `u/test_services_hub.py::test_padrao_de_cada_parte_tem_as_chaves_do_retrato_real`
(com os serviços reais montados sobre fábricas falsas: `set(default_part(p)) == set(retrato[p])` para as
quatro partes; é o que impede o padrão de ficar sem uma chave que um template lê e dar 500 de novo),
`::test_parte_que_falha_vira_padrao_com_aviso`,
`::test_parte_que_falha_depois_de_ler_mantem_a_ultima_leitura`;
`w/test_web_paginas.py::test_toda_pagina_renderiza_com_parte_degradada` (as seis páginas, cada parte).

#### 8.2 `409` em `/varredura/selecao` mostra a página 1 (dono: B)

**Hoje:** o `409` renderiza `varredura_page`, que lê `pagina` da *query* do POST (vazia). **Decisão:**
`varredura_page(request, access, status=200, page: int | None = None)`; com `page`, ele vale no lugar da
query. `Action` das rotas de seleção, ordenação e inclusão passa a página do formulário (`pagina`) para
o `409` (com `functools.partial(varredura_page, page=P)` no lugar do `PageRenderer`; a assinatura
`(request, access, status)` do M2 não muda). Os formulários da seleção já mandam `pagina` (M2). A volta
da seleção de **uma** linha (`acao=alternar`) passa a `/varredura?pagina=P#linha-I`; as ações em massa
(`nao_logadas`, `nao_cadastradas`, `todas`, `nenhuma`) voltam a `/varredura?pagina=P` (`I` = `indice`
recebido, só inteiro; vale a regra 8 do item 4 do M2: caminho fixo e inteiros). `/varredura/ordenar` e
`/varredura/adicionar` ganham o campo `pagina` (escondido no formulário). Teste:
`w/test_web_varredura.py::test_409_na_selecao_mostra_a_pagina_atual`, `::test_selecao_volta_para_a_linha`.

#### 8.3 CSS morto (dono: A)

Sai a lista do item 2.3 (`.bento-inicio` e os outros). `tests/web/test_web_css.py::
test_ultrawide_preenche_os_ladrilhos_e_os_paineis` e `::test_faixas_do_shell_e_do_bento` deixam de citar
`.bento-inicio` e passam a cobrar `.pagina-gravacao` (A reescreve os dois). Teste novo
`tests/arquitetura/test_css_regras.py::test_toda_classe_do_css_e_usada` (C, item 9).

#### 8.4 `APP-INSTANCE-BUSY` sem uso (dono: C)

**Decisão:** registrar **na instância viva**, quando a segunda abertura chega até ela. Porquê: a segunda
instância não tem log (a trava é pega antes de o log existir, e duas instâncias nunca gravam o mesmo
arquivo); a viva tem. `app/interface.py::attach_to_running` passa a abrir `url + "&segunda=1"` (a URL da
ficha já é `/entrar?token=…`). `GET /entrar` (`routes/auth.py`) aceita o parâmetro `segunda`: com token
válido e `segunda=1`, registra `APP-INSTANCE-BUSY` (WARNING, logger `app`, «Já existe uma instância
aberta para esta pasta de dados.», detalhe `cliente=<ip>`) antes de abrir a sessão; nada mais muda. O
terminal da segunda abertura continua avisando como hoje. `SEM_USO` em
`tests/arquitetura/test_codigos_de_log.py` perde a entrada. No `--server`, a segunda abertura não chama a
viva (sai com `EXIT_BUSY`, M0) e nada é registrado (limite declarado). Testes:
`u/test_app_interface.py::test_segunda_abertura_leva_a_marca` (área C pode editar),
`w/test_web_sessao.py::test_segunda_abertura_registra_instancia_ocupada`.

#### 8.5 Pausa do log ao vivo e nível que volta ao padrão sozinho (dono: B)

**Pausa** (só com JavaScript; sem ele a página já é um retrato do momento):
- `console.js::criarConsole(textos, limite, opcoes)` ganha `pausar()`, `continuar()`, `pausado()`.
  Pausado, as linhas novas vão para uma fila (até o limite do console; as mais antigas da fila saem) e o
  contador «{n} linhas novas» aparece; «Continuar» despeja a fila na ordem e rola para o fim. O botão é
  `<button type="button" class="botao pequeno so-com-js" data-pausa="#console-rolagem"
  aria-pressed="false">` com ícone `pausa` e «Pausar» (pressionado: «Continuar», ícone `play`).
  Rolar o console para cima **não** pausa sozinho (decisão: comportamento previsível).
- **Página Log ao vivo:** `log.html` liga o tópico `log` (`data-topicos="state,log"`) só quando é a página
  1, sem `nivel`, sem `busca` e no arquivo atual (`arquivo=0`); senão, nota «Ao vivo só sem filtro».
  `log.js` (novo, B) acrescenta cada `LOG_LINE` **no topo** (o histórico é do mais novo para o mais
  antigo), com a classe `nivel-…`, a descrição do código em inglês (5.2) e o limite de 500 linhas na
  tela; mesma pausa do console. `app.js` (A) registra `log: iniciarLog` em `PAGINAS`.

**Nível que volta sozinho:**
- `/configuracoes/log` ganha `duracao` (`""` = até fechar o app, padrão; `15`, `60`, `240` minutos) e
  `acao` (`aplicar`, padrão; `padrao` = voltar ao padrão agora). `guardar=1` e `duracao` juntos: vale
  `guardar` e a duração é ignorada (gravar no `config.ini` é "para sempre"). Valor fora da lista → `400`.
- `SettingsService.set_log_level(destination, level, persist=False, origin="", revert_minutes: int = 0)
  -> str` (parâmetro novo no fim, com padrão: nenhuma chamada do M2 muda) e
  `SettingsService.reset_log_level(destination, origin="") -> str` (`"saved"` / `"unchanged"` /
  `"invalid"`). O **padrão** de um destino é o nível do `config.ini` (`log_level_<destino>`) ou, sem
  chave (e para `screen`), o padrão de `logs/setup.py`.
- A conta do prazo fica em `services/settings_log_revert.py` (novo, B): `LogRevert(clock)` com
  `schedule(destino, padrao, minutos)`, `cancel(destino)`, `due(now) -> list[tuple[str, str]]` e
  `snapshot() -> dict[str, str]` (`{destino: ISO do prazo}`). `SettingsService.attach()` passa a assinar
  também o barramento (`bus.subscribe` entrega **todo** evento: o assinante filtra `event.type ==
  "TICK"`, com a constante escrita em `services/` — `app.heartbeat` não pode ser importado, a camada
  `app` fica acima) e, a cada `TICK` (M0, 1 por segundo), chama `revert_due()`: para cada destino
  vencido, `runtime.logging.set_level(destino, padrao)`, registra `SVC-CONFIG-LOG-REVERT` (INFO, código
  novo em `logs/codes_settings.py`: «O nível do log voltou ao padrão.» / «The log level went back to the
  default.»; detalhe `destino=… nivel=…`) e `publish()`. `detach()` solta as duas assinaturas.
- Retrato de configurações ganha `log_revert` (`{destino: ISO}`, vazio sem prazo). A tela mostra, ao lado
  do destino, «Volta para {nivel} às {hora}».
- **Tamanho:** `settings_service.py` já tem 306 linhas. Os métodos novos ficam curtos e delegam a
  `settings_log_revert.py` (que guarda a assinatura do barramento, o `LogRevert` e o `revert_due`);
  `settings_support.py` também é de B neste marco, para B mover o que precisar e ficar abaixo de 320.
- Testes: `u/test_services_settings.py::test_nivel_volta_ao_padrao_no_prazo` (com `FakeClock` e `TICK`
  publicado à mão), `::test_guardar_vence_a_duracao`, `::test_voltar_ao_padrao_agora`;
  `w/test_web_monitor_log.py::test_log_ao_vivo_so_sem_filtro`, `::test_nivel_com_duracao_por_formulario`.

#### 8.6 Máscara rica do horário (dono: B) e atalhos (dono: C)

`formularios.js::mascararHorario(campo)` (B), além do M2:
1. Aceita dígitos e `:`; `h`, `H`, `.` e `,` viram `:` (colar `21h30` dá `21:30`); o resto é descartado.
2. Depois de dois dígitos de hora, põe `:`; primeiro dígito de 3 a 9 vira `0N:` (`9` → `09:`).
3. Ao sair do campo completa: `H` → `0H:00`, `HH` → `HH:00`, `HH:M` → `HH:M0`.
4. Seta para cima/baixo soma/subtrai 1 na parte onde está o cursor (hora 0–23 ou minuto 0–59, com volta);
   com Shift, 10 minutos. Não envia; envia ao sair ou com Enter.
5. Inválido (hora > 23, minuto > 59, incompleto ao enviar): `aria-invalid="true"`, a dica
   `<p class="dica erro" id="<id>-erro">` «Use HH:MM, de 00:00 a 23:59.» (ligada por
   `aria-describedby`, escondida quando válido) e **não envia**.
6. Envio como no M2: ao completar 5 caracteres válidos **digitando ou colando** (evento `input` que
   não veio das setas), ao sair, com Enter; só se mudou. A seta sempre deixa 5 caracteres válidos e por
   isso nunca envia sozinha (regra 4).

Sem JavaScript continua o `pattern` e a validação do servidor (M2). Atalhos: item 6.5 (C). Testes:
`w/test_web_formularios.py::test_campos_de_horario_tem_padrao_e_mascara` (estendido: `aria-describedby`
e a dica) e o roteiro Playwright (`21h30`, `9`, setas, inválido).

#### 8.7 «Simular gravando na planilha» e «Ignorar o agendador» na tela (dono: B)

O contrato do M2 deixou para o M3 (PEND-48). **Decisão:** entram, mas **só com `debug` ligado e só para o
papel local** (é ferramenta de teste; a recomendação do PEND-48 de deixar fora da tela vale para quem
opera pela rede e para o uso normal).

- Ações ganha «Simular gravando na planilha» (`formaction="/gravacao/iniciar"`, `formnovalidate`,
  `name="modo" value="dryrun_sheet"`, `data-desliga="flow.busy"`, `data-confirma` = «A simulação grava
  Processando, o job 99999 e Concluido de verdade na planilha. Use só em uma aba de teste.» (PEND-18),
  `data-confirma-titulo` = «Simular gravando na planilha», `data-confirma-ok` = «Simular gravando na
  planilha») e a caixa `<input form="form-agendador" type="checkbox" name="ignorar_agendador" value="1">`
  «Ignorar o agendador nesta simulação». Para o caminho com JavaScript, o `form-agendador` ganha (só com
  `debug` e papel local) `<input type="hidden" name="ciente_planilha" value="1" disabled data-confirmado>`,
  ligado pelo diálogo como o `confirmado` do M2; ele também vai junto quando se confirma o «Iniciar
  gravação real», e a rota o ignora fora do `dryrun_sheet`.
- `GET /gravacao/confirmar` (`routes/pages.py`, B) hoje recusa com `400` todo `modo` que não é `live`:
  passa a aceitar `modo=dryrun_sheet` (com `debug` e papel local, senão `400`) e o parâmetro `ignorar`
  (`""` ou `1`, repetido no formulário); `MAX_TIME_CHARS` vale também para ele.
- Rota `/gravacao/iniciar`: `modo=dryrun_sheet` exige `debug` **e** papel local, senão `400` (como o
  `dryrun` sem debug no M2); exige `confirmado=1` **e** `ciente_planilha=1`, senão `303
  /gravacao/confirmar?modo=dryrun_sheet&inicio=&fim=&ativo=&ignorar=` (a página de confirmação ganha o
  texto do PEND-18 e a caixa obrigatória «Entendi: a planilha vai ser alterada»). `ignorar_agendador=1`
  vale só para `dryrun` e `dryrun_sheet`, com `debug` e papel local (vira `ignore_schedule=True` em
  `archive.start`); para `live`, e para quem não é local, é **ignorado** (o início real pela tela nunca
  ignora o agendador, como no M2). Mensagens: `started` com `dryrun_sheet` → «Simulação na planilha
  iniciada.»; com `ignorar` → acrescenta «O agendador foi ignorado.».
- Testes: `w/test_web_gravacao.py::test_simular_na_planilha_so_local_com_debug_e_confirmacao`,
  `::test_ignorar_agendador_so_nas_simulacoes`.

#### 8.8 Tabela por prioridade e cartões (dono: B)

Item 7. Testes: `w/test_web_varredura.py::test_tabela_por_prioridade_de_colunas` (classes `col-p<n>`,
`data-rotulo`, detalhe com as oito células), `tests/web/test_web_varredura.py::test_tabela_por_container_com_recuo`
(B; lê `tabela-prioridade.css` e cobra as cinco faixas do item 7, com o recuo `@media`) e o roteiro Playwright (sem
rolagem horizontal em 390×844 com cartões).

#### 8.9 Linhas `pendente M3` da matriz

Item 11.

### 9. Testes

#### 9.1 Python

**Arquitetura (área C, arquivos novos em `tests/arquitetura/`)**

- `test_limites_web.py::test_arquivo_web_no_limite`: todo `.css`, `.html`, `.js` e `.json` de `web/`
  com até 320 linhas (mesma regra e mesma lista de exceções do `test_limites.py`, que fica como está).
- `test_css_regras.py`: `test_cor_so_em_tokens` (hex, `rgb()`, `hsl()` e nomes de cor fora de
  `tokens.css`; cores de sistema só em `forced-colors`); `test_letra_so_por_token_e_minimo_de_14px`
  (`font-size` só `var(--fs-*)`; todo `--fs-*` ≥ `.875rem`); `test_sem_important` (fora do bloco de
  movimento reduzido); `test_sem_px`; `test_propriedades_logicas`; `test_alvo_minimo` (cada seletor da
  lista do item 6.2 tem `min-block-size: var(--touch)` na sua folha); `test_botoes_quebram_linha`;
  `test_toda_classe_do_css_e_usada` (classe definida no CSS aparece em template ou JS; as geradas
  por valor: `escala-<n>` com os valores de `templating.SCALES`, `nivel-<n>` com os níveis do log,
  `col-p1` a `col-p4`, e `linha-<v>` **só** com os valores de `scanner.summary.ROW_*` — um prefixo
  `linha-*` solto esconderia `.linha-campos`, `.linha-acoes`, `.linha-foco` e `.linha-detalhe` mortas); `test_camada_de_cada_arquivo` (a tabela do
  item 2.3 é a verdade: arquivo, camada e ordem no `app.css`).
- `test_css_contraste.py::test_pares_de_contraste` (a tabela do item 2.1, lendo os valores de
  `tokens.css`, compondo as `-soft` sobre o fundo) e `::test_faint_nunca_sobre_surface_3`.
- `test_codigos_de_log.py`: sai `APP-INSTANCE-BUSY` de `SEM_USO`; o resto como está.

**Web (`tests/web/`)**

- A: `test_web_css.py` (reescrito sem `.bento-inicio`: faixas do shell, `f1`–`f5` por container com recuo,
  áreas de cada página do item 3.3 presentes no CSS de cada página — o teste lê as strings de
  `grid-template-areas` e compara com as do contrato —, ultrawide 21:9 e 32:9 com as condições de altura,
  números 4 → 2 → 1); `test_web_casca.py` (novo: marca, versão, situação
  P5 e agendador na barra, trilho, `#anuncio`, `#atalhos`, `data-textos-url` na raiz). «Escala só
  local» é código de C (`templating.py`), então o teste é de C:
  `test_web_papeis.py::test_escala_so_para_o_papel_local` (um teste de A sobre código de C ficaria
  vermelho na área A até C chegar).
- B: `test_web_paginas.py`, `test_web_gravacao.py`, `test_web_varredura.py`, `test_web_monitor_log.py`,
  `test_web_configuracoes.py`, `test_web_formularios.py` — cada estado do item 4 renderizado a partir de
  `estados_exemplo.retrato(nome)` (classe `pagina-*`, `area-*` de cada bloco na ordem do item 3.3,
  `data-<nome>` já preenchido pelo servidor), as pendências 8.1, 8.2, 8.5, 8.6 e 8.7, a tabela do
  item 7; o teste do M2 «todo `data-*` aponta para chave que existe» passa a cobrir `data-marca`,
  `data-data-hora` e o `i18n` (para `data-traduz`).
- C: `test_web_i18n.py` (catálogo = todos os arquivos de `locales/en`; uma chave em um arquivo só; todo
  modelo de `TEMPLATES` traduzido; campos iguais; `test_textos_35_por_cento_mais_longos` renderiza as
  seis páginas com o catálogo alongado); `test_web_textos.py` (novo: `with_texts`, `state_text`,
  `cell_text`, `/api/textos` em pt e en, `i18n` em `/api/state`, nos eventos `FLOW`/`SCAN`/`SETTINGS` e em
  `/api/monitor`, página em inglês sem texto de estado em português — a lista de modelos é a prova);
  `test_web_acessibilidade.py` (novo: um `h1`, ids únicos, landmarks do 6.1, `aria-sort` só na coluna
  ordenada, `<dialog>` com título, `<progress>` com rótulo, `#anuncio` único, nenhum `aria-live` além dele,
  do console e do histórico; todo ícone `aria-hidden`); `test_web_regras.py` (módulos JS do contrato:
  acrescenta `textos.js`, `anuncio.js`, `teclado.js`, `log.js`).
- `tests/unit/test_services_text_codes.py` (C): para cada código, `render_pt(match(...))` devolve o
  texto; todos os textos que os redutores do fluxo e da varredura produzem na tabela do M2 casam (os
  testes de `test_services_state.py` dão os casos); todo texto de progresso de `scanner/` (lido do
  código-fonte) tem modelo; texto desconhecido devolve `[]`.

#### 9.2 Navegador: `scripts/e2e/roteiro_m3.mjs` (área C)

Playwright do Node global (`NODE_PATH=$(npm root -g)`; **nunca** `playwright install`), Chromium. Sobe o
servidor com `scripts/e2e/servidor_m3.py` (C; o mesmo do M2 com `--alongar` e `--rede`) e, para os
estados que só a vitrine produz, `tests/web/dev_app.py --estado <nome>` (A; usa
`estados_exemplo.retrato`). Guarda o PID de cada servidor e mata só ele no fim.

**Matriz** (`viewport` e `deviceScaleFactor`):

| Tamanho | Escala | Observação |
|---|---|---|
| 784×530, 800×600, 1024×768, 1280×600, 1366×768 | 1 | `f2`; 784×530 e 1280×600 em altura baixa |
| 1920×1080, 1920×800 | 1 | `f3`; 1920×800 não é ultrawide (largura) |
| 2560×1080, 3440×1440, 5120×1440 | 1 | ultrawide (21:9, 21:9, 32:9) |
| 3840×2160 | 1 e 2 | `f5` |
| 7680×4320 | 1 | `f5`, degrau 1.25 |
| 390×844 | 3 | gaveta, `f1` (`isMobile`, `hasTouch`) |
| 844×390 | 3 | **trilho** (844 px ≥ 47.5em), `f2`, altura baixa (`isMobile`, `hasTouch`) |
| zoom 200 % | 2 | `viewport` 640×400 com `deviceScaleFactor: 2` (o que o Chromium faz em 1280×800 a 200 %): gaveta, `f2` (40rem exatos), altura baixa |

**Páginas:** Gravação (estados `ocioso`, `gravando`, `espera-retry`, `erro`, `somente-leitura`), Varredura
(`varredura-concluida` com 40 linhas), Monitor P5, Log, Configurações, Ajuda, entrada, `404`,
confirmação da gravação real. **Modos:** `--js sim` e `--js nao`; `--lang pt-BR` e `--lang en-US`;
`--alongar` (catálogo 35 % maior) em 800×600, 1366×768 e 390×844.

**Checagens em cada combinação** (sai com código 1 se uma falhar; grava as capturas em
`scripts/e2e/saida/m3/`):

1. sem rolagem horizontal (`scrollWidth <= innerWidth` no `html` e no `main`);
2. botões principais visíveis e inteiros na largura (Gravação: «Iniciar gravação real», «Parar»;
   Varredura: «Escanear e comparar»; Log: «Filtrar»; Configurações: o primeiro «Salvar»); em todo
   tamanho da matriz menos 390×844, 844×390 e o zoom de 200 % (784×530 entra: é a área útil da janela
   mínima), no estado ocioso sem avisos, «Iniciar gravação real» e «Parar» dentro da primeira tela (conta
   do contrato para 784×530 em `f2` e altura baixa: fim do botão perto de 440 px de 530);
3. letra efetiva ≥ 14 px em todo texto visível (menos `.sr-only`);
4. alvo ≥ 42×42 px em todo `a`, `button`, `summary`, `select`, `input`, `textarea` e `label.marcar`
   visível (exceções do item 6.2, inclusive a caixa de marcar dentro de `label.marcar`, cujo alvo é o
   rótulo);
5. contraste AA: **axe-core** (`@axe-core/playwright` ou `axe-core` instalado com `npm install` **só** em
   `scripts/e2e/node_modules`, nunca global), regras `wcag2a`, `wcag2aa`, `wcag21aa`; falha em violação
   `serious` ou `critical`. **Se o registro npm não responder**, o roteiro usa o verificador próprio
   `scripts/e2e/contraste.mjs` (C): para cada nó de texto visível, compõe a cor do texto e a do fundo
   subindo pelos ancestrais (com alfa) e cobra 4,5:1 (3:1 para ≥ 24 px, ou ≥ 18,66 px em negrito); o
   relatório diz qual dos dois rodou;
6. sem erro de console, sem `pageerror` e sem violação de CSP (`securitypolicyviolation`, registrado por
   `addInitScript`);
7. um `h1`, um `main`, ids únicos;
8. tudo também com `javaScriptEnabled: false` (as checagens 1–7, mais o caminho por formulário do M2:
   iniciar simulação, parar, varrer, selecionar, adicionar com a página de confirmação);
9. zoom 200 %: (a) em 640×400 com escala 2, as checagens 1, 2 e 4, e nenhum texto cortado
   (`scrollWidth > clientWidth` com `overflow: hidden` em elemento com texto); (b) **a raiz em `%`
   respeita a letra do navegador**: com a letra padrão do Chromium em 32 px (CDP
   `Page.setFontSizes({fontSizes: {standard: 32}})`), o `font-size` calculado do `body` dobra em relação a
   16 px. Só comparar `fontSize` em px CSS com `deviceScaleFactor` dobrado não prova nada (é verdade por
   construção); se o CDP recusar `setFontSizes`, (b) fica como «não conferido» no relatório, nunca como
   aprovado;
10. sete abas na Gravação ao mesmo tempo: todas chegam a «ao vivo» (SSE ou consulta) em 10 s e um
    «Simular gravação» numa aparece nas outras;
11. `--rede`: entrada por um endereço que não é `127.0.0.1` (o IP da máquina, com senha sintética),
    papel «somente acompanhar», sem formulário de ação;
12. estados: em cada retrato da vitrine, o `data-<nome>` esperado está no `#item-atual`/`#pagina` e a
    captura é gravada (o integrador olha as capturas).

`--motor webkit` existe para o CI (WebKit não é instalado aqui). O roteiro do M2 continua valendo e
roda antes.

### 10. Divisão em três áreas paralelas

Nenhum arquivo pertence a duas áreas. Cada área consome as outras **só pelo que está escrito nesta
seção** (nomes de função, atributos `data-*`, classes `area-*`/`pagina-*`, chaves de retrato).

| Área | Dono de (código) | Dono de (testes e apoio) |
|---|---|---|
| **A — sistema visual e layout** | todo o CSS da tabela do item 2.3 marcado A (inclusive `app.css`, com a lista completa de imports, e os arquivos novos `layout-gaveta.css`, `bento-gravacao.css`, `bento-varredura.css`, `bento-paginas.css`, `bento-ultrawide.css`, `components/menu-trilho.css`); `templates/base.html`, `_menu.html`, `_icones.html`, `_pagina.html`, `_atalhos.html` (novo); `static/js/app.js`; `web/locales/en/casca.json` (novo); `static/img/*` | `tests/web/test_web_css.py`, `test_web_casca.py` (novo), `dev_app.py` (ganha `--estado`), `vitrine.html`; acrescenta em `tests/unit/test_app_desktop.py` o `test_janela_abre_com_minimo_de_800x600` (é a evidência da PAR-195) |
| **B — telas e estados** | todos os outros templates (`gravacao.html`, `gravacao_confirmar.html`, `varredura.html`, `varredura_confirmar.html`, `varredura_copiar.html`, `monitor.html`, `log.html`, `configuracoes.html`, `_config_tela.html`, `_config_rede.html`, `_nivel_log.html`, `ajuda.html`, `encerrar.html`, `encerrado.html`, `entrar.html`, `erro.html`, `_avisos.html`) e os novos `_estados.html` (macro `marca`), `_numeros_varredura.html`, `_tabela_varredura.html` (se a Varredura passar de 320 linhas); CSS B do item 2.3 (`anel.css`, `console.css`, `tabela.css`, `tabela-prioridade.css`, `resultado.css`, `estados.css`, `paginas.css`; sai `telas.css`); `static/js/gravacao.js`, `varredura.js`, `monitor.js`, `console.js`, `formularios.js`, `area.js`, `log.js` (novo); `web/routes/pages.py`, `archive.py`, `scan.py`, `scan_actions.py`, `logs.py`, `settings.py`, `settings_network.py`, `shutdown.py`; `web/actions.py`; `web/locales/en/app.json` e `telas.json` (novo, só se `app.json` passar de 320 linhas); `services/hub.py`, `services/settings_service.py`, `services/settings_support.py`, `services/settings_log_revert.py` (novo); `logs/codes_settings.py` | `tests/web/apoio_servicos.py`, `estados_exemplo.py` (novo), `test_web_paginas.py`, `test_web_gravacao.py`, `test_web_varredura.py`, `test_web_monitor_log.py`, `test_web_configuracoes.py`, `test_web_formularios.py`; `tests/unit/test_services_hub.py`, `test_services_settings.py` |
| **C — idioma, acessibilidade e verificação** | `services/text_codes.py` (novo; pode criar `services/text_codes_*.py` se passar de 320 linhas); `web/state_texts.py` (novo), `web/templating.py`, `web/i18n.py`, `web/sse.py`, `web/server.py`, `web/context.py`, `web/runtime.py`, `web/state.py`, `web/forms.py`, `web/middleware.py`, `web/security.py`, `web/sessions.py`, `web/throttle.py`; `web/routes/api.py` (+ `GET /api/textos`), `routes/auth.py`, `routes/monitor.py`; `static/js/vivo.js`, `eventos.js`, `textos.js` (novo), `anuncio.js` (novo), `teclado.js` (novo); `static/css/acessibilidade.css` (novo); `web/locales/en/estados.json` (novo); `app/interface.py` (só a pendência 8.4); `scripts/e2e/*` (inclusive `roteiro_m3.mjs`, `servidor_m3.py`, `contraste.mjs`, `node_modules/` local) | `tests/arquitetura/test_limites_web.py`, `test_css_regras.py`, `test_css_contraste.py` (novos) e a linha de `SEM_USO` em `test_codigos_de_log.py`; `tests/web/apoio_web.py`, `conftest.py`, `test_web_i18n.py`, `test_web_textos.py` (novo), `test_web_acessibilidade.py` (novo), `test_web_eventos.py`, `test_web_regras.py`, `test_web_seguranca.py`, `test_web_sessao.py`, `test_web_papeis.py`, `test_web_revisao.py`; `tests/unit/test_services_text_codes.py` (novo); pode acrescentar em `tests/unit/test_app_interface.py` o teste da 8.4 |

**O que cada área consome das outras (só por contrato):**

- **A** consome de B as classes `pagina-<nome>` e `area-<nome>` (item 3.3) e os seletores de estado
  `data-<nome>` só para saber que existem (o CSS de estado é de B); de C, os ids `#anuncio` e `#atalhos`,
  o `data-textos-url` e o módulo `teclado.js` (`export function iniciarTeclado(raiz)`) e
  `anuncio.js` (não chamado por A). A escreve em `base.html` a região `#anuncio` exata do item 6.3, o
  diálogo `#atalhos` com `{% include "_atalhos.html" %}`, e em `_pagina.html::raiz()` o atributo
  `data-textos-url="/api/textos?v={{ versao }}"`; `app.js` importa e chama `iniciarTeclado(document)` e
  registra `log: iniciarLog` (de `log.js`, B) em `PAGINAS`. A caixa de situação da barra (3.1) lê
  `app.connection.text` com `estado("connection.text")` (C) e `app.settings.scheduler_*`.
- **B** consome de C: o global `estado(caminho)` e `descricao_codigo(linha)` (templates), `with_texts`
  (para o `409` em JSON), o atributo `data-marca`/`data-traduz`/`data-data-hora`/`data-anuncia` aplicado
  por `vivo.js`, e de `textos.js` a função `descricaoDoCodigo` (em `log.js`); de A: componentes
  (`.numero`, `.etiqueta`, `.aviso`, `.painel`, `.botao`), ícones e `cabecalho()`/`raiz()`/`tokens()` de
  `_pagina.html` (assinaturas do M2, sem mudança).
- **C** consome de B os templates com `data-traduz` (para o roteiro e para o teste «página em inglês
  sem texto de estado em português», que usa `estados_exemplo.retrato`) e o `FakeServices`; de A, a
  região `#anuncio` e o diálogo `#atalhos`.

**Passo 0 de cada área (antes de qualquer outro trabalho, para a árvore compartilhada andar):**

- **A:** escreve o `app.css` final com **todos** os imports do item 2.3, na ordem.
- **B:** cria os seus arquivos CSS novos (`tabela-prioridade.css`, `resultado.css`, `estados.css`,
  `paginas.css`) só com o comentário de cabeçalho, cria `log.js` com `export function iniciarLog() {}`
  e cria `tests/web/estados_exemplo.py` com as chaves do item 4.8 (pode começar com o retrato inicial
  do `FakeServices` em todas).
- **C:** cria `acessibilidade.css` (cabeçalho), `textos.js`/`anuncio.js`/`teclado.js` com as exportações
  do contrato (corpo vazio ou devolvendo o texto cru), `web/state_texts.py` com `with_texts` que devolve
  o `app` como veio e `state_text` que devolve o valor cru, `services/text_codes.py` com `TEMPLATES = {}`
  e as funções devolvendo vazio, e o global `estado`/`descricao_codigo` em `templating.py`, e
  `locales/en/estados.json` com `{}`; e troca, em `tests/web/test_web_i18n.py`, o catálogo lido de
  `app.json` sozinho para **todos** os `locales/en/*.json` juntos (hoje o teste só lê `app.json`: sem
  essa troca, a primeira chave que A puser em `casca.json` deixa `test_toda_chave_usada_existe_no_catalogo`
  vermelho para todo mundo).

**Global que ainda não existe:** os templates rodam com `StrictUndefined`, então um `estado(...)` escrito
antes do passo 0 de C dá 500 em toda página. Até o passo 0 de C estar na árvore, A e B escrevem
`estado("x.y") if estado is defined else <valor cru>`; quando ele chegar, trocam pelo `estado("x.y")`
puro (o integrador confere com busca por `is defined`).

**Arquivos de soma, e a regra de cada um:**

| Arquivo | Regra |
|---|---|
| `static/css/app.css` | só A escreve, com a lista do item 2.3 completa desde o passo 0 |
| `web/locales/en/*.json` | um arquivo por área (5.3): A `casca.json`, B `app.json`, C `estados.json`; uma chave em um arquivo só; antes de acrescentar, procure nos três; chave sem uso de outra área vai no relatório |
| `logs/codes.py` | ninguém mexe (as somas do M2 já cobrem). Código novo vai no arquivo da área: B `codes_settings.py` (`SVC-CONFIG-LOG-REVERT`); C não cria código (usa `APP-INSTANCE-BUSY`); A não registra log |
| `static/js/app.js` | só A; as linhas de B (`log`) e de C (`iniciarTeclado`) estão escritas aqui |
| `templates/base.html`, `_pagina.html` | só A; o HTML que C precisa (`#anuncio`, `#atalhos`, `data-textos-url`) está escrito aqui |
| `web/templating.py` | só C; o que A e B precisam (`escala` só local, `estado`, `descricao_codigo`, `with_texts` no `render`) está escrito aqui |
| `static/css/tokens.css` | só A; os tokens que B usa estão na tabela do item 2.1 (B não cria token) |
| `tests/web/test_web_i18n.py` | só C; no passo 0 ele passa a ler todos os `locales/en/*.json` |
| `tests/web/apoio_servicos.py` | só B; quem precisar de outro retrato usa `estados_exemplo.retrato` |
| `tests/web/apoio_web.py`, `conftest.py` | só C; assinaturas do M2 sem mudança |
| `docs/*`, `CHANGELOG.md`, `docs/indice-de-funcoes.md`, `tests/arquitetura/*` (menos os três novos e a linha de `SEM_USO`, que são de C), `tests/integracao/*` | do integrador |

**Testes que cada área roda:** os seus, mais `tests/web` e `tests/arquitetura` inteiros (pytest sobre
`/home/user/storio-archiver/tests`, nunca a raiz). Falha causada por arquivo de outra área não é sua:
anote no relatório. Teste de outra área que quebra pela sua mudança: não edite; entregue o nome e a troca
sugerida. "Pronto" = os testes da área verdes, `ruff` limpo e `tests/arquitetura` verde menos os que só
fecham na integração (`test_indice.py::test_indice_esta_em_dia`, os dois de documento de
`test_codigos_de_log.py` e `test_paridade.py::test_matriz_fechada_sem_pendentes`).

**Ordem de integração: A → C → B.** A primeiro porque não depende de ninguém para renderizar; C em
seguida porque B consome as funções de C; B por último porque usa A e C. **O integrador, no fim:**
(1) roda `pytest` sobre `tests` e `ruff`; (2) confere que o `app.css` importa exatamente a tabela do item
2.3 e que `telas.css` saiu; (3) junta as chaves sem uso dos relatórios e limpa os três catálogos;
(4) roda `python -m tests.arquitetura.test_codigos_de_log --gravar` (o código novo de B) e atualiza
`docs/plano-de-log.md` (tira o parágrafo do `APP-INSTANCE-BUSY` sem uso); (5) escreve
`tests/integracao/test_m3_textos.py` (app real com fábricas falsas: uma simulação inteira em inglês, e
todo texto de estado que aparece em `/api/state` tem código ou está na lista do que não se traduz) e
estende `test_m2_retratos.py` para `degraded` e `log_revert` (as chaves do `FakeServices` são as dos
serviços reais); (6) roda `roteiro_m2.mjs` e `roteiro_m3.mjs` (com e sem JS, pt e en, `--alongar`) e olha
as capturas; (7) atualiza `docs/paridade-legado.md` (item 11 e as diferenças `D-67` em diante, abaixo),
`docs/pendencias.md` (PEND-48: «App novo: na tela só com debug e só local»), `docs/homologacao.md`
(roteiro do M3), o `CHANGELOG.md`, o índice (`python scripts/gerar_indice.py`), a versão
(`3.0.0b1` em `__version__`) e esta seção, se alguma assinatura mudou.

**Diferenças novas** que o integrador registra (`D-67` em diante), cada uma com o teste citado acima:
letra mínima de 14 px e `--text-faint` mais claro (contraste AA); tabela da varredura esconde colunas por
largura (o conteúdo vai para «Detalhes») e vira cartões no celular; ações da tabela acima dela; números
da varredura em cartões; a ordem dos blocos da Gravação (Ações logo depois do item) e do Log (nível
antes do histórico); o tamanho da
interface vale só para o papel local; quem acompanha pela rede vê se há senha e os níveis do log (sem
formulário); a máscara do horário completa ao sair do campo e aceita `21h30`; «Simular gravando na
planilha» e «Ignorar o agendador» na tela, só com debug e só local; a página Log em inglês mostra a
descrição do código; o nível do log pode voltar ao padrão sozinho; a segunda abertura fica registrada na
instância viva (`APP-INSTANCE-BUSY`); retrato com parte que falhou mostra a última leitura, com aviso.

### 11. Paridade: linhas `pendente M3` → dono e teste

`u/` = `tests/unit/`, `w/` = `tests/web/`, `a/` = `tests/arquitetura/`. O integrador troca `pendente M3`
por estes testes em `docs/paridade-legado.md`.

| Linha | O que falta no legado → app novo | Dono | Teste |
|---|---|---|---|
| PAR-148 (parte da interface final) | a tela inteira no bento, por página e por faixa | A (layout) e B (páginas) | `w/test_web_css.py::test_areas_de_cada_pagina_por_faixa`; `w/test_web_paginas.py::test_paginas_no_bento_com_as_areas_na_ordem`; roteiro `roteiro_m3.mjs` |
| PAR-154 (estilos) | tema Tkinter → CSS em camadas com a marca Storio | A | `a/test_css_regras.py::test_cor_so_em_tokens`; `a/test_css_contraste.py::test_pares_de_contraste`; `w/test_web_css.py::test_tokens_do_guia_e_tons_unificados` |
| PAR-195 (janela e tamanho mínimo) | 1320×820 com mínimo 1080×680 → janela 1320×820 com mínimo 800×600, de 784×530 a 8K | A | `u/test_app_desktop.py::test_janela_abre_com_minimo_de_800x600`; roteiro (784×530 e 800×600); HOM do M3 |
| PAR-199 (cabeçalho com a marca e a versão) | «BUFALOS LTO ARCHIVER» + versão → logo Storio, «Archiver» e a versão na barra | A | `w/test_web_casca.py::test_barra_tem_logo_archiver_e_versao` |
| PAR-206 (item atual) | título, estado e barra → bloco «Item atual» desenhado por estado | B | `w/test_web_gravacao.py::test_item_atual_desenhado_por_estado` (parametrizado com os retratos de `estados_exemplo`) |
| PAR-207 (quatro números) | quatro valores → quatro cartões, 4 → 2 → 1 | A (grade) e B (cartões) | `w/test_web_css.py::test_cartoes_de_numero_vao_de_quatro_para_dois_para_um`; `w/test_web_gravacao.py::test_quatro_numeros_com_os_valores_iniciais_do_legado` |
| PAR-221 (larguras, alinhamento, colunas) | 9 colunas com largura fixa e barras de rolagem → 9 colunas por prioridade, detalhe e cartões | B | `w/test_web_varredura.py::test_tabela_por_prioridade_de_colunas`; `w/test_web_varredura.py::test_tabela_por_container_com_recuo` |
| PAR-222 (cor da linha) | verde, amarelo, vermelho → borda e fundo por estado, com o texto do status | B | `w/test_web_varredura.py::test_cor_da_linha_por_estado_com_texto` |
| PAR-264 (três áreas do Monitor) | comandos em verde, resposta, histórico → três áreas com rolagem própria | B | `w/test_web_monitor_log.py::test_monitor_tres_areas_desenhadas` |

Depois do M3 nenhuma linha fica `pendente M3`; o que sobra para o M4 é documentação e homologação.

### 12. O que a integração mudou (3.0.0-beta.1)

- **Códigos de texto novos** (`services/text_codes.py`): `connection.action.connect`
  (`p5.ops.connection.ACTION`), `connection.action.tape` («Validando fita e espaço em disco no Plano
  {plan}», `p5/ops/tape_space.py`) e `connection.action.submit` («Submetendo arquivamento da pasta
  '{folder}' no Plano {plan}», `p5/ops/submit.py`), mais os três em `monitor.action_text.*` com «Ação: »
  na frente. Sem eles, «Ação» da conexão e do Monitor ficava em português durante a gravação. Constantes
  novas no módulo: `TAPE_ACTION` e `SUBMIT_ACTION` (o texto de `p5/` não mudou). Testes:
  `u/test_services_text_codes.py::test_toda_acao_do_p5_tem_modelo` (lê o código-fonte de `p5/`) e
  `tests/integracao/test_m3_textos.py` (simulação inteira em inglês pelo app real).
- **Dublê:** `FakeServices.load` saiu (o `Services` real não tem e o `test_m2_retratos` cobra a mesma
  forma); os testes da área C usam `apoio_servicos.carregar_retrato(services, retrato)`.
- **Tokens:** os apelidos `--fs-2xs` e `--fs-xs` saíram (item 2.1).
- **Roteiro e2e:** o `axe.run` de `roteiro_m3.mjs` roda com `preload: false` (o preload relia as folhas e
  pedia os `@import` aninhados relativos ao endereço da página, com 404 no log; o navegador resolve
  certo).
- **Gravação em janela baixa** (`bento-gravacao.css`, item 3.3): com `max-height: 44em`, `--areas-f2`
  passa a `"cab cab" "avisos avisos" "resultado resultado" "item acoes" "item agendador" "numeros numeros"
  "console console" "config config"`. Sem isso, com a faixa de resultado na tela, o roteiro reprovava
  784×530 e 800×600 (botões de início fora da primeira tela). Teste:
  `w/test_web_css.py::test_janela_baixa_sobe_as_acoes_acima_dos_numeros`.
- **Aviso** (`components/aviso.css`): `overflow-wrap: anywhere`, para texto longo sem espaço (caminho,
  ou o catálogo alongado em 35 % do roteiro) não criar rolagem lateral no celular. Teste:
  `w/test_web_css.py::test_aviso_quebra_palavra_longa`.
- Nenhuma outra assinatura dos itens 1 a 11 mudou.

## Agendador pela tela (3.0.0-rc.6)

O agendador é só configuração: quem grava é o fluxo live **armado** (rodando e esperando a janela em
`archive.schedule.wait_for_window`). Até a rc.5 o fluxo só era armado na abertura (`auto_start`) ou por
«Iniciar gravação real»; ligar a caixa não armava nada (logs de 17/12 e 18/12) e desmarcar a caixa com o
fluxo esperando liberava o job real sem aviso (08/12). `archive/`, `p5/` e `sheets/` não mudaram.

```python
# services/schedule_status.py (função pura; usa archive.schedule.window_rule, a mesma regra do fluxo)
def schedule_status(flow: dict, settings: dict, now: datetime) -> dict
    # {"state", "summary", "button", "enabled", "inside", "overnight", "waiting", "start", "end",
    #  "next_day", "minutes_left", "text", "window_text", "segments", "now_minute"}
    # state: off | off_running | unarmed | unarmed_inside | armed | recording | finishing | watching |
    #        retry | stopping;  summary: off | unarmed | armed | running | stopping
    # button: plain | program | inside;  waiting = state == "armed" (fluxo esperando fora da janela)

# services/schedule_service.py
@dataclass(frozen=True)
class ScheduleRequest: enabled, start, end, choice="salvar", origin="", interactive=False,
                       confirmed=False, aware_read_only=False
class ScheduleService:
    def __init__(self, runtime, archive, settings, watch) -> None
    def status(self) -> dict                    # schedule_status com os retratos e a hora de agora
    def attach(self) -> None / detach(self)     # FLOW ou SETTINGS no barramento -> publica "SCHEDULE"
    def save(self, request: ScheduleRequest) -> str
        # ask_arm | ask_disable | armed | saved_only | cancelled | run_now | saved_running |
        # confirm_read_only | busy | saved | unchanged | invalid | no_config | write_failed
    def arm(self, request) -> str               # archive.start("live", origem da tela, auto=False)
    def stop(self, origin) -> str               # "cancelled" na espera; senão o código do archive
```

- `Services.schedule` (montado em `app/wiring.py`) e a parte `schedule` do retrato único
  (`Services.snapshot()`, calculada com os retratos de fluxo e configurações já lidos). O evento
  `SCHEDULE` (tópico `state`) leva `{"schedule": ...}`; `web/state_texts.py` põe `i18n` nele
  (`schedule.text.*` e `schedule.window.*` em `services/text_codes.py`).
- Regras de `save`: horário torto → `save_scheduler` (invalid, sem perguntar). Ligado e nada rodando →
  `ask_arm` até vir `programar` confirmado (salva e arma) ou `so_salvar` (salva). Desligar com
  `waiting` → `ask_disable` até vir `cancelar_programacao` (pede a parada **antes** de desligar a caixa,
  senão a espera seguiria para a gravação) ou `gravar_agora` confirmado (com PEND-03 exige o aviso extra).
  Desligar com o fluxo rodando fora da espera → `saved_running`.
- Rotas (`web/routes/archive_schedule.py`): `POST /gravacao/agendador` (campos `acao`, `ativo`, `inicio`,
  `fim`, `confirmado`, `ciente_somente_leitura`) e `GET /gravacao/agendador/confirmar?tipo=programar|desligar`
  (confirmação sem JS; papel de controle). `POST /gravacao/parar` passa por `schedule.stop`.
  `POST /gravacao/iniciar` não grava mais o horário quando há fluxo rodando.
- Tela: `_gravacao_agendador.html` (frase, formulário único), `_agendador_linha.html` (SVG de 24 h só com
  atributos), `_agendador_dialogos.html` e `agendador_confirmar.html`; `static/js/agendador.js` (diálogos,
  atalhos, linha do tempo e `/api/state` a cada minuto); `components/agendador.css`.
- Log: `SVC-SCHED-ARM`, `SVC-SCHED-CANCEL`, `SVC-SCHED-RUN-NOW`, `SVC-SCHED-SAVE-ONLY` (origem, janela, estado
  e a hora do pedido). Paridade: D-80 a D-84.
