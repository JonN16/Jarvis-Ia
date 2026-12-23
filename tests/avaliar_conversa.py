"""
Mostra o que o Gemini de verdade escolhe para frases soltas. Não executa nenhuma
ação no computador, mas usa a chave e cerca de 20 perguntas do limite gratuito:

    python -m tests.avaliar_conversa
"""

import re
import time

from services import gemini_service

# (frases ditas em seguida, o que as ações da última devem ter, como "nome parametro").
# Vazio: ele deve só conversar
CASOS = [
    (["que som é esse que tá rolando"], r"comando .*tocando"),
    (["reiniciou aquele timer porque eu vou começar a estudar agora"], r"(?:lembrete|comando) reinici"),
    (["tô com dor de cabeça, esse som tá me matando"], r"^comando [^|]*(?:diminuir|pausar|volume)[^|]*$"),
    (["essa eu não aguento mais, vai pra outra"], r"comando próxima"),
    (["bota um rock e abre o discord aí"], r"comando tocar.*rock.*(?:abrir_app|comando) .*discord"),
    (["vou começar a estudar estrutura de dados, prepara tudo aí"], r"comando .*modo .*estrutura de dados"),
    (["terminei por hoje, pode encerrar o estudo"], r"comando .*sair do modo"),
    (["não esquece de me avisar da reunião amanhã às 3 da tarde"], r"lembrete .*reunião.*amanhã"),
    (["me avisa de uma coisa"], r""),
    (["me avisa de uma coisa", "de ligar pro banco amanhã às dez"], r"lembrete .*banco.*amanhã"),
    (["será que eu levo guarda-chuva hoje"], r"comando .*(?:tempo|chover)"),
    (["o que eu tenho de aula amanhã mesmo"], r"comando .*aula"),
    (["fecha aquele navegador que tá pesado demais"], r"comando fechar.*navegador"),
    (["avisa a Ana que eu vou atrasar"], r"comando .*mensagem.*ana.*atras"),
    (["no modo estudo eu queria que abrisse o obsidian também"], r"mudar_modo .*obsidian"),
    (["tô travado em ponteiro em C, não entra na minha cabeça"], r""),
    (["tô meio desanimado hoje"], r""),
    (["o que você acha de estudar de madrugada"], r""),
]
_ESPERA = 5  # segundos entre as perguntas, por causa do limite por minuto


def main():
    certos = 0
    for frases, esperado in CASOS:
        gemini_service.limpar_historico()
        for frase in frases:
            time.sleep(_ESPERA)
            r = gemini_service.pensar(frase)
        if r.get("erro"):
            print(f"PAROU: {r['resposta']}")
            return
        acoes = " | ".join(f"{a['nome']} {a['parametro']}".strip() for a in r["acoes"])
        certo = bool(re.search(esperado, acoes, re.IGNORECASE)) if esperado else not acoes
        certos += certo
        print(f"{'ok  ' if certo else 'ERRO'} {' / '.join(frases)}\n       ações: {acoes or '(só conversa)'}"
              f"\n       fala:  {r['resposta'] or '(o programa responde)'}")
    print(f"\n{certos} de {len(CASOS)} como esperado.")


if __name__ == "__main__":
    main()
