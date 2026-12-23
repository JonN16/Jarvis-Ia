"""Volume, brilho, print, hora e energia do computador"""

import re

from core.datas import extrair_duracao
from core.rapidos.respostas import dizer
from services.system_service import controlar_sistema


def tirar_print(comando, texto):
    """Vem antes do brilho, que também fala de tela"""
    _gatilhos_screenshot = [
        "screenshot", "captura de tela", "printscreen",
        "tire um print", "tira um print", "tire o print", "tira o print",
        "tirar print", "tirar um print", "fazer print", "faz um print",
        "foto da tela", "tire uma foto da tela", "tira uma foto da tela",
        "fotografar a tela", "capturar tela", "capturar a tela",
    ]
    if any(g in texto for g in _gatilhos_screenshot):
        r = controlar_sistema("screenshot")
        return dizer(r["mensagem"])


def ajustar_volume(comando, texto):
    """Volume do computador"""
    if "volume" in texto:
        numeros = re.findall(r"\d+", texto)
        # "para X" sempre define o nível; "em X" também, menos em "aumentar em X"
        _muda = any(w in texto for w in ["aument", "subir", "sobe", "diminu", "baix", "desce"])
        _define_forcado = ("em " in texto and not _muda) or any(p in texto for p in ["para ", "coloca", "deixa", "definir", "definir para", "vai para"])
        if any(w in texto for w in ["mutar", "mudo", "silencio", "silêncio", "sem som"]):
            r = controlar_sistema("volume_mutar")
        elif any(w in texto for w in ["qual", "quanto", "ver", "status", "atual"]):
            r = controlar_sistema("volume_obter")
        elif numeros and _define_forcado:
            # "aumentar volume para 80%" → definir para 80, não somar 80
            r = controlar_sistema("volume_definir", numeros[0])
        elif numeros:
            if any(w in texto for w in ["aumentar", "subir", "mais alto", "sobe", "aumenta"]):
                r = controlar_sistema("volume_aumentar", numeros[0])
            elif any(w in texto for w in ["diminuir", "baixar", "mais baixo", "desce", "diminui"]):
                r = controlar_sistema("volume_diminuir", numeros[0])
            else:
                r = controlar_sistema("volume_definir", numeros[0])
        elif any(w in texto for w in ["aumentar", "subir", "mais alto", "sobe", "aumenta"]):
            r = controlar_sistema("volume_aumentar", None)
        elif any(w in texto for w in ["diminuir", "baixar", "mais baixo", "desce", "diminui"]):
            r = controlar_sistema("volume_diminuir", None)
        else:
            r = controlar_sistema("volume_obter")
        return dizer(r["mensagem"])


def ajustar_brilho(comando, texto):
    """Brilho da tela"""
    if any(w in texto for w in ["brilho", "iluminacao", "iluminação"]):
        numeros = re.findall(r"\d+", texto)
        if numeros:
            if any(w in texto for w in ["aumentar", "mais", "subir", "sobe"]):
                r = controlar_sistema("brilho_aumentar", numeros[0])
            elif any(w in texto for w in ["diminuir", "baixar", "menos", "desce"]):
                r = controlar_sistema("brilho_diminuir", numeros[0])
            else:
                r = controlar_sistema("brilho_definir", numeros[0])
        elif any(w in texto for w in ["aumentar", "mais", "subir", "sobe", "aumenta"]):
            r = controlar_sistema("brilho_aumentar", None)
        elif any(w in texto for w in ["diminuir", "baixar", "menos", "desce", "diminui"]):
            r = controlar_sistema("brilho_diminuir", None)
        else:
            r = controlar_sistema("brilho_obter")
        return dizer(r["mensagem"])


def controlar_computador(comando, texto):
    """Hora, estado do sistema, desligar, reiniciar, suspender e bloquear"""
    # Hora e data
    if any(w in texto for w in ["que horas", "qual hora", "que dia", "qual data", "que dia é hoje", "data de hoje"]):
        r = controlar_sistema("hora_data")
        return dizer(r["mensagem"])

    # Info do sistema
    if any(w in texto for w in ["como está o sistema", "status do sistema", "uso da cpu", "uso de memória", "uso de memoria", "bateria"]):
        r = controlar_sistema("info_sistema")
        return dizer(r["mensagem"])

    # Desligar
    if any(w in texto for w in ["desligar o computador", "desligar pc", "desligue o pc", "desligue o computador"]):
        numeros = re.findall(r"\d+", texto)
        # "Em 30 minutos" são 1800 segundos; só "em 30" são 30
        duracao, _ = extrair_duracao(texto, exigir_prefixo=False)
        delay = str(round(duracao.total_seconds())) if duracao else numeros[0] if numeros else 10
        r = controlar_sistema("desligar", delay)
        return dizer(r["mensagem"])

    # Reiniciar
    if any(w in texto for w in ["reiniciar o computador", "reiniciar pc", "reinicie o pc", "reiniciar sistema"]):
        r = controlar_sistema("reiniciar")
        return dizer(r["mensagem"])

    # Cancelar desligamento
    if any(w in texto for w in ["cancelar desligamento", "cancela o desligamento", "não desligue", "nao desligue"]):
        r = controlar_sistema("cancelar_desligamento")
        return dizer(r["mensagem"])

    # Suspender
    if any(w in texto for w in ["suspender", "modo sleep", "dormir", "hibernar"]):
        r = controlar_sistema("suspender")
        return dizer(r["mensagem"])

    # Bloquear tela
    if any(w in texto for w in ["bloquear tela", "bloquear pc", "bloquear", "travar tela"]):
        r = controlar_sistema("bloquear")
        return dizer(r["mensagem"])
