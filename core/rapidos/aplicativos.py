"""Abrir e fechar aplicativos"""

import re
import unicodedata

from core.comandos import extrair_app
from core.rapidos.respostas import abrir_e_avisar, dizer
from services.app_finder import abrir_app
from services.windows_service import controlar_janela, encerrar_processo_janela


# Mapeia nomes amigáveis → nome do processo (sem .exe)
_PROCESSOS = {
    "explorador de arquivos": "explorer",
    "explorador": "explorer",
    "files": "explorer",
    "arquivos": "explorer",
    "chrome": "chrome",
    "navegador": "chrome",
    "opera gx": "opera",
    "opera": "opera",
    "firefox": "firefox",
    "edge": "msedge",
    "spotify": "spotify",
    "discord": "discord",
    "vscode": "code",
    "visual studio code": "code",
    "notepad": "notepad",
    "bloco de notas": "notepad",
    "obsidian": "obsidian",
    "paint": "mspaint",
    "calculadora": "calculator",
    "calculator": "calculator",
    "teams": "teams",
    "zoom": "zoom",
    "steam": "steam",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "vlc": "vlc",
    "telegram": "telegram",
    "whatsapp": "whatsapp",
}


_NAO_SAO_NOME = {"jarvis", "fechar", "fecha", "feche", "encerrar", "encerra", "o", "a", "do", "da",
                 "janela", "app", "aplicativo", "programa"}


def _sem_acentos(texto):
    """Troca "ópera" por "opera", por exemplo"""
    separado = unicodedata.normalize("NFD", texto)
    return "".join(c for c in separado if unicodedata.category(c) != "Mn").lower()


def fechar_app(comando, texto):
    """Encerra um aplicativo, ou fecha a janela ativa se nenhum for citado"""
    _GATILHOS_FECHAR = ["fechar ", "fecha ", "feche ", "encerrar o ", "encerra o ",
                        "fechar o ", "fecha o ", "feche o "]
    _cmd_norm = _sem_acentos(texto)

    if any(g in _cmd_norm for g in _GATILHOS_FECHAR):
        # Palavras inteiras: tirar só "o " também cortaria o fim de "bloco"
        _app_fechar = " ".join(p for p in re.findall(r"[^\s.,!?]+", _cmd_norm) if p not in _NAO_SAO_NOME)

        _nome_processo = _PROCESSOS.get(_app_fechar, _app_fechar) if _app_fechar else None

        if not _app_fechar or _app_fechar in ("", "gx"):
            # "fechar janela" sem nome → fecha janela ativa
            r = controlar_janela("fechar", None)
        else:
            # Para apps: mata o processo diretamente (nunca fecha pela janela para evitar fechar aba errada)
            sucesso, msg = encerrar_processo_janela(_nome_processo or _app_fechar)
            r = {"sucesso": sucesso, "mensagem": msg}
        return dizer(r["mensagem"])


def abrir_app_conhecido(comando, texto):
    """Aplicativos com nomes que as pessoas dizem de vários jeitos"""
    # Antes do VS Code, que atende qualquer frase com "code"
    if extrair_app(texto) == "Claude Code":
        return abrir_e_avisar("claude code", "Claude Code")
    if "discord" in texto:
        return abrir_e_avisar("discord", "Discord")
    if any(w in texto for w in ["chrome", "navegador", "browser"]):
        return abrir_e_avisar("chrome", "Chrome")
    if any(w in texto for w in ["vscode", "visual studio", "code"]):
        return abrir_e_avisar("vscode", "Visual Studio Code")
    if any(w in texto for w in ["calc", "calculadora"]):
        return abrir_e_avisar("calculator", "Calculadora")
    if any(w in texto for w in ["notepad", "bloco de notas"]):
        return abrir_e_avisar("notepad", "Notepad")
    if any(w in texto for w in ["explorer", "arquivos", "files"]):
        return abrir_e_avisar("explorer", "Explorador de Arquivos")
    if any(w in texto for w in ["paint", "pintura"]):
        return abrir_e_avisar("paint", "Paint")


def abrir_outro_app(comando, texto):
    """Qualquer outro aplicativo, pelo nome"""
    # Se não achar, a IA ainda pode reconhecer um site ou um nome mal transcrito
    app = extrair_app(texto)
    if app and abrir_app(app):
        return dizer(f"Abrindo {app}")
