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
    modulo.get.return_value.json.return_value = WIKIPEDIA
    monkeypatch.setattr(modulo.requests, "post", modulo.post)
    monkeypatch.setattr(modulo.requests, "get", modulo.get)
    return modulo


def test_pesquisa_sem_conta(busca):
    texto = busca.pesquisar("dólar hoje")
    assert "- Dólar hoje (https://g1.globo.com/dolar, 2026-12-22): Fechou a R$ 5." in texto
    assert "sem data" in texto
    enviado = busca.post.call_args.kwargs
    assert enviado["json"]["query"] == "dólar hoje"
    assert enviado["headers"] == {"X-Tavily-Access-Mode": "keyless"}
    busca.get.assert_not_called()


def test_usa_a_chave_se_houver(busca, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "abc")
    busca.pesquisar("dólar hoje")
    assert busca.post.call_args.kwargs["headers"] == {"Authorization": "Bearer abc"}


def test_wikipedia_quando_o_tavily_falha(busca):
    busca.post.return_value.raise_for_status.side_effect = requests.HTTPError("429")
    texto = busca.pesquisar("dólar")
    # Na ordem de relevância, e sem artigos vazios
    assert texto.index("- Dólar (Wikipédia): Moeda dos Estados Unidos.") < texto.index("- Real")
    assert "Vazio" not in texto


def test_nada_achado_e_diferente_de_falha(busca):
    busca.post.return_value.json.return_value = {"results": []}
    busca.get.return_value.json.return_value = {}
    assert busca.pesquisar("xyz") == ""
    busca.post.side_effect = busca.get.side_effect = requests.ConnectionError("sem rede")
    assert busca.pesquisar("xyz") is None
