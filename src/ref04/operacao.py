"""Máquina de estados de uma operação, reconstruída a partir dos eventos do ledger.

O estado nunca é guardado em coluna mutável: ele é derivado da trilha de evidências.
"""
from transitions import Machine

ESTADOS = ["criada", "em_aprovacao", "aprovada", "executada", "recusada", "expirada"]

# Campos obrigatórios de operacao_criada na política atual. Evento sem um deles é recusado.
CAMPOS_OPERACAO_CRIADA = (
    "hash_solicitacao", "hash_alvo", "versao_politica", "quorum_exigido",
    "papeis_permitidos", "regras_acionadas", "solicitante_id", "prazo", "tipo_operacao", "campos",
    "codigo_operacao", "nivel_piso", "nivel_final", "vagas", "serventia_titular", "ia", "excecao",
)
NAO_TERMINAIS = ["criada", "em_aprovacao", "aprovada"]

TRANSICOES = [
    {"trigger": "aprovar", "source": ["criada", "em_aprovacao"], "dest": "aprovada", "conditions": "quorum_atingido"},
    {"trigger": "aprovar", "source": ["criada", "em_aprovacao"], "dest": "em_aprovacao"},
    {"trigger": "alterar", "source": NAO_TERMINAIS, "dest": "criada"},
    {"trigger": "recusar", "source": NAO_TERMINAIS, "dest": "recusada"},
    {"trigger": "executar", "source": "aprovada", "dest": "executada"},
    {"trigger": "expirar", "source": NAO_TERMINAIS, "dest": "expirada"},
]


class Operacao:
    def __init__(self, id_operacao: str):
        self.id = id_operacao
        self.aprovacoes: dict[str, dict] = {}   # aprovador_id -> payload, só do conteúdo atual
        self.bloqueios: list[dict] = []
        self.historico_hashes: list[str] = []
        Machine(model=self, states=ESTADOS, transitions=TRANSICOES, initial="criada",
                auto_transitions=False)

    def vagas_ocupadas(self) -> set[int]:
        return {p["vaga"] for p in self.aprovacoes.values() if "vaga" in p}

    def vagas_pendentes(self) -> list[str]:
        """Papéis que ainda faltam, em ordem de vaga. A vaga da exceção diz que é do próprio solicitante."""
        if self.state not in NAO_TERMINAIS:
            return []
        ocupadas = self.vagas_ocupadas()
        return [self._rotulo(i, v) for i, v in enumerate(self.vagas) if i not in ocupadas]

    def _rotulo(self, i: int, vaga: dict) -> str:
        rotulo = " ou ".join(vaga["papeis"])
        if self.excecao and self.excecao["vaga"] == i:
            rotulo += " (o solicitante, por exceção)"
        return rotulo

    def quorum_atingido(self) -> bool:
        return self.vagas_ocupadas() == set(range(len(self.vagas)))

    def aplicar_evento(self, ev: dict):
        t, p = ev["tipo"], ev["payload"]
        if t == "operacao_criada":
            for k in CAMPOS_OPERACAO_CRIADA:
                setattr(self, k, p[k])
            self.hash_atual = p["hash_solicitacao"]
            self.historico_hashes.append(self.hash_atual)
        elif t == "conteudo_alterado":
            self.aprovacoes.clear()          # aprovações do conteúdo anterior deixam de valer
            self.hash_atual = p["hash_novo"]
            self.historico_hashes.append(self.hash_atual)
            self.alterar()
        elif t == "aprovacao_registrada":
            if p["envelope"]["hash_solicitacao"] == self.hash_atual:
                self.aprovacoes[p["envelope"]["aprovador_id"]] = p
            self.aprovar()
        elif t == "recusa_registrada":
            self.recusar()
        elif t == "operacao_executada":
            self.executar()
        elif t == "operacao_expirada":
            self.expirar()
        elif t == "tentativa_bloqueada":
            self.bloqueios.append(p)

    @classmethod
    def reconstruir(cls, id_operacao: str, eventos: list[dict]) -> "Operacao":
        op = cls(id_operacao)
        for ev in eventos:
            try:
                op.aplicar_evento(ev)
            except (KeyError, ValueError) as ex:
                raise LookupError(id_operacao) from ex
        if not hasattr(op, "hash_atual"):
            raise LookupError(id_operacao)
        return op
