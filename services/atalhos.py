"""
Atalhos do Jarvis no Windows: um no menu Iniciar e outro na pasta Inicializar,
que o Windows abre sozinho quando a pessoa entra.
"""

import os
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent
_MENU = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
MENU_INICIAR = _MENU / "Jarvis.lnk"
INICIALIZAR = _MENU / "Startup" / "Jarvis.lnk"


def _criar(atalho: Path, opcoes: str = ""):
    import pythoncom
    import win32com.client

    # O menu do ícone roda em outra thread, e cada uma precisa iniciar o COM
    pythoncom.CoInitialize()
    try:
        atalho.parent.mkdir(parents=True, exist_ok=True)
        lnk = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(atalho))
        # pythonw é o Python sem janela de terminal
        lnk.TargetPath = str(Path(sys.executable).with_name("pythonw.exe"))
        lnk.Arguments = f'"{PASTA / "Jarvis.pyw"}" {opcoes}'.strip()
        lnk.WorkingDirectory = str(PASTA)
        lnk.IconLocation = str(PASTA / "ui" / "jarvis.ico")
        lnk.Description = "Assistente de voz"
        lnk.Save()
    finally:
        lnk = None  # solta o objeto antes de fechar o COM
        pythoncom.CoUninitialize()


def criar_no_menu():
    _criar(MENU_INICIAR)


def abre_com_windows() -> bool:
    return INICIALIZAR.exists()


def abrir_com_windows(ligar: bool):
    if ligar:
        _criar(INICIALIZAR, "--escondido")
    else:
        INICIALIZAR.unlink(missing_ok=True)
