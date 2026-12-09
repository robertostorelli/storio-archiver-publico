# Análise do legado: cli-pdf-conformidade

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

# Relatório: CLI do Archiware P5 (cli.pdf) x `lto_writer.py`

Fontes lidas: `/home/user/storio-archiver/legado/Bufalos/cli.pdf` (134 págs., "Document revision 01/26, P5 8.0.0", p.5), lido inteiro. Backup2Go, BackupPlan, BackupTask, SyncPlan, ObjectSyncPlan, CalendarEvent e Filter só foram percorridos pela sintaxe, porque não têm relação com arquivamento. Li também `/home/user/storio-archiver/legado/Bufalos/src/lto_writer.py` inteiro (780 linhas) e o trecho de P5 em `/home/user/storio-archiver/legado/Bufalos/src/scanner.py:215-384`, que também manda comandos pelo `LTOWriter.run_commands`.

---

## 1. Como o nsdchat funciona (segundo a doc)

| Tema | O que a doc diz | Pág. |
|---|---|---|
| Localização | Fica em `bin/` do diretório de instalação. Padrão Unix `/usr/local/aw`; no Windows, `C:/Program Files/ARCHIWARE/Data_Lifecycle_Management_Suite` | p.6, p.7, p.9 |
| Sintaxe | `nsdchat [options] cli_command [args]`. A opção relevante é `-c` (ex.: `nsdchat -c ArchivePlan names`), que roda no servidor padrão local | p.6 |
| Sessão interativa | `bin/nsdchat` sem `-c` abre o prompt `% `. Cada comando digitado imprime seu valor de retorno; a sessão termina com `exit` | p.130 |
| Arquivo de comandos | `nsdchat mycommands.cli` executa todos os comandos "como uma unidade". Também funciona como script com shebang `#!/usr/local/aw/bin/nsdchat` | p.7 |
| `-s` por TCP | `awsock:/<user>:<passwd>:<session>@<host>:<port>`. user, password, host e **port são obrigatórios**; session é opcional. Exemplo: `nsdchat -s awsock:/user:passw@my.host.com:9001 -c srvinfo lexxvers`. A barra depois de `awsock:` é **uma só** | p.6 |
| `-s` por named pipe | `awfile:/<homedir>:<server>` ou `awfile:/<user>:<password>:<session>@<homedir>:<server>`, com server = `lexxsrv`. **Não existe no Windows**: lá é obrigatório `-s awsock:` | p.7, p.9 |
| Sessão no servidor | Cada conexão CLI tem uma sessão no servidor. Dois nsdchat do **mesmo usuário compartilham a sessão** e uma pisa na outra ("session clash"). A doc manda usar um `<session>` único por instância | p.7 |
| Timeouts (variáveis de ambiente, desde 5.5.0) | `NSDCHAT_CONN_TOUT` 300s, `NSDCHAT_LOGIN_TOUT` 120s, `NSDCHAT_CMD_TOUT` 3600s, `NSDCHAT_COMM_TOUT` 120s | p.8 |
| Forma dos comandos | `cli_command method resource [param [value]...]` ou `cli_command resource-name method [...]` | p.11 |
| Erros | "All CLI commands return an empty result … in case of an error". A causa se obtém com `geterror`, chamado logo depois do resultado vazio | p.11, p.12 |
| Interpretador | É Tcl e aceita todas as estruturas de controle, mas roda em **modo safe-interpreter**. Por isso não há canal `stdout` e `puts` falha, o que bate com o erro "can not find channel named stdout" citado em `lto_writer.py:592-593` | p.11 |
| Respostas | Strings Tcl. Listas vêm separadas por espaço. `"<empty>"` significa "nenhum configurado", e isso é diferente de `""`, que significa falha. Booleanos vêm como `"1"`/`"0"` e datas como Posix seconds (limite em 2038, p.134). Tamanhos de Pool/Volume/Job vêm em **kbytes** | vários |
| Códigos de saída do processo | **Não documentados** (nem exit code do nsdchat nem stderr) | — |
| Encoding | **Não documentado**. Nomes de Pool e ArchiveIndex e chaves de metadado não podem ter caracteres nacionais (acentos) | p.91, p.92, p.113 |
| Handles temporários | `ArchiveSelection` e `RestoreSelection` são temporários: **não sobrevivem a crash ou shutdown** do servidor e saem de escopo no `submit` (passam ao Job manager). Não se deve reutilizar o nome depois. Os nomes têm formato `ArchiveSelection.0` (p.130), mas a doc também mostra numéricos como `10002` (p.90) | p.82, p.89, p.96 |
| Jobs | "P5 does never delete Job resources", então o ID continua consultável depois de terminar | p.116 |
| Exemplo canônico | `ArchiveSelection create localhost 1000` → `ArchiveSelection.0`; `addentry /path` → `Default-Archive#L3Vz...` (handle = base64 do caminho); `submit 1` → `10190`; `Job 10190 status` → `running`; `Job 10190 report` → `Default-Archive: pool needs new volume -> next check at 13:01:27`; `Job 10190 cancel` → `1`; depois `status` → **`completed`**; `protocol` → "No save took place due to early errors! No volumes found" | p.130 |

---

## 2. Referência dos recursos de arquivamento

Convenção, salvo nota: falha retorna `""`. "kB" quer dizer kbytes.

### srvinfo (p.12-13)
- `srvinfo address` → IP. `hostname` → hostname. `lexxvers` → versão `X.Y.Z`. `version` → versão do app server `X.Y`. `platform` → `linux|solaris|windows|macosx`. `port` → porta TCP. `server` → `lexxsrv`. `uptime` → segundos. `buildstamp`, `hostid`, `home` (6.0.1).
- `geterror` → mensagem do último erro.

### License (p.14)
- `License resources` → lista. `License <res> free` → `-1` (ilimitado), `0` ou contagem.

### ArchivePlan (p.31-36)
| Comando | Retorno |
|---|---|
| `ArchivePlan names` | lista de nomes, ou `<empty>` |
| `ArchivePlan <n> describe` | descrição, ou `<empty>` |
| `ArchivePlan <n> enabled` / `disabled` | `1`/`0` |
| `ArchivePlan <n> incrlevel` | `1` = incremental, `0` = full (5.4.3) |
| `ArchivePlan <n> autostart` | `1`/`0` |
| `ArchivePlan create <description>` | nome do plano (por padrão usa o pool Default-Archive e o db Default-Archive) |
| `ArchivePlan <n> cancel` | `1`/`0` (só plano rodando) |
| `ArchivePlan <n> database [<v>]` | nome do índice, ou `<empty>`. "ArchivePlan requires that a database is set. Otherwise, the archive job … will fail" |
| `ArchivePlan <n> deletefiles [<v>]` / `deleteall [<v>]` | `1`/`0` (apaga os originais depois do arquivamento) |
| `ArchivePlan <n> disable` → `0`; `enable` → `1` | |
| `ArchivePlan <n> pool [<v>]` | pool primário, ou `<empty>`. "ArchivePlan must have the media pool set. Otherwise, the archive job … will fail" |
| `ArchivePlan <n> run [-delete 1]` | job ID |
| `ArchivePlan <n> stop` | `1`/`0` (tira do agendador) |
| `ArchivePlan <n> submit [<now>]` / `start [<now>]` | job ID. `now` aceita `now` ou `0`. Exige um evento de arquivamento |
| `ArchivePlan <n> verify <client> <job>` | ID do job de verify (refaz verify, clips e deleção) |

### Client (p.65-69)
- `Client names` → lista. `Client create <name>`.
- `Client <n> describe [<v>]` → descrição ou `<empty>`. `enabled`/`disabled` → `1`/`0`. `disable`/`enable` (a doc tem erro de digitação e mostra "Client <name> disabled/enabled" como sintaxe).
- `hostname`, `port`, `username`, `useCompression`, `encryptConn`, `bandwidthUsage`, `encryptData` (só localhost; a chave fica em `<home>/config/localhost.key`), `identifier`, `licenseType`, `password <new> <old>` → `1`/`0`.
- `Client <n> isthin` → `1` se for Workstation.
- `Client <n> ping [<timeout>]` → `-4` versão errada, `-3` desabilitado, `-2` usuário/senha errados, `-1` problema de rede, `0` reservado, `1` OK. **O timeout padrão é 600s.**

### ArchiveSelection (p.82-90)
| Comando | Retorno / observações |
|---|---|
| `ArchiveSelection create <client> <plan> [<indexroot>]` | nome do recurso. `client` vem de `Client names`, `plan` de `ArchivePlan names`, e todos os arquivos têm que estar nesse client |
| `addentry <path> [<key> <value>]...` | handle `ArchiveEntry`. Arquiva **arquivo ou diretório de forma recursiva**. O caminho é "stripped of the leading directory part" e entra no índice no `indexroot`. Caminho com espaço vai entre `{}`, e `{`/`}` dentro do caminho exigem escape `\`. Os valores de metadado seguem a mesma regra. Em nível incremental, se a entrada já existe, retorna `<empty>` |
| `addentryabs <path> [...]` | igual, mas o caminho entra **1:1** no índice |
| `adddirectory` / `adddirectoryabs` | **só o nó do diretório, sem conteúdo** |
| `addfile` / `addfileabs` | um arquivo |
| `addfrom <input> <output>` | linhas `<path>TAB<k>TAB<v>...`. Grava `<path>TAB<handle>` no arquivo de saída. Desde 5.3.0 pastas entram vazias. Retorna o nº de pares |
| `describe [title]` | define o título no job monitor (5.5.0) |
| `destroy` | **`"0"` = destruído, `"1"` = não destruído** (invertido) |
| `entries` | nº de entradas (5.6.3). `size` está deprecated |
| `level [full\|increment]` | `full` ou `increment` (5.5.0; a linha de sintaxe da doc omite a palavra `level`) |
| `submit [<now>]` | job ID. `now` aceita `1`, `t`, `true`, `True`, `y`, `yes` ou `Yes`. Destrói a seleção implicitamente |
| `onjobactivation` / `onjobcompletion` / `onfiledeletion <command>` | registram um comando de SO (`[client:]/path args`). Retornam o comando |

### ArchiveEntry (p.78-81)
- `ArchiveEntry handle <client> <path> [<database>]` → handle. **"No checking is performed on the file"**: o handle é só formatado e não prova que o arquivo existe no índice. Sem db, usa `Default-Archive`; se o db não existir, dá erro.
- `<h> status` → `indexed` | `unknown`. Com `unknown`, todos os outros métodos retornam valores inválidos.
- `<h> btime` / `mtime` → lista de Posix, uma por instância. `<h> size` → lista de bytes por instância. `<h> volume` → um ID ou uma lista de IDs.
- `<h> meta|getmeta [<key>]`, `<h> setmeta k v ...`, `<h> mask` (remove do índice; 8.0.0) → `1`/`0`.
- `<h> clippath [newpath]` → caminho ou `unknown`. `<h> clipurl <host> <port>`.

### ArchiveIndex (p.91-95)
- `ArchiveIndex names` → lista ou `<empty>`. `create <name> <desc>`. `<n> backup <file>`. `<n> restore <file>`.
- `addkey <key> <C|N> [attr val]` (chave com até 15 caracteres, sem acentos). `delkey`, `keys` (ou `<empty>`), `keyget`, `keyhas`, `keyset`.
- `<n> inventory <[client:]abs_path> [opções]` → `<client>:<file>`, em TSV. Opções: `ppath volumes size handle btime mtime ino checksum` e metadados de usuário. `checksum` desde 7.2.0.

### RestoreSelection (p.96-102)
- `create <client> [<relocate>]`, `addentry <handle> [<path>]`, `addfrom <file>`, `addfromvolume <vol>`, `describe`, `destroy` (`0` = destruído), `entries`, `size` (bytes).
- `findentry <plan> {<expr>}` com operadores `==` e `*=`, por exemplo `{name == x}`. Só encontra entradas em volumes acessíveis.
- `onfilecreation`, `onjobcompletion`, `onjobactivation`, `submit [<when posix>]` → job ID, `volumes`.

### Device (p.103)
- `Device names` → lista ou `<empty>`. `<n> cleaning [1|0]`. `<n> inventory` → volume carregado (mount inventory).

### Jukebox (p.104-105)
- `Jukebox names` → lista ou `<empty>`.
- `<n> inventory [-barcode [start [end]]]` → job ID. `<n> label <pool> <slot>...` → job ID (só mídia nova).
- `<n> slotcount`. `<n> reset` → `1` (**perigoso**: reseta sem olhar os jobs).
- `<n> volumes [<slotID>]` → IDs; `0` significa volume presente mas desconhecido.

### Volume (p.106-112)
| Método | Retorno |
|---|---|
| `Volume names` | lista ou `<empty>` |
| `barcode` | barcode ou `<empty>` |
| `copyof` | clone ou `0` |
| `dateexpires` / `dateused` | Posix |
| `enabled` / `disabled` / `enable` (`1`) / `disable` (`0`) | |
| `isonline` | `"1"` se está no changer ou num drive (a falha é `""`) |
| `jobs` | IDs dos jobs que acessaram o volume (5.6.2) |
| `label [<v>]` | rótulo legível |
| `location [<v>]` | `jukebox : slot` ou `<empty>` |
| `mediatype` | `TAPE` \| `DISK` |
| `maxsize` | kB; **0 para TAPE** |
| `mode [<v>]` | `Appendable`, `Closed`, `Readonly`, `Recyclable`, `Full` |
| `state [<v>]` | `Ok`, `Suspect`, `OutOfSync` |
| `totalsize` | kB **estimado** |
| `usedsize` | kB |
| `usage` | `Archive`, `Backup`, `Import` |
| `usecount`, `usetime` (a sintaxe na doc aparece como `usedtime`) | segundos |
| `hardWrErCnt`, `softWrErCnt`, `hardRdErCnt`, `softRdErCnt` | contadores |
| `inventory <out> [opções]` | só para fitas Archive |

### Pool (p.113-115)
- `Pool names` → lista ou `<empty>`.
- `create <name> [usage Archive|Backup] [mediatype TAPE|DISK] [blocksize 32768|65536|131072|262144|524288]`.
- `<n> enabled` / `disabled` → `1`/`0` (5.4.3). `<n> drivecount <count>`. `<n> mediatype` → `TAPE`/`DISK`. `<n> usage` → `Archive`/`Backup`.
- `<n> totalsize` → kB estimado. `<n> usedsize` → kB. `<n> volumes` → IDs ou `<empty>`.

### Job (p.116-123)
| Método | Retorno |
|---|---|
| `Job names` | jobs agendados ou rodando, ou `<empty>` |
| `Job running` / `Job pending` | listas, ou `<empty>` |
| `Job completed [<lastdays>]` / `failed [..]` / `warning [..]` | listas (0 = hoje) |
| `Job <id> status` | **`started`** (intermediário), **`stopped`** ("the job is **stopping**", intermediário), `unknown` (job desconhecido), `scheduled` (na fila), `pending` (intermediário no start), `running`, `canceled`, `completed`, `terminated` (shutdown do servidor) |
| `Job <id> completion` | `success`, `warning` (≥1 arquivo não salvo), `exception` (falha parcial em jobs paralelos, com parte concluída), `failure` (nada processado). Só para job completo |
| `Job <id> report` | texto legível "of the currently running job". **Sem formato definido** |
| `Job <id> protocol [<archiveentry>]` | protocolo de conclusão em texto, do job ou de um arquivo |
| `Job <id> xmlticket [<outfile>]` | protocolo em XML |
| `Job <id> describe` | descrição do monitor |
| `Job <id> label` | `Archive`, `Backup`, `Synchronize`, `System` |
| `Job <id> resourcegroup` / `resourcename` | ex.: `ArchivePlan` / `Default-Archive`, ou `<empty>` |
| `Job <id> totalfiles` / `totalkbytes` | arquivos+pastas / kB salvos (6.1.0) |
| `Job <id> inventory <out> [opções]` | TSV com os arquivos do job |
| `Job <id> runat` | Posix agendado |
| `Job <id> cancel` | `1`/`0`. **Só jobs `running`**; nos outros estados dá erro |
| `Job <id> stop` | `1`/`0`. **Só jobs `scheduled`** |

### Overview (p.124-129), JSON
- `Overview archive` → `{"Archive Overview":[{plan,"start time","finish time",status,sizeKbytes,client,directories,pool}], "Pool Usage":[{type,name,usedBytes,totalBytes,freeBytes,usedPercent,summary}]}`. `-1` = sem limite. O status de exemplo é `"finished"`.
- Também existem `Overview backup`, `Overview backup2go` e `Overview synchronize`.

---

## 3. Tabela de conformidade (`lto_writer.py` e `scanner.py` x doc)

| # | Onde | Comando enviado | Doc | Veredito |
|---|---|---|---|---|
| 1 | lto_writer.py:204 | `nsdchat -s awsock://{user}:{pass}@{ip}` (modo local, só quando ip ≠ localhost) | `awsock:/user:pass[:session]@host:port`, com **port obrigatória** e barra simples (p.6) | **Divergente**: barra dupla e **sem porta**. Também não usa `:session`. A senha vai crua na URL (`@`, `:` ou `/` na senha quebram a URL; não há escape documentado). A senha também aparece em `cmd_args` no log de debug (l.208). |
| 2 | lto_writer.py:203-204 | sem `-s` quando ip é localhost/127.0.0.1 | no Windows, `-s awsock:` é obrigatório (p.7, p.9) | **Risco**: em Windows com P5 local, o nsdchat roda sem `-s` e falha. |
| 3 | lto_writer.py:319 | `... -s awsock://{user}:{pass}@127.0.0.1` via SSH | idem | **Divergente** (barra dupla, sem porta). Funcionar ou não não é verificável pela doc. A senha também é exposta na linha de comando remota (aparece em `ps`) e no log l.323-324. |
| 4 | lto_writer.py:207, 321 | modo interativo via stdin: comandos `\n` + `exit` | modo interativo documentado (p.130) | OK. `_clean_tcl_output` (l.186-195) remove o prompt `%`, coerente com p.130. |
| 5 | lto_writer.py:209-215, 325-336 | sucesso medido por returncode / exit_status | exit codes **não documentados**. Erro de CLI = resultado vazio + `geterror` (p.11) | **Incompleto**: o app nunca chama `geterror`. Um comando P5 que falha dentro da sessão não muda o exit code, e o erro vira string vazia silenciosa. |
| 6 | lto_writer.py:209 (sem timeout), 325-331 (30s) | — | `NSDCHAT_CMD_TOUT` padrão 3600s (p.8) | Local sem timeout pode travar para sempre. No SSH, 30s pode cortar lotes grandes (scanner manda centenas de comandos numa sessão, scanner.py:312-319). |
| 7 | lto_writer.py:398-400 | `srvinfo address` (+ `catch {puts}`) | `srvinfo address` → IP (p.12) | OK. O `puts` falha no safe interp (p.11) e é inútil, mas está protegido por `catch`. |
| 8 | lto_writer.py:432-433 | `ArchivePlan $plan pool` | retorna pool ou `<empty>` (p.35) | OK. |
| 9 | lto_writer.py:434 | se vazio: `lindex [Pool names] 0` | a doc diz que **plano sem pool faz o job falhar** (p.35) | **Incorreto semanticamente**: escolhe um pool arbitrário, que pode até ser de Backup, e valida espaço nele. Além disso, l.480-483 aprova quando não há pool, embora a doc diga que o job vai falhar. |
| 10 | lto_writer.py:435-440 | `Pool $pool enabled/mediatype/usage/volumes/totalsize/usedsize` | todos existem (p.113-115) | Sintaxe OK. `Pool enabled` só existe a partir de 5.4.3. |
| 11 | lto_writer.py:441-442, 459-478 | `list ...` com parse por `split()` | os valores são listas Tcl: `$vols` com vários IDs vira `{a b}` e vazio vira `{}` | Frágil: a posição dos campos depende de nome de pool sem espaço. `tsz`/`usz` são lidos por `parts[-2]`/`parts[-1]`, o que funciona. Faltam `usage` = `Archive` (o valor é lido e ignorado) e `mediatype` = `TAPE`. |
| 12 | lto_writer.py:489-497 | free = (totalsize − usedsize)·1024 | os dois em kB, totalsize "estimated" (p.114) | Conversão OK. Mas conta volumes `Full`/`Closed`/`Readonly`/offline como espaço livre (não usa `Volume mode`/`isonline`). Com `totalsize` 0, aprova sem verificar. |
| 13 | lto_writer.py:516-518 | `set client {client_name}` (sem chaves), `set src {{p5_path}}` | caminho com `{`/`}` exige escape `\` (p.84) | `client_name` sem chaves quebra se tiver espaço. **`p5_path` não escapa `{}`**, diferente do scanner (scanner.py:316), que escapa. |
| 14 | lto_writer.py:519 | `ArchiveSelection create $client $plan` | correto (p.82) | OK. O client tem que ser o **nome** de `Client names` e o plano o nome de `ArchivePlan names`. |
| 15 | lto_writer.py:520 | `ArchiveSelection $sel level full` | `level full\|increment` (p.88, 5.5.0) | OK. Força full mesmo em plano incremental, o que pode ser intencional. |
| 16 | lto_writer.py:521 | `ArchiveSelection $sel addentry $src` | arquiva arquivo/diretório recursivamente (p.84) | OK. O handle retornado é **descartado**, mas seria útil (ver §4). Sem `indexroot`, o caminho é "stripped of leading directory part". Não há `catch` e o resultado não é checado: falha vira `""` e o script segue para o submit. |
| 17 | lto_writer.py:522 | `ArchiveSelection $sel entries` | nº de entradas (p.88, 5.6.3) | Chamado, mas o valor não é validado (deveria ser ≥1). |
| 18 | lto_writer.py:523 | `describe {CLI - {folder_name}}` | `describe [title]` (p.88) | OK, mas `folder_name` não é escapado (`{}`). |
| 19 | lto_writer.py:524 | `ArchiveSelection $sel submit 1` | `"1"` é valor aceito para now (p.89) | OK. |
| 20 | lto_writer.py:535-549 | job ID = última linha numérica, com fallback regex `\b(\d{4,8})\b` em **qualquer linha** | falha = `""` (p.89) | **Bug potencial**: se o submit falhar, o REPL ecoa linhas anteriores (o `set src` ecoa o caminho, o `describe` ecoa o título, o `catch` ecoa 0/1). Um caminho como `/Volumes/x/2024/...` produz um **ID falso** "2024". O certo é exigir dígitos exatos no resultado do `submit` e chamar `geterror` quando vier vazio. |
| 21 | lto_writer.py:595 | `Job id status` | estados: started, stopped, unknown, scheduled, pending, running, canceled, completed, terminated (p.121) | Ver linhas 22-26. |
| 22 | lto_writer.py:706, 730 | terminal OK: `completed`, `finished` | `finished` **não é estado de Job** (só aparece no JSON do Overview, p.127) | Inofensivo. |
| 23 | lto_writer.py:733 | terminal: `canceled`, `terminated`, **`stopped`** | `stopped` = "job is **stopping** (intermediate state)" (p.121) | **Incorreto**: sai do loop antes da hora e consulta `completion` com o job ainda em transição. Pela p.130, um job cancelado acaba ficando `completed`. |
| 24 | lto_writer.py:736 | `running`, `started` → em execução | `started` é intermediário de início | Aceitável. |
| 25 | lto_writer.py:740 | `waiting`, `pending`, `scheduled`, `queued`, `hold` | `waiting`, `queued` e `hold` **não existem**. `waiting` é o default do próprio app (l.595) | Aceitável, mas há ruído. |
| 26 | lto_writer.py:595, 607, 635-641, 743-750 | status vazio | falha = `""` (o `catch` só pega erro Tcl; resultado vazio não dispara catch) | **Bug**: `st` vira `""` e cai no fallback (l.635). Se nenhum ramo casar, o loop roda **para sempre** sem incrementar `unknown_retries`. Só `unknown` tem limite de 180s. |
| 27 | lto_writer.py:596-597 | `Job id totalkbytes` / `totalfiles` | kB / arquivos+pastas (p.121, P5 ≥ 6.1.0) | OK. A conversão ·1024 (l.679) está correta. |
| 28 | lto_writer.py:598, 650-704 | `Job id report` + regex de velocidade, tamanho e `%` | texto livre sem formato (p.120). Exemplo real: "pool needs new volume -> next check at …" | **Heurístico**: os regex `MB/sec`, `\d+%` e `percent done` não têm base na doc. A regex de tamanho (l.682) pode pegar números irrelevantes. A condição "precisa de fita nova" **não é detectada**: o job fica eternamente "na fila". |
| 29 | lto_writer.py:599 | `format "P5_MON|..." ... [string map {"\n" " "} $rep]` | — | Válido em Tcl e evita `puts` (safe interp). OK. |
| 30 | lto_writer.py:755-780 | `Job id completion`: success → OK, warning → OK com alerta, exception/failure → erro | 4 códigos (p.117) | **Cobertura completa**. Nota: `exception` = parcialmente gravado, e tratar como erro total pode esconder o que foi gravado. Nem `protocol` nem `xmlticket` são consultados para dizer *quais* arquivos falharam. |
| 31 | — | `Job cancel`/`stop` | p.122-123 | **Não implementado**: o app não tem como cancelar um job. |
| 32 | scanner.py:268-274 | `ArchiveEntry handle localhost <path> "Default Archive"` → depois `Default-Archive` | db padrão = `Default-Archive` com hífen (p.78) | Primeira tentativa com nome errado (espaço). Client fixo `localhost` (o archive usa `client_name` configurável). Ignora o `ArchivePlan database` que a docstring (l.225) diz usar. |
| 33 | scanner.py:276-277 | handle não vazio ⇒ `st = "indexed"` | "**No checking is performed on the file**" (p.78). O status real é `ArchiveEntry <h> status` (p.80) | **BUG GRAVE**: o handle quase sempre é gerado (é só base64 do caminho), então **qualquer pasta aparece como já arquivada**. A docstring (l.227) promete usar `status`, mas o código não chama. |
| 34 | scanner.py:278-286 | `ArchiveEntry $h volume/btime/size`, `lindex size 0` | volume = ID ou lista, btime/size = listas por instância (p.78-80) | Sintaxe OK. Para diretório, `size` provavelmente é só do nó (a doc fala em "file"). O índice de um `addentry` é "stripped of the leading directory part" (p.84), então o handle montado a partir do caminho do cliente **pode não bater** com o caminho no índice. Isso é incerto pela doc. |
| 35 | scanner.py:288-295 | sem tamanho, usa `Job $id totalkbytes` e marca indexed | p.121 | Marca indexed só porque o job tem kB, sem consultar `completion`. |
| 36 | scanner.py:298, 301 | `catch {puts ...}` + `return` | safe interp | OK (redundante). |

**Resumo de estados de Job**: o app cobre todos os estados documentados, mas trata mal `stopped` (como terminal) e `""` (loop infinito). Ele também inventa `waiting`, `queued`, `hold` e `finished`.

---

## 4. Sugestões: capacidades da doc que o app NÃO usa

1. **`geterror`** depois de todo resultado vazio (p.11-12), para logar o motivo real. Isso atende diretamente ao pedido de log verboso.
2. **Cancelar ou parar job**: `Job <id> cancel` (running) e `Job <id> stop` (scheduled) (p.122-123), como botão na UI.
3. **Pós-job**: `Job <id> protocol` (p.119) ou `xmlticket` (p.122) para mostrar os arquivos com warning; `Job <id> inventory <out> volumes size checksum handle` (p.118) para gerar manifesto ou relatório; `Job <id> describe/label/resourcename` para a UI.
4. **Monitoramento global**: `Job running`, `Job pending` e `Job names` (p.116-120) para um painel de fila; `Job completed/failed/warning [dias]` para histórico; `Overview archive` (JSON com status, sizeKbytes e Pool Usage com freeBytes e usedPercent, p.127) para um card de dashboard. O JSON é mais fácil de parsear do que listas Tcl.
5. **Validação prévia mais forte**:
   - `ArchivePlan <n> enabled` e `ArchivePlan <n> database` (≠ `<empty>`) (p.31-33).
   - `Client <n> ping 10` → códigos -4..1 (p.69). Passar timeout curto, porque o padrão é 600s.
   - `Pool <n> usage` = `Archive` e `mediatype` = `TAPE`.
6. **Fitas e espaço reais**: para cada `Pool volumes`, ler `Volume mode` (Appendable/Full…), `state` (Ok/Suspect/OutOfSync), `isonline`, `barcode`, `label`, `totalsize`/`usedsize` e `location` (p.106-112). Com isso dá para somar espaço só das fitas Appendable, online e Ok, e mostrar quais fitas inserir. Também: `Jukebox names`, `Jukebox <n> volumes` e `slotcount` (p.104-105); `Device names` (p.103); `Volume <v> jobs`; contadores de erro `hard/softWrErCnt`.
7. **Detectar "pool needs new volume"** no `Job report` (texto real em p.130) e alertar o usuário.
8. **Handle e verificação**: guardar o handle retornado por `addentry` (p.84) e depois consultar `ArchiveEntry <h> status`/`volume` para confirmar a fita. `ArchivePlan <n> verify <client> <job>` (p.36) re-verifica.
9. **Correção da consulta de catálogo**: `ArchiveEntry handle <client> <path> <db do plano>` seguido de **`ArchiveEntry $h status`** (p.80). Alternativa: `addentryabs` (p.85) para que o caminho no índice seja 1:1 e consultável.
10. **Metadados**: `addentry <path> key value` (p.84) com dados da planilha (cliente, projeto) e busca futura por `RestoreSelection findentry` (p.99).
11. **Hooks**: `ArchiveSelection onjobcompletion` (p.90) para notificação do lado do servidor.
12. **Restore** (RestoreSelection, p.96-102), se entrar no escopo.
13. Diagnóstico: `srvinfo lexxvers`/`version`/`hostname`/`uptime`/`platform` (p.12-13) na tela de conexão, inclusive para checar versão mínima (6.1.0 para `totalkbytes`).
14. Exportar `NSDCHAT_CMD_TOUT`/`NSDCHAT_COMM_TOUT` (p.8) de forma coerente com os timeouts do app.

---

## 5. Armadilhas documentadas

- **Erro silencioso**: falha retorna `""`, não lança exceção Tcl (p.11). `catch` não captura isso. É preciso testar `eq ""` e chamar `geterror`.
- **`""` x `"<empty>"`**: `""` é falha; `"<empty>"` é sucesso sem itens (plan names, pool, database, volumes, barcode, location…).
- **Inversões**: `ArchiveSelection/RestoreSelection destroy` retornam `"0"` quando destruiu (p.88, p.98). `ArchivePlan/Volume disable` retornam `"0"` no sucesso.
- **Handles temporários**: a seleção morre em crash ou restart do servidor e no `submit`. Não reutilizar e criar uma por arquivamento, na mesma sessão nsdchat (p.82, p.89).
- **Session clash**: vários nsdchat simultâneos com o mesmo usuário compartilham a sessão no servidor e interferem entre si. Usar `awsock:/user:pass:<sessionid>@host:port` (p.7). Isso é relevante se o scanner e o monitor rodarem em paralelo.
- **`ArchiveEntry handle` não valida nada** (p.78). Sempre consultar `status`.
- **Quoting**: caminhos e valores com espaço vão entre `{}`; `{` e `}` internos com `\` (p.78, p.84, p.86). No Windows CMD, além disso, entre aspas `"{...}"` (p.9). Expressões de `findentry` vão em `{}` com valores com espaço em aspas simples (p.99).
- **Caminhos**: sempre absolutos, com `/`. Clientes Windows usam `/C/my/folder`. Caminho relativo é relativo ao home do P5 (p.9). O caminho tem que existir no **client** passado no `create` (p.82). `addentry` remove o prefixo de diretório no índice; `*abs` preserva (p.84-85).
- **Safe interpreter**: sem canal `stdout`, então `puts` falha (p.11). Usar o eco do REPL ou o valor de retorno.
- **Unidades**: Pool/Volume/Job em **kB**; `ArchiveEntry size` e `RestoreSelection size` em **bytes**. `Volume maxsize` vale 0 para TAPE (p.109). `totalsize` é só estimativa e degrada com o uso (p.110, p.114).
- **Datas**: Posix seconds, com overflow em 2038 nas ferramentas de 32 bits (p.134).
- **Status e cancel**: `cancel` só em `running`, `stop` só em `scheduled`; fora disso dá erro (p.122-123). `stopped`/`started`/`pending` são intermediários. Depois de cancelar, o status final observado no exemplo é `completed` (p.130).
- **`Client ping`**: o timeout padrão é 600s e pode congelar a UI (p.69).
- **`Jukebox reset`**: reset forçado que ignora jobs em andamento (p.105).
- **Nomes**: Pool e ArchiveIndex sem espaços, pontuação ou acentos; chaves de metadado com até 15 caracteres (p.91-92, p.113).
- **Encoding**: a doc não define. No código, o modo local usa `subprocess.run(text=True)` (lto_writer.py:209-214), que usa o encoding do locale (cp1252 no Windows). O SSH decodifica UTF-8 com `errors='replace'` (l.333-334). Caminhos com acentos em português podem corromper. No novo backend convém fixar `encoding="utf-8"` explicitamente.
- **Erratas da doc** (não confiar cegamente na linha de sintaxe):
  - `ArchiveSelection <name> [level]` falta `level` (p.88).
  - `Client <name> disabled/enabled` aparece como sintaxe de disable/enable (p.66).
  - `Volume usetime` aparece com sintaxe `usedtime` (p.111).
  - `Pool drivecount` traz texto de retorno copiado de disabled (p.114).
  - `onjobactivation <command>]` tem colchete solto (p.90, p.101).
