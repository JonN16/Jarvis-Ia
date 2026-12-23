"""Respostas que todos os comandos rápidos usam"""

from core.comandos import avisar_nao_encontrado
from services.app_finder import abrir_app


def dizer(resposta: str) -> dict:
    """Resultado de um comando que só precisa falar algo"""
    return {"acao": "falar", "parametro": "", "resposta": resposta}


def abrir_e_avisar(app: str, nome: str) -> dict:
    """Abre o app e só diz que abriu se deu certo"""
    return dizer(f"Abrindo {nome}" if abrir_app(app) else avisar_nao_encontrado(nome))
