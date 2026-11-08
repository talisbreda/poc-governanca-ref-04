"""Salva um snapshot dos atos da serventia na API do REF e registra a tentativa em evidências.

    export REF_API_URL=https://...   # URL base confirmada
    export REF_API_TOKEN=...         # nunca versionar
    python scripts/snapshot_ref.py --limite 100

O token nunca aparece na evidência. Se a configuração faltar ou a chamada falhar, o script grava
`evidencias/snapshot_ref.txt` com o motivo e encerra com código 2.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from ref04.fontes import FonteApiRef  # noqa: E402

INSTRUCAO = ("defina REF_API_URL e REF_API_TOKEN no ambiente (ou carregue o .env antes de rodar) "
             "e execute de novo")


def url_segura(url: str) -> str:
    """URL exibível na evidência: sem credenciais, query ou fragmento."""
    if not url:
        return "ausente"
    partes = urlsplit(url)
    if not partes.scheme or not partes.hostname:
        return "invalida"
    endereco = partes.hostname
    if partes.port:
        endereco += f":{partes.port}"
    return urlunsplit((partes.scheme, endereco, partes.path, "", ""))


def _limpar(texto: str, token: str) -> str:
    texto = " ".join(str(texto).split())
    if token:
        texto = texto.replace(token, "<oculto>")
    return texto[:300]


def _gravar(caminho: Path, linhas: list[str]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def coletar(url: str, token: str, limite: int, saida: Path, cliente=None) -> list[dict]:
    fonte = FonteApiRef(url, token, cliente=cliente)
    matriculas = fonte.matriculas(limite)
    atos = [fonte.ato(matricula) for matricula in matriculas]
    meta = {"fonte": "api-ref", "url": url_segura(url),
            "capturado_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps({"meta": meta, "atos": atos}, ensure_ascii=False, indent=2),
                     encoding="utf-8")
    return atos


def main(argv=None, cliente=None) -> int:
    ap = argparse.ArgumentParser(description="Salva um snapshot dos atos da serventia na API do REF.")
    ap.add_argument("--saida", type=Path, default=Path("dados/snapshot_ref.json"))
    ap.add_argument("--evidencias", type=Path, default=Path("evidencias"))
    ap.add_argument("--limite", type=int, default=100)
    a = ap.parse_args(argv)

    url = os.environ.get("REF_API_URL", "").strip()
    token = os.environ.get("REF_API_TOKEN", "").strip()
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    evidencia = a.evidencias / "snapshot_ref.txt"

    if a.limite < 1:
        linhas = ["snapshot do REF", "resultado: configuracao invalida",
                  f"url: {url_segura(url)}", f"limite: {a.limite}", f"capturado_em: {agora}",
                  "instrucao: use --limite com um valor positivo"]
        _gravar(evidencia, linhas)
        print(f"snapshot não gerado: --limite deve ser positivo. Evidência em {evidencia}.",
              file=sys.stderr)
        return 2

    if not url or not token:
        linhas = ["snapshot do REF", "resultado: configuracao ausente",
                  f"url: {'ausente' if not url else url_segura(url)}",
                  f"token: {'ausente' if not token else 'presente'}",
                  f"limite: {a.limite}", f"capturado_em: {agora}",
                  f"instrucao: {INSTRUCAO}"]
        _gravar(evidencia, linhas)
        print(f"snapshot não gerado: defina REF_API_URL e REF_API_TOKEN. Evidência em {evidencia}.",
              file=sys.stderr)
        return 2

    try:
        atos = coletar(url, token, a.limite, a.saida, cliente)
    except httpx.HTTPStatusError as ex:
        linhas = ["snapshot do REF", "resultado: falha",
                  f"url: {url_segura(url)}", f"status_http: {ex.response.status_code}",
                  f"erro: {_limpar(ex.response.reason_phrase or ex, token)}",
                  f"limite: {a.limite}", f"capturado_em: {agora}", "token: presente"]
        _gravar(evidencia, linhas)
        print(f"snapshot não gerado: HTTP {ex.response.status_code}. Evidência em {evidencia}.",
              file=sys.stderr)
        return 2
    except Exception as ex:
        linhas = ["snapshot do REF", "resultado: falha",
                  f"url: {url_segura(url)}", f"erro: {_limpar(f'{type(ex).__name__}: {ex}', token)}",
                  f"limite: {a.limite}", f"capturado_em: {agora}", "token: presente"]
        _gravar(evidencia, linhas)
        print(f"snapshot não gerado: {_limpar(ex, token)}. Evidência em {evidencia}.", file=sys.stderr)
        return 2

    linhas = ["snapshot do REF", "resultado: sucesso",
              f"url: {url_segura(url)}", f"capturado_em: {agora}", f"limite: {a.limite}",
              f"atos: {len(atos)}", f"arquivo: {a.saida}", "token: presente"]
    if not atos:
        linhas.append("observacao: a API respondeu sem atos para este token")
    _gravar(evidencia, linhas)
    print(f"{len(atos)} atos salvos em {a.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
