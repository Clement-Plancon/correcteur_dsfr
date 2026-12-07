import shutil
import subprocess
import zipfile

import pytest

from correcteur.documents.base import Edit
from correcteur.documents.detect import sniff
from correcteur.documents.pptx_adapter import PptxAdapter
from correcteur.documents.registry import get_adapter

from .office_fixtures import make_pptx

A = PptxAdapter()


def _apply(tmp_path, src, edits_by_text):
    ex = A.extract(src)
    by_text = {s.text: s for s in ex.segments}
    edits = {}
    for text, lst in edits_by_text.items():
        seg = by_text[text]
        edits[seg.id] = [Edit(text.index(old), text.index(old) + len(old), repl, f"{old}->{repl}") for old, repl in lst]
    out = tmp_path / "out.pptx"
    rep = A.apply(src, edits, out, {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    A.verify(out)
    return out, rep


def test_detection_et_extraction(tmp_path):
    src = make_pptx(tmp_path / "p.pptx")
    assert sniff(src, "x.bin") == "pptx"
    assert get_adapter("pptx") is not None
    ex = A.extract(src)
    texts = [s.text for s in ex.segments]
    # Ordre de la présentation, puis notes ; le numéro de diapositive des notes est ignoré.
    assert texts == ["Rapport anuel", "Il voit les enfant jouer.", "Premiere ligne\nseconde ligne.",
                     "Page 1 sur dix", "Cellule correcte.", "Penser a remercier.", "Diapo cachée"]
    seg = {s.text: s for s in ex.segments}
    assert seg["Rapport anuel"].kind == "titre"
    assert seg["Rapport anuel"].label == "Diapositive 1, Titre 1"
    assert seg["Cellule correcte."].label == "Diapositive 1, tableau"
    assert seg["Penser a remercier."].label == "Notes de l’orateur, diapositive 1"
    assert seg["Diapo cachée"].group_label == "Diapositive 2 (masquée)"
    assert [list(r) for r in seg["Page 1 sur dix"].meta["protected"]] == [[5, 6]]
    assert "graphiques ou SmartArt placés hors des diapositives (modèles, notes)" in ex.not_analyzed
    assert any(w.code == "masquees" for w in ex.warnings)


def test_corrections_runs_saut_de_ligne_et_notes(tmp_path):
    src = make_pptx(tmp_path / "p.pptx")
    out, rep = _apply(tmp_path, src, {
        "Rapport anuel": [("anuel", "annuel")],
        "Il voit les enfant jouer.": [("enfant", "enfants")],
        "Premiere ligne\nseconde ligne.": [("Premiere", "Première")],
        "Penser a remercier.": [("a", "à")],
    })
    assert len(rep.applied) == 4 and not rep.skipped
    # Les runs ne diffèrent que par des attributs sans effet visuel : pas d'avertissement de mise en forme.
    assert not any(w.code == "mise_en_forme" for w in rep.warnings)
    texts = [s.text for s in A.extract(out).segments]
    assert texts[:3] == ["Rapport annuel", "Il voit les enfants jouer.", "Première ligne\nseconde ligne."]
    assert "Penser à remercier." in texts
    with zipfile.ZipFile(out) as z:
        s1 = z.read("ppt/slides/slide1.xml").decode()
    assert "xml:space" not in s1
    assert "<a:br>" in s1 and 'type="slidenum"' in s1


def test_champ_jamais_modifie(tmp_path):
    src = make_pptx(tmp_path / "p.pptx")
    _out, rep = _apply(tmp_path, src, {"Page 1 sur dix": [("1", "2")]})
    assert not rep.applied and rep.skipped


def test_parties_non_modifiees_identiques(tmp_path):
    src = make_pptx(tmp_path / "p.pptx")
    out, _ = _apply(tmp_path, src, {"Diapo cachée": [("cachée", "masquée")]})
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert a.namelist() == b.namelist()
        for n in a.namelist():
            if n != "ppt/slides/slide2.xml":
                assert a.read(n) == b.read(n), n


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_fichier_corrige_ouvert_par_libreoffice(tmp_path):
    src = make_pptx(tmp_path / "p.pptx")
    out, _ = _apply(tmp_path, src, {"Rapport anuel": [("anuel", "annuel")]})
    res = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                          "--convert-to", "odp", "--outdir", str(tmp_path / "conv"), str(out)],
                         check=False, capture_output=True, timeout=120)
    assert res.returncode == 0
    with zipfile.ZipFile(tmp_path / "conv" / "out.odp") as z:
        content = z.read("content.xml").decode()
    assert "Rapport annuel" in content and "Penser a remercier." in content
