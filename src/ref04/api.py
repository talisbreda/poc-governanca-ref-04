"""API HTTP do gateway de governança (FastAPI)."""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from . import checkpoints, cripto, db
from .executores import ExecutorLocal
from .ia.modelo import ModeloRisco
from .modelos import CadastroEntrada, DecisaoEntrada, SolicitacaoEntrada
from .servico import AgendadorCheckpoints, Bloqueio, NaoEncontrado, Proibido, Servico
from .verificador import verificar_cadeia

log = logging.getLogger(__name__)


def emitir_token(usuario: str, papel: str, segredo: str, serventia: str | None = None) -> str:
    """JWT de desenvolvimento (HS256). Em produção, viria do provedor de identidade.
    O registrador externo não pertence a uma serventia e recebe token sem a claim `serventia`."""
    claims = {"sub": usuario, "papel": papel}
    if serventia:
        claims["serventia"] = serventia
    return jwt.encode(claims, segredo, algorithm="HS256")


def usuario_do_token(token: str, segredo: str) -> dict:
    """Decodifica o JWT. Levanta jwt.PyJWTError ou KeyError se o token for inválido."""
    claims = jwt.decode(token, segredo, algorithms=["HS256"])
    return {"id": claims["sub"], "papel": claims["papel"], "serventia": claims.get("serventia")}


def criar_app(servico: Servico, segredo_jwt: str, agendador: AgendadorCheckpoints | None = None) -> FastAPI:
    @asynccontextmanager
    async def ciclo(_app):
        if agendador is not None:
            agendador.iniciar()
        try:
            yield
        finally:
            if agendador is not None:
                agendador.parar()

    app = FastAPI(title="REF-04 Gateway de Governança",
                  description="Aprovação múltipla vinculada ao conteúdo e ledger de evidências verificável.",
                  lifespan=ciclo)

    def usuario(authorization: str | None = Header(None)) -> dict:
        if not authorization:
            raise HTTPException(401, "token ausente")
        try:
            return usuario_do_token(authorization.removeprefix("Bearer "), segredo_jwt)
        except (jwt.PyJWTError, KeyError):
            raise HTTPException(401, "token inválido")

    @app.exception_handler(Bloqueio)
    def _bloqueio(_, b: Bloqueio):
        return JSONResponse(status_code=409, content={"bloqueado": b.motivo, "detalhe": b.detalhe})

    @app.exception_handler(Proibido)
    def _proibido(_, e: Proibido):
        return JSONResponse(status_code=403, content={"proibido": "sem acesso a esta operação"})

    @app.exception_handler(NaoEncontrado)
    def _nao_encontrado(_, e: NaoEncontrado):
        return JSONResponse(status_code=404, content={"nao_encontrado": str(e)})

    @app.post("/aprovadores", status_code=201)
    def cadastrar_aprovador(c: CadastroEntrada, u: dict = Depends(usuario)):
        # Autorizado pelos endossos assinados (OP-05), não pelo papel de quem submete.
        return servico.cadastrar_aprovador(c, submetido_por=u["id"])

    @app.post("/operacoes", status_code=201)
    def criar(e: SolicitacaoEntrada, u: dict = Depends(usuario)):
        return servico.criar_operacao(e, u)

    @app.get("/operacoes/{id_op}")
    def visao_operacional(id_op: str, u: dict = Depends(usuario)):
        return servico.visao_operacional(id_op, u)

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
    def auditoria(id_op: str, u: dict = Depends(usuario)):
        return servico.visao_auditoria(id_op, u)

    # Públicas: o ledger guarda só hashes e metadados, sem dados pessoais (verificação independente).
    @app.get("/ledger/exportacao")
    def exportacao():
        return {"chave_publica_servico": servico.chave_publica_servico, "eventos": servico.exportar_ledger(),
                "checkpoints": servico.listar_checkpoints()}

    @app.get("/ledger/checkpoints")
    def listar_checkpoints():
        return servico.listar_checkpoints()

    @app.post("/ledger/checkpoints", status_code=201)
    def emitir_checkpoint(u: dict = Depends(usuario)):
        if u["papel"] not in ("oficial", "registrador_externo"):
            raise HTTPException(403, "somente oficial ou registrador externo emite checkpoint")
        return servico.emitir_checkpoint()

    @app.get("/ledger/provas/{seq}")
    def prova_inclusao(seq: int, tamanho: int | None = None):
        return servico.prova_inclusao(seq, tamanho)

    @app.get("/ledger/verificacao")
    def verificacao():
        rel = verificar_cadeia(servico.exportar_ledger(), servico.chave_publica_servico, servico.listar_checkpoints())
        return {"integro": rel.integro, "eventos": rel.eventos, "problemas": rel.problemas}

    return app


def _intervalo_checkpoint() -> int:
    bruto = os.environ.get("REF04_INTERVALO_CHECKPOINT", "300")
    try:
        valor = int(bruto)
    except ValueError:
        log.warning("REF04_INTERVALO_CHECKPOINT inválido (%r): usando 300 segundos", bruto)
        return 300
    if valor < 0:
        log.warning("REF04_INTERVALO_CHECKPOINT negativo (%s): usando 300 segundos", valor)
        return 300
    return valor


def repositorio_de_checkpoints(env=None):
    """Repositório de checkpoints do servidor, com testemunha quando REF04_DIR_TESTEMUNHA está definida."""
    env = os.environ if env is None else env
    servidor = env.get("REF04_DIR_CHECKPOINTS") or "checkpoints"
    testemunha = (env.get("REF04_DIR_TESTEMUNHA") or "").strip()
    principal = checkpoints.Repositorio(servidor)
    if not testemunha:
        return principal
    if Path(testemunha).resolve() == Path(servidor).resolve():
        log.warning("REF04_DIR_TESTEMUNHA aponta para o mesmo diretório dos checkpoints (%s): "
                    "o serviço sobe sem testemunha", servidor)
        return principal
    return checkpoints.RepositorioComTestemunha(principal, checkpoints.Repositorio(testemunha))


def criar_app_env() -> FastAPI:
    """Fábrica usada pelo uvicorn: uvicorn ref04.api:criar_app_env --factory"""
    conn = db.conectar(os.environ["REF04_DSN"])
    chave = cripto.carregar_ou_criar(os.environ.get("REF04_CHAVE_SERVICO", "chaves/servico.key"))
    chave_hmac = cripto.carregar_ou_criar_segredo(os.environ.get("REF04_CHAVE_HMAC", "chaves/hmac.key"))
    repositorio = repositorio_de_checkpoints()
    caminho_modelo_pub = os.environ.get("REF04_CHAVE_MODELO", "chaves/modelo.pub")
    chave_modelo = (cripto.carregar_publica_b64(caminho_modelo_pub)
                    if os.path.exists(caminho_modelo_pub) else None)
    if chave_modelo is None:
        log.warning("chave pública do modelo ausente em %s: o serviço sobe com o piso", caminho_modelo_pub)
    modelo = ModeloRisco.carregar(os.environ.get("REF04_MODELO", "modelos"), chave_modelo)
    audiencia = os.environ.get("REF04_AUDIENCIA", "ref04-gateway")
    servico = Servico(conn, chave, ExecutorLocal(), chave_hmac=chave_hmac, repositorio_checkpoints=repositorio,
                      modelo_risco=modelo, audiencia=audiencia)
    agendador = None
    intervalo = _intervalo_checkpoint()
    if intervalo > 0:
        conn_checkpoints = db.conectar(os.environ["REF04_DSN"])
        servico_checkpoints = Servico(conn_checkpoints, chave, ExecutorLocal(), chave_hmac=chave_hmac,
                                      repositorio_checkpoints=repositorio, audiencia=audiencia)
        agendador = AgendadorCheckpoints(servico_checkpoints, intervalo, fechar=conn_checkpoints.close)
    return criar_app(servico, os.environ["REF04_JWT_SECRET"], agendador)
