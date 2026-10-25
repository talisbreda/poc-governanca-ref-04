"""Verificador independente do ledger.

Não depende do serviço: recebe os eventos exportados (JSON Lines) e a chave pública
do serviço. Detecta edição, remoção, reordenação e reassinatura indevida de eventos,
e confere a assinatura de cada aprovador com a chave registrada no próprio ledger.
Limite conhecido nesta versão: remoção dos últimos eventos (truncamento) só será
detectada com os checkpoints assinados da raiz de Merkle (EP3).
"""
import argparse
import json
import sys
from dataclasses import dataclass, field

from .canonico import canonico, hash_canonico
from .cripto import verificar
from .ledger import GENESE, corpo_do_evento


@dataclass
class Relatorio:
    eventos: int = 0
    problemas: list[str] = field(default_factory=list)

    @property
    def integro(self) -> bool:
        return not self.problemas


def verificar_cadeia(eventos: list[dict], chave_servico_b64: str) -> Relatorio:
    rel = Relatorio(eventos=len(eventos))
    esperado, anterior, chaves = 1, GENESE, {}
    for ev in sorted(eventos, key=lambda e: e["seq"]):
        s = ev["seq"]
        if s != esperado:
            rel.problemas.append(f"lacuna: esperado seq {esperado}, encontrado seq {s}")
        if ev["hash_anterior"] != anterior:
            rel.problemas.append(f"encadeamento quebrado em seq {s}")
        if hash_canonico(corpo_do_evento(ev)) != ev["hash_evento"]:
            rel.problemas.append(f"conteúdo de seq {s} não confere com o hash registrado")
        if not verificar(chave_servico_b64, ev["hash_evento"].encode(), ev["assinatura_servico"]):
            rel.problemas.append(f"assinatura do serviço inválida em seq {s}")
        p = ev["payload"]
        if ev["tipo"] == "aprovador_registrado":
            chaves[p["aprovador_id"]] = p["chave_publica"]
        elif ev["tipo"] in ("aprovacao_registrada", "recusa_registrada"):
            chave = chaves.get(p["envelope"]["aprovador_id"])
            if not chave or not verificar(chave, canonico(p["envelope"]), p["assinatura"]):
                rel.problemas.append(f"assinatura do aprovador inválida em seq {s}")
        esperado, anterior = s + 1, ev["hash_evento"]
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description="Verifica um ledger exportado (JSON Lines).")
    ap.add_argument("arquivo")
    ap.add_argument("--chave-servico", required=True, help="chave pública do serviço (base64)")
    a = ap.parse_args(argv)
    with open(a.arquivo, encoding="utf-8") as f:
        eventos = [json.loads(linha) for linha in f if linha.strip()]
    rel = verificar_cadeia(eventos, a.chave_servico)
    print(f"{rel.eventos} eventos verificados: {'ÍNTEGRO' if rel.integro else 'PROBLEMAS ENCONTRADOS'}")
    for p in rel.problemas:
        print(" -", p)
    sys.exit(0 if rel.integro else 1)


if __name__ == "__main__":
    main()
