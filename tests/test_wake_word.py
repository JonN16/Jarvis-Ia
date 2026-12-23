"""A ativação aceita "ei, jarvis" com sotaque brasileiro. Microfone e openWakeWord simulados."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from core.sotaque import ModeloSotaque

# Características do som de frases sintéticas, como o openWakeWord as calcula
_AMOSTRAS = np.load(Path(__file__).with_name("amostras_ei_jarvis.npz"))


_FRASES = list(zip(_AMOSTRAS["ei_jarvis"], _AMOSTRAS["nota_ei"]))
_OUTRAS = list(zip(_AMOSTRAS["outras_falas"], _AMOSTRAS["nota_outras"]))


def _nota(amostra):
    modelo = ModeloSotaque()
    modelo.prever(*amostra)
    return modelo.prever(*amostra)


@pytest.mark.parametrize("amostra", _FRASES)
def test_reconhece_a_frase(amostra):
    assert _nota(amostra) > 0.8


@pytest.mark.parametrize("amostra", _OUTRAS)
def test_nao_confunde_outras_falas(amostra):
    assert _nota(amostra) < 0.2


def test_um_instante_parecido_nao_basta():
    modelo = ModeloSotaque()
    modelo.prever(*_OUTRAS[0])
    assert modelo.prever(*_FRASES[0]) < 0.6


@pytest.fixture
def detector():
    simulados = {nome: MagicMock() for nome in (
        "pyaudio", "openwakeword", "openwakeword.model", "openwakeword.utils", "openwakeword.vad")}
    simulados["config"] = SimpleNamespace(WAKE_WORD="hey jarvis", WAKE_WORD_SENSIBILIDADE=0.5)
    simulados["core.continuacao"] = MagicMock()
    with patch.dict(sys.modules, simulados):
        sys.modules.pop("core.wake_word", None)
        d = importlib.import_module("core.wake_word").DetectorWakeWord()
        d.notas = lambda ingles, brasileiro: (
            setattr(d._modelo.predict, "return_value", {"hey_jarvis": ingles}),
            setattr(d, "_sotaque", MagicMock(prever=lambda *_: brasileiro)))
        yield d
        sys.modules.pop("core.wake_word", None)


_BLOCO = np.full(1280, 900, np.int16)


def _ouvir(detector, vezes):
    return [detector.detectar(_BLOCO) for _ in range(vezes)]


@pytest.mark.parametrize("ingles, brasileiro", [(0.9, 0.0), (0.0, 0.9)])
def test_qualquer_um_dos_modelos_ativa(detector, ingles, brasileiro):
    detector.notas(0.0, 0.0)
    assert not any(_ouvir(detector, 6))
    detector.notas(ingles, brasileiro)
    assert _ouvir(detector, 1) == [True]


def test_ignora_o_comeco_da_escuta(detector):
    detector.notas(0.9, 0.9)
    assert _ouvir(detector, 6) == [False] * 5 + [True]


def test_quase_ativacao_vai_para_o_log_uma_vez(detector, capsys):
    detector.notas(0.0, 0.0)
    _ouvir(detector, 6)
    detector.notas(0.1, 0.4)
    _ouvir(detector, 3)
    detector.notas(0.0, 0.0)
    _ouvir(detector, 40)
    assert capsys.readouterr().out.splitlines() == [
        "[Ativação] Quase: inglês 0.10, brasileiro 0.40, volume 900"]


def test_a_memoria_comeca_com_silencio(detector):
    """O chiado que o reset() deixa fazia o Jarvis ativar sozinho num quarto quieto"""
    som = detector._modelo.preprocessor
    silencio, espectro = np.zeros((41, 96)), np.zeros((97, 32))
    detector._silencio = silencio, espectro
    detector._modelo.reset.side_effect = lambda: setattr(som, "feature_buffer", np.ones((41, 96)))
    detector._limpar()
    assert (som.feature_buffer == 0).all()
    som.feature_buffer[:] = 5
    assert (silencio == 0).all(), "o som novo não pode mudar o silêncio guardado"
