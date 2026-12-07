"""Texte des images intégrées aux documents bureautiques : lu par OCR, signalé, jamais modifié."""

import io
import json
import os
import subprocess
import sys
import zipfile
from dataclasses import asdict
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from correcteur.documents import ocr
from correcteur.documents.registry import get_adapter
from tests.office_fixtures import make_docx

pytestmark = pytest.mark.skipif(not ocr.available("fra"), reason="Tesseract (fra) non installé")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _png(text: str, size=(1300, 160)) -> bytes:
    img = Image.new("RGB", size, (240, 244, 250))
    ImageDraw.Draw(img).text((30, 50), text, font=ImageFont.truetype(FONT, 46), fill=(20, 20, 60))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _with_media(src: Path, out: Path, media: dict[str, bytes], rels_part: str, rel_ids: dict[str, str]) -> Path:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == rels_part:
                extra = "".join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/'
                                f'2006/relationships/image" Target="{target}"/>' for rid, target in rel_ids.items())
                data = data.replace(b"</Relationships>", extra.encode() + b"</Relationships>")
            zout.writestr(item, data)
        for name, data in media.items():
            zout.writestr(name, data)
    return out


def _docx(tmp_path: Path) -> Path:
    base = make_docx(tmp_path / "base.docx")
    photo = io.BytesIO()
    Image.effect_noise((600, 400), 50).save(photo, format="PNG")
    return _with_media(base, tmp_path / "images.docx",
                       {"word/media/texte1.png": _png("Les participant sont invités à la réunion."),
                        "word/media/image2.png": photo.getvalue(), "word/media/petit.png": _png("x", (60, 20)),
                        "word/media/logo.emf": b"\x01\x00\x00\x00"},
                       "word/_rels/document.xml.rels", {"rIdImg1": "media/texte1.png", "rIdImg2": "media/image2.png"})


def _run(tmp_path, argv) -> int:
    """Sous-processus confiné, comme en production (le confinement ne s'applique pas au processus de test)."""
    r = subprocess.run([sys.executable, "-m", "correcteur.documents.sandbox", *argv], cwd=tmp_path,
                       capture_output=True, text=True, timeout=300, check=False,
                       env={**os.environ, "PYTHONPATH": str(Path(__file__).parent.parent)})
    assert r.returncode == 0, r.stderr
    return r.returncode


def test_docx_images_lues_en_lecture_seule(tmp_path):
    src = _docx(tmp_path)
    assert _run(tmp_path, ["extract", "docx", str(src), str(tmp_path / "ex.json")]) == 0
    ex = json.loads((tmp_path / "ex.json").read_text(encoding="utf-8"))
    imgs = [s for s in ex["segments"] if s["group"] == "images-ocr"]
    assert [s["text"] for s in imgs] == ["Les participant sont invités à la réunion."]  # photo, petite image : écartées
    seg = imgs[0]
    assert seg["editable"] is False and seg["label"] == "Image 1 (corps du document), paragraphe 1"
    assert any(w["code"] == "ocr-images" for w in ex["warnings"])
    assert not any("aucune reconnaissance" in n for n in ex["not_analyzed"])
    # Export : la correction dans l'image est refusée avec son motif, le reste du document est corrigé.
    text_seg = next(s for s in ex["segments"] if s["editable"] and "ortographiée" in s["text"])
    i = text_seg["text"].index("ortographiée")
    edits = {seg["id"]: [{"start": 4, "end": 15, "replacement": "participants", "suggestion_id": "img"}],
             text_seg["id"]: [{"start": i, "end": i + 12, "replacement": "orthographiée", "suggestion_id": "txt"}]}
    (tmp_path / "edits.json").write_text(json.dumps(edits), encoding="utf-8")
    out, rep = tmp_path / "out.docx", tmp_path / "rep.json"
    assert _run(tmp_path, ["apply", "docx", str(src), str(tmp_path / "ex.json"), str(tmp_path / "edits.json"),
                           str(out), str(rep)]) == 0
    report = json.loads(rep.read_text(encoding="utf-8"))
    assert report["applied"] == ["txt"]
    assert report["skipped"] == [{"suggestion_id": "img", "reason": "texte d’une image, à corriger dans l’image "
                                  "d’origine"}]
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert a.read("word/media/texte1.png") == b.read("word/media/texte1.png")


def test_desactivable(tmp_path, monkeypatch):
    src = _docx(tmp_path)
    monkeypatch.setenv("OCR_IMAGES", "false")
    from correcteur.documents.image_text import add_image_text

    ex = get_adapter("docx").extract(src)
    add_image_text(src, ex)
    assert not any(s.group == "images-ocr" for s in ex.segments)
    assert asdict(ex.segments[0])  # extraction intacte
