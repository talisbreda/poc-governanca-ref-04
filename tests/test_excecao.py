"""Exceção de quórum para vaga sem outro ocupante (specs/wip/serventias-pequenas)."""
import pytest

from ref04.politica import excecao_do_solicitante, regra_da_excecao, vagas_do_nivel


# ---------- regra de elegibilidade (sem banco) ----------
@pytest.mark.parametrize("nivel, papel, vaga", [(2, "oficial", 0), (2, "substituto", 1),
                                                (3, "oficial", 0), (3, "substituto", 1)])
def test_deve_reservar_a_vaga_do_papel_quando_ninguem_mais_pode_ocupa_la(nivel, papel, vaga):
    vagas = vagas_do_nivel(nivel)

    excecao = excecao_do_solicitante(vagas, papel, solicitante_habilitado=True, outros_do_papel=0)

    assert excecao == {"vaga": vaga, "papel": papel, "motivo": "vaga_sem_outro_ocupante"}


@pytest.mark.parametrize("nivel, papel, habilitado, outros", [
    (2, "substituto", True, 1),     # há outro substituto ativo
    (2, "oficial", False, 0),       # solicitante sem cadastro ativo do papel
    (2, "escrevente", True, 0),     # nenhuma vaga aceita escrevente
    (3, "escrevente", True, 0),
    (1, "oficial", True, 0),        # nível 1: a vaga única aceita dois papéis
    (1, "substituto", True, 0),
])
def test_nao_deve_aplicar_a_excecao_quando_a_vaga_tem_outro_ocupante_ou_nao_cabe(nivel, papel, habilitado, outros):
    vagas = vagas_do_nivel(nivel)

    excecao = excecao_do_solicitante(vagas, papel, solicitante_habilitado=habilitado, outros_do_papel=outros)

    assert excecao is None


def test_deve_explicar_a_excecao_na_regra_quando_ela_se_aplica():
    regra = regra_da_excecao({"vaga": 0, "papel": "oficial", "motivo": "vaga_sem_outro_ocupante"})

    assert regra.startswith("exceção: a vaga de oficial")
