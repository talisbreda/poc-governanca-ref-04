import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ref04 import checkpoints, cripto, db
from ref04.api import criar_app, emitir_token
from ref04.bootstrap import aplicar as bootstrap
from ref04.carga import carregar
from ref04.executores import ExecutorLocal
from ref04.fontes import FonteSnapshot
from ref04.modelos import AprovadorEntrada
from ref04.servico import Servico

DSN_ADMIN = os.environ.get("REF04_DSN_ADMIN_TESTE", "postgresql://postgres:postgres@localhost/ref04_test")
DSN_APP = os.environ.get("REF04_DSN_TESTE", "postgresql://ref04_app:ref04@localhost/ref04_test")
SEGREDO = "segredo-de-teste"
RAIZ = Path(__file__).resolve().parents[1]
NASC_1 = "11111101552026100001200000000011"
NASC_2 = "11111101552026100001200000000022"
SERVENTIA = "6ebd7bfa-0bbf-43a8-831e-7d8eb37915e1"   # dona dos atos do snapshot de exemplo
OUTRA_SERVENTIA = "serventia-outra"
# Aprovadores iniciais: id -> (papel, serventia)
APROVADORES = {"ana": ("oficial", SERVENTIA), "bruno": ("substituto", SERVENTIA), "edu": ("substituto", SERVENTIA),
               "carla": ("escrevente", SERVENTIA), "davi": ("oficial", OUTRA_SERVENTIA),
               "rui": ("registrador_externo", "externa")}


class Relogio:
    def __init__(self):
        self.t = datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def avancar(self, **kw):
        self.t += timedelta(**kw)


class Ambiente:
    """Serviço real sobre Postgres real, com relógio controlável e aprovadores do bootstrap."""

    def __init__(self, tmp_path):
        db.aplicar_esquema(DSN_ADMIN, recriar=True)
        self.conn = db.conectar(DSN_APP)
        carregar(self.conn, FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json"))
        self.relogio = Relogio()
        self.chave_hmac = os.urandom(32)
        self.repositorio = checkpoints.Repositorio(tmp_path / "checkpoints")
        self.servico = Servico(self.conn, cripto.gerar_chave(), ExecutorLocal(), chave_hmac=self.chave_hmac,
                               repositorio_checkpoints=self.repositorio, relogio=self.relogio)
        app = self.app = criar_app(self.servico, SEGREDO)
        self.http = TestClient(app, headers=self.token("ana", "oficial"))   # padrão: oficial da titular
        self.anonimo = TestClient(app)
        self.chaves = {uid: cripto.gerar_chave() for uid in APROVADORES}
        bootstrap(self.conn, self.servico.ledger, [
            AprovadorEntrada(id=uid, nome=uid.title(), papel=papel, serventia=serventia,
                             chave_publica=cripto.publica_b64(self.chaves[uid]))
            for uid, (papel, serventia) in APROVADORES.items()])

    def token(self, usuario, papel, serventia=SERVENTIA):
        if papel == "registrador_externo":
            serventia = None
        return {"Authorization": f"Bearer {emitir_token(usuario, papel, SEGREDO, serventia)}"}

    def criar(self, solicitante="carla", papel="escrevente", **corpo):
        base = {"tipo_operacao": "retificacao", "matricula": NASC_1,
                "alteracoes": [{"campo": "registrado.naturalidade", "valor_novo": "Florianopolis/SC"}],
                "finalidade": "corrigir erro material de digitação", "justificativa": "DNV indica Florianopolis/SC"}
        base.update(corpo)
        r = self.http.post("/operacoes", json=base, headers=self.token(solicitante, papel))
        assert r.status_code == 201, r.text
        return r.json()

    def decidir(self, id_op, aprovador, decisao="aprova", validade_min=60):
        from ref04.cli import decidir
        return decidir(self.http, id_op, aprovador, self.chaves[aprovador], decisao, validade_min, agora=self.relogio())

    def executar(self, id_op, usuario="carla", papel="escrevente"):
        return self.http.post(f"/operacoes/{id_op}/execucao", headers=self.token(usuario, papel))

    def verificacao(self):
        return self.http.get("/ledger/verificacao").json()

    def admin(self):
        return db.conectar(DSN_ADMIN)

    def fechar(self):
        self.conn.close()


@pytest.fixture
def amb(tmp_path):
    a = Ambiente(tmp_path)
    yield a
    a.fechar()
