"""
Envia mensagens pelo aplicativo do WhatsApp no Windows.

Antes de enviar, confere qual conversa abriu e se o texto está no campo certo.
Na dúvida, não envia. Para testar tudo, menos o envio:
    python -m services.whatsapp_service "Nome do contato"
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

from services.whatsapp_janela import Campo, JanelaWhatsApp, esperar

_ESPERA_BUSCA = 2.5  # segundos até os resultados aparecerem
# Nome falado → nome da conversa, confirmado pelo usuário. Fica só neste computador
_ARQUIVO_CONVERSAS = Path(__file__).resolve().parent.parent / "conversas_whatsapp.json"
_NAO_CONFERI = "Não consegui conferir a tela do WhatsApp, então não enviei nada."


class _Parar(Exception):
    """Interrompe o envio; a mensagem é dita ao usuário"""


def _normalizar(texto: str) -> str:
    """Tira acentos, emojis e pontuação: "Lepo Lepo ❤️" → "lepo lepo\""""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", sem_acento.lower()).split())


def _mesmo_texto(a: str, b: str) -> bool:
    """Ignora espaços e caracteres invisíveis, que o WhatsApp põe no campo vazio"""
    def visivel(texto):
        return " ".join("".join(c for c in texto if unicodedata.category(c) != "Cf").split())
    return visivel(a) == visivel(b)


# ------------------------------------------------------------------
# Qual conversa está aberta
# ------------------------------------------------------------------

# O campo de mensagem costuma se chamar "Digite uma mensagem para João"
_RE_NOME_DO_CAMPO = re.compile(
    r"^(?:digite|digitar|escreva|type)\b.*?\s(?:para|to)(?:\s+o\s+grupo|\s+group)?\s+(.+)$",
    re.IGNORECASE | re.DOTALL)


def _nome_no_campo(campo: Campo) -> str | None:
    m = _RE_NOME_DO_CAMPO.match(campo.nome)
    # "para o João": o artigo é do WhatsApp
    return re.sub(r"^[oa]\s+", "", m[1]).strip() if m else None


def _titulo_da_conversa(campo: Campo, contato: str) -> str | None:
    """O nome da conversa aberta, ou None se ela não parece ser do contato"""
    # Se o próprio campo diz de quem é a conversa, ele vale mais que o cabeçalho
    no_campo = _nome_no_campo(campo)
    nomes = [no_campo] if no_campo else campo.cabecalho
    procurado = _normalizar(contato)
    for nome in nomes:
        if _e_a_conversa_do(contato, nome):
            return nome
    for nome in nomes:
        if procurado and f" {procurado} " in f" {_normalizar(nome)} ":
            return nome
    return None


def _conversas_lembradas() -> dict:
    try:
        lembradas = json.loads(_ARQUIVO_CONVERSAS.read_text(encoding="utf-8"))
        return lembradas if isinstance(lembradas, dict) else {}
    except (OSError, ValueError):
        return {}


def lembrar_conversa(contato: str, conversa: str):
    """Guarda que, quando o usuário diz contato, a conversa certa é esta"""
    lembradas = _conversas_lembradas()
    lembradas[_normalizar(contato)] = conversa
    try:
        _ARQUIVO_CONVERSAS.write_text(json.dumps(lembradas, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        print(f"[WhatsApp] Não consegui guardar o nome da conversa: {e}")


def _e_a_conversa_do(contato: str, titulo: str) -> bool:
    if _normalizar(titulo) == _normalizar(contato):
        return True
    lembrada = _conversas_lembradas().get(_normalizar(contato))
    # Compara o nome exato: "Ana 🌻" e "Ana 🐱" podem ser pessoas diferentes
    return lembrada is not None and _mesmo_texto(lembrada, titulo)


# ------------------------------------------------------------------
# Passos na janela
# ------------------------------------------------------------------

def _campo_de_busca(janela) -> Campo | None:
    campo = janela.campo_em_foco()
    # No topo da janela; o campo de mensagem fica embaixo, e um Enter nele enviaria
    return campo if campo and campo.altura < 0.4 else None


def _campo_de_mensagem(janela, com_cabecalho: bool = False) -> Campo | None:
    campo = janela.campo_em_foco(com_cabecalho)
    return campo if campo and campo.altura > 0.6 else None


def _abrir_conversa(janela, contato: str) -> str:
    """Abre a conversa pela busca e devolve o nome dela, que pode não ser o do contato"""
    if not janela.mostrar():
        raise _Parar("Não consegui abrir o WhatsApp. Verifique se ele está instalado.")

    janela.teclar("ctrl+f")
    if not esperar(lambda: _campo_de_busca(janela), 4):
        print("[WhatsApp] Parei: a busca não recebeu o cursor")
        raise _Parar(_NAO_CONFERI)
    janela.teclar("ctrl+a")
    janela.colar(contato)

    def _busca_preenchida():
        campo = _campo_de_busca(janela)
        return campo and _mesmo_texto(campo.texto, contato)
    if not esperar(_busca_preenchida, 3):
        print("[WhatsApp] Parei: o contato não apareceu na busca")
        raise _Parar(_NAO_CONFERI)

    esperar(lambda: False, _ESPERA_BUSCA)
    if not _busca_preenchida():
        raise _Parar(_NAO_CONFERI)
    janela.teclar("enter")
    if not esperar(lambda: _campo_de_mensagem(janela), 3) and _campo_de_busca(janela):
        # O Enter não abriu o primeiro resultado: escolhe com a seta
        janela.teclar("down")
        esperar(lambda: False, 0.5)
        # Num campo de mensagem, este Enter enviaria um rascunho
        if not _campo_de_mensagem(janela):
            janela.teclar("enter")
    if not esperar(lambda: _campo_de_mensagem(janela), 4):
        print("[WhatsApp] Parei: nenhuma conversa recebeu o cursor depois da busca")
        raise _Parar(f"Não achei uma conversa com {contato} no WhatsApp. Não enviei nada.")

    def _titulo():
        campo = _campo_de_mensagem(janela, com_cabecalho=True)
        return campo and _titulo_da_conversa(campo, contato)
    titulo = esperar(_titulo, 3)
    if not titulo:
        # O contato pode estar salvo com outro nome; quem chama pergunta ao usuário
        campo = _campo_de_mensagem(janela)
        titulo = campo and _nome_no_campo(campo)
    if not titulo:
        print("[WhatsApp] Parei: o nome da conversa aberta não confere com o contato")
        raise _Parar(f"Não consegui confirmar que a conversa aberta é com {contato}. Não enviei nada.")
    return titulo


def _escrever(janela, mensagem: str):
    janela.colar(mensagem)

    def _escrita():
        campo = _campo_de_mensagem(janela)
        return campo and _mesmo_texto(campo.texto, mensagem)
    if not esperar(_escrita, 3):
        # Inclui o caso de já haver um rascunho no campo: desfaz só o que foi colado
        campo = _campo_de_mensagem(janela)
        if campo:
            print(f"[WhatsApp] Parei: o campo tem {len(campo.texto)} letras e a mensagem, {len(mensagem)}")
            janela.teclar("ctrl+z")
        raise _Parar("O campo de mensagem não ficou só com o seu texto. Pode haver um rascunho "
                     "nessa conversa. Não enviei nada.")


def _enviar_escrita(janela, mensagem: str):
    janela.teclar("enter")

    def _saiu():
        campo = _campo_de_mensagem(janela)
        return campo and not _mesmo_texto(campo.texto, mensagem)
    if not esperar(_saiu, 3):
        raise _Parar("Escrevi a mensagem, mas não consegui confirmar o envio. Confira no WhatsApp.")


# ------------------------------------------------------------------
# API pública
# ------------------------------------------------------------------

def _enviar(contato: str, mensagem: str) -> dict:
    print(f"[WhatsApp] Enviando para '{contato}'")
    with JanelaWhatsApp() as janela:
        titulo = _abrir_conversa(janela, contato)
        if not _e_a_conversa_do(contato, titulo):
            # "João" pode ter aberto "João Pedro", ou a conversa de outra pessoa
            return {"sucesso": False, "confirmar": titulo,
                    "mensagem": f"A conversa que abriu se chama {titulo}. É para ela que eu envio?"}
        _escrever(janela, mensagem)
        _enviar_escrita(janela, mensagem)
    return {"sucesso": True, "mensagem": f"Mensagem enviada para {titulo}"}


def _abrir() -> dict:
    with JanelaWhatsApp(manter_aberta=True) as janela:
        if janela.mostrar():
            return {"sucesso": True, "mensagem": "WhatsApp aberto"}
    return {"sucesso": False, "mensagem": "Não consegui abrir o WhatsApp. Verifique a instalação."}


def _abrir_so_a_conversa(contato: str) -> dict:
    """Deixa a conversa na tela, sem escrever nada"""
    try:
        with JanelaWhatsApp(manter_aberta=True) as janela:
            titulo = _abrir_conversa(janela, contato)
    except _Parar:
        return {"sucesso": False, "mensagem": f"Não consegui abrir a conversa com {contato} no WhatsApp."}
    if _e_a_conversa_do(contato, titulo):
        return {"sucesso": True, "mensagem": f"Abri a conversa com {contato}."}
    return {"sucesso": True, "mensagem": f"Abri a conversa mais parecida, que se chama {titulo}."}


def controlar_whatsapp(acao: str, contato: str = None, mensagem: str = None, conversa: str = None) -> dict:
    """
    Além de "sucesso" e "mensagem", o resultado traz "confirmar" quando a
    conversa encontrada tem um nome diferente do pedido; nada foi enviado ainda.
    """
    try:
        if acao == "enviar":
            if not contato:
                return {"sucesso": False, "mensagem": "Informe o nome do contato"}
            if not mensagem:
                return {"sucesso": False, "mensagem": "Qual mensagem você quer enviar?"}
            return _enviar(contato, mensagem)
        if acao == "abrir_conversa":
            return _abrir_so_a_conversa(contato)
        if acao == "lembrar_conversa":
            lembrar_conversa(contato, conversa)
            return {"sucesso": True, "mensagem": ""}
        if acao == "abrir":
            return _abrir()
    except _Parar as e:
        return {"sucesso": False, "mensagem": str(e)}
    except Exception as e:
        print(f"[WhatsApp] Erro: {type(e).__name__}: {e}")
        return {"sucesso": False, "mensagem": "Deu um erro no WhatsApp. Confira se a mensagem foi enviada."}
    return {"sucesso": False, "mensagem": f"Ação '{acao}' não reconhecida"}


# ------------------------------------------------------------------
# Teste sem envio
# ------------------------------------------------------------------

def _testar(contato: str) -> str | None:
    """
    Abre a conversa, escreve um texto e o apaga, sem apertar Enter. Devolve o
    nome da conversa se ela precisar de confirmação; nesse caso, não escreve.
    """
    with JanelaWhatsApp() as janela:
        titulo = _abrir_conversa(janela, contato)
        if not _e_a_conversa_do(contato, titulo):
            return titulo
        campo = _campo_de_mensagem(janela)
        if not campo or not _mesmo_texto(campo.texto, ""):
            raise _Parar("A conversa abriu, mas há um rascunho nela. Não escrevi nada.")
        _escrever(janela, "teste")
        janela.teclar("ctrl+z")

        def _apagado():
            campo = _campo_de_mensagem(janela)
            return campo and _mesmo_texto(campo.texto, "")
        if not esperar(_apagado, 2):
            raise _Parar('Escrevi "teste" na conversa, mas não consegui apagar. Apague antes de usar.')
    return None


def _main(argumentos: list[str]):
    if len(argumentos) != 1:
        raise SystemExit('Uso: python -m services.whatsapp_service "Nome do contato"')
    contato, = argumentos
    # Emojis no nome não podem interromper o teste em um terminal antigo
    sys.stdout.reconfigure(errors="replace")
    try:
        titulo = _testar(contato)
        if titulo:
            try:
                resposta = input(f"A conversa que abriu se chama {titulo!r}. É a pessoa certa? (s/n) ")
            except EOFError:
                resposta = ""
            if resposta.strip().lower() not in ("s", "sim"):
                raise SystemExit("Parei aqui. Nada foi enviado.")
            lembrar_conversa(contato, titulo)
            if _testar(contato):
                raise _Parar("Na segunda vez, abriu outra conversa.")
    except _Parar as erro:
        raise SystemExit(f"Não funcionou: {erro}")
    print("Tudo certo: abri a conversa, escrevi e apaguei um texto. Nada foi enviado.")


if __name__ == "__main__":
    _main(sys.argv[1:])
