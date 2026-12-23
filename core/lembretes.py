"""
Entende os pedidos de lembrete, timer e alarme. Quem guarda e avisa na hora
é services/lembretes_service.py.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from core.datas import dizer_data, dizer_dia, extrair_duracao, extrair_momento


@dataclass
class Pedido:
    acao: str  # "criar", "falta_hora", "listar", "cancelar" ou "reiniciar" (só timers)
    tipo: str = "lembrete"  # "lembrete", "alarme" ou "timer"
    texto: str = ""
    quando: datetime | None = None
    repetir: int | None = None  # em dias
    duracao: timedelta | None = None
    # Disse "amanhã" de madrugada, e foi marcado para depois de a pessoa dormir, no mesmo dia
    era_amanha: bool = False
    # Timer ligado por um modo ("modo estudo"), que acaba junto com ele
    do_modo: bool = False


_INICIO = (r"(?:(?:jarvis|por favor|ei|oi|olá|então) )*"
           r"(?:(?:você )?(?:pode|poderia|consegue) |(?:eu )?(?:quero|queria|preciso)(?: que (?:você )?)? ?)?")
_CRIAR = r"(?:criar?|crie|colocar?|coloque|marcar?|marque|por|pôr|põe|bota|botar|programar?|programe|ativar?|ative|ligar?|deixar?|deixe|anotar?|anote|definir?|defina|inicia|iniciar?|adicionar?|adicione|faz|fazer)"

_RE_LEMBRETE = re.compile(
    rf"{_INICIO}(?:(?P<me>me (?:lembr(?:a|e|ar)|avis(?:a|e|ar))|não (?:me )?deix(?:a|e|ar) (?:eu )?(?:me )?esquecer)"
    rf"|(?P<acorda>me (?:acord(?:a|e|ar)|despert(?:a|e|ar))|(?:acord|despert)(?:a|e)-me)"
    # "Quero acordar amanhã às 9"
    rf"|(?P<acordar>(?:tenho que |eu )*(?:acordar|despertar))"
    rf"|(?:me (?:dê|de|dá|da|dar) |(?:me )?{_CRIAR} )?(?:um |uma |o |a |outro )?(?:novo )?"
    r"(?:(?P<lembrete>lembrete)|(?P<alarme>alarme|despertador)|(?P<timer>timer|temporizador|contagem regressiva)))\b"
)
_RE_SO_LISTAR = re.compile(
    rf"{_INICIO}(?:(?:quais|que|qual|quantos|mostrar?|listar?|ver|diz|fala|me diz|me fala|me mostra) )?"
    r"(?:são |é |tem |eu tenho )?(?:(?:os|o|meus|meu) )*(?:próximos? )?"
    r"(?:lembretes?|alarmes?|timers?)(?: (?:que )?(?:eu )?(?:tenho|tem|estão|está)(?: (?:marcados?|ativos?))?)?"
    r"(?: (?:de|para|pra) hoje)?"
    r"|quanto (?:tempo )?falta(?: (?:para|pra|no|do|pro) (?:o )?(?:timer|alarme|lembrete))?"
)
_RE_CANCELAR = re.compile(
    rf"{_INICIO}(?:cancelar?|cancele|apagar?|apague|remover?|remova|tirar?|tire|excluir?|exclua|desativar?|desative"
    r"|desligar?|desligue|parar?|pare) "
    r"(?P<todos>tod[oa]s )?(?:(?:o|os|a|as|meu|meus|esse|último) )*"
    r"(?P<tipo>lembretes?|alarmes?|despertador|timers?|temporizador)\b(?P<resto>.*)"
)
# "Reinicia o timer", "reiniciou o timer de estudo de novo porque vou começar agora" (o
# reconhecimento de voz troca "reinicia" por "reiniciou"), "começa o timer do zero"
_NOME_TIMER = r"(?:(?:o|esse|este|meu|a|aquele) )*(?:timer|temporizador|cronômetro|contagem)\b"
_DO_ZERO = r"(?:de novo|novamente|outra vez|do zero|do começo|do início)"
_RE_REINICIAR = re.compile(
    rf"{_INICIO}(?:(?:reinici|recome[çc]|reset|zer)\w*(?: {_DO_ZERO})? {_NOME_TIMER}(?P<resto>.*)"
    rf"|(?:começ|comec|inici|lig|coloc|bot|cont)\w* (?:{_DO_ZERO} {_NOME_TIMER}(?P<resto2>.*)"
    rf"|{_NOME_TIMER}(?P<resto3>.*?) {_DO_ZERO}.*))")
# Começo do assunto: "me lembra DE beber água", "me lembra QUE tenho prova"
_RE_ANTES_DO_ASSUNTO = re.compile(
    r"^(?:(?:de que|que|de|para|pra|com|dizendo|sobre|do|da|chamado|e)\b ?)+")
_RE_SO_ACORDAR = re.compile(r"(?:(?:eu|me|poder|preciso|tenho que) )*(?:acordar|despertar)")
# Até esta hora, quem diz "amanhã" ainda não dormiu e costuma falar da manhã que está chegando
_FIM_DA_MADRUGADA = 5
_RE_ASSUNTO_SEM_HORA = re.compile(r" (?:de \w+(?:ar|er|ir|or|ôr)(?:-\w+)?\b|que (?!eu (?:te )?(?:pedi|falei|disse)|você)\w)")


def _limpar(comando: str) -> str:
    texto = re.sub(r"[.,!?]+(?=\s|$)", " ", comando.lower())
    return " ".join(texto.split())


def _tipo(nome: str) -> str:
    return {"l": "lembrete", "a": "alarme", "d": "alarme", "t": "timer"}[nome[0]]


def interpretar_lembrete(comando: str, agora: datetime | None = None) -> Pedido | None:
    """O pedido de lembrete, timer ou alarme, ou None se a fala não é um"""
    agora = agora or datetime.now()
    texto = _limpar(comando)

    if _RE_SO_LISTAR.fullmatch(texto) and not re.search(r"\b(?:um|uma)\b", texto):
        return Pedido("listar")
    cancelar = _RE_CANCELAR.fullmatch(texto)
    if cancelar:
        resto = _RE_ANTES_DO_ASSUNTO.sub("", cancelar["resto"].strip())
        todos = cancelar["todos"] or cancelar["tipo"].endswith("s")
        return Pedido("cancelar", _tipo(cancelar["tipo"]), "todos" if todos else resto)

    reiniciar = _RE_REINICIAR.fullmatch(texto)
    if reiniciar:
        resto = next((r for r in reiniciar.groups() if r), "").strip()
        duracao, _ = extrair_duracao(resto, exigir_prefixo=False)
        return Pedido("reiniciar", "timer", resto, duracao=duracao)

    pedido = _RE_LEMBRETE.match(texto)
    if not pedido:
        return None
    resto = texto[pedido.end():].strip()

    if pedido["timer"]:
        duracao, assunto = extrair_duracao(resto, exigir_prefixo=False)
        if not duracao:
            return Pedido("falta_hora", "timer")
        assunto = _RE_ANTES_DO_ASSUNTO.sub("", assunto)
        return Pedido("criar", "timer", assunto, agora + duracao, duracao=duracao)

    acordar = bool(pedido["acorda"] or pedido["acordar"])
    quando, repetir, assunto = extrair_momento(resto, agora, de_manha=acordar)
    if pedido["acordar"] and (not quando or assunto):
        return None  # "quero acordar mais disposto"
    if pedido["me"] and not quando and not _RE_ASSUNTO_SEM_HORA.match(" " + assunto):
        return None  # "me lembra quem descobriu o Brasil"
    assunto = _RE_ANTES_DO_ASSUNTO.sub("", assunto)
    assunto = re.sub(r"(?: (?:às|as|para|pra|de|em|por favor))+$", "", assunto)
    if _RE_SO_ACORDAR.fullmatch(assunto):
        # "Um lembrete para eu acordar às 9" é um despertador: insiste até a pessoa responder
        acordar, assunto = True, ""
        quando, repetir, _ = extrair_momento(resto, agora, de_manha=True)
    tipo = "alarme" if acordar or pedido["alarme"] else "lembrete"
    if not quando:
        return Pedido("falta_hora", tipo, assunto)
    era_amanha = (agora.hour < _FIM_DA_MADRUGADA <= quando.hour and not repetir
                  and "amanhã" in resto.split() and "amanhã" not in assunto.split()
                  and quando.date() == agora.date() + timedelta(days=1))
    if era_amanha:
        quando -= timedelta(days=1)
    return Pedido("criar", tipo, assunto, quando, repetir, era_amanha=era_amanha)


def completar_hora(comando: str, resposta: str, agora: datetime | None = None) -> Pedido | None:
    """Junta o pedido sem hora com a resposta ("às 8", "8 horas" ou "10 minutos")"""
    resposta = _limpar(resposta)
    for ligacao in ("", "em ", "às "):
        # Só a hora: numa frase maior, a pessoa mudou de assunto
        momento, _, sobra = extrair_momento(ligacao + resposta, agora or datetime.now())
        if momento and not re.sub(r"\b(?:pode ser|para|pra|por favor|é|umas|lá)\b", "", sobra).strip():
            pedido = interpretar_lembrete(f"{_limpar(comando)} {ligacao}{resposta}", agora)
            return pedido if pedido and pedido.acao == "criar" else None
    return None


def _dizer_hora(quando: datetime) -> str:
    if quando.minute:
        return f"{'à' if quando.hour == 1 else 'às'} {quando.hour}:{quando:%M}"
    if quando.hour == 0:
        return "à meia-noite"
    return "à 1 hora" if quando.hour == 1 else f"às {quando.hour} horas"


def dizer_quando(quando: datetime, agora: datetime, repetir=None) -> str:
    hora = _dizer_hora(quando)
    if repetir == 1:
        return f"todos os dias {hora}"
    if repetir == 7:
        return f"toda semana, {dizer_dia(quando.date(), quando.date() - timedelta(days=3))}, {hora}"
    return f"{dizer_data(quando.date(), agora.date())}, {hora}"


def dizer_duracao(duracao: timedelta) -> str:
    segundos = round(duracao.total_seconds())
    partes = [(segundos // 3600, "hora"), (segundos % 3600 // 60, "minuto"), (segundos % 60, "segundo")]
    return " e ".join(f"{n} {nome}{'s' if n > 1 else ''}" for n, nome in partes if n) or "0 segundos"
