"""Adaptateur Excel (XLSX) : texte des cellules, jamais les formules, nombres, dates ni codes.

Excel range le texte des cellules dans une table partagée (``xl/sharedStrings.xml``) : une même
chaîne peut figurer dans plusieurs cellules. Un segment correspond donc à une chaîne partagée,
localisée par sa première cellule ; la corriger corrige toutes les cellules qui l'utilisent (même
texte). Les cellules à texte en ligne (``inlineStr``) forment chacune un segment.

Ne sont jamais analysés : cellules contenant une formule (et leur résultat), nombres, dates,
booléens, sigles et identifiants, noms de feuilles. Seuls les nœuds ``t`` concernés sont réécrits.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

from lxml import etree

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_
from .docx_adapter import _rels
from .package import Package
from .runs import Para, Piece, apply_edit, fmt_key
from .text_adapters import is_textual_cell

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
OFFICE_DOC = REL + "officeDocument"
MAX_CELL = 32767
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
        "Un texte présent dans plusieurs cellules est corrigé dans toutes ces cellules.",
        "Les commentaires, formes, graphiques, noms de feuilles et en-têtes d’impression ne sont pas analysés.",
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, tuple[str, etree._Element]]]:
        _main, sheets, shared = workbook(pkg)
        sst = list(pkg.xml(shared).getroot().iter(SSI)) if shared else []
        uses: dict[int, list[tuple[dict, str]]] = {}
        order: list[tuple[str, int | tuple[dict, str, etree._Element]]] = []
        for sh in sheets:
            for c in pkg.xml(sh["part"]).getroot().iter(SC):
                if c.find(SF) is not None:
                    continue  # formule : ni la formule ni son résultat ne sont modifiés
                t = c.get("t")
                ref = c.get("r", "")
                if t == "s":
                    v = c.find(SV)
                    try:
                        idx = int((v.text or "").strip()) if v is not None else -1
                    except ValueError:
                        continue
                    if 0 <= idx < len(sst):
                        if idx not in uses:
                            order.append(("s", idx))
                        uses.setdefault(idx, []).append((sh, ref))
                elif t == "inlineStr" and c.find(SIS) is not None:
                    order.append(("i", (sh, ref, c.find(SIS))))
        segs: list[Segment] = []
        elements: dict[str, tuple[str, etree._Element]] = {}
        for kind, val in order:
            if kind == "s":
                idx = val  # type: ignore[assignment]
                el, part, sid = sst[idx], shared, f"sst#{idx}"  # type: ignore[index]
                cells = uses[idx]  # type: ignore[index]
                sh, ref = cells[0]
                others = len(cells) - 1
            else:
                sh, ref, el = val  # type: ignore[misc]
                part, sid, others = sh["part"], f"{sh['part']}#{ref}", 0
            para = make_para(el)
            text = para.text
            if not is_textual_cell(text):
                continue
            label = f"Feuille « {sh['name']} », cellule {ref}"
            if others:
                label += f" (et {others} autre{'s' if others > 1 else ''} cellule{'s' if others > 1 else ''})"
            hidden = sh["state"] != "visible"
            elements[sid] = (part, el)  # type: ignore[assignment]
            segs.append(Segment(
                id=sid, text=text, label=label, group=f"feuille-{sh['n']}",
                group_label=f"Feuille « {sh['name']} »" + (" (masquée)" if hidden else ""),
                editable=any(p.kind == "text" and not p.protected for p in para.pieces), kind="cellule",
                meta={"part": part, "cell": ref, "column": col_letters(ref), "cells": others + 1,
                      "protected": para.protected_ranges()},
            ))
        return segs, elements

    def _inspect(self, pkg: Package) -> tuple[list[Warning_], list[str]]:
        warnings: list[Warning_] = []
        names = pkg.names
        not_analyzed = ["formules et leurs résultats", "noms des feuilles"]
        if any(n.startswith("_xmlsignatures/") for n in names):
            warnings.append(Warning_("signature", "Le classeur est signé numériquement : le fichier corrigé ne "
                                     "portera plus de signature valide.", "avertissement"))
        if any(n.startswith(("xl/comments", "xl/threadedComments/")) for n in names):
            not_analyzed.append("commentaires et notes de cellules")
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
            if any(seg.meta["cells"] > 1 for seg in segs):
                warnings.append(Warning_("partage", "Certains textes figurent dans plusieurs cellules : une "
                                         "correction s’applique à toutes ces cellules.", "information"))
            return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta={"sheets": len(workbook(pkg)[1])})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        rep = ApplyReport(output_mime=self.mime)
        with Package(path) as pkg:
            segs, elements = self._segments(pkg)
            current = {sg.id: sg for sg in segs}
            modified: dict[str, etree._ElementTree] = {}
            fmt_warn = 0
            for sid, lst in edits.items():
                seg = current.get(sid)
                if seg is None or seg.text != segments.get(sid, {}).get("text"):
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "cellule introuvable ou modifiée"}
                                    for e in lst]
                    continue
                part, el = elements[sid]
                para = make_para(el)
                last = len(seg.text) + 1
                for e in sorted(lst, key=lambda e: (e.start, e.end), reverse=True):
                    if e.end > last:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": "chevauchement"})
                        continue
                    if len(para.text) - (e.end - e.start) + len(e.replacement) > MAX_CELL:
                        rep.skipped.append({"suggestion_id": e.suggestion_id,
                                            "reason": "texte trop long pour une cellule"})
                        continue
                    res = apply_edit(para, e.start, e.end, e.replacement)
                    if not res.applied:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                        continue
                    last = e.start
                    rep.applied.append(e.suggestion_id)
                    fmt_warn += bool(res.warning)
                modified[part] = pkg.xml(part)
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
