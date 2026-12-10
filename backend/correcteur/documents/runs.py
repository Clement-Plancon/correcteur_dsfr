"""Texte d'un paragraphe réparti sur plusieurs nœuds XML (« runs ») et modification ciblée.

Un paragraphe Word, PowerPoint ou OpenDocument est découpé en morceaux :
- ``text`` : contenu d'un nœud texte, modifiable ;
- ``atom`` : caractère non modifiable (tabulation, saut de ligne, symbole) ;
- les morceaux ``protected`` (résultat d'un champ calculé, par exemple) sont lus mais jamais modifiés.

Stratégie de correction à cheval sur plusieurs runs (ADR 0005) : le remplacement est écrit dans le
premier run concerné (dont il prend la mise en forme), le reste du passage est retiré des runs
suivants ; si les runs concernés n'ont pas la même mise en forme, un avertissement est produit.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from lxml import etree

XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


@dataclass
class Piece:
    kind: str  # text | atom
    node: etree._Element | None
    start: int
    end: int
    text: str
    protected: bool = False
    # Attribut portant le texte : None = .text de l'élément ; "tail" = .tail
    slot: str | None = None
    fmt: str = ""  # empreinte de la mise en forme (comparaison entre runs)


@dataclass
class Para:
    element: etree._Element
    pieces: list[Piece]
    rebuild: Callable[[], list[Piece]] = field(repr=False, default=list)

    @property
    def text(self) -> str:
        return "".join(p.text for p in self.pieces)

    def protected_ranges(self) -> list[list[int]]:
        out: list[list[int]] = []
        for p in self.pieces:
            if (p.protected or p.kind == "atom") and p.end > p.start:
                if out and out[-1][1] == p.start:
                    out[-1][1] = p.end
                else:
                    out.append([p.start, p.end])
        return out


def _get(p: Piece) -> str:
    return (p.node.tail if p.slot == "tail" else p.node.text) or ""


def _set(p: Piece, value: str, preserve_space: bool) -> None:
    if p.slot == "tail":
        p.node.tail = value
    else:
        p.node.text = value
        # xml:space="preserve" n'est ajouté que si les espaces risquent d'être normalisés.
        if preserve_space and value and (value != value.strip() or "  " in value):
            p.node.set(XML_SPACE, "preserve")


@dataclass
class EditResult:
    applied: bool
    reason: str = ""
    warning: str = ""


def apply_edit(para: Para, start: int, end: int, replacement: str, preserve_space: bool = True) -> EditResult:
    """Applique une modification [start, end) → replacement à un paragraphe."""
    pieces = para.pieces
    total = pieces[-1].end if pieces else 0
    if not (0 <= start <= end <= total):
        return EditResult(False, "position hors du paragraphe")
    if start == end:
        # Insertion : en fin du morceau texte qui précède, sinon au début du suivant.
        cands = [p for p in pieces if p.kind == "text" and not p.protected and p.end == start] or \
                [p for p in pieces if p.kind == "text" and not p.protected and p.start <= start < p.end] or \
                [p for p in pieces if p.kind == "text" and not p.protected and p.start == start]
        if not cands:
            return EditResult(False, "aucun texte modifiable à cet endroit")
        p = cands[0]
        cur = _get(p)
        off = start - p.start
        _set(p, cur[:off] + replacement + cur[off:], preserve_space)
        para.pieces = para.rebuild()
        return EditResult(True)
    touched = [p for p in pieces if p.start < end and p.end > start]
    if any(p.kind == "atom" for p in touched):
        return EditResult(False, "le passage contient un élément non textuel (tabulation, saut de ligne, symbole)")
    if any(p.protected for p in touched):
        return EditResult(False, "le passage appartient à un champ calculé ou à une zone protégée")
    texts = [p for p in touched if p.kind == "text"]
    if not texts:
        return EditResult(False, "aucun texte modifiable dans le passage")
    warning = ""
    if len({p.fmt for p in texts}) > 1:
        warning = "mise en forme différente dans le passage corrigé : la correction prend celle du début"
    first, last = texts[0], texts[-1]
    if first is last:
        cur = _get(first)
        a, b = start - first.start, end - first.start
        _set(first, cur[:a] + replacement + cur[b:], preserve_space)
    else:
        cur = _get(first)
        _set(first, cur[:start - first.start] + replacement, preserve_space)
        for mid in texts[1:-1]:
            _set(mid, "", preserve_space)
        cur = _get(last)
        _set(last, cur[end - last.start:], preserve_space)
    para.pieces = para.rebuild()
    return EditResult(True, warning=warning)


def fmt_key(rpr: etree._Element | None, ignore_attrs: tuple[str, ...] = ()) -> str:
    """Empreinte de mise en forme d'un run (propriétés sérialisées, sans identifiants de révision)."""
    if rpr is None:
        return ""
    clone = etree.fromstring(etree.tostring(rpr))
    for el in clone.iter():
        for a in list(el.attrib):
            if any(a.endswith(x) for x in ignore_attrs):
                del el.attrib[a]
    return etree.tostring(clone, method="c14n").decode()
