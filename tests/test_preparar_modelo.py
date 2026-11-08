"""AC-49: o modelo oficial usa exatamente o dataset pedido (10.000 solicitações, seed 42). Um dataset
antigo com outra quantidade ou outra seed nunca é reaproveitado em silêncio."""
import importlib.util

import pytest

from conftest import RAIZ

_spec = importlib.util.spec_from_file_location("preparar_modelo", RAIZ / "scripts" / "preparar_modelo.py")
preparar_modelo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(preparar_modelo)


def test_deve_gerar_o_dataset_quando_o_arquivo_nao_existe(tmp_path):
    dados = tmp_path / "solicitacoes_42.jsonl"

    preparar_modelo.garantir_dados(dados, seed=42, n=30, explicito=False)

    assert preparar_modelo._descrever_dados(dados) == (30, "s42-")


def test_deve_reaproveitar_o_dataset_quando_quantidade_e_seed_conferem(tmp_path):
    dados = tmp_path / "solicitacoes_42.jsonl"
    preparar_modelo.garantir_dados(dados, seed=42, n=30, explicito=False)
    antes = dados.stat().st_mtime_ns

    preparar_modelo.garantir_dados(dados, seed=42, n=30, explicito=False)

    assert dados.stat().st_mtime_ns == antes


@pytest.mark.parametrize("seed_antiga, n_antigo", [(42, 20), (7, 30)])
def test_deve_regerar_o_dataset_padrao_quando_quantidade_ou_seed_divergem(tmp_path, seed_antiga, n_antigo):
    dados = tmp_path / "solicitacoes_42.jsonl"
    preparar_modelo.garantir_dados(dados, seed=seed_antiga, n=n_antigo, explicito=False)

    preparar_modelo.garantir_dados(dados, seed=42, n=30, explicito=False)

    assert preparar_modelo._descrever_dados(dados) == (30, "s42-")


def test_deve_parar_sem_sobrescrever_quando_o_dataset_informado_diverge(tmp_path):
    dados = tmp_path / "meus_dados.jsonl"
    preparar_modelo.garantir_dados(dados, seed=42, n=20, explicito=False)

    with pytest.raises(SystemExit) as saida:
        preparar_modelo.garantir_dados(dados, seed=42, n=30, explicito=True)

    assert "tem 20 solicitações" in str(saida.value.code)
    assert preparar_modelo._descrever_dados(dados) == (20, "s42-")


def test_deve_explicar_como_corrigir_quando_nao_ha_permissao_para_a_chave_publica(tmp_path):
    bloqueada = tmp_path / "chaves"
    bloqueada.mkdir(mode=0o500)

    with pytest.raises(SystemExit) as saida:
        preparar_modelo._chaves(tmp_path / "modelo.key", bloqueada / "modelo.pub")

    assert "sudo chown -R" in str(saida.value.code)
