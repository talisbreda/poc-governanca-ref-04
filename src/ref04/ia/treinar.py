"""Treino e avaliação do classificador de risco calibrado.

Treina na partição `treino`, escolhe o método de calibração (sigmoid ou isotonic) pelo menor Brier
na `validacao` e reporta as métricas só no `holdout`. Além das métricas do RIA01 (F1, Brier, ECE e
diagrama de confiabilidade), compara a acurácia do piso sozinho com a de max(piso, sugestão) e conta
elevações corretas, indevidas e omitidas (primeiras medidas do RIA03).

    python -m ref04.ia.treinar --dados dados/solicitacoes_42.jsonl --saida modelos --evidencias evidencias
"""
import argparse
import hashlib
import json
import logging
from pathlib import Path

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .. import politica
from ..canonico import canonico
from ..cripto import assinar
from .atributos import NOMES, vetor

CLASSES = [1, 2, 3]
FAIXAS_ECE = 10

log = logging.getLogger(__name__)


def carregar(caminho) -> list[dict]:
    with open(caminho, encoding="utf-8") as f:
        return [json.loads(linha) for linha in f if linha.strip()]


def matriz(solicitacoes: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X = np.array([vetor(s) for s in solicitacoes])
    y = np.array([s["nivel_rotulo"] for s in solicitacoes])
    piso = np.array([s["nivel_piso"] for s in solicitacoes])
    return X, y, piso


def _estimador(tipo: str, seed: int):
    if tipo == "gb":
        return HistGradientBoostingClassifier(random_state=seed)
    return Pipeline([("escala", StandardScaler()), ("lr", LogisticRegression(max_iter=2000))])


def brier_multiclasse(y: np.ndarray, P: np.ndarray) -> float:
    alvo = np.array([[float(c == r) for c in CLASSES] for r in y])
    return float(np.mean(np.sum((P - alvo) ** 2, axis=1)))


def ece_top_label(y: np.ndarray, P: np.ndarray, faixas: int = FAIXAS_ECE) -> tuple[float, list[dict]]:
    """Expected Calibration Error da classe prevista, com faixas de confiança de largura igual."""
    confianca = P.max(axis=1)
    acerto = np.array(CLASSES)[P.argmax(axis=1)] == y
    limites = np.linspace(0, 1, faixas + 1)
    detalhe, ece = [], 0.0
    for i in range(faixas):
        dentro = (confianca > limites[i]) & (confianca <= limites[i + 1]) if i else (confianca <= limites[1])
        n = int(dentro.sum())
        if n:
            conf, acur = float(confianca[dentro].mean()), float(acerto[dentro].mean())
            ece += n / len(y) * abs(acur - conf)
            detalhe.append({"faixa": [round(float(limites[i]), 2), round(float(limites[i + 1]), 2)], "n": n,
                            "confianca_media": round(conf, 4), "acuracia": round(acur, 4)})
    return float(ece), detalhe


def treinar(treino: list[dict], validacao: list[dict], tipo: str = "lr", seed: int = 0):
    Xt, yt, _ = matriz(treino)
    Xv, yv, _ = matriz(validacao)
    candidatos = {}
    for metodo in ("sigmoid", "isotonic"):
        modelo = CalibratedClassifierCV(_estimador(tipo, seed), method=metodo, cv=5).fit(Xt, yt)
        candidatos[metodo] = (brier_multiclasse(yv, modelo.predict_proba(Xv)), modelo)
    escolhido = min(candidatos, key=lambda m: candidatos[m][0])
    return candidatos[escolhido][1], escolhido, {m: round(b, 4) for m, (b, _) in candidatos.items()}


def _razao(numerador: int, denominador: int) -> float:
    return float(numerador) / float(denominador) if denominador else 0.0


def avaliar(modelo, holdout: list[dict]) -> dict:
    X, y, piso = matriz(holdout)
    P = modelo.predict_proba(X)
    sugestao = np.array(CLASSES)[P.argmax(axis=1)]
    final = np.maximum(piso, sugestao)
    ece, faixas = ece_top_label(y, P)
    elevou, precisava = final > piso, y > piso
    elevacoes = {"necessarias": int(precisava.sum()), "corretas": int((elevou & precisava).sum()),
                 "indevidas": int((elevou & ~precisava).sum()), "omitidas": int((~elevou & precisava).sum())}
    aprovacoes_piso = np.array([len(politica.vagas_do_nivel(int(n))) for n in piso])
    aprovacoes_final = np.array([len(politica.vagas_do_nivel(int(n))) for n in final])
    extras = aprovacoes_final - aprovacoes_piso
    return {
        "n_holdout": int(len(y)),
        "f1_por_classe": {str(c): round(float(f), 4) for c, f in zip(CLASSES, f1_score(y, sugestao, labels=CLASSES,
                                                                                      average=None))},
        "f1_macro": round(float(f1_score(y, sugestao, labels=CLASSES, average="macro")), 4),
        "brier": round(brier_multiclasse(y, P), 4),
        "ece": round(ece, 4),
        "faixas_confiabilidade": faixas,
        "matriz_confusao": {"classes": CLASSES, "linhas_rotulo_colunas_sugestao":
                            confusion_matrix(y, sugestao, labels=CLASSES).tolist()},
        "acuracia_piso": round(float(np.mean(piso == y)), 4),
        "acuracia_final": round(float(np.mean(final == y)), 4),
        "elevacoes": elevacoes,
        "taxa_elevacao": round(float(elevou.mean()), 4),
        "precisao_elevacoes": round(_razao(elevacoes["corretas"], elevacoes["corretas"] + elevacoes["indevidas"]), 4),
        "recall_elevacoes": round(_razao(elevacoes["corretas"], elevacoes["necessarias"]), 4),
        "niveis_finais": {str(c): int((final == c).sum()) for c in CLASSES},
        "custo_aprovacoes": {"piso_medio": round(float(aprovacoes_piso.mean()), 4),
                             "final_medio": round(float(aprovacoes_final.mean()), 4),
                             "extras_medio": round(float(extras.mean()), 4),
                             "extras_total": int(extras.sum())},
        "violacoes_do_piso": int(np.sum(final < piso)),
    }


def coeficientes_medios(modelo) -> dict | None:
    """Coeficientes e escala médios entre os modelos da validação cruzada, para explicar a sugestão."""
    pipelines = [c.estimator for c in modelo.calibrated_classifiers_]
    if not all(isinstance(p, Pipeline) for p in pipelines):
        return None
    return {"coeficientes": np.mean([p.named_steps["lr"].coef_ for p in pipelines], axis=0).round(6).tolist(),
            "media": np.mean([p.named_steps["escala"].mean_ for p in pipelines], axis=0).round(6).tolist(),
            "escala": np.mean([p.named_steps["escala"].scale_ for p in pipelines], axis=0).round(6).tolist()}


def _texto6(valor) -> str:
    return f"{float(valor):.6f}"


def serializar_explicacao(explicacao: dict | None) -> dict | None:
    """Converte a explicação para texto com 6 casas, porque o JSON canônico recusa floats."""
    if not explicacao:
        return None
    return {"coeficientes": [[_texto6(v) for v in linha] for linha in explicacao["coeficientes"]],
            "media": [_texto6(v) for v in explicacao["media"]],
            "escala": [_texto6(v) for v in explicacao["escala"]]}


def diagrama_svg(faixas: list[dict]) -> str:
    """Diagrama de confiabilidade: acurácia observada por faixa de confiança, contra a diagonal ideal."""
    x0, y0, lado = 50, 20, 300
    px = lambda v: x0 + v * lado  # noqa: E731
    py = lambda v: y0 + (1 - v) * lado  # noqa: E731
    partes = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 370" font-family="Arial, sans-serif">',
              f'<rect x="{x0}" y="{y0}" width="{lado}" height="{lado}" fill="#fff" stroke="#888"/>']
    for f in faixas:
        a, b = f["faixa"]
        partes.append(f'<rect x="{px(a) + 2:.1f}" y="{py(f["acuracia"]):.1f}" width="{(b - a) * lado - 4:.1f}" '
                      f'height="{f["acuracia"] * lado:.1f}" fill="#b4c3de" stroke="#2f4a7e"/>')
        partes.append(f'<circle cx="{px(f["confianca_media"]):.1f}" cy="{py(f["acuracia"]):.1f}" r="3" fill="#2f4a7e"/>')
    partes.append(f'<line x1="{px(0)}" y1="{py(0)}" x2="{px(1)}" y2="{py(1)}" stroke="#555" stroke-dasharray="4 3"/>')
    for v in (0, 0.5, 1):
        partes.append(f'<text x="{px(v)}" y="{y0 + lado + 15}" font-size="10" text-anchor="middle">{v}</text>')
        partes.append(f'<text x="{x0 - 6}" y="{py(v) + 3}" font-size="10" text-anchor="end">{v}</text>')
    partes += [f'<text x="{x0 + lado / 2}" y="{y0 + lado + 32}" font-size="11" text-anchor="middle">confiança prevista</text>',
               f'<text x="14" y="{y0 + lado / 2}" font-size="11" text-anchor="middle" '
               f'transform="rotate(-90 14 {y0 + lado / 2})">acurácia observada</text>', "</svg>"]
    return "\n".join(partes)


def relatorio_md(r: dict) -> str:
    e = r["elevacoes"]
    linhas = [f"# Avaliação do classificador de risco ({r['modelo']}, calibração {r['calibracao']})", "",
              f"Dados: `{r['dados']}` (seed {r['seed_dados']}). Holdout: {r['n_holdout']} solicitações.", "",
              "| Métrica | Valor |", "|---|---|"]
    linhas += [f"| F1 nível {c} | {v} |" for c, v in r["f1_por_classe"].items()]
    linhas += [f"| F1 macro | {r['f1_macro']} |", f"| Brier (multiclasse) | {r['brier']} |",
               f"| ECE (10 faixas) | {r['ece']} |", f"| Acurácia do piso sozinho | {r['acuracia_piso']} |",
               f"| Acurácia de max(piso, IA) | {r['acuracia_final']} |",
               f"| Taxa de elevação | {r['taxa_elevacao']:.1%} |",
               f"| Precisão das elevações | {r['precisao_elevacoes']:.1%} |",
               f"| Recall das elevações | {r['recall_elevacoes']:.1%} |",
               f"| Violações do piso | {r['violacoes_do_piso']} |", "",
               f"Elevações: {e['necessarias']} necessárias; {e['corretas']} corretas, {e['indevidas']} indevidas, "
               f"{e['omitidas']} omitidas.", "",
               f"Distribuição dos níveis finais: {r['niveis_finais']['1']} nível 1, "
               f"{r['niveis_finais']['2']} nível 2, {r['niveis_finais']['3']} nível 3.", "",
               f"Custo em aprovações: piso médio {r['custo_aprovacoes']['piso_medio']:.2f}, "
               f"max(piso, IA) médio {r['custo_aprovacoes']['final_medio']:.2f}, "
               f"extras por solicitação {r['custo_aprovacoes']['extras_medio']:.2f}, "
               f"extras no holdout {r['custo_aprovacoes']['extras_total']}.", "",
               "A IA só eleva o nível, então o custo extra em aprovações é o preço de reduzir risco, "
               "não um efeito colateral.", "",
               f"Brier na validação por método de calibração: {r['brier_validacao']}.", "",
               "Matriz de confusão (linhas: rótulo; colunas: sugestão; níveis 1, 2, 3):", ""]
    linhas += ["    " + "  ".join(f"{v:5d}" for v in linha) for linha in r["matriz_confusao"]["linhas_rotulo_colunas_sugestao"]]
    return "\n".join(linhas) + "\n"


def executar(dados, saida, evidencias, tipo: str = "lr", seed: int = 0, chave_assinatura=None) -> dict:
    solicitacoes = carregar(dados)
    por_particao = {p: [s for s in solicitacoes if s["particao"] == p] for p in ("treino", "validacao", "holdout")}
    modelo, metodo, brier_validacao = treinar(por_particao["treino"], por_particao["validacao"], tipo, seed)
    resultado = {"modelo": tipo, "calibracao": metodo, "brier_validacao": brier_validacao, "dados": Path(dados).name,
                 "seed_dados": solicitacoes[0]["id"].split("-")[0].removeprefix("s"), **avaliar(modelo, por_particao["holdout"])}
    saida, evidencias = Path(saida), Path(evidencias)
    saida.mkdir(parents=True, exist_ok=True)
    evidencias.mkdir(parents=True, exist_ok=True)
    joblib.dump(modelo, saida / "modelo.joblib")
    metadados = {"sha256": hashlib.sha256((saida / "modelo.joblib").read_bytes()).hexdigest(), "atributos": NOMES,
                 "classes": CLASSES, "modelo": tipo, "calibracao": metodo, "seed_dados": resultado["seed_dados"],
                 "explicacao": serializar_explicacao(coeficientes_medios(modelo))}
    if chave_assinatura is None:
        log.warning("metadados do modelo gravados sem assinatura: o serviço vai recusar o modelo")
    else:
        metadados["assinatura"] = assinar(chave_assinatura, canonico(metadados))
    (saida / "metadados.json").write_text(json.dumps(metadados, indent=2), encoding="utf-8")
    resultado["versao_modelo"] = metadados["sha256"][:16]
    (evidencias / "ia_avaliacao.json").write_text(json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8")
    (evidencias / "ia_avaliacao.md").write_text(relatorio_md(resultado), encoding="utf-8")
    (evidencias / "ia_confiabilidade.svg").write_text(diagrama_svg(resultado["faixas_confiabilidade"]), encoding="utf-8")
    return resultado


def main(argv=None):
    ap = argparse.ArgumentParser(description="Treina e avalia o classificador de risco calibrado.")
    ap.add_argument("--dados", required=True, help="arquivo gerado por ref04.ia.gerador")
    ap.add_argument("--saida", default="modelos")
    ap.add_argument("--evidencias", default="evidencias")
    ap.add_argument("--modelo", choices=["lr", "gb"], default="lr")
    ap.add_argument("--seed", type=int, default=0, help="seed do gradient boosting")
    a = ap.parse_args(argv)
    r = executar(a.dados, a.saida, a.evidencias, a.modelo, a.seed)
    print(f"modelo {r['versao_modelo']} ({r['modelo']}, {r['calibracao']}): F1 macro {r['f1_macro']}, "
          f"Brier {r['brier']}, ECE {r['ece']}, acurácia piso {r['acuracia_piso']} → final {r['acuracia_final']}")


if __name__ == "__main__":
    main()
