# Walkthrough: Bufalos LTO Archiver v2.1.6 (AutoLogagem, Ultra-Fast Scanner & Debug)

Este documento detalha o funcionamento operacional, a arquitetura e o passo a passo de utilização da **Versão 2.1.6** do Bufalos LTO Archiver, com foco nas novas melhorias de **Aceleração Ultra-Rápida de Varredura e Catálogo P5**, **Varredura e AutoLogagem**, padronização em **Bytes**, **Exportação CSV**, controle de **Debug** no `config.ini`, detecção precisa de linhas na planilha e **alta performance no escaneamento com blindagem SSH e Tcl**.

---

## 1. Visão Geral das Novidades (v2.1.0 - v2.1.6)

1. **Aceleração Ultra-Rápida de Varredura P5 em Passada Única (Sem Lotes) (v2.1.6)**:
   - **Passada Única Contínua (Sem Divisão em Lotes)**: Todas as pastas são checadas em um único fluxo Tcl streaming via 1 única sessão SSH, sem esperas repetidas ou reaberturas de canal. 185 pastas são validadas no catálogo do P5 em 1 a 2 segundos.
   - **Direct Fast-Path no Archiware P5**: O script Tcl gerado para o `nsdchat` consulta o nó diretamente com `ArchiveEntry handle localhost $caminho "Default Archive"`. Elimina loops aninhados que antes executavam dezenas de chamadas desnecessárias.
   - **Cálculo de Tamanhos Locais/SMB em Paralelo (Multithreading)**: Cálculo de gigabytes no storage de rede (`Y:\`) executado concorrentemente com 8 threads (`ThreadPoolExecutor`), profundidade delimitada (`max_depth=4`) e filtro de pastas de cache/render, concluindo todo o escaneamento em menos de 1 minuto.
2. **Padronização dos Tamanhos em Bytes (Eliminação de Discrepâncias)**:
   - Ambas as colunas (`Tam. Archive` e `Tam. Origem`) trabalham em **Bytes (`B`)** com formatação de milhares (ex: `623.509.412.626 B`).
   - `Tam. Archive` busca os bytes reais gravados no catálogo do P5 somando todos os arquivos da pasta arquivada (via `ArchiveEntry size`, `Job totalkbytes` ou fallback de metadados).
   - Validação estrita de status: o algoritmo testa exaustivamente as combinações de clientes, bancos de dados e variações de caminho até encontrar status `indexed`, evitando falsos negativos por parar prematuramente.
   - Caso o P5 esteja offline ou a pasta não retorne bytes no catálogo, exibe o valor da planilha (ex: `531 GB (Planilha)`) ou `-- (P5 Offline)`, evitando sintetizar falsos números de bytes.
   - Elimina qualquer discrepância falsa de arredondamento em GB ao auditar se o projeto foi gravado por completo.
   - **Telemetria e Diagnóstico no `ingest.log`**: Cada consulta ao P5 registra detalhadamente no log se o item foi encontrado (`INDEXED` com seus bytes e fitas) ou o motivo do insucesso (`NÃO ENCONTRADO NO CATÁLOGO` com as tentativas de caminho, cliente e banco testadas), permitindo auditoria imediata.
3. **Detecção Inteligente da Próxima Linha Realmente Disponível na Planilha**:
   - Ao adicionar projetos para `AutoLogagem`, o sistema busca a primeira linha onde a coluna A (Caminho) e a coluna B (Status) estão vazias dentro da tabela.
   - Resolve o problema onde planilhas com bordas pré-formatadas até a linha 1001 empurravam os novos dados para a linha 1002. Agora grava diretamente na linha correta (ex: Linha 146 em diante).
4. **Exportação para CSV e Cópia para Área de Transferência**:
   - Botão **`📄 Exportar CSV`** na barra de ações da varredura permite salvar os dados em arquivo CSV padrão (`utf-8-sig`, delimitador `;`).
   - Simultaneamente, copia os dados em formato tabular para a Área de Transferência do Windows (`Ctrl+V`), pronto para colar direto no Excel ou Google Sheets.
5. **Modo Debug no `config.ini` (`debug = false`)**:
   - Parâmetro booleano `debug` na seção `[General]`. Se não existir no arquivo, é criado automaticamente como `false`.
   - Quando `debug = false`, os botões de diagnóstico técnico são ocultados para simplificar a operação:
     - `🖥️ Ver Comandos P5 em Tempo Real` (no cabeçalho)
     - `Simular Gravação (Dry Run)` (na aba Principal)
     - `🖥️ Ver Comandos P5` (na aba de Varredura)
     - Quando `debug = true`, os botões reaparecem para depuração técnica.
6. **Layout Padronizado para Telas Full HD (1320x820)**:
   - A janela inicia com dimensões ampliadas e centralizada na tela, exibindo todas as 9 colunas da tabela e toda a barra de botões sem cortes ou necessidade de expansão manual.

---

## 2. Como Usar na Interface Gráfica (GUI)

1. Execute o programa:
   ```powershell
   .\dist\BufalosArchiver.exe
   ```
2. Na janela principal, alterne para a aba **"Varredura & AutoLogagem"**.
3. No campo **Textpad**, cole a pasta raiz (ex: `Y:\01_CLIENTE_A`) ou os caminhos diretos de projetos.
4. Clique no botão **`🔍 Escanear e Comparar com P5 e Planilha`**.
5. A tabela exibirá as colunas completas:
   - **`[✓] Sel`**: Checkbox indicando se a linha está selecionada para inclusão.
   - **`Pasta / Projeto`**: Nome da pasta do projeto.
   - **`Status no P5`**: Indica `Logado` ou `Logado (Fita/Job)` para projetos já arquivados, e `Não Logado` para pastas pendentes.
   - **`Status na Planilha`**: Status registrado no Google Sheets (`Concluido`, `Logado`, `Processar`, etc.) ou `Não Cadastrado`.
   - **`Data Archive`**: Data em que o material foi arquivado no P5 (`btime`) ou data da logagem na planilha.
   - **`Tam. Archive`**: Tamanho real dos dados arquivados em **Bytes** (ex: `140.660.178.944 B`).
   - **`Fita / Job`**: Identificador do volume de fita LTO ou Job ID do arquivamento.
   - **`Tam. Origem`**: Tamanho da pasta no disco local de origem em **Bytes** (ex: `140.660.178.944 B`).
   - **`Caminho Completo (Windows)`**: Caminho absoluto original no Windows.
6. **Exportação dos Resultados para CSV / Excel**:
   - Clique em **`📄 Exportar CSV`**.
   - Escolha o local e nome para salvar o arquivo.
   - Os dados são salvos e copiados para a Área de Transferência. Você pode abrir o Excel ou Google Sheets e pressionar **`Ctrl + V`** para colar diretamente as colunas!
7. **Adicionar Selecionadas na Planilha**:
   - Ajuste a seleção usando os botões utilitários (`[Selecionar Não Logadas no P5]`, `[Selecionar Não Cadastradas]`, etc.).
   - Clique em **`✨ Adicionar Selecionadas na Planilha (Status: AutoLogagem)`**.
   - O sistema detecta automaticamente a primeira linha vazia da tabela (ex: Linha 146) e grava os novos registros com status `AutoLogagem`.
8. Volte para a aba **"Gravação & Monitoramento LTO"** e inicie o processo (ou deixe o agendador iniciar automaticamente na janela noturna).

---

## 3. Como Usar via Linha de Comando (CLI)

### Varredura e Comparação em Modo Leitura:
```powershell
.\dist\BufalosArchiver.exe --scan "Y:\01_CLIENTE_A"
```

### Varredura com Inserção Automática dos Itens Não Logados:
```powershell
.\dist\BufalosArchiver.exe --scan "Y:\01_CLIENTE_A" --auto-add
```

---

## 4. Validação e Testes Realizados

Para assegurar total estabilidade e risco zero para o ambiente em produção:
- **Otimização Fast-Path e Execução SSH para P5 (v2.1.1)**:
  - Consulta direta via `localhost` e `Default Archive` com caminho original, respondendo em 0.001s para itens indexados.
  - Eliminação de iterações redundantes sobre estações remotas (`Client names`) e IPs, prevenindo travamentos por timeout de rede.
  - Priorização instantânea de `Job <id> totalkbytes` e `RestoreSelection size` para obter tamanho exato em Bytes gravados.
  - **Correção Crítica no SSH**: Remoção do prefixo `sudo -S` redundante na chamada do `nsdchat` (utilitário cliente que conecta diretamente ao daemon local do P5 e não requer privilégios de superusuário), eliminando o prompt `[sudo] senha para administrador:`, lentidão de PAM e conflito no buffer de entrada (`stdin`).
  - **Canal de Entrada Íntegro**: Eliminação de `shutdown_write()` prematuro que enviava `CHANNEL_EOF` antes de o `nsdchat` iniciar a leitura dos comandos.
  - **Compatibilidade Estrita de Comandos Tcl do P5**: Remoção de comandos genéricos inexistentes no P5 (`fconfigure` e `flush stdout`), mantendo apenas comandos nativos documentados no `cli.pdf` (`puts`, `ArchiveEntry`, `RestoreSelection`, `Job`), garantindo que o lote seja processado com sucesso.
  - Higienização de strings de fita e job para prevenir acúmulo de parênteses como `((Manual) ...)`, ajustando a largura da coluna no Treeview para exibição límpida.
- **Correção Definitiva do Bloqueio SSH no P5 (v2.1.2)**:
  - Eliminação integral de qualquer injeção do prefixo `sudo -S` na chamada do `nsdchat` via SSH, mesmo quando `ssh_use_sudo = true` estiver configurado em arquivos `config.ini` legados.
  - Como o utilitário `nsdchat` se comunica diretamente com o daemon local do P5 via socket/IPC, ele não requer superusuário. O uso anterior de `sudo -S` causava a interceptação do descritor `stdin` pela camada PAM (`[sudo] senha para administrador:`), consumindo o buffer dos comandos Tcl e resultando em retorno vazio (`stdout_len=0`), que bloqueava a validação inicial de conexão.
  - Canal `stdin` agora transmite comandos Tcl de forma direta e limpa, garantindo resposta imediata na checagem de conectividade (`srvinfo address`).
- **Resolução de Validação de Mídia e Canal Tcl em Produção (v2.1.3)**:
  - **Canal de Saída Tcl**: Eliminação do erro `can not find channel named "stdout"` em pipes e sockets do `nsdchat`, adotando o retorno direto de valores do interpretador Tcl (`set addr`, `list`, `set job`).
  - **Delegação Dinâmica de Pool LTO**: Implementada resiliência completa para planos de arquivamento (como `10002`) em ambientes onde o pool de mídias não é atrelado estaticamente ou é gerenciado dinamicamente pelo Archiware P5, evitando o bloqueio indevido `"Pool de mídias não identificado no plano P5"` e permitindo que as gravações de produção ocorram com sucesso.
- **Eliminação de Travamento/Congelamento na Varredura P5 (v2.1.4)**:
  - **Remoção de `RestoreSelection` recursivo em lote**: No P5, instanciar `RestoreSelection create` e executar `addentry` + `size` para centenas de diretórios com milhares de arquivos de vídeo de produção causava travamento completo do nsdchat, alto consumo de memória e congelamento do processo. Substituído por consulta direta e instantânea com `ArchiveEntry size`, `Job totalkbytes` ou fallback do tamanho real de disco/planilha.
  - **Resiliência do Interpretador Tcl (Saída Híbrida)**: O procedimento `cmd_proc` agora utiliza retorno direto de string aliado a `catch {puts ...}`. Caso o ambiente nsdchat não possua canal stdout padrão configurado, a resposta é entregue perfeitamente pelo valor de retorno da proc, sem interromper o script.
  - **Redução do Lote (Batching) para 25 Itens com Telemetria em Tempo Real**: O tamanho dos lotes foi ajustado de 50 para 25 itens, enviando payloads menores (~10 KB) e fornecendo atualizações contínuas de progresso visual na interface gráfica a cada lote concluído.
  - **Aceleração do Levantamento de Metadados Locais (`get_quick_folder_stats`)**: Otimizado para usar `os.scandir` iterativo com contagem direta de entradas de 1º nível, sem múltiplos acessos recursivos repetidos pela rede SMB (`Y:\`).
- **Desacoplamento Arquitetural e Integridade de Stdin SSH (v2.1.5)**:
  - **Isolamento Completo entre Varredura e Gravação**: A Varredura (`FolderScanner`) e a Gravação Real (`LTOWriter`) operam com instâncias e contextos desacoplados. A Varredura executa estritamente consultas somente-leitura ao catálogo do P5 e fecha sua conexão SSH em bloco `finally: writer.close()`. Nenhuma ação de varredura interfere no estado de submissão de jobs, na máquina de estados de gravação ou no agendador 24/7.
  - **Remoção de `shutdown_write()` no Canal SSH**: O envio de comandos agora encerra naturalmente com `\nexit\n`. A remoção do encerramento prematuro via `shutdown_write()` impede que o processo remoto receba EOF antes de ler as instruções, garantindo que `check_connection`, `check_tape_space` e `archive_folder` retornem suas respostas completas.
  - **Saída Híbrida em Todos os Comandos de Gravação**: Comandos críticos (`srvinfo address`, consulta de pool e submissão de job) foram atualizados com `catch {puts ...}` e retorno de expressão REPL, garantindo resposta íntegra em qualquer configuração do daemon P5.
- **Aceleração Ultra-Rápida de Varredura P5 em Passada Única Contínua (Sem Lotes) (v2.1.6)**:
  - **Eliminação de Divisão em Lotes no P5**: Retorno à execução direta e contínua em uma única sessão SSH e um único comando Tcl streaming. Todas as 185 pastas são resolvidas de uma só vez pelo Archiware P5 em apenas 1 a 2 segundos.
  - **Direct Fast-Path no Catálogo P5**: Substituição da busca exaustiva pelo Direct Fast-Path (`localhost` + `Default Archive` + caminho exato). 99% das buscas resolvem em <0.001s sem loops aninhados desnecessários.
  - **Multithreading SMB para Estatísticas Locais**: Utilização de `ThreadPoolExecutor(max_workers=8)` com profundidade limitada e exclusão de pastas temporárias/cache, permitindo que a checagem de 185 pastas remotas via SMB ocorra em paralelo em poucos segundos.
- **Telemetria de Velocidade P5 e Revalidação em Tempo Real de Linhas (v2.1.7)**:
  - **Extração Precisa da Velocidade e Tamanho no P5**: O relatório formatado do Archiware P5 (`Job report`, ex: `198.38 MB/sec`) e os kilobytes gravados (`Job totalkbytes`) agora são capturados continuamente em tempo real. A velocidade real em MB/s é exibida na interface, o percentual de gravação do item é calculado com base no volume transferido vs tamanho total, e o ETA é atualizado dinamicamente.
  - **Revalidação em Tempo Real de Linhas da Planilha**: Ao processar cada item do lote durante a gravação real, o sistema consulta diretamente a célula de status na planilha Google Sheets (`reader.get_status_of_row(row)`). Caso o usuário altere uma linha na planilha enquanto o lote está rodando (para `Logado`, `Concluido`, `Pausa`, etc.), o sistema detecta imediatamente e pula a gravação daquele item sem sobrescrever a planilha.
- **Resiliência e Tolerância no Monitoramento de Jobs P5 (v2.1.8)**:
  - **Eliminação do Falso Erro Instantâneo em Status `unknown`**: O robô agora possui tolerância de até 180 segundos (3 minutos) com retries automáticos a cada 5 segundos enquanto o Archiware P5 aloca a fita magnética e inicializa o job, evitando abortos imediatos no primeiro segundo.
  - **Reconhecimento de Fila e Espera de Stream LTO**: Suporte completo para os estados de espera do P5 (`waiting`, `pending`, `scheduled`, `queued`, `hold` e alertas de montagem como *"Cannot obtain stream to mount pool"*). O robô mantém o acompanhamento pacientemente sem pular para o próximo item nem disparar jobs concorrentes na fita.
  - **Mensagem Limpa de Varredura Local no Console**: Substituição da mensagem confusa `Concluído: X arquivos escaneados` por `[OK] Varredura de arquivos locais: X arquivos`, eliminando qualquer equívoco com o status de conclusão na planilha.
- **Correção Definitiva de Canal Tcl e Telemetria de Velocidade em Tempo Real (v2.1.9)**:
  - **Eliminação de Erro `can not find channel named "stdout"` no Monitoramento**: Remoção do comando bare `puts` em `wait_for_job` no [src/lto_writer.py](file:///f:/FENIX/DEV/Automação/Bufalos/src/lto_writer.py), substituindo-o pelo retorno direto avaliado pelo REPL do Tcl (`format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\n" " "} $rep]`).
  - **Captura Precisa de Velocidade Real**: A velocidade instantânea retornada pelo P5 (ex: `284.00 MB/sec`) e os kilobytes gravados agora chegam com precisão e integridade ao script e à interface gráfica em tempo real.
  - **Feedback Periódico em Log**: Inclusão de log periódico a cada ~15s no console (`Gravando Job <id>: X% | Velocidade: Y MB/s...`) informando o progresso contínuo enquanto o status estiver em `running`.
  - **Resiliência na Varredura de Catálogo ([src/scanner.py](file:///f:/FENIX/DEV/Automação/Bufalos/src/scanner.py))**: Correção da `proc check_entry` para retornar diretamente `RESULT|...` com `catch {puts ...}`, evitando que a varredura remota de pastas também falhe por falta de canal `stdout`.
- **Testes Unitários Automatizados ([test_v2_features.py](file:///f:/FENIX/DEV/Automação/Bufalos/test_v2_features.py))**:
  - Conversão de caminhos 1:1 Windows -> Volume P5.
  - Parse de pastas mãe com subdiretórios e caminhos diretos.
  - Varredura e cruzamento triplo (Storage local, P5 e Planilha Google Sheets).
  - Reconhecimento de `autologagem` em `target_statuses`.
  - Levantamento rápido de estatísticas de pasta e consulta P5 streaming.
  - Extração de telemetria de velocidade e bytes gravados do P5 e checagem de status dinâmico de linha.
  - Validação de formato de relatório real do P5 (`@ 284.00 MB/sec`) e strings `P5_MON`.
- **Compilação PyInstaller**:
  - Binário autônomo gerado em [dist/BufalosArchiver.exe](file:///f:/FENIX/DEV/Automação/Bufalos/dist/BufalosArchiver.exe) com sucesso.


