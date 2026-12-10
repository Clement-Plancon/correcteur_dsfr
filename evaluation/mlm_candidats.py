#!/usr/bin/env python3
"""Expérience : score des variantes de chaque mot par un modèle de langue masqué (CamemBERT…).

Méthode générale (aucune règle propre au corpus) : pour chaque mot du texte, les variantes
candidates sont (1) les autres membres de son ensemble d'homophones grammaticaux (liste
linguistique fixe ci-dessous) et (2) les autres formes fléchies du même lemme et de la même
catégorie dans un lexique morphologique (Lexique 3.83, CC BY-SA 4.0) : nombre, genre, personne,
et pour les verbes participe / infinitif / 2e personne du pluriel (é / er / ez). Chaque variante
reçoit la log-vraisemblance de ses sous-mots, masqués un à un, le reste du texte étant fixé
(pseudo-vraisemblance restreinte à l'empan). Le résultat est mis en cache (JSONL) ;
evaluation/mlm_benchmark.py applique ensuite les seuils et mesure l'effet sur les signalements.

Environnement d'expérience séparé (torch, transformers) ; aucun téléchargement : le modèle et le
lexique sont des chemins locaux. Exemple :

    python evaluation/mlm_candidats.py --split dev --modele /chemin/camembert-base \\
        --lexique /chemin/Lexique383.tsv --sortie mlm-dev.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus_format import load_split

# Homophones grammaticaux et confusions courantes (mots isolés). Liste linguistique générale.
HOMOPHONES = [
    {"a", "à"}, {"et", "est"}, {"ou", "où"}, {"on", "ont"}, {"son", "sont"}, {"ce", "se"},
    {"ces", "ses"}, {"leur", "leurs"}, {"la", "là"}, {"sa", "ça"}, {"mais", "mes"},
    {"peu", "peut", "peux"}, {"quand", "quant"}, {"du", "dû"}, {"sur", "sûr"}, {"ni", "n'y"},
    {"si", "s'y"}, {"notre", "nôtre"}, {"votre", "vôtre"}, {"près", "prêt"}, {"plutôt", "plus tôt"},
    {"quel", "quelle", "quels", "quelles", "qu'elle", "qu'elles"}, {"tache", "tâche"},
    {"censé", "sensé"}, {"davantage", "d'avantage"}, {"quoique", "quoi que"},
    {"quelque", "quel que", "quelle que"}, {"cour", "cours", "court"}, {"voir", "voire"},
]
# Déterminants : accord en genre et en nombre (le lexique ne les rattache pas à un lemme commun).
DETERMINANTS = [
    {"le", "la", "les"}, {"un", "une", "des"}, {"ce", "cet", "cette", "ces"}, {"mon", "ma", "mes"},
    {"ton", "ta", "tes"}, {"son", "sa", "ses"}, {"notre", "nos"}, {"votre", "vos"}, {"au", "aux"},
    {"du", "des"}, {"aucun", "aucune"}, {"chaque", "chacun"},
]
CATEGORIES = {"VER", "AUX", "ADJ", "NOM"}
SUPPLETIFS = {"être", "avoir", "aller"}  # formes sans initiale commune (est / sont, a / ont, va / vont)
MOT = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿŒœÆæ]+(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿŒœÆæ]+)*")


def _groupes_verbe(infover: str) -> set[str]:
    """Groupes de formes d'un même verbe entre lesquelles une confusion est une faute d'accord ou
    d'homophonie : même mode et temps (personne, nombre) ; famille é / er / ez (participe passé,
    infinitif, 2e personne du pluriel) ; futur et conditionnel à la 1re personne (ai / ais)."""
    out = set()
    for v in filter(None, infover.split(";")):
        parts = v.split(":")
        mode_temps = ":".join(parts[:2])
        out.add(mode_temps)
        if mode_temps in ("par:pas", "inf") or v in ("ind:pre:2p", "imp:pre:2p"):
            out.add("é-er-ez")
        if v in ("ind:fut:1s", "cnd:pre:1s"):
            out.add("ai-ais")
    return out


def charger_lexique(path: Path) -> dict[str, set[str]]:
    """forme → autres formes du même lemme, de la même catégorie et du même groupe de flexion."""
    groupes: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    formes: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            cat = "VER" if row["cgram"] == "AUX" else row["cgram"]
            if cat not in CATEGORIES:
                continue
            cles = ({(row["lemme"], cat, g) for g in _groupes_verbe(row["infover"])} if cat == "VER"
                    else {(row["lemme"], cat, "")})
            for cle in cles:
                groupes[cle].add(row["ortho"])
                formes[row["ortho"]].add(cle)
    out = {}
    for f, cles in formes.items():
        v = set()
        for c in cles:
            # Garde-fou contre les entrées aberrantes du lexique : initiale commune, sauf verbes supplétifs.
            v |= {g for g in groupes[c] if len(g) > 1 and not g.endswith("'")
                  and (c[0] in SUPPLETIFS or g[0] == f[0])}
        out[f] = v - {f}
    return out

ENSEMBLES = HOMOPHONES + DETERMINANTS


def meme_ensemble(a: str, b: str) -> bool:
    """Variante d'un ensemble fermé (homophones, déterminants) : seules variantes utilisées pour
    ajouter un signalement. Les flexions issues du lexique sont écartées de l'ajout : la
    pseudo-vraisemblance favorise les formes de moins de sous-mots (biais mesuré, voir ADR 0016)."""
    a, b = a.lower().replace("’", "'"), b.lower().replace("’", "'")
    # Même nombre de segments (apostrophe, espace) : sinon le biais de longueur décide seul
    # (« qu'elle » / « quelle », « s'y » / « si » : faux positifs mesurés sur la moitié A).
    if len(re.split(r"['\s]", a)) != len(re.split(r"['\s]", b)):
        return False
    return any(a in e and b in e for e in ENSEMBLES)



def variantes(mot: str, flexions: dict[str, set[str]]) -> set[str]:
    bas = mot.lower().replace("’", "'")
    out: set[str] = set()
    for h in HOMOPHONES + DETERMINANTS:
        if bas in h:
            out |= h - {bas}
    out |= flexions.get(bas, set())
    if mot[:1].isupper():
        out = {v[:1].upper() + v[1:] for v in out}
    if "’" in mot:
        out = {v.replace("'", "’") for v in out}
    return out


class Scoreur:
    def __init__(self, modele: str, fenetre: int = 64) -> None:
        import torch
        from transformers import AutoModelForMaskedLM, AutoTokenizer

        self.torch = torch
        torch.set_num_threads(int(__import__("os").environ.get("MLM_THREADS", "4")))
        self.tok = AutoTokenizer.from_pretrained(modele)
        self.mod = AutoModelForMaskedLM.from_pretrained(modele).eval()
        self.fenetre = fenetre

    def scores(self, texte: str, debut: int, fin: int, formes: list[str]) -> list[float]:
        """Log-vraisemblance (somme, sous-mots masqués un à un) de chaque forme à la place de texte[debut:fin]."""
        torch = self.torch
        sequences, cibles, proprietaires = [], [], []
        for k, forme in enumerate(formes):
            gauche, droite = texte[max(0, debut - 400):debut], texte[fin:fin + 400]
            # Le sous-mot initial dépend de l'espace qui précède : tokeniser le contexte entier.
            entier = self.tok(gauche + forme + droite, add_special_tokens=False, return_offsets_mapping=True)
            ids, offs = entier["input_ids"], entier["offset_mapping"]
            d, f = len(gauche), len(gauche) + len(forme)
            pos = [i for i, (a, b) in enumerate(offs) if b > d and a < f]
            if not pos:
                pos = [i for i, (a, b) in enumerate(offs) if a <= d < b or a == d]
            lo, hi = max(0, pos[0] - self.fenetre), min(len(ids), pos[-1] + 1 + self.fenetre)
            ids = [self.tok.cls_token_id, *ids[lo:hi], self.tok.sep_token_id]
            pos = [p - lo + 1 for p in pos]
            for p in pos:
                masque = list(ids)
                masque[p] = self.tok.mask_token_id
                sequences.append(masque)
                cibles.append((p, ids[p]))
                proprietaires.append(k)
        longueur = max(len(s) for s in sequences)
        pad = self.tok.pad_token_id
        entree = torch.tensor([s + [pad] * (longueur - len(s)) for s in sequences])
        attention = (entree != pad).long()
        with torch.no_grad():
            logits = self.mod(input_ids=entree, attention_mask=attention).logits
        logp = torch.log_softmax(logits, dim=-1)
        out = [0.0] * len(formes)
        for j, (p, t) in enumerate(cibles):
            out[proprietaires[j]] += float(logp[j, p, t])
        return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--modele", required=True)
    ap.add_argument("--lexique", type=Path, required=True)
    ap.add_argument("--sortie", type=Path, required=True)
    ap.add_argument("--ensembles-fermes", action="store_true",
                    help="seulement les variantes utilisées pour l'ajout (mesure du coût d'un mode restreint)")
    ap.add_argument("--limite", type=int, help="nombre maximal d'éléments (mesure du coût)")
    args = ap.parse_args()
    items = load_split(Path(__file__).resolve().parent / "corpus", args.split)
    flexions = charger_lexique(args.lexique)
    sc = Scoreur(args.modele)
    faits = set()
    if args.sortie.exists():
        faits = {json.loads(line)["id"] for line in args.sortie.open(encoding="utf-8")}
    t0, n = time.perf_counter(), 0
    with args.sortie.open("a", encoding="utf-8") as out:
        for it in items[:args.limite]:
            if it.id in faits:
                continue
            positions = []
            for m in MOT.finditer(it.text):
                v = sorted(variantes(m.group(), flexions))
                if args.ensembles_fermes:
                    v = [x for x in v if meme_ensemble(m.group(), x)]
                if not v:
                    continue
                formes = [m.group(), *v]
                s = sc.scores(it.text, m.start(), m.end(), formes)
                positions.append({"debut": m.start(), "fin": m.end(), "formes": formes,
                                  "scores": [round(x, 3) for x in s]})
            out.write(json.dumps({"id": it.id, "positions": positions}, ensure_ascii=False) + "\n")
            n += 1
            if n % 50 == 0:
                print(f"{n} éléments, {(time.perf_counter() - t0) / n:.2f} s par élément", file=sys.stderr)
    print(f"{n} éléments traités en {time.perf_counter() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
