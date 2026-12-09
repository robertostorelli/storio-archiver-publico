"""Códigos de log: o que src/ usa está no catálogo, o catálogo está no documento e nada sobra sem uso.

O catálogo é a soma de `logs/codes.py` com os `logs/codes_<área>.py` (lido já somado, de `CODES`). O
documento é `docs/plano-de-log.md`, que traz a tabela de todos os códigos entre dois marcadores. Para
regravar essa tabela depois de acrescentar um código, rode na raiz do repositório:

    python -m tests.arquitetura.test_codigos_de_log --gravar
"""

from __future__ import annotations

import ast
import importlib
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from ._comum import ARQUIVOS, ROOT, local, rel, relatorio, tree

DOCUMENTO = ROOT / "docs" / "plano-de-log.md"
DOCUMENTOS_QUE_CITAM = (
    DOCUMENTO,
    ROOT / "docs" / "protocolo-p5.md",
    ROOT / "docs" / "paridade-legado.md",
    ROOT / "docs" / "pendencias.md",
    ROOT / "CHANGELOG.md",
)
INICIO = "<!-- catalogo:inicio (gerado de logs/codes.py; não edite à mão) -->"
FIM = "<!-- catalogo:fim -->"
COMO_REGRAVAR = "rode `python -m tests.arquitetura.test_codigos_de_log --gravar` na raiz do repositório."
FORMATO = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)+")  # o mesmo de logs/formatters.py, com ao menos um hífen
NIVEIS = ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")
METODOS = {nome.lower() for nome in NIVEIS}
SEM_NIVEL_NO_NOME = {"legacy": "info", "notice": "info", "timed": "debug"}  # padrão quando o nível não vem

# Códigos do catálogo que ainda não são emitidos. Chave: código; valor: justificativa (obrigatória).
# Exceção que não é mais necessária (o código passou a ser usado ou saiu do catálogo) faz o teste falhar.
SEM_USO: dict[str, str] = {}

# Códigos cujo nível muda conforme o resultado, por decisão do legado. Chave: código; valor: o motivo.
NIVEL_VARIAVEL: dict[str, str] = {
    "FLOW-FINAL-STATUS": "main.py:367 registra em SUCCESS quando o job deu certo e em ERROR quando falhou",
}


def catalogo() -> dict[str, dict[str, str]]:
    """Devolve o catálogo somado (logs/codes.py mais os logs/codes_<área>.py), lido do próprio pacote."""
    origem = str(ROOT / "src")
    if origem not in sys.path:
        sys.path.insert(0, origem)
    return dict(importlib.import_module("storio_archiver.logs.codes").CODES)


def prefixos(codigos: dict[str, dict[str, str]]) -> set[str]:
    """Devolve os prefixos do catálogo (APP, P5, SHEETS...), que identificam um texto como código de log."""
    return {codigo.split("-")[0] for codigo in codigos}


def e_arquivo_de_catalogo(path: Path) -> bool:
    """Diz se o arquivo é o catálogo ou um pedaço dele (logs/codes.py e logs/codes_<área>.py)."""
    return rel(path) == "logs/codes.py" or rel(path).startswith("logs/codes_")


def arquivos_de_uso() -> list[Path]:
    """Lista os arquivos do pacote onde um código pode ser usado (todos, menos o catálogo)."""
    return [path for path in ARQUIVOS if not e_arquivo_de_catalogo(path)]


def chamadas_com_codigo(path: Path) -> Iterator[tuple[ast.Call, ast.expr]]:
    """Percorre as chamadas do arquivo que passam `code=...`: (chamada, valor do argumento)."""
    for node in ast.walk(tree(path)):
        if isinstance(node, ast.Call):
            for argumento in node.keywords:
                if argumento.arg == "code":
                    yield node, argumento.value


def textos_com_cara_de_codigo(path: Path, aceitos: set[str]) -> dict[str, int]:
    """Devolve os textos do arquivo com formato de código e prefixo do catálogo: texto -> linha."""
    achados: dict[str, int] = {}
    for node in ast.walk(tree(path)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            texto = node.value
            if FORMATO.fullmatch(texto) and texto.split("-")[0] in aceitos:
                achados.setdefault(texto, node.lineno)
    return achados


def codigos_usados() -> dict[str, str]:
    """Junta os códigos usados em src/ (por `code="X"` ou por constante): código -> primeiro local."""
    aceitos = prefixos(catalogo())
    usados: dict[str, str] = {}
    for path in arquivos_de_uso():
        for chamada, valor in chamadas_com_codigo(path):
            if isinstance(valor, ast.Constant) and isinstance(valor.value, str) and valor.value:
                usados.setdefault(valor.value, local(path, chamada.lineno))
        for texto, linha in textos_com_cara_de_codigo(path, aceitos).items():
            usados.setdefault(texto, local(path, linha))
    return usados


def nivel_da_chamada(chamada: ast.Call) -> str | None:
    """Descobre o nível em que a chamada registra; devolve None quando ele não está escrito no código."""
    funcao = chamada.func
    nome = funcao.attr if isinstance(funcao, ast.Attribute) else getattr(funcao, "id", "")
    if nome in METODOS:
        return nome
    if nome == "exception":
        return "error"
    nomeados = [k.value for k in chamada.keywords if k.arg == "level"]
    candidatos = [*nomeados, *chamada.args]
    escritos = [
        valor.value.lower()
        for valor in candidatos
        if isinstance(valor, ast.Constant) and isinstance(valor.value, str) and valor.value.lower() in METODOS
    ]
    if len(escritos) == 1:
        return escritos[0]
    if not escritos and all(isinstance(valor, ast.Constant) for valor in candidatos):
        return SEM_NIVEL_NO_NOME.get(nome)
    return None


def tabela_do_catalogo() -> str:
    """Monta a tabela do documento: uma linha por código, em ordem alfabética, com nível e descrição."""
    linhas = ["| Código | Nível | O que registra |", "|---|---|---|"]
    for codigo, ficha in sorted(catalogo().items()):
        linhas.append(f"| `{codigo}` | {ficha['level']} | {ficha['pt']} |")
    return "\n".join(linhas)


def do_pacote(modulo: str) -> object:
    """Importa um módulo de storio_archiver.logs ou .config (sem efeito colateral, pela regra 4)."""
    catalogo()  # garante src/ no caminho de import
    return importlib.import_module(f"storio_archiver.{modulo}")


def bloco_marcado(texto: str, marcador: str) -> list[str]:
    """Devolve as linhas do bloco de código que vem logo depois do marcador `<!-- marcador -->`."""
    achado = re.search(rf"<!-- {re.escape(marcador)} -->\n```[a-z]*\n(.*?)\n```", texto, flags=re.S)
    assert achado, f"docs/plano-de-log.md perdeu o bloco marcado com <!-- {marcador} -->."
    return achado.group(1).split("\n")


def tabela_de_destinos(texto: str) -> dict[str, str]:
    """Lê a tabela "Destinos" do documento: nome do destino -> nível padrão escrito lá."""
    niveis: dict[str, str] = {}
    for linha in texto.split("## Destinos", 1)[1].split("\n## ", 1)[0].splitlines():
        celulas = [celula.strip() for celula in linha.strip().strip("|").split("|")]
        if len(celulas) >= 5 and re.fullmatch(r"`[a-z]+`", celulas[0]):
            niveis[celulas[0].strip("`")] = celulas[4]
    return niveis


def trecho_do_documento(texto: str) -> str | None:
    """Devolve o que está entre os dois marcadores do documento; None se faltar algum deles."""
    if INICIO not in texto or FIM not in texto:
        return None
    return texto.split(INICIO, 1)[1].split(FIM, 1)[0].strip("\n")


def gravar_tabela() -> None:
    """Regrava, no documento, a tabela entre os marcadores com o catálogo de agora."""
    texto = DOCUMENTO.read_text(encoding="utf-8")
    if trecho_do_documento(texto) is None:
        raise SystemExit(f"{DOCUMENTO.name} não tem os marcadores:\n{INICIO}\n{FIM}")
    antes, resto = texto.split(INICIO, 1)
    depois = resto.split(FIM, 1)[1]
    novo = f"{antes}{INICIO}\n{tabela_do_catalogo()}\n{FIM}{depois}"
    DOCUMENTO.write_text(novo, encoding="utf-8", newline="\n")
    print(f"{len(catalogo())} códigos gravados em {DOCUMENTO.relative_to(ROOT).as_posix()}")


def test_todo_codigo_usado_esta_no_catalogo() -> None:
    """Falha se src/ registrar ou guardar um código que não está no catálogo."""
    conhecidos = catalogo()
    faltas = [
        f"{onde}: {codigo}" for codigo, onde in sorted(codigos_usados().items()) if codigo not in conhecidos
    ]
    correcao = (
        "acrescente o código ao catálogo (logs/codes.py ou logs/codes_<área>.py, uma linha, em ordem "
        "alfabética) e regrave a tabela do documento: " + COMO_REGRAVAR
    )
    assert not faltas, relatorio("Código de log usado e fora do catálogo", faltas, correcao)


def test_codigo_nunca_e_montado_em_tempo_de_execucao() -> None:
    """Falha se algum `code=` for um f-string ou uma soma de textos (não dá para conferir no catálogo)."""
    montados = [
        f"{local(path, chamada.lineno)}: code={ast.unparse(valor)}"
        for path in arquivos_de_uso()
        for chamada, valor in chamadas_com_codigo(path)
        if isinstance(valor, ast.JoinedStr | ast.BinOp)
    ]
    correcao = (
        "escreva o código por extenso (ou guarde-o em uma constante de módulo) para o catálogo conferir."
    )
    assert not montados, relatorio("Código de log montado em tempo de execução", montados, correcao)


def test_todo_codigo_do_catalogo_tem_uso() -> None:
    """Falha se o catálogo tiver código que src/ não usa, fora das exceções justificadas."""
    usados = codigos_usados()
    sobras = [codigo for codigo in sorted(catalogo()) if codigo not in usados and codigo not in SEM_USO]
    correcao = (
        "apague o código do catálogo (e regrave a tabela do documento) ou, se ele está reservado para "
        'um marco futuro, acrescente "CÓDIGO": "justificativa" em SEM_USO, neste arquivo de teste.'
    )
    assert not sobras, relatorio("Código do catálogo sem uso em src/", sobras, correcao)


def test_excecoes_tem_justificativa_e_ainda_sao_necessarias() -> None:
    """Falha se uma exceção estiver sem justificativa, fora do catálogo ou já puder sair da lista."""
    conhecidos, usados = catalogo(), codigos_usados()
    problemas = [f"{codigo}: justificativa vazia" for codigo, motivo in SEM_USO.items() if not motivo.strip()]
    problemas += [f"{codigo}: não está mais no catálogo" for codigo in SEM_USO if codigo not in conhecidos]
    problemas += [f"{codigo}: já é usado em {usados[codigo]}" for codigo in SEM_USO if codigo in usados]
    problemas += [f"{codigo}: não está no catálogo" for codigo in NIVEL_VARIAVEL if codigo not in conhecidos]
    correcao = "ajuste SEM_USO ou NIVEL_VARIAVEL em tests/arquitetura/test_codigos_de_log.py."
    assert not problemas, relatorio("Exceção de código de log inválida", problemas, correcao)


def test_catalogo_tem_formato_nivel_e_descricao() -> None:
    """Falha se um código fugir do formato, tiver nível desconhecido ou descrição vazia em um idioma."""
    problemas = []
    for codigo, ficha in sorted(catalogo().items()):
        if not FORMATO.fullmatch(codigo):
            problemas.append(f"{codigo}: formato inválido (use MAIÚSCULAS-COM-HIFEN, sem acento)")
        if ficha.get("level") not in NIVEIS:
            problemas.append(f"{codigo}: nível {ficha.get('level')!r} desconhecido")
        vazios = [idioma for idioma in ("pt", "en") if not str(ficha.get(idioma, "")).strip()]
        problemas += [f"{codigo}: descrição vazia em {idioma!r}" for idioma in vazios]
    correcao = "corrija a entrada no catálogo (logs/codes.py ou logs/codes_<área>.py)."
    assert not problemas, relatorio("Entrada inválida no catálogo de códigos", problemas, correcao)


def test_codigo_e_registrado_no_nivel_do_catalogo() -> None:
    """Falha se uma chamada registrar o código em nível diferente do que o catálogo (e o documento) diz."""
    conhecidos = catalogo()
    erros = []
    for path in arquivos_de_uso():
        for chamada, valor in chamadas_com_codigo(path):
            if not (isinstance(valor, ast.Constant) and valor.value in conhecidos):
                continue
            nivel = nivel_da_chamada(chamada)
            esperado = conhecidos[valor.value]["level"].lower()
            if nivel is not None and nivel != esperado and valor.value not in NIVEL_VARIAVEL:
                onde = local(path, chamada.lineno)
                erros.append(
                    f"{onde}: {valor.value} sai em {nivel.upper()}, o catálogo diz {esperado.upper()}"
                )
    correcao = (
        "acerte o nível da chamada ou o do catálogo (e regrave a tabela do documento). Se o nível muda "
        'conforme o resultado, acrescente "CÓDIGO": "motivo" em NIVEL_VARIAVEL, neste arquivo de teste.'
    )
    assert not erros, relatorio("Código registrado em nível diferente do catálogo", erros, correcao)


def test_documento_traz_o_catalogo_inteiro() -> None:
    """Falha se a tabela de códigos de docs/plano-de-log.md não for igual ao catálogo de agora."""
    assert DOCUMENTO.exists(), "docs/plano-de-log.md não existe."
    trecho = trecho_do_documento(DOCUMENTO.read_text(encoding="utf-8"))
    assert trecho is not None, f"docs/plano-de-log.md perdeu os marcadores do catálogo:\n{INICIO}\n{FIM}"
    no_documento = set(re.findall(r"^\| `([A-Z0-9-]+)` \|", trecho, flags=re.M))
    conhecidos = set(catalogo())
    faltando = sorted(conhecidos - no_documento)
    sobrando = sorted(no_documento - conhecidos)
    diferencas = [f"falta no documento: {codigo}" for codigo in faltando]
    diferencas += [f"está no documento e saiu do catálogo: {codigo}" for codigo in sobrando]
    if not diferencas and trecho != tabela_do_catalogo():
        diferencas = ["nível ou descrição de algum código mudou no catálogo"]
    assert not diferencas, relatorio(
        "Tabela de códigos desatualizada no documento", diferencas, COMO_REGRAVAR
    )


def codigos_citados(texto: str, aceitos: set[str]) -> set[str]:
    """Devolve os códigos de log citados entre crases em um texto (só os de prefixo do catálogo)."""
    citados = re.findall(r"`([A-Z0-9]+(?:-[A-Z0-9]+)+)`", texto)
    return {codigo for codigo in citados if codigo.split("-")[0] in aceitos}


def test_documento_explica_cada_prefixo() -> None:
    """Falha se um prefixo do catálogo (APP, P5, SCAN...) não estiver na lista de prefixos do documento."""
    texto = DOCUMENTO.read_text(encoding="utf-8")
    lista = texto.split(INICIO, 1)[0].split("Prefixos:", 1)[-1].split("\n\n", 1)[0]
    faltas = [prefixo for prefixo in sorted(prefixos(catalogo())) if f"`{prefixo}`" not in lista]
    correcao = 'acrescente o prefixo ao parágrafo "Prefixos:" de docs/plano-de-log.md.'
    assert not faltas, relatorio("Prefixo de código sem explicação no documento", faltas, correcao)


def test_todo_codigo_citado_nos_documentos_existe() -> None:
    """Falha se um documento citar, entre crases, um código de log que não está no catálogo."""
    conhecidos = catalogo()
    aceitos = prefixos(conhecidos)
    erros = []
    for documento in DOCUMENTOS_QUE_CITAM:
        if documento.is_file():
            citados = codigos_citados(documento.read_text(encoding="utf-8"), aceitos)
            erros += [f"{documento.name}: {codigo}" for codigo in sorted(citados - set(conhecidos))]
    correcao = "corrija o código no documento (ou acrescente-o ao catálogo, se ele passou a existir)."
    assert not erros, relatorio("Código de log citado em documento e fora do catálogo", erros, correcao)


def test_documento_traz_a_regex_oficial_da_linha() -> None:
    """Falha se a regex escrita no documento não for a de logs.formatters.INGEST_LINE_RE."""
    oficial = do_pacote("logs.formatters").INGEST_LINE_RE.pattern  # type: ignore[attr-defined]
    escrita = bloco_marcado(DOCUMENTO.read_text(encoding="utf-8"), "regex-ingest")
    assert escrita == [oficial], (
        "A regex da linha do ingest.log em docs/plano-de-log.md está diferente da oficial.\n"
        f"Como corrigir: copie para o bloco <!-- regex-ingest --> exatamente:\n{oficial}"
    )


def test_exemplos_do_documento_casam_com_a_regex() -> None:
    """Falha se um exemplo de linha do ingest.log no documento não casar com a regex oficial."""
    regex = do_pacote("logs.formatters").INGEST_LINE_RE  # type: ignore[attr-defined]
    conhecidos = catalogo()
    exemplos = bloco_marcado(DOCUMENTO.read_text(encoding="utf-8"), "exemplos-ingest")
    problemas = []
    for linha in exemplos:
        achado = regex.match(linha)
        if achado is None:
            problemas.append(f"não casa com a regex: {linha[:90]}")
        elif achado.group("code") and achado.group("code") not in conhecidos:
            problemas.append(f"código fora do catálogo: {achado.group('code')}")
    assert len(exemplos) >= 5 and not problemas, relatorio(
        "Exemplo de linha do ingest.log inválido no documento",
        problemas or ["o bloco <!-- exemplos-ingest --> tem menos de 5 linhas"],
        "corrija o exemplo no bloco <!-- exemplos-ingest --> de docs/plano-de-log.md.",
    )


def test_documento_lista_os_campos_do_jsonl() -> None:
    """Falha se um campo fixo do JSONL ou uma chave de contexto não estiver no documento."""
    texto = DOCUMENTO.read_text(encoding="utf-8")
    secao = texto.split("## Campos do JSONL", 1)[1].split("\n## ", 1)[0]
    fixos = do_pacote("logs.formatters").BASE_KEYS  # type: ignore[attr-defined]
    contexto = do_pacote("logs.context").CONTEXT_KEYS  # type: ignore[attr-defined]
    na_tabela = re.findall(r"^\| `([a-z_]+)` \|", secao, flags=re.M)
    faltas = [f"chave de contexto: {nome}" for nome in contexto if f"`{nome}`" not in secao]
    if tuple(na_tabela) != tuple(fixos):
        faltas.append(f"a tabela de campos fixos deveria ser, nesta ordem: {', '.join(fixos)}")
    correcao = 'acerte a seção "Campos do JSONL" de docs/plano-de-log.md (campos de logs/formatters.py).'
    assert not faltas, relatorio("Campo do JSONL fora do documento", faltas, correcao)


def test_documento_traz_os_niveis_padrao_de_cada_destino() -> None:
    """Falha se o nível padrão de um destino no documento não for o do código."""
    configuracao = do_pacote("config.model").Settings  # type: ignore[attr-defined]
    montagem = do_pacote("logs.setup")
    esperado = {
        "ingest": configuracao.log_level_ingest,
        "jsonl": configuracao.log_level_jsonl,
        "transcript": configuracao.log_level_transcript,
        "screen": montagem.SCREEN_LEVEL,  # type: ignore[attr-defined]
        "console": montagem.CONSOLE_LEVEL,  # type: ignore[attr-defined]
    }
    escrito = tabela_de_destinos(DOCUMENTO.read_text(encoding="utf-8"))
    assert escrito == esperado, (
        f"Níveis padrão no documento: {escrito}; no código: {esperado}.\n"
        'Como corrigir: acerte a coluna "Nível padrão" da tabela "Destinos" de docs/plano-de-log.md.'
    )


def test_documento_traz_os_numeros_dos_niveis() -> None:
    """Falha se a tabela "Níveis" do documento não tiver cada nível com o número do código."""
    niveis = do_pacote("logs.levels").LEVELS  # type: ignore[attr-defined]
    texto = DOCUMENTO.read_text(encoding="utf-8")
    secao = texto.split("## Níveis", 1)[1].split("\n## ", 1)[0]
    escrito = {
        nome: int(numero) for nome, numero in re.findall(r"^\| ([A-Z]+) \| (\d+) \|", secao, flags=re.M)
    }
    assert escrito == dict(niveis), (
        f"Níveis no documento: {escrito}; no código: {dict(niveis)}.\n"
        'Como corrigir: acerte a tabela "Níveis" de docs/plano-de-log.md.'
    )


if __name__ == "__main__":
    if "--gravar" not in sys.argv[1:]:
        raise SystemExit("Uso: python -m tests.arquitetura.test_codigos_de_log --gravar")
    gravar_tabela()
