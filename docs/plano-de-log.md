# Plano de log

Este documento descreve o log do Storio-Archiver como ele está no código: para onde cada registro vai,
em que formato, em que nível, como mudar a verbosidade e quanto espaço isso ocupa. O contrato das
funções está em [`arquitetura.md`](arquitetura.md) (seção `logs/`).

O teste `tests/arquitetura/test_codigos_de_log.py` mantém este documento em dia: ele confere a regex da
linha, os exemplos, os campos do JSONL, os níveis padrão e a tabela com todos os códigos.

## Resumo

- O `ingest.log` continua com o **mesmo formato de linha** do Bufalos Archiver, e em DEBUG (o padrão)
  nunca tem menos conteúdo do que o legado gravava: toda mensagem do legado foi mantida com o mesmo
  texto, o mesmo detalhe e o mesmo nível.
- O que é novo sai em DEBUG ou TRACE, sempre com um **código estável** (ex.: `P5-MON-CYCLE`): início,
  fim e duração de cada etapa, cada decisão de leitura de resposta, cada troca de estado e cada chamada
  externa.
- Há dois arquivos a mais: `logs/storio-archiver.jsonl` (os mesmos registros, com todos os campos) e
  `logs/p5-transcricao.log` (cada lote enviado ao `nsdchat` e a resposta crua).
- Senha nunca vai para nenhum destino. A máscara é aplicada duas vezes: na área que monta a mensagem e
  em um filtro geral antes da fila.
- Quem registra nunca espera o disco: todo registro entra em uma fila e um único gravador escreve.

## Destinos

Os nomes da primeira coluna são os que `LoggingRuntime.set_level` e `LoggingRuntime.levels` usam.

| Destino | Onde | O que recebe | Formato | Nível padrão | Chave no `config.ini` |
|---|---|---|---|---|---|
| `ingest` | `ingest.log`, na pasta de dados | tudo do app (`storio.archiver.*`), menos a transcrição | linha do legado | DEBUG | `log_level_ingest` |
| `jsonl` | `logs/storio-archiver.jsonl` | tudo do app, menos a transcrição, mais as bibliotecas (`paramiko`, `gspread`, `google`, `urllib3`, `uvicorn`) | uma linha JSON por registro | DEBUG | `log_level_jsonl` |
| `transcript` | `logs/p5-transcricao.log` | só o logger `storio.archiver.p5.transcript` | cabeçalho e corpo recuado | DEBUG | `log_level_transcript` |
| `screen` | tela (barramento de eventos, tópico `log`, tipo `LOG_LINE`) | tudo do app, menos a transcrição | a linha do `ingest.log` mais `level`, `code`, `area` e `msg` | DEBUG | não tem (muda só ao vivo) |
| `console` | terminal | tudo do app, menos a transcrição | linha do legado | INFO | não tem (muda só ao vivo) |

- O destino `screen` só existe quando há barramento de eventos (janela e `--server`). O barramento
  guarda as últimas 5.000 linhas de log, em um buffer separado do de estado (o log verboso não expulsa
  os eventos do fluxo).
- O destino `console` só existe quando o app é montado com `console=True` (modo `--server`).
- Na linha de comando (`--cli` e `--scan`), o terminal recebe as mesmas linhas, de INFO para cima, por um
  destino próprio (`app.cli_output.TerminalLogHandler`). Ele escreve na thread de quem registrou, para a
  ordem entre as linhas de log e as de progresso ser a do legado; não passa pela fila e não aparece em
  `LoggingRuntime.levels()`. O texto passa pela mesma máscara de segredos.
- As bibliotecas ficam em WARNING. Elas só descem para DEBUG quando o destino `jsonl` está em TRACE.
- A transcrição nunca aparece no `ingest.log`, na tela nem no terminal.

### Como o registro anda

```
quem registra ─► máscara da área ─► entrada da fila (copia, numera, anexa o contexto)
              ─► filtro geral de segredos ─► fila ─► gravador único ─► cada destino, no seu nível
```

1. O módulo chama `get_logger(area).info(msg, dev, code=..., **campos)`. Não há formatação por `%`.
2. A entrada da fila (`AsyncQueueHandler`) copia o registro, dá a ele um número de sequência (`seq`) e
   anexa o contexto (execução, ciclo, item, job).
3. O filtro geral (`RedactingFilter`) mascara mensagem, detalhe, traceback, contexto e campos.
4. Um único gravador (`SafeQueueListener`) tira da fila e entrega a cada destino cujo nível aceita o
   registro. Falha em um destino não derruba os outros.
5. No encerramento, o que está na fila é gravado antes de os arquivos fecharem (espera de até 10 s).

## Linha do `ingest.log`

Formato, igual ao de `legado/Bufalos/src/logger.py:46-61`:

```text
dd-mm-aaaa - HH-MM-SS -> [NÍVEL] mensagem simples | [DEV: detalhe técnico]
```

- Sem detalhe e sem código, a linha termina na mensagem (não há bloco `[DEV: …]`), como no legado.
- Quando o registro tem código, ele entra **no começo** do bloco: `[DEV: code=P5-SUBMIT-OK | detalhe]`.
  Com código e sem detalhe, o bloco é `[DEV: code=P5-STEP]`. Esta é a única diferença de formato em
  relação ao legado, e só aparece em linhas que têm código.
- Um registro é sempre **uma linha**: quebra de linha dentro da mensagem ou do detalhe vira o texto `\n`.
- O traceback de uma exceção vem nas linhas seguintes, cada uma recuada com 4 espaços. Linha recuada
  nunca casa com a regex abaixo; quem lê o arquivo junta essas linhas ao registro anterior.
- A hora é a hora local do registro, sem milissegundos (os milissegundos e o fuso estão no JSONL).

Regex oficial da primeira linha de cada registro (`logs.formatters.INGEST_LINE_RE`):

<!-- regex-ingest -->
```text
^(?P<date>\d{2}-\d{2}-\d{4}) - (?P<time>\d{2}-\d{2}-\d{2}) -> \[(?P<level>TRACE|DEBUG|INFO|SUCCESS|WARNING|ERROR|CRITICAL)\] (?P<msg>.*?)(?: \| \[DEV: (?:code=(?P<code>[A-Z0-9]+(?:-[A-Z0-9]+)*)(?: \| |(?=\]$)))?(?P<dev>.*)\])?$
```

Grupos: `date`, `time`, `level`, `msg`, `code` (vazio quando não há) e `dev` (vazio quando não há).

Exemplos reais (valores sintéticos). A primeira é uma linha do legado, com o código acrescentado:

<!-- exemplos-ingest -->
```text
28-11-2026 - 21-00-05 -> [INFO] Iniciando fluxo de gravação Planilha -> LTO (Modo: PRODUÇÃO/LIVE) | [DEV: code=FLOW-START | dry_run=False, sheet_write=True, ignore_schedule=False]
28-11-2026 - 21-00-07 -> [SUCCESS] Conectado ao servidor P5 no endereço: 203.0.113.9 | [DEV: code=P5-CONN-OK | raw_output=203.0.113.9]
28-11-2026 - 21-03-10 -> [INFO] Gravando Job 48211: 0% | Velocidade: 180.2 MB/s | Decorrido: 0s | Falta: ~3590s | [DEV: code=P5-MON-RUNNING | report=Default-Archive: writing to volume 10001, 900 MB written, 180.25 MB/sec]
28-11-2026 - 21-03-10 -> [DEBUG] Telemetria do job calculada. | [DEV: code=P5-MON-CYCLE | ciclo=1, status=running, kb=921600, arquivos=12, velocidade=180.250 MB/s (texto do P5), bytes=943718400 (totalkbytes do job), pct=0 (bytes gravados / total (teto 99)), eta=3590s (bytes restantes / velocidade), decorrido=0.0s]
28-11-2026 - 21-03-10 -> [DEBUG] Monitoramento do job (início) | [DEV: code=P5-STEP]
28-11-2026 - 21-03-10 -> [TRACE] Evento do fluxo emitido. | [DEV: code=FLOW-EVENT | type=JOB_PROGRESS, keys=['job_id', 'status', 'pct', 'elapsed', 'eta', 'speed']]
28-11-2026 - 21-03-11 -> [WARNING] Utilitário nsdchat local não foi encontrado em caminhos padrão. | [DEV: code=P5-NSDCHAT-FALLBACK | Fallback usando 'nsdchat' genérico no PATH]
28-11-2026 - 21-03-12 -> [INFO] Linha sem detalhe e sem código, como o legado gravava
```

## Campos do JSONL

Cada linha de `logs/storio-archiver.jsonl` é um objeto JSON estrito (sem `NaN`), em UTF-8, com os
campos nesta ordem:

| Campo | Conteúdo |
|---|---|
| `ts` | hora do registro em ISO 8601, com milissegundos e fuso local (`2026-11-28T21:03:10.212-03:00`) |
| `seq` | número de sequência do registro nesta abertura do app (ordem de chegada à fila) |
| `level` | `TRACE`, `DEBUG`, `INFO`, `SUCCESS`, `WARNING`, `ERROR` ou `CRITICAL` |
| `area` | área que registrou: `p5`, `ssh`, `sheets`, `scanner`, `flow`, `scheduler`, `web`, `config`, `app`; para biblioteca, o nome dela |
| `logger` | nome completo do logger (`storio.archiver.p5`) |
| `module` | módulo de origem (`monitor`) |
| `func` | função de origem (`_log_cycle`) |
| `line` | linha de origem |
| `thread` | nome da thread |
| `code` | código estável do evento; vazio quando não há |
| `msg` | mensagem simples (a do legado, quando houver) |
| `dev` | detalhe técnico (o `complex_msg` do legado) |

Depois deles vêm, quando existem:

- **Contexto** (aberto com `log_context`): `run_id`, `cycle`, `item`, `row`, `path`, `job_id`,
  `ssh_state`, `job_state`. O fluxo abre `run_id`, `cycle`, `item`, `row`, `path` e `job_id`. A
  varredura não abre contexto próprio: quem chama `run_scan` abre o `run_id`.
- **Campos extras** do registro. Os mais comuns: `legacy` (verdadeiro nas linhas que o legado já
  gravava), `phase` (`start`, `end` ou `error`) e `duration_ms` (blocos de duração), `step`, `batch`,
  `transport`, `success`, `exit_code`, `event`, `tick`.
- **Exceção**: `exc_type` (nome da classe) e `exc` (traceback em texto).

Se um campo de contexto tiver o mesmo nome de um campo fixo, ele ganha o prefixo `ctx_`; um campo extra
nessa situação ganha `field_`.

Exemplo:

```json
{"ts": "2026-11-28T21:03:10.212-03:00", "seq": 143, "level": "DEBUG", "area": "p5", "logger": "storio.archiver.p5", "module": "monitor", "func": "_log_cycle", "line": 146, "thread": "fluxo", "code": "P5-MON-CYCLE", "msg": "Telemetria do job calculada.", "dev": "ciclo=1, status=running, kb=921600, ...", "run_id": "7832a43f00b6", "cycle": 1, "item": 1, "row": 2, "path": "Y:\\01_CLIENTE\\250101_PROJETO", "job_id": "48211"}
```

## Transcrição do P5

`logs/p5-transcricao.log` guarda a conversa com o `nsdchat`, um registro por lote. É o arquivo para
comparar com a conversa do legado (ver [`protocolo-p5.md`](protocolo-p5.md)).

```text
2026-11-28T21:03:10.212-03:00 [DEBUG] Lote 5 enviado ao nsdchat (ssh). | code=P5-TRANSCRIPT-BATCH run_id=7832a43f00b6 cycle=1 item=1 row=2 path=Y:\01_CLIENTE\250101_PROJETO job_id=48211 batch=5 transport=ssh commands=5 bytes_in=270 chars_out=203 duration_ms=41.3 exit_code=0 success=true
    destino: /usr/local/aw/bin/nsdchat -s awsock://operador:***@127.0.0.1
    >>> set st "waiting"; catch {set st [Job 48211 status]}
    >>> set kb 0; catch {set kb [Job 48211 totalkbytes]}
    >>> set fl 0; catch {set fl [Job 48211 totalfiles]}
    >>> set rep ""; catch {set rep [Job 48211 report]}
    >>> format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\n" " "} $rep]
    >>> exit
    <<< % running
    <<< % 1843200
    <<< % 24
    <<< % Default-Archive: writing to volume 10001, 1800 MB written, 180.25 MB/sec
    <<< % P5_MON|running|1843200|24|Default-Archive: writing to volume 10001, 1800 MB written, 180.25 MB/sec
    <<< % 
```

- **Cabeçalho:** hora ISO, nível, mensagem e os pares `chave=valor` (código, contexto e campos:
  `batch`, `transport`, `commands`, `bytes_in`, `chars_out`, `duration_ms`, `exit_code`, `success`).
- **Corpo**, recuado com 4 espaços: `destino:` (argumentos do `nsdchat` local ou comando remoto, com a
  senha trocada por `***`); `>>> ` antes de cada linha enviada pelo stdin (inclusive o `exit`); `<<< `
  antes de cada linha da resposta **crua**, antes da limpeza do `%`; `!!! stderr: ` antes de cada linha
  do stderr; `!!! exceção: ` quando o lote terminou em exceção.
- **Monitor:** o lote do monitor se repete a cada 5 s. Ele sai completo na primeira vez e sempre que os
  comandos, o resultado, a resposta ou o erro mudarem. Quando tudo é igual ao ciclo anterior, sai só o
  cabeçalho, com o código `P5-TRANSCRIPT-SAME`.
- **Simulação:** nenhum lote é enviado; sai uma linha por lote, com o código `P5-TRANSCRIPT-SIMULATED`.
- **Senha:** o texto passa pela máscara do cliente P5 (senha do `awsock`) antes de ser registrado e
  pelo filtro geral depois. O que o `nsdchat` devolver também é mascarado.

## Níveis

| Nível | Número | Para quê |
|---|---|---|
| TRACE | 5 | detalhe fino e repetitivo: cada batida do agendador, cada evento do fluxo, cada linha de telemetria interpretada |
| DEBUG | 10 | diagnóstico: duração de etapas, decisões de leitura, trocas de estado, chamadas externas |
| INFO | 20 | andamento normal (as mensagens `info` do legado) |
| SUCCESS | 25 | algo que deu certo (as mensagens `success` do legado) |
| WARNING | 30 | aviso: algo saiu do esperado, mas o app seguiu |
| ERROR | 40 | erro em um item, uma etapa ou uma chamada |
| CRITICAL | 50 | erro que impede o app de continuar |

Os nomes `WARN` e `FATAL` são aceitos como apelidos de `WARNING` e `CRITICAL`.

Regra de nível das mensagens:

- mensagem que o legado gravava mantém o nível do legado;
- mensagem nova sai em DEBUG ou TRACE;
- as exceções são avisos novos que você precisa ver: `P5-SUBMIT-JOBID-FALLBACK` e
  `FLOW-JOBID-INFERRED` (Job ID deduzido), `FLOW-STOPPED` (parada pedida), `SHEETS-AUTH-INTERACTIVE-OFF`
  (navegador desligado no modo servidor), os de configuração (`CONFIG-*`) e os do próprio log (`LOG-*`).

O nível de cada código está na tabela do [catálogo](#catálogo-de-códigos); um teste confere que cada
chamada registra no nível que o catálogo diz.

## Rotação

- Os três arquivos giram **por tamanho**: quando a próxima linha faria o arquivo passar de `log_max_mb`
  (padrão 10; aceita de 1 a 10240).
- Ficam guardadas `log_backups` cópias (padrão 10; no mínimo 1 é usada): `ingest.log.1` é a mais nova e
  `ingest.log.10` a mais antiga. Sem vaga, a mais antiga é descartada.
- Com os padrões, cada destino ocupa no máximo 11 × 10 MB = **110 MB** (330 MB nos três arquivos).
- **Falha de rotação não perde linha nem derruba o app.** O arquivo atual é primeiro movido para
  `ingest.log.rotating` e só então as cópias são empurradas. Se algo falhar (arquivo aberto em outro
  programa, por exemplo), a gravação continua no mesmo arquivo, a próxima tentativa fica para dali a
  60 s e sai um aviso `LOG-ROTATE-FAIL` (um por sequência de falhas).
- Se um arquivo não puder ser gravado, sai um aviso `LOG-WRITE-FAIL` pelos outros destinos (um por
  sequência de falhas). Arquivo apagado ou movido por fora é recriado na linha seguinte.
- O `ingest.log` do legado não girava nunca. Para o legado e o app novo usarem a mesma pasta sem um
  girar o arquivo do outro, use pastas de dados diferentes.

## Como mudar a verbosidade

**No `config.ini`** (vale na próxima abertura; a seção não importa):

```ini
[Log]
log_level_ingest = DEBUG
log_level_jsonl = DEBUG
log_level_transcript = DEBUG
log_max_mb = 10
log_backups = 10
```

- Valores aceitos: `TRACE`, `DEBUG`, `INFO`, `SUCCESS`, `WARNING`, `ERROR`, `CRITICAL` (sem diferenciar
  maiúsculas). Valor inválido usa o padrão; o aviso tem o código `CONFIG-INVALID`.
- Para a garantia "nunca menos conteúdo que o legado" valer, o `ingest.log` precisa ficar em DEBUG ou
  TRACE. Em INFO ele perde as linhas `debug` que o legado gravava.

**Ao vivo**, sem reabrir: `LoggingRuntime.set_level(destino, nível)`, com o destino `ingest`, `jsonl`,
`transcript`, `screen` ou `console`. A troca vale na hora, não é gravada no `config.ini` e fica
registrada com o código `LOG-LEVEL-CHANGED` (destino, nível antes e depois). O que já estava na fila sai
com o nível antigo. A tela Log do marco M2 usa essa função; no M1 ela está disponível só para o código.

**Sugestões:**

| Situação | `ingest` | `jsonl` | `transcript` |
|---|---|---|---|
| Uso normal (padrão) | DEBUG | DEBUG | DEBUG |
| Investigar a conversa com o P5 ou o agendador | DEBUG | TRACE | DEBUG |
| Disco muito pequeno | INFO | INFO | DEBUG |

A chave `debug` do `config.ini` **não** muda nível de log: ela libera a simulação e o Monitor P5.

## Segredos

| O que | Onde é mascarado | Como fica |
|---|---|---|
| Senha do P5 dentro de `awsock://usuário:senha@servidor` | cliente P5 (`p5/journal.py`), varredura, fluxo e filtro geral | `awsock://usuário:***@servidor` |
| Senhas do P5 e do SSH em qualquer texto (4 caracteres ou mais) | fluxo (`archive/flowlog.py`) e filtro geral | `***` |
| `password` e `ssh_password` dentro do `p5_config` registrado pelo fluxo | fluxo | `***`, mesmo com senha curta |
| ID da planilha | planilha (`sheets/masking.py`) e filtro geral | os 4 primeiros caracteres e `***` |
| E-mail da conta de serviço | planilha | `***` |
| Chave privada (bloco `-----BEGIN … PRIVATE KEY-----`) | filtro geral | `[chave privada ***]` |
| Hash da senha web e token local da janela | filtro geral | `***` |

O que é enviado ao P5 **não** é mascarado: os argumentos do `nsdchat` e o comando remoto seguem com a
senha. O retorno dos métodos do cliente P5 e o rastreador (`last_output`, `history`) também ficam crus,
como no legado; quem exibir esses textos precisa mascarar.

## Evento × destino × nível

"Sim" quer dizer que o registro chega ao destino com os níveis padrão. Na coluna `console`, vale o
mesmo para o terminal da linha de comando.

| Evento | Códigos | Nível | `ingest` | `jsonl` | `transcript` | `screen` | `console` |
|---|---|---|---|---|---|---|---|
| Abertura e encerramento do app, configuração lida | `APP-START`, `APP-STOP`, `CONFIG-LOADED` | INFO | sim | sim | não | sim | sim |
| Configuração ausente, inválida ou alterada | `CONFIG-MISSING`, `CONFIG-INVALID`, `CONFIG-CHANGED` | WARNING ou INFO | sim | sim | não | sim | sim |
| Mensagens que o legado gravava em `info` e `success` | `FLOW-*`, `SCHED-*`, `P5-*`, `SSH-*`, `SHEETS-*`, `SCAN-*` | INFO, SUCCESS | sim | sim | não | sim | sim |
| Mensagens que o legado gravava em `warning` e `error` | os mesmos prefixos | WARNING, ERROR | sim | sim | não | sim | sim |
| Mensagens que o legado gravava em `debug` | `P5-LOCAL-RUN`, `SSH-RUN-DIRECT`, `SSH-RUN-SEND`, `SSH-RETURN`, `P5-PATH-CONVERTED`, `P5-PATH-KEPT`, `P5-BATCH-SIMULATED`, `SSH-UID-FAIL`, `SCAN-CATALOG-OUTPUT`, `SCHED-CHECK-ERROR` | DEBUG | sim | sim | não | sim | não |
| Início, fim e duração de etapa | `P5-STEP`, `SHEETS-STEP`, `FLOW-RUN`, `FLOW-CYCLE`, `FLOW-ITEM`, `FLOW-STEP`, `FLOW-CALL`, `SCAN-STEP` | DEBUG | sim | sim | não | sim | não |
| Decisão de leitura de resposta | `P5-CONN-PARSE`, `P5-TAPE-PARSE`, `P5-SUBMIT-PARSE`, `P5-COMPLETION-PARSE`, `P5-MON-CYCLE`, `FLOW-LIVE-STATUS`, `FLOW-ITEM-PARSE`, `SHEETS-COLUMN-RESOLVED` | DEBUG | sim | sim | não | sim | não |
| Decisão de leitura linha a linha | `P5-MON-PARSE`, `SCAN-CATALOG-LINE`, `SCAN-RESOLVE-DECISION`, `SCAN-RECORD` | TRACE | não | não | não | não | não |
| Troca de estado | `SSH-STATE`, `P5-STATE-JOB`, `FLOW-STATE` | DEBUG | sim | sim | não | sim | não |
| Chamada externa (método, duração, resultado) | `P5-BATCH`, `SHEETS-API-OK`, `SHEETS-API-FAIL`, `FLOW-CALL-RESULT`, `SCAN-CATALOG-CALL` | DEBUG | sim | sim | não | sim | não |
| Lote enviado ao `nsdchat` e resposta crua | `P5-TRANSCRIPT-BATCH`, `P5-TRANSCRIPT-SAME`, `P5-TRANSCRIPT-SIMULATED` | DEBUG | não | não | sim | não | não |
| Batida do agendador e evento do fluxo | `SCHED-TICK`, `SCHED-CHECK`, `FLOW-EVENT` | TRACE | não | não | não | não | não |
| Job ID deduzido por regex | `P5-SUBMIT-JOBID-FALLBACK`, `FLOW-JOBID-INFERRED` | WARNING | sim | sim | não | sim | sim |
| Parada pedida | `FLOW-STOPPED` | WARNING | sim | sim | não | sim | sim |
| Linha de comando: modo escolhido, etapas, tabela da varredura | `CLI-MODE`, `CLI-FLOW`, `CLI-FLOW-MODE`, `CLI-FLOW-END`, `CLI-SCAN`, `CLI-SCAN-MODE`, `CLI-SCAN-TABLE`, `CLI-SCAN-AUTO-ADD`, `CLI-END` | DEBUG | sim | sim | não | sim | não |
| Linha de comando: início do fluxo | `CLI-FLOW-START` | INFO | sim | sim | não | sim | sim |
| Linha de comando: Ctrl+C | `CLI-STOP-REQUESTED`, `CLI-INTERRUPTED` | WARNING | sim | sim | não | sim | sim |
| Linha de comando: erro inesperado | `CLI-ERROR`, `CLI-FLOW-CRASH` | ERROR | sim | sim | não | sim | sim |
| Montagem do leitor da planilha, do cliente P5, do fluxo e da varredura | `APP-FACTORIES`, `APP-FACTORY-READER`, `APP-FACTORY-WRITER`, `APP-FACTORY-FLOW`, `APP-FACTORY-SCANNER` | DEBUG | sim | sim | não | sim | não |
| Problema do próprio log | `LOG-ROTATE-FAIL`, `LOG-WRITE-FAIL`, `LOG-SETUP-WARN` | WARNING | sim | sim | não | sim | sim |
| Mudança de nível ao vivo | `LOG-LEVEL-CHANGED` | INFO | sim | sim | não | sim | sim |
| Bibliotecas (`paramiko`, `gspread`, `google`, `urllib3`, `uvicorn`) | sem código | WARNING ou mais | não | sim | não | não | não |
| Exceção com traceback | o código de quem registrou | ERROR | sim (linhas recuadas) | sim (`exc`) | não | sim (`traceback`) | sim |

Os registros em TRACE só chegam a um destino quando o nível dele é baixado para TRACE.

## Volume por hora de gravação

Medido rodando o fluxo inteiro (planilha falsa, cliente P5 real com transporte falso, log real em
arquivo) por uma hora simulada de monitoramento de **um job**: 720 consultas, uma a cada 5 s.

O que entra por consulta de 5 s, além das linhas fixas de cada item (cerca de 170 em DEBUG e 40 em INFO):

| Nível do destino | Por SSH | `nsdchat` local |
|---|---|---|
| INFO | 1 linha a cada 3 consultas (`P5-MON-RUNNING`, a cada 15 s); 1 por consulta se o job está na fila | o mesmo |
| DEBUG | mais 5 linhas: `SSH-RUN-DIRECT`, `SSH-RUN-SEND`, `SSH-RETURN`, `P5-BATCH`, `P5-MON-CYCLE` | mais 3 linhas: `P5-LOCAL-RUN`, `P5-BATCH`, `P5-MON-CYCLE` |
| TRACE | mais 4 linhas: `SSH-REUSE`, `P5-OUTPUT-CLEAN`, `P5-MON-PARSE`, `FLOW-EVENT` | mais 3 linhas: `P5-OUTPUT-CLEAN`, `P5-MON-PARSE`, `FLOW-EVENT` |

Conta: linhas por hora = 720 × linhas por consulta; tamanho = linhas × tamanho médio da linha. O
tamanho médio medido foi de cerca de **200 bytes** por linha no `ingest.log`, **515 bytes** no JSONL e
**950 bytes** por lote completo na transcrição (330 bytes quando sai só o resumo).

Resultado medido, por hora de gravação:

| Situação | Destino | INFO | DEBUG (padrão) | TRACE |
|---|---|---|---|---|
| Gravando, por SSH | `ingest.log` | 280 linhas, 0,06 MB | 4.009 linhas, 0,77 MB | 6.903 linhas, 1,20 MB |
| Gravando, por SSH | JSONL | 280 linhas, 0,14 MB | 4.009 linhas, 1,98 MB | 6.903 linhas, 3,25 MB |
| Gravando, por SSH | transcrição | nada | 724 lotes, 0,65 MB | 724 lotes, 0,65 MB |
| Gravando, `nsdchat` local | `ingest.log` | 277 linhas, 0,06 MB | 2.553 linhas, 0,53 MB | 4.724 linhas, 0,90 MB |
| Gravando, `nsdchat` local | JSONL | 277 linhas, 0,14 MB | 2.553 linhas, 1,32 MB | 4.724 linhas, 2,32 MB |
| Gravando, `nsdchat` local | transcrição | nada | 724 lotes, 0,65 MB | 724 lotes, 0,65 MB |
| Job na fila (resposta igual), por SSH | `ingest.log` | 759 linhas, 0,15 MB | 4.488 linhas, 0,83 MB | 7.382 linhas, 1,25 MB |
| Job na fila (resposta igual), por SSH | JSONL | 759 linhas, 0,37 MB | 4.488 linhas, 2,18 MB | 7.382 linhas, 3,44 MB |
| Job na fila (resposta igual), por SSH | transcrição | nada | 724 lotes, 0,23 MB | 724 lotes, 0,23 MB |

Para comparar: o legado, por SSH, gravava 3 linhas `debug` por consulta mais a linha de progresso a cada
15 s, cerca de 2.400 linhas por hora, sem rotação.

Fora da gravação:

- **Espera do agendador** (fora da janela): em INFO e DEBUG sai uma linha no começo da espera e uma na
  retomada. Em TRACE saem 3 linhas a cada 5 s (`SCHED-CHECK`, `SCHED-TICK`, `FLOW-EVENT`), cerca de
  2.160 linhas por hora: perto de 0,4 MB no `ingest.log` e 1,1 MB no JSONL (estimado pela conta acima).
- **Espera de 5 minutos** entre ciclos: nenhuma linha durante a espera.

Com os padrões (DEBUG, 10 MB por arquivo, 10 cópias), gravando por SSH sem parar:

| Destino | Gira a cada | Guarda cerca de |
|---|---|---|
| `ingest.log` | 13 horas | 143 horas (6 dias) de gravação |
| JSONL | 5 horas | 55 horas (pouco mais de 2 dias) |
| transcrição | 15 horas | 169 horas (7 dias) |

Se você precisa de mais histórico, aumente `log_backups` ou `log_max_mb`. O JSONL é o que enche
primeiro; ele pode ficar em INFO sem afetar o `ingest.log`.

## Catálogo de códigos

Todos os códigos estáveis, somados de `logs/codes.py` e dos `logs/codes_<área>.py`. A tabela é gerada do
catálogo; para regravar: `python -m tests.arquitetura.test_codigos_de_log --gravar`. O nível é o nível
em que o código é registrado (para `FLOW-FINAL-STATUS`, o nível real é SUCCESS quando o job deu certo e
ERROR quando falhou, como no legado). A descrição em inglês de cada código está no próprio catálogo e é
a que a página Log mostra quando o idioma é inglês.

Prefixos: `APP` (app e montagem), `CLI` (linha de comando), `CONFIG` (configuração), `LOG` (o próprio
log), `P5` (conversa com o P5), `SSH` (conexão SSH), `SHEETS` (planilha), `FLOW` (fluxo de gravação),
`SCHED` (agendador), `SCAN` (varredura), `SVC` (serviços do M2: fluxo, varredura, inclusão, exportação,
configurações, importação, HTTPS, Monitor e suporte) e `WEB` (servidor e telas).

Todo código do catálogo é emitido. O `APP-INSTANCE-BUSY` passou a ser registrado no M3 **na instância
viva**: a segunda abertura na mesma pasta de dados não tem log (a trava é conferida antes de o log
existir), então ela abre a viva com `segunda=1` e é a viva que registra (detalhe `cliente=<ip>`); no
`--server` a segunda abertura só sai com `EXIT_BUSY` e nada é registrado. O `SVC-CONFIG-LOG-REVERT` (M3)
registra o nível do log que voltou ao padrão no prazo escolhido. O `WEB-ACTION`, reservado no M0, passou a ser emitido no M2 (toda ação feita na tela).

<!-- catalogo:inicio (gerado de logs/codes.py; não edite à mão) -->
| Código | Nível | O que registra |
|---|---|---|
| `APP-ALIVE` | DEBUG | Sinal de vida do app (a cada 5 minutos). |
| `APP-CLOSE-ASKED` | INFO | Fechar a janela com gravação pediu confirmação. |
| `APP-CLOSE-WITH-FLOW` | WARNING | App encerrado com gravação em andamento. |
| `APP-ERROR` | ERROR | Erro inesperado no app. |
| `APP-FACTORIES` | DEBUG | Fábricas do app montadas. |
| `APP-FACTORY-FLOW` | DEBUG | Dependências do fluxo montadas. |
| `APP-FACTORY-READER` | DEBUG | Leitor da planilha criado. |
| `APP-FACTORY-SCANNER` | DEBUG | Varredura criada. |
| `APP-FACTORY-WRITER` | DEBUG | Cliente P5 criado. |
| `APP-INSTANCE-BUSY` | WARNING | Já existe uma instância aberta para esta pasta de dados. |
| `APP-PREV-CRASH` | ERROR | Falha nativa registrada na sessão anterior. |
| `APP-PREV-UNCLEAN` | WARNING | A sessão anterior não terminou normalmente (queda, fechamento forçado ou desligamento). |
| `APP-START` | INFO | O app foi aberto. |
| `APP-STOP` | INFO | O app foi encerrado. |
| `APP-UNCAUGHT` | CRITICAL | Exceção sem tratamento (o app pode ter caído). |
| `APP-WINDOW` | DEBUG | Evento da janela própria. |
| `CLI-END` | DEBUG | Modo de terminal encerrado. |
| `CLI-ERROR` | ERROR | Erro inesperado na linha de comando. |
| `CLI-FLOW` | DEBUG | Etapa: fluxo de gravação pela CLI. |
| `CLI-FLOW-CRASH` | ERROR | O fluxo quebrou com erro inesperado. |
| `CLI-FLOW-END` | DEBUG | Fluxo da CLI terminou. |
| `CLI-FLOW-MODE` | DEBUG | Modo do fluxo decidido pelos argumentos. |
| `CLI-FLOW-START` | INFO | Fluxo de gravação iniciado pela CLI. |
| `CLI-INTERRUPTED` | WARNING | CLI encerrada por Ctrl+C. |
| `CLI-MODE` | DEBUG | Modo de terminal escolhido. |
| `CLI-SCAN` | DEBUG | Etapa: varredura pela CLI. |
| `CLI-SCAN-AUTO-ADD` | DEBUG | Inclusão automática na planilha. |
| `CLI-SCAN-MODE` | DEBUG | Modo da varredura decidido. |
| `CLI-SCAN-TABLE` | DEBUG | Tabela da varredura mostrada. |
| `CLI-SIGNAL-SKIP` | DEBUG | Tratador de Ctrl+C não instalado. |
| `CLI-STOP-REQUESTED` | WARNING | Parada pedida por Ctrl+C. |
| `CONFIG-CHANGED` | INFO | Configuração alterada. |
| `CONFIG-INVALID` | WARNING | Um valor do config.ini é inválido; o padrão foi usado. |
| `CONFIG-LOADED` | INFO | Configuração lida. |
| `CONFIG-MISSING` | WARNING | O arquivo config.ini não foi encontrado. |
| `CONFIG-UNREADABLE` | WARNING | O config.ini não pôde ser lido; valem os padrões. |
| `FLOW-CALL` | DEBUG | Início ou fim de uma chamada externa. |
| `FLOW-CALL-RESULT` | DEBUG | Retorno de uma chamada externa. |
| `FLOW-CLOSE` | DEBUG | Recurso do ciclo fechado. |
| `FLOW-CLOSE-FAIL` | DEBUG | Falha ao fechar um recurso do ciclo. |
| `FLOW-CONFIG-SEEN` | DEBUG | Mudança de configuração percebida. |
| `FLOW-CONN-FAIL-END` | ERROR | Sem conexão com o P5; fluxo encerrado. |
| `FLOW-CONN-FAIL-RETRY` | WARNING | Sem conexão com o P5; nova tentativa. |
| `FLOW-CONN-SIMULATED` | WARNING | Falha de conexão ignorada na simulação. |
| `FLOW-CONN-START` | INFO | Validando a conexão com o P5. |
| `FLOW-CYCLE` | DEBUG | Início ou fim de um ciclo. |
| `FLOW-CYCLE-DONE` | SUCCESS | Lote concluído. |
| `FLOW-CYCLE-PAUSED` | INFO | Lote pausado pelo agendador. |
| `FLOW-CYCLE-SUMMARY` | DEBUG | Resumo do ciclo. |
| `FLOW-EVENT` | TRACE | Evento do fluxo emitido. |
| `FLOW-FILTER` | DEBUG | Linhas escolhidas para o lote. |
| `FLOW-FINAL-STATUS` | INFO | Gravando o status final do item. |
| `FLOW-IDLE-RETRY` | INFO | Fila vazia; nova checagem em 5 minutos. |
| `FLOW-ITEM` | DEBUG | Início ou fim de um item. |
| `FLOW-ITEM-INVALID` | ERROR | Caminho vazio ou inválido na linha. |
| `FLOW-ITEM-PARSE` | DEBUG | Linha da tabela lida como item. |
| `FLOW-ITEM-SKIPPED` | WARNING | Item pulado: status alterado. |
| `FLOW-ITEM-START` | INFO | Processando um item da fila. |
| `FLOW-ITEM-SUMMARY` | DEBUG | Resumo do item. |
| `FLOW-JOBID-INFERRED` | WARNING | Job ID deduzido da resposta do P5. |
| `FLOW-LIVE-STATUS` | DEBUG | Decisão da revalidação do status. |
| `FLOW-LOAD-CONFIG` | INFO | Carregando a configuração do ciclo. |
| `FLOW-LOCAL-FAIL` | ERROR | A validação local falhou. |
| `FLOW-LOCAL-OK` | SUCCESS | Pasta local lida. |
| `FLOW-LOCAL-START` | INFO | Lendo os arquivos locais. |
| `FLOW-MARK-PROCESSING` | INFO | Marcando o item como Processando. |
| `FLOW-NO-WORK` | SUCCESS | Nenhum item para processar. |
| `FLOW-PATH-CONVERTED` | INFO | Caminho convertido para o P5. |
| `FLOW-PENDING` | INFO | Itens pendentes encontrados. |
| `FLOW-RUN` | DEBUG | Início ou fim do fluxo. |
| `FLOW-SCAN-MAPPED` | DEBUG | Caminho ajustado para este disco. |
| `FLOW-SCAN-MISSING` | ERROR | A pasta local não existe. |
| `FLOW-SCAN-MOCK` | INFO | Pasta ausente simulada (250 GB). |
| `FLOW-SCAN-OK` | SUCCESS | Leitura local concluída. |
| `FLOW-SCAN-START` | INFO | Leitura local iniciada. |
| `FLOW-SCAN-STAT-FAIL` | DEBUG | Falha ao ler um arquivo local. |
| `FLOW-SCAN-SUMMARY` | DEBUG | Resumo da leitura local. |
| `FLOW-SCAN-TICK` | TRACE | Progresso da leitura local. |
| `FLOW-SHEET-CONNECT` | INFO | Conectando à planilha. |
| `FLOW-SHEET-INVALID-END` | ERROR | Planilha ilegível; fluxo encerrado. |
| `FLOW-SHEET-INVALID-RETRY` | WARNING | Planilha ilegível; nova tentativa. |
| `FLOW-SHEET-READ` | INFO | Lendo a planilha no ciclo. |
| `FLOW-SHEET-SIMULATED` | INFO | Escrita na planilha simulada. |
| `FLOW-SHEET-WRITE-FAIL` | WARNING | Escrita na planilha falhou. |
| `FLOW-SSH-STATE` | INFO | Estado do SSH no ciclo. |
| `FLOW-START` | INFO | Fluxo de gravação iniciado. |
| `FLOW-STATE` | DEBUG | O estado do fluxo mudou. |
| `FLOW-STEP` | DEBUG | Início ou fim de uma etapa do item. |
| `FLOW-STOPPED` | WARNING | Fluxo encerrado por pedido de parada. |
| `FLOW-SUBMIT-FAIL` | ERROR | A submissão ao P5 falhou. |
| `FLOW-SUBMIT-OK` | SUCCESS | Gravação iniciada no P5. |
| `FLOW-SUBMIT-START` | INFO | Submetendo a gravação ao P5. |
| `FLOW-TAPE-FAIL` | ERROR | Fita ou espaço reprovados. |
| `FLOW-TAPE-OK` | SUCCESS | Fita validada. |
| `FLOW-TAPE-START` | INFO | Validando fita e espaço. |
| `FLOW-WAIT-RETRY` | DEBUG | Espera de 5 minutos iniciada. |
| `LOG-LEVEL-CHANGED` | INFO | Nível de log de um destino alterado. |
| `LOG-ROTATE-FAIL` | WARNING | Não foi possível girar um arquivo de log; a gravação continua no mesmo arquivo. |
| `LOG-SETUP-WARN` | WARNING | Problema ao montar o log. |
| `LOG-SSH-IDLE` | WARNING | Servidor SSH fechou a conexão parada. |
| `LOG-WRITE-FAIL` | WARNING | Não foi possível gravar em um arquivo de log; as linhas deste destino estão sendo perdidas. |
| `P5-BATCH` | DEBUG | Lote Tcl executado no nsdchat. |
| `P5-BATCH-NOTE-FAIL` | DEBUG | O registro do lote falhou. |
| `P5-BATCH-SIMULATED` | DEBUG | Lote não enviado (simulação). |
| `P5-COMPLETION-CHECK` | INFO | Consultando a conclusão do job. |
| `P5-COMPLETION-CODE` | INFO | Código de conclusão recebido. |
| `P5-COMPLETION-FAILURE` | ERROR | O job terminou com falha. |
| `P5-COMPLETION-PARSE` | DEBUG | Linha lida como conclusão. |
| `P5-COMPLETION-QUERY-FAIL` | ERROR | Consulta da conclusão falhou. |
| `P5-COMPLETION-SUCCESS` | SUCCESS | O job terminou com sucesso. |
| `P5-COMPLETION-UNKNOWN` | ERROR | Conclusão não identificada. |
| `P5-COMPLETION-WARNING` | WARNING | O job terminou com alertas. |
| `P5-CONN-FAIL` | ERROR | O servidor P5 não respondeu. |
| `P5-CONN-OK` | SUCCESS | Conectado ao servidor P5. |
| `P5-CONN-PARSE` | DEBUG | Linha lida como endereço do servidor. |
| `P5-CONN-SIMULATED` | INFO | Verificação de conexão simulada. |
| `P5-LOCAL-EXCEPTION` | ERROR | Exceção ao executar o nsdchat local. |
| `P5-LOCAL-EXIT-ERROR` | ERROR | O nsdchat local saiu com erro. |
| `P5-LOCAL-RUN` | DEBUG | Executando o nsdchat local. |
| `P5-MON-CYCLE` | DEBUG | Telemetria do ciclo calculada. |
| `P5-MON-DONE` | INFO | O job chegou ao estado final. |
| `P5-MON-DRIVE-BUSY` | WARNING | P5 parado: drives do pool em uso. |
| `P5-MON-PARSE` | TRACE | Linha de telemetria interpretada. |
| `P5-MON-RUNNING` | INFO | Job gravando (aviso periódico). |
| `P5-MON-SIM-DONE` | SUCCESS | Gravação simulada concluída. |
| `P5-MON-SIM-PROGRESS` | INFO | Progresso da gravação simulada. |
| `P5-MON-SIM-START` | INFO | Gravação simulada iniciada. |
| `P5-MON-START` | INFO | Monitoramento do job iniciado. |
| `P5-MON-STOPPED` | WARNING | Job parado ou cancelado no P5. |
| `P5-MON-TAPE-OK` | INFO | P5 voltou a gravar depois de parado. |
| `P5-MON-TAPE-WAIT` | WARNING | P5 parado pedindo fita gravável. |
| `P5-MON-TELEMETRY-FAIL` | WARNING | Falha ao ler a telemetria. |
| `P5-MON-UNKNOWN` | INFO | Job em inicialização no P5. |
| `P5-MON-UNKNOWN-LIMIT` | ERROR | Job preso em estado desconhecido. |
| `P5-MON-WAITING` | INFO | Job na fila, aguardando fita. |
| `P5-NSDCHAT-FALLBACK` | WARNING | nsdchat local não encontrado. |
| `P5-NSDCHAT-FOUND` | INFO | Executável nsdchat encontrado. |
| `P5-NSDCHAT-PROBE` | TRACE | Caminho do nsdchat testado. |
| `P5-OUTPUT-CLEAN` | TRACE | Prompts removidos da saída. |
| `P5-PATH-CONVERTED` | DEBUG | Caminho convertido para o P5. |
| `P5-PATH-KEPT` | DEBUG | Caminho sem unidade mantido. |
| `P5-STATE-JOB` | DEBUG | A etapa da gravação mudou. |
| `P5-STEP` | DEBUG | Início ou fim de uma etapa do P5. |
| `P5-SUBMIT-FAIL` | ERROR | Falha ao enviar a submissão. |
| `P5-SUBMIT-JOBID-FALLBACK` | WARNING | Job ID deduzido por regex. |
| `P5-SUBMIT-NO-JOBID` | ERROR | Submissão sem Job ID válido. |
| `P5-SUBMIT-OK` | SUCCESS | Job de arquivamento submetido. |
| `P5-SUBMIT-OK-INFERRED` | SUCCESS | Job identificado na resposta. |
| `P5-SUBMIT-PARSE` | DEBUG | Linha lida como Job ID. |
| `P5-SUBMIT-SIMULATED` | INFO | Submissão simulada. |
| `P5-TAPE-NO-POOL` | INFO | Plano sem pool; o P5 escolhe a mídia. |
| `P5-TAPE-NO-SPACE` | ERROR | Espaço insuficiente no pool. |
| `P5-TAPE-OK` | SUCCESS | Fita e espaço verificados. |
| `P5-TAPE-PARSE` | DEBUG | Campos lidos da lista do pool. |
| `P5-TAPE-POOL-DISABLED` | ERROR | Pool desabilitado no P5. |
| `P5-TAPE-QUERY-FAIL` | WARNING | Consulta do pool falhou. |
| `P5-TAPE-SIMULATED` | INFO | Checagem de fita simulada. |
| `P5-TRANSCRIPT-BATCH` | DEBUG | Lote enviado e resposta crua. |
| `P5-TRANSCRIPT-SAME` | DEBUG | Ciclo do monitor sem mudança. |
| `P5-TRANSCRIPT-SIMULATED` | DEBUG | Lote simulado, não enviado. |
| `SCAN-CATALOG-CALL` | DEBUG | Consulta ao catálogo enviada ao P5. |
| `SCAN-CATALOG-ENTRY-ERROR` | ERROR | O P5 devolveu erro para a pasta. |
| `SCAN-CATALOG-EXTRA` | DEBUG | Resposta de caminho não pedido. |
| `SCAN-CATALOG-FAIL` | WARNING | A consulta ao catálogo falhou. |
| `SCAN-CATALOG-INDEXED` | INFO | Pasta achada no catálogo do P5. |
| `SCAN-CATALOG-LINE` | TRACE | Linha RESULT interpretada. |
| `SCAN-CATALOG-MOCK` | INFO | Consulta ao catálogo simulada. |
| `SCAN-CATALOG-NOT-FOUND` | INFO | Pasta fora do catálogo do P5. |
| `SCAN-CATALOG-OK` | SUCCESS | Consulta ao catálogo concluída. |
| `SCAN-CATALOG-OUTPUT` | DEBUG | Linha solta da saída do nsdchat. |
| `SCAN-CATALOG-SHORT` | DEBUG | Linha RESULT incompleta ignorada. |
| `SCAN-CLOSE-FAIL` | DEBUG | Falha ao fechar o cliente P5. |
| `SCAN-DONE` | SUCCESS | Varredura e comparação concluídas. |
| `SCAN-EXPORT` | DEBUG | CSV da varredura montado. |
| `SCAN-INPUT-DUPLICATE` | DEBUG | Caminhos repetidos retirados. |
| `SCAN-INPUT-EMPTY` | WARNING | Nenhum caminho válido no texto. |
| `SCAN-INPUT-PARSED` | INFO | Lista final de pastas montada. |
| `SCAN-PROGRESS` | TRACE | Progresso da varredura. |
| `SCAN-RECORD` | TRACE | Registro da pasta montado. |
| `SCAN-RESOLVE-CATEGORY` | INFO | Pasta de categoria expandida. |
| `SCAN-RESOLVE-CATEGORY-FAIL` | WARNING | Categoria sem acesso. |
| `SCAN-RESOLVE-DECISION` | TRACE | Regra de resolução escolhida. |
| `SCAN-RESOLVE-KEPT` | DEBUG | Caminho mantido como item único. |
| `SCAN-RESOLVE-LOCAL` | TRACE | Caminho local consultado no disco. |
| `SCAN-RESOLVE-NAME-TOO-LONG` | DEBUG | Nome longo demais; tratado como inexistente. |
| `SCAN-RESOLVE-PROJECT` | INFO | Caminho tratado como projeto. |
| `SCAN-RESOLVE-ROOT` | INFO | Raiz de unidade em varredura. |
| `SCAN-RESOLVE-ROOT-DONE` | INFO | Projetos da raiz encontrados. |
| `SCAN-RESOLVE-ROOT-FAIL` | ERROR | Falha ao listar a raiz. |
| `SCAN-RESOLVE-SUBDIRS-FAIL` | WARNING | Falha ao listar subpastas. |
| `SCAN-RUN-FAIL` | ERROR | A varredura falhou. |
| `SCAN-SELECT` | DEBUG | Seleção da varredura alterada. |
| `SCAN-SHEET-INDEX` | DEBUG | Índice da planilha montado. |
| `SCAN-SHEET-ROW-SKIP` | TRACE | Linha da planilha fora do índice. |
| `SCAN-SORT` | DEBUG | Tabela da varredura ordenada. |
| `SCAN-STATS-FAIL` | DEBUG | Erro ao medir a pasta. |
| `SCAN-STATS-ITEM` | TRACE | Pasta medida no disco. |
| `SCAN-STATS-MISSING` | TRACE | Pasta não existe no disco. |
| `SCAN-STATS-POOL-FALLBACK` | DEBUG | Pool falhou; medição em sequência. |
| `SCAN-STEP` | DEBUG | Início ou fim de uma etapa da varredura. |
| `SCAN-TRACKER-ACTION` | TRACE | Ação do rastreador P5 trocada. |
| `SCHED-CHECK` | TRACE | Janela do agendador conferida. |
| `SCHED-CHECK-ERROR` | DEBUG | Horário do agendador inválido. |
| `SCHED-CYCLE-WAIT` | INFO | Lote concluído; agendador segue ativo. |
| `SCHED-DISABLED` | DEBUG | Agendador desligado durante a espera. |
| `SCHED-LIMIT` | WARNING | Fim da janela; gravação pausada. |
| `SCHED-RESUME` | SUCCESS | Janela aberta; execução retomada. |
| `SCHED-TICK` | TRACE | Batida do agendador fora da janela. |
| `SCHED-WAITING` | INFO | Fora da janela; aguardando o início. |
| `SHEETS-API-FAIL` | DEBUG | Chamada à planilha falhou. |
| `SHEETS-API-OK` | DEBUG | Chamada à planilha concluída. |
| `SHEETS-APPEND-FAIL` | ERROR | Falha ao incluir linhas na planilha. |
| `SHEETS-APPEND-FITS` | DEBUG | O grid já comporta as linhas novas. |
| `SHEETS-APPEND-GROW` | INFO | Grid da planilha aumentado. |
| `SHEETS-APPEND-NO-AUTH` | ERROR | Inclusão sem autenticação. |
| `SHEETS-APPEND-OK` | SUCCESS | Linhas incluídas na planilha. |
| `SHEETS-APPEND-ROW` | TRACE | Linha montada para inclusão. |
| `SHEETS-APPEND-START` | INFO | Gravando linhas novas na planilha. |
| `SHEETS-AUTH-FAIL` | ERROR | Falha ao autenticar ou abrir a planilha. |
| `SHEETS-AUTH-FILE-MISSING` | WARNING | Arquivo de credenciais não existe. |
| `SHEETS-AUTH-INTERACTIVE-OFF` | WARNING | Autenticação pelo navegador desativada. |
| `SHEETS-AUTH-NO-FILE` | INFO | Nenhum arquivo de credenciais configurado. |
| `SHEETS-AUTH-OAUTH-BROWSER-OK` | SUCCESS | OAuth pelo navegador concluído. |
| `SHEETS-AUTH-OAUTH-FILE-OK` | SUCCESS | OAuth com o arquivo concluído. |
| `SHEETS-AUTH-OK` | SUCCESS | Aba da planilha aberta. |
| `SHEETS-AUTH-ROUTE` | DEBUG | Via de autenticação usada. |
| `SHEETS-AUTH-SA` | INFO | Carregando a conta de serviço. |
| `SHEETS-AUTH-SA-FAIL` | WARNING | Conta de serviço falhou; tentando OAuth. |
| `SHEETS-AUTH-SA-OK` | SUCCESS | Conta de serviço autenticada. |
| `SHEETS-AUTH-START` | INFO | Autenticação na planilha iniciada. |
| `SHEETS-COLUMN-RESOLVED` | DEBUG | Índice de coluna resolvido. |
| `SHEETS-CSV-FAIL` | ERROR | Leitura pública (CSV) falhou. |
| `SHEETS-CSV-OK` | SUCCESS | Planilha lida pelo CSV público. |
| `SHEETS-CSV-START` | INFO | Tentando a leitura pública (CSV). |
| `SHEETS-JOBID-FAIL` | ERROR | Falha ao gravar o Job ID. |
| `SHEETS-JOBID-NO-AUTH` | WARNING | Job ID não gravado: sem autenticação. |
| `SHEETS-JOBID-OK` | SUCCESS | Job ID gravado na planilha. |
| `SHEETS-NEXT-ROW-DEFAULT` | DEBUG | Linha 2 usada sem procurar. |
| `SHEETS-NEXT-ROW-END` | INFO | Próxima linha livre no fim da tabela. |
| `SHEETS-NEXT-ROW-FALLBACK` | WARNING | Busca da linha livre falhou. |
| `SHEETS-NEXT-ROW-GAP` | INFO | Linha livre achada no meio da tabela. |
| `SHEETS-READ-EMPTY` | WARNING | A planilha está vazia. |
| `SHEETS-READ-FAIL` | ERROR | Falha ao ler a planilha autenticada. |
| `SHEETS-READ-OK` | SUCCESS | Planilha lida. |
| `SHEETS-READ-ONLY` | DEBUG | Modo somente leitura mudou. |
| `SHEETS-READ-ROWS` | DEBUG | Quantidade de linhas lidas. |
| `SHEETS-READ-START` | INFO | Lendo a planilha. |
| `SHEETS-STATUS-FAIL` | ERROR | Falha ao gravar o status. |
| `SHEETS-STATUS-MATCH` | DEBUG | Linha escolhida pela busca do caminho. |
| `SHEETS-STATUS-NO-AUTH` | WARNING | Status não gravado: sem autenticação. |
| `SHEETS-STATUS-NOT-FOUND` | WARNING | Caminho não encontrado na planilha. |
| `SHEETS-STATUS-OK` | SUCCESS | Status gravado na planilha. |
| `SHEETS-STATUS-READ` | DEBUG | Status atual da linha consultado. |
| `SHEETS-STATUS-READ-FAIL` | WARNING | Consulta do status da linha falhou. |
| `SHEETS-STEP` | DEBUG | Início ou fim de uma etapa da planilha. |
| `SHEETS-STEP-RESULT` | DEBUG | Resultado de uma etapa da planilha. |
| `SHEETS-VALIDATE-EMPTY` | WARNING | Planilha sem dados para validar. |
| `SHEETS-VALIDATE-FAIL` | ERROR | Planilha com menos de 2 colunas. |
| `SHEETS-VALIDATE-OK` | INFO | Estrutura da planilha validada. |
| `SSH-CLOSED` | INFO | Conexão SSH encerrada. |
| `SSH-CONNECT-OK` | DEBUG | Conexão SSH aberta. |
| `SSH-CONNECTED-ROOT` | SUCCESS | SSH conectado como root. |
| `SSH-CONNECTED-USER` | SUCCESS | SSH conectado como usuário comum. |
| `SSH-CONNECTING` | INFO | Abrindo a conexão SSH. |
| `SSH-DROP` | DEBUG | Conexão SSH inativa descartada. |
| `SSH-EXCEPTION` | ERROR | Exceção nos comandos por SSH. |
| `SSH-KEY-SKIP` | DEBUG | Tipo de chave sem suporte pulado. |
| `SSH-KEY-TRY` | DEBUG | Tentativa de ler a chave privada. |
| `SSH-RETURN` | DEBUG | Retorno do nsdchat remoto. |
| `SSH-REUSE` | TRACE | Conexão SSH reaproveitada. |
| `SSH-ROOT-CHECK` | DEBUG | Verificação de sessão root. |
| `SSH-RUN-DIRECT` | DEBUG | nsdchat remoto sem sudo. |
| `SSH-RUN-SEND` | DEBUG | Enviando comandos Tcl por SSH. |
| `SSH-STATE` | DEBUG | O estado do SSH mudou. |
| `SSH-SUDO-IGNORED` | INFO | Opção de sudo ignorada. |
| `SSH-UID-FAIL` | DEBUG | UID não verificado por SSH. |
| `SVC-AUTOSTART` | SUCCESS | Início automático pelo agendador. |
| `SVC-AUTOSTART-SKIP` | WARNING | Início automático pulado: sem config.ini. |
| `SVC-AWAKE-FAIL` | WARNING | Falha ao manter o computador acordado. |
| `SVC-CONFIG-INVALID` | WARNING | Valor recusado nas configurações (linha do legado). |
| `SVC-CONFIG-LOG-REVERT` | INFO | O nível do log voltou ao padrão. |
| `SVC-CONFIG-NOTE` | INFO | Linha [CONFIG] do legado: opção alterada pela tela. |
| `SVC-CONFIG-OPEN-FAIL` | WARNING | Não foi possível abrir a pasta de dados. |
| `SVC-CONFIG-PASSWORD` | INFO | Senha de acesso pela rede criada, trocada ou removida. |
| `SVC-CONFIG-PUBLISH-FAIL` | WARNING | Não foi possível publicar as configurações. |
| `SVC-CONFIG-SET` | INFO | Configuração alterada pela tela. |
| `SVC-EXPORT-CSV` | SUCCESS | CSV da varredura exportado. |
| `SVC-EXPORT-FAIL` | ERROR | Falha ao exportar o CSV da varredura. |
| `SVC-FLOW-ABORT` | ERROR | O fluxo foi interrompido à força. |
| `SVC-FLOW-CRASH` | ERROR | O fluxo quebrou com erro inesperado. |
| `SVC-FLOW-END` | DEBUG | Thread do fluxo terminou. |
| `SVC-FLOW-EVENT-FAIL` | ERROR | Um evento do fluxo não pôde ser aplicado. |
| `SVC-FLOW-READONLY-ACCEPTED` | WARNING | Gravação real aceita com a planilha em somente leitura. |
| `SVC-FLOW-START` | INFO | Fluxo de gravação iniciado. |
| `SVC-FLOW-STOP` | WARNING | Parada do fluxo pedida. |
| `SVC-IMPORT` | INFO | Importação do Bufalos avaliada. |
| `SVC-IMPORT-FAIL` | ERROR | A importação do Bufalos parou no meio. |
| `SVC-INSERT-CRASH` | ERROR | A inclusão na planilha quebrou. |
| `SVC-INSERT-DONE` | SUCCESS | Linhas incluídas na planilha. |
| `SVC-INSERT-FAIL` | WARNING | A planilha recusou a inclusão. |
| `SVC-INSERT-START` | INFO | Inclusão na planilha iniciada. |
| `SVC-SCAN-CRASH` | ERROR | A varredura quebrou com erro inesperado. |
| `SVC-SCAN-END` | DEBUG | Thread da varredura terminou. |
| `SVC-SCAN-START` | INFO | Varredura iniciada pela tela. |
| `SVC-SCAN-WATCH-FAIL` | WARNING | Falha ao avisar o estado da planilha. |
| `SVC-SCHED-ARM` | INFO | Gravação programada pela tela (agendador). |
| `SVC-SCHED-CANCEL` | WARNING | Gravação programada cancelada pela tela. |
| `SVC-SCHED-RUN-NOW` | WARNING | Agendador desligado com gravação programada: segue agora. |
| `SVC-SCHED-SAVE-ONLY` | INFO | Agendador salvo sem programar a gravação. |
| `SVC-SNAPSHOT-FAIL` | ERROR | Uma parte do retrato do app falhou. |
| `SVC-SUPPORT-ZIP` | INFO | Arquivo de suporte gerado. |
| `SVC-TLS-FAIL` | ERROR | Não foi possível preparar o certificado do HTTPS. |
| `SVC-TLS-NEW` | INFO | Certificado do HTTPS gerado. |
| `SVC-TLS-REUSE` | DEBUG | Certificado do HTTPS reaproveitado. |
| `WEB-ACTION` | INFO | Ação feita na tela. |
| `WEB-DENIED` | WARNING | Acesso negado a uma rota. |
| `WEB-EXPORT-FAIL` | WARNING | A exportação da varredura falhou ao montar o CSV. |
| `WEB-LOGIN-FAIL` | WARNING | Entrada com senha recusada. |
| `WEB-LOGIN-OK` | INFO | Entrada com senha aceita. |
| `WEB-LOGOUT` | INFO | Sessão encerrada. |
| `WEB-REQUEST` | DEBUG | Requisição web atendida. |
| `WEB-START` | INFO | Servidor web iniciado. |
| `WEB-STOP` | INFO | Servidor web encerrado. |
<!-- catalogo:fim -->
