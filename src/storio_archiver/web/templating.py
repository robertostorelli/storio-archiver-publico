"""Páginas HTML: ambiente Jinja2, contexto comum (idioma, menu, escala) e página de erro."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial
from typing import Any

from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

from storio_archiver.web import i18n
from storio_archiver.web.forms import Flashes, FormTokens
from storio_archiver.web.i18n import N_, Texts, Translator
from storio_archiver.web.runtime import RuntimeLike
from storio_archiver.web.security import ROLE_CONTROL, ROLE_LOCAL, ROLE_VIEW, Access
from storio_archiver.web.state_texts import code_description, log_code, state_text, with_texts

SCALES = (90, 100, 115, 130, 150)
DEFAULT_SCALE = 100
QUIET_TEMPLATES = ("erro.html", "entrar.html")

ROLE_LABELS = {
    ROLE_LOCAL: N_("Este computador"),
    ROLE_CONTROL: N_("Rede, com controle"),
    ROLE_VIEW: N_("Rede, somente acompanhar"),
}
MODE_LABELS = {
    "window": N_("Janela"),
    "server": N_("Servidor"),
    "cli": N_("Linha de comando"),
}


@dataclass(frozen=True)
class MenuItem:
    """Um item do menu principal."""

    key: str
    href: str
    label: str
    icon: str
    debug_only: bool = False


MENU = (
    MenuItem("gravacao", "/gravacao", N_("Gravação"), "gravacao"),
    MenuItem("varredura", "/varredura", N_("Varredura"), "varredura"),
    MenuItem("monitor", "/monitor", N_("Monitor P5"), "monitor", debug_only=True),
    MenuItem("log", "/log", N_("Log"), "log"),
    MenuItem("configuracoes", "/configuracoes", N_("Configurações"), "configuracoes"),
    MenuItem("ajuda", "/ajuda", N_("Ajuda"), "ajuda"),
)


def ui_scale(value: object) -> int:
    """Devolve a escala da interface (90, 100, 115, 130 ou 150); outro valor vira 100."""
    return value if isinstance(value, int) and value in SCALES else DEFAULT_SCALE


def page_scale(value: object, access: Access) -> int:
    """Devolve a escala da página: a escolhida neste computador; para os papéis de rede, sempre 100."""
    return DEFAULT_SCALE if access.role in (ROLE_CONTROL, ROLE_VIEW) else ui_scale(value)


def path_breaks(value: object) -> Markup:
    """É o caminho(valor) dos templates: o caminho escapado, com ponto de quebra depois de cada / e \\."""
    text = str(escape(value if value is not None else ""))
    return Markup(text.replace("\\", "\\<wbr>").replace("/", "/<wbr>"))


def read_state(app: dict[str, Any], t: Texts, path: str, root: dict[str, Any] | None = None) -> str:
    """É o estado(caminho, raiz) dos templates: o texto do caminho no idioma da página."""
    return state_text(root if root is not None else app, path, t)


def describe_line(lang: str, line: str) -> str:
    """É o descricao_codigo(linha) dos templates: a descrição do código da linha (vazio em português)."""
    return code_description(log_code(line), lang)


class Pages:
    """Renderiza os templates com tudo o que o shell precisa em toda página."""

    def __init__(
        self, runtime: RuntimeLike, translator: Translator, forms: FormTokens, flashes: Flashes
    ) -> None:
        """Prepara o Jinja2 (com escape automático) apontando para web/templates."""
        self._runtime = runtime
        self._translator = translator
        self._forms = forms
        self._flashes = flashes
        self._routes: frozenset[str] = frozenset()
        self._env = Environment(
            loader=FileSystemLoader(str(runtime.paths.resource_dir / "templates")),
            autoescape=True,
            trim_blocks=True,
            lstrip_blocks=True,
            undefined=StrictUndefined,
        )

    def set_routes(self, paths: Iterable[str]) -> None:
        """Informa as rotas que existem, para o menu só ligar o que já funciona."""
        self._routes = frozenset(paths)

    def render(self, name: str, access: Access, status: int = 200, **context: Any) -> HTMLResponse:
        """Renderiza um template com o contexto comum, o retrato do momento e o da página."""
        values = self._common(access)
        values.update(self._live(name, access, context))
        values.update(context)
        values["app"] = with_texts(values.get("app") or {})
        values["estado"] = partial(read_state, values["app"], values["t"])
        return HTMLResponse(self._env.get_template(name).render(**values), status_code=status)

    def error(self, access: Access, status: int, title: str, message: str) -> HTMLResponse:
        """Renderiza a página de erro; `title` e `message` chegam em português e são traduzidos."""
        return self.render("erro.html", access, status=status, codigo=status, titulo=title, mensagem=message)

    def _live(self, name: str, access: Access, given: dict[str, Any]) -> dict[str, Any]:
        """Lê o cursor e depois o retrato (nessa ordem) e recolhe as mensagens de retorno da sessão."""
        quiet = name in QUIET_TEMPLATES or not access.role
        services = None if quiet else getattr(self._runtime, "services", None)
        values: dict[str, Any] = {"cursor": given.get("cursor") or self._runtime.bus.cursor()}
        if "app" not in given:
            values["app"] = services.snapshot() if services is not None else {}
        values["mensagens"] = [] if quiet else self._flashes.pop_all(access.session_id)
        return values

    def _common(self, access: Access) -> dict[str, Any]:
        """Monta o que toda página usa: tradução, idioma, escala, menu, acesso e formatos."""
        settings = self._runtime.store.current()
        lang = access.lang
        return {
            "t": self._translator.bind(lang),
            "lang": lang,
            "idiomas": [(code, i18n.LANG_NAMES[code]) for code in i18n.LANGS],
            "acesso": access,
            "csrf": access.csrf,
            "versao": self._runtime.version,
            "escala": page_scale(settings.web_ui_scale, access),
            "modo": MODE_LABELS.get(self._runtime.mode, self._runtime.mode),
            "papel": ROLE_LABELS.get(access.role, ""),
            "menu": self.menu(bool(settings.debug)),
            "pagina": "",
            "debug": bool(settings.debug),
            "janela": self._runtime.mode == "window",
            "inseguro": False,
            "token_unico": partial(self._forms.issue, access.session_id),
            "data_hora": partial(i18n.format_datetime, lang=lang),
            "data": partial(i18n.format_date, lang=lang),
            "hora": partial(i18n.format_time, lang=lang),
            "numero": partial(i18n.format_number, lang=lang),
            "descricao_codigo": partial(describe_line, lang),
            "caminho": path_breaks,
        }

    def menu(self, debug: bool) -> list[dict[str, Any]]:
        """Lista os itens do menu (o Monitor P5 só com debug); item sem rota aparece desligado."""
        items = [item for item in MENU if debug or not item.debug_only]
        return [
            {
                "key": i.key,
                "href": i.href,
                "label": i.label,
                "icon": i.icon,
                "enabled": i.href in self._routes,
            }
            for i in items
        ]
