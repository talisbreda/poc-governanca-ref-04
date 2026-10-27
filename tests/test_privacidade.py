"""Pseudônimo do ato no ledger com HMAC (AC-17)."""
import os
import stat

from ref04 import cripto
from ref04.canonico import hash_canonico
from ref04.servico import ref_alvo

from conftest import NASC_1, NASC_2


def _ref_alvo_do_evento(amb, id_op):
    return amb.http.get(f"/operacoes/{id_op}/auditoria").json()["eventos"][0]["payload"]["ref_alvo"]


def test_deve_ser_estavel_por_matricula_quando_duas_operacoes_miram_o_mesmo_ato(amb):
    a = amb.criar()["id_operacao"]
    b = amb.criar()["id_operacao"]
    c = amb.criar(matricula=NASC_2)["id_operacao"]

    refs = [_ref_alvo_do_evento(amb, x) for x in (a, b, c)]

    assert refs[0] == refs[1] != refs[2]
    assert refs[0] == ref_alvo(NASC_1, amb.chave_hmac)


def test_nao_deve_ser_recalculavel_sem_a_chave_quando_se_conhece_a_matricula(amb):
    id_op = amb.criar()["id_operacao"]

    ref = _ref_alvo_do_evento(amb, id_op)

    assert ref != hash_canonico({"ref04_alvo": NASC_1})[:32]   # pseudônimo da EP2, sem segredo
    assert ref != ref_alvo(NASC_1, os.urandom(32))
    assert NASC_1 not in str(amb.http.get("/ledger/exportacao").json())


def test_deve_criar_o_segredo_uma_vez_com_permissao_600_quando_o_arquivo_nao_existe(tmp_path):
    caminho = tmp_path / "chaves" / "hmac.key"

    primeiro = cripto.carregar_ou_criar_segredo(caminho)
    segundo = cripto.carregar_ou_criar_segredo(caminho)

    assert primeiro == segundo and len(primeiro) == 32
    assert stat.S_IMODE(caminho.stat().st_mode) == 0o600
