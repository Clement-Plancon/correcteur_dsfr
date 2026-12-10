#!/usr/bin/env python3
"""Expérience : effet des propositions d'accord sujet-verbe (evaluation/accords_dependances.py).

Une proposition devient un signalement si aucun signalement d'erreur des moteurs ne couvre déjà
le verbe. Même protocole que l'ADR 0016 : `dev` en moitiés A et B (aucun seuil à régler ici ;
la méthode n'est corrigée qu'au vu de la moitié A, option --detail), `test` mesuré une fois.

    uv run python ../evaluation/accords_benchmark.py --signalements S.json --propositions P.jsonl
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import _overlaps, evaluate
from corpus_format import load_split
from mlm_benchmark import ligne, partie, resume


def appliquer(sugg: list[dict], props: list[dict]) -> list[dict]:
    out = copy.deepcopy(sugg)
    for p in props:
        if any(s["kind"] == "erreur" and _overlaps(s["start"], s["end"], p["debut"], p["fin"]) for s in out):
            continue
        out.append({"kind": "erreur", "start": p["debut"], "end": p["fin"], "replacements": p["remplacements"],
                    "sources": [{"engine": "dependances", "rule_id": "ACCORD_SUJET_REEL"}]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--signalements", type=Path, required=True)
    ap.add_argument("--propositions", type=Path, required=True)
    ap.add_argument("--detail", action="store_true", help="détail des ajouts de la moitié A (dev)")
    ap.add_argument("--sortie", type=Path)
    args = ap.parse_args()
    items = load_split(Path(__file__).resolve().parent / "corpus", args.split)
    sig = json.loads(args.signalements.read_text())
    if sig["split"] != args.split:
        sys.exit("Signalements d'un autre corpus.")
    sig = sig["configs"]["optimisee"]
    props = {}
    for line in args.propositions.open(encoding="utf-8"):
        d = json.loads(line)
        props[d["id"]] = d["propositions"]
    groupes = {"test": items} if args.split == "test" else {p: [i for i in items if partie(i.id) == p] for p in "AB"}
    rapport: dict = {"split": args.split}
    for nom, groupe in groupes.items():
        base = evaluate(groupe, {i.id: sig[i.id] for i in groupe})
        avec = evaluate(groupe, {i.id: appliquer(sig[i.id], props.get(i.id, [])) for i in groupe})
        rapport[nom] = {"moteurs": resume(base), "accords": resume(avec)}
        print(f"\n{nom} ({len(groupe)} éléments)")
        print(ligne("moteurs", base))
        print(ligne("+ accords (sujet réel)", avec))
    if args.detail and args.split == "dev":
        for it in groupes["A"]:
            for s in appliquer(sig[it.id], props.get(it.id, [])):
                if s["sources"][0]["engine"] != "dependances":
                    continue
                ok = any(_overlaps(s["start"], s["end"], g.start, g.end) for g in it.errors)
                print("TP" if ok else "FP", it.id, it.text[s["start"]:s["end"]], "→", s["replacements"][:2], "|", it.text)
    if args.sortie:
        args.sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
