"""Códigos estáveis de log da varredura (SCAN-*), somados ao catálogo em codes.py."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


SCANNER_CODES: dict[str, dict[str, str]] = {
    "SCAN-CATALOG-CALL": _info("DEBUG", "Consulta ao catálogo enviada ao P5.", "Catalog query sent to P5."),
    "SCAN-CATALOG-ENTRY-ERROR": _info("ERROR", "O P5 devolveu erro para a pasta.", "P5 returned an error."),
    "SCAN-CATALOG-EXTRA": _info(
        "DEBUG", "Resposta de caminho não pedido.", "Answer for an unrequested path."
    ),
    "SCAN-CATALOG-FAIL": _info("WARNING", "A consulta ao catálogo falhou.", "The catalog query failed."),
    "SCAN-CATALOG-INDEXED": _info("INFO", "Pasta achada no catálogo do P5.", "Folder found in the catalog."),
    "SCAN-CATALOG-LINE": _info("TRACE", "Linha RESULT interpretada.", "RESULT line parsed."),
    "SCAN-CATALOG-MOCK": _info("INFO", "Consulta ao catálogo simulada.", "Simulated catalog query."),
    "SCAN-CATALOG-NOT-FOUND": _info("INFO", "Pasta fora do catálogo do P5.", "Folder not in the catalog."),
    "SCAN-CATALOG-OK": _info("SUCCESS", "Consulta ao catálogo concluída.", "Catalog query finished."),
    "SCAN-CATALOG-OUTPUT": _info("DEBUG", "Linha solta da saída do nsdchat.", "Loose nsdchat output line."),
    "SCAN-CATALOG-SHORT": _info("DEBUG", "Linha RESULT incompleta ignorada.", "Short RESULT line skipped."),
    "SCAN-CLOSE-FAIL": _info("DEBUG", "Falha ao fechar o cliente P5.", "Failed to close the P5 client."),
    "SCAN-DONE": _info("SUCCESS", "Varredura e comparação concluídas.", "Scan and comparison finished."),
    "SCAN-EXPORT": _info("DEBUG", "CSV da varredura montado.", "Scan CSV built."),
    "SCAN-INPUT-DUPLICATE": _info("DEBUG", "Caminhos repetidos retirados.", "Duplicate paths removed."),
    "SCAN-INPUT-EMPTY": _info("WARNING", "Nenhum caminho válido no texto.", "No valid path in the text."),
    "SCAN-INPUT-PARSED": _info("INFO", "Lista final de pastas montada.", "Final folder list built."),
    "SCAN-PROGRESS": _info("TRACE", "Progresso da varredura.", "Scan progress."),
    "SCAN-RECORD": _info("TRACE", "Registro da pasta montado.", "Folder record built."),
    "SCAN-RESOLVE-CATEGORY": _info("INFO", "Pasta de categoria expandida.", "Category folder expanded."),
    "SCAN-RESOLVE-CATEGORY-FAIL": _info("WARNING", "Categoria sem acesso.", "Category not accessible."),
    "SCAN-RESOLVE-DECISION": _info("TRACE", "Regra de resolução escolhida.", "Resolution rule chosen."),
    "SCAN-RESOLVE-KEPT": _info("DEBUG", "Caminho mantido como item único.", "Path kept as a single item."),
    "SCAN-RESOLVE-LOCAL": _info("TRACE", "Caminho local consultado no disco.", "Local path checked on disk."),
    "SCAN-RESOLVE-NAME-TOO-LONG": _info(
        "DEBUG", "Nome longo demais; tratado como inexistente.", "Name too long; treated as missing."
    ),
    "SCAN-RESOLVE-PROJECT": _info("INFO", "Caminho tratado como projeto.", "Path treated as a project."),
    "SCAN-RESOLVE-ROOT": _info("INFO", "Raiz de unidade em varredura.", "Scanning a drive root."),
    "SCAN-RESOLVE-ROOT-DONE": _info("INFO", "Projetos da raiz encontrados.", "Root projects found."),
    "SCAN-RESOLVE-ROOT-FAIL": _info("ERROR", "Falha ao listar a raiz.", "Failed to list the root."),
    "SCAN-RESOLVE-SUBDIRS-FAIL": _info("WARNING", "Falha ao listar subpastas.", "Failed to list subfolders."),
    "SCAN-RUN-FAIL": _info("ERROR", "A varredura falhou.", "The scan failed."),
    "SCAN-SELECT": _info("DEBUG", "Seleção da varredura alterada.", "Scan selection changed."),
    "SCAN-SHEET-INDEX": _info("DEBUG", "Índice da planilha montado.", "Spreadsheet index built."),
    "SCAN-SHEET-ROW-SKIP": _info("TRACE", "Linha da planilha fora do índice.", "Sheet row left out."),
    "SCAN-SORT": _info("DEBUG", "Tabela da varredura ordenada.", "Scan table sorted."),
    "SCAN-STATS-FAIL": _info("DEBUG", "Erro ao medir a pasta.", "Error while measuring the folder."),
    "SCAN-STATS-ITEM": _info("TRACE", "Pasta medida no disco.", "Folder measured on disk."),
    "SCAN-STATS-MISSING": _info("TRACE", "Pasta não existe no disco.", "Folder is not on disk."),
    "SCAN-STATS-POOL-FALLBACK": _info(
        "DEBUG", "Pool falhou; medição em sequência.", "Pool failed; serial run."
    ),
    "SCAN-STEP": _info("DEBUG", "Início ou fim de uma etapa da varredura.", "Start or end of a scan step."),
    "SCAN-TRACKER-ACTION": _info("TRACE", "Ação do rastreador P5 trocada.", "P5 tracker action changed."),
}
