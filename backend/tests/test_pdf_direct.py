"""Correction directe du texte des PDF (ADR 0012) : appliquée seulement lorsqu'elle est fiable."""

import ctypes
from dataclasses import asdict
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
from pypdfium2 import raw

from correcteur.documents.base import Edit
from correcteur.documents.pdf_adapter import PdfAdapter

FIX = Path(__file__).parent / "fixtures"
A = PdfAdapter()
DIRECT = {"mode": "directe"}


def _edits(ex, pairs):
    edits = {}
    for s in ex.segments:
        for old, new in pairs:
            i = s.text.find(old)
            if i >= 0:
                edits.setdefault(s.id, []).append(Edit(i, i + len(old), new, old))
    return edits


def _origins(path: Path) -> list[tuple[str, float, float]]:
    doc = pdfium.PdfDocument(str(path))
    tp = doc[0].get_textpage()
    x, y = ctypes.c_double(), ctypes.c_double()
    out = []
    for i in range(tp.count_chars()):
        if not raw.FPDFText_IsGenerated(tp.raw, i):
            raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(x), ctypes.byref(y))
            out.append((chr(raw.FPDFText_GetUnicode(tp.raw, i)), round(x.value, 2), round(y.value, 2)))
    tp.close()
    doc.close()
    return out


def _run(src, pairs, tmp_path):
    ex = A.extract(src)
    out = tmp_path / "corrige.pdf"
    rep = A.apply(src, _edits(ex, pairs), out, {s.id: asdict(s) for s in ex.segments}, options=DIRECT)
    A.verify(out)
    return ex, out, rep


def test_remplacement_direct_et_mise_en_page_conservee(tmp_path):
    src = FIX / "exemple.pdf"
    _ex, out, rep = _run(src, [("effectués", "effectué"), ("nombreuses", "nombreuse"), ("corrigé ,", "corrigé,"),
                              ("Deuxième", "Deuxièmes")], tmp_path)
    assert sorted(rep.applied) == sorted(["effectués", "nombreuses", "corrigé ,", "Deuxième"]) and not rep.skipped
    assert any(w.code == "pdf-directe" and w.message.startswith("4 correction") for w in rep.warnings)
    texts = [s.text for s in A.extract(out).segments]
    assert "Les agents ont effectué de nombreuse missions" in texts[1]
    assert texts[2] == "Deuxièmes paragraphe court." and "soit corrigé, et les erreurs" in texts[-1]
    with pikepdf.open(out) as pdf:
        assert "/Annots" not in pdf.pages[0].obj  # aucune annotation : le texte est corrigé
    # Mêmes lignes ; une ligne dont le texte n'a pas changé garde chaque caractère à sa place exacte.
    def lines(origins):
        out: dict[float, list] = {}
        for c, x, y in origins:
            out.setdefault(y, []).append((c, x))
        return out

    before, after = lines(_origins(src)), lines(_origins(out))
    assert before.keys() == after.keys()
    same = [y for y in before if "".join(c for c, _ in before[y]) == "".join(c for c, _ in after[y])]
    assert len(same) == len(before) - 3  # trois lignes corrigées
    assert all(before[y] == after[y] for y in same)
    # Dans une ligne corrigée, le début (avant le premier passage corrigé) n'a pas bougé.
    y = next(y for y in before if "".join(c for c, _ in before[y]).startswith("Les agents"))
    assert before[y][:15] == after[y][:15]


def test_mode_annotation_par_defaut_inchange(tmp_path):
    src = FIX / "exemple.pdf"
    ex = A.extract(src)
    out = tmp_path / "a.pdf"
    A.apply(src, _edits(ex, [("effectués", "effectué")]), out, {s.id: asdict(s) for s in ex.segments})
    with pikepdf.open(src) as a, pikepdf.open(out) as b:
        assert a.pages[0].obj.Contents.read_bytes() == b.pages[0].obj.Contents.read_bytes()


def test_corrections_non_fiables_annotees(tmp_path):
    src = FIX / "exemple.pdf"
    pairs = [("effectués", "effectué"),
             ("annuel", "anuel"),  # titre : la ligne garderait un blanc visible
             ("missions", "missionsΩ"),  # glyphe absent de la police incorporée
             ("Deuxième paragraphe", "Deuxième très long paragraphe")]  # trop long pour la place
    _ex, out, rep = _run(src, pairs, tmp_path)
    assert len(rep.applied) == 4 and not rep.skipped
    note = next(w.message for w in rep.warnings if w.code == "pdf-annotation")
    assert note.startswith("3 correction") and "caractère absent de la police incorporée" in note
    with pikepdf.open(out) as pdf:
        comments = sorted(str(a.Contents) for a in pdf.pages[0].obj.Annots)
    assert len(comments) == 3 and all("effectués" not in c for c in comments)
    assert "effectué de" in A.extract(out).segments[1].text


def test_insertion_et_police_cid(tmp_path):
    # PDF produit par un navigateur : polices CID (Identity-H) sous-ensembles, texte justifié.
    src = FIX / "navigateur.pdf"
    ex = A.extract(src)
    seg = next(s for s in ex.segments if "réduite l" in s.text)
    i = seg.text.index("réduite") + len("réduite")
    edits = _edits(ex, [("validés", "validé"), ("applicable", "applicables")])
    edits.setdefault(seg.id, []).append(Edit(i, i, "s", "insertion"))
    out = tmp_path / "c.pdf"
    rep = A.apply(src, edits, out, {s.id: asdict(s) for s in ex.segments}, options=DIRECT)
    assert sorted(rep.applied) == ["applicable", "insertion", "validés"]
    assert any(w.code == "pdf-directe" and w.message.startswith("3 correction") for w in rep.warnings)
    text = " ".join(s.text for s in A.extract(out).segments)
    assert "ont validé le budget" in text and "seront réduites l'année" in text and "sont applicables dès" in text


def test_passage_sur_plusieurs_operations_annote(tmp_path):
    # Glyphes placés un à un (une opération par caractère) : aucune réécriture n'est tentée.
    src = FIX / "exemple-long.pdf"
    _ex, out, rep = _run(src, [("engagé", "engagée")], tmp_path)
    assert rep.applied and "plusieurs opérations de texte" in next(
        w.message for w in rep.warnings if w.code == "pdf-annotation")
    with pikepdf.open(src) as a, pikepdf.open(out) as b:
        assert all(pa.obj.Contents.read_bytes() == pb.obj.Contents.read_bytes() for pa, pb in zip(a.pages, b.pages))


def test_api_export_pdf_correction_directe(tmp_path):
    import time

    from fastapi.testclient import TestClient

    from correcteur.config import Settings
    from correcteur.main import create_app

    s = Settings(languagetool_enabled=False, grammalecte_enabled=False,
                 data_dir=tmp_path / "data", work_dir=tmp_path / "work")
    s.data_dir.mkdir()
    with TestClient(create_app(s)) as c:
        up = c.post("/api/v1/documents", files={"files": ("Rapport.pdf", (FIX / "exemple.pdf").read_bytes())})
        job = up.json()[0]
        h = {"X-Document-Token": job["token"]}
        for _ in range(100):
            if c.get(f"/api/v1/documents/{job['id']}", headers=h).json()["status"] in ("pret", "erreur"):
                break
            time.sleep(0.1)
        dec = [{"segment_id": "p1-2", "suggestion_id": "a", "start": 15, "end": 24, "replacement": "effectué"}]
        url = f"/api/v1/documents/{job['id']}/export"
        bad = c.post(url, headers=h, json={"kind": "document", "decisions": dec, "mode_pdf": "autre"})
        assert bad.status_code == 422
        exp = c.post(url, headers=h, json={"kind": "document", "decisions": dec, "mode_pdf": "directe"}).json()
        assert exp["name"] == "Rapport (corrigé).pdf" and exp["applied"] == 1
        assert any(w["code"] == "pdf-directe" for w in exp["warnings"])
        pdf = tmp_path / "r.pdf"
        pdf.write_bytes(c.get(f"/api/v1/documents/{job['id']}/download/document", headers=h).content)
        assert A.extract(pdf).segments[1].text.startswith("Les agents ont effectué de nombreuses")
