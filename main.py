import re
import threading
import signal
import keyboard
from core.listener import ouvir, reset_microphone
from core.actions import executar
from core.brain import (
    processar_comando, obter_contexto_obsidian, remover_texto_mensagem, responder_contato_whatsapp
)
from core.comandos import avisar_nao_encontrado, extrair_app
from services.gemini_service import (
    pensar, verificar_gemini, adicionar_ao_historico, corrigir_ultima_resposta, limpar_historico
)
from services.whatsapp_service import controlar_whatsapp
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
        r = controlar_whatsapp("enviar", contato=contato, mensagem=comando)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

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


def _aguardar_proxima_fala(comando, resultado):
    """Guarda o que falta saber (ex: contato ou mensagem do WhatsApp) e pergunta"""
    global _estado_pendente
    _estado_pendente = {
        "tipo":     resultado.get("tipo"),
        "contato":  resultado.get("contato", ""),
        "mensagem": resultado.get("mensagem"),
    }
    _lembrar_comando(comando, resultado)
    executar({"acao": "falar", "parametro": "", "resposta": resultado.get("resposta", "")})
    print(f"[Aguardando] Estado: {_estado_pendente}")


def ciclo_de_comando():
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
        if resultado_pendente.get("acao") == "aguardar":
            _aguardar_proxima_fala(comando, resultado_pendente)
            return
        print("[Info] Estado pendente resolvido.")
        _lembrar_comando(comando, resultado_pendente)
        executar(resultado_pendente)
        return

    # ── Limpar histórico ──────────────────────────────────────────────
    texto_comando = remover_texto_mensagem(comando).lower()
    if any(w in texto_comando for w in ["esquece tudo", "limpar histórico", "limpar conversa",
                                        "nova conversa", "recomeçar conversa", "zerar conversa"]):
        limpar_historico()
        falar("Histórico de conversa limpo. Podemos começar do zero.")
        return

    # ── Passo 1: comando rápido (brain.py) ────────────────────────────
    resultado = processar_comando(comando)

    if resultado:
        print("[Info] Comando direto detectado.")

        # brain.py pediu para aguardar próxima fala (ex: WhatsApp sem mensagem)
        if resultado.get("acao") == "aguardar":
            _aguardar_proxima_fala(comando, resultado)
            return

        _lembrar_comando(comando, resultado)

    else:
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

    if executar(resultado) is False:
        _encerrar.set()
        return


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