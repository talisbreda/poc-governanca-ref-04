"""Aplica papéis e esquema (idempotente). Uso: python -m ref04.migracao [--recriar]"""
import os
import sys

from . import db

if __name__ == "__main__":
    db.aplicar_esquema(os.environ["REF04_DSN_ADMIN"], recriar="--recriar" in sys.argv)
    print("esquema aplicado")
