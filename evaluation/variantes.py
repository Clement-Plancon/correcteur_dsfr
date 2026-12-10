"""Mesure : comportement des options d'orthographe (« toutes », « classique », « rectifiee »)
sur des paires traditionnelle / rectifiée (evaluation/corpus/variantes/paires.tsv).

Pour chaque option et chaque forme, on note si un signalement « erreur » recouvre le mot.
Attendu : « toutes » ne signale aucune des deux formes ; « classique » signale la forme
rectifiée ; « rectifiee » signale la forme traditionnelle.

    evaluation/benchmark-docker.sh n'est pas utilisé ici ; dans la pile :
    docker run … correcteur/api python /repo/evaluation/variantes.py --output /out/variantes.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

import httpx

from correcteur.engines.grammalecte import GrammalecteEngine
from correcteur.engines.languagetool import LanguageToolEngine
from correcteur.models import CheckOptions
from correcteur.orchestrator.orchestrator import Orchestrator

VARIANTES = ("toutes", "classique", "rectifiee")


def paires() -> list[tuple[str, str, str]]:
    out = []
    for line in (HERE / "corpus" / "variantes" / "paires.tsv").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            trad, rect, phrase = line.split("\t")
            out.append((trad, rect, phrase))
    return out


async def flagged(orch: Orchestrator, phrase: str, mot: str, variante: str, engines: list[str]) -> list[str]:
    text = phrase.replace("{}", mot)
    text = text[0].upper() + text[1:]
    start = text.lower().index(mot.lower())
    end = start + len(mot)
    res = await orch.check(text, CheckOptions(spelling_variant=variante, engines=engines))
    return sorted({src["engine"] if isinstance(src, dict) else src.engine
                   for s in res.suggestions if s.kind == "erreur" and s.start < end and start < s.end
                   for src in s.sources})


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    async with httpx.AsyncClient(trust_env=False) as client:
        lt = LanguageToolEngine(os.environ.get("LANGUAGETOOL_URL", "http://127.0.0.1:8081"), client)
        gl = GrammalecteEngine(os.environ.get("GRAMMALECTE_URL", "http://127.0.0.1:8082"), client)
        orch = Orchestrator([lt, gl])
        rows = []
        for trad, rect, phrase in paires():
            row = {"traditionnelle": trad, "rectifiee": rect}
            for v in VARIANTES:
                for forme, mot in (("traditionnelle", trad), ("rectifiee", rect)):
                    row[f"{v}:{forme}"] = await flagged(orch, phrase, mot, v, ["languagetool", "grammalecte"])
            rows.append(row)
    n = len(rows)
    synthese = {}
    for v in VARIANTES:
        for forme in ("traditionnelle", "rectifiee"):
            k = f"{v}:{forme}"
            synthese[k] = {
                "signalees": sum(1 for r in rows if r[k]),
                "par_languagetool": sum(1 for r in rows if "languagetool" in r[k]),
                "par_grammalecte": sum(1 for r in rows if "grammalecte" in r[k]),
                "sur": n,
            }
            print(f"{k:28s} signalées {synthese[k]['signalees']:2d}/{n}  LT {synthese[k]['par_languagetool']:2d}  "
                  f"GL {synthese[k]['par_grammalecte']:2d}")
    if a.output:
        a.output.write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "synthese": synthese, "paires": rows},
                                       ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
