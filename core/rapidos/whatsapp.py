"""WhatsApp: separa o pedido de envio do texto da mensagem, envia e abre"""

import re

from core.rapidos.respostas import dizer
from services.whatsapp_service import controlar_whatsapp


# O Muse, agente da Meta, recebe os pedidos numa conversa do WhatsApp
MUSE = "Muse"
# Como o reconhecimento de voz pode escrever "Muse". "Musa" e "news" só valem depois
# de "pro" ou "ao": "fala pra musa" pode ser para uma pessoa
_NOME_MUSE = (r"(?:(?:pro|ao|para o|pra o|com o|o)\s+(?:meu\s+)?(?:meta\s+)?(?:muse|musi|mius[ei]?|miuz[ei]?|mews|musa|news)"
              r"|(?:pra|para|à|a|com)\s+(?:a\s+)?(?:meta\s+)?(?:muse|musi|mius[ei]?|miuz[ei]?|mews))\b")

_RE_ENVIO = re.compile(
    r"\b(?:"
    # "pede pro Muse me lembrar da prova", "pergunta ao Muse se vai chover"
    r"(?P<muse>(?:(?P<pergunta>pergunta|pergunte|(?P<inf3>perguntar))"
    r"|pede|peça|avisa|avise|conta|conte|fala|fale|diz|diga|(?P<inf4>pedir|avisar|contar|falar|dizer|mandar|enviar)"
    r"|(?:(?:manda|mande|mandar|envia|envie|enviar)(?:\s+(?:(?:um|uma|a)\s+)?(?:mensagem|whatsapp|zap|pedido))?|mensagem)"
    r"(?:\s+(?:no|pelo)\s+(?:whatsapp|zap))?)"
    rf"\s+{_NOME_MUSE})|"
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


# O que liga "pede pro Muse" ao pedido e não faz parte dele
_RE_ANTES_DO_PEDIDO = re.compile(
    r"(?:(?:no|pelo) (?:whatsapp|zap)\b|por favor\b|[\s,.:])*")
_RE_LIGACAO_DO_PEDIDO = re.compile(
    r"(?:(?:para|pra) mim|para|pra|perguntando|(?:(?:dizendo|falando|pedindo|avisando) )?(?:que|para|pra)"
    r"|dizendo|falando|pedindo|avisando|com (?:a )?mensagem)\b[\s:,]*")


def _localizar_envio(comando: str):
    """
    Encontra o pedido de envio de mensagem no comando.
    Retorna (match, no_inicio) ou None. no_inicio indica que o pedido é o
    comando principal, e não um trecho no meio de outra frase.
    """
    cmd = comando.lower()
    for m in _RE_ENVIO.finditer(cmd):
        no_inicio = _RE_INICIO_ENVIO.fullmatch(cmd[:m.start()]) is not None
        if any(m[inf] for inf in ("inf1", "inf2", "inf3", "inf4")) and not no_inicio:
            continue  # "como é difícil falar para..." não é um pedido
        if not m["muse"] and not m["explicito"] and not m["sem_contato"]:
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


def _pedido_ao_muse(texto: str, pergunta: bool) -> str | None:
    """Separa "para me lembrar da prova" em "me lembrar da prova\""""
    texto = texto[_RE_ANTES_DO_PEDIDO.match(texto).end():]
    if not pergunta:  # em "pergunta pro Muse que horas são", o "que" faz parte
        ligacao = _RE_LIGACAO_DO_PEDIDO.match(texto)
        texto = texto[ligacao.end():] if ligacao else texto
    return texto.strip() or None


def extrair_contato_e_mensagem(comando: str):
    """
    Extrai contato e mensagem de comandos como:
    "manda mensagem pro João dizendo que chego em 10 minutos"
    "mande uma mensagem para minha mãe dizendo oi"
    "fala pra Pedro que vou chegar tarde"
    "pede pro Muse me lembrar da prova dia 15"
    """
    envio = _localizar_envio(comando)
    if not envio:
        return None, None
    if envio[0]["muse"]:
        return MUSE, _pedido_ao_muse(comando.lower()[envio[0].end():], bool(envio[0]["pergunta"]))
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
    resposta = r["mensagem"]
    if contato == MUSE and r.get("sucesso"):
        # O Jarvis não lê a resposta; sem isto, a pessoa esperaria ouvi-la
        resposta += ". A resposta dele chega no WhatsApp."
    # "envio" permite refazer um pedido que foi montado em mais de uma fala
    return {"acao": "falar", "parametro": "", "resposta": resposta, "envio": (contato, mensagem)}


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
            "resposta": ("O que você quer pedir ao Muse?" if contato == MUSE
                         else f"Qual mensagem você quer enviar para {contato}?"),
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
