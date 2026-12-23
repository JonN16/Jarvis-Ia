import subprocess
import threading
import psutil
import signal
import time
import keyboard
from core.listener import ouvir, reset_microphone
from core.actions import executar
from core.brain import processar_comando, obter_contexto_obsidian
from services.ollama_service import pensar, adicionar_ao_historico, limpar_historico
from services.whatsapp_service import controlar_whatsapp
from core.voice import falar
from core.memory import adicionar_historico as salvar_historico_disco
from services.obsidian_service import buscar_aprendizado
from core.ativacao import Ativador
from config import WAKE_WORD


# ------------------------------------------------------------------
# Estado pendente — guarda contexto entre dois comandos de voz
# Ex: "manda mensagem pra mãe" → aguarda a mensagem na próxima fala
# ------------------------------------------------------------------
_estado_pendente: dict | None = None

# Sinalizado por ESC, pela janela ou pelo comando de voz "encerrar"; main() espera por ele
_encerrar = threading.Event()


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

    # ── WhatsApp: aguardando mensagem ─────────────────────────────
    if tipo == "whatsapp_mensagem":
        contato = _estado_pendente.get("contato", "")
        _limpar_estado()

        if any(w in comando.lower() for w in ["cancela", "esquece", "não", "nao", "para"]):
            return {"acao": "falar", "parametro": "", "resposta": "Ok, mensagem cancelada."}

        # O comando inteiro é a mensagem
        r = controlar_whatsapp("enviar", contato=contato, mensagem=comando)
        return {"acao": "falar", "parametro": "", "resposta": r["mensagem"]}

    _limpar_estado()
    return None


def verificar_ollama():
    for proc in psutil.process_iter(['name']):
        if proc.info['name'].lower() == "ollama app.exe":
            print("[System] Ollama já está em execução.")
            return True
    print("[System] Ollama não detectado. Iniciando servidor...")
    try:
        subprocess.Popen(["ollama", "serve"], shell=True)
        time.sleep(3)
        return True
    except Exception as e:
        print(f"[Erro] Falha ao iniciar Ollama: {e}")
        return False


# Janela aberta por main(); None quando o ciclo roda sem ela
_janela = None


def _mostrar_status(texto):
    print(f"[Status] {texto}")
    if _janela:
        _janela.atualizar_status(texto)


def ciclo_de_comando():
    global _estado_pendente

    # Prompt muda se há estado pendente
    if _estado_pendente:
        tipo = _estado_pendente.get("tipo")
        if tipo == "whatsapp_mensagem":
            contato = _estado_pendente.get("contato", "")
            print(f"\n[Aguardando] Mensagem para {contato}:")
            falar(f"Qual mensagem você quer enviar para {contato}?")
        else:
            print("\n[Ouvindo] Como posso ajudar?")
            falar("Diga seu comando.")
    else:
        print("\n[Ouvindo] Como posso ajudar?")
        falar("Diga seu comando.")

    _mostrar_status("Ouvindo...")
    comando = ouvir()
    if not comando:
        return

    print(f"[Processando] Comando: {comando}")
    if _janela:
        _janela.atualizar_comando(comando)
    _mostrar_status("Processando...")
    salvar_historico_disco(comando)

    # ── Estado pendente — resolve antes de qualquer outra coisa ──────
    resultado_pendente = _resolver_estado_pendente(comando)
    if resultado_pendente:
        print("[Info] Estado pendente resolvido.")
        adicionar_ao_historico("user", comando)
        adicionar_ao_historico("assistant", resultado_pendente.get("resposta", ""))
        executar(resultado_pendente)
        return

    # ── Limpar histórico ──────────────────────────────────────────────
    if any(w in comando.lower() for w in ["esquece tudo", "limpar histórico", "limpar conversa",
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
            _estado_pendente = {
                "tipo":    resultado.get("tipo"),
                "contato": resultado.get("contato", ""),
            }
            adicionar_ao_historico("user", comando)
            adicionar_ao_historico("assistant", resultado.get("resposta", ""))
            executar({"acao": "falar", "parametro": "",
                      "resposta": resultado.get("resposta", "")})
            print(f"[Aguardando] Estado: {_estado_pendente}")
            return

        adicionar_ao_historico("user", comando)
        adicionar_ao_historico("assistant", resultado.get("resposta", ""))

    else:
        # ── Passo 2: contexto do Obsidian ─────────────────────────────
        print("[Info] Buscando contexto no Obsidian...")
        contexto_obsidian = obter_contexto_obsidian(comando)
        if contexto_obsidian:
            print("[Info] Contexto encontrado.")
        else:
            print("[Info] Nenhum contexto relevante no Obsidian")

        # ── Passo 3: Ollama ───────────────────────────────────────────
        print("[Info] Consultando Ollama com contexto...")
        resultado = pensar(comando, contexto_obsidian)

        # ── Passo 4: complementa com Obsidian se IA não soube ─────────
        if resultado and "não" in resultado.get("resposta", "").lower():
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

    if not verificar_ollama():
        print("[Erro Crítico] Não foi possível conectar ao Ollama.")
        return

    print("\n[Boot] Sistemas prontos.")
    falar("Sistemas inicializados e Ollama conectado.")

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