"""
Testes do JúpiterWeb: entender as tabelas, os pedidos por voz e as respostas.
As tabelas são inventadas; nenhum teste acessa o site.
"""

import importlib
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.jupiter_comandos import interpretar  # noqa: E402
from services import jupiter_leitura as leitura  # noqa: E402
from services import jupiter_service as servico  # noqa: E402
from tests.apoio import da_ia  # noqa: E402

_ID = "tableGradeHoraria"
_COLUNAS = [{"nome": f"{_ID}_{n}", "titulo": n} for n in ("ini", "fim", *leitura.DIAS)]


def _grade(*linhas):
    """Cada linha é (início, fim, {dia: texto})"""
    return [{"id": _ID, "colunas": _COLUNAS,
             "linhas": [[i, f, *(dias.get(d, "") for d in leitura.DIAS)] for i, f, dias in linhas]}]


GRADE = _grade(("08:10", "09:00", {"seg": "SSC0621-2026201", "qui": "SMA0353-2026202"}),
               ("09:00", "09:50", {"seg": "SSC0621-2026201"}),
               ("14:20", "16:00", {"seg": "SSC0621-2026201"}))
NOTAS = [{"id": "", "colunas": [], "linhas": [
    ["Aluno: Fulano"], ["Período", "Disciplina", "Freq.", "Nota", "Situação"],
    ["2026/1", "SSC0621 - Modelagem", "90", "7.5", "A"],
    ["2026/2", "SMA0353 - Cálculo I", "", "", "MA"]]}]

_LINHAS_CREDITOS = [["", "Obrigatórios", "Eletivos", "Estágio"],
                    ["Créditos (ou CH) exigidos pelo currículo", "160", "20", ""],
                    ["Créditos Aula adquiridos", "90", "4", "-"], ["Créditos Trabalho adquiridos", "12", "0", "-"]]


def _creditos(linhas):
    return [{"id": "creditos", "colunas": [], "linhas": linhas}]


class TesteLeitura(unittest.TestCase):
    def test_aulas_seguidas_viram_uma(self):
        self.assertEqual(leitura.ler_aulas(GRADE), [
            {"dia": 0, "inicio": "08:10", "fim": "09:50", "sigla": "SSC0621"},
            {"dia": 0, "inicio": "14:20", "fim": "16:00", "sigla": "SSC0621"},
            {"dia": 3, "inicio": "08:10", "fim": "09:00", "sigla": "SMA0353"}])

    def test_nao_adivinha(self):
        self.assertIsNone(leitura.ler_aulas([]))
        self.assertIsNone(leitura.ler_aulas(_grade(("", "", {"seg": "SSC0621"}))))
        self.assertEqual(leitura.ler_aulas(_grade()), [])
        self.assertIsNone(leitura.ler_notas(GRADE))
        parcial = [{"id": "", "colunas": [], "linhas": [["Disciplina", "Nota da 2ª avaliação"], ["SSC0621", "3"]]}]
        self.assertIsNone(leitura.ler_notas(parcial))

    def test_siglas(self):
        for texto, siglas in [("SSC0621-2026201", ["SSC0621"]), ("0303212-2026201", ["0303212"]),
                              ("SSC0621 2026201", ["SSC0621"]), ("almoço", [])]:
            with self.subTest(texto=texto):
                self.assertEqual(leitura.achar_siglas(texto), siglas)

    def test_notas(self):
        notas = leitura.ler_notas(NOTAS)
        self.assertEqual(notas, [{"sigla": "SSC0621", "periodo": "2026/1", "nota": "7,5"},
                                 {"sigla": "SMA0353", "periodo": "2026/2", "nota": ""}])
        depois = [notas[0], {**notas[1], "nota": "9,0"}]
        self.assertEqual(leitura.notas_novas(notas, depois), [depois[1]])
        self.assertEqual(leitura.notas_novas(notas, notas), [])
        self.assertEqual(leitura.notas_novas(None, depois), [])

    def test_creditos(self):
        self.assertEqual(leitura.ler_creditos(_creditos(_LINHAS_CREDITOS)), [
            {"tipo": "Obrigatórios", "exigidos": 160, "aula": 90, "trabalho": 12},
            {"tipo": "Eletivos", "exigidos": 20, "aula": 4, "trabalho": 0}])
        vazia = [[linha[0]] + [""] * 3 for linha in _LINHAS_CREDITOS]
        for linhas in (vazia, [], _LINHAS_CREDITOS[:2]):
            self.assertIsNone(leitura.ler_creditos(_creditos(linhas)))
        self.assertIsNone(leitura.ler_creditos(NOTAS))

    def test_diagnostico_nao_leva_dados(self):
        texto = json.dumps(leitura.descrever_estrutura(NOTAS + GRADE), ensure_ascii=False)
        for dado in ["Fulano", "SSC0621", "7.5", "90", "2026", "Modelagem", "08:10"]:
            with self.subTest(dado=dado):
                self.assertNotIn(dado, texto)
        self.assertIn("Disciplina", texto)


class TesteInterpretar(unittest.TestCase):
    def test_pedidos(self):
        for esperado, frases in {
            "atualizar": ["atualizar o Júpiter", "Jarvis, abre o júpiter web", "entra no Júpiter por favor"],
            "aulas": ["quais minhas aulas amanhã?", "quais são as minhas aulas de amanhã", "que aulas eu tenho hoje",
                      "tenho aula na sexta-feira", "qual a minha próxima aula", "que horas é minha aula amanhã",
                      "quais aulas eu tenho depois de amanhã", "eu vou ter aula amanhã alguma coisa",
                      "vou ter aula amanhã?", "tenho aula hoje?", "tem aula na quinta?", "amanhã eu tenho aula",
                      "será que eu tenho aula hoje", "vai ter aula amanhã ou não", "que horas começa minha aula",
                      "o que eu tenho de aula na segunda", "quando é minha próxima aula"],
            "notas": ["saiu nota nova?", "saíram as notas", "tem alguma nota nova", "quais minhas notas",
                      "qual foi minha nota em cálculo", "quanto eu tirei em SMA 353", "já saiu a nota de cálculo"],
            "creditos": ["quantos créditos faltam pra formar?", "quantos créditos eu já tenho"],
            "outros": ["quando é a matrícula", "qual o prazo de matrícula",
                       "como estão meus requerimentos"],
            None: ["aulas de violão no youtube", "criar nota compras", "obsidian buscar minhas notas",
                   "tocar júpiter", "abrir chrome", "que horas são", "qual a distância até júpiter",
                   "nova nota", "quanto é dois mais dois", "a aula foi boa",
                   "não vou ter aula amanhã", "tenho aula de violão amanhã", "me lembra que tenho aula amanhã"],
        }.items():
            for frase in frases:
                with self.subTest(frase=frase):
                    self.assertEqual(interpretar(frase), esperado)


class TesteServico(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        for nome, valor in [("PASTA", self.pasta), ("ARQUIVO", self.pasta / "jupiter.json"),
                            ("DIAGNOSTICO", self.pasta / "diagnostico.json")]:
            p = patch.object(servico, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.lido = {"grade": GRADE, "notas": NOTAS + _creditos(_LINHAS_CREDITOS), "estrutura": [],
                     "nomes": {"SSC0621": "Modelagem", "SMA0353": "Cálculo I"}}
        p = patch.object(servico, "ler_site", side_effect=self._ler)
        self.ler_site = p.start()
        self.addCleanup(p.stop)

    def _ler(self, siglas_sem_nome, diagnostico, lido):
        lido.update(self.lido)

    # 2026-12-23 é uma quarta-feira
    def _aulas(self, frase, hora="10:00"):
        return servico.responder_aulas(frase, datetime.fromisoformat(f"2026-12-23T{hora}"))

    def test_sem_leitura(self):
        self.assertIn("atualizar o Júpiter", self._aulas("quais minhas aulas amanhã"))
        self.assertIn("atualizar o Júpiter", servico.responder_notas("saiu nota nova"))

    def test_aulas(self):
        servico._ler_e_guardar()
        self.assertEqual(self._aulas("quais minhas aulas amanhã"),
                         "Amanhã, pela sua grade, você tem Cálculo I das 08:10 às 09:00.")
        self.assertIn("Hoje você não tem aula", self._aulas("tenho aula hoje"))
        self.assertTrue(self._aulas("qual minha próxima aula").startswith("Amanhã"))
        self.assertIn("Modelagem das 08:10 às 09:50 e Modelagem das 14:20", self._aulas("aulas na segunda-feira"))

    def test_proxima_aula_quando_as_de_hoje_acabaram(self):
        self.lido["grade"] = _grade(("08:10", "09:00", {"qua": "SSC0621"}))
        servico._ler_e_guardar()
        self.assertTrue(self._aulas("próxima aula", "08:30").startswith("Hoje"))
        self.assertTrue(self._aulas("próxima aula").startswith("Quarta"))

    def test_nota_nova(self):
        self.assertNotIn("nota nova", servico._ler_e_guardar())
        self.assertIn("não havia nota nova", servico.responder_notas("saiu nota nova"))
        self.lido["notas"] = json.loads(json.dumps(NOTAS))
        self.lido["notas"][0]["linhas"][3][3] = "9,0"
        self.assertIn("Saiu nota nova: 9,0 em Cálculo I.", servico._ler_e_guardar())
        self.assertIn("9,0 em Cálculo I", servico.responder_notas("saiu nota nova"))
        self.assertIn("7,5 em Modelagem", servico.responder_notas("qual minha nota em modelagem"))
        self.assertIn("7,5 em Modelagem", servico.responder_notas("quanto tirei em ssc 0621"))
        self.assertIn("não achei nota de fisica", servico.responder_notas("qual minha nota em física"))

    def test_creditos(self):
        self.assertIn("atualizar o Júpiter", servico.responder_creditos())
        servico._ler_e_guardar()
        self.assertIn("Obrigatórios, 160 exigidos, e você tem 90 de aula e 12 de trabalho; Eletivos",
                      servico.responder_creditos())

    def test_tela_ilegivel_nao_apaga_o_que_sabia(self):
        servico._ler_e_guardar()
        self.lido.update(grade=[], notas=[])
        self.assertIn("não consegui ler", servico._ler_e_guardar())
        self.assertIn("Cálculo I", self._aulas("quais minhas aulas amanhã"))
        self.assertIn("7,5", servico.responder_notas("quais minhas notas"))

    def test_atualizar_em_segundo_plano(self):
        pronto, falas = threading.Event(), []

        def avisar(texto):
            falas.append(texto)
            pronto.set()

        self.assertIn("Entre com a sua senha", servico.atualizar(avisar))
        self.assertTrue(pronto.wait(5))
        self.assertEqual(falas, ["Li o Júpiter."])
        self.assertIn("Acabei de ler", servico.atualizar(avisar))
        self.assertEqual(self.ler_site.call_count, 1)

    def test_cancelar_no_meio_guarda_o_diagnostico(self):
        def cancelar(siglas_sem_nome, diagnostico, lido):
            lido["estrutura"] = [{"pagina": "Grade horária"}]
            raise KeyboardInterrupt

        self.ler_site.side_effect = cancelar
        self.assertEqual(servico.main(), 1)
        self.assertEqual(json.loads(servico.DIAGNOSTICO.read_text(encoding="utf-8")), [{"pagina": "Grade horária"}])
        self.assertFalse(servico.ARQUIVO.exists())

    def test_falha_e_avisada_e_deixa_tentar_de_novo(self):
        self.ler_site.side_effect = servico.ErroJupiter("Você fechou a janela.")
        for _ in range(2):
            pronto, falas = threading.Event(), []
            servico.atualizar(lambda t: (falas.append(t), pronto.set()))
            self.assertTrue(pronto.wait(5))
            self.assertEqual(falas, ["Você fechou a janela."])


class TestePrivacidade(unittest.TestCase):
    def test_resposta_nao_vai_para_a_ia(self):
        simulados = ["pyautogui", "keyboard", "config", "core.listener", "core.voice", "core.memory",
                     "services.app_finder", "services.spotify_service", "services.obsidian_service",
                     "services.system_service", "services.windows_service", "services.whatsapp_service",
                     "services.gemini_service"]
        mocks = {nome: MagicMock(name=nome) for nome in simulados}
        mocks["config"].ENVIAR_DADOS_PESSOAIS = True
        with patch.dict(sys.modules, mocks):
            for nome in ("core.brain", "core.actions", "main"):
                sys.modules.pop(nome, None)
                self.addCleanup(sys.modules.pop, nome, None)
            principal = importlib.import_module("main")
            with patch.object(principal, "responder_jupiter", return_value="7,5 em Cálculo") as responder:
                principal.ouvir.return_value = "quais minhas notas"
                principal.ciclo_de_comando()
        responder.assert_called_once()
        gemini = mocks["services.gemini_service"]
        gemini.pensar.assert_not_called()
        gemini.adicionar_ao_historico.assert_not_called()
        self.assertEqual(mocks["core.voice"].falar.call_args.args[0], "7,5 em Cálculo")

    def test_pergunta_seguinte_nao_leva_as_notas(self):
        """Nem para o Gemini, nem para o texto da pesquisa na internet"""
        simulados = ["pyautogui", "keyboard", "config", "core.listener", "core.voice", "core.memory",
                     "services.app_finder", "services.spotify_service", "services.obsidian_service",
                     "services.system_service", "services.windows_service", "services.whatsapp_service"]
        mocks = {nome: MagicMock(name=nome) for nome in simulados}
        mocks["config"].ENVIAR_DADOS_PESSOAIS = True
        mocks["services.obsidian_service"].buscar_aprendizado.return_value = []
        with patch.dict(sys.modules, mocks):
            for nome in ("core.brain", "core.actions", "main", "services.gemini_service"):
                sys.modules.pop(nome, None)
                self.addCleanup(sys.modules.pop, nome, None)
            principal = importlib.import_module("main")
            gemini = sys.modules["services.gemini_service"]
            respostas = [da_ia("pesquisar", "cotação do dólar hoje"),
                         {"resposta": "Cinco reais."}]
            with patch.object(principal, "responder_jupiter", return_value="7,5 em Cálculo"), \
                    patch.object(gemini, "_consultar", side_effect=respostas) as consultar, \
                    patch.object(gemini, "pesquisar", return_value="- Dólar a R$ 5") as pesquisar:
                for frase in ("quais minhas notas", "quanto está o dólar"):
                    principal.ouvir.return_value = frase
                    principal.ciclo_de_comando()
        pesquisar.assert_called_once_with("cotação do dólar hoje", False)
        self.assertEqual(consultar.call_count, 2)
        # Só as mensagens: as instruções citam "quais minhas notas" como exemplo de comando
        enviado = str([chamada.args[0] for chamada in consultar.call_args_list])
        self.assertIn("quanto está o dólar", enviado)
        for dado in ("7,5", "Cálculo", "minhas notas"):
            self.assertNotIn(dado, enviado)


if __name__ == "__main__":
    unittest.main()
