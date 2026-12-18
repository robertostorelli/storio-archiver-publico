"""Retratos de exemplo de cada estado desenhado do M3 (dado de teste para testes, vitrine e roteiro)."""

from __future__ import annotations

import copy
from typing import Any

from apoio_servicos import (
    CONNECTION_DEFAULTS,
    FLOW_DEFAULTS,
    SCAN_DEFAULTS,
    SETTINGS_DEFAULTS,
)

WARNINGS: dict[str, Any] = {"pend01": True, "pend02": False, "pend03": None, "config_missing": False}
BASE: dict[str, Any] = {
    "flow": FLOW_DEFAULTS,
    "scan": SCAN_DEFAULTS,
    "settings": SETTINGS_DEFAULTS | {"config_exists": True},
    "connection": CONNECTION_DEFAULTS,
    "warnings": WARNINGS,
    "listeners": [],
    "degraded": [],
}
RUN: dict[str, Any] = {"active": True, "busy": True, "mode": "dryrun", "mode_label": "SIMULAÇÃO (DRY-RUN)"}
RUN |= {"run_no": 1, "started_at": "2026-11-27T14:00:00", "total_items": 5}
ITEM: dict[str, Any] = RUN | {"item_active": True, "item_index": 2, "item_path": "Y:\\01_CLIENTE\\PROJETO_B"}
ITEM |= {"item_title": "Item Atual: PROJETO_B", "overall_done": 1, "overall_pct": 20}
ITEM |= {"overall_text": "1 / 5 (20%)"}
GRAVANDO: dict[str, Any] = ITEM | {"phase": "running", "step": "gravando", "item_pct": 42.0}
GRAVANDO |= {"status_text": "Gravando para fita: 42% concluído (Decorridos: 310s)", "job_id": "10234"}
GRAVANDO |= {"size_text": "120.5 GB / 3412 arq", "speed_text": "180.3 MB/s", "eta_text": "00:12:40"}
GRAVANDO |= {"size_bytes": 129385000000, "file_count": 3412, "speed_mb": 180.3, "eta_seconds": 760.0}
FITA: dict[str, Any] = GRAVANDO | {"item_pct": 0.0, "speed_text": "Parado: sem fita", "speed_mb": 0.0}
FITA |= {"eta_text": "Aguardando fita do pool archive-manual"}
FITA |= {
    "tape_wait": {
        "kind": "tape",
        "pool": "archive-manual",
        "drive": "sg1",
        "volume": "10180",
        "minutes": "12",
    }
}
FITA |= {
    "status_text": "P5 aguardando fita gravável do pool archive-manual há 12 min (drive: sg1; fita no drive: "
    "10180). Coloque uma fita desse pool no drive ou resolva o pedido no P5."
}
PREPARANDO: dict[str, Any] = ITEM | {"phase": "preparing", "step": "conexao"}
PREPARANDO |= {"status_text": "Item 2 de 5 sendo processado..."}
SCHEDULER: dict[str, Any] = RUN | {"mode": "live", "mode_label": "LIVE", "phase": "waiting"}
SCHEDULER |= {"item_title": "Item Atual: Agendador Ativo (Monitoramento 24/7)"}
SCHEDULER |= {"speed_text": "Em Espera (Agendado)", "eta_text": "Início/Checagem às 21:00"}
WAIT_TEXTS: dict[str, str] = {
    "outside": "Fora da janela de gravação (21:00 às 06:00). Aguardando início às 21:00... (14:05:00)",
    "paused": "Horário limite (06:00) atingido. Aguardando retomada às 21:00... (14:05:00)",
    "idle": "Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela 21:00-06:00 (14:05:00).",
    "retry": "Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... (14:05:00)",
}
FIM: dict[str, Any] = {"status_text": "Processamento finalizado.", "run_no": 1, "mode": "dryrun"}
FIM |= {"mode_label": "SIMULAÇÃO (DRY-RUN)", "overall_done": 5, "overall_pct": 100}
FIM |= {"overall_text": "5 / 5 (100%)", "eta_text": "Finalizado", "item_pct": 100.0, "job_id": "10238"}
RESULTS: dict[str, dict[str, Any]] = {
    "concluido": {
        "status": "success",
        "level": "ok",
        "title": "Processo concluído",
        "text": "Gravação concluída com sucesso!\n\nItens arquivados: 5\nErros encontrados: 0",
    },
    "alerta": {
        "status": "success",
        "level": "alerta",
        "title": "Processo concluído",
        "text": "Gravação concluída com sucesso!\n\nItens arquivados: 5\nErros encontrados: 0",
    },
    "erro": {
        "status": "critical_error",
        "level": "erro",
        "title": "Erro crítico",
        "text": "Ocorreu um erro impeditivo no processo.\n\nItens salvos com sucesso: 1\nItens com erro: 1",
    },
    "parado": {
        "status": "stopped",
        "level": "parado",
        "title": "Gravação parada",
        "text": "A gravação foi parada a pedido.\n\nItens arquivados: 2\nErros encontrados: 0",
    },
    "sem-pendencias": {
        "status": "no_work",
        "level": "info",
        "title": "Sem pendências",
        "text": "Não há nenhuma pasta ou arquivo pendente na planilha com status "
        "'Processar' ou 'AutoLogagem'.",
    },
}
COUNTS: dict[str, int] = {"total": 40, "logged": 12, "pending": 28, "in_sheet": 9}
SCAN_DONE: dict[str, Any] = {"phase": "done", "scan_no": 1, "rev": 3, "progress_pct": 100, "total": 40}
SCAN_DONE |= {"status_text": "Varredura concluída: 40 pastas analisadas | 12 já arquivadas/logadas | "}
SCAN_DONE["status_text"] += "28 pendentes (9 na planilha)."
SCAN_DONE |= {"counts": COUNTS, "selected": 3, "selection_text": "Selecionadas: 3 / 40", "can_insert": True}
SCAN_DONE |= {"export_text": "3 selecionadas", "text_input": "Y:\\01_CLIENTE", "unproven": 1}
SCAN_ERROR: dict[str, Any] = {"phase": "error", "scan_no": 1, "rev": 2, "progress_pct": 30}
SCAN_ERROR |= {"status_text": "Erro na varredura: P5 não respondeu"}
SCAN_ERROR |= {"notice": {"level": "erro", "title": "Erro na varredura"}}
SCAN_ERROR["notice"]["text"] = "Não foi possível completar a varredura:\nP5 não respondeu"


def _monta(
    flow: dict[str, Any] | None = None, scan: dict[str, Any] | None = None, **extra: Any
) -> dict[str, Any]:
    """Junta o retrato base com as mudanças de um estado (cópia profunda)."""
    app = copy.deepcopy(BASE)
    app["flow"].update(copy.deepcopy(flow or {}))
    app["scan"].update(copy.deepcopy(scan or {}))
    for key, value in extra.items():
        if isinstance(app[key], dict):
            app[key].update(value)
        else:
            app[key] = value
    return app


def _espera(variant: str) -> dict[str, Any]:
    """Retrato do fluxo em espera do agendador na variante pedida."""
    waiting = {"variant": variant, "start": "21:00", "end": "06:00", "now": "14:05:00"}
    waiting["text"] = WAIT_TEXTS[variant]
    return SCHEDULER | {"waiting": waiting, "status_text": WAIT_TEXTS[variant]}


def _fim(nome: str, failed: str = "") -> dict[str, Any]:
    """Retrato do fluxo depois do fim, com o resultado do estado pedido."""
    result = RESULTS[nome] | {"success_count": 5, "error_count": 0, "mode": "dryrun"}
    result["finished_at"] = "2026-11-27T14:05:00"
    return FIM | {"result": result, "step_failed": failed, "step": failed or "conclusao"}


ESTADOS: dict[str, dict[str, Any]] = {
    "ocioso": _monta(),
    "preparando": _monta(PREPARANDO),
    "gravando": _monta(GRAVANDO),
    "aguardando-fita": _monta(FITA),
    "espera-outside": _monta(_espera("outside")),
    "espera-paused": _monta(_espera("paused")),
    "espera-idle": _monta(_espera("idle")),
    "espera-retry": _monta(_espera("retry")),
    "parando": _monta(GRAVANDO | {"stop_requested": True, "stop_text": "Parando no próximo ponto seguro..."}),
    "concluido": _monta(_fim("concluido")),
    "alerta": _monta(_fim("alerta") | {"alert_count": 1}),
    "erro": _monta(_fim("erro", "fita") | {"error_count": 1}),
    "parado": _monta(_fim("parado")),
    "sem-pendencias": _monta(_fim("sem-pendencias")),
    "varrendo": _monta(scan={"phase": "scanning", "busy": True, "scan_no": 1, "rev": 1, "progress_pct": 35}),
    "varredura-concluida": _monta(scan=SCAN_DONE),
    "varredura-erro": _monta(scan=SCAN_ERROR),
    "incluindo": _monta(scan=SCAN_DONE | {"busy": True, "inserting": True, "can_insert": False}),
    "somente-leitura": _monta(warnings={"pend03": True}),
    "degradado": _monta(degraded=["scan"]),
}
ESTADOS["varrendo"]["scan"]["status_text"] = "Conectando à planilha e catálogo P5..."
ESTADOS["incluindo"]["scan"]["status_text"] = "Inserindo 3 linhas na planilha..."


def retrato(nome: str) -> dict[str, Any]:
    """Devolve uma cópia do retrato `app` do estado pedido."""
    return copy.deepcopy(ESTADOS[nome])
