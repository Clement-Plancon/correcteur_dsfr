"""Zones des segments dans un rendu PDF (aperçu fidèle) : PDF natif et rendu LibreOffice."""

import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest

from correcteur.documents.pdf_adapter import PdfAdapter
from correcteur.documents.registry import get_adapter
from correcteur.documents.zones import _normalize, preview_zones, utf16_offsets

from .office_fixtures import ODT_CONTENT, ODT_STYLES, make_docx, make_odf, make_pptx, make_xlsx

FIX = Path(__file__).parent / "fixtures"


def test_positions_utf16():
    assert utf16_offsets("a😀b") == [0, 1, 3, 4]


def test_normalisation_pour_la_recherche():
    norm, pos = _normalize("L’été  arrive !")
    assert norm == "l'été arrive !"
    assert pos[norm.index("arrive")] == 7


def test_zones_du_pdf_natif():
    ex = PdfAdapter().extract(FIX / "exemple.pdf")
    for seg in ex.segments:
        assert seg.boxes, seg.text
        for start, end, page, x0, y0, x1, y1 in seg.boxes:
            assert 0 <= start < end <= len(seg.text.encode("utf-16-le")) // 2
            assert page == 0 and x0 < x1 and y0 < y1
    seg = ex.segments[1]
    i = seg.text.index("effectués")
    word = [b for b in seg.boxes if b[0] <= i < b[1]]
    assert len(word) == 1 and word[0][:2] == [i, i + len("effectués")]
    # Le paragraphe occupe plusieurs lignes : plusieurs ordonnées distinctes.
    assert len({b[4] for b in seg.boxes}) >= 2


def _render(src: Path, tmp: Path) -> Path:
    out = tmp / "rendu"
    subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp}/lo",
                    "--convert-to", "pdf", "--outdir", str(out), str(src)],
                   capture_output=True, timeout=180, check=True)
    return out / f"{src.stem}.pdf"


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
@pytest.mark.parametrize("fmt", ["docx", "pptx", "xlsx", "odt"])
def test_segments_retrouves_dans_le_rendu(tmp_path, fmt):
    src = {"docx": lambda: make_docx(tmp_path / "doc.docx"), "pptx": lambda: make_pptx(tmp_path / "doc.pptx"),
           "xlsx": lambda: make_xlsx(tmp_path / "doc.xlsx"),
           "odt": lambda: make_odf(tmp_path / "doc.odt", "odt", ODT_CONTENT, ODT_STYLES)}[fmt]()
    ex = get_adapter(fmt).extract(src)
    segs = [asdict(s) for s in ex.segments]
    res = preview_zones(_render(src, tmp_path), segs)
    visible = [s for s in segs if not s["meta"].get("hidden") and len(s["text"].strip()) >= 4]
    assert res["pages"] and res["found"] >= 1
    # La plupart des segments visibles sont localisés ; chaque zone couvre un texte du segment.
    assert sum(s["id"] in res["zones"] for s in visible) >= 0.6 * len(visible)
    for sid, zones in res["zones"].items():
        text = next(s["text"] for s in segs if s["id"] == sid)
        for start, end, page, *_ in zones:
            assert 0 <= start < end <= len(text.encode("utf-16-le")) // 2 and 0 <= page < len(res["pages"])
