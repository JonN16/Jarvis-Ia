"""Testes dos modos: a frase, o arquivo modos.ini e o que cada modo aciona"""

import importlib
from datetime import timedelta
from unittest.mock import call

import pytest

from services import lembretes_service, modos_service


@pytest.fixture
def modos(servicos):
    servicos.abrir_app.return_value = True
    servicos.criar.return_value = "Timer contando."
    servicos.cancelar_do_modo.return_value = False
    servicos.falar = lambda frase: (servicos.processar(frase) or {}).get("resposta")
    return servicos


def _escrever(texto):
    modos_service.ARQUIVO.write_text(texto, encoding="utf-8")


@pytest.mark.parametrize("frase", [
    "modo estudo", "Modo estudo.", "modo de estudo", "ativar modo estudo", "jarvis, liga o modo estudos por favor",
    "entrar no modo estudo", "quero modo estudar", "coloca no modo estudo",
])
def test_liga_o_modo(modos, frase):
    resposta = modos.falar(frase)
    assert resposta == "Modo estudo ligado. Abri claude. Timer contando. resposta de controlar_spotify."
    modos.abrir_app.assert_called_once_with("claude")
    modos.controlar_spotify.assert_called_once_with("liked")
    pedido = modos.criar.call_args.args[0]
    assert (pedido.tipo, pedido.texto, pedido.duracao, pedido.do_modo) == (
        "timer", "modo estudo", timedelta(minutes=50), True)


@pytest.mark.parametrize("frase, minutos", [
    ("modo estudo por 30 minutos", 30), ("ativar modo estudo de uma hora", 60),
    ("modo estudo com timer de 25 minutos", 25), ("modo programação por meia hora", 30),
])
def test_tempo_dito_na_frase(modos, frase, minutos):
    modos.falar(frase)
    assert modos.criar.call_args.args[0].duracao == timedelta(minutes=minutos)


def test_sem_acento_e_sem_timer(modos):
    assert modos.falar("modo programacao").startswith("Modo programação ligado. Abri vscode e claude.")
    modos.criar.assert_not_called()


def test_playlist_e_sites_do_arquivo(modos):
    _escrever("[foco]\nabrir = obsidian\nsites = youtube.com, https://usp.br\nplaylist = Mix Amor\ntimer = 25\n")
    modos.webbrowser.open.return_value = True
    modos.falar("modo foco")
    modos.controlar_spotify.assert_called_once_with("my_playlist", "Mix Amor")
    assert modos.webbrowser.open.mock_calls == [call("https://youtube.com"), call("https://usp.br")]
    assert modos.criar.call_args.args[0].duracao == timedelta(minutes=25)


def test_conta_o_que_falhou(modos):
    _escrever("[foco]\nabrir = nada, discord\nplaylist = x\ntimer = bastante\n")
    modos.abrir_app.side_effect = lambda nome: nome == "discord"
    modos.controlar_spotify.return_value = {"sucesso": False, "mensagem": "Não encontrei a playlist x."}
    assert modos.falar("modo foco") == (
        "Modo foco ligado. Abri discord. Não consegui abrir nada. "
        "Não entendi o timer bastante. Escreva, por exemplo, 50 minutos. Não encontrei a playlist x.")


def test_nada_funcionou_ou_modo_vazio(modos):
    _escrever("[foco]\nabrir = nada\n[vazio]\nabrir =\n")
    modos.abrir_app.return_value = False
    assert modos.falar("modo foco") == "Não consegui ligar o modo foco. Não consegui abrir nada."
    assert "está vazio" in modos.falar("modo vazio")


def test_sair(modos):
    assert modos.falar("sair do modo") == "Nenhum modo está ligado."
    modos.falar("modo estudo")
    modos.cancelar_do_modo.return_value = True
    modos.controlar_spotify.reset_mock()
    assert modos.falar("sair do modo") == "Saí do modo estudo. Cancelei o timer. resposta de controlar_spotify."
    modos.controlar_spotify.assert_called_once_with("pause")
    modos.encerrar_processo_janela.assert_not_called()


@pytest.mark.parametrize("frase", ["encerrar modo jogo", "desligar o modo jogo", "fechar modo jogo"])
def test_sair_nao_fecha_programas_nem_mexe_na_musica(modos, frase):
    assert modos.falar(frase) == "Saí do modo jogo."
    modos.encerrar_processo_janela.assert_not_called()
    modos.controlar_spotify.assert_not_called()


def test_listar_e_modo_desconhecido(modos):
    assert modos.falar("quais são meus modos").startswith("Você tem: estudo, programação, jogo, descanso e estrutura de dados.")
    assert modos.falar("ativar modo avião").startswith("Não tenho o modo avião.")


def test_editar(modos, monkeypatch):
    abertos = []
    monkeypatch.setattr(modos_service.os, "startfile", abertos.append, raising=False)
    for frase in ("editar os modos", "mudar meus modos", "criar um modo novo"):
        assert modos.falar(frase).startswith("Abri o arquivo dos modos.")
    assert abertos == [modos_service.ARQUIVO] * 3
    assert modos_service.ARQUIVO.exists()


@pytest.mark.parametrize("frase", [
    "qual o modo de preparo do bolo", "modo de preparo do bolo de cenoura", "de modo geral, o que é física",
    "me explica o modo subjuntivo",
])
def test_outros_assuntos_vao_para_a_ia(modos, frase):
    assert modos.processar(frase) is None


def test_nao_atrapalha_outros_comandos(modos):
    modos.falar("ativar modo sleep")
    modos.controlar_sistema.assert_called_once_with("suspender")
    modos.falar("me lembra de ligar o modo estudo às 8")
    assert modos.criar.call_args.args[0].tipo == "lembrete"
    modos.abrir_app.assert_not_called()
    modos.falar("manda mensagem para Ana dizendo modo estudo")
    modos.abrir_app.assert_not_called()


@pytest.mark.parametrize("texto, linha", [
    ("[foco]\nabrir claude\n", 2), ("abrir = claude\n", 1), ("[foco]\n[foco]\n", 2)])
def test_arquivo_com_erro(modos, texto, linha):
    _escrever(texto)
    assert f"erro na linha {linha}." in modos.falar("modo foco")


def test_arquivo_salvo_em_ansi(modos):
    modos_service.ARQUIVO.write_bytes("[programação]\nplaylist = canções\n".encode("cp1252"))
    assert [(m.nome, m.playlist) for m in modos_service.carregar()] == [("programação", "canções")]


def test_ia_nao_diz_que_ligou():
    desmentir = importlib.import_module("core.promessas").desmentir
    for mentira in ("Modo foco ativado.", "Ativando o modo foco.", "Pronto, liguei o modo foco."):
        assert desmentir(mentira)
    assert not desmentir("O modo escuro cansa menos a vista.")


def test_timer_do_modo_e_trocado_sem_mexer_nos_outros(tmp_path, monkeypatch):
    from datetime import datetime
    from core.lembretes import Pedido
    monkeypatch.setattr(lembretes_service, "ARQUIVO", tmp_path / "lembretes.json")
    fim, duracao = datetime.now() + timedelta(minutes=5), timedelta(minutes=5)
    lembretes_service.criar(Pedido("criar", "timer", "arroz", fim, duracao=duracao))
    lembretes_service.criar(Pedido("criar", "timer", "modo estudo", fim, duracao=duracao, do_modo=True))
    assert "timer modo estudo, faltam" in lembretes_service.listar()
    assert lembretes_service.cancelar_do_modo() is True
    assert lembretes_service.cancelar_do_modo() is False
    assert "arroz" in lembretes_service.listar() and "modo" not in lembretes_service.listar()


# ------------------------------------------------------------------
# Trocar a música de um modo
# ------------------------------------------------------------------
def _playlist(nome="estudo"):
    return next(m.playlist for m in modos_service.carregar() if m.nome == nome)


@pytest.mark.parametrize("frase", [
    "troca a música do modo estudo para mix amor", "muda a playlist do modo estudo pra Mix Amor, por favor",
    "coloca a playlist mix amor no modo estudo", "usa o mix amor no modo de estudo",
    "coloca a música do mix amor para estudar em vez dessas daí",
])
def test_troca_a_musica_com_o_modo_desligado(modos, frase):
    modos.controlar_spotify.return_value = {"sucesso": True, "mensagem": "a playlist Mix Amor"}
    assert modos.falar(frase) == "Pronto, o modo estudo agora toca a playlist Mix Amor."
    modos.controlar_spotify.assert_called_once_with("find_my_playlist", "mix amor")
    modos.buscar_musica.assert_not_called()
    assert (_playlist(), _playlist("programação")) == ("mix amor", "curtidas")


@pytest.mark.parametrize("frase", [
    # Como a pessoa falou no primeiro teste real
    "Não não é você colocou tipo músicas que não são boas para ouvir enquanto estuda poderia ser pode tipo "
    "colocar a música do mix amor para estudar em vez dessas daí",
    "coloca a playlist mix amor em vez dessas", "troca a playlist para mix amor", "troca as músicas por mix amor",
    "coloca a playlist mix amor nesse modo", "troca a música desse modo para mix amor",
])
def test_troca_com_o_modo_ligado_toca_na_hora(modos, frase):
    modos.falar("modo estudo")
    modos.controlar_spotify.reset_mock()
    modos.controlar_spotify.return_value = {"sucesso": True, "mensagem": "Tocando a playlist Mix Amor"}
    assert modos.falar(frase) == (
        "Tocando a playlist Mix Amor. Guardei para as próximas vezes no modo estudo.")
    modos.controlar_spotify.assert_called_once_with("my_playlist", "mix amor")
    assert _playlist() == "mix amor"
    modos.falar("modo estudo")
    modos.controlar_spotify.assert_called_with("my_playlist", "mix amor")


def test_nao_guarda_o_que_nao_achou(modos):
    modos.controlar_spotify.return_value = {"sucesso": False, "mensagem": "Não encontrei a playlist mix amor."}
    resposta = modos.falar("troca a música do modo estudo para mix amor")
    assert resposta.startswith("Não encontrei a playlist mix amor. Não mudei o modo estudo.")
    assert "usa essa playlist no modo estudo" in resposta
    assert _playlist() == "curtidas"


@pytest.mark.parametrize("frase", [
    "usa essa playlist no modo estudo", "guarda a playlist que está tocando no modo estudo",
    "coloca esse mix no modo estudo"])
def test_guarda_a_que_esta_tocando(modos, frase):
    link = "https://open.spotify.com/playlist/37i9dQZF1EQabc"
    modos.controlar_spotify.return_value = {"sucesso": True, "mensagem": link}
    assert modos.falar(frase).startswith("Pronto, guardei")
    modos.controlar_spotify.assert_called_once_with("current_playlist")
    assert _playlist() == link


def test_curtidas_e_falta_o_nome(modos):
    assert modos.falar("coloca minhas curtidas no modo jogo") == "Pronto, o modo jogo agora toca suas músicas curtidas."
    assert _playlist("jogo") == "curtidas"
    assert modos.falar("troca a música do modo jogo").startswith("Qual playlist?")
    assert modos.falar("coloca a playlist x nesse modo").startswith("Nenhum modo está ligado.")


@pytest.mark.parametrize("ligado", [False, True])
def test_pedido_comum_de_musica_nao_muda_o_modo(modos, ligado):
    if ligado:
        modos.falar("modo estudo")
    for frase in ("tocar playlist treino", "coloca a playlist mix amor", "tocar música para estudar",
                  "toca Legião Urbana", "coloca a música Evidências"):
        modos.falar(frase)
    assert _playlist() == "curtidas"


def test_guardar_mantem_o_resto_do_arquivo(modos):
    _escrever("# meu\n[foco, x]\nabrir = a\nPlaylist : velha\ntimer = 5\n\n[b]\nabrir = c\n[d]\nplaylist = e")
    for modo in modos_service.carregar():
        modos_service.guardar(modo, "playlist", "nova")
    assert modos_service.ARQUIVO.read_text(encoding="utf-8-sig") == (
        "# meu\n[foco, x]\nabrir = a\nplaylist = nova\ntimer = 5\n\n[b]\nplaylist = nova\nabrir = c\n[d]\nplaylist = nova\n")


def test_ia_reescreve_a_troca(ciclo, servicos):
    servicos.controlar_spotify.return_value = {"sucesso": True, "mensagem": "a playlist Mix Amor"}
    ciclo.pensar.return_value = {"acao": "mudar_modo", "resposta": "",
                                 "parametro": "troca a playlist do modo estudo para mix amor"}
    ciclo.falar_comando("essas aí não dão pra estudar não, prefiro mix amor")
    assert "agora toca a playlist Mix Amor" in ciclo.executar.call_args.args[0]["resposta"]
    assert _playlist() == "mix amor"


# ------------------------------------------------------------------
# Mudar o que o modo abre e o timer
# ------------------------------------------------------------------
def _modo(nome="estudo"):
    return next(m for m in modos_service.carregar() if m.nome == nome)


@pytest.mark.parametrize("frase", [
    # Como a pessoa falou no teste real
    "e quero que você saiba que quando eu pedir o modo estudo quero que você abra o cloud e diretamente",
    "então edito modo para o quando o modo estudo eu pedi moto estudo você abre o cloud",
])
def test_frases_soltas_do_teste_real(modos, frase):
    assert modos.falar(frase) == "O modo estudo já abre claude."
    _escrever("[estudo]\nabrir = discord\n")
    assert modos.falar(frase) == "Pronto, o modo estudo agora abre discord e claude."
    assert _modo().abrir == ["discord", "claude"]
    modos.abrir_app.assert_not_called()


@pytest.mark.parametrize("frase", [
    "coloca o obsidian e o discord no modo estudo", "quando eu falar modo estudo abre o obsidian e o discord também",
    "adiciona obsidian e discord no modo de estudo por favor", "abre o obsidian e o discord no modo estudo",
    "quero que o modo estudo abra o obsidian e o discord",
])
def test_coloca_programas(modos, frase):
    assert modos.falar(frase) == "Pronto, o modo estudo agora abre claude, obsidian e discord."
    assert _modo().abrir == ["claude", "obsidian", "discord"]
    assert _modo().playlist == "curtidas"


@pytest.mark.parametrize("frase", [
    "tira o discord do modo jogo", "quando eu pedir o modo jogo não abre mais o discord",
    "remove o discord do modo jogo por favor"])
def test_tira_programa(modos, frase):
    assert modos.falar(frase) == "Pronto, o modo jogo não abre mais nenhum programa."
    assert _modo("jogo").abrir == []


def test_troca_e_o_que_nao_existe(modos):
    assert modos.falar("troca o discord por steam no modo jogo") == "Pronto, o modo jogo agora abre steam."
    assert modos.falar("tira o discord do modo jogo") == "O modo jogo não abria discord."
    modos.existe_app.return_value = False
    assert modos.falar("troca a steam por batata no modo jogo").startswith("Não encontrei batata")
    assert _modo("jogo").abrir == ["steam"]


def test_sites(modos):
    modos.falar("coloca o site do youtube no modo estudo")
    modos.falar("coloca o site moodle ponto usp ponto br no modo estudo")
    modos.existe_app.return_value = False
    modos.falar("abre o github no modo estudo")
    assert (_modo().abrir, _modo().sites) == (["claude"], ["youtube.com", "moodle.usp.br", "github.com"])
    assert "não encontrei" in modos.falar("coloca o site xyz no modo estudo").lower()
    modos.falar("tira o youtube do modo estudo")
    assert _modo().sites == ["moodle.usp.br", "github.com"]


@pytest.mark.parametrize("frase, minutos", [
    ("muda o timer do modo estudo para 30 minutos", 30), ("coloca um timer de uma hora e meia no modo estudo", 90),
    ("quando eu pedir o modo estudo liga um timer de 25 minutos", 25), ("aumenta o tempo do modo estudo para 2 horas", 120),
    ("quero que o modo estudo dure 40 minutos", 40),
])
def test_muda_o_timer(modos, frase, minutos):
    assert modos.falar(frase).startswith("Pronto, o timer do modo estudo agora é de")
    assert _modo().timer == timedelta(minutes=minutos)
    modos.criar.assert_not_called()


def test_tira_timer_e_musica(modos):
    assert modos.falar("tira o timer do modo estudo") == "Pronto, o modo estudo não liga mais o timer."
    assert modos.falar("tira a música do modo estudo") == "Pronto, o modo estudo não toca mais música."
    assert (_modo().timer, _modo().timer_invalido, _modo().playlist) == (None, "", "")
    assert modos.falar("aumenta o timer do modo jogo em 10 minutos").startswith("Diga o tempo total")


def test_muda_o_modo_ligado(modos):
    assert modos.falar("coloca o discord nesse modo").startswith("Nenhum modo está ligado.")
    modos.falar("modo estudo")
    modos.criar.reset_mock()
    assert modos.falar("coloca o discord nesse modo") == "Pronto, o modo estudo agora abre claude e discord."
    assert modos.falar("muda o timer desse modo para 20 minutos").endswith("Vale a partir da próxima vez que você ligar.")
    modos.criar.assert_not_called()


@pytest.mark.parametrize("frase", [
    "liga o modo estudo e abre o discord", "coloca o celular no modo avião", "modo estudo", "abre o modo estudo",
    "me lembra de colocar o discord no modo jogo às 8", "cancela o timer do modo estudo",
    "coloca o volume em 30 no modo estudo", "o que o modo estudo abre", "quais programas o modo estudo abre",
    "quando eu pedir o modo estudo abre o discord e toca a playlist mix amor",
    "manda mensagem para Ana dizendo coloca o discord no modo estudo",
])
def test_nao_muda_o_modo_sem_ser_pedido(modos, frase):
    modos.processar(frase)
    assert _modo() == modos_service.Modo(["estudo", "estudar", "estudos"], ["claude"], [], "curtidas",
                                         timedelta(minutes=50))
    assert _modo("jogo").abrir == ["discord"]


def test_ia_separa_varias_mudancas(ciclo, servicos):
    servicos.controlar_spotify.return_value = {"sucesso": True, "mensagem": "a playlist Mix Amor"}
    ciclo.pensar.return_value = {"acao": "mudar_modo", "resposta": "", "parametro":
                                 "coloca o discord no modo estudo; troca a playlist do modo estudo para mix amor; xyz"}
    ciclo.falar_comando("quando eu pedir o modo estudo abre o discord e toca a playlist mix amor")
    assert ciclo.executar.call_args.args[0]["resposta"] == (
        "Pronto, o modo estudo agora abre claude e discord. "
        "Pronto, o modo estudo agora toca a playlist Mix Amor. Não entendi esta parte: xyz.")


def test_guardar_tira_a_continuacao_do_valor_antigo(modos):
    _escrever("[foco]\nabrir = a,\n    b\ntimer = 5\n")
    modos_service.guardar(_modo("foco"), "abrir", "c")
    assert (_modo("foco").abrir, _modo("foco").timer) == (["c"], timedelta(minutes=5))


def test_continuacao_reconhece_a_mudanca():
    from core.continuacao import parece_pedido
    assert parece_pedido("e quero que você saiba que quando eu pedir o modo estudo quero que você abra o cloud")


@pytest.mark.parametrize("frase", ["quando eu pedir o modo estudo fecha o discord",
                                   "sempre que eu ligar o modo jogo aumenta o volume"])
def test_condicao_que_nao_sabe_guardar_nao_e_feita_agora(modos, frase):
    assert modos.processar(frase) is None
    assert not modos.acionados()


def test_muse_e_modos_nao_se_confundem(modos):
    from core.rapidos.muse import interpretar_muse
    for frase in ("coloca o discord no modo estudo", "coloca a música do mix amor no modo estudo",
                  "troca a música do modo estudo para mix amor", "usa essa playlist no modo estudo",
                  "quando eu pedir o modo estudo quero que você abra o cloud", "modo estudo", "sair do modo",
                  "muda o timer do modo estudo para 30 minutos", "quando eu pedir modo estudo toca música",
                  "tira a música do modo estudo"):
        assert interpretar_muse(frase) is None, frase
    for frase in ("pede pro muse me lembrar do modo estudo amanhã às 8", "coloca no muse um lembrete do modo estudo",
                  "fala pro muse abrir o discord no modo estudo", "muse, me lembra de usar o modo estudo"):
        modos.processar(frase)
        assert _modo().abrir == ["claude"], frase
        modos.abrir_app.assert_not_called()
        modos.criar.assert_not_called()


# ------------------------------------------------------------------
# Matérias, pastas e modos novos
# ------------------------------------------------------------------
@pytest.fixture
def pasta_c(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    pasta = casa / "Documentos" / "Estudos C"
    pasta.mkdir(parents=True)
    (casa / "Estudos de Cálculo").mkdir()
    (casa / "AppData" / "estudos de c").mkdir(parents=True)
    monkeypatch.setattr("services.pastas_service.Path.home", lambda: casa)
    return pasta


def test_materia_chega_ao_arquivo_que_ja_existia(modos):
    antigo = modos_service._MODELO.replace("playlist = curtidas", "playlist = https://open.spotify.com/playlist/x", 1)
    _escrever(antigo)
    modos_service.acrescentar_materias()
    resposta = modos.falar("modo estrutura de dados")
    assert resposta.startswith("Modo estrutura de dados ligado. Abri claude e vscode.")
    assert "Falta escolher a pasta." in resposta
    modos.controlar_spotify.assert_called_once_with("my_playlist", "https://open.spotify.com/playlist/x")
    assert modos.criar.call_args.args[0].duracao == timedelta(minutes=50)
    texto = modos_service.ARQUIVO.read_text(encoding="utf-8-sig")
    assert texto.startswith(antigo)
    modos_service.acrescentar_materias()
    assert modos_service.ARQUIVO.read_text(encoding="utf-8-sig") == texto
    # Quem apagar o modo não o recebe de volta
    _escrever(texto[:texto.index("[estrutura")])
    modos_service.acrescentar_materias()
    assert len(modos_service.carregar()) == 4


@pytest.mark.parametrize("frase", ["modo estudo de estrutura de dados", "modo estudar estrutura de dados",
                                   "liga o modo estrutura de dados por 30 minutos",
                                   "modo estudo de estrutura de dados por 30 minutos"])
def test_jeitos_de_ligar_a_materia(modos, frase):
    assert modos.falar(frase).startswith("Modo estrutura de dados ligado.")
    assert modos.criar.call_args.args[0].duracao == timedelta(minutes=30 if "30" in frase else 50)


@pytest.mark.parametrize("frase", [
    "a pasta do modo estrutura de dados é estudos de C", "usa a pasta estudos de c no modo estrutura de dados",
    "quando eu pedir o modo estrutura de dados abre o vscode na pasta de estudos de C",
    "muda a pasta do modo estudo de estrutura de dados para estudos c",
])
def test_escolhe_a_pasta_por_voz(modos, pasta_c, frase):
    assert modos.falar(frase) == ("Pronto, o modo estrutura de dados agora abre a pasta Estudos C no VS Code. "
                                  "Ela fica em Documentos.")
    assert modos.falar("modo estrutura de dados").startswith(
        "Modo estrutura de dados ligado. Abri vscode na pasta Estudos C e claude.")
    modos.abrir_no_vscode.assert_called_once_with(str(pasta_c))
    modos.abrir_app.assert_called_once_with("claude")


def test_pasta_que_nao_da(modos, pasta_c):
    assert modos.falar("a pasta do modo estrutura de dados é batata").startswith("Não encontrei a pasta batata")
    assert _modo("estrutura de dados").pasta == "?"
    modos_service.guardar(_modo("estrutura de dados"), "pasta", r"C:\nao\existe")
    assert "Não encontrei a pasta" in modos.falar("modo estrutura de dados")
    assert modos.abrir_app.mock_calls == [call("claude"), call("vscode")]
    # Sem o VS Code no modo, a pasta abre no Explorador
    modos.falar("a pasta do modo jogo é estudos de c")
    modos.falar("modo jogo")
    modos.abrir_pasta.assert_called_once_with(str(pasta_c))


def test_cria_materia_igual_ao_estudo(modos):
    assert modos.falar("cria o modo estudo de inglês").startswith(
        "Criei o modo inglês. Por enquanto, ele faz o mesmo que o modo estudo.")
    _tudo = lambda m: (m.abrir, m.sites, m.playlist, m.timer)
    assert _tudo(_modo("inglês")) == _tudo(_modo())
    modos.falar("coloca o site youtube no modo inglês")
    assert (_modo("inglês").sites, _modo().sites) == (["youtube.com"], [])
    modos.falar("muda o timer do modo estudo de inglês para 20 minutos")
    modos_service.guardar(_modo(), "playlist", "nova")
    assert (_modo("inglês").timer, _modo().timer) == (timedelta(minutes=20), timedelta(minutes=50))
    assert _modo("inglês").playlist == "nova"
    assert modos.falar("modo estudo de ingles").startswith("Modo inglês ligado.")
    assert modos.falar("cria um modo inglês").startswith("Você já tem o modo inglês.")


def test_cria_ja_dizendo_o_que_abre(modos):
    modos.existe_app.side_effect = lambda nome: nome != "youtube"
    assert modos.falar("cria um modo cálculo que abre o youtube") == (
        "Criei o modo cálculo. Por enquanto, ele faz o mesmo que o modo estudo. "
        "Pronto, o modo cálculo agora abre claude e youtube.com.")
    assert modos.falar("cria um modo treino") == (
        "Criei o modo treino, ainda vazio. Para mudar, diga, por exemplo, coloca o site youtube no modo treino.")


@pytest.mark.parametrize("frase", ["modo estudo de inglês", "coloca o discord no modo estudo de inglês",
                                   "troca a música do modo estudo de inglês para mix amor"])
def test_materia_que_nao_existe_nao_mexe_no_estudo(modos, frase):
    assert "Não tenho o modo estudo de ingl" in modos.falar(frase)
    assert (_modo().abrir, _modo().playlist) == (["claude"], "curtidas")
    modos.abrir_app.assert_not_called()


def test_como_em_circulo_nao_trava(modos):
    _escrever("[a]\ncomo = b\n[b]\ncomo = a\n[c]\ncomo = x\n")
    assert [m.abrir for m in modos_service.carregar()] == [[], [], []]


def test_vscode_com_pasta(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(APPS={}))
    monkeypatch.delitem(sys.modules, "services.app_finder", raising=False)
    finder = importlib.import_module("services.app_finder")
    abertos = []
    monkeypatch.setattr(finder.subprocess, "Popen", abertos.append)
    monkeypatch.setattr(finder.shutil, "which", lambda nome: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert not finder.abrir_no_vscode("x")
    programa = tmp_path / "Programs" / "Microsoft VS Code" / "Code.exe"
    programa.parent.mkdir(parents=True)
    programa.touch()
    assert finder.abrir_no_vscode("x")
    assert abertos == [[str(programa), "x"]]
    sys.modules.pop("services.app_finder")
