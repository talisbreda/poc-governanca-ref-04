"""Canonicalização de JSON e hash SHA-256.

O mesmo conteúdo precisa gerar sempre os mesmos bytes, senão o hash assinado
pelo aprovador não confere com o hash recalculado na execução. Regras (inspiradas
no RFC 8785): chaves ordenadas, sem espaços, UTF-8 e sem números de ponto
flutuante, cuja representação textual não é estável entre implementações.
"""
import hashlib
import json


class ValorNaoCanonico(ValueError):
    pass


def _checar(valor, caminho="$"):
    if isinstance(valor, float):
        raise ValorNaoCanonico(f"número de ponto flutuante não permitido em {caminho}")
    if isinstance(valor, dict):
        for chave, item in valor.items():
            if not isinstance(chave, str):
                raise ValorNaoCanonico(f"chave não textual em {caminho}")
            _checar(item, f"{caminho}.{chave}")
    elif isinstance(valor, (list, tuple)):
        for i, item in enumerate(valor):
            _checar(item, f"{caminho}[{i}]")
    elif valor is not None and not isinstance(valor, (str, int, bool)):
        raise ValorNaoCanonico(f"tipo {type(valor).__name__} não permitido em {caminho}")


def canonico(valor) -> bytes:
    _checar(valor)
    return json.dumps(valor, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def hash_canonico(valor) -> str:
    return sha256_hex(canonico(valor))
