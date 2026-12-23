"""Reconhece os pedidos sobre a faculdade (JúpiterWeb): aulas, notas, créditos e prazos"""

import re

from services.jupiter_leitura import sem_acento

_INICIO = (r"(?:(?:jarvis|por favor|ei|oi|e|me (?:diz|diga|fala|fale)|(?:voce )?(?:pode|sabe)|quero saber(?: se)?"
           r"|sera que|entao|mas|ai) )*")
_DIA = (r"(?:hoje|(?:depois de )?amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo)(?: feira)?"
        r"(?: (?:de manha|a tarde|a noite))?")
_FIM = r"(?: (?:no jupiter(?: ?web)?|na (?:usp|faculdade)|jarvis|por favor|alguma coisa|ou nao|ne|mesmo|ai))*"
_AULA = r"(?:(?:alguma|a|as|minhas?) )*aulas?"

# A frase inteira precisa ser o pedido, para não atender "aulas de violão no YouTube"
_PEDIDOS = [
    ("atualizar", r"(?:atualiza|atualize|atualizar|abre|abra|abrir|entra|entre|entrar|conecta|conecte|conectar"
                  r"|le|leia|ler|confere|confira|conferir|consulta|consulte|consultar)(?: (?:o|no|ao|meu))*"
                  r" jupiter(?: ?web)?"),
    ("aulas", rf"(?:(?:{_DIA}|na {_DIA}) )?(?:(?:quais|qual|que)(?: (?:sao|e|vao ser))?(?: as| a)?(?: minhas?)?"
              rf"(?: proximas?)? aulas?(?: (?:que )?(?:eu )?(?:tenho|vou ter|vai ter|tem))?"
              rf"|(?:eu )?(?:tenho|tem|vou ter|vai ter|terei) {_AULA}"
              rf"|o que (?:eu )?(?:tenho|vou ter|tem) de aula"
              rf"|(?:minha )?proxima aula|minhas aulas"
              rf"|(?:que horas|quando) (?:e|sao|comecam?|tenho|tem|vou ter)(?: a| as)?(?: minhas?)?"
              rf"(?: proxima)? aulas?)"
              rf"(?: (?:de|da|na|no|em|para))?(?: {_DIA})?"),
    ("notas", r"(?:(?:ja )?(?:saiu|sairam|tem|tenho)(?: (?:alguma|a|as|minha|minhas))*"
              r" (?:notas? novas?|novas? notas?|notas?)"
              r"|(?:quais|qual)(?: (?:sao|foi|foram|e))?(?: as| a)? minhas? notas?|minhas notas"
              r"|quanto (?:eu )?tirei)(?: (?:em|de|da|do) .{2,60}?)?"),
    ("creditos", r"quantos creditos .*\b(?:falta\w*|tenho|fiz|formar)\b.*|(?:quais )?meus creditos"),
    ("outros", r"(?:quando (?:e|comeca|abre|termina|acaba)|qual(?: e)?)(?: o| a)*"
               r"(?: (?:prazo|periodo|data)(?: (?:de|da|para))?(?: a)?)? matricula(?: .*)?"
               r"|.*\bmeus? requerimentos?\b.*"),
]
_RE_PEDIDOS = [(nome, re.compile(f"{_INICIO}(?:{padrao}){_FIM}")) for nome, padrao in _PEDIDOS]
_RE_OUTRO_ASSUNTO = re.compile(r"\b(?:obsidian|google|youtube|spotify|site|pesquisa\w*)\b")


def interpretar(comando: str) -> str | None:
    """"atualizar", "aulas", "notas", "creditos", "outros" (ainda sem leitura) ou None se não é sobre a faculdade"""
    texto = " ".join(re.sub(r"[^\w\s]", " ", sem_acento(comando)).split())
    if _RE_OUTRO_ASSUNTO.search(texto):
        return None
    return next((nome for nome, regex in _RE_PEDIDOS if regex.fullmatch(texto)), None)
