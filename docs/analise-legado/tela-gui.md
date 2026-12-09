# Análise do legado: tela-gui

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

# Relatório: `gui.py` (Tkinter, 1314 linhas)

Arquivo: `/home/user/storio-archiver/legado/Bufalos/src/gui.py`. Para conferir os contratos, também li trechos de `config.py`, `logger.py`, `main.py`, `lto_writer.py`, `scanner.py` e `spreadsheet_reader.py` na mesma pasta.

## 1. Índice

| Linha | Assinatura | Resumo |
|---|---|---|
| 1-20 | imports | Importa tkinter (ttk, messagebox, scrolledtext, filedialog), threading, queue, `logger`, `config`, `run_backup_flow` (main), `FolderScanner`, `SpreadsheetReader`, `LTOWriter` e `P5Tracker`. Faz `sys.path.append` do diretório do arquivo (l.13). `re` é importado e não é usado. |
| 22 | `class BufalosLTOApp` | Única classe: a janela principal com 2 abas e o monitor P5. |
| 23 | `__init__(self, root)` | Calcula o tamanho e a posição da janela, inicializa o estado, cria estilos e widgets, registra o callback do logger, inicia `poll_queue` e agenda `auto_start_if_scheduler` com `after(800)`. |
| 79 | `auto_start_if_scheduler(self)` | Se o agendador está ativo e não há thread, inicia a gravação LIVE automaticamente, sem confirmação. |
| 84 | `create_time_mask(self, string_var)` | Aplica uma máscara HH:MM via `trace_add("write")`. |
| 85 | `  on_change(*args)` (interna) | Filtra dígitos (máx. 4), limita a hora a 23 e o minuto a 59, insere ":" e salva automaticamente quando o texto chega a 5 caracteres. |
| 108 | `gui_log_handler(self, log_line, level)` | Callback do logger. Coloca `("LOGGER_LINE", {...})` na fila. |
| 112 | `setup_styles(self)` | Tema `clam` com paleta escura (Catppuccin). |
| 168 | `create_widgets(self)` | Cabeçalho, botão de inspetor (só com DEBUG) e Notebook com 2 abas. |
| 203 | `create_archiver_tab(self, parent)` | Aba de Gravação: card de configuração, agendador, status/estatísticas, botões e console de log. |
| 340 | `create_autolog_tab(self, parent)` | Aba de Varredura: textpad, opção de subpastas, botões, progresso, Treeview e barra de ações. |
| 495 | `paste_from_clipboard(self)` | Cola o conteúdo do clipboard no fim do textpad, seguido de `"\n"`. Erros são engolidos. |
| 502 | `clear_scan_input(self)` | Apaga o textpad. |
| 505 | `on_tree_click(self, event)` | Um clique na coluna `#1` (Sel) de uma célula alterna a seleção da linha. |
| 513 | `on_tree_double_click(self, event)` | Um duplo clique em qualquer coluna alterna a seleção do item focado. |
| 518 | `toggle_row_selection(self, item_id)` | Inverte `rec["selected"]` (o iid é o índice em `scan_results`) e atualiza a linha e os contadores. |
| 529 | `sort_by_column(self, col)` | Ordena `scan_results` (asc/desc alternados), põe ▲/▼ no cabeçalho e re-renderiza. |
| 552 | `  sort_key(rec)` (interna) | Chave de ordenação por coluna. Datas aceitam 4 formatos e tamanhos usam os bytes. |
| 584 | `refresh_treeview_from_results(self)` | Recria todas as linhas preservando o scroll vertical e atualiza os contadores. |
| 623 | `update_tree_row(self, idx)` | Atualiza os valores e a tag de uma linha. |
| 648 | `set_all_selected(self, selected)` | Marca ou desmarca todas as linhas. |
| 654 | `toggle_all_selection(self)` | Inverte tudo. **Código morto**: nada chama este método. |
| 658 | `select_unlogged_p5(self)` | Marca as linhas com `not is_p5_indexed` e **desmarca** as demais. |
| 664 | `select_not_in_sheet(self)` | Marca as linhas com `not in_sheet` e desmarca as demais. |
| 670 | `update_selection_counters(self)` | Mostra "Selecionadas: X / Y" e habilita/desabilita o botão de adicionar. |
| 679 | `start_scan_and_compare(self)` | Valida a entrada e dispara a thread de varredura. |
| 697 | `  worker()` (interna) | Lê a planilha, cria `LTOWriter`/`FolderScanner`, chama `scan_and_compare` e põe o resultado na fila. |
| 726 | `  prog_cb(pct, max_pct, msg)` | Coloca `SCAN_PROGRESS` na fila (`max_pct` é ignorado). |
| 743 | `add_selected_to_spreadsheet(self)` | Pede confirmação e dispara uma thread que chama `append_autologagem_rows`. |
| 760 | `  worker()` (interna) | Insere as linhas e coloca `INSERT_COMPLETE` na fila. |
| 774 | `export_scan_to_csv(self)` | Exporta CSV (`;`, UTF-8 com BOM) e copia o TSV para o clipboard. |
| 876 | `log_message(self, message, level="info")` | Escreve no console da GUI com uma tag de cor (não grava em arquivo). |
| 884 | `on_toggle_processar_logado(self)` | Chama `config.set_processar_logado` e registra no log. |
| 890 | `on_toggle_scheduler(self)` | Chama `config.set_scheduler_config(enabled)` e registra no log. |
| 896 | `on_sched_time_changed(self, event=None)` | Chamado em FocusOut/Return. Chama `save_scheduler_times`. |
| 899 | `save_scheduler_times(self)` | Persiste início/fim/ativo no config.ini, ou avisa que o horário é inválido. |
| 909 | `start_dryrun(self)` | Chama `start_process(dry_run=True)`. |
| 912 | `start_live(self)` | Pede confirmação e chama `start_process(dry_run=False)`. |
| 921 | `start_process(self, dry_run, auto_triggered=False)` | Desabilita os botões, salva o agendador, limpa o log, zera as estatísticas e dispara a thread de `run_backup_flow`. |
| 944 | `  thread_target()` / `event_cb` (internas) | Executa o fluxo e repassa os eventos para a fila. Em caso de exceção, emite `FINISHED` com `critical_error`. |
| 957 | `format_eta(self, seconds) -> str` | `<=0` dá "Finalizado"; senão `HH:MM:SS` se houver horas, ou `MM:SS`. |
| 966 | `poll_queue(self)` | Esvazia a fila e se reagenda com `after(100)`. |
| 977 | `process_event(self, event_type, data)` | Despachante de todos os eventos para a UI. |
| 1137 | `open_p5_inspector_window(self)` | Abre (ou traz à frente) o Toplevel "Monitor P5". |
| 1232 | `  copy_commands()` | Copia o texto dos comandos Tcl para o clipboard. |
| 1248 | `  update_inspector()` | Lê `P5Tracker.get_snapshot()` a cada 1 s e atualiza os labels e os 3 textos. |
| 1308 | `run_gui()` | Cria `tk.Tk()`, instancia o app e chama `mainloop`. |
| 1313 | `if __name__ == "__main__"` | Chama `run_gui()`. |

## 2. Inventário de tela

### Janela principal (l.23-41)
- Título: "Bufalos LTO Archiver - Painel de Controle e AutoLogagem".
- Tamanho: 1320x820 se a tela tiver largura >=1360 e altura >=900; senão `max(1080, min(sw-40,1280))` x `max(680, min(sh-80,780))`. Fica centralizada.
- `minsize(1080,680)`, redimensionável, fundo `#1e1e2e`.
- Atenção: o mínimo de 1080x680 **não cabe em 800x600**.

### Cabeçalho (l.170-188)
- Label "BUFALOS LTO ARCHIVER" (Header).
- Subtítulo "Automação de Arquivamento LTO via Archiware P5 & Integração Google Sheets (v2.1.6)". A versão está fixa no código.
- Botão "🖥️ Ver Comandos P5 em Tempo Real" (Primary), **só com `config.DEBUG`**. Abre `open_p5_inspector_window`.

### Notebook (l.191-201)
- Aba 1: "  Gravação & Monitoramento LTO  ".
- Aba 2: "  Varredura & AutoLogagem  ".

### Aba 1: Gravação & Monitoramento

**Card "Configurações Carregadas"** (grid, l.204-268). Os valores são estáticos, lidos do `config` no momento da construção:
- "P5 Server (IP):" mostra `config.P5_IP`.
- "Volume de Destino:" mostra `config.P5_VOLUME`.
- "Conexão SSH:" mostra `Ativa ({SSH_USER}@{SSH_HOST})` se `USE_SSH`, senão "Inativa (Local / AWSock)".
- "Página da Planilha:" mostra `config.SPREADSHEET_PAGE`.
- "Planilha ID:" mostra os 25 primeiros caracteres do ID + "...". Expõe parte do ID na tela.
- Checkbox "Processar Logado" (`var_processar_logado`, inicial `config.PROCESSAR_LOGADO`). Chama `on_toggle_processar_logado`.
- Checkbox "Agendador Ativo" (`var_scheduler_enabled`, inicial `config.SCHEDULER_ENABLED`). Chama `on_toggle_scheduler`.
- "De:" Entry `ent_sched_start` (largura 6, máscara HH:MM). FocusOut/Return chama `on_sched_time_changed`.
- "Até:" Entry `ent_sched_end`, com o mesmo comportamento.
- Botão "Salvar Horário" (Secondary). Chama `save_scheduler_times`.

**Card de status** (l.270-302):
- `lbl_current_item_title`: inicial "Item Atual: Nenhum em execução".
- `lbl_status_msg`: inicial "Aguardando início do processo...".
- `progress_bar`: determinada, 0-100, representa o progresso do item atual.
- Estatísticas em grid de 4 colunas:
  - "Progresso Geral": `lbl_overall_progress`, inicial "0 / 0 (0%)".
  - "Tamanho / Arquivos": `lbl_files_scanned`, inicial "-- / --".
  - "Velocidade de Gravação": `lbl_write_speed`, inicial "0.0 MB/s".
  - "Tempo Restante (ETA)": `lbl_eta`, inicial "Aguardando...".

**Botões de controle** (l.304-315):
- "Simular Gravação (Dry Run)" (Primary). Chama `start_dryrun`. **Só é exibido com DEBUG**, mas é criado e tem o estado alterado sempre.
- "Iniciar Gravação Real (LIVE)" (Live, vermelho). Chama `start_live`.
- "Fechar" (Secondary, à direita). Chama `root.quit`. Apesar do nome da variável (`btn_cancel`), não cancela nada: fecha o app.

**Console** (l.317-338):
- Label "Console de Logs (ingest.log)".
- `ScrolledText` em Consolas 9, quebra por palavra, somente leitura (state desabilitado fora das escritas).
- Tags de cor: info `#cdd6f4`, warning `#f9e2af`, error `#f38ba8`, success `#a6e3a1`, debug `#89b4fa`.

### Aba 2: Varredura & AutoLogagem

**Card de entrada** (l.344-412):
- Título "Entrada de Pastas para Comparação (Textpad)".
- Dica: "Cole uma pasta base (ex: Y:\01_CLIENTE_A) para varrer todas as subpastas, ou cole caminhos diretos linha a linha."
- `txt_scan_input`: ScrolledText de 4 linhas.
- Checkbox "Varrer subpastas de 1º nível (Pasta Raiz/Mãe)" (`var_expand_subdirs`, padrão True, **não persistido**).
- Hint: "• Marcado: lista cada subpasta contida (ex: Y:\01_CLIENTE_A).  • Desmarcado: trata o caminho exatamente como a pasta do projeto."
- Botões:
  - "🔍 Escanear e Comparar com P5 e Planilha" (Primary). Chama `start_scan_and_compare`.
  - "Colar da Área de Transferência". Chama `paste_from_clipboard`.
  - "Limpar". Chama `clear_scan_input`.
  - "🖥️ Ver Comandos P5" (à direita, **só com DEBUG**). Chama `open_p5_inspector_window`.
- `lbl_scan_status`: inicial "Pronto para escanear.".
- `scan_progress_bar`: 0-100.

**Card de tabela** (l.415-493):
- Título "Resultado da Comparação & Seleção para AutoLogagem".
- Treeview `tree_scan`: `show="headings"`, `selectmode="browse"`, scrollbars vertical e horizontal. Colunas (id, cabeçalho, largura, alinhamento):

| id | Cabeçalho | Largura | Alinh. | Campo do registro |
|---|---|---|---|---|
| sel | "[✓] Sel" | 55 fixa | center | `selected` → "[✓]" / "[  ]" |
| folder | "Pasta / Projeto" | 230 | w | `folder_name` |
| p5_status | "Status no P5" | 145 | center | `p5_status_str` |
| sheet_status | "Status na Planilha" | 115 | center | `sheet_status` |
| archive_date | "Data Archive" | 110 | center | `archive_date` (padrão "--") |
| archive_size | "Tam. Archive" | 135 | e | `archive_size` (string já formatada pelo scanner) |
| tape | "Fita / Job" | 110 | center | `lto_tape` |
| size | "Tam. Origem" | 135 | e | `size` (string formatada) |
| path | "Caminho Completo (Windows)" | 250 | w | `local_path` |

- Clique no cabeçalho chama `sort_by_column`.
- Tags de cor da linha: `indexed` verde, `not_indexed` amarelo, `error` vermelho. `in_sheet` (azul) e `selected_row` são configuradas mas **nunca usadas**.
- Eventos: `<Button-1>` chama `on_tree_click`; `<Double-1>` chama `on_tree_double_click`.

**Barra de ações** (l.465-493):
- "Selecionar Não Logadas no P5". Chama `select_unlogged_p5`.
- "Selecionar Não Cadastradas". Chama `select_not_in_sheet`.
- "Marcar Todas" / "Desmarcar Todas". Chamam `set_all_selected(True/False)`.
- "📄 Exportar CSV". Chama `export_scan_to_csv`.
- `lbl_selection_summary`: "Selecionadas: 0 / 0".
- "✨ Adicionar Selecionadas na Planilha (Status: AutoLogagem)" (Success, à direita). Chama `add_selected_to_spreadsheet`. Começa **habilitado** até o primeiro `update_selection_counters`.

### Toplevel "Monitor de Comandos & Status do Archiware P5 (Tempo Real)" (l.1137-1306)
- Janela de 860x650. É única: se já existir, recebe `lift` + `focus_force`.
- Card "Status em Tempo Real do Archiware P5":
  - `lbl_action`: inicial "Ocioso", depois "Ação: {current_action}".
  - "Servidor: {P5_IP} | Volume: {P5_VOLUME}".
  - `lbl_time_info`: "Última atividade: Nenhuma ainda", depois "Última atividade: {t} | Status: {last_status}" ou "Aguardando primeira execução de comando P5...".
  - `lbl_job_info`: "⚡ Job Ativo: #{id} | Status: {status} | Progresso: {progress_pct}% | Velocidade: {throughput_mb} MB/s" ou "Nenhum Job de arquivamento gravando no momento.".
- Notebook com 3 abas de ScrolledText (editáveis, não ficam desabilitadas):
  - "  Últimos Comandos Gerados (Tcl / nsdchat)  ": texto verde. Cabeçalho `# Comandos Tcl enviados via nsdchat ({t}):` ou o texto padrão "# Nenhum comando executado ainda nesta sessão.\n# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.".
  - "  Última Resposta do P5 (stdout)  ": `# Resposta recebida do P5 ({t}):` ou "# Nenhuma saída registrada ainda.".
  - "  Histórico Recente de Comandos  ": cada item no formato `[time] Ação: {action} | Status: OK/FALHA`, seguido de até 5 comandos `    > cmd`, depois `    ... (+N comandos)` se houver mais, e uma linha de 70 "-". Se vazio, "# Histórico vazio.".
- Rodapé:
  - Label "🟢 Atualização Automática Ativa (1s)".
  - "📋 Copiar Comandos Tcl". Mostra o messagebox "Copiado" / "Comandos Tcl copiados para a área de transferência!".
  - "Fechar". Chama `win.destroy`.

### Messageboxes e diálogos

| Onde | Tipo | Título | Texto |
|---|---|---|---|
| l.682 | warning | "Entrada Vazia" | "Por favor, cole uma pasta base ou caminhos de pastas a verificar." |
| l.746 | info | "Nenhuma Seleção" | "Nenhuma pasta foi selecionada para inserção." |
| l.749 | askyesno | "Confirmação de Inclusão" | "Deseja adicionar {n} pasta(s) à planilha com status 'AutoLogagem'?\n\nElas ficarão disponíveis para o fluxo automático de gravação." |
| l.780 | warning | "Aviso" | "Nenhum resultado de varredura disponível para exportar." |
| l.792 | asksaveasfilename | "Exportar Varredura como CSV ({export_msg})" | Arquivo inicial `varredura_bufalos_YYYYmmdd_HHMMSS.csv`; filtros CSV e Todos. |
| l.862 | info | "Exportação Concluída" | Caminho, total exportado e aviso do clipboard. |
| l.873 | error | "Erro na Exportação" | "Falha ao salvar o arquivo CSV:\n{e}" |
| l.913 | askyesno | "Confirmação de Execução Real" | "ATENÇÃO: Você está prestes a iniciar a gravação REAL no servidor LTO Archiware P5.\n\nDeseja prosseguir com a gravação LIVE?" |
| l.1067 | info | "Processo Concluído" | Sucesso, com itens arquivados e erros. |
| l.1070 | info | "Sem Pendências" | Status que foram considerados. |
| l.1072 | error | "Erro Crítico" | "Ocorreu um erro impeditivo no processo..." |
| l.1109 | error | "Erro na Varredura" | — |
| l.1118 | info | "AutoLogagem Concluída" | — |
| l.1134 | error | "Erro ao Inserir" | — |

Não há barra de menus.

## 3. Ações do usuário (caminho de chamadas)

**Gravação LIVE**
1. Botão chama `start_live` (l.912), que pede confirmação e chama `start_process(False)`.
2. `start_process` desabilita os 2 botões, salva o agendador, limpa o log, zera os contadores e cria `Thread(daemon)` com `thread_target`.
3. `thread_target` chama `main.run_backup_flow(dry_run=False, event_callback=event_cb)`. Não passa `sheet_write` nem `ignore_schedule`, que ficam com o padrão False.
4. `event_cb` faz `self.queue.put((type, data))`. `poll_queue` (100 ms) chama `process_event`.

**Dry Run** (só com DEBUG)
- Igual à gravação LIVE, sem confirmação e com `dry_run=True`.

**Auto-start**
- `after(800)` chama `auto_start_if_scheduler`.
- Se `var_scheduler_enabled` e não há `running_thread`, registra o log de sucesso e chama `start_process(False, auto_triggered=True)`. É LIVE e sem confirmação.
- `auto_triggered` não é usado dentro de `start_process`.

**Eventos de `run_backup_flow` tratados em `process_event`**

| Evento | Payload | Efeito na UI |
|---|---|---|
| `START` | `total_items` | Guarda `total_items` e mostra "0 / N (0%)". |
| `START_ITEM` | `index`, `path` | Título "Item Atual: {nome}"; status "Item {i} de {N} sendo processado..."; barra = 0; geral `(i-1)/N`. |
| `SCANNING` | `files`, `size` (bytes) | "{GB:.1f} GB / {files} arq" (GB = /1024³); status "Escaneando pasta local: {files} arquivos encontrados...". |
| `JOB_SUBMITTED` | `job_id` | "Arquivamento P5 iniciado. Monitorando Job: {id}". |
| `JOB_PROGRESS` | `pct`, `elapsed`, `eta`, `speed` (vindo de `lto_writer` l.573/723) | Barra = pct; "{speed:.1f} MB/s"; ETA via `format_eta`; "Gravando para fita: {pct}% concluído (Decorridos: {elapsed}s)". |
| `ITEM_COMPLETE` | `index`, `path`, `status` | Barra 100; velocidade 0.0; ETA "Finalizado". Status em ("Concluido", "Concluido com Alerta") conta como sucesso; qualquer outro ("erro", "Erro", ...) conta como erro. Geral `i/N`. |
| `WAITING_SCHEDULE` | `start`, `end`, `now` + uma das flags `paused_in_loop`, `idle_waiting`, `cycle_complete`, `connection_error`, `sheet_error` (main.py l.128-392) | Título "Item Atual: Agendador Ativo (Monitoramento 24/7)"; texto de status conforme a flag (ver item 7); velocidade "Em Espera (Agendado)"; ETA "Início/Checagem às {start}". |
| `FINISHED` | `status` ∈ success / no_work / critical_error, `success_count`, `error_count` | Reabilita os botões; mostra o messagebox correspondente; "Processamento finalizado."; título padrão. |
| `LOG` | — | Emitido por main.py l.108 e **ignorado** (cai fora do if/elif). O log chega por outra via, o callback do logger. |

**Varredura**
1. `start_scan_and_compare` lê o texto completo (strip). Se vazio, mostra o warning.
2. Desabilita o botão Escanear e o botão Adicionar; zera a barra; mostra "Conectando à planilha e catálogo P5..."; limpa a árvore e `scan_results`; lê `expand_subdirs`.
3. A thread `worker`:
   - `SpreadsheetReader(spreadsheet_id, page_name, credentials_path).read_data()`.
   - `LTOWriter(p5_config={14 chaves: ip, user, password, volume, nsdchat_path, use_ssh, ssh_host, ssh_port, ssh_user, ssh_password, ssh_key_path, ssh_use_sudo, ssh_use_awsock, ssh_nsdchat_path}, dry_run=False)`.
   - `FolderScanner(writer=writer, dry_run=False).scan_and_compare(text_input, df_sheet=df, progress_callback=prog_cb, expand_subdirs=...)`.
   - No `finally`: `writer.close()`.
4. Eventos devolvidos pela fila:
   - `SCAN_PROGRESS` (pct, msg) atualiza a barra e o label.
   - `SCAN_COMPLETE` (results) reabilita o botão, guarda os resultados e mostra "Varredura concluída: {total} pastas analisadas | {logados} já arquivadas/logadas | {total-logados} pendentes ({in_sheet} na planilha)." Também reseta a ordenação e os cabeçalhos e chama `refresh_treeview_from_results`.
   - `SCAN_ERROR` (error) chama `logger.error` no worker; na UI, reabilita o botão, mostra "Erro na varredura: {e}" e o messagebox.

**Campos de registro que a GUI consome**
- `selected`, `folder_name`, `p5_status_str`, `sheet_status`, `archive_date`, `archive_size`, `archive_size_bytes`, `lto_tape`, `size`, `size_bytes`, `local_path`, `is_p5_indexed`, `in_sheet`, `file_count`, `p5_path`.

**Adicionar à planilha**
1. `add_selected_to_spreadsheet` filtra `selected`, pede confirmação, desabilita o botão e mostra "Inserindo {n} linhas na planilha...".
2. A thread chama `SpreadsheetReader(...).append_autologagem_rows(selected_items)` e recebe `(success, count, msg)`.
3. Envia `INSERT_COMPLETE`. Em exceção, envia `success=False` com a mensagem.
4. Na UI, o botão volta a "normal".
   - Sucesso: messagebox; status "{count} linhas inseridas com status AutoLogagem com sucesso."; nas linhas selecionadas aplica `in_sheet=True`, `sheet_status="AutoLogagem"`, `selected=False`; atualiza as linhas e os contadores.
   - Falha: messagebox; "Falha na inserção: {msg}".

**Exportar CSV** (síncrono, na thread da UI)
- Se houver selecionados, exporta só eles; senão, todos.
- Cabeçalhos: "Pasta / Projeto", "Status P5", "Status Planilha", "Data Archive", "Tam. Archive (Bytes)", "Fita / Job", "Tam. Origem (Bytes)", "Arquivos", "Caminho Completo (Windows)", "Caminho P5".
- Bytes: viram string vazia se forem <=0.
- CSV: todas as células entre aspas duplas, aspas internas duplicadas, separador `;`, `utf-8-sig`, `newline=""`, fim de linha `\n`.
- Clipboard: TSV com tab e quebra de linha trocados por espaço; o cabeçalho não leva aspas.
- No sucesso, chama `log_message("[VARREDURA] ... exportadas para CSV: {path}.", "success")`.

**Configuração**
- Ver item 5.

**Monitor P5**
- Só leitura: lê `P5Tracker.get_snapshot()` (métodos de classe, estado global em `lto_writer.py` l.28-97) a cada 1 s.
- Chaves usadas: `current_action`, `active_job_id`, `active_job_info{status, progress_pct, throughput_mb}`, `last_command_time`, `last_status`, `last_commands`, `last_output`, `history[{time, action, success, commands}]`.
- Os textos só são redesenhados quando `last_command_time` muda (usa `last_rendered_cmd_time` como célula mutável).

## 4. Estado e concorrência

**Atributos**
- `queue` (`queue.Queue`): canal único entre threads e UI.
- `running_thread`, `scan_thread`.
- `total_items`, `success_count`, `error_count`, `start_time`. `start_time` é gravado e **nunca lido**.
- `scan_results` (lista de dicts, mutável, também guarda a seleção), `sort_column`, `sort_descending`, `tree_headings`.
- `p5_inspector_win` (criado sob demanda).

**Threads**
- Thread daemon de gravação: `running_thread`.
- Thread daemon de varredura: `scan_thread`.
- Thread daemon de inserção: anônima.
- Os workers nunca tocam nos widgets, só usam a fila.
- O callback do logger também passa pela fila, de modo que logs gerados em qualquer thread são thread-safe.

**Timers**
- `poll_queue`: `after(100)`, permanente.
- `auto_start_if_scheduler`: `after(800)`, uma vez.
- `update_inspector`: `win.after(1000)`, enquanto a janela existir.

**Cancelamento e pausa**
- **Não existe.** Não há flag de cancelamento, botão Parar nem `join`.
- A pausa é feita pelo backend: `run_backup_flow` lê `config.SCHEDULER_*` (variáveis globais do módulo) a cada laço. Mudanças feitas na GUI (checkbox ou horários) **afetam o fluxo em execução** ao vivo.
- Com o agendador ativo, o fluxo nunca emite `FINISHED`: ele dorme 5 s, ou 300 s em erro/fila vazia/ciclo completo, e continua. Portanto os botões LIVE/Dry ficam desabilitados para sempre e `running_thread` nunca volta a None.

**Habilitação por estado**

| Estado | Efeito |
|---|---|
| Gravação em execução | LIVE e Dry desabilitados. Reabilitados só no `FINISHED`. |
| Varredura | Escanear e Adicionar desabilitados. `SCAN_COMPLETE`/`SCAN_ERROR` reabilita Escanear; Adicionar depende da seleção. |
| Inserção | Adicionar desabilitado até `INSERT_COMPLETE`. |
| Sem seleção | Adicionar desabilitado (`update_selection_counters`). |

- Nada impede escanear enquanto a gravação roda. Nesse caso existem dois `LTOWriter`/sessões SSH simultâneos, e o `P5Tracker` global fica compartilhado.
- Nada impede ordenar ou selecionar durante a inserção.

## 5. Configuração na GUI

**Leitura (estática, na construção)**
- `P5_IP`, `P5_VOLUME`, `USE_SSH`, `SSH_USER`, `SSH_HOST`, `SPREADSHEET_PAGE`, `SPREADSHEET_ID`, `PROCESSAR_LOGADO`, `SCHEDULER_ENABLED`, `SCHEDULER_START`, `SCHEDULER_END`, `DEBUG`.

**Usadas no worker de varredura**
- `SPREADSHEET_ID`, `SPREADSHEET_PAGE`, `GOOGLE_CREDS_PATH`, `P5_USER`, `P5_PASSWORD`, `NSDCHAT_PATH`, `SSH_PORT`, `SSH_PASSWORD`, `SSH_KEY_PATH`, `SSH_USE_SUDO`, `SSH_USE_AWSOCK`, `SSH_NSDCHAT_PATH`.
- Existem senhas e credenciais no config; os valores não são reproduzidos aqui.

**Gravação**
- `config.set_processar_logado(bool)` (config.py l.122): atualiza a global e persiste no config.ini.
- `config.set_scheduler_config(enabled, start=None, end=None)` (config.py l.148): atualiza as globais e reescreve a seção `[Scheduler]` (`scheduler_enabled`, `scheduler_start`, `scheduler_end`). É chamada a partir de:
  - o toggle do checkbox (só `enabled`);
  - `save_scheduler_times` (botão Salvar Horário, FocusOut ou Return em cada Entry, e a máscara quando o texto atinge 5 caracteres);
  - `start_process` (sempre, antes de rodar).

**Fora da tela**
- `DEBUG` só controla a visibilidade (Dry Run e os botões do inspetor). Não há controle na GUI para alterá-lo, embora `config.set_debug` exista (config.py l.72).
- `expand_subdirs` não é persistido.

## 6. Log na GUI

- O logger central (`logger.py`) formata a linha como `dd-mm-YYYY - HH-MM-SS -> [LEVEL] simple | [DEV: complex]`, grava em `ingest.log` (com lock) e chama `gui_callback(line, LEVEL_MAIÚSCULO)`. Se não houver callback, imprime no stdout.
- A GUI registra o callback em l.72. Daí: `gui_log_handler` → fila `LOGGER_LINE` → `log_message(line, level)`.
- `log_message` converte o nível para minúsculas e mapeia para uma tag (info/warning/error/success/debug; qualquer outro vira info). Insere no fim, rola até o fim e mantém o widget desabilitado.
- Níveis: INFO, SUCCESS, WARNING, ERROR, DEBUG.
- **Não há filtro** por nível, busca, limite de linhas (cresce sem fim) nem timestamps próprios.
- O log é **limpo** a cada `start_process`.
- Mensagens geradas pela própria GUI via `log_message` direto ([AGENDADOR 24/7], [CONFIG], [VARREDURA], [ERRO] de exportação CSV) **não vão para o ingest.log**.
- Toggles e salvamentos de config geram duas linhas: a da GUI ([CONFIG]) e a do `logger.info` dentro do `config`, que vai para o arquivo.
- O evento `LOG` do main é descartado, o que evita duplicação, porque o main já chama `logger.log`.

## 7. Acoplamentos e comportamentos sutis a preservar ou extrair

**Montagem e regras de negócio dentro da GUI**
- O dicionário `p5_config` é montado na GUI (l.706-721). Deveria ser uma fábrica no backend, que o main também usa.
- A orquestração da varredura (leitura da planilha, `LTOWriter`, `FolderScanner`, `close`) está na GUI. Deve virar um serviço de backend.
- O CSV/TSV de exportação é gerado na GUI (formato descrito no item 3). Mover para o backend.
- Classificação da linha: `is_p5_indexed` → verde; senão, se `"Erro" in p5_status_str` (substring, sensível a maiúsculas) → vermelho; senão amarelo.
- Sucesso de item é decidido pela string exata `status in ("Concluido", "Concluido com Alerta")`, sem acento.
- Atualização otimista após a inserção: `in_sheet=True`, `sheet_status="AutoLogagem"`, desmarcar. Não relê a planilha.
- Texto de status do "Processar Logado": "'Processar', 'AutoLogagem' e 'Logado'" ou "'Processar' e 'AutoLogagem'" (l.887). No `FINISHED no_work` usa "ou" no lugar de "e" (l.1069). Essa regra duplica a de `main.py` l.226-235.

**Formatação e validação**
- Máscara de horário: só dígitos, até 4; dois dígitos de hora >23 viram "23"; minuto >59 vira "59" (só com 4 dígitos); ":" inserido depois de 2 dígitos. Valores parciais como "2" ou "21:3" podem ser gravados via FocusOut, porque `save_scheduler_times` só checa se não está vazio. Não há validação de formato completo.
- Ordenação:
  - `archive_date` tenta `%d/%m/%Y %H:%M`, `%d/%m/%Y`, `%Y-%m-%d %H:%M`, `%Y-%m-%d`; vazio ou "--" vale 0.
  - Tamanhos ordenam por `*_bytes`.
  - Textos em minúsculas.
  - Repetir o clique na coluna inverte a ordem; trocar de coluna volta para ascendente.
  - Seta " ▲"/" ▼" anexada ao cabeçalho.
  - A ordenação reordena o próprio `scan_results`, e o iid passa a ser o novo índice.
- `refresh_treeview_from_results` preserva o `yview[0]`.
- `format_eta`: `<=0` dá "Finalizado"; `HH:MM:SS` se tiver horas; senão `MM:SS`.
- Tamanho no `SCANNING`: GB = bytes/1024³, 1 casa decimal, texto "GB / N arq".
- Porcentagem geral: `int((i-1)/N*100)` no início do item e `int(i/N*100)` no fim.
- Textos do `WAITING_SCHEDULE` (l.1047-1054), na ordem de prioridade:
  1. paused_in_loop: "Horário limite ({end}) atingido. Aguardando retomada às {start}... ({now})"
  2. idle_waiting ou cycle_complete: "Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela {start}-{end} ({now})."
  3. connection_error ou sheet_error: "Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... ({now})"
  4. senão: "Fora da janela de gravação ({start} às {end}). Aguardando início às {start}... ({now})"
  - Valores padrão: start "21:00", end "06:00".

**Seleção e entrada**
- Seleção: clique simples só na coluna 1; duplo clique em qualquer coluna. Um duplo clique na coluna 1 alterna **duas vezes** (clique + duplo), e o efeito líquido depende da ordem dos eventos do Tk.
- `select_unlogged_p5` e `select_not_in_sheet` **substituem** a seleção inteira; não somam.
- A entrada da varredura é o texto bruto: o parsing de linhas e caminhos fica em `scanner.scan_and_compare`.
- Colar adiciona `"\n"` ao fim.

**Dependências do P5 e do fluxo**
- O monitor P5 depende do estado global de classe `P5Tracker`. No novo app precisa de um endpoint ou stream (polling de 1 s ou SSE).
- Auto-start LIVE sem confirmação 800 ms após abrir, se o agendador está ativo. É crítico para a operação 24/7.
- `start_process` grava sempre o agendador com os valores das Entries antes de rodar.

## 8. Bugs e código morto

**Código morto**
- `toggle_all_selection` (l.654) nunca é chamado.
- Tags `in_sheet` e `selected_row` (l.458-459) nunca são aplicadas.
- `import re` sem uso.
- `self.start_time` gravado e nunca lido.
- Parâmetro `auto_triggered` sem uso.
- O arquivo `src/python` está vazio (0 bytes), na mesma pasta.

**Bugs**
- **Sem cancelamento.** Com o agendador ativo, `FINISHED` nunca chega e os botões ficam desabilitados permanentemente. Desativar o agendador durante a espera faz o fluxo seguir e rodar fora da janela.
- `running_thread` nunca é resetado. Por isso `auto_start_if_scheduler` só funciona uma vez (ele só roda no início, então o efeito é limitado).
- Em `thread_target`, se houver exceção, `success_count`/`error_count` são lidos da thread worker enquanto a UI os altera. É uma condição de corrida pequena.
- Exportar CSV: `rec.get("archive_size_bytes", 0) > 0` gera `TypeError` se o valor for `None`. A ordenação usa `or 0`, a exportação não.
- `START_ITEM`/`ITEM_COMPLETE` dividem por `total_items`: dá `ZeroDivisionError` se chegarem sem `START`.
- A máscara salva no config.ini a cada horário completo enquanto o usuário digita, e FocusOut/Return salvam de novo, o que produz várias gravações e várias linhas de log. Valores parciais podem ser persistidos.
- `btn_dryrun` é manipulado (configure state) mesmo sem estar visível; inofensivo.
- O botão "Fechar" usa `root.quit`, que encerra o mainloop sem encerrar o `writer` da thread de gravação (daemon). Uma gravação em andamento é abandonada sem aviso.
- Varredura e gravação podem rodar simultaneamente sem bloqueio, com duas conexões P5 e o `P5Tracker` misturado.
- A inserção na planilha não impede uma nova varredura, que substitui `scan_results`. A atualização otimista do `INSERT_COMPLETE` então seria aplicada a outros registros (os que estiverem `selected` no novo resultado).
- Os textos do Monitor P5 continuam editáveis pelo usuário.
- O console de log cresce sem limite.
- O ID da planilha é exibido parcialmente na tela, e o `p5_config` (com senhas) é logado em `main.py` l.186/197 (`f"p5_config={p5_config}"`). É um vazamento de credenciais no `ingest.log`, fora deste arquivo mas disparado pelo fluxo que a GUI inicia.
- `minsize(1080,680)` é incompatível com o requisito de 800x600.

---

# Revisão de completude (omissões e erros do relatório acima)

## 1. OMISSÕES

**Janela, inicialização e fechamento**
- `gui.py:23-41`: a janela não tem `protocol("WM_DELETE_WINDOW", ...)`. O X da janela usa o destroy padrão do Tk e o botão "Fechar" usa `root.quit` (l.314). Nenhum dos dois pergunta nada, para o fluxo ou fecha o `writer`.
- `gui.py:45-50, 1141`: `p5_inspector_win` não é inicializado no `__init__`. A existência é testada com `hasattr` em l.1141.
- `gui.py:72`: o callback do logger só é registrado depois de `setup_styles`/`create_widgets`. Logs emitidos antes disso (por exemplo, no import de `config`) vão para o stdout e não aparecem na tela (`logger.py:72-74`).

**Auto-start (bug não listado)**
- `gui.py:81-82` e `930-932`: `auto_start_if_scheduler` escreve "[AGENDADOR 24/7] O agendador está ATIVO. O sistema entrou automaticamente em modo de vigilância e gravação LTO sem necessidade de clicar em 'Iniciar Gravação Real'." (tag success). Logo em seguida, no mesmo callback, chama `start_process`, que apaga o console. A mensagem some antes de ser exibida e também não vai para o `ingest.log`.
- `gui.py:890-894`: ligar o agendador com o app parado não inicia o fluxo. O auto-start só acontece uma vez, 800 ms depois da abertura.

**Máscara de horário**
- `gui.py:102-105`: o `string_var.set(formatted)` dentro de `on_change` dispara o trace de novo, de forma recursiva. Quando o valor tem 5 caracteres, `save_scheduler_times` roda duas vezes por tecla (na chamada interna e na externa).
- `gui.py:252-253, 260-261`: o valor inicial vindo do config é atribuído no construtor do `StringVar`, antes do trace. Por isso ele não passa pela máscara e um valor inválido no config.ini aparece como está.
- `gui.py:104`: o guard `hasattr(self,'ent_sched_start') and hasattr(self,'ent_sched_end')` evita salvar durante a construção.
- `gui.py:254, 262`: os campos de horário são `tk.Entry` (não ttk), com fonte Segoe UI 10 bold, bg `#313244`, fg branco, `relief="solid"`, `bd=2` e texto centralizado.
- Com 3 dígitos o resultado é parcial: "234" vira "23:4". Só existe clamp do minuto com 4 dígitos.

**Textos exatos de log gerados pela GUI** (nenhum deles vai para o `ingest.log`)
- l.888: `[CONFIG] Opção 'Processar Logado' alterada para: {enabled}. Status considerados: {log_status}.` (info).
- l.894: `[CONFIG] Agendador {Ativado|Desativado}. Janela: {config.SCHEDULER_START} às {config.SCHEDULER_END}.` (info).
- l.905: `[CONFIG] Horário do Agendador salvo no config.ini: {start} às {end} (Ativo: {enabled}).` (info).
- l.907: `[CONFIG] Horário inválido fornecido para o agendador.` (warning).
- l.871: `[VARREDURA] {n} linhas exportadas para CSV: {filepath}.` (success).
- l.874: `[ERRO] Falha ao exportar CSV: {e}` (error).

**Textos exatos de `logger.error`** (estes vão para o arquivo)
- l.737: `Erro durante varredura e comparação: {e}`, com detalhe `exception={e}`.
- l.951: `Erro inesperado no fluxo principal da GUI: {e}`, com detalhe `exception={e}`.

**`start_process`** (l.925-928)
- Salva o agendador só se os dois campos estiverem preenchidos, e sem gerar log.
- Não reseta `lbl_current_item_title` nem `lbl_status_msg`.

**Textos completos dos messageboxes** (o relatório trazia "—" ou resumo)
- l.1067, "Processo Concluído": `Gravação concluída com sucesso!\n\nItens arquivados: {success}\nErros encontrados: {errors}`.
- l.1070, "Sem Pendências": `Não há nenhuma pasta ou arquivo pendente na planilha com status {status_desc}.`. O texto depende de `config.PROCESSAR_LOGADO` no momento em que o evento chega.
- l.1072, "Erro Crítico": `Ocorreu um erro impeditivo no processo.\n\nItens salvos com sucesso: {success}\nItens com erro: {errors}`. Vale para **qualquer** status diferente de `success`/`no_work`, não só `critical_error`.
- l.1109, "Erro na Varredura": `Não foi possível completar a varredura:\n{err_msg}`. O padrão de `err_msg` é "Erro desconhecido".
- l.1118-1122, "AutoLogagem Concluída": `Sucesso! {count} pasta(s) foram adicionadas à planilha com status 'AutoLogagem'.\n\nO fluxo de gravação automática já pode iniciar o arquivamento dessas pastas!`.
- l.1134, "Erro ao Inserir": `Falha ao adicionar linhas na planilha:\n\n{msg}`.
- l.862-869, "Exportação Concluída": `Arquivo CSV salvo com sucesso!\n\nDestino: {filepath}\nTotal exportado: {n} linha(s).\n\n📋 Os dados também foram copiados para a Área de Transferência!\nVocê pode colar diretamente (Ctrl+V) em qualquer tabela do Excel ou Google Sheets.`.
- Os messageboxes de exportação usam `parent=self.root`; os demais não têm parent.

**Eventos (`process_event`)**
- `FINISHED` (l.1058-1075):
  - Não zera a barra, a velocidade, o ETA nem o progresso geral; esses valores ficam com o último estado.
  - Os contadores exibidos vêm do payload do backend, não de `self.success_count`/`self.error_count`.
  - Os contadores da GUI só são usados no caminho de exceção (l.952).
- `ITEM_COMPLETE`: lê `path` (l.1022) e não usa.
- `START_ITEM` (l.990): usa `Path(path).name`. Se o backend rodar em Linux e receber um caminho Windows (`Y:\...`), aparece o caminho inteiro.
- `JOB_PROGRESS`: `f"{speed:.1f}"` e `format_eta(int(...))` dão exceção se `speed`/`eta` forem None ou string. `elapsed` é exibido cru, sem formatação.
- `WAITING_SCHEDULE`: não altera `progress_bar` nem `lbl_overall_progress`.
- `poll_queue` (l.966-975): uma exceção em `process_event` (ZeroDivisionError, TypeError) sai do callback, mas o `finally` reagenda o poll. O polling não morre: o evento é perdido, `task_done` não é chamado e os eventos restantes só são tratados no ciclo seguinte.

**Varredura e tabela**
- l.685-693: `start_scan_and_compare` limpa a árvore e `scan_results`, mas não chama `update_selection_counters`. Durante a varredura e depois de um `SCAN_ERROR`, `lbl_selection_summary` continua mostrando a contagem antiga.
- `SCAN_ERROR` (l.1105-1109) não reseta a barra de progresso, e o botão Adicionar continua desabilitado.
- `SCAN_COMPLETE` põe `scan_progress_bar` em 100 (l.1087).
- l.513-516: `on_tree_double_click` usa `tree.focus()`, sem checar a região. Um duplo clique em um **cabeçalho** (que também dispara a ordenação duas vezes) ou em área vazia alterna a linha que estiver com foco.
- l.534-535: `sort_by_column` não faz nada se não houver resultados; a seta não aparece.
- l.519-527: `toggle_row_selection` engole qualquer exceção.
- l.609-612: na árvore, campos ausentes viram "--". No CSV, `archive_date`/`lto_tape` ausentes viram "" e `file_count` vira "0" (l.834-838).

**Exportação**
- l.827-828: a comparação `> 0` fica **fora** do `try` (que começa em l.851). Um `TypeError` (None ou string) explode no callback do Tk sem messagebox nem log.
- O clipboard só é preenchido se o arquivo for salvo. Falhas no clipboard são silenciosas (l.856-860).
- O TSV não tem `\n` final.
- O nome de arquivo sugerido leva a marca "bufalos" (l.791), e deve ser renomeado.

**Monitor P5**
- l.1246 e `lto_writer.py:38`: `last_rendered_cmd_time` começa em `""` e `P5Tracker.last_command_time` também. Enquanto nenhum comando P5 for executado, os 3 textos ficam **em branco**. Os textos padrão ("# Nenhum comando executado ainda...", "# Nenhuma saída registrada ainda.", "# Histórico vazio.") são praticamente inalcançáveis.
- `last_command_time` tem resolução de segundos (`lto_writer.py:52`). Duas execuções no mesmo segundo não redesenham, e a segunda é perdida na tela.
- l.1248-1304: `update_inspector` não tem try/except. Se faltar uma chave no snapshot ou houver erro de formatação, o `after` não é reagendado e o monitor congela em silêncio, com o rótulo "🟢 Atualização Automática Ativa (1s)" fixo.
- l.1233-1237: `copy_commands` copia **todo** o conteúdo do texto, incluindo a linha de cabeçalho `# Comandos Tcl enviados via nsdchat (...)` e edições feitas pelo usuário. Se o texto estiver vazio, não faz nada.
- l.1174: `lbl_job_info` começa vazio.
- l.1162: `lbl_action` usa fonte 12 bold azul.
- Valores reais do backend que aparecem na tela:
  - `current_action` começa como "Ocioso (Aguardando tarefas)".
  - `last_status` é "Sucesso"/"Erro".
  - O histórico tem no máximo 30 itens, do mais novo para o mais antigo (`lto_writer.py:34-66`).
- `history_count` e `output` dos itens do histórico existem no snapshot e não são exibidos.
- A Toplevel não tem `minsize`, `transient` nem `grab`. Os 3 textos usam Consolas: 10, 10 e 9.

**Estilos** (necessário para o mapeamento de identidade visual)
- Estilos ttk definidos (l.112-166):
  - `Card.TFrame` (`#252538`), `CardTitle`, `CardLabel` (`#a6adc8`), `CardValue`.
  - `Header` (16 bold), `Subheader` (9 itálico).
  - `Card.TCheckbutton`, `SchedLabel`, `Sched.TCheckbutton` (verde).
  - `Primary`, `Success`, `Live`, `Secondary.TButton`.
  - `TProgressbar` (16 px, verde) e `Scan.Horizontal.TProgressbar` (12 px, azul).
  - Treeview com rowheight 24, Segoe UI 9 e seleção `#45475a`.
  - Aba selecionada do Notebook em `#313244` com texto azul.
- A fonte base é Segoe UI 10.

## 2. ERROS

- **Índice, l.32-33**: o relatório diz "1320x820 se a tela tiver largura >=1360 **e** altura >=900; senão ...". A largura e a altura são calculadas de forma **independente**: `win_w` depende só de `screen_w`, e `win_h` só de `screen_h`. A posição é `max(0, ...)`.
- **Seção 2, Console (l.322-332)**: o relatório diz "somente leitura (state desabilitado fora das escritas)". O `log_area` é criado com o estado `normal` e fica **editável pelo usuário** até o primeiro `log_message`, ou até `start_process`, que o desabilita.
- **Seção 3, `FINISHED`**: o relatório diz "status ∈ success / no_work / critical_error". O `else` (l.1071) trata qualquer outro valor como Erro Crítico, então o contrato não está fechado em 3 valores.
- **Seção 3, Monitor P5**: o relatório diz "Os textos só são redesenhados quando `last_command_time` muda" e lista os textos padrão como se aparecessem. Na prática eles nunca aparecem, porque o valor inicial é `""` dos dois lados (ver Omissões).
- **Seção 8, "Exportar CSV ... gera TypeError"**: o relatório está incompleto, não errado. Falta dizer que a exceção ocorre fora do `try` e que **não** mostra messagebox nem log.
- **Seção 5, "`save_scheduler_times` (... e a máscara quando o texto atinge 5 caracteres)"**: falta dizer que a máscara chama o salvamento **duas vezes** por alteração, por causa do trace recursivo.
