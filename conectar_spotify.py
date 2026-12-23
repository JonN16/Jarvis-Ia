"""
Conecta o Jarvis à sua conta do Spotify. Rode uma vez:

    venv\\Scripts\\python.exe conectar_spotify.py

O passo a passo está em SPOTIFY_SETUP.md. Tudo fica só neste computador.
"""

import os
import re

import requests
import spotipy
from dotenv import set_key
from spotipy.oauth2 import SpotifyOauthError

from services.spotify_service import ARQUIVO_ENV, REDIRECT_URI, criar_autenticacao, criar_cliente


def _pedir_client_id() -> str:
    atual = os.getenv("SPOTIFY_CLIENT_ID", "")
    guardado = bool(re.fullmatch(r"[0-9a-f]{32}", atual))
    pergunta = "Cole o Client ID e aperte Enter"
    if guardado:
        pergunta += " (ou só Enter para usar o que já está salvo)"
    while True:
        digitado = input(f"{pergunta}: ").strip()
        if not digitado and guardado:
            return atual
        if re.fullmatch(r"[0-9a-f]{32}", digitado):
            return digitado
        print("Isso não parece um Client ID. Ele tem 32 letras e números, sem espaços.")


def main() -> bool:
    print("Conectar o Jarvis ao Spotify\n")
    client_id = _pedir_client_id()

    print("\nAbrindo o navegador. Entre na sua conta do Spotify e clique em Aceitar.")
    autenticacao = criar_autenticacao(client_id)
    try:
        # Sem o token salvo, para poder trocar de conta ou renovar a permissão
        autenticacao.get_access_token(check_cache=False)
        criar_cliente(autenticacao).devices()
    except SpotifyOauthError as e:
        print(f"\nO Spotify não autorizou: {e}")
        print(f"Confira se o Redirect URI no painel do Spotify é exatamente {REDIRECT_URI}")
        return False
    except spotipy.SpotifyException as e:
        print(f"\nA conta foi autorizada, mas o Spotify recusou o acesso: {e}")
        print("Confira se a conta Premium é a mesma que criou o app no painel.")
        return False
    except (requests.exceptions.RequestException, OSError) as e:
        print(f"\nNão consegui falar com o Spotify: {e}")
        return False

    set_key(ARQUIVO_ENV, "SPOTIFY_CLIENT_ID", client_id)
    print("\nPronto! O Spotify está conectado. Agora é só abrir o Jarvis.")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
