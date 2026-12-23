"""
Detecção local da frase de ativação ("hey jarvis") com openWakeWord.

O áudio é analisado em memória, neste computador, e descartado. Nada é enviado
para a internet antes da ativação.
"""

import numpy as np
import pyaudio
from openwakeword.model import Model
from openwakeword.utils import download_models

from config import WAKE_WORD, WAKE_WORD_SENSIBILIDADE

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

    def detectar(self, bloco) -> bool:
        """Analisa 80 ms de áudio (int16, 16 kHz, mono)"""
        return max(self._modelo.predict(bloco).values()) >= WAKE_WORD_SENSIBILIDADE

    def esperar(self, interromper) -> bool:
        """
        Ouve o microfone até detectar a frase (True) ou até interromper()
        devolver True (False). O microfone é liberado antes de retornar.
        """
        self._modelo.reset()
        audio = pyaudio.PyAudio()
        try:
            stream = audio.open(format=pyaudio.paInt16, channels=1, rate=TAXA,
                                input=True, frames_per_buffer=AMOSTRAS)
            try:
                while not interromper():
                    dados = stream.read(AMOSTRAS, exception_on_overflow=False)
                    if self.detectar(np.frombuffer(dados, dtype=np.int16)):
                        return True
                return False
            finally:
                stream.close()
        finally:
            audio.terminate()
