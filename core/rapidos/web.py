"""Pesquisas no Google e sites"""

import re
import urllib.parse
import webbrowser

from core.rapidos.respostas import dizer


def extrair_site(comando):
    comando_lower = comando.lower()
    for trigger in ["entrar no site", "abrir site", "entrar site", "acessar site", "site"]:
        if trigger in comando_lower:
            pos = comando_lower.find(trigger)
            depois = comando_lower[pos + len(trigger):].strip()
            for palavra in ["o ", "a ", "os ", "as ", "um ", "uma ", "de ", "do ", "da "]:
                if depois.startswith(palavra):
                    depois = depois[len(palavra):].strip()
            depois = depois.replace("jarvis", "").strip()
            if depois and len(depois) > 1:
                return depois
    return None


def montar_url(site):
    sites_conhecidos = {
        "google": "https://www.google.com",
        "youtube": "https://www.youtube.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "gitlab": "https://gitlab.com",
        "stackoverflow": "https://stackoverflow.com",
        "reddit": "https://www.reddit.com",
        "twitter": "https://twitter.com",
        "facebook": "https://www.facebook.com",
        "instagram": "https://www.instagram.com",
        "linkedin": "https://www.linkedin.com",
        "netflix": "https://www.netflix.com",
        "amazon": "https://www.amazon.com.br",
        "mercadolivre": "https://www.mercadolivre.com.br",
        "g1": "https://g1.globo.com",
        "uol": "https://www.uol.com.br",
        "chatgpt": "https://chat.openai.com",
        "chat gpt": "https://chat.openai.com",
        "gpt": "https://chat.openai.com",
        "claude": "https://claude.ai",
        "bing": "https://www.bing.com",
        "yahoo": "https://br.yahoo.com",
        "twitch": "https://www.twitch.tv",
        "discord": "https://discord.com",
        "telegram": "https://web.telegram.org",
        "whatsapp": "https://web.whatsapp.com",
        "spotify": "https://open.spotify.com",
        "deezer": "https://www.deezer.com",
        "soundcloud": "https://soundcloud.com",
    }
    site_lower = site.lower().strip()
    if site_lower.startswith(("http://", "https://", "www.")):
        return site_lower if site_lower.startswith("http") else "https://" + site_lower
    for nome, url in sites_conhecidos.items():
        if nome in site_lower:
            return url
    site_limpo = re.sub(r'[^a-z0-9]', '', site_lower)
    return f"https://www.{site_limpo}.com"


def abrir_na_web(comando, texto):
    """Pesquisa no Google ou abre um site"""
    # Pesquisa no Google
    _gatilhos_pesquisa = ["pesquisar no google", "pesquisa no google", "buscar no google",
                          "busca no google", "procurar no google", "pesquisar sobre",
                          "pesquisa sobre", "googlar", "googlear"]
    if any(g in texto for g in _gatilhos_pesquisa):
        # Extrai o termo de pesquisa removendo o gatilho
        termo_pesquisa = comando.lower()
        for g in _gatilhos_pesquisa:
            termo_pesquisa = termo_pesquisa.replace(g, "").strip()
        termo_pesquisa = termo_pesquisa.strip(".,!? ")
        if termo_pesquisa:
            url = f"https://www.google.com/search?q={urllib.parse.quote(termo_pesquisa)}"
            webbrowser.open(url)
            return dizer(f"Pesquisando '{termo_pesquisa}' no Google")
        else:
            webbrowser.open("https://www.google.com")
            return dizer("Abrindo o Google")

    # Abrir sites diretos
    if any(w in texto for w in ["entrar no site", "abrir site", "entrar site", "acessar site"]):
        site = extrair_site(comando)
        if site:
            webbrowser.open(montar_url(site))
            return dizer(f"Abrindo {site}")
