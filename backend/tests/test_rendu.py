"""Fidélité visuelle : le document corrigé, rendu par LibreOffice, ne diffère de l'original
que dans la zone de la correction.

Pour chaque format modifiable, une correction réaliste (ajout d'une lettre à un mot) est
appliquée ; l'original et le résultat sont convertis en PDF puis en images. On vérifie le
nombre de pages et que tous les pixels différents tiennent dans une bande horizontale
étroite autour de la correction (aucun déplacement du reste de la page, aucune mise en
forme perdue ailleurs).
"""

import re
import shutil
import subprocess
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageChops

from correcteur.documents.base import Edit
from correcteur.documents.registry import get_adapter

from .office_fixtures import ODT_CONTENT, ODT_STYLES, make_docx, make_odf, make_pptx, make_xlsx

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")


def _pdf(src: Path, tmp: Path) -> list[Image.Image]:
    out = tmp / f"pdf-{src.stem}"
    subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp}/lo",
                    "--convert-to", "pdf", "--outdir", str(out), str(src)],
                   capture_output=True, timeout=180, check=True)
    doc = pdfium.PdfDocument(str(out / f"{src.stem}.pdf"))
    return [p.render(scale=100 / 72).to_pil().convert("L") for p in doc]


def _fixture(fmt: str, tmp: Path) -> Path:
    if fmt == "docx":
        return make_docx(tmp / "orig.docx")
    if fmt == "pptx":
        return make_pptx(tmp / "orig.pptx")
    if fmt == "xlsx":
        return make_xlsx(tmp / "orig.xlsx")
    if fmt == "odt":
        return make_odf(tmp / "orig.odt", "odt", ODT_CONTENT, ODT_STYLES)
    raise ValueError(fmt)


@pytest.mark.parametrize("fmt", ["docx", "pptx", "xlsx", "odt"])
def test_seule_la_zone_corrigee_change_au_rendu(tmp_path, fmt):
    adapter = get_adapter(fmt)
    src = _fixture(fmt, tmp_path)
    ex = adapter.extract(src)
    # Premier segment visible contenant un mot d'au moins cinq lettres. En ODT, un titre corrigé est
    # aussi reporté dans la table des matières (deuxième zone, vérifiée dans test_odf) : titres écartés.
    seg, m = next((s, m) for s in ex.segments if not s.meta.get("hidden")
                  and not (fmt == "odt" and s.kind == "titre")
                  for m in [re.search(r"\b[a-zé]{5,}\b", s.text)] if m)
    out = tmp_path / f"corrige.{fmt}"
    segments = {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments}
    rep = adapter.apply(src, {seg.id: [Edit(m.start(), m.end(), m.group() + "s", "x")]}, out, segments)
    assert len(rep.applied) == 1
    before, after = _pdf(src, tmp_path), _pdf(out, tmp_path)
    assert len(before) == len(after), "nombre de pages modifié"
    changed_pages = 0
    for a, b in zip(before, after, strict=True):
        assert a.size == b.size
        box = ImageChops.difference(a, b).point(lambda v: 255 if v > 40 else 0).getbbox()
        if box is None:
            continue
        changed_pages += 1
        # Bande de modification : au plus ~4 lignes de texte de hauteur (reflux du paragraphe).
        assert box[3] - box[1] < 0.08 * a.size[1], f"zone modifiée trop étendue : {box} sur {a.size}"
    assert changed_pages == 1, "la correction doit modifier exactement une page"
