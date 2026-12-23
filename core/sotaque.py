"""
Reconhece "ei, jarvis" com sotaque brasileiro.

O modelo pronto do openWakeWord só conhece "hey jarvis" em inglês. Aqui, duas redes
pequenas, treinadas com vozes sintéticas, analisam as mesmas características do som que
o openWakeWord já calcula, junto com a nota dele. Treinadas por treinar_ei_jarvis.py.
"""

from collections import deque
from pathlib import Path

import numpy as np

ARQUIVO = Path(__file__).with_name("ei_jarvis.npz")


def resumir_ingles(notas) -> float:
    """As últimas notas do modelo em inglês em um número; mesmo as bem baixas ajudam"""
    return float(np.log(max(max(notas), 1e-5)))


def calcular(pesos, x):
    """Chance de cada linha de x (características e nota em inglês) ser o fim da frase"""
    x = (x - pesos["media"]) / pesos["escala"]
    chances = []
    for i in (0, 1):
        oculta = np.maximum(x @ pesos[f"wa{i}"] + pesos[f"ba{i}"], 0)
        chances.append(1 / (1 + np.exp(-(oculta @ pesos[f"wb{i}"] + pesos[f"bb{i}"])[:, 0])))
    return (chances[0] + chances[1]) / 2


class ModeloSotaque:
    def __init__(self):
        with np.load(ARQUIVO) as pesos:
            self._pesos = {nome: pesos[nome].astype(np.float32) for nome in pesos.files}
        self.reiniciar()

    def reiniciar(self):
        self._anterior = 0.0
        self._ingles = deque(maxlen=5)

    def prever(self, caracteristicas, ingles: float) -> float:
        """
        Chance, de 0 a 1, de a frase ter acabado de ser dita. É a média com o bloco
        anterior: um som parecido por um instante não basta
        """
        self._ingles.append(ingles)
        x = np.append(np.ravel(caracteristicas), resumir_ingles(self._ingles)).astype(np.float32)
        atual = float(calcular(self._pesos, x[None])[0])
        chance = (atual + self._anterior) / 2
        self._anterior = atual
        return chance
