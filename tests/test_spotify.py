"""
Testes do Spotify sem credenciais, com o Windows e o aplicativo simulados.

    python -m unittest discover tests
"""

import importlib
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_SERVICOS = [
    "services.app_finder", "services.spotify_service", "services.obsidian_service",
    "services.system_service", "services.windows_service", "services.whatsapp_service",
]

METALLICA = {"tocando": True, "titulo": "Enter Sandman", "artista": "Metallica"}
ADELE = {"tocando": True, "titulo": "Hello", "artista": "Adele"}


class TesteFrases(unittest.TestCase):
    """O que cada frase pede ao Spotify"""

    def setUp(self):
        p = patch.dict(sys.modules, {n: MagicMock() for n in _SERVICOS + ["pyautogui"]})
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("core.brain", None)
        self.addCleanup(sys.modules.pop, "core.brain", None)
        self.brain = importlib.import_module("core.brain")

    def _pedir(self, frase):
        self.brain.controlar_spotify.reset_mock()
        self.brain.buscar_musica.reset_mock()
        self.brain.abrir_app.reset_mock()
        self.brain.processar_comando(frase)

    def test_sem_dizer_qual_musica_continua_a_ultima(self):
        for frase in [
            "colocar música no spotify",
            "colocar música no spotify colocar música no spotify",
            "toca uma música no spotify por favor",
            "abrir o spotify e tocar qualquer música",
            "quero ouvir alguma coisa no spotify",
            "bota música aí no spotify",
        ]:
            with self.subTest(frase):
                self._pedir(frase)
                self.brain.controlar_spotify.assert_called_once_with("play")
                self.brain.buscar_musica.assert_not_called()

    def test_musica_pelo_nome(self):
        for frase, nome in [
            ("tocar metallica no spotify", "metallica"),
            ("tocar música no spotify metallica enter sandman", "metallica enter sandman"),
            ("toca piano man no spotify", "piano man"),
            ("colocar a música evidências no spotify por favor", "evidências"),
            ("spotify tocar u2", "u2"),
        ]:
            with self.subTest(frase):
                self._pedir(frase)
                self.brain.buscar_musica.assert_called_once_with(nome)

    def test_outros_pedidos(self):
        for frase, chamada in [
            ("pausar spotify", ("pause", None)),
            ("próxima música no spotify", ("next", None)),
            ("o que está tocando no spotify", ("current", None)),
            ("adicionar na fila do spotify a música metallica", ("queue", "metallica")),
            ("tocar minhas curtidas no spotify", ("liked",)),
            ("tocar playlist festa boa no spotify", ("playlist", "festa boa")),
            ("tocar playlist no spotify", ("liked",)),
        ]:
            with self.subTest(frase):
                self._pedir(frase)
                self.brain.controlar_spotify.assert_called_once_with(*chamada)

    def test_abrir_so_abre(self):
        self._pedir("abrir spotify")
        self.brain.abrir_app.assert_called_once_with("spotify")
        self.brain.controlar_spotify.assert_not_called()


class SpotifyFalso:
    """Aplicativo do Spotify: responde aos controles do Windows e às teclas"""

    def __init__(self):
        self.estado = None          # None: nada carregado, sem sessão de mídia
        self.em_foco = False
        self.pode_focar = True
        self.resultado = None       # o que Shift+Enter toca
        self.ao_apertar_espaco = None
        self.teclas = []
        self.enderecos = []

    def comandar(self, metodo):
        self.teclas.append(metodo)
        if metodo == "try_play_async":
            self.estado = {**self.estado, "tocando": True}
        elif metodo == "try_pause_async":
            self.estado = {**self.estado, "tocando": False}
        return True

    def trazer(self):
        self.em_foco = self.pode_focar
        return self.em_foco

    def hotkey(self, *teclas):
        assert self.em_foco, "tecla enviada para outro programa"
        self.teclas.append("+".join(teclas))
        if teclas == ("shift", "enter") and self.resultado:
            self.estado = self.resultado

    def press(self, tecla):
        assert self.em_foco, "tecla enviada para outro programa"
        self.teclas.append(tecla)
        if tecla == "space" and self.ao_apertar_espaco:
            self.estado = self.ao_apertar_espaco


class TesteControleLocal(unittest.TestCase):
    def setUp(self):
        self.app = app = SpotifyFalso()
        self.area = MagicMock()
        self.area.paste.return_value = "texto do usuário"
        teclado = MagicMock()
        teclado.hotkey.side_effect = app.hotkey
        teclado.press.side_effect = app.press
        p = patch.dict(sys.modules, {"pyautogui": teclado, "pyperclip": self.area})
        p.start()
        self.addCleanup(p.stop)

        self.local = importlib.import_module("services.spotify_local")
        for nome, valor in {
            "_estado": lambda: app.estado, "_comandar": app.comandar,
            "_abrir_endereco": app.enderecos.append, "_trazer_para_frente": app.trazer,
            "_spotify_em_foco": lambda: app.em_foco,
            "_ESPERA_ABRIR": 0, "_ESPERA_TOCAR": 0, "_ESPERA_BUSCA": 0,
        }.items():
            p = patch.object(self.local, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(self.local.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def _pedir(self, *args):
        return self.local.controlar_local(*args)

    def test_continua_a_musica_pausada(self):
        self.app.estado = {**METALLICA, "tocando": False}
        self.assertEqual(self._pedir("play"), (True, "Tocando Enter Sandman, de Metallica"))
        self.assertEqual(self.app.teclas, ["try_play_async"])

    def test_nao_pausa_o_que_ja_toca(self):
        self.app.estado = METALLICA
        sucesso, mensagem = self._pedir("play")
        self.assertTrue(sucesso)
        self.assertIn("já está tocando", mensagem)
        self.assertEqual(self.app.teclas, [])

    def test_spotify_fechado_abre_e_aperta_o_play(self):
        self.app.ao_apertar_espaco = METALLICA
        self.assertEqual(self._pedir("play"), (True, "Tocando Enter Sandman, de Metallica"))
        self.assertEqual(self.app.enderecos, ["spotify:"])

    def test_nao_diz_que_tocou_sem_ter_tocado(self):
        sucesso, mensagem = self._pedir("play")
        self.assertFalse(sucesso)
        self.assertIn("não começou a tocar", mensagem)

    def test_toca_pelo_nome_e_devolve_o_texto_copiado(self):
        self.app.estado, self.app.resultado = ADELE, METALLICA
        self.assertEqual(self._pedir("play", "enter sandman"), (True, "Tocando Enter Sandman, de Metallica"))
        self.assertEqual(self.app.teclas[-1], "shift+enter")
        self.assertEqual([c.args[0] for c in self.area.copy.call_args_list], ["enter sandman", "texto do usuário"])

    def test_busca_que_nao_toca_abre_os_resultados(self):
        self.app.estado = ADELE
        sucesso, mensagem = self._pedir("play", "evidências")
        self.assertFalse(sucesso)
        self.assertIn("Abri a busca", mensagem)
        self.assertEqual(self.app.enderecos[-1], "spotify:search:evid%C3%AAncias")

    def test_sem_foco_nenhuma_tecla_e_enviada(self):
        self.app.pode_focar = False
        self.assertFalse(self._pedir("play", "metallica")[0])
        self.assertEqual(self.app.teclas, [])

    def test_mesma_musica_nao_recomeca(self):
        self.app.estado = METALLICA
        self.assertIn("já está tocando", self._pedir("play", "metallica enter sandman")[1])
        self.assertEqual(self.app.teclas, [])

    def test_pausar_e_nada_tocando(self):
        self.assertEqual(self._pedir("pause"), (True, "O Spotify não está tocando nada"))
        self.app.estado = METALLICA
        self.assertEqual(self._pedir("pause"), (True, "Reprodução pausada"))

    def test_explica_o_que_falta(self):
        for erro, trecho in [(ImportError("winrt"), "Falta instalar"),
                             (self.local._SpotifyNaoInstalado(), "Não encontrei o Spotify")]:
            with self.subTest(trecho), patch.object(self.local, "_estado", side_effect=erro):
                self.assertIn(trecho, self._pedir("play")[1])
        self.assertIn("Premium", self._pedir("volume", "40")[1])


if __name__ == "__main__":
    unittest.main()
