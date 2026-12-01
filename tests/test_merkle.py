"""Árvore de Merkle, checkpoints e provas de inclusão (AC-18 a AC-21)."""
import copy
import hashlib
import json
import logging

import pytest

from ref04 import checkpoints, merkle, verificador
from ref04.merkle import folha_de_dados, prova_inclusao, raiz, verificar_inclusao

# Vetores de teste do Certificate Transparency (RFC 6962): entradas das folhas e raízes esperadas
# para as árvores formadas pelas primeiras 1 a 8 entradas.
ENTRADAS_CT = ["", "00", "10", "2021", "3031", "40414243", "5051525354555657", "606162636465666768696a6b6c6d6e6f"]
RAIZES_CT = [
    "6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d",
    "fac54203e7cc696cf0dfcb42c92a1d9dbaf70ad9e621f4bd8d98662f00e3c125",
    "aeb6bcfe274b70a14fb067a5e5578264db0fa9b51af5e0ba159158f329e06e77",
    "d37ee418976dd95753c1c73862b9398fa2a2cf9b4ff0fdfe8b30cd95209614b7",
    "4e3bbb1f7b478dcfe71fb631631519a3bca12c9aefca1612bfce4c13a86264d4",
    "76e67dadbcdf1e10e1b74ddc608abd2f98dfb16fbce75277b5232a127f2087ef",
    "ddb89be403809e325750d3d263cd78929c2942b7942a34b77e122c9594a74c8c",
    "5dc9da79a70659a9ad559cb701ded9a2ab9d823aad2f4960cfe370eff4604328",
]


def _folhas(n):
    return [folha_de_dados(i.to_bytes(4, "big")) for i in range(n)]


@pytest.mark.parametrize("n", range(1, 9))
def test_deve_reproduzir_os_vetores_do_certificate_transparency_quando_a_arvore_tem_ate_8_folhas(n):
    folhas = [folha_de_dados(bytes.fromhex(e)) for e in ENTRADAS_CT[:n]]

    r = raiz(folhas)

    assert r.hex() == RAIZES_CT[n - 1]


def test_deve_ser_o_hash_vazio_quando_a_arvore_nao_tem_folhas():
    assert raiz([]) == hashlib.sha256(b"").digest()


def test_deve_verificar_toda_prova_quando_n_vai_ate_33():
    for n in range(1, 34):
        folhas = _folhas(n)
        r = raiz(folhas)
        for m in range(n):
            assert verificar_inclusao(folhas[m], m, n, prova_inclusao(m, folhas), r), (m, n)


def test_deve_falhar_a_verificacao_quando_folha_caminho_indice_ou_raiz_sao_alterados():
    n, m = 13, 6
    folhas = _folhas(n)
    r, caminho = raiz(folhas), prova_inclusao(m, folhas)
    outro = folha_de_dados(b"adulterado")

    assert not verificar_inclusao(outro, m, n, caminho, r)
    assert not verificar_inclusao(folhas[m], m, n, [outro] + caminho[1:], r)
    assert not verificar_inclusao(folhas[m], m + 1, n, caminho, r)
    assert not verificar_inclusao(folhas[m], m, n, caminho, outro)
    assert not verificar_inclusao(folhas[m], m, n, caminho[:-1], r)
    assert not verificar_inclusao(folhas[m], n, n, caminho, r)


def test_deve_recusar_a_prova_quando_o_indice_esta_fora_da_arvore():
    with pytest.raises(IndexError):
        prova_inclusao(5, _folhas(5))


def _eventos(amb):
    return amb.anonimo.get("/ledger/exportacao").json()["eventos"]


def _confere(amb, cp):
    eventos = _eventos(amb)[:cp["tamanho"]]
    assert checkpoints.assinatura_valida(cp, amb.servico.chave_publica_servico)
    assert cp["raiz"] == merkle.raiz([merkle.folha(e["hash_evento"]) for e in eventos]).hex()
    assert cp["hash_ultimo_evento"] == eventos[-1]["hash_evento"]


def test_deve_gravar_checkpoint_assinado_em_arquivo_quando_a_operacao_e_executada(amb):
    id_op = amb.criar()["id_operacao"]
    amb.decidir(id_op, "ana")

    amb.executar(id_op)

    cps = amb.repositorio.listar()
    assert len(cps) == 1 and cps[0]["tamanho"] == len(_eventos(amb))
    assert amb.repositorio.caminho.exists()
    _confere(amb, cps[0])


def test_deve_gravar_checkpoint_quando_a_operacao_e_recusada(amb):
    id_op = amb.criar()["id_operacao"]

    amb.decidir(id_op, "ana", decisao="recusa")

    assert len(amb.repositorio.listar()) == 1
    _confere(amb, amb.repositorio.ultimo())


def test_deve_gravar_checkpoint_quando_a_operacao_expira(amb):
    id_op = amb.criar()["id_operacao"]
    amb.relogio.avancar(days=8)

    r = amb.decidir(id_op, "ana")

    assert r.json()["bloqueado"] == "operacao_expirada"
    assert len(amb.repositorio.listar()) == 1
    assert _eventos(amb)[amb.repositorio.ultimo()["tamanho"] - 1]["tipo"] == "operacao_expirada"


def test_nao_deve_gravar_checkpoint_quando_a_operacao_ainda_nao_terminou(amb):
    id_op = amb.criar()["id_operacao"]

    amb.decidir(id_op, "ana")

    assert amb.repositorio.listar() == []


@pytest.mark.parametrize("usuario, papel, status", [("ana", "oficial", 201), ("rui", "registrador_externo", 201),
                                                     ("carla", "escrevente", 403)])
def test_deve_emitir_sob_demanda_so_para_oficial_e_registrador_externo(amb, usuario, papel, status):
    amb.criar()

    r = amb.anonimo.post("/ledger/checkpoints", headers=amb.token(usuario, papel))

    assert r.status_code == status
    if status == 201:
        _confere(amb, r.json())
        assert amb.anonimo.get("/ledger/checkpoints").json() == [r.json()]


def test_deve_entregar_prova_verificavel_quando_qualquer_evento_e_consultado(amb):
    for _ in range(3):
        id_op = amb.criar()["id_operacao"]
        amb.decidir(id_op, "ana")
        amb.executar(id_op)
    cp = amb.repositorio.ultimo()

    for seq in range(1, cp["tamanho"] + 1):
        p = amb.anonimo.get(f"/ledger/provas/{seq}").json()
        assert verificar_inclusao(merkle.folha(p["hash_evento"]), seq - 1, p["tamanho"],
                                  [bytes.fromhex(h) for h in p["caminho"]], bytes.fromhex(cp["raiz"]))


def test_deve_responder_404_quando_a_prova_pede_evento_fora_do_checkpoint(amb):
    sem_checkpoint = amb.anonimo.get("/ledger/provas/1")
    amb.anonimo.post("/ledger/checkpoints", headers=amb.token("ana", "oficial"))
    tamanho = amb.repositorio.ultimo()["tamanho"]

    fora = amb.anonimo.get(f"/ledger/provas/{tamanho + 1}")

    assert sem_checkpoint.status_code == 404 and fora.status_code == 404


def test_nao_deve_desfazer_a_execucao_quando_a_gravacao_do_checkpoint_falha(amb, tmp_path, caplog):
    bloqueador = tmp_path / "nao_e_diretorio"
    bloqueador.write_text("x")
    amb.repositorio.caminho = bloqueador / "checkpoints.jsonl"
    id_op = amb.criar()["id_operacao"]
    amb.decidir(id_op, "ana")

    with caplog.at_level(logging.ERROR):
        r = amb.executar(id_op)

    assert r.status_code == 200 and r.json()["estado"] == "executada"
    assert "falha ao emitir checkpoint" in caplog.text


def test_deve_incluir_os_checkpoints_quando_o_ledger_e_exportado(amb):
    id_op = amb.criar()["id_operacao"]
    amb.decidir(id_op, "ana")
    amb.executar(id_op)

    exportacao = amb.anonimo.get("/ledger/exportacao").json()

    assert exportacao["checkpoints"] == amb.repositorio.listar()


@pytest.fixture
def ledger(amb):
    """Três operações executadas: o último checkpoint cobre o ledger inteiro."""
    for _ in range(3):
        id_op = amb.criar()["id_operacao"]
        amb.decidir(id_op, "ana")
        amb.executar(id_op)
    exportacao = amb.anonimo.get("/ledger/exportacao").json()
    return exportacao["eventos"], exportacao["checkpoints"], exportacao["chave_publica_servico"]


def _problemas(eventos, cps, chave):
    return verificador.verificar_cadeia(eventos, chave, cps).problemas


def test_deve_ser_integro_quando_ledger_e_checkpoints_nao_foram_alterados(ledger):
    eventos, cps, chave = ledger

    assert _problemas(eventos, cps, chave) == []


def test_deve_detectar_truncamento_quando_os_ultimos_eventos_sao_removidos(ledger):
    eventos, cps, chave = ledger

    problemas = _problemas(eventos[:-2], cps + cps[-1:], chave)   # checkpoint repetido

    assert [p for p in problemas if p.startswith("truncamento")] == [problemas[0]]
    assert _problemas(eventos[:-2], [], chave) == []   # sem checkpoint, a cadeia restante parece íntegra


def test_deve_detectar_quando_um_evento_e_editado(ledger):
    eventos, cps, chave = copy.deepcopy(ledger)
    eventos[4]["payload"]["executado_por"] = "outra-pessoa"

    problemas = _problemas(eventos, cps, chave)

    assert any("não confere com o hash" in p for p in problemas)


def test_deve_detectar_quando_um_evento_do_meio_e_removido(ledger):
    eventos, cps, chave = ledger

    problemas = _problemas(eventos[:3] + eventos[4:], cps, chave)

    assert any(p.startswith("lacuna") for p in problemas)
    assert any("divergente" in p or p.startswith("truncamento") for p in problemas)


def test_deve_detectar_quando_dois_eventos_sao_reordenados(ledger):
    eventos, cps, chave = copy.deepcopy(ledger)
    eventos[2]["seq"], eventos[3]["seq"] = eventos[3]["seq"], eventos[2]["seq"]

    problemas = _problemas(eventos, cps, chave)

    assert any("encadeamento quebrado" in p for p in problemas)


def test_deve_apontar_quando_a_assinatura_do_checkpoint_e_invalida(ledger):
    eventos, cps, chave = copy.deepcopy(ledger)
    cps[-1]["raiz"] = "00" * 32

    problemas = _problemas(eventos, cps, chave)

    assert problemas == [f"assinatura do checkpoint de {cps[-1]['tamanho']} eventos inválida"]


def test_deve_apontar_quando_o_checkpoint_autentico_nao_corresponde_ao_ledger(amb, ledger):
    eventos, cps, chave = ledger
    alterados = copy.deepcopy(eventos)
    alterados[1]["hash_evento"] = "ab" * 32
    forjado = checkpoints.emitir(alterados, amb.servico.chave_servico, amb.relogio())

    problemas = _problemas(eventos, [forjado], chave)

    assert problemas == [f"checkpoint de {len(eventos)} eventos divergente: a raiz recalculada não confere"]


def test_deve_detectar_pela_api_quando_um_superusuario_trunca_o_banco(amb, ledger):
    with amb.admin() as c:
        c.execute("ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao")
        c.execute("DELETE FROM eventos WHERE seq > (SELECT max(seq) - 2 FROM eventos)")
        c.execute("ALTER TABLE eventos ENABLE TRIGGER eventos_sem_alteracao")

    v = amb.anonimo.get("/ledger/verificacao").json()

    assert not v["integro"] and any(p.startswith("truncamento") for p in v["problemas"])


def _grava(tmp_path, nome, linhas):
    caminho = tmp_path / nome
    caminho.write_text("\n".join(json.dumps(x) for x in linhas), encoding="utf-8")
    return str(caminho)


def test_deve_validar_prova_e_detectar_truncamento_quando_o_verificador_roda_pela_linha_de_comando(
        amb, ledger, tmp_path, capsys):
    eventos, cps, chave = ledger
    prova = amb.anonimo.get("/ledger/provas/3").json()
    args = ["--chave-servico", chave, "--checkpoints", _grava(tmp_path, "cps.jsonl", cps)]

    with pytest.raises(SystemExit) as integro:
        verificador.main([_grava(tmp_path, "ledger.jsonl", eventos), *args,
                          "--prova", _grava(tmp_path, "prova.json", [prova])])
    saida_integra = capsys.readouterr().out
    with pytest.raises(SystemExit) as truncado:
        verificador.main([_grava(tmp_path, "truncado.jsonl", eventos[:-1]), *args])

    assert integro.value.code == 0 and "ÍNTEGRO" in saida_integra and "VÁLIDA" in saida_integra
    assert truncado.value.code == 1 and "truncamento" in capsys.readouterr().out


def test_deve_recusar_a_prova_quando_ela_foi_adulterada(amb, ledger):
    _, cps, chave = ledger
    prova = amb.anonimo.get("/ledger/provas/2").json()
    prova["hash_evento"] = "cd" * 32

    assert not verificador.verificar_prova(prova, cps, chave)
