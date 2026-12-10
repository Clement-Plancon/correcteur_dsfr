"""Classifieur de confusions d'homophones (« a/à », « ou/où », « et/est »…) : perceptron moyenné.

Méthode classique de correction contextuelle sans modèle génératif (Golding et Roth 1999,
« A Winnow-based approach to context-sensitive spelling correction ») : pour chaque ensemble de
confusion, un classifieur discriminant apprend sur du **texte correct** quel membre de
l'ensemble convient au contexte. À l'usage, le mot écrit n'est jamais un trait : le contexte
seul vote, et l'on ne signale que si un autre membre l'emporte avec une marge supérieure au
seuil propre à l'ensemble (seuils fixés sur des données de développement, abstention sinon).

Traits : mots voisins (± 2), catégories possibles d'après le lexique, étiquettes de
l'étiqueteur calculées en **masquant** le mot cible (le mot fautif ne doit pas influencer
l'étiquetage de son contexte), suffixes du mot suivant, présence d'un pronom sujet à gauche.

Modèle : ``data/modeles/confusions-fr.json.gz``, produit par ``scripts/entrainer-confusions.py``.
"""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from collections.abc import Iterator, Sequence
from pathlib import Path

from .etiqueteur import Etiqueteur, etiqueteur, signature

MODELE = Path(__file__).resolve().parent.parent / "data" / "modeles" / "confusions-fr.json.gz"
MASQUE = "▯"

ENSEMBLES: tuple[tuple[str, ...], ...] = (
    ("a", "à"), ("ou", "où"), ("et", "est"), ("son", "sont"), ("on", "ont"), ("ces", "ses"),
    ("ce", "se"), ("la", "là"), ("sa", "ça"), ("peu", "peut"), ("mais", "mes"), ("sur", "sûr"),
    ("du", "dû"), ("tout", "tous"), ("leur", "leurs"), ("quel", "quelle", "quels", "quelles"),
    ("près", "prêt"), ("voir", "voire"),
)
ENSEMBLE_DE = {m: e for e in ENSEMBLES for m in e}
NOM_ENSEMBLE = {e: "/".join(e) for e in ENSEMBLES}
_SUJETS = {"je", "j'", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles"}


def tags_masques(et: Etiqueteur, mots: Sequence[str], tags: Sequence[str], i: int) -> list[str]:
    """Étiquettes de la phrase où le mot i est masqué : recalcul local (i-2 … i+2)."""
    m = list(mots)
    m[i] = MASQUE
    out = list(tags)
    debut = max(0, i - 2)
    p1 = out[debut - 1] if debut >= 1 else "<d>"
    p2 = out[debut - 2] if debut >= 2 else "<d2>"
    for k in range(debut, min(len(m), i + 3)):
        t = et.unique.get(m[k]) or et.unique.get(m[k].lower()) if k != i else None
        if t is None:
            sc = et._score(et.traits(m, k, p1, p2))
            t = max(et.etiquettes, key=lambda e: (sc.get(e, 0.0), e))
        out[k] = t
        p2, p1 = p1, t
    return out


def traits(mots: Sequence[str], tags: Sequence[str], i: int) -> list[str]:
    """Traits du contexte du mot i (le mot lui-même n'en fait pas partie)."""
    n = len(mots)

    def w(k: int) -> str:
        return mots[k].lower() if 0 <= k < n else ("<d>" if k < 0 else "<f>")

    def t(k: int) -> str:
        return tags[k] if 0 <= k < n else ("<d>" if k < 0 else "<f>")

    def s(k: int) -> str:
        return signature(mots[k]) if 0 <= k < n else ("<d>" if k < 0 else "<f>")

    w1, w2, wp, wp2 = w(i + 1), w(i + 2), w(i - 1), w(i - 2)
    gauche = {w(k) for k in range(i - 4, i)}
    return [
        "b", f"p={wp}", f"s={w1}", f"p2={wp2}", f"s2={w2}", f"p|s={wp}|{w1}", f"pp={wp2}|{wp}",
        f"ss={w1}|{w2}", f"tp={t(i - 1)}", f"ts={t(i + 1)}", f"tpp={t(i - 2)}|{t(i - 1)}",
        f"tss={t(i + 1)}|{t(i + 2)}", f"tp|ts={t(i - 1)}|{t(i + 1)}", f"lp={s(i - 1)}", f"ls={s(i + 1)}",
        f"lp|ls={s(i - 1)}|{s(i + 1)}", f"ls2={s(i + 2)}", f"tp|s={t(i - 1)}|{w1}", f"p|ts={wp}|{t(i + 1)}",
        f"s3={w1[-3:]}", f"s2s={w1[-2:]}", f"ts|s3={t(i + 1)}|{w1[-3:]}", f"debut={i == 0}",
        f"suj={bool(gauche & _SUJETS)}", f"maj={mots[i][:1].isupper()}",
    ]


class Classifieur:
    def __init__(self) -> None:
        self.poids: dict[str, dict[str, dict[str, float]]] = {}  # ensemble → trait → classe → poids
        self.seuils: dict[str, float] = {}

    def scores(self, ensemble: tuple[str, ...], feats: list[str]) -> dict[str, float]:
        p = self.poids.get(NOM_ENSEMBLE[ensemble], {})
        sc: dict[str, float] = dict.fromkeys(ensemble, 0.0)
        for f in feats:
            for c, v in p.get(f, {}).items():
                sc[c] += v
        return sc

    def candidats(self, mots: Sequence[str], tags: Sequence[str], seuils: bool = True
                  ) -> Iterator[tuple[int, str, float]]:
        """(index, membre proposé, marge) pour chaque mot dont le contexte préfère un autre membre.

        Avec ``seuils``, seuls les mots calibrés et dont la marge dépasse le seuil sont rendus.
        """
        et = etiqueteur()
        for i, m in enumerate(mots):
            b = m.lower()
            ens = ENSEMBLE_DE.get(b)
            if ens is None or seuils and b not in self.seuils:
                continue
            sc = self.scores(ens, traits(mots, tags_masques(et, mots, tags, i), i))
            meilleur = max(ens, key=lambda c: sc[c])
            if meilleur != b and (not seuils or sc[meilleur] - sc[b] > self.seuils[b]):
                yield i, meilleur, sc[meilleur] - sc[b]

    # --- entraînement -------------------------------------------------------------------
    def entrainer(self, exemples: dict[str, list[tuple[list[str], str]]], iterations: int = 5) -> None:
        import random

        rnd = random.Random(20261209)
        for nom, ex in exemples.items():
            classes = sorted({c for _, c in ex})
            poids: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
            totaux: dict[tuple[str, str], float] = defaultdict(float)
            horo: dict[tuple[str, str], int] = defaultdict(int)
            n = 0
            ordre = list(ex)
            for _ in range(iterations):
                rnd.shuffle(ordre)
                for feats, vrai in ordre:
                    n += 1
                    sc: dict[str, float] = defaultdict(float)
                    for f in feats:
                        for c, v in poids[f].items():
                            sc[c] += v
                    pred = max(classes, key=lambda c: (sc.get(c, 0.0), c))
                    if pred != vrai:
                        for f in feats:
                            for c, d in ((vrai, 1.0), (pred, -1.0)):
                                cle = (f, c)
                                totaux[cle] += (n - horo[cle]) * poids[f][c]
                                horo[cle] = n
                                poids[f][c] += d
            moyen: dict[str, dict[str, float]] = {}
            for f, wf in poids.items():
                moy = {}
                for c, v in wf.items():
                    a = round((totaux[(f, c)] + (n - horo[(f, c)]) * v) / n, 3)
                    if abs(a) >= 0.005:
                        moy[c] = a
                if moy:
                    moyen[f] = moy
            self.poids[nom] = moyen

    # --- persistance --------------------------------------------------------------------
    def enregistrer(self, chemin: Path, meta: dict) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        donnees = {"meta": meta, "seuils": self.seuils, "poids": self.poids}
        brut = json.dumps(donnees, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        with gzip.GzipFile(chemin, "wb", compresslevel=9, mtime=0) as g:
            g.write(brut)

    @classmethod
    def charger(cls, chemin: Path = MODELE) -> Classifieur:
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            d = json.load(f)
        c = cls()
        c.poids, c.seuils = d["poids"], d.get("seuils", {})
        return c


_INSTANCE: Classifieur | None = None


def classifieur() -> Classifieur | None:
    """Modèle chargé une fois ; None s'il est absent (le moteur fonctionne alors sans lui)."""
    global _INSTANCE
    if _INSTANCE is None and MODELE.exists():
        _INSTANCE = Classifieur.charger()
    return _INSTANCE
