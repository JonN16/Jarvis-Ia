"""
Controle do aplicativo do Spotify sem credenciais nem conta Premium.

O play, a pausa e o nome da música vêm dos controles de mídia do Windows, os
mesmos que aparecem junto do volume. Para tocar uma música pelo nome, usa a
busca rápida do aplicativo (Ctrl+K e depois Shift+Enter).
"""

import os
import re
import time
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

# Tempos em segundos
_ESPERA_ABRIR = 10
_ESPERA_TOCAR = 6
_ESPERA_BUSCA = 2.5
_INTERVALO = 0.3

# A thread de comando pode já estar em um modo do COM que não deixa esperar
# respostas do Windows, então as consultas de mídia têm uma thread própria
_thread_midia = ThreadPoolExecutor(max_workers=1, thread_name_prefix="midia")


class _SpotifyNaoInstalado(Exception):
    pass


# ------------------------------------------------------------------
# Controles de mídia do Windows
# ------------------------------------------------------------------

def _sessao():
    """Sessão de mídia do Spotify, ou None se ele ainda não tocou nada desde que abriu"""
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Gerenciador,
    )
    for sessao in Gerenciador.request_async().get().get_sessions():
        if "spotify" in sessao.source_app_user_model_id.lower():
            return sessao
    return None


def _ler_estado():
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )
    sessao = _sessao()
    if sessao is None:
        return None
    dados = sessao.try_get_media_properties_async().get()
    return {
        "tocando": sessao.get_playback_info().playback_status == Status.PLAYING,
        "titulo": dados.title if dados else "",
        "artista": dados.artist if dados else "",
    }


def _estado() -> dict | None:
    """{"tocando", "titulo", "artista"}, ou None se o Spotify não tem nada carregado"""
    return _thread_midia.submit(_ler_estado).result(timeout=10)


def _comandar(metodo: str) -> bool:
    """Chama try_play_async, try_pause_async... na sessão do Spotify"""
    def chamar():
        sessao = _sessao()
        return bool(sessao and getattr(sessao, metodo)().get())
    return _thread_midia.submit(chamar).result(timeout=10)


def _esperar(condicao, segundos: float):
    """Repete a condição até ela valer ou o tempo acabar; devolve o último valor"""
    fim = time.monotonic() + segundos
    while True:
        valor = condicao()
        if valor or time.monotonic() >= fim:
            return valor
        time.sleep(_INTERVALO)


def _esta_tocando():
    estado = _estado()
    return estado if estado and estado["tocando"] else None


# ------------------------------------------------------------------
# Janela do Spotify
# ------------------------------------------------------------------

def _abrir_endereco(endereco: str):
    """Abre um endereço spotify:... no aplicativo, iniciando-o se preciso"""
    try:
        os.startfile(endereco)
    except OSError as e:
        raise _SpotifyNaoInstalado from e


def _processo_da_janela(hwnd) -> str:
    import ctypes
    import psutil
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except (psutil.Error, ValueError):
        return ""


def _spotify_em_foco() -> bool:
    from services.windows_service import GetForegroundWindow
    return _processo_da_janela(GetForegroundWindow()) == "spotify.exe"


def _trazer_para_frente() -> bool:
    # O título muda para o nome da música, então a janela é achada pelo processo
    from services.windows_service import SW_RESTORE, SetForegroundWindow, ShowWindow, listar_janelas, user32
    for janela in listar_janelas():
        if _processo_da_janela(janela["hwnd"]) == "spotify.exe":
            if user32.IsIconic(janela["hwnd"]):
                ShowWindow(janela["hwnd"], SW_RESTORE)
            SetForegroundWindow(janela["hwnd"])
            break
    return _spotify_em_foco()


def _focar() -> bool:
    """Abre o Spotify e o deixa na frente. Sem isso, nenhuma tecla é enviada"""
    _abrir_endereco("spotify:")
    if not _esperar(_trazer_para_frente, _ESPERA_ABRIR):
        return False
    time.sleep(1)  # a janela aparece antes de aceitar teclas
    return _spotify_em_foco()


# ------------------------------------------------------------------
# Ações
# ------------------------------------------------------------------

def _descrever(estado: dict) -> str:
    if estado["titulo"] and estado["artista"]:
        return f"{estado['titulo']}, de {estado['artista']}"
    return estado["titulo"] or "música no Spotify"


def _tocar() -> tuple:
    """Continua a última música"""
    estado = _estado()
    if estado and estado["tocando"]:
        return True, f"O Spotify já está tocando {_descrever(estado)}"

    if estado is None:
        # Recém-aberto, o Spotify só aparece no Windows depois do primeiro play
        import pyautogui
        if _focar() and not _estado():
            pyautogui.press("space")
        elif _estado():
            _comandar("try_play_async")
    else:
        _comandar("try_play_async")

    estado = _esperar(_esta_tocando, _ESPERA_TOCAR)
    if estado:
        return True, f"Tocando {_descrever(estado)}"
    return False, ("Abri o Spotify, mas ele não começou a tocar. "
                   "Diga o nome de uma música ou aperte o play nele.")


def _palavras(texto: str) -> set:
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    return set(re.findall(r"\w+", "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")))


def _buscar_e_tocar(nome: str) -> bool:
    """Toca o primeiro resultado da busca rápida. False se não deu para enviar as teclas"""
    import pyautogui
    import pyperclip
    if not _focar():
        return False
    copiado = pyperclip.paste()
    try:
        pyautogui.hotkey("ctrl", "k")
        time.sleep(0.8)
        pyautogui.hotkey("ctrl", "a")
        pyperclip.copy(nome)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(_ESPERA_BUSCA)
        if not _spotify_em_foco():
            return False
        pyautogui.hotkey("shift", "enter")
        return True
    finally:
        pyperclip.copy(copiado)


def _tocar_musica(nome: str) -> tuple:
    antes = _esta_tocando()
    if antes and _palavras(nome) <= _palavras(f"{antes['titulo']} {antes['artista']}"):
        return True, f"O Spotify já está tocando {_descrever(antes)}"

    def mudou():
        agora = _esta_tocando()
        return agora if agora != antes else None

    if _buscar_e_tocar(nome):
        estado = _esperar(mudou, _ESPERA_TOCAR)
        if estado:
            return True, f"Tocando {_descrever(estado)}"
    return _abrir_busca(nome)


def _abrir_busca(nome: str) -> tuple:
    _abrir_endereco("spotify:search:" + urllib.parse.quote(nome))
    return False, f"Não consegui dar o play sozinho. Abri a busca por {nome} no Spotify, é só escolher."


def _pausar() -> tuple:
    if not _esta_tocando():
        return True, "O Spotify não está tocando nada"
    if _comandar("try_pause_async"):
        return True, "Reprodução pausada"
    return False, "Não consegui pausar o Spotify"


def _trocar(metodo: str, mensagem: str) -> tuple:
    if not _estado():
        return False, "O Spotify não está tocando nada"
    if _comandar(metodo):
        return True, mensagem
    return False, "O Spotify não deixou trocar de música agora"


def _atual() -> tuple:
    estado = _esta_tocando()
    return (True, f"Está tocando {_descrever(estado)}") if estado else (False, "Nenhuma música tocando")


def _abrir_curtidas() -> tuple:
    _abrir_endereco("spotify:collection:tracks")
    return True, "Abri suas músicas curtidas no Spotify. É só apertar o play."


def _abrir_playlist(nome: str) -> tuple:
    if not nome:
        return False, "Informe o nome da playlist"
    _abrir_endereco("spotify:search:" + urllib.parse.quote(nome))
    return True, f"Abri a busca por {nome} no Spotify. É só escolher a playlist."


def controlar_local(acao: str, parametro: str | None = None) -> tuple:
    """Executa a ação no aplicativo do Spotify. Retorna (sucesso, mensagem)"""
    acoes = {
        "play":     lambda: _tocar_musica(parametro) if parametro else _tocar(),
        "resume":   _tocar,
        "pause":    _pausar,
        "next":     lambda: _trocar("try_skip_next_async", "Próxima música"),
        "previous": lambda: _trocar("try_skip_previous_async", "Música anterior"),
        "current":  _atual,
        "liked":    _abrir_curtidas,
        "playlist": lambda: _abrir_playlist(parametro),
    }
    if acao not in acoes:
        return False, "Fila e volume do Spotify só funcionam com a conexão que exige conta Premium."
    try:
        return acoes[acao]()
    except _SpotifyNaoInstalado:
        return False, "Não encontrei o Spotify instalado neste computador."
    except ImportError as e:
        print(f"[Spotify] Falta uma dependência: {e}. Rode: venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        return False, "Falta instalar uma parte do Jarvis para controlar o Spotify. Veja o comando no terminal."
    except Exception as e:
        print(f"[Spotify] Erro ao controlar o aplicativo: {type(e).__name__}: {e}")
        return False, "Tive um problema para controlar o Spotify."
