"""Abre o aplicativo do Spotify sem deixar a janela aparecer na frente."""

import os
import subprocess
import threading
import time

import psutil

_PROCESSO = "spotify.exe"
_MINIMIZAR_SEM_FOCO = 7  # SW_SHOWMINNOACTIVE
_VIGIAR_JANELA = 15  # segundos


def esta_aberto() -> bool:
    return any((p.info["name"] or "").lower() == _PROCESSO for p in psutil.process_iter(["name"]))


def _caminho() -> str | None:
    for caminho in (
        os.path.join(os.environ.get("APPDATA", ""), "Spotify", "Spotify.exe"),
        # Versão da Microsoft Store
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", "Spotify.exe"),
    ):
        # lexists: o arquivo da Store é um atalho especial, que exists não enxerga
        if os.path.lexists(caminho):
            return caminho
    return None


def abrir_minimizado() -> bool:
    """False se o Spotify não está instalado"""
    try:
        caminho = _caminho()
        if caminho:
            subprocess.Popen([caminho, "--minimized"])
        else:
            os.startfile("spotify:")
    except OSError as e:
        print(f"[Spotify] Não consegui abrir o aplicativo: {e}")
        return False
    threading.Thread(target=_minimizar_ao_aparecer, daemon=True).start()
    return True


def _minimizar_ao_aparecer():
    """Garantia para quando o Spotify ignora o pedido de abrir minimizado"""
    from services.windows_service import ShowWindow, listar_janelas, user32
    ja_vistas = set()
    fim = time.monotonic() + _VIGIAR_JANELA
    while time.monotonic() < fim:
        for janela in listar_janelas():
            hwnd = janela["hwnd"]
            if hwnd in ja_vistas or _processo(hwnd) != _PROCESSO:
                continue
            # Só uma vez, para não brigar com quem abrir a janela de propósito
            ja_vistas.add(hwnd)
            if not user32.IsIconic(hwnd):
                ShowWindow(hwnd, _MINIMIZAR_SEM_FOCO)
        time.sleep(0.1)


def _processo(hwnd) -> str:
    import ctypes
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except (psutil.Error, ValueError):
        return ""
