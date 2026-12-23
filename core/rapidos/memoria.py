"""Memória: guarda o que a pessoa conta e responde o que sabe sobre ela"""

import re

from core.rapidos.respostas import dizer
from services.obsidian_service import (
    aprender_informacao, buscar_aprendizado, lembrar_preferencia, salvar_preferencia
)


_GATILHOS_MEMORIA = [
    # variantes de "lembrar"
    "lembre-se que", "lembre-se de que",
    "lembre que", "lembre de que",
    "lembra que", "lembra-se que",
    "quero que lembre", "quero que você lembre",
    "preciso que lembre", "preciso que você lembre",
    "pode lembrar que", "pode se lembrar que",
    # variantes de "guardar / anotar / salvar"
    "quero que guarde", "quero que você guarde",
    "quero que anote", "quero que você anote",
    "quero que saiba", "quero que você saiba",
    "pode anotar que", "pode guardar que",
    "anota que", "anote que",
    "guarda que", "guarde que",
    "salva que", "salve que", "salvar que",
    # variantes de "aprender / decorar / memorizar"
    "aprenda que", "aprende que",
    "decora que", "decore que",
    "memorize que", "memoriza que",
    # negação
    "não esqueça que", "nao esqueca que",
    "não se esqueça que", "nao se esqueca que",
]


# Mapeamento palavra-chave → categoria no Obsidian
_CATEGORIAS = {
    "estud":        "estudo",
    "faculdade":    "estudo",
    "universidade": "estudo",
    "usp":          "estudo",
    "curso":        "estudo",
    "engenharia":   "estudo",
    "computação":   "estudo",
    "trabalh":      "trabalho",
    "emprego":      "trabalho",
    "empresa":      "trabalho",
    "mor":          "moradia",
    "cidade":       "moradia",
    "gost":         "preferencia",
    "prefer":       "preferencia",
    "favorit":      "preferencia",
    "odi":          "preferencia",
    "chamo":        "perfil",
    "nome":         "perfil",
    "idade":        "perfil",
    "anos":         "perfil",
    "nasc":         "perfil",
}


def _detectar_gatilho_memoria(comando_lower: str):
    """
    Verifica se o comando contém algum gatilho de memória.
    Retorna (gatilho, posição) ou (None, -1).
    """
    for gatilho in sorted(_GATILHOS_MEMORIA, key=len, reverse=True):  # mais longo primeiro
        if gatilho in comando_lower:
            return gatilho, comando_lower.find(gatilho)
    return None, -1


def _detectar_categoria(comando_lower: str) -> str:
    for palavra_chave, categoria in _CATEGORIAS.items():
        if palavra_chave in comando_lower:
            return categoria
    return "geral"


def extrair_informacao_aprendizado(comando: str):
    """
    Tenta extrair o conteúdo a salvar de qualquer frase de memória.
    Retorna (categoria, conteudo) ou None.
    """
    cmd_lower = comando.lower()
    gatilho, pos = _detectar_gatilho_memoria(cmd_lower)

    if not gatilho:
        return None

    # Pega tudo que vem depois do gatilho
    conteudo = comando[pos + len(gatilho):].strip().rstrip(".,!?")

    if not conteudo or len(conteudo) < 3:
        return None

    categoria = _detectar_categoria(cmd_lower)
    return categoria, conteudo


# "Meu cachorro é o Rex" é um fato. Reclamações, correções e recados para o Jarvis
# também têm "é", mas citam o próprio Jarvis, o que ele fez ou são longos
_MAXIMO_PALAVRAS_FATO = 15
_RE_NAO_E_FATO = re.compile(
    r"^(?:(?:ah|mas|então|na verdade|poxa|cara|olha|ei|ó) )*(?:não|nao|isso|isto|aquilo|ess[ea]|est[ea]|é|sim|assim)\b"
    r"|\bé (?:muito|bem|tão|meio|mais|menos|legal|difícil|fácil|bom|boa|ruim|ótim[oa]|chat[oa]|complicad[oa]"
    r"|melhor|pior|verdade|assim|isso|só|que)\b|^será\b"
    r"|\b(?:você|vc|quero|queria|quis|pedi|falei|mandei|avisar|errad[oa]|em vez|melhor)\b"
)


def _parece_fato(texto):
    limpo = " ".join(re.sub(r"[^\w\s]", " ", texto.lower().replace("jarvis", "")).split())
    return len(limpo.split()) <= _MAXIMO_PALAVRAS_FATO and not _RE_NAO_E_FATO.search(limpo)


def extrair_informacao_padrao(comando):
    """Detecta padrões como 'X chama Y' ou 'X é Y'"""
    cmd = comando.lower().replace("jarvis", "").strip()
    if " chama " in cmd:
        partes = cmd.split(" chama ", 1)
        if len(partes) == 2 and len(partes[1].strip()) > 1:
            return f"{partes[0].strip()} é {partes[1].strip()}"
    if " se chama " in cmd:
        partes = cmd.split(" se chama ", 1)
        if len(partes) == 2 and len(partes[1].strip()) > 1:
            return f"{partes[0].strip()} é {partes[1].strip()}"
    if " é " in cmd:
        perguntas = ("quem é", "o que é", "como é", "quando é", "onde é", "por que é")
        if not any(cmd.startswith(p) for p in perguntas):
            partes = cmd.split(" é ", 1)
            if len(partes) == 2 and len(partes[1].strip()) > 1:
                sujeito = re.sub(r"^(?:o|a|um|uma) ", "", partes[0].strip())
                predicado = partes[1].strip()
                if sujeito and predicado:
                    return f"{sujeito} é {predicado}"
    return None


def extrair_termo_aprendizado(comando):
    comando_lower = comando.lower()
    for trigger in ["o que você sabe sobre", "me fale sobre", "o que você lembra de", "o que você aprendeu sobre"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            depois = depois.replace("jarvis", "").strip()
            for palavra in ["o ", "a ", "os ", "as ", "um ", "uma "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            if depois and len(depois) > 1:
                return depois
    return None


# "Eu sou o João" diz o nome; "eu sou muito ruim em cálculo", não
_RE_SOU_FULANO = re.compile(r"(?:(?:jarvis|oi|olá),? )*eu sou [oa] \w+[.!]?")


def extrair_nome(comando):
    comando_lower = comando.lower()
    gatilhos = ["meu nome é", "me chamo"]
    if _RE_SOU_FULANO.fullmatch(comando_lower.strip()):
        gatilhos.append("eu sou")
        comando_lower = re.sub(r"\beu sou [oa] ", "eu sou ", comando_lower)
    for trigger in gatilhos:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            depois = depois.replace("jarvis", "").strip()
            nome = depois.split(',')[0].split('.')[0].strip()
            if nome and len(nome) > 1:
                return nome.title()
    return None


def extrair_palavras_chave(comando):
    irrelevantes = {
        "como", "quando", "onde", "por", "que", "qual", "quem", "o", "a", "os", "as",
        "um", "uma", "de", "do", "da", "dos", "das", "em", "para", "com", "sem",
        "eu", "você", "me", "te", "se", "nos", "vos", "lhe", "lhes",
        "é", "são", "foi", "foram", "ser", "estar", "ter", "haver",
        "isso", "isto", "aquilo", "tudo", "nada", "algo",
        "mais", "menos", "muito", "pouco", "tanto", "quanto",
        "meu", "minha", "meus", "minhas", "seu", "sua", "seus", "suas",
        "jarvis",
    }
    limpo = re.sub(r'[^\w\s]', '', comando.lower())
    return [p for p in limpo.split() if len(p) > 2 and p not in irrelevantes][:5]


def obter_contexto_obsidian(comando):
    comando_lower = comando.lower()

    # Perguntas sobre o próprio usuário → carrega TUDO que foi aprendido
    _GATILHOS_SOBRE_MIM = [
        "o que você sabe sobre mim", "o que você já sabe sobre mim",
        "o que você lembra de mim", "o que você já lembra de mim",
        "o que você aprendeu sobre mim", "o que você já aprendeu sobre mim",
        "o que sabe sobre mim", "o que lembra de mim",
        "me conta o que sabe", "me fala o que sabe",
        "quem sou eu", "o que você sabe de mim",
        "me descreva", "o que você conhece sobre mim",
    ]
    if any(g in comando_lower for g in _GATILHOS_SOBRE_MIM):
        tudo = buscar_aprendizado()  # sem filtro = retorna tudo
        if not tudo:
            return None
        contexto = "Tudo que aprendi sobre o usuário:\n"
        for info in tudo:
            contexto += f"- {info}\n"
        return contexto

    # Busca normal por palavras-chave
    palavras_chave = extrair_palavras_chave(comando)
    if not palavras_chave:
        return None

    infos = []
    for palavra in palavras_chave[:3]:
        for r in buscar_aprendizado(termo=palavra):
            if r not in infos:
                infos.append(r)

    if len(palavras_chave) >= 2:
        for r in buscar_aprendizado(termo=" ".join(palavras_chave[:2])):
            if r not in infos:
                infos.append(r)

    if not infos:
        return None

    contexto = "Informações relevantes que aprendi anteriormente:\n"
    for info in infos[:5]:
        contexto += f"- {info}\n"
    return contexto


def guardar_informacao(comando, texto):
    """Pedidos como "lembre que..." e afirmações como "meu cachorro chama Rex"."""
    # Memória — gatilhos amplos
    resultado_memoria = None
    if _detectar_gatilho_memoria(texto)[0]:
        resultado_memoria = extrair_informacao_aprendizado(comando)
    if resultado_memoria:
        categoria, conteudo = resultado_memoria
        aprender_informacao(categoria, conteudo)
        print(f"[Obsidian] ✅ Salvo em '{categoria}': {conteudo}")
        return dizer(f"Anotado. Vou lembrar que {conteudo}.")

    # Padrão "X chama Y" / "X é Y"
    # Ignora se o comando tem palavras de ação (música, spotify, abrir, etc.)
    _PALAVRAS_ACAO = ["spotify", "música", "musica", "tocar", "play", "colocar",
                      "abrir", "abre", "chrome", "discord", "vscode", "site",
                      "volume", "brilho", "screenshot", "desligar", "reiniciar"]
    # Perguntas com "é" não devem ser salvas como fato
    _PERGUNTAS_COM_E = ["que dia é", "que horas é", "qual é", "o que é",
                        "como é", "onde é", "quando é", "quem é", "por que é",
                        "quanto é", "que dia", "que horas", "você é", "jarvis é"]
    _tem_acao = any(p in texto for p in _PALAVRAS_ACAO)
    _eh_pergunta = any(p in texto for p in _PERGUNTAS_COM_E) or texto.startswith(("que ", "qual ", "como ", "onde ", "quando ", "quem ", "por que ", "quanto "))

    # O nome da pessoa é guardado em consultar_memoria
    _eh_nome = "meu nome é" in texto
    if not _tem_acao and not _eh_pergunta and not _eh_nome and any(w in texto for w in ["chama", " é ", "se chama"]):
        info = extrair_informacao_padrao(comando)
        if info and _parece_fato(texto):
            aprender_informacao("fatos", info)
            print(f"[Obsidian] ✅ Fato salvo: {info}")
            return dizer(f"Aprendi que {info}")


def consultar_memoria(comando, texto):
    """Nome da pessoa, tudo o que sabe sobre ela, um tema ou as preferências"""
    # Nome do usuário
    if any(w in texto for w in ["meu nome é", "me chamo", "eu sou"]):
        nome = extrair_nome(comando)
        if nome:
            salvar_preferencia("usuario", "nome", nome)
            return dizer(f"Prazer, {nome}! Vou lembrar seu nome.")

    # Tudo que sei sobre o usuário
    _GATILHOS_SOBRE_MIM = [
        "o que você sabe sobre mim", "o que você já sabe sobre mim",
        "o que você lembra de mim", "o que você já lembra de mim",
        "o que você aprendeu sobre mim", "o que você já aprendeu sobre mim",
        "o que sabe sobre mim", "o que lembra de mim",
        "me conta o que sabe", "me fala o que sabe",
        "o que você sabe de mim", "me descreva",
        "o que você conhece sobre mim",
    ]
    if any(g in texto for g in _GATILHOS_SOBRE_MIM):
        tudo = buscar_aprendizado()
        if tudo:
            resposta = "Aqui está tudo que sei sobre você: " + "; ".join(tudo)
        else:
            resposta = "Ainda não aprendi nada sobre você. Me conte algo!"
        return dizer(resposta)

    # Consultar o que aprendeu sobre um tema
    if any(w in texto for w in ["o que você sabe sobre", "me fale sobre", "o que você lembra de", "o que você aprendeu sobre"]):
        termo = extrair_termo_aprendizado(comando)
        if termo:
            resultados = buscar_aprendizado(termo=termo)
            if resultados:
                return dizer(f"Sei que: {'; '.join(resultados[:3])}")
            # "Me fale sobre buracos negros" é conversa, e não uma pergunta sobre as anotações
            if any(w in texto for w in ["o que você lembra de", "o que você aprendeu sobre"]):
                return dizer(f"Não lembro de nada sobre {termo}.")

    # Consultar preferências
    if any(w in texto for w in ["quem sou eu", "qual meu nome", "o que eu gosto", "meu favorito", "minha preferência"]):
        preferencias = lembrar_preferencia("usuario")
        if preferencias:
            infos = [f"{k}: {v}" for k, v in preferencias.items()]
            return dizer(f"Lembro que: {', '.join(infos)}")
