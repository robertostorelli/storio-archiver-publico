# Manual de uso do Storio-Archiver

Este manual vale para o Storio-Archiver 3.0.0, a partir da 3.0.0-rc.1. Ele é para quem opera o app no dia
a dia: quem grava as pastas em fita, confere a fila e acompanha o resultado. Você não precisa saber
programar.

As imagens deste manual foram tiradas de um Storio-Archiver de teste, sem P5 e sem planilha de verdade.
Os nomes de pasta, o IP e a pasta de dados são exemplos.

## Sumário

1. [O que é o Storio-Archiver](#1-o-que-é-o-storio-archiver)
2. [Instalação no Windows e no Mac](#2-instalação-no-windows-e-no-mac)
3. [Primeira abertura e configuração](#3-primeira-abertura-e-configuração)
4. [A tela](#4-a-tela)
5. [Gravação](#5-gravação)
6. [Varredura](#6-varredura)
7. [Monitor P5](#7-monitor-p5)
8. [Log](#8-log)
9. [Configurações e Ajuda](#9-configurações-e-ajuda)
10. [Acesso pela rede](#10-acesso-pela-rede)
11. [Linha de comando](#11-linha-de-comando)
12. [Encerrar e instância única](#12-encerrar-e-instância-única)
13. [Problemas comuns](#13-problemas-comuns)
14. [Glossário](#14-glossário)

---

## 1. O que é o Storio-Archiver

O Storio-Archiver grava pastas em fita LTO pelo Archiware P5. Ele usa uma planilha do Google como fila:

1. Alguém marca uma pasta na planilha com o status `Processar`.
2. O Storio-Archiver lê a planilha, confere a pasta no disco e pede ao P5 para gravar.
3. Ele acompanha o job do P5 até o fim e escreve o resultado na planilha (`Concluido`, `Erro` e outros).

Ele também compara pastas com o catálogo do P5 e com a planilha (a **Varredura**), para você saber o
que já foi para a fita e o que falta.

### O que mudou em relação ao Bufalos Archiver

O Storio-Archiver é o novo nome e a nova versão do Bufalos Archiver. A conversa com o P5, a leitura da
planilha, a varredura e o agendador funcionam **do mesmo jeito**. O mesmo `config.ini` serve para os dois.

O que muda para você:

- A tela é nova, com a marca Storio. Ela abre em janela própria e também no navegador, inclusive de
  outro computador ou do celular, com senha.
- Tudo existe em português e em inglês.
- O botão «Parar» para a gravação com segurança. O Bufalos não tinha esse botão.
- O log ficou mais completo e tem uma página própria, com busca e um arquivo pronto para o suporte.
- Os três riscos conhecidos do Bufalos agora aparecem na tela, como avisos (veja a [seção 5](#avisos-da-gravação)
  e a [seção 6](#aviso-da-varredura-pend-01)).
- O app guarda os arquivos dele numa pasta de dados própria, e não mais ao lado do programa.
- Ele funciona no Windows e no Mac.

---

## 2. Instalação no Windows e no Mac

### Onde baixar

Os executáveis ficam na página **Releases** do GitHub do projeto, um `.zip` por sistema em cada
versão (as versões de teste ficam também em *Actions* > «Executáveis» > *Artifacts*, por 7 dias). Há
três pacotes:

| Pacote | Para qual computador |
|---|---|
| `Storio-Archiver-windows` | Windows 10 ou 11, 64 bits |
| `Storio-Archiver-mac-apple-silicon` | Mac com chip Apple (M1 em diante) |
| `Storio-Archiver-mac-intel` | Mac com processador Intel |

Baixe o pacote do seu computador e descompacte. Não é preciso instalar Python nem outro programa.

Cada pacote traz também o `config.ini.example` (modelo com todas as chaves) e o `LEIA-ME.txt`
(resumo do que é preciso para rodar). O `config.ini` verdadeiro e a chave `.json` do Google não vêm no
pacote, porque guardam senhas: importe do Bufalos ([seção 3](#3-primeira-abertura-e-configuração)) ou
coloque os dois ao lado do programa (modo portátil).

### Windows

1. Descompacte a pasta `Storio-Archiver` em um lugar fixo, por exemplo `C:\Storio-Archiver`.
2. Dentro dela há dois programas:
   - `Storio-Archiver.exe`: abre a janela. É o que você usa no dia a dia.
   - `storio-archiver-cli.exe`: o mesmo app para o terminal (veja a [seção 11](#11-linha-de-comando)).
3. Dê dois cliques em `Storio-Archiver.exe`.
   Antes, desbloqueie os arquivos baixados: clique com o botão direito no `.zip` > *Propriedades* >
   *Desbloquear*, ou rode `Get-ChildItem -Recurse | Unblock-File` no PowerShell dentro da pasta. Sem
   isso a janela própria não abre e o app abre no navegador.
4. **Aviso do SmartScreen.** Na primeira vez, o Windows pode mostrar «O Windows protegeu o computador».
   Clique em *Mais informações* e depois em *Executar assim mesmo*. Isso acontece porque o app ainda não
   tem assinatura digital.
5. **Firewall.** Se você ligar o acesso pela rede ([seção 10](#10-acesso-pela-rede)), o Windows pergunta
   se o app pode usar a rede. Permita em **rede privada**.
6. **WebView2.** A janela do app usa o *Microsoft Edge WebView2 Runtime*. Ele já vem no Windows 11 e no
   Windows 10 atualizado. Se a janela abrir em branco, veja a [seção 13](#13-problemas-comuns).

Para criar um atalho, clique com o botão direito em `Storio-Archiver.exe` e escolha *Enviar para* →
*Área de trabalho (criar atalho)*.

### Mac

1. Descompacte o pacote. Você recebe `Storio-Archiver.app`.
2. Arraste `Storio-Archiver.app` para a pasta *Aplicativos*.
3. **Gatekeeper.** Na primeira vez, **não** dê dois cliques. Clique com o botão direito (ou Control +
   clique) em `Storio-Archiver.app` e escolha *Abrir*. Na pergunta, clique em *Abrir* de novo. O Mac
   pede isso porque o app ainda não é assinado. Das próximas vezes, abra normalmente.
   - Se o Mac não oferecer *Abrir*, vá em *Ajustes do Sistema* → *Privacidade e Segurança* e clique em
     *Abrir Mesmo Assim*, na mensagem sobre o Storio-Archiver.
4. **Rede local.** No primeiro acesso ao P5 ou a um volume da rede, o Mac pergunta se o Storio-Archiver
   pode encontrar dispositivos na rede local. Clique em *Permitir*. Sem isso, o app não fala com o P5.
   Se você negou por engano, ligue de novo em *Ajustes do Sistema* → *Privacidade e Segurança* → *Rede
   Local*.
5. **Volumes.** O Mac também pode pedir permissão para ler volumes de rede ou externos. Permita: o app
   precisa ler as pastas que vai gravar.

O programa de terminal do Mac fica dentro do app:
`Storio-Archiver.app/Contents/MacOS/storio-archiver-cli`.

---

## 3. Primeira abertura e configuração

### Pasta de dados

O Storio-Archiver guarda tudo o que é dele numa **pasta de dados**: o `config.ini`, a chave do Google,
o `.env` e os logs.

| Sistema | Pasta de dados |
|---|---|
| Windows | `%APPDATA%\Storio-Archiver` (por exemplo `C:\Users\operador\AppData\Roaming\Storio-Archiver`) |
| Mac | `~/Library/Application Support/Storio-Archiver` |

Para ver a pasta em uso, abra **Configurações** → bloco «Este aparelho». O botão «Abrir pasta» abre a
pasta no Explorador de Arquivos ou no Finder.

O app escolhe a pasta de dados nesta ordem:

1. A opção `--data-dir PASTA` na linha de comando.
2. A variável de ambiente `STORIO_ARCHIVER_HOME`.
3. O **modo portátil**: se existir um `config.ini` ao lado do executável, aquela pasta vira a pasta de
   dados. No Windows, é a pasta onde está `Storio-Archiver.exe`. No Mac, é a pasta onde está
   `Storio-Archiver.app`. Use isso para levar o app e a configuração num pendrive, por exemplo.
4. A pasta do usuário, da tabela acima.

Abrir o app não grava nada no `config.ini`. O app só cria a pasta de dados e a pasta `logs`.

### Sem configuração

Na primeira abertura ainda não há `config.ini`. As páginas mostram o aviso «Configuração não
encontrada», e os botões de gravação não iniciam nada. Você tem dois caminhos.

**Caminho 1: importar do Bufalos.** É o mais fácil se o Bufalos já roda neste computador.

1. Abra **Configurações**.
2. No bloco «Importar do Bufalos», escreva a pasta do Bufalos Archiver ou o caminho do `config.ini`
   dele.
3. Clique em «Importar do Bufalos».
4. Feche e abra o Storio-Archiver.

A importação copia o `config.ini`, a chave do Google que ele cita e o `.env`, se houver. Ela **não
sobrescreve nada**: se a pasta de dados já tem um `config.ini`, aparece «Já existe um config.ini na pasta
de dados. Nada foi importado.». Espere a gravação e a varredura terminarem antes de importar. O bloco só
aparece enquanto não há `config.ini`.

**Caminho 2: copiar à mão.** Copie o `config.ini.example` do projeto para a pasta de dados com o nome
`config.ini`, troque os valores de exemplo e copie a chave do Google para a mesma pasta. Depois feche e
abra o app.

### Como o config.ini é lido

- O nome da seção (`[P5]`, `[Web]`...) não importa: a chave vale em qualquer seção. Se a mesma chave
  aparecer duas vezes, vale a última.
- Maiúsculas e minúsculas não fazem diferença no nome da chave (`ID` = `id`).
- Chave ausente usa o padrão.
- Chave presente e vazia: nas chaves herdadas do Bufalos, vale vazio (num sim ou não, vale "não"). Nas
  chaves novas do Storio-Archiver, vale o padrão.
- Sim ou não: as chaves herdadas do Bufalos aceitam `true`, `1` ou `yes`. As chaves novas e o
  `scheduler_enabled` aceitam também `on`. Qualquer outro texto vale "não".
- Um número inválido (por exemplo `ssh_port = abc`) usa o padrão, e o log registra um aviso.
- Para escrever `%` num valor, escreva `%%`.
- Comentário só em linha própria, começando com `#` ou `;`.
- O app lê o `config.ini` ao abrir. Se você editar o arquivo à mão, feche e abra o app. O que você muda
  pela tela é gravado na hora, trocando só a linha alterada (comentários e ordem ficam como estavam).

> O `config.ini` guarda senhas. Não envie esse arquivo por e-mail nem para o repositório. Para o suporte,
> use «Exportar para suporte» ([seção 8](#8-log)): ele leva a configuração com as senhas mascaradas.

### Chaves do config.ini

**P5 (servidor de fita).**

| Chave | O que faz | Padrão |
|---|---|---|
| `ip` | Endereço do servidor Archiware P5. | um IP herdado do Bufalos: preencha sempre |
| `user` | Usuário do P5. | `administrador` |
| `password` | Senha do P5. | vazio |
| `volume` | Caminho, no servidor P5, que corresponde à unidade de rede usada na planilha. O app troca a unidade (por exemplo `Y:`) por esse caminho ao falar com o P5. | um volume herdado do Bufalos: preencha sempre |
| `nsdchat_path` | Caminho do `nsdchat` neste computador, para falar com o P5 sem SSH. Vazio: o app procura sozinho. | vazio |
| `use_ssh` | `true`: fala com o P5 por SSH. `false`: usa o `nsdchat` deste computador. | `false` |
| `ssh_host` | Endereço do SSH. | o valor de `ip` |
| `ssh_port` | Porta do SSH. | `22` |
| `ssh_user` | Usuário do SSH. | o valor de `user` |
| `ssh_password` | Senha do SSH. | o valor de `password` |
| `ssh_key_path` | Chave privada do SSH (opcional). | vazio |
| `ssh_use_sudo` | Herdada do Bufalos. Hoje não muda nada (PEND-28). | `false` |
| `ssh_nsdchat_path` | Caminho do `nsdchat` no servidor. | `/usr/local/aw/bin/nsdchat` |
| `ssh_use_awsock` | `true`: entra no P5 com usuário e senha pelo `awsock`. | `true` |
| `p5_plan_id` | **Novo.** Número do plano de arquivamento do P5. | `10002` |
| `p5_client` | **Novo.** Nome do cliente do P5 usado na consulta ao catálogo. | `localhost` |
| `name` | Herdada do Bufalos. O app não usa. | vazio |

**Planilha do Google.**

| Chave | O que faz | Padrão |
|---|---|---|
| `ID` | ID da planilha: o trecho do endereço entre `/d/` e `/edit`. | vazio |
| `Page` | Nome da aba da planilha que serve de fila. | um nome herdado do Bufalos: preencha sempre |
| `json` | Arquivo da chave do Google (conta de serviço). Também valem os nomes `credentials_path`, `credentials` e `json_path`. Se houver mais de um, vale o primeiro preenchido nesta ordem: `credentials_path`, `credentials`, `json_path`, `json`. Caminho relativo vale a partir da pasta do `config.ini`. | vazio |
| `email`, `ingest_json` | Só informativos. O app não usa. | vazio |
| `processar_Logado` | `true`: a fila inclui também as linhas com status `Logado`. A tela muda esta chave. | `false` |

**Geral e agendador.**

| Chave | O que faz | Padrão |
|---|---|---|
| `debug` | Modo debug: mostra «Simular gravação», «Simular gravando na planilha» e o Monitor P5. | `false` |
| `scheduler_enabled` | Liga o agendador. **Atenção:** o padrão é ligado. Com ele ligado, o app inicia a gravação real sozinho ao abrir ([seção 5](#agendador)). | `true` |
| `scheduler_start` | Início da janela de gravação, em `HH:MM`. | `21:00` |
| `scheduler_end` | Fim da janela de gravação, em `HH:MM`. | `06:00` |

**Novas do Storio-Archiver** (o Bufalos ignora estas chaves).

| Chave | O que faz | Padrão |
|---|---|---|
| `web_port` | Porta do servidor local da tela. Se estiver ocupada, o app usa outra livre. | `8765` |
| `web_lan_access` | Permite que outros computadores da rede abram a tela, com senha. | `false` |
| `web_lan_allow_control` | Permite que quem entra pela rede também inicie, pare, varra e adicione na planilha. | `false` |
| `web_password_hash` | A senha do acesso pela rede, guardada embaralhada. Crie pela tela; não edite à mão. | vazio |
| `web_https` | Usa HTTPS no acesso pela rede, com certificado gerado neste computador. | `false` |
| `web_language` | Idioma padrão da tela: `pt-BR` ou `en-US`. | `pt-BR` |
| `web_ui_scale` | Tamanho da interface: `90`, `100`, `115`, `130` ou `150`. | `100` |
| `log_level_ingest` | Nível mínimo do `ingest.log`. | `DEBUG` |
| `log_level_jsonl` | Nível mínimo do `logs/storio-archiver.jsonl`. | `DEBUG` |
| `log_level_transcript` | Nível mínimo do `logs/p5-transcricao.log`. | `DEBUG` |
| `log_max_mb` | Tamanho máximo de cada arquivo de log, em MB (1 a 10240). | `10` |
| `log_backups` | Quantas cópias antigas de cada log guardar (0 a 1000). | `10` |
| `path_map_<letra>` | **Só no Mac.** Diz onde a unidade de rede da planilha está montada neste Mac. Exemplo: `path_map_y = /Volumes/EXEMPLO` faz `Y:\01_CLIENTE` virar `/Volumes/EXEMPLO/01_CLIENTE`. No Windows, é ignorada. | nenhuma |

Os níveis de log aceitos são, do mais detalhado ao mais grave: `TRACE`, `DEBUG`, `INFO`, `SUCCESS`,
`WARNING`, `ERROR` e `CRITICAL`.

> **No Mac, configure o `path_map`.** A planilha usa caminhos do Windows, como `Y:\01_CLIENTE\PROJETO`.
> O Mac não tem a unidade `Y:`. Sem `path_map_y`, o app não acha as pastas e a gravação falha na
> leitura local.

### Credencial do Google

O app escreve na planilha usando uma **conta de serviço** do Google:

1. Coloque o arquivo `.json` da conta de serviço na pasta de dados.
2. Escreva o nome dele na chave `json` do `config.ini` (por exemplo `json = credenciais-google.json`).
3. Na planilha, clique em *Compartilhar* e dê acesso de **Editor** ao e-mail da conta de serviço (o
   endereço que termina em `iam.gserviceaccount.com`, que está dentro do `.json`).

Se a conta de serviço falhar, o app tenta o login do Google pelo navegador (só na janela deste
computador, nunca pela rede). Se tudo falhar, ele lê a planilha pública em **somente leitura**: lê a fila
mas não consegue escrever nada. Isso é perigoso (veja o aviso [PEND-03](#avisos-da-gravação)).

### Arquivo .env e variáveis de ambiente

Você pode pôr um arquivo `.env` na pasta de dados. O app lê esse arquivo ao abrir, sem sobrescrever o
que já existe no ambiente do sistema. Só vale o `.env` da pasta de dados.

| Variável | Para que serve | Padrão |
|---|---|---|
| `GOOGLE_APPLICATION_CREDENTIALS` | Arquivo da chave do Google, quando o `config.ini` não diz qual é. | vazio |
| `LTO_WRITE_SPEED_MB` | Velocidade de gravação estimada (MB/s), usada no cálculo do tempo restante. | `120.0` |
| `LTO_FILE_OVERHEAD` | Folga por arquivo usada na mesma estimativa. | `0.05` |
| `NSDCHAT_PATH` | Caminho do `nsdchat` local, se o `config.ini` não disser. | vazio |
| `PYTHON_DOTENV_DISABLED` | `1` faz o app ignorar o `.env`. | vazio |
| `STORIO_ARCHIVER_HOME` | Escolhe a pasta de dados. Só funciona no ambiente do sistema, não no `.env` (o `.env` mora dentro da pasta de dados). | vazio |

---

## 4. A tela

![A página Gravação, com o menu à esquerda](img/gravacao.png)

### Menu

O menu fica à esquerda. No topo está a marca Storio, «Archiver» e a versão. Logo abaixo, a caixa
«Acesso» mostra:

- quem é você: «Este computador», «Rede, somente acompanhar» ou «Rede, com controle»;
- a bolinha de conexão: «Ao vivo» quando a tela recebe as novidades na hora;
- a situação do P5 (local ou SSH) e do agendador.

As páginas são: **Gravação**, **Varredura**, **Monitor P5** (só com o modo debug), **Log**,
**Configurações** e **Ajuda**. No pé do menu ficam «Mostrar os atalhos» e o idioma.

### Trilho e gaveta

O menu muda com a largura da janela:

- Janela larga: menu completo.
- Janela estreita (abaixo de cerca de 1100 px): o menu vira um **trilho** de ícones, na mesma ordem do
  menu completo. No pé do trilho, «PT» e «EN» trocam o idioma.
- Celular: o menu vira uma **gaveta**. Toque no botão do topo para abrir; toque fora ou aperte Esc para
  fechar.

![Janela em 800×600: o menu vira um trilho de ícones](img/gravacao-800x600.png)

![No celular, o menu abre como gaveta](img/menu-390x844.png)

A janela não fica menor que 800×600. Em monitores 4K, 8K e ultrawide, os blocos crescem e têm largura
máxima.

### Idioma

Há dois lugares para trocar o idioma:

- **Pé do menu** («Português · English»): troca só neste navegador ou nesta janela. A escolha fica
  guardada por um ano.
- **Configurações** → «Interface» → «Idioma» → «Salvar»: troca o idioma padrão do app (grava
  `web_language` no `config.ini`) e o deste navegador.

### Tamanho da interface

Em **Configurações** → «Interface» → «Tamanho da interface», escolha 90 %, 100 %, 115 %, 130 % ou 150 % e
clique em «Salvar». Vale só para quem usa o app neste computador. Pela rede, use o zoom do navegador
(Ctrl + e Ctrl −, ou Cmd + e Cmd − no Mac).

### Atalhos de teclado

Aperte `?` em qualquer página, ou clique em «Mostrar os atalhos» no menu.

![O diálogo «Atalhos de teclado»](img/atalhos.png)

| Tecla | O que faz |
|---|---|
| `?` | Mostrar os atalhos |
| `g` e depois `g` | Ir para a Gravação |
| `g` e depois `v` | Ir para a Varredura |
| `g` e depois `l` | Ir para o Log |
| `g` e depois `c` | Ir para as Configurações |
| `g` e depois `a` | Ir para a Ajuda |
| `g` e depois `m` | Ir para o Monitor P5 (só com o modo debug) |
| `/` | Ir para a busca (o campo de pastas da Varredura ou a busca do Log) |
| `Esc` | Fechar o diálogo ou a gaveta |
| `↑` `↓` `PageUp` `PageDown` | Mover entre as linhas da tabela |
| `Home` `End` | Primeira e última linha |
| `Espaço` `Enter` | Marcar ou desmarcar a linha |

Os atalhos de uma tecla não funcionam enquanto você digita num campo. Para desligar, desmarque «Atalhos
de uma tecla ligados» no diálogo. Os atalhos precisam de JavaScript.

### Faixas de aviso que podem aparecer no topo

| Faixa | O que quer dizer |
|---|---|
| «Desconectado do servidor, tentando de novo…» | A tela perdeu o contato com o app. Ela tenta de novo sozinha. |
| «Sem conexão com o Storio-Archiver…» | Passaram 30 s sem resposta. Os valores ficam marcados «Desatualizado». Use «Tentar agora» ou espere. |
| «Configuração não encontrada» | Não há `config.ini` na pasta de dados ([seção 3](#sem-configuração)). |
| «Parte desta página não pôde ser lida agora…» | Uma parte da tela não carregou. Os valores podem estar velhos; o detalhe fica no log. |

A tela também funciona sem JavaScript: cada ação recarrega a página, e o link «Atualizar» faz o papel
da atualização ao vivo.

---

## 5. Gravação

A Gravação é a página inicial. Ela grava as pastas da fila da planilha e mostra o andamento.

### A fila

O app processa as linhas da aba configurada (`Page`) cujo status é:

- `Processar`;
- `AutoLogagem` (linhas que a Varredura adicionou);
- `Logado`, só com «Processar Logado» marcado.

Maiúsculas e minúsculas não importam. Para cada item, o status na planilha passa por:

| Status | Quando |
|---|---|
| `Processando` | O item começou. |
| `Concluido` | O job terminou bem no P5. |
| `Concluido com Alerta` | O job terminou com aviso no P5. |
| `Erro` | Falhou a pasta, a fita, o envio ou o job. |
| `erro` (em minúsculas) | O caminho da linha está vazio ou não é válido. |
| `Estado não identificado` | O P5 não disse como o job terminou: ficou mais de 3 minutos sem dizer o estado, não respondeu à consulta final ou respondeu um código desconhecido. |

O Job ID do P5 vai para a coluna `Job ID`.

### Os botões

Os botões ficam no bloco «Ações» (veja a imagem da [seção 4](#4-a-tela)).

| Botão | O que faz | Quem vê |
|---|---|---|
| «Iniciar gravação real» | Grava em fita de verdade e atualiza a planilha. Pede confirmação. Com o agendador ligado, o nome muda (veja abaixo). | Quem tem controle |
| «Parar» | Pede a parada da gravação em andamento. Na espera do agendador, aparece como «Cancelar programação». | Quem tem controle |
| «Simular gravação» | Faz tudo sem gravar em fita e sem mudar a planilha. | Com o modo debug |
| «Simular gravando na planilha» | Simula a fita, mas escreve **de verdade** na planilha. Pede confirmação. | Com o modo debug, só neste computador |
| «Processar Logado» | Inclui as linhas `Logado` na fila. Vale na hora, até para a gravação em andamento. | Quem tem controle |
| «Encerrar» | Fecha o app ([seção 12](#12-encerrar-e-instância-única)). | Só na janela deste computador |

Ao clicar em qualquer botão de início, o app salva antes o horário que está nos campos «De» e «Até».

O botão principal muda de nome conforme o agendador:

| O botão diz | Quando |
|---|---|
| «Iniciar gravação real» | Agendador desligado: a gravação começa agora e percorre a fila uma vez. |
| «Programar gravação (começa às 21:00)» | Agendador ligado e fora do horário: o app espera a janela e grava sozinho. |
| «Iniciar gravação real (dentro do horário)» | Agendador ligado e já dentro do horário: a gravação começa agora e segue até o fim da janela. |

### Iniciar a gravação real

1. Confira na planilha se a fila está certa.
2. Clique em «Iniciar gravação real».
3. Leia a confirmação e clique em «Iniciar gravação real».

![A confirmação da gravação real](img/gravacao-confirmar-real.png)

Se a planilha estiver em somente leitura, a confirmação traz um aviso a mais e o botão vira «Iniciar
mesmo assim» ([PEND-03](#avisos-da-gravação)).

O app mantém o computador acordado enquanto grava.

### Simular

Com o modo debug ligado ([seção 9](#9-configurações-e-ajuda)), use «Simular gravação» para treinar ou conferir a
fila. A simulação lê a planilha e as pastas, mas não fala com o P5, não grava fita e não muda a
planilha. O job aparece como `99999` com a etiqueta «SIMULAÇÃO/DRYRUN (Seguro)».

«Simular gravando na planilha» escreve `Processando`, o job `99999` e `Concluido` **de verdade** na
planilha. **Use só com uma aba de teste** no `Page` do `config.ini`. Na aba de produção, as linhas
pareceriam gravadas sem estar.

![A confirmação da simulação que escreve na planilha](img/gravacao-confirmar-planilha.png)

### Item atual e passos

![Uma simulação em andamento](img/gravacao-simulando.png)

O bloco «Item atual» mostra o nome da pasta, a frase de estado e o anel com o percentual. A etiqueta do
canto diz a fase: «Ocioso», «Preparando», «Gravando», «Espera do agendador» e outras. Os passos de
cada item são:

1. **Conexão**: o app confere se o P5 responde.
2. **Planilha**: lê a fila.
3. **Leitura local**: conta os arquivos e o tamanho da pasta no disco.
4. **Fita**: confere fita e espaço no P5.
5. **Envio**: pede ao P5 para gravar e recebe o número do job.
6. **Gravando**: acompanha o job até o fim.
7. **Conclusão**: escreve o resultado na planilha.

Se um passo falhar, ele fica vermelho e a faixa final diz «Passo que falhou».

### Os números

| Número | O que mostra |
|---|---|
| «Progresso geral» | Itens feitos, total e percentual da execução. |
| «Tamanho / arquivos» | Tamanho e número de arquivos do item atual. |
| «Velocidade de gravação» | MB/s do job. Fora da janela do agendador mostra «Em Espera (Agendado)». |
| «Tempo restante» | Estimativa para o item atual. Em espera, mostra quando será a próxima checagem. |

### Resultado final

No fim aparece uma faixa no topo da página. Ela fica até alguém clicar em «Dispensar».

![A faixa «Processo concluído»](img/gravacao-resultado.png)

| Faixa | Quando |
|---|---|
| «Processo concluído» | A execução terminou. Mostra os itens arquivados e os erros. |
| «Sem pendências» | A fila estava vazia. |
| «Gravação parada» | Alguém clicou em «Parar». |
| «Erro crítico» | Um erro impediu o processo de seguir. |

### Parar

Clique em «Parar». O app **nunca** corta um job no meio:

- Se um item está gravando, aparece «Vai parar depois deste item.». O app acompanha o job até o fim,
  escreve o resultado na planilha e então para.
- Se o app está entre itens, aparece «Parando no próximo ponto seguro...». Ele para em poucos segundos.
- Se o app está esperando o horário do agendador, o botão se chama «Cancelar programação» e a mensagem
  diz «Programação cancelada. O app não vai gravar até você programar de novo.».

No fim aparece «Gravação parada». Nada recomeça sozinho até a próxima abertura do app. «Parar» não
cancela um job que já está no P5.

### Processar Logado

Marque «Processar Logado» para incluir na fila as linhas com status `Logado`. O app grava
`processar_Logado` no `config.ini` na hora, e o console mostra uma linha `[CONFIG]`.

### Agendador

O agendador limita a gravação a uma **janela de horário**, por exemplo das 21:00 às 06:00. Ligar o
agendador é só a regra; **quem grava é a gravação programada**. O bloco «Agendador» diz sempre qual é a
situação, numa frase no topo:

| A frase diz | O que quer dizer |
|---|---|
| «Desligado: a gravação só começa quando você clicar em Iniciar gravação real.» | Nada acontece sozinho. |
| «Ligado, mas nada programado: clique em Programar gravação.» | A caixa está ligada, mas **nada vai ser gravado**. Clique em «Programar gravação». |
| «Programado: começa hoje às 21:00 (em 5 h 12 min).» | Tudo certo: o app vai gravar sozinho na hora. Deixe o app aberto. |
| «Gravando no horário, até 06:00 (faltam 3 h).» | Dentro da janela, gravando a fila. |
| «No horário, até 06:00: fila vazia, o app confere a planilha de novo a cada 5 minutos.» | A fila acabou; o app vigia a planilha até o fim da janela. |
| «Parando: …» | Alguém pediu a parada. |

Abaixo da frase fica a **linha do tempo** de 24 horas: a parte pintada é a janela (em dois pedaços
quando passa da meia-noite) e o traço amarelo é a hora de agora. Ao lado, a duração, como «9 h, passa
da meia-noite».

![O bloco Agendador com a gravação programada](img/gravacao-agendador.png)

**Programar a gravação.**

1. Marque «Agendador ativo».
2. Escreva o início em «De» e o fim em «Até», no formato `HH:MM`, ou clique em «Noite 21:00–06:00» ou
   «Madrugada 00:00–06:00» para preencher os dois.
3. Clique em «Salvar». A caixa e o horário são gravados juntos no `config.ini`; nada é gravado antes
   disso.
4. Se não houver gravação rodando, o app pergunta «Programar a gravação real?» e mostra a janela. É uma
   gravação real no P5, por isso a confirmação é a mesma de «Iniciar gravação real» (com o aviso a mais
   se a planilha estiver em somente leitura).
   - «Programar gravação»: o app passa a esperar a janela e grava sozinho os itens da fila. A frase vira
     «Programado: começa …».
   - «Só salvar, sem programar»: o agendador fica ligado, mas nada é gravado. A frase avisa «Ligado, mas
     nada programado».

![A pergunta «Programar a gravação real?»](img/gravacao-agendador-programar.png)

Com uma gravação já programada, mudar o horário só salva: o app usa o horário novo na próxima conferida
(a cada 5 segundos).

**Desligar o agendador.** Desmarque «Agendador ativo» e clique em «Salvar». Se houver uma gravação
programada esperando a janela, o app pergunta «Desligar o agendador?»:

- «Cancelar a programação»: nada é gravado até você programar de novo.
- «Desligar e gravar agora»: a gravação real começa **na hora**, sem esperar a janela (era o que o
  Bufalos fazia sem perguntar). Pede o aviso a mais se a planilha estiver em somente leitura.
- «Voltar»: não muda nada.

Se um item já estiver gravando, desligar só salva: a fila segue sem esperar horário.

Sem JavaScript, as perguntas aparecem como uma página de confirmação com os mesmos botões.

Dicas dos campos de hora: `9` vira `09:00` quando você sai do campo; `21h30` vira `21:30`; as setas para
cima e para baixo mudam a hora ou o minuto; Enter salva. Um horário inválido, como `25:00`, fica vermelho
com a dica «Use HH:MM, de 00:00 a 23:59.» e não é salvo.

Como a janela funciona:

- **A janela pode cruzar a meia-noite.** De `21:00` até `06:00` quer dizer das 21h de hoje às 6h de
  amanhã. Com «De» igual a «Até», a janela vale o dia todo.
- O horário é conferido **antes de cada item**. Um item que começa às 05:55 vai até o fim, mesmo depois
  das 06:00; depois o app espera a próxima janela.
- Quando a fila acaba, o app não para: ele vigia a planilha dentro da janela e grava o que aparecer.
- Com o agendador desligado, o app percorre a fila uma vez e termina.
- Um horário inválido escrito à mão no `config.ini` faz o agendador liberar a gravação a qualquer hora
  (PEND-37). Salve o horário pela tela, que confere o formato.

**Início automático.** Se o agendador estiver ligado e houver `config.ini`, o app também programa a
gravação **sozinho** ao abrir, uma vez por abertura, sem confirmação, como o Bufalos fazia. O console
mostra `[AGENDADOR 24/7] O agendador está ATIVO...` e a página mostra «Esta gravação foi iniciada sozinha
pelo agendador, em modo real.». Se você cancelar, ele só volta se você programar de novo ou na próxima
abertura. Isso vale para a janela e para o `--server`, nunca para `--cli` nem `--scan`.

**Teste (modo debug).** Neste computador, com o modo debug, aparece no bloco a caixa «Ignorar o
agendador nesta simulação»: a próxima simulação roda fora da janela.

Pela rede, quem só acompanha vê a frase e a linha do tempo, sem caixa, campos nem botões.

### Console de log

O console mostra o que o app registra durante a execução, na hora. Use «Pausar» para ler com calma:
as linhas novas ficam guardadas e o contador mostra quantas chegaram. «Continuar» mostra todas, na ordem.

![O agendador, o console e a configuração carregada](img/gravacao-console.png)

Abaixo do console, o bloco «Configuração carregada» mostra o IP do P5, o volume, a conexão SSH, a aba e
o ID da planilha (mascarado: só o começo aparece).

### Avisos da Gravação

O app herdou do Bufalos alguns comportamentos arriscados. Eles foram mantidos, mas agora a tela avisa.

**Job ID deduzido (PEND-02).** Às vezes o P5 não devolve um número limpo depois do envio. O app então
procura um número na resposta e usa esse número como Job ID, como o Bufalos fazia. Esse número pode
estar errado. Quando isso acontece, aparece a faixa «Job ID deduzido», com uma linha por item. **Confira
esses jobs no P5 antes de confiar no resultado.**

**Planilha em somente leitura (PEND-03).** Se o app não consegue entrar no Google com a chave, ele lê a
planilha pública e não consegue escrever. Aparece a faixa vermelha «Planilha em somente leitura». A
gravação em fita acontece, mas a planilha não recebe `Processando`, o Job ID nem o status final. Com o
agendador ligado, **o mesmo item pode ser gravado de novo** a cada ciclo. O que fazer:

1. Clique em «Parar».
2. Confira a chave do Google e o compartilhamento da planilha ([seção 3](#credencial-do-google)).
3. Feche e abra o app.

O app só descobre esse modo depois da primeira leitura da planilha. A confirmação extra não aparece no
primeiro início da abertura nem no início automático.

---

## 6. Varredura

A Varredura compara pastas com o catálogo do P5 e com a planilha. Use antes de gravar, para saber o que
falta, e antes de apagar um original, para conferir se ele está em fita.

![A Varredura depois de escanear](img/varredura-resultado.png)

### Escanear

1. Em «Pastas para comparar», cole uma pasta base (por exemplo `Y:\01_CLIENTE`) ou caminhos de pastas,
   um por linha. Use Ctrl+V no campo ou o botão «Colar».
2. Escolha a caixa «Varrer subpastas de 1º nível»:
   - **marcada**: o app lista cada subpasta da pasta colada (cada subpasta é um projeto);
   - **desmarcada**: cada caminho colado já é a pasta do projeto.
3. Clique em «Escanear e comparar».

A barra «Progresso» anda e os quatro cartões mostram «Total», «Já arquivadas ou logadas», «Pendentes» e
«Na planilha». «Limpar» apaga o campo. Com o modo debug, «Ver comandos do P5» abre o Monitor P5.

Só roda uma varredura ou uma inclusão por vez. Enquanto ela roda, a tabela fica travada.

### A tabela

![A tabela «Resultado da comparação»](img/varredura-tabela.png)

| Coluna | O que mostra |
|---|---|
| «Sel.» | Se a linha está selecionada: `[✓]` marcada, `[ ]` desmarcada. Clique para marcar ou desmarcar. |
| «Pasta / Projeto» | Nome da pasta. |
| «Status no P5» | `Logado` (com as fitas, se houver), `Não Logado` ou `Erro P5: ...`. |
| «Status na Planilha» | O status da linha na planilha, ou `Não Cadastrado` se a pasta não está lá. |
| «Data Archive» | Data do arquivamento. |
| «Tam. Archive» | Tamanho no arquivo do P5. `(Planilha)` quer dizer que o número veio da planilha. |
| «Fita / Job» | Fitas ou Job ID. |
| «Tam. Origem» | Tamanho da pasta no disco. |
| «Caminho Completo (Windows)» | O caminho da pasta. |

A cor da linha ajuda a ler, e o texto do status sempre acompanha:

- **verde**: já arquivada ou logada;
- **amarela**: ainda não arquivada;
- **vermelha**: erro na consulta ao P5.

Clique no título de uma coluna para ordenar; clique de novo para inverter. As nove colunas só aparecem
em telas largas (cerca de 1800 px ou mais). Em telas menores, como um notebook de 1366 px, as colunas
menos importantes somem e aparecem em «Detalhes», embaixo do nome de cada pasta. No celular, a tabela
vira uma lista de cartões.

Com muitas pastas, a tabela se divide em páginas. Use «Anterior» e «Próxima», embaixo dela.

![A Varredura no celular](img/varredura-390x844.png)

Pelo teclado: entre na tabela com Tab, use as setas para mudar de linha e Espaço ou Enter para marcar.

### Seleção

Depois da varredura, as pastas que ainda não estão arquivadas já vêm marcadas, **inclusive as que já
estão na planilha** com `Processar`. O contador «Selecionadas: X / Y» acompanha. Os botões de seleção
trocam a seleção inteira:

| Botão | Fica marcado |
|---|---|
| «Selecionar não logadas no P5» | Só o que não está arquivado. |
| «Selecionar não cadastradas» | Só o que não está na planilha. |
| «Marcar todas» | Tudo. |
| «Desmarcar todas» | Nada. |

### Exportar e copiar

- «Exportar CSV» baixa a tabela num arquivo `.csv` que abre no Excel com os acentos certos.
- «Copiar como tabela» copia a tabela para colar no Excel ou na planilha, já em colunas. Aparece «Tabela
  copiada.».

### Adicionar na planilha

1. Selecione as pastas. Antes, use «Selecionar não cadastradas» para não repetir linhas que já estão na
   planilha.
2. Clique em «Adicionar selecionadas na planilha».
3. Confirme em «Adicionar».

![A confirmação da inclusão](img/varredura-confirmar-inclusao.png)

As pastas entram na planilha com o status `AutoLogagem`, a data de hoje e o tamanho. Elas passam a fazer
parte da fila da Gravação. No fim aparece «AutoLogagem concluída». O app **não confere** se a pasta já
está na planilha: se ela estiver, a linha fica duplicada.

### Aviso da Varredura (PEND-01)

A página mostra sempre este aviso: «"Logado" aqui quer dizer que o P5 devolveu um identificador para a
pasta. Isso não prova que ela está no catálogo.».

O app herdou do Bufalos esta regra: basta o P5 devolver um identificador para a pasta aparecer como
`Logado`. Ainda não foi provado, num P5 real, que isso só acontece com pastas arquivadas. As linhas
`Logado` sem fita e sem data ganham a etiqueta «sem fita nem data». **Antes de apagar qualquer
original, confira a pasta no próprio P5**, principalmente as marcadas «sem fita nem data».

---

## 7. Monitor P5

O Monitor P5 mostra a conversa com o Archiware P5. É uma ferramenta de diagnóstico: só aparece com o
modo debug ligado.

![O Monitor P5](img/monitor.png)

| Bloco | O que mostra |
|---|---|
| «Status do Archiware P5 em tempo real» | A ação atual, o servidor e o volume, a última atividade e o job ativo. Atualiza a cada segundo. |
| «Últimos comandos gerados (Tcl / nsdchat)» | Os últimos comandos enviados ao P5. «Copiar comandos Tcl» copia o texto. |
| «Última resposta do P5 (stdout)» | O que o P5 respondeu. |
| «Histórico recente de comandos» | Os comandos anteriores. |

As senhas aparecem mascaradas. Na simulação, nada é enviado ao P5, então os blocos de comando ficam
vazios. Para guardar a conversa inteira, use o arquivo `logs/p5-transcricao.log` ([seção 8](#8-log)).

---

## 8. Log

A página Log mostra o histórico do que o app registrou, com as linhas mais novas primeiro.

![A página Log](img/log.png)

### Filtro

1. Em «Arquivo», escolha o `ingest.log` ou uma cópia antiga dele.
2. Em «Nível», escolha um nível ou «Todos».
3. Em «Busca», escreva uma palavra (o atalho `/` leva até este campo).
4. Clique em «Filtrar».

Cada página tem 500 linhas. Use «Anterior» e «Próxima». O histórico só atualiza ao vivo na primeira
página do `ingest.log`, sem filtro; com filtro aparece «Ao vivo só sem filtro». «Pausar» e «Continuar»
funcionam como no console da Gravação. O nível `TRACE` só aparece com o modo debug.

### Nível do log

O bloco «Nível do log» muda quanto detalhe cada destino guarda. Use para investigar um problema e
depois volte ao normal.

1. Em «Destino», escolha «Arquivo ingest.log», «Arquivo JSONL», «Transcrição do P5» ou «Tela» (o
   console e o Log da tela).
2. Em «Nível», escolha o nível.
3. Em «Por quanto tempo», escolha «Até fechar o app», «15 minutos», «1 hora» ou «4 horas».
4. Marque «Guardar no config.ini» se quiser que o nível valha também nas próximas aberturas.
5. Clique em «Aplicar».

Com prazo, aparece «Volta para {nível} às {hora}» e o nível volta sozinho ao padrão daquele destino.
«Voltar ao padrão agora» desfaz na hora. Este bloco aparece também em Configurações.

### Os arquivos de log

Todos ficam na pasta de dados:

| Arquivo | O que guarda |
|---|---|
| `ingest.log` | O log principal, no mesmo formato de linha do Bufalos: `dd-mm-aaaa - hh-mm-ss -> [NÍVEL] mensagem \| [DEV: detalhes]`. |
| `logs/storio-archiver.jsonl` | Os mesmos eventos, um por linha, em JSON, com mais campos. Serve para o suporte. |
| `logs/p5-transcricao.log` | Cada lote de comandos enviado ao P5 e a resposta dele, com as senhas mascaradas. |
| `logs/falhas.log` | Só ganha conteúdo se o app cair por uma falha interna do sistema: a pilha de todas as threads no momento da queda. |

Se o app fechar sem passar por «Encerrar» (queda, fechamento forçado, falta de energia), a abertura
seguinte registra o aviso «A sessão anterior não terminou normalmente», com a hora do último registro e,
se houver, a falha do `falhas.log`. Enquanto o app está aberto, a cada 5 minutos ele grava «App ativo»
(threads e memória), o que mostra até quando ele estava funcionando. O «Exportar para suporte» leva o
`falhas.log` junto.

Quando um arquivo passa de `log_max_mb`, ele vira uma cópia numerada (`ingest.log.1` e assim por
diante) e o app começa outro. Ficam `log_backups` cópias.

### Copiar log inteiro

O botão «Copiar log inteiro» (na página Log e no topo do console da Gravação) copia o `ingest.log`
atual inteiro, já com as senhas mascaradas, para você colar onde precisar (Ctrl+V). Pela rede sem
HTTPS, ou se a cópia não for permitida, o app abre uma página com o log num campo: selecione tudo e
copie.

### Exportar para suporte

Clique em «Exportar para suporte» (só neste computador). O app baixa um arquivo
`storio-archiver-suporte-AAAAMMDD-HHMMSS.zip` com:

- os três logs e as cópias antigas, com as senhas mascaradas;
- `configuracao.txt`: a configuração em uso, com senhas e ID da planilha mascarados;
- `versao.txt`: a versão e o sistema.

O `.zip` **não** leva o `config.ini`, a chave do Google nem senha. É este arquivo que você manda para o
suporte.

---

## 9. Configurações e Ajuda

A página mostra a configuração em uso e o que dá para mudar pela tela. Quem entra pela rede vê os
valores, sem formulários e sem caminhos de pasta.

![A página Configurações](img/configuracoes.png)

| Bloco | O que tem |
|---|---|
| «Este aparelho» | Versão, modo (Janela, Servidor ou Linha de comando), pasta de dados, arquivo de configuração e pasta de logs. «Abrir pasta» abre a pasta de dados. A etiqueta diz «Configuração carregada» ou «Sem configuração». |
| «Importar do Bufalos» | Só aparece sem `config.ini` ([seção 3](#sem-configuração)). |
| «Interface» | «Idioma» e «Tamanho da interface», com «Salvar» ([seção 4](#4-a-tela)). |
| «Depuração» | «Modo debug», com «Salvar». Mostra «Simular gravação» e o Monitor P5. Vale na hora. |
| «Rede», «Senha» e «HTTPS» | O acesso pela rede ([seção 10](#10-acesso-pela-rede)). |
| «Nível do log» | O mesmo bloco da página Log ([seção 8](#nível-do-log)). |
| «Demais chaves» | IP do P5, volume, conexão SSH, aba e ID da planilha, horário do agendador e porta. Para mudar, edite o `config.ini` e abra o app de novo. |

![Os blocos Rede, Senha, HTTPS e Nível do log](img/configuracoes-rede.png)

Se o app não conseguir gravar no `config.ini` (arquivo só de leitura, por exemplo), aparece «Valeu agora,
mas não foi possível gravar no config.ini: vale só até fechar.».

### Ajuda

A página **Ajuda** traz, de dentro do app:

| Bloco | O que tem |
|---|---|
| «Sumário» | Links para cada parte da página e para cada seção do manual. |
| «Manual de uso» | Este manual, com as imagens, no idioma da tela. Em inglês, aparece o *user guide*. Se ele faltar, aparece o manual em português, com um aviso. |
| «Novidades» | O que mudou em cada versão. A versão em uso vem aberta, com a etiqueta «Versão em uso». As novidades estão escritas só em português. |
| «Este Storio-Archiver» | Versão, modo, acesso e pasta de dados. Neste computador, também o botão «Exportar para suporte» ([seção 8](#exportar-para-suporte)). |
| «Atalhos de teclado» | A mesma lista do diálogo de atalhos ([seção 4](#atalhos-de-teclado)). |

Se aparecer «Manual não encontrado», a instalação veio incompleta: baixe o Storio-Archiver de novo.

![A página Ajuda](img/ajuda.png)

---

## 10. Acesso pela rede

Com o acesso pela rede, outro computador ou um celular da mesma rede abre a tela do Storio-Archiver no
navegador. Por padrão, ele está desligado.

### Ligar

Faça tudo no computador onde o app está instalado:

1. Em **Configurações** → «Senha», escreva a senha em «Nova senha» e em «Repetir a senha» (8 caracteres
   ou mais) e clique em «Criar senha». Aparece «Senha criada.».
2. Em «Rede», marque «Permitir acesso pela rede» e clique em «Salvar».
3. Feche e abra o Storio-Archiver. Ligar ou desligar o acesso pela rede só vale na próxima abertura.
4. No Windows, permita o app no firewall em **rede privada**. No Mac, permita o acesso à rede local.
5. Em «Rede», «Endereço para a outra máquina» mostra o endereço, por exemplo `http://192.0.2.10:8765`.
6. No outro computador, abra esse endereço no navegador e entre com a senha.

![A página «Entrar», vista de outro computador](img/entrar-senha.png)

Sem senha criada, o app recusa ligar o acesso pela rede, e a página de entrada diz «A senha de acesso
ainda não foi criada».

![A página «Entrar» quando ainda não há senha](img/entrar.png)

Para trocar a senha, escreva a nova e clique em «Trocar senha». Quem estava conectado pela rede precisa
entrar de novo. «Remover senha» fecha a porta: sem senha, ninguém entra pela rede.

### Somente acompanhar e controle

O acesso pela rede nasce em **somente acompanhar**: a pessoa vê a Gravação, a Varredura, o Log, as
Configurações e a Ajuda ao vivo (e o Monitor P5, com o modo debug), mas não vê nenhum botão de ação. A caixa «Acesso» mostra «Rede, somente
acompanhar» e a etiqueta «Somente acompanhar».

![A Gravação vista pela rede, em somente acompanhar](img/gravacao-somente-acompanhar.png)

Para que a outra máquina também possa iniciar, parar, varrer e adicionar na planilha, marque
«Permitir controle pela rede» e clique em «Salvar». Isso vale na hora, sem abrir o app de novo: quem
já está conectado pela rede ganha (ou perde) os botões. Ligue o HTTPS antes disso.

Mesmo com controle, estas ações **só** funcionam no computador do app: senha, rede, HTTPS, modo debug,
nível do log, idioma padrão e tamanho, abrir a pasta, importar do Bufalos, exportar para suporte,
encerrar, «Simular gravando na planilha» e «Ignorar o agendador nesta simulação».

### HTTPS e o aviso do certificado

Sem HTTPS, a senha e o que aparece na tela trafegam sem criptografia. O app mostra a faixa «Conexão sem
criptografia» para quem entra pela rede.

1. Em «HTTPS», marque «Usar HTTPS na rede» e clique em «Salvar».
2. Feche e abra o app.
3. O endereço para a outra máquina passa a ser `https://`, na porta seguinte (por exemplo `8766`). O
   endereço `http://` deixa de responder pela rede. A janela deste computador continua igual.
4. Na outra máquina, o navegador avisa que o certificado não é confiável. Isso é esperado: o certificado
   foi criado pelo próprio app. Abra os detalhes do certificado no navegador e compare a impressão
   digital **SHA-256** com a que aparece em «Impressão digital do certificado (SHA-256)», em
   Configurações. Se forem iguais, aceite e continue.

Se as impressões digitais forem diferentes, não entre: o endereço pode não ser o do seu Storio-Archiver.

### Sessão

Pela rede, a sessão termina depois de 30 minutos parada ou 12 horas no total. Aí aparece «Sua sessão
expirou» e é só entrar de novo. Para sair antes, use «Sair», no pé do menu. Depois de várias senhas
erradas, a entrada pede para esperar alguns segundos.

### Celular

No celular, o menu vira gaveta, os blocos ficam um embaixo do outro e a tabela da Varredura vira uma
lista de cartões.

![A Gravação no celular](img/gravacao-390x844.png)

---

## 11. Linha de comando

O programa de terminal faz o mesmo que a tela, com os mesmos argumentos do Bufalos. Use para automação
ou para testes.

| Sistema | Como chamar |
|---|---|
| Windows | `storio-archiver-cli.exe`, dentro da pasta do app |
| Mac | `Storio-Archiver.app/Contents/MacOS/storio-archiver-cli` |

Nos exemplos abaixo aparece só `storio-archiver-cli`.

### Regra de segurança: a aba de teste

`--sheet` escreve de verdade na planilha, e `--live` grava em fita. Para testar, crie **uma aba de
teste** na planilha: copie o cabeçalho da aba de produção, ponha uma ou duas pastas pequenas e troque
`Page = ...` no `config.ini` para essa aba. Volte para a aba de produção só no fim.

### Modos e opções

| Opção | O que faz |
|---|---|
| (nenhuma) | Abre a janela. Sem a janela própria, abre no navegador. |
| `--cli` | Roda a gravação no terminal, sem tela. Sem outra opção, é **simulação**: não grava fita nem muda a planilha. |
| `--live` | Com `--cli`: gravação **real**. Grava em fita e atualiza a planilha. |
| `--dryrun` | Com `--cli`: simulação (o mesmo que não passar nada). Com `--scan`: a varredura usa regras de teste; serve só para testar o app. |
| `--sheet` | Com `--cli`: simula a fita, mas escreve **de verdade** na planilha (`Processando`, job `99999`, `Concluido`). Também aceita `-sheet` e `--dryrun-sheet`. Só na aba de teste. |
| `--ignore-schedule` | Com `--cli`: ignora o agendador e começa na hora. |
| `--scan CAMINHO` | Faz a varredura do caminho e mostra a tabela no terminal. Neste modo o app não consulta o catálogo do P5 de verdade, como no Bufalos (PEND-09): para a coluna do P5, use a Varredura da tela. |
| `--auto-add` | Com `--scan`: adiciona na planilha, com status `AutoLogagem`, as pastas não logadas. Cuidado: como o `--scan` não consulta o P5, pastas que já estão em fita também entram (PEND-09). |
| `--server` | Roda sem janela. A tela fica disponível pelo navegador. |
| `--port N` | Porta do servidor local (o padrão é `web_port`). |
| `--no-browser` | Não abre o navegador sozinho. |
| `--data-dir PASTA` | Usa outra pasta de dados ([seção 3](#pasta-de-dados)). |
| `--selftest` | Confere se o app sobe e responde, mostra `autoteste: ok` e sai. |
| `--version` | Mostra a versão e sai. |
| `-h`, `--help` | Mostra a ajuda das opções. |

Se você passar mais de um modo de `--cli`, vale nesta ordem: `--sheet`, depois `--live`, depois
simulação. `--scan` tem prioridade sobre `--cli`.

### Exemplos

Simular a fila agora, sem esperar o agendador:

```text
storio-archiver-cli --cli --ignore-schedule
```

Simular escrevendo na aba de teste:

```text
storio-archiver-cli --cli --sheet --ignore-schedule
```

Gravar de verdade, respeitando o agendador:

```text
storio-archiver-cli --cli --live
```

Comparar uma pasta base com a planilha (sem mudar nada):

```text
storio-archiver-cli --scan "Y:\01_CLIENTE"
```

Com `--auto-add` no fim, as pastas que não estão na planilha entram nela como `AutoLogagem`. Use só se
você já sabe que nenhuma delas está em fita.

Rodar sem janela, com a tela no navegador:

```text
storio-archiver-cli --server --no-browser
```

No `--server`, o terminal mostra o endereço com um código de entrada («Para entrar neste computador:
...»). Abra esse endereço neste computador para entrar sem senha. Para encerrar, aperte Ctrl+C.

### Parar no terminal

No `--cli`, aperte Ctrl+C **uma vez**: o app para no próximo ponto seguro, sem cortar o job em
andamento, e mostra «PROCESSAMENTO INTERROMPIDO A PEDIDO». Um segundo Ctrl+C encerra na hora.

### Códigos de saída

| Código | Quando |
|---|---|
| `0` | Terminou. (Como no Bufalos, também depois de um «Erro crítico» no fluxo.) |
| `1` | Erro: a pasta de dados não pôde ser preparada, ou o app teve um erro inesperado. |
| `3` | `--server` com o app já aberto na mesma pasta de dados. |
| `130` | Parado pelo Ctrl+C: tanto a parada segura do primeiro Ctrl+C quanto o encerramento na hora do segundo. |

> `--cli` e `--scan` não verificam se o app já está aberto. **Não rode `--cli` com a janela gravando** na
> mesma pasta de dados: seriam duas gravações ao mesmo tempo.

---

## 12. Encerrar e instância única

### Encerrar

- **Na janela:** feche a janela ou clique em «Encerrar», no bloco «Ações» da Gravação.
- O botão «Encerrar» sempre abre a página «Encerrar o Storio-Archiver?». Confirme em «Encerrar».
- Fechar a janela sem gravação em andamento fecha o app na hora.
- Com gravação em andamento, os dois caminhos mostram «Encerrar o Storio-Archiver?» com um aviso. Se você encerrar, o app deixa de
  acompanhar o job e a planilha não recebe o status final (a linha fica em `Processando`). O job já
  enviado ao P5 continua lá. «Cancelar» volta para a Gravação.
- **No `--server` e no `--cli`:** aperte Ctrl+C no terminal.

Depois de encerrar, a última linha do `ingest.log` diz «Storio-Archiver encerrado».

### Instância única

Só um Storio-Archiver roda por pasta de dados. Se você abrir o app de novo com ele já aberto, ele não
abre outro: aparece uma janela ligada ao que já estava aberto. Fechar essa segunda janela não encerra o
app. Com `--server`, a segunda abertura avisa «O Storio-Archiver já está aberto nesta pasta de dados.» e
sai com o código 3.

---

## 13. Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| A gravação falha no passo «Conexão». | IP, usuário ou senha do P5 errados; P5 desligado; rede bloqueada. | Confira `ip`, `user` e `password`. Veja se o servidor P5 responde na rede. Ligue o modo debug e olhe o Monitor P5 e o `logs/p5-transcricao.log`. |
| Falha no SSH. | `use_ssh = true` com dados de SSH errados, porta fechada ou `nsdchat` em outro lugar no servidor. | Confira `ssh_host`, `ssh_port`, `ssh_user`, `ssh_password` ou `ssh_key_path`, e `ssh_nsdchat_path`. Teste o SSH com outro programa. Lembre: o app aceita a chave do servidor sem conferir (PEND-16). |
| Sem SSH, o app não acha o `nsdchat`. | O P5 não está instalado neste computador, ou está em outra pasta. | Preencha `nsdchat_path` ou use SSH. |
| Faixa vermelha «Planilha em somente leitura». | A chave do Google não existe, está errada, ou a planilha não foi compartilhada com a conta de serviço. | Clique em «Parar». Confira a chave `json` e o arquivo na pasta de dados. Compartilhe a planilha como Editor com o e-mail da conta de serviço. Feche e abra o app. |
| «Sem pendências» com linhas na planilha. | Aba errada em `Page`, ou status diferente de `Processar`/`AutoLogagem`. | Confira `Page` em «Configuração carregada» e o texto do status. Para `Logado`, marque «Processar Logado». |
| «Configuração não encontrada». | Não há `config.ini` na pasta de dados. | Importe do Bufalos ou copie o arquivo ([seção 3](#sem-configuração)). Confira a pasta em «Este aparelho». |
| A gravação começou sozinha ao abrir. | Agendador ligado (o padrão é ligado). | É o início automático. Clique em «Cancelar programação» se não queria. Para não acontecer, desmarque «Agendador ativo», clique em «Salvar» e escolha «Cancelar a programação». |
| Liguei o agendador e nada foi gravado na hora. | A caixa ligada sem gravação programada. | Veja a frase do bloco Agendador. Se disser «Ligado, mas nada programado», clique em «Programar gravação». |
| Cartão amarelo «P5 aguardando fita», 0 % e «Parado: sem fita». | O P5 pede fita gravável do pool (no relatório do job: «Volumes required in pool …») e a fita no drive não serve. | Coloque no drive citado uma fita desse pool com espaço (ou uma fita nova etiquetada para o pool) ou resolva o pedido no console do P5. O app continua esperando e não cancela o job. |
| Cartão amarelo «P5 aguardando drive livre» e «Parado: drive ocupado». | O P5 diz «Cannot obtain stream»: todos os drives do pool estão ocupados com outro trabalho. | Veja no P5 qual job ou tarefa está usando o drive e espere ele terminar (ou cancele-o no P5). O app continua esperando e não cancela o job. |
| Linha `LOG-SSH-IDLE` (aviso) no log. | O servidor SSH fechou a conexão parada. | Nada a fazer: o app reconecta na consulta seguinte. |
| Fica em «Espera do agendador». | A hora está fora da janela De/Até. | Espere a janela, mude o horário ou desligue o agendador. |
| No Mac, a pasta não é encontrada na «Leitura local». | Falta `path_map_<letra>` para a unidade da planilha, ou o volume não está montado. | Monte o volume no Finder e configure, por exemplo, `path_map_y = /Volumes/EXEMPLO`. |
| A tela abre em outra porta, não na 8765. | A porta estava ocupada por outro programa. | Nada a fazer neste computador: a janela entra sozinha. Para a rede, use o endereço de «Endereço para a outra máquina», ou libere a porta e abra o app de novo. Para uma porta fixa, mude `web_port`. |
| Página em branco no Windows. | Falta o *Microsoft Edge WebView2 Runtime*. | Instale o WebView2 Runtime pelo site da Microsoft e abra o app de novo. Enquanto isso, o app abre no navegador padrão. |
| O Mac diz que o app não pode ser aberto. | O app não é assinado (Gatekeeper). | Botão direito → *Abrir*, ou *Ajustes do Sistema* → *Privacidade e Segurança* → *Abrir Mesmo Assim* ([seção 2](#mac)). |
| O Mac não conecta ao P5. | Permissão de rede local negada. | *Ajustes do Sistema* → *Privacidade e Segurança* → *Rede Local*: ligue o Storio-Archiver. |
| Outra máquina não abre o endereço. | Acesso pela rede desligado, app não foi reaberto, firewall bloqueando, ou máquinas em redes diferentes. | Confira «Rede» em Configurações, abra o app de novo, permita no firewall em rede privada e use o endereço mostrado. |
| O navegador avisa que o certificado não é confiável. | É o certificado do próprio app (HTTPS). | Compare a impressão digital SHA-256 com a de Configurações e aceite ([seção 10](#https-e-o-aviso-do-certificado)). |
| «Muitas tentativas. Espere...» | Senha errada várias vezes. | Espere o tempo mostrado e tente de novo. |
| «Sua sessão expirou». | 30 minutos sem uso pela rede, ou 12 horas no total. | Entre de novo. |
| Abrir o app de novo não abre uma segunda janela independente. | Instância única. | É esperado ([seção 12](#instância-única)). |
| A faixa «Job ID deduzido» apareceu. | O P5 não devolveu um número limpo. | Confira o job no P5 antes de confiar no resultado ([seção 5](#avisos-da-gravação)). |
| A linha ficou `Estado não identificado`. | O P5 não disse como o job terminou. | Confira o job no próprio P5 e corrija o status na planilha. |
| A planilha ficou com linhas repetidas depois de «Adicionar». | As pastas já estavam na planilha. | Apague as repetidas. Da próxima vez, use «Selecionar não cadastradas» antes. |

Se o problema continuar, use «Exportar para suporte» ([seção 8](#exportar-para-suporte)) e mande o
`.zip`.

---

## 14. Glossário

| Termo | O que é |
|---|---|
| **Archiware P5** | O programa que controla a gravação em fita. O Storio-Archiver só pede a ele o que gravar. |
| **LTO** | O tipo de fita magnética usada para guardar o material. |
| **Job** | Uma tarefa de gravação no P5. Cada job tem um número, o Job ID. |
| **Plano de arquivamento** | A regra do P5 que diz onde e como gravar (`p5_plan_id`). |
| **Catálogo** | A lista do P5 com tudo o que já foi arquivado. |
| **nsdchat** | O programa do P5 que recebe comandos. O app usa ele por SSH ou neste computador. |
| **SSH** | Uma forma segura de mandar comandos para outro computador pela rede. |
| **awsock** | A forma de entrar no P5 com usuário e senha usada pelo app. |
| **Fila** | As linhas da planilha com status `Processar`, `AutoLogagem` (e `Logado`, se pedido). |
| **AutoLogagem** | Status das linhas que a Varredura adicionou na planilha. |
| **Logado** | Pasta que aparece como arquivada no P5 ou concluída na planilha. |
| **Simulação (dry run)** | Uma execução de treino: não grava fita nem muda a planilha. |
| **Modo debug** | Modo de diagnóstico: mostra a simulação e o Monitor P5. |
| **Agendador** | A regra que limita a gravação a uma janela de horário. |
| **Pasta de dados** | A pasta onde o app guarda `config.ini`, chave do Google e logs. |
| **Modo portátil** | Quando o `config.ini` fica ao lado do executável e essa pasta vira a pasta de dados. |
| **Conta de serviço** | A conta do Google, em arquivo `.json`, que o app usa para escrever na planilha. |
| **HTTPS** | Conexão criptografada pela rede. |
| **Impressão digital (SHA-256)** | Um código que identifica o certificado do HTTPS. Serve para conferir que você está no app certo. |
| **PEND-xx** | Um comportamento herdado do Bufalos que foi mantido e espera a decisão do dono do projeto. A lista está em `docs/pendencias.md`. |
