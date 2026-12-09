# Pendências: comportamentos preservados que esperam a sua decisão

O marco M1 portou o backend do Bufalos Archiver **sem mudar comportamento**. Isso inclui os
comportamentos suspeitos: nenhum foi "consertado" em silêncio. Este documento lista cada um, para você
decidir o que fazer. Enquanto não houver decisão, o app novo se comporta como o legado.

## Como ler

Cada pendência tem um número fixo (`PEND-nn`) e seis campos:

- **Hoje:** o que o legado faz (e o app novo repete).
- **Evidência:** a linha do código do legado, o trecho do manual do P5 (`legado/Bufalos/cli.pdf`,
  "Document revision 01/26, P5 8.0.0") quando houver, e o teste que prova que o comportamento foi
  preservado.
- **Risco:** o que pode dar errado na operação.
- **App novo:** o que ele faz hoje (preserva) e se já avisa no log ou na tela.
- **Recomendação:** a opção que eu indicaria.
- **O que mudaria:** o tamanho da mudança, se você aceitar a recomendação.

Limites do que foi verificado: nada aqui foi testado contra um P5 real, um SSH real ou o Google de
verdade. As afirmações sobre o P5 vêm do manual e da leitura do código; onde só um teste no servidor
responde, está dito. Mudar qualquer item da conversa com o P5 exige um teste golden novo (regra de
`boas_praticas.md`).

## Resumo

| Nº | Pendência | Gravidade | Aviso no app novo |
|---|---|---|---|
| [PEND-01](#pend-01) | Varredura considera "arquivado" quando obtém o identificador da pasta | alta | na tela, no M2 |
| [PEND-02](#pend-02) | Job ID deduzido por regex | alta | log (WARNING) e evento; tela no M2 |
| [PEND-03](#pend-03) | Planilha em modo somente leitura: grava em fita sem atualizar a planilha | alta | log; tela no M2 |
| [PEND-04](#pend-04) | `stopped` tratado como estado final | média | não |
| [PEND-05](#pend-05) | Monitor sem limite quando o status vem vazio ou a consulta falha | média | não |
| [PEND-06](#pend-06) | Formato do `awsock` diferente do manual | média | não |
| [PEND-07](#pend-07) | Checagem de fita aprova quando não consegue consultar | média | log (WARNING) |
| [PEND-08](#pend-08) | Nenhum `geterror`; códigos de conclusão lidos de forma simplificada | média | não |
| [PEND-09](#pend-09) | `--scan` da linha de comando nunca consulta o P5 | média | não |
| [PEND-10](#pend-10) | `erro` × `Erro` | baixa | não |
| [PEND-11](#pend-11) | Reprocessamento sem fim quando a planilha não é atualizada | alta | log (WARNING a cada escrita) |
| [PEND-12](#pend-12) | Linhas duplicadas ao adicionar itens já cadastrados | média | não |
| [PEND-13](#pend-13) | Linha livre no meio da tabela | média | não |
| [PEND-14](#pend-14) | Job ID decimal no modo CSV | baixa | não |
| [PEND-15](#pend-15) | Casamento por nome de pasta | média | log (DEBUG) |
| [PEND-16](#pend-16) | Chave do servidor SSH aceita sem conferir | média | não |
| [PEND-17](#pend-17) | Varredura e gravação ao mesmo tempo na mesma sessão do P5 | média | não |
| [PEND-18](#pend-18) | `--sheet` grava `Concluido` e o job `99999` de verdade | média | aviso no roteiro de homologação |
| [PEND-19](#pend-19) | Conexão aceita qualquer resposta não vazia | média | não |
| [PEND-20](#pend-20) | Lista do pool lida por espaços | média | log (DEBUG) |
| [PEND-21](#pend-21) | Acento decomposto no modo local do Windows | baixa | não |
| [PEND-22](#pend-22) | Caminho sem escape na submissão | baixa | não |
| [PEND-23](#pend-23) | Percentual e tempo restante incoerentes | baixa | não |
| [PEND-24](#pend-24) | Velocidade configurada em zero derruba o monitor | baixa | não |
| [PEND-25](#pend-25) | Tempos de espera do transporte | média | não |
| [PEND-26](#pend-26) | Senha do P5 na linha de comando do `nsdchat` | média | não |
| [PEND-27](#pend-27) | Leituras frágeis da resposta do monitor | baixa | log (DEBUG) |
| [PEND-28](#pend-28) | SSH: saída com erro não fecha a conexão; `sudo` ignorado | baixa | log (INFO) |
| [PEND-29](#pend-29) | Monitor P5: job antigo nunca é limpo; `[Simulação]` se acumula | baixa | não |
| [PEND-30](#pend-30) | Catálogo: índice e cliente fixos; job com KB conta como arquivado | média | não |
| [PEND-31](#pend-31) | Autenticação pode abrir o navegador no modo servidor | média | log (WARNING) em parte |
| [PEND-32](#pend-32) | Colunas "Status" e "Job ID": nome exato e reserva fixa | média | log (DEBUG) |
| [PEND-33](#pend-33) | Leitura da planilha: aba vazia, queda silenciosa para o CSV, URL | baixa | log |
| [PEND-34](#pend-34) | Inclusão na planilha: fórmulas, tamanho e linha 2 sobrescrita | média | não |
| [PEND-35](#pend-35) | Falha de autenticação mantém a aba antiga em uso | baixa | não |
| [PEND-36](#pend-36) | Item pulado: contagens diferentes na tela e no resultado | baixa | não |
| [PEND-37](#pend-37) | Agendador: janela só entre itens; horário inválido libera | média | log (DEBUG) |
| [PEND-38](#pend-38) | Exceção no fluxo: sem `FINISHED`; cliente aberto nas esperas | média | log |
| [PEND-39](#pend-39) | `Y:` sem barra gera caminho colado ao volume | média | não |
| [PEND-40](#pend-40) | Itens já na fila saem pré-selecionados na varredura | média | não |
| [PEND-41](#pend-41) | Dois cálculos de tamanho (a varredura mede menos) | baixa | não |
| [PEND-42](#pend-42) | Planilha na varredura: qual linha vence; cabeçalho repetido derruba | média | não |
| [PEND-43](#pend-43) | Textos da tabela da varredura que enganam | baixa | não |
| [PEND-44](#pend-44) | Entrada e listagem de pastas | baixa | não |
| [PEND-45](#pend-45) | Ordenação e exportação com valores estranhos | baixa | não |
| [PEND-46](#pend-46) | Linha de comando: argumentos e código de saída que não fazem o que parecem | baixa | não |
| [PEND-47](#pend-47) | Início automático em modo real, sem confirmação | média | tela e log, no M2 |
| [PEND-48](#pend-48) | A tela não oferece simulação com planilha nem "ignorar agendador" | baixa | — |
| [PEND-49](#pend-49) | ID da planilha e caminho da credencial no evento `LOG` | baixa | mascarados nos arquivos de log |
| [PEND-50](#pend-50) | A máscara troca a senha em qualquer texto | baixa | — |
| [PEND-51](#pend-51) | Configuração relida a cada uso | baixa | log (DEBUG) |
| [PEND-52](#pend-52) | Respostas do P5 guardadas cruas no rastreador e nos registros | média | não |
| [PEND-53](#pend-53) | Versões de pandas, gspread e paramiko sem fixar | média | — |
| [PEND-54](#pend-54) | Fora do Windows: acentos, compartilhamentos e maiúsculas | média | — |
| [PEND-55](#pend-55) | `test_ssh.py` não foi portado | baixa | — |
| [PEND-56](#pend-56) | Diferenças novas que pedem o seu aceite | — | — |
| [PEND-57](#pend-57) | Textos herdados que confundem na tela nova | baixa | não |

---

## As três mais graves

<a id="pend-01"></a>
### PEND-01 — Varredura considera "arquivado" quando obtém o identificador da pasta

- **Hoje:** para cada pasta, a varredura pede ao P5 o identificador dela no catálogo
  (`ArchiveEntry handle`). Se recebe qualquer identificador, marca a pasta como `indexed` e ela aparece
  como "Logado". O comando que diz se a pasta está mesmo no catálogo (`ArchiveEntry <h> status`) nunca
  é chamado, embora o comentário do próprio código prometa usá-lo (`scanner.py:227`).
- **Evidência:** `scanner.py:268-277`. Manual, p. 78, sobre `ArchiveEntry handle`: "Returns the properly
  formatted archive entry handle … No checking is performed on the file." Manual, p. 80, sobre
  `status`: "indexed — found in the archive index; unknown — not found in the archive index". Preservado:
  `tests/golden/test_p5_golden_mutacao.py::test_mutacao_de_um_caractere_da_proc_do_catalogo_derruba_o_golden`
  e `tests/golden/test_p5_golden_catalogo.py::test_proc_check_entry_e_o_primeiro_comando`.
- **Risco:** se o P5 devolve o identificador para qualquer caminho (é o que o manual descreve), uma
  pasta **nunca arquivada** aparece como "Logado", não é pré-selecionada, não entra na fila e não vai
  para a fita. Alguém pode apagar o original achando que ele está arquivado. Não foi verificado em um P5
  real: só um teste no servidor diz o que ele devolve para uma pasta que nunca foi arquivada.
- **App novo:** preserva; a proc Tcl é a do legado, caractere a caractere. Desde o M2 a página Varredura
  traz o aviso fixo (`warnings.pend01`) e a etiqueta «sem fita nem data» nas linhas arquivadas sem fita e
  sem data, com a contagem em `scan.unproven`
  (`tests/unit/test_services_scan.py::test_sem_fita_nem_data`,
  `tests/web/test_web_varredura.py::test_avisos_da_varredura`). A regra de "arquivado" não mudou.
- **Recomendação:** primeiro, um teste de 5 minutos no P5 real: rodar a varredura sobre uma pasta que
  com certeza nunca foi arquivada e ver se ela aparece como "Logado". Se aparecer, mudar a proc para
  consultar `ArchiveEntry $h status` e só marcar `indexed` quando a resposta for `indexed`.
- **O que mudaria:** uma linha da proc `check_entry` (em `p5/tcl/scripts.py`), o golden do catálogo
  (mudança declarada) e este documento. Pastas hoje mostradas como "Logado" podem passar a "Não Logado".

<a id="pend-02"></a>
### PEND-02 — Job ID deduzido por regex

- **Hoje:** depois de submeter, o app espera o número do job na última linha da resposta. Se a última
  linha não é só dígitos, ele procura, de trás para frente, qualquer número de 4 a 8 dígitos em qualquer
  linha e usa esse número como Job ID. A resposta inclui o eco dos comandos, então o número pode vir do
  caminho (`…/2024/…` vira o job `2024`) ou do plano (`10002`).
- **Evidência:** `lto_writer.py:535-549`. Manual, p. 11: "All CLI commands return an empty result … in
  case of an error"; p. 89, `ArchiveSelection submit`: em falha, devolve texto vazio. Ou seja: quando o
  submit falha, não há número na última linha e o app vai procurá-lo no resto. Preservado:
  `tests/golden/test_p5_golden_operacoes.py::test_job_id_pela_ultima_linha_ou_por_regex`.
- **Risco:** uma submissão que **falhou** é tratada como iniciada. O app grava um Job ID falso na
  planilha e passa a monitorar esse número: se for um job antigo de verdade, o item pode terminar como
  `Concluido` sem ter sido gravado; se não existir, termina como `Estado não identificado` depois de uns
  3 minutos.
- **App novo:** preserva a escolha do número. Avisa: linha WARNING `P5-SUBMIT-JOBID-FALLBACK` e
  `FLOW-JOBID-INFERRED` no log, `P5Client.last_job_id_inferred` e o campo `job_id_inferred` no evento
  `JOB_SUBMITTED` (`tests/golden/test_p5_diferencas.py::test_diferenca_job_id_por_regex_avisa_e_fica_exposto`,
  `tests/golden/test_archive_diferencas.py::test_diferenca_job_id_deduzido_vai_no_evento_do_item`). Desde
  o M2 a Gravação mostra o aviso enquanto durar a execução, com uma linha por job deduzido
  (`flow.inferred_jobs` e `flow.inferred_text`; `tests/unit/test_services_state.py::test_jobs_deduzidos_acumulam_na_execucao`,
  `tests/web/test_web_gravacao.py::test_avisos_da_gravacao`). O número escolhido continua o do legado.
- **Recomendação:** aceitar como Job ID só um número limpo na última linha (o retorno do `set job`).
  Sem isso, chamar `geterror`, registrar o motivo e marcar o item como `Erro`.
- **O que mudaria:** a função `parse_job_id` (uma regra a menos), um comando a mais no lote de submissão
  se o `geterror` entrar, e o golden da submissão. Itens que hoje "passam" com número deduzido
  passariam a falhar com a mensagem do P5.

<a id="pend-03"></a>
### PEND-03 — Planilha em modo somente leitura: grava em fita sem atualizar a planilha

- **Hoje:** se a autenticação no Google falha, a leitura cai para o CSV público da planilha. A fila é
  lida normalmente e o fluxo grava em fita, mas **nenhuma escrita na planilha funciona**: `Processando`,
  o Job ID e o status final não são gravados. Cada escrita tenta autenticar de novo, falha e vira um
  aviso; o fluxo segue.
- **Evidência:** `spreadsheet_reader.py:85-94` (leitura pelo CSV), `spreadsheet_reader.py:100-103`
  (escrita sem credenciais devolve falso), `main.py:150-151` (a falha vira só um aviso). Preservado:
  `tests/golden/test_sheets_golden_leitura.py::test_modo_csv_do_legado_tenta_autenticar_em_cada_escrita`.
- **Risco:** a fita é gravada e a planilha continua dizendo `Processar`. Com o agendador ligado, o
  mesmo item é **submetido de novo ao P5** a cada ciclo (ver [PEND-11](#pend-11)): cópias repetidas em
  fita. Sem o agendador, a pessoa não sabe o que já foi gravado.
- **App novo:** preserva. Sabe quando está nesse modo: `SheetClient.read_only` fica verdadeiro e o log
  registra `SHEETS-CSV-OK` e `SHEETS-READ-ONLY`
  (`tests/golden/test_sheets_golden_diferencas.py::test_diferenca_somente_leitura`,
  `tests/golden/test_sheets_golden_leitura.py::test_novo_marca_somente_leitura_sem_mudar_o_resto`). Cada
  escrita que falha gera o aviso `FLOW-SHEET-WRITE-FAIL`. Desde o M2: aviso vermelho na Gravação assim
  que uma leitura volta em somente leitura (`warnings.pend03`, pelo `SheetWatch`), e a gravação real pela
  tela pede uma confirmação extra com a caixa «Entendi» (`confirm_read_only`)
  (`tests/unit/test_services_archive.py::test_confirmacao_extra_do_pend03`,
  `tests/web/test_web_gravacao.py::test_planilha_somente_leitura_pede_confirmacao_extra`). Limite: o app só
  sabe depois da primeira leitura; no primeiro início da abertura a confirmação extra não aparece, e o
  fluxo não para sozinho. O início automático não passa pela confirmação (PEND-47).
- **Recomendação:** em modo real, **não gravar** quando a planilha está em somente leitura: encerrar com
  erro claro ("sem permissão de escrita na planilha"). A simulação pode continuar usando o CSV.
- **O que mudaria:** uma checagem no começo do ciclo (depois de ler a planilha), um status novo de
  encerramento e o golden do fluxo para esse caso.

---

## Conversa com o P5

<a id="pend-04"></a>
### PEND-04 — `stopped` tratado como estado final

- **Hoje:** o monitor sai do laço quando o status é `canceled`, `terminated` ou `stopped`, e vai
  perguntar o código de conclusão.
- **Evidência:** `lto_writer.py:733`. Manual, p. 121: "stopped — the job is stopping (intermediate
  state)". No exemplo da p. 130, um job cancelado termina com status `completed`. Preservado:
  `tests/golden/test_p5_golden_monitor.py::test_stopped_e_cancelado_ainda_consultam_a_conclusao`.
- **Risco:** a conclusão é consultada com o job ainda parando; a resposta pode vir vazia e o item
  termina como `Estado não identificado`, mesmo que o job conclua em seguida.
- **App novo:** preserva. Sem aviso próprio (a linha de log do legado, em WARNING, continua).
- **Recomendação:** tratar `stopped` como estado de espera (continuar consultando).
- **O que mudaria:** uma palavra em uma lista de estados e o golden do monitor.

<a id="pend-05"></a>
### PEND-05 — Monitor sem limite quando o status vem vazio ou a consulta falha

- **Hoje:** o único limite do monitor é para o status literal `unknown` (36 consultas seguidas; na 37ª
  desiste). Não há limite quando: a consulta falha (rede, SSH); o status vem vazio; o status é uma
  palavra que o app não conhece (`failed`, `suspended`…); ou o job fica na fila para sempre. Uma falha de
  consulta também não zera nem soma o contador de `unknown`.
- **Evidência:** `lto_writer.py:602-605` (falha: espera 5 s e repete), `lto_writer.py:635-641` e
  `lto_writer.py:743-750`. Manual, p. 11: comando com erro devolve resultado vazio, sem exceção.
  Preservado: `tests/golden/test_p5_golden_monitor.py::test_lacos_sem_limite_do_legado` e
  `tests/golden/test_p5_golden_monitor.py::test_limite_de_ciclos_unknown`.
- **Risco:** o fluxo fica preso em um item indefinidamente, sem erro. Como o monitor não é
  interrompível (nem pelo Parar), só fechando o app. Um job que precisa de fita nova fica "na fila" sem
  que ninguém seja avisado (o manual, p. 130, mostra o texto real do report: "pool needs new volume").
- **App novo:** preserva. Cada consulta é registrada (`P5-MON-CYCLE`, DEBUG), então o log mostra o laço.
- **Recomendação:** um teto de tempo configurável para o monitor sem progresso e um aviso quando o
  report disser que o pool precisa de fita.
- **O que mudaria:** contadores novos no monitor, uma chave de configuração e o golden.

<a id="pend-06"></a>
### PEND-06 — Formato do `awsock` diferente do manual

- **Hoje:** o app chama `nsdchat -s awsock://usuário:senha@servidor`: duas barras, sem porta e sem
  identificador de sessão. No modo local, quando o `ip` é `localhost` ou `127.0.0.1`, não passa `-s`.
- **Evidência:** `lto_writer.py:203-204` e `lto_writer.py:319`. Manual, p. 6:
  "awsock:/<user>:<passwd>:<session>@<host>:<port>", com `<port>` "required"; exemplo
  `nsdchat -s awsock:/user:passw@my.host.com:9001`. Manual, p. 9: no Windows, "The call thus must
  always contain the option “-s awsock: ...”". Preservado:
  `tests/golden/test_p5_golden_local.py::test_awsock_so_entra_fora_do_localhost` e
  `tests/golden/test_p5_golden_ssh.py::test_comando_remoto_nas_mesmas_condicoes`.
- **Risco:** o formato atual funciona em produção por SSH, senão nada gravaria. O risco está em mudar:
  qualquer "correção" pode parar a conversa. No modo local do Windows com o P5 na mesma máquina, a
  chamada sem `-s` contraria o manual e pode falhar.
- **App novo:** preserva byte a byte.
- **Recomendação:** não mexer sem um teste no P5 real. Se for testar, experimentar o formato do manual
  com a porta em um servidor de homologação.
- **O que mudaria:** nada por enquanto. Uma mudança futura tocaria duas linhas e todos os goldens de
  transporte.

<a id="pend-07"></a>
### PEND-07 — Checagem de fita aprova quando não consegue consultar

- **Hoje:** a checagem de espaço aprova a gravação quando: a consulta ao pool falha; o plano não tem
  pool; ou o tamanho total do pool vem 0. Quando o plano não tem pool, o app pega o **primeiro pool da
  lista** do servidor (que pode ser de backup) e confere o espaço nele.
- **Evidência:** `lto_writer.py:446-448`, `lto_writer.py:480-483`, `lto_writer.py:494` e
  `lto_writer.py:434`. Manual, p. 35: "ArchivePlan must have the media pool set. Otherwise, the archive
  job configured to use this plan will fail." Preservado:
  `tests/golden/test_p5_golden_operacoes.py::test_fita_aprova_quando_nao_consegue_consultar`.
- **Risco:** a checagem não protege nos casos em que seria mais útil. O job é submetido e falha (ou
  fica na fila) no P5.
- **App novo:** preserva. A falha de consulta gera `P5-TAPE-QUERY-FAIL` (WARNING, herdado) e a leitura
  feita vai para o log (`P5-TAPE-PARSE`).
- **Recomendação:** manter a aprovação quando o P5 não informa tamanho (fitas sob demanda), mas reprovar
  quando o plano não tem pool, como o manual indica.
- **O que mudaria:** uma regra na decisão, um comando Tcl a menos e o golden da fita.

<a id="pend-08"></a>
### PEND-08 — Nenhum `geterror`; códigos de conclusão lidos de forma simplificada

- **Hoje:** o app nunca pergunta ao P5 o motivo de um erro. Na conclusão, `warning` conta como sucesso
  (`Concluido com Alerta`) e `exception` conta como erro total (`Erro`). O app não consulta quais
  arquivos falharam.
- **Evidência:** `lto_writer.py:755-780`. Manual, p. 12, `geterror`: "You should invoke this command
  after getting an empty result string from any CLI command". Manual, p. 117: `warning` — "At least one
  file could not be saved"; `exception` — "parts of the job have failed, but the job may have been
  partially executed successfully". Preservado:
  `tests/golden/test_p5_golden_monitor.py::test_mapa_de_conclusao`.
- **Risco:** (1) erros do P5 chegam como texto vazio e o log não diz o motivo; (2) com `warning`, ao
  menos um arquivo **não foi gravado** e o item entra na contagem de sucesso; (3) com `exception`, parte
  do material foi gravada e a planilha diz só `Erro`.
- **App novo:** preserva. Os textos gravados na planilha são os do legado.
- **Recomendação:** acrescentar `geterror` depois de respostas vazias (só para o log) e, na conclusão
  com `warning` ou `exception`, registrar o `Job <id> protocol` no log.
- **O que mudaria:** comandos a mais nos lotes (mudança no protocolo, com golden novo); nenhum texto da
  planilha muda.

<a id="pend-09"></a>
### PEND-09 — `--scan` da linha de comando nunca consulta o P5

- **Hoje:** em `--scan`, o cliente P5 é criado em simulação sempre (sem `--dryrun` o valor é "não
  informado", que vira simulação). A varredura em si roda como real. Resultado: os comandos são
  "enviados" a um cliente simulado, a resposta é `Mock output for dry run`, e nenhuma pasta aparece como
  arquivada pelo P5. Com `--dryrun`, a varredura usa as regras de teste (caminho com `cliente_b` ou
  `concluido`).
- **Evidência:** `main.py:450-451`. Preservado:
  `tests/golden/test_cli_golden_tabela_verdade.py::test_esquisitice_do_scan_por_extenso`.
- **Risco:** quem usa `--scan --auto-add` inclui na planilha pastas que já estão em fita, porque a
  consulta ao P5 não aconteceu. Só a coluna da planilha protege.
- **App novo:** preserva (garantia de linha de comando idêntica).
- **Recomendação:** fazer o `--scan` consultar o P5 de verdade, a não ser com `--dryrun`.
- **O que mudaria:** uma linha na montagem do cliente e a tabela-verdade da linha de comando.

<a id="pend-10"></a>
### PEND-10 — `erro` × `Erro`

- **Hoje:** caminho vazio ou inválido grava `erro` (minúsculo) na planilha; as outras falhas gravam
  `Erro`.
- **Evidência:** `main.py:288` contra `main.py:319`, `main.py:333` e `main.py:344`. Preservado:
  `tests/golden/test_archive_golden_fluxo.py::test_contagens_e_status_dos_itens`.
- **Risco:** filtros e fórmulas da planilha que diferenciam maiúsculas contam errado.
- **App novo:** preserva; os dois textos estão em `sheets/statuses.py`.
- **Recomendação:** unificar em `Erro`.
- **O que mudaria:** uma constante e o golden desse caso.

<a id="pend-11"></a>
### PEND-11 — Reprocessamento sem fim quando a planilha não é atualizada

- **Hoje:** com o agendador ligado, o fluxo termina um lote, espera 5 minutos e lê a planilha de novo.
  Se o status dos itens não mudou, eles são processados outra vez. Isso acontece (a) em simulação sem
  `--sheet`, que por definição não escreve; e (b) em **modo real**, sempre que a escrita falha: planilha
  em somente leitura ([PEND-03](#pend-03)), falha de rede, cota do Google.
- **Evidência:** `main.py:145-152` (a falha de escrita vira aviso) e `main.py:386-396` (espera 300 s e
  recomeça). Preservado:
  `tests/golden/test_archive_golden_agendador.py::test_reprocessamento_em_simulacao_e_preservado` e o
  cenário de planilha que não grava em
  `tests/golden/test_archive_golden_agendador.py::test_fluxo_com_agendador_igual_ao_legado`.
- **Risco:** em modo real, o mesmo material é **regravado em fita** a cada ciclo, até alguém perceber.
  Em simulação com a tela aberta, o app fica "processando" os mesmos itens para sempre.
- **App novo:** preserva. Cada escrita que falha gera `FLOW-SHEET-WRITE-FAIL` (WARNING).
- **Recomendação:** em modo real, se gravar `Processando` falhar, **não submeter** o item (marcar erro
  no resultado e seguir). Em simulação, lembrar os itens já simulados na execução.
- **O que mudaria:** a etapa "marcar como Processando" passaria a decidir; golden do fluxo para o caso.

<a id="pend-12"></a>
### PEND-12 — Linhas duplicadas ao adicionar itens já cadastrados

- **Hoje:** a inclusão na planilha não confere se a pasta já está lá. Uma pasta cadastrada **sem
  status** aparece na varredura como "Não Cadastrado", sai pré-selecionada e ganha uma segunda linha.
  Incluir duas vezes o mesmo item cria duas linhas.
- **Evidência:** `spreadsheet_reader.py:262-295` (monta e grava sem procurar) e `scanner.py:476` (linha
  sem status fica fora do índice). Preservado:
  `tests/golden/test_sheets_golden_autolog.py::test_comportamentos_estranhos_da_inclusao`.
- **Risco:** a mesma pasta entra duas vezes na fila e é gravada duas vezes.
- **App novo:** preserva.
- **Recomendação:** antes de incluir, pular os caminhos que já existem na coluna A (com qualquer status)
  e dizer quantos foram pulados.
- **O que mudaria:** uma leitura a mais antes da inclusão e o golden da inclusão.

<a id="pend-13"></a>
### PEND-13 — Linha livre no meio da tabela

- **Hoje:** a inclusão começa na primeira linha em que as colunas A e B estão vazias, mesmo que seja no
  meio da tabela e mesmo que as colunas C a H tenham conteúdo. Com mais de um item, as linhas seguintes
  são **sobrescritas**.
- **Evidência:** `spreadsheet_reader.py:220-226` e `spreadsheet_reader.py:285-295`. Preservado:
  `tests/golden/test_sheets_golden_autolog.py::test_primeira_linha_livre_no_legado`; confirmado no nível
  da API do Google em
  `tests/golden/test_sheets_golden_http.py::test_comportamentos_do_gspread_real_no_legado`.
- **Risco:** perda de linhas da planilha quando há uma linha em branco no meio.
- **App novo:** preserva. O log diz quando a linha livre foi achada no meio (`SHEETS-NEXT-ROW-GAP`).
- **Recomendação:** incluir sempre depois da última linha com conteúdo.
- **O que mudaria:** a regra da linha livre e o golden.

<a id="pend-14"></a>
### PEND-14 — Job ID decimal no modo CSV

- **Hoje:** quando a planilha é lida pelo CSV público, a coluna do Job ID vira número com decimal
  (`11267.0`). A varredura manda ao P5 só os dígitos: `112670`, outro job.
- **Evidência:** `spreadsheet_reader.py:89` e `scanner.py:315`. Preservado:
  `tests/golden/test_p5_golden_catalogo.py::test_job_decimal_vira_outro_numero`.
- **Risco:** a varredura consulta o tamanho de um job errado. Se esse job existir e tiver dados, a
  pasta é marcada como arquivada por engano ([PEND-30](#pend-30)).
- **App novo:** preserva.
- **Recomendação:** ler o Job ID como texto e aceitar só a parte inteira.
- **O que mudaria:** uma limpeza na montagem do índice da planilha e o golden do catálogo.

<a id="pend-15"></a>
### PEND-15 — Casamento por nome de pasta

- **Hoje:** quando o caminho inteiro não bate com nenhuma linha da planilha, a varredura casa pelo
  **nome da pasta**. Duas pastas com o mesmo nome em categorias diferentes viram a mesma. Pelo nome
  vale a primeira linha da planilha; pelo caminho, a última.
- **Evidência:** `scanner.py:481-484`, `scanner.py:497` e `scanner.py:541-543`. Preservado:
  `tests/golden/test_scanner_golden_revisao.py::test_o_legado_casa_as_chaves_como_a_revisao_descreve`.
- **Risco:** uma pasta nova herda o status `Concluido` e o Job ID de outra, aparece como "Logado" e não
  é arquivada.
- **App novo:** preserva. O log diz por qual regra cada pasta casou (`SCAN-RECORD`, TRACE).
- **Recomendação:** manter o casamento por nome (ele resolve planilhas com caminho digitado de outro
  jeito), mas mostrar na tabela quando foi por nome.
- **O que mudaria:** um campo a mais no registro da varredura e na tela.

<a id="pend-16"></a>
### PEND-16 — Chave do servidor SSH aceita sem conferir

- **Hoje:** a conexão SSH aceita qualquer chave de servidor (`AutoAddPolicy`), sem guardar nem comparar.
- **Evidência:** `lto_writer.py:255`. Preservado:
  `tests/golden/test_p5_golden_ssh.py::test_sequencia_de_uma_conexao_com_senha`.
- **Risco:** alguém na rede pode se passar pelo servidor e receber a senha do SSH e a do P5.
- **App novo:** preserva.
- **Recomendação:** guardar a chave do servidor na primeira conexão e recusar se ela mudar, com um
  jeito simples de aceitar a nova.
- **O que mudaria:** a política da conexão, um arquivo de chaves conhecidas na pasta de dados e o golden
  do SSH.

<a id="pend-17"></a>
### PEND-17 — Varredura e gravação ao mesmo tempo na mesma sessão do P5

- **Hoje:** a varredura e a gravação podem rodar juntas. Cada uma abre os seus processos `nsdchat` com
  o mesmo usuário e sem identificador de sessão.
- **Evidência:** `gui.py:740` e `gui.py:954` (duas threads independentes); `lto_writer.py:204`. Manual,
  p. 7: dois `nsdchat` do mesmo usuário usam a mesma sessão no servidor, "effectively trampling on each
  other's "toes", i.e. you will have a session clash"; a saída é dar a cada instância um identificador
  único.
- **Risco:** uma conversa pode interferir na outra (por exemplo, a seleção de arquivamento de uma ser
  afetada pela outra). Não foi observado nem testado.
- **App novo:** preserva: permite uma gravação e uma varredura ao mesmo tempo, sem sessão própria.
- **Recomendação:** enquanto o formato do `awsock` não for testado ([PEND-06](#pend-06)), não deixar a
  varredura rodar durante a submissão de um item, ou avisar na tela.
- **O que mudaria:** uma trava em `services/` (M2); nada no protocolo.

<a id="pend-18"></a>
### PEND-18 — `--sheet` grava `Concluido` e o job `99999` de verdade

- **Hoje:** o modo `--sheet` simula o P5, mas escreve na planilha de verdade: `Processando`, o Job ID
  simulado `99999` e `Concluido`.
- **Evidência:** `main.py:145-161` e `main.py:478-480`; `lto_writer.py:509` e `lto_writer.py:581`.
  Preservado: `tests/golden/test_archive_golden_fluxo.py::test_escritas_na_planilha_por_modo`.
- **Risco:** rodado na aba de produção, marca como concluídas pastas que não foram gravadas.
- **App novo:** preserva. O roteiro de homologação já diz para usar só em uma aba de teste.
- **Recomendação:** em `--sheet`, gravar textos que não se confundam com os reais (por exemplo
  `Concluido (simulado)`), ou exigir uma aba cujo nome contenha "teste".
- **O que mudaria:** os textos gravados nesse modo e o golden.

<a id="pend-19"></a>
### PEND-19 — Conexão aceita qualquer resposta não vazia

- **Hoje:** a verificação de conexão considera conectado quando o lote dá certo e a resposta não é
  vazia. O conteúdo não é conferido: uma mensagem de erro do Tcl também vale.
- **Evidência:** `lto_writer.py:403-413`. Preservado:
  `tests/golden/test_p5_golden_operacoes.py::test_conexao_aceita_qualquer_resposta_nao_vazia`.
- **Risco:** o fluxo segue com o P5 inacessível ou com a senha errada e falha mais adiante, em cada
  item, com mensagens menos claras.
- **App novo:** preserva. O log diz qual linha foi lida como endereço (`P5-CONN-PARSE`).
- **Recomendação:** exigir que a linha escolhida pareça um endereço (IP ou nome de servidor).
- **O que mudaria:** uma conferência a mais e o golden da conexão.

<a id="pend-20"></a>
### PEND-20 — Lista do pool lida por espaços

- **Hoje:** a resposta da checagem de fita é uma lista Tcl, mas o app a separa por espaços. Nome de
  pool com espaço ou lista de volumes vazia (`{}`) deslocam os campos. Uma mensagem de erro do Tcl vira
  nome de pool: `can't read "plan"…` resulta em "Espaço verificado com sucesso no pool 'can't'". Com
  só dois campos (`pool1 0`) o pool conta como desabilitado.
- **Evidência:** `lto_writer.py:459-478`. Preservado:
  `tests/golden/test_p5_golden_operacoes.py::test_fita_parse_por_split_e_fragil`.
- **Risco:** aprovação ou reprovação indevida da fita.
- **App novo:** preserva. O log registra a linha lida e cada campo (`P5-TAPE-PARSE`).
- **Recomendação:** devolver os campos em linhas separadas (uma por comando), em vez de uma lista.
- **O que mudaria:** o lote de fita (mudança no protocolo) e a leitura; golden novo.

<a id="pend-21"></a>
### PEND-21 — Acento decomposto no modo local do Windows

- **Hoje:** no modo local, os comandos vão ao `nsdchat` no encoding do Windows (cp1252). Um caminho com
  acento decomposto (comum em nomes vindos de Mac) não cabe nesse encoding: o lote falha antes de sair
  e o item termina como `Erro`, com a mensagem "'charmap' codec can't encode…". Por SSH (UTF-8) funciona.
- **Evidência:** `lto_writer.py:209-215`. Preservado:
  `tests/golden/test_p5_golden_caminhos.py::test_nfd_no_modo_local_cp1252_nao_chega_ao_nsdchat`.
- **Risco:** pastas com esses nomes nunca são arquivadas pelo modo local.
- **App novo:** preserva (encoding igual ao de hoje, garantia 2 do plano), inclusive com o Python em
  modo UTF-8.
- **Recomendação:** só mexer se o modo local for usado em produção; nesse caso, testar UTF-8 no P5 real.
- **O que mudaria:** o encoding do transporte local (já é injetável) e os goldens de caminho.

<a id="pend-22"></a>
### PEND-22 — Caminho sem escape na submissão

- **Hoje:** na submissão, o caminho vai entre chaves sem escape, e o cliente, o plano e o título do job
  vão sem tratamento. Um caminho com `{` ou `}` desbalanceados quebra o comando; uma quebra de linha no
  caminho corta o resto. A varredura, ao contrário, escapa as chaves.
- **Evidência:** `lto_writer.py:516-518` e `lto_writer.py:523`; `scanner.py:316`. Manual, p. 84: "if the
  <path> contains { and/or } chars themselves, you must escape them with a backslash". Preservado:
  `tests/golden/test_p5_golden_caminhos.py::test_caminho_entre_chaves_sem_escape` e
  `tests/golden/test_p5_golden_caminhos.py::test_quebra_de_linha_corta_o_caminho_convertido`.
- **Risco:** pasta com chaves no nome não é arquivada (erro Tcl), e o erro pode virar um Job ID falso
  ([PEND-02](#pend-02)).
- **App novo:** preserva.
- **Recomendação:** escapar `{` e `}` na submissão, como a varredura já faz e o manual manda.
- **O que mudaria:** uma linha em `archive_commands` e os goldens de caminho.

<a id="pend-23"></a>
### PEND-23 — Percentual e tempo restante incoerentes

- **Hoje:** o percentual escrito no report do P5 vale mesmo acima de 100 (`150%` vira 150). Um report
  com "100%" durante a gravação mostra 100 antes do fim. Job concluído mostra 100 % com tempo restante
  maior que zero quando os bytes não fecham.
- **Evidência:** `lto_writer.py:696-716`. Preservado:
  `tests/golden/test_p5_golden_revisao.py::test_concluido_nao_zera_o_tempo_restante`.
- **Risco:** só de leitura na tela; não muda o resultado do item.
- **App novo:** preserva. O log diz de onde veio cada número (`P5-MON-CYCLE`).
- **Recomendação:** limitar o percentual a 99 enquanto o job não termina e zerar o tempo restante ao
  concluir.
- **O que mudaria:** duas regras de conta e o golden do monitor.

<a id="pend-24"></a>
### PEND-24 — Velocidade configurada em zero derruba o monitor

- **Hoje:** com `LTO_WRITE_SPEED_MB=0`, a estimativa de duração divide por zero. Em simulação, a
  exceção sobe antes do primeiro passo; em modo real, na primeira consulta com resposta válida.
- **Evidência:** `lto_writer.py:565` e `lto_writer.py:645`. Preservado:
  `tests/golden/test_p5_golden_monitor.py::test_velocidade_configurada_zero` e
  `tests/golden/test_p5_golden_simulacao.py::test_velocidade_zero_em_simulacao`.
- **Risco:** o fluxo cai sem `FINISHED` ([PEND-38](#pend-38)), com o job já submetido.
- **App novo:** preserva.
- **Recomendação:** recusar zero e valores negativos ao ler a configuração (usar o padrão, com aviso).
- **O que mudaria:** a leitura das duas variáveis de ambiente; nada no protocolo.

<a id="pend-25"></a>
### PEND-25 — Tempos de espera do transporte

- **Hoje:** o `nsdchat` local não tem limite de tempo. Por SSH o limite é de 30 s por leitura, inclusive
  para o lote do catálogo, que consulta todas as pastas de uma vez. O `id -u` da conexão não tem limite.
- **Evidência:** `lto_writer.py:209-215`, `lto_writer.py:325-331` e `lto_writer.py:286`. Manual, p. 8:
  o próprio `nsdchat` tem `NSDCHAT_CMD_TOUT` de 3600 s por padrão. Preservado:
  `tests/golden/test_p5_golden_ssh.py::test_ssh_igual_ao_legado`.
- **Risco:** no modo local, um `nsdchat` travado trava o fluxo para sempre. Por SSH, uma varredura de
  centenas de pastas pode passar de 30 s e falhar inteira ("Erro P5: …" em todas as linhas).
- **App novo:** preserva. A duração de cada lote vai para o log (`P5-BATCH`).
- **Recomendação:** limite de tempo no modo local e um limite maior (ou por pasta) para o catálogo.
- **O que mudaria:** parâmetros de tempo no transporte e os goldens que conferem os 30 s.

<a id="pend-26"></a>
### PEND-26 — Senha do P5 na linha de comando do `nsdchat`

- **Hoje:** a senha do P5 vai dentro do endereço `awsock`, como argumento do `nsdchat` (local) ou no
  comando remoto (SSH). Ela aparece na lista de processos da máquina enquanto o lote roda. Vai crua:
  senha com `@`, `:` ou `/` quebra o endereço.
- **Evidência:** `lto_writer.py:204` e `lto_writer.py:319`. Preservado (a senha segue crua no que é
  enviado e nunca aparece em log):
  `tests/golden/test_p5_golden_revisao.py::test_senha_com_simbolos_nunca_aparece_em_log_nem_transcricao`.
- **Risco:** quem tem acesso ao servidor vê a senha na lista de processos.
- **App novo:** preserva o que é enviado. A senha deixou de ir para qualquer log.
- **Recomendação:** depende do teste de [PEND-06](#pend-06). O manual não documenta outra forma de
  passar a senha.
- **O que mudaria:** nada por enquanto.

<a id="pend-27"></a>
### PEND-27 — Leituras frágeis da resposta do monitor

- **Hoje:** (1) quando o status é `unknown` e a resposta tem uma linha solta com `waiting`, vale
  `waiting`, e o contador de `unknown` é zerado; (2) com várias palavras de status soltas, vale a
  primeira (`running` antes de `completed` fica `running`); (3) o app aceita `finished`, `waiting`,
  `queued` e `hold`, que o manual não lista; (4) `%% 12345` (prompt duplo) é ignorado na submissão e na
  conclusão; (5) KB escrito como `1_024` é aceito como 1024.
- **Evidência:** `lto_writer.py:612-641` e `lto_writer.py:740`. Manual, p. 121: os estados são
  `started`, `stopped`, `unknown`, `scheduled`, `pending`, `running`, `canceled`, `completed` e
  `terminated`. Preservado:
  `tests/golden/test_p5_golden_revisao.py::test_fronteiras_do_parse_no_legado` e
  `tests/golden/test_p5_golden_revisao.py::test_fronteiras_achadas_mutando_o_legado`.
- **Risco:** baixo; são bordas. O item (1) pode impedir o limite de `unknown` de disparar.
- **App novo:** preserva. O log diz de onde saiu o status (`P5-MON-PARSE`, TRACE).
- **Recomendação:** confiar só na linha `P5_MON|` (que o próprio app pede) e tirar a procura por
  palavra solta.
- **O que mudaria:** a leitura do monitor e o golden.

<a id="pend-28"></a>
### PEND-28 — SSH: saída com erro não fecha a conexão; `sudo` ignorado

- **Hoje:** (1) quando o `nsdchat` remoto sai com código de erro, a conexão SSH continua aberta e é
  reaproveitada; só uma exceção a fecha. (2) `ssh_use_sudo = true` gera uma linha de log e nada mais.
  (3) Alguns valores do `p5_config` são testados como "verdadeiro ou falso" do Python: o texto `false`
  em `use_ssh` ou `ssh_use_sudo` contaria como ligado (o carregador de configuração entrega booleanos,
  então isso só aparece para quem monta o dicionário à mão).
- **Evidência:** `lto_writer.py:344-345` e `lto_writer.py:301-303`. Preservado:
  `tests/golden/test_p5_golden_revisao.py::test_ssh_codigo_de_saida_nao_fecha_o_cliente`.
- **Risco:** baixo.
- **App novo:** preserva. A mensagem sobre o `sudo` continua (`SSH-SUDO-IGNORED`).
- **Recomendação:** tirar a chave `ssh_use_sudo` da documentação, já que não faz nada.
- **O que mudaria:** só documentação.

<a id="pend-29"></a>
### PEND-29 — Monitor P5: job antigo nunca é limpo; `[Simulação]` se acumula

- **Hoje:** depois que um job termina, o Monitor P5 continua mostrando "Monitorando Job X (completed -
  100.0%)", porque a função que limpa o job nunca é chamada. Em simulação, cada lote põe `[Simulação] `
  na frente da ação, que vai crescendo. Além disso, a janela do Monitor só redesenha comandos, resposta
  e histórico quando a hora do último lote muda, e essa hora tem precisão de 1 segundo: quando dois
  lotes saem no mesmo segundo (checagem de fita e submissão, por exemplo), a janela fica mostrando o
  primeiro até vir outro lote.
- **Evidência:** `lto_writer.py:81-84` (função sem chamada), `lto_writer.py:172`, `lto_writer.py:52`
  (hora sem fração de segundo) e `gui.py:1270`. Preservado:
  `tests/golden/test_p5_golden_simulacao.py::test_esquisitices_do_rastreador_em_simulacao`.
- **Risco:** só de leitura no Monitor: quem acompanha pode ver um comando que não é o último.
- **App novo:** preserva o rastreador (mesmo retrato, mesma hora com precisão de 1 s; o job antigo e o
  prefixo `[Simulação]` continuam como no legado). A página Monitor P5 (M2, só com `debug`) redesenha
  pelo conteúdo (`fingerprint` dos textos), não pela hora, e por isso mostra o segundo lote do mesmo
  segundo (`tests/unit/test_services_monitor.py::test_redesenho_pelo_conteudo`,
  `tests/web/test_web_monitor_log.py::test_monitor_js_redesenha_pelo_conteudo`; D-58).
- **Recomendação:** limpar o job ao fim de cada item, não repetir o prefixo e, na página nova, redesenhar
  pelo tamanho do histórico ou pelo conteúdo, não pela hora.
- **O que mudaria:** duas linhas e o golden do rastreador; a regra de atualização da página, no M2.

<a id="pend-30"></a>
### PEND-30 — Catálogo: índice e cliente fixos; job com KB conta como arquivado

- **Hoje:** a consulta ao catálogo usa sempre o cliente `localhost` e tenta primeiro o índice
  `Default Archive` (com espaço), depois `Default-Archive`; não pergunta ao plano qual é o índice dele.
  Quando não acha tamanho e a planilha tem Job ID, pergunta os KB do job e, se houver, marca a pasta como
  arquivada, sem olhar se o job terminou bem.
- **Evidência:** `scanner.py:268-274` e `scanner.py:288-295`. Manual, p. 78: sem índice informado, vale
  o `Default-Archive`; p. 84: o caminho é gravado no índice "stripped of the leading directory part", ou
  seja, o identificador montado com o caminho inteiro pode não ser o da pasta arquivada. Preservado:
  `tests/golden/test_p5_golden_catalogo.py::test_comandos_do_catalogo_iguais_ao_legado`.
- **Risco:** soma-se à [PEND-01](#pend-01): a resposta do catálogo pode não refletir o que está em fita.
  Um job que falhou depois de gravar alguns KB conta como arquivado.
- **App novo:** preserva.
- **Recomendação:** decidir junto com a PEND-01, depois do teste no P5 real. Usar `p5_client` e o índice
  do plano (`ArchivePlan <plano> database`).
- **O que mudaria:** a proc `check_entry` e o golden do catálogo.

---

## Planilha

<a id="pend-31"></a>
### PEND-31 — Autenticação pode abrir o navegador no modo servidor

- **Hoje:** a autenticação tenta, na ordem: conta de serviço; OAuth com o mesmo arquivo; OAuth pelo
  navegador. A segunda e a terceira podem abrir o navegador e ficar esperando.
- **Evidência:** `spreadsheet_reader.py:38-54`. Preservado:
  `tests/golden/test_sheets_golden_auth.py::test_as_tres_vias_na_ordem_do_legado`.
- **Risco:** no modo `--server` (sem ninguém na frente), o fluxo fica parado esperando um navegador.
- **App novo:** no modo servidor, a **terceira** via não é tentada (aviso `SHEETS-AUTH-INTERACTIVE-OFF`;
  `tests/golden/test_sheets_golden_diferencas.py::test_diferenca_sem_navegador`). A segunda via continua
  sendo tentada e, sem um token salvo, ainda pode abrir o navegador.
- **Recomendação:** no modo servidor, fazer a segunda via falhar em vez de abrir o navegador.
- **O que mudaria:** um parâmetro na chamada do OAuth e o teste da diferença.

<a id="pend-32"></a>
### PEND-32 — Colunas "Status" e "Job ID": nome exato e reserva fixa

- **Hoje:** o app procura as colunas pelo cabeçalho exato `Status` e `Job ID` (`status` ou `Status `
  não valem). Sem achar, usa as colunas B e C. A posição é guardada na primeira vez; uma falha
  passageira nessa leitura fixa B e C até o fim do ciclo, e mover a coluna com o fluxo andando faz o app
  gravar na coluna antiga.
- **Evidência:** `spreadsheet_reader.py:106-114` e `spreadsheet_reader.py:172-180`. Preservado:
  `tests/golden/test_sheets_golden_escrita.py::test_colunas_resolvidas_pelo_legado` e
  `tests/golden/test_sheets_golden_escrita.py::test_cache_de_coluna_do_legado`.
- **Risco:** status ou Job ID gravados na coluna errada da planilha.
- **App novo:** preserva. O log diz de onde veio a coluna (`SHEETS-COLUMN-RESOLVED`).
- **Recomendação:** aceitar o cabeçalho sem diferenciar maiúsculas e espaços; se a leitura do cabeçalho
  falhar, tentar de novo na escrita seguinte.
- **O que mudaria:** a resolução de colunas e o golden da escrita.

<a id="pend-33"></a>
### PEND-33 — Leitura da planilha: aba vazia, queda silenciosa para o CSV, URL

- **Hoje:** (1) uma aba realmente vazia é "lida com sucesso" com zero linhas (quem barra é a validação
  seguinte); (2) qualquer falha na leitura autenticada cai para o CSV público sem um aviso próprio, e o
  app entra em somente leitura ([PEND-03](#pend-03)); (3) na URL do CSV só os espaços do nome da aba
  são codificados: um `&` ou `#` no nome quebra a URL.
- **Evidência:** `spreadsheet_reader.py:73-93`. Preservado:
  `tests/golden/test_sheets_golden_leitura.py::test_url_do_csv_publico_do_legado` e
  `tests/golden/test_sheets_golden_http.py::test_comportamentos_do_gspread_real_no_legado`.
- **Risco:** baixo, fora o item (2).
- **App novo:** preserva. O log registra a troca de modo (`SHEETS-READ-ONLY`).
- **Recomendação:** tratar junto com a PEND-03.
- **O que mudaria:** nada além do que a PEND-03 mudar.

<a id="pend-34"></a>
### PEND-34 — Inclusão na planilha: fórmulas, tamanho e linha 2 sobrescrita

- **Hoje:** (1) as linhas são gravadas com `USER_ENTERED`: um caminho começando com `=` é interpretado
  como fórmula pelo Google; (2) tamanho 0 vira célula vazia e, sem tamanho em bytes, o app grava o
  tamanho **em GB** na coluna de bytes; (3) se a busca da linha livre e a reserva falham, a inclusão
  começa na linha 2 e sobrescreve o que estiver lá.
- **Evidência:** `spreadsheet_reader.py:266-269`, `spreadsheet_reader.py:295` e
  `spreadsheet_reader.py:232-237`. Preservado:
  `tests/golden/test_sheets_golden_autolog.py::test_tamanho_gravado_pelo_legado` e
  `tests/golden/test_sheets_golden_autolog.py::test_grid_e_falhas_no_legado`.
- **Risco:** perda da linha 2 em uma falha de leitura; valor errado na coluna de tamanho.
- **App novo:** preserva (garantia 3: `USER_ENTERED`).
- **Recomendação:** se não conseguir achar a linha livre, **não incluir** e avisar.
- **O que mudaria:** o tratamento da falha na busca da linha livre e o golden.

<a id="pend-35"></a>
### PEND-35 — Falha de autenticação mantém a aba antiga em uso

- **Hoje:** se uma segunda autenticação falha, o método devolve falso, mas o cliente continua com a aba
  aberta antes e segue lendo e gravando nela. Se o Google devolver "nenhuma aba", a autenticação diz que
  deu certo.
- **Evidência:** `spreadsheet_reader.py:56-61`. Preservado:
  `tests/golden/test_sheets_golden_auth.py::test_falhas_deixam_o_estado_do_legado`.
- **Risco:** baixo; o fluxo cria um leitor novo a cada ciclo.
- **App novo:** preserva.
- **Recomendação:** não precisa mudar.
- **O que mudaria:** nada.

---

## Fluxo e agendador

<a id="pend-36"></a>
### PEND-36 — Item pulado: contagens diferentes na tela e no resultado

- **Hoje:** quando o status de uma linha muda na planilha depois do início do lote, o item é pulado.
  Ele não entra na contagem de sucesso nem na de erro do `FINISHED`, mas o total do `START` inclui o
  item. A tela do legado conta **como erro** qualquer item que não termine em `Concluido` ou `Concluido
  com Alerta`, inclusive o pulado. Um status só com espaços conta como "alterado"; status vazio ou
  falha na consulta deixam o item seguir.
- **Evidência:** `main.py:301-307` (pula sem contar) e `gui.py:1028-1031` (conta como erro). Preservado:
  `tests/golden/test_archive_golden_fluxo.py::test_contagens_e_status_dos_itens`.
- **Risco:** o número de erros da tela não bate com o do diálogo final.
- **App novo:** preserva os eventos. A tela (M2) precisa escolher uma das duas contas.
- **Recomendação:** contar pulados à parte ("3 concluídos, 0 erros, 1 pulado").
- **O que mudaria:** um campo novo no `FINISHED` (diferença declarada) e a tela.

<a id="pend-37"></a>
### PEND-37 — Agendador: janela só entre itens; horário inválido libera

- **Hoje:** (1) a janela é conferida antes de cada item, nunca durante: um job que começa às 05:55
  segue depois das 06:00; (2) horário inválido no `config.ini` (por exemplo `25:00`) **libera a
  execução** a qualquer hora, com uma linha DEBUG a cada conferência; (3) início igual ao fim vale
  "sempre"; (4) o fim é inclusivo ao segundo (06:00:00 está dentro, 06:00:01 está fora); (5) desligar o
  agendador durante a espera libera o fluxo na hora, fora da janela.
- **Evidência:** `main.py:78-100` e `main.py:268-273`. Preservado:
  `tests/golden/test_archive_golden_agendador.py::test_horario_invalido_libera_e_registra_em_debug`,
  `tests/golden/test_archive_golden_agendador.py::test_fim_da_janela_no_meio_do_lote_pausa_sem_abortar_o_job`
  e `tests/golden/test_archive_golden_config_viva.py::test_desligar_o_agendador_na_espera_libera_no_ciclo_seguinte_de_5s`.
- **Risco:** gravação fora do horário combinado por um erro de digitação no `config.ini`.
- **App novo:** preserva. Ao salvar pela tela, o horário é validado (`ConfigStore.set_scheduler` recusa
  o que não é HH:MM); um valor inválido digitado direto no arquivo continua liberando.
- **Recomendação:** com horário inválido, **não gravar** e avisar, em vez de liberar.
- **O que mudaria:** o retorno de `is_within_schedule` nesse caso e o golden do agendador.

<a id="pend-38"></a>
### PEND-38 — Exceção no fluxo: sem `FINISHED`; cliente aberto nas esperas

- **Hoje:** (1) uma exceção inesperada (do leitor, do cliente P5 ou de quem recebe os eventos) derruba o
  fluxo sem emitir `FINISHED`; quem chama precisa capturar. A tela do legado captura e emite
  `critical_error`; a linha de comando do legado não capturava. (2) Ao fim de cada ciclo o cliente P5 é
  fechado, e um erro grave nesse fechamento pode subir **depois** de um `FINISHED` de sucesso já
  emitido. (3) O cliente (e a conexão SSH) fica aberto durante as esperas de 5 minutos. (4) Um status
  da planilha que não seja texto derruba o fluxo.
- **Evidência:** `main.py:404-408`, `main.py:195` e `main.py:303`; `gui.py:948-952`. Preservado:
  `tests/golden/test_archive_golden_bordas.py::test_base_exception_no_fechamento_do_cliente_sobe` e
  `tests/golden/test_archive_golden_agendador.py::test_um_leitor_e_um_cliente_novos_por_ciclo_com_close_depois_da_espera`.
- **Risco:** um item pode ficar em `Processando` na planilha se a exceção acontecer no meio dele.
- **App novo:** o fluxo preserva. A linha de comando nova captura a exceção, registra em ERROR e emite
  `FINISHED` `critical_error`, como a tela do legado fazia. A tela nova (M2) precisa fazer o mesmo.
- **Recomendação:** ao capturar a exceção no meio de um item, tentar gravar `Erro` na linha dele.
- **O que mudaria:** um tratamento a mais em `archive/item.py` e o golden.

---

## Varredura

<a id="pend-39"></a>
### PEND-39 — `Y:` sem barra gera caminho colado ao volume

- **Hoje:** digitar `Y:` (sem barra) na varredura lista os projetos como `Y:00_CATEGORIA\projeto`. Na
  conversão para o P5, isso vira `/Volumes/acervo00_CATEGORIA/projeto`, sem a barra depois do volume. O
  P5 é consultado com esse caminho errado, nada é encontrado e tudo aparece como "Não Logado",
  pré-selecionado.
- **Evidência:** `scanner.py:137-161` e `lto_writer.py:376-383`. Preservado:
  `tests/golden/test_scanner_golden_revisao.py::test_o_legado_cola_o_caminho_p5_ao_volume_quando_a_unidade_vem_sem_barra`.
- **Risco:** inclusão em massa, na planilha, de pastas com caminho que o fluxo depois não acha (ou acha,
  e regrava o que já estava em fita).
- **App novo:** preserva.
- **Recomendação:** tratar `Y:` como `Y:\` na entrada da varredura.
- **O que mudaria:** uma linha na limpeza do caminho digitado e o golden da varredura.

<a id="pend-40"></a>
### PEND-40 — Itens já na fila saem pré-selecionados na varredura

- **Hoje:** a varredura pré-seleciona toda pasta que não está arquivada, mesmo as que já estão na
  planilha com `Processar` ou `AutoLogagem`.
- **Evidência:** `scanner.py:635`. Preservado:
  `tests/golden/test_scanner_golden_varredura.py::test_o_legado_fez_o_que_os_cenarios_esperam`.
- **Risco:** junto com a [PEND-12](#pend-12), um clique em "Adicionar" duplica na planilha o que já
  estava na fila.
- **App novo:** preserva.
- **Recomendação:** não pré-selecionar o que já está na planilha.
- **O que mudaria:** a regra de pré-seleção e o golden.

<a id="pend-41"></a>
### PEND-41 — Dois cálculos de tamanho (a varredura mede menos)

- **Hoje:** o fluxo soma todos os arquivos da pasta. A varredura mede rápido: desce só 4 níveis, pula
  nomes como `cache`, `render files` e `peak files`, e pula ocultos. O tamanho que a varredura grava na
  planilha é menor que o que será arquivado.
- **Evidência:** `scanner.py:392-423` contra `main.py:47-76`. Preservado:
  `tests/golden/test_scanner_golden_mutacao.py::test_mutacao_da_profundidade_e_percebida`.
- **Risco:** coluna de tamanho da planilha subestimada.
- **App novo:** preserva os dois, separados (garantia 3).
- **Recomendação:** manter e dizer na tela que o tamanho da varredura é uma estimativa.
- **O que mudaria:** só um texto na tela.

<a id="pend-42"></a>
### PEND-42 — Planilha na varredura: qual linha vence; cabeçalho repetido derruba

- **Hoje:** (1) as colunas da planilha são achadas pela posição, mas lidas pelo nome: dois cabeçalhos
  iguais entre C e E derrubam a varredura inteira com um erro do pandas, e um cabeçalho vazio faz a
  coluna ser ignorada; (2) linha com caminho vazio (`None`, `nan`) e status válido entra no índice com
  a chave `none` ou `nan`; (3) a comparação usa minúsculas simples (`STRASSE` não casa com `straße`).
- **Evidência:** `scanner.py:449-484`. Preservado:
  `tests/golden/test_scanner_golden_revisao.py::test_o_legado_le_colunas_e_numeros_como_a_revisao_descreve`.
- **Risco:** a varredura para de funcionar por causa de um cabeçalho repetido na planilha.
- **App novo:** preserva.
- **Recomendação:** ler as colunas pela posição.
- **O que mudaria:** a montagem do índice da planilha e o golden.

<a id="pend-43"></a>
### PEND-43 — Textos da tabela da varredura que enganam

- **Hoje:** (1) "-- (P5 Offline)" aparece também quando o Job ID ou o status contém a palavra "erro",
  sem falha do P5; (2) item arquivado sem tamanho do P5 mostra o tamanho da planilha com "(Planilha)";
  (3) o Job ID `11267 (Manual)` vira "Logado (11267 (Manual)", com parêntese sem par; (4) o erro do
  transporte aparece como "Erro P5: " mais os 25 primeiros caracteres crus da resposta; (5) status como
  `Concluido parcial` não contam como arquivado.
- **Evidência:** `scanner.py:576-630`. Preservado:
  `tests/golden/test_scanner_golden_revisao.py::test_o_legado_aplica_as_regras_de_job_e_status`.
- **Risco:** leitura errada da tabela.
- **App novo:** preserva os textos.
- **Recomendação:** rever os textos junto com a tela Varredura (M2).
- **O que mudaria:** as regras de texto em `scanner/records.py` e o golden.

<a id="pend-44"></a>
### PEND-44 — Entrada e listagem de pastas

- **Hoje:** (1) a mesma pasta digitada com `/` e com `\`, ou com outra caixa, aparece duas vezes;
  (2) um compartilhamento `\\servidor\pasta` é tratado como categoria, não como raiz, e lista também
  "System Volume Information"; (3) uma pasta oculta sem permissão na raiz derruba a listagem da raiz
  inteira; (4) o texto é partido também em caracteres de controle raros.
- **Evidência:** `scanner.py:137-177` e `scanner.py:184-193`. Preservado:
  `tests/golden/test_scanner_golden_revisao.py::test_o_legado_trata_entrada_e_disco_como_a_revisao_descreve`.
- **Risco:** linhas duplicadas na varredura.
- **App novo:** preserva.
- **Recomendação:** tirar repetidos comparando sem barra final e sem diferenciar maiúsculas.
- **O que mudaria:** a deduplicação e o golden.

<a id="pend-45"></a>
### PEND-45 — Ordenação e exportação com valores estranhos

- **Hoje:** (1) se a chave de ordenação falha (nome `None`, tamanho que não é número), a tela do legado
  já trocou a coluna e a seta e a tabela fica na ordem antiga; (2) na exportação, `None` em um campo de
  texto sai como "None"; tamanho negativo sai vazio.
- **Evidência:** `gui.py:537-581` e `gui.py:826-849`. Preservado:
  `tests/golden/test_scanner_golden_revisao_tabela.py::test_o_legado_ordenou_e_exportou_os_casos_estranhos`.
- **Risco:** baixo; os registros da varredura não trazem esses valores.
- **App novo:** preserva nas funções; a única diferença é tamanho `None`, que vira célula vazia em vez
  de derrubar a exportação.
- **Recomendação:** não precisa mudar.
- **O que mudaria:** nada.

---

## Linha de comando e tela

<a id="pend-46"></a>
### PEND-46 — Linha de comando: argumentos e código de saída que não fazem o que parecem

- **Hoje:** (1) `--dryrun` com `--cli` não muda nada (o `--cli` sozinho já é simulação); (2) `--live`
  sem `--cli` é ignorado e a tela abre; (3) `-sheet` vence `--live`; (4) o `--scan` não confere se a
  planilha foi lida e não confere o resultado do `--auto-add`; (5) quando o fluxo termina com erro
  crítico (sem conexão com o P5, planilha ilegível), o processo sai com código 0, como se tivesse dado
  certo.
- **Evidência:** `main.py:422-483` e `main.py:198-200`. Preservado:
  `tests/golden/test_cli_golden_tabela_verdade.py::test_tabela_verdade_igual_a_do_legado` e
  `tests/golden/test_cli_golden_tabela_verdade.py::test_precedencia_do_modo_cli_por_extenso`.
- **Risco:** alguém roda `--live` sem `--cli` em um servidor e nada grava; um agendador de tarefas do
  sistema não percebe a falha, porque o código de saída é 0.
- **App novo:** preserva (garantia 6). Os códigos novos só existem para o que o legado não tinha: 130
  quando o fluxo é parado e 1 quando uma exceção é capturada.
- **Recomendação:** avisar no terminal quando um argumento for ignorado e sair com código diferente de
  zero em erro crítico.
- **O que mudaria:** linhas de aviso e um código de saída; a tabela-verdade dos argumentos continua igual.

<a id="pend-47"></a>
### PEND-47 — Início automático em modo real, sem confirmação

- **Hoje:** com o agendador ativo, 800 ms depois de abrir a tela o legado inicia a gravação **real**
  sozinho, sem o diálogo de confirmação. A mensagem que avisa disso some na hora (o console é limpo
  logo depois) e não vai para o arquivo de log.
- **Evidência:** `gui.py:77-82` e `gui.py:930-932`.
- **Risco:** abrir o app só para olhar inicia uma gravação, se a hora estiver dentro da janela.
- **App novo:** preserva desde o M2: com o agendador ligado e `config.ini` presente, o início automático
  acontece uma vez por abertura, na subida do backend (janela ou `--server`; nunca em `--cli`, `--scan`
  nem por uma página), em modo real e sem confirmação, com a mensagem do legado no console e no
  `ingest.log` (`SVC-AUTOSTART`). Depois de «Parar», não reinicia sozinho
  (`tests/unit/test_services_archive.py::test_inicio_automatico_uma_vez_com_a_mensagem_do_legado`,
  `tests/unit/test_services_archive.py::test_inicio_automatico_nunca_de_novo_depois_de_parar`,
  `tests/unit/test_app_interface.py::test_inicio_automatico_so_na_subida_do_backend`).
- **Recomendação:** manter, porque é o que sustenta a operação 24 horas, mas mostrar um aviso claro e
  dar alguns segundos para cancelar.
- **O que mudaria:** só a tela (M2).

<a id="pend-48"></a>
### PEND-48 — A tela não oferece simulação com planilha nem "ignorar agendador"

- **Hoje:** pela tela do legado só existem dois modos: simulação sem escrever na planilha e gravação
  real. A simulação que escreve na planilha (`--sheet`) e a opção de ignorar o agendador só existem na
  linha de comando.
- **Evidência:** `gui.py:949` (a chamada não passa `sheet_write` nem `ignore_schedule`).
- **Risco:** nenhum; é uma lacuna de função.
- **App novo:** na tela só com debug e só local (M3, 3.0.0-beta.1). Com o modo debug ligado e para quem
  está na própria máquina, a Gravação oferece «Simular gravando na planilha» (com a confirmação do
  [PEND-18](#pend-18) e a caixa «Entendi: a planilha vai ser alterada») e «Ignorar o agendador nesta
  simulação». A gravação real pela tela nunca ignora o agendador, e quem entra pela rede não vê nenhuma
  das duas (D-74).
- **Recomendação:** manter fora do uso normal (o `--sheet` é perigoso, ver [PEND-18](#pend-18)); por isso
  as duas opções só aparecem com o debug, que é ferramenta de teste.
- **O que mudaria:** nada no backend; só a tela, já feita.

---

## Segredos e configuração

<a id="pend-49"></a>
### PEND-49 — ID da planilha e caminho da credencial no evento `LOG`

- **Hoje:** o fluxo registra o ID da planilha e o caminho do arquivo de credenciais no detalhe de
  algumas mensagens, e esse detalhe vai também no evento `LOG`, que a tela recebe.
- **Evidência:** `main.py:137` e `main.py:206`.
- **Risco:** o ID aparece para quem acompanha pela rede.
- **App novo:** nos arquivos de log e na linha que a tela mostra, o ID sai mascarado pelo filtro geral
  (ficam os 4 primeiros caracteres). No campo `complex` do evento `LOG` entregue ao callback, o fluxo
  tira só as senhas; quem consome esse evento precisa mascarar o resto. A linha de comando nova já
  mascara o que escreve no terminal.
- **Recomendação:** mascarar o ID também dentro do evento.
- **O que mudaria:** a máscara do fluxo e o teste de diferença das senhas.

<a id="pend-50"></a>
### PEND-50 — A máscara troca a senha em qualquer texto

- **Hoje:** no app novo, toda ocorrência de uma senha com 4 caracteres ou mais é trocada por `***` em
  qualquer texto de log. Uma senha numérica curta que coincida com um trecho de data ou de Job ID
  deixa o texto truncado (por exemplo `Y:\P\***01_ALFA`).
- **Evidência:** não vem do legado, que gravava as senhas em claro (`main.py:187` e `main.py:198`).
  Teste: `tests/golden/test_archive_diferencas.py::test_diferenca_senhas_fora_do_log_e_do_evento`.
- **Risco:** só de leitura do log; nada do que vai ao P5 ou à planilha passa pela máscara.
- **App novo:** é a política atual.
- **Recomendação:** manter (antes um log truncado que uma senha exposta) e usar senhas que não sejam só
  números.
- **O que mudaria:** nada.

<a id="pend-51"></a>
### PEND-51 — Configuração relida a cada uso

- **Hoje:** o legado lê as variáveis de configuração na hora de cada uso. No legado só o agendador, os
  horários e o Processar Logado mudavam com o app aberto. No app novo, um recarregamento do
  `config.ini` no meio de um ciclo produz um ciclo misto (o log mostra o IP novo, mas o cliente foi
  criado com o antigo). A velocidade e o overhead da fita são lidos a cada job.
- **Evidência:** `main.py:136-183` e `main.py:362-363`. Preservado:
  `tests/golden/test_archive_golden_bordas.py::test_ciclo_seguinte_usa_a_configuracao_nova_em_tudo`.
- **Risco:** baixo; só aparece se alguém recarregar a configuração com o fluxo andando.
- **App novo:** preserva os pontos de leitura. Mudanças percebidas no meio do fluxo vão para o log
  (`FLOW-CONFIG-SEEN`).
- **Recomendação:** não recarregar o `config.ini` inteiro com um fluxo em andamento (só as chaves vivas).
- **O que mudaria:** uma regra em `services/` (M2).

<a id="pend-52"></a>
### PEND-52 — Respostas do P5 guardadas cruas no rastreador e nos registros

- **Hoje:** o retorno dos métodos do cliente P5, o rastreador (última resposta e histórico) e os campos
  de erro da varredura guardam o texto do P5 como veio. Se o `nsdchat` ecoar o endereço `awsock`, a
  senha está nesse texto.
- **Evidência:** `lto_writer.py:183` e `scanner.py:323`. Preservado (os logs são mascarados; os
  registros, não):
  `tests/golden/test_scanner_golden_diferencas.py::test_diferenca_senha_awsock_mascarada_nos_logs`.
- **Risco:** a senha pode aparecer no Monitor P5, na tabela da varredura ("Erro P5: …") ou no CSV
  exportado.
- **App novo:** preserva os dados crus (paridade). Tudo o que vai para log e transcrição é mascarado.
- **Recomendação:** mascarar na borda: o Monitor P5, a tabela e a exportação (M2) passam o texto pela
  máscara antes de mostrar.
- **O que mudaria:** só as telas e a exportação, no M2.

---

## Plataforma e dependências

<a id="pend-53"></a>
### PEND-53 — Versões de pandas, gspread e paramiko sem fixar

- **Hoje:** o legado e o app novo pedem só versões mínimas (`pandas>=2.0`, `gspread>=5.10`,
  `paramiko>=3.0`). Os testes golden comparam os dois lados com as versões instaladas agora (pandas 3.x,
  gspread 6.x, paramiko 5.x), que podem não ser as do executável em produção.
- **Evidência:** `legado/Bufalos/requirements.txt` e `pyproject.toml`. Exemplos de diferença entre
  versões: no paramiko 4 ou mais novo não existe `DSSKey`, e o legado falha em toda autenticação por
  chave (`tests/golden/test_p5_diferencas.py::test_diferenca_paramiko_sem_dsskey`); no pandas 3 as
  colunas saem com outro tipo
  (`tests/golden/test_sheets_golden_revisao.py::test_dataframe_identico_ao_do_legado`). No Windows, o
  gspread exige a variável de ambiente `APPDATA` ao ser importado (vale para os dois apps).
- **Risco:** o executável novo pode se comportar diferente do legado em produção por causa da versão de
  uma biblioteca, e os testes não veriam.
- **App novo:** não fixa.
- **Recomendação:** descobrir as versões do executável do Bufalos em produção, fixá-las (ou escolher
  versões novas de propósito) e rodar os goldens com elas.
- **O que mudaria:** os arquivos de dependências e, talvez, alguns goldens.

<a id="pend-54"></a>
### PEND-54 — Fora do Windows: acentos, compartilhamentos e maiúsculas

- **Hoje:** o legado só roda em Windows. O app novo também roda em Mac, e ali há casos que não dá para
  comparar com o legado: (1) o Mac pode devolver nomes de pasta com acento decomposto, e esses nomes
  iriam assim para a planilha e para o P5; (2) um compartilhamento `\\servidor\pasta` sem `path_map`
  vira `/servidor/pasta`; (3) em disco que diferencia maiúsculas, `y:\01_cliente_a` não acha
  `01_CLIENTE_A`; (4) volume de rede inacessível derruba a varredura; (5) a ordenação por datas anteriores
  a 1970 dá resultado diferente no Windows e fora dele.
- **Evidência:** não vem do legado. Testes do que foi definido:
  `tests/unit/test_scanner_revisao.py::test_compartilhamento_de_rede_sem_mapa_nao_existe` e
  `tests/golden/test_scanner_golden_revisao.py::test_o_legado_no_windows_trata_os_caminhos_assim`.
- **Risco:** o item (1) é o de maior risco para a conversa com o P5 fora do Windows: o caminho enviado
  pode não bater com o que foi arquivado a partir do Windows.
- **App novo:** não normaliza os acentos (normalizar poderia impedir o acesso ao disco). Nada disso foi
  rodado em Mac.
- **Recomendação:** incluir no roteiro de homologação do Mac uma pasta com acento, do começo ao fim
  (varredura, planilha, gravação), antes de usar o Mac em produção.
- **O que mudaria:** depende do teste.

<a id="pend-55"></a>
### PEND-55 — `test_ssh.py` não foi portado

- **Hoje:** o legado tem um script manual (`src/test_ssh.py`) que conecta por SSH, roda um comando no
  `nsdchat` e imprime o resultado. O app nunca o chama. Ele imprime o comando com a senha do P5.
- **Evidência:** `legado/Bufalos/src/test_ssh.py`.
- **Risco:** nenhum para a operação; perde-se uma ferramenta de diagnóstico.
- **App novo:** não tem equivalente. O `--selftest` confere só se o app sobe.
- **Recomendação:** criar um comando de diagnóstico (`--check-p5`) que faça a verificação de conexão e
  mostre o resultado, com a senha mascarada.
- **O que mudaria:** um modo novo na linha de comando.

<a id="pend-56"></a>
### PEND-56 — Diferenças novas que pedem o seu aceite

- **Hoje:** no app novo, algumas diferenças entraram no M1 sem estar na lista original do plano. Todas
  têm teste e estão em [`paridade-legado.md`](paridade-legado.md#diferenças-declaradas): (1) o evento
  `JOB_SUBMITTED` ganha o campo `job_id_inferred` quando o Job ID foi deduzido; (2) fora do Windows, um
  nome de pasta longo demais conta como "não existe" em vez de derrubar a varredura; (3) as chaves do
  `path_map` aceitam compartilhamento escrito com qualquer barra; (4) as da área "linha de comando": o
  Ctrl+C pede a parada em vez de derrubar o processo; uma exceção vira linha de erro, resumo final e
  código de saída 1; as linhas DEBUG não vão mais ao terminal; o terminal abre com o cabeçalho da sessão
  do app novo; a linha parcial da leitura local sai até 1 s depois; uma abreviação que só casa com uma
  opção nova (`--ser`, `--no`, `--v`, `--p`, `--da`) deixa de ser erro de argumento; a saída ligada a um
  pipe sem leitor não derruba mais o fluxo.
- **Evidência:** `tests/golden/test_archive_diferencas.py::test_diferenca_job_id_deduzido_vai_no_evento_do_item`,
  `tests/unit/test_scanner_revisao.py::test_nome_longo_demais_fora_do_windows_e_caminho_que_nao_existe`,
  `tests/unit/test_scanner_revisao.py::test_compartilhamento_de_rede_com_mapa`, os testes de
  `tests/golden/test_cli_diferencas.py`,
  `tests/golden/test_cli_golden_tabela_verdade.py::test_diferenca_abreviacao_de_opcao_nova_deixa_de_ser_erro` e
  `tests/golden/test_cli_processo_real.py::test_diferenca_terminal_que_morre_nao_muda_o_codigo_de_saida`.
- **Risco:** nenhum identificado; nenhuma muda o que vai ao P5 nem o que é gravado na planilha.
- **App novo:** já se comporta assim.
- **Recomendação:** aceitar todas.
- **O que mudaria:** nada. Se alguma for recusada, o código e o teste dela saem.


<a id="pend-57"></a>
### PEND-57 — Textos herdados que confundem na tela nova

- **Hoje:** quatro textos e valores vêm do Bufalos do jeito que eram e apareceram na revisão do manual
  (M4): (1) o «Tempo restante» mostra `Finalizado` sempre que a estimativa dá zero ou menos, mesmo com o
  item ainda no meio (acontece com pastas pequenas e na simulação, que usa 120 MB/s fixos); (2) depois
  que a varredura termina, o Monitor P5 continua com «Ação: Consultando catálogo P5 para N item(ns)», porque
  o rastreador só troca de ação quando outra começa; (3) os tamanhos em bytes saem com ponto de milhar
  (`4.096 B`) também na tela em inglês; (4) os padrões do `config/model.py` para o IP do P5, o volume e a
  aba da planilha são valores da instalação antiga (um deles parece nome de cliente).
- **Evidência:** `gui.py:957-964` e `tests/unit/test_core_formatting.py::test_tempo_restante`;
  `scanner/catalog.py::action_text` e
  `tests/golden/test_scanner_golden_diferencas.py::test_diferenca_rastreador_por_instancia`;
  `tests/unit/test_core_formatting.py::test_bytes_com_ponto_de_milhar`;
  `tests/unit/test_config_model.py::test_padroes_do_contrato`.
- **Risco:** baixo. Os itens 1 a 3 só confundem quem lê a tela. O item 4 só pesa num `config.ini` sem
  essas chaves: o app tentaria o IP e a aba antigos. O manual manda preencher sempre e não cita esses
  valores.
- **App novo:** preserva os quatro. O manual e o user guide explicam o que preencher; o `config.ini.example`
  já usa só valores de exemplo.
- **Recomendação:** (1) mostrar «--» em vez de `Finalizado` enquanto o item não terminou; (2) voltar a
  ação para «Ocioso» no fim da varredura; (3) formatar os bytes pelo idioma da tela; (4) trocar os
  padrões por vazio e avisar «preencha» na tela, como já acontece com o ID da planilha.
- **O que mudaria:** (1) e (3) são mudanças pequenas na tela; (2) mexe no `scanner/` e pede um teste
  golden novo; (4) mexe no contrato da configuração (`config/model.py`) e nos testes dele.

---

## Miudezas preservadas

Casos de borda que não pedem decisão agora. Estão aqui para ninguém "consertar" sem querer: cada um tem
cenário golden.

| Comportamento | Onde no legado | Teste que o preserva |
|---|---|---|
| `ip` escrito `LOCALHOST` (maiúsculas) ganha `-s awsock`; a comparação é exata | `lto_writer.py:203` | `tests/golden/test_p5_golden_local.py::test_awsock_so_entra_fora_do_localhost` |
| `ssh_nsdchat_path` vazio faz o comando remoto começar com ` -s awsock…`; `ssh_use_awsock` vazio desliga o `awsock` | `lto_writer.py:313-319` | `tests/golden/test_p5_golden_ssh.py::test_comando_remoto_nas_mesmas_condicoes` |
| Lote que não é lista: um texto vira um comando por caractere; um gerador funciona no modo local, mas o rastreador fica sem os comandos | `lto_writer.py:165-184` | `tests/golden/test_p5_golden_revisao.py::test_lote_que_nao_e_lista_no_legado` |
| O `nsdchat` local é procurado em todo cliente, inclusive por SSH e em simulação, com as mesmas linhas de log | `lto_writer.py:111` | `tests/golden/test_p5_golden_revisao.py::test_nsdchat_local_e_detectado_em_todo_cliente` |
| Job ID aceita dígitos de outros alfabetos (regra `isdigit` do Python) | `lto_writer.py:539` | `tests/golden/test_p5_golden_operacoes.py::test_job_id_pela_ultima_linha_ou_por_regex` |
| A letra da unidade precisa ser de A a Z sem acento; `É:\x` fica como está | `lto_writer.py:377` | `tests/golden/test_p5_golden_caminhos.py::test_conversao_de_unidade_para_volume` |
| Pasta ausente em simulação vira 250 GB e 1500 arquivos, mesmo que o caminho seja um arquivo | `main.py:31-40` | `tests/golden/test_archive_golden_funcoes.py::test_leitura_local_resultados_esperados` |
| Em simulação, a revalidação do status lê a planilha de verdade; só as escritas são simuladas | `main.py:301` | `tests/golden/test_archive_golden_fluxo.py::test_escritas_na_planilha_por_modo` |
| Falha de conexão em simulação vira só um aviso e o fluxo segue | `main.py:201-202` | `tests/golden/test_archive_golden_fluxo.py::test_fluxo_sem_agendador_igual_ao_legado` |
| `update_job_id(None)` grava o texto "None" na planilha | `spreadsheet_reader.py:182` | `tests/golden/test_sheets_golden_revisao.py::test_casos_estranhos_no_legado` |
| Busca do status pelo caminho (sem número de linha): olha só a coluna A e grava só na primeira linha que casar | `spreadsheet_reader.py:121-132` | `tests/golden/test_sheets_golden_escrita.py::test_busca_pelo_caminho_no_legado` |
| Resposta do P5 para um caminho que não foi pedido entra no resultado da consulta | `scanner.py:326-379` | `tests/golden/test_p5_golden_catalogo.py::test_parse_devolve_so_o_que_veio_na_resposta` |
| Data e tamanho do P5 com ponto ou expoente (`1758500000.5`, `1e3`) contam como ausentes | `scanner.py:556-573` | `tests/golden/test_scanner_golden_revisao.py::test_o_legado_le_colunas_e_numeros_como_a_revisao_descreve` |
| A data do arquivamento usa a hora local da máquina | `scanner.py:562` | `tests/golden/test_scanner_golden_varredura.py::test_varredura_igual_ao_legado` |
| Erro que não é de sistema durante a medição interrompe a pasta e devolve a contagem parcial | `scanner.py:419-420` | `tests/golden/test_scanner_golden_varredura.py::test_o_legado_passou_pelos_caminhos_de_erro` |
| Lista de fitas do catálogo com chaves (`{A B} C`) vira três pedaços: `{A`, `B}` e `C` | `scanner.py:359` | `tests/golden/test_p5_golden_catalogo.py::test_parse_do_catalogo_igual_ao_legado` |
| Caminho com barra vertical quebra os campos da linha `RESULT` | `scanner.py:333` | `tests/golden/test_p5_golden_catalogo.py::test_parse_do_catalogo_igual_ao_legado` |
| A raiz `/` casa com uma linha `\` da planilha, e `Y:\` casa com a linha `y:` (a chave do caminho fica vazia ou sem a barra final) | `scanner.py:478` | `tests/golden/test_scanner_golden_revisao.py::test_o_legado_casa_as_chaves_como_a_revisao_descreve` |
| Na submissão simulada, a ação mostrada no Monitor P5 não muda | `lto_writer.py:508-514` | `tests/golden/test_p5_golden_simulacao.py::test_esquisitices_do_rastreador_em_simulacao` |
| A pausa pelo fim da janela, no meio do lote, volta direto para a espera de 5 s do agendador (sem os 5 minutos) | `main.py:375-383` | `tests/golden/test_archive_golden_agendador.py::test_fim_da_janela_no_meio_do_lote_pausa_sem_abortar_o_job` |
| Item da inclusão que não é um dicionário levanta erro fora do tratamento de falha | `spreadsheet_reader.py:263-264` | `tests/golden/test_sheets_golden_autolog.py::test_comportamentos_estranhos_da_inclusao` |
| Erros do Google chegam ao log com pouco texto: sem permissão (403) sai `exception=` vazio; planilha não encontrada (404) sai só `<Response [404]>` | `spreadsheet_reader.py:59-60` | `tests/golden/test_sheets_golden_http.py::test_falhas_da_api_no_legado` |
