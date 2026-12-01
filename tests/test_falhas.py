"""Cenários de falha: integridade, operação, modelo e recusa de evento incompatível."""
import copy
import hashlib
import json
import logging
import threading
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from ref04 import checkpoints, cripto, db, verificador
from ref04.api import criar_app
from ref04.canonico import canonico
from ref04.executores import ExecutorLocal
from ref04.ia import atributos
from ref04.ia.modelo import ModeloRisco
from ref04.ledger import Ledger
from ref04.operacao import Operacao
from ref04.servico import Servico
from ref04.tempo import iso
from conftest import DSN_APP, NASC_1, SEGREDO

GENITOR = [{"campo": "genitor[b1000000-0000-4000-8000-000000000002].nome", "valor_novo": "Marta Lima"}]
NOME = [{"campo": "registrado.nome", "valor_novo": "Helena Ficticia Sorensen Silva"}]


# ---------- integridade ----------

def test_deve_bloquear_execucao_quando_o_conteudo_e_alterado_no_banco(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    with amb.admin() as c:
        c.execute("UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}', '\"Outra/UF\"')")

    r = amb.executar(op["id_operacao"])

    assert r.status_code == 409 and r.json()["bloqueado"] == "conteudo_adulterado"


def test_deve_bloquear_execucao_quando_o_alvo_e_alterado_no_registro(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    with amb.admin() as c:
        c.execute("UPDATE registros SET ato = jsonb_set(ato, '{status}', '\"cancelado\"') WHERE matricula = %s",
                  (NASC_1,))

    r = amb.executar(op["id_operacao"])

    assert r.status_code == 409 and r.json()["bloqueado"] == "alvo_alterado"


def _ledger_de_tres_operacoes(amb):
    for _ in range(3):
        id_op = amb.criar()["id_operacao"]
        amb.decidir(id_op, "ana")
        amb.executar(id_op)
    exportacao = amb.anonimo.get("/ledger/exportacao").json()
    return exportacao["eventos"], exportacao["checkpoints"], exportacao["chave_publica_servico"]


def test_deve_detectar_evento_editado_no_ledger(amb):
    eventos, cps, chave = _ledger_de_tres_operacoes(amb)
    alterados = copy.deepcopy(eventos)
    alterados[1]["payload"]["executado_por"] = "outra-pessoa"

    problemas = verificador.verificar_cadeia(alterados, chave, cps).problemas

    assert any("não confere com o hash" in p for p in problemas)


def test_deve_detectar_lacuna_quando_um_evento_e_removido(amb):
    eventos, cps, chave = _ledger_de_tres_operacoes(amb)

    problemas = verificador.verificar_cadeia(eventos[:3] + eventos[4:], chave, cps).problemas

    assert any(p.startswith("lacuna") for p in problemas)


def test_deve_detectar_reordenacao_de_eventos(amb):
    eventos, cps, chave = _ledger_de_tres_operacoes(amb)
    alterados = copy.deepcopy(eventos)
    alterados[2]["seq"], alterados[3]["seq"] = alterados[3]["seq"], alterados[2]["seq"]

    problemas = verificador.verificar_cadeia(alterados, chave, cps).problemas

    assert any("encadeamento quebrado" in p for p in problemas)


def test_deve_detectar_assinatura_de_servico_invalida(amb):
    eventos, cps, chave = _ledger_de_tres_operacoes(amb)
    alterados = copy.deepcopy(eventos)
    alterados[0]["assinatura_servico"] = "AAAA"

    problemas = verificador.verificar_cadeia(alterados, chave, cps).problemas

    assert any("assinatura do serviço inválida" in p for p in problemas)


def test_deve_detectar_truncamento_com_checkpoint_anterior(amb):
    eventos, cps, chave = _ledger_de_tres_operacoes(amb)

    problemas = verificador.verificar_cadeia(eventos[:-2], chave, cps).problemas

    assert any(p.startswith("truncamento") for p in problemas)


def test_deve_recusar_checkpoint_com_assinatura_invalida(amb):
    eventos, cps, chave = _ledger_de_tres_operacoes(amb)
    alterados = copy.deepcopy(cps)
    alterados[-1]["raiz"] = "00" * 32

    problemas = verificador.verificar_cadeia(eventos, chave, alterados).problemas

    assert any("checkpoint" in p and "inválida" in p for p in problemas)


def test_deve_apontar_raiz_divergente_no_checkpoint(amb):
    eventos, _, chave = _ledger_de_tres_operacoes(amb)
    alterados = copy.deepcopy(eventos)
    alterados[1]["hash_evento"] = "ab" * 32
    forjado = checkpoints.emitir(alterados, amb.servico.chave_servico, amb.relogio())

    problemas = verificador.verificar_cadeia(eventos, chave, [forjado]).problemas

    assert any("divergente" in p for p in problemas)


def test_deve_recusar_prova_de_inclusao_alterada(amb):
    _, cps, chave = _ledger_de_tres_operacoes(amb)
    prova = amb.anonimo.get("/ledger/provas/2").json()
    prova["hash_evento"] = "cd" * 32

    assert not verificador.verificar_prova(prova, cps, chave)


# ---------- operação ----------

def test_deve_executar_uma_unica_vez_sob_duas_execucoes_concorrentes(amb):
    op = amb.criar(alteracoes=NOME)
    id_op = op["id_operacao"]
    amb.decidir(id_op, "ana")
    amb.decidir(id_op, "bruno")
    assert amb.http.get(f"/operacoes/{id_op}").json()["estado"] == "aprovada"

    barreira = threading.Barrier(2)
    resultados = []

    def executar():
        conn = db.conectar(DSN_APP)
        try:
            servico = Servico(conn, amb.servico.chave_servico, ExecutorLocal(), chave_hmac=amb.chave_hmac,
                              repositorio_checkpoints=amb.repositorio, relogio=amb.relogio)
            with TestClient(criar_app(servico, SEGREDO)) as cliente:
                cliente.headers.update(amb.token("carla", "escrevente"))
                barreira.wait()
                resultados.append(cliente.post(f"/operacoes/{id_op}/execucao"))
        finally:
            conn.close()

    threads = [threading.Thread(target=executar) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert sorted(r.status_code for r in resultados) == [200, 409]
    eventos = amb.http.get(f"/operacoes/{id_op}/auditoria").json()["eventos"]
    assert [e["tipo"] for e in eventos].count("operacao_executada") == 1


def test_deve_concluir_operacao_quando_o_checkpoint_falha(amb, tmp_path, caplog):
    bloqueador = tmp_path / "nao_e_diretorio"
    bloqueador.write_text("x")
    amb.repositorio.caminho = bloqueador / "checkpoints.jsonl"
    id_op = amb.criar()["id_operacao"]
    amb.decidir(id_op, "ana")

    with caplog.at_level(logging.ERROR):
        r = amb.executar(id_op)

    assert r.status_code == 200 and r.json()["estado"] == "executada"
    assert "falha ao emitir checkpoint" in caplog.text


def test_deve_bloquear_execucao_quando_o_aprovador_e_desativado(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    with amb.admin() as c:
        c.execute("UPDATE aprovadores SET ativo = false WHERE id = 'ana'")

    r = amb.executar(op["id_operacao"])

    assert r.status_code == 409 and r.json()["bloqueado"] == "quorum_insuficiente_na_execucao"


def test_deve_bloquear_execucao_quando_a_aprovacao_expira(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana", validade_min=30)
    amb.relogio.avancar(minutes=31)

    r = amb.executar(op["id_operacao"])

    assert r.status_code == 409 and r.json()["bloqueado"] == "quorum_insuficiente_na_execucao"


def test_deve_bloquear_execucao_de_nivel_3_sem_registrador_externo(amb):
    op = amb.criar(alteracoes=GENITOR)
    id_op = op["id_operacao"]
    amb.decidir(id_op, "ana")
    amb.decidir(id_op, "bruno")

    r = amb.executar(id_op)

    assert r.status_code == 409 and r.json()["bloqueado"] == "registrador_externo_exigido"


def test_deve_bloquear_execucao_de_operacao_expirada(amb):
    op = amb.criar()
    amb.relogio.avancar(days=8)

    r = amb.executar(op["id_operacao"])

    assert r.status_code == 409 and r.json()["bloqueado"] == "operacao_expirada"


# ---------- risco residual aceito ----------

def test_aceita_conluio_quando_o_quorum_completo_aprova(amb):
    """O controle verifica o processo, não a intenção: um quórum completo conivente passa."""
    op = amb.criar(alteracoes=NOME)
    amb.decidir(op["id_operacao"], "ana")
    amb.decidir(op["id_operacao"], "bruno")

    assert amb.executar(op["id_operacao"]).json()["estado"] == "executada"


def test_aceita_a_mesma_pessoa_em_dois_cadastros_quando_as_chaves_sao_distintas(amb):
    """O sistema distingue chaves, não pessoas: dois cadastros da mesma pessoa preenchem duas vagas."""
    op = amb.criar(alteracoes=NOME)
    amb.decidir(op["id_operacao"], "ana")
    amb.decidir(op["id_operacao"], "edu")

    assert amb.executar(op["id_operacao"]).json()["estado"] == "executada"


# ---------- modelo ----------

def test_deve_aplicar_so_o_piso_quando_o_modelo_esta_ausente(amb):
    op = amb.criar(alteracoes=NOME)

    evento = amb.http.get(f"/operacoes/{op['id_operacao']}/auditoria").json()["eventos"][0]["payload"]

    assert op["nivel_final"] == op["nivel_piso"] == 2
    assert evento["ia"] == {"aplicada": False}


def _metadados_assinados(tmp_path, chave, conteudo: bytes = b"modelo-falso"):
    modelos = tmp_path / "modelos"
    modelos.mkdir()
    (modelos / "modelo.joblib").write_bytes(conteudo)
    metadados = {"sha256": hashlib.sha256(conteudo).hexdigest(), "atributos": atributos.NOMES,
                 "classes": [1, 2, 3], "modelo": "lr", "calibracao": "sigmoid", "seed_dados": "42",
                 "explicacao": None}
    metadados["assinatura"] = cripto.assinar(chave, canonico(metadados))
    (modelos / "metadados.json").write_text(json.dumps(metadados), encoding="utf-8")
    return modelos, cripto.publica_b64(chave)


def test_deve_recusar_modelo_quando_o_sha256_nao_confere(tmp_path):
    chave = cripto.gerar_chave()
    modelos, publica = _metadados_assinados(tmp_path, chave)
    with open(modelos / "modelo.joblib", "ab") as f:
        f.write(b"adulterado")

    assert ModeloRisco.carregar(modelos, publica) is None


def test_deve_recusar_modelo_quando_os_metadados_foram_adulterados(tmp_path):
    chave = cripto.gerar_chave()
    modelos, publica = _metadados_assinados(tmp_path, chave)
    metadados = json.loads((modelos / "metadados.json").read_text(encoding="utf-8"))
    metadados["modelo"] = "gb"
    (modelos / "metadados.json").write_text(json.dumps(metadados), encoding="utf-8")

    assert ModeloRisco.carregar(modelos, publica) is None


def test_deve_recusar_modelo_sem_assinatura(tmp_path):
    chave = cripto.gerar_chave()
    modelos, publica = _metadados_assinados(tmp_path, chave)
    metadados = json.loads((modelos / "metadados.json").read_text(encoding="utf-8"))
    del metadados["assinatura"]
    (modelos / "metadados.json").write_text(json.dumps(metadados), encoding="utf-8")

    assert ModeloRisco.carregar(modelos, publica) is None


def test_deve_recusar_modelo_quando_nao_ha_chave_publica(tmp_path, caplog):
    chave = cripto.gerar_chave()
    modelos, _ = _metadados_assinados(tmp_path, chave)

    with caplog.at_level(logging.WARNING):
        assert ModeloRisco.carregar(modelos, None) is None

    assert "chave pública do modelo ausente" in caplog.text


# ---------- evento incompatível ----------

def test_deve_recusar_evento_sem_os_campos_da_politica_atual(amb):
    id_op = str(uuid.uuid4())
    with amb.conn.transaction():
        amb.servico.ledger.anexar(amb.conn, "operacao_criada", id_op, {
            "hash_solicitacao": "a" * 64, "hash_alvo": "b" * 64, "ref_alvo": "c" * 32,
            "tipo_operacao": "retificacao", "campos": ["registrado.nome"], "solicitante_id": "carla",
            "solicitante_papel": "escrevente", "prazo": iso(amb.relogio() + timedelta(days=7)),
            "versao_politica": "piso-v3", "quorum_exigido": 2, "papeis_permitidos": ["oficial", "substituto"],
            "regras_acionadas": ["OP-02: retificação de atributo de identidade exige 2 aprovações"]})

    with pytest.raises(LookupError):
        Operacao.reconstruir(id_op, Ledger.eventos(amb.conn, id_op))
