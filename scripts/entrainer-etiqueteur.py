#!/usr/bin/env python3
"""Entraîne l'étiqueteur grammatical du moteur propre sur UD French-GSD (CC BY-SA 4.0).

    cd backend && uv run python ../scripts/entrainer-etiqueteur.py DOSSIER_UD

DOSSIER_UD contient fr_gsd-ud-{train,dev,test}.conllu de la version r2.15
(https://github.com/UniversalDependencies/UD_French-GSD, étiquette r2.15). Les empreintes
sont vérifiées. Entraînement sur train ; exactitude mesurée sur dev et test (consignée dans
evaluation/results/etiqueteur.json). Résultat déterministe.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "backend"))

from correcteur.linguistique.etiqueteur import MODELE, Etiqueteur

EMPREINTES = {
    "train": "a539328e9a2b3832ee904ed52ae653cfef6026ba8e99707024d9e3d0e67a730c",
    "dev": "1ac1c2c2dc8fc1df3d5db9a576b3486bf776b77adb968902a3acbffa1b4314b7",
    "test": "f786c60a89fc7a711488a519c91e7d6ca5c9423178ba7edbf3c47198850119de",
}


def lire(chemin: Path) -> list[tuple[list[str], list[str]]]:
    """Phrases (formes de surface, étiquettes) ; les contractions (« du ») gardent leur forme."""
    out = []
    mots: list[str] = []
    tags: list[str] = []
    fin_mwt, pos_mwt = 0, -1
    mwt_tags: list[str] = []
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if not ligne:
            if mots:
                out.append((mots, tags))
            mots, tags, fin_mwt, pos_mwt = [], [], 0, -1
            continue
        if ligne.startswith("#"):
            continue
        c = ligne.split("\t")
        if "-" in c[0]:
            _, b = c[0].split("-")
            fin_mwt = int(b)
            mots.append(c[1])
            tags.append("")
            pos_mwt = len(tags) - 1
            mwt_tags = []
            continue
        if "." in c[0]:
            continue
        idx = int(c[0])
        if idx <= fin_mwt:
            mwt_tags.append(c[3])
            if idx == fin_mwt:
                tags[pos_mwt] = "ADP+DET" if mwt_tags[:1] == ["ADP"] and "DET" in mwt_tags else "+".join(mwt_tags)
            continue
        mots.append(c[1])
        tags.append(c[3])
    return out


def exactitude(e: Etiqueteur, phrases) -> float:
    justes = total = 0
    for mots, tags in phrases:
        pred = e.etiqueter(mots)
        justes += sum(p == t for p, t in zip(pred, tags, strict=True))
        total += len(tags)
    return justes / total


def main() -> None:
    d = Path(sys.argv[1])
    parts = {}
    for s, h in EMPREINTES.items():
        f = d / f"fr_gsd-ud-{s}.conllu"
        if hashlib.sha256(f.read_bytes()).hexdigest() != h:
            sys.exit(f"Empreinte inattendue : {f}")
        parts[s] = lire(f)
    e = Etiqueteur()
    t0 = time.time()
    e.entrainer(parts["train"])
    duree = time.time() - t0
    res = {s: round(exactitude(e, parts[s]), 4) for s in ("dev", "test")}
    t0 = time.time()
    n = sum(len(m) for m, _ in parts["test"])
    exactitude(e, parts["test"])
    vitesse = n / (time.time() - t0)
    meta = {"corpus": "UD French-GSD r2.15", "licence": "CC BY-SA 4.0", "exactitude": res,
            "phrases_entrainement": len(parts["train"])}
    e.enregistrer(MODELE, meta)
    sortie = RACINE / "evaluation" / "results" / "etiqueteur.json"
    sortie.write_text(json.dumps({**meta, "duree_entrainement_s": round(duree, 1),
                                  "jetons_par_seconde": round(vitesse), "traits": len(e.poids),
                                  "taille_modele_octets": MODELE.stat().st_size}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(res), f"{MODELE.stat().st_size} octets, {vitesse:.0f} jetons/s")


if __name__ == "__main__":
    main()
