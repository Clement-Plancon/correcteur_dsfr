"""Texte des images intégrées aux documents bureautiques (Word, PowerPoint, Excel, OpenDocument).

Les images matricielles de l'archive (PNG, JPEG, GIF, BMP, TIFF, WebP) sont lues par la
reconnaissance de caractères locale (``ocr``), avec le même prétraitement que les numérisations.
Le texte trouvé est ajouté à l'extraction sous forme de segments **en lecture seule** : les
erreurs sont signalées, mais le document corrigé ne modifie jamais une image ; la correction se
fait dans l'image d'origine.

Écartées : images trop petites, images vectorielles (EMF, WMF, SVG), images sans texte lisible
(photos, logos, schémas : moins de 12 lettres ou confiance inférieure à 60 %).
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from pathlib import Path

from . import ocr
from .base import DocumentError, Extraction, Segment, Warning_

MEDIA_DIRS = ("word/media/", "ppt/media/", "xl/media/", "Pictures/")
RASTER = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp")
MAX_MEDIA_BYTES = 30 * 1024 * 1024
MIN_SIDE, MIN_HEIGHT = 150, 40  # pixels
MIN_LETTERS, MIN_CONFIDENCE = 12, 60.0
GROUP = "images-ocr"
READONLY_REASON = "texte d’une image, à corriger dans l’image d’origine"


def _where(part: str) -> str:
    """Emplacement lisible d'une partie qui utilise l'image."""
    name = posixpath.basename(part)
    num = re.search(r"(\d+)\.xml$", name)
    n = num.group(1) if num else ""
    if part == "word/document.xml":
        return "corps du document"
    if name.startswith("header"):
        return "en-tête"
    if name.startswith("footer"):
        return "pied de page"
    if part.startswith("ppt/slides/"):
        return f"diapositive {n}"
    if part.startswith("ppt/notesSlides/"):
        return f"notes de la diapositive {n}"
    if part.startswith(("ppt/slideLayouts/", "ppt/slideMasters/")):
        return "masque ou disposition"
    if part.startswith("xl/drawings/"):
        return "feuille de calcul"
    if part == "content.xml":
        return "contenu"
    if part == "styles.xml":
        return "styles (en-têtes, pieds de page, masques)"
    return name


def media_owners(zf: zipfile.ZipFile) -> dict[str, list[str]]:
    """Images matricielles de l'archive et parties qui y font référence, dans l'ordre de l'archive."""
    names = zf.namelist()
    media = [n for n in names if n.startswith(MEDIA_DIRS) and n.lower().endswith(RASTER)]
    owners: dict[str, list[str]] = {m: [] for m in media}
    if not media:
        return owners
    for n in names:
        if n.endswith(".rels"):
            owner = posixpath.join(posixpath.dirname(posixpath.dirname(n)), posixpath.basename(n)[:-5])
            data = zf.read(n).decode("utf-8", "replace")
            for m in media:
                if posixpath.basename(m) in data and re.search(r'Target="[^"]*' + re.escape(posixpath.basename(m)),
                                                               data):
                    owners[m].append(owner)
        elif n in ("content.xml", "styles.xml"):
            data = zf.read(n).decode("utf-8", "replace")
            for m in media:
                if m in data:
                    owners[m].append(n)
    return owners


def _order(m: str, owners: list[str]) -> tuple:
    def key(o: str) -> tuple:
        num = re.search(r"(\d+)\.xml$", o)
        return (0 if "slides/" in o or o.endswith("document.xml") or o == "content.xml" else 1,
                int(num.group(1)) if num else 0)
    return min((key(o) for o in owners), default=(2, 0)) + (m,)


def add_image_text(path: Path, extraction: Extraction, cfg: ocr.OcrConfig | None = None) -> None:
    """Ajoute à ``extraction`` le texte lu dans les images du document (segments en lecture seule)."""
    from .pdf_adapter import build

    cfg = cfg or ocr.OcrConfig.from_env()
    if not cfg.enabled or not cfg.hybrid or not ocr.available(cfg.lang) or not zipfile.is_zipfile(path):
        return
    with zipfile.ZipFile(path) as zf:
        owners = media_owners(zf)
        if not owners:
            return
        done = read = skipped = 0
        preps = []
        for m in sorted(owners, key=lambda m: _order(m, owners[m])):
            if done >= cfg.max_pages:
                skipped += 1
                continue
            info = zf.getinfo(m)
            if info.file_size > MAX_MEDIA_BYTES:
                continue
            try:
                frames, _ = ocr.open_image(io.BytesIO(zf.read(m)), 1)
            except DocumentError:
                continue
            img = frames[0]
            if min(img.size) < MIN_HEIGHT or max(img.size) < MIN_SIDE:
                continue
            done += 1
            result = ocr.recognize(img, cfg)
            letters = sum(1 for w in result.words for ch in w.text if ch.isalpha())
            if letters < MIN_LETTERS or result.confidence < MIN_CONFIDENCE:
                continue
            lines = ocr.to_lines(result, 1.0, float(result.height), 0, {})
            lay = build([(float(result.height), lines)], 1, sum(len(ln.chars) for ln in lines))
            if not lay.paras:
                continue
            read += 1
            where = ", ".join(dict.fromkeys(_where(o) for o in owners[m])) or "document"
            preps.append((f"image {read}", result.prep))
            for k, para in enumerate(lay.paras, start=1):
                extraction.segments.append(Segment(
                    id=f"image:{m}#{k}", text=para.text,
                    label=f"Image {read} ({where}), paragraphe {k}",
                    group=GROUP, group_label="Texte des images (lecture seule)", editable=False,
                    kind="paragraphe", meta={"image": m, "reason": READONLY_REASON, "ocr": True},
                ))
    if read:
        extraction.warnings.append(Warning_(
            "ocr-images", f"Texte de {read} image(s) lu par reconnaissance de caractères : les erreurs y sont "
            "signalées, mais une image n’est jamais modifiée dans le document corrigé.", "information"))
        if note := ocr.prep_note(preps):
            extraction.warnings.append(Warning_("ocr-pretraitement", note, "information"))
    if skipped:
        extraction.warnings.append(Warning_(
            "ocr-limite", f"{skipped} image(s) au-delà de la limite de {cfg.max_pages} lectures par "
            "reconnaissance de caractères : non analysée(s)."))
    old = [n for n in extraction.not_analyzed if n.startswith("texte éventuellement présent dans les images")]
    extraction.not_analyzed[:] = [n for n in extraction.not_analyzed if n not in old]
    if any("vidéos" in n for n in old):
        extraction.not_analyzed.append("vidéos")
    extraction.not_analyzed.append("images vectorielles (EMF, WMF, SVG), petites images et images sans texte "
                                   "lisible")
    extraction.meta["images_ocr"] = read
