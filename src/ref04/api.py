"""API HTTP do gateway de governança (FastAPI)."""
import os

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from . import cripto, db
from .executores import ExecutorLocal
from .modelos import AprovadorEntrada, DecisaoEntrada, SolicitacaoEntrada
from .servico import Bloqueio, NaoEncontrado, Servico
from .verificador import verificar_cadeia


def emitir_token(usuario: str, papel: str, segredo: str) -> str:
    """JWT de desenvolvimento (HS256). Em produção, viria do provedor de identidade."""
    return jwt.encode({"sub": usuario, "papel": papel}, segredo, algorithm="HS256")


def criar_app(servico: Servico, segredo_jwt: str) -> FastAPI:
    app = FastAPI(title="REF-04 Gateway de Governança",
                  description="Aprovação múltipla vinculada ao conteúdo e ledger de evidências verificável.")

    def usuario(authorization: str = Header(...)) -> dict:
        try:
            claims = jwt.decode(authorization.removeprefix("Bearer "), segredo_jwt, algorithms=["HS256"])
            return {"id": claims["sub"], "papel": claims["papel"]}
        except (jwt.PyJWTError, KeyError):
            raise HTTPException(401, "token inválido")

    @app.exception_handler(Bloqueio)
    def _bloqueio(_, b: Bloqueio):
        return JSONResponse(status_code=409, content={"bloqueado": b.motivo, "detalhe": b.detalhe})

    @app.exception_handler(NaoEncontrado)
    def _nao_encontrado(_, e: NaoEncontrado):
        return JSONResponse(status_code=404, content={"nao_encontrado": str(e)})

    @app.post("/aprovadores", status_code=201)
    def registrar_aprovador(a: AprovadorEntrada, u: dict = Depends(usuario)):
        if u["papel"] != "oficial":
            raise HTTPException(403, "somente o oficial registra aprovadores")
        servico.registrar_aprovador(a, por=u["id"])
        return {"registrado": a.id}

    @app.post("/operacoes", status_code=201)
    def criar(e: SolicitacaoEntrada, u: dict = Depends(usuario)):
        return servico.criar_operacao(e, u)

    @app.get("/operacoes/{id_op}")
    def visao_operacional(id_op: str):
        return servico.visao_operacional(id_op)

    @app.put("/operacoes/{id_op}")
    def alterar(id_op: str, e: SolicitacaoEntrada, u: dict = Depends(usuario)):
        return servico.alterar_conteudo(id_op, e, u)

    @app.post("/operacoes/{id_op}/decisoes")
    def decidir(id_op: str, d: DecisaoEntrada):
        # Autenticada pela assinatura Ed25519 do aprovador, não por token.
        return servico.registrar_decisao(id_op, d)

    @app.post("/operacoes/{id_op}/execucao")
    def executar(id_op: str, u: dict = Depends(usuario)):
        return servico.executar(id_op, u)

    @app.get("/operacoes/{id_op}/auditoria")
    def auditoria(id_op: str):
        return servico.visao_auditoria(id_op)

    @app.get("/ledger/exportacao")
    def exportacao():
        return {"chave_publica_servico": servico.chave_publica_servico, "eventos": servico.exportar_ledger()}

    @app.get("/ledger/verificacao")
    def verificacao():
        rel = verificar_cadeia(servico.exportar_ledger(), servico.chave_publica_servico)
        return {"integro": rel.integro, "eventos": rel.eventos, "problemas": rel.problemas}

    return app


def criar_app_env() -> FastAPI:
    """Fábrica usada pelo uvicorn: uvicorn ref04.api:criar_app_env --factory"""
    conn = db.conectar(os.environ["REF04_DSN"])
    chave = cripto.carregar_ou_criar(os.environ.get("REF04_CHAVE_SERVICO", "chaves/servico.key"))
    servico = Servico(conn, chave, ExecutorLocal(), audiencia=os.environ.get("REF04_AUDIENCIA", "ref04-gateway"))
    return criar_app(servico, os.environ["REF04_JWT_SECRET"])
