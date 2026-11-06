"""Assinaturas Ed25519 (biblioteca cryptography). Nenhuma primitiva própria."""
import base64
import os
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def gerar_chave() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def salvar_privada(chave: Ed25519PrivateKey, caminho) -> None:
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    pem = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption())
    caminho.write_bytes(pem)
    os.chmod(caminho, 0o600)


def carregar_privada(caminho) -> Ed25519PrivateKey:
    return serialization.load_pem_private_key(Path(caminho).read_bytes(), password=None)


def salvar_publica(chave, caminho) -> None:
    """Grava a chave pública em PEM (SubjectPublicKeyInfo), para ser montada no serviço."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(chave, Ed25519PrivateKey):
        chave = chave.public_key()
    pem = chave.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    caminho.write_bytes(pem)


def carregar_publica_b64(caminho) -> str:
    publica = serialization.load_pem_public_key(Path(caminho).read_bytes())
    return publica_b64(publica)


def carregar_ou_criar(caminho) -> Ed25519PrivateKey:
    if Path(caminho).exists():
        return carregar_privada(caminho)
    chave = gerar_chave()
    salvar_privada(chave, caminho)
    return chave


def carregar_ou_criar_segredo(caminho, tamanho: int = 32) -> bytes:
    """Segredo simétrico (ex.: chave do HMAC do pseudônimo), criado uma vez e gravado com permissão 600."""
    caminho = Path(caminho)
    if caminho.exists():
        return caminho.read_bytes()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    segredo = secrets.token_bytes(tamanho)
    caminho.write_bytes(segredo)
    os.chmod(caminho, 0o600)
    return segredo


def publica_b64(chave) -> str:
    if isinstance(chave, Ed25519PrivateKey):
        chave = chave.public_key()
    bruta = chave.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(bruta).decode()


def assinar(chave: Ed25519PrivateKey, dados: bytes) -> str:
    return base64.b64encode(chave.sign(dados)).decode()


def verificar(publica_b64_: str, dados: bytes, assinatura_b64: str) -> bool:
    try:
        publica = Ed25519PublicKey.from_public_bytes(base64.b64decode(publica_b64_))
        publica.verify(base64.b64decode(assinatura_b64), dados)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
