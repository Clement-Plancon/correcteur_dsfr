"""Registre des adaptateurs documentaires.

Seuls les formats dont l'adaptateur est réellement implémenté et testé figurent
ici (voir docs/FORMAT_SUPPORT.md).
"""

from __future__ import annotations

from .base import Adapter

ADAPTERS: dict[str, Adapter] = {}
IMAGE_IDS = frozenset({"png", "jpeg", "tiff", "webp"})  # formats lus uniquement par OCR


def register(adapter: Adapter) -> None:
    ADAPTERS[adapter.format_id] = adapter


def get_adapter(format_id: str) -> Adapter | None:
    _load()
    return ADAPTERS.get(format_id)


def supported_formats() -> list[dict]:
    _load()
    return [a.describe() for a in ADAPTERS.values()]


_loaded = False


def _load() -> None:
    global _loaded
    if _loaded:
        return
    from .text_adapters import CsvAdapter, MarkdownAdapter, TxtAdapter
    for a in (TxtAdapter(), MarkdownAdapter(), CsvAdapter()):
        register(a)
    try:
        from .docx_adapter import DocxAdapter
        from .pptx_adapter import PptxAdapter
        from .xlsx_adapter import XlsxAdapter
        register(DocxAdapter())
        register(PptxAdapter())
        register(XlsxAdapter())
        from .odf_adapter import OdpAdapter, OdsAdapter, OdtAdapter
        for a in (OdtAdapter(), OdpAdapter(), OdsAdapter()):
            register(a)
        from .html_adapter import HtmlAdapter
        register(HtmlAdapter())
        from .epub_adapter import EpubAdapter
        register(EpubAdapter())
        from .eml_adapter import EmlAdapter
        register(EmlAdapter())
        from .pdf_adapter import PdfAdapter
        register(PdfAdapter())
        from .image_adapter import IMAGE_FORMATS
        for a in IMAGE_FORMATS:
            register(a)
    except ImportError:  # pragma: no cover
        pass
    _loaded = True
