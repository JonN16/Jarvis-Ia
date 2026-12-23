"""
Detecção local da frase de ativação ("hey jarvis") com openWakeWord.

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

TAXA = 16000
# 80 ms por leitura, o tamanho recomendado pelo openWakeWord
AMOSTRAS = 1280


class DetectorWakeWord:
    def __init__(self):
        self.frase = WAKE_WORD
        nome = WAKE_WORD.strip().lower().replace(" ", "_")
        # Só baixa na primeira execução; depois usa os arquivos já salvos
        download_models([nome])
        self._modelo = Model(wakeword_models=[nome], inference_framework="onnx")
        # Baixado junto com o modelo da frase; diz se há alguém falando
        self._voz = VAD()

    def detectar(self, bloco) -> bool:
        """Analisa 80 ms de áudio (int16, 16 kHz, mono)"""
        return max(self._modelo.predict(bloco).values()) >= WAKE_WORD_SENSIBILIDADE

    def esperar(self, interromper) -> bool:
        """
        Ouve o microfone até detectar a frase (True) ou até interromper()
        devolver True (False). O microfone é liberado antes de retornar.
        """
        self._modelo.reset()
        with _microfone() as ler:
            while not interromper():
                if self.detectar(np.frombuffer(ler(), dtype=np.int16)):
                    return True
        return False

    def ouvir_fala(self, segundos, interromper):
        """
        Espera por até estes segundos alguém falar, sem a frase de ativação.
        Devolve o áudio da fala (int16, 16 kHz, mono), CHAMOU se a pessoa disse a
        frase de ativação, ou None se ninguém falou.
        """
        self._modelo.reset()
        self._voz.reset_states()
        captura = CapturaFala(segundos)
        inicio = time.monotonic()
        with _microfone() as ler:
            while not captura.terminou and not interromper():
                dados = ler()
                bloco = np.frombuffer(dados, dtype=np.int16)
                if self.detectar(bloco):
                    return CHAMOU
                fala = captura.receber(
                    dados, float(self._voz.predict(bloco, frame_size=640)),
                    float(np.sqrt(np.mean(bloco.astype(np.float32) ** 2))))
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
