"""Politique de réduction des faux positifs de la stratégie « optimisée ».

Chaque règle de cette politique est justifiée par une mesure sur le corpus de
développement (evaluation/corpus/dev) et reportée dans docs/BENCHMARKS.md.
Le corpus de test n'est jamais utilisé pour l'ajuster.

Règles :

P1 — Sigles et noms propres inconnus. Un mot absent des dictionnaires, écrit
     entièrement en majuscules (sigle) ou commençant par une majuscule hors début
     de phrase (nom propre probable), n'est plus présenté comme une faute certaine
     mais comme une suggestion « à vérifier ». Les propositions restent affichées.

P2 — Erreurs en cascade. Lorsqu'un moteur seul signale un accord ou une
     conjugaison à proximité immédiate (même phrase, moins de ``CASCADE_WINDOW``
     caractères) d'une erreur signalée par tous les moteurs, ce signalement est
     le plus souvent une conséquence de la première erreur (accord recalculé sur
     un mot mal orthographié, choix d'un autre mot à modifier). Il est retiré ;
     une nouvelle analyse après correction de la première erreur le fera
     réapparaître s'il était fondé.
"""

from __future__ import annotations

import re

from ..models import Agreement, Category, Kind, Severity
from .categories import Classification
from .merge import Candidate

ENABLED = {"P1": True, "P2": True}
CASCADE_WINDOW = 25
_SENT_END = re.compile(r"[.!?…]\s")
_UPPER = re.compile(r"^[A-ZÀ-ÖØ-Þ]{2,10}s?$")


def _sentence_start(text: str, pos: int) -> bool:
    before = text[:pos].rstrip("   «“\"(")
    return not before or before[-1] in ".!?…\n:"


def _same_sentence(text: str, a: int, b: int) -> bool:
    lo, hi = min(a, b), max(a, b)
    return not _SENT_END.search(text, lo, hi)


def apply_policy(text: str, cands: list[Candidate], active_engines: set[str]) -> list[Candidate]:
    out: list[Candidate] = []
    multi = len(active_engines & {"languagetool", "grammalecte"}) > 1
    anchors = [c for c in cands if c.agreement == Agreement.UNANIME and c.cls.kind == Kind.ERREUR]
    for c in cands:
        if ENABLED["P1"] and c.cls.subcategory == "Mot inconnu":
            w = c.original
            proper = w[:1].isupper() and not _sentence_start(text, c.start)
            if _UPPER.match(w) or proper:
                c.cls = Classification(Category.ORTHOGRAPHE, "Sigle ou nom propre inconnu", Kind.SUGGESTION,
                                       Severity.INFORMATION)
        if (ENABLED["P2"] and multi and c.agreement == Agreement.UNIQUE
                and c.cls.category in {Category.GRAMMAIRE, Category.CONJUGAISON}
                and c.cls.subcategory != "Mot inconnu"):
            near = any(
                a is not c and not (a.start == c.start and a.end == c.end)
                and min(abs(a.start - c.end), abs(c.start - a.end)) <= CASCADE_WINDOW
                and _same_sentence(text, a.start, c.start)
                for a in anchors
            )
            if near:
                continue
        out.append(c)
    return out
