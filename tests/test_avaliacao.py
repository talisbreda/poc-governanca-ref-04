"""Runner da avaliação (AC-33 a AC-35): catálogo e XML sintéticos, sem banco."""
import importlib.util
import json
import xml.etree.ElementTree as ET

import pytest

from conftest import RAIZ

_spec = importlib.util.spec_from_file_location("avaliacao", RAIZ / "scripts" / "avaliacao.py")
avaliacao = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(avaliacao)

CABECALHO = avaliacao.CABECALHO
SEPARADOR = "|---|---|---|---|---|---|---|"


def _linha(identificador="F-01", categoria="Falha", teste="`tests/test_falhas.py::test_x`",
           esperado="passou", ameaca="Ameaça sintética", risco="Risco sintético"):
    return f"| {identificador} | {categoria} | {ameaca} | Controle | {teste} | {esperado} | {risco} |"


def _catalogo(tmp_path, linhas):
    caminho = tmp_path / "catalogo.md"
    caminho.write_text("\n".join([CABECALHO, SEPARADOR, *linhas]) + "\n", encoding="utf-8")
    return caminho


def _junit(tmp_path, casos):
    suite = ET.Element("testsuite", name="pytest")
    for nodeid, status in casos:
        arquivo, nome = nodeid.split("::")
        classname = arquivo.removesuffix(".py").replace("/", ".")
        caso = ET.SubElement(suite, "testcase", classname=classname, name=nome)
        if status != "passou":
            ET.SubElement(caso, status)
    caminho = tmp_path / "junit.xml"
    ET.ElementTree(suite).write(caminho)
    return caminho


def test_deve_ler_catalogo_e_normalizar_o_nodeid(tmp_path):
    caminho = _catalogo(tmp_path, [
        _linha("F-01", "Falha", "`tests/test_falhas.py::test_a`"),
        _linha("A-01", "Ataque", "`tests/test_adversarial.py::test_b[b]`"),
        _linha("R-01", "Robustez", "manual", esperado="risco_aceito"),
    ])

    itens = avaliacao.ler_catalogo(caminho)

    assert [i["id"] for i in itens] == ["F-01", "A-01", "R-01"]
    assert itens[1]["teste"] == "tests/test_adversarial.py::test_b[b]"
    assert itens[2]["teste"] == ""


@pytest.mark.parametrize("conteudo", [
    "| ID | Categoria |\n|---|---|\n| F-01 | Falha |",
    "\n".join([CABECALHO, SEPARADOR, _linha("F-01"), _linha("F-01")]),
    "\n".join([CABECALHO, SEPARADOR, _linha(teste="` `")]),
])
def test_deve_recusar_catalogo_invalido(tmp_path, conteudo):
    caminho = tmp_path / "catalogo.md"
    caminho.write_text(conteudo + "\n", encoding="utf-8")

    with pytest.raises(avaliacao.CatalogoInvalido):
        avaliacao.ler_catalogo(caminho)


def test_deve_classificar_passou_falhou_pulado_nao_executado_e_sem_teste(tmp_path):
    itens = avaliacao.ler_catalogo(_catalogo(tmp_path, [
        _linha("F-01", "Falha", "`tests/test_falhas.py::test_ok`"),
        _linha("F-02", "Falha", "`tests/test_falhas.py::test_falha`"),
        _linha("F-03", "Falha", "`tests/test_falhas.py::test_pulado`"),
        _linha("F-04", "Falha", "`tests/test_falhas.py::test_ausente`"),
        _linha("F-05", "Falha", "manual"),
    ]))
    indice, suite = avaliacao.indexar_junit(_junit(tmp_path, [
        ("tests/test_falhas.py::test_ok", "passou"),
        ("tests/test_falhas.py::test_falha", "failure"),
        ("tests/test_falhas.py::test_pulado", "skipped"),
    ]))

    resultados = avaliacao.avaliar(itens, indice)

    assert [r["resultado"] for r in resultados] == \
        ["passou", "falhou", "pulado", "nao_executado", "sem_teste"]
    assert suite == {"total": 3, "passou": 1, "falhou": 1, "pulado": 1}
    assert avaliacao.completo(resultados) is False


def test_deve_agregar_parametrizados_pelo_prefixo_do_nodeid(tmp_path):
    indice, _ = avaliacao.indexar_junit(_junit(tmp_path, [
        ("tests/test_adversarial.py::test_x[a]", "passou"),
        ("tests/test_adversarial.py::test_x[b]", "failure"),
    ]))

    assert indice["tests/test_adversarial.py::test_x"] == "falhou"


def test_deve_contar_risco_aceito_quando_o_teste_prova_o_comportamento(tmp_path):
    itens = avaliacao.ler_catalogo(_catalogo(tmp_path, [
        _linha("R-01", "Robustez", "`tests/test_falhas.py::test_conluio`", esperado="risco_aceito"),
    ]))
    indice, _ = avaliacao.indexar_junit(_junit(tmp_path, [
        ("tests/test_falhas.py::test_conluio", "passou"),
    ]))

    resultados = avaliacao.avaliar(itens, indice)

    assert avaliacao.resumir(resultados)["risco_aceito"] == 1
    assert avaliacao.resumir(resultados)["passou"] == 0
    assert avaliacao.completo(resultados) is True


def test_deve_gravar_evidencias_e_sair_zero_quando_todos_os_itens_passam(tmp_path):
    catalogo = _catalogo(tmp_path, [
        _linha("F-01", "Falha", "`tests/test_falhas.py::test_ok`"),
        _linha("R-01", "Robustez", "`tests/test_falhas.py::test_conluio`", esperado="risco_aceito"),
    ])
    junit = _junit(tmp_path, [
        ("tests/test_falhas.py::test_ok", "passou"),
        ("tests/test_falhas.py::test_conluio", "passou"),
    ])
    evidencias = tmp_path / "evidencias"

    codigo = avaliacao.main(["--catalogo", str(catalogo), "--junit", str(junit),
                             "--evidencias", str(evidencias)])

    dados = json.loads((evidencias / "avaliacao_ep4.json").read_text(encoding="utf-8"))
    assert codigo == 0 and dados["completo"] is True
    assert dados["resumo"]["risco_aceito"] == 1 and dados["resumo"]["passou"] == 1
    assert "Avaliação da EP4" in (evidencias / "avaliacao_ep4.md").read_text(encoding="utf-8")


def test_deve_sair_um_quando_um_item_falha(tmp_path):
    catalogo = _catalogo(tmp_path, [
        _linha("F-01", "Falha", "`tests/test_falhas.py::test_falha`"),
    ])
    junit = _junit(tmp_path, [("tests/test_falhas.py::test_falha", "failure")])

    codigo = avaliacao.main(["--catalogo", str(catalogo), "--junit", str(junit),
                             "--evidencias", str(tmp_path / "evidencias")])

    assert codigo == 1


def test_deve_sair_dois_quando_o_catalogo_e_invalido(tmp_path):
    catalogo = tmp_path / "catalogo.md"
    catalogo.write_text("sem tabela\n", encoding="utf-8")

    assert avaliacao.main(["--catalogo", str(catalogo), "--junit", str(tmp_path / "x.xml"),
                           "--evidencias", str(tmp_path / "evidencias")]) == 2
