"""Primeiras métricas da EP3 (RNF02 e RF06).

1. Sobrecarga por nível: latência da criação à execução (aprovações assinadas pela CLI), eventos e
   bytes canônicos no ledger por operação, para os níveis 1, 2 e 3. Inclui a emissão do checkpoint
   ao fim de cada operação. Medida em processo, sem rede (limitação declarada).
2. Custo da verificação: ledgers sintéticos encadeados e assinados de 100, 1.000 e 10.000 eventos;
   tempo da verificação completa (cadeia, assinaturas e checkpoint), da raiz de Merkle e de uma
   prova de inclusão, e tamanho da prova.

    python scripts/metricas.py            # grava evidencias/metricas_ep3.{json,md}
"""
import argparse
import json
import os
import statistics
import sys
import tempfile
import time
import warnings
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
warnings.filterwarnings("ignore")

import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ref04 import checkpoints, cripto, db, merkle  # noqa: E402
from ref04.api import criar_app, emitir_token  # noqa: E402
from ref04.bootstrap import aplicar as bootstrap  # noqa: E402
from ref04.canonico import canonico, hash_canonico  # noqa: E402
from ref04.carga import carregar  # noqa: E402
from ref04.cli import decidir  # noqa: E402
from ref04.executores import ExecutorLocal  # noqa: E402
from ref04.fontes import FonteSnapshot  # noqa: E402
from ref04.ledger import GENESE, corpo_do_evento  # noqa: E402
from ref04.modelos import AprovadorEntrada  # noqa: E402
from ref04.servico import Servico  # noqa: E402
from ref04.tempo import agora_utc, iso  # noqa: E402
from ref04.verificador import verificar_cadeia  # noqa: E402

DSN_ADMIN = os.environ.get("REF04_DSN_ADMIN_METRICAS", "postgresql://postgres:postgres@localhost/ref04_metricas")
DSN = os.environ.get("REF04_DSN_METRICAS", "postgresql://ref04_app:ref04@localhost/ref04_metricas")
SEGREDO = "segredo-metricas"
NASC = "11111101552026100001200000000011"
SERVENTIA = "6ebd7bfa-0bbf-43a8-831e-7d8eb37915e1"
CENARIOS = {  # nível: (alteração, aprovadores)
    1: ("registrado.naturalidade", ["ana"]),
    2: ("registrado.nome", ["ana", "bruno"]),
    3: ("genitor[b1000000-0000-4000-8000-000000000002].nome", ["ana", "bruno", "rui"]),
}


def percentis(amostras_ms: list[float]) -> dict:
    ordenadas = sorted(amostras_ms)
    p95 = ordenadas[min(len(ordenadas) - 1, round(0.95 * (len(ordenadas) - 1)))]
    return {"p50_ms": round(statistics.median(ordenadas), 2), "p95_ms": round(p95, 2),
            "media_ms": round(statistics.fmean(ordenadas), 2)}


def _garantir_banco():
    nome = DSN_ADMIN.rsplit("/", 1)[1]
    with psycopg.connect(DSN_ADMIN.rsplit("/", 1)[0] + "/postgres", autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nome,)).fetchone():
            c.execute(f'CREATE DATABASE "{nome}"')


def medir_sobrecarga(repeticoes: int) -> dict:
    _garantir_banco()
    db.aplicar_esquema(DSN_ADMIN, recriar=True)
    conn = db.conectar(DSN)
    carregar(conn, FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json"))
    chaves = {u: cripto.gerar_chave() for u in ("ana", "bruno", "rui")}
    papeis = {"ana": ("oficial", SERVENTIA), "bruno": ("substituto", SERVENTIA), "rui": ("registrador_externo", "externa")}
    with tempfile.TemporaryDirectory() as dir_cps:
        servico = Servico(conn, cripto.gerar_chave(), ExecutorLocal(), chave_hmac=os.urandom(32),
                          repositorio_checkpoints=checkpoints.Repositorio(dir_cps))
        bootstrap(conn, servico.ledger, [AprovadorEntrada(id=u, nome=u, papel=p, serventia=s,
                                                          chave_publica=cripto.publica_b64(chaves[u]))
                                         for u, (p, s) in papeis.items()])
        http = TestClient(criar_app(servico, SEGREDO))
        carla = {"Authorization": f"Bearer {emitir_token('carla', 'escrevente', SEGREDO, SERVENTIA)}"}
        ana = {"Authorization": f"Bearer {emitir_token('ana', 'oficial', SEGREDO, SERVENTIA)}"}
        resultado = {}
        for nivel, (campo, aprovadores) in CENARIOS.items():
            tempos, eventos, bytes_ = [], [], []
            for i in range(repeticoes):
                t0 = time.perf_counter()
                op = http.post("/operacoes", headers=carla, json={
                    "tipo_operacao": "retificacao", "matricula": NASC, "finalidade": "corrigir",
                    "justificativa": "documento de origem", "alteracoes": [{"campo": campo, "valor_novo": f"v{nivel}-{i}"}]}
                ).json()["id_operacao"]
                for u in aprovadores:
                    decidir(http, op, u, chaves[u], headers=ana).raise_for_status()
                http.post(f"/operacoes/{op}/execucao", headers=carla).raise_for_status()
                tempos.append((time.perf_counter() - t0) * 1000)
                da_operacao = servico.ledger.eventos(conn, op)
                eventos.append(len(da_operacao))
                bytes_.append(sum(len(canonico(dict(e))) for e in da_operacao))
            resultado[str(nivel)] = {"operacoes": repeticoes, "aprovacoes": len(aprovadores), **percentis(tempos),
                                     "eventos_por_operacao": statistics.median(eventos),
                                     "bytes_por_operacao": round(statistics.fmean(bytes_))}
        resultado["eventos_no_ledger_ao_final"] = len(servico.exportar_ledger())
    conn.close()
    return resultado


def ledger_sintetico(n: int, chave) -> list[dict]:
    eventos, anterior, agora = [], GENESE, iso(agora_utc())
    for seq in range(1, n + 1):
        ev = {"seq": seq, "id_operacao": None, "tipo": "tentativa_bloqueada",
              "payload": {"motivo": "sintetico", "ator": "metricas"}, "registrado_em": agora, "hash_anterior": anterior}
        ev["hash_evento"] = hash_canonico(corpo_do_evento(ev))
        ev["assinatura_servico"] = cripto.assinar(chave, ev["hash_evento"].encode())
        eventos.append(ev)
        anterior = ev["hash_evento"]
    return eventos


def medir_verificacao(tamanhos: list[int]) -> dict:
    chave = cripto.gerar_chave()
    publica = cripto.publica_b64(chave)
    resultado = {}
    for n in tamanhos:
        eventos = ledger_sintetico(n, chave)
        cp = checkpoints.emitir(eventos, chave, agora_utc())
        t0 = time.perf_counter()
        rel = verificar_cadeia(eventos, publica, [cp])
        t_verificacao = time.perf_counter() - t0
        folhas = [merkle.folha(e["hash_evento"]) for e in eventos]
        t0 = time.perf_counter()
        merkle.raiz(folhas)
        t_raiz = time.perf_counter() - t0
        prova = checkpoints.prova(eventos, n // 2 + 1, n)
        caminho = [bytes.fromhex(h) for h in prova["caminho"]]
        raiz = bytes.fromhex(cp["raiz"])
        t0 = time.perf_counter()
        for _ in range(100):
            merkle.verificar_inclusao(merkle.folha(prova["hash_evento"]), n // 2, n, caminho, raiz)
        t_prova = (time.perf_counter() - t0) / 100
        resultado[str(n)] = {"integro": rel.integro, "verificacao_completa_ms": round(t_verificacao * 1000, 1),
                             "raiz_merkle_ms": round(t_raiz * 1000, 2), "prova_hashes": len(caminho),
                             "prova_bytes": len(caminho) * 32, "verificacao_prova_ms": round(t_prova * 1000, 4)}
    return resultado


def relatorio_md(r: dict) -> str:
    linhas = ["# Métricas da EP3", "", f"Medido em {r['medido_em']}, em processo (sem rede), "
              f"{r['repeticoes']} operações por nível.", "", "## Sobrecarga por nível (RNF02)", "",
              "| Nível | Aprovações | p50 (ms) | p95 (ms) | Eventos por operação | Bytes por operação |",
              "|---|---|---|---|---|---|"]
    for nivel in ("1", "2", "3"):
        s = r["sobrecarga"][nivel]
        linhas.append(f"| {nivel} | {s['aprovacoes']} | {s['p50_ms']} | {s['p95_ms']} | "
                      f"{s['eventos_por_operacao']} | {s['bytes_por_operacao']} |")
    linhas += ["", f"Inclui a emissão do checkpoint ao fim de cada operação; o ledger terminou com "
               f"{r['sobrecarga']['eventos_no_ledger_ao_final']} eventos.", "",
               "## Custo da verificação (RF06)", "",
               "| Eventos | Verificação completa (ms) | Raiz de Merkle (ms) | Prova (hashes) | Prova (bytes) | "
               "Verificar prova (ms) |", "|---|---|---|---|---|---|"]
    for n, v in r["verificacao"].items():
        linhas.append(f"| {int(n):,} | {v['verificacao_completa_ms']} | {v['raiz_merkle_ms']} | {v['prova_hashes']} | "
                      f"{v['prova_bytes']} | {v['verificacao_prova_ms']} |".replace(",", "."))
    return "\n".join(linhas) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mede sobrecarga por nível e custo da verificação.")
    ap.add_argument("--repeticoes", type=int, default=30)
    ap.add_argument("--tamanhos", type=int, nargs="+", default=[100, 1000, 10000])
    ap.add_argument("--evidencias", default=str(RAIZ / "evidencias"))
    a = ap.parse_args(argv)
    r = {"medido_em": iso(agora_utc()), "repeticoes": a.repeticoes,
         "sobrecarga": medir_sobrecarga(a.repeticoes), "verificacao": medir_verificacao(a.tamanhos)}
    saida = Path(a.evidencias)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "metricas_ep3.json").write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
    (saida / "metricas_ep3.md").write_text(relatorio_md(r), encoding="utf-8")
    sys.stdout.write(relatorio_md(r))


if __name__ == "__main__":
    main()
