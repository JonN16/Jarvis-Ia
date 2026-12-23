"""
Pesquisa na internet pelo Tavily, que é gratuito e funciona sem conta nem chave.
A busca do próprio Gemini não entra no uso gratuito dos modelos atuais.
Só o texto da pesquisa é enviado. Se o Tavily falhar, tenta a Wikipédia.
"""

import os

import requests

_URL_TAVILY = "https://api.tavily.com/search"
_URL_WIKIPEDIA = "https://pt.wikipedia.org/w/api.php"
_ESPERA = 10  # segundos
_TAMANHO = 800  # letras de cada resultado
# A Wikipédia recusa pedidos sem identificação do programa
_CABECALHO = {"User-Agent": "JarvisAssistente/1.0 (uso pessoal)"}


def _tavily(consulta: str) -> list[str]:
    # A chave é opcional: com uma gratuita, o limite é de 1.000 pesquisas por mês
    chave = os.environ.get("TAVILY_API_KEY")
    acesso = {"Authorization": f"Bearer {chave}"} if chave else {"X-Tavily-Access-Mode": "keyless"}
    resposta = requests.post(_URL_TAVILY, headers=acesso, timeout=_ESPERA, json={
        "query": consulta, "country": "brazil", "max_results": 5, "include_published_date": True})
    resposta.raise_for_status()
    return [
        f"- {r['title']} ({r['url']}, {r.get('published_date') or 'sem data'}): "
        + " ".join(r["content"].split())[:_TAMANHO]
        for r in resposta.json()["results"]
    ]


def _wikipedia(consulta: str) -> list[str]:
    """Começo dos artigos que mais combinam com a pesquisa"""
    resposta = requests.get(_URL_WIKIPEDIA, headers=_CABECALHO, timeout=_ESPERA, params={
        "action": "query", "format": "json", "formatversion": 2,
        "generator": "search", "gsrsearch": consulta, "gsrlimit": 3,
        "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 3, "exchars": _TAMANHO})
    resposta.raise_for_status()
    paginas = sorted(resposta.json().get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
    return [f"- {p['title']} (Wikipédia): {' '.join(p['extract'].split())}"
            for p in paginas if p.get("extract")]


def pesquisar(consulta: str) -> str | None:
    """Texto com o que foi achado, para a IA ler. Vazio se não houver nada; None se a busca falhar"""
    resultado = None
    for nome, buscar in [("Tavily", _tavily), ("Wikipédia", _wikipedia)]:
        try:
            achados = buscar(consulta)
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"[Busca] {nome} falhou: {e}")
            continue
        if achados:
            return "\n".join(achados)
        resultado = ""
    return resultado
