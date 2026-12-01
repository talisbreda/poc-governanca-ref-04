from typing import Literal, Optional, Union

from pydantic import BaseModel, Field, model_validator

# Valores aceitos em uma alteração: sem float, para manter a canonicalização estável.
ValorCampo = Optional[Union[str, int, bool]]


class Alteracao(BaseModel):
    campo: str = Field(min_length=1, description="Caminho do campo, como registrado.nome")
    valor_novo: ValorCampo


class SolicitacaoEntrada(BaseModel):
    tipo_operacao: Literal["retificacao", "cancelamento"]
    matricula: str = Field(min_length=1)
    alteracoes: list[Alteracao] = []
    finalidade: str = Field(min_length=1, description="Declarada pelo solicitante")
    justificativa: str = Field(min_length=1, description="Declarada pelo solicitante")

    @model_validator(mode="after")
    def _coerente(self):
        if self.tipo_operacao == "retificacao" and not self.alteracoes:
            raise ValueError("retificação exige ao menos uma alteração")
        if self.tipo_operacao == "cancelamento" and self.alteracoes:
            raise ValueError("cancelamento não leva alterações")
        return self


class Envelope(BaseModel):
    """O que cada aprovador assina. Vincula a decisão ao conteúdo exato, ao estado
    do alvo, à política vigente, ao destino (audiência) e a uma janela de validade."""
    versao_envelope: Literal[1] = 1
    id_operacao: str
    decisao: Literal["aprova", "recusa"]
    hash_solicitacao: str
    hash_alvo: str
    versao_politica: str
    finalidade: str
    audiencia: str
    aprovador_id: str
    nonce: str = Field(min_length=16)
    emitido_em: str
    expira_em: str


class DecisaoEntrada(BaseModel):
    envelope: Envelope
    assinatura: str


class AprovadorEntrada(BaseModel):
    id: str
    nome: str
    papel: Literal["oficial", "substituto", "escrevente", "registrador_externo"]
    serventia: str
    chave_publica: str


class EnvelopeEndosso(BaseModel):
    """O que cada endossante assina para autorizar o cadastro de um aprovador (OP-05).
    Vincula o endosso aos dados exatos do novo aprovador, ao destino e a uma janela de validade."""
    versao_envelope: Literal[1] = 1
    tipo: Literal["endosso_cadastro"] = "endosso_cadastro"
    hash_aprovador: str
    audiencia: str
    endossante_id: str
    nonce: str = Field(min_length=16)
    emitido_em: str
    expira_em: str


class Endosso(BaseModel):
    envelope: EnvelopeEndosso
    assinatura: str


class CadastroEntrada(BaseModel):
    aprovador: AprovadorEntrada
    endossos: list[Endosso] = []
