# Análise do legado: varredura-planilha

> Relatório gerado na fase de planejamento da 3.0.0 (leitura completa do código por agente,
> seguida de revisão de completude). Serve de referência; a fonte da verdade é o código em `legado/Bufalos`.

# Relatório: scanner.py e spreadsheet_reader.py (legado Bufalos)

Arquivos lidos por inteiro:
- `/home/user/storio-archiver/legado/Bufalos/src/scanner.py`
- `/home/user/storio-archiver/legado/Bufalos/src/spreadsheet_reader.py`

Para conferir os contratos, li também:
- `src/main.py:130-480`
- `src/gui.py:679-790`, mais um grep das chaves de registro usadas em `gui.py`
- as assinaturas de `src/lto_writer.py` (`P5Tracker` :28, `set_action` :44, `run_commands` :165, `convert_path` :372)
- `test_v2_features.py`, via grep

---

## 1. Índice

### scanner.py

| Linha | Assinatura | Resumo |
|---|---|---|
| 14 | `parse_size_to_bytes(size_val: Any) -> Optional[int]` | Converte '152 GB', '51,4 GB', 'xx MB/KB/TB/B' ou um número puro em bytes. Um número puro menor que 50000 é tratado como GB. |
| 72 | `class FolderScanner` | Resolve os caminhos digitados, converte para o volume P5, consulta o catálogo P5, calcula o tamanho local e cruza tudo com a planilha. |
| 79 | `__init__(self, writer: Optional[LTOWriter]=None, dry_run: bool=False)` | Guarda o `writer` (canal com o P5) e a flag `dry_run`. |
| 83-84 | `@staticmethod is_drive_root(path_str) -> bool` | Regex `^[a-zA-Z]:[\\/]*$`, ou `/` ou `\`. |
| 89-90 | `@staticmethod is_project_folder(path_str) -> bool` | Verdadeiro se o nome começa com `\d{6}_` ou se `len(Path.parts) >= 3`. |
| 111 | `resolve_single_path(self, path_str, expand_subdirs=True) -> List[str]` | Aplica a hierarquia raiz → categoria → projeto e devolve a lista de projetos. |
| 179 | `parse_input_paths(self, text_input, expand_subdirs=True) -> List[str]` | Quebra o texto em linhas, resolve cada uma e remove duplicatas mantendo a ordem. |
| 197 | `convert_path(self, local_path) -> str` | Delega a `writer.convert_path`. Sem `writer`, troca `X:` por `config.P5_VOLUME` e `\` por `/`. |
| 213 | `query_p5_indexing(self, p5_paths, path_to_job=None, progress_callback=None) -> Dict[str, Dict]` | Monta um script Tcl (`proc check_entry`) e consulta todos os caminhos numa única chamada nsdchat. Em modo mock (`dry_run` ou sem `writer`) devolve dados simulados. |
| 386 | `get_quick_folder_stats(self, local_path_str, max_depth=4) -> Tuple[int,int,float]` | Percorre a pasta com `os.scandir` em pilha iterativa e devolve `(arquivos, bytes, GB)`. |
| 425 | `scan_and_compare(self, text_input, df_sheet=None, progress_callback=None, expand_subdirs=True) -> List[Dict]` | Fluxo completo da varredura. Devolve os registros que alimentam a tabela da interface. |
| 513 | `_fetch_stats(lp_path)` (função interna) | Wrapper usado pelo `ThreadPoolExecutor`. |

### spreadsheet_reader.py

| Linha | Assinatura | Resumo |
|---|---|---|
| 10 | `class SpreadsheetReader` | Lê e grava a aba de controle no Google Sheets. |
| 17 | `__init__(self, spreadsheet_id, page_name, credentials_path=None)` | Guarda os parâmetros. `client` e `sheet` começam como `None`. |
| 24 | `authenticate(self) -> bool` | Tenta conta de serviço, depois OAuth com o arquivo informado, depois OAuth pelo navegador. Abre a aba pelo nome. |
| 63 | `read_data(self) -> Optional[pd.DataFrame]` | Lê com `get_all_values` (linha 1 é o cabeçalho). Se falhar, tenta o CSV público via gviz. |
| 96 | `update_status(self, folder_path, status, row_number=None) -> bool` | Grava o status por número de linha, ou procurando o caminho exato na coluna A. |
| 137 | `get_status_of_row(self, row_number) -> Optional[str]` | Lê o status atual de uma linha em tempo real. |
| 163 | `update_job_id(self, job_id, row_number) -> bool` | Grava o Job ID na linha. |
| 189 | `validate_data(self, df) -> bool` | Só verifica se o DataFrame não está vazio e tem pelo menos 2 colunas. |
| 203 | `find_next_available_row(self) -> int` | Devolve a primeira linha (a partir da 2) com as colunas A e B vazias. Se não houver, devolve `len + 1`. |
| 239 | `append_autologagem_rows(self, items: list) -> tuple[bool,int,str]` | Insere as linhas A..H com status `AutoLogagem` em um único `update`. |

---

## 2. Scanner (FolderScanner)

### O que varre: `resolve_single_path`, :111-177

- O caminho de entrada tem espaços e aspas removidos (:122). Se `expand_subdirs=False`, o caminho é devolvido sem nenhuma expansão (:126).
- **Ordem de avaliação: projeto, depois raiz, depois categoria.**
  - **Projeto** (:130): `is_project_folder` verdadeiro. Devolve o próprio caminho, sem descer nas subpastas.
  - **Raiz** (:137-161):
    - Lista as categorias de nível 1, ignorando nomes que começam com `.` ou `$` e também `System Volume Information` e `$RECYCLE.BIN`.
    - Para cada categoria em ordem alfabética, lista as subpastas (projetos, também sem `.` e `$`) e as ordena.
    - Erro numa categoria gera `logger.warning` e a varredura continua. Erro na raiz gera `logger.error`.
    - Se nenhum projeto for encontrado, devolve a própria raiz.
  - **Categoria** (:164-174): devolve as subpastas imediatas ordenadas. Se não houver subpastas, ou se o caminho não existir (offline ou mock), devolve o próprio caminho (:177).
- Arquivos soltos nunca entram na lista, só diretórios.

**`parse_input_paths`** (:179-195): uma linha por caminho, com remoção de aspas. A deduplicação usa `dict.fromkeys` e é **sensível a maiúsculas e não normaliza unicode**.

### Casamento de nomes com a planilha (:445-499 e :537-549)

A chave de busca é montada assim:

```
unicodedata.normalize('NFC', path.replace("/", "\\").rstrip("\\").lower())
```

- Converte para barra invertida, remove a barra final e passa para minúsculas.
- Aplica **NFC apenas**. Acentos não são removidos: "concluido" e "concluído" são chaves diferentes; o que o NFC resolve é só NFD contra NFC.

São dois mapas:
- `sheet_map`: chave é o caminho completo.
- `sheet_folder_map`: chave é só o nome da pasta, via `Path(...).name`. **Vale a primeira ocorrência** (:483).

A busca tenta primeiro o caminho completo e depois o nome da pasta (:497, :541-543).

Só entram nos mapas as linhas da planilha que têm caminho **e** status diferente de vazio, "nan" e "none" (:476).

### Paralelismo (:513-522)

- `concurrent.futures.ThreadPoolExecutor(max_workers=8)` com `executor.map(_fetch_stats, ...)`. Só o cálculo de tamanho é paralelo.
- Se o pool lançar exceção, todo o cálculo é refeito em sequência.
- A consulta ao P5 é sequencial: um único lote numa única sessão.

### Cálculo de tamanho: `get_quick_folder_stats`, :386-423

- Caminho inexistente devolve `(0, 0, 0.0)`.
- Usa `os.scandir` em pilha, **com profundidade máxima de 4** (`max_depth=4`), sem seguir symlinks.
- Ignora, em minúsculas: `.git`, `.ds_store`, `.trash`, `render files`, `cache`, `peak files`, `.tmp`, e qualquer nome que comece com `.`.
- `OSError` e `PermissionError` são engolidos por entrada e por diretório, sem log. Qualquer outra exceção vai para `logger.debug`.
- GB = `round(bytes / 1024**3, 2)`.

### Uso de pandas

O scanner só itera `df_sheet.iterrows()`. As colunas são lidas **por posição**, não por nome (:449-454):

| Posição | Conteúdo |
|---|---|
| `cols[0]` | caminho |
| `cols[1]` | status |
| `cols[2]` | Job ID |
| `cols[3]` | data |
| `cols[4]` | tamanho |

`pd.notna` trata os NaN e as strings "nan"/"none" viram vazio (:461-467). O mapa só é montado se `len(columns) >= 2`.

### Consulta ao P5: `query_p5_indexing`, :213-384

- **Modo mock** (`dry_run` ou sem `writer`):
  - Caminhos que contêm "cliente_b" ou "concluido" são marcados como indexados, com volume `LTO_MOCK_001`, `btime` 1758500000 e tamanho fixo (:246-260).
- **Modo real**: um `proc check_entry {orig_p job_id}` em Tcl (:265-305) faz o seguinte:
  - Tenta `ArchiveEntry handle localhost <p> "Default Archive"`, depois `<p>/`, depois `"Default-Archive"`.
  - Com handle: status `indexed`, depois `ArchiveEntry <h> volume`, `btime` e `size`.
  - Se o tamanho der 0 e houver Job ID: `Job <id> totalkbytes * 1024`, e o status também vira `indexed`.
  - Imprime **e** retorna `RESULT|path|status|vol|btime|size`.
- O Job ID tem tudo que não é dígito removido (:315). O caminho tem as chaves `{` e `}` escapadas com `\` e é passado entre chaves (:316-317).
- A chamada é `self.writer.run_commands(tcl_commands)`, que devolve `(bool, stdout)`.
- Se a chamada falhar, **todos** os caminhos recebem `error = stdout` e a função retorna (:320-324).
- Parsing da saída (:326-381):
  - Remove o prefixo `%`.
  - As linhas `RESULT|` são divididas por `|`.
  - Volumes são separados por espaço com `.split()`.
  - As demais linhas vão para `logger.debug`.
- `P5Tracker.set_action` é chamado duas vezes (:233 e :308).

### Callbacks de progresso

A assinatura é `progress_callback(pct: int, max: int (sempre 100), msg: str)`. As etapas são:

| Percentual | Mensagem |
|---|---|
| 10 | "Consultando catálogo do Archiware P5..." (:502) |
| 15 | dentro da query (:310) |
| 40 | "Calculando tamanhos..." (:511) |
| 50→98 | `int(50 + idx/total*48)` com "Cruzando [i/n]: nome" (:528-529) |
| 100 | "Varredura e comparação finalizadas!" (:660) |

Entre 15 e 40 não há progresso: a chamada ao P5 é bloqueante. O mesmo vale entre 40 e 50, durante o cálculo de tamanho.

### Cancelamento

**Não existe.** Nenhuma flag ou evento de cancelamento é verificado. No GUI a varredura roda numa thread daemon (`gui.py:740`).

### Tratamento de erro

- Exceções de listagem viram warning ou error no log e a varredura continua.
- Falha do P5 aparece no registro como `"Erro P5: <25 primeiros chars>"`.
- Exceções em `scan_and_compare` sobem para o chamador. O GUI captura em `gui.py:736` e envia `SCAN_ERROR`.

### Regras de status final (:575-597)

1. Indexado no P5: `"Logado (vols)"` ou `"Logado"`, e `is_final_logged=True`.
2. Senão, planilha com status `concluido`, `concluído` ou `logado`: `"Logado (<job limpo>)"`. Por exemplo, `(Manual) 11267` vira `Logado (Manual 11267)`. Também resulta em `is_final_logged=True`.
3. Senão, se houve erro no P5: `"Erro P5: …"`.
4. Senão: `"Não Logado"`.

### Data, tamanho e fita/job (:599-632)

- **Data**: o `btime` do P5 é convertido com `fromtimestamp` (fuso local) para dd/mm/YYYY. Se faltar, usa a data da planilha, ou `--`.
- **Tamanho do archive**: vem **só do P5**. O valor da planilha nunca é usado como bytes. Se o item está logado sem bytes do P5, o texto exibido é um destes:
  - `"<valor> (Planilha)"`
  - `"-- (P5 Offline)"`
  - `"-- (Tam. P5 N/D)"`
- **Fita/job**: volumes do P5, ou o job da planilha, ou `--`.
- Os bytes são formatados com ponto como separador de milhar mais " B".

---

## 3. Planilha (SpreadsheetReader)

### Autenticação (:24-61)

- Scopes: `spreadsheets` e `drive`.
- Arquivo de credenciais: `credentials_path` ou, se vazio, a variável `GOOGLE_APPLICATION_CREDENTIALS` (:33).
- Ordem de tentativas:
  1. Se o arquivo existe: `Credentials.from_service_account_file` e `gspread.authorize`.
  2. Se isso falhar: `gspread.oauth(credentials_filename=creds_file)`.
  3. Se o arquivo não existe ou não foi configurado: `gspread.oauth(scopes)`, que **abre o navegador e bloqueia**.
- Abre a aba com `open_by_key(id).worksheet(page_name)`. O nome da aba vem de `config.SPREADSHEET_PAGE` em `main.py:141`; o teste usa "Ingest".
- Existem um ID de planilha e um caminho de credenciais configurados. Os valores não são reproduzidos aqui. O log da linha 35 registra o `spreadsheet_id` e o caminho do arquivo de credenciais.

### Leitura (:63-94)

- Se `sheet` for `None`, chama `authenticate()`. Depois lê com `get_all_values()`, que devolve **tudo como string**: `rows[0]` é o cabeçalho e o resto vira o DataFrame.
- Se a planilha estiver vazia ou a leitura falhar, tenta o **CSV público**:
  - URL: `https://docs.google.com/spreadsheets/d/{id}/gviz/tq?tqx=out:csv&sheet={aba}`. Só os espaços do nome da aba são codificados.
  - Lê com `pd.read_csv(url)`.
  - Se também falhar, devolve `None`.

### Colunas

**Lidas pelo scanner**, por posição:

| Coluna | Conteúdo |
|---|---|
| A | caminho |
| B | status |
| C | Job ID |
| D | data |
| E | tamanho |

**Lidas pelo `main.py`**: `df.columns[0]` (caminho) e `df.columns[1]` (status) (`main.py:225-226`).

**Gravadas por nome de cabeçalho**, comparação exata e sensível a maiúsculas, com fallback por índice:

| Cabeçalho | Fallback | Métodos |
|---|---|---|
| `"Status"` | coluna 2 (B) | `update_status` e `get_status_of_row` (:109-114, :150-155) |
| `"Job ID"` | coluna 3 (C) | `update_job_id` (:175-180) |

O índice é guardado em cache nos atributos `_status_col_idx` e `_job_id_col_idx`.

**Gravadas por `append_autologagem_rows`** (:272-281), da coluna A à H:

| Coluna | Conteúdo |
|---|---|
| A | Caminho no Servidor (`item["local_path"]`) |
| B | `"AutoLogagem"` |
| C | Job ID (vazio) |
| D | Data da Logagem, data de hoje em dd/mm/aaaa |
| E | Tamanho: `size_bytes`; se `""` ou `None`, usa `size_gb` |
| F | Responsável Logagem (vazio) |
| G | Responsável Conferência (vazio) |
| H | Responsável Arquivamento (vazio) |

A gravação é feita com `value_input_option='USER_ENTERED'`.

### Regras de status por linha (consumidas pelo main e pelo scanner)

- **Selecionados para gravação** (`main.py:228-232`): `processar` e `autologagem`, mais `logado` se `config.PROCESSAR_LOGADO`. Comparação feita após `strip().lower()`.
- **Revalidação antes de cada item** (`main.py:301-307`): chama `get_status_of_row`. Se o status mudou para fora do conjunto alvo, o item é pulado. Se a chamada devolver `None` ou `""`, o item segue normalmente.
- **Escritas feitas pelo main**, nesta ordem:
  1. `"Processando"` (:310)
  2. `"erro"` em minúsculas, para caminho vazio (:288)
  3. `"Erro"` na validação local, de espaço ou de submissão (:319, :333, :344)
  4. Job ID depois da submissão (:353)
  5. `final_status` vindo de `writer.monitor_job` (:368)
- **Classificação no scanner**: `concluido`, `concluído` e `logado` contam como arquivado. Qualquer outro status não conta.
- **Linha da planilha** = `df_idx + 2` (`main.py:276`). Isso pressupõe que o DataFrame veio de `get_all_values`, com o cabeçalho na linha 1.

### Lote e limites de API

- O único lote é a inserção: um `update` com `range_name=f"A{start_row}"`, precedido de `add_rows` se as linhas passarem do grid (:288-295).
- Todo o resto é chamada unitária: `update_cell` e `cell`.
- `update_status` **sem** `row_number` faz um `get_all_values` da planilha inteira a cada chamada.
- `find_next_available_row` também chama `get_all_values`.
- **Não há retry, backoff nem tratamento de 429.** No ciclo de gravação são pelo menos 4 chamadas por item: leitura do status, Processando, Job ID e status final.

### Tratamento de erro

- Todos os métodos capturam `Exception`, registram no logger e devolvem `False`, `None` ou `(False, 0, msg)`.
- Na ausência de `sheet`, todos tentam `authenticate()` de novo.
- `find_next_available_row` tem fallback em `col_values(1)` e, por último, devolve 2.

---

## 4. Contratos de dados

### Entrada de `scan_and_compare`

| Parâmetro | Origem |
|---|---|
| `text_input: str` | conteúdo do textpad, ou `args.scan` na CLI |
| `df_sheet: DataFrame` | `reader.read_data()` |
| `progress_callback(pct, max, msg)` | GUI envia `("SCAN_PROGRESS", {"pct", "msg"})` (`gui.py:726-727`) |
| `expand_subdirs: bool` | `var_expand_subdirs` no GUI |

### Registro de saída (um por pasta, :637-656)

| Campo | Tipo | Significado |
|---|---|---|
| `selected` | bool | `not is_final_logged` |
| `local_path` | str | caminho local |
| `p5_path` | str | caminho convertido para o P5 |
| `folder_name` | str | nome da pasta |
| `is_p5_indexed` | bool | **final**: P5 ou planilha |
| `p5_real_indexed` | bool | só o catálogo P5 |
| `p5_status_str` | str | texto de status exibido |
| `p5_volumes` | str | volumes separados por ", " |
| `in_sheet` | bool | existe na planilha |
| `sheet_status` | str | ou "Não Cadastrado" |
| `archive_date` | str | dd/mm/YYYY ou "--" |
| `archive_size` | str | formatado |
| `archive_size_bytes` | int | bytes do archive |
| `lto_tape` | str | fita ou job |
| `file_count` | int | número de arquivos |
| `size` | str | "1.234 B" ou "--" |
| `size_bytes` | int | tamanho local |
| `size_gb` | float | tamanho local em GB |

**Consumidores dos registros:**
- **Tabela e ordenação no GUI**: `gui.py:523-672`.
- **Exportação CSV**: `gui.py:827-840`, usa `archive_size_bytes`, `size_bytes`, `file_count` e `p5_path`.
- **Após a inserção** (`gui.py:1126-1129`): o GUI muta o registro para `in_sheet=True`, `sheet_status="AutoLogagem"` e `selected=False`.
- **CLI** (`main.py:463-466`): usa `local_path`, `p5_status_str`, `sheet_status`, `size_gb` e `selected`.

### Resultado de `query_p5_indexing`

`{p5_path: {"indexed": bool, "status": "indexed"|"unknown"|"error", "volumes": [str], "btime": str, "size": str, "error": str}}`

### Mapa de entrada `path_to_job`

`{p5_path: job_id_da_planilha}`

### Uso do LTOWriter

- `writer.convert_path(str) -> str`
- `writer.run_commands(List[str]) -> Tuple[bool, str]`
- `P5Tracker.set_action(str)`, método de classe

### Entrada de `append_autologagem_rows`

Recebe os próprios registros de saída do scanner e usa `local_path`, `size_bytes` e `size_gb`. Devolve `(ok: bool, qtd: int, msg: str)`; o GUI envia `("INSERT_COMPLETE", {"success","count","msg"})`.

### Outras assinaturas usadas pelo main

- `update_status(path, status, row) -> bool`
- `update_job_id(job_id, row) -> bool`
- `get_status_of_row(row) -> Optional[str]`

---

## 5. Riscos de regressão e comportamentos sutis

1. **Dependência de plataforma.** `is_project_folder` e `Path(...).name` com `\` dependem de `pathlib` do Windows.
   - Num backend em Linux ou macOS, `Path("Y:\\00_X\\250315_Y").name` devolve a string inteira e `parts` tem tamanho 1.
   - Com isso:
     - o projeto não é reconhecido;
     - o `sheet_folder_map` deixa de casar pelo nome;
     - `os.path.basename(res_path.replace("/", "\\"))` (:341) devolve o caminho inteiro.
   - Se o novo backend Python rodar fora do Windows, é preciso usar `PureWindowsPath`.
2. **`/` é tratado como raiz de unidade** (:87). Em Linux, qualquer `/x/y` tem `len(parts) >= 3` e vira projeto.
3. **Casamento pelo nome da pasta**: vale a primeira ocorrência. Projetos homônimos em categorias diferentes recebem status, Job ID e data trocados.
4. **Colunas por posição no scanner e por nome nas escritas.** Se alguém reordenar a planilha, o scanner e o `main` leem colunas erradas, mas as escritas continuam certas desde que os cabeçalhos "Status" e "Job ID" existam.
5. **CSV fallback**:
   - Os tipos são inferidos: um Job ID `11267` pode virar `11267.0`, e a limpeza de :315 transforma isso em `112670`, um **job errado consultado no P5**.
   - O gviz pode mesclar linhas de cabeçalho ou omitir linhas vazias, o que quebra o `df_idx + 2` do main.
   - Nesse modo as escritas sempre falham.
6. **OAuth interativo**: `gspread.oauth` abre o navegador e bloqueia. Isso é inviável num backend web headless, e cada chamada de escrita sem `sheet` tenta autenticar de novo.
7. **`selected = not is_final_logged`**: itens que **já estão na planilha** com `Processar` ou `AutoLogagem` saem pré-selecionados. Tanto a inserção pelo GUI quanto `--auto-add` (`main.py:465-470`) **duplicam linhas**.
8. **`find_next_available_row`**:
   - Pega a primeira linha com A e B vazias, mesmo no meio da tabela.
   - Sobrescreve as colunas C..H se houver dados ali.
   - Não há trava entre buscar a linha e gravar: duas instâncias simultâneas gravam na mesma linha.
9. **`USER_ENTERED`**: o Sheets interpreta os valores. Caminhos que começam com `=` ou `+`, datas conforme o locale e bytes grandes em notação científica podem ser alterados.
10. **Tamanho em E**: `size_bytes = 0` grava vazio e não usa o fallback `size_gb`. O tamanho local é limitado a profundidade 4 e ignora pastas `cache` e `render files` e ocultos, então **subestima** o que o P5 vai arquivar.
11. **Tcl**:
    - `|` no caminho quebra o parsing.
    - O escape `\{` dentro de chaves fica literal em Tcl, então o caminho fica errado.
    - Volumes com espaço ou chaves Tcl são separados de forma incorreta por `.split()`.
    - Os nomes de banco `"Default Archive"` e `"Default-Archive"` e o client `localhost` estão fixos no código.
    - Os resultados são indexados pelo caminho **devolvido** pelo P5. Se ele vier com outra forma (barra final, normalização), o item fica com o padrão "unknown".
12. **Linha duplicada na saída do Tcl**: `puts` e `return` geram duas linhas `RESULT`. É inofensivo porque a segunda sobrescreve a primeira, mas precisa ser preservado no novo parser.
13. **Fuso e status**: `fromtimestamp` usa o fuso local da máquina. As comparações de status mistas ("erro" minúsculo contra "Erro") podem afetar filtros no novo frontend.
14. **Modo mock embutido no código de produção** (:250-259). O `--scan` da CLI cria um `writer` com `dry_run=True` por padrão, mas o scanner fica com `dry_run=False` (`main.py:450-451`), então o scanner chama `run_commands` de um `writer` em simulação. O comportamento depende do `LTOWriter`; não verifiquei.
15. **Cotas**: sem backoff, lotes grandes podem estourar a cota do Sheets, de cerca de 60 req/min/usuário.

---

## 6. Bugs, código morto e funções grandes

**Código morto:**
- `parse_size_to_bytes` (:14-70): só aparece na definição e não é chamada em lugar nenhum.
- Ramo `res_status == "error"` (:343-356): o proc Tcl só emite `indexed` ou `unknown`.
- :581-583: `vols_str` só é preenchido quando está indexado no P5, então nesse `elif` está sempre vazio.
- `Path` importado e nunca usado em `spreadsheet_reader.py:5`.
- O docstring de :225 cita `ArchivePlan <plan> database`, que não é usado.

**Redundâncias:**
- `P5Tracker.set_action` aparece duplicado (:233 e :308).
- :625 `p5_err or "timeout" in str(p5_err)...`: a segunda condição nunca muda o resultado.
- `from datetime import datetime` dentro do método (:259).
- A busca do índice de coluna "Status" está duplicada (:106-114 e :147-155). Deveria ser um helper `_col_idx(header, default)`.
- O cálculo de `norm_lp` e `folder_clean` aparece duplicado (:495-496 e :538-539).
- O `p5_config` é montado igual três vezes, fora desta área (`main.py:163`, `main.py:434`, `gui.py:706`).

**Bugs:**
- Job ID com float vindo do CSV vira um job errado (risco 5).
- Duplicação de linhas na inserção (risco 7).
- Dependência de `pathlib` do Windows (risco 1).
- `find_next_available_row` pode sobrescrever dados (risco 8).
- `update_status` sem número de linha compara o caminho exato, sem normalização, diferente do scanner.
- Em falha do P5 (:323), o stdout inteiro é guardado como erro de cada item.
- `parse_input_paths` deduplica sem normalizar maiúsculas e NFC.
- A anotação `tuple[bool,int,str]` exige Python 3.9 ou mais novo.

**Funções grandes demais:**
- **`scan_and_compare`** (:425-666, cerca de 240 linhas) acumula seis responsabilidades. Sugestão de separação:
  - `build_sheet_index(df)`
  - `map_job_ids(...)`
  - `collect_local_stats(paths)`
  - `resolve_record_status(...)`
  - `format_sizes(...)`
  - `build_record(...)`
- **`query_p5_indexing`** (:213-384, cerca de 170 linhas): separar três peças:
  - mock;
  - geração do script Tcl, que deveria virar uma constante ou template;
  - parser da saída `RESULT`.
- **`resolve_single_path`** (:111-177): separar `_list_projects_from_root` e `_list_projects_from_category`.
- **`authenticate`**: separar estratégias de autenticação e retirar o OAuth interativo do caminho do servidor.

---

# Revisão de completude (omissões e erros do relatório acima)

## 1. OMISSÕES

**scanner.py**

- **:123-124**: `resolve_single_path` devolve `[]` quando o caminho fica vazio depois do `strip`. **:184-186**: `parse_input_paths` devolve `[]` quando nenhuma linha sobra. **:441-443**: com lista vazia, `scan_and_compare` registra `logger.warning("Nenhum caminho válido foi identificado no texto inserido.")` e devolve `[]` **sem chamar `progress_callback(100…)`**. A barra de progresso nunca chega ao fim nesse caso.
- **:142-151, exceção dentro das list comprehensions de listagem**:
  - Se `cat.is_dir()` ou `iterdir()` falhar em **uma** categoria da raiz, a listagem inteira é abortada pelo `except e_root` (:155). `found_projects` fica vazio ou parcial. Se ficar vazio, a função devolve a própria raiz (:161).
  - O mesmo vale dentro de uma categoria: se `proj.is_dir()` falhar em um item, a categoria inteira é descartada (:153).
- **:144, filtro redundante**: `'$RECYCLE.BIN'` já é coberto por `startswith('$')`.
- **:139/:161, raiz inexistente ou que não é diretório**: devolve `[clean_path]` sem log de aviso.
- **:205-211, `convert_path` sem writer**:
  - Faz `rstrip("/")` em `config.P5_VOLUME`.
  - Um caminho que não começa com letra de unidade (UNC `\\server\share`, por exemplo) é devolvido só com `\` trocado por `/`, ou seja, `//server/share`, sem prefixo de volume.
  - `config.P5_VOLUME` é a única chave de config lida pelo scanner.
- **:249, variável morta no modo mock**: `jid` é calculado e nunca usado.
- **Modo mock, efeitos colaterais**: o mock retorna em :260, antes de :307-310. Por isso **não emite o progresso 15** e só chama `P5Tracker.set_action` uma vez (:233). Em mock, o critério de "indexado" usa o caminho **P5** em minúsculas.
- **Tcl, regra do fallback por Job**:
  - Se o `ArchiveEntry handle` falhar nas três tentativas, mas o Job ID da planilha tiver `totalkbytes > 0`, o item vira `indexed` (:288-294) **sem volume e sem btime**.
  - Resultado: status `"Logado"` sem fitas, e a data vem da planilha.
  - Não há verificação de que o job corresponde ao caminho. Qualquer job válido na coluna C marca o item como arquivado no P5.
  - Detalhes do proc:
    - O tamanho vem de `lindex $direct_sz 0` e só conta se for `> 0`. Comparação não numérica cai no `catch`.
    - `puts` está envolto em `catch`.
- **:326-381, sucesso sem linhas `RESULT|`**:
  - Se `run_commands` devolver `success=True` mas sem nenhuma linha `RESULT|` (erro de sintaxe Tcl, nsdchat devolvendo outra coisa), todos os itens ficam `unknown` com `error=""`.
  - Com isso aparecem como **"Não Logado"** e saem **pré-selecionados**: risco de rearquivar.
  - Mesmo assim, :383 registra `logger.success(...)` "concluída com sucesso".
  - Linhas `RESULT|` com menos de 3 campos são descartadas em silêncio (:334).
- **Mensagens de log do scanner, com texto exato** (útil para o plano de verbosidade). A API do logger é `logger.<nível>(msg, detalhes_str)` com dois argumentos; `logger.debug` também aparece com um só argumento (:381) e existe `logger.success`.

  | Linha | Nível | Mensagem | Detalhes |
  |---|---|---|---|
  | 131 | info | "Caminho identificado como Projeto individual…" | `path=` |
  | 138 | info | "…Raiz de Unidade…" | — |
  | 159 | info | "Varredura da raiz… N projetos" | `count=` |
  | 171 | info | "Pasta de categoria identificada…" | `category=, count=` |
  | 194 | info | "Lista final de projetos para varredura…" | `paths_count=` |
  | 247 | info | "Consulta P5 executada em modo Simulação/Mock." | — |
  | 321 | warning | "Falha ao executar consulta de índices no P5." | `output=<stdout inteiro>` |
  | 345 | error | erro por item (ramo morto) | — |
  | 362 | info | "P5 Consulta: '<pasta>' -> INDEXED, Bytes=…, Fitas='…'" | — |
  | 367 | info | "…NÃO ENCONTRADO NO CATÁLOGO (status=…)" | — |
  | 381 | debug | "P5 saída nsdchat: <linha>" | — |
  | 383 | success | conclusão da consulta | `indexed_count=` |
  | 420 | debug | erro no cálculo de estatísticas | `exception=` |
  | 662-665 | success | "Varredura e comparação concluídas para N pastas." | `p5_indexed=, in_sheet=` |

- **:397-418, `get_quick_folder_stats`**:
  - O filtro `ignored_names` também se aplica a **arquivos**: um arquivo chamado `cache` é ignorado.
  - Arquivos ocultos (começados por `.`) não são contados.
  - Symlinks, sejam de arquivo ou de diretório, **não são contados nem seguidos**.
  - A pasta raiz é a profundidade 0. Subpastas até a profundidade 4 são listadas e seus arquivos contados; diretórios na profundidade 5 não são abertos.
  - O `except` por entrada só captura `OSError`. Qualquer outra exceção interrompe a varredura inteira e devolve a contagem **parcial** acumulada até ali, com apenas um `logger.debug`.
- **:469-474, estrutura interna `sheet_entry`**: `{"status", "job_id", "date", "size"}`, todos `str`.
- **:457-459, campos sem `pd.notna`**: o caminho e o status não passam por `pd.notna`.
  - Um NaN no caminho (fallback CSV) vira a string `"nan"` e entra como chave, desde que o status seja válido.
  - **O status não é normalizado com NFC.** Um "Concluído" em NFD não casa com `("concluido","concluído")` (:552).
- **Colunas duplicadas ou vazias**:
  - `pd.DataFrame(data, columns=headers)` aceita cabeçalhos duplicados ou vazios. O Sheets costuma trazer várias colunas com cabeçalho `""`.
  - Se `cols[0..4]` tiver nome repetido, `row[col]` devolve uma `Series` e `str(Series)` gera lixo em silêncio.
  - O risco existe tanto no scanner (:457-463) quanto no `main`, porque o acesso é por posição via nome de coluna.
- **:476, linhas da planilha sem status**: ficam fora dos mapas. O item aparece como `in_sheet=False` e "Não Cadastrado", sai pré-selecionado e a inserção cria uma **linha duplicada** (a original existe, só não tem status). O caminho delas também não é usado para mapear Job ID.
- **:589-590, sub-ramo omitido**: planilha "concluído"/"logado" **sem** Job ID e sem volumes resulta em `p5_status_str = "Logado"`. A regex :587 também remove parênteses no início e no fim do Job ID.
- **:611-613, item não logado**: `archive_date` e `lto_tape` vêm da planilha mesmo quando o item não está logado. `archive_size_bytes` fica `0`.
- **Separador de caminho**: além de :341, também dependem do separador do sistema operacional:
  - `folder_name` (:641, `os.path.basename(lp.rstrip("\\/"))`);
  - a mensagem de progresso (:529, `os.path.basename(lp)`).

  No Linux, um caminho com `\` mostra o caminho inteiro nesses dois lugares.
- **:625, condição de "P5 Offline"**: dentro de `is_final_logged`, `p5_status_str` sempre começa com "Logado". Na prática, a condição se reduz a `bool(p5_err)`.

**spreadsheet_reader.py**

- **:14, docstring da classe**: o log central é o `ingest.log`.
- **:43, dado pessoal em log**: em caso de sucesso, registra o `client_email` da conta de serviço.
- **:46, chamada completa do fallback**: é `gspread.oauth(scopes=scopes, credentials_filename=creds_file)`, com os scopes. Se o arquivo for uma conta de serviço inválida para OAuth, essa chamada lança exceção e `authenticate` inteiro devolve `False` (:59-61).
- **:53, OAuth sem arquivo**: usa o caminho padrão do gspread para credenciais e token (fora da configuração do app).
- **:56, cliente sem aba**: se `open_by_key` ou `worksheet` falhar depois de autenticar, `self.client` fica preenchido, `self.sheet` fica `None` e a função devolve `False`.
- **:35, :57, :72, :86, :90, :93, ID da planilha nos logs**: todas essas linhas gravam o `spreadsheet_id` no log. As linhas 90 e 93 gravam a **URL completa**, que contém o ID. Isso pesa no plano de log e privacidade.
- **:67-68, `read_data` sem `sheet`**: chama `authenticate()` a cada leitura, o que pode abrir o navegador. Se falhar, vai **direto** ao fallback CSV, sem repetir a tentativa.
- **:141, estados de status conhecidos**: o docstring de `get_status_of_row` cita `'Logado'`, `'Pausa'` e `'Concluído'` como estados que o usuário pode definir durante o lote. `'Pausa'` não aparece no relatório.
- **:106-114 e :147-155, cache de coluna**: `_status_col_idx` é compartilhado entre `update_status` e `get_status_of_row` e nunca é invalidado. Se a coluna for movida com o app aberto, as gravações vão para a coluna errada.
- **:125-129, busca por caminho**: `update_status` sem número de linha grava **só a primeira** linha que casar. Quando não acha, registra `logger.warning("Caminho '…' não foi localizado…")` com `searched_rows`.
- **:189-201, `validate_data`**: não tenta autenticar e não tem `try`. Registra no log os 3 primeiros nomes de coluna.
- **:211-217, `find_next_available_row`**: devolve `2` se `sheet` continuar `None` depois de autenticar, ou se a planilha tiver no máximo uma linha.
- **:250-251, `append_autologagem_rows` com lista vazia**: devolve `(True, 0, "Nenhum item selecionado para inserção.")`.
- **:267-268, fallback para `size_gb`**: na prática é morto, porque o scanner sempre fornece `size_bytes` como `int`.
- **:289-298, comportamento da inserção**:
  - Só chama `add_rows` quando `end_row > sheet.row_count`.
  - Registra o range `A{start}:H{end}`.
  - Mensagem de sucesso exata: `"N linha(s) adicionada(s) com sucesso à planilha (Linha X[ a Y]) com status 'AutoLogagem'."`
  - Mensagem de falha: `"Falha ao inserir linhas na planilha: <exc>"`.

## 2. ERROS

- **"`from datetime import datetime` dentro do método (:259)" listado entre as redundâncias do scanner**: está errado. Em `scanner.py:259` não existe import; o scanner importa `datetime` no topo (:4). O import local está em **`spreadsheet_reader.py:259`**, dentro de `append_autologagem_rows`. Lá ele não é redundante, porque o módulo não importa `datetime` no topo.
- **"Arquivos soltos nunca entram na lista, só diretórios"**: está errado. Um caminho digitado é devolvido como está quando:
  - `expand_subdirs=False` (:126-127);
  - é reconhecido como projeto, porque tem `\d{6}_` ou `len(parts) >= 3` (:130-132);
  - não existe ou não tem subpastas (:177).

  Um arquivo digitado diretamente entra na lista e recebe `get_quick_folder_stats` igual a `(0, 0, 0.0)` (:392-393). Só a **expansão** (:142-151, :166-169) filtra por diretório.
- **Progresso 40, mensagem**: o texto real é `"Calculando tamanhos em disco para {total_items} pastas..."` (:511), e não "Calculando tamanhos...".
- **Progresso 15**: só é emitido no modo real (:309-310). Em mock (`dry_run` ou sem `writer`) o progresso vai de 10 direto para 40.
- **"Todos os métodos capturam Exception… / Na ausência de sheet, todos tentam authenticate()"**: `validate_data` não faz nenhuma das duas coisas, e `find_next_available_row` devolve `int` (2 ou `len+1`), não `False` nem `None`.
- **"Se o tamanho der 0 e houver Job ID… o status também vira indexed"**: o status só é alterado se ainda estiver vazio (`if {$st eq ""}`, :293). O efeito relevante, que o relatório não cita, é que isso faz um caminho **sem** handle no catálogo ser considerado indexado.
- **Índice, `query_p5_indexing`**: "Em modo mock devolve dados simulados". Além disso, o mock depende do texto do caminho P5 (`cliente_b` ou `concluido`), e o modo real usa o caminho **devolvido** pelo P5 como chave dos resultados (:349, :372).
