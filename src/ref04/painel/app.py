"""Servidor do painel: página única (estatico/) e rotas JSON sobre o Ambiente e o Roteiro.

O painel é uma ferramenta local de demonstração: guarda as chaves privadas de todas as pessoas simuladas
e usa a credencial de administrador do banco nas ações de insider. Por isso escuta só em 127.0.0.1 por
padrão e não tem login próprio.
"""
import threading
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .ambiente import Ambiente, ErroPainel
from .roteiro import Roteiro

ESTATICO = Path(__file__).resolve().parent / "estatico"


def criar_painel(amb: Ambiente | None = None) -> FastAPI:
    amb = amb or Ambiente()
    roteiro = Roteiro(amb)
    app = FastAPI(title="REF-04 Painel", docs_url=None, redoc_url=None)
    app.state.ambiente, app.state.roteiro = amb, roteiro
    app.mount("/estatico", StaticFiles(directory=ESTATICO), name="estatico")

    def _livre():
        a = roteiro.automatico
        if a["ativo"] and not a["pausado"]:
            raise HTTPException(409, "a demo automática está em andamento: pause ou pare antes de agir à mão")

    def _erro(ex: ErroPainel):
        return HTTPException(400, str(ex))

    @app.get("/", include_in_schema=False)
    def pagina():
        return FileResponse(ESTATICO / "index.html")

    @app.get("/api/estado")
    def estado(desde: int = 0, versao: int = 0):
        with amb.trava:
            resumo = amb.resumo()
            novos = amb.registros if versao != amb.versao else amb.registros[desde:]
            return {**resumo, "registros": novos, "roteiro": roteiro.estado()}

    @app.get("/api/catalogo")
    def catalogo():
        with amb.trava:
            return amb.catalogo()

    @app.get("/api/operacoes")
    def operacoes(como: str):
        with amb.trava:
            try:
                return amb.listar_operacoes(como)
            except ErroPainel as ex:
                raise _erro(ex)

    @app.get("/api/operacoes/{id_op}")
    def operacao(id_op: str, como: str):
        with amb.trava:
            try:
                return amb.detalhar_operacao(como, id_op)
            except ErroPainel as ex:
                raise _erro(ex)

    @app.get("/api/ledger")
    def ledger():
        with amb.trava:
            return amb.ledger()

    @app.get("/api/visualizacao", response_class=HTMLResponse)
    def visualizacao():
        with amb.trava:
            try:
                return amb.pagina_visualizacao()
            except ErroPainel as ex:
                raise _erro(ex)

    @app.get("/api/previa")
    def previa(como: str, campo: str, matricula: str):
        with amb.trava:
            try:
                return amb.sinais_e_previa(como, campo, matricula)
            except ErroPainel as ex:
                raise _erro(ex)

    @app.post("/api/acoes/{nome}")
    def acao(nome: str, params: dict = Body(default_factory=dict)):
        _livre()
        try:
            reg = amb.executar(nome, params)
        except ErroPainel as ex:
            raise _erro(ex)
        if nome == "reiniciar":
            roteiro.limpar()
        return reg

    @app.post("/api/roteiro/passos/{k}")
    def passo(k: int):
        _livre()
        try:
            return roteiro.executar_passo(k)
        except ErroPainel as ex:
            raise _erro(ex)

    @app.post("/api/roteiro/proximo")
    def proximo():
        _livre()
        return roteiro.proximo() or {"estado": "fim"}

    @app.post("/api/roteiro/automatico")
    def automatico(do_inicio: bool = Body(True, embed=True), intervalo: float = Body(1.5, embed=True)):
        try:
            roteiro.iniciar_automatico(do_inicio=do_inicio, intervalo=intervalo)
        except ErroPainel as ex:
            raise HTTPException(409, str(ex))
        return roteiro.automatico

    @app.post("/api/roteiro/{comando}")
    def controlar(comando: str):
        if comando not in ("pausar", "continuar", "parar"):
            raise HTTPException(404, "comando desconhecido")
        getattr(roteiro, comando)()
        return roteiro.automatico

    @app.post("/api/modelo/preparar")
    def preparar_modelo():
        if amb.preparo_modelo["estado"] == "em_andamento":
            raise HTTPException(409, "o modelo já está sendo preparado")
        threading.Thread(target=amb.preparar_modelo, name="preparar-modelo", daemon=True).start()
        return amb.preparo_modelo

    return app
