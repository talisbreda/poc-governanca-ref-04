"""RF07: visualização estática do ledger exportado, da cadeia e dos checkpoints.

A página é gerada apenas a partir da exportação de `GET /ledger/exportacao`. Não há frontend na
API, nenhuma chamada de rede no navegador e nenhum dado pessoal: o payload passa por uma lista de
permissão antes de aparecer no HTML.

    python scripts/visualizar.py --exportacao exportado/ledger.json
    python scripts/visualizar.py --exportacao exportado/ledger.json --seq 12 --operacao <id>
"""
import argparse
import hashlib
import html
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from ref04 import checkpoints as checkpoints_mod  # noqa: E402
from ref04 import merkle  # noqa: E402
from ref04.verificador import verificar_cadeia, verificar_prova  # noqa: E402

CAMPOS_CRIACAO = ("codigo_operacao", "tipo_operacao", "nivel_piso", "nivel_final", "versao_politica",
                  "quorum_exigido", "campos", "excecao")
CAMPOS_IA = ("aplicada", "sugestao", "versao_modelo", "sinais")


def _curto(valor: str, tamanho: int = 10) -> str:
    return valor[:tamanho] + "..." if len(valor) > tamanho else valor


def _e(valor) -> str:
    return html.escape(str(valor))


def campos_permitidos(evento: dict) -> dict:
    """Lista de permissão do payload. Qualquer tipo não listado aparece sem campos."""
    payload = evento.get("payload") or {}
    tipo = evento.get("tipo")
    if tipo == "operacao_criada":
        dados = {k: payload[k] for k in CAMPOS_CRIACAO if k in payload}
        if isinstance(payload.get("ia"), dict):
            dados["ia"] = {k: payload["ia"][k] for k in CAMPOS_IA if k in payload["ia"]}
        return dados
    if tipo in ("aprovacao_registrada", "recusa_registrada"):
        return {"vaga": payload["vaga"]} if "vaga" in payload else {}
    if tipo == "operacao_executada":
        return {"aprovadores": len(payload.get("aprovadores") or [])}
    if tipo == "tentativa_bloqueada":
        return {"motivo": payload["motivo"]} if "motivo" in payload else {}
    return {}


def escolher_operacao(eventos: list[dict], escolhida: str | None = None) -> str | None:
    contagem, ordem = Counter(), {}
    for evento in eventos:
        id_op = evento.get("id_operacao")
        if id_op:
            contagem[id_op] += 1
            ordem.setdefault(id_op, len(ordem))
    if escolhida:
        return escolhida if escolhida in contagem else None
    return max(contagem, key=lambda k: (contagem[k], -ordem[k])) if contagem else None


def escolher_seq(eventos: list[dict], checkpoints: list[dict], seq: int | None = None) -> int | None:
    if seq is not None:
        return seq
    if checkpoints:
        return max(checkpoints, key=lambda c: c["tamanho"])["tamanho"]
    return eventos[-1]["seq"] if eventos else None


def _limitar(eventos: list[dict], max_eventos: int) -> tuple[list[dict | None], int]:
    limite = max(2, max_eventos)
    if len(eventos) <= limite:
        return list(eventos), 0
    inicio = limite // 2
    fim = limite - inicio
    return list(eventos[:inicio]) + [None] + list(eventos[-fim:]), len(eventos) - limite


def svg_cadeia(eventos: list[dict], max_eventos: int = 200) -> str:
    """SVG vertical da cadeia. Acima do limite, mostra os primeiros, os últimos e um bloco de omissão."""
    visiveis, omitidos = _limitar(eventos, max_eventos)
    altura_linha, altura = 46, 40 + len(visiveis) * 46
    partes = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 {altura}" '
              f'font-family="Arial, sans-serif">',
              '<defs><marker id="seta" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">'
              '<path d="M0,0 L8,4 L0,8 z" fill="#555"/></marker></defs>',
              f'<text x="16" y="22" font-size="14" font-weight="bold">Cadeia de eventos</text>']
    y, anterior = 34, None
    for evento in visiveis:
        if evento is None:
            partes.append(f'<rect x="20" y="{y}" width="780" height="38" fill="#f4e6c8" stroke="#a37"/>')
            partes.append(f'<text x="34" y="{y + 24}" font-size="12">{omitidos} eventos omitidos</text>')
            y += altura_linha
            anterior = None
            continue
        if anterior is not None:
            partes.append(f'<line x1="34" y1="{anterior}" x2="34" y2="{y}" stroke="#555" marker-end="url(#seta)"/>')
        partes.append(f'<rect x="20" y="{y}" width="780" height="38" fill="#fff" stroke="#888"/>')
        partes.append(f'<text x="32" y="{y + 24}" font-size="11">seq {_e(evento["seq"])}</text>')
        partes.append(f'<text x="92" y="{y + 24}" font-size="11">{_e(evento["tipo"])}</text>')
        partes.append(f'<text x="270" y="{y + 24}" font-size="11" font-family="monospace">'
                      f'{_e(_curto(evento["hash_evento"]))}</text>')
        partes.append(f'<text x="440" y="{y + 24}" font-size="11" font-family="monospace">'
                      f'{_e(_curto(evento["hash_anterior"]))}</text>')
        partes.append(f'<text x="610" y="{y + 24}" font-size="11">{_e(evento["registrado_em"])}</text>')
        anterior = y + 38
        y += altura_linha
    partes.append("</svg>")
    return "\n".join(partes)


def _raiz(eventos: list[dict], tamanho: int) -> str | None:
    if tamanho < 0 or tamanho > len(eventos):
        return None
    return merkle.raiz([merkle.folha(e["hash_evento"]) for e in eventos[:tamanho]]).hex()


def _tabela_checkpoints(checkpoints: list[dict], chave: str) -> str:
    if not checkpoints:
        return ("<p>Nenhum checkpoint. Sem checkpoint, o truncamento após o último evento "
                "não é detectável.</p>")
    linhas = ["<table><thead><tr><th>Tamanho</th><th>Raiz</th><th>Emitido em</th>"
              "<th>Último evento</th><th>Assinatura</th></tr></thead><tbody>"]
    for cp in sorted(checkpoints, key=lambda c: c["tamanho"]):
        valida = checkpoints_mod.assinatura_valida(cp, chave)
        linhas.append(f"<tr><td>{_e(cp['tamanho'])}</td><td><code>{_e(_curto(cp['raiz'], 16))}</code></td>"
                      f"<td>{_e(cp['emitido_em'])}</td><td><code>{_e(_curto(cp['hash_ultimo_evento']))}</code></td>"
                      f"<td class=\"{'ok' if valida else 'ruim'}\">{'válida' if valida else 'inválida'}</td></tr>")
    return "\n".join(linhas + ["</tbody></table>"])


def _merkle_html(eventos: list[dict], checkpoints: list[dict]) -> str:
    if not checkpoints:
        return "<p>Não há checkpoint para comparar com a raiz recalculada.</p>"
    cp = max(checkpoints, key=lambda c: c["tamanho"])
    calculada = _raiz(eventos, cp["tamanho"])
    if calculada is None:
        return (f"<p class=\"ruim\">O checkpoint cobre {_e(cp['tamanho'])} eventos, mas a exportação tem "
                f"{_e(len(eventos))}. A raiz não pode ser recalculada.</p>")
    confere = calculada == cp["raiz"]
    return (f"<p>Raiz do checkpoint de {_e(cp['tamanho'])} eventos:</p>"
            f"<p><code>{_e(cp['raiz'])}</code></p>"
            f"<p>Raiz recalculada:</p><p><code>{_e(calculada)}</code></p>"
            f"<p class=\"{'ok' if confere else 'ruim'}\">"
            f"{'A raiz confere.' if confere else 'A raiz é divergente.'}</p>")


def _prova_html(eventos: list[dict], checkpoints: list[dict], chave: str, seq: int | None) -> str:
    if not checkpoints:
        return "<p>Não há checkpoint para gerar prova de inclusão.</p>"
    cp = max(checkpoints, key=lambda c: c["tamanho"])
    tamanho = cp["tamanho"]
    if seq is None:
        return "<p>Não há evento para provar.</p>"
    if not 1 <= seq <= tamanho:
        return (f"<p class=\"aviso\">O evento seq {_e(seq)} está fora do checkpoint de {_e(tamanho)} eventos. "
                "A prova não é gerada para não produzir uma prova inválida.</p>")
    if tamanho > len(eventos):
        return (f"<p class=\"ruim\">O checkpoint cobre {_e(tamanho)} eventos, mas a exportação tem "
                f"{_e(len(eventos))}.</p>")
    try:
        prova = checkpoints_mod.prova(eventos, seq, tamanho)
    except IndexError as ex:
        return f"<p class=\"aviso\">{_e(ex)}</p>"
    valida = verificar_prova(prova, checkpoints, chave)
    caminho = "".join(f"<li><code>{_e(h)}</code></li>" for h in prova["caminho"]) or "<li>vazio</li>"
    return (f"<p>Evento seq {_e(seq)} na árvore de {_e(tamanho)} eventos.</p>"
            f"<p>Resultado: <strong class=\"{'ok' if valida else 'ruim'}\">"
            f"{'prova válida' if valida else 'prova inválida'}</strong></p>"
            f"<p>Caminho de auditoria:</p><ol>{caminho}</ol>")


def _auditoria_html(eventos: list[dict], id_op: str | None) -> str:
    if id_op is None:
        return "<p>Nenhuma operação no ledger.</p>"
    selecionados = [e for e in eventos if e.get("id_operacao") == id_op]
    linhas = [f"<p>Operação <code>{_e(id_op)}</code>, {_e(len(selecionados))} eventos.</p>",
              "<table><thead><tr><th>Seq</th><th>Tipo</th><th>Hash</th><th>Campos permitidos</th>"
              "</tr></thead><tbody>"]
    for evento in selecionados:
        campos = json.dumps(campos_permitidos(evento), ensure_ascii=False, sort_keys=True)
        linhas.append(f"<tr><td>{_e(evento['seq'])}</td><td>{_e(evento['tipo'])}</td>"
                      f"<td><code>{_e(_curto(evento['hash_evento'], 16))}</code></td>"
                      f"<td><pre>{_e(campos)}</pre></td></tr>")
    return "\n".join(linhas + ["</tbody></table>"])


def gerar_pagina(exportacao: dict, caminho_entrada: str = "", hash_arquivo: str = "",
                 gerado_em: str | None = None, seq: int | None = None, operacao: str | None = None,
                 max_eventos: int = 200, checkpoints: list[dict] | None = None) -> str:
    eventos = exportacao.get("eventos") or []
    chave = exportacao.get("chave_publica_servico") or ""
    cps = checkpoints if checkpoints is not None else (exportacao.get("checkpoints") or [])
    rel = verificar_cadeia(eventos, chave, cps)
    id_op = escolher_operacao(eventos, operacao)
    seq_escolhido = escolher_seq(eventos, cps, seq)
    gerado_em = gerado_em or datetime.now(timezone.utc).isoformat(timespec="seconds")
    problemas = "".join(f"<li>{_e(p)}</li>" for p in rel.problemas)
    primeiro = eventos[0]["seq"] if eventos else "sem eventos"
    ultimo = eventos[-1]["seq"] if eventos else "sem eventos"
    situacao = "íntegra" if rel.integro else "problemas encontrados"
    if not eventos:
        aviso_vazio = "<p class=\"aviso\">A exportação não contém eventos.</p>"
    else:
        aviso_vazio = ""
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>RF07: cadeia do ledger REF-04</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 24px; color: #222; }}
h1 {{ font-size: 22px; }} h2 {{ font-size: 17px; margin-top: 28px; }}
table {{ border-collapse: collapse; width: 100%; margin: 8px 0; }}
th, td {{ border: 1px solid #ccc; padding: 5px 7px; text-align: left; vertical-align: top; font-size: 12px; }}
th {{ background: #eef1f6; }} code, pre {{ font-family: monospace; font-size: 11px; }}
pre {{ margin: 0; white-space: pre-wrap; }}
.ok {{ color: #1b6b2a; }} .ruim {{ color: #a11; }} .aviso {{ background: #fff4d6; padding: 8px; }}
footer {{ margin-top: 32px; border-top: 1px solid #ccc; padding-top: 10px; font-size: 11px; color: #555; }}
</style>
</head>
<body>
<h1>Auditoria do ledger REF-04</h1>
<p>Página estática gerada a partir de uma exportação. Nenhum recurso é carregado da rede.</p>
{aviso_vazio}
<section id="resumo"><h2>Resumo</h2>
<p>Eventos: <strong>{_e(len(eventos))}</strong>. Primeiro seq: {_e(primeiro)}. Último seq: {_e(ultimo)}.
Checkpoints: <strong>{_e(len(cps))}</strong>.</p>
<p>Verificação: <strong class="{'ok' if rel.integro else 'ruim'}">{_e(situacao)}</strong>.</p>
{f'<ul class="ruim">{problemas}</ul>' if rel.problemas else '<p class="ok">Nenhum problema encontrado.</p>'}
</section>
<section id="cadeia"><h2>Cadeia</h2>
{svg_cadeia(eventos, max_eventos)}
</section>
<section id="checkpoints"><h2>Checkpoints</h2>
{_tabela_checkpoints(cps, chave)}
</section>
<section id="merkle"><h2>Raiz de Merkle</h2>
{_merkle_html(eventos, cps)}
<p>Eventos posteriores ao último checkpoint ficam fora da garantia de truncamento.</p>
</section>
<section id="prova"><h2>Prova de inclusão</h2>
{_prova_html(eventos, cps, chave, seq_escolhido)}
</section>
<section id="auditoria"><h2>Auditoria</h2>
{_auditoria_html(eventos, id_op)}
</section>
<footer>
<p>Arquivo de entrada: <code>{_e(caminho_entrada)}</code></p>
<p>Hash do arquivo: <code>{_e(hash_arquivo)}</code></p>
<p>Gerado em: {_e(gerado_em)}</p>
<p>Página estática. A verificação usa apenas os dados desta exportação.</p>
</footer>
</body>
</html>
"""


def ler_checkpoints(caminho) -> list[dict]:
    with open(caminho, encoding="utf-8") as f:
        return [json.loads(linha) for linha in f if linha.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gera uma página estática de auditoria do ledger exportado.")
    ap.add_argument("--exportacao", type=Path, required=True)
    ap.add_argument("--checkpoints", type=Path, default=None)
    ap.add_argument("--saida", type=Path, default=RAIZ / "exportado" / "cadeia.html")
    ap.add_argument("--seq", type=int, default=None)
    ap.add_argument("--operacao", default=None)
    ap.add_argument("--max-eventos", type=int, default=200)
    a = ap.parse_args(argv)

    try:
        bruto = a.exportacao.read_bytes()
        exportacao = json.loads(bruto)
    except (OSError, ValueError) as ex:
        print(f"não foi possível ler a exportação: {ex}", file=sys.stderr)
        return 2
    if not isinstance(exportacao, dict) or "eventos" not in exportacao:
        print("exportação inválida: falta a chave 'eventos'", file=sys.stderr)
        return 2
    cps = None
    if a.checkpoints is not None:
        try:
            cps = ler_checkpoints(a.checkpoints)
        except (OSError, ValueError) as ex:
            print(f"não foi possível ler os checkpoints: {ex}", file=sys.stderr)
            return 2

    pagina = gerar_pagina(exportacao, caminho_entrada=str(a.exportacao),
                          hash_arquivo=hashlib.sha256(bruto).hexdigest(), seq=a.seq,
                          operacao=a.operacao, max_eventos=a.max_eventos, checkpoints=cps)
    a.saida.parent.mkdir(parents=True, exist_ok=True)
    a.saida.write_text(pagina, encoding="utf-8")
    print(f"página gerada em {a.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
