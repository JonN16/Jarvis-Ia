"""
Desenha o orbe da janela: um núcleo com raios em volta, que se movem de um
jeito diferente em cada estado do Jarvis.
"""

import math

from PIL import Image, ImageDraw, ImageFilter

from core.ativacao import Estado

FUNDO = (11, 17, 24)
AZUL = (124, 208, 255)
DOURADO = (255, 190, 85)
CINZA = (98, 112, 128)

# O desenho é feito no dobro do tamanho e reduzido depois, para suavizar as bordas
_LADO = 600
_CENTRO = _LADO / 2
_RAIOS = 72
_RAIO_NUCLEO = 128
_INICIO_RAIOS = 168

# Para cada estado:
#   cor
#   brilho: do conjunto, de 0 a 1
#   onda: quanto os raios crescem, como uma onda de som
#   giro: quanto o brilho se concentra em um ponto que dá voltas
#   respiro: quanto o brilho sobe e desce devagar
_ESTADOS = {
    Estado.PREPARANDO:  (AZUL,    0.55, 0.0, 1.0, 0.0),
    Estado.ESPERANDO:   (AZUL,    0.95, 0.0, 0.0, 0.3),
    Estado.OUVINDO:     (DOURADO, 1.0,  1.0, 0.0, 0.0),
    Estado.PROCESSANDO: (AZUL,    1.0,  0.0, 1.0, 0.0),
    Estado.PARADO:      (CINZA,   0.5,  0.0, 0.0, 0.0),
}


def _misturar(a, b, quanto):
    return tuple(x + (y - x) * quanto for x, y in zip(a, b))


def _inteiros(cor):
    return tuple(round(c) for c in cor)


def _criar_halo():
    """Máscara do clarão em volta do núcleo; é desenhada pequena porque é borrada"""
    lado = _LADO // 4
    centro, raio = lado / 2, _RAIO_NUCLEO / 4
    halo = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(halo).ellipse(
        (centro - raio, centro - raio, centro + raio, centro + raio), fill=150)
    return halo.filter(ImageFilter.GaussianBlur(13)).resize((_LADO, _LADO), Image.BICUBIC)


class Orbe:
    def __init__(self, estado):
        self._halo = _criar_halo()
        self._tempo = 0.0
        self.mudar_estado(estado)
        self._cor, *self._valores = _ESTADOS[estado]

    def mudar_estado(self, estado):
        """O desenho passa aos poucos para o novo estado"""
        self._estado = estado

    @property
    def imovel(self) -> bool:
        """True se o próximo quadro seria igual ao atual"""
        cor, *valores = _ESTADOS[self._estado]
        return (self._estado is Estado.PARADO
                and self._cor == cor and self._valores == valores)

    def avancar(self, segundos):
        """Move a animação e devolve o novo quadro"""
        self._tempo += segundos
        cor, *valores = _ESTADOS[self._estado]
        passo = 1 - math.exp(-6 * segundos)
        self._cor = _misturar(self._cor, cor, passo)
        self._valores = list(_misturar(self._valores, valores, passo))
        # Perto do fim a transição termina de vez, senão nunca ficaria imóvel
        if (math.dist(self._cor, cor) < 1
                and math.dist(self._valores, valores) < 0.01):
            self._cor, self._valores = cor, valores
        return self._desenhar()

    def _desenhar(self):
        brilho, onda, giro, respiro = self._valores
        t = self._tempo
        brilho *= 1 - respiro * (0.5 + 0.5 * math.cos(t * 1.6))

        quadro = Image.new("RGB", (_LADO, _LADO), FUNDO)
        forca = brilho * 0.8
        quadro.paste(_inteiros(self._cor), mask=self._halo.point(lambda p: int(p * forca)))
        desenho = ImageDraw.Draw(quadro)

        r = _RAIO_NUCLEO
        desenho.ellipse(
            (_CENTRO - r, _CENTRO - r, _CENTRO + r, _CENTRO + r),
            fill=_inteiros(_misturar(FUNDO, self._cor, 0.10 + 0.08 * brilho)),
            outline=_inteiros(_misturar(FUNDO, self._cor, brilho)),
            width=5,
        )

        for i in range(_RAIOS):
            angulo = 2 * math.pi * i / _RAIOS
            # Distância até o topo, igual dos dois lados: a onda fica simétrica
            lado = abs(math.pi - angulo)
            altura = abs(math.sin(lado * 3 + t * 5) * math.sin(lado * 7 - t * 3.1)
                         + 0.5 * math.sin(lado * 2 - t * 7.3)) / 1.5
            comprimento = 16 + onda * 84 * altura

            # Fração da volta que falta para o ponto de luz passar de novo aqui
            atraso = (t * 0.55 - i / _RAIOS) % 1
            luz = brilho * (1 - giro * (1 - (0.12 + 0.88 * (1 - atraso) ** 3)))

            seno, cosseno = math.sin(angulo), -math.cos(angulo)
            pontas = [(_CENTRO + seno * d, _CENTRO + cosseno * d)
                      for d in (_INICIO_RAIOS, _INICIO_RAIOS + comprimento)]
            cor = _inteiros(_misturar(FUNDO, self._cor, luz))
            desenho.line(pontas, fill=cor, width=6)
            for x, y in pontas:
                desenho.ellipse((x - 3, y - 3, x + 3, y + 3), fill=cor)
        return quadro
