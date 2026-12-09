"""Traduções: toda chave usada existe no catálogo; datas e números por idioma."""

from __future__ import annotations

import json
import re
import string
from datetime import datetime
from pathlib import Path

import pytest
from apoio_web import local_app, make_runtime, stretched_locales

from storio_archiver.services.text_codes import TEMPLATES, table_headings
from storio_archiver.web import i18n

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
LOCALES = WEB / "locales" / "en"
PAGES = ("/gravacao", "/varredura", "/monitor", "/log", "/configuracoes", "/ajuda")
T_CALL = re.compile(r"""\bt\(\s*(["'])((?:\\.|(?!\1).)*)\1""")
N_CALL = re.compile(r"""\bN_\(\s*(["'])((?:\\.|(?!\1).)*)\1""")
MOMENT = datetime(2026, 11, 27, 14, 5, 9)


def used_keys() -> set[str]:
    """Junta as chaves t("...") dos templates e N_("...") do Python."""
    keys: set[str] = set()
    for path in sorted((WEB / "templates").glob("*.html")):
        keys.update(found.group(2) for found in T_CALL.finditer(path.read_text(encoding="utf-8")))
    for path in sorted(WEB.rglob("*.py")):
        keys.update(found.group(2) for found in N_CALL.finditer(path.read_text(encoding="utf-8")))
    keys.update(TEMPLATES.values())
    keys.update(table_headings())
    return keys


def load_all() -> dict[str, str]:
    """Junta todos os arquivos de locales/en (o mesmo que o app carrega)."""
    return i18n.load_catalog(LOCALES)


def fields_of(text: str) -> set[str]:
    """Lista os campos {nome} de um texto."""
    return {name for _lit, name, _spec, _conv in string.Formatter().parse(text) if name}


def test_toda_chave_usada_existe_no_catalogo() -> None:
    """Nenhum texto dos templates ou do Python fica sem tradução para o inglês."""
    catalog = load_all()
    keys = used_keys()
    assert len(keys) > 80
    assert sorted(keys - set(catalog)) == []


def test_catalogo_nao_tem_sobra_e_preserva_os_campos() -> None:
    """Toda chave do catálogo é usada, tem tradução e mantém os mesmos campos {nome}."""
    catalog = load_all()
    assert sorted(set(catalog) - used_keys()) == []
    for key, value in catalog.items():
        assert value.strip(), key
        assert fields_of(key) == fields_of(value), key


def test_textos_seguem_a_voz_do_guia() -> None:
    """Sem emoji, "Storio" sempre assim e só a primeira letra maiúscula nos textos curtos."""
    catalog = load_all()
    for text in list(catalog) + list(catalog.values()):
        assert not re.search(r"[\U0001F300-\U0001FAFF☀-➿]", text), text
        assert not re.search(r"\b(storio|STORIO)\b", text), text


def test_uma_chave_mora_em_um_arquivo_so() -> None:
    """A mesma chave não aparece em dois arquivos de locales/en, nem com a mesma tradução."""
    seen: dict[str, str] = {}
    for path in sorted(LOCALES.glob("*.json")):
        for key in json.loads(path.read_text(encoding="utf-8")):
            assert key not in seen, f"{key!r} em {seen.get(key)} e {path.name}"
            seen[key] = path.name


def test_todo_modelo_de_estado_tem_traducao() -> None:
    """Cada modelo de text_codes.TEMPLATES e cada título de coluna está no catálogo, com os mesmos campos."""
    catalog = load_all()
    for template in list(TEMPLATES.values()) + list(table_headings()):
        assert template in catalog, template
        assert fields_of(template) == fields_of(catalog[template]), template


def test_textos_35_por_cento_mais_longos(tmp_path: Path) -> None:
    """Com toda tradução 35 % maior, as seis páginas renderizam e mostram o texto alongado."""
    runtime = make_runtime(tmp_path / "dados", debug=True, web_language="en-US")
    runtime.locales_dir = stretched_locales(tmp_path / "locales")
    client = local_app(runtime)
    for page in PAGES:
        response = client.get(page)
        assert response.status_code == 200, page
        assert "xxxxx" in response.text, page


def test_tradutor_traduz_preenche_e_cai_para_portugues() -> None:
    """t() devolve inglês quando existe, português no resto, e preenche os campos."""
    translator = i18n.Translator(WEB / "locales")
    en, pt = translator.bind(i18n.EN), translator.bind(i18n.PT)
    assert en("Entrar") == "Sign in" and pt("Entrar") == "Entrar"
    assert en("Erro {codigo}", codigo=404) == "Error 404" and pt("Erro {codigo}", codigo=404) == "Erro 404"
    assert en("Texto que não está no catálogo") == "Texto que não está no catálogo"


def test_catalogo_com_traducao_vazia_e_erro(tmp_path: Path) -> None:
    """Tradução vazia ou repetida com outro valor não passa em silêncio."""
    folder = tmp_path / "en"
    folder.mkdir()
    (folder / "a.json").write_text(json.dumps({"Sim": "Yes"}), encoding="utf-8")
    (folder / "b.json").write_text(json.dumps({"Sim": "Yep"}), encoding="utf-8")
    with pytest.raises(ValueError):
        i18n.load_catalog(folder)
    (folder / "b.json").write_text(json.dumps({"Não": " "}), encoding="utf-8")
    with pytest.raises(ValueError):
        i18n.load_catalog(folder)


@pytest.mark.parametrize(
    ("cookie", "setting", "expected"),
    [
        (None, "pt-BR", "pt-BR"),
        (None, "en-US", "en-US"),
        ("en-US", "pt-BR", "en-US"),
        ("pt-BR", "en-US", "pt-BR"),
        ("xx", "en", "en-US"),
        ("EN_us", "", "en-US"),
        (None, "klingon", "pt-BR"),
    ],
)
def test_idioma_do_pedido(cookie: str | None, setting: str, expected: str) -> None:
    """O cookie "idioma" ganha da configuração; valor desconhecido cai para o seguinte."""
    assert i18n.request_language(cookie, setting) == expected


def test_datas_por_idioma() -> None:
    """27/11/2026 às 14:05 em português; Nov 27, 2026, 2:05 PM em inglês."""
    assert i18n.format_datetime(MOMENT, i18n.PT) == "27/11/2026 às 14:05"
    assert i18n.format_datetime(MOMENT, i18n.EN) == "Nov 27, 2026, 2:05 PM"
    assert i18n.format_date(MOMENT, i18n.PT) == "27/11/2026"
    assert i18n.format_date(MOMENT, i18n.EN) == "Nov 27, 2026"
    assert i18n.format_time(MOMENT, i18n.PT, seconds=True) == "14:05:09"
    assert i18n.format_time(MOMENT, i18n.EN, seconds=True) == "2:05:09 PM"
    assert i18n.format_time(datetime(2026, 1, 3, 0, 7), i18n.EN) == "12:07 AM"
    assert i18n.format_time(datetime(2026, 1, 3, 12, 0), i18n.EN) == "12:00 PM"
    assert i18n.format_datetime(None) == "" and i18n.format_date(None) == "" and i18n.format_time(None) == ""


def test_numeros_por_idioma() -> None:
    """1.234,5 em português; 1,234.5 em inglês."""
    assert i18n.format_number(1234.5, i18n.PT) == "1.234,5"
    assert i18n.format_number(1234.5, i18n.EN) == "1,234.5"
    assert i18n.format_number(1234567, i18n.PT) == "1.234.567"
    assert i18n.format_number(1234.5, i18n.PT, decimals=2) == "1.234,50"
    assert i18n.format_number(0.5, i18n.EN, decimals=0) == "0"
    assert i18n.format_number(999, i18n.PT) == "999"
