"""Script de métricas (AC-29, AC-30): funções de cálculo, sem a medição longa."""
import importlib.util

from conftest import RAIZ

_spec = importlib.util.spec_from_file_location("metricas", RAIZ / "scripts" / "metricas.py")
metricas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(metricas)


def test_deve_calcular_mediana_e_p95_quando_recebe_amostras():
    r = metricas.percentis([float(v) for v in range(1, 101)])

    assert r["p50_ms"] == 50.5 and r["p95_ms"] == 95.0


def test_deve_verificar_ledger_sintetico_integro_e_prova_logaritmica_quando_mede_a_verificacao():
    r = metricas.medir_verificacao([16, 64])

    assert r["16"]["integro"] and r["64"]["integro"]
    assert (r["16"]["prova_hashes"], r["64"]["prova_hashes"]) == (4, 6)
