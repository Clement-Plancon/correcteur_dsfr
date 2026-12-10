"""Règles stylistiques déterministes du moteur propre : remarques facultatives, jamais des erreurs.

- motifs (``data/style/style-fr.tsv``) : pléonasmes, tours critiqués, anglicismes avec leurs
  équivalents recommandés, formules administratives lourdes ; un verbe du motif accepte toutes
  ses formes conjuguées et la proposition est conjuguée de même ;
- répétitions : même lemme plein (nom, adjectif, verbe) à moins de ``FENETRE_REPETITION`` mots
  dans la même phrase ;
- phrases longues : plus de ``MOTS_PHRASE_LONGUE`` mots.

Les profils choisissent les sous-catégories affichées (``orchestrator/profiles.py``).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .analyse import Mot, Phrase
from .lexique import lexique
from .regles import Signalement, _casse
from .tokenisation import jetons

FICHIER = Path(__file__).resolve().parent.parent / "data" / "style" / "style-fr.tsv"
FENETRE_REPETITION = 12
MOTS_PHRASE_LONGUE = 40
# Mots pleins trop courants pour qu'une répétition soit une maladresse.
_PLEINS_COURANTS = {"être", "avoir", "faire", "pouvoir", "devoir", "aller", "falloir", "dire", "voir",
                    "mettre", "prendre", "donner", "permettre", "venir", "savoir", "vouloir", "fois", "cas",
                    "an", "année", "jour", "mois", "partie", "nombre", "autre", "même", "tel", "grand",
                    "petit", "premier", "dernier", "nouveau", "seul", "certain", "plusieurs", "tout",
                    "article", "alinéa", "point", "page", "chapitre", "figure", "tableau"}


_LIEUX = {"haut", "bas", "dehors", "dedans", "arrière", "avant"}
_REFLECHIS = {"se", "s'", "me", "m'", "te", "t'", "nous", "vous"}


@dataclass(frozen=True, slots=True)
class Motif:
    mots: tuple[str, ...]
    lemme: bool  # le premier mot est un verbe à reconnaître sous toutes ses formes
    propositions: tuple[str, ...]
    sous_categorie: str
    explication: str


@lru_cache(maxsize=1)
def motifs() -> dict[str, list[Motif]]:
    """Motifs indexés par leur premier mot (forme ou lemme), les plus longs d'abord."""
    index: dict[str, list[Motif]] = {}
    for ligne in FICHIER.read_text(encoding="utf-8").splitlines():
        if not ligne.strip() or ligne.startswith("#"):
            continue
        motif, props, sous, expl = (ligne.split("\t") + ["", "", ""])[:4]
        lemme = motif.startswith("=")
        mots = tuple(j.bas for j in jetons(motif.lstrip("=")))
        m = Motif(mots, lemme, tuple(p for p in props.split("||") if p), sous, expl)
        index.setdefault(mots[0], []).append(m)
    for lst in index.values():
        lst.sort(key=lambda x: -len(x.mots))
    return index


def _verbe(m: Mot, lemme: str) -> bool:
    return m.upos in ("VERB", "AUX") and any(a.cat == "VER" and a.lemme == lemme for a in m.lectures)


def _conjuguer(modele: Mot, lemme_modele: str, lemme: str) -> str:
    """Forme de ``lemme`` aux mêmes traits que le verbe ``modele``."""
    lx = lexique()
    for a in modele.lectures:
        if a.cat != "VER" or a.lemme != lemme_modele:
            continue
        formes = lx.flechir(lemme, "VER", mode=a.mode, personne=a.personne,
                            genre=a.genre if a.mode == "ppas" else "", nombre=a.nombre if a.mode == "ppas" else "")
        if formes:
            return formes[0]
    return ""


def _propositions(m: Motif, mots: list[Mot]) -> list[str]:
    out: list[str] = []
    for p in m.propositions:
        morceaux: list[str] = []
        ok = True
        for x in p.split(" "):
            if x.startswith("$") and x[1:].isdigit() and int(x[1:]) <= len(mots):
                morceaux.append(mots[int(x[1:]) - 1].texte)
            elif x.startswith("@"):
                f = _conjuguer(mots[0], m.mots[0], x[1:])
                ok = ok and bool(f)
                morceaux.append(f)
            else:
                morceaux.append(x)
        if ok:
            out.append(_casse(mots[0].texte, " ".join(morceaux).replace("' ", "'").replace("’ ", "’")))
    return out


def regles_motifs(ph: Phrase) -> Iterator[Signalement]:
    idx = motifs()
    i = 0
    n = len(ph.mots)
    while i < n:
        mot = ph.mots[i]
        cands = list(idx.get(mot.bas, ()))
        for a in mot.lectures:
            if a.cat == "VER":
                cands += [m for m in idx.get(a.lemme, ()) if m.lemme]
        trouve = None
        for m in sorted(cands, key=lambda x: -len(x.mots)):
            if i + len(m.mots) > n:
                continue
            if m.lemme:
                if not _verbe(mot, m.mots[0]):
                    continue
            elif mot.bas != m.mots[0]:
                continue
            if all(ph.mots[i + k].bas == m.mots[k] for k in range(1, len(m.mots))):
                trouve = m
                break
        if trouve is None:
            i += 1
            continue
        mots = ph.mots[i:i + len(trouve.mots)]
        suiv = ph[i + len(trouve.mots)]
        if trouve.mots[-1] in _LIEUX and suiv is not None and suiv.bas in ("de", "du", "des", "d'"):
            i += 1  # « monter en haut de la tour » : complément de lieu, pas un pléonasme
            continue
        props = _propositions(trouve, mots)
        debut = mots[0].debut
        clitique = ph[i - 1]
        if trouve.lemme and clitique is not None and clitique.bas in _REFLECHIS:
            # « s'entraider mutuellement » → « s'entraider » : le pronom fait partie de l'empan.
            sep = "" if clitique.texte.endswith(("'", "’")) else " "
            props = [clitique.texte + sep + (p[:1].lower() + p[1:] if clitique.texte[:1].islower() else p)
                     for p in props]
            debut = clitique.debut
        if "’" in ph.mots[i].jeton.texte or any("’" in x.texte for x in ph.mots):
            props = [p.replace("'", "’") for p in props]
        yield Signalement(debut, mots[-1].fin, props, "S1_" + _code(trouve.sous_categorie), "style",
                          trouve.sous_categorie, trouve.explication)
        i += len(trouve.mots)


def _code(sous: str) -> str:
    return {"Pléonasmes": "PLEONASME", "Tours critiqués": "TOUR_CRITIQUE", "Anglicismes": "ANGLICISME",
            "Style": "FORMULE_LOURDE"}.get(sous, "STYLE")


def repetitions(ph: Phrase) -> Iterator[Signalement]:
    vus: dict[str, int] = {}
    for k, m in enumerate(ph.mots):
        if m.upos not in ("NOUN", "ADJ", "VERB") or len(m.texte) < 4 or m.texte[:1].isupper():
            continue
        lemmes = {a.lemme for a in m.lectures if a.cat in ("NOM", "ADJ", "VER")}
        if len(lemmes) != 1:
            continue
        (lemme,) = lemmes
        if lemme in _PLEINS_COURANTS:
            continue
        prec = vus.get(lemme)
        if prec is not None and k - prec <= FENETRE_REPETITION:
            yield Signalement(m.debut, m.fin, [], "S2_REPETITION", "style", "Répétitions",
                              f"« {lemme} » est répété à quelques mots d'intervalle ; un synonyme ou un pronom "
                              "allégerait la phrase.")
        vus[lemme] = k


def phrases_longues(ph: Phrase) -> Iterator[Signalement]:
    mots = [m for m in ph.mots if m.jeton.genre == "mot"]
    if len(mots) > MOTS_PHRASE_LONGUE:
        yield Signalement(ph.mots[0].debut, ph.mots[-1].fin, [], "S3_PHRASE_LONGUE", "style", "Phrases longues",
                          f"Phrase de {len(mots)} mots : la scinder faciliterait la lecture.")


REGLES_STYLE = [regles_motifs, repetitions, phrases_longues]
