"""Janelas do Windows"""

import re

from core.rapidos.respostas import dizer
from services.navegador_service import abertos as navegadores_abertos
from services.windows_service import controlar_janela


def _extrair_app_janela(cmd):
    remover = ["minimizar", "maximizar", "restaurar", "fechar", "abrir", "focar",
               "trocar para", "mudar para", "ir para", "a janela", "o app",
               "o aplicativo", "janela do", "app do", "a aba", "a tela",
               "forçar", "forçado", "encerrar", "matar", "forcar"]
    resultado = cmd
    for r in remover:
        resultado = resultado.replace(r, "")
    return resultado.strip().strip(".,!? ") or None


_RE_TAMANHO = re.compile(
    r"(?:(?:jarvis|por favor|você|pode|quero)[ ,]+)*"
    r"(?:(?P<minimizar>minimizar?|minimize)|(?P<maximizar>maximizar?|maximize)|(?P<restaurar>restaurar?|restaure)(?= .*janela))"
    r"\b(?P<alvo>.*)"
)
_RE_NAO_E_NOME = re.compile(r"\b(?:[oa]s?|esta|essa|janelas?|d[oa]|app|aplicativo|programa|por favor|pra mim|para mim|agora)\b")


def mudar_tamanho(comando, texto):
    """
    Minimizar, maximizar e restaurar. Vem antes das etapas que abrem aplicativos,
    que atenderiam "minimizar chrome" por causa do nome
    """
    pedido = _RE_TAMANHO.match(texto)
    if not pedido or re.search(r"\b(?:volume|brilho)\b", texto):
        return None
    acao = next(a for a in ("minimizar", "maximizar", "restaurar") if pedido[a])
    alvo = pedido["alvo"].strip(" .,!?")
    if acao == "minimizar" and re.fullmatch(r"(?:tudo|todas as janelas|todos os (?:apps|aplicativos|programas))(?: .*)?", alvo):
        return dizer(controlar_janela("minimizar_tudo")["mensagem"])
    app = " ".join(_RE_NAO_E_NOME.sub(" ", alvo).split())
    if app in ("navegador", "browser"):
        app = next(iter(navegadores_abertos()), app)
    # Sem nome, vale para a janela ativa
    return dizer(controlar_janela(acao, app or None)["mensagem"])


def organizar_janelas(comando, texto):
    """Fechar, alternar, listar e abrir telas do Windows"""
    if any(w in texto for w in ["fechar janela", "fecha janela", "fechar o app",
                                "fechar a janela", "fechar app", "fecha app"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("fechar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["alt tab", "próxima janela", "proxima janela",
                                "trocar janela", "alternar janela"]):
        r = controlar_janela("alternar")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["minimizar tudo", "minimiza tudo",
                                "mostrar area de trabalho", "mostrar área de trabalho",
                                "área de trabalho", "area de trabalho"]):
        r = controlar_janela("minimizar_tudo")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["quais apps estão abertos", "quais janelas estão abertas",
                                "o que está aberto", "apps abertos", "janelas abertas",
                                "o que tenho aberto", "listar janelas", "listar apps",
                                "mostrar aplicativos", "mostrar apps", "mostrar janelas",
                                "aplicativos abertos", "quais programas", "programas abertos"]):
        r = controlar_janela("listar")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["forçar fechar", "forçar encerrar", "matar processo",
                                "forcar fechar", "forcar encerrar"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("encerrar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["configurações do windows", "configuracoes do windows",
                                "abrir configurações", "abrir configuracoes"]):
        r = controlar_janela("configuracoes")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["gerenciador de tarefas", "task manager"]):
        r = controlar_janela("gerenciador_tarefas")
        return dizer(r["mensagem"])
