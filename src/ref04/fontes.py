"""Fontes de dados de atos: snapshot local ou a API do REF (somente leitura)."""
import json
from pathlib import Path
from typing import Protocol

import httpx


class FonteAtos(Protocol):
    def matriculas(self) -> list[str]: ...
    def ato(self, matricula: str) -> dict: ...
    def conflitos_de(self, id_pessoa: str) -> int: ...


class FonteSnapshot:
    def __init__(self, caminho):
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        self.meta = dados.get("meta", {})
        self._atos = {a["matricula"]: a for a in dados["atos"]}
        self._conflitos = dados.get("conflitos", {})

    def matriculas(self):
        return list(self._atos)

    def ato(self, matricula):
        return self._atos[matricula]

    def conflitos_de(self, id_pessoa):
        return int(self._conflitos.get(id_pessoa, 0))


class FonteApiRef:
    """Cliente de leitura da API do REF. Token sempre vindo de variável de ambiente."""

    def __init__(self, url_base: str, token: str, cliente: httpx.Client | None = None):
        self.c = cliente or httpx.Client(base_url=url_base, timeout=20,
                                         headers={"Authorization": f"Bearer {token}"})

    def matriculas(self, limite=100):
        r = self.c.get("/atos", params={"skip": 0, "limit": limite})
        r.raise_for_status()
        return [a["matricula"] for a in r.json()]

    def ato(self, matricula):
        r = self.c.get(f"/atos/{matricula}")
        r.raise_for_status()
        return r.json()

    def conflitos(self, id_pessoa):
        r = self.c.get(f"/pessoas/{id_pessoa}/conflitos")
        r.raise_for_status()
        return r.json()

    def conflitos_de(self, id_pessoa):
        """Quantidade de conflitos da pessoa. Formato da resposta não confirmado (sem o openapi.json no
        repositório): aceita uma lista ou um objeto com a lista em `conflitos`."""
        resposta = self.conflitos(id_pessoa)
        return len(resposta if isinstance(resposta, list) else resposta.get("conflitos", []))
