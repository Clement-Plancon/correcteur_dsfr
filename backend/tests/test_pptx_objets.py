"""PowerPoint : graphiques (titre, étiquettes et classeur incorporé), SmartArt, masques, débordements."""

import shutil
import subprocess
import zipfile
from dataclasses import asdict
from pathlib import Path

import pytest

from correcteur.documents.base import Edit
from correcteur.documents.pptx_adapter import PptxAdapter
from correcteur.documents.xlsx_adapter import XlsxAdapter

SRC = Path(__file__).parent / "fixtures" / "presentation-riche.pptx"
A = PptxAdapter()
BOOK = "ppt/embeddings/Microsoft_Excel_Sheet1.xlsx"
FIXES = [("anuel", "annuel"), ("équipe ont", "équipes ont"), ("dépences", "dépenses"), ("Dépences", "Dépenses"),
         ("Févier", "Février"), ("Servise", "Service"), ("confidenciel", "confidentiel")]


def _edits(ex, pairs):
    edits = {}
    for s in ex.segments:
        for old, new in pairs:
            i = s.text.find(old)
            if i >= 0:
                edits.setdefault(s.id, []).append(Edit(i, i + len(old), new, old))
    return edits


def _apply(src, pairs, out):
    ex = A.extract(src)
    rep = A.apply(src, _edits(ex, pairs), out, {s.id: asdict(s) for s in ex.segments})
    A.verify(out)
    return ex, rep


def test_objets_textuels_extraits():
    ex = A.extract(SRC)
    by_label = {s.label: s for s in ex.segments}
    assert by_label["Diapositive 1, graphique « Chart 3 », titre"].text == "Répartition des dépences"
    assert by_label["Diapositive 1, graphique « Chart 3 », nom de série"].text == "Dépences"
    cats = [s.text for s in ex.segments if s.label.endswith("catégorie")]
    assert cats == ["Janvier", "Févier", "Mars"]
    smart = [s.text for s in ex.segments if "SmartArt" in s.label]
    assert smart == ["Direction générale", "Servise des ressources", "Pôle numérique"]
    master = [s for s in ex.segments if s.group == "modeles"]
    assert [s.text for s in master] == ["Document de travail confidenciel"]
    assert master[0].label == "Masque, Mention"
    # Invites des espaces réservés du masque (« Cliquez pour modifier… ») : jamais proposées.
    assert not any("Cliquez" in s.text or "Click" in s.text for s in ex.segments)
    assert all(s.editable for s in ex.segments)


def test_corrections_dans_tous_les_objets(tmp_path):
    out = tmp_path / "c.pptx"
    _, rep = _apply(SRC, FIXES, out)
    assert len(rep.applied) == len(FIXES) and not rep.skipped and not rep.warnings
    texts = [s.text for s in A.extract(out).segments]
    for _, new in FIXES:
        assert any(new in t for t in texts), new
    with zipfile.ZipFile(SRC) as a, zipfile.ZipFile(out) as b:
        # Le dessin mis en cache du SmartArt affiche le texte corrigé.
        assert "Service des ressources" in b.read("ppt/diagrams/drawing1.xml").decode()
        # Le classeur du graphique est corrigé avec son cache : PowerPoint ne rétablira pas l'ancien texte.
        (tmp_path / "book.xlsx").write_bytes(b.read(BOOK))
        assert [s.text for s in XlsxAdapter().extract(tmp_path / "book.xlsx").segments] == [
            "Dépenses", "Janvier", "Février", "Mars"]
        changed = {n for n in a.namelist() if a.read(n) != b.read(n)}
        assert changed == {"ppt/slides/slide1.xml", "ppt/charts/chart1.xml", BOOK, "ppt/diagrams/data1.xml",
                           "ppt/diagrams/drawing1.xml", "ppt/slideMasters/slideMaster1.xml"}


def _rewrite(src: Path, out: Path, part: str, old: bytes, new: bytes) -> Path:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            zout.writestr(info, data.replace(old, new) if info.filename == part else data)
    return out


def test_cache_du_graphique_different_du_classeur(tmp_path):
    # Cache modifié à la main : la cellule du classeur ne correspond plus, l'étiquette n'est pas corrigée.
    src = _rewrite(SRC, tmp_path / "s.pptx", "ppt/charts/chart1.xml", b"<c:v>F\xc3\xa9vier</c:v>",
                   "<c:v>Févierr</c:v>".encode())
    _, rep = _apply(src, [("Févierr", "Février")], tmp_path / "o.pptx")
    assert not rep.applied and "classeur du graphique" in rep.skipped[0]["reason"]
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(tmp_path / "o.pptx") as b:
        assert a.read("ppt/charts/chart1.xml") == b.read("ppt/charts/chart1.xml")


def test_smartart_dessin_desynchronise(tmp_path):
    src = _rewrite(SRC, tmp_path / "s.pptx", "ppt/diagrams/drawing1.xml", b"Servise", b"Autre")
    _, rep = _apply(src, [("Servise", "Service")], tmp_path / "o.pptx")
    assert not rep.applied and rep.skipped[0]["reason"] == "texte absent du dessin du SmartArt"


def test_debordement_estime(tmp_path):
    # Une lettre de plus : le texte tient toujours sur deux lignes, pas d'alerte.
    _, rep = _apply(SRC, [("équipe ont", "équipes ont")], tmp_path / "a.pptx")
    assert not rep.warnings
    # Une ligne de plus dans une zone de taille fixe : alerte avec l'emplacement.
    _, rep = _apply(SRC, [("progressé", "nettement progressé au cours de l’année")], tmp_path / "b.pptx")
    (w,) = rep.warnings
    assert w.code == "debordement" and "diapositive 1, « Encadré »" in w.message


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_rendu_apres_correction(tmp_path):
    out = tmp_path / "c.pptx"
    _apply(SRC, FIXES, out)
    subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                    "--convert-to", "pdf", "--outdir", str(tmp_path), str(out)],
                   capture_output=True, timeout=180, check=True)
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(tmp_path / "c.pdf"))
    text = " ".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    text = " ".join(text.split())  # retours à la ligne du rendu (largeur des zones) neutralisés
    for word in ("annuel", "dépenses", "Février", "Service des ressources", "confidentiel"):
        assert word in text, word
    assert "Févier" not in text and "Servise" not in text


def test_polices_metriquement_compatibles():
    from PIL import ImageFont

    from correcteur.documents import pptx_objects as po

    assert po.metric_font("Calibri") == "Carlito" and po.metric_font("Times New Roman") == "LiberationSerif"
    assert po.metric_font("Police inconnue") == "LiberationSans"
    carlito = po._font_file("Carlito", False)
    assert carlito and po._font_file("LiberationSans", True)  # polices installées (image de l'API)
    texte = "Les dépenses de fonctionnement ont progressé."
    # Mesure avec la police libre aux mêmes métriques que Calibri ; Calibri est plus étroite qu'Arial.
    assert po._width(texte, 18, "Calibri") == ImageFont.truetype(carlito, 18).getlength(texte)
    assert po._width(texte, 18, "Calibri") < po._width(texte, 18, "Arial") < po._width(texte, 18, "Arial", True)


def test_police_des_paragraphes_resolue_par_le_theme():
    import zipfile as zf

    from correcteur.documents import pptx_objects as po
    from correcteur.documents.package import Package

    with zf.ZipFile(SRC) as z:
        theme = z.read("ppt/theme/theme1.xml").decode()
    with Package(SRC) as pkg:
        root = pkg.xml("ppt/slides/slide1.xml").getroot()
        paras = [para for sp in root.iter(po.q(po.PNS, "sp")) for para in po.shape_paragraphs(pkg, "ppt/slides/slide1.xml", sp)]
    faces = {face for _, _, face, _ in paras}
    # Polices « +mj-lt » / « +mn-lt » remplacées par celles du thème.
    assert faces and not any(f.startswith("+") for f in faces)
    assert all(f in theme for f in faces if f)


def test_commentaires_de_relecture(tmp_path):
    rels_old = b'Target="../charts/chart1.xml"/>'
    rels_new = (b'Target="../charts/chart1.xml"/><Relationship Id="rId8" '
                b'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" '
                b'Target="../comments/comment1.xml"/><Relationship Id="rId9" '
                b'Type="http://schemas.microsoft.com/office/2018/10/relationships/comments" '
                b'Target="../comments/modernComment_1.xml"/>')
    legacy = ('<?xml version="1.0" encoding="UTF-8"?><p:cmLst xmlns:p="http://schemas.openxmlformats.org/'
              'presentationml/2006/main"><p:cm authorId="0" idx="1"><p:pos x="10" y="10"/>'
              '<p:text>Revoir le chifre.</p:text></p:cm></p:cmLst>')
    modern = ('<?xml version="1.0" encoding="UTF-8"?><p188:cmLst xmlns:a="http://schemas.openxmlformats.org/'
              'drawingml/2006/main" xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main">'
              '<p188:cm id="{1}" authorId="{2}"><p188:txBody><a:bodyPr/><a:p><a:r><a:t>Titre a revoir</a:t>'
              '</a:r></a:p></p188:txBody><p188:replyLst><p188:reply id="{3}" authorId="{2}"><p188:txBody>'
              '<a:bodyPr/><a:p><a:r><a:t>Daccord.</a:t></a:r></a:p></p188:txBody></p188:reply></p188:replyLst>'
              '</p188:cm></p188:cmLst>')
    src = _rewrite(SRC, tmp_path / "s.pptx", "ppt/slides/_rels/slide1.xml.rels", rels_old, rels_new)
    with zipfile.ZipFile(src, "a") as z:
        z.writestr("ppt/comments/comment1.xml", legacy)
        z.writestr("ppt/comments/modernComment_1.xml", modern)
    ex = A.extract(src)
    com = [(s.text, s.label, s.kind) for s in ex.segments if s.label.startswith("Commentaire")]
    assert sorted(com) == [("Daccord.", "Commentaire, diapositive 1", "note"),
                           ("Revoir le chifre.", "Commentaire, diapositive 1", "note"),
                           ("Titre a revoir", "Commentaire, diapositive 1", "note")]
    assert "commentaires de relecture" not in ex.not_analyzed
    _, rep = _apply(src, [("chifre", "chiffre"), ("Daccord", "D’accord")], tmp_path / "o.pptx")
    assert sorted(rep.applied) == ["Daccord", "chifre"]
    with zipfile.ZipFile(tmp_path / "o.pptx") as z:
        assert "<p:text>Revoir le chiffre.</p:text>" in z.read("ppt/comments/comment1.xml").decode()
        assert "<a:t>D’accord.</a:t>" in z.read("ppt/comments/modernComment_1.xml").decode()
