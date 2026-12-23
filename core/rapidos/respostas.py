"""Respostas que todos os comandos rápidos usam"""

from core.comandos import avisar_nao_encontrado
from services.app_finder import abrir_app


# Devolvido por uma etapa de core/brain.py quando só a IA pode entender a frase, e
# as etapas seguintes fariam a coisa errada com ela
PARA_A_IA = {"acao": "para_a_ia"}


def dizer(resposta: str) -> dict:
    """Resultado de um comando que só precisa falar algo"""
    return {"acao": "falar", "parametro": "", "resposta": resposta}


def abrir_e_avisar(app: str, nome: str) -> dict:
    """Abre o app e só diz que abriu se deu certo"""
    return dizer(f"Abrindo {nome}" if abrir_app(app) else avisar_nao_encontrado(nome))
