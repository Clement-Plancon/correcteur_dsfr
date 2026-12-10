import shutil
import subprocess
import zipfile

import pytest

from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.detect import sniff
from correcteur.documents.odf_adapter import OdpAdapter, OdsAdapter, OdtAdapter
from correcteur.documents.registry import get_adapter

from .office_fixtures import ODP_CONTENT, ODS_CONTENT, ODT_CONTENT, ODT_STYLES, _odf_doc, make_odf


def _odt(tmp_path):
    return make_odf(tmp_path / "d.odt", "odt", ODT_CONTENT, ODT_STYLES)


def _apply(adapter, tmp_path, src, edits_by_text, suffix):
    ex = adapter.extract(src)
    by_text = {s.text: s for s in ex.segments}
    edits = {}
    for text, lst in edits_by_text.items():
        seg = by_text[text]
        edits[seg.id] = [Edit(text.index(old), text.index(old) + len(old), repl, f"{old}->{repl}") for old, repl in lst]
    out = tmp_path / f"out.{suffix}"
    rep = adapter.apply(src, edits, out, {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    adapter.verify(out)
    return out, rep


def test_detection(tmp_path):
    for kind, content in (("odt", ODT_CONTENT), ("ods", ODS_CONTENT), ("odp", ODP_CONTENT)):
        p = make_odf(tmp_path / f"x.{kind}", kind, content)
        assert sniff(p, "x.bin") == kind
        assert get_adapter(kind) is not None


def test_odt_extraction(tmp_path):
    ex = OdtAdapter().extract(_odt(tmp_path))
    seg = {s.text: s for s in ex.segments}
    texts = list(seg)
    # Ni index généré, ni texte supprimé (suivi) ; la note et le commentaire sont des segments à part.
    assert not any("\t" in t and "anuel" in t for t in texts) and "Texte suprimé" not in texts
    assert "Sommaire anuel" not in texts
    assert seg["Commentaire avec faute"].label == "Commentaire 1" and seg["Commentaire avec faute"].kind == "note"
    assert seg["Commentaire avec faute"].group == "commentaires"
    assert seg["Il voit les enfant jouer."].kind == "paragraphe"
    assert seg["Une note avec un eror."].label == "Note de bas de page"
    assert seg["Rapport anuel"].kind == "titre"
    assert seg["Les agent ont travailler."].label == "Tableau « Tableau1 », ligne 1, cellule 2"
    assert seg["Ministère des financces"].label == "En-tête"
    # Champ, espaces codés et tabulation protégés.
    assert seg["Page 3 sur  dix\tfin."].meta["protected"] == [[5, 6], [10, 12], [15, 16]]
    # Espaces bruts non normalisés : analysé mais non modifiable.
    assert not seg["Texte\n   mal   normalisé avec une eror."].editable
    codes = {w.code for w in ex.warnings}
    assert {"revisions", "espaces"} <= codes
    assert "commentaires" not in ex.not_analyzed


def test_odt_corrections(tmp_path):
    src = _odt(tmp_path)
    out, rep = _apply(OdtAdapter(), tmp_path, src, {
        "Rapport anuel": [("anuel", "annuel")],
        "Il voit les enfant jouer.": [("enfant", "enfants")],
        "Une note avec un eror.": [("eror", "erreur")],
        "Lien vers le sitte officiel.": [("sitte", "site")],
        "Ministère des financces": [("financces", "finances")],
        "Page 3 sur  dix\tfin.": [("3", "4"), ("  ", " ")],
        "Texte\n   mal   normalisé avec une eror.": [("eror", "erreur")],
        "Fin du documment.": [("documment", "document")],
        "Commentaire avec faute": [("faute", "fautes")],
    }, "odt")
    assert len(rep.applied) == 7
    reasons = sorted(s["reason"] for s in rep.skipped)
    assert len(reasons) == 3 and "paragraphe non modifiable" in reasons
    # « enfant » couvre le texte direct (style P1) et un span (style T1) : avertissement de mise en forme.
    assert any(w.code == "mise_en_forme" for w in rep.warnings)
    texts = [s.text for s in OdtAdapter().extract(out).segments]
    for t in ("Rapport annuel", "Il voit les enfants jouer.", "Une note avec un erreur.",
              "Lien vers le site officiel.", "Ministère des finances", "Fin du document."):
        assert t in texts
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        assert b.namelist()[0] == "mimetype" and b.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert a.read("META-INF/manifest.xml") == b.read("META-INF/manifest.xml")
        content = b.read("content.xml").decode()
    # Table des matières : l'entrée numérotée qui reprend le titre reçoit la correction (numéro de page
    # et tabulation intacts) ; l'entrée rédigée autrement et le titre de l'index restent inchangés.
    assert "1 Rapport annuel<text:tab/>1" in content and "Rapport anuel détaillé<text:tab/>2" in content
    assert "Sommaire anuel" in content and any(w.code == "table-matieres" for w in rep.warnings)
    # Texte supprimé intact ; commentaire corrigé ; note et lien conservés.
    assert "Texte suprimé" in content and "Commentaire avec fautes" in content
    assert '<text:note-citation>1</text:note-citation>' in content and 'xlink:href="https://exemple.fr"' in content


def test_ods(tmp_path):
    src = make_odf(tmp_path / "c.ods", "ods", ODS_CONTENT)
    ex = OdsAdapter().extract(src)
    # Ni nombre, ni sigle, ni formule ; la cellule répétée 2 × 2 donne quatre cellules distinctes.
    assert [s.text for s in ex.segments] == ["Libellé"] + ["Les agent sont satisfait"] * 4 + \
        ["Ligne une", "Ligne deuxx"]
    rep_cells = [s for s in ex.segments if s.text == "Les agent sont satisfait"]
    assert [s.label for s in rep_cells] == [f"Feuille « Synthèse », cellule {c}" for c in ("A2", "B2", "A3", "B3")]
    assert all(s.editable for s in rep_cells)
    seg = {s.text: s for s in ex.segments}
    assert seg["Ligne deuxx"].label == "Feuille « Synthèse », cellule C4"
    a2 = rep_cells[0]
    out = tmp_path / "out.ods"
    rep = OdsAdapter().apply(src, {a2.id: [Edit(4, 9, "agents", "a")],
                                   seg["Ligne deuxx"].id: [Edit(6, 11, "deux", "b")]}, out,
                             {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    OdsAdapter().verify(out)
    assert sorted(rep.applied) == ["a", "b"]
    after = OdsAdapter().extract(out).segments
    # Seule A2 est corrigée ; B2, A3 et B3 gardent leur texte.
    assert [s.text for s in after if "satisfait" in s.text] == ["Les agents sont satisfait"] + \
        ["Les agent sont satisfait"] * 3
    content = zipfile.ZipFile(out).read("content.xml").decode()
    assert "Ligne deux<" in content and "Libellé erreurr" in content
    assert "number-columns-repeated" not in content and "number-rows-repeated" not in content


def test_ods_repetition_massive_non_modifiable(tmp_path):
    body = ('<office:spreadsheet><table:table table:name="F"><table:table-row table:number-rows-repeated="5000">'
            '<table:table-cell office:value-type="string"><text:p>Texte répété</text:p></table:table-cell>'
            '</table:table-row></table:table></office:spreadsheet>')
    src = make_odf(tmp_path / "r.ods", "ods", _odf_doc(body))
    ex = OdsAdapter().extract(src)
    assert len(ex.segments) == 1 and not ex.segments[0].editable
    assert "répétée sur 5000 cellules" in ex.segments[0].label
    assert any(w.code == "partage" for w in ex.warnings)


def test_odp(tmp_path):
    src = make_odf(tmp_path / "p.odp", "odp", ODP_CONTENT)
    ex = OdpAdapter().extract(src)
    seg = {s.text: s for s in ex.segments}
    assert list(seg) == ["Bilan anuel", "Les agent ont travailler.", "Penser a remercier.", "Seconde diapo"]
    assert seg["Bilan anuel"].kind == "titre" and seg["Bilan anuel"].group_label == "Diapositive 1"
    assert seg["Penser a remercier."].label == "Notes de l’orateur, diapositive 1"
    assert seg["Seconde diapo"].label == "Diapositive 2, Forme"
    out, rep = _apply(OdpAdapter(), tmp_path, src, {"Penser a remercier.": [("a", "à")]}, "odp")
    assert rep.applied
    assert "Penser à remercier." in [s.text for s in OdpAdapter().extract(out).segments]


def test_odf_chiffre_refuse(tmp_path):
    p = make_odf(tmp_path / "e.odt", "odt", ODT_CONTENT, extra={"META-INF/manifest.xml": (
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        '<manifest:file-entry manifest:full-path="content.xml"><manifest:encryption-data/></manifest:file-entry>'
        '</manifest:manifest>')})
    with pytest.raises(DocumentError):
        OdtAdapter().extract(p)


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_fichiers_corriges_ouverts_par_libreoffice(tmp_path):
    src = _odt(tmp_path)
    out, _ = _apply(OdtAdapter(), tmp_path, src, {"Rapport anuel": [("anuel", "annuel")]}, "odt")
    res = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                          "--convert-to", "txt:Text", "--outdir", str(tmp_path / "conv"), str(out)],
                         check=False, capture_output=True, timeout=120)
    assert res.returncode == 0
    txt = (tmp_path / "conv" / "out.txt").read_text(encoding="utf-8", errors="replace")
    assert "Rapport annuel" in txt and "Il voit les enfant jouer" in txt


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_classeur_et_presentation_corriges_ouverts_par_libreoffice(tmp_path):
    ods = make_odf(tmp_path / "c.ods", "ods", ODS_CONTENT)
    out_ods, _ = _apply(OdsAdapter(), tmp_path, ods, {"Ligne deuxx": [("deuxx", "deux")]}, "ods")
    odp = make_odf(tmp_path / "p.odp", "odp", ODP_CONTENT)
    out_odp, _ = _apply(OdpAdapter(), tmp_path, odp, {"Bilan anuel": [("anuel", "annuel")]}, "odp")
    for src, target in ((out_ods, "xlsx"), (out_odp, "pptx")):
        res = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                              "--convert-to", target, "--outdir", str(tmp_path / "conv"), str(src)],
                             check=False, capture_output=True, timeout=120)
        assert res.returncode == 0
        assert (tmp_path / "conv" / f"{src.stem}.{target}").stat().st_size > 0


def test_ods_valeurs_pour_la_vue_en_grille(tmp_path):
    ex = OdsAdapter().extract(make_odf(tmp_path / "c.ods", "ods", ODS_CONTENT))
    # Valeur affichée (texte de la cellule) des nombres, sigles et formules.
    assert ex.meta["cellules"] == {"feuille-1": {"B1": "12,5", "C1": "SNCF", "A4": "Libellé erreurr"}}
    assert {s.group for s in ex.segments} == {"feuille-1"}


def test_commentaires_ods_et_odp(tmp_path):
    ods = ('<office:spreadsheet><table:table table:name="F"><table:table-row>'
           '<table:table-cell office:value-type="float" office:value="3"><office:annotation>'
           '<dc:creator>X</dc:creator><text:p>Chifre a vérifier</text:p></office:annotation><text:p>3</text:p>'
           '</table:table-cell></table:table-row></table:table></office:spreadsheet>')
    src = make_odf(tmp_path / "c.ods", "ods", _odf_doc(ods).replace(
        "<office:document-content ", '<office:document-content xmlns:dc="http://purl.org/dc/elements/1.1/" ', 1))
    ex = OdsAdapter().extract(src)
    assert [(s.text, s.label) for s in ex.segments] == [
        ("Chifre a vérifier", "Commentaire 1 (feuille « F », cellule A1)")]
    out, rep = _apply(OdsAdapter(), tmp_path, src, {"Chifre a vérifier": [("Chifre", "Chiffre")]}, "ods")
    assert len(rep.applied) == 1
    assert [s.text for s in OdsAdapter().extract(out).segments] == ["Chiffre a vérifier"]
    odp = ('<office:presentation><draw:page draw:name="p1"/><draw:page draw:name="p2">'
           '<office:annotation><text:p>Revoir le titte</text:p></office:annotation></draw:page>'
           '</office:presentation>')
    src = make_odf(tmp_path / "p.odp", "odp", _odf_doc(odp))
    ex = OdpAdapter().extract(src)
    assert [(s.text, s.label) for s in ex.segments] == [("Revoir le titte", "Commentaire 1 (diapositive 2)")]
