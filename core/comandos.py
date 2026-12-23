"""
O que o Jarvis sabe fazer, para a IA explicar sem inventar nem esquecer nada,
e a leitura dos pedidos de abrir aplicativos.
"""

import re

# (o que faz, frases que funcionam). tests/test_abrir_apps.py confere se
# processar_comando reconhece cada frase: ao criar um comando, inclua-o aqui.
COMANDOS = [
    ("abrir aplicativos do computador", ["abrir discord", "abrir calculadora"]),
    ("fechar aplicativos", ["fechar discord", "fechar navegador"]),
    ("mandar mensagem no WhatsApp e abrir o WhatsApp",
     ["manda mensagem para Ana dizendo que já cheguei", "abrir whatsapp"]),
    ("passar pedidos ao Muse, o agente da Meta, pelo WhatsApp; a resposta dele chega lá",
     ["pede pro Muse me lembrar da prova dia 15", "pergunta pro Muse o que eu tenho amanhã"]),
    ("abrir uma conversa do WhatsApp", ["abre a conversa do Muse", "abre a conversa da Ana"]),
    ("tocar e controlar música no Spotify, com a conta Premium conectada",
     ["tocar Legião Urbana", "tocar playlist treino", "colocar música no spotify", "pausar spotify",
      "próxima no spotify", "o que está tocando no spotify", "adicionar na fila do spotify a música Numb",
      "volume do spotify em 40", "tocar minhas curtidas no spotify"]),
    ("controlar a música que está tocando", ["pausar música", "próxima música"]),
    ("abrir sites e pesquisar no Google", ["abrir site youtube", "pesquisar no google receita de bolo"]),
    ("ajustar o volume e o brilho", ["aumentar volume", "volume para 50", "diminuir brilho"]),
    ("tirar print da tela", ["tirar print da tela"]),
    ("dizer a hora, a data e o estado do computador", ["que horas são", "status do sistema"]),
    ("avisar na hora marcada, enquanto o Jarvis estiver aberto: lembretes, alarmes e timers",
     ["me lembra de beber água daqui a 20 minutos", "me lembra de pagar a conta amanhã às 9",
      "me lembra de tomar remédio todo dia às 8 da noite", "me acorda às 7", "timer de 5 minutos",
      "reinicia o timer", "quais são meus lembretes", "cancelar o timer"]),
    ("ligar um modo, que abre programas e sites, põe uma playlist e liga um timer; cada modo é editável",
     ["modo estudo", "modo estudo por 30 minutos", "sair do modo estudo", "quais são meus modos",
      "editar os modos"]),
    ("trocar a playlist de um modo e guardar a escolha; com o modo ligado, também \"coloca a playlist X em vez dessas\"",
     ["troca a música do modo estudo para mix amor", "coloca a playlist mix amor no modo estudo",
      "usa essa playlist no modo estudo"]),
    ("mudar o que um modo abre e o timer dele, e guardar a mudança",
     ["quando eu pedir o modo estudo abre o discord", "coloca o discord no modo estudo",
      "tira o discord do modo jogo", "muda o timer do modo estudo para 30 minutos",
      "tira o timer do modo estudo"]),
    ("criar um modo; os de matérias começam iguais ao modo estudo. Um modo também pode abrir uma pasta",
     ["cria o modo estudo de inglês", "cria um modo cálculo que abre o youtube"]),
    ("dizer a previsão do tempo", ["previsão do tempo", "vai chover amanhã em Campinas"]),
    ("contar as notícias", ["notícias", "notícias de tecnologia"]),
    ("dar um resumo do dia com hora, tempo, lembretes e notícias", ["bom dia", "resumo do dia"]),
    ("organizar janelas",
     ["minimizar steam", "maximizar steam", "alternar janela", "quais apps estão abertos"]),
    ("abrir as configurações e o gerenciador de tarefas do Windows",
     ["abrir configurações", "gerenciador de tarefas"]),
    ("bloquear, suspender, reiniciar ou desligar o computador",
     ["bloquear tela", "suspender", "reiniciar o computador", "desligar o computador"]),
    ("guardar informações e lembrar delas",
     ["lembre que meu aniversário é em maio", "o que você sabe sobre mim"]),
    ("criar e buscar notas no Obsidian",
     ["obsidian criar nota compras", "obsidian buscar receitas"]),
    ("lembrar do último comando e fazer de novo",
     ["você não fez o último comando que eu pedi", "tenta de novo", "qual foi o último comando"]),
    ("voltar a uma música ou playlist pedida antes e corrigir um pedido que saiu errado",
     ["volta para a música que eu pedi", "volta para a playlist anterior", "não foi essa música que eu pedi",
      "não foi isso que eu pedi", "quais músicas eu pedi"]),
    ("ler o JúpiterWeb da USP e responder sobre aulas, notas e créditos",
     ["atualizar o Júpiter", "quais minhas aulas amanhã", "saiu nota nova", "quais minhas notas",
      "quantos créditos faltam para formar"]),
    ("encerrar o Jarvis", ["encerrar"]),
]


def descrever_comandos() -> str:
    return "\n".join(
        f"- {o_que_faz}: " + ", ".join(f'"{frase}"' for frase in frases)
        for o_que_faz, frases in COMANDOS
    )


# "iniciar" e "executar" só contam com "aplicativo" ou parecido, porque também
# aparecem em frases como "iniciar uma conversa"
_TIPO = r"(?:aplicativo|aplicação|app|programa|jogo)"
_PEDIDO_ABRIR = re.compile(
    r"(?:jarvis )?(?:por favor )?(?:(?:você )?(?:pode|consegue) |quero )?"
    rf"(?:(?:abrir|abre|abra)(?: (?:o|a|os|as))?(?: {_TIPO}(?: (?:do|da|de))?)?"
    rf"|(?:iniciar|inicia|inicie|executar|executa|execute)(?: o)? {_TIPO}(?: (?:do|da|de))?)"
    r" (?P<nome>.+?)"
    r"(?: (?:por favor|(?:para|pra) mim|agora))*"
)
_NAO_SAO_APPS = {"site", "página", "pasta", "arquivo", "nota", "aba", "janela"}


# O reconhecimento de voz em português escreve "Claude" como "cloud"
_NOMES_CORRETOS = {
    "cloud": "Claude", "claude": "Claude",
    "cloud code": "Claude Code", "claude code": "Claude Code",
}


def corrigir_nome_app(nome: str) -> str:
    return _NOMES_CORRETOS.get(" ".join(nome.lower().split()), nome)


def extrair_app(comando: str) -> str | None:
    """Nome do app quando a frase inteira é um pedido para abrir algo"""
    texto = " ".join(re.sub(r"[.,!?]", " ", comando.lower()).split())
    pedido = _PEDIDO_ABRIR.fullmatch(texto)
    if not pedido:
        return None
    palavras = pedido["nome"].split()
    # Frases longas costumam pedir mais do que abrir um app
    if len(palavras) > 5 or _NAO_SAO_APPS & set(palavras):
        return None
    return corrigir_nome_app(pedido["nome"])


def avisar_nao_encontrado(nome: str) -> str:
    return f"Não consegui abrir {nome}. Não encontrei esse aplicativo no computador."
