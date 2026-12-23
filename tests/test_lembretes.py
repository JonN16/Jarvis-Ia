"""Testes de lembretes, alarmes e timers: o que é entendido, guardado e avisado"""

import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.lembretes import Pedido, completar_hora, interpretar_lembrete  # noqa: E402
from services import lembretes_service as servico  # noqa: E402

AGORA = datetime(2026, 12, 23, 14, 0)  # quarta-feira


class TesteInterpretar(unittest.TestCase):
    def test_criar(self):
        for frase, tipo, quando, texto in [
            ("me lembra de beber água daqui a 20 minutos", "lembrete", "23 14:20", "beber água"),
            ("Jarvis, me lembre às 15h30 de ligar para o João", "lembrete", "23 15:30", "ligar para o joão"),
            ("me lembra que tenho reunião às 3", "lembrete", "23 15:00", "tenho reunião"),
            ("me lembra de pagar a conta amanhã às 9", "lembrete", "24 09:00", "pagar a conta"),
            ("me lembra amanhã às 3 e meia da tarde de estudar", "lembrete", "24 15:30", "estudar"),
            ("me lembra de sair às três horas da tarde", "lembrete", "23 15:00", "sair"),
            ("me avisa em uma hora e meia", "lembrete", "23 15:30", ""),
            ("me lembra daqui a meia hora de tirar o bolo", "lembrete", "23 14:30", "tirar o bolo"),
            ("me lembra de pegar as 2 malas às 18:15", "lembrete", "23 18:15", "pegar as 2 malas"),
            ("me lembra de estudar 2 horas às 16h", "lembrete", "23 16:00", "estudar 2 horas"),
            ("me lembra sexta às 10 de ir ao médico", "lembrete", "25 10:00", "ir ao médico"),
            ("me lembra de ver o jogo hoje às 9 da noite", "lembrete", "23 21:00", "ver o jogo"),
            ("me lembra dia 30 às 8 da manhã de renovar o seguro", "lembrete", "30 08:00", "renovar o seguro"),
            ("me lembra de mandar mensagem pra mãe às 20h", "lembrete", "23 20:00", "mandar mensagem pra mãe"),
            ("me lembra de dormir às 23h", "lembrete", "23 23:00", "dormir"),
            ("criar um lembrete para as 17h comprar pão", "lembrete", "23 17:00", "comprar pão"),
            ("me acorda às 7", "alarme", "24 07:00", ""),
            ("coloca um alarme para as 7 da manhã", "alarme", "24 07:00", ""),
            ("alarme para meia-noite", "alarme", "24 00:00", ""),
            ("timer de 5 minutos", "timer", "23 14:05", ""),
            ("coloca um timer de 10 minutos para o arroz", "timer", "23 14:10", "o arroz"),
            ("inicia um timer de vinte e cinco minutos", "timer", "23 14:25", ""),
        ]:
            with self.subTest(frase=frase):
                p = interpretar_lembrete(frase, AGORA)
                self.assertIsNotNone(p)
                self.assertEqual((p.acao, p.tipo, p.quando and f"{p.quando:%d %H:%M}", p.texto),
                                 ("criar", tipo, quando, texto))

    def test_repetidos(self):
        for frase, quando, repetir, texto in [
            ("me lembra de tomar remédio todo dia às 8 da noite", "23 20:00", 1, "tomar remédio"),
            ("me lembra todos os dias às 9 de estudar", "24 09:00", 1, "estudar"),
            ("me lembra toda segunda às 10 da aula", "28 10:00", 7, "aula"),
        ]:
            with self.subTest(frase=frase):
                p = interpretar_lembrete(frase, AGORA)
                self.assertEqual((f"{p.quando:%d %H:%M}", p.repetir, p.texto), (quando, repetir, texto))

    def test_falta_a_hora(self):
        for frase, resposta, quando in [
            ("me lembra de ligar pra ana", "às 8 da noite", "23 20:00"),
            ("me lembra de ligar pra ana", "18 horas", "23 18:00"),
            ("me lembra de ligar pra ana", "10 minutos", "23 14:10"),
            ("me lembra de ligar pra ana amanhã", "8", "24 08:00"),
            ("me lembra que tenho prova", "daqui a duas horas", "23 16:00"),
            ("coloca um timer", "3 minutos", "23 14:03"),
            ("criar alarme", "7 da manhã", "24 07:00"),
        ]:
            with self.subTest(frase=frase, resposta=resposta):
                self.assertEqual(interpretar_lembrete(frase, AGORA).acao, "falta_hora")
                self.assertEqual(f"{completar_hora(frase, resposta, AGORA).quando:%d %H:%M}", quando)
        self.assertIsNone(completar_hora("me lembra de ligar pra ana", "abrir discord", AGORA))
        self.assertIsNone(completar_hora("me lembra de ligar pra ana", "volume para 50", AGORA))

    def test_listar_e_cancelar(self):
        for frase, esperado in [
            ("quais são meus lembretes", ("listar", "")), ("meus lembretes", ("listar", "")),
            ("quanto falta para o timer", ("listar", "")),
            ("cancelar o timer", ("cancelar", "")), ("cancela o lembrete de beber água", ("cancelar", "beber água")),
            ("cancelar todos os lembretes", ("cancelar", "todos")), ("desliga o alarme", ("cancelar", "")),
        ]:
            with self.subTest(frase=frase):
                p = interpretar_lembrete(frase, AGORA)
                self.assertEqual((p.acao, p.texto), esperado)

    def test_nao_sao_lembretes(self):
        for frase in [
            "lembre que meu aniversário é em maio", "lembra que eu gosto de pizza",
            "me lembra quem descobriu o brasil", "me lembra o que eu pedi", "me lembra do último comando",
            "o que você lembra de mim", "tocar música", "abrir discord", "que horas são", "desligar o computador",
        ]:
            with self.subTest(frase=frase):
                self.assertIsNone(interpretar_lembrete(frase, AGORA))


class TesteServico(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        p = patch.object(servico, "ARQUIVO", Path(pasta.name) / "lembretes.json")
        p.start()
        self.addCleanup(p.stop)
        self.falas = []
        self.ocupado = False
        self.vigia = self._vigia()

    def _vigia(self):
        return servico.Vigia(self.falas.append, threading.Event(), lambda: self.ocupado)

    def _criar(self, tipo="lembrete", texto="beber água", quando=None, repetir=None):
        quando = quando or datetime.now() + timedelta(minutes=10)
        return servico.criar(Pedido("criar", tipo, texto, quando, repetir, timedelta(minutes=10)))

    def test_avisa_uma_vez_na_hora(self):
        quando = datetime.now() + timedelta(minutes=10)
        self._criar(quando=quando)
        self.vigia.conferir(quando - timedelta(seconds=1))
        self.assertEqual(self.falas, [])
        # Um Jarvis reaberto lê o mesmo arquivo
        self.vigia = self._vigia()
        self.vigia.conferir(quando)
        self.vigia.conferir(quando + timedelta(minutes=5))
        self.assertEqual(self.falas, ["Lembrete: beber água."])

    def test_espera_o_comando_terminar(self):
        quando = datetime.now()
        self._criar(quando=quando)
        self.ocupado = True
        self.vigia.conferir(quando)
        self.assertEqual(self.falas, [])
        self.ocupado = False
        self.vigia.conferir(quando + timedelta(seconds=5))
        self.assertEqual(len(self.falas), 1)

    def test_avisa_que_atrasou(self):
        quando = datetime.now()
        self._criar(quando=quando)
        self.vigia.conferir(quando + timedelta(hours=1))
        self.assertIn("atrasou", self.falas[0])
        self.assertIn("beber água", self.falas[0])

    def test_alarme_insiste_ate_responder(self):
        quando = datetime.now()
        self._criar("alarme", "", quando)
        for s in range(0, 600, 5):
            self.vigia.conferir(quando + timedelta(seconds=s))
        self.assertEqual(len(self.falas), servico.REPETICOES)

        self.falas.clear()
        self._criar("timer", "", quando)
        self.vigia.conferir(quando)
        self.vigia.silenciar()
        self.vigia.conferir(quando + timedelta(minutes=1))
        self.assertEqual(self.falas, ["O tempo do timer acabou."])

    def test_repetido_continua_marcado(self):
        quando = datetime.now()
        self._criar(quando=quando, repetir=1)
        self.vigia.conferir(quando + timedelta(days=3, minutes=1))
        self.assertEqual(len(self.falas), 1)
        self.assertEqual(servico._carregar()[0]["quando"], quando + timedelta(days=4))

    def test_cancelar(self):
        self._criar(texto="beber água")
        self._criar(texto="ligar pra ana")
        self._criar("timer", "")
        self.assertIn("mais de um", servico.cancelar("lembrete"))
        self.assertIn("ligar pra ana", servico.cancelar("lembrete", "ana"))
        self.assertNotIn("ana", servico.listar())
        servico.cancelar("timer")
        servico.cancelar("lembrete", "todos")
        self.assertIn("nenhum lembrete", servico.listar())
        self.assertIn("Não encontrei", servico.cancelar("alarme"))

    def test_arquivo_estragado_nao_e_perdido(self):
        servico.ARQUIVO.write_text("{estragado", encoding="utf-8")
        self._criar()
        self.assertIn("beber água", servico.listar())
        self.assertTrue(servico.ARQUIVO.with_suffix(".ilegivel.json").exists())


if __name__ == "__main__":
    unittest.main()
