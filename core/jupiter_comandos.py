"""Reconhece os pedidos sobre a faculdade (JúpiterWeb): aulas, notas, créditos e prazos"""

import re

from services.jupiter_leitura import sem_acento

_INICIO = r"(?:(?:jarvis|por favor|ei|oi|e|me (?:diz|diga|fala|fale)|(?:voce )?(?:pode|sabe)|quero saber(?: se)?) )*"
_DIA = (r"(?:hoje|(?:depois de )?amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo)(?: feira)?"
        r"(?: (?:de manha|a tarde|a noite))?")
_FIM = r"(?: (?:no jupiter(?: ?web)?|na (?:usp|faculdade)|jarvis|por favor))*"

# A frase inteira precisa ser o pedido, para não atender "aulas de violão no YouTube"
_PEDIDOS = [
    ("atualizar", r"(?:atualiza|atualize|atualizar|abre|abra|abrir|entra|entre|entrar|conecta|conecte|conectar"
                  r"|le|leia|ler|confere|confira|conferir|consulta|consulte|consultar)(?: (?:o|no|ao|meu))*"
                  r" jupiter(?: ?web)?"),
    ("aulas", rf"(?:(?:quais|qual|que)(?: (?:sao|e))?(?: as| a)?(?: minhas?)?(?: proximas?)? aulas?"
              rf"(?: (?:que )?(?:eu )?(?:tenho|vou ter|tem))?|(?:eu )?(?:tenho|tem|vou ter)(?: alguma)? aulas?"
              rf"|(?:minha )?proxima aula|minhas aulas|que horas (?:e|sao|comecam?)(?: a| as)?(?: minhas?)? aulas?)"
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
