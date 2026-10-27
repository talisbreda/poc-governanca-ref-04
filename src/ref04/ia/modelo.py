"""Classificador de risco em uso pelo serviço.

O modelo só é carregado se o sha256 do arquivo conferir com `metadados.json` (o joblib usa pickle,
que executa código ao carregar). Sem modelo válido, o serviço usa só o piso.
A sugestão vai para o ledger, cujo JSON canônico proíbe ponto flutuante: probabilidades e
contribuições são gravadas como texto com quatro casas.
"""
import hashlib
import json
import logging
from pathlib import Path

import joblib
import numpy as np

from .atributos import NOMES, vetor

log = logging.getLogger(__name__)


def _texto(valor: float) -> str:
    return f"{valor:.4f}"


class ModeloRisco:
    def __init__(self, modelo, metadados: dict):
        self.modelo = modelo
        self.metadados = metadados

    @property
    def versao(self) -> str:
        return self.metadados["sha256"][:16]

    @classmethod
    def carregar(cls, diretorio) -> "ModeloRisco | None":
        diretorio = Path(diretorio)
        arquivo, meta = diretorio / "modelo.joblib", diretorio / "metadados.json"
        if not (arquivo.exists() and meta.exists()):
            log.warning("modelo de risco ausente em %s: só o piso será aplicado", diretorio)
            return None
        metadados = json.loads(meta.read_text(encoding="utf-8"))
        if hashlib.sha256(arquivo.read_bytes()).hexdigest() != metadados.get("sha256"):
            log.warning("sha256 do modelo em %s não confere com os metadados: modelo recusado, só o piso", diretorio)
            return None
        if metadados.get("atributos") != NOMES:
            log.warning("atributos do modelo em %s não conferem com o vetor atual: modelo recusado", diretorio)
            return None
        return cls(joblib.load(arquivo), metadados)

    def _explicacao(self, x: np.ndarray, indice_classe: int) -> list[dict]:
        exp = self.metadados.get("explicacao")
        if not exp:
            return []
        z = (x - np.array(exp["media"])) / np.array(exp["escala"])
        contribuicoes = np.array(exp["coeficientes"])[indice_classe] * z
        a_favor = [i for i in np.argsort(-contribuicoes) if contribuicoes[i] > 0][:3]   # só o que puxou para a classe
        return [{"atributo": NOMES[i], "contribuicao": _texto(float(contribuicoes[i]))} for i in a_favor]

    def sugerir(self, sinais: dict) -> dict:
        x = np.array(vetor(sinais))
        P = self.modelo.predict_proba([x])[0]
        classes = [int(c) for c in self.modelo.classes_]
        indice = int(np.argmax(P))
        return {"aplicada": True, "versao_modelo": self.versao, "sugestao": classes[indice],
                "probabilidades": {str(c): _texto(float(p)) for c, p in zip(classes, P)},
                "explicacao": self._explicacao(x, indice)}
