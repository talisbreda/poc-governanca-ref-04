"""Árvore de Merkle no estilo do RFC 6962 (Certificate Transparency).

As folhas são os eventos do ledger, na ordem de `seq`: folha = SHA-256(0x00 || bytes(hash_evento)).
Nós internos: SHA-256(0x01 || esquerda || direita). Árvore vazia: SHA-256("").
A raiz e o caminho de auditoria seguem o RFC 6962, §2.1 e §2.1.1; a verificação da prova segue o
algoritmo do RFC 9162, §2.1.3.2.
"""
import hashlib


def _sha256(dados: bytes) -> bytes:
    return hashlib.sha256(dados).digest()


def folha_de_dados(dados: bytes) -> bytes:
    return _sha256(b"\x00" + dados)


def folha(hash_evento_hex: str) -> bytes:
    """Folha correspondente a um evento do ledger."""
    return folha_de_dados(bytes.fromhex(hash_evento_hex))


def no(esquerda: bytes, direita: bytes) -> bytes:
    return _sha256(b"\x01" + esquerda + direita)


def _divisao(n: int) -> int:
    """Maior potência de 2 estritamente menor que n (n > 1)."""
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def raiz(folhas: list[bytes]) -> bytes:
    n = len(folhas)
    if n == 0:
        return _sha256(b"")
    if n == 1:
        return folhas[0]
    k = _divisao(n)
    return no(raiz(folhas[:k]), raiz(folhas[k:]))


def prova_inclusao(m: int, folhas: list[bytes]) -> list[bytes]:
    """Caminho de auditoria da folha m na árvore formada por `folhas` (PATH do RFC 6962)."""
    n = len(folhas)
    if not 0 <= m < n:
        raise IndexError(f"folha {m} fora de uma árvore de tamanho {n}")
    if n == 1:
        return []
    k = _divisao(n)
    if m < k:
        return prova_inclusao(m, folhas[:k]) + [raiz(folhas[k:])]
    return prova_inclusao(m - k, folhas[k:]) + [raiz(folhas[:k])]


def verificar_inclusao(folha_: bytes, m: int, n: int, caminho: list[bytes], raiz_: bytes) -> bool:
    """Confere se a folha m pertence à árvore de tamanho n cuja raiz é `raiz_` (RFC 9162, §2.1.3.2)."""
    if not 0 <= m < n:
        return False
    fn, sn, r = m, n - 1, folha_
    for p in caminho:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = no(p, r)
            if not fn & 1:
                while not (fn & 1 or fn == 0):
                    fn >>= 1
                    sn >>= 1
        else:
            r = no(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == raiz_
