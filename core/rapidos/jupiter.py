"""Pedidos sobre a faculdade (JúpiterWeb). A resposta é montada em main.py, fora da IA"""

from core.jupiter_comandos import interpretar


def consultar_jupiter(comando, texto):
    pedido = interpretar(texto)
    if pedido:
        return {"acao": "jupiter", "parametro": pedido, "resposta": ""}
