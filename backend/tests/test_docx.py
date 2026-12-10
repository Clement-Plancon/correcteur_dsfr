import shutil
import subprocess
import zipfile

import pytest

from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.detect import sniff
from correcteur.documents.docx_adapter import DocxAdapter

from .office_fixtures import make_docx

A = DocxAdapter()


def _segs(path):
    ex = A.extract(path)
    return ex, {s.id: s for s in ex.segments}, {s.text: s for s in ex.segments}


def _apply(tmp_path, src, edits_by_text):
    ex, _by_id, by_text = _segs(src)
    edits = {}
    for text, lst in edits_by_text.items():
        seg = by_text[text]
        edits[seg.id] = [Edit(text.index(old) + off, text.index(old) + off + len(frag), repl, f"{old}->{repl}")
                         for old, off, frag, repl in lst]
    out = tmp_path / "out.docx"
    segments = {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments}
    rep = A.apply(src, edits, out, segments)
    A.verify(out)
    return out, rep


def test_detection_et_extraction(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    assert sniff(src, "a.docx") == "docx"
    ex, _, by_text = _segs(src)
    texts = [s.text for s in ex.segments]
    assert "Rapport anuel" in texts
    assert "Les enfant jouent dans le jardin.\tFin." in texts
    assert by_text["Rapport anuel"].kind == "titre"
    # Texte supprimé (suivi des modifications) absent ; texte inséré présent.
    assert "Texte insérré." in texts and not any("suprimé" in t for t in texts)
    # Zone de texte lue une seule fois (copie de compatibilité ignorée).
    assert texts.count("Zone de texte avec un eror.") == 1
    # Tableau localisé.
    assert by_text["Les chat dorment."].label == "Tableau 1, ligne 1, cellule 2"
    # En-tête et note de bas de page.
    groups = {s.group for s in ex.segments}
    assert {"corps", "entetes", "notes"} <= groups
    # Résultat de champ protégé.
    page = next(s for s in ex.segments if s.text.startswith("Page "))
    i = page.text.index("erreurr")
    assert [i, i + len("erreurr")] in page.meta["protected"]
    codes = {w.code for w in ex.warnings}
    assert {"suivi", "revisions"} <= codes
    assert any("images" in n for n in ex.not_analyzed)


def test_correction_a_cheval_sur_deux_runs(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    out, rep = _apply(tmp_path, src, {
        "Les enfant jouent dans le jardin.\tFin.": [("enfant", 0, "enfant", "enfants")],
    })
    assert len(rep.applied) == 1
    # La mise en forme diffère (gras / normal) : avertissement explicite.
    assert any(w.code == "mise_en_forme" for w in rep.warnings)
    _, _, by_text = _segs(out)
    assert "Les enfants jouent dans le jardin.\tFin." in by_text
    xml = zipfile.ZipFile(out).read("word/document.xml").decode()
    assert "<w:b/></w:rPr><w:t>Les enfants</w:t>" in xml
    assert 'w:rsidR="00AB12CD"' in xml  # attributs conservés


def test_insertion_et_corrections_multiples_meme_paragraphe(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    text = "Le sitte officiel est a jour."
    out, rep = _apply(tmp_path, src, {text: [("sitte", 0, "sitte", "site"), (" a ", 1, "a", "à")]})
    assert len(rep.applied) == 2
    _, _, by_text = _segs(out)
    assert "Le site officiel est à jour." in by_text
    xml = zipfile.ZipFile(out).read("word/document.xml").decode()
    assert '<w:hyperlink r:id="rId5"><w:r><w:t>Le site officiel</w:t>' in xml


def test_champ_et_tabulation_jamais_modifies(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    _ex, _, by_text = _segs(src)
    page = next(t for t in by_text if t.startswith("Page "))
    tab = "Les enfant jouent dans le jardin.\tFin."
    _out, rep = _apply(tmp_path, src, {
        page: [("erreurr", 0, "erreurr", "erreur"), ("documment", 0, "documment", "document")],
        tab: [("jardin.\tFin", 0, "jardin.\tFin", "jardin. Fin")],
    })
    assert rep.applied == ["documment->document"]
    reasons = {s["suggestion_id"]: s["reason"] for s in rep.skipped}
    assert "champ" in reasons["erreurr->erreur"]
    assert "non textuel" in reasons["jardin.\tFin->jardin. Fin"]


def test_zone_de_texte_et_copie_de_compatibilite(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    out, _rep = _apply(tmp_path, src, {"Zone de texte avec un eror.": [("eror", 0, "eror", "erreur")]})
    xml = zipfile.ZipFile(out).read("word/document.xml").decode()
    assert xml.count("Zone de texte avec un erreur.") == 2  # Choice et Fallback


def test_parties_non_modifiees_identiques(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    out, _ = _apply(tmp_path, src, {"Les chat dorment.": [("chat", 0, "chat", "chats")]})
    zi, zo = zipfile.ZipFile(src), zipfile.ZipFile(out)
    assert zi.namelist() == zo.namelist()  # même ordre ([Content_Types].xml en premier)
    for n in zi.namelist():
        if n != "word/document.xml":
            assert zi.read(n) == zo.read(n), n
    # Le document modifié ne diffère que par le passage corrigé.
    a = zi.read("word/document.xml").decode()
    b = zo.read("word/document.xml").decode()
    assert b.replace("Les chats dorment.", "Les chat dorment.").replace("\n", "") == a.replace("\n", "")


def test_texte_modifie_entre_analyse_et_export(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    ex = A.extract(src)
    seg = next(s for s in ex.segments if s.text == "Les chat dorment.")
    segments = {s.id: {"text": s.text} for s in ex.segments}
    segments[seg.id]["text"] = "Autre texte."
    rep = A.apply(src, {seg.id: [Edit(4, 8, "chats", "x")]}, tmp_path / "o.docx", segments)
    assert rep.applied == [] and rep.skipped[0]["reason"].startswith("paragraphe introuvable")


def test_xxe_refuse(tmp_path):
    evil = ('<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>')
    src = make_docx(tmp_path / "x.docx", extra={"word/document.xml": evil})
    with pytest.raises(DocumentError):
        A.extract(src)


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_fichier_corrige_ouvert_par_libreoffice(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    out, _ = _apply(tmp_path, src, {"Les chat dorment.": [("chat", 0, "chat", "chats")]})
    res = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                          "--convert-to", "txt:Text", "--outdir", str(tmp_path / "txt"), str(out)],
                         capture_output=True, timeout=120, check=False)
    assert res.returncode == 0
    txt = (tmp_path / "txt" / "out.txt").read_text(encoding="utf-8-sig")
    assert "Les chats dorment." in txt and "Rapport anuel" in txt


def test_espace_apres_numero_de_note_protegee(tmp_path):
    notes = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
             '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
             '<w:footnote w:id="1"><w:p><w:r><w:footnoteRef/></w:r><w:r><w:t xml:space="preserve"> </w:t></w:r>'
             '<w:r><w:t>Une note.</w:t></w:r></w:p></w:footnote></w:footnotes>')
    src = make_docx(tmp_path / "n.docx", extra={"word/footnotes.xml": notes})
    seg = next(s for s in A.extract(src).segments if s.group == "notes")
    assert seg.text == " Une note." and [0, 1] in seg.meta["protected"]


def test_titre_corrige_et_sommaire_mis_a_jour_a_l_ouverture(tmp_path):
    from correcteur.documents.docx_adapter import DocxAdapter

    body = ('<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" '
            '</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>Rapport anuel</w:t></w:r>'
            '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Rapport anuel</w:t></w:r></w:p>')
    src = make_docx(tmp_path / "s.docx", body)
    ex = DocxAdapter().extract(src)
    titre = next(s for s in ex.segments if s.kind == "titre")
    out = tmp_path / "o.docx"
    rep = DocxAdapter().apply(src, {titre.id: [Edit(8, 13, "annuel", "x")]}, out,
                              {s.id: {"text": s.text, "meta": s.meta, "kind": s.kind} for s in ex.segments})
    assert rep.applied == ["x"] and any(w.code == "sommaire" for w in rep.warnings)
    settings = zipfile.ZipFile(out).read("word/settings.xml").decode()
    assert '<w:updateFields w:val="true"/>' in settings and settings.index("trackRevisions") < settings.index(
        "updateFields")
    # Sans sommaire : réglages inchangés.
    src2 = make_docx(tmp_path / "t.docx", body.split("</w:p>", 1)[1])
    ex2 = DocxAdapter().extract(src2)
    t2 = next(s for s in ex2.segments if s.kind == "titre")
    rep2 = DocxAdapter().apply(src2, {t2.id: [Edit(8, 13, "annuel", "y")]}, tmp_path / "o2.docx",
                               {s.id: {"text": s.text, "meta": s.meta} for s in ex2.segments})
    assert not any(w.code == "sommaire" for w in rep2.warnings)
    assert zipfile.ZipFile(src2).read("word/settings.xml") == zipfile.ZipFile(tmp_path / "o2.docx").read(
        "word/settings.xml")
