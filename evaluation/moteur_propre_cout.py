"""Coût du moteur linguistique propre (critère M5, ADR 0018) : démarrage, débit, mémoire.

Mesure sur les corpus de développement uniquement (jamais `test` ni `test2`), sans réseau.
Usage : cd backend && uv run python ../evaluation/moteur_propre_cout.py
Écrit evaluation/results/moteur_propre_cout.json.
"""

from __future__ import annotations

import json
import os
import platform
import resource
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent
sys.path.insert(0, str(RACINE))
from corpus_format import load_split

SPLITS = ("dev", "dev2")


def modele_processeur() -> str:
    try:
        lignes = Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    return next((x.split(":", 1)[1].strip() for x in lignes if x.startswith("model name")), "")


def rss_mo() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main() -> None:
    rss0 = rss_mo()
    t0 = time.perf_counter()
    from correcteur.linguistique import moteur

    moteur.signalements("Les chat dorment.")
    demarrage = time.perf_counter() - t0
    textes = [it.text for sp in SPLITS for it in load_split(RACINE / "corpus", sp)]
    texte = "\n\n".join(textes)
    durees = []
    for _ in range(3):
        t = time.perf_counter()
        n = sum(len(moteur.signalements(x)) for x in textes)
        durees.append(time.perf_counter() - t)
    d = min(durees)
    res = {
        "outil": "evaluation/moteur_propre_cout.py",
        "version_moteur": moteur.VERSION,
        "date": time.strftime("%Y-%m-%d"),
        "machine": {"processeur": platform.processor() or platform.machine(), "modele": modele_processeur(),
                    "coeurs": os.cpu_count(), "python": platform.python_version()},
        "corpus": list(SPLITS),
        "elements": len(textes),
        "caracteres": len(texte),
        "signalements": n,
        "demarrage_s": round(demarrage, 3),
        "duree_s": round(d, 3),
        "debit_caracteres_par_s": int(len(texte) / d),
        "memoire_supplementaire_mo": round(rss_mo() - rss0, 1),
        "gpu": False,
    }
    sortie = RACINE / "results/moteur_propre_cout.json"
    sortie.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
