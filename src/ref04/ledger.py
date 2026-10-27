"""Ledger de evidências: cada evento carrega o hash do anterior e é assinado pelo serviço."""
from psycopg.types.json import Jsonb

from .canonico import hash_canonico
from .cripto import assinar
from .tempo import agora_utc, iso

GENESE = "0" * 64
TRAVA_LEDGER = 4004  # chave do advisory lock que serializa os appends


def corpo_do_evento(ev: dict) -> dict:
    """Campos cobertos pelo hash do evento."""
    return {"seq": ev["seq"], "id_operacao": ev["id_operacao"], "tipo": ev["tipo"],
            "payload": ev["payload"], "registrado_em": ev["registrado_em"],
            "hash_anterior": ev["hash_anterior"]}


class Ledger:
    def __init__(self, chave_servico, relogio=agora_utc):
        self.chave = chave_servico
        self.relogio = relogio

    def anexar(self, conn, tipo: str, id_operacao: str | None, payload: dict) -> dict:
        """Deve ser chamado dentro da transação do chamador."""
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (TRAVA_LEDGER,))
        ultimo = conn.execute("SELECT seq, hash_evento FROM eventos ORDER BY seq DESC LIMIT 1").fetchone()
        ev = {"seq": (ultimo["seq"] + 1) if ultimo else 1,
              "id_operacao": id_operacao, "tipo": tipo, "payload": payload,
              "registrado_em": iso(self.relogio()),
              "hash_anterior": ultimo["hash_evento"] if ultimo else GENESE}
        ev["hash_evento"] = hash_canonico(corpo_do_evento(ev))
        ev["assinatura_servico"] = assinar(self.chave, ev["hash_evento"].encode())
        conn.execute(
            "INSERT INTO eventos (seq, id_operacao, tipo, payload, registrado_em, hash_anterior,"
            " hash_evento, assinatura_servico) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (ev["seq"], id_operacao, tipo, Jsonb(payload), ev["registrado_em"], ev["hash_anterior"],
             ev["hash_evento"], ev["assinatura_servico"]))
        return ev

    @staticmethod
    def eventos(conn, id_operacao: str | None = None) -> list[dict]:
        sql = ("SELECT seq, id_operacao::text AS id_operacao, tipo, payload, registrado_em,"
               " hash_anterior, hash_evento, assinatura_servico FROM eventos")
        if id_operacao:
            return conn.execute(sql + " WHERE id_operacao = %s ORDER BY seq", (id_operacao,)).fetchall()
        return conn.execute(sql + " ORDER BY seq").fetchall()

    @staticmethod
    def nonce_usado(conn, nonce: str) -> bool:
        """Procura o nonce em aprovações e recusas e nos endossos de cadastro."""
        endosso = Jsonb([{"envelope": {"nonce": nonce}}])
        return conn.execute("SELECT 1 FROM eventos WHERE payload -> 'envelope' ->> 'nonce' = %s"
                            " OR payload -> 'endossos' @> %s", (nonce, endosso)).fetchone() is not None
