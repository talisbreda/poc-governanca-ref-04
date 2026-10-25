"""Carrega atos de uma fonte (snapshot ou API do REF) no registro local."""
import argparse
import os

from psycopg.types.json import Jsonb

from . import db
from .fontes import FonteApiRef, FonteSnapshot


def carregar(conn, fonte) -> int:
    n = 0
    with conn.transaction():
        for m in fonte.matriculas():
            conn.execute("INSERT INTO registros (matricula, ato) VALUES (%s,%s) ON CONFLICT (matricula) DO NOTHING",
                         (m, Jsonb(fonte.ato(m))))
            n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="Carrega atos no registro local.")
    ap.add_argument("--snapshot", help="arquivo JSON de snapshot (padrão: dados/snapshot_exemplo.json)")
    ap.add_argument("--api", action="store_true", help="ler direto da API do REF (REF_API_URL, REF_API_TOKEN)")
    a = ap.parse_args(argv)
    fonte = (FonteApiRef(os.environ["REF_API_URL"], os.environ["REF_API_TOKEN"]) if a.api
             else FonteSnapshot(a.snapshot or "dados/snapshot_exemplo.json"))
    print(f"{carregar(db.conectar(os.environ['REF04_DSN']), fonte)} atos carregados")


if __name__ == "__main__":
    main()
