"""
O que o Jarvis sabe do seu JúpiterWeb: guarda a última leitura neste computador e
responde sobre aulas e notas. Nada daqui vai para o Gemini.

Teste sem voz, que também cria o arquivo de diagnóstico: python -m services.jupiter_service
"""

import json
import os
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from services.jupiter_leitura import (
    achar_siglas, descrever_estrutura, ler_aulas, ler_creditos, ler_notas, notas_novas, sem_acento
)
from services.jupiter_site import ErroJupiter, ler_site

# Fora da pasta do projeto, para os dados nunca irem para o GitHub nem para o OneDrive
PASTA = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Jarvis"
ARQUIVO = PASTA / "jupiter.json"
DIAGNOSTICO = PASTA / "diagnostico_jupiter.json"

INTERVALO_MINIMO = timedelta(minutes=10)
_NOMES_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_PEDIR = "Diga: atualizar o Júpiter."

_lendo = threading.Lock()


# ----------------------------------------------------------------------
# Dados guardados
# ----------------------------------------------------------------------
def _carregar() -> dict:
    try:
        return json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _salvar(dados: dict):
    PASTA.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    temporario.replace(ARQUIVO)


def _salvar_diagnostico(estrutura: list[dict]):
    PASTA.mkdir(parents=True, exist_ok=True)
    DIAGNOSTICO.write_text(json.dumps(estrutura, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nDiagnóstico salvo em: {DIAGNOSTICO}")
    print("Ele tem só o formato das telas, com letras e números trocados. Dê uma olhada antes de enviar.\n")


# ----------------------------------------------------------------------
# Leitura do site
# ----------------------------------------------------------------------
def _ler_e_guardar(diagnostico=False) -> str:
    """Lê o site e devolve o que falar"""
    antes = _carregar()
    nomes = antes.get("nomes", {})

    def siglas_sem_nome(grade):
        siglas = {a["sigla"] for a in ler_aulas(grade) or []}
        return sorted(siglas - nomes.keys())[:15]

    lido = {}
    try:
        ler_site(siglas_sem_nome, diagnostico, lido)
    finally:
        # Vale também para a leitura cancelada no meio, para não repetir o login à toa
        if lido.get("estrutura"):
            _salvar_diagnostico(lido["estrutura"])

    aulas, notas = ler_aulas(lido["grade"]), ler_notas(lido["notas"])
    creditos = ler_creditos(lido["notas"])
    if creditos is None:
        # O formato da tabela, sem os números, para descobrir o que mudou
        for tabela in descrever_estrutura([t for t in lido["notas"] if t["id"] == "creditos"]):
            print("    Formato da tabela de créditos:", *tabela["linhas"], sep="\n      ", flush=True)
    novas = notas_novas(antes.get("notas"), notas)
    agora = datetime.now().isoformat(timespec="minutes")
    dados = {**antes, "nomes": {**nomes, **lido["nomes"]}, "tentativa_em": agora}
    # Uma tela que não deu para ler não apaga o que já se sabia
    if aulas is not None:
        dados.update(aulas=aulas, aulas_em=agora)
    if notas is not None:
        dados.update(notas=notas, notas_em=agora, novas=novas)
    if creditos is not None:
        dados.update(creditos=creditos, creditos_em=agora)
    _salvar(dados)

    if aulas is None and notas is None and creditos is None:
        return "Entrei no Júpiter, mas não consegui ler suas aulas nem suas notas."
    partes = ["Li o Júpiter."]
    if aulas is None:
        partes.append("Não consegui ler sua grade horária.")
    if creditos is None:
        partes.append("Não consegui ler seus créditos.")
    if notas is None:
        partes.append("Ainda não consigo ler suas notas.")
    if novas:
        partes.append("Saiu nota nova: " + _listar_notas(novas, dados))
    return " ".join(partes)


def atualizar(avisar) -> str:
    """Começa a leitura em segundo plano e devolve o que falar agora; avisar recebe o resultado"""
    ultima = _carregar().get("tentativa_em")
    if ultima and timedelta(0) <= datetime.now() - datetime.fromisoformat(ultima) < INTERVALO_MINIMO:
        return "Acabei de ler o Júpiter. Espere uns 10 minutos para eu ler de novo."
    if not _lendo.acquire(blocking=False):
        return "O Júpiter já está aberto. Entre com a sua senha na janela dele."

    def rodar():
        try:
            fala = _ler_e_guardar()
        except ErroJupiter as e:
            fala = str(e)
        except Exception as e:
            print(f"[Júpiter] Erro inesperado: {type(e).__name__}: {e}")
            fala = "Não consegui ler o Júpiter. Veja o detalhe no terminal."
        finally:
            _lendo.release()
        avisar(fala)

    threading.Thread(target=rodar, daemon=True).start()
    return "Abrindo o Júpiter. Entre com a sua senha na janela, e eu leio o resto."


# ----------------------------------------------------------------------
# Respostas
# ----------------------------------------------------------------------
def _e(itens: list[str]) -> str:
    return " e ".join([", ".join(itens[:-1]), itens[-1]] if len(itens) > 1 else itens)


def _nome(sigla: str, dados: dict) -> str:
    return dados.get("nomes", {}).get(sigla, sigla)


def _listar_notas(notas, dados) -> str:
    return _e([f"{n['nota']} em {_nome(n['sigla'], dados)}" for n in notas]) + "."


def _quando(iso: str) -> str:
    momento = datetime.fromisoformat(iso)
    dias = (date.today() - momento.date()).days
    dia = {0: "hoje", 1: "ontem"}.get(dias, f"há {dias} dias")
    return f"{dia} às {momento:%H:%M}"


def _dia_pedido(texto: str, hoje: date) -> date | None:
    if "depois de amanha" in texto:
        return hoje + timedelta(days=2)
    if "amanha" in texto:
        return hoje + timedelta(days=1)
    if re.search(r"\bhoje\b", texto):
        return hoje
    for i, nome in enumerate(_NOMES_DIAS):
        if re.search(rf"\b{sem_acento(nome)}\b", texto):
            return hoje + timedelta(days=(i - hoje.weekday()) % 7)
    return None


def responder_aulas(comando: str, agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    dados = _carregar()
    aulas = dados.get("aulas")
    if aulas is None:
        return f"Ainda não tenho sua grade horária. {_PEDIR}"
    if not aulas:
        return "Na última leitura, sua grade horária no Júpiter estava vazia."

    hoje = agora.date()
    dia = _dia_pedido(sem_acento(comando), hoje)
    if dia is None:
        # Sem dizer o dia, vale o próximo que ainda tem aula. O oitavo é hoje, na semana que vem
        hora = f"{agora:%H:%M}"
        dia = next(d for d in (hoje + timedelta(days=n) for n in range(8))
                   if any(a["dia"] == d.weekday() and (d != hoje or a["fim"] > hora) for a in aulas))

    distancia = (dia - hoje).days
    nome_dia = {0: "Hoje", 1: "Amanhã"}.get(distancia, _NOMES_DIAS[dia.weekday()].capitalize())
    do_dia = [f"{_nome(a['sigla'], dados)} das {a['inicio']} às {a['fim']}"
              for a in aulas if a["dia"] == dia.weekday()]
    # A grade se repete toda semana e não sabe de feriados nem de férias
    if not do_dia:
        return f"{nome_dia} você não tem aula, pela sua grade."
    return f"{nome_dia}, pela sua grade, você tem {_e(do_dia)}."


def responder_notas(comando: str) -> str:
    dados = _carregar()
    notas = dados.get("notas")
    if notas is None:
        if dados.get("tentativa_em"):
            return "Ainda não consigo ler suas notas no Júpiter."
        return f"Ainda não li suas notas. {_PEDIR}"
    leitura = f"Na leitura de {_quando(dados['notas_em'])}"

    if re.search(r"\bnov[ao]s?\b|\bsa(?:iu|iram)\b", sem_acento(comando)):
        novas = dados.get("novas")
        if novas:
            return f"{leitura}, saiu: {_listar_notas(novas, dados)}"
        return f"{leitura}, não havia nota nova. Para conferir agora, diga: atualizar o Júpiter."

    com_nota = [n for n in notas if n["nota"]]
    pedida = re.search(r"\b(?:em|de|da|do)\s+(.+)", sem_acento(comando))
    if pedida:
        termo = pedida[1].strip(" .,!?")
        siglas = achar_siglas(re.sub(r"\s+", "", termo).upper())
        achadas = [n for n in com_nota
                   if n["sigla"] in siglas or termo in sem_acento(_nome(n["sigla"], dados))]
        if achadas:
            return f"{leitura}: {_listar_notas(achadas, dados)}"
        return f"{leitura}, não achei nota de {termo}."
    if not com_nota:
        return f"{leitura}, ainda não havia nenhuma nota."
    ultimo = max(n["periodo"] for n in com_nota)
    return f"{leitura}: {_listar_notas([n for n in com_nota if n['periodo'] == ultimo], dados)}"


def responder_creditos() -> str:
    dados = _carregar()
    creditos = dados.get("creditos")
    if creditos is None:
        if dados.get("tentativa_em"):
            return "Ainda não consegui ler seus créditos no Júpiter."
        return f"Ainda não li seus créditos. {_PEDIR}"
    # Diz os números da tela; a subtração espera saber se "exigidos" soma aula e trabalho
    partes = [f"{c['tipo']}, {c['exigidos']} exigidos, e você tem {c['aula']} de aula e {c['trabalho']} de trabalho"
              for c in creditos]
    return f"Na leitura de {_quando(dados['creditos_em'])}, seus créditos eram: {'; '.join(partes)}."


def responder(pedido: str, comando: str, avisar) -> str:
    """pedido vem de core.jupiter_comandos.interpretar"""
    if pedido == "atualizar":
        return atualizar(avisar)
    if pedido == "aulas":
        return responder_aulas(comando)
    if pedido == "notas":
        return responder_notas(comando)
    if pedido == "creditos":
        return responder_creditos()
    return "Ainda não sei ler essa parte do Júpiter. Por enquanto, sei das suas aulas, notas e créditos."


def main() -> int:
    print("Uma janela do JúpiterWeb vai abrir. Entre com a sua senha; o Jarvis não a vê nem guarda.\n")
    try:
        print(_ler_e_guardar(diagnostico=True))
    except ErroJupiter as e:
        print(e)
        return 1
    except KeyboardInterrupt:
        print("Leitura cancelada.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
