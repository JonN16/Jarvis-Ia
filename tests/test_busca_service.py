"""Testes da pesquisa na internet, com a rede simulada"""

import importlib
import sys
from unittest.mock import MagicMock

import pytest
import requests

TAVILY = {"results": [
    {"title": "Dólar hoje", "url": "https://g1.globo.com/dolar", "content": "Fechou a\n R$ 5.",
     "published_date": "2026-12-22"},
    {"title": "Câmbio", "url": "https://bcb.gov.br", "content": "PTAX"}]}
# Fora de ordem de propósito
COTACOES = {"value": [
    {"cotacaoVenda": 5.6696, "dataHoraCotacao": "2026-12-22 13:09:26.123", "tipoBoletim": "Fechamento"},
    {"cotacaoVenda": 5.7, "dataHoraCotacao": "2026-12-21 13:05:00.0", "tipoBoletim": "Fechamento"}]}
WIKIPEDIA = {"query": {"pages": [
    {"title": "Real", "index": 2, "extract": "Moeda do Brasil."},
    {"title": "Dólar", "index": 1, "extract": "Moeda dos\n Estados Unidos."},
    {"title": "Vazio", "index": 3}]}}


@pytest.fixture
def busca(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    sys.modules.pop("services.busca_service", None)
    modulo = importlib.import_module("services.busca_service")
    modulo.post, modulo.get = MagicMock(), MagicMock()
    modulo.post.return_value.json.return_value = TAVILY
    modulo.wikipedia, modulo.banco = MagicMock(), MagicMock()
    modulo.wikipedia.json.return_value = WIKIPEDIA
    modulo.banco.json.return_value = COTACOES
    modulo.get.side_effect = lambda url, **_: modulo.banco if "bcb" in url else modulo.wikipedia
    monkeypatch.setattr(modulo.requests, "post", modulo.post)
    monkeypatch.setattr(modulo.requests, "get", modulo.get)
    return modulo


def test_pesquisa_sem_conta(busca):
    texto = busca.pesquisar("receita de bolo")
    assert "- Dólar hoje (https://g1.globo.com/dolar, 2026-12-22): Fechou a R$ 5." in texto
    assert "sem data" in texto
    enviado = busca.post.call_args.kwargs
    assert enviado["json"]["query"] == "receita de bolo"
    assert enviado["headers"] == {"X-Tavily-Access-Mode": "keyless"}
    busca.get.assert_not_called()


def test_usa_a_chave_se_houver(busca, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "abc")
    busca.pesquisar("receita de bolo")
    assert busca.post.call_args.kwargs["headers"] == {"Authorization": "Bearer abc"}


def test_wikipedia_quando_o_tavily_falha(busca):
    busca.post.return_value.raise_for_status.side_effect = requests.HTTPError("429")
    texto = busca.pesquisar("moedas")
    # Na ordem de relevância, e sem artigos vazios
    assert texto.index("- Dólar (Wikipédia): Moeda dos Estados Unidos.") < texto.index("- Real")
    assert "Vazio" not in texto


def test_nada_achado_e_diferente_de_falha(busca):
    busca.post.return_value.json.return_value = {"results": []}
    busca.wikipedia.json.return_value = {}
    assert busca.pesquisar("xyz") == ""
    busca.post.side_effect = busca.get.side_effect = requests.ConnectionError("sem rede")
    assert busca.pesquisar("xyz") is None


def _moedas_pedidas(busca):
    return [c.kwargs["params"]["@moeda"] for c in busca.get.call_args_list]


def test_cotacao_vem_do_banco_central(busca):
    for consulta in ["cotação do dólar hoje", "quanto está o dólar", "valor do dólar comercial agora"]:
        busca.get.reset_mock()
        texto = busca.pesquisar(consulta, recente=True)
        assert "22/12/2026 às 13:09: R$ 5,6696" in texto and "5,7000" not in texto
        assert _moedas_pedidas(busca) == ["'USD'"]
    busca.post.assert_not_called()


def test_varias_moedas(busca):
    texto = busca.pesquisar("cotação do dólar canadense e do euro")
    assert _moedas_pedidas(busca) == ["'CAD'", "'EUR'"]
    assert "Dólar canadense" in texto and "Euro" in texto


def test_pergunta_que_vai_alem_da_cotacao_tambem_pesquisa(busca):
    texto = busca.pesquisar("por que o dólar subiu")
    assert "R$ 5,6696" in texto and "Câmbio" in texto


def test_banco_central_fora_do_ar_usa_a_pesquisa(busca):
    busca.banco.raise_for_status.side_effect = requests.HTTPError("500")
    assert "Câmbio" in busca.pesquisar("cotação do dólar hoje")


def test_recente_filtra_a_ultima_semana(busca):
    busca.pesquisar("resultado do jogo do Corinthians", recente=True)
    assert busca.post.call_args.kwargs["json"]["time_range"] == "week"
    busca.pesquisar("história do Corinthians")
    assert "time_range" not in busca.post.call_args.kwargs["json"]


def test_sem_nada_na_semana_pesquisa_sem_filtro(busca):
    busca.post.return_value.json.side_effect = [{"results": []}, TAVILY, TAVILY]
    assert "Câmbio" in busca.pesquisar("assunto parado", recente=True)
    assert "time_range" not in busca.post.call_args.kwargs["json"]
