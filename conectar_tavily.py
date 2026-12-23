"""
Salva a chave grátis do Tavily, para o Jarvis pesquisar mais na internet. Rode uma vez:

    venv\\Scripts\\python.exe conectar_tavily.py

A chave é criada em https://app.tavily.com, sem cartão, e fica só neste computador.
"""

import os
import re
from getpass import getpass

import requests
from dotenv import set_key

from services.busca_service import ARQUIVO_ENV, testar_chave


def main() -> bool:
    print("Conectar o Jarvis ao Tavily\n")
    print("1. Entre em https://app.tavily.com e crie a conta grátis.")
    print("2. Copie a chave que aparece na página. Ela começa com tvly-")
    print("3. Clique aqui com o botão direito do mouse para colar e aperte Enter.")
    print("   Nada aparece na tela enquanto você cola: é para proteger a chave.\n")
    while True:
        # Em alguns terminais, o Ctrl+V chega como um caractere invisível
        chave = getpass("Chave: ").strip(" \x16")
        if re.fullmatch(r"tvly-[\w-]+", chave):
            break
        print("Isso não parece uma chave do Tavily. Copie de novo e cole com o botão direito.")

    try:
        testar_chave(chave)
    except requests.HTTPError as e:
        print(f"\nO Tavily recusou a chave (erro {e.response.status_code}). Copie de novo e tente outra vez.")
        return False
    except requests.RequestException:
        print("\nNão consegui falar com o Tavily. Confira a internet e tente de novo.")
        return False

    set_key(ARQUIVO_ENV, "TAVILY_API_KEY", chave)
    print("\nPronto! A chave funciona e foi salva. Feche o Jarvis e abra de novo.")
    if os.environ.get("TAVILY_API_KEY", chave) != chave:
        print("Atenção: já havia outra chave salva. Se ela estiver nas variáveis do Windows, é ela que vale.")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
