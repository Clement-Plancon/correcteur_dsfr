"""Adaptateur PDF : analyse du texte natif et copie annotée.

Un PDF ne contient pas de texte « éditable » : les glyphes sont positionnés un à un
et réécrire un mot imposerait de recomposer la page (polices sous-ensembles,
justification, crénage). Le correcteur ne modifie donc **jamais** le texte d'un PDF.
Il produit une **copie annotée** : les corrections retenues y sont surlignées et
commentées (annotations standard « Highlight » lisibles par tous les lecteurs PDF),
le contenu des pages restant inchangé.

Extraction (pdfium) : le texte de chaque page est découpé en lignes, puis regroupé
en paragraphes d'après la géométrie (interligne, taille de police, puces, lignes
courtes terminées par une ponctuation forte). Les en-têtes et pieds de page répétés
et les numéros de page sont écartés. Chaque caractère analysé reste relié à son
indice pdfium, ce qui permet de retrouver ses coordonnées pour l'annotation (la
même extraction, déterministe, est refaite au moment de l'export).
"""

from __future__ import annotations

import itertools
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_

MAX_PAGES = 2000
MAX_CHARS = 5_000_000
PAGE_SHIFT = 24  # indice global d'un caractère = (page << 24) | indice pdfium dans la page
# Césures typographiques : trait d'union conditionnel, marque pdfium, « hyphen » Unicode (césure automatique
# des navigateurs et de nombreux logiciels de mise en page).
SOFT_HYPHENS = {"\u00ad", "\x02", "\u2010"}
LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
             "\ufb05": "st", "\ufb06": "st"}
BULLET = re.compile(r"^(?:[•▪◦‣●○■□➢➤►–—*-]\s|\(?\d{1,3}[.)°]\s|\(?[a-zA-Z][.)]\s|[IVXLC]{1,5}[.)]\s)")
PAGE_NUMBER = re.compile(r"^\W*(?:page\s*)?\d{1,4}(?:\s*(?:/|sur)\s*\d{1,4})?\W*$", re.IGNORECASE)
STRONG_END = tuple(".!?:…»\"”")
ANNOT_AUTHOR = "Correcteur"


@dataclass
class Line:
    chars: list[tuple[str, int]]  # (caractère, indice pdfium ; -1 pour un caractère ajouté)
    left: float
    right: float
    bottom: float
    top: float
    size: float

    @property
    def text(self) -> str:
        return "".join(c for c, _ in self.chars)


@dataclass
class Para:
    page: int
    chars: list[tuple[str, int]] = field(default_factory=list)
    size: float = 0.0
    left: float = 0.0
    bullet: bool = False

    @property
    def text(self) -> str:
        return "".join(c for c, _ in self.chars)


@dataclass
class Layout:
    paras: list[Para]
    pages: int
    empty_pages: list[int]
    unmapped: int
    total_chars: int
    furniture: int  # lignes d'en-tête ou de pied de page écartées
    body_size: float


def _open(path: Path):
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise DocumentError("Les PDF protégés par mot de passe ne sont pas pris en charge.") from exc
        raise DocumentError("PDF endommagé ou illisible.") from exc


def _page_lines(page, base: int = 0) -> list[Line]:
    """Lignes de texte d'une page ; indices des caractères décalés de ``base`` (page codée dans l'indice)."""
    from pypdfium2 import raw

    tp = page.get_textpage()
    try:
        n = tp.count_chars()
        lines: list[Line] = []
        cur: list[tuple[str, int, tuple | None, float]] = []

        def flush() -> None:
            boxes = [b for _, _, b, _ in cur if b is not None]
            text_chars = [(c, i) for c, i, _, _ in cur]
            if boxes and "".join(c for c, _ in text_chars).strip():
                sizes = [s for _, _, b, s in cur if b is not None and s > 0]
                lines.append(Line(
                    chars=text_chars,
                    left=min(b[0] for b in boxes), bottom=min(b[1] for b in boxes),
                    right=max(b[2] for b in boxes), top=max(b[3] for b in boxes),
                    size=statistics.median(sizes) if sizes else max(b[3] for b in boxes) - min(b[1] for b in boxes),
                ))
            cur.clear()

        i = 0
        while i < n:
            cp = raw.FPDFText_GetUnicode(tp.raw, i)
            idx = i
            if 0xD800 <= cp < 0xDC00 and i + 1 < n:  # paire de substitution UTF-16
                lo = raw.FPDFText_GetUnicode(tp.raw, i + 1)
                if 0xDC00 <= lo < 0xE000:
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00)
                    i += 1
            i += 1
            ch = chr(cp) if 0 < cp < 0x110000 and not 0xD800 <= cp < 0xE000 else "\ufffd"
            if ch in "\r\n":
                flush()
                continue
            box = None
            if not ch.isspace():
                left, bottom, right, top = tp.get_charbox(idx, loose=True)
                if right > left and top > bottom:
                    box = (left, bottom, right, top)
            size = raw.FPDFText_GetFontSize(tp.raw, idx)
            for c in LIGATURES.get(ch, ch):
                cur.append((c, base + idx, box, size))
        flush()
        return lines
    finally:
        tp.close()


def _norm_key(text: str) -> str:
    return re.sub(r"\d+", "#", " ".join(text.split())).lower()


def _furniture(pages: list[tuple[float, list[Line]]]) -> set[tuple[int, int]]:
    """Lignes d'en-tête et de pied de page (répétées au même endroit d'une page à l'autre) et numéros de page."""
    drop: set[tuple[int, int]] = set()
    candidates: list[tuple[int, int, str, float]] = []
    for p, (height, lines) in enumerate(pages):
        order = sorted(range(len(lines)), key=lambda k: -lines[k].top)
        outer = set(order[:2]) | set(order[-2:])
        for k in outer:
            ln = lines[k]
            if not (ln.bottom > height * 0.85 or ln.top < height * 0.15):
                continue
            if PAGE_NUMBER.match(ln.text.strip()):
                drop.add((p, k))
            else:
                candidates.append((p, k, _norm_key(ln.text), ln.top))
    if len(pages) >= 2:
        groups: dict[str, list[tuple[int, int, float]]] = {}
        for p, k, key, top in candidates:
            groups.setdefault(key, []).append((p, k, top))
        threshold = max(2, int(len(pages) * 0.4 + 0.5))
        for items in groups.values():
            tops = [t for _, _, t in items]
            if len({p for p, _, _ in items}) >= threshold and max(tops) - min(tops) < 3:
                drop.update((p, k) for p, k, _ in items)
    return drop


def _breaks(prev: Line, ln: Line, right_edge: float, gap_ref: float, para: Para) -> bool:
    size = max(prev.size, ln.size, 1.0)
    if abs(prev.size - ln.size) > 0.15 * size:
        return True
    if ln.top > prev.top + 0.3 * size:  # remontée : nouvelle colonne ou bloc positionné
        return True
    if prev.bottom - ln.top > gap_ref + 0.25 * size:  # interligne plus grand que la normale de la page
        return True
    if BULLET.match(ln.text.lstrip()):
        return True
    if para.bullet and ln.left < para.left - 0.5 * size:  # fin d'un élément de liste (retrait annulé)
        return True
    tail = prev.text.rstrip()
    short = right_edge - prev.right
    if tail.endswith(STRONG_END) and short > 3 * size:
        return True
    # Ligne nettement plus courte que la colonne sans ponctuation finale (élément de liste, intertitre)
    first = ln.text.lstrip()[:1]
    if short > 0.4 * (right_edge - prev.left) and first.isupper() and not tail.endswith((",", ";", "-")):
        return True
    return ln.left > prev.right  # ligne placée à droite de la précédente : autre bloc


def _join(para: Para, chars: list[tuple[str, int]]) -> None:
    """Ajoute une ligne au paragraphe : espace de liaison, ou recollage d'une césure."""
    if para.chars:
        while para.chars and para.chars[-1][0] == " ":
            para.chars.pop()
        last = para.chars[-1][0] if para.chars else ""
        first = next((c for c, _ in chars if not c.isspace()), "")
        if last in SOFT_HYPHENS and first.islower():
            para.chars.pop()  # césure typographique : le tiret disparaît
        elif last == "-" and len(para.chars) > 1 and para.chars[-2][0].isalpha() and first.islower():
            pass  # trait d'union en fin de ligne : conservé, mots recollés
        else:
            para.chars.append((" ", -1))
        while chars and chars[0][0].isspace():
            chars = chars[1:]
    para.chars.extend(chars)


def layout(doc) -> Layout:
    n = len(doc)
    if n > MAX_PAGES:
        raise DocumentError(f"Le PDF dépasse la limite de {MAX_PAGES} pages.")
    pages: list[tuple[float, list[Line]]] = []
    total = 0
    for p in range(n):
        page = doc[p]
        try:
            lines = _page_lines(page, p << PAGE_SHIFT)
            pages.append((page.get_height(), lines))
        finally:
            page.close()
        total += sum(len(ln.chars) for ln in lines)
        if total > MAX_CHARS:
            raise DocumentError("Le PDF contient trop de texte pour être analysé en une fois.")
    drop = _furniture(pages)
    sizes = Counter(round(ln.size) for _, lines in pages for ln in lines for _ in ln.chars)
    body = float(sizes.most_common(1)[0][0]) if sizes else 0.0
    paras: list[Para] = []
    first_of: dict[int, Para] = {}
    last_of: dict[int, Para] = {}
    empty, unmapped = [], 0
    for p, (_, lines) in enumerate(pages):
        kept = [ln for k, ln in enumerate(lines) if (p, k) not in drop]
        if not lines:
            empty.append(p + 1)
        right_edge = max((ln.right for ln in kept), default=0.0)
        gaps = [a.bottom - b.top for a, b in itertools.pairwise(kept) if a.bottom - b.top > -0.5 * a.size]
        gap_ref = max(0.0, statistics.median(gaps)) if gaps else 0.0
        cur: Para | None = None
        prev: Line | None = None
        for ln in kept:
            unmapped += sum(1 for c, _ in ln.chars if c == "\ufffd" or 0xE000 <= ord(c) < 0xF900)
            if cur is None or prev is None or _breaks(prev, ln, right_edge, gap_ref, cur):
                cur = Para(page=p + 1, size=ln.size, left=ln.left, bullet=bool(BULLET.match(ln.text.lstrip())))
                paras.append(cur)
                first_of.setdefault(p + 1, cur)
                last_of[p + 1] = cur
            _join(cur, ln.chars)
            prev = ln
    # Paragraphe coupé par un saut de page : recollé (et rattaché à sa première page).
    merged: list[Para] = []
    for para in paras:
        if merged and para.page == merged[-1].page + 1 and para is first_of.get(para.page) \
                and merged[-1] is last_of.get(merged[-1].page):
            prev = merged[-1]
            tail = prev.text.rstrip()
            head = para.text.lstrip()[:1]
            if head.islower() and not tail.endswith(STRONG_END) and abs(prev.size - para.size) < 0.15 * prev.size:
                _join(prev, para.chars)
                continue
        merged.append(para)
    paras = merged
    # Espaces multiples réduits (caractères ajoutés seulement : les indices pdfium sont conservés).
    for para in paras:
        out: list[tuple[str, int]] = []
        for c, i in para.chars:
            c = " " if c == "\t" else c
            if c == " " and out and out[-1][0] == " ":
                continue
            out.append((c, i))
        while out and out[-1][0].isspace():
            out.pop()
        para.chars = out
    paras = [p for p in paras if p.text.strip()]
    return Layout(paras=paras, pages=n, empty_pages=empty, unmapped=unmapped, total_chars=total,
                  furniture=len(drop), body_size=body)


def _ids(paras: list[Para]) -> list[tuple[str, int]]:
    counts: Counter[int] = Counter()
    out = []
    for para in paras:
        counts[para.page] += 1
        out.append((f"p{para.page}-{counts[para.page]}", counts[para.page]))
    return out


def _signed_or_protected(path: Path) -> tuple[bool, bool, bool]:
    """(signé, chiffré, formulaire) d'après la structure du fichier."""
    import pikepdf

    try:
        with pikepdf.open(path) as pdf:
            encrypted = pdf.is_encrypted
            acro = pdf.Root.get("/AcroForm")
            form = acro is not None and len(acro.get("/Fields", [])) > 0
            signed = bool(acro is not None and int(acro.get("/SigFlags", 0)) & 1)
            return signed, encrypted, form
    except pikepdf.PasswordError as exc:
        raise DocumentError("Les PDF protégés par mot de passe ne sont pas pris en charge.") from exc
    except pikepdf.PdfError as exc:
        raise DocumentError("PDF endommagé ou illisible.") from exc


class PdfAdapter(Adapter):
    format_id = "pdf"
    label = "PDF (texte natif)"
    extensions = (".pdf",)
    mime = "application/pdf"
    reinjection = True
    annotations = True  # la « copie corrigée » est une copie annotée, le texte n'est pas modifié
    limitations = (
        "Le texte du PDF n’est jamais modifié : la copie produite surligne et commente les corrections retenues.",
        "Pages numérisées (images) non analysées : la reconnaissance de caractères n’est pas disponible.",
        "Paragraphes reconstitués d’après la mise en page : tableaux et colonnes peuvent être découpés.",
        "Les en-têtes et pieds de page répétés, les formulaires et les annotations existantes ne sont pas analysés.",
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return head.startswith(b"%PDF-")

    def describe(self) -> dict:
        d = super().describe()
        d["annotations"] = True
        return d

    def extract(self, path: Path) -> Extraction:
        signed, encrypted, form = _signed_or_protected(path)
        doc = _open(path)
        try:
            lay = layout(doc)
        finally:
            doc.close()
        warnings: list[Warning_] = []
        segs = []
        for para, (sid, k) in zip(lay.paras, _ids(lay.paras), strict=True):
            title = lay.body_size and para.size > lay.body_size * 1.2 and len(para.text) < 200
            segs.append(Segment(
                id=sid, text=para.text, label=f"Page {para.page}, paragraphe {k}",
                group=f"page-{para.page}", group_label=f"Page {para.page}", page=para.page,
                kind="titre" if title else "paragraphe",
            ))
        if not segs:
            warnings.append(Warning_("pdf-sans-texte", "Aucun texte n’a été trouvé : le PDF semble numérisé "
                                     "(pages en images). La reconnaissance de caractères n’est pas disponible.",
                                     "bloquant"))
        elif lay.empty_pages:
            pages = ", ".join(map(str, lay.empty_pages[:20])) + ("…" if len(lay.empty_pages) > 20 else "")
            warnings.append(Warning_("pdf-pages-images", f"{len(lay.empty_pages)} page(s) sans texte (images ou "
                                     f"pages blanches) non analysée(s) : {pages}."))
        if lay.total_chars and lay.unmapped / lay.total_chars > 0.02:
            warnings.append(Warning_("pdf-encodage", "Une partie du texte utilise des polices sans table de "
                                     "correspondance Unicode : certains caractères sont illisibles et peuvent "
                                     "produire de fausses alertes."))
        warnings.append(Warning_("pdf-annotation", "Le texte d’un PDF n’est pas modifiable : la copie produite "
                                 "surligne et commente les corrections retenues, à reporter dans le document "
                                 "source.", "information"))
        if signed:
            warnings.append(Warning_("signature", "Ce PDF est signé : la copie annotée ne conservera pas une "
                                     "signature valide (l’original n’est pas modifié)."))
        if encrypted:
            warnings.append(Warning_("pdf-protege", "Ce PDF comporte des restrictions d’utilisation : la copie "
                                     "annotée n’est pas produite. Le texte corrigé et le rapport restent "
                                     "disponibles."))
        not_analyzed = ["Texte des images (pas de reconnaissance de caractères)", "Annotations et commentaires existants"]
        if lay.furniture:
            not_analyzed.append("En-têtes, pieds de page répétés et numéros de page")
        if form:
            not_analyzed.append("Champs de formulaire")
        meta = {"pages": lay.pages, "chiffre": encrypted, "signe": signed}
        return Extraction(segments=segs, warnings=warnings, meta=meta, not_analyzed=not_analyzed)

    # ------------------------------------------------------------------ annotation

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        import pikepdf

        signed, encrypted, _ = _signed_or_protected(path)
        if encrypted:
            raise DocumentError("Ce PDF comporte des restrictions d’utilisation : la copie annotée n’est pas "
                                "produite. Téléchargez le texte corrigé ou le rapport.")
        doc = _open(path)
        report = ApplyReport(output_name=out.name, output_mime=self.mime)
        try:
            lay = layout(doc)
            by_id = dict(zip((sid for sid, _ in _ids(lay.paras)), lay.paras, strict=True))
            # Annotations à créer : (indice de page, rectangles (un par ligne), commentaire, suggestion)
            notes: list[tuple[int, list[tuple[float, float, float, float]], str, str]] = []
            textpages: dict[int, object] = {}
            for sid, lst in edits.items():
                para = by_id.get(sid)
                seg = segments.get(sid)
                if para is None or seg is None or seg["text"] != para.text:
                    report.skipped += [{"suggestion_id": e.suggestion_id,
                                        "reason": "paragraphe introuvable dans le PDF"} for e in lst]
                    continue
                for e in lst:
                    if not 0 <= e.start <= e.end <= len(para.chars):
                        report.skipped.append({"suggestion_id": e.suggestion_id, "reason": "position invalide"})
                        continue
                    s, t = e.start, e.end
                    if s == t:  # insertion : on marque le caractère voisin
                        s, t = (s - 1, s) if s > 0 else (s, min(s + 1, len(para.chars)))
                    idxs = [i for _, i in para.chars[s:t] if i >= 0]
                    if not idxs:
                        report.skipped.append({"suggestion_id": e.suggestion_id,
                                               "reason": "emplacement introuvable dans la page"})
                        continue
                    comment = _comment(para.text[e.start:e.end], e.replacement)
                    by_page: dict[int, list[int]] = {}
                    for i in sorted(set(idxs)):
                        by_page.setdefault(i >> PAGE_SHIFT, []).append(i & ((1 << PAGE_SHIFT) - 1))
                    for pno, local in by_page.items():  # paragraphe à cheval sur deux pages
                        if pno not in textpages:
                            textpages[pno] = doc[pno].get_textpage()
                        rects = _rects(textpages[pno], local)
                        if rects:
                            notes.append((pno, rects, comment, e.suggestion_id))
            for tp in textpages.values():
                tp.close()
        finally:
            doc.close()

        with pikepdf.open(path) as pdf:
            for pno, rects, text, sid in notes:
                page = pdf.pages[pno]
                annot = _highlight(pdf, rects, text)
                if "/Annots" not in page.obj:
                    page.obj["/Annots"] = pdf.make_indirect(pikepdf.Array())
                page.obj["/Annots"].append(annot)
                if sid not in report.applied:
                    report.applied.append(sid)
            pdf.save(out, object_stream_mode=pikepdf.ObjectStreamMode.preserve)
        if report.applied:
            report.warnings.append(Warning_("pdf-annotation", f"{len(report.applied)} correction(s) surlignée(s) et "
                                            "commentée(s) ; le texte du PDF n’est pas modifié.", "information"))
        if signed:
            report.warnings.append(Warning_("signature", "La signature électronique du PDF n’est pas valide dans "
                                            "la copie annotée."))
        return report

    def verify(self, out: Path) -> None:
        doc = _open(out)
        try:
            for i in range(len(doc)):
                doc[i].close()
        finally:
            doc.close()


def _comment(original: str, replacement: str) -> str:
    if not replacement:
        return f"Supprimer « {original} »"
    if not original:
        return f"Insérer « {replacement} »"
    return f"Remplacer « {original} » par « {replacement} »"


def _rects(tp, idxs: list[int]) -> list[tuple[float, float, float, float]]:
    """Rectangles (un par ligne) couvrant les caractères donnés."""
    rects: list[list[float]] = []
    for i in idxs:
        left, bottom, right, top = tp.get_charbox(i, loose=True)
        if right <= left or top <= bottom:
            continue
        if rects:
            r = rects[-1]
            mid = (bottom + top) / 2
            if r[1] <= mid <= r[3] and left >= r[0] - 1:
                r[0], r[1], r[2], r[3] = min(r[0], left), min(r[1], bottom), max(r[2], right), max(r[3], top)
                continue
        rects.append([left, bottom, right, top])
    return [tuple(r) for r in rects]  # type: ignore[misc]


def _highlight(pdf, rects: list[tuple[float, float, float, float]], text: str):
    """Annotation de surlignage avec apparence explicite (affichage identique dans tous les lecteurs)."""
    import pikepdf

    x0 = min(r[0] for r in rects)
    y0 = min(r[1] for r in rects)
    x1 = max(r[2] for r in rects)
    y1 = max(r[3] for r in rects)
    quads: list[float] = []
    ops = []
    for left, bottom, right, top in rects:
        quads += [left, top, right, top, left, bottom, right, bottom]
        ops.append(f"{left - x0:.2f} {bottom - y0:.2f} {right - left:.2f} {top - bottom:.2f} re")
    content = ("/G0 gs 1 0.85 0 rg " + " ".join(ops) + " f").encode("ascii")
    ap = pikepdf.Stream(pdf, content)
    ap["/Type"] = pikepdf.Name.XObject
    ap["/Subtype"] = pikepdf.Name.Form
    ap["/BBox"] = pikepdf.Array([0, 0, x1 - x0, y1 - y0])
    ap["/Matrix"] = pikepdf.Array([1, 0, 0, 1, 0, 0])
    ap["/Resources"] = pikepdf.Dictionary(ExtGState=pikepdf.Dictionary(
        G0=pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, BM=pikepdf.Name.Multiply)))
    annot = pikepdf.Dictionary(
        Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Highlight,
        Rect=pikepdf.Array([x0, y0, x1, y1]), QuadPoints=pikepdf.Array(quads),
        C=pikepdf.Array([1, 0.85, 0]), F=4,
        T=pikepdf.String(ANNOT_AUTHOR), Contents=pikepdf.String(text),
        AP=pikepdf.Dictionary(N=ap),
    )
    return pdf.make_indirect(annot)
