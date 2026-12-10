"""PDF : reconstitution des paragraphes, éléments répétés, copie annotée, PDF protégés ou numérisés.

Fixtures : ``exemple.pdf`` (LibreOffice, une page) et ``exemple-long.pdf`` (Chromium, trois pages,
texte justifié avec césure automatique, en-tête et pied de page « Page n sur 3 »).
"""

import time
from dataclasses import asdict
from pathlib import Path

import pikepdf
import pytest
from fastapi.testclient import TestClient

from correcteur.config import Settings
from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.pdf_adapter import PdfAdapter
from correcteur.main import create_app

FIX = Path(__file__).parent / "fixtures"
A = PdfAdapter()


def test_paragraphes_reconstitues():
    ex = A.extract(FIX / "exemple.pdf")
    texts = [s.text for s in ex.segments]
    assert texts == [
        "Rapport annuel",
        ("Les agents ont effectués de nombreuses missions pendant l’année. Cette phrase est volontairement "
        "assez longue pour occuper plusieurs lignes dans la page générée afin de tester la reconstitution "
        "des paragraphes, la césure et le repérage des positions."),
        "Deuxième paragraphe court.",
        "• premier élément de liste",
        "• second élément",
        "Un dernier paragraphe avec des fautes : il faut qu’il soit corrigé , et les erreurs signalés.",
    ]
    assert ex.segments[0].kind == "titre" and ex.segments[1].label == "Page 1, paragraphe 2"
    assert ex.segments[1].page == 1 and ex.segments[1].group == "page-1"
    # Le numéro de page seul en pied de page est écarté.
    assert "En-têtes, pieds de page répétés et numéros de page" in ex.not_analyzed


def test_en_tetes_cesures_et_sauts_de_page():
    ex = A.extract(FIX / "exemple-long.pdf")
    texts = [s.text for s in ex.segments]
    assert ex.meta["pages"] == 3
    assert not any("Ministère" in t or "sur 3" in t for t in texts)  # en-tête et pied de page répétés
    assert not any("‐" in t for t in texts)  # césures automatiques recollées
    assert all(not t[0].islower() for t in texts)  # aucun paragraphe coupé par un saut de page
    assert "Premier point de la section 1" in texts and "Second point" in texts
    assert sum("procédures administratives" in t for t in texts) == 14
    assert texts.count("Section 7") == 1


def _edits(ex, pairs):
    edits = {}
    for s in ex.segments:
        for old, new in pairs:
            i = s.text.find(old)
            if i >= 0:
                edits.setdefault(s.id, []).append(Edit(i, i + len(old), new, f"{s.id}:{old}"))
    return edits


def test_copie_annotee(tmp_path):
    src = FIX / "exemple.pdf"
    ex = A.extract(src)
    segs = {s.id: asdict(s) for s in ex.segments}
    edits = _edits(ex, [("effectués", "effectué"), (" ,", ","), ("signalés", "signalées")])
    out = tmp_path / "annote.pdf"
    rep = A.apply(src, edits, out, segs)
    A.verify(out)
    assert len(rep.applied) == 3 and not rep.skipped
    with pikepdf.open(src) as a, pikepdf.open(out) as b:
        assert a.pages[0].obj.Contents.read_bytes() == b.pages[0].obj.Contents.read_bytes()
        annots = list(b.pages[0].obj.Annots)
        assert [str(x.Contents) for x in annots] == [
            "Remplacer « effectués » par « effectué »", "Remplacer «  , » par « , »",
            "Remplacer « signalés » par « signalées »"]
        assert all(x.Subtype == "/Highlight" and len(x.QuadPoints) == 8 and "/AP" in x for x in annots)
    # Le texte extrait de la copie est identique : rien n'a été réécrit.
    assert [s.text for s in A.extract(out).segments] == [s.text for s in ex.segments]


def test_annotation_a_cheval_sur_deux_lignes_et_segment_perime(tmp_path):
    src = FIX / "exemple.pdf"
    ex = A.extract(src)
    segs = {s.id: asdict(s) for s in ex.segments}
    para = ex.segments[1]
    i = para.text.index("est volontairement")
    edits = {para.id: [Edit(i, i + len("est volontairement"), "est vraiment", "x")]}
    segs_perimes = {**segs, "p1-3": {**segs["p1-3"], "text": "autre"}}
    edits["p1-3"] = [Edit(0, 3, "Le", "y")]
    rep = A.apply(src, edits, tmp_path / "o.pdf", segs_perimes)
    assert rep.applied == ["x"] and rep.skipped[0]["suggestion_id"] == "y"
    with pikepdf.open(tmp_path / "o.pdf") as b:
        (annot,) = b.pages[0].obj.Annots
        assert len(annot.QuadPoints) == 16  # deux lignes, deux quadrilatères


def test_pdf_protege(tmp_path):
    restreint = tmp_path / "r.pdf"
    with pikepdf.open(FIX / "exemple.pdf") as pdf:
        pdf.save(restreint, encryption=pikepdf.Encryption(owner="proprio", user="",
                                                          allow=pikepdf.Permissions(modify_annotation=False)))
    ex = A.extract(restreint)
    assert ex.segments and any(w.code == "pdf-protege" for w in ex.warnings)
    with pytest.raises(DocumentError, match="restrictions"):
        A.apply(restreint, {}, tmp_path / "o.pdf", {})
    secret = tmp_path / "s.pdf"
    with pikepdf.open(FIX / "exemple.pdf") as pdf:
        pdf.save(secret, encryption=pikepdf.Encryption(owner="a", user="b"))
    with pytest.raises(DocumentError, match="mot de passe"):
        A.extract(secret)


def test_pdf_sans_texte(tmp_path, monkeypatch):
    pdf = pikepdf.new()
    pdf.add_blank_page()
    pdf.save(tmp_path / "vide.pdf")
    monkeypatch.setenv("OCR_ENABLED", "false")
    ex = A.extract(tmp_path / "vide.pdf")
    assert not ex.segments
    assert ex.warnings[0].code == "pdf-sans-texte" and ex.warnings[0].level == "bloquant"
    assert "n’est pas disponible" in ex.warnings[0].message


def test_parcours_api_pdf(tmp_path):
    s = Settings(languagetool_enabled=False, grammalecte_enabled=False,
                 data_dir=tmp_path / "data", work_dir=tmp_path / "work")
    s.data_dir.mkdir()
    with TestClient(create_app(s)) as c:
        fmt = next(f for f in c.get("/api/v1/config").json()["formats"] if f["id"] == "pdf")
        assert fmt["annotations"] is True
        up = c.post("/api/v1/documents", files={"files": ("Rapport.pdf", (FIX / "exemple.pdf").read_bytes())})
        job = up.json()[0]
        h = {"X-Document-Token": job["token"]}
        for _ in range(100):
            st = c.get(f"/api/v1/documents/{job['id']}", headers=h).json()
            if st["status"] in ("pret", "erreur"):
                break
            time.sleep(0.1)
        assert st["status"] == "pret", st.get("error")
        assert st["annotations"] is True and st["meta"]["pages"] == 1
        dec = [{"segment_id": "p1-2", "suggestion_id": "a", "start": 15, "end": 24, "replacement": "effectué"}]
        exp = c.post(f"/api/v1/documents/{job['id']}/export", headers=h, json={"kind": "document", "decisions": dec})
        assert exp.json()["name"] == "Rapport (annoté).pdf" and exp.json()["applied"] == 1
        pdf = c.get(f"/api/v1/documents/{job['id']}/download/document", headers=h)
        assert pdf.content.startswith(b"%PDF-") and pdf.headers["content-type"] == "application/pdf"


@pytest.mark.parametrize(("l1", "l2", "ocr", "attendu"), [
    ("Un exem-", "ple de texte.", False, "Un exemple de texte."),       # césure par tiret ordinaire
    ("Un porte-", "monnaie vide.", False, "Un porte-monnaie vide."),     # composé attesté : conservé
    ("la contre-", "indication.", True, "la contre-indication."),        # OCR : composé attesté conservé
    ("les procédures adminis-", "tratives.", False, "les procédures administratives."),
    ("un xyzt-", "abcd final.", False, "un xyzt-abcd final."),           # indécidable : texte natif conservé
    ("un xyzt-", "abcd final.", True, "un xyztabcd final."),             # indécidable : OCR recollé
])
def test_tiret_de_fin_de_ligne_tranche_par_le_lexique(l1, l2, ocr, attendu):
    from correcteur.documents.pdf_adapter import Para, _join

    para = Para(page=1)
    _join(para, [(c, i) for i, c in enumerate(l1)], ocr)
    _join(para, [(c, 100 + i) for i, c in enumerate(l2)], ocr)
    assert para.text == attendu


def test_cellules_de_tableau_separees():
    # tableau.pdf : LibreOffice, tableau de 3 colonnes × 4 lignes entre deux paragraphes.
    texts = [s.text for s in A.extract(FIX / "tableau.pdf").segments]
    assert texts[:4] == ["Tableau de répartition des services.", "Service", "Responsable", "Observation"]
    assert "Les usagés sont reçus le matin." in texts and "Madame Durand" in texts
    assert "Le classement est a revoir." in texts
    assert "Ce paragraphe suit le tableau et reste un paragraphe distinct." in texts
    assert not any("Archives" in t and len(t) > len("Archives") for t in texts)
