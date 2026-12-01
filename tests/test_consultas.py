"""Consultas autenticadas e exportação pública do ledger (AC-14, AC-15)."""
import pytest

from conftest import OUTRA_SERVENTIA


@pytest.fixture
def id_op(amb):
    return amb.criar()["id_operacao"]


def test_deve_responder_401_quando_a_consulta_vem_sem_token(amb, id_op):
    r = amb.anonimo.get(f"/operacoes/{id_op}")

    assert r.status_code == 401


def test_deve_responder_401_quando_o_token_e_invalido(amb, id_op):
    r = amb.anonimo.get(f"/operacoes/{id_op}", headers={"Authorization": "Bearer nao-e-um-jwt"})

    assert r.status_code == 401


def test_deve_responder_401_e_nao_422_quando_a_criacao_vem_sem_token(amb):
    r = amb.anonimo.post("/operacoes", json={"tipo_operacao": "cancelamento", "matricula": "x",
                                             "finalidade": "x", "justificativa": "y"})

    assert r.status_code == 401


@pytest.mark.parametrize("usuario, papel, serventia, status", [
    ("carla", "escrevente", None, 200),
    ("bruno", "substituto", None, 200),
    ("rui", "registrador_externo", None, 200),
    ("davi", "oficial", OUTRA_SERVENTIA, 403),
    ("zeca", "escrevente", OUTRA_SERVENTIA, 403),
])
def test_deve_liberar_a_visao_operacional_so_para_a_titular_e_o_registrador_externo(amb, id_op, usuario, papel, serventia,
                                                                          status):
    headers = amb.token(usuario, papel, serventia) if serventia else amb.token(usuario, papel)

    r = amb.anonimo.get(f"/operacoes/{id_op}", headers=headers)

    assert r.status_code == status
    if status == 403:
        assert "conteudo" not in r.json()


@pytest.mark.parametrize("usuario, papel, serventia, status", [
    ("ana", "oficial", None, 200),
    ("rui", "registrador_externo", None, 200),
    ("carla", "escrevente", None, 403),
    ("bruno", "substituto", None, 403),
    ("davi", "oficial", OUTRA_SERVENTIA, 403),
])
def test_deve_liberar_a_auditoria_so_para_o_oficial_da_titular_e_o_registrador_externo(amb, id_op, usuario, papel, serventia,
                                                                             status):
    headers = amb.token(usuario, papel, serventia) if serventia else amb.token(usuario, papel)

    r = amb.anonimo.get(f"/operacoes/{id_op}/auditoria", headers=headers)

    assert r.status_code == status


@pytest.mark.parametrize("rota", ["/ledger/exportacao", "/ledger/verificacao"])
def test_deve_ser_publica_quando_a_rota_e_do_ledger(amb, id_op, rota):
    r = amb.anonimo.get(rota)

    assert r.status_code == 200


def test_nao_deve_expor_dados_pessoais_quando_o_ledger_e_exportado(amb, id_op):
    exportacao = str(amb.anonimo.get("/ledger/exportacao").json())

    assert "Florianopolis" not in exportacao and "11111101552026100001200000000011" not in exportacao
