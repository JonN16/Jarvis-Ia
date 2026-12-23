"""
Detecção local da frase de ativação, "ei, jarvis" ou "hey jarvis", com openWakeWord.

O áudio é analisado em memória, neste computador, e descartado. Nada é enviado
para a internet antes da ativação.
"""

import time
from contextlib import contextmanager

import numpy as np
import pyaudio
from openwakeword.model import Model
from openwakeword.utils import download_models
from openwakeword.vad import VAD

from config import WAKE_WORD, WAKE_WORD_SENSIBILIDADE
from core.continuacao import CHAMOU, CapturaFala
from core.sotaque import ModeloSotaque

TAXA = 16000
# 80 ms por leitura, o tamanho recomendado pelo openWakeWord
AMOSTRAS = 1280
# Acima disto a fala foi parecida com a frase; se não ativou, fica no log
QUASE = 0.2


class DetectorWakeWord:
    def __init__(self):
        self.frase = "ei, jarvis"
        nome = WAKE_WORD.strip().lower().replace(" ", "_")
        # Só baixa na primeira execução; depois usa os arquivos já salvos
        download_models([nome])
        self._modelo = Model(wakeword_models=[nome], inference_framework="onnx")
        self._sotaque = ModeloSotaque()
        self._silencio = self._ouvir_silencio()
        self._limpar()
        # Baixado junto com o modelo da frase; diz se há alguém falando
        self._voz = VAD()

    def detectar(self, bloco) -> bool:
        """Analisa 80 ms de áudio (int16, 16 kHz, mono)"""
        ingles = float(max(self._modelo.predict(bloco).values()))
        brasileiro = self._sotaque.prever(self._modelo.preprocessor.get_features(16), ingles)
        # Logo que o microfone abre, ainda não há som bastante para comparar
        self._blocos += 1
        # O mais alto dos últimos instantes: a nota só sobe quando a frase já acabou
        self._volume = max(int(np.abs(bloco.astype(np.int32)).max()), int(self._volume * 0.9))
        if self._blocos <= 5:
            return False
        if max(ingles, brasileiro) >= WAKE_WORD_SENSIBILIDADE:
            print(f"[Ativação] Ouvi a frase (inglês {ingles:.2f}, brasileiro {brasileiro:.2f})")
            self._quase = None
            return True
        self._anotar_quase(ingles, brasileiro)
        return False

    def _ouvir_silencio(self):
        """O que o openWakeWord guarda depois de 2,4 segundos de um quarto quieto"""
        ruido = np.random.default_rng(0).normal(0, 10, (30, AMOSTRAS)).astype(np.int16)
        for bloco in ruido:
            self._modelo.predict(bloco)
        som = self._modelo.preprocessor
        return som.feature_buffer.copy(), som.melspectrogram_buffer.copy()

    def _limpar(self):
        """Esquece o som anterior; o microfone vai abrir de novo"""
        self._modelo.reset()
        # O reset() deixa um chiado alto na memória; a passagem dele para um quarto quieto
        # às vezes parecia a frase, e o Jarvis ativava sozinho
        som = self._modelo.preprocessor
        som.feature_buffer, som.melspectrogram_buffer = (parte.copy() for parte in self._silencio)
        self._sotaque.reiniciar()
        self._blocos = 0
        self._volume = 0
        self._quase = None

    def _anotar_quase(self, ingles, brasileiro):
        """Registra a melhor nota de uma fala parecida que não ativou, para ajustar depois"""
        if max(ingles, brasileiro) >= QUASE:
            i, b, v, _ = self._quase or (0, 0, 0, 0)
            self._quase = max(i, ingles), max(b, brasileiro), max(v, self._volume), self._blocos
        elif self._quase and self._blocos - self._quase[3] > 12:
            i, b, v, _ = self._quase
            self._quase = None
            print(f"[Ativação] Quase: inglês {i:.2f}, brasileiro {b:.2f}, volume {v}")

    def esperar(self, interromper) -> bool:
        """
        Ouve o microfone até detectar a frase (True) ou até interromper()
        devolver True (False). O microfone é liberado antes de retornar.
        """
        self._limpar()
        with _microfone() as ler:
            while not interromper():
                if self.detectar(np.frombuffer(ler(), dtype=np.int16)):
                    return True
        return False

    def ouvir_fala(self, segundos, interromper):
        """
        Espera por até estes segundos alguém falar, sem a frase de ativação.
        Devolve o áudio da fala (int16, 16 kHz, mono), CHAMOU se a pessoa só disse a
        frase de ativação, ou None se ninguém falou. Se ela emendou o pedido ("ei,
        jarvis, abre o Spotify"), o áudio vem inteiro.
        """
        self._limpar()
        self._voz.reset_states()
        captura = CapturaFala(segundos)
        chamou = False
        inicio = time.monotonic()
        with _microfone() as ler:
            while not captura.terminou and not interromper():
                dados = ler()
                bloco = np.frombuffer(dados, dtype=np.int16)
                percebeu = not chamou and self.detectar(bloco)
                fala = captura.receber(
                    dados, float(self._voz.predict(bloco, frame_size=640)),
                    float(np.sqrt(np.mean(bloco.astype(np.float32) ** 2))))
                if percebeu:
                    chamou = True
                    captura.chamou()
                if captura.so_chamou:
                    return CHAMOU
                if fala:
                    return fala
        print(f"[Continuação] Escutei por {time.monotonic() - inicio:.1f} s e "
              + ("a fala não acabou" if captura.falando else "ninguém falou"))
        return None


@contextmanager
def _microfone():
    """Abre o microfone e entrega a função que lê 80 ms de áudio"""
    audio = pyaudio.PyAudio()
    try:
        stream = audio.open(format=pyaudio.paInt16, channels=1, rate=TAXA,
                            input=True, frames_per_buffer=AMOSTRAS)
        try:
            yield lambda: stream.read(AMOSTRAS, exception_on_overflow=False)
        finally:
            stream.close()
    finally:
        audio.terminate()
