"""OCR : orientation, redressement et contraste corrigés avant la lecture ; surlignage ramené sur l'original."""

import math
from dataclasses import asdict
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageChops

from correcteur.documents import ocr
from correcteur.documents.base import Edit
from correcteur.documents.pdf_adapter import PdfAdapter

FIX = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.skipif(not ocr.available("fra"), reason="Tesseract (fra) non installé")
DPI = 200


def _page() -> Image.Image:
    return pdfium.PdfDocument(str(FIX / "exemple.pdf"))[0].render(scale=DPI / 72).to_pil().convert("L")


def _native() -> list[str]:
    return [s.text for s in PdfAdapter().extract(FIX / "exemple.pdf").segments]


def test_retour_a_l_original_exact():
    """Les coordonnées de l'image traitée reviennent sur l'image d'origine (rotations successives)."""
    img = Image.new("L", (400, 300), 255)
    img.paste(0, (50, 40, 60, 50))  # repère noir
    prep = ocr.Prep()
    a = img.rotate(-90, expand=True, fillcolor=255)
    prep.ops.append((-90, 400, 300, a.width, a.height))
    b = a.rotate(5, expand=True, fillcolor=255)
    prep.ops.append((5, a.width, a.height, b.width, b.height))
    x0, y0, x1, y1 = ImageChops.invert(b).point(lambda v: 255 if v > 128 else 0).getbbox()
    ox, oy = prep.to_original((x0 + x1) / 2, (y0 + y1) / 2)
    assert math.dist((ox, oy), (55, 45)) < 2


@pytest.mark.parametrize(("transform", "expected"), [
    (lambda im: im.rotate(90, expand=True, fillcolor=255), ["pivotée de 90°"]),
    (lambda im: im.rotate(180, expand=True, fillcolor=255), ["pivotée de 180°"]),
    (lambda im: im.rotate(-4, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC), ["redressée de 4,0°"]),
    (lambda im: im.point(lambda v: 120 + v * 50 // 255), ["contraste renforcé"]),
])
def test_page_numerisee_degradee(tmp_path, transform, expected):
    scan = tmp_path / "scan.pdf"
    img = transform(_page())
    img.save(scan, resolution=DPI)
    ex = PdfAdapter().extract(scan)
    assert [s.text for s in ex.segments][2:6] == _native()[2:6]
    note = next(w for w in ex.warnings if w.code == "ocr-pretraitement")
    assert all(e in note.message for e in expected)
    # Surlignage : le rectangle tombe sur de l'encre dans la page telle qu'elle est numérisée.
    seg = ex.segments[1]
    i = seg.text.index("effectués")
    out = tmp_path / "annote.pdf"
    rep = PdfAdapter().apply(scan, {seg.id: [Edit(i, i + 9, "effectué", "s1")]}, out,
                             {s.id: asdict(s) for s in ex.segments})
    assert rep.applied == ["s1"]
    with pikepdf.open(out) as pdf:
        (annot,) = pdf.pages[0].obj.Annots
        x0, y0, x1, y1 = (float(v) for v in annot.Rect)
    k = DPI / 72
    crop = img.crop((int(x0 * k), int(img.height - y1 * k), int(x1 * k), int(img.height - y0 * k)))
    dark = sum(1 for v in crop.tobytes() if v < min(crop.getextrema()[1] - 40, 128))
    assert dark > 0.08 * crop.width * crop.height
    if "pivotée de 90°" in expected:
        assert crop.height > 2 * crop.width  # mot vertical dans la page d'origine
    else:
        assert crop.width > 2 * crop.height


def test_pretraitement_desactivable(tmp_path, monkeypatch):
    scan = tmp_path / "scan.pdf"
    _page().rotate(180, expand=True, fillcolor=255).save(scan, resolution=DPI)
    monkeypatch.setenv("OCR_PRETRAITEMENT", "false")
    ex = PdfAdapter().extract(scan)
    assert not any(w.code == "ocr-pretraitement" for w in ex.warnings)
    assert "Rapport annuel" not in [s.text for s in ex.segments]


def _hybrid(tmp_path: Path, photo: bool = False) -> Path:
    """Page à texte natif dans laquelle est insérée l'image numérisée d'un paragraphe (ou une photo)."""
    from PIL import ImageDraw, ImageFilter, ImageFont

    img = Image.new("L", (1400, 200), 255)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", 44)
    d = ImageDraw.Draw(img)
    if photo:
        img = Image.effect_noise((1400, 200), 60).filter(ImageFilter.GaussianBlur(3))
        ImageDraw.Draw(img).ellipse((300, 20, 700, 180), fill=40)
    else:
        d.text((30, 40), "Les résultat de l'enquête seront publiés", font=font, fill=0)
        d.text((30, 100), "au début du mois prochain.", font=font, fill=0)
    jpg = tmp_path / "zone.jpg"
    img.save(jpg, quality=95)
    pdf = pdfium.PdfDocument(str(FIX / "exemple.pdf"))
    page = pdf[0]
    obj = pdfium.PdfImage.new(pdf)
    obj.load_jpeg(str(jpg), inline=False)
    w, h = 420.0, 60.0
    obj.set_matrix(pdfium.PdfMatrix().scale(w, h).translate(80, 90))
    page.insert_obj(obj)
    page.gen_content()
    out = tmp_path / "hybride.pdf"
    pdf.save(str(out))
    return out


def test_pdf_hybride_image_lue(tmp_path):
    src = _hybrid(tmp_path)
    ex = PdfAdapter().extract(src)
    texts = [s.text for s in ex.segments]
    assert texts[:-1] == _native()  # texte natif inchangé
    assert texts[-1] == "Les résultat de l'enquête seront publiés au début du mois prochain."
    assert any(w.code == "ocr-images" for w in ex.warnings)
    seg = ex.segments[-1]
    out = tmp_path / "annote.pdf"
    rep = PdfAdapter().apply(src, {seg.id: [Edit(4, 12, "résultats", "s1")]}, out,
                             {s.id: asdict(s) for s in ex.segments})
    assert rep.applied == ["s1"]
    with pikepdf.open(out) as pdf:
        (annot,) = pdf.pages[0].obj.Annots
        x0, y0, x1, y1 = (float(v) for v in annot.Rect)
    assert 80 < x0 < x1 < 80 + 420 * 0.5 and 90 + 60 * 0.5 < y0 < y1 < 90 + 60 + 3


def test_pdf_deja_oceriste_non_relu(tmp_path):
    """PDF « interrogeable » (image pleine page + texte invisible) : le texte n'est pas lu deux fois."""
    import shutil
    import subprocess

    img = tmp_path / "page.png"
    _page().save(img, dpi=(DPI, DPI))
    subprocess.run([shutil.which("tesseract"), str(img), str(tmp_path / "ocr"), "-l", "fra", "pdf"],
                   check=True, capture_output=True)
    ex = PdfAdapter().extract(tmp_path / "ocr.pdf")
    texts = [s.text for s in ex.segments]
    assert len(texts) == len(set(texts)) and not any(w.code == "ocr-images" for w in ex.warnings)


def test_pdf_photo_sans_texte(tmp_path):
    ex = PdfAdapter().extract(_hybrid(tmp_path, photo=True))
    assert [s.text for s in ex.segments] == _native() and not any(w.code == "ocr-images" for w in ex.warnings)


def test_pdf_hybride_correction_directe(tmp_path):
    """En correction directe, le texte natif est réécrit et le texte de l'image reste annoté."""
    src = _hybrid(tmp_path)
    ex = PdfAdapter().extract(src)
    img_seg, nat_seg = ex.segments[-1], ex.segments[1]
    i = nat_seg.text.index("effectués")
    out = tmp_path / "direct.pdf"
    rep = PdfAdapter().apply(src, {img_seg.id: [Edit(4, 12, "résultats", "s1")],
                                   nat_seg.id: [Edit(i, i + 9, "effectué", "s2")]}, out,
                             {s.id: asdict(s) for s in ex.segments}, options={"mode": "directe"})
    assert sorted(rep.applied) == ["s1", "s2"]
    texte = pdfium.PdfDocument(str(out))[0].get_textpage().get_text_range()
    assert "ont effectué de" in texte
    with pikepdf.open(out) as pdf:
        assert len(pdf.pages[0].obj.Annots) == 1  # seule la correction dans l'image est annotée
