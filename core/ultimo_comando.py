"""
Memória dos últimos comandos: o que foi pedido, o que o Jarvis respondeu e como
refazer. Fica só na memória do programa e não é enviada ao Gemini.
"""

import re
import time
import unicodedata
from dataclasses import dataclass, field


@dataclass
class Registro:
    comando: str
    # None enquanto o comando não termina, ou se ele parou no meio por um erro
    resposta: str | None = None
    # (contato, mensagem) quando o comando mandou uma mensagem no WhatsApp
    envio: tuple[str, str] | None = None
    pela_ia: bool = False
    # Nome da música, quando o pedido foi para tocar uma
    musica: str | None = None
    # Nome da playlist, quando o pedido foi para tocar uma
    playlist: str | None = None
    # True quando ele voltou a uma música ou playlist pedida antes
    retomada: bool = False
    hora: float = field(default_factory=time.monotonic)

    def nome(self, tipo: str) -> str | None:
        """Nome do que tocou, se for do tipo "musica" ou "playlist\""""
        return self.playlist if tipo == "playlist" else self.musica


# ------------------------------------------------------------------
# Frases que falam do último comando. Só valem quando são a fala inteira:
# "abre o chrome de novo" e "o último comando do Mario" são outros pedidos.
# ------------------------------------------------------------------
_COISA = r"(?:comando|pedido|coisa|ação|ordem|tarefa)"
_PEDI = r"(?:eu )?(?:te |lhe )?(?:pedi|mandei|falei|disse|dei)"
_QUANDO = (
    r"(?: (?:por último|antes|agora|agora há pouco|agora pouco|há pouco|mais cedo"
    r"|(?:(?:há|a|faz) )?(?:um|algum) tempo(?: atrás)?|(?:há )?um tempinho(?: atrás)?))?"
)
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

_RE_LISTA = re.compile(
    rf"(?:quais|que) (?:foram |são )?(?:(?:os|meus) )?(?:últimos )?(?:comandos|pedidos)(?: (?:que )?{_PEDI})?{_QUANDO}"
    rf"|(?:o )?que (?:eu )?já {_PEDI}"
)

# ------------------------------------------------------------------
# Músicas pedidas antes, citadas sem o nome
# ------------------------------------------------------------------
_TOCAR = (r"(?:tocar|toca|toque|colocar|coloca|coloque|botar|bota|bote|pôr|põe|ponha|ouvir|escutar"
          r"|(?:voltar|volta|volte|retornar|retorna)(?: (?:a tocar|para|pra|à|a|na|no))?)")
_PEDI_TOCAR = (rf"{_PEDI}(?: (?:para|pra)(?: você)? (?:tocar|colocar|botar|pôr))?"
               rf"(?: (?:no|do) spotify)?{_QUANDO}")
_MUSICA_PEDIDA = (rf"(?:(?:a|à|aquela|essa|minha) )?(?:última )?(?:(?:música|musica|canção)(?: anterior)?|aquela|a)"
                  rf" que {_PEDI_TOCAR}")
_NO_SPOTIFY = r"(?: (?:no|do) spotify)?"

_RE_MUSICA_PEDIDA = re.compile(
    rf"{_PODE}(?:(?:eu )?(?:quero|queria) )?(?:{_TOCAR}|{_REFAZER})?(?: de novo)? ?{_MUSICA_PEDIDA}{_NO_SPOTIFY}(?: {_DE_NOVO})?")
# "volta para a playlist mix amor"
_VOLTA_PARA_PLAYLIST_NOME = (rf"{_PODE}(?:voltar|volta|volte|retornar|retorna) (?:(?:para|pra|à|a) )*(?:minha )?"
                             r"playlist (?!anterior\b|passada\b|que\b|de antes\b)(?P<nome>.+?)(?: (?:no|do) spotify)?")
# O pedido de playlist costuma vir no meio de uma reclamação comprida ("eu falei para
# você voltar para playlist anterior que tinha colocado"), então vale em qualquer
# ponto da fala, desde que haja um verbo de tocar e uma referência ao passado
_RE_PLAYLIST_PEDIDA = re.compile(
    rf"(?!(?:qual|quais|que|lembr\w*|anot\w*|guard\w*|não (?:foi|era|é))\b)"
    rf"(?:.*\b{_TOCAR}\b.*\b)?(?:(?:a|à|aquela|minha) )?(?:última )?playlist "
    rf"(?:anterior|passada|de antes|que (?:(?:eu|você|vc|a gente) )?(?:(?:já|te|lhe|tinha|havia|estava|tava|foi) )*"
    rf"(?:pedi|pediu|pedido|mandei|falei|coloquei|colocou|coloca|colocado|colocada|botou|tocou|tocava|tocando))\b.*"
    rf"|{_VOLTA_PARA_PLAYLIST_NOME}"
)
_RE_LISTA_MUSICAS = re.compile(
    rf"(?:quais|que) (?:foram |são )?(?:as )?(?:últimas )?(?:músicas|playlists) (?:que )?{_PEDI_TOCAR}"
    rf"|qual (?:foi |era |é )?(?:a )?(?:última )?(?:música|playlist) (?:que )?{_PEDI_TOCAR}")

# Saiu errado: repetir a mesma coisa daria no mesmo erro
_RE_MUSICA_ERRADA = re.compile(
    rf"(?:não|nao) (?:foi|era|é) (?:(?:essa|esta|a) (?:música|musica|canção|playlist)|essa|esta)(?: (?:aí|não))?(?: que {_PEDI_TOCAR})?"
    rf"|(?:essa|esta)(?: (?:música|musica|playlist))? (?:não|nao) (?:foi|era|é) (?:{_MUSICA_PEDIDA}|a playlist que {_PEDI_TOCAR}|a música certa|a certa)"
    rf"|(?:{_VOCE}?(?:tocou|colocou|botou) )?(?:(?:a|essa) )?(?:música|musica|playlist)(?: (?:está|tá))? errada"
)
_RE_PEDIDO_ERRADO = re.compile(
    rf"(?:não|nao) (?:foi|era|é) (?:(?:isso|esse|o)(?: {_COISA})?)(?: (?:aí|não))?(?: que {_PEDI}{_QUANDO})?"
    rf"|{_VOCE}?(?:(?:fez|entendeu|abriu) )(?:tudo )?errado"
    rf"|(?:isso )?(?:está|tá) errado"
)

_INTENCOES = [
    (_RE_REFAZER, "refazer"),
    (_RE_LISTA_MUSICAS, "musicas_pedidas"),
    (_RE_LISTA, "ultimos_comandos"),
    (_RE_PERGUNTA, "ultimo_comando"),
    (_RE_MUSICA_ERRADA, "musica_errada"),
    (_RE_PEDIDO_ERRADO, "pedido_errado"),
    (_RE_MUSICA_PEDIDA, "musica_pedida"),
    (_RE_PLAYLIST_PEDIDA, "musica_pedida"),
    (_RE_NAO_DEU_CERTO, "nao_deu_certo"),
]
# Falam de pedidos anteriores em vez de serem um pedido novo
SOBRE_ANTERIORES = tuple(nome for _, nome in _INTENCOES if nome != "nao_deu_certo")
# Também aparecem numa conversa com a IA; se ela respondeu o pedido anterior, vão para ela
DEPENDEM_DO_ANTERIOR = ("musica_errada", "pedido_errado", "nao_deu_certo")


def interpretar(fala: str) -> str | None:
    """
    Diz se a fala inteira é sobre um pedido anterior, e o que ela quer:
    um dos nomes de _INTENCOES, ou None se for um pedido novo.
    """
    texto = " ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())
    texto = _RE_ENFEITE_FIM.sub("", _RE_ENFEITE_INICIO.sub("", texto, count=1))
    return next((nome for padrao, nome in _INTENCOES if padrao.fullmatch(texto)), None)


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


def listar(registros, tipo: str | None = None) -> str:
    """Conta os últimos pedidos, ou só as músicas ou playlists, do mais recente ao mais antigo"""
    pedidos = [r.nome(tipo) if tipo else r.comando for r in reversed(registros)]
    pedidos = [p for p in dict.fromkeys(pedidos) if p][:5]
    if not pedidos:
        return "Você ainda não pediu nada disso desde que fui ligado."
    if tipo:
        o_que = "playlists" if tipo == "playlist" else "músicas"
        return f"As {o_que} que você pediu, da mais recente para a mais antiga: {'; '.join(pedidos)}."
    return f"Seus últimos pedidos, do mais recente para o mais antigo: {'; '.join(pedidos)}."


def _normalizar(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", sem_acento).split())


def tipo_citado(fala: str) -> str | None:
    """
    "playlist", "musica" ou None. Vale a última citada: em "não falei para voltar
    a música, falei para voltar a playlist", o pedido vem depois da reclamação.
    """
    citados = re.findall(r"\b(playlist|m[úu]sica)s?\b", fala.lower())
    if not citados:
        return None
    return "playlist" if citados[-1] == "playlist" else "musica"


def achar_tocado(registros, fala: str) -> Registro | None:
    """
    A música ou playlist a que a fala quer voltar: a citada pelo nome ou, sem
    nome, a mais recente, pulando as que ele acabou de tentar.
    """
    tocados = [r for r in reversed(registros) if r.musica or r.playlist]
    if not tocados:
        return None
    dita = f" {_normalizar(fala)} "
    tipo = tipo_citado(fala)
    for r in tocados:
        # Na dúvida entre uma música e uma playlist de mesmo nome, vale a mais recente
        if any(nome and f" {_normalizar(nome)} " in dita for nome in (r.musica, r.playlist)):
            return r

    tipo = tipo or ("playlist" if tocados[0].playlist else "musica")
    tentadas = set()
    for r in reversed(registros):
        if not r.retomada:
            break
        tentadas.add(r.nome(tipo))
    if "anterior" in dita:
        # A anterior não é a que está tocando agora
        tentadas.add(tocados[0].nome(tipo))
    return next((r for r in tocados if r.nome(tipo) and r.nome(tipo) not in tentadas), None)


def playlist_nova(registros, fala: str) -> str | None:
    """O nome em "volta para a playlist X", se X ainda não foi pedida"""
    m = re.fullmatch(_VOLTA_PARA_PLAYLIST_NOME, fala.lower().strip(" .,!?"))
    pedidas = {_normalizar(r.playlist) for r in registros if r.playlist}
    return m["nome"] if m and _normalizar(m["nome"]) not in pedidas else None
