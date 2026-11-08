"""Verificador independente do ledger.

Não depende do serviço: recebe os eventos exportados (JSON Lines), a chave pública do serviço
e, opcionalmente, os checkpoints assinados guardados fora do banco. Detecta edição, remoção,
reordenação e reassinatura indevida de eventos, confere a assinatura de cada aprovador com a
chave registrada no próprio ledger, confere que o solicitante só decidiu nas operações em que
a exceção de quórum foi registrada na criação (e só na vaga dela) e, com os checkpoints, detecta
truncamento (remoção dos últimos eventos) e valida provas de inclusão. Eventos posteriores ao último checkpoint ficam
fora dessa garantia (janela declarada).

Com a cópia da testemunha, obtida fora do serviço, o truncamento é detectado mesmo que o arquivo de
checkpoints do servidor tenha sido apagado. As duas fontes são comparadas: um checkpoint que está na
testemunha e falta no servidor, ou que tem outra raiz, é problema; um que falta só na testemunha é
aviso, porque a testemunha pode ter ficado indisponível sem que o ledger tenha sido adulterado.
"""
import argparse
import json
import sys
from dataclasses import dataclass, field

from . import checkpoints as cps
from . import merkle
from .canonico import canonico, hash_canonico
from .cripto import verificar
from .ledger import GENESE, corpo_do_evento


@dataclass
class Relatorio:
    eventos: int = 0
    problemas: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def integro(self) -> bool:
        return not self.problemas


def unir_fontes(servidor: list[dict] | None, testemunha: list[dict] | None) -> list[dict]:
    """Checkpoints das duas fontes, sem repetir os idênticos."""
    unidos = list(servidor or [])
    for cp in testemunha or []:
        if cp not in unidos:
            unidos.append(cp)
    return unidos


def comparar_testemunha(servidor: list[dict], testemunha: list[dict]) -> tuple[list[str], list[str]]:
    """Compara as duas cópias pelos pares (tamanho, raiz). Devolve (problemas, avisos)."""
    no_servidor = {(cp["tamanho"], cp["raiz"]) for cp in servidor}
    na_testemunha = {(cp["tamanho"], cp["raiz"]) for cp in testemunha}
    tamanhos_servidor = {n for n, _ in no_servidor}
    tamanhos_testemunha = {n for n, _ in na_testemunha}
    problemas, avisos = [], []
    for n, _ in sorted(na_testemunha - no_servidor):
        if n in tamanhos_servidor:
            msg = f"checkpoint de {n} eventos com raiz diferente no servidor e na testemunha"
        else:
            msg = f"checkpoint de {n} eventos presente na testemunha e ausente no servidor"
        if msg not in problemas:
            problemas.append(msg)
    for n, _ in sorted(no_servidor - na_testemunha):
        if n not in tamanhos_testemunha:
            avisos.append(f"checkpoint de {n} eventos ausente na testemunha")
    return problemas, avisos


def verificar_cadeia(eventos: list[dict], chave_servico_b64: str, checkpoints: list[dict] | None = None,
                     testemunha: list[dict] | None = None) -> Relatorio:
    rel = Relatorio(eventos=len(eventos))
    for problema in verificar_checkpoints(eventos, unir_fontes(checkpoints, testemunha), chave_servico_b64):
        if problema not in rel.problemas:   # checkpoints de mesmo tamanho repetiriam a mensagem
            rel.problemas.append(problema)
    if testemunha is not None:
        problemas, rel.avisos = comparar_testemunha(checkpoints or [], testemunha)
        rel.problemas.extend(problemas)
    esperado, anterior, chaves, operacoes = 1, GENESE, {}, {}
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
        solicitante, excecao = operacoes.get(ev["id_operacao"], (None, None))
        if ev["tipo"] == "aprovador_registrado":
            chaves[p["aprovador_id"]] = p["chave_publica"]
        elif ev["tipo"] == "operacao_criada":
            operacoes[ev["id_operacao"]] = (p.get("solicitante_id"), p.get("excecao"))
        elif ev["tipo"] in ("aprovacao_registrada", "recusa_registrada"):
            chave = chaves.get(p["envelope"]["aprovador_id"])
            if not chave or not verificar(chave, canonico(p["envelope"]), p["assinatura"]):
                rel.problemas.append(f"assinatura do aprovador inválida em seq {s}")
            if p["envelope"]["aprovador_id"] == solicitante:
                if not excecao:
                    rel.problemas.append(f"decisão do solicitante sem exceção registrada em seq {s}")
                elif p.get("vaga") != excecao["vaga"]:
                    rel.problemas.append(f"decisão do solicitante fora da vaga da exceção em seq {s}")
        elif ev["tipo"] == "operacao_executada" and solicitante:
            if set(p.get("aprovadores") or []) <= {solicitante}:
                rel.problemas.append(f"execução sem aprovador diferente do solicitante em seq {s}")
        esperado, anterior = s + 1, ev["hash_evento"]
    return rel


def verificar_checkpoints(eventos: list[dict], checkpoints: list[dict], chave_servico_b64: str) -> list[str]:
    problemas = []
    ordenados = sorted(eventos, key=lambda e: e["seq"])
    for cp in checkpoints:
        n = cp["tamanho"]
        if not cps.assinatura_valida(cp, chave_servico_b64):
            problemas.append(f"assinatura do checkpoint de {n} eventos inválida")
            continue
        if n > len(ordenados):
            problemas.append(f"truncamento: o checkpoint cobre {n} eventos, o ledger tem {len(ordenados)}")
            continue
        prefixo = ordenados[:n]
        if merkle.raiz([merkle.folha(e["hash_evento"]) for e in prefixo]).hex() != cp["raiz"]:
            problemas.append(f"checkpoint de {n} eventos divergente: a raiz recalculada não confere")
        elif n and prefixo[-1]["hash_evento"] != cp["hash_ultimo_evento"]:
            problemas.append(f"checkpoint de {n} eventos divergente: o último evento não confere")
    return problemas


def verificar_prova(prova: dict, checkpoints: list[dict], chave_servico_b64: str) -> bool:
    """A prova vale se houver um checkpoint autêntico do mesmo tamanho cuja raiz ela reconstrói."""
    for cp in checkpoints:
        if cp["tamanho"] == prova["tamanho"] and cps.assinatura_valida(cp, chave_servico_b64):
            return merkle.verificar_inclusao(merkle.folha(prova["hash_evento"]), prova["seq"] - 1, prova["tamanho"],
                                             [bytes.fromhex(h) for h in prova["caminho"]], bytes.fromhex(cp["raiz"]))
    return False


def _jsonl(caminho) -> list[dict]:
    with open(caminho, encoding="utf-8") as f:
        return [json.loads(linha) for linha in f if linha.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Verifica um ledger exportado (JSON Lines).")
    ap.add_argument("arquivo")
    ap.add_argument("--chave-servico", required=True, help="chave pública do serviço (base64)")
    ap.add_argument("--checkpoints", help="checkpoints assinados (JSON Lines), guardados fora do banco")
    ap.add_argument("--testemunha",
                    help="cópia dos checkpoints guardada pela testemunha (JSON Lines), obtida fora do serviço")
    ap.add_argument("--prova", help="prova de inclusão (JSON) a validar contra os checkpoints")
    a = ap.parse_args(argv)
    checkpoints = _jsonl(a.checkpoints) if a.checkpoints else []
    testemunha = _jsonl(a.testemunha) if a.testemunha else None
    rel = verificar_cadeia(_jsonl(a.arquivo), a.chave_servico, checkpoints, testemunha)
    if testemunha is not None:
        extra = f", {len(checkpoints)} checkpoints do servidor e {len(testemunha)} da testemunha"
    else:
        extra = f" e {len(checkpoints)} checkpoints" if checkpoints else ""
    print(f"{rel.eventos} eventos{extra} verificados: {'ÍNTEGRO' if rel.integro else 'PROBLEMAS ENCONTRADOS'}")
    for p in rel.problemas:
        print(" -", p)
    for aviso in rel.avisos:
        print(" aviso:", aviso)
    prova_ok = True
    if a.prova:
        with open(a.prova, encoding="utf-8") as f:
            prova = json.load(f)
        prova_ok = verificar_prova(prova, unir_fontes(checkpoints, testemunha), a.chave_servico)
        print(f"prova de inclusão do evento {prova['seq']}: {'VÁLIDA' if prova_ok else 'INVÁLIDA'}")
    sys.exit(0 if rel.integro and prova_ok else 1)


if __name__ == "__main__":
    main()
