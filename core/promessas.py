"""
Pega a IA dizendo que fez algo que não fez. Quando ela só responde, nada
acontece no computador: "Lembrete definido" seria mentira, e a pessoa confiaria nele.
"""

import re

_AVISO = r"(?:lembretes?|alarmes?|despertador|timer|temporizador)"
_FEITO = (r"(?:definid|marcad|criad|agendad|programad|ativad|configurad|ajustad|anotad|salv|cancelad|apagad|removid"
          r"|adicionad|registrad|enviad|aumentad|diminuíd|reduzid|alterad|pausad)[oa]s?")
_FIZ = (r"(?:defini|marquei|criei|agendei|programei|ativei|configurei|ajustei|anotei|salvei|cancelei|apaguei|removi"
        r"|adicionei|liguei|registrei|coloquei|enviei|mandei|pedi|aumentei|diminuí|reduzi|alterei|pausei)")
_COISA = rf"(?:{_AVISO}|mensage(?:m|ns)|volume|brilho|músicas?|muse|modo(?: de)? \w+)"

_RE_LEMBRETE = re.compile(
    rf"\b{_AVISO}\b.*\b{_FEITO}\b|\b{_FEITO}\b.*\b{_AVISO}\b|\b{_FIZ}\b.*\b{_AVISO}\b"
    r"|\b(?:vou|irei) (?:te|lhe) (?:lembrar|avisar|acordar|despertar)\b"
    r"|\b(?:vou|irei) (?:lembrar|avisar|acordar|despertar) você\b"
    r"|\bte (?:lembro|aviso|acordo|desperto|lembrarei|avisarei|acordarei)\b"
)
# "Volume aumentado" afirma que fez; "a música foi criada em 1962" é uma informação
_RE_OUTRA = re.compile(
    rf"(?:\w+[,!.]? )?(?:(?:a|o|sua) )?{_COISA} (?:(?:já )?(?:foi|está) )?"
    r"(?:enviad|ativad|ligad|ajustad|aumentad|diminuíd|reduzid|alterad|pausad)[oa]s?\b"
    r"|(?:ativando|ligando|iniciando|entrando no) (?:o )?modo\b"
    rf"|.*\b{_FIZ}\b(?: \w+){{0,3}} {_COISA}\b")
# "Não marquei", "se o Jarvis estiver aberto, eu te aviso", "para marcar, diga": não afirmam que fez
_RE_NAO_AFIRMA = re.compile(r"\b(?:(?:não|nunca|nenhum|se|quando|caso|diga|dizer|para \w+[aeio]r|pode(?! deixar))\b).*")

# Acima disto é uma história ou explicação, que pode citar um alarme à vontade
_TAMANHO_MAXIMO = 300


def desmentir(resposta: str) -> str | None:
    """O que falar no lugar de uma resposta que afirma ter feito algo, ou None se ela não afirma"""
    if len(resposta) > _TAMANHO_MAXIMO:
        return None
    for frase in re.split(r"(?<=[.!?;])\s+", resposta.lower()):
        if frase.endswith("?"):
            continue
        afirmacao = _RE_NAO_AFIRMA.sub("", frase)
        if _RE_LEMBRETE.search(afirmacao):
            return ("Não marquei nem mudei nenhum lembrete agora. Para marcar, diga, por exemplo, "
                    "me acorda amanhã às 9. Para conferir, diga quais são meus lembretes.")
        if _RE_OUTRA.match(afirmacao):
            return "Não consegui fazer isso. Peça de novo com outras palavras."
    return None
