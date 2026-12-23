"""
Põe o Jarvis no menu Iniciar e faz ele abrir junto com o Windows. Rode uma vez:

    venv\\Scripts\\python.exe criar_atalhos.py

Rode de novo se mudar a pasta do projeto de lugar.
"""

from services import atalhos


def main():
    atalhos.criar_no_menu()
    atalhos.abrir_com_windows(True)
    print("Pronto! O Jarvis vai abrir sozinho, escondido perto do relógio, quando você entrar no Windows.")
    print("Para abrir agora, procure Jarvis no menu Iniciar.")
    print("Para ele não abrir mais sozinho, clique no ícone dele com o botão direito e")
    print("desmarque \"Abrir com o Windows\".")


if __name__ == "__main__":
    main()
