"""Executores: onde a operação aprovada é efetivamente aplicada.

A camada de governança não conhece o destino. O ExecutorLocal escreve no registro
local, dentro da mesma transação que verifica o quórum e grava a evidência (é a
garantia mais forte contra TOCTOU). O ExecutorApiRef é a extensão para a API real:
como a escrita é remota, a reverificação acontece imediatamente antes da chamada e a
idempotency_key impede execução duplicada, mas não há atomicidade com o ledger.
"""
from typing import Protocol

import httpx

from . import registro


class Executor(Protocol):
    def estado_alvo(self, conn, matricula: str, bloquear: bool = False) -> dict | None: ...
    def aplicar(self, conn, conteudo: dict, chave_idempotencia: str) -> dict: ...


class ExecutorLocal:
    def estado_alvo(self, conn, matricula, bloquear=False):
        sql = "SELECT ato FROM registros WHERE matricula = %s" + (" FOR UPDATE" if bloquear else "")
        linha = conn.execute(sql, (matricula,)).fetchone()
        return linha["ato"] if linha else None

    def aplicar(self, conn, conteudo, chave_idempotencia):
        atual = self.estado_alvo(conn, conteudo["matricula"], bloquear=True)
        novo = registro.aplicar(atual, conteudo)
        from psycopg.types.json import Jsonb
        conn.execute("UPDATE registros SET ato = %s, versao = versao + 1 WHERE matricula = %s",
                     (Jsonb(novo), conteudo["matricula"]))
        return novo


class ExecutorApiRef:
    """Extensão (não usada por padrão): aplica a operação via POST /atos/{matricula}/averbacoes."""

    def __init__(self, url_base: str, token: str, cliente: httpx.Client | None = None):
        self.c = cliente or httpx.Client(base_url=url_base, timeout=30,
                                         headers={"Authorization": f"Bearer {token}"})

    def estado_alvo(self, conn, matricula, bloquear=False):
        r = self.c.get(f"/atos/{matricula}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def aplicar(self, conn, conteudo, chave_idempotencia):
        if conteudo["tipo_operacao"] == "retificacao":
            corpo = {"tipo": "retificacao", "alteracoes": conteudo["alteracoes"],
                     "titulo": f"Retificação aprovada por quórum (operação {conteudo['id_operacao']})",
                     "comentario": conteudo["justificativa"], "idempotency_key": chave_idempotencia}
        else:
            corpo = {"tipo": "cancelamento", "conteudo": conteudo["justificativa"],
                     "idempotency_key": chave_idempotencia}
        r = self.c.post(f"/atos/{conteudo['matricula']}/averbacoes", json=corpo)
        r.raise_for_status()
        return self.estado_alvo(conn, conteudo["matricula"])
