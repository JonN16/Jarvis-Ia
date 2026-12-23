"""
Decide quando o Jarvis começa a ouvir um comando: pela frase de ativação, pela
tecla F9 ou pelo botão Iniciar. Só um comando roda por vez.
"""

import threading
import time
from enum import Enum, auto

# O microfone pode sumir (PC suspenso, fone desligado) ou demorar a aparecer
# quando o Windows abre; de tempos em tempos, em segundos, tenta de novo
ESPERA_MICROFONE = 30


class Estado(Enum):
    """O que o Jarvis está fazendo; a janela muda de aparência com ele"""
    PREPARANDO = auto()
    ESPERANDO = auto()
    OUVINDO = auto()
    PROCESSANDO = auto()
    PARADO = auto()


class Ativador:
    def __init__(self, ciclo, encerrar, criar_detector, ao_mudar_status, calar=lambda: False):
        """
        ciclo: função que ouve e executa um comando; recebe True se o usuário
               interrompeu a fala do Jarvis para isso
        encerrar: threading.Event que termina o programa
        criar_detector: função que devolve o detector da frase de ativação
        ao_mudar_status: função que recebe o texto de status e o Estado
                         (None quando o estado não muda)
        calar: função que interrompe a fala do Jarvis e diz se ele estava falando
        """
        self._ciclo = ciclo
        self._encerrar = encerrar
        self._criar_detector = criar_detector
        self._ao_mudar_status = ao_mudar_status
        self._calar = calar
        self._interrompeu = False
        self._detector = None
        self._tentar_apos = 0.0
        self._ultima_falha = None
        self._pedido = threading.Event()
        self._pausado = threading.Event()
        self._em_comando = threading.Event()

    def pedir_comando(self):
        """F9 ou botão Iniciar: cala o Jarvis, ouve um comando e desfaz a pausa"""
        calou = self._calar()
        self._pausado.clear()
        # Um pedido feito durante um comando é ignorado
        if not self._em_comando.is_set():
            if calou:
                self._interrompeu = True
            self._pedido.set()

    def esperar_livre(self):
        """Espera o comando atual terminar; retorna na hora se não há nenhum"""
        while self._em_comando.is_set() and not self._encerrar.is_set():
            time.sleep(0.2)

    def em_comando(self) -> bool:
        """True enquanto ouve ou executa um comando"""
        return self._em_comando.is_set()

    def pausar(self):
        """
        Botão Parar: se o Jarvis está falando, só o cala. Senão, fecha o
        microfone até o próximo F9 ou Iniciar
        """
        if self._calar():
            return
        self._pausado.set()
        if self._em_comando.is_set():
            self._ao_mudar_status("Parando depois deste comando...", None)

    def rodar(self):
        """Laço principal; roda em uma thread própria até o programa encerrar"""
        self._ao_mudar_status("Preparando a ativação por voz...", Estado.PREPARANDO)
        while not self._encerrar.is_set():
            if self._hora_de_tentar():
                self._preparar_detector()
            self._ao_mudar_status(*self._status_de_espera())
            if not self._esperar_ativacao():
                continue
            self._em_comando.set()
            self._pedido.clear()
            # O F9 já calou o Jarvis; a frase de ativação cala aqui
            interrompeu = self._calar() or self._interrompeu
            self._interrompeu = False
            try:
                self._ciclo(interrompeu)
            except Exception as e:
                print(f"[Erro] Falha ao processar o comando: {e}")
            finally:
                self._em_comando.clear()

    def _hora_de_tentar(self) -> bool:
        return (self._detector is None and not self._pausado.is_set()
                and time.monotonic() >= self._tentar_apos)

    def _preparar_detector(self):
        try:
            self._detector = self._criar_detector()
        except Exception as e:
            self._anotar_falha("Ativação por voz indisponível", e)
            if isinstance(e, ImportError):
                self._tentar_apos = float("inf")  # falta instalar; insistir não resolve

    def _anotar_falha(self, o_que, erro):
        self._detector = None
        self._tentar_apos = time.monotonic() + ESPERA_MICROFONE
        # A mesma falha se repete a cada tentativa; no log, uma vez basta
        if str(erro) != self._ultima_falha:
            self._ultima_falha = str(erro)
            print(f"[Ativação] {o_que}, use F9: {erro}")

    def _status_de_espera(self):
        if self._pausado.is_set():
            return "Parado. Aperte F9 ou Iniciar para voltar", Estado.PARADO
        if self._detector:
            return f"Diga '{self._detector.frase}' ou aperte F9", Estado.ESPERANDO
        return "Aperte F9 ou Iniciar para falar", Estado.ESPERANDO

    def _esperar_ativacao(self) -> bool:
        """True se é hora de ouvir um comando; False se o estado mudou"""
        if self._detector and not self._pausado.is_set():
            try:
                detectou = self._detector.esperar(self._deve_interromper)
                self._ultima_falha = None
            except Exception as e:
                self._anotar_falha("Falha no microfone", e)
                return False
            return (detectou or self._pedido.is_set()) and not self._encerrar.is_set()

        estava_pausado = self._pausado.is_set()
        while not self._encerrar.is_set():
            if self._pedido.wait(0.2):
                return not self._encerrar.is_set()
            if self._pausado.is_set() != estava_pausado or self._hora_de_tentar():
                return False
        return False

    def _deve_interromper(self) -> bool:
        return (self._pedido.is_set() or self._pausado.is_set()
                or self._encerrar.is_set())
