"""Lembretes, previsão do tempo, notícias e resumo do dia"""

from concurrent.futures import ThreadPoolExecutor

from core.informacoes import eh_resumo_do_dia, interpretar_noticias, interpretar_tempo
from core.lembretes import interpretar_lembrete
from core.rapidos.respostas import dizer
from services.lembretes_service import (
    criar as criar_lembrete, listar as listar_lembretes, cancelar as cancelar_lembrete, reiniciar_timer
)
from services.noticias_service import manchetes
from services.tempo_service import cidade_salva, prever
from services.system_service import controlar_sistema


def tratar_lembrete(pedido, comando: str) -> dict:
    """Cria, lista ou cancela; se faltar a hora, pergunta"""
    if pedido.acao == "listar":
        return dizer(listar_lembretes())
    if pedido.acao == "cancelar":
        return dizer(cancelar_lembrete(pedido.tipo, pedido.texto))
    if pedido.acao == "reiniciar":
        feito = reiniciar_timer(pedido.texto, pedido.duracao)
        if feito:
            return dizer(feito)
        return {"acao": "aguardar", "tipo": "lembrete_hora", "mensagem": "timer",
                "resposta": "Não tem timer para recomeçar. Quer um de quanto tempo?"}
    if pedido.acao == "falta_hora":
        pergunta = "De quanto tempo?" if pedido.tipo == "timer" else "Para que horas?"
        return {"acao": "aguardar", "tipo": "lembrete_hora", "mensagem": comando, "resposta": pergunta}
    return dizer(criar_lembrete(pedido))


def lembrar(comando, texto):
    """Lembretes, alarmes e timers"""
    pedido = interpretar_lembrete(comando)
    if pedido:
        return tratar_lembrete(pedido, comando)


def _resumo_do_dia() -> dict:
    """Hora, tempo, lembretes de hoje e manchetes. Tempo e notícias são buscados juntos"""
    with ThreadPoolExecutor() as buscas:
        tempo = buscas.submit(prever) if cidade_salva() else None
        noticias = buscas.submit(manchetes, None, 3)
        partes = [
            controlar_sistema("hora_data")["mensagem"],
            tempo.result() if tempo else "",
            listar_lembretes(so_hoje=True) or "Você não tem lembretes para hoje.",
            noticias.result(),
        ]
    if not tempo:
        partes.append("Diga previsão do tempo para eu saber sua cidade e incluir o clima aqui.")
    return dizer(" ".join(p for p in partes if p))


def informar(comando, texto):
    """Resumo do dia, notícias ou previsão do tempo, se for um desses pedidos"""
    if eh_resumo_do_dia(comando):
        return _resumo_do_dia()
    noticias = interpretar_noticias(comando)
    if noticias:
        return dizer(manchetes(noticias[0]))
    tempo = interpretar_tempo(comando)
    if tempo:
        cidade, dia = tempo
        if cidade or cidade_salva():
            return dizer(prever(cidade, dia))
        return {"acao": "aguardar", "tipo": "tempo_cidade", "mensagem": comando,
                "resposta": "Em qual cidade você mora?"}
    return None
