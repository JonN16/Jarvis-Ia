"""
Preparação dos testes.

Todas as bibliotecas externas são trocadas por simulações ANTES de importar o
projeto. Assim os testes rodam em qualquer sistema, sem Windows, microfone,
Spotify, WhatsApp ou Ollama, e nunca acionam nada de verdade no computador de
quem os executa, mesmo que as bibliotecas reais estejam instaladas.
"""

import ctypes
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, create_autospec

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

_BIBLIOTECAS_EXTERNAS = [
    "comtypes", "customtkinter", "dotenv", "keyboard", "psutil", "pyautogui",
    "pycaw", "pycaw.pycaw", "pygetwindow", "pyperclip", "pyttsx3",
    "speech_recognition", "spotipy", "spotipy.oauth2",
]


def _simular_bibliotecas():
    for nome in _BIBLIOTECAS_EXTERNAS:
        sys.modules[nome] = MagicMock(name=nome)

    # ollama_service usa "except requests.exceptions.ConnectionError", que
    # precisa ser uma exceção de verdade.
    class ErroDeConexao(Exception):
        pass

    requests = MagicMock(name="requests")
    requests.exceptions = SimpleNamespace(ConnectionError=ErroDeConexao)
    sys.modules["requests"] = requests

    # O config.py real escaneia os aplicativos do Windows ao ser importado.
    config = types.ModuleType("config")
    config.OLLAMA_URL = "http://ollama.invalid/api/generate"
    config.MODEL_NAME = "modelo-de-teste"
    config.VOICE_RATE = 190
    config.WAKE_WORD = "jarvis"
    config.VOICE_ENGINE = "sapi5"
    config.LANGUAGE = "pt-BR"
    config.SPEECH_RECOGNITION_TIMEOUT = 8
    config.AMBIENT_NOISE_DURATION = 0.8
    config.STREAM = False
    config.APPS = {}
    sys.modules["config"] = config

    # windows_service lê a API do Windows ao ser importado. No Windows a API real
    # só é referenciada, nunca chamada, porque a fixture "servicos" a substitui.
    if not hasattr(ctypes, "windll"):
        ctypes.windll = MagicMock(name="windll")
        ctypes.WINFUNCTYPE = MagicMock(name="WINFUNCTYPE")


_simular_bibliotecas()

import main  # noqa: E402
from core import brain  # noqa: E402
from services import ollama_service  # noqa: E402

_SERVICOS_DO_BRAIN = [
    "abrir_app", "controlar_spotify", "buscar_musica", "criar_nota",
    "buscar_notas", "abrir_nota", "aprender_informacao", "buscar_aprendizado",
    "lembrar_preferencia", "salvar_preferencia", "controlar_sistema",
    "controlar_janela", "encerrar_processo_janela", "controlar_whatsapp",
]


@pytest.fixture(autouse=True)
def servicos(monkeypatch):
    """
    Troca todos os serviços usados pelo brain por simulações com a mesma
    assinatura das funções reais. Vale para todos os testes, para que nenhum
    comando chegue a um serviço de verdade.
    """
    sim = SimpleNamespace()
    for nome in _SERVICOS_DO_BRAIN:
        simulado = create_autospec(getattr(brain, nome))
        setattr(sim, nome, simulado)
        monkeypatch.setattr(brain, nome, simulado)

    for nome in ("controlar_spotify", "buscar_musica", "controlar_sistema",
                 "controlar_janela", "controlar_whatsapp"):
        getattr(sim, nome).return_value = {
            "sucesso": True, "mensagem": f"resposta de {nome}"}
    sim.encerrar_processo_janela.return_value = (True, "processo encerrado")
    sim.criar_nota.return_value = (True, "nota criada")
    sim.buscar_notas.return_value = []
    sim.buscar_aprendizado.return_value = []
    sim.lembrar_preferencia.return_value = {}

    sim.pyautogui = MagicMock(name="pyautogui")
    sim.webbrowser = MagicMock(name="webbrowser")
    monkeypatch.setattr(brain, "pyautogui", sim.pyautogui)
    monkeypatch.setattr(brain, "webbrowser", sim.webbrowser)

    sim.acionados = lambda: {
        nome for nome in _SERVICOS_DO_BRAIN if getattr(sim, nome).called
    } | {nome for nome in ("pyautogui", "webbrowser")
         if getattr(sim, nome).mock_calls}
    return sim


@pytest.fixture
def ciclo(monkeypatch):
    """Executa um ciclo completo do main.py como se a frase tivesse sido falada."""
    sim = SimpleNamespace()
    for nome in ("ouvir", "falar", "executar", "pensar", "controlar_whatsapp",
                 "salvar_historico_disco", "buscar_aprendizado"):
        simulado = create_autospec(getattr(main, nome))
        setattr(sim, nome, simulado)
        monkeypatch.setattr(main, nome, simulado)
    sim.buscar_aprendizado.return_value = []
    sim.pensar.return_value = {
        "acao": "falar", "parametro": "", "resposta": "resposta da IA"}
    sim.controlar_whatsapp.return_value = {
        "sucesso": True, "mensagem": "Mensagem enviada"}
    monkeypatch.setattr(main, "_estado_pendente", None)
    ollama_service.limpar_historico()

    def falar_comando(frase):
        sim.ouvir.return_value = frase
        main.ciclo_de_comando()

    sim.falar_comando = falar_comando
    yield sim
    ollama_service.limpar_historico()
