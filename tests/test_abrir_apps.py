"""
Testes de abrir aplicativos e da lista de comandos que a IA recebe.
Nada é aberto de verdade: o Windows e os serviços são simulados.
"""

import importlib
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.comandos import COMANDOS, extrair_app  # noqa: E402
from tests.apoio import da_ia  # noqa: E402

_SIMULADOS = [
    "pyautogui", "keyboard", "config", "core.listener", "core.voice", "core.memory",
    "services.app_finder", "services.spotify_service", "services.obsidian_service",
    "services.system_service", "services.windows_service",
    "services.whatsapp_service", "services.gemini_service",
    "services.lembretes_service", "services.tempo_service", "services.noticias_service",
]


class TesteAppFinder(unittest.TestCase):
    MENU = [
        {"Name": "Claude", "AppID": "Claude_abc!Claude"},
        {"Name": "Microsoft Edge", "AppID": "MSEdge"},
        {"Name": "Desinstalar Jogo", "AppID": "x"},
    ]

    def setUp(self):
        config = type(sys)("config")
        config.APPS = {
            "steam": r"C:\Program Files (x86)\Steam\steam.exe",
            "opera gx": r"C:\opera.exe", "obs": r"C:\obs64.exe", "vídeo": r"C:\vlc.exe",
        }
        for p in (patch.dict(sys.modules, {"config": config}),
                  patch("os.startfile", create=True)):
            alvo = p.start()
            self.addCleanup(p.stop)
        self.startfile = alvo
        sys.modules.pop("services.app_finder", None)
        self.finder = importlib.import_module("services.app_finder")
        self.addCleanup(sys.modules.pop, "services.app_finder", None)
        for nome, valor in [("which", None), ("run", SimpleNamespace(stdout=json.dumps(self.MENU)))]:
            modulo = self.finder.shutil if nome == "which" else self.finder.subprocess
            p = patch.object(modulo, nome, return_value=valor)
            setattr(self, nome, p.start())
            self.addCleanup(p.stop)

    def _abriu(self, nome):
        self.startfile.reset_mock()
        return self.startfile.call_args.args[0] if self.finder.abrir_app(nome) else None

    def test_acha_no_scanner_sem_consultar_o_menu(self):
        self.assertEqual(self._abriu("Steam"), r"C:\Program Files (x86)\Steam\steam.exe")
        self.assertEqual(self._abriu("opera"), r"C:\opera.exe")
        self.assertEqual(self._abriu("video"), r"C:\vlc.exe")
        self.run.assert_not_called()

    def test_acha_no_menu_iniciar(self):
        self.assertEqual(self._abriu("claude"), r"shell:AppsFolder\Claude_abc!Claude")

    def test_claude_e_claude_code_sao_programas_diferentes(self):
        self.which.side_effect = {"claude": r"C:\bin\claude.EXE"}.get
        self.assertEqual(self._abriu("Claude"), r"shell:AppsFolder\Claude_abc!Claude")
        self.assertEqual(self._abriu("Claude Code"), r"C:\bin\claude.EXE")

    def test_path_serve_quando_nao_esta_no_menu(self):
        self.which.side_effect = {"calc": r"C:\calc.exe"}.get
        self.assertEqual(self._abriu("calculator"), r"C:\calc.exe")

    def test_nao_abre_app_parecido(self):
        for nome in ["claudia", "microsoft word", "obsidian", "jogo", ""]:
            with self.subTest(nome=nome):
                self.assertIsNone(self._abriu(nome))
                self.startfile.assert_not_called()

    def test_recusa_do_windows_nao_conta_como_aberto(self):
        self.startfile.side_effect = FileNotFoundError
        self.assertFalse(self.finder.abrir_app("steam"))

    def test_caminho_antigo_tenta_o_menu(self):
        self.finder.APPS["claude"] = r"C:\versao-antiga\claude.exe"
        self.startfile.side_effect = [FileNotFoundError, None]
        self.assertTrue(self.finder.abrir_app("claude"))

    def test_menu_iniciar_ilegivel(self):
        self.run.side_effect = OSError
        self.assertFalse(self.finder.abrir_app("claude"))


class TesteCiclo(unittest.TestCase):
    def setUp(self):
        self.mocks = {nome: MagicMock(name=nome) for nome in _SIMULADOS}
        p = patch.dict(sys.modules, self.mocks)
        p.start()
        self.addCleanup(p.stop)
        for nome in ("core.brain", "core.actions", "main"):
            sys.modules.pop(nome, None)
            self.addCleanup(sys.modules.pop, nome, None)
        self.main = importlib.import_module("main")
        self.brain = sys.modules["core.brain"]
        self.actions = sys.modules["core.actions"]
        p = patch("webbrowser.open")
        self.abrir_site = p.start()
        self.addCleanup(p.stop)

        self.abrir_app = self.mocks["services.app_finder"].abrir_app
        self.pensar = self.mocks["services.gemini_service"].pensar
        self.mocks["services.gemini_service"].repensar.return_value = None
        self.mocks["services.obsidian_service"].buscar_aprendizado.return_value = []
        self.falas = []
        falar = self.mocks["core.voice"].falar
        falar.side_effect = lambda texto, **_: self.falas.append(texto)

    def _dizer(self, frase):
        self.falas.clear()
        self.main.ouvir.return_value = frase
        self.main.ciclo_de_comando()
        self.assertIn(self.falas[0], self.main.CHAMADAS)
        return self.falas[1:]

    def _ia(self, acao, parametro="", resposta="Abrindo a nuvem para você."):
        self.pensar.return_value = da_ia(acao, parametro, resposta)

    def test_abre_direto_sem_a_ia(self):
        self.assertEqual(self._dizer("abrir o aplicativo claude"), ["Abrindo Claude"])
        self.abrir_app.assert_called_once_with("Claude")
        self.pensar.assert_not_called()

    def test_cloud_code_abre_o_claude_code_e_nao_o_vscode(self):
        self.assertEqual(self._dizer("abrir cloud code"), ["Abrindo Claude Code"])
        self.abrir_app.assert_called_once_with("claude code")
        self.abrir_app.reset_mock()
        self.assertEqual(self._dizer("abrir vs code"), ["Abrindo Visual Studio Code"])
        self.abrir_app.assert_called_once_with("vscode")

    def test_ia_diz_que_abriu_sem_abrir(self):
        self.abrir_app.return_value = False
        self._ia("falar")
        fala, = self._dizer("abrir cloud")
        self.assertIn("Não consegui abrir Claude", fala)

    def test_ia_escolhe_app_que_nao_existe(self):
        self.abrir_app.return_value = False
        self._ia("abrir_app", "cloud", "Abrindo o aplicativo Cloud.")
        fala, = self._dizer("abrir o aplicativo cloud")
        self.assertIn("Não consegui abrir Claude", fala)
        self.assertIn(fala, self.mocks["services.gemini_service"].anotar_resultado.call_args.args[0])

    def test_so_fala_depois_de_abrir(self):
        self._ia("abrir_app", "steam", "Abrindo a Steam.")
        self.abrir_app.side_effect = lambda _: self.assertEqual(len(self.falas), 1) or True
        self.assertEqual(self._dizer("quero jogar na steam"), ["Abrindo a Steam."])

    def test_app_conhecido_que_nao_esta_instalado(self):
        self.abrir_app.return_value = False
        for frase in ["abrir discord", "abrir spotify", "abrir obsidian", "abrir chrome"]:
            with self.subTest(frase=frase):
                fala, = self._dizer(frase)
                self.assertIn("Não consegui abrir", fala)

    def test_sites_pela_ia(self):
        self.abrir_app.return_value = False
        abrir = self.abrir_site
        self._ia("abrir_site", "youtube.com", "Abrindo o YouTube.")
        self.assertEqual(self._dizer("abre o youtube"), ["Abrindo o YouTube."])
        abrir.assert_called_once_with("https://youtube.com")
        abrir.reset_mock()
        self._ia("abrir_site", "file:///C:/x.exe", "Abrindo.")
        self.assertEqual(self._dizer("abre isso"), ["Não consegui abrir esse site."])
        abrir.assert_not_called()

    def test_conversa_nao_e_alterada(self):
        self._ia("falar", resposta="Tudo bem.")
        self.assertEqual(self._dizer("como abrir uma empresa"), ["Tudo bem."])

    def test_cada_frase_da_lista_e_reconhecida(self):
        """A IA ensina essas frases, então todas precisam funcionar"""
        self.abrir_app.return_value = False
        self.mocks["services.windows_service"].encerrar_processo_janela.return_value = (True, "ok")
        self.mocks["services.obsidian_service"].criar_nota.return_value = (True, "ok")
        self.mocks["services.system_service"].controlar_sistema.return_value = {"mensagem": "ok"}
        self.mocks["services.spotify_service"].controlar_spotify.return_value = {"sucesso": True, "mensagem": "ok"}
        self.mocks["services.lembretes_service"].criar.return_value = "ok"
        # Sem isto, "editar os modos" abriria o Bloco de notas de quem roda o teste
        p = patch("services.modos_service.abrir_arquivo", return_value=True)
        p.start()
        self.addCleanup(p.stop)
        for servico, funcao in [("lembretes", "listar"), ("tempo", "prever"), ("noticias", "manchetes")]:
            getattr(self.mocks[f"services.{servico}_service"], funcao).return_value = "ok"
        for _, frases in COMANDOS:
            for frase in frases:
                with self.subTest(frase=frase):
                    self.assertIsNotNone(self.brain.processar_comando(frase.lower()))


class TesteExtrairApp(unittest.TestCase):
    def test_pedidos(self):
        for frase, app in [
            ("Abrir Cloud", "Claude"), ("abrir o aplicativo cloud", "Claude"),
            ("abrir cloud code", "Claude Code"),
            ("jarvis, abre a steam por favor", "steam"), ("abre o programa do itaú", "itaú"),
            ("você pode abrir o photoshop pra mim", "photoshop"),
            ("iniciar o jogo minecraft", "minecraft"), ("executar programa paint", "paint"),
            ("abrir", None), ("iniciar uma conversa", None), ("como abrir uma empresa", None),
            ("abre o site da nasa", None), ("abrir a pasta de fotos", None),
        ]:
            with self.subTest(frase=frase):
                self.assertEqual(extrair_app(frase), app)


if __name__ == "__main__":
    unittest.main()
