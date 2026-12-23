"""WhatsApp: separa o pedido de envio do texto da mensagem, envia e abre"""

import re

from core.rapidos.respostas import dizer
from services.whatsapp_service import controlar_whatsapp


_RE_ENVIO = re.compile(
    r"\b(?:"
    # "manda (uma) mensagem pro João", "envia um zap para a Ana", "mensagem pra mãe"
    r"(?P<explicito>"
    r"(?:(?:manda|mande|mandar|envia|envie|enviar)\s+(?:(?:um|uma|a)\s+)?(?:mensagem|whatsapp|zap)|mensagem)"
    r"(?:\s+(?:no|pelo)\s+(?:whatsapp|zap))?"
    r"\s+(?:pro|pra|para|ao|à)\b)"
    # "manda mensagem", "mandar um zap no WhatsApp": falta dizer para quem
    r"|(?P<sem_contato>(?:manda|mande|envia|envie|(?P<inf1>mandar|enviar))\s+(?:uma?\s+)?"
    r"(?:mensagem|mensagens|whatsapp|zap)\b)"
    # "fala pro João que...", "manda pra Ana..."
    r"|(?:manda|mande|envia|envie|fala|fale|diz|diga|(?P<inf2>mandar|enviar|falar|dizer))"
    r"\s+(?:pro|pra|para)\b"
    r")"
)


# O que pode vir antes do pedido sem que ele deixe de ser o comando principal
_RE_INICIO_ENVIO = re.compile(
    r"(?:(?:jarvis|por favor|por gentileza|oi|olá|ei|ok|então|agora|bom dia|boa tarde|boa noite"
    r"|você|pode|poderia|consegue|quero|queria|preciso|eu|que"
    r"|(?:abrir|abre|abra) (?:o )?whatsapp|no whatsapp|pelo whatsapp|e)\b[\s,.!?]*)*"
)


# "fala pra mim que horas são", "fala pro Spotify pausar": o destino não é um contato
_DESTINOS_QUE_NAO_SAO_CONTATO = {
    "mim", "que", "quem", "onde", "quando",
    "spotify", "chrome", "navegador", "discord", "obsidian", "google", "vscode",
    "computador", "pc", "sistema", "windows",
    "dormir", "suspender", "hibernar", "desligar", "reiniciar", "bloquear",
}


_RE_SEPARADOR_MENSAGEM = re.compile(
    r" (?:dizendo|falando)(?: que)? | que | com (?:a )?mensagem |: "
)


def _localizar_envio(comando: str):
    """
    Encontra o pedido de envio de mensagem no comando.
    Retorna (match, no_inicio) ou None. no_inicio indica que o pedido é o
    comando principal, e não um trecho no meio de outra frase.
    """
    cmd = comando.lower()
    for m in _RE_ENVIO.finditer(cmd):
        no_inicio = _RE_INICIO_ENVIO.fullmatch(cmd[:m.start()]) is not None
        if (m["inf1"] or m["inf2"]) and not no_inicio:
            continue  # "como é difícil falar para..." não é um pedido
        if not m["explicito"] and not m["sem_contato"]:
            destino = [p for p in re.findall(r"\w+", cmd[m.end():]) if p not in ("o", "a")][:1]
            if not destino or destino[0].isdigit() or destino[0] in _DESTINOS_QUE_NAO_SAO_CONTATO:
                continue
        return m, no_inicio
    return None


def remover_texto_mensagem(comando: str) -> str:
    """
    Devolve só a parte do comando que pode acionar ações. O contato e o texto
    da mensagem ficam de fora, porque são conteúdo ditado pelo usuário.
    """
    envio = _localizar_envio(comando)
    return comando.lower()[:envio[0].end()] if envio else comando


def _separar_contato_e_mensagem(texto: str):
    """Separa "o joão no whatsapp dizendo oi" em ("João", "oi")"""
    # Vale o primeiro separador: os seguintes já fazem parte da mensagem
    partes = _RE_SEPARADOR_MENSAGEM.split(texto, maxsplit=1)
    mensagem = partes[1].strip() if len(partes) > 1 else None

    contato = partes[0].strip(" .,!?")
    contato = re.sub(r"(?:^| )(?:(?:no|pelo|o) )?(?:whatsapp|zap)$", "", contato).strip()
    # Remove artigos do início do contato ("a minha mãe" → "mãe")
    for art in ["a minha ", "o meu ", "minha ", "meu ", "a ", "o "]:
        if contato.startswith(art):
            contato = contato[len(art):]
            break
    return contato.title(), mensagem


def extrair_contato_e_mensagem(comando: str):
    """
    Extrai contato e mensagem de comandos como:
    "manda mensagem pro João dizendo que chego em 10 minutos"
    "mande uma mensagem para minha mãe dizendo oi"
    "fala pra Pedro que vou chegar tarde"
    """
    envio = _localizar_envio(comando)
    if not envio:
        return None, None
    contato, mensagem = _separar_contato_e_mensagem(comando.lower()[envio[0].end():])
    return (None if envio[0]["sem_contato"] else contato), mensagem


def responder_contato_whatsapp(fala: str, mensagem: str | None = None) -> dict:
    """
    Continua o envio com a resposta a "Para quem você quer mandar mensagem?".
    Aceita "João", "pro João", "João dizendo oi" ou o pedido inteiro de novo.
    mensagem é o texto que já tinha sido dito no pedido, se houver.
    """
    envio = _localizar_envio(fala)
    if envio and envio[1]:
        contato, nova = extrair_contato_e_mensagem(fala)
    else:
        nome = re.sub(r"^(?:é )?(?:(?:pro|pra|para|ao|à) )?", "", fala.lower().strip())
        contato, nova = _separar_contato_e_mensagem(nome)
    return _enviar_ou_perguntar(contato, nova or mensagem)


def _processar_envio_whatsapp(comando: str) -> dict:
    return _enviar_ou_perguntar(*extrair_contato_e_mensagem(comando))


def enviar_whatsapp(contato: str, mensagem: str) -> dict:
    r = controlar_whatsapp("enviar", contato=contato, mensagem=mensagem)
    if r.get("confirmar"):
        return {
            "acao": "aguardar",
            "tipo": "whatsapp_confirmar",
            "contato": contato,
            "conversa": r["confirmar"],
            "mensagem": mensagem,
            "resposta": r["mensagem"],
        }
    # "envio" permite refazer um pedido que foi montado em mais de uma fala
    return {"acao": "falar", "parametro": "", "resposta": r["mensagem"], "envio": (contato, mensagem)}


def confirmar_conversa_whatsapp(contato: str, conversa: str, mensagem: str) -> dict:
    """O usuário disse que a conversa achada é a certa: guarda isso e envia"""
    controlar_whatsapp("lembrar_conversa", contato=contato, conversa=conversa)
    return enviar_whatsapp(contato, mensagem)


def _enviar_ou_perguntar(contato: str | None, mensagem: str | None) -> dict:
    if contato and mensagem:
        # Tudo numa frase — envia direto
        return enviar_whatsapp(contato, mensagem)
    if contato:
        # O WhatsApp só abre quando já houver o que enviar
        return {
            "acao": "aguardar",
            "tipo": "whatsapp_mensagem",
            "contato": contato,
            "resposta": f"Qual mensagem você quer enviar para {contato}?",
        }
    return {
        "acao": "aguardar",
        "tipo": "whatsapp_contato",
        "mensagem": mensagem,
        "resposta": "Para quem você quer mandar mensagem?",
    }


def enviar_mensagem(comando, texto):
    """Quando o envio é o comando principal da frase"""
    envio = _localizar_envio(comando)
    if envio and envio[1]:
        return _processar_envio_whatsapp(comando)


def abrir_whatsapp(comando, texto):
    """Abre o WhatsApp ou atende um envio pedido no meio da frase"""
    _GATILHOS_WA_ABRIR = [
        "abrir whatsapp", "abre whatsapp", "abrir o whatsapp",
        "abre o whatsapp", "iniciar whatsapp", "abra o whatsapp",
    ]

    if _localizar_envio(comando):
        return _processar_envio_whatsapp(comando)

    if any(g in texto for g in _GATILHOS_WA_ABRIR):
        r = controlar_whatsapp("abrir")
        return dizer(r["mensagem"])
