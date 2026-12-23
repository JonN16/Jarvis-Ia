"""
Testes do Spotify com a API, o aplicativo e o Windows simulados.

    python -m unittest discover tests
"""

import importlib
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, create_autospec, patch

import requests
import spotipy

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_SERVICOS = [
    "services.app_finder", "services.spotify_service", "services.obsidian_service",
    "services.system_service", "services.windows_service", "services.whatsapp_service",
    "services.lembretes_service", "services.tempo_service", "services.noticias_service",
]

SANDMAN = {"name": "Enter Sandman", "uri": "spotify:track:1", "artists": [{"name": "Metallica"}],
           "album": {"uri": "spotify:album:1"}}
METALLICA = {"name": "Metallica", "uri": "spotify:artist:1"}
PC = {"id": "pc", "name": "PC-TOGURO", "type": "Computer", "is_restricted": False}
CELULAR = {"id": "cel", "name": "Celular", "type": "Smartphone", "is_restricted": False}


def erro(status):
    return spotipy.SpotifyException(status, -1, "erro simulado")


class TesteFrases(unittest.TestCase):
    """O que cada frase pede ao Spotify"""

    def setUp(self):
        p = patch.dict(sys.modules, {n: MagicMock() for n in _SERVICOS + ["pyautogui"]})
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("core.brain", None)
        self.addCleanup(sys.modules.pop, "core.brain", None)
        self.brain = importlib.import_module("core.brain")
        self.spotify = sys.modules["services.spotify_service"]
        self.abrir_app = sys.modules["services.app_finder"].abrir_app

    def _pedir(self, frase):
        self.spotify.controlar_spotify.reset_mock()
        self.spotify.buscar_musica.reset_mock()
        self.abrir_app.reset_mock()
        self.brain.processar_comando(frase)

    def test_sem_dizer_qual_musica_continua_a_ultima(self):
        for frase in [
            "colocar música no spotify",
            "colocar música no spotify colocar música no spotify",
            "toca uma música no spotify por favor",
            "abrir o spotify e tocar qualquer música",
            "quero ouvir alguma coisa no spotify",
            "bota música aí no spotify",
            "toca uma música",
        ]:
            with self.subTest(frase):
                self._pedir(frase)
                self.spotify.controlar_spotify.assert_called_once_with("play")
                self.spotify.buscar_musica.assert_not_called()

    def test_musica_pelo_nome(self):
        for frase, nome in [
            ("tocar metallica no spotify", "metallica"),
            ("tocar música no spotify metallica enter sandman", "metallica enter sandman"),
            ("toca piano man no spotify", "piano man"),
            ("colocar a música evidências no spotify por favor", "evidências"),
            ("spotify tocar u2", "u2"),
            ("tocar legião urbana", "legião urbana"),
            ("quero ouvir a música vou voltar", "vou voltar"),
        ]:
            with self.subTest(frase):
                self._pedir(frase)
                self.spotify.buscar_musica.assert_called_once_with(nome)

    def test_outros_pedidos(self):
        for frase, chamada in [
            ("pausar spotify", ("pause", None)),
            ("próxima música no spotify", ("next", None)),
            ("tocar a próxima música", ("next", None)),
            ("coloca a música evidências na fila do spotify", ("queue", "evidências")),
            ("adicionar metallica à fila do spotify", ("queue", "metallica")),
            ("o que está tocando no spotify", ("current", None)),
            ("adicionar na fila do spotify a música metallica", ("queue", "metallica")),
            ("tocar minhas curtidas no spotify", ("liked",)),
            ("tocar playlist festa boa no spotify", ("playlist", "festa boa")),
            ("coloca a música mix amor playlist no spotify", ("playlist", "mix amor")),
            ("colocar playlist mix amor", ("playlist", "mix amor")),
            ("colocar playlist no spotify mix amor", ("playlist", "mix amor")),
            ("toca a minha playlist de treino", ("playlist", "treino")),
            ("playlist dj", ("playlist", "dj")),
            ("playlist treino", ("playlist", "treino")),
            ("tocar playlist no spotify", ("playlist", None)),
        ]:
            with self.subTest(frase):
                self._pedir(frase)
                self.spotify.controlar_spotify.assert_called_once_with(*chamada)

    def test_abrir_so_abre(self):
        self._pedir("abrir spotify")
        self.abrir_app.assert_called_once_with("spotify")
        self.spotify.controlar_spotify.assert_not_called()


class TesteApi(unittest.TestCase):
    def setUp(self):
        with patch.dict(sys.modules, {"services.spotify_janela": MagicMock()}):
            sys.modules.pop("services.spotify_service", None)
            self.servico = importlib.import_module("services.spotify_service")
        self.addCleanup(sys.modules.pop, "services.spotify_service", None)

        # autospec: chamar a biblioteca com argumentos errados falha o teste
        self.sp = create_autospec(spotipy.Spotify, instance=True)
        self.sp.devices.return_value = {"devices": [CELULAR, PC]}
        self.sp.current_playback.return_value = None
        self._achados([SANDMAN])
        self.abrir = MagicMock(return_value=True)
        self.aberto = MagicMock(return_value=False)
        for alvo, nome, valor in [
            (self.servico, "_conectar", lambda: self.sp), (self.servico, "abrir_minimizado", self.abrir),
            (self.servico, "esta_aberto", self.aberto), (self.servico, "_INTERVALO", 0),
            (self.servico, "_ESPERA_ABRIR", 0.05), (self.servico, "_ESPERA_JA_ABERTO", 0.05),
        ]:
            p = patch.object(alvo, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        p = patch.dict("os.environ", {"COMPUTERNAME": "PC-TOGURO"})
        p.start()
        self.addCleanup(p.stop)

    def _achados(self, musicas=(), artistas=(), playlists=()):
        self.sp.search.return_value = {"tracks": {"items": list(musicas)}, "artists": {"items": list(artistas)},
                                       "playlists": {"items": list(playlists)}}

    def _pedir(self, *args):
        r = self.servico.controlar_spotify(*args)
        return r["sucesso"], r["mensagem"]

    def test_toca_a_musica_neste_pc_e_segue_pelo_album(self):
        self.assertEqual(self._pedir("play", "enter sandman"), (True, "Tocando Enter Sandman, de Metallica"))
        self.sp.start_playback.assert_called_once_with(
            device_id="pc", context_uri="spotify:album:1", offset={"uri": "spotify:track:1"})
        self.abrir.assert_not_called()

    def test_nome_de_artista_toca_o_artista(self):
        self._achados([SANDMAN], [METALLICA])
        self.assertEqual(self._pedir("play", "metállica"), (True, "Tocando Metallica"))
        self.sp.start_playback.assert_called_once_with(device_id="pc", context_uri="spotify:artist:1")

    def test_spotify_fechado_abre_minimizado_e_toca(self):
        self.sp.devices.side_effect = [{"devices": [CELULAR]}, {"devices": []}, {"devices": [PC]}]
        self.sp.start_playback.side_effect = [erro(404), None]
        self.assertTrue(self._pedir("play", "enter sandman")[0])
        self.abrir.assert_called_once_with()

    def test_ja_aberto_nao_abre_de_novo(self):
        self.sp.devices.return_value = {"devices": []}
        self.aberto.return_value = True
        sucesso, mensagem = self._pedir("play", "enter sandman")
        self.assertFalse(sucesso)
        self.assertIn("não respondeu", mensagem)
        self.abrir.assert_not_called()

    def test_sem_nome_continua_ou_toca_as_curtidas(self):
        self.assertEqual(self._pedir("play"), (True, "Tocando sua última música"))
        self.sp.start_playback.side_effect = [erro(403), None]
        self.sp.current_user_saved_tracks.return_value = {"items": [{"track": SANDMAN}]}
        self.assertEqual(self._pedir("play"), (True, "Tocando suas músicas curtidas"))

    def test_ja_tocando_nao_recomeca(self):
        self.sp.current_playback.return_value = {"is_playing": True, "item": SANDMAN}
        self.assertIn("já está tocando", self._pedir("play")[1])
        self.sp.start_playback.assert_not_called()
        self.assertEqual(self._pedir("current")[1], "Está tocando Enter Sandman, de Metallica")

    def test_playlist_minha_antes_da_busca(self):
        self.sp.current_user_playlists.return_value = {
            "items": [None, {"name": "Treino", "uri": "u0"}, {"name": "Treino Pesado", "uri": "u1"}], "next": None}
        self.assertEqual(self._pedir("playlist", "treino"), (True, "Tocando a playlist Treino"))
        self.assertEqual(self._pedir("playlist", "treino pesado"), (True, "Tocando a playlist Treino Pesado"))
        self._achados(playlists=[None, {"name": "Festa", "uri": "u2", "owner": {"display_name": "Ana"}}])
        self.assertEqual(self._pedir("playlist", "festa"), (True, "Tocando a playlist Festa, de Ana"))

    def test_playlist_nao_encontrada_nao_toca_outra(self):
        self.sp.current_user_playlists.return_value = {"items": [{"name": "Mix Rock", "uri": "u"}], "next": None}
        self._achados(playlists=[{"name": "Amor Eterno", "uri": "u2", "owner": {"display_name": "Ana"}}])
        sucesso, mensagem = self._pedir("playlist", "mix amor")
        self.assertFalse(sucesso)
        self.assertIn("Não encontrei a playlist mix amor", mensagem)
        self.sp.start_playback.assert_not_called()

    def test_playlist_de_outra_pessoa_precisa_ter_o_nome_pedido(self):
        self.sp.current_user_playlists.return_value = {"items": [], "next": None}
        dono = {"display_name": "Ana"}
        self._achados(playlists=[{"name": "REBITADOS (DJ WAGNER) funk pesado", "uri": "u1", "owner": dono}])
        self.assertIn("Não encontrei", self._pedir("playlist", "funk pesado")[1])
        self.sp.start_playback.assert_not_called()
        self._achados(playlists=[{"name": "Mix do Amor", "uri": "u2", "owner": dono}])
        self.assertEqual(self._pedir("playlist", "mix amor")[1], "Tocando a playlist Mix do Amor, de Ana")

    def test_playlist_minha_vem_antes_mesmo_com_nome_maior(self):
        self.sp.current_user_playlists.return_value = {
            "items": [{"name": "Mix amor da Ju 2026", "uri": "minha"}], "next": None}
        self._achados(playlists=[{"name": "Mix Amor", "uri": "outra", "owner": None}])
        self.assertEqual(self._pedir("playlist", "mix amor")[1], "Tocando a playlist Mix amor da Ju 2026")

    def test_dj_do_spotify_nao_toca_qualquer_coisa(self):
        self.sp.current_user_playlists.return_value = {"items": [{"name": "DJ Alok", "uri": "u"}], "next": None}
        for acao in ("play", "playlist"):
            self.assertIn("não me deixa ligar o DJ", self._pedir(acao, "dj")[1])
        self.sp.start_playback.assert_not_called()
        self.assertEqual(self._pedir("playlist", "dj alok")[1], "Tocando a playlist DJ Alok")

    def test_playlist_do_modo_so_entre_as_minhas(self):
        self.sp.current_user_playlists.return_value = {"items": [{"name": "Treino", "uri": "u"}], "next": None}
        self._achados(playlists=[{"name": "Mix Amor", "uri": "u2", "owner": {"display_name": "Ana"}}])
        for acao in ("my_playlist", "find_my_playlist"):
            sucesso, mensagem = self._pedir(acao, "mix amor")
            self.assertFalse(sucesso)
            self.assertIn("Não encontrei a playlist mix amor entre as suas", mensagem)
        self.assertEqual(self._pedir("find_my_playlist", "treino"), (True, "a playlist Treino"))
        self.sp.start_playback.assert_not_called()

    def test_playlist_pelo_link(self):
        for link in ("https://open.spotify.com/playlist/37i9abc?si=x", "https://open.spotify.com/intl-pt/playlist/37i9abc",
                     "spotify:playlist:37i9abc"):
            self.assertTrue(self._pedir("my_playlist", link)[0])
            self.assertEqual(self.sp.start_playback.call_args.kwargs["context_uri"], "spotify:playlist:37i9abc")

    def test_link_da_playlist_que_toca(self):
        self.sp.current_playback.return_value = {"is_playing": True, "context": {"uri": "spotify:playlist:37i9abc"}}
        self.assertEqual(self._pedir("current_playlist"), (True, "https://open.spotify.com/playlist/37i9abc"))
        for estado in (None, {"is_playing": True, "context": None},
                       {"is_playing": True, "context": {"uri": "spotify:album:1"}}):
            self.sp.current_playback.return_value = estado
            self.assertFalse(self._pedir("current_playlist")[0])

    def test_playlist_depois_da_primeira_pagina(self):
        self.sp.current_user_playlists.side_effect = [
            {"items": [], "next": "mais"}, {"items": [{"name": "Mix Amor", "uri": "u"}], "next": None}]
        self.assertEqual(self._pedir("playlist", "mix amor"), (True, "Tocando a playlist Mix Amor"))

    def test_musica_sem_relacao_com_o_pedido_nao_toca(self):
        outra = {**SANDMAN, "name": "Todo Amor do Mundo", "artists": [{"name": "Ferrugem"}]}
        vagalumes = {**SANDMAN, "name": "Vagalumes", "artists": [{"name": "POLLO"}]}
        self._achados([outra])
        self.assertIn("Não encontrei", self._pedir("play", "que eu pedi a um tempo atrás")[1])
        self.sp.start_playback.assert_not_called()
        self._achados([outra, vagalumes])
        self.assertEqual(self._pedir("play", "vou caçar mais de um milhão de vagalumes")[1],
                         "Tocando Vagalumes, de POLLO")
        self._achados([SANDMAN])
        self.assertTrue(self._pedir("play", "metálica")[0])

    def test_outros_controles(self):
        self.assertEqual(self._pedir("pause")[1], "O Spotify não está tocando nada")
        self.sp.pause_playback.assert_not_called()
        self.sp.current_playback.return_value = {"is_playing": True, "item": SANDMAN}
        for acao, valor, trecho in [("pause", None, "pausada"), ("next", None, "Próxima"),
                                    ("previous", None, "anterior"), ("volume", "40", "40%"),
                                    ("queue", "enter sandman", "fila"), ("volume", None, "Diga o volume")]:
            with self.subTest(acao):
                self.assertIn(trecho, self._pedir(acao, valor)[1])
        self.sp.volume.assert_called_once_with(40)

    def test_erros_sao_explicados(self):
        for falha, trecho in [(erro(401), "conectar"), (erro(403), "não deixou"),
                              (spotipy.SpotifyException(403, -1, "Premium required"), "Premium"), (erro(404), "Peça uma música"),
                              (erro(429), "daqui a pouco"), (requests.ConnectionError(), "internet")]:
            with self.subTest(trecho):
                self.sp.next_track.side_effect = falha
                sucesso, mensagem = self._pedir("next")
                self.assertFalse(sucesso)
                self.assertIn(trecho, mensagem)


class TesteConexao(unittest.TestCase):
    def setUp(self):
        with patch.dict(sys.modules, {"services.spotify_janela": MagicMock()}):
            sys.modules.pop("services.spotify_service", None)
            self.servico = importlib.import_module("services.spotify_service")
        self.addCleanup(sys.modules.pop, "services.spotify_service", None)
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.token = Path(pasta.name) / "token"
        p = patch.object(self.servico, "_ARQUIVO_TOKEN", self.token)
        p.start()
        self.addCleanup(p.stop)

    def test_sem_conexao_explica_e_nao_abre_o_navegador(self):
        with patch("webbrowser.open") as navegador:
            for ambiente in ({"SPOTIFY_CLIENT_ID": ""}, {"SPOTIFY_CLIENT_ID": "a" * 32}):
                with self.subTest(ambiente), patch.dict("os.environ", ambiente):
                    r = self.servico.controlar_spotify("play")
                    self.assertFalse(r["sucesso"])
                    self.assertIn("conectar spotify", r["mensagem"])
            navegador.assert_not_called()

    def test_token_salvo_e_usado(self):
        auth = self.servico.criar_autenticacao("a" * 32)
        auth.cache_handler.save_token_to_cache({
            "access_token": "t", "refresh_token": "r", "scope": self.servico._PERMISSOES,
            "expires_at": int(time.time()) + 3600})
        with patch.dict("os.environ", {"SPOTIFY_CLIENT_ID": "a" * 32}):
            self.assertIsInstance(self.servico._conectar(), spotipy.Spotify)


if __name__ == "__main__":
    unittest.main()
