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

from services import modos_service  # noqa: E402
from tests.apoio import da_ia  # noqa: E402

RESPOSTA = da_ia("abrir_app", "steam", "Abrindo a Steam.")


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

    def _acoes_oferecidas(self):
        formato = self._enviado()["generationConfig"]["responseJsonSchema"]
        return formato["properties"]["acoes"]["items"]["properties"]["nome"]["enum"]

    def test_resultado_das_acoes_vai_na_pergunta_seguinte(self):
        self.gemini.pensar("abrir steam")
        self.gemini.anotar_resultado("abrir_app steam: não encontrei")
        self.gemini.pensar("e agora")
        _, resposta, pergunta = [c["parts"][0]["text"] for c in self._enviado()["contents"]]
        # As respostas anteriores vão no mesmo formato em que ele deve responder
        self.assertEqual(json.loads(resposta), RESPOSTA)
        self.assertTrue(pergunta.startswith("[Resultado das ações: abrir_app steam: não encontrei]"))

    def test_conhece_os_modos_da_pessoa(self):
        modos_service.criar(["inglês", "estudo de inglês"], como="estudo")
        self.gemini.pensar("vou estudar inglês")
        texto = self._enviado()["contents"][-1]["parts"][0]["text"]
        self.assertRegex(texto, r"Modos que existem: .*estudo;.*estrutura de dados;.*inglês\]")
        # Um arquivo com erro não impede a conversa
        modos_service.ARQUIVO.write_text("sem título", encoding="utf-8")
        self.assertEqual(self.gemini.pensar("oi"), RESPOSTA)

    def test_repensar_troca_a_escolha_anterior(self):
        self._responder(json.dumps(da_ia(resposta="Para isso, diga 'próxima música'.")))
        self.gemini.pensar("pula essa")
        self._responder(json.dumps(da_ia("comando", "próxima música")))
        self.assertEqual(self.gemini.repensar("faça você"), da_ia("comando", "próxima música"))
        self.assertIn("faça você", self._enviado()["contents"][-1]["parts"][0]["text"])
        self.assertEqual(self.gemini.obter_historico(), [
            {"role": "user", "content": "pula essa"},
            {"role": "assistant", "content": "", "acoes": [{"nome": "comando", "parametro": "próxima música"}]}])

    def test_repensar_que_falha_mantem_a_primeira_resposta(self):
        self.gemini.pensar("abrir steam")
        antes = self.gemini.obter_historico()
        self.status, self.corpo = 429, {"error": {"code": 429, "message": "quota", "status": "X"}}
        self.assertIsNone(self.gemini.repensar("faça você"))
        self.assertEqual(self.gemini.obter_historico(), antes)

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
        respostas = [{"acoes": [{"nome": acao, "parametro": "cotação do dólar hoje"},
                                {"nome": "abrir_app", "parametro": "steam"}], "resposta": ""},
                     {"resposta": "O dólar fechou a cinco reais.", "acoes": [{"nome": "abrir_site", "parametro": "x"}]}]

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
        # O que veio da internet nunca aciona nada no computador; só vale o escolhido antes dela
        self.assertEqual(resultado, da_ia("abrir_app", "steam", "O dólar fechou a cinco reais.", pesquisou=True))
        enviado = self._enviado()
        self.assertIn("Dólar fecha a R$ 5", enviado["contents"][-1]["parts"][0]["text"])
        formato = enviado["generationConfig"]["responseJsonSchema"]
        self.assertEqual(list(formato["properties"]), ["resposta"])
        self.assertEqual(self.gemini.obter_historico(), [
            {"role": "user", "content": "quanto está o dólar"},
            {"role": "assistant", "content": "O dólar fechou a cinco reais.",
             "acoes": [{"nome": "abrir_app", "parametro": "steam"}]}])

    def test_pesquisa_so_o_que_e_recente(self):
        self.assertEqual(self._pesquisar("- achado", "pesquisar_recente")["resposta"], "O dólar fechou a cinco reais.")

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
        self._responder(json.dumps(da_ia("muse", "me lembrar da prova")))
        self.assertEqual(self.gemini.pensar("faz isso para mim"), da_ia("muse", "me lembrar da prova"))
        self.assertIn("muse", self._acoes_oferecidas())

    def test_corrige_so_a_resposta_que_falhou(self):
        self.gemini.pensar("abrir steam")
        self.gemini.corrigir_ultima_resposta("outra resposta", "x")
        self.assertEqual(self.gemini.obter_historico()[-1]["content"], RESPOSTA["resposta"])
        self.gemini.corrigir_ultima_resposta(RESPOSTA["resposta"], "Não achei a Steam.")
        self.assertEqual(self.gemini.obter_historico()[-1]["content"], "Não achei a Steam.")

    def test_continuacao_ignorada_nao_entra_no_historico(self):
        self._responder(json.dumps(da_ia("ignorar")))
        self.assertEqual(self.gemini.pensar("vou dormir", continuacao=True), da_ia("ignorar"))
        self.assertIn("ignorar", self._acoes_oferecidas())
        self.assertEqual(self.gemini.obter_historico(), [])
        self.gemini.pensar("abrir steam")
        self.assertNotIn("ignorar", self._acoes_oferecidas())

    def test_continuacao_nao_reclama_de_erro(self):
        self.status = 429
        self.corpo = {"error": {"code": 429, "message": "quota exceeded", "status": "X"}}
        r = self.gemini.pensar("oi", continuacao=True)
        self.assertEqual((r["acoes"], r["erro"]), (da_ia("ignorar")["acoes"], True))

    def test_tenta_de_novo_quando_esta_sobrecarregado(self):
        self.gemini._cliente = None
        with patch.dict("os.environ", {"GEMINI_API_KEY": "x"}), patch.object(self.gemini.genai, "Client") as cliente:
            self.gemini._obter_cliente()
        tentativas = cliente.call_args.kwargs["http_options"].retry_options
        cheio = httpx2.Response(503, json={"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
        certo = httpx2.Response(200, json=self.corpo)
        respostas = [cheio, cheio, certo]
        self.gemini._cliente = genai.Client(api_key="x", http_options=types.HttpOptions(
            retry_options=tentativas,
            httpx_client=httpx2.Client(transport=httpx2.MockTransport(lambda _: respostas.pop(0)))))
        self.assertEqual(self.gemini.pensar("abrir steam"), RESPOSTA)
        self.assertEqual(respostas, [])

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
                self.assertEqual((r["acoes"], r["erro"]), ([], True))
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
                self.assertEqual(self.gemini.pensar("oi")["acoes"], [])
        self.corpo = {"promptFeedback": {"blockReason": "SAFETY"}}
        self.assertEqual(self.gemini.pensar("oi")["acoes"], [])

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
