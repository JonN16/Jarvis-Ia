"""Pedidos ao Muse, o agente da Meta, que vão para a conversa dele no WhatsApp"""

import pytest


@pytest.mark.parametrize("frase, pedido", [
    ("pede pro Muse me lembrar da prova dia 15", "me lembrar da prova dia 15"),
    ("Jarvis, peça ao Muse para me lembrar da prova dia 15", "me lembrar da prova dia 15"),
    ("pede para o muse que me lembre da prova", "me lembre da prova"),
    ("você pode pedir pro muse pesquisar passagens", "pesquisar passagens"),
    ("pede pro muse pra mim uma lista de compras", "uma lista de compras"),
    ("pergunta pro muse que horas é a prova", "que horas é a prova"),
    ("quero perguntar ao muse o que eu tenho amanhã", "o que eu tenho amanhã"),
    ("fala pro muse que amanhã tenho prova", "amanhã tenho prova"),
    ("avisa o muse que a prova mudou", "a prova mudou"),
    ("manda pro muse comprar pão amanhã", "comprar pão amanhã"),
    ("manda mensagem pro muse dizendo que a prova mudou", "a prova mudou"),
    ("manda uma mensagem para o muse no whatsapp perguntando que dia é a prova", "que dia é a prova"),
    # Como o reconhecimento de voz pode escrever o nome
    ("pede pro musa me lembrar da prova", "me lembrar da prova"),
    ("pede ao meta muse para me lembrar da prova", "me lembrar da prova"),
])
def test_pedido_vai_para_a_conversa_do_muse(servicos, frase, pedido):
    servicos.processar(frase)

    servicos.controlar_whatsapp.assert_called_once_with("enviar", contato="Muse", mensagem=pedido)
    assert servicos.acionados() == {"controlar_whatsapp"}


@pytest.mark.parametrize("pedido", [
    "marcar um alarme às 7", "abrir o discord", "criar uma nova conversa", "tocar metallica no spotify",
    "desligar o computador", "me dar as notícias", "mandar mensagem pro joão dizendo oi",
])
def test_o_pedido_nao_aciona_outro_comando(ciclo, servicos, pedido):
    ciclo.falar_comando(f"pede pro muse {pedido}")

    servicos.controlar_whatsapp.assert_called_once_with("enviar", contato="Muse", mensagem=pedido)
    assert servicos.acionados() == {"controlar_whatsapp"}
    ciclo.main.limpar_historico.assert_not_called()
    ciclo.pensar.assert_not_called()


def test_sem_o_pedido_pergunta_e_espera(ciclo):
    ciclo.falar_comando("pede pro muse")
    assert ciclo.executar.call_args.args[0]["resposta"] == "O que você quer pedir ao Muse?"
    ciclo.controlar_whatsapp.assert_not_called()

    ciclo.falar_comando("me lembrar da prova")
    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Muse", mensagem="me lembrar da prova")


def test_avisa_onde_chega_a_resposta_so_se_enviou(servicos):
    servicos.controlar_whatsapp.return_value = {"sucesso": True, "mensagem": "Mensagem enviada para Muse"}
    assert servicos.processar("pede pro muse me lembrar da prova")["resposta"] == (
        "Mensagem enviada para Muse. A resposta dele chega no WhatsApp.")

    servicos.controlar_whatsapp.return_value = {"sucesso": False, "mensagem": "Não enviei nada."}
    assert servicos.processar("pede pro muse me lembrar da prova")["resposta"] == "Não enviei nada."


def test_conversa_com_outro_nome_pede_confirmacao(ciclo):
    ciclo.controlar_whatsapp.return_value = {
        "sucesso": False, "confirmar": "Muse da Meta", "mensagem": "É para ela que eu envio?"}
    ciclo.falar_comando("pede pro muse me lembrar da prova")
    ciclo.controlar_whatsapp.return_value = {"sucesso": True, "mensagem": "Mensagem enviada"}
    ciclo.falar_comando("sim")

    ciclo.controlar_whatsapp.assert_any_call("lembrar_conversa", contato="Muse", conversa="Muse da Meta")
    ciclo.controlar_whatsapp.assert_called_with("enviar", contato="Muse", mensagem="me lembrar da prova")


def test_repetir_o_pedido_pergunta_antes(ciclo):
    ciclo.falar_comando("pede pro muse me lembrar da prova")
    ciclo.falar_comando("tenta de novo")

    assert ciclo.controlar_whatsapp.call_count == 1
    assert "Quer que eu faça de novo?" in ciclo.executar.call_args.args[0]["resposta"]


@pytest.mark.parametrize("frase, contato, mensagem", [
    ("fala pra musa que cheguei", "Musa", "cheguei"),
    ("fala pra ana que pede pro muse avisar", "Ana", "pede pro muse avisar"),
])
def test_mensagem_para_outra_pessoa(servicos, frase, contato, mensagem):
    servicos.processar(frase)
    servicos.controlar_whatsapp.assert_called_once_with("enviar", contato=contato, mensagem=mensagem)


@pytest.mark.parametrize("frase", [
    "me lembra de pedir pro muse a lista às 9", "o que é o muse", "abrir muse", "pede uma pizza"])
def test_citar_o_muse_nao_envia(servicos, frase):
    servicos.processar(frase)
    servicos.controlar_whatsapp.assert_not_called()
