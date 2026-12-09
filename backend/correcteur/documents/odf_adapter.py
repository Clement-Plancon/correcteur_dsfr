"""Adaptateurs OpenDocument : texte (ODT), présentation (ODP), classeur (ODS).

Un paragraphe ODF (``text:p`` / ``text:h``) mêle texte direct, ``text:span``, liens, espaces codés
(``text:s``), tabulations, sauts de ligne, champs calculés et notes. Il est découpé en morceaux
(voir ``runs.py``) : texte de l'élément ou « queue » (``tail``) d'un enfant. Seuls ces nœuds texte
sont réécrits ; champs, espaces codés, notes, cadres et annotations ne sont jamais modifiés dans
le paragraphe qui les porte. Les commentaires (annotations) sont analysés comme des segments à
part ; un titre corrigé est reporté dans la table des matières quand une entrée le reprend.

ODF normalise les espaces du contenu XML : un paragraphe dont le texte brut contient des retours à
la ligne, tabulations ou espaces multiples non codés est affiché mais non modifiable.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

from lxml import etree

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_, plan_edits
from .package import Package
from .runs import Para, Piece, apply_edit
from .text_adapters import is_textual_cell

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "presentation": "urn:oasis:names:tc:opendocument:xmlns:presentation:1.0",
    "manifest": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0",
}


def q(prefix: str, tag: str) -> str:
    return f"{{{NS[prefix]}}}{tag}"


T = NS["text"]
TP, TH = q("text", "p"), q("text", "h")
STYLE_NAME = q("text", "style-name")
# Conteneurs dont le texte appartient au paragraphe.
CONTAINERS = {q("text", t) for t in ("span", "a", "meta", "ruby", "ruby-base")}
# Éléments dont le contenu n'appartient pas au texte du paragraphe (analysé ailleurs ou ignoré).
SKIP_NS = {NS["draw"], "http://www.w3.org/2000/svg", "urn:oasis:names:tc:opendocument:xmlns:dr3d:1.0"}
SKIP = {q("text", "note"), q("office", "annotation"), q("office", "annotation-end"),
        q("text", "tracked-changes"), q("text", "change"), q("text", "change-start"), q("text", "change-end")}
ANNOTATION = q("office", "annotation")
# Paragraphes jamais analysés : index générés, texte supprimé (suivi). Les commentaires (annotations)
# sont analysés comme des segments à part.
EXCLUDED_ANCESTORS = {q("text", t) for t in ("table-of-content", "alphabetical-index", "illustration-index",
                                             "table-index", "object-index", "user-index", "bibliography",
                                             "tracked-changes", "index-title")}
GENERATED_INDEXES = EXCLUDED_ANCESTORS - {q("text", "tracked-changes")}
TOC = q("text", "table-of-content")
# Numérotation éventuelle d'une entrée de table des matières (« 1.2 », « II. », « A) »).
_TOC_NUM = re.compile(r"(?:[0-9]+(?:\.[0-9]+)*\.?|[IVXLC]+\.|[A-Za-z][.)])[ \t]+")
_RAW_WS = re.compile(r"[\n\r\t]| {2}")


def build_pieces(p: etree._Element) -> list[Piece]:
    pieces: list[Piece] = []
    pos = 0

    def add(node, slot, txt, style, protected=False, kind="text"):
        nonlocal pos
        if txt:
            pieces.append(Piece(kind, node, pos, pos + len(txt), txt, protected or kind == "atom", slot, style))
            pos += len(txt)

    def walk(el: etree._Element, style: str) -> None:
        add(el, None, el.text or "", style)
        for child in el:
            tag = child.tag
            if not isinstance(tag, str) or tag in SKIP or etree.QName(tag).namespace in SKIP_NS:
                pass  # commentaire XML, note, annotation, cadre : hors du texte du paragraphe
            elif tag == q("text", "s"):
                try:
                    c = max(1, int(child.get(q("text", "c"), "1")))
                except ValueError:
                    c = 1
                add(child, None, " " * c, style, kind="atom")
            elif tag == q("text", "tab"):
                add(child, None, "\t", style, kind="atom")
            elif tag == q("text", "line-break"):
                add(child, None, "\n", style, kind="atom")
            elif tag in CONTAINERS:
                walk(child, child.get(STYLE_NAME, style))
            else:
                # Champ calculé, texte masqué, repère… : lu, jamais modifié.
                add(child, None, "".join(child.itertext()), style, protected=True, kind="atom")
            add(child, "tail", child.tail or "", style)

    walk(p, p.get(STYLE_NAME, ""))
    # Ici, un « atom » peut couvrir plusieurs caractères (champ, espaces codés).
    return pieces


def make_para(p: etree._Element) -> Para:
    return Para(p, build_pieces(p), rebuild=lambda: build_pieces(p))


def _excluded(p: etree._Element) -> bool:
    anc = p.getparent()
    while anc is not None:
        if anc.tag in EXCLUDED_ANCESTORS:
            return True
        anc = anc.getparent()
    return False


def _repeat(el: etree._Element, attr: str) -> int:
    try:
        return max(1, int(el.get(q("table", attr), "1")))
    except ValueError:
        return 1


def col_name(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def cell_position(cell: etree._Element) -> tuple[int, int, int, int]:
    """(ligne, colonne, répétitions en ligne, répétitions en colonne) d'une cellule, à partir de 1."""
    row = cell.getparent()
    col = 1
    for sib in row:
        if sib is cell:
            break
        if sib.tag in (q("table", "table-cell"), q("table", "covered-table-cell")):
            col += _repeat(sib, "number-columns-repeated")
    table = row.getparent()
    while table is not None and table.tag != q("table", "table"):
        table = table.getparent()
    r = 1
    if table is not None:
        for tr in table.iter(q("table", "table-row")):
            if tr is row:
                break
            # Lignes d'un tableau imbriqué ignorées.
            t = tr.getparent()
            while t is not None and t.tag != q("table", "table"):
                t = t.getparent()
            if t is table:
                r += _repeat(tr, "number-rows-repeated")
    return r, col, _repeat(row, "number-rows-repeated"), _repeat(cell, "number-columns-repeated")


def _ancestor(el: etree._Element, tags: set[str]) -> etree._Element | None:
    anc = el.getparent()
    while anc is not None:
        if anc.tag in tags:
            return anc
        anc = anc.getparent()
    return None


class OdfAdapter(Adapter):
    """Base commune ; les sous-classes fournissent l'étiquetage des paragraphes."""

    reinjection = True
    parts: tuple[str, ...] = ("content.xml", "styles.xml")

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    # -- à spécialiser -------------------------------------------------------------------------
    def locate(self, part: str, p: etree._Element, ctx: dict) -> dict | None:
        """Renvoie {label, group, group_label, kind, page?, extra?} ou None pour ignorer le paragraphe."""
        raise NotImplementedError

    def accept_text(self, text: str, loc: dict) -> bool:
        return bool(text.strip())

    def prepare(self, part: str, root: etree._Element) -> None:
        """Normalisation préalable de l'arbre (déterministe : appliquée à l'extraction et à la réinjection)."""

    def start(self, part: str, root: etree._Element, ctx: dict) -> None:
        """Préparation du contexte d'étiquetage avant le parcours des paragraphes d'une partie."""

    def locate_comment(self, part: str, ann: etree._Element, ctx: dict) -> dict | None:
        """Étiquette d'un paragraphe de commentaire (annotation) ; numérotation par commentaire."""
        seen = ctx.setdefault("comments", {})
        if ann not in seen:
            seen[ann] = len(seen) + 1
        where = self.comment_anchor(ann, ctx)
        return {"label": f"Commentaire {seen[ann]}" + (f" ({where})" if where else ""), "group": "commentaires",
                "group_label": "Commentaires", "kind": "note"}

    def comment_anchor(self, ann: etree._Element, ctx: dict) -> str:
        return ""

    # -- commun --------------------------------------------------------------------------------
    def _check(self, pkg: Package) -> None:
        if pkg.has("META-INF/manifest.xml") and b"encryption-data" in pkg.read("META-INF/manifest.xml"):
            raise DocumentError("Les documents chiffrés ou protégés par mot de passe ne sont pas pris en charge.")
        if not pkg.has("content.xml"):
            raise DocumentError("Document OpenDocument incomplet (contenu absent).")

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, tuple[str, etree._Element]]]:
        self._check(pkg)
        segs: list[Segment] = []
        elements: dict[str, tuple[str, etree._Element]] = {}
        ctx: dict = {}
        for part in self.parts:
            if not pkg.has(part):
                continue
            root = pkg.xml(part).getroot()
            self.prepare(part, root)
            self.start(part, root, ctx)
            for idx, p in enumerate(el for el in root.iter(TP, TH)):
                if _excluded(p):
                    continue
                ann = _ancestor(p, {ANNOTATION})
                loc = self.locate_comment(part, ann, ctx) if ann is not None else self.locate(part, p, ctx)
                if loc is None:
                    continue
                para = make_para(p)
                text = para.text
                # Paragraphe sans texte modifiable (champ seul, par exemple) : rien à analyser.
                if not self.accept_text(text, loc) or \
                        not any(pc.kind == "text" and pc.text.strip() for pc in para.pieces):
                    continue
                raw_ws = any(pc.kind == "text" and _RAW_WS.search(pc.text) for pc in para.pieces) or \
                    (para.pieces and para.pieces[0].kind == "text" and para.pieces[0].text[:1] == " ")
                sid = f"{part}#{idx}"
                elements[sid] = (part, p)
                segs.append(Segment(
                    id=sid, text=text, label=loc["label"], group=loc["group"], group_label=loc["group_label"],
                    editable=not raw_ws and any(pc.kind == "text" and not pc.protected for pc in para.pieces),
                    kind=loc.get("kind", "paragraphe"), page=loc.get("page"),
                    meta={"part": part, "index": idx, "protected": para.protected_ranges(), "raw_ws": bool(raw_ws),
                          **loc.get("extra", {})},
                ))
        return segs, elements

    def _common_inspect(self, pkg: Package, segs: list[Segment]) -> tuple[list[Warning_], list[str]]:
        warnings: list[Warning_] = []
        not_analyzed: list[str] = []
        names = pkg.names
        if any("signature" in n.lower() for n in names if n.startswith("META-INF/")):
            warnings.append(Warning_("signature", "Le document est signé numériquement : le fichier corrigé ne "
                                     "portera plus de signature valide.", "avertissement"))
        if any(n.startswith("Object ") for n in names):
            not_analyzed.append("objets incorporés (graphiques, formules…)")
        if any(n.startswith("Pictures/") for n in names):
            not_analyzed.append("texte éventuellement présent dans les images (aucune reconnaissance de caractères)")
        content = pkg.xml("content.xml").getroot()
        if content.find(f".//{q('text', 'tracked-changes')}") is not None:
            warnings.append(Warning_("revisions", "Le document contient des modifications suivies : le texte "
                                     "supprimé n’est pas analysé et les corrections ne sont pas enregistrées comme "
                                     "modifications suivies.", "information"))
        n_ws = sum(1 for s in segs if s.meta.get("raw_ws"))
        if n_ws:
            warnings.append(Warning_("espaces", f"{n_ws} paragraphe(s) contiennent des espaces non normalisés dans "
                                     "le fichier : ils sont analysés mais ne peuvent pas être corrigés.",
                                     "information"))
        return warnings, not_analyzed

    def _inspect(self, pkg: Package, segs: list[Segment]) -> tuple[list[Warning_], list[str]]:
        return self._common_inspect(pkg, segs)

    def extract(self, path: Path) -> Extraction:
        with Package(path) as pkg:
            segs, _ = self._segments(pkg)
            warnings, not_analyzed = self._inspect(pkg, segs)
            return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta=self.extra_meta(pkg, segs))

    def extra_meta(self, pkg: Package, segs: list[Segment]) -> dict:
        return {}

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        rep = ApplyReport(output_mime=self.mime)
        with Package(path) as pkg:
            segs, elements = self._segments(pkg)
            current = {s.id: s for s in segs}
            modified: dict[str, etree._ElementTree] = {}
            fmt_warn = 0
            titles: dict[str, list[Edit]] = {}
            for sid, lst in edits.items():
                seg = current.get(sid)
                if seg is None or seg.text != segments.get(sid, {}).get("text"):
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable ou modifié"}
                                    for e in lst]
                    continue
                if not seg.editable:
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe non modifiable"}
                                    for e in lst]
                    continue
                part, el = elements[sid]
                para = make_para(el)
                kept, bad = plan_edits(lst, len(seg.text))
                rep.skipped += bad
                for e in kept:
                    if _RAW_WS.search(e.replacement) or (e.start == 0 and e.replacement[:1] == " "):
                        # Ces espaces seraient normalisés à l'affichage : ils exigent un codage text:s.
                        rep.skipped.append({"suggestion_id": e.suggestion_id,
                                            "reason": "espacement non représentable sans codage spécial"})
                        continue
                    res = apply_edit(para, e.start, e.end, e.replacement, preserve_space=False)
                    if not res.applied:
                        rep.skipped.append({"suggestion_id": e.suggestion_id, "reason": res.reason})
                        continue
                    rep.applied.append(e.suggestion_id)
                    fmt_warn += bool(res.warning)
                    if seg.kind == "titre":
                        titles.setdefault(seg.text, []).append(e)
                modified[part] = pkg.xml(part)
            synced = self.sync_indexes(pkg, titles, modified)
            if synced:
                rep.warnings.append(Warning_("table-matieres", f"{synced} entrée(s) de la table des matières ont "
                                             "reçu la correction du titre correspondant.", "information"))
            if fmt_warn:
                rep.warnings.append(Warning_("mise_en_forme", f"{fmt_warn} correction(s) portent sur un passage dont "
                                             "la mise en forme varie : la mise en forme du début du passage a été "
                                             "appliquée au texte remplacé.", "avertissement"))
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    def sync_indexes(self, pkg: Package, titles: dict[str, list[Edit]], modified: dict) -> int:
        """Reporte les titres corrigés dans les tables des matières (texte généré) ; nombre d'entrées."""
        if not titles or not pkg.has("content.xml"):
            return 0
        tree = pkg.xml("content.xml")
        n = 0
        for toc in tree.getroot().iter(TOC):
            for p in toc.iter(TP, TH):
                if _ancestor(p, {q("text", "index-title")}) is not None:
                    continue
                para = make_para(p)
                text = para.text
                m = _TOC_NUM.match(text)
                for skip in ([0, m.end()] if m else [0]):
                    rest = text[skip:]
                    old = next((t for t in titles if rest == t or rest.startswith(t + "\t")), None)
                    if old is None:
                        continue
                    done = 0
                    for e in sorted(titles[old], key=lambda e: e.start, reverse=True):
                        res = apply_edit(para, e.start + skip, e.end + skip, e.replacement, preserve_space=False)
                        done += bool(res.applied)
                    if done:
                        n += 1
                        modified["content.xml"] = tree
                    break
        return n

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            self._segments(pkg)


class OdtAdapter(OdfAdapter):
    format_id = "odt"
    label = "OpenDocument texte (ODT)"
    extensions = (".odt",)
    mime = "application/vnd.oasis.opendocument.text"
    limitations = (
        ("Les champs (numéros de page, dates, renvois) et les index générés ne sont pas modifiés, sauf report "
        "d’un titre corrigé dans l’entrée de table des matières qui le reprend."),
        "Les espaces multiples codés et les tabulations ne sont jamais modifiés.",
        "Les objets incorporés et le texte des images ne sont pas analysés.",
        "Une correction à cheval sur deux mises en forme prend celle du début du passage (signalé).",
    )

    def locate(self, part: str, p: etree._Element, ctx: dict) -> dict | None:
        if part == "styles.xml":
            hf = _ancestor(p, {q("style", t) for t in ("header", "header-left", "header-first",
                                                     "footer", "footer-left", "footer-first")})
            if hf is None:
                return None
            name = "En-tête" if "header" in etree.QName(hf).localname else "Pied de page"
            return {"label": name, "group": "entetes", "group_label": "En-têtes et pieds de page"}
        note = _ancestor(p, {q("text", "note")})
        if note is not None:
            cls = note.get(q("text", "note-class"), "footnote")
            name = "Note de fin" if cls == "endnote" else "Note de bas de page"
            return {"label": name, "group": "notes", "group_label": "Notes", "kind": "note"}
        cell = _ancestor(p, {q("table", "table-cell")})
        if cell is not None:
            table = _ancestor(cell, {q("table", "table")})
            r, c, _, _ = cell_position(cell)
            tname = table.get(q("table", "name"), "") if table is not None else ""
            return {"label": f"Tableau « {tname} », ligne {r}, cellule {c}", "group": "corps",
                    "group_label": "Corps du document"}
        if _ancestor(p, {q("draw", "text-box")}) is not None:
            return {"label": "Zone de texte", "group": "corps", "group_label": "Corps du document"}
        ctx["para"] = ctx.get("para", 0) + 1
        if p.tag == TH:
            lvl = p.get(q("text", "outline-level"), "1")
            return {"label": f"Titre de niveau {lvl}", "group": "corps", "group_label": "Corps du document",
                    "kind": "titre"}
        return {"label": f"Paragraphe {ctx['para']}", "group": "corps", "group_label": "Corps du document"}

    def _inspect(self, pkg: Package, segs: list[Segment]) -> tuple[list[Warning_], list[str]]:
        warnings, not_analyzed = self._common_inspect(pkg, segs)
        root = pkg.xml("content.xml").getroot()
        if any(root.find(f".//{a}") is not None for a in GENERATED_INDEXES):
            not_analyzed.append("tables des matières et index (texte généré)")
        return warnings, not_analyzed


class OdpAdapter(OdfAdapter):
    format_id = "odp"
    label = "OpenDocument présentation (ODP)"
    extensions = (".odp",)
    mime = "application/vnd.oasis.opendocument.presentation"
    parts = ("content.xml",)
    limitations = (
        "Le texte des pages maîtresses (modèles) n’est pas analysé.",
        "Les champs (numéro de diapositive, date) ne sont pas modifiés.",
        "Une correction peut allonger un texte : le débordement éventuel d’une zone n’est pas vérifié.",
    )

    def comment_anchor(self, ann: etree._Element, ctx: dict) -> str:
        page = _ancestor(ann, {q("draw", "page")})
        if page is None or page.getparent() is None:
            return ""
        n = 1 + sum(1 for sib in page.itersiblings(preceding=True) if sib.tag == q("draw", "page"))
        return f"diapositive {n}"

    def locate(self, part: str, p: etree._Element, ctx: dict) -> dict | None:
        page = _ancestor(p, {q("draw", "page")})
        if page is None:
            return None
        pages = ctx.setdefault("pages", {})
        if page not in pages:
            pages[page] = len(pages) + 1
        n = pages[page]
        group = {"group": f"diapo-{n}", "group_label": f"Diapositive {n}", "page": n}
        frame = _ancestor(p, {q("draw", "frame"), q("draw", "custom-shape")})
        cls = frame.get(q("presentation", "class"), "") if frame is not None else ""
        if cls in ("page-number", "date-time", "footer", "header"):
            return None
        if _ancestor(p, {q("presentation", "notes")}) is not None:
            return {**group, "label": f"Notes de l’orateur, diapositive {n}", "kind": "note"}
        if _ancestor(p, {q("table", "table-cell")}) is not None:
            return {**group, "label": f"Diapositive {n}, tableau"}
        kind = "titre" if cls == "title" else "paragraphe"
        name = (frame.get(q("draw", "name"), "") if frame is not None else "") or \
            ("Titre" if cls == "title" else "zone de texte")
        return {**group, "label": f"Diapositive {n}, {name}", "kind": kind}


class OdsAdapter(OdfAdapter):
    format_id = "ods"
    label = "OpenDocument classeur (ODS)"
    extensions = (".ods",)
    mime = "application/vnd.oasis.opendocument.spreadsheet"
    parts = ("content.xml",)
    limitations = (
        "Seules les cellules de texte sont analysées : formules, nombres, dates, sigles et codes ne le sont pas.",
        "Une cellule répétée sur plus de 1 000 cellules contiguës est analysée mais non corrigée (signalé).",
        "Les commentaires, formes, graphiques et noms de feuilles ne sont pas analysés.",
    )

    # Au-delà, une cellule répétée n'est pas dépliée : elle reste analysée mais non modifiable.
    MAX_UNFOLD = 1000
    MAX_GRID_VALUES = 100_000

    @staticmethod
    def _tables(root: etree._Element) -> list[etree._Element]:
        body = root.find(q("office", "body"))
        return list(body.iter(q("table", "table"))) if body is not None else []

    def start(self, part: str, root: etree._Element, ctx: dict) -> None:
        # Feuilles numérotées dans l'ordre du classeur (vue en grille), y compris sans texte.
        if part == "content.xml":
            ctx["sheets"] = {}
            for t in self._tables(root):
                ctx["sheets"].setdefault(t.get(q("table", "name"), ""), len(ctx["sheets"]) + 1)

    def extra_meta(self, pkg: Package, segs: list[Segment]) -> dict:
        """Valeurs affichées des cellules non analysées (nombres, dates, formules), par feuille."""
        root = pkg.xml("content.xml").getroot()
        done = {(s.group, s.meta.get("cell")) for s in segs}
        out: dict[str, dict[str, str]] = {}
        budget = self.MAX_GRID_VALUES
        names: dict[str, int] = {}
        cell_tags = (q("table", "table-cell"), q("table", "covered-table-cell"))
        for table in self._tables(root):
            n = names.setdefault(table.get(q("table", "name"), ""), len(names) + 1)
            group, vals, r = f"feuille-{n}", {}, 0
            for row in table.iter(q("table", "table-row")):
                rr = _repeat(row, "number-rows-repeated")
                c = 0
                for cell in row:
                    if cell.tag not in cell_tags:
                        continue
                    rc = _repeat(cell, "number-columns-repeated")
                    text = "\n".join("".join(p.itertext()) for p in cell.iter(TP, TH)).strip() or \
                        cell.get(q("office", "value"), "")
                    if text and rr * rc <= 50:
                        for dr in range(rr):
                            for dc in range(rc):
                                ref = f"{col_name(c + dc + 1)}{r + dr + 1}"
                                if (group, ref) not in done and budget > 0:
                                    vals[ref] = text[:200]
                                    budget -= 1
                    c += rc
                r += rr
            out[group] = vals
        return {"cellules": out}

    @staticmethod
    def _has_text(cell: etree._Element) -> bool:
        return cell.get(q("office", "value-type"), "string") == "string" and \
            cell.get(q("table", "formula")) is None and \
            any("".join(p.itertext()).strip() for p in cell.iter(TP, TH))

    def prepare(self, part: str, root: etree._Element) -> None:
        """Déplie les cellules et lignes répétées qui portent du texte.

        ODS code une suite de cellules identiques par un seul élément (``number-columns-repeated``,
        ``number-rows-repeated``) : corriger cet élément corrigerait toutes les cellules qu'il
        représente. Chaque cellule de texte répétée devient donc un élément distinct ; le contenu
        affiché est inchangé et chaque cellule est analysée et corrigée séparément.
        """
        if part != "content.xml":
            return
        cols, rows = q("table", "number-columns-repeated"), q("table", "number-rows-repeated")
        cell_tag = q("table", "table-cell")
        budget = self.MAX_UNFOLD
        for row in list(root.iter(q("table", "table-row"))):
            m = _repeat(row, "number-rows-repeated")
            if m > 1 and any(self._has_text(c) for c in row.iter(cell_tag)):
                width = sum(_repeat(c, "number-columns-repeated") for c in row)
                if (m - 1) * width > budget:
                    continue
                budget -= (m - 1) * width
                del row.attrib[rows]
                parent, at = row.getparent(), row.getparent().index(row)
                for k in range(1, m):
                    parent.insert(at + k, copy.deepcopy(row))
        for cell in list(root.iter(cell_tag)):
            n = _repeat(cell, "number-columns-repeated")
            if n > 1 and self._has_text(cell) and _repeat(cell.getparent(), "number-rows-repeated") == 1:
                if n - 1 > budget:
                    continue
                budget -= n - 1
                del cell.attrib[cols]
                parent, at = cell.getparent(), cell.getparent().index(cell)
                for k in range(1, n):
                    parent.insert(at + k, copy.deepcopy(cell))

    def locate(self, part: str, p: etree._Element, ctx: dict) -> dict | None:
        cell = _ancestor(p, {q("table", "table-cell"), q("table", "covered-table-cell")})
        if cell is None or cell.tag != q("table", "table-cell"):
            return None
        if cell.get(q("table", "formula")) is not None:
            return None
        if cell.get(q("office", "value-type"), "string") != "string":
            return None
        table = _ancestor(cell, {q("table", "table")})
        sheet = table.get(q("table", "name"), "") if table is not None else ""
        sheets = ctx.setdefault("sheets", {})
        if sheet not in sheets:
            sheets[sheet] = len(sheets) + 1
        r, c, rr, rc = cell_position(cell)
        label = f"Feuille « {sheet} », cellule {col_name(c)}{r}"
        if rr * rc > 1:
            label += f" (répétée sur {rr * rc} cellules, non modifiable)"
        return {"label": label, "group": f"feuille-{sheets[sheet]}", "group_label": f"Feuille « {sheet} »",
                "kind": "cellule", "extra": {"cell": f"{col_name(c)}{r}", "cells": rr * rc}}

    def accept_text(self, text: str, loc: dict) -> bool:
        return is_textual_cell(text) or loc.get("group") == "commentaires"

    def comment_anchor(self, ann: etree._Element, ctx: dict) -> str:
        cell = _ancestor(ann, {q("table", "table-cell"), q("table", "covered-table-cell")})
        if cell is None:
            return ""
        table = _ancestor(cell, {q("table", "table")})
        sheet = table.get(q("table", "name"), "") if table is not None else ""
        r, c, _, _ = cell_position(cell)
        return f"feuille « {sheet} », cellule {col_name(c)}{r}"

    def _inspect(self, pkg: Package, segs: list[Segment]) -> tuple[list[Warning_], list[str]]:
        warnings, not_analyzed = self._common_inspect(pkg, segs)
        not_analyzed = ["formules et leurs résultats", "noms des feuilles", *not_analyzed]
        if any(s.meta.get("cells", 1) > 1 for s in segs):
            warnings.append(Warning_("partage", "Certaines cellules sont répétées sur un très grand nombre de "
                                     "cellules : elles sont analysées mais ne peuvent pas être corrigées.",
                                     "information"))
        return warnings, not_analyzed

    def _segments(self, pkg: Package) -> tuple[list[Segment], dict[str, tuple[str, etree._Element]]]:
        segs, elements = super()._segments(pkg)
        for sg in segs:
            if sg.meta.get("cells", 1) > 1:  # répétition non dépliée : corriger toucherait plusieurs cellules
                sg.editable = False
        return segs, elements
