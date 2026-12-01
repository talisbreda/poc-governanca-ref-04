"""Piso de regras (versionado), derivado do catálogo de operações críticas.

Ver docs/operacoes-criticas.md. O piso usa apenas atributos verificados pelo sistema
(tipo de operação e campos afetados), nunca o que o solicitante declara. O classificador
de risco pode sugerir um nível maior; o nível final é o máximo entre os dois.

A aprovação é organizada em vagas: cada aprovação válida ocupa uma vaga compatível com
o papel do aprovador, e o quórum é atingido quando todas as vagas estão ocupadas.

Quem pede não aprova, com uma exceção: quando a vaga do papel do solicitante não tem outro
ocupante possível na serventia, ele mesmo a ocupa com uma aprovação assinada. As demais vagas
continuam exigindo outras pessoas.
"""
import re

VERSAO = "piso-v3"

PAPEIS_APROVADORES = {"oficial", "substituto", "registrador_externo"}
PAPEIS_SOLICITANTES = {"oficial", "substituto", "escrevente"}

ATRIBUTOS_IDENTIDADE = {"nome", "nome_apos_casamento", "sexo", "data_nascimento", "cpf"}

CATALOGO = {
    "OP-01": {"descricao": "retificação de atributo não identificador", "nivel": 1, "implementada": True},
    "OP-02": {"descricao": "retificação de atributo de identidade", "nivel": 2, "implementada": True},
    "OP-03": {"descricao": "retificação de filiação", "nivel": 3, "implementada": True},
    "OP-04": {"descricao": "cancelamento de ato (exclusão lógica)", "nivel": 3, "implementada": True},
    "OP-05": {"descricao": "cadastro de aprovador", "nivel": 3, "implementada": True},
    "OP-06": {"descricao": "averbação de reconhecimento de paternidade ou maternidade", "nivel": 3,
              "implementada": False},
    "OP-07": {"descricao": "averbação de alteração de prenome e gênero", "nivel": 2, "implementada": False},
    "OP-08": {"descricao": "averbação de divórcio ou separação", "nivel": 2, "implementada": False},
    "OP-09": {"descricao": "liberação de certidão de inteiro teor com dados restritos", "nivel": 2,
              "implementada": False},
}

_PAPEL_INDEXADO = re.compile(r"^(?P<papel>[a-z_]+)\[")


class VagaIndisponivel(ValueError):
    """A aprovação não cabe em nenhuma vaga livre. O motivo vira bloqueio no serviço."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def codigo_do_campo(campo: str) -> str:
    """Código do catálogo para um campo de retificação, pelo atributo exato."""
    atributo = campo.rsplit(".", 1)[-1]
    indexado = _PAPEL_INDEXADO.match(campo)
    if (indexado and indexado["papel"] == "genitor") or campo.startswith("genitor.") or atributo == "filiacao":
        return "OP-03"
    if atributo in ATRIBUTOS_IDENTIDADE:
        return "OP-02"
    return "OP-01"


def _regra(codigo: str, campos: list[str] | None = None) -> str:
    item = CATALOGO[codigo]
    alvo = f" ({', '.join(campos)})" if campos else ""
    return f"{codigo}: {item['descricao']}{alvo} exige nível {item['nivel']}"


def classificar(conteudo: dict) -> dict:
    """Identifica a operação do catálogo e o nível do piso, com as regras acionadas."""
    if conteudo["tipo_operacao"] == "cancelamento":
        return {"versao_politica": VERSAO, "codigo_operacao": "OP-04", "nivel_piso": CATALOGO["OP-04"]["nivel"],
                "regras_acionadas": [_regra("OP-04")]}
    campos_por_codigo: dict[str, list[str]] = {}
    for alteracao in conteudo["alteracoes"]:
        campos_por_codigo.setdefault(codigo_do_campo(alteracao["campo"]), []).append(alteracao["campo"])
    codigos = sorted(campos_por_codigo, key=lambda c: (-CATALOGO[c]["nivel"], c))
    return {"versao_politica": VERSAO, "codigo_operacao": codigos[0], "nivel_piso": CATALOGO[codigos[0]]["nivel"],
            "regras_acionadas": [_regra(c, campos_por_codigo[c]) for c in codigos]}


def vagas_do_nivel(nivel: int) -> list[dict]:
    """Composição de aprovação exigida por nível. `titular`: o aprovador deve ser da serventia dona do ato."""
    if nivel == 1:
        return [{"papeis": ["oficial", "substituto"], "titular": True}]
    vagas = [{"papeis": ["oficial"], "titular": True}, {"papeis": ["substituto"], "titular": True}]
    if nivel >= 3:
        vagas.append({"papeis": ["registrador_externo"], "titular": False})
    return vagas


def preencher_vaga(vagas: list[dict], ocupadas: set[int], papel: str, serventia: str,
                   serventia_titular: str) -> int:
    """Devolve o índice da primeira vaga livre compatível ou levanta VagaIndisponivel."""
    do_papel = [i for i, v in enumerate(vagas) if papel in v["papeis"]]
    if not do_papel:
        raise VagaIndisponivel("papel_inadequado")
    da_serventia = [i for i in do_papel if not vagas[i]["titular"] or serventia == serventia_titular]
    if not da_serventia:
        raise VagaIndisponivel("serventia_nao_titular")
    livres = [i for i in da_serventia if i not in ocupadas]
    if not livres:
        raise VagaIndisponivel("papel_ja_representado")
    return livres[0]


def excecao_do_solicitante(vagas: list[dict], papel_solicitante: str, solicitante_habilitado: bool,
                           outros_do_papel: int) -> dict | None:
    """Vaga que o próprio solicitante pode ocupar, ou None.

    Vale só com duas ou mais vagas (níveis 2 e 3), para uma vaga titular que aceite apenas o papel do
    solicitante, quando ele é aprovador ativo desse papel na serventia e ninguém mais o é. No nível 1, a
    única vaga aceita dois papéis, então a exceção nunca se aplica e ninguém executa sozinho.
    """
    if len(vagas) < 2 or not solicitante_habilitado or outros_do_papel:
        return None
    for i, vaga in enumerate(vagas):
        if vaga["titular"] and vaga["papeis"] == [papel_solicitante]:
            return {"vaga": i, "papel": papel_solicitante, "motivo": "vaga_sem_outro_ocupante"}
    return None


def regra_da_excecao(excecao: dict) -> str:
    return (f"exceção: a vaga de {excecao['papel']} não tem outro ocupante ativo na serventia; "
            "o solicitante a ocupa com aprovação assinada")
