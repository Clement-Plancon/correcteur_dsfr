"""Adaptateur Word (DOCX) : extraction localisée et correction ciblée des nœuds texte.

Seuls les éléments ``w:t`` des paragraphes corrigés sont modifiés ; toutes les autres parties
du paquet sont recopiées à l'identique (voir package.py). Sont lus : corps du document
(y compris tableaux, zones de texte et contrôles de contenu), en-têtes, pieds de page, notes de
bas de page et de fin, commentaires.

Ne sont jamais modifiés : résultats de champs (sommaire, numéros de page, références croisées),
texte supprimé en suivi des modifications, instructions de champ, éléments non textuels.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

from lxml import etree

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_, plan_edits
from .docx_suivi import Revisions, apply_edit_suivi, premier_id_libre
from .package import Package
from .runs import Para, Piece, apply_edit, fmt_key

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
R_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
REL_BASE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def w(tag: str) -> str:
    return f"{{{W}}}{tag}"


P, T, R, RPR, PPR = w("p"), w("t"), w("r"), w("rPr"), w("pPr")
TAB, BR, CR, SYM, NBH, SOFTH = w("tab"), w("br"), w("cr"), w("sym"), w("noBreakHyphen"), w("softHyphen")
FLDCHAR, FLDSIMPLE = w("fldChar"), w("fldSimple")
NOTE_MARKS = {w("footnoteRef"), w("endnoteRef")}
# Sous-arbres dont le texte n'appartient pas au paragraphe courant ou n'est pas visible.
SKIP = {w("del"), w("moveFrom"), PPR, RPR, w("txbxContent"), f"{{{MC}}}Fallback", w("instrText"),
        w("delText"), w("footnoteReference"), w("endnoteReference")}
ATOMS = {TAB: "\t", BR: "\n", CR: "\n", NBH: "‑"}
HEADING = re.compile(r"^(heading|titre|title|berschrift|ttulo)", re.IGNORECASE)

PART_GROUPS = {
    "document": ("corps", "Corps du document"),
    "header": ("entetes", "En-têtes et pieds de page"),
    "footer": ("entetes", "En-têtes et pieds de page"),
    "footnotes": ("notes", "Notes de bas de page et de fin"),
    "endnotes": ("notes", "Notes de bas de page et de fin"),
    "comments": ("commentaires", "Commentaires"),
}


def _rels(pkg: Package, part: str) -> list[tuple[str, str]]:
    """Relations (type, cible absolue) d'une partie."""
    d, base = posixpath.split(part)
    rel = posixpath.join(d, "_rels", base + ".rels")
    if not pkg.has(rel):
        return []
    out = []
    for el in pkg.xml(rel).getroot():
        if el.get("TargetMode") == "External":
            continue
        tgt = el.get("Target", "")
        full = posixpath.normpath(tgt.lstrip("/") if tgt.startswith("/") else posixpath.join(d, tgt))
        out.append((el.get("Type", ""), full))
    return out


def text_parts(pkg: Package) -> list[tuple[str, str]]:
    """Parties textuelles (nom, nature), dans un ordre stable."""
    main = next((t for ty, t in _rels(pkg, "") if ty == OFFICE_DOC), None) if pkg.has("_rels/.rels") else None
    if main is None:
        main = "word/document.xml"
    if not pkg.has(main):
        raise DocumentError("Document Word incomplet (partie principale absente).")
    parts = [(main, "document")]
    order = {"header": 1, "footer": 2, "footnotes": 3, "endnotes": 4, "comments": 5}
    extra = []
    for ty, tgt in _rels(pkg, main):
        kind = ty.removeprefix(REL_BASE)
        if kind in order and pkg.has(tgt):
            extra.append((order[kind], tgt, kind))
    extra.sort(key=lambda x: (x[0], [int(n) if n.isdigit() else n for n in re.split(r"(\d+)", x[1])]))
    return parts + [(t, k) for _, t, k in extra]


def _owned_iter(p: etree._Element):
    """Parcourt, dans l'ordre du document, les éléments qui appartiennent au paragraphe ``p``."""
    stack = [iter(p)]
    while stack:
        try:
            el = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if not isinstance(el.tag, str):
            continue
        if el.tag in SKIP or el.tag == P:
            continue
        yield el
        stack.append(iter(el))


# Éléments de w:settings placés après w:updateFields (ordre imposé par le schéma).
AFTER_UPDATE_FIELDS = frozenset({"hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
                        "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
                        "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown",
                        "smartTagType", "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags",
                        "decimalSymbol", "listSeparator"})



def build_pieces(p: etree._Element) -> list[Piece]:
    pieces: list[Piece] = []
    pos = 0
    in_result: list[bool] = []  # pile des champs complexes ouverts : True une fois « separate » passé
    # Les proxys lxml n'ont pas d'identité stable (id()) : on conserve les éléments eux-mêmes.
    in_simple_field = {t for fs in p.iter(FLDSIMPLE) for t in fs.iter(T)}
    after_note_mark = False
    for el in _owned_iter(p):
        tag = el.tag
        if tag in NOTE_MARKS:
            # Le numéro de note est suivi d'une espace de séparation, qui n'est pas une faute.
            after_note_mark = True
            continue
        if tag == FLDCHAR:
            kind = el.get(w("fldCharType"))
            if kind == "begin":
                in_result.append(False)
            elif kind == "separate" and in_result:
                in_result[-1] = True
            elif kind == "end" and in_result:
                in_result.pop()
            continue
        protected = any(in_result) or el in in_simple_field
        if tag == T:
            txt = el.text or ""
            run = el.getparent()
            fmt = fmt_key(run.find(RPR) if run is not None else None, ("rsidRPr", "rsidR", "rsidDel"))
            if after_note_mark and txt and not txt.strip():
                protected = True
            after_note_mark = False
            pieces.append(Piece("text", el, pos, pos + len(txt), txt, protected, None, fmt))
            pos += len(txt)
        elif tag in ATOMS:
            c = ATOMS[tag]
            pieces.append(Piece("atom", el, pos, pos + 1, c, True))
            pos += 1
        elif tag == SYM:
            pieces.append(Piece("atom", el, pos, pos + 1, "￼", True))
            pos += 1
    return pieces


def make_para(p: etree._Element) -> Para:
    return Para(p, build_pieces(p), rebuild=lambda: build_pieces(p))


def _tables_index(root: etree._Element) -> dict[etree._Element, str]:
    """Libellé « Tableau n, ligne l, cellule c » des paragraphes situés dans un tableau."""
    labels: dict[etree._Element, str] = {}
    for ti, tbl in enumerate(root.iter(w("tbl")), start=1):
        for ri, tr in enumerate(tbl.iterchildren(w("tr")), start=1):
            for ci, tc in enumerate(tr.iterchildren(w("tc")), start=1):
                for p in tc.iter(P):
                    labels.setdefault(p, f"Tableau {ti}, ligne {ri}, cellule {ci}")
    return labels


def _style(p: etree._Element) -> str:
    st = p.find(f"{PPR}/{w('pStyle')}")
    return st.get(w("val"), "") if st is not None else ""


def iter_paragraphs(tree: etree._ElementTree):
    """Paragraphes de la partie, hors copies de compatibilité (mc:Fallback)."""
    for p in tree.getroot().iter(P):
        anc = p.getparent()
        skip = False
        while anc is not None:
            if anc.tag in (f"{{{MC}}}Fallback", w("del"), w("moveFrom")):
                skip = True
                break
            anc = anc.getparent()
        if not skip:
            yield p


def _fallback_twins(p: etree._Element) -> list[etree._Element]:
    """Paragraphe équivalent dans la copie de compatibilité VML d'une zone de texte, s'il existe."""
    anc, choice = p.getparent(), None
    while anc is not None:
        if anc.tag == f"{{{MC}}}Choice":
            choice = anc
            break
        anc = anc.getparent()
    if choice is None:
        return []
    alt = choice.getparent()
    fb = alt.find(f"{{{MC}}}Fallback") if alt is not None else None
    if fb is None:
        return []
    choice_ps = list(choice.iter(P))
    fb_ps = list(fb.iter(P))
    if len(choice_ps) != len(fb_ps):
        return []
    return [fb_ps[choice_ps.index(p)]]


class DocxAdapter(Adapter):
    format_id = "docx"
    label = "Word (DOCX)"
    extensions = (".docx",)
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    reinjection = True
    limitations = (
        "Les résultats de champs (sommaire, numéros de page, références croisées) ne sont pas modifiés.",
        "Le texte des graphiques, SmartArt, objets incorporés et images n’est pas analysé.",
        "Les numéros de page ne sont pas connus (la pagination dépend du logiciel d’affichage).",
        "Une correction à cheval sur deux mises en forme prend celle du début du passage (signalé).",
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover - la détection est centralisée
        return False

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, etree._Element]]:
        segs: list[Segment] = []
        elements: dict[str, etree._Element] = {}
        counters: dict[str, int] = {}
        for part, kind in text_parts(pkg):
            tree = pkg.xml(part)
            tables = _tables_index(tree.getroot()) if kind == "document" else {}
            group, group_label = PART_GROUPS[kind]
            for idx, p in enumerate(iter_paragraphs(tree)):
                para = make_para(p)
                text = para.text
                if not text.strip():
                    continue
                sid = f"{part}#{idx}"
                elements[sid] = p
                is_heading = bool(HEADING.match(_style(p)))
                counters[kind] = counters.get(kind, 0) + 1
                n = counters[kind]
                if kind == "document":
                    label = tables.get(p) or (f"Titre {n}" if is_heading else f"Paragraphe {n}")
                elif kind in ("header", "footer"):
                    label = f"{'En-tête' if kind == 'header' else 'Pied de page'} ({posixpath.basename(part)})"
                elif kind == "comments":
                    label = f"Commentaire, paragraphe {n}"
                else:
                    label = f"Note, paragraphe {n}"
                editable = any(pc.kind == "text" and not pc.protected for pc in para.pieces)
                segs.append(Segment(
                    id=sid, text=text, label=label, group=group, group_label=group_label, editable=editable,
                    kind="titre" if is_heading else ("cellule" if p in tables else "paragraphe"),
                    meta={"part": part, "index": idx, "protected": para.protected_ranges()},
                ))
        return segs, elements

    def _inspect(self, pkg: Package) -> tuple[list[Warning_], list[str]]:
        warnings: list[Warning_] = []
        not_analyzed: list[str] = []
        names = pkg.names
        if any(n.startswith("_xmlsignatures/") for n in names):
            warnings.append(Warning_("signature", "Le document est signé numériquement : le fichier corrigé ne "
                                     "portera plus de signature valide.", "avertissement"))
        if any(n.startswith("word/charts/") for n in names):
            not_analyzed.append("texte des graphiques")
        if any(n.startswith("word/diagrams/") for n in names):
            not_analyzed.append("texte des diagrammes SmartArt")
        if any(n.startswith("word/embeddings/") for n in names):
            not_analyzed.append("objets incorporés (feuilles de calcul, présentations…)")
        if any(n.startswith("word/media/") for n in names):
            not_analyzed.append("texte éventuellement présent dans les images (aucune reconnaissance de caractères)")
        if pkg.has("word/settings.xml"):
            st = pkg.xml("word/settings.xml").getroot()
            if st.find(w("trackRevisions")) is not None:
                warnings.append(Warning_("suivi", "Le suivi des modifications est activé dans ce document : "
                                         "choisissez l’export « modifications suivies » pour que les "
                                         "corrections y apparaissent comme telles.", "information"))
            prot = st.find(w("documentProtection"))
            if prot is not None and prot.get(w("enforcement")) in ("1", "true", "on"):
                warnings.append(Warning_("protection", "Le document est protégé contre la modification : la "
                                         "protection est conservée dans le fichier corrigé.", "information"))
        main = text_parts(pkg)[0][0]
        root = pkg.xml(main).getroot()
        if root.find(f".//{w('ins')}") is not None or root.find(f".//{w('del')}") is not None:
            warnings.append(Warning_("revisions", "Le document contient des modifications suivies non acceptées : "
                                     "le texte supprimé n’est pas analysé, le texte inséré l’est.", "information"))
        return warnings, not_analyzed

    def extract(self, path: Path) -> Extraction:
        with Package(path) as pkg:
            segs, _ = self._segments(pkg)
            warnings, not_analyzed = self._inspect(pkg)
            return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta={"parts": len(text_parts(pkg))})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict],
              options: dict | None = None) -> ApplyReport:
        """Réinjecte les corrections ; ``options["mode"] == "suivi"`` : modifications suivies Word."""
        rep = ApplyReport(output_mime=self.mime)
        suivi = (options or {}).get("mode") == "suivi"
        with Package(path) as pkg:
            segs, elements = self._segments(pkg)
            rev = Revisions(prochain_id=premier_id_libre([pkg.xml(part).getroot() for part, _ in text_parts(pkg)]))

            def appliquer(para: Para, e: Edit):
                if suivi:
                    return apply_edit_suivi(para, e.start, e.end, e.replacement, rev)
                return apply_edit(para, e.start, e.end, e.replacement)

            current = {s.id: s for s in segs}
            modified: dict[str, etree._ElementTree] = {}
            fmt_warn = 0
            for sid, lst in edits.items():
                seg = current.get(sid)
                if seg is None or seg.text != segments.get(sid, {}).get("text"):
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable ou modifié"}
                                    for e in lst]
                    continue
                p = elements[sid]
                para = make_para(p)
                twins = [make_para(t) for t in _fallback_twins(p)]
                twins = [t for t in twins if t.text == para.text]
                kept, bad = plan_edits(lst, len(seg.text))
                rep.skipped += bad
                for e in kept:
                    res = appliquer(para, e)
                    if not res.applied:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                        continue
                    for t in twins:
                        appliquer(t, e)
                    rep.applied.append(e.suggestion_id)
                    if res.warning:
                        fmt_warn += 1
                modified[seg.meta["part"]] = pkg.xml(seg.meta["part"])
            titres = [sid for sid in edits if current.get(sid) is not None and current[sid].kind == "titre"]
            if any(e.suggestion_id in set(rep.applied) for sid in titres for e in edits[sid]) and \
                    self._request_field_update(pkg, modified):
                rep.warnings.append(Warning_("sommaire", "Un titre a été corrigé et le document contient un sommaire "
                                             "(table des matières) : le traitement de texte proposera de mettre à "
                                             "jour les champs à l’ouverture du fichier.", "information"))
            if suivi and rep.applied:
                rep.warnings.append(Warning_("suivi", f"{len(rep.applied)} correction(s) enregistrée(s) comme "
                                             f"modifications suivies au nom de « {rev.auteur} » : à accepter ou "
                                             "refuser dans le traitement de texte.", "information"))
            if fmt_warn:
                rep.warnings.append(Warning_("mise_en_forme", f"{fmt_warn} correction(s) portent sur un passage dont "
                                             "la mise en forme varie : la mise en forme du début du passage a été "
                                             "appliquée au texte remplacé.", "avertissement"))
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    def _request_field_update(self, pkg: Package, modified: dict) -> bool:
        """Demande la mise à jour des champs à l'ouverture si le document contient un sommaire (champ TOC)."""
        main = text_parts(pkg)[0][0]
        root = pkg.xml(main).getroot()
        has_toc = any(re.match(r"\s*TOC\b", t.text or "") for t in root.iter(w("instrText"))) or \
            any(re.match(r"\s*TOC\b", f.get(w("instr"), "")) for f in root.iter(FLDSIMPLE))
        if not has_toc or not pkg.has("word/settings.xml"):
            return False
        tree = pkg.xml("word/settings.xml")
        st = tree.getroot()
        uf = st.find(w("updateFields"))
        if uf is not None:
            uf.set(w("val"), "true")
        else:
            uf = etree.Element(w("updateFields"))
            uf.set(w("val"), "true")
            nxt = next((c for c in st if isinstance(c.tag, str) and (
                etree.QName(c).localname in AFTER_UPDATE_FIELDS or etree.QName(c).namespace != W)), None)
            if nxt is not None:
                nxt.addprevious(uf)
            else:
                st.append(uf)
        modified["word/settings.xml"] = tree
        return True

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            for part, _ in text_parts(pkg):
                pkg.xml(part)
            self._segments(pkg)
