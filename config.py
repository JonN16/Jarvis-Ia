# Configuration file for Jarvis AI Assistant

# Modelo do Gemini. O "gemini-3.8-flash" é mais capaz, mas o limite gratuito é bem menor
MODEL_NAME = "gemini-3.5-flash-lite"
# No uso gratuito, o Google pode ler e usar o que recebe. Com False, as notas do Obsidian
# e os comandos rápidos (como mensagens de WhatsApp) não são enviados a ele
ENVIAR_DADOS_PESSOAIS = False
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