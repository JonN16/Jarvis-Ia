"""Manchetes do G1, pelos canais públicos dele (RSS), sem conta nem chave"""

import xml.etree.ElementTree as ET

import requests

from core.informacoes import ASSUNTOS

_URL = "https://g1.globo.com/rss/g1/"
_ESPERA = 8  # segundos


def manchetes(assunto: str | None = None, quantas=5) -> str:
    """Frase com as manchetes mais recentes"""
    canal = ASSUNTOS.get(assunto) if assunto else ""
    if canal is None:
        return (f"Não tenho um canal de notícias sobre {assunto}. Posso contar as gerais, ou de "
                "economia, política, tecnologia, mundo, educação, saúde ou cultura.")
    try:
        resposta = requests.get(_URL + canal, timeout=_ESPERA)
        resposta.raise_for_status()
        titulos = [t.strip().rstrip(".") for t in
                   (item.findtext("title") for item in ET.fromstring(resposta.content).iter("item")) if t]
    except (requests.RequestException, ET.ParseError) as e:
        print(f"[Notícias] Erro: {e}")
        return "Não consegui buscar as notícias agora."
    if not titulos:
        return "Não encontrei notícias agora."
    nome = f"de {assunto} " if assunto else ""
    return f"Notícias {nome}do G1: " + ". ".join(titulos[:quantas]) + "."
