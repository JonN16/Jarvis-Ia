"""Acha uma pasta da pessoa pelo nome falado, sem o caminho"""

import os
import re
import time
import unicodedata
from collections import deque
from difflib import SequenceMatcher
from pathlib import Path

_PROFUNDIDADE = 6
_TEMPO_MAXIMO = 8  # segundos
_IGNORAR = {"appdata", "node_modules", "venv", "env", "__pycache__", "site-packages", "build", "dist"}
_SEM_PESO = set("a o as os e de da do das dos no na em para pra".split())


def _palavras(texto: str) -> list[str]:
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c))
    todas = re.findall(r"[a-z0-9+#]+", sem_acento)
    return [p for p in todas if p not in _SEM_PESO] or todas


def _nota(pedido: list[str], nome: str) -> float:
    """De 0 a 1. "Estudos de C" acha "Estudos C" e "estudo-c", mas não "Estudos de Cálculo\""""
    na_pasta = _palavras(nome)
    for palavra in pedido:
        # Palavras curtas precisam ser iguais: "C" não é "C++"
        if not any(palavra == p or (len(palavra) > 3 and SequenceMatcher(None, palavra, p).ratio() >= 0.8)
                   for p in na_pasta):
            return 0
    return SequenceMatcher(None, " ".join(pedido), " ".join(na_pasta)).ratio()


def achar_pasta(nome: str, raiz: Path | None = None) -> Path | None:
    """A pasta de nome mais próximo do dito, entre as da pessoa; no empate, a menos escondida"""
    pedido = _palavras(nome)
    if not pedido:
        return None
    melhor, melhor_nota = None, 0.0
    fila = deque([(raiz or Path.home(), 0)])
    fim = time.monotonic() + _TEMPO_MAXIMO
    while fila and time.monotonic() < fim:
        pasta, nivel = fila.popleft()
        try:
            with os.scandir(pasta) as itens:
                filhas = [i for i in itens if not i.name.startswith((".", "$"))
                          and i.name.lower() not in _IGNORAR and i.is_dir(follow_symlinks=False)]
        except OSError:
            continue  # sem permissão
        for filha in sorted(filhas, key=lambda i: i.name.lower()):
            nota = _nota(pedido, filha.name)
            if nota > melhor_nota:
                melhor, melhor_nota = Path(filha.path), nota
            if nivel + 1 < _PROFUNDIDADE:
                fila.append((Path(filha.path), nivel + 1))
    return melhor
