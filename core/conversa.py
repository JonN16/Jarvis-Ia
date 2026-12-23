"""
Ajuda a conversa a parecer uma conversa: separa um comando de uma frase que só cita
uma palavra dele, percebe quando a IA ensina uma frase em vez de agir e escreve as
perguntas de confirmação.
"""

import re


def limpar(fala: str) -> str:
    return " ".join(re.sub(r"[^\w\s%]", " ", fala.lower()).split())


# ------------------------------------------------------------------
# Comando ou conversa?
# ------------------------------------------------------------------
_ENFEITE = (r"(?:(?:jarvis|ei|oi|olá|e|então|agora|ah|olha|cara|mas|ok|tá|bom|beleza|calma|por favor|também"
            r"|você|vc|pode|poderia|consegue|eu|quero|queria|preciso|que|me|aí|só) )*")
_RE_ENFEITE = re.compile(_ENFEITE)

# Perguntas e desabafos que podem citar "Discord", "volume" ou "dormir" sem pedir nada
_RE_CONVERSA = re.compile(
    r"(?:(?:jarvis|ei|oi|e|então|ah|olha|cara|mas|me (?:diz|fala)|você sabe) )*(?:"
    r"(?:o )?que (?:é|são|significa|quer dizer|você acha|acontece)\b(?! que (?:está|tá))"
    r"|quem (?:é|foi|são|criou|inventou|fez)\b|por ?que\b|quanto (?:custa|é|vale|ganha)\b"
    r"|como (?:funciona|que|é que|eu|se|faz|faço|posso|a gente|você|seria|é)\b"
    r"|que dia (?:é|foi|vai ser) (?!hoje|amanhã)\w|que horas (?:é|começa|abre|fecha|vai)\b"
    r"|qual(?: é| foi)? (?:o |a )?(?:melhor|pior|maior|menor|diferença|sua|teu|tua|seu)\b"
    r"|me (?:explica|explique|ensina|ensine|ajuda|ajude|conta|conte)\b|explica|explique"
    r"|você (?:acha|gosta|conhece|já|prefere|lembra quando)\b|será que\b|imagina\b|e se\b"
    r"|(?:eu )?(?:acho|achei|vou|estou|tô|to|estava|tava|fui|fiquei|tenho|ando|odeio|adoro|amo|gosto|não)\b"
    r"|(?:hoje|ontem|amanhã) (?:eu|foi|vou|tenho|tive|a|o)\b)")
_RE_COMECO_DE_PEDIDO = re.compile(
    rf"{_ENFEITE}(?:abr|fech|encerr|toc|toqu|paus|retom|continu|pul|avan[çc]|volt|minimiz|maximiz|restaur|pesquis"
    r"|busc|procur|googl|aument|diminu|baix|abaix|sob|sub|mut|coloc|coloqu|bot|põe|pôr|deix|desc|tir|faz|faç|captur"
    r"|fotograf|deslig|lig|reinici|suspend|hibern|bloque|trav|cancel|altern|troc|troqu|mud|mostr|list|vej|ver|verific"
    r"|for[çc]|mat|inici|execut|cri|entr|acess|adicion|volume|brilho|status|próxim|música|spotify|obsidian|print|dar)")
_MAXIMO_PALAVRAS = 12


def parece_conversa(fala: str) -> bool:
    """
    True quando procurar palavras soltas na frase erraria: "acho que vou dormir mais
    cedo" não é para suspender o computador. Quem entende essas frases é a IA.
    """
    texto = limpar(fala)
    if _RE_CONVERSA.match(texto):
        return True
    palavras = len(_RE_ENFEITE.sub("", texto, count=1).split())
    if palavras > _MAXIMO_PALAVRAS:
        return True
    return palavras > 6 and not _RE_COMECO_DE_PEDIDO.match(texto)


_RE_OUTRO_PEDIDO = re.compile(
    r"\S (?:e|e depois|depois) (?:(?:já|também|aí|depois|me) )*(?:abr(?:e|a|ir)|fech(?:a|e|ar)|toc(?:a|ar)|toque"
    r"|coloc(?:a|ar)|coloque|bot(?:a|ar)|põe|lig(?:a|ar|ue)|deslig(?:a|ar|ue)|paus(?:a|ar|e)|pul(?:a|ar|e)"
    r"|aument(?:a|ar|e)|diminu(?:i|ir|a)|a?baix(?:a|ar|e)|minimiz(?:a|ar|e)|maximiz(?:a|ar|e)|pesquis(?:a|ar|e)"
    r"|tir(?:a|ar|e)|inici(?:a|ar|e)|reinici(?:a|ar|e)|troc(?:a|ar)|troque|lembr(?:a|ar|e)|avis(?:a|ar|e)"
    r"|acord(?:a|ar|e)|bloque(?:ia|ar|ie)|suspend(?:e|er|a)|mand(?:a|ar|e)|diz|fala)\b")


def varios_pedidos(fala: str) -> bool:
    """"Pausa a música e abre o Discord": um comando rápido faria só uma parte"""
    # "Abre o Spotify e toca X" é um pedido só
    texto = re.sub(r"\bspotify e (?=toc|toqu|coloc|bot|põe)", "spotify ", limpar(fala))
    return _RE_OUTRO_PEDIDO.search(texto) is not None


_RE_LIGA_UM_MODO = re.compile(rf"{_ENFEITE}(?:lig|ativ|inici|entr|sai|desativ)\w* (?:(?:o|no|do|em) )?modo\b")


def comeca_ligando_um_modo(fala: str) -> bool:
    """"Liga o modo jogo e bota uma música" não é para mudar o que o modo faz"""
    return _RE_LIGA_UM_MODO.match(limpar(fala)) is not None


# "Qual que é o nome dessa música", "que música é essa", "quem canta essa", "o que tá tocando"
_TOCANDO = r"(?:(?:que )?(?:é que )?(?:está|esta|tá|ta) )?tocando"
_RE_O_QUE_TOCA = re.compile(
    r"(?:(?:jarvis|ei|e|então|me diz|me fala|você sabe|sabe) )*"
    r"(?:(?:qual|quais)(?: que)?(?: é| era| foi)?(?: o)? nome (?:dess[ae]|dest[ae]|d[ae]) (?:m[úu]sica|som)"
    rf"(?P<qual> {_TOCANDO})?"
    rf"|que (?:m[úu]sica|som) (?:(?:que )?(?:é|era) ess[ae]|{_TOCANDO})(?: {_TOCANDO})?"
    rf"|qual(?: que)?(?: é| era)? (?:ess[ae]|[ao]) (?:m[úu]sica|som)(?: {_TOCANDO})?"
    r"|(?:quem|de quem)(?: que)? (?:é|canta|tá cantando|está cantando) ess[ae](?: m[úu]sica)?"
    rf"|(?:o )?que {_TOCANDO})"
    r"(?: (?:no spotify|agora|aí|então|jarvis|por favor))*")


def pergunta_o_que_toca(fala: str) -> bool:
    achado = _RE_O_QUE_TOCA.fullmatch(limpar(fala))
    # "Qual o nome da música" sozinho pode ser de um filme; "dessa", não
    return bool(achado) and not (re.search(r"\bnome d[ae] ", achado[0]) and not achado["qual"])


# ------------------------------------------------------------------
# A IA ensinou uma frase em vez de agir
# ------------------------------------------------------------------
_RE_ENSINA = re.compile(
    r"\b(?:diga|dizer|dizendo|fale|falar|falando|use|usar|tente|peça|pedir|comando)\b[^.?!]{0,25}[\"'“‘«]"
    r"|\b(?:para|pra|se)\b[^.?!]*, (?:é só |basta |você pode )?(?:diga|dizer|me diga|fale|falar|peça|pedir)\b"
    r"|\b(?:basta|é só) (?:me )?(?:dizer|falar|pedir)\b", re.IGNORECASE)
_RE_QUER_APRENDER = re.compile(
    r"\bcomo\b|\bcomandos?\b|\bfrases?\b|\bexemplos?\b|\bo que (?:mais )?(?:é que )?(?:você|vc|dá|eu (?:posso|devo))\b"
    r"|\bingl[êe]s\b|\btradu\w+")


def ensina_frase(resposta: str, fala: str) -> bool:
    """"Para isso, diga 'próxima música'", quando a pessoa não perguntou como pedir"""
    return bool(_RE_ENSINA.search(resposta)) and not _RE_QUER_APRENDER.search(fala.lower())


# ------------------------------------------------------------------
# Confirmação
# ------------------------------------------------------------------
_COMPUTADOR = r"(?:(?:o|a|meu) )*(?:computador|pc|notebook|sistema|windows)"
_RE_FECHAR = re.compile(
    rf"{_ENFEITE}(?:fech|encerr)\w* (?P<artigo>(?:o|a|os|as) )?(?P<nome>[\w%]+(?: [\w%]+){{0,3}}?)"
    r"(?: (?:por favor|agora|aí|(?:para|pra) mim))*")
_RE_ENERGIA = re.compile(
    rf"{_ENFEITE}(?:(?P<desligar>deslig\w+) {_COMPUTADOR}|(?P<reiniciar>reinici\w+) {_COMPUTADOR}"
    rf"|(?P<suspender>(?:suspend\w+|hibern\w+)(?: {_COMPUTADOR})?|(?:ativar )?modo sleep"
    rf"|(?:(?:coloca\w*|bota\w*|põe) )?{_COMPUTADOR} (?:para|pra) dormir))"
    r"(?P<resto>(?: (?:em|daqui a) \d+(?: \w+)?)?)(?: (?:por favor|agora|aí|(?:para|pra) mim))*")


def perguntar_se_faz(pedido: str) -> str | None:
    """"Posso fechar o chrome?", ou None se o pedido não é simples assim"""
    texto = limpar(pedido)
    energia = _RE_ENERGIA.fullmatch(texto)
    if energia:
        verbo = next(v for v in ("desligar", "reiniciar", "suspender") if energia[v])
        return f"Posso {verbo} o computador{energia['resto']}?"
    if re.fullmatch(rf"{_ENFEITE}encerr\w*(?: (?:o )?jarvis)?", texto):
        return "Quer que eu me desligue?"
    fechar = _RE_FECHAR.fullmatch(texto)
    if fechar and not re.search(r"\b(?:e|que|porque|para|pra|se)\b", fechar["nome"]):
        if fechar["nome"] in ("janela", "app", "aplicativo", "programa"):
            return "Posso fechar a janela que está na frente?"
        return f"Posso fechar {fechar['artigo'] or ''}{fechar['nome']}?"
    return None


# "Sim, pode fechar o chrome", "isso, reinicia". "Pode deixar" quer dizer o contrário
_RE_SIM_COM_VERBO = re.compile(
    r"(?:(?:sim|pode|claro|isso|quero|ok|beleza|por favor) )+(?:sim|fechar?|deslig(?:ar?|ue)|reinici(?:ar?|e)"
    r"|suspender?|encerrar?|mandar?|enviar?|fazer|faz|ir|vai)(?: (?:o|a|ele|ela|isso|sim|tudo|agora|por favor|\w+)){0,2}")
_RE_NAO_SOLTO = re.compile(
    r"(?:(?:ah|agora|ainda|melhor|por enquanto|jarvis) )*(?:não|nao)"
    r"(?: (?:precisa|agora|ainda|obrigad[oa]|valeu|por favor|deixa|quero|jarvis|aberto|assim))*"
    r"|(?:(?:não|nao|pode|melhor|ah) )*deix(?:a|e|ar)(?: (?:aberto|aberta|ligado|assim|quieto|como está|(?:para|pra) depois))?"
    r"|(?:melhor|acho que) (?:não|nao)|depois")


def confirmou(fala: str) -> bool:
    texto = limpar(fala)
    return _RE_SIM_COM_VERBO.fullmatch(texto) is not None and not re.search(r"\b(?:não|nao|mas|deixa\w*)\b", texto)


def recusou(fala: str) -> bool:
    return _RE_NAO_SOLTO.fullmatch(limpar(fala)) is not None


# ------------------------------------------------------------------
# "Mais um pouco", depois de mexer no volume ou no brilho
# ------------------------------------------------------------------
_POUCO = r"(?: (?:um|só|bem|muito|mais|pouco|pouquinho|tiquinho|ainda|aí|por favor))*"
_RE_AJUSTE = re.compile(
    r"(?:(?:e|ainda|só|um pouco|um pouquinho|agora|jarvis) )*"
    rf"(?:(?P<sobe>aument\w+|sob[ea]|mais alto)|(?P<desce>diminu\w+|a?baix\w+|desce|mais baixo|menos)|(?P<igual>mais)){_POUCO}")
_RE_DESCEU = re.compile(r"\b(?:diminu\w+|a?baix\w+|desc\w+|menos)\b")
_PASSO_SPOTIFY = 15


def completar_ajuste(fala: str, anterior: str) -> str | None:
    """O comando inteiro de um "mais um pouco": "aumentar volume", se o anterior mexeu no volume"""
    ajuste = _RE_AJUSTE.fullmatch(limpar(fala))
    anterior = limpar(anterior)
    alvo = re.search(r"\b(?:volume|brilho)\b", anterior)
    if not ajuste or not alvo:
        return None
    desce = bool(ajuste["desce"] or (ajuste["igual"] and _RE_DESCEU.search(anterior)))
    if "spotify" in anterior:
        # O Spotify só aceita o nível exato
        nivel = re.search(r"\d+", anterior)
        if not nivel:
            return None
        novo = int(nivel[0]) + (-_PASSO_SPOTIFY if desce else _PASSO_SPOTIFY)
        return f"volume do spotify em {max(0, min(100, novo))}"
    return f"{'diminuir' if desce else 'aumentar'} {alvo[0]}"
