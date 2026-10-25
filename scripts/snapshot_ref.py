"""Salva um snapshot dos atos da sua serventia na API do REF (rodar na sua máquina).

    export REF_API_URL=https://staging-infraref.lab.rec.br/...   # confirme a URL base
    export REF_API_TOKEN=...                                     # nunca versionar
    python scripts/snapshot_ref.py --saida dados/snapshot_ref.json
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from ref04.fontes import FonteApiRef  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--saida", default="dados/snapshot_ref.json")
ap.add_argument("--limite", type=int, default=100)
a = ap.parse_args()
fonte = FonteApiRef(os.environ["REF_API_URL"], os.environ["REF_API_TOKEN"])
atos = [fonte.ato(m) for m in fonte.matriculas(a.limite)]
meta = {"fonte": "api-ref", "url": os.environ["REF_API_URL"], "capturado_em": datetime.now(timezone.utc).isoformat()}
with open(a.saida, "w", encoding="utf-8") as f:
    json.dump({"meta": meta, "atos": atos}, f, ensure_ascii=False, indent=2)
print(f"{len(atos)} atos salvos em {a.saida}")
