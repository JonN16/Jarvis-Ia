"""
Treina de novo o reconhecimento de "ei, jarvis" com sotaque brasileiro
(core/ei_jarvis.npz). Quem só usa o Jarvis não precisa disto.

    pip install wordfreq pyworld "setuptools<80"
    python treinar_ei_jarvis.py                     # treina com todas as vozes
    python treinar_ei_jarvis.py --sem-voz pt-BR     # e mede nas vozes deixadas de fora

As falas vêm das vozes da Microsoft (edge-tts), então precisa de internet; só frases
inventadas são enviadas. Parte delas vira música cantada, que também não pode ativar.
Leva cerca de uma hora na primeira vez. O que já foi feito
fica em treino/ e é aproveitado.
"""

import argparse
import asyncio
import pickle
import random
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

PASTA = Path(__file__).resolve().parent
FALAS, SONS = PASTA / "treino" / "falas", PASTA / "treino" / "sons"
SAIDA = PASTA / "core" / "ei_jarvis.npz"
TAXA = 16000

VARIACOES = [("+0%", "+0Hz"), ("+15%", "-12Hz"), ("-12%", "+12Hz"),
             ("+30%", "+8Hz"), ("+5%", "-25Hz"), ("-5%", "+25Hz")]
CHAMADAS = ["Ei, Jarvis.", "Hey, Jarvis!", "Ei Jarvis?", "Ei, Djárvis.", "Ei, Járvis!", "Hei, Jarvis.",
            "Ei Jarvis, que horas são?", "Ei Jarvis, abre o Spotify.", "Ei, Djárvis!", "Êi, Jarvis.",
            "Ei Jarviz.", "Ei, Djárviz.", "Ei, Járvis, toca uma música.", "Hey Jarvis."]
CONVERSA = [
    "Já vi isso antes, mas não lembro onde.", "Ei, já viu esse filme?", "Ei, garoto, desce daí agora.",
    "O Jarvis é um programa que eu fiz para a faculdade.", "Os serviços de internet caíram de novo.",
    "Eu estava falando do Jarvis para o meu amigo.", "O jardim de casa está cheio de flores.",
    "As chaves estão em cima da mesa.", "Hoje eu tenho aula de cálculo às dez horas.",
    "A gente se vê mais tarde, tá bom?", "E aí, tudo certo? Como foi o trabalho?",
    "Rei, rainha, bispo e torre são peças do xadrez.", "Olha só, o ônibus já está vindo.",
    "Se inscreve no canal e ativa o sininho.", "Hey, guys, welcome back to the channel.",
    "Ele já vive sozinho há dois anos.", "Coloca uma música para a gente ouvir.",
]
# Falas parecidas com "ei, jarvis", que não podem ativar
PARECIDAS_COMECO = ["Ei", "Ei,", "Hey", "Hei,", "E", "Sei,", "Lei", "Rei", "Falei:", "Avisei,", "E aí,", "Oi",
                    "Ai,", "Dei", "Hoje", "Eu", "Ele", "A gente", "", "Mas", "Que"]
PARECIDAS_MEIO = (
    "já vi|já vi sim|já vimos|já vim|já vive|já vivi|já fiz|já avisei|já avisou|já visitei|já fui|já foi|já vou"
    "|já vai|já viu|já viram|já ouvi|já abri|já acabei|já respondi|já volto|já deu|já disse|Jair|Jairo|Jarbas"
    "|Jaime|Janaína|Jaqueline|Jamil|Jorge|Jéssica|Jardel|Jackson|James|Davi|Elvis|Carlos|Marcos|Travis|Chaves"
    "|Tavares|Clarice|Alves|Charles|Charlie|jardim|jardins|jarra de suco|jarros|janta|janela|janeiro|javali"
    "|árvore|serviço|nervos|jovem|jogos|service|garbage|nervous|JavaScript|Paris|Clóvis|Denis|Luís|lápis|grátis"
).split("|")
PARECIDAS_FIM = ["", ", vem cá", " ontem", " de novo", " aqui", " na mesa", ", espera aí", " hoje", " amanhã",
                 " com você", " lá em casa", ", me ajuda", " tudo", " que horas são"]


# ------------------------------------------------------------------
# 1. Falas sintéticas, com o instante de cada palavra
# ------------------------------------------------------------------
def _textos(vozes):
    from wordfreq import top_n_list
    palavras = top_n_list("pt", 12000)
    sorteio = random.Random(1)

    def conversa():
        frases = []
        for _ in range(26):
            if sorteio.random() < 0.45:
                frases.append(sorteio.choice(CONVERSA))
            else:
                n = sorteio.randint(4, 11)
                lista = palavras[:1500] if sorteio.random() < 0.5 else palavras
                frases.append(" ".join(sorteio.choices(lista, k=n)).capitalize() + ".")
        return " ".join(frases)

    def parecidas():
        return " ".join(
            f"{sorteio.choice(PARECIDAS_COMECO)} {sorteio.choice(PARECIDAS_MEIO)}{sorteio.choice(PARECIDAS_FIM)}".strip()
            + sorteio.choice("...!?") for _ in range(60))

    for voz in vozes:
        portugues = voz.startswith(("pt", "gl"))
        for i, variacao in enumerate(VARIACOES if portugues else VARIACOES[:3]):
            chamadas = sorteio.sample(CHAMADAS, len(CHAMADAS))
            yield f"chamada__{voz}__{i}", " ".join(chamadas), voz, *variacao
            yield f"conversa__{voz}__{i}", conversa(), voz, *variacao
            if portugues or i < 2:
                yield f"parecida__{voz}__{i}", parecidas(), voz, *variacao


async def gerar_falas():
    import edge_tts
    import miniaudio

    FALAS.mkdir(parents=True, exist_ok=True)
    vozes = [v["ShortName"] for v in await edge_tts.list_voices()]
    vozes = [v for v in vozes if v.startswith(("pt", "gl", "es", "it", "ro")) or "Multilingual" in v]
    vez = asyncio.Semaphore(8)

    async def gerar(nome, texto, voz, velocidade, tom):
        arquivo = FALAS / f"{nome}.pkl"
        if arquivo.exists():
            return
        async with vez:
            for tentativa in range(4):
                mp3, palavras = b"", []
                try:
                    pedido = edge_tts.Communicate(texto, voz, rate=velocidade, pitch=tom, boundary="WordBoundary")
                    async for parte in pedido.stream():
                        if parte["type"] == "audio":
                            mp3 += parte["data"]
                        else:
                            inicio = parte["offset"] / 1e7
                            palavras.append((inicio, inicio + parte["duration"] / 1e7, parte["text"]))
                    audio = miniaudio.decode(mp3, nchannels=1, sample_rate=TAXA).samples
                    arquivo.write_bytes(pickle.dumps((np.frombuffer(audio, np.int16), palavras)))
                    return
                except Exception as e:
                    erro = e
                    await asyncio.sleep(2 * tentativa + 1)
            print(f"Sem {nome}: {erro}")

    await asyncio.gather(*(gerar(*t) for t in _textos(vozes)))


# ------------------------------------------------------------------
# 2. Características do som, como o openWakeWord as calcula
# ------------------------------------------------------------------
def _simular_microfone(audio, r, com_sala):
    """Muda o volume e soma ruído; com_sala também soma eco e muda o timbre"""
    from scipy.signal import fftconvolve
    x = audio.astype(np.float32)
    x /= np.abs(x).max()
    if com_sala:
        n = int(r.uniform(0.1, 0.5) * TAXA)
        eco = r.normal(0, 1, n) * np.exp(-6.9 * np.arange(n) / n)
        eco *= r.uniform(0.05, 0.5) / np.sqrt((eco ** 2).sum())
        eco[0] = 1
        x = fftconvolve(x, eco)[:len(x)]
        x += r.uniform(-0.4, 0.4) * np.concatenate([[0], x[:-1]])
        x /= np.abs(x).max()
    x *= 10 ** r.uniform(np.log10(1200), np.log10(22000))
    ruido = r.normal(0, 1, len(x))
    if r.random() < 0.5:  # mais grave, como um ventilador
        f = np.fft.rfft(ruido)
        ruido = np.fft.irfft(f / np.maximum(np.arange(len(f)), 50) ** r.uniform(0.3, 1), len(x))
    relacao = r.uniform(8, 35) if com_sala else 35
    x += ruido / ruido.std() * np.sqrt((x ** 2).mean()) * 10 ** (-relacao / 20)
    return np.clip(x, -32768, 32767).astype(np.int16)


def _cantar(audio, palavras, r):
    """Transforma a fala em canto: notas longas, melodia e vibrato. Devolve também o tom"""
    import pyworld
    escala = np.array([0, 2, 4, 5, 7, 9, 11, 12, 14, 16])
    x = audio.astype(np.float64) / 32768
    f0, tempo = pyworld.dio(x, TAXA, f0_floor=60, f0_ceil=500, frame_period=5)
    f0 = pyworld.stonemask(x, f0, tempo, TAXA)
    timbre, sopro = pyworld.cheaptrick(x, f0, tempo, TAXA), pyworld.d4c(x, f0, tempo, TAXA)
    n = len(f0)
    tom = np.median(f0[f0 > 0]) * 2 ** (r.integers(-2, 5) / 12)
    duracao, melodia, grau = np.ones(n), np.zeros(n), int(r.integers(0, 6))
    for inicio, fim, _ in palavras:
        i, j = int(inicio * 200), min(n, int(fim * 200))
        duracao[i:j] = r.uniform(1.0, 2.4)
        while i < j:
            grau = int(np.clip(grau + r.integers(-2, 3), 0, 9))
            proximo = i + int(r.integers(28, 60))
            melodia[i:min(proximo, n)] = escala[grau] - 5
            i = proximo
    duracao[f0 == 0] = 1
    k = np.interp(np.arange(0, duracao.sum()), np.r_[0, np.cumsum(duracao)], np.arange(n + 1))
    k = np.minimum(k.astype(int), n - 1)
    notas = np.convolve(np.pad(melodia[k], 8, "edge"), np.ones(17) / 17, "valid")
    notas += 0.25 * np.sin(2 * np.pi * 5.5 * np.arange(len(k)) * 0.005)
    canto = pyworld.synthesize(np.where(f0[k] > 0, tom * 2 ** (notas / 12), 0.0), timbre[k], sopro[k], TAXA, 5.0)
    return canto / np.abs(canto).max(), tom


def _banda(n, tom, r):
    """Acordes, bumbo e caixa"""
    y, batida = np.zeros(n), int(TAXA * 60 / r.uniform(75, 125))
    acordes = [[0, 4, 7], [9, 12, 16], [5, 9, 12], [7, 11, 14]]
    for c, b in enumerate(range(0, n, batida)):
        m = min(batida, n - b)
        t, acorde = np.arange(m) / TAXA, acordes[(c // 4) % 4]
        for nota in acorde + [acorde[0] - 12]:
            for h in range(1, 6):
                y[b:b + m] += np.sin(2 * np.pi * tom / 2 * 2 ** (nota / 12) * h * t) / h * np.exp(-t * 2) * 0.4
        if c % 2 == 0:
            y[b:b + m] += np.sin(2 * np.pi * (50 + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 12) * 2
        else:
            y[b:b + m] += r.normal(0, 1, m) * np.exp(-t * 18) * 0.8
    return y / np.abs(y).max()


def _musica(arquivo, r, segundos):
    audio, palavras = pickle.loads(arquivo.read_bytes())
    canto, tom = _cantar(audio[:segundos * TAXA], [p for p in palavras if p[1] < segundos], r)
    x = canto + _banda(len(canto), tom, r) * r.uniform(0.25, 1.0)
    return x / np.abs(x).max()


def _extrair(arquivo):
    import onnxruntime as ort
    import openwakeword
    from openwakeword.utils import AudioFeatures

    opcoes = ort.SessionOptions()
    opcoes.intra_op_num_threads = 1
    ingles = ort.InferenceSession(
        str(Path(openwakeword.__file__).parent / "resources" / "models" / "hey_jarvis_v0.1.onnx"), opcoes)
    entrada = ingles.get_inputs()[0].name
    calculo = AudioFeatures(inference_framework="onnx", ncpu=1)
    audio, palavras = pickle.loads(arquivo.read_bytes())
    semente = zlib.crc32(arquivo.stem.encode())

    chamada = arquivo.stem.startswith("chamada")
    copias = 4 if chamada else 2
    # A última cópia tem música: tocando ao fundo da chamada, ou no lugar da conversa
    for i in range(copias + 1):
        com_musica = i == copias
        nome = arquivo.stem if chamada or not com_musica else "musica__" + arquivo.stem.split("__", 1)[1]
        saida = SONS / f"{nome}__{arquivo.stem[0]}{i}.npz"
        if saida.exists():
            continue
        r = np.random.default_rng(semente + i)
        antes = 2 * TAXA + int(r.integers(0, 1280))
        som = audio / np.abs(audio).max()
        if com_musica and chamada:
            fundo = np.resize(_musica(r.choice(sorted(FALAS.glob("conversa*.pkl"))), r, 40), len(som))
            volume = np.sqrt((som ** 2).mean() / (fundo ** 2).mean()) * 10 ** (-r.uniform(0, 14) / 20)
            som = som + fundo * volume
        elif com_musica:
            som = _musica(arquivo, r, 60)
        x = _simular_microfone(np.concatenate([np.zeros(antes), som]), r, i > 0)
        partes, passo = [], 20 * TAXA
        for a in range(0, len(x), passo):
            pedaco = x[a:a + passo + 760 * 16 + 400]
            if len(pedaco) < TAXA:
                break
            e = np.asarray(calculo._get_embeddings(pedaco)).reshape(-1, 96)
            partes.append(e[:passo // 1280] if a + passo < len(x) else e)
        E = np.concatenate(partes)
        notas = [ingles.run(None, {entrada: E[j - 15:j + 1][None]})[0].ravel()[0] for j in range(15, len(E))]
        # T: instante, na fala original, em que termina cada janela de 16 características
        T = (np.arange(15, len(E)) * 8 + 76) * 0.01 - antes / TAXA
        np.savez(saida, E=E.astype(np.float16), s=np.array(notas), T=T,
                 W=np.array([p[:2] for p in palavras]), w=np.array([p[2] for p in palavras]))


# ------------------------------------------------------------------
# 3. Treino e medição
# ------------------------------------------------------------------
def _carregar(arquivo):
    """Janelas, nota do modelo em inglês, rótulo (1 frase, 0 outra coisa, -1 incerto) e chamadas"""
    from core.sotaque import resumir_ingles
    d = np.load(arquivo)
    T = d["T"]
    V = np.lib.stride_tricks.sliding_window_view(d["E"].astype(np.float32), 16, axis=0).transpose(0, 2, 1)[:len(T)]
    rotulo, chamadas = np.zeros(len(T), int), []
    if arquivo.stem.startswith("chamada"):
        w = [str(p).lower() for p in d["w"]]
        fins = [(d["W"][i - 1][0], d["W"][i][1]) for i in range(1, len(w))
                if w[i].startswith(("jarvi", "djárvi", "járvi")) and w[i - 1] in ("ei", "hey", "hei", "êi")]
        for a, b in fins:
            rotulo[(T > a + 0.05) & (T < b + 0.8)] = -1
        for a, b in fins:
            rotulo[(T >= b - 0.02) & (T <= b + 0.34)] = 1
            chamadas.append(np.flatnonzero((T >= b - 0.15) & (T <= b + 0.8)))
    ingles = np.array([resumir_ingles(d["s"][max(0, i - 4):i + 1]) for i in range(len(T))])
    return V.reshape(len(V), -1), ingles, rotulo, chamadas


def treinar(arquivos):
    from sklearn.neural_network import MLPClassifier
    r = np.random.default_rng(0)
    X, Y = [], []
    for arquivo in arquivos:
        V, ingles, rotulo, _ = _carregar(arquivo)
        parte = 0.8 if arquivo.stem.startswith(("parecida", "musica")) else 0.45
        fica = (rotulo == 1) | ((rotulo == 0) & (r.random(len(rotulo)) < parte))
        X.append(np.hstack([V[fica], ingles[fica, None]]).astype(np.float32))
        Y.append(rotulo[fica])
    X, Y = np.concatenate(X), np.concatenate(Y)
    media, escala = X.mean(0), X.std(0) + 1e-3
    escala[-1] /= 3  # a nota do modelo em inglês pesa mais que cada característica
    X = (X - media) / escala
    print(f"Treinando com {len(Y)} trechos, {Y.sum()} da frase")

    pesos = {"media": media, "escala": escala}
    outras, frase = np.flatnonzero(Y == 0), np.flatnonzero(Y == 1)
    for semente in (0, 1):
        def ajustar(quais):
            return MLPClassifier((32,), alpha=1.0, early_stopping=True, n_iter_no_change=4, max_iter=30,
                                 random_state=semente, batch_size=512).fit(X[quais], Y[quais])
        r = np.random.default_rng(semente)
        quais = np.r_[r.choice(outras, min(len(outras), 40000), False), frase]
        rede = ajustar(quais)
        # A segunda rodada insiste no que a primeira mais confundiu
        dificeis = outras[np.argsort(-rede.predict_proba(X)[outras, 1])[:9000]]
        rede = ajustar(np.r_[quais, dificeis, dificeis, dificeis])
        for i, nome in enumerate("ab"):
            pesos[f"w{nome}{semente}"], pesos[f"b{nome}{semente}"] = rede.coefs_[i], rede.intercepts_[i]
    return {nome: p.astype(np.float16) for nome, p in pesos.items()}


def medir(pesos, arquivos, limite=0.5):
    from core.sotaque import calcular
    pesos = {nome: p.astype(np.float32) for nome, p in pesos.items()}
    acertos = []
    falsas = {"conversa": 0, "parecida": 0, "musica": 0}
    horas = dict.fromkeys(falsas, 0.0)
    for arquivo in arquivos:
        V, ingles, _, chamadas = _carregar(arquivo)
        p = calcular(pesos, np.hstack([V, ingles[:, None]]))
        ativa = (p + np.r_[0, p[:-1]]) / 2 >= limite
        tipo = arquivo.stem.split("__")[0]
        if tipo == "chamada":
            acertos += [ativa[c].any() for c in chamadas]
        else:
            horas[tipo] += len(p) * 0.08 / 3600
            quando = np.flatnonzero(ativa)
            falsas[tipo] += int(len(quando) > 0) + int((np.diff(quando) > 19).sum())
    print(f"Reconheceu {np.mean(acertos):.1%} de {len(acertos)} chamadas")
    for tipo in falsas:
        print(f"Ativou {falsas[tipo]} vezes em {horas[tipo]:.2f} h de {tipo}")


def main():
    opcoes = argparse.ArgumentParser()
    opcoes.add_argument("--sem-voz", help="começo do nome das vozes que ficam fora do treino, para medir")
    sem_voz = opcoes.parse_args().sem_voz

    asyncio.run(gerar_falas())
    SONS.mkdir(parents=True, exist_ok=True)
    from openwakeword.utils import download_models
    download_models(["hey_jarvis"])
    with ProcessPoolExecutor() as processos:
        list(processos.map(_extrair, sorted(FALAS.glob("*.pkl"))))

    arquivos = sorted(SONS.glob("*.npz"))
    if sem_voz:
        fora = [a for a in arquivos if a.stem.split("__")[1].startswith(sem_voz)]
        medir(treinar([a for a in arquivos if a not in fora]), fora)
    else:
        np.savez_compressed(SAIDA, **treinar(arquivos))
        print(f"Salvo em {SAIDA}")


if __name__ == "__main__":
    main()
