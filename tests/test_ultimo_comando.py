"""
Testes da memória do último comando: lembrar, contar e refazer.
Nada é executado de verdade: o Windows e os serviços são simulados.
"""

import importlib
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.ultimo_comando import eh_sim, interpretar  # noqa: E402
from tests.apoio import da_ia  # noqa: E402

_SIMULADOS = [
    "pyautogui", "keyboard", "config", "core.listener", "core.voice", "core.memory",
    "services.app_finder", "services.spotify_service", "services.obsidian_service",
    "services.system_service", "services.windows_service",
    "services.whatsapp_service", "services.gemini_service",
    "services.lembretes_service", "services.tempo_service", "services.noticias_service",
]
RECLAMACAO = "você não fez o último comando que eu pedi"


class TesteInterpretar(unittest.TestCase):
    def _conferir(self, esperado, frases):
        for frase in frases:
            with self.subTest(frase=frase):
                self.assertEqual(interpretar(frase), esperado)

    def test_refazer(self):
        self._conferir("refazer", [
            "você não fez o último comando que eu pedi", "Você não fez o último comando.",
            "vc nao fez o último comando que eu pedi",
            "Jarvis, você não fez o que eu pedi", "mas você não executou meu comando",
            "você não fez", "não fez o comando que eu pedi", "refaz o último comando",
            "refaça o último comando por favor", "repete o último comando", "tenta de novo",
            "pode tentar de novo", "faz de novo", "faz o último comando que eu pedi", "de novo",
            "tenta isso de novo", "faz o que eu pedi",
            "quero que você refaça o último pedido", "faça a última coisa que eu te pedi",
        ])

    def test_contar(self):
        self._conferir("ultimo_comando", [
            "qual foi o último comando", "qual foi a última coisa que eu pedi",
            "o que eu pedi agora há pouco", "o que foi que eu te pedi", "o que você fez",
            "você lembra do último comando", "lembra o que eu pedi",
            "você fez o último comando que eu pedi", "deu certo", "o último comando deu certo",
        ])

    def test_musica_pedida(self):
        self._conferir("musica_pedida", [
            "volta para música que eu pedi", "volta pra música que eu pedi antes",
            "coloca a música que eu pedi a um tempo atrás", "coloca a música que eu pedi há um tempo atrás",
            "toca aquela música que eu pedi", "toca de novo a música que eu pedi",
            "quero ouvir a última música que eu pedi no spotify", "coloca aquela que eu te pedi antes",
            "volta a tocar a música que eu pedi", "a música que eu pedi",
        ])
        self._conferir("musicas_pedidas", ["quais músicas eu pedi", "qual foi a última música que eu pedi"])
        self._conferir("ultimos_comandos", ["quais foram os últimos comandos", "o que eu já pedi"])

    def test_playlist_pedida(self):
        self._conferir("musica_pedida", [
            "volta para playlist anterior no spotify", "playlist anterior", "toca a playlist que eu pedi antes",
            "eu não falei para você eu não falei para você voltar para música anterior eu faltei para "
            "você voltar para playlist anterior que você tinha colocado",
            "eu falei para você voltar para playlist anterior que já colocado a mix amor",
            "volta para a playlist mix amor",
        ])
        self._conferir("musicas_pedidas", ["quais playlists eu pedi", "qual foi a playlist que eu pedi"])
        self._conferir("musica_errada", ["não foi essa playlist que eu pedi", "playlist errada"])
        self._conferir(None, [
            "tocar playlist mix amor no spotify", "colocar minha playlist treino", "playlist dj spotify",
            "lembra que a playlist que eu pedi é boa", "volta para presidente anterior",
        ])

    def test_saiu_errado(self):
        self._conferir("musica_errada", [
            "não foi essa música que eu pedi para você colocar um tempo atrás",
            "não foi essa música que eu pedi", "não é essa música", "não era essa",
            "essa não é a música que eu pedi", "você tocou a música errada", "música errada",
        ])
        self._conferir("pedido_errado", [
            "não foi isso que eu pedi", "não era isso", "não foi o que eu pedi", "você fez errado"])

    def test_queixa_ambigua(self):
        self._conferir("nao_deu_certo", ["não funcionou", "não deu certo", "ele não abriu"])

    def test_outros_pedidos(self):
        self._conferir(None, [
            "abrir o chrome de novo", "não faz sentido", "repete o que você disse",
            "você não fez o bolo", "qual foi o último filme do batman", "faz um print",
            "lembra que eu pedi pizza", "o que você sabe sobre mim", "toca outra vez do pixinguinha",
            "coloca a música vou caçar mais de um milhão de vagalumes", "tocar errada", "próxima música",
            "voltar música", "colocar música no spotify", "não é justo", "que música é essa",
            "manda mensagem pra ana dizendo tenta de novo", "encerrar", "próxima música",
        ])

    def test_sim(self):
        for fala, esperado in [("sim", True), ("pode mandar", True), ("Isso, pode mandar de novo.", True),
                               ("não", False), ("não pode", False), ("abrir chrome", False)]:
            with self.subTest(fala=fala):
                self.assertEqual(eh_sim(fala), esperado)


class TesteRefazer(unittest.TestCase):
    def setUp(self):
        self.mocks = {nome: MagicMock(name=nome) for nome in _SIMULADOS}
        self.mocks["config"].ENVIAR_DADOS_PESSOAIS = False
        p = patch.dict(sys.modules, self.mocks)
        p.start()
        self.addCleanup(p.stop)
        for nome in ("core.brain", "core.actions", "main"):
            sys.modules.pop(nome, None)
            self.addCleanup(sys.modules.pop, nome, None)
        self.main = importlib.import_module("main")
        self.gemini = self.mocks["services.gemini_service"]
        self.pensar = self.gemini.pensar
        self.gemini.repensar.return_value = None
        self.abrir_app = self.mocks["services.app_finder"].abrir_app
        self.sistema = self.mocks["services.system_service"].controlar_sistema
        self.whatsapp = self.mocks["services.whatsapp_service"].controlar_whatsapp
        self.whatsapp.return_value = {"sucesso": True, "mensagem": "Mensagem enviada para João"}
        self.mocks["services.obsidian_service"].buscar_aprendizado.return_value = []
        self.falas = []
        self.mocks["core.voice"].falar.side_effect = lambda texto, **_: self.falas.append(texto)

    def _dizer(self, *frases):
        """Diz cada frase e devolve o que o Jarvis falou depois da última"""
        for frase in frases:
            self.falas.clear()
            self.main.ouvir.return_value = frase
            self.main.ciclo_de_comando()
        return self.falas[1:]

    def _ia(self, acao, resposta="Certo.", parametro=""):
        return da_ia(acao, parametro, resposta)

    def test_refaz_o_que_falhou_sem_passar_pela_ia(self):
        self.abrir_app.side_effect = [False, True]
        self.assertIn("Não consegui", self._dizer("abrir discord")[0])
        self.assertEqual(self._dizer(RECLAMACAO), ["Vou fazer de novo: abrir discord", "Abrindo Discord"])
        self.assertEqual(self.abrir_app.call_count, 2)
        self.pensar.assert_not_called()
        self.gemini.adicionar_ao_historico.assert_not_called()

    def test_refaz_musica_que_nao_tocou(self):
        buscar = self.mocks["services.spotify_service"].buscar_musica
        buscar.side_effect = [{"mensagem": "Não consegui falar com o Spotify"}, {"mensagem": "Tocando Legião Urbana"}]
        self.assertEqual(self._dizer("tocar legião urbana", "não tocou")[-1], "Tocando Legião Urbana")
        self.assertEqual([c.args for c in buscar.call_args_list], [("legião urbana",)] * 2)

    def _spotify(self):
        buscar = self.mocks["services.spotify_service"].buscar_musica
        buscar.side_effect = lambda nome: {"mensagem": f"Tocando {nome}"}
        return lambda: [c.args[0] for c in buscar.call_args_list]

    def test_volta_para_a_musica_pedida(self):
        """As falas do teste real de 23/12/2026"""
        pedidas = self._spotify()
        self._dizer("tocar exagerado", "coloca a música vagalumes", "próxima música")
        self.assertEqual(self._dizer("volta para música que eu pedi")[-1], "Tocando vagalumes")
        self._dizer("próxima música", "coloca a música que eu pedi a um tempo atrás")
        self.assertEqual(pedidas(), ["exagerado", "vagalumes", "vagalumes", "vagalumes"])
        self._dizer("não foi essa música que eu pedi para você colocar um tempo atrás")
        self.assertEqual(pedidas()[4:], ["exagerado"])
        self.assertIn("Diga o nome dela", self._dizer("não foi essa música que eu pedi")[0])
        self.assertEqual(len(pedidas()), 5)
        self.assertIn("exagerado; vagalumes", self._dizer("quais músicas eu pedi")[0])
        self.pensar.assert_not_called()
        self.gemini.adicionar_ao_historico.assert_not_called()

    def _playlists(self):
        controlar = self.mocks["services.spotify_service"].controlar_spotify
        controlar.side_effect = lambda acao, nome=None: {"mensagem": f"Tocando {nome}"}
        return lambda: [c.args for c in controlar.call_args_list]

    def test_volta_para_a_playlist_anterior(self):
        """As falas do segundo teste real de 23/12/2026"""
        pedidas = self._playlists()
        mix, dj = ("playlist", "mix amor"), ("playlist", "dj")
        for reclamacao in [
            "volta para playlist anterior no spotify",
            "eu não falei para você eu não falei para você voltar para música anterior eu faltei para "
            "você voltar para playlist anterior que você tinha colocado",
            "eu falei para você voltar para playlist anterior que já colocado a mix amor",
        ]:
            with self.subTest(reclamacao=reclamacao):
                antes = len(pedidas())
                self._dizer("tocar playlist mix amor no spotify", "tocar playlist dj no spotify", reclamacao)
                self.assertEqual(pedidas()[antes:], [mix, dj, mix])
        self.pensar.assert_not_called()

    def test_playlist_que_eu_pedi_depois_de_uma_musica(self):
        pedidas = self._playlists()
        self._spotify()
        self._dizer("tocar playlist mix amor", "tocar vagalumes", "volta para a playlist anterior")
        self.assertEqual(pedidas(), [("playlist", "mix amor")] * 2)
        self.assertIn("mix amor", self._dizer("quais playlists eu pedi")[0])

    def test_volta_a_playlist_citada_pela_ia(self):
        pedidas = self._playlists()
        self.pensar.return_value = self._ia("musica_pedida")
        self._dizer("tocar playlist mix amor", "tocar playlist treino", "tocar playlist dj",
                    "eu queria mesmo era aquela mix amor")
        self.assertEqual(pedidas()[-1], ("playlist", "mix amor"))

    def test_playlist_nova_no_pedido_de_volta(self):
        pedidas = self._playlists()
        self._dizer("tocar playlist mix amor", "volta para a playlist rock nacional")
        self.assertEqual(pedidas()[-1], ("playlist", "rock nacional"))

    def test_playlist_errada_nao_se_repete(self):
        pedidas = self._playlists()
        self.assertIn("nome completo da playlist",
                      self._dizer("tocar playlist dj", "não foi essa playlist que eu pedi")[0])
        self.assertEqual(len(pedidas()), 1)

    def test_playlist_no_texto_da_mensagem(self):
        self._playlists()
        self._dizer("tocar playlist mix amor", "manda mensagem pra ana dizendo toca a playlist que eu pedi")
        self.whatsapp.assert_called_once_with("enviar", contato="Ana", mensagem="toca a playlist que eu pedi")

    def test_ia_entende_a_volta_dita_de_outro_jeito(self):
        pedidas = self._spotify()
        self.pensar.return_value = self._ia("musica_pedida")
        self._dizer("coloca a música vagalumes", "próxima música", "bota aquela lá do começo")
        self.assertEqual(pedidas(), ["vagalumes"] * 2)
        self.pensar.assert_called_once_with("bota aquela lá do começo", None)

    def test_sem_musica_para_voltar(self):
        pedidas = self._spotify()
        self.assertIn("Diga o nome dela", self._dizer("volta para a música que eu pedi")[0])
        self.assertEqual(pedidas(), [])

    def test_pedido_errado_nao_se_repete(self):
        pedidas = self._spotify()
        fala, = self._dizer("coloca a música vagalumes", "não foi essa música que eu pedi")
        self.assertIn("junto com o do artista", fala)
        self.assertEqual(pedidas(), ["vagalumes"])
        fala, = self._dizer("abrir discord", "não foi isso que eu pedi")
        self.assertIn("Você pediu: abrir discord", fala)
        self.abrir_app.assert_called_once()

    def test_nao_era_isso_numa_conversa_vai_para_a_ia(self):
        self.pensar.return_value = self._ia("falar", "Entendi, vamos de novo.")
        self.assertEqual(self._dizer("me conta uma história", "não era isso"), ["Entendi, vamos de novo."])

    def test_lista_os_ultimos_pedidos(self):
        fala, = self._dizer("abrir discord", "próxima música", "quais foram os últimos comandos")
        self.assertIn("próxima música; abrir discord", fala)

    def test_reclamar_varias_vezes_continua_no_comando_original(self):
        self._dizer("abrir discord", RECLAMACAO, "tenta de novo")
        self.assertEqual([c.args for c in self.abrir_app.call_args_list], [("discord",)] * 3)

    def test_conta_o_ultimo_comando_e_o_resultado(self):
        self.abrir_app.return_value = False
        fala, = self._dizer("abrir discord", "qual foi o último comando")
        self.assertIn("abrir discord", fala)
        self.assertIn("Não consegui abrir Discord", fala)
        self.abrir_app.assert_called_once()

    def test_sem_nada_antes(self):
        self.assertIn("ainda não me pediu nada", self._dizer(RECLAMACAO)[0])
        self.assertIn("ainda não me pediu nada", self._dizer("esquece tudo", "tenta de novo")[0])

    def test_lembra_mesmo_se_o_comando_quebrou(self):
        self.sistema.side_effect = [OSError, {"mensagem": "Volume definido para 50%"}]
        with self.assertRaises(OSError):
            self._dizer("volume para 50")
        self.assertIn("Deu um erro no meio", self._dizer("qual foi o último comando")[0])
        self.assertEqual(self._dizer(RECLAMACAO)[-1], "Volume definido para 50%")

    def test_mensagem_so_e_reenviada_com_um_sim(self):
        perguntou, = self._dizer("manda mensagem pro joão dizendo oi", RECLAMACAO)
        self.assertIn("Mensagem enviada para João. Quer que eu faça de novo?", perguntou)
        self.whatsapp.assert_called_once()
        self.assertEqual(self._dizer("não"), ["Ok, não vou refazer."])
        self.whatsapp.assert_called_once()
        # A recusa não apaga o que se sabe do comando
        self.assertIn("Mensagem enviada", self._dizer("qual foi o último comando")[0])
        self._dizer(RECLAMACAO, "sim")
        self.assertEqual([c.kwargs for c in self.whatsapp.call_args_list],
                         [{"contato": "João", "mensagem": "oi"}] * 2)

    def test_mensagem_montada_em_varias_falas(self):
        self._dizer("manda mensagem", "joão", "chego já", RECLAMACAO)
        self.whatsapp.reset_mock()
        self._dizer("pode mandar")
        self.whatsapp.assert_called_once_with("enviar", contato="João", mensagem="chego já")

    def test_reclamacao_nao_vira_mensagem_nem_contato(self):
        self._dizer("manda mensagem pro joão", RECLAMACAO)
        self._dizer("cancela", "manda mensagem", "você não fez o que eu pedi")
        self.assertNotIn("enviar", [c.args[0] for c in self.whatsapp.call_args_list])

    def test_tenta_de_novo_pode_ser_o_texto_da_mensagem(self):
        self._dizer("manda mensagem pro joão", "tenta de novo")
        self.whatsapp.assert_called_with("enviar", contato="João", mensagem="tenta de novo")

    def test_pergunta_antes_de_desligar_ou_fechar(self):
        self.mocks["services.windows_service"].encerrar_processo_janela.return_value = (True, "ok")
        for frase in ["desligar o computador", "suspender", "fechar chrome"]:
            with self.subTest(frase=frase):
                self.assertIn("Quer que eu faça de novo?", self._dizer(frase, RECLAMACAO)[0])
                self._dizer("não")

    def test_outro_pedido_no_lugar_do_sim(self):
        self._dizer("desligar o computador", RECLAMACAO)
        self.assertEqual(self._dizer("abrir discord"), ["Abrindo Discord"])
        self.sistema.assert_called_once()

    def test_ia_pede_para_refazer(self):
        self.pensar.return_value = self._ia("refazer")
        self.assertEqual(self._dizer("abrir discord", "poxa, cadê aquilo que eu queria")[-1], "Abrindo Discord")
        self.assertEqual(self.abrir_app.call_count, 2)
        # Só a frase da reclamação vai para a IA, nunca o comando rápido
        self.pensar.assert_called_once_with("poxa, cadê aquilo que eu queria", None)

    def test_ia_nao_entra_em_ciclo(self):
        self.pensar.side_effect = [self._ia("falar"), self._ia("refazer"), self._ia("refazer")]
        self.assertIn("outras palavras", self._dizer("faz aquele negócio", "cadê o negócio")[-1])

    def test_nao_funcionou_numa_conversa_vai_para_a_ia(self):
        self.pensar.return_value = self._ia("falar", "Tente reiniciar o roteador.")
        self._dizer("minha internet caiu")
        self.assertEqual(self._dizer("não funcionou"), ["Tente reiniciar o roteador."])
        self.pensar.assert_called_with("não funcionou", None)
        self.abrir_app.reset_mock()
        self._dizer("abrir discord", "não funcionou")
        self.assertEqual(self.abrir_app.call_count, 2)

    def test_guarda_a_falha_de_um_app_aberto_pela_ia(self):
        self.abrir_app.return_value = False
        self.pensar.return_value = self._ia("abrir_app", "Abrindo a Steam.", "steam")
        fala, = self._dizer("quero jogar na steam", "deu certo")
        self.assertIn("Não consegui abrir steam", fala)


if __name__ == "__main__":
    unittest.main()
