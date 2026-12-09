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
    assert [s.text for s in ex.segments] == [
        "Libellé", "Les agent ont travailler. ", "Un texte en ligne avec un eror.", "Raport final",
        "Les agent ont travailler. ", "Feuille cachée avec une faute: oui"]
    assert seg["Libellé"].label == "Feuille « Synthèse », cellule A1"
    # Chaîne partagée par A2 et B3 : une cellule, un segment.
    partages = [s for s in ex.segments if s.text == "Les agent ont travailler. "]
    assert [s.meta["cell"] for s in partages] == ["A2", "B3"] and all(s.meta["shared"] for s in partages)
    assert len({s.id for s in ex.segments}) == len(ex.segments)
    assert seg["Feuille cachée avec une faute: oui"].group_label == "Feuille « Archives » (masquée)"
    codes = {w.code for w in ex.warnings}
    assert {"masquees", "protection", "partage"} <= codes
    assert "formules et leurs résultats" in ex.not_analyzed


def _cells(out):
    """Texte de chaque cellule (référence de feuille#cellule -> texte) du fichier produit."""
    return {s.id: s.text for s in A.extract(out).segments}


def test_correction_d_une_cellule_a_chaine_partagee_ne_touche_qu_elle(tmp_path):
    src = make_xlsx(tmp_path / "c.xlsx")
    ex = A.extract(src)
    a2 = next(s for s in ex.segments if s.meta["cell"] == "A2")
    out = tmp_path / "out.xlsx"
    rep = A.apply(src, {a2.id: [Edit(4, 9, "agents", "x")]}, out,
                  {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    A.verify(out)
    assert rep.applied == ["x"]
    cells = _cells(out)
    assert cells["xl/worksheets/sheet1.xml#A2"] == "Les agents ont travailler. "
    assert cells["xl/worksheets/sheet1.xml#B3"] == "Les agent ont travailler. "  # inchangée
    with zipfile.ZipFile(out) as z:
        sst = z.read("xl/sharedStrings.xml").decode()
        s1 = z.read("xl/worksheets/sheet1.xml").decode()
    assert 'uniqueCount="7"' in sst
    assert '<c r="A2" t="s"><v>6</v></c>' in s1 and '<c r="B3" t="s"><v>1</v></c>' in s1


def test_corrections_differentes_sur_deux_cellules_partagees(tmp_path):
    src = make_xlsx(tmp_path / "c.xlsx")
    ex = A.extract(src)
    a2, b3 = (next(s for s in ex.segments if s.meta["cell"] == c) for c in ("A2", "B3"))
    out = tmp_path / "out.xlsx"
    rep = A.apply(src, {a2.id: [Edit(4, 9, "agents", "a")], b3.id: [Edit(14, 24, "travaillé", "b")]}, out,
                  {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    assert sorted(rep.applied) == ["a", "b"]
    cells = _cells(out)
    assert cells["xl/worksheets/sheet1.xml#A2"] == "Les agents ont travailler. "
    assert cells["xl/worksheets/sheet1.xml#B3"] == "Les agent ont travaillé. "
    with zipfile.ZipFile(out) as z:  # la formule B2 garde son résultat calculé d'origine
        assert '<f>A2&amp;"x"</f><v>Les agent x</v>' in z.read("xl/worksheets/sheet1.xml").decode()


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
    assert "Les agent ont travailler. " in texts  # B3 non corrigée : elle n'était pas visée
    assert "Un texte en ligne avec un erreur." in texts
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert a.namelist() == b.namelist()
        # La formule et son résultat ne changent pas ; la feuille 2 est intacte.
        assert a.read("xl/worksheets/sheet2.xml") == b.read("xl/worksheets/sheet2.xml")
        s1 = b.read("xl/worksheets/sheet1.xml").decode()
        assert "<f>A2&amp;\"x\"</f><v>Les agent x</v>" in s1
        sst = b.read("xl/sharedStrings.xml").decode()
    assert 'xml:space="preserve">Les agent ont travailler. </t>' in sst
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


def test_valeurs_pour_la_vue_en_grille(tmp_path):
    ex = XlsxAdapter().extract(make_xlsx(tmp_path / "a.xlsx"))
    vals = ex.meta["cellules"]
    # Sigle, nombre et formule (valeur enregistrée) ; les cellules analysées n'y figurent pas.
    assert vals["feuille-1"] == {"B1": "SNCF", "C1": "12.5", "B2": "Les agent x"}
    assert set(vals) == {"feuille-1", "feuille-2"}


R_ = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
COMMENTS1 = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><authors><author>Agent</author>'
    '</authors><commentList>'
    '<comment ref="B2" authorId="0"><text><r><rPr><b/></rPr><t>Agent:</t></r>'
    '<r><t xml:space="preserve">\nMontant a vérifier avant envoie.</t></r></text></comment>'
    '<comment ref="C3" authorId="0"><text><t>[Threaded comment]\n\nYour version of Excel allows you to read '
    'this threaded comment.\n\nComment:\n    Les chifres sont provisoires.</t></text></comment>'
    '</commentList></comments>')
THREADED1 = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<ThreadedComments xmlns="http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments">'
    '<threadedComment ref="C3" id="{1}" personId="{9}"><text>Les chifres sont provisoires.</text>'
    '</threadedComment><threadedComment ref="C3" id="{2}" parentId="{1}" personId="{9}">'
    '<text>Daccord.</text></threadedComment></ThreadedComments>')
SHEET1_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{R_}comments" Target="../comments1.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.microsoft.com/office/2017/10/relationships/threadedComment" '
    'Target="../threadedComments/threadedComment1.xml"/></Relationships>')


def test_commentaires_et_notes(tmp_path):
    src = make_xlsx(tmp_path / "c.xlsx", {"xl/comments1.xml": COMMENTS1,
                                          "xl/threadedComments/threadedComment1.xml": THREADED1,
                                          "xl/worksheets/_rels/sheet1.xml.rels": SHEET1_RELS})
    ex = A.extract(src)
    notes = [s for s in ex.segments if s.group == "commentaires"]
    # Note classique (auteur protégé), commentaire en fil et sa réponse ; la copie de compatibilité
    # du commentaire en fil (C3) n'est pas un segment à part.
    assert [(s.text, s.label) for s in notes] == [
        ("Les chifres sont provisoires.", "Commentaire, feuille « Synthèse », cellule C3"),
        ("Daccord.", "Commentaire (réponse), feuille « Synthèse », cellule C3"),
        ("Agent:\nMontant a vérifier avant envoie.", "Note, feuille « Synthèse », cellule B2")]
    assert notes[2].meta["protected"] == [[0, 6]] and "anchor" in notes[2].meta and "cell" not in notes[2].meta
    assert not any("commentaires" in n for n in ex.not_analyzed)
    out, rep = _apply(tmp_path, src, {
        "Les chifres sont provisoires.": [("chifres", "chiffres")],
        "Agent:\nMontant a vérifier avant envoie.": [("envoie", "envoi"), ("Agent", "Agents")],
    })
    assert sorted(rep.applied) == ["chifres->chiffres", "envoie->envoi"]
    assert rep.skipped[0]["suggestion_id"] == "Agent->Agents"
    with zipfile.ZipFile(out) as z:
        legacy = z.read("xl/comments1.xml").decode()
        threaded = z.read("xl/threadedComments/threadedComment1.xml").decode()
    assert "<text>Les chiffres sont provisoires.</text>" in threaded
    # Report dans la copie de compatibilité ; auteur intact.
    assert "Comment:\n    Les chiffres sont provisoires." in legacy and "<t>Agent:</t>" in legacy
    assert "avant envoi.</t>" in legacy
