"""Moteur linguistique propre : point d'entrée utilisé par l'orchestrateur (source « propre »).

Déterministe, local, sans modèle génératif : lexique libre, étiqueteur perceptron, règles,
classifieur de confusions (perceptron), règles stylistiques.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator

from ..models import Category, Kind, Severity, Source
from ..orchestrator.categories import Classification
from ..orchestrator.merge import Candidate
from .analyse import Phrase, analyser
from .confusion import classifieur
from .regles import REGLES, Signalement, _casse
from .style import REGLES_STYLE

ENGINE = "propre"
LABEL = "Moteur linguistique intégré"
VERSION = "10"  # à incrémenter à chaque changement de règles ou de ressources
LOG = logging.getLogger(__name__)
_CATS = {"grammaire": Category.GRAMMAIRE, "conjugaison": Category.CONJUGAISON,
         "orthographe": Category.ORTHOGRAPHE, "typographie": Category.TYPOGRAPHIE, "style": Category.STYLE}


def confusions(ph: Phrase) -> Iterator[Signalement]:
    """Homophones par classifieur de contexte (``confusion.py``) : après les règles, qui priment."""
    clf = classifieur()
    if clf is None:
        return
    mots = [m.texte for m in ph.mots]
    for i, prop, _marge in clf.candidats(mots, [m.upos for m in ph.mots]):
        m = ph.mots[i]
        if i > 0 and m.texte[:1].isupper():
            continue  # « La Défense », « Le Mans » : nom propre
        yield Signalement(m.debut, m.fin, [_casse(m.texte, prop)], "C1_CONFUSION", "grammaire", "Homophones",
                          f"Homophone : le contexte appelle plutôt « {prop} » que « {m.texte} ».")


def signalements(texte: str, regles_desactivees: set[str] | None = None) -> list[Signalement]:
    out: list[Signalement] = []
    vus: set[tuple[int, int]] = set()
    for ph in analyser(texte):
        for regle in (*REGLES, confusions, *REGLES_STYLE):
            for s in regle(ph):
                if regles_desactivees and s.regle in regles_desactivees:
                    continue
                if (s.debut, s.fin) in vus or texte[s.debut:s.fin] in s.propositions:
                    continue
                vus.add((s.debut, s.fin))
                out.append(s)
    return out


def scan(texte: str) -> list[Candidate]:
    try:
        sigs = signalements(texte)
    except Exception:  # pragma: no cover - le moteur propre ne doit jamais bloquer l'analyse
        LOG.exception("erreur du moteur propre")
        return []
    out: list[Candidate] = []
    for s in sigs:
        cat = _CATS[s.categorie]
        kind = Kind.SUGGESTION if cat == Category.STYLE else Kind.ERREUR
        sev = Severity.INFORMATION if kind == Kind.SUGGESTION else Severity.ERREUR
        out.append(Candidate(
            start=s.debut, end=s.fin, original=texte[s.debut:s.fin], replacements=s.propositions,
            cls=Classification(cat, s.sous_categorie, kind, sev), message=s.message,
            sources=[Source(engine=ENGINE, rule_id=s.regle, engine_category=s.sous_categorie, message=s.message,
                            replacements=s.propositions)],
            rule_id=f"{ENGINE}:{s.regle}",
        ))
    return out
