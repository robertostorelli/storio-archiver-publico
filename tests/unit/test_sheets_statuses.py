"""Textos de status da planilha: têm de ser, letra por letra, os que o legado grava e compara."""

from __future__ import annotations

from storio_archiver.sheets import statuses


def test_textos_gravados_sao_os_do_legado() -> None:
    """Cada constante tem o texto exato do legado (sem acento em "Concluido"; "erro" e "Erro" existem)."""
    assert statuses.PROCESSANDO == "Processando"
    assert statuses.CONCLUIDO == "Concluido"
    assert statuses.CONCLUIDO_COM_ALERTA == "Concluido com Alerta"
    assert statuses.ERRO == "Erro"
    assert statuses.ERRO_CAMINHO_INVALIDO == "erro"
    assert statuses.ESTADO_NAO_IDENTIFICADO == "Estado não identificado"
    assert statuses.AUTOLOGAGEM == "AutoLogagem"


def test_lista_dos_textos_gravados_esta_completa() -> None:
    """WRITTEN_STATUSES reúne os sete textos, sem repetição ("erro" e "Erro" contam como dois)."""
    assert statuses.WRITTEN_STATUSES == (
        "Processando",
        "Concluido",
        "Concluido com Alerta",
        "Erro",
        "erro",
        "Estado não identificado",
        "AutoLogagem",
    )
    assert len(set(statuses.WRITTEN_STATUSES)) == 7
    assert statuses.ERRO != statuses.ERRO_CAMINHO_INVALIDO


def test_alvos_do_fluxo() -> None:
    """Os alvos são minúsculos (a célula é comparada depois de strip().lower()) e "logado" é opcional."""
    assert (statuses.TARGET_PROCESSAR, statuses.TARGET_AUTOLOGAGEM, statuses.TARGET_LOGADO) == (
        "processar",
        "autologagem",
        "logado",
    )
    assert statuses.target_statuses(False) == ["processar", "autologagem"]
    assert statuses.target_statuses(True) == ["processar", "autologagem", "logado"]
    assert statuses.AUTOLOGAGEM.strip().lower() == statuses.TARGET_AUTOLOGAGEM


def test_lista_de_alvos_e_nova_a_cada_chamada() -> None:
    """Quem recebe a lista pode alterá-la sem estragar a próxima chamada (nada de estado global)."""
    primeira = statuses.target_statuses(False)
    primeira.append("qualquer")
    assert statuses.target_statuses(False) == ["processar", "autologagem"]
    assert statuses.BASE_TARGETS == ("processar", "autologagem")
