"""Papel registrador externo e serventia no token (D2)."""
import jwt
import pytest

from ref04.api import emitir_token, usuario_do_token
from ref04.modelos import AprovadorEntrada

SEGREDO = "segredo-de-teste"


def test_deve_incluir_a_serventia_quando_o_token_e_emitido_com_serventia():
    token = emitir_token("carla", "escrevente", SEGREDO, serventia="serventia-a")

    usuario = usuario_do_token(token, SEGREDO)

    assert usuario == {"id": "carla", "papel": "escrevente", "serventia": "serventia-a"}


def test_deve_omitir_a_serventia_quando_o_token_e_do_registrador_externo():
    token = emitir_token("rui", "registrador_externo", SEGREDO)

    usuario = usuario_do_token(token, SEGREDO)

    assert "serventia" not in jwt.decode(token, SEGREDO, algorithms=["HS256"])
    assert usuario == {"id": "rui", "papel": "registrador_externo", "serventia": None}


def test_deve_rejeitar_o_token_quando_a_assinatura_nao_confere():
    token = emitir_token("carla", "escrevente", "outro-segredo", serventia="serventia-a")

    with pytest.raises(jwt.PyJWTError):
        usuario_do_token(token, SEGREDO)


def test_deve_aceitar_o_papel_registrador_externo_quando_o_aprovador_e_cadastrado():
    entrada = AprovadorEntrada(id="rui", nome="Rui", papel="registrador_externo", serventia="externa",
                               chave_publica="x")

    assert entrada.papel == "registrador_externo"


def test_deve_rejeitar_papel_desconhecido_quando_o_aprovador_e_cadastrado():
    with pytest.raises(ValueError):
        AprovadorEntrada(id="z", nome="Z", papel="juiz", serventia="s", chave_publica="x")
