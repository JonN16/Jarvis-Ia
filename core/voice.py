import pyttsx3
import threading
import time
from config import VOICE_RATE, VOICE_ENGINE

# Lock to prevent multiple engines from running simultaneously
speech_lock = threading.Lock()


# Tempo máximo de espera pela fala, para não travar se o motor de voz falhar
TIMEOUT_FALA = 15


def falar(texto, aguardar=False):
    """
    Speak out text using text-to-speech

    A fala roda em uma thread daemon. Use aguardar=True quando o programa
    for fechar em seguida, senão a fala é cortada no meio.
    """
    print(f"Jarvis: {texto}")

    def _speak():
        try:
            with speech_lock:
                # Create a new engine instance per thread
                engine = pyttsx3.init(VOICE_ENGINE)
                try:
                    voices = engine.getProperty('voices')
                    engine.setProperty('voice', voices[0].id)
                    engine.setProperty('rate', VOICE_RATE)
                    engine.say(texto)
                    engine.runAndWait()
                finally:
                    # Clean up the engine
                    engine.stop()
        except RuntimeError:
            # Ignore "run loop already started" errors
            pass
        except Exception as e:
            # Log other errors silently
            pass

    t = threading.Thread(target=_speak, daemon=True)
    t.start()
    if aguardar:
        t.join(TIMEOUT_FALA)
