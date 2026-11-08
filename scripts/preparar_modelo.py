"""Prepara o modelo único da EP4: chaves, dataset, treino, assinatura e evidências.

O script é idempotente. Se já existe um modelo com assinatura válida, ele informa a versão e
encerra sem retreinar. O treino do modelo completo é uma etapa explícita, não um efeito colateral
da demo ou do relatório.

    python scripts/preparar_modelo.py --n 10000 --seed 42
"""
import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from ref04 import cripto  # noqa: E402
from ref04.fontes import FonteSnapshot  # noqa: E402
from ref04.ia import gerador, treinar  # noqa: E402
from ref04.ia.modelo import ModeloRisco  # noqa: E402

SNAPSHOT = RAIZ / "dados" / "snapshot_exemplo.json"
CHAVE_PRIVADA = RAIZ / "chaves_modelo" / "modelo.key"
CHAVE_PUBLICA = RAIZ / "chaves" / "modelo.pub"
MODELOS = RAIZ / "modelos"
EVIDENCIAS = RAIZ / "evidencias"


def _chaves(privada: Path, publica: Path):
    """Garante o par de chaves. A privada é criada uma vez; a pública é derivada dela."""
    if privada.exists():
        chave_privada = cripto.carregar_privada(privada)
    else:
        chave_privada = cripto.gerar_chave()
        cripto.salvar_privada(chave_privada, privada)
        print(f"chave privada criada em {privada}")
    esperada = cripto.publica_b64(chave_privada)
    if publica.exists():
        atual = cripto.carregar_publica_b64(publica)
        if atual != esperada:
            raise SystemExit(f"a chave pública em {publica} não corresponde à chave privada em {privada}; "
                             "remova a pública para derivá-la de novo")
    else:
        try:
            cripto.salvar_publica(chave_privada, publica)
        except PermissionError:
            raise SystemExit(f"sem permissão para gravar {publica}. Se a pasta foi criada pelo container, "
                             f"ela pertence ao root; corrija com: sudo chown -R $(id -u):$(id -g) {publica.parent}")
        print(f"chave pública criada em {publica}")
    return chave_privada, esperada


def _modelo_valido(modelos: Path, publica_b64: str) -> ModeloRisco | None:
    if not (Path(modelos) / "metadados.json").exists():
        return None
    return ModeloRisco.carregar(modelos, publica_b64)


def _gerar_dados(caminho: Path, seed: int, n: int) -> None:
    fonte = FonteSnapshot(SNAPSHOT)
    solicitacoes = gerador.gerar(seed, n, [fonte.ato(m) for m in fonte.matriculas()])
    gerador.gravar(solicitacoes, caminho)
    print(f"{len(solicitacoes)} solicitações geradas em {caminho}")


def _descrever_dados(caminho: Path) -> tuple[int, str | None]:
    """Quantidade de solicitações no arquivo e prefixo de seed do primeiro id (ex.: "s42-")."""
    linhas = [linha for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]
    prefixo = json.loads(linhas[0])["id"].split("-", 1)[0] + "-" if linhas else None
    return len(linhas), prefixo


def garantir_dados(dados: Path, seed: int, n: int, explicito: bool) -> None:
    """Gera o dataset se ele não existir. Um arquivo com outra quantidade ou outra seed nunca é usado em
    silêncio: no caminho padrão ele é regerado (o gerador é determinístico pela seed); num caminho
    informado com --dados, o preparo para com a explicação."""
    if not dados.exists():
        _gerar_dados(dados, seed, n)
        return
    quantidade, prefixo = _descrever_dados(dados)
    if quantidade == n and prefixo == f"s{seed}-":
        return
    divergencia = (f"{dados} tem {quantidade} solicitações com ids '{prefixo}...', "
                   f"mas o preparo pede {n} com a seed {seed}")
    if explicito:
        raise SystemExit(f"{divergencia}. Informe outro --dados ou ajuste --n e --seed.")
    print(f"{divergencia}: gerando de novo")
    _gerar_dados(dados, seed, n)


def executar(*, n: int = 10000, seed: int = 42, dados: Path | None = None, modelos: Path = MODELOS,
             evidencias: Path = EVIDENCIAS, chave_privada: Path = CHAVE_PRIVADA,
             chave_publica: Path = CHAVE_PUBLICA, forcar: bool = False) -> dict:
    chave, publica_b64 = _chaves(Path(chave_privada), Path(chave_publica))
    explicito = dados is not None
    dados = Path(dados) if explicito else dados_padrao(seed)

    if not forcar:
        existente = _modelo_valido(Path(modelos), publica_b64)
        if existente is not None:
            print(f"modelo {existente.versao} já está assinado e válido em {modelos}; use --forcar para retreinar")
            return {"versao_modelo": existente.versao, "reaproveitado": True}

    garantir_dados(dados, seed, n, explicito)

    resultado = treinar.executar(dados, modelos, evidencias, chave_assinatura=chave)
    if _modelo_valido(Path(modelos), publica_b64) is None:
        raise SystemExit("o modelo treinado não passou na verificação de assinatura e sha256")
    resultado["reaproveitado"] = False
    return resultado


def dados_padrao(seed: int) -> Path:
    return RAIZ / "dados" / f"solicitacoes_{seed}.jsonl"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Prepara o modelo único da EP4, assinado e pronto para a demo.")
    ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--dados", type=Path, default=None, help="dataset; gerado com --n e --seed se não existir")
    ap.add_argument("--modelos", type=Path, default=MODELOS)
    ap.add_argument("--evidencias", type=Path, default=EVIDENCIAS)
    ap.add_argument("--chave-privada", type=Path, default=CHAVE_PRIVADA)
    ap.add_argument("--chave-publica", type=Path, default=CHAVE_PUBLICA)
    ap.add_argument("--forcar", action="store_true", help="retreina mesmo com modelo válido")
    a = ap.parse_args(argv)
    r = executar(n=a.n, seed=a.seed, dados=a.dados, modelos=a.modelos, evidencias=a.evidencias,
                 chave_privada=a.chave_privada, chave_publica=a.chave_publica, forcar=a.forcar)
    if r["reaproveitado"]:
        return 0
    print(f"modelo {r['versao_modelo']} ({r['modelo']}, {r['calibracao']}): F1 macro {r['f1_macro']}, "
          f"Brier {r['brier']}, ECE {r['ece']}, acurácia piso {r['acuracia_piso']} → final {r['acuracia_final']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
