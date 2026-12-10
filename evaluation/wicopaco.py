"""Extraction reproductible d'erreurs humaines réelles depuis WiCoPaCo.

WiCoPaCo (Max et Wisniewski, LREC 2010, LIMSI-CNRS) recense des corrections faites par
les contributeurs de Wikipédia : paires de phrases (avant, après) et, pour les fautes
d'orthographe, paires de mots (avant, après, type). Le texte provient de Wikipédia
(CC BY-SA ; voir evaluation/corpus/reel/LISEZMOI.md).

Sélection (déterministe) :
1. une paire de phrases est retenue si les deux phrases ne diffèrent que par un mot, et
   si la paire de mots (avant, après) figure dans la liste des corrections orthographiques
   validée par les auteurs (``wicopaco_mots``) ;
2. normalisation des artefacts de tokenisation (``normalize``) ; exclusions : balisage
   wiki, adresses, guillemets droits, phrases incomplètes, de moins de 40 ou de plus de
   280 caractères, mots étrangers manifestes (« of » → « de ») ;
3. une phrase par mot fautif distinct (diversité) ; tirage stable (rang selon l'empreinte
   de la phrase et d'une graine fixe) ;
4. partage stable dev / test selon l'empreinte SHA-256 de la phrase (indépendant du tirage).

Les candidats produits doivent ensuite être relus (voir ``corpus/reel/LISEZMOI.md``) :
seuls les éléments relus et validés entrent dans le corpus.

    python evaluation/wicopaco.py phrases.csv mots.csv --n 1200 --sortie candidats/
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path

csv.field_size_limit(sys.maxsize)
TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
EXCLU = re.compile(r"\[\[|\]\]|\{\{|\}\}|https?://|www\.|\||<|>|=|_")


def tokens(s: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group()) for m in TOKEN.finditer(s)]


def one_word_diff(a: str, b: str) -> tuple[int, int, str, str] | None:
    """Si a et b ne diffèrent que par un jeton mot, renvoie (début, fin, avant, après) dans a."""
    ta, tb = tokens(a), tokens(b)
    if len(ta) != len(tb):
        return None
    diff = [i for i, (x, y) in enumerate(zip(ta, tb, strict=True)) if x[2] != y[2]]
    if len(diff) != 1:
        return None
    i = diff[0]
    s, e, w = ta[i]
    w2 = tb[i][2]
    # Le reste de la phrase (espaces compris) doit être identique.
    if a[:s] != b[:tb[i][0]] or a[e:] != b[tb[i][1]:]:
        return None
    if not (w.isalpha() and w2.isalpha()):
        return None
    return s, e, w, w2


def normalize(s: str) -> str | None:
    """Corrige les artefacts de tokenisation de WiCoPaCo ; None si la phrase reste douteuse.

    - « l' armée » → « l’armée » (espace ajoutée après l'apostrophe par la tokenisation) ;
    - apostrophes droites → courbes (convention du corpus) ;
    - puces de liste wiki en tête (« * », « ** ») retirées.
    Exclues : guillemets droits, décimales coupées (« 3, 8 »), espace avant une virgule ou un
    point, parenthèse ou crochet séparé, phrase sans majuscule initiale ou sans ponctuation finale.
    """
    s = re.sub(r"^[*#:;]+\s*", "", s.strip())
    s = re.sub(r"(\w)' (?=\w)", r"\1’", s).replace("'", "’")
    s = re.sub(r"(\w) ’ (?=\w)", r"\1’", s)  # « qu ’ il », « aujourd ’ hui »
    s = re.sub(r"\b(\d+|[IVXLC]+) (e|er|re|ème)\b", r"\1\2", s)  # « 52 e », « XVI e » (ordinaux coupés)
    if '"' in s or "&" in s or re.search(r"\d, \d| [,.)\]]|[(\[] | ’ |’ ", s):
        return None
    # Apostrophe perdue à la tokenisation (« LAudi », « ALbert ») : phrase écartée.
    if re.search(r"\b[LD][A-ZÉÈ][a-zé]|\b[A-Z]{2}[a-z]", s):
        return None
    if not s[:1].isupper() or s[-1:] not in ".!?":
        return None
    return s


def bucket(sentence: str) -> str:
    """Partage stable : 50 % dev, 50 % test selon l'empreinte de la phrase."""
    return "test" if int(hashlib.sha256(sentence.encode("utf-8")).hexdigest(), 16) % 2 else "dev"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phrases")
    ap.add_argument("mots")
    ap.add_argument("--n", type=int, default=1200, help="candidats par partie (dev, test)")
    ap.add_argument("--graine", type=int, default=20261207)
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()

    pairs: dict[tuple[str, str], str] = {}
    with open(a.mots, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pairs[(row["before"], row["after"])] = row["label"]

    seen_words: set[str] = set()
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
            label = pairs.get((w, w2))
            if label is None or w.lower() in seen_words or w.lower() in {"of", "the", "and", "in"}:
                continue
            seen_words.add(w.lower())
            found[bucket(before)].append({"text": before, "start": s, "end": e, "avant": w, "apres": w2,
                                          "type": label})
    out = Path(a.sortie)
    out.mkdir(parents=True, exist_ok=True)
    for split, lst in found.items():
        # Tirage stable : rang selon l'empreinte (graine + phrase). Ajouter ou retirer un candidat
        # ne modifie pas le rang des autres, donc ne remet pas en cause les éléments déjà relus.
        lst.sort(key=lambda c: hashlib.sha256(f"{a.graine}|{c['text']}".encode()).hexdigest())
        sel = lst[: a.n]
        with open(out / f"{split}.tsv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["n", "type", "avant", "apres", "texte_annote"])
            for i, c in enumerate(sel, 1):
                t = c["text"]
                ann = f"{t[:c['start']]}[{c['avant']}=>{c['apres']}:?]{t[c['end']:]}"
                w.writerow([i, c["type"], c["avant"], c["apres"], ann])
        print(f"{split} : {len(lst)} candidats, {len(sel)} retenus", file=sys.stderr)


if __name__ == "__main__":
    main()
