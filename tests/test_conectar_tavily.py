"""Testes do programa que salva a chave do Tavily"""

from unittest.mock import MagicMock

import pytest
import requests

import conectar_tavily


@pytest.fixture
def programa(monkeypatch, tmp_path):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(conectar_tavily, "ARQUIVO_ENV", tmp_path / ".env")
    monkeypatch.setattr(conectar_tavily, "testar_chave", MagicMock())
    monkeypatch.setattr(conectar_tavily, "getpass", MagicMock(side_effect=["errada", "\x16tvly-dev-abc_1 "]))
    return conectar_tavily


def test_salva_a_chave_sem_mostrar(programa, capsys):
    assert programa.main() is True
    assert "tvly-dev-abc_1" in programa.ARQUIVO_ENV.read_text()
    assert "tvly-dev-abc_1" not in capsys.readouterr().out


def test_nao_salva_chave_recusada(programa):
    programa.testar_chave.side_effect = requests.HTTPError(response=MagicMock(status_code=401))
    assert programa.main() is False
    assert not programa.ARQUIVO_ENV.exists()
