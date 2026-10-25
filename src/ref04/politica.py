"""Piso de regras (versionado).

O piso usa apenas atributos verificados pelo sistema (tipo de operação e campos
afetados), nunca o que o solicitante declara. Na EP3, o classificador de risco
poderá sugerir um quórum maior; o quórum final será o máximo entre os dois.
"""
VERSAO = "piso-v1"

PAPEIS_APROVADORES = {"oficial", "substituto"}
PAPEIS_SOLICITANTES = {"oficial", "substituto", "escrevente"}

# Atributos que compõem a identidade civil: retificá-los tem impacto maior.
ATRIBUTOS_IDENTIDADE = ("nome", "data_nascimento", "sexo", "cpf", "genitor", "filiacao")


def avaliar(conteudo: dict) -> dict:
    """Devolve o quórum mínimo, os papéis aceitos e a justificativa das regras acionadas."""
    regras = []
    if conteudo["tipo_operacao"] == "cancelamento":
        quorum = 2
        regras.append("R1: cancelamento de ato exige 2 aprovações")
    else:
        campos = [a["campo"] for a in conteudo["alteracoes"]]
        identidade = [c for c in campos if any(t in c for t in ATRIBUTOS_IDENTIDADE)]
        if identidade:
            quorum = 2
            regras.append(f"R2: retificação de atributo de identidade ({', '.join(identidade)}) exige 2 aprovações")
        else:
            quorum = 1
            regras.append("R3: retificação de atributo não identificador exige 1 aprovação")
    regras.append("R4: aprovador deve ter papel oficial ou substituto e ser distinto do solicitante")
    return {"versao_politica": VERSAO, "quorum_exigido": quorum,
            "papeis_permitidos": sorted(PAPEIS_APROVADORES), "regras_acionadas": regras}
