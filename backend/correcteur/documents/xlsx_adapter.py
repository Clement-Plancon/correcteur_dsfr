"""Adaptateur Excel (XLSX) : texte des cellules, jamais les formules, nombres, dates ni codes.

Excel range le texte des cellules dans une table partagée (``xl/sharedStrings.xml``) : une même
chaîne peut figurer dans plusieurs cellules. Chaque cellule forme néanmoins **son propre segment**
(identifiant : partie de la feuille et référence de la cellule). Pour corriger une cellule dont la
chaîne est partagée, la chaîne est d'abord dupliquée dans la table et la cellule pointe vers la
copie : une correction ne modifie jamais que la cellule visée. Les cellules à texte en ligne
(``inlineStr``) sont modifiées sur place.

Les commentaires sont analysés comme des segments à part : notes classiques (``xl/commentsN.xml``,
dont le nom d'auteur en tête est protégé) et commentaires en fil de discussion
(``xl/threadedComments/``). Excel garde de chaque commentaire en fil une copie dans les notes
classiques, pour les versions anciennes : elle n'est pas analysée séparément, et la correction y
est reportée quand le texte d'origine y figure une seule fois.

Ne sont jamais analysés : cellules contenant une formule (et leur résultat), nombres, dates,
booléens, sigles et identifiants, noms de feuilles. Seuls les nœuds ``t`` concernés sont réécrits.
"""

from __future__ import annotations

import copy
import posixpath
import re
from pathlib import Path

from lxml import etree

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
from .text_adapters import is_textual_cell

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
OFFICE_DOC = REL + "officeDocument"
MAX_CELL = 32767
COMMENTS = REL + "comments"
THREADED = "http://schemas.microsoft.com/office/2017/10/relationships/threadedComment"
TC = "http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments"
MAX_GRID_VALUES = 100_000  # valeurs non textuelles transmises pour la vue en grille (parcourue par pages)
# Caractères échappés par Excel (_x000D_ …) : le texte qui en contient n'est pas modifié.
_ESCAPED = re.compile(r"_x[0-9A-Fa-f]{4}_")


def s(tag: str) -> str:
    return f"{{{S}}}{tag}"


ST, SR, SRPR, SRPH, SSI, SC, SF, SV, SIS = s("t"), s("r"), s("rPr"), s("rPh"), s("si"), s("c"), s("f"), s("v"), s("is")


def build_pieces(si: etree._Element) -> list[Piece]:
    """Morceaux d'une chaîne (``si`` ou ``is``) : ``t`` direct ou ``r/t`` ; la phonétique ``rPh`` est ignorée."""
    pieces: list[Piece] = []
    pos = 0
    for child in si:
        if child.tag == ST:
            t, fmt = child, ""
        elif child.tag == SR:
            t = child.find(ST)
            fmt = fmt_key(child.find(SRPR))
            if t is None:
                continue
        else:
            continue
        txt = t.text or ""
        pieces.append(Piece("text", t, pos, pos + len(txt), txt, bool(_ESCAPED.search(txt)), None, fmt))
        pos += len(txt)
    return pieces


def make_para(si: etree._Element) -> Para:
    return Para(si, build_pieces(si), rebuild=lambda: build_pieces(si))


def _note_pieces(text_el: etree._Element) -> list[Piece]:
    """Morceaux d'une note classique ; le nom d'auteur en tête (« Nom: », en gras) est protégé."""
    pieces = build_pieces(text_el)
    first = text_el.find(SR)
    if pieces and first is not None and pieces[0].node is first.find(ST):
        rpr = first.find(SRPR)
        if rpr is not None and rpr.find(s("b")) is not None and pieces[0].text.rstrip().endswith(":"):
            pieces[0].protected = True
    return pieces


def make_note_para(text_el: etree._Element) -> Para:
    return Para(text_el, _note_pieces(text_el), rebuild=lambda: _note_pieces(text_el))


def col_letters(ref: str) -> str:
    return "".join(c for c in ref if c.isalpha())


def workbook(pkg: Package) -> tuple[str, list[dict], str | None]:
    """(partie du classeur, feuilles dans l'ordre, table des chaînes partagées)."""
    main = next((t for ty, t in _rels(pkg, "") if ty == OFFICE_DOC), "xl/workbook.xml")
    if not pkg.has(main):
        raise DocumentError("Classeur incomplet (partie principale absente).")
    rels: dict[str, tuple[str, str]] = {}
    d = posixpath.dirname(main)
    rel_part = posixpath.join(d, "_rels", posixpath.basename(main) + ".rels")
    if pkg.has(rel_part):
        for el in pkg.xml(rel_part).getroot():
            if el.get("TargetMode") == "External":
                continue
            tgt = el.get("Target", "")
            full = posixpath.normpath(tgt.lstrip("/") if tgt.startswith("/") else posixpath.join(d, tgt))
            rels[el.get("Id", "")] = (el.get("Type", ""), full)
    shared = next((p for ty, p in rels.values() if ty == REL + "sharedStrings" and pkg.has(p)), None)
    sheets = []
    root = pkg.xml(main).getroot()
    lst = root.find(s("sheets"))
    for n, sh in enumerate(lst if lst is not None else [], start=1):
        ty, part = rels.get(sh.get(f"{{{RNS}}}id", ""), ("", ""))
        if ty == REL + "worksheet" and pkg.has(part):
            sheets.append({"n": n, "name": sh.get("name", f"Feuille {n}"), "part": part,
                           "state": sh.get("state", "visible")})
    return main, sheets, shared


class XlsxAdapter(Adapter):
    format_id = "xlsx"
    label = "Excel (XLSX)"
    extensions = (".xlsx",)
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    reinjection = True
    limitations = (
        "Seules les cellules de texte sont analysées : formules, nombres, dates, sigles et codes ne le sont pas.",
        "Les formes, graphiques, noms de feuilles et en-têtes d’impression ne sont pas analysés.",
        ("Commentaires : le nom d’auteur des notes n’est jamais modifié ; la copie de compatibilité d’un "
         "commentaire en fil n’est corrigée que si le texte d’origine y figure une seule fois."),
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, tuple]]:
        """Un segment par cellule de texte. ``elements[id]`` = (partie de la feuille, cellule, index
        de chaîne partagée ou None, élément ``si``/``is`` portant le texte)."""
        _main, sheets, shared = workbook(pkg)
        sst = list(pkg.xml(shared).getroot().iter(SSI)) if shared else []
        uses: dict[int, int] = {}
        cells: list[tuple[dict, str, etree._Element, int | None, etree._Element]] = []
        for sh in sheets:
            for c in pkg.xml(sh["part"]).getroot().iter(SC):
                t = c.get("t")
                if t == "s":
                    v = c.find(SV)
                    try:
                        idx = int((v.text or "").strip()) if v is not None else -1
                    except ValueError:
                        continue
                    if 0 <= idx < len(sst):
                        uses[idx] = uses.get(idx, 0) + 1
                        if c.find(SF) is None:
                            cells.append((sh, c.get("r", ""), c, idx, sst[idx]))
                elif t == "inlineStr" and c.find(SIS) is not None and c.find(SF) is None:
                    cells.append((sh, c.get("r", ""), c, None, c.find(SIS)))
        segs: list[Segment] = []
        elements: dict[str, tuple] = {}
        for sh, ref, c, idx, el in cells:
            para = make_para(el)
            text = para.text
            if not is_textual_cell(text):
                continue
            sid = f"{sh['part']}#{ref}"
            if sid in elements:  # référence en double (fichier anormal) : seule la première est retenue
                continue
            hidden = sh["state"] != "visible"
            elements[sid] = (sh["part"], c, idx, el)
            segs.append(Segment(
                id=sid, text=text, label=f"Feuille « {sh['name']} », cellule {ref}", group=f"feuille-{sh['n']}",
                group_label=f"Feuille « {sh['name']} »" + (" (masquée)" if hidden else ""),
                editable=any(p.kind == "text" and not p.protected for p in para.pieces), kind="cellule",
                meta={"part": sh["part"], "cell": ref, "column": col_letters(ref),
                      "shared": idx is not None and uses.get(idx, 0) > 1,
                      "protected": para.protected_ranges()},
            ))
        self._comment_segments(pkg, sheets, segs, elements)
        return segs, elements

    @staticmethod
    def _comment_parts(pkg: Package, sheet_part: str) -> tuple[str | None, str | None]:
        rels = _rels(pkg, sheet_part)
        legacy = next((t for ty, t in rels if ty == COMMENTS and pkg.has(t)), None)
        threaded = next((t for ty, t in rels if ty == THREADED and pkg.has(t)), None)
        return legacy, threaded

    def _comment_segments(self, pkg: Package, sheets: list[dict], segs: list[Segment],
                          elements: dict[str, tuple]) -> None:
        """Commentaires de chaque feuille. ``elements[id]`` = (partie, None, nature, élément texte)."""
        for sh in sheets:
            legacy, threaded = self._comment_parts(pkg, sh["part"])
            in_thread: set[str] = set()
            if threaded:
                for k, tc in enumerate(pkg.xml(threaded).getroot().iter(f"{{{TC}}}threadedComment")):
                    ref = tc.get("ref", "")
                    in_thread.add(ref)
                    el = tc.find(f"{{{TC}}}text")
                    text = el.text if el is not None and el.text else ""
                    if not text.strip() or _ESCAPED.search(text) or len(text) > MAX_CELL:
                        continue
                    sid = f"{threaded}#{k}"
                    reply = " (réponse)" if tc.get("parentId") else ""
                    elements[sid] = (threaded, None, "thread", el)
                    segs.append(Segment(
                        id=sid, text=text, label=f"Commentaire{reply}, feuille « {sh['name']} », cellule {ref}",
                        group="commentaires", group_label="Commentaires", kind="note",
                        meta={"part": threaded, "anchor": ref, "protected": []}))
            if legacy:
                for k, cm in enumerate(pkg.xml(legacy).getroot().iter(s("comment"))):
                    ref = cm.get("ref", "")
                    el = cm.find(s("text"))
                    if el is None or ref in in_thread:
                        continue  # copie de compatibilité d'un commentaire en fil : voir ``_sync_legacy``
                    para = make_note_para(el)
                    if not any(pc.text.strip() for pc in para.pieces if not pc.protected):
                        continue
                    sid = f"{legacy}#{k}"
                    elements[sid] = (legacy, None, "note", el)
                    segs.append(Segment(
                        id=sid, text=para.text, label=f"Note, feuille « {sh['name']} », cellule {ref}",
                        group="commentaires", group_label="Commentaires", kind="note",
                        editable=any(pc.kind == "text" and not pc.protected for pc in para.pieces),
                        meta={"part": legacy, "anchor": ref, "protected": para.protected_ranges()}))

    def _sync_legacy(self, pkg: Package, threaded: str, ref: str, old: str, edits: list[Edit]) -> str | None:
        """Reporte la correction d'un commentaire en fil dans sa copie de compatibilité ; partie modifiée."""
        sheet = next((sh["part"] for sh in workbook(pkg)[1]
                      if self._comment_parts(pkg, sh["part"])[1] == threaded), None)
        legacy = self._comment_parts(pkg, sheet)[0] if sheet else None
        if not legacy:
            return None
        for cm in pkg.xml(legacy).getroot().iter(s("comment")):
            el = cm.find(s("text"))
            if cm.get("ref") != ref or el is None:
                continue
            para = make_para(el)
            if para.text.count(old) != 1:
                return None
            at = para.text.index(old)
            done = False
            for e in sorted(edits, key=lambda e: e.start, reverse=True):
                done |= apply_edit(para, e.start + at, e.end + at, e.replacement).applied
            return legacy if done else None
        return None

    @staticmethod
    def _detach(pkg: Package, shared: str, cell: etree._Element, el: etree._Element) -> etree._Element:
        """Copie la chaîne partagée en fin de table et fait pointer la cellule vers la copie."""
        root = pkg.xml(shared).getroot()
        clone = copy.deepcopy(el)
        root.append(clone)
        n = sum(1 for _ in root.iter(SSI))
        if root.get("uniqueCount") is not None:
            root.set("uniqueCount", str(n))
        cell.find(SV).text = str(n - 1)
        return clone

    def _inspect(self, pkg: Package) -> tuple[list[Warning_], list[str]]:
        warnings: list[Warning_] = []
        names = pkg.names
        not_analyzed = ["formules et leurs résultats", "noms des feuilles"]
        if any(n.startswith("_xmlsignatures/") for n in names):
            warnings.append(Warning_("signature", "Le classeur est signé numériquement : le fichier corrigé ne "
                                     "portera plus de signature valide.", "avertissement"))
        if any(n.startswith("xl/drawings/") for n in names):
            not_analyzed.append("formes, zones de texte et images")
        if any(n.startswith("xl/charts/") for n in names):
            not_analyzed.append("texte des graphiques")
        if any(n.startswith("xl/pivotCache/") for n in names):
            not_analyzed.append("tableaux croisés dynamiques (leur cache n’est pas mis à jour)")
        if any(n.startswith("xl/embeddings/") for n in names):
            not_analyzed.append("objets incorporés")
        if any(n.startswith("xl/externalLinks/") for n in names):
            warnings.append(Warning_("liaisons", "Le classeur contient des liaisons vers d’autres fichiers : elles "
                                     "sont conservées telles quelles.", "information"))
        _main, sheets, _shared = workbook(pkg)
        hidden = [sh["name"] for sh in sheets if sh["state"] != "visible"]
        if hidden:
            warnings.append(Warning_("masquees", f"Feuille(s) masquée(s) analysée(s) : {', '.join(hidden)}.",
                                     "information"))
        if any(sh["part"] and pkg.xml(sh["part"]).getroot().find(s("sheetProtection")) is not None
               for sh in sheets):
            warnings.append(Warning_("protection", "Des feuilles sont protégées : la protection est conservée "
                                     "dans le fichier corrigé.", "information"))
        return warnings, not_analyzed

    def extract(self, path: Path) -> Extraction:
        with Package(path) as pkg:
            segs, _ = self._segments(pkg)
            warnings, not_analyzed = self._inspect(pkg)
            if any(seg.meta["shared"] for seg in segs):
                warnings.append(Warning_("partage", "Certains textes figurent dans plusieurs cellules : chaque "
                                         "cellule est analysée et corrigée séparément.", "information"))
            return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta={"sheets": len(workbook(pkg)[1]), "cellules": self._values(pkg, segs)})

    def _values(self, pkg: Package, segs: list[Segment]) -> dict[str, dict[str, str]]:
        """Valeurs des cellules non analysées (nombres, dates, formules, codes), par feuille, pour la
        vue en grille : valeur enregistrée dans le fichier, sans le format d'affichage d'Excel."""
        _main, sheets, shared = workbook(pkg)
        sst = list(pkg.xml(shared).getroot().iter(SSI)) if shared else []
        done = {sg.id for sg in segs}
        out: dict[str, dict[str, str]] = {}
        budget = MAX_GRID_VALUES
        for sh in sheets:
            vals: dict[str, str] = {}
            for c in pkg.xml(sh["part"]).getroot().iter(SC):
                ref = c.get("r", "")
                if not ref or f"{sh['part']}#{ref}" in done:
                    continue
                t, v = c.get("t"), c.find(SV)
                if t == "s" and v is not None and (v.text or "").strip().isdigit() and int(v.text) < len(sst):
                    val = make_para(sst[int(v.text)]).text
                elif t == "inlineStr" and c.find(SIS) is not None:
                    val = make_para(c.find(SIS)).text
                elif t == "b" and v is not None:
                    val = "VRAI" if (v.text or "").strip() == "1" else "FAUX"
                else:
                    val = (v.text or "") if v is not None else ""
                if not val:
                    continue
                vals[ref] = val[:200]
                budget -= 1
                if budget <= 0:
                    break
            out[f"feuille-{sh['n']}"] = vals
            if budget <= 0:
                break
        return out

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        rep = ApplyReport(output_mime=self.mime)
        with Package(path) as pkg:
            segs, elements = self._segments(pkg)
            _main, _sheets, shared = workbook(pkg)
            current = {sg.id: sg for sg in segs}
            modified: dict[str, etree._ElementTree] = {}
            # Nombre de cellules qui pointent encore vers chaque chaîne partagée.
            shared_uses: dict[int, int] = {}
            for _part, _c, i, _el in elements.values():
                if i is not None:
                    shared_uses[i] = 0
            for sh in _sheets:
                for c in pkg.xml(sh["part"]).getroot().iter(SC):
                    v = c.find(SV)
                    if c.get("t") == "s" and v is not None and (v.text or "").strip().isdigit():
                        i = int(v.text.strip())
                        if i in shared_uses:
                            shared_uses[i] += 1

            def uses_left(i: int) -> int:
                return shared_uses.get(i, 0)

            fmt_warn = 0
            for sid, lst in edits.items():
                seg = current.get(sid)
                if seg is None or seg.text != segments.get(sid, {}).get("text"):
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "cellule introuvable ou modifiée"}
                                    for e in lst]
                    continue
                sheet_part, cell, idx, el = elements[sid]
                if cell is None:  # commentaire
                    self._apply_comment(pkg, seg, sheet_part, idx, el, lst, rep, modified)
                    continue
                part = shared if idx is not None else sheet_part
                detached = False
                if idx is not None and uses_left(idx) > 1:
                    el = self._detach(pkg, shared, cell, el)
                    shared_uses[idx] -= 1
                    detached = True
                para = make_para(el)
                kept, bad = plan_edits(lst, len(seg.text))
                rep.skipped += bad
                for e in kept:
                    if len(para.text) - (e.end - e.start) + len(e.replacement) > MAX_CELL:
                        rep.skipped.append({"suggestion_id": e.suggestion_id,
                                            "reason": "texte trop long pour une cellule"})
                        continue
                    res = apply_edit(para, e.start, e.end, e.replacement)
                    if not res.applied:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                        continue
                    rep.applied.append(e.suggestion_id)
                    fmt_warn += bool(res.warning)
                modified[part] = pkg.xml(part)
                if detached:
                    modified[sheet_part] = pkg.xml(sheet_part)
            if fmt_warn:
                rep.warnings.append(Warning_("mise_en_forme", f"{fmt_warn} correction(s) portent sur un passage dont "
                                             "la mise en forme varie : la mise en forme du début du passage a été "
                                             "appliquée au texte remplacé.", "avertissement"))
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    def _apply_comment(self, pkg: Package, seg: Segment, part: str, nature: str, el: etree._Element,
                       lst: list[Edit], rep: ApplyReport, modified: dict) -> None:
        if nature == "thread":
            new, applied, skipped = apply_edits_to_string(seg.text, lst)
            rep.skipped += skipped
            if not applied:
                return
            el.text = new
            rep.applied += applied
            modified[part] = pkg.xml(part)
            done = {e.suggestion_id for e in lst if e.suggestion_id in applied}
            legacy = self._sync_legacy(pkg, part, seg.meta["anchor"], seg.text,
                                       [e for e in lst if e.suggestion_id in done])
            if legacy:
                modified[legacy] = pkg.xml(legacy)
            return
        para = make_note_para(el)
        kept, bad = plan_edits(lst, len(seg.text))
        rep.skipped += bad
        for e in kept:
            res = apply_edit(para, e.start, e.end, e.replacement)
            if not res.applied:
                rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                continue
            rep.applied.append(e.suggestion_id)
        modified[part] = pkg.xml(part)

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            self._segments(pkg)
