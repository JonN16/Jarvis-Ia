"""
Lê os modos de modos.ini, um arquivo de texto que a pessoa edita no Bloco de
notas. É lido a cada uso, então a mudança vale sem reiniciar o Jarvis.
"""

import configparser
import os
import re
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from core.datas import extrair_duracao

ARQUIVO = Path(__file__).resolve().parent.parent / "modos.ini"

_MODELO = """\
# Modos do Jarvis. Diga "modo estudo" para ligar e "sair do modo estudo" para sair.
# Mude o que quiser, salve (Ctrl+S) e use: não precisa reiniciar o Jarvis.
#
# [nome do modo, outro jeito de dizer]
# abrir    = programas, separados por vírgula
# sites    = endereços, separados por vírgula
# playlist = nome de uma playlist sua no Spotify, o link dela, ou "curtidas"
# timer    = tempo até o aviso, como "50 minutos" ou "1 hora"
#
# Apague ou deixe vazia a linha que não quiser. Para criar um modo, copie um bloco.

[estudo, estudar, estudos]
abrir = claude
sites =
playlist = curtidas
timer = 50 minutos

[programação, programar, código]
abrir = vscode, claude
sites =
playlist = curtidas
timer =

[jogo, jogar, jogos]
abrir = discord
sites =
playlist =
timer =

[descanso, descansar, pausa]
abrir =
sites =
playlist = curtidas
timer = 15 minutos
"""


class ErroModos(Exception):
    """Falha com uma explicação pronta para ser falada"""


@dataclass
class Modo:
    nomes: list[str]
    abrir: list[str] = field(default_factory=list)
    sites: list[str] = field(default_factory=list)
    playlist: str = ""
    timer: timedelta | None = None
    # O que foi escrito no timer, quando não deu para entender
    timer_invalido: str = ""

    @property
    def nome(self) -> str:
        return self.nomes[0]


def _criar_se_faltar():
    if not ARQUIVO.exists():
        # Com BOM, para qualquer editor do Windows mostrar os acentos certos
        ARQUIVO.write_text(_MODELO, encoding="utf-8-sig")


def _separar(texto: str) -> list[str]:
    return [parte.strip() for parte in re.split(r"[,\n]", texto) if parte.strip()]


def _ler_timer(texto: str) -> timedelta | None:
    if texto.isdigit():
        texto += " minutos"
    return extrair_duracao(texto.lower(), exigir_prefixo=False)[0]


def _onde(erro: configparser.Error) -> str:
    linha = getattr(erro, "lineno", None)
    if not linha and getattr(erro, "errors", None):
        linha = erro.errors[0][0]
    return f" na linha {linha}" if linha else ""


def _ler_arquivo() -> str:
    _criar_se_faltar()
    conteudo = ARQUIVO.read_bytes()
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("cp1252", errors="replace")


def _nomes(titulo: str) -> list[str]:
    return [nome.lower() for nome in _separar(titulo)]


def carregar() -> list[Modo]:
    texto = _ler_arquivo()

    # default_section: sem isto, um modo chamado "DEFAULT" sumiria
    leitor = configparser.ConfigParser(interpolation=None, default_section="")
    try:
        leitor.read_string(texto)
    except configparser.Error as e:
        print(f"[Modos] Arquivo com erro: {e}")
        raise ErroModos(f"O arquivo dos modos tem um erro{_onde(e)}. Diga editar os modos para corrigir.") from e

    modos = []
    for titulo in leitor.sections():
        nomes = _nomes(titulo)
        if not nomes:
            continue
        bloco = leitor[titulo]
        escrito = bloco.get("timer", "").strip()
        timer = _ler_timer(escrito)
        modos.append(Modo(nomes, _separar(bloco.get("abrir", "")), _separar(bloco.get("sites", "")),
                          bloco.get("playlist", "").strip(), timer, "" if timer else escrito))
    return modos


def guardar(modo: Modo, campo: str, valor: str):
    """Troca só a linha de um campo do modo; o resto do arquivo fica como a pessoa deixou"""
    linhas = _ler_arquivo().splitlines()
    inicio = next(i for i, linha in enumerate(linhas)
                  if (m := re.match(r"\[(.+)\]", linha)) and _nomes(m[1]) == modo.nomes)
    nova = f"{campo} = {valor}".strip()
    for i in range(inicio + 1, len(linhas)):
        if linhas[i].startswith("["):
            break
        if re.match(rf"{campo}\s*[=:]", linhas[i], re.IGNORECASE):
            linhas[i] = nova
            # Linhas recuadas continuam o valor antigo
            while i + 1 < len(linhas) and re.match(r"\s+\S", linhas[i + 1]):
                del linhas[i + 1]
            break
    else:
        i = len(linhas)
    if nova not in linhas[inicio:i + 1]:
        linhas.insert(inicio + 1, nova)
    provisorio = ARQUIVO.with_suffix(".tmp")
    provisorio.write_text("\n".join(linhas) + "\n", encoding="utf-8-sig")
    os.replace(provisorio, ARQUIVO)


def abrir_arquivo() -> bool:
    """Abre modos.ini no Bloco de notas"""
    _criar_se_faltar()
    try:
        os.startfile(ARQUIVO)
        return True
    except OSError as e:
        print(f"[Modos] Não abri o arquivo: {e}")
        return False
