"""Executor da API do REF (extensão): confere o formato da chamada com um transporte simulado."""
import httpx

from ref04.executores import ExecutorApiRef


def test_retificacao_vira_averbacao_estruturada_com_idempotencia():
    chamadas = []

    def responder(req: httpx.Request):
        chamadas.append(req)
        if req.method == "GET":
            return httpx.Response(200, json={"matricula": "M1", "status": "retificado"})
        return httpx.Response(200, json={"tipo": "retificacao"})

    cliente = httpx.Client(base_url="http://ref", transport=httpx.MockTransport(responder))
    ex = ExecutorApiRef("http://ref", "token", cliente=cliente)
    conteudo = {"id_operacao": "op-1", "tipo_operacao": "retificacao", "matricula": "M1",
                "alteracoes": [{"campo": "registrado.nome", "valor_novo": "Novo"}], "justificativa": "j"}
    ex.aplicar(None, conteudo, chave_idempotencia="op-1")
    post = next(c for c in chamadas if c.method == "POST")
    assert post.url.path == "/atos/M1/averbacoes"
    corpo = httpx.Response(200, content=post.content).json()
    assert corpo["tipo"] == "retificacao" and corpo["idempotency_key"] == "op-1"
    assert corpo["alteracoes"] == conteudo["alteracoes"] and corpo["titulo"] and corpo["comentario"]
