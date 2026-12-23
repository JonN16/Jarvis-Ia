"""O Jarvis entende a conversa e age, em vez de ensinar a frase certa."""

import sys

import pytest

from core.conversa import (
    completar_ajuste, confirmou, ensina_frase, pergunta_o_que_toca, perguntar_se_faz, recusou
)
from tests.apoio import da_ia


def _acoes(*acoes, resposta=""):
    return {"acoes": [{"nome": n, "parametro": p} for n, p in acoes], "resposta": resposta}


@pytest.fixture
def dizer(ciclo):
    """Fala com o Jarvis e devolve o que ele respondeu"""
    def dizer(frase, ia=None, chamando=True):
        if ia:
            ciclo.pensar.return_value = ia
        if chamando:
            ciclo.falar_comando(frase)
        else:
            ciclo.main.transcrever.return_value = frase
            ciclo.main.ciclo_de_comando(audio=b"fala")
        return ciclo.executar.call_args.args[0]["resposta"]
    return dizer


# ── As frases do teste real de 23/12 ─────────────────────────────────

@pytest.mark.parametrize("fala", [
    "Qual que é o nome dessa música", "o que tá tocando no Spotify", "que música tocando no Spotify",
    "que música é essa", "quem canta essa música", "qual é o nome da música que tá tocando"])
@pytest.mark.parametrize("chamando", [True, False])
def test_que_musica_e_essa_nao_gasta_pedido(ciclo, servicos, dizer, fala, chamando):
    dizer(fala, chamando=chamando)
    servicos.controlar_spotify.assert_called_once_with("current", None)
    ciclo.pensar.assert_not_called()


@pytest.mark.parametrize("fala", [
    "qual o nome da música do titanic", "quem canta garota de ipanema", "quem é essa pessoa"])
def test_pergunta_sobre_outra_musica(fala):
    assert not pergunta_o_que_toca(fala)


@pytest.mark.parametrize("chamando", [True, False])
def test_reiniciou_o_timer_reinicia_sem_perguntar(ciclo, servicos, dizer, chamando):
    resposta = dizer("Reiniciou o timer de estudo de novo porque eu vou começar a estudar agora", chamando=chamando)
    servicos.reiniciar_timer.assert_called_once()
    assert resposta == "resposta de reiniciar_timer"
    ciclo.pensar.assert_not_called()


def test_sem_timer_para_reiniciar_pergunta_o_tempo(ciclo, servicos, dizer):
    servicos.reiniciar_timer.return_value = None
    assert dizer("reinicia o timer").endswith("de quanto tempo?")
    dizer("50 minutos")
    assert servicos.criar.call_args.args[0].duracao.total_seconds() == 3000


def test_reclamacao_vira_conversa(ciclo, servicos, dizer):
    fala = ("Calma eu queria que você conversasse mais comigo como tipo a gente tivesse conversando mesmo que você só "
            "entende quando eu mando comandos específicos")
    assert dizer(fala, da_ia(resposta="Justo. Fala do seu jeito que eu me viro.")).startswith("Justo")
    assert servicos.acionados() == set()


# ── A IA age ─────────────────────────────────────────────────────────

def test_ia_faz_mais_de_uma_coisa_e_comenta(ciclo, servicos, dizer):
    resposta = dizer("bota um rock aí e abre o joguinho", _acoes(
        ("comando", "tocar rock"), ("abrir_app", "steam"), resposta="Bom jogo!"))
    servicos.buscar_musica.assert_called_once_with("rock")
    servicos.abrir_app.assert_called_once_with("steam")
    assert resposta == "resposta de buscar_musica. Bom jogo!"


def test_falha_nao_leva_comentario_animado(ciclo, servicos, dizer):
    servicos.abrir_app.return_value = False
    resposta = dizer("quero jogar", _acoes(("abrir_app", "steam"), resposta="Bom jogo!"))
    assert "Não consegui abrir steam" in resposta and "Bom jogo" not in resposta


def test_ia_nao_pode_dizer_que_fez_outra_coisa(ciclo, servicos, dizer):
    resposta = dizer("tá alto e me acorda cedo", _acoes(
        ("comando", "diminuir volume"), resposta="Pronto, marquei seu alarme para as 7."))
    assert resposta == "resposta de controlar_sistema"


def test_ia_que_ensina_a_frase_ganha_outra_chance(ciclo, servicos, dizer):
    ciclo.repensar.return_value = _acoes(("comando", "próxima no spotify"))
    dizer("não curti essa não", da_ia(resposta="Para trocar de música, diga 'próxima música'."))
    ciclo.repensar.assert_called_once()
    servicos.controlar_spotify.assert_called_once_with("next", None)


def test_quem_pergunta_como_pedir_recebe_a_frase(ciclo, dizer):
    assert "diga" in dizer("como eu peço pra você pular a música", da_ia(resposta="Só diga 'próxima música'."))
    ciclo.repensar.assert_not_called()


def test_ia_que_diz_que_fez_ganha_outra_chance(ciclo, servicos, dizer):
    ciclo.repensar.return_value = _acoes(("lembrete", "me acorda amanhã às 9"))
    dizer("bota aí pra eu levantar nove horas", da_ia(resposta="Alarme marcado para as 9."))
    servicos.criar.assert_called_once()


def test_frase_que_o_programa_nao_entende(ciclo, servicos, dizer):
    ciclo.repensar.return_value = _acoes(("comando", "aumentar volume"), ("comando", "pausar spotify"))
    dizer("para isso e aumenta o som", _acoes(("comando", "pausar spotify"), ("comando", "xyz abc")))
    # O que já tinha sido feito não se repete
    servicos.controlar_spotify.assert_called_once_with("pause", None)
    servicos.controlar_sistema.assert_called_once_with("volume_aumentar", None)
    aviso = ciclo.repensar.call_args.args[0]
    assert "xyz abc: o programa não entendeu" in aviso and "resposta de controlar_spotify" not in aviso


def test_sem_segunda_chance_ele_admite(ciclo, servicos, dizer):
    assert "Não consegui" in dizer("faz o negócio", _acoes(("comando", "xyz abc")))
    ciclo.repensar.assert_called_once()


def test_pesquisa_junto_com_acao(ciclo, servicos, dizer):
    assert dizer("abre a steam e me diz o dólar", da_ia("abrir_app", "steam", "Cinco reais.", pesquisou=True)
                 ) == "Abrindo steam. Cinco reais."


def test_encerrar_pela_ia_depois_de_hey_jarvis(ciclo, dizer):
    dizer("pode ir embora", da_ia("encerrar"))
    assert ciclo.executar.call_args.args[0]["acao"] == "encerrar"


# ── Confirmações ─────────────────────────────────────────────────────

def test_ia_nunca_fecha_nem_envia_sem_o_sim(ciclo, servicos, dizer):
    servicos.abertos.return_value = ["chrome"]
    resposta = dizer("cansei, fecha tudo e avisa a ana", _acoes(
        ("comando", "fechar chrome"), ("comando", "manda mensagem para Ana dizendo que já vou"),
        ("comando", "pausar spotify"), resposta="Descansa!"))
    assert servicos.acionados() == {"controlar_spotify"}
    assert resposta == "resposta de controlar_spotify. Posso fechar chrome?"

    # Uma confirmação de cada vez
    assert dizer("pode fechar", chamando=False) == "processo encerrado. Envio para Ana: já vou?"
    servicos.encerrar_processo_janela.assert_called_once_with("chrome")
    servicos.controlar_whatsapp.assert_not_called()
    dizer("não, deixa", chamando=False)
    servicos.controlar_whatsapp.assert_not_called()


def test_sim_para_a_mensagem_da_ia(ciclo, servicos, dizer):
    assert dizer("fala com a ana que eu já vou", _acoes(("comando", "manda mensagem para Ana dizendo que já vou"))
                 ) == "Envio para Ana: já vou?"
    dizer("sim")
    servicos.controlar_whatsapp.assert_called_once_with("enviar", contato="Ana", mensagem="já vou")


@pytest.mark.parametrize("pedido", [
    "me lembra de fechar a janela às 8", "tocar música para dormir", "reinicia o timer", "desliga o timer"])
def test_o_que_so_parece_arriscado_nao_pede_confirmacao(ciclo, pedido):
    assert not ciclo.main._precisa_confirmar(pedido)


@pytest.mark.parametrize("pedido, pergunta", [
    ("fechar o discord", "Posso fechar o discord?"), ("jarvis, fecha a steam por favor", "Posso fechar a steam?"),
    ("desligar o computador em 30", "Posso desligar o computador em 30?"), ("suspender", "Posso suspender o computador?"),
    ("fecha o chrome e abre o discord", None), ("me fala se fecha hoje", None)])
def test_pergunta_natural(pedido, pergunta):
    assert perguntar_se_faz(pedido) == pergunta


def test_respostas_a_confirmacao():
    assert all(map(confirmou, ["pode fechar", "sim, fecha ele", "isso, reinicia", "claro, pode desligar"]))
    assert not any(map(confirmou, ["pode deixar", "não pode fechar", "sim mas espera", "fechar o discord"]))
    assert all(map(recusou, ["não precisa", "agora não", "não, deixa aberto", "deixa pra depois"]))
    assert not any(map(recusou, ["não, fecha o discord", "sim"]))


# ── Conversa ou comando ──────────────────────────────────────────────

@pytest.mark.parametrize("fala", [
    "o que é o discord", "quanto custa o spotify premium", "acho que vou dormir mais cedo hoje",
    "me explica como funciona um explorador de arquivos", "que dia é a prova de cálculo",
    "eu sou muito ruim em cálculo", "cálculo é muito difícil", "me fale sobre buracos negros",
    "eu tava pensando em desligar o computador e ler um livro", "por que o volume da terra é tão grande",
    "quem criou o obsidian", "você acha que eu devia usar o vscode ou outro editor"])
def test_conversa_que_cita_um_comando_vai_para_a_ia(servicos, fala):
    assert servicos.processar(fala) is None
    assert servicos.acionados() <= {"buscar_aprendizado"}


@pytest.mark.parametrize("fala", [
    "pausa a música e abre o discord", "abre o discord e fecha o chrome", "liga o modo jogo e bota uma música"])
def test_dois_pedidos_na_frase_vao_para_a_ia(servicos, fala):
    assert servicos.processar(fala) is None
    assert servicos.acionados() == set()


def test_sem_o_gemini_vale_o_palpite_pelas_palavras(ciclo, servicos, dizer):
    fora = da_ia(resposta="O Gemini está fora do ar.", erro=True)
    dizer("eu tô precisando muito que abre o discord pra mim agora porque o pessoal tá esperando", fora)
    servicos.abrir_app.assert_called_once_with("discord")
    # Mas nunca no que faz estrago
    assert dizer("eu tô achando que vou dormir", fora) == "O Gemini está fora do ar."
    servicos.controlar_sistema.assert_not_called()


def test_resposta_a_uma_pergunta_da_ia_vai_para_ela(ciclo, servicos, dizer):
    dizer("fecha aquele programa lá que eu te falei outro dia, sabe", da_ia(resposta="Qual programa?"))
    # Sozinho, "o discord" abriria o Discord
    assert dizer("o discord", _acoes(("comando", "fechar discord")), chamando=False) == "Posso fechar discord?"
    servicos.abrir_app.assert_not_called()


def test_mensagem_no_lugar_da_resposta_nao_vai_para_a_ia(ciclo, servicos, dizer):
    dizer("tô sem ideia do que fazer", da_ia(resposta="Quer sair um pouco?"))
    ciclo.pensar.reset_mock()
    dizer("fala pra Ana que eu passo lá")
    ciclo.pensar.assert_not_called()
    servicos.controlar_whatsapp.assert_called_once()


@pytest.mark.parametrize("fala, anterior, comando", [
    ("mais um pouco", "aumenta o volume", "aumentar volume"), ("mais", "diminuir brilho", "diminuir brilho"),
    ("abaixa um pouquinho", "aumentar volume", "diminuir volume"),
    ("mais um pouco", "volume do spotify para 40%", "volume do spotify em 55"),
    ("mais um pouco", "abrir discord", None), ("mais música", "aumentar volume", None)])
def test_mais_um_pouco(fala, anterior, comando):
    assert completar_ajuste(fala, anterior) == comando


def test_mais_um_pouco_duas_vezes(ciclo, servicos, dizer):
    for fala in ("aumentar volume", "mais um pouco", "mais"):
        dizer(fala, chamando=False)
    assert servicos.controlar_sistema.call_count == 3
    ciclo.pensar.assert_not_called()


@pytest.mark.parametrize("resposta, ensina", [
    ("Para ver o que está tocando no Spotify, diga 'o que está tocando no spotify'.", True),
    ("Para ajustar o timer de um modo, diga 'muda o timer do modo estudo para' o tempo que você quiser.", True),
    ("É só dizer próxima música.", True), ("Ponteiro guarda um endereço. Quer um exemplo?", False),
    ("Diga para ela que você sente muito.", False)])
def test_percebe_que_a_ia_ensinou_uma_frase(resposta, ensina):
    assert ensina_frase(resposta, "faz aquilo") is ensina


# ── Privacidade ──────────────────────────────────────────────────────

def test_resultado_dos_comandos_nao_vai_para_a_ia(ciclo, servicos, dizer):
    servicos.listar.return_value = "Você tem: consulta no médico, amanhã às 9."
    assert "médico" in dizer("o que eu tenho marcado aí", _acoes(("comando", "quais são meus lembretes")))
    contado = ciclo.main.anotar_resultado.call_args.args[0]
    assert "médico" not in contado and "feito" in contado


def test_aulas_nunca_vao_para_a_ia(ciclo, dizer, monkeypatch):
    monkeypatch.setattr(ciclo.main, "ENVIAR_DADOS_PESSOAIS", True)
    monkeypatch.setattr(ciclo.main, "responder_jupiter", lambda *_: "Cálculo às 8")
    assert "Cálculo" in dizer("tem coisa da facul amanhã", _acoes(("comando", "quais minhas aulas amanhã")))
    assert "Cálculo" not in str(ciclo.main.anotar_resultado.call_args)
    assert "Cálculo" not in str(sys.modules["services.gemini_service"].adicionar_ao_historico.call_args_list)


# ── Navegador e modos ────────────────────────────────────────────────

@pytest.mark.parametrize("da_ia_veio", ["fechar navegador", "fechar chrome"])
def test_fecha_o_navegador_que_esta_aberto(ciclo, servicos, dizer, da_ia_veio):
    """O Chrome é palpite da IA: só o Opera está aberto"""
    fala = "tá pesado demais aquele navegador, dá um jeito nisso"
    assert dizer(fala, _acoes(("comando", da_ia_veio))) == "Posso fechar opera?"
    dizer("sim")
    servicos.encerrar_processo_janela.assert_called_once_with("opera")


def test_varios_navegadores_abertos(ciclo, servicos, dizer):
    servicos.abertos.return_value = ["opera", "edge"]
    assert dizer("fecha o navegador", chamando=False) == "Qual eu fecho: opera ou edge?"
    servicos.encerrar_processo_janela.assert_not_called()
    dizer("o Edge", chamando=False)
    servicos.encerrar_processo_janela.assert_called_once_with("msedge")
    dizer("fecha o navegador")
    dizer("nenhum, deixa")
    servicos.encerrar_processo_janela.assert_called_once()


def test_nenhum_navegador_aberto(ciclo, servicos, dizer):
    servicos.abertos.return_value = []
    assert "nenhum navegador" in dizer("fecha aquele navegador")
    servicos.encerrar_processo_janela.assert_not_called()


def test_continuacao_confirma_o_navegador_pelo_nome(ciclo, servicos, dizer):
    assert dizer("fecha o navegador", chamando=False) == "Posso fechar o opera?"
    servicos.encerrar_processo_janela.assert_not_called()


def test_gemini_fora_do_ar_na_continuacao(ciclo, dizer):
    fora = {**da_ia("ignorar", resposta="O Gemini está fora do ar."), "erro": True}
    ciclo.pensar.return_value = fora
    ciclo.main.transcrever.return_value = "e a de lá é maior"
    ciclo.main.ciclo_de_comando(audio=b"fala")
    ciclo.executar.assert_not_called()  # pode nem ser com ele
    dizer("me conta uma curiosidade", da_ia(resposta="O polvo tem três corações."))
    assert dizer("e a baleia", fora, chamando=False) == "O Gemini está fora do ar."
