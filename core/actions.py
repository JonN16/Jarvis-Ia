import webbrowser

from core.comandos import avisar_nao_encontrado, corrigir_nome_app
from core.voice import falar
from services.app_finder import abrir_app
from services.navegador_service import padrao as navegador_padrao


def _abrir_site(url):
    if "://" not in url:
        url = f"https://{url}"
    # Só páginas da internet: a IA não pode abrir arquivos nem outros programas
    return url.startswith(("https://", "http://")) and webbrowser.open(url)


def abrir(acao, nome):
    """Abre um aplicativo ou um site que a IA escolheu. Devolve (se abriu, o que dizer)"""
    try:
        if acao == "abrir_app":
            nome = corrigir_nome_app(nome)
            if nome.lower() in ("navegador", "browser"):
                nome = navegador_padrao() or "chrome"
            aberto = bool(nome) and abrir_app(nome)
            return bool(aberto), f"Abrindo {nome}." if aberto else avisar_nao_encontrado(nome or "o aplicativo")
        aberto = bool(_abrir_site(nome))
        return aberto, "Abrindo o site." if aberto else "Não consegui abrir esse site."
    except Exception as e:
        print(f"Erro ao abrir: {e}")
        return False, "Não consegui abrir. Veja o detalhe no log."


def executar(resultado):
    """Fala o resultado, que já aconteceu. Devolve False quando é para encerrar"""
    if resultado.get("resposta"):
        falar(resultado["resposta"])
    # A despedida é falada em main(), que é quem fecha o programa
    return resultado.get("acao") != "encerrar"
