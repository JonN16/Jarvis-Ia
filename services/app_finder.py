"""
App Finder - Abre aplicativos pelo nome.
Ordem de busca: apps do scanner (config.APPS) → Menu Iniciar → PATH.
O PATH fica por último porque pode ter um programa de terminal com o mesmo nome
do aplicativo, como "claude".
"""

import json
import os
import shutil
import subprocess
import unicodedata

from config import APPS

# Segundo nome a tentar, para apps do Windows que o scanner não registra ou
# que aparecem com outro nome no Menu Iniciar em português
_OUTRO_NOME = {
    "calculator": "calc",
    "calculadora": "calc",
    "notepad": "bloco de notas",
    "bloco de notas": "notepad",
    "paint": "mspaint",
    "vscode": "visual studio code",
}

# Programas de terminal: ficam só no PATH, com um comando diferente do nome
_DE_TERMINAL = {"claude code": "claude"}

# Menu Iniciar em memória: {nome: AppID}. Carregado na primeira vez que faz falta
_menu_iniciar: dict | None = None


def _normalizar(texto: str) -> str:
    """Remove acentos, lowercasa e junta espaços repetidos."""
    sem_acento = ''.join(
        c for c in unicodedata.normalize('NFD', texto.lower())
        if unicodedata.category(c) != 'Mn'
    )
    return " ".join(sem_acento.split())


def _procurar(nome: str, apps: dict) -> str | None:
    """
    Procura o app pelo nome exato ou, se não houver, pelo menor nome que tenha
    todas as palavras ditas ("opera" acha "opera gx"). Uma palavra em comum não
    basta: "microsoft word" não pode abrir o "microsoft edge".
    """
    nomes = {_normalizar(chave): alvo for chave, alvo in apps.items()}
    if nome in nomes:
        return nomes[nome]

    palavras = set(nome.split())
    candidatos = [chave for chave in nomes if palavras and palavras <= set(chave.split())]
    return nomes[min(candidatos, key=len)] if candidatos else None


def _listar_menu_iniciar() -> dict:
    """
    Lista o que aparece no Menu Iniciar, com os apps da Microsoft Store, que o
    scanner não enxerga porque não têm um .exe acessível.
    """
    global _menu_iniciar
    if _menu_iniciar is not None:
        return _menu_iniciar
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
             "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name, AppID)"],
            capture_output=True, encoding="utf-8", timeout=15, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        apps = {
            app["Name"]: f"shell:AppsFolder\\{app['AppID']}"
            for app in json.loads(saida.lstrip("\ufeff"))
            if not _normalizar(app["Name"]).startswith(("uninstall", "desinstalar"))
        }
    except Exception as e:
        # Não guarda a falha, para tentar de novo no próximo pedido
        print(f"[AppFinder] Aviso: Menu Iniciar não lido: {e}")
        return {}
    _menu_iniciar = apps
    return apps


def _executar(alvo: str) -> bool:
    """
    Pede ao Windows para abrir o alvo. Diferente de Popen(shell=True), que
    sempre parece dar certo, startfile gera erro quando o alvo não existe.
    """
    try:
        os.startfile(alvo)
        return True
    except OSError as e:
        print(f"[AppFinder] Não abriu {alvo}: {e}")
        return False


def _alvos(nome: str):
    """Onde o aplicativo pode estar, do lugar mais ao menos confiável: (origem, alvo)"""
    nome_norm = _normalizar(nome)
    if not nome_norm:
        return
    nomes = [nome_norm]
    if nome_norm in _OUTRO_NOME:
        nomes.append(_OUTRO_NOME[nome_norm])

    buscas = [
        ("scanner", lambda n: _procurar(n, APPS)),
        ("Menu Iniciar", lambda n: _procurar(n, _listar_menu_iniciar())),
        ("PATH", lambda n: shutil.which(n) or shutil.which(n.replace(" ", ""))),
    ]
    if nome_norm in _DE_TERMINAL:
        buscas, nomes = buscas[-1:], [_DE_TERMINAL[nome_norm]]
    for origem, buscar in buscas:
        for tentativa in nomes:
            alvo = buscar(tentativa)
            if alvo:
                yield origem, alvo


def _achar_vscode() -> str | None:
    """O programa em si: o atalho do Menu Iniciar não aceita uma pasta"""
    candidatos = [os.path.join(os.environ.get(variavel, ""), *resto, "Microsoft VS Code", "Code.exe")
                  for variavel, resto in (("LOCALAPPDATA", ["Programs"]), ("PROGRAMFILES", []))]
    comando = shutil.which("code")
    if comando:
        # O comando "code" fica em bin, ao lado do programa
        candidatos.append(os.path.join(os.path.dirname(os.path.dirname(comando)), "Code.exe"))
    return next((c for c in candidatos if os.path.isfile(c)), None)


def abrir_no_vscode(pasta: str) -> bool:
    programa = _achar_vscode()
    if not programa:
        print("[AppFinder] ❌ Não encontrei o Code.exe")
        return False
    try:
        subprocess.Popen([programa, pasta])
        return True
    except OSError as e:
        print(f"[AppFinder] Não abriu o VS Code: {e}")
        return False


def abrir_pasta(pasta: str) -> bool:
    return _executar(pasta)


def existe_app(nome: str) -> bool:
    """Se há um aplicativo com esse nome, sem abri-lo"""
    return next(_alvos(nome), None) is not None


def abrir_app(nome: str) -> bool:
    """
    Abre um aplicativo pelo nome. Se ele já estiver aberto, abrir de novo
    costuma trazer a janela para a frente.

    Retorna True só se o Windows aceitou abrir; False se não achou ou falhou.
    """
    if not _normalizar(nome):
        return False
    for origem, alvo in _alvos(nome):
        if _executar(alvo):
            print(f"[AppFinder] ✅ Via {origem}: {nome} → {alvo}")
            return True

    print(f"[AppFinder] ❌ Não encontrei '{nome}'")
    return False
