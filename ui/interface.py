"""
UI module - Modern interface for Jarvis
"""

import queue
import time

import customtkinter as ctk

from core.ativacao import Estado
from ui.orbe import AZUL, FUNDO, Orbe


def _hex(cor):
    return "#%02x%02x%02x" % cor


# Vem com o Windows 10 e 11; em outros sistemas o Tkinter usa a fonte padrão
FONTE = "Bahnschrift"
COR_FUNDO = _hex(FUNDO)
COR_DESTAQUE = _hex(AZUL)
COR_TEXTO = "#e8f1f8"
COR_TEXTO_SUAVE = "#93a4b5"
COR_BORDA = "#33475a"
COR_BOTAO_SUAVE = "#182430"

LADO_ORBE = 340
# Letras do comando que cabem acima dos botões
MAX_COMANDO = 120

# Intervalo entre os quadros, em milissegundos. Esperando, a animação é lenta
# e gasta menos processador, porque o Jarvis passa quase o tempo todo assim
INTERVALO_ATIVO = 33
INTERVALO_ESPERA = 66
INTERVALO_PARADO = 100


class JarvisInterface:
    """Modern Jarvis UI"""

    def __init__(self, ao_iniciar, ao_parar, encerrar):
        """
        ao_iniciar, ao_parar: funções chamadas pelos botões
        encerrar: threading.Event; fechar a janela o sinaliza, e a janela
                  fecha quando outra parte do programa o sinaliza
        """
        self._encerrar = encerrar
        # O Tkinter só pode ser usado na thread da janela. As outras threads
        # deixam as mudanças nesta fila, e _atualizar as aplica.
        self._fila = queue.Queue()
        self._estado = Estado.PREPARANDO
        self._orbe = Orbe(self._estado)
        self._ultimo_quadro = time.monotonic()

        ctk.set_appearance_mode("dark")
        self.janela = ctk.CTk(fg_color=COR_FUNDO)
        self.janela.geometry("420x580")
        self.janela.title("Jarvis")
        self.janela.resizable(False, False)
        self.janela.protocol("WM_DELETE_WINDOW", encerrar.set)

        self.orbe = ctk.CTkLabel(
            self.janela,
            text="Jarvis",
            font=(FONTE, 30),
            text_color=COR_TEXTO,
            compound="center"
        )
        self.orbe.pack(pady=(6, 0))

        # Os botões entram antes dos textos para que um comando longo não os empurre
        botoes = ctk.CTkFrame(self.janela, fg_color="transparent")
        botoes.pack(side="bottom", fill="x", padx=32, pady=(0, 28))
        botoes.grid_columnconfigure((0, 1), weight=1, uniform="botoes")

        ctk.CTkButton(
            botoes,
            text="Iniciar",
            command=ao_iniciar,
            height=44,
            corner_radius=10,
            font=(FONTE, 16),
            text_color=COR_FUNDO,
            fg_color=COR_DESTAQUE,
            hover_color="#a6dfff"
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            botoes,
            text="Parar",
            command=ao_parar,
            height=44,
            corner_radius=10,
            font=(FONTE, 16),
            text_color=COR_TEXTO,
            fg_color="transparent",
            hover_color=COR_BOTAO_SUAVE,
            border_width=1,
            border_color=COR_BORDA
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.status = ctk.CTkLabel(
            self.janela,
            text="Iniciando...",
            font=(FONTE, 18),
            text_color=COR_TEXTO,
            wraplength=372
        )
        self.status.pack(pady=(4, 0), padx=24)

        self.comando_label = ctk.CTkLabel(
            self.janela,
            text="",
            font=(FONTE, 15),
            text_color=COR_TEXTO_SUAVE,
            wraplength=372
        )
        self.comando_label.pack(pady=(10, 0), padx=24)

    def atualizar_status(self, texto, estado=None):
        """
        Muda o status; pode ser chamado de qualquer thread
        estado: Estado mostrado pelo orbe; None mantém o atual
        """
        self._fila.put((self.status, texto, estado))

    def atualizar_comando(self, comando):
        """Mostra o comando entendido; pode ser chamado de qualquer thread"""
        if len(comando) > MAX_COMANDO:
            comando = comando[:MAX_COMANDO].rstrip() + "…"
        self._fila.put((self.comando_label, f"“{comando}”", None))

    def _animar(self):
        """Desenha o próximo quadro e devolve o tempo até o seguinte"""
        agora = time.monotonic()
        # O limite evita um salto quando a janela volta de minimizada
        decorrido = min(agora - self._ultimo_quadro, 0.1)
        self._ultimo_quadro = agora
        if self._orbe.imovel or self.janela.state() == "iconic":
            return INTERVALO_PARADO
        quadro = self._orbe.avancar(decorrido)
        self.orbe.configure(image=ctk.CTkImage(quadro, size=(LADO_ORBE, LADO_ORBE)))
        return INTERVALO_ESPERA if self._estado is Estado.ESPERANDO else INTERVALO_ATIVO

    def _atualizar(self):
        while not self._fila.empty():
            rotulo, texto, estado = self._fila.get()
            rotulo.configure(text=texto)
            if estado:
                self._estado = estado
                self._orbe.mudar_estado(estado)
        if self._encerrar.is_set():
            self.janela.destroy()
        else:
            self.janela.after(self._animar(), self._atualizar)

    def rodar(self):
        """Mostra a janela até o programa encerrar"""
        self._atualizar()
        self.janela.mainloop()
