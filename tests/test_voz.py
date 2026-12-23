"""
Testes da fila de fala, da interrupção e da troca de voz, sem som de verdade.

    python -m unittest discover tests
"""

import importlib
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class AparelhoFalso:
    """Placa de som falsa: consome 10 ms de áudio a cada 1 ms"""
    tocado = None

    def __init__(self, sample_rate, **_):
        self.quadros = sample_rate // 100
        self.fechado = threading.Event()
        AparelhoFalso.tocado = bytearray()

    def start(self, fonte):
        def consumir():
            while not self.fechado.is_set():
                AparelhoFalso.tocado += fonte.send(self.quadros)
                time.sleep(0.001)
        self._thread = threading.Thread(target=consumir, daemon=True)
        self._thread.start()

    def close(self):
        self.fechado.set()
        self._thread.join()


class TesteVoz(unittest.TestCase):
    def setUp(self):
        self.config = MagicMock(VOZ="faber", VOICE_RATE=190)
        self.som = MagicMock(PlaybackDevice=AparelhoFalso)
        p = patch.dict(sys.modules, {"config": self.config, "miniaudio": self.som})
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("core.voice", None)
        self.voz = importlib.import_module("core.voice")
        self.addCleanup(sys.modules.pop, "core.voice", None)
        self.windows = []
        self.voz._dizer_windows = lambda texto, cancelada: self.windows.append(texto)

    def _com_voz(self, gerar):
        self.voz._escolher_voz = lambda: gerar

    def test_toca_tudo_em_ordem(self):
        self._com_voz(lambda t: iter([(b"\1\1" * 3000, 22050), (b"\2\2" * 3000, 22050)]))
        self.voz.falar("oi", aguardar=True)
        self.assertEqual(bytes(AparelhoFalso.tocado).strip(b"\0"), b"\1\1" * 3000 + b"\2\2" * 3000)
        self.assertFalse(self.voz.parar())

    def test_parar_cala_na_hora_e_esvazia_a_fila(self):
        minuto = b"\1\1" * 22050 * 60
        geradas = []
        self._com_voz(lambda t: geradas.append(t) or iter([(minuto, 22050)]))
        self.voz.falar("um")
        self.voz.falar("dois")
        while not AparelhoFalso.tocado:
            time.sleep(0.005)
        self.assertTrue(self.voz.parar())
        inicio = time.time()
        self._com_voz(lambda t: geradas.append(t) or iter([(b"\3\3" * 100, 22050)]))
        self.voz.falar("três", aguardar=True)
        self.assertLess(time.time() - inicio, 1)
        self.assertEqual(geradas, ["um", "três"])
        self.assertIn(b"\3\3" * 100, bytes(AparelhoFalso.tocado))

    def test_parar_libera_quem_espera(self):
        self._com_voz(lambda t: iter([(b"\1\1" * 22050 * 60, 22050)]))
        threading.Timer(0.1, self.voz.parar).start()
        inicio = time.time()
        self.voz.falar("um", aguardar=True)
        self.assertLess(time.time() - inicio, 1)

    def test_sem_internet_fala_com_a_voz_do_windows(self):
        self.voz.VOZ = "pt-BR-AntonioNeural"
        edge = MagicMock()
        edge.Communicate.return_value.stream_sync.side_effect = OSError("sem internet")
        with patch.dict(sys.modules, {"edge_tts": edge}):
            self.voz.falar("um", aguardar=True)
            self.voz.falar("dois", aguardar=True)
        self.assertEqual(self.windows, ["um", "dois"])
        # Não tenta a internet de novo a cada frase
        edge.Communicate.assert_called_once()

    def test_baixa_a_voz_uma_vez_e_fala_com_a_do_windows_enquanto_isso(self):
        comecou, liberar = threading.Event(), threading.Event()
        baixador = MagicMock()
        baixador.download_voice.side_effect = lambda *_: comecou.set() or liberar.wait(5)
        self.addCleanup(liberar.set)
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(self.voz, "PASTA_VOZES", Path(pasta)), \
             patch.dict(sys.modules, {"piper_tts": MagicMock(), "piper_tts.download_voices": baixador}):
            self.voz.falar("um", aguardar=True)
            self.voz.falar("dois", aguardar=True)
            self.assertEqual(self.windows, ["um", "dois"])
            # O download roda em outra thread, que pode demorar a começar
            self.assertTrue(comecou.wait(5))
            baixador.download_voice.assert_called_once_with("pt_BR-faber-medium", Path(pasta))
            liberar.set()
            limite = time.time() + 5
            while self.voz._baixando and time.time() < limite:
                time.sleep(0.005)
            self.assertFalse(self.voz._baixando)

    def test_erro_em_uma_fala_nao_derruba_a_voz(self):
        def falhar(texto, cancelada):
            raise OSError("sem placa de som")
        self._com_voz(None)
        bom = self.voz._dizer_windows
        self.voz._dizer_windows = falhar
        self.voz.falar("um", aguardar=True)
        self.voz._dizer_windows = bom
        self.voz.falar("dois", aguardar=True)
        self.assertEqual(self.windows, ["dois"])

    def test_horas_por_extenso(self):
        for texto, esperado in {
            "São 03:01 de quarta": "São 3 e 1 de quarta", "São 13:00": "São 13 horas",
            "à 1:00": "à uma hora", "São 22:15": "São vinte e duas e 15",
            "00:00": "meia-noite", "placar 3 a 1": "placar 3 a 1",
        }.items():
            self.assertEqual(self.voz._por_extenso(texto), esperado)


if __name__ == "__main__":
    unittest.main()
