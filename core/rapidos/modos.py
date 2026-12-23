"""Modos: uma frase que abre programas, põe música e liga um timer"""

import os
import re
import unicodedata
import webbrowser
from datetime import datetime
from difflib import SequenceMatcher

from core.datas import extrair_duracao
from core.lembretes import Pedido
from core.rapidos.respostas import dizer
from services import modos_service
from services.app_finder import abrir_app, abrir_no_vscode, abrir_pasta
from services.lembretes_service import cancelar_do_modo, criar as criar_lembrete
from services.modos_service import ErroModos, Modo
from services.spotify_service import controlar_spotify

INICIO = r"(?:(?:jarvis|por favor|ei|então) )*(?:(?:você )?(?:pode|consegue) |(?:eu )?(?:quero|queria) )?"
_FIM = r"(?: (?:por favor|agora|aí|(?:para|pra) mim|jarvis))*"
_LIGAR = (r"(?:ativar?|ative|ligar?|ligue|iniciar?|inicie|começar?|comece|abrir|abre|abra|colocar?|coloque"
          r"|bota|botar|põe|pôr|entrar?|entre|mudar?|mude|trocar?|troque)")
_SAIR = (r"(?:sair|sai|saia|desativar?|desative|desligar?|desligue|encerrar?|encerre|terminar?|termine"
         r"|parar?|pare|fechar?|feche|finalizar?|finalize|cancelar?|cancele)")
_ARTIGO = r"(?:(?:o|no|do|em|para|pra|pro|meu) )*"

_RE_LIGAR = re.compile(
    rf"{INICIO}(?:(?P<verbo>{_LIGAR}) )?{_ARTIGO}modo (?:(?:de|do|da) )?(?P<nome>.+?){_FIM}")
_RE_SAIR = re.compile(rf"{INICIO}{_SAIR} {_ARTIGO}modo(?: (?:(?:de|do|da) )?(?P<nome>.+?))?{_FIM}")
_RE_LISTAR = re.compile(
    rf"{INICIO}(?:(?:quais|que|listar?|mostrar?|me (?:diz|fala|mostra)) )(?:são )?(?:(?:os|meus|seus) )*modos"
    r"(?: (?:que )?(?:(?:eu|você) )?(?:tenho|tem|existem|conhece))?")
_RE_EDITAR = re.compile(
    rf"{INICIO}(?:(?:editar?|edite|mudar?|mude|alterar?|altere|configurar?|configure|personalizar?|abrir|abre|abra)"
    r" (?:(?:o|os|as|meus|arquivo|configurações|dos|de) )*modos"
    r"|(?:criar?|crie|adicionar?|adicione) (?:(?:um|outro|novo) )*modo(?: novo)?"
    r"|(?:editar?|edite|configurar?|configure) (?:o )?modo(?: (?:de )?\w+)?)" + _FIM)

# "Ativar modo sleep" suspende o computador, em core/rapidos/sistema.py
_DO_SISTEMA = {"sleep", "dormir", "suspender", "hibernar"}

# Último modo ligado desde que o Jarvis abriu
_ligado: Modo | None = None


def simplificar(texto: str) -> str:
    separado = unicodedata.normalize("NFD", texto.lower())
    return " ".join("".join(c for c in separado if unicodedata.category(c) != "Mn").split())


def _comparar(modos: list[Modo], nome: str) -> tuple[float, Modo | None]:
    """O modo de nome mais parecido com o dito ("jogos" por "jogo"), e quanto parece, de 0 a 1"""
    dito = simplificar(nome)
    notas = [(SequenceMatcher(None, dito, simplificar(n)).ratio(), i)
             for i, modo in enumerate(modos) for n in modo.nomes]
    nota, posicao = max(notas, default=(0, 0))
    return (nota, modos[posicao]) if nota >= 0.8 else (0, None)


def _achar(modos: list[Modo], nome: str) -> Modo | None:
    return _comparar(modos, nome)[1]


def juntar(nomes: list[str]) -> str:
    return " e ".join([", ".join(nomes[:-1]), nomes[-1]]) if len(nomes) > 1 else "".join(nomes)


def _abrir_site(endereco: str) -> bool:
    if "://" not in endereco:
        endereco = f"https://{endereco}"
    return endereco.startswith(("https://", "http://")) and webbrowser.open(endereco)


def eh_vscode(nome: str) -> bool:
    return simplificar(nome).replace(" ", "") in ("vscode", "visualstudiocode", "code")


def _abrir_com_pasta(modo: Modo) -> tuple[list[str], list[str], list[str]]:
    """Abre a pasta do modo. Devolve os programas que faltam abrir, o que abriu e o que deu errado"""
    editor = next((n for n in modo.abrir if eh_vscode(n)), None)
    outros = [n for n in modo.abrir if n != editor]
    if modo.pasta == modos_service.PASTA_A_ESCOLHER:
        return modo.abrir, [], [f"Falta escolher a pasta. Diga, por exemplo, "
                                f"a pasta do modo {modo.nome} é estudos de C."]
    pasta = os.path.expandvars(os.path.expanduser(modo.pasta))
    if not os.path.isdir(pasta):
        return modo.abrir, [], [f"Não encontrei a pasta {modo.pasta}."]
    nome = os.path.basename(os.path.normpath(pasta)) or pasta
    if not editor:
        aberta = abrir_pasta(pasta)
        return outros, [f"a pasta {nome}"] if aberta else [], [] if aberta else [f"Não consegui abrir a pasta {nome}."]
    if abrir_no_vscode(pasta):
        return outros, [f"{editor} na pasta {nome}"], []
    return modo.abrir, [], [f"Não consegui abrir a pasta {nome} no VS Code."]


def _ligar(modo: Modo, duracao=None) -> dict:
    global _ligado
    feito, problemas = [], []

    programas, abertos, faltaram = modo.abrir, [], []
    if modo.pasta:
        programas, abertos, problemas = _abrir_com_pasta(modo)
    for nomes, abrir in ((programas, abrir_app), (modo.sites, _abrir_site)):
        for nome in nomes:
            (abertos if abrir(nome) else faltaram).append(nome)
    if abertos:
        feito.append(f"Abri {juntar(abertos)}.")
    if faltaram:
        problemas.append(f"Não consegui abrir {juntar(faltaram)}.")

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
        curtidas = simplificar(modo.playlist) == "curtidas"
        resultado = controlar_spotify(*(["liked"] if curtidas else ["my_playlist", modo.playlist]))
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


# ------------------------------------------------------------------
# Trocar a música de um modo
# ------------------------------------------------------------------
_COISA = r"(?P<coisa>playlists?|m[úu]sicas?|mix|curtidas|trilha|som)"
_ANTES = r"(?:(?:tipo|aí|a|as|o|os|uma|umas|minhas?|meus?|outras?) )*"
# O ".*" do começo leva ao último pedido da fala: antes dele costuma vir a reclamação
_RE_POR_MUSICA = re.compile(
    r"(?:.*\b)?(?:colocar?|coloque|botar?|bote|pôr|põe|ponha|usar?|use|deixar?|deixe|tocar?|toque|guardar?|guarde"
    rf"|salvar?|salve|quero|queria) {_ANTES}(?P<essa>(?:essa|esta|esse|este) )?{_COISA}\b ?(?P<nome>.*)")
_RE_TROCAR_MUSICA = re.compile(
    r"(?:.*\b)?(?:trocar?|troque|mudar?|mude|substituir?|substitua|alterar?|altere) "
    rf"{_ANTES}{_COISA}\b(?P<antiga>.*?)(?: (?:para|pra|por|pel[ao]s?) (?P<nome>.+))?")
# "em vez dessas daí"
_RE_EM_VEZ = re.compile(r" (?:em vez|(?:ao )?invés|no lugar) d.*")
_RE_NO_MODO = re.compile(r" (?:(?:no|do|para o|pra o|pro|para|pra|em) )?(?:(?:nesse|neste|desse|deste|esse|este) )?modo\b"
                         r"(?: (?:de|do|da)\b)?")
_RE_NESSE_MODO = re.compile(r" (?:nesse|neste|desse|deste|esse|este) modo")
_RE_ENFEITE_NOME = re.compile(
    r"^(?:(?:playlists?|m[úu]sicas?|a|o|as|os|do|da|de|das|dos|minhas?|chamada|com o nome) )+"
    r"|(?: (?:no|do) spotify|(?: por favor| agora| aí| pra mim| para mim| jarvis))+$")
_RE_TOCANDO = re.compile(r"que (?:está|tá|estou|tô|eu estou|eu tô) (?:tocando|ouvindo|escutando)(?: agora)?")


def tirar_modo(fala: str, modos: list[Modo]) -> tuple[Modo | None, bool, str]:
    """O modo citado na fala, se ela fala do modo ligado sem dizer o nome, e a fala sem isso"""
    for achado in _RE_NO_MODO.finditer(fala):
        depois = fala[achado.end():].split()
        # O nome pode ter várias palavras. Entre os parecidos, vale o mais exato, para
        # "modo estudo e abre..." não levar o "e" junto; no empate, o mais comprido
        candidatos = [(*_comparar(modos, " ".join(depois[:n])), n) for n in range(1, min(6, len(depois)) + 1)]
        _, modo, quantas = max(candidatos, key=lambda c: (c[0], c[2]), default=(0, None, 0))
        if modo:
            return modo, False, " ".join([fala[:achado.start()], *depois[quantas:]])
        if not depois or _RE_NESSE_MODO.match(achado[0]):
            return None, True, " ".join([fala[:achado.start()], *depois])
    return None, False, fala


def conferir_materia(fala: str, modos: list[Modo]):
    """"Modo estudo de inglês" não pode virar o modo estudo se o de inglês não existe"""
    for modo in modos:
        for nome in modo.nomes:
            achado = re.search(rf"\bmodo (?:de )?{re.escape(simplificar(nome))} de (?P<resto>(?!novo\b|uma vez\b).+)",
                               simplificar(fala))
            if not achado or extrair_duracao(achado["resto"], exigir_prefixo=False)[0]:
                continue
            if tirar_modo(f" {fala}", modos)[0] is not modo:
                continue  # existe um modo com o nome inteiro
            inteiro = f"{modo.nome} de {' '.join(achado['resto'].split()[:3])}"
            raise ErroModos(f"Não tenho o modo {inteiro}. Para criar, diga: cria o modo {inteiro}.")


def _trocar_musica(fala: str) -> dict | None:
    """
    "Troca a música do modo estudo para mix amor", "coloca a playlist mix amor em
    vez dessas". Sem citar um modo nem dizer que é uma troca, é só um pedido de música.
    """
    if not re.search(rf"\b{_COISA}\b", fala):
        return None
    modos = modos_service.carregar()
    sem_troca = _RE_EM_VEZ.sub("", fala)
    em_vez = sem_troca != fala
    modo, no_ligado, resto = tirar_modo(sem_troca, modos)
    if em_vez and not modo:
        # "Para estudar em vez dessas" também diz qual é o modo
        for achado in re.finditer(r" (?:para|pra) (\w+)", resto):
            modo = next((m for m in modos if simplificar(achado[1]) in map(simplificar, m.nomes)), None)
            if modo:
                resto = resto[:achado.start()] + resto[achado.end():]
                break
        # "Coloca X em vez dessas do modo estudo"
        modo = modo or tirar_modo(fala, modos)[0]

    if re.search(r"\b(?:abr(?:a|e|ir)|timer)\b", resto):
        return None  # pede mais do que a música: a IA separa as partes

    trocar = _RE_TROCAR_MUSICA.fullmatch(resto)
    pedido = trocar or _RE_POR_MUSICA.fullmatch(resto)
    if not pedido:
        return None
    # "Troca a música" sozinho é pular para outra
    troca_todas = trocar and pedido["nome"] and pedido["coisa"] in ("playlist", "músicas", "musicas")
    if not modo:
        if not (no_ligado or ((em_vez or troca_todas) and _ligado)):
            return None
        if not _ligado:
            return dizer("Nenhum modo está ligado. Diga, por exemplo, troca a música do modo estudo para mix amor.")
        modo = _achar(modos, _ligado.nome)
        if not modo:
            return None  # foi apagado do arquivo
    conferir_materia(sem_troca, modos)

    nome = pedido["nome"] or ""
    if not trocar:
        if pedido["coisa"] in ("mix", "curtidas"):
            nome = f"{pedido['coisa']} {nome}"
        if pedido["essa"] or _RE_TOCANDO.search(nome):
            return _guardar_a_que_toca(modo)
    nome = _RE_ENFEITE_NOME.sub("", _RE_ENFEITE_NOME.sub("", nome.strip())).strip()
    if not nome:
        return dizer(f"Qual playlist? Diga, por exemplo, troca a música do modo {modo.nome} para mix amor.")
    return _guardar_playlist(modo, "curtidas" if re.search(r"\bcurti(?:das?|dos?)\b", nome) else nome)


def esta_ligado(modo: Modo) -> bool:
    return _ligado is not None and _ligado.nome == modo.nome


def atualizar_ligado(modo: Modo):
    """O modo mudou no arquivo: o que está ligado muda junto"""
    global _ligado
    if esta_ligado(modo):
        _ligado = modo


def anotar_playlist(modo: Modo, playlist: str):
    modos_service.guardar(modo, "playlist", playlist)
    modo.playlist = playlist
    atualizar_ligado(modo)


def _guardar_playlist(modo: Modo, nome: str) -> dict:
    """Só guarda o que o Spotify achou, para o modo não ficar com um nome que não toca"""
    if esta_ligado(modo):
        resultado = controlar_spotify(*(["liked"] if nome == "curtidas" else ["my_playlist", nome]))
    elif nome == "curtidas":
        resultado = {"sucesso": True, "mensagem": "suas músicas curtidas"}
    else:
        resultado = controlar_spotify("find_my_playlist", nome)
    mensagem = resultado["mensagem"].rstrip(".")
    if not resultado["sucesso"]:
        return dizer(f"{mensagem}. Não mudei o modo {modo.nome}. Se for um mix, coloque ele "
                     f"para tocar no aplicativo e diga: usa essa playlist no modo {modo.nome}.")
    anotar_playlist(modo, nome)
    if esta_ligado(modo):
        return dizer(f"{mensagem}. Guardei para as próximas vezes no modo {modo.nome}.")
    return dizer(f"Pronto, o modo {modo.nome} agora toca {mensagem}.")


def _guardar_a_que_toca(modo: Modo) -> dict:
    resultado = controlar_spotify("current_playlist")
    if not resultado["sucesso"]:
        return dizer(resultado["mensagem"])
    anotar_playlist(modo, resultado["mensagem"])
    return dizer(f"Pronto, guardei a playlist que está tocando para o modo {modo.nome}.")


def limpar(texto: str) -> str:
    return " ".join(re.sub(r"[.,!?]+(?=\s|$)", " ", texto.lower()).split())


def trocar_musica(pedido: str) -> dict | None:
    """Troca a playlist de um modo, ou devolve None se a frase não pede isso"""
    try:
        return _trocar_musica(limpar(pedido))
    except ErroModos as e:
        return dizer(str(e))


def usar_modo(comando, texto):
    """Liga, encerra, lista ou edita os modos, e troca a música deles"""
    fala = limpar(texto)
    try:
        # A troca pode não citar o modo ("em vez dessas"); o resto sempre cita
        if re.search(r"\bmodo\b", fala) or _RE_EM_VEZ.search(fala) or _ligado:
            trocada = trocar_musica(fala)
            if trocada:
                return trocada
        return _atender(fala) if re.search(r"\bmodos?\b", fala) else None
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
        return dizer(f"Você tem: {juntar(nomes)}. Para mudar, diga editar os modos.")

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
    # "modo estudo por 30 minutos"
    duracao, nome = extrair_duracao(ligar["nome"], exigir_prefixo=False)
    if duracao:
        nome = re.sub(r"(?: (?:por|de|durante|com|timer))+$", "", nome)
    modo = _achar(modos, nome)
    if modo:
        return _ligar(modo, duracao)
    conferir_materia(fala, modos)
    # Sem um verbo, pode ser outro assunto ("modo de preparo do bolo")
    if ligar["verbo"] and nome not in _DO_SISTEMA and len(nome.split()) <= 3:
        nomes = juntar([m.nome for m in modos])
        return dizer(f"Não tenho o modo {nome}." + (f" Você tem: {nomes}." if nomes else ""))
    return None
