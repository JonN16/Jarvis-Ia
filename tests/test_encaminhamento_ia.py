"""O que não é comando rápido deve ir para a IA, e só isso."""

import sys

import pytest

from core.promessas import desmentir
from tests.apoio import da_ia  # noqa: E402


# ── brain.py devolve None ────────────────────────────────────────────

@pytest.mark.parametrize("frase", [
    "qual a capital da França",
    "me conte uma piada",
    "como funciona um motor",
    "explique fotossíntese",
])
def test_conversa_nao_e_comando_rapido(servicos, frase):
    assert servicos.processar(frase) is None
    assert servicos.acionados() == set()


def test_contexto_do_obsidian_enviado_para_a_ia(servicos):
    servicos.buscar_aprendizado.side_effect = (
        lambda tipo=None, termo=None: ["eu gosto de pizza"] if termo == "pizza" else [])

    contexto = servicos.contexto("qual pizza devo pedir")

    # A mesma informação não se repete, mesmo achada em mais de uma busca
    assert contexto.count("eu gosto de pizza") == 1


def test_sem_nada_aprendido_nao_ha_contexto(servicos):
    assert servicos.contexto("qual pizza devo pedir") is None


# ── main.py encaminha ────────────────────────────────────────────────

def test_pergunta_vai_para_a_ia(ciclo):
    ciclo.falar_comando("me conte uma piada")

    ciclo.pensar.assert_called_once_with("me conte uma piada", None)
    assert ciclo.executar.call_args.args[0]["resposta"] == "resposta da IA"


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


@pytest.mark.parametrize("mensagem", ["vou para casa", "não vou hoje"])
def test_mensagem_pendente_com_para_ou_nao_e_enviada(ciclo, mensagem):
    ciclo.falar_comando("manda mensagem para ana")
    ciclo.falar_comando(mensagem)

    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Ana", mensagem=mensagem)


# ── A IA não pode confirmar o que não fez ────────────────────────────

def _ia_responde(ciclo, acao, parametro="", resposta=""):
    ciclo.pensar.return_value = da_ia(acao, parametro, resposta)


def test_ia_reescreve_e_o_programa_marca(ciclo):
    criar = sys.modules["services.lembretes_service"].criar
    criar.return_value = "Alarme marcado."
    _ia_responde(ciclo, "lembrete", "me acorda amanhã às 9")
    ciclo.falar_comando("bota aí pra eu levantar amanhã nove horas")

    assert criar.call_args.args[0].tipo == "alarme"
    assert ciclo.executar.call_args.args[0]["resposta"] == "Alarme marcado."


def test_lembrete_da_ia_que_nao_da_para_entender(ciclo):
    _ia_responde(ciclo, "lembrete", "alguma coisa", "Marcado!")
    ciclo.falar_comando("bota aí pra eu levantar")

    sys.modules["services.lembretes_service"].criar.assert_not_called()
    assert "Não consegui" in ciclo.executar.call_args.args[0]["resposta"]


def test_ia_que_so_diz_que_marcou_e_desmentida(ciclo):
    _ia_responde(ciclo, "falar", resposta="Lembrete definido para amanhã às nove horas da manhã.")
    ciclo.falar_comando("bota aí pra eu levantar amanhã nove horas")

    assert ciclo.executar.call_args.args[0]["resposta"].startswith("Não marquei")


@pytest.mark.parametrize("resposta", [
    "Pronto, marquei seu alarme para as 9.", "Pode deixar que eu te acordo às 9.",
    "Certo, seu lembrete para amanhã foi criado.", "Mensagem enviada para Ana.", "Aumentei o volume para você.",
])
def test_promessas_falsas(resposta):
    assert desmentir(resposta)


@pytest.mark.parametrize("resposta", [
    "Se o Jarvis estiver aberto no computador, eu vou te acordar com um aviso.",
    "Não consigo marcar isso. Para marcar um alarme, diga me acorda às 9.",
    "O despertador foi inventado em 1787.", "A música foi criada por Tom Jobim em 1962.",
    "Quer que eu marque um alarme?",
])
def test_respostas_comuns_ficam_como_estao(resposta):
    assert desmentir(resposta) is None
