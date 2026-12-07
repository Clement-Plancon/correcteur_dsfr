"""Construit le corpus d'erreurs humaines réelles à partir des relectures manuelles.

    python evaluation/reel_construire.py

Lit ``corpus/reel/relecture_{dev,test}.tsv`` (n° du candidat, décision K/X, texte annoté ou
motif d'exclusion) et écrit ``corpus/{dev,test}/reel_wicopaco.txt``. Les éléments écartés
restent consignés dans les fichiers de relecture (motif), pour audit.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from corpus_format import parse_line  # noqa: E402

ENTETE = {
    "test": "# Corpus de TEST (erreurs humaines réelles) — figé avant toute mesure ; ne jamais l'utiliser pour ajuster les règles.",
    "dev": "# Corpus de DÉVELOPPEMENT (erreurs humaines réelles) — utilisable pour ajuster les règles.",
}
PREFIXE = {"test": "tw", "dev": "dw"}


def construire(split: str) -> tuple[int, int]:
    src = HERE / "corpus" / "reel" / f"relecture_{split}.tsv"
    if not src.exists():
        return 0, 0
    lignes = [ENTETE[split],
              "# Phrases de Wikipédia (WiCoPaCo, Max et Wisniewski, LREC 2010) — CC BY-SA ; voir corpus/reel/LISEZMOI.md."]
    gardes = ecartes = 0
    with src.open(encoding="utf-8", newline="") as f:
        for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if not row or row[0].startswith("#"):
                continue
            n, decision, contenu = row[0], row[1], row[2]
            if decision == "X":
                ecartes += 1
                continue
            if decision != "K":
                raise SystemExit(f"{src.name} : décision inconnue pour le candidat {n}")
            tags = ["humain"] + (["multi"] if contenu.count("=>") > 1 else [])
            ligne = f"{PREFIXE[split]}-{int(n):04d} | encyclopedie | {','.join(tags)} | {contenu}"
            it = parse_line(ligne, split)  # validation de l'annotation
            if not it.errors:
                raise SystemExit(f"{src.name} : candidat {n} sans erreur annotée")
            lignes.append(ligne)
            gardes += 1
    (HERE / "corpus" / split / "reel_wicopaco.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return gardes, ecartes


if __name__ == "__main__":
    for split in ("dev", "test"):
        g, e = construire(split)
        print(f"{split} : {g} éléments gardés, {e} écartés", file=sys.stderr)
