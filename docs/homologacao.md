# Homologação

Roteiros para você conferir, na sua máquina, o que não dá para testar de fora: a janela, os executáveis,
a rede, o P5 e a planilha. Cada passo tem um critério de aceite. Anote o que falhar e me passe o número.

## M0 — esqueleto que anda (cerca de 10 minutos)

O M0 **não fala com o P5 nem com a planilha**. Ele prova que o app abre, mostra eventos ao vivo, grava
log e aceita acesso pela rede, no Windows e no Mac. O Bufalos Archiver continua em produção.

**Onde baixar:** no GitHub, aba *Actions* → *Executáveis* → a execução mais recente → *Artifacts*.
Baixe `Storio-Archiver-windows` ou `Storio-Archiver-mac-apple-silicon` (ou `-mac-intel`) e descompacte.

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-001 | **Windows:** abra `Storio-Archiver.exe`. **Mac:** clique com o botão direito em `Storio-Archiver.app` → *Abrir* (o app ainda não é assinado). | Abre uma janela com a página "Início", logo do Storio e menu à esquerda. No Windows pode aparecer o aviso do SmartScreen: *Mais informações* → *Executar assim mesmo*. |
| HOM-002 | Olhe o cartão "Relógio do servidor" por alguns segundos. | A hora anda sozinha e "Conexão ao vivo" mostra "Ao vivo". |
| HOM-003 | Diminua a janela até o mínimo e depois maximize. | No mínimo (800×600) o menu vira um trilho de ícones e nada fica cortado. Maximizada, os blocos se reorganizam. |
| HOM-004 | Troque para "English" no rodapé do menu e volte para "Português". | Os textos mudam de idioma. |
| HOM-005 | Com o app aberto, abra o executável de novo. | Não abre um segundo app: aparece outra janela ligada ao mesmo. |
| HOM-006 | Feche a janela. No Gerenciador de Tarefas (ou Monitor de Atividade), procure "Storio-Archiver". | O processo encerrou. |
| HOM-007 | Abra a pasta de dados: **Windows** `%APPDATA%\Storio-Archiver`; **Mac** `~/Library/Application Support/Storio-Archiver`. | Existem `ingest.log` e `logs\storio-archiver.jsonl`. A última linha do `ingest.log` diz "Storio-Archiver encerrado". |
| HOM-008 | No terminal, dentro da pasta descompactada: **Windows** `storio-archiver-cli.exe --selftest`; **Mac** `Storio-Archiver.app/Contents/MacOS/storio-archiver-cli --selftest`. | Mostra `autoteste: ok`. |
| HOM-009 | Copie o `config.ini` do Bufalos para a pasta de dados e acrescente, no fim, uma seção `[Web]` com `web_lan_access = true`. Abra o app. O Windows pode pedir permissão do firewall: permita em rede privada. | O app abre normalmente. Em "Este aparelho", "Acesso pela rede" aparece ligado e "Configuração carregada". |
| HOM-010 | De outro computador da mesma rede, abra `http://IP-DO-COMPUTADOR:8765` no navegador. | Aparece a página "Entrar" pedindo senha. (A criação da senha pela tela chega no marco M2; aqui basta ver a página.) |
| HOM-011 | **Só no Mac:** no primeiro acesso à rede ou a um volume, o sistema pode pedir permissão de "Rede local". | O pedido aparece com o texto do Storio-Archiver. Permita. |

Se o HOM-001 falhar no Windows com uma página em branco, falta o *WebView2 Runtime* (já vem no Windows 11
e no Windows 10 atualizado). O app então abre no navegador padrão; me avise se isso acontecer.

## M1 — backend pela linha de comando (cerca de 40 minutos)

O M1 faz, pelo terminal, tudo o que o Bufalos faz: lê a planilha, conversa com o P5, grava e atualiza
a planilha. Ainda não tem tela para isso (chega no M2). **O Bufalos continua em produção**; estes
passos servem para comparar os dois.

**Regra de segurança:** do HOM-104 em diante, use **uma aba de teste** da planilha. Crie a aba copiando
o cabeçalho da aba de produção, ponha nela uma ou duas pastas pequenas e troque `Page = ...` no
`config.ini` da pasta de dados do Storio-Archiver. O modo `--sheet` grava `Concluido` e o job `99999`
de verdade nas linhas, e o modo `--live` grava em fita.

**Como chamar:** no terminal, dentro da pasta descompactada. **Windows:** `storio-archiver-cli.exe`.
**Mac:** `Storio-Archiver.app/Contents/MacOS/storio-archiver-cli`. Abaixo aparece só `storio-archiver-cli`.

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-101 | Copie para a pasta de dados (a mesma do HOM-007) o `config.ini` do Bufalos e o arquivo `.json` da chave Google que ele cita. | Os dois arquivos ficam lado a lado na pasta de dados. |
| HOM-102 | `storio-archiver-cli --cli --ignore-schedule` (simulação: lê a planilha, lê as pastas no disco, **não grava nada** e não fala com o P5). | Mostra o cabeçalho do modo, lê a planilha, lista os itens pendentes, simula cada gravação e termina com "PROCESSAMENTO TERMINADO" e as contagens. Nenhuma célula da planilha muda. |
| HOM-103 | Rode o Bufalos com os mesmos argumentos (`BufalosArchiver.exe --cli --ignore-schedule`) e compare as duas saídas. | Mesmos itens, na mesma ordem, com os mesmos tamanhos e as mesmas contagens. Diferenças esperadas: as primeiras linhas (cabeçalho da sessão), `code=...` dentro do bloco `[DEV: ...]` e senhas trocadas por `***`. |
| HOM-104 | Com a aba de teste no `config.ini`: `storio-archiver-cli --cli --sheet --ignore-schedule`. | Cada linha da aba de teste passa por `Processando` e termina em `Concluido`, com job `99999`. Nada é enviado ao P5. |
| HOM-105 | Limpe o status e o job das linhas da aba de teste. Rode `storio-archiver-cli --cli --live --ignore-schedule` com **uma pasta pequena**. | O terminal mostra conexão com o P5, checagem de fita, "Gravação iniciada com sucesso. Job ID: N" e o progresso até o fim. No P5, o job N existe e terminou. Na planilha, a linha ficou `Concluido` (ou `Concluido com Alerta`) com o job N. |
| HOM-106 | Ligue o agendador no `config.ini` com uma janela que não inclua a hora atual e rode `storio-archiver-cli --cli`. Quando aparecer a espera do agendador, aperte Ctrl+C **uma vez**. | Aparece "PROCESSAMENTO INTERROMPIDO A PEDIDO" e o programa encerra sozinho em poucos segundos, sem mensagem de erro do Python. |
| HOM-107 | `storio-archiver-cli --scan "CAMINHO_DE_UMA_PASTA_COM_PROJETOS"` e o mesmo no Bufalos. | A mesma tabela nos dois. (Neste modo nenhum dos dois consulta o P5 de verdade; ver PEND-09 em `docs/pendencias.md`.) |
| HOM-108 | Abra `ingest.log` e `logs/p5-transcricao.log` na pasta de dados depois do HOM-105. | O `ingest.log` tem as mesmas linhas do Bufalos e muitas a mais (DEBUG). O `p5-transcricao.log` mostra cada lote enviado ao P5 e a resposta. Procure a senha do P5 e a do SSH nos dois: **não podem aparecer**. |
| HOM-109 | Me envie o `logs/p5-transcricao.log` do HOM-105 (ele já sai com as senhas mascaradas) e, se puder, o `ingest.log` do Bufalos de uma gravação real recente. | Eu comparo comando a comando a conversa do app novo com a do Bufalos no P5 de verdade. |
| HOM-110 | **Só no Mac:** repita HOM-102 e HOM-107 com uma pasta que tenha acento no nome (por exemplo `PRODUÇÃO`). | A pasta é encontrada e o caminho aparece igual ao do Windows. Se a pasta não for encontrada ou aparecer como não cadastrada, me avise: é o ponto de maior risco fora do Windows (nomes com acento decomposto). |

O que estes passos não cobrem: a varredura consultando o P5 de verdade (só pela tela, no M2) e a
gravação dentro da janela do agendador durante a madrugada (vale deixar o HOM-105 rodar uma noite com o
agendador ligado, na aba de teste, antes de trocar o Bufalos em produção).

## M2 — pela janela e pelo navegador (cerca de 60 minutos)

O M2 traz as telas simples: tudo o que a janela do Bufalos fazia agora se faz pela janela do
Storio-Archiver ou pelo navegador, inclusive de outra máquina, com senha. O desenho final (bento,
tamanhos, inglês completo) é do M3: aqui o que conta é **funcionar igual ao Bufalos**. **O Bufalos
continua em produção.**

**Regra de segurança (a mesma do M1):** do HOM-204 em diante, o `config.ini` da pasta de dados do
Storio-Archiver aponta para **a aba de teste** (`Page = ...`), com uma ou duas pastas pequenas. A gravação
real grava em fita e atualiza a planilha de verdade; o «Adicionar selecionadas na planilha» também
escreve de verdade.

**Antes de começar:** a pasta de dados já tem o `config.ini` e a chave Google do HOM-101. Ligue o modo
debug para ver o botão «Simular gravação» e o Monitor P5: em `[General]`, `debug = true` (ou pela página
Configurações, HOM-210).

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-201 | Abra o app (como no HOM-001). | Abre a janela já na página **Gravação**, com o menu à esquerda (Gravação, Varredura, Monitor P5, Log, Configurações, Ajuda). O bloco "Configuração carregada" mostra o IP do P5, o volume, a página da planilha e o ID **mascarado** (só o começo). O console mostra as linhas desde a abertura. |
| HOM-202 | Clique em «Simular gravação». | O anel e os passos andam sozinhos, sem recarregar a página, e os quatro números (progresso geral, tamanho / arquivos, velocidade, tempo restante) mudam como no Bufalos. No fim aparece a faixa «Processo concluído» com os itens arquivados e os erros. Nenhuma célula da aba de teste muda e nada vai para o P5. Clique em «Dispensar»: a faixa some. |
| HOM-203 | Clique em «Simular gravação» de novo e, logo depois, em «Parar». | Aparece «Parando no próximo ponto seguro...» (ou «Vai parar depois deste item.» se um item já estava gravando). Em poucos segundos surge a faixa «Gravação parada». Nada reinicia sozinho. |
| HOM-204 | Marque «Agendador ativo», ponha em De/Até uma janela que **não** inclua a hora atual e clique em «Salvar horário». Clique em «Simular gravação». | O console mostra a linha `[CONFIG]` do Bufalos e o `config.ini` passa a ter o horário novo. A etiqueta de fase mostra «Espera do agendador» e o texto do Bufalos «Fora da janela de gravação (...)». Clique em «Parar»: termina em «Gravação parada». Desmarque «Agendador ativo» no fim. |
| HOM-205 | Marque e desmarque «Processar Logado». | O console mostra a mesma linha `[CONFIG]` do Bufalos a cada troca, e o `config.ini` muda na hora. |
| HOM-206 | Na aba de teste, deixe uma linha `Processar` com uma pasta pequena. Clique em «Iniciar gravação real». | Aparece a confirmação «Deseja prosseguir com a gravação LIVE?». Confirme. A gravação segue como no HOM-105, agora na tela; a linha termina `Concluido` com o job do P5. Se a planilha estiver em somente leitura (CSV público), aparece o aviso vermelho e a confirmação traz o aviso a mais e o botão «Iniciar mesmo assim». Sem JavaScript, a página de confirmação pede também a caixa «Entendi: a planilha não vai ser atualizada». |
| HOM-207 | Abra **Varredura**. Cole (botão «Colar» ou Ctrl+V) duas ou três pastas de projetos e clique em «Escanear e comparar». | A barra de progresso anda e a tabela de 9 colunas aparece com o resumo. Compare com a varredura do Bufalos para as mesmas pastas: mesmas linhas, mesmos status. Clique num título de coluna: ordena e mostra a seta. |
| HOM-208 | Clique em «Selecionar não cadastradas», depois em uma linha (marca e desmarca), e em «Exportar CSV» e «Copiar como tabela». | O contador «Selecionadas: X / Y» acompanha. O CSV baixado abre no Excel com acentos certos e 10 colunas. A tabela copiada cola no Excel em colunas. O console mostra a linha `[VARREDURA] ... exportadas para CSV`. |
| HOM-209 | Com uma pasta de teste selecionada (que **não** esteja na aba de teste), clique em «Adicionar selecionadas na planilha» e confirme. | Aparece «AutoLogagem concluída» e a linha passa a `AutoLogagem`. Na aba de teste, a pasta entrou com o status `AutoLogagem`, a data de hoje e o tamanho. Apague a linha depois. |
| HOM-210 | Em **Configurações**, ligue e desligue o «Modo debug». Com ele ligado, abra **Monitor P5** e rode uma simulação em outra aba. | Sem debug, o Monitor P5 e «Simular gravação» somem. Com debug, o Monitor mostra a ação, o job, os últimos comandos (a senha do `awsock` aparece mascarada), a resposta e o histórico, atualizando a cada segundo. «Copiar comandos Tcl» copia o texto. |
| HOM-211 | Abra **Log**. Filtre por nível, busque uma palavra, troque de página e clique em «Exportar para suporte». | O histórico do `ingest.log` aparece paginado, das linhas mais novas para as mais antigas. Baixa um `.zip`: dentro há os logs, **sem** `config.ini`, sem a chave Google e sem senha (procure a senha do P5 nos arquivos: não pode aparecer). |
| HOM-212 | Em **Configurações**, bloco Rede: crie uma senha (8 caracteres ou mais), marque «Permitir acesso pela rede» e salve. Feche e abra o app. | «Senha criada.» Depois de reabrir, o bloco Rede mostra «Ligado, somente acompanhar» e o endereço para a outra máquina. Aparece o aviso de que, sem HTTPS, a senha trafega sem criptografia. |
| HOM-213 | De outro computador da mesma rede, abra o endereço mostrado e entre com a senha. | Vê a Gravação e a Varredura ao vivo, com a etiqueta «Somente acompanhar» e **sem** botões de ação. Configurações mostra os valores, sem formulários e sem caminhos de pasta. No topo, a faixa de conexão sem criptografia. |
| HOM-214 | Na máquina do app, marque «Permitir controle pela rede» e reabra. Na outra máquina, entre de novo e clique em «Simular gravação». | A simulação roda e aparece também na janela local. Na outra máquina continuam **sem** acesso: senha, rede, HTTPS, modo debug, níveis de log, abrir pasta, importar, exportar para suporte e encerrar. |
| HOM-215 | Marque «Usar HTTPS na rede» e reabra o app. Na outra máquina, abra `https://IP-DO-COMPUTADOR:<porta + 1>` (o endereço que Configurações mostra). | O navegador avisa que o certificado não é confiável: confira que a impressão digital (SHA-256) que ele mostra é a mesma de Configurações e aceite. A entrada funciona por HTTPS; o endereço `http://` antigo não responde mais pela rede. A janela local continua normal. |
| HOM-216 | Na janela, durante uma simulação (HOM-202), tente fechar a janela. | Em vez de fechar, aparece «Encerrar o Storio-Archiver?» com o aviso de gravação em andamento. «Cancelar» volta; «Encerrar» fecha o app. Sem gravação, a janela fecha na hora. A última linha do `ingest.log` diz "Storio-Archiver encerrado". |
| HOM-217 | Feche o app, renomeie o `config.ini` da pasta de dados (por exemplo `config.ini.bak`) e abra o app. Em **Configurações**, use «Importar do Bufalos» com a pasta do Bufalos (ou o caminho do `config.ini` dele). | Sem `config.ini`, a Gravação avisa «Configuração não encontrada» e os botões de início não iniciam nada. A importação copia o `config.ini` e a chave Google que ele cita, sem sobrescrever nada, e pede para fechar e abrir o app. Depois de reabrir, tudo volta como antes. Apague o `config.ini.bak` só no fim. |
| HOM-218 | Ligue o agendador com uma janela que inclua a hora atual, na aba de teste com uma linha `Processar` de pasta pequena. Feche e abra o app. | Sem clicar em nada, a gravação real começa sozinha (como no Bufalos) e o console mostra a mensagem `[AGENDADOR 24/7] O agendador está ATIVO...`. Clique em «Parar»: termina em «Gravação parada» e **não** reinicia sozinho até a próxima abertura. Desligue o agendador no fim. |
| HOM-219 | **Só no Mac:** repita HOM-202, HOM-207 e HOM-216 no Mac. | Igual ao Windows. O «Exportar CSV» abre o "salvar como" do sistema. |

Se uma página parar de atualizar sozinha, aparece a faixa «Desconectado do servidor, tentando de
novo…»; sem JavaScript, o link «Atualizar» de cada página faz o mesmo papel. Me avise em qualquer um
dos dois casos.

## M3 — interface final (cerca de 45 minutos)

O M3 traz o desenho final: o bento com a marca Storio, de 800×600 a 8K e ultrawide, todos os estados
desenhados, o inglês completo e o uso pelo teclado. **Nada do que o M2 fazia muda de comportamento**:
aqui o que conta é **ver bem, em qualquer tamanho e nos dois idiomas**. **O Bufalos continua em
produção.** A regra de segurança e a preparação são as do M2 (aba de teste, modo debug ligado).

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-301 | Abra o app e arraste a borda da janela até o menor tamanho que ela deixa. Depois maximize. | A janela não fica menor que 800×600. No menor tamanho, o menu vira um trilho de ícones à esquerda e, na Gravação, «Simular gravação», «Iniciar gravação real» e «Parar» aparecem sem rolar. Em nenhum tamanho aparece barra de rolagem para os lados, e nenhum texto fica cortado ou por cima de outro. Maximizada, os blocos se espalham em colunas, sem esticar até as bordas. |
| HOM-302 | Se houver, leve a janela para um monitor 4K, ultrawide (21:9 ou 32:9) ou 8K e maximize. Teste também com o zoom do Windows em 150 % e 200 %. | Em 4K/8K a letra continua confortável (não fica minúscula) e os blocos têm largura máxima. No ultrawide, o console da Gravação vira uma coluna à direita, com a altura da tela. Com o zoom do sistema, tudo cresce junto, sem rolagem para os lados. Se não houver esses monitores, diga só "não testado". |
| HOM-303 | Rode uma simulação (como no HOM-202) e olhe o bloco "Item atual" do começo ao fim. Depois provoque um erro (por exemplo, P5 desligado ou IP errado na aba de teste) e simule de novo. | O anel, os passos e a etiqueta de fase mudam a cada etapa (Preparando, Escaneando, Gravando, Concluído), com cor e texto. No fim aparece a faixa verde «Processo concluído». No erro, o passo que falhou fica vermelho com o ícone de erro e a faixa vermelha explica o que houve. Nenhum ícone aparece torto ou como um disco cheio. |
| HOM-304 | Em **Configurações**, troque o idioma para «English». Percorra todas as páginas e rode uma simulação. | Menu, botões, títulos, avisos e **os textos de estado** (o "Waiting for the process to start...", as fases, a faixa de resultado, o "Watching job …") aparecem em inglês, sem nenhuma frase em português. Na página **Log**, cada linha mostra a descrição em inglês do código. Volte para «Português»: tudo volta para português, sem precisar fechar o app. |
| HOM-305 | Na **Varredura**, escaneie umas 10 pastas. Diminua a janela aos poucos até o mínimo. | As colunas menos importantes somem primeiro, e o que sumiu aparece em «Detalhes» de cada linha. A cor da linha (verde, amarelo, vermelho) continua, junto com o texto do status. A coluna de seleção tem a mesma cor da linha. |
| HOM-306 | Só com o teclado (sem mouse): use Tab e Shift+Tab em cada página. Aperte `?`. Na Varredura, entre na tabela e use as setas, Espaço e Enter. | O foco aparece sempre, com um contorno bem visível, e segue a ordem de leitura. `?` abre «Atalhos de teclado»; `g` e depois `v` vai para a Varredura; `Esc` fecha o diálogo. Na tabela, as setas mudam de linha, Espaço marca ou desmarca, e depois de marcar o foco volta para a mesma linha. Desmarque «Atalhos de uma tecla ligados» no diálogo: `?` e `g v` deixam de funcionar até você marcar de novo. |
| HOM-307 | Nos campos De e Até do agendador, digite `9`, saia do campo; digite `21h30`; use as setas para cima e para baixo; digite `25:00`. | `9` vira `09:00` ao sair; `21h30` vira `21:30`; as setas mudam a hora ou o minuto sem salvar sozinhas; `25:00` fica marcado em vermelho com a dica «Use HH:MM, de 00:00 a 23:59.» e não é salvo. |
| HOM-308 | Com o Narrador do Windows (Ctrl+Win+Enter) ou o VoiceOver do Mac (Cmd+F5) ligado, abra a Gravação e rode uma simulação. | O leitor anuncia o nome da página, os botões pelo nome e a mudança de fase («Gravando», «Concluído») sem ler cada número que muda. Os ícones sozinhos têm nome. Desligue o leitor no fim. |
| HOM-309 | Em **Log**, clique em «Pausar» durante uma simulação e depois em «Continuar». Mude o nível do log da tela («Tela») para INFO com a duração «15 minutos». | Pausado, as linhas novas não aparecem e o contador «{n} linhas novas» sobe; «Continuar» mostra todas, na ordem. O nível mostra «Volta para DEBUG às HH:MM» (DEBUG é o padrão da tela) e, depois do prazo, volta sozinho (o `ingest.log` registra `SVC-CONFIG-LOG-REVERT`). |
| HOM-310 | Com o modo debug ligado, na Gravação, clique em «Simular gravando na planilha». | Aparece o aviso de que a simulação escreve Processando, o job 99999 e Concluido de verdade na planilha, e é preciso confirmar. Com JavaScript, a confirmação é o diálogo com esse aviso; sem JavaScript, é a página com a caixa obrigatória «Entendi: a planilha vai ser alterada». Use só a aba de teste e confira as células depois. Desligue o debug: o botão some. |
| HOM-311 | Com o app aberto, abra o app de novo (o mesmo atalho). | Em vez de abrir outro, a janela que já estava aberta aparece. O `ingest.log` da que estava aberta registra `APP-INSTANCE-BUSY`. |
| HOM-312 | De um **celular** na mesma rede (com o acesso pela rede ligado, HOM-212), abra o endereço de Configurações e entre com a senha. Teste de pé e deitado. | O menu vira uma gaveta (botão no topo), a Gravação mostra os blocos um embaixo do outro e a tabela da Varredura vira uma lista de cartões. Não há rolagem para os lados, os botões são fáceis de tocar e o texto não precisa de zoom. Com «Somente acompanhar», não aparece nenhum botão de ação. |
| HOM-313 | Desligue o JavaScript no navegador da outra máquina (ou use um navegador sem ele) e repita HOM-207 e HOM-208. | Tudo funciona por formulário: escanear, marcar linha, os seletores, ordenar e exportar. Cada ação recarrega a página e volta para a mesma página da tabela. |
| HOM-314 | Com a simulação rodando na outra máquina, desligue o Wi-Fi dela por uns 40 segundos e ligue de novo. | Aparece a faixa «Desconectado do servidor, tentando de novo…» e, depois de 30 s, a faixa muda para «Sem conexão com o Storio-Archiver…», com o botão «Tentar agora». Os dados ficam marcados «Desatualizado». Quando a rede volta, tudo se atualiza sozinho e a faixa some. |

Se algo estiver feio, cortado ou ilegível, mande uma foto da tela com o tamanho da janela (ou o modelo
do monitor ou do celular) e o idioma. Essa foto vale mais que a descrição.

## 3.0.0-rc.6 — agendador que programa a gravação (cerca de 20 minutos)

Na rc.6, **ligar o agendador programa a gravação** (com confirmação) e o bloco Agendador diz o que vai
acontecer e quando. Use a **aba de teste**, com uma ou duas pastas pequenas em `Processar`. Quem grava é
a gravação real: confira no P5 depois de cada passo que grava.

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-601 | Com o agendador desligado e nada rodando, marque «Agendador ativo», deixe De `21:00` e Até `06:00` (ou use o atalho «Noite 21:00–06:00») e clique em «Salvar». | Aparece «Programar a gravação real?», com a janela 21:00 a 06:00. Clique em «Programar gravação»: a frase do bloco vira «Programado: começa hoje às 21:00 (em …)», a linha do tempo pinta das 21:00 às 06:00 (dois pedaços) e a barra lateral mostra «Programado para 21:00». O `ingest.log` registra `SVC-SCHED-ARM` com a origem e a hora. Repita escolhendo «Só salvar, sem programar»: a frase fica «Ligado, mas nada programado: clique em Programar gravação» (`SVC-SCHED-SAVE-ONLY`). |
| HOM-602 | Com a gravação programada (HOM-601), mude De para daqui a 2 minutos (por exemplo, `14:32` se agora são 14:30) e Até para uma hora depois. Clique em «Salvar» e espere. | O horário é salvo sem perguntar nada (já há gravação programada). A frase mostra «Programado: começa hoje às 14:32 (em 2 min)» e, na hora, vira «Gravando no horário, até …»: a fila da aba de teste é gravada, com o job no P5 e a linha `Concluido` na planilha. |
| HOM-603 | Programe de novo para mais tarde (HOM-601) e, durante a espera, clique no botão vermelho, que agora se chama «Cancelar programação». | A mensagem diz «Programação cancelada. O app não vai gravar até você programar de novo.» e a frase volta para «Ligado, mas nada programado». Nada é enviado ao P5 (`SVC-SCHED-CANCEL` no log). |
| HOM-604 | Programe de novo para mais tarde, desmarque «Agendador ativo» e clique em «Salvar». | Aparece «Desligar o agendador?» com «Cancelar a programação», «Desligar e gravar agora» e «Voltar». «Voltar» não muda nada. «Cancelar a programação» desliga o agendador sem gravar (`SVC-SCHED-CANCEL`). Repita e escolha «Desligar e gravar agora»: a gravação real começa na hora (`SVC-SCHED-RUN-NOW`). Com a planilha em somente leitura, essa escolha pede o aviso extra. Sem JavaScript (HOM-313), a mesma pergunta aparece como uma página. |
| HOM-605 | Pela rede, entre com «Somente acompanhar». | O bloco Agendador mostra a frase e a linha do tempo, sem caixa, campos nem botões. |

## 3.0.0-rc.7 e rc.8 — aviso de fita ou drive (cerca de 10 minutos, quando o P5 pedir fita)

Faça quando houver um job esperando fita, ou provoque: deixe no drive uma fita que o pool não aceita
para gravar e envie uma pasta pequena da aba de teste.

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-701 | Com o job esperando fita no P5 («Volumes required» no relatório do job), olhe a Gravação. | O bloco Item atual mostra o cartão amarelo «P5 aguardando fita». A frase diz o pool, o drive, a fita que está no drive e há quantos minutos. Velocidade «Parado: sem fita» e tempo restante «Aguardando fita do pool …». O `ingest.log` tem `P5-MON-TAPE-WAIT` (WARNING) no começo e a cada 10 minutos. |
| HOM-702 | Coloque a fita certa no drive (ou resolva no P5). | O job volta a gravar, o cartão some, a velocidade e o tempo restante voltam, e o log registra `P5-MON-TAPE-OK` com os minutos de espera. |
| HOM-704 | Com o job parado e o P5 dizendo «Cannot obtain stream» (drive em uso por outro trabalho). | O cartão diz «P5 aguardando drive livre», a velocidade «Parado: drive ocupado» e o log tem `P5-MON-DRIVE-BUSY`. O cartão não some nas checagens do drive («taking inventory») a cada 5 minutos. |
| HOM-705 | Deixe o app conectado por mais de uma hora com o job parado. | Se o servidor fechar a conexão SSH, o log mostra `LOG-SSH-IDLE` em WARNING (não mais ERROR) e a consulta seguinte reconecta sozinha. |
| HOM-703 | Deixe o app aberto mais de 10 minutos e procure `APP-ALIVE` no `ingest.log`. | `memoria_mb=` traz um número, não `?`. |

## M4 — fechamento (cerca de 30 minutos, mais uma noite em paralelo)

O M4 fecha a versão **3.0.0-rc.1**: o ícone, a Ajuda com o manual, as Novidades e a troca do Bufalos em
produção. A 3.0.0 final só sai depois que todos os passos do M0 ao M4 passarem no P5 e na planilha de
verdade. Baixe os executáveis da execução mais recente (aba *Actions* → *Executáveis* → *Artifacts*).

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-401 | **Windows:** olhe `Storio-Archiver.exe` no Explorador de Arquivos, abra o app e olhe a barra de tarefas. Crie um atalho na área de trabalho. | O arquivo, a barra de tarefas, o Alt+Tab e o atalho mostram o ícone do Storio (o símbolo verde-água sobre fundo azul-escuro), nítido em ícones pequenos e grandes. Nenhum mostra o ícone genérico do Python ou do Windows. |
| HOM-402 | **Mac:** olhe `Storio-Archiver.app` no Finder (em lista e em ícones grandes), abra o app e olhe o Dock e o Cmd+Tab. | O Finder, o Dock e o Cmd+Tab mostram o ícone do Storio, com a margem dos ícones do Mac. Nenhum mostra o ícone genérico. |
| HOM-403 | Abra **Ajuda** no executável (Windows e Mac), em português. Clique em três itens do «Sumário» e em dois links de dentro do manual. | O bloco «Manual de uso» mostra o manual inteiro, com as imagens. Os links levam para o lugar certo na própria página. Não aparece «Manual não encontrado». |
| HOM-404 | Troque o idioma para «English» no pé do menu e abra **Help** de novo. | O bloco «User guide» mostra o guia em inglês, com as imagens em inglês. Volte para «Português»: o manual volta para português. |
| HOM-405 | Na Ajuda, abra o bloco «Novidades». | A versão em uso (3.0.0-rc.1) vem aberta, com a etiqueta «Versão em uso». As outras versões abrem com um clique. |
| HOM-406 | No terminal: `storio-archiver-cli --version` e `storio-archiver-cli --selftest`. | Mostra `Storio-Archiver 3.0.0rc1` e depois `autoteste: ok (Storio-Archiver 3.0.0rc1)`. |

### Virada para produção

Faça a virada só depois que o M0 ao M3 e o HOM-401 ao HOM-406 passarem. Escolha um dia com pouco
material na fila. **Não rode o Storio-Archiver e o Bufalos na mesma aba ao mesmo tempo**: os dois pegariam
as mesmas linhas e gravariam a mesma pasta duas vezes.

| Nº | O que fazer | Deve acontecer |
|---|---|---|
| HOM-410 | **Uma noite em paralelo.** Deixe o Bufalos em produção, na aba de produção, como sempre. No computador do Storio-Archiver, aponte `Page` para a **aba de teste**, com duas ou três pastas pequenas em `Processar`, ligue o agendador com a janela da noite e deixe o app aberto. | De manhã, as linhas da aba de teste estão `Concluido` com o Job ID, e os jobs existem no P5. O Bufalos fez a noite dele normalmente na aba de produção. |
| HOM-411 | **Compare os logs.** Pegue o `ingest.log` do Bufalos e o `ingest.log` do Storio-Archiver da mesma noite. Compare as linhas `[INFO]`, `[SUCCESS]` e `[ERROR]` de cada item: mesma sequência de passos, mesmos tamanhos, mesmo tipo de resultado. Mande os dois arquivos (e o `logs/p5-transcricao.log`) para conferência. | As sequências batem, item por item. As diferenças esperadas são as do HOM-103 (cabeçalho, `[DEV: ...]`, senhas mascaradas) e as linhas a mais de DEBUG. Ainda não há um script de comparação: a conferência é feita à mão, como no HOM-109. |
| HOM-412 | **Troque a aba.** Feche o Bufalos (e tire ele da inicialização do Windows, se estiver lá). No Storio-Archiver, feche o app, troque `Page` no `config.ini` para a **aba de produção** e abra de novo. | «Configuração carregada» mostra a aba de produção. Com o agendador ligado, o app espera a janela e grava a fila de produção naquela noite. |
| HOM-413 | **Desligue o Bufalos.** Depois da primeira noite boa em produção, guarde a pasta do Bufalos como está (não apague) e não abra mais o programa. | Na manhã seguinte, as linhas da fila de produção estão `Concluido` com o Job ID, e os jobs existem no P5. |
| HOM-414 | **Como voltar atrás**, se algo der errado: feche o Storio-Archiver e desligue o agendador dele (desmarque «Agendador ativo», clique em «Salvar» e escolha «Cancelar a programação» antes de fechar). Confira na planilha as linhas que ficaram em `Processando`: confira o job no P5 e corrija o status à mão. Abra o Bufalos de novo, com o mesmo `config.ini` de antes. | O Bufalos volta a gravar a fila de produção como antes. O `config.ini` serve para os dois, e o Storio-Archiver não muda nada na pasta do Bufalos. Mande o `.zip` de «Exportar para suporte» do Storio-Archiver para entendermos o que houve. |

Quando o HOM-413 passar, a versão 3.0.0 final pode ser cortada.
