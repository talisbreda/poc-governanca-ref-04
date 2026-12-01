"""Serviço de governança: criação, decisão (aprovação/recusa) e execução de operações."""
import copy
import hashlib
import hmac
import logging
import threading
import uuid
from datetime import timedelta, timezone

from psycopg.types.json import Jsonb

from . import checkpoints, politica, registro
from .canonico import canonico, hash_canonico
from .cripto import publica_b64, verificar
from .ledger import Ledger
from .modelos import CadastroEntrada, DecisaoEntrada, Endosso, SolicitacaoEntrada
from .operacao import NAO_TERMINAIS, Operacao
from .tempo import agora_utc, de_iso, iso

VALIDADE_MAXIMA_ENVELOPE = timedelta(hours=24)
TOLERANCIA_RELOGIO = timedelta(minutes=2)
PRAZO_OPERACAO = timedelta(days=7)
FUSO_LOCAL = timezone(timedelta(hours=-3))   # Brasília; sem horário de verão desde 2019

log = logging.getLogger(__name__)


class Bloqueio(Exception):
    """Tentativa recusada por uma regra de governança. O motivo vai para o ledger."""

    def __init__(self, motivo: str, detalhe: str = ""):
        super().__init__(motivo)
        self.motivo, self.detalhe = motivo, detalhe


class NaoEncontrado(Exception):
    pass


class Proibido(Exception):
    """O usuário está autenticado, mas não pode ler esta operação."""


def ref_alvo(matricula: str, chave_hmac: bytes) -> str:
    """Identificador pseudônimo do ato, para o ledger não carregar a matrícula. É um HMAC com chave do
    serviço: estável por matrícula, mas não pode ser recalculado (nem revertido por força bruta sobre a
    estrutura previsível da matrícula) sem a chave."""
    return hmac.new(chave_hmac, matricula.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


class Servico:
    def __init__(self, conn, chave_servico, executor, *, chave_hmac: bytes,
                 repositorio_checkpoints: checkpoints.Repositorio | checkpoints.RepositorioComTestemunha | None = None,
                 modelo_risco=None, audiencia="ref04-gateway", relogio=agora_utc):
        self.conn = conn
        self.modelo_risco = modelo_risco
        self.repositorio_checkpoints = repositorio_checkpoints
        self.chave_servico = chave_servico
        self.chave_hmac = chave_hmac
        self.ledger = Ledger(chave_servico, relogio)
        self.executor = executor
        self.audiencia = audiencia
        self.relogio = relogio

    @property
    def chave_publica_servico(self) -> str:
        return publica_b64(self.chave_servico)

    # ---------- utilidades ----------
    def _operacao(self, id_operacao) -> Operacao:
        try:
            return Operacao.reconstruir(id_operacao, self.ledger.eventos(self.conn, id_operacao))
        except LookupError:
            raise NaoEncontrado(id_operacao)

    def _conteudo(self, id_operacao, bloquear=False) -> dict:
        sql = "SELECT conteudo FROM solicitacoes WHERE id_operacao = %s" + (" FOR UPDATE" if bloquear else "")
        linha = self.conn.execute(sql, (id_operacao,)).fetchone()
        if not linha:
            raise NaoEncontrado(id_operacao)
        return linha["conteudo"]

    def _registrar_pos_bloqueio(self, id_operacao, b: Bloqueio, ator: str):
        """Gravado em transação própria, depois do rollback da tentativa.
        Expiração vira evento de estado; os demais motivos, tentativa bloqueada."""
        try:
            with self.conn.transaction():
                if b.motivo == "operacao_expirada":
                    self.ledger.anexar(self.conn, "operacao_expirada", id_operacao, {})
                else:
                    self.ledger.anexar(self.conn, "tentativa_bloqueada", id_operacao,
                                       {"motivo": b.motivo, "detalhe": b.detalhe, "ator": ator})
        except Exception:
            log.exception("falha ao registrar bloqueio no ledger: operacao=%s motivo=%s ator=%s",
                          id_operacao, b.motivo, ator)
            return
        if b.motivo == "operacao_expirada":
            self._checkpoint_ao_terminar(id_operacao)

    # ---------- checkpoints ----------
    def emitir_checkpoint(self) -> dict:
        """Assina a raiz de Merkle de todo o ledger e grava o checkpoint fora do banco."""
        if self.repositorio_checkpoints is None:
            raise RuntimeError("repositório de checkpoints não configurado")
        cp = checkpoints.emitir(self.ledger.eventos(self.conn), self.chave_servico, self.relogio())
        self.repositorio_checkpoints.gravar(cp)
        return cp

    def emitir_checkpoint_se_necessario(self, intervalo_s: int) -> dict | None:
        """Emite só se o ledger mudou e o intervalo desde o último checkpoint passou."""
        if self.repositorio_checkpoints is None or intervalo_s <= 0:
            return None
        eventos = self.ledger.eventos(self.conn)
        if not eventos:
            return None
        ultimo = self.repositorio_checkpoints.ultimo()
        agora = self.relogio()
        if ultimo is not None:
            if ultimo["tamanho"] == len(eventos):
                return None
            if agora - de_iso(ultimo["emitido_em"]) < timedelta(seconds=intervalo_s):
                return None
        cp = checkpoints.emitir(eventos, self.chave_servico, agora)
        return cp if self.repositorio_checkpoints.gravar_se_novo(cp) else None

    def _checkpoint_ao_terminar(self, id_operacao):
        """Emitido depois do commit do término. Uma falha aqui não desfaz a operação já registrada."""
        if self.repositorio_checkpoints is None:
            return
        try:
            self.emitir_checkpoint()
        except Exception:
            log.exception("falha ao emitir checkpoint ao fim da operação %s (diretório %s)",
                          id_operacao, self.repositorio_checkpoints.caminho.parent)

    def listar_checkpoints(self) -> list[dict]:
        return self.repositorio_checkpoints.listar() if self.repositorio_checkpoints else []

    def prova_inclusao(self, seq: int, tamanho: int | None = None) -> dict:
        if tamanho is None:
            ultimo = self.repositorio_checkpoints.ultimo() if self.repositorio_checkpoints else None
            if ultimo is None:
                raise NaoEncontrado("nenhum checkpoint emitido")
            tamanho = ultimo["tamanho"]
        try:
            return checkpoints.prova(self.ledger.eventos(self.conn), seq, tamanho)
        except IndexError as ex:
            raise NaoEncontrado(str(ex))

    # ---------- aprovadores ----------
    def _validar_janela(self, emitido_em: str, expira_em: str, prefixo: str):
        agora, emitido, expira = self.relogio(), de_iso(emitido_em), de_iso(expira_em)
        if expira <= agora:
            raise Bloqueio(f"{prefixo}_expirado")
        if emitido > agora + TOLERANCIA_RELOGIO:
            raise Bloqueio("emitido_no_futuro")
        if expira - emitido > VALIDADE_MAXIMA_ENVELOPE:
            raise Bloqueio("validade_excessiva")

    def _validar_endosso(self, e: Endosso, hash_novo: str) -> dict:
        env = e.envelope
        endossante = self._aprovador(env.endossante_id)
        if not endossante:
            raise Bloqueio("endossante_desconhecido", env.endossante_id)
        if not verificar(endossante["chave_publica"], canonico(env.model_dump()), e.assinatura):
            raise Bloqueio("assinatura_invalida", env.endossante_id)
        if self.ledger.nonce_usado(self.conn, env.nonce):
            raise Bloqueio("replay", f"nonce de {env.endossante_id} já utilizado")
        if env.audiencia != self.audiencia:
            raise Bloqueio("audiencia_incorreta", env.endossante_id)
        if env.hash_aprovador != hash_novo:
            raise Bloqueio("endosso_de_outro_cadastro", env.endossante_id)
        self._validar_janela(env.emitido_em, env.expira_em, "endosso")
        return endossante

    def cadastrar_aprovador(self, c: CadastroEntrada, submetido_por: str) -> dict:
        """Cadastro governado (OP-05): exige endossos que ocupem todas as vagas do nível 3."""
        novo = c.aprovador
        try:
            with self.conn.transaction():
                self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (4004,))
                if novo.papel == "registrador_externo":
                    raise Bloqueio("registrador_externo_somente_bootstrap")
                if self.conn.execute("SELECT 1 FROM aprovadores WHERE id = %s", (novo.id,)).fetchone():
                    raise Bloqueio("aprovador_existente", novo.id)
                hash_novo = hash_canonico(novo.model_dump())
                vagas = politica.vagas_do_nivel(politica.CATALOGO["OP-05"]["nivel"])
                ocupadas, aceitos = set(), []
                for e in c.endossos:
                    if any(a.envelope.endossante_id == e.envelope.endossante_id for a in aceitos):
                        continue   # o mesmo endossante conta uma vez
                    endossante = self._validar_endosso(e, hash_novo)
                    try:
                        ocupadas.add(politica.preencher_vaga(vagas, ocupadas, endossante["papel"],
                                                             endossante["serventia"], novo.serventia))
                    except politica.VagaIndisponivel as ex:
                        raise Bloqueio(ex.motivo, e.envelope.endossante_id)
                    aceitos.append(e)
                faltam = [v["papeis"][0] for i, v in enumerate(vagas) if i not in ocupadas]
                if faltam:
                    raise Bloqueio("endossos_insuficientes", "faltam: " + ", ".join(faltam))
                self.conn.execute(
                    "INSERT INTO aprovadores (id, nome, papel, serventia, chave_publica) VALUES (%s,%s,%s,%s,%s)",
                    (novo.id, novo.nome, novo.papel, novo.serventia, novo.chave_publica))
                self.ledger.anexar(self.conn, "aprovador_registrado", None, {
                    "aprovador_id": novo.id, "papel": novo.papel, "serventia": novo.serventia,
                    "chave_publica": novo.chave_publica, "origem": "endossos",
                    "endossos": [a.model_dump() for a in aceitos], "submetido_por": submetido_por})
        except Bloqueio as b:
            self._registrar_pos_bloqueio(None, b, submetido_por)
            raise
        return {"registrado": novo.id}

    def _aprovador(self, id_aprovador):
        return self.conn.execute("SELECT * FROM aprovadores WHERE id = %s AND ativo", (id_aprovador,)).fetchone()

    def _composicao_do_papel(self, papel: str, serventia: str) -> list[str]:
        """Ids dos aprovadores ativos de um papel numa serventia: os fatos da regra de exceção."""
        linhas = self.conn.execute("SELECT id FROM aprovadores WHERE ativo AND papel = %s AND serventia = %s",
                                   (papel, serventia)).fetchall()
        return [linha["id"] for linha in linhas]

    # ---------- operações ----------
    def _montar_conteudo(self, id_operacao, e: SolicitacaoEntrada, solicitante_id) -> dict:
        return {"versao": 1, "id_operacao": id_operacao, "tipo_operacao": e.tipo_operacao,
                "matricula": e.matricula, "alteracoes": [a.model_dump() for a in e.alteracoes],
                "finalidade": e.finalidade, "justificativa": e.justificativa,
                "solicitante_id": solicitante_id}

    def _alvo_valido(self, conteudo) -> dict:
        alvo = self.executor.estado_alvo(self.conn, conteudo["matricula"])
        if alvo is None:
            raise NaoEncontrado(f"ato {conteudo['matricula']}")
        try:
            registro.aplicar(alvo, conteudo)   # ensaio: os campos existem e a operação faz sentido
        except registro.CampoInvalido as ex:
            raise Bloqueio("operacao_invalida", str(ex))
        return alvo

    def criar_operacao(self, e: SolicitacaoEntrada, solicitante: dict) -> dict:
        try:
            return self._criar_operacao(e, solicitante)
        except Bloqueio as b:
            self._registrar_pos_bloqueio(None, b, solicitante["id"])   # a operação ainda não existe
            raise

    def _criar_operacao(self, e: SolicitacaoEntrada, solicitante: dict) -> dict:
        if solicitante["papel"] not in politica.PAPEIS_SOLICITANTES:
            raise Bloqueio("papel_nao_pode_solicitar")
        id_op = str(uuid.uuid4())
        conteudo = self._montar_conteudo(id_op, e, solicitante["id"])
        alvo = self._alvo_valido(conteudo)
        if solicitante.get("serventia") != alvo.get("id_serventia"):
            raise Bloqueio("solicitante_fora_da_serventia", "só a serventia dona do ato solicita operações sobre ele")
        pol = politica.classificar(conteudo)
        ia = self._sugestao_ia(conteudo, solicitante, alvo, pol["nivel_piso"])
        nivel_final = max(pol["nivel_piso"], ia["sugestao"]) if ia["aplicada"] else pol["nivel_piso"]
        if nivel_final > pol["nivel_piso"]:
            fatores = ", ".join(c["atributo"] for c in ia["explicacao"]) or "contexto"
            pol["regras_acionadas"].append(f"IA {ia['versao_modelo']}: risco eleva para nível {nivel_final} "
                                           f"(principais fatores: {fatores})")
        vagas = politica.vagas_do_nivel(nivel_final)
        # Decidida uma vez, aqui, e gravada: mudanças posteriores no cadastro não a alteram.
        do_papel = self._composicao_do_papel(solicitante["papel"], alvo.get("id_serventia"))
        excecao = politica.excecao_do_solicitante(vagas, solicitante["papel"], solicitante["id"] in do_papel,
                                                  len([i for i in do_papel if i != solicitante["id"]]))
        if excecao:
            pol["regras_acionadas"].append(politica.regra_da_excecao(excecao))
        pol.update(nivel_final=nivel_final, vagas=vagas, quorum_exigido=len(vagas), ia=ia, excecao=excecao,
                   papeis_permitidos=sorted({p for v in vagas for p in v["papeis"]}),
                   serventia_titular=alvo.get("id_serventia"))
        agora = self.relogio()
        with self.conn.transaction():
            self.conn.execute("INSERT INTO solicitacoes VALUES (%s,%s,%s)", (id_op, Jsonb(conteudo), iso(agora)))
            self.ledger.anexar(self.conn, "operacao_criada", id_op, {
                "hash_solicitacao": hash_canonico(conteudo), "hash_alvo": hash_canonico(alvo),
                "ref_alvo": ref_alvo(e.matricula, self.chave_hmac), "tipo_operacao": e.tipo_operacao,
                "campos": [a.campo for a in e.alteracoes], "solicitante_id": solicitante["id"],
                "solicitante_papel": solicitante["papel"], "prazo": iso(agora + PRAZO_OPERACAO), **pol})
        return self.visao_operacional(id_op)

    def sinais(self, conteudo: dict, solicitante: dict, alvo: dict, nivel_piso: int) -> dict:
        """Entrada do classificador, no mesmo formato das solicitações do gerador (ia/atributos.py).
        Só atributos verificados e sinais calculados pelo sistema; nada declarado pelo solicitante."""
        agora = self.relogio()
        volume = self.conn.execute(
            "SELECT count(*) AS n FROM eventos WHERE tipo = 'operacao_criada' AND payload ->> 'solicitante_id' = %s"
            " AND registrado_em >= %s", (solicitante["id"], iso(agora - timedelta(hours=24)))).fetchone()["n"]
        rejeicoes = self.conn.execute(
            "SELECT count(*) AS n FROM eventos r JOIN eventos c ON c.id_operacao = r.id_operacao"
            " AND c.tipo = 'operacao_criada' WHERE r.tipo = 'recusa_registrada'"
            " AND c.payload ->> 'solicitante_id' = %s AND r.registrado_em >= %s",
            (solicitante["id"], iso(agora - timedelta(days=30)))).fetchone()["n"]
        pessoas = [p["id_pessoa"] for p in alvo.get("participantes", [])]
        conflitos = self.conn.execute("SELECT coalesce(max(quantidade), 0) AS n FROM conflitos WHERE id_pessoa = ANY(%s)",
                                      (pessoas,)).fetchone()["n"]
        return {"tipo_operacao": conteudo["tipo_operacao"], "campos": [a["campo"] for a in conteudo["alteracoes"]],
                "nivel_piso": nivel_piso, "papel_solicitante": solicitante["papel"],
                "hora": agora.astimezone(FUSO_LOCAL).hour, "volume_24h": volume, "rejeicoes_30d": rejeicoes,
                "conflitos": conflitos}

    def _sugestao_ia(self, conteudo: dict, solicitante: dict, alvo: dict, nivel_piso: int) -> dict:
        if self.modelo_risco is None:
            return {"aplicada": False}
        s = self.sinais(conteudo, solicitante, alvo, nivel_piso)
        sugestao = self.modelo_risco.sugerir(s)
        sugestao["sinais"] = {k: s[k] for k in ("hora", "volume_24h", "rejeicoes_30d", "conflitos")}
        return sugestao

    def alterar_conteudo(self, id_op, e: SolicitacaoEntrada, solicitante: dict) -> dict:
        try:
            return self._alterar_conteudo(id_op, e, solicitante)
        except Bloqueio as b:
            self._registrar_pos_bloqueio(id_op, b, solicitante["id"])
            raise

    def _alterar_conteudo(self, id_op, e: SolicitacaoEntrada, solicitante: dict) -> dict:
        op = self._operacao(id_op)
        if solicitante["id"] != op.solicitante_id:
            raise Bloqueio("somente_o_solicitante_altera")
        if op.serventia_titular and solicitante.get("serventia") != op.serventia_titular:
            raise Bloqueio("solicitante_fora_da_serventia", "só a serventia dona do ato altera a solicitação")
        if op.state not in NAO_TERMINAIS:
            raise Bloqueio(f"estado_invalido:{op.state}")
        if e.tipo_operacao != op.tipo_operacao:
            raise Bloqueio("tipo_de_operacao_imutavel")
        # A alteração corrige valores. Os campos ficam fixos porque deles derivam a classificação, as vagas,
        # a justificativa do quórum e os atributos da IA gravados na criação.
        if sorted(a.campo for a in e.alteracoes) != sorted(op.campos):
            raise Bloqueio("alteracao_muda_campos",
                           f"campos da operação: {', '.join(sorted(op.campos))}; para alterar outros campos, "
                           "crie uma nova operação")
        conteudo = self._montar_conteudo(id_op, e, solicitante["id"])
        alvo = self._alvo_valido(conteudo)
        if hash_canonico(alvo) != op.hash_alvo:
            raise Bloqueio("alvo_alterado")
        with self.conn.transaction():
            self.conn.execute("UPDATE solicitacoes SET conteudo = %s, atualizado_em = %s WHERE id_operacao = %s",
                              (Jsonb(conteudo), iso(self.relogio()), id_op))
            self.ledger.anexar(self.conn, "conteudo_alterado", id_op, {
                "hash_anterior": op.hash_atual, "hash_novo": hash_canonico(conteudo),
                "campos": [a.campo for a in e.alteracoes], "aprovacoes_invalidadas": sorted(op.aprovacoes)})
        return self.visao_operacional(id_op)

    # ---------- decisões ----------
    def _validar_envelope(self, op: Operacao, d: DecisaoEntrada) -> int:
        """Valida a decisão e devolve o índice da vaga que ela ocupa."""
        env = d.envelope
        aprovador = self._aprovador(env.aprovador_id)
        if not aprovador:
            raise Bloqueio("aprovador_desconhecido")
        if not verificar(aprovador["chave_publica"], canonico(env.model_dump()), d.assinatura):
            raise Bloqueio("assinatura_invalida")
        if env.id_operacao != op.id:
            raise Bloqueio("envelope_de_outra_operacao")
        if self.ledger.nonce_usado(self.conn, env.nonce):
            raise Bloqueio("replay", "nonce já utilizado")
        if env.audiencia != self.audiencia:
            raise Bloqueio("audiencia_incorreta")
        if env.versao_politica != op.versao_politica:
            raise Bloqueio("versao_politica_divergente")
        if env.hash_solicitacao != op.hash_atual:
            raise Bloqueio("conteudo_divergente", "o envelope assina outra versão da solicitação")
        if env.hash_alvo != op.hash_alvo:
            raise Bloqueio("alvo_divergente")
        self._validar_janela(env.emitido_em, env.expira_em, "envelope")
        e_solicitante = env.aprovador_id == op.solicitante_id
        if e_solicitante and not op.excecao:
            raise Bloqueio("solicitante_nao_pode_aprovar")
        if env.aprovador_id in op.aprovacoes:
            raise Bloqueio("aprovador_repetido")
        vaga = self._vaga(op, aprovador)
        if e_solicitante and vaga != op.excecao["vaga"]:
            raise Bloqueio("vaga_fora_da_excecao", "o solicitante só ocupa a vaga registrada na criação")
        if op.state not in ("criada", "em_aprovacao"):
            raise Bloqueio(f"estado_invalido:{op.state}")
        return vaga

    @staticmethod
    def _vaga(op: Operacao, aprovador: dict) -> int:
        try:
            return politica.preencher_vaga(op.vagas, op.vagas_ocupadas(), aprovador["papel"],
                                           aprovador["serventia"], op.serventia_titular)
        except politica.VagaIndisponivel as ex:
            raise Bloqueio(ex.motivo)

    def registrar_decisao(self, id_op, d: DecisaoEntrada) -> dict:
        try:
            with self.conn.transaction():
                self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (4004,))  # serializa decisões
                op = self._operacao(id_op)
                if op.state in NAO_TERMINAIS and self.relogio() > de_iso(op.prazo):
                    raise Bloqueio("operacao_expirada")
                vaga = self._validar_envelope(op, d)
                alvo = self.executor.estado_alvo(self.conn, self._conteudo(id_op)["matricula"])
                if hash_canonico(alvo) != op.hash_alvo:
                    raise Bloqueio("alvo_alterado", "o ato mudou desde a criação da operação")
                tipo = "aprovacao_registrada" if d.envelope.decisao == "aprova" else "recusa_registrada"
                payload = {"envelope": d.envelope.model_dump(), "assinatura": d.assinatura,
                           "vaga": vaga}
                self.ledger.anexar(self.conn, tipo, id_op, payload)
        except Bloqueio as b:
            self._registrar_pos_bloqueio(id_op, b, d.envelope.aprovador_id)
            raise
        if tipo == "recusa_registrada":
            self._checkpoint_ao_terminar(id_op)
        return self.visao_operacional(id_op)

    # ---------- execução ----------
    def _aprovacoes_vigentes(self, op: Operacao, conteudo_hash: str) -> list[dict]:
        """Reconfere, no momento da execução, cada aprovação contada pela máquina de estados:
        aprovador ativo, assinatura, conteúdo, prazo e se ele ainda cabe na vaga."""
        agora, vigentes = self.relogio(), []
        for ap in op.aprovacoes.values():
            env = ap["envelope"]
            aprovador = self._aprovador(env["aprovador_id"])
            if (aprovador and verificar(aprovador["chave_publica"], canonico(env), ap["assinatura"])
                    and env["hash_solicitacao"] == conteudo_hash and de_iso(env["expira_em"]) > agora
                    and self._cabe_na_vaga(op, aprovador, ap["vaga"])):
                vigentes.append(ap)
        return vigentes

    @staticmethod
    def _cabe_na_vaga(op: Operacao, aprovador: dict, vaga: int) -> bool:
        v = op.vagas[vaga]
        return aprovador["papel"] in v["papeis"] and (not v["titular"] or aprovador["serventia"] == op.serventia_titular)

    def executar(self, id_op, executor_usuario: dict) -> dict:
        try:
            with self.conn.transaction():
                self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (4004,))
                conteudo = self._conteudo(id_op, bloquear=True)
                op = self._operacao(id_op)
                if op.state in NAO_TERMINAIS and self.relogio() > de_iso(op.prazo):
                    raise Bloqueio("operacao_expirada")
                if op.state == "em_aprovacao" and op.vagas_pendentes() == ["registrador_externo"]:
                    raise Bloqueio("registrador_externo_exigido", "nível 3: falta a aprovação do registrador externo")
                if op.state != "aprovada":
                    raise Bloqueio(f"estado_invalido:{op.state}")
                h = hash_canonico(conteudo)
                if h != op.hash_atual:
                    raise Bloqueio("conteudo_adulterado", "conteúdo armazenado não confere com o aprovado")
                vigentes = self._aprovacoes_vigentes(op, h)
                if len(vigentes) < op.quorum_exigido:
                    raise Bloqueio("quorum_insuficiente_na_execucao",
                                   f"{len(vigentes)} de {op.quorum_exigido} aprovações vigentes")
                if all(a["envelope"]["aprovador_id"] == op.solicitante_id for a in vigentes):
                    raise Bloqueio("aprovacao_externa_ausente", "nenhuma aprovação vigente é de outra pessoa")
                alvo = self.executor.estado_alvo(self.conn, conteudo["matricula"], bloquear=True)
                if hash_canonico(alvo) != op.hash_alvo:
                    raise Bloqueio("alvo_alterado", "o ato mudou depois das aprovações")
                novo = self.executor.aplicar(self.conn, conteudo, chave_idempotencia=id_op)
                self.ledger.anexar(self.conn, "operacao_executada", id_op, {
                    "hash_solicitacao": h, "hash_alvo_antes": op.hash_alvo, "hash_alvo_depois": hash_canonico(novo),
                    "aprovadores": sorted(a["envelope"]["aprovador_id"] for a in vigentes),
                    "executado_por": executor_usuario["id"]})
        except Bloqueio as b:
            self._registrar_pos_bloqueio(id_op, b, executor_usuario["id"])
            raise
        self._checkpoint_ao_terminar(id_op)
        return self.visao_operacional(id_op)

    # ---------- visões ----------
    @staticmethod
    def _autorizar_leitura(op: Operacao, usuario: dict, auditoria: bool = False):
        """Registrador externo lê tudo. Na visão operacional, usuários da serventia titular; na auditoria, só o
        oficial da titular."""
        if usuario["papel"] == "registrador_externo":
            return
        if auditoria and usuario["papel"] != "oficial":
            raise Proibido()
        if usuario.get("serventia") != op.serventia_titular:
            raise Proibido()

    def visao_operacional(self, id_op, usuario: dict | None = None) -> dict:
        """Sem usuário: chamada interna (resposta de criar, decidir, executar), sem checagem de acesso."""
        op = self._operacao(id_op)
        if usuario is not None:
            self._autorizar_leitura(op, usuario)
        conteudo = self._conteudo(id_op)
        alvo = self.executor.estado_alvo(self.conn, conteudo["matricula"])
        return {"id_operacao": id_op, "estado": op.state, "tipo_operacao": op.tipo_operacao,
                "conteudo": conteudo, "hash_solicitacao": op.hash_atual, "alvo": alvo,
                "hash_alvo": op.hash_alvo, "versao_politica": op.versao_politica, "audiencia": self.audiencia,
                "codigo_operacao": op.codigo_operacao, "nivel_piso": op.nivel_piso, "nivel_final": op.nivel_final,
                "vagas": op.vagas, "ia": op.ia, "excecao": op.excecao,
                "quorum_exigido": op.quorum_exigido, "aprovacoes": sorted(op.aprovacoes),
                "faltam": max(0, op.quorum_exigido - len(op.aprovacoes)) if op.state in NAO_TERMINAIS else 0,
                "vagas_pendentes": op.vagas_pendentes(),
                "justificativa_quorum": op.regras_acionadas, "papeis_permitidos": op.papeis_permitidos,
                "prazo": op.prazo, "tentativas_bloqueadas": len(op.bloqueios)}

    def visao_auditoria(self, id_op, usuario: dict) -> dict:
        eventos = self.ledger.eventos(self.conn, id_op)
        if not eventos:
            raise NaoEncontrado(id_op)
        op = Operacao.reconstruir(id_op, eventos)
        self._autorizar_leitura(op, usuario, auditoria=True)
        return {"id_operacao": id_op, "estado_reconstruido": op.state,
                "versoes_do_conteudo": op.historico_hashes, "eventos": eventos}

    def exportar_ledger(self) -> list[dict]:
        return self.ledger.eventos(self.conn)


class AgendadorCheckpoints:
    """Thread de fundo que emite checkpoints periódicos enquanto o serviço está no ar.

    Recebe um Servico com conexão própria, porque a conexão psycopg não é segura para uso
    simultâneo entre threads. O callback opcional `fechar` encerra essa conexão no shutdown.
    """

    def __init__(self, servico: Servico, intervalo_s: int, fechar=None):
        self.servico = servico
        self.intervalo_s = intervalo_s
        self._fechar = fechar
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    def iniciar(self) -> None:
        if self.intervalo_s <= 0 or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._laco, name="checkpoints", daemon=True)
        self._thread.start()

    def _laco(self) -> None:
        while not self._parar.wait(self.intervalo_s):
            try:
                self.servico.emitir_checkpoint_se_necessario(self.intervalo_s)
            except Exception:
                log.exception("falha no checkpoint periódico")

    def parar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._fechar is not None:
            self._fechar()
            self._fechar = None
