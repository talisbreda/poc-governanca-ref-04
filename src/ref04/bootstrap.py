"""Bootstrap dos aprovadores iniciais, feito na implantação.

Depois do bootstrap, novos aprovadores só entram por cadastro governado (endossos).
Registradores externos e novas serventias entram apenas por aqui.

    python -m ref04.bootstrap arquivo.json      # ou "-" para ler da entrada padrão

Formato: {"aprovadores": [{"id", "nome", "papel", "serventia", "chave_publica"}, ...]}
"""
import argparse
import json
import os
import sys

from . import cripto, db
from .ledger import TRAVA_LEDGER, Ledger
from .modelos import AprovadorEntrada


def ler(texto: str) -> list[AprovadorEntrada]:
    return [AprovadorEntrada(**a) for a in json.loads(texto)["aprovadores"]]


def aplicar(conn, ledger: Ledger, aprovadores: list[AprovadorEntrada]) -> int:
    """Cadastra os aprovadores se a tabela estiver vazia. Devolve quantos foram cadastrados."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (TRAVA_LEDGER,))
        if conn.execute("SELECT 1 FROM aprovadores LIMIT 1").fetchone():
            return 0
        for a in aprovadores:
            conn.execute(
                "INSERT INTO aprovadores (id, nome, papel, serventia, chave_publica) VALUES (%s,%s,%s,%s,%s)",
                (a.id, a.nome, a.papel, a.serventia, a.chave_publica))
            ledger.anexar(conn, "aprovador_registrado", None,
                          {"aprovador_id": a.id, "papel": a.papel, "serventia": a.serventia,
                           "chave_publica": a.chave_publica, "origem": "bootstrap"})
    return len(aprovadores)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cadastra os aprovadores iniciais (uma única vez).")
    ap.add_argument("arquivo", help='arquivo JSON, ou "-" para a entrada padrão')
    a = ap.parse_args(argv)
    texto = sys.stdin.read() if a.arquivo == "-" else open(a.arquivo, encoding="utf-8").read()
    chave = cripto.carregar_ou_criar(os.environ.get("REF04_CHAVE_SERVICO", "chaves/servico.key"))
    n = aplicar(db.conectar(os.environ["REF04_DSN"]), Ledger(chave), ler(texto))
    print(f"{n} aprovadores cadastrados" if n else "bootstrap já aplicado: nada a fazer")


if __name__ == "__main__":
    main()
