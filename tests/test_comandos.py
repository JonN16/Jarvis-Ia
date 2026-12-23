"""Cada frase falada deve acionar o serviço certo, e somente ele."""

import pytest


# ── Abrir aplicativos ────────────────────────────────────────────────

@pytest.mark.parametrize("frase, app, resposta", [
    ("abrir discord", "discord", "Abrindo Discord"),
    ("abre o chrome", "chrome", "Abrindo Chrome"),
    ("abrir navegador", "chrome", "Abrindo Chrome"),
    ("abrir vscode", "vscode", "Abrindo Visual Studio Code"),
    ("abrir visual studio", "vscode", "Abrindo Visual Studio Code"),
    ("abrir calculadora", "calculator", "Abrindo Calculadora"),
    ("abrir bloco de notas", "notepad", "Abrindo Notepad"),
    ("abrir explorador de arquivos", "explorer", "Abrindo Explorador de Arquivos"),
    ("abrir paint", "paint", "Abrindo Paint"),
    ("abrir spotify", "spotify", "Abrindo Spotify"),
    ("abrir obsidian", "obsidian", "Abrindo Obsidian"),
    ("jarvis abrir chrome", "chrome", "Abrindo Chrome"),
    ("ABRIR DISCORD", "discord", "Abrindo Discord"),
])
def test_abrir_app(servicos, frase, app, resposta):
    resultado = servicos.processar(frase)

    servicos.abrir_app.assert_called_once_with(app)
    assert servicos.acionados() == {"abrir_app"}
    assert resultado == {"acao": "falar", "parametro": "", "resposta": resposta}


# ── Spotify e mídia ──────────────────────────────────────────────────

@pytest.mark.parametrize("frase, chamada", [
    ("pausar spotify", ("pause", None)),
    ("retomar spotify", ("resume", None)),
    ("próxima música no spotify", ("next", None)),
    ("música anterior no spotify", ("previous", None)),
    ("volume do spotify em 40", ("volume", "40")),
    ("adicionar na fila do spotify a música metallica", ("queue", "metallica")),
    ("o que está tocando no spotify", ("current", None)),
    ("tocar minhas curtidas no spotify", ("liked",)),
    ("tocar playlist treino no spotify", ("playlist", "treino")),
    ("tocar playlist no spotify", ("playlist", None)),
])
def test_controlar_spotify(servicos, frase, chamada):
    resultado = servicos.processar(frase)

    servicos.controlar_spotify.assert_called_once_with(*chamada)
    assert servicos.acionados() == {"controlar_spotify"}
    assert resultado["resposta"] == "resposta de controlar_spotify"


@pytest.mark.parametrize("frase", [
    "tocar metallica no spotify",
    "tocar música no spotify metallica",
])
def test_tocar_musica_no_spotify(servicos, frase):
    resultado = servicos.processar(frase)

    servicos.buscar_musica.assert_called_once_with("metallica")
    assert servicos.acionados() == {"buscar_musica"}
    assert resultado["resposta"] == "resposta de buscar_musica"


@pytest.mark.parametrize("frase, tecla", [
    ("pausar música", "playpause"),
    ("dar play", "playpause"),
    ("próxima música", "nexttrack"),
    ("música anterior", "prevtrack"),
])
def test_teclas_de_midia_sem_citar_spotify(servicos, frase, tecla):
    servicos.processar(frase)

    servicos.pyautogui.press.assert_called_once_with(tecla)
    assert servicos.acionados() == {"pyautogui"}


# ── Volume ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("frase, chamada", [
    ("aumentar volume", ("volume_aumentar", None)),
    ("aumentar volume 15", ("volume_aumentar", "15")),
    ("diminuir volume", ("volume_diminuir", None)),
    ("diminuir volume 15", ("volume_diminuir", "15")),
    ("abaixar volume", ("volume_diminuir", None)),
    ("volume 30", ("volume_definir", "30")),
    ("colocar volume em 50", ("volume_definir", "50")),
    # "para 80%" define o nível, não soma 80
    ("aumentar o volume para 80%", ("volume_definir", "80")),
    ("mutar volume", ("volume_mutar",)),
    ("qual o volume", ("volume_obter",)),
    ("volume", ("volume_obter",)),
])
def test_volume(servicos, frase, chamada):
    resultado = servicos.processar(frase)

    servicos.controlar_sistema.assert_called_once_with(*chamada)
    assert servicos.acionados() == {"controlar_sistema"}
    assert resultado["resposta"] == "resposta de controlar_sistema"


# ── Outros comandos de sistema ───────────────────────────────────────

@pytest.mark.parametrize("frase, chamada", [
    ("brilho 50", ("brilho_definir", "50")),
    ("aumentar brilho", ("brilho_aumentar", None)),
    ("tire um print", ("screenshot",)),
    ("que horas são", ("hora_data",)),
    ("desligar o computador", ("desligar", 10)),
    ("desligar o computador em 30", ("desligar", "30")),
    ("desligar o computador em 30 minutos", ("desligar", "1800")),
    ("desligar o computador em 45 segundos", ("desligar", "45")),
    ("reiniciar o computador", ("reiniciar",)),
    ("cancelar desligamento", ("cancelar_desligamento",)),
    ("suspender", ("suspender",)),
    ("bloquear tela", ("bloquear",)),
])
def test_sistema(servicos, frase, chamada):
    servicos.processar(frase)

    servicos.controlar_sistema.assert_called_once_with(*chamada)
    assert servicos.acionados() == {"controlar_sistema"}


@pytest.mark.parametrize("frase", ["encerrar", "desligar"])
def test_encerrar_o_jarvis_nao_desliga_o_computador(servicos, frase):
    assert servicos.processar(frase)["acao"] == "encerrar"
    assert servicos.acionados() == set()


# ── Janelas ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("frase, chamada", [
    ("minimizar excel", ("minimizar", "excel")),
    ("maximizar excel", ("maximizar", "excel")),
    ("fechar janela", ("fechar", None)),
    ("fechar a janela", ("fechar", None)),
    ("alternar janela", ("alternar",)),
    ("mostrar área de trabalho", ("minimizar_tudo",)),
    ("quais janelas estão abertas", ("listar",)),
    ("forçar encerrar excel", ("encerrar", "excel")),
    ("abrir configurações", ("configuracoes",)),
    ("gerenciador de tarefas", ("gerenciador_tarefas",)),
])
def test_janelas(servicos, frase, chamada):
    resultado = servicos.processar(frase)

    servicos.controlar_janela.assert_called_once_with(*chamada)
    assert servicos.acionados() == {"controlar_janela"}
    assert resultado["resposta"] == "resposta de controlar_janela"


@pytest.mark.parametrize("frase, processo", [
    ("fechar chrome", "chrome"),
    ("fechar spotify", "spotify"),
    ("fechar ópera", "opera"),
    ("encerrar o chrome", "chrome"),
    ("fechar whatsapp", "whatsapp"),
    ("fechar word", "winword"),
])
def test_fechar_app_encerra_o_processo(servicos, frase, processo):
    resultado = servicos.processar(frase)

    servicos.encerrar_processo_janela.assert_called_once_with(processo)
    assert servicos.acionados() == {"encerrar_processo_janela"}
    assert resultado["resposta"] == "processo encerrado"


# ── WhatsApp ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("frase, contato, mensagem", [
    ("manda mensagem pro João dizendo que chego em 10 minutos",
     "João", "chego em 10 minutos"),
    ("mande uma mensagem para minha mãe dizendo oi", "Mãe", "oi"),
    ("fala pra Pedro que vou chegar tarde", "Pedro", "vou chegar tarde"),
])
def test_enviar_mensagem(servicos, frase, contato, mensagem):
    resultado = servicos.processar(frase)

    servicos.controlar_whatsapp.assert_called_once_with(
        "enviar", contato=contato, mensagem=mensagem)
    assert servicos.acionados() == {"controlar_whatsapp"}
    assert resultado["resposta"] == "resposta de controlar_whatsapp"


def test_mensagem_sem_texto_aguarda_sem_abrir_o_whatsapp(servicos):
    resultado = servicos.processar("manda mensagem para Ana")

    servicos.controlar_whatsapp.assert_not_called()
    assert resultado["acao"] == "aguardar"
    assert resultado["tipo"] == "whatsapp_mensagem"
    assert resultado["contato"] == "Ana"


def test_mensagem_sem_contato_pergunta_para_quem(servicos):
    resultado = servicos.processar("manda mensagem")

    assert resultado["resposta"] == "Para quem você quer mandar mensagem?"
    assert servicos.acionados() == set()


def test_abrir_whatsapp(servicos):
    servicos.processar("abre o whatsapp")

    servicos.controlar_whatsapp.assert_called_once_with("abrir")
    assert servicos.acionados() == {"controlar_whatsapp"}


@pytest.mark.parametrize("mensagem", [
    "vou dormir",
    "vou abrir o discord",
    "o volume está alto",
    "a reunião é amanhã",
])
def test_texto_da_mensagem_nao_dispara_outro_comando(servicos, mensagem):
    servicos.processar(f"manda mensagem pro joão dizendo que {mensagem}")

    assert servicos.acionados() == {"controlar_whatsapp"}


# ── Obsidian: notas e memória ────────────────────────────────────────

def test_criar_nota_e_abrir_o_obsidian(servicos):
    resultado = servicos.processar("obsidian criar nota compras")

    servicos.criar_nota.assert_called_once_with("Compras")
    servicos.abrir_app.assert_called_once_with("obsidian")
    assert resultado["resposta"] == "Nota 'Compras' criada!"


def test_falha_ao_criar_nota_e_informada(servicos):
    servicos.criar_nota.return_value = (False, "a nota já existe")

    resultado = servicos.processar("obsidian criar nota compras")

    assert resultado["resposta"] == "a nota já existe"
    servicos.abrir_app.assert_not_called()


@pytest.mark.parametrize("notas, resposta", [
    ([], "Nenhuma nota encontrada sobre 'receitas'"),
    ([{"titulo": "Bolo"}, {"titulo": "Pão"}],
     "Encontradas 2 nota(s) sobre 'receitas'"),
])
def test_buscar_notas(servicos, notas, resposta):
    servicos.buscar_notas.return_value = notas

    resultado = servicos.processar("obsidian buscar receitas")

    servicos.buscar_notas.assert_called_once_with("receitas")
    assert servicos.acionados() == {"buscar_notas"}
    assert resultado["resposta"] == resposta


@pytest.mark.parametrize("frase, categoria, conteudo", [
    ("lembre-se que eu gosto de pizza", "preferencia", "eu gosto de pizza"),
    ("anota que a senha do wifi é 1234", "geral", "a senha do wifi é 1234"),
    ("lembre que trabalho na Google", "trabalho", "trabalho na Google"),
    ("não esqueça que moro em São Paulo", "moradia", "moro em São Paulo"),
])
def test_salvar_na_memoria(servicos, frase, categoria, conteudo):
    resultado = servicos.processar(frase)

    servicos.aprender_informacao.assert_called_once_with(categoria, conteudo)
    assert servicos.acionados() == {"aprender_informacao"}
    assert resultado["resposta"] == f"Anotado. Vou lembrar que {conteudo}."


def test_frase_afirmativa_vira_fato(servicos):
    servicos.processar("meu cachorro chama Rex")

    servicos.aprender_informacao.assert_called_once_with(
        "fatos", "meu cachorro é rex")


def test_salvar_nome_do_usuario(servicos):
    servicos.processar("me chamo João")

    servicos.salvar_preferencia.assert_called_once_with("usuario", "nome", "João")


def test_consultar_o_que_foi_aprendido(servicos):
    servicos.buscar_aprendizado.return_value = ["python é uma linguagem"]

    resultado = servicos.processar("o que você sabe sobre python")

    servicos.buscar_aprendizado.assert_called_once_with(termo="python")
    assert resultado["resposta"] == "Sei que: python é uma linguagem"


# ── Sites e pesquisa ─────────────────────────────────────────────────

@pytest.mark.parametrize("frase, url", [
    ("abrir site github", "https://github.com"),
    ("pesquisar no google gatos", "https://www.google.com/search?q=gatos"),
])
def test_abrir_no_navegador(servicos, frase, url):
    servicos.processar(frase)

    servicos.webbrowser.open.assert_called_once_with(url)
    assert servicos.acionados() == {"webbrowser"}


# ── Falhas antigas, já corrigidas ────────────────────────────────────

@pytest.mark.parametrize("app", ["chrome", "spotify", "discord"])
def test_minimizar_app_conhecido_nao_abre_o_app(servicos, app):
    servicos.processar(f"minimizar {app}")

    servicos.abrir_app.assert_not_called()
    servicos.controlar_janela.assert_called_once_with("minimizar", app)


def test_minimizar_tudo(servicos):
    servicos.processar("minimizar tudo")

    servicos.controlar_janela.assert_called_once_with("minimizar_tudo")


@pytest.mark.parametrize("acao", ["minimizar", "maximizar", "restaurar"])
def test_operar_a_janela_ativa(servicos, acao):
    servicos.processar(f"{acao} janela")

    servicos.controlar_janela.assert_called_once_with(acao, None)


def test_fechar_bloco_de_notas(servicos):
    servicos.processar("fechar bloco de notas")

    servicos.encerrar_processo_janela.assert_called_once_with("notepad")


def test_aumentar_volume_em_certa_quantidade(servicos):
    servicos.processar("aumentar volume em 20")

    servicos.controlar_sistema.assert_called_once_with("volume_aumentar", "20")


def test_titulo_da_nota_sem_preposicao(servicos):
    servicos.processar("criar nota compras no obsidian")

    servicos.criar_nota.assert_called_once_with("Compras")


def test_termo_da_busca_sem_preposicao(servicos):
    servicos.processar("buscar receitas no obsidian")

    servicos.buscar_notas.assert_called_once_with("receitas")


def test_meu_nome_e(servicos):
    servicos.processar("meu nome é joão")

    servicos.salvar_preferencia.assert_called_once_with("usuario", "nome", "João")


@pytest.mark.parametrize("frase, chamada", [
    ("minimiza o chrome", ("minimizar", "chrome")),
    ("jarvis, maximiza a janela do discord por favor", ("maximizar", "discord")),
    ("minimiza todas as janelas", ("minimizar_tudo",)),
])
def test_tamanho_da_janela(servicos, frase, chamada):
    servicos.processar(frase)

    servicos.controlar_janela.assert_called_once_with(*chamada)
    assert servicos.acionados() == {"controlar_janela"}


@pytest.mark.parametrize("fala", [
    "não não é isso que eu quero e só para avisar você tá você terminou de falar e eu tenho literalmente meio segundo",
    "não é isso", "isso é ruim", "essa música é chata", "mas não é essa que eu pedi", "o que eu quero é outra playlist",
    "você tá errado é outra coisa",
])
def test_reclamacao_nao_vira_fato(servicos, fala):
    servicos.processar(fala)
    servicos.aprender_informacao.assert_not_called()


@pytest.mark.parametrize("fala, fato", [
    ("ana é minha irmã", "ana é minha irmã"), ("meu cachorro é o rex", "meu cachorro é o rex"),
    ("o aniversário da minha mãe é dia 10 de maio", "aniversário da minha mãe é dia 10 de maio"),
])
def test_afirmacao_vira_fato(servicos, fala, fato):
    servicos.processar(fala)
    servicos.aprender_informacao.assert_called_once_with("fatos", fato)
