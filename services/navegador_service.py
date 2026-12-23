"""
Descobre de qual navegador a pessoa fala quando diz só "o navegador": o que está
aberto ou o padrão do Windows.
"""

import ctypes

# Processo → nome falado, que também serve para abrir e fechar
_PROCESSOS = {
    "chrome.exe": "chrome", "msedge.exe": "edge", "firefox.exe": "firefox",
    "opera.exe": "opera", "opera_gx.exe": "opera", "brave.exe": "brave", "vivaldi.exe": "vivaldi",
}
NOMES = tuple(dict.fromkeys(_PROCESSOS.values()))
# Começo do ProgId que o Windows guarda para o navegador padrão
_PROG_IDS = {"chrome": "chrome", "msedge": "edge", "firefox": "firefox", "opera": "opera",
             "brave": "brave", "vivaldi": "vivaldi"}


def abertos() -> list[str]:
    """Navegadores com uma janela aberta. O Edge roda escondido, então só o processo não basta"""
    try:
        import psutil
        user32, nomes = ctypes.windll.user32, []

        def conferir(janela, _):
            if user32.IsWindowVisible(janela) and user32.GetWindowTextLengthW(janela):
                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(janela, ctypes.byref(pid))
                try:
                    nome = _PROCESSOS.get(psutil.Process(pid.value).name().lower())
                except psutil.Error:
                    nome = None
                if nome and nome not in nomes:
                    nomes.append(nome)
            return True

        tipo = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows(tipo(conferir), 0)
        return nomes
    except Exception as e:
        print(f"[Navegador] Não consegui ver os abertos: {e}")
        return []


def padrao() -> str | None:
    """O navegador padrão do Windows, ou None se não deu para saber"""
    try:
        import winreg
        caminho = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho) as chave:
            prog_id = winreg.QueryValueEx(chave, "ProgId")[0].lower()
        return next((nome for inicio, nome in _PROG_IDS.items() if prog_id.startswith(inicio)), None)
    except (ImportError, OSError):
        return None
