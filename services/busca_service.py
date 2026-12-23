"""
Pesquisa na internet pelo Tavily, que é gratuito e funciona sem conta nem chave.
A busca do próprio Gemini não entra no uso gratuito dos modelos atuais.
Só o texto da pesquisa é enviado. Se o Tavily falhar, tenta a Wikipédia.
A cotação de moedas vem do Banco Central, para não misturar valores de dias diferentes.
"""

import os
import re
from datetime import date, datetime, timedelta

import requests

_URL_TAVILY = "https://api.tavily.com/search"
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


def _tavily(consulta: str, recente: bool) -> list[str]:
    # A chave é opcional: com uma gratuita, o limite é de 1.000 pesquisas por mês
    chave = os.environ.get("TAVILY_API_KEY")
    acesso = {"Authorization": f"Bearer {chave}"} if chave else {"X-Tavily-Access-Mode": "keyless"}
    pedido = {"query": consulta, "country": "brazil", "max_results": 5, "include_published_date": True}
    if recente:
        pedido["time_range"] = "week"
    resposta = requests.post(_URL_TAVILY, headers=acesso, timeout=_ESPERA, json=pedido)
    resposta.raise_for_status()
    if recente and not resposta.json()["results"]:
        return _tavily(consulta, recente=False)
    return [
        f"- {r['title']} ({r['url']}, {r.get('published_date') or 'sem data'}): "
        + " ".join(r["content"].split())[:_TAMANHO]
        for r in resposta.json()["results"]
    ]


def _wikipedia(consulta: str, _recente: bool) -> list[str]:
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
    a busca falhar. recente=True prefere o que saiu na última semana.
    """
    cotacoes = []
    try:
        cotacoes, so_cotacao = _cotacoes(consulta)
        if cotacoes and so_cotacao:
            return "\n".join(cotacoes)
    except (requests.RequestException, KeyError, ValueError) as e:
        print(f"[Busca] Banco Central falhou: {e}")

    respondeu = False
    for nome, buscar in [("Tavily", _tavily), ("Wikipédia", _wikipedia)]:
        try:
            achados = buscar(consulta, recente)
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"[Busca] {nome} falhou: {e}")
            continue
        if achados:
            return "\n".join(cotacoes + achados)
        respondeu = True
    return "\n".join(cotacoes) if cotacoes or respondeu else None
