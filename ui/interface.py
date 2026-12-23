"""
UI module - Modern interface for Jarvis
"""

import queue

import customtkinter as ctk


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

        ctk.set_appearance_mode("dark")
        self.janela = ctk.CTk()
        self.janela.geometry("600x400")
        self.janela.title("Jarvis AI Assistant")
        self.janela.resizable(False, False)
        self.janela.protocol("WM_DELETE_WINDOW", encerrar.set)

        # Main label
        self.titulo = ctk.CTkLabel(
            self.janela,
            text="Jarvis Online",
            font=("Arial", 32, "bold"),
            text_color="#00BFFF"
        )
        self.titulo.pack(pady=30)

        # Status label
        self.status = ctk.CTkLabel(
            self.janela,
            text="Iniciando...",
            font=("Arial", 14),
            text_color="#90EE90"
        )
        self.status.pack(pady=10)

        # Command display
        self.comando_label = ctk.CTkLabel(
            self.janela,
            text="",
            font=("Arial", 12),
            text_color="#FFFFFF",
            wraplength=540
        )
        self.comando_label.pack(pady=20, padx=20, fill="both", expand=True)

        # Buttons frame
        buttons_frame = ctk.CTkFrame(self.janela, fg_color="transparent")
        buttons_frame.pack(pady=20)

        start_btn = ctk.CTkButton(
            buttons_frame,
            text="Iniciar",
            command=ao_iniciar,
            fg_color="#00BFFF",
            hover_color="#0099CC"
        )
        start_btn.pack(side="left", padx=10)

        stop_btn = ctk.CTkButton(
            buttons_frame,
            text="Parar",
            command=ao_parar,
            fg_color="#FF6347",
            hover_color="#FF4500"
        )
        stop_btn.pack(side="left", padx=10)

    def atualizar_status(self, texto):
        """Muda o status; pode ser chamado de qualquer thread"""
        self._fila.put((self.status, texto))

    def atualizar_comando(self, comando):
        """Mostra o comando entendido; pode ser chamado de qualquer thread"""
        self._fila.put((self.comando_label, f"Comando: {comando}"))

    def _atualizar(self):
        while not self._fila.empty():
            rotulo, texto = self._fila.get()
            rotulo.configure(text=texto)
        if self._encerrar.is_set():
            self.janela.destroy()
        else:
            self.janela.after(100, self._atualizar)

    def rodar(self):
        """Mostra a janela até o programa encerrar"""
        self._atualizar()
        self.janela.mainloop()
