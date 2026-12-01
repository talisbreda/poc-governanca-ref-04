"""Bootstrap e cadastro governado de aprovadores (AC-09 a AC-13)."""
import json

import pytest

from ref04 import cli, cripto
from ref04.bootstrap import aplicar, ler
from ref04.canonico import canonico, hash_canonico
from ref04.modelos import AprovadorEntrada

from conftest import APROVADORES, SERVENTIA


def _registros_de_aprovador(amb):
    return [e for e in amb.http.get("/ledger/exportacao").json()["eventos"] if e["tipo"] == "aprovador_registrado"]


def test_deve_cadastrar_os_aprovadores_iniciais_com_origem_bootstrap_quando_o_banco_esta_vazio(amb):
    eventos = _registros_de_aprovador(amb)

    assert sorted(e["payload"]["aprovador_id"] for e in eventos) == sorted(APROVADORES)
    assert {e["payload"]["origem"] for e in eventos} == {"bootstrap"}
    assert amb.verificacao()["integro"]


def test_nao_deve_duplicar_nada_quando_o_bootstrap_e_aplicado_de_novo(amb):
    novo = AprovadorEntrada(id="intruso", nome="Intruso", papel="oficial", serventia="x",
                            chave_publica=cripto.publica_b64(cripto.gerar_chave()))

    cadastrados = aplicar(amb.conn, amb.servico.ledger, [novo])

    assert cadastrados == 0
    assert len(_registros_de_aprovador(amb)) == len(APROVADORES)
    assert amb.conn.execute("SELECT 1 FROM aprovadores WHERE id = 'intruso'").fetchone() is None


def test_deve_ler_o_formato_do_arquivo_quando_o_json_segue_o_exemplo():
    texto = json.dumps({"aprovadores": [{"id": "rui", "nome": "Rui", "papel": "registrador_externo",
                                         "serventia": "externa", "chave_publica": "x"}]})

    aprovadores = ler(texto)

    assert [(a.id, a.papel) for a in aprovadores] == [("rui", "registrador_externo")]


def _dados(id_="eva", papel="substituto", serventia=SERVENTIA):
    return {"id": id_, "nome": id_.title(), "papel": papel, "serventia": serventia,
            "chave_publica": cripto.publica_b64(cripto.gerar_chave())}


def _endosso(amb, endossante, dados, chave=None, validade_min=60):
    env = cli.construir_endosso(dados, endossante, "ref04-gateway", validade_min, agora=amb.relogio())
    return cli.assinar_envelope(env, chave or amb.chaves[endossante])


def _cadastrar(amb, dados, endossos):
    return cli.cadastrar(amb.http, dados, endossos, amb.token("ana", "oficial"))


def _bloqueios_de_cadastro(amb):
    return [e["payload"]["motivo"] for e in amb.http.get("/ledger/exportacao").json()["eventos"]
            if e["tipo"] == "tentativa_bloqueada" and e["id_operacao"] is None]


def _existe(amb, id_):
    return amb.conn.execute("SELECT 1 FROM aprovadores WHERE id = %s", (id_,)).fetchone() is not None


def test_deve_cadastrar_quando_oficial_substituto_e_registrador_externo_endossam(amb):
    dados = _dados()

    r = _cadastrar(amb, dados, [_endosso(amb, u, dados) for u in ("ana", "bruno", "rui")])

    assert r.status_code == 201, r.text
    evento = _registros_de_aprovador(amb)[-1]["payload"]
    assert (evento["aprovador_id"], evento["origem"], len(evento["endossos"])) == ("eva", "endossos", 3)
    assert _existe(amb, "eva") and amb.verificacao()["integro"]


@pytest.mark.parametrize("endossantes, faltam", [
    (["ana"], "faltam: substituto, registrador_externo"),
    ([], "faltam: oficial, substituto, registrador_externo"),
    (["ana", "bruno"], "faltam: registrador_externo"),
])
def test_deve_bloquear_e_registrar_quando_os_endossos_sao_insuficientes(amb, endossantes, faltam):
    dados = _dados()

    r = _cadastrar(amb, dados, [_endosso(amb, u, dados) for u in endossantes])

    assert r.status_code == 409 and r.json() == {"bloqueado": "endossos_insuficientes", "detalhe": faltam}
    assert not _existe(amb, "eva")
    assert _bloqueios_de_cadastro(amb) == ["endossos_insuficientes"]


def test_deve_contar_uma_vez_quando_o_mesmo_endossante_aparece_duas_vezes(amb):
    dados = _dados()
    endossos = [_endosso(amb, "ana", dados), _endosso(amb, "ana", dados), _endosso(amb, "bruno", dados)]

    r = _cadastrar(amb, dados, endossos)

    assert r.json()["bloqueado"] == "endossos_insuficientes"


def test_deve_bloquear_como_replay_quando_endossos_ja_usados_sao_reapresentados(amb):
    eva = _dados()
    endossos = [_endosso(amb, u, eva) for u in ("ana", "bruno", "rui")]
    assert _cadastrar(amb, eva, endossos).status_code == 201

    r = _cadastrar(amb, _dados("fabio"), endossos)

    assert r.json()["bloqueado"] == "replay" and not _existe(amb, "fabio")


def test_deve_bloquear_quando_o_endosso_foi_assinado_para_outros_dados(amb):
    eva, fabio = _dados(), _dados("fabio")

    r = _cadastrar(amb, fabio, [_endosso(amb, u, eva) for u in ("ana", "bruno", "rui")])

    assert r.json()["bloqueado"] == "endosso_de_outro_cadastro"


def test_deve_bloquear_quando_o_endosso_expirou(amb):
    dados = _dados()
    endossos = [_endosso(amb, u, dados, validade_min=60) for u in ("ana", "bruno", "rui")]
    amb.relogio.avancar(hours=2)

    r = _cadastrar(amb, dados, endossos)

    assert r.json()["bloqueado"] == "endosso_expirado"


@pytest.mark.parametrize("endossante, chave_de, motivo", [
    ("davi", "davi", "serventia_nao_titular"),
    ("carla", "carla", "papel_inadequado"),
    ("ana", "bruno", "assinatura_invalida"),
])
def test_deve_bloquear_quando_um_endosso_e_invalido(amb, endossante, chave_de, motivo):
    dados = _dados()
    endossos = [_endosso(amb, endossante, dados, chave=amb.chaves[chave_de])]
    endossos += [_endosso(amb, u, dados) for u in ("bruno", "rui") if u != endossante]

    r = _cadastrar(amb, dados, endossos)

    assert r.json()["bloqueado"] == motivo and not _existe(amb, "eva")


def test_deve_bloquear_quando_o_cadastro_e_de_registrador_externo(amb):
    dados = _dados("rita", papel="registrador_externo", serventia="externa")

    r = _cadastrar(amb, dados, [_endosso(amb, u, dados) for u in ("ana", "bruno", "rui")])

    assert r.json()["bloqueado"] == "registrador_externo_somente_bootstrap" and not _existe(amb, "rita")


def test_deve_bloquear_quando_o_aprovador_ja_existe(amb):
    dados = _dados("ana", papel="oficial")

    r = _cadastrar(amb, dados, [_endosso(amb, u, dados) for u in ("ana", "bruno", "rui")])

    assert r.json()["bloqueado"] == "aprovador_existente"


def test_deve_gravar_endosso_verificavel_quando_o_comando_endossar_e_executado(amb, tmp_path, capsys):
    dados = _dados()
    (tmp_path / "eva.json").write_text(json.dumps(dados), encoding="utf-8")
    cripto.salvar_privada(amb.chaves["bruno"], tmp_path / "bruno.key")

    cli.main(["endossar", "--id", "bruno", "--chave", str(tmp_path / "bruno.key"),
              "--dados", str(tmp_path / "eva.json"), "--saida", str(tmp_path / "endosso.json")])

    endosso = json.loads((tmp_path / "endosso.json").read_text(encoding="utf-8"))
    assert endosso["envelope"]["hash_aprovador"] == hash_canonico(dados)
    assert cripto.verificar(cripto.publica_b64(amb.chaves["bruno"]), canonico(endosso["envelope"]),
                            endosso["assinatura"])
    assert "Cadastro de aprovador: eva" in capsys.readouterr().err


def test_deve_cadastrar_de_ponta_a_ponta_quando_os_endossos_vem_da_cli(amb):
    dados = _dados("gil", papel="oficial")
    endossos = [cli.assinar_envelope(cli.construir_endosso(dados, u, "ref04-gateway", agora=amb.relogio()),
                                     amb.chaves[u]) for u in ("ana", "bruno", "rui")]

    r = cli.cadastrar(amb.http, dados, endossos, amb.token("bruno", "substituto"))

    assert r.status_code == 201 and _existe(amb, "gil")
    assert _registros_de_aprovador(amb)[-1]["payload"]["submetido_por"] == "bruno"


def test_deve_recusar_endossar_quando_os_dados_estao_malformados():
    with pytest.raises(ValueError):
        cli.construir_endosso({"id": "x", "papel": "juiz"}, "ana", "ref04-gateway")
