"""RF07 (AC-43 a AC-45): página estática, privacidade e casos de borda do visualizador."""
import hashlib
import importlib.util
import json
from datetime import datetime, timezone

import pytest

from conftest import RAIZ
from ref04 import checkpoints, cripto
from ref04.canonico import hash_canonico
from ref04.ledger import GENESE, corpo_do_evento

_spec = importlib.util.spec_from_file_location("visualizar", RAIZ / "scripts" / "visualizar.py")
visualizar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(visualizar)

AGORA = datetime(2026, 10, 10, 15, 0, tzinfo=timezone.utc)
NOME = "Fulano de Tal"
MATRICULA = "11111101552026100001200000000011"
CPF = "123.456.789-00"
CONTEUDO = "conteudo sigiloso do ato"
JUSTIFICATIVA = "justificativa sigilosa"
SOLICITANTE = "solicitante-identificavel"
REF_ALVO = "ref-alvo-pseudonimo"
APROVADOR = "aprovador-identificavel"


def _criacao() -> dict:
    return {
        "codigo_operacao": "OP-01", "tipo_operacao": "retificacao", "nivel_piso": 1, "nivel_final": 3,
        "versao_politica": "piso-v3", "quorum_exigido": 3, "campos": ["registrado.naturalidade"],
        "excecao": {"vaga": 0, "papel": "oficial", "motivo": "vaga_sem_outro_ocupante"},
        "ia": {"aplicada": True, "sugestao": 3, "versao_modelo": "modelo-abc",
               "sinais": {"volume_24h": 9, "conflitos": 2}, "explicacao": [CONTEUDO]},
        "solicitante_id": SOLICITANTE, "ref_alvo": REF_ALVO, "hash_solicitacao": "f" * 64,
        "hash_alvo": "a" * 64, "nome": NOME, "matricula": MATRICULA, "cpf": CPF,
        "conteudo": CONTEUDO, "justificativa": JUSTIFICATIVA,
    }


def _conteudo(seq: int) -> tuple[str, str, dict]:
    if seq == 1:
        return "operacao_criada", "op-1", _criacao()
    if seq == 2:
        return "tentativa_bloqueada", "op-1", {"motivo": "quorum_insuficiente", "detalhe": CONTEUDO}
    if seq == 3:
        return "operacao_executada", "op-1", {"aprovadores": [APROVADOR, "segundo-aprovador"],
                                              "executado_por": SOLICITANTE}
    return "tentativa_bloqueada", "op-2", {"motivo": "operacao_invalida", "detalhe": CONTEUDO}


def _eventos(chave, quantidade: int = 4) -> list[dict]:
    eventos, anterior = [], GENESE
    for seq in range(1, quantidade + 1):
        tipo, id_op, payload = _conteudo(seq)
        evento = {"seq": seq, "id_operacao": id_op, "tipo": tipo, "payload": payload,
                  "registrado_em": f"2026-10-10T12:{seq:02d}:00-03:00", "hash_anterior": anterior}
        evento["hash_evento"] = hash_canonico(corpo_do_evento(evento))
        evento["assinatura_servico"] = cripto.assinar(chave, evento["hash_evento"].encode())
        eventos.append(evento)
        anterior = evento["hash_evento"]
    return eventos


def _exportacao(quantidade: int = 4, tamanho_checkpoint: int | None = None):
    chave = cripto.gerar_chave()
    eventos = _eventos(chave, quantidade)
    exportacao = {"chave_publica_servico": cripto.publica_b64(chave), "eventos": eventos,
                  "checkpoints": []}
    if tamanho_checkpoint is not None:
        exportacao["checkpoints"] = [checkpoints.emitir(eventos[:tamanho_checkpoint], chave, AGORA)]
    return chave, exportacao


def test_deve_gerar_pagina_integra_com_prova_valida():
    _, exportacao = _exportacao(tamanho_checkpoint=4)

    pagina = visualizar.gerar_pagina(exportacao, gerado_em="2026-10-10T15:00:00+00:00")

    assert pagina.startswith("<!DOCTYPE html>") and pagina.rstrip().endswith("</html>")
    assert "Auditoria do ledger REF-04" in pagina
    assert "Eventos: <strong>4</strong>" in pagina and "Checkpoints: <strong>1</strong>" in pagina
    assert "íntegra" in pagina and "Nenhum problema encontrado." in pagina
    assert "prova válida" in pagina and "A raiz confere." in pagina
    assert "válida" in pagina and "inválida" not in pagina
    assert "<svg" in pagina and "</svg>" in pagina
    assert "<script" not in pagina and "<link" not in pagina
    assert "Nenhum recurso é carregado da rede." in pagina


def test_deve_avisar_quando_nao_ha_checkpoint():
    _, exportacao = _exportacao(quantidade=3)

    pagina = visualizar.gerar_pagina(exportacao)

    assert "Nenhum checkpoint. Sem checkpoint, o truncamento" in pagina
    assert "Não há checkpoint para comparar com a raiz recalculada." in pagina
    assert "Não há checkpoint para gerar prova de inclusão." in pagina
    assert "seq 1" in pagina and "seq 3" in pagina
    assert "íntegra" in pagina


def test_deve_gerar_pagina_vazia_sem_erro():
    _, exportacao = _exportacao(quantidade=0)

    pagina = visualizar.gerar_pagina(exportacao)

    assert "A exportação não contém eventos." in pagina
    assert "Eventos: <strong>0</strong>" in pagina
    assert "Primeiro seq: sem eventos" in pagina and "Último seq: sem eventos" in pagina
    assert "Nenhuma operação no ledger." in pagina
    assert "<svg" in pagina and "</svg>" in pagina


def test_deve_mostrar_problemas_do_ledger_adulterado():
    _, exportacao = _exportacao(tamanho_checkpoint=4)
    exportacao["eventos"][1]["payload"]["motivo"] = "adulterado"

    pagina = visualizar.gerar_pagina(exportacao)

    assert "problemas encontrados" in pagina
    assert '<ul class="ruim">' in pagina
    assert "conteúdo de seq 2 não confere com o hash registrado" in pagina
    assert "Nenhum problema encontrado." not in pagina


def test_deve_explicar_quando_a_prova_fica_fora_do_checkpoint():
    _, exportacao = _exportacao(quantidade=5, tamanho_checkpoint=3)

    pagina = visualizar.gerar_pagina(exportacao, seq=5)

    assert "O evento seq 5 está fora do checkpoint de 3 eventos." in pagina
    assert "A prova não é gerada para não produzir uma prova inválida." in pagina
    assert "prova válida" not in pagina


def test_deve_limitar_o_svg_e_mostrar_o_bloco_de_omissao():
    _, exportacao = _exportacao(quantidade=10)
    eventos = exportacao["eventos"]

    visiveis, omitidos = visualizar._limitar(eventos, 4)
    svg = visualizar.svg_cadeia(eventos, 4)
    pagina = visualizar.gerar_pagina(exportacao, max_eventos=4)

    assert omitidos == 6 and len(visiveis) == 5 and visiveis[2] is None
    assert "6 eventos omitidos" in svg
    assert "seq 1" in svg and "seq 10" in svg and "seq 5" not in svg
    assert "6 eventos omitidos" in pagina


def test_deve_aplicar_lista_de_permissao_do_payload():
    criacao = visualizar.campos_permitidos({"tipo": "operacao_criada", "payload": _criacao()})
    aprovacao = visualizar.campos_permitidos(
        {"tipo": "aprovacao_registrada", "payload": {"vaga": 1, "envelope": {"aprovador_id": APROVADOR}}})
    execucao = visualizar.campos_permitidos(
        {"tipo": "operacao_executada", "payload": {"aprovadores": [APROVADOR, "outro"], "executado_por": SOLICITANTE}})
    bloqueio = visualizar.campos_permitidos(
        {"tipo": "tentativa_bloqueada", "payload": {"motivo": "quorum", "detalhe": CONTEUDO}})

    assert set(criacao) == {"codigo_operacao", "tipo_operacao", "nivel_piso", "nivel_final",
                            "versao_politica", "quorum_exigido", "campos", "excecao", "ia"}
    assert set(criacao["ia"]) == {"aplicada", "sugestao", "versao_modelo", "sinais"}
    assert aprovacao == {"vaga": 1}
    assert execucao == {"aprovadores": 2}
    assert bloqueio == {"motivo": "quorum"}
    assert visualizar.campos_permitidos({"tipo": "operacao_expirada", "payload": {"campo": "x"}}) == {}


def test_nao_deve_exibir_dados_pessoais_na_pagina():
    _, exportacao = _exportacao(tamanho_checkpoint=4)

    pagina = visualizar.gerar_pagina(exportacao, operacao="op-1")

    for segredo in (NOME, MATRICULA, CPF, CONTEUDO, JUSTIFICATIVA, SOLICITANTE, REF_ALVO, APROVADOR):
        assert segredo not in pagina
    assert "op-1" in pagina and "registrado.naturalidade" in pagina


def test_deve_escolher_a_operacao_com_mais_eventos_ou_a_indicada():
    _, exportacao = _exportacao(tamanho_checkpoint=4)
    eventos = exportacao["eventos"]

    assert visualizar.escolher_operacao(eventos) == "op-1"
    assert visualizar.escolher_operacao(eventos, "op-2") == "op-2"
    assert visualizar.escolher_operacao(eventos, "op-9") is None
    assert visualizar.escolher_seq(eventos, exportacao["checkpoints"]) == 4
    assert visualizar.escolher_seq(eventos, [], 2) == 2


def test_deve_sair_dois_com_exportacao_invalida(tmp_path):
    entrada = tmp_path / "ledger.json"
    entrada.write_text("não é json", encoding="utf-8")
    assert visualizar.main(["--exportacao", str(entrada), "--saida", str(tmp_path / "x.html")]) == 2

    entrada.write_text('{"sem": "eventos"}', encoding="utf-8")
    assert visualizar.main(["--exportacao", str(entrada), "--saida", str(tmp_path / "x.html")]) == 2

    entrada.write_bytes(b"\xff\xfe\x00")
    assert visualizar.main(["--exportacao", str(entrada), "--saida", str(tmp_path / "x.html")]) == 2

    assert visualizar.main(["--exportacao", str(tmp_path / "ausente.json"),
                            "--saida", str(tmp_path / "x.html")]) == 2


def test_deve_gravar_pagina_e_usar_checkpoints_externos(tmp_path):
    chave, exportacao = _exportacao(quantidade=4)
    bruto = json.dumps(exportacao, ensure_ascii=False, indent=2).encode()
    entrada = tmp_path / "ledger.json"
    entrada.write_bytes(bruto)
    cp = checkpoints.emitir(exportacao["eventos"], chave, AGORA)
    arquivo_cps = tmp_path / "checkpoints.jsonl"
    arquivo_cps.write_text(json.dumps(cp, ensure_ascii=False) + "\n", encoding="utf-8")
    saida = tmp_path / "cadeia.html"

    codigo = visualizar.main(["--exportacao", str(entrada), "--checkpoints", str(arquivo_cps),
                              "--saida", str(saida)])

    assert codigo == 0
    pagina = saida.read_text(encoding="utf-8")
    assert hashlib.sha256(bruto).hexdigest() in pagina
    assert str(entrada) in pagina
    assert "prova válida" in pagina and "A raiz confere." in pagina
