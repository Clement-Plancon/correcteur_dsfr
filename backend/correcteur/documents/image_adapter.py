"""Images (PNG, JPEG, TIFF, WebP) : lecture du texte par reconnaissance de caractères locale.

Une image n'a pas de texte à corriger : le résultat est le texte corrigé et le rapport.
Les paragraphes sont reconstitués comme pour les PDF (mêmes règles), à partir des
lignes reconnues par Tesseract. Un TIFF de plusieurs pages est traité page par page,
dans la limite fixée pour l'OCR.
"""

from __future__ import annotations

from pathlib import Path

from . import ocr
from .base import Adapter, DocumentError, Extraction, Segment, Warning_
from .pdf_adapter import _ids, build


class ImageAdapter(Adapter):
    reinjection = False
    limitations = (
        "Texte lu par reconnaissance de caractères : les erreurs de lecture peuvent produire de faux signalements.",
        "Résultat : texte corrigé et rapport (l’image n’est pas modifiée).",
        ("Orientation, inclinaison (jusqu’à 8°) et contraste corrigés avant la lecture ; texte manuscrit ou de "
         "petite taille mal reconnu ; tableaux et colonnes approximatifs."),
    )

    def __init__(self, format_id: str, label: str, extensions: tuple[str, ...], mime: str):
        self.format_id, self.label, self.extensions, self.mime = format_id, label, extensions, mime

    def extract(self, path: Path) -> Extraction:
        cfg = ocr.OcrConfig.from_env()
        if not (cfg.enabled and ocr.available(cfg.lang)):
            raise DocumentError("La reconnaissance de caractères n’est pas disponible sur cette instance.")
        frames, total_frames = ocr.open_image(path, cfg.max_pages)
        pages, confs, total, preps = [], [], 0, []
        for p, img in enumerate(frames):
            result = ocr.recognize(img, cfg)
            lines = ocr.to_lines(result, 1.0, float(img.height), p << 24, {})
            pages.append((float(result.height), lines))
            preps.append((f"page {p + 1}" if len(frames) > 1 else "", result.prep))
            total += sum(len(ln.chars) for ln in lines)
            if result.words:
                confs.append((result.confidence, sum(len(w.text) for w in result.words)))
        lay = build(pages, len(frames), total)
        multi = total_frames > 1
        segs = []
        for para, (sid, k) in zip(lay.paras, _ids(lay.paras), strict=True):
            title = lay.body_size and para.size > lay.body_size * 1.2 and len(para.text) < 200
            segs.append(Segment(
                id=sid, text=para.text,
                label=f"Page {para.page}, paragraphe {k}" if multi else f"Paragraphe {k}",
                group=f"page-{para.page}", group_label=f"Page {para.page}" if multi else "Image",
                page=para.page if multi else None, kind="titre" if title else "paragraphe",
            ))
        weight = sum(w for _, w in confs)
        confidence = sum(c * w for c, w in confs) / weight if weight else 0.0
        warnings = [Warning_("ocr", f"Texte lu par reconnaissance de caractères (confiance moyenne "
                             f"{confidence:.0f} %) : des erreurs de lecture peuvent produire de faux "
                             "signalements.", "information")]
        if note := ocr.prep_note(preps):
            warnings.append(Warning_("ocr-pretraitement", note, "information"))
        if not segs:
            warnings = [Warning_("ocr-vide", "Aucun texte n’a été reconnu dans cette image.", "bloquant")]
        elif confidence < 75:
            warnings.append(Warning_("ocr-qualite", "La qualité de l’image est faible : de nombreux signalements "
                                     "peuvent provenir d’erreurs de lecture."))
        if total_frames > len(frames):
            warnings.append(Warning_("ocr-limite", f"{total_frames - len(frames)} page(s) au-delà de la limite de "
                                     f"{cfg.max_pages} pages : non analysée(s)."))
        meta = {"pages": total_frames, "pages_ocr": len(frames), "ocr": f"Tesseract {ocr.version()}".strip(),
                "confiance_ocr": round(confidence)}
        return Extraction(segments=segs, warnings=warnings, meta=meta,
                          not_analyzed=["Image elle-même (logos, schémas, mise en page)"])


IMAGE_FORMATS = (
    ImageAdapter("png", "Image PNG (OCR)", (".png",), "image/png"),
    ImageAdapter("jpeg", "Image JPEG (OCR)", (".jpg", ".jpeg"), "image/jpeg"),
    ImageAdapter("tiff", "Image TIFF (OCR)", (".tif", ".tiff"), "image/tiff"),
    ImageAdapter("webp", "Image WebP (OCR)", (".webp",), "image/webp"),
)
