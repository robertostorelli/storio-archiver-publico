"""Golden da configuração: o MESMO config.ini dá os MESMOS valores no legado e no app novo."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.config.loader import load_dotenv_into, load_settings, parse_ini_flat
from storio_archiver.config.model import Settings
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.paths import AppPaths

from .harness import LEGACY_ROOT, REPO_ROOT, LegacyRunError, LegacySandbox, create_sandbox

# Cada diferença declarada entre o legado e o app novo tem um teste `test_diferenca_<chave>` abaixo.
DIFERENCAS_DECLARADAS = {
    "id_padrao": "o legado embute um ID real de planilha como padrão; o app novo usa ''",
    "nada_gravado_ao_carregar": "o legado cria 'debug = false' e a pasta output/; o app novo não grava nada",
    "porcento_literal": "'%' solto quebra a interpolação do legado (leitura pela metade); o novo lê literal",
    "numeros_invalidos": "ssh_port e os float do ambiente inválidos derrubam o legado; o novo usa o padrão",
    "bom": "o legado não lê arquivo com BOM (tudo no padrão); o novo aceita",
    "dotenv_so_na_pasta_de_dados": "o legado procura o .env subindo desde src/; o novo lê só o de data_dir",
    "codigo_morto": "name, LTO_DRIVE_PATH, SPREADSHEET_PATH e OUTPUT_DIR não existem no app novo",
}

# Campo de Settings -> expressão que dá o mesmo valor no legado (config.<NOME EM MAIÚSCULAS>).
_HERDADOS = (
    "debug p5_ip p5_user p5_password p5_volume nsdchat_path use_ssh ssh_host ssh_port ssh_user "
    "ssh_password ssh_key_path ssh_use_sudo ssh_use_awsock ssh_nsdchat_path spreadsheet_id spreadsheet_page "
    "processar_logado scheduler_enabled scheduler_start scheduler_end google_creds_path lto_write_speed_mb "
    "lto_file_overhead"
)
LEGACY_FIELDS = {name: f"config.{name.upper()}" for name in _HERDADOS.split()}
LEGACY_FIELDS["env_nsdchat_path"] = "(os.getenv('NSDCHAT_PATH') or '')"  # lto_writer.py:137

# O p5_config é avaliado a partir do literal de main.py:163-178 (sem importar main.py).
LEGACY_SNIPPET = (
    "import ast, os\nimport config\n"
    "_tree = ast.parse(open(os.path.join(_SRC, 'main.py'), encoding='utf-8').read())\n"
    "_nodes = [n for n in ast.walk(_tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict)\n"
    "          and getattr(n.targets[0], 'id', '') == 'p5_config']\n"
    "_p5 = eval(compile(ast.Expression(_nodes[0].value), 'main.py', 'eval'), {'config': config})\n"
    "_dead = [hasattr(config, n) for n in ('P5_NAME', 'LTO_DRIVE_PATH', 'SPREADSHEET_PATH', 'OUTPUT_DIR')]\n"
    "golden_emit({'fields': {"
    + ", ".join(f"{name!r}: {expr}" for name, expr in LEGACY_FIELDS.items())
    + "}, 'p5_config': _p5, 'p5_keys': list(_p5), 'p5_line': _nodes[0].lineno, 'flat': config.APP_CONFIG,\n"
    "             'dead': _dead})"
)

EXEMPLO_LEGADO = "<config.ini.example do legado>"
EXEMPLO_NOVO = "<config.ini.example do app novo>"
ID_EMBUTIDO = "<ID embutido no legado>"

COMPLETO = (
    "[P5]\nname = P5\nip = 203.0.113.10\nuser = operador\npassword = senha-sintetica-1\n"
    "volume = /Volumes/teste\nnsdchat_path = C:\\Program Files\\ARCHIWARE\\P5\\bin\\nsdchat.exe\n"
    "use_ssh = true\nssh_host = 198.51.100.7\nssh_port = 2222\nssh_user = remoto\n"
    "ssh_password = senha-sintetica-2\nssh_key_path = chaves/id_teste\nssh_use_sudo = yes\n"
    "ssh_use_awsock = false\nssh_nsdchat_path = /opt/aw/bin/nsdchat\n\n"
    "[GoogleSheets]\nID = ID-FALSO-0000000000000000000000000000\nPage = Aba de teste\n"
    "json = credenciais-teste.json\nprocessar_Logado = true\n\n[General]\ndebug = true\n\n"
    "[Scheduler]\nscheduler_enabled = on\nscheduler_start = 22:30\nscheduler_end = 05:15\n"
)

SECOES_TROCADAS = (
    "[Scheduler]\nip = 203.0.113.20\nID = ID-FALSO-TROCADO-000000000000\ndebug = 1\n"
    "[General]\nscheduler_start = 20:00\npassword = primeira\nuser = alfa\n"
    "[P5]\nscheduler_enabled = false\nPage = Outra aba\nprocessar_Logado = yes\n"
    "[Qualquer Nome]\npassword = ultima-vence\nuse_ssh = 1\n"
)

VAZIAS = (
    "[P5]\nip =\nuser =\npassword =\nvolume =\nnsdchat_path =\nuse_ssh =\nssh_host =\nssh_user =\n"
    "ssh_password =\nssh_key_path =\nssh_use_sudo =\nssh_use_awsock =\nssh_nsdchat_path =\n"
    "[GoogleSheets]\nID =\nPage =\njson =\ncredentials =\nprocessar_Logado =\n"
    "[General]\ndebug =\n[Scheduler]\nscheduler_enabled =\nscheduler_start =\nscheduler_end =\n"
)

FALTANDO = "[P5]\nip = 203.0.113.30\nuser = beta\npassword = senha-sintetica-3\n"

MAIUSCULAS = (
    "[p5]\nIP = 203.0.113.40\nUser = Gama\nPASSWORD = SenhaSintetica4\nUse_SSH = TRUE\n"
    "SSH_Use_AwSock = No\nSSH_PORT = 2022\n[googlesheets]\nid = ID-FALSO-MINUSCULO-0000000000\n"
    "PAGE = ABA\nPROCESSAR_LOGADO = Yes\n[GENERAL]\nDEBUG = YES\n"
    "[SCHEDULER]\nScheduler_Enabled = ON\nSCHEDULER_START =   23:00\nscheduler_END = 04:00\n"
)

INTERPOLACAO = (
    "[DEFAULT]\nvolume = /Volumes/padrao\nip = 203.0.113.50\n[P5]\nip = 203.0.113.51\n"
    "password = 100%%seguro\nssh_host = %(ip)s\n[GoogleSheets]\nID = ID-FALSO-%(page)s\nPage = Aba\n"
)

SINTAXE = (
    "; comentário\n# outro\n[P5]\nip: 203.0.113.60\nuser = a = b\npassword = abc ; não é comentário\n"
    "volume = /Volumes/linha1\n    continua\n\n[GoogleSheets]\nID=ID-FALSO-SEM-ESPACO\nPage =   Aba   \n"
)

DOTENV_DEFINE = (
    "LTO_WRITE_SPEED_MB=80\nexport LTO_FILE_OVERHEAD='0.2'\nNSDCHAT_PATH=\"/opt/do env/nsdchat\"\n"
    "BASE=/dados\nGOOGLE_APPLICATION_CREDENTIALS=${BASE}/dotenv.json\n"
)
DOTENV_PERDE = "LTO_WRITE_SPEED_MB=80\nLTO_FILE_OVERHEAD=0.3\nBASE=/do-dotenv\nNSDCHAT_PATH=${BASE}/nsdchat\n"
ENV_CRED = "GOOGLE_APPLICATION_CREDENTIALS"
ENV_LTO = {"LTO_WRITE_SPEED_MB": "95.5", "LTO_FILE_OVERHEAD": " 1e-1 ", "NSDCHAT_PATH": "/opt/nsdchat"}


@dataclass(frozen=True)
class Caso:
    """Um cenário do golden: config.ini, variáveis de ambiente e .env sintéticos."""

    ini: str | bytes | None
    env: dict[str, str] = field(default_factory=dict)
    dotenv: str = ""


def _cred(*linhas: str) -> str:
    """Monta um config.ini mínimo com as linhas de credencial dadas."""
    return "[GoogleSheets]\nID = ID-FALSO-CRED\n" + "\n".join(linhas) + "\n"


CASOS = {
    "exemplo_do_legado": Caso(EXEMPLO_LEGADO),
    "exemplo_do_app_novo": Caso(EXEMPLO_NOVO),
    "completo": Caso(COMPLETO),
    "secoes_trocadas": Caso(SECOES_TROCADAS),
    "chaves_vazias": Caso(VAZIAS),
    "chaves_faltando": Caso(FALTANDO),
    "arquivo_ausente": Caso(None),
    "arquivo_vazio": Caso(""),
    "maiusculas": Caso(MAIUSCULAS),
    "bool_on_so_no_agendador": Caso(
        "[G]\ndebug = on\nuse_ssh = On\nssh_use_sudo = sim\nssh_use_awsock = 1\n"
    ),
    "bool_agendador_off": Caso("[G]\nscheduler_enabled = off\nprocessar_Logado = ON\nID = ID-FALSO-B\n"),
    "interpolacao_valida_e_default": Caso(INTERPOLACAO),
    "sintaxe_do_configparser": Caso(SINTAXE),
    "invalido_chave_repetida": Caso("[P5]\nip = 203.0.113.70\nip = 203.0.113.71\n"),
    "invalido_secao_repetida": Caso("[P5]\nip = 203.0.113.72\n[P5]\nuser = x\n"),
    "invalido_sem_secao": Caso("ip = 203.0.113.73\n[P5]\nuser = x\n"),
    "invalido_sem_separador": Caso("[P5]\nip = 203.0.113.74\nlinha solta\n"),
    "invalido_nao_utf8": Caso("[P5]\nip = 203.0.113.75\nuser = operação\n".encode("latin-1")),
    "cred_credentials_path": Caso(_cred("credentials_path = chave-a.json")),
    "cred_credentials_vence_json": Caso(_cred("json = chave-d.json", "credentials = chave-b.json")),
    "cred_json_path_absoluto": Caso(_cred("json_path = /dados/sinteticos/chave-c.json")),
    "cred_json": Caso(_cred("json = pasta/./chave-d.json")),
    "cred_vazio_passa_adiante": Caso(_cred("credentials_path =", "credentials =", "json = chave-d.json")),
    "cred_quatro_apelidos": Caso(
        _cred("json = d", "json_path = c", "credentials = b", "credentials_path = a")
    ),
    "cred_til_nao_expande": Caso(_cred("json = ~/chave.json")),
    "cred_env_relativa": Caso(_cred(), env={ENV_CRED: "do-ambiente.json"}),
    "cred_env_absoluta": Caso(_cred(), env={ENV_CRED: "/dados/env.json"}),
    "cred_env_vazia": Caso(_cred(), env={ENV_CRED: ""}),
    "cred_ini_vence_env": Caso(_cred("json = do-ini.json"), env={ENV_CRED: "/dados/env.json"}),
    "env_lto_e_nsdchat": Caso(COMPLETO, env=ENV_LTO),
    "env_nsdchat_vazio": Caso(COMPLETO, env={"NSDCHAT_PATH": ""}),
    "dotenv_define": Caso(_cred(), dotenv=DOTENV_DEFINE),
    "dotenv_nao_sobrescreve": Caso(
        FALTANDO, env={"LTO_WRITE_SPEED_MB": "150", "BASE": "/amb"}, dotenv=DOTENV_PERDE
    ),
    "dotenv_desligado": Caso(
        FALTANDO, env={"PYTHON_DOTENV_DISABLED": "TRUE"}, dotenv="LTO_WRITE_SPEED_MB=80\n"
    ),
}
# Casos acrescentados na revisão: sintaxes que o configparser do legado aceita e o golden não cobria.
EXTRAS: dict[str, str | bytes] = {
    "repetida_entre_secoes": "[A]\nip = 203.0.113.1\npassword = um\n[B]\nIP = 203.0.113.2\nPassword = dois\n",
    "espacos_em_volta": "[ P5 ]\n  ip   =   203.0.113.3  \n\tuser\t=\tana maria \npassword =  a  b \n",
    "igual_cerquilha_ponto_virgula": "[P5]\npassword = a=b#c;d\nuser = x # y\nvolume = /V ; z\nip = ;i\n",
    "secao_default_sozinha": "[DEFAULT]\nip = 203.0.113.4\ndebug = true\nID = ID-FALSO-DEF\n",
    "secao_default_herdada": "[DEFAULT]\nip = 203.0.113.4\ndebug = true\nID = ID-FALSO-DEF\n[P5]\nuser = d\n",
    "fim_de_linha_crlf": b"[P5]\r\nip = 203.0.113.6\r\nuser = crlf\r\nscheduler_start = 20:00 \r\n",
    "fim_de_linha_cr": b"[P5]\rip = 203.0.113.7\ruser = cr\r",
    "bool_aspas_e_zero": "[G]\ndebug = 'true'\nuse_ssh = TRUE \nscheduler_enabled = 0\nssh_use_sudo = Yes\n",
    "ssh_port_formas_do_int": "[G]\nssh_port = +2_2\n",
    "ssh_port_negativa": "[G]\nssh_port = -5\n",
    "cred_barra_invertida_e_espaco": _cred("json = C:\\chaves sinteticas\\a.json"),
    "cred_relativa_com_ponto_ponto": _cred("credentials = ./a/../b.json", "json = /dados/absoluta.json"),
    "valor_em_varias_linhas": "[P5]\npassword = l1\n  l2\n\n  l3\nuser = u\nscheduler_end = 21:00\n  22:00\n",
    "arquivo_todo_recuado": "\t[P5]\n\tip = 203.0.113.8\n\t  # nota\n\t[GoogleSheets]\n\tID = ID-FALSO-TAB\n",
    "acentos_e_outros_alfabetos": "[P5]\nuser = joão\npassword = sênha-sintética\nvolume = /V/ação 日本\n",
}
CASOS.update({nome: Caso(ini) for nome, ini in EXTRAS.items()})


def _texto_ini(ini: str | bytes | None) -> str | bytes | None:
    """Troca os marcadores de exemplo pelo conteúdo real dos arquivos de exemplo."""
    if ini == EXEMPLO_LEGADO:
        return (LEGACY_ROOT / "Bufalos" / "config.ini.example").read_bytes()
    if ini == EXEMPLO_NOVO:
        return (REPO_ROOT / "config.ini.example").read_bytes()
    return ini


def _paths(root: Path) -> AppPaths:
    """Monta os caminhos do app novo apontando para a mesma pasta que o legado lê."""
    return AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )


def _fotografia(root: Path) -> dict[str, bytes | None]:
    """Fotografa a pasta (nomes e conteúdo dos arquivos) para provar que o app novo não grava nada."""
    return {item.name: item.read_bytes() if item.is_file() else None for item in sorted(root.iterdir())}


def carregar_novo(sandbox: LegacySandbox, caso: Caso) -> tuple[Settings, dict[str, str]]:
    """Carrega a configuração com o app novo, conferindo que nada foi gravado."""
    env = sandbox.env(caso.env)
    antes = _fotografia(sandbox.root)
    load_dotenv_into(env, _paths(sandbox.root))
    settings = load_settings(_paths(sandbox.root), env)
    flat = parse_ini_flat(sandbox.config_file)
    assert _fotografia(sandbox.root) == antes, "o app novo gravou algo ao carregar"
    return settings, flat


def rodar_caso(tmp_path: Path, caso: Caso) -> tuple[Settings, dict[str, str], dict[str, Any], LegacySandbox]:
    """Roda o app novo e depois o legado sobre os mesmos arquivos; devolve os dois resultados."""
    sandbox = create_sandbox(tmp_path, _texto_ini(caso.ini), caso.dotenv)
    settings, flat = carregar_novo(sandbox, caso)
    legado = sandbox.run(LEGACY_SNIPPET, env=caso.env).value
    if "id" not in flat:  # diferença declarada "id_padrao": nunca reproduzir o ID real em mensagens
        assert len(legado["fields"]["spreadsheet_id"]) > 20
        legado["fields"]["spreadsheet_id"] = ID_EMBUTIDO
    return settings, flat, legado, sandbox


def diferencas(settings: Settings, legado: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
    """Lista os campos em que o app novo e o legado discordam: {campo: (novo, legado)}."""
    novo = {name: getattr(settings, name) for name in LEGACY_FIELDS}
    return {n: (novo[n], legado["fields"][n]) for n in LEGACY_FIELDS if novo[n] != legado["fields"][n]}


def test_campos_herdados_cobrem_o_contrato():
    nomes = [item.name for item in dataclasses.fields(Settings)]
    assert nomes[: nomes.index("p5_plan_id")] == list(LEGACY_FIELDS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_mesmo_config_mesmos_valores(tmp_path: Path, nome: str):
    settings, flat, legado, _ = rodar_caso(tmp_path, CASOS[nome])
    diff = diferencas(settings, legado)
    if "id" not in flat:
        assert diff.pop("spreadsheet_id") == ("", ID_EMBUTIDO)
    assert diff == {}
    assert settings.p5_config() == legado["p5_config"]
    assert list(settings.p5_config()) == legado["p5_keys"]
    plano_legado = {key.lower(): value for key, value in legado["flat"].items()}
    if "debug" not in flat:  # o legado injeta a chave que tentou gravar
        assert plano_legado.pop("debug", "false") == "false"
    assert flat == plano_legado


def test_p5_config_tem_as_14_chaves_de_main_py(tmp_path: Path):
    settings, _, legado, _ = rodar_caso(tmp_path, CASOS["completo"])
    assert 163 <= legado["p5_line"] <= 178 and len(legado["p5_keys"]) == 14
    esperado = [(key, legado["p5_config"][key]) for key in legado["p5_keys"]]
    assert list(settings.p5_config().items()) == esperado
    assert settings.p5_config()["ssh_port"] == 2222 and settings.p5_config()["ssh_use_awsock"] is False


def test_cada_diferenca_declarada_tem_teste():
    assert all(f"test_diferenca_{chave}" in globals() for chave in DIFERENCAS_DECLARADAS)


def test_diferenca_id_padrao(tmp_path: Path):
    settings, _, legado, _ = rodar_caso(tmp_path, CASOS["chaves_faltando"])
    assert settings.spreadsheet_id == "" and legado["fields"]["spreadsheet_id"] == ID_EMBUTIDO


def test_diferenca_nada_gravado_ao_carregar(tmp_path: Path):
    _, _, _, ausente = rodar_caso(tmp_path / "a", CASOS["arquivo_ausente"])
    assert "debug = false" in ausente.config_file.read_text(encoding="utf-8")
    assert (ausente.root / "output").is_dir()
    original = "# comentário do usuário\n[P5]\nIP = 203.0.113.80\n"
    _, _, _, sem_debug = rodar_caso(tmp_path / "b", Caso(original))
    regravado = sem_debug.config_file.read_text(encoding="utf-8")
    assert "# comentário" not in regravado and "debug = false" in regravado  # o legado reescreveu o arquivo
    limpo = create_sandbox(tmp_path / "c", original)
    carregar_novo(limpo, Caso(original))  # confere por dentro que nada foi gravado
    assert limpo.config_file.read_text(encoding="utf-8") == original and not (limpo.root / "output").exists()


def test_diferenca_porcento_literal(tmp_path: Path):
    ini = "[P5]\nip = 203.0.113.81\n[S]\npassword = abc%def\nuser = joana\n[T]\nscheduler_start = 22:00\n"
    settings, flat, legado, _ = rodar_caso(tmp_path, Caso(ini))
    assert (settings.p5_password, settings.p5_user, settings.scheduler_start) == ("abc%def", "joana", "22:00")
    assert flat["password"] == "abc%def"
    campos = legado["fields"]  # o legado leu só a seção anterior ao erro e seguiu com os padrões
    lidos = [campos[nome] for nome in ("p5_ip", "p5_password", "p5_user")]
    assert lidos == ["203.0.113.81", "", "administrador"]
    assert campos["scheduler_start"] == "21:00"


@pytest.mark.parametrize(
    ("ini", "env", "campo", "padrao"),
    [
        ("[P5]\nssh_port =\n", {}, "ssh_port", 22),
        ("[P5]\nssh_port = vinte\n", {}, "ssh_port", 22),
        ("[P5]\nip = 203.0.113.82\n", {"LTO_WRITE_SPEED_MB": "rapido"}, "lto_write_speed_mb", 120.0),
        ("[P5]\nip = 203.0.113.82\n", {"LTO_FILE_OVERHEAD": ""}, "lto_file_overhead", 0.05),
    ],
)
def test_diferenca_numeros_invalidos(tmp_path: Path, ini: str, env: dict, campo: str, padrao: float):
    caso = Caso(ini, env=env)
    sandbox = create_sandbox(tmp_path, caso.ini)
    settings, _ = carregar_novo(sandbox, caso)
    assert getattr(settings, campo) == padrao
    legado = sandbox.run(LEGACY_SNIPPET, env=env, check=False)
    assert legado.returncode != 0 and "ValueError" in legado.stderr


def test_diferenca_bom(tmp_path: Path):
    ini = b"\xef\xbb\xbf" + b"[P5]\nip = 203.0.113.83\nuser = delta\n[GoogleSheets]\nID = ID-FALSO-BOM\n"
    settings, flat, legado, _ = rodar_caso(tmp_path, Caso(ini))
    assert (settings.p5_ip, settings.p5_user) == ("203.0.113.83", "delta")
    assert settings.spreadsheet_id == "ID-FALSO-BOM"
    assert set(flat) == {"ip", "user", "id"}
    assert legado["flat"] == {} and legado["fields"]["p5_ip"] == "192.168.1.11"


def test_diferenca_dotenv_so_na_pasta_de_dados(tmp_path: Path):
    caso = Caso(COMPLETO)
    sandbox = create_sandbox(tmp_path, caso.ini)
    (sandbox.src_dir / ".env").write_text("LTO_WRITE_SPEED_MB=77\n", encoding="utf-8")
    settings, _ = carregar_novo(sandbox, caso)
    legado = sandbox.run(LEGACY_SNIPPET).value
    assert settings.lto_write_speed_mb == 120.0 and legado["fields"]["lto_write_speed_mb"] == 77.0


def test_diferenca_codigo_morto(tmp_path: Path):
    _, _, legado, _ = rodar_caso(tmp_path, CASOS["completo"])
    nomes = {item.name for item in dataclasses.fields(Settings)}
    assert legado["dead"] == [True, True, True, True]
    assert not nomes & {"name", "p5_name", "lto_drive_path", "spreadsheet_path", "output_dir"}


def _campos_do_legado(sandbox: LegacySandbox, trecho: str = "") -> dict[str, Any]:
    """Roda um trecho no legado (logo depois de importar config) e devolve os campos herdados."""
    snippet = LEGACY_SNIPPET.replace("import config\n", "import config\n" + trecho, 1)
    return {"fields": sandbox.run(snippet).value["fields"]}


def test_o_que_o_app_novo_grava_o_legado_le_igual(tmp_path: Path):
    ini = "# comentário\n  [P5]\n  ip = 203.0.113.90\n  [GoogleSheets]\n  ID = ID-FALSO-GRAVA\n  [General]\n"
    sandbox = create_sandbox(tmp_path, ini)
    store = ConfigStore(_paths(sandbox.root), sandbox.env())
    store.set_processar_logado(True)
    store.set_scheduler(False, "22:15", "5:45")
    store.set_debug(True)
    novo = store.set_values("P5", {"password": "100%-sintética", "ssh_port": "2200", "use_ssh": "yes"})
    assert sandbox.config_file.read_text(encoding="utf-8").startswith("# comentário\n  [P5]\n")
    assert [novo.debug, novo.processar_logado, novo.use_ssh, novo.ssh_port] == [True, True, True, 2200]
    assert diferencas(novo, _campos_do_legado(sandbox)) == {}  # em memória = o que o legado lê do arquivo
    assert diferencas(load_settings(_paths(sandbox.root), sandbox.env()), _campos_do_legado(sandbox)) == {}


def test_o_que_o_legado_grava_o_app_novo_le_igual(tmp_path: Path):
    sandbox = create_sandbox(tmp_path, COMPLETO)
    trecho = "config.set_debug(False)\nconfig.set_processar_logado(False)\n"
    trecho += "config.set_scheduler_config(False, ' 19:30 ', '07:05')\n"
    legado = _campos_do_legado(sandbox, trecho)  # valores em memória do legado depois de gravar
    novo = load_settings(_paths(sandbox.root), sandbox.env())
    assert diferencas(novo, legado) == {}
    assert [novo.debug, novo.processar_logado, novo.scheduler_enabled] == [False, False, False]
    assert [novo.scheduler_start, novo.scheduler_end, novo.p5_user] == ["19:30", "07:05", "operador"]


# O alvo dos bloqueios não existe: se o harness falhar, nada do legado se perde (e o teste limpa o que criou).
ALVO = LEGACY_ROOT / "_golden_teste_bloqueio"
ENGOLE = "import socket\ntry:\n    socket.create_connection(('203.0.113.1', 9))\nexcept Exception:\n    pass"
BLOQUEIOS = {
    "tcp": "import socket\nsocket.socket().connect(('203.0.113.1', 9))",
    "tcp_engolido": ENGOLE,
    "udp": "import socket\nsocket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('203.0.113.1', 9))",
    "dns": "import socket\nsocket.getaddrinfo('exemplo.invalid', 80)",
    "processo": "import subprocess, sys\nsubprocess.run([sys.executable, '-c', 'pass'])",
    "criar": "open(ALVO, 'w')",
    "mover": "open('t', 'w').close()\nos.replace('t', ALVO)",
    "ligar": "open('t', 'w').close()\nos.link('t', ALVO)",
    "atalho": "os.symlink('t', ALVO)",
    "dir_fd": "os.open(os.path.basename(ALVO), os.O_CREAT, dir_fd=os.open(os.path.dirname(ALVO), 0))",
    "apagar": "os.remove(ALVO)",
}


@pytest.mark.parametrize("nome", sorted(BLOQUEIOS))
def test_harness_bloqueia_rede_processo_e_gravacao_no_legado(tmp_path: Path, nome: str):
    sandbox = create_sandbox(tmp_path)
    try:
        with pytest.raises(LegacyRunError, match="operação bloqueada"):
            sandbox.run(f"import os\nALVO = {str(ALVO)!r}\n{BLOQUEIOS[nome]}\ngolden_emit(1)", check=False)
        assert not ALVO.exists() and not ALVO.is_symlink()
    finally:
        ALVO.unlink(missing_ok=True)


def test_harness_deixa_passar_o_que_nao_sai_da_maquina(tmp_path: Path):
    trecho = "import socket, subprocess, sys\n"
    trecho += (
        "filho = subprocess.run([sys.executable, '-c', 'print(7)'], capture_output=True).stdout.decode()\n"
    )
    trecho += f"lido = len(open({str(LEGACY_ROOT / 'Bufalos' / 'config.ini.example')!r}).read()) > 0\n"
    trecho += "golden_emit([socket.getaddrinfo('127.0.0.1', 80)[0][4][0], filho.strip(), lido])"
    resultado = create_sandbox(tmp_path).run(trecho, allow_subprocess=True)
    assert resultado.value == ["127.0.0.1", "7", True] and resultado.blocked == []
