"""
Acesso à janela do WhatsApp no Windows. Lê os campos pela acessibilidade do
Windows (a mesma dos leitores de tela) e usa só o teclado: o mouse não se mexe.
"""

import ctypes
import os
import subprocess
import time
from dataclasses import dataclass, field

import keyboard
import pyperclip

_ESPERA_ABRIR = 20  # segundos
_ALTURA_CABECALHO = 80  # pixels a 100% de zoom do Windows
_MAX_ELEMENTOS_CABECALHO = 150

_LOCAL = os.environ.get("LOCALAPPDATA", "")
_CAMINHOS = [
    os.path.join(_LOCAL, "WhatsApp", "WhatsApp.exe"),
    os.path.join(os.environ.get("APPDATA", ""), "WhatsApp", "WhatsApp.exe"),
    os.path.join(_LOCAL, "Programs", "WhatsApp", "WhatsApp.exe"),
]

_DESCENDENTES = 4  # TreeScope_Descendants, da API de acessibilidade do Windows
_MINIMIZAR = 6
_RESTAURAR = 9


@dataclass
class Campo:
    """O campo de texto que está com o cursor"""
    texto: str
    altura: float  # posição vertical na janela: 0 é o topo, 1 é a base
    nome: str = ""
    # Textos do topo do painel onde o campo está; inclui o nome da conversa
    cabecalho: list[str] = field(default_factory=list)


class JanelaWhatsApp:
    """
    with JanelaWhatsApp() as janela: ...
    Ao sair, devolve a tela e a área de transferência como estavam.
    """

    def __init__(self, manter_aberta: bool = False):
        self._manter_aberta = manter_aberta

    def __enter__(self):
        import uiautomation
        self._ui = uiautomation
        self._com = uiautomation.UIAutomationInitializerInThread()
        self._user32 = ctypes.windll.user32
        self._anterior = self._user32.GetForegroundWindow()
        self._copiado = pyperclip.paste()
        self._hwnd = _encontrar()
        self._estava_visivel = bool(self._hwnd) and not self._user32.IsIconic(self._hwnd)
        return self

    def __exit__(self, *_):
        try:
            if self._copiado:
                pyperclip.copy(self._copiado)
            if self._hwnd and not self._manter_aberta:
                if not self._estava_visivel:
                    self._user32.ShowWindow(self._hwnd, _MINIMIZAR)
                if self._anterior and self._anterior != self._hwnd:
                    self._user32.SetForegroundWindow(self._anterior)
        finally:
            self._com.Uninitialize()

    def mostrar(self) -> bool:
        """Abre o WhatsApp, se preciso, e o põe em primeiro plano"""
        if not self._hwnd:
            print("[WhatsApp] Abrindo WhatsApp...")
            if not _iniciar():
                return False
            self._hwnd = esperar(_encontrar, _ESPERA_ABRIR)
            if not self._hwnd:
                return False
            time.sleep(3)  # as conversas ainda estão carregando
        if self._user32.IsIconic(self._hwnd):
            self._user32.ShowWindow(self._hwnd, _RESTAURAR)
        self._user32.SetForegroundWindow(self._hwnd)
        if not esperar(self.em_primeiro_plano, 1):
            # O Windows só deixa um programa trocar a janela ativa depois de uma tecla
            keyboard.send("alt")
            self._user32.SetForegroundWindow(self._hwnd)
        return bool(esperar(self.em_primeiro_plano, 2))

    def em_primeiro_plano(self) -> bool:
        return self._user32.GetForegroundWindow() == self._hwnd

    def teclar(self, teclas: str):
        # Se outra janela tomou o foco, a tecla iria para ela
        if not self.em_primeiro_plano():
            raise RuntimeError("o WhatsApp saiu do primeiro plano")
        keyboard.send(teclas)

    def colar(self, texto: str):
        pyperclip.copy(texto)
        self.teclar("ctrl+v")

    def campo_em_foco(self, com_cabecalho: bool = False) -> Campo | None:
        """None se o cursor não está em um campo de texto do WhatsApp"""
        if not self.em_primeiro_plano():
            return None
        try:
            controle = self._campo_com_cursor()
            if not controle:
                return None
            texto = self._ler(controle)
            janela = self._ui.ControlFromHandle(self._hwnd).BoundingRectangle
            if texto is None or not janela.height():
                return None
            altura = (controle.BoundingRectangle.ycenter() - janela.top) / janela.height()
            return Campo(texto, altura, controle.Name or "",
                         self._ler_cabecalho(controle, janela) if com_cabecalho else [])
        except Exception as e:  # a página pode mudar durante a leitura
            print(f"[WhatsApp] Não consegui ler o campo: {type(e).__name__}")
            return None

    def _campo_com_cursor(self):
        # GetFocusedControl devolve só o painel que hospeda a página do WhatsApp,
        # então o campo é procurado dentro da janela
        ui = self._ui
        automacao = ui.uiautomation._AutomationClient.instance().IUIAutomation
        condicao = automacao.CreateAndCondition(
            automacao.CreatePropertyCondition(ui.PropertyId.ControlTypeProperty, ui.ControlType.EditControl),
            automacao.CreatePropertyCondition(ui.PropertyId.HasKeyboardFocusProperty, True))
        janela = ui.ControlFromHandle(self._hwnd)
        achado = janela.Element.FindFirst(_DESCENDENTES, condicao)
        return ui.Control.CreateControlFromElement(achado)

    def _ler(self, controle) -> str | None:
        padrao = controle.GetPattern(self._ui.PatternId.TextPattern)
        if padrao:
            return padrao.DocumentRange.GetText(-1)
        padrao = controle.GetPattern(self._ui.PatternId.ValuePattern)
        return padrao.Value if padrao else None

    def _ler_cabecalho(self, campo, janela) -> list[str]:
        # Sobe até o painel da conversa: o primeiro que começa perto do topo da
        # janela sem ocupar a largura toda, o que incluiria a lista de conversas
        painel = campo
        while painel and painel.BoundingRectangle.top > janela.top + janela.height() * 0.25:
            painel = painel.GetParentControl()
        if not painel or painel.BoundingRectangle.width() > janela.width() * 0.9:
            return []
        escala = self._user32.GetDpiForWindow(self._hwnd) / 96
        limite = painel.BoundingRectangle.top + _ALTURA_CABECALHO * escala

        nomes, vistos, pilha = [], 0, [painel]
        while pilha and vistos < _MAX_ELEMENTOS_CABECALHO:
            controle = pilha.pop()
            vistos += 1
            area = controle.BoundingRectangle
            if controle is not painel and area.ycenter() < limite and controle.Name:
                nomes.append(controle.Name)
            filhos, filho = [], controle.GetFirstChildControl()
            while filho and len(filhos) < _MAX_ELEMENTOS_CABECALHO:
                if filho.BoundingRectangle.top < limite:
                    filhos.append(filho)
                filho = filho.GetNextSiblingControl()
            pilha.extend(reversed(filhos))
        return nomes


def esperar(condicao, segundos: float):
    """Repete condicao() até ela valer ou o tempo acabar; devolve o último valor"""
    fim = time.monotonic() + segundos
    while True:
        valor = condicao()
        if valor or time.monotonic() >= fim:
            return valor
        time.sleep(0.2)


def _encontrar() -> int | None:
    # Pelo processo: o título "WhatsApp" também aparece no navegador e no editor
    from services.spotify_janela import _processo
    from services.windows_service import listar_janelas
    for janela in listar_janelas():
        if "whatsapp" not in janela["titulo"].lower():
            continue
        processo = _processo(janela["hwnd"])
        # ApplicationFrameHost hospeda a versão antiga da Microsoft Store
        if processo.startswith("whatsapp") or processo == "applicationframehost.exe":
            return janela["hwnd"]
    return None


def _iniciar() -> bool:
    try:
        caminho = next((c for c in _CAMINHOS if os.path.exists(c)), None)
        if caminho:
            subprocess.Popen([caminho])
        else:
            os.startfile("whatsapp:")
        return True
    except OSError as e:
        print(f"[WhatsApp] Não consegui abrir o aplicativo: {e}")
        return False
