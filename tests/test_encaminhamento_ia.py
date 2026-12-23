"""O que não é comando rápido deve ir para a IA, e só isso."""

import pytest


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

    contexto = servicos.brain.obter_contexto_obsidian("qual pizza devo pedir")

    # A mesma informação não se repete, mesmo achada em mais de uma busca
    assert contexto.count("eu gosto de pizza") == 1


def test_sem_nada_aprendido_nao_ha_contexto(servicos):
    assert servicos.brain.obter_contexto_obsidian("qual pizza devo pedir") is None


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


@pytest.mark.parametrize("mensagem", ["vou para casa", "não vou hoje"])
def test_mensagem_pendente_com_para_ou_nao_e_enviada(ciclo, mensagem):
    ciclo.falar_comando("manda mensagem para ana")
    ciclo.falar_comando(mensagem)

    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Ana", mensagem=mensagem)
