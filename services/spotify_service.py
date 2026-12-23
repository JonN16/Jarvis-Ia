"""
Spotify Service - Controla o Spotify pela API oficial, sem mostrar a janela.

Exige conta Premium e a conexão feita uma vez com conectar_spotify.py. A música
sai pelo aplicativo do Spotify, que é aberto minimizado se estiver fechado.
"""

import os
import random
import re
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import requests
import spotipy
from dotenv import load_dotenv
from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyOauthError, SpotifyPKCE

from services.spotify_janela import abrir_minimizado, esta_aberto

_PASTA = Path(__file__).resolve().parent.parent
ARQUIVO_ENV = _PASTA / ".env"
_ARQUIVO_TOKEN = _PASTA / ".spotify_cache"

# Precisa ser igual ao cadastrado no painel do Spotify
REDIRECT_URI = "http://127.0.0.1:8888/callback"
_PERMISSOES = ("user-read-playback-state user-modify-playback-state "
               "user-library-read playlist-read-private")

# Tempos em segundos
_ESPERA_ABRIR = 25
_ESPERA_JA_ABERTO = 5
_INTERVALO = 1

load_dotenv(ARQUIVO_ENV)


class ErroSpotify(Exception):
    """Falha com uma explicação pronta para ser falada"""


# ------------------------------------------------------------------
# Conexão
# ------------------------------------------------------------------

def criar_autenticacao(client_id: str) -> SpotifyPKCE:
    # Com PKCE basta o Client ID, que não é secreto: nenhuma senha fica guardada
    return SpotifyPKCE(
        client_id=client_id,
        redirect_uri=REDIRECT_URI,
        scope=_PERMISSOES,
        cache_handler=CacheFileHandler(cache_path=str(_ARQUIVO_TOKEN)),
        requests_timeout=10,
    )


def criar_cliente(autenticacao: SpotifyPKCE) -> spotipy.Spotify:
    # Sem repetições: no limite de uso, a biblioteca ficaria parada esperando
    return spotipy.Spotify(auth_manager=autenticacao, requests_timeout=10, retries=0, status_retries=0)


def _conectar() -> spotipy.Spotify:
    client_id = os.getenv("SPOTIFY_CLIENT_ID", "")
    if client_id in ("", "seu_client_id_aqui"):
        raise ErroSpotify("Sua conta do Spotify ainda não está conectada. Rode o conectar spotify uma vez.")
    autenticacao = criar_autenticacao(client_id)
    try:
        # Confere antes de usar: sem token salvo, a biblioteca abriria o navegador
        token = autenticacao.validate_token(autenticacao.cache_handler.get_cached_token())
    except SpotifyOauthError as e:
        print(f"[Spotify] Autorização recusada: {e}")
        token = None
    if not token:
        raise ErroSpotify("A autorização do Spotify venceu ou não foi feita. Rode o conectar spotify de novo.")
    return criar_cliente(autenticacao)


# ------------------------------------------------------------------
# Onde a música toca
# ------------------------------------------------------------------

def _achar_este_pc(sp) -> str | None:
    aparelhos = [a for a in sp.devices()["devices"] if a["id"] and not a["is_restricted"]]
    nome_pc = os.environ.get("COMPUTERNAME", "").lower()
    for aparelho in aparelhos:
        if nome_pc and aparelho["name"].lower() == nome_pc:
            return aparelho["id"]
    computadores = [a["id"] for a in aparelhos if a["type"] == "Computer"]
    return computadores[0] if computadores else None


def _este_pc(sp) -> str:
    """ID do Spotify deste computador, abrindo o aplicativo minimizado se preciso"""
    aparelho = _achar_este_pc(sp)
    if aparelho:
        return aparelho

    espera = _ESPERA_JA_ABERTO
    if not esta_aberto():
        if not abrir_minimizado():
            raise ErroSpotify("Não encontrei o Spotify instalado neste computador.")
        espera = _ESPERA_ABRIR
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        time.sleep(_INTERVALO)
        aparelho = _achar_este_pc(sp)
        if aparelho:
            return aparelho
    raise ErroSpotify("O Spotify está aberto, mas não respondeu. Confira se ele está com a sua conta e com internet.")


def _iniciar(sp, **o_que):
    """Toca neste PC. O que tocar segue os parâmetros de start_playback"""
    aparelho = _este_pc(sp)
    for ultima in (False, False, True):
        try:
            return sp.start_playback(device_id=aparelho, **o_que)
        except spotipy.SpotifyException as e:
            # Recém-aberto, o aplicativo aparece na lista antes de aceitar comandos
            if ultima or e.http_status not in (404, 500, 502, 503):
                raise
            time.sleep(_INTERVALO)


# ------------------------------------------------------------------
# Ações
# ------------------------------------------------------------------

def _simplificar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    return " ".join(re.findall(r"\w+", "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")))


_SEM_PESO = set("a o as os e de da do das dos na no em um uma que eu me the of and to in la el y".split())


def _parecidas(a: str, b: str) -> bool:
    return SequenceMatcher(None, a, b).ratio() >= 0.75


def _sem_enfeite(texto: str) -> str:
    """Só as palavras que contam, sem "de", "o", "uma"..."""
    todas = _simplificar(texto).split()
    return " ".join([p for p in todas if p not in _SEM_PESO] or todas)


def _semelhanca(a: str, b: str) -> float:
    return SequenceMatcher(None, _sem_enfeite(a), _sem_enfeite(b)).ratio()


def _palavras_achadas(pedido: str, texto: str) -> tuple[int, int]:
    """
    Quantas palavras do pedido aparecem no texto, e quantas eram. Aceita
    pequenas diferenças, porque a voz troca letras ("metálica" por "Metallica").
    """
    palavras = _sem_enfeite(pedido).split()
    no_texto = _simplificar(texto).split()
    return sum(any(_parecidas(p, t) for t in no_texto) for p in palavras), len(palavras)


def _descrever(musica: dict) -> str:
    artistas = musica.get("artists")  # podcasts não têm artista
    return f"{musica['name']}, de {artistas[0]['name']}" if artistas else musica["name"]


def _tocando_agora(sp) -> dict | None:
    """O que está tocando em qualquer aparelho, ou None"""
    estado = sp.current_playback()
    return estado if estado and estado["is_playing"] else None


def _escolher_musica(musicas: list, nome: str) -> dict:
    """
    A primeira música que tem algo do que foi pedido. O Spotify sempre devolve
    alguma coisa, mesmo sem relação, e é melhor avisar do que tocar outra.
    """
    for musica in musicas:
        artistas = " ".join(a["name"] for a in musica["artists"])
        if _palavras_achadas(nome, f"{musica['name']} {artistas}")[0]:
            return musica
    raise ErroSpotify(f"Não encontrei {nome} no Spotify.")


def _buscar_musica(sp, nome: str) -> dict:
    return _escolher_musica(sp.search(q=nome, type="track", limit=5)["tracks"]["items"], nome)


def _tocar_musica(sp, nome: str) -> str:
    if _sem_enfeite(nome) == "dj":
        raise ErroSpotify(_SEM_DJ)
    achados = sp.search(q=nome, type="track,artist", limit=5)
    for artista in achados["artists"]["items"]:
        if SequenceMatcher(None, _simplificar(artista["name"]), _simplificar(nome)).ratio() >= 0.85:
            _iniciar(sp, context_uri=artista["uri"])
            return f"Tocando {artista['name']}"

    musica = _escolher_musica(achados["tracks"]["items"], nome)
    # Dentro do álbum, para o som não acabar junto com a música
    _iniciar(sp, context_uri=musica["album"]["uri"], offset={"uri": musica["uri"]})
    return f"Tocando {_descrever(musica)}"


def _continuar(sp) -> str:
    if _tocando_agora(sp):
        return "O Spotify já está tocando"
    try:
        _iniciar(sp)
        return "Tocando sua última música"
    except spotipy.SpotifyException as e:
        if e.http_status not in (403, 404):
            raise
        # Não havia nada para continuar
        return _tocar_curtidas(sp)


def _tocar_curtidas(sp) -> str:
    musicas = [i["track"]["uri"] for i in sp.current_user_saved_tracks(limit=50)["items"] if i.get("track")]
    if not musicas:
        raise ErroSpotify("Você ainda não tem músicas curtidas no Spotify. Diga o nome de uma música.")
    random.shuffle(musicas)
    _iniciar(sp, uris=musicas)
    return "Tocando suas músicas curtidas"


# Pela API, pedir o DJ só faz a música parar
_SEM_DJ = ("O Spotify não me deixa ligar o DJ dele. Você pode ligar no aplicativo do Spotify, "
           "procurando por DJ.")


def _minhas_playlists(sp) -> list:
    playlists = []
    for inicio in range(0, 500, 50):
        pagina = sp.current_user_playlists(limit=50, offset=inicio)
        playlists += [p for p in pagina["items"] if p]
        if not pagina["next"]:
            break
    return playlists


def _escolher_playlist(playlists: list, nome: str, semelhanca_minima: float = 0) -> dict | None:
    """A playlist com todas as palavras do pedido; entre várias, a de nome mais próximo"""
    achadas = []
    for playlist in playlists:
        tem, total = _palavras_achadas(nome, playlist["name"])
        if total and tem == total and _semelhanca(playlist["name"], nome) >= semelhanca_minima:
            achadas.append(playlist)
    return max(achadas, default=None, key=lambda p: _semelhanca(p["name"], nome))


def _achar_playlist(sp, nome: str, so_minhas=False) -> tuple[str, str]:
    """Endereço da playlist e o nome dela, com o dono se não for da pessoa"""
    # As da pessoa vêm primeiro, mesmo que o nome tenha outras palavras. "DJ" é
    # exceção: só uma playlist com esse nome exato vale mais que o DJ do Spotify
    e_o_dj = _sem_enfeite(nome) == "dj"
    playlist = _escolher_playlist(_minhas_playlists(sp), nome, 1 if e_o_dj else 0)
    dono = ""
    if not playlist and e_o_dj:
        raise ErroSpotify(_SEM_DJ)
    if not playlist and so_minhas:
        raise ErroSpotify(f"Não encontrei a playlist {nome} entre as suas no Spotify. "
                          "Os mixes que o próprio Spotify cria não aparecem para mim.")
    if not playlist:
        achadas = sp.search(q=nome, type="playlist", limit=10)["playlists"]["items"]
        playlist = _escolher_playlist([p for p in achadas if p], nome, 0.8)
        if not playlist:
            raise ErroSpotify(f"Não encontrei a playlist {nome}. "
                              "As que o próprio Spotify cria para você não aparecem para mim.")
        # Deixa claro que não é uma playlist da pessoa
        autor = (playlist.get("owner") or {}).get("display_name")
        dono = f", de {autor}" if autor else ""
    return playlist["uri"], f"{playlist['name']}{dono}"


# "https://open.spotify.com/playlist/ID?si=..." ou "spotify:playlist:ID"
_RE_LINK_PLAYLIST = re.compile(r"(?:open\.spotify\.com/(?:intl-\w+/)?playlist/|spotify:playlist:)(\w+)")


def _tocar_playlist(sp, nome: str, so_minhas=False) -> str:
    # Os mixes que o Spotify cria não aparecem na busca nem na biblioteca, mas
    # tocam pelo endereço
    link = _RE_LINK_PLAYLIST.search(nome)
    if not link:
        endereco, achada = _achar_playlist(sp, nome, so_minhas)
        _iniciar(sp, context_uri=endereco)
        return f"Tocando a playlist {achada}"
    try:
        _iniciar(sp, context_uri=f"spotify:playlist:{link[1]}")
    except spotipy.SpotifyException as e:
        if e.http_status not in (400, 403, 404):
            raise
        print(f"[Spotify] Playlist recusada: {e}")
        raise ErroSpotify("O Spotify não me deixou tocar a playlist que você escolheu.") from e
    return "Tocando a playlist que você escolheu"


def _link_da_playlist_atual(sp) -> str:
    estado = _tocando_agora(sp)
    if not estado:
        raise ErroSpotify("O Spotify não está tocando nada.")
    link = _RE_LINK_PLAYLIST.search((estado.get("context") or {}).get("uri") or "")
    if not link:
        raise ErroSpotify("O Spotify não me disse qual playlist está tocando. "
                          "Coloque a playlist para tocar pelo aplicativo e peça de novo.")
    return f"https://open.spotify.com/playlist/{link[1]}"


def _pausar(sp) -> str:
    if not _tocando_agora(sp):
        return "O Spotify não está tocando nada"
    sp.pause_playback()
    return "Reprodução pausada"


def _proxima(sp) -> str:
    sp.next_track()
    return "Próxima música"


def _anterior(sp) -> str:
    sp.previous_track()
    return "Música anterior"


def _mudar_volume(sp, volume) -> str:
    volume = max(0, min(100, int(volume)))
    sp.volume(volume)
    return f"Volume do Spotify em {volume}%"


def _por_na_fila(sp, nome: str) -> str:
    musica = _buscar_musica(sp, nome)
    sp.add_to_queue(musica["uri"])
    return f"{_descrever(musica)} está na fila"


def _dizer_atual(sp) -> str:
    estado = _tocando_agora(sp)
    if not estado or not estado.get("item"):
        return "O Spotify não está tocando nada"
    return f"Está tocando {_descrever(estado['item'])}"


def _explicar(erro: spotipy.SpotifyException) -> str:
    print(f"[Spotify] Erro da API: {erro}")
    if erro.http_status == 401:
        return "O Spotify não reconheceu sua conta. Rode o conectar spotify de novo."
    if erro.http_status == 403:
        if "premium" in str(erro).lower():
            return "O Spotify só permite isso com uma conta Premium."
        return "O Spotify não deixou fazer isso agora. Pode não haver outra música para onde ir."
    if erro.http_status == 404:
        return "O Spotify não está tocando nada. Peça uma música primeiro."
    if erro.http_status == 429:
        return "O Spotify pediu uma pausa por excesso de pedidos. Tente daqui a pouco."
    return "O Spotify está com problema no momento. Tente de novo daqui a pouco."


_ACOES = {
    "play": lambda sp, nome: _tocar_musica(sp, nome) if nome else _continuar(sp),
    "resume": lambda sp, _: _continuar(sp),
    "pause": lambda sp, _: _pausar(sp),
    "next": lambda sp, _: _proxima(sp),
    "previous": lambda sp, _: _anterior(sp),
    "volume": _mudar_volume,
    "queue": _por_na_fila,
    "liked": lambda sp, _: _tocar_curtidas(sp),
    "playlist": _tocar_playlist,
    # Só entre as da pessoa, para não tocar a de um desconhecido com o mesmo nome
    "my_playlist": lambda sp, nome: _tocar_playlist(sp, nome, so_minhas=True),
    # Sem tocar: a mensagem é o nome da playlist achada, ou o link da que está tocando
    "find_my_playlist": lambda sp, nome: f"a playlist {_achar_playlist(sp, nome, so_minhas=True)[1]}",
    "current_playlist": lambda sp, _: _link_da_playlist_atual(sp),
    "current": lambda sp, _: _dizer_atual(sp),
}
_FALTA_DIZER = {
    "volume": "Diga o volume do Spotify, de zero a cem.",
    "queue": "Diga o nome da música para pôr na fila.",
    "playlist": "Diga o nome da playlist.",
    "my_playlist": "Diga o nome da playlist.",
    "find_my_playlist": "Diga o nome da playlist.",
}


def controlar_spotify(acao, parametro=None):
    """
    Função principal para controle do Spotify.

    Args:
        acao: play | resume | pause | next | previous | volume | queue | liked | playlist |
              my_playlist | find_my_playlist | current_playlist | current
        parametro: nome da música ou da playlist, valor de volume

    Returns:
        dict: {"sucesso": bool, "mensagem": str}
    """
    if acao not in _ACOES:
        return {"sucesso": False, "mensagem": f"Ação '{acao}' não reconhecida"}
    if acao in _FALTA_DIZER and not parametro:
        return {"sucesso": False, "mensagem": _FALTA_DIZER[acao]}
    try:
        return {"sucesso": True, "mensagem": _ACOES[acao](_conectar(), parametro)}
    except ErroSpotify as e:
        mensagem = str(e)
    except spotipy.SpotifyException as e:
        mensagem = _explicar(e)
    except requests.exceptions.RequestException as e:
        print(f"[Spotify] Falha de rede: {e}")
        mensagem = "Não consegui falar com o Spotify. Verifique sua internet."
    except Exception as e:
        print(f"[Spotify] Erro: {type(e).__name__}: {e}")
        mensagem = "Tive um problema para controlar o Spotify."
    return {"sucesso": False, "mensagem": mensagem}


def buscar_musica(nome):
    """Busca e toca uma música"""
    return controlar_spotify("play", nome)
