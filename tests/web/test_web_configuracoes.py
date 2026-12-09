"""Configurações (interface, debug, rede, senha, HTTPS, pasta, importação), Ajuda e Encerrar."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import PASSWORD, act, lan_app, local_app, make_runtime
from fastapi.testclient import TestClient

SETTINGS = "/configuracoes"
LOCAL_ONLY = (
    "/configuracoes/interface",
    "/configuracoes/debug",
    "/configuracoes/rede",
    "/configuracoes/senha",
    "/configuracoes/https",
    "/configuracoes/log",
    "/configuracoes/abrir-pasta",
    "/configuracoes/importar",
)


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira, modo janela, com config.ini."""
    made = make_runtime(tmp_path)
    made.paths.config_file.write_text("[General]\n", encoding="utf-8")
    return made


@pytest.fixture
def client(runtime: SimpleNamespace) -> TestClient:
    """Cliente local já entrado."""
    return local_app(runtime)


def flash_after(client: TestClient, path: str, **fields: str) -> str:
    """Faz a ação nas Configurações e devolve a página seguinte (com a mensagem de retorno)."""
    response = act(client, path, page=SETTINGS, **fields)
    assert response.status_code == 303, response.status_code
    assert response.headers["location"] == SETTINGS
    return client.get(SETTINGS).text


def test_pagina_local_mostra_este_aparelho_e_os_formularios(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """Papel local: caminhos de pasta, versão, modo e um formulário por bloco."""
    html = client.get(SETTINGS).text
    for text in (str(runtime.paths.data_dir), str(runtime.paths.config_file), str(runtime.paths.logs_dir)):
        assert text in html.replace("<wbr>", "")  # o caminho quebra nos separadores (filtro caminho())
    assert "3.0.0.teste" in html and "Janela" in html
    for action in LOCAL_ONLY:
        if action != "/configuracoes/importar":
            assert f'action="{action}"' in html, action
    assert 'action="/configuracoes/importar"' not in html  # só sem config.ini
    assert "Para mudar, edite o config.ini e abra o Storio-Archiver de novo." in html
    assert 'data-texto="settings.port">8765<' in html


def test_quem_vem_da_rede_ve_so_os_valores(tmp_path: Path) -> None:
    """Pela rede (mesmo com controle): sem formulários, sem caminhos, e todo POST local responde 403."""
    runtime, remote = lan_app(tmp_path, control=True)
    html = remote.get(SETTINGS).text
    assert re.findall(r'<form [^>]*method="post" action="/configuracoes', html) == []
    assert str(runtime.paths.data_dir) not in html and "Abrir pasta" not in html
    assert "Ligado, com controle" in html and 'data-texto="settings.language">pt-BR<' in html
    for path in LOCAL_ONLY:
        assert act(remote, path, page=SETTINGS, acao="salvar").status_code == 403, path
    assert runtime.services.settings.calls == []


def test_interface_idioma_e_tamanho(runtime: SimpleNamespace, client: TestClient) -> None:
    """Salvar a interface chama os dois serviços, grava o cookie do idioma e avisa uma vez."""
    response = act(client, "/configuracoes/interface", page=SETTINGS, idioma="en-US", tamanho="130")
    assert response.status_code == 303 and "idioma=en-US" in response.headers["set-cookie"]
    settings = runtime.services.settings
    assert settings.called("set_language") == [(("en-US", "janela"), {})]
    assert settings.called("set_ui_scale") == [((130, "janela"), {})]
    assert "Setting saved." in client.get(SETTINGS).text
    assert (
        act(client, "/configuracoes/interface", page=SETTINGS, idioma="pt-BR", tamanho="grande").status_code
        == 400
    )
    assert len(settings.called("set_ui_scale")) == 1


def test_interface_valor_recusado_ganha_do_salvo(runtime: SimpleNamespace, client: TestClient) -> None:
    """Se uma das duas gravações foi recusada, a mensagem é a da recusa."""
    runtime.services.settings.codes["set_ui_scale"] = "invalid"
    html = flash_after(client, "/configuracoes/interface", idioma="pt-BR", tamanho="77")
    assert "Valor não aceito." in html and "Configuração salva." not in html


def test_debug(runtime: SimpleNamespace, client: TestClient) -> None:
    """A caixa do debug liga e desliga; a nota diz o que muda."""
    assert "Mostra Simular gravação e o Monitor P5." in client.get(SETTINGS).text
    assert "Configuração salva." in flash_after(client, "/configuracoes/debug", ativo="1")
    flash_after(client, "/configuracoes/debug")
    assert runtime.services.settings.called("set_debug") == [((True, "janela"), {}), ((False, "janela"), {})]


def test_rede_e_os_avisos_de_texto_claro(runtime: SimpleNamespace, client: TestClient) -> None:
    """Salvar a rede avisa que vale na próxima abertura; sem senha, a recusa da tabela; avisos por HTTPS."""
    html = flash_after(client, "/configuracoes/rede", acesso="1", controle="1")
    assert "Configuração salva. Vale na próxima abertura." in html
    assert runtime.services.settings.called("set_lan") == [((True, True, "janela"), {})]
    runtime.services.settings.codes["set_lan"] = "invalid"
    assert "Crie uma senha antes de ligar o acesso pela rede." in flash_after(
        client, "/configuracoes/rede", acesso="1"
    )
    assert "Ligar ou desligar o acesso pela rede vale na próxima abertura." in html
    assert (
        "trafegam sem criptografia"
        not in html.split("<main")[1].split('id="rede-titulo"')[1].split("</section>")[0]
    )
    runtime.store.change(web_lan_access=True)
    block = client.get(SETTINGS).text.split('id="rede-titulo"')[1].split("</section>")[0]
    assert 'class="aviso atencao" role="note"' in block and "trafegam sem criptografia na rede local" in block
    runtime.store.change(web_lan_allow_control=True)
    block = client.get(SETTINGS).text.split('id="rede-titulo"')[1].split("</section>")[0]
    assert (
        'class="aviso erro" role="note"' in block
        and "Ligue o HTTPS antes de permitir o controle pela rede." in block
    )
    runtime.store.change(web_https=True)
    block = client.get(SETTINGS).text.split('id="rede-titulo"')[1].split("</section>")[0]
    assert "sem criptografia" not in block


def test_endereco_para_a_outra_maquina_vem_das_escutas(runtime: SimpleNamespace, client: TestClient) -> None:
    """O endereço junta as escutas reais de rede com os IPs desta máquina (nunca porta calculada)."""
    services = runtime.services
    services.settings.extra["lan_addresses"] = ["192.168.0.7"]
    services.set_listeners(
        [
            {"scheme": "http", "host": "127.0.0.1", "port": 8765, "lan": False},
            {"scheme": "https", "host": "0.0.0.0", "port": 8790, "lan": True},
        ]
    )
    services.settings.extra["https_fingerprint"] = "AA:BB:CC"
    html = client.get(SETTINGS).text
    assert "https://192.168.0.7:8790" in html and "http://192.168.0.7:8765" not in html
    assert 'data-texto="settings.https_fingerprint">AA:BB:CC<' in html


def test_https(runtime: SimpleNamespace, client: TestClient) -> None:
    """HTTPS liga e desliga com a mensagem de próxima abertura."""
    assert "Vale na próxima abertura." in flash_after(client, "/configuracoes/https", ativo="1")
    assert runtime.services.settings.called("set_https") == [((True, "janela"), {})]
    runtime.services.settings.codes["set_https"] = "write_failed"
    assert "vale só até fechar" in flash_after(client, "/configuracoes/https")


@pytest.mark.parametrize(
    ("nova", "repetir", "message"),
    [
        ("curta", "curta", "A senha precisa ter pelo menos 8 caracteres."),
        ("x" * 1025, "x" * 1025, "A senha pode ter no máximo 1024 caracteres."),
        ("senha-boa-1", "senha-boa-2", "As duas senhas não são iguais."),
    ],
)
def test_senha_recusada_pela_rota(
    runtime: SimpleNamespace, client: TestClient, nova: str, repetir: str, message: str
) -> None:
    """A rota confere a senha antes do serviço: recusa sem chamar nada."""
    html = flash_after(client, "/configuracoes/senha", acao="salvar", nova=nova, repetir=repetir)
    assert message in html
    assert runtime.services.settings.called("set_password_hash") == []


def test_senha_criada_trocada_e_removida_sem_vazar(
    runtime: SimpleNamespace, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """O serviço só recebe o hash scrypt; a senha não aparece em log nem na página."""
    secret = "senha-muito-secreta-123"
    html = client.get(SETTINGS).text
    assert ">Criar senha</button>" in html and "Remover senha" not in html
    fields = {"minlength": 'minlength="8"', "auto": 'autocomplete="new-password"'}
    assert html.count(fields["minlength"]) == 2 and html.count(fields["auto"]) == 2
    with caplog.at_level("DEBUG"):
        page = flash_after(client, "/configuracoes/senha", acao="salvar", nova=secret, repetir=secret)
    assert "Senha criada." in page and secret not in page
    (((hashed, origin), _kw),) = runtime.services.settings.called("set_password_hash")
    assert hashed.startswith("scrypt$") and len(hashed.split("$")) == 6 and secret not in hashed
    assert origin == "janela"
    assert secret not in " ".join(f"{r.getMessage()} {getattr(r, 'dev', '')}" for r in caplog.records)
    runtime.store.change(web_password_hash="scrypt$x")
    html = client.get(SETTINGS).text
    remove = re.search(r'<button [^>]*value="remover"[^>]*>', html).group(0)
    assert "data-confirma=" in remove and ">Trocar senha</button>" in html
    page = flash_after(client, "/configuracoes/senha", acao="salvar", nova=PASSWORD, repetir=PASSWORD)
    assert "Senha trocada. Quem estava conectado pela rede precisa entrar de novo." in page
    page = flash_after(client, "/configuracoes/senha", acao="remover")
    assert "Senha removida. Ninguém entra pela rede sem senha." in page
    assert runtime.services.settings.called("clear_password") == [(("janela",), {})]
    assert act(client, "/configuracoes/senha", page=SETTINGS, acao="mostrar").status_code == 400


def test_abrir_pasta(runtime: SimpleNamespace, client: TestClient) -> None:
    """ok: sem mensagem; invalid: a mensagem da tabela."""
    html = flash_after(client, "/configuracoes/abrir-pasta")
    assert " mensagem" not in html
    runtime.services.settings.codes["open_data_folder"] = "invalid"
    assert "Não foi possível abrir a pasta de dados." in flash_after(client, "/configuracoes/abrir-pasta")


def test_importar_do_bufalos(tmp_path: Path) -> None:
    """Sem config.ini aparece o bloco; cada código vira a mensagem; ocupado responde 409 sem chamar."""
    runtime = make_runtime(tmp_path)
    client = local_app(runtime)
    settings = runtime.services.settings
    html = client.get(SETTINGS).text
    assert (
        'action="/configuracoes/importar"' in html
        and "Pasta do Bufalos Archiver ou caminho do config.ini" in html
    )
    page = flash_after(client, "/configuracoes/importar", origem='  "C:\\Bufalos"  ')
    assert (
        "Configuração importada. Feche e abra o Storio-Archiver para tudo valer." in page
        and "config.ini" in page
    )
    assert settings.called("import_from_bufalos") == [(('"C:\\Bufalos"', "janela"), {})]
    for code, text in (
        ("exists", "Já existe um config.ini na pasta de dados. Nada foi importado."),
        ("not_found", "Não achei um config.ini nesse lugar."),
    ):
        settings.codes["import_from_bufalos"] = {"code": code, "copied": [], "detail": ""}
        assert text in flash_after(client, "/configuracoes/importar", origem="D:\\x"), code
    runtime.services.archive.flow["busy"] = True
    busy = act(client, "/configuracoes/importar", page=SETTINGS, origem="D:\\x")
    assert (
        busy.status_code == 409 and "Espere a gravação e a varredura terminarem para importar." in busy.text
    )
    runtime.services.archive.flow["busy"] = False
    runtime.services.scan.scan["busy"] = True
    assert act(client, "/configuracoes/importar", page=SETTINGS, origem="D:\\x").status_code == 409
    assert len(settings.called("import_from_bufalos")) == 3


def test_ajuda(runtime: SimpleNamespace, client: TestClient) -> None:
    """Ajuda: versão, modo, pasta de dados (só local), o manual, as novidades e o .zip de suporte."""
    html = client.get("/ajuda").text
    assert "<h1>Ajuda</h1>" in html and "3.0.0.teste" in html
    assert str(runtime.paths.data_dir) in html.replace("<wbr>", "")
    assert 'id="manual"' in html and 'id="novidades"' in html and 'href="/log/suporte.zip"' in html


def test_encerrar_so_local_e_so_na_janela(
    tmp_path: Path, runtime: SimpleNamespace, client: TestClient
) -> None:
    """Na janela: confirmação; POST sem confirmado volta, com ele encerra; servidor e rede não encerram."""
    page = client.get("/encerrar").text
    assert (
        "<h1>Encerrar o Storio-Archiver?</h1>" in page
        and "O Storio-Archiver vai fechar neste computador." in page
    )
    runtime.services.archive.flow["busy"] = True
    page = client.get("/encerrar").text
    assert "Há uma gravação em andamento." in page and "Encerrar mesmo assim?" in page
    assert 'name="confirmado" value="1"' in page and 'href="/gravacao">Cancelar</a>' in page
    back = act(client, "/encerrar", page="/encerrar")
    assert back.status_code == 303 and back.headers["location"] == "/encerrar"
    assert not runtime.services.quit.requested
    done = act(client, "/encerrar", page="/encerrar", confirmado="1")
    assert done.status_code == 303 and done.headers["location"] == "/encerrado"
    assert runtime.services.quit.requested and runtime.services.quit.reason == "encerrar pela tela"
    closed = client.get("/encerrado").text
    assert "O Storio-Archiver foi encerrado." in closed and "Você já pode fechar esta janela." in closed
    server = local_app(make_runtime(tmp_path / "srv", mode="server"))
    assert server.get("/encerrar").status_code == 404
    assert act(server, "/encerrar", page="/gravacao", confirmado="1").status_code == 404
    _rede, remote = lan_app(tmp_path / "rede", control=True)
    assert remote.get("/encerrar").status_code == 403
    assert act(remote, "/encerrar", page="/gravacao", confirmado="1").status_code == 403
