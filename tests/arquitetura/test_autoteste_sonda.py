"""Autoteste da sonda de import: ela acusa o que o pacote faz ao ser importado e poupa as bibliotecas."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

import pytest

from .test_import_limpo import SONDA, problemas

LIMPO = {"erro": "", "arquivos": [], "sockets": [], "threads": [], "processos": []}

# Módulos do pacote plantado. {fora} vira uma pasta que não é a de trabalho nem a do pacote.
DO_PACOTE = {
    "limpo": '"""Não faz nada."""\nVALOR = 1\n',
    "grava": 'from pathlib import Path\nPath("efeito.txt").write_text("x")\n',
    "grava_fora": 'from pathlib import Path\nPath(r"{fora}", "dados.log").write_text("x")\n',
    "cria_pasta": 'import os\nos.mkdir(os.path.join(r"{fora}", "nova"))\n',
    "le": 'from pathlib import Path\nTEXTO = Path(r"{fora}", "config.ini").read_text()\n',
    "conecta": "import socket\nsocket.socket()\n",
    "dispara": "import threading\nthreading.Thread(target=print).start()\n",
    "processo": 'import subprocess\nimport sys\nsubprocess.run([sys.executable, "-c", "pass"])\n',
    "sai": "raise SystemExit(3)\n",
    "usa_terceiro": "import terceiro_barulhento\nVALOR = terceiro_barulhento.VALOR\n",
    "chama_terceiro": "import terceiro_quieto\nterceiro_quieto.abrir()\n",
    "usa_discador": "import terceiro_discador\n",
}

# Bibliotecas de fora do pacote: o que elas fazem ao serem importadas não é culpa de quem as importa.
DE_TERCEIROS = {
    "terceiro_barulhento": (
        "import socket\nimport threading\nfrom pathlib import Path\n"
        "socket.socket().close()\nthreading.Thread(target=int).start()\n"
        "VALOR = Path(__file__).read_text()\n"
    ),
    "terceiro_quieto": "import socket\n\n\ndef abrir():\n    return socket.socket()\n",
    "terceiro_discador": (
        "import socket\nSOQUETE = socket.socket()\n"
        'try:\n    SOQUETE.connect(("127.0.0.1", 9))\nexcept Exception:\n    pass\n'
    ),
}


@pytest.fixture(scope="module")
def relato(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Planta um pacote e três bibliotecas em pasta temporária e devolve o relato da sonda."""
    raiz = tmp_path_factory.mktemp("sonda")
    pacote, terceiros, fora, cwd = (raiz / n for n in ("fonte/plantado", "terceiros", "fora", "cwd"))
    for pasta in (pacote, terceiros, fora, cwd):
        pasta.mkdir(parents=True)
    (fora / "config.ini").write_text("[P5]\n", encoding="utf-8")
    (pacote / "__init__.py").write_text('"""Pacote plantado."""\n', encoding="utf-8")
    for nome, texto in DO_PACOTE.items():
        (pacote / f"{nome}.py").write_text(texto.replace("{fora}", str(fora)), encoding="utf-8")
    for nome, texto in DE_TERCEIROS.items():
        (terceiros / f"{nome}.py").write_text(texto, encoding="utf-8")
    caminhos = os.pathsep.join([str(pacote.parent), str(terceiros)])
    env = {**os.environ, "PYTHONPATH": caminhos, "PYTHONDONTWRITEBYTECODE": "1"}
    nomes = [f"plantado.{nome}" for nome in DO_PACOTE]
    comando = [sys.executable, "-B", str(SONDA), str(raiz / "relato.json"), str(pacote), *nomes]
    subprocess.run(comando, cwd=cwd, env=env, capture_output=True, timeout=120, check=False)  # noqa: S603
    return json.loads((raiz / "relato.json").read_text(encoding="utf-8"))


def test_modulo_limpo_nao_e_acusado(relato: dict[str, dict[str, Any]]) -> None:
    """Um módulo que só define constante sai com o relato vazio e sem problema nenhum."""
    assert relato["plantado.limpo"] == LIMPO
    assert problemas("plantado.limpo", relato["plantado.limpo"]) == []


def test_gravar_na_pasta_de_trabalho_e_acusado(relato: dict[str, dict[str, Any]]) -> None:
    """Gravar na pasta de trabalho aparece com o arquivo e com a linha do pacote que gravou."""
    arquivos = relato["plantado.grava"]["arquivos"]
    assert any("efeito.txt" in item and "plantado/grava.py:2" in item for item in arquivos)
    assert any(item.startswith("apareceu na pasta de trabalho: efeito.txt") for item in arquivos)


def test_gravar_fora_das_pastas_vigiadas_e_acusado(relato: dict[str, dict[str, Any]]) -> None:
    """Gravar ou criar pasta em outro lugar (ex.: a pasta de dados) também é efeito do import."""
    gravou = relato["plantado.grava_fora"]["arquivos"]
    assert any("abriu para gravar" in item and "plantado/grava_fora.py:2" in item for item in gravou)
    criou = relato["plantado.cria_pasta"]["arquivos"]
    assert any("os.mkdir" in item and "plantado/cria_pasta.py:2" in item for item in criou)


def test_ler_arquivo_e_acusado(relato: dict[str, dict[str, Any]]) -> None:
    """Ler um arquivo de dados no import (ex.: o config.ini) é acusado; ler o próprio .py não é."""
    arquivos = relato["plantado.le"]["arquivos"]
    assert len(arquivos) == 1 and arquivos[0].startswith("leu: ")
    assert "config.ini" in arquivos[0] and "plantado/le.py:2" in arquivos[0]


def test_socket_thread_processo_e_saida_sao_acusados(relato: dict[str, dict[str, Any]]) -> None:
    """Socket (bloqueado), thread, processo filho e SystemExit no import aparecem no relato."""
    assert relato["plantado.conecta"]["sockets"] == ["criou um socket em fonte/plantado/conecta.py:2"]
    assert "socket bloqueado" in relato["plantado.conecta"]["erro"]
    assert relato["plantado.dispara"]["threads"]
    assert relato["plantado.processo"]["processos"] == ["subprocess.Popen em fonte/plantado/processo.py:3"]
    assert "SystemExit" in relato["plantado.sai"]["erro"]
    assert len(problemas("plantado.processo", relato["plantado.processo"])) == 1


def test_o_que_a_biblioteca_faz_ao_ser_importada_nao_conta(relato: dict[str, dict[str, Any]]) -> None:
    """Socket, thread e leitura feitos por uma biblioteca no import dela não são culpa do pacote."""
    assert relato["plantado.usa_terceiro"] == LIMPO


def test_chamar_a_biblioteca_no_import_conta(relato: dict[str, dict[str, Any]]) -> None:
    """Se o pacote chama, no nível do módulo, uma função que abre socket, a linha do pacote é acusada."""
    achado = relato["plantado.chama_terceiro"]
    assert achado["sockets"] == ["criou um socket em fonte/plantado/chama_terceiro.py:2"]


def test_conexao_de_rede_conta_sempre(relato: dict[str, dict[str, Any]]) -> None:
    """Tentar conectar durante um import é bloqueado e acusado, mesmo dentro de uma biblioteca."""
    assert relato["plantado.usa_discador"]["sockets"] == ["tentou conectar em biblioteca importada"]
