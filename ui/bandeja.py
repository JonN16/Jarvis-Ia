"""
Ícone perto do relógio. Com ele, o Jarvis continua ouvindo com a janela fechada.
"""

import os
import subprocess
import threading
from pathlib import Path

from services import atalhos

_ICONE = Path(__file__).with_name("jarvis.ico")


def _ver_log():
    subprocess.Popen(["notepad", os.environ["JARVIS_LOG"]])


class Bandeja:
    def __init__(self, icone):
        self._icone = icone
        self._avisou = False

    def avisar_escondido(self):
        """Na primeira vez, conta para onde a janela foi"""
        if self._avisou:
            return
        self._avisou = True
        try:
            self._icone.notify("Continuo ouvindo aqui. Para fechar de vez, clique no ícone com o "
                               "botão direito e escolha Encerrar.", "Jarvis")
        except Exception as e:
            print(f"[Ícone] Não consegui mostrar o aviso: {e}")

    def fechar(self):
        self._icone.stop()


def abrir_bandeja(mostrar, encerrar) -> Bandeja | None:
    """
    Põe o ícone perto do relógio; None se não der, e aí fechar a janela encerra.
    mostrar, encerrar: threading.Event sinalizados pelo menu do ícone
    """
    try:
        import pystray
        from PIL import Image

        item = pystray.MenuItem
        menu = pystray.Menu(
            # default: o que o clique com o botão esquerdo faz
            item("Mostrar o Jarvis", lambda: mostrar.set(), default=True),
            item("Abrir com o Windows",
                 lambda: atalhos.abrir_com_windows(not atalhos.abre_com_windows()),
                 checked=lambda _: atalhos.abre_com_windows()),
            # Aberto pelo PowerShell, o log aparece lá e não vai para um arquivo
            item("Ver o log", lambda: _ver_log(), visible="JARVIS_LOG" in os.environ),
            pystray.Menu.SEPARATOR,
            item("Encerrar", lambda: encerrar.set()),
        )
        icone = pystray.Icon("jarvis", Image.open(_ICONE), "Jarvis", menu)
        pronto = threading.Event()

        def aparecer(icone):
            icone.visible = True
            pronto.set()

        threading.Thread(target=icone.run, args=(aparecer,), daemon=True).start()
        if pronto.wait(10):
            return Bandeja(icone)
        print("[Ícone] O ícone perto do relógio não apareceu")
    except Exception as e:
        print(f"[Ícone] Sem o ícone perto do relógio: {e}")
    return None
