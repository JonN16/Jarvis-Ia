"""Spotify e teclas de mídia"""

import re

import pyautogui

from core.conversa import pergunta_o_que_toca
from core.rapidos.respostas import abrir_e_avisar, dizer
from services.spotify_service import buscar_musica, controlar_spotify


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


def pede_musica(texto: str) -> bool:
    """Se a frase é mesmo sobre o que tocar, e não só cita o Spotify"""
    return pergunta_o_que_toca(texto) or _RE_TOCAR.match(texto) is not None


def controlar_musica(comando, texto):
    """Pedidos que citam o Spotify ou pedem para tocar algo"""
    if pergunta_o_que_toca(texto):
        return dizer(controlar_spotify("current", None)["mensagem"])
    pede_para_tocar = _RE_TOCAR.match(texto)
    if "spotify" in texto or pede_para_tocar:
        # O nome da música pode ter palavras como "voltar" ou "parar"
        nome = (extrair_nome_playlist(comando) or extrair_musica(comando)) if pede_para_tocar else None
        if nome and not re.match(r"(?:próxima|proxima|anterior)\b", nome):
            acao, parametro = None, None
        else:
            acao, parametro = extrair_acao_spotify(comando)
        if acao:
            resultado = controlar_spotify(acao, parametro)
            return dizer(resultado["mensagem"])
        # Músicas curtidas
        if any(w in texto for w in ["curtidas", "favoritas", "favoritos", "liked", "curtidos", "que eu curti", "que curtei"]):
            resultado = controlar_spotify("liked")
            return dizer(resultado["mensagem"])

        # Playlist específica
        if _RE_PLAYLIST.search(texto):
            playlist = extrair_nome_playlist(comando)
            resultado = controlar_spotify("playlist", playlist)
            # "playlist" permite voltar a ela depois ("volta para a playlist anterior")
            return {"acao": "falar", "parametro": "", "resposta": resultado["mensagem"], "playlist": playlist}
        if _RE_PEDIDO_MUSICA.search(texto):
            musica = extrair_musica(comando)
            # Sem dizer qual música, continua a última que estava no Spotify
            resultado = buscar_musica(musica) if musica else controlar_spotify("play")
            # "musica" permite voltar a ela depois ("volta para a música que eu pedi")
            return {"acao": "falar", "parametro": "", "resposta": resultado["mensagem"], "musica": musica}
        return abrir_e_avisar("spotify", "Spotify")


def teclas_de_midia(comando, texto):
    """Pausar e trocar de música em qualquer programa"""
    if any(w in texto for w in ["pausar música", "pausar tudo", "pause a música"]):
        pyautogui.press('playpause')
        return dizer("Reprodução pausada")
    if any(w in texto for w in ["retomar música", "continuar música", "dar play"]):
        pyautogui.press('playpause')
        return dizer("Reprodução retomada")
    if any(w in texto for w in ["próxima música", "pular música", "avançar música"]):
        pyautogui.press('nexttrack')
        return dizer("Próxima música")
    if any(w in texto for w in ["música anterior", "voltar música"]):
        pyautogui.press('prevtrack')
        return dizer("Música anterior")
