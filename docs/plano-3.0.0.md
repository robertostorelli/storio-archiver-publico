# Plano: Storio-Archiver 3.0.0 (do Bufalos Archiver em Tkinter para HTML + CSS com a marca Storio)

## Contexto

O app legado `legado/Bufalos` (Python + Tkinter; cabeçalho diz 2.1.6, docs descrevem até 2.1.9) arquiva
pastas em fita LTO conversando com o Archiware P5 pelo `nsdchat` (local ou por SSH) e usa uma planilha
Google como fila. Funciona, mas: a tela é Tkinter com mínimo de 1080×680; a regra de negócio está
misturada na tela (`gui.py`, 1314 linhas) e em funções enormes (`run_backup_flow` ~300 linhas,
`monitor_job` ~227, `scan_and_compare` ~240); o log é um arquivo único, sem rotação, sem contexto e
grava senhas; não existe como parar um fluxo.

Pedido: virar **Storio-Archiver** com a identidade do Storio (`docs/identidade-visual.md`), frontend em
**HTML + CSS em bento grid**, responsivo de **800×600 a 8K e ultrawide**, backend em **Python**, **sem
perder funcionalidade** (principalmente a conversa com o P5), código bem separado, índice de funções,
log muito mais verboso, manual de uso e changelog a cada versão.

Suas decisões: abre em **janela própria e pelo navegador** (inclusive de outra máquina, com senha);
**Windows e Mac**; **português e inglês**; **app novo na raiz**, `legado/Bufalos` intacto; versão **3.0.0**.

Todo o legado, o `cli.pdf` (134 páginas) e a marca foram lidos por 11 agentes; este plano foi depois
revisado por 5 revisores independentes (94 achados, todos incorporados abaixo).

## Garantias (o que não muda)

1. **Conversa com o P5 idêntica, byte a byte, no nível do transporte:** argumentos do `nsdchat`, comando
   remoto do SSH, bytes do stdin (`"\n".join(comandos) + "\nexit\n"`), `-s awsock://…` nas mesmas
   condições, `id -u` a cada conexão, ordem create → level → addentry → entries → describe → submit 1,
   quoting com chaves, `catch {puts X}` + `X`, linha `format "P5_MON|…"`, parse pela última linha, remoção
   do prompt `%`, timeouts (SSH 30 s, conexão 15 s), consulta a cada 5 s, limite de 36 ciclos `unknown`,
   sem sudo, ordem dos tipos de chave. Um cliente P5 por ciclo do fluxo e um por varredura, como hoje.
2. **Encoding igual ao de hoje:** Python do pacote fixado em 3.12; no `nsdchat` local o encoding é
   declarado igual ao do legado (página ANSI do Windows via `locale.getencoding()`), SSH em UTF-8
   `replace`. Única diferença permitida no transporte: `CREATE_NO_WINDOW` no Windows (não muda bytes).
3. **Planilha idêntica:** colunas A–H, textos gravados (`Processando`, `Concluido`, `Concluido com
   Alerta`, `Erro`, `erro`, `Estado não identificado`, `AutoLogagem`), ordem das escritas, revalidação
   antes de cada item, linha = índice + 2, regra da primeira linha livre, `USER_ENTERED`, autenticação
   em 3 níveis (conta de serviço → OAuth → CSV público). Os dois cálculos de tamanho (fluxo e varredura)
   continuam separados.
4. **Fluxo idêntico:** eventos `START`, `START_ITEM`, `SCANNING`, `JOB_SUBMITTED`, `JOB_PROGRESS`,
   `ITEM_COMPLETE`, `WAITING_SCHEDULE` (5 flags), `FINISHED`; esperas de 5 s e 300 s com a mesma
   duração; janela que cruza a meia-noite; job nunca abortado pelo fim da janela. **Agendador, horários
   e "Processar Logado" continuam valendo na hora**, lidos nos mesmos pontos do legado (mudar na tela
   afeta o fluxo em andamento).
5. **Configuração idêntica:** o mesmo `config.ini` serve para o app novo e para o legado. Leitura
   "plana" (a chave vale em qualquer seção, sem diferenciar maiúsculas, a última vence), os mesmos
   padrões encadeados (`ssh_host`←`ip`, `ssh_user`←`user`, `ssh_password`←`password`, porta 22,
   `ssh_use_awsock=true`…), os 4 apelidos da credencial Google, `.env` e variáveis
   (`LTO_WRITE_SPEED_MB`, `LTO_FILE_OVERHEAD`, `NSDCHAT_PATH`, `GOOGLE_APPLICATION_CREDENTIALS`). Chaves
   novas têm nomes únicos (`web_*`, `log_*`, `p5_plan_id`, `p5_client`, `path_map_*`).
6. **CLI idêntica:** `--cli`, `--live`, `--dryrun`, `-sheet/--sheet/--dryrun-sheet`, `--ignore-schedule`,
   `--scan`, `--auto-add`, abreviações do argparse e a mesma precedência. `--cli` e `--scan` não sobem
   servidor nem iniciam nada sozinhos.
7. **`ingest.log` com o mesmo formato de linha** e nunca com menos conteúdo que hoje (nível DEBUG).
8. **Nenhum comportamento suspeito do P5 é "consertado" em silêncio** (ver "Pendências").

## Arquitetura

Mesma pilha do `storio-backend`: FastAPI + uvicorn + Jinja2 + traduções em JSON. Sem framework de
frontend, sem etapa de build.

```
Janela pywebview (WebView2 / WKWebView) ─┐
Navegador local ou da rede (senha)       ─┼─► servidor local (127.0.0.1)  páginas HTML + CSS + JS mínimo
                                          │      POST de ações · GET /api/events (cursor; SSE por cima)
                                          ▼
   services/ (1 fluxo, 1 varredura, 1 inclusão por vez) ──► EventBus ──► telas, log, CLI
        │
   archive/ ── p5/ ── sheets/ ── scanner/        config/ (viva)   logs/   core/ (relógio, parada, caminhos)
```

- **Camadas com contrato verificado em teste:** `core` ← `config`, `logs` ← `p5`, `sheets` ← `scanner`,
  `archive` ← `services` ← `web`, `app`. `web` só fala com `services`. Tudo é montado em um único lugar
  (`app/bootstrap.py`): configuração viva, EventBus, relógio, parada, rastreador P5, fábricas de
  transporte e de leitor de planilha (injetados, para testar sem rede).
- **Estado no backend.** Progresso, contadores, resultado e seleção da varredura e último resultado
  final ficam no servidor: recarregar, abrir outra aba ou outra máquina mostra a mesma coisa. Toda regra
  que hoje está na tela (montar `p5_config`, orquestrar a varredura, ordenar, exportar, sucesso do item,
  textos do agendador, formatos) vai para o backend.
- **Ao vivo.** `publish()` nunca bloqueia nem derruba o fluxo. Buffer circular com sequência; contrato
  base é `GET /api/events?since=…` (funciona com qualquer cliente) e o SSE é um transporte fino por cima,
  com retomada, batimento a cada 15 s e uma única conexão por página (fecha quando a aba fica oculta).
  Cliente lento recebe só o último progresso; estado e log em filas separadas.
- **Relógio e esperas injetáveis** (`core/clock.py`): mesmas durações do legado, mas interrompíveis e
  testáveis com relógio falso.
- **Log fora da thread do fluxo** (fila + um gravador único), para a cadência de 5 s do P5 não depender
  de disco nem de navegador.

### Instância única, início automático, parar e encerrar

- **Uma instância por pasta de dados** (arquivo de trava + porta). Abrir de novo só abre a janela ou o
  navegador na instância viva. Dentro do processo, iniciar fluxo, varredura e inclusão na planilha usam
  teste-e-marca atômico; pedido repetido recebe o estado atual (409). Formulários usam POST → redirecionar
  → GET e token de uso único (recarregar ou clicar duas vezes não repete a ação). "Adicionar na planilha"
  envia a lista confirmada no diálogo.
- **Início automático** (agendador ativo): uma vez só, na subida do backend (janela ou `--server`), nunca
  ao abrir uma página; mesma mensagem `[AGENDADOR 24/7]…`, agora visível na tela e no arquivo.
- **Parar (novo):** vale nos pontos seguros (espera do agendador, esperas de 300 s, antes do próximo
  item) e termina com `FINISHED` de status `stopped`. Durante um item fica como "vai parar depois deste
  item" (nunca entre gravar `Processando` e o status final). Não envia cancelamento ao P5. Depois de
  parar, não reinicia sozinho até novo clique ou reabertura.
- **Encerrar:** só pela janela local, com confirmação se houver gravação (novidade; hoje fecha sem
  perguntar). Fechar uma aba nunca encerra o processo. `--server` roda sem janela e encerra por Ctrl+C.
- **Computador acordado:** enquanto houver fluxo ativo, o app impede a suspensão (Windows e Mac), para
  não atrasar a consulta ao P5 nem a janela do agendador.

### Locais de arquivos

Ordem de busca da pasta de dados: `--data-dir` / `STORIO_ARCHIVER_HOME` → **modo portátil** se existir
`config.ini` ao lado do executável (Windows, como hoje) ou ao lado do `.app` → pasta do usuário
(`%APPDATA%\Storio-Archiver`, `~/Library/Application Support/Storio-Archiver`). Lá ficam `config.ini`,
`ingest.log`, `logs/` e a chave Google (caminho relativo resolvido a partir do `config.ini`). Nada é
gravado dentro do pacote. Sem `config.ini`, o app **avisa e oferece "Importar do Bufalos"** (copia o
`config.ini` antigo e a chave que ele cita) em vez de operar com valores embutidos. Em desenvolvimento a
pasta de dados é a raiz do repositório, com `config.ini`, chaves e `logs/` no `.gitignore` da raiz (o
`legado/Bufalos` continua como você decidiu). O CI falha se uma chave privada aparecer fora de `legado/`
ou se o pacote incluir algo de `legado/`.

`config.ini` é gravado por um editor de linhas (troca só a linha alterada; preserva comentários, ordem
e maiúsculas), de forma atômica e com trava. Nada é gravado ao abrir.

### Segurança do acesso pela rede

Padrão: só `127.0.0.1`; a janela entra com token gerado a cada abertura. Rede é opção (`web_lan_access`):

- nasce em **"somente acompanhar"**; `web_lan_allow_control` libera iniciar, parar, varrer e adicionar;
- senha criada na máquina local (hash scrypt); mudar senha, rede e porta só pela janela/loopback;
- toda rota negada por padrão sem sessão (teste percorre todas); sessão em memória, `HttpOnly`,
  `SameSite=Strict`, com expiração; CSRF por token + conferência de `Origin`; checagem de `Host`; limite
  de tentativas; ninguém encerra o app nem dispara OAuth pela rede;
- **HTTPS opcional** com certificado gerado localmente (recomendado quando o controle remoto estiver
  ligado); sem ele o manual e a tela avisam que a senha trafega sem criptografia na rede local.

## Estrutura (app novo na raiz; `legado/` não é tocado)

```
pyproject.toml (Python 3.12, versão lida de __version__)   requirements*.txt   storio-archiver.spec
config.ini.example   .gitignore   CHANGELOG.md   README.md   boas_praticas.md   CLAUDE.md
.github/workflows/ci.yml  build.yml
scripts/  gerar_indice.py  comparar_log.py  capturar_legado.py  e2e/ (Playwright)  build.ps1  build.sh
docs/  manual-de-uso.md  user-guide.md  indice-de-funcoes.md  arquitetura.md  plano-de-log.md
       protocolo-p5.md  paridade-legado.md  pendencias.md  homologacao.md  img/
src/storio_archiver/
  __init__.py (__version__)  __main__.py
  app/       cli.py  bootstrap.py  desktop.py  instance.py
  core/      paths.py  events.py  clock.py  stop.py  formatting.py  winpath.py  awake.py
  config/    loader.py  store.py (viva, com trava)  writer.py  model.py  redaction.py
  logs/      setup.py  levels.py  formatters.py  handlers.py  context.py  timing.py  codes.py  export.py
  p5/        states.py  tracker.py  pathmap.py  client.py
             transport/ base.py  local.py  ssh.py  detect.py
             tcl/ scripts.py  parsers.py
             ops/ connection.py  tape_space.py  submit.py  monitor.py  telemetry.py  completion.py
  sheets/    auth.py  reader.py  writer.py  columns.py  csv_fallback.py  statuses.py  autolog.py
  scanner/   resolver.py  stats.py  catalog.py  sheet_index.py  records.py  service.py  sorting.py  export.py
  archive/   schedule.py  local_scan.py  sheet_updater.py  item.py  flow.py  events.py
  services/  archive_service.py  scan_service.py  settings_service.py  state.py
  web/       server.py  security.py  i18n.py  routes/ (pages, archive, scan, settings, events, monitor, auth)
             locales/en/*.json   templates/   static/css/  static/js/  static/fonts/  static/img/
tests/  golden/  unit/  arquitetura/  web/
```

Regras de código (viram testes): limite de linhas por função e por arquivo (com exceções justificadas
no teste), complexidade ≤ 10 (ruff), toda função e classe com resumo de uma linha em português, sem
função aninhada, importar qualquer módulo não cria arquivo nem abre conexão, contratos de import entre
camadas, nenhum `print`/`sys.stdout` fora de `app/cli.py`.

| Legado | Novo |
|---|---|
| `lto_writer.py`: `run_commands`, `_run_commands_local/ssh`, `_get_ssh_client`, `_detect_nsdchat` | `p5/client.py`, `p5/transport/*` |
| Tcl embutido (conexão, pool, submissão, monitor, conclusão, `check_entry` do scanner) | `p5/tcl/scripts.py` (strings copiadas literalmente) |
| parses (limpeza do `%`, endereço, lista do pool, Job ID, `P5_MON`, `RESULT|`) | `p5/tcl/parsers.py` |
| `monitor_job` | `p5/ops/monitor.py` + `telemetry.py` (velocidade, %, ETA) + `completion.py` |
| `P5Tracker` | `p5/tracker.py` (mesmo snapshot, com trava) |
| `main.run_backup_flow` | `archive/flow.py`, `schedule.py`, `item.py`, `sheet_updater.py`, `local_scan.py` |
| `main.main`, `cli_callback` | `app/cli.py` |
| `scanner.py` / `spreadsheet_reader.py` / `config.py` / `logger.py` | `scanner/*` / `sheets/*` / `config/*` / `logs/*` |
| `gui.py` | telas em `web/`; regras em `services/*`, `scanner/sorting.py`, `scanner/export.py`, `core/formatting.py` |
| `plan_id="10002"`, `client="localhost"` fixos | `p5_plan_id`, `p5_client` com os mesmos padrões (nomes do catálogo ficam literais) |

## Telas (bento grid, marca Storio)

Barra lateral azul-noite com logo Storio + "Archiver", estado (P5/SSH, agendador), menu com ícone + nome,
"Português · English", versão. Ícones SVG de traço 1.8 (novos: fita, gravação, varredura, monitor, log,
planilha, play, parar). Sem emojis; só a primeira letra maiúscula. Tokens da seção 14 do guia, com os
tons unificados (seção 13) e contraste conferido (títulos de coluna e botão principal ajustados para AA).

| Página | Blocos | Legado |
|---|---|---|
| **Gravação** | 4 cartões de número (progresso geral, tamanho/arquivos, velocidade, tempo restante); "Item atual" com anel e passos (conexão → planilha → leitura local → fita → envio → gravando → conclusão); "Ações" (Iniciar gravação real com confirmação; Simular gravação só com debug; Parar; Processar Logado); "Agendador" (liga/desliga, De/Até, Salvar horário); "Configuração carregada"; "Console de log" (só a execução atual, limpo a cada início, como hoje) | aba Gravação |
| **Varredura** | entrada de pastas (texto, "Varrer subpastas de 1º nível", Escanear, Colar, Limpar); progresso; resumo; tabela de 9 colunas (pré-seleção, cores por estado com texto, ordenação pelas mesmas chaves, cabeçalho preso); ações (Selecionar não logadas no P5, Selecionar não cadastradas, Marcar/Desmarcar todas, Exportar CSV, Copiar como tabela, Adicionar selecionadas na planilha) | aba Varredura |
| **Monitor P5** (só com debug) | servidor e volume, ação atual, última atividade, job ativo, últimos comandos (Copiar, com senha mascarada), última resposta, histórico (30) | janela Monitor |
| **Log** | histórico completo paginado, filtro por nível, busca, pausa, nível ao vivo, "Exportar para suporte" (.zip mascarado) | novo |
| **Configurações** | idioma, tamanho da interface, rede e senha, HTTPS, níveis de log, debug, pasta de dados (Abrir pasta); demais chaves em leitura (edição segue no `config.ini`) | parte novo |
| **Ajuda** | manual, versão, novidades | novo |

**Estados desenhados por bloco:** ocioso, preparando, gravando, concluído (verde), concluído com alerta
(amarelo), erro (anel vermelho, passo que falhou marcado); as 4 variantes de espera do agendador; resultado
final como faixa que fica até ser dispensada (mesmo texto do legado, guardada no backend); vazio;
"desconectado do servidor, tentando de novo"; sessão expirada; planilha em modo somente leitura.

Todos os textos e diálogos do legado têm equivalente numerado em `docs/paridade-legado.md`.

### Responsivo: 800×600 até 8K e ultrawide

- **Raiz em `%` (respeita o zoom do navegador e do sistema), tudo em `rem`.** Telas maiores ganham
  **mais colunas e mais blocos visíveis**; degraus leves de tamanho por largura em `em` e a opção
  "Tamanho da interface" (90/100/115/130/150 %) cobrem 4K e 8K sem escala do sistema. Teste garante que
  zoom de 200 % dobra o texto.
- **Bento com áreas nomeadas por página e por faixa** (`grid-template-areas`), sem `dense`, com o HTML na
  ordem de leitura e de teclado. Cartões de número em grade própria 4 → 2 → 1, nunca 3 + 1.
- **Faixas:** < 760 px gaveta (celular, para o acesso pela rede); 760–1099 px **trilho de ícones** de
  64 px com o símbolo do Storio (800×600 continua sendo layout de computador; janela com mínimo
  800×600); ≥ 1100 px barra completa; ≥ 1600 / 2560 / 3840 px mais colunas.
- **Altura baixa** (`max-height`): espaçamento compacto e blocos com rolagem interna (`100dvh` com recuo
  para `100vh`).
- **Ultrawide** (proporção ≥ 21:9 **e** largura ≥ ~2400 px): menu, bento e coluna de log à direita; em
  32:9 a coluna de log tem teto e o bento fica centralizado. Não ativa em janela baixa nem celular deitado.
- **Tabela por prioridade** (container queries, com recuo por `@media`): sempre seleção, pasta, status P5
  e status na planilha; entram tamanho e fita, depois data e tamanho do arquivo, depois caminho. O que
  não couber aparece no detalhe da linha; abaixo de 600 px vira lista de cartões.
- **Boas práticas:** HTML semântico (landmarks, um `h1`, `table` com `aria-sort`, `<dialog>`,
  `<progress>`, região `aria-live` só para troca de passo e a cada 10 %), CSS todo em `@layer`,
  propriedades lógicas, foco visível, `prefers-reduced-motion`, alvo de 42 px, botões que quebram linha
  (textos PT/EN), sem estilo ou script inline (CSP: `default-src 'self'; style-src 'self'; script-src
  'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'`).
- **Motores suportados:** Windows 10/11 com WebView2; macOS 13+. Abaixo disso, ou sem WebView2, o app
  abre no navegador padrão com aviso.

### HTML + CSS e o JavaScript mínimo (com honestidade)

Páginas e estilo são HTML + CSS puros. **Funciona sem JavaScript, por formulário:** iniciar, simular,
parar, agendador, Processar Logado, varrer, selecionar, ordenar, exportar, adicionar, confirmar (página
de confirmação devolvida pelo servidor), trocar idioma. **Precisa de JavaScript (pequeno, sem
biblioteca):** o "ao vivo" (progresso, log e monitor sem recarregar), máscara do horário enquanto
digita, diálogos sobre a página, copiar/colar. Sem JS a página mostra o estado do momento e tem "Atualizar".

### Arquivo e área de transferência por modo

| Ação | Janela | Navegador local | Navegador pela rede (HTTP) |
|---|---|---|---|
| Exportar CSV (mesmo formato: `;`, UTF-8 com BOM, selecionadas ou todas) | salvar como… | download | download |
| Copiar tabela / comandos Tcl | copia direto | copia direto | caixa de texto selecionada para Ctrl+C |
| Colar pastas | botão Colar | botão Colar | Ctrl+V no campo (botão vira dica) |

## Plano de log (bem mais verboso)

Base no `logging` do Python, árvore `storio.archiver.{p5,ssh,sheets,scanner,flow,scheduler,web,config,ui}`;
bibliotecas (paramiko, gspread, google-auth, uvicorn) passam a ser capturadas.

| Destino | Padrão | Conteúdo |
|---|---|---|
| `ingest.log` | DEBUG | formato de hoje (`dd-mm-aaaa - HH-MM-SS -> [NÍVEL] msg \| [DEV: …]`); código e `run_id` dentro do `[DEV: …]`; rotação tolerante a falha |
| `logs/storio-archiver.jsonl` | DEBUG | uma linha JSON por evento: hora com ms e fuso, sequência, nível, módulo, função, linha, thread, código, `run_id`, ciclo, item, linha da planilha, caminho, `job_id`, estado SSH, estado do job, duração |
| `logs/p5-transcricao.log` | DEBUG | cada lote enviado ao nsdchat e a resposta crua (nº do lote, transporte, bytes, duração, saída); no monitor, lote completo na 1ª vez e quando a resposta muda, o resto em resumo |
| Console da Gravação | até DEBUG | como hoje, limitado a 2.000 linhas na tela |
| Página Log | filtro | TRACE só com debug |
| Terminal (CLI) | INFO | formato atual |

- **Níveis:** TRACE, DEBUG, INFO, SUCCESS, WARNING, ERROR, CRITICAL. Mudar o nível pela tela vale na
  hora, fica registrado e pode voltar ao padrão sozinho. Rotação por tamanho e retenção em todos os arquivos;
  tabela de volume estimado por hora no `docs/plano-de-log.md`. Avisos repetidos em laço são agrupados.
- **Passa a ser registrado:** cabeçalho de sessão (versão, sistema, Python, pasta de dados, modo,
  argumentos, configuração mascarada); início, fim e duração de cada etapa; cada troca de `SSHState` e
  `LTOJobState`; cada chamada à planilha (método, linha, duração, resultado); cada passo do SSH (método
  de autenticação, tipo de chave, verificação de root); cada decisão de parse (qual linha virou Job ID e
  por quê; de onde vieram velocidade, % e ETA); batidas do agendador; resumo por item e por ciclo; ações
  feitas na tela (quem, de onde); mudanças de configuração (antes → depois); requisições web; exceções
  com traceback.
- **Segredos mascarados em todos os destinos** (senhas, `awsock://usuário:senha@`, chave privada, ID da
  planilha, e-mail da conta de serviço), inclusive no .zip de suporte.
- **Códigos estáveis** (ex.: `P5-SUBMIT-OK`) catalogados com nível, campos e destino. Mensagens atuais
  mantêm o texto; a interface é bilíngue e as linhas técnicas ficam em português (a página Log em inglês
  mostra a descrição traduzida do código).

## Melhorias incluídas na 3.0.0 (não alteram a conversa com o P5 nem a planilha)

Parar; instância única; confirmação ao encerrar; senhas e ID da planilha fora de logs e tela; mensagens
da tela ([CONFIG], [VARREDURA]…) também no arquivo; `config.ini` preservando comentários; importação do
Bufalos; erros silenciosos tratados (divisão por zero, `None` na exportação); horário validado ao salvar
(uma gravação por mudança); estado preservado ao recarregar; computador acordado durante o fluxo; código
morto removido e listado. Diferenças declaradas no changelog: `debug=false` e a pasta `output/` não são
mais criados sozinhos; `openpyxl` sai das dependências (não era usado).

## Pendências: comportamentos preservados como estão (você decide depois)

Em `docs/pendencias.md`, cada uma com a evidência (linha do código + página do `cli.pdf`). **Três ganham
aviso na tela já na 3.0.0**, sem mudar o comportamento:

1. **Varredura considera "arquivado" quando obtém o identificador da pasta**, sem consultar o status no
   catálogo (o `cli.pdf` diz que esse identificador não prova nada). Aviso fixo na Varredura e destaque
   nas linhas sem fita nem data.
2. **Job ID deduzido por regex** quando a submissão não devolve um número limpo (pode pegar "2024" do
   caminho). Vira aviso persistente no item e código de log próprio.
3. **Planilha em modo somente leitura (CSV público):** jobs são gravados sem atualizar a planilha. Aviso
   vermelho e confirmação extra para iniciar em modo real.

Demais: `stopped` tratado como final; monitor sem limite quando o status vem vazio ou a consulta falha;
formato do `awsock` diferente da documentação; checagem de fita que aprova quando não consegue consultar;
nenhum `geterror`; `--scan` da CLI sempre em simulação do lado do P5; `erro` × `Erro`; reprocessamento
sem fim em simulação com agendador; linhas duplicadas ao adicionar itens já cadastrados; linha livre no
meio da tabela; Job ID decimal no modo CSV; casamento por nome de pasta; chave do servidor SSH aceita
sem conferir; varredura e gravação simultâneas na mesma sessão P5; `--sheet` grava `Concluido` e job
`99999` de verdade na planilha.

## Documentação, versões e índice

- `docs/manual-de-uso.md` (pt-BR) e `docs/user-guide.md` (en-US), com capturas geradas por script; a
  página Ajuda mostra o manual.
- `CHANGELOG.md` (Keep a Changelog + versão semântica): 2.0.0–2.1.9 reconstruído das docs do legado (sem
  datas, porque não existem) e a 3.0.0 com pré-lançamentos. Versão em um só lugar (`__version__`).
  Testes cobram: entrada da versão no changelog, versão no manual e na Ajuda, mudança em `src/` com
  entrada em "Não lançado".
- `docs/indice-de-funcoes.md` gerado por `scripts/gerar_indice.py`: módulo → classe → função (nome
  qualificado, assinatura, resumo), mais rotas web, funções JS, eventos e códigos de log. Teste falha se
  estiver desatualizado ou faltar resumo.
- `docs/paridade-legado.md`: matriz numerada (item do legado com arquivo:linha → equivalente novo →
  teste ou passo de homologação). Um teste falha se houver linha sem evidência, e um script confere que
  todo botão, caixa e diálogo do `gui.py` está na matriz.
- `docs/arquitetura.md`, `plano-de-log.md`, `protocolo-p5.md`, `pendencias.md`, `homologacao.md`.
- `boas_praticas.md` ganha: consultar o índice antes de mexer; changelog, manual e índice no mesmo commit
  da mudança; corte de versão na passagem `dev` → `main`; regras de modularidade e de CSS em camadas; o
  executável é gerado pelo CI (substitui a regra do legado de compilar a cada alteração).

## Marcos (commits na `dev`; `main` e `release` só quando você pedir)

| Marco | Entrega | Você consegue testar |
|---|---|---|
| **M0 — esqueleto que anda** | pacote, pasta de dados, log, uma página com evento ao vivo, janela, `--server`, CLI de eco, instância única, CI e build de Windows e Mac | baixar e abrir em 10 minutos: janela abre? outra máquina entra com senha? firewall? no Mac, SSH e volume? |
| **M1 — 3.0.0-alpha.1** | `config/`, `p5/`, `sheets/`, `scanner/`, `archive/`, CLI completa, todos os testes golden | usar pela linha de comando com o mesmo resultado do legado (o legado segue em produção) |
| **M2 — alpha.2** | servidor, ações, eventos ao vivo, segurança de rede, telas simples (Gravação primeiro) | operar pela janela e pelo navegador |
| **M3 — beta.1** | bento, responsivo completo, todos os estados, dois idiomas, acessibilidade | interface final em qualquer tela |
| **M4 — 3.0.0** | manual, índice, paridade fechada, ícones, homologação completa | versão para produção |

Pacote: PyInstaller em pasta (`onedir`), dois executáveis sobre a mesma base (`Storio-Archiver` com
janela e `storio-archiver-cli` com terminal), sem UPX; no Mac `.app` para Apple Silicon e Intel, com as
descrições de permissão de rede local e de volumes. Daqui não consigo compilar `.exe` nem `.app`: o
GitHub Actions gera e eu confiro o resultado.

## Verificação

- **Golden legado × novo** (prova da garantia 1): o legado roda isolado em subprocesso, a partir de uma
  cópia só de `src/*.py`, com `config.ini` sintético (endereços inválidos, ID falso), relógio falso e
  **rede bloqueada** (qualquer conexão real derruba o teste). Compara: bytes de argv e stdin por chamada;
  sequência de conexões; escritas na planilha; eventos com conteúdo; snapshots do rastreador P5; linhas
  herdadas do `ingest.log`; durações de espera. Corpus: caminhos com espaço, acento (NFC e NFD), `{ } [ ]
  $ ; | \ "`, barra final, UNC, sem letra de unidade; Job ID vazio, `(Manual) 11267`, `11267.0`;
  respostas vazias, só `%`, CRLF, erro Tcl com números, várias linhas `P5_MON`, pool com espaço,
  saída ≠ 0, queda do SSH no meio, os 4 códigos de conclusão, 36 e 37 ciclos `unknown`.
- **Golden do carregador de config** (vários `config.ini`: chave em seção trocada, vazia, faltando, senha
  com `%`) e **tabela-verdade da CLI** (todas as combinações de argumentos), ambos contra o legado.
- **Unidade:** porta dos 8 testes de `test_v2_features.py`; agendador (meia-noite, limites); mudança de
  agendador e Processar Logado com o fluxo em andamento; planilha com linhas vazias e colunas trocadas;
  exportação CSV byte a byte; máscara de segredos; formato de cada linha do `ingest.log`; concorrência
  (dois inícios, duas inclusões); parar em cada ponto seguro.
- **Arquitetura:** limites de tamanho, resumo obrigatório, contratos de import, import sem efeito
  colateral, CSS só em camadas, índice e matriz de paridade em dia, changelog e versão.
- **Web:** todas as rotas sem sessão são negadas; CSRF; senha; modo somente acompanhar; cursor e SSE;
  HTML válido (um `h1`, ids únicos, sem inline, sem erro de CSP); paridade de traduções e teste com
  textos 35 % mais longos.
- **Navegador (Playwright):** fluxo completo em simulação com planilha falsa (iniciar, anel a 100 %,
  parar, varrer, selecionar, exportar, adicionar) com e sem JavaScript; capturas e checagens automáticas
  (sem rolagem horizontal, botões principais visíveis, letra efetiva ≥ 14 px, alvo ≥ 42 px, contraste AA
  com axe) em 784×530 (janela em 800×600), 800×600, 1024×768, 1280×600, 1366×768, 1920×1080, 1920×800,
  2560×1080, 3440×1440, 5120×1440, 3840×2160 e 7680×4320 (com escala 1, 2 e 3), 390×844 e 844×390; zoom
  de 200 %; 7 abas abertas; origem que não é localhost. WebKit também no CI.
- **Só você consegue verificar** (roteiro numerado em `docs/homologacao.md`, com critério de aceite): P5
  real e SSH, Google Sheets real, janela, executáveis, firewall, Gatekeeper do Mac. Ordem: simulação →
  `--sheet` **somente em uma aba de teste** → uma pasta pequena em modo real → `scripts/capturar_legado.py`
  grava a conversa do legado com o P5 e `scripts/comparar_log.py` compara com a transcrição do app novo.

## Em aberto (não bloqueia o início)

- **Assinatura dos executáveis:** sem conta Apple Developer e sem certificado de código do Windows, o
  Mac pede liberação manual a cada versão e o Windows mostra aviso do SmartScreen. Começo sem assinatura,
  com o passo a passo no manual; se a Storio tiver as contas, entra no workflow.
- **Custo do CI:** testes em Linux a cada push na `dev`; Windows e Mac só sob demanda, em PR para `main`
  e em tag (minutos de Mac custam mais em repositório privado).

## Arquivos de referência

- Legado: `legado/Bufalos/src/{lto_writer,main,scanner,spreadsheet_reader,config,logger,gui}.py`,
  `test_v2_features.py`, `p5archive.txt`, `instrucoes`, `cli.pdf`, `BufalosArchiver.spec`.
- Marca: `docs/identidade-visual.md`; `storio-backend/src/storio_backend/static/{site.css, site.js,
  storio-logo-app.png, icon.png, fonts/}`, `templates/{_icons.html, app.html, base.html, workspace.html}`,
  `i18n.py` e `locales/` (mesmo padrão de tradução).
