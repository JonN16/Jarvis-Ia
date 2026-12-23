"""
Testes do envio de mensagens pelo WhatsApp.

Tudo que toca no Windows, no microfone, na rede ou no disco é substituído por
simulações: nenhum teste envia mensagem nem suspende a máquina.

Rodar na raiz do projeto: python -m pytest
"""

import importlib
import sys
import unittest
from unittest.mock import MagicMock, call, patch

from tests.apoio import esquecer_modulos
from tests.apoio import da_ia  # noqa: E402

_SIMULADOS = [
    "pyautogui", "keyboard",
    "core.listener", "core.actions", "core.voice", "core.memory",
    "services.app_finder", "services.spotify_service", "services.obsidian_service",
    "services.system_service", "services.windows_service",
    "services.whatsapp_service", "services.gemini_service",
    "services.lembretes_service", "services.tempo_service", "services.noticias_service",
]


class BaseJarvis(unittest.TestCase):
    def setUp(self):
        esquecer_modulos()
        simulados = {nome: MagicMock(name=nome) for nome in _SIMULADOS}
        isolamento = patch.dict(sys.modules, simulados)
        isolamento.start()
        self.addCleanup(isolamento.stop)
        self.main = importlib.import_module("main")

        navegador = patch("webbrowser.open")
        self.abrir_site = navegador.start()
        self.addCleanup(navegador.stop)

        self.spotify = simulados["services.spotify_service"]
        self.janelas = simulados["services.windows_service"]
        self.obsidian = simulados["services.obsidian_service"]
        self.apps = simulados["services.app_finder"]
        self.teclado = simulados["pyautogui"]
        self.whatsapp = simulados["services.whatsapp_service"].controlar_whatsapp
        self.whatsapp.return_value = {"mensagem": "ok"}
        self.sistema = simulados["services.system_service"].controlar_sistema
        self.sistema.return_value = {"mensagem": "ok"}
        self.spotify.controlar_spotify.return_value = {"mensagem": "ok"}
        self.janelas.controlar_janela.return_value = {"mensagem": "ok"}
        self.spotify.buscar_musica.return_value = {"mensagem": "ok"}
        self.obsidian.criar_nota.return_value = (True, "ok")

    def falar_para_jarvis(self, *falas):
        """Simula um aperto de F9 para cada fala."""
        for fala in falas:
            self.main.ouvir.return_value = fala
            self.main.ciclo_de_comando()

    def assert_so_enviou(self, contato, mensagem):
        self.whatsapp.assert_called_once_with("enviar", contato=contato, mensagem=mensagem)
        self.assert_nenhuma_outra_acao()

    def assert_nenhuma_outra_acao(self):
        for servico in (
            self.sistema, self.spotify.controlar_spotify, self.janelas.controlar_janela,
            self.janelas.encerrar_processo_janela, self.apps.abrir_app,
            self.obsidian.aprender_informacao, self.obsidian.salvar_preferencia,
            self.obsidian.criar_nota, self.teclado.press,
            self.abrir_site, self.main.limpar_historico, self.main.pensar,
        ):
            servico.assert_not_called()
        for chamada in self.main.executar.call_args_list:
            self.assertEqual(chamada.args[0]["acao"], "falar")


class MensagemNaMesmaFrase(BaseJarvis):
    def test_vou_dormir_nao_suspende_o_pc(self):
        self.falar_para_jarvis("manda mensagem pro joão dizendo que vou dormir")
        self.assert_so_enviou("João", "vou dormir")

    def test_texto_da_mensagem_nao_aciona_outros_comandos(self):
        textos = [
            "vou desligar o computador", "pode encerrar", "abre o chrome",
            "fecha o discord", "tocar música no spotify", "aumentar o volume para 80",
            "lembra que amanhã tem prova", "meu nome é pedro", "a senha é 1234",
            "me fala que horas você chega", "pesquisar no google", "minimizar tudo",
            "nova conversa", "esquece tudo", "cancela o jantar",
        ]
        for texto in textos:
            with self.subTest(texto=texto):
                self.setUp()
                self.falar_para_jarvis(f"manda mensagem pro joão dizendo {texto}")
                self.assert_so_enviou("João", texto)

    def test_outras_formas_de_pedir_o_envio(self):
        pedidos = [
            "jarvis, manda uma mensagem pro joão dizendo que vou dormir",
            "por favor envie uma mensagem para o joão dizendo que vou dormir",
            "você pode mandar mensagem pra joão dizendo que vou dormir",
            "abre o whatsapp e manda mensagem pro joão dizendo que vou dormir",
            "manda mensagem no whatsapp pro joão dizendo que vou dormir",
            "manda mensagem ao joão dizendo que vou dormir",
            "manda um zap pro joão dizendo que vou dormir",
            "fala pro joão que vou dormir",
            "pode falar pro joão que vou dormir",
            "boa noite, diz pro joão que vou dormir",
            "agora que acabei tudo manda mensagem pro joão dizendo que vou dormir",
            "agora que acabei tudo fala pro joão que vou dormir",
        ]
        for pedido in pedidos:
            with self.subTest(pedido=pedido):
                self.setUp()
                self.falar_para_jarvis(pedido)
                self.assert_so_enviou("João", "vou dormir")

    def test_mensagem_que_parece_outro_envio_nao_troca_o_contato(self):
        self.falar_para_jarvis("fala pra ana que manda mensagem para o pedro dizendo oi")
        self.assert_so_enviou("Ana", "manda mensagem para o pedro dizendo oi")

    def test_sem_separador_nao_aciona_outro_comando(self):
        self.falar_para_jarvis("manda mensagem pro joão vou dormir")
        self.assert_nenhuma_outra_acao()

    def test_sem_contato_pergunta_para_quem(self):
        self.falar_para_jarvis("manda mensagem dizendo que vou dormir")
        self.whatsapp.assert_not_called()
        self.assert_nenhuma_outra_acao()


class PerguntaOContato(BaseJarvis):
    def test_pedidos_sem_contato_perguntam_para_quem(self):
        for pedido in ["mandar mensagem no whatsapp", "manda mensagem", "quero enviar uma mensagem",
                       "mandar um zap", "mandar mensagem para o whatsapp"]:
            with self.subTest(pedido=pedido):
                self.setUp()
                self.falar_para_jarvis(pedido)
                self.whatsapp.assert_not_called()
                self.assert_nenhuma_outra_acao()
                self.assertEqual(self.main.executar.call_args.args[0]["resposta"],
                                 "Para quem você quer mandar mensagem?")

    def test_contato_e_depois_mensagem(self):
        for resposta in ["joão", "pro joão", "é para o joão", "manda pro joão",
                         "manda mensagem pro joão no whatsapp"]:
            with self.subTest(resposta=resposta):
                self.setUp()
                self.falar_para_jarvis("mandar mensagem no whatsapp", resposta)
                self.whatsapp.assert_not_called()
                self.falar_para_jarvis("vou dormir")
                self.assert_so_enviou("João", "vou dormir")

    def test_contato_e_mensagem_na_mesma_resposta(self):
        self.falar_para_jarvis("mandar mensagem no whatsapp", "pro joão dizendo que vou dormir")
        self.assert_so_enviou("João", "vou dormir")

    def test_mensagem_dita_no_pedido_nao_se_perde(self):
        self.falar_para_jarvis("manda mensagem no whatsapp dizendo que vou dormir", "joão")
        self.assert_so_enviou("João", "vou dormir")

    def test_cancelar_em_vez_de_dizer_o_contato(self):
        self.falar_para_jarvis("mandar mensagem no whatsapp", "cancela")
        self.whatsapp.assert_not_called()
        self.assertIsNone(self.main._estado_pendente)
        self.assert_nenhuma_outra_acao()


class MensagemNaFalaSeguinte(BaseJarvis):
    def responder(self, fala):
        self.falar_para_jarvis("manda mensagem pro joão")
        self.whatsapp.assert_not_called()  # a tela só aparece quando há o que enviar
        self.falar_para_jarvis(fala)

    def test_vou_para_casa_agora_e_enviada(self):
        self.responder("vou para casa agora")
        self.assert_so_enviou("João", "vou para casa agora")

    def test_palavras_de_cancelamento_dentro_da_mensagem(self):
        for fala in ["não vou conseguir ir", "cancela o jantar", "esquece o que eu falei",
                     "para de me ligar", "comparado com ontem está melhor",
                     "vou dormir", "nova conversa"]:
            with self.subTest(fala=fala):
                self.setUp()
                self.responder(fala)
                self.assert_so_enviou("João", fala)

    def test_cancelamento_explicito(self):
        for fala in ["cancela", "Cancelar.", "jarvis, cancela", "cancela a mensagem",
                     "cancela o envio por favor", "esquece", "esquece isso",
                     "deixa pra lá", "não", "para", "não envia", "não manda a mensagem",
                     "não quero mais enviar", "não, cancela",
                     "pode cancelar", "quero cancelar", "cancela aí", "não quero mais",
                     "melhor não"]:
            with self.subTest(fala=fala):
                self.setUp()
                self.responder(fala)
                self.whatsapp.assert_not_called()
                self.assert_nenhuma_outra_acao()
                self.assertIsNone(self.main._estado_pendente)
                self.assertEqual(self.main.executar.call_args.args[0]["resposta"],
                                 "Ok, mensagem cancelada.")


class ConfirmaAConversa(BaseJarvis):
    def setUp(self):
        super().setUp()
        self.whatsapp.return_value = {"sucesso": False, "mensagem": "Achei a conversa João Pedro. É para ela?",
                                      "confirmar": "João Pedro"}
        self.falar_para_jarvis("manda mensagem pro joão dizendo que vou dormir")
        self.whatsapp.reset_mock()
        self.whatsapp.return_value = {"sucesso": True, "mensagem": "ok"}

    def test_sim_envia_para_a_conversa_achada(self):
        for fala in ["sim", "é", "é ela mesmo", "Isso, pode mandar.", "sim, é essa"]:
            with self.subTest(fala=fala):
                self.setUp()
                self.falar_para_jarvis(fala)
                self.assertEqual(self.whatsapp.call_args_list, [
                    call("lembrar_conversa", contato="João", conversa="João Pedro"),
                    call("enviar", contato="João", mensagem="vou dormir")])
                self.assert_nenhuma_outra_acao()

    def test_nao_desiste(self):
        for fala in ["não", "não é ela", "é outra pessoa"]:
            with self.subTest(fala=fala):
                self.setUp()
                self.main.pensar.return_value = da_ia("falar", "", "ok")
                self.falar_para_jarvis(fala)
                self.whatsapp.assert_not_called()
        self.assertIsNone(self.main._estado_pendente)

    def test_outro_pedido_nao_envia(self):
        self.falar_para_jarvis("que horas são")
        self.whatsapp.assert_not_called()
        self.sistema.assert_called_once_with("hora_data")


class OutrosComandosContinuam(BaseJarvis):
    def test_suspender(self):
        for fala in ["dormir", "suspender o computador"]:
            with self.subTest(fala=fala):
                self.setUp()
                self.falar_para_jarvis(fala)
                self.sistema.assert_called_once_with("suspender")
                self.whatsapp.assert_not_called()

    def test_fala_pra_mim_nao_e_mensagem(self):
        self.falar_para_jarvis("fala pra mim que horas são")
        self.sistema.assert_called_once_with("hora_data")
        self.whatsapp.assert_not_called()

    def test_comando_dirigido_a_um_app_nao_e_mensagem(self):
        self.falar_para_jarvis("fala pro spotify pausar")
        self.spotify.controlar_spotify.assert_called_once_with("pause", None)
        self.whatsapp.assert_not_called()

    def test_memoria_que_cita_mensagem(self):
        self.falar_para_jarvis("lembre que a ana manda mensagem para o pedro dizendo oi")
        self.obsidian.aprender_informacao.assert_called_once()
        self.assertEqual(self.obsidian.aprender_informacao.call_args.args[1],
                         "a ana manda mensagem para o pedro dizendo oi")
        self.whatsapp.assert_not_called()

    def test_pesquisa_que_cita_mensagem(self):
        self.falar_para_jarvis("pesquisar no google como enviar mensagem para grupo")
        self.assertIn("grupo", self.abrir_site.call_args.args[0])
        self.whatsapp.assert_not_called()

    def test_limpar_historico(self):
        self.falar_para_jarvis("nova conversa")
        self.main.limpar_historico.assert_called_once()

    def test_abrir_whatsapp(self):
        self.falar_para_jarvis("abre o whatsapp")
        self.whatsapp.assert_called_once_with("abrir")


if __name__ == "__main__":
    unittest.main()
