"""Painel web: ambiente simulado, roteiro da demo em passos, modo automático e rotas JSON."""
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from conftest import DSN_ADMIN, DSN_APP
from ref04.painel.ambiente import NASC, Ambiente, Config, ErroPainel, Relogio
from ref04.painel.app import criar_painel
from ref04.painel.roteiro import CENAS, ONDE, Roteiro


@pytest.fixture
def painel(tmp_path):
    amb = Ambiente(Config(dsn_admin=DSN_ADMIN, dsn_app=DSN_APP, dir_trabalho=tmp_path / "painel"))
    yield amb
    amb.conn.close()


def _criar_nivel_2(painel, como="carla"):
    reg = painel.executar("criar", {"como": como, "campo": "registrado.nome", "valor": "Helena Nova"})
    assert reg["desfecho"] == "criada", reg
    return reg["operacao"]


# ---------- roteiro ----------

def test_deve_reproduzir_todos_os_passos_da_demo_quando_o_roteiro_roda_inteiro(painel):
    roteiro = Roteiro(painel)

    while roteiro.proximo() is not None:
        pass

    estados = [s["estado"] for s in roteiro.situacao]
    esperados = {"ok", "pulado"} if painel.modelo is None else {"ok"}
    assert set(estados) <= esperados, [(p.titulo, s) for (_, _, p), s in zip(roteiro.passos, roteiro.situacao)
                                       if s["estado"] not in esperados]
    final = painel.registros[-1]
    assert final["acao"] == "verificar_independente" and final["resultado"] == "bloqueado"
    assert any(d.startswith("truncamento") for d in final["detalhes"])


def test_deve_ter_equivalente_manual_quando_o_passo_usa_uma_acao(painel):
    acoes = painel.acoes()

    for cena in CENAS:
        for passo in cena.passos:
            if passo.funcao is None:
                assert passo.acao in acoes, passo.titulo
                assert passo.acao in ONDE, passo.titulo
            else:
                assert passo.manual, passo.titulo


def test_deve_pedir_a_cena_desde_o_inicio_quando_o_passo_depende_de_operacao_anterior(painel):
    roteiro = Roteiro(painel)
    k = next(k for k, (_, _, p) in enumerate(roteiro.passos) if p.params.get("operacao") == "@op2")

    sit = roteiro.executar_passo(k)

    assert sit["estado"] == "erro" and "carla pede retificação do NOME" in sit["mensagem"]


def test_deve_marcar_divergencia_quando_o_resultado_difere_do_esperado(painel):
    roteiro = Roteiro(painel)
    roteiro.executar_passo(0)
    painel.executar("decidir", {"como": "ana", "operacao": roteiro.ctx["op1"]})   # ação manual no meio

    sit = roteiro.executar_passo(1)   # "ana aprova" de novo

    assert sit["estado"] == "divergente" and sit["obtido"] == ["bloqueado", "aprovador_repetido"]


def test_deve_executar_a_demo_e_bloquear_acoes_manuais_quando_o_modo_automatico_roda(painel):
    app = TestClient(criar_painel(painel))

    r = app.post("/api/roteiro/automatico", json={"do_inicio": True, "intervalo": 30})
    bloqueada = app.post("/api/acoes/checkpoint_periodico", json={})
    app.post("/api/roteiro/pausar")
    time.sleep(0.2)
    pausada = app.post("/api/acoes/checkpoint_periodico", json={})
    app.post("/api/roteiro/parar")

    assert r.status_code == 200 and r.json()["ativo"]
    assert bloqueada.status_code == 409
    assert pausada.status_code == 200
    assert app.app.state.roteiro.situacao[0]["estado"] == "ok"


# ---------- papéis ----------

def test_deve_usar_o_token_de_quem_age_quando_a_pessoa_pede_e_aprova(painel):
    op = _criar_nivel_2(painel)

    propria = painel.executar("decidir", {"como": "carla", "operacao": op})
    da_ana = painel.executar("decidir", {"como": "ana", "operacao": op})

    assert propria["desfecho"] == "solicitante_nao_pode_aprovar"
    assert da_ana["desfecho"] == "em_aprovacao"
    assert [e["tipo"] for e in propria["eventos_novos"]] == ["tentativa_bloqueada"]
    assert painel.registros[0]["requisicao"]["token_de"] == "carla"


def test_deve_listar_como_pendente_so_para_quem_cabe_na_vaga_livre(painel):
    op = _criar_nivel_2(painel)
    painel.executar("decidir", {"como": "ana", "operacao": op})

    pendentes = {como: [o["id_operacao"] for o in painel.listar_operacoes(como) if o["pendente_para_mim"]]
                 for como in ("ana", "bruno", "carla", "rui")}

    assert pendentes == {"ana": [], "bruno": [op], "carla": [], "rui": []}


def test_deve_mostrar_o_valor_anterior_e_conferir_quando_a_operacao_ja_foi_executada(painel):
    # Arrange
    op = _criar_nivel_2(painel)
    antes = next(c["valor_atual"] for c in painel.detalhar_operacao("ana", op)["alvo_campos"]
                 if c["campo"] == "registrado.nome")
    painel.executar("decidir", {"como": "ana", "operacao": op})
    painel.executar("decidir", {"como": "bruno", "operacao": op})

    # Act
    execucao = painel.executar("executar", {"como": "carla", "operacao": op})
    detalhe = painel.detalhar_operacao("ana", op)

    # Assert
    assert execucao["desfecho"] == "executada", execucao
    assert detalhe["conferencia"]["ok"], detalhe["conferencia"]
    anterior = {c["campo"]: c["valor_atual"] for c in detalhe["alvo_campos_antes"]}
    atual = {c["campo"]: c["valor_atual"] for c in detalhe["alvo_campos"]}
    assert anterior["registrado.nome"] == antes != "Helena Nova"
    assert atual["registrado.nome"] == "Helena Nova"


def test_nao_deve_assinar_quando_o_conteudo_exibido_nao_confere_com_o_hash(painel):
    op = painel.executar("criar", {"como": "carla", "campo": "dados_nascimento.tipo_parto",
                                   "valor": "cesareo"})["operacao"]
    painel.executar("insider_alterar_conteudo", {"operacao": op, "valor": "forceps"})

    reg = painel.executar("decidir", {"como": "ana", "operacao": op})

    assert reg["desfecho"] == "nao_assinado" and reg["eventos_novos"] == []


def test_deve_permitir_aprovar_como_o_novo_aprovador_quando_o_cadastro_e_aceito(painel):
    painel.executar("propor_cadastro", {"id": "eva", "nome": "Eva", "papel": "oficial"})
    for como in ("ana", "bruno", "rui"):
        painel.executar("endossar", {"como": como, "candidato": "eva"})
    cadastro = painel.executar("cadastrar", {"como": "ana", "candidato": "eva"})
    op = painel.executar("criar", {"como": "carla", "campo": "registrado.naturalidade", "valor": "Palhoca/SC"})

    reg = painel.executar("decidir", {"como": "eva", "operacao": op["operacao"]})

    assert cadastro["desfecho"] == "cadastrado" and "eva" in painel.pessoas
    assert reg["desfecho"] == "aprovada"


# ---------- auditor e insider ----------

def test_deve_revelar_o_truncamento_so_com_a_testemunha_quando_o_arquivo_do_servidor_some(painel):
    op = painel.executar("criar", {"como": "carla", "campo": "registrado.naturalidade", "valor": "Palhoca/SC"})
    painel.executar("decidir", {"como": "ana", "operacao": op["operacao"]})
    painel.executar("executar", {"como": "carla", "operacao": op["operacao"]})
    painel.executar("insider_truncar", {"n": 2})
    painel.executar("insider_apagar_checkpoints")

    api = painel.executar("verificar_api")
    com = painel.executar("verificar_independente", {"testemunha": True})

    assert api["desfecho"] == "integro"
    assert com["desfecho"] == "problemas" and any(d.startswith("truncamento") for d in com["detalhes"])


def test_deve_validar_a_prova_de_inclusao_quando_ha_checkpoint(painel):
    painel.executar("checkpoint", {"como": "rui"})

    reg = painel.executar("prova", {"seq": 2})

    assert reg["desfecho"] == "prova_valida"


def test_deve_gerar_a_pagina_da_cadeia_quando_o_auditor_pede_a_visualizacao(painel):
    painel.executar("checkpoint", {"como": "ana"})

    pagina = painel.pagina_visualizacao()

    assert "<html" in pagina and "Auditoria do ledger REF-04" in pagina


# ---------- sistema ----------

def test_deve_recusar_acao_ou_parametro_desconhecido(painel):
    with pytest.raises(ErroPainel):
        painel.executar("apagar_tudo")
    with pytest.raises(ErroPainel):
        painel.executar("criar", {"quem": "carla"})


def test_deve_zerar_registros_e_mudar_a_versao_quando_o_ambiente_reinicia(painel):
    _criar_nivel_2(painel)
    versao = painel.versao

    reg = painel.executar("reiniciar")

    assert painel.versao == versao + 1
    assert painel.registros == [reg] and painel.listar_operacoes("rui") == []


def test_deve_so_avancar_quando_o_relogio_e_ajustado():
    inicio = datetime(2026, 11, 6, 13, 0, tzinfo=timezone.utc)
    rel = Relogio(inicio, fonte=lambda: inicio)

    rel.ajustar(rel.proxima_hora_local(22))

    assert rel() == datetime(2026, 11, 7, 1, 0, tzinfo=timezone.utc)
    with pytest.raises(ErroPainel):
        rel.ajustar(inicio)
    with pytest.raises(ErroPainel):
        rel.avancar(minutes=-5)
    assert rel.proxima_hora_local(22) == rel() + timedelta(days=1)


def test_deve_servir_a_pagina_e_as_rotas_json_quando_o_navegador_abre_o_painel(painel):
    app = TestClient(criar_painel(painel))

    pagina = app.get("/")
    criada = app.post("/api/acoes/criar", json={"como": "carla", "campo": "registrado.naturalidade",
                                                "valor": "Palhoca/SC", "matricula": NASC})
    detalhe = app.get(f"/api/operacoes/{criada.json()['operacao']}", params={"como": "bruno"})
    estado = app.get("/api/estado", params={"desde": 0, "versao": 0}).json()
    invalida = app.post("/api/acoes/nao_existe", json={})

    assert pagina.status_code == 200 and "painel.js" in pagina.text
    assert criada.status_code == 200 and detalhe.json()["conferencia"]["ok"]
    assert estado["registros"][-1]["acao"] == "criar" and estado["roteiro"]["total"] == sum(len(c.passos) for c in CENAS)
    assert invalida.status_code == 400
