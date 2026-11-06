"""Runner da avaliação da EP4: cruza o catálogo de ameaças com o resultado real do pytest.

O catálogo é um documento Markdown com uma tabela de cabeçalho fixo. Cada linha aponta para um
nodeid exato do pytest. O runner executa a suíte (ou lê um JUnit XML já gerado), indexa os
resultados e grava `evidencias/avaliacao_ep4.{json,md}`.

    python scripts/avaliacao.py
    python scripts/avaliacao.py --junit /tmp/junit.xml
    python scripts/avaliacao.py --catalogo docs/metodologia-avaliacao.md --evidencias evidencias

O código de saída é 0 apenas quando todos os itens estão `passou` ou `risco_aceito`.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CABECALHO = "| ID | Categoria | Ameaça ou falha | Controle esperado | Teste | Resultado esperado | Risco residual |"
CAMPOS = ["id", "categoria", "ameaca", "controle", "teste", "resultado_esperado", "risco_residual"]
CATEGORIAS = {"Falha", "Ataque", "Robustez"}
PREFIXOS = {"F": "Falha", "A": "Ataque", "R": "Robustez"}
ESPERADOS = {"passou", "risco_aceito"}
STATUS = ["passou", "risco_aceito", "falhou", "pulado", "nao_executado", "sem_teste"]
PRIORIDADE = {"passou": 0, "pulado": 1, "falhou": 2}


class CatalogoInvalido(Exception):
    """O catálogo não segue o formato que o runner consegue ler."""


def _celulas(linha: str) -> list[str]:
    return [c.strip() for c in linha.strip().strip("|").split("|")]


def _nodeid(celula: str, linha: int) -> str:
    """Extrai o nodeid entre crases. Célula vazia ou `manual` significa item sem teste."""
    if not celula or celula.lower() == "manual":
        return ""
    if not (celula.startswith("`") and celula.endswith("`")):
        raise CatalogoInvalido(f"linha {linha}: o teste deve estar entre crases")
    nodeid = celula[1:-1].strip()
    if not nodeid:
        raise CatalogoInvalido(f"linha {linha}: nodeid vazio")
    if not nodeid.startswith("tests/") or "::" not in nodeid:
        raise CatalogoInvalido(f"linha {linha}: nodeid inválido: {nodeid}")
    return nodeid


def ler_catalogo(caminho) -> list[dict]:
    """Lê a tabela do catálogo e valida cabeçalho, identificadores, categorias e nodeids."""
    linhas = Path(caminho).read_text(encoding="utf-8").splitlines()
    try:
        inicio = next(i for i, linha in enumerate(linhas) if linha.strip() == CABECALHO)
    except StopIteration:
        raise CatalogoInvalido("cabeçalho do catálogo ausente ou diferente do esperado") from None

    itens, vistos = [], set()
    for numero, linha in enumerate(linhas[inicio + 1:], start=inicio + 2):
        linha = linha.strip()
        if not linha.startswith("|"):
            if itens:
                break
            continue
        celulas = _celulas(linha)
        if all(set(c) <= set("-: ") for c in celulas):
            continue
        if len(celulas) != len(CAMPOS):
            raise CatalogoInvalido(f"linha {numero}: esperadas {len(CAMPOS)} colunas, encontradas {len(celulas)}")
        item = dict(zip(CAMPOS, celulas))
        identificador = item["id"]
        if not re.fullmatch(r"[FAR]-\d{2}", identificador):
            raise CatalogoInvalido(f"linha {numero}: ID inválido: {identificador}")
        if identificador in vistos:
            raise CatalogoInvalido(f"linha {numero}: ID duplicado: {identificador}")
        vistos.add(identificador)
        if item["categoria"] not in CATEGORIAS:
            raise CatalogoInvalido(f"linha {numero}: categoria inválida: {item['categoria']}")
        if PREFIXOS[identificador[0]] != item["categoria"]:
            raise CatalogoInvalido(f"linha {numero}: categoria não corresponde ao prefixo de {identificador}")
        if item["resultado_esperado"] not in ESPERADOS:
            raise CatalogoInvalido(f"linha {numero}: resultado esperado inválido: {item['resultado_esperado']}")
        item["teste"] = _nodeid(item["teste"], numero)
        itens.append(item)
    return itens


def indexar_junit(caminho) -> tuple[dict[str, str], dict]:
    """Indexa o XML por nodeid base. Parametrizados são agregados pelo prefixo antes de `[`."""
    raiz = ET.parse(caminho).getroot()
    indice: dict[str, str] = {}
    suite = {"total": 0, "passou": 0, "falhou": 0, "pulado": 0}
    for caso in raiz.iter("testcase"):
        classname = caso.get("classname") or ""
        nome = caso.get("name") or ""
        nodeid = classname.replace(".", "/") + ".py::" + nome
        base = nodeid.split("[", 1)[0]
        if caso.find("failure") is not None or caso.find("error") is not None:
            status = "falhou"
        elif caso.find("skipped") is not None:
            status = "pulado"
        else:
            status = "passou"
        suite["total"] += 1
        suite[status] += 1
        atual = indice.get(base)
        if atual is None or PRIORIDADE[status] > PRIORIDADE[atual]:
            indice[base] = status
    return indice, suite


def avaliar(itens: list[dict], indice: dict[str, str]) -> list[dict]:
    """Cruza cada item do catálogo com o índice do JUnit."""
    resultados = []
    for item in itens:
        if not item["teste"]:
            resultado = "sem_teste"
        else:
            resultado = indice.get(item["teste"], "nao_executado")
        resultados.append({**item, "resultado": resultado})
    return resultados


def resumir(resultados: list[dict]) -> dict:
    """Conta os itens, separando os riscos aceitos que passaram no teste."""
    resumo = {chave: 0 for chave in STATUS}
    for item in resultados:
        chave = ("risco_aceito" if item["resultado_esperado"] == "risco_aceito"
                 and item["resultado"] == "passou" else item["resultado"])
        resumo[chave] += 1
    return resumo


def completo(resultados: list[dict]) -> bool:
    return bool(resultados) and all(item["resultado"] == "passou" for item in resultados)


def _commit() -> str:
    try:
        saida = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ,
                               capture_output=True, text=True, check=True)
        return saida.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def executar_pytest(junit: Path) -> None:
    """Executa a suíte completa. O resultado é lido do XML, não do código de retorno."""
    subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={junit}"], cwd=RAIZ)
    if not junit.exists():
        raise RuntimeError("o pytest não gerou o arquivo JUnit XML")


def _problemas(resultados: list[dict]) -> list[dict]:
    return [item for item in resultados if item["resultado"] != "passou"]


def gravar_md(caminho: Path, resultados: list[dict], resumo: dict, suite: dict, gerado_em: str,
              commit: str, ok: bool) -> None:
    linhas = [
        "# Avaliação da EP4",
        "",
        f"Gerado em {gerado_em} a partir do commit `{commit or 'desconhecido'}`.",
        "",
        f"**Resultado:** {'completo' if ok else 'incompleto'}. "
        f"Suíte com {suite['total']} testes.",
        "",
        "## Resumo",
        "",
        "| Status | Itens |",
        "|---|---|",
    ]
    linhas += [f"| {chave} | {resumo[chave]} |" for chave in STATUS]
    linhas += ["", "## Itens por categoria", ""]
    for categoria in ("Falha", "Ataque", "Robustez"):
        itens = [item for item in resultados if item["categoria"] == categoria]
        if not itens:
            continue
        linhas += [f"### {categoria}", "",
                   "| ID | Ameaça ou falha | Teste | Esperado | Resultado | Risco residual |",
                   "|---|---|---|---|---|---|"]
        linhas += [f"| {i['id']} | {i['ameaca']} | `{i['teste'] or 'sem teste'}` | "
                   f"{i['resultado_esperado']} | {i['resultado']} | {i['risco_residual']} |"
                   for i in itens]
        linhas.append("")
    problemas = _problemas(resultados)
    linhas += ["## Problemas", ""]
    if problemas:
        linhas += [f"- {i['id']}: {i['resultado']} ({i['teste'] or 'sem teste'})" for i in problemas]
    else:
        linhas.append("Nenhum item falhou, foi pulado, não foi executado ou ficou sem teste.")
    linhas.append("")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("\n".join(linhas), encoding="utf-8")


def gravar_json(caminho: Path, resultados: list[dict], resumo: dict, suite: dict, gerado_em: str,
                commit: str, ok: bool) -> None:
    evidencias = {
        "gerado_em": gerado_em,
        "commit": commit,
        "suite": suite,
        "itens": [{"id": i["id"], "categoria": i["categoria"], "ameaca": i["ameaca"],
                   "controle": i["controle"], "teste": i["teste"],
                   "resultado_esperado": i["resultado_esperado"], "resultado": i["resultado"],
                   "risco_residual": i["risco_residual"]} for i in resultados],
        "resumo": resumo,
        "completo": ok,
    }
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(evidencias, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Cruza o catálogo da EP4 com o resultado do pytest.")
    ap.add_argument("--junit", type=Path, default=None, help="XML já gerado; sem ele, executa a suíte")
    ap.add_argument("--catalogo", type=Path, default=RAIZ / "docs" / "metodologia-avaliacao.md")
    ap.add_argument("--evidencias", type=Path, default=RAIZ / "evidencias")
    a = ap.parse_args(argv)

    try:
        itens = ler_catalogo(a.catalogo)
    except (CatalogoInvalido, OSError) as ex:
        print(f"catálogo inválido: {ex}", file=sys.stderr)
        return 2
    if not itens:
        print("catálogo vazio", file=sys.stderr)
        return 2

    if a.junit is not None:
        caminho_junit = a.junit
        if not caminho_junit.exists():
            print(f"JUnit não encontrado: {caminho_junit}", file=sys.stderr)
            return 2
    else:
        temporario = Path(tempfile.mkdtemp(prefix="ref04-avaliacao-"))
        caminho_junit = temporario / "junit.xml"
        try:
            executar_pytest(caminho_junit)
        except (OSError, RuntimeError) as ex:
            print(f"falha ao executar a suíte: {ex}", file=sys.stderr)
            return 2
    try:
        indice, suite = indexar_junit(caminho_junit)
    except (ET.ParseError, OSError) as ex:
        print(f"JUnit inválido: {ex}", file=sys.stderr)
        return 2

    resultados = avaliar(itens, indice)
    resumo = resumir(resultados)
    ok = completo(resultados)
    gerado_em = datetime.now(timezone.utc).isoformat(timespec="seconds")
    commit = _commit()
    a.evidencias.mkdir(parents=True, exist_ok=True)
    gravar_json(a.evidencias / "avaliacao_ep4.json", resultados, resumo, suite, gerado_em, commit, ok)
    gravar_md(a.evidencias / "avaliacao_ep4.md", resultados, resumo, suite, gerado_em, commit, ok)

    print(f"{len(resultados)} itens, {resumo.get('passou', 0)} passou, "
          f"{resumo.get('risco_aceito', 0)} risco aceito, {resumo.get('falhou', 0)} falhou, "
          f"{resumo.get('nao_executado', 0)} não executado, {resumo.get('sem_teste', 0)} sem teste")
    print(f"evidências em {a.evidencias / 'avaliacao_ep4.json'} e {a.evidencias / 'avaliacao_ep4.md'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
