"""
Falhas que já existem no código, descritas pelo comportamento esperado.

São marcadas com xfail(strict=True): não quebram a execução enquanto a falha
existir, mas o teste passa a acusar erro quando ela for corrigida. Nesse
momento, retire a marca e mova o caso para o arquivo de testes correspondente.
"""

import pytest


def falha(motivo):
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=motivo)


@falha("os blocos de abrir aplicativo vêm antes dos de janela")
@pytest.mark.parametrize("app", ["chrome", "spotify", "discord"])
def test_minimizar_app_conhecido_nao_abre_o_app(servicos, app):
    servicos.processar(f"minimizar {app}")

    servicos.abrir_app.assert_not_called()
    servicos.controlar_janela.assert_called_once_with("minimizar", app)


@falha("'minimizar' é verificado antes de 'minimizar tudo', e procura uma "
       "janela chamada 'tudo'")
def test_minimizar_tudo(servicos):
    servicos.processar("minimizar tudo")

    servicos.controlar_janela.assert_called_once_with("minimizar_tudo")


@falha("a palavra 'janela' é tratada como nome de aplicativo")
@pytest.mark.parametrize("acao", ["minimizar", "maximizar", "restaurar"])
def test_operar_a_janela_ativa(servicos, acao):
    servicos.processar(f"{acao} janela")

    servicos.controlar_janela.assert_called_once_with(acao, None)


@falha("a remoção do artigo 'o ' também corta o fim de 'bloco'")
def test_fechar_bloco_de_notas(servicos):
    servicos.processar("fechar bloco de notas")

    servicos.encerrar_processo_janela.assert_called_once_with("notepad")


@falha("'em 20' é sempre lido como nível final, então o volume pode até cair")
def test_aumentar_volume_em_certa_quantidade(servicos):
    servicos.processar("aumentar volume em 20")

    servicos.controlar_sistema.assert_called_once_with("volume_aumentar", "20")


@falha("a preposição de 'no obsidian' fica no título: 'Compras No'")
def test_titulo_da_nota_sem_preposicao(servicos):
    servicos.processar("criar nota compras no obsidian")

    servicos.criar_nota.assert_called_once_with("Compras")


@falha("a preposição de 'no obsidian' fica no termo buscado: 'receitas no'")
def test_termo_da_busca_sem_preposicao(servicos):
    servicos.processar("buscar receitas no obsidian")

    servicos.buscar_notas.assert_called_once_with("receitas")


@falha("a regra 'X é Y' captura a frase antes e salva o fato 'eu nome é joão'")
def test_meu_nome_e(servicos):
    servicos.processar("meu nome é joão")

    servicos.salvar_preferencia.assert_called_once_with("usuario", "nome", "João")
