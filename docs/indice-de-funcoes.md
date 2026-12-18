# Índice de funções do Storio-Archiver

> **Arquivo gerado. Não edite à mão.**
> Quem escreve este arquivo é `scripts/gerar_indice.py`, que lê o código com `ast`.
> Para regenerar: `python scripts/gerar_indice.py`. Para só conferir: `python scripts/gerar_indice.py --check`
> (é o que o teste `tests/arquitetura/test_indice.py` faz).

Use este índice para achar onde mora uma função antes de mexer no código. O resumo de cada item é a
primeira linha do docstring; o contrato entre os módulos está em [`arquitetura.md`](arquitetura.md).

## Módulos

| Módulo | Resumo |
|---|---|
| `storio_archiver` | Storio-Archiver: arquivamento em fita LTO com o Archiware P5. |
| `storio_archiver.__main__` | Permite rodar o app com "python -m storio_archiver". |
| `storio_archiver.app` | Entrada do Storio-Archiver: montagem, instância única, janela e linha de comando. |
| `storio_archiver.app.bootstrap` | Raiz de composição: monta caminhos, configuração, eventos, log e o que mais o app usa. |
| `storio_archiver.app.cli` | Linha de comando: escolhe o modo (janela, servidor, CLI, varredura) e conduz a execução. |
| `storio_archiver.app.cli_modes` | Modos de linha de comando --cli e --scan: a mesma precedência e os mesmos passos de main.py:422-520. |
| `storio_archiver.app.cli_output` | Saída do terminal dos modos --cli e --scan: as linhas do cli_callback do legado e a tabela da varredura. |
| `storio_archiver.app.desktop` | Janela própria do app (pywebview). Único módulo que importa o pywebview. |
| `storio_archiver.app.diagnostics` | Diagnóstico de quedas: falha nativa, exceção sem tratamento, sessão que não fechou e sinal de vida. |
| `storio_archiver.app.factories` | Fábricas reais do app, a partir do runtime: leitor da planilha, cliente P5, leitura local e varredura. |
| `storio_archiver.app.heartbeat` | Batimento do servidor: publica a hora a cada segundo para as telas mostrarem que estão ao vivo. |
| `storio_archiver.app.instance` | Instância única por pasta de dados: trava de arquivo do sistema e ficha de quem está aberto. |
| `storio_archiver.app.interface` | Interface do app: sobe os serviços e as escutas, abre a janela ou o navegador e encerra tudo no fim. |
| `storio_archiver.app.selftest` | Autoteste: sobe o app em uma pasta temporária, confere as respostas e encerra. |
| `storio_archiver.app.wiring` | Montagem dos serviços: o único lugar do app que conhece as classes das quatro áreas do M2. |
| `storio_archiver.archive` | Fluxo de gravação do Storio-Archiver (Planilha -&gt; P5 -&gt; fita) e o agendador, como no legado. |
| `storio_archiver.archive.context` | Contexto de uma execução do fluxo e de um ciclo: modo, dependências, diário, eventos e contagens. |
| `storio_archiver.archive.cycle` | Um ciclo do fluxo: espera da janela, conexão, leitura da planilha, lote de itens e fim de ciclo. |
| `storio_archiver.archive.deps` | Dependências injetáveis do fluxo de gravação: configuração viva, relógio, parada e fábricas. |
| `storio_archiver.archive.endings` | Fins de ciclo do fluxo: os ramos "agendador ativo: espera 5 minutos / senão: encerra" e a parada. |
| `storio_archiver.archive.events` | Eventos do fluxo de gravação: nomes e construtores dos payloads, iguais aos do legado (main.py). |
| `storio_archiver.archive.factories` | Fábricas reais do fluxo: leitor da planilha, cliente P5 e leitura local, prontos para o FlowDeps. |
| `storio_archiver.archive.flow` | Fluxo principal de gravação Planilha -&gt; P5 -&gt; fita: o laço de ciclos de main.run_backup_flow. |
| `storio_archiver.archive.flowlog` | Diário do fluxo: mensagens herdadas do legado (log + evento LOG) e mensagens novas, sempre sem senha. |
| `storio_archiver.archive.item` | Processamento de um item da fila: do caminho na planilha ao status final (main.py:275-373). |
| `storio_archiver.archive.local_scan` | Leitura local da pasta a gravar: tamanho e quantidade de arquivos (get_local_folder_info do legado). |
| `storio_archiver.archive.schedule` | Agendador do fluxo: a checagem da janela de horário e a espera de 5 em 5 segundos pela abertura. |
| `storio_archiver.archive.sheet_updater` | Escritas do fluxo na planilha, com a simulação embutida (update_sheet_status/job_id do legado). |
| `storio_archiver.config` | Configuração do Storio-Archiver: o mesmo config.ini do legado, lido sem gravar e editado com segurança. |
| `storio_archiver.config.coerce` | Conversões tolerantes de texto para número: valor inválido vira o padrão, com aviso. |
| `storio_archiver.config.loader` | Carregador do config.ini com as mesmas regras de leitura de legado/Bufalos/src/config.py. |
| `storio_archiver.config.model` | Modelo imutável da configuração: os valores herdados do legado e as chaves novas. |
| `storio_archiver.config.newkeys` | Chaves novas do config.ini (web_\*, log_\*, p5_plan_id, p5_client, path_map_\*); o legado as ignora. |
| `storio_archiver.config.redaction` | Máscara de segredos para log, tela e pacote de suporte. |
| `storio_archiver.config.store` | Configuração viva: instantâneo imutável em memória e gravação segura no config.ini. |
| `storio_archiver.config.writer` | Editor de linhas do config.ini: troca só a linha alterada e grava de forma atômica. |
| `storio_archiver.core` | Base do Storio-Archiver: caminhos, relógio, parada e eventos (só biblioteca padrão). |
| `storio_archiver.core.awake` | Computador acordado durante a gravação: impede a suspensão do sistema (a tela pode apagar). |
| `storio_archiver.core.clock` | Relógio injetável: mesmas esperas do legado, mas interrompíveis e testáveis. |
| `storio_archiver.core.events` | Barramento de eventos: o fluxo publica; telas, log e CLI consomem por cursor. |
| `storio_archiver.core.formatting` | Formatações que o legado fazia na tela e na varredura: tempo restante, GB e bytes com ponto de milhar. |
| `storio_archiver.core.paths` | Onde ficam os arquivos: pasta de dados gravável e recursos somente leitura do pacote. |
| `storio_archiver.core.stop` | Pedido de parada cooperativa, compartilhado entre a tela e o fluxo. |
| `storio_archiver.core.winpath` | Caminhos com a semântica do Windows em qualquer sistema: nome, partes, chaves e caminho local. |
| `storio_archiver.logs` | Log do Storio-Archiver: ingest.log no formato do legado, JSONL, transcrição do P5, tela e terminal. |
| `storio_archiver.logs.api` | Interface de log usada pelos outros módulos: mensagem simples, detalhe técnico, código e campos. |
| `storio_archiver.logs.codes` | Catálogo dos códigos estáveis de log (ex.: APP-START), com nível e descrição em dois idiomas. |
| `storio_archiver.logs.codes_archive` | Códigos estáveis de log do fluxo de gravação (FLOW-\*) e do agendador (SCHED-\*), somados em codes.py. |
| `storio_archiver.logs.codes_cli` | Códigos estáveis de log da linha de comando (CLI-\*) e das fábricas do app, somados em codes.py. |
| `storio_archiver.logs.codes_scan_service` | Códigos estáveis de log do serviço de varredura e inclusão (SVC-SCAN-\*, SVC-INSERT-\*, SVC-EXPORT-\*). |
| `storio_archiver.logs.codes_scanner` | Códigos estáveis de log da varredura (SCAN-\*), somados ao catálogo em codes.py. |
| `storio_archiver.logs.codes_services` | Códigos estáveis de log dos serviços do fluxo (SVC-\*) e do encerramento do app, somados em codes.py. |
| `storio_archiver.logs.codes_settings` | Códigos estáveis de log das configurações, da importação, do HTTPS e do suporte, somados em codes.py. |
| `storio_archiver.logs.codes_web` | Códigos estáveis de log das rotas da web acrescentados no M2 (WEB-\*), somados em codes.py. |
| `storio_archiver.logs.context` | Contexto do log (execução, ciclo, item, job...) guardado por contextvars e copiado para o JSONL. |
| `storio_archiver.logs.formatters` | Formatos de saída do log: linha do ingest.log (igual à do legado), JSONL e transcrição do P5. |
| `storio_archiver.logs.handlers` | Destinos do log: arquivo com rotação tolerante, tela (EventBus), terminal e filtro de segredos. |
| `storio_archiver.logs.levels` | Níveis de log do Storio-Archiver: os do Python mais TRACE e SUCCESS. |
| `storio_archiver.logs.queueing` | Fila do log: o emissor só enfileira (com número de sequência) e um único gravador escreve. |
| `storio_archiver.logs.setup` | Montagem do log: destinos, fila única, níveis ao vivo e encerramento com flush. |
| `storio_archiver.logs.third_party` | Ajustes nas linhas de bibliotecas de terceiros antes de irem para os arquivos de log. |
| `storio_archiver.logs.timing` | Medição de etapas: registra início, fim e duração em milissegundos. |
| `storio_archiver.p5` | Conversa com o Archiware P5 (nsdchat local ou por SSH); espelha legado/Bufalos/src/lto_writer.py. |
| `storio_archiver.p5.client` | Cliente do Archiware P5: equivalente ao LTOWriter do legado (um por ciclo do fluxo e um por varredura). |
| `storio_archiver.p5.deps` | Dependências injetáveis do cliente P5: relógio, rastreador, ambiente, processo, SSH e encoding. |
| `storio_archiver.p5.journal` | Diário do P5: mensagens herdadas do legado (mesmo texto e nível) e mensagens novas, sem senha. |
| `storio_archiver.p5.ops` | Operações do P5, uma por arquivo: conexão, fita, submissão, monitor, telemetria e conclusão. |
| `storio_archiver.p5.ops.base` | Contexto comum das operações do P5: o que cada uma recebe do cliente, sem conhecer o cliente. |
| `storio_archiver.p5.ops.completion` | Consulta do código de conclusão do job e o mapa para o status final (lto_writer.py:754). |
| `storio_archiver.p5.ops.connection` | Verificação de conexão com o servidor P5 (lto_writer.py:387). |
| `storio_archiver.p5.ops.monitor` | Monitor do job no P5: consulta a cada 5 s até um estado final e lê a conclusão (lto_writer.py:554). |
| `storio_archiver.p5.ops.submit` | Submissão do arquivamento de uma pasta e leitura do Job ID (lto_writer.py:503). |
| `storio_archiver.p5.ops.tape_space` | Checagem de fita e espaço no pool do plano; aprova quando não consegue consultar (lto_writer.py:418). |
| `storio_archiver.p5.ops.tape_wait` | Reconhece no relatório do job quando o P5 está parado: sem fita gravável ou sem drive livre. |
| `storio_archiver.p5.ops.telemetry` | Contas do monitor: velocidade, bytes gravados, percentual e tempo restante (funções puras). |
| `storio_archiver.p5.pathmap` | Conversão do caminho de Windows para o caminho do volume no servidor do P5 (função pura). |
| `storio_archiver.p5.states` | Estados da conexão SSH e da gravação, com os mesmos nomes e textos do legado. |
| `storio_archiver.p5.tcl` | Comandos Tcl enviados ao nsdchat (copiados do legado) e leitura das respostas. |
| `storio_archiver.p5.tcl.catalog` | Leitura das linhas "RESULT\|..." da consulta ao catálogo do P5 (scanner.py:326-381), em funções puras. |
| `storio_archiver.p5.tcl.parsers` | Leitura das respostas do nsdchat: funções puras, com as mesmas regras (e fragilidades) do legado. |
| `storio_archiver.p5.tcl.scripts` | Comandos Tcl enviados ao nsdchat: strings copiadas literalmente do legado, montadas por funções puras. |
| `storio_archiver.p5.tracker` | Rastreador do P5: última ação, últimos comandos, resposta, job ativo e histórico (30). |
| `storio_archiver.p5.transcript` | Transcrição do P5: cada lote enviado ao nsdchat e a resposta crua, no logger p5.transcript. |
| `storio_archiver.p5.transport` | Transportes do nsdchat: processo local e canal SSH (um lote = um processo nsdchat). |
| `storio_archiver.p5.transport.base` | Contrato dos transportes do nsdchat e o registro de cada troca (para log e transcrição). |
| `storio_archiver.p5.transport.detect` | Descoberta do executável nsdchat local: configuração, ambiente, caminhos padrão e, por fim, o PATH. |
| `storio_archiver.p5.transport.local` | Transporte local: um processo nsdchat por lote, com os comandos pelo stdin (lto_writer.py:197). |
| `storio_archiver.p5.transport.ssh` | Transporte SSH: cliente paramiko reusado entre lotes e um nsdchat remoto por lote (lto_writer.py:225). |
| `storio_archiver.scanner` | Varredura de pastas e comparação com o catálogo do P5 e com a planilha (espelha scanner.py do legado). |
| `storio_archiver.scanner.catalog` | Consulta ao catálogo do P5 em um lote único, com o modo simulado do legado (scanner.py:213-384). |
| `storio_archiver.scanner.deps` | Dependências injetáveis da varredura: relógio, rastreador, mapa de unidades, disco e pool de threads. |
| `storio_archiver.scanner.export` | Exportação da varredura: CSV (";", UTF-8 com BOM) e texto tabulado para colar (gui.py:774-874). |
| `storio_archiver.scanner.journal` | Diário da varredura: mensagens herdadas do legado e mensagens novas, sempre sem senha de awsock. |
| `storio_archiver.scanner.records` | Registro de saída da varredura: status final, data, tamanho do archive e fita/job (scanner.py:531-656). |
| `storio_archiver.scanner.resolver` | Resolução dos caminhos digitados: raiz de unidade, pasta de categoria ou projeto (scanner.py:83-195). |
| `storio_archiver.scanner.runner` | Execução de uma varredura do começo ao fim, com os eventos que a tela do legado recebia (gui.py:679-741). |
| `storio_archiver.scanner.service` | Varredura e comparação: pastas digitadas x catálogo do P5 x planilha (espelha o FolderScanner legado). |
| `storio_archiver.scanner.sheet_index` | Índice da planilha para a varredura: por caminho completo e por nome de pasta (scanner.py:445-484). |
| `storio_archiver.scanner.sizes` | Leitura de tamanhos escritos por pessoas ("152 GB", "51,4 GB", "1518.5") em bytes (scanner.py:14-70). |
| `storio_archiver.scanner.sorting` | Ordenação da tabela da varredura com as mesmas chaves da tela do legado (gui.py:529-582). |
| `storio_archiver.scanner.stats` | Medição rápida de pastas: arquivos e bytes com os.scandir em pilha, até 4 níveis (scanner.py:386). |
| `storio_archiver.scanner.summary` | Resumo, classe da linha e seleção da tabela da varredura (gui.py:518-527, 593-677 e 1084-1135). |
| `storio_archiver.services` | Camada de serviços: orquestra fluxo, varredura e configurações para a web, com o estado no servidor. |
| `storio_archiver.services.archive_service` | Serviço do fluxo de gravação: um fluxo por vez, estado único no servidor e parada cooperativa. |
| `storio_archiver.services.console` | Console da execução atual: guarda as últimas linhas de log publicadas no barramento. |
| `storio_archiver.services.flow_reader` | Embrulho da fábrica de leitores do fluxo: devolve o mesmo leitor e lembra o último criado (PEND-03). |
| `storio_archiver.services.flow_reducers` | Uma função por evento do fluxo: o que a tela do legado fazia com cada um (gui.py:977-1075). |
| `storio_archiver.services.flow_support` | Apoio da thread do fluxo: o plano do início aceito e o pedido de manter o computador acordado. |
| `storio_archiver.services.flow_texts` | Textos e constantes do estado do fluxo, herdados de legado/Bufalos/src/gui.py (a linha vem citada). |
| `storio_archiver.services.hub` | O que a web recebe: os serviços juntos, o retrato único do app e o encerramento. |
| `storio_archiver.services.importer` | Importação do Bufalos: copia o config.ini, a chave que ele cita e o .env, sem sobrescrever nada. |
| `storio_archiver.services.log_history` | Leitura do ingest.log para a página Log: registros, filtro por nível, busca e paginação. |
| `storio_archiver.services.log_service` | Histórico do ingest.log para a página Log e o .zip de suporte (mascarado, sem config.ini nem chave). |
| `storio_archiver.services.log_support` | O .zip de suporte: os três logs (com as cópias giradas), a configuração mascarada e a versão. |
| `storio_archiver.services.monitor_service` | Retrato mascarado do rastreador P5 para a página Monitor P5 (porta de gui.py:1137-1306). |
| `storio_archiver.services.runtime` | Formato do que os serviços recebem do app (runtime, fábricas e trava de suspensão), visto por Protocol. |
| `storio_archiver.services.scan_codes` | Códigos devolvidos pelo serviço de varredura e as duas tabelas de despacho dele (eventos e seletores). |
| `storio_archiver.services.scan_ports` | Formato do que o serviço de varredura recebe (runtime, fábricas, aviso da planilha) e as chamadas dele. |
| `storio_archiver.services.scan_service` | Varredura, seleção, ordenação, exportação e inclusão na planilha, com o estado único no servidor. |
| `storio_archiver.services.scan_state` | Estado da varredura no servidor, o retrato dele e as mudanças que cada evento faz (gui.py:1078-1135). |
| `storio_archiver.services.schedule_service` | Agendador pela tela: programar a gravação ao ligar, confirmar ao desligar e publicar a frase de estado. |
| `storio_archiver.services.schedule_status` | Frase de estado do agendador: função pura sobre fluxo, configuração e hora (a regra da janela do fluxo). |
| `storio_archiver.services.settings_log_revert` | Nível do log que volta ao padrão sozinho: o prazo de cada destino e a assinatura do TICK. |
| `storio_archiver.services.settings_network` | O que as configurações sabem da rede: endereços desta máquina e o certificado do HTTPS guardado. |
| `storio_archiver.services.settings_service` | Configurações pela tela: chaves vivas, rede, senha (só o hash), HTTPS, níveis de log e importação. |
| `storio_archiver.services.settings_support` | Apoio das configurações: formato do runtime, conferência de valores, retrato e abertura de pasta. |
| `storio_archiver.services.settings_texts` | Textos herdados de gui.py que as configurações e o Monitor P5 mostram e registram. |
| `storio_archiver.services.sheet_watch` | PEND-03: guarda se a última leitura da planilha veio em somente leitura e avisa quando isso muda. |
| `storio_archiver.services.state` | Estado do fluxo de gravação: um instantâneo imutável, trocado por inteiro a cada evento. |
| `storio_archiver.services.text_codes` | Códigos e parâmetros dos textos de estado, tirados do próprio texto em português (módulo puro). |
| `storio_archiver.services.tls` | Certificado local do HTTPS: autoassinado, chave EC P-256, guardado em &lt;pasta de dados&gt;/tls/. |
| `storio_archiver.sheets` | Planilha Google do Storio-Archiver: a fila de trabalho, lida e gravada como no legado. |
| `storio_archiver.sheets.auth` | Autenticação no Google Sheets, nas 3 vias do legado: conta de serviço, OAuth com arquivo e navegador. |
| `storio_archiver.sheets.autolog` | Inclusão de pastas com status "AutoLogagem": acha a primeira linha livre e grava as colunas A a H. |
| `storio_archiver.sheets.calls` | Chamada externa instrumentada: cada uso do gspread, das credenciais ou do CSV vai ao log em DEBUG. |
| `storio_archiver.sheets.client` | Cliente da planilha Google (fila de trabalho): os mesmos métodos públicos do SpreadsheetReader legado. |
| `storio_archiver.sheets.columns` | Colunas "Status" e "Job ID": achadas pelo cabeçalho da linha 1, com reserva nas colunas B e C. |
| `storio_archiver.sheets.csv_fallback` | Leitura pública da planilha (CSV do gviz), usada quando a leitura autenticada não devolve dados. |
| `storio_archiver.sheets.deps` | Dependências injetáveis da planilha: gspread, credenciais, leitor de CSV, ambiente e relógio. |
| `storio_archiver.sheets.masking` | Máscara própria da planilha: ID da planilha e e-mail da conta de serviço nunca vão inteiros ao log. |
| `storio_archiver.sheets.reader` | Leitura da planilha: todas as células viram um DataFrame de texto; a linha 1 é o cabeçalho. |
| `storio_archiver.sheets.state` | Contrato do estado compartilhado pelos módulos da planilha (quem cumpre é o SheetClient). |
| `storio_archiver.sheets.statuses` | Textos de status da planilha, exatamente como o legado grava e compara. |
| `storio_archiver.sheets.writer` | Escritas célula a célula: status (pela linha ou procurando o caminho na coluna A) e Job ID. |
| `storio_archiver.web` | Interface web do Storio-Archiver: servidor local, segurança, traduções, páginas e eventos ao vivo. |
| `storio_archiver.web.actions` | Apoio das rotas de ação: token de uso único, mensagem de retorno, registro e resposta (303 ou 409). |
| `storio_archiver.web.context` | Contexto da web: tudo o que as rotas e o guardião compartilham, montado em create_app. |
| `storio_archiver.web.forms` | Formulários: token de uso único (o "não repetir" de cada POST) e mensagens de retorno por sessão. |
| `storio_archiver.web.help` | Ajuda: acha o manual no idioma da tela e o CHANGELOG e monta o que a página mostra. |
| `storio_archiver.web.i18n` | Idiomas da interface: português é a chave, inglês é a tradução; datas e números por idioma. |
| `storio_archiver.web.markdown_safe` | Markdown para HTML seguro: HTML cru vira texto, links só da página ou da web, imagens só da Ajuda. |
| `storio_archiver.web.middleware` | Guardião das requisições: Host, rede, sessão, papel, origem, CSRF e cabeçalhos de segurança. |
| `storio_archiver.web.routes` | Rotas da interface web, separadas por assunto (páginas, entrada e eventos). |
| `storio_archiver.web.routes.api` | API do M0: saúde, estado do momento e eventos por cursor (JSON e SSE). |
| `storio_archiver.web.routes.archive` | Ações da Gravação: iniciar, parar, dispensar o resultado e Processar Logado (agendador: outro módulo). |
| `storio_archiver.web.routes.archive_schedule` | Agendador da Gravação: formulário único (caixa e horário), confirmação de programar e de desligar. |
| `storio_archiver.web.routes.auth` | Entrada e saída: token da janela local, senha pela rede, sair e troca de idioma. |
| `storio_archiver.web.routes.help` | Página Ajuda: manual no idioma da tela, novidades do CHANGELOG, dados do app e imagens do manual. |
| `storio_archiver.web.routes.logs` | Log: histórico paginado do ingest.log, com filtro e busca, cópia do log inteiro e o .zip para o suporte. |
| `storio_archiver.web.routes.monitor` | Monitor P5: página e JSON do rastreador, já mascarados; só existem com o modo debug ligado. |
| `storio_archiver.web.routes.pages` | Páginas da Gravação (a página inicial) e da confirmação da gravação real. |
| `storio_archiver.web.routes.scan` | Páginas e leituras da Varredura: tabela paginada, confirmação da inclusão, CSV e texto tabulado. |
| `storio_archiver.web.routes.scan_actions` | Ações da Varredura: escanear, limpar, selecionar, ordenar, adicionar na planilha e dispensar o aviso. |
| `storio_archiver.web.routes.settings` | Configurações: a página e as ações de interface, depuração, nível de log, pasta de dados e importação. |
| `storio_archiver.web.routes.settings_network` | Configurações de rede (só o papel local): acesso pela rede, senha e HTTPS. |
| `storio_archiver.web.routes.shutdown` | Encerrar o app: confirmação em página, só para o papel local e só no modo janela. |
| `storio_archiver.web.runtime` | Contrato do que a web precisa do app (app/bootstrap.Runtime atende; os testes usam um dublê). |
| `storio_archiver.web.security` | Segurança da web: papéis, senha com scrypt, checagem de Host e de origem, e cabeçalhos. |
| `storio_archiver.web.server` | Servidor web: monta o app FastAPI, sobe o uvicorn em uma thread e escolhe a porta. |
| `storio_archiver.web.sessions` | Sessões em memória: token aleatório, expiração por inatividade e absoluta. |
| `storio_archiver.web.sse` | Eventos ao vivo por SSE: um gerador por cliente, com fila limitada e retomada pelo cursor. |
| `storio_archiver.web.state` | Estado do momento: o que /api/state devolve e os dados que as páginas leem ao abrir. |
| `storio_archiver.web.state_texts` | Ponte entre os textos de estado e a tela: chave "i18n" nos retratos e tradução no idioma do pedido. |
| `storio_archiver.web.templating` | Páginas HTML: ambiente Jinja2, contexto comum (idioma, menu, escala) e página de erro. |
| `storio_archiver.web.throttle` | Limite de tentativas de senha: depois de alguns erros, a espera cresce a cada novo erro. |

### `storio_archiver`

Storio-Archiver: arquivamento em fita LTO com o Archiware P5.

Arquivo: `src/storio_archiver/__init__.py`

_Sem classes nem funções._

### `storio_archiver.__main__`

Permite rodar o app com "python -m storio_archiver".

Arquivo: `src/storio_archiver/__main__.py`

_Sem classes nem funções._

### `storio_archiver.app`

Entrada do Storio-Archiver: montagem, instância única, janela e linha de comando.

Arquivo: `src/storio_archiver/app/__init__.py`

_Sem classes nem funções._

### `storio_archiver.app.bootstrap`

Raiz de composição: monta caminhos, configuração, eventos, log e o que mais o app usa.

Arquivo: `src/storio_archiver/app/bootstrap.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Runtime` | `class Runtime` | Tudo o que o app montou para esta execução. |
| `build_runtime` | `def build_runtime(mode: str, data_dir: str \| None=None, env: Mapping[str, str] \| None=None, console: bool=False, argv: list[str] \| None=None) -> Runtime` | Monta o runtime completo e registra o cabeçalho da sessão no log. |
| `EarlyRecords` | `class EarlyRecords(logging.Handler)` | Guarda os registros feitos antes de o log existir, para reemiti-los quando ele estiver ligado. |
| `EarlyRecords.__init__` | `def __init__(self) -> None` | Começa sem nenhum registro guardado. |
| `EarlyRecords.emit` | `def emit(self, record: logging.LogRecord) -> None` | Guarda o registro em vez de gravá-lo. |
| `EarlyRecords.failed` | `def failed(self) -> bool` | Diz se algum registro guardado é de erro (a leitura do config.ini falhou). |
| `EarlyRecords.replay` | `def replay(self) -> None` | Entrega os registros guardados ao log já ligado, na ordem em que foram feitos. |
| `load_store_quietly` | `def load_store_quietly(paths: AppPaths, environ: Mapping[str, str]) -> tuple[ConfigStore, EarlyRecords]` | Lê a configuração antes de o log existir e devolve os registros dessa leitura para reemitir depois. |
| `SecretsUpdater` | `class SecretsUpdater` | Mantém o mascarador em dia quando a configuração muda (senha nova entra na máscara). |
| `SecretsUpdater.__init__` | `def __init__(self, redactor: Redactor) -> None` | Guarda o mascarador que será atualizado. |
| `SecretsUpdater.__call__` | `def __call__(self, before: Settings, after: Settings) -> None` | Acrescenta os segredos da configuração nova ao mascarador. |
| `log_session_header` | `def log_session_header(runtime: Runtime, argv: list[str], config_failed: bool=False) -> None` | Registra o cabeçalho da sessão: versão, sistema, pasta de dados, modo e configuração mascarada. |
| `shutdown_runtime` | `def shutdown_runtime(runtime: Runtime) -> None` | Para o batimento, registra o encerramento e fecha o log com tudo gravado. |

### `storio_archiver.app.cli`

Linha de comando: escolhe o modo (janela, servidor, CLI, varredura) e conduz a execução.

Arquivo: `src/storio_archiver/app/cli.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `emit` | `def emit(text: str) -> None` | Escreve uma linha no terminal, se houver terminal (o executável de janela não tem). |
| `write_out` | `def write_out(text: str) -> None` | Escreve o texto no terminal como veio (sem quebra de linha); sem terminal, não faz nada. |
| `retire_terminal` | `def retire_terminal(stream: Any) -> None` | O terminal morreu (pipe fechado, disco cheio): aponta a saída para o vazio e segue sem ela. |
| `prepare_terminal` | `def prepare_terminal() -> None` | No Windows, põe o terminal em UTF-8 antes do modo de terminal, como o legado (main.py:12-17). |
| `build_parser` | `def build_parser() -> argparse.ArgumentParser` | Monta os argumentos: os do legado (mesmos nomes e apelidos) e os novos. |
| `add_legacy_arguments` | `def add_legacy_arguments(parser: argparse.ArgumentParser) -> None` | Acrescenta os argumentos do app legado, idênticos aos de legado/Bufalos/src/main.py:411-418. |
| `main` | `def main(argv: list[str] \| None=None) -> int` | Ponto de entrada: lê os argumentos e despacha para o modo certo. |
| `run_terminal` | `def run_terminal(args: argparse.Namespace, raw: list[str]) -> int` | Roda --scan ou --cli no terminal: sem servidor, sem trava de instância e sem início automático. |
| `run_interface` | `def run_interface(args: argparse.Namespace, raw: list[str]) -> int` | Abre a interface (janela ou servidor); o trabalho todo está em app/interface.py. |
| `main_window` | `def main_window() -> int` | Ponto de entrada do executável de janela (sem terminal). |

### `storio_archiver.app.cli_modes`

Modos de linha de comando --cli e --scan: a mesma precedência e os mesmos passos de main.py:422-520.

Arquivo: `src/storio_archiver/app/cli_modes.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `resolve_cli_mode` | `def resolve_cli_mode(args: argparse.Namespace) -> tuple[bool, bool]` | Devolve (dry_run, sheet_write) do modo --cli: --dryrun-sheet &gt; --live &gt; simulação (main.py:475-483). |
| `cli_mode_name` | `def cli_mode_name(args: argparse.Namespace, dry_run: bool) -> str` | Devolve o nome do modo que aparece no cabeçalho do --cli (main.py:485). |
| `cli_header_text` | `def cli_header_text(args: argparse.Namespace, dry_run: bool) -> str` | Devolve o texto do cabeçalho do --cli, igual ao do legado (main.py:485). |
| `legacy_namespace` | `def legacy_namespace(args: argparse.Namespace) -> argparse.Namespace` | Devolve só os argumentos do legado, na ordem dele, para o detalhe "args=..." do log ficar igual. |
| `scan_dry_runs` | `def scan_dry_runs(args: argparse.Namespace) -> tuple[bool, bool]` | Devolve (dry_run do cliente P5, dry_run da varredura) do --scan, como o legado (main.py:450-451). |
| `FlowTally` | `class FlowTally` | Repassa cada evento do fluxo e guarda o que a CLI precisa no fim: contagens e o status final. |
| `FlowTally.__init__` | `def __init__(self, callback: events.EventCallback) -> None` | Começa zerado, repassando os eventos para `callback` (a saída do terminal). |
| `FlowTally.__call__` | `def __call__(self, event_type: str, data: dict[str, Any]) -> None` | Conta o item concluído com a regra da tela do legado (gui.py:1028) e repassa o evento. |
| `start_daemon` | `def start_daemon(action: Callable[[], None]) -> None` | Roda a ação em uma thread curta, fora do tratador de sinal (que não pode esperar travas). |
| `InterruptStop` | `class InterruptStop` | Ctrl+C no --cli: o primeiro pede a parada no próximo ponto seguro; o segundo encerra na hora. |
| `InterruptStop.__init__` | `def __init__(self, stop: StopToken, terminal: Terminal, spawn: Callable[[Callable[[], None]], None]=start_daemon) -> None` | Guarda o sinal de parada do fluxo, o terminal e como rodar o pedido fora do tratador. |
| `InterruptStop.__call__` | `def __call__(self, signum: int, frame: object) -> None` | Recebe o sinal: no primeiro, agenda o pedido de parada; do segundo em diante, interrompe já. |
| `InterruptStop.request_stop` | `def request_stop(self) -> None` | Pede a parada cooperativa do fluxo, avisa no terminal e registra no log. |
| `install_interrupt` | `def install_interrupt(handler: InterruptStop) -> tuple[bool, Any]` | Instala o tratador de Ctrl+C e devolve (instalado, anterior); há dois casos em que não instala. |
| `interrupt_guard` | `def interrupt_guard(handler: InterruptStop) -> Iterator[None]` | Liga o tratador de Ctrl+C durante o bloco e devolve o anterior no fim (só na thread principal). |
| `run_terminal_mode` | `def run_terminal_mode(args: argparse.Namespace, runtime: Runtime, write: Write) -> int` | Roda --scan (que tem prioridade, como no legado) ou --cli e devolve o código de saída. |
| `replay_session_header` | `def replay_session_header(runtime: Runtime, terminal: Terminal) -> int` | Mostra no terminal as linhas INFO ou acima registradas antes de o terminal estar ligado ao log. |
| `run_cli_mode` | `def run_cli_mode(args: argparse.Namespace, runtime: Runtime, terminal: Terminal, output: CliOutput, made: AppFactories \| None=None) -> int` | Roda o fluxo de gravação no terminal (main.py:474-520) e devolve o código de saída. |
| `run_flow_guarded` | `def run_flow_guarded(dry_run: bool, sheet_write: bool, ignore_schedule: bool, tally: FlowTally, deps: FlowDeps) -> bool` | Chama run_backup_flow; exceção vira log de erro e FINISHED "critical_error" (como gui.py:950-952). |
| `flow_exit_code` | `def flow_exit_code(completed: bool, tally: FlowTally) -> int` | Devolve o código de saída do --cli: 0 como no legado; 1 se o fluxo quebrou; 130 se foi parado. |
| `run_scan_mode` | `def run_scan_mode(args: argparse.Namespace, runtime: Runtime, terminal: Terminal, made: AppFactories \| None=None) -> int` | Roda a varredura no terminal (main.py:422-472): tabela e, com --auto-add, inclusão na planilha. |
| `scan_and_report` | `def scan_and_report(args: argparse.Namespace, runtime: Runtime, terminal: Terminal, made: AppFactories, writer_dry_run: bool, scanner_dry_run: bool) -> None` | Lê a planilha, varre com o cliente P5 (sempre fechado no fim), mostra a tabela e inclui se pedido. |

### `storio_archiver.app.cli_output`

Saída do terminal dos modos --cli e --scan: as linhas do cli_callback do legado e a tabela da varredura.

Arquivo: `src/storio_archiver/app/cli_output.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Terminal` | `class Terminal` | Terminal do modo de linha de comando: escreve o texto já sem segredos, uma thread por vez. |
| `Terminal.__init__` | `def __init__(self, write: Write, redact: Redact \| None=None) -> None` | Guarda quem escreve de fato (app/cli.py) e o mascarador de segredos do runtime. |
| `Terminal.write` | `def write(self, text: str) -> None` | Escreve o texto como veio (sem quebra de linha); falha do terminal nunca derruba o fluxo. |
| `Terminal.line` | `def line(self, text: str='') -> None` | Escreve o texto e a quebra de linha (o print do legado). |
| `scanning_text` | `def scanning_text(files: Any, size: Any) -> str` | Devolve a linha do evento SCANNING (main.py:501). |
| `local_partial_text` | `def local_partial_text(files: Any, size: Any) -> str` | Devolve a linha de progresso que get_local_folder_info escrevia a cada segundo (main.py:64). |
| `local_done_text` | `def local_done_text(files: Any, size: Any) -> str` | Devolve a linha final que get_local_folder_info escrevia ao terminar a pasta (main.py:70). |
| `progress_text` | `def progress_text(data: dict[str, Any]) -> str` | Devolve a linha do evento JOB_PROGRESS (main.py:504-508). |
| `waiting_text` | `def waiting_text(data: dict[str, Any]) -> str` | Devolve a linha do evento WAITING_SCHEDULE, com a janela padrão fixa do legado (main.py:513). |
| `finished_title` | `def finished_title(data: dict[str, Any]) -> str` | Devolve o título do evento FINISHED; a parada pedida ("stopped") tem título próprio (novo). |
| `PendingScan` | `class PendingScan` | Um evento SCANNING à espera do próximo passo, com os três textos já montados na chegada. |
| `PendingScan.of` | `@classmethod def of(cls, data: dict[str, Any]) -> PendingScan` | Monta os textos a partir do payload {files, size} (payload incompleto falha aqui, na chegada). |
| `CliOutput` | `class CliOutput` | O cli_callback do legado (main.py:491-518): escreve no terminal uma linha por evento do fluxo. |
| `CliOutput.__init__` | `def __init__(self, terminal: Terminal) -> None` | Liga a saída ao terminal; nenhum progresso de leitura local está pendente. |
| `CliOutput.__call__` | `def __call__(self, event_type: str, data: dict[str, Any]) -> None` | Trata um evento do fluxo; os que o legado ignorava (JOB_SUBMITTED) continuam sem linha. |
| `CliOutput.before_log` | `def before_log(self, code: str) -> None` | Avisa que uma linha de log vai sair; as da leitura local abrem e fecham o progresso da pasta. |
| `CliOutput.settle` | `def settle(self, done: bool=False) -> None` | Escreve o SCANNING guardado: com "[OK]" se a pasta terminou; com a parcial se está em leitura. |
| `CliOutput._log` | `def _log(self, data: dict[str, Any]) -> None` | Escreve "[NÍVEL] mensagem" do evento LOG (main.py:492-495). |
| `CliOutput._start` | `def _start(self, data: dict[str, Any]) -> None` | Escreve o início do lote (main.py:497). |
| `CliOutput._start_item` | `def _start_item(self, data: dict[str, Any]) -> None` | Escreve o início de um item (main.py:499). |
| `CliOutput._job_progress` | `def _job_progress(self, data: dict[str, Any]) -> None` | Reescreve a linha de progresso da gravação (main.py:503-509). |
| `CliOutput._item_complete` | `def _item_complete(self, data: dict[str, Any]) -> None` | Escreve o fim de um item com o status (main.py:511). |
| `CliOutput._waiting` | `def _waiting(self, data: dict[str, Any]) -> None` | Reescreve a linha de espera do agendador (main.py:512-514). |
| `CliOutput._finished` | `def _finished(self, data: dict[str, Any]) -> None` | Escreve o bloco final com as contagens (main.py:515-518). |
| `TerminalLogHandler` | `class TerminalLogHandler(logging.Handler)` | Imprime no terminal cada linha de log INFO ou acima, no formato do ingest.log (como o legado). |
| `TerminalLogHandler.__init__` | `def __init__(self, terminal: Terminal, redactor: RedactorLike, output: CliOutput \| None=None) -> None` | Liga o destino ao terminal; só passam os registros do app (sem a transcrição do P5). |
| `TerminalLogHandler.emit` | `def emit(self, record: logging.LogRecord) -> None` | Escreve a linha na mesma thread de quem registrou, para a ordem ser a do legado. |
| `TerminalLogHandler.handleError` | `def handleError(self, record: logging.LogRecord) -> None` | Conta a falha em silêncio (o padrão do logging escreveria no terminal por conta própria). |
| `TerminalLogHandler.attach` | `def attach(self) -> None` | Liga o destino do terminal à árvore de log do app. |
| `TerminalLogHandler.detach` | `def detach(self) -> None` | Desliga o destino do terminal da árvore de log do app. |
| `replay_log_lines` | `def replay_log_lines(terminal: Terminal, log_events: Iterable[Event]) -> int` | Escreve as linhas de log INFO ou acima já publicadas (o cabeçalho da sessão); devolve quantas. |
| `_terminal_level` | `def _terminal_level(name: object) -> bool` | Diz se o nível (pelo nome) vai para o terminal; nome desconhecido não vai. |
| `cli_banner` | `def cli_banner(header_text: str) -> list[str]` | Devolve as três linhas do cabeçalho do modo --cli (main.py:487-489). |
| `scan_banner` | `def scan_banner(scan_text: str) -> list[str]` | Devolve as três linhas do cabeçalho do modo --scan (main.py:424-426). |
| `short_path` | `def short_path(local_path: str) -> str` | Corta o caminho que passa de 45 caracteres: "..." mais os últimos 42 (main.py:463). |
| `scan_table_head` | `def scan_table_head(total: int) -> list[str]` | Devolve o total e o cabeçalho da tabela do --scan (main.py:458-460). |
| `scan_row` | `def scan_row(record: dict[str, Any]) -> str` | Devolve a linha de uma pasta na tabela do --scan (main.py:463-464). |
| `write_lines` | `def write_lines(terminal: Terminal, lines: Iterable[str]) -> None` | Escreve cada linha no terminal, na ordem. |
| `write_scan_table` | `def write_scan_table(terminal: Terminal, results: list[dict[str, Any]]) -> list[dict[str, Any]]` | Escreve a tabela do --scan e devolve as pastas marcadas ("selected"), na ordem (main.py:458-466). |
| `auto_add_start_text` | `def auto_add_start_text(count: int) -> str` | Devolve o aviso de inclusão automática na planilha (main.py:469). |
| `auto_add_result_text` | `def auto_add_result_text(msg: object) -> str` | Devolve a linha com o resultado da inclusão automática (main.py:471). |

### `storio_archiver.app.desktop`

Janela própria do app (pywebview). Único módulo que importa o pywebview.

Arquivo: `src/storio_archiver/app/desktop.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `unblock_bundle` | `def unblock_bundle() -> int` | No Windows, tira a marca "baixado da internet" das DLLs do próprio pacote; devolve quantas tirou. |
| `_drop_zone_mark` | `def _drop_zone_mark(path: str) -> bool` | Apaga o fluxo alternativo Zone.Identifier de um arquivo; devolve True se existia. |
| `webview_available` | `def webview_available() -> bool` | Diz se o pywebview está instalado nesta máquina. |
| `CloseGuard` | `class CloseGuard` | Decide se a janela pode fechar agora: com gravação em andamento, só depois da confirmação. |
| `CloseGuard.__init__` | `def __init__(self, services: Any) -> None` | Guarda os serviços (services.hub.Services) que dizem se há fluxo e se o encerramento foi pedido. |
| `CloseGuard.__call__` | `def __call__(self) -> bool` | Devolve True se a janela pode fechar agora; False manda mostrar a página de confirmação. |
| `ClosingHandler` | `class ClosingHandler` | O que fica ligado ao evento `closing` da janela: sem parâmetros, volta na hora. |
| `ClosingHandler.__init__` | `def __init__(self, window: Any, on_closing: Callable[[], bool], confirm_url: str='') -> None` | Guarda a janela, quem decide o fechamento e a página de confirmação. |
| `ClosingHandler.__call__` | `def __call__(self) -> bool` | Pergunta se pode fechar; se não puder, leva a janela para a confirmação e a mantém aberta. |
| `ClosingHandler._load_confirmation` | `def _load_confirmation(self) -> None` | Manda a janela para a página de confirmação; falha fica só no log. |
| `QuitWatcher` | `class QuitWatcher` | Thread que fecha a janela quando o encerramento é pedido pela página (POST /encerrar). |
| `QuitWatcher.__init__` | `def __init__(self, window: Any, quit: StopToken, poll: float=QUIT_POLL_SECONDS, delay: float=QUIT_DELAY_SECONDS) -> None` | Guarda a janela e o pedido de encerramento; não cria a thread. |
| `QuitWatcher.start` | `def start(self) -> None` | Sobe a thread que vigia o pedido (uma vez só). |
| `QuitWatcher.stop` | `def stop(self) -> None` | Encerra a vigia (a janela já fechou por outro caminho). |
| `QuitWatcher.join` | `def join(self, timeout: float \| None=None) -> bool` | Espera a thread da vigia; devolve True se ela terminou. |
| `QuitWatcher._run` | `def _run(self) -> None` | Espera o pedido em laço; quando chega, dá tempo à resposta e destrói a janela. |
| `WindowEventLog` | `class WindowEventLog` | Registra um evento da janela (mostrada, carregada, minimizada, restaurada, fechada) no log. |
| `WindowEventLog.__init__` | `def __init__(self, event: str) -> None` | Guarda o nome do evento. |
| `WindowEventLog.__call__` | `def __call__(self) -> None` | Grava a linha do evento; nunca levanta (não pode derrubar a janela). |
| `log_window_events` | `def log_window_events(window: Any) -> None` | Liga o registro dos eventos da janela que ajudam a entender uma queda ou travamento. |
| `open_window` | `def open_window(url: str, title: str, on_closing: Callable[[], bool], quit: StopToken \| None=None, confirm_url: str='') -> None` | Abre a janela e só volta quando ela é fechada; `on_closing` devolve False para manter aberta. |

### `storio_archiver.app.diagnostics`

Diagnóstico de quedas: falha nativa, exceção sem tratamento, sessão que não fechou e sinal de vida.

Arquivo: `src/storio_archiver/app/diagnostics.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `MemoryCounters` | `class MemoryCounters(ctypes.Structure)` | PROCESS_MEMORY_COUNTERS do Windows (DWORD é c_ulong lá). |
| `Diagnostics` | `class Diagnostics` | Liga a captura de quedas ao abrir e desliga ao fechar; avisa se a sessão anterior caiu. |
| `Diagnostics.__init__` | `def __init__(self, logs_dir: Path, version: str, mode: str) -> None` | Guarda onde gravar; não liga nada ainda. |
| `Diagnostics.start` | `def start(self) -> None` | Conta o que sobrou da sessão anterior, marca esta como aberta e liga as capturas. |
| `Diagnostics.stop` | `def stop(self) -> None` | Encerramento normal: para o sinal de vida, desliga a captura e apaga a marca de sessão aberta. |
| `Diagnostics._alive_loop` | `def _alive_loop(self) -> None` | A cada 5 minutos registra que o app segue vivo (assim se sabe quando ele parou). |
| `write_marker` | `def write_marker(logs_dir: Path, version: str, mode: str) -> None` | Grava a marca de sessão aberta com pid, hora de início e o tamanho atual do falhas.log. |
| `report_previous_session` | `def report_previous_session(logs_dir: Path) -> bool` | Se a marca da sessão anterior sobrou, registra que ela não fechou direito; True nesse caso. |
| `read_json` | `def read_json(path: Path) -> dict[str, Any] \| None` | Lê um JSON pequeno; None se não existir ou estiver ilegível. |
| `last_record_time` | `def last_record_time(jsonl: Path) -> str` | Hora do último registro do JSONL (lê só o fim do arquivo); "?" se não der. |
| `crash_since` | `def crash_since(crash: Path, offset: int) -> str` | O que o faulthandler gravou depois do offset (o fim, se for longo); vazio se nada. |
| `log_uncaught` | `def log_uncaught(kind: type[BaseException], value: BaseException, traceback: Any) -> None` | Exceção que escapou da thread principal: vai para o log com a pilha antes de o app cair. |
| `log_thread_uncaught` | `def log_thread_uncaught(args: threading.ExceptHookArgs) -> None` | Exceção que escapou de uma thread: vai para o log com o nome da thread e a pilha. |
| `log_alive` | `def log_alive(uptime: float) -> None` | Registra o sinal de vida: tempo aberto, threads vivas e memória do processo. |
| `memory_mb` | `def memory_mb() -> str` | Memória em uso pelo processo, em MB ("?" se o sistema não disser). |
| `windows_memory_mb` | `def windows_memory_mb() -> str` | Memória em uso no Windows (WorkingSetSize), com os tipos de 64 bits declarados para a API. |

### `storio_archiver.app.factories`

Fábricas reais do app, a partir do runtime: leitor da planilha, cliente P5, leitura local e varredura.

Arquivo: `src/storio_archiver/app/factories.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `AppFactories` | `class AppFactories` | Fábricas ligadas a um runtime: um só rastreador P5 e um só ambiente para tudo o que for criado. |
| `AppFactories.reader_factory` | `def reader_factory(self, settings: Settings) -> SheetClient` | Cria o leitor da planilha com ID, aba e credenciais da configuração dada (como o legado). |
| `AppFactories.writer_factory` | `def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> P5Client` | Cria um cliente P5 novo com as dependências reais e o rastreador compartilhado. |
| `AppFactories.local_info` | `def local_info(self, path_str: str, dry_run: bool, scan_callback: ScanCallback \| None=None) -> tuple[bool, int, int, str]` | Lê a pasta local (tamanho e arquivos) com o relógio do runtime e o mapa de unidades atual. |
| `AppFactories.flow_deps` | `def flow_deps(self) -> FlowDeps` | Monta o FlowDeps real do fluxo de gravação (configuração viva, relógio, parada e fábricas). |
| `AppFactories.scanner` | `def scanner(self, writer: P5Client \| None, dry_run: bool) -> FolderScanner` | Cria a varredura com o cliente P5 dado, o relógio, o rastreador e o mapa de unidades. |
| `AppFactories.non_interactive` | `def non_interactive(self) -> AppFactories` | Devolve as mesmas fábricas (rastreador, ambiente e runtime) sem permissão para abrir o OAuth. |
| `runtime_env` | `def runtime_env(runtime: Runtime) -> Mapping[str, str]` | Devolve o ambiente do runtime: o do processo mais o .env da pasta de dados (sem sobrescrever). |
| `runtime_tracker` | `def runtime_tracker(runtime: Runtime) -> P5Tracker` | Devolve o rastreador P5 do runtime: um só por execução, visto pelo fluxo e pela varredura. |
| `build_factories` | `def build_factories(runtime: Runtime, *, tracker: P5Tracker \| None=None, env: Mapping[str, str] \| None=None, allow_interactive: bool=True) -> AppFactories` | Monta as fábricas do app UMA vez por execução (quem monta guarda e reaproveita o resultado). |
| `build_flow_deps` | `def build_flow_deps(runtime: Runtime, made: AppFactories \| None=None) -> FlowDeps` | Monta o FlowDeps real a partir do runtime (com as fábricas dadas ou com fábricas novas). |
| `build_scanner` | `def build_scanner(runtime: Runtime, writer: P5Client \| None, dry_run: bool, made: AppFactories \| None=None) -> FolderScanner` | Cria a varredura a partir do runtime (com as fábricas dadas ou com fábricas novas). |

### `storio_archiver.app.heartbeat`

Batimento do servidor: publica a hora a cada segundo para as telas mostrarem que estão ao vivo.

Arquivo: `src/storio_archiver/app/heartbeat.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Heartbeat` | `class Heartbeat` | Thread que publica o evento TICK até ser parada. |
| `Heartbeat.__init__` | `def __init__(self, bus: EventBus, clock: Clock) -> None` | Guarda o barramento e o relógio; não inicia nada. |
| `Heartbeat.start` | `def start(self) -> None` | Inicia a thread do batimento (uma vez só). |
| `Heartbeat._run` | `def _run(self) -> None` | Publica a hora atual e espera um segundo, até a parada. |
| `Heartbeat.stop` | `def stop(self) -> None` | Para a thread e espera ela terminar. |

### `storio_archiver.app.instance`

Instância única por pasta de dados: trava de arquivo do sistema e ficha de quem está aberto.

Arquivo: `src/storio_archiver/app/instance.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `lock_handle` | `def lock_handle(handle: IO[str]) -> bool` | Tenta travar o arquivo sem esperar; devolve False se outro processo já tem a trava. |
| `InstanceLock` | `class InstanceLock` | Garante um só Storio-Archiver por pasta de dados e guarda como chegar nele. |
| `InstanceLock.__init__` | `def __init__(self, lock_file: Path) -> None` | Guarda os caminhos da trava e da ficha; não toca no disco. |
| `InstanceLock.acquire` | `def acquire(self, info: dict[str, Any] \| None=None) -> bool` | Pega a trava; devolve False se outra instância viva já a tem. |
| `InstanceLock.write_owner` | `def write_owner(self, info: dict[str, Any]) -> None` | Grava a ficha da instância (PID, porta, endereço) com acesso só do usuário. |
| `InstanceLock.read_owner` | `def read_owner(self) -> dict[str, Any] \| None` | Lê a ficha da instância que tem a trava; None se não houver ou estiver ilegível. |
| `InstanceLock.release` | `def release(self) -> None` | Solta a trava e apaga a ficha (só se esta instância for a dona). |

### `storio_archiver.app.interface`

Interface do app: sobe os serviços e as escutas, abre a janela ou o navegador e encerra tudo no fim.

Arquivo: `src/storio_archiver/app/interface.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `run_interface` | `def run_interface(args: argparse.Namespace, raw: list[str], emit: Emit) -> int` | Abre a interface (janela ou servidor), garantindo uma instância só por pasta de dados. |
| `close_interface` | `def close_interface(runtime: Runtime, handles: list[ServerHandle], lock: InstanceLock, diagnostics: Diagnostics \| None=None) -> None` | Encerra na ordem: escutas, serviços (se chegaram a existir), trava, diagnóstico e runtime. |
| `stop_handle` | `def stop_handle(handle: ServerHandle) -> None` | Derruba uma escuta; falha fica no log e não impede as outras nem o encerramento dos serviços. |
| `start_web` | `def start_web(runtime: Runtime, port: int \| None) -> list[ServerHandle]` | Sobe as escutas (a 1ª é sempre a local, em HTTP) e informa aos serviços as portas reais. |
| `start_https` | `def start_https(runtime: Runtime, port: int) -> list[ServerHandle]` | Sobe a escuta da rede em HTTPS; sem certificado ela não sobe (a rede nunca fica em HTTP por engano). |
| `listener_info` | `def listener_info(scheme: str, handle: ServerHandle) -> dict[str, Any]` | Descreve uma escuta que subiu: esquema, endereço, porta real e se ela atende a rede. |
| `local_url` | `def local_url(runtime: Runtime, handle: ServerHandle) -> str` | Monta o endereço local que já entra com o token desta abertura. |
| `serve` | `def serve(runtime: Runtime, handles: list[ServerHandle], no_browser: bool, emit: Emit) -> int` | Mostra a interface: janela própria quando possível; senão, navegador; no servidor, só espera. |
| `always_close` | `def always_close() -> bool` | Permite fechar a janela da segunda abertura: fechar essa janela só fecha ela. |
| `SignalStop` | `class SignalStop` | Recebe o Ctrl+C ou o pedido de término do sistema e marca que é hora de encerrar. |
| `SignalStop.__init__` | `def __init__(self) -> None` | Começa sem pedido de encerramento. |
| `SignalStop.__call__` | `def __call__(self, signum: int, frame: object) -> None` | Marca o encerramento quando o sinal chega. |
| `wait_for_interrupt` | `def wait_for_interrupt(quit: StopToken \| None=None) -> int` | Fica de pé até o Ctrl+C, o pedido de término do sistema ou o encerramento pedido pela tela. |
| `second_opening_url` | `def second_opening_url(url: str) -> str` | Acrescenta à URL da ficha a marca "segunda=1", para a instância viva registrar a abertura. |
| `attach_to_running` | `def attach_to_running(lock: InstanceLock, mode: str, no_browser: bool, emit: Emit) -> int` | Outra instância já está aberta nesta pasta de dados: leva a pessoa até ela (sem iniciar nada). |

### `storio_archiver.app.selftest`

Autoteste: sobe o app em uma pasta temporária, confere as respostas e encerra.

Arquivo: `src/storio_archiver/app/selftest.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `run` | `def run(emit: Callable[[str], None]) -> int` | Roda o autoteste e devolve 0 se tudo respondeu. |
| `run_checks` | `def run_checks(runtime: Runtime) -> list[str]` | Monta os serviços (sem início automático), sobe o servidor local, confere e derruba o servidor. |
| `fetch` | `def fetch(opener: urllib.request.OpenerDirector, url: str) -> tuple[int, str]` | Busca um endereço local e devolve (status, corpo). |
| `check` | `def check(runtime: Runtime, handle: ServerHandle) -> list[str]` | Confere saúde, entrada pelo token, página inicial, eventos e arquivos estáticos. |
| `check_pages` | `def check_pages(opener: urllib.request.OpenerDirector, handle: ServerHandle) -> list[str]` | Confere Gravação, /api/state (fluxo ocioso), Varredura e Ajuda (com o manual no pacote). |
| `check_dependencies` | `def check_dependencies() -> list[str]` | Confere as bibliotecas importadas só na hora do uso (no pacote, também as da janela). |

### `storio_archiver.app.wiring`

Montagem dos serviços: o único lugar do app que conhece as classes das quatro áreas do M2.

Arquivo: `src/storio_archiver/app/wiring.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `build_services` | `def build_services(runtime: Runtime, factories: FactoriesLike \| None=None, awake: AwakeLike \| None=None) -> Services` | Monta os serviços desta execução com UMA fábrica só e os guarda em `runtime.services`. |

### `storio_archiver.archive`

Fluxo de gravação do Storio-Archiver (Planilha -&gt; P5 -&gt; fita) e o agendador, como no legado.

Arquivo: `src/storio_archiver/archive/__init__.py`

_Sem classes nem funções._

### `storio_archiver.archive.context`

Contexto de uma execução do fluxo e de um ciclo: modo, dependências, diário, eventos e contagens.

Arquivo: `src/storio_archiver/archive/context.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Step` | `class Step(Enum)` | Resultado de uma etapa do ciclo: seguir, recomeçar o ciclo (o `continue` do legado) ou encerrar. |
| `LogLine` | `class LogLine` | Uma mensagem herdada do legado: texto simples, detalhe técnico, nível e código estável. |
| `ConfigWatch` | `class ConfigWatch` | Lembra as chaves vivas vistas por último e registra cada troca percebida pelo fluxo. |
| `ConfigWatch.__init__` | `def __init__(self, log: FlowLog) -> None` | Começa sem nada visto (a primeira leitura só é guardada). |
| `ConfigWatch.observe` | `def observe(self, settings: Settings) -> None` | Compara as chaves vivas com as da leitura anterior e registra o que mudou (antes -&gt; depois). |
| `FlowRun` | `class FlowRun` | Uma execução de run_backup_flow: os argumentos do legado, as dependências e o diário. |
| `FlowRun.settings` | `def settings(self) -> Settings` | Lê a configuração viva agora (equivale a ler config.\* no legado) e registra trocas percebidas. |
| `FlowRun.scheduler_on` | `def scheduler_on(self) -> bool` | Equivale a `config.SCHEDULER_ENABLED and not ignore_schedule`, lido na hora. |
| `FlowRun.stop_requested` | `def stop_requested(self) -> bool` | Diz se a parada foi pedida (consultado só nos pontos seguros). |
| `FlowRun.sleep` | `def sleep(self, seconds: float) -> bool` | Espera pelo relógio injetado; devolve False se a parada foi pedida antes do fim. |
| `FlowRun.emit` | `def emit(self, event_type: str, payload: dict) -> None` | Entrega um evento ao callback (como event_callback do legado) e deixa o rastro em TRACE. |
| `FlowRun.emit_waiting` | `def emit_waiting(self, flag: str \| None=None) -> None` | Emite WAITING_SCHEDULE lendo início, fim e a hora agora, na mesma ordem do legado. |
| `FlowRun.on_scan` | `def on_scan(self, files: int, size: int) -> None` | Repassa o progresso da leitura local como evento SCANNING (o scan_cb do legado). |
| `FlowRun.on_progress` | `def on_progress(self, progress_data: dict) -> None` | Repassa o progresso do job como evento JOB_PROGRESS (o prog_cb do legado), sem copiar o dict. |
| `FlowRun.set_state` | `def set_state(self, state: str) -> None` | Troca o estado do fluxo e registra a mudança (só quando o valor muda). |
| `CycleState` | `class CycleState` | O que vale durante um ciclo: leitor e cliente P5 novos, escritor da planilha e contagens. |
| `new_run` | `def new_run(dry_run: bool, event_callback: events.EventCallback, sheet_write: bool, ignore_schedule: bool, deps: FlowDeps) -> FlowRun` | Monta o contexto de uma execução, com run_id novo, diário mascarado e vigia da configuração. |

### `storio_archiver.archive.cycle`

Um ciclo do fluxo: espera da janela, conexão, leitura da planilha, lote de itens e fim de ciclo.

Arquivo: `src/storio_archiver/archive/cycle.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Pending` | `class Pending` | Os itens pendentes do ciclo: a tabela filtrada, a coluna do caminho e o total. |
| `run_cycle` | `def run_cycle(run: FlowRun) -> bool` | Roda um ciclo completo; devolve True para recomeçar (o `continue` do legado) e False para encerrar. |
| `_create_reader` | `def _create_reader(run: FlowRun) -> SheetClient` | Registra a carga da configuração e cria o leitor NOVO da planilha deste ciclo (main.py:136-143). |
| `_create_writer` | `def _create_writer(run: FlowRun, reader: SheetClient) -> tuple[P5Client, dict[str, Any]]` | Monta o p5_config e cria o cliente P5 NOVO deste ciclo; se falhar, nada fica aberto e o erro sobe. |
| `_close_quietly` | `def _close_quietly(run: FlowRun, resource: object, name: str) -> None` | Fecha um recurso que tenha close(); exceção no fechamento é engolida, como no finally do legado. |
| `_cycle_body` | `def _cycle_body(run: FlowRun, cycle: CycleState) -> Step` | O trecho do ciclo que o legado roda dentro do try (main.py:182-403). |
| `_check_connection` | `def _check_connection(run: FlowRun, cycle: CycleState) -> Step` | Valida a conexão com o P5 (main.py:183-202); em simulação a falha só gera aviso. |
| `_read_sheet` | `def _read_sheet(run: FlowRun, cycle: CycleState) -> Any` | Lê a planilha pelo leitor do ciclo (main.py:206-207); devolve o DataFrame ou None. |
| `_pending_items` | `def _pending_items(run: FlowRun, df: Any) -> Pending` | Filtra as linhas com status alvo (main.py:225-239): colunas por posição, comparação sem caixa. |
| `_process_batch` | `def _process_batch(run: FlowRun, cycle: CycleState, pending: Pending) -> Step` | Percorre os itens pendentes (main.py:260-373), com a parada e a janela conferidas antes de cada um. |
| `_item_ref` | `def _item_ref(run: FlowRun, pending: Pending, idx: int, df_idx: Any, row: Any) -> ItemRef` | Monta o item a partir da linha da tabela: caminho limpo e linha da planilha (índice + 2). |
| `_count` | `def _count(cycle: CycleState, result: ItemResult) -> None` | Soma o item na contagem do ciclo (item pulado por mudança manual não conta em sucesso nem erro). |
| `_window_closed` | `def _window_closed(run: FlowRun) -> bool` | Confere, antes de cada item, se a janela do agendador fechou (main.py:268-273). |
| `_finish_cycle` | `def _finish_cycle(run: FlowRun, cycle: CycleState, paused_by_schedule: bool) -> Step` | Fecha o lote (main.py:375-403): pausa pelo agendador, nova espera de 300 s ou FINISHED. |

### `storio_archiver.archive.deps`

Dependências injetáveis do fluxo de gravação: configuração viva, relógio, parada e fábricas.

Arquivo: `src/storio_archiver/archive/deps.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `FlowDeps` | `class FlowDeps` | Tudo o que o fluxo usa do mundo de fora; cada ciclo pede um leitor e um cliente P5 novos. |
| `config_path_text` | `def config_path_text(deps: FlowDeps) -> str` | Devolve o caminho do config.ini para o log; sem o campo, usa o que a configuração viva conhece. |

### `storio_archiver.archive.endings`

Fins de ciclo do fluxo: os ramos "agendador ativo: espera 5 minutos / senão: encerra" e a parada.

Arquivo: `src/storio_archiver/archive/endings.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Branch` | `class Branch` | Um dos ramos "agendador ativo: espera 300 s e recomeça / senão: encerra" do legado. |
| `finish_stopped` | `def finish_stopped(run: FlowRun, success_count: int, error_count: int, where: str) -> None` | Encerra por pedido de parada: registra, emite FINISHED "stopped" com as contagens do ciclo. |
| `retry_or_finish` | `def retry_or_finish(run: FlowRun, branch: Branch, success_count: int=0, error_count: int=0) -> Step` | Com agendador ativo, avisa, espera 300 s e recomeça; sem ele, encerra com FINISHED. |
| `connection_branch` | `def connection_branch(run: FlowRun, cycle: CycleState) -> Branch` | Monta o ramo da falha de conexão; o p5_config vai para o log com as senhas mascaradas. |
| `sheet_branch` | `def sheet_branch(df_is_none: bool) -> Branch` | Monta o ramo da planilha ilegível ou inválida (main.py:208-223). |
| `idle_branch` | `def idle_branch() -> Branch` | Monta o ramo da fila vazia (main.py:241-256). |
| `cycle_wait_line` | `def cycle_wait_line(settings: Settings) -> LogLine` | Monta o aviso de lote concluído com o agendador ativo, com a janela lida naquele instante. |

### `storio_archiver.archive.events`

Eventos do fluxo de gravação: nomes e construtores dos payloads, iguais aos do legado (main.py).

Arquivo: `src/storio_archiver/archive/events.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `log_payload` | `def log_payload(msg: str, level: str, complex_msg: str) -> dict[str, Any]` | Monta o payload de LOG: {msg, level, complex} (main.py:108). |
| `waiting_payload` | `def waiting_payload(start: str, end: str, now: datetime, flag: str \| None=None) -> dict[str, Any]` | Monta o payload de WAITING_SCHEDULE: {start, end, now, active: False} e a flag da variante. |
| `start_payload` | `def start_payload(total_items: int) -> dict[str, Any]` | Monta o payload de START: {total_items} (main.py:258). |
| `start_item_payload` | `def start_item_payload(index: int, total: int, path: str) -> dict[str, Any]` | Monta o payload de START_ITEM: {index, total, path} (main.py:278). |
| `scanning_payload` | `def scanning_payload(files: int, size: int) -> dict[str, Any]` | Monta o payload de SCANNING: {files, size} (main.py:313). |
| `job_submitted_payload` | `def job_submitted_payload(job_id: str, inferred: bool=False) -> dict[str, Any]` | Monta o payload de JOB_SUBMITTED: {job_id}; com Job ID deduzido, acrescenta job_id_inferred. |
| `item_complete_payload` | `def item_complete_payload(index: int, path: str, status: str) -> dict[str, Any]` | Monta o payload de ITEM_COMPLETE: {index, path, status} (main.py:290, 306, 321 e 373). |
| `finished_payload` | `def finished_payload(success_count: int, error_count: int, status: str) -> dict[str, Any]` | Monta o payload de FINISHED: {success_count, error_count, status} (main.py:199 e 398). |

### `storio_archiver.archive.factories`

Fábricas reais do fluxo: leitor da planilha, cliente P5 e leitura local, prontos para o FlowDeps.

Arquivo: `src/storio_archiver/archive/factories.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `make_reader` | `def make_reader(settings: Settings, *, env: Mapping[str, str], clock: Clock, allow_interactive: bool=True) -> SheetClient` | Cria o leitor da planilha como o legado (ID, aba e credenciais lidos da configuração na hora). |
| `make_writer` | `def make_writer(p5_config: dict[str, Any], dry_run: bool, *, clock: Clock, tracker: P5Tracker, env: Mapping[str, str]) -> P5Client` | Cria o cliente P5 do ciclo com o rastreador COMPARTILHADO (o mesmo que o Monitor P5 lê). |
| `reader_factory` | `def reader_factory(env: Mapping[str, str], clock: Clock, allow_interactive: bool=True) -> ReaderFactory` | Devolve a fábrica de leitores da planilha para o FlowDeps. |
| `writer_factory` | `def writer_factory(clock: Clock, tracker: P5Tracker, env: Mapping[str, str]) -> WriterFactory` | Devolve a fábrica de clientes P5 para o FlowDeps (um cliente novo por ciclo, mesmo rastreador). |
| `local_info` | `def local_info(clock: Clock, path_map: Mapping[str, str] \| None=None) -> LocalInfo` | Devolve a leitura local para o FlowDeps, já com o relógio e o mapa de unidades. |
| `build_flow_deps` | `def build_flow_deps(store: ConfigStore, clock: Clock, stop: StopToken, tracker: P5Tracker, env: Mapping[str, str], config_path: str \| Path \| None=None, allow_interactive: bool=True) -> FlowDeps` | Monta o FlowDeps real: configuração viva, relógio, parada e as três fábricas acima. |

### `storio_archiver.archive.flow`

Fluxo principal de gravação Planilha -&gt; P5 -&gt; fita: o laço de ciclos de main.run_backup_flow.

Arquivo: `src/storio_archiver/archive/flow.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `mode_label` | `def mode_label(dry_run: bool, sheet_write: bool) -> str` | Devolve o nome do modo como o legado escreve no primeiro log (main.py:110-112). |
| `run_backup_flow` | `def run_backup_flow(dry_run: bool, event_callback: EventCallback, sheet_write: bool=False, ignore_schedule: bool=False, *, deps: FlowDeps) -> None` | Executa o fluxo de gravação e emite os eventos para o callback, como o legado (mais a parada). |
| `_run_cycles` | `def _run_cycles(run: FlowRun) -> None` | Registra o início e repete os ciclos até um deles encerrar o fluxo (o `while True` do legado). |

### `storio_archiver.archive.flowlog`

Diário do fluxo: mensagens herdadas do legado (log + evento LOG) e mensagens novas, sempre sem senha.

Arquivo: `src/storio_archiver/archive/flowlog.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `inherited` | `def inherited(logger: AppLogger, level: str, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra uma linha que o legado já gravava: mesmo texto, mesmo detalhe e mesmo nível. |
| `describe` | `def describe(value: object) -> str` | Resume um retorno para o log: tabela vira contagem; o resto vira repr curto (nunca levanta). |
| `_table_summary` | `def _table_summary(value: object) -> str` | Devolve "tabela com N linhas e M colunas" para um DataFrame; texto vazio se não for tabela. |
| `payload_keys` | `def payload_keys(payload: object) -> str` | Descreve as chaves de um payload para o rastro; o que não é dicionário vira o nome do tipo. |
| `FlowMasker` | `class FlowMasker` | Tira as senhas do P5 e do SSH de qualquer texto do fluxo, lendo a configuração na hora. |
| `FlowMasker.__init__` | `def __init__(self, store: ConfigStore) -> None` | Guarda a configuração viva de onde saem as senhas. |
| `FlowMasker.text` | `def text(self, value: object) -> str` | Devolve o texto sem senha: URL awsock, senha solta e chave privada viram "\*\*\*". |
| `FlowMasker.p5_config` | `def p5_config(self, config: Mapping[str, Any]) -> dict[str, Any]` | Devolve uma cópia do p5_config com as senhas trocadas por "\*\*\*" (senha vazia segue vazia). |
| `MaskedFlowLogger` | `class MaskedFlowLogger(AppLogger)` | Logger da área que mascara mensagem e detalhe de TODO registro (inclusive os blocos de duração). |
| `MaskedFlowLogger.__init__` | `def __init__(self, area: str, masker: FlowMasker) -> None` | Liga o logger à área ("flow" ou "scheduler") e ao mascarador do fluxo. |
| `MaskedFlowLogger.emit` | `def emit(self, level: int, msg: str, dev: str, code: str, fields: dict[str, Any], *, exc_info: Any=None, caller_depth: int=1) -> None` | Mascara e cria o registro; a origem registrada continua sendo quem chamou. |
| `FlowLog` | `class FlowLog` | Equivale ao log() de run_backup_flow: grava no log e emite o evento LOG; o resto é só log novo. |
| `FlowLog.__init__` | `def __init__(self, event_callback: EventCallback, masker: FlowMasker) -> None` | Liga o diário ao callback de eventos e ao mascarador. |
| `FlowLog.legacy` | `def legacy(self, msg: str, complex_msg: str='', level: str='info', *, code: str='', **fields: Any) -> None` | Registra uma mensagem do legado (mesmo texto e nível) e emite o evento LOG, nessa ordem. |
| `FlowLog.notice` | `def notice(self, msg: str, complex_msg: str='', level: str='info', *, code: str, **fields: Any) -> None` | Registra uma mensagem NOVA que a tela precisa ver: log e evento LOG, sem a marca do legado. |
| `FlowLog._publish` | `def _publish(self, msg: str, complex_msg: str, level: str, code: str, fields: dict[str, Any]) -> None` | Mascara, grava no log da área do código e entrega o evento LOG ao callback. |
| `FlowLog.extra` | `def extra(self, level: str, msg: str, dev: str='', *, code: str, **fields: Any) -> None` | Registra uma mensagem nova (que o legado não tinha): só no log, sem evento, com código estável. |
| `FlowLog.enabled` | `def enabled(self, level: str) -> bool` | Diz se o nível está ligado (para não montar texto caro à toa). |
| `FlowLog.timed` | `def timed(self, msg: str, *, code: str, **fields: Any) -> AbstractContextManager[None]` | Devolve o bloco que registra início, fim e duração de uma etapa (nível DEBUG). |
| `FlowLog.call` | `def call(self, label: str, func: Callable[..., T], *args: Any, **kwargs: Any) -> T` | Faz uma chamada externa (planilha, P5, disco) registrando método, duração e resultado. |
| `FlowLog._logger` | `def _logger(self, code: str) -> AppLogger` | Escolhe a área do registro pelo prefixo do código ("SCHED-" vai para o agendador). |

### `storio_archiver.archive.item`

Processamento de um item da fila: do caminho na planilha ao status final (main.py:275-373).

Arquivo: `src/storio_archiver/archive/item.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ItemRef` | `class ItemRef` | Um item da fila: posição no lote, total do lote, caminho limpo e linha na planilha. |
| `ItemResult` | `class ItemResult` | Como o item terminou: o status do ITEM_COMPLETE e em qual contagem ele entra. |
| `clean_path` | `def clean_path(cell: object) -> str` | Limpa a célula do caminho como o legado: espaços, aspas simples ou duplas e espaços de novo. |
| `is_invalid_path` | `def is_invalid_path(local_path: str) -> bool` | Diz se o caminho é vazio ou um dos textos de célula vazia ("nan", "none", "null"). |
| `process_item` | `def process_item(run: FlowRun, cycle: CycleState, item: ItemRef) -> ItemResult` | Processa um item: START_ITEM, validações, "Processando", P5 e status final, com ITEM_COMPLETE. |
| `_run_steps` | `def _run_steps(run: FlowRun, cycle: CycleState, item: ItemRef) -> ItemResult` | Encadeia as etapas do item; a primeira que falha encerra o item pelo bloco de erro único. |
| `_fail` | `def _fail(run: FlowRun, cycle: CycleState, item: ItemRef, status: str) -> ItemResult` | Bloco único de erro no item: grava o status, conta o erro e emite ITEM_COMPLETE. |
| `_changed_live_status` | `def _changed_live_status(run: FlowRun, cycle: CycleState, item: ItemRef) -> str \| None` | Relê o status da linha na planilha; devolve o texto vivo se ele deixou de ser um alvo. |
| `_mark_processing` | `def _mark_processing(run: FlowRun, cycle: CycleState, item: ItemRef) -> None` | Grava "Processando" na planilha (a partir daqui o item vai até o status final, sem parada). |
| `_scan_local` | `def _scan_local(run: FlowRun, item: ItemRef) -> tuple[int, int] \| None` | Lê a pasta local (tamanho e arquivos); devolve None quando a validação local falha. |
| `_convert_path` | `def _convert_path(run: FlowRun, cycle: CycleState, item: ItemRef) -> str` | Converte o caminho do Windows para o caminho no servidor P5. |
| `_check_tape` | `def _check_tape(run: FlowRun, cycle: CycleState, size_bytes: int) -> bool` | Valida fita e espaço no plano; devolve False quando o P5 reprova. |
| `_submit` | `def _submit(run: FlowRun, cycle: CycleState, p5_path: str) -> tuple[bool, str]` | Submete o arquivamento; com sucesso, emite JOB_SUBMITTED e devolve (True, Job ID). |
| `_monitor_and_finish` | `def _monitor_and_finish(run: FlowRun, cycle: CycleState, item: ItemRef, job_id: str, size_bytes: int, file_count: int) -> ItemResult` | Grava o Job ID, acompanha o job até o fim e grava o status final (main.py:353-373). |

### `storio_archiver.archive.local_scan`

Leitura local da pasta a gravar: tamanho e quantidade de arquivos (get_local_folder_info do legado).

Arquivo: `src/storio_archiver/archive/local_scan.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ScanTotals` | `class ScanTotals` | Somas da leitura em andamento e a hora do último aviso de progresso. |
| `local_folder` | `def local_folder(path_str: str, path_map: Mapping[str, str] \| None=None) -> Path` | Devolve a pasta no disco desta máquina: no Windows é o próprio caminho; fora dele vale o path_map. |
| `get_local_folder_info` | `def get_local_folder_info(path_str: str, dry_run: bool, scan_callback: ScanCallback \| None=None, *, clock: Clock, path_map: Mapping[str, str] \| None=None) -> tuple[bool, int, int, str]` | Confere a pasta local e soma tamanho e arquivos; devolve (ok, bytes, arquivos, erro). |
| `_missing_folder` | `def _missing_folder(logger: AppLogger, path_str: str, folder_path: Path, dry_run: bool, scan_callback: ScanCallback \| None) -> tuple[bool, int, int, str]` | Trata a pasta ausente (main.py:31-45): simula 250 GB em dry-run; fora dele, devolve o erro. |
| `_walk_folder` | `def _walk_folder(logger: AppLogger, path_str: str, folder_path: Path, scan_callback: ScanCallback \| None, clock: Clock) -> tuple[bool, int, int, str]` | Percorre a pasta com os.walk (main.py:47-76), avisando o progresso a cada segundo do relógio. |
| `_add_file` | `def _add_file(logger: AppLogger, f_path: Path, totals: ScanTotals) -> None` | Soma um arquivo que existe e não é atalho (symlink); erro de leitura vira só um registro DEBUG. |
| `_progress` | `def _progress(logger: AppLogger, totals: ScanTotals, scan_callback: ScanCallback \| None) -> None` | Avisa o progresso parcial pelo callback (o legado também escrevia no terminal; aqui não). |

### `storio_archiver.archive.schedule`

Agendador do fluxo: a checagem da janela de horário e a espera de 5 em 5 segundos pela abertura.

Arquivo: `src/storio_archiver/archive/schedule.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `window_rule` | `def window_rule(start: dt_time, end: dt_time, current: dt_time) -> tuple[bool, str]` | Aplica a regra da janela (main.py:90-95) e devolve (ativa, nome da regra usada). |
| `is_within_schedule` | `def is_within_schedule(start_str: str, end_str: str, now: datetime) -> tuple[bool, str]` | Diz se `now` está dentro da janela HH:MM; horário inválido libera a execução, como no legado. |
| `wait_for_window` | `def wait_for_window(run: FlowRun) -> bool` | Espera a janela abrir (main.py:117-134); devolve False se a parada foi pedida durante a espera. |
| `_log_waiting` | `def _log_waiting(run: FlowRun, sched_msg: str) -> None` | Registra, uma vez por espera, que o fluxo está fora da janela (lendo o horário de novo). |

### `storio_archiver.archive.sheet_updater`

Escritas do fluxo na planilha, com a simulação embutida (update_sheet_status/job_id do legado).

Arquivo: `src/storio_archiver/archive/sheet_updater.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetUpdater` | `class SheetUpdater` | Grava status e Job ID na planilha; em simulação sem escrita, só registra o que gravaria. |
| `SheetUpdater.__init__` | `def __init__(self, reader: SheetClient, dry_run: bool, sheet_write: bool, log: FlowLog) -> None` | Guarda o leitor do ciclo, o modo do fluxo e o diário. |
| `SheetUpdater.simulated` | `@property def simulated(self) -> bool` | Diz se a planilha NÃO é tocada: simulação sem a opção de escrever na planilha. |
| `SheetUpdater.update_status` | `def update_status(self, path: str, status: str, row: int) -> bool` | Atualiza o status da linha (main.py:145-152); falha da planilha vira só um aviso. |
| `SheetUpdater.update_job_id` | `def update_job_id(self, job_id: str, row: int) -> bool` | Atualiza o Job ID da linha (main.py:154-161); falha da planilha vira só um aviso. |

### `storio_archiver.config`

Configuração do Storio-Archiver: o mesmo config.ini do legado, lido sem gravar e editado com segurança.

Arquivo: `src/storio_archiver/config/__init__.py`

_Sem classes nem funções._

### `storio_archiver.config.coerce`

Conversões tolerantes de texto para número: valor inválido vira o padrão, com aviso.

Arquivo: `src/storio_archiver/config/coerce.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `warn_invalid` | `def warn_invalid(message: str) -> None` | Registra um aviso de valor inválido com o código estável CONFIG-INVALID. |
| `to_int` | `def to_int(value: str, default: int, key: str, minimum: int \| None=None, maximum: int \| None=None) -> int` | Converte com int() como o legado; inválido ou fora da faixa cai no padrão com aviso. |
| `to_float` | `def to_float(value: str, default: float, key: str) -> float` | Converte com float() como o legado; inválido cai no padrão com aviso. |

### `storio_archiver.config.loader`

Carregador do config.ini com as mesmas regras de leitura de legado/Bufalos/src/config.py.

Arquivo: `src/storio_archiver/config/loader.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `parse_bool` | `def parse_bool(value: str, extra_true: tuple[str, ...]=()) -> bool` | Converte texto em bool como o legado: "true", "1" ou "yes" (mais os extras), em qualquer caixa. |
| `parse_ini_flat` | `def parse_ini_flat(path: Path) -> dict[str, str]` | Lê o config.ini como um dicionário plano com chaves em minúsculas (a última ocorrência vence). |
| `_describe` | `def _describe(exc: Exception) -> str` | Resume o erro de leitura sem copiar o conteúdo da linha (ela pode ter uma senha). |
| `_flatten` | `def _flatten(parser: configparser.ConfigParser) -> dict[str, str]` | Junta todas as seções em um dicionário só, na ordem do arquivo. |
| `_interpolated` | `def _interpolated(parser: configparser.ConfigParser, section: str, key: str, raw: str) -> str` | Devolve o valor com a interpolação do legado; se ela falhar ("%" solto), o valor literal. |
| `load_dotenv_into` | `def load_dotenv_into(env: dict[str, str], paths: AppPaths) -> None` | Carrega o .env da pasta de dados em `env`, sem sobrescrever o que já está no ambiente. |
| `_resolve_dotenv` | `def _resolve_dotenv(pairs: Iterable[tuple[str, str \| None]], env: Mapping[str, str]) -> dict[str, str \| None]` | Expande ${VAR} como o python-dotenv faz sem sobrescrever: o ambiente vence o próprio .env. |
| `load_settings` | `def load_settings(paths: AppPaths, env: Mapping[str, str]) -> Settings` | Lê o config.ini e o ambiente e devolve a configuração; não grava nada. |
| `settings_from_flat` | `def settings_from_flat(flat: Mapping[str, str], env: Mapping[str, str], config_dir: Path, config_exists: bool) -> Settings` | Monta Settings a partir do dicionário plano e do ambiente (função pura). |
| `_p5_fields` | `def _p5_fields(flat: Mapping[str, str]) -> dict[str, Any]` | Lê debug e os dados do P5 local (config.py:68, 100-104). |
| `_ssh_fields` | `def _ssh_fields(flat: Mapping[str, str], p5: Mapping[str, Any]) -> dict[str, Any]` | Lê o SSH com os padrões encadeados nos dados do P5 (config.py:107-115). |
| `_sheet_fields` | `def _sheet_fields(flat: Mapping[str, str]) -> dict[str, Any]` | Lê a planilha e o agendador (config.py:118-120, 144-146); o ID não tem padrão embutido. |
| `_env_fields` | `def _env_fields(env: Mapping[str, str]) -> dict[str, Any]` | Lê as variáveis de ambiente do legado (config.py:193-194 e lto_writer.py:137). |
| `_google_creds` | `def _google_creds(flat: Mapping[str, str], env: Mapping[str, str], config_dir: Path) -> str \| None` | Escolhe a credencial Google pelos 4 apelidos e pelo ambiente (config.py:179-190). |

### `storio_archiver.config.model`

Modelo imutável da configuração: os valores herdados do legado e as chaves novas.

Arquivo: `src/storio_archiver/config/model.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `mask_id` | `def mask_id(value: str) -> str` | Mascara um identificador mantendo só os 4 primeiros caracteres. |
| `Settings` | `class Settings` | Instantâneo imutável da configuração; os padrões são os do legado. |
| `Settings.p5_config` | `def p5_config(self) -> dict[str, Any]` | Devolve as 14 chaves que o legado monta em main.py:163-178, na mesma ordem. |
| `Settings.masked` | `def masked(self) -> dict[str, Any]` | Devolve todos os campos para log e tela, com os segredos trocados por "\*\*\*". |

### `storio_archiver.config.newkeys`

Chaves novas do config.ini (web_\*, log_\*, p5_plan_id, p5_client, path_map_\*); o legado as ignora.

Arquivo: `src/storio_archiver/config/newkeys.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `new_fields` | `def new_fields(flat: Mapping[str, str]) -> dict[str, Any]` | Monta os campos novos de Settings; chave ausente, vazia ou inválida usa o padrão. |
| `parse_path_map` | `def parse_path_map(flat: Mapping[str, str]) -> dict[str, str]` | Lê as chaves path_map_&lt;letra&gt; como {"&lt;LETRA&gt;:": caminho no servidor}. |
| `_text` | `def _text(flat: Mapping[str, str], key: str, default: str) -> str` | Lê um texto; ausente ou vazio usa o padrão. |
| `_flag` | `def _flag(flat: Mapping[str, str], key: str, default: bool) -> bool` | Lê um sim/não ("true", "1", "yes", "on"); ausente ou vazio usa o padrão. |
| `_number` | `def _number(flat: Mapping[str, str], key: str, default: int, minimum: int, maximum: int) -> int` | Lê um inteiro dentro da faixa; ausente, vazio ou inválido usa o padrão. |
| `_choice` | `def _choice(flat: Mapping[str, str], key: str, default: str, options: tuple[str, ...]) -> str` | Lê uma opção de uma lista fechada, sem diferenciar maiúsculas; inválida usa o padrão. |
| `_ui_scale` | `def _ui_scale(flat: Mapping[str, str]) -> int` | Lê o tamanho da interface (90, 100, 115, 130 ou 150); outro valor usa 100. |

### `storio_archiver.config.redaction`

Máscara de segredos para log, tela e pacote de suporte.

Arquivo: `src/storio_archiver/config/redaction.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Redactor` | `class Redactor` | Troca segredos conhecidos e padrões sensíveis por "\*\*\*" em qualquer texto. |
| `Redactor.__init__` | `def __init__(self, secrets: Iterable[str]=()) -> None` | Cria o mascarador já com os segredos informados. |
| `Redactor.add` | `def add(self, secret: str, keep: int=0) -> None` | Registra um segredo (ignora vazio e menor que 4 caracteres); `keep` mantém o começo visível. |
| `Redactor.redact` | `def redact(self, text: str) -> str` | Devolve o texto com segredos, senha de awsock:// e chaves privadas mascarados. |
| `secret_forms` | `def secret_forms(secret: str) -> set[str]` | Devolve o segredo como ele aparece cru, dentro de um repr() e dentro de um JSON (com e sem \u). |
| `add_settings_secrets` | `def add_settings_secrets(redactor: Redactor, settings: Settings) -> None` | Registra no mascarador os segredos de uma configuração (use também quando ela mudar). |
| `redactor_for` | `def redactor_for(settings: Settings) -> Redactor` | Cria o mascarador com as senhas, o hash da senha web e o ID da planilha (4 primeiros visíveis). |

### `storio_archiver.config.store`

Configuração viva: instantâneo imutável em memória e gravação segura no config.ini.

Arquivo: `src/storio_archiver/config/store.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `bool_text` | `def bool_text(enabled: bool) -> str` | Devolve "true" ou "false", como o legado grava (str(enabled).lower()). |
| `valid_time` | `def valid_time(value: str) -> str` | Confere um horário HH:MM (00:00 a 23:59) e o devolve sem espaços; inválido levanta ValueError. |
| `ConfigStore` | `class ConfigStore` | Guarda a configuração atual, grava mudanças no config.ini e avisa os assinantes. |
| `ConfigStore.__init__` | `def __init__(self, paths: AppPaths, env: Mapping[str, str]) -> None` | Lê o config.ini uma vez (sem gravar nada) e guarda o instantâneo. |
| `ConfigStore.current` | `def current(self) -> Settings` | Devolve o instantâneo imutável atual (barato; não toca no disco). |
| `ConfigStore.reload` | `def reload(self) -> Settings` | Lê o config.ini de novo por inteiro e avisa os assinantes se algo mudou. |
| `ConfigStore.set_processar_logado` | `def set_processar_logado(self, enabled: bool) -> Settings` | Liga ou desliga "Processar Logado" na hora e grava em [GoogleSheets] processar_Logado. |
| `ConfigStore.set_scheduler` | `def set_scheduler(self, enabled: bool, start: str \| None=None, end: str \| None=None) -> Settings` | Muda o agendador na hora e grava as três chaves em [Scheduler]; horário inválido dá ValueError. |
| `ConfigStore.set_debug` | `def set_debug(self, enabled: bool) -> Settings` | Liga ou desliga o modo debug na hora e grava em [General] debug. |
| `ConfigStore.set_values` | `def set_values(self, section: str, values: Mapping[str, str]) -> Settings` | Grava as chaves no config.ini e atualiza só elas no instantâneo (o resto fica como na abertura). |
| `ConfigStore._change` | `def _change(self, section: str, values: Mapping[str, str], saved: str, failed: str) -> Settings` | Grava, troca o instantâneo e avisa os assinantes; `saved` e `failed` são os textos de log. |
| `ConfigStore._apply` | `def _apply(self, section: str, values: Mapping[str, str], saved: str, failed: str) -> Settings` | Grava, troca o instantâneo e enfileira o aviso dentro da trava; devolve o instantâneo novo. |
| `ConfigStore.subscribe` | `def subscribe(self, callback: Subscriber) -> Callable[[], None]` | Registra um assinante (antes, depois) e devolve a função que cancela a assinatura. |
| `ConfigStore._unsubscribe` | `def _unsubscribe(self, callback: Subscriber) -> None` | Remove um assinante, se ainda estiver registrado. |
| `ConfigStore._build` | `def _build(self) -> Settings` | Monta o instantâneo a partir do dicionário plano em memória e do ambiente. |
| `ConfigStore._persist` | `def _persist(self, section: str, values: Mapping[str, str], saved: str, failed: str) -> None` | Grava no arquivo; como no legado, falha de disco vira erro em log e o valor segue valendo. |
| `ConfigStore._queue` | `def _queue(self, before: Settings, after: Settings) -> None` | Enfileira o aviso de uma mudança na ordem em que ela aconteceu (chamar com a trava). |
| `ConfigStore._deliver` | `def _deliver(self) -> None` | Entrega os avisos pendentes em ordem; se outra thread já entrega, ela leva também os novos. |
| `ConfigStore._drain` | `def _drain(self) -> None` | Esvazia a fila de avisos, uma mudança por vez, chamando os assinantes fora da trava. |
| `ConfigStore._notify` | `def _notify(self, before: Settings, after: Settings, subscribers: list[Subscriber]) -> None` | Registra o que mudou (mascarado) e chama os assinantes. |

### `storio_archiver.config.writer`

Editor de linhas do config.ini: troca só a linha alterada e grava de forma atômica.

Arquivo: `src/storio_archiver/config/writer.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `IniLine` | `class IniLine` | Uma linha do arquivo, classificada como o configparser do legado a leria. |
| `IniScanner` | `class IniScanner` | Classifica as linhas guardando o mesmo estado do configparser (seção, chave e recuo). |
| `IniScanner.__init__` | `def __init__(self) -> None` | Começa fora de qualquer seção. |
| `IniScanner.feed` | `def feed(self, body: str, eol: str) -> IniLine` | Classifica a próxima linha do arquivo. |
| `set_ini_values` | `def set_ini_values(path: Path, section: str, values: Mapping[str, str]) -> None` | Troca as chaves onde já existem (em qualquer seção) ou as acrescenta em `section`; nada mais muda. |
| `edit_ini_bytes` | `def edit_ini_bytes(data: bytes, section: str, values: Mapping[str, str]) -> bytes` | Aplica as trocas ao conteúdo do arquivo e devolve os novos bytes (função pura). |
| `_validate` | `def _validate(section: str, values: Mapping[str, str]) -> None` | Recusa nomes e valores que quebrariam o arquivo (quebra de linha, "=" na chave, chave repetida). |
| `_escape` | `def _escape(value: str) -> str` | Dobra o "%" para o legado e o app novo lerem o mesmo valor (interpolação do configparser). |
| `_dominant_eol` | `def _dominant_eol(text: str) -> str` | Descobre o fim de linha mais usado no arquivo; arquivo sem linhas usa o do sistema. |
| `_scan` | `def _scan(text: str) -> list[IniLine]` | Quebra o texto em linhas (guardando o fim de cada uma) e classifica todas. |
| `_replace_all` | `def _replace_all(lines: list[IniLine], key: str, value: str) -> bool` | Troca o valor em todas as ocorrências da chave; devolve False se ela não existe. |
| `_with_value` | `def _with_value(body: str, value: str) -> str` | Reescreve só o valor da linha, mantendo recuo, nome como foi escrito e separador. |
| `_append` | `def _append(lines: list[IniLine], section: str, values: Mapping[str, str], eol: str) -> None` | Acrescenta as chaves ao fim da seção pedida, criando a seção se ela não existir. |
| `_append_indent` | `def _append_indent(lines: list[IniLine], position: int) -> str` | Escolhe o recuo da chave nova para o configparser não ler as linhas seguintes como continuação. |
| `_leading` | `def _leading(body: str) -> str` | Devolve os espaços e tabulações do começo da linha. |
| `_section_end` | `def _section_end(lines: list[IniLine], section: str) -> int \| None` | Devolve o índice da última chave da seção (ou do cabeçalho, se vazia); None se não existe. |
| `_find_section` | `def _find_section(lines: list[IniLine], section: str) -> int \| None` | Acha o cabeçalho da seção: primeiro com o nome exato, depois sem diferenciar maiúsculas. |
| `_write_atomic` | `def _write_atomic(path: Path, data: bytes) -> None` | Grava em um temporário na mesma pasta e troca pelo arquivo final de uma vez. |
| `replace_with_retry` | `def replace_with_retry(temp: Path, path: Path, sleep: Callable[[float], None]=time.sleep) -> None` | Troca o arquivo com os.replace; se ele estiver em uso (PermissionError), tenta mais algumas vezes. |

### `storio_archiver.core`

Base do Storio-Archiver: caminhos, relógio, parada e eventos (só biblioteca padrão).

Arquivo: `src/storio_archiver/core/__init__.py`

_Sem classes nem funções._

### `storio_archiver.core.awake`

Computador acordado durante a gravação: impede a suspensão do sistema (a tela pode apagar).

Arquivo: `src/storio_archiver/core/awake.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `AwakeBackend` | `class AwakeBackend(Protocol)` | O jeito de cada sistema de impedir a suspensão. |
| `AwakeBackend.start` | `def start(self, reason: str) -> bool` | Impede a suspensão; devolve True se conseguiu. |
| `AwakeBackend.stop` | `def stop(self) -> None` | Volta a permitir a suspensão. |
| `NullBackend` | `class NullBackend` | Linux e qualquer sistema sem suporte: não faz nada. |
| `NullBackend.start` | `def start(self, reason: str) -> bool` | Não impede nada e diz que não conseguiu. |
| `NullBackend.stop` | `def stop(self) -> None` | Não há o que desfazer. |
| `WindowsBackend` | `class WindowsBackend` | Windows: SetThreadExecutionState, que vale para a thread que chamou. |
| `WindowsBackend.__init__` | `def __init__(self, kernel32: Any=None) -> None` | Guarda a biblioteca (None = ctypes.windll.kernel32, pego só em start()). |
| `WindowsBackend.start` | `def start(self, reason: str) -> bool` | Pede ao sistema que não suspenda enquanto esta thread estiver trabalhando. |
| `WindowsBackend.stop` | `def stop(self) -> None` | Devolve o estado normal da thread (a suspensão volta a ser permitida). |
| `MacBackend` | `class MacBackend` | Mac: um processo caffeinate que morre junto com o app (-w &lt;pid&gt;). |
| `MacBackend.__init__` | `def __init__(self, popen: Callable[..., Any]=subprocess.Popen, pid: int \| None=None) -> None` | Guarda como criar o processo e o pid a vigiar (None = o deste processo, lido em start()). |
| `MacBackend.start` | `def start(self, reason: str) -> bool` | Sobe o caffeinate ligado ao pid do app; se já houver um vivo, reaproveita. |
| `MacBackend.stop` | `def stop(self) -> None` | Encerra o caffeinate, se ele foi criado. |
| `default_backend` | `def default_backend(platform: str=sys.platform) -> AwakeBackend` | Escolhe o jeito do sistema: Windows, Mac ou nenhum (não toca no sistema ao escolher). |
| `AwakeGuard` | `class AwakeGuard` | Pede e devolve o "não suspender" aos pares; nunca levanta. |
| `AwakeGuard.__init__` | `def __init__(self, backend: AwakeBackend \| None=None) -> None` | Guarda o jeito do sistema (None = default_backend()). |
| `AwakeGuard.acquire` | `def acquire(self, reason: str) -> bool` | Impede a suspensão; falha (ou sistema sem suporte) devolve False. |
| `AwakeGuard.release` | `def release(self) -> None` | Volta a permitir a suspensão; sem acquire antes, não faz nada. |
| `AwakeGuard.active` | `@property def active(self) -> bool` | Diz se a suspensão está impedida agora. |

### `storio_archiver.core.clock`

Relógio injetável: mesmas esperas do legado, mas interrompíveis e testáveis.

Arquivo: `src/storio_archiver/core/clock.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Clock` | `class Clock(Protocol)` | Contrato de relógio usado pelo fluxo e pelo monitor do P5. |
| `Clock.now` | `def now(self) -> datetime` | Devolve a hora local atual. |
| `Clock.time` | `def time(self) -> float` | Devolve os segundos desde a época (como time.time). |
| `Clock.sleep` | `def sleep(self, seconds: float, stop: StopToken \| None=None) -> bool` | Dorme `seconds` no total; devolve False se a parada foi pedida antes do fim. |
| `SystemClock` | `class SystemClock` | Relógio real do sistema. |
| `SystemClock.now` | `def now(self) -> datetime` | Devolve a hora local atual. |
| `SystemClock.time` | `def time(self) -> float` | Devolve os segundos desde a época. |
| `SystemClock.sleep` | `def sleep(self, seconds: float, stop: StopToken \| None=None) -> bool` | Dorme em fatias curtas contra um prazo fixo, para responder à parada e ao Ctrl+C. |
| `FakeClock` | `class FakeClock` | Relógio de teste: avança o tempo sem dormir e registra cada espera pedida. |
| `FakeClock.__init__` | `def __init__(self, start: datetime \| None=None) -> None` | Começa em `start` (padrão: 01/01/2026 12:00). |
| `FakeClock.now` | `def now(self) -> datetime` | Devolve a hora simulada. |
| `FakeClock.time` | `def time(self) -> float` | Devolve a hora simulada em segundos desde a época. |
| `FakeClock.advance` | `def advance(self, seconds: float) -> None` | Avança a hora simulada. |
| `FakeClock.sleep` | `def sleep(self, seconds: float, stop: StopToken \| None=None) -> bool` | Registra a espera, avança o tempo e respeita um pedido de parada já feito. |

### `storio_archiver.core.events`

Barramento de eventos: o fluxo publica; telas, log e CLI consomem por cursor.

Arquivo: `src/storio_archiver/core/events.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Event` | `class Event` | Um evento publicado no barramento. |
| `Event.to_dict` | `def to_dict(self) -> dict[str, Any]` | Converte o evento para um dicionário simples (JSON). |
| `EventBus` | `class EventBus` | Guarda os eventos recentes por tópico e avisa os assinantes sem nunca travar quem publica. |
| `EventBus.__init__` | `def __init__(self, clock: Clock \| None=None, capacity_state: int=2000, capacity_log: int=5000) -> None` | Cria o barramento com um buffer circular por tópico. |
| `EventBus.publish` | `def publish(self, type: str, data: dict[str, Any] \| None=None, topic: str=TOPIC_STATE) -> Event` | Publica um evento; nunca bloqueia e nunca deixa erro de assinante subir. |
| `EventBus._append` | `def _append(self, topic: str, event: Event) -> None` | Guarda o evento no buffer do tópico, anotando o que saiu por falta de espaço. |
| `EventBus._notify` | `def _notify(self, callback: Callable[[Event], None], event: Event) -> None` | Chama um assinante engolindo qualquer erro dele. |
| `EventBus.subscribe` | `def subscribe(self, callback: Callable[[Event], None]) -> Callable[[], None]` | Registra um assinante e devolve a função que cancela a assinatura. |
| `EventBus._unsubscribe` | `def _unsubscribe(self, callback: Callable[[Event], None]) -> None` | Remove um assinante, se ainda estiver registrado. |
| `EventBus.cursor` | `def cursor(self) -> str` | Devolve o cursor atual, no formato "&lt;boot_id&gt;:&lt;seq&gt;". |
| `EventBus.since` | `def since(self, cursor: str \| None, topics: Iterable[str] \| None=None, limit: int=500) -> tuple[list[Event], str, bool]` | Devolve os eventos depois do cursor: (eventos, novo cursor, reset). |
| `EventBus._parse_cursor` | `def _parse_cursor(self, cursor: str \| None) -> tuple[int, bool]` | Lê o cursor; devolve (seq, válido). Cursor de outra execução é inválido. |
| `EventBus._lost_events` | `def _lost_events(self, after: int, wanted: set[str]) -> bool` | Diz se algum evento depois do cursor já saiu do buffer (precisa de estado novo). |

### `storio_archiver.core.formatting`

Formatações que o legado fazia na tela e na varredura: tempo restante, GB e bytes com ponto de milhar.

Arquivo: `src/storio_archiver/core/formatting.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `format_eta` | `def format_eta(seconds: float) -> str` | Formata o tempo restante como "HH:MM:SS", "MM:SS" ou "Finalizado" (gui.py:957-964). |
| `format_gb` | `def format_gb(size_bytes: float) -> str` | Formata bytes como GB com uma casa decimal, ex.: "12.3 GB" (gui.py:1000-1001). |
| `format_thousands_br` | `def format_thousands_br(value: int) -> str` | Formata o número com ponto como separador de milhar, ex.: 1234567 vira "1.234.567". |
| `format_bytes_br` | `def format_bytes_br(value: int) -> str` | Formata bytes com ponto de milhar e o sufixo " B", ex.: "1.234.567 B" (scanner.py:621 e 632). |

### `storio_archiver.core.paths`

Onde ficam os arquivos: pasta de dados gravável e recursos somente leitura do pacote.

Arquivo: `src/storio_archiver/core/paths.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `AppPaths` | `class AppPaths` | Caminhos usados pelo app nesta execução. |
| `is_frozen` | `def is_frozen() -> bool` | Diz se o app roda como executável empacotado. |
| `package_dir` | `def package_dir() -> Path` | Devolve a pasta do pacote storio_archiver (no executável, dentro da pasta de extração). |
| `resource_dir` | `def resource_dir() -> Path` | Devolve a pasta de recursos somente leitura (templates, static, locales). |
| `executable_dir` | `def executable_dir() -> Path` | Devolve a pasta do executável; no Mac, a pasta que contém o .app. |
| `user_data_dir` | `def user_data_dir(env: Mapping[str, str]) -> Path` | Devolve a pasta de dados do usuário conforme o sistema. |
| `dev_root` | `def dev_root() -> Path \| None` | Devolve a raiz do repositório quando o app roda do código-fonte. |
| `resolve_data_dir` | `def resolve_data_dir(cli_value: str \| None, env: Mapping[str, str]) -> tuple[Path, bool]` | Escolhe a pasta de dados: (pasta, modo portátil). |
| `build_paths` | `def build_paths(cli_value: str \| None=None, env: Mapping[str, str] \| None=None) -> AppPaths` | Monta todos os caminhos do app sem criar nada no disco. |
| `resolve_relative` | `def resolve_relative(base: Path, value: str) -> Path` | Resolve um caminho relativo contra `base`; caminho absoluto fica como está. |
| `ensure_dirs` | `def ensure_dirs(paths: AppPaths) -> None` | Cria a pasta de dados e a de logs (único ponto do app que cria pastas). |

### `storio_archiver.core.stop`

Pedido de parada cooperativa, compartilhado entre a tela e o fluxo.

Arquivo: `src/storio_archiver/core/stop.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `StopToken` | `class StopToken` | Sinal de parada que o fluxo consulta nos pontos seguros. |
| `StopToken.__init__` | `def __init__(self) -> None` | Cria o sinal no estado "sem pedido de parada". |
| `StopToken.request` | `def request(self, reason: str='') -> None` | Pede a parada e guarda o motivo. |
| `StopToken.clear` | `def clear(self) -> None` | Limpa o pedido de parada para um novo início. |
| `StopToken.requested` | `@property def requested(self) -> bool` | Diz se a parada foi pedida. |
| `StopToken.reason` | `@property def reason(self) -> str` | Devolve o motivo do último pedido de parada. |
| `StopToken.wait` | `def wait(self, timeout: float) -> bool` | Espera até `timeout` segundos e devolve True se a parada foi pedida. |

### `storio_archiver.core.winpath`

Caminhos com a semântica do Windows em qualquer sistema: nome, partes, chaves e caminho local.

Arquivo: `src/storio_archiver/core/winpath.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `win_str` | `def win_str(path: str) -> str` | Devolve o texto que str(pathlib.Path(path)) daria no Windows (barras trocadas, sem a barra final). |
| `win_name` | `def win_name(path: str) -> str` | Devolve o último componente do caminho, como pathlib.Path(path).name no Windows. |
| `win_parts` | `def win_parts(path: str) -> tuple[str, ...]` | Devolve as partes do caminho, como pathlib.Path(path).parts no Windows. |
| `win_basename` | `def win_basename(path: str) -> str` | Devolve o que vem depois da última barra, como os.path.basename no Windows. |
| `win_normkey` | `def win_normkey(path: str) -> str` | Devolve a chave de casamento por caminho: barra invertida, sem barra final, minúsculas e NFC. |
| `win_folder_key` | `def win_folder_key(path: str) -> str` | Devolve a chave de casamento pelo nome da pasta: o último componente, em minúsculas e NFC. |
| `win_has_tail` | `def win_has_tail(path: str) -> bool` | Diz se o caminho tem algum componente além da unidade e da raiz ("Y:\" e "Y:" não têm). |
| `win_child` | `def win_child(parent: str, name: str) -> str` | Monta o caminho de um filho como Path(parent).iterdir() faz no Windows ("Y:" + "a" dá "Y:a"). |
| `win_sort_key` | `def win_sort_key(path: str) -> list[str]` | Devolve a chave de ordenação de um WindowsPath: o texto em minúsculas partido nas barras. |
| `_drive_key` | `def _drive_key(text: str) -> str` | Normaliza unidade ou compartilhamento para comparar: barra invertida, sem barra final, maiúsculas. |
| `_mapped_root` | `def _mapped_root(drive: str, path_map: Mapping[str, str]) -> str \| None` | Procura a unidade no mapa sem diferenciar maiúsculas nem o tipo de barra; None se não houver. |
| `to_local` | `def to_local(path: str, path_map: Mapping[str, str] \| None=None, os_name: str=os.name) -> str` | Devolve o caminho para acessar o disco: no Windows é o próprio; fora dele aplica o mapa de unidades. |

### `storio_archiver.logs`

Log do Storio-Archiver: ingest.log no formato do legado, JSONL, transcrição do P5, tela e terminal.

Arquivo: `src/storio_archiver/logs/__init__.py`

_Sem classes nem funções._

### `storio_archiver.logs.api`

Interface de log usada pelos outros módulos: mensagem simples, detalhe técnico, código e campos.

Arquivo: `src/storio_archiver/logs/api.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `as_text` | `def as_text(value: object) -> str` | Converte para texto sem levantar: objeto cujo \_\_str\_\_ falha vira um marcador com o tipo. |
| `AppLogger` | `class AppLogger` | Invólucro fino sobre o logging do Python; nunca formata a mensagem com "%". |
| `AppLogger.__init__` | `def __init__(self, area: str, logger: logging.Logger \| None=None) -> None` | Liga o invólucro ao logger "storio.archiver.&lt;area&gt;" (ou ao logger informado). |
| `AppLogger.area` | `@property def area(self) -> str` | Devolve a área dona deste logger (ex.: "p5"). |
| `AppLogger.name` | `@property def name(self) -> str` | Devolve o nome completo do logger (ex.: "storio.archiver.p5"). |
| `AppLogger.is_enabled` | `def is_enabled(self, level: str \| int) -> bool` | Diz se um registro neste nível seria aceito (para evitar montar texto caro à toa). |
| `AppLogger.emit` | `def emit(self, level: int, msg: str, dev: str, code: str, fields: dict[str, Any], *, exc_info: Any=None, caller_depth: int=1) -> None` | Cria o registro; `caller_depth` conta os quadros entre esta chamada e a origem real. |
| `AppLogger.log` | `def log(self, level: str \| int, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra no nível informado por nome ("debug") ou número. |
| `AppLogger.trace` | `def trace(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra um detalhe muito fino (nível TRACE). |
| `AppLogger.debug` | `def debug(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra um detalhe de diagnóstico (nível DEBUG). |
| `AppLogger.info` | `def info(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra uma informação (nível INFO). |
| `AppLogger.success` | `def success(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra algo que deu certo (nível SUCCESS). |
| `AppLogger.warning` | `def warning(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra um aviso (nível WARNING). |
| `AppLogger.error` | `def error(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra um erro (nível ERROR). |
| `AppLogger.critical` | `def critical(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra um erro que impede o app de continuar (nível CRITICAL). |
| `AppLogger.exception` | `def exception(self, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra um erro (nível ERROR) com o traceback da exceção que está sendo tratada. |
| `get_logger` | `def get_logger(area: str) -> AppLogger` | Devolve o logger da área ("p5", "ssh", "sheets", "scanner", "flow", "web", "config", "app"...). |

### `storio_archiver.logs.codes`

Catálogo dos códigos estáveis de log (ex.: APP-START), com nível e descrição em dois idiomas.

Arquivo: `src/storio_archiver/logs/codes.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `CodeInfo` | `class CodeInfo(TypedDict)` | Ficha de um código de log: nível usual e descrição em português e em inglês. |
| `_info` | `def _info(level: str, pt: str, en: str) -> CodeInfo` | Monta a ficha de um código do catálogo. |
| `is_known` | `def is_known(code: str) -> bool` | Diz se o código está no catálogo. |
| `level_of` | `def level_of(code: str) -> str` | Devolve o nível usual do código; vazio se ele não estiver no catálogo. |
| `describe` | `def describe(code: str, lang: str='pt-BR') -> str` | Devolve a descrição do código no idioma pedido ("pt-BR" ou "en-US"); vazio se desconhecido. |

### `storio_archiver.logs.codes_archive`

Códigos estáveis de log do fluxo de gravação (FLOW-\*) e do agendador (SCHED-\*), somados em codes.py.

Arquivo: `src/storio_archiver/logs/codes_archive.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.codes_cli`

Códigos estáveis de log da linha de comando (CLI-\*) e das fábricas do app, somados em codes.py.

Arquivo: `src/storio_archiver/logs/codes_cli.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.codes_scan_service`

Códigos estáveis de log do serviço de varredura e inclusão (SVC-SCAN-\*, SVC-INSERT-\*, SVC-EXPORT-\*).

Arquivo: `src/storio_archiver/logs/codes_scan_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.codes_scanner`

Códigos estáveis de log da varredura (SCAN-\*), somados ao catálogo em codes.py.

Arquivo: `src/storio_archiver/logs/codes_scanner.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.codes_services`

Códigos estáveis de log dos serviços do fluxo (SVC-\*) e do encerramento do app, somados em codes.py.

Arquivo: `src/storio_archiver/logs/codes_services.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.codes_settings`

Códigos estáveis de log das configurações, da importação, do HTTPS e do suporte, somados em codes.py.

Arquivo: `src/storio_archiver/logs/codes_settings.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.codes_web`

Códigos estáveis de log das rotas da web acrescentados no M2 (WEB-\*), somados em codes.py.

Arquivo: `src/storio_archiver/logs/codes_web.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_info` | `def _info(level: str, pt: str, en: str) -> dict[str, str]` | Monta a ficha de um código (mesmo formato de logs/codes.py). |

### `storio_archiver.logs.context`

Contexto do log (execução, ciclo, item, job...) guardado por contextvars e copiado para o JSONL.

Arquivo: `src/storio_archiver/logs/context.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `log_context` | `def log_context(**fields: Any) -> Iterator[None]` | Acrescenta campos ao contexto do log dentro do bloco `with`; valor None retira o campo. |
| `current_context` | `def current_context() -> dict[str, Any]` | Devolve uma cópia do contexto do log que vale neste ponto (thread ou tarefa atual). |

### `storio_archiver.logs.formatters`

Formatos de saída do log: linha do ingest.log (igual à do legado), JSONL e transcrição do P5.

Arquivo: `src/storio_archiver/logs/formatters.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `record_message` | `def record_message(record: logging.LogRecord) -> str` | Devolve a mensagem do registro; só registros de terceiros (com args) passam pelo "%". |
| `record_area` | `def record_area(record: logging.LogRecord) -> str` | Devolve a área do registro: a informada pelo AppLogger ou a deduzida do nome do logger. |
| `record_traceback` | `def record_traceback(record: logging.LogRecord, formatter: logging.Formatter) -> str` | Devolve o traceback (e a pilha, se houver) do registro como texto; vazio quando não há. |
| `visible_break` | `def visible_break(match: re.Match[str]) -> str` | Devolve a forma visível de uma quebra: "\n" para as comuns e o escape para as raras (\x0c). |
| `one_line` | `def one_line(text: str) -> str` | Troca toda quebra de linha por uma sequência visível, para o registro caber em uma linha. |
| `json_safe` | `def json_safe(value: Any) -> Any` | Troca o que o JSON estrito recusa (NaN, infinito, chave que não é texto) em qualquer nível. |
| `iso_timestamp` | `def iso_timestamp(created: float) -> str` | Formata a hora do registro em ISO 8601 com milissegundos e fuso local. |
| `IngestFormatter` | `class IngestFormatter(logging.Formatter)` | Linha do ingest.log no formato do legado: "dd-mm-aaaa - HH-MM-SS -&gt; [NÍVEL] msg \| [DEV: …]". |
| `IngestFormatter.format` | `def format(self, record: logging.LogRecord) -> str` | Devolve a linha do registro e, se houver traceback, as linhas extras recuadas. |
| `IngestFormatter.format_line` | `def format_line(self, record: logging.LogRecord) -> str` | Devolve só a primeira linha do registro (a que casa com INGEST_LINE_RE). |
| `IngestFormatter.dev_block` | `def dev_block(self, record: logging.LogRecord) -> str` | Monta o miolo do bloco DEV: "code=X \| detalhe", só o código, só o detalhe ou vazio. |
| `IngestFormatter.format_extra` | `def format_extra(self, record: logging.LogRecord) -> str` | Devolve o traceback como linhas extras recuadas (nunca começam como uma linha de log). |
| `JsonlFormatter` | `class JsonlFormatter(logging.Formatter)` | Uma linha JSON por registro, com origem, código, contexto e campos extras. |
| `JsonlFormatter.format` | `def format(self, record: logging.LogRecord) -> str` | Devolve o registro como um objeto JSON estrito em uma única linha (em qualquer leitor). |
| `JsonlFormatter.to_dict` | `def to_dict(self, record: logging.LogRecord) -> dict[str, Any]` | Monta o dicionário do registro: campos fixos, depois contexto, depois campos extras. |
| `JsonlFormatter._merge` | `def _merge(self, data: dict[str, Any], values: Any, prefix: str) -> None` | Junta contexto ou campos extras; nome igual a um campo fixo ganha o prefixo dado. |
| `TranscriptFormatter` | `class TranscriptFormatter(logging.Formatter)` | Registro da transcrição do P5: cabeçalho de uma linha e o conteúdo cru recuado logo abaixo. |
| `TranscriptFormatter.format` | `def format(self, record: logging.LogRecord) -> str` | Devolve o cabeçalho (hora, nível, mensagem, campos) e o detalhe em linhas recuadas. |
| `TranscriptFormatter._pairs` | `def _pairs(self, record: logging.LogRecord) -> str` | Monta "code=X chave=valor ..." com o código, o contexto e os campos extras. |
| `TranscriptFormatter._value` | `def _value(self, value: Any) -> str` | Formata um valor do cabeçalho: texto com espaço vai entre aspas (JSON), o resto fica cru. |

### `storio_archiver.logs.handlers`

Destinos do log: arquivo com rotação tolerante, tela (EventBus), terminal e filtro de segredos.

Arquivo: `src/storio_archiver/logs/handlers.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `utf8_safe` | `def utf8_safe(text: str) -> str` | Troca caractere que o UTF-8 recusa (metade solta de par substituto) pelo escape visível. |
| `RedactorLike` | `class RedactorLike(Protocol)` | Contrato mínimo do mascarador de segredos (config.redaction.Redactor atende). |
| `RedactorLike.redact` | `def redact(self, text: str) -> str` | Devolve o texto com os segredos trocados por "\*\*\*". |
| `RedactingFilter` | `class RedactingFilter(logging.Filter)` | Mascara segredos em msg, dev, traceback, contexto e campos antes de qualquer destino. |
| `RedactingFilter.__init__` | `def __init__(self, redactor: RedactorLike) -> None` | Guarda o mascarador (consultado a cada registro, então segredos novos passam a valer). |
| `RedactingFilter.filter` | `def filter(self, record: logging.LogRecord) -> bool` | Reescreve o registro já mascarado e sempre o deixa passar; nunca levanta para quem registrou. |
| `RedactingFilter._redact` | `def _redact(self, record: logging.LogRecord) -> None` | Mascara cada parte do registro; quem veio sem contexto (terceiros) ganha o contexto aqui. |
| `RedactingFilter._blank` | `def _blank(self, record: logging.LogRecord) -> None` | Troca tudo pelo aviso de omissão quando o registro não pôde ser mascarado com segurança. |
| `RedactingFilter._text` | `def _text(self, text: object) -> str` | Mascara um texto; se a conversão ou o mascarador falhar, omite em vez de arriscar vazamento. |
| `RedactingFilter._value` | `def _value(self, value: Any, depth: int=0) -> Any` | Mascara um valor de contexto ou campo; número fica como está e estrutura funda vira texto. |
| `TolerantRotatingFileHandler` | `class TolerantRotatingFileHandler(RotatingFileHandler)` | Arquivo com rotação por tamanho; se a rotação falha, segue no mesmo arquivo sem perder linha. |
| `TolerantRotatingFileHandler.__init__` | `def __init__(self, filename: str \| Path, max_bytes: int, backup_count: int, *, retry_seconds: float=60.0, on_failure: Callable[[str, OSError], None] \| None=None, on_write_failure: Callable[[str, BaseException], None] \| None=None) -> None` | Prepara o arquivo (aberto só na 1ª linha); os dois avisos recebem (caminho, erro). |
| `TolerantRotatingFileHandler.emit` | `def emit(self, record: logging.LogRecord) -> None` | Grava a linha; se o arquivo foi apagado ou movido por fora, ele é recriado antes. |
| `TolerantRotatingFileHandler._drop_stream_if_gone` | `def _drop_stream_if_gone(self) -> None` | Solta o arquivo aberto quando o caminho sumiu do disco (o legado reabria a cada linha). |
| `TolerantRotatingFileHandler.shouldRollover` | `def shouldRollover(self, record: logging.LogRecord) -> bool` | Diz se a linha estouraria o tamanho; depois de uma falha, espera antes de tentar de novo. |
| `TolerantRotatingFileHandler.doRollover` | `def doRollover(self) -> None` | Gira os arquivos; se falhar, a gravação continua no mesmo arquivo e o aviso sai uma vez. |
| `TolerantRotatingFileHandler._rotate_files` | `def _rotate_files(self) -> None` | Tira o arquivo atual do caminho primeiro; só então empurra as cópias antigas. |
| `TolerantRotatingFileHandler._shift_backups` | `def _shift_backups(self) -> None` | Empurra as cópias (.1 → .2 …) só até a primeira vaga; sem vaga, a mais antiga é descartada. |
| `TolerantRotatingFileHandler._note_failure` | `def _note_failure(self, exc: OSError) -> None` | Conta a falha, adia a próxima tentativa e avisa uma única vez por sequência de falhas. |
| `TolerantRotatingFileHandler.handleError` | `def handleError(self, record: logging.LogRecord) -> None` | Conta a falha sem escrever no terminal e avisa uma vez por sequência de falhas de gravação. |
| `EventBusHandler` | `class EventBusHandler(logging.Handler)` | Publica cada registro na tela: topic="log", type="LOG_LINE". |
| `EventBusHandler.__init__` | `def __init__(self, bus: EventBus, formatter: IngestFormatter \| None=None) -> None` | Liga o destino ao barramento; a linha publicada usa o formato do ingest.log. |
| `EventBusHandler.emit` | `def emit(self, record: logging.LogRecord) -> None` | Publica o registro no barramento sem nunca deixar um erro subir. |
| `EventBusHandler.payload` | `def payload(self, record: logging.LogRecord) -> dict[str, Any]` | Monta os dados do evento: line, level, code, area, msg (e traceback, quando houver). |
| `EventBusHandler.handleError` | `def handleError(self, record: logging.LogRecord) -> None` | Conta a falha em silêncio (o padrão do logging escreveria no terminal). |
| `ConsoleHandler` | `class ConsoleHandler(logging.Handler)` | Escreve no terminal quando o app roda com console=True (modo CLI ou servidor). |
| `ConsoleHandler.__init__` | `def __init__(self) -> None` | Cria o destino do terminal; a saída é procurada a cada linha (pode ter sido trocada). |
| `ConsoleHandler.emit` | `def emit(self, record: logging.LogRecord) -> None` | Escreve a linha no terminal; sem terminal (app com janela), não faz nada. |
| `ConsoleHandler.handleError` | `def handleError(self, record: logging.LogRecord) -> None` | Conta a falha em silêncio (terminal fechado ou redirecionado para um arquivo que sumiu). |

### `storio_archiver.logs.levels`

Níveis de log do Storio-Archiver: os do Python mais TRACE e SUCCESS.

Arquivo: `src/storio_archiver/logs/levels.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `register_levels` | `def register_levels() -> None` | Registra TRACE e SUCCESS no logging do Python (pode ser chamada mais de uma vez). |
| `level_from_name` | `def level_from_name(name: str) -> int` | Converte o nome de um nível ("trace", "SUCCESS", "warning"...) no número dele. |
| `level_name` | `def level_name(level: int) -> str` | Devolve o nome oficial do nível: o maior nível conhecido que não passa do número dado. |

### `storio_archiver.logs.queueing`

Fila do log: o emissor só enfileira (com número de sequência) e um único gravador escreve.

Arquivo: `src/storio_archiver/logs/queueing.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `name_matches` | `def name_matches(name: str, prefixes: tuple[str, ...]) -> bool` | Diz se o nome do logger é um dos prefixos ou está abaixo de um deles na árvore. |
| `NameFilter` | `class NameFilter(logging.Filter)` | Deixa passar só os loggers incluídos (todos, se a lista for vazia) e barra os excluídos. |
| `NameFilter.__init__` | `def __init__(self, include: tuple[str, ...]=(), exclude: tuple[str, ...]=()) -> None` | Guarda os prefixos de nome aceitos e os barrados. |
| `NameFilter.filter` | `def filter(self, record: logging.LogRecord) -> bool` | Decide pelo nome do logger se o registro vai para este destino. |
| `AsyncQueueHandler` | `class AsyncQueueHandler(QueueHandler)` | Entrada única da fila: copia o registro, numera em ordem de chegada e nunca espera disco. |
| `AsyncQueueHandler.__init__` | `def __init__(self, log_queue: queue.Queue[Any]) -> None` | Começa a sequência em zero; `owner` aponta para o LoggingRuntime que criou a fila. |
| `AsyncQueueHandler.prepare` | `def prepare(self, record: logging.LogRecord) -> logging.LogRecord` | Devolve uma cópia pronta para a fila: mensagem final, traceback em texto, contexto e seq. |
| `AsyncQueueHandler.handleError` | `def handleError(self, record: logging.LogRecord) -> None` | Conta a falha em silêncio (o padrão do logging escreveria no terminal). |
| `SafeQueueListener` | `class SafeQueueListener(QueueListener)` | Gravador único: tira da fila e entrega aos destinos; erro de um destino não o derruba. |
| `SafeQueueListener.__init__` | `def __init__(self, log_queue: queue.Queue[Any], *handlers: logging.Handler) -> None` | Liga o gravador aos destinos, respeitando o nível de cada um. |
| `SafeQueueListener._monitor` | `def _monitor(self) -> None` | Laço do gravador; se o encerramento desistiu de esperar, é ele quem conclui ao terminar. |
| `SafeQueueListener.handle` | `def handle(self, record: logging.LogRecord) -> None` | Entrega o registro a cada destino cujo nível aceita, isolando falhas. |
| `SafeQueueListener.stop` | `def stop(self, timeout: float=10.0) -> bool` | Pede o fim e espera gravar o que resta na fila; devolve False se o prazo acabar antes. |
| `SafeQueueListener.drain` | `def drain(self) -> None` | Entrega, sem a thread, o que entrou na fila depois do pedido de fim (emissor concorrente). |
| `SafeQueueListener.finish` | `def finish(self) -> None` | Conclui um encerramento atrasado: entrega o resto da fila e fecha os destinos. |
| `SafeQueueListener.wait_idle` | `def wait_idle(self, timeout: float) -> bool` | Espera a fila esvaziar (tudo entregue); devolve False se o prazo acabar antes. |

### `storio_archiver.logs.setup`

Montagem do log: destinos, fila única, níveis ao vivo e encerramento com flush.

Arquivo: `src/storio_archiver/logs/setup.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SettingsLike` | `class SettingsLike(Protocol)` | O que o log lê da configuração (config.model.Settings atende). |
| `SettingsLike.log_level_ingest` | `@property def log_level_ingest(self) -> str` | Nível mínimo do ingest.log. |
| `SettingsLike.log_level_jsonl` | `@property def log_level_jsonl(self) -> str` | Nível mínimo do arquivo JSONL. |
| `SettingsLike.log_level_transcript` | `@property def log_level_transcript(self) -> str` | Nível mínimo da transcrição do P5. |
| `SettingsLike.log_max_mb` | `@property def log_max_mb(self) -> int` | Tamanho, em MB, a partir do qual cada arquivo de log é girado. |
| `SettingsLike.log_backups` | `@property def log_backups(self) -> int` | Quantas cópias antigas de cada arquivo de log são mantidas. |
| `LoggingRuntime` | `class LoggingRuntime` | O log montado nesta execução: destinos por nome, entrada da fila e gravador único. |
| `LoggingRuntime.set_level` | `def set_level(self, destination: str, level: str) -> None` | Troca na hora o nível de um destino: ingest, jsonl, transcript, console ou screen. |
| `LoggingRuntime.levels` | `def levels(self) -> dict[str, str]` | Devolve o nível atual de cada destino ligado. |
| `LoggingRuntime.flush` | `def flush(self, timeout: float=5.0) -> bool` | Espera a fila esvaziar e descarrega os arquivos; devolve False se o prazo acabar antes. |
| `LoggingRuntime.shutdown` | `def shutdown(self) -> None` | Para o gravador depois de gravar tudo o que estava na fila e fecha os arquivos. |
| `LoggingRuntime.attach` | `def attach(self) -> None` | Liga a entrada da fila à árvore do app, à transcrição e aos loggers de terceiros. |
| `LoggingRuntime.apply_logger_levels` | `def apply_logger_levels(self) -> None` | Ajusta o nível dos loggers ao destino mais detalhado, para descartar cedo o que ninguém quer. |
| `setup_logging` | `def setup_logging(paths: AppPaths, settings: SettingsLike, bus: EventBus \| None, redactor: RedactorLike, console: bool=False) -> LoggingRuntime` | Monta todos os destinos do log; chamar de novo substitui a montagem anterior, sem duplicar. |
| `_build_handlers` | `def _build_handlers(paths: AppPaths, settings: SettingsLike, bus: EventBus \| None, console: bool, problems: list[str]) -> dict[str, logging.Handler]` | Cria os destinos na ordem em que o gravador os atende. |
| `_file_handler` | `def _file_handler(path: Path, settings: SettingsLike, formatter: logging.Formatter, name_filter: NameFilter) -> TolerantRotatingFileHandler` | Cria um destino de arquivo com rotação por tamanho e retenção vindas da configuração. |
| `warn_rotation` | `def warn_rotation(path: str, exc: OSError) -> None` | Avisa (uma vez por sequência de falhas) que um arquivo de log não pôde ser girado. |
| `warn_write` | `def warn_write(path: str, exc: BaseException) -> None` | Avisa pelos outros destinos (uma vez por sequência de falhas) que um arquivo não é gravado. |
| `_safe_level` | `def _safe_level(destination: str, name: object, problems: list[str]) -> int` | Converte o nível configurado; valor inválido vira DEBUG e entra na lista de avisos. |
| `_as_int` | `def _as_int(value: object, default: int) -> int` | Converte para inteiro; valor que não é número vira o padrão. |
| `_quiet` | `def _quiet(action: Callable[[], object]) -> None` | Chama uma ação de encerramento (flush, close) sem deixar erro de disco subir. |
| `_shutdown_previous` | `def _shutdown_previous() -> None` | Encerra a montagem anterior, se houver, para que um novo setup não duplique destinos. |

### `storio_archiver.logs.third_party`

Ajustes nas linhas de bibliotecas de terceiros antes de irem para os arquivos de log.

Arquivo: `src/storio_archiver/logs/third_party.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SshDropFilter` | `class SshDropFilter(logging.Filter)` | Troca o ERROR do paramiko por queda de conexão ociosa por um WARNING que explica o que houve. |
| `SshDropFilter.filter` | `def filter(self, record: logging.LogRecord) -> bool` | Reescreve a linha quando é queda de socket do paramiko; nunca descarta nada. |

### `storio_archiver.logs.timing`

Medição de etapas: registra início, fim e duração em milissegundos.

Arquivo: `src/storio_archiver/logs/timing.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Timed` | `class Timed(AbstractContextManager[None])` | Bloco `with` que registra o início e o fim de uma etapa, com a duração. |
| `Timed.__init__` | `def __init__(self, logger: AppLogger, msg: str, code: str, level: str, fields: dict[str, Any]) -> None` | Guarda o que será registrado; nada é gravado antes de entrar no bloco. |
| `Timed.__enter__` | `def __enter__(self) -> None` | Registra o início da etapa e liga o cronômetro. |
| `Timed.__exit__` | `def __exit__(self, exc_type: type[BaseException] \| None, exc: BaseException \| None, tb: TracebackType \| None) -> None` | Registra o fim (ou a falha) com `duration_ms`; a exceção, se houver, segue adiante. |
| `timed` | `def timed(logger: AppLogger, msg: str, *, code: str='', level: str='debug', **fields: Any) -> AbstractContextManager[None]` | Devolve o bloco `with` que registra início, fim e duration_ms da etapa `msg`. |

### `storio_archiver.p5`

Conversa com o Archiware P5 (nsdchat local ou por SSH); espelha legado/Bufalos/src/lto_writer.py.

Arquivo: `src/storio_archiver/p5/__init__.py`

_Sem classes nem funções._

### `storio_archiver.p5.client`

Cliente do Archiware P5: equivalente ao LTOWriter do legado (um por ciclo do fluxo e um por varredura).

Arquivo: `src/storio_archiver/p5/client.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `P5Client` | `class P5Client` | Conversa com o P5 pelo nsdchat (local ou SSH) com os mesmos métodos públicos do LTOWriter. |
| `P5Client.__init__` | `def __init__(self, p5_config: dict[str, Any], dry_run: bool=False, *, deps: P5Deps \| None=None) -> None` | Guarda a configuração, detecta o nsdchat local e começa em DISCONNECTED/IDLE (sem conectar). |
| `P5Client.nsdchat_path` | `@property def nsdchat_path(self) -> str` | Devolve o executável nsdchat local em uso (detectado na criação do cliente). |
| `P5Client.nsdchat_path` | `@nsdchat_path.setter def nsdchat_path(self, value: str) -> None` | Troca o executável nsdchat local usado nos próximos lotes. |
| `P5Client.job_state` | `@property def job_state(self) -> LTOJobState` | Devolve a etapa atual da gravação. |
| `P5Client.job_state` | `@job_state.setter def job_state(self, state: LTOJobState) -> None` | Troca a etapa atual da gravação e registra a mudança. |
| `P5Client.run_commands` | `def run_commands(self, commands: list[str]) -> tuple[bool, str]` | Executa um lote de comandos Tcl em um processo nsdchat e devolve (sucesso, saída limpa). |
| `P5Client.convert_path` | `def convert_path(self, local_path: str) -> str` | Converte o caminho do Windows para o caminho do volume no servidor P5. |
| `P5Client.check_connection` | `def check_connection(self) -> bool` | Verifica a conexão com o servidor P5. |
| `P5Client.check_tape_space` | `def check_tape_space(self, plan_id: str, required_bytes: int) -> tuple[bool, str]` | Valida fita e espaço no pool do plano; aprova quando não consegue consultar (como o legado). |
| `P5Client.archive_folder` | `def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> tuple[bool, str]` | Submete o arquivamento de uma pasta e devolve (sucesso, Job ID ou mensagem de erro). |
| `P5Client.monitor_job` | `def monitor_job(self, job_id: str, total_bytes: int, file_count: int, write_speed_mb: float, overhead_per_file: float, progress_callback: Callable[[dict], None] \| None=None) -> tuple[bool, str]` | Monitora o job até o fim e devolve (sucesso, status final que vai para a planilha). |
| `P5Client.close` | `def close(self) -> None` | Fecha recursos abertos (a conexão SSH, se houver). |
| `P5Client._clean` | `def _clean(self, stdout: str) -> str` | Limpa os prompts "%" da saída e registra quando a limpeza mudou alguma coisa. |
| `P5Client._note` | `def _note(self, record: Callable[..., None], batch: int, *args: Any) -> None` | Chama um registro novo (log ou transcrição); falha do registro nunca muda o resultado do lote. |
| `P5Client._note_batch` | `def _note_batch(self, batch: int, commands: list[str], transport: Transport, success: bool) -> None` | Registra a chamada externa (transporte, duração, resultado) e grava a transcrição do lote. |
| `P5Client._on_ssh_state` | `def _on_ssh_state(self, state: SSHState) -> None` | Recebe do transporte SSH cada troca de estado da conexão. |
| `P5Client._set_job_state` | `def _set_job_state(self, state: LTOJobState) -> None` | Troca a etapa da gravação e registra a mudança (só quando o valor muda). |

### `storio_archiver.p5.deps`

Dependências injetáveis do cliente P5: relógio, rastreador, ambiente, processo, SSH e encoding.

Arquivo: `src/storio_archiver/p5/deps.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_process_env` | `def _process_env() -> Mapping[str, str]` | Devolve o ambiente do processo (lido na hora, como o os.getenv do legado). |
| `P5Deps` | `class P5Deps` | Tudo o que o cliente P5 usa do mundo de fora; os padrões são os reais. |
| `P5Deps.__post_init__` | `def __post_init__(self) -> None` | Cria o rastreador com o relógio injetado quando nenhum foi informado. |

### `storio_archiver.p5.journal`

Diário do P5: mensagens herdadas do legado (mesmo texto e nível) e mensagens novas, sem senha.

Arquivo: `src/storio_archiver/p5/journal.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `awsock_url` | `def awsock_url(user: Any, password: Any, host: Any) -> str` | Monta a URL awsock exatamente como o legado (lto_writer.py:204 e 319). |
| `masked_awsock_url` | `def masked_awsock_url(user: Any, host: Any) -> str` | Monta a mesma URL awsock com a senha trocada por "\*\*\*", para log e transcrição. |
| `mask_awsock` | `def mask_awsock(text: str, user: Any, password: Any) -> str` | Troca "awsock://usuário:senha@" por "awsock://usuário:\*\*\*@" no texto (cru ou dentro de um repr). |
| `MaskedLogger` | `class MaskedLogger(AppLogger)` | Logger da área que mascara a senha do awsock em TODO registro (mensagem e detalhe), no único funil. |
| `MaskedLogger.__init__` | `def __init__(self, area: str, config: Mapping[str, Any]) -> None` | Liga o logger à área e à configuração de onde sai a senha (lida a cada registro). |
| `MaskedLogger.mask` | `def mask(self, text: object) -> str` | Devolve o texto sem a senha do awsock (lida da configuração na hora). |
| `MaskedLogger.emit` | `def emit(self, level: int, msg: str, dev: str, code: str, fields: dict[str, Any], *, exc_info: Any=None, caller_depth: int=1) -> None` | Mascara e cria o registro; vale também para o bloco de duração (texto da exceção incluso). |
| `P5Log` | `class P5Log` | Registra as mensagens do P5 mascarando a senha do awsock antes de qualquer destino. |
| `P5Log.__init__` | `def __init__(self, config: Mapping[str, Any], area: str='p5') -> None` | Liga o diário à área de log ("p5" ou "ssh") e à configuração de onde sai a senha. |
| `P5Log.mask` | `def mask(self, text: object) -> str` | Devolve o texto sem a senha do awsock (lida da configuração na hora). |
| `P5Log.inherited` | `def inherited(self, level: str, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra uma mensagem que o legado já gravava: mesmo texto, mesmo detalhe e mesmo nível. |
| `P5Log.extra` | `def extra(self, level: str, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra uma mensagem nova (que o legado não tinha), sempre com código estável. |
| `P5Log.timed` | `def timed(self, msg: str, *, code: str, **fields: Any) -> AbstractContextManager[None]` | Devolve o bloco que registra início, fim e duração de uma etapa (nível DEBUG). |
| `P5Log._emit` | `def _emit(self, level: str, msg: str, dev: str, code: str, fields: dict[str, Any]) -> None` | Entrega ao logger (que mascara); a origem registrada é quem chamou inherited() ou extra(). |

### `storio_archiver.p5.ops`

Operações do P5, uma por arquivo: conexão, fita, submissão, monitor, telemetria e conclusão.

Arquivo: `src/storio_archiver/p5/ops/__init__.py`

_Sem classes nem funções._

### `storio_archiver.p5.ops.base`

Contexto comum das operações do P5: o que cada uma recebe do cliente, sem conhecer o cliente.

Arquivo: `src/storio_archiver/p5/ops/base.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `OpContext` | `class OpContext` | Dependências de uma operação: configuração, simulação, relógio, rastreador, log e envio. |

### `storio_archiver.p5.ops.completion`

Consulta do código de conclusão do job e o mapa para o status final (lto_writer.py:754).

Arquivo: `src/storio_archiver/p5/ops/completion.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `check_completion` | `def check_completion(ctx: OpContext, job_id: str) -> tuple[bool, str]` | Pergunta o código de conclusão e devolve (sucesso, texto que vai para a planilha). |
| `_final_status` | `def _final_status(ctx: OpContext, job_id: str, completion_code: str) -> tuple[bool, str]` | Aplica o mapa success/warning/exception/failure/outro do legado e troca o estado do job. |

### `storio_archiver.p5.ops.connection`

Verificação de conexão com o servidor P5 (lto_writer.py:387).

Arquivo: `src/storio_archiver/p5/ops/connection.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `check_connection` | `def check_connection(ctx: OpContext) -> bool` | Pergunta o endereço ao P5; qualquer resposta não vazia vale como conectado (como o legado). |

### `storio_archiver.p5.ops.monitor`

Monitor do job no P5: consulta a cada 5 s até um estado final e lê a conclusão (lto_writer.py:554).

Arquivo: `src/storio_archiver/p5/ops/monitor.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `MonitorRun` | `class MonitorRun` | Parâmetros do monitor e o que ele lembra de um ciclo para o outro. |
| `monitor_job` | `def monitor_job(ctx: OpContext, job_id: str, total_bytes: int, file_count: int, write_speed_mb: float, overhead_per_file: float, progress_callback: ProgressCallback \| None=None) -> tuple[bool, str]` | Acompanha o job até o fim e devolve (sucesso, status final que vai para a planilha). |
| `_simulate` | `def _simulate(ctx: OpContext, run: MonitorRun) -> tuple[bool, str]` | Gravação simulada: 11 passos de 10 % com 0,5 s entre eles, sem falar com o P5. |
| `_payload` | `def _payload(job_id: str, status: str, pct: int, elapsed: int, eta: int, speed: float) -> dict[str, Any]` | Monta o dicionário de progresso com as mesmas chaves, na mesma ordem do legado. |
| `_poll_once` | `def _poll_once(ctx: OpContext, run: MonitorRun) -> str` | Faz um ciclo: consulta, contas, aviso à tela e ao rastreador e decisão pelo status. |
| `_track_tape` | `def _track_tape(ctx: OpContext, run: MonitorRun, reading: MonitorReading, now: float) -> None` | Acompanha a espera por fita ou drive no P5; job encerrado encerra a espera. |
| `_log_cycle` | `def _log_cycle(ctx: OpContext, run: MonitorRun, reading: MonitorReading, sample: Sample) -> None` | Registra de onde saíram status, velocidade, percentual e tempo restante deste ciclo. |
| `_notify` | `def _notify(ctx: OpContext, run: MonitorRun, status: str, sample: Sample, tape: dict[str, Any] \| None) -> None` | Entrega o progresso à tela (se houver quem ouça) e depois ao rastreador, como o legado. |
| `_decide` | `def _decide(ctx: OpContext, run: MonitorRun, reading: MonitorReading, sample: Sample) -> str` | Decide pelo status: fim, cancelado, gravando, na fila, desconhecido ou nenhum dos casos. |
| `_count_unknown` | `def _count_unknown(ctx: OpContext, run: MonitorRun, elapsed: int) -> str` | Conta mais um ciclo "unknown"; acima de 36 seguidos, marca erro e desiste. |

### `storio_archiver.p5.ops.submit`

Submissão do arquivamento de uma pasta e leitura do Job ID (lto_writer.py:503).

Arquivo: `src/storio_archiver/p5/ops/submit.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SubmitResult` | `class SubmitResult(NamedTuple)` | Resultado da submissão: (sucesso, Job ID ou erro) e se o Job ID foi deduzido por regex. |
| `archive_folder` | `def archive_folder(ctx: OpContext, plan_id: str, client_name: str, p5_path: str) -> SubmitResult` | Cria a seleção, inclui a pasta, submete e devolve o Job ID lido da resposta. |
| `_read_job_id` | `def _read_job_id(ctx: OpContext, stdout: str, folder_name: str, p5_path: str) -> SubmitResult` | Interpreta a resposta do submit e registra de qual linha saiu o Job ID e por quê. |

### `storio_archiver.p5.ops.tape_space`

Checagem de fita e espaço no pool do plano; aprova quando não consegue consultar (lto_writer.py:418).

Arquivo: `src/storio_archiver/p5/ops/tape_space.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `check_tape_space` | `def check_tape_space(ctx: OpContext, plan_id: str, required_bytes: int) -> tuple[bool, str]` | Consulta o pool do plano e devolve (pode gravar?, mensagem), com os mesmos textos do legado. |
| `_log_parse` | `def _log_parse(ctx: OpContext, pool: PoolInfo) -> None` | Registra o que foi lido da lista do pool e de qual linha. |
| `_decide` | `def _decide(ctx: OpContext, plan_id: str, required_bytes: int, req_gb: float, pool: PoolInfo) -> tuple[bool, str]` | Aplica as regras do legado: sem pool aprova, pool desabilitado recusa, espaço insuficiente recusa. |

### `storio_archiver.p5.ops.tape_wait`

Reconhece no relatório do job quando o P5 está parado: sem fita gravável ou sem drive livre.

Arquivo: `src/storio_archiver/p5/ops/tape_wait.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Reading` | `class Reading` | O que um relatório diz: tipo (fita, drive, escrita ou neutro), pool, drive e fita vistos. |
| `TapeWaitState` | `class TapeWaitState` | O que o monitor lembra da espera entre um ciclo e outro. |
| `read_report` | `def read_report(text: str) -> Reading` | Classifica o relatório do P5 e tira dele o pool, o drive e a fita, quando aparecem. |
| `track` | `def track(ctx: OpContext, state: TapeWaitState, job_id: str, reading: Reading, now: float) -> None` | Atualiza a espera: começa no pedido, segue nas linhas neutras e termina quando o P5 grava. |
| `finish` | `def finish(ctx: OpContext, state: TapeWaitState, job_id: str, now: float) -> None` | Encerra a espera (se havia) e registra quanto tempo o P5 ficou parado. |
| `_warn` | `def _warn(ctx: OpContext, state: TapeWaitState, job_id: str, now: float) -> None` | Avisa que o job está parado no P5, por quê e o que fazer. |
| `payload` | `def payload(state: TapeWaitState, now: float) -> dict[str, Any] \| None` | Resumo da espera para a tela, ou None quando o P5 não está parado. |

### `storio_archiver.p5.ops.telemetry`

Contas do monitor: velocidade, bytes gravados, percentual e tempo restante (funções puras).

Arquivo: `src/storio_archiver/p5/ops/telemetry.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Sample` | `class Sample(NamedTuple)` | Números de um ciclo do monitor e de onde cada um saiu (para o log de decisão). |
| `base_duration` | `def base_duration(total_bytes: int, file_count: int, write_speed_mb: float, overhead_per_file: float) -> float` | Estima a duração total pela velocidade configurada; velocidade zero levanta ZeroDivisionError. |
| `simulated_eta` | `def simulated_eta(est_total: float, pct: int) -> float` | Tempo restante da gravação simulada, proporcional ao que falta (lto_writer.py:566). |
| `speed_from_text` | `def speed_from_text(out_mon: str) -> float` | Lê a velocidade do texto do P5 (ex.: "198.38 MB/sec") em MB/s; sem número válido, 0. |
| `measure_speed` | `def measure_speed(out_mon: str, current_kb: int, last_kb: int \| None, last_kb_time: float \| None, now: float, elapsed: float) -> tuple[float, str]` | Escolhe a velocidade: texto do P5, depois variação de KB entre ciclos, depois média desde o início. |
| `bytes_from_report` | `def bytes_from_report(report_text: str) -> int` | Lê do report um volume como "151.34 GB" (nunca uma velocidade) em bytes; sem número válido, 0. |
| `measure_bytes` | `def measure_bytes(current_kb: int, report_text: str) -> tuple[int, str]` | Bytes gravados: KB do job vezes 1024; com zero KB, tenta o volume escrito no report. |
| `measure_percent` | `def measure_percent(total_bytes: int, current_bytes: int, report_text: str, status: str) -> tuple[int, str]` | Percentual: bytes/total com teto 99, depois o maior "%" do report; job concluído vale 100. |
| `estimate_eta` | `def estimate_eta(speed_mb: float, total_bytes: int, current_bytes: int, pct: int, elapsed: float, base: float) -> tuple[int, str]` | Tempo restante: pelo que falta e pela velocidade; senão pelo percentual; senão pela estimativa. |
| `compute_sample` | `def compute_sample(out_mon: str, report_text: str, status: str, current_kb: int, last_kb: int \| None, last_kb_time: float \| None, now: float, elapsed: float, total_bytes: int, base: float) -> Sample` | Faz as contas de um ciclo na mesma ordem do legado (lto_writer.py:647-716). |

### `storio_archiver.p5.pathmap`

Conversão do caminho de Windows para o caminho do volume no servidor do P5 (função pura).

Arquivo: `src/storio_archiver/p5/pathmap.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `normalize_slashes` | `def normalize_slashes(local_path: str) -> str` | Troca toda barra invertida por barra normal, como o legado faz antes de olhar a unidade. |
| `has_drive_letter` | `def has_drive_letter(local_path: str) -> bool` | Diz se o caminho começa com letra de unidade e dois-pontos (ex.: "Y:"). |
| `convert_path` | `def convert_path(local_path: str, volume: str) -> str` | Converte "Y:\pasta" em "&lt;volume&gt;/pasta"; sem letra de unidade, só troca as barras. |

### `storio_archiver.p5.states`

Estados da conexão SSH e da gravação, com os mesmos nomes e textos do legado.

Arquivo: `src/storio_archiver/p5/states.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SSHState` | `class SSHState(Enum)` | Estado da conexão SSH com o servidor do P5 (lto_writer.py:13). |
| `LTOJobState` | `class LTOJobState(Enum)` | Etapa da gravação em fita em que o cliente P5 está (lto_writer.py:19). |

### `storio_archiver.p5.tcl`

Comandos Tcl enviados ao nsdchat (copiados do legado) e leitura das respostas.

Arquivo: `src/storio_archiver/p5/tcl/__init__.py`

_Sem classes nem funções._

### `storio_archiver.p5.tcl.catalog`

Leitura das linhas "RESULT\|..." da consulta ao catálogo do P5 (scanner.py:326-381), em funções puras.

Arquivo: `src/storio_archiver/p5/tcl/catalog.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `CatalogLine` | `class CatalogLine(NamedTuple)` | Uma linha da resposta já interpretada, com o registro e a mensagem de log que o legado gerava. |
| `_field` | `def _field(parts: list[str], index: int) -> str` | Devolve o campo pedido sem espaços nas pontas; vazio quando a linha tem menos campos. |
| `_error_line` | `def _error_line(line: str, parts: list[str], res_path: str, folder_name: str) -> CatalogLine` | Monta o resultado de uma linha com status "error" (o 4º campo é a mensagem do P5). |
| `_result_line` | `def _result_line(line: str, parts: list[str]) -> CatalogLine` | Interpreta uma linha "RESULT\|caminho\|status\|volumes\|btime\|tamanho" com 3 campos ou mais. |
| `parse_catalog_lines` | `def parse_catalog_lines(stdout: str) -> list[CatalogLine]` | Interpreta cada linha não vazia da resposta, na ordem, como o laço do legado. |
| `parse_catalog_results` | `def parse_catalog_results(stdout: str) -> dict[str, dict[str, Any]]` | Devolve caminho -&gt; registro para sobrepor aos padrões; em caminho repetido a última linha vence. |

### `storio_archiver.p5.tcl.parsers`

Leitura das respostas do nsdchat: funções puras, com as mesmas regras (e fragilidades) do legado.

Arquivo: `src/storio_archiver/p5/tcl/parsers.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `AddressParse` | `class AddressParse(NamedTuple)` | Endereço do servidor escolhido na resposta e o motivo da escolha. |
| `PoolInfo` | `class PoolInfo(NamedTuple)` | Campos lidos da lista Tcl do pool (por split() simples, como o legado). |
| `JobIdParse` | `class JobIdParse(NamedTuple)` | Job ID lido da resposta do submit; `inferred` diz se veio do fallback por regex. |
| `MonitorReading` | `class MonitorReading(NamedTuple)` | Telemetria lida de um ciclo do monitor; `source` diz de onde saiu o status. |
| `CompletionParse` | `class CompletionParse(NamedTuple)` | Código de conclusão do job (minúsculas); `found` é False quando a resposta veio sem linha útil. |
| `clean_tcl_output` | `def clean_tcl_output(stdout: str) -> str` | Remove as linhas que são só "%" e o "%" do começo das demais (lto_writer.py:186). |
| `useful_lines` | `def useful_lines(stdout: str) -> list[str]` | Devolve as linhas não vazias, sem espaços nas pontas, que não começam com "%". |
| `_is_address_candidate` | `def _is_address_candidate(line: str) -> bool` | Diz se a linha pode ser o endereço: não é eco de comando, nem "exit", nem erro de canal. |
| `parse_server_address` | `def parse_server_address(stdout: str) -> AddressParse` | Escolhe o endereço pela última linha útil; sem nenhuma, usa a última linha (lto_writer.py:404). |
| `parse_pool_list` | `def parse_pool_list(stdout: str) -> PoolInfo` | Lê pool, enabled, mediatype, usage e os dois últimos números da última linha (lto_writer.py:459). |
| `_pool_sizes` | `def _pool_sizes(parts: list[str]) -> tuple[int, int]` | Lê totalsize e usedsize dos dois últimos campos; com menos de 6 campos ficam em zero. |
| `parse_job_id` | `def parse_job_id(stdout: str) -> JobIdParse` | Lê o Job ID da última linha; se não for só dígitos, procura 4 a 8 dígitos de trás para frente. |
| `_safe_int` | `def _safe_int(text: str) -> int` | Converte para inteiro; qualquer falha vale 0 (como o legado). |
| `_monitor_line` | `def _monitor_line(out_mon: str) -> str` | Devolve a primeira linha que começa com "P5_MON\|" (já sem o "%" da frente); vazio se não houver. |
| `_status_word` | `def _status_word(out_mon: str) -> str` | Devolve a primeira linha que é só uma palavra de status conhecida; vazio se não houver. |
| `parse_monitor_output` | `def parse_monitor_output(out_mon: str) -> MonitorReading` | Lê status, KB, arquivos e report da linha P5_MON; status fraco usa a saída inteira como report. |
| `parse_completion` | `def parse_completion(out_comp: str) -> CompletionParse` | Devolve a última linha útil em minúsculas; sem linha útil, "unknown" (lto_writer.py:761). |

### `storio_archiver.p5.tcl.scripts`

Comandos Tcl enviados ao nsdchat: strings copiadas literalmente do legado, montadas por funções puras.

Arquivo: `src/storio_archiver/p5/tcl/scripts.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `connection_commands` | `def connection_commands() -> list[str]` | Devolve o lote que pergunta o endereço do servidor P5 (lto_writer.py:397). |
| `tape_space_commands` | `def tape_space_commands(plan_id: str) -> list[str]` | Devolve o lote que consulta o pool do plano e os tamanhos dele (lto_writer.py:431). |
| `archive_folder_name` | `def archive_folder_name(p5_path: str) -> str` | Devolve o nome da pasta usado na descrição do job (os.path.basename do legado, no Windows). |
| `archive_commands` | `def archive_commands(plan_id: str, client_name: str, p5_path: str) -> list[str]` | Devolve o lote que cria a seleção, inclui a pasta e submete o job (lto_writer.py:515). |
| `monitor_commands` | `def monitor_commands(job_id: str) -> list[str]` | Devolve o lote de telemetria do job, que termina na linha format "P5_MON\|..." (lto_writer.py:594). |
| `is_monitor_batch` | `def is_monitor_batch(commands: list[str]) -> bool` | Diz se o lote é o de telemetria do monitor (repetido a cada 5 s; a transcrição o resume). |
| `completion_commands` | `def completion_commands(job_id: str) -> list[str]` | Devolve o lote que pergunta o código de conclusão do job (lto_writer.py:755). |
| `catalog_commands` | `def catalog_commands(p5_paths: list[str], path_to_job: Mapping[str, Any] \| None=None) -> list[str]` | Devolve a proc check_entry e uma chamada por caminho, como scanner.py:312-317. |

### `storio_archiver.p5.tracker`

Rastreador do P5: última ação, últimos comandos, resposta, job ativo e histórico (30).

Arquivo: `src/storio_archiver/p5/tracker.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `P5Tracker` | `class P5Tracker` | Guarda em memória o que foi enviado ao P5 e o que voltou; instância com trava (lto_writer.py:28). |
| `P5Tracker.__init__` | `def __init__(self, clock: Clock \| None=None) -> None` | Começa com os mesmos valores iniciais do legado (ação "Ocioso...", status "OK"). |
| `P5Tracker.current_action` | `@property def current_action(self) -> str` | Devolve a ação atual (o legado lê este valor para montar o prefixo "[Simulação]"). |
| `P5Tracker.set_action` | `def set_action(self, action: str) -> None` | Define a ação atual mostrada no Monitor P5. |
| `P5Tracker.record_execution` | `def record_execution(self, commands: list[str], success: bool, output: str, action: str \| None=None) -> None` | Guarda o último lote e a resposta e põe o registro no topo do histórico (máximo 30). |
| `P5Tracker.update_job` | `def update_job(self, job_id: str, status: str, pct: float, throughput_mb: float=0.0, volume: str='') -> None` | Atualiza o job ativo e troca a ação atual por "Monitorando Job ...". |
| `P5Tracker.clear_job` | `def clear_job(self) -> None` | Esquece o job ativo e volta a ação para "Ocioso". |
| `P5Tracker.get_snapshot` | `def get_snapshot(self) -> dict[str, Any]` | Devolve uma cópia do estado, com as mesmas chaves do legado (lto_writer.py:87). |

### `storio_archiver.p5.transcript`

Transcrição do P5: cada lote enviado ao nsdchat e a resposta crua, no logger p5.transcript.

Arquivo: `src/storio_archiver/p5/transcript.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Transcript` | `class Transcript` | Numera os lotes do cliente e grava entrada e resposta; no monitor, resume os ciclos iguais. |
| `Transcript.__init__` | `def __init__(self, logger: AppLogger \| None=None, mask: Callable[[str], str] \| None=None) -> None` | Começa a contagem em zero; `mask` tira a senha do awsock do que o nsdchat devolver. |
| `Transcript.batch` | `@property def batch(self) -> int` | Devolve o número do último lote registrado (0 antes do primeiro). |
| `Transcript.next_batch` | `def next_batch(self) -> int` | Avança e devolve o número do próximo lote. |
| `Transcript.record_simulated` | `def record_simulated(self, batch: int, commands: list[str]) -> None` | Registra, em uma linha, um lote que não foi enviado por estar em simulação. |
| `Transcript.record` | `def record(self, batch: int, commands: list[str], exchange: Exchange \| None) -> None` | Grava o lote completo; lote do monitor igual ao anterior vira uma linha de resumo. |
| `Transcript._is_repeated_monitor` | `def _is_repeated_monitor(self, commands: list[str], exchange: Exchange) -> bool` | Diz se este é um lote do monitor idêntico (comandos, sucesso, resposta, erro) ao último. |
| `Transcript._body` | `def _body(self, exchange: Exchange) -> str` | Monta o corpo (sem senha): destino, o stdin enviado, a resposta crua, o stderr e o erro. |

### `storio_archiver.p5.transport`

Transportes do nsdchat: processo local e canal SSH (um lote = um processo nsdchat).

Arquivo: `src/storio_archiver/p5/transport/__init__.py`

_Sem classes nem funções._

### `storio_archiver.p5.transport.base`

Contrato dos transportes do nsdchat e o registro de cada troca (para log e transcrição).

Arquivo: `src/storio_archiver/p5/transport/base.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `build_stdin` | `def build_stdin(commands: list[str]) -> str` | Monta o texto enviado ao nsdchat: os comandos, um por linha, e "exit" no fim (como o legado). |
| `Exchange` | `class Exchange` | O que aconteceu em um lote: destino (sem senha), entrada, resposta crua, saída e duração. |
| `Transport` | `class Transport(Protocol)` | Um jeito de entregar um lote de comandos Tcl a um processo nsdchat. |
| `Transport.run` | `def run(self, commands: list[str]) -> tuple[bool, str]` | Executa um lote (um processo nsdchat) e devolve (sucesso, saída crua ou erro). |
| `Transport.close` | `def close(self) -> None` | Libera o que o transporte mantém aberto. |
| `encoded_size` | `def encoded_size(text: str, encoding: str) -> int` | Conta os bytes do texto no encoding dado; -1 quando o texto não cabe nesse encoding. |
| `safe_exchange` | `def safe_exchange(**values: Any) -> Exchange \| None` | Monta o registro da troca sem nunca levantar (o registro não pode mudar o resultado do lote). |

### `storio_archiver.p5.transport.detect`

Descoberta do executável nsdchat local: configuração, ambiente, caminhos padrão e, por fim, o PATH.

Arquivo: `src/storio_archiver/p5/transport/detect.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `detect_nsdchat` | `def detect_nsdchat(config: Mapping[str, Any], env: Mapping[str, str], exists: Callable[[str], bool]=os.path.exists, os_name: str=os.name) -> str` | Devolve o nsdchat local, na mesma ordem de busca do legado (lto_writer.py:128). |
| `_probe` | `def _probe(log: P5Log, exists: Callable[[str], bool], path: str, source: str) -> bool` | Testa um caminho candidato e registra o resultado (uma chamada a `exists`, como o legado). |

### `storio_archiver.p5.transport.local`

Transporte local: um processo nsdchat por lote, com os comandos pelo stdin (lto_writer.py:197).

Arquivo: `src/storio_archiver/p5/transport/local.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `default_text_encoding` | `def default_text_encoding(utf8_mode: bool) -> str` | Devolve o encoding que o subprocess em modo texto usa sem declarar: UTF-8 no modo UTF-8 do Python. |
| `LocalTransport` | `class LocalTransport` | Executa o nsdchat desta máquina com subprocess.run, como o legado. |
| `LocalTransport.__init__` | `def __init__(self, config: Mapping[str, Any], runner: Callable[..., Any]=subprocess.run, *, nsdchat_path: str=FALLBACK, encoding: str \| None=None, os_name: str=os.name) -> None` | Guarda a configuração (lida a cada lote), o executável e o encoding do texto. |
| `LocalTransport.text_encoding` | `def text_encoding(self) -> str` | Devolve o encoding do stdin/stdout: o injetado ou o padrão do Python (o que o legado usava). |
| `LocalTransport.wire_text` | `def wire_text(self, commands_input: str) -> str` | Devolve o texto como ele sai no pipe: no Windows o modo texto troca cada "\n" por "\r\n". |
| `LocalTransport.build_args` | `def build_args(self) -> tuple[list[str], list[str]]` | Monta o argv real e o argv para log (senha mascarada); "-s awsock" só fora do localhost. |
| `LocalTransport.run_kwargs` | `def run_kwargs(self, commands_input: str) -> dict[str, Any]` | Monta os argumentos do subprocess.run: os do legado, mais o encoding e a flag do Windows. |
| `LocalTransport.run` | `def run(self, commands: list[str]) -> tuple[bool, str]` | Executa um lote e devolve (True, stdout) ou (False, erro), com os mesmos textos do legado. |
| `LocalTransport.close` | `def close(self) -> None` | Não há nada aberto entre um lote e outro no transporte local. |
| `LocalTransport._remember` | `def _remember(self, shown: list[str], commands_input: str, started: float, success: bool, output: Any, stderr: Any='', exit_code: int \| None=None, error: str='') -> None` | Guarda a troca deste lote para o log e a transcrição (nunca com a senha). |

### `storio_archiver.p5.transport.ssh`

Transporte SSH: cliente paramiko reusado entre lotes e um nsdchat remoto por lote (lto_writer.py:225).

Arquivo: `src/storio_archiver/p5/transport/ssh.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SshKeyError` | `class SshKeyError(Exception)` | Nenhum tipo de chave conseguiu ler o arquivo de chave privada. |
| `SshTransport` | `class SshTransport` | Mantém um cliente SSH enquanto o transporte está ativo e reconecta depois de qualquer exceção. |
| `SshTransport.__init__` | `def __init__(self, config: Mapping[str, Any], ssh_module: Any=None, on_state: Callable[[SSHState], None] \| None=None, *, exists: Callable[[str], bool]=os.path.exists) -> None` | Guarda a configuração (lida a cada lote) e começa desconectado; nada é aberto aqui. |
| `SshTransport.remote_command` | `def remote_command(self) -> tuple[str, str]` | Monta o comando remoto real e o de log (senha mascarada); awsock sempre em 127.0.0.1. |
| `SshTransport.run` | `def run(self, commands: list[str]) -> tuple[bool, str]` | Executa um lote no nsdchat remoto; exceção fecha o cliente e devolve "Erro SSH: ...". |
| `SshTransport.close` | `def close(self) -> None` | Fecha a conexão SSH, se houver, e volta ao estado desconectado. |
| `SshTransport._exec` | `def _exec(self, client: Any, nsdchat_cmd: str, shown: str, commands_input: str, started: float) -> tuple[bool, str]` | Abre o canal, envia o stdin e lê stdout, stderr e o código de saída, nesta ordem. |
| `SshTransport._fail` | `def _fail(self, exc: Exception, shown: str, commands_input: str, started: float) -> tuple[bool, str]` | Registra a exceção, derruba o cliente (a próxima chamada reconecta) e devolve o erro. |
| `SshTransport._get_client` | `def _get_client(self) -> Any` | Devolve o cliente ativo ou abre uma conexão nova e descobre se a sessão é root. |
| `SshTransport._is_alive` | `def _is_alive(self) -> bool` | Diz se o cliente guardado ainda tem transporte ativo (qualquer erro conta como inativo). |
| `SshTransport._drop` | `def _drop(self) -> None` | Fecha o cliente que caiu e volta ao estado desconectado, antes de reconectar. |
| `SshTransport._target` | `def _target(self) -> tuple[Any, int, Any, Any, Any]` | Lê servidor, porta, usuário, senha e chave com os mesmos padrões encadeados do legado. |
| `SshTransport._load_key` | `def _load_key(self, module: Any, key_path: Any, password: Any) -> Any` | Tenta ler a chave privada como RSA, Ed25519, ECDSA e DSS; sem arquivo de chave devolve None. |
| `SshTransport._note_connected` | `def _note_connected(self, key: Any, password: Any, started: float) -> None` | Registra como a conexão autenticou e quanto tempo o connect levou. |
| `SshTransport._is_root` | `def _is_root(self, client: Any, username: Any) -> bool` | Diz se a sessão é root: pelo nome do usuário ou pelo "id -u" executado no servidor. |
| `SshTransport._announce` | `def _announce(self, host: Any, username: Any, is_root: bool) -> None` | Troca o estado para ROOT ou Usuário Comum e registra as mensagens do legado. |
| `SshTransport._set_state` | `def _set_state(self, state: SSHState) -> None` | Troca o estado, avisa o dono do transporte e registra a mudança. |
| `SshTransport._remember` | `def _remember(self, shown: str, commands_input: str, started: float, success: bool, output: str, stderr: str='', exit_code: int \| None=None, error: str='') -> None` | Guarda a troca deste lote para o log e a transcrição (nunca com a senha). |

### `storio_archiver.scanner`

Varredura de pastas e comparação com o catálogo do P5 e com a planilha (espelha scanner.py do legado).

Arquivo: `src/storio_archiver/scanner/__init__.py`

_Sem classes nem funções._

### `storio_archiver.scanner.catalog`

Consulta ao catálogo do P5 em um lote único, com o modo simulado do legado (scanner.py:213-384).

Arquivo: `src/storio_archiver/scanner/catalog.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `default_entry` | `def default_entry() -> dict[str, Any]` | Devolve o registro padrão de um caminho: não indexado, status "unknown" e campos vazios. |
| `mock_entry` | `def mock_entry(p5_path: str) -> dict[str, Any]` | Devolve o registro simulado: caminhos com "cliente_b" ou "concluido" contam como indexados. |
| `action_text` | `def action_text(total: int) -> str` | Devolve a ação mostrada no Monitor P5 durante a consulta ao catálogo. |
| `_set_action` | `def _set_action(tracker: P5Tracker, total: int, log: ScanLog) -> None` | Troca a ação atual do rastreador e registra a troca. |
| `_mock_results` | `def _mock_results(p5_paths: list[str], path_to_job: Mapping[str, Any] \| None, log: ScanLog) -> CatalogResults` | Monta o resultado do modo Simulação/Mock (sem falar com o P5). |
| `_run_query` | `def _run_query(writer: Any, commands: list[str], log: ScanLog) -> tuple[bool, str]` | Envia o lote ao P5 por writer.run_commands e registra a chamada externa com a duração. |
| `_apply_line` | `def _apply_line(item: CatalogLine, results: CatalogResults, log: ScanLog) -> None` | Registra a decisão tomada para uma linha da resposta e sobrepõe o registro do caminho. |
| `_fail_all` | `def _fail_all(p5_paths: list[str], results: CatalogResults, stdout: str, log: ScanLog) -> CatalogResults` | Marca o erro em todos os caminhos quando o lote falha (a saída do transporte vira o erro). |
| `query_p5_indexing` | `def query_p5_indexing(p5_paths: list[str], path_to_job: Mapping[str, Any] \| None=None, progress_callback: ProgressCallback \| None=None, *, writer: Any, dry_run: bool, tracker: P5Tracker, log: ScanLog) -> CatalogResults` | Consulta o catálogo do P5 para todos os caminhos em um único lote e devolve caminho -&gt; registro. |

### `storio_archiver.scanner.deps`

Dependências injetáveis da varredura: relógio, rastreador, mapa de unidades, disco e pool de threads.

Arquivo: `src/storio_archiver/scanner/deps.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ScanDeps` | `class ScanDeps` | Tudo o que a varredura usa do mundo de fora; os padrões são os reais. |
| `ScanDeps.__post_init__` | `def __post_init__(self) -> None` | Cria o rastreador com o relógio injetado quando nenhum foi informado. |
| `ScanDeps.local` | `def local(self, path: str) -> str` | Devolve o caminho usado para acessar o disco (o próprio no Windows; fora dele, com o mapa). |

### `storio_archiver.scanner.export`

Exportação da varredura: CSV (";", UTF-8 com BOM) e texto tabulado para colar (gui.py:774-874).

Arquivo: `src/storio_archiver/scanner/export.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `rows_to_export` | `def rows_to_export(records: list[Record]) -> list[Record]` | Devolve o que será exportado: as linhas selecionadas ou, se nenhuma estiver marcada, todas. |
| `export_description` | `def export_description(records: list[Record]) -> str` | Descreve o que será exportado, com o mesmo texto do título do diálogo do legado. |
| `default_csv_filename` | `def default_csv_filename(now: datetime) -> str` | Devolve o nome sugerido para o arquivo: "varredura_storio_AAAAMMDD_HHMMSS.csv". |
| `_positive_or_empty` | `def _positive_or_empty(value: Any) -> str` | Devolve o número como texto quando ele é maior que zero; vazio para zero, negativo e None. |
| `row_values` | `def row_values(record: Record) -> list[Any]` | Monta as 10 células de uma linha exportada, na ordem dos cabeçalhos. |
| `_csv_cell` | `def _csv_cell(value: Any) -> str` | Põe a célula entre aspas duplas, duplicando as aspas que ela tiver. |
| `_tsv_cell` | `def _tsv_cell(value: Any) -> str` | Troca tabulação e quebra de linha por espaço, para a célula caber em uma linha tabulada. |
| `build_csv_text` | `def build_csv_text(records: list[Record]) -> str` | Monta o texto do CSV: cabeçalho e uma linha por registro, todas terminadas em "\n". |
| `build_csv_bytes` | `def build_csv_bytes(records: list[Record]) -> bytes` | Devolve os bytes do arquivo CSV (UTF-8 com BOM), iguais aos que a tela do legado gravava. |
| `build_tsv_text` | `def build_tsv_text(records: list[Record]) -> str` | Devolve o texto tabulado para colar em planilha: cabeçalho sem aspas e sem quebra de linha no fim. |
| `export_log_message` | `def export_log_message(count: int, destination: str) -> str` | Devolve a linha de log da exportação concluída, com o texto da tela do legado. |
| `export_error_message` | `def export_error_message(error: object) -> str` | Devolve a linha de log da exportação que falhou, com o texto da tela do legado. |

### `storio_archiver.scanner.journal`

Diário da varredura: mensagens herdadas do legado e mensagens novas, sempre sem senha de awsock.

Arquivo: `src/storio_archiver/scanner/journal.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `MaskedScanLogger` | `class MaskedScanLogger(AppLogger)` | Logger da varredura que mascara a senha do awsock em todo registro (mensagem e detalhe). |
| `MaskedScanLogger.__init__` | `def __init__(self, config: Mapping[str, Any]) -> None` | Liga o logger à área "scanner" e à configuração do P5 de onde sai a senha. |
| `MaskedScanLogger.mask` | `def mask(self, text: object) -> str` | Tira a senha do awsock: a da configuração (texto exato) e qualquer "awsock://u:senha@". |
| `MaskedScanLogger.emit` | `def emit(self, level: int, msg: str, dev: str, code: str, fields: dict[str, Any], *, exc_info: Any=None, caller_depth: int=1) -> None` | Mascara e cria o registro (vale também para o bloco de duração). |
| `ScanLog` | `class ScanLog` | Registra as mensagens da varredura; as herdadas do legado levam o campo "legacy". |
| `ScanLog.__init__` | `def __init__(self, config: Mapping[str, Any] \| None=None) -> None` | Cria o diário; `config` é a configuração do P5 (do writer), usada só para mascarar a senha. |
| `ScanLog.mask` | `def mask(self, text: object) -> str` | Devolve o texto sem a senha do awsock. |
| `ScanLog.inherited` | `def inherited(self, level: str, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra uma mensagem que o legado já gravava: mesmo texto, mesmo detalhe e mesmo nível. |
| `ScanLog.extra` | `def extra(self, level: str, msg: str, dev: str='', *, code: str='', **fields: Any) -> None` | Registra uma mensagem nova (que o legado não tinha), sempre com código estável. |
| `ScanLog.timed` | `def timed(self, msg: str, **fields: Any) -> AbstractContextManager[None]` | Devolve o bloco que registra início, fim e duração de uma etapa da varredura (nível DEBUG). |

### `storio_archiver.scanner.records`

Registro de saída da varredura: status final, data, tamanho do archive e fita/job (scanner.py:531-656).

Arquivo: `src/storio_archiver/scanner/records.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetFields` | `class SheetFields` | Os campos da linha da planilha que casou com a pasta (vazios quando não casou). |
| `default_p5_info` | `def default_p5_info() -> dict[str, Any]` | Devolve o registro do P5 usado quando a consulta não trouxe o caminho (scanner.py:531). |
| `sheet_fields` | `def sheet_fields(sheet_info: Mapping[str, Any] \| None) -> SheetFields` | Extrai status, job, data e tamanho da linha da planilha; tudo vazio quando não há linha. |
| `p5_date_text` | `def p5_date_text(p5_btime: Any, from_timestamp: Callable[[float], datetime]) -> str` | Converte o btime do P5 (segundos) em dd/mm/aaaa na hora local; vazio se ausente, inválido ou &lt;= 0. |
| `p5_size_bytes` | `def p5_size_bytes(p5_size_raw: Any) -> int` | Lê o tamanho devolvido pelo P5 como inteiro; 0 quando vazio ou inválido. |
| `_sheet_logged_text` | `def _sheet_logged_text(vols_str: str, sheet_job: str) -> str` | Monta "Logado (...)" para item concluído na planilha: volumes, senão o job sem parênteses sobrando. |
| `final_status` | `def final_status(is_indexed_p5: Any, vols_str: str, sheet_status: str, sheet_job: str, p5_err: Any) -> tuple[str, bool, str]` | Aplica a regra de status final e devolve (texto, arquivado?, regra usada, para o log). |
| `archive_size_text` | `def archive_size_text(final_archive_bytes: int, is_final_logged: bool, sheet_size: str, p5_err: Any, p5_status_str: str) -> str` | Formata o tamanho do archive: bytes do P5 ou a explicação de por que não há bytes exatos. |
| `_final_values` | `def _final_values(is_final_logged: bool, p5_date_str: str, size_bytes: int, vols_str: str, sheet: SheetFields) -> tuple[str, int, str]` | Escolhe data, bytes do archive e fita/job conforme o item esteja arquivado ou não. |
| `build_record` | `def build_record(local_path: str, p5_path: str, p5_info: Mapping[str, Any], sheet_info: Mapping[str, Any] \| None, stats: Stats, from_timestamp: Callable[[float], datetime]=datetime.fromtimestamp) -> tuple[dict[str, Any], str]` | Monta o registro de uma pasta com as MESMAS chaves e tipos do legado; devolve (registro, regra). |

### `storio_archiver.scanner.resolver`

Resolução dos caminhos digitados: raiz de unidade, pasta de categoria ou projeto (scanner.py:83-195).

Arquivo: `src/storio_archiver/scanner/resolver.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_Folder` | `class _Folder(NamedTuple)` | Uma subpasta listada: o texto na forma Windows, o nome e o caminho local para acessar o disco. |
| `is_drive_root` | `def is_drive_root(path_str: str) -> bool` | Verifica se o caminho informado é a raiz de uma unidade (ex.: "Y:\", "Y:/", "Y:", "/" ou "\"). |
| `is_project_folder` | `def is_project_folder(path_str: str) -> bool` | Diz se o caminho já é um projeto: nome começa com AAMMDD_ ou tem 3 partes ou mais (unidade inclusa). |
| `clean_input_path` | `def clean_input_path(path_str: str) -> str` | Tira espaços e aspas simples ou duplas das pontas do caminho digitado. |
| `_is_visible` | `def _is_visible(name: str) -> bool` | Diz se o nome da pasta entra na varredura (nomes que começam com "." ou "$" ficam de fora). |
| `_exists_and_is_dir` | `def _exists_and_is_dir(local: Path, deps: ScanDeps, log: ScanLog) -> bool` | Consulta o disco como o legado no Windows: lá, nome longo demais é só um caminho que não existe. |
| `_existing_dir` | `def _existing_dir(clean_path: str, deps: ScanDeps, log: ScanLog) -> Path \| None` | Devolve o caminho local quando ele existe e é pasta; None quando não (offline ou simulação). |
| `_subfolders` | `def _subfolders(parent_text: str, parent_local: Path, with_system: bool) -> list[_Folder]` | Lista as subpastas visíveis de uma pasta (is_dir antes do filtro de nome, como o legado). |
| `_root_projects` | `def _root_projects(clean_path: str, root_local: Path, log: ScanLog) -> list[str]` | Percorre as categorias da raiz em ordem e junta os projetos de cada uma (scanner.py:140-156). |
| `_resolve_root` | `def _resolve_root(clean_path: str, deps: ScanDeps, log: ScanLog) -> list[str]` | Caso 1: raiz de unidade; devolve os projetos de 2º nível ou a própria raiz se nada for achado. |
| `_resolve_category` | `def _resolve_category(clean_path: str, deps: ScanDeps, log: ScanLog) -> list[str]` | Caso 2: pasta de categoria; devolve as subpastas em ordem ou o próprio caminho se não houver. |
| `_project_reason` | `def _project_reason(clean_path: str) -> str` | Explica, para o log, por qual critério o caminho foi tratado como projeto. |
| `resolve_single_path` | `def resolve_single_path(path_str: str, expand_subdirs: bool=True, *, deps: ScanDeps, log: ScanLog) -> list[str]` | Resolve um caminho pela hierarquia raiz → categoria → projeto e devolve a lista de projetos. |
| `parse_input_paths` | `def parse_input_paths(text_input: str, expand_subdirs: bool=True, *, deps: ScanDeps, log: ScanLog) -> list[str]` | Interpreta o texto (um caminho por linha), resolve cada linha e tira as repetições mantendo a ordem. |

### `storio_archiver.scanner.runner`

Execução de uma varredura do começo ao fim, com os eventos que a tela do legado recebia (gui.py:679-741).

Arquivo: `src/storio_archiver/scanner/runner.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_emit_progress` | `def _emit_progress(event_callback: EventCallback, pct: int, max_pct: int, msg: str) -> None` | Transforma o aviso de progresso do scanner no evento SCAN_PROGRESS (só pct e msg, como a tela). |
| `_close_quietly` | `def _close_quietly(writer: Any, log: ScanLog) -> None` | Fecha o cliente P5; falha ao fechar é ignorada (o legado engolia a exceção), mas fica no log. |
| `run_scan` | `def run_scan(text_input: str, expand_subdirs: bool, event_callback: EventCallback, *, read_sheet: Callable[[], Any], writer_factory: Callable[[], Any], scanner_cls: Callable[..., Any]=FolderScanner) -> bool` | Roda uma varredura e publica SCAN_PROGRESS, SCAN_COMPLETE ou SCAN_ERROR; False se o texto é vazio. |

### `storio_archiver.scanner.service`

Varredura e comparação: pastas digitadas x catálogo do P5 x planilha (espelha o FolderScanner legado).

Arquivo: `src/storio_archiver/scanner/service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `FolderScanner` | `class FolderScanner` | Resolve as pastas digitadas, consulta o catálogo do P5, mede o disco e cruza tudo com a planilha. |
| `FolderScanner.__init__` | `def __init__(self, writer: P5Client \| None=None, dry_run: bool=False, *, deps: ScanDeps \| None=None) -> None` | Guarda o cliente P5 (`writer`, pode ser None), o modo simulação e as dependências. |
| `FolderScanner.tracker` | `@property def tracker(self) -> P5Tracker` | Devolve o rastreador P5 em uso: o do writer (o mesmo do fluxo) ou, sem writer, o de ScanDeps. |
| `FolderScanner.is_drive_root` | `@staticmethod def is_drive_root(path_str: str) -> bool` | Verifica se o caminho informado é a raiz de uma unidade (ex.: "Y:\", "Y:/", "Y:"). |
| `FolderScanner.is_project_folder` | `@staticmethod def is_project_folder(path_str: str) -> bool` | Diz se o caminho já é um projeto (nome AAMMDD_ ou 3 partes ou mais). |
| `FolderScanner.resolve_single_path` | `def resolve_single_path(self, path_str: str, expand_subdirs: bool=True) -> list[str]` | Resolve um caminho pela hierarquia raiz → categoria → projeto e devolve a lista de projetos. |
| `FolderScanner.parse_input_paths` | `def parse_input_paths(self, text_input: str, expand_subdirs: bool=True) -> list[str]` | Interpreta o texto colado (um caminho por linha) e devolve os projetos sem repetição. |
| `FolderScanner.convert_path` | `def convert_path(self, local_path: str) -> str` | Converte o caminho do Windows para o caminho do volume no servidor P5. |
| `FolderScanner.query_p5_indexing` | `def query_p5_indexing(self, p5_paths: list[str], path_to_job: Mapping[str, Any] \| None=None, progress_callback: ProgressCallback \| None=None) -> dict[str, dict[str, Any]]` | Consulta o catálogo do P5 em um lote único (ou simula) e devolve caminho P5 -&gt; registro. |
| `FolderScanner.get_quick_folder_stats` | `def get_quick_folder_stats(self, local_path_str: str, max_depth: int=4) -> tuple[int, int, float]` | Devolve (arquivos, bytes, GB) da pasta de forma rápida; (0, 0, 0.0) se ela não existir. |
| `FolderScanner.scan_and_compare` | `def scan_and_compare(self, text_input: str, df_sheet: pd.DataFrame \| None=None, progress_callback: ProgressCallback \| None=None, expand_subdirs: bool=True) -> list[dict[str, Any]]` | Executa a varredura completa e devolve um registro por pasta, pronto para a tabela. |
| `FolderScanner._pair_paths` | `def _pair_paths(self, local_paths: list[str], index: SheetIndex) -> tuple[list[tuple[str, str]], dict[str, str]]` | Converte cada caminho para o P5 e separa o Job ID que a planilha já tem para ele. |
| `FolderScanner._fetch_stats` | `def _fetch_stats(self, local_path: str) -> tuple[str, tuple[int, int, float]]` | Mede uma pasta e devolve (caminho, medição); roda nas threads do pool. |
| `FolderScanner._collect_stats` | `def _collect_stats(self, local_paths: list[str]) -> dict[str, tuple[int, int, float]]` | Mede todas as pastas em paralelo, com recuo para a medição em sequência. |
| `FolderScanner._build_records` | `def _build_records(self, path_pairs: list[tuple[str, str]], p5_results: Mapping[str, dict[str, Any]], index: SheetIndex, stats_map: Mapping[str, tuple[int, int, float]], progress_callback: ProgressCallback \| None) -> list[dict[str, Any]]` | Cruza cada pasta com o P5 e a planilha e monta os registros, avisando o progresso de 50 a 98. |
| `FolderScanner._progress` | `def _progress(self, progress_callback: ProgressCallback \| None, pct: int, msg: str) -> None` | Registra o progresso e avisa quem pediu (pct, 100, mensagem), como o legado. |
| `FolderScanner._log_done` | `def _log_done(self, records: list[dict[str, Any]], total_items: int) -> None` | Registra o resumo final da varredura com as mesmas contagens do legado. |

### `storio_archiver.scanner.sheet_index`

Índice da planilha para a varredura: por caminho completo e por nome de pasta (scanner.py:445-484).

Arquivo: `src/storio_archiver/scanner/sheet_index.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetIndex` | `class SheetIndex` | Os dois mapas da planilha: chave de caminho completo e chave de nome de pasta. |
| `SheetIndex.lookup` | `def lookup(self, local_path: str) -> SheetEntry \| None` | Procura o caminho na planilha: primeiro pelo caminho completo, depois pelo nome da pasta. |
| `SheetIndex.match_kind` | `def match_kind(self, local_path: str) -> str` | Diz, para o log, como o caminho casou com a planilha: "caminho", "nome da pasta" ou "nenhum". |
| `_Columns` | `class _Columns` | Rótulos das colunas A a E, achados pela posição (None quando a planilha não tem a coluna). |
| `_columns` | `def _columns(df_sheet: pd.DataFrame) -> _Columns` | Pega os rótulos das cinco primeiras colunas pela posição. |
| `_optional_text` | `def _optional_text(row: Any, column: Any) -> str` | Lê uma célula opcional como texto; coluna ausente, célula vazia, "nan" e "none" viram "". |
| `_row_entry` | `def _row_entry(row: Any, columns: _Columns) -> tuple[str, SheetEntry]` | Lê uma linha da planilha: devolve o caminho sem aspas e os dados de status, job, data e tamanho. |
| `_is_usable` | `def _is_usable(clean_path: str, status: str) -> bool` | Diz se a linha entra no índice: precisa de caminho e de status diferente de vazio, "nan" e "none". |
| `has_sheet_data` | `def has_sheet_data(df_sheet: pd.DataFrame \| None) -> bool` | Diz se há planilha para indexar: não nula, não vazia e com pelo menos 2 colunas. |
| `build_sheet_index` | `def build_sheet_index(df_sheet: pd.DataFrame \| None, log: ScanLog) -> SheetIndex` | Monta os mapas da planilha por caminho (última linha vence) e por nome de pasta (primeira vence). |

### `storio_archiver.scanner.sizes`

Leitura de tamanhos escritos por pessoas ("152 GB", "51,4 GB", "1518.5") em bytes (scanner.py:14-70).

Arquivo: `src/storio_archiver/scanner/sizes.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_scaled` | `def _scaled(text: str, factor: int) -> int \| None` | Lê o número de um texto com unidade (vírgula vale ponto) e multiplica pelo fator; None se inválido. |
| `_plain_bytes` | `def _plain_bytes(text: str) -> int \| None` | Lê um texto em bytes ("123 B"): junta só os dígitos; None se não houver nenhum. |
| `_bare_number` | `def _bare_number(text: str) -> int \| None` | Lê um número sem unidade: abaixo de 50000 é tratado como GB; daí para cima, como bytes. |
| `parse_size_to_bytes` | `def parse_size_to_bytes(size_val: Any) -> int \| None` | Interpreta um tamanho em TB, GB, MB, KB, B ou número puro e devolve bytes; None se não der. |

### `storio_archiver.scanner.sorting`

Ordenação da tabela da varredura com as mesmas chaves da tela do legado (gui.py:529-582).

Arquivo: `src/storio_archiver/scanner/sorting.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_selected_key` | `def _selected_key(record: Record) -> int` | Chave da coluna de seleção: 1 para marcada, 0 para desmarcada. |
| `_folder_key` | `def _folder_key(record: Record) -> str` | Chave da coluna "Pasta / Projeto": o nome em minúsculas. |
| `_p5_status_key` | `def _p5_status_key(record: Record) -> str` | Chave da coluna "Status no P5": o texto em minúsculas. |
| `_sheet_status_key` | `def _sheet_status_key(record: Record) -> str` | Chave da coluna "Status na Planilha": o texto em minúsculas. |
| `_archive_date_key` | `def _archive_date_key(record: Record) -> float` | Chave da coluna "Data Archive": o instante da data em um dos 4 formatos; 0.0 se vazia ou inválida. |
| `_archive_size_key` | `def _archive_size_key(record: Record) -> int` | Chave da coluna "Tam. Archive": os bytes do archive (vazio ou None valem 0). |
| `_tape_key` | `def _tape_key(record: Record) -> str` | Chave da coluna "Fita / Job": o texto em minúsculas. |
| `_size_key` | `def _size_key(record: Record) -> int` | Chave da coluna "Tam. Origem": os bytes da pasta local (vazio ou None valem 0). |
| `_path_key` | `def _path_key(record: Record) -> str` | Chave da coluna "Caminho Completo (Windows)": o caminho em minúsculas. |
| `_unknown_key` | `def _unknown_key(record: Record) -> str` | Chave de coluna desconhecida: sempre vazia (a ordem não muda), como na tela do legado. |
| `sort_key` | `def sort_key(record: Record, column: str) -> Any` | Devolve a chave de ordenação do registro para a coluna pedida ("" para coluna desconhecida). |
| `sort_records` | `def sort_records(records: list[Record], column: str, descending: bool=False) -> list[Record]` | Ordena a própria lista (estável, como list.sort da tela) pela coluna e devolve a mesma lista. |
| `toggle_sort` | `def toggle_sort(current_column: str \| None, current_descending: bool, column: str) -> tuple[str, bool]` | Devolve (coluna, decrescente) após um clique no cabeçalho: mesma coluna inverte, outra reinicia. |
| `sort_arrow` | `def sort_arrow(descending: bool) -> str` | Devolve a seta mostrada no cabeçalho da coluna ordenada (" ▼" decrescente, " ▲" crescente). |

### `storio_archiver.scanner.stats`

Medição rápida de pastas: arquivos e bytes com os.scandir em pilha, até 4 níveis (scanner.py:386).

Arquivo: `src/storio_archiver/scanner/stats.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_Totals` | `class _Totals` | Acumula a contagem durante a medição (o que já foi somado vale mesmo se a medição parar no meio). |
| `_count_entry` | `def _count_entry(entry: Any, depth: int, max_depth: int, pending: list[tuple[str, int]], totals: _Totals) -> None` | Conta um arquivo ou empilha uma subpasta; ignorados, ocultos e symlinks ficam de fora. |
| `_scan_dir` | `def _scan_dir(current: str, depth: int, max_depth: int, pending: list[tuple[str, int]], totals: _Totals, scandir: Callable[[str], Any]) -> None` | Lê uma pasta da pilha; erro de sistema em uma entrada ou na pasta é ignorado, como no legado. |
| `get_quick_folder_stats` | `def get_quick_folder_stats(local_path_str: str, max_depth: int=DEFAULT_MAX_DEPTH, *, deps: ScanDeps, log: ScanLog) -> Stats` | Devolve (arquivos, bytes, GB com 2 casas) da pasta; (0, 0, 0.0) quando ela não existe no disco. |
| `_fetch_in_context` | `def _fetch_in_context(fetch: Callable[[str], tuple[str, Stats]], context: Mapping[str, Any], path: str) -> tuple[str, Stats]` | Mede uma pasta com o contexto de log de quem pediu a varredura (thread do pool nasce sem ele). |
| `collect_stats` | `def collect_stats(paths: Iterable[str], fetch: Callable[[str], tuple[str, Stats]], measure: Callable[[str], Stats], executor_factory: Callable[..., Any], log: ScanLog) -> dict[str, Stats]` | Mede as pastas em 8 threads; se o pool falhar, mede tudo de novo em sequência (scanner.py:516-522). |

### `storio_archiver.scanner.summary`

Resumo, classe da linha e seleção da tabela da varredura (gui.py:518-527, 593-677 e 1084-1135).

Arquivo: `src/storio_archiver/scanner/summary.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `summary_counts` | `def summary_counts(records: list[Record]) -> dict[str, int]` | Conta total, já arquivadas/logadas, pendentes e na planilha (gui.py:1088-1091). |
| `summary_text` | `def summary_text(records: list[Record]) -> str` | Devolve o texto "Varredura concluída: ..." mostrado ao fim da varredura (gui.py:1093-1095). |
| `scan_error_text` | `def scan_error_text(error: object) -> str` | Devolve o texto mostrado quando a varredura falha (gui.py:1107). |
| `row_class` | `def row_class(record: Record) -> str` | Devolve a classe de cor da linha: indexed, error (se "Erro" no status do P5) ou not_indexed. |
| `row_cells` | `def row_cells(record: Record) -> tuple[Any, ...]` | Devolve as 9 células da linha na ordem das colunas da tabela (gui.py:603-613). |
| `selection_counts` | `def selection_counts(records: list[Record]) -> tuple[int, int]` | Devolve (selecionadas, total). |
| `selection_text` | `def selection_text(records: list[Record]) -> str` | Devolve o texto do contador de seleção, ex.: "Selecionadas: 2 / 10" (gui.py:673). |
| `_log_selection` | `def _log_selection(action: str, records: list[Record]) -> None` | Registra a troca de seleção com a contagem depois da mudança. |
| `toggle_selection` | `def toggle_selection(records: list[Record], index: int) -> bool` | Inverte a seleção de uma linha; índice fora da tabela não muda nada. Devolve se mudou. |
| `set_all_selected` | `def set_all_selected(records: list[Record], selected: bool) -> None` | Marca ou desmarca todas as linhas. |
| `toggle_all_selection` | `def toggle_all_selection(records: list[Record]) -> None` | Marca todas se houver alguma desmarcada; senão desmarca todas (gui.py:654-656). |
| `select_unlogged_p5` | `def select_unlogged_p5(records: list[Record]) -> None` | SUBSTITUI a seleção: ficam marcadas só as linhas não arquivadas/logadas no P5 (gui.py:658-662). |
| `select_not_in_sheet` | `def select_not_in_sheet(records: list[Record]) -> None` | SUBSTITUI a seleção: ficam marcadas só as linhas que não estão na planilha (gui.py:664-668). |
| `mark_inserted` | `def mark_inserted(records: list[Record]) -> int` | Atualização otimista após inserir: as selecionadas viram AutoLogagem na planilha e são desmarcadas. |
| `insert_done_text` | `def insert_done_text(count: int) -> str` | Devolve o texto mostrado depois de inserir as linhas na planilha (gui.py:1124). |
| `insert_failed_text` | `def insert_failed_text(message: object) -> str` | Devolve o texto mostrado quando a inserção na planilha falha (gui.py:1135). |

### `storio_archiver.services`

Camada de serviços: orquestra fluxo, varredura e configurações para a web, com o estado no servidor.

Arquivo: `src/storio_archiver/services/__init__.py`

_Sem classes nem funções._

### `storio_archiver.services.archive_service`

Serviço do fluxo de gravação: um fluxo por vez, estado único no servidor e parada cooperativa.

Arquivo: `src/storio_archiver/services/archive_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ArchiveService` | `class ArchiveService` | Inicia, acompanha e para o fluxo de gravação; a tela só lê o retrato e os códigos devolvidos. |
| `ArchiveService.__init__` | `def __init__(self, runtime: ServiceRuntime, factories: FactoriesLike, awake: AwakeLike, console: RunConsole, watch: SheetWatch) -> None` | Guarda as dependências e começa ocioso; não cria thread nem assina nada. |
| `ArchiveService.start` | `def start(self, mode: str, *, origin: str='', interactive: bool=False, auto: bool=False, confirm_read_only: bool=False, ignore_schedule: bool=False) -> str` | Inicia o fluxo no modo dado, se não houver outro; devolve o código do resultado. |
| `ArchiveService._refusal` | `def _refusal(self, read_only: bool, confirmed: bool) -> str` | Confere, com a trava presa, o que impede o início: fluxo em curso ou confirmação do PEND-03. |
| `ArchiveService._announce_start` | `def _announce_start(self, snapshot: dict[str, Any], origin: str, read_only: bool) -> None` | Depois de soltar a trava: descarrega o log antigo, limpa o console, publica e registra o início. |
| `ArchiveService._spawn` | `def _spawn(self, thread: threading.Thread) -> None` | Põe a thread do fluxo para rodar; se ela não subir, desfaz a marca e deixa o erro subir. |
| `ArchiveService._run` | `def _run(self, plan: RunPlan) -> None` | Corpo da thread do fluxo: mantém o computador acordado, roda o fluxo e sempre solta a marca. |
| `ArchiveService._run_flow` | `def _run_flow(self, plan: RunPlan) -> None` | Monta as dependências (com o leitor embrulhado) e chama o fluxo do M1 como ele é. |
| `ArchiveService._on_crash` | `def _on_crash(self, exc: Exception) -> None` | Exceção no fluxo: registra com o texto do legado e garante o FINISHED crítico (gui.py:950-952). |
| `ArchiveService._on_abort` | `def _on_abort(self, exc: BaseException) -> None` | Interrupção que não é Exception (ex.: no fechamento do cliente P5): registra e não deixa subir. |
| `ArchiveService._finish_as_critical` | `def _finish_as_critical(self) -> None` | Se o fluxo morreu sem FINISHED, entrega um com erro crítico e as contagens da tela mais um erro. |
| `ArchiveService._finish_thread` | `def _finish_thread(self) -> None` | Fim da thread: devolve o pedido de manter acordado, solta a marca e publica ENDED. |
| `ArchiveService._release_mark` | `def _release_mark(self) -> None` | Solta a marca "há fluxo" e publica ENDED; só depois disto um novo início é aceito. |
| `ArchiveService._on_event` | `def _on_event(self, event_type: str, data: dict[str, Any]) -> None` | Recebe um evento na thread do fluxo; nunca levanta para dentro dele. |
| `ArchiveService._apply_event` | `def _apply_event(self, event_type: str, data: dict[str, Any]) -> None` | Aplica o evento ao estado sob a trava e publica, fora dela, se o retrato mudou. |
| `ArchiveService._note_sheet` | `def _note_sheet(self, tap: ReaderTap \| None, event_type: str, data: dict[str, Any]) -> None` | Avisa o SheetWatch: somente leitura a qualquer evento; leitura boa só nos eventos que a provam. |
| `ArchiveService._publish` | `def _publish(self, event: str, snapshot: dict[str, Any]) -> None` | Publica o retrato inteiro do fluxo no tópico de estado (sempre fora da trava). |
| `ArchiveService.request_stop` | `def request_stop(self, origin: str='') -> str` | Pede a parada no próximo ponto seguro; não interrompe o item nem fala com o P5. |
| `ArchiveService.dismiss_result` | `def dismiss_result(self, origin: str='') -> str` | Apaga o resultado final guardado (para todos: o estado é do servidor). |
| `ArchiveService.auto_start` | `def auto_start(self, origin: str='agendador') -> str` | Início automático, no máximo uma vez por processo: só com config.ini e agendador ligado. |
| `ArchiveService.snapshot` | `def snapshot(self) -> dict[str, Any]` | Devolve o retrato atual do fluxo. |
| `ArchiveService.console_lines` | `def console_lines(self) -> list[dict[str, Any]]` | Devolve as linhas do console da execução atual. |
| `ArchiveService.is_running` | `def is_running(self) -> bool` | Diz se a marca "há fluxo" está presa (o mesmo que flow.busy). |
| `ArchiveService.is_recording` | `def is_recording(self) -> bool` | Diz se há um item em andamento. |
| `ArchiveService.join` | `def join(self, timeout: float \| None=None) -> bool` | Espera a thread do fluxo; devolve True se ela terminou (ou se nunca existiu). |
| `ArchiveService.close` | `def close(self) -> None` | Solta o console do barramento (encerramento do app); pode ser chamado mais de uma vez. |

### `storio_archiver.services.console`

Console da execução atual: guarda as últimas linhas de log publicadas no barramento.

Arquivo: `src/storio_archiver/services/console.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `RunConsole` | `class RunConsole` | Cópia em memória do que a caixa de log do legado mostrava, com limite de linhas. |
| `RunConsole.__init__` | `def __init__(self, bus: EventBus, limit: int=CONSOLE_LIMIT) -> None` | Guarda o barramento e o limite; não assina nada. |
| `RunConsole.attach` | `def attach(self) -> None` | Assina o barramento (uma vez só) para receber as linhas de log. |
| `RunConsole.detach` | `def detach(self) -> None` | Cancela a assinatura do barramento; sem assinatura, não faz nada. |
| `RunConsole.clear` | `def clear(self) -> int` | Esvazia o console e devolve o seq do barramento a partir do qual as linhas valem. |
| `RunConsole.lines` | `def lines(self) -> list[dict[str, Any]]` | Devolve as linhas guardadas, da mais antiga para a mais nova: {"seq", "line", "level"}. |
| `RunConsole.start_seq` | `def start_seq(self) -> int` | Devolve o seq a partir do qual as linhas pertencem à execução atual. |
| `RunConsole._bus_seq` | `def _bus_seq(self) -> int` | Lê o seq atual do barramento pelo cursor ("&lt;boot&gt;:&lt;seq&gt;"); zero se não der para ler. |
| `RunConsole._on_event` | `def _on_event(self, event: Event) -> None` | Guarda a linha de log publicada (chamado na thread que grava o log; nunca levanta). |

### `storio_archiver.services.flow_reader`

Embrulho da fábrica de leitores do fluxo: devolve o mesmo leitor e lembra o último criado (PEND-03).

Arquivo: `src/storio_archiver/services/flow_reader.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ReaderTap` | `class ReaderTap` | Fica no lugar de `deps.reader_factory`: cria o leitor pela fábrica real e guarda a referência. |
| `ReaderTap.__init__` | `def __init__(self, inner: ReaderFactory) -> None` | Guarda a fábrica verdadeira; nenhum leitor foi criado ainda. |
| `ReaderTap.__call__` | `def __call__(self, settings: Settings) -> SheetClient` | Cria o leitor com a fábrica verdadeira, guarda e devolve o MESMO objeto. |
| `ReaderTap.read_only` | `def read_only(self) -> bool \| None` | Diz se o último leitor criado está em somente leitura; None se ainda não há leitor. |
| `proves_read` | `def proves_read(event_type: str, data: dict[str, Any]) -> bool` | Diz se o evento prova que a leitura da planilha deu certo (START, fila vazia ou sem pendências). |

### `storio_archiver.services.flow_reducers`

Uma função por evento do fluxo: o que a tela do legado fazia com cada um (gui.py:977-1075).

Arquivo: `src/storio_archiver/services/flow_reducers.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `percent` | `def percent(done: int, total: int) -> int` | Calcula a porcentagem inteira do geral; com total zero devolve 0 (o legado dividia por zero). |
| `overall_text` | `def overall_text(done: int, total: int, pct: int) -> str` | Monta o texto do progresso geral, ex.: "1 / 2 (50%)". |
| `step_of_log` | `def step_of_log(message: object) -> str` | Descobre o passo pelo começo da mensagem do evento LOG; vazio se não for uma das cinco. |
| `on_log` | `def on_log(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | LOG: só move o passo; a conexão de um ciclo novo depois da espera volta a fase para "preparando". |
| `on_start` | `def on_start(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | START: guarda o total do lote e zera o progresso geral (gui.py:983-985). |
| `on_start_item` | `def on_start_item(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | START_ITEM: título, frase e progresso geral do item que começa (gui.py:987-995). |
| `on_scanning` | `def on_scanning(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | SCANNING: tamanho e quantidade de arquivos da leitura local (gui.py:997-1002). |
| `inferred_text` | `def inferred_text(jobs: tuple[dict[str, Any], ...]) -> str` | Monta uma linha por Job ID deduzido: "Item 2: PASTA (job 123)". |
| `on_job_submitted` | `def on_job_submitted(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | JOB_SUBMITTED: Job ID na frase de estado (gui.py:1004-1006) e o aviso de Job ID deduzido (PEND-02). |
| `on_job_progress` | `def on_job_progress(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | JOB_PROGRESS: barra do item, velocidade e tempo restante (gui.py:1008-1017). |
| `with_tape_wait` | `def with_tape_wait(state: FlowState, tape: dict[str, Any]) -> FlowState` | Troca velocidade, tempo restante e frase do item pelo aviso de que o P5 está parado. |
| `on_item_complete` | `def on_item_complete(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | ITEM_COMPLETE: conta sucesso ou erro como a tela do legado e fecha o item (gui.py:1019-1034). |
| `wait_variant` | `def wait_variant(data: dict[str, Any]) -> str` | Escolhe a variante da espera na ordem dos `if` do legado (gui.py:1047-1054). |
| `on_waiting` | `def on_waiting(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | WAITING_SCHEDULE: a espera do agendador, com o texto da variante (gui.py:1036-1056). |
| `result_texts` | `def result_texts(state: FlowState, status: object, processar_logado: bool) -> tuple[str, str, str]` | Devolve (nível, título, texto com os campos por preencher) do resultado final (gui.py:1062-1072). |
| `on_finished` | `def on_finished(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState` | FINISHED: guarda o resultado final (o "diálogo" do legado) e volta os rótulos (gui.py:1058-1075). |

### `storio_archiver.services.flow_support`

Apoio da thread do fluxo: o plano do início aceito e o pedido de manter o computador acordado.

Arquivo: `src/storio_archiver/services/flow_support.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `RunPlan` | `class RunPlan` | O que a thread do fluxo precisa saber do início aceito. |
| `acquire_awake` | `def acquire_awake(awake: AwakeLike) -> bool` | Pede para o computador não suspender; falha vira aviso e o fluxo segue. |
| `release_awake` | `def release_awake(awake: AwakeLike) -> None` | Devolve o pedido de manter acordado (na mesma thread que pediu); erro fica só no log. |

### `storio_archiver.services.flow_texts`

Textos e constantes do estado do fluxo, herdados de legado/Bufalos/src/gui.py (a linha vem citada).

Arquivo: `src/storio_archiver/services/flow_texts.py`

_Sem classes nem funções._

### `storio_archiver.services.hub`

O que a web recebe: os serviços juntos, o retrato único do app e o encerramento.

Arquivo: `src/storio_archiver/services/hub.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `default_part` | `def default_part(name: str, runtime: ServiceRuntime) -> dict[str, Any]` | Devolve o padrão de uma parte do retrato (todas as chaves do retrato real); nunca levanta. |
| `Services` | `class Services` | Os serviços desta execução, entregues à web em `runtime.services`. |
| `Services.snapshot` | `def snapshot(self) -> dict[str, Any]` | Devolve o retrato único do app; parte que falhar vira a última leitura boa (ou o padrão). |
| `Services._schedule` | `def _schedule(self, flow: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]` | Calcula o retrato do agendador com os retratos já lidos e a hora de agora (nunca levanta). |
| `Services.warnings` | `def warnings(self) -> dict[str, Any]` | Devolve os quatro avisos: PEND-01, PEND-02, PEND-03 e configuração ausente. |
| `Services._warnings` | `def _warnings(self, flow: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]` | Monta os avisos a partir dos retratos do fluxo e das configurações já lidos. |
| `Services._part` | `def _part(self, name: str, read: Callable[[], Any], degraded: list[str]) -> dict[str, Any]` | Lê uma parte do retrato sem deixar erro subir; a que falha entra em `degraded`. |
| `Services.publish_warnings` | `def publish_warnings(self) -> None` | Publica os avisos no tópico de estado (ouvinte do SheetWatch); nunca levanta. |
| `Services.set_listeners` | `def set_listeners(self, listeners: list[dict[str, Any]]) -> None` | Guarda as escutas que subiram de verdade (esquema, endereço, porta real e se atende a rede). |
| `Services.interactive` | `def interactive(self, is_local: bool) -> bool` | Diz se a ação pode abrir o OAuth no navegador: só o papel local, e só no modo janela. |
| `Services.shutdown` | `def shutdown(self, timeout: float=5.0) -> None` | Pede a parada do fluxo, espera as threads até o prazo e solta as assinaturas. |
| `Services._stop_flow` | `def _stop_flow(self) -> None` | Registra o encerramento com fluxo ativo e pede a parada dele. |
| `Services._join` | `def _join(self, part: Any, deadline: float) -> None` | Espera a thread de uma parte até o prazo comum. |
| `Services._safely` | `def _safely(self, read: Callable[[], Any]) -> bool` | Lê um valor booleano de uma parte; erro vale como falso. |
| `Services._quiet` | `def _quiet(self, name: str, action: Callable[..., Any], *args: Any) -> None` | Roda um passo do encerramento sem deixar erro subir (o encerramento sempre termina). |

### `storio_archiver.services.importer`

Importação do Bufalos: copia o config.ini, a chave que ele cita e o .env, sem sobrescrever nada.

Arquivo: `src/storio_archiver/services/importer.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `PathsLike` | `class PathsLike(Protocol)` | Os caminhos do app como a importação os enxerga (core.paths.AppPaths atende). |
| `CopyFailed` | `class CopyFailed(Exception)` | Erro de disco ao copiar um arquivo da importação (guarda só o nome do arquivo e o tipo do erro). |
| `CopyFailed.__init__` | `def __init__(self, name: str, cause: Exception) -> None` | Guarda o nome do arquivo que não pôde ser copiado e o erro original. |
| `import_bufalos` | `def import_bufalos(source: Path, paths: PathsLike) -> dict[str, Any]` | Copia a configuração do Bufalos para a pasta de dados; devolve {"code", "copied", "detail"}. |
| `_result` | `def _result(log: Any, code: str, copied: list[str], detail: str) -> dict[str, Any]` | Registra o resultado (só nomes de arquivo, nunca o conteúdo) e monta a resposta. |
| `_source_config` | `def _source_config(source: Path) -> Path \| None` | Acha o config.ini da origem (a pasta do Bufalos ou o próprio arquivo); None se não existir. |
| `_run` | `def _run(origin: Path, paths: PathsLike, copied: list[str], notes: list[str]) -> None` | Copia, nesta ordem, o config.ini, a credencial relativa e o .env; anota em `copied` o que entrou. |
| `_copy_credential` | `def _copy_credential(origin: Path, paths: PathsLike, copied: list[str], notes: list[str]) -> None` | Copia a credencial citada no config.ini quando o caminho é relativo e fica dentro da pasta. |
| `_cited_credential` | `def _cited_credential(flat: dict[str, str]) -> str` | Devolve a credencial citada pelos 4 apelidos, na ordem do legado ("" se nenhum estiver preenchido). |
| `_has_drive` | `def _has_drive(text: str) -> bool` | Diz se o caminho tem unidade ou raiz do Windows (C:\..., \\servidor\...), em qualquer sistema. |
| `_make_dir` | `def _make_dir(folder: Path, name: str) -> None` | Cria a pasta de destino; erro de disco vira CopyFailed com o nome do arquivo que iria para lá. |
| `_copy_new` | `def _copy_new(source: Path, target: Path, name: str) -> bool` | Copia byte a byte só se o destino não existir (criação exclusiva); False = já existia, nada mudou. |
| `_discard` | `def _discard(target: Path) -> None` | Apaga um arquivo que ficou pela metade; se nem isso der, segue (o erro original é o que importa). |

### `storio_archiver.services.log_history`

Leitura do ingest.log para a página Log: registros, filtro por nível, busca e paginação.

Arquivo: `src/storio_archiver/services/log_history.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `LogFilter` | `class LogFilter` | O filtro já conferido: nível exato ("" = todos), busca normalizada e se TRACE aparece. |
| `LogFilter.accepts` | `def accepts(self, level: str, text: str) -> bool` | Diz se um registro (nível e texto inteiro) passa pelo filtro. |
| `fold` | `def fold(text: str) -> str` | Tira acentos e diferença de maiúsculas, para a busca achar "gravacao" em "Gravação". |
| `clean_level` | `def clean_level(level: str, debug: bool) -> str` | Confere o nível pedido: desconhecido (ou TRACE sem debug) vale "todos" (""). |
| `make_filter` | `def make_filter(level: str, query: str, debug: bool) -> LogFilter` | Monta o filtro a partir do que veio da página. |
| `rotated_number` | `def rotated_number(base: str, name: str) -> int \| None` | Devolve o número da cópia girada ("ingest.log.3" -&gt; 3); None se o nome não for uma cópia de `base`. |
| `log_files` | `def log_files(current: Path) -> list[Path]` | Lista o arquivo atual e as cópias giradas que existem, da mais nova para a mais antiga. |
| `records_of` | `def records_of(path: Path) -> Iterator[tuple[str, str]]` | Percorre o arquivo e devolve (nível, texto) por registro; linha de continuação cola na anterior. |
| `matching` | `def matching(path: Path, chosen: LogFilter) -> Iterator[tuple[str, str]]` | Percorre só os registros que passam pelo filtro, na ordem do arquivo. |
| `count_matching` | `def count_matching(path: Path, chosen: LogFilter) -> int` | Conta os registros que passam pelo filtro, sem guardar nenhum. |
| `page_bounds` | `def page_bounds(total: int, page: int, size: int) -> tuple[int, int]` | Devolve (página válida mais próxima, quantidade de páginas); sem registros vale (1, 1). |
| `read_page` | `def read_page(path: Path, chosen: LogFilter, page: int, size: int, redact: Callable[[str], str]) -> dict[str, Any]` | Lê uma página do arquivo, as linhas mais novas primeiro; arquivo ausente ou ilegível vem vazio. |

### `storio_archiver.services.log_service`

Histórico do ingest.log para a página Log e o .zip de suporte (mascarado, sem config.ini nem chave).

Arquivo: `src/storio_archiver/services/log_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `PathsLike` | `class PathsLike(Protocol)` | Os caminhos do app como o serviço de log os enxerga (core.paths.AppPaths atende). |
| `StoreLike` | `class StoreLike(Protocol)` | A configuração viva (config.store.ConfigStore atende). |
| `StoreLike.current` | `def current(self) -> Settings` | Devolve o instantâneo atual da configuração. |
| `ClockLike` | `class ClockLike(Protocol)` | O relógio do app (core.clock.Clock atende). |
| `ClockLike.now` | `def now(self) -> datetime` | Devolve a hora local atual. |
| `RedactorLike` | `class RedactorLike(Protocol)` | O mascarador de segredos (config.redaction.Redactor atende). |
| `RedactorLike.redact` | `def redact(self, text: str) -> str` | Devolve o texto com os segredos mascarados. |
| `LoggingLike` | `class LoggingLike(Protocol)` | O log montado nesta execução (logs.setup.LoggingRuntime atende). |
| `LoggingLike.flush` | `def flush(self, timeout: float=5.0) -> bool` | Espera a fila esvaziar e descarrega os arquivos. |
| `ServiceRuntime` | `class ServiceRuntime(Protocol)` | O runtime do app como o serviço de log o enxerga (app.bootstrap.Runtime atende). |
| `file_view` | `def file_view(index: int, path: Path) -> dict[str, Any]` | Descreve um arquivo de log para a lista da página: só o nome, nunca o caminho. |
| `as_index` | `def as_index(value: object, count: int) -> int` | Confere o índice do arquivo: fora da lista (ou que não é número) vale 0, o arquivo atual. |
| `LogService` | `class LogService` | Lê o histórico do ingest.log em páginas e monta o .zip que a pessoa manda para o suporte. |
| `LogService.__init__` | `def __init__(self, runtime: ServiceRuntime) -> None` | Guarda o runtime; não abre nenhum arquivo. |
| `LogService.files` | `def files(self) -> list[dict[str, Any]]` | Lista o ingest.log (índice 0) e as cópias giradas: [{"index", "name", "size", "modified"}]. |
| `LogService.history` | `def history(self, file_index: int=0, level: str='', query: str='', page: int=1) -> dict[str, Any]` | Devolve uma página de 500 linhas do arquivo escolhido, as mais novas primeiro; nunca levanta. |
| `LogService.full_text` | `def full_text(self, file_index: int=0) -> str` | Devolve o arquivo de log escolhido inteiro, mascarado (o que o botão Copiar log copia). |
| `LogService.support_zip` | `def support_zip(self, origin: str='') -> tuple[str, Path]` | Grava em disco o .zip de suporte (só o último fica) e devolve (nome sugerido, arquivo). |
| `LogService._build_zip` | `def _build_zip(self, origin: str) -> tuple[str, Path]` | Monta o .zip de suporte (chamar com a trava). |

### `storio_archiver.services.log_support`

O .zip de suporte: os três logs (com as cópias giradas), a configuração mascarada e a versão.

Arquivo: `src/storio_archiver/services/log_support.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `zip_name` | `def zip_name(now: datetime) -> str` | Monta o nome do arquivo: storio-archiver-suporte-AAAAMMDD-HHMMSS.zip. |
| `rotated` | `def rotated(base: str, name: str) -> bool` | Diz se `name` é uma cópia girada de `base` ("ingest.log.3"). |
| `family` | `def family(current: Path) -> list[Path]` | Lista um arquivo de log e as cópias giradas dele (só arquivos comuns, com o nome exato). |
| `log_entries` | `def log_entries(ingest_log: Path, logs_dir: Path) -> Iterator[tuple[str, Path]]` | Devolve (nome dentro do zip, arquivo) dos três logs e do falhas.log; nada além deles entra. |
| `clear_old` | `def clear_old(folder: Path) -> None` | Apaga os .zip antigos (e restos de uma exportação interrompida) da pasta de suporte. |
| `add_log` | `def add_log(archive: zipfile.ZipFile, entry: str, path: Path, redact: Redact) -> bool` | Copia um log para dentro do zip linha a linha, mascarando cada uma; arquivo ilegível fica de fora. |
| `config_text` | `def config_text(masked: dict[str, Any], redact: Redact) -> str` | Escreve a configuração mascarada, uma chave por linha, em ordem alfabética. |
| `version_text` | `def version_text(version: str, mode: str) -> str` | Escreve a versão do app, o sistema, o Python e o modo de abertura. |
| `write_zip` | `def write_zip(target: Path, logs: Iterable[tuple[str, Path]], texts: dict[str, str], redact: Redact) -> list[str]` | Grava o zip em disco (primeiro com nome provisório) e devolve os nomes do que entrou. |

### `storio_archiver.services.monitor_service`

Retrato mascarado do rastreador P5 para a página Monitor P5 (porta de gui.py:1137-1306).

Arquivo: `src/storio_archiver/services/monitor_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `StoreLike` | `class StoreLike(Protocol)` | A configuração viva como o monitor a enxerga (config.store.ConfigStore atende). |
| `StoreLike.current` | `def current(self) -> Settings` | Devolve o instantâneo atual da configuração. |
| `TrackerLike` | `class TrackerLike(Protocol)` | O rastreador do P5 como o monitor o enxerga (p5.tracker.P5Tracker atende). |
| `TrackerLike.get_snapshot` | `def get_snapshot(self) -> dict[str, Any]` | Devolve a cópia do estado do rastreador, com as chaves do legado. |
| `RedactorLike` | `class RedactorLike(Protocol)` | O mascarador de segredos (config.redaction.Redactor atende). |
| `RedactorLike.redact` | `def redact(self, text: str) -> str` | Devolve o texto com os segredos mascarados. |
| `ServiceRuntime` | `class ServiceRuntime(Protocol)` | O runtime do app como o monitor o enxerga (app.bootstrap.Runtime atende). |
| `Masker` | `class Masker` | Mascara um texto do rastreador: a senha do awsock e os segredos conhecidos (PEND-52). |
| `Masker.__init__` | `def __init__(self, settings: Settings, redactor: RedactorLike) -> None` | Guarda o usuário e a senha do P5 lidos na hora do retrato e o mascarador do app. |
| `Masker.__call__` | `def __call__(self, text: object) -> str` | Devolve o texto pronto para exibir (None vira texto vazio). |
| `commands_text` | `def commands_text(commands: list[str], when: str) -> str` | Monta a área "últimos comandos" (gui.py:1274-1278); os comandos já chegam mascarados. |
| `output_text` | `def output_text(output: str, when: str) -> str` | Monta a área "última resposta" (gui.py:1281-1285); a resposta já chega mascarada. |
| `history_entry_text` | `def history_entry_text(entry: dict[str, Any], mask: Masker) -> str` | Monta um registro do histórico (gui.py:1290-1299): cabeçalho, até 5 comandos e a régua. |
| `history_text` | `def history_text(history: list[dict[str, Any]], mask: Masker) -> str` | Monta a área "histórico recente" (gui.py:1288-1301), do registro mais novo para o mais antigo. |
| `job_text` | `def job_text(job_id: object, info: dict[str, Any]) -> str` | Monta a linha do job (gui.py:1259, sem o emoji do começo), com os padrões do legado. |
| `activity_text` | `def activity_text(when: str, status: str) -> str` | Monta a linha da última atividade (gui.py:1265-1268). |
| `fingerprint_of` | `def fingerprint_of(*texts: str) -> str` | Resume o conteúdo das três áreas em 12 caracteres hexadecimais (a página redesenha quando muda). |
| `MonitorService` | `class MonitorService` | Entrega o que a página Monitor P5 mostra, sempre mascarado. |
| `MonitorService.__init__` | `def __init__(self, runtime: ServiceRuntime) -> None` | Guarda o runtime; não lê nada nem assina nada. |
| `MonitorService.snapshot` | `def snapshot(self) -> dict[str, Any]` | Devolve o retrato do Monitor P5 com os textos do legado e a impressão do conteúdo. |
| `MonitorService.connection` | `def connection(self) -> dict[str, Any]` | Devolve o resumo da conexão com o P5 que o retrato único do app leva. |

### `storio_archiver.services.runtime`

Formato do que os serviços recebem do app (runtime, fábricas e trava de suspensão), visto por Protocol.

Arquivo: `src/storio_archiver/services/runtime.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ServiceRuntime` | `class ServiceRuntime(Protocol)` | O runtime do app como os serviços o enxergam (app.bootstrap.Runtime atende). |
| `FactoriesLike` | `class FactoriesLike(Protocol)` | As fábricas do app como os serviços as enxergam (app.factories.AppFactories atende). |
| `FactoriesLike.reader_factory` | `def reader_factory(self, settings: Settings) -> SheetClient` | Cria o leitor da planilha com a configuração dada. |
| `FactoriesLike.writer_factory` | `def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> P5Client` | Cria um cliente P5 novo. |
| `FactoriesLike.local_info` | `def local_info(self, path_str: str, dry_run: bool, scan_callback: ScanCallback \| None=None) -> tuple[bool, int, int, str]` | Lê a pasta local: (ok, bytes, arquivos, mensagem). |
| `FactoriesLike.flow_deps` | `def flow_deps(self) -> FlowDeps` | Monta as dependências do fluxo de gravação. |
| `FactoriesLike.scanner` | `def scanner(self, writer: P5Client \| None, dry_run: bool) -> FolderScanner` | Cria a varredura com o cliente P5 dado. |
| `FactoriesLike.non_interactive` | `def non_interactive(self) -> FactoriesLike` | Devolve as mesmas fábricas sem permissão para abrir o OAuth no navegador. |
| `AwakeLike` | `class AwakeLike(Protocol)` | Quem mantém o computador acordado durante o fluxo (core.awake.AwakeGuard atende). |
| `AwakeLike.acquire` | `def acquire(self, reason: str) -> bool` | Pede para o sistema não suspender; devolve False se não conseguiu. |
| `AwakeLike.release` | `def release(self) -> None` | Devolve o pedido feito em acquire. |

### `storio_archiver.services.scan_codes`

Códigos devolvidos pelo serviço de varredura e as duas tabelas de despacho dele (eventos e seletores).

Arquivo: `src/storio_archiver/services/scan_codes.py`

_Sem classes nem funções._

### `storio_archiver.services.scan_ports`

Formato do que o serviço de varredura recebe (runtime, fábricas, aviso da planilha) e as chamadas dele.

Arquivo: `src/storio_archiver/services/scan_ports.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetNoteLike` | `class SheetNoteLike(Protocol)` | Quem guarda o último estado visto da planilha (services.sheet_watch.SheetWatch atende). |
| `SheetNoteLike.note` | `def note(self, read_only: bool, source: str) -> None` | Anota se a última leitura da planilha veio em somente leitura. |
| `RedactorLike` | `class RedactorLike(Protocol)` | O mascarador de segredos (config.redaction.Redactor atende). |
| `RedactorLike.redact` | `def redact(self, text: str) -> str` | Devolve o texto com os segredos mascarados. |
| `ServiceRuntime` | `class ServiceRuntime(Protocol)` | O runtime do app como a varredura o enxerga (app.bootstrap.Runtime atende). |
| `FactoriesLike` | `class FactoriesLike(Protocol)` | As fábricas do app como a varredura as enxerga (app.factories.AppFactories atende). |
| `FactoriesLike.reader_factory` | `def reader_factory(self, settings: Settings) -> Any` | Cria o leitor da planilha com a configuração dada. |
| `FactoriesLike.writer_factory` | `def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> Any` | Cria um cliente P5 novo. |
| `FactoriesLike.scanner` | `def scanner(self, writer: Any, dry_run: bool) -> Any` | Cria a varredura com o cliente P5 dado. |
| `FactoriesLike.non_interactive` | `def non_interactive(self) -> FactoriesLike` | Devolve as mesmas fábricas sem permissão para abrir o OAuth no navegador. |
| `note_sheet` | `def note_sheet(watch: SheetNoteLike \| None, reader: Any) -> None` | Avisa quem acompanha a planilha (PEND-03) depois de uma leitura que devolveu dados; nunca levanta. |
| `read_sheet` | `def read_sheet(factories: FactoriesLike, settings: Settings, watch: SheetNoteLike \| None) -> Any` | Cria o leitor, lê a planilha (gui.py:699-704) e só avisa o estado dela se a leitura trouxe dados. |
| `new_writer` | `def new_writer(factories: FactoriesLike, settings: Settings) -> Any` | Cria o cliente P5 da varredura com dry_run=False, como a tela do legado (gui.py:706-722). |
| `insert_payload` | `def insert_payload(success: Any, count: Any, msg: Any) -> dict[str, Any]` | Monta as três chaves do INSERT_COMPLETE do legado (gui.py:768-770). |
| `mask` | `def mask(redactor: RedactorLike, text: Any) -> Any` | Mascara segredos (ID da planilha, senhas) de um texto que vai para a tela; o que não é texto passa. |
| `masked_event` | `def masked_event(redactor: RedactorLike, event_type: str, data: dict[str, Any]) -> dict[str, Any]` | Devolve o evento com o erro mascarado (SCAN_ERROR); os outros passam sem cópia. |
| `masked_payload` | `def masked_payload(redactor: RedactorLike, payload: dict[str, Any]) -> dict[str, Any]` | Devolve o INSERT_COMPLETE com a mensagem mascarada: ela vai para a tela e para a rede. |
| `log_insert_apply_fail` | `def log_insert_apply_fail(exc: BaseException) -> None` | Registra a falha ao aplicar o resultado da inclusão (a marca é solta mesmo assim). |
| `append_rows` | `def append_rows(pick: Callable[[], FactoriesLike], store: ConfigStore, items: list[dict[str, Any]]) -> dict[str, Any]` | Inclui as linhas na planilha e devolve o INSERT_COMPLETE; exceção vira falha (gui.py:760-770). |

### `storio_archiver.services.scan_service`

Varredura, seleção, ordenação, exportação e inclusão na planilha, com o estado único no servidor.

Arquivo: `src/storio_archiver/services/scan_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ScanService` | `class ScanService` | Dono do estado da varredura: aceita uma operação por vez e publica o retrato a cada mudança. |
| `ScanService.__init__` | `def __init__(self, runtime: ServiceRuntime, factories: FactoriesLike, watch: SheetNoteLike \| None=None) -> None` | Guarda as dependências e nasce ocioso; não cria thread nem assina nada. |
| `ScanService.start` | `def start(self, text_input: str, expand_subdirs: bool, *, origin: str='', interactive: bool=False) -> str` | Inicia uma varredura em outra thread: "started", "empty", "no_config" ou "busy". |
| `ScanService.clear_input` | `def clear_input(self) -> str` | Esvazia o texto guardado do campo de pastas, sem mexer no resultado. |
| `ScanService.toggle` | `def toggle(self, index: int, rev: int) -> str` | Inverte a seleção da linha na posição atual: "ok", "busy", "stale", "empty" ou "invalid". |
| `ScanService.select` | `def select(self, which: str, rev: int \| None=None) -> str` | Aplica um seletor em grupo ("unlogged_p5", "not_in_sheet", "all" ou "none") sobre a lista toda. |
| `ScanService.sort` | `def sort(self, column: str) -> str` | Ordena pela coluna (de novo na mesma inverte): "ok", "busy", "empty" ou "invalid". |
| `ScanService.export_csv` | `def export_csv(self, origin: str='') -> tuple[str, bytes, int] \| None` | Monta o CSV (selecionadas ou todas): (nome, bytes, linhas); None sem resultado (gui.py:774-874). |
| `ScanService.export_tsv` | `def export_tsv(self) -> str \| None` | Devolve o texto tabulado para colar em planilha (selecionadas ou todas); None sem resultado. |
| `ScanService.insert_selected` | `def insert_selected(self, rev: int, *, origin: str='', interactive: bool=False) -> str` | Inclui na planilha as linhas marcadas da lista confirmada (gui.py:743-772), em outra thread. |
| `ScanService.dismiss_notice` | `def dismiss_notice(self) -> str` | Apaga o aviso da última operação (para todos: o estado é do servidor). |
| `ScanService.snapshot` | `def snapshot(self) -> dict[str, Any]` | Devolve o retrato da varredura (sem as linhas). |
| `ScanService.rows` | `def rows(self) -> list[dict[str, Any]]` | Devolve as linhas da tabela para a tela, na ordem atual. |
| `ScanService.columns` | `def columns(self) -> list[dict[str, Any]]` | Devolve as 9 colunas da tabela com título, ordem e seta. |
| `ScanService.is_busy` | `def is_busy(self) -> bool` | Diz se há varredura ou inclusão em curso (a marca, até a thread soltar). |
| `ScanService.join` | `def join(self, timeout: float \| None=None) -> bool` | Espera a thread da última operação; True se ela terminou (ou se nunca houve uma). |
| `ScanService._refusal` | `def _refusal(self, rev: int \| None) -> str` | Devolve por que a tabela não pode mudar agora ("" se pode). Chamado com a trava presa. |
| `ScanService._accept` | `def _accept(self) -> str` | Soma a revisão depois de uma mudança de seleção ou ordem. Chamado com a trava presa. |
| `ScanService._publish_if_ok` | `def _publish_if_ok(self, code: str, event: str) -> str` | Publica o retrato quando a mudança foi aceita e devolve o próprio código. |
| `ScanService._publish` | `def _publish(self, event: str, *, always: bool=False, insert: dict[str, Any] \| None=None) -> None` | Publica SCAN com o retrato de agora, em ordem; sem mudança no retrato, só publica se `always`. |
| `ScanService._launch` | `def _launch(self, name: str, target: Callable[..., None], args: tuple[Any, ...]) -> None` | Cria e inicia a thread da operação (daemon); só guarda para o join a que começou de fato. |
| `ScanService._made` | `def _made(self, interactive: bool) -> FactoriesLike` | Devolve as fábricas da operação: sem `interactive`, as que nunca abrem o OAuth. |
| `ScanService._run_scan` | `def _run_scan(self, text_input: str, expand_subdirs: bool, origin: str, interactive: bool) -> None` | Corpo da thread da varredura: roda, trata o que escapar e sempre solta a marca. |
| `ScanService._scan` | `def _scan(self, text_input: str, expand_subdirs: bool, interactive: bool) -> None` | Chama `run_scan` como a tela do legado (gui.py:697-738), com as fábricas do app. |
| `ScanService._on_event` | `def _on_event(self, event_type: str, data: dict[str, Any]) -> None` | Aplica um evento da varredura ao estado e publica o retrato (roda na thread da varredura). |
| `ScanService._scan_crashed` | `def _scan_crashed(self, exc: BaseException) -> None` | Transforma uma exceção que escapou da varredura em fase de erro, aviso e log ERROR. |
| `ScanService._end_scan` | `def _end_scan(self) -> None` | Solta a marca da varredura e publica o SCAN_ENDED (sempre, já com busy falso). |
| `ScanService._run_insert` | `def _run_insert(self, items: list[Record], origin: str, interactive: bool) -> None` | Corpo da thread da inclusão: inclui, e sempre fecha com o INSERT_COMPLETE. |
| `ScanService._finish_insert` | `def _finish_insert(self, payload: dict[str, Any]) -> None` | Aplica o resultado da inclusão, solta a marca e publica o INSERT_COMPLETE (sempre). |

### `storio_archiver.services.scan_state`

Estado da varredura no servidor, o retrato dele e as mudanças que cada evento faz (gui.py:1078-1135).

Arquivo: `src/storio_archiver/services/scan_state.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ScanState` | `class ScanState` | Tudo o que a página Varredura mostra: fase, progresso, linhas, ordem e o aviso da última operação. |
| `is_unproven` | `def is_unproven(record: Record) -> bool` | Diz se a linha consta como arquivada no P5 sem fita nem data (PEND-01: o P5 só devolveu um ID). |
| `selected_records` | `def selected_records(records: list[Record]) -> list[Record]` | Devolve os registros marcados (os mesmos objetos da lista), na ordem atual. |
| `scan_to_dict` | `def scan_to_dict(state: ScanState) -> dict[str, Any]` | Devolve o retrato da varredura, pronto para JSON e sem as linhas da tabela. |
| `row_view` | `def row_view(index: int, record: Record) -> dict[str, Any]` | Devolve a linha da tabela para a tela: índice, seleção, as 8 células de texto, a classe e o PEND-01. |
| `column_sort` | `def column_sort(state: ScanState, key: str) -> str` | Devolve como a coluna está ordenada: "", "ascending" ou "descending". |
| `column_views` | `def column_views(state: ScanState) -> list[dict[str, Any]]` | Devolve as 9 colunas da tabela, na ordem da tela do legado, com título, ordem e seta. |
| `make_notice` | `def make_notice(level: str, title: str, text: str) -> dict[str, Any]` | Monta o aviso da última operação (o "diálogo" do legado). |
| `apply_scan_started` | `def apply_scan_started(state: ScanState, text_input: str, expand_subdirs: bool) -> None` | Prepara o estado para uma varredura aceita: zera a tabela e guarda o que veio (gui.py:685-696). |
| `apply_progress` | `def apply_progress(state: ScanState, data: dict[str, Any]) -> None` | Aplica o SCAN_PROGRESS: a barra e a frase de andamento (gui.py:1078-1082). |
| `apply_complete` | `def apply_complete(state: ScanState, data: dict[str, Any]) -> None` | Aplica o SCAN_COMPLETE: guarda os registros, mostra o resumo e zera a ordem (gui.py:1084-1102). |
| `apply_error` | `def apply_error(state: ScanState, data: dict[str, Any]) -> None` | Aplica o SCAN_ERROR: a frase e o aviso de erro com os textos do legado (gui.py:1104-1108). |
| `apply_scan_ended` | `def apply_scan_ended(state: ScanState) -> None` | Solta a marca no fim da thread da varredura; fase que ficou em "scanning" volta para ociosa. |
| `apply_insert_started` | `def apply_insert_started(state: ScanState, count: int) -> None` | Prepara o estado para uma inclusão aceita (gui.py:757-758). |
| `apply_insert_result` | `def apply_insert_result(state: ScanState, payload: dict[str, Any]) -> None` | Aplica o resultado da inclusão: aviso, frase e atualização otimista da tabela (gui.py:1111-1135). |
| `apply_insert_ended` | `def apply_insert_ended(state: ScanState) -> None` | Fecha a inclusão: solta a marca e soma a revisão (a tabela pode ter mudado). |

### `storio_archiver.services.schedule_service`

Agendador pela tela: programar a gravação ao ligar, confirmar ao desligar e publicar a frase de estado.

Arquivo: `src/storio_archiver/services/schedule_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ScheduleRequest` | `class ScheduleRequest` | O que o formulário do agendador mandou: caixa, horários, a escolha e as confirmações. |
| `worst_code` | `def worst_code(*codes: str) -> str` | Escolhe, entre os códigos de duas gravações, o que a pessoa precisa saber primeiro. |
| `ScheduleService` | `class ScheduleService` | Liga o formulário do agendador ao fluxo: arma, cancela e segue, sempre com confirmação na tela. |
| `ScheduleService.__init__` | `def __init__(self, runtime: ServiceRuntime, archive: Any, settings: Any, watch: Any) -> None` | Guarda as dependências; não assina nada (isso é no attach). |
| `ScheduleService.status` | `def status(self) -> dict[str, Any]` | Devolve o retrato do agendador calculado agora. |
| `ScheduleService.attach` | `def attach(self) -> None` | Assina o barramento: cada FLOW ou SETTINGS recalcula e publica SCHEDULE se mudou. |
| `ScheduleService.detach` | `def detach(self) -> None` | Cancela a assinatura; pode ser chamado mais de uma vez. |
| `ScheduleService._on_event` | `def _on_event(self, event: Event) -> None` | Ouvinte do barramento: só os eventos de fluxo e de configuração interessam. |
| `ScheduleService.save` | `def save(self, request: ScheduleRequest) -> str` | Salva o formulário do agendador e, conforme o caso, pede confirmação, arma, cancela ou segue. |
| `ScheduleService._arm_choice` | `def _arm_choice(self, request: ScheduleRequest) -> str` | Ligado e nada rodando: programar (com confirmação), só salvar, ou perguntar. |
| `ScheduleService.arm` | `def arm(self, request: ScheduleRequest) -> str` | Inicia o fluxo real em modo agendador (como o início automático, mas pela tela) e registra. |
| `ScheduleService._disable_choice` | `def _disable_choice(self, request: ScheduleRequest) -> str` | Desligar com gravação programada esperando: cancelar a programação ou gravar agora (confirmado). |
| `ScheduleService.stop` | `def stop(self, origin: str='') -> str` | Parar pela tela: durante a espera do agendador, vira "cancelar a programação". |
| `ScheduleService._persist` | `def _persist(self, request: ScheduleRequest) -> str` | Grava a caixa (com a linha [CONFIG] do legado, se mudou) e a janela de uma vez. |
| `ScheduleService._log` | `def _log(self, level: str, message: str, request: ScheduleRequest, code: str) -> None` | Registra a decisão com a origem, a janela e a hora do pedido. |

### `storio_archiver.services.schedule_status`

Frase de estado do agendador: função pura sobre fluxo, configuração e hora (a regra da janela do fluxo).

Arquivo: `src/storio_archiver/services/schedule_status.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `duration_text` | `def duration_text(minutes: int) -> str` | Escreve uma duração em horas e minutos: "5 h 12 min", "5 h" ou "12 min" (mínimo 1 min). |
| `parse_clock` | `def parse_clock(text: str) -> dt_time \| None` | Lê HH:MM como o agendador do fluxo; texto torto devolve None. |
| `minutes_until` | `def minutes_until(now: datetime, target: dt_time) -> tuple[int, bool]` | Minutos (arredondados para cima) até a próxima vez que o relógio marca `target`, e se é amanhã. |
| `window_segments` | `def window_segments(start: dt_time \| None, end: dt_time \| None) -> list[list[int]]` | Trechos [início, largura] da janela em minutos do dia (dois quando cruza a meia-noite). |
| `window_text` | `def window_text(start: dt_time \| None, end: dt_time \| None) -> str` | Duração da janela: "9 h, passa da meia-noite", "8 h, no mesmo dia" ou o dia todo. |
| `inside_window` | `def inside_window(start: dt_time \| None, end: dt_time \| None, now: datetime) -> tuple[bool, str]` | Aplica a mesma regra do fluxo (archive.schedule.window_rule); horário torto libera, como no legado. |
| `_off_state` | `def _off_state(flow: dict[str, Any]) -> str` | Agendador desligado: com fluxo rodando, a fila segue sem esperar horário. |
| `_running_state` | `def _running_state(flow: dict[str, Any], inside: bool) -> str` | Agendador ligado com fluxo: programado, gravando, terminando o item, vigiando ou parando. |
| `pick_state` | `def pick_state(flow: dict[str, Any], enabled: bool, inside: bool) -> str` | Escolhe o estado do agendador a partir do fluxo, da caixa e de estar dentro da janela. |
| `phrase` | `def phrase(state: str, rule: str, start_text: str, end_text: str, now: datetime) -> tuple[str, str, int]` | Monta a frase do estado e devolve (frase, dia do próximo início, minutos que faltam). |
| `button_of` | `def button_of(state: str, inside: bool) -> str` | Rótulo do botão principal: Programar (fora do horário), Iniciar dentro do horário ou o comum. |
| `schedule_status` | `def schedule_status(flow: dict[str, Any], settings: dict[str, Any], now: datetime) -> dict[str, Any]` | Retrato do agendador para a tela: estado, frase, botão, resumo da barra e a linha do tempo. |

### `storio_archiver.services.settings_log_revert`

Nível do log que volta ao padrão sozinho: o prazo de cada destino e a assinatura do TICK.

Arquivo: `src/storio_archiver/services/settings_log_revert.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `default_level` | `def default_level(settings: Settings, destination: str) -> str` | Devolve o nível padrão do destino: o do config.ini ou, sem chave, o padrão de logs/setup.py. |
| `LogRevert` | `class LogRevert` | Guarda o prazo de cada destino que vai voltar ao padrão; não lê nem grava nada fora dele. |
| `LogRevert.__init__` | `def __init__(self, clock: ClockLike) -> None` | Começa sem prazo nenhum. |
| `LogRevert.schedule` | `def schedule(self, destination: str, default: str, minutes: int) -> None` | Marca a volta do destino ao nível `default` daqui a `minutes` minutos. |
| `LogRevert.cancel` | `def cancel(self, destination: str) -> None` | Esquece o prazo do destino (se houver). |
| `LogRevert.due` | `def due(self, now: datetime) -> list[tuple[str, str]]` | Tira e devolve os destinos vencidos, com o nível padrão de cada um. |
| `LogRevert.snapshot` | `def snapshot(self) -> dict[str, str]` | Devolve {destino: hora ISO do prazo}. |
| `LogReverter` | `class LogReverter` | Liga o LogRevert ao barramento: a cada TICK, volta os destinos vencidos e publica. |
| `LogReverter.__init__` | `def __init__(self, runtime: ServiceRuntime, publish: Callable[[], None]) -> None` | Guarda o runtime e como publicar o retrato; não assina nada ainda. |
| `LogReverter.attach` | `def attach(self) -> None` | Assina o barramento (uma vez). |
| `LogReverter.detach` | `def detach(self) -> None` | Solta a assinatura do barramento; pode ser chamado mais de uma vez. |
| `LogReverter._on_event` | `def _on_event(self, event: Any) -> None` | Assinante do barramento: só o TICK interessa. |
| `LogReverter.follow` | `def follow(self, destination: str, code: str, minutes: int, settings: Settings) -> str` | Depois de trocar o nível: marca ou esquece o prazo de volta e devolve o mesmo código. |
| `LogReverter.reset` | `def reset(self, destination: str, settings: Settings, origin: str='') -> str` | Volta agora o destino ao padrão: saved, unchanged ou invalid (destino desconhecido). |
| `LogReverter.revert_due` | `def revert_due(self) -> int` | Volta ao padrão cada destino vencido, registra e publica; devolve quantos voltaram. |

### `storio_archiver.services.settings_network`

O que as configurações sabem da rede: endereços desta máquina e o certificado do HTTPS guardado.

Arquivo: `src/storio_archiver/services/settings_network.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `PathsLike` | `class PathsLike(Protocol)` | Os caminhos do app como este módulo os enxerga (core.paths.AppPaths atende). |
| `ClockLike` | `class ClockLike(Protocol)` | O relógio do app (core.clock.Clock atende). |
| `ClockLike.now` | `def now(self) -> datetime` | Devolve a hora local atual. |
| `NetworkView` | `class NetworkView` | Guarda o último valor visto dos endereços e do certificado (o retrato nunca consulta o sistema). |
| `NetworkView.__init__` | `def __init__(self, paths: PathsLike, clock: ClockLike, addresses: Callable[[], list[str]]) -> None` | Começa sem endereço e sem certificado; nada é consultado aqui. |
| `NetworkView.refresh` | `def refresh(self) -> None` | Recalcula os endereços da rede local e relê o certificado guardado, sem gerar; nunca levanta. |
| `NetworkView.ensure` | `def ensure(self) -> bool` | Garante o certificado (gera se preciso; pode levantar) e diz se ele mudou desde a última vez. |

### `storio_archiver.services.settings_service`

Configurações pela tela: chaves vivas, rede, senha (só o hash), HTTPS, níveis de log e importação.

Arquivo: `src/storio_archiver/services/settings_service.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SettingsService` | `class SettingsService` | Muda a configuração pela tela e entrega o retrato dela; quem confere o papel é a rota. |
| `SettingsService.__init__` | `def __init__(self, runtime: ServiceRuntime, *, opener: Callable[[Path], None] \| None=None, addresses: Callable[[], list[str]] \| None=None) -> None` | Guarda o runtime e os pontos de troca dos testes; não assina nem lê nada. |
| `SettingsService.snapshot` | `def snapshot(self) -> dict[str, Any]` | Devolve o retrato das configurações (sem caminho de arquivo, hash nem texto de exceção). |
| `SettingsService.attach` | `def attach(self) -> None` | Assina o ConfigStore e o barramento (uma vez) e calcula os endereços e o certificado. |
| `SettingsService.detach` | `def detach(self) -> None` | Cancela as assinaturas do ConfigStore e do barramento; pode ser chamado mais de uma vez. |
| `SettingsService.publish` | `def publish(self) -> None` | Publica "SETTINGS" agora, com o retrato inteiro; nunca levanta. |
| `SettingsService._on_change` | `def _on_change(self, before: Settings, after: Settings) -> None` | Assinante do ConfigStore: toda mudança publica o retrato novo. |
| `SettingsService._current` | `def _current(self) -> Settings` | Devolve o instantâneo atual da configuração. |
| `SettingsService._written` | `def _written(self) -> str` | Diz como terminou a última gravação: "saved" ou "write_failed" (valeu só na memória). |
| `SettingsService._put` | `def _put(self, section: str, values: dict[str, str], origin: str) -> str` | Grava chaves novas (o nome da chave é o do campo de Settings) só se algum valor mudou. |
| `SettingsService._flip` | `def _flip(self, field: str, enabled: bool, apply: Callable[[bool], Settings]) -> tuple[str, Settings]` | Troca um sim/não vivo se ele mudou; devolve o código e a configuração como ficou. |
| `SettingsService.set_processar_logado` | `def set_processar_logado(self, enabled: bool, origin: str='') -> str` | Liga ou desliga "Processar Logado" na hora, com a linha [CONFIG] do legado (gui.py:884-888). |
| `SettingsService.set_scheduler_enabled` | `def set_scheduler_enabled(self, enabled: bool, origin: str='') -> str` | Liga ou desliga o agendador na hora, com a linha [CONFIG] do legado (gui.py:890-894). |
| `SettingsService.save_scheduler` | `def save_scheduler(self, enabled: bool, start: str, end: str, origin: str='') -> str` | Salva a janela do agendador (gui.py:899-907); horário vazio ou fora de HH:MM não grava nada. |
| `SettingsService.save_times_on_start` | `def save_times_on_start(self, enabled: bool, start: str, end: str) -> str` | Salva os campos de horário ao iniciar (gui.py:925-928), sem as linhas [CONFIG]; vazio é pulado. |
| `SettingsService._save_times` | `def _save_times(self, enabled: bool, start: str, end: str) -> tuple[str, tuple[str, str]]` | Confere e grava agendador e janela de uma vez; devolve o código e os horários limpos. |
| `SettingsService.set_debug` | `def set_debug(self, enabled: bool, origin: str='') -> str` | Liga ou desliga o modo debug na hora (grava em [General] debug). |
| `SettingsService.set_language` | `def set_language(self, language: str, origin: str='') -> str` | Troca o idioma padrão da interface ("pt-BR" ou "en-US"). |
| `SettingsService.set_ui_scale` | `def set_ui_scale(self, scale: int, origin: str='') -> str` | Troca o tamanho da interface (90, 100, 115, 130 ou 150). |
| `SettingsService.set_lan` | `def set_lan(self, access: bool, allow_control: bool, origin: str='') -> str` | Liga ou desliga o acesso e o controle pela rede; ligar o acesso sem senha criada é recusado. |
| `SettingsService.set_password_hash` | `def set_password_hash(self, hashed: str, origin: str='') -> str` | Guarda o hash da senha de rede (a senha em claro nunca chega aqui); formato estranho é recusado. |
| `SettingsService.clear_password` | `def clear_password(self, origin: str='') -> str` | Apaga a senha de rede (ninguém mais entra pela rede); não mexe em mais nada. |
| `SettingsService.set_https` | `def set_https(self, enabled: bool, origin: str='') -> str` | Liga ou desliga o HTTPS da rede (vale na próxima abertura). |
| `SettingsService.set_log_level` | `def set_log_level(self, destination: str, level: str, persist: bool=False, origin: str='', revert_minutes: int=0) -> str` | Troca o nível de um destino do log; guarda no config.ini ou volta ao padrão no prazo, se pedido. |
| `SettingsService.reset_log_level` | `def reset_log_level(self, destination: str, origin: str='') -> str` | Volta agora o destino ao nível padrão (o do config.ini); devolve saved, unchanged ou invalid. |
| `SettingsService._apply_level` | `def _apply_level(self, destination: str, level: str, persist: bool, origin: str) -> str` | Troca na hora o nível de um destino do log e, se pedido, guarda no config.ini. |
| `SettingsService.open_data_folder` | `def open_data_folder(self, origin: str='') -> str` | Abre a pasta de dados no gerenciador de arquivos; devolve "ok" ou "invalid" (não abriu). |
| `SettingsService.import_from_bufalos` | `def import_from_bufalos(self, source: str, origin: str='') -> dict[str, Any]` | Importa a configuração do Bufalos (nunca sobrescreve) e relê o config.ini se ele entrou. |
| `SettingsService.tls_files` | `def tls_files(self) -> TlsFiles \| None` | Devolve o certificado do HTTPS (gera se preciso); None com HTTPS ou rede desligados ou em falha. |

### `storio_archiver.services.settings_support`

Apoio das configurações: formato do runtime, conferência de valores, retrato e abertura de pasta.

Arquivo: `src/storio_archiver/services/settings_support.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `PathsLike` | `class PathsLike(Protocol)` | Os caminhos do app como as configurações os enxergam (core.paths.AppPaths atende). |
| `ClockLike` | `class ClockLike(Protocol)` | O relógio do app (core.clock.Clock atende). |
| `ClockLike.now` | `def now(self) -> datetime` | Devolve a hora local atual. |
| `LoggingLike` | `class LoggingLike(Protocol)` | O log montado nesta execução (logs.setup.LoggingRuntime atende). |
| `LoggingLike.set_level` | `def set_level(self, destination: str, level: str) -> None` | Troca na hora o nível de um destino. |
| `LoggingLike.levels` | `def levels(self) -> dict[str, str]` | Devolve o nível atual de cada destino ligado. |
| `ServiceRuntime` | `class ServiceRuntime(Protocol)` | O runtime do app como as configurações o enxergam (app.bootstrap.Runtime atende). |
| `clean_times` | `def clean_times(start: str, end: str) -> tuple[str, str] \| None` | Confere os dois horários (HH:MM, sem espaços nas pontas); um vazio ou fora do formato dá None. |
| `valid_language` | `def valid_language(language: str) -> bool` | Diz se o idioma é um dos dois aceitos ("pt-BR" ou "en-US"). |
| `valid_scale` | `def valid_scale(scale: object) -> bool` | Diz se o tamanho da interface é um dos cinco aceitos (número inteiro de verdade). |
| `valid_hash` | `def valid_hash(hashed: object) -> bool` | Confere o formato do hash da senha: "scrypt$n$r$p$salt$hash", números e hexadecimais. |
| `clean_level` | `def clean_level(level: object, debug: bool) -> str` | Devolve o nível em maiúsculas se ele é aceito ("" se não for; TRACE só com o debug ligado). |
| `level_key` | `def level_key(destination: str) -> str` | Devolve a chave do config.ini que guarda o nível do destino ("" para a tela, que não tem). |
| `stored_text` | `def stored_text(settings: Settings, key: str) -> str` | Devolve o valor atual de uma chave nova como ele é gravado no config.ini (sim/não em minúsculas). |
| `base_snapshot` | `def base_snapshot(settings: Settings, portable: bool) -> dict[str, Any]` | Monta a parte do retrato que vem só da configuração (sem caminho, sem hash e sem texto de erro). |
| `clean_source` | `def clean_source(source: object) -> str` | Limpa o caminho digitado na importação: sem espaços nem aspas nas pontas. |
| `open_folder` | `def open_folder(path: Path) -> None` | Abre a pasta no gerenciador de arquivos do sistema (Windows, Mac ou xdg-open). |

### `storio_archiver.services.settings_texts`

Textos herdados de gui.py que as configurações e o Monitor P5 mostram e registram.

Arquivo: `src/storio_archiver/services/settings_texts.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SshSettingsLike` | `class SshSettingsLike(Protocol)` | O que o texto da conexão SSH lê da configuração (config.model.Settings atende). |
| `ssh_text` | `def ssh_text(settings: SshSettingsLike) -> str` | Devolve o texto da conexão SSH como o cartão do legado (gui.py:219). |
| `processar_logado_note` | `def processar_logado_note(enabled: bool) -> str` | Monta a linha [CONFIG] do "Processar Logado" (gui.py:884-888). |
| `scheduler_toggle_note` | `def scheduler_toggle_note(enabled: bool, start: str, end: str) -> str` | Monta a linha [CONFIG] de ligar ou desligar o agendador (gui.py:890-894). |
| `scheduler_saved_note` | `def scheduler_saved_note(enabled: bool, start: str, end: str) -> str` | Monta a linha [CONFIG] de salvar o horário do agendador (gui.py:899-905). |

### `storio_archiver.services.sheet_watch`

PEND-03: guarda se a última leitura da planilha veio em somente leitura e avisa quando isso muda.

Arquivo: `src/storio_archiver/services/sheet_watch.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetWatch` | `class SheetWatch` | Último valor visto de "planilha em somente leitura" nesta abertura do app. |
| `SheetWatch.__init__` | `def __init__(self, clock: Clock) -> None` | Começa sem nenhuma leitura conhecida. |
| `SheetWatch.set_listener` | `def set_listener(self, on_change: Callable[[], None]) -> None` | Guarda quem é avisado quando o valor muda. |
| `SheetWatch.note` | `def note(self, read_only: bool, source: str) -> None` | Anota o resultado de uma leitura que devolveu dados; avisa o ouvinte só se o valor mudou. |
| `SheetWatch.read_only` | `def read_only(self) -> bool \| None` | Devolve o último valor visto; None enquanto nenhuma leitura foi feita. |
| `SheetWatch.snapshot` | `def snapshot(self) -> dict[str, Any]` | Devolve o retrato: {"read_only", "source", "seen_at"}. |

### `storio_archiver.services.state`

Estado do fluxo de gravação: um instantâneo imutável, trocado por inteiro a cada evento.

Arquivo: `src/storio_archiver/services/state.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `FlowState` | `class FlowState` | Tudo o que a tela mostra do fluxo; os textos são os da tela do legado (gui.py). |
| `begin_run` | `def begin_run(state: FlowState, mode: str, mode_label: str, auto: bool, now: datetime) -> FlowState` | Marca o início aceito e zera contadores e rótulos, como a tela do legado (gui.py:921-942). |
| `reduce_flow` | `def reduce_flow(state: FlowState, event_type: str, data: dict[str, Any], *, processar_logado: bool, now: datetime) -> FlowState` | Aplica um evento do fluxo ao estado (função pura); evento estranho ou payload ruim não muda nada. |
| `end_run` | `def end_run(state: FlowState) -> FlowState` | A thread do fluxo terminou: solta a marca e deixa a fase em ocioso. |
| `flow_to_dict` | `def flow_to_dict(state: FlowState) -> dict[str, Any]` | Devolve o retrato do fluxo pronto para JSON: os campos do estado e a chave `busy` (a marca). |

### `storio_archiver.services.text_codes`

Códigos e parâmetros dos textos de estado, tirados do próprio texto em português (módulo puro).

Arquivo: `src/storio_archiver/services/text_codes.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `_codes` | `def _codes(prefix: str) -> tuple[str, ...]` | Devolve os códigos que começam com o prefixo, na ordem de TEMPLATES. |
| `_pattern` | `def _pattern(template: str) -> re.Pattern[str]` | Converte um modelo em regex: cada {nome} vira um grupo (o repetido casa igual) e o resto é literal. |
| `_match_one` | `def _match_one(codes: tuple[str, ...], text: str) -> Segment \| None` | Devolve o primeiro código cujo modelo casa com o texto inteiro. |
| `match` | `def match(field: str, text: str) -> list[Segment]` | Devolve os segmentos (código, parâmetros) do texto; lista vazia se nenhum modelo casa. |
| `render_pt` | `def render_pt(segments: list[Segment]) -> str` | Junta os modelos em português preenchidos com os parâmetros, um por linha. |
| `read_path` | `def read_path(value: Any, path: str) -> Any` | Lê "result.title" dentro de um dicionário; caminho que não existe devolve None. |
| `describe` | `def describe(part: str, value: dict[str, Any]) -> dict[str, list[list[Any]]]` | Devolve, para cada campo da parte que casa com um modelo, a lista de [código, parâmetros]. |
| `table_headings` | `def table_headings() -> tuple[str, ...]` | Devolve os títulos das colunas da varredura que a tela traduz (todos menos o "Sel"). |

### `storio_archiver.services.tls`

Certificado local do HTTPS: autoassinado, chave EC P-256, guardado em &lt;pasta de dados&gt;/tls/.

Arquivo: `src/storio_archiver/services/tls.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `PathsLike` | `class PathsLike(Protocol)` | Os caminhos do app como este módulo os enxerga (core.paths.AppPaths atende). |
| `TlsFiles` | `class TlsFiles` | Os dois arquivos do HTTPS e o que a tela mostra do certificado. |
| `tls_dir` | `def tls_dir(paths: PathsLike) -> Path` | Devolve a pasta do certificado: &lt;pasta de dados&gt;/tls. |
| `local_addresses` | `def local_addresses() -> list[str]` | Lista os IPv4 desta máquina que não são loopback ([] se não achar); nunca levanta. |
| `_route_address` | `def _route_address() -> list[str]` | Descobre o IP da interface de saída (soquete UDP sem enviar nenhum pacote). |
| `_host_addresses` | `def _host_addresses() -> list[str]` | Pergunta ao sistema os IPv4 do nome desta máquina. |
| `_usable_ipv4` | `def _usable_ipv4(text: str) -> bool` | Diz se o texto é um IPv4 que serve para outra máquina chegar aqui. |
| `local_names` | `def local_names(hostname: str, addresses: Iterable[str]) -> list[str]` | Monta os nomes do certificado: localhost, 127.0.0.1, ::1, o nome da máquina e os IPs, sem repetir. |
| `ensure_certificate` | `def ensure_certificate(folder: Path, names: Iterable[str], now: datetime) -> TlsFiles` | Devolve o certificado da pasta; gera outro se faltar, se vencer em 30 dias ou se os nomes mudaram. |
| `peek_certificate` | `def peek_certificate(folder: Path, now: datetime) -> TlsFiles \| None` | Lê o certificado que já existe, sem gerar nada; None se faltar, não abrir ou não estiver válido. |
| `_as_utc` | `def _as_utc(now: datetime) -> datetime` | Converte a hora do relógio do app (local, sem fuso) para UTC. |
| `_normalize` | `def _normalize(names: Iterable[str]) -> list[str]` | Deixa só os nomes que cabem em um certificado (IP ou nome ASCII), em minúsculas e sem repetir. |
| `_is_ip` | `def _is_ip(text: str) -> bool` | Diz se o texto é um endereço IP (v4 ou v6). |
| `_load` | `def _load(certfile: Path, keyfile: Path) -> Any` | Lê o certificado guardado; None se faltar arquivo, se não abrir ou se a chave não for a dele. |
| `_still_good` | `def _still_good(certificate: Any, wanted: list[str], moment: datetime) -> bool` | Diz se o certificado ainda serve: já vale, não vence em 30 dias e tem exatamente os nomes pedidos. |
| `_names_of` | `def _names_of(certificate: Any) -> list[str]` | Lê os nomes alternativos do certificado como texto. |
| `_generate` | `def _generate(folder: Path, wanted: list[str], moment: datetime) -> Any` | Cria a chave e o certificado novos e grava os dois (a chave só com permissão do usuário). |
| `_build` | `def _build(key: Any, wanted: list[str], moment: datetime) -> Any` | Monta o certificado autoassinado com os nomes alternativos e a validade de 825 dias. |
| `_write_private` | `def _write_private(path: Path, data: bytes) -> None` | Grava a chave privada em arquivo que já nasce só do usuário e o põe no lugar de uma vez. |
| `_replace` | `def _replace(path: Path, data: bytes, mode: int) -> None` | Grava em um arquivo temporário vizinho (criado já com a permissão) e troca pelo definitivo. |
| `_restrict` | `def _restrict(path: Path, mode: int) -> None` | Aperta a permissão do arquivo ou da pasta (onde o sistema não tem chmod de verdade, segue). |
| `_files` | `def _files(certfile: Path, keyfile: Path, certificate: Any) -> TlsFiles` | Monta a resposta com a impressão digital SHA-256 ("AA:BB:...") e o vencimento (UTC). |

### `storio_archiver.sheets`

Planilha Google do Storio-Archiver: a fila de trabalho, lida e gravada como no legado.

Arquivo: `src/storio_archiver/sheets/__init__.py`

_Sem classes nem funções._

### `storio_archiver.sheets.auth`

Autenticação no Google Sheets, nas 3 vias do legado: conta de serviço, OAuth com arquivo e navegador.

Arquivo: `src/storio_archiver/sheets/auth.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `authenticate` | `def authenticate(state: SheetState) -> bool` | Autentica pela primeira via que funcionar e abre a aba; devolve False em qualquer falha. |
| `from_credentials_file` | `def from_credentials_file(state: SheetState, creds_file: str, scopes: list[str]) -> None` | Tenta a conta de serviço; se ela falhar, tenta o OAuth com o mesmo arquivo (1ª e 2ª vias). |
| `masked_email` | `def masked_email(state: SheetState, creds: Any) -> str` | Devolve o e-mail da conta de serviço já mascarado ("N/A" quando a credencial não informa). |
| `interactive_oauth` | `def interactive_oauth(state: SheetState, creds_file: str \| None, scopes: list[str]) -> bool` | Abre o OAuth pelo navegador (3ª via); devolve False sem tentar quando o modo não permite. |
| `open_sheet` | `def open_sheet(state: SheetState) -> None` | Abre a planilha pelo ID e a aba pelo nome; a aba só é guardada quando as duas chamadas dão certo. |
| `log_route` | `def log_route(state: SheetState, route: str) -> None` | Registra qual via de autenticação funcionou (DEBUG, SHEETS-AUTH-ROUTE). |

### `storio_archiver.sheets.autolog`

Inclusão de pastas com status "AutoLogagem": acha a primeira linha livre e grava as colunas A a H.

Arquivo: `src/storio_archiver/sheets/autolog.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `find_next_available_row` | `def find_next_available_row(state: SheetState) -> int` | Devolve a primeira linha (a partir da 2) com as colunas A e B vazias; sem aba, devolve 2. |
| `log_default_row` | `def log_default_row(state: SheetState, reason: str) -> None` | Registra por que a linha 2 foi devolvida sem procurar (DEBUG, SHEETS-NEXT-ROW-DEFAULT). |
| `first_free_row` | `def first_free_row(state: SheetState, all_rows: Any) -> int` | Percorre as linhas de dados e devolve a primeira livre no meio; se não houver, a seguinte à última. |
| `last_row_by_column_a` | `def last_row_by_column_a(state: SheetState) -> int` | Reserva da busca: conta a coluna A e devolve a linha seguinte; se isso também falhar, devolve 2. |
| `append_autologagem_rows` | `def append_autologagem_rows(state: SheetState, items: list) -> tuple[bool, int, str]` | Grava os itens a partir da primeira linha livre; devolve (sucesso, quantidade, mensagem). |
| `build_rows` | `def build_rows(state: SheetState, items: list, data_hoje: str) -> list[list[Any]]` | Monta uma linha A..H por item: caminho, "AutoLogagem", Job ID vazio, data, tamanho e 3 vazias. |
| `size_text` | `def size_text(item: Any) -> tuple[str, str]` | Devolve (tamanho em texto, origem): size_bytes; se "" ou None, size_gb; valor falso (0) vira "". |
| `write_rows` | `def write_rows(state: SheetState, rows_to_insert: list[list[Any]], data_hoje: str) -> tuple[bool, int, str]` | Acha a linha inicial, aumenta o grid se preciso e grava tudo em uma chamada (USER_ENTERED). |
| `grow_grid_if_needed` | `def grow_grid_if_needed(state: SheetState, end_row: int) -> None` | Chama add_rows só se a última linha passa do grid (row_count lido 1 ou 3 vezes, como no legado). |

### `storio_archiver.sheets.calls`

Chamada externa instrumentada: cada uso do gspread, das credenciais ou do CSV vai ao log em DEBUG.

Arquivo: `src/storio_archiver/sheets/calls.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `api_call` | `def api_call(state: SheetState, method: str, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any` | Executa `func(*args, **kwargs)` sem mudar nada e registra método, argumentos, duração e resultado. |
| `elapsed_ms` | `def elapsed_ms(started: float) -> float` | Devolve os milissegundos passados desde `started` (perf_counter). |
| `log_success` | `def log_success(state: SheetState, method: str, args: tuple[Any, ...], kwargs: dict[str, Any], ms: float, result: Any) -> None` | Registra uma chamada que deu certo (DEBUG, SHEETS-API-OK). |
| `log_failure` | `def log_failure(state: SheetState, method: str, args: tuple[Any, ...], kwargs: dict[str, Any], ms: float, exc: Exception) -> None` | Registra uma chamada que levantou exceção (DEBUG, SHEETS-API-FAIL); quem chamou decide o resto. |
| `describe_args` | `def describe_args(args: tuple[Any, ...], kwargs: dict[str, Any]) -> str` | Resume os argumentos de uma chamada, na ordem em que foram passados. |
| `describe` | `def describe(value: Any) -> str` | Resume um valor para o log: texto e número aparecem; lista vira o tamanho; objeto vira o tipo. |
| `safe_str` | `def safe_str(value: object) -> str` | Converte para texto sem levantar (o log nunca pode derrubar a chamada). |

### `storio_archiver.sheets.client`

Cliente da planilha Google (fila de trabalho): os mesmos métodos públicos do SpreadsheetReader legado.

Arquivo: `src/storio_archiver/sheets/client.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetClient` | `class SheetClient` | Lê e atualiza a aba de controle; autentica por conta de serviço ou OAuth e cai no CSV público. |
| `SheetClient.__init__` | `def __init__(self, spreadsheet_id: str, page_name: str, credentials_path: str \| None=None, *, deps: SheetDeps \| None=None) -> None` | Guarda os parâmetros; nada é aberto antes da primeira chamada (cliente e aba começam None). |
| `SheetClient.authenticate` | `def authenticate(self) -> bool` | Autentica com a API do Google Sheets (conta de serviço ou OAuth) e abre a aba. |
| `SheetClient.read_data` | `def read_data(self) -> pd.DataFrame \| None` | Lê os dados da planilha e devolve um DataFrame (None quando nem o CSV público responde). |
| `SheetClient.update_status` | `def update_status(self, folder_path: str, status: str, row_number: int \| None=None) -> bool` | Atualiza a coluna de status da linha informada (ou da linha achada pelo caminho). |
| `SheetClient.get_status_of_row` | `def get_status_of_row(self, row_number: int) -> str \| None` | Consulta o status atual de uma linha diretamente na planilha. |
| `SheetClient.update_job_id` | `def update_job_id(self, job_id: str, row_number: int) -> bool` | Atualiza a coluna de Job ID da linha informada. |
| `SheetClient.validate_data` | `def validate_data(self, df: pd.DataFrame) -> bool` | Valida se o DataFrame tem as colunas necessárias para o processamento. |
| `SheetClient.find_next_available_row` | `def find_next_available_row(self) -> int` | Localiza a primeira linha realmente disponível (colunas A e B vazias) a partir da linha 2. |
| `SheetClient.append_autologagem_rows` | `def append_autologagem_rows(self, items: list) -> tuple[bool, int, str]` | Adiciona as pastas selecionadas à planilha com o status "AutoLogagem" (colunas A a H). |
| `SheetClient._result` | `def _result(self, method: str, ok: bool, **fields: Any) -> None` | Registra o resultado de um método público (DEBUG, SHEETS-STEP-RESULT). |

### `storio_archiver.sheets.columns`

Colunas "Status" e "Job ID": achadas pelo cabeçalho da linha 1, com reserva nas colunas B e C.

Arquivo: `src/storio_archiver/sheets/columns.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `status_column` | `def status_column(state: SheetState) -> int` | Devolve o índice da coluna de status; consulta a planilha só na primeira vez (como o legado). |
| `job_id_column` | `def job_id_column(state: SheetState) -> int` | Devolve o índice da coluna de Job ID; consulta a planilha só na primeira vez (como o legado). |
| `resolve_column` | `def resolve_column(state: SheetState, header: str, fallback: int) -> int` | Lê a linha 1 e devolve a posição (base 1) do cabeçalho exato; qualquer falha usa a reserva. |
| `log_resolution` | `def log_resolution(state: SheetState, header: str, index: int, source: str, error: str) -> None` | Registra de onde veio o índice da coluna (DEBUG, SHEETS-COLUMN-RESOLVED). |

### `storio_archiver.sheets.csv_fallback`

Leitura pública da planilha (CSV do gviz), usada quando a leitura autenticada não devolve dados.

Arquivo: `src/storio_archiver/sheets/csv_fallback.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `public_csv_url` | `def public_csv_url(spreadsheet_id: str, page_name: str) -> str` | Monta a URL do CSV público; só os espaços do nome da aba são codificados (como no legado). |
| `read_public_csv` | `def read_public_csv(state: SheetState) -> pd.DataFrame \| None` | Lê a aba como documento público; marca o cliente como somente leitura quando há dados. |
| `set_read_only` | `def set_read_only(state: SheetState, value: bool, reason: str) -> None` | Troca o indicador de somente leitura e registra a mudança (DEBUG, SHEETS-READ-ONLY). |
| `log_csv_rows` | `def log_csv_rows(state: SheetState, df: pd.DataFrame) -> None` | Registra quantas linhas e colunas vieram do CSV público (DEBUG, SHEETS-READ-ROWS). |

### `storio_archiver.sheets.deps`

Dependências injetáveis da planilha: gspread, credenciais, leitor de CSV, ambiente e relógio.

Arquivo: `src/storio_archiver/sheets/deps.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `real_gspread` | `def real_gspread() -> Any` | Devolve o módulo gspread real (importado só quando alguém pede o padrão). |
| `real_credentials_cls` | `def real_credentials_cls() -> Any` | Devolve a classe Credentials da conta de serviço do Google (importada só quando preciso). |
| `real_read_csv` | `def real_read_csv() -> Callable[..., Any]` | Devolve o pandas.read_csv real, usado na leitura pública da planilha. |
| `real_env` | `def real_env() -> Mapping[str, str]` | Devolve o ambiente do processo (consultado ao vivo, como o os.getenv do legado). |
| `SheetDeps` | `class SheetDeps` | Tudo o que a planilha usa de fora; os padrões são os reais e os testes trocam por falsos. |

### `storio_archiver.sheets.masking`

Máscara própria da planilha: ID da planilha e e-mail da conta de serviço nunca vão inteiros ao log.

Arquivo: `src/storio_archiver/sheets/masking.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SheetMasker` | `class SheetMasker` | Troca o ID da planilha e o e-mail da conta por um texto que mantém só os 4 primeiros caracteres. |
| `SheetMasker.__init__` | `def __init__(self, spreadsheet_id: object='') -> None` | Cria a máscara já com o ID da planilha (ID com menos de 4 caracteres não é mascarado). |
| `SheetMasker.add` | `def add(self, secret: object) -> None` | Registra mais um texto a esconder em todas as linhas seguintes deste cliente. |
| `SheetMasker.track_id` | `def track_id(self, spreadsheet_id: object) -> None` | Põe na máscara o ID em uso agora (o atributo é público e pode ter sido trocado depois). |
| `SheetMasker.add_email` | `def add_email(self, email: object) -> bool` | Registra o e-mail da conta de serviço; só vale texto com "@" (o resto não é e-mail). |
| `SheetMasker.text` | `def text(self, value: object) -> str` | Devolve o valor como texto, com o ID, o e-mail, senhas de awsock e chaves mascarados. |

### `storio_archiver.sheets.reader`

Leitura da planilha: todas as células viram um DataFrame de texto; a linha 1 é o cabeçalho.

Arquivo: `src/storio_archiver/sheets/reader.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `read_data` | `def read_data(state: SheetState) -> pd.DataFrame \| None` | Lê a aba autenticada; se não houver aba, se ela estiver vazia ou falhar, tenta o CSV público. |
| `read_authenticated` | `def read_authenticated(state: SheetState) -> pd.DataFrame \| None` | Monta o DataFrame de get_all_values sem filtrar nada (índice + 2 = número da linha na planilha). |
| `log_header_choice` | `def log_header_choice(state: SheetState, headers: Any, rows: int) -> None` | Registra a decisão de leitura: a linha 1 virou cabeçalho; avisa de nomes vazios ou repetidos. |
| `get_status_of_row` | `def get_status_of_row(state: SheetState, row_number: int) -> str \| None` | Consulta na hora o status da linha: "" para célula vazia e None quando não dá para consultar. |
| `validate_data` | `def validate_data(state: SheetState, df: pd.DataFrame) -> bool` | Confere se o DataFrame serve para o fluxo: não é vazio e tem pelo menos 2 colunas. |

### `storio_archiver.sheets.state`

Contrato do estado compartilhado pelos módulos da planilha (quem cumpre é o SheetClient).

Arquivo: `src/storio_archiver/sheets/state.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `ColumnCache` | `class ColumnCache` | Guarda o índice (base 1) das colunas "Status" e "Job ID" depois da primeira consulta. |
| `SheetState` | `class SheetState(Protocol)` | O que auth, reader, writer e autolog enxergam do cliente da planilha. |
| `SheetState.authenticate` | `def authenticate(self) -> bool` | Autentica e abre a aba; devolve True quando a aba ficou disponível. |
| `SheetState.find_next_available_row` | `def find_next_available_row(self) -> int` | Devolve o número da primeira linha livre da aba. |

### `storio_archiver.sheets.statuses`

Textos de status da planilha, exatamente como o legado grava e compara.

Arquivo: `src/storio_archiver/sheets/statuses.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `target_statuses` | `def target_statuses(processar_logado: bool) -> list[str]` | Devolve os status que o fluxo processa; "logado" só entra com "Processar Logado" ligado. |

### `storio_archiver.sheets.writer`

Escritas célula a célula: status (pela linha ou procurando o caminho na coluna A) e Job ID.

Arquivo: `src/storio_archiver/sheets/writer.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `update_status` | `def update_status(state: SheetState, folder_path: str, status: str, row_number: int \| None=None) -> bool` | Grava o status na linha informada; sem linha, grava na primeira cujo caminho é igual ao pedido. |
| `update_status_by_path` | `def update_status_by_path(state: SheetState, folder_path: str, status: str, column: int) -> bool` | Relê a aba inteira e grava o status na primeira linha (fora o cabeçalho) com o mesmo caminho. |
| `log_match` | `def log_match(state: SheetState, rows: Any, folder_path: str, target_row: int) -> None` | Registra qual linha foi escolhida pela busca do caminho e quantas outras também casam. |
| `update_job_id` | `def update_job_id(state: SheetState, job_id: str, row_number: int) -> bool` | Grava o Job ID (sempre como texto) na linha informada. |

### `storio_archiver.web`

Interface web do Storio-Archiver: servidor local, segurança, traduções, páginas e eventos ao vivo.

Arquivo: `src/storio_archiver/web/__init__.py`

_Sem classes nem funções._

### `storio_archiver.web.actions`

Apoio das rotas de ação: token de uso único, mensagem de retorno, registro e resposta (303 ou 409).

Arquivo: `src/storio_archiver/web/actions.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `checked` | `def checked(value: str) -> bool` | Diz se uma caixa de seleção veio marcada no formulário. |
| `worst` | `def worst(*codes: str) -> str` | Escolhe, entre os códigos de duas gravações, o que a pessoa precisa saber primeiro. |
| `insecure` | `def insecure(request: Request, access: Access) -> bool` | Diz se a página vai por HTTP para fora desta máquina (leva a faixa de aviso). |
| `show` | `def show(request: Request, access: Access, template: str, status: int=200, **values: Any) -> Response` | Renderiza uma página com o contexto comum e a marca de conexão sem criptografia. |
| `wants_json` | `def wants_json(request: Request) -> bool` | Diz se o cliente pediu a resposta em JSON (o JavaScript manda Accept: application/json). |
| `Action` | `class Action` | Uma ação pedida por formulário: confere o token, chama o serviço e monta a resposta. |
| `Action.__init__` | `def __init__(self, request: Request, access: Access, back: str, page: PageRenderer \| None=None) -> None` | Guarda o pedido, a página de volta e como renderizá-la em um 409. |
| `Action.interactive` | `@property def interactive(self) -> bool` | Diz se esta ação pode abrir o consentimento do Google (só a janela local). |
| `Action.repeated` | `def repeated(self, token: str) -> Response \| None` | Gasta o token de uso único; se já estava gasto, devolve o 303 com o aviso. |
| `Action.flash` | `def flash(self, flash: Flash, detail: str='') -> None` | Guarda uma mensagem de retorno para a próxima página desta sessão. |
| `Action.log` | `def log(self, code: str) -> None` | Registra a ação (rota, papel, cliente e resultado; nunca o conteúdo dos campos). |
| `Action.redirect` | `def redirect(self, to: str='') -> Response` | Responde 303 para a página de volta (ou para outro caminho fixo da rota). |
| `Action.invalid` | `def invalid(self) -> NoReturn` | Recusa um campo fora do esperado com 400, sem chamar o serviço. |
| `Action.finish` | `def finish(self, code: str, messages: Mapping[str, Flash] \| None=None, to: str='', detail: str='') -> Response` | Traduz o código do serviço em resposta: 409 se ocupado ou vencido, senão 303 com a mensagem. |
| `Action.conflict` | `def conflict(self, code: str, flash: Flash \| None) -> Response` | Responde 409: JSON com o retrato para o JavaScript, ou a própria página no estado atual. |

### `storio_archiver.web.context`

Contexto da web: tudo o que as rotas e o guardião compartilham, montado em create_app.

Arquivo: `src/storio_archiver/web/context.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `WebContext` | `class WebContext` | Peças da web criadas uma vez por app (nada de estado global de módulo). |
| `locales_dir` | `def locales_dir(runtime: RuntimeLike) -> Path` | Devolve a pasta dos catálogos: a do runtime, se ele trouxer uma (testes), ou a dos recursos. |
| `build_context` | `def build_context(runtime: RuntimeLike) -> WebContext` | Monta o contexto a partir do runtime do app. |
| `context_of` | `def context_of(request: Request) -> WebContext` | Devolve o contexto guardado no app desta requisição. |

### `storio_archiver.web.forms`

Formulários: token de uso único (o "não repetir" de cada POST) e mensagens de retorno por sessão.

Arquivo: `src/storio_archiver/web/forms.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `FormTokens` | `class FormTokens` | Emite tokens assinados e lembra só os já gastos (por sessão, com prazo e teto). |
| `FormTokens.__init__` | `def __init__(self, clock: ClockLike, ttl: float=TOKEN_TTL, per_session: int=SPENT_PER_SESSION) -> None` | Sorteia a chave da assinatura (só em memória) e guarda o prazo e o teto dos gastos. |
| `FormTokens.issue` | `def issue(self, session_id: str) -> str` | Devolve um token novo "&lt;aleatório&gt;.&lt;assinatura&gt;" para a sessão; não guarda nada. |
| `FormTokens.consume` | `def consume(self, session_id: str, token: str \| None) -> bool` | Gasta o token: True só na primeira vez, com assinatura e sessão certas. |
| `FormTokens.spent_count` | `def spent_count(self, session_id: str) -> int` | Conta os tokens gastos lembrados para a sessão (para os testes e o diagnóstico). |
| `FormTokens._forget_old` | `def _forget_old(self, spent: OrderedDict[str, float], now: float) -> None` | Esquece os gastos mais velhos que o prazo (chamado com a trava presa). |
| `FormTokens._sign` | `def _sign(self, session_id: str, value: str) -> str` | Assina o valor junto com a sessão (HMAC-SHA256, em hexadecimal). |
| `Flashes` | `class Flashes` | Mensagens de retorno das ações: ficam na memória até a próxima página da mesma sessão. |
| `Flashes.__init__` | `def __init__(self, per_session: int=MAX_FLASHES) -> None` | Começa sem mensagens; cada sessão guarda no máximo `per_session`. |
| `Flashes.push` | `def push(self, session_id: str, level: str, text: str, title: str='', detail: str='') -> None` | Guarda uma mensagem (texto e título em português: são chaves de tradução). |
| `Flashes.pop_all` | `def pop_all(self, session_id: str) -> list[dict[str, str]]` | Devolve e apaga as mensagens da sessão, da mais antiga para a mais nova. |

### `storio_archiver.web.help`

Ajuda: acha o manual no idioma da tela e o CHANGELOG e monta o que a página mostra.

Arquivo: `src/storio_archiver/web/help.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `HelpFiles` | `class HelpFiles` | Onde estão o manual em cada idioma, o CHANGELOG e as imagens do manual. |
| `ManualView` | `class ManualView` | O manual pronto para a página: HTML seguro, sumário, idioma e se caiu para o português. |
| `Release` | `class Release` | Uma seção do CHANGELOG: título da versão, data, HTML seguro, se é a versão em uso e se abre. |
| `help_files` | `def help_files(runtime: RuntimeLike) -> HelpFiles` | Acha os documentos: a pasta dada pelo runtime, a do pacote ou, no código-fonte, a do repositório. |
| `read_text` | `def read_text(path: Path) -> str` | Lê um documento em UTF-8; arquivo ausente, grande demais ou ilegível vira texto vazio. |
| `image_exists` | `def image_exists(folder: Path, name: str) -> bool` | Diz se a imagem tem nome permitido e existe dentro da pasta de imagens do manual. |
| `image_path` | `def image_path(files: HelpFiles, name: str) -> Path \| None` | Devolve o caminho de uma imagem do manual, ou None se o nome não vale ou ela não existe. |
| `manual_options` | `def manual_options(files: HelpFiles) -> RenderOptions` | Opções do manual: ids com "m-", títulos um nível abaixo e o título principal fora. |
| `manual_for` | `def manual_for(files: HelpFiles, lang: str) -> ManualView` | Escolhe o manual do idioma (inglês cai para o português se faltar) e o renderiza. |
| `changelog_title` | `def changelog_title(version: str) -> str` | Converte a versão do PEP 440 no título do CHANGELOG (3.0.0rc1 vira 3.0.0-rc.1). |
| `split_head` | `def split_head(head: str) -> tuple[str, str]` | Separa "[3.0.0] - 2026-12-07" em título e data (data vazia se não houver). |
| `releases` | `def releases(files: HelpFiles, version: str) -> tuple[Release, ...]` | Lê as seções do CHANGELOG (menos "Não lançado"); a versão em uso fica marcada como atual. |

### `storio_archiver.web.i18n`

Idiomas da interface: português é a chave, inglês é a tradução; datas e números por idioma.

Arquivo: `src/storio_archiver/web/i18n.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `N_` | `def N_(text: str) -> str` | Marca um texto para o catálogo sem traduzir agora (a tela traduz com t(variável)). |
| `normalize` | `def normalize(lang: str \| None) -> str \| None` | Converte "en", "EN_us" ou "pt" para "en-US" ou "pt-BR"; outro valor vira None. |
| `request_language` | `def request_language(cookie_value: str \| None, settings_language: str \| None) -> str` | Escolhe o idioma do pedido: cookie "idioma", depois a configuração, depois português. |
| `load_catalog` | `def load_catalog(folder: Path) -> dict[str, str]` | Junta os arquivos JSON de uma pasta de idioma; tradução vazia ou repetida diferente é erro. |
| `Texts` | `class Texts` | Tradutor já preso a um idioma: é o t(texto, \*\*vars) dos templates. |
| `Texts.__init__` | `def __init__(self, translator: Translator, lang: str) -> None` | Guarda o tradutor e o idioma do pedido. |
| `Texts.__call__` | `def __call__(self, text: str, /, **fields: object) -> str` | Traduz o texto e preenche os campos {nome}. |
| `Translator` | `class Translator` | Catálogos carregados uma vez; texto sem tradução sai em português. |
| `Translator.__init__` | `def __init__(self, locales_dir: Path) -> None` | Lê o catálogo de inglês em locales/en (português é a própria chave). |
| `Translator.catalog` | `def catalog(self, lang: str) -> dict[str, str]` | Devolve o catálogo de um idioma (vazio para português). |
| `Translator.text` | `def text(self, lang: str, text: str, /, **fields: object) -> str` | Traduz um texto para o idioma e preenche os campos {nome}. |
| `Translator.bind` | `def bind(self, lang: str) -> Texts` | Devolve o t(...) de um idioma, para entregar ao template. |
| `format_date` | `def format_date(moment: datetime \| None, lang: str=DEFAULT) -> str` | Formata a data: 27/11/2026 em português, Nov 27, 2026 em inglês. |
| `format_time` | `def format_time(moment: datetime \| None, lang: str=DEFAULT, seconds: bool=False) -> str` | Formata a hora: 14:05 em português, 2:05 PM em inglês (com segundos, se pedido). |
| `format_datetime` | `def format_datetime(moment: datetime \| None, lang: str=DEFAULT) -> str` | Formata data e hora: 27/11/2026 às 14:05 ou Nov 27, 2026, 2:05 PM. |
| `format_number` | `def format_number(value: float, lang: str=DEFAULT, decimals: int \| None=None) -> str` | Formata um número: 1.234,5 em português, 1,234.5 em inglês. |

### `storio_archiver.web.markdown_safe`

Markdown para HTML seguro: HTML cru vira texto, links só da página ou da web, imagens só da Ajuda.

Arquivo: `src/storio_archiver/web/markdown_safe.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `RenderOptions` | `class RenderOptions` | Como renderizar um documento: prefixo dos ids, títulos, imagens e para onde vão os links. |
| `TocItem` | `class TocItem` | Uma entrada do sumário: id do título, texto e os subtítulos. |
| `Rendered` | `class Rendered` | O HTML seguro de um documento e o sumário dos títulos dele. |
| `prefixed_slug` | `def prefixed_slug(prefix: str, value: str, separator: str) -> str` | Gera o id de um título (só ASCII) com o prefixo do documento, para não bater com os da página. |
| `safe_href` | `def safe_href(href: str, options: RenderOptions) -> str` | Devolve o destino permitido do link: âncora da página, endereço da web ou "" (link some). |
| `fix_link` | `def fix_link(element: ET.Element, options: RenderOptions) -> None` | Troca o destino do link pelo permitido; sem destino permitido, o link vira só texto. |
| `fix_image` | `def fix_image(element: ET.Element, options: RenderOptions) -> None` | Aponta a imagem para /ajuda/img/; se ela não existir na pasta, mostra só o texto alternativo. |
| `wrap_tables` | `def wrap_tables(root: ET.Element) -> None` | Põe cada tabela em uma caixa com rolagem própria (a página nunca rola para os lados). |
| `heading_level` | `def heading_level(element: ET.Element) -> int` | Devolve o nível do título (1 a 6) ou 0 se o elemento não for título. |
| `drop_sections` | `def drop_sections(root: ET.Element, titles: frozenset[str]) -> None` | Tira as seções cujo título está na lista: do título até o próximo título do mesmo nível ou acima. |
| `SafeTree` | `class SafeTree(Treeprocessor)` | Limpa a árvore do documento: título, níveis dos títulos, links, imagens e tabelas. |
| `SafeTree.__init__` | `def __init__(self, md: Markdown, options: RenderOptions) -> None` | Guarda as opções do documento. |
| `SafeTree.run` | `def run(self, root: ET.Element) -> None` | Aplica as regras de segurança e de estrutura à árvore inteira. |
| `toc_items` | `def toc_items(tokens: list[dict[str, Any]], depth: int=TOC_DEPTH) -> tuple[TocItem, ...]` | Converte os títulos achados pelo markdown em sumário, até a profundidade dada. |
| `build_markdown` | `def build_markdown(options: RenderOptions) -> Markdown` | Monta o conversor: tabelas, código, listas e sumário; sem HTML cru e com a limpeza da árvore. |
| `render` | `def render(source: str, options: RenderOptions) -> Rendered` | Converte o texto em markdown para HTML seguro, com o sumário dos títulos. |

### `storio_archiver.web.middleware`

Guardião das requisições: Host, rede, sessão, papel, origem, CSRF e cabeçalhos de segurança.

Arquivo: `src/storio_archiver/web/middleware.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `session_cookie_name` | `def session_cookie_name(request: Request) -> str` | Devolve o nome do cookie de sessão; a porta entra no nome para duas instâncias não se misturarem. |
| `apply_security_headers` | `def apply_security_headers(headers: MutableHeaders, path: str) -> None` | Acrescenta os cabeçalhos de segurança e a política de cache a uma resposta. |
| `HeaderSender` | `class HeaderSender` | Envolve o `send` do ASGI para pôr os cabeçalhos de segurança em toda resposta. |
| `HeaderSender.__init__` | `def __init__(self, send: Send, path: str) -> None` | Guarda o `send` original e o caminho pedido. |
| `HeaderSender.__call__` | `async def __call__(self, message: Message) -> None` | Repassa a mensagem; no início da resposta, acrescenta os cabeçalhos e anota o status. |
| `BufferedBody` | `class BufferedBody` | Corpo de um formulário lido pelo guardião e reapresentado, intacto, para a rota. |
| `BufferedBody.__init__` | `def __init__(self, receive: Receive) -> None` | Guarda o `receive` original. |
| `BufferedBody.read` | `async def read(self, limit: int=MAX_FORM_BYTES) -> bytes \| None` | Lê o corpo inteiro; devolve None se passar do limite. |
| `BufferedBody.__call__` | `async def __call__(self) -> Message` | Entrega o corpo guardado uma vez; depois volta a ouvir o cliente (desconexão). |
| `SecurityMiddleware` | `class SecurityMiddleware` | Nega por padrão: só passa quem tem Host válido, origem permitida, papel e token de formulário. |
| `SecurityMiddleware.__init__` | `def __init__(self, app: ASGIApp, context: WebContext) -> None` | Guarda o app protegido e o contexto da web. |
| `SecurityMiddleware.__call__` | `async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None` | Confere a requisição; recusa aqui mesmo ou repassa para as rotas. |
| `SecurityMiddleware.log_request` | `def log_request(self, request: Request, access: Access, status: int, started: float) -> None` | Registra a requisição atendida (sem a query, que pode levar o token; sem estáticos nem eventos). |
| `SecurityMiddleware.identify` | `def identify(self, request: Request) -> Access` | Descobre quem pede: endereço, idioma, sessão e papel efetivo. |
| `SecurityMiddleware.deny` | `def deny(self, request: Request, access: Access) -> Response \| None` | Aplica as regras que valem para qualquer método; None significa "pode seguir". |
| `SecurityMiddleware.session_expired` | `def session_expired(self, request: Request) -> bool` | Diz se o pedido trouxe o cookie de uma sessão que não vale mais (venceu ou perdeu o papel). |
| `SecurityMiddleware.check_write` | `async def check_write(self, request: Request, access: Access, receive: Receive) -> tuple[Receive, Response \| None]` | Confere origem e token de formulário de um POST; devolve o `receive` a usar e a recusa. |
| `SecurityMiddleware.refuse` | `def refuse(self, request: Request, access: Access, status: int, title: str, message: str) -> Response` | Registra a recusa e monta a resposta (JSON na API, página de erro no resto). |
| `session_role` | `def session_role(session: Session, loopback: bool, settings: SettingsLike) -> str` | Calcula o papel efetivo da sessão agora (rede, controle e troca de senha valem na hora). |
| `live_role` | `def live_role(context: WebContext, session_id: str, loopback: bool) -> str` | Recalcula o papel de uma sessão já aberta; "" quando ela venceu ou perdeu o acesso. |

### `storio_archiver.web.routes`

Rotas da interface web, separadas por assunto (páginas, entrada e eventos).

Arquivo: `src/storio_archiver/web/routes/__init__.py`

_Sem classes nem funções._

### `storio_archiver.web.routes.api`

API do M0: saúde, estado do momento e eventos por cursor (JSON e SSE).

Arquivo: `src/storio_archiver/web/routes/api.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `health` | `def health(request: Request) -> dict[str, Any]` | Diz que o servidor está de pé: só versão e identificador da execução, sem dados. |
| `state` | `def state(request: Request, access: Annotated[Access, Depends(VIEW)]) -> dict[str, Any]` | Devolve o estado do momento (o cliente pede ao abrir e depois de um reset). |
| `events` | `def events(request: Request, since: str \| None=None, topics: str \| None=None) -> dict[str, Any]` | Devolve os eventos depois do cursor: {events, cursor, reset}. |
| `texts` | `def texts(request: Request, access: Annotated[Access, Depends(VIEW)]) -> JSONResponse` | Devolve os modelos dos textos de estado no idioma da sessão (e, em inglês, os códigos de log). |
| `events_stream` | `async def events_stream(request: Request, access: Annotated[Access, Depends(VIEW)], since: str \| None=None, topics: str \| None=None) -> StreamingResponse` | Transmite os eventos por SSE sobre o mesmo cursor; Last-Event-ID retoma de onde parou. |
| `StreamAccess` | `class StreamAccess` | Pergunta "este cliente ainda pode acompanhar?" feita pelo SSE a cada mensagem e batimento. |
| `StreamAccess.__init__` | `def __init__(self, context: WebContext, session_id: str, loopback: bool) -> None` | Guarda o contexto, a sessão deste cliente e se ele chegou por esta máquina. |
| `StreamAccess.__call__` | `def __call__(self) -> bool` | Devolve True enquanto a sessão existir e ainda tiver papel (conexão aberta conta como uso). |

### `storio_archiver.web.routes.archive`

Ações da Gravação: iniciar, parar, dispensar o resultado e Processar Logado (agendador: outro módulo).

Arquivo: `src/storio_archiver/web/routes/archive.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `confirm_url` | `def confirm_url(inicio: str, fim: str, ativo: bool, modo: str=MODE_LIVE, ignorar: bool=False) -> str` | Monta o endereço da confirmação (gravação real ou simulação na planilha) com os campos recebidos. |
| `mode_allowed` | `def mode_allowed(action: Action, modo: str) -> bool` | Diz se o modo pode ser pedido pela tela (simulação só com debug; na planilha, só local). |
| `unconfirmed` | `def unconfirmed(modo: str, confirmado: str, ciente_planilha: str) -> bool` | Diz se o início ainda pede a página de confirmação (real sempre; simulação na planilha também). |
| `ignores_schedule` | `def ignores_schedule(action: Action, modo: str, ignorar_agendador: str) -> bool` | Diz se a simulação ignora o agendador (só simulações, com debug e pelo papel local). |
| `start` | `def start(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', modo: Annotated[str, Form()]='', confirmado: Annotated[str, Form()]='', ciente_somente_leitura: Annotated[str, Form()]='', ciente_planilha: Annotated[str, Form()]='', ignorar_agendador: Annotated[str, Form()]='', inicio: Annotated[str, Form()]='', fim: Annotated[str, Form()]='', ativo: Annotated[str, Form()]='') -> Response` | Inicia a gravação: a real e a simulação na planilha pedem confirmação; o horário é salvo antes. |
| `stop` | `def stop(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='') -> Response` | Pede a parada do fluxo; na espera do agendador é "cancelar a programação", com a mensagem dela. |
| `dismiss` | `def dismiss(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='') -> Response` | Dispensa o resultado final guardado (para todos: o estado é do servidor). |
| `processar_logado` | `def processar_logado(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', ativo: Annotated[str, Form()]='') -> Response` | Liga ou desliga o Processar Logado (vale na hora, inclusive para o fluxo em andamento). |

### `storio_archiver.web.routes.archive_schedule`

Agendador da Gravação: formulário único (caixa e horário), confirmação de programar e de desligar.

Arquivo: `src/storio_archiver/web/routes/archive_schedule.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `schedule_confirm_url` | `def schedule_confirm_url(kind: str, inicio: str, fim: str, ativo: bool) -> str` | Monta o endereço da confirmação do agendador (programar ou desligar) com os campos recebidos. |
| `window_detail` | `def window_detail(inicio: str, fim: str) -> str` | Texto curto da janela para o detalhe da mensagem ("21:00–06:00"). |
| `scheduler` | `def scheduler(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', acao: Annotated[str, Form()]='', ativo: Annotated[str, Form()]='', inicio: Annotated[str, Form()]='', fim: Annotated[str, Form()]='', confirmado: Annotated[str, Form()]='', ciente_somente_leitura: Annotated[str, Form()]='') -> Response` | Salva caixa e horário juntos; ligar oferece programar e desligar com programação pede confirmação. |
| `confirm_schedule` | `def confirm_schedule(request: Request, access: Annotated[Access, Depends(CONTROL)], tipo: str='', inicio: str='', fim: str='', ativo: str='') -> Response` | Mostra a confirmação do agendador sem JavaScript: programar a gravação ou desligar com programação. |

### `storio_archiver.web.routes.auth`

Entrada e saída: token da janela local, senha pela rede, sair e troca de idioma.

Arquivo: `src/storio_archiver/web/routes/auth.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `set_session_cookie` | `def set_session_cookie(request: Request, response: Response, session: Session) -> None` | Grava o cookie de sessão: HttpOnly, SameSite=Strict e Secure quando a conexão é HTTPS. |
| `set_language_cookie` | `def set_language_cookie(request: Request, response: Response, lang: str) -> None` | Grava a escolha de idioma por um ano. |
| `start_session` | `def start_session(request: Request, context: WebContext, kind: str, stamp: str='') -> Response` | Troca a sessão atual por uma nova do tipo pedido e leva para o Início. |
| `login_page` | `def login_page(request: Request, context: WebContext, status: int=200, erro: str='', **fields: object) -> Response` | Mostra a página de entrada, abrindo uma sessão anônima para o token do formulário. |
| `enter_with_token` | `def enter_with_token(request: Request, context: WebContext, token: str, second: str='') -> Response` | Troca o token da janela local por uma sessão; só vale para requisição desta máquina. |
| `log_second_opening` | `def log_second_opening(client: str) -> None` | Registra, na instância viva, que uma segunda abertura chegou até ela (APP-INSTANCE-BUSY). |
| `login_form` | `def login_form(request: Request, token: str='', idioma: str='', expirou: str='', segunda: str='') -> Response` | Mostra a entrada; aceita o token local (com a marca da segunda abertura) e o idioma por link. |
| `login_submit` | `def login_submit(request: Request, senha: Annotated[str, Form()]='') -> Response` | Confere a senha, uma tentativa por vez e dentro do limite, e abre a sessão de rede. |
| `logout` | `def logout(request: Request) -> Response` | Encerra a sessão e volta para a entrada. |
| `change_language` | `def change_language(request: Request, idioma: Annotated[str, Form()]='', next: Annotated[str, Form()]=HOME) -> Response` | Grava o idioma escolhido e volta para a página de onde veio. |

### `storio_archiver.web.routes.help`

Página Ajuda: manual no idioma da tela, novidades do CHANGELOG, dados do app e imagens do manual.

Arquivo: `src/storio_archiver/web/routes/help.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `help_page` | `def help_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra a Ajuda: o manual com sumário, as novidades por versão e os dados deste app. |
| `help_image` | `def help_image(request: Request, nome: str, access: Annotated[Access, Depends(VIEW)]) -> Response` | Entrega uma imagem png, jpg ou webp da pasta do manual (ou da subpasta do idioma); senão, 404. |

### `storio_archiver.web.routes.logs`

Log: histórico paginado do ingest.log, com filtro e busca, cópia do log inteiro e o .zip para o suporte.

Arquivo: `src/storio_archiver/web/routes/logs.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `revert_view` | `def revert_view(app: dict[str, Any], settings: Any, lang: str) -> dict[str, dict[str, str]]` | Para cada destino com prazo: o nível padrão para onde volta e a hora, no formato do idioma. |
| `level_options` | `def level_options(debug: bool) -> list[str]` | Lista os níveis que a tela oferece (TRACE só com o debug ligado). |
| `log_page` | `def log_page(request: Request, access: Annotated[Access, Depends(VIEW)], arquivo: str='', nivel: str='', busca: str='', pagina: str='') -> Response` | Mostra o histórico do log: 500 linhas por página, as mais novas primeiro. |
| `support_zip` | `def support_zip(request: Request) -> Response` | Entrega o .zip de suporte (logs mascarados, configuração mascarada e versão) como download. |
| `log_text` | `def log_text(request: Request, access: Annotated[Access, Depends(VIEW)], arquivo: str='0') -> Response` | Entrega o ingest.log inteiro, mascarado, em texto (o que o botão Copiar log inteiro copia). |
| `log_copy_page` | `def log_copy_page(request: Request, access: Annotated[Access, Depends(VIEW)], arquivo: str='0') -> Response` | Mostra o log inteiro num campo para copiar com Ctrl+C (sem JavaScript ou sem área de transferência). |

### `storio_archiver.web.routes.monitor`

Monitor P5: página e JSON do rastreador, já mascarados; só existem com o modo debug ligado.

Arquivo: `src/storio_archiver/web/routes/monitor.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `monitor_snapshot` | `def monitor_snapshot(request: Request) -> dict[str, Any]` | Devolve o retrato do Monitor P5 com "i18n" nos textos, ou 404 com o debug desligado. |
| `monitor_page` | `def monitor_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra a página Monitor P5 com o que o rastreador viu até agora. |
| `monitor_api` | `def monitor_api(request: Request) -> dict[str, Any]` | Devolve o retrato do Monitor P5 em JSON (a página consulta a cada 1 s). |

### `storio_archiver.web.routes.pages`

Páginas da Gravação (a página inicial) e da confirmação da gravação real.

Arquivo: `src/storio_archiver/web/routes/pages.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `sheet_simulation_allowed` | `def sheet_simulation_allowed(debug: bool, access: Access) -> bool` | Diz se a simulação gravando na planilha aparece e vale: só com debug e só para o papel local. |
| `finished_text` | `def finished_text(app: dict[str, Any], lang: str) -> str` | Data e hora do fim da última execução, no formato do idioma ("" sem resultado ou data torta). |
| `gravacao_page` | `def gravacao_page(request: Request, access: Access, status: int=200) -> Response` | Renderiza a Gravação: lê o cursor, depois o retrato e por fim as linhas do console. |
| `home` | `def home(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra a Gravação como página inicial (a primeira aba do legado). |
| `recording` | `def recording(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra a página Gravação com o estado do momento (o JavaScript mantém ao vivo). |
| `confirm_recording` | `def confirm_recording(request: Request, access: Annotated[Access, Depends(CONTROL)], modo: str='', inicio: str='', fim: str='', ativo: str='', ignorar: str='') -> Response` | Mostra a confirmação da gravação real ou da simulação na planilha (o caminho sem JavaScript). |

### `storio_archiver.web.routes.scan`

Páginas e leituras da Varredura: tabela paginada, confirmação da inclusão, CSV e texto tabulado.

Arquivo: `src/storio_archiver/web/routes/scan.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `with_priority` | `def with_priority(columns: list[dict[str, Any]]) -> list[dict[str, Any]]` | Acrescenta a prioridade de cada coluna (coluna desconhecida fica com a última). |
| `translated` | `def translated(rows: list[dict[str, Any]], t: Any) -> list[dict[str, Any]]` | Traduz as células de status de cada linha (o resto passa como veio). |
| `scan_table` | `def scan_table(runtime: Any, page: int, t: Any=None) -> dict[str, Any]` | Lê as colunas e a fatia de 500 linhas da página pedida (a mais próxima, se estiver fora). |
| `varredura_page` | `def varredura_page(request: Request, access: Access, status: int=200, page: int \| None=None) -> Response` | Renderiza a Varredura: cursor, depois o retrato e as linhas (a página dada vale no lugar da query). |
| `push` | `def push(request: Request, access: Access, flash: Flash, detail: str='') -> Response` | Guarda um aviso para a sessão e volta para a Varredura. |
| `scan_page` | `def scan_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra a página Varredura com o resultado atual. |
| `confirm_insert` | `def confirm_insert(request: Request, access: Annotated[Access, Depends(CONTROL)]) -> Response` | Mostra a confirmação da inclusão (o caminho sem JavaScript), com a quantidade e o rev. |
| `export_csv` | `def export_csv(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Entrega o CSV da varredura como download (as selecionadas ou, sem seleção, todas). |
| `table_tsv` | `def table_tsv(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Entrega o texto tabulado da varredura (o que o botão Copiar como tabela copia). |
| `copy_page` | `def copy_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra o texto tabulado em um campo para copiar com Ctrl+C (sem JavaScript ou em HTTP). |

### `storio_archiver.web.routes.scan_actions`

Ações da Varredura: escanear, limpar, selecionar, ordenar, adicionar na planilha e dispensar o aviso.

Arquivo: `src/storio_archiver/web/routes/scan_actions.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `on_page` | `def on_page(request: Request, access: Access, pagina: str) -> Action` | Monta a ação da Varredura que volta (e responde o 409) na página da tabela que veio no formulário. |
| `scan` | `def scan(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', pastas: Annotated[str, Form()]='', subpastas: Annotated[str, Form()]='') -> Response` | Inicia a varredura das pastas coladas (uma por vez; ocupado responde 409). |
| `clear` | `def clear(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='') -> Response` | Esvazia o campo das pastas (o resultado da varredura fica como está). |
| `selection` | `def selection(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', acao: Annotated[str, Form()]='', indice: Annotated[str, Form()]='', rev: Annotated[str, Form()]='', pagina: Annotated[str, Form()]='') -> Response` | Alterna uma linha (volta até ela) ou aplica um dos quatro seletores; fica na mesma página. |
| `sort` | `def sort(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', coluna: Annotated[str, Form()]='', pagina: Annotated[str, Form()]='') -> Response` | Ordena a tabela pela coluna clicada (clicar de novo inverte). |
| `insert` | `def insert(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='', rev: Annotated[str, Form()]='', confirmado: Annotated[str, Form()]='', pagina: Annotated[str, Form()]='') -> Response` | Adiciona as selecionadas na planilha: pede confirmação sempre e confere o rev confirmado. |
| `dismiss` | `def dismiss(request: Request, access: Annotated[Access, Depends(CONTROL)], form_token: Annotated[str, Form()]='') -> Response` | Dispensa o aviso da última operação da varredura. |

### `storio_archiver.web.routes.settings`

Configurações: a página e as ações de interface, depuração, nível de log, pasta de dados e importação.

Arquivo: `src/storio_archiver/web/routes/settings.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `lan_urls` | `def lan_urls(app: dict[str, Any]) -> list[str]` | Monta os endereços para a outra máquina com as escutas reais e os IPs desta. |
| `configuracoes_page` | `def configuracoes_page(request: Request, access: Access, status: int=200) -> Response` | Renderiza as Configurações; os caminhos de pasta só vão para o papel local. |
| `settings_page` | `def settings_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response` | Mostra a página Configurações (quem não é local vê os valores em leitura). |
| `interface` | `def interface(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', idioma: Annotated[str, Form()]='', tamanho: Annotated[str, Form()]='') -> Response` | Salva o idioma padrão e o tamanho da interface. |
| `debug` | `def debug(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', ativo: Annotated[str, Form()]='') -> Response` | Liga ou desliga o modo debug (Simular gravação e Monitor P5). |
| `log_level` | `def log_level(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', destino: Annotated[str, Form()]='', nivel: Annotated[str, Form()]='', guardar: Annotated[str, Form()]='', duracao: Annotated[str, Form()]='', acao: Annotated[str, Form()]='', next: Annotated[str, Form()]=SETTINGS) -> Response` | Troca o nível de um destino do log (na hora, por um prazo ou guardado) ou volta ao padrão. |
| `open_folder` | `def open_folder(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='') -> Response` | Abre a pasta de dados no gerenciador de arquivos desta máquina. |
| `import_bufalos` | `def import_bufalos(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', origem: Annotated[str, Form()]='') -> Response` | Importa o config.ini do Bufalos (nunca com fluxo ou varredura em curso, nunca sobrescreve). |

### `storio_archiver.web.routes.settings_network`

Configurações de rede (só o papel local): acesso pela rede, senha e HTTPS.

Arquivo: `src/storio_archiver/web/routes/settings_network.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `lan` | `def lan(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', acesso: Annotated[str, Form()]='', controle: Annotated[str, Form()]='') -> Response` | Liga ou desliga o acesso e o controle pela rede (a escuta muda na próxima abertura). |
| `https` | `def https(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', ativo: Annotated[str, Form()]='') -> Response` | Liga ou desliga o HTTPS da escuta de rede (vale na próxima abertura). |
| `password` | `def password(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', acao: Annotated[str, Form()]='', nova: Annotated[str, Form()]='', repetir: Annotated[str, Form()]='') -> Response` | Cria, troca ou remove a senha da rede; o serviço só recebe o hash, nunca a senha. |

### `storio_archiver.web.routes.shutdown`

Encerrar o app: confirmação em página, só para o papel local e só no modo janela.

Arquivo: `src/storio_archiver/web/routes/shutdown.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `window_only` | `def window_only(request: Request) -> None` | Responde 404 fora do modo janela (no servidor o encerramento é Ctrl+C). |
| `quit_page` | `def quit_page(request: Request, access: Annotated[Access, Depends(LOCAL)]) -> Response` | Mostra a confirmação de encerramento (a mesma que a janela abre ao ser fechada com gravação). |
| `quit_app` | `def quit_app(request: Request, access: Annotated[Access, Depends(LOCAL)], form_token: Annotated[str, Form()]='', confirmado: Annotated[str, Form()]='') -> Response` | Pede o encerramento do app depois da confirmação; ninguém encerra pela rede. |
| `closed_page` | `def closed_page(request: Request, access: Annotated[Access, Depends(LOCAL)]) -> Response` | Mostra que o Storio-Archiver foi encerrado. |

### `storio_archiver.web.runtime`

Contrato do que a web precisa do app (app/bootstrap.Runtime atende; os testes usam um dublê).

Arquivo: `src/storio_archiver/web/runtime.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `SettingsLike` | `class SettingsLike(Protocol)` | Chaves da configuração que a web consulta a cada requisição. |
| `StoreLike` | `class StoreLike(Protocol)` | Configuração viva: devolve sempre o instantâneo atual. |
| `StoreLike.current` | `def current(self) -> SettingsLike` | Devolve o instantâneo atual da configuração. |
| `PathsLike` | `class PathsLike(Protocol)` | Caminhos usados pela web (core.paths.AppPaths atende). |
| `EventLike` | `class EventLike(Protocol)` | Um evento do barramento (core.events.Event atende). |
| `EventLike.to_dict` | `def to_dict(self) -> dict[str, Any]` | Converte o evento para um dicionário simples (JSON). |
| `BusLike` | `class BusLike(Protocol)` | Barramento de eventos (core.events.EventBus atende). |
| `BusLike.subscribe` | `def subscribe(self, callback: Callable[[Any], None]) -> Callable[[], None]` | Registra um assinante e devolve a função que cancela a assinatura. |
| `BusLike.cursor` | `def cursor(self) -> str` | Devolve o cursor atual, no formato "&lt;boot_id&gt;:&lt;seq&gt;". |
| `BusLike.since` | `def since(self, cursor: str \| None, topics: Iterable[str] \| None=None, limit: int=500) -> tuple[list[Any], str, bool]` | Devolve os eventos depois do cursor: (eventos, novo cursor, reset). |
| `ClockLike` | `class ClockLike(Protocol)` | Relógio injetável (core.clock.Clock atende). |
| `ClockLike.now` | `def now(self) -> datetime` | Devolve a hora local atual. |
| `ClockLike.time` | `def time(self) -> float` | Devolve os segundos desde a época. |
| `RedactorLike` | `class RedactorLike(Protocol)` | Mascarador de segredos (config.redaction.Redactor atende). |
| `RedactorLike.redact` | `def redact(self, text: str) -> str` | Devolve o texto com os segredos trocados por "\*\*\*". |
| `LoggingLike` | `class LoggingLike(Protocol)` | Estado do log em execução (logs.setup.LoggingRuntime atende). |
| `LoggingLike.levels` | `def levels(self) -> dict[str, str]` | Devolve o nível atual de cada destino do log. |
| `RuntimeLike` | `class RuntimeLike(Protocol)` | Tudo o que create_app recebe do app, já montado. |

### `storio_archiver.web.security`

Segurança da web: papéis, senha com scrypt, checagem de Host e de origem, e cabeçalhos.

Arquivo: `src/storio_archiver/web/security.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `hash_password` | `def hash_password(password: str, n: int=SCRYPT_N, r: int=SCRYPT_R, p: int=SCRYPT_P) -> str` | Gera o hash da senha no formato "scrypt$n$r$p$salt$hash" (salt e hash em hexadecimal). |
| `verify_password` | `def verify_password(password: str, stored: str) -> bool` | Confere a senha contra o hash guardado; qualquer formato estranho devolve False. |
| `validate_new_password` | `def validate_new_password(password: str, repeat: str) -> str` | Confere uma senha nova: "" se serve; senão "short", "long" ou "mismatch" (código, não texto). |
| `_scrypt` | `def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, dklen: int) -> bytes` | Calcula o scrypt com o limite de memória ajustado ao custo pedido. |
| `tokens_match` | `def tokens_match(given: str \| None, expected: str \| None) -> bool` | Compara dois tokens em tempo constante; vazio nunca confere. |
| `parse_ip` | `def parse_ip(value: str \| None) -> ipaddress.IPv4Address \| ipaddress.IPv6Address \| None` | Lê um endereço IP; IPv4 embutido em IPv6 volta como IPv4; texto inválido vira None. |
| `is_loopback` | `def is_loopback(client_host: str \| None) -> bool` | Diz se o endereço do cliente é desta própria máquina (127.0.0.0/8 ou ::1). |
| `hostname_of` | `def hostname_of(host_header: str \| None) -> str` | Extrai o nome do cabeçalho Host, sem porta e sem colchetes; formato torto vira "". |
| `host_allowed` | `def host_allowed(host_header: str \| None, server_ip: str \| None) -> bool` | Aceita só localhost, 127.0.0.1, ::1 e o IP local do socket que recebeu a conexão. |
| `origin_matches` | `def origin_matches(origin: str \| None, referer: str \| None, host_header: str \| None) -> bool` | Confere se o Origin (ou, na falta dele, o Referer) é do mesmo Host da requisição. |
| `is_public` | `def is_public(path: str) -> bool` | Diz se a rota dispensa papel (/health, /entrar e /static). |
| `is_api` | `def is_api(path: str) -> bool` | Diz se a rota é da API (responde JSON em vez de redirecionar). |
| `safe_next` | `def safe_next(value: str \| None) -> str` | Devolve um caminho local seguro para voltar depois de um POST; o resto vira "/". |
| `Access` | `class Access` | Quem está fazendo a requisição: papel, sessão, idioma e origem. |
| `Access.allows` | `def allows(self, minimum: str) -> bool` | Diz se o papel atual alcança o papel mínimo pedido. |
| `Access.can_control` | `@property def can_control(self) -> bool` | Diz se a pessoa pode iniciar, parar, varrer e adicionar. |
| `Access.is_local` | `@property def is_local(self) -> bool` | Diz se é a janela ou o navegador desta máquina. |
| `access_of` | `def access_of(request: Request) -> Access` | Devolve o acesso que o guardião calculou para esta requisição (sem papel, se não houver). |
| `RoleGuard` | `class RoleGuard` | Dependência do FastAPI que exige um papel mínimo. |
| `RoleGuard.__init__` | `def __init__(self, minimum: str) -> None` | Guarda o papel mínimo; papel desconhecido é erro de programação. |
| `RoleGuard.__call__` | `def __call__(self, request: Request) -> Access` | Devolve o acesso ou recusa com 401 (sem sessão) ou 403 (papel insuficiente). |
| `require_role` | `def require_role(minimum: str) -> RoleGuard` | Cria a dependência que exige o papel mínimo: "remote_view", "remote_control" ou "local". |
| `guard_of` | `def guard_of(route: object) -> str \| None` | Devolve o papel mínimo que a rota declara com require_role; None se ela não declara nenhum. |
| `_guard_in` | `def _guard_in(dependant: object) -> str \| None` | Procura o primeiro RoleGuard nas dependências (parâmetros e dependencies=[...]), em profundidade. |

### `storio_archiver.web.server`

Servidor web: monta o app FastAPI, sobe o uvicorn em uma thread e escolhe a porta.

Arquivo: `src/storio_archiver/web/server.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `TlsLike` | `class TlsLike(Protocol)` | Certificado e chave do HTTPS da rede (services.tls.TlsFiles atende). |
| `create_app` | `def create_app(runtime: RuntimeLike) -> FastAPI` | Monta o app: páginas, ações, API, arquivos estáticos, páginas de erro e o guardião de segurança. |
| `hide_local_token` | `def hide_local_token(runtime: RuntimeLike) -> None` | Pede ao mascarador de segredos que esconda o token da janela local em qualquer log. |
| `iter_routes` | `def iter_routes(routes: Iterable[object]) -> Iterator[tuple[str, frozenset[str]]]` | Percorre as rotas, inclusive as de roteadores incluídos, devolvendo (caminho, métodos). |
| `route_paths` | `def route_paths(app: FastAPI) -> list[str]` | Lista os caminhos das rotas registradas (o menu liga só o que existe). |
| `error_response` | `def error_response(request: Request, context: WebContext, status: int, texts: tuple[str, str]) -> Response` | Monta a resposta de erro: JSON na API, página de erro no resto. |
| `handle_http_error` | `async def handle_http_error(request: Request, exc: Exception) -> Response` | Responde aos erros HTTP levantados pelas rotas (404, 403, 401...). |
| `handle_validation_error` | `async def handle_validation_error(request: Request, exc: Exception) -> Response` | Responde a parâmetros inválidos sem devolver detalhes internos. |
| `handle_unexpected_error` | `async def handle_unexpected_error(request: Request, exc: Exception) -> Response` | Registra o erro inesperado e responde com a página de erro, já com os cabeçalhos de segurança. |
| `ServerHandle` | `class ServerHandle` | Controle do servidor em execução: endereço e parada. |
| `ServerHandle.__init__` | `def __init__(self, server: uvicorn.Server, thread: threading.Thread, app: FastAPI, host: str, port: int, scheme: str='http') -> None` | Guarda o servidor, a thread, o endereço em que ele atende e se é HTTP ou HTTPS. |
| `ServerHandle.url` | `@property def url(self) -> str` | Devolve o endereço local do servidor (sempre pelo loopback). |
| `ServerHandle.stop` | `def stop(self, timeout: float=STOP_TIMEOUT) -> None` | Fecha as conexões ao vivo, pede a parada ao uvicorn e espera a thread terminar. |
| `run_server` | `def run_server(runtime: RuntimeLike, host: str, port: int, tls: TlsLike \| None=None) -> ServerHandle` | Sobe o uvicorn em uma thread (em HTTPS, se vier o certificado) e devolve o controle já atendendo. |
| `pick_port` | `def pick_port(preferred: int, host: str) -> int` | Devolve a porta preferida se ninguém estiver ouvindo nela; senão, outra escolhida pelo sistema. |

### `storio_archiver.web.sessions`

Sessões em memória: token aleatório, expiração por inatividade e absoluta.

Arquivo: `src/storio_archiver/web/sessions.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Session` | `class Session` | Uma sessão do navegador ou da janela. |
| `SessionStore` | `class SessionStore` | Guarda as sessões vivas; nada vai para o disco e tudo some ao fechar o app. |
| `SessionStore.__init__` | `def __init__(self, clock: ClockLike, limits: dict[str, tuple[float, float]] \| None=None, max_sessions: int=MAX_SESSIONS) -> None` | Cria o guarda-sessões com os prazos por tipo e o teto de sessões. |
| `SessionStore.create` | `def create(self, kind: str, client: str='', stamp: str='') -> Session` | Abre uma sessão nova; `stamp` guarda o hash da senha com que a pessoa entrou. |
| `SessionStore.get` | `def get(self, session_id: str \| None, touch: bool=True) -> Session \| None` | Devolve a sessão viva e, se `touch`, marca que ela foi usada agora. |
| `SessionStore.alive` | `def alive(self, session_id: str \| None) -> bool` | Diz se a sessão ainda vale, sem contar como uso. |
| `SessionStore.destroy` | `def destroy(self, session_id: str \| None) -> None` | Encerra uma sessão (sair ou troca de sessão ao entrar). |
| `SessionStore.count` | `def count(self, kind: str \| None=None) -> int` | Conta as sessões guardadas (de um tipo ou todas). |
| `SessionStore._expired` | `def _expired(self, session: Session, now: float) -> bool` | Diz se a sessão passou do prazo de inatividade ou do prazo absoluto. |
| `SessionStore._purge` | `def _purge(self, now: float) -> None` | Remove as sessões vencidas (chamado com a trava presa). |
| `SessionStore._make_room` | `def _make_room(self) -> None` | Garante espaço: descarta primeiro as anônimas mais antigas, depois as demais. |

### `storio_archiver.web.sse`

Eventos ao vivo por SSE: um gerador por cliente, com fila limitada e retomada pelo cursor.

Arquivo: `src/storio_archiver/web/sse.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Closing` | `class Closing` | Marca posta na fila para encerrar o gerador de um cliente. |
| `TooManyStreams` | `class TooManyStreams(Exception)` | Já existe o número máximo de conexões ao vivo abertas. |
| `parse_topics` | `def parse_topics(raw: str \| None) -> tuple[str, ...] \| None` | Lê "state,log" como tupla de tópicos; vazio significa todos. |
| `cursor_seq` | `def cursor_seq(cursor: str) -> int` | Extrai o número de sequência de um cursor "&lt;boot_id&gt;:&lt;seq&gt;". |
| `event_dict` | `def event_dict(event: EventLike) -> dict[str, Any]` | Devolve o evento como dicionário, com "i18n" na parte do retrato de FLOW, SCAN e SETTINGS. |
| `sse_event` | `def sse_event(boot_id: str, event: EventLike) -> str` | Monta a mensagem SSE de um evento, com id=&lt;boot_id:seq&gt;. |
| `sse_reset` | `def sse_reset(cursor: str) -> str` | Monta o aviso de reset: o cliente deve buscar /api/state e seguir do cursor novo. |
| `compact` | `def compact(events: list[Any]) -> list[Any]` | Para o cliente atrasado: de estado e relógio só o último de cada tipo; as linhas de log, todas. |
| `always_alive` | `def always_alive() -> bool` | Resposta padrão de "a sessão ainda vale?" quando ninguém informa outra. |
| `StreamClient` | `class StreamClient` | Um cliente SSE: assina o barramento, enfileira com limite e gera as mensagens. |
| `StreamClient.__init__` | `def __init__(self, hub: StreamHub, cursor: str \| None, topics: tuple[str, ...] \| None, alive: Callable[[], bool]=always_alive) -> None` | Guarda de onde retomar, os tópicos pedidos e como saber se a sessão ainda vale. |
| `StreamClient.feed` | `def feed(self, event: EventLike) -> None` | Recebe um evento da thread que publica e o entrega ao laço do servidor sem bloquear. |
| `StreamClient.close` | `def close(self) -> None` | Pede o fim do gerador (pode ser chamado de qualquer thread). |
| `StreamClient._send_to_loop` | `def _send_to_loop(self, item: Any) -> None` | Agenda a entrega no laço; se o laço já fechou, não há mais quem receba. |
| `StreamClient._offer` | `def _offer(self, item: Any) -> None` | Põe o item na fila; fila cheia marca o cliente como atrasado (retoma pelo cursor). |
| `StreamClient._drain` | `def _drain(self) -> None` | Esvazia a fila (os eventos serão relidos do barramento pelo cursor). |
| `StreamClient.stream` | `async def stream(self) -> AsyncIterator[str]` | Gera as mensagens SSE até o cliente desconectar, a sessão vencer ou o servidor fechar. |
| `StreamClient._start` | `def _start(self) -> None` | Cria a fila no laço atual e assina o barramento. |
| `StreamClient._stop` | `def _stop(self) -> None` | Cancela a assinatura e sai da lista de clientes (roda sempre, inclusive no cancelamento). |
| `StreamClient._next` | `async def _next(self) -> Any` | Espera o próximo item da fila; None quando deu o tempo do batimento. |
| `StreamClient._deliver` | `def _deliver(self, item: Any) -> list[str]` | Transforma um item da fila em mensagens: batimento, evento ou retomada pelo cursor. |
| `StreamClient._catch_up` | `def _catch_up(self, lagging: bool=False) -> list[str]` | Lê do barramento o que veio depois do cursor; para o cliente atrasado, compacta o estado. |
| `StreamClient._messages` | `def _messages(self, events: list[Any], lagging: bool) -> list[str]` | Monta as mensagens SSE de uma lista de eventos (compactada, se o cliente está atrasado). |
| `StreamHub` | `class StreamHub` | Conhece os clientes SSE abertos, limita a quantidade e fecha todos ao encerrar. |
| `StreamHub.__init__` | `def __init__(self, bus: BusLike, heartbeat: float=HEARTBEAT_SECONDS, queue_size: int=QUEUE_SIZE, max_clients: int=MAX_CLIENTS) -> None` | Guarda o barramento e os limites usados por todos os clientes. |
| `StreamHub.open` | `def open(self, cursor: str \| None, topics: tuple[str, ...] \| None, alive: Callable[[], bool]=always_alive) -> StreamClient` | Cria um cliente novo, ou recusa se o limite de conexões já foi atingido. |
| `StreamHub.add` | `def add(self, client: StreamClient) -> None` | Registra um cliente que começou a transmitir. |
| `StreamHub.remove` | `def remove(self, client: StreamClient) -> None` | Esquece um cliente que terminou. |
| `StreamHub.count` | `def count(self) -> int` | Conta os clientes transmitindo agora. |
| `StreamHub.close_all` | `def close_all(self) -> None` | Pede o fim de todas as transmissões (usado ao encerrar o servidor). |

### `storio_archiver.web.state`

Estado do momento: o que /api/state devolve e os dados que as páginas leem ao abrir.

Arquivo: `src/storio_archiver/web/state.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `app_snapshot` | `def app_snapshot(runtime: RuntimeLike) -> dict[str, Any]` | Devolve o retrato único dos serviços ({} enquanto eles ainda não foram montados). |
| `page_snapshot` | `def page_snapshot(runtime: RuntimeLike) -> tuple[str, dict[str, Any]]` | Lê o cursor e depois o retrato, nessa ordem (o cliente retoma do cursor sem perder nada). |
| `build_state` | `def build_state(runtime: RuntimeLike, access: Access) -> dict[str, Any]` | Monta o JSON de /api/state: versão, cursor, hora, o que este acesso pode e o retrato. |
| `lan_label` | `def lan_label(settings: Any) -> str` | Descreve em português (chave de tradução) como está o acesso pela rede. |
| `log_level` | `def log_level(value: object) -> str` | Normaliza o nível de uma linha de log; desconhecido vira INFO. |
| `console_lines` | `def console_lines(runtime: RuntimeLike, cursor: str) -> list[dict[str, str]]` | Devolve as linhas do console da execução atual publicadas até o cursor da página. |
| `device_context` | `def device_context(runtime: RuntimeLike) -> dict[str, Any]` | Monta os caminhos deste aparelho (só o papel local os vê). |
| `as_int` | `def as_int(value: str, default: int \| None=None) -> int \| None` | Lê um inteiro de um campo de formulário; vazio ou torto devolve o padrão. |
| `page_slice` | `def page_slice(total: int, page: int, size: int=PAGE_ROWS) -> tuple[int, int, int]` | Devolve (página válida, total de páginas, início da fatia) para uma lista paginada. |

### `storio_archiver.web.state_texts`

Ponte entre os textos de estado e a tela: chave "i18n" nos retratos e tradução no idioma do pedido.

Arquivo: `src/storio_archiver/web/state_texts.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `part_with_texts` | `def part_with_texts(part: str, value: dict[str, Any]) -> dict[str, Any]` | Devolve uma cópia rasa da parte com a chave "i18n"; parte vazia ou já marcada fica como está. |
| `with_texts` | `def with_texts(app: dict[str, Any]) -> dict[str, Any]` | Devolve uma cópia rasa do retrato em que flow, scan, settings, connection e schedule ganham "i18n". |
| `event_with_texts` | `def event_with_texts(data: dict[str, Any]) -> dict[str, Any]` | Devolve o dicionário de um evento com "i18n" na parte do retrato que ele leva (cópia). |
| `translate` | `def translate(segments: list[Any], t: Texts) -> str` | Traduz os segmentos [código, parâmetros] e junta um por linha. |
| `_segments` | `def _segments(part_value: Any, field: str, rest: str, raw: str) -> list[Any]` | Devolve os segmentos do campo: os do "i18n" da parte, ou calculados agora. |
| `state_text` | `def state_text(app: dict[str, Any], path: str, t: Texts) -> str` | Devolve o texto do caminho no idioma de `t`; sem modelo que case, o valor cru. |
| `cell_text` | `def cell_text(value: str, t: Texts) -> str` | Traduz uma célula da tabela da varredura: os status exatos e os prefixos; o resto passa. |
| `log_code` | `def log_code(line: str) -> str` | Devolve o código de uma linha do ingest.log ("" se ela não tiver). |
| `code_description` | `def code_description(code: str, lang: str) -> str` | Devolve a descrição do código no idioma; vazio em português ou para código desconhecido. |
| `catalog` | `def catalog(lang: str, t: Texts) -> dict[str, Any]` | Monta o catálogo de /api/textos: modelos no idioma e, em inglês, as descrições dos códigos. |

### `storio_archiver.web.templating`

Páginas HTML: ambiente Jinja2, contexto comum (idioma, menu, escala) e página de erro.

Arquivo: `src/storio_archiver/web/templating.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `MenuItem` | `class MenuItem` | Um item do menu principal. |
| `ui_scale` | `def ui_scale(value: object) -> int` | Devolve a escala da interface (90, 100, 115, 130 ou 150); outro valor vira 100. |
| `page_scale` | `def page_scale(value: object, access: Access) -> int` | Devolve a escala da página: a escolhida neste computador; para os papéis de rede, sempre 100. |
| `path_breaks` | `def path_breaks(value: object) -> Markup` | É o caminho(valor) dos templates: o caminho escapado, com ponto de quebra depois de cada / e \. |
| `read_state` | `def read_state(app: dict[str, Any], t: Texts, path: str, root: dict[str, Any] \| None=None) -> str` | É o estado(caminho, raiz) dos templates: o texto do caminho no idioma da página. |
| `describe_line` | `def describe_line(lang: str, line: str) -> str` | É o descricao_codigo(linha) dos templates: a descrição do código da linha (vazio em português). |
| `Pages` | `class Pages` | Renderiza os templates com tudo o que o shell precisa em toda página. |
| `Pages.__init__` | `def __init__(self, runtime: RuntimeLike, translator: Translator, forms: FormTokens, flashes: Flashes) -> None` | Prepara o Jinja2 (com escape automático) apontando para web/templates. |
| `Pages.set_routes` | `def set_routes(self, paths: Iterable[str]) -> None` | Informa as rotas que existem, para o menu só ligar o que já funciona. |
| `Pages.render` | `def render(self, name: str, access: Access, status: int=200, **context: Any) -> HTMLResponse` | Renderiza um template com o contexto comum, o retrato do momento e o da página. |
| `Pages.error` | `def error(self, access: Access, status: int, title: str, message: str) -> HTMLResponse` | Renderiza a página de erro; `title` e `message` chegam em português e são traduzidos. |
| `Pages._live` | `def _live(self, name: str, access: Access, given: dict[str, Any]) -> dict[str, Any]` | Lê o cursor e depois o retrato (nessa ordem) e recolhe as mensagens de retorno da sessão. |
| `Pages._common` | `def _common(self, access: Access) -> dict[str, Any]` | Monta o que toda página usa: tradução, idioma, escala, menu, acesso e formatos. |
| `Pages.menu` | `def menu(self, debug: bool) -> list[dict[str, Any]]` | Lista os itens do menu (o Monitor P5 só com debug); item sem rota aparece desligado. |

### `storio_archiver.web.throttle`

Limite de tentativas de senha: depois de alguns erros, a espera cresce a cada novo erro.

Arquivo: `src/storio_archiver/web/throttle.py`

| Nome | Assinatura | Resumo |
|---|---|---|
| `Attempts` | `class Attempts` | Histórico de erros de uma origem. |
| `LoginThrottle` | `class LoginThrottle` | Conta os erros por endereço e no total, e diz quanto falta para tentar de novo. |
| `LoginThrottle.__init__` | `def __init__(self, clock: ClockLike, free_attempts: int=FREE_ATTEMPTS, max_delay: float=MAX_DELAY) -> None` | Cria o limitador; os `free_attempts` primeiros erros não geram espera. |
| `LoginThrottle.attempt` | `def attempt(self, client: str, check: Callable[[], bool]) -> tuple[bool, float]` | Faz uma tentativa por vez e devolve (entrou, espera); com espera pendente, nem confere a senha. |
| `LoginThrottle.retry_after` | `def retry_after(self, client: str) -> float` | Devolve quantos segundos faltam para este endereço poder tentar (0 = pode agora). |
| `LoginThrottle.failure` | `def failure(self, client: str) -> float` | Registra um erro e devolve a espera imposta a partir de agora. |
| `LoginThrottle.success` | `def success(self, client: str) -> None` | Zera os erros do endereço depois de uma entrada correta. |
| `LoginThrottle._count` | `def _count(self, key: str, free: int, now: float) -> float` | Soma um erro à chave e calcula a espera: 2 s, 4 s, 8 s... até o teto. |
| `LoginThrottle._forget` | `def _forget(self, now: float) -> None` | Esquece quem não erra há um bom tempo e já cumpriu a espera. |

## Rotas web

| Método | Caminho | Função | Resumo |
|---|---|---|---|
| `GET` | `/` | `storio_archiver.web.routes.pages.home` | Mostra a Gravação como página inicial (a primeira aba do legado). |
| `GET` | `/ajuda` | `storio_archiver.web.routes.help.help_page` | Mostra a Ajuda: o manual com sumário, as novidades por versão e os dados deste app. |
| `GET` | `/ajuda/img/{nome:path}` | `storio_archiver.web.routes.help.help_image` | Entrega uma imagem png, jpg ou webp da pasta do manual (ou da subpasta do idioma); senão, 404. |
| `GET` | `/api/events` | `storio_archiver.web.routes.api.events` | Devolve os eventos depois do cursor: {events, cursor, reset}. |
| `GET` | `/api/events/stream` | `storio_archiver.web.routes.api.events_stream` | Transmite os eventos por SSE sobre o mesmo cursor; Last-Event-ID retoma de onde parou. |
| `GET` | `/api/monitor` | `storio_archiver.web.routes.monitor.monitor_api` | Devolve o retrato do Monitor P5 em JSON (a página consulta a cada 1 s). |
| `GET` | `/api/state` | `storio_archiver.web.routes.api.state` | Devolve o estado do momento (o cliente pede ao abrir e depois de um reset). |
| `GET` | `/api/textos` | `storio_archiver.web.routes.api.texts` | Devolve os modelos dos textos de estado no idioma da sessão (e, em inglês, os códigos de log). |
| `GET` | `/configuracoes` | `storio_archiver.web.routes.settings.settings_page` | Mostra a página Configurações (quem não é local vê os valores em leitura). |
| `POST` | `/configuracoes/abrir-pasta` | `storio_archiver.web.routes.settings.open_folder` | Abre a pasta de dados no gerenciador de arquivos desta máquina. |
| `POST` | `/configuracoes/debug` | `storio_archiver.web.routes.settings.debug` | Liga ou desliga o modo debug (Simular gravação e Monitor P5). |
| `POST` | `/configuracoes/https` | `storio_archiver.web.routes.settings_network.https` | Liga ou desliga o HTTPS da escuta de rede (vale na próxima abertura). |
| `POST` | `/configuracoes/importar` | `storio_archiver.web.routes.settings.import_bufalos` | Importa o config.ini do Bufalos (nunca com fluxo ou varredura em curso, nunca sobrescreve). |
| `POST` | `/configuracoes/interface` | `storio_archiver.web.routes.settings.interface` | Salva o idioma padrão e o tamanho da interface. |
| `POST` | `/configuracoes/log` | `storio_archiver.web.routes.settings.log_level` | Troca o nível de um destino do log (na hora, por um prazo ou guardado) ou volta ao padrão. |
| `POST` | `/configuracoes/rede` | `storio_archiver.web.routes.settings_network.lan` | Liga ou desliga o acesso e o controle pela rede (a escuta muda na próxima abertura). |
| `POST` | `/configuracoes/senha` | `storio_archiver.web.routes.settings_network.password` | Cria, troca ou remove a senha da rede; o serviço só recebe o hash, nunca a senha. |
| `GET` | `/encerrado` | `storio_archiver.web.routes.shutdown.closed_page` | Mostra que o Storio-Archiver foi encerrado. |
| `GET` | `/encerrar` | `storio_archiver.web.routes.shutdown.quit_page` | Mostra a confirmação de encerramento (a mesma que a janela abre ao ser fechada com gravação). |
| `POST` | `/encerrar` | `storio_archiver.web.routes.shutdown.quit_app` | Pede o encerramento do app depois da confirmação; ninguém encerra pela rede. |
| `GET` | `/entrar` | `storio_archiver.web.routes.auth.login_form` | Mostra a entrada; aceita o token local (com a marca da segunda abertura) e o idioma por link. |
| `POST` | `/entrar` | `storio_archiver.web.routes.auth.login_submit` | Confere a senha, uma tentativa por vez e dentro do limite, e abre a sessão de rede. |
| `GET` | `/gravacao` | `storio_archiver.web.routes.pages.recording` | Mostra a página Gravação com o estado do momento (o JavaScript mantém ao vivo). |
| `POST` | `/gravacao/agendador` | `storio_archiver.web.routes.archive_schedule.scheduler` | Salva caixa e horário juntos; ligar oferece programar e desligar com programação pede confirmação. |
| `GET` | `/gravacao/agendador/confirmar` | `storio_archiver.web.routes.archive_schedule.confirm_schedule` | Mostra a confirmação do agendador sem JavaScript: programar a gravação ou desligar com programação. |
| `GET` | `/gravacao/confirmar` | `storio_archiver.web.routes.pages.confirm_recording` | Mostra a confirmação da gravação real ou da simulação na planilha (o caminho sem JavaScript). |
| `POST` | `/gravacao/dispensar` | `storio_archiver.web.routes.archive.dismiss` | Dispensa o resultado final guardado (para todos: o estado é do servidor). |
| `POST` | `/gravacao/iniciar` | `storio_archiver.web.routes.archive.start` | Inicia a gravação: a real e a simulação na planilha pedem confirmação; o horário é salvo antes. |
| `POST` | `/gravacao/parar` | `storio_archiver.web.routes.archive.stop` | Pede a parada do fluxo; na espera do agendador é "cancelar a programação", com a mensagem dela. |
| `POST` | `/gravacao/processar-logado` | `storio_archiver.web.routes.archive.processar_logado` | Liga ou desliga o Processar Logado (vale na hora, inclusive para o fluxo em andamento). |
| `GET` | `/health` | `storio_archiver.web.routes.api.health` | Diz que o servidor está de pé: só versão e identificador da execução, sem dados. |
| `POST` | `/idioma` | `storio_archiver.web.routes.auth.change_language` | Grava o idioma escolhido e volta para a página de onde veio. |
| `GET` | `/log` | `storio_archiver.web.routes.logs.log_page` | Mostra o histórico do log: 500 linhas por página, as mais novas primeiro. |
| `GET` | `/log/copiar` | `storio_archiver.web.routes.logs.log_copy_page` | Mostra o log inteiro num campo para copiar com Ctrl+C (sem JavaScript ou sem área de transferência). |
| `GET` | `/log/suporte.zip` | `storio_archiver.web.routes.logs.support_zip` | Entrega o .zip de suporte (logs mascarados, configuração mascarada e versão) como download. |
| `GET` | `/log/texto.txt` | `storio_archiver.web.routes.logs.log_text` | Entrega o ingest.log inteiro, mascarado, em texto (o que o botão Copiar log inteiro copia). |
| `GET` | `/monitor` | `storio_archiver.web.routes.monitor.monitor_page` | Mostra a página Monitor P5 com o que o rastreador viu até agora. |
| `POST` | `/sair` | `storio_archiver.web.routes.auth.logout` | Encerra a sessão e volta para a entrada. |
| `GET` | `/varredura` | `storio_archiver.web.routes.scan.scan_page` | Mostra a página Varredura com o resultado atual. |
| `POST` | `/varredura/adicionar` | `storio_archiver.web.routes.scan_actions.insert` | Adiciona as selecionadas na planilha: pede confirmação sempre e confere o rev confirmado. |
| `GET` | `/varredura/confirmar-inclusao` | `storio_archiver.web.routes.scan.confirm_insert` | Mostra a confirmação da inclusão (o caminho sem JavaScript), com a quantidade e o rev. |
| `GET` | `/varredura/copiar` | `storio_archiver.web.routes.scan.copy_page` | Mostra o texto tabulado em um campo para copiar com Ctrl+C (sem JavaScript ou em HTTP). |
| `POST` | `/varredura/dispensar` | `storio_archiver.web.routes.scan_actions.dismiss` | Dispensa o aviso da última operação da varredura. |
| `POST` | `/varredura/escanear` | `storio_archiver.web.routes.scan_actions.scan` | Inicia a varredura das pastas coladas (uma por vez; ocupado responde 409). |
| `GET` | `/varredura/exportar.csv` | `storio_archiver.web.routes.scan.export_csv` | Entrega o CSV da varredura como download (as selecionadas ou, sem seleção, todas). |
| `POST` | `/varredura/limpar` | `storio_archiver.web.routes.scan_actions.clear` | Esvazia o campo das pastas (o resultado da varredura fica como está). |
| `POST` | `/varredura/ordenar` | `storio_archiver.web.routes.scan_actions.sort` | Ordena a tabela pela coluna clicada (clicar de novo inverte). |
| `POST` | `/varredura/selecao` | `storio_archiver.web.routes.scan_actions.selection` | Alterna uma linha (volta até ela) ou aplica um dos quatro seletores; fica na mesma página. |
| `GET` | `/varredura/tabela.tsv` | `storio_archiver.web.routes.scan.table_tsv` | Entrega o texto tabulado da varredura (o que o botão Copiar como tabela copia). |

## Funções JavaScript

### `src/storio_archiver/web/static/js/agendador.js`

| Função ou método | Resumo |
|---|---|
| `perguntaDoSalvar` | Qual pergunta o Salvar faz: "programar" (ligado sem nada rodando), "desligar" (com programação esperando) ou "". |
| `lerAtalho` | Lê "21:00-06:00" em [início, fim]; texto torto devolve null. |
| `minutoSeguinte` | Posição do "agora" na linha (0 a 1439), com volta depois da meia-noite. |
| `moverAgora` | Move a linha do "agora" (atributos x1 e x2; o CSP não deixa usar style). |
| `desenharJanela` | Redesenha os trechos da janela a partir de schedule.segments ([[início, largura], ...]). |
| `aplicarAgenda` | Aplica a parte "schedule" de um retrato na linha do tempo. |
| `perguntar` | Abre o diálogo da pergunta; a escolha vai no campo "acao" e o formulário segue já confirmado. |
| `aoEnviarAgendador` | Envio do formulário do agendador: só o Salvar pergunta (os botões de início usam o mesmo formulário). |
| `ligarAtalhos` | Atalhos "Noite" e "Madrugada": preenchem De e Até (não salvam: o Salvar é que grava). |
| `esquecerEscolha` | Volta o formulário ao estado inicial quando a página sai do histórico. |
| `aCadaMinuto` | A cada minuto: lê o estado do servidor (frase e "agora"); sem resposta, só anda o "agora" um minuto. |
| `iniciarAgendador` | Liga o agendador da página Gravação (cliente: o do ao vivo, para aplicar o retrato do minuto). |

### `src/storio_archiver/web/static/js/anuncio.js`

| Função ou método | Resumo |
|---|---|
| `falar` | Escreve a frase na região; esvazia antes para a mesma frase ser lida de novo. |
| `preencher` | Troca {nome} pelos valores (o modelo vem traduzido do servidor em data-t-\*). |
| `nomeDoPasso` | Nome visível do passo atual de uma lista .passos (sem o "Falhou aqui" do leitor de tela). |
| `percentual` | Percentual de um &lt;progress&gt; (0 a 100). |
| `fraseDe` | Frase do elemento, se mudou desde a última vez (a primeira leitura só guarda, não fala). |
| `anunciar` | Confere os elementos [data-anuncia] dentro da raiz e fala o que mudou. |

### `src/storio_archiver/web/static/js/app.js`

| Função ou método | Resumo |
|---|---|
| `iniciarGaveta` | A gaveta abre sem JS por #menu; com JS, abre por classe, trava a rolagem e fecha no Esc. |
| `iniciarDicas` | No trilho de ícones, alinha a dica ao item mesmo quando o trilho está rolado. |
| `iniciarDialogos` | Abre e fecha &lt;dialog&gt; por atributo (data-abre-dialogo, data-fecha-dialogo, clique no fundo); ao fechar, o foco volta a quem abriu. |
| `iniciarPagina` | Escolhe a página pela raiz (#pagina[data-pagina]); as demais só ligam o estado ao vivo. |

### `src/storio_archiver/web/static/js/area.js`

| Função ou método | Resumo |
|---|---|
| `copiarTexto` | Copia o texto; devolve true se a área de transferência aceitou. |
| `colarEm` | Cola no fim do campo o texto da área de transferência, seguido de uma quebra de linha (gui.py:497-498). |
| `avisarCopia` | Mostra a mensagem de "copiado" na região de status indicada. |
| `copiarDaUrl` | Copia o texto de uma URL; sem área de transferência, segue o link (a página de copiar). |
| `copiarDoElemento` | Copia o texto de um elemento; sem área de transferência, mostra e seleciona o campo. |
| `iniciarCopiaECola` | Liga os botões de colar, limpar e copiar da página. |

### `src/storio_archiver/web/static/js/console.js`

| Função ou método | Resumo |
|---|---|
| `formatarNumero` | 1.234 em português, 1,234 em inglês (o idioma vem do &lt;html lang&gt;). |
| `escrever` | Troca o texto de um elemento, se ele existir e o texto for outro. |
| `novaLinha` | Monta uma linha com a classe do nível (nível desconhecido vira info) e, se houver, a descrição. |
| `aparar` | Tira as linhas que passaram do limite, do lado oposto à ponta. |
| `naPonta` | Diz se a rolagem está na ponta (fim ou topo). |
| `irParaPonta` | Leva a rolagem até a ponta. |
| `ConsoleDeLog` | Um console na página: as linhas, a fila da pausa, a contagem e o aviso de linhas novas. |
| `ConsoleDeLog.constructor` | (sem resumo) |
| `ConsoleDeLog.contar` | Atualiza a contagem de linhas e o estado vazio. |
| `ConsoleDeLog.mostrarFila` | Mostra (ou esconde) «{n} linhas novas» com o tamanho da fila. |
| `ConsoleDeLog.inserir` | Põe um lote de linhas na ponta, apara o excesso e segue a ponta se a pessoa estava nela. |
| `ConsoleDeLog.acrescentar` | Recebe linhas novas: na tela ou, pausado, na fila (as mais antigas da fila saem no limite). |
| `ConsoleDeLog.limpar` | Esvazia a tela e a fila (nova execução ou reset). |
| `ConsoleDeLog.pausar` | Para de pôr linhas na tela. |
| `ConsoleDeLog.continuar` | Despeja a fila na ordem e volta para a ponta. |
| `ConsoleDeLog.pausado` | Diz se está pausado. |
| `criarConsole` | Cria o console sobre os ids da página; devolve null se a página não tem console. |
| `ligarPausa` | Liga o botão [data-pausa="#id"] ao console: alterna pausar/continuar, com aria-pressed e o rótulo. |

### `src/storio_archiver/web/static/js/eventos.js`

| Função ou método | Resumo |
|---|---|
| `pedirVagaSse` | Pede uma das vagas de SSE entre as abas; devolve a função que solta a vaga, ou null se não há. |
| `lerExpirada` | Lê do corpo de um 401 se a sessão existia e expirou (o servidor manda "expired": true). |
| `ClienteEventos` | (sem resumo) |
| `ClienteEventos.constructor` | (sem resumo) |
| `ClienteEventos.iniciar` | Abre a conexão e passa a acompanhar a visibilidade da aba. |
| `ClienteEventos.parar` | Fecha tudo e deixa de acompanhar a aba. |
| `ClienteEventos.abrir` | Escolhe o transporte: SSE quando existe, consulta periódica no resto. |
| `ClienteEventos.endereco` | Monta o endereço com o cursor e os tópicos. |
| `ClienteEventos.pedirVaga` | Sem vaga de SSE entre as abas, consulta; com vaga (ou sem Web Locks, fora de contexto seguro), SSE. |
| `ClienteEventos.abrirFluxo` | Abre o EventSource; o navegador retoma sozinho com Last-Event-ID nas quedas curtas. |
| `ClienteEventos.aoFalharFluxo` | Queda do SSE: espera a retomada do navegador por alguns segundos; depois, consulta. |
| `ClienteEventos.cancelarRetomada` | Desiste de esperar a retomada do SSE. |
| `ClienteEventos.fecharFluxo` | Fecha o EventSource atual, se houver, e solta a vaga de SSE (menos quando vai reabrir). |
| `ClienteEventos.abrirConsulta` | Passa a consultar /api/events a cada 1,5 s. |
| `ClienteEventos.consultar` | Uma consulta ao cursor; agenda a próxima enquanto o modo for consulta. |
| `ClienteEventos.agendarConsulta` | Agenda a próxima consulta ou, depois de um tempo estável, tenta o SSE de novo. |
| `ClienteEventos.reiniciar` | Reset: o cursor não vale mais; limpa a tela na hora, busca o estado e segue do cursor novo. |
| `ClienteEventos.sessaoVencida` | Sessão vencida: para tudo e leva a pessoa para a entrada (com o aviso, se a sessão expirou). |
| `ClienteEventos.enfileirar` | Junta os eventos e entrega em lote (uma atualização de tela para várias linhas). |
| `ClienteEventos.conferirVisibilidade` | Aba oculta por mais de 60 s fecha a conexão; ao voltar, reabre do cursor. |
| `ClienteEventos.suspender` | Fecha a conexão enquanto ninguém está olhando. |
| `ClienteEventos.fechar` | Fecha o SSE e cancela a consulta agendada. |
| `ClienteEventos.avisar` | Conta a quem usa o cliente como está a conexão; voltar de uma queda soma uma reconexão. |
| `mostrarConexao` | Atualiza ponto, etiqueta e o data-conexao do &lt;html&gt; (a faixa de desconectado é do CSS). |
| `vigiarConexao` | Conta os 30 s seguidos em "reconectando" e troca para "sem-resposta". |
| `ligarTentarAgora` | Liga os botões [data-tentar-agora]: fecha e abre de novo o cliente de eventos. |

### `src/storio_archiver/web/static/js/formularios.js`

| Função ou método | Resumo |
|---|---|
| `origemDaConfirmacao` | Quem pediu a confirmação: o botão que enviou ou o próprio formulário (o botão ganha). |
| `confirmarEnvio` | Abre o &lt;dialog id="confirmar"&gt;; ao confirmar, habilita os campos [data-confirmado] e envia. |
| `esquecerConfirmacoes` | Desfaz uma confirmação que sobrou (a página voltou do histórico com os campos habilitados). |
| `enviarAoMudar` | Ao mudar a caixa, envia o formulário pelo botão indicado no atributo. |
| `partesDoHorario` | Separa o que foi digitado em hora e minuto (h, H, ponto e vírgula valem como dois-pontos). |
| `formatarHorario` | Máscara do horário: "21h30" vira "21:30", "9" vira "09:" e o ":" entra depois da hora (menos apagando). |
| `completarHorario` | Completa ao sair do campo: H vira 0H:00, HH vira HH:00 e HH:M vira HH:M0. |
| `somarHorario` | Soma `passo` à hora (0 a 23) ou ao minuto (0 a 59), com volta. |
| `marcarHorario` | Marca o campo como válido ou não e mostra a dica de erro ligada por aria-describedby. |
| `conferirHorario` | Confere o campo: vazio ou HH:MM válido passa; o resto marca aria-invalid e mostra a dica. |
| `enviarHorario` | Enter: envia pelo primeiro botão visível do próprio formulário ("Salvar"), se o horário é válido. |
| `moverHorario` | Setas: soma ou subtrai 1 na parte do cursor (com Shift, 10 minutos); nunca envia sozinho. |
| `teclaDoHorario` | Teclas do campo: Enter envia, setas mexem no horário. |
| `digitarHorario` | Digitando ou colando: aplica a máscara e marca o erro quando os 5 caracteres não formam um horário. |
| `mascararHorario` | Liga a máscara a um campo de horário: completa e confere ao sair; só o Enter envia (pelo "Salvar"). |
| `iniciarFormularios` | Liga tudo o que os formulários da página precisam. |

### `src/storio_archiver/web/static/js/gravacao.js`

| Função ou método | Resumo |
|---|---|
| `iniciarGravacao` | Liga a Gravação aos eventos: cada FLOW redesenha o estado e cada LOG_LINE entra no console. |

### `src/storio_archiver/web/static/js/log.js`

| Função ou método | Resumo |
|---|---|
| `iniciarLog` | Liga a página Log aos eventos (o tópico log só vem quando a página está ao vivo). |

### `src/storio_archiver/web/static/js/monitor.js`

| Função ou método | Resumo |
|---|---|
| `textoDaLinha` | Texto de uma das quatro linhas no idioma da página (sem tradução, o português do retrato). |
| `aplicarMonitor` | Aplica o retrato do monitor nos elementos [data-monitor]; os blocos só se o conteúdo mudou. |
| `consultar` | Consulta o monitor uma vez; 401 leva para a entrada e 404 (debug desligado) para de consultar. |
| `iniciarMonitor` | Liga o Monitor P5: eventos de estado para o menu e a consulta de 1 s enquanto a aba está visível. |

### `src/storio_archiver/web/static/js/teclado.js`

| Função ou método | Resumo |
|---|---|
| `atalhosLigados` | Lê se os atalhos de uma tecla estão ligados neste navegador (sem armazenamento, ligados). |
| `guardarLigados` | Guarda a escolha da caixa «Atalhos de uma tecla ligados». |
| `digitando` | Diz se o foco está num lugar em que a tecla é texto (campo, seleção, área de texto, editável). |
| `destinoDe` | Endereço do menu para a letra depois do "g"; só se o item existe e está ligado (o Monitor, só com debug). |
| `abrirAtalhos` | Abre o diálogo de atalhos (a caixa de desligar mora nele). |
| `tratarAtalho` | Trata a tecla de atalho; devolve true se usou a tecla. |
| `ligarAtalhos` | Liga os atalhos de uma tecla no documento. |
| `botoesDaTabela` | Botões de seleção das linhas da tabela, na ordem. |
| `focarLinha` | Põe a parada de tabulação (e, se pedido, o foco) no botão escolhido. |
| `proximaLinha` | Próxima posição para a tecla (setas, PageUp/PageDown, Home e End), ou null se a tecla não é da tabela. |
| `marcarFoco` | Marca a linha com foco (.linha-foco) e guarda a parada de tabulação nela. |
| `focarDepoisDaCarga` | Foco no botão da âncora só depois da carga: o navegador, ao ir até a âncora, tira o foco dado antes. |
| `ligarTabela` | Liga uma tabela [data-navegavel]: uma parada de tabulação e as teclas de movimento. |
| `iniciarTeclado` | Liga os atalhos e a navegação por teclado dentro da raiz (o documento). |

### `src/storio_archiver/web/static/js/textos.js`

| Função ou método | Resumo |
|---|---|
| `enderecoDosTextos` | Endereço do catálogo com o idioma da página: a resposta fica um dia no cache do navegador e o idioma |
| `carregarTextos` | Lê o catálogo de textos (uma vez por página); falha de rede ou resposta torta dá o catálogo vazio. |
| `formatar` | Troca cada {nome} pelo valor; nome sem valor fica como está. |
| `textoDe` | Texto traduzido de um caminho do retrato ("flow.result.title" lê app.flow.i18n["result.title"]), |
| `descricaoDoCodigo` | Descrição de um código de log no catálogo ("" se não houver). |
| `doisDigitos` | Dois dígitos. |
| `formatarDataHora` | Data e hora de um valor ISO: "27/11/2026 às 14:05" ou "Nov 27, 2026, 2:05 PM"; inválido volta como veio. |

### `src/storio_archiver/web/static/js/varredura.js`

| Função ou método | Resumo |
|---|---|
| `ligarDuploClique` | Duplo clique em uma linha da tabela aciona o botão de seleção da própria linha. |
| `iniciarVarredura` | Liga a Varredura aos eventos e devolve o texto que a pessoa digitava antes de uma recarga. |

### `src/storio_archiver/web/static/js/vivo.js`

| Função ou método | Resumo |
|---|---|
| `lerCaminho` | Lê "flow.result.title" dentro do app; undefined se a parte não veio, null se o caminho passa por null. |
| `verdadeiro` | Regra de "verdadeiro" das convenções: null, false, 0, "", lista vazia e objeto vazio são falsos. |
| `comoTexto` | Texto de um valor do retrato (vazio para null). |
| `textoDeRecarga` | Texto comparado pelo data-recarrega: null vale "false" (aviso sem leitura e aviso falso desenham igual). |
| `aplicarAnel` | Anel de progresso: deslocamento do traço e o número no meio. |
| `aplicarPassos` | Passos do item: feitos antes do atual, o atual e o que falhou. |
| `recarregarDepoisDoDialogo` | Depois de fechar o diálogo: confirmado, o formulário já está indo (a página nova chega); senão, recarrega. |
| `limparPendencia` | Tira a marca de recarga pendente do diálogo que fechou. |
| `recarregarPreservando` | Guarda os campos [data-preserva] e recarrega quando nenhum diálogo estiver aberto. |
| `devolverPreservados` | Devolve aos campos [data-preserva] o que foi guardado antes da recarga. |
| `valorDeMarca` | Valor de data-&lt;nome&gt; para data-marca: texto como está, true/false, "" para null. |
| `aplicarMarca` | data-marca="nome:caminho …": grava data-&lt;nome&gt; com o valor de cada caminho (parte ausente fica). |
| `textoDoElemento` | Texto de data-texto: traduzido pelo catálogo quando há data-traduz e código; senão, o cru. |
| `aplicarAtributo` | Aplica um atributo em um elemento; caminho de parte que não veio fica como está. |
| `aplicarValor` | O efeito de cada atributo do contrato. |
| `aplicarRetrato` | Aplica o retrato em todos os elementos marcados dentro da raiz (as partes ausentes ficam como estão). |
| `textosDaPagina` | Textos da conexão lidos da raiz da página (data-t-\*). |
| `separarLote` | Separa um lote: o último retrato de cada parte (com o seq do FLOW que trocou de execução) e as linhas. |
| `ligarAoVivo` | Liga a página aos eventos: aplica cada retrato, entrega as linhas de log e cuida do reset. |

## Eventos

Publicados no barramento (`bus.publish`), com o tópico que o navegador assina:

| Tipo | Tópico | Quem publica |
|---|---|---|
| `FLOW` | `state` | `storio_archiver.services.archive_service` |
| `LOG_LINE` | `log` | `storio_archiver.logs.handlers` |
| `SCAN` | `state` | `storio_archiver.services.scan_service` |
| `SCHEDULE` | `state` | `storio_archiver.services.schedule_service` |
| `SETTINGS` | `state` | `storio_archiver.services.settings_service` |
| `TICK` | `tick` | `storio_archiver.app.heartbeat` |
| `TICK` | `tick` | `storio_archiver.app.selftest` |
| `WARNINGS` | `state` | `storio_archiver.services.hub` |

Eventos do fluxo de gravação (vão dentro do `FLOW`, no campo `event`):

| Evento | Onde está |
|---|---|
| `LOG` | `storio_archiver.archive.events` |
| `START` | `storio_archiver.archive.events` |
| `START_ITEM` | `storio_archiver.archive.events` |
| `SCANNING` | `storio_archiver.archive.events` |
| `JOB_SUBMITTED` | `storio_archiver.archive.events` |
| `JOB_PROGRESS` | `storio_archiver.archive.events` |
| `ITEM_COMPLETE` | `storio_archiver.archive.events` |
| `WAITING_SCHEDULE` | `storio_archiver.archive.events` |
| `FINISHED` | `storio_archiver.archive.events` |

## Códigos de log

| Código | Nível | Descrição |
|---|---|---|
| `APP-START` | `INFO` | O app foi aberto. |
| `APP-STOP` | `INFO` | O app foi encerrado. |
| `APP-ERROR` | `ERROR` | Erro inesperado no app. |
| `APP-UNCAUGHT` | `CRITICAL` | Exceção sem tratamento (o app pode ter caído). |
| `APP-PREV-UNCLEAN` | `WARNING` | A sessão anterior não terminou normalmente (queda, fechamento forçado ou desligamento). |
| `APP-PREV-CRASH` | `ERROR` | Falha nativa registrada na sessão anterior. |
| `APP-ALIVE` | `DEBUG` | Sinal de vida do app (a cada 5 minutos). |
| `APP-WINDOW` | `DEBUG` | Evento da janela própria. |
| `APP-INSTANCE-BUSY` | `WARNING` | Já existe uma instância aberta para esta pasta de dados. |
| `CONFIG-LOADED` | `INFO` | Configuração lida. |
| `CONFIG-MISSING` | `WARNING` | O arquivo config.ini não foi encontrado. |
| `CONFIG-INVALID` | `WARNING` | Um valor do config.ini é inválido; o padrão foi usado. |
| `CONFIG-CHANGED` | `INFO` | Configuração alterada. |
| `CONFIG-UNREADABLE` | `WARNING` | O config.ini não pôde ser lido; valem os padrões. |
| `LOG-LEVEL-CHANGED` | `INFO` | Nível de log de um destino alterado. |
| `LOG-ROTATE-FAIL` | `WARNING` | Não foi possível girar um arquivo de log; a gravação continua no mesmo arquivo. |
| `LOG-WRITE-FAIL` | `WARNING` | Não foi possível gravar em um arquivo de log; as linhas deste destino estão sendo perdidas. |
| `LOG-SETUP-WARN` | `WARNING` | Problema ao montar o log. |
| `P5-BATCH` | `DEBUG` | Lote Tcl executado no nsdchat. |
| `P5-BATCH-NOTE-FAIL` | `DEBUG` | O registro do lote falhou. |
| `P5-BATCH-SIMULATED` | `DEBUG` | Lote não enviado (simulação). |
| `P5-COMPLETION-CHECK` | `INFO` | Consultando a conclusão do job. |
| `P5-COMPLETION-CODE` | `INFO` | Código de conclusão recebido. |
| `P5-COMPLETION-FAILURE` | `ERROR` | O job terminou com falha. |
| `P5-COMPLETION-PARSE` | `DEBUG` | Linha lida como conclusão. |
| `P5-COMPLETION-QUERY-FAIL` | `ERROR` | Consulta da conclusão falhou. |
| `P5-COMPLETION-SUCCESS` | `SUCCESS` | O job terminou com sucesso. |
| `P5-COMPLETION-UNKNOWN` | `ERROR` | Conclusão não identificada. |
| `P5-COMPLETION-WARNING` | `WARNING` | O job terminou com alertas. |
| `P5-CONN-FAIL` | `ERROR` | O servidor P5 não respondeu. |
| `P5-CONN-OK` | `SUCCESS` | Conectado ao servidor P5. |
| `P5-CONN-PARSE` | `DEBUG` | Linha lida como endereço do servidor. |
| `P5-CONN-SIMULATED` | `INFO` | Verificação de conexão simulada. |
| `P5-LOCAL-EXCEPTION` | `ERROR` | Exceção ao executar o nsdchat local. |
| `P5-LOCAL-EXIT-ERROR` | `ERROR` | O nsdchat local saiu com erro. |
| `P5-LOCAL-RUN` | `DEBUG` | Executando o nsdchat local. |
| `P5-MON-CYCLE` | `DEBUG` | Telemetria do ciclo calculada. |
| `P5-MON-DONE` | `INFO` | O job chegou ao estado final. |
| `P5-MON-PARSE` | `TRACE` | Linha de telemetria interpretada. |
| `P5-MON-DRIVE-BUSY` | `WARNING` | P5 parado: drives do pool em uso. |
| `P5-MON-RUNNING` | `INFO` | Job gravando (aviso periódico). |
| `P5-MON-SIM-DONE` | `SUCCESS` | Gravação simulada concluída. |
| `P5-MON-SIM-PROGRESS` | `INFO` | Progresso da gravação simulada. |
| `P5-MON-SIM-START` | `INFO` | Gravação simulada iniciada. |
| `P5-MON-START` | `INFO` | Monitoramento do job iniciado. |
| `P5-MON-STOPPED` | `WARNING` | Job parado ou cancelado no P5. |
| `P5-MON-TAPE-OK` | `INFO` | P5 voltou a gravar depois de parado. |
| `P5-MON-TAPE-WAIT` | `WARNING` | P5 parado pedindo fita gravável. |
| `P5-MON-TELEMETRY-FAIL` | `WARNING` | Falha ao ler a telemetria. |
| `P5-MON-UNKNOWN` | `INFO` | Job em inicialização no P5. |
| `P5-MON-UNKNOWN-LIMIT` | `ERROR` | Job preso em estado desconhecido. |
| `P5-MON-WAITING` | `INFO` | Job na fila, aguardando fita. |
| `P5-NSDCHAT-FALLBACK` | `WARNING` | nsdchat local não encontrado. |
| `P5-NSDCHAT-FOUND` | `INFO` | Executável nsdchat encontrado. |
| `P5-NSDCHAT-PROBE` | `TRACE` | Caminho do nsdchat testado. |
| `P5-OUTPUT-CLEAN` | `TRACE` | Prompts removidos da saída. |
| `P5-PATH-CONVERTED` | `DEBUG` | Caminho convertido para o P5. |
| `P5-PATH-KEPT` | `DEBUG` | Caminho sem unidade mantido. |
| `P5-STATE-JOB` | `DEBUG` | A etapa da gravação mudou. |
| `P5-STEP` | `DEBUG` | Início ou fim de uma etapa do P5. |
| `P5-SUBMIT-FAIL` | `ERROR` | Falha ao enviar a submissão. |
| `P5-SUBMIT-JOBID-FALLBACK` | `WARNING` | Job ID deduzido por regex. |
| `P5-SUBMIT-NO-JOBID` | `ERROR` | Submissão sem Job ID válido. |
| `P5-SUBMIT-OK` | `SUCCESS` | Job de arquivamento submetido. |
| `P5-SUBMIT-OK-INFERRED` | `SUCCESS` | Job identificado na resposta. |
| `P5-SUBMIT-PARSE` | `DEBUG` | Linha lida como Job ID. |
| `P5-SUBMIT-SIMULATED` | `INFO` | Submissão simulada. |
| `P5-TAPE-NO-POOL` | `INFO` | Plano sem pool; o P5 escolhe a mídia. |
| `P5-TAPE-NO-SPACE` | `ERROR` | Espaço insuficiente no pool. |
| `P5-TAPE-OK` | `SUCCESS` | Fita e espaço verificados. |
| `P5-TAPE-PARSE` | `DEBUG` | Campos lidos da lista do pool. |
| `P5-TAPE-POOL-DISABLED` | `ERROR` | Pool desabilitado no P5. |
| `P5-TAPE-QUERY-FAIL` | `WARNING` | Consulta do pool falhou. |
| `P5-TAPE-SIMULATED` | `INFO` | Checagem de fita simulada. |
| `P5-TRANSCRIPT-BATCH` | `DEBUG` | Lote enviado e resposta crua. |
| `P5-TRANSCRIPT-SAME` | `DEBUG` | Ciclo do monitor sem mudança. |
| `P5-TRANSCRIPT-SIMULATED` | `DEBUG` | Lote simulado, não enviado. |
| `SHEETS-API-FAIL` | `DEBUG` | Chamada à planilha falhou. |
| `SHEETS-API-OK` | `DEBUG` | Chamada à planilha concluída. |
| `SHEETS-APPEND-FAIL` | `ERROR` | Falha ao incluir linhas na planilha. |
| `SHEETS-APPEND-FITS` | `DEBUG` | O grid já comporta as linhas novas. |
| `SHEETS-APPEND-GROW` | `INFO` | Grid da planilha aumentado. |
| `SHEETS-APPEND-NO-AUTH` | `ERROR` | Inclusão sem autenticação. |
| `SHEETS-APPEND-OK` | `SUCCESS` | Linhas incluídas na planilha. |
| `SHEETS-APPEND-ROW` | `TRACE` | Linha montada para inclusão. |
| `SHEETS-APPEND-START` | `INFO` | Gravando linhas novas na planilha. |
| `SHEETS-AUTH-FAIL` | `ERROR` | Falha ao autenticar ou abrir a planilha. |
| `SHEETS-AUTH-FILE-MISSING` | `WARNING` | Arquivo de credenciais não existe. |
| `SHEETS-AUTH-INTERACTIVE-OFF` | `WARNING` | Autenticação pelo navegador desativada. |
| `SHEETS-AUTH-NO-FILE` | `INFO` | Nenhum arquivo de credenciais configurado. |
| `SHEETS-AUTH-OAUTH-BROWSER-OK` | `SUCCESS` | OAuth pelo navegador concluído. |
| `SHEETS-AUTH-OAUTH-FILE-OK` | `SUCCESS` | OAuth com o arquivo concluído. |
| `SHEETS-AUTH-OK` | `SUCCESS` | Aba da planilha aberta. |
| `SHEETS-AUTH-ROUTE` | `DEBUG` | Via de autenticação usada. |
| `SHEETS-AUTH-SA` | `INFO` | Carregando a conta de serviço. |
| `SHEETS-AUTH-SA-FAIL` | `WARNING` | Conta de serviço falhou; tentando OAuth. |
| `SHEETS-AUTH-SA-OK` | `SUCCESS` | Conta de serviço autenticada. |
| `SHEETS-AUTH-START` | `INFO` | Autenticação na planilha iniciada. |
| `SHEETS-COLUMN-RESOLVED` | `DEBUG` | Índice de coluna resolvido. |
| `SHEETS-CSV-FAIL` | `ERROR` | Leitura pública (CSV) falhou. |
| `SHEETS-CSV-OK` | `SUCCESS` | Planilha lida pelo CSV público. |
| `SHEETS-CSV-START` | `INFO` | Tentando a leitura pública (CSV). |
| `SHEETS-JOBID-FAIL` | `ERROR` | Falha ao gravar o Job ID. |
| `SHEETS-JOBID-NO-AUTH` | `WARNING` | Job ID não gravado: sem autenticação. |
| `SHEETS-JOBID-OK` | `SUCCESS` | Job ID gravado na planilha. |
| `SHEETS-NEXT-ROW-DEFAULT` | `DEBUG` | Linha 2 usada sem procurar. |
| `SHEETS-NEXT-ROW-END` | `INFO` | Próxima linha livre no fim da tabela. |
| `SHEETS-NEXT-ROW-FALLBACK` | `WARNING` | Busca da linha livre falhou. |
| `SHEETS-NEXT-ROW-GAP` | `INFO` | Linha livre achada no meio da tabela. |
| `SHEETS-READ-EMPTY` | `WARNING` | A planilha está vazia. |
| `SHEETS-READ-FAIL` | `ERROR` | Falha ao ler a planilha autenticada. |
| `SHEETS-READ-OK` | `SUCCESS` | Planilha lida. |
| `SHEETS-READ-ONLY` | `DEBUG` | Modo somente leitura mudou. |
| `SHEETS-READ-ROWS` | `DEBUG` | Quantidade de linhas lidas. |
| `SHEETS-READ-START` | `INFO` | Lendo a planilha. |
| `SHEETS-STATUS-FAIL` | `ERROR` | Falha ao gravar o status. |
| `SHEETS-STATUS-MATCH` | `DEBUG` | Linha escolhida pela busca do caminho. |
| `SHEETS-STATUS-NO-AUTH` | `WARNING` | Status não gravado: sem autenticação. |
| `SHEETS-STATUS-NOT-FOUND` | `WARNING` | Caminho não encontrado na planilha. |
| `SHEETS-STATUS-OK` | `SUCCESS` | Status gravado na planilha. |
| `SHEETS-STATUS-READ` | `DEBUG` | Status atual da linha consultado. |
| `SHEETS-STATUS-READ-FAIL` | `WARNING` | Consulta do status da linha falhou. |
| `SHEETS-STEP` | `DEBUG` | Início ou fim de uma etapa da planilha. |
| `SHEETS-STEP-RESULT` | `DEBUG` | Resultado de uma etapa da planilha. |
| `SHEETS-VALIDATE-EMPTY` | `WARNING` | Planilha sem dados para validar. |
| `SHEETS-VALIDATE-FAIL` | `ERROR` | Planilha com menos de 2 colunas. |
| `SHEETS-VALIDATE-OK` | `INFO` | Estrutura da planilha validada. |
| `SSH-CLOSED` | `INFO` | Conexão SSH encerrada. |
| `SSH-CONNECT-OK` | `DEBUG` | Conexão SSH aberta. |
| `SSH-CONNECTED-ROOT` | `SUCCESS` | SSH conectado como root. |
| `SSH-CONNECTED-USER` | `SUCCESS` | SSH conectado como usuário comum. |
| `SSH-CONNECTING` | `INFO` | Abrindo a conexão SSH. |
| `LOG-SSH-IDLE` | `WARNING` | Servidor SSH fechou a conexão parada. |
| `SSH-DROP` | `DEBUG` | Conexão SSH inativa descartada. |
| `SSH-EXCEPTION` | `ERROR` | Exceção nos comandos por SSH. |
| `SSH-KEY-SKIP` | `DEBUG` | Tipo de chave sem suporte pulado. |
| `SSH-KEY-TRY` | `DEBUG` | Tentativa de ler a chave privada. |
| `SSH-RETURN` | `DEBUG` | Retorno do nsdchat remoto. |
| `SSH-REUSE` | `TRACE` | Conexão SSH reaproveitada. |
| `SSH-ROOT-CHECK` | `DEBUG` | Verificação de sessão root. |
| `SSH-RUN-DIRECT` | `DEBUG` | nsdchat remoto sem sudo. |
| `SSH-RUN-SEND` | `DEBUG` | Enviando comandos Tcl por SSH. |
| `SSH-STATE` | `DEBUG` | O estado do SSH mudou. |
| `SSH-SUDO-IGNORED` | `INFO` | Opção de sudo ignorada. |
| `SSH-UID-FAIL` | `DEBUG` | UID não verificado por SSH. |
| `WEB-START` | `INFO` | Servidor web iniciado. |
| `WEB-STOP` | `INFO` | Servidor web encerrado. |
| `WEB-LOGIN-OK` | `INFO` | Entrada com senha aceita. |
| `WEB-LOGIN-FAIL` | `WARNING` | Entrada com senha recusada. |
| `WEB-LOGOUT` | `INFO` | Sessão encerrada. |
| `WEB-DENIED` | `WARNING` | Acesso negado a uma rota. |
| `WEB-ACTION` | `INFO` | Ação feita na tela. |
| `WEB-REQUEST` | `DEBUG` | Requisição web atendida. |
| `FLOW-CALL` | `DEBUG` | Início ou fim de uma chamada externa. |
| `FLOW-CALL-RESULT` | `DEBUG` | Retorno de uma chamada externa. |
| `FLOW-CLOSE` | `DEBUG` | Recurso do ciclo fechado. |
| `FLOW-CLOSE-FAIL` | `DEBUG` | Falha ao fechar um recurso do ciclo. |
| `FLOW-CONFIG-SEEN` | `DEBUG` | Mudança de configuração percebida. |
| `FLOW-CONN-FAIL-END` | `ERROR` | Sem conexão com o P5; fluxo encerrado. |
| `FLOW-CONN-FAIL-RETRY` | `WARNING` | Sem conexão com o P5; nova tentativa. |
| `FLOW-CONN-SIMULATED` | `WARNING` | Falha de conexão ignorada na simulação. |
| `FLOW-CONN-START` | `INFO` | Validando a conexão com o P5. |
| `FLOW-CYCLE` | `DEBUG` | Início ou fim de um ciclo. |
| `FLOW-CYCLE-DONE` | `SUCCESS` | Lote concluído. |
| `FLOW-CYCLE-PAUSED` | `INFO` | Lote pausado pelo agendador. |
| `FLOW-CYCLE-SUMMARY` | `DEBUG` | Resumo do ciclo. |
| `FLOW-EVENT` | `TRACE` | Evento do fluxo emitido. |
| `FLOW-FILTER` | `DEBUG` | Linhas escolhidas para o lote. |
| `FLOW-FINAL-STATUS` | `INFO` | Gravando o status final do item. |
| `FLOW-IDLE-RETRY` | `INFO` | Fila vazia; nova checagem em 5 minutos. |
| `FLOW-ITEM` | `DEBUG` | Início ou fim de um item. |
| `FLOW-ITEM-INVALID` | `ERROR` | Caminho vazio ou inválido na linha. |
| `FLOW-ITEM-PARSE` | `DEBUG` | Linha da tabela lida como item. |
| `FLOW-ITEM-SKIPPED` | `WARNING` | Item pulado: status alterado. |
| `FLOW-ITEM-START` | `INFO` | Processando um item da fila. |
| `FLOW-ITEM-SUMMARY` | `DEBUG` | Resumo do item. |
| `FLOW-JOBID-INFERRED` | `WARNING` | Job ID deduzido da resposta do P5. |
| `FLOW-LIVE-STATUS` | `DEBUG` | Decisão da revalidação do status. |
| `FLOW-LOAD-CONFIG` | `INFO` | Carregando a configuração do ciclo. |
| `FLOW-LOCAL-FAIL` | `ERROR` | A validação local falhou. |
| `FLOW-LOCAL-OK` | `SUCCESS` | Pasta local lida. |
| `FLOW-LOCAL-START` | `INFO` | Lendo os arquivos locais. |
| `FLOW-MARK-PROCESSING` | `INFO` | Marcando o item como Processando. |
| `FLOW-NO-WORK` | `SUCCESS` | Nenhum item para processar. |
| `FLOW-PATH-CONVERTED` | `INFO` | Caminho convertido para o P5. |
| `FLOW-PENDING` | `INFO` | Itens pendentes encontrados. |
| `FLOW-RUN` | `DEBUG` | Início ou fim do fluxo. |
| `FLOW-SCAN-MAPPED` | `DEBUG` | Caminho ajustado para este disco. |
| `FLOW-SCAN-MISSING` | `ERROR` | A pasta local não existe. |
| `FLOW-SCAN-MOCK` | `INFO` | Pasta ausente simulada (250 GB). |
| `FLOW-SCAN-OK` | `SUCCESS` | Leitura local concluída. |
| `FLOW-SCAN-START` | `INFO` | Leitura local iniciada. |
| `FLOW-SCAN-STAT-FAIL` | `DEBUG` | Falha ao ler um arquivo local. |
| `FLOW-SCAN-SUMMARY` | `DEBUG` | Resumo da leitura local. |
| `FLOW-SCAN-TICK` | `TRACE` | Progresso da leitura local. |
| `FLOW-SHEET-CONNECT` | `INFO` | Conectando à planilha. |
| `FLOW-SHEET-INVALID-END` | `ERROR` | Planilha ilegível; fluxo encerrado. |
| `FLOW-SHEET-INVALID-RETRY` | `WARNING` | Planilha ilegível; nova tentativa. |
| `FLOW-SHEET-READ` | `INFO` | Lendo a planilha no ciclo. |
| `FLOW-SHEET-SIMULATED` | `INFO` | Escrita na planilha simulada. |
| `FLOW-SHEET-WRITE-FAIL` | `WARNING` | Escrita na planilha falhou. |
| `FLOW-SSH-STATE` | `INFO` | Estado do SSH no ciclo. |
| `FLOW-START` | `INFO` | Fluxo de gravação iniciado. |
| `FLOW-STATE` | `DEBUG` | O estado do fluxo mudou. |
| `FLOW-STEP` | `DEBUG` | Início ou fim de uma etapa do item. |
| `FLOW-STOPPED` | `WARNING` | Fluxo encerrado por pedido de parada. |
| `FLOW-SUBMIT-FAIL` | `ERROR` | A submissão ao P5 falhou. |
| `FLOW-SUBMIT-OK` | `SUCCESS` | Gravação iniciada no P5. |
| `FLOW-SUBMIT-START` | `INFO` | Submetendo a gravação ao P5. |
| `FLOW-TAPE-FAIL` | `ERROR` | Fita ou espaço reprovados. |
| `FLOW-TAPE-OK` | `SUCCESS` | Fita validada. |
| `FLOW-TAPE-START` | `INFO` | Validando fita e espaço. |
| `FLOW-WAIT-RETRY` | `DEBUG` | Espera de 5 minutos iniciada. |
| `SCHED-CHECK` | `TRACE` | Janela do agendador conferida. |
| `SCHED-CHECK-ERROR` | `DEBUG` | Horário do agendador inválido. |
| `SCHED-CYCLE-WAIT` | `INFO` | Lote concluído; agendador segue ativo. |
| `SCHED-DISABLED` | `DEBUG` | Agendador desligado durante a espera. |
| `SCHED-LIMIT` | `WARNING` | Fim da janela; gravação pausada. |
| `SCHED-RESUME` | `SUCCESS` | Janela aberta; execução retomada. |
| `SCHED-TICK` | `TRACE` | Batida do agendador fora da janela. |
| `SCHED-WAITING` | `INFO` | Fora da janela; aguardando o início. |
| `APP-FACTORIES` | `DEBUG` | Fábricas do app montadas. |
| `APP-FACTORY-FLOW` | `DEBUG` | Dependências do fluxo montadas. |
| `APP-FACTORY-READER` | `DEBUG` | Leitor da planilha criado. |
| `APP-FACTORY-SCANNER` | `DEBUG` | Varredura criada. |
| `APP-FACTORY-WRITER` | `DEBUG` | Cliente P5 criado. |
| `CLI-END` | `DEBUG` | Modo de terminal encerrado. |
| `CLI-ERROR` | `ERROR` | Erro inesperado na linha de comando. |
| `CLI-FLOW` | `DEBUG` | Etapa: fluxo de gravação pela CLI. |
| `CLI-FLOW-CRASH` | `ERROR` | O fluxo quebrou com erro inesperado. |
| `CLI-FLOW-END` | `DEBUG` | Fluxo da CLI terminou. |
| `CLI-FLOW-MODE` | `DEBUG` | Modo do fluxo decidido pelos argumentos. |
| `CLI-FLOW-START` | `INFO` | Fluxo de gravação iniciado pela CLI. |
| `CLI-INTERRUPTED` | `WARNING` | CLI encerrada por Ctrl+C. |
| `CLI-MODE` | `DEBUG` | Modo de terminal escolhido. |
| `CLI-SCAN` | `DEBUG` | Etapa: varredura pela CLI. |
| `CLI-SCAN-AUTO-ADD` | `DEBUG` | Inclusão automática na planilha. |
| `CLI-SCAN-MODE` | `DEBUG` | Modo da varredura decidido. |
| `CLI-SCAN-TABLE` | `DEBUG` | Tabela da varredura mostrada. |
| `CLI-SIGNAL-SKIP` | `DEBUG` | Tratador de Ctrl+C não instalado. |
| `CLI-STOP-REQUESTED` | `WARNING` | Parada pedida por Ctrl+C. |
| `SVC-EXPORT-CSV` | `SUCCESS` | CSV da varredura exportado. |
| `SVC-EXPORT-FAIL` | `ERROR` | Falha ao exportar o CSV da varredura. |
| `SVC-INSERT-CRASH` | `ERROR` | A inclusão na planilha quebrou. |
| `SVC-INSERT-DONE` | `SUCCESS` | Linhas incluídas na planilha. |
| `SVC-INSERT-FAIL` | `WARNING` | A planilha recusou a inclusão. |
| `SVC-INSERT-START` | `INFO` | Inclusão na planilha iniciada. |
| `SVC-SCAN-CRASH` | `ERROR` | A varredura quebrou com erro inesperado. |
| `SVC-SCAN-END` | `DEBUG` | Thread da varredura terminou. |
| `SVC-SCAN-START` | `INFO` | Varredura iniciada pela tela. |
| `SVC-SCAN-WATCH-FAIL` | `WARNING` | Falha ao avisar o estado da planilha. |
| `SCAN-CATALOG-CALL` | `DEBUG` | Consulta ao catálogo enviada ao P5. |
| `SCAN-CATALOG-ENTRY-ERROR` | `ERROR` | O P5 devolveu erro para a pasta. |
| `SCAN-CATALOG-EXTRA` | `DEBUG` | Resposta de caminho não pedido. |
| `SCAN-CATALOG-FAIL` | `WARNING` | A consulta ao catálogo falhou. |
| `SCAN-CATALOG-INDEXED` | `INFO` | Pasta achada no catálogo do P5. |
| `SCAN-CATALOG-LINE` | `TRACE` | Linha RESULT interpretada. |
| `SCAN-CATALOG-MOCK` | `INFO` | Consulta ao catálogo simulada. |
| `SCAN-CATALOG-NOT-FOUND` | `INFO` | Pasta fora do catálogo do P5. |
| `SCAN-CATALOG-OK` | `SUCCESS` | Consulta ao catálogo concluída. |
| `SCAN-CATALOG-OUTPUT` | `DEBUG` | Linha solta da saída do nsdchat. |
| `SCAN-CATALOG-SHORT` | `DEBUG` | Linha RESULT incompleta ignorada. |
| `SCAN-CLOSE-FAIL` | `DEBUG` | Falha ao fechar o cliente P5. |
| `SCAN-DONE` | `SUCCESS` | Varredura e comparação concluídas. |
| `SCAN-EXPORT` | `DEBUG` | CSV da varredura montado. |
| `SCAN-INPUT-DUPLICATE` | `DEBUG` | Caminhos repetidos retirados. |
| `SCAN-INPUT-EMPTY` | `WARNING` | Nenhum caminho válido no texto. |
| `SCAN-INPUT-PARSED` | `INFO` | Lista final de pastas montada. |
| `SCAN-PROGRESS` | `TRACE` | Progresso da varredura. |
| `SCAN-RECORD` | `TRACE` | Registro da pasta montado. |
| `SCAN-RESOLVE-CATEGORY` | `INFO` | Pasta de categoria expandida. |
| `SCAN-RESOLVE-CATEGORY-FAIL` | `WARNING` | Categoria sem acesso. |
| `SCAN-RESOLVE-DECISION` | `TRACE` | Regra de resolução escolhida. |
| `SCAN-RESOLVE-KEPT` | `DEBUG` | Caminho mantido como item único. |
| `SCAN-RESOLVE-LOCAL` | `TRACE` | Caminho local consultado no disco. |
| `SCAN-RESOLVE-NAME-TOO-LONG` | `DEBUG` | Nome longo demais; tratado como inexistente. |
| `SCAN-RESOLVE-PROJECT` | `INFO` | Caminho tratado como projeto. |
| `SCAN-RESOLVE-ROOT` | `INFO` | Raiz de unidade em varredura. |
| `SCAN-RESOLVE-ROOT-DONE` | `INFO` | Projetos da raiz encontrados. |
| `SCAN-RESOLVE-ROOT-FAIL` | `ERROR` | Falha ao listar a raiz. |
| `SCAN-RESOLVE-SUBDIRS-FAIL` | `WARNING` | Falha ao listar subpastas. |
| `SCAN-RUN-FAIL` | `ERROR` | A varredura falhou. |
| `SCAN-SELECT` | `DEBUG` | Seleção da varredura alterada. |
| `SCAN-SHEET-INDEX` | `DEBUG` | Índice da planilha montado. |
| `SCAN-SHEET-ROW-SKIP` | `TRACE` | Linha da planilha fora do índice. |
| `SCAN-SORT` | `DEBUG` | Tabela da varredura ordenada. |
| `SCAN-STATS-FAIL` | `DEBUG` | Erro ao medir a pasta. |
| `SCAN-STATS-ITEM` | `TRACE` | Pasta medida no disco. |
| `SCAN-STATS-MISSING` | `TRACE` | Pasta não existe no disco. |
| `SCAN-STATS-POOL-FALLBACK` | `DEBUG` | Pool falhou; medição em sequência. |
| `SCAN-STEP` | `DEBUG` | Início ou fim de uma etapa da varredura. |
| `SCAN-TRACKER-ACTION` | `TRACE` | Ação do rastreador P5 trocada. |
| `APP-CLOSE-ASKED` | `INFO` | Fechar a janela com gravação pediu confirmação. |
| `APP-CLOSE-WITH-FLOW` | `WARNING` | App encerrado com gravação em andamento. |
| `SVC-AUTOSTART` | `SUCCESS` | Início automático pelo agendador. |
| `SVC-AUTOSTART-SKIP` | `WARNING` | Início automático pulado: sem config.ini. |
| `SVC-AWAKE-FAIL` | `WARNING` | Falha ao manter o computador acordado. |
| `SVC-FLOW-ABORT` | `ERROR` | O fluxo foi interrompido à força. |
| `SVC-FLOW-CRASH` | `ERROR` | O fluxo quebrou com erro inesperado. |
| `SVC-FLOW-END` | `DEBUG` | Thread do fluxo terminou. |
| `SVC-FLOW-EVENT-FAIL` | `ERROR` | Um evento do fluxo não pôde ser aplicado. |
| `SVC-FLOW-READONLY-ACCEPTED` | `WARNING` | Gravação real aceita com a planilha em somente leitura. |
| `SVC-FLOW-START` | `INFO` | Fluxo de gravação iniciado. |
| `SVC-FLOW-STOP` | `WARNING` | Parada do fluxo pedida. |
| `SVC-SCHED-ARM` | `INFO` | Gravação programada pela tela (agendador). |
| `SVC-SCHED-CANCEL` | `WARNING` | Gravação programada cancelada pela tela. |
| `SVC-SCHED-RUN-NOW` | `WARNING` | Agendador desligado com gravação programada: segue agora. |
| `SVC-SCHED-SAVE-ONLY` | `INFO` | Agendador salvo sem programar a gravação. |
| `SVC-SNAPSHOT-FAIL` | `ERROR` | Uma parte do retrato do app falhou. |
| `SVC-CONFIG-INVALID` | `WARNING` | Valor recusado nas configurações (linha do legado). |
| `SVC-CONFIG-LOG-REVERT` | `INFO` | O nível do log voltou ao padrão. |
| `SVC-CONFIG-NOTE` | `INFO` | Linha [CONFIG] do legado: opção alterada pela tela. |
| `SVC-CONFIG-OPEN-FAIL` | `WARNING` | Não foi possível abrir a pasta de dados. |
| `SVC-CONFIG-PASSWORD` | `INFO` | Senha de acesso pela rede criada, trocada ou removida. |
| `SVC-CONFIG-PUBLISH-FAIL` | `WARNING` | Não foi possível publicar as configurações. |
| `SVC-CONFIG-SET` | `INFO` | Configuração alterada pela tela. |
| `SVC-IMPORT` | `INFO` | Importação do Bufalos avaliada. |
| `SVC-IMPORT-FAIL` | `ERROR` | A importação do Bufalos parou no meio. |
| `SVC-SUPPORT-ZIP` | `INFO` | Arquivo de suporte gerado. |
| `SVC-TLS-FAIL` | `ERROR` | Não foi possível preparar o certificado do HTTPS. |
| `SVC-TLS-NEW` | `INFO` | Certificado do HTTPS gerado. |
| `SVC-TLS-REUSE` | `DEBUG` | Certificado do HTTPS reaproveitado. |
| `WEB-EXPORT-FAIL` | `WARNING` | A exportação da varredura falhou ao montar o CSV. |
