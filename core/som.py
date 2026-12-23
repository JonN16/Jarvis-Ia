"""Diz se o computador está tocando algum som, pelo medidor de volume do Windows"""

# De 0 a 1; abaixo disto é silêncio
_MINIMO = 0.005
# Leituras seguidas (uma a cada 80 ms): um aviso rápido do Windows não conta
_SEGUIDAS = 5


class MedidorDeSom:
    """Precisa ser usado na mesma thread em que foi criado"""

    def __init__(self):
        self._medidor = None
        self._seguidas = 0
        try:
            import comtypes
            comtypes.CoInitialize()
            from comtypes import CLSCTX_ALL
            from ctypes import POINTER, cast
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            interface = AudioUtilities.GetSpeakers().Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
            self._medidor = cast(interface, POINTER(IAudioMeterInformation))
        except Exception as e:
            print(f"[Som] Não consegui saber se há música tocando: {e}")

    def tocando(self) -> bool:
        """True se há som há pelo menos meio segundo"""
        if self._medidor is None:
            return False
        try:
            alto = self._medidor.GetPeakValue() > _MINIMO
        except Exception as e:
            print(f"[Som] O medidor de som parou: {e}")
            self._medidor = None
            return False
        self._seguidas = self._seguidas + 1 if alto else 0
        return self._seguidas >= _SEGUIDAS
