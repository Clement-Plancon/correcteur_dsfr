"""Décisions qui se chevauchent, insertions et positions invalides : mêmes règles pour tous les
formats (``plan_edits``), vérifiées sur la fonction et sur chaque adaptateur."""

import pytest

from correcteur.documents.base import Edit, apply_edits_to_string, plan_edits
from correcteur.documents.registry import get_adapter

from .office_fixtures import ODS_CONTENT, ODT_CONTENT, ODT_STYLES, make_docx, make_odf, make_pptx, make_xlsx


def ids(edits):
    return [e.suggestion_id for e in edits]


def test_regles_de_planification():
    texte = "abcdefghij"
    kept, bad = plan_edits([
        Edit(2, 5, "X", "r1"),
        Edit(4, 6, "Y", "recouvre-r1"),
        Edit(3, 3, ",", "insertion-dans-r1"),
        Edit(2, 2, "<", "insertion-avant-r1"),
        Edit(5, 5, ">", "insertion-apres-r1"),
        Edit(5, 5, ">", "doublon"),
        Edit(5, 5, "!", "deuxieme-insertion-meme-endroit"),
        Edit(8, 7, "", "fin-avant-debut"),
        Edit(9, 11, "", "hors-texte"),
        Edit(-1, 0, "", "negatif"),
        Edit(9, 10, "J", "r2"),
        Edit(7, 9, "", "adjacent-r2"),
    ], len(texte))
    assert sorted(ids(kept)) == sorted(["r1", "insertion-avant-r1", "insertion-apres-r1", "r2", "adjacent-r2"])
    raisons = {b["suggestion_id"]: b["reason"] for b in bad}
    assert raisons == {"recouvre-r1": "chevauchement", "insertion-dans-r1": "chevauchement",
                       "doublon": "doublon", "deuxieme-insertion-meme-endroit": "chevauchement",
                       "fin-avant-debut": "position invalide", "hors-texte": "position invalide",
                       "negatif": "position invalide"}
    out, applied, _ = apply_edits_to_string(texte, [e for e in kept])
    # ab <X> fg | hi supprimé | J
    assert out == "ab<X>fgJ"
    assert len(applied) == 5


def test_la_premiere_decision_l_emporte():
    kept, bad = plan_edits([Edit(0, 3, "B", "b"), Edit(1, 4, "A", "a")], 5)
    assert ids(kept) == ["b"] and bad == [{"suggestion_id": "a", "reason": "chevauchement"}]


def _doc(fmt, tmp):
    return {
        "docx": lambda: make_docx(tmp / "a.docx"),
        "pptx": lambda: make_pptx(tmp / "a.pptx"),
        "xlsx": lambda: make_xlsx(tmp / "a.xlsx"),
        "odt": lambda: make_odf(tmp / "a.odt", "odt", ODT_CONTENT, ODT_STYLES),
        "ods": lambda: make_odf(tmp / "a.ods", "ods", ODS_CONTENT),
        "txt": lambda: _write(tmp / "a.txt", "Les enfant jouent dans le jardin.\n\nSecond paragraphe ici.\n"),
        "md": lambda: _write(tmp / "a.md", "# Titre\n\nLes enfant jouent dans le jardin.\n"),
        "html": lambda: _write(tmp / "a.html", "<html><body><p>Les enfant <b>jouent</b> dans le jardin.</p>"
                                               "</body></html>"),
    }[fmt]()


def _write(p, text):
    p.write_text(text, encoding="utf-8")
    return p


@pytest.mark.parametrize("fmt", ["docx", "pptx", "xlsx", "odt", "ods", "txt", "md", "html"])
def test_adaptateurs_appliquent_les_memes_regles(tmp_path, fmt):
    adapter = get_adapter(fmt)
    src = _doc(fmt, tmp_path)
    ex = adapter.extract(src)
    seg = next(s for s in ex.segments if s.editable and len(s.text) >= 8 and " " in s.text)
    n = len(seg.text)
    edits = [Edit(0, 3, "XYZ", "ok"), Edit(1, 2, "q", "chev"), Edit(5, 5, "§", "ins"), Edit(5, 5, "§", "doublon"),
             Edit(5, 5, "#", "ins2"), Edit(n, n + 4, "", "hors")]
    out = tmp_path / f"out.{fmt}"
    rep = adapter.apply(src, {seg.id: edits}, out, {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    adapter.verify(out)
    assert sorted(rep.applied) == ["ins", "ok"]
    assert {s["suggestion_id"] for s in rep.skipped} == {"chev", "doublon", "ins2", "hors"}
    after = next(s for s in adapter.extract(out).segments if s.id == seg.id)
    attendu = "XYZ" + seg.text[3:5] + "§" + seg.text[5:]
    assert after.text == attendu
