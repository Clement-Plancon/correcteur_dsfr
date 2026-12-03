"""Reconnaissance de caractères (Tesseract) : PDF numérisés, images, limites, cache, API.

Les documents « numérisés » sont produits à la volée à partir de ``exemple.pdf`` (rendu en
image), ce qui permet de comparer le texte reconnu au texte natif.
"""

import time
from dataclasses import asdict
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from correcteur.config import Settings
from correcteur.documents import ocr
from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.image_adapter import IMAGE_FORMATS
from correcteur.documents.pdf_adapter import PdfAdapter
from correcteur.main import create_app

FIX = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.skipif(not ocr.available("fra"), reason="Tesseract (fra) non installé")
PNG = next(a for a in IMAGE_FORMATS if a.format_id == "png")
TIFF = next(a for a in IMAGE_FORMATS if a.format_id == "tiff")


def _scan(tmp_path: Path, dpi: int = 200) -> Image.Image:
    doc = pdfium.PdfDocument(str(FIX / "exemple.pdf"))
    return doc[0].render(scale=dpi / 72).to_pil().convert("L")


def test_pdf_numerise_lu_et_annote(tmp_path):
    img = _scan(tmp_path)
    scan = tmp_path / "scan.pdf"
    img.save(scan, resolution=200)
    native = [s.text for s in PdfAdapter().extract(FIX / "exemple.pdf").segments]
    ex = PdfAdapter().extract(scan)
    assert ex.meta["pages_ocr"] == 1 and ex.warnings[0].code == "ocr"
    texts = [s.text for s in ex.segments]
    assert len(texts) == len(native)
    assert texts[0] == "Rapport annuel" and texts[2] == native[2] and texts[5] == native[5]
    assert texts[3] == "• premier élément de liste"  # puce reconnue comme symbole, normalisée
    # Copie annotée : le surlignage tombe sur le mot (coordonnées du texte natif à ± 3 pt).
    seg = ex.segments[1]
    i = seg.text.index("effectués")
    out = tmp_path / "annote.pdf"
    rep = PdfAdapter().apply(scan, {seg.id: [Edit(i, i + 9, "effectué", "s1")]}, out,
                             {s.id: asdict(s) for s in ex.segments})
    assert rep.applied == ["s1"]
    with pikepdf.open(out) as pdf:
        (annot,) = pdf.pages[0].obj.Annots
        x0, y0, x1, y1 = (float(v) for v in annot.Rect)
    ref = pdfium.PdfDocument(str(FIX / "exemple.pdf"))[0].get_textpage()
    j = ref.get_text_range().index("effectués")
    left, bottom, _, _ = ref.get_charbox(j, loose=True)
    right = ref.get_charbox(j + 8, loose=True)[2]
    assert abs(x0 - left) < 3 and abs(x1 - right) < 3 and y0 - 3 < bottom < y1


def test_cache_ocr_reutilise_a_l_export(tmp_path, monkeypatch):
    scan = tmp_path / "scan.pdf"
    _scan(tmp_path).save(scan, resolution=200)
    monkeypatch.setenv("OCR_CACHE", str(tmp_path / "ocr-cache.json"))
    first = PdfAdapter().extract(scan)
    assert (tmp_path / "ocr-cache.json").is_file()

    def interdit(*a, **k):
        raise AssertionError("OCR relancé malgré le cache")

    monkeypatch.setattr(ocr, "recognize", interdit)
    assert [s.text for s in PdfAdapter().extract(scan).segments] == [s.text for s in first.segments]


def test_image_png_et_tiff_multipage(tmp_path):
    img = _scan(tmp_path)
    png = tmp_path / "page.png"
    img.save(png)
    ex = PNG.extract(png)
    assert ex.segments[1].label == "Paragraphe 2" and ex.segments[1].group_label == "Image"
    assert ex.segments[1].text.startswith("Les agents ont effectués de nombreuses missions")
    assert ex.meta["confiance_ocr"] > 80 and ex.meta["ocr"].startswith("Tesseract")
    tif = tmp_path / "pages.tif"
    img.save(tif, save_all=True, append_images=[img.rotate(0)], compression="tiff_lzw")
    ex = TIFF.extract(tif)
    assert ex.meta["pages"] == 2
    assert {s.group_label for s in ex.segments} == {"Page 1", "Page 2"}
    assert ex.segments[-1].label.startswith("Page 2, paragraphe")


def test_limites_image(tmp_path, monkeypatch):
    huge = tmp_path / "grande.png"
    Image.new("1", (8000, 8000), 1).save(huge)
    with pytest.raises(DocumentError, match="trop grande"):
        PNG.extract(huge)
    bad = tmp_path / "abime.png"
    bad.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
    with pytest.raises(DocumentError, match="endommagée"):
        PNG.extract(bad)
    blank = tmp_path / "blanc.png"
    Image.new("L", (800, 600), 255).save(blank)
    assert PNG.extract(blank).warnings[0].code == "ocr-vide"
    monkeypatch.setenv("OCR_ENABLED", "false")
    with pytest.raises(DocumentError, match="pas disponible"):
        PNG.extract(blank)


def _client(tmp_path, ocr_enabled: bool):
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False, ocr_enabled=ocr_enabled,
                 data_dir=tmp_path / "data", work_dir=tmp_path / "work")
    s.data_dir.mkdir(parents=True)
    return TestClient(create_app(s))


def test_api_images(tmp_path):
    png = tmp_path / "note.png"
    _scan(tmp_path).save(png)
    with _client(tmp_path / "a", False) as c:
        assert not any(f["id"] == "png" for f in c.get("/api/v1/config").json()["formats"])
        r = c.post("/api/v1/documents", files={"files": ("note.png", png.read_bytes())}).json()[0]
        assert r["status"] == "erreur" and "reconnaissance de caractères" in r["error"]
    with _client(tmp_path / "b", True) as c:
        cfg = c.get("/api/v1/config").json()
        assert cfg["features"]["ocr"] is True and any(f["id"] == "png" for f in cfg["formats"])
        job = c.post("/api/v1/documents", files={"files": ("note.png", png.read_bytes())}).json()[0]
        h = {"X-Document-Token": job["token"]}
        for _ in range(200):
            st = c.get(f"/api/v1/documents/{job['id']}", headers=h).json()
            if st["status"] in ("pret", "erreur"):
                break
            time.sleep(0.1)
        assert st["status"] == "pret", st.get("error")
        assert st["reinjection"] is False and st["warnings"][0]["code"] == "ocr"
        exp = c.post(f"/api/v1/documents/{job['id']}/export", headers=h, json={"kind": "texte", "decisions": []})
        assert exp.json()["name"] == "note (texte corrigé).txt"
