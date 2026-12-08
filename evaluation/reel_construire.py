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
    "test2": "# Corpus de TEST 2 (erreurs humaines réelles, relecture indépendante du 2026-12-09) — figé avant le développement du moteur propre ; ne jamais l'utiliser pour ajuster les règles.",
    "dev2": "# Corpus de DÉVELOPPEMENT 2 (erreurs grammaticales réelles, relecture du 2026-12-09) — utilisable pour ajuster les règles.",
    "test": "# Corpus de TEST (erreurs humaines réelles) — figé avant toute mesure ; ne jamais l'utiliser pour ajuster les règles.",
    "dev": "# Corpus de DÉVELOPPEMENT (erreurs humaines réelles) — utilisable pour ajuster les règles.",
}
PREFIXE = {"test": "tw", "dev": "dw"}
# Nouvelles parties (ADR 0018) : (partie, lot de relecture, préfixe, fichier produit)
LOTS = [("test2", "test2_ortho", "t2o", "reel_wicopaco_ortho"), ("test2", "test2_gram", "t2g", "reel_wicopaco_gram"),
        ("dev2", "dev2_gram", "d2g", "reel_wicopaco_gram")]


def construire(split: str, lot: str | None = None, prefixe: str | None = None,
               nom: str = "reel_wicopaco") -> tuple[int, int]:
    src = HERE / "corpus" / "reel" / f"relecture_{lot or split}.tsv"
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
            ligne = f"{prefixe or PREFIXE[split]}-{int(n):04d} | encyclopedie | {','.join(tags)} | {contenu}"
            it = parse_line(ligne, split)  # validation de l'annotation
            if not it.errors:
                raise SystemExit(f"{src.name} : candidat {n} sans erreur annotée")
            lignes.append(ligne)
            gardes += 1
    (HERE / "corpus" / split).mkdir(exist_ok=True)
    (HERE / "corpus" / split / f"{nom}.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return gardes, ecartes


def fuites() -> list[tuple[str, str]]:
    """Paires (dev ou dev2, test ou test2) issues de la même phrase de Wikipédia : interdites."""
    import re


    def mots(it):
        return set(re.findall(r"\w{4,}", it.corrected.lower()))

    from corpus_format import load_split

    racine = HERE / "corpus"
    dev = [i for s in ("dev", "dev2") for i in load_split(racine, s) if "humain" in i.tags]
    test = [i for s in ("test", "test2") for i in load_split(racine, s) if "humain" in i.tags]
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
    for split, lot, prefixe, nom in LOTS:
        g, e = construire(split, lot, prefixe, nom)
        print(f"{split} ({lot}) : {g} éléments gardés, {e} écartés", file=sys.stderr)
    if f := fuites():
        raise SystemExit(f"Même phrase dans dev et test : {f}")
