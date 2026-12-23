"""
Abre o Jarvis sem o PowerShell. O que apareceria lá vai para logs/jarvis.log.

    --escondido    abre só com o ícone perto do relógio
"""

import ctypes
import os
import subprocess
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

from core.instancia import chamar_aberto  # noqa: E402

LOG = PASTA / "logs" / "jarvis.log"
# Códigos de quando o Windows fecha o programa ao sair ou desligar; não são erros
_FECHADO_PELO_WINDOWS = {0xC000013A, 0x40010004}


def _preparar_log():
    LOG.parent.mkdir(exist_ok=True)
    try:
        # O anterior fica guardado: se o Jarvis cair, abrir de novo não apaga o motivo
        LOG.replace(LOG.with_name("jarvis-anterior.log"))
    except OSError:
        pass  # é a primeira vez, ou outro Jarvis que está abrindo já usa o arquivo


def _python() -> Path:
    # Com dois cliques neste arquivo, o Windows usa o Python de fora do venv
    do_venv = PASTA / "venv" / "Scripts" / "python.exe"
    return do_venv if do_venv.exists() else Path(sys.executable).with_name("python.exe")


def abrir(opcoes: list[str]) -> int:
    """Roda o main.py até ele terminar e devolve o código de saída"""
    _preparar_log()
    ambiente = {**os.environ, "JARVIS_LOG": str(LOG), "PYTHONIOENCODING": "utf-8"}
    with LOG.open("ab") as log:
        # O terminal existe, mas invisível. Sem ele, cada comando do Windows que o
        # Jarvis usa abriria uma janela preta por um instante
        return subprocess.run(
            [str(_python()), "-u", str(PASTA / "main.py"), *opcoes],
            cwd=PASTA, env=ambiente, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).returncode


def main():
    if chamar_aberto():
        return
    codigo = abrir(sys.argv[1:])
    if codigo and codigo not in _FECHADO_PELO_WINDOWS:
        ctypes.windll.user32.MessageBoxW(
            None, "O Jarvis parou por causa de um erro.\n\n"
                  "O registro vai abrir no Bloco de Notas. O motivo costuma estar no fim.",
            "Jarvis", 0x10)
        subprocess.Popen(["notepad", str(LOG)])


if __name__ == "__main__":
    main()
