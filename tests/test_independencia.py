"""Independência entre aprovadores por vagas, quórum 3 e serventia do solicitante (AC-05 a AC-08)."""
import pytest

from conftest import NASC_1, OUTRA_SERVENTIA

GENITOR = "genitor[b1000000-0000-4000-8000-000000000002].nome"


def _nivel_1(amb):
    return amb.criar()["id_operacao"]


def _nivel_2(amb):
    return amb.criar(alteracoes=[{"campo": "registrado.nome", "valor_novo": "Helena Ficticia Sorensen Silva"}])["id_operacao"]


def _nivel_3(amb):
    return amb.criar(alteracoes=[{"campo": GENITOR, "valor_novo": "Marta Ficticia Sorensen Lima"}])["id_operacao"]


@pytest.mark.parametrize("aprovador", ["ana", "bruno"])
def test_deve_atingir_o_quorum_quando_oficial_ou_substituto_da_titular_aprova_nivel_1(amb, aprovador):
    id_op = _nivel_1(amb)

    r = amb.decidir(id_op, aprovador)

    assert r.json()["estado"] == "aprovada"
    assert amb.executar(id_op).json()["estado"] == "executada"


def test_deve_bloquear_quando_o_aprovador_e_de_outra_serventia(amb):
    id_op = _nivel_1(amb)

    r = amb.decidir(id_op, "davi")

    assert r.status_code == 409 and r.json()["bloqueado"] == "serventia_nao_titular"


def test_deve_exigir_oficial_e_substituto_quando_o_nivel_e_2(amb):
    id_op = _nivel_2(amb)

    primeiro = amb.decidir(id_op, "bruno")
    segundo_substituto = amb.decidir(id_op, "edu")
    oficial = amb.decidir(id_op, "ana")

    assert primeiro.json()["estado"] == "em_aprovacao"
    assert segundo_substituto.json()["bloqueado"] == "papel_ja_representado"
    assert oficial.json()["estado"] == "aprovada"


def test_deve_exigir_o_registrador_externo_quando_o_nivel_e_3(amb):
    id_op = _nivel_3(amb)

    amb.decidir(id_op, "ana")
    sem_registrador_externo = amb.decidir(id_op, "bruno")
    tentativa = amb.executar(id_op)
    com_registrador_externo = amb.decidir(id_op, "rui")

    assert sem_registrador_externo.json()["estado"] == "em_aprovacao" and sem_registrador_externo.json()["quorum_exigido"] == 3
    assert sem_registrador_externo.json()["vagas_pendentes"] == ["registrador_externo"]
    assert tentativa.status_code == 409 and tentativa.json()["bloqueado"] == "registrador_externo_exigido"
    assert com_registrador_externo.json()["estado"] == "aprovada"
    assert amb.executar(id_op).json()["estado"] == "executada"


@pytest.mark.parametrize("criar", [_nivel_1, _nivel_2])
def test_deve_bloquear_o_registrador_externo_quando_o_nivel_e_1_ou_2(amb, criar):
    id_op = criar(amb)

    r = amb.decidir(id_op, "rui")

    assert r.json()["bloqueado"] == "papel_inadequado"


def test_nao_deve_permitir_veto_do_registrador_externo_quando_o_nivel_e_2(amb):
    id_op = _nivel_2(amb)

    r = amb.decidir(id_op, "rui", decisao="recusa")

    assert r.json()["bloqueado"] == "papel_inadequado"
    assert amb.http.get(f"/operacoes/{id_op}").json()["estado"] == "criada"


def test_deve_negar_a_execucao_quando_o_aprovador_foi_desativado_depois_de_aprovar(amb):
    id_op = _nivel_1(amb)
    amb.decidir(id_op, "ana")
    with amb.admin() as c:
        c.execute("UPDATE aprovadores SET ativo = false WHERE id = 'ana'")

    r = amb.executar(id_op)

    assert r.status_code == 409 and r.json()["bloqueado"] == "quorum_insuficiente_na_execucao"


def test_deve_registrar_a_vaga_ocupada_quando_a_aprovacao_e_aceita(amb):
    id_op = _nivel_3(amb)

    for aprovador in ("rui", "bruno", "ana"):
        amb.decidir(id_op, aprovador)

    eventos = amb.http.get(f"/operacoes/{id_op}/auditoria").json()["eventos"]
    vagas = {e["payload"]["envelope"]["aprovador_id"]: e["payload"]["vaga"]
             for e in eventos if e["tipo"] == "aprovacao_registrada"}
    assert vagas == {"ana": 0, "bruno": 1, "rui": 2}


def test_deve_manter_estado_invalido_quando_falta_mais_que_o_registrador_externo(amb):
    id_op = _nivel_3(amb)
    visao = amb.decidir(id_op, "ana").json()

    r = amb.executar(id_op)

    assert visao["vagas_pendentes"] == ["substituto", "registrador_externo"]
    assert r.json()["bloqueado"] == "estado_invalido:em_aprovacao"


@pytest.mark.parametrize("criar, pendentes", [
    (_nivel_1, ["oficial ou substituto"]),
    (_nivel_2, ["oficial", "substituto"]),
    (_nivel_3, ["oficial", "substituto", "registrador_externo"]),
])
def test_deve_listar_as_vagas_pendentes_quando_a_operacao_e_criada(amb, criar, pendentes):
    id_op = criar(amb)

    visao = amb.http.get(f"/operacoes/{id_op}").json()

    assert visao["vagas_pendentes"] == pendentes


def test_nao_deve_listar_vagas_pendentes_quando_a_operacao_terminou(amb):
    id_op = _nivel_1(amb)
    amb.decidir(id_op, "ana")

    visao = amb.executar(id_op).json()

    assert visao["vagas_pendentes"] == []


def _bloqueios(amb, id_operacao=None):
    return [(e["payload"]["motivo"], e["payload"]["ator"]) for e in amb.http.get("/ledger/exportacao").json()["eventos"]
            if e["tipo"] == "tentativa_bloqueada" and e["id_operacao"] == id_operacao]


@pytest.mark.parametrize("serventia", [OUTRA_SERVENTIA, None])
def test_deve_bloquear_e_registrar_quando_o_solicitante_nao_e_da_serventia_do_ato(amb, serventia):
    corpo = {"tipo_operacao": "retificacao", "matricula": NASC_1,
             "alteracoes": [{"campo": "registrado.naturalidade", "valor_novo": "Florianopolis/SC"}],
             "finalidade": "corrigir", "justificativa": "DNV"}

    r = amb.http.post("/operacoes", json=corpo, headers=amb.token("carla", "escrevente", serventia=serventia))

    assert r.status_code == 409 and r.json()["bloqueado"] == "solicitante_fora_da_serventia"
    assert _bloqueios(amb) == [("solicitante_fora_da_serventia", "carla")]


def test_deve_bloquear_e_registrar_quando_a_alteracao_vem_de_outra_serventia(amb):
    id_op = _nivel_1(amb)
    corpo = {"tipo_operacao": "retificacao", "matricula": NASC_1,
             "alteracoes": [{"campo": "registrado.naturalidade", "valor_novo": "Palhoca/SC"}],
             "finalidade": "corrigir", "justificativa": "DNV"}

    r = amb.http.put(f"/operacoes/{id_op}", json=corpo,
                     headers=amb.token("carla", "escrevente", serventia=OUTRA_SERVENTIA))

    assert r.json()["bloqueado"] == "solicitante_fora_da_serventia"
    assert _bloqueios(amb, id_op) == [("solicitante_fora_da_serventia", "carla")]


def test_deve_registrar_quando_o_papel_nao_pode_solicitar(amb):
    corpo = {"tipo_operacao": "cancelamento", "matricula": NASC_1, "finalidade": "x", "justificativa": "y"}

    r = amb.http.post("/operacoes", json=corpo, headers=amb.token("rui", "registrador_externo"))

    assert r.json()["bloqueado"] == "papel_nao_pode_solicitar"
    assert _bloqueios(amb) == [("papel_nao_pode_solicitar", "rui")]


def test_deve_exigir_tres_aprovacoes_e_cancelar_o_ato_quando_a_operacao_e_cancelamento(amb):
    op = amb.criar(tipo_operacao="cancelamento", alteracoes=[])
    id_op = op["id_operacao"]

    for aprovador in ("ana", "bruno"):
        amb.decidir(id_op, aprovador)
    sem_registrador_externo = amb.executar(id_op)
    amb.decidir(id_op, "rui")
    executada = amb.executar(id_op).json()

    assert (op["codigo_operacao"], op["nivel_final"], op["quorum_exigido"]) == ("OP-04", 3, 3)
    assert sem_registrador_externo.json()["bloqueado"] == "registrador_externo_exigido"
    assert executada["estado"] == "executada" and executada["alvo"]["status"] == "cancelado"
