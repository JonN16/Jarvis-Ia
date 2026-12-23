"""
Fala do Jarvis. As frases entram numa fila e uma thread fala uma de cada vez;
parar() cala o Jarvis na hora.

A voz vem de VOZ, em config.py. Se ela falhar, a do Windows fala no lugar.
"""

import math
import re
import threading
import time
from collections import deque
from pathlib import Path

from config import VOZ, VOICE_RATE

# Tempo máximo de espera pela fala, para não travar se o motor de voz falhar
TIMEOUT_FALA = 15

# Vozes que rodam neste computador (projeto Piper); o texto não sai dele
VOZES_LOCAIS = {
    "faber": "pt_BR-faber-medium",
    "cadu": "pt_BR-cadu-medium",
    "jeff": "pt_BR-jeff-medium",
}
PASTA_VOZES = Path(__file__).resolve().parent.parent / "vozes"

# Depois de uma falha na voz da internet, usa a do Windows por este tempo (segundos)
PAUSA_APOS_FALHA = 60


class _Fala:
    def __init__(self, texto):
        self.texto = texto
        self.cancelada = threading.Event()
        self.fim = threading.Event()


# Protege as duas variáveis abaixo
_mudou = threading.Condition()
# Frases na fila, incluindo a que está sendo falada (a primeira)
_falas = deque()
_thread = None


def falar(texto, aguardar=False):
    """
    Fala o texto sem travar o programa. Com aguardar=True, só retorna quando
    a fala termina, é interrompida ou passa de TIMEOUT_FALA.
    """
    global _thread
    print(f"Jarvis: {texto}")
    fala = _Fala(texto)
    with _mudou:
        _falas.append(fala)
        if _thread is None:
            _thread = threading.Thread(target=_rodar, daemon=True)
            _thread.start()
        _mudou.notify()
    if aguardar:
        fala.fim.wait(TIMEOUT_FALA)


def parar() -> bool:
    """Cala o Jarvis e esvazia a fila. True se ele estava falando"""
    with _mudou:
        interrompidas = [f for f in _falas if not f.cancelada.is_set()]
        for fala in interrompidas:
            fala.cancelada.set()
            fala.fim.set()
    return bool(interrompidas)


def falando() -> bool:
    """True enquanto houver algo sendo falado ou na fila"""
    with _mudou:
        return any(not f.cancelada.is_set() for f in _falas)


def _rodar():
    while True:
        with _mudou:
            _mudou.wait_for(lambda: _falas)
            fala = _falas[0]
        try:
            if not fala.cancelada.is_set():
                _dizer(fala.texto, fala.cancelada)
        except Exception as e:
            print(f"[Voz] Não consegui falar: {e}")
        finally:
            with _mudou:
                _falas.popleft()
            fala.fim.set()


def _dizer(texto, cancelada):
    gerar = _escolher_voz()
    if gerar:
        try:
            _tocar(gerar(_por_extenso(texto)), cancelada)
            return
        except Exception as e:
            print(f"[Voz] A voz '{VOZ}' falhou, usando a do Windows: {e}")
            _marcar_falha()
    if not cancelada.is_set():
        _dizer_windows(texto, cancelada)


_HORAS = {0: "meia-noite", 1: "uma", 2: "duas", 21: "vinte e uma", 22: "vinte e duas"}


def _por_extenso(texto):
    """As vozes novas leem "03:01" como "três zero um"; troca por "3 e 1" """
    def hora(m):
        horas, minutos = int(m[1]), int(m[2])
        nome = _HORAS.get(horas, str(horas))
        if minutos:
            return f"{nome} e {minutos}"
        return nome if horas == 0 else f"{nome} {'hora' if horas == 1 else 'horas'}"
    return re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", hora, texto)


# ----------------------------------------------------------------------
# Escolha da voz
# ----------------------------------------------------------------------
_voz_local = None
_baixando = False
_falhou_em = None


def _marcar_falha():
    global _falhou_em
    _falhou_em = time.monotonic()


def _escolher_voz():
    """Função que transforma texto em áudio, ou None para usar a voz do Windows"""
    global _voz_local
    if VOZ == "windows":
        return None
    if _falhou_em is not None and time.monotonic() - _falhou_em < PAUSA_APOS_FALHA:
        return None
    if VOZ not in VOZES_LOCAIS:
        return _gerar_online
    if _voz_local is None:
        modelo = PASTA_VOZES / f"{VOZES_LOCAIS[VOZ]}.onnx"
        if not (modelo.exists() and Path(f"{modelo}.json").exists()):
            _baixar_voz()
            return None
        try:
            from piper_tts import PiperVoice
            _voz_local = PiperVoice.load(modelo)
        except Exception as e:
            print(f"[Voz] Não consegui abrir a voz '{VOZ}', usando a do Windows: {e}")
            _marcar_falha()
            return None
    return _gerar_local


def _baixar_voz():
    """Baixa a voz em segundo plano; até terminar, a do Windows fala"""
    global _baixando
    if _baixando:
        return
    _baixando = True

    def baixar():
        global _baixando
        try:
            from piper_tts.download_voices import download_voice
            print(f"[Voz] Baixando a voz '{VOZ}' (cerca de 63 MB, só na primeira vez)...")
            PASTA_VOZES.mkdir(exist_ok=True)
            download_voice(VOZES_LOCAIS[VOZ], PASTA_VOZES)
            print("[Voz] Voz nova pronta.")
        except Exception as e:
            print(f"[Voz] Não consegui baixar a voz '{VOZ}': {e}")
            _marcar_falha()
        finally:
            _baixando = False

    threading.Thread(target=baixar, daemon=True).start()


def _gerar_local(texto):
    """Gera (áudio de 16 bits, amostras por segundo), uma frase por vez"""
    for trecho in _voz_local.synthesize(texto):
        yield trecho.audio_int16_bytes, trecho.sample_rate


def _gerar_online(texto):
    """Voz neural da Microsoft: o texto falado é enviado para a internet"""
    import edge_tts
    import miniaudio

    fala = edge_tts.Communicate(texto, VOZ, connect_timeout=3, receive_timeout=5, max_retries=0)
    mp3 = b"".join(p["data"] for p in fala.stream_sync() if p["type"] == "audio")
    som = miniaudio.decode(mp3, nchannels=1, sample_rate=24000)
    yield som.samples.tobytes(), som.sample_rate


# ----------------------------------------------------------------------
# Saída de som
# ----------------------------------------------------------------------
def _tocar(trechos, cancelada):
    """Toca os trechos em sequência e para assim que cancelada for sinalizada"""
    import miniaudio

    som = bytearray()
    trava = threading.Lock()

    def fornecer():
        # O miniaudio pede os quadros que faltam; cada um tem 2 bytes
        quadros = yield b""
        while True:
            tamanho = quadros * 2
            with trava:
                if cancelada.is_set():
                    som.clear()
                pedaco = bytes(som[:tamanho])
                del som[:tamanho]
            quadros = yield pedaco.ljust(tamanho, b"\0")

    aparelho = None
    try:
        for audio, taxa in trechos:
            if cancelada.is_set():
                return
            with trava:
                som += audio
            if aparelho is None:
                aparelho = miniaudio.PlaybackDevice(
                    output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1,
                    sample_rate=taxa, buffersize_msec=200)
                fonte = fornecer()
                next(fonte)
                aparelho.start(fonte)
        while som and not cancelada.wait(0.02):
            pass
        # O último pedaço ainda está no buffer do aparelho
        if aparelho:
            cancelada.wait(0.25)
    finally:
        if aparelho:
            aparelho.close()


def _dizer_windows(texto, cancelada):
    """Voz do Windows (SAPI5), que não precisa de internet nem de download"""
    import comtypes
    import comtypes.client

    ASSINCRONA, LIMPAR_FILA = 1, 2
    comtypes.CoInitialize()
    try:
        voz = comtypes.client.CreateObject("SAPI.SpVoice")
        brasileiras = voz.GetVoices("Language=416")
        if brasileiras.Count:
            voz.Voice = brasileiras.Item(0)
        # De palavras por minuto para a escala do SAPI, que vai de -10 a 10
        voz.Rate = max(-10, min(10, int(math.log(VOICE_RATE / 156.63, 1.1))))
        voz.Speak(texto, ASSINCRONA)
        while not voz.WaitUntilDone(50):
            if cancelada.is_set():
                voz.Speak("", ASSINCRONA | LIMPAR_FILA)
                break
        # O objeto precisa ser liberado antes de CoUninitialize
        del voz, brasileiras
    finally:
        comtypes.CoUninitialize()
