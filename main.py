import re
import sys
from collections import deque
import threading
import signal
import keyboard
from core.listener import calibrar, ouvir, reset_microphone
from core.actions import executar
from core.brain import processar_comando
from core.rapidos.agenda import tratar_lembrete
from core.rapidos.memoria import obter_contexto_obsidian
from core.rapidos.whatsapp import (
    confirmar_conversa_whatsapp, enviar_whatsapp, extrair_contato_e_mensagem, remover_texto_mensagem,
    responder_contato_whatsapp
)
from core.informacoes import interpretar_tempo, limpar_cidade
from core.lembretes import completar_hora, interpretar_lembrete
from core.promessas import desmentir
from core.ultimo_comando import (
    DEPENDEM_DO_ANTERIOR, SOBRE_ANTERIORES, Registro, achar_tocado, descrever, e_arriscado,
    eh_sim, interpretar, listar, playlist_nova, tipo_citado
)
from core.comandos import avisar_nao_encontrado, extrair_app
from services.gemini_service import (
    pensar, verificar_gemini, adicionar_ao_historico, corrigir_ultima_resposta, limpar_historico
)
from core.voice import falar, parar
from core.memory import adicionar_historico as salvar_historico_disco
from services.jupiter_service import responder as responder_jupiter
from services.obsidian_service import buscar_aprendizado
from services.lembretes_service import Vigia
from services.tempo_service import prever
from core.ativacao import Ativador, Estado
from core.instancia import ser_o_unico
from config import WAKE_WORD, ENVIAR_DADOS_PESSOAIS


# ------------------------------------------------------------------
# Estado pendente — guarda contexto entre dois comandos de voz
# Ex: "manda mensagem pra mãe" → aguarda a mensagem na próxima fala
# ------------------------------------------------------------------
_estado_pendente: dict | None = None

# Últimos pedidos, para o Jarvis saber o que fez, refazer e voltar a um deles
_registros: deque[Registro] = deque(maxlen=50)

# Sinalizado pelo ícone perto do relógio, pela janela ou pelo comando de voz "encerrar"
_encerrar = threading.Event()

# Sinalizado pelo ícone, ou quando tentam abrir o Jarvis de novo; a janela aparece
_mostrar = threading.Event()


# Só cancela quando a fala inteira é um cancelamento. "vou para casa" e
# "cancela o jantar" são mensagens, não cancelamentos.
_RE_CANCELAMENTO = re.compile(
    r"(?:(?:jarvis|ok|não|nao|pode|quero|melhor|por favor) )*"
    r"(?:"
    r"(?:cancela|cancele|cancelar|esquece|esqueça|esquecer|para|pare|parar)"
    r"(?: (?:isso|essa|tudo|(?:(?:a|essa) )?mensagem|(?:(?:o|esse) )?envio))?"
    r"|deixa (?:(?:pra|para) l[áa]|quieto)|desisto|desisti"
    r"|(?:não|nao)(?: quero)?(?: mais)? (?:envia|envie|enviar|manda|mande|mandar)"
    r"(?: mais)?(?: (?:nada|isso|(?:(?:a|essa) )?mensagem))?"
    r"|(?:não|nao)(?: quero mais)?"
    r")"
    r"(?: (?:jarvis|por favor|aí|ai))*"
)


# "É ela mesmo", "sim, é essa": respostas à pergunta sobre a conversa achada
_RE_E_ESSA = re.compile(
    r"(?:sim,? )?(?:é|isso|essa|esse|ela|ele)"
    r"(?: (?:é|sim|isso|essa|esse|ela|ele|mesmo|mesma|aí|a|pessoa|certa|pode|enviar|mandar))*")


def _eh_cancelamento(fala: str) -> bool:
    limpa = " ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())
    return _RE_CANCELAMENTO.fullmatch(limpa) is not None


# Dito logo depois de interromper o Jarvis, só quer dizer "fique quieto"
_RE_SILENCIO = re.compile(
    r"(?:(?:jarvis|ok|pode|já|ja|por favor) )*"
    r"(?:(?:para|pare|parar)(?: (?:de falar|com isso))?|chega|sil[êe]ncio|quieto"
    r"|(?:fica|fique) (?:quieto|calado)|(?:cala|cale) a boca|t[áa] bom|nada)"
    r"(?: (?:jarvis|por favor|aí|ai))*"
)


def _pediu_silencio(fala: str) -> bool:
    limpa = " ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())
    return _RE_SILENCIO.fullmatch(limpa) is not None


def _limpar_estado():
    global _estado_pendente
    _estado_pendente = None


def _resolver_estado_pendente(comando: str) -> dict | None:
    """
    Se há um estado pendente, resolve com o novo comando.
    Retorna resultado pronto ou None se não há estado.
    """
    global _estado_pendente
    if not _estado_pendente:
        return None

    tipo = _estado_pendente.get("tipo")

    # Uma reclamação sobre o último comando não é um contato nem uma mensagem.
    # Numa mensagem, só quando cita o comando: "tenta de novo" pode ser o texto dela
    if tipo != "refazer" and interpretar(comando) in SOBRE_ANTERIORES and (
            tipo == "whatsapp_contato" or "comando" in comando.lower()):
        _limpar_estado()
        return None

    # ── Aguardando o "sim" para refazer ───────────────────────────
    if tipo == "refazer":
        _limpar_estado()
        if eh_sim(comando) or interpretar(comando) == "refazer":
            return _refazer_agora()
        if _eh_cancelamento(comando):
            return {"acao": "falar", "parametro": "", "resposta": "Ok, não vou refazer.",
                    "manter_registro": True}
        return None  # é outro pedido

    # ── Lembrete, alarme ou timer: aguardando a hora ──────────────
    if tipo == "lembrete_hora":
        pedido = _estado_pendente["mensagem"]
        _limpar_estado()
        if _eh_cancelamento(comando):
            return {"acao": "falar", "parametro": "", "resposta": "Ok, não marquei nada."}
        completo = completar_hora(pedido, comando)
        return tratar_lembrete(completo, pedido) if completo else None  # None: é outro pedido

    # ── Previsão do tempo: aguardando a cidade ────────────────────
    if tipo == "tempo_cidade":
        pedido = _estado_pendente["mensagem"]
        _limpar_estado()
        if _eh_cancelamento(comando):
            return {"acao": "falar", "parametro": "", "resposta": "Ok."}
        cidade = limpar_cidade(comando)
        if not cidade or len(cidade.split()) > 5:
            return None  # é outro pedido
        _, dia = interpretar_tempo(pedido)
        return {"acao": "falar", "parametro": "",
                "resposta": prever(cidade, dia, guardar=True)}

    # ── WhatsApp: a conversa achada é a certa? ────────────────────
    if tipo == "whatsapp_confirmar":
        estado = _estado_pendente
        _limpar_estado()
        if eh_sim(comando) or _RE_E_ESSA.fullmatch(comando.lower().strip(" .,!")):
            return confirmar_conversa_whatsapp(estado["contato"], estado["conversa"], estado["mensagem"])
        if _eh_cancelamento(comando):
            return {"acao": "falar", "parametro": "", "resposta": "Ok, não enviei a mensagem."}
        return None  # é outro pedido

    # ── WhatsApp: aguardando contato ──────────────────────────────
    if tipo == "whatsapp_contato":
        mensagem = _estado_pendente.get("mensagem")
        _limpar_estado()

        if _eh_cancelamento(comando):
            return {"acao": "falar", "parametro": "", "resposta": "Ok, mensagem cancelada."}
        return responder_contato_whatsapp(comando, mensagem)

    # ── WhatsApp: aguardando mensagem ─────────────────────────────
    if tipo == "whatsapp_mensagem":
        contato = _estado_pendente.get("contato", "")
        _limpar_estado()

        if _eh_cancelamento(comando):
            return {"acao": "falar", "parametro": "", "resposta": "Ok, mensagem cancelada."}

        # O comando inteiro é a mensagem
        return enviar_whatsapp(contato, comando)

    _limpar_estado()
    return None


# Janela aberta por main(); None quando o ciclo roda sem ela
_janela = None


# Criado por main(); None quando o ciclo roda sem ele
_ativador = None


def _avisar(texto):
    """Fala algo que terminou em segundo plano, sem atropelar um comando"""
    if _ativador:
        _ativador.esperar_livre()
    falar(texto)


def _mostrar_status(texto, estado):
    print(f"[Status] {texto}")
    if _janela:
        _janela.atualizar_status(texto, estado)


def _lembrar_comando(comando, resultado):
    """Põe um comando rápido na conversa com a IA, se o usuário permitir"""
    # Notas e aulas nunca vão para a IA, mesmo com a permissão
    if ENVIAR_DADOS_PESSOAIS and not resultado.get("privado"):
        adicionar_ao_historico("user", comando)
        adicionar_ao_historico("assistant", resultado.get("resposta", ""))


def _ultimo() -> Registro | None:
    return _registros[-1] if _registros else None


def _registrar(resultado):
    """Anota o que aconteceu com o último pedido"""
    ultimo = _ultimo()
    if ultimo and not resultado.get("manter_registro"):
        ultimo.resposta = resultado.get("resposta", "")
        ultimo.envio = resultado.get("envio") or ultimo.envio
        ultimo.musica = resultado.get("musica") or ultimo.musica
        ultimo.playlist = resultado.get("playlist") or ultimo.playlist


def _aguardar_proxima_fala(comando, resultado):
    """Guarda o que falta saber (ex: contato ou mensagem do WhatsApp) e pergunta"""
    global _estado_pendente
    _estado_pendente = {
        "tipo":     resultado.get("tipo"),
        "contato":  resultado.get("contato", ""),
        "mensagem": resultado.get("mensagem"),
        "conversa": resultado.get("conversa"),
    }
    _registrar(resultado)
    _lembrar_comando(comando, resultado)
    executar({"acao": "falar", "parametro": "", "resposta": resultado.get("resposta", "")})
    print(f"[Aguardando] Estado: {_estado_pendente}")


def _so_falar(resposta):
    """Resposta sobre um pedido anterior, que não muda o que foi anotado dele"""
    return {"acao": "falar", "parametro": "", "resposta": resposta, "manter_registro": True}


def _tratar_anteriores(acao, fala):
    """Responde a uma fala sobre pedidos anteriores"""
    ultimo = _ultimo()
    if acao == "ultimos_comandos":
        return _so_falar(listar(_registros))
    if acao == "musicas_pedidas":
        return _so_falar(listar(_registros, tipo_citado(fala)))
    if acao == "musica_pedida":
        return _voltar_a_tocar(fala)
    if ultimo is None or acao == "ultimo_comando":
        return _so_falar(descrever(ultimo))
    if acao == "refazer":
        return _refazer()

    # Saiu errado: fazer a mesma coisa de novo daria no mesmo erro
    if ultimo.retomada or (acao == "musica_errada" and not (ultimo.musica or ultimo.playlist)):
        return _voltar_a_tocar(fala)
    dica = ("Diga o nome da música junto com o do artista." if ultimo.musica
            else "Diga o nome completo da playlist." if ultimo.playlist
            else "Diga de novo com outras palavras.")
    return _so_falar(f"Desculpe. {descrever(ultimo)} {dica}")


def _voltar_a_tocar(fala):
    """Toca de novo uma música ou playlist que o usuário já pediu"""
    nova = playlist_nova(_registros, fala)
    if nova:
        _registros.append(Registro(f"tocar playlist {nova}"))
        return _refazer_agora(anunciar=False)
    pedido = achar_tocado(_registros, fala)
    if pedido is None:
        o_que = "playlist" if tipo_citado(fala) == "playlist" else "música"
        return _so_falar(f"Não me lembro de outra {o_que} que você pediu. Diga o nome dela.")
    _registros.append(Registro(pedido.comando, musica=pedido.musica, playlist=pedido.playlist, retomada=True))
    return _refazer_agora()


def _refazer():
    """Refaz o último pedido, ou pergunta antes se repetir puder causar estrago"""
    ultimo = _ultimo()
    if ultimo.envio or all(extrair_contato_e_mensagem(ultimo.comando)) or e_arriscado(ultimo.comando):
        # Esta pergunta não é o resultado do pedido
        return {**_so_falar(f"{descrever(ultimo)} Quer que eu faça de novo?"),
                "acao": "aguardar", "tipo": "refazer"}
    return _refazer_agora()


def _refazer_agora(anunciar=True):
    ultimo = _ultimo()
    if anunciar:
        falar(f"Vou fazer de novo: {ultimo.comando}")
    ultimo.resposta = None
    if ultimo.envio:
        return enviar_whatsapp(*ultimo.envio)
    resultado = _obter_resultado(ultimo.comando)
    if resultado["acao"] in SOBRE_ANTERIORES:
        # A IA não entendeu o pedido original; insistir daria voltas sem fim
        return {"acao": "falar", "parametro": "",
                "resposta": "Não consegui refazer. Peça de novo com outras palavras."}
    return resultado


def _entregar(comando, resultado):
    """Faz o que o resultado pede, anota como terminou e responde ao usuário"""
    if resultado.get("acao") == "aguardar":
        # brain.py pediu para aguardar próxima fala (ex: WhatsApp sem mensagem)
        _aguardar_proxima_fala(comando, resultado)
        return
    continuar = executar(resultado)
    _registrar(resultado)
    if continuar is False:
        _encerrar.set()


def _marcar_pela_ia(resultado):
    """A IA só reescreve o pedido de lembrete; quem marca e confirma é o programa"""
    pedido = interpretar_lembrete(resultado["parametro"])
    if pedido and pedido.acao in ("criar", "falta_hora"):
        marcado = tratar_lembrete(pedido, resultado["parametro"])
    else:
        marcado = {"acao": "falar", "parametro": "",
                   "resposta": "Não consegui marcar. Diga, por exemplo, me acorda amanhã às 9."}
    corrigir_ultima_resposta(resultado["resposta"], marcado["resposta"])
    return marcado


def _obter_resultado(comando, anterior=None):
    """
    Executa o comando rápido ou consulta a IA. anterior é o pedido que veio
    antes deste, para entender um "não funcionou".
    """
    # ── Passo 1: comando rápido (brain.py) ────────────────────────────
    resultado = processar_comando(comando)

    if resultado and resultado["acao"] in DEPENDEM_DO_ANTERIOR:
        if anterior is None or anterior.pela_ia:
            # Se a IA respondeu o pedido anterior, ela sabe melhor do que se trata
            resultado = None
        elif resultado["acao"] == "nao_deu_certo":
            resultado = {"acao": "refazer"}

    if resultado:
        print("[Info] Comando direto detectado.")
        if resultado["acao"] == "jupiter":
            resultado = {"acao": "falar", "parametro": "", "privado": True,
                         "resposta": responder_jupiter(resultado["parametro"], comando, _avisar)}
        if resultado["acao"] not in ("aguardar", *SOBRE_ANTERIORES):
            _lembrar_comando(comando, resultado)
        return resultado

    _ultimo().pela_ia = True

    # ── Passo 2: contexto do Obsidian ─────────────────────────────
    contexto_obsidian = obter_contexto_obsidian(comando) if ENVIAR_DADOS_PESSOAIS else None
    if contexto_obsidian:
        print("[Info] Contexto encontrado.")
    else:
        print("[Info] Nenhum contexto relevante no Obsidian")

    # ── Passo 3: Gemini ───────────────────────────────────────────
    print("[Info] Consultando Gemini...")
    resultado = pensar(comando, contexto_obsidian)
    if resultado["acao"] == "lembrete":
        return _marcar_pela_ia(resultado)

    # Se pediram para abrir algo e a IA só respondeu, nada abriu, diga o que
    # ela disser ("Abrindo a nuvem para você")
    app = extrair_app(comando)
    if app and resultado["acao"] == "falar":
        aviso = avisar_nao_encontrado(app)
        corrigir_ultima_resposta(resultado["resposta"], aviso)
        resultado["resposta"] = aviso

    # Também não deixa a IA dizer que marcou ou enviou algo quando só respondeu
    elif resultado["acao"] == "falar" and (aviso := desmentir(resultado["resposta"])):
        corrigir_ultima_resposta(resultado["resposta"], aviso)
        resultado["resposta"] = aviso

    # ── Passo 4: complementa com Obsidian se IA não soube ─────────
    elif resultado and "não" in resultado.get("resposta", "").lower():
        palavras = [
            p for p in comando.lower().split()
            if len(p) > 3 and p not in {"como", "quando", "onde", "que", "qual", "quem"}
        ]
        if palavras:
            infos = buscar_aprendizado(termo=" ".join(palavras[:2]))
            if infos:
                resultado["resposta"] += f" (Também sei que: {'; '.join(infos[:2])})"
    return resultado


def _perguntar():
    """Diz o que o Jarvis espera ouvir agora"""
    tipo = _estado_pendente.get("tipo") if _estado_pendente else None
    if tipo == "whatsapp_mensagem":
        contato = _estado_pendente.get("contato", "")
        print(f"\n[Aguardando] Mensagem para {contato}:")
        pergunta = f"Qual mensagem você quer enviar para {contato}?"
    elif tipo == "whatsapp_contato":
        print("\n[Aguardando] Contato da mensagem:")
        pergunta = "Para quem é a mensagem?"
    elif tipo == "whatsapp_confirmar":
        print("\n[Aguardando] Confirmação da conversa:")
        pergunta = f"Envio para {_estado_pendente.get('contato')}?"
    elif tipo == "lembrete_hora":
        print("\n[Aguardando] Hora do lembrete:")
        pergunta = "Para quando?"
    elif tipo == "tempo_cidade":
        print("\n[Aguardando] Cidade da previsão:")
        pergunta = "Qual é a sua cidade?"
    elif tipo == "refazer":
        print("\n[Aguardando] Confirmação para refazer:")
        pergunta = "Posso fazer de novo?"
    else:
        print("\n[Ouvindo] Como posso ajudar?")
        pergunta = "Diga seu comando."
    # Só ouve depois de falar, para o microfone não pegar a voz do Jarvis
    falar(pergunta, aguardar=True)


def ciclo_de_comando(interrompeu=False):
    """interrompeu: o usuário calou o Jarvis para falar, então ele ouve sem perguntar"""
    if interrompeu:
        print("\n[Ouvindo] Fala interrompida")
    else:
        calibrar()
        _perguntar()

    _mostrar_status("Ouvindo...", Estado.OUVINDO)
    comando = ouvir()
    if not comando:
        return

    # "para" depois de uma pergunta do WhatsApp cancela a mensagem, como antes
    if interrompeu and _pediu_silencio(comando) and not (_estado_pendente and _eh_cancelamento(comando)):
        return

    print(f"[Processando] Comando: {comando}")
    if _janela:
        _janela.atualizar_comando(comando)
    _mostrar_status("Processando...", Estado.PROCESSANDO)
    salvar_historico_disco(comando)

    # ── Estado pendente — resolve antes de qualquer outra coisa ──────
    resultado_pendente = _resolver_estado_pendente(comando)
    if resultado_pendente:
        print("[Info] Estado pendente resolvido.")
        if resultado_pendente.get("acao") != "aguardar":
            _lembrar_comando(comando, resultado_pendente)
        _entregar(comando, resultado_pendente)
        return

    # ── Limpar histórico ──────────────────────────────────────────────
    texto_comando = remover_texto_mensagem(comando).lower()
    if any(w in texto_comando for w in ["esquece tudo", "limpar histórico", "limpar conversa",
                                        "nova conversa", "recomeçar conversa", "zerar conversa"]):
        limpar_historico()
        _registros.clear()
        falar("Histórico de conversa limpo. Podemos começar do zero.")
        return

    # Registrado antes de executar, para o Jarvis lembrar dele mesmo se der erro
    anterior = _ultimo()
    _registros.append(Registro(comando))
    resultado = _obter_resultado(comando, anterior)

    if resultado["acao"] in SOBRE_ANTERIORES:
        _registros.pop()  # a fala é sobre outro pedido, não é um pedido
        resultado = _tratar_anteriores(resultado["acao"], comando)

    _entregar(comando, resultado)


def _criar_detector():
    # Importado aqui para que o F9 funcione mesmo sem o openWakeWord
    from core.wake_word import DetectorWakeWord
    return DetectorWakeWord()


def main(escondido=False):
    """escondido: abriu junto com o Windows, então só aparece o ícone, sem falar nada"""
    global _janela, _ativador
    from ui.bandeja import abrir_bandeja
    from ui.interface import JarvisInterface

    print("=" * 50)
    print("  JARVIS - Professional AI Assistant")
    print("=" * 50)

    # Sem o Gemini, os comandos rápidos continuam funcionando
    # Logo que o Windows abre, a internet pode não ter conectado ainda
    problema = None if escondido else verificar_gemini()
    print("\n[Boot] Sistemas prontos.")
    if escondido:
        pass
    elif problema:
        falar(f"Sistemas inicializados, mas só com os comandos rápidos. {problema}")
    else:
        falar("Sistemas inicializados e Gemini conectado.")

    _encerrar.clear()

    def calar():
        vigia.silenciar()
        return parar()

    ativador = _ativador = Ativador(ciclo_de_comando, _encerrar, _criar_detector, _mostrar_status, calar)
    vigia = Vigia(falar, _encerrar, ativador.em_comando)
    _janela = JarvisInterface(ativador.pedir_comando, ativador.pausar, _encerrar)

    ATALHO = 'f9'
    keyboard.add_hotkey(ATALHO, ativador.pedir_comando)
    # Sem isto o Tkinter engole o Ctrl+C do terminal
    signal.signal(signal.SIGINT, lambda *_: _encerrar.set())
    print(f"[Ready] Diga '{WAKE_WORD}' ou pressione '{ATALHO}' para falar")
    print("[Ready] Enquanto ele fala, os dois fazem ele parar e ouvir você")
    bandeja = abrir_bandeja(_mostrar, _encerrar)
    if bandeja:
        print("[Ready] Fechar a janela só a esconde; o ícone fica perto do relógio")
        print("[Ready] Para sair, diga 'encerrar' ou use o botão direito no ícone\n")
    else:
        print("[Ready] Feche a janela ou diga 'encerrar' para sair\n")

    threading.Thread(target=ativador.rodar, daemon=True).start()
    threading.Thread(target=vigia.rodar, daemon=True).start()
    # O Tkinter precisa rodar na thread principal
    _janela.rodar(_mostrar, bandeja, escondido)

    print("[Shutdown] Encerrando aplicação...")
    keyboard.unhook_all_hotkeys()
    parar()
    falar("Desligando sistemas. Até logo.", aguardar=True)
    reset_microphone()
    if bandeja:
        bandeja.fechar()


if __name__ == "__main__":
    if ser_o_unico(_mostrar, _encerrar):
        main(escondido="--escondido" in sys.argv)
    else:
        print("O Jarvis já está aberto.")