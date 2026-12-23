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
ESPERA_DADOS = 8     # para as tabelas da tela se encherem
ESPERA_QUADRO = 5    # uma parte da página que não responde é pulada
LIMITE_LEITURA = 180  # depois do login; o que não der tempo fica de fora
PAUSA = 2            # entre uma página e outra, para não pesar no site
MAX_PAGINAS = 12

# Só telas de consulta, pelo nome inteiro no menu. Um nome parecido, como "Requerimento
# de matrícula" ou "Fazer Matrícula", pode ser uma tela que pede ou muda alguma coisa
_RE_EVOLUCAO = re.compile(r"evolucao no curso")
_RE_NOTAS = re.compile(r"notas?(?: e (?:faltas?|frequencias?))?|historico escolar|" + _RE_EVOLUCAO.pattern)
# Os links do menu Calendário Escolar são só o ano
_RE_DIAGNOSTICO = re.compile(_RE_NOTAS.pattern + r"|20\d\d")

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

_JS_LINKS = r"""
() => [...document.querySelectorAll('a[href]')]
  .map(a => [a.textContent.replace(/\s+/g, ' ').trim(), a.getAttribute('href')])
"""

# O que a tela tem além das tabelas, para o diagnóstico
_JS_TELA = r"""
() => {
  const texto = e => (e.innerText || e.value || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  const controles = [...document.querySelectorAll(
      'select, button, input[type=button], input[type=submit], [role=button], .ui-button, .ui-state-default')]
    .map(e => ({tipo: e.tagName + ' ' + (e.type || ''), id: e.id, classe: String(e.className), nome: e.name || '',
                texto: e.tagName === 'SELECT' ? e.options.length + ' opções' : texto(e)}));
  // Disciplinas fora de tabelas simples: a cor ou a classe diz se foi aprovada
  const grupos = {};
  for (const e of document.querySelectorAll('body *')) {
    if (e.children.length > 3 || !/\b([A-Z]{3}\d{4}|\d{7})\b/.test(e.textContent)) continue;
    if (['SCRIPT', 'STYLE', 'OPTION'].includes(e.tagName)) continue;
    const p = e.parentElement;
    const chave = [e.tagName, e.className, getComputedStyle(e).backgroundColor, p.tagName, p.className].join(' | ');
    grupos[chave] = grupos[chave] || {elemento: chave, total: 0, id: e.id, texto: texto(e), dica: e.title};
    grupos[chave].total++;
  }
  return [{controles, disciplinas: Object.values(grupos).slice(0, 40),
           quadros: document.querySelectorAll('iframe, frame, embed, object').length}];
}
"""

# Clica uma vez no botão com o nome do curso e devolve true; false se ainda não apareceu.
# O texto precisa parecer um curso, para nunca apertar outro botão
_JS_CLICAR_CURSO = r"""
() => {
  const curso = new RegExp('engenharia|bacharelado|licenciatura|ciências? |sistemas de informação'
    + '|matemática|física|química|estatística', 'i');
  const outros = /matr[ií]cula|requer|solicit|emitir|enviar|gravar|salvar|excluir|remover|cancelar/i;
  const botoes = 'button, input[type=button], a, [role=button], [role=tab], [onclick], .ui-button, .ui-state-default';
  for (const e of document.querySelectorAll('body *')) {
    const texto = (e.innerText || e.value || '').trim();
    if (!texto || texto.length > 120 || !curso.test(texto) || outros.test(texto)) continue;
    if (/\b[A-Z]{3}\d{4}\b/.test(texto) || !e.getClientRects().length) continue;
    const alvo = e.closest(botoes) || (getComputedStyle(e).cursor === 'pointer' ? e : null);
    if (!alvo || (alvo.innerText || alvo.value || '').trim().length > 120) continue;
    const href = alvo.getAttribute('href') || '';
    if (alvo.type === 'submit' && alvo.form) continue;
    if (href && !href.startsWith('#') && !href.toLowerCase().startsWith('javascript:')) continue;
    alvo.click();
    return true;
  }
  return false;
}
"""

_JS_TEM_CREDITOS = r"""
() => [...document.querySelectorAll('#creditos td')].some(c => /^\d+$/.test(c.textContent.trim()))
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
                pagina.wait_for_selector(_LINK_GRADE, state="attached", timeout=1000)
                return pagina
            except Error:
                pass  # ainda não entrou, ou a página estava trocando
    raise ErroJupiter("O tempo para entrar no Júpiter acabou. Quando quiser, peça de novo.")


def _so_consulta(rota):
    """Impede que qualquer formulário seja enviado durante a leitura"""
    pedido = rota.request
    if pedido.is_navigation_request() and pedido.method != "GET":
        rota.abort()
    else:
        rota.fallback()


def _minimizar(contexto, pagina):
    """Depois do login a janela não precisa ficar na frente"""
    try:
        cdp = contexto.new_cdp_session(pagina)
        janela = cdp.send("Browser.getWindowForTarget")["windowId"]
        cdp.send("Browser.setWindowBounds", {"windowId": janela, "bounds": {"windowState": "minimized"}})
    except Exception as e:
        print(f"[Júpiter] Não consegui minimizar a janela: {e}")


def _resumir(erro) -> str:
    return str(erro).splitlines()[0]


def _rodar_js(quadro, codigo):
    """
    Como quadro.evaluate, que espera para sempre se o quadro não termina de carregar.
    wait_for_function tem limite de tempo; o codigo precisa devolver uma lista.
    """
    return quadro.wait_for_function(codigo, polling=250, timeout=ESPERA_QUADRO * 1000).json_value()


def _tabelas(pagina) -> list[dict]:
    from playwright.sync_api import Error
    tabelas = []
    for quadro in pagina.frames:
        try:
            tabelas += _rodar_js(quadro, _JS_TABELAS)
        except Error:
            print("    (uma parte desta tela não respondeu e foi pulada)", flush=True)
    return tabelas


def _descrever_tela(pagina) -> list[dict]:
    """Botões, listas e disciplinas da tela, já mascarados"""
    from playwright.sync_api import Error
    try:
        tela, = _rodar_js(pagina.main_frame, _JS_TELA)
    except Error:
        return []
    for item in tela["controles"] + tela["disciplinas"]:
        for campo, valor in item.items():
            if campo in ("id", "nome", "classe"):
                item[campo] = re.sub(r"\d", "9", valor)
            elif campo in ("texto", "dica"):
                item[campo] = mascarar(valor)
    return [tela]


def _links(pagina) -> list[tuple[str, str]]:
    """(texto, endereço) dos links do menu que levam a outras páginas do JúpiterWeb"""
    brutos = _rodar_js(pagina.main_frame, _JS_LINKS)
    links = {}
    for texto, href in brutos:
        if not href or href.startswith("#"):
            continue  # só abre um submenu
        url = urljoin(pagina.url, href)
        partes = urlparse(url)
        if (partes.scheme == "https" and partes.hostname == urlparse(URL_LOGIN).hostname
                and partes.path.startswith("/jupiterweb/")):
            links.setdefault(url.split("#")[0], texto)
    return [(texto, url) for url, texto in links.items()]


def _escolher(links, regex):
    escolhidos = []
    for texto, url in links:
        if regex.fullmatch(sem_acento(texto)):
            escolhidos.append((texto, url))
    return escolhidos[:MAX_PAGINAS]


def _ler_grade(pagina) -> list[dict]:
    from playwright.sync_api import Error
    espera = ESPERA_TELA * 1000
    try:
        pagina.goto(urljoin(pagina.url, pagina.get_attribute(_LINK_GRADE, "href", timeout=espera)), timeout=espera)
        # O botão só funciona depois que a lista de cursos carrega
        pagina.wait_for_selector('option[value="1"]', state="attached", timeout=espera)
        # Um clique comum espera a tela ser desenhada, e a janela está minimizada
        pagina.dispatch_event("#buscar", "click", timeout=espera)
        pagina.wait_for_selector('[aria-describedby^="tableGradeHoraria_"]', state="attached", timeout=espera)
    except Error as e:
        print(f"    (a grade horária não apareceu: {_resumir(e)})", flush=True)
    return _tabelas(pagina)


def _abrir_curso(pagina) -> bool:
    """
    Em Evolução no curso, o conteúdo só aparece depois de clicar no botão com o nome
    do curso. É o único botão, além do Buscar, que o Jarvis aperta depois do login.
    """
    from playwright.sync_api import Error
    try:
        pagina.wait_for_function(_JS_CLICAR_CURSO, polling=250, timeout=ESPERA_DADOS * 1000)
        return True
    except Error:
        return False


def _buscar_evolucao(pagina):
    from playwright.sync_api import Error
    espera = ESPERA_DADOS * 1000
    clicou = _abrir_curso(pagina)
    try:
        if not clicou:
            pagina.dispatch_event("#buscar", "click", timeout=1000)
        pagina.wait_for_function(_JS_TEM_CREDITOS, polling=250, timeout=espera)
        pagina.wait_for_load_state("networkidle", timeout=espera)
    except Error:
        motivo = "cliquei no curso, mas eles não vieram" if clicou else "não achei o botão do curso"
        print(f"    (os créditos não apareceram: {motivo})", flush=True)
        for tela in _descrever_tela(pagina):
            for c in tela["controles"][:25]:
                print(f"      {c['tipo']} id={c['id']} classe={c['classe']} texto={c['texto']}", flush=True)


def _abrir_e_ler(pagina, url, evolucao=False) -> tuple[list[dict], str]:
    """As tabelas da página e como foi a abertura: "ok" ou o tipo do problema"""
    from playwright.sync_api import Error
    situacao = "ok"
    try:
        pagina.wait_for_timeout(PAUSA * 1000)
        resposta = pagina.goto(url, timeout=ESPERA_TELA * 1000)
        tipo = resposta.headers.get("content-type", "") if resposta else ""
        if tipo and "html" not in tipo:
            return [], tipo.split(";")[0]  # um PDF, por exemplo
        # As tabelas são preenchidas depois que a página abre
        pagina.wait_for_load_state("networkidle", timeout=ESPERA_DADOS * 1000)
    except Error as e:
        # Mesmo sem terminar de carregar, a tela pode já ter as tabelas
        situacao = type(e).__name__
    if evolucao and "/evolucaoCurso" in pagina.url:
        _buscar_evolucao(pagina)
    return _tabelas(pagina), situacao


def _ler_nomes(pagina, siglas, limite) -> dict[str, str]:
    from playwright.sync_api import Error
    nomes = {}
    for sigla in siglas:
        if time.monotonic() > limite:
            break
        try:
            pagina.wait_for_timeout(PAUSA * 1000)
            pagina.goto(URL_DISCIPLINA.format(sigla), timeout=ESPERA_TELA * 1000)
            texto = pagina.inner_text("body", timeout=ESPERA_QUADRO * 1000)
        except Error:
            continue
        achado = re.search(rf"Disciplina:\s*{sigla}\s*-\s*([^\n]+)", texto)
        if achado:
            nomes[sigla] = achado[1].strip()
    return nomes


def _ler_telas(contexto, pagina, siglas_sem_nome, diagnostico, lido):
    """Preenche lido aos poucos, para nada se perder se a leitura parar no meio"""
    limite = time.monotonic() + LIMITE_LEITURA
    print("Login feito. Agora é comigo: não precisa mexer em nada, leva até 3 minutos.", flush=True)
    contexto.route("**/*", _so_consulta)
    _minimizar(contexto, pagina)

    links = _links(pagina)
    escolhidos = _escolher(links, _RE_DIAGNOSTICO if diagnostico else _RE_NOTAS)
    if diagnostico:
        lido["estrutura"].append({"menu": [mascarar(texto) for texto, _ in links]})
    total = len(escolhidos) + 1

    print(f"[1 de {total}] Lendo: Grade horária", flush=True)
    lido["grade"] = _ler_grade(pagina)
    if diagnostico:
        lido["estrutura"].append({"pagina": "Grade horária", "tabelas": descrever_estrutura(lido["grade"])})

    for n, (texto, url) in enumerate(escolhidos, 2):
        if time.monotonic() > limite:
            print("O tempo acabou; vou parar por aqui com o que já li.", flush=True)
            break
        print(f"[{n} de {total}] Lendo: {texto}", flush=True)
        tabelas, situacao = _abrir_e_ler(pagina, url, _RE_EVOLUCAO.fullmatch(sem_acento(texto)) is not None)
        if situacao != "ok":
            print(f"    (não abriu por completo: {situacao})", flush=True)
        if _RE_NOTAS.fullmatch(sem_acento(texto)):
            lido["notas"] += tabelas
        if diagnostico:
            lido["estrutura"].append({
                "pagina": mascarar(texto), "situacao": situacao,
                # O endereço pode ter o número USP, então só vai o caminho
                "caminho": re.sub(r"\d", "9", urlparse(url).path),
                "tela": _descrever_tela(pagina),
                "tabelas": descrever_estrutura(tabelas)})

    siglas = siglas_sem_nome(lido["grade"])
    if siglas:
        print("Buscando os nomes das disciplinas...", flush=True)
        lido["nomes"].update(_ler_nomes(pagina, siglas, limite))


def ler_site(siglas_sem_nome, diagnostico=False, lido=None) -> dict:
    """
    Abre a janela, espera o login e lê. siglas_sem_nome recebe as tabelas da grade
    e devolve as siglas cujo nome falta buscar.
    Retorna {"grade": tabelas, "notas": tabelas, "nomes": {...}, "estrutura": [...]}.
    Quem passa o próprio lido fica com o que já foi lido mesmo se a leitura for cancelada.
    """
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise ErroJupiter("Falta instalar o Playwright. Rode de novo a instalação das dependências.")

    lido = {} if lido is None else lido
    lido.update(grade=[], notas=[], nomes={}, estrutura=[])
    entrou = False
    try:
        with sync_playwright() as playwright:
            navegador = _abrir_navegador(playwright)
            contexto = navegador.new_context(no_viewport=True, accept_downloads=False)
            contexto.new_page().goto(URL_LOGIN)
            pagina = _esperar_login(contexto)
            entrou = True
            _ler_telas(contexto, pagina, siglas_sem_nome, diagnostico, lido)
            navegador.close()
    except Error as e:
        print(f"[Júpiter] {_resumir(e)}", flush=True)
        if not entrou:
            raise ErroJupiter("Não consegui abrir o Júpiter. O site pode estar fora do ar, "
                              "ou a janela foi fechada antes da hora.")
        # Depois do login, vale o que já foi lido
    return lido
