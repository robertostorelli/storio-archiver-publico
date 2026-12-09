"""Testes da máscara de segredos (valores sempre sintéticos)."""

from __future__ import annotations

import json

from storio_archiver.config.model import Settings
from storio_archiver.config.redaction import Redactor, add_settings_secrets, redactor_for

# Montado em partes para nenhum verificador de segredos confundir o teste com uma chave real.
BEGIN = "-----BEGIN " + "PRIVATE KEY-----"
END = "-----END " + "PRIVATE KEY-----"
CAMPO = "private" + "_key"


def test_troca_senhas_conhecidas_em_qualquer_ponto_do_texto():
    redactor = Redactor(["senha-sintetica-1", "outra senha com espaço"])
    texto = "p5_config={'password': 'senha-sintetica-1'} login senha-sintetica-1; ssh=outra senha com espaço."
    assert redactor.redact(texto) == "p5_config={'password': '***'} login ***; ssh=***."


def test_segredo_vazio_ou_curto_e_ignorado():
    redactor = Redactor(["", "abc"])
    redactor.add("123")
    assert redactor.redact("abc 123 e mais nada") == "abc 123 e mais nada"
    redactor.add("abcd")
    assert redactor.redact("abcd abc") == "*** abc"


def test_segredo_maior_e_trocado_antes_do_menor_que_ele_contem():
    redactor = Redactor(["senha", "senha-completa-sintetica"])
    assert redactor.redact("x=senha-completa-sintetica y=senha") == "x=*** y=***"


def test_awsock_esconde_a_senha_mesmo_curta_ou_desconhecida():
    redactor = Redactor()
    comando = "/usr/local/aw/bin/nsdchat -s awsock://operador:abc@127.0.0.1 -c"
    assert redactor.redact(comando) == "/usr/local/aw/bin/nsdchat -s awsock://operador:***@127.0.0.1 -c"
    assert redactor.redact("awsock://u:se:nh@a@127.0.0.1") == "awsock://u:***@127.0.0.1"
    assert redactor.redact("awsock://127.0.0.1 sem senha") == "awsock://127.0.0.1 sem senha"


def test_awsock_esconde_senha_desconhecida_com_espaco():
    redactor = Redactor()
    assert (
        redactor.redact("nsdchat -s awsock://ana:a b@127.0.0.1 -c")
        == "nsdchat -s awsock://ana:***@127.0.0.1 -c"
    )
    lista = "cmd=['nsdchat', '-s', 'awsock://ana:senha com espaço@203.0.113.5', '-c']"
    assert redactor.redact(lista) == "cmd=['nsdchat', '-s', 'awsock://ana:***@203.0.113.5', '-c']"
    assert redactor.redact("awsock://ana:x y@127.0.0.1\noutra linha a@b") == (
        "awsock://ana:***@127.0.0.1\noutra linha a@b"
    )
    assert (
        redactor.redact("awsock://ana:sem arroba depois\nlinha a@b")
        == "awsock://ana:sem arroba depois\nlinha a@b"
    )


def test_awsock_com_senha_conhecida_nao_vaza_nenhum_pedaco():
    redactor = Redactor(["senha-sintetica-1"])
    assert redactor.redact("cmd=nsdchat -s awsock://ana:senha-sintetica-1@127.0.0.1") == (
        "cmd=nsdchat -s awsock://ana:***@127.0.0.1"
    )


def test_bloco_de_chave_privada_e_mascarado_por_inteiro():
    redactor = Redactor()
    bloco = f"{BEGIN}\nCONTEUDO+SINTETICO/LINHA1\nCONTEUDO+SINTETICO/LINHA2==\n{END}"
    assert redactor.redact(f"antes\n{bloco}\ndepois") == "antes\n[chave privada ***]\ndepois"
    rsa = bloco.replace("PRIVATE", "RSA PRIVATE")
    assert redactor.redact(rsa) == "[chave privada ***]"
    em_json = '{"' + CAMPO + '": "' + bloco.replace("\n", "\\n") + '\\n", "client_email": "x"}'
    assert redactor.redact(em_json) == '{"' + CAMPO + '": "[chave privada ***]\\n", "client_email": "x"}'


def test_bloco_de_chave_privada_cortado_tambem_e_mascarado():
    redactor = Redactor()
    assert redactor.redact(f"erro ao ler: {BEGIN}\nCONTEUDO+SINTETICO") == "erro ao ler: [chave privada ***]"


def test_id_da_planilha_mantem_os_4_primeiros_caracteres():
    settings = Settings(spreadsheet_id="1AbC-ID-FALSO-000000000000000000")
    texto = "spreadsheet_id='1AbC-ID-FALSO-000000000000000000', page='Aba'"
    assert redactor_for(settings).redact(texto) == "spreadsheet_id='1AbC***', page='Aba'"


def test_id_curto_nao_revela_metade():
    redactor = Redactor()
    redactor.add("ID123456", keep=4)
    assert redactor.redact("id=ID123456") == "id=***"


def test_redactor_for_cobre_senhas_hash_e_id():
    settings = Settings(
        p5_password="senha-sintetica-1",
        ssh_password="senha-sintetica-2",
        web_password_hash="scrypt$sintetico$0001",
        spreadsheet_id="ZZZZ-ID-FALSO-11111111111111111",
        p5_user="administrador",
    )
    saida = redactor_for(settings).redact(
        "senha-sintetica-1 senha-sintetica-2 scrypt$sintetico$0001 ZZZZ-ID-FALSO-11111111111111111 admin"
    )
    assert saida == "*** *** *** ZZZZ*** admin"


def test_segredos_novos_entram_quando_a_configuracao_muda():
    redactor = redactor_for(Settings(p5_password="senha-antiga-sintetica"))
    add_settings_secrets(redactor, Settings(p5_password="senha-nova-sintetica"))
    assert redactor.redact("senha-antiga-sintetica senha-nova-sintetica") == "*** ***"


def test_senha_com_barra_aspas_ou_acento_nao_vaza_dentro_de_repr_nem_de_json():
    senha = "se nha\\com\"aspas'ção"
    settings = Settings(p5_password=senha, ssh_password="it's só-sintética")
    redactor = redactor_for(settings)
    config = settings.p5_config()
    comando = ["nsdchat", "-s", f"awsock://ana:{senha}@127.0.0.1"]
    textos = [repr(config), json.dumps(config), json.dumps(config, ensure_ascii=False), f"cmd={comando}"]
    for texto in textos:
        limpo = redactor.redact(texto)
        assert "aspas" not in limpo and "nha" not in limpo and "sint" not in limpo, limpo
    assert redactor.redact(repr({"password": senha})) == "{'password': '***'}"
    assert redactor.redact(json.dumps({"password": senha})) == '{"password": "***"}'
