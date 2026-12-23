"""
Guarda lembretes, timers e alarmes e avisa por voz na hora certa. Ficam em
lembretes.json, no próprio computador, e continuam valendo se o Jarvis fechar.
"""

import json
import os
import threading
from datetime import datetime, timedelta
from pathlib import Path

from core.datas import dizer_data
from core.lembretes import Pedido, dizer_duracao, dizer_quando

ARQUIVO = Path(__file__).resolve().parent.parent / "lembretes.json"

# Depois disto o aviso conta que está atrasado (o Jarvis estava fechado ou o PC, suspenso)
ATRASO = timedelta(minutes=2)
# Alarme e timer insistem até a pessoa responder com "hey jarvis", F9 ou Parar
REPETICOES = 5
INTERVALO = timedelta(seconds=20)

_trava = threading.RLock()

# O último timer desde que o Jarvis abriu, para "reinicia o timer" valer mesmo depois de ele acabar
_ultimo_timer: dict | None = None


def _carregar() -> list[dict]:
    try:
        itens = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except ValueError as e:
        # Guarda o arquivo ruim em vez de apagá-lo na próxima gravação
        print(f"[Lembretes] Arquivo ilegível, começando outro: {e}")
        os.replace(ARQUIVO, ARQUIVO.with_suffix(".ilegivel.json"))
        return []
    return [{**item, "quando": datetime.fromisoformat(item["quando"])} for item in itens]


def _salvar(itens: list[dict]):
    itens = [{**item, "quando": item["quando"].isoformat()} for item in itens]
    provisorio = ARQUIVO.with_suffix(".tmp")
    provisorio.write_text(json.dumps(itens, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(provisorio, ARQUIVO)


def _descrever(item: dict, agora: datetime) -> str:
    if item["tipo"] == "timer":
        falta = max(item["quando"] - agora, timedelta(seconds=1))
        return " ".join(f"timer {item['texto']}".split()) + f", faltam {dizer_duracao(falta)}"
    nome = item["texto"] or item["tipo"]
    return f"{nome}, {dizer_quando(item['quando'], agora, item['repetir'])}"


def criar(pedido: Pedido) -> str:
    global _ultimo_timer
    agora = datetime.now()
    item = {"tipo": pedido.tipo, "texto": pedido.texto, "quando": pedido.quando,
            "repetir": pedido.repetir, "do_modo": pedido.do_modo}
    if pedido.duracao:
        item["duracao"] = pedido.duracao.total_seconds()
    with _trava:
        _salvar(_carregar() + [item])
        if pedido.tipo == "timer":
            _ultimo_timer = item
    if pedido.tipo == "timer":
        return f"Timer de {dizer_duracao(pedido.duracao)} contando."
    quando = dizer_quando(pedido.quando, agora, pedido.repetir)
    if pedido.tipo == "alarme":
        frase = f"Alarme marcado para {quando}" + (f": {pedido.texto}." if pedido.texto else ".")
    else:
        frase = f"Certo, vou te lembrar {quando}" + (f": {pedido.texto}." if pedido.texto else ".")
    if pedido.era_amanha:
        outro = dizer_data(pedido.quando.date() + timedelta(days=1), pedido.quando.date()).removeprefix("amanhã, ")
        frase += f" Se era para {outro}, cancele o {pedido.tipo} e peça de novo dizendo {outro.split(',')[0]}."
    return f"{frase} Só aviso com o Jarvis aberto e o computador ligado, sem suspender."


def _citado(item: dict, fala: str) -> bool:
    """Se a fala cita o assunto do timer ("de estudo" para o do "modo estudo")"""
    assunto = {p for p in item["texto"].lower().split() if len(p) > 3 and p != "modo"}
    return bool(assunto & set(fala.lower().split()))


def reiniciar_timer(fala: str = "", duracao: timedelta | None = None) -> str | None:
    """
    Recomeça a contagem do timer citado na fala ou, sem um citado, a do mais novo.
    None se não há nenhum para recomeçar.
    """
    global _ultimo_timer
    with _trava:
        itens = _carregar()
        timers = [i for i in itens if i["tipo"] == "timer"]
        antigo = next((i for i in reversed(timers) if _citado(i, fala)), timers[-1] if timers else _ultimo_timer)
        if not antigo:
            return None
        segundos = duracao.total_seconds() if duracao else antigo.get("duracao")
        if not segundos:  # marcado por uma versão antiga, que não guardava a duração
            return None
        novo = {**antigo, "duracao": segundos, "quando": datetime.now() + timedelta(seconds=segundos)}
        _salvar([i for i in itens if i is not antigo] + [novo])
        _ultimo_timer = novo
    return f"Recomecei o timer: {dizer_duracao(timedelta(seconds=segundos))}, contando de agora."


def listar(so_hoje=False) -> str:
    """Frase com o que está marcado; vazia se so_hoje e não houver nada"""
    agora = datetime.now()
    with _trava:
        itens = sorted(_carregar(), key=lambda i: i["quando"])
    if so_hoje:
        itens = [i for i in itens if i["quando"].date() == agora.date()]
        return "Lembretes de hoje: " + "; ".join(_descrever(i, agora) for i in itens) + "." if itens else ""
    if not itens:
        return "Você não tem nenhum lembrete marcado."
    texto = "Você tem: " + "; ".join(_descrever(i, agora) for i in itens[:5]) + "."
    return texto + (f" E mais {len(itens) - 5}." if len(itens) > 5 else "")


def cancelar(tipo: str, alvo: str = "") -> str:
    """alvo: parte do texto do lembrete, "todos" ou vazio"""
    agora = datetime.now()
    with _trava:
        itens = _carregar()
        achados = [i for i in itens if i["tipo"] == tipo]
        if alvo and alvo != "todos":
            achados = [i for i in achados if alvo in _descrever(i, agora)]
        if not achados:
            return f"Não encontrei nenhum {tipo} para cancelar."
        if len(achados) > 1 and alvo != "todos":
            opcoes = "; ".join(_descrever(i, agora) for i in achados[:5])
            return f"Tem mais de um: {opcoes}. Diga cancelar {tipo} e o nome dele, ou cancelar todos os {tipo}s."
        _salvar([i for i in itens if i not in achados])
    if len(achados) > 1:
        return f"Cancelei {len(achados)} {tipo}s."
    return f"Cancelei: {_descrever(achados[0], agora)}."


def cancelar_do_modo() -> bool:
    """Cancela o timer que um modo ligou. False se não havia"""
    with _trava:
        itens = _carregar()
        # Lembretes salvos por versões antigas não têm "do_modo"
        restantes = [i for i in itens if not i.get("do_modo")]
        if len(restantes) == len(itens):
            return False
        _salvar(restantes)
    return True


def _retirar_vencidos(agora: datetime) -> list[dict]:
    with _trava:
        itens = _carregar()
        vencidos = [i for i in itens if i["quando"] <= agora]
        if not vencidos:
            return []
        restantes = [i for i in itens if i["quando"] > agora]
        for item in vencidos:
            if item["repetir"]:
                proximo = item["quando"]
                while proximo <= agora:
                    proximo += timedelta(days=item["repetir"])
                restantes.append({**item, "quando": proximo})
        _salvar(restantes)
    return vencidos


def _frase(item: dict, agora: datetime) -> str:
    if item["tipo"] == "lembrete":
        frase = f"Lembrete: {item['texto']}." if item["texto"] else "Está na hora do seu lembrete."
    elif item["tipo"] == "alarme":
        frase = f"Alarme! São {item['quando']:%H:%M}." + (f" {item['texto']}." if item["texto"] else "")
    else:
        frase = "O tempo do timer acabou." + (f" {item['texto']}." if item["texto"] else "")
    if agora - item["quando"] > ATRASO:
        return f"Este aviso atrasou, era para {dizer_quando(item['quando'], agora)}. {frase}"
    return frase


class Vigia:
    """Confere a cada segundo se está na hora de avisar"""

    def __init__(self, falar, encerrar, ocupado):
        """
        falar: função que fala um texto
        encerrar: threading.Event que termina o programa
        ocupado: diz se o Jarvis está ouvindo ou executando um comando. O aviso
                 espera, para o microfone não pegar a voz dele
        """
        self._falar = falar
        self._encerrar = encerrar
        self._ocupado = ocupado
        self._tocando: list[dict] = []

    def silenciar(self):
        """A pessoa respondeu: alarmes e timers param de insistir"""
        self._tocando = []

    def rodar(self):
        while not self._encerrar.wait(1):
            try:
                self.conferir(datetime.now())
            except Exception as e:
                print(f"[Lembretes] Erro ao conferir: {e}")

    def conferir(self, agora: datetime):
        if self._ocupado():
            return
        for item in _retirar_vencidos(agora):
            self._falar(_frase(item, agora))
            if item["tipo"] != "lembrete" and agora - item["quando"] <= ATRASO:
                self._tocando.append({"item": item, "proxima": agora + INTERVALO, "faltam": REPETICOES - 1})
        for toque in list(self._tocando):
            if agora >= toque["proxima"]:
                self._falar(_frase(toque["item"], toque["item"]["quando"]))
                toque["proxima"] = agora + INTERVALO
                toque["faltam"] -= 1
        self._tocando = [t for t in self._tocando if t["faltam"] > 0]
