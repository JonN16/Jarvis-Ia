"""
Entende os pedidos de previsão do tempo, notícias e resumo do dia.
"""

import re
from datetime import date

from core.datas import extrair_dia

# Palavra que a pessoa diz → canal do G1
ASSUNTOS = {
    "economia": "economia/", "dinheiro": "economia/", "política": "politica/", "politica": "politica/",
    "tecnologia": "tecnologia/", "mundo": "mundo/", "internacionais": "mundo/",
    "educação": "educacao/", "saúde": "ciencia-e-saude/", "ciência": "ciencia-e-saude/",
    "cultura": "pop-arte/", "famosos": "pop-arte/",
}

_INICIO = (r"(?:(?:jarvis|por favor|ei|oi|olá) )*(?:(?:você )?(?:pode|consegue|sabe) )?(?:(?:eu )?quero saber )?"
           r"(?:me )?(?:(?:fala|fale|falar|diz|diga|dizer|conta|conte|contar|mostra|mostre|mostrar|ver|dar|dá|dê"
           r"|ler|lê|leia|qual é|qual|quais são|quais|como está|como tá|como vai estar|como vai ficar|como fica"
           r"|como é que está|tem) )?(?:o |a |as |os )?")
_RE_TEMPO = re.compile(
    rf"{_INICIO}(?:previsão do tempo|previsão(?= (?:para|pra|de) (?:hoje|amanhã)|$)|(?:tempo|clima|temperatura)(?: lá fora)?"
    r"(?= (?:em|no|na|para|pra|hoje|amanhã|agora|aqui|depois|segunda|terça|quarta|quinta|sexta|sábado|domingo)\b|$))"
    r"(?P<resto>.*)"
    r"|(?:jarvis )?(?:será que )?(?:vai|está|tá) (?:chover|chovendo|fazer (?:frio|calor|sol)|(?:frio|calor))(?P<resto2>.*)"
)
# Ditos junto do pedido, mas que não fazem parte do nome da cidade
_RE_AGORA = re.compile(r"\b(?:agora|aqui|lá fora|por favor|mais tarde|(?:de|à|a) (?:manhã|tarde|noite))\b")
_RE_ARTIGO = re.compile(r"^(?:(?:em|no|na|nos|nas|de|do|da|para|pra|o|a|cidade)\b ?)+")
_NAO_SAO_CIDADES = re.compile(r"\b(?:computador|pc|cpu|processador|placa|gpu|sistema|forno|spotify)\b")

_RE_NOTICIAS = re.compile(
    rf"{_INICIO}(?:últimas |principais )?(?:notícias?|manchetes?)"
    r"(?: (?:do dia|de hoje|do brasil|do g1|mais recentes|principais))*(?: (?:de|do|da|sobre) (?P<assunto>.+))?"
)
_RE_RESUMO = re.compile(
    r"(?:(?:jarvis|oi|olá) )?(?:bom dia(?: jarvis)?|(?:me )?(?:dá|dê|dar|faz|fala|diz|conta)?(?: ?o)? ?resumo do (?:meu )?dia)"
)


def _limpar(comando: str) -> str:
    return " ".join(re.sub(r"[.,!?]", " ", comando.lower()).split())


def eh_resumo_do_dia(comando: str) -> bool:
    return _RE_RESUMO.fullmatch(_limpar(comando)) is not None


def interpretar_noticias(comando: str) -> tuple[str | None] | None:
    """(assunto ou None,) se for um pedido de notícias; senão, None"""
    achado = _RE_NOTICIAS.fullmatch(_limpar(comando))
    if not achado:
        return None
    assunto = achado["assunto"]
    # "da área de tecnologia" → "tecnologia"
    return (next((a for a in ASSUNTOS if assunto and a in assunto.split()), assunto),)


def interpretar_tempo(comando: str, hoje: date | None = None) -> tuple[str | None, date | None] | None:
    """(cidade ou None, dia ou None) se for um pedido de previsão; senão, None"""
    achado = _RE_TEMPO.fullmatch(_limpar(comando))
    if not achado:
        return None
    resto = (achado["resto"] or achado["resto2"] or "").strip()
    dia, resto = extrair_dia(resto, hoje or date.today())
    resto = " ".join(_RE_AGORA.sub(" ", resto).split())
    if _NAO_SAO_CIDADES.search(resto):
        return None
    return limpar_cidade(resto), dia


def limpar_cidade(fala: str) -> str | None:
    """Nome da cidade em "em Campinas" ou "eu moro em Campinas" """
    fala = re.sub(r"^(?:eu )?(?:moro|estou|tô|fico)\b ?|^é ", "", _limpar(fala))
    return re.sub(r" por favor$", "", _RE_ARTIGO.sub("", fala)).strip().title() or None
