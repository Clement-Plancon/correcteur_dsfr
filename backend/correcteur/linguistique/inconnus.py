"""Analyse des mots inconnus des moteurs : dérivation savante et vraisemblance d'une faute.

Deux méthodes générales, sans liste propre à un corpus :

1. **Dérivation par préfixe** : un mot formé d'un préfixe savant productif et d'un mot attesté
   (« autoconfiguration », « photopolymère », « microchiroptères », « extratropical ») ou de
   deux mots attestés reliés par un trait d'union est une formation régulière, pas une faute.
2. **Modèle du canal bruité simplifié** : un mot inconnu n'est présenté comme une faute que si
   une proposition proche (au plus deux modifications, accents et casse ignorés) est un mot
   attesté **et** fréquent dans les corpus du lexique ; sinon il s'agit le plus souvent d'un
   nom propre, d'un terme technique ou d'un mot étranger : signalé « à vérifier ».
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

from .lexique import lexique

PREFIXES = sorted({
    "anti", "archi", "auto", "bio", "co", "contre", "cyber", "déca", "di", "électro", "endo", "exo", "extra",
    "géo", "hémi", "hétéro", "homo", "hydro", "hyper", "hypo", "infra", "inter", "intra", "iso", "macro",
    "méga", "méta", "micro", "mini", "mono", "multi", "néo", "non", "omni", "para", "péri", "photo", "pluri",
    "poly", "post", "pré", "proto", "pseudo", "radio", "re", "ré", "rétro", "semi", "sous", "super", "supra",
    "sur", "télé", "thermo", "trans", "tri", "ultra", "uni", "vidéo", "nano", "giga", "kilo", "milli",
    "astro", "aéro", "agro", "audio", "chrono", "crypto", "écho", "éco", "ethno", "gastro", "hélio", "histo",
    "immuno", "magnéto", "mécano", "neuro", "paléo", "patho", "phyto", "psycho", "socio", "spectro", "techno",
    "zoo", "cardio", "dermato", "entéro", "épi", "glyco", "hémo", "lipo", "myco", "ostéo", "pneumo", "physio",
}, key=len, reverse=True)
# Préfixes courts (re, ré, co, di, sur…) exclus : ils produisent de faux découpages (« comission »).
PREFIXES = [p for p in PREFIXES if len(p) >= 4]
SEUIL_FREQUENCE = 2_000  # occurrences cumulées dans les corpus du lexique (≈ 0,07 par million)


def _connu(mot: str) -> bool:
    return lexique().existe(mot) or lexique().existe(mot.lower())


@lru_cache(maxsize=20_000)
def derive_valide(mot: str) -> bool:
    """Le mot est une formation régulière à partir de mots attestés."""
    b = mot.lower().strip("-")
    if "-" in b:
        parts = [x for x in b.split("-") if x]
        return len(parts) >= 2 and all(_connu(x) or x in PREFIXES for x in parts) and _connu(parts[-1])
    for pfx in PREFIXES:
        if b.startswith(pfx) and len(b) - len(pfx) >= 4:
            reste = b[len(pfx):]
            # « auto-école », « ré-écrire » ; voyelle doublée ou s ajouté après un préfixe en voyelle
            if _connu(reste) or (reste[:1] == pfx[-1:] and _connu(reste[1:])):
                return True
            if pfx[-1] in "aeiouo" and reste[:1] == "s" and _connu(reste[1:]) and reste[1:2] in "aeiouéè":
                return True
    return False


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _distance(a: str, b: str) -> int:
    """Distance de Damerau-Levenshtein (transpositions adjacentes)."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            c = a[i - 1] != b[j - 1]
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def faute_vraisemblable(mot: str, propositions: list[str], seuil: int = SEUIL_FREQUENCE, distance_max: int = 2) -> bool:
    """Une proposition proche est un mot attesté et fréquent : la faute est vraisemblable."""
    w = _sans_accents(mot)
    lx = lexique()
    for r in propositions[:5]:
        if not r or (" " in r) != (" " in mot):
            continue
        if _distance(w, _sans_accents(r)) > distance_max:
            continue
        mots_r = [x for x, y in zip(r.split(), mot.split(), strict=False) if x != y] or [r]
        f = min(max(lx.frequence(x), lx.frequence(x.lower()), lx.frequence(x[:1].upper() + x[1:])) for x in mots_r)
        if f >= seuil:
            return True
    return False


_ALPHABET = "abcdefghijklmnopqrstuvwxyzàâäçéèêëîïôöùûüœ-'"


def _candidats(mot: str) -> set[str]:
    """Formes à une modification (suppression, inversion, substitution, insertion) ou à deux
    suppressions (lettres en trop : « enseignenements »)."""
    m = mot.lower()
    coupes = [(m[:i], m[i:]) for i in range(len(m) + 1)]
    sup = {a + b[1:] for a, b in coupes if b}
    inv = {a + b[1] + b[0] + b[2:] for a, b in coupes if len(b) > 1}
    sub = {a + c + b[1:] for a, b in coupes if b for c in _ALPHABET}
    ins = {a + c + b for a, b in coupes for c in _ALPHABET}
    sup2 = {x[:i] + x[i + 1:] for x in sup for i in range(len(x))} if len(m) >= 8 else set()
    return (sup | inv | sub | ins | sup2) - {m}


@lru_cache(maxsize=5_000)
def suggestions_lexique(mot: str, seuil: int = SEUIL_FREQUENCE, n: int = 3) -> tuple[str, ...]:
    """Mots attestés et fréquents proches du mot inconnu, du plus fréquent au moins fréquent."""
    if len(mot) < 4 or len(mot) > 30 or " " in mot:
        return ()
    lx = lexique()
    trouves: list[tuple[int, str]] = []
    for c in _candidats(mot):
        f = lx.frequence(c)
        if f >= seuil:
            trouves.append((-f, c))
    trouves.sort()
    out = []
    for _, c in trouves[:n]:
        out.append(c[:1].upper() + c[1:] if mot[:1].isupper() else c)
    return tuple(out)
