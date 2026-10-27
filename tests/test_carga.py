"""Carga de atos e conflitos por pessoa (D7)."""
import httpx
import pytest

from ref04.fontes import FonteApiRef


def test_deve_carregar_os_conflitos_de_cada_participante_quando_o_snapshot_e_carregado(amb):
    linhas = amb.conn.execute("SELECT id_pessoa, quantidade FROM conflitos ORDER BY id_pessoa").fetchall()

    assert {l["id_pessoa"]: l["quantidade"] for l in linhas} == {
        "b1000000-0000-4000-8000-000000000001": 0, "b1000000-0000-4000-8000-000000000002": 2,
        "b2000000-0000-4000-8000-000000000001": 1, "b3000000-0000-4000-8000-000000000001": 0,
        "b3000000-0000-4000-8000-000000000002": 3}


@pytest.mark.parametrize("resposta, esperado", [
    ([{"id": 1}, {"id": 2}], 2),
    ({"conflitos": [{"id": 1}]}, 1),
    ({"outra_chave": []}, 0),
])
def test_deve_contar_os_conflitos_quando_a_api_responde_lista_ou_objeto(resposta, esperado):
    cliente = httpx.Client(base_url="http://ref",
                           transport=httpx.MockTransport(lambda req: httpx.Response(200, json=resposta)))

    quantidade = FonteApiRef("http://ref", "token", cliente=cliente).conflitos_de("pessoa-1")

    assert quantidade == esperado
