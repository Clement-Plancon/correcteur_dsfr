"""Export Word en modifications suivies : chaque correction devient w:del + w:ins."""

import shutil
import subprocess
import zipfile

import pytest
from lxml import etree

from correcteur.documents.base import Edit
from correcteur.documents.docx_adapter import DocxAdapter

from .office_fixtures import make_docx

A = DocxAdapter()
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _apply(tmp_path, src, edits_by_text, nom="suivi.docx"):
    ex = A.extract(src)
    by_text = {s.text: s for s in ex.segments}
    edits = {}
    for text, lst in edits_by_text.items():
        seg = by_text[text]
        edits[seg.id] = [Edit(text.index(old) + off, text.index(old) + off + len(frag), repl, f"{old}->{repl}")
                         for old, off, frag, repl in lst]
    out = tmp_path / nom
    segments = {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments}
    rep = A.apply(src, edits, out, segments, options={"mode": "suivi"})
    A.verify(out)
    return out, rep


def _vues(out):
    """Texte de chaque paragraphe du corps : modifications acceptées, puis refusées."""
    root = etree.fromstring(zipfile.ZipFile(out).read("word/document.xml"))
    acceptees, refusees = [], []
    for p in root.iter(f"{W}p"):
        if p.find(f".//{W}txbxContent") is not None:
            continue
        a, r = [], []
        for el in p.iter(f"{W}t", f"{W}delText", f"{W}tab"):
            dans_del = any(x.tag == f"{W}del" for x in el.iterancestors())
            dans_ins = any(x.tag == f"{W}ins" for x in el.iterancestors())
            c = "\t" if el.tag == f"{W}tab" else (el.text or "")
            if not dans_del:
                a.append(c)
            if not dans_ins:
                r.append(c)
        acceptees.append("".join(a))
        refusees.append("".join(r))
    return acceptees, refusees


def test_correction_a_cheval_sur_deux_runs_en_suivi(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    phrase = "Les enfant jouent dans le jardin.\tFin."
    out, rep = _apply(tmp_path, src, {phrase: [("enfant", 0, "enfant", "enfants"), ("Fin", 0, "Fin", "Fini")]})
    assert len(rep.applied) == 2
    assert any(w.code == "suivi" for w in rep.warnings)
    acceptees, refusees = _vues(out)
    assert "Les enfants jouent dans le jardin.\tFini." in acceptees
    assert phrase in refusees  # refuser toutes les modifications rend le texte d'origine
    # L'extraction suivante lit le texte corrigé (modifications acceptées).
    assert phrase.replace("enfant ", "enfants ").replace("Fin.", "Fini.") in {s.text for s in A.extract(out).segments}
    root = etree.fromstring(zipfile.ZipFile(out).read("word/document.xml"))
    dels = root.findall(f".//{W}del[@{W}author='Correcteur']")
    ins = root.findall(f".//{W}ins[@{W}author='Correcteur']")
    assert [("".join(d.itertext())) for d in dels] == ["enf", "ant", "Fin"]
    assert ["".join(i.itertext()) for i in ins] == ["enfants", "Fini"]
    # Le texte inséré reprend la mise en forme du début du passage (gras).
    assert ins[0].find(f"{W}r/{W}rPr/{W}b") is not None
    # Identifiants uniques et distincts de ceux déjà présents (1 et 2 dans le document d'origine).
    ids = [int(e.get(f"{W}id")) for e in root.iter(f"{W}ins", f"{W}del")]
    assert len(ids) == len(set(ids)) and min(i for i in ids if i > 2) >= 3
    assert all(e.get(f"{W}date", "").endswith("Z") for e in dels + ins)
    # La tabulation reste en place, hors des modifications.
    tab = next(root.iter(f"{W}tab"))
    assert not any(x.tag in (f"{W}del", f"{W}ins") for x in tab.iterancestors())


def test_lien_insertion_et_suppression_pures(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    texte = "Le sitte officiel est a jour."
    out, rep = _apply(tmp_path, src, {texte: [("sitte", 3, "t", ""), (" a ", 1, "a", "à"),
                                              ("officiel", 8, "", " et public")]})
    assert len(rep.applied) == 3
    acceptees, refusees = _vues(out)
    assert "Le site officiel et public est à jour." in acceptees
    assert texte in refusees
    root = etree.fromstring(zipfile.ZipFile(out).read("word/document.xml"))
    lien = next(root.iter(f"{W}hyperlink"))
    assert "".join(lien.itertext()) .startswith("Le sitte officiel")  # la suppression reste dans le lien


def test_champ_calcule_jamais_modifie_en_suivi(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    texte = "Page erreurr du documment."
    out, rep = _apply(tmp_path, src, {texte: [("erreurr", 0, "erreurr", "erreur"),
                                              ("documment", 0, "documment", "document")]})
    assert rep.applied == ["documment->document"]
    assert rep.skipped and "champ" in rep.skipped[0]["reason"]
    acceptees, _ = _vues(out)
    assert "Page erreurr du document." in acceptees


def test_mode_direct_inchange_par_defaut(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    ex = A.extract(src)
    seg = next(s for s in ex.segments if s.text == "Les chat dorment.")
    out = tmp_path / "direct.docx"
    A.apply(src, {seg.id: [Edit(4, 8, "chats", "x")]}, out, {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    xml = zipfile.ZipFile(out).read("word/document.xml").decode()
    assert "Les chats dorment." in xml and "Correcteur" not in xml


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_modifications_suivies_lues_par_libreoffice(tmp_path):
    src = make_docx(tmp_path / "a.docx")
    out, _ = _apply(tmp_path, src, {"Les chat dorment.": [("chat", 0, "chat", "chats")]})
    res = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{tmp_path}/lo",
                          "--convert-to", "odt", "--outdir", str(tmp_path / "odt"), str(out)],
                         capture_output=True, timeout=120, check=False)
    assert res.returncode == 0
    contenu = zipfile.ZipFile(tmp_path / "odt" / "suivi.odt").read("content.xml").decode()
    # LibreOffice reconnaît les modifications : une suppression et une insertion au nom du correcteur.
    assert contenu.count("<text:deletion>") >= 1 and contenu.count("<text:insertion>") >= 1
    assert "Correcteur" in contenu


def test_api_export_docx_modifications_suivies(tmp_path):
    import time

    from fastapi.testclient import TestClient

    from correcteur.config import Settings
    from correcteur.main import create_app

    src = make_docx(tmp_path / "Note.docx")
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False,
                 data_dir=tmp_path / "data", work_dir=tmp_path / "work")
    s.data_dir.mkdir()
    with TestClient(create_app(s)) as c:
        job = c.post("/api/v1/documents", files={"files": ("Note.docx", src.read_bytes())}).json()[0]
        h = {"X-Document-Token": job["token"]}
        for _ in range(100):
            if c.get(f"/api/v1/documents/{job['id']}", headers=h).json()["status"] in ("pret", "erreur"):
                break
            time.sleep(0.1)
        res = c.get(f"/api/v1/documents/{job['id']}/result", headers=h).json()
        seg = next(x for x in res["segments"] if x["text"] == "Les chat dorment.")
        dec = [{"segment_id": seg["id"], "suggestion_id": "a", "start": 4, "end": 8, "replacement": "chats"}]
        url = f"/api/v1/documents/{job['id']}/export"
        assert c.post(url, headers=h, json={"kind": "document", "decisions": dec, "mode_docx": "autre"}).status_code == 422
        exp = c.post(url, headers=h, json={"kind": "document", "decisions": dec, "mode_docx": "suivi"}).json()
        assert exp["name"] == "Note (modifications suivies).docx" and exp["applied"] == 1
        out = tmp_path / "r.docx"
        out.write_bytes(c.get(f"/api/v1/documents/{job['id']}/download/document", headers=h).content)
        acceptees, refusees = _vues(out)
        assert "Les chats dorment." in acceptees and "Les chat dorment." in refusees
