"""Corrections Word enregistrées comme modifications suivies (``w:del`` / ``w:ins``).

Le passage corrigé n'est pas réécrit : ses runs sont isolés (découpés aux bornes du passage) puis
placés dans un élément ``w:del`` (leur ``w:t`` devient ``w:delText``) ; le texte de remplacement
est inséré juste après, dans un ``w:ins`` qui reprend la mise en forme du premier run supprimé.
Word, LibreOffice et les autres traitements de texte présentent alors chaque correction comme
une modification à accepter ou à refuser, au nom de l'auteur indiqué.

Les contrôles sont ceux de la correction directe (runs.apply_edit) : aucun passage contenant une
tabulation, un saut de ligne, un symbole ou un résultat de champ n'est modifié.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import UTC, datetime

from lxml import etree

from .runs import EditResult, Para, Piece

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def w(tag: str) -> str:
    return f"{{{W}}}{tag}"


T, R, RPR, DEL, INS, DELTEXT = w("t"), w("r"), w("rPr"), w("del"), w("ins"), w("delText")
AUTEUR_DEFAUT = "Correcteur"


@dataclass
class Revisions:
    """Auteur, date et numérotation des modifications suivies produites pendant un export."""

    auteur: str = AUTEUR_DEFAUT
    date: str = ""
    prochain_id: int = 1

    def __post_init__(self) -> None:
        if not self.date:
            self.date = datetime.now(UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")

    def element(self, tag: str) -> etree._Element:
        el = etree.Element(tag)
        el.set(w("id"), str(self.prochain_id))
        el.set(w("author"), self.auteur)
        el.set(w("date"), self.date)
        self.prochain_id += 1
        return el


def premier_id_libre(racines: list[etree._Element]) -> int:
    """Identifiant supérieur à tous les ``w:id`` numériques déjà présents (révisions, commentaires…)."""
    maxi = 0
    attr = w("id")
    for root in racines:
        for el in root.iter():
            v = el.get(attr) if isinstance(el.tag, str) else None
            if v is not None and v.lstrip("-").isdigit():
                maxi = max(maxi, int(v))
    return maxi + 1


def _texte(t: etree._Element, valeur: str) -> None:
    t.text = valeur
    if valeur and (valeur != valeur.strip() or "  " in valeur):
        t.set(XML_SPACE, "preserve")
    elif XML_SPACE in t.attrib:
        del t.attrib[XML_SPACE]


def _nouveau_run(modele: etree._Element) -> etree._Element:
    """Run vide qui reprend les attributs et la mise en forme (``w:rPr``) du run modèle."""
    r = etree.Element(R, attrib=dict(modele.attrib))
    rpr = modele.find(RPR)
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    return r


def _couper(t: etree._Element, k: int) -> etree._Element:
    """Coupe le run de ``t`` à la position ``k`` du texte de ``t`` ; renvoie le ``w:t`` de la suite.

    Le run d'origine garde ce qui précède (éléments antérieurs et ``t[:k]``) ; un nouveau run,
    inséré juste après, reçoit ``t[k:]`` et les éléments qui suivaient ``t`` dans le run.
    """
    run = t.getparent()
    suite = _nouveau_run(run)
    t2 = etree.SubElement(suite, T)
    txt = t.text or ""
    _texte(t2, txt[k:])
    _texte(t, txt[:k])
    for frere in list(t.itersiblings()):
        suite.append(frere)
    run.addnext(suite)
    return t2


def _isoler(p: Piece, a: int, b: int) -> etree._Element:
    """Isole dans un run à part les caractères [a, b) du morceau ``p`` ; renvoie ce run."""
    t = p.node
    if b < len(t.text or ""):
        _couper(t, b)
    run = t.getparent()
    autres_avant = [c for c in t.itersiblings(preceding=True) if c.tag != RPR]
    if a > 0 or autres_avant:
        t = _couper(t, a)
        run_avant = run
        run = t.getparent()
        if not (run_avant.find(T) is not None and (run_avant.find(T).text or "")) and \
                all(c.tag in (RPR, T) for c in run_avant):
            run_avant.getparent().remove(run_avant)  # run devenu vide
    return run


def _vers_suppression(run: etree._Element, rev: Revisions) -> etree._Element:
    d = rev.element(DEL)
    run.addprevious(d)
    d.append(run)
    for t in run.findall(T):
        t.tag = DELTEXT
    return d


def _insertion(apres: etree._Element, modele: etree._Element, texte: str, rev: Revisions) -> None:
    ins = rev.element(INS)
    r = _nouveau_run(modele)
    _texte(etree.SubElement(r, T), texte)
    ins.append(r)
    apres.addnext(ins)


def apply_edit_suivi(para: Para, start: int, end: int, replacement: str, rev: Revisions) -> EditResult:
    """Applique [start, end) → replacement sous forme de modification suivie."""
    pieces = para.pieces
    total = pieces[-1].end if pieces else 0
    if not (0 <= start <= end <= total):
        return EditResult(False, "position hors du paragraphe")
    if start == end:
        if not replacement:
            return EditResult(True)
        cands = [p for p in pieces if p.kind == "text" and not p.protected and p.end == start and p.end > p.start] \
            or [p for p in pieces if p.kind == "text" and not p.protected and p.start <= start < p.end]
        if not cands:
            return EditResult(False, "aucun texte modifiable à cet endroit")
        p = cands[0]
        off = start - p.start
        if off < len(p.text) or next(p.node.itersiblings(), None) is not None:
            _couper(p.node, off)
        run = p.node.getparent()
        _insertion(run, run, replacement, rev)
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
    if any(p.node.getparent() is None or p.node.getparent().tag != R for p in texts):
        return EditResult(False, "structure du paragraphe non prise en charge pour le suivi des modifications")
    warning = ""
    if len({p.fmt for p in texts}) > 1:
        warning = "mise en forme différente dans le passage corrigé : la correction prend celle du début"
    # Du dernier au premier morceau : les découpages ne déplacent pas les morceaux restant à traiter.
    runs = [_isoler(p, max(start, p.start) - p.start, min(end, p.end) - p.start) for p in reversed(texts)]
    runs.reverse()
    modele = copy.deepcopy(runs[0])
    dernier = None
    for run in runs:
        dernier = _vers_suppression(run, rev)
    if replacement:
        _insertion(dernier, modele, replacement, rev)
    para.pieces = para.rebuild()
    return EditResult(True, warning=warning)
