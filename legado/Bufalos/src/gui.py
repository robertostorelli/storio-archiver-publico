import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import threading
import queue
import time
import sys
import re
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

# Adiciona o diretório atual ao sys.path para garantir as importações corretas
sys.path.append(str(Path(__file__).resolve().parent))

from logger import logger
import config
from main import run_backup_flow
from scanner import FolderScanner
from spreadsheet_reader import SpreadsheetReader
from lto_writer import LTOWriter, P5Tracker

class BufalosLTOApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bufalos LTO Archiver - Painel de Controle e AutoLogagem")
        
        # Geometria padronizada para tela Full HD (1920x1080) com centralização automática
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        
        # Padrão amplo (1320x820) para acomodar todos os botões e colunas sem necessidade de redimensionar
        win_w = 1320 if screen_w >= 1360 else max(1080, min(screen_w - 40, 1280))
        win_h = 820 if screen_h >= 900 else max(680, min(screen_h - 80, 780))
        
        pos_x = max(0, (screen_w - win_w) // 2)
        pos_y = max(0, (screen_h - win_h) // 2)
        
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(1080, 680)
        self.root.configure(bg="#1e1e2e")
        self.root.resizable(True, True)
        
        self.queue = queue.Queue()
        
        self.running_thread = None
        self.scan_thread = None
        self.total_items = 0
        self.success_count = 0
        self.error_count = 0
        self.start_time = 0
        
        # Dados do Scanner e Controle de Ordenação
        self.scan_results: List[Dict[str, Any]] = []
        self.sort_column = None
        self.sort_descending = False
        self.tree_headings = {
            "sel": "[✓] Sel",
            "folder": "Pasta / Projeto",
            "p5_status": "Status no P5",
            "sheet_status": "Status na Planilha",
            "archive_date": "Data Archive",
            "archive_size": "Tam. Archive",
            "tape": "Fita / Job",
            "size": "Tam. Origem",
            "path": "Caminho Completo (Windows)"
        }
        
        self.setup_styles()
        self.create_widgets()
        
        # Registra callback no logger central para receber notificações de log
        logger.set_gui_callback(self.gui_log_handler)
        
        self.poll_queue()
        
        # Inicia automaticamente a gravação em modo monitoramento se o agendador estiver ativo
        self.root.after(800, self.auto_start_if_scheduler)

    def auto_start_if_scheduler(self):
        if self.var_scheduler_enabled.get() and not self.running_thread:
            self.log_message("[AGENDADOR 24/7] O agendador está ATIVO. O sistema entrou automaticamente em modo de vigilância e gravação LTO sem necessidade de clicar em 'Iniciar Gravação Real'.", "success")
            self.start_process(dry_run=False, auto_triggered=True)

    def create_time_mask(self, string_var: tk.StringVar):
        def on_change(*args):
            s = string_var.get()
            digits = ''.join(c for c in s if c.isdigit())
            if len(digits) > 4:
                digits = digits[:4]
            if len(digits) >= 2:
                hh = int(digits[:2])
                if hh > 23:
                    digits = "23" + digits[2:]
            if len(digits) == 4:
                mm = int(digits[2:4])
                if mm > 59:
                    digits = digits[:2] + "59"
            if len(digits) > 2:
                formatted = f"{digits[:2]}:{digits[2:]}"
            else:
                formatted = digits
            if formatted != s:
                string_var.set(formatted)
            if len(formatted) == 5 and hasattr(self, 'ent_sched_start') and hasattr(self, 'ent_sched_end'):
                self.save_scheduler_times()
        string_var.trace_add("write", on_change)

    def gui_log_handler(self, log_line: str, level: str):
        """Callback acionado pelo IngestLogger para enviar logs para a fila da GUI."""
        self.queue.put(("LOGGER_LINE", {"line": log_line, "level": level}))

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        bg_dark = "#1e1e2e"
        bg_card = "#252538"
        bg_tab = "#181825"
        fg_light = "#cdd6f4"
        accent_blue = "#89b4fa"
        accent_green = "#a6e3a1"
        accent_yellow = "#f9e2af"
        accent_red = "#f38ba8"
        
        style.configure(".", background=bg_dark, foreground=fg_light, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg_dark)
        
        # Notebook (Abas)
        style.configure("TNotebook", background=bg_dark, borderwidth=0)
        style.configure("TNotebook.Tab", background=bg_card, foreground=fg_light, font=("Segoe UI", 10, "bold"), padding=[16, 6])
        style.map("TNotebook.Tab", background=[("selected", "#313244"), ("active", "#45475a")], foreground=[("selected", accent_blue)])
        
        style.configure("Card.TFrame", background=bg_card, relief="flat")
        style.configure("CardTitle.TLabel", font=("Segoe UI", 11, "bold"), foreground=accent_blue, background=bg_card)
        style.configure("CardLabel.TLabel", font=("Segoe UI", 10), foreground="#a6adc8", background=bg_card)
        style.configure("CardValue.TLabel", font=("Segoe UI", 11, "bold"), foreground=fg_light, background=bg_card)
        
        style.configure("Header.TLabel", font=("Segoe UI", 16, "bold"), foreground=accent_blue, background=bg_dark)
        style.configure("Subheader.TLabel", font=("Segoe UI", 9, "italic"), foreground="#a6adc8", background=bg_dark)
        
        style.configure("Card.TCheckbutton", font=("Segoe UI", 10, "bold"), foreground=accent_blue, background=bg_card)
        style.map("Card.TCheckbutton", background=[("active", bg_card)], foreground=[("active", "#b4befe")])
        
        style.configure("SchedLabel.TLabel", font=("Segoe UI", 11, "bold"), foreground="#ffffff", background=bg_card)
        style.configure("Sched.TCheckbutton", font=("Segoe UI", 11, "bold"), foreground="#a6e3a1", background=bg_card)
        style.map("Sched.TCheckbutton", background=[("active", bg_card)], foreground=[("active", "#b4befe")])

        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), background=accent_blue, foreground=bg_dark)
        style.map("Primary.TButton", background=[("active", "#b4befe")])
        
        style.configure("Success.TButton", font=("Segoe UI", 10, "bold"), background=accent_green, foreground=bg_dark)
        style.map("Success.TButton", background=[("active", "#bbf2b6")])

        style.configure("Live.TButton", font=("Segoe UI", 10, "bold"), background=accent_red, foreground=bg_dark)
        style.map("Live.TButton", background=[("active", "#f2cdcd")])
        
        style.configure("Secondary.TButton", font=("Segoe UI", 10), background="#313244", foreground=fg_light)
        style.map("Secondary.TButton", background=[("active", "#45475a")])
        
        style.configure("TProgressbar", thickness=16, troughcolor="#313244", background=accent_green)
        style.configure("Scan.Horizontal.TProgressbar", thickness=12, troughcolor="#313244", background=accent_blue)

        # Treeview Styles
        style.configure("Treeview", background="#181825", foreground=fg_light, fieldbackground="#181825", font=("Segoe UI", 9), rowheight=24)
        style.configure("Treeview.Heading", background="#313244", foreground=accent_blue, font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", "#45475a")], foreground=[("selected", "#ffffff")])

    def create_widgets(self):
        # Cabeçalho Geral
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill="x", padx=20, pady=(12, 6))
        
        header_left = ttk.Frame(header_frame)
        header_left.pack(side="left", fill="x", expand=True)

        title_label = ttk.Label(header_left, text="BUFALOS LTO ARCHIVER", style="Header.TLabel")
        title_label.pack(anchor="w")
        subtitle_label = ttk.Label(header_left, text="Automação de Arquivamento LTO via Archiware P5 & Integração Google Sheets (v2.1.6)", style="Subheader.TLabel")
        subtitle_label.pack(anchor="w")

        if config.DEBUG:
            btn_inspect_header = ttk.Button(
                header_frame,
                text="🖥️ Ver Comandos P5 em Tempo Real",
                style="Primary.TButton",
                command=self.open_p5_inspector_window
            )
            btn_inspect_header.pack(side="right", padx=(10, 0), pady=4)
        
        # Abas Principais (Notebook)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=20, pady=(5, 10))
        
        self.tab_archiver = ttk.Frame(self.notebook)
        self.tab_autolog = ttk.Frame(self.notebook)
        
        self.notebook.add(self.tab_archiver, text="  Gravação & Monitoramento LTO  ")
        self.notebook.add(self.tab_autolog, text="  Varredura & AutoLogagem  ")
        
        self.create_archiver_tab(self.tab_archiver)
        self.create_autolog_tab(self.tab_autolog)

    def create_archiver_tab(self, parent):
        config_frame = ttk.Frame(parent, style="Card.TFrame")
        config_frame.pack(fill="x", padx=10, pady=8)
        
        config_inner = ttk.Frame(config_frame, style="Card.TFrame")
        config_inner.pack(padx=15, pady=8, fill="both")
        
        ttk.Label(config_inner, text="Configurações Carregadas", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        
        ttk.Label(config_inner, text="P5 Server (IP):", style="CardLabel.TLabel").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Label(config_inner, text=config.P5_IP, style="CardValue.TLabel").grid(row=1, column=1, sticky="w", padx=(5, 20), pady=2)
        
        ttk.Label(config_inner, text="Volume de Destino:", style="CardLabel.TLabel").grid(row=1, column=2, sticky="w", pady=2)
        ttk.Label(config_inner, text=config.P5_VOLUME, style="CardValue.TLabel").grid(row=1, column=3, sticky="w", padx=5, pady=2)
        
        ttk.Label(config_inner, text="Conexão SSH:", style="CardLabel.TLabel").grid(row=2, column=0, sticky="w", pady=2)
        ssh_status_text = f"Ativa ({config.SSH_USER}@{config.SSH_HOST})" if config.USE_SSH else "Inativa (Local / AWSock)"
        ttk.Label(config_inner, text=ssh_status_text, style="CardValue.TLabel").grid(row=2, column=1, sticky="w", padx=(5, 20), pady=2)
        
        ttk.Label(config_inner, text="Página da Planilha:", style="CardLabel.TLabel").grid(row=2, column=2, sticky="w", pady=2)
        ttk.Label(config_inner, text=config.SPREADSHEET_PAGE, style="CardValue.TLabel").grid(row=2, column=3, sticky="w", padx=5, pady=2)
        
        ttk.Label(config_inner, text="Planilha ID:", style="CardLabel.TLabel").grid(row=3, column=0, sticky="w", pady=2)
        ttk.Label(config_inner, text=f"{config.SPREADSHEET_ID[:25]}...", style="CardValue.TLabel").grid(row=3, column=1, sticky="w", padx=(5, 20), pady=2)
        
        self.var_processar_logado = tk.BooleanVar(value=config.PROCESSAR_LOGADO)
        self.chk_processar_logado = ttk.Checkbutton(
            config_inner,
            text="Processar Logado",
            variable=self.var_processar_logado,
            command=self.on_toggle_processar_logado,
            style="Card.TCheckbutton"
        )
        self.chk_processar_logado.grid(row=3, column=2, columnspan=2, sticky="w", padx=5, pady=2)
        
        self.var_scheduler_enabled = tk.BooleanVar(value=config.SCHEDULER_ENABLED)
        self.chk_scheduler = ttk.Checkbutton(
            config_inner,
            text="Agendador Ativo",
            variable=self.var_scheduler_enabled,
            command=self.on_toggle_scheduler,
            style="Sched.TCheckbutton"
        )
        self.chk_scheduler.grid(row=4, column=0, sticky="w", pady=4)

        sched_time_frame = ttk.Frame(config_inner, style="Card.TFrame")
        sched_time_frame.grid(row=4, column=1, columnspan=3, sticky="w", padx=(5, 5), pady=4)

        ttk.Label(sched_time_frame, text="De:", style="SchedLabel.TLabel").pack(side="left", padx=(0, 5))
        self.var_sched_start = tk.StringVar(value=config.SCHEDULER_START)
        self.create_time_mask(self.var_sched_start)
        self.ent_sched_start = tk.Entry(sched_time_frame, textvariable=self.var_sched_start, width=6, font=("Segoe UI", 10, "bold"), bg="#313244", fg="#ffffff", insertbackground="#ffffff", bd=2, relief="solid", justify="center")
        self.ent_sched_start.pack(side="left", padx=(0, 8))
        self.ent_sched_start.bind("<FocusOut>", self.on_sched_time_changed)
        self.ent_sched_start.bind("<Return>", self.on_sched_time_changed)

        ttk.Label(sched_time_frame, text="Até:", style="SchedLabel.TLabel").pack(side="left", padx=(0, 5))
        self.var_sched_end = tk.StringVar(value=config.SCHEDULER_END)
        self.create_time_mask(self.var_sched_end)
        self.ent_sched_end = tk.Entry(sched_time_frame, textvariable=self.var_sched_end, width=6, font=("Segoe UI", 10, "bold"), bg="#313244", fg="#ffffff", insertbackground="#ffffff", bd=2, relief="solid", justify="center")
        self.ent_sched_end.pack(side="left", padx=(0, 8))
        self.ent_sched_end.bind("<FocusOut>", self.on_sched_time_changed)
        self.ent_sched_end.bind("<Return>", self.on_sched_time_changed)

        self.btn_save_sched = ttk.Button(sched_time_frame, text="Salvar Horário", style="Secondary.TButton", command=self.save_scheduler_times)
        self.btn_save_sched.pack(side="left")
        
        self.status_frame = ttk.Frame(parent, style="Card.TFrame")
        self.status_frame.pack(fill="x", padx=10, pady=5)
        
        status_inner = ttk.Frame(self.status_frame, style="Card.TFrame")
        status_inner.pack(padx=15, pady=8, fill="both")
        
        self.lbl_current_item_title = ttk.Label(status_inner, text="Item Atual: Nenhum em execução", style="CardTitle.TLabel")
        self.lbl_current_item_title.pack(anchor="w", pady=(0, 3))
        
        self.lbl_status_msg = ttk.Label(status_inner, text="Aguardando início do processo...", style="CardLabel.TLabel")
        self.lbl_status_msg.pack(anchor="w", pady=(0, 8))
        
        self.progress_bar = ttk.Progressbar(status_inner, mode="determinate", style="TProgressbar")
        self.progress_bar.pack(fill="x", pady=(0, 10))
        
        stats_grid = ttk.Frame(status_inner, style="Card.TFrame")
        stats_grid.pack(fill="x")
        
        ttk.Label(stats_grid, text="Progresso Geral", style="CardLabel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 25))
        self.lbl_overall_progress = ttk.Label(stats_grid, text="0 / 0 (0%)", style="CardValue.TLabel")
        self.lbl_overall_progress.grid(row=1, column=0, sticky="w", padx=(0, 25))
        
        ttk.Label(stats_grid, text="Tamanho / Arquivos", style="CardLabel.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 25))
        self.lbl_files_scanned = ttk.Label(stats_grid, text="-- / --", style="CardValue.TLabel")
        self.lbl_files_scanned.grid(row=1, column=1, sticky="w", padx=(0, 25))
        
        ttk.Label(stats_grid, text="Velocidade de Gravação", style="CardLabel.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 25))
        self.lbl_write_speed = ttk.Label(stats_grid, text="0.0 MB/s", style="CardValue.TLabel")
        self.lbl_write_speed.grid(row=1, column=2, sticky="w", padx=(0, 25))
        
        ttk.Label(stats_grid, text="Tempo Restante (ETA)", style="CardLabel.TLabel").grid(row=0, column=3, sticky="w")
        self.lbl_eta = ttk.Label(stats_grid, text="Aguardando...", style="CardValue.TLabel")
        self.lbl_eta.grid(row=1, column=3, sticky="w")
        
        control_frame = ttk.Frame(parent)
        control_frame.pack(fill="x", padx=10, pady=5)
        
        self.btn_dryrun = ttk.Button(control_frame, text="Simular Gravação (Dry Run)", style="Primary.TButton", command=self.start_dryrun)
        if config.DEBUG:
            self.btn_dryrun.pack(side="left", padx=(0, 10))
        
        self.btn_live = ttk.Button(control_frame, text="Iniciar Gravação Real (LIVE)", style="Live.TButton", command=self.start_live)
        self.btn_live.pack(side="left")
        
        self.btn_cancel = ttk.Button(control_frame, text="Fechar", style="Secondary.TButton", command=self.root.quit)
        self.btn_cancel.pack(side="right")
        
        log_frame = ttk.Frame(parent)
        log_frame.pack(fill="both", expand=True, padx=10, pady=(6, 10))
        
        ttk.Label(log_frame, text="Console de Logs (ingest.log)", style="Subheader.TLabel").pack(anchor="w", pady=(0, 3))
        
        self.log_area = scrolledtext.ScrolledText(
            log_frame,
            bg="#181825",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            font=("Consolas", 9),
            wrap=tk.WORD,
            bd=0,
            highlightthickness=0
        )
        self.log_area.pack(fill="both", expand=True)
        
        self.log_area.tag_config("info", foreground="#cdd6f4")
        self.log_area.tag_config("warning", foreground="#f9e2af")
        self.log_area.tag_config("error", foreground="#f38ba8")
        self.log_area.tag_config("success", foreground="#a6e3a1")
        self.log_area.tag_config("debug", foreground="#89b4fa")

    def create_autolog_tab(self, parent):
        """
        Cria a aba dedicada à Varredura, Comparação com P5/Planilha e AutoLogagem.
        """
        top_frame = ttk.Frame(parent, style="Card.TFrame")
        top_frame.pack(fill="x", padx=10, pady=6)
        
        top_inner = ttk.Frame(top_frame, style="Card.TFrame")
        top_inner.pack(fill="both", padx=15, pady=8)
        
        ttk.Label(top_inner, text="Entrada de Pastas para Comparação (Textpad)", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(
            top_inner,
            text="Cole uma pasta base (ex: Y:\\01_CLIENTE_A) para varrer todas as subpastas, ou cole caminhos diretos linha a linha.",
            style="CardLabel.TLabel"
        ).pack(anchor="w", pady=(2, 6))
        
        # Textpad de Entrada
        self.txt_scan_input = scrolledtext.ScrolledText(
            top_inner,
            height=4,
            bg="#181825",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            font=("Consolas", 10),
            bd=1,
            relief="solid"
        )
        self.txt_scan_input.pack(fill="x", pady=(0, 6))
        
        # Opções de Varredura
        options_frame = ttk.Frame(top_inner, style="Card.TFrame")
        options_frame.pack(fill="x", pady=(0, 6))

        self.var_expand_subdirs = tk.BooleanVar(value=True)
        self.chk_expand_subdirs = ttk.Checkbutton(
            options_frame,
            text="Varrer subpastas de 1º nível (Pasta Raiz/Mãe)",
            variable=self.var_expand_subdirs,
            style="Card.TCheckbutton"
        )
        self.chk_expand_subdirs.pack(side="left")

        lbl_hint = ttk.Label(
            options_frame,
            text="• Marcado: lista cada subpasta contida (ex: Y:\\01_CLIENTE_A).  • Desmarcado: trata o caminho exatamente como a pasta do projeto.",
            style="Subheader.TLabel"
        )
        lbl_hint.pack(side="left", padx=(10, 0))

        # Botões de Ação da Entrada
        input_btn_frame = ttk.Frame(top_inner, style="Card.TFrame")
        input_btn_frame.pack(fill="x")
        
        self.btn_scan = ttk.Button(input_btn_frame, text="🔍 Escanear e Comparar com P5 e Planilha", style="Primary.TButton", command=self.start_scan_and_compare)
        self.btn_scan.pack(side="left", padx=(0, 8))
        
        self.btn_paste = ttk.Button(input_btn_frame, text="Colar da Área de Transferência", style="Secondary.TButton", command=self.paste_from_clipboard)
        self.btn_paste.pack(side="left", padx=(0, 8))
        
        self.btn_clear_input = ttk.Button(input_btn_frame, text="Limpar", style="Secondary.TButton", command=self.clear_scan_input)
        self.btn_clear_input.pack(side="left", padx=(0, 8))

        self.btn_view_p5_autolog = ttk.Button(input_btn_frame, text="🖥️ Ver Comandos P5", style="Secondary.TButton", command=self.open_p5_inspector_window)
        if config.DEBUG:
            self.btn_view_p5_autolog.pack(side="right")

        # Barra de Progresso e Status do Scanner
        self.lbl_scan_status = ttk.Label(top_inner, text="Pronto para escanear.", style="CardLabel.TLabel")
        self.lbl_scan_status.pack(anchor="w", pady=(6, 2))
        
        self.scan_progress_bar = ttk.Progressbar(top_inner, mode="determinate", style="Scan.Horizontal.TProgressbar")
        self.scan_progress_bar.pack(fill="x", pady=(0, 2))

        # Card da Tabela de Resultados
        table_frame = ttk.Frame(parent, style="Card.TFrame")
        table_frame.pack(fill="both", expand=True, padx=10, pady=6)
        
        table_inner = ttk.Frame(table_frame, style="Card.TFrame")
        table_inner.pack(fill="both", expand=True, padx=15, pady=8)
        
        ttk.Label(table_inner, text="Resultado da Comparação & Seleção para AutoLogagem", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 4))
        
        # Treeview com Scrollbars
        tree_container = ttk.Frame(table_inner)
        tree_container.pack(fill="both", expand=True)
        
        columns = ("sel", "folder", "p5_status", "sheet_status", "archive_date", "archive_size", "tape", "size", "path")
        self.tree_scan = ttk.Treeview(tree_container, columns=columns, show="headings", selectmode="browse")
        
        # Configura cabeçalhos com suporte a clique para ordenação
        for col_id, heading_text in self.tree_headings.items():
            self.tree_scan.heading(col_id, text=heading_text, command=lambda c=col_id: self.sort_by_column(c))
        
        self.tree_scan.column("sel", width=55, anchor="center", stretch=False)
        self.tree_scan.column("folder", width=230, anchor="w")
        self.tree_scan.column("p5_status", width=145, anchor="center")
        self.tree_scan.column("sheet_status", width=115, anchor="center")
        self.tree_scan.column("archive_date", width=110, anchor="center")
        self.tree_scan.column("archive_size", width=135, anchor="e")
        self.tree_scan.column("tape", width=110, anchor="center")
        self.tree_scan.column("size", width=135, anchor="e")
        self.tree_scan.column("path", width=250, anchor="w")
        
        vsb = ttk.Scrollbar(tree_container, orient="vertical", command=self.tree_scan.yview)
        hsb = ttk.Scrollbar(tree_container, orient="horizontal", command=self.tree_scan.xview)
        self.tree_scan.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        
        self.tree_scan.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_container.grid_rowconfigure(0, weight=1)
        tree_container.grid_columnconfigure(0, weight=1)
        
        # Tags de cores para o Treeview
        self.tree_scan.tag_configure("indexed", foreground="#a6e3a1")       # Verde
        self.tree_scan.tag_configure("not_indexed", foreground="#f9e2af")   # Amarelo
        self.tree_scan.tag_configure("error", foreground="#f38ba8")         # Vermelho
        self.tree_scan.tag_configure("in_sheet", foreground="#89b4fa")      # Azul
        self.tree_scan.tag_configure("selected_row", background="#2a2b3d")
        
        self.tree_scan.bind("<Button-1>", self.on_tree_click)
        self.tree_scan.bind("<Double-1>", self.on_tree_double_click)

        # Barra Inferior de Ações e Inserção
        action_bar = ttk.Frame(table_inner, style="Card.TFrame")
        action_bar.pack(fill="x", pady=(8, 0))
        
        self.btn_sel_unlogged = ttk.Button(action_bar, text="Selecionar Não Logadas no P5", style="Secondary.TButton", command=self.select_unlogged_p5)
        self.btn_sel_unlogged.pack(side="left", padx=(0, 6))

        self.btn_sel_unsheeted = ttk.Button(action_bar, text="Selecionar Não Cadastradas", style="Secondary.TButton", command=self.select_not_in_sheet)
        self.btn_sel_unsheeted.pack(side="left", padx=(0, 6))

        self.btn_sel_all = ttk.Button(action_bar, text="Marcar Todas", style="Secondary.TButton", command=lambda: self.set_all_selected(True))
        self.btn_sel_all.pack(side="left", padx=(0, 6))

        self.btn_desel_all = ttk.Button(action_bar, text="Desmarcar Todas", style="Secondary.TButton", command=lambda: self.set_all_selected(False))
        self.btn_desel_all.pack(side="left", padx=(0, 10))

        self.btn_export_csv = ttk.Button(action_bar, text="📄 Exportar CSV", style="Secondary.TButton", command=self.export_scan_to_csv)
        self.btn_export_csv.pack(side="left", padx=(0, 15))

        self.lbl_selection_summary = ttk.Label(action_bar, text="Selecionadas: 0 / 0", style="CardTitle.TLabel")
        self.lbl_selection_summary.pack(side="left")

        # Botão Principal de Adição na Planilha (Status AutoLogagem)
        self.btn_add_to_sheet = ttk.Button(
            action_bar,
            text="✨ Adicionar Selecionadas na Planilha (Status: AutoLogagem)",
            style="Success.TButton",
            command=self.add_selected_to_spreadsheet
        )
        self.btn_add_to_sheet.pack(side="right")

    def paste_from_clipboard(self):
        try:
            cb_text = self.root.clipboard_get()
            self.txt_scan_input.insert(tk.END, cb_text + "\n")
        except Exception:
            pass

    def clear_scan_input(self):
        self.txt_scan_input.delete("1.0", tk.END)

    def on_tree_click(self, event):
        region = self.tree_scan.identify_region(event.x, event.y)
        if region == "cell":
            col = self.tree_scan.identify_column(event.x)
            item_id = self.tree_scan.identify_row(event.y)
            if col == "#1" and item_id:
                self.toggle_row_selection(item_id)

    def on_tree_double_click(self, event):
        item_id = self.tree_scan.focus()
        if item_id:
            self.toggle_row_selection(item_id)

    def toggle_row_selection(self, item_id: str):
        try:
            idx = int(item_id)
            if 0 <= idx < len(self.scan_results):
                rec = self.scan_results[idx]
                rec["selected"] = not rec.get("selected", False)
                self.update_tree_row(idx)
                self.update_selection_counters()
        except Exception:
            pass

    def sort_by_column(self, col: str):
        """
        Ordena os resultados pela coluna clicada, alternando entre ascendente e descendente,
        com indicador visual de seta no cabeçalho.
        """
        if not self.scan_results:
            return
            
        if self.sort_column == col:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = col
            self.sort_descending = False
            
        arrow = " ▼" if self.sort_descending else " ▲"
        
        # Atualiza os cabeçalhos das colunas
        for c, title in self.tree_headings.items():
            if c == col:
                self.tree_scan.heading(c, text=f"{title}{arrow}")
            else:
                self.tree_scan.heading(c, text=title)
                
        def sort_key(rec):
            if col == "sel":
                return 1 if rec.get("selected") else 0
            elif col == "folder":
                return rec.get("folder_name", "").lower()
            elif col == "p5_status":
                return rec.get("p5_status_str", "").lower()
            elif col == "sheet_status":
                return rec.get("sheet_status", "").lower()
            elif col == "archive_date":
                d_str = rec.get("archive_date", "")
                if not d_str or d_str == "--":
                    return 0.0
                for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                    try:
                        return datetime.strptime(d_str.strip(), fmt).timestamp()
                    except Exception:
                        pass
                return 0.0
            elif col == "archive_size":
                return int(rec.get("archive_size_bytes", 0) or 0)
            elif col == "tape":
                return str(rec.get("lto_tape", "")).lower()
            elif col == "size":
                return int(rec.get("size_bytes", 0) or 0)
            elif col == "path":
                return rec.get("local_path", "").lower()
            return ""

        self.scan_results.sort(key=sort_key, reverse=self.sort_descending)
        self.refresh_treeview_from_results()

    def refresh_treeview_from_results(self):
        """Re-renderiza todos os itens do Treeview mantendo a posição de scroll."""
        yview = self.tree_scan.yview()
        
        for item in self.tree_scan.get_children():
            self.tree_scan.delete(item)
            
        for idx, rec in enumerate(self.scan_results):
            sel_symbol = "[✓]" if rec.get("selected") else "[  ]"
            if rec.get("is_p5_indexed"):
                tag = "indexed"
            elif "Erro" in rec.get("p5_status_str", ""):
                tag = "error"
            else:
                tag = "not_indexed"
                
            self.tree_scan.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    sel_symbol,
                    rec.get("folder_name", ""),
                    rec.get("p5_status_str", ""),
                    rec.get("sheet_status", ""),
                    rec.get("archive_date", "--"),
                    rec.get("archive_size", "--"),
                    rec.get("lto_tape", "--"),
                    rec.get("size", "--"),
                    rec.get("local_path", "")
                ),
                tags=(tag,)
            )
        try:
            self.tree_scan.yview_moveto(yview[0])
        except Exception:
            pass
        self.update_selection_counters()

    def update_tree_row(self, idx: int):
        rec = self.scan_results[idx]
        sel_symbol = "[✓]" if rec.get("selected") else "[  ]"
        if rec.get("is_p5_indexed"):
            tag = "indexed"
        elif "Erro" in rec.get("p5_status_str", ""):
            tag = "error"
        else:
            tag = "not_indexed"
        self.tree_scan.item(
            str(idx),
            values=(
                sel_symbol,
                rec.get("folder_name", ""),
                rec.get("p5_status_str", ""),
                rec.get("sheet_status", ""),
                rec.get("archive_date", "--"),
                rec.get("archive_size", "--"),
                rec.get("lto_tape", "--"),
                rec.get("size", "--"),
                rec.get("local_path", "")
            ),
            tags=(tag,)
        )

    def set_all_selected(self, selected: bool):
        for idx, rec in enumerate(self.scan_results):
            rec["selected"] = selected
            self.update_tree_row(idx)
        self.update_selection_counters()

    def toggle_all_selection(self):
        any_unselected = any(not r.get("selected") for r in self.scan_results)
        self.set_all_selected(any_unselected)

    def select_unlogged_p5(self):
        for idx, rec in enumerate(self.scan_results):
            rec["selected"] = not rec.get("is_p5_indexed", False)
            self.update_tree_row(idx)
        self.update_selection_counters()

    def select_not_in_sheet(self):
        for idx, rec in enumerate(self.scan_results):
            rec["selected"] = not rec.get("in_sheet", False)
            self.update_tree_row(idx)
        self.update_selection_counters()

    def update_selection_counters(self):
        total = len(self.scan_results)
        selected = sum(1 for r in self.scan_results if r.get("selected"))
        self.lbl_selection_summary.configure(text=f"Selecionadas: {selected} / {total}")
        if selected > 0:
            self.btn_add_to_sheet.configure(state="normal")
        else:
            self.btn_add_to_sheet.configure(state="disabled")

    def start_scan_and_compare(self):
        text_input = self.txt_scan_input.get("1.0", tk.END).strip()
        if not text_input:
            messagebox.showwarning("Entrada Vazia", "Por favor, cole uma pasta base ou caminhos de pastas a verificar.")
            return

        self.btn_scan.configure(state="disabled")
        self.btn_add_to_sheet.configure(state="disabled")
        self.scan_progress_bar["value"] = 0
        self.lbl_scan_status.configure(text="Conectando à planilha e catálogo P5...")
        
        # Limpa árvore anterior
        for item in self.tree_scan.get_children():
            self.tree_scan.delete(item)
        self.scan_results = []

        expand_subdirs = self.var_expand_subdirs.get()

        def worker():
            try:
                reader = SpreadsheetReader(
                    spreadsheet_id=config.SPREADSHEET_ID,
                    page_name=config.SPREADSHEET_PAGE,
                    credentials_path=config.GOOGLE_CREDS_PATH
                )
                df_sheet = reader.read_data()

                p5_config = {
                    "ip": config.P5_IP,
                    "user": config.P5_USER,
                    "password": config.P5_PASSWORD,
                    "volume": config.P5_VOLUME,
                    "nsdchat_path": config.NSDCHAT_PATH,
                    "use_ssh": config.USE_SSH,
                    "ssh_host": config.SSH_HOST,
                    "ssh_port": config.SSH_PORT,
                    "ssh_user": config.SSH_USER,
                    "ssh_password": config.SSH_PASSWORD,
                    "ssh_key_path": config.SSH_KEY_PATH,
                    "ssh_use_sudo": config.SSH_USE_SUDO,
                    "ssh_use_awsock": config.SSH_USE_AWSOCK,
                    "ssh_nsdchat_path": config.SSH_NSDCHAT_PATH
                }
                writer = LTOWriter(p5_config=p5_config, dry_run=False)
                try:
                    scanner = FolderScanner(writer=writer, dry_run=False)

                    def prog_cb(pct, max_pct, msg):
                        self.queue.put(("SCAN_PROGRESS", {"pct": pct, "msg": msg}))

                    results = scanner.scan_and_compare(text_input, df_sheet=df_sheet, progress_callback=prog_cb, expand_subdirs=expand_subdirs)
                    self.queue.put(("SCAN_COMPLETE", {"results": results}))
                finally:
                    try:
                        writer.close()
                    except Exception:
                        pass
            except Exception as e:
                logger.error(f"Erro durante varredura e comparação: {e}", f"exception={str(e)}")
                self.queue.put(("SCAN_ERROR", {"error": str(e)}))

        self.scan_thread = threading.Thread(target=worker, daemon=True)
        self.scan_thread.start()

    def add_selected_to_spreadsheet(self):
        selected_items = [r for r in self.scan_results if r.get("selected")]
        if not selected_items:
            messagebox.showinfo("Nenhuma Seleção", "Nenhuma pasta foi selecionada para inserção.")
            return

        confirm = messagebox.askyesno(
            "Confirmação de Inclusão",
            f"Deseja adicionar {len(selected_items)} pasta(s) à planilha com status 'AutoLogagem'?\n\n"
            "Elas ficarão disponíveis para o fluxo automático de gravação."
        )
        if not confirm:
            return

        self.btn_add_to_sheet.configure(state="disabled")
        self.lbl_scan_status.configure(text=f"Inserindo {len(selected_items)} linhas na planilha...")

        def worker():
            try:
                reader = SpreadsheetReader(
                    spreadsheet_id=config.SPREADSHEET_ID,
                    page_name=config.SPREADSHEET_PAGE,
                    credentials_path=config.GOOGLE_CREDS_PATH
                )
                success, count, msg = reader.append_autologagem_rows(selected_items)
                self.queue.put(("INSERT_COMPLETE", {"success": success, "count": count, "msg": msg}))
            except Exception as e:
                self.queue.put(("INSERT_COMPLETE", {"success": False, "count": 0, "msg": str(e)}))

        threading.Thread(target=worker, daemon=True).start()

    def export_scan_to_csv(self):
        """
        Exporta os resultados da varredura em formato CSV padrão (delimitado por ponto e vírgula e UTF-8 com BOM).
        Também copia os dados para a área de transferência no formato compatível com colagem direta no Excel / Sheets.
        """
        if not self.scan_results:
            messagebox.showwarning("Aviso", "Nenhum resultado de varredura disponível para exportar.", parent=self.root)
            return

        selected_items = [r for r in self.scan_results if r.get("selected")]
        if selected_items:
            items_to_export = selected_items
            export_msg = f"{len(selected_items)} item(ns) selecionado(s)"
        else:
            items_to_export = self.scan_results
            export_msg = f"todos os {len(self.scan_results)} itens da varredura"

        default_filename = f"varredura_bufalos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        filepath = filedialog.asksaveasfilename(
            parent=self.root,
            title=f"Exportar Varredura como CSV ({export_msg})",
            initialfile=default_filename,
            defaultextension=".csv",
            filetypes=[
                ("Arquivo CSV (*.csv)", "*.csv"),
                ("Todos os arquivos (*.*)", "*.*")
            ]
        )

        if not filepath:
            return

        headers = [
            "Pasta / Projeto",
            "Status P5",
            "Status Planilha",
            "Data Archive",
            "Tam. Archive (Bytes)",
            "Fita / Job",
            "Tam. Origem (Bytes)",
            "Arquivos",
            "Caminho Completo (Windows)",
            "Caminho P5"
        ]

        csv_rows = []
        tab_rows = []

        # Cabeçalhos
        csv_rows.append(";".join(f'"{h}"' for h in headers))
        tab_rows.append("\t".join(headers))

        for rec in items_to_export:
            archive_sz_val = str(rec.get("archive_size_bytes", 0)) if rec.get("archive_size_bytes", 0) > 0 else ""
            origem_sz_val = str(rec.get("size_bytes", 0)) if rec.get("size_bytes", 0) > 0 else ""

            row_data = [
                rec.get("folder_name", ""),
                rec.get("p5_status_str", ""),
                rec.get("sheet_status", ""),
                rec.get("archive_date", ""),
                archive_sz_val,
                rec.get("lto_tape", ""),
                origem_sz_val,
                str(rec.get("file_count", 0)),
                rec.get("local_path", ""),
                rec.get("p5_path", "")
            ]

            # CSV com delimitador ';' e escape de aspas duplas
            csv_cells = [f'"{str(c).replace(chr(34), chr(34)+chr(34))}"' for c in row_data]
            csv_rows.append(";".join(csv_cells))

            # Tabular para colagem rápida com Ctrl+V no Excel / Google Sheets
            tab_cells = [str(c).replace("\t", " ").replace("\n", " ") for c in row_data]
            tab_rows.append("\t".join(tab_cells))

        try:
            with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
                f.write("\n".join(csv_rows) + "\n")

            # Copia também para o clipboard
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append("\n".join(tab_rows))
            except Exception:
                pass

            messagebox.showinfo(
                "Exportação Concluída",
                f"Arquivo CSV salvo com sucesso!\n\n"
                f"Destino: {filepath}\n"
                f"Total exportado: {len(items_to_export)} linha(s).\n\n"
                f"📋 Os dados também foram copiados para a Área de Transferência!\n"
                f"Você pode colar diretamente (Ctrl+V) em qualquer tabela do Excel ou Google Sheets.",
                parent=self.root
            )
            self.log_message(f"[VARREDURA] {len(items_to_export)} linhas exportadas para CSV: {filepath}.", "success")
        except Exception as e:
            messagebox.showerror("Erro na Exportação", f"Falha ao salvar o arquivo CSV:\n{str(e)}", parent=self.root)
            self.log_message(f"[ERRO] Falha ao exportar CSV: {str(e)}", "error")

    def log_message(self, message: str, level: str = "info"):
        self.log_area.configure(state='normal')
        lvl_lower = level.lower()
        tag = lvl_lower if lvl_lower in ("info", "warning", "error", "success", "debug") else "info"
        self.log_area.insert(tk.END, message + "\n", tag)
        self.log_area.configure(state='disabled')
        self.log_area.see(tk.END)

    def on_toggle_processar_logado(self):
        enabled = self.var_processar_logado.get()
        config.set_processar_logado(enabled)
        log_status = "'Processar', 'AutoLogagem' e 'Logado'" if enabled else "'Processar' e 'AutoLogagem'"
        self.log_message(f"[CONFIG] Opção 'Processar Logado' alterada para: {enabled}. Status considerados: {log_status}.", "info")

    def on_toggle_scheduler(self):
        enabled = self.var_scheduler_enabled.get()
        config.set_scheduler_config(enabled=enabled)
        status_txt = "Ativado" if enabled else "Desativado"
        self.log_message(f"[CONFIG] Agendador {status_txt}. Janela: {config.SCHEDULER_START} às {config.SCHEDULER_END}.", "info")

    def on_sched_time_changed(self, event=None):
        self.save_scheduler_times()

    def save_scheduler_times(self):
        start_val = self.ent_sched_start.get().strip()
        end_val = self.ent_sched_end.get().strip()
        enabled = self.var_scheduler_enabled.get()
        if start_val and end_val:
            config.set_scheduler_config(enabled=enabled, start=start_val, end=end_val)
            self.log_message(f"[CONFIG] Horário do Agendador salvo no config.ini: {start_val} às {end_val} (Ativo: {enabled}).", "info")
        else:
            self.log_message("[CONFIG] Horário inválido fornecido para o agendador.", "warning")

    def start_dryrun(self):
        self.start_process(dry_run=True)

    def start_live(self):
        confirm = messagebox.askyesno(
            "Confirmação de Execução Real",
            "ATENÇÃO: Você está prestes a iniciar a gravação REAL no servidor LTO Archiware P5.\n\n"
            "Deseja prosseguir com a gravação LIVE?"
        )
        if confirm:
            self.start_process(dry_run=False)

    def start_process(self, dry_run: bool, auto_triggered: bool = False):
        self.btn_dryrun.configure(state="disabled")
        self.btn_live.configure(state="disabled")
        
        start_val = self.ent_sched_start.get().strip()
        end_val = self.ent_sched_end.get().strip()
        if start_val and end_val:
            config.set_scheduler_config(enabled=self.var_scheduler_enabled.get(), start=start_val, end=end_val)
        
        self.log_area.configure(state='normal')
        self.log_area.delete('1.0', tk.END)
        self.log_area.configure(state='disabled')
        
        self.total_items = 0
        self.success_count = 0
        self.error_count = 0
        self.start_time = time.time()
        self.progress_bar["value"] = 0
        self.lbl_overall_progress.configure(text="0 / 0 (0%)")
        self.lbl_eta.configure(text="Aguardando...")
        self.lbl_write_speed.configure(text="0.0 MB/s")
        self.lbl_files_scanned.configure(text="-- / --")
        
        def thread_target():
            def event_cb(event_type, data):
                self.queue.put((event_type, data))
            
            try:
                run_backup_flow(dry_run=dry_run, event_callback=event_cb)
            except Exception as e:
                logger.error(f"Erro inesperado no fluxo principal da GUI: {e}", f"exception={str(e)}")
                event_cb("FINISHED", {"success_count": self.success_count, "error_count": self.error_count + 1, "status": "critical_error"})

        self.running_thread = threading.Thread(target=thread_target, daemon=True)
        self.running_thread.start()

    def format_eta(self, seconds: float) -> str:
        if seconds <= 0:
            return "Finalizado"
        hours, remainder = divmod(int(seconds), 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def poll_queue(self):
        try:
            while True:
                event_type, data = self.queue.get_nowait()
                self.process_event(event_type, data)
                self.queue.task_done()
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self.poll_queue)

    def process_event(self, event_type: str, data: dict):
        if event_type == "LOGGER_LINE":
            line = data.get("line", "")
            level = data.get("level", "info")
            self.log_message(line, level)
            
        elif event_type == "START":
            self.total_items = data.get("total_items", 0)
            self.lbl_overall_progress.configure(text=f"0 / {self.total_items} (0%)")
            
        elif event_type == "START_ITEM":
            idx = data.get("index", 0)
            path = data.get("path", "")
            self.lbl_current_item_title.configure(text=f"Item Atual: {Path(path).name}")
            self.lbl_status_msg.configure(text=f"Item {idx} de {self.total_items} sendo processado...")
            self.progress_bar["value"] = 0
            
            pct = int(((idx - 1) / self.total_items) * 100)
            self.lbl_overall_progress.configure(text=f"{idx - 1} / {self.total_items} ({pct}%)")
            
        elif event_type == "SCANNING":
            files = data.get("files", 0)
            size = data.get("size", 0)
            size_gb = size / (1024**3)
            self.lbl_files_scanned.configure(text=f"{size_gb:.1f} GB / {files} arq")
            self.lbl_status_msg.configure(text=f"Escaneando pasta local: {files} arquivos encontrados...")
            
        elif event_type == "JOB_SUBMITTED":
            job_id = data.get("job_id", "")
            self.lbl_status_msg.configure(text=f"Arquivamento P5 iniciado. Monitorando Job: {job_id}")
            
        elif event_type == "JOB_PROGRESS":
            pct = data.get("pct", 0)
            elapsed = data.get("elapsed", 0)
            eta = data.get("eta", 0)
            speed = data.get("speed", 0.0)
            
            self.progress_bar["value"] = pct
            self.lbl_write_speed.configure(text=f"{speed:.1f} MB/s")
            self.lbl_eta.configure(text=self.format_eta(eta))
            self.lbl_status_msg.configure(text=f"Gravando para fita: {pct}% concluído (Decorridos: {elapsed}s)")
            
        elif event_type == "ITEM_COMPLETE":
            idx = data.get("index", 0)
            status = data.get("status", "")
            path = data.get("path", "")
            
            self.progress_bar["value"] = 100
            self.lbl_write_speed.configure(text="0.0 MB/s")
            self.lbl_eta.configure(text="Finalizado")
            
            if status in ("Concluido", "Concluido com Alerta"):
                self.success_count += 1
            else:
                self.error_count += 1
                
            pct = int((idx / self.total_items) * 100)
            self.lbl_overall_progress.configure(text=f"{idx} / {self.total_items} ({pct}%)")
            
        elif event_type == "WAITING_SCHEDULE":
            start_t = data.get("start", "21:00")
            end_t = data.get("end", "06:00")
            now_t = data.get("now", "")
            paused_in_loop = data.get("paused_in_loop", False)
            idle_waiting = data.get("idle_waiting", False)
            cycle_complete = data.get("cycle_complete", False)
            connection_error = data.get("connection_error", False)
            sheet_error = data.get("sheet_error", False)
            
            self.lbl_current_item_title.configure(text="Item Atual: Agendador Ativo (Monitoramento 24/7)")
            if paused_in_loop:
                self.lbl_status_msg.configure(text=f"Horário limite ({end_t}) atingido. Aguardando retomada às {start_t}... ({now_t})")
            elif idle_waiting or cycle_complete:
                self.lbl_status_msg.configure(text=f"Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela {start_t}-{end_t} ({now_t}).")
            elif connection_error or sheet_error:
                self.lbl_status_msg.configure(text=f"Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... ({now_t})")
            else:
                self.lbl_status_msg.configure(text=f"Fora da janela de gravação ({start_t} às {end_t}). Aguardando início às {start_t}... ({now_t})")
            self.lbl_write_speed.configure(text="Em Espera (Agendado)")
            self.lbl_eta.configure(text=f"Início/Checagem às {start_t}")

        elif event_type == "FINISHED":
            self.btn_dryrun.configure(state="normal")
            self.btn_live.configure(state="normal")
            
            status = data.get("status", "")
            success = data.get("success_count", 0)
            errors = data.get("error_count", 0)
            
            if status == "success":
                messagebox.showinfo("Processo Concluído", f"Gravação concluída com sucesso!\n\nItens arquivados: {success}\nErros encontrados: {errors}")
            elif status == "no_work":
                status_desc = "'Processar', 'AutoLogagem' ou 'Logado'" if config.PROCESSAR_LOGADO else "'Processar' ou 'AutoLogagem'"
                messagebox.showinfo("Sem Pendências", f"Não há nenhuma pasta ou arquivo pendente na planilha com status {status_desc}.")
            else:
                messagebox.showerror("Erro Crítico", f"Ocorreu um erro impeditivo no processo.\n\nItens salvos com sucesso: {success}\nItens com erro: {errors}")
            
            self.lbl_status_msg.configure(text="Processamento finalizado.")
            self.lbl_current_item_title.configure(text="Item Atual: Nenhum em execução")

        # EVENTOS DO SCANNER / AUTOLOGAGEM
        elif event_type == "SCAN_PROGRESS":
            pct = data.get("pct", 0)
            msg = data.get("msg", "")
            self.scan_progress_bar["value"] = pct
            self.lbl_scan_status.configure(text=msg)

        elif event_type == "SCAN_COMPLETE":
            self.btn_scan.configure(state="normal")
            self.scan_results = data.get("results", [])
            self.scan_progress_bar["value"] = 100
            total = len(self.scan_results)
            logged_count = sum(1 for r in self.scan_results if r.get("is_p5_indexed"))
            in_sheet = sum(1 for r in self.scan_results if r.get("in_sheet"))
            pending = total - logged_count
            
            self.lbl_scan_status.configure(
                text=f"Varredura concluída: {total} pastas analisadas | {logged_count} já arquivadas/logadas | {pending} pendentes ({in_sheet} na planilha)."
            )
            
            # Reseta o estado dos cabeçalhos e preenche a tabela
            self.sort_column = None
            self.sort_descending = False
            for c, title in self.tree_headings.items():
                self.tree_scan.heading(c, text=title)
                
            self.refresh_treeview_from_results()

        elif event_type == "SCAN_ERROR":
            self.btn_scan.configure(state="normal")
            err_msg = data.get("error", "Erro desconhecido")
            self.lbl_scan_status.configure(text=f"Erro na varredura: {err_msg}")
            messagebox.showerror("Erro na Varredura", f"Não foi possível completar a varredura:\n{err_msg}")

        elif event_type == "INSERT_COMPLETE":
            self.btn_add_to_sheet.configure(state="normal")
            success = data.get("success", False)
            count = data.get("count", 0)
            msg = data.get("msg", "")
            
            if success:
                messagebox.showinfo(
                    "AutoLogagem Concluída",
                    f"Sucesso! {count} pasta(s) foram adicionadas à planilha com status 'AutoLogagem'.\n\n"
                    "O fluxo de gravação automática já pode iniciar o arquivamento dessas pastas!"
                )
                self.lbl_scan_status.configure(text=f"{count} linhas inseridas com status AutoLogagem com sucesso.")
                # Atualiza status na tabela local para refletir que agora constam na planilha
                for r in self.scan_results:
                    if r.get("selected"):
                        r["in_sheet"] = True
                        r["sheet_status"] = "AutoLogagem"
                        r["selected"] = False
                for idx in range(len(self.scan_results)):
                    self.update_tree_row(idx)
                self.update_selection_counters()
            else:
                messagebox.showerror("Erro ao Inserir", f"Falha ao adicionar linhas na planilha:\n\n{msg}")
                self.lbl_scan_status.configure(text=f"Falha na inserção: {msg}")

    def open_p5_inspector_window(self):
        """
        Abre a janela flutuante em tempo real com o monitor de comandos e status do Archiware P5.
        """
        if hasattr(self, 'p5_inspector_win') and self.p5_inspector_win and self.p5_inspector_win.winfo_exists():
            self.p5_inspector_win.lift()
            self.p5_inspector_win.focus_force()
            return

        win = tk.Toplevel(self.root)
        win.title("Monitor de Comandos & Status do Archiware P5 (Tempo Real)")
        win.geometry("860x650")
        win.configure(bg="#1e1e2e")
        self.p5_inspector_win = win

        # Header do Monitor
        card_status = ttk.Frame(win, style="Card.TFrame")
        card_status.pack(fill="x", padx=15, pady=(12, 6))
        
        status_inner = ttk.Frame(card_status, style="Card.TFrame")
        status_inner.pack(fill="both", padx=15, pady=10)

        lbl_header = ttk.Label(status_inner, text="Status em Tempo Real do Archiware P5", style="CardTitle.TLabel")
        lbl_header.pack(anchor="w")

        lbl_action = ttk.Label(status_inner, text="Ocioso", font=("Segoe UI", 12, "bold"), foreground="#89b4fa", background="#252538")
        lbl_action.pack(anchor="w", pady=(2, 4))

        info_grid = ttk.Frame(status_inner, style="Card.TFrame")
        info_grid.pack(fill="x", pady=(2, 0))

        lbl_server_info = ttk.Label(info_grid, text=f"Servidor: {config.P5_IP} | Volume: {config.P5_VOLUME}", style="CardLabel.TLabel")
        lbl_server_info.grid(row=0, column=0, sticky="w", padx=(0, 20))

        lbl_time_info = ttk.Label(info_grid, text="Última atividade: Nenhuma ainda", style="CardLabel.TLabel")
        lbl_time_info.grid(row=0, column=1, sticky="w")

        lbl_job_info = ttk.Label(status_inner, text="", style="CardValue.TLabel")
        lbl_job_info.pack(anchor="w", pady=(4, 0))

        # Notebook de Abas do Monitor
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=15, pady=6)

        tab_cmds = ttk.Frame(nb)
        tab_out = ttk.Frame(nb)
        tab_hist = ttk.Frame(nb)

        nb.add(tab_cmds, text="  Últimos Comandos Gerados (Tcl / nsdchat)  ")
        nb.add(tab_out, text="  Última Resposta do P5 (stdout)  ")
        nb.add(tab_hist, text="  Histórico Recente de Comandos  ")

        # Aba 1: Comandos
        txt_cmds = scrolledtext.ScrolledText(
            tab_cmds,
            bg="#181825",
            fg="#a6e3a1",
            insertbackground="#ffffff",
            font=("Consolas", 10),
            bd=0,
            relief="flat"
        )
        txt_cmds.pack(fill="both", expand=True, padx=8, pady=8)

        # Aba 2: Resposta
        txt_out = scrolledtext.ScrolledText(
            tab_out,
            bg="#181825",
            fg="#cdd6f4",
            insertbackground="#ffffff",
            font=("Consolas", 10),
            bd=0,
            relief="flat"
        )
        txt_out.pack(fill="both", expand=True, padx=8, pady=8)

        # Aba 3: Histórico
        txt_hist = scrolledtext.ScrolledText(
            tab_hist,
            bg="#181825",
            fg="#89b4fa",
            insertbackground="#ffffff",
            font=("Consolas", 9),
            bd=0,
            relief="flat"
        )
        txt_hist.pack(fill="both", expand=True, padx=8, pady=8)

        # Barra de Botões Inferior
        bar = ttk.Frame(win, style="Card.TFrame")
        bar.pack(fill="x", padx=15, pady=(4, 12))

        lbl_auto = ttk.Label(bar, text="🟢 Atualização Automática Ativa (1s)", style="CardLabel.TLabel", foreground="#a6e3a1")
        lbl_auto.pack(side="left", padx=10, pady=8)

        def copy_commands():
            cmd_text = txt_cmds.get("1.0", tk.END).strip()
            if cmd_text:
                win.clipboard_clear()
                win.clipboard_append(cmd_text)
                messagebox.showinfo("Copiado", "Comandos Tcl copiados para a área de transferência!", parent=win)

        btn_copy = ttk.Button(bar, text="📋 Copiar Comandos Tcl", style="Secondary.TButton", command=copy_commands)
        btn_copy.pack(side="right", padx=6, pady=6)

        btn_close = ttk.Button(bar, text="Fechar", style="Secondary.TButton", command=win.destroy)
        btn_close.pack(side="right", padx=6, pady=6)

        # Loop de atualização em tempo real
        last_rendered_cmd_time = [""]

        def update_inspector():
            if not win.winfo_exists():
                return

            snap = P5Tracker.get_snapshot()

            lbl_action.configure(text=f"Ação: {snap['current_action']}")

            if snap['active_job_id']:
                job_data = snap['active_job_info']
                lbl_job_info.configure(
                    text=f"⚡ Job Ativo: #{snap['active_job_id']} | Status: {job_data.get('status')} | Progresso: {job_data.get('progress_pct', 0)}% | Velocidade: {job_data.get('throughput_mb', 0)} MB/s"
                )
            else:
                lbl_job_info.configure(text="Nenhum Job de arquivamento gravando no momento.")

            cmd_time = snap['last_command_time']
            if cmd_time:
                lbl_time_info.configure(text=f"Última atividade: {cmd_time} | Status: {snap['last_status']}")
            else:
                lbl_time_info.configure(text="Aguardando primeira execução de comando P5...")

            if cmd_time != last_rendered_cmd_time[0]:
                last_rendered_cmd_time[0] = cmd_time

                # Atualiza Comandos
                txt_cmds.delete("1.0", tk.END)
                if snap['last_commands']:
                    formatted_cmds = "\n".join(snap['last_commands'])
                    txt_cmds.insert(tk.END, f"# Comandos Tcl enviados via nsdchat ({cmd_time}):\n\n{formatted_cmds}\n")
                else:
                    txt_cmds.insert(tk.END, "# Nenhum comando executado ainda nesta sessão.\n# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.\n")

                # Atualiza Saída
                txt_out.delete("1.0", tk.END)
                if snap['last_output']:
                    txt_out.insert(tk.END, f"# Resposta recebida do P5 ({cmd_time}):\n\n{snap['last_output']}\n")
                else:
                    txt_out.insert(tk.END, "# Nenhuma saída registrada ainda.\n")

                # Atualiza Histórico
                txt_hist.delete("1.0", tk.END)
                if snap['history']:
                    for item in snap['history']:
                        txt_hist.insert(
                            tk.END,
                            f"[{item['time']}] Ação: {item['action']} | Status: {'OK' if item['success'] else 'FALHA'}\n"
                        )
                        for c in item['commands'][:5]:
                            txt_hist.insert(tk.END, f"    > {c}\n")
                        if len(item['commands']) > 5:
                            txt_hist.insert(tk.END, f"    ... (+{len(item['commands'])-5} comandos)\n")
                        txt_hist.insert(tk.END, "-" * 70 + "\n")
                else:
                    txt_hist.insert(tk.END, "# Histórico vazio.\n")

            win.after(1000, update_inspector)

        update_inspector()

def run_gui():
    root = tk.Tk()
    app = BufalosLTOApp(root)
    root.mainloop()

if __name__ == "__main__":
    run_gui()
