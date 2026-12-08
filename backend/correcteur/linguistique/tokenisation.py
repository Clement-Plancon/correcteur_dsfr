"""Segmentation du français en phrases et en jetons, positions en points de code.

Conventions proches de celles des corpus arborés Universal Dependencies (UD French-GSD), sur
lesquels l'étiqueteur est entraîné :
- élisions séparées et gardant l'apostrophe : « l’ », « qu’ », « jusqu’ » ;
- mots composés à trait d'union gardés entiers (« peut-être », « grand-mère »), sauf les
  pronoms postposés (« donne-moi » → « donne », « -moi » ; « a-t-il » → « a », « -t-il ») ;
- nombres (« 3,5 », « 10 000 ») et sigles à points gardés entiers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

APOS = "'’"
_ELISIONS = {"l", "d", "j", "m", "n", "s", "t", "c", "qu", "jusqu", "lorsqu", "puisqu", "quoiqu",
             "presqu", "quelqu"}
_CLITIQUES = r"(?:-t)?-(?:je|tu|il|elle|on|nous|vous|ils|elles|le|la|les|lui|leur|moi|toi|y|en|ce|là|ci)"
_MOT = r"[^\W\d_](?:[^\W_]|[-‐'’](?=[^\W\d_]))*"
_JETON = re.compile(
    r"(?P<nombre>\d+(?:[   ]\d{3})*(?:[.,]\d+)?)"
    r"|(?P<mot>" + _MOT + r"(?:[" + APOS + r"](?=[^\W\d_]))?)"
    r"|(?P<autre>\S)",
    re.UNICODE,
)
_CLITIQUE_FIN = re.compile(r"(" + _CLITIQUES + r")+$", re.IGNORECASE)
_EXCEPTIONS_TRAIT = {"peut-être", "c'est-à-dire", "au-delà", "là-bas", "celui-ci", "celle-ci",
                     "ceux-ci", "celles-ci", "celui-là", "celle-là", "ceux-là", "celles-là", "ci-dessous",
                     "ci-dessus", "ci-joint", "ci-après", "vis-à-vis", "rendez-vous", "va-et-vient"}
_INSECABLES = {"aujourd’hui", "aujourd'hui", "presqu’île", "presqu'île", "prud’homme", "prud'homme",
               "prud’hommes", "prud'hommes", "quelqu’un", "quelqu'un", "quelqu’une", "quelqu'une"}
_FIN_PHRASE = re.compile(r"[.!?…]+[»”\")\]]*\s+(?=[«“\"(\[]?\s*[A-ZÀ-ÖØ-Þ0-9])")


@dataclass(slots=True)
class Jeton:
    texte: str
    debut: int
    fin: int
    genre: str  # mot, nombre, ponct

    @property
    def bas(self) -> str:
        return self.texte.lower().replace("’", "'")


def _decouper_mot(texte: str, debut: int) -> list[Jeton]:
    out: list[Jeton] = []
    if texte.lower().replace("’", "'") in _EXCEPTIONS_TRAIT or texte.lower() in _INSECABLES:
        return [Jeton(texte, debut, debut + len(texte), "mot")]
    # Élision en tête (« l’arbre », « qu’il », « jusqu’au »)
    m = re.match(r"([^\W\d_]+)([" + APOS + r"])", texte)
    if m and m.group(1).lower() in _ELISIONS and len(texte) > m.end():
        n = m.end()
        out.append(Jeton(texte[:n], debut, debut + n, "mot"))
        return out + _decouper_mot(texte[n:], debut + n)
    bas = texte.lower()
    if "-" in texte and bas not in _EXCEPTIONS_TRAIT:
        c = _CLITIQUE_FIN.search(texte)
        if c and c.start() > 0:
            tete = texte[: c.start()]
            out.append(Jeton(tete, debut, debut + len(tete), "mot"))
            # Chaque pronom postposé est un jeton (« -t-il » reste entier).
            pos = c.start()
            for p in re.finditer(r"(?:-t)?-[^\W\d_]+", texte[c.start():], re.UNICODE):
                s = c.start() + p.start()
                out.append(Jeton(p.group(), debut + s, debut + s + len(p.group()), "mot"))
                pos = s + len(p.group())
            assert pos == len(texte)
            return out
    return [Jeton(texte, debut, debut + len(texte), "mot")]


def jetons(texte: str, decalage: int = 0) -> list[Jeton]:
    """Découpe un texte en jetons ; positions absolues (``decalage`` ajouté)."""
    out: list[Jeton] = []
    for m in _JETON.finditer(texte):
        s = m.start() + decalage
        if m.lastgroup == "mot":
            out.extend(_decouper_mot(m.group(), s))
        elif m.lastgroup == "nombre":
            out.append(Jeton(m.group(), s, s + len(m.group()), "nombre"))
        else:
            out.append(Jeton(m.group(), s, s + 1, "ponct"))
    return out


def phrases(texte: str) -> list[tuple[int, int]]:
    """Bornes (début, fin) des phrases du texte (heuristique ponctuation + majuscule)."""
    bornes: list[tuple[int, int]] = []
    pos = 0
    for paragraphe in re.finditer(r"[^\n]+", texte):
        pos = paragraphe.start()
        for m in _FIN_PHRASE.finditer(paragraphe.group()):
            fin = paragraphe.start() + m.end()
            bornes.append((pos, fin))
            pos = fin
        if pos < paragraphe.end():
            bornes.append((pos, paragraphe.end()))
    return [(a, b) for a, b in bornes if texte[a:b].strip()]
