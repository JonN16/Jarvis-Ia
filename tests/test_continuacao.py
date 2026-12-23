"""Depois de responder, o Jarvis ouve sem "hey jarvis", mas só atende o que é para ele."""

import json
import threading
import time

import pytest

from core.ativacao import Ativador, Estado
from core.continuacao import CHAMOU, CapturaFala, eh_despedida, parece_pedido, tirar_chamado
from tests.apoio import da_ia  # noqa: E402


# ── Separar a fala do silêncio ───────────────────────────────────────

def _capturar(vozes, segundos=6):
    """Entrega um bloco por valor de voz; devolve (fala, blocos lidos)"""
    captura = CapturaFala(segundos)
    for n, voz in enumerate(vozes, 1):
        fala = captura.receber(bytes([n % 256]), voz)
        if captura.terminou:
            return fala, n
    return None, None


def test_silencio_encerra_a_escuta():
    assert _capturar([0.0] * 200) == (None, 79)


def test_fala_vem_inteira_com_um_pouco_de_antes():
    fala, _ = _capturar([0.0] * 20 + [0.9] * 10 + [0.0] * 50)
    assert fala == bytes(range(15, 42))


def test_pausa_curta_nao_corta_a_fala():
    fala, _ = _capturar([0.0] * 10 + [0.9] * 10 + [0.0] * 8 + [0.9] * 10 + [0.0] * 50)
    assert len(fala) > 28


def test_fim_da_voz_do_jarvis_e_estalos_nao_contam():
    assert _capturar([0.9] * 6 + [0.0] * 200)[0] is None
    assert _capturar([0.0] * 20 + [0.9] * 2 + [0.0] * 200)[0] is None


def test_quem_comeca_no_fim_do_tempo_pode_terminar():
    assert _capturar([0.0] * 77 + [0.9] * 20 + [0.0] * 50)[0]


def test_voz_baixa_ao_fundo_nao_prolonga_a_fala():
    captura = CapturaFala(4)
    volumes = [100] * 10 + [2000] * 20 + [100] * 11
    falas = [captura.receber(b"x", 0.9, v) for v in volumes]
    assert falas[-1] and not any(falas[:-1])


def test_falatorio_sem_pausa_e_descartado():
    assert _capturar([0.9] * 1000)[0] is None


def _chamar(vozes, bloco_da_frase):
    """A frase de ativação é percebida neste bloco; devolve (só chamou, fala, blocos lidos)"""
    captura = CapturaFala(4)
    for n, voz in enumerate(vozes, 1):
        fala = captura.receber(b"x", voz)
        if n == bloco_da_frase:
            captura.chamou()
        if captura.terminou or captura.so_chamou:
            return captura.so_chamou, fala, n


def test_so_a_frase_de_ativacao_e_um_chamado():
    assert _chamar([0.0] * 10 + [0.9] * 10 + [0.0] * 50, 20)[0]


def test_pedido_junto_da_frase_de_ativacao_vem_inteiro():
    """"Ei, jarvis, abre o Spotify": o "abre o Spotify" não se perde"""
    so_chamou, fala, _ = _chamar([0.0] * 10 + [0.9] * 25 + [0.0] * 50, 20)
    assert not so_chamou and len(fala) >= 25


@pytest.mark.parametrize("vozes, bloco", [
    ([0.0] * 100, 20),   # a voz não foi separada do silêncio
    ([0.9] * 100, 60),   # chamou no meio da fala de uma TV
])
def test_chamado_sem_comeco_de_fala_vale_na_hora(vozes, bloco):
    so_chamou, _, lidos = _chamar(vozes, bloco)
    assert so_chamou and lidos == bloco


def test_chamado_seguido_de_falatorio_sem_fim_nao_se_perde():
    assert _chamar([0.9] * 1000, 20)[0]


# ── É para o Jarvis? ─────────────────────────────────────────────────

@pytest.mark.parametrize("fala", [
    "que horas são", "abre o discord", "e agora toca legião urbana", "volume para 50", "timer de 5 minutos",
    "me lembra de beber água às 9", "manda mensagem para ana dizendo oi", "tenta de novo",
    "quais minhas aulas amanhã", "encerrar", "próxima música", "previsão do tempo", "cancelar o timer",
    "modo estudo", "pede pro muse me lembrar da prova dia 15",
])
def test_pedidos_claros(fala):
    assert parece_pedido(fala)


@pytest.mark.parametrize("fala", [
    "vou dormir", "que horas você chega em casa", "que dia bonito", "ele falou que ia desligar o computador",
    "fala pra ana que eu já vou", "coloca no forno", "você viu o volume daquele cabelo", "os arquivos estão na mesa",
])
def test_na_duvida_quem_decide_e_a_ia(fala):
    assert not parece_pedido(fala)


@pytest.mark.parametrize("fala, esperado", [
    ("jarvis que horas são", ("que horas são", True)),
    ("ei jarvis, que horas são", ("que horas são", True)),
    ("que horas são, jarvis", ("que horas são", True)),
    ("hey jarvis", ("", True)),
    ("o jarvis é legal", ("o jarvis é legal", False)),
])
def test_chamado_pelo_nome(fala, esperado):
    assert tirar_chamado(fala) == esperado


def test_despedidas():
    assert all(map(eh_despedida, ["obrigado", "não, obrigada", "era só isso", "valeu"]))
    assert not any(map(eh_despedida, ["não entendi", "obrigado por quê", "não foi isso que eu pedi"]))


# ── main.py ──────────────────────────────────────────────────────────

@pytest.fixture
def continuar(ciclo):
    def dizer(frase):
        ciclo.main.transcrever.return_value = frase
        return ciclo.main.ciclo_de_comando(audio=b"fala")
    return dizer


def test_atende_sem_perguntar_e_segue_a_conversa(ciclo, servicos, continuar):
    assert continuar("abrir discord")
    servicos.abrir_app.assert_called_once_with("discord")
    ciclo.main.falar.assert_not_called()
    ciclo.main.ouvir.assert_not_called()


@pytest.mark.parametrize("fala", ["", "obrigado", "para", "chega"])
def test_nada_a_atender_encerra_em_silencio(ciclo, continuar, fala):
    assert not continuar(fala)
    ciclo.main.falar.assert_not_called()
    ciclo.executar.assert_not_called()
    ciclo.pensar.assert_not_called()


def test_conversa_ao_lado_nao_deixa_rastro(ciclo, servicos, continuar):
    ciclo.pensar.return_value = da_ia("ignorar", "", "")
    assert not continuar("vou dormir")
    assert servicos.acionados() == set()
    ciclo.executar.assert_not_called()
    ciclo.main.salvar_historico_disco.assert_not_called()
    assert not ciclo.main._registros


def test_pergunta_continua_a_conversa_com_a_ia(ciclo, continuar):
    assert continuar("e a população de lá")
    ciclo.pensar.assert_called_once_with("e a população de lá", None, continuacao=True)
    ciclo.executar.assert_called_once()


def test_ia_reconhece_um_comando(ciclo, servicos, continuar):
    ciclo.pensar.return_value = da_ia("comando", "status do sistema")
    assert continuar("queria saber a bateria")
    servicos.controlar_sistema.assert_called_once_with("info_sistema")


@pytest.mark.parametrize("fala, da_acao, pergunta", [
    ("desligar o computador", None, "Posso desligar o computador?"),
    ("quero dormir", ("comando", "suspender"), "Posso suspender o computador?"),
    ("fecha logo esse negócio de navegador porque eu não aguento mais", ("comando", "fechar chrome"),
     "Posso fechar opera?"),
    ("já pode sair", ("encerrar",), "Quer que eu me desligue?")])
def test_o_que_faz_estrago_pede_confirmacao(ciclo, servicos, continuar, fala, da_acao, pergunta):
    ciclo.pensar.return_value = da_ia(*da_acao or ())
    assert continuar(fala)
    assert servicos.acionados() == set()
    assert ciclo.executar.call_args[0][0]["resposta"] == pergunta
    assert continuar("não")
    assert servicos.acionados() == set()


def test_confirmado_com_sim(ciclo, servicos, continuar):
    continuar("desligar o computador")
    continuar("sim")
    servicos.controlar_sistema.assert_called_once()
    assert ciclo.main._ultimo().comando == "desligar o computador"


def test_chamado_pelo_nome_dispensa_confirmacao(servicos, continuar):
    continuar("jarvis desligar o computador")
    servicos.controlar_sistema.assert_called_once()


def test_mensagem_ditada_e_conferida_antes_de_enviar(ciclo, continuar):
    ciclo.falar_comando("manda mensagem para ana")
    assert continuar("chego em 10 minutos")
    ciclo.controlar_whatsapp.assert_not_called()
    assert "Envio para Ana: chego em 10 minutos?" == ciclo.executar.call_args[0][0]["resposta"]
    continuar("sim")
    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Ana", mensagem="chego em 10 minutos")


def test_depois_de_hey_jarvis_a_mensagem_vai_direto(ciclo):
    ciclo.falar_comando("manda mensagem para ana")
    ciclo.falar_comando("chego em 10 minutos")
    ciclo.controlar_whatsapp.assert_called_once()


# ── Ativador ─────────────────────────────────────────────────────────

class Detector:
    frase = "hey jarvis"

    def __init__(self):
        self.chamou = threading.Event()
        self.falas = []       # o que ouvir_fala devolve; vazio espera ser interrompido
        self.escutas = 0

    def esperar(self, interromper):
        while not interromper():
            if self.chamou.wait(0.002):
                self.chamou.clear()
                return True
        return False

    def ouvir_fala(self, segundos, interromper):
        self.escutas += 1
        if self.falas:
            return self.falas.pop(0)
        while not interromper():
            time.sleep(0.002)
        return None


@pytest.fixture
def jarvis():
    class Sim:
        detector = Detector()
        encerrar = threading.Event()
        falando = False
        chamadas = []
        estados = []

        def ciclo(self, interrompeu, audio=None):
            self.chamadas.append((interrompeu, audio))
            return True

        def calar(self):
            estava, self.falando = self.falando, False
            return estava

        def ate(self, condicao):
            limite = time.time() + 5
            while not condicao():
                assert time.time() < limite, (self.chamadas, self.estados)
                time.sleep(0.002)

        def comecar(self, segundos=6):
            self.ativador = Ativador(self.ciclo, self.encerrar, lambda: self.detector,
                                     lambda texto, estado: self.estados.append(estado),
                                     self.calar, lambda: self.falando, segundos)
            self.thread = threading.Thread(target=self.ativador.rodar, daemon=True)
            self.thread.start()
            self.ativador.pedir_comando()
            self.ate(lambda: self.chamadas)

    sim = Sim()
    sim.detector, sim.encerrar, sim.chamadas, sim.estados = Detector(), threading.Event(), [], []
    yield sim
    sim.encerrar.set()
    sim.thread.join(5)
    assert not sim.thread.is_alive()


def test_continua_e_volta_a_esperar_no_silencio(jarvis):
    jarvis.detector.falas = [b"oi", None]
    jarvis.comecar()
    jarvis.ate(lambda: jarvis.detector.escutas == 2 and jarvis.estados[-1] is Estado.ESPERANDO)
    time.sleep(0.05)
    assert jarvis.chamadas == [(False, None), (False, b"oi")]
    assert jarvis.detector.escutas == 2
    assert not jarvis.ativador.em_comando()


def test_nao_abre_o_microfone_enquanto_fala(jarvis):
    jarvis.falando = True
    jarvis.ciclo_original = jarvis.ciclo

    def ciclo(interrompeu, audio=None):
        jarvis.falando = True
        return jarvis.ciclo_original(interrompeu, audio)
    jarvis.ciclo = ciclo
    jarvis.comecar()
    time.sleep(0.05)
    assert jarvis.detector.escutas == 0
    jarvis.falando = False
    jarvis.ate(lambda: jarvis.detector.escutas == 1)
    # Enquanto o microfone está aberto, os lembretes esperam
    assert jarvis.ativador.em_comando()


def test_f9_e_hey_jarvis_durante_a_escuta(jarvis):
    jarvis.comecar()
    jarvis.ate(lambda: jarvis.detector.escutas == 1)
    jarvis.detector.falas = [CHAMOU]
    jarvis.ativador.pedir_comando()
    jarvis.ate(lambda: len(jarvis.chamadas) >= 3)
    assert jarvis.chamadas[1:3] == [(False, None)] * 2


def test_hey_jarvis_ainda_interrompe_a_fala(jarvis):
    def ciclo(interrompeu, audio=None):
        jarvis.falando = not jarvis.chamadas
        jarvis.chamadas.append((interrompeu, audio))
        return True
    jarvis.ciclo = ciclo
    jarvis.comecar()
    jarvis.detector.chamou.set()
    jarvis.ate(lambda: len(jarvis.chamadas) == 2)
    assert jarvis.chamadas[1] == (True, None)


def test_parar_fecha_o_microfone(jarvis):
    jarvis.comecar()
    jarvis.ate(lambda: jarvis.detector.escutas == 1)
    jarvis.ativador.pausar()
    jarvis.ate(lambda: jarvis.estados[-1] is Estado.PARADO)
    assert len(jarvis.chamadas) == 1


def test_barulho_nao_gasta_a_vez(jarvis):
    def ciclo(interrompeu, audio=None):
        jarvis.chamadas.append((interrompeu, audio))
        return None if audio else True
    jarvis.ciclo = ciclo
    jarvis.detector.falas = [b"tosse"] * 5
    jarvis.comecar()
    jarvis.ate(lambda: jarvis.detector.escutas == 3)
    jarvis.ate(lambda: jarvis.estados[-1] is Estado.ESPERANDO)
    time.sleep(0.05)
    # Mas uma TV ligada não o prende para sempre
    assert jarvis.detector.escutas == 3


def test_da_para_desligar(jarvis):
    jarvis.comecar(segundos=0)
    jarvis.ate(lambda: jarvis.estados[-1] is Estado.ESPERANDO)
    time.sleep(0.05)
    assert jarvis.detector.escutas == 0


def test_microfone_que_some_na_continuacao_volta_depois(jarvis, monkeypatch):
    monkeypatch.setattr("core.ativacao.ESPERA_MICROFONE", 0.05)
    esperar = jarvis.detector.esperar

    def falhar(*_):
        jarvis.detector.esperar = jarvis.detector.ouvir_fala = falhar
        raise OSError("sem microfone")
    jarvis.detector.ouvir_fala = falhar
    jarvis.comecar()
    time.sleep(0.2)
    assert not jarvis.ativador.em_comando()
    jarvis.detector.esperar = esperar
    jarvis.detector.chamou.set()
    jarvis.ate(lambda: len(jarvis.chamadas) == 2)
