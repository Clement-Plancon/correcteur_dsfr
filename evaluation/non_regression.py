"""Non-régression linguistique : compare un résultat du banc à la référence versionnée.

    python3 evaluation/non_regression.py NOUVEAU.json [--reference evaluation/results/dev.json]
        [--config optimisee]

Échec (code 1) si, pour la configuration comparée, le nombre d'erreurs détectées diminue, si
le nombre de faux positifs ou de textes corrects signalés à tort augmente, ou si l'exactitude de la
première suggestion baisse. Une amélioration est signalée : la référence doit alors être remplacée
par le nouveau résultat dans le même commit (chiffres issus de evaluation/results, jamais saisis).
Le corpus et la version des moteurs doivent être les mêmes, sinon la comparaison est refusée.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# (clé, sens) : +1 = plus haut est meilleur, -1 = plus bas est meilleur.
INDICATEURS = [("tp", 1), ("fp", -1), ("correct_items_with_fp", -1), ("correction_accuracy", 1), ("top1_accuracy", 1)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("nouveau", type=Path)
    ap.add_argument("--reference", type=Path, default=HERE / "results" / "dev.json")
    ap.add_argument("--config", default="complete", help="configuration comparée (par défaut celle du produit livré)")
    args = ap.parse_args()
    ref, new = json.loads(args.reference.read_text()), json.loads(args.nouveau.read_text())
    for cle in ("split", "sous_corpus"):
        if ref.get(cle) != new.get(cle):
            print(f"Comparaison impossible : {cle} différent ({ref.get(cle)} / {new.get(cle)}).")
            return 1
    if ref.get("engines") != new.get("engines"):
        print(f"Comparaison impossible : versions des moteurs différentes ({ref.get('engines')} / {new.get('engines')}).")
        return 1
    r, n = ref["configs"][args.config], new["configs"][args.config]
    if r["items"] != n["items"] or r["gold_objective"] != n["gold_objective"]:
        print(f"Comparaison impossible : corpus différent ({r['items']} / {n['items']} éléments).")
        return 1
    pire, mieux = [], []
    for cle, sens in INDICATEURS:
        a, b = r[cle], n[cle]
        delta = (b - a) * sens
        ligne = f"{cle:24} référence {a:>8}  mesuré {b:>8}"
        print(ligne)
        if delta < -1e-9:
            pire.append(cle)
        elif delta > 1e-9:
            mieux.append(cle)
    print(f"précision {n['precision']}, rappel {n['recall']}, F0.5 {n['f05']} ({args.config}, {n['items']} éléments)")
    if pire:
        print(f"RÉGRESSION : {', '.join(pire)}.")
        return 1
    if mieux:
        print(f"Amélioration ({', '.join(mieux)}) : remplacer {args.reference.name} par ce résultat dans le même commit.")
    else:
        print("Aucune différence avec la référence.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
