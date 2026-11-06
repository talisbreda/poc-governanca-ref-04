"""Checkpoint periódico: emissão por tempo, deduplicação, falha e parada limpa."""
import logging
import threading
import time

import pytest

from ref04 import checkpoints
from ref04.api import _intervalo_checkpoint
from ref04.ledger import Ledger
from ref04.servico import AgendadorCheckpoints


def test_deve_emitir_checkpoint_periodico_quando_o_intervalo_passa_e_o_ledger_mudou(amb):
    amb.criar()
    primeiro = amb.servico.emitir_checkpoint_se_necessario(300)

    amb.relogio.avancar(seconds=100)
    amb.criar()
    assert amb.servico.emitir_checkpoint_se_necessario(300) is None

    amb.relogio.avancar(seconds=200)
    segundo = amb.servico.emitir_checkpoint_se_necessario(300)

    assert primeiro is not None and segundo is not None
    assert segundo["tamanho"] > primeiro["tamanho"]


def test_nao_deve_emitir_checkpoint_periodico_quando_nada_mudou(amb):
    amb.criar()
    assert amb.servico.emitir_checkpoint_se_necessario(300) is not None

    amb.relogio.avancar(seconds=1000)

    assert amb.servico.emitir_checkpoint_se_necessario(300) is None


def test_nao_deve_emitir_checkpoint_periodico_quando_o_intervalo_e_zero(amb):
    amb.criar()

    assert amb.servico.emitir_checkpoint_se_necessario(0) is None
    assert amb.repositorio.listar() == []


def test_deve_evitar_checkpoint_duplicado_quando_o_tamanho_e_a_raiz_sao_iguais(amb):
    amb.criar()
    cp = checkpoints.emitir(Ledger.eventos(amb.conn), amb.servico.chave_servico, amb.relogio())

    assert amb.repositorio.gravar_se_novo(cp) is True
    assert amb.repositorio.gravar_se_novo(cp) is False
    assert len(amb.repositorio.listar()) == 1


def test_deve_registrar_falha_do_checkpoint_periodico_sem_encerrar_o_agendador(caplog):
    class ServicoComFalha:
        def __init__(self):
            self.chamadas = 0
            self.duas = threading.Event()

        def emitir_checkpoint_se_necessario(self, intervalo_s):
            self.chamadas += 1
            if self.chamadas >= 2:
                self.duas.set()
            raise RuntimeError("falha simulada")

    falso = ServicoComFalha()
    agendador = AgendadorCheckpoints(falso, 0.01)

    with caplog.at_level(logging.ERROR):
        agendador.iniciar()
        assert falso.duas.wait(2)
        agendador.parar()

    assert falso.chamadas >= 2
    assert "falha no checkpoint periódico" in caplog.text


def test_deve_parar_o_agendador_no_shutdown():
    class ServicoContador:
        def __init__(self):
            self.chamadas = 0

        def emitir_checkpoint_se_necessario(self, intervalo_s):
            self.chamadas += 1

    falso = ServicoContador()
    agendador = AgendadorCheckpoints(falso, 0.01)
    agendador.iniciar()

    agendador.parar()
    paradas = falso.chamadas
    time.sleep(0.05)

    assert agendador._thread is not None and not agendador._thread.is_alive()
    assert falso.chamadas == paradas


@pytest.mark.parametrize("valor", ["abc", "-5"])
def test_deve_usar_300_quando_o_intervalo_e_invalido(monkeypatch, caplog, valor):
    monkeypatch.setenv("REF04_INTERVALO_CHECKPOINT", valor)

    with caplog.at_level(logging.WARNING):
        assert _intervalo_checkpoint() == 300

    assert "usando 300" in caplog.text


def test_deve_iniciar_e_parar_o_agendador_no_lifespan(amb):
    from fastapi.testclient import TestClient

    from ref04.api import criar_app

    class AgendadorFalso:
        def __init__(self):
            self.iniciado = 0
            self.parado = 0

        def iniciar(self):
            self.iniciado += 1

        def parar(self):
            self.parado += 1

    falso = AgendadorFalso()
    app = criar_app(amb.servico, "segredo-qualquer", agendador=falso)

    with TestClient(app) as cliente:
        assert cliente.get("/ledger/verificacao").status_code == 200

    assert falso.iniciado == 1 and falso.parado == 1
