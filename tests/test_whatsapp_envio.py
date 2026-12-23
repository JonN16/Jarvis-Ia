"""
Testes do envio na janela do WhatsApp, com um WhatsApp simulado.
Nada é digitado nem enviado de verdade.
"""

import importlib
import sys
import unittest
from unittest.mock import MagicMock, patch


class WhatsAppSimulado:
    """Imita a janela: uma busca no topo e um campo de mensagem embaixo"""

    def __init__(self, conversas=(), aberta=None, **defeitos):
        self.conversas = list(conversas)
        self.aberta = aberta
        self.defeitos = defeitos
        self.busca = ""
        self.rascunho = defeitos.get("rascunho", "")
        self.antes_de_colar = None
        self.foco = "mensagem" if aberta else None
        self.enviadas = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def mostrar(self):
        return not self.defeitos.get("nao_abre")

    def campo_em_foco(self, com_cabecalho=False):
        if self.foco == "busca":
            return self.Campo(self.busca, 0.1, "Pesquisar")
        if self.foco == "mensagem":
            nome = "Digite uma mensagem"
            if self.defeitos.get("nome_no_campo"):
                nome += f" para {self.aberta}"
            cabecalho = ["Dados do perfil", self.aberta, "online"]
            return self.Campo(self.rascunho, 0.95, nome, cabecalho if com_cabecalho else [])
        return None

    def teclar(self, teclas):
        if teclas == "ctrl+f" and not self.defeitos.get("busca_falha"):
            self.foco = "busca"
        elif teclas == "ctrl+z":
            self.rascunho = self.antes_de_colar
        elif teclas == "enter" and self.foco == "busca":
            achadas = [c for c in self.conversas if self.busca.lower() in c.lower()]
            if achadas:
                self.aberta, self.foco = achadas[0], "mensagem"
        elif teclas == "enter" and self.foco == "mensagem" and not self.defeitos.get("enter_falha"):
            self.enviadas.append((self.aberta, self.rascunho))
            self.rascunho = ""

    def colar(self, texto):
        if self.foco == "busca":
            self.busca = self.defeitos.get("busca_recebe", texto)
        elif self.foco == "mensagem":
            self.antes_de_colar = self.rascunho
            self.rascunho += texto


class TesteEnvio(unittest.TestCase):
    def setUp(self):
        p = patch.dict(sys.modules, {n: MagicMock() for n in ("keyboard", "pyperclip")})
        p.start()
        self.addCleanup(p.stop)
        for nome in ("services.whatsapp_janela", "services.whatsapp_service"):
            sys.modules.pop(nome, None)
            self.addCleanup(sys.modules.pop, nome, None)
        self.servico = importlib.import_module("services.whatsapp_service")
        WhatsAppSimulado.Campo = self.servico.Campo
        self.servico.esperar = lambda condicao, _segundos: condicao()

    def enviar(self, janela, contato="Lepo Lepo", mensagem="bom dia amor"):
        self.servico.JanelaWhatsApp = lambda **_: janela
        return self.servico.controlar_whatsapp("enviar", contato=contato, mensagem=mensagem)

    def test_envia_para_a_conversa_certa(self):
        for nome_no_campo in (False, True):
            for conversa in ("Lepo Lepo", "Lepo Lepo ❤️", "lépo lepo"):
                with self.subTest(conversa=conversa, nome_no_campo=nome_no_campo):
                    janela = WhatsAppSimulado([conversa], aberta="Chefe", nome_no_campo=nome_no_campo)
                    if conversa == "lépo lepo":
                        janela.conversas = ["Lepo Lepo"]
                    self.assertTrue(self.enviar(janela)["sucesso"])
                    self.assertEqual(janela.enviadas, [(janela.aberta, "bom dia amor")])

    def test_nome_parecido_pede_confirmacao(self):
        for nome_no_campo in (False, True):
            with self.subTest(nome_no_campo=nome_no_campo):
                janela = WhatsAppSimulado(["João Pedro"], nome_no_campo=nome_no_campo)
                r = self.enviar(janela, contato="João")
                self.assertEqual(r["confirmar"], "João Pedro")
                self.assertEqual((janela.enviadas, janela.rascunho), ([], ""))

    def test_nunca_envia_na_duvida(self):
        casos = {
            "nenhum resultado": WhatsAppSimulado(["Ana"], aberta="Chefe"),
            "nome contido em outro": WhatsAppSimulado(["Lepo Leporino"]),
            "busca não abre com outra conversa aberta":
                WhatsAppSimulado(["Lepo Lepo"], aberta="Chefe", busca_falha=True),
            "busca recebe outro texto": WhatsAppSimulado(["Lepo Lepo"], busca_recebe="Le"),
            "já há um rascunho": WhatsAppSimulado(["Lepo Lepo"], rascunho="oi "),
            "WhatsApp não abre": WhatsAppSimulado(["Lepo Lepo"], nao_abre=True),
        }
        for caso, janela in casos.items():
            with self.subTest(caso=caso):
                rascunho = janela.rascunho
                r = self.enviar(janela)
                self.assertFalse(r["sucesso"])
                self.assertNotIn("confirmar", r)
                self.assertEqual((janela.enviadas, janela.rascunho), ([], rascunho))

    def test_nao_diz_que_enviou_sem_confirmar(self):
        r = self.enviar(WhatsAppSimulado(["Lepo Lepo"], enter_falha=True))
        self.assertFalse(r["sucesso"])
        self.assertIn("Confira", r["mensagem"])

    def test_nao_usa_o_mouse(self):
        self.assertNotIn("pyautogui", vars(self.servico))
        self.assertNotIn("pyautogui", vars(sys.modules["services.whatsapp_janela"]))


if __name__ == "__main__":
    unittest.main()
