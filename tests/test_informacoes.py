"""Testes de previsão do tempo, notícias e resumo do dia. A internet é simulada."""

import importlib
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.informacoes import (  # noqa: E402
    eh_resumo_do_dia, interpretar_noticias, interpretar_tempo, limpar_cidade)

HOJE = date(2026, 12, 23)
AMANHA = date(2026, 12, 24)
_WINDOWS = [
    "pyautogui", "keyboard", "config", "core.listener", "core.voice", "core.memory",
    "services.app_finder", "services.spotify_service", "services.obsidian_service",
    "services.system_service", "services.windows_service",
    "services.whatsapp_service", "services.gemini_service",
]
RSS = """<?xml version="1.0"?><rss><channel><title>g1</title>
<item><title>Primeira notícia</title></item><item><title>Segunda &amp; outra.</title></item></channel></rss>"""
CIDADES = {"results": [
    {"name": "São Carlos", "latitude": 10, "longitude": 20, "country_code": "CO"},
    {"name": "São Carlos", "latitude": -22, "longitude": -47.9, "country_code": "BR"}]}
PREVISAO = {
    "current": {"temperature_2m": 22.4, "weather_code": 0},
    "daily": {"time": ["2026-12-23", "2026-12-24"], "weather_code": [61, 95],
              "temperature_2m_min": [18.2, 17], "temperature_2m_max": [28.6, 25],
              "precipitation_probability_max": [40, None]},
}


class TesteFrases(unittest.TestCase):
    def test_tempo(self):
        for frase, esperado in [
            ("previsão do tempo", (None, None)), ("como está o tempo", (None, None)),
            ("Jarvis, qual é a previsão do tempo para amanhã?", (None, AMANHA)),
            ("vai chover amanhã em Campinas", ("Campinas", AMANHA)),
            ("vai chover hoje", (None, HOJE)), ("qual a temperatura agora", (None, None)),
            ("como está o clima em são carlos", ("São Carlos", None)),
            ("previsão do tempo em belo horizonte sexta-feira", ("Belo Horizonte", date(2026, 12, 25))),
            ("previsão do tempo para o rio de janeiro", ("Rio De Janeiro", None)),
            ("quanto tempo falta", None), ("qual a temperatura do processador", None),
            ("qual o tempo de cozimento do arroz", None), ("faz tempo que não chove", None),
            ("previsão do futuro", None), ("como está o tempo no pc", None),
        ]:
            with self.subTest(frase=frase):
                self.assertEqual(interpretar_tempo(frase, HOJE), esperado)

    def test_noticias(self):
        for frase, esperado in [
            ("notícias", (None,)), ("quais são as notícias de hoje", (None,)),
            ("me conta as últimas notícias", (None,)), ("notícias sobre tecnologia", ("tecnologia",)),
            ("notícias do mundo", ("mundo",)), ("notícias de futebol", ("futebol",)),
            ("você teve notícias da ana", None), ("abrir site de notícias", None),
        ]:
            with self.subTest(frase=frase):
                self.assertEqual(interpretar_noticias(frase), esperado)

    def test_resumo(self):
        for frase, esperado in [("Bom dia, Jarvis!", True), ("bom dia", True), ("me dá o resumo do dia", True),
                                ("bom dia para viajar", False), ("boa noite", False)]:
            with self.subTest(frase=frase):
                self.assertEqual(eh_resumo_do_dia(frase), esperado)

    def test_cidade(self):
        for fala in ["Campinas", "em Campinas.", "eu moro em campinas", "é campinas"]:
            self.assertEqual(limpar_cidade(fala), "Campinas")


class TesteServicos(unittest.TestCase):
    def setUp(self):
        self.memoria = MagicMock()
        self.memoria.obter_preferencia.return_value = None
        p = patch.dict(sys.modules, {"core.memory": self.memoria})
        p.start()
        self.addCleanup(p.stop)
        for nome in ("services.tempo_service", "services.noticias_service"):
            sys.modules.pop(nome, None)
            self.addCleanup(sys.modules.pop, nome, None)
        self.tempo = importlib.import_module("services.tempo_service")
        self.noticias = importlib.import_module("services.noticias_service")
        p = patch.object(requests, "get", side_effect=self._get)
        self.get = p.start()
        self.addCleanup(p.stop)
        self.cidades = CIDADES

    def _get(self, url, **_):
        resposta = MagicMock(content=RSS.encode())
        resposta.json.return_value = self.cidades if "geocoding" in url else PREVISAO
        return resposta

    def test_prefere_a_cidade_do_brasil_e_guarda(self):
        self.assertEqual(
            self.tempo.prever("são carlos", guardar=True),
            "Agora em São Carlos faz 22 graus, com céu limpo. Hoje: chuva fraca, mínima de 18 e "
            "máxima de 29 graus, com 40% de chance de chuva.")
        self.assertEqual(self.get.call_args.kwargs["params"]["latitude"], -22)
        self.memoria.adicionar_preferencia.assert_called_once()

    def test_cidade_guardada_e_outro_dia(self):
        self.memoria.obter_preferencia.return_value = {"name": "Campinas", "latitude": 1, "longitude": 2}
        self.assertEqual(self.tempo.prever(dia=AMANHA),
                         "Amanhã em Campinas: trovoadas, mínima de 17 e máxima de 25 graus.")
        self.assertIn("próximos sete dias", self.tempo.prever(dia=date(2027, 1, 20)))
        self.memoria.adicionar_preferencia.assert_not_called()

    def test_cidade_desconhecida_e_sem_internet(self):
        self.cidades = {}
        self.assertIn("Não encontrei", self.tempo.prever("Xyz"))
        self.get.side_effect = requests.ConnectionError
        self.assertIn("Não consegui", self.tempo.prever("Campinas"))
        self.assertIn("Não consegui", self.noticias.manchetes())

    def test_manchetes(self):
        self.assertEqual(self.noticias.manchetes("tecnologia"),
                         "Notícias de tecnologia do G1: Primeira notícia. Segunda & outra.")
        self.assertTrue(self.get.call_args.args[0].endswith("/g1/tecnologia/"))
        self.assertIn("Não tenho um canal", self.noticias.manchetes("futebol"))


class TesteConversa(unittest.TestCase):
    """O caminho completo, da fala à resposta"""

    def setUp(self):
        novos = ["services.lembretes_service", "services.tempo_service", "services.noticias_service"]
        self.mocks = {n: MagicMock(name=n) for n in _WINDOWS + novos}
        self.mocks["config"].ENVIAR_DADOS_PESSOAIS = False
        p = patch.dict(sys.modules, self.mocks)
        p.start()
        self.addCleanup(p.stop)
        for nome in [n for n in sys.modules if n.startswith("core.brain")] + ["core.actions", "main"]:
            sys.modules.pop(nome, None)
            self.addCleanup(sys.modules.pop, nome, None)
        self.main = importlib.import_module("main")
        self.lembretes, self.tempo, self.noticias = (self.mocks[n] for n in novos)
        self.lembretes.criar.return_value = "Marcado."
        self.tempo.prever.return_value = "Sol."
        self.noticias.manchetes.return_value = "Manchetes."
        self.mocks["services.system_service"].controlar_sistema.return_value = {"mensagem": "São 8 horas."}
        self.falas = []
        self.mocks["core.voice"].falar.side_effect = lambda texto, **_: self.falas.append(texto)

    def _dizer(self, frase):
        self.falas.clear()
        self.main.ouvir.return_value = frase
        self.main.ciclo_de_comando()
        return self.falas[1]

    def test_pergunta_a_hora(self):
        self.assertEqual(self._dizer("me lembra de ligar pra ana"), "Para que horas?")
        self.assertEqual(self._dizer("às 20h"), "Marcado.")
        self.assertEqual(self.lembretes.criar.call_args.args[0].texto, "ligar pra ana")

    def test_desiste_ou_muda_de_assunto(self):
        self._dizer("me lembra de ligar pra ana")
        self.assertIn("não marquei", self._dizer("cancela"))
        self._dizer("me lembra de ligar pra ana")
        self._dizer("abrir discord")
        self.mocks["services.app_finder"].abrir_app.assert_called_once_with("discord")
        self.lembretes.criar.assert_not_called()

    def test_pergunta_a_cidade_uma_vez(self):
        self.tempo.cidade_salva.return_value = False
        self.assertIn("cidade", self._dizer("vai chover hoje"))
        self.assertEqual(self._dizer("moro em campinas"), "Sol.")
        self.tempo.prever.assert_called_once_with("Campinas", date.today(), guardar=True)

    def test_texto_do_lembrete_nao_aciona_comandos(self):
        self._dizer("me lembra de mandar mensagem pra mãe às 20h")
        self._dizer("me lembra de desligar o computador às 23h")
        self.mocks["services.whatsapp_service"].controlar_whatsapp.assert_not_called()
        self.mocks["services.system_service"].controlar_sistema.assert_not_called()

    def test_bom_dia(self):
        self.lembretes.listar.return_value = "Lembretes de hoje: prova."
        self.assertEqual(self._dizer("bom dia"), "São 8 horas. Sol. Lembretes de hoje: prova. Manchetes.")


if __name__ == "__main__":
    unittest.main()
