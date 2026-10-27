"""Gerador de solicitações sintéticas, reproduzível por seed, sobre os atos do snapshot.

O piso vem da política (`politica.classificar`), só com atributos verificados. O rótulo de risco
vem de uma função latente diferente do piso, que também considera sinais de contexto, com ruído
controlado, e nunca fica abaixo do piso. Sem essa separação o classificador não teria o que
acrescentar (decisão de desenho 1 do projeto).

Função latente:
    escore = nivel_piso
             + 0,9 · fora_expediente
             + 0,5 · log(1 + volume_24h)
             + 0,6 · rejeicoes_30d
             + 0,7 · min(conflitos, 3)
             + 0,8 · (fora_expediente e volume_24h ≥ 5)
             + ruído N(0; 0,35)
    nivel_rotulo = max(nivel_piso, faixa(escore)),   faixa: < LIMIAR_2 → 1; < LIMIAR_3 → 2; senão 3

    python -m ref04.ia.gerador --seed 42 --n 5000 --saida dados/solicitacoes_42.jsonl
"""
import argparse
import json
import math
import random
from pathlib import Path

from .. import politica
from ..fontes import FonteSnapshot
from .atributos import fora_do_expediente

PESO_FORA_EXPEDIENTE = 0.9
PESO_VOLUME = 0.5
PESO_REJEICOES = 0.6
PESO_CONFLITOS = 0.7
PESO_INTERACAO = 0.8
VOLUME_ANOMALO = 5
DESVIO_RUIDO = 0.35
LIMIAR_2, LIMIAR_3 = 2.2, 3.4

PROPORCAO_CANCELAMENTO = 0.1
PARTICOES = (("treino", 0.6), ("validacao", 0.8), ("holdout", 1.0))   # limites acumulados
SNAPSHOT_PADRAO = Path(__file__).resolve().parents[3] / "dados" / "snapshot_exemplo.json"


def campos_do_ato(ato: dict) -> list[str]:
    """Caminhos retificáveis do ato, no formato aceito pelo registro (ver registro.py)."""
    campos = []
    for p in ato.get("participantes", []):
        prefixo = "registrado" if p.get("papel") == "registrando" else f"{p['papel']}[{p['id_pessoa']}]"
        campos += [f"{prefixo}.{k}" for k in p.get("dados_declarados", {})]
    for bloco, valor in ato.items():
        if isinstance(valor, dict):
            campos += [f"{bloco}.{k}" for k in valor]
    return campos


def faixa(escore: float) -> int:
    return 1 if escore < LIMIAR_2 else 2 if escore < LIMIAR_3 else 3


def escore_latente(nivel_piso: int, hora: int, volume: int, rejeicoes: int, conflitos: int, ruido: float) -> float:
    fora = fora_do_expediente(hora)
    return (nivel_piso + PESO_FORA_EXPEDIENTE * fora + PESO_VOLUME * math.log1p(volume)
            + PESO_REJEICOES * rejeicoes + PESO_CONFLITOS * min(conflitos, 3)
            + PESO_INTERACAO * (fora and volume >= VOLUME_ANOMALO) + ruido)


def _hora(rng: random.Random) -> int:
    if rng.random() < 0.82:
        return rng.randrange(8, 18)
    return rng.choice([h for h in range(24) if fora_do_expediente(h)])


def _volume(rng: random.Random) -> int:
    if rng.random() < 0.08:   # rajada anômala de pedidos do mesmo solicitante
        return rng.randrange(VOLUME_ANOMALO, 21)
    return min(int(rng.expovariate(1 / 1.5)), VOLUME_ANOMALO - 1)


def gerar(seed: int, n: int, atos: list[dict]) -> list[dict]:
    rng = random.Random(seed)
    solicitacoes = []
    for i in range(n):
        ato = rng.choice(atos)
        if rng.random() < PROPORCAO_CANCELAMENTO:
            tipo, campos = "cancelamento", []
        else:
            disponiveis = campos_do_ato(ato)
            tipo, campos = "retificacao", sorted(rng.sample(disponiveis, k=min(rng.choice([1, 1, 1, 2, 3]),
                                                                                  len(disponiveis))))
        piso = politica.classificar({"tipo_operacao": tipo,
                                     "alteracoes": [{"campo": c, "valor_novo": "x"} for c in campos]})
        hora, volume = _hora(rng), _volume(rng)
        rejeicoes = rng.choices([0, 1, 2, 3], weights=[75, 15, 7, 3])[0]
        conflitos = rng.choices([0, 1, 2, 3, 4], weights=[80, 10, 5, 3, 2])[0]
        papel = rng.choices(["escrevente", "substituto", "oficial"], weights=[70, 20, 10])[0]
        escore = escore_latente(piso["nivel_piso"], hora, volume, rejeicoes, conflitos, rng.gauss(0, DESVIO_RUIDO))
        sorteio = rng.random()
        solicitacoes.append({
            "id": f"s{seed}-{i:06d}", "matricula": ato["matricula"], "tipo_operacao": tipo, "campos": campos,
            "codigo_operacao": piso["codigo_operacao"], "nivel_piso": piso["nivel_piso"],
            "papel_solicitante": papel, "hora": hora, "volume_24h": volume, "rejeicoes_30d": rejeicoes,
            "conflitos": conflitos, "escore_latente": round(escore, 4),
            "nivel_rotulo": max(piso["nivel_piso"], faixa(escore)),
            "particao": next(nome for nome, limite in PARTICOES if sorteio < limite)})
    return solicitacoes


def gravar(solicitacoes: list[dict], caminho) -> None:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        for s in solicitacoes:
            f.write(json.dumps(s, sort_keys=True, ensure_ascii=False) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gera solicitações sintéticas rotuladas, reproduzíveis por seed.")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--snapshot", default=str(SNAPSHOT_PADRAO))
    ap.add_argument("--saida", required=True)
    a = ap.parse_args(argv)
    fonte = FonteSnapshot(a.snapshot)
    solicitacoes = gerar(a.seed, a.n, [fonte.ato(m) for m in fonte.matriculas()])
    gravar(solicitacoes, a.saida)
    elevadas = sum(s["nivel_rotulo"] > s["nivel_piso"] for s in solicitacoes)
    print(f"{len(solicitacoes)} solicitações em {a.saida}; rótulo acima do piso em {elevadas / len(solicitacoes):.1%}")


if __name__ == "__main__":
    main()
