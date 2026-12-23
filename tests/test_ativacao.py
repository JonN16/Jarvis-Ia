"""
Testes da ativação por voz, F9 e botões, com detector e comando simulados.

    python -m unittest discover tests
"""

import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import ativacao
from core.ativacao import Ativador, Estado


class DetectorFalso:
    frase = "hey jarvis"

    def __init__(self):
        self.ouviu_frase = threading.Event()
        self.microfone_aberto = False
        self.erro = None

    def esperar(self, interromper):
        self.microfone_aberto = True
        try:
            while not interromper():
                if self.erro:
                    raise self.erro
                if self.ouviu_frase.wait(0.01):
                    self.ouviu_frase.clear()
                    return True
            return False
        finally:
            self.microfone_aberto = False


class TesteAtivacao(unittest.TestCase):
    def setUp(self):
        self.detector = DetectorFalso()
        self.encerrar = threading.Event()
        self.liberar_comando = threading.Event()
        self.liberar_comando.set()
        self.comandos = 0
        self.interrupcoes = []
        self.falando = False
        self.microfone_livre = []
        self.status = []
        self.estados = []

    def _ciclo(self, interrompeu):
        self.interrupcoes.append(interrompeu)
        self.microfone_livre.append(not self.detector.microfone_aberto)
        self.comandos += 1
        self.liberar_comando.wait(5)

    def _calar(self):
        estava, self.falando = self.falando, False
        return estava

    def _mudar_status(self, texto, estado):
        self.status.append(texto)
        self.estados.append(estado)

    def _iniciar(self, criar=None, ciclo=None):
        self.ativador = Ativador(ciclo or self._ciclo, self.encerrar,
                                 criar or (lambda: self.detector), self._mudar_status, self._calar)
        t = threading.Thread(target=self.ativador.rodar, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)
        self.addCleanup(self.encerrar.set)
        self._ate(lambda: len(self.status) >= 2)
        return t

    def _ate(self, condicao):
        limite = time.time() + 5
        while not condicao():
            self.assertLess(time.time(), limite, f"tempo esgotado; status: {self.status}")
            time.sleep(0.005)

    def test_frase_ativa_e_libera_o_microfone(self):
        self._iniciar()
        for n in (1, 2):
            self.detector.ouviu_frase.set()
            self._ate(lambda: self.comandos == n)
        self.assertEqual(self.microfone_livre, [True, True])

    def test_f9_ativa_com_o_detector_ligado(self):
        self._iniciar()
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1)
        self.assertEqual(self.microfone_livre, [True])

    def test_f9_funciona_sem_detector(self):
        def falhar():
            raise ImportError("openwakeword")
        self._iniciar(criar=falhar)
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1)

    def test_f9_funciona_se_o_microfone_falhar(self):
        self.detector.erro = OSError("sem microfone")
        self._iniciar()
        self._ate(lambda: "Aperte F9 ou Iniciar" in self.status[-1])
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1)

    def test_a_voz_volta_quando_o_microfone_volta(self):
        self.detector.erro = OSError("sem microfone")
        with patch.object(ativacao, "ESPERA_MICROFONE", 0.05):
            self._iniciar()
            self._ate(lambda: "Aperte F9 ou Iniciar" in self.status[-1])
            self.detector.erro = None
            self.detector.ouviu_frase.set()
            self._ate(lambda: self.comandos == 1)

    def test_parar_fecha_o_microfone_e_iniciar_volta(self):
        self._iniciar()
        self._ate(lambda: self.detector.microfone_aberto)
        self.ativador.pausar()
        self._ate(lambda: self.status[-1].startswith("Parado"))
        self._ate(lambda: len(self.estados) == len(self.status))
        self.assertEqual(self.estados,
                         [Estado.PREPARANDO, Estado.ESPERANDO, Estado.PARADO])
        self.detector.ouviu_frase.set()
        time.sleep(0.3)
        self.assertFalse(self.detector.microfone_aberto)
        self.assertEqual(self.comandos, 0)
        self.detector.ouviu_frase.clear()
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1 and self.detector.microfone_aberto)

    def test_parar_durante_um_comando_vale_depois_dele(self):
        self.liberar_comando.clear()
        self._iniciar()
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1)
        self.ativador.pausar()
        self.assertIn("Parando", self.status[-1])
        self.liberar_comando.set()
        self._ate(lambda: self.status[-1].startswith("Parado"))
        self.assertFalse(self.detector.microfone_aberto)

    def test_f9_durante_um_comando_nao_acumula(self):
        self.liberar_comando.clear()
        self._iniciar()
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1)
        self.ativador.pedir_comando()
        self.liberar_comando.set()
        self._ate(lambda: self.detector.microfone_aberto)
        time.sleep(0.1)
        self.assertEqual(self.comandos, 1)

    def test_erro_em_um_comando_nao_derruba_a_escuta(self):
        def falhar(interrompeu):
            self.comandos += 1
            raise RuntimeError("falhou")
        self._iniciar(ciclo=falhar)
        for n in (1, 2):
            self.ativador.pedir_comando()
            self._ate(lambda: self.comandos == n and self.detector.microfone_aberto)

    def test_frase_e_f9_interrompem_a_fala(self):
        self._iniciar()
        for n, ativar in enumerate([self.detector.ouviu_frase.set, self.ativador.pedir_comando], 1):
            self.falando = True
            ativar()
            self._ate(lambda: self.comandos == n and self.detector.microfone_aberto)
            self.assertFalse(self.falando)
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 3)
        self.assertEqual(self.interrupcoes, [True, True, False])

    def test_f9_repetido_nao_esquece_a_interrupcao(self):
        ativador = Ativador(self._ciclo, self.encerrar, lambda: self.detector,
                            self._mudar_status, self._calar)
        self.falando = True
        ativador.pedir_comando()
        ativador.pedir_comando()
        threading.Thread(target=ativador.rodar, daemon=True).start()
        self.addCleanup(self.encerrar.set)
        self._ate(lambda: self.comandos == 1)
        self.assertEqual(self.interrupcoes, [True])

    def test_f9_durante_a_pergunta_so_cala(self):
        self.liberar_comando.clear()
        self._iniciar()
        self.ativador.pedir_comando()
        self._ate(lambda: self.comandos == 1)
        self.falando = True
        self.ativador.pedir_comando()
        self.assertFalse(self.falando)
        self.liberar_comando.set()
        self._ate(lambda: self.detector.microfone_aberto)
        self.assertEqual(self.interrupcoes, [False])

    def test_parar_durante_a_fala_nao_fecha_o_microfone(self):
        self._iniciar()
        self.falando = True
        self.ativador.pausar()
        self.assertFalse(self.falando)
        time.sleep(0.1)
        self.assertTrue(self.detector.microfone_aberto)

    def test_encerrar_termina_a_thread(self):
        t = self._iniciar()
        self.encerrar.set()
        t.join(2)
        self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
