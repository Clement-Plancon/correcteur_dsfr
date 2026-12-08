#!/usr/bin/env python3
"""Entraîne le classifieur de confusions d'homophones du moteur propre (perceptron moyenné).

    cd backend && uv run python ../scripts/entrainer-confusions.py DOSSIER_UD PHRASES_WICOPACO

Texte correct d'apprentissage :
- UD French-GSD r2.15 (CC BY-SA 4.0), lignes « # text = » de train (empreintes vérifiées) ;
- phrases **corrigées** de WiCoPaCo (colonne « after » de phrases.csv, CC BY-SA), du seul
  compartiment « dev » de ``evaluation/wicopaco.py`` (empreinte de la phrase d'origine).
  Toute phrase présente dans un corpus d'évaluation (dev, dev2, test, test2, variantes, réel),
  avant ou après correction, est exclue. Aucune phrase du compartiment « test » n'est lue.

Seuils : fixés **par mot écrit** sur un échantillon réservé de texte correct (UD dev et 10 % des
phrases WiCoPaCo retenues), pour que le taux de fausses alertes reste sous ``--taux`` par
occurrence, avec un plancher ; un mot trop rare dans l'échantillon (moins de
``--min-occurrences``) n'est jamais signalé. Le rappel est estimé sur des substitutions
artificielles du même échantillon. Ces réglages ont été choisis sur dev et dev2.
Rapport : evaluation/results/confusions.json. Résultat déterministe.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "backend"))
sys.path.insert(0, str(RACINE / "evaluation"))

from corpus_format import load_split
from wicopaco import EXCLU, bucket, normalize

from correcteur.linguistique.confusion import (
    ENSEMBLE_DE,
    MODELE,
    NOM_ENSEMBLE,
    Classifieur,
    tags_masques,
    traits,
)
from correcteur.linguistique.etiqueteur import etiqueteur
from correcteur.linguistique.tokenisation import jetons, phrases

EMPREINTES_UD = {
    "train": "a539328e9a2b3832ee904ed52ae653cfef6026ba8e99707024d9e3d0e67a730c",
    "dev": "1ac1c2c2dc8fc1df3d5db9a576b3486bf776b77adb968902a3acbffa1b4314b7",
}


def textes_ud(chemin: Path) -> list[str]:
    return [lg[len("# text = "):] for lg in chemin.read_text(encoding="utf-8").splitlines()
            if lg.startswith("# text = ")]


def exclusions() -> set[str]:
    out: set[str] = set()
    for d in sorted((RACINE / "evaluation" / "corpus").iterdir()):
        if d.is_dir():
            for it in load_split(RACINE / "evaluation" / "corpus", d.name):
                out.add(it.text[:60])
                out.add(it.corrected[:60])
    return out


def lire_wicopaco(chemin: Path, exclu: set[str]) -> list[str]:
    out = []
    with chemin.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            avant, apres = normalize(row["before"]), normalize(row["after"])
            if avant is None or apres is None or bucket(avant) != "dev":
                continue
            if EXCLU.search(apres) or not (20 <= len(apres) <= 400):
                continue
            if avant[:60] in exclu or apres[:60] in exclu:
                continue
            out.append(apres)
    return sorted(set(out))


def occurrences(texte: str):
    """(mots, étiquettes, index) pour chaque mot d'un ensemble de confusion."""
    et = etiqueteur()
    for a, b in phrases(texte):
        js = [j for j in jetons(texte[a:b], a)]
        mots = [j.texte for j in js]
        idx = [i for i, m in enumerate(mots) if m.lower() in ENSEMBLE_DE]
        if not idx:
            continue
        tags = et.etiqueter(mots)
        for i in idx:
            yield mots, tags, i


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ud")
    ap.add_argument("wicopaco")
    ap.add_argument("--plafond", type=int, default=30000, help="exemples par classe")
    ap.add_argument("--taux", type=float, default=1 / 1000, help="fausses alertes tolérées par occurrence")
    ap.add_argument("--plancher", type=float, default=10.0, help="marge minimale")
    ap.add_argument("--min-occurrences", type=int, default=50)
    a = ap.parse_args()
    ud = Path(a.ud)
    for s, h in EMPREINTES_UD.items():
        if hashlib.sha256((ud / f"fr_gsd-ud-{s}.conllu").read_bytes()).hexdigest() != h:
            sys.exit(f"Empreinte inattendue : fr_gsd-ud-{s}.conllu")
    sha_wico = hashlib.sha256(Path(a.wicopaco).read_bytes()).hexdigest()
    t0 = time.time()
    wico = lire_wicopaco(Path(a.wicopaco), exclusions())
    reserve_w = [p for p in wico if int(hashlib.sha256(p.encode()).hexdigest(), 16) % 10 == 0]
    train_w = [p for p in wico if int(hashlib.sha256(p.encode()).hexdigest(), 16) % 10 != 0]
    train = textes_ud(ud / "fr_gsd-ud-train.conllu") + train_w
    reserve = textes_ud(ud / "fr_gsd-ud-dev.conllu") + reserve_w
    random.Random(20261209).shuffle(train)
    print(f"{len(train)} phrases d'apprentissage, {len(reserve)} réservées ({time.time() - t0:.0f} s)")

    et = etiqueteur()
    comptes: Counter[str] = Counter()
    exemples: dict[str, list[tuple[list[str], str]]] = defaultdict(list)
    for texte in train:
        for mots, tags, i in occurrences(texte):
            c = mots[i].lower()
            if comptes[c] >= a.plafond:
                continue
            comptes[c] += 1
            exemples[NOM_ENSEMBLE[ENSEMBLE_DE[c]]].append((traits(mots, tags_masques(et, mots, tags, i), i), c))
    print("exemples :", dict(comptes), f"({time.time() - t0:.0f} s)")
    # Traits rares (une seule occurrence dans l'ensemble) écartés : modèle plus petit, moins de bruit.
    for nom, ex in exemples.items():
        freq = Counter(f for feats, _ in ex for f in feats)
        exemples[nom] = [([f for f in feats if freq[f] >= 2], c) for feats, c in ex]

    clf = Classifieur()
    clf.entrainer(exemples)
    print(f"entraînement terminé ({time.time() - t0:.0f} s)")

    # Seuils par mot écrit sur l'échantillon réservé (texte correct).
    scores: dict[str, list[dict[str, float]]] = defaultdict(list)
    for texte in reserve:
        for mots, tags, i in occurrences(texte):
            c = mots[i].lower()
            scores[c].append(clf.scores(ENSEMBLE_DE[c], traits(mots, tags_masques(et, mots, tags, i), i)))
    for c, lst in sorted(scores.items()):
        marges = sorted((max(v for k, v in sc.items() if k != c) - sc[c] for sc in lst), reverse=True)
        if len(marges) < a.min_occurrences:
            continue
        k = int(a.taux * len(marges))
        clf.seuils[c] = round(max(a.plancher, marges[k] if k < len(marges) else 0.0), 3)
    rapport: dict[str, dict] = {}
    for nom in sorted({NOM_ENSEMBLE[ENSEMBLE_DE[c]] for c in scores}):
        ens = ENSEMBLE_DE[nom.split("/")[0]]
        occ = fa = sub = det = 0
        for c in ens:
            seuil_c = clf.seuils.get(c)
            for sc in scores.get(c, []):
                occ += 1
                autre = max((x for x in ens if x != c), key=lambda x: sc[x])
                fa += seuil_c is not None and sc[autre] - sc[c] > seuil_c
                meilleur = max(ens, key=lambda y: sc[y])
                for x in ens:
                    if x != c:
                        sub += 1
                        det += meilleur == c and x in clf.seuils and sc[c] - sc[x] > clf.seuils[x]
        rapport[nom] = {"occurrences_reservees": occ, "seuils": {c: clf.seuils.get(c) for c in ens},
                        "fausses_alertes": fa, "taux_fausses_alertes": round(fa / occ, 5) if occ else None,
                        "rappel_substitutions": round(det / sub, 4) if sub else None,
                        "exemples": len(exemples[nom])}
        print(nom, rapport[nom])
    meta = {"sources": {"UD French-GSD r2.15 train": "CC BY-SA 4.0",
                        "WiCoPaCo phrases.csv (after, compartiment dev)": "CC BY-SA"},
            "sha256_wicopaco": sha_wico, "plafond": a.plafond, "taux_fausses_alertes_vise": a.taux,
            "plancher": a.plancher, "min_occurrences": a.min_occurrences,
            "phrases_apprentissage": len(train), "phrases_reservees": len(reserve)}
    clf.enregistrer(MODELE, meta)
    sortie = RACINE / "evaluation" / "results" / "confusions.json"
    sortie.write_text(json.dumps({**meta, "ensembles": rapport, "taille_modele_octets": MODELE.stat().st_size,
                                  "duree_s": round(time.time() - t0)}, ensure_ascii=False, indent=2) + "\n")
    print(f"{MODELE.stat().st_size} octets")


if __name__ == "__main__":
    main()
