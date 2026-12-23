"""
Entende as tabelas do JúpiterWeb. Não acessa a internet nem o disco: recebe o
que services/jupiter_site.py leu da tela e devolve aulas e notas.

Cada tabela é {"id": str, "colunas": [{"nome": str, "titulo": str}], "linhas": [[str]]}.
Nas tabelas simples "colunas" vem vazio, e os títulos são uma das linhas.
"""

import re
import unicodedata

DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")
_ID_GRADE = "tableGradeHoraria"
_RE_HORA = re.compile(r"\b([01]?\d|2[0-3])[:h]([0-5]\d)\b")
_RE_NOTA = re.compile(r"(?:10|\d)(?:[.,]\d{1,2})?")
# O que vem depois do hífen é o código da turma, que também pode ter 7 números
_RE_SIGLA = re.compile(r"\b([A-Z]{3}\d{4}|[A-Z0-9]{3}\d{4})\b(?:\s*-\s*\w+)?")


def sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def achar_siglas(texto: str) -> list[str]:
    """Siglas como SSC0621, ou só com números (0303212) se não houver nenhuma com letras"""
    siglas = list(dict.fromkeys(_RE_SIGLA.findall(texto)))
    return [s for s in siglas if s[0].isalpha()] or siglas[:1]


# ----------------------------------------------------------------------
# Grade horária
# ----------------------------------------------------------------------
def _minutos(hora: str) -> int:
    return int(hora[:2]) * 60 + int(hora[3:])


def ler_aulas(tabelas: list[dict]) -> list[dict] | None:
    """[{"dia": 0 a 6, "inicio": "08:10", "fim": "09:50", "sigla": ...}], ou None se não achou a grade"""
    tabela = next((t for t in tabelas if t["id"] == _ID_GRADE), None)
    if tabela is None:
        return None
    nomes = [c["nome"].removeprefix(_ID_GRADE + "_") for c in tabela["colunas"]]
    if not set(DIAS[:5]) <= set(nomes):
        return None

    aulas = []
    for linha in tabela["linhas"]:
        fora_dos_dias = " ".join(v for n, v in zip(nomes, linha) if n not in DIAS)
        horas = [f"{int(h):02d}:{m}" for h, m in _RE_HORA.findall(fora_dos_dias)]
        siglas = [(DIAS.index(n), s) for n, v in zip(nomes, linha) if n in DIAS for s in achar_siglas(v)]
        if siglas and len(horas) < 2:
            return None  # sem o horário, a resposta sairia errada
        aulas += [{"dia": d, "inicio": horas[0], "fim": horas[1], "sigla": s} for d, s in siglas]
    return _juntar_seguidas(aulas)


def _juntar_seguidas(aulas: list[dict]) -> list[dict]:
    """A grade tem uma linha por horário; aulas seguidas da mesma disciplina viram uma só"""
    juntas = []
    for aula in sorted(aulas, key=lambda a: (a["dia"], a["sigla"], a["inicio"])):
        anterior = juntas[-1] if juntas else None
        if (anterior and (anterior["dia"], anterior["sigla"]) == (aula["dia"], aula["sigla"])
                and _minutos(aula["inicio"]) - _minutos(anterior["fim"]) <= 20):
            anterior["fim"] = max(anterior["fim"], aula["fim"])
        else:
            juntas.append(dict(aula))
    return sorted(juntas, key=lambda a: (a["dia"], a["inicio"]))


# ----------------------------------------------------------------------
# Notas
# ----------------------------------------------------------------------
def _titulos_e_linhas(tabela):
    if tabela["colunas"]:
        return [sem_acento(c["titulo"]).strip(" .:") for c in tabela["colunas"]], tabela["linhas"]
    for i, linha in enumerate(tabela["linhas"]):
        titulos = [sem_acento(v).strip(" .:") for v in linha]
        if _coluna_da_nota(titulos) is not None:
            return titulos, tabela["linhas"][i + 1:]
    return [], []


def _coluna_da_nota(titulos):
    """Só títulos sem dúvida: "nota da 2ª avaliação" não é a nota da disciplina"""
    for procurado in ("nota final", "media final", "nota"):
        if procurado in titulos:
            return titulos.index(procurado)
    return None


def ler_notas(tabelas: list[dict]) -> list[dict] | None:
    """[{"sigla": ..., "periodo": ..., "nota": "7,5" ou ""}], ou None se não achou nenhuma tabela de notas"""
    notas, achou = {}, False
    for tabela in tabelas:
        titulos, linhas = _titulos_e_linhas(tabela)
        coluna = _coluna_da_nota(titulos)
        if coluna is None:
            continue
        do_periodo = next((i for i, t in enumerate(titulos)
                           if re.search(r"\b(?:ano|semestre|periodo)\b", t)), None)
        for linha in linhas:
            if len(linha) != len(titulos):
                continue
            siglas = [s for i, v in enumerate(linha) if i != coluna for s in achar_siglas(v)]
            if not siglas:
                continue
            achou = True
            valor = linha[coluna].strip()
            periodo = linha[do_periodo].strip() if do_periodo is not None else ""
            nota = valor.replace(".", ",") if _RE_NOTA.fullmatch(valor) else ""
            if nota or (siglas[0], periodo) not in notas:
                notas[siglas[0], periodo] = nota
    if not achou:
        return None
    return [{"sigla": s, "periodo": p, "nota": n} for (s, p), n in notas.items()]


def ler_creditos(tabelas: list[dict]) -> list[dict] | None:
    """
    [{"tipo": "Obrigatórios", "exigidos": 100, "aula": 60, "trabalho": 4}] da tela Evolução
    no curso, ou None se os números não vieram.
    """
    tabela = next((t for t in tabelas if t["id"] == "creditos"), None)
    if tabela is None or not tabela["linhas"]:
        return None
    linhas = {sem_acento(linha[0]): linha for linha in tabela["linhas"] if linha}

    def numeros(*palavras):
        linha = next((v for t, v in linhas.items() if all(p in t for p in palavras)), [])
        return [int(v) if v.isdigit() else None for v in linha]

    titulos = tabela["linhas"][0]
    colunas = (numeros("creditos", "exigidos"), numeros("creditos aula"), numeros("creditos trabalho"))
    if any(len(c) != len(titulos) for c in colunas):
        return None
    creditos = [{"tipo": titulo, "exigidos": e, "aula": a, "trabalho": t}
                for titulo, e, a, t in zip(titulos, *colunas) if titulo and None not in (e, a, t)]
    return creditos or None


def notas_novas(antes: list[dict] | None, agora: list[dict] | None) -> list[dict]:
    """Notas que surgiram ou mudaram. Na primeira leitura não há com o que comparar"""
    if antes is None or agora is None:
        return []
    conhecidas = {(n["sigla"], n["periodo"]): n["nota"] for n in antes}
    return [n for n in agora if n["nota"] and conhecidas.get((n["sigla"], n["periodo"])) != n["nota"]]


# ----------------------------------------------------------------------
# Diagnóstico: a estrutura das telas, sem os dados
# ----------------------------------------------------------------------
_VOCABULARIO = set("""
a ao aluno ano aprovado aula aulas avaliacao calendario carga codigo coluna concluido concluidos credito
creditos curso cursadas cursado cursados cursando cursar curricular curriculo da das data de deferido dia dias
disciplina disciplinas do dos e em escolar eletiva eletivas estagio evolucao exigido exigidos extensao falta
faltam faltantes faltas fim final frequencia grade habilitacao historico hora horaria horario horas indeferido
inicio interacao livre livres matricula matriculado matriculas media minimo na nao no nome nota notas numero
obrigatoria obrigatorias obtidos optativa optativas ordem pendente percentual periodo ponderada prazo prazos
previsto programa qua qui rec recuperacao reprovado requerimento requerimentos resultado resumo sab seg segunda
adquirida adquiridas adquiridos aproveitados aproveitamento buscar campos clique concluida concluidas consolidacao
consolidacoes consultar consulta cursada emitir exigida exigidas fazer gerar ideal imprimir interacoes lista
obrigatorio obrigatorios eletivo eletivos opcoes para pelo pelos por previa programa quadro remocao selecione
sao todas todos visualizar
semestre sex sigla situacao status ter tipo total totais trabalho turma unidade vagas
""".split())


def mascarar(texto: str) -> str:
    """Troca tudo o que não é palavra comum do sistema: "MAC0110 7,5 Ana" vira "AAA9999 9,9 xxx" """
    def trocar(m):
        palavra = m[0]
        if sem_acento(palavra) in _VOCABULARIO:
            return palavra
        return "".join("9" if c.isdigit() else "A" if c.isupper() else "x" for c in palavra)
    return re.sub(r"\w+", trocar, texto)


def descrever_estrutura(tabelas: list[dict]) -> list[dict]:
    """O formato das tabelas, com no máximo 6 linhas de cada, já mascaradas"""
    return [{
        "id": re.sub(r"\d", "9", t["id"]),
        "colunas": [{"nome": re.sub(r"\d", "9", c["nome"]), "titulo": mascarar(c["titulo"])}
                    for c in t["colunas"]],
        "total_de_linhas": len(t["linhas"]),
        "linhas": [[mascarar(v)[:80] for v in linha] for linha in t["linhas"][:6]],
    } for t in tabelas]
