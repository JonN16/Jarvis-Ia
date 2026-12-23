"""
Garante um Jarvis só. Com dois abertos, os dois ouviriam e responderiam juntos.

O primeiro reserva uma porta que só existe dentro deste computador. O segundo a
encontra ocupada, pede para o primeiro mostrar a janela e termina.
"""

import socket
import threading

ENDERECO = ("127.0.0.1", 47619)
_PEDIDO = b"jarvis: mostrar"
_RESPOSTA = b"jarvis: ok"


def chamar_aberto() -> bool:
    """Pede para o Jarvis já aberto mostrar a janela. False se não há nenhum"""
    try:
        with socket.create_connection(ENDERECO, timeout=2) as conexao:
            conexao.sendall(_PEDIDO)
            return conexao.recv(64) == _RESPOSTA
    except OSError:
        return False


def _reservar() -> socket.socket | None:
    servidor = socket.socket()
    try:
        # No Windows, SO_REUSEADDR deixaria dois programas na mesma porta
        exclusivo = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        servidor.setsockopt(socket.SOL_SOCKET, exclusivo or socket.SO_REUSEADDR, 1)
        servidor.bind(ENDERECO)
        servidor.listen()
        return servidor
    except OSError:
        servidor.close()
        return None


def _atender(servidor, mostrar, encerrar):
    with servidor:
        servidor.settimeout(0.5)
        # Ao encerrar, solta a porta antes da despedida, para dar para abrir de novo
        while not encerrar.is_set():
            try:
                conexao, _ = servidor.accept()
                with conexao:
                    conexao.settimeout(1)
                    if conexao.recv(64) == _PEDIDO:
                        mostrar.set()
                        conexao.sendall(_RESPOSTA)
            except OSError:
                continue


def ser_o_unico(mostrar, encerrar) -> bool:
    """
    False se já há um Jarvis aberto, que então mostra a janela.
    mostrar: threading.Event sinalizado quando outro Jarvis tenta abrir
    encerrar: threading.Event que termina o programa
    """
    servidor = _reservar()
    if servidor is None:
        # Se quem está na porta não é o Jarvis, abre mesmo assim
        return not chamar_aberto()
    threading.Thread(target=_atender, args=(servidor, mostrar, encerrar), daemon=True).start()
    return True
