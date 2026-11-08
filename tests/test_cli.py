"""CLI do aprovador com token (AC-16)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from ref04 import cli, cripto
from ref04.tempo import agora_utc


@pytest.fixture
def amb_real(amb, monkeypatch, tmp_path):
    """Relógio na hora real (a CLI assina com a hora atual), cliente HTTP apontando para o app de teste
    e chaves dos aprovadores em arquivo, como na máquina de cada um."""
    amb.relogio.t = agora_utc()
    monkeypatch.setattr(cli, "_cliente", lambda url, token: TestClient(
        amb.app, headers={"Authorization": f"Bearer {token}"} if token else {}))
    for uid in ("ana", "bruno", "rui"):
        cripto.salvar_privada(amb.chaves[uid], tmp_path / f"{uid}.key")
    amb.dir = tmp_path
    return amb


def _token(amb, usuario, papel):
    return amb.token(usuario, papel)["Authorization"].removeprefix("Bearer ")


def test_deve_ler_a_operacao_quando_decidir_recebe_o_token(amb):
    id_op = amb.criar()["id_operacao"]

    r = cli.decidir(amb.anonimo, id_op, "ana", amb.chaves["ana"], agora=amb.relogio(),
                    headers=amb.token("ana", "oficial"))

    assert r.json()["estado"] == "aprovada"


def test_deve_falhar_com_401_quando_decidir_nao_recebe_token(amb):
    id_op = amb.criar()["id_operacao"]

    with pytest.raises(httpx.HTTPStatusError) as erro:
        cli.decidir(amb.anonimo, id_op, "ana", amb.chaves["ana"], agora=amb.relogio())

    assert erro.value.response.status_code == 401


def test_deve_conferir_os_hashes_quando_revisar_e_executado_com_token(amb_real, capsys):
    id_op = amb_real.criar()["id_operacao"]

    cli.main(["--token", _token(amb_real, "bruno", "substituto"), "revisar", id_op])

    assert "Hashes conferidos localmente: OK" in capsys.readouterr().out


@pytest.mark.parametrize("solicitante, papel, campo, mostra", [
    ("ana", "oficial", "registrado.nome", True),               # única oficial, nível 2: exceção
    ("carla", "escrevente", "registrado.naturalidade", False),
])
def test_deve_mostrar_a_excecao_quando_revisar_uma_operacao_que_a_tem(amb_real, capsys, solicitante, papel, campo,
                                                                     mostra):
    id_op = amb_real.criar(solicitante=solicitante, papel=papel,
                           alteracoes=[{"campo": campo, "valor_novo": "Helena Silva"}])["id_operacao"]

    cli.main(["--token", _token(amb_real, "bruno", "substituto"), "revisar", id_op])

    assert ("Exceção: o próprio solicitante ocupa a vaga de oficial" in capsys.readouterr().out) is mostra


def test_deve_mostrar_erro_limpo_quando_revisar_e_executado_sem_token(amb_real, capsys):
    id_op = amb_real.criar()["id_operacao"]

    with pytest.raises(SystemExit) as saida:
        cli.main(["revisar", id_op])

    assert saida.value.code == 1 and "ERRO HTTP 401" in capsys.readouterr().err


def test_deve_aprovar_quando_o_token_vem_da_variavel_de_ambiente(amb_real, monkeypatch, capsys):
    id_op = amb_real.criar()["id_operacao"]
    monkeypatch.setenv("REF04_TOKEN", _token(amb_real, "ana", "oficial"))

    with pytest.raises(SystemExit) as saida:
        cli.main(["aprovar", id_op, "--id", "ana", "--chave", str(amb_real.dir / "ana.key")])

    assert saida.value.code == 0 and json.loads(capsys.readouterr().out)["estado"] == "aprovada"


def test_deve_cadastrar_aprovador_quando_endossos_e_token_vem_da_cli(amb_real, capsys):
    dados = {"id": "eva", "nome": "Eva", "papel": "substituto", "serventia": amb_real.criar()["alvo"]["id_serventia"],
             "chave_publica": cripto.publica_b64(cripto.gerar_chave())}
    (amb_real.dir / "eva.json").write_text(json.dumps(dados), encoding="utf-8")
    for uid in ("ana", "bruno", "rui"):
        cli.main(["endossar", "--id", uid, "--chave", str(amb_real.dir / f"{uid}.key"),
                  "--dados", str(amb_real.dir / "eva.json"), "--saida", str(amb_real.dir / f"endosso_{uid}.json")])

    with pytest.raises(SystemExit) as saida:
        cli.main(["--token", _token(amb_real, "ana", "oficial"), "cadastrar-aprovador",
                  "--dados", str(amb_real.dir / "eva.json"),
                  "--endossos", *[str(amb_real.dir / f"endosso_{u}.json") for u in ("ana", "bruno", "rui")]])

    assert saida.value.code == 0 and json.loads(capsys.readouterr().out) == {"registrado": "eva"}
