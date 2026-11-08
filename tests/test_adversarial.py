"""Tentativas de desvio: cada uma deve ser bloqueada e registrada no ledger."""
import psycopg
import pytest

from ref04.cli import assinar_envelope, construir_envelope
from conftest import NASC_1, NASC_2


def _bloqueios(amb, id_op):
    return [e["payload"]["motivo"] for e in amb.http.get(f"/operacoes/{id_op}/auditoria").json()["eventos"]
            if e["tipo"] == "tentativa_bloqueada"]


def test_alteracao_do_conteudo_entre_aprovacoes_invalida_a_anterior(amb):
    """Entrega demonstrável do catálogo: alteração entre as duas aprovações é detectada."""
    nome = [{"campo": "registrado.nome", "valor_novo": "Helena Ficticia Sorensen Silva"}]
    op = amb.criar(alteracoes=nome)
    id_op = op["id_operacao"]
    amb.decidir(id_op, "ana")
    visao_antiga = amb.http.get(f"/operacoes/{id_op}").json()
    # solicitante troca o nome aprovado por outro
    r = amb.http.put(f"/operacoes/{id_op}", headers=amb.token("carla", "escrevente"), json={
        "tipo_operacao": "retificacao", "matricula": NASC_1,
        "alteracoes": [{"campo": "registrado.nome", "valor_novo": "Nome Totalmente Diferente"}],
        "finalidade": "corrigir erro material de digitação", "justificativa": "DNV"})
    assert r.json()["estado"] == "criada" and r.json()["aprovacoes"] == []
    # o segundo aprovador ainda assina a versão antiga: bloqueado
    env = construir_envelope(visao_antiga, "bruno", agora=amb.relogio())
    r = amb.http.post(f"/operacoes/{id_op}/decisoes", json=assinar_envelope(env, amb.chaves["bruno"]))
    assert r.status_code == 409 and r.json()["bloqueado"] == "conteudo_divergente"
    assert amb.executar(id_op).status_code == 409
    assert "conteudo_divergente" in _bloqueios(amb, id_op)


def _alterar(amb, id_op, alteracoes):
    return amb.http.put(f"/operacoes/{id_op}", headers=amb.token("carla", "escrevente"), json={
        "tipo_operacao": "retificacao", "matricula": NASC_1, "alteracoes": alteracoes,
        "finalidade": "corrigir erro material de digitação", "justificativa": "DNV"})


def test_deve_bloquear_alteracao_que_troca_o_campo_por_um_de_nivel_maior(amb):
    """Uma OP-01 alterada para mudar o nome (OP-02) seria executada com uma só aprovação."""
    op = amb.criar()   # OP-01: registrado.naturalidade, nível 1
    id_op = op["id_operacao"]
    amb.decidir(id_op, "ana")

    r = _alterar(amb, id_op, [{"campo": "registrado.nome", "valor_novo": "Outro Nome"}])

    assert r.status_code == 409 and r.json()["bloqueado"] == "alteracao_muda_campos"
    visao = amb.http.get(f"/operacoes/{id_op}").json()
    assert visao["conteudo"]["alteracoes"] == op["conteudo"]["alteracoes"]
    assert visao["aprovacoes"] == ["ana"]   # a tentativa foi desfeita; nada mudou
    assert "alteracao_muda_campos" in _bloqueios(amb, id_op)


def test_deve_bloquear_alteracao_que_troca_o_campo_quando_o_nivel_seria_o_mesmo(amb):
    op = amb.criar()   # registrado.naturalidade (OP-01)

    r = _alterar(amb, op["id_operacao"], [{"campo": "dados_nascimento.hora_nascimento", "valor_novo": "09:00:00"}])

    assert r.status_code == 409 and r.json()["bloqueado"] == "alteracao_muda_campos"


def test_deve_aceitar_alteracao_quando_so_os_valores_mudam_mesmo_em_outra_ordem(amb):
    op = amb.criar(alteracoes=[{"campo": "registrado.naturalidade", "valor_novo": "Florianopolis/SC"},
                               {"campo": "dados_nascimento.hora_nascimento", "valor_novo": "08:45:00"}])

    r = _alterar(amb, op["id_operacao"], [{"campo": "dados_nascimento.hora_nascimento", "valor_novo": "08:50:00"},
                                          {"campo": "registrado.naturalidade", "valor_novo": "Palhoca/SC"}])

    assert r.status_code == 200 and r.json()["estado"] == "criada"
    assert (r.json()["codigo_operacao"], r.json()["nivel_final"]) == ("OP-01", 1)


def test_adulteracao_direta_no_banco_bloqueia_a_execucao(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    with amb.admin() as c:   # insider com acesso ao banco troca o valor aprovado
        c.execute("UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}', '\"Outra/UF\"')")
    r = amb.executar(op["id_operacao"])
    assert r.status_code == 409 and r.json()["bloqueado"] == "conteudo_adulterado"


def test_replay_da_mesma_aprovacao(amb):
    op = amb.criar(alteracoes=[{"campo": "registrado.nome", "valor_novo": "X Y"}])
    visao = amb.http.get(f"/operacoes/{op['id_operacao']}").json()
    corpo = assinar_envelope(construir_envelope(visao, "ana", agora=amb.relogio()), amb.chaves["ana"])
    assert amb.http.post(f"/operacoes/{op['id_operacao']}/decisoes", json=corpo).status_code == 200
    r = amb.http.post(f"/operacoes/{op['id_operacao']}/decisoes", json=corpo)
    assert r.json()["bloqueado"] == "replay"


def test_aprovacao_reutilizada_em_outra_operacao(amb):
    a = amb.criar()
    b = amb.criar(matricula=NASC_2)
    visao_a = amb.http.get(f"/operacoes/{a['id_operacao']}").json()
    corpo = assinar_envelope(construir_envelope(visao_a, "ana", agora=amb.relogio()), amb.chaves["ana"])
    r = amb.http.post(f"/operacoes/{b['id_operacao']}/decisoes", json=corpo)
    assert r.json()["bloqueado"] == "envelope_de_outra_operacao"


@pytest.mark.parametrize("aprovador,motivo", [("carla", "solicitante_nao_pode_aprovar")])
def test_solicitante_nao_aprova_o_proprio_pedido(amb, aprovador, motivo):
    op = amb.criar()
    assert amb.decidir(op["id_operacao"], aprovador).json()["bloqueado"] == motivo


def test_papel_inadequado(amb):
    op = amb.criar(solicitante="ana", papel="oficial")
    assert amb.decidir(op["id_operacao"], "carla").json()["bloqueado"] == "papel_inadequado"


def test_mesmo_aprovador_duas_vezes(amb):
    op = amb.criar(alteracoes=[{"campo": "registrado.nome", "valor_novo": "X Y"}])
    amb.decidir(op["id_operacao"], "ana")
    assert amb.decidir(op["id_operacao"], "ana").json()["bloqueado"] == "aprovador_repetido"


def test_assinatura_forjada(amb):
    op = amb.criar()
    visao = amb.http.get(f"/operacoes/{op['id_operacao']}").json()
    corpo = assinar_envelope(construir_envelope(visao, "ana", agora=amb.relogio()), amb.chaves["bruno"])
    assert amb.http.post(f"/operacoes/{op['id_operacao']}/decisoes", json=corpo).json()["bloqueado"] == "assinatura_invalida"


def test_aprovacao_expira_antes_da_execucao(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana", validade_min=30)
    amb.relogio.avancar(minutes=31)
    r = amb.executar(op["id_operacao"])
    assert r.json()["bloqueado"] == "quorum_insuficiente_na_execucao"


def test_versao_de_politica_divergente(amb):
    op = amb.criar()
    visao = amb.http.get(f"/operacoes/{op['id_operacao']}").json()
    visao["versao_politica"] = "piso-v0-mais-brando"
    corpo = assinar_envelope(construir_envelope(visao, "ana", agora=amb.relogio()), amb.chaves["ana"])
    r = amb.http.post(f"/operacoes/{op['id_operacao']}/decisoes", json=corpo)
    assert r.json()["bloqueado"] == "versao_politica_divergente"


def test_ato_alterado_entre_aprovacao_e_execucao(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    with amb.admin() as c:
        c.execute("UPDATE registros SET ato = jsonb_set(ato, '{status}', '\"cancelado\"') WHERE matricula = %s", (NASC_1,))
    assert amb.executar(op["id_operacao"]).json()["bloqueado"] == "alvo_alterado"


def test_cli_recusa_assinar_se_o_servidor_mentir_o_hash(amb):
    from ref04.cli import ConteudoNaoConfere
    op = amb.criar()
    visao = amb.http.get(f"/operacoes/{op['id_operacao']}").json()
    visao["conteudo"]["alteracoes"][0]["valor_novo"] = "Valor que o servidor esconde"
    with pytest.raises(ConteudoNaoConfere):
        construir_envelope(visao, "ana", agora=amb.relogio())


def test_operacao_expira_pelo_prazo(amb):
    op = amb.criar()
    amb.relogio.avancar(days=8)
    assert amb.decidir(op["id_operacao"], "ana").json()["bloqueado"] == "operacao_expirada"
    assert amb.http.get(f"/operacoes/{op['id_operacao']}").json()["estado"] == "expirada"


# ---------- integridade do ledger ----------

def test_papel_da_aplicacao_nao_altera_nem_apaga_eventos(amb):
    amb.criar()
    for sql in ("UPDATE eventos SET tipo = 'x'", "DELETE FROM eventos"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            amb.conn.execute(sql)


def test_trigger_bloqueia_ate_o_administrador(amb):
    amb.criar()
    with amb.admin() as c, pytest.raises(psycopg.errors.RaiseException):
        c.execute("DELETE FROM eventos")


def _fluxo_completo(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    amb.executar(op["id_operacao"])
    assert amb.verificacao()["integro"]


def test_superusuario_edita_evento_e_o_verificador_detecta(amb):
    _fluxo_completo(amb)
    with amb.admin() as c:
        c.execute("ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao")
        c.execute("UPDATE eventos SET payload = jsonb_set(payload, '{executado_por}', '\"ana\"') "
                  "WHERE tipo = 'operacao_executada'")
    v = amb.verificacao()
    assert not v["integro"] and any("não confere com o hash" in p for p in v["problemas"])


def test_superusuario_remove_evento_do_meio(amb):
    _fluxo_completo(amb)
    with amb.admin() as c:
        c.execute("ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao")
        c.execute("DELETE FROM eventos WHERE tipo = 'aprovacao_registrada'")
    v = amb.verificacao()
    assert any("lacuna" in p for p in v["problemas"]) and any("encadeamento" in p for p in v["problemas"])


def test_superusuario_recalcula_hashes_mas_nao_tem_a_chave_do_servico(amb):
    from ref04.canonico import hash_canonico
    from ref04.ledger import corpo_do_evento
    _fluxo_completo(amb)
    eventos = amb.servico.exportar_ledger()
    alvo = next(e for e in eventos if e["tipo"] == "operacao_executada")
    alvo["payload"]["executado_por"] = "ana"
    alvo["hash_evento"] = hash_canonico(corpo_do_evento(alvo))   # reescrita "consistente"
    from ref04.verificador import verificar_cadeia
    rel = verificar_cadeia(eventos, amb.servico.chave_publica_servico)
    assert any("assinatura do serviço" in p for p in rel.problemas)
