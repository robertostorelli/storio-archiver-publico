# Análise do legado: documentos-e-testes

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

# Relatório: documentação e testes do legado Bufalos

Base: `/home/user/storio-archiver/legado/Bufalos`. Li inteiros os 7 arquivos pedidos. No `src/` fiz só conferências pontuais. Credenciais, senhas e IDs de planilha não aparecem aqui. Existem `config.ini`, `config.ini.example` e o JSON de conta de serviço `ingest-bufalos-*.json` na raiz.

## 1. Funcionalidades prometidas pela documentação

### Planilha (Google Sheets)
- Lê e grava o status das pastas numa aba configurável (`Page`, padrão `Ingest`). Fontes: README.md:35, instrucoes:49-51.
- Colunas: A = caminho de origem, B = status, C = "Job ID". A coluna C é preenchida sozinha quando o job é submetido. Fonte: instrucoes:52-54.
- Status que entram na fila: `Processar` (sem diferenciar maiúsculas), `AutoLogagem`, e `Logado` se `processar_Logado=true` ou o checkbox estiver marcado. Fontes: README.md:46-48, instrucoes:57-59, instrucoes:152-153.
- Fluxo de status: `Processando` → `Concluido` (success) / `Concluido com Alerta` (warning) / `Erro` (exception, failure ou erro de validação) / `Estado não identificado` (mais de 3 min sem resposta ou código anômalo). Fonte: instrucoes:60-65.
- Status "Fila / Montagem de Fita" durante a espera do drive. Fonte: instrucoes:61.
- Antes de gravar cada item, relê a célula de status com `get_status_of_row`. Se mudou para Logado, Concluido, Pausa etc., pula o item. Fontes: README.md:56-58, instrucoes:163-165, WALKTHROUGH.md:116.
- Encontra a primeira linha realmente livre (A e B vazias, começando na linha 2) e ignora bordas pré-formatadas. Fontes: README.md:25, WALKTHROUGH.md:20-22, instrucoes:138-140.
- Autenticação em 3 níveis: conta de serviço (JSON do config.ini), depois OAuth no navegador, depois leitura pública somente-leitura. Fontes: README.md:42-44, instrucoes:69-78. O README não cita o 3º nível.
- Casamento com a planilha normaliza Unicode para NFC e remove aspas. Fontes: README.md:32, instrucoes:128.
- Status `Concluido` ou `Logado` na planilha conta como já arquivado (`Logado`, verde, desmarcado). Fonte: instrucoes:129.

### Varredura (FolderScanner / AutoLogagem)
- Textpad aceita 3 níveis: raiz `Y:\` (todas as categorias), categoria (lista os projetos) e projeto direto (sem expandir). Aceita várias linhas. Fontes: README.md:20-23, instrucoes:109-111.
- Conversão de caminho 1:1: `Y:\X\Y` vira `/Volumes/volume_ocf/X/Y`. Fontes: instrucoes:112-113, instrucoes:87.
- Tamanho de origem em bytes via `os.scandir`, com 8 threads (`ThreadPoolExecutor`), `max_depth=4` e filtro de pastas de cache/render. Fontes: README.md:14, WALKTHROUGH.md:12, instrucoes:119, instrucoes:133.
- Tamanho arquivado em bytes vindo do P5. Sem dado, mostra `NNN GB (Planilha)`, `-- (Tam. P5 N/D)` ou `-- (P5 Offline)`. Nunca inventa bytes. Fontes: README.md:24, WALKTHROUGH.md:13-18, instrucoes:132.
- Bytes com separador de milhar, por exemplo `623.509.412.626 B`. Fonte: WALKTHROUGH.md:14.
- 9 colunas: Sel, Pasta, Status no P5, Status na Planilha, Data Archive, Tam. Archive, Fita/Job, Tam. Origem, Caminho Completo. Fonte: WALKTHROUGH.md:47-56.
- Ordena por qualquer coluna (▲/▼): numérica por bytes, por data, alfabética ou por seleção. Fontes: README.md:29, instrucoes:135-137.
- Status P5 limpo: `Logado`, `Logado (Fita/Job)` ou `Não Logado`, com limpeza de `((Manual) …)`. Fontes: README.md:30, instrucoes:130.
- Botões de seleção: "Selecionar Não Logadas no P5", "Selecionar Não Cadastradas" e outros. Fonte: WALKTHROUGH.md:62.
- "✨ Adicionar Selecionadas na Planilha (Status: AutoLogagem)". Fonte: WALKTHROUGH.md:63-64.
- Exportar CSV (`utf-8-sig`, separador `;`) e copiar para a área de transferência ao mesmo tempo. Exporta os selecionados ou todos. Fontes: README.md:26, instrucoes:141-143.
- Log por item no `ingest.log`: INDEXED com bytes e fitas, ou NÃO ENCONTRADO com as tentativas feitas. Fontes: WALKTHROUGH.md:19, instrucoes:126.
- A varredura fica isolada da gravação: instâncias separadas e `finally: writer.close()`. Fontes: README.md:15-18, instrucoes:124.
- Barra de progresso alimentada por callback de progresso. Fonte: WALKTHROUGH.md:104.

### P5/LTO
- Usa `nsdchat`: detecta sozinho ou lê `nsdchat_path`. Conecta por `awsock` local ou por SSH. Fontes: instrucoes:82-89, README.md:45.
- Valida pool, modo appendable e espaço em GB. Se o pool for dinâmico ou não estiver atrelado ao plano (ex.: plano `10002`), deixa a decisão com o P5. Fontes: instrucoes:29, instrucoes:88, WALKTHROUGH.md:100.
- Submete a seleção e monitora %, ETA e velocidade. Fontes: README.md:45, instrucoes:89.
- Máquina de estados do job: `IDLE → CHECKING_CONNECTION → CHECKING_SPACE → SUBMITTING → MONITORING → COMPLETED/ERROR`. Fonte: instrucoes:27-28.
- Velocidade lida do `Job report` (ex.: `198.38 MB/sec`, `@ 284.00 MB/sec`) e por delta de `totalkbytes`. Fontes: README.md:53-55, instrucoes:160-161.
- Tolera 180 s com tentativas a cada 5 s nos estados unknown, waiting, pending, scheduled, queued e hold, e na mensagem "Cannot obtain stream to mount pool". Fontes: README.md:59-61, WALKTHROUGH.md:118-119.
- Monitora com `format "P5_MON|…"` em vez de `puts`. Fontes: README.md:62-64, instrucoes:167-169.
- Log periódico a cada ~15 s com "Gravando Job <id>: X% | Velocidade…". Fonte: WALKTHROUGH.md:124.
- Consulta ao catálogo em passada única: um script Tcl e uma sessão SSH. Usa o fast-path `ArchiveEntry handle localhost $p "Default Archive"` e mais 2 tentativas (barra final e `Default-Archive`), depois lê `volume`, `btime`, `size` e `Job totalkbytes`. Fontes: README.md:12-13, instrucoes:114-122.
- Modo simulação (Dry Run) do fluxo inteiro. Fonte: README.md:65-66.

### SSH
- Estados `DISCONNECTED`, `CONNECTING`, `CONNECTED_USER` e `CONNECTED_ROOT`. ROOT é detectado pelo usuário root ou por `id -u` igual a 0. Fontes: README.md:36-38, instrucoes:21-25.
- `sudo` nunca é usado, mesmo com `ssh_use_sudo=true`. Fontes: WALKTHROUGH.md:90, WALKTHROUGH.md:95-97, instrucoes:24.
- Os comandos terminam com `\nexit\n`, sem `shutdown_write()`. Fontes: README.md:17, WALKTHROUGH.md:108.
- Timeout de canal de 30 s e reconexão automática se o socket falhar. Fonte: instrucoes:123.
- Saída híbrida `catch {puts …}` + `return`. Fontes: WALKTHROUGH.md:103, WALKTHROUGH.md:109.
- Remove comandos que o P5 não tem (`fconfigure`, `flush stdout`). Fonte: WALKTHROUGH.md:92.
- Chave privada opcional (`ssh_key_path`). Fonte: README.md:131.

### Agendador
- Seção `[Scheduler]` com `scheduler_enabled`, `scheduler_start` (21:00) e `scheduler_end` (06:00). Vem ativo por padrão. Fontes: README.md:142-145, instrucoes:95-96.
- Na GUI, se o agendador estiver ativo ao abrir, a gravação LIVE começa sozinha. Fontes: README.md:51, instrucoes:96.
- Roda 24/7 em loop sem fim. Fora da janela fica em `WAITING_SCHEDULE` e continua procurando itens novos na planilha. Fonte: instrucoes:97-99.
- Ao passar do horário limite, não aborta o job em curso: espera terminar e só então pausa. Fontes: README.md:52, instrucoes:100, p5archive.txt:93-96.
- Abre a sessão nsdchat a cada ciclo e fecha nas esperas. Fonte: p5archive.txt:90-92.
- Campos De/Até com máscara `hh:mm` e destaque visual de ativo. Fonte: instrucoes:101.

### GUI
- Tkinter, tema escuro estilo Catppuccin. Fonte: instrucoes:12.
- Abas "Gravação & Monitoramento LTO" e "Varredura & AutoLogagem". Fontes: README.md:5, WALKTHROUGH.md:44.
- Janela de 1320x820 centralizada. Fontes: README.md:33, WALKTHROUGH.md:33-34, instrucoes:12.
- Cards de velocidade, ETA e progresso, mais um console de log. Fontes: instrucoes:12, instrucoes:161.
- Botões "Iniciar Gravação Real" e "Simular Gravação (Dry Run)". Fontes: instrucoes:96, WALKTHROUGH.md:30.
- Checkbox "Processar Logado". Fonte: README.md:47.
- Botões de debug: "🖥️ Ver Comandos P5 em Tempo Real" (cabeçalho) e "🖥️ Ver Comandos P5" (aba de varredura). Fonte: WALKTHROUGH.md:29-31.
- Botão "🔍 Escanear e Comparar com P5 e Planilha" e botão "📄 Exportar CSV". Fontes: WALKTHROUGH.md:46, WALKTHROUGH.md:58.

### CLI
- Flags `--cli --dryrun`, `--cli --dryrun-sheet` (simula a fita mas grava na planilha real), `--cli --live`, `--ignore-schedule`, `--scan "<path>"` e `--scan … --auto-add`. Fontes: README.md:160-219, WALKTHROUGH.md:71-79.
- Sem argumentos, abre a GUI. Fontes: README.md:155-157, README.md:190-193.

### Log
- Tudo vai para um `ingest.log` na raiz. Fontes: README.md:39-41, instrucoes:33-35.
- Formato fixo: `dd-mm-aaaa - hh-mm-ss -> [NÍVEL] Mensagem | [DEV: detalhes]`. Fontes: README.md:41, instrucoes:37-45.

### Configuração
- Seções `[P5]` (name, ip, user, password, volume, nsdchat_path, use_ssh, ssh_host, ssh_port, ssh_user, ssh_password, ssh_key_path, ssh_use_sudo, ssh_nsdchat_path, ssh_use_awsock), `[GoogleSheets]` (ID, Page, json, processar_Logado) e `[Scheduler]`. Fonte: README.md:116-146.
- `[General] debug`: criado como `false` se não existir. Quando `false`, esconde os 3 botões técnicos. Fontes: README.md:27, WALKTHROUGH.md:26-32, instrucoes:144-151.
- A GUI salva no config.ini o Processar Logado e os horários do agendador. Fontes: README.md:47, README.md:50.

### Build
- Python 3.10+, venv e `pip install -r requirements.txt`. Fonte: README.md:98-110.
- PyInstaller gera `dist/BufalosArchiver.exe`. Fontes: README.md:152-157, WALKTHROUGH.md:134-135.
- A regra do agente manda recompilar o executável a cada alteração. Fonte: .agents/rules/bufalos-regrasgerais.md:5.

## 2. Histórico de versões (base para o CHANGELOG)

Nenhum documento traz datas. A versão do cabeçalho é 2.1.6 (README.md:1, WALKTHROUGH.md:1, gui.py:178), mas as docs descrevem até a 2.1.9.

| Versão | Mudanças | Fonte |
|---|---|---|
| 2.0.0 | Novo módulo `FolderScanner` e aba "Varredura & AutoLogagem". Status `AutoLogagem` entra no fluxo de gravação. Comandos de metadados em lote (handle, status, volume, btime, size, fallback por `children`) | instrucoes:106-108, p5archive.txt:51-53, p5archive.txt:347-369 |
| 2.1 (2.1.0) | Textpad com 3 níveis, bytes, CSV, debug, detecção de linha livre, ordenação, layout 1320x820, consulta em lotes de 25 | README.md:19-34, WALKTHROUGH.md:7 |
| 2.1.1 | Fast-path `localhost` + `Default Archive`. Fim das iterações por `Client names`. Prioridade para `Job totalkbytes` e `RestoreSelection size`. Remoção de `sudo -S`. Remoção de `shutdown_write()`. Remoção de `fconfigure` e `flush stdout`. Limpeza de parênteses | WALKTHROUGH.md:86-93 |
| 2.1.2 | Fim definitivo do `sudo -S`, mesmo com `ssh_use_sudo=true`. Check de conexão com `srvinfo address` | WALKTHROUGH.md:94-97 |
| 2.1.3 | Corrige o erro `can not find channel named "stdout"` com retorno direto (`set addr`, `list`, `set job`). Pool LTO delegado ao P5 (plano 10002) | WALKTHROUGH.md:98-100 |
| 2.1.4 | Tira o `RestoreSelection` recursivo, que travava o nsdchat. `cmd_proc` híbrido (return + `catch puts`). Lotes caem de 50 para 25. `get_quick_folder_stats` com `os.scandir` | WALKTHROUGH.md:101-105 |
| 2.1.5 | Varredura e gravação desacopladas, com `finally: writer.close()`. Sem `shutdown_write`. Saída híbrida também em srvinfo, pool e submit | README.md:15-18, WALKTHROUGH.md:106-109 |
| 2.1.6 | Passada única sem lotes (185 pastas em 1-2 s). Fast-path direto. 8 threads no SMB com `max_depth=4` | README.md:11-14, WALKTHROUGH.md:9-12, WALKTHROUGH.md:110-113 |
| 2.1.7 | Velocidade lida do `Job report` e de `totalkbytes`, com % e ETA. Revalidação da linha da planilha antes de cada item | README.md:53-58, WALKTHROUGH.md:114-116, instrucoes:157-165 |
| 2.1.8 | Tolerância de 180 s (36 tentativas de 5 s). Estados de fila. "Cannot obtain stream to mount pool". Mensagem `[OK] Varredura de arquivos locais: X arquivos` | README.md:59-61, WALKTHROUGH.md:117-120 |
| 2.1.9 | `wait_for_job` passa a usar `format "P5_MON|…"` em vez de `puts`. Velocidade real `@ 284.00 MB/sec`. Log a cada ~15 s. `check_entry` retorna `RESULT|…` | README.md:62-64, WALKTHROUGH.md:121-125, instrucoes:167-169 |

As versões anteriores à 2.0 não estão documentadas. Só se sabe que existiam o Tkinter, a CLI, o agendador, a máquina de estados SSH e o log (instrucoes:1-103, sem número de versão).

## 3. p5archive.txt

É uma referência comentada, não um script executável. O arquivo começa com um exemplo Tcl executável (p5archive.txt:1-13) e o resto é tudo comentário `#`. O README o chama de "Guia de comandos Tcl e integração P5" (README.md:80).

**Exemplo inicial** (p5archive.txt:3-13), na ordem:
1. `set client localhost`, `set plan 10002`, `set src {/Volumes/volume_ocf/…}`
2. `ArchiveSelection create $client $plan`
3. `level full`, `addentry $src`, `entries`, `describe {CLI - …}`
4. `submit 1`
5. `Job $job status` e `Job $job report`

**Seção 1** (p5archive.txt:22-103): regras de caminho e integração.
- Caminhos com `/` e sem `C:\`. Caminho relativo parte da home do P5. Argumentos com espaço vão entre `{}`.
- SSH sem sudo, com `exit` e sem EOF prematuro. Varredura e gravação isoladas.
- Filtro processar_Logado / AutoLogagem.
- Algoritmo da varredura: fast-path, fallback, volume, btime, size, `Job totalkbytes` ×1024, sem `RestoreSelection size`, saída híbrida, limpeza de parênteses.
- Bytes padronizados, `debug`, agendador sem cancelar job, tolerância de fila de 180 s / 5 s.
- A numeração dos passos se repete ("3) 4)" aparece duas vezes, p5archive.txt:63-67).

**Comandos P5 citados:**
- `geterror`; `srvinfo lexxvers|version|platform|address|home|hostid|hostname|port|uptime` (p5archive.txt:108-123)
- `ArchivePlan names|describe|enabled|disabled|incrlevel|autostart|create|cancel|database|pool|deletefiles|deleteall|disable/enable|run [-delete 1]|stop|submit/start|verify` (p5archive.txt:128-177)
- `ArchiveSelection create|addentry|addentryabs|adddirectory|addfile|adddirectoryabs/addfileabs|addfrom|level|describe|entries|destroy|submit|onjobactivation|onjobcompletion|onfiledeletion` (p5archive.txt:184-230)
- `ArchiveEntry handle|status|size|mtime/btime|volume|meta/getmeta|setmeta|mask|clippath|clipurl`, e `children` na seção 8 (p5archive.txt:237-265, p5archive.txt:368)
- `ArchiveIndex names|create|backup|restore|addkey|delkey|keys|keyget|keyhas|keyset|inventory` (p5archive.txt:272-304)
- `RestoreSelection create|addentry|addfrom|addfromvolume|findentry|entries|size|volumes|submit|destroy` (p5archive.txt:311-344)
- `Job status|totalkbytes|report|completion`, mais `format "P5_MON|%s|%s|%s|%s" …` (p5archive.txt:376-392)
- Códigos de conclusão: success, warning, failure, exception (p5archive.txt:392).

## 4. instrucoes

É uma especificação do estado atual, em markdown sem extensão.

- **Arquitetura**: Python 3.10, GUI Tkinter (Catppuccin, 1320x820) e CLI (instrucoes:7-13).
- **Estados SSH** (instrucoes:21-25):
  - `DISCONNECTED`: estado inicial.
  - `CONNECTING`: conexão em andamento.
  - `CONNECTED_USER`: roda o nsdchat direto, com qualquer sudo desligado para proteger o stdin.
  - `CONNECTED_ROOT`: usuário root ou `id -u` igual a 0, sem elevação.
- **Estados do job e checagem de pool dinâmico** (instrucoes:27-29).
- **Log**: formato obrigatório com data `DD-MM-YYYY` e hora `HH-MM-SS`, separados por hífen (instrucoes:37-45).
- **Regras operacionais da planilha**: colunas A/B/C e todas as transições de status, já listadas na seção 1 deste relatório (instrucoes:49-65).
- **Autenticação**: 3 níveis, com leitura pública por último (instrucoes:69-78).
- **P5**: os 5 passos, com detecção do nsdchat, awsock ou SSH, mapeamento de volume, validação e submissão com monitoramento (instrucoes:82-89).
- **Agendador** (instrucoes:93-102):
  - Janela padrão de 21:00 às 06:00.
  - Começa sozinho na GUI.
  - Loop infinito em `WAITING_SCHEDULE`.
  - Nunca aborta um job ativo.
  - Máscara `hh:mm` nos campos.
  - `--ignore-schedule` na CLI.
- **Varredura 2.0.0, itens 1-10** (instrucoes:106-153).
- **Telemetria e revalidação 2.1.7 / canal Tcl 2.1.9** (instrucoes:157-169).

## 5. test_v2_features.py

**Como roda:** `python test_v2_features.py`, a partir da raiz do projeto.
- Não é pytest. Chama `main_test()` com `assert` e `print` (test_v2_features.py:257-274). Mesmo assim, os nomes `test_*` deixam o pytest coletar o arquivo.
- Acrescenta `src` ao `sys.path` e importa `from src import config` etc. (test_v2_features.py:6-11).
- Depende de pandas e precisa que `src/` exista no diretório atual (Teste 7).
- O banner diz "VERSÃO 2.1.6" (test_v2_features.py:259).

**O que é mockado:**
- Nenhum framework de mock. Todos os testes usam `FolderScanner(writer=None, dry_run=True)`, que cai no caminho de simulação de `query_p5_indexing`.
- Nesse caminho, pastas com "cliente_b" ou "concluido" no nome viram indexadas, com `LTO_MOCK_001`, btime 1758500000 e 140660178944 B (scanner.py:247-261).
- A planilha é um `pd.DataFrame` em memória. Nada acessa rede, SSH nem P5.

| Teste | Cobre |
|---|---|
| 1 `test_path_conversion` (14-28) | `convert_path` com `\`, `/` e outra letra de unidade (`D:\`). Todos viram `/Volumes/volume_ocf/…` |
| 2 `test_parse_input` (30-69) | `parse_input_paths` com várias linhas e aspas; `expand_subdirs=False`; `is_drive_root`; `is_project_folder` (prefixo YYMMDD_); projeto direto sem expandir; `P5Tracker.get_snapshot()` tem `current_action` |
| 3 `test_scan_and_compare_mock` (71-115) | `scan_and_compare`: Concluido na planilha vira indexado, não selecionado, com "Logado" e sem "(Concluído Planilha)"; existem as chaves archive_date, archive_size e lto_tape; Processando passa direto; item novo vira "Não Cadastrado" e fica selecionado |
| 4 `test_autologagem_in_target_statuses` (117-124) | Tautológico: testa uma lista local e só importa `src.main` |
| 5 `test_sheet_unicode_and_quotes_matching` (126-157) | Célula com aspas; acento NFD contra NFC |
| 6 `test_sorting_and_metadata_columns` (159-197) | `lto_tape` vem do Job ID ou do mock; `archive_date` vem da coluna "Data" da planilha; formatos aceitos de `archive_size`; ordenação por data feita dentro do próprio teste, não pela GUI |
| 7 `test_quick_folder_stats_and_batch_query` (199-217) | `get_quick_folder_stats("src")` sobre o disco real; `query_p5_indexing` com callback (mock) devolve 2 itens. O callback não é verificado |
| 8 `test_telemetry_and_live_status` (219-255) | As regex de velocidade e tamanho e o cálculo de % estão escritos no próprio teste, não importados do `lto_writer`. Usa a string real `P5_MON|running|…@ 284.00 MB/sec`. Só confere que `SpreadsheetReader.get_status_of_row` existe (`hasattr`) |

**Fora da cobertura:**
- `LTOWriter`, SSH e as duas máquinas de estado.
- `monitor_job`, agendador, `main.run_backup_flow`, logger e GUI.
- `append_autologagem_rows` e `find_next_available_row`.
- Exportação CSV, `config.set_*` e autenticação.

Existe ainda `src/test_ssh.py`, que não é teste unitário. É um script manual que conecta via SSH com o `config` e roda o nsdchat sem sudo (test_ssh.py:15-65).

## 6. Regras do agente (`.agents/rules/bufalos-regrasgerais.md`)

`trigger: always_on` (linhas 1-3). Duas regras:
1. Recompilar e gerar o executável após qualquer alteração (linha 5).
2. Validar e atualizar `config.ini`, `instrucoes`, `p5archive.txt`, `readme.md` e `Walkthrough` a cada mudança (linha 7).

## 7. Divergências entre docs e código

1. **Versão desalinhada.** O cabeçalho do README e do WALKTHROUGH, o subtítulo da GUI (gui.py:178) e o banner do teste dizem 2.1.6, mas as docs descrevem 2.1.7, 2.1.8 e 2.1.9.
2. **`--scan` na CLI não consulta o P5 de verdade.** Sem `--dryrun`, o código cria `LTOWriter(dry_run=True)` (main.py:450). O `run_commands` em dry-run devolve `"Mock output for dry run"` (lto_writer.py:169-173), então nenhuma linha `RESULT|` volta. A docs promete comparação com o P5 (README.md:177-179).
3. **Lotes de 25.** README.md:31 ainda fala em "lotes ágeis de 25 itens", mas o código e a 2.1.6 usam passada única (scanner.py:263-317).
4. **Comandos que o README diz usar na varredura** (`ArchiveIndex names`, `ArchivePlan names`, `status`, README.md:31) e o `ArchivePlan <plan> database` da docstring (scanner.py:225) não aparecem no `check_entry`. A proc trata `$h ne ""` como "indexed" sem chamar `ArchiveEntry status` (scanner.py:266-306). O fallback por `children` (p5archive.txt:367-369) também não existe no código.
5. **"Fila / Montagem de Fita"** aparece como status da planilha (instrucoes:61), mas `main.py` só grava "Processando", "Erro"/"erro" e o status final (main.py:288-368).
6. **Erro com caixa diferente.** Caminho inválido grava `"erro"` em minúsculo (main.py:288). O resto grava `"Erro"`.
7. **`wait_for_job`.** WALKTHROUGH.md:122 cita essa função, mas o método se chama `monitor_job` (lto_writer.py:554).
8. **Plano e cliente fixos no código.** `plan_id="10002"` e `client_name="localhost"` (main.py:260-261) não vêm do config.ini, e o banco `"Default Archive"` também está fixo. Nenhuma doc avisa.
9. **Conversão de caminho.** A docs fala em `Y:\`, mas o código aceita qualquer letra de unidade (lto_writer.py:376-381; o Teste 1 usa `D:\`). Sem letra de unidade, o caminho passa sem conversão.
10. **Janela.** A docs fala em 1320x820 fixos. O código adapta: só usa 1320x820 em telas a partir de 1360x900, tem mínimo de 1080x680 (gui.py:32-39), e o inspetor P5 abre em 860x650 (gui.py:1148). Para a meta da nova UI de suportar 800x600, o legado não funciona abaixo de 1080x680.
11. **config.ini.example** não traz `ssh_host`, `ssh_port`, `ssh_user`, `ssh_password` nem `ssh_key_path`, que o README lista. No código esses campos herdam de ip e user (config.py:108-110). O example também traz `email` e `ingest_json`, que o README não cita, e o `ssh_nsdchat_path` é diferente do README (README.md:133).
12. **Autenticação.** O README omite o 3º nível, a leitura pública, que existe em spreadsheet_reader.py:86.
13. **Estrutura de pastas do README** não cita `test_v2_features.py`, `src/test_ssh.py`, `src/python` (arquivo vazio, 0 bytes), `BufalosArchiver.spec`, `config.ini.example`, `pyrightconfig.json`, `output/`, `build/` nem `dist/`.
14. **Build.** O `.spec` gera binário de console (`console=True`), entra pelo `src\main.py` e tem `scanner` como hiddenimport. O `.gitignore` exclui `*.spec`, `build/`, `dist/`, `*.log` e `*.csv`, então o `ingest.log` e o `.spec` não seriam versionados.
15. **Segredos sem proteção.** O `.gitignore` não ignora `config.ini` nem o JSON de credenciais `ingest-bufalos-*.json`, e os dois estão na raiz.
16. **Status pulado.** `ITEM_COMPLETE` manda o status vivo da planilha (main.py:306), mas o resumo não deixa claro se o item conta como sucesso ou erro.
17. **Links quebrados.** Os links do WALKTHROUGH apontam para caminhos absolutos de Windows (`file:///f:/FENIX/DEV/Automação/Bufalos/...`, WALKTHROUGH.md:122,125,126,135) e não abrem em outro ambiente.

Arquivos relevantes:
- /home/user/storio-archiver/legado/Bufalos/README.md
- /home/user/storio-archiver/legado/Bufalos/WALKTHROUGH.md
- /home/user/storio-archiver/legado/Bufalos/instrucoes
- /home/user/storio-archiver/legado/Bufalos/p5archive.txt
- /home/user/storio-archiver/legado/Bufalos/.agents/rules/bufalos-regrasgerais.md
- /home/user/storio-archiver/legado/Bufalos/test_v2_features.py
- /home/user/storio-archiver/legado/Bufalos/.gitignore
- /home/user/storio-archiver/legado/Bufalos/src/main.py
- /home/user/storio-archiver/legado/Bufalos/src/scanner.py
- /home/user/storio-archiver/legado/Bufalos/src/lto_writer.py
- /home/user/storio-archiver/legado/Bufalos/src/spreadsheet_reader.py
- /home/user/storio-archiver/legado/Bufalos/src/gui.py
- /home/user/storio-archiver/legado/Bufalos/src/config.py
- /home/user/storio-archiver/legado/Bufalos/src/logger.py
- /home/user/storio-archiver/legado/Bufalos/src/test_ssh.py
- /home/user/storio-archiver/legado/Bufalos/BufalosArchiver.spec
- /home/user/storio-archiver/legado/Bufalos/config.ini.example
