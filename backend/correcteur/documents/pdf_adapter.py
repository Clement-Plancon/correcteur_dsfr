"""Adaptateur PDF : analyse du texte natif, copie annotée et correction directe fiable.

Un PDF ne contient pas de texte « éditable » : les glyphes sont positionnés un à un
(polices sous-ensembles, justification, crénage). Par défaut, le correcteur produit une
**copie annotée** : les corrections retenues y sont surlignées et commentées
(annotations standard « Highlight » lisibles par tous les lecteurs PDF), le contenu des
pages restant inchangé. En mode « directe », le texte des corrections est remplacé
lorsque c'est fiable (``pdf_direct``, ADR 0012) et les autres sont annotées.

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

from . import ocr
from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_, plan_edits
from .ocr import OCR_FLAG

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
    group: tuple | None = None  # bloc et paragraphe détectés par l'OCR
    cellule: bool = False  # fragment d'une ligne coupée à un grand écart (cellule de tableau, colonne)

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
    ocr_pages: list[int] = field(default_factory=list)
    ocr_skipped: list[int] = field(default_factory=list)
    ocr_confidence: float = 0.0
    ocr_prep: list = field(default_factory=list)  # (libellé de page, ocr.Prep)
    ocr_images: list[int] = field(default_factory=list)  # pages à texte natif dont une image a été lue
    ocr_boxes: dict[int, tuple] = field(default_factory=dict)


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

        def emit(part: list, cellule: bool) -> None:
            boxes = [b for _, _, b, _ in part if b is not None]
            text_chars = [(c, i) for c, i, _, _ in part]
            if boxes and "".join(c for c, _ in text_chars).strip():
                sizes = [s for _, _, b, s in part if b is not None and s > 0]
                lines.append(Line(
                    chars=text_chars,
                    left=min(b[0] for b in boxes), bottom=min(b[1] for b in boxes),
                    right=max(b[2] for b in boxes), top=max(b[3] for b in boxes),
                    size=statistics.median(sizes) if sizes else max(b[3] for b in boxes) - min(b[1] for b in boxes),
                    cellule=cellule,
                ))

        def flush() -> None:
            # Coupure aux grands écarts horizontaux : cellules d'une même ligne de tableau, colonnes
            # juxtaposées, numéro aligné à droite. Un espacement de mots justifié reste sous 2 cadratins.
            sizes = [s for _, _, b, s in cur if b is not None and s > 0]
            em = statistics.median(sizes) if sizes else 0.0
            coupes, last_right = [], None
            for k, (_, _, b, _) in enumerate(cur):
                if b is None:
                    continue
                if last_right is not None and em > 0 and b[0] - last_right > 2.0 * em:
                    coupes.append(k)
                last_right = b[2] if last_right is None else max(last_right, b[2])
            bornes = [0, *coupes, len(cur)]
            for a, b in itertools.pairwise(bornes):
                emit(cur[a:b], bool(coupes))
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
    if prev.group != ln.group:
        return True  # OCR : paragraphes distincts pour Tesseract, ou passage du texte natif à une image lue
    if (prev.cellule or ln.cellule) and not (abs(ln.left - prev.left) < 0.5 * size and ln.top <= prev.bottom + 0.3 * size):
        return True  # cellule ou colonne : seule la suite alignée sous le fragment précédent le prolonge
    if abs(prev.size - ln.size) > 0.15 * size:
        return True
    if ln.top > prev.top + 0.3 * size:  # remontée : nouvelle colonne ou bloc positionné
        # sauf phrase visiblement poursuivie en haut de la colonne suivante
        return not (ln.text.lstrip()[:1].islower() and not prev.text.rstrip().endswith(STRONG_END))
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


def _fragment_gauche(chars: list[tuple[str, int]]) -> str:
    out = []
    for c, _ in reversed(chars):
        if not c.isalpha():
            break
        out.append(c)
    return "".join(reversed(out))


def _fragment_droit(chars: list[tuple[str, int]]) -> str:
    out = []
    for c, _ in chars:
        if c.isspace() and not out:
            continue
        if not c.isalpha():
            break
        out.append(c)
    return "".join(out)


def _cesure_lexicale(gauche: str, droite: str) -> bool | None:
    """Tiret de fin de ligne entre ``gauche`` et ``droite`` : césure (True), trait d'union (False),
    ou indécidable (None), d'après le lexique : « exem-ple » → « exemple » attesté, « exem-ple » non."""
    if len(gauche) < 1 or len(droite) < 1:
        return None
    try:
        from ..linguistique.lexique import lexique

        lex = lexique()
        soude, compose = lex.existe(gauche + droite), lex.existe(f"{gauche}-{droite}")
    except Exception:  # noqa: BLE001 - lexique indisponible : comportement par défaut
        return None
    if soude and not compose:
        return True
    if compose and not soude:
        return False
    return None


def _join(para: Para, chars: list[tuple[str, int]], ocr: bool = False) -> None:
    """Ajoute une ligne au paragraphe : espace de liaison, ou recollage d'une césure.

    Un tiret ordinaire en fin de ligne est tranché par le lexique : césure si seul le mot soudé est
    attesté (« exem-ple »), trait d'union si seul le composé l'est (« porte-monnaie »). Indécidable :
    conservé dans le texte natif (les césures automatiques utilisent d'autres caractères) ; dans le
    texte lu par OCR, où cette distinction est perdue, traité comme une césure (cas de loin le plus
    fréquent dans un document justifié numérisé)."""
    if para.chars:
        while para.chars and para.chars[-1][0] == " ":
            para.chars.pop()
        last = para.chars[-1][0] if para.chars else ""
        first = next((c for c, _ in chars if not c.isspace()), "")
        hyphen = last == "-" and len(para.chars) > 1 and para.chars[-2][0].isalpha() and first.islower()
        lexicale = _cesure_lexicale(_fragment_gauche(para.chars[:-1]), _fragment_droit(chars)) if hyphen else None
        if (last in SOFT_HYPHENS and first.islower()) or (hyphen and (lexicale if lexicale is not None else ocr)):
            para.chars.pop()  # césure typographique : le tiret disparaît
        elif hyphen:
            pass  # trait d'union en fin de ligne : conservé, mots recollés
        else:
            para.chars.append((" ", -1))
        while chars and chars[0][0].isspace():
            chars = chars[1:]
    para.chars.extend(chars)


def _ocr_page(doc, p: int, cfg, cache: dict | None):
    """OCR d'une page sans texte : rendu par pdfium puis Tesseract (résultat mis en cache par page)."""
    from . import ocr

    key = str(p)
    if cache is not None and key in cache:
        c = cache[key]
        prep = ocr.Prep(**{**c.get("prep", {}), "ops": [tuple(o) for o in c.get("prep", {}).get("ops", [])]})
        return ocr.OcrPage(words=[ocr.Word(**{**w, "key": tuple(w["key"])}) for w in c["words"]],
                           width=c["width"], height=c["height"], prep=prep)
    page = doc[p]
    try:
        bitmap = page.render(scale=cfg.dpi / 72, grayscale=True)
        result = ocr.recognize(bitmap.to_pil(), cfg)
    finally:
        page.close()
    if cache is not None:
        cache[key] = {"words": [w.__dict__ for w in result.words], "width": result.width, "height": result.height,
                      "prep": dict(result.prep.__dict__)}
    return result


MIN_REGION_AREA = 0.04  # part de la page qu'une image doit couvrir pour être lue dans une page à texte natif
MIN_REGION_PT = 60.0
MIN_REGION_LETTERS = 12  # en dessous, ou sous la confiance minimale, l'image est tenue pour sans texte
MIN_REGION_CONFIDENCE = 60.0


def _image_regions(page) -> list[tuple[float, float, float, float]]:
    """Images d'une page assez grandes pour contenir du texte (rectangles en points, fusionnés s'ils se
    chevauchent), dans les limites de la page."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    w, h = page.get_width(), page.get_height()
    rects = []
    for obj in page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,), max_depth=4):
        try:
            left, bottom, right, top = obj.get_bounds()
        except pdfium.PdfiumError:  # objet illisible : ignoré
            continue
        left, bottom, right, top = max(0.0, left), max(0.0, bottom), min(w, right), min(h, top)
        if right - left < MIN_REGION_PT or top - bottom < MIN_REGION_PT / 3:
            continue
        if (right - left) * (top - bottom) < MIN_REGION_AREA * w * h:
            continue
        rects.append([left, bottom, right, top])
    merged: list[list[float]] = []
    for r in sorted(rects, key=lambda r: (-r[3], r[0])):
        for m in merged:
            if r[0] < m[2] and m[0] < r[2] and r[1] < m[3] and m[1] < r[3]:
                m[:] = [min(m[0], r[0]), min(m[1], r[1]), max(m[2], r[2]), max(m[3], r[3])]
                break
        else:
            merged.append(r)
    return [tuple(m) for m in merged]


def _ocr_region(doc, p: int, rect, cfg, cache: dict | None, key: str):
    """OCR d'une zone d'image dans une page qui contient aussi du texte natif."""
    from . import ocr

    if cache is not None and key in cache:
        c = cache[key]
        prep = ocr.Prep(**{**c.get("prep", {}), "ops": [tuple(o) for o in c.get("prep", {}).get("ops", [])]})
        return ocr.OcrPage(words=[ocr.Word(**{**w, "key": tuple(w["key"])}) for w in c["words"]],
                           width=c["width"], height=c["height"], prep=prep)
    page = doc[p]
    try:
        k = cfg.dpi / 72
        h = page.get_height()
        left, bottom, right, top = rect
        crop = (left, bottom, page.get_width() - right, h - top)  # marges retirées : gauche, bas, droite, haut
        bitmap = page.render(scale=k, grayscale=True, crop=crop)
        result = ocr.recognize(bitmap.to_pil(), cfg)
    finally:
        page.close()
    if cache is not None:
        cache[key] = {"words": [w.__dict__ for w in result.words], "width": result.width, "height": result.height,
                      "prep": dict(result.prep.__dict__)}
    return result


def _drop_native(result, rect, native: list[Line], scale: float) -> int:
    """Retire les mots lus dans l'image qui recouvrent du texte natif (couche de texte d'un PDF déjà
    océrisé, légende superposée) ; renvoie le nombre de mots conservés."""
    left, _, _, top = rect
    keep = []
    for w in result.words:
        a, b, c, d = result.prep.box(w.left, w.top, w.left + w.width, w.top + w.height) if result.prep.ops \
            else (w.left, w.top, w.left + w.width, w.top + w.height)
        cx, cy = left + (a + c) / 2 * scale, top - (b + d) / 2 * scale
        if not any(ln.left - 1 <= cx <= ln.right + 1 and ln.bottom - 1 <= cy <= ln.top + 1 for ln in native):
            keep.append(w)
    result.words = keep
    return len(keep)


def layout(doc, ocr_cfg=None, cache: dict | None = None) -> Layout:
    """Lignes de toutes les pages puis paragraphes. Les pages sans texte passent par l'OCR si ``ocr_cfg``
    est fourni (et activé)."""
    from . import ocr

    n = len(doc)
    if n > MAX_PAGES:
        raise DocumentError(f"Le PDF dépasse la limite de {MAX_PAGES} pages.")
    pages: list[tuple[float, list[Line]]] = []
    total = 0
    ocr_pages, ocr_skipped, confs, preps, ocr_images = [], [], [], [], []
    ocr_done = 0
    boxes: dict[int, tuple] = {}
    for p in range(n):
        page = doc[p]
        try:
            lines = _page_lines(page, p << PAGE_SHIFT)
            height = page.get_height()
        finally:
            page.close()
        if not lines and ocr_cfg is not None and ocr_cfg.enabled:
            if ocr_done >= ocr_cfg.max_pages:
                ocr_skipped.append(p + 1)
            else:
                result = _ocr_page(doc, p, ocr_cfg, cache)
                ocr_done += 1
                lines = ocr.to_lines(result, 72 / ocr_cfg.dpi, height, p << PAGE_SHIFT, boxes)
                if result.prep.ops:
                    height = result.height * 72 / ocr_cfg.dpi  # repère de l'image pivotée ou redressée
                preps.append((f"page {p + 1}", result.prep))
                if result.words:
                    ocr_pages.append(p + 1)
                    confs.append((result.confidence, sum(len(w.text) for w in result.words)))
        elif lines and ocr_cfg is not None and ocr_cfg.enabled and ocr_cfg.hybrid:
            page = doc[p]
            try:
                regions = _image_regions(page)
            finally:
                page.close()
            start, found = 0, False
            for r, rect in enumerate(regions):
                if ocr_done >= ocr_cfg.max_pages:
                    ocr_skipped.append(p + 1)
                    break
                result = _ocr_region(doc, p, rect, ocr_cfg, cache, f"{p}:{r}")
                ocr_done += 1
                scale = 72 / ocr_cfg.dpi
                if not _drop_native(result, rect, lines, scale):
                    continue
                letters = sum(1 for w in result.words for ch in w.text if ch.isalpha())
                if letters < MIN_REGION_LETTERS or result.confidence < MIN_REGION_CONFIDENCE:
                    continue  # photo, schéma, logo : pas de texte lisible
                extra = ocr.to_lines(result, scale, rect[3] - rect[1], p << PAGE_SHIFT, boxes,
                                     origin=(rect[0], rect[1]), start=start, region=r)
                start += sum(1 for ln in extra for _, i in ln.chars if i >= 0)
                # Zone insérée à sa place dans l'ordre de lecture (avant la première ligne située plus bas).
                at = next((k for k, ln in enumerate(lines) if ln.group is None and ln.top < rect[3] - 1), len(lines))
                lines[at:at] = extra
                preps.append((f"page {p + 1}, image", result.prep))
                confs.append((result.confidence, sum(len(w.text) for w in result.words)))
                found = True
            if found:
                ocr_images.append(p + 1)
        pages.append((height, lines))
        total += sum(len(ln.chars) for ln in lines)
        if total > MAX_CHARS:
            raise DocumentError("Le PDF contient trop de texte pour être analysé en une fois.")
    lay = build(pages, n, total)
    lay.ocr_pages, lay.ocr_skipped, lay.ocr_boxes, lay.ocr_prep = ocr_pages, ocr_skipped, boxes, preps
    lay.ocr_images = ocr_images
    weight = sum(w for _, w in confs)
    lay.ocr_confidence = sum(c * w for c, w in confs) / weight if weight else 0.0
    return lay


def build(pages: list[tuple[float, list[Line]]], n: int, total: int) -> Layout:
    """Paragraphes à partir des lignes de chaque page (texte natif ou OCR)."""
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
            _join(cur, ln.chars, ocr=ln.group is not None)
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
                _join(prev, para.chars, ocr=any(i >= 0 and i & OCR_FLAG for _, i in para.chars))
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


def _ocr_context():
    """Réglages OCR et cache des résultats par page (fichier de la tâche, réutilisé lors de l'export)."""
    import json
    import os

    from . import ocr

    cfg = ocr.OcrConfig.from_env()
    if cfg.enabled and not ocr.available(cfg.lang):
        cfg.enabled = False
    cache_path = os.environ.get("OCR_CACHE")
    cache: dict = {}
    if cache_path and Path(cache_path).is_file():
        try:
            cache = json.loads(Path(cache_path).read_text(encoding="utf-8"))
        except ValueError:
            cache = {}
    before = len(cache)

    def save() -> None:
        if cache_path and len(cache) != before:
            Path(cache_path).write_text(json.dumps(cache), encoding="utf-8")

    return cfg, cache, save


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
    label = "PDF"
    extensions = (".pdf",)
    mime = "application/pdf"
    reinjection = True
    annotations = True  # la « copie corrigée » est une copie annotée, le texte n'est pas modifié
    limitations = (
        ("Copie annotée (texte inchangé) ou correction directe du texte lorsqu’elle est sans risque pour la mise "
         "en page ; les autres corrections sont surlignées et commentées."),
        "Pages numérisées lues par reconnaissance de caractères (si disponible) : erreurs de lecture possibles.",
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
        cfg, cache, save = _ocr_context()
        try:
            lay = layout(doc, cfg, cache)
            save()
            # Zones de chaque paragraphe sur la page (aperçu PDF.js, voir zones.py).
            from .zones import BoxSource, para_zones

            src = BoxSource(doc, lay)
            try:
                zones = para_zones(lay, src)
            finally:
                src.close()
        finally:
            doc.close()
        warnings: list[Warning_] = []
        segs = []
        for para, (sid, k), z in zip(lay.paras, _ids(lay.paras), zones, strict=True):
            title = lay.body_size and para.size > lay.body_size * 1.2 and len(para.text) < 200
            segs.append(Segment(
                id=sid, text=para.text, label=f"Page {para.page}, paragraphe {k}",
                group=f"page-{para.page}", group_label=f"Page {para.page}", page=para.page,
                kind="titre" if title else "paragraphe", boxes=z,
            ))
        ocr_ok = cfg.enabled and ocr.available(cfg.lang)
        if lay.ocr_pages:
            warnings.append(Warning_("ocr", f"{len(lay.ocr_pages)} page(s) numérisée(s) lue(s) par reconnaissance "
                                     f"de caractères (confiance moyenne {lay.ocr_confidence:.0f} %) : des erreurs "
                                     "de lecture peuvent produire de faux signalements."))
        if lay.ocr_images:
            warnings.append(Warning_("ocr-images", f"Texte d’images lu par reconnaissance de caractères dans "
                                     f"{len(lay.ocr_images)} page(s) qui contiennent aussi du texte (pages "
                                     f"{', '.join(map(str, lay.ocr_images))}) : signalé, mais jamais corrigé "
                                     "dans l’image."))
        if lay.ocr_pages or lay.ocr_images:
            if note := ocr.prep_note(lay.ocr_prep):
                warnings.append(Warning_("ocr-pretraitement", note, "information"))
            if lay.ocr_confidence and lay.ocr_confidence < 75:
                warnings.append(Warning_("ocr-qualite", "La qualité de la numérisation est faible : de nombreux "
                                         "signalements peuvent provenir d’erreurs de lecture."))
        if lay.ocr_skipped:
            warnings.append(Warning_("ocr-limite", f"{len(lay.ocr_skipped)} page(s) numérisée(s) au-delà de la "
                                     f"limite de {cfg.max_pages} pages lues par reconnaissance de caractères : "
                                     "non analysée(s)."))
        if not segs:
            msg = ("Aucun texte n’a été trouvé, y compris par reconnaissance de caractères."
                   if cfg.enabled else
                   "Aucun texte n’a été trouvé : le PDF semble numérisé (pages en images) et la reconnaissance "
                   "de caractères n’est pas disponible sur cette instance.")
            warnings.append(Warning_("pdf-sans-texte", msg, "bloquant"))
        elif lay.empty_pages:
            pages = ", ".join(map(str, lay.empty_pages[:20])) + ("…" if len(lay.empty_pages) > 20 else "")
            warnings.append(Warning_("pdf-pages-images", f"{len(lay.empty_pages)} page(s) sans texte (images ou "
                                     f"pages blanches) non analysée(s) : {pages}."))
        if lay.total_chars and lay.unmapped / lay.total_chars > 0.02:
            warnings.append(Warning_("pdf-encodage", "Une partie du texte utilise des polices sans table de "
                                     "correspondance Unicode : certains caractères sont illisibles et peuvent "
                                     "produire de fausses alertes."))
        warnings.append(Warning_("pdf-annotation", "La copie annotée surligne et commente les corrections "
                                 "retenues ; la correction directe remplace le texte seulement lorsque la police "
                                 "et la mise en page le permettent, les autres corrections restant annotées.",
                                 "information"))
        if signed:
            warnings.append(Warning_("signature", "Ce PDF est signé : la copie annotée ne conservera pas une "
                                     "signature valide (l’original n’est pas modifié)."))
        if encrypted:
            warnings.append(Warning_("pdf-protege", "Ce PDF comporte des restrictions d’utilisation : la copie "
                                     "annotée n’est pas produite. Le texte corrigé et le rapport restent "
                                     "disponibles."))
        not_analyzed = [("Petites images (moins de 4 % de la page) et images au-delà de la limite d’OCR"
                         if cfg.hybrid else "Images insérées dans des pages contenant du texte") if ocr_ok
                        else "Texte des images (reconnaissance de caractères non disponible)",
                        "Annotations et commentaires existants"]
        if lay.furniture:
            not_analyzed.append("En-têtes, pieds de page répétés et numéros de page")
        if form:
            not_analyzed.append("Champs de formulaire")
        meta = {"pages": lay.pages, "chiffre": encrypted, "signe": signed, "pages_ocr": len(lay.ocr_pages)}
        return Extraction(segments=segs, warnings=warnings, meta=meta, not_analyzed=not_analyzed)

    # ------------------------------------------------------------------ annotation

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict],
              options: dict | None = None) -> ApplyReport:
        """Copie annotée ; avec ``options["mode"] == "directe"``, le texte des corrections fiables est
        remplacé dans les pages (``pdf_direct``) et seules les autres sont annotées."""
        import pikepdf

        from .pdf_direct import Candidate, apply_direct

        direct = (options or {}).get("mode") == "directe"
        candidates: list[Candidate] = []
        not_direct: dict[str, str] = {}
        signed, encrypted, _ = _signed_or_protected(path)
        if encrypted:
            raise DocumentError("Ce PDF comporte des restrictions d’utilisation : la copie annotée n’est pas "
                                "produite. Téléchargez le texte corrigé ou le rapport.")
        doc = _open(path)
        report = ApplyReport(output_name=out.name, output_mime=self.mime)
        cfg, cache, save = _ocr_context()
        try:
            lay = layout(doc, cfg, cache)
            save()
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
                kept, bad = plan_edits(lst, len(para.chars))
                report.skipped += bad
                for e in sorted(kept, key=lambda e: (e.start, e.end)):
                    s, t = e.start, e.end
                    if s == t:  # insertion : on marque le caractère voisin
                        s, t = (s - 1, s) if s > 0 else (s, min(s + 1, len(para.chars)))
                    idxs = [i for _, i in para.chars[s:t] if i >= 0]
                    if not idxs:
                        report.skipped.append({"suggestion_id": e.suggestion_id,
                                               "reason": "emplacement introuvable dans la page"})
                        continue
                    comment = _comment(para.text[e.start:e.end], e.replacement)
                    if direct:
                        cand = _candidate(para, e)
                        if isinstance(cand, str):
                            not_direct[e.suggestion_id] = cand
                        else:
                            candidates.append(cand)
                    by_page: dict[int, list[int]] = {}
                    for i in sorted(set(idxs)):
                        by_page.setdefault(i >> PAGE_SHIFT, []).append(i)
                    for pno, glob in by_page.items():  # paragraphe à cheval sur deux pages
                        if pno not in textpages:
                            textpages[pno] = doc[pno].get_textpage()
                        tp = textpages[pno]

                        def box(i: int, tp=tp) -> tuple:
                            if i & OCR_FLAG:
                                return lay.ocr_boxes.get(i, (0, 0, 0, 0))
                            return tp.get_charbox(i & ((1 << PAGE_SHIFT) - 1), loose=True)

                        rects = _rects(box, glob)
                        if rects:
                            notes.append((pno, rects, comment, e.suggestion_id))
            for textpage in textpages.values():
                textpage.close()
        finally:
            doc.close()

        with pikepdf.open(path) as pdf:
            done: set[str] = set()
            if candidates:
                outcome = apply_direct(pdf, path, candidates, out.parent)
                done = {sid for sid, why in outcome.items() if not why}
                not_direct.update({sid: why for sid, why in outcome.items() if why})
                report.applied += sorted(done)
            for pno, rects, text, sid in notes:
                if sid in done:
                    continue
                page = pdf.pages[pno]
                annot = _highlight(pdf, rects, text)
                if "/Annots" not in page.obj:
                    page.obj["/Annots"] = pdf.make_indirect(pikepdf.Array())
                page.obj["/Annots"].append(annot)
                if sid not in report.applied:
                    report.applied.append(sid)
            pdf.save(out, object_stream_mode=pikepdf.ObjectStreamMode.preserve)
        annotated = len(report.applied) - len(done)
        if direct:
            if done:
                report.warnings.append(Warning_("pdf-directe", f"{len(done)} correction(s) appliquée(s) directement "
                                                "dans le texte du PDF (même police, place inchangée, contrôle "
                                                "après réécriture).", "information"))
            if annotated:
                why = Counter(not_direct.get(sid, "") for sid in report.applied if sid not in done and
                              not_direct.get(sid))
                detail = " ; ".join(f"{r} : {n}" for r, n in why.most_common())
                report.warnings.append(Warning_("pdf-annotation", f"{annotated} correction(s) non applicable(s) sans "
                                                "risque pour la mise en page, surlignée(s) et commentée(s)"
                                                + (f" ({detail})." if detail else "."), "information"))
        elif report.applied:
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


def _candidate(para: Para, e: Edit):
    """Correction directe envisageable : caractères pdfium du passage (étendu aux ligatures, ou au
    caractère voisin pour une insertion) ; sinon le motif."""
    from .pdf_direct import Candidate

    n = len(para.chars)
    s, t = e.start, e.end
    if s == t:
        if s > 0:
            s -= 1
        elif t < n:
            t += 1
        else:
            return "emplacement introuvable"
    # Étendre aux caractères issus du même glyphe (ligature « fi », « ffl »…).
    while s > 0 and para.chars[s - 1][1] == para.chars[s][1]:
        s -= 1
    while t < n and para.chars[t][1] == para.chars[t - 1][1]:
        t += 1
    idxs = [i for _, i in para.chars[s:t]]
    if any(i < 0 for i in idxs):
        return "passage réparti sur plusieurs lignes"
    if any(i & OCR_FLAG for i in idxs):
        return "texte lu par reconnaissance de caractères (image)"
    pages = {i >> PAGE_SHIFT for i in idxs}
    if len(pages) != 1:
        return "passage réparti sur plusieurs pages"
    local = list(dict.fromkeys(i & ((1 << PAGE_SHIFT) - 1) for i in idxs))
    text = para.text
    return Candidate(pages.pop(), local, text[s:t], text[s:e.start] + e.replacement + text[e.end:t], e.suggestion_id)


def _comment(original: str, replacement: str) -> str:
    if not replacement:
        return f"Supprimer « {original} »"
    if not original:
        return f"Insérer « {replacement} »"
    return f"Remplacer « {original} » par « {replacement} »"


def _rects(box, idxs: list[int]) -> list[tuple[float, float, float, float]]:
    """Rectangles (un par ligne) couvrant les caractères donnés ; ``box(i)`` donne la boîte d'un caractère."""
    rects: list[list[float]] = []
    for i in idxs:
        left, bottom, right, top = box(i)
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
