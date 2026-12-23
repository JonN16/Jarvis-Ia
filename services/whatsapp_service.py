"""
Envia mensagens pelo aplicativo do WhatsApp no Windows.

Antes de enviar, confere qual conversa abriu e se o texto está no campo certo.
Na dúvida, não envia. Para testar sem enviar nada:
    python -m services.whatsapp_service "Nome do contato"
"""

import re
import unicodedata

from services.whatsapp_janela import Campo, JanelaWhatsApp, esperar

_ESPERA_BUSCA = 2.5  # segundos até os resultados aparecerem
_NAO_CONFERI = "Não consegui conferir a tela do WhatsApp, então não enviei nada."


class _Parar(Exception):
    """Interrompe o envio; a mensagem é dita ao usuário"""


def _normalizar(texto: str) -> str:
    """Tira acentos, emojis e pontuação: "Lepo Lepo ❤️" → "lepo lepo\""""
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))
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
    r"^(?:digite|digitar|escreva|type)\b.*? (?:para|to)(?: o grupo| group)? (.+)$", re.IGNORECASE)


def _titulo_da_conversa(campo: Campo, contato: str) -> str | None:
    """O nome da conversa aberta, ou None se ela não parece ser do contato"""
    m = _RE_NOME_DO_CAMPO.match(campo.nome)
    # Se o próprio campo diz de quem é a conversa, ele vale mais que o cabeçalho
    # "para o João": o artigo pode ser do WhatsApp ou parte do nome
    nomes = [re.sub(r"^[oa] ", "", m[1]), m[1]] if m else campo.cabecalho
    procurado = _normalizar(contato)
    for nome in nomes:
        if _normalizar(nome) == procurado:
            return nome
    for nome in nomes:
        if procurado and f" {procurado} " in f" {_normalizar(nome)} ":
            return nome
    return None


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
    """Abre a conversa pela busca e devolve o nome dela"""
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
        print("[WhatsApp] Parei: o nome da conversa aberta não confere com o contato")
        raise _Parar(f"Não consegui confirmar que a conversa aberta é com {contato}. Não enviei nada.")
    return titulo


def _escrever_e_enviar(janela, mensagem: str):
    janela.colar(mensagem)

    def _escrita():
        campo = _campo_de_mensagem(janela)
        return campo and _mesmo_texto(campo.texto, mensagem)
    if not esperar(_escrita, 3):
        # Inclui o caso de já haver um rascunho no campo: desfaz só o que foi colado
        if _campo_de_mensagem(janela):
            janela.teclar("ctrl+z")
        raise _Parar("O campo de mensagem não ficou só com o seu texto. Pode haver um rascunho "
                     "nessa conversa. Não enviei nada.")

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
        if _normalizar(titulo) != _normalizar(contato):
            # "João" pode ter aberto "João Pedro"
            return {"sucesso": False, "confirmar": titulo,
                    "mensagem": f"Achei a conversa {titulo}. É para ela que eu envio?"}
        _escrever_e_enviar(janela, mensagem)
    return {"sucesso": True, "mensagem": f"Mensagem enviada para {titulo}"}


def _abrir() -> dict:
    with JanelaWhatsApp(manter_aberta=True) as janela:
        if janela.mostrar():
            return {"sucesso": True, "mensagem": "WhatsApp aberto"}
    return {"sucesso": False, "mensagem": "Não consegui abrir o WhatsApp. Verifique a instalação."}


def controlar_whatsapp(acao: str, contato: str = None, mensagem: str = None) -> dict:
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
        if acao == "abrir":
            return _abrir()
    except _Parar as e:
        return {"sucesso": False, "mensagem": str(e)}
    except Exception as e:
        print(f"[WhatsApp] Erro: {type(e).__name__}: {e}")
        return {"sucesso": False, "mensagem": "Deu um erro no WhatsApp. Confira se a mensagem foi enviada."}
    return {"sucesso": False, "mensagem": f"Ação '{acao}' não reconhecida"}


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        sys.exit('Uso: python -m services.whatsapp_service "Nome do contato"')
    try:
        with JanelaWhatsApp() as _janela:
            print(f"Tudo certo: abri a conversa {_abrir_conversa(_janela, sys.argv[1])!r}. Nada foi enviado.")
    except _Parar as _erro:
        sys.exit(f"Não funcionou: {_erro}")
