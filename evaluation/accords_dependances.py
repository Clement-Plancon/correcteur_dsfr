#!/usr/bin/env python3
"""Expérience : accord sujet-verbe vérifié par analyse en dépendances (sujet réel du verbe).

Méthode générale (aucune règle propre au corpus) : chaque phrase est analysée (spaCy, modèle
français local) ; pour chaque verbe conjugué, le sujet est cherché sur le verbe ou, pour un
auxiliaire ou une copule, sur son noyau ; le nombre et la personne attendus viennent du sujet
(coordination → pluriel ; personne la plus basse des membres coordonnés ; relatif « qui » →
antécédent ; collectif à déterminant défini → singulier, sauf « la plupart »). Les lectures
possibles de la forme verbale (Lexique 3.83, champ infover) évitent de signaler une forme
ambiguë compatible ; sinon, les formes du même verbe au même mode et temps, à la personne et au
nombre attendus, sont proposées. Sortie JSONL, évaluée par evaluation/mlm_benchmark.py
(option --propositions) avec le même protocole (moitiés A/B du `dev`, `test` une seule fois).

    python evaluation/accords_dependances.py --split dev --modele fr_core_news_md \\
        --lexique /chemin/Lexique383.tsv --sortie accords-dev.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus_format import load_split

COLLECTIFS = {"nombre", "majorité", "minorité", "ensemble", "partie", "moitié", "totalité", "reste",
              "foule", "groupe", "série", "quantité", "multitude", "infinité", "dizaine", "centaine",
              "millier", "tiers", "quart", "pourcentage", "plupart"}
PERSONNES_PRONOMS = {"je": (1, "s"), "j'": (1, "s"), "j’": (1, "s"), "moi": (1, "s"), "tu": (2, "s"),
                     "toi": (2, "s"), "nous": (1, "p"), "vous": (2, "p"), "il": (3, "s"), "elle": (3, "s"),
                     "on": (3, "s"), "ils": (3, "p"), "elles": (3, "p"), "eux": (3, "p"), "lui": (3, "s")}
CLITIQUES = {"ne", "n'", "n’", "me", "m'", "m’", "te", "t'", "t’", "se", "s'", "s’", "le", "la", "l'", "l’",
             "les", "lui", "leur", "y", "en", "nous", "vous"}
IGNORES = {"ce", "c'", "c’", "cela", "ça", "ceci", "qui", "que", "qu'", "qu’", "tout", "rien", "personne",
           "chacun", "aucun", "certains", "plusieurs", "beaucoup", "peu", "combien", "tant", "trop"}


def charger_lexique(path: Path):
    lectures: dict[str, set[tuple[str, str, str]]] = defaultdict(set)  # forme → (lemme, mode:temps, personne)
    formes: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["cgram"] not in ("VER", "AUX"):
                continue
            for v in filter(None, row["infover"].split(";")):
                p = v.split(":")
                if len(p) == 3 and p[2][:1] in "123":
                    cle = (row["lemme"], f"{p[0]}:{p[1]}", p[2])
                    lectures[row["ortho"]].add(cle)
                    formes[cle].add(row["ortho"])
    return lectures, formes


def trait(tok, nom: str) -> str:
    v = tok.morph.get(nom)
    return v[0] if v else ""


def attendu(sujet) -> tuple[int, str] | None:
    """(personne, nombre « s »/« p ») attendus pour ce sujet, ou None si indécidable."""
    membres = [sujet, *[c for c in sujet.subtree if c.dep_ == "conj" and c.head == sujet]]
    if len(membres) > 1:
        # Seule la coordination par « et » impose le pluriel (« ou », « ni » : accord variable).
        if any(m.lower_ in IGNORES for m in membres) or not any(
                c.dep_ == "cc" and c.lower_ == "et" for m in membres[1:] for c in m.children):
            return None
        personnes = [PERSONNES_PRONOMS.get(m.lower_, (3, ""))[0] for m in membres]
        return min(personnes), "p"
    bas = sujet.lower_
    if bas in PERSONNES_PRONOMS:
        return PERSONNES_PRONOMS[bas]
    if bas in IGNORES or sujet.pos_ == "PRON":
        if bas == "qui" and sujet.head.dep_ == "acl:relcl":
            antecedent = sujet.head.head
            # Antécédent lui-même complément d'un autre nom : rattachement ambigu.
            if (antecedent.pos_ in ("NOUN", "PROPN") and trait(antecedent, "Number")
                    and antecedent.dep_ not in ("nmod", "obl", "obl:agent", "obl:arg")
                    and not any(c.dep_ == "nmod" for c in antecedent.children)):
                return 3, "p" if trait(antecedent, "Number") == "Plur" else "s"
        return None
    if sujet.pos_ not in ("NOUN", "PROPN"):
        return None
    if sujet.lemma_ in COLLECTIFS:
        det = [c for c in sujet.children if c.dep_ == "det"]
        if sujet.lemma_ == "plupart":
            return 3, "p"
        if det and trait(det[0], "Definite") == "Def":
            return 3, "s"
        return None
    nombre = trait(sujet, "Number")
    det = [c for c in sujet.children if c.dep_ == "det" and trait(c, "Number")]
    # Nom et déterminant en désaccord : la faute peut être sur le nom, l'accord du verbe est indécidable.
    if not nombre or (det and trait(det[0], "Number") != nombre):
        return None
    return 3, "p" if nombre == "Plur" else "s"


def propositions(doc, lectures, formes) -> list[dict]:
    out = []
    for tok in doc:
        if tok.pos_ not in ("VERB", "AUX") or "Fin" not in tok.morph.get("VerbForm"):
            continue
        noyau = tok.head if tok.dep_ in ("aux", "aux:pass", "aux:tense", "cop") else tok
        sujets = [c for c in noyau.children if c.dep_ in ("nsubj", "nsubj:pass")]
        if not sujets or any(c.dep_ == "expl:subj" for c in noyau.children):
            continue
        if len(sujets) != 1 or sujets[0].i > tok.i:
            continue  # plusieurs sujets possibles, ou sujet inversé : abstention
        sujet = sujets[0]
        if any(c.dep_ in ("cc", "case", "mark") for c in sujet.children):
            continue  # second membre d'une coordination, ou groupe prépositionnel / « comme » : pas un sujet sûr
        if tok.i > 0 and doc[tok.i - 1].lower_ in ("que", "qu'", "qu’"):
            continue  # inversion dans une relative (« les heures qu'a duré la réunion »)
        if sujet.lower_ in PERSONNES_PRONOMS and any(t.lower_ not in CLITIQUES for t in doc[sujet.i + 1:tok.i]):
            continue  # un pronom sujet n'est séparé du verbe que par des clitiques
        gauche = sujet.left_edge.i
        if gauche > 0 and doc[gauche - 1].lower_ in ("et", "ou", "ni"):
            continue  # sujet précédé d'une conjonction : coordination mal analysée
        if sujet.lower_ not in PERSONNES_PRONOMS and any(
                t.lower_ in PERSONNES_PRONOMS and t.lower_ not in ("moi", "toi", "lui", "eux")
                for t in doc[sujet.i + 1:tok.i]):
            continue  # pronom personnel entre le nom et le verbe : il peut être le vrai sujet
        if sujet.lower_ in ("nous", "vous") and tok.dep_ == "conj":
            continue  # « Je vous remercie et vous souhaite… » : « vous » objet, sujet partagé
        entre = doc[sujet.i + 1:tok.i]
        if (any(t.lower_ in ("et", "ou", "ni") for t in entre) and sujet.lower_ not in PERSONNES_PRONOMS
                and not [c for c in sujet.children if c.dep_ == "conj"]):
            continue  # coordination non reconnue par l'analyseur : abstention
        a = attendu(sujet)
        lect = lectures.get(tok.lower_)
        if a is None or not lect:
            continue
        cible = f"{a[0]}{a[1]}"
        if any(p == cible for _, _, p in lect):
            continue
        candidats = set()
        for lemme, temps, _ in lect:
            candidats |= formes.get((lemme, temps, cible), set())
        if not candidats:
            continue
        repl = sorted(c for c in candidats if not c.endswith(("'", "’")) and (len(c) > 1 or c == "a"))
        if not repl:
            continue
        if tok.text[:1].isupper():
            repl = [r[:1].upper() + r[1:] for r in repl]
        out.append({"debut": tok.idx, "fin": tok.idx + len(tok.text), "remplacements": repl,
                    "sujet": sujet.text})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--modele", required=True, help="modèle spaCy installé localement ou chemin")
    ap.add_argument("--lexique", type=Path, required=True)
    ap.add_argument("--sortie", type=Path, required=True)
    args = ap.parse_args()
    import spacy

    nlp = spacy.load(args.modele)
    lectures, formes = charger_lexique(args.lexique)
    items = load_split(Path(__file__).resolve().parent / "corpus", args.split)
    t0 = time.perf_counter()
    with args.sortie.open("w", encoding="utf-8") as out:
        for it in items:
            out.write(json.dumps({"id": it.id, "propositions": propositions(nlp(it.text), lectures, formes)},
                                 ensure_ascii=False) + "\n")
    caracteres = sum(len(it.text) for it in items)
    print(f"{len(items)} éléments, {caracteres} caractères, {time.perf_counter() - t0:.1f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
