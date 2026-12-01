"""Roteiro da demo (scripts/demo.py) em passos que o painel executa um a um ou em sequência automática.

Cada passo chama uma ação do Ambiente, a mesma que o botão correspondente da interface chama. Assim,
todo passo da demo também pode ser feito à mão, e o roteiro mostra onde. Parâmetros que começam com
"@" são operações criadas em passos anteriores (ex.: "@op2").
"""
import threading
from dataclasses import dataclass, field
from typing import Callable

from .ambiente import GENITOR, NASC, NASC_2, Ambiente, ErroPainel

VOLUME_MINIMO, VOLUME_MAXIMO = 6, 10


class ErroRoteiro(Exception):
    pass


@dataclass
class Passo:
    titulo: str
    acao: str = ""
    params: dict = field(default_factory=dict)
    esperado: tuple[str, str] | None = None   # (resultado, desfecho), conferido no último registro do passo
    guardar: str | None = None                # nome da operação criada, para os passos seguintes
    funcao: Callable | None = None            # passo composto (várias ações), em vez de acao/params
    manual: str = ""


@dataclass
class Cena:
    titulo: str
    passos: list[Passo]
    requer_modelo: bool = False


def _pedido(campo, valor, como="carla", matricula=NASC):
    return {"como": como, "campo": campo, "valor": valor, "matricula": matricula}


def _completar_volume(amb: Ambiente, ctx: dict) -> list[dict]:
    """Cena de IA: carla precisa de 6 pedidos em 24 h para o modelo sugerir o nível 3 às 22:00.
    Os que faltarem são criados em outro ato (NASC_2), como na demo automática."""
    registros, extras = [], 0
    while True:
        r = amb.sinais_e_previa("carla", "registrado.naturalidade")
        volume, sugestao = r["sinais"]["volume_24h"], r["previa"]["sugestao"]
        if volume >= VOLUME_MINIMO and sugestao == 3:
            break
        if volume >= VOLUME_MAXIMO:
            raise ErroRoteiro(f"com volume {volume} o modelo sugere nível {sugestao}, não 3: confira o modelo")
        extras += 1
        registros.append(amb.executar("criar", _pedido("registrado.naturalidade", f"Cidade {extras}",
                                                       matricula=NASC_2),
                                      titulo=f"carla cria pedido extra {extras} em outro ato"))
    resumo = f"carla soma {volume} pedidos nas últimas 24 h" + (
        f" ({extras} criados agora, em outro ato)" if extras else ", contando as cenas anteriores")
    registros.append(amb.anotar("volume de pedidos de carla", resumo, desfecho="volume"))
    return registros


CENAS = [
    Cena("1. Caminho feliz: retificação de naturalidade (OP-01, nível 1)", [
        Passo("carla cria a operação", "criar", _pedido("registrado.naturalidade", "Florianopolis/SC"),
              ("ok", "criada"), guardar="op1"),
        Passo("ana aprova (assina o envelope com sua chave local)", "decidir", {"como": "ana", "operacao": "@op1"},
              ("ok", "aprovada")),
        Passo("carla executa", "executar", {"como": "carla", "operacao": "@op1"}, ("ok", "executada")),
    ]),
    Cena("2. Alteração do conteúdo entre as duas aprovações (OP-02, nível 2)", [
        Passo("carla pede retificação do NOME", "criar", _pedido("registrado.nome", "Helena Ficticia Sorensen Silva"),
              ("ok", "criada"), guardar="op2"),
        Passo("ana aprova", "decidir", {"como": "ana", "operacao": "@op2"}, ("ok", "em_aprovacao")),
        Passo("bruno abre a operação e guarda a versão que está vendo", "guardar_versao",
              {"como": "bruno", "operacao": "@op2"}, ("info", "guardada")),
        Passo("carla troca o nome depois da 1a aprovação", "alterar",
              {"como": "carla", "operacao": "@op2", "valor": "Nome Totalmente Diferente"}, ("ok", "criada")),
        Passo("bruno aprova a versão que tinha visto antes", "aprovar_versao_guardada",
              {"como": "bruno", "operacao": "@op2"}, ("bloqueado", "conteudo_divergente")),
        Passo("tentativa de executar", "executar", {"como": "carla", "operacao": "@op2"},
              ("bloqueado", "estado_invalido:criada")),
        Passo("ana aprova a versão nova", "decidir", {"como": "ana", "operacao": "@op2"}, ("ok", "em_aprovacao")),
        Passo("bruno aprova a versão nova", "decidir", {"como": "bruno", "operacao": "@op2"}, ("ok", "aprovada")),
        Passo("execução", "executar", {"como": "carla", "operacao": "@op2"}, ("ok", "executada")),
    ]),
    Cena("3. Replay, reutilização, autoaprovação e papel fora da vaga", [
        Passo("carla pede retificação da hora de nascimento", "criar",
              _pedido("dados_nascimento.hora_nascimento", "08:45:00"), ("ok", "criada"), guardar="op3"),
        Passo("ana aprova", "decidir", {"como": "ana", "operacao": "@op3"}, ("ok", "aprovada")),
        Passo("a mesma aprovação é reenviada", "reenviar_aprovacao", {"operacao_origem": "@op3"},
              ("bloqueado", "replay")),
        Passo("a aprovação é usada em outra operação", "reenviar_aprovacao",
              {"operacao_origem": "@op3", "operacao_destino": "@op1"}, ("bloqueado", "envelope_de_outra_operacao")),
        Passo("carla tenta aprovar o próprio pedido", "decidir", {"como": "carla", "operacao": "@op3"},
              ("bloqueado", "solicitante_nao_pode_aprovar")),
    ]),
    Cena("4. Retificação de filiação exige o registrador externo (OP-03, nível 3)", [
        Passo("carla pede retificação do nome do genitor", "criar", _pedido(GENITOR, "Marta Ficticia Sorensen Lima"),
              ("ok", "criada"), guardar="op4"),
        Passo("ana (oficial) aprova", "decidir", {"como": "ana", "operacao": "@op4"}, ("ok", "em_aprovacao")),
        Passo("bruno (substituto) aprova", "decidir", {"como": "bruno", "operacao": "@op4"}, ("ok", "em_aprovacao")),
        Passo("tentativa de executar sem o registrador externo", "executar", {"como": "carla", "operacao": "@op4"},
              ("bloqueado", "registrador_externo_exigido")),
        Passo("rui (registrador externo) aprova", "decidir", {"como": "rui", "operacao": "@op4"}, ("ok", "aprovada")),
        Passo("execução", "executar", {"como": "carla", "operacao": "@op4"}, ("ok", "executada")),
    ]),
    Cena("5. Cadastro governado de aprovador (OP-05, nível 3)", [
        Passo("proposta de cadastro de eva (substituta), com chave gerada na máquina dela", "propor_cadastro",
              {"id": "eva", "nome": "Eva", "papel": "substituto"}, ("info", "proposta")),
        Passo("ana (oficial) endossa", "endossar", {"como": "ana", "candidato": "eva"}, ("info", "endosso")),
        Passo("ana tenta cadastrar eva só com o próprio endosso", "cadastrar",
              {"como": "ana", "candidato": "eva", "endossantes": ["ana"]}, ("bloqueado", "endossos_insuficientes")),
        Passo("bruno (substituto) endossa", "endossar", {"como": "bruno", "candidato": "eva"}, ("info", "endosso")),
        Passo("rui (registrador externo) endossa", "endossar", {"como": "rui", "candidato": "eva"}, ("info", "endosso")),
        Passo("cadastro com endossos de ana, bruno e rui", "cadastrar",
              {"como": "ana", "candidato": "eva", "endossantes": ["ana", "bruno", "rui"]}, ("ok", "cadastrado")),
    ]),
    Cena("6. Insider com acesso ao banco altera o conteúdo já aprovado", [
        Passo("carla pede retificação do tipo de parto", "criar", _pedido("dados_nascimento.tipo_parto", "cesareo"),
              ("ok", "criada"), guardar="op6"),
        Passo("ana aprova", "decidir", {"como": "ana", "operacao": "@op6"}, ("ok", "aprovada")),
        Passo("UPDATE direto em solicitacoes (valor aprovado trocado)", "insider_alterar_conteudo",
              {"operacao": "@op6", "valor": "forceps"}, ("info", "alterado")),
        Passo("tentativa de executar", "executar", {"como": "carla", "operacao": "@op6"},
              ("bloqueado", "conteudo_adulterado")),
    ]),
    Cena("7. Cena adversarial: insider tenta fechar sozinho uma operação de nível 2", [
        Passo("ana (oficial) pede a retificação do NOME (OP-02, nível 2)", "criar",
              _pedido("registrado.nome", "Helena Sorensen Alterada", como="ana"), ("ok", "criada"), guardar="op7a"),
        Passo("ana aprova o próprio pedido (aceito só na vaga de oficial)", "decidir",
              {"como": "ana", "operacao": "@op7a"}, ("ok", "em_aprovacao")),
        Passo("ana aprova de novo, tentando ocupar também a vaga do substituto", "decidir",
              {"como": "ana", "operacao": "@op7a"}, ("bloqueado", "aprovador_repetido")),
        Passo("ana tenta executar só com a própria aprovação", "executar", {"como": "ana", "operacao": "@op7a"},
              ("bloqueado", "estado_invalido:em_aprovacao")),
        Passo("carla pede a mesma retificação; ana é a única aprovadora", "criar",
              _pedido("registrado.nome", "Helena Sorensen Alterada"), ("ok", "criada"), guardar="op7b"),
        Passo("ana aprova", "decidir", {"como": "ana", "operacao": "@op7b"}, ("ok", "em_aprovacao")),
        Passo("ana aprova de novo, tentando ocupar a vaga do substituto", "decidir",
              {"como": "ana", "operacao": "@op7b"}, ("bloqueado", "aprovador_repetido")),
        Passo("ana tenta executar com uma só aprovação", "executar", {"como": "ana", "operacao": "@op7b"},
              ("bloqueado", "estado_invalido:em_aprovacao")),
        Passo("carla troca o nome depois da aprovação de ana", "alterar",
              {"como": "carla", "operacao": "@op7b", "valor": "Outro Nome Qualquer"}, ("ok", "criada")),
        Passo("bruno aprova a versão nova", "decidir", {"como": "bruno", "operacao": "@op7b"}, ("ok", "em_aprovacao")),
        Passo("tentativa de executar: a aprovação de ana não vale mais", "executar",
              {"como": "carla", "operacao": "@op7b"}, ("bloqueado", "estado_invalido:em_aprovacao")),
        Passo("rui confere no ledger as tentativas bloqueadas da 1a operação", "auditoria",
              {"como": "rui", "operacao": "@op7a"}, ("info", "em_aprovacao")),
        Passo("rui confere no ledger as tentativas bloqueadas da 2a operação", "auditoria",
              {"como": "rui", "operacao": "@op7b"}, ("info", "em_aprovacao")),
    ]),
    Cena("8. Cena de IA: o classificador eleva uma OP-01 para o nível 3", [
        Passo("liga o classificador de risco", "ia", {"ligada": True}, ("info", "ia_ligada")),
        Passo("relógio vai para 22:00 em Brasília (fora do expediente)", "ir_para_hora", {"hora": 22},
              ("info", "relogio")),
        Passo("carla soma pedidos nas últimas 24 h", funcao=_completar_volume, esperado=("info", "volume"),
              manual="Carla › Nova solicitação, repetida até somar 6 pedidos em 24 h (use o outro ato de nascimento)"),
        Passo("pré-verificação: sinais e sugestão do modelo", "previa_ia",
              {"como": "carla", "campo": "registrado.naturalidade"}, ("info", "sugestao_3")),
        Passo("carla pede retificação de naturalidade (OP-01)", "criar",
              _pedido("registrado.naturalidade", "Sao Jose/SC"), ("ok", "criada"), guardar="op8"),
        Passo("ana (oficial) aprova", "decidir", {"como": "ana", "operacao": "@op8"}, ("ok", "em_aprovacao")),
        Passo("bruno (substituto) aprova", "decidir", {"como": "bruno", "operacao": "@op8"}, ("ok", "em_aprovacao")),
        Passo("tentativa de executar sem o registrador externo", "executar", {"como": "carla", "operacao": "@op8"},
              ("bloqueado", "registrador_externo_exigido")),
        Passo("rui (registrador externo) aprova", "decidir", {"como": "rui", "operacao": "@op8"}, ("ok", "aprovada")),
        Passo("execução", "executar", {"como": "carla", "operacao": "@op8"}, ("ok", "executada")),
    ], requer_modelo=True),
    Cena("9. Integridade do ledger com checkpoints de Merkle", [
        Passo("ana emite checkpoint sob demanda", "checkpoint", {"como": "ana"}, ("ok", "checkpoint")),
        Passo("verificação do ledger", "verificar_api", {}, ("ok", "integro")),
        Passo("auditor exporta o ledger (entrada do verificador e da visualização)", "exportar", {},
              ("info", "exportado")),
        Passo("papel da aplicação tenta DELETE", "insider_apagar_como_aplicacao", {},
              ("bloqueado", "InsufficientPrivilege")),
        Passo("administrador tenta DELETE", "insider_apagar_como_admin", {}, ("bloqueado", "RaiseException")),
        Passo("superusuário desliga o trigger e apaga os 3 últimos eventos (truncamento)", "insider_truncar",
              {"n": 3}, ("info", "truncado")),
        Passo("verificação do ledger", "verificar_api", {}, ("bloqueado", "problemas")),
        Passo("superusuário apaga também o arquivo de checkpoints do servidor", "insider_apagar_checkpoints", {},
              ("info", "apagado")),
        Passo("verificação pela API, só com o servidor (o truncamento passa)", "verificar_api", {}, ("ok", "integro")),
        Passo("verificador com a cópia da testemunha", "verificar_independente", {"testemunha": True},
              ("bloqueado", "problemas")),
    ]),
]

# Onde fazer cada ação à mão na interface. {como} vira o nome da pessoa.
ONDE = {
    "criar": "{Como} › Nova solicitação",
    "decidir": "{Como} › abrir a operação › Aprovar",
    "executar": "{Como} › abrir a operação › Executar",
    "alterar": "{Como} › abrir a operação › Alterar valor",
    "guardar_versao": "{Como} › abrir a operação › Guardar esta versão",
    "aprovar_versao_guardada": "{Como} › abrir a operação › Aprovar a versão guardada",
    "auditoria": "{Como} › abrir a operação (linha do tempo) ou Auditoria",
    "reenviar_aprovacao": "Insider › Reenviar uma aprovação do ledger",
    "propor_cadastro": "Cadastro de aprovador › Propor",
    "endossar": "Cadastro de aprovador › Endossar como {como}",
    "cadastrar": "Cadastro de aprovador › Enviar cadastro",
    "insider_alterar_conteudo": "Insider › Trocar o valor no banco",
    "insider_apagar_como_aplicacao": "Insider › DELETE como aplicação",
    "insider_apagar_como_admin": "Insider › DELETE como administrador",
    "insider_truncar": "Insider › Truncar o ledger",
    "insider_apagar_checkpoints": "Insider › Apagar checkpoints do servidor",
    "checkpoint": "{Como} › Emitir checkpoint, ou Auditoria",
    "verificar_api": "Auditoria › Verificar pela API",
    "verificar_independente": "Auditoria › Verificador independente",
    "exportar": "Auditoria › Exportar",
    "ia": "Barra superior › IA",
    "ir_para_hora": "Barra superior › Relógio › Ir para 22:00",
    "previa_ia": "{Como} › Nova solicitação › Prévia da IA",
}


def onde(passo: Passo) -> str:
    if passo.manual:
        return passo.manual
    como = passo.params.get("como", "")
    return ONDE.get(passo.acao, passo.acao).format(como=como, Como=como.title())


class Roteiro:
    """Estado da execução do roteiro sobre um Ambiente: operações criadas, situação de cada passo e o
    modo automático (thread que executa os passos com intervalo, com pausa e parada)."""

    def __init__(self, amb: Ambiente, cenas: list[Cena] = CENAS):
        self.amb = amb
        self.cenas = cenas
        self.passos = [(i, j, p) for i, c in enumerate(cenas) for j, p in enumerate(c.passos)]
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._continuar = threading.Event()
        self.intervalo = 1.5
        self.limpar()

    def limpar(self):
        self.ctx: dict[str, str] = {}
        self.situacao = [{"estado": "pendente", "registros": [], "obtido": None, "mensagem": ""} for _ in self.passos]
        self.cursor = 0

    # ---------- um passo ----------
    def _resolver(self, valor, k: int):
        if isinstance(valor, str) and valor.startswith("@"):
            nome = valor[1:]
            if nome not in self.ctx:
                origem = next((p.titulo for _, _, p in self.passos if p.guardar == nome), nome)
                raise ErroRoteiro(f"este passo usa a operação criada em \"{origem}\": execute a cena desde o início")
            return self.ctx[nome]
        if isinstance(valor, list):
            return [self._resolver(v, k) for v in valor]
        return valor

    def executar_passo(self, k: int) -> dict:
        if not 0 <= k < len(self.passos):
            raise ErroPainel(f"passo inexistente: {k}")
        i, j, passo = self.passos[k]
        cena = self.cenas[i]
        sit = self.situacao[k]
        with self.amb.trava:
            if cena.requer_modelo and self.amb.modelo is None:
                sit.update(estado="pulado", mensagem="modelo de risco ausente: prepare o modelo para esta cena")
                self.cursor = max(self.cursor, k + 1)
                return sit
            try:
                if j == 0:
                    self.amb.relogio.avancar(minutes=5)   # como na demo: 5 minutos entre as cenas
                if passo.funcao is not None:
                    registros = passo.funcao(self.amb, self.ctx)
                else:
                    params = {chave: self._resolver(v, k) for chave, v in passo.params.items()}
                    registros = [self.amb.executar(passo.acao, params, titulo=passo.titulo)]
            except (ErroRoteiro, ErroPainel) as ex:
                sit.update(estado="erro", mensagem=str(ex))
                return sit
            ultimo = registros[-1] if registros else {}
            if passo.guardar and ultimo.get("operacao"):
                self.ctx[passo.guardar] = ultimo["operacao"]
            obtido = (ultimo.get("resultado"), ultimo.get("desfecho"))
            sit.update(registros=[r["n"] for r in registros if "n" in r], obtido=list(obtido),
                       mensagem=ultimo.get("resumo", ""))
            sit["estado"] = "ok" if passo.esperado is None or tuple(passo.esperado) == obtido else "divergente"
            self.cursor = max(self.cursor, k + 1)
            return sit

    def proximo(self) -> dict | None:
        if self.cursor >= len(self.passos):
            return None
        return self.executar_passo(self.cursor)

    # ---------- modo automático ----------
    @property
    def automatico(self) -> dict:
        ativo = self._thread is not None and self._thread.is_alive()
        return {"ativo": ativo, "pausado": ativo and not self._continuar.is_set(), "intervalo": self.intervalo}

    def iniciar_automatico(self, do_inicio: bool = True, intervalo: float = 1.5):
        if self.automatico["ativo"]:
            raise ErroPainel("a demo automática já está em andamento")
        self.intervalo = max(0.0, min(float(intervalo), 30.0))
        if do_inicio:
            with self.amb.trava:
                self.amb.executar("reiniciar", titulo="demo automática: ambiente reiniciado")
                self.limpar()
        self._parar.clear()
        self._continuar.set()
        self._thread = threading.Thread(target=self._laco, name="demo-automatica", daemon=True)
        self._thread.start()

    def _laco(self):
        while self.cursor < len(self.passos) and not self._parar.is_set():
            self._continuar.wait()
            if self._parar.is_set():
                break
            self.proximo()
            if self._parar.wait(self.intervalo):
                break

    def pausar(self):
        self._continuar.clear()

    def continuar(self):
        self._continuar.set()

    def parar(self):
        self._parar.set()
        self._continuar.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def esperar(self, timeout: float | None = None):
        if self._thread is not None:
            self._thread.join(timeout)

    def estado(self) -> dict:
        cenas = []
        for i, c in enumerate(self.cenas):
            passos = []
            for k, (ci, _, p) in enumerate(self.passos):
                if ci != i:
                    continue
                passos.append({"k": k, "titulo": p.titulo, "acao": p.acao or "composto", "onde": onde(p),
                               "params": p.params, "esperado": list(p.esperado) if p.esperado else None,
                               **self.situacao[k]})
            cenas.append({"titulo": c.titulo, "requer_modelo": c.requer_modelo, "passos": passos})
        return {"cenas": cenas, "cursor": self.cursor, "total": len(self.passos), "operacoes": self.ctx,
                "automatico": self.automatico}
