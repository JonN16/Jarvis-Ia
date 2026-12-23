"""
Previsão do tempo pelo Open-Meteo, que é gratuito e não pede conta nem chave.
Só o nome da cidade e as coordenadas dela são enviados.
"""

import unicodedata
from datetime import date

import requests

from core.datas import dizer_dia
from core.memory import adicionar_preferencia, obter_preferencia

_URL_CIDADE = "https://geocoding-api.open-meteo.com/v1/search"
_URL_PREVISAO = "https://api.open-meteo.com/v1/forecast"
_ESPERA = 8  # segundos

# Códigos de tempo da Organização Meteorológica Mundial usados pelo Open-Meteo
_CEU = {
    0: "céu limpo", 1: "céu quase limpo", 2: "céu parcialmente nublado", 3: "céu nublado",
    45: "neblina", 48: "neblina com geada", 51: "garoa fraca", 53: "garoa", 55: "garoa forte",
    56: "garoa congelante", 57: "garoa congelante", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
    66: "chuva congelante", 67: "chuva congelante", 71: "neve fraca", 73: "neve", 75: "neve forte",
    77: "neve", 80: "pancadas de chuva fracas", 81: "pancadas de chuva", 82: "pancadas de chuva fortes",
    85: "pancadas de neve", 86: "pancadas de neve", 95: "trovoadas", 96: "trovoadas com granizo",
    99: "trovoadas com granizo",
}


def _simples(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")


def _buscar(url: str, **parametros) -> dict:
    resposta = requests.get(url, params=parametros, timeout=_ESPERA)
    resposta.raise_for_status()
    return resposta.json()


def _achar_cidade(nome: str) -> dict | None:
    achadas = _buscar(_URL_CIDADE, name=nome, count=10, language="pt").get("results") or []
    if not achadas:
        return None
    # Entre cidades de mesmo nome, prefere a do Brasil
    cidade = next((c for c in achadas if c.get("country_code") == "BR"
                   and _simples(c["name"]) == _simples(nome)), achadas[0])
    return {campo: cidade[campo] for campo in ("name", "latitude", "longitude")}


def cidade_salva() -> bool:
    return bool(obter_preferencia("cidade"))


def prever(nome_cidade: str | None = None, dia: date | None = None, guardar=False) -> str:
    """
    Frase com a previsão. Sem cidade, usa a guardada; guardar=True faz desta a
    cidade padrão. Sem dia, conta como está agora e o resto de hoje.
    """
    try:
        cidade = _achar_cidade(nome_cidade) if nome_cidade else obter_preferencia("cidade")
        if not cidade:
            return f"Não encontrei a cidade {nome_cidade}."
        if guardar:
            adicionar_preferencia("cidade", cidade)
        dados = _buscar(
            _URL_PREVISAO, latitude=cidade["latitude"], longitude=cidade["longitude"],
            current="temperature_2m,weather_code",
            daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            timezone="auto", forecast_days=8)
        return _montar_frase(cidade["name"], dados, dia)
    except requests.RequestException as e:
        print(f"[Tempo] Erro: {e}")
        return "Não consegui consultar a previsão do tempo agora."


def _montar_frase(nome: str, dados: dict, dia: date | None) -> str:
    diario = dados["daily"]
    dias = [date.fromisoformat(d) for d in diario["time"]]
    alvo = dia or dias[0]
    if alvo not in dias:
        return "Só consigo ver a previsão dos próximos sete dias."
    i = dias.index(alvo)
    ceu = _CEU.get(diario["weather_code"][i], "tempo instável")
    minima, maxima = round(diario["temperature_2m_min"][i]), round(diario["temperature_2m_max"][i])
    chuva = diario["precipitation_probability_max"][i]
    resumo = f"{ceu}, mínima de {minima} e máxima de {maxima} graus"
    if chuva is not None:
        resumo += f", com {chuva}% de chance de chuva"
    quando = dizer_dia(alvo, dias[0]).capitalize()
    if i > 0:
        return f"{quando} em {nome}: {resumo}."
    agora = dados["current"]
    ceu_agora = _CEU.get(agora["weather_code"], "tempo instável")
    return (f"Agora em {nome} faz {round(agora['temperature_2m'])} graus, com {ceu_agora}. "
            f"{quando}: {resumo}.")
