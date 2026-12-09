# Análise do legado: fluxo-config-log

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

## 1. Índice

### `src/main.py`
| Linha | Símbolo | Assinatura | Resumo |
|---|---|---|---|
| 10 | (efeito de módulo) | `sys.path.append(<dir src>)` | Põe `src/` no path, porque os imports são "planos" (`import config`, `from logger import ...`). |
| 12-17 | (efeito de módulo) | — | No Windows, troca o encoding de stdout/stderr para UTF-8 e ignora qualquer erro. |
| 19-22 | imports | `logger`, `config`, `SpreadsheetReader`, `LTOWriter, SSHState, LTOJobState` | Importar `config` já lê o INI e pode gravar nele (ver §3). `LTOJobState` é importado e nunca usado. |
| 24 | `get_local_folder_info` | `(path_str: str, dry_run: bool, scan_callback: Optional[Callable[[int,int],None]]=None) -> tuple[bool,int,int,str]` | Varre a pasta com `os.walk` e soma tamanho e número de arquivos (ignora symlinks). Em dry run, se a pasta não existe, simula 250 GB e 1500 arquivos. Retorna `(ok, bytes, arquivos, erro)`. |
| 78 | `is_within_schedule` | `(start_str: str, end_str: str) -> tuple[bool,str]` | Diz se a hora atual está na janela HH:MM. Trata janela que cruza a meia-noite. Se início == fim, a janela está sempre ativa. Se der erro, libera a execução (retorna `True`). |
| 102 | `run_backup_flow` | `(dry_run: bool, event_callback: Callable[[str,dict],None], sheet_write: bool=False, ignore_schedule: bool=False) -> None` | Laço principal Planilha → P5/LTO. Emite eventos para o callback e registra no log. |
| 106 | `log` (aninhada) | `(msg, complex_msg="", level="info")` | Grava no `logger` **e** emite o evento `LOG`. |
| 145 | `update_sheet_status` (aninhada) | `(path, status, row) -> bool` | Atualiza o status da linha. Com dry run e sem `sheet_write`, só registra a simulação. |
| 154 | `update_sheet_job_id` (aninhada) | `(job_id, row) -> bool` | Mesma lógica, para o Job ID. |
| 312 | `scan_cb` (aninhada no laço) | `(files, size)` | Repassa o progresso da varredura como evento `SCANNING`. |
| 355 | `prog_cb` (aninhada no laço) | `(progress_data)` | Repassa o progresso do job como evento `JOB_PROGRESS`. |
| 410 | `main` | `()` | Lê os argumentos (argparse) e despacha para o modo `--scan`, para o `--cli` ou para a GUI Tkinter. |
| 491 | `cli_callback` (aninhada) | `(event_type: str, data: dict)` | Mostra no terminal os eventos do fluxo. |
| 531 | guard | `if __name__ == "__main__": main()` | — |

### `src/config.py`
| Linha | Símbolo | Tipo | Resumo |
|---|---|---|---|
| 6 | `load_dotenv()` | efeito | Carrega o `.env` sem caminho explícito, usando a busca padrão do dotenv. |
| 12-15 | `BASE_DIR` | Path | No executável congelado, é a pasta do `.exe`. Rodando como script, é a pasta-pai de `src/`. |
| 17 | `CONFIG_INI_PATH` | Path | `BASE_DIR / "config.ini"`. |
| 19 | `parse_config_ini(filepath: Path) -> dict` | func | Achata **todas** as seções num único dict. Normaliza `ID`, `Page` e `processar_logado`; as outras chaves ficam em minúsculas (configparser). |
| 49 | `APP_CONFIG` | dict | Resultado do parse. |
| 53-66 | (efeito de import) | bloco | Se não existe a chave `debug`, **reescreve o config.ini** com `[General] debug=false`. |
| 68 | `DEBUG` | bool | Vem de `debug`. Só a GUI usa (`gui.py:181,308,404`). |
| 70 | `set_debug(enabled: bool)` | func | Altera `DEBUG` e grava `[General] debug`. **Nenhum código chama.** |
| 92-94 | `LTO_DRIVE_PATH`, `SPREADSHEET_PATH`, `OUTPUT_DIR` | str (env) | Padrões: `T:\`, `BASE_DIR/dados.xlsx`, `BASE_DIR/output`. **Não são usados em nenhum outro lugar.** |
| 96 | `os.makedirs(OUTPUT_DIR)` | efeito | Cria a pasta `output/` no import. |
| 99-104 | `P5_NAME`, `P5_IP`, `P5_USER`, `P5_PASSWORD`, `P5_VOLUME`, `NSDCHAT_PATH` | str | Dados do P5. `P5_NAME` não é usado. |
| 107-115 | `USE_SSH`, `SSH_HOST`, `SSH_PORT`(int), `SSH_USER`, `SSH_PASSWORD`, `SSH_KEY_PATH`, `SSH_USE_SUDO`, `SSH_USE_AWSOCK`, `SSH_NSDCHAT_PATH` | misto | Dados do SSH remoto. Sem valor no INI, host, usuário e senha caem nos do P5. |
| 118-120 | `SPREADSHEET_ID`, `SPREADSHEET_PAGE`, `PROCESSAR_LOGADO` | str/str/bool | Planilha. Há um **ID real de planilha fixo no código como padrão** (linha 118); não reproduzo aqui. |
| 122 | `set_processar_logado(enabled: bool)` | func | Altera a global e grava `[GoogleSheets] processar_Logado`. A GUI chama em `gui.py:886`. |
| 144-146 | `SCHEDULER_ENABLED`, `SCHEDULER_START`, `SCHEDULER_END` | bool/str/str | Agendador. |
| 148 | `set_scheduler_config(enabled: bool, start: str=None, end: str=None)` | func | Altera as globais e grava a seção `[Scheduler]`. A GUI chama em `gui.py:892,904,928`. |
| 179-190 | `GOOGLE_CREDS_PATH` | str/None | Primeira chave encontrada entre `credentials_path`, `credentials`, `json_path`, `json`; se nenhuma, a variável `GOOGLE_APPLICATION_CREDENTIALS`. Caminho relativo é resolvido contra `BASE_DIR`. |
| 193-194 | `LTO_WRITE_SPEED_MB`, `LTO_FILE_OVERHEAD` | float (env) | Padrões 120.0 e 0.05. Servem para estimar o ETA no `monitor_job`. |

### `src/logger.py`
| Linha | Símbolo | Resumo |
|---|---|---|
| 9-12 | `BASE_DIR` | Mesma lógica de `config.py`, duplicada. |
| 14 | `LOG_FILE_PATH` | `BASE_DIR / "ingest.log"`. |
| 16 | `class IngestLogger` | Singleton com lock de classe (`_lock`) e um lock por instância para o arquivo (`_file_lock`). |
| 25 | `__new__` | Cria a instância única de forma thread-safe. |
| 32 | `__init__(gui_callback=None)` | Na primeira vez, inicializa. Nas seguintes, só troca o callback. |
| 43 | `set_gui_callback(callback)` | Registra para onde a GUI recebe as linhas (`gui.py:72`). |
| 46 | `log(simple_msg, complex_msg="", level="INFO") -> str` | Formata a linha, grava no arquivo e então chama o callback ou faz `print`. |
| 82-95 | `info/success/warning/error/debug(simple_msg, complex_msg="")` | Atalhos por nível. |
| 98 | `logger = IngestLogger()` | Instância global. |
| 100 | `get_logger()` | Retorna a instância. Não é usada em lugar nenhum. |

### Demais arquivos
- `src/__init__.py`: só tem um comentário. Os imports do projeto não tratam `src` como pacote.
- `src/python`: arquivo vazio de 0 bytes, lixo (não estava na lista, apareceu no `ls`).

### Tipos externos citados por `main.py` (`src/lto_writer.py`)
- `SSHState` (13): `DISCONNECTED`, `CONNECTING`, `CONNECTED_USER`, `CONNECTED_ROOT`.
- `LTOJobState` (19): `IDLE`, `CHECKING_CONNECTION`, `CHECKING_SPACE`, `SUBMITTING`, `MONITORING`, `COMPLETED`, `ERROR`.

---

## 2. Fluxo completo

### 2.1 `main()` (`main.py:410-529`)

**Argumentos (411-418):**
- `--cli`: modo terminal.
- `--live`: gravação real, só funciona junto com `--cli`.
- `--dryrun`: `store_true` com `default=None`, então o valor é `None` ou `True`.
- `-sheet` / `--sheet` / `--dryrun-sheet` (dest `dryrun_sheet`): simula a gravação LTO mas escreve na planilha real.
- `--ignore-schedule`: ignora o agendador.
- `--scan <caminho>`: varre a pasta e compara com o P5 e a planilha.
- `--auto-add`: junto com `--scan`, insere na planilha os itens não logados com status AutoLogagem.

**Modo `--scan` (422-472). Tem prioridade sobre todo o resto.**
1. Faz o import tardio de `scanner.FolderScanner` e imprime um cabeçalho.
2. Cria um `SpreadsheetReader` e chama `read_data()`. O resultado pode ser `None` e não é verificado.
3. Monta o dict `p5_config` (cópia de 163-178).
4. Cria o `LTOWriter` com `dry_run = args.dryrun if not None else True`. **Na prática é sempre `True`.**
5. Cria o `FolderScanner` com `dry_run = args.dryrun or False`. O padrão é o inverso do writer (ver §6).
6. Chama `scanner.scan_and_compare(args.scan, df_sheet=df_sheet)` dentro de `try/finally writer.close()`.
7. Imprime uma tabela com `local_path`, `p5_status_str`, `sheet_status` e `size_gb`, e junta os itens com `r['selected']`.
8. Se `--auto-add` e houver itens, chama `reader.append_autologagem_rows(items)` e imprime só a mensagem. `succ` e `added` são ignorados.
9. Termina com `return`.

**Modo `--cli` (474-520)**
1. Começa com `dry_run=True` e `sheet_write=False`.
2. Se `--dryrun-sheet`: `dry_run=True`, `sheet_write=True`. Senão, se `--live`: `dry_run=False`, `sheet_write=True`. A flag `--dryrun` não muda nada aqui.
3. Monta o cabeçalho (`logger.info(header, f"args={args}")`) e o imprime.
4. Define `cli_callback`, que trata estes eventos:
   - `LOG`: imprime `[LEVEL] msg`.
   - `START`, `START_ITEM`.
   - `SCANNING` e `JOB_PROGRESS`: linhas com `\r` (pct, elapsed, eta, speed).
   - `ITEM_COMPLETE`.
   - `WAITING_SCHEDULE`: o texto usa os padrões fixos `'21:00'`/`'06:00'`.
   - `FINISHED`: mostra contagens de sucesso e erro.
5. Chama `run_backup_flow(dry_run, cli_callback, sheet_write, args.ignore_schedule)`. Não há `try` em volta: qualquer exceção derruba o processo.

**Modo GUI (521-529)**
- Faz `import gui` e chama `gui.run_gui()`. Um `ImportError` é registrado no log, impresso e encerra com `sys.exit(1)`.
- A GUI (`gui.py:949`) chama `run_backup_flow(dry_run=dry_run, event_callback=event_cb)` **sem `sheet_write` e sem `ignore_schedule`**. A GUI, portanto, nunca usa o modo DRYRUN-SHEET e sempre respeita o agendador.
- Os eventos vão para uma `queue`. Exceções são capturadas em `gui.py:950-952`, que então emite `FINISHED/critical_error`.
- A GUI inicia sozinha, 800 ms depois de abrir, se o agendador estiver ativo (`gui.py:78`).

### 2.2 `run_backup_flow` (`main.py:102-408`)

**Contrato de eventos.** O novo frontend precisa reproduzir exatamente estes:

| Evento | Payload |
|---|---|
| `LOG` | `{msg, level, complex}` |
| `WAITING_SCHEDULE` | `{start, end, now, active:False}` + uma flag opcional: `connection_error`, `sheet_error`, `idle_waiting`, `paused_in_loop` ou `cycle_complete` |
| `START` | `{total_items}` |
| `START_ITEM` | `{index, total, path}` |
| `SCANNING` | `{files, size}` |
| `JOB_SUBMITTED` | `{job_id}` |
| `JOB_PROGRESS` | dict vindo de `monitor_job` (o CLI usa `pct`, `elapsed`, `eta`, `speed`) |
| `ITEM_COMPLETE` | `{index, path, status}` |
| `FINISHED` | `{success_count, error_count, status}`, com status `critical_error`, `no_work` ou `success` |

**Passo a passo:**
1. Define o rótulo de modo: PRODUÇÃO/LIVE, "SIMULAÇÃO NA PLANILHA / DRYRUN-SHEET" (dry run + `sheet_write`) ou "SIMULAÇÃO/DRYRUN (Seguro)". Registra no log (110-114).
2. **`while True` externo (116):** cada volta é um ciclo.
3. **Espera pela janela (117-134).** Só roda se `config.SCHEDULER_ENABLED and not ignore_schedule`.
   - O laço interno é `while config.SCHEDULER_ENABLED` e lê a global **a cada volta**. Desligar o agendador pela GUI (`set_scheduler_config`) libera a execução na hora.
   - Chama `is_within_schedule(...)`. Se ativo, registra "retomando" (só se já tinha avisado que estava esperando) e sai do laço.
   - Senão, registra uma única vez "fora do horário", emite `WAITING_SCHEDULE` e faz `time.sleep(5)`.
4. Registra "carregando configurações" e "conectando à planilha" (136-137). **O DEV inclui ID da planilha, caminho das credenciais, host e usuário SSH.**
5. Cria um `SpreadsheetReader(id, page, creds)` novo **a cada ciclo** (139).
6. Define os closures `update_sheet_status` e `update_sheet_job_id` (145-161). Com `dry_run and not sheet_write`, só registram `[SIMULAÇÃO PLANILHA]` e retornam `True`. Senão chamam `reader.update_status(path,status,row)` ou `reader.update_job_id(job_id,row)`; se falhar, registram warning.
7. Monta o `p5_config` (163-178) e cria `LTOWriter(p5_config, dry_run, log_fn=None)` (180).
8. **`try:` (182)**
   1. `writer.check_connection()` (184).
      - Falhou e **não** é dry run, com agendador ativo: warning, emite `WAITING_SCHEDULE{connection_error}`, `sleep(300)` e `continue`.
      - Falhou sem agendador: error, emite `FINISHED{0,0,critical_error}` e `return`.
      - Falhou em dry run: warning e segue.
      - **Os logs das linhas 187 e 198 gravam o `p5_config` inteiro, com `password` e `ssh_password`, no ingest.log.**
   2. Registra `writer.ssh_state.value` e `.name` (204). É o **único uso de `SSHState`** em `main.py`. `LTOJobState` não é lido aqui; o `LTOWriter` altera `job_state` internamente (`lto_writer.py:392,425,507,558,580,749-778`).
   3. `df = reader.read_data()`. Se `df is None` ou `not reader.validate_data(df)`: com agendador, warning, `WAITING_SCHEDULE{sheet_error}`, `sleep(300)`, `continue`; sem agendador, error, `FINISHED critical_error`, `return` (206-223).
   4. A coluna de caminho é `df.columns[0]` e a de status é `df.columns[1]`, ou seja, posicional (225-226).
   5. Filtro: `target_statuses = ["processar","autologagem"]`, mais `"logado"` se `PROCESSAR_LOGADO`. A comparação é `strip().lower()` (228-232).
   6. Monta o texto descritivo dos status e registra quantos itens estão pendentes (235-239).
   7. Se `total_todo == 0`: com agendador, `WAITING_SCHEDULE{idle_waiting}`, `sleep(300)`, `continue`; sem agendador, `FINISHED{no_work}`, `return` (241-256).
   8. Emite `START{total_items}` (258).
   9. Valores fixos no código: `plan_id = "10002"`, `client_name = "localhost"` (260-261). Zera os contadores e `paused_by_schedule`.
   10. **Laço por item** (`enumerate(df_todo.iterrows(), 1)`, 267):
       1. Com agendador ativo, se a janela já fechou: warning, `paused_by_schedule=True`, `break` (268-273).
       2. `local_path = str(cell).strip().strip('\'"').strip()`. A linha da planilha é `df_idx + 2`, supondo cabeçalho na linha 1 e índice padrão (275-276).
       3. Emite `START_ITEM` e registra "Processando item [i/n]".
       4. Caminho vazio ou "nan"/"none"/"null": status **`"erro"` em minúsculas**, `error_count++`, `ITEM_COMPLETE{erro}`, `continue` (286-291).
       5. **Revalidação do status ao vivo** (293-307): `reader.get_status_of_row(row)`. Se o valor existe, não está vazio e não está na lista de alvos (recalculada, duplicada), registra warning, emite `ITEM_COMPLETE{status=live_status}` e `continue`. Esse item **não conta** como sucesso nem erro. Se o retorno for `None` (erro de leitura), o item segue.
       6. Grava o status `"Processando"` (309-310).
       7. `get_local_folder_info(local_path, dry_run, scan_cb)`, que emite `SCANNING`. Se falhar: `"Erro"`, `error_count++`, `ITEM_COMPLETE`, `continue` (315-322).
       8. `writer.convert_path(local_path)` faz a conversão Windows → P5 e registra o log (326-327).
       9. `writer.check_tape_space(plan_id, size_bytes)` retorna `(ok, msg)`. Se falhar: `"Erro"`, `continue` (329-338).
       10. `writer.archive_folder(plan_id, client_name, p5_path)` retorna `(ok, job_id ou erro)`. Se falhar: `"Erro"`, `continue` (340-347).
       11. Emite `JOB_SUBMITTED{job_id}` e chama `update_sheet_job_id(job_id,row)` (349-353).
       12. `writer.monitor_job(job_id, total_bytes, file_count, write_speed_mb=config.LTO_WRITE_SPEED_MB, overhead_per_file=config.LTO_FILE_OVERHEAD, progress_callback=prog_cb)`, que emite `JOB_PROGRESS` e retorna `(ok, final_status)`. Essa chamada bloqueia até o fim do job (358-365).
       13. Grava `final_status` na planilha, soma o contador e emite `ITEM_COMPLETE` (367-373).
   11. Depois do laço:
       - Se `paused_by_schedule`: registra e emite `WAITING_SCHEDULE{paused_in_loop}`. **Não há `sleep` nem `continue` explícito.** O fluxo cai no `finally` e o `while True` recomeça, voltando ao passo 3.
       - Senão, registra a conclusão. Com agendador: `WAITING_SCHEDULE{cycle_complete}`, `sleep(300)`, `continue`. Sem agendador: `FINISHED{success}`, `return` (375-403).
9. **`finally` (404-408):** `writer.close()`, engolindo exceções. Roda também a cada `continue` e `return`.
10. Não há `except`. Qualquer exceção de reader, writer ou pandas propaga para o chamador.
11. **Não existe mecanismo de cancelar ou parar.** Os `time.sleep(5/300)` não podem ser interrompidos e `monitor_job` bloqueia. A GUI usa uma thread daemon.

### 2.3 `get_local_folder_info` (24-76)
1. Se o caminho não existe ou não é diretório: em dry run, devolve o mock (250 GiB, 1500 arquivos) e chama o callback uma vez; fora de dry run, registra error e retorna `False`.
2. Percorre com `os.walk` e soma `st_size` dos arquivos que existem e não são symlink. Erros de `stat` vão para `logger.debug`.
3. No máximo uma vez por segundo, escreve `\r` direto em `sys.stdout` **e** chama o callback.
4. No fim, escreve a linha final em stdout, chama o callback e registra `logger.success`.

### 2.4 `is_within_schedule` (78-100)
- Converte "HH:MM".
- Se `start > end`, a janela cruza a meia-noite: ativo quando `now >= start or now <= end`.
- Se `start < end`: ativo quando `start <= now <= end`.
- Se iguais: sempre ativo.
- Exceção: registra em debug e retorna `True` (falha liberando a execução).

---

## 3. Configuração

### Caminho do arquivo
- `BASE_DIR` (`config.py:12-15`): `Path(sys.executable).parent` quando `sys.frozen` (PyInstaller); senão `src/..`.
- O INI fica em `BASE_DIR/config.ini`. O log fica em `BASE_DIR/ingest.log`, com a mesma lógica duplicada em `logger.py:9-14`.

### Leitura
- `parse_config_ini` achata **todas as seções num único dict**. Se duas seções tiverem a mesma chave, vale a última. As seções em si são ignoradas.
- Só `id`→`ID`, `page`→`Page` e `processar_logado` são normalizadas; o resto fica em minúsculas.
- A leitura acontece **uma única vez, no import**. Mudanças só entram em vigor por meio das funções `set_*` ou reiniciando o app.
- `run_backup_flow` relê as globais `config.*` a cada ciclo, então as funções `set_*` valem sem reiniciar.
- Se o arquivo não existe, registra warning e devolve um dict vazio (só valem os padrões). Erro de parse vira `logger.error` e o dict fica parcial.

### Chaves (as seções são só documentação, ver acima)
| Seção (exemplo) | Chave | Tipo | Padrão no código | Onde |
|---|---|---|---|---|
| P5 | `name` | str | "P5" | `config.py:99` (não é usada) |
| P5 | `ip` | str | "192.168.1.11" | 100 |
| P5 | `user` | str | "administrador" | 101 |
| P5 | `password` | str (segredo) | "" | 102 |
| P5 | `volume` | str | "/Volumes/volume_ocf" | 103 |
| P5 | `nsdchat_path` | str | "" (o writer tenta detectar) | 104 |
| P5 | `use_ssh` | bool (`true/1/yes`) | false | 107 |
| P5 | `ssh_host` | str | `ip` | 108 (ausente do example) |
| P5 | `ssh_port` | int | 22 | 109 (`int()` sem proteção; ausente do example) |
| P5 | `ssh_user` | str | `user` | 110 (ausente do example) |
| P5 | `ssh_password` | str (segredo) | `password` | 111 (ausente do example) |
| P5 | `ssh_key_path` | str | "" | 112 (ausente do example) |
| P5 | `ssh_use_sudo` | bool | false | 113 |
| P5 | `ssh_use_awsock` | bool | **true** no código, `false` no example | 114 |
| P5 | `ssh_nsdchat_path` | str | "/usr/local/aw/bin/nsdchat" (o example usa outro caminho Linux) | 115 |
| GoogleSheets | `ID` | str | ID real fixo no código (não reproduzido) | 118 |
| GoogleSheets | `Page` | str | "CLIENTE EXEMPLO" (o example usa "Ingest") | 119 |
| GoogleSheets | `credentials_path` / `credentials` / `json_path` / `json` | str | env `GOOGLE_APPLICATION_CREDENTIALS` | 179-190 |
| GoogleSheets | `email`, `ingest_json` | str | — | **Não são lidas por nada** (estão só no example) |
| GoogleSheets | `processar_Logado` | bool | false | 120 |
| General | `debug` | bool (`true/1/yes`) | false (é gravada se faltar) | 53-68 |
| Scheduler | `scheduler_enabled` | bool (`true/1/yes/on`) | true | 144 |
| Scheduler | `scheduler_start` / `scheduler_end` | "HH:MM" | "21:00" / "06:00" | 145-146 |

### Variáveis de ambiente (via `.env` ou ambiente)
| Variável | Padrão | Uso |
|---|---|---|
| `LTO_DRIVE_PATH` | `T:\` | Morta |
| `SPREADSHEET_PATH` | `BASE_DIR/dados.xlsx` | Morta |
| `OUTPUT_DIR` | `BASE_DIR/output` | Morta, mas a pasta é criada no import |
| `GOOGLE_APPLICATION_CREDENTIALS` | — | Fallback das credenciais Google |
| `LTO_WRITE_SPEED_MB` | 120.0 | Estimativa de ETA |
| `LTO_FILE_OVERHEAD` | 0.05 | Estimativa de ETA |

Nenhuma dessas variáveis aparece documentada no example.

### Gravação
São quatro blocos quase idênticos de ler-modificar-gravar com um `ConfigParser` novo e `open("w")`:
- Bootstrap do `debug`, no import (55-63).
- `set_debug` (77-85), que ninguém chama.
- `set_processar_logado` (130-138).
- `set_scheduler_config` (163-173).

Consequências:
- O arquivo inteiro é reescrito, **perdendo comentários e formatação** e passando as chaves para minúsculas (`ID`→`id`, `Page`→`page`, `processar_Logado`→`processar_logado`). A leitura continua funcionando porque normaliza para minúsculas.
- Não há lock nem gravação atômica (arquivo temporário + rename). Duas threads gravando ao mesmo tempo podem corromper o arquivo.
- Se o INI não existe, o bootstrap do `debug` **cria um config.ini só com `[General]`**.

### Segredos
- `config.ini` guarda as senhas do P5 e do SSH em texto puro.
- O `.gitignore` (`legado/Bufalos/.gitignore:140-143`) ignora `.env`, `*.xlsx` e `*.csv`, mas **não** ignora `config.ini` nem o JSON de conta de serviço Google. Existem cópias do JSON de credenciais e do config.ini na raiz do projeto e em `dist/`.

---

## 4. Log

### Desenho atual
- **Formato:** `dd-mm-aaaa - HH-MM-SS -> [NÍVEL] mensagem simples | [DEV: detalhes]`. O sufixo DEV só aparece se `complex_msg` não está vazio (`logger.py:51-61`). A hora usa hífens e não tem milissegundos.
- **Níveis:** texto livre passado para `.upper()`. Os atalhos são INFO, SUCCESS, WARNING, ERROR e DEBUG. O `main.py` passa níveis em minúsculas pela função `log()`.
- **Arquivo:** `BASE_DIR/ingest.log`, aberto em modo append e fechado **a cada linha**, sob `_file_lock`. Se a gravação falhar, avisa em stderr.
- **Rotação:** nenhuma. O `ingest.log` atual tem cerca de 217 KB e cresce sem limite.
- **Saída:** se há `gui_callback`, chama `callback(linha, NÍVEL)` (exceções são engolidas). **Senão**, faz `print`. As duas opções são exclusivas.
- **Thread-safety:** só a escrita no arquivo é protegida. O callback e o `print` rodam fora do lock, então a ordem entre threads pode diferir entre o arquivo e a GUI. A GUI repassa as linhas para uma `queue`, como `LOGGER_LINE` (`gui.py:108-110`).
- **Caminhos paralelos:**
  - `run_backup_flow.log()` grava no logger **e** emite o evento `LOG`.
  - `LTOWriter._log` grava no logger e chama `log_fn` se existir (`lto_writer.py:115-126`). `main.py` passa `log_fn=None`.

### Limitações
1. Não usa o módulo `logging` da biblioteca padrão. Logs de paramiko, gspread, google-auth e urllib3 se perdem, e não há handlers, filtros nem formatters configuráveis.
2. Não há filtro de nível. `config.DEBUG` **não afeta** o logger: `logger.debug` sempre grava. Não existe nível configurável, nem TRACE ou nível mais verboso.
3. Não há rotação, retenção ou compressão, nem log separado por execução ou por dia.
4. O timestamp não tem milissegundos nem fuso horário, e o formato `HH-MM-SS` atrapalha o parse.
5. As linhas não trazem thread, processo, módulo, função ou linha de origem.
6. Não há identificador de correlação (run_id do ciclo, id do item ou linha da planilha, job_id do P5) em todas as linhas. O contexto só aparece no texto DEV, quando alguém lembra de pôr.
7. Não há saída estruturada (JSON Lines). O DEV é texto livre `chave=valor`, difícil de filtrar no frontend.
8. Exceções são registradas só com `str(e)`, **sem traceback** (`main.py:60,99,526`; `config.py:44,141,176`).
9. **Não há mascaramento de segredos.** `main.py:187,198` gravam o `p5_config` inteiro, com senhas. As linhas 136-137 expõem ID da planilha, usuário SSH e caminho das credenciais.
10. **Saída duplicada no CLI:** sem callback, o logger já imprime a linha, e o `cli_callback` imprime `[LEVEL] msg` de novo. Além disso, `get_local_folder_info` escreve `\r` em stdout e o `SCANNING` do CLI também. Na GUI, cada mensagem do fluxo chega duas vezes: como `LOGGER_LINE` e como evento `LOG`.
11. Quando há callback, o console fica mudo. O exe tem `console=True`, mas o operador não vê nada no terminal.
12. Exceções no callback são engolidas em silêncio (75-76).
13. Abrir e fechar o arquivo a cada linha custa caro num log muito verboso.
14. `BASE_DIR` duplicado. Se o exe estiver numa pasta sem permissão de escrita (ex.: Program Files), o log falha e só avisa em stderr. Não há fallback para `%LOCALAPPDATA%` ou `~/.local/state`.
15. Não há cabeçalho de sessão: versão do app, SO, Python, caminho do config, modo e argumentos (só o CLI registra `args`).
16. Não há registro das trocas de estado de `SSHState` e `LTOJobState` como eventos próprios. `main.py` registra `SSHState` uma vez por ciclo.
17. Não há medição de duração das etapas (varredura, check_space, submit, monitor), nem métricas por item.
18. O singleton `__init__(gui_callback)` permite trocar o callback sem querer. Só existe um consumidor (não há fan-out para vários assinantes, ex.: WebSocket + arquivo + console).
19. `SUCCESS` não é um nível padrão. A grafia "WARNING" e os níveis livres impedem validação.
20. O texto da mensagem fica misturado com a apresentação ("[SIMULAÇÃO PLANILHA]" embutido).

---

## 5. Empacotamento (`BufalosArchiver.spec`)
- `Analysis(['src\\main.py'], pathex=['src'])`. O caminho com barra invertida é exclusivo do Windows.
- `datas=[]` e `binaries=[]`.
- `hiddenimports=['pandas.plotting','scanner']`. O `gui` é importado de forma tardia dentro de `main()`.
- `excludes=['matplotlib','matplotlib_inline','scipy','IPython','PIL','sqlite3','tkinter.test']`. O Tkinter continua incluído.
- É um build **onefile**: `EXE` recebe `a.binaries` e `a.datas` e não há `COLLECT`. Em execução, o conteúdo é extraído para `sys._MEIPASS`.
- `name='BufalosArchiver'`, `console=True`, `upx=True`. Não há `icon=` nem `version=`. `debug=False`.
- Pastas `build/BufalosArchiver` e `dist/` já existem. `dist/` tem `config.ini`, o JSON de credenciais, `ingest.log` e `output/`: esses arquivos externos são copiados à mão para o lado do exe.
- `requirements.txt`: pandas, openpyxl, python-dotenv, gspread, google-auth, google-auth-oauthlib, paramiko. Só há versão mínima, sem pin. Não inclui pyinstaller. `openpyxl` parece servir só ao legado `SPREADSHEET_PATH`, que está morto (confirmar nos outros módulos).
- `pyrightconfig.json`: `include ["src","test_v2_features.py"]`, `extraPaths ["src"]`.

**O que muda com HTML/CSS estáticos:**
1. Adicionar os estáticos em `datas`, por exemplo `('src/web', 'web')` ou `('frontend/dist', 'web')`, além dos assets da marca Storio (logo, fontes, favicon).
2. Separar dois diretórios em tempo de execução:
   - **recursos somente leitura:** `sys._MEIPASS` quando congelado, `Path(__file__)` em desenvolvimento;
   - **dados graváveis** (config.ini, logs, credenciais): continua `BASE_DIR` (pasta do exe) ou passa para um diretório de dados do usuário.

   Hoje existe só `BASE_DIR`, nos dois módulos.
3. Se usar pywebview, FastAPI/uvicorn ou websockets: incluir as dependências e `hiddenimports` (uvicorn costuma pedir `uvicorn.logging`, `uvicorn.protocols.*`, `uvicorn.lifespan.on`). Revisar os `excludes`: por exemplo, PIL é excluído e algumas bibliotecas de webview podem precisar dele.
4. Retirar o Tkinter (`tkinter.test` hoje está em `excludes`, mas o tkinter em si entra no build).
5. Renomear para `name='Storio-Archiver'`, adicionar `icon=` com o logo Storio e um version file.
6. Decidir `console=False` para a UI, com o log indo para arquivo.
7. Trocar o caminho por `os.path.join` ou `/` para funcionar em várias plataformas.
8. Considerar onedir (`COLLECT`) para inicializar mais rápido e servir os estáticos sem extração.
9. Incluir `config.ini.example` em `datas` ou gerar um config padrão no primeiro uso.

---

## 6. Bugs, código morto, duplicações e funções grandes

### Bugs e riscos
1. **Senhas no log:** `main.py:187,198` gravam o `p5_config` com `password` e `ssh_password`.
2. **A GUI ignora DRYRUN-SHEET e `--ignore-schedule`:** a chamada em `gui.py:949` não passa `sheet_write` nem `ignore_schedule`.
3. **O `--scan` sempre cria o writer em dry run.** `args.dryrun` é `None` ou `True`, então `main.py:450` sempre dá `True`. Já o scanner recebe `False` como padrão (451). Os padrões são opostos e confusos.
4. A flag `--dryrun` não faz nada no modo `--cli`. `--live` sem `--cli` é ignorado em silêncio e abre a GUI.
5. Status com capitalização inconsistente: `"erro"` (288) contra `"Erro"` (319, 333, 344).
6. A linha da planilha é `df_idx + 2`, assumindo cabeçalho na linha 1 e índice 0..n do DataFrame. As colunas são posicionais (`columns[0]`, `columns[1]`).
7. Se `get_status_of_row` retorna `None` por erro, o item é processado mesmo assim.
8. Itens pulados por mudança manual de status não entram em nenhum contador do resumo.
9. Não há parada ou cancelamento. `sleep(300)` e `monitor_job` bloqueiam, e a GUI depende da thread daemon.
10. `run_backup_flow` não tem `except`, então qualquer exceção derruba o CLI. A GUI captura de forma genérica.
11. `is_within_schedule` libera a execução em caso de erro (horário inválido faz gravar a qualquer hora). Início igual ao fim vira "sempre ativo".
12. Importar `config` tem efeitos colaterais: reescreve o config.ini, criando-o se não existe, e cria `output/`. `int(ssh_port)` inválido quebra o import.
13. Gravar o INI destrói comentários e capitalização. Não é atômico nem tem lock.
14. Achatar as seções causa colisão silenciosa de chaves (`name`, `user`, `password` se novas seções aparecerem).
15. O padrão de `ssh_use_awsock` difere entre o código (`true`) e o example (`false`).
16. Há um ID de planilha real fixo no código como padrão (`config.py:118`), além de `volume` e `page` específicos de cliente.
17. `get_local_folder_info` escreve em `sys.stdout` mesmo no modo GUI. Chamar `time.time()` por arquivo pesa em pastas enormes. `exists()` é chamado antes de `is_symlink()` sem necessidade.
18. O `cli_callback` mostra a janela padrão fixa (`'21:00'`/`'06:00'`) como fallback.
19. O `--scan` não verifica se `df_sheet` é `None` e descarta `succ`/`added`.
20. `plan_id="10002"` e `client_name="localhost"` estão fixos no código e deveriam ir para a configuração.
21. Reader e writer são recriados a cada ciclo: nova autenticação Google e nova conexão SSH a cada 5 minutos.
22. Não há validação de que `SCHEDULER_START`/`END` estão no formato HH:MM ao salvar.

### Código morto
- `config.py`: `set_debug`, `LTO_DRIVE_PATH`, `SPREADSHEET_PATH`, `OUTPUT_DIR` (só serve para criar a pasta), `P5_NAME`.
- `logger.py`: `get_logger`.
- `main.py`: import de `LTOJobState`.
- `src/python`: arquivo vazio.
- `src/__init__.py`: sem efeito.
- Chaves do INI `email` e `ingest_json`, nunca lidas.
- `openpyxl` em `requirements.txt`, provavelmente.

### Duplicações
- Dict `p5_config`: `main.py:163-178` e `434-449`.
- Payload de `WAITING_SCHEDULE`: 6 cópias (128, 188, 211, 244, 377, 388).
- Bloco "erro no item" (atualiza status, `error_count++`, `ITEM_COMPLETE`, `continue`): 4 cópias (286-291, 317-322, 331-336, 342-347).
- Lista `target_statuses`: 228-230 e 297-299.
- Ramos "agendador ativo → espera 300 s / senão FINISHED": 4 cópias (186-200, 209-223, 242-256, 386-403).
- Construção do `SpreadsheetReader`: 139 e 427.
- Ler-modificar-gravar do INI: 4 cópias em `config.py` (55-63, 77-85, 130-138, 163-173).
- Cálculo de `BASE_DIR`: `config.py` e `logger.py`.
- Parse de bool (`.lower() in ("true","1","yes")`): várias vezes, e o agendador ainda aceita `"on"`.

### Funções grandes que deveriam ser separadas
`run_backup_flow` tem cerca de 300 linhas. Sugestão de divisão:
- `wait_for_schedule_window()`
- `build_p5_config()`, compartilhada com o `--scan`
- `create_reader()` e `create_writer()`
- `ensure_p5_connection()`
- `load_pending_items()`: filtro e lista de status
- `handle_retry_or_finish(reason)`: unifica os 4 ramos
- `process_item(item)`: chama `validate_path`, `check_live_status`, `scan_local`, `check_space`, `submit`, `monitor` e `finalize`
- `mark_item_error()`
- `emit_waiting(flag)`
- `summarize_cycle()`
- e mais: um objeto `SheetUpdater`, que substitui os closures `update_sheet_status`/`update_sheet_job_id` com o dry run embutido, e um `StopToken` para cancelar.

`main()` deveria ser dividida em:
- `build_arg_parser()`
- `resolve_cli_mode(args)`
- `run_scan_mode(args)`, com `print_scan_table` separado
- `run_cli_mode(args)`
- `run_gui_mode()`
- `cli_callback`, como classe ou módulo de apresentação próprio

`config.py` deveria virar:
- um dataclass tipado por seção (P5, SSH, Sheets, Scheduler, General);
- `load()`, sem efeitos colaterais no import;
- `save_section(section, values)`, com gravação atômica e lock;
- `parse_bool()`;
- `resolve_paths()`, separando recursos de dados graváveis.

---

# Revisão de completude (omissões e erros do relatório acima)

## 1. OMISSÕES

**main.py**

- **Import circular `main` ↔ `gui`:** `main.py:523` importa `gui`, e `gui.py:17` faz `from main import run_backup_flow`. Quando o app roda como `python src/main.py`, o arquivo vira `__main__` e é importado de novo como módulo `main`. Ficam duas cópias do módulo, e os efeitos de módulo (linhas 10-17) rodam duas vezes. Na migração, `run_backup_flow` precisa ir para um módulo próprio.
- **`gui` também importa `scanner` no topo (`gui.py:18`).** O PyInstaller detecta imports feitos dentro de função, então o `hiddenimports=['scanner']` do `.spec` é redundante. Isso também vale para `gui`.
- **Loop infinito de reprocessamento.** Acontece com agendador ativo e `dry_run and not sheet_write`, que é o dry run padrão da GUI (`gui.py:949`). Nesse modo a planilha nunca é alterada e o status continua "Processar". Depois de `cycle_complete` e `sleep(300)` (`main.py:395-396`), os mesmos itens são "processados" de novo, sem fim. O mesmo acontece em produção se `update_status` falhar (só gera warning, `main.py:150-151`). Itens que ficaram "Erro" não são tentados de novo, porque não estão na lista de status-alvo.
- **O writer fica aberto durante as esperas de 300 s.** Os `continue` (196, 219, 252, 396) estão dentro do `try`, e o `sleep(300)` roda antes do `finally`. Por isso o `writer.close()` só acontece depois da espera, e a conexão SSH fica aberta 5 minutos sem uso.
- **Reader e writer são criados fora do `try`** (139-143 e 180). Uma exceção no construtor de `SpreadsheetReader` (autenticação Google) ou de `LTOWriter` sobe sem passar pelo `finally`.
- **A janela é checada só entre itens** (268-273). Um `monitor_job` em andamento não é interrompido quando a janela fecha: o job atravessa o horário-limite.
- **Desligar o agendador durante a espera** (laço `while config.SCHEDULER_ENABLED`, 119) sai do laço sem registrar nenhum log de "retomando".
- **`WAITING_SCHEDULE` repetido:** dentro da espera o evento é emitido a cada 5 s, com `now` atualizado. O log "fora do horário" sai só uma vez por espera (`waiting_logged`).
- **A segunda string que `is_within_schedule` retorna** ("Horário atual (...) - Janela configurada: ...", `main.py:97`) só é usada como texto DEV dos logs (123, 126, 271).
- **Fronteiras da janela:** a comparação usa `now` com segundos e é inclusiva nas duas pontas (`<=`). Com fim às "06:00", o horário 06:00:30 já fica fora da janela.
- **Revalidação ao vivo** (302): se `get_status_of_row` retornar string vazia `""`, o item também segue para o processamento, não só quando retorna `None`. A releitura acontece **depois** de `START_ITEM` e do log "Processando item", e antes de gravar "Processando".
- **O contador `total` de `START`/`START_ITEM` inclui itens que podem ser pulados.** No fim, sucesso + erro pode dar menos que `total_items`.
- **Senhas vazam para a tela, não só para o arquivo.**
  - No CLI, o logger não tem callback e faz `print` da linha completa, com o `[DEV: p5_config={...}]` (`logger.py:78`), o que expõe as senhas no terminal.
  - Na GUI, `gui_callback` recebe a linha completa com DEV, e o evento `LOG` carrega `complex` com o `p5_config`.
- **Lacunas do `cli_callback` (491-518):**
  - não trata `JOB_SUBMITTED`;
  - não diferencia as flags de `WAITING_SCHEDULE` (`connection_error`, `sheet_error`, `idle_waiting`, `cycle_complete` e `paused_in_loop` mostram todas "Fora da janela operacional", o que é enganoso);
  - não mostra o `status` de `FINISHED`: um `critical_error` aparece como "Sucessos: 0 | Erros: 0".
- **O processo sempre termina com código 0.** Vale para `critical_error` e para o `--scan`, porque não há `sys.exit` com código ≠ 0. Também não há tratamento de `KeyboardInterrupt`: Ctrl+C durante um `sleep` gera traceback, e só o `finally` fecha o writer.
- **Flags ignoradas sem aviso fora do modo delas:**
  - `--ignore-schedule`, `--dryrun-sheet` e `--dryrun` sem `--cli` (e sem `--scan`) abrem a GUI e são ignoradas;
  - `--auto-add` sem `--scan` é ignorada;
  - `--cli` junto com `--scan` executa só o scan;
  - `--dryrun-sheet` tem precedência sobre `--live` (478-483).
- **Detalhes do modo `--scan`:**
  - não chama `check_connection`, não respeita o agendador e não grava cabeçalho no logger;
  - o `LTOWriter` é criado sem `log_fn`;
  - exceções de `scan_and_compare` propagam, e o `finally` só fecha o writer;
  - a coluna "Pasta" é truncada em 45 caracteres, como `'...' + últimos 42` (463);
  - sem `--auto-add`, os itens `selected` são calculados e nada é feito, sem nenhuma mensagem.
- **O modo GUI só captura `ImportError`** (525). Outras exceções de `gui.run_gui()` sobem sem tratamento e sem log. Um `ImportError` lançado de dentro de `gui` por qualquer dependência (ex.: tkinter ausente) também cai nessa mensagem genérica.
- **`sys.path.append`** (10) coloca `src/` no **fim** do path. Um pacote instalado chamado `config` ou `logger` sombrearia os módulos do projeto.
- **`get_local_folder_info`:** como `last_update=0`, o primeiro arquivo já dispara a atualização de progresso. No mock de dry run, a mensagem mostra GB calculado com 1024³.

**config.py**

- **Interpolação do `ConfigParser`.** É usada a interpolação padrão `BasicInterpolation`. Uma senha com `%` faz `parser.items(section)` lançar uma exceção (`config.py:33`), que é capturada em `config.py:43-44`. Resultado: o `APP_CONFIG` fica parcial, valem os padrões fixos no código (IP, ID de planilha), e o bootstrap do `debug` pode reescrever o arquivo.
- **`strict=True` (padrão):** uma chave ou seção duplicada no INI derruba a leitura inteira, caindo no mesmo `except`.
- **Seção `[DEFAULT]`:** suas chaves entram em todas as seções via `items()`.
- **`float()` sem proteção em `LTO_WRITE_SPEED_MB`/`LTO_FILE_OVERHEAD`** (193-194). Assim como `int(ssh_port)`, um valor inválido quebra o import.
- **O caminho de `GOOGLE_CREDS_PATH` não é verificado.** A conversão de relativo para absoluto também vale para o valor vindo de `GOOGLE_APPLICATION_CREDENTIALS`.
- **`load_dotenv()` (6) depende do modo de execução:**
  - no executável congelado (`sys.frozen`), procura o `.env` no **diretório de trabalho atual (CWD)**, não em `BASE_DIR`;
  - como script, sobe a partir da pasta do arquivo que chamou (`src/`) até achar um `.env`;
  - não sobrescreve variáveis que já existem no ambiente.
- **Ordem de import:** `config.py:9` importa `logger` antes de existir callback. Os logs gerados no import (lido com sucesso, warning de arquivo ausente, criação do `debug`) **vão só para stdout e para o arquivo, nunca para a GUI**.
- **Valores do `config.ini.example` que divergem do padrão do código e não foram citados:**
  - `use_ssh = true` no example, contra `false` no código;
  - `nsdchat_path` no example é um caminho Windows de `.exe`, contra `""` no código;
  - o example usa `json = credenciais-google.json`, e o `ingest_json` aponta para o mesmo arquivo.

**logger.py**

- **`print(log_line)` (`logger.py:78`) não está protegido por try.** Num console sem UTF-8, onde o `reconfigure` só roda no Windows, um `UnicodeEncodeError` sobe até quem chamou e derruba o fluxo.
- **`log()` retorna a linha formatada** (`-> str`), e os atalhos repassam esse retorno.
- **O singleton permite passar `gui_callback` no construtor** (`IngestLogger(cb)`), além de `set_gui_callback`.
- **`dist/ingest.log` tem cerca de 3,7 MB**, o que evidencia o crescimento sem rotação (o da raiz tem cerca de 217 KB).

**Empacotamento e arquivos**

- **`.gitignore`:**
  - ignora `*.spec` (linha 31), então o próprio `BufalosArchiver.spec` estaria fora do git do projeto original;
  - ignora `dist/` (13), `build/` (11) e `*.log` (57).
  - No repositório storio-archiver, porém, `config.ini`, o JSON de credenciais Google e o `.spec` **estão versionados** (`git ls-files`). Ou seja, os segredos estão commitados, não só sem regra no `.gitignore`.
- **`requirements.txt`:** `openpyxl` e `google-auth-oauthlib` não são usados em nenhum lugar de `src/` nem do teste (grep sem ocorrência). O `python-dotenv` só é usado em `config.py`.
- **Arquivos não citados:** `src/test_ssh.py` (importa `config` e `paramiko`) e `src/__pycache__/`. O `test_v2_features.py` citado no pyright existe, na raiz.

## 2. ERROS

- **"Os imports do projeto não tratam `src` como pacote"** (sobre `src/__init__.py`): está errado. `test_v2_features.py:6-11` põe `src/` no path **e** importa `from src import config`, `from src.scanner ...`, `from src.lto_writer ...` e `from src import main` (linha 119). O `__init__.py` é necessário para esse teste. Como resultado, há dupla importação: `src.config` e `config` (este vindo dos imports internos) viram módulos distintos, com globais `SCHEDULER_*` e `PROCESSAR_LOGADO` separadas.
- **"O `gui` é importado de forma tardia dentro de `main()`"**, citado no `.spec` como justificativa implícita para `hiddenimports`: a afirmação é imprecisa. O PyInstaller detecta imports dentro de funções, e `scanner` já é importado no topo de `gui.py:18`. O `hiddenimports=['scanner']` é redundante, não necessário.
- **§3 "Gravação" e §6 n.º 12, sobre `config.ini` inexistente:** a afirmação de que o bootstrap "cria um config.ini só com `[General]`" está correta. Falta dizer que todas as demais chaves passam a usar os **padrões fixos no código**, incluindo o ID de planilha e o IP reais. Sem aviso além de um warning, o app passa a operar contra a planilha e o servidor padrão do cliente.
- **§6 n.º 7 (`get_status_of_row` → `None`):** a afirmação está incompleta, não errada. A condição é `live_status is not None and live_status != ""`, então a string vazia também faz o item seguir.
