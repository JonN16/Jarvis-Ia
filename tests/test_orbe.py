"""
Testes do desenho da janela, sem abrir a janela.

    python -m unittest discover tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.ativacao import Estado
from ui.orbe import Orbe


class TesteOrbe(unittest.TestCase):
    def test_se_move_em_todos_os_estados_menos_parado(self):
        for estado in Estado:
            with self.subTest(estado=estado):
                orbe = Orbe(estado)
                primeiro = orbe.avancar(0.1).tobytes()
                mudou = orbe.avancar(0.5).tobytes() != primeiro
                self.assertEqual(mudou, estado is not Estado.PARADO)

    def test_so_fica_imovel_depois_de_terminar_a_transicao(self):
        orbe = Orbe(Estado.OUVINDO)
        orbe.mudar_estado(Estado.PARADO)
        self.assertFalse(orbe.imovel)
        for _ in range(40):
            orbe.avancar(0.1)
        self.assertTrue(orbe.imovel)
        orbe.mudar_estado(Estado.ESPERANDO)
        self.assertFalse(orbe.imovel)


if __name__ == "__main__":
    unittest.main()
