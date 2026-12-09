# Bufalos LTO Archiver (Versão 2.1.6)

Este projeto automatiza o fluxo de arquivamento de pastas e arquivos locais para fitas LTO via Archiware P5, com controle de status integrado diretamente em uma planilha do Google Sheets.

O sistema possui uma interface gráfica (GUI) desenvolvida em Tkinter com abas dedicadas e módulos 100% isolados (**Gravação & Monitoramento LTO** e **Varredura & AutoLogagem**) e suporte a execução pura via linha de comando (CLI) com relatórios de progresso em tempo real, estimativa dinâmica de tempo restante (ETA), máquina de estado para permissões ROOT e gravação centralizada no arquivo `ingest.log`.

---

## Recursos Principais

- **Aceleração Ultra-Rápida de Varredura e Catálogo P5 (v2.1.6)**:
  - **Passada Única Contínua (Sem Divisão em Lotes)**: Todas as pastas são verificadas em um único comando Tcl streaming em uma única sessão SSH, eliminando esperas por lotes e reconexões repetitivas. Centenas de pastas são resolvidas no catálogo do P5 em 1 a 2 segundos.
  - **Direct Fast-Path no Archiware P5**: O nó no índice é consultado diretamente com `ArchiveEntry handle localhost $caminho "Default Archive"`, resultando em resposta instantânea (<0.001s por item).
  - **Cálculo de Tamanho SMB em Paralelo (Multithreading)**: Cálculo de gigabytes no storage de rede (`Y:\`) executado concorrentemente com 8 threads (`ThreadPoolExecutor`), profundidade limitada (`max_depth=4`) e filtro de pastas de cache/temporárias, concluindo toda a varredura em menos de 1 minuto.
- **Desacoplamento e Isolamento Estrito entre Varredura e Gravação (v2.1.5)**:
  - **Módulos Independentes**: A Varredura (`FolderScanner`) e a Gravação Real (`LTOWriter`) operam com instâncias e sessões desvinculadas. Uma varredura jamais interfere no ciclo de vida, na máquina de estados ou na submissão de Jobs da gravação.
  - **Integridade do Canal de Entrada SSH**: Remoção de fechamentos prematuros de canal (`shutdown_write`), permitindo que comandos Tcl com terminação natural (`exit`) sejam integralmente lidos pelo `nsdchat`, assegurando 100% de confiabilidade na validação de conectividade (`check_connection`), consulta de pool e gravação em fita.
  - **Limpeza de Recursos (`finally`)**: Fechamento explícito de sessões e descritores em blocos `finally: writer.close()`.
- **Módulo de Varredura & AutoLogagem (v2.1)**:
  - **Textpad Inteligente (Hierarquia de 3 Níveis Automática)**: Permite colar caminhos em qualquer profundidade:
    - **Raiz (`Y:\`)**: Varre todas as categorias e lista todos os projetos contidos a partir do 1º nível de categorias.
    - **Categoria (`Y:\00_NOVOS_NEGOCIOS`)**: Lista automaticamente todas as pastas de projetos contidas nessa categoria.
    - **Projeto Direto (`Y:\00_NOVOS_NEGOCIOS\250315_PROGRAMA_Z_MARCO`)**: Reconhece o projeto individual e verifica diretamente ele, sem entrar nas subpastas internas.
  - **Padronização dos Tamanhos em Bytes (Archive vs Origem)**: O tamanho arquivado no P5 é obtido em **Bytes (`B`)** diretamente do catálogo do P5 (via comando `Job <jobid> totalkbytes` ou tamanho do nó `ArchiveEntry size`), enquanto o tamanho de origem é calculado de forma ultra-rápida diretamente dos arquivos em disco (`os.scandir`). Caso o P5 esteja inacessível ou a pasta não agregue bytes no catálogo, o sistema exibe o valor da planilha (ex: `208 GB (Planilha)`) ou `-- (Tam. P5 N/D)` sem sintetizar falsos números de bytes, eliminando discrepâncias visuais na auditoria 1:1.
  - **Detecção Inteligente da Próxima Linha Disponível na Planilha**: Ao adicionar projetos com o status `AutoLogagem`, o sistema busca a primeira linha realmente disponível dentro da tabela formatada (ignorando bordas pré-formatadas vazias), gravando imediatamente na linha correta (ex: Linha 146 em diante, em vez de saltar para a linha 1002).
  - **Exportação para CSV Padrão e Área de Transferência**: Botão "📄 Exportar CSV" que salva o arquivo CSV formatado (`utf-8-sig`, delimitador `;`) e copia simultaneamente o conteúdo tabular para a Área de Transferência do Windows (`Ctrl+V`), pronto para colar no Excel ou Google Sheets.
  - **Modo Debug Configurável (`debug = false` no config.ini)**: Oculta botões técnicos e de diagnóstico avançado na interface quando `debug = false` ("Ver Comandos P5 em Tempo Real", "Simular Gravação (Dry Run)" e "Ver Comandos P5"). Quando ativado como `true`, exibe os botões normalmente.
  - **Metadados Completos do Archive**: Exibe colunas de `Data Archive`, `Tam. Archive (Bytes)`, `Fita / Job` e `Tam. Origem (Bytes)`.
  - **Ordenação Interativa por Qualquer Coluna**: Permite clicar em qualquer cabeçalho de coluna para ordenar crescentemente (`▲`) ou decrescentemente (`▼`) com precisão numérica por bytes, cronológica ou alfabética.
  - **Status P5 Objetivo e Limpo**: Indica `Logado` ou `Logado (Fita/Job)` para projetos com arquivamento comprovado e `Não Logado` para pastas pendentes, com higienização estrita de formatação (evitando acúmulo de parênteses como `((Manual) ...)`).
  - **Consulta Resiliente de Catálogo P5 via CLI.PDF**: Verifica se cada pasta já se encontra gravada e indexada no Archiware P5 via comandos Tcl (`ArchiveIndex names`, `ArchivePlan names`, `ArchiveEntry handle`, `status`, `volume`, `btime` e `Job totalkbytes`), em lotes ágeis de 25 itens com emissão tolerante a falhas (retorno direto de procedimento e puts seguro) e timeouts de 30s.
  - **Cruzamento Triplo & Correlação com a Planilha**: Cruza em tempo real cada pasta com a aba `Ingest` do Google Sheets (com suporte a acentos normalizados NFC e remoção de aspas). Projetos marcados como `Concluido` na planilha são auditados institucionalmente como já arquivados (`Logado`).
  - **Layout Padronizado para Full HD (1320x820)**: Janela dimensionada e centralizada para telas 1920x1080 (ou superiores), acomodando todas as 9 colunas da tabela e todos os botões de ação sem necessidade de redimensionamento manual.
  - **Início Automático da Gravação**: O motor de execução em lote reconhece automaticamente o status `AutoLogagem`, integrando-o ao ciclo contínuo de gravação em fita LTO.
- **Integração com Google Sheets**: Leitura e escrita do status de gravação das pastas.
- **Máquina de Estado SSH e Privilégios ROOT**:
  - Gerencia o estado de conexão SSH (`DISCONNECTED`, `CONNECTING`, `CONNECTED_USER`, `CONNECTED_ROOT`).
  - Se a sessão for identificada como `CONNECTED_ROOT` (usuário `root` ou UID `0`), o utilitário `sudo` é desativado/ignorado automaticamente por ser redundante ("Se estiver em ROOT não há necessidade de fazer novamente").
- **Sistema de Log Estruturado (`ingest.log`)**:
  - Grava automaticamente todas as ações e eventos relevantes no arquivo `ingest.log`.
  - Formato estrito: `dd-mm-aaaa - hh-mm-ss -> [NÍVEL] Mensagem Simples para Usuário | [DEV: Detalhes Técnicos e Contexto Interno]`.
- **Autenticação Híbrida Inteligente**:
  - **Prioritária (JSON)**: Se configurado um caminho no arquivo `config.ini`, tenta autenticar via Conta de Serviço (Service Account) sem necessidade de interação.
  - **Secundária (Navegador)**: Se o caminho do JSON não estiver especificado ou o arquivo não existir, o sistema entra em fallback de fluxo OAuth, abrindo o navegador do usuário.
- **Monitoramento de Job do Archiware P5**: Conecta-se local ou remotamente ao P5 através do `nsdchat`, submetendo seleções de arquivamento e monitorando a velocidade de gravação, progresso % e status final.
- **Filtro Customizado de Status (Processar Logado)**:
  - Permite ativar o checkbox **Processar Logado** na GUI ou definir `processar_Logado = true` no `config.ini`.
  - Processa linhas com status `"Processar"`, `"AutoLogagem"` e opcionalmente `"Logado"`.
- **Agendador de Horário (Scheduler) Integrado (Monitoramento 24/7)**:
  - Operação noturna e contínua sobre múltiplos dias, configurada no arquivo `config.ini` (seção `[Scheduler]`) ou na interface com máscara de hora (`hh:mm`) e design contrastante/ativo.
  - **Início Automático na GUI**: Quando o agendador está ativo ao iniciar a GUI, o sistema inicia a vigilância e gravação em background de forma totalmente autônoma.
  - Pausa o início de novos arquivamentos de fitas quando estiver fora do horário estipulado, garantindo o encerramento seguro dos Jobs em fita abertos antes da pausa.
- **Telemetria de Gravação em Tempo Real (v2.1.7)**:
  - Leitura da velocidade instantânea diretamente do relatório do P5 (`Job report`, ex: `198.38 MB/sec`) e cálculo por delta de kilobytes gravados.
  - Exibição precisa da velocidade de gravação em MB/s na interface, percentual exato concluído do item e cálculo dinâmico de tempo restante (ETA).
- **Revalidação em Tempo Real de Linhas da Planilha (v2.1.7)**:
  - Validação imediata do status de cada linha diretamente no Google Sheets antes de iniciar a gravação.
  - Caso o operador altere a linha na planilha para `Logado`, `Concluido`, `Pausa` ou outro status manual durante a execução do lote, o sistema detecta na hora e pula o item sem regravar indevidamente.
- **Resiliência e Tolerância no Monitoramento de Jobs P5 (v2.1.8)**:
  - Tolerância de até 180s (3 min) com retries automáticos para jobs em inicialização ou fita magnética montando (`unknown`, `waiting`, `pending`, `scheduled`), eliminando falso aborto imediato.
  - Reconhecimento de alertas de stream do P5 (*"Cannot obtain stream to mount pool"*), aguardando a liberação do drive LTO antes de avançar para novas pastas.
- **Canal de Saída Tcl Íntegro e Telemetria em Tempo Real (v2.1.9)**:
  - Eliminação definitiva do erro `can not find channel named "stdout"` nas chamadas remotas do `nsdchat` via SSH, utilizando avaliação direta pelo REPL Tcl (`format`) em vez do comando `puts`.
  - Captura fidedigna da taxa instantânea em MB/s (ex: `@ 284.00 MB/sec`) e percentual de progresso em fita LTO na interface e no `ingest.log`.
- **Modos de Simulação (Dry Run)**:
  - Permite rodar o processo inteiro simulando o Archiware P5 para validar o funcionamento geral.

---

## Estrutura de Pastas

```text
Bufalos/
├── config.ini            # Arquivo de configuração principal (P5 e Google Sheets)
├── ingest.log            # Arquivo de log unificado do sistema
├── requirements.txt      # Dependências do Python
├── README.md             # Documentação e instruções de configuração
├── WALKTHROUGH.md        # Guia passo a passo da versão 2.0
├── instrucoes            # Especificações de comportamento do programa
├── p5archive.txt         # Guia de comandos Tcl e integração P5
├── cli.pdf               # Manual oficial da CLI do Archiware P5
│
└── src/                  # Código-fonte
    ├── __init__.py       # Inicialização do módulo
    ├── config.py         # Carregamento e resolução de configurações
    ├── gui.py            # Interface gráfica do usuário com abas (Tkinter)
    ├── logger.py         # Módulo centralizador de logs no ingest.log
    ├── lto_writer.py     # Controle de comunicação com Archiware P5 e SSH state machine
    ├── main.py           # Ponto de entrada do script (CLI / orquestração)
    ├── scanner.py        # Módulo de Varredura e Comparação P5 / Planilha
    └── spreadsheet_reader.py # Conexão e manipulação do Google Sheets (gspread)
```

---

## Instalação e Configuração

### 1. Pré-requisitos
- **Python 3.10+**
- Servidor Archiware P5 rodando local ou na rede com `nsdchat` habilitado.

### 2. Configurar o Ambiente Virtual
```powershell
python -m venv venv
.\venv\Scripts\activate
```

### 3. Instalar Dependências
```powershell
pip install -r requirements.txt
```

### 4. Configurar o arquivo `config.ini`
Crie ou ajuste o arquivo `config.ini` na raiz do projeto:

```ini
[P5]
name = P5
ip = 192.168.1.11
user = administrador
password = TROQUE_AQUI
volume = /Volumes/volume_ocf
nsdchat_path = C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe

# Configurações de SSH (opcionais, usadas caso precise rodar o nsdchat remoto via SSH)
use_ssh = true
ssh_host = 192.168.1.11
ssh_port = 22
ssh_user = administrador
ssh_password = TROQUE_AQUI
ssh_key_path = 
ssh_use_sudo = false
ssh_nsdchat_path = /usr/local/aw/bin/nsdchat
ssh_use_awsock = false

[GoogleSheets]
ID = ID_DA_PLANILHA
Page = Ingest
json = ingest-bufalos-52a28b3aded8.json
processar_Logado = false

[Scheduler]
scheduler_enabled = true
scheduler_start = 21:00
scheduler_end = 06:00
```

---

## Como Executar

### 1. Executando via Binário Compilado (`BufalosArchiver.exe`)
Caso utilize a versão empacotada (localizada na pasta `dist/` ou distribuída de forma autônoma):

#### Interface Gráfica (GUI)
```powershell
.\dist\BufalosArchiver.exe
```

#### Linha de Comando (CLI)
- **Simulação Completa (Seguro - Dry Run)**:
  ```powershell
  .\dist\BufalosArchiver.exe --cli --dryrun
  ```
- **Simulação LTO atualizando a Planilha Real**:
  ```powershell
  .\dist\BufalosArchiver.exe --cli --dryrun-sheet
  ```
- **Gravação Real (Produção/LIVE)**:
  ```powershell
  .\dist\BufalosArchiver.exe --cli --live
  ```
- **Forçar Execução Ignorando Agendador de Horário**:
  ```powershell
  .\dist\BufalosArchiver.exe --cli --live --ignore-schedule
  ```
- **Varredura e Comparação com P5 e Planilha**:
  ```powershell
  .\dist\BufalosArchiver.exe --scan "Y:\01_CLIENTE_A"
  ```
- **Varredura com Inserção Automática (AutoLogagem)**:
  ```powershell
  .\dist\BufalosArchiver.exe --scan "Y:\01_CLIENTE_A" --auto-add
  ```

---

### 2. Executando via Script Python (Ambiente de Desenvolvimento)

#### Interface Gráfica (GUI)
```powershell
python src/main.py
```

#### Linha de Comando (CLI)
- **Simulação Completa (Seguro - Dry Run)**:
  ```powershell
  python src/main.py --cli --dryrun
  ```
- **Simulação LTO atualizando a Planilha Real**:
  ```powershell
  python src/main.py --cli --dryrun-sheet
  ```
- **Gravação Real (Produção/LIVE)**:
  ```powershell
  python src/main.py --cli --live
  ```
- **Forçar Execução Ignorando Agendador de Horário**:
  ```powershell
  python src/main.py --cli --live --ignore-schedule
  ```
- **Varredura e Comparação de Pastas**:
  ```powershell
  python src/main.py --scan "Y:\01_CLIENTE_A"
  ```
- **Varredura com Adição Automática como AutoLogagem**:
  ```powershell
  python src/main.py --scan "Y:\01_CLIENTE_A" --auto-add
  ```

