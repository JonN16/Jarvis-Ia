"""
Preparação dos testes.

A fixture "servicos" carrega o cérebro do Jarvis com todos os serviços trocados
por simulações. Assim os testes rodam em qualquer sistema, sem Windows,
microfone, Spotify ou WhatsApp, e nunca acionam nada de verdade no computador de
quem os executa.
"""

import ctypes
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, create_autospec, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import modos_service  # noqa: E402
from tests.apoio import da_ia, esquecer_modulos  # noqa: E402

# Bibliotecas que os serviços importam; config.py escanearia os programas do PC
_BIBLIOTECAS = [
    "comtypes", "config", "keyboard", "psutil", "pyautogui", "pycaw", "pycaw.pycaw",
    "pygetwindow", "pyperclip", "uiautomation", "dotenv", "spotipy", "spotipy.oauth2",
    "spotipy.exceptions", "spotipy.cache_handler", "requests",
]
# Funções usadas pelo cérebro, por módulo de services/
_FUNCOES = {
    "app_finder": ["abrir_app", "existe_app", "abrir_no_vscode", "abrir_pasta"],
    "spotify_service": ["controlar_spotify", "buscar_musica"],
    "obsidian_service": ["criar_nota", "buscar_notas", "aprender_informacao",
                         "buscar_aprendizado", "lembrar_preferencia", "salvar_preferencia"],
    "system_service": ["controlar_sistema"],
    "windows_service": ["controlar_janela", "encerrar_processo_janela"],
    "whatsapp_service": ["controlar_whatsapp"],
    "lembretes_service": ["reiniciar_timer", "criar", "listar", "cancelar", "cancelar_do_modo"],
    "tempo_service": ["prever", "cidade_salva"],
    "noticias_service": ["manchetes"],
    "navegador_service": ["abertos", "padrao"],
}


@pytest.fixture(autouse=True)
def modulos_novos(tmp_path, monkeypatch):
    # Os testes não leem nem criam o modos.ini de quem os executa
    monkeypatch.setattr(modos_service, "ARQUIVO", tmp_path / "modos.ini")
    esquecer_modulos()
    yield
    esquecer_modulos()


@pytest.fixture(scope="session")
def funcoes_reais():
    """As funções de verdade, lidas só para as simulações copiarem a assinatura"""
    windows = MagicMock(name="ctypes")
    with patch.dict(sys.modules, {nome: MagicMock(name=nome) for nome in _BIBLIOTECAS}), \
            patch.object(ctypes, "windll", windows, create=True), \
            patch.object(ctypes, "WINFUNCTYPE", windows, create=True):
        for modulo in _FUNCOES:
            sys.modules.pop(f"services.{modulo}", None)
        return {modulo: {f: getattr(importlib.import_module(f"services.{modulo}"), f) for f in funcoes}
                for modulo, funcoes in _FUNCOES.items()}


@pytest.fixture
def servicos(funcoes_reais, monkeypatch):
    """Os serviços simulados, e processar(), que entrega uma frase ao cérebro"""
    sim = SimpleNamespace(pyautogui=MagicMock(name="pyautogui"), webbrowser=MagicMock(name="webbrowser"))
    monkeypatch.setitem(sys.modules, "pyautogui", sim.pyautogui)
    monkeypatch.setitem(sys.modules, "webbrowser", sim.webbrowser)
    simuladas = {}
    for modulo, funcoes in funcoes_reais.items():
        falso = MagicMock(name=modulo)
        for nome, real in funcoes.items():
            simulada = create_autospec(real)
            setattr(falso, nome, simulada)
            simuladas[nome] = simulada
            setattr(sim, nome, simulada)
        monkeypatch.setitem(sys.modules, f"services.{modulo}", falso)

    for nome in ("controlar_spotify", "buscar_musica", "controlar_sistema",
                 "controlar_janela", "controlar_whatsapp"):
        simuladas[nome].return_value = {"sucesso": True, "mensagem": f"resposta de {nome}"}
    sim.encerrar_processo_janela.return_value = (True, "processo encerrado")
    sim.abertos.return_value = ["opera"]
    sim.padrao.return_value = "opera"
    sys.modules["services.navegador_service"].NOMES = ("chrome", "edge", "opera")
    sim.criar_nota.return_value = (True, "nota criada")
    sim.buscar_notas.return_value = []
    sim.buscar_aprendizado.return_value = []
    sim.lembrar_preferencia.return_value = {}
    for nome in ("reiniciar_timer", "criar", "listar", "cancelar", "prever", "manchetes"):
        simuladas[nome].return_value = f"resposta de {nome}"

    sim.acionados = lambda: {nome for nome, s in simuladas.items()
                             if s.called and nome not in ("abertos", "padrao")} | {
        nome for nome in ("pyautogui", "webbrowser") if getattr(sim, nome).mock_calls}
    sim.processar = importlib.import_module("core.brain").processar_comando
    sim.contexto = importlib.import_module("core.rapidos.memoria").obter_contexto_obsidian
    return sim


@pytest.fixture
def ciclo(servicos, monkeypatch):
    """Executa um ciclo completo do main.py como se a frase tivesse sido falada"""
    for nome in ("keyboard", "core.listener", "core.voice", "core.memory",
                 "services.gemini_service"):
        monkeypatch.setitem(sys.modules, nome, MagicMock(name=nome))
    monkeypatch.setitem(sys.modules, "config", MagicMock(ENVIAR_DADOS_PESSOAIS=False))
    main = importlib.import_module("main")
    sim = SimpleNamespace(main=main, pensar=main.pensar, controlar_whatsapp=servicos.controlar_whatsapp)
    sim.executar = create_autospec(main.executar)
    monkeypatch.setattr(main, "executar", sim.executar)
    sim.pensar.return_value = da_ia("falar", "", "resposta da IA")

    sim.repensar = main.repensar
    sim.repensar.return_value = None

    def falar_comando(frase):
        main.ouvir.return_value = frase
        main.ciclo_de_comando()

    sim.falar_comando = falar_comando
    return sim
