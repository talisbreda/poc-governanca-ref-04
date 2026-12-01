"""Política piso-v3: classificação pelo catálogo de operações críticas e preenchimento de vagas (AC-02)."""
import pytest

from ref04.politica import VagaIndisponivel, classificar, preencher_vaga, vagas_do_nivel

TITULAR = "serventia-a"


def _retificacao(*campos):
    return {"tipo_operacao": "retificacao", "alteracoes": [{"campo": c, "valor_novo": "x"} for c in campos]}


@pytest.mark.parametrize("campo, codigo, nivel", [
    ("registrado.naturalidade", "OP-01", 1),
    ("dados_nascimento.hora_nascimento", "OP-01", 1),
    ("registrado.nome", "OP-02", 2),
    ("nubente[b3000000-0000-4000-8000-000000000001].nome_apos_casamento", "OP-02", 2),
    ("registrado.cpf", "OP-02", 2),
    ("genitor[b1000000-0000-4000-8000-000000000002].nome", "OP-03", 3),
    ("registrado.filiacao", "OP-03", 3),
])
def test_deve_classificar_pelo_atributo_exato_quando_ha_um_campo(campo, codigo, nivel):
    conteudo = _retificacao(campo)

    resultado = classificar(conteudo)

    assert (resultado["codigo_operacao"], resultado["nivel_piso"]) == (codigo, nivel)
    assert resultado["versao_politica"] == "piso-v3"


def test_deve_ser_nivel_3_quando_a_operacao_e_cancelamento():
    conteudo = {"tipo_operacao": "cancelamento", "alteracoes": []}

    resultado = classificar(conteudo)

    assert (resultado["codigo_operacao"], resultado["nivel_piso"]) == ("OP-04", 3)


def test_deve_usar_o_maior_nivel_e_listar_todas_as_regras_quando_os_campos_sao_mistos():
    conteudo = _retificacao("registrado.naturalidade", "registrado.nome")

    resultado = classificar(conteudo)

    assert (resultado["codigo_operacao"], resultado["nivel_piso"]) == ("OP-02", 2)
    assert [r[:5] for r in resultado["regras_acionadas"]] == ["OP-02", "OP-01"]


def test_nao_deve_confundir_atributo_com_substring_quando_o_nome_do_campo_contem_nome():
    conteudo = _retificacao("dados_nascimento.nome_hospital")

    resultado = classificar(conteudo)

    assert resultado["nivel_piso"] == 1


def test_deve_exigir_composicao_crescente_quando_o_nivel_sobe():
    papeis = [[v["papeis"] for v in vagas_do_nivel(n)] for n in (1, 2, 3)]

    assert papeis == [[["oficial", "substituto"]],
                      [["oficial"], ["substituto"]],
                      [["oficial"], ["substituto"], ["registrador_externo"]]]


def test_deve_ocupar_a_vaga_compativel_quando_o_aprovador_e_da_titular():
    vagas = vagas_do_nivel(3)

    indices = [preencher_vaga(vagas, set(), p, s, TITULAR)
               for p, s in [("oficial", TITULAR), ("substituto", TITULAR), ("registrador_externo", "externa")]]

    assert indices == [0, 1, 2]


@pytest.mark.parametrize("nivel, ocupadas, papel, serventia, motivo", [
    (2, set(), "registrador_externo", "externa", "papel_inadequado"),
    (1, set(), "escrevente", TITULAR, "papel_inadequado"),
    (2, set(), "oficial", "serventia-b", "serventia_nao_titular"),
    (2, {1}, "substituto", TITULAR, "papel_ja_representado"),
    (1, {0}, "oficial", TITULAR, "papel_ja_representado"),
])
def test_deve_recusar_a_aprovacao_quando_nao_ha_vaga_compativel_livre(nivel, ocupadas, papel, serventia, motivo):
    vagas = vagas_do_nivel(nivel)

    with pytest.raises(VagaIndisponivel) as erro:
        preencher_vaga(vagas, ocupadas, papel, serventia, TITULAR)

    assert erro.value.motivo == motivo
