"""Janelas do Windows"""

from core.rapidos.respostas import dizer
from services.windows_service import controlar_janela


def _extrair_app_janela(cmd):
    remover = ["minimizar", "maximizar", "restaurar", "fechar", "abrir", "focar",
               "trocar para", "mudar para", "ir para", "a janela", "o app",
               "o aplicativo", "janela do", "app do", "a aba", "a tela",
               "forçar", "forçado", "encerrar", "matar", "forcar"]
    resultado = cmd
    for r in remover:
        resultado = resultado.replace(r, "")
    return resultado.strip().strip(".,!? ") or None


def organizar_janelas(comando, texto):
    """Minimizar, maximizar, alternar, listar e abrir telas do Windows"""
    if any(w in texto for w in ["minimizar", "minimiza"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("minimizar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["maximizar", "maximiza"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("maximizar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["restaurar janela", "restaura janela", "tamanho normal"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("restaurar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["fechar janela", "fecha janela", "fechar o app",
                                "fechar a janela", "fechar app", "fecha app"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("fechar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["alt tab", "próxima janela", "proxima janela",
                                "trocar janela", "alternar janela"]):
        r = controlar_janela("alternar")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["minimizar tudo", "minimiza tudo",
                                "mostrar area de trabalho", "mostrar área de trabalho",
                                "área de trabalho", "area de trabalho"]):
        r = controlar_janela("minimizar_tudo")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["quais apps estão abertos", "quais janelas estão abertas",
                                "o que está aberto", "apps abertos", "janelas abertas",
                                "o que tenho aberto", "listar janelas", "listar apps",
                                "mostrar aplicativos", "mostrar apps", "mostrar janelas",
                                "aplicativos abertos", "quais programas", "programas abertos"]):
        r = controlar_janela("listar")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["forçar fechar", "forçar encerrar", "matar processo",
                                "forcar fechar", "forcar encerrar"]):
        app = _extrair_app_janela(texto)
        r = controlar_janela("encerrar", app)
        return dizer(r["mensagem"])

    if any(w in texto for w in ["configurações do windows", "configuracoes do windows",
                                "abrir configurações", "abrir configuracoes"]):
        r = controlar_janela("configuracoes")
        return dizer(r["mensagem"])

    if any(w in texto for w in ["gerenciador de tarefas", "task manager"]):
        r = controlar_janela("gerenciador_tarefas")
        return dizer(r["mensagem"])
