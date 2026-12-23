"""
Ícone perto do relógio. Com ele, o Jarvis continua ouvindo com a janela fechada.
"""

import os
import subprocess
import threading

from PIL import Image, ImageDraw

from core.ativacao import Estado
from services import atalhos
from ui.orbe import AZUL, CINZA, DOURADO, FUNDO

_LADO = 64
# O Windows corta a dica do ícone perto daqui
_MAX_DICA = 120


def _desenhar(cor):
    """O mesmo desenho de jarvis.ico, na cor pedida"""
    grande = Image.new("RGBA", (_LADO * 4, _LADO * 4))
    desenho = ImageDraw.Draw(grande)
    for raio, preenchido in ((126, FUNDO), (106, cor), (84, FUNDO), (51, cor)):
        desenho.ellipse((128 - raio, 128 - raio, 128 + raio, 128 + raio), fill=preenchido)
    return grande.resize((_LADO, _LADO), Image.LANCZOS)


def _cor(estado):
    """As cores da janela: com ela fechada, é o ícone que mostra o microfone aberto"""
    return {Estado.OUVINDO: DOURADO, Estado.PARADO: CINZA}.get(estado, AZUL)


def _ver_log():
    subprocess.Popen(["notepad", os.environ["JARVIS_LOG"]])


class Bandeja:
    def __init__(self, icone):
        self._icone = icone
        self._avisou = False
        self._cor = AZUL

    def atualizar_status(self, texto, estado):
        """Mostra o que o Jarvis está fazendo; estado None mantém a cor"""
        try:
            self._icone.title = f"Jarvis: {texto}"[:_MAX_DICA]
            if estado and _cor(estado) != self._cor:
                self._cor = _cor(estado)
                self._icone.icon = _desenhar(self._cor)
        except Exception as e:
            print(f"[Ícone] Não consegui mudar o ícone: {e}")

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
        icone = pystray.Icon("jarvis", _desenhar(AZUL), "Jarvis", menu)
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
