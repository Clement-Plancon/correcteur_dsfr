"""Extraction reproductible d'erreurs grammaticales réelles (mots existants) depuis WiCoPaCo.

Complète ``wicopaco.py``, qui ne retient que les fautes d'orthographe de la liste validée par
les auteurs. Ici, une paire de phrases est retenue si les deux phrases ne diffèrent que par un
mot, si les deux mots existent dans le lexique (faute « réelle », invisible pour un simple
vérificateur d'orthographe) et si :
- les deux mots sont des formes d'un même lemme (accord, conjugaison, participe/infinitif) ;
- ou ils forment une paire d'homophones grammaticaux de la liste ``HOMOPHONES``.

La sélection ne consulte jamais la sortie d'un moteur. Partage dev / test par l'empreinte de
la phrase (même fonction que ``wicopaco.py``) ; les phrases déjà présentes dans les corpus
existants sont exclues ; au plus deux phrases par paire (avant, après), douze pour les homophones ; au plus un tiers
d'homophones ; tirage stable.

    uv run python ../evaluation/wicopaco_grammaire.py phrases.csv --n 600 --sortie candidats/
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wicopaco import EXCLU, bucket, normalize, one_word_diff

from correcteur.linguistique.lexique import lexique

csv.field_size_limit(sys.maxsize)
CORPUS = Path(__file__).resolve().parent / "corpus"

HOMOPHONES = [
    {"a", "à"}, {"et", "est"}, {"ou", "où"}, {"son", "sont"}, {"on", "ont"}, {"ce", "se"},
    {"ces", "ses"}, {"la", "là"}, {"sa", "ça"}, {"mais", "mes"}, {"peu", "peut", "peux"},
    {"du", "dû"}, {"sur", "sûr"}, {"notre", "nôtre"}, {"votre", "vôtre"}, {"voir", "voire"},
    {"près", "prêt"}, {"quand", "quant"}, {"tout", "tous"}, {"ni", "n’y"}, {"si", "s’y"},
    {"censé", "sensé"}, {"tache", "tâche"}, {"foi", "fois", "foie"}, {"cour", "cours", "court"},
    {"plutôt", "plus"}, {"leur", "leurs"}, {"quel", "quelle", "quels", "quelles"},
    {"dans", "d’en"}, {"sans", "s’en", "cent", "sang"}, {"car", "quart"}, {"vers", "verre", "vert"},
    {"prix", "pris", "prit"}, {"fin", "faim"}, {"compte", "conte", "comte"}, {"parti", "partie"},
]


def homophones(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return any(a in g and b in g for g in HOMOPHONES)


def deja_utilisees() -> set[str]:
    vues: set[str] = set()
    for f in CORPUS.rglob("*.txt"):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            vues.add(ligne.split(" | ")[-1][:60])
    for f in (CORPUS / "reel").glob("*.tsv"):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            vues.add(ligne.split("\t")[-1][:60])
    return vues


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phrases")
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--graine", type=int, default=20261209)
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    lx = lexique()
    exclues = deja_utilisees()
    par_paire: Counter[tuple[str, str]] = Counter()
    found: dict[str, list[dict]] = {"dev": [], "test": []}
    with open(a.phrases, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            before, after = normalize(row["before"]), normalize(row["after"])
            if before is None or after is None:
                continue
            if not (40 <= len(before) <= 280) or EXCLU.search(before) or EXCLU.search(after):
                continue
            d = one_word_diff(before, after)
            if d is None:
                continue
            s, e, w, w2 = d
            if w.lower() == w2.lower() or before[:60] in exclues:
                continue
            an1, an2 = lx.analyser(w), lx.analyser(w2)
            if not an1 or not an2:
                continue
            meme_lemme = {x.lemme for x in an1} & {x.lemme for x in an2}
            if not meme_lemme and not homophones(w, w2):
                continue
            cle = (w.lower(), w2.lower())
            if par_paire[cle] >= (2 if meme_lemme else 12):
                continue
            par_paire[cle] += 1
            found[bucket(before)].append({"text": before, "start": s, "end": e, "avant": w, "apres": w2,
                                          "type": "meme_lemme" if meme_lemme else "homophone"})
    out = Path(a.sortie)
    out.mkdir(parents=True, exist_ok=True)
    for split, lst in found.items():
        lst.sort(key=lambda c: hashlib.sha256(f"{a.graine}|{c['text']}".encode()).hexdigest())
        # Strate : au plus un tiers d'homophones, complété par les formes d'un même lemme.
        homo = [c for c in lst if c["type"] == "homophone"][: a.n // 3]
        sel = homo + [c for c in lst if c["type"] != "homophone"][: a.n - len(homo)]
        sel.sort(key=lambda c: hashlib.sha256(f"{a.graine}|{c['text']}".encode()).hexdigest())
        with open(out / f"{split}.tsv", "w", encoding="utf-8", newline="") as f:
            wr = csv.writer(f, delimiter="\t", lineterminator="\n")
            wr.writerow(["n", "type", "avant", "apres", "texte_annote"])
            for i, c in enumerate(sel, 1):
                t = c["text"]
                wr.writerow([i, c["type"], c["avant"], c["apres"],
                             f"{t[:c['start']]}[{c['avant']}=>{c['apres']}:?]{t[c['end']:]}"])
        print(f"{split} : {len(lst)} candidats, {len(sel)} retenus", file=sys.stderr)


if __name__ == "__main__":
    main()
