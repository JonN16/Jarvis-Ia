"""
Testes do envio na janela do WhatsApp, com um WhatsApp simulado.
Nada é digitado nem enviado de verdade.
"""

import importlib
import sys
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
from tempfile import TemporaryDirectory


class WhatsAppSimulado:
    """Imita a janela: uma busca no topo e um campo de mensagem embaixo"""

    def __init__(self, conversas=(), aberta=None, **defeitos):
        self.conversas = list(conversas)
        self.aberta = aberta
        self.defeitos = defeitos
        self.busca = ""
        self.busca_ampla = False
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
                nome += f" para {self.defeitos.get('artigo', '')}{self.aberta}"
            cabecalho = ["Dados do perfil", self.aberta, "online"]
            return self.Campo(self.rascunho or "\ufeff", 0.95, nome, cabecalho if com_cabecalho else [])
        return None

    def teclar(self, teclas):
        if teclas == "ctrl+f" and not self.defeitos.get("busca_falha"):
            self.foco = "busca"
        elif teclas == "ctrl+z":
            self.rascunho = self.antes_de_colar
        elif teclas == "down" and self.foco == "busca":
            self.foco = "resultado"
        elif teclas == "enter" and self.foco == "busca" and self.defeitos.get("precisa_da_seta"):
            pass
        elif teclas == "enter" and self.foco in ("busca", "resultado"):
            achadas = [c for c in self.conversas if self.busca_ampla or self.busca.lower() in c.lower()]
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
            self.rascunho += texto + self.defeitos.get("sobra", "")


class TesteEnvio(unittest.TestCase):
    def setUp(self):
        p = patch.dict(sys.modules, {n: MagicMock() for n in ("keyboard", "pyperclip")})
        p.start()
        self.addCleanup(p.stop)
        for nome in ("services.whatsapp_janela", "services.whatsapp_service"):
            sys.modules.pop(nome, None)
            self.addCleanup(sys.modules.pop, nome, None)
        self.servico = importlib.import_module("services.whatsapp_service")
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.servico._ARQUIVO_CONVERSAS = Path(pasta.name) / "conversas.json"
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

    def test_variacoes_da_janela_real(self):
        for defeitos in ({"precisa_da_seta": True}, {"nome_no_campo": True, "artigo": "o "},
                         {"nome_no_campo": True, "artigo": "o grupo "}, {"sobra": "\ufeff\n"}):
            with self.subTest(**defeitos):
                janela = WhatsAppSimulado(["Lepo Lepo"], aberta="Chefe", **defeitos)
                self.assertTrue(self.enviar(janela)["sucesso"])
                self.assertEqual([c for c, _ in janela.enviadas], ["Lepo Lepo"])

    def test_nome_que_comeca_com_artigo(self):
        janela = WhatsAppSimulado(["A Turma"], nome_no_campo=True)
        self.assertTrue(self.enviar(janela, contato="A Turma")["sucesso"])

    def test_le_o_campo_mesmo_se_o_foco_for_do_painel(self):
        janela = sys.modules["services.whatsapp_janela"].JanelaWhatsApp()
        janela._ui, janela._user32, janela._hwnd = MagicMock(), MagicMock(), 7
        janela._user32.GetForegroundWindow.return_value = 7
        janela._ui.GetFocusedControl.return_value.ControlTypeName = "PaneControl"
        area = janela._ui.ControlFromHandle.return_value.BoundingRectangle
        area.top, area.height.return_value = 100, 1000
        campo = janela._ui.Control.CreateControlFromElement.return_value
        campo.Name, campo.BoundingRectangle.ycenter.return_value = "", 300
        campo.GetPattern.return_value.DocumentRange.GetText.return_value = "Lepo Lepo"
        lido = janela.campo_em_foco()
        self.assertEqual((lido.texto, lido.altura), ("Lepo Lepo", 0.2))
        janela._ui.Control.CreateControlFromElement.return_value = None
        self.assertIsNone(janela.campo_em_foco())

    def test_nome_parecido_pede_confirmacao(self):
        for nome_no_campo in (False, True):
            with self.subTest(nome_no_campo=nome_no_campo):
                janela = WhatsAppSimulado(["João Pedro"], nome_no_campo=nome_no_campo)
                r = self.enviar(janela, contato="João")
                self.assertEqual(r["confirmar"], "João Pedro")
                self.assertEqual((janela.enviadas, janela.rascunho), ([], ""))

    def test_contato_salvo_com_outro_nome_pede_confirmacao(self):
        janela = WhatsAppSimulado(["Lepo Leporino"], nome_no_campo=True)
        r = self.enviar(janela)
        self.assertEqual(r["confirmar"], "Lepo Leporino")
        self.assertEqual((janela.enviadas, janela.rascunho), ([], ""))

    def test_lembra_da_conversa_confirmada(self):
        self.servico.controlar_whatsapp("lembrar_conversa", contato="Lepo Lepo", conversa="Lepinho ❤️")
        for conversa, enviou in (("Lepinho ❤️", True), ("Lepinho 🐱", False), ("Chefe", False)):
            with self.subTest(conversa=conversa):
                janela = WhatsAppSimulado([conversa], nome_no_campo=True)
                janela.busca_ampla = True
                r = self.enviar(janela)
                self.assertEqual(r["sucesso"], enviou)
                self.assertEqual(r.get("confirmar"), None if enviou else conversa)
                self.assertEqual(len(janela.enviadas), int(enviou))

    def test_arquivo_de_conversas_estragado_nao_impede_o_envio(self):
        self.servico._ARQUIVO_CONVERSAS.write_text("{", encoding="utf-8")
        self.assertTrue(self.enviar(WhatsAppSimulado(["Lepo Lepo"]))["sucesso"])

    def test_teste_sem_envio_percorre_tudo(self):
        for resposta, mensagem in (("s", None), ("n", "Parei aqui")):
            with self.subTest(resposta=resposta):
                self.servico._ARQUIVO_CONVERSAS.unlink(missing_ok=True)
                janela = WhatsAppSimulado(["Lepinho"], nome_no_campo=True)
                janela.busca_ampla = True
                self.servico.JanelaWhatsApp = lambda **_: janela
                with patch("builtins.input", return_value=resposta), patch("builtins.print") as mostrar, \
                        patch.object(self.servico.sys, "stdout", MagicMock()):
                    if mensagem:
                        with self.assertRaisesRegex(SystemExit, mensagem):
                            self.servico._main(["Lepo Lepo"])
                    else:
                        self.servico._main(["Lepo Lepo"])
                        self.assertIn("Tudo certo", mostrar.call_args.args[0])
                self.assertEqual((janela.enviadas, janela.rascunho), ([], ""))

    def test_nome_com_letras_enfeitadas(self):
        janela = WhatsAppSimulado(["\U0001d4db\U0001d4ee\U0001d4f9\U0001d4f8 Lepo"], nome_no_campo=True)
        janela.busca_ampla = True
        self.assertTrue(self.enviar(janela)["sucesso"])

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

    def test_abre_a_conversa_sem_escrever(self):
        casos = [(WhatsAppSimulado(["Muse"], aberta="Chefe"), True, "Abri a conversa com Muse"),
                 (WhatsAppSimulado(["Muse da Meta"], nome_no_campo=True), True, "se chama Muse da Meta"),
                 (WhatsAppSimulado(["Ana"], aberta="Chefe"), False, "Não consegui abrir")]
        for janela, sucesso, trecho in casos:
            with self.subTest(trecho=trecho):
                self.servico.JanelaWhatsApp = lambda **_: janela
                r = self.servico.controlar_whatsapp("abrir_conversa", contato="Muse")
                self.assertEqual(r["sucesso"], sucesso)
                self.assertIn(trecho, r["mensagem"])
                self.assertEqual((janela.enviadas, janela.rascunho), ([], ""))

    def test_nao_diz_que_enviou_sem_confirmar(self):
        r = self.enviar(WhatsAppSimulado(["Lepo Lepo"], enter_falha=True))
        self.assertFalse(r["sucesso"])
        self.assertIn("Confira", r["mensagem"])

    def test_nao_usa_o_mouse(self):
        self.assertNotIn("pyautogui", vars(self.servico))
        self.assertNotIn("pyautogui", vars(sys.modules["services.whatsapp_janela"]))


if __name__ == "__main__":
    unittest.main()
