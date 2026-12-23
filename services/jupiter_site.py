"""
Abre o JúpiterWeb no Edge ou no Chrome já instalado, espera a pessoa entrar e lê as telas.

Quem digita a senha é a pessoa, na página da USP. O Jarvis não lê nem guarda a senha, e
o navegador é temporário: os cookies somem quando ele fecha. A leitura só abre páginas;
nada é enviado, solicitado ou alterado.
"""

import re
import time
from urllib.parse import urljoin, urlparse

from services.jupiter_leitura import descrever_estrutura, mascarar, sem_acento

URL_LOGIN = "https://uspdigital.usp.br/jupiterweb/webLogin.jsp"
URL_DISCIPLINA = "https://uspdigital.usp.br/jupiterweb/obterDisciplina?sgldis={}"
_LINK_GRADE = 'a[href*="gradeHoraria"]'

ESPERA_LOGIN = 300   # segundos para a pessoa entrar
ESPERA_TELA = 20
PAUSA = 2            # entre uma página e outra, para não pesar no site
MAX_PAGINAS = 12

_RE_NOTAS = re.compile(r"\bnotas?\b|\bhistorico\b|\bevolucao\b")
_RE_DIAGNOSTICO = re.compile(_RE_NOTAS.pattern + r"|\bcreditos?\b|\brequerimentos?\b|\bmatriculas?\b"
                             r"|\bcalendario\b|\bresumo\b|\bgrade curricular\b")
# Páginas que podem pedir, emitir ou mudar alguma coisa ficam de fora
_RE_NAO_ABRIR = re.compile(r"\b(?:tranca\w*|cancela\w*|emi(?:tir|ssao)|solicita\w*|inscri\w*|incluir|excluir"
                           r"|alterar|atestado|sair|senha)\b")

_JS_TABELAS = r"""
() => {
  const texto = e => (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim();
  const tabelas = [];
  // As grades do Júpiter usam o jqGrid, que separa os títulos das linhas
  for (const t of document.querySelectorAll('table.ui-jqgrid-btable')) {
    const colunas = [...document.querySelectorAll('th[id]')]
      .filter(h => h.id.startsWith(t.id + '_'))
      .map(h => ({nome: h.id, titulo: texto(h)}));
    const linhas = [...t.querySelectorAll('tr.jqgrow')].map(l => {
      const valores = {};
      for (const c of l.cells) valores[c.getAttribute('aria-describedby')] = texto(c);
      return colunas.map(c => valores[c.nome] || '');
    });
    tabelas.push({id: t.id, colunas, linhas});
  }
  for (const t of document.querySelectorAll('table')) {
    if (t.closest('.ui-jqgrid') || t.querySelector('table')) continue;
    const linhas = [...t.rows].map(l => [...l.cells].map(texto)).filter(l => l.some(v => v));
    if (linhas.length) tabelas.push({id: t.id, colunas: [], linhas});
  }
  return tabelas;
}
"""


class ErroJupiter(Exception):
    """A mensagem é falada para a pessoa"""


def _abrir_navegador(playwright):
    from playwright.sync_api import Error
    for canal in ("msedge", "chrome"):
        try:
            return playwright.chromium.launch(channel=canal, headless=False)
        except Error as e:
            print(f"[Júpiter] Não consegui abrir o {canal}: {str(e).splitlines()[0]}")
    raise ErroJupiter("Não consegui abrir o Edge nem o Chrome para entrar no Júpiter.")


def _esperar_login(contexto):
    """A página em que a pessoa entrou. Só procura o menu do aluno; não olha os campos"""
    from playwright.sync_api import Error
    limite = time.monotonic() + ESPERA_LOGIN
    while time.monotonic() < limite:
        paginas = contexto.pages
        if not paginas:
            raise ErroJupiter("Você fechou a janela do Júpiter, então não li nada.")
        for pagina in paginas:
            try:
                if pagina.query_selector(_LINK_GRADE):
                    return pagina
            except Error:
                pass  # a página estava trocando
        try:
            paginas[0].wait_for_timeout(1000)
        except Error:
            pass  # a janela fechou; a próxima volta confere
    raise ErroJupiter("O tempo para entrar no Júpiter acabou. Quando quiser, peça de novo.")


def _minimizar(contexto, pagina):
    """Depois do login a janela não precisa ficar na frente"""
    try:
        cdp = contexto.new_cdp_session(pagina)
        janela = cdp.send("Browser.getWindowForTarget")["windowId"]
        cdp.send("Browser.setWindowBounds", {"windowId": janela, "bounds": {"windowState": "minimized"}})
    except Exception as e:
        print(f"[Júpiter] Não consegui minimizar a janela: {e}")


def _tabelas(pagina) -> list[dict]:
    from playwright.sync_api import Error
    tabelas = []
    for quadro in pagina.frames:
        try:
            tabelas += quadro.evaluate(_JS_TABELAS)
        except Error:
            pass  # quadro que ainda não carregou ou de outro site
    return tabelas


def _links(pagina) -> list[tuple[str, str]]:
    """(texto, endereço) dos links do menu que levam a outras páginas do JúpiterWeb"""
    brutos = pagina.eval_on_selector_all(
        "a[href]", "links => links.map(a => [a.textContent.replace(/\\s+/g, ' ').trim(), a.getAttribute('href')])")
    links = {}
    for texto, href in brutos:
        url = urljoin(pagina.url, href)
        partes = urlparse(url)
        if (partes.scheme == "https" and partes.hostname == urlparse(URL_LOGIN).hostname
                and partes.path.startswith("/jupiterweb/")):
            links.setdefault(url.split("#")[0], texto)
    return [(texto, url) for url, texto in links.items()]


def _escolher(links, regex):
    escolhidos = []
    for texto, url in links:
        nome = sem_acento(texto)
        if regex.search(nome) and not _RE_NAO_ABRIR.search(nome) and "gradeHoraria" not in url:
            escolhidos.append((texto, url))
    return escolhidos[:MAX_PAGINAS]


def _ler_grade(pagina) -> list[dict]:
    from playwright.sync_api import Error
    pagina.goto(urljoin(pagina.url, pagina.get_attribute(_LINK_GRADE, "href")))
    try:
        # O botão só funciona depois que a lista de cursos carrega
        pagina.wait_for_selector('option[value="1"]', state="attached", timeout=ESPERA_TELA * 1000)
        pagina.click("#buscar", timeout=ESPERA_TELA * 1000)
        pagina.wait_for_selector('[aria-describedby^="tableGradeHoraria_"]', state="attached",
                                 timeout=ESPERA_TELA * 1000)
    except Error as e:
        print(f"[Júpiter] A grade horária não apareceu: {str(e).splitlines()[0]}")
    return _tabelas(pagina)


def _abrir_e_ler(pagina, url) -> list[dict]:
    from playwright.sync_api import Error
    pagina.wait_for_timeout(PAUSA * 1000)
    try:
        pagina.goto(url, timeout=ESPERA_TELA * 1000)
        # As tabelas são preenchidas depois que a página abre
        pagina.wait_for_load_state("networkidle", timeout=ESPERA_TELA * 1000)
    except Error as e:
        print(f"[Júpiter] Uma página não abriu direito: {str(e).splitlines()[0]}")
    return _tabelas(pagina)


def _ler_nomes(pagina, siglas) -> dict[str, str]:
    from playwright.sync_api import Error
    nomes = {}
    for sigla in siglas:
        pagina.wait_for_timeout(PAUSA * 1000)
        try:
            pagina.goto(URL_DISCIPLINA.format(sigla), timeout=ESPERA_TELA * 1000)
            achado = re.search(rf"Disciplina:\s*{sigla}\s*-\s*([^\n]+)", pagina.inner_text("body"))
        except Error:
            continue
        if achado:
            nomes[sigla] = achado[1].strip()
    return nomes


def ler_site(siglas_sem_nome, diagnostico=False) -> dict:
    """
    Abre a janela, espera o login e lê. siglas_sem_nome recebe as tabelas da grade
    e devolve as siglas cujo nome falta buscar.
    Retorna {"grade": tabelas, "notas": tabelas, "nomes": {...}, "estrutura": [...]}.
    """
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ErroJupiter("Falta instalar o Playwright. Rode de novo a instalação das dependências.")

    with sync_playwright() as playwright:
        navegador = _abrir_navegador(playwright)
        try:
            contexto = navegador.new_context(no_viewport=True, accept_downloads=False)
            contexto.new_page().goto(URL_LOGIN)
            pagina = _esperar_login(contexto)
            _minimizar(contexto, pagina)

            links = _links(pagina)
            grade = _ler_grade(pagina)
            paginas = {url: _abrir_e_ler(pagina, url)
                       for _, url in _escolher(links, _RE_DIAGNOSTICO if diagnostico else _RE_NOTAS)}
            textos = {url: texto for texto, url in links}
            notas = [t for url, tabelas in paginas.items()
                     if _RE_NOTAS.search(sem_acento(textos[url])) for t in tabelas]
            estrutura = []
            if diagnostico:
                estrutura = [{"menu": [mascarar(texto) for texto, _ in links]},
                             {"pagina": "Grade horária", "tabelas": descrever_estrutura(grade)}]
                estrutura += [{"pagina": mascarar(textos[url]),
                               # O endereço pode ter o número USP, então só vai o caminho
                               "caminho": re.sub(r"\d", "9", urlparse(url).path),
                               "tabelas": descrever_estrutura(tabelas)}
                              for url, tabelas in paginas.items()]
            nomes = _ler_nomes(pagina, siglas_sem_nome(grade))
            return {"grade": grade, "notas": notas, "nomes": nomes, "estrutura": estrutura}
        except Error as e:
            print(f"[Júpiter] {str(e).splitlines()[0]}")
            raise ErroJupiter("Não consegui ler o Júpiter. O site pode estar fora do ar, "
                              "ou a janela foi fechada antes da hora.")
        finally:
            navegador.close()
