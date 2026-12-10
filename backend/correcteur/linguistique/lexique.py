"""Lexique morphologique du moteur de règles (formes fléchies, lemmes, morphologie, fréquences).

Données : lexique Grammalecte 7.7 (Dicollecte, MPL-2.0), dérivé par scripts/lexique-deriver.py.
Le fichier compressé est converti au premier usage en base SQLite en lecture seule (construite
dans l'image Docker au moment de la construction) : la mémoire de l'API reste faible, chaque
recherche est mise en cache.
"""

from __future__ import annotations

import gzip
import os
import sqlite3
import tempfile
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "data" / "lexique" / "lexique-fr.tsv.gz"
VERSION_SCHEMA = "1"  # schéma de la base (les analyses sont calculées à la lecture)

MODES = {"infi", "ppre", "ppas", "ipre", "iimp", "ipsi", "ifut", "cond", "spre", "simp", "impe"}
PERSONNES = {"1sg", "2sg", "3sg", "1pl", "2pl", "3pl", "1jsg", "1isg", "3pl!"}


@dataclass(frozen=True, slots=True)
class Analyse:
    """Une lecture possible d'une forme."""

    lemme: str
    cat: str  # NOM ADJ VER DET PREP PRO CONJ ADV NPR NUM INTJ AUTRE
    sous: str  # sous-catégorie (detpos, prorel, cjsub, ppas…) ou ""
    genre: str  # m, f, e (épicène) ou ""
    nombre: str  # s, p, i (invariable) ou ""
    mode: str  # infi, ppas, ipre… (verbes) ou ""
    personne: str  # 1s … 3p ou ""
    aux: str  # « a » (avoir), « e » (être), « ae » ou ""
    tags: str

    @property
    def est_verbe_conjugue(self) -> bool:
        return self.cat == "VER" and self.mode not in ("", "infi", "ppas", "ppre")


def analyser_tags(lemme: str, tags: str) -> list[Analyse]:
    """Convertit les étiquettes Grammalecte en une ou plusieurs analyses normalisées."""
    mots = tags.split()
    genre = "m" if "mas" in mots else "f" if "fem" in mots else "e" if "epi" in mots else ""
    nombre = "s" if "sg" in mots else "p" if "pl" in mots else "i" if "inv" in mots else ""
    out: list[Analyse] = []
    tete = mots[0] if mots else ""
    if tete.startswith("v") and len(tete) > 2 and tete[1] in "0123":
        drapeaux = tete[2:]
        aux = ("a" if drapeaux[-1:] == "a" else "") + ("e" if drapeaux[-2:-1] == "e" else "")
        mode = next((m for m in mots if m in MODES), "")
        pers_l = [p for p in mots if p in PERSONNES] if mode not in ("ppas", "infi", "ppre") else []
        conv = {"1jsg": "1s", "1isg": "1s", "3pl!": "3p"}
        for pers in dict.fromkeys(conv.get(p, p.replace("sg", "s").replace("pl", "p")) for p in pers_l) or [""]:
            out.append(Analyse(lemme, "VER", mode, genre, nombre, mode, pers, aux, tags))
        if mode == "ppas" and "adj" in mots:
            out.append(Analyse(lemme, "ADJ", "ppas", genre, nombre, "", "", "", tags))
        return out
    if tete == "mg":
        rest = mots[1:]
        if any(r.startswith("det") for r in rest):
            sous = next(r for r in rest if r.startswith("det"))
            out.append(Analyse(lemme, "DET", sous, genre, nombre, "", "", "", tags))
        if "prep" in rest or "prepv" in rest:
            out.append(Analyse(lemme, "PREP", "prep", "", "", "", "", "", tags))
        pro = [r for r in rest if r.startswith("pro") and r != "proadv"]
        if pro:
            pers = next((r for r in rest if r in ("1pe", "2pe", "3pe")), "")
            out.append(Analyse(lemme, "PRO", pro[0], genre, nombre, "", pers, "", tags))
        if "cjco" in rest or "cjsub" in rest or "cj" in rest:
            out.append(Analyse(lemme, "CONJ", "cjsub" if "cjsub" in rest else "cjco", "", "", "", "", "", tags))
        if "adv" in rest or "negadv" in rest or "advint" in rest or "proadv" in rest:
            out.append(Analyse(lemme, "ADV", "neg" if "negadv" in rest else "", "", "", "", "", "", tags))
        if not out:
            out.append(Analyse(lemme, "AUTRE", " ".join(rest), genre, nombre, "", "", "", tags))
        return out
    if "nom" in mots:
        out.append(Analyse(lemme, "NOM", "", genre, nombre, "", "", "", tags))
    if "adj" in mots:
        out.append(Analyse(lemme, "ADJ", "", genre, nombre, "", "", "", tags))
    if "npr" in mots or "prn" in mots or "patr" in mots:
        out.append(Analyse(lemme, "NPR", "", genre, nombre, "", "", "", tags))
    if "adv" in mots or "loc.adv" in mots:
        out.append(Analyse(lemme, "ADV", "", "", "", "", "", "", tags))
    if "nb" in mots or "nbro" in mots:
        out.append(Analyse(lemme, "NUM", "", genre, nombre, "", "", "", tags))
    if "interj" in mots:
        out.append(Analyse(lemme, "INTJ", "", "", "", "", "", "", tags))
    if not out:
        out.append(Analyse(lemme, "AUTRE", tete, genre, nombre, "", "", "", tags))
    return out


def _chemin_base() -> Path:
    env = os.environ.get("CORRECTEUR_LEXIQUE_BASE")
    if env:
        return Path(env)
    pres = SOURCE.with_suffix("").with_suffix(".sqlite")
    if pres.exists() or os.access(pres.parent, os.W_OK):
        return pres
    return Path(tempfile.gettempdir()) / "correcteur-lexique-fr.sqlite"


def construire_base(cible: Path) -> None:
    """Construit la base SQLite depuis le fichier compressé (écriture atomique)."""
    cible.parent.mkdir(parents=True, exist_ok=True)
    tmp = cible.with_name(cible.name + f".{os.getpid()}.tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.execute("CREATE TABLE meta (cle TEXT PRIMARY KEY, valeur TEXT)")
    con.execute("CREATE TABLE formes (forme TEXT, lemme TEXT, tags TEXT, occ INTEGER, sousdic TEXT)")
    with gzip.open(SOURCE, "rt", encoding="utf-8") as f:
        lignes = (ligne.rstrip("\n").split("\t") for ligne in f if not ligne.startswith("#"))
        con.executemany("INSERT INTO formes VALUES (?,?,?,?,?)", (lg for lg in lignes if len(lg) == 5))
    con.execute("CREATE INDEX i_forme ON formes(forme)")
    con.execute("CREATE INDEX i_lemme ON formes(lemme)")
    con.execute("INSERT INTO meta VALUES ('schema', ?)", (VERSION_SCHEMA,))
    con.execute("INSERT INTO meta VALUES ('source_taille', ?)", (str(SOURCE.stat().st_size),))
    con.commit()
    con.close()
    os.replace(tmp, cible)


class Lexique:
    """Accès en lecture seule, sûr entre fils d'exécution (une connexion par fil)."""

    def __init__(self, chemin: Path | None = None) -> None:
        self.chemin = chemin or _chemin_base()
        if not self._a_jour():
            construire_base(self.chemin)
        self._local = threading.local()

    def _a_jour(self) -> bool:
        if not self.chemin.exists():
            return False
        try:
            con = sqlite3.connect(f"file:{self.chemin}?mode=ro", uri=True)
            meta = dict(con.execute("SELECT cle, valeur FROM meta").fetchall())
            con.close()
        except sqlite3.Error:
            return False
        return meta.get("schema") == VERSION_SCHEMA and meta.get("source_taille") == str(SOURCE.stat().st_size)

    def _con(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            con = sqlite3.connect(f"file:{self.chemin}?mode=ro&immutable=1", uri=True, check_same_thread=False)
            self._local.con = con
        return con

    @lru_cache(maxsize=200_000)  # noqa: B019 — instance unique par processus
    def analyses(self, forme: str) -> tuple[Analyse, ...]:
        """Analyses de la forme exacte (casse comprise)."""
        rows = self._con().execute("SELECT lemme, tags FROM formes WHERE forme = ?", (forme,)).fetchall()
        out: list[Analyse] = []
        for lemme, tags in rows:
            out.extend(analyser_tags(lemme, tags))
        return tuple(out)

    def analyser(self, mot: str) -> tuple[Analyse, ...]:
        """Analyses du mot, en essayant aussi la forme en minuscules (début de phrase)."""
        res = self.analyses(mot)
        if mot[:1].isupper():
            bas = mot[:1].lower() + mot[1:]
            res = res + self.analyses(bas)
            if not res and mot.isupper():
                res = self.analyses(mot.lower())
        return res

    def existe(self, mot: str) -> bool:
        return bool(self.analyser(mot))

    @lru_cache(maxsize=100_000)  # noqa: B019
    def frequence(self, forme: str) -> int:
        row = self._con().execute("SELECT MAX(occ) FROM formes WHERE forme = ?", (forme,)).fetchone()
        return int(row[0] or 0)

    @lru_cache(maxsize=50_000)  # noqa: B019
    def formes(self, lemme: str) -> tuple[tuple[str, Analyse], ...]:
        """Toutes les formes fléchies d'un lemme, avec leur analyse."""
        rows = self._con().execute("SELECT forme, lemme, tags FROM formes WHERE lemme = ?", (lemme,)).fetchall()
        return tuple((f, a) for f, lm, t in rows for a in analyser_tags(lm, t))

    def flechir(self, lemme: str, cat: str, genre: str = "", nombre: str = "", mode: str = "",
                personne: str = "") -> list[str]:
        """Formes du lemme compatibles avec les traits demandés (traits vides : indifférents)."""
        res: list[tuple[int, str]] = []
        for f, a in self.formes(lemme):
            if a.cat != cat:
                continue
            if genre and a.genre not in (genre, "e", ""):
                continue
            if nombre and a.nombre not in (nombre, "i"):
                continue
            if mode and a.mode != mode:
                continue
            if personne and a.personne != personne:
                continue
            res.append((-self.frequence(f), f))
        return [f for _, f in sorted(set(res))]


_INSTANCE: Lexique | None = None
_VERROU = threading.Lock()


def lexique() -> Lexique:
    global _INSTANCE
    with _VERROU:
        if _INSTANCE is None:
            _INSTANCE = Lexique()
        return _INSTANCE
