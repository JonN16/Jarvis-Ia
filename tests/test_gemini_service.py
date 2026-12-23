"""
Testes da conversa com o Gemini. O SDK é o real, mas a rede é simulada:
nenhuma chamada sai do computador nem conta no limite gratuito.
"""

import importlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx2
from google import genai
from google.genai import types

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RESPOSTA = {"acao": "abrir_app", "parametro": "steam", "resposta": "Abrindo a Steam."}


class TesteGemini(unittest.TestCase):
    def setUp(self):
        # config.py procura os aplicativos do Windows ao ser importado
        config = type(sys)("config")
        config.MODEL_NAME = "gemini-3.5-flash-lite"
        p = patch.dict(sys.modules, {"config": config})
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("services.gemini_service", None)
        self.gemini = importlib.import_module("services.gemini_service")

        self.pedidos = []
        self.status, self.falha = 200, None
        self._responder(json.dumps(RESPOSTA))
        self.gemini._cliente = genai.Client(
            api_key="chave-de-teste",
            http_options=types.HttpOptions(
                httpx_client=httpx2.Client(transport=httpx2.MockTransport(self._servidor))))

    def _servidor(self, pedido):
        self.pedidos.append(pedido)
        if self.falha:
            raise self.falha
        return httpx2.Response(self.status, json=self.corpo)

    def _responder(self, texto, motivo="STOP"):
        self.corpo = {"candidates": [{
            "content": {"role": "model", "parts": [{"text": texto}]}, "finishReason": motivo}]}

    def _enviado(self):
        return json.loads(self.pedidos[-1].content)

    def test_devolve_a_acao_escolhida(self):
        self.assertEqual(self.gemini.pensar("abrir steam"), RESPOSTA)

    def test_envia_comando_memoria_e_formato(self):
        self.gemini.pensar("abrir steam", "gosta de jogos")
        self.assertIn("gemini-3.5-flash-lite:generateContent", str(self.pedidos[-1].url))
        enviado = self._enviado()
        texto = enviado["contents"][-1]["parts"][0]["text"]
        self.assertIn("abrir steam", texto)
        self.assertIn("gosta de jogos", texto)
        self.assertEqual(enviado["generationConfig"]["responseMimeType"], "application/json")
        self.assertIn("responseJsonSchema", enviado["generationConfig"])

    def test_historico_vai_na_pergunta_seguinte(self):
        self.gemini.pensar("qual a capital da França")
        self.gemini.pensar("e a população")
        conteudo = self._enviado()["contents"]
        self.assertEqual([c["role"] for c in conteudo], ["user", "model", "user"])
        self.assertEqual(conteudo[0]["parts"][0]["text"], "qual a capital da França")

    def _pesquisar(self, achados, acao="pesquisar"):
        """Faz uma pergunta em que o Gemini pede uma pesquisa antes de responder"""
        respostas = [{"acao": acao, "parametro": "cotação do dólar hoje", "resposta": ""},
                     {"resposta": "O dólar fechou a cinco reais.", "acao": "abrir_site"}]

        def servidor(pedido):
            self._responder(json.dumps(respostas[len(self.pedidos)]))
            return self._servidor(pedido)
        self.gemini._cliente = genai.Client(
            api_key="chave-de-teste",
            http_options=types.HttpOptions(
                httpx_client=httpx2.Client(transport=httpx2.MockTransport(servidor))))
        with patch.object(self.gemini, "pesquisar", return_value=achados) as pesquisar:
            resultado = self.gemini.pensar("quanto está o dólar", "gosta de jogos")
        pesquisar.assert_called_once_with("cotação do dólar hoje", acao == "pesquisar_recente")
        return resultado

    def test_pesquisa_na_internet_e_responde(self):
        resultado = self._pesquisar("- 23/12/2026: Dólar fecha a R$ 5")
        # O que veio da internet nunca aciona nada no computador
        self.assertEqual(resultado, {"acao": "falar", "parametro": "",
                                     "resposta": "O dólar fechou a cinco reais."})
        enviado = self._enviado()
        self.assertIn("Dólar fecha a R$ 5", enviado["contents"][-1]["parts"][0]["text"])
        formato = enviado["generationConfig"]["responseJsonSchema"]
        self.assertEqual(list(formato["properties"]), ["resposta"])
        self.assertEqual(self.gemini.obter_historico(), [
            {"role": "user", "content": "quanto está o dólar"},
            {"role": "assistant", "content": "O dólar fechou a cinco reais."}])

    def test_pesquisa_so_o_que_e_recente(self):
        self.assertEqual(self._pesquisar("- achado", "pesquisar_recente")["acao"], "falar")

    def test_pesquisa_sem_resultado_avisa(self):
        self.assertIn("não encontrei", self._pesquisar("")["resposta"])
        self.assertEqual(len(self.pedidos), 1)

    def test_pesquisa_fora_do_ar_avisa(self):
        self.assertIn("Não consegui pesquisar", self._pesquisar(None)["resposta"])
        self.assertEqual(len(self.pedidos), 1)

    def test_recebe_a_lista_de_comandos(self):
        self.gemini.pensar("o que você consegue fazer")
        instrucao = self._enviado()["systemInstruction"]["parts"][0]["text"]
        self.assertIn("mandar mensagem no WhatsApp", instrucao)
        self.assertIn("Spotify", instrucao)

    def test_pode_escrever_um_pedido_ao_muse(self):
        self._responder(json.dumps({"acao": "muse", "parametro": "me lembrar da prova", "resposta": ""}))
        self.assertEqual(self.gemini.pensar("faz isso para mim")["parametro"], "me lembrar da prova")
        self.assertIn("muse", self._enviado()["generationConfig"]["responseJsonSchema"]["properties"]["acao"]["enum"])

    def test_corrige_so_a_resposta_que_falhou(self):
        self.gemini.pensar("abrir steam")
        self.gemini.corrigir_ultima_resposta("outra resposta", "x")
        self.assertEqual(self.gemini.obter_historico()[-1]["content"], RESPOSTA["resposta"])
        self.gemini.corrigir_ultima_resposta(RESPOSTA["resposta"], "Não achei a Steam.")
        self.assertEqual(self.gemini.obter_historico()[-1]["content"], "Não achei a Steam.")

    def test_continuacao_ignorada_nao_entra_no_historico(self):
        for acao in ("ignorar", "comando"):
            self._responder(json.dumps({"acao": acao, "parametro": "", "resposta": ""}))
            self.assertEqual(self.gemini.pensar("vou dormir", continuacao=True)["acao"], acao)
        formato = self._enviado()["generationConfig"]["responseJsonSchema"]
        self.assertIn("ignorar", formato["properties"]["acao"]["enum"])
        self.assertEqual(self.gemini.obter_historico(), [])
        self.gemini.pensar("abrir steam")
        formato = self._enviado()["generationConfig"]["responseJsonSchema"]
        self.assertNotIn("ignorar", formato["properties"]["acao"]["enum"])

    def test_continuacao_nao_reclama_de_erro(self):
        self.status = 429
        self.corpo = {"error": {"code": 429, "message": "quota exceeded", "status": "X"}}
        self.assertEqual(self.gemini.pensar("oi", continuacao=True)["acao"], "ignorar")

    def test_erros_sao_explicados_em_voz_alta(self):
        for status, mensagem, trecho in [
            (400, "API key not valid. Please pass a valid API key.", "chave"),
            (403, "permission denied", "chave"),
            (404, "model not found", "modelo"),
            (429, "quota exceeded", "limite"),
            (500, "internal", "fora do ar"),
        ]:
            with self.subTest(status=status):
                self.status = status
                self.corpo = {"error": {"code": status, "message": mensagem, "status": "X"}}
                r = self.gemini.pensar("oi")
                self.assertEqual(r["acao"], "falar")
                self.assertIn(trecho, r["resposta"])
        self.assertEqual(self.gemini.obter_historico(), [])

    def test_falhas_de_rede(self):
        self.falha = httpx2.ConnectError("sem rede")
        self.assertIn("internet", self.gemini.pensar("oi")["resposta"])
        self.falha = httpx2.ReadTimeout("lento")
        self.assertIn("demorou", self.gemini.pensar("oi")["resposta"])

    def test_resposta_bloqueada_ou_invalida_nao_vira_acao(self):
        casos = [(json.dumps(RESPOSTA), "SAFETY"), (json.dumps(RESPOSTA), "MAX_TOKENS"),
                 ("isto não é json", "STOP"), ("{}", "STOP")]
        for texto, motivo in casos:
            with self.subTest(texto=texto, motivo=motivo):
                self._responder(texto, motivo)
                self.assertEqual(self.gemini.pensar("oi")["acao"], "falar")
        self.corpo = {"promptFeedback": {"blockReason": "SAFETY"}}
        self.assertEqual(self.gemini.pensar("oi")["acao"], "falar")

    def test_verificacao_inicial(self):
        self.corpo = {"name": "models/gemini-3.5-flash-lite"}
        self.assertIsNone(self.gemini.verificar_gemini())
        self.status, self.corpo = 400, {"error": {"code": 400, "message": "API key not valid"}}
        self.assertIn("chave", self.gemini.verificar_gemini())

    def test_sem_chave_configurada(self):
        self.gemini._cliente = None
        with patch.dict("os.environ", {}, clear=True):
            self.assertIn("Falta configurar", self.gemini.verificar_gemini())
            self.assertIn("Falta configurar", self.gemini.pensar("oi")["resposta"])


if __name__ == "__main__":
    unittest.main()
