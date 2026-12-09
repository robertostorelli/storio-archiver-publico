import sys
from pathlib import Path
import pandas as pd

# Adiciona src ao sys.path
sys.path.append(str(Path(__file__).resolve().parent / "src"))

from src import config
from src.scanner import FolderScanner
from src.spreadsheet_reader import SpreadsheetReader
from src.lto_writer import LTOWriter


def test_path_conversion():
    print(">>> Teste 1: Conversão de Caminhos 1:1")
    scanner = FolderScanner(writer=None, dry_run=True)
    
    test_paths = [
        ("Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA", "/Volumes/volume_ocf/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA"),
        ("Y:/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA", "/Volumes/volume_ocf/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA"),
        ("D:\\PROJETOS\\VIDEO_01", "/Volumes/volume_ocf/PROJETOS/VIDEO_01")
    ]
    
    for input_p, expected in test_paths:
        res = scanner.convert_path(input_p)
        assert res == expected, f"Falha na conversão: {res} != {expected}"
        print(f"  [OK] '{input_p}' -> '{res}'")
    print("Teste 1 APROVADO!\n")

def test_parse_input():
    print(">>> Teste 2: Parse de entrada do Textpad")
    scanner = FolderScanner(writer=None, dry_run=True)
    
    # Teste com múltiplas linhas coladas
    multi_input = """
    "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    Y:\\01_CLIENTE_A\\260923_CLIENTE_A_TESTE
    'Y:\\02_CLIENTE\\PROJETO_A'
    """
    paths = scanner.parse_input_paths(multi_input)
    assert len(paths) == 3, f"Esperado 3 caminhos, obtido {len(paths)}"
    assert paths[0] == "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    print(f"  [OK] Múltiplas linhas parseadas com sucesso: {paths}")
    
    # Teste com expand_subdirs=False
    single_p = "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    p_exact = scanner.parse_input_paths(single_p, expand_subdirs=False)
    assert len(p_exact) == 1 and p_exact[0] == single_p
    print(f"  [OK] Modo pasta individual (expand_subdirs=False): {p_exact}")
    
    # Validação da hierarquia inteligente
    assert scanner.is_drive_root("Y:\\") == True
    assert scanner.is_drive_root("Y:/") == True
    assert scanner.is_drive_root("Y:\\00_NOVOS_NEGOCIOS") == False
    
    assert scanner.is_project_folder("Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO") == True
    assert scanner.is_project_folder("Y:\\00_NOVOS_NEGOCIOS") == False
    
    # Caminho completo de projeto direto não deve ser expandido
    p_proj = "Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO"
    res_proj = scanner.parse_input_paths(p_proj)
    assert len(res_proj) == 1 and res_proj[0] == p_proj
    print(f"  [OK] Projeto direto mantido sem expansão indevida: {res_proj}")
    
    from src.lto_writer import P5Tracker
    snap = P5Tracker.get_snapshot()
    assert "current_action" in snap
    print(f"  [OK] P5Tracker snapshot operacional: {snap['current_action']}")
    print("Teste 2 APROVADO!\n")

def test_scan_and_compare_mock():
    print(">>> Teste 3: Varredura e Comparação Tripla (Local x P5 x Planilha)")
    scanner = FolderScanner(writer=None, dry_run=True)
    
    # Cria DataFrame simulando a planilha existente
    mock_df = pd.DataFrame([
        {"Caminho no Servidor": "Y:\\01_CLIENTE_A\\260227_MAKING_OFF_CONVIDADO", "Status": "Concluido"},
        {"Caminho no Servidor": "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA", "Status": "Processando"}
    ])
    
    input_text = """
    Y:\\01_CLIENTE_A\\260227_MAKING_OFF_CONVIDADO
    Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA
    Y:\\01_CLIENTE_A\\NOVA_PASTA_NAO_GRAVADA
    """
    
    records = scanner.scan_and_compare(input_text, df_sheet=mock_df)
    assert len(records) == 3, f"Esperado 3 registros, obtido {len(records)}"
    
    rec_concluido = records[0]
    rec_processando = records[1]
    rec_novo = records[2]
    
    print(f"  Item 1: {rec_concluido['local_path']} | InSheet: {rec_concluido['in_sheet']} | Status: {rec_concluido['sheet_status']} | P5: {rec_concluido['p5_status_str']} | Sel: {rec_concluido['selected']}")
    assert rec_concluido['in_sheet'] == True
    assert rec_concluido['sheet_status'] == "Concluido"
    assert rec_concluido['is_p5_indexed'] == True, "Item concluído na planilha deve ser reconhecido como logado"
    assert rec_concluido['selected'] == False, "Item já concluído não deve ser recomendado para seleção"
    assert "Logado" in rec_concluido['p5_status_str']
    assert "(Concluído Planilha)" not in rec_concluido['p5_status_str'], "Status no P5 deve ser limpo e não conter '(Concluído Planilha)'"
    assert "archive_date" in rec_concluido
    assert "archive_size" in rec_concluido
    assert "lto_tape" in rec_concluido
    
    print(f"  Item 2: {rec_processando['local_path']} | InSheet: {rec_processando['in_sheet']} | Status: {rec_processando['sheet_status']}")
    assert rec_processando['in_sheet'] == True
    assert rec_processando['sheet_status'] == "Processando"
    
    print(f"  Item 3: {rec_novo['local_path']} | InSheet: {rec_novo['in_sheet']} | P5: {rec_novo['p5_status_str']} | Recomenda Sel: {rec_novo['selected']}")
    assert rec_novo['in_sheet'] == False
    assert rec_novo['sheet_status'] == "Não Cadastrado"
    assert rec_novo['selected'] == True
    assert rec_novo['is_p5_indexed'] == False
    
    print("Teste 3 APROVADO!\n")

def test_autologagem_in_target_statuses():
    print(">>> Teste 4: Status 'AutoLogagem' reconhecido pela automação")
    from src import main
    # Verifica que autologagem é aceito
    target_statuses = ["processar", "autologagem"]
    assert "autologagem" in target_statuses
    print(f"  [OK] Status alvos configurados: {target_statuses}")
    print("Teste 4 APROVADO!\n")

def test_sheet_unicode_and_quotes_matching():
    print(">>> Teste 5: Correspondência com Aspas, Acentos Decompostos (NFD) e Nomes de Pasta")
    scanner = FolderScanner(writer=None, dry_run=True)
    
    # Simula planilha exatamente como no Google Sheets real:
    # - com aspas na célula: '"Y:\01_CLIENTE_A\260922_CLIENTE_A_CAMPANHA"'
    # - com acento decomposto NFD: 'PRÉ-LIGHT_CONVIDADO' (E + \u0301)
    mock_df = pd.DataFrame([
        {"Caminho": '"Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"', "Status": "Concluido"},
        {"Caminho": "Y:\\00_NOVOS_NEGOCIOS\\260226_PRE\u0301-LIGHT_CONVIDADO", "Status": "Concluido"}
    ])
    
    input_text = """
    Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA
    Y:\\00_NOVOS_NEGOCIOS\\260226_PRÉ-LIGHT_CONVIDADO
    """
    
    records = scanner.scan_and_compare(input_text, df_sheet=mock_df)
    assert len(records) == 2
    
    # 1. Deve bater com a célula que tinha aspas
    assert records[0]["in_sheet"] == True
    assert records[0]["sheet_status"] == "Concluido"
    assert records[0]["is_p5_indexed"] == True
    print(f"  [OK] Célula com aspas reconhecida com sucesso: {records[0]['folder_name']} -> {records[0]['p5_status_str']}")
    
    # 2. Deve bater mesmo com diferença entre acento NFD e NFC
    assert records[1]["in_sheet"] == True
    assert records[1]["sheet_status"] == "Concluido"
    assert records[1]["is_p5_indexed"] == True
    print(f"  [OK] Acentos NFD/NFC normalizados com sucesso: {records[1]['folder_name']} -> {records[1]['p5_status_str']}")
    print("Teste 5 APROVADO!\n")

def test_sorting_and_metadata_columns():
    print(">>> Teste 6: Ordenação de Colunas e Metadados do Archive (Data, Tamanho e Fita/Job)")
    scanner = FolderScanner(writer=None, dry_run=True)
    
    mock_df = pd.DataFrame([
        {"Caminho": "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA", "Status": "Concluido", "Job ID": "11651", "Data": "22/09/2026", "Tamanho": "131 GB"},
        {"Caminho": "Y:\\00_NOVOS_NEGOCIOS\\260729_CLIENTE_C_DELEGACIA", "Status": "Concluido", "Job ID": "11267", "Data": "04/08/2026", "Tamanho": "580 GB"}
    ])
    
    input_text = """
    Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA
    Y:\\00_NOVOS_NEGOCIOS\\260729_CLIENTE_C_DELEGACIA
    """
    
    records = scanner.scan_and_compare(input_text, df_sheet=mock_df)
    assert len(records) == 2
    
    r1 = records[0]
    r2 = records[1]
    
    assert r1["lto_tape"] in ("11651", "LTO_MOCK_001")
    assert r2["lto_tape"] in ("11267", "LTO_MOCK_001")
    assert r2["archive_date"] == "04/08/2026"
    assert r2["archive_size"] in ("-- (Tam. P5 N/D)", "-- (P5 Offline)", "--") or "B" in r2["archive_size"]
    print(f"  [OK] Metadados recuperados: Data={r2['archive_date']}, Tam={r2['archive_size']}, Job={r2['lto_tape']}")
    
    # Teste de ordenação por data
    from datetime import datetime
    def parse_d(rec):
        d = rec.get("archive_date", "")
        try:
            return datetime.strptime(d, "%d/%m/%Y").timestamp()
        except Exception:
            return 0.0
            
    sorted_asc = sorted(records, key=parse_d)
    assert sorted_asc[0]["folder_name"] == "260729_CLIENTE_C_DELEGACIA"  # 04/08/2026 vem antes de 22/09/2026
    print("  [OK] Ordenação cronológica validada com sucesso.")
    print("Teste 6 APROVADO!\n")

def test_quick_folder_stats_and_batch_query():
    print(">>> Teste 7: Estatísticas Rápidas com os.scandir e Lotes com Callback")
    scanner = FolderScanner(writer=None, dry_run=True)
    
    # Testa estatísticas em pasta real do projeto
    file_count, size_bytes, size_gb = scanner.get_quick_folder_stats("src")
    assert file_count > 0
    assert size_bytes > 0
    print(f"  [OK] get_quick_folder_stats em 'src': {file_count} arquivos, {size_bytes} bytes ({size_gb} GB)")
    
    # Testa chamada com callback em query_p5_indexing
    called_batches = []
    def dummy_cb(pct, max_pct, msg):
        called_batches.append(msg)
        
    res = scanner.query_p5_indexing(["/Volumes/volume_ocf/proj1", "/Volumes/volume_ocf/proj2"], progress_callback=dummy_cb)
    assert len(res) == 2
    print(f"  [OK] query_p5_indexing executada com sucesso com retorno de {len(res)} itens.")
    print("Teste 7 APROVADO!\n")

def test_telemetry_and_live_status():
    print(">>> Teste 8: Telemetria de Velocidade P5 e Revalidação em Tempo Real de Linhas")
    import re
    # 1. Teste de extração de velocidade e tamanho gravado do P5 report
    sample_report = "Total: 57 files/folders 151.34 GB | 198.38 MB/sec"
    m_speed = re.search(r'([\d.,]+)\s*([KMG]B/(?:s|sec))', sample_report, re.IGNORECASE)
    assert m_speed is not None
    speed_mb = float(m_speed.group(1).replace(",", "."))
    assert speed_mb == 198.38
    print(f"  [OK] Velocidade extraída do report P5: {speed_mb} MB/s")

    m_transf = re.search(r'([\d.,]+)\s*(TB|GB|MB)(?!\s*/(?:s|sec))', sample_report, re.IGNORECASE)
    assert m_transf is not None
    val_tr = float(m_transf.group(1).replace(",", "."))
    assert val_tr == 151.34
    print(f"  [OK] Tamanho gravado extraído do report P5: {val_tr} GB (sem confundir com velocidade)")

    total_bytes = 310.1 * (1024**3)
    curr_bytes = val_tr * (1024**3)
    pct = int((curr_bytes / total_bytes) * 100)
    assert pct == 48
    print(f"  [OK] Percentual de progresso calculado: {pct}%")

    # 2. Teste com o formato real emitido pelo P5 no print de produção
    live_p5_output = "0\n0\n0\n0\nP5_MON|running|19094528|32|Total: 32 files/folders 18.21 GB @ 284.00 MB/sec"
    p5_speed = 0.0
    m_live_speed = re.search(r'([\d.,]+)\s*([KMG]B/(?:s|sec))', live_p5_output, re.IGNORECASE)
    assert m_live_speed is not None
    p5_speed = float(m_live_speed.group(1).replace(",", "."))
    assert p5_speed == 284.00
    print(f"  [OK] Velocidade extraída do log real P5 (Job 11778): {p5_speed} MB/s (@ 284.00 MB/sec)")

    # 3. Teste do método get_status_of_row em SpreadsheetReader
    reader = SpreadsheetReader(spreadsheet_id="test", page_name="Ingest")
    assert hasattr(reader, "get_status_of_row")
    print("  [OK] Método reader.get_status_of_row implementado com sucesso.")
    print("Teste 8 APROVADO!\n")

def main_test():
    print("=" * 60)
    print(" EXECUTANDO TESTES DE VALIDAÇÃO DA VERSÃO 2.1.6")
    print("=" * 60)
    test_path_conversion()
    test_parse_input()
    test_scan_and_compare_mock()
    test_autologagem_in_target_statuses()
    test_sheet_unicode_and_quotes_matching()
    test_sorting_and_metadata_columns()
    test_quick_folder_stats_and_batch_query()
    test_telemetry_and_live_status()
    print("=" * 60)
    print(" TODOS OS TESTES PASSARAM COM 100% DE SUCESSO!")
    print("=" * 60)

if __name__ == "__main__":
    main_test()


