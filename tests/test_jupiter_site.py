"""
Testa a leitura num navegador de verdade, com páginas inventadas no lugar do site.
É pulado se o Playwright ou o Chromium dele não estiver instalado. Para usar outro
Chromium, ponha o caminho dele na variável CHROMIUM.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:
    raise unittest.SkipTest("Playwright não instalado")

from services import jupiter_site as site  # noqa: E402
from services.jupiter_leitura import ler_aulas, ler_creditos, ler_notas  # noqa: E402

_CHROMIUM = os.getenv("CHROMIUM")
_MENU = """<a href="gradeHoraria?codmnu=4759">Grade horária</a> <a href="notas?codmnu=1">Notas e faltas</a>
<a href="evolucaoCurso?codpes=7654321">Evolução no curso</a>
<a href="#">Calendário Escolar</a> <a href="calendario">2026</a> <a href="creditos">Créditos</a>
<a href="fazer">Fazer Matrícula</a>
<a href="remover">Remoção de matrículas do semestre atual</a> <a href="pedir">Requerimento de matrícula</a>
<a href="efetivar">Etapa Virtual de Efetivação de Matrícula</a>
<a href="https://exemplo.com/notas">Notas de fora</a>"""
_PAGINAS = {
    # A pessoa digita e envia sozinha; aqui a própria página faz isso
    "webLogin.jsp": """<form action="principal"><input name="codpes"><input name="senusu" type="password"></form>
        <script>setTimeout(() => document.forms[0].submit(), 500)</script>""",
    "principal": _MENU,
    "gradeHoraria": _MENU + """<select id="curso"></select><button id="buscar">Buscar</button><div id="g"></div><script>
        setTimeout(() => curso.innerHTML = '<option value="1">Curso</option>', 300);
        buscar.onclick = () => setTimeout(() => {
          const c = ['ini','fim','seg','ter','qua','qui','sex','sab'], v = ['08:10','09:50','SSC0621-2026201'];
          g.innerHTML = '<div class="ui-jqgrid"><table><tr>'
            + c.map(n => `<th id="tableGradeHoraria_${n}">${n}</th>`).join('')
            + '</tr></table><table class="ui-jqgrid-btable" id="tableGradeHoraria"><tr class="jqgrow">'
            + c.map((n, i) => `<td aria-describedby="tableGradeHoraria_${n}">${v[i] || ''}</td>`).join('')
            + '</tr></table></div>'}, 300)</script>""",
    "notas": """<table><tr><td>Semestre</td><td>Disciplina</td><td>Nota</td></tr>
        <tr><td>2026/1</td><td>SMA0353 - Cálculo I</td><td>8,0</td></tr></table>""",
    # Como no site real, a tabela existe desde o começo e só se enche depois de buscar
    "evolucaoCurso": """<table><tr><td>Aluno</td><td>Fulano</td></tr></table>
        <button onclick="location='pedir'">Requerimento de Engenharia</button> <a href="fazer">Engenharia</a>
        <div id="lista"></div><div id="g"></div><table id="creditos"><tr><td></td><td>Obrigatórios</td></tr>
        <tr><td>Créditos (ou CH) exigidos pelo currículo</td><td></td></tr>
        <tr><td>Créditos Aula adquiridos</td><td></td></tr><tr><td>Créditos Trabalho adquiridos</td><td></td></tr>
        </table><script>setTimeout(() => {
          lista.innerHTML = '<span class="ui-button">Engenharia de Computação</span>';
          lista.onclick = abrir}, 500);
        const abrir = () => setTimeout(() => {
          g.innerHTML = '<div class="aprovado" title="SSC0621 com 7,5">SSC0621</div>';
          [160, 90, 12].forEach((n, i) => { creditos.rows[i + 1].cells[1].textContent = n; })}, 300)</script>""",
    "calendario": "<p>Calendário</p>",
    "obterDisciplina": "<p>Disciplina: SSC0621 - Modelagem</p>",
}


class TesteSite(unittest.TestCase):
    def setUp(self):
        self.visitadas = []
        teste = self

        class Navegador:
            def __init__(self, playwright):
                self.real = playwright.chromium.launch(executable_path=_CHROMIUM)
                self.close = self.real.close

            def new_context(self, **opcoes):
                contexto = self.real.new_context(**opcoes)
                contexto.route("**/*", teste._atender)
                return contexto

        for nome, valor in [("_abrir_navegador", Navegador), ("PAUSA", 0), ("ESPERA_TELA", 5),
                            ("ESPERA_QUADRO", 1), ("ESPERA_DADOS", 1)]:
            p = patch.object(site, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        try:
            with sync_playwright() as p:
                p.chromium.launch(executable_path=_CHROMIUM).close()
        except Error:
            self.skipTest("Chromium do Playwright não instalado")

    def _atender(self, rota):
        nome = rota.request.url.split("?")[0].rsplit("/", 1)[-1]
        self.visitadas.append(nome)
        if nome == "nunca":
            return  # sem resposta, o quadro nunca termina de carregar
        rota.fulfill(body=_PAGINAS.get(nome, ""), content_type="text/html; charset=utf-8")

    def test_le_grade_e_notas(self):
        lido = site.ler_site(lambda grade: [a["sigla"] for a in ler_aulas(grade)])
        self.assertEqual(ler_aulas(lido["grade"]),
                         [{"dia": 0, "inicio": "08:10", "fim": "09:50", "sigla": "SSC0621"}])
        self.assertEqual(ler_notas(lido["notas"]), [{"sigla": "SMA0353", "periodo": "2026/1", "nota": "8,0"}])
        self.assertEqual(lido["nomes"], {"SSC0621": "Modelagem"})
        self.assertEqual(ler_creditos(lido["notas"]),
                         [{"tipo": "Obrigatórios", "exigidos": 160, "aula": 90, "trabalho": 12}])
        self.assertNotIn("calendario", self.visitadas)

    def test_diagnostico_abre_mais_telas_mas_nenhuma_que_altera(self):
        lido = site.ler_site(lambda grade: [], diagnostico=True)
        self.assertIn("calendario", self.visitadas)
        self.assertFalse({"creditos", "fazer", "remover", "pedir", "efetivar"} & set(self.visitadas))
        texto = str(lido["estrutura"])
        self.assertIn("DIV | aprovado", texto)
        for dado in ["Fulano", "7654321", "SMA0353", "SSC0621", "8,0", "7,5", "160"]:
            self.assertNotIn(dado, texto)

    def test_quadro_travado_nao_para_a_leitura(self):
        """No site real, a leitura ficou parada para sempre numa página assim"""
        telas = {"notas": '<iframe src="nunca"></iframe>' + _PAGINAS["notas"]}
        with patch.dict(_PAGINAS, telas), patch.object(site, "ESPERA_TELA", 2):
            lido = site.ler_site(lambda grade: [], diagnostico=True)
        self.assertEqual([n["nota"] for n in ler_notas(lido["notas"])], ["8,0"])
        self.assertIn("calendario", self.visitadas)
        notas = next(p for p in lido["estrutura"] if p.get("caminho", "").endswith("/notas"))
        self.assertEqual(notas["situacao"], "TimeoutError")

    def test_pagina_que_nao_responde_e_pulada(self):
        with patch.dict(_PAGINAS, {"notas": "<script>setTimeout(() => { for (;;); }, 100)</script>"}), \
                patch.object(site, "ESPERA_TELA", 2):
            lido = site.ler_site(lambda grade: [])
        self.assertEqual(lido["notas"], [])
        self.assertTrue(ler_aulas(lido["grade"]))

    def test_nenhum_formulario_e_enviado(self):
        formulario = """<form method="post" action="enviar"></form>
            <script>setTimeout(() => document.forms[0].submit(), 100)</script>"""
        with patch.dict(_PAGINAS, {"notas": formulario + _PAGINAS["notas"]}):
            site.ler_site(lambda grade: [])
        self.assertIn("notas", self.visitadas)
        self.assertNotIn("enviar", self.visitadas)

    def test_para_no_limite_de_tempo(self):
        with patch.object(site, "LIMITE_LEITURA", 0):
            lido = site.ler_site(lambda grade: [])
        self.assertTrue(lido["grade"])
        self.assertNotIn("notas", self.visitadas)

    def test_desiste_se_ninguem_entrar(self):
        with patch.object(site, "ESPERA_LOGIN", 1), patch.dict(_PAGINAS, {"webLogin.jsp": "<form></form>"}):
            with self.assertRaisesRegex(site.ErroJupiter, "tempo"):
                site.ler_site(lambda grade: [])


if __name__ == "__main__":
    unittest.main()
