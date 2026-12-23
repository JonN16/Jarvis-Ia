"""
Continuação da conversa: depois de responder, o Jarvis ouve por alguns segundos
sem precisar de "hey jarvis". Como ninguém o chamou, aqui ficam os cuidados para
não tratar como pedido o que não é para ele.
"""

import re
from collections import deque

from core.conversa import pergunta_o_que_toca
from core.ultimo_comando import interpretar

# Devolvido por quem escuta quando a pessoa disse "hey jarvis" em vez de só falar
CHAMOU = object()


class CapturaFala:
    """
    Separa uma fala do silêncio, em blocos de áudio de 80 ms. O microfone abre
    logo depois da voz do Jarvis, então os primeiros blocos são descartados.
    """
    BLOCOS_POR_SEGUNDO = 12.5
    IGNORAR = 4           # fim da voz do Jarvis, que ainda ecoa na sala
    ANTES = 6             # guardado de antes de a fala ser percebida, para não cortar o começo
    PARA_COMECAR = 3      # blocos seguidos com voz; um estalo ou uma tosse dura menos
    PARA_TERMINAR = 11    # blocos seguidos sem voz
    MAXIMO = 375          # 30 segundos sem pausa são uma TV ou outra conversa
    CHAMADA = 30          # "ei, jarvis" no começo da fala acaba antes disto
    DEPOIS = 2            # a frase é percebida logo que acaba; mais voz que isto é um pedido
    COM_VOZ, SEM_VOZ = 0.5, 0.35
    # Bem mais baixo do que a fala é uma música ou TV ao fundo, mesmo que tenha voz
    FUNDO = 0.2

    def __init__(self, segundos: float):
        self._espera = self.IGNORAR + round(segundos * self.BLOCOS_POR_SEGUNDO)
        self._recebidos = 0
        self._recentes = deque(maxlen=self.ANTES + self.PARA_COMECAR)
        self._seguidos = 0
        self._fala: list[bytes] = []
        self._mais_alto = 0.0
        self._chamada = 0     # tamanho da fala quando a frase de ativação foi percebida
        self.terminou = False
        self.so_chamou = False

    @property
    def falando(self) -> bool:
        return bool(self._fala)

    def chamou(self):
        """
        A frase de ativação foi percebida. No começo da fala, espera para saber se vem
        um pedido junto; no meio de outra fala, como a da TV, vale na hora
        """
        if 0 < len(self._fala) <= self.CHAMADA and not self.terminou:
            self._chamada = self._chamada or len(self._fala)
        else:
            self.so_chamou = True

    def receber(self, bloco: bytes, voz: float, volume: float = 1.0) -> bytes | None:
        """voz: chance, de 0 a 1, de haver alguém falando. Devolve a fala quando ela acaba"""
        self._recebidos += 1
        if self._fala:
            self._fala.append(bloco)
            self._mais_alto = max(self._mais_alto, volume)
            calou = voz < self.SEM_VOZ or volume < self._mais_alto * self.FUNDO
            self._seguidos = self._seguidos + 1 if calou else 0
            if self._seguidos >= self.PARA_TERMINAR:
                self.terminou = True
                ate = len(self._fala) - self._seguidos
                self.so_chamou = 0 < self._chamada and ate <= self._chamada + self.DEPOIS
                return b"".join(self._fala)
            self.terminou = len(self._fala) >= self.MAXIMO
            self.so_chamou = self.terminou and self._chamada > 0
            return None

        if self._recebidos <= self.IGNORAR:
            return None
        self._recentes.append(bloco)
        self._seguidos = self._seguidos + 1 if voz >= self.COM_VOZ else 0
        if self._seguidos >= self.PARA_COMECAR:
            self._fala = list(self._recentes)
            self._seguidos = 0
        # Quem começou a falar no fim do tempo pode terminar
        elif self._recebidos >= self._espera and not self._seguidos:
            self.terminou = True
        return None


# ------------------------------------------------------------------
# O que foi dito é para o Jarvis?
# ------------------------------------------------------------------
def _limpar(fala: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())


# "jarvis, que horas são", "ei jarvis"; mas não "o jarvis é legal"
_RE_CHAMADO = re.compile(r"\s*(?:(?!(?:o|do|no|ao|pro|esse|meu)\b)\w+[\s,]+)?jarvis\b[\s,.!?]*", re.IGNORECASE)
_RE_CHAMADO_NO_FIM = re.compile(r"[\s,]+jarvis[\s.!?]*$", re.IGNORECASE)


def tirar_chamado(fala: str) -> tuple[str, bool]:
    """A fala sem o nome do Jarvis, e se ele foi chamado pelo nome"""
    m = _RE_CHAMADO.match(fala)
    if m:
        return fala[m.end():].strip(), True
    sem_nome = _RE_CHAMADO_NO_FIM.sub("", fala)
    return sem_nome.strip(), sem_nome != fala


_RE_DESPEDIDA = re.compile(
    r"(?:(?:muito |não |nao |ok |tá |era |é )*(?:obrigad[oa]|valeu|só isso|mais nada|tchau|beleza|não|nao)(?: |$))+")


def eh_despedida(fala: str) -> bool:
    """"Obrigado", "era só isso": a pessoa não quer mais nada"""
    return _RE_DESPEDIDA.fullmatch(_limpar(fala)) is not None


# Começos que quase só aparecem em pedidos ao Jarvis. Perguntas e frases comuns ficam
# de fora: na dúvida, o Gemini decide
_RE_PEDIDO = re.compile(
    r"(?:(?:e|então|agora|também|ok|tá|por favor|você|pode|consegue|eu|quero|queria) )*(?:"
    r"(?:abr(?:e|a|ir)|fech(?:a|e|ar)|toc(?:a|ar)|toque|paus(?:a|ar|e)|pul(?:a|ar|e)|minimiz\w+|maximiz\w+"
    r"|pesquis(?:a|ar|e)|aument(?:a|ar|e)|diminu(?:i|ir|a)|bloque\w+|suspend\w+|reinici\w+|deslig\w+|encerr\w+) \w+"
    r"|(?:me )?(?:lembra|lembre|acorda|acorde) (?:de|que|às?|amanhã|daqui|em|todo) "
    r"|(?:manda|mande|mandar|envia|envie|enviar) (?:(?:uma|um|a) )?(?:mensagem|zap|whatsapp)\b"
    r"|(?:cancela|cancele|cancelar) (?:o|os|todos|meu) (?:lembrete|alarme|timer|os)"
    r"|(?:tira|tire|tirar) (?:um |o )?print|(?:coloca|coloque|colocar) (?:uma |a )?(?:música|playlist)"
    r"|(?:troca|troque|trocar|muda|mude|mudar) (?:a |as )?(?:músicas?|playlist)\b|(?:usa|use|usar) (?:essa|a) playlist\b"
    r"|volume\b|brilho\b|timer\b|playlist \w|próxima música|música anterior|obsidian\b|spotify\b"
    r"|previsão do tempo|notícias\b|resumo do dia|vai chover\b|que horas são$|que dia é hoje$"
    r"|(?:recome[çc]|zer)\w+ (?:o |esse )?(?:timer|temporizador)\b|esquece tudo|(?:limpar|nova|recomeçar|zerar) (?:histórico|conversa)\b"
    r"|(?:(?:ativa|ativar|inicia|iniciar) (?:o )?)?modo (?!de\b)\w+$|(?:pede|peça|pedir|pergunta|pergunte|fala|manda) (?:pro|para o|pra|ao) muse\b"
    r"|quais (?:são |foram )?(?:as |os )?(?:minhas|meus)\b)"
)


# "Quero que você saiba que, quando eu pedir o modo estudo, abra o Claude"
_RE_MUDA_MODO = re.compile(r"\bquando (?:eu )?(?:te )?(?:pedir|falar|disser|ligar|ativar) (?:o )?modo \w")


def parece_pedido(fala: str) -> bool:
    """True quando a frase é claramente um comando do Jarvis, e não uma conversa ao lado"""
    texto = _limpar(fala)
    return texto == "encerrar" or interpretar(fala) is not None or _RE_PEDIDO.match(texto) is not None \
        or _RE_MUDA_MODO.search(texto) is not None or pergunta_o_que_toca(fala)
