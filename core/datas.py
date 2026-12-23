"""
Leitura de datas, horas e durações ditas em português ("amanhã às 3 e meia da
tarde", "daqui a 10 minutos").
"""

import re
from datetime import date, datetime, timedelta

_UNIDADES = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "tres": 3, "quatro": 4, "cinco": 5,
    "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
    "quatorze": 14, "catorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17,
    "dezoito": 18, "dezenove": 19,
}
_DEZENAS = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50}
_DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro"]

_ate_nove = "|".join(p for p, v in _UNIDADES.items() if v < 10)
_NUM = (rf"(?:\d+|(?:{'|'.join(_DEZENAS)})(?: e (?:{_ate_nove}))?"
        rf"|(?:{'|'.join(sorted(_UNIDADES, key=len, reverse=True))}))")

_RE_DURACAO = re.compile(
    rf"(?P<prefixo>\b(?:daqui(?: a)?|em|dentro de|depois de) )?"
    rf"\b(?:(?P<meia>meia hora)|(?P<n>{_NUM}) ?(?P<u>horas?|h|minutos?|min|segundos?|seg)"
    rf"(?: e (?:(?P<e_meia>meia)|(?P<n2>{_NUM}) ?(?P<u2>minutos?|min|segundos?|seg)))?)\b"
)
_RE_HORA = re.compile(
    rf"(?:\b(?P<prefixo>para as|pras|até as|às|as|à|a|ao) )?"
    rf"\b(?:(?P<nome>meio[- ]dia|meia[- ]noite)(?P<nome_meia> e meia)?"
    rf"|(?P<h>{_NUM})(?:(?P<sep>:| ?h ?| horas? e | e )(?P<m>meia|{_NUM}))?(?P<horas> ?(?:horas?|h))?)\b"
    r"(?: em ponto)?(?: (?:da|de) (?P<periodo>manhã|tarde|noite|madrugada))?"
)
_RE_PERIODO = re.compile(r"\b(?:da|de|à|a) (manhã|tarde|noite|madrugada)\b")
_dias = "segunda|terça|terca|quarta|quinta|sexta|sábado|sabado|domingo"
_RE_REPETE = re.compile(
    rf"\b(?:todos? (?:os )?dias?|diariamente|tod[oa]s? (?:as |os )?(?P<semana>{_dias})s?(?:[- ]feiras?)?)\b")
_RE_DIA = re.compile(
    r"\b(?:(?P<depois>depois de amanhã)|(?P<amanha>amanhã)|(?P<hoje>hoje)"
    rf"|(?:(?:n[ao]|para|pra|nest[ae]|ness[ae]) )?(?:(?:a )?próxim[ao] )?(?P<semana>{_dias})"
    r"(?:[- ]feira|(?= (?:às|as|à|ao|de|da) )|$)"
    rf"|(?:no )?dia (?P<dia>\d{{1,2}})(?: (?:de|do) (?P<mes>{'|'.join(_MESES)}|\d{{1,2}}))?)\b"
)


def _numero(texto: str) -> int:
    if texto.isdigit():
        return int(texto)
    return sum(_DEZENAS.get(p) or _UNIDADES.get(p, 0) for p in texto.split() if p != "e")


def _dia_da_semana(nome: str) -> int:
    return next(i for i, d in enumerate(_DIAS_SEMANA) if d[:3].replace("á", "a").replace("ç", "c")
                == nome[:3].replace("á", "a").replace("ç", "c"))


def _tirar(texto: str, achado: re.Match) -> str:
    return " ".join((texto[:achado.start()] + " " + texto[achado.end():]).split())


def extrair_dia(texto: str, hoje: date) -> tuple[date | None, str]:
    """O dia citado, ou None, e o texto sem ele"""
    achado = _RE_DIA.search(texto)
    if not achado:
        return None, texto
    resto = _tirar(texto, achado)
    if achado["depois"]:
        return hoje + timedelta(days=2), resto
    if achado["amanha"]:
        return hoje + timedelta(days=1), resto
    if achado["hoje"]:
        return hoje, resto
    if achado["semana"]:
        return hoje + timedelta(days=(_dia_da_semana(achado["semana"]) - hoje.weekday()) % 7), resto
    mes = achado["mes"]
    mes = hoje.month if not mes else int(mes) if mes.isdigit() else _MESES.index(mes) + 1
    ano = hoje.year
    # Sem o mês, "dia 5" é o próximo dia 5; um mês sem esse dia é pulado
    for _ in range(12):
        try:
            dia = date(ano, mes, int(achado["dia"]))
        except ValueError:
            dia = None
        if dia and dia >= hoje:
            return dia, resto
        if achado["mes"]:
            ano += 1
        else:
            ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return None, texto


def extrair_duracao(texto: str, exigir_prefixo=True) -> tuple[timedelta | None, str]:
    """
    "daqui a 10 minutos" → 10 minutos, e o texto sem isso. Sem o prefixo, a
    duração pode ser parte do assunto ("correr 20 minutos").
    """
    for achado in _RE_DURACAO.finditer(texto):
        if exigir_prefixo and not achado["prefixo"]:
            continue
        total = timedelta()
        if achado["meia"]:
            total = timedelta(minutes=30)
        else:
            for numero, unidade in ((achado["n"], achado["u"]), (achado["n2"], achado["u2"])):
                if numero:
                    nome = {"h": "hours", "m": "minutes", "s": "seconds"}[unidade[0]]
                    total += timedelta(**{nome: _numero(numero)})
            if achado["e_meia"]:
                total += {"h": timedelta(minutes=30), "m": timedelta(seconds=30)}.get(
                    achado["u"][0], timedelta())
        # Além de um ano, foi erro de transcrição
        if timedelta() < total <= timedelta(days=366):
            return total, _tirar(texto, achado)
    return None, texto


def _achar_hora(texto: str) -> re.Match | None:
    achados = []
    for achado in _RE_HORA.finditer(texto):
        prefixo = achado["prefixo"]
        claro = (achado["nome"] or achado["horas"] or achado["periodo"]
                 or (achado["sep"] or "").strip() in (":", "h", "horas e", "hora e"))
        # "as 2 malas" não é uma hora; "às 2" ou uma frase que termina em "as 2" é
        if claro or prefixo in ("às", "à") or (prefixo and achado.end() == len(texto)):
            achados.append((prefixo in ("às", "à", "ao"), achado))
    # Entre "pegar 2 horas de aula às 15h", vale a que tem "às"
    return max(achados, key=lambda a: (a[0], a[1].start()))[1] if achados else None


def extrair_momento(texto: str, agora: datetime, de_manha=False):
    """
    Lê quando algo deve acontecer. de_manha: "às 7" é 7h, e nunca 19h (despertador).
    Retorna (datetime ou None, repetir em dias ou None, texto sem as datas).
    None como datetime indica que falta a hora.
    """
    repetir = None
    dia = None
    achado = _RE_REPETE.search(texto)
    if achado:
        texto = _tirar(texto, achado)
        repetir = 1
        if achado["semana"]:
            repetir = 7
            dia = agora.date() + timedelta(
                days=(_dia_da_semana(achado["semana"]) - agora.weekday()) % 7)

    if not repetir:
        duracao, resto = extrair_duracao(texto)
        if duracao:
            return agora + duracao, None, resto
        dia, texto = extrair_dia(texto, agora.date())

    achado = _achar_hora(texto)
    if not achado:
        return None, repetir, texto

    if achado["nome"]:
        hora, minuto = (12 if "dia" in achado["nome"] else 0), (30 if achado["nome_meia"] else 0)
    else:
        hora = _numero(achado["h"])
        minuto = 30 if achado["m"] == "meia" else _numero(achado["m"] or "0")
    resto = _tirar(texto, achado)
    periodo = achado["periodo"]
    if not periodo:
        solto = _RE_PERIODO.search(resto)
        if solto:
            periodo, resto = solto[1], _tirar(resto, solto)
    if hora == 24:
        hora = 0
    if hora > 23 or minuto > 59:
        return None, repetir, texto

    if periodo in ("tarde", "noite") and hora < 12:
        hora += 12
    elif periodo in ("noite", "madrugada") and hora == 12:
        hora = 0
    ambigua = not periodo and not achado["nome"] and 1 <= hora < 12 and not de_manha

    momento = datetime.combine(dia or agora.date(), datetime.min.time()).replace(hour=hora, minute=minuto)
    if ambigua:
        # Às 14h, "às 3" quer dizer 15h. Em outro dia, "às 3" também é de tarde
        hoje = momento.date() == agora.date() and not repetir
        if momento <= agora if hoje else hora < 6:
            momento += timedelta(hours=12)
    if momento <= agora:
        momento += timedelta(days=repetir or (7 if dia and dia != agora.date() else 1))
    return momento, repetir, resto


def dizer_dia(dia: date, hoje: date) -> str:
    distancia = (dia - hoje).days
    if distancia in (0, 1, 2):
        return ("hoje", "amanhã", "depois de amanhã")[distancia]
    nome = _DIAS_SEMANA[dia.weekday()] + ("-feira" if dia.weekday() < 5 else "")
    if 0 < distancia < 7:
        return nome
    return f"{nome}, dia {dia.day} de {_MESES[dia.month - 1]}"


def dizer_data(dia: date, hoje: date) -> str:
    """Diz também o número do dia, para não haver dúvida (amanhã, quinta, dia 24)"""
    relativo = {0: "hoje, ", 1: "amanhã, "}.get((dia - hoje).days, "")
    mes = "" if (dia.year, dia.month) == (hoje.year, hoje.month) else f" de {_MESES[dia.month - 1]}"
    return f"{relativo}{_DIAS_SEMANA[dia.weekday()]}, dia {dia.day}{mes}"
