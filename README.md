# Storio-Archiver

Uma aplicação da marca [Storio](https://storiocloud.com).

O Storio-Archiver arquiva pastas em fita LTO. Ele conversa com o Archiware P5 e usa uma planilha do
Google como fila: você marca a pasta na planilha, o app grava na fita e escreve o resultado de volta.
Abre em janela própria e também pelo navegador, em português e em inglês, no Windows e no Mac.

## Estado atual

**Versão 3.0.0-rc.3: candidata à 3.0.0, em homologação.**

O Storio-Archiver é a reescrita do Bufalos Archiver, com backend em Python e telas em HTML + CSS. Ele
faz tudo o que o Bufalos fazia, pela linha de comando (`--cli` e `--scan`, com os mesmos argumentos) e
pelas telas: Gravação (simular, gravar, parar, agendador, Processar Logado), Varredura (escanear,
selecionar, exportar, adicionar na planilha), Monitor P5, Log, Configurações (senha, acesso pela rede,
HTTPS, importação do Bufalos) e Ajuda. Abre na janela própria ou pelo navegador, inclusive de outra
máquina e do celular, de 800×600 a 8K, em português e em inglês, pelo teclado e sem JavaScript.

Para usar, leia o [manual de uso](docs/manual-de-uso.md) (em inglês, o [user guide](docs/user-guide.md)).
O mesmo manual aparece dentro do app, na página Ajuda.

**O que falta para a 3.0.0:** a homologação do dono do projeto com o P5 e a planilha de verdade e a
virada para produção ([roteiro](docs/homologacao.md), do HOM-001 ao HOM-414). Até lá, use em produção o
app legado, que continua em [`legado/Bufalos`](legado/Bufalos) do jeito que sempre foi.

O que já entrou e o que vem a seguir está no [`CHANGELOG.md`](CHANGELOG.md) e no
[plano da 3.0.0](docs/plano-3.0.0.md).

## Como rodar do código-fonte

Você precisa do Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate          # no Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .
python -m storio_archiver
```

Em desenvolvimento, a pasta de dados é a raiz do repositório: o `config.ini` e os logs ficam aqui e não
vão para o git. Para começar, copie o `config.ini.example` para `config.ini` e ajuste os valores.

A janela própria precisa do pywebview (`pip install -r requirements-build.txt`). Sem ele, o app abre
no navegador.

## Como rodar os testes

```bash
python -m pytest
ruff check . && ruff format .
```

Os testes de `tests/arquitetura` cobram as regras do projeto. Se o índice de funções ficar para trás,
regenere com `python scripts/gerar_indice.py`.

## Onde está cada documento

| Documento | Para que serve |
|---|---|
| [`docs/manual-de-uso.md`](docs/manual-de-uso.md) | Manual de uso, para quem opera o app |
| [`docs/user-guide.md`](docs/user-guide.md) | O manual em inglês (user guide) |
| [`boas_praticas.md`](boas_praticas.md) | Leia antes de qualquer tarefa: branches, commits e regras de código |
| [`CHANGELOG.md`](CHANGELOG.md) | O que mudou em cada versão, desde o Bufalos Archiver |
| [`docs/arquitetura.md`](docs/arquitetura.md) | Contrato entre os módulos e as camadas |
| [`docs/indice-de-funcoes.md`](docs/indice-de-funcoes.md) | Onde mora cada função (arquivo gerado) |
| [`docs/plano-3.0.0.md`](docs/plano-3.0.0.md) | Plano aprovado da versão 3.0.0 |
| [`docs/homologacao.md`](docs/homologacao.md) | Roteiros para você conferir cada marco na sua máquina |
| [`docs/pendencias.md`](docs/pendencias.md) | Comportamentos preservados do legado que esperam a sua decisão |
| [`docs/paridade-legado.md`](docs/paridade-legado.md) | Cada item do legado, o equivalente novo e o teste que prova |
| [`docs/protocolo-p5.md`](docs/protocolo-p5.md) | A conversa com o Archiware P5, comando por comando |
| [`docs/plano-de-log.md`](docs/plano-de-log.md) | Destinos, formato, níveis e códigos do log |
| [`docs/identidade-visual.md`](docs/identidade-visual.md) | Cores, fontes, logo, ícones e voz do Storio |

## App legado

O Bufalos Archiver (Python + Tkinter, versões 2.x) está em [`legado/Bufalos`](legado/Bufalos). Ele fica
intacto: nada ali é alterado e o código novo não importa nada de lá.
