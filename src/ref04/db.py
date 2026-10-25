import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

SQL = Path(os.environ.get("REF04_SQL_DIR", Path(__file__).resolve().parents[2] / "sql"))


def conectar(dsn: str) -> psycopg.Connection:
    return psycopg.connect(dsn, row_factory=dict_row, autocommit=True)


def aplicar_esquema(dsn_admin: str, recriar: bool = False) -> None:
    """Cria papéis e tabelas. Com recriar=True, apaga tudo antes (uso em testes e demo)."""
    with psycopg.connect(dsn_admin, autocommit=True) as c:
        c.execute((SQL / "000_papeis.sql").read_text())
        if recriar:
            c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        c.execute((SQL / "001_esquema.sql").read_text())
