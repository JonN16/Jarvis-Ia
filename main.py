import re
import threading
import signal
import keyboard
from core.listener import ouvir, reset_microphone
from core.actions import executar
from core.brain import (
    processar_comando, obter_contexto_obsidian, remover_texto_mensagem, responder_contato_whatsapp,
    enviar_whatsapp, extrair_contato_e_mensagem
)
from core.ultimo_comando import Registro, descrever, e_arriscado, eh_sim, interpretar
from core.comandos import avisar_nao_encontrado, extrair_app
from services.gemini_service import (
    pensar, verificar_gemini, adicionar_ao_historico, corrigir_ultima_resposta, limpar_historico
)
from core.voice import falar
from core.memory import adicionar_historico as salvar_historico_disco
from services.obsidian_service import buscar_aprendizado
from core.ativacao import Ativador, Estado
from config import WAKE_WORD, ENVIAR_DADOS_PESSOAIS


# ------------------------------------------------------------------
# Estado pendente — guarda contexto entre dois comandos de voz
# Ex: "manda mensagem pra mãe" → aguarda a mensagem na próxima fala
# ------------------------------------------------------------------
_estado_pendente: dict | None = None

# Último pedido, para o Jarvis saber o que fez e refazer se o usuário reclamar
_ultimo: Registro | None = None

# Sinalizado por ESC, pela janela ou pelo comando de voz "encerrar"; main() espera por ele
_encerrar = threading.Event()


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


def _eh_cancelamento(fala: str) -> bool:
    limpa = " ".join(re.sub(r"[^\w\s]", " ", fala.lower()).split())
    return _RE_CANCELAMENTO.fullmatch(limpa) is not None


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
    if tipo != "refazer" and interpretar(comando) in ("refazer", "ultimo_comando") and (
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


def _mostrar_status(texto, estado):
    print(f"[Status] {texto}")
    if _janela:
        _janela.atualizar_status(texto, estado)


def _lembrar_comando(comando, resultado):
    """Põe um comando rápido na conversa com a IA, se o usuário permitir"""
    if ENVIAR_DADOS_PESSOAIS:
        adicionar_ao_historico("user", comando)
        adicionar_ao_historico("assistant", resultado.get("resposta", ""))


# Ações que falam do último comando em vez de serem um comando novo
_SOBRE_O_ULTIMO = ("refazer", "ultimo_comando")


def _registrar(resultado):
    """Anota o que aconteceu com o último pedido"""
    if _ultimo and not resultado.get("manter_registro"):
        _ultimo.resposta = resultado.get("resposta", "")
        _ultimo.envio = resultado.get("envio") or _ultimo.envio


def _aguardar_proxima_fala(comando, resultado):
    """Guarda o que falta saber (ex: contato ou mensagem do WhatsApp) e pergunta"""
    global _estado_pendente
    _estado_pendente = {
        "tipo":     resultado.get("tipo"),
        "contato":  resultado.get("contato", ""),
        "mensagem": resultado.get("mensagem"),
    }
    _registrar(resultado)
    _lembrar_comando(comando, resultado)
    executar({"acao": "falar", "parametro": "", "resposta": resultado.get("resposta", "")})
    print(f"[Aguardando] Estado: {_estado_pendente}")


def _refazer():
    """Refaz o último pedido, ou pergunta antes se repetir puder causar estrago"""
    if _ultimo is None:
        return {"acao": "falar", "parametro": "", "resposta": descrever(None)}
    if _ultimo.envio or all(extrair_contato_e_mensagem(_ultimo.comando)) or e_arriscado(_ultimo.comando):
        return {"acao": "aguardar", "tipo": "refazer",
                "resposta": f"{descrever(_ultimo)} Quer que eu faça de novo?",
                # Esta pergunta não é o resultado do pedido
                "manter_registro": True}
    return _refazer_agora()


def _refazer_agora():
    falar(f"Vou fazer de novo: {_ultimo.comando}")
    _ultimo.resposta = None
    if _ultimo.envio:
        return enviar_whatsapp(*_ultimo.envio)
    resultado = _obter_resultado(_ultimo.comando)
    if resultado["acao"] in _SOBRE_O_ULTIMO:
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


def _obter_resultado(comando, anterior=None):
    """
    Executa o comando rápido ou consulta a IA. anterior é o pedido que veio
    antes deste, para entender um "não funcionou".
    """
    # ── Passo 1: comando rápido (brain.py) ────────────────────────────
    resultado = processar_comando(comando)

    if resultado and resultado["acao"] == "nao_deu_certo":
        # Se a IA respondeu o pedido anterior, ela sabe melhor do que se trata
        resultado = {"acao": "refazer"} if anterior and not anterior.pela_ia else None

    if resultado:
        print("[Info] Comando direto detectado.")
        if resultado["acao"] not in ("aguardar", *_SOBRE_O_ULTIMO):
            _lembrar_comando(comando, resultado)
        return resultado

    _ultimo.pela_ia = True

    # ── Passo 2: contexto do Obsidian ─────────────────────────────
    contexto_obsidian = obter_contexto_obsidian(comando) if ENVIAR_DADOS_PESSOAIS else None
    if contexto_obsidian:
        print("[Info] Contexto encontrado.")
    else:
        print("[Info] Nenhum contexto relevante no Obsidian")

    # ── Passo 3: Gemini ───────────────────────────────────────────
    print("[Info] Consultando Gemini...")
    resultado = pensar(comando, contexto_obsidian)

    # Se pediram para abrir algo e a IA só respondeu, nada abriu, diga o que
    # ela disser ("Abrindo a nuvem para você")
    app = extrair_app(comando)
    if app and resultado["acao"] == "falar":
        aviso = avisar_nao_encontrado(app)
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


def ciclo_de_comando():
    global _ultimo
    # Prompt muda se há estado pendente
    if _estado_pendente:
        tipo = _estado_pendente.get("tipo")
        if tipo == "whatsapp_mensagem":
            contato = _estado_pendente.get("contato", "")
            print(f"\n[Aguardando] Mensagem para {contato}:")
            falar(f"Qual mensagem você quer enviar para {contato}?")
        elif tipo == "whatsapp_contato":
            print("\n[Aguardando] Contato da mensagem:")
            falar("Para quem é a mensagem?")
        elif tipo == "refazer":
            print("\n[Aguardando] Confirmação para refazer:")
            falar("Posso fazer de novo?")
        else:
            print("\n[Ouvindo] Como posso ajudar?")
            falar("Diga seu comando.")
    else:
        print("\n[Ouvindo] Como posso ajudar?")
        falar("Diga seu comando.")

    _mostrar_status("Ouvindo...", Estado.OUVINDO)
    comando = ouvir()
    if not comando:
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
        _ultimo = None
        falar("Histórico de conversa limpo. Podemos começar do zero.")
        return

    # Registrado antes de executar, para o Jarvis lembrar dele mesmo se der erro
    anterior, _ultimo = _ultimo, Registro(comando)
    resultado = _obter_resultado(comando, anterior)

    if resultado["acao"] in _SOBRE_O_ULTIMO:
        _ultimo = anterior
        if resultado["acao"] == "ultimo_comando":
            falar(descrever(_ultimo))
            return
        resultado = _refazer()

    _entregar(comando, resultado)


def _criar_detector():
    # Importado aqui para que o F9 funcione mesmo sem o openWakeWord
    from core.wake_word import DetectorWakeWord
    return DetectorWakeWord()


def main():
    global _janela
    from ui.interface import JarvisInterface

    print("=" * 50)
    print("  JARVIS - Professional AI Assistant")
    print("=" * 50)

    # Sem o Gemini, os comandos rápidos continuam funcionando
    problema = verificar_gemini()
    print("\n[Boot] Sistemas prontos.")
    if problema:
        falar(f"Sistemas inicializados, mas só com os comandos rápidos. {problema}")
    else:
        falar("Sistemas inicializados e Gemini conectado.")

    _encerrar.clear()
    ativador = Ativador(ciclo_de_comando, _encerrar, _criar_detector, _mostrar_status)
    _janela = JarvisInterface(ativador.pedir_comando, ativador.pausar, _encerrar)

    ATALHO = 'f9'
    keyboard.add_hotkey(ATALHO, ativador.pedir_comando)
    keyboard.add_hotkey('esc', _encerrar.set)
    # Sem isto o Tkinter engole o Ctrl+C do terminal
    signal.signal(signal.SIGINT, lambda *_: _encerrar.set())
    print(f"[Ready] Diga '{WAKE_WORD}' ou pressione '{ATALHO}' para falar")
    print("[Ready] Pressione 'ESC', feche a janela ou diga 'encerrar' para sair\n")

    threading.Thread(target=ativador.rodar, daemon=True).start()
    # O Tkinter precisa rodar na thread principal
    _janela.rodar()

    print("[Shutdown] Encerrando aplicação...")
    keyboard.unhook_all_hotkeys()
    falar("Desligando sistemas. Até logo.", aguardar=True)
    reset_microphone()


if __name__ == "__main__":
    main()