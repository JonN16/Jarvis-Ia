import json

import anthropic
from dotenv import load_dotenv

from config import MODEL_NAME, MODEL_EFFORT

# A chave fica em ANTHROPIC_API_KEY (variável do Windows ou arquivo .env)
load_dotenv()

SYSTEM_PROMPT = """
Você é Jarvis, um assistente de IA pessoal e profissional que conversa por voz.

Ações disponíveis:
- "falar": apenas responder. Deixe "parametro" vazio
- "abrir_app": abrir um aplicativo. "parametro" é o nome dele (spotify, discord, chrome, vscode...)
- "abrir_site": abrir um site no navegador. "parametro" é a URL completa, com https://
- "encerrar": fechar o próprio Jarvis. Deixe "parametro" vazio

"resposta" é o que será falado em voz alta: uma a três frases em português do Brasil,
diretas, sem listas, markdown, emojis ou links.

A fala do usuário vem de um reconhecimento de voz e pode ter palavras trocadas.
Se ele pedir algo que essas ações não fazem, diga que não consegue; não finja que fez.
Você não tem acesso à internet: se a resposta depender de algo atual, avise.
A memória do usuário, quando vier junto, só serve se tiver relação com o que ele disse.
"""

# A API garante que a resposta siga este formato
_FORMATO = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {
            "acao": {"type": "string", "enum": ["falar", "abrir_app", "abrir_site", "encerrar"]},
            "parametro": {"type": "string"},
            "resposta": {"type": "string"},
        },
        "required": ["acao", "parametro", "resposta"],
        "additionalProperties": False,
    },
}

# ------------------------------------------------------------------
# Histórico de conversa em memória RAM
# Formato: [{"role": "user"|"assistant", "content": str}, ...]
# ------------------------------------------------------------------

_historico: list = []
_MAX_TURNOS = 10  # mantém os últimos 10 pares (user + assistant)


def adicionar_ao_historico(role: str, content: str):
    """Adiciona uma mensagem ao histórico da sessão"""
    _historico.append({"role": role, "content": content})
    max_items = _MAX_TURNOS * 2
    if len(_historico) > max_items:
        del _historico[:-max_items]


def limpar_historico():
    """Limpa o histórico — use quando quiser 'esquece tudo' """
    _historico.clear()
    print("[Claude] Histórico de conversa limpo.")


def obter_historico() -> list:
    """Retorna cópia do histórico atual"""
    return list(_historico)


def _data_atual() -> str:
    """Retorna data e hora atual formatada para injetar no contexto"""
    from datetime import datetime
    agora = datetime.now()
    dias = ["segunda-feira","terça-feira","quarta-feira","quinta-feira","sexta-feira","sábado","domingo"]
    meses = ["janeiro","fevereiro","março","abril","maio","junho",
             "julho","agosto","setembro","outubro","novembro","dezembro"]
    dia_semana = dias[agora.weekday()]
    return (f"{dia_semana}, {agora.day} de {meses[agora.month-1]} de {agora.year}, "
            f"{agora.strftime('%H:%M')}")


def _montar_mensagens(comando: str, contexto_obsidian: str = None) -> list:
    """Histórico da conversa seguido do comando atual, com data e memória"""
    # A API recusa mensagens vazias, e a primeira precisa ser do usuário
    mensagens = [dict(m) for m in _historico if (m["content"] or "").strip()]
    while mensagens and mensagens[0]["role"] != "user":
        mensagens.pop(0)

    # Data e hora atual — sempre presente para o modelo não inventar
    partes = [f"[Data e hora atual: {_data_atual()}]"]
    if contexto_obsidian:
        partes.append(f"[Memória do usuário]\n{contexto_obsidian}\n---")
    partes.append(comando)
    mensagens.append({"role": "user", "content": "\n".join(partes)})
    return mensagens


_cliente = None


def _obter_cliente() -> anthropic.Anthropic:
    global _cliente
    if _cliente is None:
        # Numa conversa por voz, é melhor avisar do erro do que esperar muito
        _cliente = anthropic.Anthropic(timeout=20.0, max_retries=1)
    return _cliente


def _explicar_erro(erro: Exception) -> str:
    """Frase falada para cada tipo de falha; o detalhe vai para o terminal"""
    print(f"[Claude] Erro: {erro}")

    if isinstance(erro, anthropic.AuthenticationError):
        return "A chave da API do Claude foi recusada. Confira se ela foi copiada inteira."
    if isinstance(erro, anthropic.PermissionDeniedError):
        return "A chave da API do Claude não tem permissão para usar este modelo."
    if isinstance(erro, anthropic.NotFoundError):
        return "O modelo do Claude definido na configuração não foi encontrado."
    if isinstance(erro, anthropic.RateLimitError):
        return "Atingi o limite de uso do Claude. Tente de novo daqui a pouco."
    if isinstance(erro, anthropic.APIStatusError):
        if erro.status_code == 402 or "credit balance" in str(erro).lower():
            return "Os créditos da API do Claude acabaram. Adicione créditos no site da Anthropic."
        if erro.status_code >= 500:
            return "O Claude está fora do ar no momento. Tente de novo daqui a pouco."
        return "O Claude recusou o pedido. Veja o detalhe no terminal."
    if isinstance(erro, anthropic.APITimeoutError):
        return "O Claude demorou demais para responder. Tente de novo."
    if isinstance(erro, anthropic.APIConnectionError):
        return "Não consegui conectar ao Claude. Verifique sua internet."
    if "authentication method" in str(erro):
        return "Falta configurar a chave da API do Claude."
    return "Tive um problema ao processar seu comando."


def verificar_claude() -> str | None:
    """Testa chave, modelo e internet sem gastar créditos. Retorna o problema, ou None"""
    try:
        cliente = _obter_cliente().with_options(timeout=5.0, max_retries=0)
        cliente.models.retrieve(MODEL_NAME)
        return None
    except Exception as e:
        return _explicar_erro(e)


def _falar(resposta: str) -> dict:
    return {"acao": "falar", "parametro": "", "resposta": resposta}


def pensar(comando: str, contexto_obsidian: str = None) -> dict:
    """
    Envia o comando ao Claude com o histórico da conversa.

    Args:
        comando:           O que o usuário disse agora
        contexto_obsidian: Memória do Obsidian (opcional)
    """
    try:
        resposta = _obter_cliente().beta.messages.create(
            model=MODEL_NAME,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            messages=_montar_mensagens(comando, contexto_obsidian),
            output_config={"effort": MODEL_EFFORT, "format": _FORMATO},
            # Se o filtro de segurança recusar por engano, outro modelo tenta
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except Exception as e:
        return _falar(_explicar_erro(e))

    if resposta.stop_reason == "refusal":
        return _falar("Não posso ajudar com isso.")
    if resposta.stop_reason != "end_turn":
        print(f"[Claude] Resposta incompleta: {resposta.stop_reason}")
        return _falar("Não consegui terminar a resposta. Tente perguntar de outro jeito.")

    try:
        resultado = json.loads("".join(b.text for b in resposta.content if b.type == "text"))
    except json.JSONDecodeError as e:
        return _falar(_explicar_erro(e))

    adicionar_ao_historico("user", comando)
    adicionar_ao_historico("assistant", resultado["resposta"])
    return resultado
