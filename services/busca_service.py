"""
Pesquisa na internet pelo Tavily, que é gratuito e funciona sem conta nem chave.
A busca do próprio Gemini não entra no uso gratuito dos modelos atuais.
Só o texto da pesquisa é enviado. Se o Tavily falhar, tenta o Firecrawl, também
gratuito e sem conta. A Wikipédia é a última opção, e nunca para assuntos atuais.
A cotação de moedas vem do Banco Central, para não misturar valores de dias diferentes.
"""

import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv

ARQUIVO_ENV = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ARQUIVO_ENV)

_URL_TAVILY = "https://api.tavily.com/search"
_URL_FIRECRAWL = "https://api.firecrawl.dev/v2/search"
_URL_WIKIPEDIA = "https://pt.wikipedia.org/w/api.php"
_URL_COTACAO = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoMoedaPeriodo"
                "(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")
# As mais específicas primeiro: "dólar canadense" também contém "dólar"
_MOEDAS = [
    (r"d[óo]lar(?:es)? canadenses?", "Dólar canadense", "CAD"),
    (r"d[óo]lar(?:es)? australianos?", "Dólar australiano", "AUD"),
    (r"d[óo]lar(?:es)?", "Dólar americano", "USD"),
    (r"euros?", "Euro", "EUR"),
    (r"libras?(?: esterlinas?)?", "Libra esterlina", "GBP"),
    (r"ienes?", "Iene", "JPY"),
    (r"francos? su[íi]ços?", "Franco suíço", "CHF"),
]
# O que sobra ao tirar as moedas de uma pergunta só sobre a cotação
_RE_SO_COTACAO = re.compile(
    r"(?:cota[çc][ãa]o|cota[çc][õo]es|c[âa]mbio|valor|pre[çc]o|quanto|est[áa]|custa|vale|comercial|hoje|agora"
    r"|atual|reais|real|brasil|do|da|de|o|a|e|em|no|para|\W)*", re.IGNORECASE)
# O último jogo ou episódio pode ter sido há mais de uma semana
_RE_ULTIMO = re.compile(r"\b[úu]ltim[oa]\b", re.IGNORECASE)
_RE_IMAGEM = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_ESPERA = 10  # segundos
_TAMANHO = 800  # letras de cada resultado
# A Wikipédia recusa pedidos sem identificação do programa
_CABECALHO = {"User-Agent": "JarvisAssistente/1.0 (uso pessoal)"}


def _cotacoes(consulta: str) -> tuple[list[str], bool]:
    """Última cotação do Banco Central para as moedas citadas, e se a pergunta era só isso"""
    achados = []
    for padrao, nome, codigo in _MOEDAS:
        consulta, citada = re.subn(rf"\b{padrao}\b", " ", consulta, flags=re.IGNORECASE)
        if not citada:
            continue
        # Não há cotação em fins de semana e feriados
        inicio, fim = date.today() - timedelta(days=10), date.today()
        resposta = requests.get(_URL_COTACAO, timeout=_ESPERA, params={
            "@moeda": f"'{codigo}'", "@dataInicial": f"'{inicio:%m-%d-%Y}'",
            "@dataFinalCotacao": f"'{fim:%m-%d-%Y}'", "$format": "json"})
        resposta.raise_for_status()
        cotacoes = resposta.json()["value"]
        if cotacoes:
            ultima = max(cotacoes, key=lambda c: c["dataHoraCotacao"])
            quando = datetime.fromisoformat(ultima["dataHoraCotacao"][:19])
            valor = f"{ultima['cotacaoVenda']:.4f}".replace(".", ",")
            achados.append(f"- {nome}, cotação oficial mais recente do Banco Central (PTAX, venda), "
                           f"de {quando:%d/%m/%Y às %H:%M}: R$ {valor}")
    return achados, _RE_SO_COTACAO.fullmatch(consulta) is not None


def _resumir(titulo: str, endereco: str, data: str | None, texto: str) -> str:
    texto = " ".join(_RE_IMAGEM.sub(" ", texto).split())
    return f"- {titulo} ({endereco}, {data or 'sem data'}): {texto[:_TAMANHO]}"


def _tavily(consulta: str, periodo: str | None) -> list[str]:
    # A chave é opcional: com uma gratuita, o limite é de 1.000 pesquisas por mês
    chave = os.environ.get("TAVILY_API_KEY")
    acesso = {"Authorization": f"Bearer {chave}"} if chave else {"X-Tavily-Access-Mode": "keyless"}
    pedido = {"query": consulta, "country": "brazil", "max_results": 5, "include_published_date": True}
    if periodo:
        pedido["time_range"] = periodo
    resposta = requests.post(_URL_TAVILY, headers=acesso, timeout=_ESPERA, json=pedido)
    resposta.raise_for_status()
    return [_resumir(r["title"], r["url"], r.get("published_date"), r["content"])
            for r in resposta.json()["results"]]


def testar_chave(chave: str) -> None:
    """Faz uma pesquisa com a chave. Lança requests.HTTPError se o Tavily recusar"""
    requests.post(_URL_TAVILY, headers={"Authorization": f"Bearer {chave}"}, timeout=_ESPERA,
                  json={"query": "Brasil", "max_results": 1}).raise_for_status()


def _firecrawl(consulta: str, periodo: str | None) -> list[str]:
    """Sem chave, o limite é por dia"""
    pedido = {"query": consulta, "country": "BR", "limit": 5, "sources": ["web"]}
    if periodo:
        # Só as notícias vêm com data
        pedido["sources"] = ["news"]
        pedido["tbs"] = {"week": "qdr:w", "month": "qdr:m"}[periodo]
    resposta = requests.post(_URL_FIRECRAWL, timeout=_ESPERA, json=pedido)
    resposta.raise_for_status()
    dados = resposta.json()["data"]
    return [_resumir(r["title"], r["url"], r.get("date"), r.get("snippet") or r.get("description") or "")
            for r in (dados.get("news") or []) + (dados.get("web") or [])]


def _wikipedia(consulta: str, _periodo: None) -> list[str]:
    """Começo dos artigos que mais combinam com a pesquisa"""
    resposta = requests.get(_URL_WIKIPEDIA, headers=_CABECALHO, timeout=_ESPERA, params={
        "action": "query", "format": "json", "formatversion": 2,
        "generator": "search", "gsrsearch": consulta, "gsrlimit": 3,
        "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 3, "exchars": _TAMANHO})
    resposta.raise_for_status()
    paginas = sorted(resposta.json().get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
    return [f"- {p['title']} (Wikipédia): {' '.join(p['extract'].split())}"
            for p in paginas if p.get("extract")]


def pesquisar(consulta: str, recente=False) -> str | None:
    """
    Texto com o que foi achado, para a IA ler. Vazio se não houver nada; None se
    a busca falhar. recente=True procura só o que saiu na última semana ou, se não
    houver nada, no último mês.
    """
    cotacoes = []
    try:
        cotacoes, so_cotacao = _cotacoes(consulta)
        if cotacoes and so_cotacao:
            return "\n".join(cotacoes)
    except (requests.RequestException, KeyError, ValueError) as e:
        print(f"[Busca] Banco Central falhou: {e}")

    fontes = [("Tavily", _tavily), ("Firecrawl", _firecrawl)]
    if not recente:
        # Os artigos da Wikipédia não dizem de quando é a informação
        fontes.append(("Wikipédia", _wikipedia))
    periodos = [None]
    if recente:
        periodos = ["month"] if _RE_ULTIMO.search(consulta) else ["week", "month"]
    respondeu = False
    for nome, buscar in fontes:
        try:
            for periodo in periodos:
                achados = buscar(consulta, periodo)
                if achados:
                    return "\n".join(cotacoes + achados)
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"[Busca] {nome} falhou: {e}")
            continue
        respondeu = True
    return "\n".join(cotacoes) if cotacoes or respondeu else None
