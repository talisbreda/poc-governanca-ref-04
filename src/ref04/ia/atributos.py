"""Vetor de atributos do classificador, único para o treino e para o serviço.

Usa só atributos verificados (tipo de operação, campos, piso, papel do token) e sinais calculados
pelo sistema (hora, volume recente, rejeições, conflitos). Finalidade e justificativa, declaradas
pelo solicitante, nunca entram: manipulá-las não altera o nível sugerido.
"""
import math

from .. import politica

INICIO_EXPEDIENTE, FIM_EXPEDIENTE = 8, 18   # horário local
PAPEIS = ("escrevente", "substituto", "oficial")

NOMES = ["nivel_piso", "cancelamento", "n_campos", "tem_identidade", "tem_filiacao", "fora_expediente",
         "hora_sin", "hora_cos", "log_volume_24h", "rejeicoes_30d", "conflitos"] + [f"papel_{p}" for p in PAPEIS]


def fora_do_expediente(hora: int) -> bool:
    return not INICIO_EXPEDIENTE <= hora < FIM_EXPEDIENTE


def vetor(s: dict) -> list[float]:
    """`s` precisa de: tipo_operacao, campos, nivel_piso, papel_solicitante, hora, volume_24h,
    rejeicoes_30d, conflitos. Outras chaves são ignoradas."""
    codigos = {politica.codigo_do_campo(c) for c in s["campos"]}
    angulo = 2 * math.pi * s["hora"] / 24
    return [float(s["nivel_piso"]), float(s["tipo_operacao"] == "cancelamento"), float(len(s["campos"])),
            float("OP-02" in codigos), float("OP-03" in codigos), float(fora_do_expediente(s["hora"])),
            math.sin(angulo), math.cos(angulo), math.log1p(s["volume_24h"]), float(s["rejeicoes_30d"]),
            float(s["conflitos"])] + [float(s["papel_solicitante"] == p) for p in PAPEIS]
