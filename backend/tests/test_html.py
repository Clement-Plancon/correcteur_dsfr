from pathlib import Path

from correcteur.documents.base import Edit
from correcteur.documents.detect import sniff
from correcteur.documents.html_adapter import HtmlAdapter
from correcteur.documents.registry import get_adapter

SRC = Path(__file__).parent / "fixtures" / "exemple.html"
A = HtmlAdapter()


def _apply(tmp_path, edits_by_text, src=SRC):
    ex = A.extract(src)
    by_text = {s.text: s for s in ex.segments}
    edits = {}
    for text, lst in edits_by_text.items():
        seg = by_text[text]
        edits[seg.id] = [Edit(text.index(old), text.index(old) + len(old), repl, f"{old}->{repl}")
                         for old, repl in lst]
    out = tmp_path / "out.html"
    rep = A.apply(src, edits, out, {s.id: {"text": s.text, "meta": s.meta} for s in ex.segments})
    A.verify(out)
    return out, rep


def test_extraction():
    assert sniff(SRC, "x.html") == "html" and get_adapter("html") is not None
    ex = A.extract(SRC)
    seg = {s.text: s for s in ex.segments}
    # Titre de la page ; entités décodées ; espaces normalisés ; ni script, ni style, ni commentaire, ni pre.
    assert list(seg) == ["Rapport anuel", "Bilan de l'année",
                         "Il voit les enfant jouer dans le jardain.\nSeconde ligne avec un eror.",
                         "Les agent ont travailler.", "Tout va bien & c'est fini.", "Service",
                         "Les dépense ont augmenter", "Texte final\xa0: oui", "Texte hors bloc avec une eror."]
    assert seg["Rapport anuel"].label == "Titre de la page"
    assert seg["Les dépense ont augmenter"].label == "Tableau 1, ligne 1, cellule 2"
    assert seg["Texte final\xa0: oui"].label == "Paragraphe 2"
    assert "blocs de code" in ex.not_analyzed


def test_corrections_chirurgicales(tmp_path):
    src = SRC.read_text(encoding="utf-8")
    out, rep = _apply(tmp_path, {
        "Rapport anuel": [("anuel", "annuel")],
        "Bilan de l'année": [("Bilan", "Bilans")],
        "Il voit les enfant jouer dans le jardain.\nSeconde ligne avec un eror.": [
            ("enfant", "enfants"), ("jardain", "jardin"), ("eror", "erreur"), (".\nS", "x")],
        "Tout va bien & c'est fini.": [("fini", "fini & bien <fini>")],
        "Texte hors bloc avec une eror.": [("eror", "erreur")],
    })
    assert len(rep.applied) == 7 and len(rep.skipped) == 1  # le saut de ligne <br> est protégé
    assert any(w.code == "mise_en_forme" for w in rep.warnings)  # « enf » + « <b>ant</b> »
    res = out.read_text(encoding="utf-8")
    expected = (src.replace("Rapport anuel", "Rapport annuel")
                .replace("<h1>Bilan", "<h1>Bilans")
                .replace("les enf<b>ant</b>", "les enfants<b></b>")
                .replace(">jardain<", ">jardin<")
                .replace("ligne avec un eror.", "ligne avec un erreur.")
                .replace("c'est fini.", "c'est fini &amp; bien &lt;fini&gt;.")
                .replace("hors bloc avec une eror.", "hors bloc avec une erreur."))
    assert res == expected  # tout le reste du source est identique (commentaire, script, pre, entités)
    assert "var a = \"les enfant\"" in res and "des fote" in res and "l&#39;ann&eacute;e" in res


def test_insertion_et_entite(tmp_path):
    out, rep = _apply(tmp_path, {"Texte final\xa0: oui": [("oui", "oui !")]})
    assert rep.applied
    assert "Texte final&nbsp;: oui !</p>" in out.read_text(encoding="utf-8")


def test_encodage_conserve(tmp_path):
    p = tmp_path / "latin.html"
    p.write_bytes("<p>Une phrase accentuée avec un eror.</p>".encode("cp1252"))
    out, _rep = _apply(tmp_path, {"Une phrase accentuée avec un eror.": [("eror", "erreur €")]}, src=p)
    assert out.read_bytes() == "<p>Une phrase accentuée avec un erreur €.</p>".encode("cp1252")
