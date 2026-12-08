"""Analyse d'une phrase : jetons, étiquettes grammaticales et lectures morphologiques."""

from __future__ import annotations

from dataclasses import dataclass, field

from .etiqueteur import etiqueteur, lectures
from .lexique import Analyse
from .tokenisation import Jeton, jetons, phrases


@dataclass(slots=True)
class Mot:
    jeton: Jeton
    upos: str
    lectures: tuple[Analyse, ...]
    i: int = 0

    @property
    def texte(self) -> str:
        return self.jeton.texte

    @property
    def bas(self) -> str:
        return self.jeton.bas

    @property
    def debut(self) -> int:
        return self.jeton.debut

    @property
    def fin(self) -> int:
        return self.jeton.fin

    def cats(self) -> set[str]:
        return {a.cat for a in self.lectures}

    def lect(self, cat: str) -> list[Analyse]:
        return [a for a in self.lectures if a.cat == cat]


@dataclass(slots=True)
class Phrase:
    debut: int
    fin: int
    mots: list[Mot] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.mots)

    def __getitem__(self, i: int) -> Mot | None:
        return self.mots[i] if 0 <= i < len(self.mots) else None


def analyser(texte: str) -> list[Phrase]:
    et = etiqueteur()
    out: list[Phrase] = []
    for a, b in phrases(texte):
        js = jetons(texte[a:b], a)
        if not js:
            continue
        tags = et.etiqueter([j.texte for j in js])
        ph = Phrase(a, b)
        for i, (j, t) in enumerate(zip(js, tags, strict=True)):
            lx = lectures(j.texte, t) if j.genre == "mot" else ()
            ph.mots.append(Mot(j, t, lx, i))
        out.append(ph)
    return out
