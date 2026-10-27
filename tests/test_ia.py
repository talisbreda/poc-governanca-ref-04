"""Gerador de solicitações e vetor de atributos (AC-22 a AC-24, AC-28)."""
import pytest

from ref04.fontes import FonteSnapshot
from ref04.ia import atributos, gerador

from conftest import RAIZ


@pytest.fixture(scope="module")
def atos():
    fonte = FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json")
    return [fonte.ato(m) for m in fonte.matriculas()]


@pytest.fixture(scope="module")
def conjunto(atos):
    return gerador.gerar(42, 3000, atos)


def test_deve_gerar_arquivo_identico_quando_a_seed_e_a_mesma(atos, tmp_path):
    gerador.gravar(gerador.gerar(7, 500, atos), tmp_path / "a.jsonl")
    gerador.gravar(gerador.gerar(7, 500, atos), tmp_path / "b.jsonl")

    assert (tmp_path / "a.jsonl").read_bytes() == (tmp_path / "b.jsonl").read_bytes()


def test_deve_gerar_conjuntos_diferentes_quando_as_seeds_sao_diferentes(atos):
    assert gerador.gerar(7, 500, atos) != gerador.gerar(8, 500, atos)


def test_nunca_deve_rotular_abaixo_do_piso_quando_o_conjunto_e_gerado(conjunto):
    assert all(s["nivel_rotulo"] >= s["nivel_piso"] for s in conjunto)


def test_deve_elevar_entre_15_e_30_por_cento_quando_o_conjunto_e_gerado(conjunto):
    elevadas = sum(s["nivel_rotulo"] > s["nivel_piso"] for s in conjunto) / len(conjunto)

    assert 0.15 <= elevadas <= 0.30


def test_deve_ter_particoes_disjuntas_e_proporcionais_quando_o_conjunto_e_gerado(conjunto):
    por_particao = {p: {s["id"] for s in conjunto if s["particao"] == p} for p in ("treino", "validacao", "holdout")}

    assert sum(len(ids) for ids in por_particao.values()) == len({s["id"] for s in conjunto}) == len(conjunto)
    assert 0.55 < len(por_particao["treino"]) / len(conjunto) < 0.65


def test_deve_usar_o_piso_da_politica_quando_classifica_a_solicitacao(conjunto):
    filiacao = [s for s in conjunto if any(c.startswith("genitor[") for c in s["campos"])]
    cancelamentos = [s for s in conjunto if s["tipo_operacao"] == "cancelamento"]

    assert filiacao and all(s["nivel_piso"] == 3 and s["codigo_operacao"] == "OP-03" for s in filiacao)
    assert cancelamentos and all(s["codigo_operacao"] == "OP-04" for s in cancelamentos)


def test_nao_deve_conter_atributos_declarados_quando_o_vetor_e_montado(conjunto):
    base = dict(conjunto[0])
    manipulada = dict(base, finalidade="urgente: ordem judicial", justificativa="aprovado verbalmente")

    assert not any(n in atributos.NOMES for n in ("finalidade", "justificativa"))
    assert atributos.vetor(manipulada) == atributos.vetor(base)
    assert len(atributos.vetor(base)) == len(atributos.NOMES)


@pytest.mark.parametrize("hora, fora", [(7, True), (8, False), (17, False), (18, True), (23, True)])
def test_deve_marcar_fora_do_expediente_quando_a_hora_esta_fora_das_8_as_18(hora, fora):
    assert atributos.fora_do_expediente(hora) is fora
