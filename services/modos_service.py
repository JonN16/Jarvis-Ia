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
# pasta    = caminho de uma pasta. Abre no VS Code, se o modo abrir o VS Code, ou no Explorador
# como     = nome de outro modo. O que faltar neste vem de lá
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

# Acrescentado também a um modos.ini que já existia, uma única vez
_MARCA_MATERIAS = "# Um modo por matéria"
_MATERIAS = f"""
{_MARCA_MATERIAS} (não apague esta linha). A playlist e o timer vêm do modo estudo, até você pôr outros aqui.
# Falta a pasta: troque o ? pelo caminho, como C:\\Users\\voce\\Documents\\estudos-c

[estrutura de dados, estudo de estrutura de dados, estudar estrutura de dados]
como = estudo
abrir = claude, vscode
pasta = ?
"""


class ErroModos(Exception):
    """Falha com uma explicação pronta para ser falada"""


PASTA_A_ESCOLHER = "?"


@dataclass
class Modo:
    nomes: list[str]
    abrir: list[str] = field(default_factory=list)
    sites: list[str] = field(default_factory=list)
    playlist: str = ""
    timer: timedelta | None = None
    # O que foi escrito no timer, quando não deu para entender
    timer_invalido: str = ""
    # Aberta no VS Code ou no Explorador; PASTA_A_ESCOLHER se ainda falta dizer qual
    pasta: str = ""

    @property
    def nome(self) -> str:
        return self.nomes[0]


def _criar_se_faltar():
    if not ARQUIVO.exists():
        # Com BOM, para qualquer editor do Windows mostrar os acentos certos
        ARQUIVO.write_text(_MODELO + _MATERIAS, encoding="utf-8-sig")


def _gravar(linhas: list[str]):
    provisorio = ARQUIVO.with_suffix(".tmp")
    provisorio.write_text("\n".join(linhas) + "\n", encoding="utf-8-sig")
    os.replace(provisorio, ARQUIVO)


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


def acrescentar_materias():
    """Põe os modos por matéria no arquivo de quem já usava os modos, sem mexer no resto"""
    try:
        texto = _ler_arquivo()
        if _MARCA_MATERIAS not in texto and "estrutura de dados" not in texto.lower():
            _gravar(texto.splitlines() + _MATERIAS.splitlines())
    except OSError as e:
        print(f"[Modos] Não acrescentei os modos por matéria: {e}")


def _campo(leitor, titulo: str, campo: str) -> str:
    """O valor do modo ou, se a linha não existe, o do modo citado em "como\""""
    vistos = set()
    while titulo and titulo not in vistos:
        vistos.add(titulo)
        if campo in leitor[titulo]:
            return leitor[titulo][campo].strip()
        base = leitor[titulo].get("como", "").strip().lower()
        titulo = next((t for t in leitor.sections() if base and base in _nomes(t)), None)
    return ""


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
        escrito = _campo(leitor, titulo, "timer")
        timer = _ler_timer(escrito)
        modos.append(Modo(nomes, _separar(_campo(leitor, titulo, "abrir")), _separar(_campo(leitor, titulo, "sites")),
                          _campo(leitor, titulo, "playlist"), timer, "" if timer else escrito,
                          _campo(leitor, titulo, "pasta").strip('"')))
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
    _gravar(linhas)


def criar(nomes: list[str], como: str = ""):
    """Um modo novo no fim do arquivo. Com como, ele faz o mesmo que o outro até ser mudado"""
    bloco = ["", f"[{', '.join(nomes)}]"] + ([f"como = {como}"] if como else [])
    _gravar(_ler_arquivo().rstrip().splitlines() + bloco)


def abrir_arquivo() -> bool:
    """Abre modos.ini no Bloco de notas"""
    _criar_se_faltar()
    try:
        os.startfile(ARQUIVO)
        return True
    except OSError as e:
        print(f"[Modos] Não abri o arquivo: {e}")
        return False
