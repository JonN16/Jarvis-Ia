"""
Obsidian Service - Integração profissional com Obsidian
Criação, busca, edição e aprendizado de notas no vault
"""

import os
import re
import json
from datetime import datetime
from pathlib import Path


# ------------------------------------------------------------------
# Configuração do Vault
# ------------------------------------------------------------------

_VAULT_PATH_CACHE = None

_VAULT_SEARCH_PATHS = [
    Path.home() / "Documents" / "Obsidian Vault",
    Path.home() / "OneDrive" / "Obsidian Vault",
    Path.home() / "Obsidian Vault",
    Path.home() / "Documents" / "Notas",
    Path.home() / "Desktop" / "Obsidian Vault",
]

# Pasta onde o Jarvis armazena seus aprendizados dentro do vault
_JARVIS_FOLDER = "_jarvis"


def get_vault_path() -> Path:
    """
    Retorna o caminho do vault do Obsidian.
    Procura nos locais mais comuns; usa o primeiro que existir.
    Pode ser sobrescrito pela variável de ambiente OBSIDIAN_VAULT_PATH.
    """
    global _VAULT_PATH_CACHE
    if _VAULT_PATH_CACHE:
        return _VAULT_PATH_CACHE

    # Variável de ambiente tem prioridade
    env_path = os.getenv("OBSIDIAN_VAULT_PATH")
    if env_path:
        _VAULT_PATH_CACHE = Path(env_path)
        return _VAULT_PATH_CACHE

    for path in _VAULT_SEARCH_PATHS:
        if path.exists():
            _VAULT_PATH_CACHE = path
            return _VAULT_PATH_CACHE

    # Fallback: cria o vault padrão
    _VAULT_PATH_CACHE = _VAULT_SEARCH_PATHS[0]
    return _VAULT_PATH_CACHE


def _sanitize_filename(titulo: str) -> str:
    """Remove caracteres inválidos para nome de arquivo"""
    return re.sub(r'[<>:"/\\|?*\n\r]', "", titulo).strip()


def _ensure_dir(path: Path):
    """Cria diretório se não existir"""
    path.mkdir(parents=True, exist_ok=True)


def _format_timestamp() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


# ------------------------------------------------------------------
# CRUD de Notas
# ------------------------------------------------------------------

def criar_nota(titulo: str, conteudo: str = "", tags: list = None, pasta: str = "") -> tuple:
    """
    Cria uma nova nota no vault.

    Args:
        titulo:   Título da nota
        conteudo: Corpo da nota (Markdown)
        tags:     Lista de tags Obsidian (ex: ["jarvis", "lembrete"])
        pasta:    Subpasta dentro do vault (ex: "Projetos")

    Returns:
        (bool, str): sucesso, mensagem
    """
    vault = get_vault_path()
    destino = vault / pasta if pasta else vault
    _ensure_dir(destino)

    caminho = destino / (_sanitize_filename(titulo) + ".md")

    if caminho.exists():
        return False, f"Nota '{titulo}' já existe em '{destino}'"

    # Frontmatter YAML
    frontmatter_tags = ""
    if tags:
        tag_list = "\n".join(f"  - {t}" for t in tags)
        frontmatter_tags = f"tags:\n{tag_list}\n"

    texto = (
        f"---\n"
        f"criado: {_format_timestamp()}\n"
        f"{frontmatter_tags}"
        f"---\n\n"
        f"# {titulo}\n\n"
        f"{conteudo}\n"
    )

    try:
        caminho.write_text(texto, encoding="utf-8")
        return True, f"Nota '{titulo}' criada em '{destino}'"
    except Exception as e:
        return False, f"Erro ao criar nota: {e}"


# ------------------------------------------------------------------
# Busca
# ------------------------------------------------------------------

def buscar_notas(termo: str, pasta: str = "", max_resultados: int = 10) -> list:
    """
    Busca notas cujo título OU conteúdo contenha o termo.

    Returns:
        list[dict]: [{"titulo": str, "caminho": str, "trecho": str}, ...]
    """
    vault = get_vault_path()
    base = vault / pasta if pasta else vault
    termo_lower = termo.lower()
    resultados = []

    for caminho in base.rglob("*.md"):
        try:
            conteudo = caminho.read_text(encoding="utf-8")
        except Exception:
            continue

        if termo_lower in conteudo.lower():
            # Extrai um trecho com contexto
            idx = conteudo.lower().find(termo_lower)
            inicio = max(0, idx - 60)
            fim = min(len(conteudo), idx + 80)
            trecho = "..." + conteudo[inicio:fim].replace("\n", " ") + "..."

            resultados.append({
                "titulo": caminho.stem,
                "caminho": str(caminho.relative_to(vault)),
                "trecho": trecho,
            })

        if len(resultados) >= max_resultados:
            break

    return resultados


# ------------------------------------------------------------------
# Sistema de Aprendizado do Jarvis
# ------------------------------------------------------------------

def _jarvis_path(tipo: str) -> Path:
    """Retorna o path do arquivo de aprendizado para um tipo"""
    pasta = get_vault_path() / _JARVIS_FOLDER
    _ensure_dir(pasta)
    return pasta / (_sanitize_filename(tipo) + ".md")


def aprender_informacao(tipo: str, conteudo: str) -> tuple:
    """
    Registra uma informação aprendida pelo Jarvis.

    Args:
        tipo:     Categoria (ex: "preferencia", "fato", "lembrete")
        conteudo: Informação a registrar

    Returns:
        (bool, str)
    """
    caminho = _jarvis_path(tipo)
    now = _format_timestamp()

    try:
        if not caminho.exists():
            caminho.write_text(
                f"# {tipo.title()}\n\n*Informações registradas pelo Jarvis*\n\n",
                encoding="utf-8",
            )

        with caminho.open("a", encoding="utf-8") as f:
            f.write(f"- [{now}] {conteudo}\n")

        return True, f"Registrei: {conteudo}"
    except Exception as e:
        return False, f"Erro ao aprender informação: {e}"


def buscar_aprendizado(tipo: str = None, termo: str = None) -> list:
    """
    Busca informações aprendidas pelo Jarvis.

    Args:
        tipo:  Filtra por categoria
        termo: Filtra pelo conteúdo

    Returns:
        list[str]: entradas encontradas
    """
    pasta = get_vault_path() / _JARVIS_FOLDER
    if not pasta.exists():
        return []

    def _extrair_entradas(caminho: Path, filtro: str = None) -> list:
        linhas = []
        try:
            for linha in caminho.read_text(encoding="utf-8").splitlines():
                if linha.startswith("- ["):
                    partes = linha.split("] ", 1)
                    entrada = partes[1].strip() if len(partes) > 1 else linha
                    if filtro is None or filtro.lower() in entrada.lower():
                        linhas.append(entrada)
        except Exception:
            pass
        return linhas

    if tipo:
        return _extrair_entradas(_jarvis_path(tipo), filtro=termo)

    # Busca em todos os arquivos
    resultados = []
    for arq in sorted(pasta.glob("*.md")):
        resultados.extend(_extrair_entradas(arq, filtro=termo))
    return resultados


# ------------------------------------------------------------------
# Preferências do Usuário
# ------------------------------------------------------------------

def _prefs_path(usuario: str) -> Path:
    pasta = get_vault_path() / _JARVIS_FOLDER
    _ensure_dir(pasta)
    return pasta / f"prefs_{_sanitize_filename(usuario.lower())}.json"


def salvar_preferencia(usuario: str, chave: str, valor: str) -> bool:
    """
    Salva (ou atualiza) uma preferência do usuário em JSON.

    Returns:
        bool: sucesso
    """
    caminho = _prefs_path(usuario)

    # Carrega existente ou começa vazio
    prefs = {}
    if caminho.exists():
        try:
            prefs = json.loads(caminho.read_text(encoding="utf-8"))
        except Exception:
            prefs = {}

    prefs[chave.lower()] = {
        "valor": valor,
        "atualizado": _format_timestamp(),
    }

    try:
        caminho.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def lembrar_preferencia(usuario: str, chave: str = None) -> dict:
    """
    Recupera preferências do usuário.

    Args:
        usuario: Nome do usuário
        chave:   Chave específica (None = retorna todas)

    Returns:
        dict: {chave: valor} ou {chave: {valor, atualizado}}
    """
    caminho = _prefs_path(usuario)
    if not caminho.exists():
        return {}

    try:
        prefs = json.loads(caminho.read_text(encoding="utf-8"))
    except Exception:
        return {}

    if chave:
        entrada = prefs.get(chave.lower(), {})
        return {chave: entrada.get("valor", "")} if entrada else {}

    # Retorna mapa simples {chave: valor}
    return {k: v.get("valor", "") for k, v in prefs.items()}
