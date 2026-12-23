# Configuration file for Jarvis AI Assistant

# Modelo do Claude. Mais barato e rápido: "claude-sonnet-5-6" ou "claude-haiku-5-5"
MODEL_NAME = "claude-opus-5-6"
# Quanto ele pensa antes de responder: "low", "medium" ou "high" (mais lento e caro)
MODEL_EFFORT = "low"
VOICE_RATE = 190
# Frase de ativação. Precisa ser um modelo pronto do openWakeWord (em inglês)
WAKE_WORD = "hey jarvis"
# De 0 a 1. Diminua se ele não ouvir você; aumente se ativar sozinho
WAKE_WORD_SENSIBILIDADE = 0.5

VOICE_ENGINE = "sapi5"
LANGUAGE = "pt-BR"
SPEECH_RECOGNITION_TIMEOUT = 8
AMBIENT_NOISE_DURATION = 0.8

# Carrega mapeamento de apps automaticamente via scanner
# Na primeira vez escaneia o PC e salva cache; depois usa o cache
from app_scanner import get_apps
APPS = get_apps()