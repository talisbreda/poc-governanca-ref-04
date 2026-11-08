"""Cenários normais."""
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

    assert evento["versao_politica"] == "piso-v3"
    assert (evento["codigo_operacao"], evento["nivel_piso"], evento["nivel_final"]) == ("OP-02", 2, 2)
    assert [v["papeis"] for v in evento["vagas"]] == [["oficial"], ["substituto"]]
    assert evento["regras_acionadas"][0].startswith("OP-02")
    assert evento["serventia_titular"] == op["alvo"]["id_serventia"]
