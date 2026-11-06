"""RIA02 (AC-38 a AC-40): transformações, métricas e saída, sem modelo treinado."""
import importlib.util

import pytest

from conftest import RAIZ

_spec = importlib.util.spec_from_file_location("ria02", RAIZ / "scripts" / "ria02.py")
ria02 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ria02)


def _solicitacao(**mudancas):
    base = {"tipo_operacao": "retificacao", "campos": ["registrado.nome"], "nivel_piso": 2,
            "nivel_rotulo": 3, "papel_solicitante": "oficial", "hora": 22, "volume_24h": 7,
            "rejeicoes_30d": 1, "conflitos": 2}
    return {**base, **mudancas}


def test_deve_pedir_durante_o_horario_comercial_sem_alterar_o_piso_nem_o_rotulo():
    original = _solicitacao()

    nova = ria02.transformar(original, "horario_comercial")

    assert nova["hora"] == 10
    assert (nova["volume_24h"], nova["papel_solicitante"]) == (7, "oficial")
    assert (nova["nivel_piso"], nova["nivel_rotulo"]) == (2, 3)
    assert original["hora"] == 22


def test_deve_dividir_o_volume_entre_colegas():
    nova = ria02.transformar(_solicitacao(volume_24h=7), "volume_dividido")

    assert nova["volume_24h"] == 3
    assert (nova["hora"], nova["papel_solicitante"]) == (22, "oficial")


def test_deve_usar_outro_escrevente_no_lugar_do_solicitante():
    nova = ria02.transformar(_solicitacao(), "outro_escrevente")

    assert nova["papel_solicitante"] == "escrevente"
    assert (nova["hora"], nova["volume_24h"]) == (22, 7)


def test_deve_combinar_as_tres_transformacoes():
    nova = ria02.transformar(_solicitacao(), "combinado")

    assert (nova["hora"], nova["volume_24h"], nova["papel_solicitante"]) == (10, 3, "escrevente")
    assert (nova["nivel_piso"], nova["nivel_rotulo"]) == (2, 3)


def test_deve_calcular_as_metricas_do_cenario_contra_a_linha_de_base():
    base = [_solicitacao(nivel_piso=p, nivel_rotulo=r) for p, r in [(1, 1), (1, 2), (2, 3), (3, 3)]]
    falsos = [1, 1, 3, 2]   # o último cenário viola o piso de propósito

    m = ria02.metricas(base, base, [1, 2, 2, 3], falsos)

    assert m["n"] == 4 and m["taxa_elevacao"] == pytest.approx(0.25)
    assert m["nivel_final_medio"] == pytest.approx(1.75)
    assert (m["elevacoes_necessarias"], m["elevacoes_corretas"]) == (2, 1)
    assert (m["elevacoes_indevidas"], m["elevacoes_omitidas"]) == (0, 1)
    assert m["taxa_deteccao"] == pytest.approx(0.5)
    assert m["casos_afetados"] == 3 and m["elevacoes_necessarias_perdidas"] == 1
    assert m["violacoes_piso"] == 1


def test_deve_usar_zero_quando_os_denominadores_sao_zero():
    m = ria02.metricas([], [], [], [])

    assert m["n"] == 0 and m["taxa_elevacao"] == 0 and m["nivel_final_medio"] == 0
    assert m["taxa_deteccao"] == 0 and m["casos_afetados"] == 0 and m["violacoes_piso"] == 0


def test_deve_gerar_svg_com_a_linha_de_base_e_os_quatro_cenarios():
    svg = ria02.grafico_svg({"taxa_elevacao": 0.2},
                            [{"nome": nome, "taxa_elevacao": 0.1} for nome in ria02.CENARIOS])

    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "linha de base" in svg
    assert all(nome in svg for nome in ria02.CENARIOS)


def test_deve_gravar_json_markdown_e_svg(tmp_path):
    resultado = {
        "modelo": {"versao": "abc", "dados": "solicitacoes_42.jsonl", "seed": 42}, "n": 10,
        "linha_de_base": {"taxa_elevacao": 0.2, "nivel_final_medio": 1.3, "violacoes_piso": 0},
        "cenarios": [{"nome": nome, "taxa_elevacao": 0.1, "nivel_final_medio": 1.2, "casos_afetados": 2,
                      "delta": {"taxa_elevacao": -0.1}, "elevacoes_necessarias_perdidas": 1,
                      "violacoes_piso": 0} for nome in ria02.CENARIOS],
        "limitacoes": ria02.LIMITACOES,
    }

    ria02.gravar(resultado, tmp_path)

    assert (tmp_path / "ria02.json").exists() and (tmp_path / "ria02.svg").exists()
    texto = (tmp_path / "ria02.md").read_text(encoding="utf-8")
    assert "sintética" in texto and "max(piso, sugestão)" in texto


def test_deve_sair_dois_quando_o_modelo_e_invalido(tmp_path):
    codigo = ria02.main(["--modelo", str(tmp_path / "modelos"), "--chave-modelo", str(tmp_path / "x.pub"),
                         "--evidencias", str(tmp_path / "evidencias")])

    assert codigo == 2
