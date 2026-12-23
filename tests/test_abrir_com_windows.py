"""Testes de abrir junto com o Windows: um Jarvis só, atalhos, ícone e log."""

import runpy
import socket
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core import instancia
from services import atalhos

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def porta(monkeypatch):
    with socket.socket() as livre:
        livre.bind(("127.0.0.1", 0))
        endereco = livre.getsockname()
    monkeypatch.setattr(instancia, "ENDERECO", endereco)
    return endereco


def test_o_segundo_jarvis_mostra_o_primeiro_e_nao_abre(porta):
    mostrar, encerrar = threading.Event(), threading.Event()
    assert not instancia.chamar_aberto()
    assert instancia.ser_o_unico(mostrar, encerrar)
    assert not mostrar.is_set()

    assert not instancia.ser_o_unico(threading.Event(), encerrar)
    assert mostrar.wait(2)
    encerrar.set()


def test_da_para_abrir_de_novo_depois_de_encerrar(porta):
    encerrar = threading.Event()
    assert instancia.ser_o_unico(threading.Event(), encerrar)
    encerrar.set()
    for _ in range(50):
        if not instancia.chamar_aberto():
            break
    novo = threading.Event()
    assert instancia.ser_o_unico(threading.Event(), novo)
    novo.set()


def test_outro_programa_na_porta_nao_impede_o_jarvis(porta):
    with socket.socket() as outro:
        outro.bind(porta)
        outro.listen()
        threading.Thread(target=lambda: outro.accept()[0].close(), daemon=True).start()
        assert instancia.ser_o_unico(threading.Event(), threading.Event())


def test_atalhos_ligam_e_desligam(tmp_path, monkeypatch):
    monkeypatch.setattr(atalhos, "INICIALIZAR", tmp_path / "Startup" / "Jarvis.lnk")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    criados = []

    def atalho(caminho):
        lnk = SimpleNamespace(Save=lambda: Path(caminho).touch())
        criados.append(lnk)
        return lnk

    cliente = MagicMock()
    cliente.Dispatch.return_value.CreateShortcut = atalho
    monkeypatch.setitem(sys.modules, "pythoncom", MagicMock())
    monkeypatch.setitem(sys.modules, "win32com", MagicMock(client=cliente))
    monkeypatch.setitem(sys.modules, "win32com.client", cliente)

    assert not atalhos.abre_com_windows()
    atalhos.abrir_com_windows(True)
    assert atalhos.abre_com_windows()
    assert criados[0].TargetPath.endswith("pythonw.exe")
    assert criados[0].Arguments == f'"{RAIZ / "Jarvis.pyw"}" --escondido'
    atalhos.abrir_com_windows(False)
    assert not atalhos.abre_com_windows()


def test_sem_o_icone_o_jarvis_abre_mesmo_assim(monkeypatch):
    monkeypatch.setitem(sys.modules, "pystray", None)
    from ui.bandeja import abrir_bandeja
    assert abrir_bandeja(threading.Event(), threading.Event()) is None


def test_o_icone_mostra_quando_o_microfone_esta_aberto():
    from core.ativacao import Estado
    from ui.bandeja import Bandeja
    icone = SimpleNamespace(icon=None, title="")
    bandeja = Bandeja(icone)
    bandeja.atualizar_status("Pode continuar", Estado.OUVINDO)
    dourado = icone.icon.tobytes()
    assert icone.title == "Jarvis: Pode continuar"
    bandeja.atualizar_status("Parando", None)
    assert icone.icon.tobytes() == dourado
    bandeja.atualizar_status("Esperando", Estado.ESPERANDO)
    assert icone.icon.tobytes() != dourado


@pytest.fixture
def lancador(tmp_path, monkeypatch):
    """O Jarvis.pyw de verdade, rodando um main.py de mentira"""
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    pyw = runpy.run_path(str(RAIZ / "Jarvis.pyw"))
    pyw["main"].__globals__.update(
        PASTA=tmp_path, LOG=tmp_path / "logs" / "jarvis.log", _python=lambda: Path(sys.executable))
    return pyw


def test_o_log_guarda_tudo_e_a_vez_anterior(lancador, tmp_path):
    (tmp_path / "main.py").write_text("import sys\nprint('olá', *sys.argv[1:])\n1/0", encoding="utf-8")
    assert lancador["abrir"](["--escondido"]) == 1
    log = tmp_path / "logs" / "jarvis.log"
    texto = log.read_text(encoding="utf-8")
    assert "olá --escondido" in texto and "ZeroDivisionError" in texto

    (tmp_path / "main.py").write_text("print('de novo')", encoding="utf-8")
    assert lancador["abrir"]([]) == 0
    assert "de novo" in log.read_text(encoding="utf-8")
    assert "ZeroDivisionError" in log.with_name("jarvis-anterior.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("codigo, avisa", [(0, False), (1, True), (0xC000013A, False)])
def test_so_avisa_quando_parou_por_erro(lancador, monkeypatch, codigo, avisa):
    windll, notepad = MagicMock(), MagicMock()
    monkeypatch.setattr("ctypes.windll", windll, raising=False)
    monkeypatch.setattr(subprocess, "Popen", notepad)
    lancador["main"].__globals__.update(chamar_aberto=lambda: False, abrir=lambda opcoes: codigo)
    lancador["main"]()
    assert windll.user32.MessageBoxW.called == notepad.called == avisa
