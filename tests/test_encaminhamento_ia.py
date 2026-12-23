"""O que não é comando rápido deve ir para a IA local, e só isso."""

import json
from types import SimpleNamespace

import pytest

from core import brain
from services import ollama_service


@pytest.fixture
def ollama(monkeypatch):
    """Simula o servidor do Ollama; `responder` define o texto devolvido."""
    requests = ollama_service.requests
    requests.post.reset_mock(side_effect=True, return_value=True)
    ollama_service.limpar_historico()

    def responder(texto):
        requests.post.return_value.json.return_value = {"response": texto}

    yield SimpleNamespace(post=requests.post, responder=responder,
                          ErroDeConexao=requests.exceptions.ConnectionError)
    ollama_service.limpar_historico()


# ── brain.py devolve None ────────────────────────────────────────────

@pytest.mark.parametrize("frase", [
    "qual a capital da França",
    "me conte uma piada",
    "como funciona um motor",
    "explique fotossíntese",
])
def test_conversa_nao_e_comando_rapido(servicos, frase):
    assert brain.processar_comando(frase) is None
    assert servicos.acionados() == set()


def test_contexto_do_obsidian_enviado_para_a_ia(servicos):
    servicos.buscar_aprendizado.side_effect = (
        lambda tipo=None, termo=None: ["eu gosto de pizza"] if termo == "pizza" else [])

    contexto = brain.obter_contexto_obsidian("qual pizza devo pedir")

    # A mesma informação não se repete, mesmo achada em mais de uma busca
    assert contexto.count("eu gosto de pizza") == 1


def test_sem_nada_aprendido_nao_ha_contexto(servicos):
    assert brain.obter_contexto_obsidian("qual pizza devo pedir") is None


# ── main.py encaminha ────────────────────────────────────────────────

def test_pergunta_vai_para_a_ia(ciclo):
    ciclo.falar_comando("me conte uma piada")

    ciclo.pensar.assert_called_once_with("me conte uma piada", None)
    ciclo.executar.assert_called_once_with(ciclo.pensar.return_value)


def test_comando_rapido_nao_consulta_a_ia(ciclo, servicos):
    ciclo.falar_comando("abrir discord")

    servicos.abrir_app.assert_called_once_with("discord")
    ciclo.pensar.assert_not_called()


def test_silencio_nao_faz_nada(ciclo):
    ciclo.falar_comando("")

    ciclo.pensar.assert_not_called()
    ciclo.executar.assert_not_called()


def test_mensagem_de_whatsapp_em_duas_falas(ciclo):
    ciclo.falar_comando("manda mensagem para ana")
    ciclo.falar_comando("chego em dez minutos")

    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Ana", mensagem="chego em dez minutos")
    ciclo.pensar.assert_not_called()


def test_cancelar_mensagem_pendente(ciclo):
    ciclo.falar_comando("manda mensagem para ana")
    ciclo.falar_comando("cancela")

    ciclo.controlar_whatsapp.assert_not_called()
    assert ciclo.executar.call_args.args[0]["resposta"] == "Ok, mensagem cancelada."


# ── ollama_service.py ────────────────────────────────────────────────

RESPOSTA = {"acao": "abrir_app", "parametro": "steam", "resposta": "Abrindo Steam"}


@pytest.mark.parametrize("texto", [
    json.dumps(RESPOSTA),
    f"```json\n{json.dumps(RESPOSTA)}\n```",
])
def test_resposta_json_da_ia(ollama, texto):
    ollama.responder(texto)

    assert ollama_service.pensar("abrir steam", "gosta de jogos") == RESPOSTA

    payload = ollama.post.call_args.kwargs["json"]
    assert "Usuário: abrir steam" in payload["prompt"]
    assert "gosta de jogos" in payload["prompt"]


def test_resposta_que_nao_e_json_e_falada(ollama):
    ollama.responder("Olá, tudo bem?")

    assert ollama_service.pensar("oi") == {
        "acao": "falar", "parametro": "", "resposta": "Olá, tudo bem?"}


def test_ollama_desligado_avisa_o_usuario(ollama):
    ollama.post.side_effect = ollama.ErroDeConexao()

    resultado = ollama_service.pensar("oi")

    assert resultado["acao"] == "falar"
    assert "Verifique se o Ollama está rodando" in resultado["resposta"]


def test_historico_vai_na_pergunta_seguinte(ollama):
    ollama.responder(json.dumps({"acao": "falar", "resposta": "Paris"}))
    ollama_service.pensar("qual a capital da França")
    ollama_service.pensar("e a população")

    prompt = ollama.post.call_args.kwargs["json"]["prompt"]
    assert "Usuário: qual a capital da França\nJarvis: Paris" in prompt
