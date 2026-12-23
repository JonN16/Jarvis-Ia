"""
Decide o que fazer com cada frase sem consultar a IA.

Cada assunto fica em um módulo de core/rapidos/. Aqui fica só a ordem em que
eles são tentados, que importa: a primeira etapa que reconhece a frase a atende.
"""

import re

from core.rapidos import (
    agenda, aplicativos, editar_modos, janelas, jupiter, memoria, modos, muse, notas, sistema, spotify, web,
    whatsapp
)
from core.conversa import comeca_ligando_um_modo, parece_conversa, varios_pedidos
from core.rapidos.respostas import PARA_A_IA
from core.ultimo_comando import interpretar

_COMANDO_ENCERRAR = re.compile(
    r"(jarvis )?(por favor )?(pode )?"
    r"(encerrar|encerra|encerre|desligar|desliga|desligue|goodbye)"
    r"( (o )?(jarvis|sistema|assistente))?( agora)?( por favor)?"
)


def eh_comando_encerrar(comando: str) -> bool:
    texto = " ".join(re.sub(r"[.,!?]", " ", comando.lower()).split())
    return _COMANDO_ENCERRAR.fullmatch(texto) is not None


def _encerrar(comando, texto):
    if eh_comando_encerrar(comando):
        return {"acao": "encerrar", "parametro": "", "resposta": ""}


def _pedidos_anteriores(comando, texto):
    """
    "você não fez o último comando que eu pedi", "volta para a música que eu
    pedi". Quem guarda os pedidos é main.py
    """
    # Só a parte que pode acionar ações: o texto de uma mensagem não é um pedido
    intencao = interpretar(texto)
    if intencao:
        return {"acao": intencao, "parametro": "", "resposta": ""}


# Cada etapa recebe a frase inteira e a parte dela que pode acionar ações, em
# minúsculas. Devolve o resultado, ou None para passar à próxima
_ETAPAS = [
    # Antes do WhatsApp, que trataria "pede pro musa" como uma pessoa
    muse.pedir_ao_muse,
    muse.abrir_conversa,
    # Antes de tudo que age, para o texto da mensagem não ser confundido com outro
    # comando ("... dizendo que vou dormir")
    whatsapp.enviar_mensagem,
    # Antes de fechar_app, que trataria "encerrar o jarvis" como um programa
    _encerrar,
    _pedidos_anteriores,
    # Antes dos lembretes ("coloca um timer de 30 minutos no modo estudo")
    editar_modos.mudar_modo,
    # Antes da memória ("me lembra que...") e do que poderia agir pelo texto do lembrete
    agenda.lembrar,
    # Antes de fechar_app e do que abre aplicativos ("sair do modo jogo")
    modos.usar_modo,
    agenda.informar,
    memoria.guardar_informacao,
    jupiter.consultar_jupiter,
    # Antes das etapas que abrem aplicativos
    aplicativos.fechar_app,
    janelas.mudar_tamanho,
    memoria.consultar_memoria,
    spotify.controlar_musica,
    web.abrir_na_web,
    spotify.teclas_de_midia,
    aplicativos.abrir_app_conhecido,
    notas.usar_obsidian,
    sistema.tirar_print,
    sistema.ajustar_volume,
    sistema.ajustar_brilho,
    sistema.controlar_computador,
    janelas.organizar_janelas,
    whatsapp.abrir_whatsapp,
    # Se não achar, a IA ainda pode reconhecer um site ou um nome mal transcrito
    aplicativos.abrir_outro_app,
]


# Estas procuram palavras em qualquer lugar da frase, então só valem quando ela
# parece um comando: "o que é o Discord?" não é para abrir o Discord
_SO_EM_COMANDOS = {
    aplicativos.fechar_app, web.abrir_na_web, spotify.teclas_de_midia, aplicativos.abrir_app_conhecido,
    notas.usar_obsidian, sistema.tirar_print, sistema.ajustar_volume, sistema.ajustar_brilho,
    sistema.controlar_computador, janelas.organizar_janelas,
}
# Estas fazem uma coisa só; com dois pedidos na frase, a IA separa. Mensagens, lembretes
# e mudanças de modo ficam de fora, porque o "e" pode ser parte deles
_SO_UM_PEDIDO = _SO_EM_COMANDOS | {
    modos.usar_modo, agenda.informar, jupiter.consultar_jupiter, janelas.mudar_tamanho, spotify.controlar_musica,
    aplicativos.abrir_outro_app,
}


def processar_comando(comando, sem_ia=False):
    """
    Processa o comando antes de enviar à IA.
    Retorna um dict de resultado ou None (para a IA processar).
    sem_ia: a IA não está disponível, então vale tentar mesmo o que parece conversa
    """
    # Se há um envio de mensagem no meio da frase, o contato e a mensagem
    # ficam de fora do texto que aciona comandos
    texto = whatsapp.remover_texto_mensagem(comando).lower()
    conversa = not sem_ia and parece_conversa(texto)
    varios = not sem_ia and varios_pedidos(texto)
    for etapa in _ETAPAS:
        if varios and (etapa in _SO_UM_PEDIDO or (
                etapa is editar_modos.mudar_modo and comeca_ligando_um_modo(texto))):
            continue
        if conversa and (etapa in _SO_EM_COMANDOS or (
                etapa is spotify.controlar_musica and not spotify.pede_musica(texto))):
            continue
        resultado = etapa(comando, texto)
        if resultado is PARA_A_IA:
            return None
        if resultado:
            return resultado
    return None
