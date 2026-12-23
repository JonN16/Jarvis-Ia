"""Notas do Obsidian"""

import re

from core.rapidos.respostas import abrir_e_avisar, dizer
from services.app_finder import abrir_app
from services.obsidian_service import buscar_notas, criar_nota


_RE_OBSIDIAN = re.compile(r"(?:\b(?:no|do|pelo) )?obsidian")


def extrair_titulo_nota(comando):
    comando_lower = comando.lower()
    for trigger in ["criar nota", "nova nota", "criar", "fazer nota"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            for palavra in ["a ", "o ", "uma ", "um ", "de ", "do ", "da ", "sobre ", "no ", "na ", "para "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            depois = _RE_OBSIDIAN.sub("", depois).replace("jarvis", "").strip()
            if depois and len(depois) > 2:
                return depois.title()
    return None


def extrair_termo_busca(comando):
    comando_lower = comando.lower()
    for trigger in ["buscar", "procurar", "achar", "abrir nota"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            for palavra in ["por ", "a ", "o ", "uma ", "um ", "de ", "do ", "da ", "sobre ", "no ", "na "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            depois = _RE_OBSIDIAN.sub("", depois).replace("jarvis", "").replace("notas", "").strip()
            if depois and len(depois) > 1:
                return depois
    return None


def usar_obsidian(comando, texto):
    """Abre o Obsidian, cria ou busca notas"""
    if "obsidian" in texto:
        if any(w in texto for w in ["abrir", "iniciar", "entrar"]):
            return abrir_e_avisar("obsidian", "Obsidian")
        if any(w in texto for w in ["nova nota", "criar nota", "criar"]):
            titulo = extrair_titulo_nota(comando)
            if titulo:
                sucesso, msg = criar_nota(titulo)
                if sucesso:
                    abrir_app("obsidian")
                    return dizer(f"Nota '{titulo}' criada!")
                return dizer(msg)
            return abrir_e_avisar("obsidian", "Obsidian para criar nova nota")
        if any(w in texto for w in ["buscar", "procurar", "achar", "abrir nota"]):
            termo = extrair_termo_busca(comando)
            if termo:
                resultados = buscar_notas(termo)
                qtd = len(resultados)
                msg = f"Encontradas {qtd} nota(s) sobre '{termo}'" if qtd else f"Nenhuma nota encontrada sobre '{termo}'"
                return dizer(msg)
        return abrir_e_avisar("obsidian", "Obsidian")
