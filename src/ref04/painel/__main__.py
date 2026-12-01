"""python -m ref04.painel [--host 127.0.0.1] [--porta 8080]

Sobe o painel sobre um banco próprio (ref04_painel), recriado a cada início e a cada "Reiniciar".
Requer o Postgres do Compose no ar (docker compose up -d db).
"""
import argparse
import logging
import warnings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ref04-painel", description="Painel web da PoC REF-04.")
    ap.add_argument("--host", default="127.0.0.1", help="interface de rede (padrão: só esta máquina)")
    ap.add_argument("--porta", type=int, default=8080)
    a = ap.parse_args(argv)
    warnings.filterwarnings("ignore")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    import psycopg
    import uvicorn

    from .app import criar_painel

    try:
        app = criar_painel()
    except psycopg.OperationalError as ex:
        raise SystemExit(f"não foi possível conectar ao Postgres: {ex}\nSuba o banco com: docker compose up -d db")
    print(f"Painel REF-04 em http://{a.host}:{a.porta}")
    uvicorn.run(app, host=a.host, port=a.porta, log_level="warning")


if __name__ == "__main__":
    main()
