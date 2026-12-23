"""
Pedidos ao Muse, o agente da Meta, quando a frase não é o "pede pro Muse..." de
sempre: frases mais soltas e o nome trocado pelo reconhecimento de voz. Aqui nada
é enviado: o Jarvis diz o texto e só manda depois do "sim".
"""

import re

from core.rapidos.respostas import dizer
from core.rapidos.whatsapp import (
    DESTINOS_QUE_NAO_SAO_CONTATO, GRAFIAS_MUSE, MUSE, eh_pedido_claro_ao_muse, limpar_pedido_ao_muse
)
from services.whatsapp_service import controlar_whatsapp

# "almoço" e "música" apareceram no lugar de "Muse" num teste real; as outras são parecidas.
# São palavras comuns, então só contam se vier um pedido próprio de uma agenda
_TROCAS = r"(?:almoço|músicas?|musa|museu|mouse|news)"
_NOME = rf"(?:(?:meta )?(?P<muse>{GRAFIAS_MUSE})|(?P<troca>{_TROCAS}))\b"

_INFINITIVO = (r"(?:me )?(?:lembrar|esquecer|cancelar|desmarcar|remarcar|marcar|agendar|anotar|avisar)\b"
               r"(?! presença)")
_ACAO = (rf"(?:{_INFINITIVO}|me (?:lembre|avise|acorde|acordar|mande|mandar|ajude|ajudar|mostre|mostrar)\b"
         r"|(?:esqueça|esquece|cancele|cancela|desmarque|desmarca|remarque|remarca|marque|agende|agenda|anote|anota)\b)")
# Com o nome certo, também o jeito de falar com ele: "Muse, me lembra da prova"
_ACAO_DITA_A_ELE = (rf"(?:{_ACAO}|me (?:lembra|avisa|acorda|manda|ajuda|mostra|diz|fala)\b"
                    r"|(?:lembra|lembre|marca|coloca|coloque|colocar|cria|crie|criar|pesquisa|pesquise|pesquisar)\b)")

_ENFEITE = (r"(?:(?:jarvis|não|então|mas|ah|olha|ei|ok|tá|por favor|agora|e|eu|que|você|vc|pode|poderia|consegue"
            r"|quero|queria|preciso|dá|tem como|para|pra|coloca|escreve|faz) )*")
# "Eu falei para você pedir", "eu quero que você peça", "era para pedir"
_RECLAMACAO = r"(?:(?:eu )?(?:já )?(?:te )?(?:falei|disse|pedi|mandei|tô falando|estou falando|era) (?:para|pra|que) (?:você |vc )?)?"
_PEDIR = (r"(?:pede|peça|pedir|pedisse|(?P<pergunta>pergunta|pergunte|perguntar|perguntasse)|avisa|avise|avisar|fala|fale|falar|falasse"
          r"|diz|diga|dizer|manda|mande|mandar|mandasse|envia|enviar)(?: (?:uma )?mensagem)?")
_NO_WHATSAPP = r"(?: (?:no|pelo) (?:whatsapp|zap))?"

_RE_PEDIR = re.compile(
    rf"{_ENFEITE}{_RECLAMACAO}{_ENFEITE}{_PEDIR}{_NO_WHATSAPP} "
    rf"(?:(?P<masculino>pro|ao|para o|pra o|por|o)|para a|pra a|para|pra|à|a) {_NOME}{_NO_WHATSAPP}(?P<resto> .+)")
_RE_CHAMAR = re.compile(rf"(?:(?:ei|oi|olá|então|agora|o|ô) )*{_NOME}{_NO_WHATSAPP}(?P<resto> .+)")
# "Coloca no Muse um lembrete da prova": sem isto, o lembrete ficaria no Jarvis
_RE_NO_MUSE = re.compile(
    rf"{_ENFEITE}(?P<antes>(?:{_ACAO_DITA_A_ELE}|coloca|coloque|põe|bota)(?: .+?)?) "
    rf"(?:lá )?(?:no|pelo|com o) (?:meta )?(?:{GRAFIAS_MUSE})\b(?P<depois>.*)")
_LIGACAO = r"(?: (?:e|para|pra|que))?"


def _limpar(fala: str) -> str:
    return " ".join(re.sub(r"[^\w\s:/-]", " ", fala.lower()).split())


def interpretar_muse(fala: str) -> tuple[str, bool] | None:
    """
    (texto do pedido, se o nome veio trocado) de um pedido que precisa de
    confirmação, ou None. "Pede pro Muse..." não precisa; "pede para o almoço uma
    pizza" e "música anterior" não são para ele.
    """
    if eh_pedido_claro_ao_muse(fala):
        return None
    texto = _limpar(fala)
    m = _RE_PEDIR.fullmatch(texto)
    if m:
        # "Fala pra musa que cheguei" é para uma pessoa; "fala pro musa", não
        pessoa = m["troca"] == "musa" and not m["masculino"]
        claro = m["muse"] or (m["troca"] in ("musa", "news") and m["masculino"])
        if not pessoa and (claro or re.match(rf"{_LIGACAO} {_ACAO}", m["resto"])):
            resto = m["resto"].strip()
            return limpar_pedido_ao_muse(resto if claro else re.sub(r"^e ", "", resto),
                                         bool(m["pergunta"])), bool(m["troca"])

    m = _RE_CHAMAR.fullmatch(texto)
    if m and re.match(rf" {_ACAO_DITA_A_ELE if m['muse'] else _INFINITIVO}", m["resto"]):
        return limpar_pedido_ao_muse(m["resto"]), bool(m["troca"])

    m = _RE_NO_MUSE.fullmatch(texto)
    if m:
        return limpar_pedido_ao_muse(m["antes"] + m["depois"]), False
    return None


def perguntar_se_envia(pedido: str, nome_trocado: bool = False) -> dict:
    """Diz o texto inteiro, para a pessoa perceber uma palavra que o microfone trocou"""
    pergunta = f"Posso mandar pro Muse: {pedido}?"
    if nome_trocado:
        pergunta = f"Acho que você falou do Muse. {pergunta}"
    return {"acao": "aguardar", "tipo": "confirmar_pedido", "contato": MUSE, "mensagem": pedido,
            "resposta": pergunta, "manter_registro": True}


# "Não, é me lembrar da prova": a correção do texto que o Jarvis acabou de ler
_RE_CORRECAO = re.compile(
    r"(?:não |nao )?(?:(?:é|era|foi|eu disse|eu falei|eu quis dizer|manda|coloca) )+(?:(?:para|pra|que) )?(?P<texto>\S+ .+)")
_RE_CORRECAO_CURTA = re.compile(rf"(?:não |nao )?(?P<texto>{_INFINITIVO} .+)")


def corrigir_pedido(fala: str) -> str | None:
    """O novo texto, se a resposta à pergunta foi uma correção"""
    texto = _limpar(fala)
    m = _RE_CORRECAO_CURTA.fullmatch(texto)
    if not m and texto.startswith(("não ", "nao ", "é ", "era ", "eu disse ", "eu falei ", "eu quis ")):
        m = _RE_CORRECAO.fullmatch(texto)
    return limpar_pedido_ao_muse(m["texto"]) if m else None


def pedir_ao_muse(comando, texto):
    """Pedidos ao Muse que precisam de um "sim" antes"""
    pedido = interpretar_muse(comando)
    if pedido and pedido[0]:
        return perguntar_se_envia(*pedido)


# ------------------------------------------------------------------
# Abrir a conversa de alguém
# ------------------------------------------------------------------
_RE_ABRIR_CONVERSA = re.compile(
    rf"{_ENFEITE}(?:me )?(?:abrir|abre|abra|mostrar?|mostre|ver) (?:a |o |as )?"
    r"(?:conversa|chat|mensagens|resposta)(?: no whatsapp)? "
    r"(?:(?P<ultima>del[ea])|(?:do|da|de|com o|com a|com) (?:(?:meu|minha) )?(?P<nome>.+?))"
    r"(?: (?:no|do) whatsapp)?(?: (?:(?:para|pra) mim|por favor|agora|aí))*")
_RE_NOME = re.compile(_NOME)


def abrir_conversa(comando, texto):
    """"Abre a conversa do Muse", ou "a conversa dele", que é a última para onde o Jarvis enviou"""
    m = _RE_ABRIR_CONVERSA.fullmatch(_limpar(comando))
    if not m:
        return None
    if m["ultima"]:
        return {"acao": "abrir_ultima_conversa", "parametro": "", "resposta": ""}
    if _RE_NOME.fullmatch(m["nome"]):
        return mostrar_conversa(MUSE)
    if m["nome"].split()[0] in DESTINOS_QUE_NAO_SAO_CONTATO or len(m["nome"].split()) > 4:
        return None
    return mostrar_conversa(m["nome"].title())


def mostrar_conversa(contato: str) -> dict:
    return dizer(controlar_whatsapp("abrir_conversa", contato=contato)["mensagem"])
