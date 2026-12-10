"""Étiqueteur grammatical : perceptron moyenné (modèle discriminant, non génératif).

Méthode classique (Collins 2002) : décodage glouton de gauche à droite ; traits lexicaux
(forme, suffixes, casse), contextuels (mots voisins, deux étiquettes précédentes) et
**morphologiques** : l'ensemble des catégories que le lexique libre attribue au mot et à ses
voisins. Le lexique rend l'étiqueteur robuste aux mots absents du corpus d'entraînement.

Étiquettes : catégories Universal Dependencies (UPOS), plus ``ADP+DET`` pour les formes
contractées (« au », « du », « des » préposition + article).

Modèle : ``data/modeles/etiqueteur-fr.json.gz``, entraîné par ``scripts/entrainer-etiqueteur.py``
sur UD French-GSD (CC BY-SA 4.0) ; voir ``data/modeles/LISEZMOI.md``.
"""

from __future__ import annotations

import gzip
import json
import random
from collections import defaultdict
from collections.abc import Iterable, Sequence
from functools import lru_cache
from pathlib import Path

from .lexique import Analyse, lexique

MODELE = Path(__file__).resolve().parent.parent / "data" / "modeles" / "etiqueteur-fr.json.gz"

# Catégories du lexique → étiquettes UPOS compatibles
CAT_UPOS = {
    "NOM": ("NOUN",), "ADJ": ("ADJ",), "VER": ("VERB", "AUX"), "DET": ("DET",), "PREP": ("ADP",),
    "PRO": ("PRON",), "CONJ": ("CCONJ", "SCONJ"), "ADV": ("ADV",), "NPR": ("PROPN",), "NUM": ("NUM",),
    "INTJ": ("INTJ",), "AUTRE": ("X",),
}
UPOS_CAT = {"NOUN": {"NOM"}, "ADJ": {"ADJ"}, "VERB": {"VER"}, "AUX": {"VER"}, "DET": {"DET"},
            "ADP": {"PREP"}, "PRON": {"PRO"}, "CCONJ": {"CONJ"}, "SCONJ": {"CONJ"}, "ADV": {"ADV"},
            "PROPN": {"NPR", "NOM"}, "NUM": {"NUM", "DET"}, "INTJ": {"INTJ"}, "ADP+DET": {"DET", "PREP"}}


@lru_cache(maxsize=100_000)
def signature(mot: str) -> str:
    """Catégories possibles d'après le lexique (« NOM|VER »), « ? » si le mot est inconnu."""
    an = lexique().analyser(mot)
    if not an:
        return "?"
    return "|".join(sorted({a.cat for a in an}))


def _forme(mot: str) -> str:
    if mot.isdigit():
        return "9"
    if any(c.isdigit() for c in mot):
        return "9x"
    if mot.isupper() and len(mot) > 1:
        return "AA"
    if mot[:1].isupper():
        return "Aa"
    return "a"


class Etiqueteur:
    def __init__(self) -> None:
        self.poids: dict[str, dict[str, float]] = {}
        self.etiquettes: list[str] = []
        self.unique: dict[str, str] = {}  # mots fréquents et non ambigus

    # --- traits ---------------------------------------------------------------------
    @staticmethod
    def traits(mots: Sequence[str], i: int, p1: str, p2: str) -> list[str]:
        m = mots[i]
        b = m.lower()
        prec = mots[i - 1].lower() if i > 0 else "<d>"
        suiv = mots[i + 1].lower() if i + 1 < len(mots) else "<f>"
        suiv2 = mots[i + 2].lower() if i + 2 < len(mots) else "<f>"
        sig = signature(m)
        return [
            "b", f"m={b}", f"s3={b[-3:]}", f"s2={b[-2:]}", f"s1={b[-1:]}", f"p2={b[:2]}",
            f"f={_forme(m)}", f"t1={p1}", f"t2={p2}|{p1}", f"t1m={p1}|{b}",
            f"pm={prec}", f"sm={suiv}", f"ss3={suiv[-3:]}", f"sm2={suiv2}",
            f"lx={sig}", f"lxp={signature(mots[i - 1]) if i > 0 else '<d>'}",
            f"lxs={signature(mots[i + 1]) if i + 1 < len(mots) else '<f>'}",
            f"lx|t1={sig}|{p1}", f"lx|sm={sig}|{suiv}", f"lx|pm={sig}|{prec}",
            f"debut={i == 0}|{_forme(m)}",
        ]

    def _score(self, feats: Iterable[str]) -> dict[str, float]:
        sc: dict[str, float] = defaultdict(float)
        for f in feats:
            w = self.poids.get(f)
            if w:
                for t, v in w.items():
                    sc[t] += v
        return sc

    def etiqueter(self, mots: Sequence[str]) -> list[str]:
        p1, p2 = "<d>", "<d2>"
        out: list[str] = []
        for i, m in enumerate(mots):
            t = self.unique.get(m) or self.unique.get(m.lower())
            if t is None:
                sc = self._score(self.traits(mots, i, p1, p2))
                t = max(self.etiquettes, key=lambda e: (sc.get(e, 0.0), e))
            out.append(t)
            p2, p1 = p1, t
        return out

    # --- entraînement (perceptron moyenné) ----------------------------------------------
    def entrainer(self, phrases: list[tuple[list[str], list[str]]], iterations: int = 6, graine: int = 7) -> None:
        compte: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for mots, tags in phrases:
            for m, t in zip(mots, tags, strict=True):
                compte[m][t] += 1
        self.etiquettes = sorted({t for _, ts in phrases for t in ts})
        self.unique = {m: max(c, key=lambda k: c[k]) for m, c in compte.items()
                       if sum(c.values()) >= 20 and max(c.values()) / sum(c.values()) >= 0.995}
        poids: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        totaux: dict[tuple[str, str], float] = defaultdict(float)
        horo: dict[tuple[str, str], int] = defaultdict(int)
        n = 0
        rnd = random.Random(graine)
        ordre = list(phrases)
        for it in range(iterations):
            rnd.shuffle(ordre)
            justes = total = 0
            for mots, tags in ordre:
                p1, p2 = "<d>", "<d2>"
                for i, vrai in enumerate(tags):
                    n += 1
                    feats = self.traits(mots, i, p1, p2)
                    sc: dict[str, float] = defaultdict(float)
                    for f in feats:
                        for t, v in poids[f].items():
                            sc[t] += v
                    pred = max(self.etiquettes, key=lambda e: (sc.get(e, 0.0), e))
                    if pred != vrai:
                        for f in feats:
                            for t, d in ((vrai, 1.0), (pred, -1.0)):
                                cle = (f, t)
                                totaux[cle] += (n - horo[cle]) * poids[f][t]
                                horo[cle] = n
                                poids[f][t] += d
                    justes += pred == vrai
                    total += 1
                    p2, p1 = p1, vrai  # forçage par la référence (apprentissage standard)
            print(f"itération {it + 1} : exactitude d'entraînement {justes / total:.4f}")
        # Moyenne des poids
        self.poids = {}
        for f, w in poids.items():
            moy = {}
            for t, v in w.items():
                cle = (f, t)
                tot = totaux[cle] + (n - horo[cle]) * v
                a = round(tot / n, 3)
                if a:
                    moy[t] = a
            if moy:
                self.poids[f] = moy

    # --- persistance ----------------------------------------------------------------
    def enregistrer(self, chemin: Path, meta: dict) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        donnees = {"meta": meta, "etiquettes": self.etiquettes, "unique": self.unique, "poids": self.poids}
        brut = json.dumps(donnees, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        with gzip.GzipFile(chemin, "wb", compresslevel=9, mtime=0) as g:
            g.write(brut)

    @classmethod
    def charger(cls, chemin: Path = MODELE) -> Etiqueteur:
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            d = json.load(f)
        e = cls()
        e.etiquettes, e.unique, e.poids = d["etiquettes"], d["unique"], d["poids"]
        return e


def lectures(mot: str, upos: str) -> tuple[Analyse, ...]:
    """Analyses du lexique compatibles avec l'étiquette choisie (toutes si aucune ne l'est)."""
    an = lexique().analyser(mot)
    cats = UPOS_CAT.get(upos, set())
    choix = tuple(a for a in an if a.cat in cats)
    if upos == "AUX":
        choix = tuple(a for a in choix if a.lemme in ("être", "avoir")) or choix
    return choix or an


_INSTANCE: Etiqueteur | None = None


def etiqueteur() -> Etiqueteur:
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = Etiqueteur.charger()
    return _INSTANCE
