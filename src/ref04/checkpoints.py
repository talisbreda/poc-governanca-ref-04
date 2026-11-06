"""Checkpoints assinados da raiz de Merkle do ledger, gravados fora do banco.

Um checkpoint compromete o serviço com o conteúdo dos N primeiros eventos (análogo ao signed tree
head do RFC 6962). Guardado fora do banco, ele permite ao verificador detectar a remoção dos
últimos eventos (truncamento), que a hash chain sozinha não denuncia.
"""
import json
import threading
from pathlib import Path

from . import merkle
from .canonico import canonico
from .cripto import assinar, verificar
from .ledger import GENESE
from .tempo import iso

ARQUIVO = "checkpoints.jsonl"


def corpo(cp: dict) -> dict:
    """Campos cobertos pela assinatura."""
    return {k: cp[k] for k in ("versao", "tamanho", "raiz", "hash_ultimo_evento", "emitido_em")}


def emitir(eventos: list[dict], chave_servico, agora) -> dict:
    folhas = [merkle.folha(e["hash_evento"]) for e in eventos]
    cp = {"versao": 1, "tamanho": len(eventos), "raiz": merkle.raiz(folhas).hex(),
          "hash_ultimo_evento": eventos[-1]["hash_evento"] if eventos else GENESE, "emitido_em": iso(agora)}
    cp["assinatura"] = assinar(chave_servico, canonico(cp))
    return cp


def assinatura_valida(cp: dict, chave_publica_b64: str) -> bool:
    return verificar(chave_publica_b64, canonico(corpo(cp)), cp["assinatura"])


def prova(eventos: list[dict], seq: int, tamanho: int) -> dict:
    """Prova de inclusão do evento `seq` (a partir de 1) na árvore dos `tamanho` primeiros eventos."""
    if not 1 <= seq <= tamanho <= len(eventos):
        raise IndexError(f"evento {seq} fora de uma árvore de tamanho {tamanho}")
    folhas = [merkle.folha(e["hash_evento"]) for e in eventos[:tamanho]]
    return {"seq": seq, "tamanho": tamanho, "hash_evento": eventos[seq - 1]["hash_evento"],
            "caminho": [h.hex() for h in merkle.prova_inclusao(seq - 1, folhas)]}


class Repositorio:
    """Arquivo JSON Lines com os checkpoints emitidos, em diretório fora do banco."""

    def __init__(self, diretorio):
        self.caminho = Path(diretorio) / ARQUIVO
        self._trava = threading.RLock()   # serializa o agendador periódico e o checkpoint de término

    def gravar(self, cp: dict) -> None:
        with self._trava:
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
            with self.caminho.open("a", encoding="utf-8") as f:
                f.write(json.dumps(cp, ensure_ascii=False) + "\n")

    def gravar_se_novo(self, cp: dict) -> bool:
        """Grava só se o último checkpoint tiver tamanho ou raiz diferente."""
        with self._trava:
            ultimo = self.ultimo()
            if ultimo is not None and (ultimo["tamanho"], ultimo["raiz"]) == (cp["tamanho"], cp["raiz"]):
                return False
            self.gravar(cp)
            return True

    def listar(self) -> list[dict]:
        with self._trava:
            if not self.caminho.exists():
                return []
            return [json.loads(linha) for linha in self.caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]

    def ultimo(self) -> dict | None:
        with self._trava:
            cps = self.listar()
            return cps[-1] if cps else None
