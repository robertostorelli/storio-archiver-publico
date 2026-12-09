# Protocolo com o Archiware P5

Este documento descreve, comando por comando, a conversa do Storio-Archiver com o Archiware P5. Ela é
**a mesma do Bufalos Archiver**: os comandos Tcl, a ordem, o jeito de enviar, a leitura das respostas,
os tempos de espera e o que cada resultado decide foram copiados de
`legado/Bufalos/src/lto_writer.py` e `scanner.py` e são comparados com o legado pelos testes golden
(`tests/golden/test_p5_*.py`).

Como este documento é mantido em dia: `tests/arquitetura/test_paridade.py` gera cada bloco de comandos
abaixo com as funções de `p5/tcl/scripts.py`, usando o exemplo escrito no marcador do bloco, e falha se
o texto for diferente. As tabelas de valores (linhas que começam com um nome como
`p5.ops.monitor.POLL_SECONDS`) e os exemplos de conversão de caminho são conferidos do mesmo jeito.

Os comportamentos estranhos citados aqui estão preservados de propósito. Cada um tem uma seção em
[`pendencias.md`](pendencias.md), com a evidência do manual do P5 (`legado/Bufalos/cli.pdf`).

## Visão geral

- Quem conversa com o P5 é o `P5Client` (`p5/client.py`), equivalente ao `LTOWriter` do legado. Existe
  **um cliente por ciclo do fluxo** e **um por varredura**, como hoje.
- A conversa é feita pelo utilitário `nsdchat`, do próprio P5, em modo interativo: o app abre um
  processo `nsdchat`, escreve os comandos Tcl no stdin, um por linha, termina com `exit` e lê tudo o que
  saiu no stdout.
- **Um lote = um processo `nsdchat`.** Variáveis Tcl (`$sel`, `$job`…) só valem dentro do lote.
- O `nsdchat` roda nesta máquina (modo local) ou no servidor, por SSH (`use_ssh = true`).
- Nada é enviado no modo simulação (ver [Modo simulação](#modo-simulação)).

| Operação | Função | Lotes enviados |
|---|---|---|
| Conexão | `P5Client.check_connection()` | 1 |
| Espaço em fita | `P5Client.check_tape_space(plan_id, required_bytes)` | 1 |
| Submissão | `P5Client.archive_folder(plan_id, client_name, p5_path)` | 1 |
| Monitoramento | `P5Client.monitor_job(job_id, ...)` | 1 a cada 5 s, até o job terminar |
| Conclusão | dentro de `monitor_job` | 1 |
| Catálogo da varredura | `FolderScanner.query_p5_indexing(p5_paths, path_to_job)` | 1 para todas as pastas |

O plano e o cliente do P5 vêm de `p5_plan_id` e `p5_client`; os padrões são os valores fixos do legado:

| Valor | Padrão | O que é |
|---|---|---|
| `config.model.Settings.p5_plan_id` | `'10002'` | plano de arquivamento (fixo em `main.py:260`) |
| `config.model.Settings.p5_client` | `'localhost'` | cliente do P5 onde estão as pastas (fixo em `main.py:261`) |

## Como um lote é enviado

### O que vai no stdin

Os comandos, um por linha, e `exit` no fim: `"\n".join(comandos) + "\nexit\n"`. Para o lote de conexão:

<!-- stdin: connection_commands() -->
```tcl
set addr ""; catch {set addr [srvinfo address]}
catch {puts $addr}
set addr
exit
```

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.transport.base.EXIT_LINE` | `'exit'` | última linha de todo lote |

### Modo local

O app executa o `nsdchat` desta máquina com `subprocess.run`, com os mesmos argumentos do legado
(`lto_writer.py:197-223`): `input=<stdin>`, `capture_output=True`, `text=True`, `check=True`.

- **Argumentos:** só o caminho do `nsdchat`. Quando `ip`, `user` e `password` estão preenchidos e o
  `ip` não é `localhost` nem `127.0.0.1` (comparação exata, com diferença de maiúsculas), entram mais
  dois: `-s` e `awsock://{user}:{password}@{ip}`. A senha vai crua, sem escape.
- **Encoding:** o que o Python escolhia para o legado, que não declarava nenhum: o do sistema
  (`locale.getencoding()`, a página ANSI no Windows) ou UTF-8 quando o Python está em modo UTF-8
  (`PYTHONUTF8=1` ou `-X utf8`). O app novo declara esse mesmo encoding. No Windows o modo texto troca
  cada `\n` por `\r\n` no caminho, nos dois apps.
- **Sem limite de tempo:** se o `nsdchat` travar, o lote trava.
- **Resultado:** código de saída 0 → `(True, stdout)`. Código diferente de 0 → `(False, stderr ou
  stdout)`. Qualquer outra exceção (executável não encontrado, texto que não cabe no encoding) →
  `(False, texto da exceção)`.
- **Única diferença em relação ao legado:** no Windows o processo é criado com `CREATE_NO_WINDOW`, para
  não piscar uma janela de console a cada lote. Não muda argumentos nem bytes.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.transport.local.LOCAL_HOSTS` | `('localhost', '127.0.0.1')` | endereços que dispensam o `-s awsock` |

O `nsdchat` local é procurado quando o cliente é criado (em todo cliente, inclusive por SSH e em
simulação), nesta ordem, e o primeiro caminho que existir é usado:

1. `nsdchat_path` do `config.ini`;
2. variável de ambiente `NSDCHAT_PATH`;
3. no Windows, os caminhos padrão:

<!-- lista: p5.transport.detect.WINDOWS_PATHS -->
```text
C:\Program Files\ARCHIWARE\Data_Lifecycle_Management_Suite\bin\nsdchat.exe
C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe
C:\Program Files\ARCHIWARE\P5\bin\nsdchat-64.exe
```

   fora do Windows:

<!-- lista: p5.transport.detect.UNIX_PATHS -->
```text
/usr/local/aw/bin/nsdchat
/usr/local/bin/nsdchat
```

4. se nenhum existir, o nome `nsdchat` puro (o sistema procura no PATH), com um aviso no log.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.transport.detect.ENV_VAR` | `'NSDCHAT_PATH'` | variável de ambiente consultada |
| `p5.transport.detect.FALLBACK` | `'nsdchat'` | usado quando nenhum caminho existe |

### Modo SSH

O app abre uma conexão SSH com o servidor (biblioteca paramiko) e executa o `nsdchat` de lá
(`lto_writer.py:225-357`). A conexão é **reaproveitada** entre os lotes do mesmo cliente.

**Conexão** (na primeira vez, ou quando a conexão guardada não está mais ativa):

1. Servidor: `ssh_host`, senão `ip`, senão o padrão. Porta: `ssh_port`, senão 22. Usuário: `ssh_user`,
   senão `user`, senão o padrão. Senha: `ssh_password`, senão `password`, senão vazia.
2. A chave do servidor é aceita sem conferência (`AutoAddPolicy`).
3. Se `ssh_key_path` aponta para um arquivo que existe, a chave privada é lida tentando os tipos na
   ordem da tabela abaixo, com a senha como frase da chave. O primeiro que ler vale. Se nenhum ler, o
   lote falha com "Não foi possível carregar a chave privada de …". Um tipo que a versão instalada do
   paramiko não tem mais é pulado (no legado ele derrubava a autenticação por chave).
4. `connect(hostname, port, username, password, pkey, timeout=15)`.
5. Verificação de root: se o usuário se chama `root`, a sessão é root. Senão o app executa `id -u` no
   servidor (sem limite de tempo) e a sessão é root quando a resposta é `0`. Isso acontece **a cada
   conexão nova** e serve só para o estado e o log.
6. `ssh_use_sudo = true` gera uma linha de log (só quando a sessão não é root) e mais nada: **o `sudo`
   nunca é usado**.

**Envio de um lote:**

1. Comando remoto: o valor de `ssh_nsdchat_path`. Quando `user` e `password` do P5 estão preenchidos e
   `ssh_use_awsock` está ligado, acrescenta ` -s awsock://{user}:{password}@127.0.0.1`.
2. `exec_command(comando, timeout=30)`; o stdin é escrito e descarregado; o limite de 30 s é aplicado
   aos canais de stdout e stderr.
3. O stdout é lido inteiro, depois o stderr, depois o código de saída. Os dois são decodificados em
   UTF-8, com troca do que for inválido.
4. Código de saída 0 → `(True, stdout)`. Diferente de 0 → `(False, stderr, ou stdout se o stderr vier
   vazio)`, os dois sem os espaços das pontas; a conexão **não** é fechada.
5. Qualquer exceção (queda, tempo esgotado, falha de autenticação) → a conexão é fechada, o estado
   volta a "Desconectado" e o resultado é `(False, "Erro SSH: <texto da exceção>")`. O lote seguinte
   reconecta.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.transport.ssh.DEFAULT_HOST` | `'192.168.1.11'` | servidor quando `ssh_host` e `ip` estão vazios |
| `p5.transport.ssh.DEFAULT_PORT` | `22` | porta quando `ssh_port` está vazia |
| `p5.transport.ssh.DEFAULT_USER` | `'administrador'` | usuário quando `ssh_user` e `user` estão vazios |
| `p5.transport.ssh.DEFAULT_NSDCHAT` | `'/usr/local/aw/bin/nsdchat'` | `nsdchat` remoto quando a chave `ssh_nsdchat_path` não existe |
| `p5.transport.ssh.KEY_CLASSES` | `('RSAKey', 'Ed25519Key', 'ECDSAKey', 'DSSKey')` | ordem de tentativa dos tipos de chave |
| `p5.transport.ssh.CONNECT_TIMEOUT` | `15` | segundos para conectar |
| `p5.transport.ssh.EXEC_TIMEOUT` | `30` | segundos por lote (abrir o canal e cada leitura) |
| `p5.transport.ssh.ROOT_CHECK_COMMAND` | `'id -u'` | comando da verificação de root |
| `p5.journal.LOOPBACK` | `'127.0.0.1'` | servidor do `awsock` quando o `nsdchat` roda no próprio servidor |

### O endereço `awsock`

O app envia `awsock://usuário:senha@servidor`: duas barras, sem porta e sem identificador de sessão. O
manual do P5 documenta outro formato (`cli.pdf`, p. 6): `awsock:/<user>:<passwd>:<session>@<host>:<port>`,
com uma barra e a porta obrigatória. O formato do legado está em produção e foi mantido byte a byte
(pendência [PEND-06](pendencias.md#pend-06)).

### Limpeza da resposta

Quando o lote dá certo, a resposta passa por uma limpeza antes de ser interpretada
(`lto_writer.py:186-195`):

1. cada linha perde os espaços das pontas;
2. linha que é só `%` (o prompt do `nsdchat`) é descartada;
3. linha que começa com `%` perde esse primeiro `%` e os espaços seguintes (uma vez só: `%% 123` vira
   `% 123`);
4. as linhas são juntadas de novo e o resultado perde os espaços das pontas.

Linhas em branco no meio continuam lá. Quando o lote falha, o texto do erro não é limpo.

### Rastreador

Depois de cada lote, o rastreador (`P5Tracker`, lido pelo Monitor P5) guarda os comandos, a hora, a
resposta já limpa, "Sucesso" ou "Erro", e põe o registro no topo do histórico.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.tracker.HISTORY_LIMIT` | `30` | registros guardados no histórico |
| `p5.tracker.IDLE_ACTION` | `'Ocioso (Aguardando tarefas)'` | ação inicial |
| `p5.tracker.INITIAL_STATUS` | `'OK'` | status antes do primeiro lote |

No app novo o rastreador é um objeto com trava, não mais um estado global. O fluxo e a varredura
precisam receber **o mesmo** rastreador para o Monitor P5 ver os dois, como no legado.

## Operações

### Conexão

Pergunta o endereço do servidor (`lto_writer.py:387-416`).

<!-- tcl: connection_commands() -->
```tcl
set addr ""; catch {set addr [srvinfo address]}
catch {puts $addr}
set addr
```

- O `puts` falha no `nsdchat` (o interpretador não tem canal de saída); está protegido por `catch` e
  não atrapalha. O valor útil é o eco do último comando, `set addr`.
- **Interpretação:** o lote deu certo e a resposta limpa não é vazia → **conectado**. O conteúdo não é
  conferido: uma mensagem de erro do Tcl também vale como conexão (pendência
  [PEND-19](pendencias.md#pend-19)).
- O endereço mostrado no log é a última linha que não começa com `set `, `catch ` ou `if `, não é
  `exit` e não contém `can not find channel`. Se nenhuma servir, é a última linha. Ele serve só para o
  log.
- **O que decide:** falso → o fluxo não segue. Com o agendador ligado (e sem `--ignore-schedule`),
  espera 300 s e tenta de novo (evento `WAITING_SCHEDULE` com `connection_error`); sem o agendador, ou
  com `--ignore-schedule`, encerra com `FINISHED` de status `critical_error`. Em simulação, a falha
  vira só um aviso.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.tcl.parsers.ECHO_PREFIXES` | `('set ', 'catch ', 'if ')` | começo de linha que não é endereço |
| `p5.tcl.parsers.NO_CHANNEL` | `'can not find channel'` | trecho que desqualifica a linha |
| `archive.endings.RETRY_SECONDS` | `300` | espera antes de tentar de novo, com o agendador ligado |

### Espaço em fita

Consulta o pool do plano e os tamanhos dele (`lto_writer.py:418-501`). Exemplo com o plano `10002`:

<!-- tcl: tape_space_commands("10002") -->
```tcl
set plan 10002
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

**Interpretação.** O app pega a **última linha útil** da resposta (não vazia e que não começa com `%`)
e a separa por espaços:

| Campo | De onde vem | Sem o campo |
|---|---|---|
| nome do pool | 1º pedaço (ignorado se for `<empty>` ou `""`) | vazio |
| habilitado | 2º pedaço | `1` |
| tipo de mídia | 3º pedaço | vazio |
| uso | 4º pedaço | vazio |
| tamanho total (KB) | penúltimo pedaço, só quando há 6 pedaços ou mais | 0 |
| tamanho usado (KB) | último pedaço, só quando há 6 pedaços ou mais | 0 |

A separação por espaços é frágil: nome de pool com espaço ou lista de volumes vazia deslocam os campos
(pendência [PEND-20](pendencias.md#pend-20)).

**O que decide** (primeira regra que casar):

| Situação | Resultado | Mensagem devolvida |
|---|---|---|
| o lote falhou | **aprova** | `Pool delegado ao gerenciador do P5 (Aviso de consulta: <80 primeiros caracteres do erro>).` (com o erro vazio, o texto é `sem detalhes`) |
| sem nome de pool | **aprova** | `Plano <plano> ativo com alocação dinâmica de mídia/fita pelo P5.` |
| habilitado é `0` | reprova | `O pool '<pool>' está desabilitado no P5.` |
| total maior que 0 e livre menor que o necessário | reprova | `Espaço insuficiente no pool '<pool>'. Livre: X GB, Necessário: Y GB` |
| total maior que 0 e espaço suficiente | aprova | `Espaço verificado com sucesso no pool '<pool>'. Livre: X GB` |
| total igual a 0 | **aprova** | `Espaço verificado com sucesso no pool '<pool>'. Mídia LTO sob demanda.` |

O espaço livre é `(total − usado) × 1024` bytes. Quando não consegue consultar, a checagem aprova
(pendência [PEND-07](pendencias.md#pend-07)). Reprovação marca o item como `Erro` na planilha.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.tcl.parsers.EMPTY_POOL_NAMES` | `('<empty>', '""')` | nomes que contam como "sem pool" |

### Submissão

Cria a seleção de arquivamento, inclui a pasta e submete (`lto_writer.py:503-552`). Exemplo com o plano
`10002`, o cliente `localhost` e uma pasta com espaço no nome:

<!-- tcl: archive_commands("10002", "localhost", "/Volumes/acervo/01 CLIENTE/250101_PROJETO") -->
```tcl
set client localhost
set plan 10002
set src {/Volumes/acervo/01 CLIENTE/250101_PROJETO}
set sel [ArchiveSelection create $client $plan]
catch {ArchiveSelection $sel level full}
ArchiveSelection $sel addentry $src
catch {ArchiveSelection $sel entries}
catch {ArchiveSelection $sel describe {CLI - 250101_PROJETO}}
set job [ArchiveSelection $sel submit 1]
catch {puts $job}
set job
```

- **Ordem fixa:** `create` → `level full` → `addentry` → `entries` → `describe` → `submit 1`.
- **Quoting:** o caminho vai entre chaves, sem nenhum escape; o cliente e o plano vão sem chaves. O
  título do job é `CLI - ` mais o nome da pasta (a última parte do caminho, sem a barra final).
- O caminho não é normalizado (acentos seguem como vieram) e `{` ou `}` dentro dele **não** são
  escapados, ao contrário do que a varredura faz (pendência [PEND-22](pendencias.md#pend-22)).
- O resultado de `addentry` e de `entries` não é conferido.

**Interpretação do Job ID.** O app pega as linhas úteis da resposta (não vazias, que não começam com `%`):

1. se a **última** linha é só dígitos, ela é o Job ID;
2. senão, procura de trás para frente a primeira linha que tenha um número de 4 a 8 dígitos isolado
   (`\b(\d{4,8})\b`) e usa esse número. É o **Job ID deduzido**: ele pode ser um número do caminho, como
   `2024` (pendência [PEND-02](pendencias.md#pend-02)). O app novo registra um aviso
   (`P5-SUBMIT-JOBID-FALLBACK`), marca `P5Client.last_job_id_inferred` e leva `job_id_inferred` no
   evento `JOB_SUBMITTED`;
3. se nenhuma linha tiver esse número, a submissão falhou: `O Job não pôde ser iniciado. Detalhes: …`.

Se o lote em si falhar, o retorno é `Falha na comunicação com o nsdchat: …`.

**O que decide:** falha → item `Erro`. Sucesso → evento `JOB_SUBMITTED`, o Job ID é gravado na planilha
e começa o monitoramento.

### Monitoramento

Consulta o job a cada 5 s até ele chegar a um estado final (`lto_writer.py:554-752`). Exemplo com o job
`48211`:

<!-- tcl: monitor_commands("48211") -->
```tcl
set st "waiting"; catch {set st [Job 48211 status]}
set kb 0; catch {set kb [Job 48211 totalkbytes]}
set fl 0; catch {set fl [Job 48211 totalfiles]}
set rep ""; catch {set rep [Job 48211 report]}
format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\n" " "} $rep]
```

A última linha devolve tudo de uma vez, sem `puts`: `P5_MON|<status>|<KB gravados>|<arquivos>|<report>`,
com as quebras de linha do report trocadas por espaço.

**Leitura da resposta**, a cada consulta:

1. Procura a **primeira** linha que começa com `P5_MON|` (depois de tirar um `%` da frente) e a divide
   em até 5 campos. Status em minúsculas; KB e arquivos como inteiro (o que não for número vale 0); o
   resto é o report.
2. Se o status ficou `unknown`, `waiting` ou vazio (inclusive quando não há linha `P5_MON|`), procura
   a primeira linha que seja exatamente uma das palavras de status conhecidas e a usa; e o report passa
   a ser **a resposta inteira**.
3. **Velocidade (MB/s):** primeiro, um texto como `198.38 MB/sec` em qualquer ponto da resposta (aceita
   KB, MB e GB, `/s` ou `/sec`, vírgula decimal). Sem isso e com KB maior que 0: a variação de KB desde
   a consulta anterior dividida pelo tempo; sem isso, a média desde o início.
4. **Bytes gravados:** KB × 1024. Com KB igual a 0, um volume escrito no report, como `151.34 GB`
   (TB, GB ou MB, nunca uma velocidade).
5. **Percentual:** bytes gravados ÷ total, com teto de 99. Se o report trouxer `NN%` ou
   `percent done: NN`, vale o maior dos dois (pode passar de 100). Status `completed` ou `finished`
   força 100.
6. **Tempo restante:** bytes que faltam ÷ velocidade; sem velocidade, pela proporção do percentual; sem
   os dois, a duração estimada pela configuração (`LTO_WRITE_SPEED_MB` e `LTO_FILE_OVERHEAD`) menos o
   tempo decorrido.
7. O progresso é entregue ao fluxo (evento `JOB_PROGRESS` com `job_id`, `status`, `pct`, `elapsed`,
   `eta`, `speed`) e depois ao rastreador.

**O que cada status decide** (vale a primeira linha da tabela que casar; por isso um `unknown` com a
palavra `stream` na resposta conta como "na fila" e zera o contador):

| Status | O que acontece |
|---|---|
| `completed`, `finished` | sai do laço e consulta a conclusão |
| `canceled`, `terminated`, `stopped` | sai do laço (com aviso no log) e consulta a conclusão |
| `running`, `started` | zera o contador de `unknown`; registra o progresso quando o tempo decorrido, em segundos inteiros, dividido por 15 dá resto menor que 5 (cerca de uma linha a cada 15 s); espera 5 s |
| `waiting`, `pending`, `scheduled`, `queued`, `hold`, ou report com a palavra `stream` | zera o contador de `unknown`; registra "na fila / aguardando fita"; espera 5 s |
| `unknown` | soma 1 ao contador; até 36 seguidas, espera 5 s; **na 37ª** devolve `(False, "Estado não identificado")` |
| qualquer outro texto | espera 5 s e consulta de novo, **sem limite** |
| o lote falhou | registra um aviso, espera 5 s e consulta de novo, **sem limite** (o contador de `unknown` não muda) |

- `stopped` é tratado como final, embora o manual diga que é um estado intermediário (pendência
  [PEND-04](pendencias.md#pend-04)). O laço não tem limite quando o status vem vazio, desconhecido ou a
  consulta falha (pendência [PEND-05](pendencias.md#pend-05)).
- O monitor **não é interrompível**: nem o fim da janela do agendador nem o pedido de parada cortam um
  job em andamento. O app nunca envia `Job cancel` nem `Job stop`.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.tcl.scripts.MONITOR_PREFIX` | `'P5_MON\|'` | começo da linha de telemetria |
| `p5.ops.monitor.POLL_SECONDS` | `5` | espera entre consultas |
| `p5.ops.monitor.MAX_UNKNOWN_RETRIES` | `36` | consultas `unknown` seguidas toleradas |
| `p5.ops.monitor.LOG_EVERY_SECONDS` | `15` | período do registro de progresso |
| `p5.ops.monitor.LOG_WINDOW_SECONDS` | `5` | janela, dentro do período, em que o registro sai |
| `p5.ops.monitor.REPORT_SAMPLE` | `120` | caracteres do report que vão para o log |
| `p5.ops.monitor.DONE_STATUSES` | `('completed', 'finished')` | fim normal |
| `p5.ops.monitor.STOPPED_STATUSES` | `('canceled', 'terminated', 'stopped')` | fim por parada |
| `p5.ops.monitor.RUNNING_STATUSES` | `('running', 'started')` | gravando |
| `p5.ops.monitor.WAITING_STATUSES` | `('waiting', 'pending', 'scheduled', 'queued', 'hold')` | na fila |
| `p5.tcl.parsers.STATUS_WORDS` | `('running', 'completed', 'finished', 'started', 'stopped', 'canceled', 'terminated', 'waiting', 'scheduled', 'pending')` | palavras aceitas como status solto |
| `p5.tcl.parsers.FALLBACK_STATUSES` | `('unknown', 'waiting', '')` | status que disparam a procura pela palavra solta |

### Conclusão

Depois do laço, pergunta o código de conclusão do job (`lto_writer.py:754-780`):

<!-- tcl: completion_commands("48211") -->
```tcl
Job 48211 completion
```

O código é a **última linha útil** da resposta, em minúsculas. Sem linha útil, vale `unknown`.

| Código | Resultado | Texto gravado na planilha | Estado do job |
|---|---|---|---|
| `success` | sucesso | `Concluido` | Concluído |
| `warning` | sucesso | `Concluido com Alerta` | Concluído |
| `exception`, `failure` | erro | `Erro` | Erro |
| qualquer outro, ou o lote falhou | erro | `Estado não identificado` | Erro |

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.ops.completion.STATUS_OK` | `'Concluido'` | texto de sucesso |
| `p5.ops.completion.STATUS_WARNING` | `'Concluido com Alerta'` | texto de sucesso com alerta |
| `p5.ops.completion.STATUS_ERROR` | `'Erro'` | texto de falha |
| `p5.ops.completion.STATUS_UNKNOWN` | `'Estado não identificado'` | texto quando não dá para saber |
| `p5.ops.completion.FAILURE_CODES` | `('exception', 'failure')` | códigos de falha |

O app não chama `geterror`, `Job protocol` nem `Job xmlticket` (pendência
[PEND-08](pendencias.md#pend-08)).

### Catálogo da varredura

A varredura pergunta ao P5, em **um único lote**, se cada pasta já está no catálogo
(`scanner.py:213-384`). O primeiro comando define uma proc Tcl; depois vem uma chamada por pasta.

A proc é enviada em **uma linha só**. Abaixo ela aparece partida para leitura; juntando as linhas na
ordem, sem nada entre elas, tem-se exatamente o comando enviado:

<!-- tcl-concat: CHECK_ENTRY_PROC -->
```tcl
proc check_entry {orig_p job_id} {
 set h "";
 catch {set h [ArchiveEntry handle localhost $orig_p "Default Archive"]};
 if {$h eq "" && ![string match "*/" $orig_p]} {
   catch {set h [ArchiveEntry handle localhost "$orig_p/" "Default Archive"]};
 };
 if {$h eq ""} {
   catch {set h [ArchiveEntry handle localhost $orig_p "Default-Archive"]};
 };
 set st ""; set vol ""; set btime ""; set sz 0;
 if {$h ne ""} {
   set st "indexed";
   catch {set vol [ArchiveEntry $h volume]};
   catch {set btime [ArchiveEntry $h btime]};
   catch {
     set direct_sz [ArchiveEntry $h size];
     if {$direct_sz ne ""} {
       set fsz [lindex $direct_sz 0];
       if {$fsz ne "" && $fsz > 0} { set sz $fsz };
     };
   };
 };
 if {$sz == 0 && $job_id ne ""} {
   catch {
     set j_kb [Job $job_id totalkbytes];
     if {$j_kb ne "" && $j_kb > 0} {
       set sz [expr {wide($j_kb) * 1024}];
       if {$st eq ""} { set st "indexed" };
     };
   };
 };
 if {$st ne "" && $st ne "unknown"} {
   catch {puts "RESULT|$orig_p|$st|$vol|$btime|$sz"};
   return "RESULT|$orig_p|$st|$vol|$btime|$sz";
 } else {
   catch {puts "RESULT|$orig_p|unknown|||0"};
   return "RESULT|$orig_p|unknown|||0";
 };
}
```

Depois da proc, uma chamada por pasta. Exemplo com duas pastas; a primeira tem o Job ID `(Manual) 11267`
na planilha e a segunda tem chaves no nome:

<!-- tcl-tail: catalog_commands(["/Volumes/acervo/01_CLIENTE/250101_PROJETO", "/Volumes/acervo/02 OUTRO/250202_{B}"], {"/Volumes/acervo/01_CLIENTE/250101_PROJETO": "(Manual) 11267"}) -->
```tcl
check_entry {/Volumes/acervo/01_CLIENTE/250101_PROJETO} {11267}
check_entry {/Volumes/acervo/02 OUTRO/250202_\{B\}} {}
```

- **Quoting:** o caminho vai entre chaves e, aqui, `{` e `}` dentro dele ganham uma barra invertida
  antes (`\{`, `\}`), como mostra a segunda linha do exemplo.
- **Job ID:** vem da planilha (coluna C da linha que casou com a pasta) e só os dígitos são enviados.
  `11267.0` vira `112670` (pendência [PEND-14](pendencias.md#pend-14)).
- **O que a proc faz:** pede o identificador da pasta (`ArchiveEntry handle`) no índice `Default Archive`
  (com espaço), depois com `/` no fim, depois no índice `Default-Archive`. **Se obtém um identificador,
  marca `indexed`**, sem consultar `ArchiveEntry <h> status`. O manual diz que o identificador é só um
  texto formatado e não prova nada (`cli.pdf`, p. 78). Esta é a pendência mais grave:
  [PEND-01](pendencias.md#pend-01). Depois lê fita, data e tamanho; sem tamanho e com Job ID, usa
  `Job <id> totalkbytes` × 1024 e marca `indexed` só por isso.
- O cliente é sempre `localhost` e os nomes dos índices são fixos, mesmo quando `p5_client` muda.

**Leitura da resposta.** Para cada linha não vazia (sem o `%` da frente):

- a linha começa com `RESULT|` e tem 3 campos ou mais: `RESULT|caminho|status|fitas|data|tamanho`. O
  registro do caminho passa a ser: `indexed` (verdadeiro só quando o status é `indexed`), `status`,
  `volumes` (as fitas separadas por espaço, só quando indexado), `btime`, `size`, `error` vazio;
- status `error`: o registro fica com `status` `error` e o 4º campo vira a mensagem (a proc atual nunca
  devolve isso);
- `RESULT|` com menos de 3 campos: ignorada;
- qualquer outra linha: só registrada no log (`P5 saída nsdchat: …`).

Caminho repetido: vale a última linha. Caminho que não foi pedido também entra no resultado. Pasta sem
linha na resposta fica como "não encontrada".

**O que decide:**

- o lote falhou → todas as pastas ficam "não encontradas" com o texto do erro, e a tabela mostra
  `Erro P5: ` mais os 25 primeiros caracteres;
- pasta `indexed` → aparece como `Logado` (com as fitas) e **não** é pré-selecionada para a planilha;
- pasta não encontrada → depende da planilha: com status `Concluido`, `Concluído` ou `Logado` lá, conta
  como arquivada; senão aparece como `Não Logado` e é pré-selecionada.

Por SSH, o lote inteiro tem os mesmos 30 s de limite por leitura.

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.tcl.scripts.RESULT_PREFIX` | `'RESULT\|'` | começo da linha de resultado |
| `p5.tcl.catalog.DEFAULT_ERROR` | `'Erro no P5'` | mensagem quando a linha de erro vem sem o 4º campo |

## Estados

O cliente mantém dois estados. Eles aparecem no log e na tela; **nenhuma decisão depende deles**, como
no legado. Cada troca é registrada (`SSH-STATE` e `P5-STATE-JOB`).

**Conexão SSH** (`SSHState`):

| Estado | Texto | Quando |
|---|---|---|
| `p5.states.SSHState.DISCONNECTED.value` | `'Desconectado'` | início; depois de `close()`; depois de qualquer exceção em um lote; quando a chave privada não pôde ser lida; quando a conexão guardada caiu |
| `p5.states.SSHState.CONNECTING.value` | `'Conectando'` | do começo da conexão até a verificação de root |
| `p5.states.SSHState.CONNECTED_USER.value` | `'Conectado (Usuário Comum)'` | conectado e a sessão não é root |
| `p5.states.SSHState.CONNECTED_ROOT.value` | `'Conectado (ROOT)'` | conectado como `root` ou com `id -u` igual a `0` |

No modo local e em simulação o estado fica sempre "Desconectado". O fluxo registra o estado depois da
verificação de conexão (`Máquina de Estado SSH: …`).

**Etapa da gravação** (`LTOJobState`):

| Estado | Texto | Quando |
|---|---|---|
| `p5.states.LTOJobState.IDLE.value` | `'Ocioso'` | cliente recém-criado |
| `p5.states.LTOJobState.CHECKING_CONNECTION.value` | `'Verificando Conexão P5'` | ao entrar em `check_connection` |
| `p5.states.LTOJobState.CHECKING_SPACE.value` | `'Verificando Espaço em Fita'` | ao entrar em `check_tape_space` |
| `p5.states.LTOJobState.SUBMITTING.value` | `'Submetendo Gravação'` | ao entrar em `archive_folder` |
| `p5.states.LTOJobState.MONITORING.value` | `'Monitorando Gravação'` | ao entrar em `monitor_job` |
| `p5.states.LTOJobState.COMPLETED.value` | `'Concluído'` | conclusão `success` ou `warning`; fim da gravação simulada |
| `p5.states.LTOJobState.ERROR.value` | `'Erro'` | 37ª consulta `unknown`; falha ao consultar a conclusão; conclusão `exception`, `failure` ou não identificada |

O estado nunca volta a "Ocioso": o cliente vive só um ciclo.

## Conversão de caminho

A planilha e a varredura trazem caminhos de Windows (`Y:\…`). Antes de ir ao P5, o caminho é convertido
para o volume do servidor (`lto_writer.py:372-385`):

1. toda `\` vira `/`;
2. se o caminho começa com uma letra (de A a Z, sem acento) e dois-pontos, esse começo é trocado pelo
   valor de `volume` do `config.ini`, sem as barras finais dele;
3. sem letra de unidade, o caminho fica como está (só com as barras trocadas).

Nada mais muda: acentos, espaços e maiúsculas seguem como vieram, e a barra final é mantida.

Exemplos com `volume = /Volumes/acervo`:

<!-- conversao: /Volumes/acervo -->
| Caminho de entrada | Caminho enviado ao P5 |
|---|---|
| `Y:\01_CLIENTE\250101_PROJETO` | `/Volumes/acervo/01_CLIENTE/250101_PROJETO` |
| `y:/01_CLIENTE/250101_PROJETO/` | `/Volumes/acervo/01_CLIENTE/250101_PROJETO/` |
| `Y:\Ação\250101 É` | `/Volumes/acervo/Ação/250101 É` |
| `Y:` | `/Volumes/acervo` |
| `Y:01_CLIENTE\x` | `/Volumes/acervo01_CLIENTE/x` |
| `\\servidor\pasta\x` | `//servidor/pasta/x` |
| `/Volumes/outro/x` | `/Volumes/outro/x` |

A linha `Y:01_CLIENTE\x` mostra um caso preservado: sem barra depois dos dois-pontos, o caminho sai
colado ao volume (pendência [PEND-39](pendencias.md#pend-39)).

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.pathmap.DEFAULT_VOLUME` | `'/Volumes/volume_ocf'` | volume quando a chave `volume` não existe |

O `path_map` do app novo (chaves `path_map_<letra>`) **não** entra nesta conversão: ele serve só para o
app achar a pasta no disco quando roda fora do Windows.

## Modo simulação

Com `dry_run` ligado, **nenhum lote é enviado** e nada é conectado. Cada operação responde assim:

| Operação | O que devolve | Observação |
|---|---|---|
| qualquer lote (`run_commands`) | `(True, "Mock output for dry run")` | o rastreador registra o lote como sucesso e põe `[Simulação] ` na frente da ação atual (o prefixo se acumula a cada lote) |
| conexão | verdadeiro | registra `Conectividade com o servidor P5: OK (Simulado)` |
| espaço em fita | `(True, "Fita online e espaço suficiente (Simulado).")` | |
| submissão | `(True, "99999")` | o Job ID simulado é sempre `99999` |
| monitoramento | `(True, "Concluido")` | 11 passos, de 0 % a 100 % de 10 em 10, com 0,5 s depois de cada um; a velocidade informada é a da configuração, e 0 no primeiro e no último passo; o rastreador não é atualizado |
| catálogo da varredura | pasta "indexada" quando o caminho contém `cliente_b` ou `concluido` | fita, data e tamanho fixos (tabela abaixo) |

| Valor | Conteúdo | O que é |
|---|---|---|
| `p5.client.MOCK_OUTPUT` | `'Mock output for dry run'` | resposta de todo lote simulado |
| `p5.ops.tape_space.SIMULATED_OK` | `'Fita online e espaço suficiente (Simulado).'` | resposta da checagem de fita |
| `p5.ops.submit.MOCK_JOB_ID` | `'99999'` | Job ID simulado |
| `p5.ops.monitor.SIMULATION_STEP_SECONDS` | `0.5` | espera entre os passos da gravação simulada |
| `scanner.catalog.MOCK_MARKERS` | `('cliente_b', 'concluido')` | trechos do caminho que simulam "já arquivado" |
| `scanner.catalog.MOCK_VOLUME` | `'LTO_MOCK_001'` | fita simulada |
| `scanner.catalog.MOCK_BTIME` | `'1758500000'` | data simulada (segundos Posix) |
| `scanner.catalog.MOCK_SIZE` | `'140660178944'` | tamanho simulado, em bytes |

Atenção a dois casos preservados:

- `--sheet` (simulação que escreve na planilha) grava `Concluido` e o job `99999` **de verdade** nas
  linhas (pendência [PEND-18](pendencias.md#pend-18));
- a varredura pela linha de comando (`--scan`) cria o cliente P5 sempre em simulação, mesmo sem
  `--dryrun` (pendência [PEND-09](pendencias.md#pend-09)).

## Onde ver a conversa

- `logs/p5-transcricao.log`: cada lote enviado e a resposta crua, com a senha mascarada (formato em
  [`plano-de-log.md`](plano-de-log.md#transcrição-do-p5)).
- Monitor P5 (com `debug = true`): últimos comandos, última resposta e histórico.
- `ingest.log`: as mesmas linhas que o legado gravava, mais as decisões de leitura (qual linha virou
  Job ID e por quê; de onde vieram velocidade, percentual e tempo restante).
