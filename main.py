import random
import re
import sys
import time
from collections import deque
import threading
import signal
import keyboard
from core.listener import calibrar, ouvir, reset_microphone, transcrever
from core.actions import abrir, executar
from core.brain import processar_comando
from core.conversa import completar_ajuste, confirmou, ensina_frase, perguntar_se_faz, recusou
from core.continuacao import eh_despedida, parece_pedido, tirar_chamado
from core.rapidos.aplicativos import corrigir_navegador, nomear_navegador, pede_navegador_sem_nome
from core.rapidos.agenda import tratar_lembrete
from core.rapidos.editar_modos import mudar_pela_ia
from core.rapidos.muse import corrigir_pedido, interpretar_muse, mostrar_conversa, perguntar_se_envia
from core.rapidos.memoria import extrair_informacao_aprendizado, obter_contexto_obsidian
from core.rapidos.whatsapp import (
    MUSE, confirmar_conversa_whatsapp, enviar_whatsapp, extrair_contato_e_mensagem, remover_texto_mensagem,
    responder_contato_whatsapp
)
from core.informacoes import interpretar_tempo, limpar_cidade
from core.rapidos.spotify import pede_musica
from core.lembretes import completar_hora, interpretar_lembrete
from core.promessas import desmentir
from core.ultimo_comando import (
    DEPENDEM_DO_ANTERIOR, SOBRE_ANTERIORES, Registro, achar_tocado, descrever, e_arriscado,
    eh_sim, interpretar, listar, playlist_nova, tipo_citado
)
from core.comandos import avisar_nao_encontrado, extrair_app
from services.gemini_service import (
    pensar, repensar, verificar_gemini, adicionar_ao_historico, anotar_resultado, corrigir_ultima_resposta,
    limpar_historico
)
from core.voice import falar, falando, parar
from core.memory import adicionar_historico as salvar_historico_disco
from services.jupiter_service import responder as responder_jupiter
from services.obsidian_service import buscar_aprendizado
from services.lembretes_service import Vigia
from services.navegador_service import NOMES as NAVEGADORES
from services.modos_service import acrescentar_materias
from services.tempo_service import prever
from core.ativacao import Ativador, Estado
from core.instancia import ser_o_unico
from config import WAKE_WORD, ENVIAR_DADOS_PESSOAIS, SEGUNDOS_CONTINUAR


# ------------------------------------------------------------------
# Estado pendente — guarda contexto entre dois comandos de voz
# Ex: "manda mensagem pra mãe" → aguarda a mensagem na próxima fala
# ------------------------------------------------------------------
_estado_pendente: dict | None = None

# Últimos pedidos, para o Jarvis saber o que fez, refazer e voltar a um deles
_registros: deque[Registro] = deque(maxlen=50)

# O que ele diz ao ser chamado
CHAMADAS = ("Oi?", "Fala.", "Pode falar.")

# Por quanto tempo uma fala curta ainda responde à última pergunta da IA
_SEGUNDOS_PARA_RESPONDER = 90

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


def _texto_para_o_muse(fala: str) -> str | None:
    """O texto do pedido, se a fala é um pedido completo ao Muse"""
    solto = interpretar_muse(fala)
    if solto:
        return solto[0]
    contato, mensagem = extrair_contato_e_mensagem(fala)
    return mensagem if contato == MUSE else None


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

    # ── Pedido ouvido sem "hey jarvis": aguardando o "sim" ────────
    if tipo == "confirmar_pedido":
        pedido = _estado_pendente
        _limpar_estado()
        if eh_sim(comando) or confirmou(comando) or _RE_E_ESSA.fullmatch(comando.lower().strip(" .,!")):
            if pedido["contato"]:
                if pedido["original"]:
                    _registros.append(Registro(pedido["original"]))
                feito = enviar_whatsapp(pedido["contato"], pedido["mensagem"])
            else:
                _registros.append(Registro(pedido["mensagem"]))
                feito = _obter_resultado(pedido["mensagem"])
            return _seguir_confirmando(feito, pedido["depois"])
        if _eh_cancelamento(comando) or recusou(comando):
            # Não é a resposta do pedido anterior, que já terminou
            return _seguir_confirmando(
                _so_falar("Ok, não mandei nada." if pedido["contato"] else "Tá, deixei como estava."), pedido["depois"])
        if pedido["contato"] == MUSE:
            correto = _texto_para_o_muse(comando) or corrigir_pedido(comando)
            if correto:
                return {**perguntar_se_envia(correto), "original": pedido["original"]}
        return None  # é outro pedido

    # ── Fechar o navegador: aguardando qual ───────────────────────
    if tipo == "qual_navegador":
        _limpar_estado()
        citados = [n for n in NAVEGADORES if n in comando.lower().replace("ó", "o")]
        if citados and "não" not in comando.lower().split():
            feitos = [processar_comando(f"fechar {n}")["resposta"] for n in citados]
            return {"acao": "falar", "parametro": "", "resposta": ". ".join(feitos)}
        if _eh_cancelamento(comando) or recusou(comando):
            return _so_falar("Tá, deixei como estava.")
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

        if contato == MUSE:
            # Repetiu o pedido inteiro: "pede pro Muse me lembrar da prova"
            comando = _texto_para_o_muse(comando) or comando
        # O comando inteiro é a mensagem
        return enviar_whatsapp(contato, comando)

    _limpar_estado()
    return None


# Janela aberta por main(); None quando o ciclo roda sem ela
_janela = None

# Ícone perto do relógio, aberto por main(); None quando não há
_bandeja = None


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
    if _bandeja:
        _bandeja.atualizar_status(texto, estado)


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
        "pergunta": resultado.get("resposta", ""),
        # A fala que levou à pergunta, quando ela só vira um pedido com o "sim"
        "original": resultado.get("original"),
        # Outros pedidos que também precisam de um "sim", um de cada vez
        "depois":   resultado.get("depois", []),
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
            else "Me diz de outro jeito o que você queria.")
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
                "resposta": "Não consegui refazer. Me explica com outras palavras?"}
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


# ------------------------------------------------------------------
# O que a IA escolheu fazer. Ela só diz o que quer; quem faz, confere e conta o que
# aconteceu é o programa
# ------------------------------------------------------------------
# Falam do pedido anterior; só valem sozinhas
_SOBRE_O_ANTERIOR = ("refazer", "ultimo_comando", "pedido_errado", "musica_pedida")
_RE_NAO_DEU = re.compile(
    r"^(?:não|nao|nenhum|nada|erro|falta|diga|qual|desculpe)\b"
    r"|\bnão (?:consegui|encontrei|achei|foi|tenho|está|deu|existe)\b|\berro\b|\bfalhou\b", re.IGNORECASE)


def _marcar_pela_ia(frase):
    """Lembrete, alarme ou timer. None se o programa não entendeu a frase"""
    pedido = interpretar_lembrete(frase)
    if pedido and pedido.acao in ("criar", "falta_hora", "reiniciar"):
        return tratar_lembrete(pedido, frase)
    return None


def _pedir_ao_muse_pela_ia(pedido):
    """A IA só escreve o texto; quem confere com o usuário e envia é o programa"""
    pedido = pedido.strip(" .")
    return perguntar_se_envia(pedido) if pedido else {
        "acao": "aguardar", "tipo": "whatsapp_mensagem", "contato": MUSE,
        "resposta": "O que você quer pedir ao Muse?"}


def _fazer(nome, parametro):
    """Uma ação da IA. Devolve o resultado, ou None se o programa não entendeu"""
    if nome == "lembrete":
        return _marcar_pela_ia(parametro)
    if nome == "mudar_modo":
        return mudar_pela_ia(parametro)
    if nome == "muse":
        return _pedir_ao_muse_pela_ia(parametro)
    if nome in ("abrir_app", "abrir_site"):
        abriu, frase = abrir(nome, parametro)
        # Se abriu, a IA pode ter um jeito melhor de dizer
        return {"acao": "falar", "parametro": "", "resposta": frase, "trocavel": abriu}
    resultado = processar_comando(parametro)
    if resultado and resultado["acao"] in (*SOBRE_ANTERIORES, *DEPENDEM_DO_ANTERIOR):
        return None
    return {**_completar_rapido(resultado, parametro), "privado": True} if resultado else None


def _fazer_todas(acoes, feitas):
    """
    Faz as ações na ordem. feitas junta o que já foi feito, como (ação, resultado).
    Devolve (o que precisa de um "sim", a ação que o programa não entendeu)
    """
    arriscadas = []
    for acao in acoes:
        nome, parametro = acao["nome"], acao["parametro"].strip()
        if nome in _SOBRE_O_ANTERIOR or acao in [feita for feita, _ in feitas]:
            continue
        if nome == "comando":
            parametro = nomear_navegador(corrigir_navegador(parametro))
        # Fechar programa, desligar e enviar mensagem ficam para o fim, com confirmação
        if nome == "encerrar" or (nome == "comando" and (parametro == "encerrar" or _precisa_confirmar(parametro))):
            arriscadas.append("encerrar" if nome == "encerrar" else parametro)
            continue
        resultado = _fazer(nome, parametro)
        if resultado is None:
            print(f"[Info] A IA pediu algo que não reconheci: {nome} {parametro}")
            return arriscadas, acao
        print(f"[Info] Feito pela IA: {nome}")
        feitas.append((acao, resultado))
    return arriscadas, None


def _contar_a_ia(feitas, arriscadas, falha):
    """
    O que ela pode saber sobre o que aconteceu. As respostas dos comandos podem ter
    dados pessoais, como as aulas ou os lembretes, e só vão com a permissão
    """
    partes = []
    for acao, resultado in feitas:
        resposta = resultado.get("resposta", "")
        if resultado["acao"] == "aguardar":
            como = "o programa pediu uma informação ou confirmação a ele"
        elif resultado.get("privado") and not ENVIAR_DADOS_PESSOAIS:
            como = "não deu certo" if _RE_NAO_DEU.search(resposta) else "feito, e ele ouviu o resultado"
        elif acao["nome"] == "comando" and resultado.get("da_faculdade"):
            como = "feito, e ele ouviu o resultado"
        else:
            como = resposta
        partes.append(f"{acao['nome']} {acao['parametro']}".strip() + f": {como}")
    partes += [f"{pedido}: esperando ele confirmar" for pedido in arriscadas]
    if falha:
        partes.append(f"{falha['nome']} {falha['parametro']}: o programa não entendeu, nada foi feito")
    return "; ".join(partes)


def _emendar(antes, depois):
    """Duas falas em uma, com o ponto entre elas"""
    antes = antes.strip()
    return f"{antes}{'' if not antes or antes.endswith(('.', '!', '?')) else '.'} {depois}".strip()


def _juntar_respostas(feitas, comentario):
    """Um resultado só, com o que o programa tem a dizer e o comentário da IA"""
    respostas = [r["resposta"].strip() for _, r in feitas]
    deu_certo = not any(map(_RE_NAO_DEU.search, respostas))
    # Um comentário animado não combina com uma falha, e a IA não pode dizer que fez
    if comentario and feitas and (not deu_certo or desmentir(comentario)):
        corrigir_ultima_resposta(comentario, "")
        comentario = ""
    if comentario:
        respostas = [r["resposta"].strip() for _, r in feitas if not r.get("trocavel")]
    partes = [p if p.endswith((".", "!", "?")) else f"{p}." for p in [*respostas, comentario] if p]
    if len(partes) == 1:
        partes = [respostas[0] if respostas and respostas[0] else comentario]
    junto = {"acao": "falar", "parametro": "",
             "resposta": " ".join(partes) or "Não entendi direito. Me fala de outro jeito?",
             "privado": any(r.get("da_faculdade") for _, r in feitas)}
    for _, resultado in feitas:
        junto |= {c: resultado[c] for c in ("envio", "musica", "playlist") if resultado.get(c)}
    return junto


def _seguir_a_ia(comando, pensado, em_duvida):
    """Transforma o que a IA escolheu em um resultado, fazendo as ações"""
    acoes, repensou = pensado["acoes"], False

    if not acoes and not pensado.get("pesquisou"):
        aviso = None
        if desmentir(pensado["resposta"]):
            aviso = ("nenhuma ação foi executada, então nada aconteceu. Se ele quer que algo aconteça, "
                     "escolha a ação agora. Se não quer, responda sem dizer que fez")
        elif ensina_frase(pensado["resposta"], comando):
            aviso = ("não ensine a frase: faça você, com a ação \"comando\" ou outra. Se faltar uma "
                     "informação, pergunte só ela. Se não houver como, converse sem citar frases")
        if aviso:
            print("[Info] Pedindo ao Gemini para fazer em vez de falar...")
            pensado, repensou = repensar(aviso) or pensado, True
            acoes = pensado["acoes"]

    if not acoes:
        return _so_responder(comando, pensado)
    if all(a["nome"] in _SOBRE_O_ANTERIOR for a in acoes):
        return {"acao": acoes[0]["nome"], "parametro": "", "resposta": ""}
    if not em_duvida and all(a["nome"] == "encerrar" for a in acoes):
        return {"acao": "encerrar", "parametro": "", "resposta": pensado["resposta"]}

    feitas = []
    arriscadas, falha = _fazer_todas(acoes, feitas)
    if falha and not repensou and not pensado.get("pesquisou"):
        novo = repensar(
            f"{_contar_a_ia(feitas, arriscadas, falha)}. Só para o que falta, escolha outra frase da lista ou outra "
            "ação. Se faltar uma informação, pergunte só ela. Não repita o que já foi feito")
        if novo:
            pensado, falha = novo, None
            mais, falha = _fazer_todas(novo["acoes"], feitas)
            arriscadas += [pedido for pedido in mais if pedido not in arriscadas]
    if falha:
        feitas.append((falha, {"acao": "falar", "resposta": "Não consegui entender uma parte. Me explica de outro jeito?"
                               if feitas or arriscadas else "Não consegui fazer isso. Me explica de outro jeito?"}))
    return _responder_o_que_fez(pensado, feitas, arriscadas)


def _responder_o_que_fez(pensado, feitas, arriscadas):
    """O resultado do que a IA mandou fazer ou, se faltar algo, a pergunta sobre isso"""
    anotar_resultado(_contar_a_ia(feitas, arriscadas, None))
    prontas = [(a, r) for a, r in feitas if r["acao"] != "aguardar"]
    perguntas = [r for _, r in feitas if r["acao"] == "aguardar"]

    if pensado.get("pesquisou"):
        junto = _juntar_respostas(prontas, "") if prontas else {"acao": "falar", "parametro": "", "resposta": ""}
        junto["resposta"] = _emendar(junto["resposta"], pensado["resposta"])
    elif prontas or not (perguntas or arriscadas):
        junto = _juntar_respostas(prontas, "" if perguntas or arriscadas else pensado["resposta"])
    else:
        junto = None
    if not perguntas and not arriscadas:
        return junto

    if perguntas:
        pergunta = perguntas[0]
        if len(perguntas) > 1 or arriscadas:
            # Só dá para esperar uma resposta por vez
            pergunta = {**pergunta, "resposta": f"Uma coisa de cada vez, o resto você me pede depois. {pergunta['resposta']}"}
    else:
        pergunta = {**_confirmar_pedido(arriscadas[0]), "depois": arriscadas[1:]}
    if not junto:
        return pergunta
    # Anota já o que foi feito: a pergunta é sobre outra coisa
    _registrar(junto)
    return {**pergunta, "resposta": _emendar(junto["resposta"], pergunta["resposta"]), "manter_registro": True, "ja_fez": True,
            "privado": junto.get("privado", False)}


def _so_responder(comando, pensado):
    """A IA só conversou: confere se ela não está dizendo que fez algo"""
    resposta = pensado["resposta"] or "Não entendi direito. Me fala de outro jeito?"
    aviso = None
    # Se pediram para abrir algo e a IA só respondeu, nada abriu, diga o que
    # ela disser ("Abrindo a nuvem para você")
    app = extrair_app(comando)
    if app and not resposta.endswith("?"):
        aviso = avisar_nao_encontrado(app)
    elif not pensado.get("pesquisou"):
        aviso = desmentir(resposta)
    if aviso:
        corrigir_ultima_resposta(pensado["resposta"], aviso)
        resposta = aviso
    elif re.search(r"\bnão (?:sei|lembro|tenho essa)\b", resposta.lower()):
        # Complementa com o Obsidian se a IA não soube
        palavras = [p for p in comando.lower().split()
                    if len(p) > 3 and p not in {"como", "quando", "onde", "que", "qual", "quem"}]
        infos = buscar_aprendizado(termo=" ".join(palavras[:2])) if palavras else []
        if infos:
            resposta = f"{resposta} Mas nas suas anotações tem isto: {'; '.join(infos[:2])}."
    return {"acao": "falar", "parametro": "", "resposta": resposta}


def _seguir_confirmando(feito, depois):
    """Junta o que foi feito com a pergunta sobre o próximo pedido, se ainda houver um"""
    if not depois or feito["acao"] == "encerrar":
        return feito
    if feito["acao"] != "falar":
        # Já há outra pergunta no ar ("essa é a conversa certa?"): uma coisa de cada vez
        return {**feito, "resposta": f"{feito['resposta']} O resto você me pede depois."}
    _registrar(feito)
    pergunta = _confirmar_pedido(depois[0])
    return {**pergunta, "depois": depois[1:], "resposta": _emendar(feito["resposta"], pergunta["resposta"])}


def _abrir_ultima_conversa():
    """"Abre a conversa dele": a última para onde uma mensagem foi enviada"""
    contato = next((r.envio[0] for r in reversed(_registros) if r.envio), None)
    if contato:
        return mostrar_conversa(contato)
    return {"acao": "falar", "parametro": "", "resposta": "De quem? Diga, por exemplo, abre a conversa do Muse."}


def _completar_rapido(resultado, comando):
    """Termina os comandos rápidos que dependem de algo que só existe aqui"""
    if resultado["acao"] == "jupiter":
        return {"acao": "falar", "parametro": "", "privado": True, "da_faculdade": True,
                "resposta": responder_jupiter(resultado["parametro"], comando, _avisar)}
    if resultado["acao"] == "abrir_ultima_conversa":
        return _abrir_ultima_conversa()
    return resultado


def _obter_resultado(comando, anterior=None, em_duvida=False, para_a_ia=False):
    """
    Executa o comando rápido ou consulta a IA. anterior é o pedido que veio
    antes deste, para entender um "não funcionou". em_duvida: talvez a fala não
    seja para o Jarvis, e a IA pode ignorá-la. para_a_ia: responde a uma pergunta
    dela, então só ela entende
    """
    # ── Passo 1: comando rápido (brain.py) ────────────────────────────
    resultado = None if em_duvida or para_a_ia else processar_comando(comando)

    if resultado and resultado["acao"] in DEPENDEM_DO_ANTERIOR:
        if anterior is None or anterior.pela_ia:
            # Se a IA respondeu o pedido anterior, ela sabe melhor do que se trata
            resultado = None
        elif resultado["acao"] == "nao_deu_certo":
            resultado = {"acao": "refazer"}

    if resultado:
        print("[Info] Comando direto detectado.")
        resultado = _completar_rapido(resultado, comando)
        if resultado["acao"] not in ("aguardar", *SOBRE_ANTERIORES):
            _lembrar_comando(comando, resultado)
        return resultado

    _ultimo().pela_ia = True

    # ── Passo 2: contexto do Obsidian ─────────────────────────────
    contexto_obsidian = obter_contexto_obsidian(comando) if ENVIAR_DADOS_PESSOAIS else None

    # ── Passo 3: Gemini ───────────────────────────────────────────
    print("[Info] Consultando Gemini...")
    if em_duvida:
        pensado = pensar(comando, contexto_obsidian, continuacao=True)
        # No meio de uma conversa, o silêncio pareceria que ele não ouviu
        if pensado.get("erro") and anterior and anterior.pela_ia:
            return {"acao": "falar", "parametro": "", "resposta": pensado["resposta"]}
        if any(a["nome"] == "ignorar" for a in pensado["acoes"]):
            return {"acao": "ignorar", "parametro": "", "resposta": ""}
    else:
        pensado = pensar(comando, contexto_obsidian)
    if pensado.get("erro"):
        # Sem a IA, um palpite pelas palavras é melhor do que nada, menos no que faz estrago
        palpite = None if _precisa_confirmar(comando) else processar_comando(comando, sem_ia=True)
        if palpite and palpite["acao"] == "falar":
            return palpite
        return {"acao": "falar", "parametro": "", "resposta": pensado["resposta"]}
    return _seguir_a_ia(comando, pensado, em_duvida)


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
    elif tipo in ("confirmar_pedido", "qual_navegador"):
        print("\n[Aguardando] Confirmação do pedido:")
        pergunta = _estado_pendente["pergunta"]
    elif tipo == "refazer":
        print("\n[Aguardando] Confirmação para refazer:")
        pergunta = "Posso fazer de novo?"
    else:
        print("\n[Ouvindo] Como posso ajudar?")
        pergunta = random.choice(CHAMADAS)
    # Só ouve depois de falar, para o microfone não pegar a voz do Jarvis
    falar(pergunta, aguardar=True)


def _precisa_confirmar(comando):
    """Pedidos que fazem estrago se a fala não era para o Jarvis"""
    if all(extrair_contato_e_mensagem(comando)):
        return True
    if comando == "encerrar" or not e_arriscado(comando):
        return False
    if pede_navegador_sem_nome(comando):
        return False  # nomear_navegador já pôs o nome; sem ele, o programa só pergunta qual
    # "Me lembra de fechar a porta às 8", "toca música para dormir", "reinicia o timer"
    texto = comando.lower()
    return not (interpretar_lembrete(comando) or pede_musica(texto) or _RE_ARRISCADO_SO_NO_NOME.search(texto))


_RE_ARRISCADO_SO_NO_NOME = re.compile(
    r"\b(?:deslig|encerr|fech|reinici)\w* (?:(?:o|a|as|os) )?(?:modo|timer|alarme|despertador|lembrete|música|musica|playlist)\b"
    r"|\bcancel\w* (?:o )?desligamento|\bnão deslig")


def _confirmar_pedido(pedido, contato=""):
    """Pergunta antes de atender. Com contato, o pedido é o texto da mensagem para ele"""
    original = None
    if not contato and all(extrair_contato_e_mensagem(pedido)):
        # Lê a mensagem, e não a frase inteira, para a pessoa perceber um erro nela
        original = pedido
        contato, pedido = extrair_contato_e_mensagem(pedido)
    if contato == MUSE:
        return {**perguntar_se_envia(pedido), "original": original}
    pergunta = (f"Envio para {contato}: {pedido}?" if contato
                else perguntar_se_faz(pedido) or f"Só para confirmar: {pedido}. Posso?")
    return {**_so_falar(pergunta), "acao": "aguardar", "tipo": "confirmar_pedido",
            "contato": contato, "mensagem": pedido, "original": original}


def ciclo_de_comando(interrompeu=False, audio=None):
    """
    interrompeu: o usuário calou o Jarvis para falar, então ele ouve sem perguntar
    audio: o que ele falou logo depois de uma resposta, sem "hey jarvis"
    Devolve True se a conversa pode continuar, False se acabou, ou None se o
    áudio não era para o Jarvis
    """
    if audio is not None:
        _mostrar_status("Processando...", Estado.PROCESSANDO)
        return _continuar_conversa(transcrever(audio))

    if interrompeu:
        print("\n[Ouvindo] Fala interrompida")
    else:
        calibrar()
        _perguntar()

    _mostrar_status("Ouvindo...", Estado.OUVINDO)
    comando = ouvir()
    if not comando:
        return False

    # "para" depois de uma pergunta do WhatsApp cancela a mensagem, como antes
    if interrompeu and _pediu_silencio(comando) and not (_estado_pendente and _eh_cancelamento(comando)):
        return False
    return _atender(comando)


def _continuar_conversa(fala):
    """Atende o que foi dito sem "hey jarvis", se for para o Jarvis"""
    comando, chamado = tirar_chamado(fala)
    if not comando:
        return ciclo_de_comando() if chamado else None
    if not _estado_pendente and (eh_despedida(comando) or _pediu_silencio(comando)):
        return False
    if (not chamado and _estado_pendente and _estado_pendente["tipo"] == "whatsapp_mensagem"
            and not _eh_cancelamento(comando)):
        # Pode ter sido outra pessoa falando: confere antes de enviar
        contato = _estado_pendente["contato"]
        texto = _texto_para_o_muse(comando) if contato == MUSE else None
        _aguardar_proxima_fala(comando, _confirmar_pedido(texto or comando, contato))
        return True
    return _atender(comando, chamado)


def _atender(comando, chamado=True):
    """chamado: o usuário chamou o Jarvis, então a fala é mesmo para ele"""
    def anotar():
        if _janela:
            _janela.atualizar_comando(comando)
        salvar_historico_disco(comando)

    print(f"[Processando] Comando: {comando}")
    _mostrar_status("Processando...", Estado.PROCESSANDO)

    # ── Estado pendente — resolve antes de qualquer outra coisa ──────
    resultado_pendente = _resolver_estado_pendente(comando)
    if resultado_pendente:
        print("[Info] Estado pendente resolvido.")
        anotar()
        if resultado_pendente.get("acao") != "aguardar":
            _lembrar_comando(comando, resultado_pendente)
        _entregar(comando, resultado_pendente)
        return True

    anterior = _ultimo()
    recente = anterior is not None and time.monotonic() - anterior.hora < _SEGUNDOS_PARA_RESPONDER
    if recente:
        # "Mais um pouco", depois de "aumenta o volume"
        comando = completar_ajuste(comando, anterior.comando) or comando

    comando = nomear_navegador(comando)

    # Um pedido ao Muse que já vai perguntar antes de enviar
    para_o_muse = interpretar_muse(comando) is not None
    em_duvida = not chamado and not _texto_para_o_muse(comando) and not parece_pedido(comando)
    if not em_duvida and not chamado and not para_o_muse and _precisa_confirmar(comando):
        if all(extrair_contato_e_mensagem(comando)) or perguntar_se_faz(comando):
            anotar()
            _aguardar_proxima_fala(comando, _confirmar_pedido(comando))
            return True
        # Longo demais para confirmar com as palavras dele: a IA separa o que é o pedido
        em_duvida = True
    if not em_duvida:
        anotar()
    # A resposta a uma pergunta da IA ("Qual programa?" → "o Discord") só ela entende.
    # Mensagens e informações pessoais continuam sem passar por ela
    pessoal = all(extrair_contato_e_mensagem(comando)) or extrair_informacao_aprendizado(comando)
    para_a_ia = bool(recente and anterior.pela_ia and (anterior.resposta or "").endswith("?")
                     and not para_o_muse and not pessoal and not parece_pedido(comando))

    # ── Limpar histórico ──────────────────────────────────────────────
    texto_comando = remover_texto_mensagem(comando).lower()
    if not em_duvida and not para_o_muse and any(w in texto_comando for w in [
            "esquece tudo", "limpar histórico", "limpar conversa",
            "nova conversa", "recomeçar conversa", "zerar conversa"]):
        limpar_historico()
        _registros.clear()
        falar("Pronto, esqueci a conversa. Começamos do zero.")
        return True

    # Registrado antes de executar, para o Jarvis lembrar dele mesmo se der erro
    _registros.append(Registro(comando))
    resultado = _obter_resultado(comando, anterior, em_duvida, para_a_ia)

    if resultado["acao"] == "ignorar":
        _registros.pop()
        print("[Info] Não parecia ser comigo, então ignorei.")
        return None
    if em_duvida:
        anotar()
    if resultado.get("tipo") == "confirmar_pedido" and not resultado.get("ja_fez"):
        _registros.pop()  # só vira um pedido com o "sim"
        resultado.setdefault("original", comando)
    elif resultado["acao"] in SOBRE_ANTERIORES:
        _registros.pop()  # a fala é sobre outro pedido, não é um pedido
        resultado = _tratar_anteriores(resultado["acao"], comando)

    _entregar(comando, resultado)
    return True


def _criar_detector():
    # Importado aqui para que o F9 funcione mesmo sem o openWakeWord
    from core.wake_word import DetectorWakeWord
    return DetectorWakeWord()


def main(escondido=False):
    """escondido: abriu junto com o Windows, então só aparece o ícone, sem falar nada"""
    global _janela, _bandeja, _ativador
    from ui.bandeja import abrir_bandeja
    from ui.interface import JarvisInterface

    print("=" * 50)
    print("  JARVIS - Professional AI Assistant")
    print("=" * 50)

    # Sem o Gemini, os comandos rápidos continuam funcionando.
    # Logo que o Windows abre, a internet pode não ter conectado ainda
    problema = None if escondido else verificar_gemini()
    print("\n[Boot] Sistemas prontos.")
    if escondido:
        pass
    elif problema:
        falar(f"Estou aqui, mas só com os comandos rápidos. {problema}")
    else:
        falar("Pronto, pode falar comigo.")

    acrescentar_materias()
    _encerrar.clear()

    def calar():
        vigia.silenciar()
        return parar()

    ativador = _ativador = Ativador(ciclo_de_comando, _encerrar, _criar_detector, _mostrar_status, calar,
                                    falando, SEGUNDOS_CONTINUAR)
    vigia = Vigia(falar, _encerrar, ativador.em_comando)
    _janela = JarvisInterface(ativador.pedir_comando, ativador.pausar, _encerrar)

    ATALHO = 'f9'
    keyboard.add_hotkey(ATALHO, ativador.pedir_comando)
    # Sem isto o Tkinter engole o Ctrl+C do terminal
    signal.signal(signal.SIGINT, lambda *_: _encerrar.set())
    print(f"[Ready] Diga '{WAKE_WORD}' ou pressione '{ATALHO}' para falar")
    if SEGUNDOS_CONTINUAR:
        print("[Ready] Depois de uma resposta, é só continuar falando")
    print("[Ready] Enquanto ele fala, os dois fazem ele parar e ouvir você")
    _bandeja = abrir_bandeja(_mostrar, _encerrar)
    if _bandeja:
        print("[Ready] Fechar a janela só a esconde; o ícone fica perto do relógio")
        print("[Ready] Para sair, diga 'encerrar' ou use o botão direito no ícone\n")
    else:
        print("[Ready] Feche a janela ou diga 'encerrar' para sair\n")

    threading.Thread(target=ativador.rodar, daemon=True).start()
    threading.Thread(target=vigia.rodar, daemon=True).start()
    # O Tkinter precisa rodar na thread principal
    _janela.rodar(_mostrar, _bandeja, escondido)

    print("[Shutdown] Encerrando aplicação...")
    keyboard.unhook_all_hotkeys()
    parar()
    falar("Até mais!", aguardar=True)
    reset_microphone()
    if _bandeja:
        _bandeja.fechar()


if __name__ == "__main__":
    if ser_o_unico(_mostrar, _encerrar):
        main(escondido="--escondido" in sys.argv)
    else:
        print("O Jarvis já está aberto.")