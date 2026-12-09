"""Códigos estáveis de log das configurações, da importação, do HTTPS e do suporte, somados em codes.py."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


SETTINGS_CODES: dict[str, dict[str, str]] = {
    "SVC-CONFIG-INVALID": _info(
        "WARNING", "Valor recusado nas configurações (linha do legado).", "Settings value rejected."
    ),
    "SVC-CONFIG-LOG-REVERT": _info(
        "INFO", "O nível do log voltou ao padrão.", "The log level went back to the default."
    ),
    "SVC-CONFIG-NOTE": _info(
        "INFO", "Linha [CONFIG] do legado: opção alterada pela tela.", "Legacy [CONFIG] line: option changed."
    ),
    "SVC-CONFIG-OPEN-FAIL": _info(
        "WARNING", "Não foi possível abrir a pasta de dados.", "Could not open the data folder."
    ),
    "SVC-CONFIG-PASSWORD": _info(
        "INFO", "Senha de acesso pela rede criada, trocada ou removida.", "Network password changed."
    ),
    "SVC-CONFIG-PUBLISH-FAIL": _info(
        "WARNING", "Não foi possível publicar as configurações.", "Could not publish the settings."
    ),
    "SVC-CONFIG-SET": _info("INFO", "Configuração alterada pela tela.", "Setting changed on screen."),
    "SVC-IMPORT": _info("INFO", "Importação do Bufalos avaliada.", "Bufalos import evaluated."),
    "SVC-IMPORT-FAIL": _info("ERROR", "A importação do Bufalos parou no meio.", "Bufalos import failed."),
    "SVC-SUPPORT-ZIP": _info("INFO", "Arquivo de suporte gerado.", "Support file created."),
    "SVC-TLS-FAIL": _info(
        "ERROR",
        "Não foi possível preparar o certificado do HTTPS.",
        "HTTPS certificate could not be prepared.",
    ),
    "SVC-TLS-NEW": _info("INFO", "Certificado do HTTPS gerado.", "HTTPS certificate created."),
    "SVC-TLS-REUSE": _info("DEBUG", "Certificado do HTTPS reaproveitado.", "HTTPS certificate reused."),
}
