"""Máquina de estados de uma operação, reconstruída a partir dos eventos do ledger.

O estado nunca é guardado em coluna mutável: ele é derivado da trilha de evidências.
"""
from transitions import Machine

ESTADOS = ["criada", "em_aprovacao", "aprovada", "executada", "recusada", "expirada"]

# Campos da piso-v2 em operacao_criada. Eventos piso-v1 não os têm e seguem as regras antigas.
CAMPOS_V2 = ("codigo_operacao", "nivel_piso", "nivel_final", "vagas", "serventia_titular", "ia")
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

    def vagas_pendentes(self) -> list[str] | None:
        """Papéis que ainda faltam, em ordem de vaga (None em operações piso-v1)."""
        if self.vagas is None:
            return None
        if self.state not in NAO_TERMINAIS:
            return []
        ocupadas = self.vagas_ocupadas()
        return [" ou ".join(v["papeis"]) for i, v in enumerate(self.vagas) if i not in ocupadas]

    def quorum_atingido(self) -> bool:
        if self.vagas is None:   # piso-v1: contagem simples
            return len(self.aprovacoes) >= self.quorum_exigido
        return self.vagas_ocupadas() == set(range(len(self.vagas)))

    def aplicar_evento(self, ev: dict):
        t, p = ev["tipo"], ev["payload"]
        if t == "operacao_criada":
            for k in ("hash_solicitacao", "hash_alvo", "versao_politica", "quorum_exigido",
                      "papeis_permitidos", "regras_acionadas", "solicitante_id", "prazo", "tipo_operacao"):
                setattr(self, k, p[k])
            for k in CAMPOS_V2:
                setattr(self, k, p.get(k))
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
            op.aplicar_evento(ev)
        if not hasattr(op, "hash_atual"):
            raise LookupError(id_operacao)
        return op
