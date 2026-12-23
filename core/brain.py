"""
Brain module - Contains core AI processing logic
"""

import re
import webbrowser
from concurrent.futures import ThreadPoolExecutor
import pyautogui
from core.comandos import avisar_nao_encontrado, extrair_app
from core.informacoes import eh_resumo_do_dia, interpretar_noticias, interpretar_tempo
from core.lembretes import interpretar_lembrete
from core.ultimo_comando import interpretar
from services.app_finder import abrir_app
from services.spotify_service import controlar_spotify, buscar_musica
from services.obsidian_service import (
    criar_nota, buscar_notas, abrir_nota,
    aprender_informacao, buscar_aprendizado,
    lembrar_preferencia, salvar_preferencia
)
from services.system_service import controlar_sistema
from services.windows_service import controlar_janela, encerrar_processo_janela
from services.whatsapp_service import controlar_whatsapp
from services.lembretes_service import (
    criar as criar_lembrete, listar as listar_lembretes, cancelar as cancelar_lembrete
)
from services.noticias_service import manchetes
from services.tempo_service import cidade_salva, prever


# ------------------------------------------------------------------
# Gatilhos de memória — qualquer frase que signifique "salve isso"
# ------------------------------------------------------------------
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


# ------------------------------------------------------------------
# Extratores auxiliares
# ------------------------------------------------------------------

_VERBOS_TOCAR = ("tocar|toca|toque|colocar|coloca|coloque|botar|bota|bote|pôr|põe|ponha"
                 "|ouvir|escutar|play")
_RE_PEDIDO_MUSICA = re.compile(rf"\b(?:{_VERBOS_TOCAR}|músicas?|musicas?)\b")
# Palavras que podem vir antes do nome da música sem fazer parte dele
_RE_ANTES_DO_NOME = re.compile(
    rf"(?:(?:{_VERBOS_TOCAR}|abrir|músicas?|musicas?|(?:qualquer|alguma) coisa|qualquer|alguma?|algo"
    r"|e|ou|a|o|as|os|de|da|do|das|dos|uma?|na|no|em|para|pra|por|aí|agora|mim|favor)\b[\s,.!?]*)+"
)
_RE_DEPOIS_DO_NOME = re.compile(r"(?:[\s,]+(?:por favor|pra mim|para mim|aí|agora))+[\s.!?]*$")


# "tocar Legião Urbana" e "coloca uma música" valem mesmo sem dizer "Spotify"
_RE_TOCAR = re.compile(
    r"(?:jarvis,? )?(?:por favor,? )?(?:(?:você )?(?:pode|consegue) |eu quero |quero |queria )?"
    r"(?!.*\b(?:fila|youtube|vídeo|alarme|campainha)\b)"
    rf"(?:(?:tocar|toca|toque)\b|(?:{_VERBOS_TOCAR}) (?:uma |a |umas |minha |a minha )?(?:m[úu]sicas?|playlist)\b"
    # "playlist treino", sem verbo
    r"|(?:a |minha |a minha )?playlist \w)"
)


def extrair_musica(comando):
    """Nome da música pedida, ou None se o pedido não diz qual ("colocar música no Spotify")"""
    texto = re.sub(r"\b(?:(?:no|do|pelo|na) )?spotify\b|\bjarvis\b", " ", comando.lower())
    texto = " ".join(texto.split())
    pedido = _RE_PEDIDO_MUSICA.search(texto)
    if not pedido:
        return None
    nome = _RE_DEPOIS_DO_NOME.sub("", " " + texto[pedido.start():]).strip()
    antes = _RE_ANTES_DO_NOME.match(nome)
    if antes:
        nome = nome[antes.end():]
    return nome.strip(" ,.!?") or None


def extrair_musica_da_fila(comando):
    """Música de "adicionar X na fila do Spotify", sem as palavras do pedido"""
    resto = re.sub(r"\b(?:adicionar|adiciona|adicione|(?:na |à |a )?(?:fila|queue))\b", " ", comando.lower())
    return extrair_musica("tocar " + resto)


_RE_PLAYLIST = re.compile(r"\b(?:playlists?|lista de reprodução|lista de m[uú]sicas)\b")


def extrair_nome_playlist(comando):
    """O nome em "tocar playlist treino" ou "coloca a música treino playlist", ou None"""
    partes = _RE_PLAYLIST.split(comando.lower(), maxsplit=1)
    if len(partes) < 2:
        return None
    depois = re.sub(r"^\s*(?:chamada|com o nome)\b", "", partes[1])
    return extrair_musica("tocar " + depois) or extrair_musica(re.sub(r"\bminhas?\b", "", partes[0]))


def extrair_acao_spotify(comando):
    comando_lower = comando.lower()
    if any(w in comando_lower for w in ["pausar", "pause", "parar"]):
        return "pause", None
    if any(w in comando_lower for w in ["retomar", "continuar", "dar play", "iniciar", "despausar"]):
        return "resume", None
    if any(w in comando_lower for w in ["próxima", "proximo", "pular", "avançar", "next"]):
        return "next", None
    if any(w in comando_lower for w in ["anterior", "voltar", "previous"]):
        return "previous", None
    if "volume" in comando_lower:
        numeros = re.findall(r'\d+', comando_lower)
        return "volume", numeros[0] if numeros else None
    if any(w in comando_lower for w in ["fila", "queue", "adicionar"]):
        return "queue", extrair_musica_da_fila(comando)
    if any(w in comando_lower for w in ["tocando", "atual"]):
        return "current", None
    return None, None


def extrair_titulo_nota(comando):
    comando_lower = comando.lower()
    for trigger in ["criar nota", "nova nota", "criar", "fazer nota"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            for palavra in ["a ", "o ", "uma ", "um ", "de ", "do ", "da ", "sobre ", "no ", "na ", "para "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            depois = depois.replace("obsidian", "").replace("jarvis", "").strip()
            if depois and len(depois) > 2:
                return depois.title()
    return None


def extrair_termo_busca(comando):
    comando_lower = comando.lower()
    for trigger in ["buscar", "procurar", "achar", "abrir nota"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            for palavra in ["por ", "a ", "o ", "uma ", "um ", "de ", "do ", "da ", "sobre ", "no ", "na "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            depois = depois.replace("obsidian", "").replace("jarvis", "").replace("notas", "").strip()
            if depois and len(depois) > 1:
                return depois
    return None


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
                sujeito = partes[0].strip().lstrip("o ").lstrip("a ").lstrip("um ").lstrip("uma ")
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


def extrair_nome(comando):
    comando_lower = comando.lower()
    for trigger in ["meu nome é", "me chamo", "eu sou"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            depois = depois.replace("jarvis", "").strip()
            nome = depois.split(',')[0].split('.')[0].strip()
            if nome and len(nome) > 1:
                return nome.title()
    return None



# ------------------------------------------------------------------
# WhatsApp: separar o pedido de envio do texto da mensagem
# ------------------------------------------------------------------

_RE_ENVIO = re.compile(
    r"\b(?:"
    # "manda (uma) mensagem pro João", "envia um zap para a Ana", "mensagem pra mãe"
    r"(?P<explicito>"
    r"(?:(?:manda|mande|mandar|envia|envie|enviar)\s+(?:(?:um|uma|a)\s+)?(?:mensagem|whatsapp|zap)|mensagem)"
    r"(?:\s+(?:no|pelo)\s+(?:whatsapp|zap))?"
    r"\s+(?:pro|pra|para|ao|à)\b)"
    # "manda mensagem", "mandar um zap no WhatsApp": falta dizer para quem
    r"|(?P<sem_contato>(?:manda|mande|envia|envie|(?P<inf1>mandar|enviar))\s+(?:uma?\s+)?"
    r"(?:mensagem|mensagens|whatsapp|zap)\b)"
    # "fala pro João que...", "manda pra Ana..."
    r"|(?:manda|mande|envia|envie|fala|fale|diz|diga|(?P<inf2>mandar|enviar|falar|dizer))"
    r"\s+(?:pro|pra|para)\b"
    r")"
)

# O que pode vir antes do pedido sem que ele deixe de ser o comando principal
_RE_INICIO_ENVIO = re.compile(
    r"(?:(?:jarvis|por favor|por gentileza|oi|olá|ei|ok|então|agora|bom dia|boa tarde|boa noite"
    r"|você|pode|poderia|consegue|quero|queria|preciso|eu|que"
    r"|(?:abrir|abre|abra) (?:o )?whatsapp|no whatsapp|pelo whatsapp|e)\b[\s,.!?]*)*"
)

# "fala pra mim que horas são", "fala pro Spotify pausar": o destino não é um contato
_DESTINOS_QUE_NAO_SAO_CONTATO = {
    "mim", "que", "quem", "onde", "quando",
    "spotify", "chrome", "navegador", "discord", "obsidian", "google", "vscode",
    "computador", "pc", "sistema", "windows",
    "dormir", "suspender", "hibernar", "desligar", "reiniciar", "bloquear",
}

_RE_SEPARADOR_MENSAGEM = re.compile(
    r" (?:dizendo|falando)(?: que)? | que | com (?:a )?mensagem |: "
)


def _localizar_envio(comando: str):
    """
    Encontra o pedido de envio de mensagem no comando.
    Retorna (match, no_inicio) ou None. no_inicio indica que o pedido é o
    comando principal, e não um trecho no meio de outra frase.
    """
    cmd = comando.lower()
    for m in _RE_ENVIO.finditer(cmd):
        no_inicio = _RE_INICIO_ENVIO.fullmatch(cmd[:m.start()]) is not None
        if (m["inf1"] or m["inf2"]) and not no_inicio:
            continue  # "como é difícil falar para..." não é um pedido
        if not m["explicito"] and not m["sem_contato"]:
            destino = [p for p in re.findall(r"\w+", cmd[m.end():]) if p not in ("o", "a")][:1]
            if not destino or destino[0].isdigit() or destino[0] in _DESTINOS_QUE_NAO_SAO_CONTATO:
                continue
        return m, no_inicio
    return None


def remover_texto_mensagem(comando: str) -> str:
    """
    Devolve só a parte do comando que pode acionar ações. O contato e o texto
    da mensagem ficam de fora, porque são conteúdo ditado pelo usuário.
    """
    envio = _localizar_envio(comando)
    return comando.lower()[:envio[0].end()] if envio else comando


def _separar_contato_e_mensagem(texto: str):
    """Separa "o joão no whatsapp dizendo oi" em ("João", "oi")"""
    # Vale o primeiro separador: os seguintes já fazem parte da mensagem
    partes = _RE_SEPARADOR_MENSAGEM.split(texto, maxsplit=1)
    mensagem = partes[1].strip() if len(partes) > 1 else None

    contato = partes[0].strip(" .,!?")
    contato = re.sub(r"(?:^| )(?:(?:no|pelo|o) )?(?:whatsapp|zap)$", "", contato).strip()
    # Remove artigos do início do contato ("a minha mãe" → "mãe")
    for art in ["a minha ", "o meu ", "minha ", "meu ", "a ", "o "]:
        if contato.startswith(art):
            contato = contato[len(art):]
            break
    return contato.title(), mensagem


def extrair_contato_e_mensagem(comando: str):
    """
    Extrai contato e mensagem de comandos como:
    "manda mensagem pro João dizendo que chego em 10 minutos"
    "mande uma mensagem para minha mãe dizendo oi"
    "fala pra Pedro que vou chegar tarde"
    """
    envio = _localizar_envio(comando)
    if not envio:
        return None, None
    contato, mensagem = _separar_contato_e_mensagem(comando.lower()[envio[0].end():])
    return (None if envio[0]["sem_contato"] else contato), mensagem


def responder_contato_whatsapp(fala: str, mensagem: str | None = None) -> dict:
    """
    Continua o envio com a resposta a "Para quem você quer mandar mensagem?".
    Aceita "João", "pro João", "João dizendo oi" ou o pedido inteiro de novo.
    mensagem é o texto que já tinha sido dito no pedido, se houver.
    """
    envio = _localizar_envio(fala)
    if envio and envio[1]:
        contato, nova = extrair_contato_e_mensagem(fala)
    else:
        nome = re.sub(r"^(?:é )?(?:(?:pro|pra|para|ao|à) )?", "", fala.lower().strip())
        contato, nova = _separar_contato_e_mensagem(nome)
    return _enviar_ou_perguntar(contato, nova or mensagem)


def _processar_envio_whatsapp(comando: str) -> dict:
    return _enviar_ou_perguntar(*extrair_contato_e_mensagem(comando))


def enviar_whatsapp(contato: str, mensagem: str) -> dict:
    r = controlar_whatsapp("enviar", contato=contato, mensagem=mensagem)
    if r.get("confirmar"):
        return {
            "acao": "aguardar",
            "tipo": "whatsapp_confirmar",
            "contato": r["confirmar"],
            "mensagem": mensagem,
            "resposta": r["mensagem"],
        }
    # "envio" permite refazer um pedido que foi montado em mais de uma fala
    return {"acao": "falar", "parametro": "", "resposta": r["mensagem"], "envio": (contato, mensagem)}


def _enviar_ou_perguntar(contato: str | None, mensagem: str | None) -> dict:
    if contato and mensagem:
        # Tudo numa frase — envia direto
        return enviar_whatsapp(contato, mensagem)
    if contato:
        # O WhatsApp só abre quando já houver o que enviar
        return {
            "acao": "aguardar",
            "tipo": "whatsapp_mensagem",
            "contato": contato,
            "resposta": f"Qual mensagem você quer enviar para {contato}?",
        }
    return {
        "acao": "aguardar",
        "tipo": "whatsapp_contato",
        "mensagem": mensagem,
        "resposta": "Para quem você quer mandar mensagem?",
    }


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


def extrair_site(comando):
    comando_lower = comando.lower()
    for trigger in ["entrar no site", "abrir site", "entrar site", "acessar site", "site"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            for palavra in ["o ", "a ", "os ", "as ", "um ", "uma ", "de ", "do ", "da "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            depois = depois.replace("jarvis", "").strip()
            if depois and len(depois) > 1:
                return depois
    return None


def montar_url(site):
    sites_conhecidos = {
        "google": "https://www.google.com",
        "youtube": "https://www.youtube.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "gitlab": "https://gitlab.com",
        "stackoverflow": "https://stackoverflow.com",
        "reddit": "https://www.reddit.com",
        "twitter": "https://twitter.com",
        "facebook": "https://www.facebook.com",
        "instagram": "https://www.instagram.com",
        "linkedin": "https://www.linkedin.com",
        "netflix": "https://www.netflix.com",
        "amazon": "https://www.amazon.com.br",
        "mercadolivre": "https://www.mercadolivre.com.br",
        "g1": "https://g1.globo.com",
        "uol": "https://www.uol.com.br",
        "chatgpt": "https://chat.openai.com",
        "chat gpt": "https://chat.openai.com",
        "gpt": "https://chat.openai.com",
        "claude": "https://claude.ai",
        "bing": "https://www.bing.com",
        "yahoo": "https://br.yahoo.com",
        "twitch": "https://www.twitch.tv",
        "discord": "https://discord.com",
        "telegram": "https://web.telegram.org",
        "whatsapp": "https://web.whatsapp.com",
        "spotify": "https://open.spotify.com",
        "deezer": "https://www.deezer.com",
        "soundcloud": "https://soundcloud.com",
    }
    site_lower = site.lower().strip()
    if site_lower.startswith(("http://", "https://", "www.")):
        return site_lower if site_lower.startswith("http") else "https://" + site_lower
    for nome, url in sites_conhecidos.items():
        if nome in site_lower:
            return url
    site_limpo = re.sub(r'[^a-z0-9]', '', site_lower)
    return f"https://www.{site_limpo}.com"


# ------------------------------------------------------------------
# Contexto do Obsidian para a IA
# ------------------------------------------------------------------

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


# ------------------------------------------------------------------
# Encerrar o Jarvis — só quando a frase inteira é o comando.
# "desligar" no meio de outra frase (ex: uma mensagem) não pode fechar o app.
# ------------------------------------------------------------------
_COMANDO_ENCERRAR = re.compile(
    r"(jarvis )?(por favor )?(pode )?"
    r"(encerrar|encerra|encerre|desligar|desliga|desligue|goodbye)"
    r"( (o )?(jarvis|sistema|assistente))?( agora)?( por favor)?"
)


def eh_comando_encerrar(comando: str) -> bool:
    texto = " ".join(re.sub(r"[.,!?]", " ", comando.lower()).split())
    return _COMANDO_ENCERRAR.fullmatch(texto) is not None


# ------------------------------------------------------------------
# Processador principal
# ------------------------------------------------------------------

def _abrir_e_avisar(app: str, nome: str) -> dict:
    """Abre o app e só diz que abriu se deu certo"""
    resposta = f"Abrindo {nome}" if abrir_app(app) else avisar_nao_encontrado(nome)
    return {"acao": "falar", "parametro": "", "resposta": resposta}


def _falar(resposta: str) -> dict:
    return {"acao": "falar", "parametro": "", "resposta": resposta}


def tratar_lembrete(pedido, comando: str) -> dict:
    """Cria, lista ou cancela; se faltar a hora, pergunta"""
    if pedido.acao == "listar":
        return _falar(listar_lembretes())
    if pedido.acao == "cancelar":
        return _falar(cancelar_lembrete(pedido.tipo, pedido.texto))
    if pedido.acao == "falta_hora":
        pergunta = "De quanto tempo?" if pedido.tipo == "timer" else "Para que horas?"
        return {"acao": "aguardar", "tipo": "lembrete_hora", "mensagem": comando, "resposta": pergunta}
    return _falar(criar_lembrete(pedido))


def _resumo_do_dia() -> dict:
    """Hora, tempo, lembretes de hoje e manchetes. Tempo e notícias são buscados juntos"""
    with ThreadPoolExecutor() as buscas:
        tempo = buscas.submit(prever) if cidade_salva() else None
        noticias = buscas.submit(manchetes, None, 3)
        partes = [
            controlar_sistema("hora_data")["mensagem"],
            tempo.result() if tempo else "",
            listar_lembretes(so_hoje=True) or "Você não tem lembretes para hoje.",
            noticias.result(),
        ]
    if not tempo:
        partes.append("Diga previsão do tempo para eu saber sua cidade e incluir o clima aqui.")
    return _falar(" ".join(p for p in partes if p))


def _informar(comando: str) -> dict | None:
    """Resumo do dia, notícias ou previsão do tempo, se for um desses pedidos"""
    if eh_resumo_do_dia(comando):
        return _resumo_do_dia()
    noticias = interpretar_noticias(comando)
    if noticias:
        return _falar(manchetes(noticias[0]))
    tempo = interpretar_tempo(comando)
    if tempo:
        cidade, dia = tempo
        if cidade or cidade_salva():
            return _falar(prever(cidade, dia))
        return {"acao": "aguardar", "tipo": "tempo_cidade", "mensagem": comando,
                "resposta": "Em qual cidade você mora?"}
    return None


def processar_comando(comando):
    """
    Processa o comando antes de enviar à IA.
    Retorna um dict de resultado ou None (para a IA processar).
    """
    # ── 0. WHATSAPP — antes de tudo, para o texto da mensagem não ser
    #       confundido com outro comando ("... dizendo que vou dormir")
    envio = _localizar_envio(comando)
    if envio and envio[1]:
        return _processar_envio_whatsapp(comando)

    # Se o pedido de envio está no meio da frase, os gatilhos abaixo só
    # enxergam o que vem antes do contato e da mensagem
    comando_lower = remover_texto_mensagem(comando).lower()

    # ── 0. ENCERRAR — antes de "fechar app", que trataria "encerrar o jarvis"
    #    como um processo do Windows a ser finalizado
    if eh_comando_encerrar(comando):
        return {"acao": "encerrar", "parametro": "", "resposta": ""}

    # ── 0. PEDIDOS ANTERIORES — "você não fez o último comando que eu pedi",
    #    "volta para a música que eu pedi". Quem guarda os pedidos é main.py
    # Só a parte que pode acionar ações: o texto de uma mensagem não é um pedido
    intencao = interpretar(comando_lower)
    if intencao:
        return {"acao": intencao, "parametro": "", "resposta": ""}

    # ── 0. LEMBRETES E INFORMAÇÕES — antes da memória ("me lembra que...") e
    #    dos outros comandos, que poderiam agir pelo texto do lembrete
    lembrete = interpretar_lembrete(comando)
    if lembrete:
        return tratar_lembrete(lembrete, comando)
    informacao = _informar(comando)
    if informacao:
        return informacao

    # ── 1. MEMÓRIA — gatilhos amplos ─────────────────────────────────
    resultado_memoria = None
    if _detectar_gatilho_memoria(comando_lower)[0]:
        resultado_memoria = extrair_informacao_aprendizado(comando)
    if resultado_memoria:
        categoria, conteudo = resultado_memoria
        aprender_informacao(categoria, conteudo)
        print(f"[Obsidian] ✅ Salvo em '{categoria}': {conteudo}")
        return {"acao": "falar", "parametro": "", "resposta": f"Anotado. Vou lembrar que {conteudo}."}

    # ── 2. PADRÃO "X chama Y" / "X é Y" ─────────────────────────────
    # Ignora se o comando tem palavras de ação (música, spotify, abrir, etc.)
    _PALAVRAS_ACAO = ["spotify", "música", "musica", "tocar", "play", "colocar",
                      "abrir", "abre", "chrome", "discord", "vscode", "site",
                      "volume", "brilho", "screenshot", "desligar", "reiniciar"]
    # Perguntas com "é" não devem ser salvas como fato
    _PERGUNTAS_COM_E = ["que dia é", "que horas é", "qual é", "o que é",
                        "como é", "onde é", "quando é", "quem é", "por que é",
                        "quanto é", "que dia", "que horas", "você é", "jarvis é"]
    _tem_acao = any(p in comando_lower for p in _PALAVRAS_ACAO)
    _eh_pergunta = any(p in comando_lower for p in _PERGUNTAS_COM_E) or comando_lower.startswith(("que ", "qual ", "como ", "onde ", "quando ", "quem ", "por que ", "quanto "))

    if not _tem_acao and not _eh_pergunta and any(w in comando_lower for w in ["chama", " é ", "se chama"]):
        info = extrair_informacao_padrao(comando)
        if info:
            aprender_informacao("fatos", info)
            print(f"[Obsidian] ✅ Fato salvo: {info}")
            return {"acao": "falar", "parametro": "", "resposta": f"Aprendi que {info}"}

    # ── 3. FECHAR APP — deve vir antes dos blocos de abrir ──────────
    _GATILHOS_FECHAR = ["fechar ", "fecha ", "feche ", "encerrar o ", "encerra o ",
                        "fechar o ", "fecha o ", "feche o "]
    # Normaliza acentos para comparação (ex: "ópera" → "opera")
    import unicodedata as _ud
    def _norm(t):
        return ''.join(c for c in _ud.normalize('NFD', t) if _ud.category(c) != 'Mn').lower()
    _cmd_norm = _norm(comando_lower)

    if any(g in _cmd_norm for g in _GATILHOS_FECHAR):
        # Extrai o nome do app (usa versão normalizada)
        _app_fechar = _cmd_norm
        for g in _GATILHOS_FECHAR + ["janela", "app ", "aplicativo", "programa", "o ", "a "]:
            _app_fechar = _app_fechar.replace(g, " ")
        _app_fechar = " ".join(_app_fechar.split()).strip(".,!? ")

        # Mapeia nomes amigáveis → nome do processo (sem .exe)
        _mapa_fechar = {
            "explorador de arquivos": "explorer",
            "explorador": "explorer",
            "files": "explorer",
            "arquivos": "explorer",
            "chrome": "chrome",
            "navegador": "chrome",
            "opera gx": "opera",
            "opera": "opera",
            "firefox": "firefox",
            "edge": "msedge",
            "spotify": "spotify",
            "discord": "discord",
            "vscode": "code",
            "visual studio code": "code",
            "notepad": "notepad",
            "bloco de notas": "notepad",
            "obsidian": "obsidian",
            "paint": "mspaint",
            "calculadora": "calculator",
            "calculator": "calculator",
            "teams": "teams",
            "zoom": "zoom",
            "steam": "steam",
            "word": "winword",
            "excel": "excel",
            "powerpoint": "powerpnt",
            "vlc": "vlc",
            "telegram": "telegram",
            "whatsapp": "whatsapp",
        }
        _nome_processo = _mapa_fechar.get(_app_fechar, _app_fechar) if _app_fechar else None

        if not _app_fechar or _app_fechar in ("", "gx"):
            # "fechar janela" sem nome → fecha janela ativa
            r = controlar_janela("fechar", None)
        else:
            # Para apps: mata o processo diretamente (nunca fecha pela janela para evitar fechar aba errada)
            sucesso, msg = encerrar_processo_janela(_nome_processo or _app_fechar)
            r = {"sucesso": sucesso, "mensagem": msg}
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    # ── 3b. NOME DO USUÁRIO ───────────────────────────────────────────
    if any(w in comando_lower for w in ["meu nome é", "me chamo", "eu sou"]):
        nome = extrair_nome(comando)
        if nome:
            salvar_preferencia("usuario", "nome", nome)
            return {"acao": "falar", "parametro": "", "resposta": f"Prazer, {nome}! Vou lembrar seu nome."}

    # ── 4. TUDO QUE SEI SOBRE O USUÁRIO ──────────────────────────────
    _GATILHOS_SOBRE_MIM = [
        "o que você sabe sobre mim", "o que você já sabe sobre mim",
        "o que você lembra de mim", "o que você já lembra de mim",
        "o que você aprendeu sobre mim", "o que você já aprendeu sobre mim",
        "o que sabe sobre mim", "o que lembra de mim",
        "me conta o que sabe", "me fala o que sabe",
        "o que você sabe de mim", "me descreva",
        "o que você conhece sobre mim",
    ]
    if any(g in comando_lower for g in _GATILHOS_SOBRE_MIM):
        tudo = buscar_aprendizado()
        if tudo:
            resposta = "Aqui está tudo que sei sobre você: " + "; ".join(tudo)
        else:
            resposta = "Ainda não aprendi nada sobre você. Me conte algo!"
        return {"acao": "falar", "parametro": "", "resposta": resposta}

    # ── 5. CONSULTAR O QUE APRENDEU SOBRE UM TEMA ────────────────────
    if any(w in comando_lower for w in ["o que você sabe sobre", "me fale sobre", "o que você lembra de", "o que você aprendeu sobre"]):
        termo = extrair_termo_aprendizado(comando)
        if termo:
            resultados = buscar_aprendizado(termo=termo)
            if resultados:
                return {"acao": "falar", "parametro": "", "resposta": f"Sei que: {'; '.join(resultados[:3])}"}
            return {"acao": "falar", "parametro": "", "resposta": f"Não tenho informações sobre '{termo}'"}

    # ── 6. CONSULTAR PREFERÊNCIAS ─────────────────────────────────────
    if any(w in comando_lower for w in ["quem sou eu", "qual meu nome", "o que eu gosto", "meu favorito", "minha preferência"]):
        preferencias = lembrar_preferencia("usuario")
        if preferencias:
            infos = [f"{k}: {v}" for k, v in preferencias.items()]
            return {"acao": "falar", "parametro": "", "resposta": f"Lembro que: {', '.join(infos)}"}

    # ── 6. SPOTIFY ────────────────────────────────────────────────────
    pede_para_tocar = _RE_TOCAR.match(comando_lower)
    if "spotify" in comando_lower or pede_para_tocar:
        # O nome da música pode ter palavras como "voltar" ou "parar"
        nome = (extrair_nome_playlist(comando) or extrair_musica(comando)) if pede_para_tocar else None
        if nome and not re.match(r"(?:próxima|proxima|anterior)\b", nome):
            acao, parametro = None, None
        else:
            acao, parametro = extrair_acao_spotify(comando)
        if acao:
            resultado = controlar_spotify(acao, parametro)
            return {"acao": "falar", "parametro": "", "resposta": resultado["mensagem"]}
        # Músicas curtidas
        if any(w in comando_lower for w in ["curtidas", "favoritas", "favoritos", "liked", "curtidos", "que eu curti", "que curtei"]):
            resultado = controlar_spotify("liked")
            return {"acao": "falar", "parametro": "", "resposta": resultado["mensagem"]}

        # Playlist específica
        if _RE_PLAYLIST.search(comando_lower):
            playlist = extrair_nome_playlist(comando)
            resultado = controlar_spotify("playlist", playlist)
            # "playlist" permite voltar a ela depois ("volta para a playlist anterior")
            return {"acao": "falar", "parametro": "", "resposta": resultado["mensagem"], "playlist": playlist}
        if _RE_PEDIDO_MUSICA.search(comando_lower):
            musica = extrair_musica(comando)
            # Sem dizer qual música, continua a última que estava no Spotify
            resultado = buscar_musica(musica) if musica else controlar_spotify("play")
            # "musica" permite voltar a ela depois ("volta para a música que eu pedi")
            return {"acao": "falar", "parametro": "", "resposta": resultado["mensagem"], "musica": musica}
        return _abrir_e_avisar("spotify", "Spotify")

    # ── 7. PESQUISA / SITES ──────────────────────────────────────────
    # Pesquisa no Google
    _gatilhos_pesquisa = ["pesquisar no google", "pesquisa no google", "buscar no google",
                          "busca no google", "procurar no google", "pesquisar sobre",
                          "pesquisa sobre", "googlar", "googlear"]
    if any(g in comando_lower for g in _gatilhos_pesquisa):
        # Extrai o termo de pesquisa removendo o gatilho
        termo_pesquisa = comando.lower()
        for g in _gatilhos_pesquisa:
            termo_pesquisa = termo_pesquisa.replace(g, "").strip()
        termo_pesquisa = termo_pesquisa.strip(".,!? ")
        if termo_pesquisa:
            import urllib.parse
            url = f"https://www.google.com/search?q={urllib.parse.quote(termo_pesquisa)}"
            webbrowser.open(url)
            return {"acao": "falar", "parametro": "", "resposta": f"Pesquisando '{termo_pesquisa}' no Google"}
        else:
            webbrowser.open("https://www.google.com")
            return {"acao": "falar", "parametro": "", "resposta": "Abrindo o Google"}

    # Abrir sites diretos
    if any(w in comando_lower for w in ["entrar no site", "abrir site", "entrar site", "acessar site"]):
        site = extrair_site(comando)
        if site:
            webbrowser.open(montar_url(site))
            return {"acao": "falar", "parametro": "", "resposta": f"Abrindo {site}"}

    # ── 8. CONTROLES DE MÍDIA ─────────────────────────────────────────
    if any(w in comando_lower for w in ["pausar música", "pausar tudo", "pause a música"]):
        pyautogui.press('playpause')
        return {"acao": "falar", "parametro": "", "resposta": "Reprodução pausada"}
    if any(w in comando_lower for w in ["retomar música", "continuar música", "dar play"]):
        pyautogui.press('playpause')
        return {"acao": "falar", "parametro": "", "resposta": "Reprodução retomada"}
    if any(w in comando_lower for w in ["próxima música", "pular música", "avançar música"]):
        pyautogui.press('nexttrack')
        return {"acao": "falar", "parametro": "", "resposta": "Próxima música"}
    if any(w in comando_lower for w in ["música anterior", "voltar música"]):
        pyautogui.press('prevtrack')
        return {"acao": "falar", "parametro": "", "resposta": "Música anterior"}

    # ── 9. APLICATIVOS ────────────────────────────────────────────────
    # Antes do VS Code, que atende qualquer frase com "code"
    if extrair_app(comando_lower) == "Claude Code":
        return _abrir_e_avisar("claude code", "Claude Code")
    if "discord" in comando_lower:
        return _abrir_e_avisar("discord", "Discord")
    if any(w in comando_lower for w in ["chrome", "navegador", "browser"]):
        return _abrir_e_avisar("chrome", "Chrome")
    if any(w in comando_lower for w in ["vscode", "visual studio", "code"]):
        return _abrir_e_avisar("vscode", "Visual Studio Code")
    if any(w in comando_lower for w in ["calc", "calculadora"]):
        return _abrir_e_avisar("calculator", "Calculadora")
    if any(w in comando_lower for w in ["notepad", "bloco de notas"]):
        return _abrir_e_avisar("notepad", "Notepad")
    if any(w in comando_lower for w in ["explorer", "arquivos", "files"]):
        return _abrir_e_avisar("explorer", "Explorador de Arquivos")
    if any(w in comando_lower for w in ["paint", "pintura"]):
        return _abrir_e_avisar("paint", "Paint")

    # ── 10. OBSIDIAN ──────────────────────────────────────────────────
    if "obsidian" in comando_lower:
        if any(w in comando_lower for w in ["abrir", "iniciar", "entrar"]):
            return _abrir_e_avisar("obsidian", "Obsidian")
        if any(w in comando_lower for w in ["nova nota", "criar nota", "criar"]):
            titulo = extrair_titulo_nota(comando)
            if titulo:
                sucesso, msg = criar_nota(titulo)
                if sucesso:
                    abrir_app("obsidian")
                    return {"acao": "falar", "parametro": "", "resposta": f"Nota '{titulo}' criada!"}
                return {"acao": "falar", "parametro": "", "resposta": msg}
            return _abrir_e_avisar("obsidian", "Obsidian para criar nova nota")
        if any(w in comando_lower for w in ["buscar", "procurar", "achar", "abrir nota"]):
            termo = extrair_termo_busca(comando)
            if termo:
                resultados = buscar_notas(termo)
                qtd = len(resultados)
                msg = f"Encontradas {qtd} nota(s) sobre '{termo}'" if qtd else f"Nenhuma nota encontrada sobre '{termo}'"
                return {"acao": "falar", "parametro": "", "resposta": msg}
        return _abrir_e_avisar("obsidian", "Obsidian")

    # ── 11. COMANDOS DE SISTEMA ──────────────────────────────────────

    # Screenshot — ANTES do brilho para "tela" não conflitar
    _gatilhos_screenshot = [
        "screenshot", "captura de tela", "printscreen",
        "tire um print", "tira um print", "tire o print", "tira o print",
        "tirar print", "tirar um print", "fazer print", "faz um print",
        "foto da tela", "tire uma foto da tela", "tira uma foto da tela",
        "fotografar a tela", "capturar tela", "capturar a tela",
    ]
    if any(g in comando_lower for g in _gatilhos_screenshot):
        r = controlar_sistema("screenshot")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    # Volume
    if "volume" in comando_lower:
        numeros = re.findall(r"\d+", comando_lower)
        # "para X%", "em X%", "para X", "em X" → sempre DEFINIR, independente de "aumentar"
        _define_forcado = any(p in comando_lower for p in ["para ", "em ", "coloca", "deixa", "definir", "definir para", "vai para"])
        if any(w in comando_lower for w in ["mutar", "mudo", "silencio", "silêncio", "sem som"]):
            r = controlar_sistema("volume_mutar")
        elif any(w in comando_lower for w in ["qual", "quanto", "ver", "status", "atual"]):
            r = controlar_sistema("volume_obter")
        elif numeros and _define_forcado:
            # "aumentar volume para 80%" → definir para 80, não somar 80
            r = controlar_sistema("volume_definir", numeros[0])
        elif numeros:
            if any(w in comando_lower for w in ["aumentar", "subir", "mais alto", "sobe", "aumenta"]):
                r = controlar_sistema("volume_aumentar", numeros[0])
            elif any(w in comando_lower for w in ["diminuir", "baixar", "mais baixo", "desce", "diminui"]):
                r = controlar_sistema("volume_diminuir", numeros[0])
            else:
                r = controlar_sistema("volume_definir", numeros[0])
        elif any(w in comando_lower for w in ["aumentar", "subir", "mais alto", "sobe", "aumenta"]):
            r = controlar_sistema("volume_aumentar", None)
        elif any(w in comando_lower for w in ["diminuir", "baixar", "mais baixo", "desce", "diminui"]):
            r = controlar_sistema("volume_diminuir", None)
        else:
            r = controlar_sistema("volume_obter")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    # Brilho — "tela" só aqui, nunca confunde com screenshot
    if any(w in comando_lower for w in ["brilho", "iluminacao", "iluminação"]):
        numeros = re.findall(r"\d+", comando_lower)
        if numeros:
            if any(w in comando_lower for w in ["aumentar", "mais", "subir", "sobe"]):
                r = controlar_sistema("brilho_aumentar", numeros[0])
            elif any(w in comando_lower for w in ["diminuir", "baixar", "menos", "desce"]):
                r = controlar_sistema("brilho_diminuir", numeros[0])
            else:
                r = controlar_sistema("brilho_definir", numeros[0])
        elif any(w in comando_lower for w in ["aumentar", "mais", "subir", "sobe", "aumenta"]):
            r = controlar_sistema("brilho_aumentar", None)
        elif any(w in comando_lower for w in ["diminuir", "baixar", "menos", "desce", "diminui"]):
            r = controlar_sistema("brilho_diminuir", None)
        else:
            r = controlar_sistema("brilho_obter")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Hora e data

    if any(w in comando_lower for w in ["que horas", "qual hora", "que dia", "qual data", "que dia é hoje", "data de hoje"]):

        r = controlar_sistema("hora_data")

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Info do sistema

    if any(w in comando_lower for w in ["como está o sistema", "status do sistema", "uso da cpu", "uso de memória", "uso de memoria", "bateria"]):

        r = controlar_sistema("info_sistema")

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Desligar

    if any(w in comando_lower for w in ["desligar o computador", "desligar pc", "desligue o pc", "desligue o computador"]):

        numeros = re.findall(r"\d+", comando_lower)

        delay = numeros[0] if numeros else 10

        r = controlar_sistema("desligar", delay)

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Reiniciar

    if any(w in comando_lower for w in ["reiniciar o computador", "reiniciar pc", "reinicie o pc", "reiniciar sistema"]):

        r = controlar_sistema("reiniciar")

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Cancelar desligamento

    if any(w in comando_lower for w in ["cancelar desligamento", "cancela o desligamento", "não desligue", "nao desligue"]):

        r = controlar_sistema("cancelar_desligamento")

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Suspender

    if any(w in comando_lower for w in ["suspender", "modo sleep", "dormir", "hibernar"]):

        r = controlar_sistema("suspender")

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # Bloquear tela

    if any(w in comando_lower for w in ["bloquear tela", "bloquear pc", "bloquear", "travar tela"]):

        r = controlar_sistema("bloquear")

        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}



    # ── 11. CONTROLE DE JANELAS ──────────────────────────────────────

    def _extrair_app_janela(cmd):
        remover = ["minimizar", "maximizar", "restaurar", "fechar", "abrir", "focar",
                   "trocar para", "mudar para", "ir para", "a janela", "o app",
                   "o aplicativo", "janela do", "app do", "a aba", "a tela",
                   "forçar", "forçado", "encerrar", "matar", "forcar"]
        resultado = cmd
        for r in remover:
            resultado = resultado.replace(r, "")
        return resultado.strip().strip(".,!? ") or None

    if any(w in comando_lower for w in ["minimizar", "minimiza"]):
        app = _extrair_app_janela(comando_lower)
        r = controlar_janela("minimizar", app)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["maximizar", "maximiza"]):
        app = _extrair_app_janela(comando_lower)
        r = controlar_janela("maximizar", app)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["restaurar janela", "restaura janela", "tamanho normal"]):
        app = _extrair_app_janela(comando_lower)
        r = controlar_janela("restaurar", app)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["fechar janela", "fecha janela", "fechar o app",
                                         "fechar a janela", "fechar app", "fecha app"]):
        app = _extrair_app_janela(comando_lower)
        r = controlar_janela("fechar", app)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["alt tab", "próxima janela", "proxima janela",
                                         "trocar janela", "alternar janela"]):
        r = controlar_janela("alternar")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["minimizar tudo", "minimiza tudo",
                                         "mostrar area de trabalho", "mostrar área de trabalho",
                                         "área de trabalho", "area de trabalho"]):
        r = controlar_janela("minimizar_tudo")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["quais apps estão abertos", "quais janelas estão abertas",
                                         "o que está aberto", "apps abertos", "janelas abertas",
                                         "o que tenho aberto", "listar janelas", "listar apps",
                                         "mostrar aplicativos", "mostrar apps", "mostrar janelas",
                                         "aplicativos abertos", "quais programas", "programas abertos"]):
        r = controlar_janela("listar")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["forçar fechar", "forçar encerrar", "matar processo",
                                         "forcar fechar", "forcar encerrar"]):
        app = _extrair_app_janela(comando_lower)
        r = controlar_janela("encerrar", app)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["configurações do windows", "configuracoes do windows",
                                         "abrir configurações", "abrir configuracoes"]):
        r = controlar_janela("configuracoes")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    if any(w in comando_lower for w in ["gerenciador de tarefas", "task manager"]):
        r = controlar_janela("gerenciador_tarefas")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    # ── WHATSAPP ─────────────────────────────────────────────────────
    _GATILHOS_WA_ABRIR = [
        "abrir whatsapp", "abre whatsapp", "abrir o whatsapp",
        "abre o whatsapp", "iniciar whatsapp", "abra o whatsapp",
    ]

    if envio:
        return _processar_envio_whatsapp(comando)

    if any(g in comando_lower for g in _GATILHOS_WA_ABRIR):
        r = controlar_whatsapp("abrir")
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    # ── QUALQUER OUTRO APLICATIVO ─────────────────────────────────────
    # Se não achar, a IA ainda pode reconhecer um site ou um nome mal transcrito
    app = extrair_app(comando_lower)
    if app and abrir_app(app):
        return {"acao": "falar", "parametro": "", "resposta": f"Abrindo {app}"}

    # Nenhum comando rápido detectado → vai para a IA
    return None


# ------------------------------------------------------------------
# Teste local
# ------------------------------------------------------------------
def testar_extracao():
    testes = [
        "eu quero que lembre que eu estudo na USP de São Carlos faço engenharia da computação",
        "lembre-se que eu gosto de pizza",
        "quero que você guarde que moro em São Paulo",
        "preciso que lembre que trabalho na Google",
        "lembra que meu nome é Leonardo",
        "tocar música no spotify metallica enter sandman",
    ]
    print("=" * 55)
    print("  Teste de Extração")
    print("=" * 55)
    for cmd in testes:
        r = extrair_informacao_aprendizado(cmd)
        musica = extrair_musica(cmd)
        print(f"\nComando : {cmd}")
        print(f"Memória : {r}")
        print(f"Música  : {musica}")


if __name__ == "__main__":
    testar_extracao()