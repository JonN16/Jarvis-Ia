# Configuration file for Jarvis AI Assistant

# Modelo do Gemini. O "gemini-3.8-flash" é mais capaz, mas o limite gratuito é bem menor
MODEL_NAME = "gemini-3.5-flash-lite"
# No uso gratuito, o Google pode ler e usar o que recebe. Com False, as notas do Obsidian
# e os comandos rápidos (como mensagens de WhatsApp) não são enviados a ele
ENVIAR_DADOS_PESSOAIS = False
# Voz do Jarvis:
# "faber", "cadu" ou "jeff": rodam neste computador, sem internet
# "pt-BR-AntonioNeural" ou "pt-BR-FranciscaNeural": da Microsoft, pela internet;
#   tudo o que o Jarvis fala é enviado a ela, inclusive nomes e mensagens
# "windows": a voz antiga, que também fala quando a escolhida falha
VOZ = "faber"
# Velocidade da voz do Windows, em palavras por minuto
VOICE_RATE = 190
# Modelo pronto do openWakeWord, em inglês. "Ei, jarvis" com sotaque brasileiro é
# reconhecido junto com ele (core/sotaque.py)
WAKE_WORD = "hey jarvis"
# De 0 a 1. Diminua se ele não ouvir você; aumente se ativar sozinho. O log mostra a
# nota de cada ativação e de cada "Quase"
WAKE_WORD_SENSIBILIDADE = 0.5
# Depois de responder, ouve por estes segundos sem precisar da frase de ativação.
# Com 0, só ouve depois de "ei, jarvis" ou F9
SEGUNDOS_CONTINUAR = 4

LANGUAGE = "pt-BR"
SPEECH_RECOGNITION_TIMEOUT = 8
AMBIENT_NOISE_DURATION = 0.5

# Carrega mapeamento de apps automaticamente via scanner
# Na primeira vez escaneia o PC e salva cache; depois usa o cache
from services.app_scanner import get_apps
APPS = get_apps()