"""
Memória do último comando: o que foi pedido, o que o Jarvis respondeu e como
refazer. Fica só na memória do programa e não é enviada ao Gemini.
"""

import re
from dataclasses import dataclass


@dataclass
class Registro:
    comando: str
    # None enquanto o comando não termina, ou se ele parou no meio por um erro
    resposta: str | None = None
    # (contato, mensagem) quando o comando mandou uma mensagem no WhatsApp
    envio: tuple[str, str] | None = None
    pela_ia: bool = False


# ------------------------------------------------------------------
# Frases que falam do último comando. Só valem quando são a fala inteira:
# "abre o chrome de novo" e "o último comando do Mario" são outros pedidos.
# ------------------------------------------------------------------
_COISA = r"(?:comando|pedido|coisa|ação|ordem|tarefa)"
_PEDI = r"(?:eu )?(?:te |lhe )?(?:pedi|mandei|falei|disse|dei)"
_QUANDO = r"(?: (?:por último|antes|agora|agora há pouco|agora pouco|há pouco))?"
_ULTIMO = (
    rf"(?:(?:o|a|esse|essa|meu|minha) )?(?:(?:último|última|mesmo|mesma) {_COISA}"
    rf"|{_COISA} (?:anterior|passado|passada)|{_COISA} que {_PEDI})(?: que {_PEDI})?{_QUANDO}"
)
_ALVO = rf"(?:{_ULTIMO}|(?:o )?que {_PEDI}{_QUANDO}|(?:o|esse|meu) {_COISA})"
_DE_NOVO = r"(?:de novo|novamente|outra vez|mais uma vez)"
_VOCE = r"(?:(?:você|vc|ele|tu) )"
_FAZER = r"(?:fazer|faz|faça|executar|executa|execute|tentar|tenta|tente)"
_REFAZER = r"(?:refazer|refaz|refaça|repetir|repete|repita)"
_PODE = rf"(?:{_VOCE}?(?:pode|poderia|consegue) |(?:eu )?quero que {_VOCE}?|então )?"

_RE_ENFEITE_INICIO = re.compile(
    r"(?:(?:jarvis|ei|olha|mas|cara|então|ah|poxa|por favor) )+")
_RE_ENFEITE_FIM = re.compile(r"(?: (?:jarvis|por favor|pra mim|para mim|cara|aí))+$")

_RE_REFAZER = re.compile(
    rf"{_VOCE}?(?:ainda )?(?:não|nao) (?:fez|faz|executou|cumpriu|realizou|completou|terminou|obedeceu)"
    rf"(?: {_ALVO}| isso| nada)?(?: (?:direito|ainda))?(?: (?:e )?{_PODE}{_FAZER}(?: {_DE_NOVO})?)?"
    rf"|{_PODE}{_REFAZER}(?: {_ALVO}| isso)(?: {_DE_NOVO})?"
    rf"|{_PODE}(?:refazer|refaz|refaça)(?: {_DE_NOVO})?"
    rf"|{_PODE}{_FAZER}(?: {_ALVO}| isso)? {_DE_NOVO}"
    rf"|{_PODE}{_FAZER} {_ULTIMO}"
    rf"|{_PODE}{_FAZER} (?:o )?que {_PEDI}{_QUANDO}"
    rf"|{_DE_NOVO}"
)
# Reclamações que também aparecem numa conversa qualquer com a IA
_RE_NAO_DEU_CERTO = re.compile(
    rf"(?:{_VOCE}|isso |{_ULTIMO} )?(?:ainda )?(?:não|nao) "
    r"(?:funcionou|deu certo|adiantou|aconteceu(?: nada)?|abriu|fechou|tocou|enviou|mandou|mudou)"
    r"|nada aconteceu|deu errado"
)
_RE_PERGUNTA = re.compile(
    rf"(?:qual|quais) (?:foi|era|é) {_ULTIMO}"
    rf"|(?:o )?que (?:foi )?(?:que )?{_PEDI}{_QUANDO}"
    rf"|{_VOCE}?(?:se )?(?:lembra|sabe) (?:(?:d|qual foi )?{_ULTIMO}|(?:d?o )?que {_PEDI}{_QUANDO})"
    rf"|(?:o )?que (?:foi que )?{_VOCE}(?:acabou de )?(?:fez|fazer){_QUANDO}"
    rf"|{_VOCE}?(?:já )?(?:fez|executou) {_ALVO}"
    rf"|(?:{_ULTIMO} |isso )?(?:deu certo|funcionou)(?: {_ULTIMO})?"
)


def interpretar(fala: str) -> str | None:
    """
    "refazer", "ultimo_comando" (só contar qual foi), "nao_deu_certo" (só é
    sobre o último comando se ele não passou pela IA) ou None.
    """
    texto = " ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())
    texto = _RE_ENFEITE_FIM.sub("", _RE_ENFEITE_INICIO.sub("", texto, count=1))
    if _RE_REFAZER.fullmatch(texto):
        return "refazer"
    if _RE_PERGUNTA.fullmatch(texto):
        return "ultimo_comando"
    if _RE_NAO_DEU_CERTO.fullmatch(texto):
        return "nao_deu_certo"
    return None


# ------------------------------------------------------------------
# Confirmação: repetir isto pode mandar mensagem em dobro ou perder trabalho
# ------------------------------------------------------------------
_RE_ARRISCADO = re.compile(r"deslig|reinici|suspend|sleep|dormir|hibern|fech|encerr|matar|forç|forc")


def e_arriscado(comando: str) -> bool:
    return _RE_ARRISCADO.search(comando.lower()) is not None


_RE_SIM = re.compile(
    r"(?:(?:sim|pode|claro|isso|quero|ok|tá|beleza|confirmo|confirma|com certeza|manda|mande"
    r"|envia|envie|faz|faça|refaz|refaça|ser|mandar|enviar|fazer|refazer|bom|por favor|jarvis"
    r"|de novo|a mensagem)(?: |$))+"
)


def eh_sim(fala: str) -> bool:
    return _RE_SIM.fullmatch(" ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())) is not None


def descrever(registro: Registro | None) -> str:
    if registro is None:
        return "Você ainda não me pediu nada desde que fui ligado."
    if registro.resposta is None:
        return f"Você pediu: {registro.comando}. Deu um erro no meio e eu não terminei."
    return f"Você pediu: {registro.comando}. E eu respondi: {registro.resposta.rstrip('.')}."
