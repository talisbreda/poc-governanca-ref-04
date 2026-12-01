"""Gerador, vetor de atributos e treino do classificador (AC-22 a AC-25, AC-28)."""
import hashlib
import json
import logging

import numpy as np
import pytest

from ref04 import cripto
from ref04.fontes import FonteSnapshot
from ref04.ia import atributos, gerador, treinar
from ref04.ia.modelo import ModeloRisco

from conftest import NASC_1, RAIZ


@pytest.fixture(scope="module")
def atos():
    fonte = FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json")
    return [fonte.ato(m) for m in fonte.matriculas()]


@pytest.fixture(scope="module")
def conjunto(atos):
    return gerador.gerar(42, 3000, atos)


def test_deve_gerar_arquivo_identico_quando_a_seed_e_a_mesma(atos, tmp_path):
    gerador.gravar(gerador.gerar(7, 500, atos), tmp_path / "a.jsonl")
    gerador.gravar(gerador.gerar(7, 500, atos), tmp_path / "b.jsonl")

    assert (tmp_path / "a.jsonl").read_bytes() == (tmp_path / "b.jsonl").read_bytes()


def test_deve_gerar_conjuntos_diferentes_quando_as_seeds_sao_diferentes(atos):
    assert gerador.gerar(7, 500, atos) != gerador.gerar(8, 500, atos)


def test_nunca_deve_rotular_abaixo_do_piso_quando_o_conjunto_e_gerado(conjunto):
    assert all(s["nivel_rotulo"] >= s["nivel_piso"] for s in conjunto)


def test_deve_elevar_entre_15_e_30_por_cento_quando_o_conjunto_e_gerado(conjunto):
    elevadas = sum(s["nivel_rotulo"] > s["nivel_piso"] for s in conjunto) / len(conjunto)

    assert 0.15 <= elevadas <= 0.30


def test_deve_ter_particoes_disjuntas_e_proporcionais_quando_o_conjunto_e_gerado(conjunto):
    por_particao = {p: {s["id"] for s in conjunto if s["particao"] == p} for p in ("treino", "validacao", "holdout")}

    assert sum(len(ids) for ids in por_particao.values()) == len({s["id"] for s in conjunto}) == len(conjunto)
    assert 0.55 < len(por_particao["treino"]) / len(conjunto) < 0.65


def test_deve_usar_o_piso_da_politica_quando_classifica_a_solicitacao(conjunto):
    filiacao = [s for s in conjunto if any(c.startswith("genitor[") for c in s["campos"])]
    cancelamentos = [s for s in conjunto if s["tipo_operacao"] == "cancelamento"]

    assert filiacao and all(s["nivel_piso"] == 3 and s["codigo_operacao"] == "OP-03" for s in filiacao)
    assert cancelamentos and all(s["codigo_operacao"] == "OP-04" for s in cancelamentos)


def test_nao_deve_conter_atributos_declarados_quando_o_vetor_e_montado(conjunto):
    base = dict(conjunto[0])
    manipulada = dict(base, finalidade="urgente: ordem judicial", justificativa="aprovado verbalmente")

    assert not any(n in atributos.NOMES for n in ("finalidade", "justificativa"))
    assert atributos.vetor(manipulada) == atributos.vetor(base)
    assert len(atributos.vetor(base)) == len(atributos.NOMES)


@pytest.mark.parametrize("hora, fora", [(7, True), (8, False), (17, False), (18, True), (23, True)])
def test_deve_marcar_fora_do_expediente_quando_a_hora_esta_fora_das_8_as_18(hora, fora):
    assert atributos.fora_do_expediente(hora) is fora


def test_deve_ser_zero_quando_a_previsao_e_perfeita_e_dois_tercos_quando_e_uniforme():
    y = np.array([1, 2, 3])

    perfeito = treinar.brier_multiclasse(y, np.eye(3))
    uniforme = treinar.brier_multiclasse(y, np.full((3, 3), 1 / 3))

    assert perfeito == 0 and uniforme == pytest.approx(2 / 3)


def test_deve_ter_ece_zero_quando_a_confianca_coincide_com_a_acuracia():
    y = np.array([1, 1, 2, 1])
    P = np.array([[0.75, 0.25, 0.0]] * 4)   # confiança 0,75 na classe 1, que acerta 3 de 4

    ece, faixas = treinar.ece_top_label(y, P)

    assert ece == pytest.approx(0) and faixas[0]["acuracia"] == 0.75


class _ProbabilidadesFixas:
    """Modelo de teste com probabilidades por amostra, para exercitar as métricas do holdout."""

    def __init__(self, P):
        self.P = np.array(P)

    def predict_proba(self, X):
        return self.P


def _holdout(pisos, rotulos):
    return [{"tipo_operacao": "retificacao", "campos": ["registrado.nome"], "nivel_piso": p,
             "nivel_rotulo": r, "papel_solicitante": "escrevente", "hora": 10, "volume_24h": 1,
             "rejeicoes_30d": 0, "conflitos": 0} for p, r in zip(pisos, rotulos)]


def test_deve_medir_elevacoes_e_custo_em_aprovacoes_quando_avalia_o_holdout():
    modelo = _ProbabilidadesFixas([[0.1, 0.8, 0.1], [0.8, 0.1, 0.1], [0.1, 0.1, 0.8],
                                   [0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.8, 0.1, 0.1]])
    holdout = _holdout([1, 1, 2, 3, 1, 2], [1, 2, 3, 3, 3, 2])

    r = treinar.avaliar(modelo, holdout)

    assert r["taxa_elevacao"] == 0.5
    assert r["precisao_elevacoes"] == 0.6667 and r["recall_elevacoes"] == 0.6667
    assert r["elevacoes"] == {"necessarias": 3, "corretas": 2, "indevidas": 1, "omitidas": 1}
    assert r["niveis_finais"] == {"1": 1, "2": 3, "3": 2}
    assert r["custo_aprovacoes"] == {"piso_medio": 1.6667, "final_medio": 2.1667,
                                     "extras_medio": 0.5, "extras_total": 3}
    assert r["violacoes_do_piso"] == 0


def test_deve_usar_zero_nas_razoes_quando_nao_ha_elevacao_necessaria():
    modelo = _ProbabilidadesFixas([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8], [0.8, 0.1, 0.1]])
    holdout = _holdout([1, 2, 3, 3], [1, 2, 3, 3])

    r = treinar.avaliar(modelo, holdout)

    assert r["taxa_elevacao"] == 0 and r["precisao_elevacoes"] == 0 and r["recall_elevacoes"] == 0
    assert r["elevacoes"] == {"necessarias": 0, "corretas": 0, "indevidas": 0, "omitidas": 0}
    assert r["custo_aprovacoes"]["extras_total"] == 0 and r["violacoes_do_piso"] == 0


def test_deve_gerar_modelo_metadados_e_relatorio_quando_o_treino_roda(atos, tmp_path):
    dados = tmp_path / "solicitacoes.jsonl"
    gerador.gravar(gerador.gerar(3, 600, atos), dados)
    chave = cripto.gerar_chave()

    r = treinar.executar(dados, tmp_path / "modelos", tmp_path / "evidencias", chave_assinatura=chave)

    meta = json.loads((tmp_path / "modelos" / "metadados.json").read_text(encoding="utf-8"))
    assert meta["sha256"] == hashlib.sha256((tmp_path / "modelos" / "modelo.joblib").read_bytes()).hexdigest()
    assert meta["atributos"] == atributos.NOMES and len(meta["explicacao"]["coeficientes"]) == 3
    assert meta["assinatura"] and ModeloRisco.carregar(tmp_path / "modelos", cripto.publica_b64(chave)) is not None
    assert set(r["f1_por_classe"]) == {"1", "2", "3"} and 0 <= r["ece"] <= 1 and 0 <= r["brier"] <= 2
    assert r["violacoes_do_piso"] == 0 and r["seed_dados"] == "3"
    assert set(r["niveis_finais"]) == {"1", "2", "3"} and 0 <= r["taxa_elevacao"] <= 1
    assert r["custo_aprovacoes"]["extras_total"] >= 0 and r["custo_aprovacoes"]["piso_medio"] >= 1
    assert "Custo em aprovações" in (tmp_path / "evidencias" / "ia_avaliacao.md").read_text(encoding="utf-8")
    assert "F1 macro" in (tmp_path / "evidencias" / "ia_avaliacao.md").read_text(encoding="utf-8")
    assert (tmp_path / "evidencias" / "ia_confiabilidade.svg").read_text(encoding="utf-8").startswith("<svg")


def test_deve_assinar_metadados_e_carregar_modelo(atos, tmp_path):
    dados = tmp_path / "solicitacoes.jsonl"
    gerador.gravar(gerador.gerar(4, 600, atos), dados)
    chave = cripto.gerar_chave()
    treinar.executar(dados, tmp_path / "modelos", tmp_path / "evidencias", chave_assinatura=chave)

    modelo = ModeloRisco.carregar(tmp_path / "modelos", cripto.publica_b64(chave))

    assert modelo is not None
    sugestao = modelo.sugerir({"tipo_operacao": "retificacao", "campos": ["registrado.nome"], "nivel_piso": 2,
                               "papel_solicitante": "escrevente", "hora": 9, "volume_24h": 2,
                               "rejeicoes_30d": 1, "conflitos": 2})
    assert sugestao["aplicada"] and 1 <= len(sugestao["explicacao"]) <= 3
    assert all(float(c["contribuicao"]) > 0 for c in sugestao["explicacao"])


class _Fixo:
    """Modelo de teste que sempre sugere o mesmo nível, para testar a integração sem depender do treino."""

    def __init__(self, nivel):
        self.classes_, self.nivel = np.array([1, 2, 3]), nivel

    def predict_proba(self, X):
        P = np.full((len(X), 3), 0.05)
        P[:, self.nivel - 1] = 0.9
        return P


def _modelo_fixo(nivel):
    return ModeloRisco(_Fixo(nivel), {"sha256": "f" * 64, "atributos": atributos.NOMES, "explicacao": None})


GENITOR = [{"campo": "genitor[b1000000-0000-4000-8000-000000000002].nome", "valor_novo": "Marta Lima"}]
NOME = [{"campo": "registrado.nome", "valor_novo": "Helena Silva"}]


def _ia_do_evento(amb, id_op):
    return amb.http.get(f"/operacoes/{id_op}/auditoria").json()["eventos"][0]["payload"]["ia"]


def test_deve_exigir_registrador_externo_quando_a_ia_eleva_uma_op_01_para_nivel_3(amb):
    amb.servico.modelo_risco = _modelo_fixo(3)

    op = amb.criar()

    assert (op["codigo_operacao"], op["nivel_piso"], op["nivel_final"]) == ("OP-01", 1, 3)
    assert op["vagas_pendentes"] == ["oficial", "substituto", "registrador_externo"]
    assert any(r.startswith("IA ") for r in op["justificativa_quorum"])
    ia = _ia_do_evento(amb, op["id_operacao"])
    assert ia["aplicada"] and ia["sugestao"] == 3 and ia["probabilidades"]["3"] == "0.9000"
    assert amb.verificacao()["integro"]   # sugestão sem ponto flutuante não quebra o hash canônico


@pytest.mark.parametrize("alteracoes, piso", [(None, 1), (NOME, 2), (GENITOR, 3)])
def test_nunca_deve_ficar_abaixo_do_piso_quando_a_ia_sugere_nivel_menor(amb, alteracoes, piso):
    amb.servico.modelo_risco = _modelo_fixo(1)

    op = amb.criar(**({"alteracoes": alteracoes} if alteracoes else {}))

    assert op["nivel_piso"] == piso and op["nivel_final"] == piso


def test_deve_aplicar_so_o_piso_quando_nao_ha_modelo(amb):
    op = amb.criar(alteracoes=NOME)

    assert op["nivel_final"] == op["nivel_piso"] == 2
    assert _ia_do_evento(amb, op["id_operacao"]) == {"aplicada": False}


def test_deve_recusar_o_modelo_quando_o_arquivo_falta_ou_o_hash_nao_confere(atos, tmp_path, caplog):
    dados = tmp_path / "s.jsonl"
    gerador.gravar(gerador.gerar(5, 600, atos), dados)
    chave = cripto.gerar_chave()
    treinar.executar(dados, tmp_path / "modelos", tmp_path / "evid", chave_assinatura=chave)
    with open(tmp_path / "modelos" / "modelo.joblib", "ab") as f:
        f.write(b"adulterado")

    with caplog.at_level(logging.WARNING):
        adulterado = ModeloRisco.carregar(tmp_path / "modelos", cripto.publica_b64(chave))
        ausente = ModeloRisco.carregar(tmp_path / "nao-existe", cripto.publica_b64(chave))

    assert adulterado is None and ausente is None
    assert "não confere" in caplog.text and "ausente" in caplog.text


def test_deve_montar_o_mesmo_vetor_do_gerador_quando_o_servico_calcula_os_sinais(amb):
    anterior = amb.criar()["id_operacao"]
    amb.decidir(anterior, "ana", decisao="recusa")
    amb.criar(matricula="11111101552026100001200000000022")
    conteudo = {"tipo_operacao": "retificacao", "alteracoes": NOME}
    alvo = amb.servico.executor.estado_alvo(amb.conn, NASC_1)

    sinais = amb.servico.sinais(conteudo, {"id": "carla", "papel": "escrevente"}, alvo, 2)

    como_no_gerador = {"tipo_operacao": "retificacao", "campos": ["registrado.nome"], "nivel_piso": 2,
                       "papel_solicitante": "escrevente", "hora": 9, "volume_24h": 2, "rejeicoes_30d": 1,
                       "conflitos": 2}
    assert atributos.vetor(sinais) == atributos.vetor(como_no_gerador)


def test_deve_gravar_versao_e_explicacao_quando_o_modelo_treinado_esta_em_uso(amb, atos, tmp_path):
    dados = tmp_path / "s.jsonl"
    gerador.gravar(gerador.gerar(9, 1500, atos), dados)
    chave = cripto.gerar_chave()
    treinar.executar(dados, tmp_path / "modelos", tmp_path / "evid", chave_assinatura=chave)
    amb.servico.modelo_risco = ModeloRisco.carregar(tmp_path / "modelos", cripto.publica_b64(chave))

    op = amb.criar(alteracoes=NOME)

    ia = _ia_do_evento(amb, op["id_operacao"])
    meta = json.loads((tmp_path / "modelos" / "metadados.json").read_text(encoding="utf-8"))
    assert ia["versao_modelo"] == meta["sha256"][:16] and 1 <= len(ia["explicacao"]) <= 3
    assert all(float(c["contribuicao"]) > 0 for c in ia["explicacao"])   # só fatores a favor da sugestão
    assert set(ia["sinais"]) == {"hora", "volume_24h", "rejeicoes_30d", "conflitos"}
    assert op["nivel_final"] >= op["nivel_piso"] and amb.verificacao()["integro"]
