"""
Testes da conversa com o Claude. O SDK é o real, mas a rede é simulada:
nenhuma chamada sai do computador e nenhum crédito é gasto.
"""

import importlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import anthropic
import httpx2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RESPOSTA = {"acao": "abrir_app", "parametro": "steam", "resposta": "Abrindo a Steam."}


class TesteClaude(unittest.TestCase):
    def setUp(self):
        # config.py procura os aplicativos do Windows ao ser importado
        config = type(sys)("config")
        config.MODEL_NAME = "claude-opus-5-6"
        config.MODEL_EFFORT = "low"
        p = patch.dict(sys.modules, {"config": config})
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("services.claude_service", None)
        self.claude = importlib.import_module("services.claude_service")

        self.pedidos = []
        self.status, self.corpo = 200, None
        self._responder(json.dumps(RESPOSTA))
        self.claude._cliente = anthropic.Anthropic(
            api_key="chave-de-teste", max_retries=0,
            http_client=anthropic.DefaultHttpxClient(
                transport=httpx2.MockTransport(self._servidor)))

    def _servidor(self, pedido):
        self.pedidos.append(pedido)
        if self.corpo is None:
            raise httpx2.ConnectError("sem rede", request=pedido)
        return httpx2.Response(self.status, json=self.corpo)

    def _responder(self, texto, stop_reason="end_turn"):
        self.corpo = {
            "id": "msg_1", "type": "message", "role": "assistant",
            "model": "claude-opus-5-6", "stop_reason": stop_reason, "stop_sequence": None,
            "content": [{"type": "thinking", "thinking": "", "signature": "x"},
                        {"type": "text", "text": texto}],
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }

    def _falhar(self, status, mensagem="erro"):
        self.status = status
        self.corpo = {"type": "error", "error": {"type": "x", "message": mensagem}}

    def _enviado(self):
        return json.loads(self.pedidos[-1].content)

    def test_devolve_a_acao_escolhida(self):
        self.assertEqual(self.claude.pensar("abrir steam"), RESPOSTA)

    def test_envia_comando_memoria_e_modelo(self):
        self.claude.pensar("abrir steam", "gosta de jogos")
        enviado = self._enviado()
        self.assertEqual(enviado["model"], "claude-opus-5-6")
        self.assertEqual(enviado["output_config"]["effort"], "low")
        texto = enviado["messages"][-1]["content"]
        self.assertIn("abrir steam", texto)
        self.assertIn("gosta de jogos", texto)

    def test_historico_vai_na_pergunta_seguinte(self):
        self.claude.pensar("qual a capital da França")
        self.claude.pensar("e a população")
        mensagens = self._enviado()["messages"]
        self.assertEqual([m["role"] for m in mensagens], ["user", "assistant", "user"])
        self.assertEqual(mensagens[0]["content"], "qual a capital da França")

    def test_historico_sem_texto_nao_e_enviado(self):
        self.claude.adicionar_ao_historico("assistant", "Pronto.")
        self.claude.adicionar_ao_historico("user", "abre o chrome")
        self.claude.adicionar_ao_historico("assistant", "")
        self.claude.pensar("oi")
        mensagens = self._enviado()["messages"]
        self.assertEqual(mensagens[0], {"role": "user", "content": "abre o chrome"})
        self.assertEqual(len(mensagens), 2)

    def test_erros_sao_explicados_em_voz_alta(self):
        for status, mensagem, trecho in [
            (401, "invalid x-api-key", "chave"),
            (404, "model not found", "modelo"),
            (400, "Your credit balance is too low", "créditos"),
            (429, "rate limit", "limite"),
            (529, "overloaded", "fora do ar"),
        ]:
            with self.subTest(status=status):
                self._falhar(status, mensagem)
                r = self.claude.pensar("oi")
                self.assertEqual(r["acao"], "falar")
                self.assertIn(trecho, r["resposta"])
        self.assertEqual(self.claude.obter_historico(), [])

    def test_sem_internet(self):
        self.corpo = None
        self.assertIn("internet", self.claude.pensar("oi")["resposta"])

    def test_resposta_recusada_ou_incompleta_nao_vira_acao(self):
        for motivo in ("refusal", "max_tokens", "schema_enforcement_failed"):
            with self.subTest(motivo=motivo):
                self._responder(json.dumps(RESPOSTA), motivo)
                self.assertEqual(self.claude.pensar("oi")["acao"], "falar")

    def test_verificacao_inicial(self):
        self.corpo = {"id": "claude-opus-5-6", "type": "model",
                      "display_name": "Claude", "created_at": "2026-12-01T00:00:00Z"}
        self.assertIsNone(self.claude.verificar_claude())
        self._falhar(401)
        self.assertIn("chave", self.claude.verificar_claude())

    def test_sem_chave_configurada(self):
        self.claude._cliente = None
        limpo = {"HOME": "/nao-existe", "APPDATA": "/nao-existe"}
        with patch.dict("os.environ", limpo, clear=True):
            self.assertIn("Falta configurar", self.claude.verificar_claude())
            self.assertIn("Falta configurar", self.claude.pensar("oi")["resposta"])


if __name__ == "__main__":
    unittest.main()
