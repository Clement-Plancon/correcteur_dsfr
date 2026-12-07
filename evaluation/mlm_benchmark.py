#!/usr/bin/env python3
"""Expérience : effet du classement des variantes par modèle de langue masqué sur les signalements.

Entrées : signalements des moteurs (configuration « optimisee » de benchmark.py, option
--signalements) et scores des variantes (evaluation/mlm_candidats.py). Trois usages mesurés,
séparément puis ensemble :

- ajout : une variante nettement plus vraisemblable que le mot écrit (écart > seuil) et aucun
  signalement des moteurs à cet endroit → nouveau signalement ;
- filtre : un signalement des moteurs dont la première proposition est une variante nettement
  moins vraisemblable que le mot écrit → retiré ;
- reclassement : propositions des moteurs ordonnées par vraisemblance.

Protocole : le corpus `dev` est partagé de façon déterministe (empreinte de l'identifiant) en
une moitié A, qui sert à choisir les seuils, et une moitié B, qui sert à les valider. Le corpus
`test` ne sert jamais à régler : il n'est mesuré qu'avec les seuils fixés (option --seuils).

    uv run python ../evaluation/mlm_benchmark.py --signalements S.json --mlm mlm-dev.jsonl
    uv run python ../evaluation/mlm_benchmark.py --split test --signalements T.json \\
        --mlm mlm-test.jsonl --seuils 3.0,4.0 --sortie ../evaluation/results/mlm-test.json
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import evaluate
from corpus_format import load_split
from mlm_candidats import DETERMINANTS, HOMOPHONES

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

GRILLE = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0]


def partie(identifiant: str) -> str:
    return "A" if hashlib.sha1(identifiant.encode()).digest()[0] % 2 == 0 else "B"


def appliquer(texte: str, sugg: list[dict], positions: list[dict], seuil_ajout: float | None,
              seuil_filtre: float | None, reclasser: bool) -> list[dict]:
    out = copy.deepcopy(sugg)
    par_empan = {(p["debut"], p["fin"]): p for p in positions}
    if seuil_filtre is not None or reclasser:
        garde = []
        for s in out:
            p = par_empan.get((s["start"], s["end"]))
            if s["kind"] == "erreur" and p and s["replacements"]:
                score = dict(zip(p["formes"], p["scores"]))
                orig = p["scores"][0]
                if reclasser and all(r in score for r in s["replacements"]):
                    s["replacements"] = sorted(s["replacements"], key=lambda r: -score[r])
                r0 = s["replacements"][0]
                if seuil_filtre is not None and r0 in score and orig - score[r0] > seuil_filtre:
                    continue
            garde.append(s)
        out = garde
    if seuil_ajout is not None:
        for p in positions:
            orig, alts = p["scores"][0], list(zip(p["scores"][1:], p["formes"][1:]))
            meilleurs = sorted((a for a in alts if a[0] - orig > seuil_ajout
                                and meme_ensemble(p["formes"][0], a[1])), reverse=True)
            if not meilleurs:
                continue
            if any(s["kind"] == "erreur" and s["start"] < p["fin"] and p["debut"] < s["end"] for s in out):
                continue
            out.append({"kind": "erreur", "start": p["debut"], "end": p["fin"],
                        "replacements": [f for _, f in meilleurs],
                        "sources": [{"engine": "mlm", "rule_id": "VARIANTE_PLUS_PROBABLE"}]})
    return out


def mesurer(items, sig, mlm, ajout, filtre, reclasser) -> dict:
    res = {it.id: appliquer(it.text, sig[it.id], mlm.get(it.id, []), ajout, filtre, reclasser) for it in items}
    return evaluate(items, res)


def resume(m: dict) -> dict:
    return {k: m[k] for k in ("precision", "recall", "f05", "tp", "fp", "fn", "top1_accuracy", "correct_items_with_fp")}


def ligne(nom: str, m: dict) -> str:
    return (f"{nom:<34} P={m['precision']:.3f} R={m['recall']:.3f} F0.5={m['f05']:.3f} "
            f"FP={m['fp']:>3} FN={m['fn']:>3} top1={m['top1_accuracy']:.3f} corrects+FP={m['correct_items_with_fp']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--signalements", type=Path, required=True)
    ap.add_argument("--mlm", type=Path, required=True)
    ap.add_argument("--seuils", help="seuils fixés « ajout,filtre » (obligatoire pour le test)")
    ap.add_argument("--sortie", type=Path)
    args = ap.parse_args()
    items = load_split(Path(__file__).resolve().parent / "corpus", args.split)
    sig = json.loads(args.signalements.read_text())
    if sig["split"] != args.split:
        sys.exit("Signalements d'un autre corpus.")
    sig = sig["configs"]["optimisee"]
    mlm = {}
    for line in args.mlm.open(encoding="utf-8"):
        d = json.loads(line)
        mlm[d["id"]] = d["positions"]
    manque = [it.id for it in items if it.id not in mlm]
    if manque:
        sys.exit(f"Scores absents pour {len(manque)} éléments.")
    rapport: dict = {"split": args.split}

    if args.split == "test" or args.seuils:
        if not args.seuils:
            sys.exit("Corpus test : seuils fixés obligatoires (--seuils), aucun réglage sur le test.")
        sa, sf = (float(x) for x in args.seuils.split(","))
        base = mesurer(items, sig, mlm, None, None, False)
        rapport["seuils"] = {"ajout": sa, "filtre": sf}
        for nom, conf in [("moteurs", (None, None, False)), ("reclassement", (None, None, True)),
                          ("filtre", (None, sf, False)), ("ajout", (sa, None, False)),
                          ("ajout+filtre+reclassement", (sa, sf, True))]:
            m = base if nom == "moteurs" else mesurer(items, sig, mlm, *conf)
            rapport[nom] = resume(m)
            print(ligne(nom, m))
    else:
        parts = {p: [it for it in items if partie(it.id) == p] for p in "AB"}
        print(f"Moitié A (réglage) : {len(parts['A'])} éléments ; moitié B (validation) : {len(parts['B'])}")
        choix = {}
        for usage in ("ajout", "filtre"):
            print(f"\n{usage} — grille sur A")
            meilleur = None
            for s in GRILLE:
                conf = (s, None, False) if usage == "ajout" else (None, s, False)
                m = mesurer(parts["A"], sig, mlm, *conf)
                print(ligne(f"  seuil {s}", m))
                if meilleur is None or m["f05"] > meilleur[0]:
                    meilleur = (m["f05"], s)
            choix[usage] = meilleur[1]
        rapport["seuils_choisis_sur_A"] = choix
        print(f"\nSeuils choisis sur A : {choix}")
        for p in "AB":
            print(f"\nMoitié {p}")
            rapport[p] = {}
            for nom, conf in [("moteurs", (None, None, False)), ("reclassement", (None, None, True)),
                              ("filtre", (None, choix["filtre"], False)), ("ajout", (choix["ajout"], None, False)),
                              ("ajout+filtre+reclassement", (choix["ajout"], choix["filtre"], True))]:
                m = mesurer(parts[p], sig, mlm, *conf)
                rapport[p][nom] = resume(m)
                print(ligne(nom, m))
    if args.sortie:
        args.sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
