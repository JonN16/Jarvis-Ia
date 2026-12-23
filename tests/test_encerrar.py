"""
Testes do encerramento do Jarvis com serviços simulados.

Rodam em qualquer sistema, sem microfone, voz, teclado ou Gemini:
    python -m unittest discover tests
"""

import importlib
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from tests.apoio import da_ia  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Tudo que depende de Windows, hardware ou rede
_SIMULADOS = [
    "psutil", "keyboard", "pyautogui", "speech_recognition",
    "config", "services.app_finder", "services.spotify_service",
    "services.obsidian_service", "services.system_service",
    "services.windows_service", "services.whatsapp_service",
    "services.gemini_service", "ui.interface", "ui.bandeja", "core.wake_word",
    "services.lembretes_service", "services.tempo_service", "services.noticias_service",
]
_REAIS = ["main", "core.actions", "core.ativacao", "core.brain", "core.listener", "core.voice", "core.memory"]


class JanelaFalsa:
    """Fica aberta até o encerramento, como a janela real, e guarda os status"""

    def __init__(self, ao_iniciar, ao_parar, encerrar):
        self.encerrar = encerrar
        self.status = []
        self.rodando = threading.Event()

    def rodar(self, mostrar, bandeja, escondida):
        self.escondida = escondida
        self.rodando.set()
        self.encerrar.wait()

    def atualizar_status(self, texto, estado):
        self.status.append(texto)

    def atualizar_comando(self, comando):
        pass


class TesteEncerrar(unittest.TestCase):
    def setUp(self):
        self.mocks = {nome: MagicMock() for nome in _SIMULADOS}
        p = patch.dict(sys.modules, self.mocks)
        p.start()
        self.addCleanup(p.stop)
        for nome in _REAIS:
            sys.modules.pop(nome, None)

        self.mocks["ui.interface"].JarvisInterface = JanelaFalsa
        # Sem detector, só o F9 ativa o Jarvis
        self.mocks["core.wake_word"].DetectorWakeWord.side_effect = ImportError

        self.main = importlib.import_module("main")
        self.brain = sys.modules["core.brain"]
        self.voice = sys.modules["core.voice"]

        # Motor de voz lento: registra a fala só quando ela termina
        self.falas = []

        def dizer(texto, cancelada):
            if not cancelada.wait(0.05):
                self.falas.append(texto)
        p = patch.object(self.voice, "_dizer", dizer)
        p.start()
        self.addCleanup(p.stop)

        self.teclas = {}
        self.mocks["keyboard"].add_hotkey.side_effect = self.teclas.__setitem__

        for alvo in ("salvar_historico_disco", "verificar_gemini"):
            p = patch.object(self.main, alvo, return_value=None)
            p.start()
            self.addCleanup(p.stop)
        # Aqui main() roda fora da thread principal, onde signal não funciona
        p = patch.object(self.main, "signal")
        p.start()
        self.addCleanup(p.stop)

    def _iniciar(self, escondido=False):
        t = threading.Thread(target=self.main.main, args=(escondido,), daemon=True)
        t.start()
        limite = time.time() + 5
        # Espera o primeiro "Aperte F9": _dizer o confundiria com o do fim do comando
        while time.time() < limite:
            if "f9" in self.teclas and any("Aperte F9" in s for s in self.main._janela.status):
                break
            time.sleep(0.01)
        else:
            self.fail("o Jarvis não ficou pronto")
        return t

    def _dizer(self, frase):
        with patch.object(self.main, "ouvir", return_value=frase):
            inicio = len(self.main._janela.status)
            self.teclas["f9"]()
            # O comando roda em outra thread: espera ele terminar
            limite = time.time() + 5
            while time.time() < limite and not self.main._encerrar.is_set():
                if any("Aperte F9" in s for s in self.main._janela.status[inicio + 1:]):
                    break
                time.sleep(0.01)

    def _confirmar_encerrado(self, app):
        app.join(5)
        self.assertFalse(app.is_alive(), "main() deveria ter terminado")
        # A despedida terminou de ser falada antes de main() retornar, uma vez só
        self.assertEqual(self.falas[-1], "Até mais!")
        self.assertEqual(sum("Até mais" in f for f in self.falas), 1)
        self.mocks["keyboard"].unhook_all_hotkeys.assert_called_once()

    def test_voz_encerrar_fecha_depois_da_despedida(self):
        app = self._iniciar()
        self._dizer("encerrar")
        self._confirmar_encerrado(app)

    def test_esc_em_outro_programa_nao_fecha(self):
        app = self._iniciar()
        self.assertEqual(list(self.teclas), ["f9"])
        self.main._encerrar.set()
        self._confirmar_encerrado(app)

    def test_encerrar_pelo_icone_fecha(self):
        app = self._iniciar()
        _, encerrar = self.mocks["ui.bandeja"].abrir_bandeja.call_args.args
        encerrar.set()
        self._confirmar_encerrado(app)
        self.mocks["ui.bandeja"].abrir_bandeja.return_value.fechar.assert_called_once()

    def test_escondido_abre_calado(self):
        app = self._iniciar(escondido=True)
        self.main._janela.rodando.wait(5)
        self.assertTrue(self.main._janela.escondida)
        self.main.verificar_gemini.assert_not_called()
        self.assertEqual(self.falas, [])
        self.main._encerrar.set()
        self._confirmar_encerrado(app)

    def test_encerrar_decidido_pela_ia_fecha(self):
        app = self._iniciar()
        self.mocks["services.gemini_service"].pensar.return_value = da_ia("encerrar", "", "Certo.")
        with patch.object(self.main, "obter_contexto_obsidian", return_value=""):
            self._dizer("vamos parar por hoje")
        self._confirmar_encerrado(app)

    def _perguntar(self, enviar):
        ia = self.mocks["services.gemini_service"]
        ia.pensar.return_value = da_ia("falar", "", "Certo.")
        with patch.object(self.main, "ENVIAR_DADOS_PESSOAIS", enviar), \
             patch.object(self.main, "obter_contexto_obsidian", return_value="nota pessoal"), \
             patch.object(self.main, "falar"), patch.object(self.main, "executar"), \
             patch.object(self.main, "ouvir", side_effect=["pergunta qualquer", "comando"]), \
             patch.object(self.main, "processar_comando", side_effect=[
                 None, {"acao": "falar", "parametro": "", "resposta": "ok"}]):
            self.main.ciclo_de_comando()
            self.main.ciclo_de_comando()
        return ia

    def test_dados_pessoais_nao_vao_para_a_ia(self):
        ia = self._perguntar(False)
        ia.pensar.assert_called_once_with("pergunta qualquer", None)
        ia.adicionar_ao_historico.assert_not_called()

    def test_dados_pessoais_vao_se_o_usuario_permitir(self):
        ia = self._perguntar(True)
        ia.pensar.assert_called_once_with("pergunta qualquer", "nota pessoal")
        ia.adicionar_ao_historico.assert_any_call("user", "comando")

    def test_fechar_a_janela_encerra(self):
        app = self._iniciar()
        self.main._janela.encerrar.set()
        self._confirmar_encerrado(app)

    def test_outro_comando_nao_fecha(self):
        app = self._iniciar()
        self.mocks["services.system_service"].controlar_sistema.return_value = {
            "sucesso": True, "mensagem": "São dez horas."}
        self._dizer("que horas são")
        app.join(0.8)
        self.assertTrue(app.is_alive())
        self.main._encerrar.set()
        self._confirmar_encerrado(app)

    def test_frases_que_encerram(self):
        for frase in ["encerrar", "Jarvis, encerrar", "encerrar o jarvis",
                      "desligar", "desligar o sistema", "encerra por favor", "goodbye"]:
            with self.subTest(frase=frase):
                self.assertEqual(self.brain.processar_comando(frase)["acao"], "encerrar")
        self.mocks["services.windows_service"].encerrar_processo_janela.assert_not_called()

    def test_palavra_no_meio_da_frase_nao_encerra(self):
        for modulo, funcao in [("system_service", "controlar_sistema"),
                               ("whatsapp_service", "controlar_whatsapp")]:
            getattr(self.mocks[f"services.{modulo}"], funcao).return_value = {
                "sucesso": True, "mensagem": "ok"}
        self.mocks["services.windows_service"].encerrar_processo_janela.return_value = (True, "ok")
        for frase in ["manda mensagem pra mãe dizendo que vou desligar o celular",
                      "desligar o computador", "encerrar o chrome",
                      "como desligar a luz da sala"]:
            with self.subTest(frase=frase):
                r = self.brain.processar_comando(frase)
                self.assertNotEqual((r or {}).get("acao"), "encerrar")

    def _interromper(self, fala, pendente=None):
        """Diz a fala logo depois de calar o Jarvis; devolve o que ele falou"""
        self.main._estado_pendente = pendente
        with patch.object(self.main, "ouvir", return_value=fala), \
             patch.object(self.main, "falar") as falar, \
             patch.object(self.main, "executar") as executar:
            self.main.ciclo_de_comando(True)
        return [c.args[0] for c in falar.call_args_list] + [
            c.args[0]["resposta"] for c in executar.call_args_list]

    def test_interromper_e_pedir_silencio_nao_responde(self):
        for fala in ["para", "para de falar", "chega", "Jarvis, fica quieto", "pode parar"]:
            with self.subTest(fala=fala):
                self.assertEqual(self._interromper(fala), [])

    def test_interromper_com_outro_comando_executa_sem_perguntar(self):
        self.mocks["services.system_service"].controlar_sistema.return_value = {
            "sucesso": True, "mensagem": "São dez horas."}
        self.assertEqual(self._interromper("que horas são"), ["São dez horas."])

    def test_interromper_a_pergunta_do_whatsapp(self):
        pendente = {"tipo": "whatsapp_mensagem", "contato": "Ana"}
        self.assertEqual(self._interromper("para", pendente), ["Ok, mensagem cancelada."])
        self.assertIsNone(self.main._estado_pendente)

    def test_so_ouve_depois_de_perguntar(self):
        ordem = []
        with patch.object(self.main, "calibrar", lambda: ordem.append("calibrar")), \
             patch.object(self.main, "falar", lambda t, aguardar=False: ordem.append((t, aguardar))), \
             patch.object(self.main, "ouvir", lambda: ordem.append("ouvir")):
            self.main.ciclo_de_comando()
        self.assertEqual([ordem[0], ordem[2]], ["calibrar", "ouvir"])
        self.assertIn(ordem[1][0], self.main.CHAMADAS)
        self.assertTrue(ordem[1][1])

    def test_despedida_nao_trava_se_a_voz_falhar(self):
        with patch.object(self.voice, "_dizer", lambda *_: time.sleep(3)), \
             patch.object(self.voice, "TIMEOUT_FALA", 0.1):
            inicio = time.time()
            self.voice.falar("tchau", aguardar=True)
        self.assertLess(time.time() - inicio, 2)


if __name__ == "__main__":
    unittest.main()
