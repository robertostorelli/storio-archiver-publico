"""Sonda do teste de import limpo: importa cada módulo e relata, em JSON, o que o import fez."""

from __future__ import annotations

import importlib
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

ESCRITA = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
EVENTOS_DE_CAMINHO = ("os.mkdir", "os.rename", "os.symlink", "os.link", "os.remove", "os.rmdir")
EVENTOS_DE_THREAD = ("_thread.start_new_thread", "_thread.start_joinable_thread")
EVENTOS_DE_DOIS_CAMINHOS = ("os.rename", "os.symlink", "os.link")
EVENTOS_DE_PROCESSO = ("subprocess.Popen", "os.system", "os.posix_spawn", "os.exec", "os.fork", "os.spawn")
EVENTOS_DE_SOCKET = ("socket.__new__", "socket.connect")
VIGIADOS = frozenset(
    ("open", *EVENTOS_DE_CAMINHO, *EVENTOS_DE_THREAD, *EVENTOS_DE_PROCESSO, *EVENTOS_DE_SOCKET)
)
MAQUINA_DE_IMPORT = "<frozen importlib._bootstrap"


class Sonda:
    """Anota arquivos lidos e gravados, sockets, threads e processos enquanto um import está em andamento."""

    def __init__(self, pastas: list[str]) -> None:
        """Começa desligada, vigiando as pastas dadas (a de trabalho e, por último, a do pacote)."""
        self.pastas = [os.path.join(os.path.abspath(p), "") for p in pastas]
        self.ativa = False
        self.limpar()

    def limpar(self) -> None:
        """Esvazia as anotações, para começar o relato de outro módulo."""
        self.arquivos: list[str] = []
        self.sockets: list[str] = []
        self.threads: list[str] = []
        self.processos: list[str] = []

    def auditar(self, evento: str, args: tuple[Any, ...]) -> None:
        """Gancho de auditoria do Python: anota o que o pacote fez e bloqueia socket e conexão."""
        if not self.ativa or evento not in VIGIADOS:
            return
        quem = self.autor()
        if evento == "open":
            grava = isinstance(args[2], int) and bool(args[2] & ESCRITA)
            if grava or quem:
                self.anotar_caminho(args[0], "abriu para gravar" if grava else "leu", quem)
        elif evento in EVENTOS_DE_CAMINHO:
            for caminho in args[: 2 if evento in EVENTOS_DE_DOIS_CAMINHOS else 1]:
                self.anotar_caminho(caminho, evento, quem)
        elif evento == "socket.connect":
            self.sockets.append(f"tentou conectar em {quem or 'biblioteca importada'}")
            raise RuntimeError("conexão bloqueada: importar um módulo não pode abrir conexão")
        elif quem:
            self.anotar_acao(evento, args, quem)

    def anotar_acao(self, evento: str, args: tuple[Any, ...], quem: str) -> None:
        """Anota socket, thread ou processo criado por código do pacote (o socket é bloqueado)."""
        if evento == "socket.__new__":
            self.sockets.append(f"criou um socket em {quem}")
            raise RuntimeError("socket bloqueado: importar um módulo não pode abrir conexão")
        if evento in EVENTOS_DE_THREAD:
            self.threads.append(f"{getattr(args[0], '__qualname__', repr(args[0]))} em {quem}")
        else:
            self.processos.append(f"{evento} em {quem}")

    def anotar_caminho(self, caminho: object, acao: str, quem: str) -> None:
        """Guarda o caminho se o pacote causou a ação ou se ela caiu em pasta vigiada (sem __pycache__)."""
        if not isinstance(caminho, str | bytes | os.PathLike):
            return
        completo = os.path.abspath(os.fsdecode(caminho))
        vigiado = any(completo.startswith(p) for p in self.pastas)
        if "__pycache__" not in completo and (quem or vigiado):
            self.arquivos.append(f"{acao}: {completo} em {quem or 'linha não identificada'}")

    def autor(self) -> str:
        """Acha a linha do pacote que causou o efeito ("arquivo:linha"); vazio se foi biblioteca importada."""
        pacote = self.pastas[-1]
        raiz = os.path.dirname(os.path.dirname(pacote[:-1]))
        quadro = sys._getframe(1)
        while quadro is not None:
            arquivo = quadro.f_code.co_filename
            if arquivo.startswith(pacote):
                relativo = os.path.relpath(arquivo, raiz).replace(os.sep, "/")  # igual em todo sistema
                return f"{relativo}:{quadro.f_lineno}"
            if arquivo.startswith(MAQUINA_DE_IMPORT):
                return ""
            quadro = quadro.f_back
        return ""

    def importar(self, modulo: str, cwd: Path) -> dict[str, Any]:
        """Importa um módulo vigiando os efeitos; devolve o relato desse import."""
        self.limpar()
        antes = conteudo(cwd)
        erro: BaseException | None = None
        self.ativa = True
        try:
            importlib.import_module(modulo)
        except BaseException as exc:  # noqa: B036 - SystemExit durante o import também é efeito colateral
            erro = exc
        finally:
            self.ativa = False
        texto = "".join(traceback.format_exception(erro, limit=-6)) if erro else ""
        novos = sorted(conteudo(cwd) - antes)
        arquivos = self.arquivos + [f"apareceu na pasta de trabalho: {nome}" for nome in novos]
        achados = {"arquivos": arquivos, "sockets": self.sockets, "threads": self.threads}
        return {"erro": texto, **achados, "processos": self.processos}


def conteudo(pasta: Path) -> set[str]:
    """Lista tudo o que existe dentro da pasta (caminhos relativos)."""
    return {p.relative_to(pasta).as_posix() for p in pasta.rglob("*")}


def main(argv: list[str]) -> None:
    """Uso: _sonda_import.py <saida.json> <pasta do pacote> <módulo> [<módulo> ...]."""
    saida, pacote, modulos = Path(argv[0]), argv[1], argv[2:]
    cwd = Path.cwd()
    sonda = Sonda([str(cwd), os.path.realpath(pacote)])
    sys.addaudithook(sonda.auditar)
    relato = {modulo: sonda.importar(modulo, cwd) for modulo in modulos}
    saida.write_text(json.dumps(relato, ensure_ascii=False, indent=1), encoding="utf-8")
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
