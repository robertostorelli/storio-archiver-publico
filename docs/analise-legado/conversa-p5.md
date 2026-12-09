# Análise do legado: conversa-p5

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

# Relatório: `lto_writer.py` (780 linhas) e `test_ssh.py` (91 linhas)

Arquivos lidos por inteiro:
- `/home/user/storio-archiver/legado/Bufalos/src/lto_writer.py`
- `/home/user/storio-archiver/legado/Bufalos/src/test_ssh.py`

Para os callers, li trechos de `main.py:160-460` e `gui.py:705-741` e fiz grep em `scanner.py`.

---

## 1. Índice

### `lto_writer.py`
| Linha | Símbolo | Assinatura | Resumo |
|---|---|---|---|
| 13 | `class SSHState(Enum)` | — | Estado da conexão SSH (4 valores, rótulos em PT-BR). |
| 19 | `class LTOJobState(Enum)` | — | Etapa do pipeline de gravação (7 valores). |
| 28 | `class P5Tracker` | só classmethods, estado em atributos de classe | Monitor em memória dos comandos enviados ao P5 e do job ativo. |
| 44 | `P5Tracker.set_action` | `(cls, action: str)` | Define `current_action`. |
| 48 | `P5Tracker.record_execution` | `(cls, commands: List[str], success: bool, output: str, action: Optional[str]=None)` | Guarda o último comando e a saída, e insere no topo do `history` (máx. 30). |
| 68 | `P5Tracker.update_job` | `(cls, job_id, status, pct: float, throughput_mb=0.0, volume="")` | Atualiza `active_job_info` e `current_action`. |
| 81 | `P5Tracker.clear_job` | `(cls)` | Zera o job ativo e volta a ação para "Ocioso". |
| 87 | `P5Tracker.get_snapshot` | `(cls) -> Dict` | Cópia do estado para a GUI. |
| 100 | `class LTOWriter` | — | Fachada de comunicação com o P5 via nsdchat, local ou SSH. |
| 107 | `__init__` | `(self, p5_config: dict, dry_run=False, log_fn: Optional[Callable[[str,str],None]]=None)` | Guarda a config, detecta o nsdchat local e inicia os estados (DISCONNECTED/IDLE). |
| 116 | `_log` | `(self, simple_msg, complex_msg="", level="info")` | Chama `logger.log` e o callback `log_fn(msg, level)`. |
| 128 | `_detect_nsdchat` | `(self) -> str` | Resolve o binário nsdchat local: config, depois env `NSDCHAT_PATH`, depois caminhos padrão, por fim `"nsdchat"`. |
| 165 | `run_commands` | `(self, commands: List[str]) -> Tuple[bool,str]` | Ponto único de envio: trata dry-run, despacha para SSH ou local, limpa a saída e registra no Tracker. |
| 186 | `_clean_tcl_output` | `(self, stdout) -> str` | Remove prompts `%` da saída do REPL. |
| 197 | `_run_commands_local` | `(self, commands) -> Tuple[bool,str]` | Executa o nsdchat local com `subprocess.run`, enviando os comandos por stdin. |
| 225 | `_get_ssh_client` | `(self)` | Reusa ou abre o `paramiko.SSHClient`, detecta root (`id -u`) e atualiza `ssh_state`. |
| 309 | `_run_commands_ssh` | `(self, commands) -> Tuple[bool,str]` | `exec_command(nsdchat ...)` com comandos via stdin e timeout de 30s. |
| 359 | `close` | `(self)` | Fecha o SSH e põe o estado em DISCONNECTED. |
| 372 | `convert_path` | `(self, local_path: str) -> str` | Converte caminho Windows `X:\...` para `<volume>/...`. |
| 387 | `check_connection` | `(self) -> bool` | `srvinfo address`: True se houver resposta não vazia. |
| 418 | `check_tape_space` | `(self, plan_id: str, required_bytes: int) -> Tuple[bool,str]` | Consulta pool, habilitação e tamanhos do plano e valida o espaço livre. |
| 503 | `archive_folder` | `(self, plan_id, client_name, p5_path) -> Tuple[bool,str]` | Cria a ArchiveSelection, adiciona a pasta, faz submit e devolve o Job ID. |
| 554 | `monitor_job` | `(self, job_id, total_bytes: int, file_count: int, write_speed_mb: float, overhead_per_file: float, progress_callback: Optional[Callable[[dict],None]]=None) -> Tuple[bool,str]` | Polling a cada 5s até o estado terminal, depois `completion` e o status final. |

### `test_ssh.py`
| Linha | Símbolo | Resumo |
|---|---|---|
| 6 | `sys.path.append(...)` | Coloca `src/` no path. |
| 8-13 | imports `config`, `paramiko` | `sys.exit(1)` se faltar algum. |
| 15 | `main()` | Diagnóstico isolado: conecta por SSH igual ao `lto_writer`, envia `puts [srvinfo address]\nexit\n` e imprime exit status, stdout e stderr. |
| 90 | `if __name__ == "__main__"` | Executa `main()`. |

---

## 2. Máquinas de estado

### `SSHState` (13-17)
| Valor | Texto | Significado |
|---|---|---|
| `DISCONNECTED` | "Desconectado" | Sem cliente SSH. |
| `CONNECTING` | "Conectando" | Abrindo conexão. |
| `CONNECTED_USER` | "Conectado (Usuário Comum)" | Conectado com UID ≠ 0. |
| `CONNECTED_ROOT` | "Conectado (ROOT)" | Usuário `root` ou `id -u` igual a `0`. |

Transições:
- init → `DISCONNECTED` (113).
- `CONNECTED_*` → `DISCONNECTED`, quando o cliente cacheado tem o transport inativo ou lança exceção (230-243).
- `DISCONNECTED` → `CONNECTING`, antes de conectar (252).
- `CONNECTING` → `DISCONNECTED`, se nenhuma classe de chave carrega o arquivo (265-267). Nesse caso lança exceção.
- `CONNECTING` → `CONNECTED_ROOT`, se `username.lower()=="root"` ou `id -u` == "0" (281-289, 295-296).
- `CONNECTING` → `CONNECTED_USER`, nos demais casos (300).
- Exceção dentro de `_run_commands_ssh` → `DISCONNECTED` (356). Vale também se `client.connect` falhar, porque a exceção sobe até o `except` da linha 348. Nesse caminho o estado fica `CONNECTING` até a linha 356.
- `close()` → `DISCONNECTED` (370).

O estado é só informativo: nenhum caminho de código muda de comportamento por causa dele. `main.py:204` apenas registra o valor no log. Sudo nunca é usado (ver seção 4).

### `LTOJobState` (19-26)
| Valor | Texto | Quando é atribuído |
|---|---|---|
| `IDLE` | "Ocioso" | Só no `__init__` (114). Nunca volta para IDLE. |
| `CHECKING_CONNECTION` | "Verificando Conexão P5" | Início de `check_connection` (392). |
| `CHECKING_SPACE` | "Verificando Espaço em Fita" | Início de `check_tape_space` (425). |
| `SUBMITTING` | "Submetendo Gravação" | Início de `archive_folder` (507). |
| `MONITORING` | "Monitorando Gravação" | Início de `monitor_job` (558). |
| `COMPLETED` | "Concluído" | Dry-run concluído (580); completion `success` (766) ou `warning` (770). |
| `ERROR` | "Erro" | UNKNOWN acima do limite (749); falha ao ler completion (758); `exception`/`failure` (774); código não reconhecido (778). |

Não há transição condicional entre etapas: cada método sobrescreve o estado ao começar. Falha em `check_connection`, `check_tape_space` ou `archive_folder` **não** muda o estado para ERROR. `job_state` não é lido por ninguém: `main.py` importa `LTOJobState` (linha 22), mas não usa.

### Estados do job P5 dentro de `monitor_job` (strings)
- Valor inicial do Tcl: `"waiting"` (595). Fallback por linha solta (638): `running, completed, finished, started, stopped, canceled, terminated, waiting, scheduled, pending`.
- Decisões:
  - `completed`/`finished`: pct=100, sai do loop (706, 730).
  - `canceled`/`terminated`/`stopped`: sai do loop com warning (733).
  - `running`/`started`: zera `unknown_retries` e loga se `int(elapsed)%15<5` (736-739).
  - `waiting`/`pending`/`scheduled`/`queued`/`hold`, ou `"stream"` no report: zera `unknown_retries` e loga "na fila" (740-742).
  - `unknown`: `unknown_retries += 1`. Acima de 36 (cerca de 180s): estado ERROR e retorna `(False,"Estado não identificado")` (743-750).
  - Qualquer outro valor: nada acontece e o loop continua para sempre (ver seção 9).

---

## 3. Protocolo P5 (literal)

### Transporte (comum a todos os comandos)
- `run_commands` (165) envia **uma lista de linhas Tcl** como **stdin** de **um processo nsdchat novo por chamada**. O texto é `"\n".join(commands) + "\nexit\n"` (207 local, 321 SSH). Não usa `-c`. Variáveis Tcl **não persistem** entre chamadas de `run_commands`.
- **Local** (197-223): `subprocess.run([nsdchat] (+ ["-s", f"awsock://{user}:{password}@{ip}"]), input=..., capture_output=True, text=True, check=True)`.
  - `-s awsock` só é usado se `ip`, `user` e `password` existirem e `ip` não for `localhost`/`127.0.0.1` (203-204).
  - Não há timeout.
  - `CalledProcessError` retorna `(False, stderr or stdout)`. Outra exceção retorna `(False, str(e))`.
- **SSH** (309-357): `client.exec_command(nsdchat_cmd, timeout=30)`, seguido de `stdin.write(...)`, `flush()`, `settimeout(30)` em stdout e stderr, `read()` e `recv_exit_status()`.
  - `exit_status != 0` retorna `(False, stderr.strip() or stdout.strip())`.
  - Exceção: fecha o cliente, estado `DISCONNECTED` e retorna `(False, "Erro SSH: ...")`.
  - Decodifica com `utf-8, errors='replace'`.
- **Pós-processamento** (180-184): só em caso de sucesso aplica `_clean_tcl_output` (descarta linhas iguais a `%` e remove o `%` inicial das demais). Depois chama `P5Tracker.record_execution(commands, success, stdout)`, também em caso de falha.
- **Dry-run** (169-173): não executa nada e retorna `(True, "Mock output for dry run")`.
- **Padrão "duplo" de saída:** cada bloco termina com `catch {puts X}` **e** com a expressão nua `X`. O valor sai pelo puts ou pelo eco do REPL, o que for possível no canal. O comentário em 592-593 menciona o erro `can not find channel named "stdout"` em SSH não interativo. O parse sempre usa a **última linha não vazia**.
- Não há retentativas genéricas. Só `monitor_job` tenta de novo.

### Ordem do fluxo e comandos literais

**A. `check_connection` (397-401)**
```
set addr ""; catch {set addr [srvinfo address]}
catch {puts $addr}
set addr
```
- Parse (403-411): percorre as linhas de trás para frente e pega a primeira que não começa com `set `, `catch `, `if `, que não é `exit` e que não contém `can not find channel`. Se nenhuma servir, usa a última linha.
- Decisão: `success and stdout.strip()` não vazio dá True. Qualquer endereço serve, inclusive uma mensagem de erro, porque não há validação do conteúdo.
- Falha: log de erro e False. No `main.py:184-200`, com agendador ligado, espera 300s e tenta de novo; sem agendador, encerra (`FINISHED critical_error`).

**B. `check_tape_space(plan_id, required_bytes)` (431-443)**
```
set plan {plan_id}
set pool ""; catch {set pool [ArchivePlan $plan pool]}
if {$pool eq "" || $pool eq "<empty>"} { catch {set pnames [Pool names]; set pool [lindex $pnames 0]} }
set en "1"; catch {set en [Pool $pool enabled]}
set mt ""; catch {set mt [Pool $pool mediatype]}
set us ""; catch {set us [Pool $pool usage]}
set vols ""; catch {set vols [Pool $pool volumes]}
set tsz "0"; catch {set tsz [Pool $pool totalsize]}
set usz "0"; catch {set usz [Pool $pool usedsize]}
catch {puts [list $pool $en $mt $us $vols $tsz $usz]}
list $pool $en $mt $us $vols $tsz $usz
```
- `plan_id` é interpolado **sem quoting**. Em `main.py:260` vale `"10002"`, fixo no código.
- Falha de execução: retorna **True** ("Pool delegado ao gerenciador do P5 ..."), um fail-open (446-448).
- Parse (459-478): pega a última linha sem `%` e faz `split()` por espaço.
  - `parts[0]` é o pool, se não for `<empty>` nem `""`. `parts[1]` é `enabled`, `[2]` é `mediatype`, `[3]` é `usage`.
  - Se houver 6 ou mais partes: `totalsize=int(parts[-2])` e `usedsize=int(parts[-1])`.
- Decisões:
  - Sem pool: True, alocação dinâmica (481-483).
  - `enabled=="0"`: False (485-487).
  - Livre = `(tsz-usz)*1024` bytes (tamanhos tratados como KB). Se `totalsize>0` e livre < requerido: False (494-497).
  - Senão: True. Com `totalsize==0` a mensagem é "Mídia LTO sob demanda" (499-501).

**C. `archive_folder(plan_id, client_name, p5_path)` (515-527)**
```
set client {client_name}
set plan {plan_id}
set src {<p5_path>}
set sel [ArchiveSelection create $client $plan]
catch {ArchiveSelection $sel level full}
ArchiveSelection $sel addentry $src
catch {ArchiveSelection $sel entries}
catch {ArchiveSelection $sel describe {CLI - <folder_name>}}
set job [ArchiveSelection $sel submit 1]
catch {puts $job}
set job
```
- `client_name` é `"localhost"` fixo (`main.py:261`) e vai sem quoting.
- `p5_path` vai entre chaves Tcl `{...}`: espaços, `$` e `[]` ficam literais.
- `folder_name = os.path.basename(p5_path.rstrip("/"))` (513).
- Só uma pasta por seleção: um único `addentry`. `submit 1` envia o job imediatamente.
- Parse (535-549): última linha sem `%`. Se for só dígitos, é o job ID. Senão procura `\b(\d{4,8})\b` em todas as linhas, de trás para frente. Se não achar, retorna `(False, "O Job não pôde ser iniciado. Detalhes: ...")`.
- Falha de transporte: `(False, "Falha na comunicação com o nsdchat: ...")`.

**D. `monitor_job` – polling (594-600, a cada 5s)**
```
set st "waiting"; catch {set st [Job <id> status]}
set kb 0; catch {set kb [Job <id> totalkbytes]}
set fl 0; catch {set fl [Job <id> totalfiles]}
set rep ""; catch {set rep [Job <id> report]}
format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\n" " "} $rep]
```
- No Python a última linha é `[string map {{"\\n" " "}} $rep]`, que o f-string transforma no texto Tcl acima. Não usa puts: depende só do eco do REPL.
- Falha de transporte: warning, `sleep(5)` e `continue`. **Sem limite de tentativas** (602-605).
- Parse (612-632): procura a linha que começa com `P5_MON|` (removendo `%` antes) e faz `split("|",4)`. Daí saem status (lower), kb (int), files (int; lido mas não usado) e report.
- Fallback (635-641): se o status for `unknown`, `waiting` ou vazio, procura uma linha inteira igual a uma palavra de status e **substitui `report_text` pela saída inteira**.
- Velocidade (649-672):
  1. Regex `([\d.,]+)\s*([KMG]B/(?:s|sec))` na saída inteira, convertida para MB/s.
  2. Delta de KB entre ciclos.
  3. `kb/elapsed`.
- Bytes (679-694): `kb*1024`. Se for 0, regex `([\d.,]+)\s*(TB|GB|MB)(?!\s*/(?:s|sec))` no report.
- Pct (696-707): `bytes/total`, limitado a 0..99. Depois `max` com `(\d+)%` ou `percent\s+done:\s*(\d+)` do report. Status completed/finished força 100.
- ETA (710-716): `rem/speed`, ou proporcional ao pct, ou `base_duration-elapsed`, onde `base_duration = total/(write_speed_mb MB) + file_count*overhead`.
- A cada ciclo: `progress_callback(...)` e `P5Tracker.update_job(job_id,status,pct,speed)`, depois `sleep(5)`.

**E. `monitor_job` – conclusão (755)**
```
Job <id> completion
```
- Última linha sem `%`, em minúsculas:
  - `success`: `(True,"Concluido")`.
  - `warning`: `(True,"Concluido com Alerta")`.
  - `exception`/`failure`: `(False,"Erro")`.
  - Outro valor: `(False,"Estado não identificado")`.
  - Falha de transporte: `(False,"Estado não identificado")`.
- Essas strings vão **literalmente para a planilha** (`main.py:368`).

**F. `test_ssh.py`**: envia `puts [srvinfo address]\nexit\n` (69), sem catch e sem timeout no `exec_command` (67).

**Comandos que NÃO existem neste arquivo:** cancelar ou parar job, `Volume ...`, rótulo de fita, verificação, consulta de índice. O `scanner.py:319` usa `writer.run_commands(tcl_commands)` com comandos próprios de catálogo, que ficam fora desta área.

---

## 4. SSH

- **Destino** (246-250):
  - host: `ssh_host`, senão `ip`, senão `"192.168.1.11"`.
  - porta: `ssh_port`, senão 22.
  - usuário: `ssh_user`, senão `user`, senão `"administrador"`.
  - senha: `ssh_password`, senão `password`, senão `""`.
  - `config.py:108-115` aplica os mesmos fallbacks.
- **Chave** (257-267): se `ssh_key_path` existir, tenta `RSAKey`, `Ed25519Key`, `ECDSAKey` e `DSSKey`, nessa ordem, com `password=` igual à senha SSH (a senha também serve de passphrase). Se nenhuma carregar, lança exceção. `connect(..., password, pkey, timeout=15)` envia senha e chave juntas.
- **Política de host key:** `AutoAddPolicy` (255), sem verificação de host key.
- **Detecção de root:** `exec_command("id -u")`. Se falhar, o erro é só registrado em debug.
- **Sudo:** `ssh_use_sudo=True` **só gera um log** dizendo que o sudo foi desativado "para garantir integridade do canal stdin" (301-303). O nsdchat sempre roda sem sudo, provavelmente por causa de prompt de senha e PAM consumindo o stdin. `test_ssh.py:65` diz o mesmo.
- **nsdchat remoto:** `ssh_nsdchat_path`, padrão `/usr/local/aw/bin/nsdchat` (293, 313). Se `ssh_use_awsock` (padrão True) estiver ligado e houver usuário e senha do P5, acrescenta ` -s awsock://{user}:{password}@127.0.0.1` (317-319). A linha de comando é montada por concatenação de string, sem `shlex.quote`.
- **Sessão:** o `SSHClient` é cacheado em `self._ssh_client` e reusado enquanto `transport.is_active()` (230-234). Cada `run_commands` abre um canal exec novo, ou seja, um processo nsdchat novo. A sessão é fechada em `close()` (chamado no `finally` de `main.py:406`, `main.py:456` e `gui.py:733`) ou após qualquer exceção.
- **Quirks:**
  - O stdin não é fechado depois do write. O processo termina por causa do `exit`.
  - stdout é lido por inteiro antes de stderr, o que pode travar se stderr encher.
  - O timeout de 30s é por leitura.

---

## 5. Fluxo de um job (ordem real em `main.py:183-373`)

1. `check_connection()`, uma vez por ciclo, antes de ler a planilha.
2. Para cada linha com status Processar, AutoLogagem ou (opcional) Logado:
   - escaneamento local (fora deste arquivo);
   - `convert_path(local_path)`;
   - `check_tape_space("10002", size_bytes)`;
   - `archive_folder("10002", "localhost", p5_path)`, que gera o evento `JOB_SUBMITTED` e grava o Job ID na planilha;
   - `monitor_job(job_id, size_bytes, file_count, config.LTO_WRITE_SPEED_MB, config.LTO_FILE_OVERHEAD, prog_cb)`, que gera eventos `JOB_PROGRESS`;
   - `final_status` é gravado na planilha.
3. **Seleção e adição:** uma pasta por job, com `level full` e descrição `CLI - <pasta>`.
4. **Cancelamento:** detectado só se o P5 informar `canceled`/`terminated`/`stopped`. Depois disso o `completion` decide o resultado. O app não tem como cancelar um job.
5. **Verificação, rótulo, volume, índice:** inexistentes. O único "volume" é o prefixo de caminho em `convert_path`. O parâmetro `volume` de `P5Tracker.update_job` nunca é passado.
6. **Falha:** cada etapa retorna `(False, msg)`. O `main.py` marca "Erro" na planilha e passa ao próximo item.

---

## 6. P5Tracker

- Estado **estático em atributos de classe**, só em memória, **sem persistência**, sem lock (não é thread-safe; é escrito pela thread worker e lido pela GUI).
- Campos rastreados:
  - `current_action`
  - `active_job_id`
  - `active_job_info`, um dict com `job_id`, `status`, `progress_pct`, `throughput_mb`, `volume` e `updated_at` no formato `%H:%M:%S`
  - `last_commands`
  - `last_command_time` no formato `%d-%m-%Y %H:%M:%S`
  - `last_output`
  - `last_status`, que vale "Sucesso" ou "Erro"
  - `history`, uma lista (mais recente primeiro, máx. 30) de dicts `{time, action, commands, success, output}`
- `get_snapshot()` devolve cópias rasas e `history_count`. É consumido em `gui.py:1252`.
- `set_action` é chamado aqui (391, 424, 514) e em `scanner.py:233/308`.

---

## 7. Callbacks e dados devolvidos

- `log_fn(msg, level)`: recebe `"simple (complex)"` ou `simple`. Níveis usados: info, success, warning, error. O `main.py:180` passa `None`, então todo o log vai para o `logger` central (`logger.log`, `.info`, `.debug`, `.warning`, `.error`, `.success`).
- `progress_callback(dict)`:
  - formato: `{"job_id", "status", "pct": int, "elapsed": int s, "eta": int s, "speed": float MB/s}`;
  - no dry-run o status é sempre `"running"`, pct vai de 0 a 100 de 10 em 10, um passo a cada 0,5s, e speed vale 0 em 0% e 100%;
  - `main.py:356` repassa o dict como evento `JOB_PROGRESS`.
- Retornos:

| Método | Retorno |
|---|---|
| `check_connection` | `bool` |
| `check_tape_space` | `(bool, msg)` |
| `archive_folder` | `(bool, job_id ou erro)`; no dry-run o ID é `"99999"` |
| `monitor_job` | `(bool, "Concluido" / "Concluido com Alerta" / "Erro" / "Estado não identificado")` |
| `convert_path` | `str` |
| `run_commands` | `(bool, stdout limpo)` |

- Atributos lidos de fora: `writer.ssh_state` (`main.py:204`). O `scanner.py` usa `convert_path` e `run_commands`.

---

## 8. Riscos de regressão (não mudar)

1. **Um processo nsdchat por lote**, com os comandos via stdin e terminados em `"\nexit\n"`. Variáveis Tcl dependem de estar no mesmo lote: `$sel`, `$job`, `$pool`.
2. **Padrão `catch {puts X}` + `X` nu** e o parse pela **última linha não vazia**. A linha `format "P5_MON|..."` sem puts deve ser preservada, por causa do erro "can not find channel named stdout" via SSH.
3. **Remoção dos prompts `%`** (`_clean_tcl_output` e os filtros `startswith("%")`).
4. **Quoting:** `set src {<path>}` e `describe {CLI - <pasta>}` usam chaves. `plan`, `client` e `job_id` vão sem quoting. A descrição do job tem de continuar exatamente `CLI - <basename>`.
5. **`submit 1`**, **`level full`** e a ordem `create → level → addentry → entries → describe → submit`.
6. **`convert_path`:**
   - troca `\` por `/`;
   - remove `^[A-Za-z]:` e põe no lugar `config["volume"].rstrip("/")` (padrão `/Volumes/volume_ocf`);
   - qualquer outra entrada só tem as barras trocadas;
   - não altera maiúsculas/minúsculas, não trata UNC (`\\srv\share` vira `//srv/share`) e preserva a barra final.
7. **Encoding:**
   - local: `text=True` usa o **encoding do locale**; no Windows, cp1252 para caminhos acentuados;
   - SSH: UTF-8 com `errors='replace'`.
   - Trocar um pelo outro muda os bytes enviados ao P5.
8. **Sem sudo** no SSH. awsock remoto em `127.0.0.1`; awsock local só para IP diferente de localhost.
9. **Fail-open** em `check_tape_space`, tanto na falha de consulta quanto sem pool. Tamanhos tratados como KB.
10. **Strings de status final** gravadas na planilha (`Concluido` sem acento, `Concluido com Alerta`, `Erro`, `Estado não identificado`), mapeadas de `completion` (`success`, `warning`, `exception`/`failure`).
11. Intervalo de polling de 5s, tolerância de 36 ciclos `unknown`, timeout SSH de 30s, timeout de connect de 15s e lista de tipos de chave na ordem RSA → Ed25519 → ECDSA → DSS.
12. Comportamento do dry-run: job `"99999"`, 11 passos de 0,5s e mock de saída.
13. Formato do dict de progresso e do snapshot do Tracker, que a GUI consome.

---

## 9. Bugs, código morto e funções grandes

**Bugs e riscos**
- **Job ID falso (provável):**
  - Se `submit` falhar, o fallback `\b(\d{4,8})\b` (544-549) varre as linhas de trás para frente.
  - Se o REPL ecoar o retorno de `set plan 10002` (o filtro de `set `/`catch ` em 407 sugere eco) ou o caminho contiver 4 a 8 dígitos, o código "acha" um ID.
  - Com isso, o job seria dado como submetido com ID `10002` ou um número tirado do caminho.
- **Loops infinitos em `monitor_job`:**
  - falha de transporte faz `continue` sem limite (602-605);
  - status nunca reconhecido (`failed`, `error`, `suspended` etc.) não incrementa `unknown_retries`;
  - se `Job status` falhar dentro do catch, `st` fica `"waiting"` para sempre e o contador é zerado a cada ciclo.
  - Na prática o limite de 180s só dispara se o P5 devolver literalmente `unknown`.
- O fallback (641) sobrescreve `report_text` com a saída inteira. As regex de pct e de bytes podem pegar números de outras linhas, e `(\d+)%` pode levar o pct a ≥100 antes da conclusão, porque o `max` vem depois do limite de 99.
- `check_tape_space` usa `split()` por espaço numa lista Tcl. Elementos vazios aparecem como `{}` e `$vols` com vários volumes desloca `parts[1..3]`. Pool vazio fica com o nome `"{}"`, porque a checagem procura `'""'`. As variáveis `volumes`, `usage` e `mediatype` não decidem nada.
- Divisão por zero se `write_speed_mb == 0` (565, 645).
- **Senhas em log e console:**
  - `logger.debug` de `cmd_args` com `awsock://user:password@` (208) e de `nsdchat_cmd` (323-324);
  - `test_ssh.py:65` imprime o comando completo com a senha;
  - `main.py:187/198` registra `p5_config` inteiro;
  - a senha aparece na linha de comando do processo (visível em `ps`).
- Local sem timeout: `subprocess.run` pode travar indefinidamente.
- `paramiko.DSSKey` foi removido no paramiko 4.x. A tupla na linha 259 daria `AttributeError` ao montar a lista de tipos de chave.
- `AutoAddPolicy`: sem verificação de host key.
- Ordem das leituras SSH: stdout é lido antes de stderr (possível deadlock).
- No dry-run, `record_execution(action=f"[Simulação] {current_action}")` acumula o prefixo a cada chamada.
- A GUI lê o Tracker sem lock.

**Código morto ou inútil**
- `P5Tracker.clear_job`: nunca é chamado, então o job antigo fica no snapshot.
- O parâmetro `volume` de `update_job` nunca é usado.
- `ssh_use_sudo` só gera log.
- `SSHState` e `LTOJobState` não influenciam nada (`job_state` nunca é lido).
- `current_files` é calculado e não usado.
- `catch {ArchiveSelection $sel entries}` tem resultado ignorado.
- `job_id.isdigit() or re.match(r'^\d+$', ...)` é redundante.
- `import sys` e `from pathlib import Path` não são usados (1-8).
- `test_ssh.py`: `from pathlib import Path` é usado. O script duplica a lógica de conexão do `_get_ssh_client` e não importa o `LTOWriter`.

**Funções grandes demais**
- `monitor_job` (554-780, cerca de 227 linhas). Pode ser dividida em: comando de polling, parse de P5_MON, cálculo de velocidade, cálculo de bytes/pct, ETA, decisão de status e completion.
- `check_tape_space` (418-501): consulta, parse e validação.
- `_get_ssh_client` (225-307): reuso, carga de chave, connect e detecção de root.
- `archive_folder` (503-552): montagem do script e extração do ID.

Parâmetros que deveriam sair do código para a config (estão em `main.py:260-261`): `plan_id="10002"` e `client_name="localhost"`.

---

# Revisão de completude (omissões e erros do relatório acima)

## 1. OMISSÕES

**Pontos de entrada que o relatório não cobre**
- O relatório só cobre o fluxo de gravação. Há mais dois lugares que criam um `LTOWriter`:
  - `main.py:450`, no modo CLI `--scan`: `LTOWriter(p5_config, dry_run=args.dryrun if args.dryrun is not None else True)`. O `--dryrun` é `store_true` com `default=None` (`main.py:414`), então `args.dryrun` só pode valer `True` ou `None`. Resultado: o writer do `--scan` **sempre** roda em dry-run, e todo `run_commands` devolve `"Mock output for dry run"`. Na linha seguinte (`main.py:451`), o `FolderScanner` recebe `dry_run=False` quando a flag não é passada. Writer e scanner ficam inconsistentes (bug).
  - `gui.py:722`: `LTOWriter(p5_config, dry_run=False)` sem `log_fn`, usado pelo worker de varredura/comparação da GUI. Esse worker emite os eventos `SCAN_PROGRESS`, `SCAN_COMPLETE` e `SCAN_ERROR` e fecha o writer num `finally` com `try/except` (`gui.py:731-735`).

**Chaves de config que o writer lê**
- O relatório não traz a lista completa. São 14 chaves:
  - `nsdchat_path` (132), `use_ssh` (175), `ip`, `user`, `password` (199-201, 314-315), `volume` (379);
  - `ssh_host`, `ssh_port`, `ssh_user`, `ssh_password`, `ssh_key_path` (246-250);
  - `ssh_use_sudo` (301), `ssh_nsdchat_path` (293, 313), `ssh_use_awsock` (317).
- O relatório nunca nomeia a chave `use_ssh` (175), que é a que escolhe entre SSH e local. O `config.py:107` a converte de string para bool.
- **Quirk de `.get(k, default)` sem `or`:**
  - `ssh_nsdchat_path` (293, 313) e `volume` (379) usam `.get` com padrão. Se a chave existir com `""` ou `None`, o padrão não é aplicado: o comando SSH sai vazio, ou `None.rstrip` levanta `AttributeError`.
  - `ssh_host`, `ssh_user` e `ssh_password` (246-249) usam `or`, então caem no próximo valor.
  - Hoje o `config.py:103,115` sempre preenche essas chaves. Mesmo assim, uma refatoração não deve mudar essa semântica sem querer.

**Caminhos literais de `_detect_nsdchat`**
- Windows (144-146):
  - `C:\Program Files\ARCHIWARE\Data_Lifecycle_Management_Suite\bin\nsdchat.exe`
  - `C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe`
  - `C:\Program Files\ARCHIWARE\P5\bin\nsdchat-64.exe`
- Unix (154-155): `/usr/local/aw/bin/nsdchat`, depois `/usr/local/bin/nsdchat`.
- A escolha entre as duas listas é por `os.name == 'nt'`.
- Cada caminho só é aceito se `os.path.exists` for verdadeiro. Isso vale também para o caminho da config e para `NSDCHAT_PATH`.
- Quando nada é achado, há um warning (162).
- A detecção roda no `__init__` **sempre**, mesmo com `use_ssh` ligado ou em dry-run. Em instalações só-SSH, isso gera um warning falso.

**P5Tracker: valores iniciais e textos**
- Valores iniciais:
  - `current_action = "Ocioso (Aguardando tarefas)"` (34);
  - `last_status = "OK"` (40). O relatório diz que só existem "Sucesso"/"Erro", mas o valor inicial é "OK";
  - `active_job_id = None`.
- `update_job` grava o texto literal `f"Monitorando Job {job_id} ({status} - {pct:.1f}%)"` em `current_action` (78).
- Textos literais de `set_action`:
  - "Validando conectividade com o servidor P5" (391);
  - `f"Validando fita e espaço em disco no Plano {plan_id}"` (424);
  - `f"Submetendo arquivamento da pasta '{folder_name}' no Plano {plan_id}"` (514).
- Em `archive_folder`, o `set_action` vem **depois** do retorno de dry-run (508-514). Em dry-run a ação não é atualizada.
- No `monitor_job` em dry-run (561-581), `P5Tracker.update_job` **nunca é chamado** e `run_commands` também não. O monitor da GUI não mostra o job simulado.
- `get_snapshot` copia a lista `history`, mas cada entrada é o mesmo dict, sem cópia (cópia rasa).

**Mensagens devolvidas por `check_tape_space`**
- São retornadas ao chamador, com estes textos literais:
  - dry-run: `"Fita online e espaço suficiente (Simulado)."` (429);
  - falha de consulta: `f"Pool delegado ao gerenciador do P5 (Aviso de consulta: {stdout[:80] or 'sem detalhes'})."` (448);
  - sem pool: `f"Plano {plan_id} ativo com alocação dinâmica de mídia/fita pelo P5."` (483);
  - pool desabilitado: `f"O pool '{pool}' está desabilitado no P5."` (487);
  - falta de espaço: `f"Espaço insuficiente no pool '{pool}'. Livre: {free:.2f} GB, Necessário: {req:.2f} GB"` (495);
  - OK: `f"Espaço verificado com sucesso no pool '{pool}'."` mais `f" Livre: {x:.2f} GB"` ou `" Mídia LTO sob demanda."` (499).
- `req_gb` é `required_bytes / 1024**3` (426).
- A docstring (420) promete validar se há "fita online", mas nada no código checa isso.

**Comandos Tcl sem `catch`**
- Em `archive_folder` (519, 521, 524), `ArchiveSelection create`, `addentry` e `submit 1` **não** estão protegidos por `catch`. Só `level full`, `entries` e `describe` estão.
- Um erro Tcl nesses três vira texto de erro no stdout. Pelo que se lê no código, o processo pode sair com status 0 e cair no parse do Job ID: daí vem o risco de ID falso. Isso é inferência.

**Quoting com chaves**
- Os caminhos usados em `set src {...}` (518) e em `describe {CLI - <pasta>}` (523) quebram o Tcl se contiverem `{` ou `}` desbalanceados, ou `\` seguido de nova linha.
- O relatório só diz que `$` e `[]` ficam literais.

**Dry-run de `monitor_job`**
- Fórmulas (565-566): `est_total = total/(write_speed_mb*1MiB) + file_count*overhead`; `eta = est_total*(100-pct)/100` se pct>0, senão `est_total`.
- Também loga um progresso por passo (568).
- `job_state = MONITORING` é atribuído antes da checagem de dry-run (558). O mesmo vale para `SUBMITTING` (507) e `CHECKING_SPACE` (425).

**Logs que não passam pelo `log_fn`**
- Muitos eventos chamam `logger.*` direto, sem `self._log`, e por isso nunca chegam ao `log_fn`:
  - resultados de `check_tape_space` (447, 482, 486, 496, 500);
  - sucesso e erro de `archive_folder` (531, 540, 548, 551);
  - todos os logs de progresso e estado do loop de monitor (731-748);
  - falha de completion (757) e código de conclusão (763).
- Para quem usar `log_fn` na migração, isso muda o que o usuário vê.

**Código morto e detalhes de log em `_run_commands_ssh`**
- `stdout_sample` é calculado e não usado (338).
- `stderr` é logado truncado em 200 caracteres (337, 341).
- Há dois `logger.debug` seguidos com o mesmo `nsdchat_cmd` (323-324).
- Com `exit_status != 0` (344-345), o cliente SSH **não** é fechado e `ssh_state` não muda. Só exceção derruba a sessão.

**Detecção de root**
- `exec_command("id -u")` (286) roda sem timeout. A leitura pode bloquear sem limite.

**`close()`**
- Se `_ssh_client` for `None`, não faz nada: nem log, nem reset de estado (363).
- O log "Conexão SSH encerrada." leva `previous_state` (366).

**`ArchivePlan`**
- O relatório não diz explicitamente que este é o único comando `ArchivePlan` do protocolo: `ArchivePlan $plan pool` (433).
- Comandos `Pool` usados: `Pool names`, `enabled`, `mediatype`, `usage`, `volumes`, `totalsize`, `usedsize` (434-440).

**Limiar do estado `unknown`**
- O erro dispara quando `unknown_retries > 36` (745), ou seja, no 37º ciclo (cerca de 185 s).
- O log intermediário é `"({n}/36) Aguardando daemon..."` (746).

**ETA perto do fim**
- Quando o status é completed/finished, pct vai a 100. Mesmo assim, se houver `p5_speed_mb > 0` e `current_bytes < total_bytes`, o ETA sai de `rem/speed` e fica maior que zero (710-712).
- Pela ordem das regex de pct (702), `percent done:` só é testado se `(\d+)%` não casar.

**Diferenças do `test_ssh.py` em relação ao `lto_writer`**
- Se nenhuma classe de chave carregar, **não** lança exceção: segue com `key=None` e tenta só a senha (37-45). O `lto_writer` lança exceção (265-267).
- Não executa `id -u`.
- Não tem timeout em `exec_command` (67) nem nas leituras (75-76).
- Não aplica `_clean_tcl_output`.
- Lê as constantes `config.SSH_HOST`, `SSH_PORT`, `SSH_USER`, `SSH_PASSWORD`, `SSH_KEY_PATH`, `SSH_USE_SUDO`, `SSH_NSDCHAT_PATH`, `P5_USER`, `P5_PASSWORD`, `SSH_USE_AWSOCK` (18-29, 58-62).
- Imprime a senha mascarada como `********` (26), mas o comando completo com a senha awsock em claro (65).
- Erros são só impressos (84). O `finally` sempre fecha o cliente (85-88).
- `os` também é importado e usado.

## 2. ERROS

- **Seção 3.A, falha de `check_connection`:** a mensagem literal é `"Não foi possível obter informações do servidor P5. Detalhes: {stdout.strip() ou 'Sem resposta ou erro desconhecido'}"` (414-415). O sucesso loga `"Conectado ao servidor P5 no endereço: {clean_addr}"` (412). O relatório não está errado aqui, só incompleto. Vale notar que `clean_addr` serve **apenas para log**.
- **Seção 2, `unknown`:** "Acima de 36 (cerca de 180 s)" está impreciso. O erro sai no 37º ciclo consecutivo, cerca de 185 s mais o tempo de cada chamada (745).
- **Seção 6:** "`last_status` vale 'Sucesso' ou 'Erro'" está incompleto. O valor inicial é `"OK"` (40).
- **Seção 7 e seção 3 (`check_connection`):** o relatório cita só `main.py:180` como instância. Faltam `main.py:450` (dry-run forçado, ver omissões) e `gui.py:722` (`dry_run=False`). Também faltam outros leitores do Tracker: além de `gui.py:1252`, `scanner.py:233/308` escreve no Tracker.
- **Seção 9, "`DSSKey` daria AttributeError ao montar a lista":** correto, mas só quando `ssh_key_path` existe no disco, porque a tupla é avaliada dentro do `if` (258-259). No `test_ssh.py:40`, o erro é capturado pelo `except` geral e só impresso (83-84).
- Nas demais afirmações conferidas, não achei divergência.
