"""Leitura e retificação de campos de um ato no formato da API do REF (AtoNoDetalhe).

Caminhos aceitos:
  registrado.<atributo>          -> participante com papel 'registrando'
  nubente[<id_pessoa>].<atributo> -> participante 'nubente' com esse id_pessoa
  falecido.<atributo>            -> participante com papel 'falecido'
  <bloco>.<atributo>             -> ex.: dados_nascimento.hora_nascimento
"""
import copy
import re


class CampoInvalido(ValueError):
    pass


_PAPEL_POR_PREFIXO = {"registrado": "registrando", "falecido": "falecido", "natimorto": "natimorto"}
_INDEXADO = re.compile(r"^(?P<papel>[a-z_]+)\[(?P<id>[0-9a-fA-F-]+)\]\.(?P<attr>[a-z_]+)$")


def _localizar(ato: dict, campo: str):
    """Devolve (dicionário que contém o atributo, nome do atributo)."""
    m = _INDEXADO.match(campo)
    if m:
        for p in ato.get("participantes", []):
            if p.get("papel") == m["papel"] and p.get("id_pessoa") == m["id"]:
                return p.setdefault("dados_declarados", {}), m["attr"]
        raise CampoInvalido(f"participante não encontrado para {campo}")
    partes = campo.split(".")
    if len(partes) != 2:
        raise CampoInvalido(f"caminho não suportado: {campo}")
    prefixo, attr = partes
    if prefixo in _PAPEL_POR_PREFIXO:
        papel = _PAPEL_POR_PREFIXO[prefixo]
        achados = [p for p in ato.get("participantes", []) if p.get("papel") == papel]
        if len(achados) != 1:
            raise CampoInvalido(f"esperado um participante '{papel}' para {campo}")
        return achados[0].setdefault("dados_declarados", {}), attr
    bloco = ato.get(prefixo)
    if not isinstance(bloco, dict):
        raise CampoInvalido(f"bloco inexistente: {prefixo}")
    return bloco, attr


def ler_campo(ato: dict, campo: str):
    alvo, attr = _localizar(copy.deepcopy(ato), campo)
    return alvo.get(attr)


def aplicar(ato: dict, conteudo: dict) -> dict:
    """Aplica a operação sobre uma cópia do ato e devolve o novo estado."""
    novo = copy.deepcopy(ato)
    if conteudo["tipo_operacao"] == "cancelamento":
        if novo.get("status") == "cancelado":
            raise CampoInvalido("ato já está cancelado")
        novo["status"] = "cancelado"
        return novo
    if novo.get("status") == "cancelado":
        raise CampoInvalido("ato cancelado não pode ser retificado")
    for alt in conteudo["alteracoes"]:
        alvo, attr = _localizar(novo, alt["campo"])
        alvo[attr] = alt["valor_novo"]
    novo["status"] = "retificado"
    return novo
