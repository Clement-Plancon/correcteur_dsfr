"""Zones des segments dans un rendu PDF (aperçu fidèle de la mise en page).

Une zone est une suite de caractères d'un segment, sur une même ligne d'une page :
``[début, fin, page, x0, y0, x1, y1]`` — début et fin en unités UTF-16 dans le texte du
segment (frontière avec le navigateur), page numérotée à partir de 0, rectangle en points
dans l'espace utilisateur de la page (origine en bas à gauche, comme PDF.js).

- PDF à texte natif : les zones sont calculées à l'extraction (``PdfAdapter.extract``).
- Documents bureautiques : le convertisseur LibreOffice produit un PDF d'aperçu ; les
  segments y sont retrouvés dans l'ordre du document (texte normalisé : espaces, tirets
  conditionnels, apostrophes), puis leurs caractères sont localisés. Un segment absent du
  rendu (texte masqué, notes, cellules hors zone d'impression) n'a pas de zone.

S'exécute dans le sous-processus confiné (``sandbox.py zones``), jamais dans l'API.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from pathlib import Path

from .ocr import OCR_FLAG
from .pdf_adapter import PAGE_SHIFT, Layout

Box = tuple[float, float, float, float]
_SPACE = re.compile(r"\s+")
_FOLD = str.maketrans({"’": "'", "‘": "'", " ": " ", " ": " ", "‐": "-", "‑": "-", "­": None})


def utf16_offsets(text: str) -> list[int]:
    """Position UTF-16 de chaque point de code de ``text`` (et de la fin)."""
    out = [0]
    for ch in text:
        out.append(out[-1] + (2 if ord(ch) > 0xFFFF else 1))
    return out


class BoxSource:
    """Boîte d'un caractère à partir de son indice global (page codée dans l'indice)."""

    def __init__(self, doc, lay: Layout) -> None:
        self.doc, self.lay = doc, lay
        self.pages: dict[int, object] = {}

    def __call__(self, idx: int) -> Box | None:
        if idx < 0:
            return None
        if idx & OCR_FLAG:
            b = self.lay.ocr_boxes.get(idx)
        else:
            p = idx >> PAGE_SHIFT
            if p not in self.pages:
                self.pages[p] = self.doc[p].get_textpage()
            b = self.pages[p].get_charbox(idx & ((1 << PAGE_SHIFT) - 1), loose=True)
        if not b or b[2] <= b[0] or b[3] <= b[1]:
            return None
        return b

    def close(self) -> None:
        for tp in self.pages.values():
            tp.close()
        self.pages.clear()


def runs(items: list[tuple[int, int, int]], text: str, box: Callable[[int], Box | None]) -> list[list]:
    """Regroupe des caractères localisés en zones (mots d'une même ligne).

    ``items`` : (position du caractère dans ``text`` en points de code, indice global, rien) ;
    renvoie des zones en positions UTF-16."""
    u16 = utf16_offsets(text)
    out: list[list] = []
    cur: list | None = None
    for cp, idx, _ in items:
        b = box(idx)
        ch = text[cp] if cp < len(text) else " "
        if b is None or ch.isspace():
            cur = None
            continue
        page = (idx & ~OCR_FLAG) >> PAGE_SHIFT
        if cur is not None and cur[2] == page and cur[1] == u16[cp]:
            mid = (b[1] + b[3]) / 2
            if cur[4] <= mid <= cur[6] and b[0] >= cur[3] - 1:
                cur[1] = u16[cp + 1]
                cur[3], cur[4], cur[5], cur[6] = min(cur[3], b[0]), min(cur[4], b[1]), max(cur[5], b[2]), max(cur[6], b[3])
                continue
        cur = [u16[cp], u16[cp + 1], page, b[0], b[1], b[2], b[3]]
        out.append(cur)
    return [[r[0], r[1], r[2], *(round(v, 1) for v in r[3:])] for r in out]


def para_zones(lay: Layout, box: Callable[[int], Box | None]) -> list[list[list]]:
    """Zones de chaque paragraphe d'un PDF natif (texte du paragraphe = texte du segment)."""
    return [runs([(k, i, 0) for k, (_, i) in enumerate(p.chars)], p.text, box) for p in lay.paras]


def _normalize(text: str) -> tuple[str, list[int]]:
    """Texte replié pour la recherche, et position d'origine (point de code) de chaque caractère replié."""
    out: list[str] = []
    pos: list[int] = []
    prev_space = True
    for k, ch in enumerate(text):
        ch = unicodedata.normalize("NFC", ch).translate(_FOLD)
        if not ch:
            continue
        if ch.isspace():
            if prev_space:
                continue
            ch, prev_space = " ", True
        else:
            prev_space = False
        out.append(ch.lower())
        pos.append(k)
    while out and out[-1] == " ":
        out.pop()
        pos.pop()
    return "".join(out), pos


def align(lay: Layout, segments: list[dict], box: Callable[[int], Box | None]) -> dict[str, list[list]]:
    """Retrouve chaque segment dans le texte du PDF d'aperçu et renvoie ses zones."""
    stream_chars: list[tuple[str, int]] = []
    for p in lay.paras:
        stream_chars += p.chars + [(" ", -1)]
    stream, spos = _normalize("".join(c for c, _ in stream_chars))
    # Variante sans espaces : certains rendus (cellules de tableau, texte espacé) séparent chaque lettre.
    compact_idx = [k for k, ch in enumerate(stream) if ch != " "]
    compact = "".join(stream[k] for k in compact_idx)
    cursor = 0
    out: dict[str, list[list]] = {}
    for seg in segments:
        text = seg["text"]
        needle, npos = _normalize(text)
        if len(needle.strip()) < 2:
            continue
        at = stream.find(needle, cursor)
        if at < 0:
            at = stream.find(needle)
        if at >= 0:
            cursor = max(cursor, at + len(needle))
            pairs = [(npos[k], spos[at + k]) for k in range(len(needle))]
        else:
            keep = [k for k, ch in enumerate(needle) if ch != " "]
            short = "".join(needle[k] for k in keep)
            if len(short) < 4:
                continue
            c = compact.find(short)
            if c < 0:
                continue
            pairs = [(npos[keep[j]], spos[compact_idx[c + j]]) for j in range(len(short))]
        items = [(cp, stream_chars[sp][1], 0) for cp, sp in pairs]
        z = runs(items, text, box)
        if z:
            out[seg["id"]] = z
    return out


def preview_zones(pdf: Path, segments: list[dict]) -> dict:
    """Point d'entrée du sous-processus : zones des segments dans le PDF d'aperçu."""
    from .pdf_adapter import _open, layout

    doc = _open(pdf)
    try:
        lay = layout(doc)  # sans OCR : le rendu de LibreOffice contient le texte
        src = BoxSource(doc, lay)
        try:
            zones = align(lay, segments, src)
        finally:
            src.close()
        sizes = []
        for i in range(len(doc)):
            page = doc[i]
            sizes.append([round(page.get_width(), 1), round(page.get_height(), 1)])
            page.close()
    finally:
        doc.close()
    found = sum(1 for s in segments if s["id"] in zones)
    return {"zones": zones, "pages": sizes, "found": found, "total": len(segments)}
