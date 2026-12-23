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


def _descrever(musica: dict) -> str:
    artistas = musica.get("artists")  # podcasts não têm artista
    return f"{musica['name']}, de {artistas[0]['name']}" if artistas else musica["name"]


def _tocando_agora(sp) -> dict | None:
    """O que está tocando em qualquer aparelho, ou None"""
    estado = sp.current_playback()
    return estado if estado and estado["is_playing"] else None


def _buscar_musica(sp, nome: str) -> dict:
    musicas = sp.search(q=nome, type="track", limit=1)["tracks"]["items"]
    if not musicas:
        raise ErroSpotify(f"Não encontrei {nome} no Spotify.")
    return musicas[0]


def _tocar_musica(sp, nome: str) -> str:
    achados = sp.search(q=nome, type="track,artist", limit=5)
    for artista in achados["artists"]["items"]:
        if _simplificar(artista["name"]) == _simplificar(nome):
            _iniciar(sp, context_uri=artista["uri"])
            return f"Tocando {artista['name']}"

    musicas = achados["tracks"]["items"]
    if not musicas:
        raise ErroSpotify(f"Não encontrei {nome} no Spotify.")
    musica = musicas[0]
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


def _tocar_playlist(sp, nome: str) -> str:
    procurado = _simplificar(nome)
    minhas = [p for p in sp.current_user_playlists(limit=50)["items"] if p]
    achadas = [p for p in minhas if procurado in _simplificar(p["name"])]
    if not achadas:
        achadas = [p for p in sp.search(q=nome, type="playlist", limit=5)["playlists"]["items"] if p]
    if not achadas:
        raise ErroSpotify(f"Não encontrei a playlist {nome}.")
    _iniciar(sp, context_uri=achadas[0]["uri"])
    return f"Tocando a playlist {achadas[0]['name']}"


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
        return "O Spotify não permitiu. Isso acontece se a conta não for Premium ou se a música não puder mudar agora."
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
    "current": lambda sp, _: _dizer_atual(sp),
}
_FALTA_DIZER = {
    "volume": "Diga o volume do Spotify, de zero a cem.",
    "queue": "Diga o nome da música para pôr na fila.",
    "playlist": "Diga o nome da playlist.",
}


def controlar_spotify(acao, parametro=None):
    """
    Função principal para controle do Spotify.

    Args:
        acao: play | resume | pause | next | previous | volume | queue | liked | playlist | current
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
