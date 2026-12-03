"""Adaptateur PowerPoint (PPTX) : texte des diapositives, tableaux et notes de l'orateur.

Les diapositives sont lues dans l'ordre de la présentation (``ppt/presentation.xml``). Seuls les
nœuds ``a:t`` des paragraphes corrigés sont modifiés ; le reste du paquet est recopié à l'identique.
Les champs (numéro de diapositive, date) ne sont jamais modifiés.
"""

from __future__ import annotations

import posixpath
from pathlib import Path

from lxml import etree

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_
from .docx_adapter import _rels
from .package import Package
from .runs import Para, Piece, apply_edit, fmt_key

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PNS = "http://schemas.openxmlformats.org/presentationml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
OFFICE_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def a(tag: str) -> str:
    return f"{{{A}}}{tag}"


def p_(tag: str) -> str:
    return f"{{{PNS}}}{tag}"


AP, AT, ARPR, ABR, AFLD = a("p"), a("t"), a("rPr"), a("br"), a("fld")
# Propriétés de run sans effet visuel (langue, marques de vérification) ignorées dans la comparaison.
FMT_IGNORE = ("lang", "altLang", "dirty", "err", "noProof", "smtClean", "bmk")


def build_pieces(p: etree._Element) -> list[Piece]:
    pieces: list[Piece] = []
    pos = 0
    for el in p.iter():
        if el is p or not isinstance(el.tag, str):
            continue
        if el.tag == AT:
            parent = el.getparent()
            txt = el.text or ""
            protected = parent is not None and parent.tag == AFLD
            fmt = fmt_key(parent.find(ARPR) if parent is not None else None, FMT_IGNORE)
            pieces.append(Piece("text", el, pos, pos + len(txt), txt, protected, None, fmt))
            pos += len(txt)
        elif el.tag == ABR:
            pieces.append(Piece("atom", el, pos, pos + 1, "\n", True))
            pos += 1
    return pieces


def make_para(p: etree._Element) -> Para:
    return Para(p, build_pieces(p), rebuild=lambda: build_pieces(p))


def slide_list(pkg: Package) -> list[tuple[int, str, bool]]:
    """(numéro, partie, masquée) des diapositives, dans l'ordre de la présentation."""
    main = next((t for ty, t in _rels(pkg, "") if ty == OFFICE_DOC), "ppt/presentation.xml")
    if not pkg.has(main):
        raise DocumentError("Présentation incomplète (partie principale absente).")
    rels = {}
    d = posixpath.dirname(main)
    rel_part = posixpath.join(d, "_rels", posixpath.basename(main) + ".rels")
    if pkg.has(rel_part):
        for el in pkg.xml(rel_part).getroot():
            tgt = el.get("Target", "")
            rels[el.get("Id")] = posixpath.normpath(tgt.lstrip("/") if tgt.startswith("/") else posixpath.join(d, tgt))
    out = []
    lst = pkg.xml(main).getroot().find(p_("sldIdLst"))
    for n, sid in enumerate(lst if lst is not None else [], start=1):
        part = rels.get(sid.get(f"{{{RNS}}}id"))
        if part and pkg.has(part):
            hidden = pkg.xml(part).getroot().get("show") == "0"
            out.append((n, part, hidden))
    return out


def _notes_part(pkg: Package, slide: str) -> str | None:
    for ty, tgt in _rels(pkg, slide):
        if ty == REL + "notesSlide" and pkg.has(tgt):
            return tgt
    return None


def _shape_info(p: etree._Element) -> tuple[str, str, bool]:
    """(nom de la forme, type d'espace réservé, dans un tableau) du paragraphe."""
    anc = p.getparent()
    in_table = False
    while anc is not None:
        if anc.tag == a("tc"):
            in_table = True
        if anc.tag in (p_("sp"), p_("graphicFrame")):
            nv = anc.find(f".//{p_('cNvPr')}")
            ph = anc.find(f".//{p_('ph')}")
            return (nv.get("name", "") if nv is not None else "", ph.get("type", "body") if ph is not None else "",
                    in_table)
        anc = anc.getparent()
    return "", "", in_table


class PptxAdapter(Adapter):
    format_id = "pptx"
    label = "PowerPoint (PPTX)"
    extensions = (".pptx",)
    mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    reinjection = True
    limitations = (
        "Le texte des masques et dispositions (modèles) n’est pas analysé.",
        "Le texte des graphiques, SmartArt et objets incorporés n’est pas analysé.",
        "Les champs (numéro de diapositive, date) ne sont pas modifiés.",
        "Une correction peut allonger un texte : le débordement éventuel d’une zone n’est pas vérifié.",
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, etree._Element]]:
        segs: list[Segment] = []
        elements: dict[str, etree._Element] = {}
        for n, slide, hidden in slide_list(pkg):
            group = f"diapo-{n}"
            glabel = f"Diapositive {n}" + (" (masquée)" if hidden else "")
            parts = [(slide, False)]
            notes = _notes_part(pkg, slide)
            if notes:
                parts.append((notes, True))
            for part, is_notes in parts:
                for idx, p in enumerate(pkg.xml(part).getroot().iter(AP)):
                    name, ph, in_table = _shape_info(p)
                    if is_notes and ph in ("sldNum", "sldImg", "hdr", "ftr", "dt"):
                        continue
                    para = make_para(p)
                    if not para.text.strip():
                        continue
                    sid = f"{part}#{idx}"
                    elements[sid] = p
                    if is_notes:
                        label = f"Notes de l’orateur, diapositive {n}"
                    elif in_table:
                        label = f"Diapositive {n}, tableau"
                    else:
                        label = f"Diapositive {n}, {name or 'zone de texte'}"
                    kind = "titre" if ph in ("title", "ctrTitle") else ("note" if is_notes else "paragraphe")
                    segs.append(Segment(
                        id=sid, text=para.text, label=label, group=group, group_label=glabel,
                        editable=any(pc.kind == "text" and not pc.protected for pc in para.pieces), kind=kind,
                        page=n, meta={"part": part, "index": idx, "protected": para.protected_ranges()},
                    ))
        return segs, elements

    def _inspect(self, pkg: Package) -> tuple[list[Warning_], list[str]]:
        warnings: list[Warning_] = []
        not_analyzed: list[str] = []
        names = pkg.names
        if any(n.startswith("_xmlsignatures/") for n in names):
            warnings.append(Warning_("signature", "La présentation est signée numériquement : le fichier corrigé ne "
                                     "portera plus de signature valide.", "avertissement"))
        if any(n.startswith("ppt/charts/") for n in names):
            not_analyzed.append("texte des graphiques")
        if any(n.startswith("ppt/diagrams/") for n in names):
            not_analyzed.append("texte des diagrammes SmartArt")
        if any(n.startswith("ppt/embeddings/") for n in names):
            not_analyzed.append("objets incorporés")
        if any(n.startswith("ppt/media/") for n in names):
            not_analyzed.append("texte éventuellement présent dans les images et vidéos")
        if any(n.startswith("ppt/comments") for n in names):
            not_analyzed.append("commentaires de relecture")
        hidden = [n for n, _, h in slide_list(pkg) if h]
        if hidden:
            warnings.append(Warning_("masquees", f"Diapositive(s) masquée(s) analysée(s) : {', '.join(map(str, hidden))}.",
                                     "information"))
        return warnings, not_analyzed

    def extract(self, path: Path) -> Extraction:
        with Package(path) as pkg:
            segs, _ = self._segments(pkg)
            warnings, not_analyzed = self._inspect(pkg)
            return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta={"slides": len(slide_list(pkg))})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        rep = ApplyReport(output_mime=self.mime)
        with Package(path) as pkg:
            segs, elements = self._segments(pkg)
            current = {s.id: s for s in segs}
            modified: dict[str, etree._ElementTree] = {}
            fmt_warn = 0
            for sid, lst in edits.items():
                seg = current.get(sid)
                if seg is None or seg.text != segments.get(sid, {}).get("text"):
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable ou modifié"}
                                    for e in lst]
                    continue
                para = make_para(elements[sid])
                last = len(seg.text) + 1
                for e in sorted(lst, key=lambda e: (e.start, e.end), reverse=True):
                    if e.end > last:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": "chevauchement"})
                        continue
                    # DrawingML ne normalise pas les espaces : pas d'attribut xml:space.
                    res = apply_edit(para, e.start, e.end, e.replacement, preserve_space=False)
                    if not res.applied:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                        continue
                    last = e.start
                    rep.applied.append(e.suggestion_id)
                    fmt_warn += bool(res.warning)
                modified[seg.meta["part"]] = pkg.xml(seg.meta["part"])
            if fmt_warn:
                rep.warnings.append(Warning_("mise_en_forme", f"{fmt_warn} correction(s) portent sur un passage dont "
                                             "la mise en forme varie : la mise en forme du début du passage a été "
                                             "appliquée au texte remplacé.", "avertissement"))
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            self._segments(pkg)
