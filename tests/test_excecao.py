"""Exceção de quórum para vaga sem outro ocupante (specs/wip/serventias-pequenas)."""
import uuid

import numpy as np
import pytest
from psycopg.types.json import Jsonb

from ref04 import cripto
from ref04.canonico import hash_canonico
from ref04.ledger import GENESE, corpo_do_evento
from ref04.verificador import verificar_cadeia
from ref04.ia import atributos
from ref04.ia.modelo import ModeloRisco
from ref04.politica import excecao_do_solicitante, regra_da_excecao, vagas_do_nivel
from ref04.tempo import iso

from conftest import SERVENTIA

NOME = [{"campo": "registrado.nome", "valor_novo": "Helena Silva"}]
GENITOR = [{"campo": "genitor[b1000000-0000-4000-8000-000000000002].nome", "valor_novo": "Marta Lima"}]
EXCECAO_OFICIAL = {"vaga": 0, "papel": "oficial", "motivo": "vaga_sem_outro_ocupante"}


# ---------- regra de elegibilidade (sem banco) ----------
@pytest.mark.parametrize("nivel, papel, vaga", [(2, "oficial", 0), (2, "substituto", 1),
                                                (3, "oficial", 0), (3, "substituto", 1)])
def test_deve_reservar_a_vaga_do_papel_quando_ninguem_mais_pode_ocupa_la(nivel, papel, vaga):
    vagas = vagas_do_nivel(nivel)

    excecao = excecao_do_solicitante(vagas, papel, solicitante_habilitado=True, outros_do_papel=0)

    assert excecao == {"vaga": vaga, "papel": papel, "motivo": "vaga_sem_outro_ocupante"}


@pytest.mark.parametrize("nivel, papel, habilitado, outros", [
    (2, "substituto", True, 1),     # há outro substituto ativo
    (2, "oficial", False, 0),       # solicitante sem cadastro ativo do papel
    (2, "escrevente", True, 0),     # nenhuma vaga aceita escrevente
    (3, "escrevente", True, 0),
    (1, "oficial", True, 0),        # nível 1: a vaga única aceita dois papéis
    (1, "substituto", True, 0),
])
def test_nao_deve_aplicar_a_excecao_quando_a_vaga_tem_outro_ocupante_ou_nao_cabe(nivel, papel, habilitado, outros):
    vagas = vagas_do_nivel(nivel)

    excecao = excecao_do_solicitante(vagas, papel, solicitante_habilitado=habilitado, outros_do_papel=outros)

    assert excecao is None


def test_deve_explicar_a_excecao_na_regra_quando_ela_se_aplica():
    regra = regra_da_excecao({"vaga": 0, "papel": "oficial", "motivo": "vaga_sem_outro_ocupante"})

    assert regra.startswith("exceção: a vaga de oficial")


# ---------- fluxos contra Postgres real ----------
def _serventia_de_duas_pessoas(amb):
    """Prepara o cenário: a fixture tem dois substitutos; edu sai, e ficam só ana (oficial) e bruno
    (substituto) aprovando. A escrevente continua, mas não ocupa vaga."""
    with amb.admin() as c:
        c.execute("UPDATE aprovadores SET ativo = false WHERE id = 'edu'")


def _pedir(amb, usuario, papel, alteracoes):
    return amb.criar(solicitante=usuario, papel=papel, alteracoes=alteracoes)


def _bloqueio(resposta):
    return resposta.json()["bloqueado"]


def _estado(amb, id_op):
    return amb.http.get(f"/operacoes/{id_op}").json()["estado"]


def test_deve_executar_nivel_2_pedido_pela_oficial_quando_o_substituto_aprova(amb):
    _serventia_de_duas_pessoas(amb)

    op = _pedir(amb, "ana", "oficial", NOME)
    amb.decidir(op["id_operacao"], "ana")
    amb.decidir(op["id_operacao"], "bruno")
    r = amb.executar(op["id_operacao"])

    assert op["excecao"] == EXCECAO_OFICIAL
    assert op["vagas_pendentes"] == ["oficial (o solicitante, por exceção)", "substituto"]
    assert op["justificativa_quorum"][-1].startswith("exceção: a vaga de oficial")
    assert r.status_code == 200 and r.json()["estado"] == "executada"


def test_deve_exigir_oficial_e_registrador_externo_quando_o_substituto_pede_nivel_3(amb):
    _serventia_de_duas_pessoas(amb)
    op = _pedir(amb, "bruno", "substituto", GENITOR)
    id_op = op["id_operacao"]

    amb.decidir(id_op, "bruno")
    amb.decidir(id_op, "ana")
    sem_registrador_externo = amb.executar(id_op)
    amb.decidir(id_op, "rui")
    r = amb.executar(id_op)

    assert op["excecao"] == {"vaga": 1, "papel": "substituto", "motivo": "vaga_sem_outro_ocupante"}
    assert _bloqueio(sem_registrador_externo) == "registrador_externo_exigido"
    assert r.json()["estado"] == "executada"


def test_nao_deve_aplicar_a_excecao_quando_ha_outro_substituto_ativo(amb):
    op = _pedir(amb, "bruno", "substituto", NOME)

    r = amb.decidir(op["id_operacao"], "bruno")

    assert op["excecao"] is None
    assert _bloqueio(r) == "solicitante_nao_pode_aprovar"


def test_nao_deve_aplicar_a_excecao_quando_o_nivel_e_1(amb):
    _serventia_de_duas_pessoas(amb)
    op = amb.criar(solicitante="ana", papel="oficial")

    r = amb.decidir(op["id_operacao"], "ana")

    assert (op["nivel_final"], op["excecao"]) == (1, None)
    assert _bloqueio(r) == "solicitante_nao_pode_aprovar"


def test_nao_deve_aplicar_a_excecao_quando_a_escrevente_pede(amb):
    _serventia_de_duas_pessoas(amb)

    op = _pedir(amb, "carla", "escrevente", GENITOR)

    assert op["excecao"] is None


def test_deve_bloquear_a_segunda_aprovacao_do_solicitante_quando_ele_ja_ocupou_a_vaga(amb):
    op = _pedir(amb, "ana", "oficial", NOME)
    amb.decidir(op["id_operacao"], "ana")

    r = amb.decidir(op["id_operacao"], "ana")

    assert _bloqueio(r) == "aprovador_repetido"
    assert _estado(amb, op["id_operacao"]) == "em_aprovacao"


def test_deve_invalidar_a_aprovacao_do_solicitante_quando_ele_altera_o_pedido(amb):
    op = _pedir(amb, "ana", "oficial", NOME)
    id_op = op["id_operacao"]
    amb.decidir(id_op, "ana")

    corpo = {"tipo_operacao": "retificacao", "matricula": op["conteudo"]["matricula"],
             "alteracoes": [{"campo": "registrado.nome", "valor_novo": "Helena Souza"}],
             "finalidade": "corrigir erro material", "justificativa": "documento de identidade"}
    alterada = amb.http.put(f"/operacoes/{id_op}", json=corpo, headers=amb.token("ana", "oficial")).json()
    amb.decidir(id_op, "bruno")
    antes = amb.executar(id_op)
    amb.decidir(id_op, "ana")
    depois = amb.executar(id_op)

    assert alterada["aprovacoes"] == []
    assert _bloqueio(antes) == "estado_invalido:em_aprovacao"
    assert depois.json()["estado"] == "executada"


def test_deve_manter_a_excecao_quando_outro_oficial_e_cadastrado_depois_da_criacao(amb):
    op = _pedir(amb, "ana", "oficial", NOME)
    with amb.admin() as c:
        c.execute("INSERT INTO aprovadores (id, nome, papel, serventia, chave_publica) VALUES (%s,%s,%s,%s,%s)",
                  ("olga", "Olga", "oficial", SERVENTIA, cripto.publica_b64(cripto.gerar_chave())))

    amb.decidir(op["id_operacao"], "ana")
    amb.decidir(op["id_operacao"], "bruno")
    r = amb.executar(op["id_operacao"])
    nova = _pedir(amb, "ana", "oficial", NOME)

    assert r.json()["estado"] == "executada"
    assert nova["excecao"] is None


def test_nao_deve_contar_a_aprovacao_do_solicitante_quando_ele_e_desativado(amb):
    op = _pedir(amb, "ana", "oficial", NOME)
    amb.decidir(op["id_operacao"], "ana")
    amb.decidir(op["id_operacao"], "bruno")
    with amb.admin() as c:
        c.execute("UPDATE aprovadores SET ativo = false WHERE id = 'ana'")

    r = amb.executar(op["id_operacao"])

    assert _bloqueio(r) == "quorum_insuficiente_na_execucao"


def test_deve_recusar_a_operacao_quando_o_solicitante_desiste(amb):
    op = _pedir(amb, "ana", "oficial", NOME)

    amb.decidir(op["id_operacao"], "ana", decisao="recusa")

    assert _estado(amb, op["id_operacao"]) == "recusada"


class _SugereNivel:
    """Modelo de teste que sempre sugere o mesmo nível."""

    def __init__(self, nivel):
        self.classes_, self.nivel = np.array([1, 2, 3]), nivel

    def predict_proba(self, X):
        probabilidades = np.full((len(X), 3), 0.05)
        probabilidades[:, self.nivel - 1] = 0.9
        return probabilidades


def test_deve_aplicar_a_excecao_quando_a_ia_eleva_o_nivel_1_para_2(amb):
    amb.servico.modelo_risco = ModeloRisco(_SugereNivel(2), {"sha256": "f" * 64, "atributos": atributos.NOMES,
                                                             "explicacao": None})

    op = amb.criar(solicitante="ana", papel="oficial")

    assert (op["nivel_piso"], op["nivel_final"]) == (1, 2)
    assert op["excecao"] == EXCECAO_OFICIAL


# ---------- defesas para composições que o catálogo atual não produz ----------
def _operacao_montada(amb, vagas, excecao):
    """Grava direto no ledger uma operação da oficial com vagas que o catálogo atual não gera."""
    base = _pedir(amb, "ana", "oficial", NOME)
    criada = amb.servico.ledger.eventos(amb.conn, base["id_operacao"])[0]["payload"]
    id_op = str(uuid.uuid4())
    conteudo = {**base["conteudo"], "id_operacao": id_op}
    payload = {**criada, "hash_solicitacao": hash_canonico(conteudo), "vagas": vagas,
               "quorum_exigido": len(vagas), "excecao": excecao}
    with amb.conn.transaction():
        amb.conn.execute("INSERT INTO solicitacoes VALUES (%s,%s,%s)", (id_op, Jsonb(conteudo), iso(amb.relogio())))
        amb.servico.ledger.anexar(amb.conn, "operacao_criada", id_op, payload)
    return id_op


def test_deve_bloquear_a_execucao_quando_so_o_solicitante_aprovou(amb):
    id_op = _operacao_montada(amb, [{"papeis": ["oficial"], "titular": True}], EXCECAO_OFICIAL)
    amb.decidir(id_op, "ana")

    r = amb.executar(id_op)

    eventos = amb.http.get(f"/operacoes/{id_op}/auditoria").json()["eventos"]
    assert _bloqueio(r) == "aprovacao_externa_ausente"
    assert eventos[-1]["tipo"] == "tentativa_bloqueada"
    assert eventos[-1]["payload"]["motivo"] == "aprovacao_externa_ausente"


def test_deve_bloquear_o_solicitante_quando_a_vaga_nao_e_a_da_excecao(amb):
    vagas = [{"papeis": ["oficial"], "titular": True}, {"papeis": ["substituto"], "titular": True}]
    id_op = _operacao_montada(amb, vagas, {"vaga": 1, "papel": "substituto", "motivo": "vaga_sem_outro_ocupante"})

    r = amb.decidir(id_op, "ana")

    assert _bloqueio(r) == "vaga_fora_da_excecao"


# ---------- verificador independente ----------
def _ledger_com_excecao(amb):
    _serventia_de_duas_pessoas(amb)
    op = _pedir(amb, "ana", "oficial", NOME)
    amb.decidir(op["id_operacao"], "ana")
    amb.decidir(op["id_operacao"], "bruno")
    amb.executar(op["id_operacao"])
    return [dict(e) for e in amb.servico.exportar_ledger()]


def _reassinar(amb, eventos):
    """Refaz o encadeamento e a assinatura com a chave do serviço, como faria quem a obteve. Assim só a
    checagem da exceção pode acusar a adulteração."""
    anterior = GENESE
    for ev in eventos:
        ev["hash_anterior"] = anterior
        ev["hash_evento"] = hash_canonico(corpo_do_evento(ev))
        ev["assinatura_servico"] = cripto.assinar(amb.servico.chave_servico, ev["hash_evento"].encode())
        anterior = ev["hash_evento"]
    return eventos


def _primeiro(eventos, tipo, aprovador=None):
    return next(e for e in eventos if e["tipo"] == tipo
                and (aprovador is None or e["payload"]["envelope"]["aprovador_id"] == aprovador))


def test_deve_considerar_integro_o_ledger_com_excecao_produzido_pelo_servico(amb):
    eventos = _ledger_com_excecao(amb)

    rel = verificar_cadeia(eventos, amb.servico.chave_publica_servico)

    assert rel.integro, rel.problemas


def test_deve_apontar_decisao_do_solicitante_quando_a_criacao_nao_registra_excecao(amb):
    eventos = _ledger_com_excecao(amb)
    _primeiro(eventos, "operacao_criada")["payload"]["excecao"] = None

    rel = verificar_cadeia(_reassinar(amb, eventos), amb.servico.chave_publica_servico)

    assert any("decisão do solicitante sem exceção registrada" in p for p in rel.problemas)


def test_deve_apontar_decisao_do_solicitante_quando_ocupa_outra_vaga(amb):
    eventos = _ledger_com_excecao(amb)
    _primeiro(eventos, "aprovacao_registrada", "ana")["payload"]["vaga"] = 1

    rel = verificar_cadeia(_reassinar(amb, eventos), amb.servico.chave_publica_servico)

    assert any("fora da vaga da exceção" in p for p in rel.problemas)


def test_deve_apontar_execucao_quando_o_unico_aprovador_e_o_solicitante(amb):
    eventos = _ledger_com_excecao(amb)
    _primeiro(eventos, "operacao_executada")["payload"]["aprovadores"] = ["ana"]

    rel = verificar_cadeia(_reassinar(amb, eventos), amb.servico.chave_publica_servico)

    assert any("execução sem aprovador diferente do solicitante" in p for p in rel.problemas)


# ---------- risco aceito ----------
def test_aceita_a_excecao_quando_o_outro_do_papel_foi_desativado_antes_do_pedido(amb):
    with amb.admin() as c:   # desativação direto no banco: não há rota governada nem evento no ledger
        c.execute("UPDATE aprovadores SET ativo = false WHERE id = 'edu'")

    op = _pedir(amb, "bruno", "substituto", NOME)
    amb.decidir(op["id_operacao"], "bruno")
    amb.decidir(op["id_operacao"], "ana")
    r = amb.executar(op["id_operacao"])

    criada = amb.http.get(f"/operacoes/{op['id_operacao']}/auditoria").json()["eventos"][0]["payload"]
    assert criada["excecao"] == {"vaga": 1, "papel": "substituto", "motivo": "vaga_sem_outro_ocupante"}
    assert r.json()["estado"] == "executada"
