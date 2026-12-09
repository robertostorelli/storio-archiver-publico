# Boas práticas do storio-archiver

Leia este arquivo antes de executar qualquer tarefa neste repositório.

## Branches: dev → main → release

| Branch | Para que serve |
|---|---|
| `dev` | Desenvolvimento. Todo trabalho começa e é commitado aqui |
| `main` | Versão estável. Recebe o que está pronto na `dev` |
| `release` | O que vai para as pessoas. Recebe da `main` |

- Antes de começar, confira que está na `dev` e atualizada (`git checkout dev && git pull`).
- Commit e push sempre na `dev`.
- O código só segue `dev` → `main` → `release`, nessa ordem, nunca ao contrário
  e sem pular etapa.
- **Não faça push, merge nem pull request para `main` ou `release` sem pedido
  explícito** de quem é dono do projeto.
- Nunca reescreva o histórico (`push --force`, rebase) de `main` ou `release`.
- Depois de cada push, confira no remoto que deu certo (`git ls-remote --heads origin`).

## Commits

- Mensagens em português do Brasil, curtas e no imperativo ("Adiciona tela de
  entrada", "Corrige upload de pasta").
- Um assunto por commit.
- Nunca commite segredos (`.env`, chaves, senhas, tokens).

## Interface e texto

- Toda tela, componente ou texto segue [`docs/identidade-visual.md`](docs/identidade-visual.md):
  cores, fontes, logo, ícones, layout e voz do Storio.
- Português do Brasil é o original; trate por "você"; só a primeira letra
  maiúscula em títulos e botões; "Storio" sempre escrito assim.

## Antes de mexer no código

- Leia [`docs/arquitetura.md`](docs/arquitetura.md): é o contrato entre os módulos.
  Quem muda uma assinatura muda esse arquivo no mesmo commit.
- **Consulte o índice antes de mexer.** Procure a função em
  [`docs/indice-de-funcoes.md`](docs/indice-de-funcoes.md) antes de escrever outra. O índice diz o
  módulo, a assinatura e o resumo de cada função, e também as rotas web, as funções JavaScript, os
  eventos e os códigos de log. Se já existe uma função que faz o que você precisa, use a que existe.
- **Nunca altere nada em `legado/`.** O Bufalos Archiver fica lá intacto e o código
  novo não importa nada dele.

## Regras de código

As oito regras do contrato, cobradas pelos testes de `tests/arquitetura`:

1. Toda função, método, classe e módulo tem docstring com resumo de uma linha em
   português na primeira linha.
2. Função com no máximo 45 linhas, arquivo com no máximo 320 e complexidade até 10.
   Exceção só com justificativa em `tests/arquitetura/test_limites.py`.
3. Sem função aninhada (`lambda` curto pode).
4. Importar um módulo não faz nada: não lê nem grava arquivo, não abre conexão, não
   cria thread.
5. Nenhum `print` nem `sys.stdout`/`sys.stderr` fora de `app/cli.py`. O resto usa `logs`.
6. Dependência chega por parâmetro. Nada de estado global de módulo, só constantes.
7. Tipos anotados em toda assinatura pública e `from __future__ import annotations`
   no topo.
8. Nomes em inglês técnico curto ou português; texto para pessoas (docstrings, logs,
   mensagens) em português do Brasil.

Cada camada só importa o que a tabela "Camadas" do contrato permite.

## Modularidade

- Um módulo, uma responsabilidade. Quando um arquivo chega perto de 320 linhas, divida por assunto
  (como `web/routes/settings.py` e `web/routes/settings_network.py`), não por tamanho.
- O limite de 320 linhas vale também para templates, CSS, JavaScript e os catálogos JSON de tradução.
  Os documentos `.md` não têm limite.
- Peça repetida de tela vira um template parcial (`_nome.html`) ou uma macro; regra de negócio fica em
  `services/` ou abaixo, nunca na rota nem no template.
- Todo texto de tela passa por chave de tradução (`t("...")` no template). O português é a chave; o
  inglês fica em `web/locales/en/*.json`, com paridade cobrada por teste.

## A cada mudança

- Testes e lint verdes antes do commit: `python -m pytest` e `ruff check . && ruff format .`.
- Regenere o índice: `python scripts/gerar_indice.py`.
- Escreva uma entrada em "Não lançado" no [`CHANGELOG.md`](CHANGELOG.md), em
  Adicionado, Alterado ou Corrigido.
- **Changelog, manual e índice vão no mesmo commit da mudança.** Mudou uma tela ou um comportamento que
  a pessoa vê: atualize [`docs/manual-de-uso.md`](docs/manual-de-uso.md) e
  [`docs/user-guide.md`](docs/user-guide.md) (e as capturas, se a tela mudou). Mudou uma função: o
  índice regenerado entra junto. Atualize também os outros documentos afetados.
- A página Ajuda mostra o manual e o `CHANGELOG.md` de dentro do app. Escreva os dois para quem opera,
  não para quem programa.

## Como rodar os testes

Tudo a partir da raiz do repositório, com o ambiente em `.venv`:

| O quê | Comando |
|---|---|
| Todos os testes | `.venv/bin/python -m pytest` |
| Só uma parte | `.venv/bin/python -m pytest tests/web` (ou `tests/arquitetura`, `tests/unit`, `tests/golden`, `tests/integracao`) |
| Lint e formato | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` |
| Índice em dia | `.venv/bin/python scripts/gerar_indice.py --check` |

- Teste nunca usa rede de verdade, P5 de verdade nem a planilha de verdade: use as fábricas falsas.
- **Navegador (e2e):** suba o app sem rede com `.venv/bin/python scripts/e2e/servidor_m3.py --port 8799`
  e rode `NODE_PATH=$(npm root -g) node scripts/e2e/roteiro_m3.mjs --url http://127.0.0.1:8799`. O
  Playwright é o global do Node; não rode `playwright install`. Pacote de Node só se instala dentro de
  `scripts/` (por exemplo `scripts/e2e/node_modules`), nunca global.
- **Capturas do manual:** `NODE_PATH=$(npm root -g) node scripts/capturas_manual.mjs` grava
  `docs/img/*.png`; com `--en`, grava `docs/img/en/*.png`. O script sobe e derruba o próprio servidor.
- Quem sobe um servidor guarda o PID dele e encerra só esse PID. Nada de `pkill` ou `killall`.
- Captura e documento não mostram segredo, e-mail, ID real de planilha, IP real nem nome de cliente
  real. Use exemplos neutros, como `Y:\01_CLIENTE`.

## Versões

- O número da versão mora em um só lugar: `src/storio_archiver/__init__.py`
  (`__version__`, no formato do PEP 440: `3.0.0rc1`). Não repita em outro arquivo.
- **O corte de versão acontece na passagem `dev` → `main`:** o número sobe e os itens de "Não lançado"
  viram a seção da versão no `CHANGELOG.md`, com a data (`## [3.0.0-rc.1] - AAAA-MM-DD`). "Não lançado"
  volta vazio, com a frase "Nada ainda depois da …".
- A Ajuda abre a seção do `CHANGELOG.md` da versão em uso; por isso o título da seção segue o número
  (`3.0.0rc1` vira `3.0.0-rc.1`, `3.0.0b1` vira `3.0.0-beta.1`).
- A 3.0.0 final só sai depois da homologação do dono do projeto com o P5 e a planilha de verdade
  ([`docs/homologacao.md`](docs/homologacao.md)).

## Conversa com o P5

- Nenhuma string de comando Tcl, ordem de comandos, timeout ou parse muda sem um
  teste golden que compare com o legado.
- Toda mudança desse tipo fica registrada em `docs/pendencias.md`. Comportamento
  estranho do P5 não se "conserta" em silêncio: quem decide é o dono do projeto.

## CSS e HTML

- Todo CSS em camadas (`@layer`), na ordem `reset, tokens, base, layout, components,
  utilities`. Nenhuma regra fora de camada: o `app.css` só declara a ordem e importa
  cada folha na camada dela.
- Uma folha por assunto: a grade de cada página em `bento-*.css` (camada `layout`) e cada componente em
  `components/*.css` (camada `components`). Folha nova entra no `app.css` e na lista dos testes de CSS.
- Cor só como token de `tokens.css`; tamanho de letra só com os tokens `--fs-*`.
- Tamanhos em `rem`; a raiz fica em `%`, para respeitar o zoom.
- Sem estilo nem script inline: nada de `style=`, `<style>` ou `<script>` sem `src`.
- Cores, fontes, ícones e voz vêm do guia de marca,
  [`docs/identidade-visual.md`](docs/identidade-visual.md).

## Executáveis

- **Os executáveis de Windows e Mac são gerados pelo GitHub Actions** (`.github/workflows/build.yml`,
  com a receita `storio-archiver.spec`). Não compile à mão nem versione o resultado.
- Isso substitui a regra do legado de compilar o programa a cada alteração.
- O executável leva o manual, o guia em inglês, as capturas de `docs/img` e o `CHANGELOG.md` (a receita
  copia para `storio_archiver/web/ajuda/`). Sem o manual, o build para; o `--selftest` do executável
  confere que a Ajuda mostra o manual.
- O ícone fica versionado em `packaging/icone/` (`.ico`, `.icns` e PNG de 512), feito a partir do SVG da
  marca (`packaging/icone/storio-archiver.svg`). Se o SVG mudar, rode
  `NODE_PATH=$(npm root -g) node scripts/gerar_icone.mjs` e versione os arquivos gerados.

## Segredos

- O `config.ini`, o `.env` e as chaves do app novo nunca são versionados. Eles ficam
  na pasta de dados, e o `.gitignore` da raiz já cobre esses arquivos.
- Senha, chave privada e ID real de planilha não entram em código, teste, log nem
  documento. Em teste, use valores sintéticos.
- Isso vale também para `legado/Bufalos`: o `config.ini` e a chave do Google saíram do repositório
  (decisão do dono, 2026-12-09) e o `.gitignore` de lá impede que voltem.
