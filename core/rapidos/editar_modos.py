"""Mudar por voz o que um modo abre e o timer dele. A música fica em modos.py"""

import re
from datetime import timedelta

from core.comandos import corrigir_nome_app
from core.datas import extrair_duracao
from core.lembretes import dizer_duracao
from core.rapidos import modos
from core.rapidos.modos import INICIO, juntar, limpar, simplificar, tirar_modo
from core.rapidos.respostas import PARA_A_IA, dizer
from core.rapidos.web import SITES_CONHECIDOS
from services import modos_service
from services.app_finder import existe_app
from services.pastas_service import achar_pasta
from services.modos_service import ErroModos, Modo

_COLOCAR = (r"(?:colocar?|coloque|adicionar?|adicione|incluir?|inclua|acrescentar?|acrescente|botar?|bote"
            r"|pôr|põe|ponha)")
# Sem "cancelar" e "desligar", que são para o timer que está contando agora
_TIRAR = r"(?:tirar?|tire|remover?|remova|excluir?|exclua|apagar?|apague|retirar?|retire)"
_TROCAR = r"(?:trocar?|troque|substituir?|substitua|mudar?|mude)"
_ABRIR = r"(?:abrir|abre|abra|abrindo)"
_COMECO = rf"(?:(?:e|então|agora|também) )*{INICIO}(?:que (?:você )?)?"

_RE_QUANDO = re.compile(r"\b(?:quando|sempre que|toda vez|assim que|toda hora que)\b")
# "Me lembra de abrir o Discord no modo jogo às 8" é um lembrete
_RE_LEMBRETE = re.compile(r"\bme (?:lembr|avis|acord|despert)|\b(?:lembretes?|alarmes?)\b")
# "Liga o modo estudo e abre o Discord" são dois pedidos para agora
_RE_LIGAR_E_ABRIR = re.compile(rf"(?:\S+ ){{0,3}}e (?:(?:já|me|também) )*{_ABRIR}\b.*")

_RE_ABRIR = re.compile(rf"(?:.*\b)?{_ABRIR} (?P<nomes>.+)")
_RE_NAO_ABRIR = re.compile(rf"\bnão (?:(?:quero|precisa|é|para|pra|que|você|mais) )*{_ABRIR}\b")
_RE_COLOCAR = re.compile(rf"{_COMECO}{_COLOCAR} (?P<nomes>.+)")
_RE_TIRAR = re.compile(rf"{_COMECO}{_TIRAR} (?P<nomes>.+)")
_RE_TROCAR = re.compile(rf"{_COMECO}{_TROCAR} (?P<velhos>.+?) (?:por|pel[ao]) (?P<nomes>.+)")

_TIMER = r"(?:(?:o|a|um|uma) )?(?:timer|temporizador|tempo|duração)\b"
_RE_TIMER = re.compile(
    rf"(?:.*\b)?(?:(?:{_COLOCAR}|{_TROCAR}|deixar?|deixe|aumentar?|aumente|diminuir?|diminua|ligar?|ligue"
    rf"|iniciar?|inicie|quero) {_TIMER}|(?:dure|durar?)\b).*")
_RE_SOMA_TIMER = re.compile(r"\b(?:aument|diminu)\w+\b.* em \w+|\bmais \w+ (?:minuto|hora)")

# Restos que mostram que o pedido tem mais do que nomes de programas
_RE_OUTRO_PEDIDO = re.compile(
    r"\b(?:playlists?|m[úu]sicas?|curtidas|mix|timer|volume|brilho|toc(?:a|ar|que)|lig(?:a|ar|ue)|fech(?:a|ar|e)"
    r"|coloc(?:a|ar|que)|paus(?:a|ar|e)|modos?|quando)\b|\d")
_RE_ANTES = re.compile(r"^(?:(?:o|a|os|as|um|uma|meu|minha|do|da|de|aplicativo|app|programa|site|página|só|também|mais) )+")
_RE_DEPOIS = re.compile(
    r"(?: (?:e )?(?:diretamente|direto|também|automaticamente|sozinho|logo|já|junto|sempre|mais|por favor|agora|aí"
    r"|jarvis|(?:pra|para) mim))+$")
_RE_ENDERECO = re.compile(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?")


def _separar(texto: str) -> list[str]:
    """Os nomes em "o claude, o discord e o site do youtube". Vazia se não parecem nomes"""
    texto = _RE_DEPOIS.sub("", f" {texto}").strip().replace(" ponto ", ".")
    if _RE_OUTRO_PEDIDO.search(texto):
        return []
    nomes = []
    for parte in re.split(r",\s*| e ", texto):
        eh_site = re.search(r"\b(?:site|página)\b", parte)
        nome = _RE_DEPOIS.sub("", _RE_ANTES.sub("", parte.strip() + " ")).strip()
        if not nome or len(nome.split()) > 4 or re.match(r"(?:no|na|em|para|pra|isso|que|ele|ela)\b", nome):
            return []
        nomes.append(f"site {nome}" if eh_site else corrigir_nome_app(nome))
    return nomes


def _endereco(nome: str) -> str | None:
    if _RE_ENDERECO.fullmatch(nome):
        return nome
    url = SITES_CONHECIDOS.get(simplificar(nome)) or SITES_CONHECIDOS.get(simplificar(nome).replace(" ", ""))
    return url and url.removeprefix("https://").removeprefix("www.")


def _igual(guardado: str, nome: str) -> bool:
    """Se "claude" ou "https://www.youtube.com" é o que a pessoa chamou de "Claude" ou "youtube\""""
    guardado, nome = simplificar(corrigir_nome_app(guardado)), simplificar(nome.removeprefix("site "))
    dominio = re.sub(r"^(?:https?://)?(?:www\.)?", "", guardado).rstrip("/")
    return nome in (guardado, dominio) or ("." in dominio and nome.replace(" ", "") in dominio.split("/")[0].split("."))


def _tirar(modo: Modo, nomes: list[str]) -> list[str]:
    """Tira do modo e devolve os que ele não tinha"""
    faltaram = [n for n in nomes if not any(_igual(g, n) for g in modo.abrir + modo.sites)]
    modo.abrir = [g for g in modo.abrir if not any(_igual(g, n) for n in nomes)]
    modo.sites = [g for g in modo.sites if not any(_igual(g, n) for n in nomes)]
    return faltaram


def _colocar(modo: Modo, nomes: list[str]) -> list[str]:
    """Põe no modo só o que existe e devolve os que não achou"""
    faltaram = []
    for nome in nomes:
        so_nome = nome.removeprefix("site ")
        endereco = _endereco(so_nome)
        # Um programa vale mais que um site de mesmo nome, menos quando a pessoa diz "site"
        if nome == so_nome and existe_app(nome):
            if not any(_igual(g, nome) for g in modo.abrir):
                modo.abrir.append(nome.lower())
        elif endereco:
            if not any(_igual(g, endereco) for g in modo.sites):
                modo.sites.append(endereco)
        else:
            faltaram.append(so_nome)
    return faltaram


def _mudar_programas(modo: Modo, colocar: list[str], tirar: list[str]) -> dict:
    antes = (list(modo.abrir), list(modo.sites))
    nao_achados = _colocar(modo, colocar)
    # Numa troca, só tira o velho se o novo existe
    nao_tinha = [] if colocar and nao_achados else _tirar(modo, tirar)

    partes = []
    if (modo.abrir, modo.sites) != antes:
        if modo.abrir != antes[0]:
            modos_service.guardar(modo, "abrir", ", ".join(modo.abrir))
        if modo.sites != antes[1]:
            modos_service.guardar(modo, "sites", ", ".join(modo.sites))
        modos.atualizar_ligado(modo)
        tudo = juntar(modo.abrir + modo.sites)
        partes.append(f"Pronto, o modo {modo.nome} agora abre {tudo}." if tudo
                      else f"Pronto, o modo {modo.nome} não abre mais nenhum programa.")
    elif not nao_achados and not nao_tinha:
        partes.append(f"O modo {modo.nome} já abre {juntar(modo.abrir + modo.sites)}.")
    if nao_achados:
        partes.append(f"Não encontrei {juntar(nao_achados)} no computador. "
                      "Se for um site, diga o endereço, como youtube ponto com.")
    if nao_tinha:
        partes.append(f"O modo {modo.nome} não abria {juntar([n.removeprefix('site ') for n in nao_tinha])}.")
    return dizer(" ".join(partes))


def _mudar_timer(modo: Modo, duracao: timedelta | None) -> dict:
    modos_service.guardar(modo, "timer", dizer_duracao(duracao) if duracao else "")
    modo.timer, modo.timer_invalido = duracao, ""
    if not duracao:
        frase = f"Pronto, o modo {modo.nome} não liga mais o timer."
    else:
        frase = f"Pronto, o timer do modo {modo.nome} agora é de {dizer_duracao(duracao)}."
    # O que já está contando não muda
    if modos.esta_ligado(modo):
        frase += " Vale a partir da próxima vez que você ligar."
    modos.atualizar_ligado(modo)
    return dizer(frase)


# "A pasta do modo X é estudos de C", "abre o vscode na pasta estudos de C no modo X"
_RE_PASTA = re.compile(
    r"(?:.*\b)?pasta (?:(?:é|fica|vai ser|para|pra|por|chamada|agora|a|o|do|da|de|dos|das|em|no|na) )*(?P<nome>.+)")


def _mudar_pasta(modo: Modo, nome: str, no_vscode: bool) -> dict:
    pasta = achar_pasta(nome)
    if not pasta:
        return dizer(f"Não encontrei a pasta {nome} no computador. Você também pode dizer editar os modos e "
                     f"colar o caminho na linha pasta do modo {modo.nome}.")
    modos_service.guardar(modo, "pasta", str(pasta))
    modo.pasta = str(pasta)
    if no_vscode and not any(modos.eh_vscode(n) for n in modo.abrir):
        modo.abrir.append("vscode")
        modos_service.guardar(modo, "abrir", ", ".join(modo.abrir))
    modos.atualizar_ligado(modo)
    onde = " no VS Code" if any(modos.eh_vscode(n) for n in modo.abrir) else ""
    # Diz também a pasta de fora, para a pessoa perceber se é a errada
    return dizer(f"Pronto, o modo {modo.nome} agora abre a pasta {pasta.name}{onde}. Ela fica em {pasta.parent.name}.")


_RE_CRIAR = re.compile(
    rf"{_COMECO}(?:criar?|crie|adicionar?|adicione|fazer|faz|faça) (?:(?:um|uma|o|outro|novo) )*modo (?:(?:novo|chamado|de|do|da|para|pra) )*"
    r"(?P<nome>.+?)(?:,? (?:que|e|para|pra|com|onde|abrindo) (?P<faz>.+))?")
# Matérias: fazem o mesmo que o modo estudo até a pessoa mudar
_RE_ESTUDO = re.compile(r"(?:estudo|estudar|estudos)(?: de| do| da)? (?P<materia>.+)")
_RE_MATERIA = re.compile(r"\b(?:ingles|calculo|ga|geometria|algebra|fisica|quimica|estatistica|programacao em|estrutura)\b")


def _criar(fala: str) -> dict | None:
    pedido = _RE_CRIAR.fullmatch(_RE_DEPOIS.sub("", fala))
    if not pedido or pedido["nome"] == "novo" or not re.sub(r"\W", "", pedido["nome"]) or len(pedido["nome"].split()) > 6:
        return None
    nome = re.sub(r"[\[\],=;#]", "", pedido["nome"]).strip()
    lista = modos_service.carregar()
    estudo = next((m for m in lista if "estudo" in m.nomes), None)
    de_estudo = _RE_ESTUDO.fullmatch(nome)
    materia = de_estudo["materia"] if de_estudo else nome
    if any(simplificar(n) in (simplificar(nome), simplificar(materia)) for m in lista for n in m.nomes):
        return dizer(f"Você já tem o modo {materia}. Para mudar, diga, por exemplo, coloca o site youtube no modo {materia}.")

    if estudo and (de_estudo or _RE_MATERIA.search(simplificar(nome))):
        modos_service.criar([materia, f"estudo de {materia}", f"estudar {materia}"], como=estudo.nome)
        frase = f"Criei o modo {materia}. Por enquanto, ele faz o mesmo que o modo {estudo.nome}."
    else:
        materia = nome
        modos_service.criar([nome])
        frase = f"Criei o modo {nome}, ainda vazio."
    if pedido["faz"]:
        mudanca = mudar_pela_ia(f"{pedido['faz']} no modo {materia}")
        return dizer(f"{frase} {mudanca['resposta']}")
    return dizer(f"{frase} Para mudar, diga, por exemplo, coloca o site youtube no modo {materia}.")


def _ler(resto: str):
    """
    O que mudar, como função que recebe o modo, ou None. resto é a fala sem o
    nome do modo: "quando eu pedir você abre o claude", "tira o discord".
    """
    tirar = _RE_TIRAR.fullmatch(resto)
    if tirar and re.fullmatch(_TIMER, tirar["nomes"]):
        return lambda modo: _mudar_timer(modo, None)
    if tirar and re.fullmatch(r"(?:a |as )?(?:playlist|m[úu]sicas?)", tirar["nomes"]):
        return _tirar_musica
    if _RE_TIMER.fullmatch(resto):
        if _RE_SOMA_TIMER.search(resto):
            return lambda modo: dizer("Diga o tempo total, por exemplo, "
                                      f"muda o timer do modo {modo.nome} para 30 minutos.")
        duracao, sobra = extrair_duracao(resto, exigir_prefixo=False)
        # Com mais coisas no pedido, a IA separa as partes
        if duracao and not re.search(rf"\b{_ABRIR}\b|\bplaylist\b|\bm[úu]sica", sobra):
            return lambda modo: _mudar_timer(modo, duracao)
        return None

    pasta = _RE_PASTA.fullmatch(resto)
    if pasta:
        nome = _RE_DEPOIS.sub("", pasta["nome"])
        return lambda modo: _mudar_pasta(modo, nome, bool(re.search(r"\bvs ?code\b|\bvisual studio\b", resto)))

    colocar, retirar = [], []
    trocar = _RE_TROCAR.fullmatch(resto)
    if tirar:
        retirar = _separar(tirar["nomes"])
    elif trocar:
        colocar, retirar = _separar(trocar["nomes"]), _separar(trocar["velhos"])
        if not (colocar and retirar):
            return None
    elif por := _RE_COLOCAR.fullmatch(resto):
        colocar = _separar(por["nomes"])
    elif abrir := _RE_ABRIR.fullmatch(resto):
        if not _RE_QUANDO.search(resto) and _RE_LIGAR_E_ABRIR.fullmatch(resto):
            return None
        nomes = _separar(abrir["nomes"])
        colocar, retirar = ([], nomes) if _RE_NAO_ABRIR.search(resto) else (nomes, [])
    if colocar or retirar:
        return lambda modo: _mudar_programas(modo, colocar, retirar)
    return None


def _tirar_musica(modo: Modo) -> dict:
    modos.anotar_playlist(modo, "")
    return dizer(f"Pronto, o modo {modo.nome} não toca mais música.")


def _mudar(fala: str) -> dict | None:
    if _RE_LEMBRETE.search(fala):
        return None
    criado = _criar(fala)
    if criado:
        return criado
    lista = modos_service.carregar()
    modo, no_ligado, resto = tirar_modo(f" {fala}", lista)
    if not modo and not no_ligado:
        return None
    mudanca = _ler(" ".join(resto.split()))
    if not mudanca:
        # "Quando eu pedir o modo estudo, fecha o Discord" não é para fechar agora
        return modos.trocar_musica(fala) or (PARA_A_IA if _RE_QUANDO.search(fala) else None)
    if not modo:
        modo = next((m for m in lista if modos.esta_ligado(m)), None)
        if not modo:
            return dizer("Nenhum modo está ligado. Diga o nome dele, por exemplo, abre o Claude no modo estudo.")
    modos.conferir_materia(fala, lista)
    return mudanca(modo)


def mudar_modo(comando, texto):
    """"Quando eu pedir o modo estudo, abre o Claude", "tira o Discord do modo jogo\""""
    fala = limpar(texto)
    if not re.search(r"\bmodo\b", fala):
        return None
    try:
        return _mudar(fala)
    except ErroModos as e:
        return dizer(str(e))


def mudar_pela_ia(pedidos: str) -> dict | None:
    """A IA separa as mudanças com ";" e as reescreve nos formatos daqui"""
    respostas = []
    for pedido in pedidos.split(";"):
        if pedido.strip():
            feito = mudar_modo(pedido, pedido) or modos.trocar_musica(pedido)
            if feito is PARA_A_IA:
                feito = None
            respostas.append(feito["resposta"] if feito else f"Não entendi esta parte: {pedido.strip()}.")
    return dizer(" ".join(respostas)) if respostas else None
