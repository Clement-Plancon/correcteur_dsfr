"""Adaptateur PowerPoint (PPTX) : diapositives, tableaux, notes, graphiques, SmartArt, modèles.

Les diapositives sont lues dans l'ordre de la présentation (``ppt/presentation.xml``), chacune avec
ses zones de texte et tableaux, ses graphiques et diagrammes SmartArt (``pptx_objects``) et ses
notes ; viennent ensuite les zones de texte fixes des dispositions et masques utilisés. Seuls les
nœuds ``a:t`` (ou ``c:v``) corrigés sont modifiés ; le reste du paquet est recopié à l'identique.
Les champs (numéro de diapositive, date) ne sont jamais modifiés. Après correction, le risque de
débordement des zones de texte est estimé.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from . import pptx_objects as po
from .base import (
    Adapter,
    ApplyReport,
    DocumentError,
    Edit,
    Extraction,
    Segment,
    Warning_,
    apply_edits_to_string,
    plan_edits,
)
from .docx_adapter import _rels
from .package import Package
from .runs import Para, Piece, apply_edit, fmt_key

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PNS = "http://schemas.openxmlformats.org/presentationml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
OFFICE_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
MODERN_COMMENTS = "http://schemas.microsoft.com/office/2018/10/relationships/comments"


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


@dataclass
class Target:
    """Ce qu'un segment désigne dans le paquet."""

    kind: str  # para | label | smart | plain (texte brut d'un commentaire classique)
    part: str
    element: etree._Element | None = None  # paragraphe a:p
    label: po.ChartLabel | None = None
    drawing: str | None = None  # SmartArt : dessin mis en cache


def _alternate_fallback(p: etree._Element) -> bool:
    """Paragraphe d'une variante de repli (``mc:Fallback``), doublon de la variante principale."""
    return any(etree.QName(x).localname == "Fallback" for x in p.iterancestors())


class PptxAdapter(Adapter):
    format_id = "pptx"
    label = "PowerPoint (PPTX)"
    extensions = (".pptx",)
    mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    reinjection = True
    limitations = (
        ("Graphiques : titres, noms de séries et catégories analysés ; une étiquette est corrigée à la fois "
         "dans le graphique et dans son classeur incorporé."),
        ("SmartArt : texte corrigé dans les données et dans le dessin affiché ; masques et dispositions : seules "
         "les zones de texte fixes sont analysées (les invites des espaces réservés ne s’affichent pas)."),
        "Les champs (numéro de diapositive, date) ne sont pas modifiés.",
        ("Le débordement d’une zone de texte après correction est estimé (polices aux métriques de celles du "
         "document) et signalé."),
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, Target]]:
        segs: list[Segment] = []
        targets: dict[str, Target] = {}
        slides = slide_list(pkg)
        self.visited: set[str] = set()  # graphiques et diagrammes atteints depuis une diapositive

        def add_paras(part: str, n: int | None, group: str, glabel: str, label_of, keep=None) -> None:
            for idx, p in enumerate(pkg.xml(part).getroot().iter(AP)):
                if _alternate_fallback(p) or (keep is not None and not keep(idx, p)):
                    continue
                para = make_para(p)
                if not para.text.strip():
                    continue
                res = label_of(p)
                if res is None:
                    continue
                label, kind = res
                sid = f"{part}#{idx}"
                targets[sid] = Target("para", part, p)
                segs.append(Segment(
                    id=sid, text=para.text, label=label, group=group, group_label=glabel,
                    editable=any(pc.kind == "text" and not pc.protected for pc in para.pieces), kind=kind,
                    page=n, meta={"part": part, "index": idx, "protected": para.protected_ranges()},
                ))

        for n, slide, hidden in slides:
            group = f"diapo-{n}"
            glabel = f"Diapositive {n}" + (" (masquée)" if hidden else "")

            def slide_label(p, n=n):
                name, ph, in_table = _shape_info(p)
                if in_table:
                    return f"Diapositive {n}, tableau", "paragraphe"
                return f"Diapositive {n}, {name or 'zone de texte'}", "titre" if ph in ("title", "ctrTitle") \
                    else "paragraphe"

            add_paras(slide, n, group, glabel, slide_label)
            root = pkg.xml(slide).getroot()
            rels = po.rels_by_id(pkg, slide)
            for frame in root.iter(p_("graphicFrame")):
                nv = frame.find(f".//{p_('cNvPr')}")
                fname = nv.get("name", "") if nv is not None else ""
                chart_ref = frame.find(f".//{{{po.C}}}chart")
                if chart_ref is not None:
                    rel = rels.get(chart_ref.get(f"{{{RNS}}}id", ""))
                    if not rel or rel[2] or not pkg.has(rel[1]):
                        continue
                    chart = rel[1]
                    self.visited.add(chart)
                    add_paras(chart, n, group, glabel,
                              lambda p, n=n, f=fname: (f"Diapositive {n}, graphique « {f} », titre", "titre"))
                    croot = pkg.xml(chart).getroot()
                    book, why = po.chart_workbook(pkg, chart)
                    for k, lab in enumerate(po.chart_labels(croot)):
                        if not lab.literal and book is None and lab.editable:
                            lab.editable, lab.reason = False, why
                        sid = f"{chart}#etiquette-{k}"
                        targets[sid] = Target("label", chart, label=lab)
                        segs.append(Segment(
                            id=sid, text=lab.text, label=f"Diapositive {n}, graphique « {fname} », {lab.kind}",
                            group=group, group_label=glabel, editable=lab.editable, kind="etiquette", page=n,
                            meta={"part": chart, "label": k, "workbook": book, "sheet": lab.sheet,
                                  "cell": lab.cell, **({"reason": lab.reason} if lab.reason else {})},
                        ))
                    continue
                data, drawing = po.diagram_parts(pkg, slide, frame)
                if data:
                    self.visited.add(data)
                    ranks = {k for k, _ in po.diagram_paragraphs(pkg.xml(data).getroot())}
                    before = len(segs)
                    add_paras(data, n, group, glabel,
                              lambda p, n=n, f=fname: (f"Diapositive {n}, SmartArt « {f} »", "paragraphe"),
                              keep=lambda idx, p, ranks=ranks: idx in ranks)
                    for seg in segs[before:]:
                        targets[seg.id] = Target("smart", data, targets[seg.id].element, drawing=drawing)
            notes = _notes_part(pkg, slide)
            if notes:
                def notes_label(p, n=n):
                    _, ph, _ = _shape_info(p)
                    if ph in ("sldNum", "sldImg", "hdr", "ftr", "dt"):
                        return None
                    return f"Notes de l’orateur, diapositive {n}", "note"

                add_paras(notes, n, group, glabel, notes_label)
            # Commentaires de relecture : modernes (paragraphes DrawingML, réponses comprises) et classiques.
            for ty, tgt_part, ext in po.rels_by_id(pkg, slide).values():
                if ext or not pkg.has(tgt_part):
                    continue
                if ty == MODERN_COMMENTS:
                    add_paras(tgt_part, n, group, glabel,
                              lambda p, n=n: (f"Commentaire, diapositive {n}", "note"))
                elif ty == REL + "comments":
                    for k, cm in enumerate(pkg.xml(tgt_part).getroot().iter(p_("cm"))):
                        el = cm.find(p_("text"))
                        if el is None or not (el.text or "").strip():
                            continue
                        sid = f"{tgt_part}#cm{k}"
                        targets[sid] = Target("plain", tgt_part, el)
                        segs.append(Segment(
                            id=sid, text=el.text, label=f"Commentaire, diapositive {n}", group=group,
                            group_label=glabel, kind="note", page=n,
                            meta={"part": tgt_part, "comment": k, "protected": []}))
        for part in po.templates(pkg, [s for _, s, _ in slides]):
            name = po.template_name(pkg, part)
            add_paras(part, None, "modeles", "Masques et dispositions",
                      lambda p, name=name: (f"{name}, {_shape_info(p)[0] or 'zone de texte'}", "paragraphe"),
                      keep=lambda idx, p: po.fixed_text(p))
        return segs, targets

    def _inspect(self, pkg: Package) -> tuple[list[Warning_], list[str]]:
        warnings: list[Warning_] = []
        not_analyzed: list[str] = []
        names = pkg.names
        if any(n.startswith("_xmlsignatures/") for n in names):
            warnings.append(Warning_("signature", "La présentation est signée numériquement : le fichier corrigé ne "
                                     "portera plus de signature valide.", "avertissement"))
        orphans = [n for n in names if n.endswith(".xml") and "/_rels/" not in n and n not in self.visited and (
            (n.startswith("ppt/charts/chart") and not n.startswith("ppt/charts/chartEx"))
            or n.startswith("ppt/diagrams/data"))]
        if orphans:
            not_analyzed.append("graphiques ou SmartArt placés hors des diapositives (modèles, notes)")
        if any(n.startswith("ppt/charts/chartEx") for n in names):
            not_analyzed.append("graphiques de type récent (cascade, compartimentage…)")
        if any(n.startswith("ppt/embeddings/") and not n.lower().endswith(".xlsx") for n in names):
            not_analyzed.append("objets incorporés")
        if any(n.startswith("ppt/media/") for n in names):
            not_analyzed.append("texte éventuellement présent dans les images et vidéos")
        not_analyzed.append("texte d’invite des espaces réservés des modèles (jamais affiché)")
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
            segs, targets = self._segments(pkg)
            current = {s.id: s for s in segs}
            modified: dict[str, etree._ElementTree | bytes] = {}
            fmt_warn = 0
            books = po.Workbooks(pkg)
            # Formes touchées : texte avant correction (estimation des débordements).
            shapes: dict[int, tuple[str, etree._Element, list[tuple[str, float]]]] = {}
            smart_used: set[int] = set()
            try:
                for sid, lst in edits.items():
                    seg = current.get(sid)
                    if seg is None or seg.text != segments.get(sid, {}).get("text"):
                        rep.skipped += [{"suggestion_id": e.suggestion_id,
                                         "reason": "paragraphe introuvable ou modifié"} for e in lst]
                        continue
                    tgt = targets[sid]
                    kept, bad = plan_edits(lst, len(seg.text))
                    rep.skipped += bad
                    if tgt.kind == "label":
                        self._apply_label(pkg, tgt, seg, kept, books, modified, rep)
                        continue
                    if tgt.kind == "plain":
                        new, applied, skipped = apply_edits_to_string(seg.text, kept)
                        rep.skipped += skipped
                        if applied:
                            tgt.element.text = new
                            rep.applied += applied
                            modified[tgt.part] = pkg.xml(tgt.part)
                        continue
                    para = make_para(tgt.element)
                    twin = None
                    if tgt.kind == "smart" and tgt.drawing:
                        twin = po.drawing_paragraph(pkg.xml(tgt.part).getroot(), pkg.xml(tgt.drawing).getroot(),
                                                    tgt.element, seg.text, smart_used)
                        if twin is None:
                            rep.skipped += [{"suggestion_id": e.suggestion_id,
                                             "reason": "texte absent du dessin du SmartArt"} for e in kept]
                            continue
                    sp = next((x for x in tgt.element.iterancestors(p_("sp"))), None)
                    if sp is not None and "notesSlide" not in tgt.part and id(sp) not in shapes:
                        shapes[id(sp)] = (tgt.part, sp, po.shape_paragraphs(pkg, tgt.part, sp))
                    twin_para = make_para(twin) if twin is not None else None
                    for e in kept:
                        # DrawingML ne normalise pas les espaces : pas d'attribut xml:space.
                        res = apply_edit(para, e.start, e.end, e.replacement, preserve_space=False)
                        if not res.applied:
                            rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                            continue
                        if twin_para is not None:
                            apply_edit(twin_para, e.start, e.end, e.replacement, preserve_space=False)
                        rep.applied.append(e.suggestion_id)
                        fmt_warn += bool(res.warning)
                    modified[tgt.part] = pkg.xml(tgt.part)
                    if twin is not None:
                        modified[tgt.drawing] = pkg.xml(tgt.drawing)
                modified.update(books.payloads())
            finally:
                books.close()
            if fmt_warn:
                rep.warnings.append(Warning_("mise_en_forme", f"{fmt_warn} correction(s) portent sur un passage dont "
                                             "la mise en forme varie : la mise en forme du début du passage a été "
                                             "appliquée au texte remplacé.", "avertissement"))
            rep.warnings += self._overflow(pkg, shapes, current)
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    @staticmethod
    def _apply_label(pkg: Package, tgt: Target, seg: Segment, kept: list[Edit], books: po.Workbooks,
                     modified: dict, rep: ApplyReport) -> None:
        """Étiquette de graphique : cache du graphique et cellule du classeur incorporé, ensemble."""
        lab = tgt.label
        assert lab is not None
        if not lab.editable:
            rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": lab.reason or "étiquette non modifiable"}
                            for e in kept]
            return
        new, applied, skipped = apply_edits_to_string(seg.text, kept)
        rep.skipped += skipped
        if not applied:
            return
        if not lab.literal:
            book = seg.meta.get("workbook")
            done = [e for e in kept if e.suggestion_id in applied]
            if not book or not books.apply(book, lab.sheet or "", lab.cell or "", done):
                rep.skipped += [{"suggestion_id": sid, "reason": "cellule du classeur du graphique introuvable ou "
                                 "différente"} for sid in applied]
                return
        for v in lab.nodes:
            v.text = new
        modified[tgt.part] = pkg.xml(tgt.part)
        rep.applied += applied

    @staticmethod
    def _overflow(pkg: Package, shapes: dict, current: dict[str, Segment]) -> list[Warning_]:
        """Zones de texte dont la correction ajoute des lignes au point de dépasser leur cadre."""
        risky: list[str] = []
        shrink: list[str] = []
        for part, sp, before in shapes.values():
            box = po.shape_box(pkg, part, sp)
            if box is None or box.autofit == "shape":
                continue
            after = po.shape_paragraphs(pkg, part, sp)
            hb, ha = po.text_height(before, box), po.text_height(after, box)
            if ha <= hb + 0.5 or ha <= box.height:
                continue
            nv = sp.find(f".//{p_('cNvPr')}")
            name = nv.get("name", "") if nv is not None else ""
            n = next((s.page for s in current.values() if s.meta.get("part") == part and s.page), None)
            where = f"diapositive {n}, « {name} »" if n else f"{po.template_name(pkg, part)}, « {name} »"
            (shrink if box.autofit == "norm" else risky).append(where)
        out = []
        if risky:
            out.append(Warning_("debordement", "Le texte corrigé risque de dépasser de sa zone (estimation) : "
                                + " ; ".join(risky) + ". Vérifier la mise en page de ces zones.", "avertissement"))
        if shrink:
            out.append(Warning_("ajustement", "Le texte corrigé est plus long que sa zone ; PowerPoint réduira sa "
                                "taille automatiquement : " + " ; ".join(shrink) + ".", "information"))
        return out

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            self._segments(pkg)
