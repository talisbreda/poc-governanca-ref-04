"""Cenários de falha: entradas incompatíveis e manipulação são recusadas sem quebrar o serviço."""
import uuid
from datetime import timedelta

import pytest

from ref04.ledger import Ledger
from ref04.operacao import Operacao
from ref04.tempo import iso


def test_deve_recusar_evento_sem_os_campos_da_politica_atual(amb):
    id_op = str(uuid.uuid4())
    with amb.conn.transaction():
        amb.servico.ledger.anexar(amb.conn, "operacao_criada", id_op, {
            "hash_solicitacao": "a" * 64, "hash_alvo": "b" * 64, "ref_alvo": "c" * 32,
            "tipo_operacao": "retificacao", "campos": ["registrado.nome"], "solicitante_id": "carla",
            "solicitante_papel": "escrevente", "prazo": iso(amb.relogio() + timedelta(days=7)),
            "versao_politica": "piso-v2", "quorum_exigido": 2, "papeis_permitidos": ["oficial", "substituto"],
            "regras_acionadas": ["OP-02: retificação de atributo de identidade exige 2 aprovações"]})

    with pytest.raises(LookupError):
        Operacao.reconstruir(id_op, Ledger.eventos(amb.conn, id_op))
