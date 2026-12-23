"""Modos: uma frase que abre programas, põe música e liga um timer"""

import re
import unicodedata
import webbrowser
from datetime import datetime
from difflib import SequenceMatcher

from core.datas import extrair_duracao
from core.lembretes import Pedido
from core.rapidos.respostas import dizer
from services import modos_service
from services.app_finder import abrir_app
from services.lembretes_service import cancelar_do_modo, criar as criar_lembrete
from services.modos_service import ErroModos, Modo
from services.spotify_service import controlar_spotify

_INICIO = r"(?:(?:jarvis|por favor|ei|então) )*(?:(?:você )?(?:pode|consegue) |(?:eu )?(?:quero|queria) )?"
_FIM = r"(?: (?:por favor|agora|aí|(?:para|pra) mim|jarvis))*"
_LIGAR = (r"(?:ativar?|ative|ligar?|ligue|iniciar?|inicie|começar?|comece|abrir|abre|abra|colocar?|coloque"
          r"|bota|botar|põe|pôr|entrar?|entre|mudar?|mude|trocar?|troque)")
_SAIR = (r"(?:sair|sai|saia|desativar?|desative|desligar?|desligue|encerrar?|encerre|terminar?|termine"
         r"|parar?|pare|fechar?|feche|finalizar?|finalize|cancelar?|cancele)")
_ARTIGO = r"(?:(?:o|no|do|em|para|pra|pro|meu) )*"

_RE_LIGAR = re.compile(
    rf"{_INICIO}(?:(?P<verbo>{_LIGAR}) )?{_ARTIGO}modo (?:(?:de|do|da) )?(?P<nome>.+?){_FIM}")
_RE_SAIR = re.compile(rf"{_INICIO}{_SAIR} {_ARTIGO}modo(?: (?:(?:de|do|da) )?(?P<nome>.+?))?{_FIM}")
_RE_LISTAR = re.compile(
    rf"{_INICIO}(?:(?:quais|que|listar?|mostrar?|me (?:diz|fala|mostra)) )(?:são )?(?:(?:os|meus|seus) )*modos"
    r"(?: (?:que )?(?:(?:eu|você) )?(?:tenho|tem|existem|conhece))?")
_RE_EDITAR = re.compile(
    rf"{_INICIO}(?:(?:editar?|edite|mudar?|mude|alterar?|altere|configurar?|configure|personalizar?|abrir|abre|abra)"
    r" (?:(?:o|os|as|meus|arquivo|configurações|dos|de) )*modos"
    r"|(?:criar?|crie|adicionar?|adicione) (?:(?:um|outro|novo) )*modo(?: .+)?)" + _FIM)

# "Ativar modo sleep" suspende o computador, em core/rapidos/sistema.py
_DO_SISTEMA = {"sleep", "dormir", "suspender", "hibernar"}

# Último modo ligado desde que o Jarvis abriu
_ligado: Modo | None = None


def _simplificar(texto: str) -> str:
    separado = unicodedata.normalize("NFD", texto.lower())
    return " ".join("".join(c for c in separado if unicodedata.category(c) != "Mn").split())


def _achar(modos: list[Modo], nome: str) -> Modo | None:
    """O modo com o nome dito, ou com um quase igual ("jogos" por "jogo")"""
    dito = _simplificar(nome)
    notas = [(SequenceMatcher(None, dito, _simplificar(n)).ratio(), i)
             for i, modo in enumerate(modos) for n in modo.nomes]
    nota, posicao = max(notas, default=(0, 0))
    return modos[posicao] if nota >= 0.8 else None


def _juntar(nomes: list[str]) -> str:
    return " e ".join([", ".join(nomes[:-1]), nomes[-1]]) if len(nomes) > 1 else "".join(nomes)


def _abrir_site(endereco: str) -> bool:
    if "://" not in endereco:
        endereco = f"https://{endereco}"
    return endereco.startswith(("https://", "http://")) and webbrowser.open(endereco)


def _ligar(modo: Modo, duracao=None) -> dict:
    global _ligado
    feito, problemas = [], []

    abertos, faltaram = [], []
    for nomes, abrir in ((modo.abrir, abrir_app), (modo.sites, _abrir_site)):
        for nome in nomes:
            (abertos if abrir(nome) else faltaram).append(nome)
    if abertos:
        feito.append(f"Abri {_juntar(abertos)}.")
    if faltaram:
        problemas.append(f"Não consegui abrir {_juntar(faltaram)}.")

    # O timer do modo anterior não vale mais
    cancelar_do_modo()
    duracao = duracao or modo.timer
    if duracao:
        feito.append(criar_lembrete(Pedido("criar", "timer", f"modo {modo.nome}", datetime.now() + duracao,
                                           duracao=duracao, do_modo=True)))
    elif modo.timer_invalido:
        problemas.append(f"Não entendi o timer {modo.timer_invalido}. Escreva, por exemplo, 50 minutos.")

    # Por último, porque abrir o Spotify pode demorar
    if modo.playlist:
        curtidas = _simplificar(modo.playlist) == "curtidas"
        resultado = controlar_spotify(*(["liked"] if curtidas else ["playlist", modo.playlist]))
        (feito if resultado["sucesso"] else problemas).append(resultado["mensagem"].rstrip(".") + ".")

    if feito:
        _ligado = modo
        inicio = f"Modo {modo.nome} ligado."
    elif problemas:
        inicio = f"Não consegui ligar o modo {modo.nome}."
    else:
        inicio = f"O modo {modo.nome} está vazio. Diga editar os modos para escolher o que ele faz."
    return dizer(" ".join([inicio, *feito, *problemas]))


def _sair(modo: Modo | None) -> dict:
    """Para o timer e a música. Os programas ficam abertos, para não perder nada que não foi salvo"""
    global _ligado
    tinha_timer = cancelar_do_modo()
    if not modo and not tinha_timer:
        return dizer("Nenhum modo está ligado.")
    partes = [f"Saí do modo {modo.nome}." if modo else "Saí do modo."]
    if tinha_timer:
        partes.append("Cancelei o timer.")
    if modo and modo.playlist:
        partes.append(controlar_spotify("pause")["mensagem"].rstrip(".") + ".")
    _ligado = None
    return dizer(" ".join(partes))


def usar_modo(comando, texto):
    """Liga, encerra, lista ou edita os modos"""
    fala = " ".join(re.sub(r"[.,!?]+(?=\s|$)", " ", texto).split())
    if not re.search(r"\bmodos?\b", fala):
        return None
    try:
        return _atender(fala)
    except ErroModos as e:
        return dizer(str(e))


def _atender(fala: str) -> dict | None:
    if _RE_EDITAR.fullmatch(fala):
        if modos_service.abrir_arquivo():
            return dizer("Abri o arquivo dos modos. Mude o que quiser e salve.")
        return dizer("Não consegui abrir o arquivo dos modos. Ele se chama modos ponto ini, na pasta do Jarvis.")
    if _RE_LISTAR.fullmatch(fala):
        nomes = [modo.nome for modo in modos_service.carregar()]
        if not nomes:
            return dizer("Você não tem nenhum modo. Diga editar os modos para criar um.")
        return dizer(f"Você tem: {_juntar(nomes)}. Para mudar, diga editar os modos.")

    sair = _RE_SAIR.fullmatch(fala)
    if sair:
        if not sair["nome"]:
            return _sair(_ligado)
        modo = _achar(modos_service.carregar(), sair["nome"])
        return _sair(modo) if modo else None

    ligar = _RE_LIGAR.fullmatch(fala)
    if not ligar:
        return None
    modos = modos_service.carregar()
    nome, duracao = ligar["nome"], None
    modo = _achar(modos, nome)
    if not modo:
        # "modo estudo por 30 minutos"
        duracao, nome = extrair_duracao(nome, exigir_prefixo=False)
        nome = re.sub(r"(?: (?:por|de|durante|com|timer))+$", "", nome)
        modo = _achar(modos, nome)
    if modo:
        return _ligar(modo, duracao)
    # Sem um verbo, pode ser outro assunto ("modo de preparo do bolo")
    if ligar["verbo"] and nome not in _DO_SISTEMA and len(nome.split()) <= 3:
        nomes = _juntar([m.nome for m in modos])
        return dizer(f"Não tenho o modo {nome}." + (f" Você tem: {nomes}." if nomes else ""))
    return None
