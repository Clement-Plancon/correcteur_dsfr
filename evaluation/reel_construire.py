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
from corpus_format import parse_line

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


def fuites() -> list[tuple[str, str]]:
    """Paires (dev, test) issues de la même phrase de Wikipédia (autre révision) : interdites."""
    import re

    from corpus_format import load

    def mots(it):
        return set(re.findall(r"\w{4,}", it.corrected.lower()))

    chemins = {s: HERE / "corpus" / s / "reel_wicopaco.txt" for s in ("dev", "test")}
    if not all(p.exists() for p in chemins.values()):
        return []
    dev, test = (load(chemins[s], s) for s in ("dev", "test"))
    out = []
    for a in dev:
        ka = mots(a)
        for b in test:
            kb = mots(b)
            if len(ka & kb) / max(1, min(len(ka), len(kb))) > 0.6:
                out.append((a.id, b.id))
    return out


if __name__ == "__main__":
    for split in ("dev", "test"):
        g, e = construire(split)
        print(f"{split} : {g} éléments gardés, {e} écartés", file=sys.stderr)
    if f := fuites():
        raise SystemExit(f"Même phrase dans dev et test : {f}")
