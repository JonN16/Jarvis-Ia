"""Ajuda comum aos testes"""

import sys


def esquecer_modulos():
    """
    Descarta o cérebro já carregado. Os módulos dele guardam os serviços que
    importaram, então cada teste precisa carregar os seus.
    """
    for nome in list(sys.modules):
        if nome in ("main", "core.brain", "core.actions") or nome.startswith("core.rapidos"):
            del sys.modules[nome]


def da_ia(acao="falar", parametro="", resposta="", **outros):
    """O que pensar() devolve quando a IA escolhe uma ação ou, com "falar", só responde"""
    acoes = [] if acao == "falar" else [{"nome": acao, "parametro": parametro}]
    return {"acoes": acoes, "resposta": resposta, **outros}
