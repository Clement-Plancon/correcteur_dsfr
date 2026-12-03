import shutil
import subprocess
import zipfile

import pytest

from correcteur.documents.base import Edit
from correcteur.documents.detect import sniff
from correcteur.documents.registry import get_adapter
from correcteur.documents.xlsx_adapter import XlsxAdapter

from .office_fixtures import make_xlsx

A = XlsxAdapter()


def _apply(tmp_path, src, edits_by_text):
    ex = A.extract(src)
    by_text = {s.text: s for s in ex.segments}
    edits = {}
    for text, lst in edits_by_text.items():
        seg = by_text[text]
        edits[seg.id] = [Edit(text.index(old), text.index(old) + len(old), repl, f"{old}->{repl}") for old, repl in lst]
    out = tmp_path / "out.xlsx"
    rep = A.apply(src, edits, out, {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    A.verify(out)
    return out, rep


def test_detection_et_extraction(tmp_path):
    src = make_xlsx(tmp_path / "c.xlsx")
    assert sniff(src, "c.bin") == "xlsx"
    assert get_adapter("xlsx") is not None
    ex = A.extract(src)
    seg = {s.text: s for s in ex.segments}
    # Ordre de lecture ; ni sigle, ni nombre, ni formule, ni chaîne inutilisée, ni phonétique.
    assert list(seg) == ["Libellé", "Les agent ont travailler. ", "Un texte en ligne avec un eror.", "Raport final",
                         "Feuille cachée avec une faute: oui"]
    assert seg["Libellé"].label == "Feuille « Synthèse », cellule A1"
    assert seg["Les agent ont travailler. "].label == "Feuille « Synthèse », cellule A2 (et 1 autre cellule)"
    assert seg["Feuille cachée avec une faute: oui"].group_label == "Feuille « Archives » (masquée)"
    codes = {w.code for w in ex.warnings}
    assert {"masquees", "protection", "partage"} <= codes
    assert "formules et leurs résultats" in ex.not_analyzed


def test_corrections_partagees_enrichies_et_en_ligne(tmp_path):
    src = make_xlsx(tmp_path / "c.xlsx")
    out, rep = _apply(tmp_path, src, {
        "Les agent ont travailler. ": [("agent", "agents"), ("travailler", "travaillé")],
        "Raport final": [("Raport", "Rapport")],
        "Un texte en ligne avec un eror.": [("eror", "erreur")],
    })
    assert len(rep.applied) == 4 and not rep.skipped
    assert not any(w.code == "mise_en_forme" for w in rep.warnings)
    texts = [s.text for s in A.extract(out).segments]
    assert "Les agents ont travaillé. " in texts and "Rapport final" in texts
    assert "Un texte en ligne avec un erreur." in texts
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert a.namelist() == b.namelist()
        # La formule et son résultat ne changent pas ; la feuille 2 est intacte.
        assert a.read("xl/worksheets/sheet2.xml") == b.read("xl/worksheets/sheet2.xml")
        s1 = b.read("xl/worksheets/sheet1.xml").decode()
        assert "<f>A2&amp;\"x\"</f><v>Les agent x</v>" in s1
        sst = b.read("xl/sharedStrings.xml").decode()
    assert 'xml:space="preserve">Les agents ont travaillé. </t>' in sst
    assert "<rPh" in sst and "ラポ" in sst


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_fichier_corrige_ouvert_par_libreoffice(tmp_path):
    src = make_xlsx(tmp_path / "c.xlsx")
    out, _ = _apply(tmp_path, src, {"Raport final": [("Raport", "Rapport")]})
    res = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                          "--convert-to", "csv", "--outdir", str(tmp_path / "conv"), str(out)],
                         check=False, capture_output=True, timeout=120)
    assert res.returncode == 0
    csv = (tmp_path / "conv" / "out.csv").read_text(encoding="utf-8", errors="replace")
    assert "Rapport final" in csv and "Les agent ont travailler." in csv
