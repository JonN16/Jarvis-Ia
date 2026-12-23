import webbrowser
from core.comandos import avisar_nao_encontrado, corrigir_nome_app
from core.voice import falar
from services.app_finder import abrir_app
from services.gemini_service import corrigir_ultima_resposta


def _abrir_site(url):
    if "://" not in url:
        url = f"https://{url}"
    # Só páginas da internet: a IA não pode abrir arquivos nem outros programas
    return url.startswith(("https://", "http://")) and webbrowser.open(url)


def executar(resultado):
    """
    Executa a ação e fala o resultado. Abrir vem antes da fala, para o Jarvis
    nunca dizer que abriu algo que não abriu. Se falhar, troca a resposta do resultado.
    """
    acao = resultado.get("acao")
    parametro = resultado.get("parametro", "")
    resposta = resultado.get("resposta", "")
    falha = None

    try:
        if acao == "abrir_app":
            parametro = corrigir_nome_app(parametro)
        if acao == "abrir_app" and not abrir_app(parametro):
            falha = avisar_nao_encontrado(parametro or "o aplicativo")
        elif acao == "abrir_site" and not _abrir_site(parametro):
            falha = "Não consegui abrir esse site."
    except Exception as e:
        print(f"Erro ao executar ação: {e}")
        falha = "Não consegui abrir. Veja o detalhe no terminal."

    if falha:
        # A IA também precisa saber que não deu certo
        corrigir_ultima_resposta(resposta, falha)
        resposta = resultado["resposta"] = falha
    if resposta:
        falar(resposta)

    # A despedida é falada em main(), que é quem fecha o programa
    return acao != "encerrar"
