# Changelog

Todas as mudanças importantes do Storio-Archiver ficam registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e as versões seguem o
[versionamento semântico](https://semver.org/lang/pt-BR/). O número da versão mora em um só lugar:
`src/storio_archiver/__init__.py`.

> **Sobre as versões 2.x.** Até a 2.1.9 o app se chamava **Bufalos Archiver** ("Bufalos LTO Archiver"
> nos documentos da época): Python + Tkinter, hoje guardado em [`legado/Bufalos`](legado/Bufalos). A
> partir da 3.0.0 ele passa a se chamar **Storio-Archiver**. O histórico das versões 2.x foi
> reconstruído dos documentos do legado (`README.md`, `WALKTHROUGH.md`, `instrucoes` e `p5archive.txt`).
> Esses documentos não registram datas, por isso cada versão aparece com "data não registrada", e nem
> sempre dizem em qual versão exata uma mudança entrou; onde isso acontece, está avisado.

## [Não lançado]

Nada ainda depois da 3.0.0-rc.8.

## [3.0.0-rc.8] - 2026-12-18

A transcrição do P5 de 18/12 mostrou o que a rc.7 não cobria. O relatório do job mostra só o momento
atual e alterna, a cada 5 minutos, entre o pedido de fita e a checagem do drive ("taking inventory").
Depois das 16:10, a mensagem mudou para "Cannot obtain stream" (todos os drives em uso). E as linhas
vermelhas "Socket exception … (10054)" eram só o servidor SSH fechando a conexão parada.

### Adicionado

- Aviso **"P5 aguardando drive livre"** quando o relatório do job diz "all streams and/or drives
  currently in use / Cannot obtain stream to mount pool …": cartão amarelo, "Parado: drive ocupado" e
  "Aguardando drive livre" na tela, código `P5-MON-DRIVE-BUSY` (WARNING) no log.
- Código `LOG-SSH-IDLE` (WARNING): o servidor SSH fechou a conexão que estava parada e o app abriu outra.

### Corrigido

- O aviso "P5 aguardando fita" da rc.7 ligava e desligava a cada checagem do drive e, depois do
  primeiro "P5-MON-TAPE-OK", não voltava mais. Agora a espera começa no pedido, segue durante as linhas
  de checagem ("taking inventory", "found volume", "position to label", fita sendo carregada) e só
  termina quando o P5 começa a gravar ("Save progress", "Positioning volume") ou o job acaba. O drive e
  a fita vistos na checagem ficam guardados para a frase do aviso.
- A queda da conexão SSH parada (`Socket exception … 10054` do paramiko) aparecia como **ERROR**. A
  gravação não é afetada (o app reconecta na consulta seguinte), então agora é um WARNING com a
  explicação; a mensagem original fica no detalhe da linha.

## [3.0.0-rc.7] - 2026-12-18

Na gravação de 18/12 o job 12144 ficou quase uma hora em 0 % com "Falta: ~0s" na tela. O app estava
certo em esperar, mas não dizia por quê: o P5 estava parado pedindo fita gravável do pool
`archive-manual`, e a fita no drive `sg1` não servia.

### Adicionado

- **Aviso "P5 aguardando fita"**: quando o relatório do job traz "Volumes required in pool …" e nada
  foi gravado desde a consulta anterior, o bloco Item atual mostra um cartão amarelo. A frase do item
  diz o pool pedido, o drive, a fita que está no drive e há quantos minutos o P5 espera. Velocidade e
  tempo restante viram "Parado: sem fita" e "Aguardando fita do pool …". Em inglês também.
- Códigos de log `P5-MON-TAPE-WAIT` (WARNING, ao começar a espera e a cada 10 minutos) e
  `P5-MON-TAPE-OK` (INFO, quando o P5 aceita a fita e volta a gravar).

### Corrigido

- A memória no sinal de vida (`APP-ALIVE`) aparecia como `memoria_mb=?` no Windows: a chamada à API do
  sistema passava o identificador do processo com 32 bits. Agora usa `K32GetProcessMemoryInfo` com os
  tipos de 64 bits declarados.

### Sem mudança

- O app continua sem cancelar o job enquanto o P5 espera fita, como o legado. A conversa com o P5, as
  linhas herdadas do `ingest.log` e as chaves do progresso são as mesmas; a chave `tape_wait` só
  aparece no progresso enquanto o P5 pede fita.

## [3.0.0-rc.6] - 2026-12-18

O agendador "não funcionava" porque ligar a caixa só guardava a configuração: quem grava é a gravação
programada, que só existia quando o app abria com o agendador ligado. Agora a tela diz o que está
programado e pergunta antes de cada passo que grava (ou deixa de gravar) de verdade.

### Adicionado

- **Frase de estado no bloco Agendador**: "Desligado", "Ligado, mas nada programado: clique em
  Programar gravação", "Programado: começa hoje às 21:00 (em 5 h 12 min)", "Gravando no horário, até
  06:00 (faltam 3 h)", fila vazia vigiando a planilha e "Parando". Ela se atualiza sozinha.
- **Linha do tempo de 24 horas** com a janela pintada (dois pedaços quando passa da meia-noite), a
  marca de agora e a duração ("9 h, passa da meia-noite").
- Atalhos **Noite 21:00–06:00** e **Madrugada 00:00–06:00**, que preenchem De e Até.
- A barra lateral mostra "Programado para 21:00", "Ligado, nada programado" ou "Desligado".
- Cada programação, cancelamento, "desligar e gravar agora" e "só salvar" fica no log com um código
  próprio (`SVC-SCHED-*`), com a origem e a hora.

### Alterado

- **Ligar o agendador agora programa a gravação** (diferente do Bufalos): ao ligar a caixa, ou salvar o
  horário com ela ligada, sem nada rodando, o app pergunta se deve programar a gravação real, com a
  mesma confirmação de "Iniciar gravação real" (e o aviso extra quando a planilha está em somente
  leitura). "Só salvar, sem programar" faz como antes.
- **Desligar o agendador com gravação programada pede confirmação** (diferente do Bufalos): "Cancelar a
  programação", "Desligar e gravar agora" (a gravação real começa na hora, como no Bufalos) ou "Voltar".
  Com um item gravando, desligar só salva e a fila segue sem esperar horário.
- O bloco Agendador virou um formulário só: a caixa não grava sozinha, e o botão **Salvar** grava a
  caixa e o horário juntos.
- O botão principal muda de nome: "Programar gravação (começa às 21:00)" com o agendador ligado, ou
  "Iniciar gravação real (dentro do horário)" quando já é a hora.
- Durante a espera do agendador, **Parar** aparece como **Cancelar programação** e a mensagem diz que o
  app não grava até você programar de novo.
- "Ignorar o agendador nesta simulação" (só no modo debug) foi para o bloco Agendador.

### Corrigido

- Ligar a caixa do agendador não deixa mais o app parado sem avisar: a tela mostra que nada está
  programado e oferece programar.
- Desmarcar o agendador com a gravação esperando não envia mais um job real ao P5 sem confirmação.
- Um "Iniciar gravação real" recusado (gravação já rodando) não grava mais a caixa e o horário da tela.

## [3.0.0-rc.5] - 2026-12-14

### Adicionado

- **Diagnóstico de quedas**: se o app cair por uma falha interna do sistema, a pilha de todas as
  threads fica em `logs/falhas.log`; exceções sem tratamento vão para o log como CRITICAL, com a pilha.
- Na abertura seguinte a uma queda (ou fechamento forçado), o log avisa que **a sessão anterior não
  terminou normalmente**, com a hora do último registro e a falha, se houver.
- **Sinal de vida** a cada 5 minutos no log (tempo aberto, threads e memória) e registro dos eventos da
  janela própria (mostrada, carregada, minimizada, restaurada, fechada).
- O `.zip` de suporte leva o `falhas.log`.

## [3.0.0-rc.4] - 2026-12-11

### Adicionado

- Botão **Copiar log inteiro** na página Log e no console da Gravação: copia o `ingest.log` atual
  inteiro, mascarado, para colar onde precisar. Sem área de transferência, abre uma página com o log
  num campo para selecionar e copiar.
- Cada versão publicada sai na página **Releases** do GitHub, com os pacotes de Windows e Mac e as
  notas do CHANGELOG: link fixo, sem prazo e sem zip dentro de zip.

## [3.0.0-rc.3] - 2026-12-08

### Corrigido

- **A janela própria não abria no Windows** ("Failed to resolve Python.Runtime.Loader.Initialize"): o
  Windows marca os arquivos do zip baixado e o .NET recusa as DLLs marcadas. O app agora tira essa
  marca das DLLs da janela antes de abrir (o mesmo que o Unblock-File).
- **Abrir o app pela segunda vez fechava com erro** quando a janela não carregava: agora ele abre o
  navegador na instância que já está aberta, como na primeira abertura.

## [3.0.0-rc.2] - 2026-12-08

Correção do primeiro teste do executável no Windows.

### Corrigido

- **O executável não conversava com o P5 por SSH** ("No module named 'paramiko'"): a biblioteca de SSH
  não entrava no pacote. Agora entra, e o autoteste do build confere o SSH, a planilha e a janela antes
  de liberar o pacote.

### Adicionado

- O pacote de cada sistema traz, junto do programa, o modelo `config.ini.example` e um `LEIA-ME.txt`
  com o que é preciso para rodar (config.ini, chave do Google, acesso ao P5), o desbloqueio dos arquivos
  no Windows e o aviso sobre o agendador ligado.

## [3.0.0-rc.1] - 2026-12-07

Primeira candidata à 3.0.0 (marco M4, "documentação e fechamento"). **Ainda não é a versão de
produção**: a 3.0.0 final sai depois da homologação com o P5 e a planilha de verdade e da virada para
produção (`docs/homologacao.md`, HOM-401 a HOM-414). O Bufalos Archiver segue em produção até lá. A
conversa com o P5, a planilha, a varredura e o agendador não mudaram.

### Adicionado

- **Manual de uso** em português (`docs/manual-de-uso.md`) e **user guide** em inglês
  (`docs/user-guide.md`), com capturas de tela nos dois idiomas, para quem opera o app no dia a dia.
- **Ajuda com o manual**: a página Ajuda mostra o manual no idioma da tela (em inglês, o guia em inglês;
  se ele faltar, o manual em português com aviso), com sumário, capturas e as **Novidades** de cada
  versão, com a versão em uso aberta. Daqui também sai o .zip para o suporte.
- **Ícone do Storio** no executável do Windows e no app do Mac, feito a partir do símbolo da marca.
- Roteiro de homologação do M4 (HOM-401 a HOM-414): ícone, Ajuda nos dois idiomas, Novidades e o passo a
  passo da virada do Bufalos para o Storio-Archiver, com o caminho para voltar atrás.
- O índice de funções lista também os eventos do barramento e do fluxo e todos os códigos de log.

### Alterado

- A Ajuda troca o bloco "O que cada página faz" pelo manual completo.
- O executável leva o manual, o guia em inglês, as capturas e o `CHANGELOG.md`, e o autoteste confere
  que a Ajuda mostra o manual.
- O ícone fica guardado pronto em `packaging/icone/`; o build não precisa mais do Pillow.
- A matriz de paridade com o Bufalos está fechada: nenhuma linha fica pendente, e cada uma aponta para
  um teste ou um passo de homologação.
- O `config.ini.example` usa só valores de exemplo (IP de documentação e `/Volumes/EXEMPLO`) e explica
  direito o `path_map_<letra>`, que só vale fora do Windows.

### Corrigido

- O texto da confirmação (diálogo) mantém a quebra entre os parágrafos, em vez de juntar tudo numa linha.
- A pasta de dados na Ajuda e em Configurações quebra a linha nas barras do caminho, não no meio de um
  nome.
- O sumário da Ajuda não repete o «Sumário» do próprio manual.
- No celular, a lista de cartões da Varredura não fica numa caixa baixa com rolagem própria: a página
  rola, e os títulos de ordenação ocupam uma linha só.
- Em inglês, o número de arquivos do item atual aparece como «1 file(s)», e não «1 files».

## [3.0.0-beta.1] - 2026-12-07

Primeiro beta da 3.0.0, para homologação do **desenho final** (marco M3, "interface final"). **Não é
versão de produção**: o Bufalos Archiver segue em produção em `legado/Bufalos`, intacto. Tudo o que a
alpha.2 fazia continua igual, inclusive sem JavaScript; o que muda é como as telas aparecem, o inglês e o
uso pelo teclado. O backend (P5, planilha, varredura, fluxo e configuração) não mudou.

### Adicionado

- Telas em **bento** com a marca Storio: logo, «Archiver» e a versão na barra lateral, cores e ícones do
  guia, fontes locais.
- **Tamanhos de 800×600 a 8K e ultrawide**: a janela abre com mínimo de 800×600; abaixo de 1100 px o
  menu vira um trilho de ícones e, no celular, uma gaveta. Em monitor ultrawide, o console da Gravação
  vira uma coluna à direita; em 4K e 8K a letra e os blocos crescem junto e têm largura máxima.
- **Todos os estados desenhados**: item atual com anel, passos e etiqueta por fase (preparando,
  escaneando, gravando, espera do agendador, parado, erro), faixa de resultado por nível, estados vazios,
  carregando, desconectado, sem resposta (com «Tentar agora»), desatualizado e somente leitura.
- **Inglês completo**, inclusive os textos de estado que vêm do fluxo, da varredura e do P5 (em
  português continuam idênticos aos do Bufalos). Em inglês, a página Log mostra a descrição de cada
  código de log.
- **Teclado e leitor de tela**: foco sempre visível, atalhos de uma tecla (`?` mostra a lista; dá para
  desligar), setas e Espaço na tabela da varredura, anúncios curtos das mudanças de fase, suporte a
  contraste alto, cores forçadas e movimento reduzido.
- Tabela da varredura por **prioridade de colunas**: em tela estreita as colunas menos importantes vão
  para «Detalhes» da linha; abaixo de 600 px a tabela vira uma lista de cartões.
- Log ao vivo com **«Pausar» e «Continuar»**, e o nível do log que **volta ao padrão sozinho** depois de
  15, 60 ou 240 minutos (código `SVC-CONFIG-LOG-REVERT`).
- **Máscara do horário** mais esperta: `9` vira `09:00`, `21h30` vira `21:30`, as setas mudam hora e
  minuto, e um horário inválido fica marcado com a dica.
- Com o modo debug, para quem está na própria máquina: **«Simular gravando na planilha»** (com
  confirmação) e **«Ignorar o agendador nesta simulação»** (PEND-48).
- A segunda abertura do app na mesma pasta de dados fica registrada no log da que já estava aberta
  (`APP-INSTANCE-BUSY`).
- Roteiro de navegador do M3 (`scripts/e2e/roteiro_m3.mjs`) em 15 tamanhos de tela, com e sem
  JavaScript, nos dois idiomas, com conferência de contraste; teste de integração com uma simulação
  inteira em inglês.
- Roteiro de homologação do M3 (`docs/homologacao.md`, HOM-301 a HOM-314).

### Alterado

- Letra mínima de 14 px e cinza claro mais forte, para o contraste AA em toda a interface.
- Na Gravação, «Ações» vem logo depois do item atual; no Log, o nível do log vem antes do histórico; na
  Varredura, as ações da tabela ficam acima dela e os números viram cartões.
- O tamanho da interface (Configurações) vale só para quem está na própria máquina; pela rede vale o
  zoom do navegador.
- Quem acompanha pela rede vê se há senha e os níveis do log, em leitura.
- Se uma parte do estado falha na leitura, a página abre mesmo assim, com a última leitura boa e um
  aviso, em vez de dar erro.

### Corrigido

- Recusa (`409`) na seleção da varredura mostra a página da tabela em que você estava, não a primeira, e
  marcar uma linha volta para a mesma linha.
- Durante a gravação, as ações do P5 («Validando fita e espaço em disco…», «Submetendo arquivamento…»,
  «Validando conectividade…») aparecem em inglês quando o idioma é inglês.
- Nome do idioma no trilho para o leitor de tela; área principal e painéis com rolagem alcançáveis pelo
  teclado; valor do cartão de número sem quebra no meio da palavra no celular; bloco «Item atual» sem
  esticar em 8K.
- Os ícones de resultado no anel do item atual não giram nem viram um disco cheio.
- A coluna de seleção da tabela da varredura leva a cor da linha, e a linha selecionada tem um tom só.
- No Log ao vivo, o aviso de vazio some quando chegam linhas; sem filtro ele diz «Nenhuma linha ainda».
- O «Atualizar» do Monitor sem JavaScript tem alvo de toque de 42 px.
- Com JavaScript, depois de marcar uma linha da varredura o foco volta para essa linha.
- A faixa de desconectado passa para «sem resposta» depois de 30 s também quando a página está
  consultando o servidor.
- Trocar o idioma não traz mais os textos ao vivo no idioma antigo, vindos do cache do navegador.
- CSS sem uso da antiga página Início saiu.
- Em janela baixa (784×530, 800×600), com a faixa de resultado na tela, «Iniciar gravação real», «Simular
  gravação» e «Parar» ficam na primeira tela: item e Ações sobem e os números descem.
- Um aviso com palavra ou caminho muito longo quebra a linha em vez de criar rolagem para o lado no
  celular.

## [3.0.0-alpha.2] - 2026-12-05

Segundo pré-lançamento da 3.0.0, para homologação **pela janela e pelo navegador** (marco M2, "telas
simples"). **Não é versão de produção**: o Bufalos Archiver segue em produção em `legado/Bufalos`,
intacto. Tudo o que a janela do Bufalos fazia agora tem página, com o mesmo comportamento e os mesmos
textos de estado; o desenho final (bento, tamanhos de 800×600 a 8K) e o inglês completo chegam na
beta.1. O backend do M1 não mudou: as telas só usam o que ele já fazia.

### Adicionado

- Página **Gravação** (a página inicial): «Simular gravação» (com o modo debug), «Iniciar gravação
  real» com a confirmação do Bufalos, «Parar», item atual com anel e passos, os quatro números
  (progresso geral, tamanho / arquivos, velocidade, tempo restante), resultado final, console da
  execução, «Processar Logado», agendador (ligar, De, Até, «Salvar horário») e o cartão "Configuração
  carregada". Tudo atualiza ao vivo, sem recarregar a página.
- Página **Varredura**: colar e limpar pastas, «Escanear e comparar» com progresso e resumo, tabela de 9
  colunas com ordenação pelo título, seleção por linha e os quatro seletores em grupo, contador
  «Selecionadas: X / Y», «Exportar CSV», «Copiar como tabela» e «Adicionar selecionadas na planilha»
  com confirmação.
- Página **Monitor P5** (só com o modo debug): ação, servidor, job ativo, últimos comandos, resposta e
  histórico, atualizando a cada segundo, com «Copiar comandos Tcl». A senha do `awsock` aparece
  mascarada.
- Página **Log**: histórico do `ingest.log` paginado, com filtro por nível, busca e troca de arquivo;
  «Exportar para suporte» gera um `.zip` com os logs, sem `config.ini`, sem chave e sem senha.
- Página **Configurações**: idioma e tamanho da interface, modo debug, níveis de log, acesso pela rede
  (somente acompanhar ou com controle), criar, trocar e remover a senha, HTTPS, «Abrir pasta» de dados
  e «Importar do Bufalos» (copia o `config.ini` e a chave que ele cita, sem sobrescrever nada). Página
  **Ajuda** com a versão, a pasta de dados e o que cada página faz.
- **Parar** pela tela: a gravação para no próximo ponto seguro (ou depois do item em andamento) e
  termina com o resultado novo «Gravação parada».
- **Início automático** com o agendador ligado, uma vez por abertura, como no Bufalos, com a mensagem
  `[AGENDADOR 24/7]` na tela e no `ingest.log`. Depois de «Parar», não reinicia sozinho.
- **Encerrar** com confirmação quando há gravação em andamento (a janela pede antes de fechar).
- Os três avisos de pendência na tela: o aviso fixo da Varredura (PEND-01), o Job ID deduzido
  (PEND-02) e a planilha em somente leitura, com confirmação extra para a gravação real (PEND-03).
- **Acesso pela rede completo**: senha criada na máquina local, papéis «Somente acompanhar» e com
  controle, sessão que expira com aviso, HTTPS opcional com certificado local (com a impressão digital
  na tela para conferir), aviso de texto sem criptografia. O que mexe em segurança, configuração e
  encerramento só se faz na máquina local.
- Computador acordado durante a gravação (Windows e Mac).
- Camada `services/` entre as telas e o backend: um fluxo, uma varredura e uma inclusão por vez, com o
  estado guardado no servidor (fechar a aba ou perder a rede não muda nada).
- Um pedido por formulário: recarregar a página ou clicar duas vezes não repete a ação.
- Testes de integração do M2 (`tests/integracao`): o app real, sem rede, simulando, parando na espera do
  agendador, varrendo, exportando e incluindo na planilha falsa, tudo por HTTP; e o roteiro de navegador
  (`scripts/e2e/roteiro_m2.mjs`), com e sem JavaScript.
- Dependência nova: `cryptography` (certificado local do HTTPS).
- Roteiro de homologação do M2 (`docs/homologacao.md`, HOM-201 a HOM-219).

### Alterado

- A página "Início" do M0 sai: a página inicial passa a ser a Gravação, e o bloco "Este aparelho" foi
  para Configurações.
- Textos de botões e títulos seguem a marca (sem emoji, só a primeira letra maiúscula); «Fechar» vira
  «Encerrar».
- O resultado final aparece como uma faixa na página (não um diálogo) e fica até você dispensar.
- Exportar CSV não abre mais o aviso «Exportação concluída»: o navegador mostra o arquivo salvo, e
  copiar a tabela virou um botão próprio.
- As linhas que o Bufalos só escrevia na caixa de log da tela (`[CONFIG]`, `[VARREDURA]`,
  `[AGENDADOR 24/7]`, falha ao exportar) agora também vão para o `ingest.log`.
- O ID da planilha aparece mascarado na tela.
- O Monitor P5 redesenha pelo conteúdo, e não pela hora do último comando: dois comandos no mesmo
  segundo aparecem os dois (PEND-29).
- A tabela da varredura fica travada enquanto há varredura ou inclusão, e as duas nunca rodam juntas.
- Ao iniciar, um horário inválido em De/Até não é gravado, e um horário igual ao salvo não regrava o
  `config.ini`.
- A etiqueta de fase volta a «Preparando» quando um ciclo novo começa depois de uma espera do agendador.
- Pela rede, a autenticação do Google nunca abre o navegador; só a janela local pode pedir o
  consentimento.

### Corrigido

- Percentual com zero itens não divide mais por zero (o Bufalos quebrava).
- As páginas leem a posição dos eventos antes do estado (Gravação, Varredura, Configurações e
  confirmações), sem perder uma mudança que chegue no meio.
- O envio automático do horário do agendador não trava depois de um horário recusado pelo navegador, e a
  caixa «Agendador ativo» alterna mesmo com o horário incompleto.
- A página não recarrega por cima de um envio já confirmado no diálogo.
- A página Gravação não recarrega mais no meio da primeira gravação da abertura, quando a planilha é lida
  pela primeira vez.

## [3.0.0-alpha.1] - 2026-11-28

Primeiro pré-lançamento da 3.0.0, para homologação pela linha de comando. **Não é versão de produção**:
o Bufalos Archiver segue em produção em `legado/Bufalos`, intacto.

Primeira etapa (marco M0, "esqueleto que anda"): o app novo abre, mostra uma página com evento ao vivo
e registra log.

Segunda etapa (marco M1): o **backend completo pela linha de comando**. A
conversa com o P5, a planilha, a varredura e o fluxo de gravação foram portados **sem mudar
comportamento**, e cada parte é comparada com o Bufalos Archiver por testes automáticos. As telas de
Gravação e Varredura chegam no marco M2; até a homologação, o Bufalos Archiver segue em produção.

### Adicionado

- Pacote novo `storio_archiver` na raiz do repositório, em Python 3.12, com a versão em um só lugar
  (`__version__`).
- Pasta de dados fora do pacote: `--data-dir` ou `STORIO_ARCHIVER_HOME`; modo portátil quando existe
  `config.ini` ao lado do executável; sem isso, a pasta do usuário. Nada é gravado ao abrir.
- Leitura do mesmo `config.ini` do Bufalos Archiver, com as mesmas regras e os mesmos padrões, mais
  chaves novas de nome único (`web_*`, `log_*`, `p5_plan_id`, `p5_client`, `path_map_*`).
- Edição do `config.ini` que troca só a linha alterada e preserva comentários, ordem e maiúsculas.
- Log novo: `ingest.log` com o mesmo formato de linha do legado, `logs/storio-archiver.jsonl` (uma linha
  JSON por evento) e `logs/p5-transcricao.log`; níveis TRACE e SUCCESS; rotação por tamanho; gravação
  fora da thread do fluxo; códigos estáveis de evento (ex.: `APP-START`).
- Servidor local com a página Início, entrada com senha, `/health`, estado do momento e eventos ao vivo
  (por cursor em `/api/events` e por SSE).
- Acesso pela rede com três papéis (janela local, somente acompanhar e controle), sessão em memória,
  proteção contra CSRF, conferência de `Host` e de origem, limite de tentativas e senha com scrypt.
- Janela própria (pywebview) e modo `--server`, sem janela.
- Instância única por pasta de dados: abrir de novo só leva você para a instância que já está aberta.
- Linha de comando com os argumentos do legado já reconhecidos (`--cli` e `--scan` passam a funcionar na
  3.0.0-alpha.1), mais `--server`, `--port`, `--data-dir`, `--version` e `--selftest` (autoteste que confere
  se o app sobe e responde).
- Executáveis de Windows e de Mac gerados pelo GitHub Actions: uma pasta com `Storio-Archiver` (janela)
  e `storio-archiver-cli` (terminal).
- Interface em português e inglês, com a identidade do Storio: CSS em camadas, tokens da marca e fontes
  locais.
- Testes de arquitetura (`tests/arquitetura`): resumo obrigatório, limite de linhas, sem função
  aninhada, contrato de import entre camadas, import sem efeito colateral, sem `print` fora da CLI, tipos
  nas assinaturas públicas, CSS só em camadas, versão e segredos.
- Índice de funções gerado do código (`docs/indice-de-funcoes.md`, por `scripts/gerar_indice.py`).
- Este changelog, com o histórico do Bufalos Archiver reconstruído.
- Testes automáticos e geração dos executáveis de Windows e Mac pelo GitHub Actions.
- **Backend completo pela linha de comando (M1).** `--cli`, `--live`, `--dryrun`, `-sheet`/`--sheet`/
  `--dryrun-sheet`, `--ignore-schedule`, `--scan` e `--auto-add` funcionam com a mesma precedência e as
  mesmas linhas no terminal do Bufalos Archiver.
- Conversa com o Archiware P5 (`p5/`): conexão, espaço em fita, submissão, monitoramento, conclusão e
  consulta ao catálogo, com os mesmos comandos, a mesma ordem, os mesmos tempos de espera e a mesma
  leitura das respostas, pelo `nsdchat` local ou por SSH. Descrita em `docs/protocolo-p5.md`.
- Planilha Google (`sheets/`): leitura, status, Job ID e inclusão de linhas `AutoLogagem`, com a
  autenticação em três vias e a leitura pública em CSV.
- Varredura (`scanner/`): mesma resolução de pastas, mesma consulta ao P5 e mesmo cruzamento com a
  planilha. Ordenação, seleção, resumo e exportação em CSV saíram da tela para o backend, com teste.
- Fluxo de gravação (`archive/`): mesmos eventos, mesmas esperas e mesmas escritas na planilha.
  Agendador, horários e Processar Logado continuam valendo na hora, para o fluxo em andamento.
- **Parar.** O fluxo aceita um pedido de parada nos pontos seguros (espera do agendador, esperas de
  5 minutos e antes de cada item) e termina com o resultado `stopped`. Nunca para entre gravar
  `Processando` e o status final, e não cancela o job no P5. Na linha de comando, Ctrl+C pede a parada;
  um segundo Ctrl+C encerra na hora.
- **Testes golden** (`tests/golden`, mais de 1.600): rodam o Bufalos Archiver isolado, sem rede, e
  comparam com o app novo os bytes enviados ao `nsdchat`, a sequência do SSH, as escritas na planilha,
  os eventos, as esperas e as linhas de log. Trocar um único caractere de qualquer comando enviado ao P5
  derruba um teste.
- **Log bem mais verboso.** Cada evento tem um código estável (mais de 250 no catálogo). Passam a ser
  registrados: início, fim e duração de cada etapa; cada decisão de leitura de resposta (qual linha
  virou Job ID e por quê; de onde vieram velocidade, percentual e tempo restante); cada troca de
  estado; cada chamada externa, com duração e resultado. A transcrição guarda cada lote enviado ao P5 e
  a resposta crua. Formato, níveis, rotação e volume estimado estão em `docs/plano-de-log.md`.
- Aviso quando o Job ID foi deduzido da resposta do P5 (no log, no terminal e no evento do item) e
  indicação de que a planilha está em modo somente leitura.
- Chaves novas em uso: `p5_plan_id` e `p5_client` (com os valores que eram fixos como padrão) e
  `path_map_<letra>`, que liga a unidade de rede da planilha à pasta montada quando o app roda fora do
  Windows.
- Documentos do M1: `docs/protocolo-p5.md` (a conversa com o P5, comando por comando),
  `docs/paridade-legado.md` (mais de 260 linhas ligando cada função, argumento, chave e texto de tela do legado
  ao equivalente novo e ao teste), `docs/pendencias.md` (56 pontos que esperam a sua decisão, quase todos
  comportamentos preservados do legado) e `docs/plano-de-log.md`. Testes de arquitetura conferem que eles batem com o código.

### Alterado

- O app passa a se chamar Storio-Archiver. O Bufalos Archiver fica em `legado/Bufalos` e não é
  importado pelo código novo.
- `debug = false` e a pasta `output/` não são mais criados sozinhos ao abrir o app.
- O ID da planilha não vem mais embutido no código: sem a chave no `config.ini`, o valor fica vazio.
- Um `%` solto em um valor do `config.ini` é lido como está (no legado, a leitura parava pela metade).
- Porta do SSH e números das variáveis de ambiente inválidos caem no padrão, com aviso (no legado, o
  app não abria).
- `config.ini` salvo com BOM passa a ser lido (no legado, todos os valores caíam no padrão).
- O `.env` é lido só da pasta de dados (o legado procurava subindo a partir de `src/`).
- Os executáveis passam a ser gerados pelo GitHub Actions, e não mais à mão a cada alteração.
- `openpyxl` sai das dependências (não era usado).
- Nenhum comportamento suspeito do P5, da planilha ou do fluxo foi "consertado" no M1: todos foram
  preservados e estão listados em `docs/pendencias.md`. As diferenças abaixo são as únicas, e cada uma
  tem teste (lista completa em `docs/paridade-legado.md`).
- O terminal mostra o log de INFO para cima; as linhas de diagnóstico (DEBUG) ficam só nos arquivos.
- Na linha de comando, um erro inesperado no fluxo ou na varredura vira uma linha de erro, o resumo
  final e o código de saída 1 (antes, o programa morria com traceback).
- Na linha de comando, uma abreviação que só casa com uma opção nova (`--ser`, `--no`, `--v`, `--p`,
  `--da`) deixa de ser erro de argumento. As abreviações que o Bufalos aceitava continuam com o mesmo
  sentido.
- Salvar o horário do agendador fora do formato `HH:MM` é recusado (o legado gravava qualquer texto, e
  o horário inválido liberava a gravação a qualquer hora). Um horário inválido digitado direto no
  `config.ini` continua liberando, como no legado (pendência PEND-37).
- No modo servidor, a autenticação do Google não tenta mais a via que abre o navegador.
- No Windows, o `nsdchat` local não abre mais uma janela de console a cada consulta.
- No `ingest.log`, uma quebra de linha dentro de um registro aparece como `\n` (um registro é sempre
  uma linha) e o código do evento abre o bloco `[DEV: …]`.
- O nome sugerido para o CSV da varredura passa de `varredura_bufalos_…` para `varredura_storio_…`.
- O plano e o cliente do P5 deixam de ser fixos no código (`10002` e `localhost` viram os padrões de
  `p5_plan_id` e `p5_client`).
- O Monitor P5 passa a ser alimentado por um objeto próprio de cada execução, compartilhado entre a
  gravação e a varredura, e não mais por um estado global.

### Corrigido

- Senhas, chaves privadas e o ID da planilha não aparecem mais no log: são mascarados em todos os
  destinos.
- As linhas da leitura do `config.ini` ("lido com sucesso", "não foi encontrado", "Falha ao processar")
  voltam ao `ingest.log` e ao terminal em todos os modos; com `config.ini` ilegível, o cabeçalho da
  sessão avisa que valem os padrões em vez de dizer "Configuração lida.".
- `nsdchat` local com o Python em modo UTF-8: o encoding acompanha o modo, como no legado.
- Pasta de dados que não pode ser preparada (`--data-dir` apontando para um arquivo, por exemplo): uma
  linha de aviso e código de saída 1, no lugar do traceback.
- No Windows, a ajuda (`--help`) e os erros de argumento saem em UTF-8, como no legado.
- No Windows, as fontes da interface (`.woff2`) eram servidas como arquivo binário genérico; agora saem
  com o tipo certo (`font/woff2`).
- A senha do P5 dentro do endereço `awsock` e o `p5_config` inteiro, que o fluxo registrava, saem
  mascarados do log, do terminal, da transcrição e dos eventos. O que é enviado ao P5 não muda.
- Chave SSH com as versões novas do paramiko: um tipo de chave que a biblioteca não tem mais é pulado
  (antes, toda autenticação por chave falhava).
- Exportar a varredura com um tamanho ausente não quebra mais: a célula sai vazia.
- Linha de comando sem terminal (executável de janela) não quebra mais ao escrever o progresso.
- Linha de comando com a saída ligada a um programa que já fechou (`… | outro`): o fluxo vai até o fim
  e o código de saída não muda (antes, o programa morria no meio do fluxo).

## [2.1.9] - data não registrada

### Adicionado

- Log periódico no console, a cada 15 segundos aproximadamente, enquanto o job está em `running`
  (`Gravando Job <id>: X% | Velocidade: Y MB/s...`).

### Alterado

- O monitoramento do job devolve status, total gravado, arquivos e relatório por avaliação direta no
  interpretador Tcl (`format "P5_MON|%s|%s|%s|%s" ...`), no lugar do comando `puts`.

### Corrigido

- Erro `can not find channel named "stdout"` no monitoramento de jobs pelo `nsdchat` via SSH.
- A velocidade instantânea do P5 (ex.: `284.00 MB/sec`) e os kilobytes gravados chegam completos à
  interface e ao `ingest.log`.
- A varredura do catálogo (`proc check_entry`) devolve `RESULT|...` direto, com `catch {puts ...}`, e
  deixa de falhar por falta do canal `stdout`.

## [2.1.8] - data não registrada

### Adicionado

- Tolerância de até 180 segundos, com nova tentativa a cada 5 segundos, enquanto o P5 aloca a fita e
  inicia o job (`unknown`, `waiting`, `pending`, `scheduled`).
- Reconhecimento dos estados de espera do P5 (`waiting`, `pending`, `scheduled`, `queued`, `hold`) e do
  alerta "Cannot obtain stream to mount pool": o app aguarda o drive sem pular para o próximo item nem
  disparar jobs concorrentes.

### Alterado

- A mensagem `Concluído: X arquivos escaneados` virou `[OK] Varredura de arquivos locais: X arquivos`,
  para não ser confundida com o status de conclusão da planilha.

### Corrigido

- Falso erro imediato quando o job respondia `unknown` no primeiro segundo.

## [2.1.7] - data não registrada

### Adicionado

- Telemetria de gravação em tempo real: velocidade lida do relatório do P5 (`Job report`, ex.:
  `198.38 MB/sec`) e kilobytes gravados (`Job totalkbytes`); a interface mostra a velocidade em MB/s, o
  percentual do item e o tempo restante.
- Revalidação da linha na planilha antes de cada item: se alguém mudou o status durante o lote
  (`Logado`, `Concluido`, `Pausa` e outros), o app avisa no console e pula o item sem sobrescrever a
  planilha.

### Alterado

- Nada registrado nas fontes.

### Corrigido

- Nada registrado nas fontes.

## [2.1.6] - data não registrada

### Adicionado

- Nada registrado nas fontes.

### Alterado

- Varredura do catálogo do P5 em passada única: todas as pastas em um só comando Tcl e uma só sessão
  SSH, sem divisão em lotes.
- Consulta direta ao catálogo (`ArchiveEntry handle localhost $caminho "Default Archive"`), com só duas
  tentativas extras (barra final e banco `Default-Archive`), no lugar da busca exaustiva.
- Cálculo do tamanho das pastas no storage de rede em paralelo, com 8 threads, profundidade limitada
  (`max_depth=4`) e filtro de pastas de cache.

### Corrigido

- Nada registrado nas fontes.

## [2.1.5] - data não registrada

### Adicionado

- Nada registrado nas fontes.

### Alterado

- Varredura e gravação isoladas: cada uma com sua instância e sua sessão. A varredura só faz consultas
  de leitura e fecha a conexão em `finally: writer.close()`.
- Os comandos de gravação (`srvinfo address`, consulta de pool e submissão do job) passam a usar
  `catch {puts ...}` com retorno direto do interpretador.

### Corrigido

- Removido o `shutdown_write()` do canal SSH: os comandos terminam com `exit`, e `check_connection`,
  `check_tape_space` e `archive_folder` voltam a receber a resposta completa.

## [2.1.4] - data não registrada

### Adicionado

- Nada registrado nas fontes.

### Alterado

- Lotes da varredura reduzidos de 50 para 25 itens, com progresso na tela a cada lote.
- O procedimento Tcl `cmd_proc` devolve o texto direto, junto com `catch {puts ...}`.
- Levantamento dos dados locais (`get_quick_folder_stats`) com `os.scandir` iterativo e contagem direta
  do primeiro nível.

### Corrigido

- Travamento da varredura no P5: saiu o `RestoreSelection` recursivo em lote, que congelava o `nsdchat`
  com centenas de pastas. No lugar entram `ArchiveEntry size`, `Job totalkbytes` ou o tamanho do disco
  ou da planilha.

## [2.1.3] - data não registrada

### Adicionado

- Nada registrado nas fontes.

### Alterado

- Nada registrado nas fontes.

### Corrigido

- Erro `can not find channel named "stdout"` em pipes e sockets do `nsdchat`: os comandos passam a
  devolver o valor direto do interpretador Tcl (`set addr`, `list`, `set job`).
- Bloqueio indevido "Pool de mídias não identificado no plano P5" em planos com pool dinâmico (como o
  `10002`): a escolha da mídia fica com o próprio P5.

## [2.1.2] - data não registrada

### Adicionado

- Nada registrado nas fontes.

### Alterado

- Nada registrado nas fontes.

### Corrigido

- O prefixo `sudo -S` deixa de ser usado na chamada do `nsdchat` via SSH, mesmo com
  `ssh_use_sudo = true` em um `config.ini` antigo. O `sudo` capturava a entrada, consumia os comandos
  Tcl e devolvia resposta vazia, o que bloqueava a checagem de conexão (`srvinfo address`).

## [2.1.1] - data não registrada

### Adicionado

- Nada registrado nas fontes.

### Alterado

- Consulta direta ao catálogo por `localhost` e `Default Archive`, com o caminho original.
- Fim das iterações sobre estações remotas (`Client names`) e IPs, que causavam travamento por tempo
  esgotado de rede.
- Tamanho em bytes obtido primeiro de `Job <id> totalkbytes` e de `RestoreSelection size`.
- Largura da coluna ajustada na tabela, junto com a limpeza dos textos de fita e job.

### Corrigido

- Removido o prefixo `sudo -S` redundante na chamada do `nsdchat`, que causava o prompt de senha,
  lentidão e conflito na entrada dos comandos.
- Removido o `shutdown_write()` prematuro, que encerrava a entrada antes de o `nsdchat` ler os
  comandos.
- Removidos comandos Tcl que não existem no P5 (`fconfigure` e `flush stdout`).
- Parênteses acumulados nos textos de fita e job, como `((Manual) ...)`.

## [2.1.0] - data não registrada

As fontes marcam estes itens como "v2.1" ou como novidades "v2.1.0 - v2.1.6", sem dizer a versão exata.
Eles ficam aqui por serem a base da série 2.1.

### Adicionado

- Exportação da varredura para CSV (`utf-8-sig`, separador `;`), com cópia da tabela para a área de
  transferência.
- Modo debug no `config.ini` (`debug` em `[General]`, criado como `false` quando não existe): com
  `false`, os botões de diagnóstico ficam ocultos.
- Ordenação da tabela da varredura por qualquer coluna.
- Entrada de pastas em três níveis: raiz, categoria ou projeto direto.
- Registro no `ingest.log` de cada consulta ao P5: item encontrado (`INDEXED`, com bytes e fitas) ou
  motivo de não ter sido encontrado.

### Alterado

- Tamanhos em bytes nas colunas "Tam. Archive" e "Tam. Origem", com separador de milhar. Quando o P5 não
  devolve o tamanho, aparece o valor da planilha ou uma indicação explícita, sem número estimado.
- Janela padronizada em 1320x820 e centralizada, para caber em telas Full HD.

### Corrigido

- Itens adicionados como `AutoLogagem` vão para a primeira linha realmente livre da tabela. Antes,
  planilhas com bordas pré-formatadas empurravam os dados para a linha 1002.

## [2.0.0] - data não registrada

As fontes descrevem o módulo de varredura já no estado da 2.1.6. Aqui fica só o que elas atribuem à
2.0.0.

### Adicionado

- Módulo de varredura (`FolderScanner`) e aba "Varredura & AutoLogagem".
- Entrada por texto: uma pasta base ou vários caminhos de projeto; a pasta base é expandida nas
  subpastas.
- Conversão de caminho 1:1 do Windows para o volume do P5.
- Consulta ao catálogo do P5 por comandos Tcl no `nsdchat`, para saber se cada pasta já foi arquivada.
- Leitura em lote dos metadados do arquivamento (identificador, status, fita, data e tamanho) para as
  colunas "Data Archive", "Tam. Archive" e "Fita / Job".
- Cruzamento de cada pasta com a planilha: `Concluido` ou `Logado` na planilha conta como já arquivado.
- Status `AutoLogagem`: itens adicionados pela varredura entram sozinhos no fluxo de gravação, junto
  com `Processar` e `Logado`.

### Alterado

- Nada registrado nas fontes.

### Corrigido

- Nada registrado nas fontes.

## Sem versão registrada

As fontes não registram versões anteriores à 2.0.0. Elas descrevem, sem dizer em que versão entraram: a
planilha do Google Sheets como fila (status `Processar`, `Processando`, `Concluido`, `Concluido com
Alerta`, `Erro` e `Estado não identificado`), a gravação em fita pelo Archiware P5 com o `nsdchat`
(local ou por SSH), a autenticação no Google em três níveis, o `ingest.log`, o agendador de horário, a
opção "Processar Logado", a simulação (dry run) e a linha de comando.
