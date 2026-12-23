"""Pedidos ao Muse, o agente da Meta, que vão para a conversa dele no WhatsApp"""

import pytest
from tests.apoio import da_ia  # noqa: E402


@pytest.mark.parametrize("frase, pedido", [
    ("pede pro Muse me lembrar da prova dia 15", "me lembrar da prova dia 15"),
    ("Jarvis, peça ao Muse para me lembrar da prova dia 15", "me lembrar da prova dia 15"),
    ("pede para o muse que me lembre da prova", "me lembre da prova"),
    ("você pode pedir pro muse pesquisar passagens", "pesquisar passagens"),
    ("pede pro muse pra mim uma lista de compras", "uma lista de compras"),
    ("pergunta pro muse que horas é a prova", "que horas é a prova"),
    ("quero perguntar ao muse o que eu tenho amanhã", "o que eu tenho amanhã"),
    ("fala pro muse que amanhã tenho prova", "amanhã tenho prova"),
    ("quero que você peça pro muse cancelar o dentista", "cancelar o dentista"),
    ("avisa o muse que a prova mudou", "a prova mudou"),
    ("manda pro muse comprar pão amanhã", "comprar pão amanhã"),
    ("manda mensagem pro muse dizendo que a prova mudou", "a prova mudou"),
    ("manda uma mensagem para o muse no whatsapp perguntando que dia é a prova", "que dia é a prova"),
    # Como o reconhecimento de voz pode escrever o nome
    ("pede pro mius me lembrar da prova", "me lembrar da prova"),
    ("pede pro muse lembrar da prova", "me lembrar da prova"),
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
        "Mandei pro Muse: me lembrar da prova. A resposta dele chega no WhatsApp.")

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


# ── Frases soltas e nome trocado: pergunta antes ─────────────────────

_REAIS = [  # ditas num teste real, em 2026-12-23
    ("pede para o almoço e marcar um horário para mim amanhã na minha agenda",
     "marcar um horário para mim amanhã na minha agenda"),
    ("eu falei para você pedir para o muse lembrar de mim algo amanhã", "me lembrar de algo amanhã"),
    ("então coloca pede por música no whatsapp lembrar da prova amanhã", "me lembrar da prova amanhã"),
    ("música esquecer essa negócio que eu marquei amanhã", "esquecer essa negócio que eu marquei amanhã"),
]


@pytest.mark.parametrize("frase, pedido", _REAIS + [
    ("muse, me lembra da prova amanhã", "me lembra da prova amanhã"),
    ("pede pro musa me lembrar da prova", "me lembrar da prova"),
    ("eu falei para você perguntar pro muse que horas é a prova", "que horas é a prova"),
    ("fala pro news que a prova mudou", "a prova mudou"),
    ("coloca no muse um lembrete da prova amanhã às 9", "coloca um lembrete da prova amanhã às 9"),
    ("me lembra da prova amanhã às 9 pelo muse", "me lembra da prova amanhã às 9"),
])
@pytest.mark.parametrize("chamado", [True, False])
def test_na_duvida_le_o_texto_e_so_envia_com_o_sim(ciclo, servicos, frase, pedido, chamado):
    def dizer(fala):
        if chamado:
            return ciclo.falar_comando(fala)
        ciclo.main.transcrever.return_value = fala
        ciclo.main.ciclo_de_comando(audio=b"fala")

    dizer(frase)
    assert ciclo.executar.call_args.args[0]["resposta"].endswith(f"Posso mandar pro Muse: {pedido}?")
    assert servicos.acionados() == set()
    ciclo.pensar.assert_not_called()

    dizer("sim")
    ciclo.controlar_whatsapp.assert_called_once_with("enviar", contato="Muse", mensagem=pedido)
    assert ciclo.main._ultimo().comando == frase
    assert ciclo.main._ultimo().envio == ("Muse", pedido)


@pytest.mark.parametrize("frase", [
    "pede para o almoço uma pizza", "o que eu peço para o almoço", "pede uma música", "música anterior",
    "próxima música", "tocar música esquecer", "música do legião urbana", "manda mensagem pra ana sobre o almoço",
    "almoço amanhã", "lembre que o almoço é meio-dia", "essa música me lembra a infância",
    "me lembra do almoço amanhã às 11", "o museu abre que horas", "conecta o mouse", "o muse é da meta",
    "música me lembra você", "tocar músicas para esquecer",
])
def test_frases_comuns_nao_viram_pedido_ao_muse(ciclo, servicos, frase):
    ciclo.falar_comando(frase)
    for chamada in ciclo.controlar_whatsapp.call_args_list:
        assert chamada.kwargs["contato"] != "Muse"
    assert "Muse" not in ciclo.executar.call_args.args[0]["resposta"]


def test_sem_hey_jarvis_le_so_o_texto(ciclo):
    ciclo.main.transcrever.return_value = "então pede para o muse me levar para uma prova amanhã"
    ciclo.main.ciclo_de_comando(audio=b"fala")
    assert ciclo.executar.call_args.args[0]["resposta"] == (
        "Posso mandar pro Muse: me levar para uma prova amanhã?")


@pytest.mark.parametrize("correcao", [
    "não, é me lembrar da prova amanhã", "não me lembrar da prova amanhã", "eu disse me lembrar da prova amanhã",
    "me lembrar da prova amanhã", "não, pede pro muse me lembrar da prova amanhã",
    "pede pro muse me lembrar da prova amanhã"])
def test_da_para_corrigir_o_texto(ciclo, correcao):
    ciclo.falar_comando("eu falei pra pedir pro muse me levar para uma prova")
    ciclo.falar_comando(correcao)
    assert ciclo.executar.call_args.args[0]["resposta"] == "Posso mandar pro Muse: me lembrar da prova amanhã?"
    ciclo.controlar_whatsapp.assert_not_called()

    ciclo.falar_comando("isso mesmo")
    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Muse", mensagem="me lembrar da prova amanhã")


@pytest.mark.parametrize("fala", ["não", "cancela", "que horas são"])
def test_sem_o_sim_nao_envia(ciclo, fala):
    ciclo.falar_comando("música esquecer o que eu marquei")
    ciclo.falar_comando(fala)
    ciclo.falar_comando("sim")
    ciclo.controlar_whatsapp.assert_not_called()


def test_a_ia_so_escreve_o_texto(ciclo):
    ciclo.pensar.return_value = da_ia("muse", "me lembrar da prova amanhã", "")
    ciclo.falar_comando("faz isso para mim então")
    assert ciclo.executar.call_args.args[0]["resposta"] == "Posso mandar pro Muse: me lembrar da prova amanhã?"
    ciclo.controlar_whatsapp.assert_not_called()

    ciclo.falar_comando("pode mandar")
    ciclo.controlar_whatsapp.assert_called_once()


def test_pedido_repetido_depois_da_pergunta_nao_vai_inteiro(ciclo):
    ciclo.falar_comando("pede pro muse")
    ciclo.falar_comando("pede pro muse me lembrar da prova")
    ciclo.controlar_whatsapp.assert_called_once_with("enviar", contato="Muse", mensagem="me lembrar da prova")


# ── Abrir a conversa ─────────────────────────────────────────────────

@pytest.mark.parametrize("frase, contato", [
    ("abre a conversa do muse", "Muse"), ("abrir a conversa do almoço", "Muse"),
    ("abre a conversa da ana no whatsapp", "Ana"), ("me mostra a resposta do muse", "Muse")])
def test_abre_a_conversa(servicos, frase, contato):
    servicos.processar(frase)
    servicos.controlar_whatsapp.assert_called_once_with("abrir_conversa", contato=contato)
    assert servicos.acionados() == {"controlar_whatsapp"}


def test_abre_a_ultima_conversa(ciclo):
    ciclo.falar_comando("você consegue abrir a conversa dele para mim")
    ciclo.controlar_whatsapp.assert_not_called()

    ciclo.falar_comando("pede pro muse me lembrar da prova")
    ciclo.falar_comando("você consegue abrir a conversa dele para mim")
    ciclo.controlar_whatsapp.assert_called_with("abrir_conversa", contato="Muse")
    ciclo.pensar.assert_not_called()
