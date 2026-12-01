"""Ambiente simulado do painel: o gateway real (rotas FastAPI e Postgres) com pessoas, chaves e relógio.

Cada ação do painel passa pelas mesmas rotas HTTP que a CLI e o curl usam, com o token da pessoa
escolhida. As chaves privadas dos aprovadores ficam na memória do painel, que faz o papel da máquina
de cada pessoa: antes de assinar, o painel confere localmente os hashes, como a CLI do aprovador.

As ações de insider usam a conexão de administrador do banco e o sistema de arquivos, como alguém que
controla o servidor. As de auditor usam só as rotas públicas e a cópia da testemunha, lida direto do
diretório dela.
"""
import hashlib
import importlib.util
import inspect
import json
import logging
import os
import secrets
import shutil
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from fastapi.testclient import TestClient

from .. import checkpoints, cripto, db, politica
from ..api import criar_app, emitir_token
from ..bootstrap import aplicar as bootstrap
from ..canonico import hash_canonico
from ..carga import carregar
from ..cli import ConteudoNaoConfere, assinar_envelope, construir_endosso, construir_envelope
from ..executores import ExecutorLocal
from ..fontes import FonteSnapshot
from ..ia.modelo import ModeloRisco
from ..modelos import AprovadorEntrada
from ..servico import FUSO_LOCAL, Servico
from ..tempo import agora_utc, iso
from ..verificador import unir_fontes, verificar_cadeia, verificar_prova

log = logging.getLogger(__name__)

RAIZ = Path(__file__).resolve().parents[3]
SERVENTIA = "6ebd7bfa-0bbf-43a8-831e-7d8eb37915e1"   # dona dos atos do snapshot de exemplo
NASC = "11111101552026100001200000000011"
NASC_2 = "11111101552026100001200000000022"
GENITOR = "genitor[b1000000-0000-4000-8000-000000000002].nome"
INICIO = datetime(2026, 11, 6, 13, 0, tzinfo=timezone.utc)   # 10:00 em Brasília, o mesmo início da demo
EQUIPE = {"ana": ("Ana", "oficial", SERVENTIA), "bruno": ("Bruno", "substituto", SERVENTIA),
          "carla": ("Carla", "escrevente", SERVENTIA), "rui": ("Rui", "registrador_externo", "externa")}
FINALIDADE = "corrigir erro material"
JUSTIFICATIVA = "documento de origem diverge do assento"
INTERVALO_PERIODICO = 300


class ErroPainel(Exception):
    """Pedido que o painel não consegue montar (operação desconhecida, parâmetro faltando)."""


@dataclass
class Config:
    dsn_admin: str = "postgresql://postgres:postgres@localhost/ref04_painel"
    dsn_app: str = "postgresql://ref04_app:ref04@localhost/ref04_painel"
    dir_trabalho: Path = RAIZ / "exportado" / "painel"
    snapshot: Path = RAIZ / "dados" / "snapshot_exemplo.json"
    modelo: Path = RAIZ / "modelos"
    chave_modelo: Path = RAIZ / "chaves" / "modelo.pub"

    @classmethod
    def do_ambiente(cls, env=None) -> "Config":
        env = os.environ if env is None else env
        c = cls()
        c.dsn_admin = env.get("REF04_PAINEL_DSN_ADMIN", c.dsn_admin)
        c.dsn_app = env.get("REF04_PAINEL_DSN", c.dsn_app)
        for campo, var in (("dir_trabalho", "REF04_PAINEL_DIR"), ("modelo", "REF04_MODELO"),
                           ("chave_modelo", "REF04_CHAVE_MODELO")):
            if env.get(var):
                setattr(c, campo, Path(env[var]))
        return c


class Relogio:
    """Relógio simulado: anda junto com o relógio real a partir de um início e só avança."""

    def __init__(self, inicio: datetime, fonte=agora_utc):
        self._fonte = fonte
        self._desvio = inicio - fonte()

    def __call__(self) -> datetime:
        return self._fonte() + self._desvio

    def avancar(self, **kw):
        if timedelta(**kw) < timedelta(0):
            raise ErroPainel("o relógio do painel só avança")
        self._desvio += timedelta(**kw)

    def proxima_hora_local(self, hora: int) -> datetime:
        """Próximo instante em que o relógio de Brasília marca HORA:00 (hoje ou amanhã)."""
        local = self().astimezone(FUSO_LOCAL)
        alvo = local.replace(hour=hora, minute=0, second=0, microsecond=0)
        if alvo <= local:
            alvo += timedelta(days=1)
        return alvo.astimezone(timezone.utc)

    def ajustar(self, t: datetime):
        agora = self()
        if t < agora:
            raise ErroPainel("o relógio do painel só avança")
        self._desvio += t - agora


def carregar_modelo(diretorio: Path, chave_publica: Path) -> ModeloRisco | None:
    publica = cripto.carregar_publica_b64(chave_publica) if Path(chave_publica).exists() else None
    return ModeloRisco.carregar(diretorio, publica)


def _script(nome: str):
    """Carrega um módulo de scripts/ (visualizar, preparar_modelo) sem duplicar o código no pacote."""
    caminho = RAIZ / "scripts" / f"{nome}.py"
    if not caminho.exists():
        raise ErroPainel(f"scripts/{nome}.py não encontrado em {RAIZ}")
    spec = importlib.util.spec_from_file_location(f"painel_{nome}", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _curto(valor, n=12) -> str:
    texto = str(valor or "")
    return texto[:n] + "…" if len(texto) > n else texto


def campos_do_ato(ato: dict) -> list[dict]:
    """Campos retificáveis do ato, no formato de caminho de registro.py, com valor atual e nível do piso."""
    campos = []
    for p in ato.get("participantes", []):
        papel = p.get("papel")
        prefixo = {"registrando": "registrado", "falecido": "falecido", "natimorto": "natimorto"}.get(papel)
        base = prefixo if prefixo else f"{papel}[{p.get('id_pessoa')}]"
        for attr, valor in (p.get("dados_declarados") or {}).items():
            campos.append((f"{base}.{attr}", valor))
    for chave, bloco in ato.items():
        if chave.startswith("dados_") and isinstance(bloco, dict):
            campos.extend((f"{chave}.{attr}", valor) for attr, valor in bloco.items())
    saida = []
    for caminho, valor in campos:
        codigo = politica.codigo_do_campo(caminho)
        saida.append({"campo": caminho, "valor_atual": valor, "codigo": codigo,
                      "nivel": politica.CATALOGO[codigo]["nivel"]})
    return saida


@dataclass
class Pessoa:
    id: str
    nome: str
    papel: str
    serventia: str
    chave: object = field(repr=False)

    def publica(self) -> dict:
        return {"id": self.id, "nome": self.nome, "papel": self.papel, "serventia": self.serventia,
                "chave_publica": cripto.publica_b64(self.chave)}


class Ambiente:
    """Gateway real em processo, sobre um banco próprio (ref04_painel), com as pessoas da demo."""

    def __init__(self, config: Config | None = None, fonte_relogio=agora_utc):
        self.config = config or Config.do_ambiente()
        self.trava = threading.RLock()
        self._fonte_relogio = fonte_relogio
        self.conn = None
        self.modelo = carregar_modelo(self.config.modelo, self.config.chave_modelo)
        self.preparo_modelo = {"estado": "ocioso", "mensagem": ""}
        self.reiniciar_ambiente()

    # ---------- montagem ----------
    def _garantir_banco(self):
        base, nome = self.config.dsn_admin.rsplit("/", 1)
        with psycopg.connect(base + "/postgres", autocommit=True) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nome,)).fetchone():
                c.execute(f'CREATE DATABASE "{nome}"')

    def reiniciar_ambiente(self):
        """Banco, checkpoints, testemunha, chaves e relógio novos; o registro de atividades recomeça."""
        with self.trava:
            if self.conn is not None:
                self.conn.close()
            self._garantir_banco()
            db.aplicar_esquema(self.config.dsn_admin, recriar=True)
            self.conn = db.conectar(self.config.dsn_app)
            carregar(self.conn, FonteSnapshot(self.config.snapshot))
            self.dir_checkpoints = self.config.dir_trabalho / "checkpoints"
            self.dir_testemunha = self.config.dir_trabalho / "testemunha"
            for d in (self.dir_checkpoints, self.dir_testemunha):
                shutil.rmtree(d, ignore_errors=True)
            self.repositorio = checkpoints.RepositorioComTestemunha(checkpoints.Repositorio(self.dir_checkpoints),
                                                                    checkpoints.Repositorio(self.dir_testemunha))
            self.relogio = Relogio(INICIO, self._fonte_relogio)
            self.segredo = secrets.token_hex(16)
            self.servico = Servico(self.conn, cripto.gerar_chave(), ExecutorLocal(), chave_hmac=os.urandom(32),
                                   repositorio_checkpoints=self.repositorio, relogio=self.relogio)
            self.http = TestClient(criar_app(self.servico, self.segredo))
            self.pessoas = {u: Pessoa(u, nome, papel, serv, cripto.gerar_chave())
                            for u, (nome, papel, serv) in EQUIPE.items()}
            bootstrap(self.conn, self.servico.ledger, [AprovadorEntrada(**p.publica()) for p in self.pessoas.values()])
            self.operacoes: list[str] = []
            self.visoes_guardadas: dict[tuple[str, str], dict] = {}
            self.campos_antes: dict[str, list[dict]] = {}   # valores do ato logo antes de cada execução
            self.propostas: dict[str, dict] = {}
            self.registros: list[dict] = []
            self.versao = getattr(self, "versao", 0) + 1   # o navegador descarta o que tinha do ambiente anterior

    @property
    def ia_ligada(self) -> bool:
        return self.servico.modelo_risco is not None

    # ---------- HTTP com identidade ----------
    def pessoa(self, como: str) -> Pessoa:
        if como not in self.pessoas:
            raise ErroPainel(f"pessoa desconhecida: {como}")
        return self.pessoas[como]

    def cabecalho(self, como: str | None) -> dict:
        if not como:
            return {}
        p = self.pessoa(como)
        serventia = None if p.papel == "registrador_externo" else p.serventia
        return {"Authorization": f"Bearer {emitir_token(p.id, p.papel, self.segredo, serventia)}"}

    def _http(self, metodo: str, caminho: str, como: str | None = None, corpo=None):
        requisicao = {"metodo": metodo, "caminho": caminho, "token_de": como}
        if corpo is not None:
            requisicao["corpo"] = corpo
        r = self.http.request(metodo, caminho, json=corpo, headers=self.cabecalho(como))
        return r, requisicao

    # ---------- registro de atividades ----------
    def _ultimo_seq(self) -> int:
        return self.conn.execute("SELECT coalesce(max(seq), 0) AS n FROM eventos").fetchone()["n"]

    def _eventos_desde(self, seq: int) -> list[dict]:
        linhas = self.conn.execute(
            "SELECT seq, tipo, id_operacao::text AS id_operacao, payload ->> 'motivo' AS motivo FROM eventos"
            " WHERE seq > %s ORDER BY seq", (seq,)).fetchall()
        return [dict(linha) for linha in linhas]

    def acoes(self) -> dict:
        return {nome[5:]: getattr(self, nome) for nome in dir(self) if nome.startswith("acao_")}

    def executar(self, nome: str, params: dict | None = None, titulo: str | None = None) -> dict:
        """Executa uma ação do painel e grava o resultado no registro de atividades."""
        params = dict(params or {})
        with self.trava:
            funcao = self.acoes().get(nome)
            if funcao is None:
                raise ErroPainel(f"ação desconhecida: {nome}")
            try:
                inspect.signature(funcao).bind(**params)
            except TypeError as ex:
                raise ErroPainel(f"parâmetros inválidos para {nome}: {ex}")
            antes = self._ultimo_seq()
            try:
                reg = funcao(**params)
            except ErroPainel as ex:
                reg = {"resultado": "erro", "desfecho": "erro", "resumo": str(ex)}
            if nome == "reiniciar":
                antes = 0
            reg.setdefault("ator", params.get("como") or "sistema")
            reg.setdefault("titulo", nome)
            if titulo:
                reg["titulo"] = titulo
            reg.update(acao=nome, params=params, n=len(self.registros) + 1, momento=iso(self.relogio()),
                       hora_local=self.relogio().astimezone(FUSO_LOCAL).strftime("%d/%m %H:%M"),
                       eventos_novos=self._eventos_desde(antes))
            for chave in ("requisicao", "status", "resposta", "detalhes", "operacao"):
                reg.setdefault(chave, [] if chave == "detalhes" else None)
            self.registros.append(reg)
            return reg

    def anotar(self, titulo: str, resumo: str, desfecho: str = "nota", detalhes: list | None = None) -> dict:
        """Linha informativa no registro de atividades, sem ação sobre o gateway."""
        with self.trava:
            reg = {"titulo": titulo, "ator": "sistema", "resultado": "info", "desfecho": desfecho, "resumo": resumo,
                   "acao": "nota", "params": {}, "n": len(self.registros) + 1, "momento": iso(self.relogio()),
                   "hora_local": self.relogio().astimezone(FUSO_LOCAL).strftime("%d/%m %H:%M"),
                   "eventos_novos": [], "requisicao": None, "status": None, "resposta": None,
                   "detalhes": detalhes or [], "operacao": None}
            self.registros.append(reg)
            return reg

    @staticmethod
    def _de_resposta(r, requisicao: dict, titulo: str, ator: str, operacao: str | None = None) -> dict:
        """Classifica a resposta da API: aceita, bloqueada por regra (409), negada (403) ou erro."""
        try:
            corpo = r.json()
        except ValueError:
            corpo = {"texto": r.text}
        reg = {"titulo": titulo, "ator": ator, "requisicao": requisicao, "status": r.status_code,
               "resposta": corpo, "operacao": operacao, "detalhes": []}
        if r.status_code == 409:
            reg.update(resultado="bloqueado", desfecho=corpo.get("bloqueado"),
                       resumo=f"BLOQUEADO ({corpo.get('bloqueado')})")
            if corpo.get("detalhe"):
                reg["detalhes"].append(corpo["detalhe"])
        elif r.status_code == 403:
            reg.update(resultado="bloqueado", desfecho="sem_acesso", resumo="NEGADO (sem acesso a esta operação)")
        elif r.status_code >= 400:
            detalhe = corpo.get("detail") if isinstance(corpo, dict) else None
            if isinstance(detalhe, list):
                detalhe = "; ".join(f"{'.'.join(map(str, d.get('loc', [])[1:]))}: {d.get('msg')}" for d in detalhe)
            reg.update(resultado="erro", desfecho=f"http_{r.status_code}",
                       resumo=f"ERRO {r.status_code}: {detalhe or corpo}")
        elif isinstance(corpo, dict) and "registrado" in corpo:
            reg.update(resultado="ok", desfecho="cadastrado", resumo=f"cadastrado: {corpo['registrado']}")
        elif isinstance(corpo, dict) and "estado" in corpo:
            reg.update(resultado="ok", desfecho=corpo["estado"], operacao=corpo.get("id_operacao") or operacao,
                       resumo=f"estado={corpo['estado']} aprovações={corpo.get('aprovacoes')}/"
                              f"{corpo.get('quorum_exigido')}")
        else:
            reg.update(resultado="ok", desfecho="ok", resumo=f"HTTP {r.status_code}")
        return reg

    # ---------- solicitante ----------
    def _corpo_pedido(self, tipo_operacao, matricula, alteracoes, finalidade, justificativa) -> dict:
        return {"tipo_operacao": tipo_operacao, "matricula": matricula, "alteracoes": alteracoes,
                "finalidade": finalidade, "justificativa": justificativa}

    @staticmethod
    def _alteracoes(campo, valor, alteracoes) -> list[dict]:
        if alteracoes is not None:
            return alteracoes
        return [{"campo": campo, "valor_novo": valor}] if campo else []

    def acao_criar(self, como: str, campo: str | None = None, valor=None, matricula: str = NASC,
                   tipo_operacao: str = "retificacao", alteracoes: list | None = None,
                   finalidade: str = FINALIDADE, justificativa: str = JUSTIFICATIVA) -> dict:
        """Pede uma operação (retificação ou cancelamento) sobre um ato."""
        corpo = self._corpo_pedido(tipo_operacao, matricula, self._alteracoes(campo, valor, alteracoes),
                                   finalidade, justificativa)
        r, req = self._http("POST", "/operacoes", como, corpo)
        alvo = f"{campo} = {valor!r}" if campo else tipo_operacao
        reg = self._de_resposta(r, req, f"{como} pede {alvo}", como)
        if r.status_code == 201:
            v = r.json()
            self.operacoes.append(v["id_operacao"])
            reg["operacao"] = v["id_operacao"]
            reg["resumo"] += f"  {v['codigo_operacao']}: nível {v['nivel_piso']} -> {v['nivel_final']}"
            reg["detalhes"] = self._detalhes_criacao(v)
        return reg

    @staticmethod
    def _detalhes_criacao(v: dict) -> list[str]:
        linhas = ["regras: " + " | ".join(v["justificativa_quorum"]),
                  "vagas pendentes: " + ", ".join(v["vagas_pendentes"])]
        ia = v.get("ia") or {}
        if ia.get("aplicada"):
            linhas.append(f"IA {ia.get('versao_modelo')}: sugestão {ia.get('sugestao')}, probabilidades "
                          f"{ia.get('probabilidades')}, sinais {ia.get('sinais')}")
            if ia.get("explicacao"):
                linhas.append("explicação no ledger: " + ", ".join(
                    f"{c['atributo']} (+{c['contribuicao']})" for c in ia["explicacao"]))
        return linhas

    def _visao(self, como: str, operacao: str):
        return self._http("GET", f"/operacoes/{operacao}", como)

    def acao_alterar(self, como: str, operacao: str, valor=None, campo: str | None = None,
                     alteracoes: list | None = None) -> dict:
        """O solicitante troca o valor pedido; as aprovações anteriores deixam de valer."""
        r, req = self._visao(como, operacao)
        if r.status_code != 200:
            return self._de_resposta(r, req, f"{como} tenta alterar a operação {_curto(operacao, 8)}", como, operacao)
        conteudo = r.json()["conteudo"]
        if alteracoes is None:
            campo = campo or (conteudo["alteracoes"][0]["campo"] if conteudo["alteracoes"] else None)
            alteracoes = self._alteracoes(campo, valor, None)
        corpo = self._corpo_pedido(conteudo["tipo_operacao"], conteudo["matricula"], alteracoes,
                                   conteudo["finalidade"], conteudo["justificativa"])
        r, req = self._http("PUT", f"/operacoes/{operacao}", como, corpo)
        return self._de_resposta(r, req, f"{como} troca o valor para {valor!r}", como, operacao)

    def acao_executar(self, como: str, operacao: str) -> dict:
        """Pede a execução: o serviço reconfere conteúdo, aprovações e ato antes de aplicar."""
        antes, _ = self._visao(como, operacao)
        r, req = self._http("POST", f"/operacoes/{operacao}/execucao", como)
        if r.status_code == 200 and antes.status_code == 200:
            self.campos_antes[operacao] = campos_do_ato(antes.json()["alvo"])
        return self._de_resposta(r, req, f"{como} pede a execução", como, operacao)

    # ---------- aprovador ----------
    def acao_revisar(self, como: str, operacao: str) -> dict:
        """Como `ref04-aprovador revisar`: baixa a operação e confere os hashes localmente."""
        r, req = self._visao(como, operacao)
        reg = self._de_resposta(r, req, f"{como} revisa a operação", como, operacao)
        if r.status_code == 200:
            v = r.json()
            try:
                construir_envelope(v, como)
                reg.update(resultado="info", desfecho="hashes_conferem",
                           resumo=f"hashes conferidos localmente: OK (estado {v['estado']})")
            except ConteudoNaoConfere as ex:
                reg.update(resultado="bloqueado", desfecho="hash_nao_confere", resumo=f"NÃO CONFERE: {ex}")
            reg["detalhes"] = [f"{a['campo']} -> {a['valor_novo']!r}" for a in v["conteudo"]["alteracoes"]] + [
                f"hash da solicitação: {v['hash_solicitacao']}"]
        return reg

    def _assinar_e_enviar(self, como: str, visao: dict, decisao: str, titulo: str, operacao: str) -> dict:
        p = self.pessoa(como)
        try:
            envelope = construir_envelope(visao, p.id, decisao, agora=self.relogio())
        except ConteudoNaoConfere as ex:
            return {"titulo": titulo, "ator": como, "resultado": "bloqueado", "desfecho": "nao_assinado",
                    "resumo": f"NÃO ASSINADO: {ex}", "operacao": operacao,
                    "detalhes": ["a chave do aprovador recusou assinar: nada foi enviado ao serviço"]}
        corpo = assinar_envelope(envelope, p.chave)
        r, req = self._http("POST", f"/operacoes/{operacao}/decisoes", None, corpo)
        return self._de_resposta(r, req, titulo, como, operacao)

    def acao_decidir(self, como: str, operacao: str, decisao: str = "aprova") -> dict:
        """Como `ref04-aprovador aprovar|recusar`: baixa, confere os hashes, assina com a chave local e envia."""
        if decisao not in ("aprova", "recusa"):
            raise ErroPainel("decisão deve ser aprova ou recusa")
        verbo = "aprova" if decisao == "aprova" else "recusa"
        r, req = self._visao(como, operacao)
        if r.status_code != 200:
            return self._de_resposta(r, req, f"{como} tenta decidir", como, operacao)
        return self._assinar_e_enviar(como, r.json(), decisao, f"{como} {verbo}", operacao)

    def acao_guardar_versao(self, como: str, operacao: str) -> dict:
        """Guarda a versão que a pessoa está vendo agora, para assinar mais tarde (cena da versão antiga)."""
        r, req = self._visao(como, operacao)
        reg = self._de_resposta(r, req, f"{como} abre a operação e guarda a versão que está vendo", como, operacao)
        if r.status_code == 200:
            v = r.json()
            self.visoes_guardadas[(como, operacao)] = v
            valores = ", ".join(f"{a['campo']} = {a['valor_novo']!r}" for a in v["conteudo"]["alteracoes"])
            reg.update(resultado="info", desfecho="guardada",
                       resumo=f"versão guardada ({valores}), hash {_curto(v['hash_solicitacao'], 16)}")
        return reg

    def acao_aprovar_versao_guardada(self, como: str, operacao: str, decisao: str = "aprova") -> dict:
        """Assina a versão guardada antes, mesmo que a solicitação tenha mudado depois."""
        visao = self.visoes_guardadas.get((como, operacao))
        if visao is None:
            raise ErroPainel(f"{como} não guardou nenhuma versão desta operação")
        return self._assinar_e_enviar(como, visao, decisao, f"{como} aprova a versão que tinha guardado", operacao)

    def acao_auditoria(self, como: str, operacao: str) -> dict:
        """Linha do tempo da operação reconstruída do ledger (oficial da titular ou registrador externo)."""
        r, req = self._http("GET", f"/operacoes/{operacao}/auditoria", como)
        reg = self._de_resposta(r, req, f"{como} consulta a auditoria da operação {_curto(operacao, 8)}",
                                como, operacao)
        if r.status_code == 200:
            a = r.json()
            motivos = [e["payload"]["motivo"] for e in a["eventos"] if e["tipo"] == "tentativa_bloqueada"]
            reg.update(resultado="info", desfecho=a["estado_reconstruido"],
                       resumo=f"{len(a['eventos'])} eventos, estado reconstruído {a['estado_reconstruido']}; "
                              f"tentativas bloqueadas: {', '.join(motivos) or 'nenhuma'}")
            reg["detalhes"] = [f"seq {e['seq']}: {e['tipo']}" for e in a["eventos"]]
        return reg

    def acao_checkpoint(self, como: str) -> dict:
        """Checkpoint sob demanda da raiz de Merkle (oficial ou registrador externo)."""
        r, req = self._http("POST", "/ledger/checkpoints", como)
        reg = self._de_resposta(r, req, f"{como} emite checkpoint sob demanda", como)
        if r.status_code == 201:
            cp = r.json()
            reg.update(desfecho="checkpoint",
                       resumo=f"checkpoint de {cp['tamanho']} eventos, raiz {_curto(cp['raiz'], 16)}")
        return reg

    # ---------- cadastro governado ----------
    def acao_propor_cadastro(self, id: str, nome: str, papel: str, serventia: str = SERVENTIA) -> dict:
        """Gera a chave do novo aprovador e monta os dados que os endossantes vão assinar."""
        if id in self.pessoas:
            raise ErroPainel(f"{id} já é uma pessoa do ambiente")
        chave = cripto.gerar_chave()
        dados = {"id": id, "nome": nome, "papel": papel, "serventia": serventia,
                 "chave_publica": cripto.publica_b64(chave)}
        try:
            AprovadorEntrada(**dados)
        except ValueError as ex:
            raise ErroPainel(f"dados inválidos: {ex}")
        self.propostas[id] = {"dados": dados, "chave": chave, "endossos": {}}
        return {"titulo": f"proposta de cadastro de {id} ({papel})", "ator": "sistema", "resultado": "info",
                "desfecho": "proposta", "resumo": f"hash dos dados: {_curto(hash_canonico(dados), 16)}",
                "detalhes": [f"chave pública de {id}: {dados['chave_publica']}"]}

    def _proposta(self, candidato: str) -> dict:
        if candidato not in self.propostas:
            raise ErroPainel(f"não há proposta de cadastro para {candidato}")
        return self.propostas[candidato]

    def acao_endossar(self, como: str, candidato: str) -> dict:
        """Como `ref04-aprovador endossar`: assina o hash dos dados exatos do novo aprovador."""
        proposta, p = self._proposta(candidato), self.pessoa(como)
        envelope = construir_endosso(proposta["dados"], p.id, self.servico.audiencia, agora=self.relogio())
        proposta["endossos"][como] = assinar_envelope(envelope, p.chave)
        return {"titulo": f"{como} endossa o cadastro de {candidato}", "ator": como, "resultado": "info",
                "desfecho": "endosso", "resumo": f"endossos coletados: {', '.join(proposta['endossos'])}"}

    def acao_cadastrar(self, como: str, candidato: str, endossantes: list[str] | None = None) -> dict:
        """Como `ref04-aprovador cadastrar-aprovador`: envia os dados com os endossos escolhidos."""
        proposta = self._proposta(candidato)
        nomes = endossantes if endossantes is not None else list(proposta["endossos"])
        faltando = [n for n in nomes if n not in proposta["endossos"]]
        if faltando:
            raise ErroPainel(f"sem endosso de {', '.join(faltando)}: endosse antes de enviar")
        corpo = {"aprovador": proposta["dados"], "endossos": [proposta["endossos"][n] for n in nomes]}
        r, req = self._http("POST", "/aprovadores", como, corpo)
        reg = self._de_resposta(r, req, f"{como} envia o cadastro de {candidato} com endossos de "
                                        f"{', '.join(nomes) or 'ninguém'}", como)
        if r.status_code == 201:
            d = proposta["dados"]
            self.pessoas[candidato] = Pessoa(d["id"], d["nome"], d["papel"], d["serventia"], proposta["chave"])
            del self.propostas[candidato]
        return reg

    # ---------- atacante e insider ----------
    def _aprovacao_do_ledger(self, operacao: str, aprovador: str | None) -> dict:
        eventos = self.http.get("/ledger/exportacao").json()["eventos"]
        for e in eventos:
            if (e["id_operacao"] == operacao and e["tipo"] == "aprovacao_registrada"
                    and (aprovador is None or e["payload"]["envelope"]["aprovador_id"] == aprovador)):
                return {"envelope": e["payload"]["envelope"], "assinatura": e["payload"]["assinatura"]}
        raise ErroPainel(f"nenhuma aprovação{' de ' + aprovador if aprovador else ''} gravada nesta operação")

    def acao_reenviar_aprovacao(self, operacao_origem: str, operacao_destino: str | None = None,
                                aprovador: str | None = None) -> dict:
        """Copia uma aprovação já gravada no ledger público e a reenvia (replay ou reutilização)."""
        corpo = self._aprovacao_do_ledger(operacao_origem, aprovador)
        destino = operacao_destino or operacao_origem
        r, req = self._http("POST", f"/operacoes/{destino}/decisoes", None, corpo)
        quem = corpo["envelope"]["aprovador_id"]
        titulo = (f"a aprovação de {quem} é reenviada" if destino == operacao_origem
                  else f"a aprovação de {quem} é usada em outra operação")
        return self._de_resposta(r, req, titulo, "atacante", destino)

    def acao_insider_alterar_conteudo(self, operacao: str, valor) -> dict:
        """UPDATE direto em solicitacoes com a credencial de administrador do banco."""
        with db.conectar(self.config.dsn_admin) as c:
            n = c.execute("UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}', "
                          "to_jsonb(%s::text)) WHERE id_operacao = %s", (str(valor), operacao)).rowcount
        if not n:
            raise ErroPainel("operação não encontrada no banco")
        return {"titulo": f"insider troca no banco o valor aprovado por {valor!r}", "ator": "insider",
                "resultado": "info", "desfecho": "alterado", "operacao": operacao,
                "resumo": "UPDATE direto em solicitacoes: nenhuma regra do gateway foi chamada",
                "requisicao": {"metodo": "SQL", "caminho": "UPDATE solicitacoes SET conteudo = jsonb_set(...)"}}

    def acao_insider_apagar_como_aplicacao(self) -> dict:
        """O papel da aplicação tenta apagar o ledger: não tem privilégio de DELETE."""
        return self._tentar_sql(self.conn, "DELETE FROM eventos", "papel da aplicação tenta DELETE no ledger")

    def acao_insider_apagar_como_admin(self) -> dict:
        """O administrador tenta apagar o ledger: o trigger append-only recusa."""
        with db.conectar(self.config.dsn_admin) as c:
            return self._tentar_sql(c, "DELETE FROM eventos", "administrador tenta DELETE no ledger")

    @staticmethod
    def _tentar_sql(conn, sql: str, titulo: str) -> dict:
        reg = {"titulo": titulo, "ator": "insider", "requisicao": {"metodo": "SQL", "caminho": sql}}
        try:
            conn.execute(sql)
        except psycopg.Error as ex:
            causa = str(ex).strip().splitlines()[0]
            return {**reg, "resultado": "bloqueado", "desfecho": type(ex).__name__,
                    "resumo": f"recusado pelo banco ({type(ex).__name__}): {causa}"}
        return {**reg, "resultado": "ok", "desfecho": "apagado", "resumo": "o banco aceitou o comando"}

    def acao_insider_truncar(self, n: int = 3) -> dict:
        """Superusuário desliga o trigger e apaga os N últimos eventos do ledger."""
        n = int(n)
        if n < 1:
            raise ErroPainel("informe quantos eventos apagar (1 ou mais)")
        with db.conectar(self.config.dsn_admin) as c:
            c.execute("ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao")
            apagados = c.execute("DELETE FROM eventos WHERE seq > (SELECT max(seq) - %s FROM eventos)", (n,)).rowcount
            c.execute("ALTER TABLE eventos ENABLE TRIGGER eventos_sem_alteracao")
        return {"titulo": f"superusuário desliga o trigger e apaga os {n} últimos eventos", "ator": "insider",
                "resultado": "info", "desfecho": "truncado", "resumo": f"{apagados} eventos apagados (truncamento)",
                "requisicao": {"metodo": "SQL", "caminho": "ALTER TABLE eventos DISABLE TRIGGER ...; DELETE ...; "
                                                           "ENABLE TRIGGER ..."}}

    def acao_insider_apagar_checkpoints(self) -> dict:
        """Quem controla o servidor apaga o arquivo de checkpoints dele; a testemunha está fora do alcance."""
        caminho = self.repositorio.principal.caminho
        existia = caminho.exists()
        caminho.unlink(missing_ok=True)
        return {"titulo": "superusuário apaga o arquivo de checkpoints do servidor", "ator": "insider",
                "resultado": "info", "desfecho": "apagado" if existia else "ausente",
                "resumo": f"{caminho.relative_to(RAIZ) if caminho.is_relative_to(RAIZ) else caminho} "
                          f"{'apagado' if existia else 'já não existia'}; a cópia da testemunha continua"}

    # ---------- auditor (rotas públicas e testemunha) ----------
    def checkpoints_testemunha(self) -> list[dict]:
        return self.repositorio.testemunha.listar()

    def exportacao(self) -> dict:
        return self.http.get("/ledger/exportacao").json()

    def acao_verificar_api(self) -> dict:
        """GET /ledger/verificacao: a verificação que o próprio serviço faz, só com os checkpoints dele."""
        r, req = self._http("GET", "/ledger/verificacao")
        v = r.json()
        return {"titulo": "verificação pela API (só os checkpoints do servidor)", "ator": "auditor",
                "requisicao": req, "status": r.status_code, "resposta": v,
                "resultado": "ok" if v["integro"] else "bloqueado",
                "desfecho": "integro" if v["integro"] else "problemas",
                "resumo": f"{v['eventos']} eventos, {len(self.servico.listar_checkpoints())} checkpoints do servidor, "
                          f"íntegro={v['integro']}", "detalhes": v["problemas"]}

    def acao_verificar_independente(self, testemunha: bool = True) -> dict:
        """Verificador independente sobre a exportação pública, com ou sem a cópia da testemunha."""
        exp = self.exportacao()
        cps_testemunha = self.checkpoints_testemunha() if testemunha else None
        rel = verificar_cadeia(exp["eventos"], exp["chave_publica_servico"], exp["checkpoints"], cps_testemunha)
        fontes = f"{len(exp['checkpoints'])} checkpoints do servidor" + (
            f" e {len(cps_testemunha)} da testemunha" if testemunha else "")
        return {"titulo": "verificador independente " + ("com a testemunha" if testemunha else "sem a testemunha"),
                "ator": "auditor", "requisicao": {"metodo": "GET", "caminho": "/ledger/exportacao"},
                "resultado": "ok" if rel.integro else "bloqueado", "desfecho": "integro" if rel.integro else "problemas",
                "resumo": f"{rel.eventos} eventos, {fontes}: íntegro={rel.integro}",
                "detalhes": rel.problemas + [f"aviso: {a}" for a in rel.avisos]}

    def acao_prova(self, seq: int, tamanho: int | None = None) -> dict:
        """Prova de inclusão do evento SEQ, conferida offline contra os checkpoints (servidor e testemunha)."""
        caminho = f"/ledger/provas/{int(seq)}" + (f"?tamanho={int(tamanho)}" if tamanho else "")
        r, req = self._http("GET", caminho)
        reg = self._de_resposta(r, req, f"prova de inclusão do evento {seq}", "auditor")
        if r.status_code == 200:
            p = r.json()
            exp = self.exportacao()
            ok = verificar_prova(p, unir_fontes(exp["checkpoints"], self.checkpoints_testemunha()),
                                 exp["chave_publica_servico"])
            reg.update(resultado="ok" if ok else "bloqueado", desfecho="prova_valida" if ok else "prova_invalida",
                       resumo=f"evento {p['seq']} na árvore de {p['tamanho']} eventos, {len(p['caminho'])} hashes no "
                              f"caminho: prova {'válida' if ok else 'inválida'}")
        return reg

    def acao_exportar(self) -> dict:
        """Grava a exportação pública e a cópia da testemunha em exportado/painel (entrada do verificador)."""
        exp = self.exportacao()
        d = self.config.dir_trabalho
        d.mkdir(parents=True, exist_ok=True)
        (d / "exportacao.json").write_text(json.dumps(exp, ensure_ascii=False, default=str), encoding="utf-8")
        (d / "ledger.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False, default=str) + "\n"
                                                for e in exp["eventos"]), encoding="utf-8")
        (d / "checkpoints.jsonl").write_text("".join(json.dumps(c) + "\n" for c in exp["checkpoints"]),
                                             encoding="utf-8")
        local = d.relative_to(RAIZ) if d.is_relative_to(RAIZ) else d
        return {"titulo": "auditor exporta o ledger", "ator": "auditor", "resultado": "info", "desfecho": "exportado",
                "requisicao": {"metodo": "GET", "caminho": "/ledger/exportacao"},
                "resumo": f"{len(exp['eventos'])} eventos e {len(exp['checkpoints'])} checkpoints em {local}/",
                "detalhes": [f"ref04-verificador {local}/ledger.jsonl --chave-servico {exp['chave_publica_servico']} "
                             f"--checkpoints {local}/checkpoints.jsonl --testemunha {local}/testemunha/checkpoints.jsonl"]}

    def pagina_visualizacao(self) -> str:
        """Página estática de scripts/visualizar.py sobre a exportação atual e os checkpoints das duas fontes."""
        exp = self.exportacao()
        cps = unir_fontes(exp["checkpoints"], self.checkpoints_testemunha())
        bruto = json.dumps(exp, ensure_ascii=False, default=str).encode()
        return _script("visualizar").gerar_pagina(exp, caminho_entrada="painel: GET /ledger/exportacao",
                                                  hash_arquivo=hashlib.sha256(bruto).hexdigest(), checkpoints=cps)

    # ---------- sistema: relógio, IA, checkpoint periódico ----------
    def acao_checkpoint_periodico(self) -> dict:
        """O que a tarefa de fundo faz a cada 300 s: emite só se o ledger mudou e o intervalo passou."""
        cp = self.servico.emitir_checkpoint_se_necessario(INTERVALO_PERIODICO)
        if cp is None:
            return {"titulo": "checkpoint periódico", "resultado": "info", "desfecho": "nada_a_emitir",
                    "resumo": "nada a emitir: o ledger não mudou ou ainda não passaram 300 s desde o último"}
        return {"titulo": "checkpoint periódico", "resultado": "ok", "desfecho": "checkpoint",
                "resumo": f"checkpoint de {cp['tamanho']} eventos, raiz {_curto(cp['raiz'], 16)}"}

    def acao_avancar_relogio(self, minutos: int) -> dict:
        """Avança o relógio simulado (envelopes expiram em 60 min; operações em 7 dias)."""
        self.relogio.avancar(minutes=int(minutos))
        return {"titulo": f"relógio avança {minutos} min", "resultado": "info", "desfecho": "relogio",
                "resumo": "agora: " + self.relogio().astimezone(FUSO_LOCAL).strftime("%d/%m/%Y %H:%M (Brasília)")}

    def acao_ir_para_hora(self, hora: int) -> dict:
        """Leva o relógio à próxima ocorrência de HORA:00 em Brasília (22 para a cena de IA)."""
        hora = int(hora)
        if not 0 <= hora <= 23:
            raise ErroPainel("hora entre 0 e 23")
        self.relogio.ajustar(self.relogio.proxima_hora_local(hora))
        return {"titulo": f"relógio vai para {hora:02d}:00 em Brasília", "resultado": "info", "desfecho": "relogio",
                "resumo": "agora: " + self.relogio().astimezone(FUSO_LOCAL).strftime("%d/%m/%Y %H:%M (Brasília)")}

    def acao_ia(self, ligada: bool) -> dict:
        """Liga ou desliga o classificador de risco. Desligado, vale só o piso de regras."""
        if ligada and self.modelo is None:
            raise ErroPainel("modelo de risco ausente ou inválido: prepare o modelo antes de ligar a IA")
        self.servico.modelo_risco = self.modelo if ligada else None
        if not ligada:
            return {"titulo": "IA desligada", "resultado": "info", "desfecho": "ia_desligada",
                    "resumo": "nível final = nível do piso"}
        meta = self.modelo.metadados
        return {"titulo": "IA ligada", "resultado": "info", "desfecho": "ia_ligada",
                "resumo": f"modelo {self.modelo.versao} ({meta.get('modelo')}, calibração {meta.get('calibracao')}, "
                          f"seed dos dados {meta.get('seed_dados')}); nível final = max(piso, sugestão)",
                "detalhes": [f"sha256 do modelo: {meta['sha256']}"]}

    def sinais_e_previa(self, como: str, campo: str, matricula: str = NASC) -> dict:
        p = self.pessoa(como)
        alvo = self.servico.executor.estado_alvo(self.conn, matricula)
        if alvo is None:
            raise ErroPainel(f"ato {matricula} não encontrado")
        conteudo = {"tipo_operacao": "retificacao", "alteracoes": [{"campo": campo, "valor_novo": ""}]}
        piso = politica.classificar(conteudo)["nivel_piso"]
        s = self.servico.sinais(conteudo, {"id": p.id, "papel": p.papel, "serventia": p.serventia}, alvo, piso)
        return {"sinais": s, "previa": self.modelo.sugerir(s) if self.modelo else None, "nivel_piso": piso}

    def acao_previa_ia(self, como: str, campo: str, matricula: str = NASC) -> dict:
        """Calcula os sinais e a sugestão do modelo para um pedido, sem criar a operação."""
        if self.modelo is None:
            raise ErroPainel("modelo de risco ausente ou inválido: prepare o modelo antes")
        r = self.sinais_e_previa(como, campo, matricula)
        s, previa = r["sinais"], r["previa"]
        return {"titulo": f"pré-verificação da IA para {como} ({campo})", "resultado": "info",
                "desfecho": f"sugestao_{previa['sugestao']}", "resposta": r,
                "resumo": f"piso {r['nivel_piso']}, sugestão {previa['sugestao']}, probabilidades "
                          f"{previa['probabilidades']}",
                "detalhes": [f"sinais: hora {s['hora']}, volume_24h {s['volume_24h']}, rejeicoes_30d "
                             f"{s['rejeicoes_30d']}, conflitos {s['conflitos']}"]}

    def acao_reiniciar(self) -> dict:
        """Apaga banco, checkpoints e testemunha e recomeça com as pessoas da demo e a IA desligada."""
        self.reiniciar_ambiente()
        return {"titulo": "ambiente reiniciado", "resultado": "info", "desfecho": "reiniciado",
                "resumo": "bootstrap: ana (oficial) e bruno (substituto) da serventia titular, rui (registrador externo), "
                          "carla (escrevente); IA desligada; relógio em 06/11/2026 10:00 (Brasília)"}

    def preparar_modelo(self) -> None:
        """Treina e assina o modelo (scripts/preparar_modelo.py), fora da trava: leva alguns minutos."""
        self.preparo_modelo = {"estado": "em_andamento", "mensagem": "preparando o modelo (10.000 solicitações)"}
        try:
            resultado = _script("preparar_modelo").executar(n=10000, seed=42, modelos=self.config.modelo,
                                                            chave_publica=self.config.chave_modelo)
            modelo = carregar_modelo(self.config.modelo, self.config.chave_modelo)
            if modelo is None:
                raise ErroPainel("o modelo preparado não passou na verificação de assinatura")
            with self.trava:
                self.modelo = modelo
            self.preparo_modelo = {"estado": "pronto", "mensagem": f"modelo {resultado.get('versao_modelo')} pronto"}
        except (Exception, SystemExit) as ex:
            log.exception("falha ao preparar o modelo em %s", self.config.modelo)
            self.preparo_modelo = {"estado": "falhou", "mensagem": f"falha ao preparar o modelo: {ex}"}

    # ---------- consultas do navegador (não entram no registro de atividades) ----------
    def resumo(self) -> dict:
        exp = self.exportacao()
        rel = verificar_cadeia(exp["eventos"], exp["chave_publica_servico"], exp["checkpoints"],
                               self.checkpoints_testemunha())
        local = self.relogio().astimezone(FUSO_LOCAL)
        return {"versao": self.versao, "relogio": {"utc": iso(self.relogio()), "local": local.strftime("%d/%m/%Y %H:%M"),
                                                   "fora_expediente": not 8 <= local.hour < 18},
                "ia": {"ligada": self.ia_ligada, "disponivel": self.modelo is not None,
                       "versao": self.modelo.versao if self.modelo else None, "preparo": self.preparo_modelo},
                "pessoas": [p.publica() for p in self.pessoas.values()],
                "propostas": {k: {"dados": v["dados"], "endossos": list(v["endossos"])}
                              for k, v in self.propostas.items()},
                "ledger": {"eventos": len(exp["eventos"]), "checkpoints_servidor": len(exp["checkpoints"]),
                           "checkpoints_testemunha": len(self.checkpoints_testemunha()), "integro": rel.integro,
                           "problemas": rel.problemas, "avisos": rel.avisos},
                "n_registros": len(self.registros)}

    def listar_operacoes(self, como: str) -> list[dict]:
        """Operações conhecidas (as pedidas pelo painel e as do ledger), vistas com o token da pessoa."""
        ids = list(self.operacoes)
        for e in self.servico.exportar_ledger():
            if e["tipo"] == "operacao_criada" and e["id_operacao"] not in ids:
                ids.append(e["id_operacao"])
        saida = []
        for id_op in reversed(ids):
            r, _ = self._visao(como, id_op)
            if r.status_code == 200:
                v = r.json()
                saida.append({k: v[k] for k in ("id_operacao", "estado", "tipo_operacao", "codigo_operacao",
                                                "nivel_piso", "nivel_final", "aprovacoes", "quorum_exigido",
                                                "vagas_pendentes", "tentativas_bloqueadas")}
                             | {"solicitante": v["conteudo"]["solicitante_id"],
                                "campos": [a["campo"] for a in v["conteudo"]["alteracoes"]],
                                "pendente_para_mim": self._pendente_para(como, v)})
            else:
                saida.append({"id_operacao": id_op, "sem_acesso": r.status_code == 403, "status": r.status_code})
        return saida

    def _pendente_para(self, como: str, v: dict) -> bool:
        """A pessoa cabe numa vaga ainda livre (pelo papel, pela serventia e pela regra do solicitante)."""
        p = self.pessoas[como]
        if v["estado"] not in ("criada", "em_aprovacao") or como in v["aprovacoes"]:
            return False
        solicitante, excecao = como == v["conteudo"]["solicitante_id"], v.get("excecao")
        for i, vaga in enumerate(v["vagas"]):
            da_excecao = bool(excecao) and excecao["vaga"] == i
            rotulo = " ou ".join(vaga["papeis"]) + (" (o solicitante, por exceção)" if da_excecao else "")
            if rotulo not in v["vagas_pendentes"] or p.papel not in vaga["papeis"]:
                continue
            if vaga["titular"] and p.serventia != (v.get("alvo") or {}).get("id_serventia"):
                continue
            if solicitante and not da_excecao:
                continue
            return True
        return False

    def detalhar_operacao(self, como: str, id_op: str) -> dict:
        r, _ = self._visao(como, id_op)
        if r.status_code != 200:
            return {"status": r.status_code, "resposta": r.json()}
        v = r.json()
        a = self.http.get(f"/operacoes/{id_op}/auditoria", headers=self.cabecalho(como))
        if a.status_code == 200:
            eventos, origem = a.json()["eventos"], "auditoria"
        else:
            eventos = [e for e in self.exportacao()["eventos"] if e["id_operacao"] == id_op]
            origem = "exportacao_publica"
        conferencia = self._conferir(v, como, eventos)
        ocupantes = {}
        for e in eventos:
            if e["tipo"] == "aprovacao_registrada":
                ocupantes[e["payload"]["vaga"]] = e["payload"]["envelope"]["aprovador_id"]
            elif e["tipo"] == "conteudo_alterado":
                ocupantes = {}
        guardada = self.visoes_guardadas.get((como, id_op))
        return {"status": 200, "visao": v, "conferencia": conferencia, "eventos": eventos, "origem_eventos": origem,
                "ocupantes": {str(k): val for k, val in ocupantes.items()},
                "versao_guardada": guardada["hash_solicitacao"] if guardada else None,
                "alvo_campos": campos_do_ato(v["alvo"]),
                "alvo_campos_antes": self.campos_antes.get(id_op)}

    @staticmethod
    def _conferir(v: dict, como: str, eventos: list[dict]) -> dict:
        """Antes da execução, confere o que o aprovador assinaria. Depois dela, o ato já tem o valor novo
        e não bate mais com o hash de antes; aí a conferência é contra o hash registrado na execução."""
        if v["estado"] != "executada":
            try:
                construir_envelope(v, como)
                return {"ok": True, "mensagem": "hashes do conteúdo e do ato conferidos localmente"}
            except ConteudoNaoConfere as ex:
                return {"ok": False, "mensagem": str(ex)}
        execucao = next((e for e in eventos if e["tipo"] == "operacao_executada"), None)
        if hash_canonico(v["conteudo"]) != v["hash_solicitacao"]:
            return {"ok": False, "mensagem": "o hash declarado pelo servidor não confere com o conteúdo exibido"}
        if execucao is None or "hash_alvo_depois" not in execucao.get("payload", {}):
            return {"ok": True, "mensagem": "operação executada; o ato já tem o valor novo"}
        if hash_canonico(v["alvo"]) != execucao["payload"]["hash_alvo_depois"]:
            return {"ok": False, "mensagem": "o ato mudou depois desta execução"}
        return {"ok": True, "mensagem": "executada: o ato está no estado registrado na execução"}

    def catalogo(self) -> dict:
        atos = []
        for linha in self.conn.execute("SELECT matricula, ato FROM registros ORDER BY matricula").fetchall():
            ato = linha["ato"]
            nomes = [(p.get("dados_declarados") or {}).get("nome") for p in ato.get("participantes", [])]
            atos.append({"matricula": linha["matricula"], "tipo": ato.get("tipo"), "status": ato.get("status"),
                         "id_serventia": ato.get("id_serventia"), "descricao": ", ".join(n for n in nomes if n),
                         "campos": campos_do_ato(ato)})
        return {"atos": atos, "catalogo": politica.CATALOGO, "versao_politica": politica.VERSAO,
                "finalidade": FINALIDADE, "justificativa": JUSTIFICATIVA,
                "acoes": {nome: (inspect.getdoc(f) or "").splitlines()[0] for nome, f in self.acoes().items()}}

    def ledger(self) -> dict:
        exp = self.exportacao()
        return {"chave_publica_servico": exp["chave_publica_servico"], "eventos": exp["eventos"],
                "checkpoints_servidor": exp["checkpoints"], "checkpoints_testemunha": self.checkpoints_testemunha(),
                "arquivo_servidor_existe": self.repositorio.principal.caminho.exists()}

