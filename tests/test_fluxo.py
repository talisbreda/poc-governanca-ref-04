"""Cenários normais."""
import uuid
from datetime import timedelta

from ref04.cli import assinar_envelope
from ref04.ledger import Ledger
from ref04.modelos import Envelope
from ref04.operacao import Operacao
from ref04.tempo import iso

from conftest import NASC_1


def test_caminho_feliz_um_aprovador(amb):
    op = amb.criar()
    assert op["estado"] == "criada" and op["quorum_exigido"] == 1
    r = amb.decidir(op["id_operacao"], "ana")
    assert r.status_code == 200 and r.json()["estado"] == "aprovada"
    r = amb.executar(op["id_operacao"])
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["estado"] == "executada"
    assert v["alvo"]["participantes"][0]["dados_declarados"]["naturalidade"] == "Florianopolis/SC"
    assert v["alvo"]["status"] == "retificado"
    assert amb.verificacao()["integro"]


def test_retificacao_de_nome_exige_quorum_2(amb):
    op = amb.criar(alteracoes=[{"campo": "registrado.nome", "valor_novo": "Helena Ficticia Sorensen Silva"}])
    assert op["quorum_exigido"] == 2
    assert amb.decidir(op["id_operacao"], "ana").json()["estado"] == "em_aprovacao"
    r = amb.executar(op["id_operacao"])
    assert r.status_code == 409 and r.json()["bloqueado"].startswith("estado_invalido")
    assert amb.decidir(op["id_operacao"], "bruno").json()["estado"] == "aprovada"
    assert amb.executar(op["id_operacao"]).json()["estado"] == "executada"


def test_recusa_encerra_a_operacao(amb):
    op = amb.criar()
    assert amb.decidir(op["id_operacao"], "ana", decisao="recusa").json()["estado"] == "recusada"
    assert amb.executar(op["id_operacao"]).status_code == 409


def test_visao_de_auditoria_reconstroi_a_operacao(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    amb.executar(op["id_operacao"])
    aud = amb.http.get(f"/operacoes/{op['id_operacao']}/auditoria").json()
    assert aud["estado_reconstruido"] == "executada"
    assert [e["tipo"] for e in aud["eventos"]] == ["operacao_criada", "aprovacao_registrada", "operacao_executada"]
    # o ledger guarda hashes, não o conteúdo pessoal da retificação
    assert "Florianopolis" not in str(aud["eventos"]) and NASC_1 not in str(aud["eventos"])


def test_deve_registrar_operacao_nivel_e_vagas_quando_a_operacao_e_criada(amb):
    op = amb.criar(alteracoes=[{"campo": "registrado.nome", "valor_novo": "Helena Ficticia Sorensen Silva"}])

    evento = amb.http.get(f"/operacoes/{op['id_operacao']}/auditoria").json()["eventos"][0]["payload"]

    assert evento["versao_politica"] == "piso-v2"
    assert (evento["codigo_operacao"], evento["nivel_piso"], evento["nivel_final"]) == ("OP-02", 2, 2)
    assert [v["papeis"] for v in evento["vagas"]] == [["oficial"], ["substituto"]]
    assert evento["regras_acionadas"][0].startswith("OP-02")
    assert evento["serventia_titular"] == op["alvo"]["id_serventia"]


def test_deve_reconstruir_e_verificar_quando_o_ledger_tem_eventos_piso_v1_e_v2(amb):
    id_v1 = str(uuid.uuid4())
    envelope = Envelope(id_operacao=id_v1, decisao="aprova", hash_solicitacao="a" * 64, hash_alvo="b" * 64,
                        versao_politica="piso-v1", finalidade="corrigir", audiencia="ref04-gateway",
                        aprovador_id="ana", nonce="0" * 32, emitido_em=iso(amb.relogio()),
                        expira_em=iso(amb.relogio() + timedelta(hours=1))).model_dump()
    with amb.conn.transaction():
        amb.servico.ledger.anexar(amb.conn, "operacao_criada", id_v1, {
            "hash_solicitacao": "a" * 64, "hash_alvo": "b" * 64, "ref_alvo": "c" * 32,
            "tipo_operacao": "retificacao", "campos": ["registrado.nome"], "solicitante_id": "carla",
            "solicitante_papel": "escrevente", "prazo": iso(amb.relogio() + timedelta(days=7)),
            "versao_politica": "piso-v1", "quorum_exigido": 2, "papeis_permitidos": ["oficial", "substituto"],
            "regras_acionadas": ["R2: retificação de atributo de identidade (registrado.nome) exige 2 aprovações"]})
        amb.servico.ledger.anexar(amb.conn, "aprovacao_registrada", id_v1,
                                  assinar_envelope(envelope, amb.chaves["ana"]))
    op_v2 = amb.criar()

    v1 = Operacao.reconstruir(id_v1, Ledger.eventos(amb.conn, id_v1))
    v2 = Operacao.reconstruir(op_v2["id_operacao"], Ledger.eventos(amb.conn, op_v2["id_operacao"]))

    assert (v1.state, v1.quorum_exigido, v1.vagas, v1.versao_politica) == ("em_aprovacao", 2, None, "piso-v1")
    assert (v2.versao_politica, v2.nivel_piso) == ("piso-v2", 1)
    assert amb.verificacao()["integro"]
