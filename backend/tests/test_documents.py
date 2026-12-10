import zipfile

import pytest

from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.detect import sniff
from correcteur.documents.text_adapters import CsvAdapter, MarkdownAdapter, TxtAdapter


def test_txt_roundtrip_preserves_bytes(tmp_path):
    src = tmp_path / "a.txt"
    raw = "Première ligne avec un fote.\r\nSuite du paragraphe.\r\n\r\nDeuxième paragraphe.\r\n".encode()
    src.write_bytes(raw)
    ad = TxtAdapter()
    ex = ad.extract(src)
    assert len(ex.segments) == 2
    seg = ex.segments[0]
    i = seg.text.index("fote")
    out = tmp_path / "b.txt"
    ad.apply(src, {seg.id: [Edit(i, i + 4, "faute", "x")]}, out, {s.id: s.__dict__ for s in ex.segments})
    assert out.read_bytes() == raw.replace(b"fote", b"faute")


@pytest.mark.parametrize("encode", [
    lambda t: b"\xfe\xff" + t.encode("utf-16-be"),
    lambda t: b"\xff\xfe" + t.encode("utf-16-le"),
    lambda t: b"\xef\xbb\xbf" + t.encode("utf-8"),
    lambda t: t.encode("cp1252") + b"\x81\x9d",  # octets sans caractère en cp1252
])
def test_txt_encodage_conserve(tmp_path, encode):
    src = tmp_path / "a.txt"
    src.write_bytes(encode("Une fote accentuée.\n"))
    ad = TxtAdapter()
    ex = ad.extract(src)
    seg = ex.segments[0]
    i = seg.text.index("fote")
    out = tmp_path / "b.txt"
    ad.apply(src, {seg.id: [Edit(i, i + 4, "faute", "x")]}, out, {s.id: s.__dict__ for s in ex.segments})
    assert out.read_bytes() == encode("Une faute accentuée.\n")


def test_markdown_skips_code_and_protects_links(tmp_path):
    src = tmp_path / "a.md"
    src.write_text("---\ntitre: x\n---\n# Un titre\n\nTexte avec `code` et [lien](http://a.b/c).\n\n"
                   "```\ncode ignoré\n```\n- élément un\n- élément deux\n", encoding="utf-8")
    ex = MarkdownAdapter().extract(src)
    texts = [s.text for s in ex.segments]
    assert "Un titre" in texts
    assert "code ignoré" not in "".join(texts)
    assert "élément un" in texts and "élément deux" in texts
    para = next(s for s in ex.segments if s.text.startswith("Texte"))
    assert len(para.meta["protected"]) == 2


def test_csv_only_text_cells(tmp_path):
    src = tmp_path / "a.csv"
    src.write_text('id;libellé;montant;date\nA12;"Un texte, avec ""guillemets""";12,5;2024-01-02\n', encoding="utf-8")
    ad = CsvAdapter()
    ex = ad.extract(src)
    # Les cellules d'un seul mot sont analysées ; codes, nombres et dates ne le sont pas.
    assert [s.text for s in ex.segments] == ["id", "libellé", "montant", "date", 'Un texte, avec ""guillemets""']
    seg = ex.segments[-1]
    out = tmp_path / "b.csv"
    ad.apply(src, {seg.id: [Edit(0, 2, 'Le "vrai"', "x")]}, out, {s.id: s.__dict__ for s in ex.segments})
    assert '"Le ""vrai"" texte' in out.read_text(encoding="utf-8")


def test_sniff_ignores_extension(tmp_path):
    p = tmp_path / "faux.docx"
    p.write_text("Juste du texte.", encoding="utf-8")
    assert sniff(p, "faux.docx") == "txt"
    p2 = tmp_path / "x.txt"
    p2.write_bytes(b"%PDF-1.7\n...")
    assert sniff(p2, "x.txt") == "pdf"


def test_zip_bomb_refused(tmp_path):
    p = tmp_path / "bomb.docx"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "x")
        z.writestr("word/document.xml", "0" * (100 * 1024 * 1024))
    with pytest.raises(DocumentError):
        sniff(p, "bomb.docx")


def test_zip_path_traversal_refused(tmp_path):
    p = tmp_path / "t.docx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("[Content_Types].xml", "x")
        z.writestr("../../etc/passwd", "x")
    with pytest.raises(DocumentError):
        sniff(p, "t.docx")
