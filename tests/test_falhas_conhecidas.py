"""
Falhas que já existem no código, descritas pelo comportamento esperado.

São marcadas com xfail(strict=True): não quebram a execução enquanto a falha
existir, mas o teste passa a acusar erro quando ela for corrigida. Nesse
momento, retire a marca e mova o caso para o arquivo de testes correspondente.
"""

import pytest

from core.brain import processar_comando


def falha(motivo):
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=motivo)


@falha("os comandos de WhatsApp são verificados por último, então o texto da "
       "mensagem dispara outros comandos")
@pytest.mark.parametrize("mensagem", [
    "vou dormir",                 # suspende o computador
    "vou abrir o discord",        # abre o Discord
    "o volume está alto",         # consulta o volume
    "a reunião é amanhã",         # salva a frase como fato no Obsidian
])
def test_texto_da_mensagem_nao_dispara_outro_comando(servicos, mensagem):
    processar_comando(f"manda mensagem pro joão dizendo que {mensagem}")

    assert servicos.acionados() == {"controlar_whatsapp"}


@falha("'para' e 'não' em qualquer ponto da mensagem são lidos como cancelamento")
@pytest.mark.parametrize("mensagem", ["vou para casa", "não vou hoje"])
def test_mensagem_pendente_com_para_ou_nao_e_enviada(ciclo, mensagem):
    ciclo.falar_comando("manda mensagem para ana")
    ciclo.falar_comando(mensagem)

    ciclo.controlar_whatsapp.assert_called_once_with(
        "enviar", contato="Ana", mensagem=mensagem)


@falha("os blocos de abrir aplicativo vêm antes dos de janela")
@pytest.mark.parametrize("app", ["chrome", "spotify", "discord"])
def test_minimizar_app_conhecido_nao_abre_o_app(servicos, app):
    processar_comando(f"minimizar {app}")

    servicos.abrir_app.assert_not_called()
    servicos.controlar_janela.assert_called_once_with("minimizar", app)


@falha("'minimizar' é verificado antes de 'minimizar tudo', e procura uma "
       "janela chamada 'tudo'")
def test_minimizar_tudo(servicos):
    processar_comando("minimizar tudo")

    servicos.controlar_janela.assert_called_once_with("minimizar_tudo")


@falha("a palavra 'janela' é tratada como nome de aplicativo")
@pytest.mark.parametrize("acao", ["minimizar", "maximizar", "restaurar"])
def test_operar_a_janela_ativa(servicos, acao):
    processar_comando(f"{acao} janela")

    servicos.controlar_janela.assert_called_once_with(acao, None)


@falha("a remoção do artigo 'o ' também corta o fim de 'bloco'")
def test_fechar_bloco_de_notas(servicos):
    processar_comando("fechar bloco de notas")

    servicos.encerrar_processo_janela.assert_called_once_with("notepad")


@falha("'em 20' é sempre lido como nível final, então o volume pode até cair")
def test_aumentar_volume_em_certa_quantidade(servicos):
    processar_comando("aumentar volume em 20")

    servicos.controlar_sistema.assert_called_once_with("volume_aumentar", "20")


@falha("a preposição de 'no obsidian' fica no título: 'Compras No'")
def test_titulo_da_nota_sem_preposicao(servicos):
    processar_comando("criar nota compras no obsidian")

    servicos.criar_nota.assert_called_once_with("Compras")


@falha("a preposição de 'no obsidian' fica no termo buscado: 'receitas no'")
def test_termo_da_busca_sem_preposicao(servicos):
    processar_comando("buscar receitas no obsidian")

    servicos.buscar_notas.assert_called_once_with("receitas")


@falha("a regra 'X é Y' captura a frase antes e salva o fato 'eu nome é joão'")
def test_meu_nome_e(servicos):
    processar_comando("meu nome é joão")

    servicos.salvar_preferencia.assert_called_once_with("usuario", "nome", "João")
