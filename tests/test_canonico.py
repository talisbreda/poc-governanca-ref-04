import pytest

from ref04.canonico import ValorNaoCanonico, canonico, hash_canonico


def test_ordem_das_chaves_nao_altera_o_hash():
    assert hash_canonico({"b": 1, "a": {"y": "ç", "x": [1, 2]}}) == hash_canonico({"a": {"x": [1, 2], "y": "ç"}, "b": 1})


def test_qualquer_mudanca_altera_o_hash():
    assert hash_canonico({"nome": "Helena"}) != hash_canonico({"nome": "Helena "})


def test_float_e_rejeitado():
    with pytest.raises(ValorNaoCanonico):
        canonico({"peso": 3.25})


def test_utf8_sem_escape():
    assert canonico({"n": "João"}) == '{"n":"João"}'.encode()
