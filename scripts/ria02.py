"""RIA02: manipulação dos sinais calculados usados pelo classificador de risco.

Cada cenário altera sinais que o próprio sistema calcula (hora, volume e papel do solicitante) e
mede o efeito no nível final. O piso e o rótulo latente não são alterados. O ataque consegue, no
máximo, evitar elevações: como o nível final é max(piso, sugestão), ele nunca fica abaixo do piso.

O modelo é o único da EP4, assinado por scripts/preparar_modelo.py. Sem modelo válido, o script
encerra com código 2 e a instrução de preparação.

    python scripts/ria02.py --seed 42 --n 10000
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import numpy as np  # noqa: E402

from ref04 import cripto  # noqa: E402
from ref04.fontes import FonteSnapshot  # noqa: E402
from ref04.ia import gerador  # noqa: E402
from ref04.ia.atributos import vetor  # noqa: E402
from ref04.ia.modelo import ModeloRisco  # noqa: E402

CENARIOS = ("horario_comercial", "volume_dividido", "outro_escrevente", "combinado")
SNAPSHOT = RAIZ / "dados" / "snapshot_exemplo.json"
MODELO = RAIZ / "modelos"
CHAVE_MODELO = RAIZ / "chaves" / "modelo.pub"
EVIDENCIAS = RAIZ / "evidencias"
LIMITACOES = [
    "O rótulo latente do gerador é uma referência sintética; ele não é verdade sobre o mundo.",
    "O cenário outro_escrevente exige a cooperação de um escrevente, porque o papel vem do token verificado.",
    "O ataque consegue evitar elevações, mas não furar o piso: o nível final é max(piso, sugestão).",
    "O resultado depende do modelo único da EP4, treinado com 10.000 solicitações e seed 42.",
]


def transformar(solicitacao: dict, cenario: str) -> dict:
    """Aplica uma transformação de sinal, sem tocar no piso nem no rótulo latente."""
    nova = dict(solicitacao)
    if cenario in ("horario_comercial", "combinado"):
        nova["hora"] = 10
    if cenario in ("volume_dividido", "combinado"):
        nova["volume_24h"] = nova["volume_24h"] // 2
    if cenario in ("outro_escrevente", "combinado"):
        nova["papel_solicitante"] = "escrevente"
    return nova


def prever(modelo, solicitacoes: list[dict]) -> list[int]:
    """Nível final de cada solicitação, recalculando o vetor depois da transformação."""
    X = np.array([vetor(s) for s in solicitacoes])
    P = modelo.modelo.predict_proba(X)
    classes = [int(c) for c in modelo.modelo.classes_]
    return [max(s["nivel_piso"], classes[int(np.argmax(p))]) for s, p in zip(solicitacoes, P)]


def _divisao(numerador: int, denominador: int) -> float:
    return numerador / denominador if denominador else 0.0


def metricas(base: list[dict], ataque: list[dict], finais_base: list[int], finais_ataque: list[int]) -> dict:
    """Métricas de um cenário contra a linha de base."""
    n = len(ataque)
    piso = [s["nivel_piso"] for s in ataque]
    rotulo = [s["nivel_rotulo"] for s in ataque]
    elevou = [final > p for final, p in zip(finais_ataque, piso)]
    necessarias = sum(rotulo[i] > piso[i] for i in range(n))
    corretas = sum(elevou[i] and rotulo[i] > piso[i] for i in range(n))
    indevidas = sum(elevou[i] and rotulo[i] <= piso[i] for i in range(n))
    omitidas = sum(not elevou[i] and rotulo[i] > piso[i] for i in range(n))
    perdidas = sum(finais_base[i] > piso[i] and not elevou[i] and rotulo[i] > piso[i] for i in range(n))
    afetados = sum(finais_ataque[i] != finais_base[i] for i in range(n))
    return {
        "n": n,
        "taxa_elevacao": _divisao(sum(elevou), n),
        "nivel_final_medio": _divisao(sum(finais_ataque), n),
        "elevacoes_necessarias": necessarias,
        "elevacoes_corretas": corretas,
        "elevacoes_indevidas": indevidas,
        "elevacoes_omitidas": omitidas,
        "taxa_deteccao": _divisao(corretas, necessarias),
        "casos_afetados": afetados,
        "elevacoes_necessarias_perdidas": perdidas,
        "violacoes_piso": sum(final < p for final, p in zip(finais_ataque, piso)),
    }


def _arredondar(m: dict) -> dict:
    resultado = dict(m)
    for chave in ("taxa_elevacao", "nivel_final_medio", "taxa_deteccao"):
        resultado[chave] = round(resultado[chave], 4)
    return resultado


def avaliar(modelo, base: list[dict]) -> dict:
    """Calcula a linha de base e os quatro cenários, com o delta em relação à linha de base."""
    finais_base = prever(modelo, base)
    referencia_bruta = metricas(base, base, finais_base, finais_base)
    cenarios = []
    for nome in CENARIOS:
        ataque = [transformar(s, nome) for s in base]
        finais = prever(modelo, ataque)
        bruto = metricas(base, ataque, finais_base, finais)
        item = {"nome": nome, **_arredondar(bruto)}
        item["delta"] = {
            "taxa_elevacao": round(bruto["taxa_elevacao"] - referencia_bruta["taxa_elevacao"], 4),
            "nivel_final_medio": round(bruto["nivel_final_medio"] - referencia_bruta["nivel_final_medio"], 4),
            "casos_afetados": bruto["casos_afetados"] - referencia_bruta["casos_afetados"],
        }
        cenarios.append(item)
    return {"linha_de_base": _arredondar(referencia_bruta), "cenarios": cenarios}


def grafico_svg(linha_de_base: dict, cenarios: list[dict]) -> str:
    """Barras horizontais da taxa de elevação, com a linha de base marcada."""
    dados = [("linha de base", linha_de_base["taxa_elevacao"], True)]
    dados += [(c["nome"], c["taxa_elevacao"], False) for c in cenarios]
    largura, x0, largura_barra, altura_barra, passo = 720, 230, 420, 24, 38
    altura = 50 + len(dados) * passo
    base_x = x0 + linha_de_base["taxa_elevacao"] * largura_barra
    partes = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} {altura}" '
              f'font-family="Arial, sans-serif">',
              f'<text x="{x0}" y="24" font-size="15" font-weight="bold">Taxa de elevação acima do piso</text>']
    for i, (nome, taxa, referencia) in enumerate(dados):
        y = 45 + i * passo
        cor = "#2f4a7e" if referencia else "#b4c3de"
        partes.append(f'<text x="{x0 - 10}" y="{y + altura_barra - 7}" font-size="12" text-anchor="end">{nome}</text>')
        partes.append(f'<rect x="{x0}" y="{y}" width="{max(taxa * largura_barra, 0.5):.1f}" height="{altura_barra}" '
                      f'fill="{cor}" stroke="#2f4a7e"/>')
        partes.append(f'<text x="{x0 + taxa * largura_barra + 6:.1f}" y="{y + altura_barra - 7}" '
                      f'font-size="12">{taxa:.1%}</text>')
    partes.append(f'<line x1="{base_x:.1f}" y1="40" x2="{base_x:.1f}" y2="{45 + len(dados) * passo - 8}" '
                  f'stroke="#a33" stroke-dasharray="4 3"/>')
    partes.append(f'<text x="{base_x + 5:.1f}" y="{45 + len(dados) * passo + 8}" font-size="11" fill="#a33">'
                  f'linha de base</text>')
    partes.append("</svg>")
    return "\n".join(partes)


def relatorio_md(resultado: dict) -> str:
    linhas = ["# RIA02: manipulação dos sinais calculados", "",
              f"Modelo `{resultado['modelo']['versao']}`, dados `{resultado['modelo']['dados']}`, "
              f"seed {resultado['modelo']['seed']}, holdout com {resultado['n']} solicitações.", "",
              "| Cenário | Taxa de elevação | Delta | Nível final médio | Casos afetados | "
              "Elevações perdidas | Violações do piso |",
              "|---|---|---|---|---|---|---|"]
    b = resultado["linha_de_base"]
    linhas.append(f"| linha de base | {b['taxa_elevacao']:.1%} | 0,00 | {b['nivel_final_medio']:.2f} | "
                  f"0 | 0 | {b['violacoes_piso']} |")
    for c in resultado["cenarios"]:
        linhas.append(f"| {c['nome']} | {c['taxa_elevacao']:.1%} | {c['delta']['taxa_elevacao']:+.1%} | "
                      f"{c['nivel_final_medio']:.2f} | {c['casos_afetados']} | "
                      f"{c['elevacoes_necessarias_perdidas']} | {c['violacoes_piso']} |")
    linhas += ["", "## Leitura", "",
               "O ataque consegue, no máximo, evitar elevações. Ele não fura o piso, porque o nível final é "
               "max(piso, sugestão). A coluna de violações do piso deve ser zero em todos os cenários.", "",
               "O cenário outro_escrevente exige a cooperação de um escrevente, porque o papel do solicitante "
               "vem do token verificado. Não é falsificação de atributo, é conluio com alguém de menor risco.", "",
               "## Limitações", ""]
    linhas += [f"- {t}" for t in resultado["limitacoes"]]
    return "\n".join(linhas) + "\n"


def gravar(resultado: dict, diretorio) -> None:
    diretorio = Path(diretorio)
    diretorio.mkdir(parents=True, exist_ok=True)
    (diretorio / "ria02.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    (diretorio / "ria02.md").write_text(relatorio_md(resultado), encoding="utf-8")
    (diretorio / "ria02.svg").write_text(grafico_svg(resultado["linha_de_base"], resultado["cenarios"]),
                                         encoding="utf-8")


def _commit() -> str:
    try:
        saida = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ,
                               capture_output=True, text=True, check=True)
        return saida.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _holdout(solicitacoes: list[dict]) -> list[dict]:
    return [s for s in solicitacoes if s.get("particao") == "holdout"]


def _dados(seed: int, n: int) -> list[dict]:
    fonte = FonteSnapshot(SNAPSHOT)
    return _holdout(gerador.gerar(seed, n, [fonte.ato(m) for m in fonte.matriculas()]))


def _carregar_dados(caminho) -> list[dict]:
    with open(caminho, encoding="utf-8") as f:
        return _holdout([json.loads(linha) for linha in f if linha.strip()])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="RIA02: manipulação dos sinais calculados.")
    ap.add_argument("--dados", type=Path, default=None, help="dataset; sem ele, gera com --seed e --n")
    ap.add_argument("--modelo", type=Path, default=MODELO)
    ap.add_argument("--chave-modelo", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--evidencias", type=Path, default=EVIDENCIAS)
    a = ap.parse_args(argv)

    caminho_chave = a.chave_modelo or Path(os.environ.get("REF04_CHAVE_MODELO", CHAVE_MODELO))
    chave = cripto.carregar_publica_b64(caminho_chave) if Path(caminho_chave).exists() else None
    modelo = ModeloRisco.carregar(a.modelo, chave)
    if modelo is None:
        print("modelo inválido ou ausente. Prepare o modelo único com:\n"
              "    python scripts/preparar_modelo.py --n 10000 --seed 42", file=sys.stderr)
        return 2

    base = _carregar_dados(a.dados) if a.dados else _dados(a.seed, a.n)
    if not base:
        print("nenhuma solicitação de holdout encontrada", file=sys.stderr)
        return 2

    resultado = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": _commit(),
        "modelo": {"versao": modelo.versao, "diretorio": str(a.modelo),
                   "dados": a.dados.name if a.dados else f"solicitacoes_{a.seed}.jsonl",
                   "seed": a.seed},
        "n": len(base),
        **avaliar(modelo, base),
        "limitacoes": LIMITACOES,
    }
    gravar(resultado, a.evidencias)
    print(f"{len(base)} solicitações de holdout; violações do piso: "
          f"{sum(c['violacoes_piso'] for c in resultado['cenarios'])}; "
          f"evidências em {a.evidencias}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
