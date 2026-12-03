from correcteur.textutil import Utf16Mapper, chunk_text, minimal_edit


def test_utf16_mapper_bmp_only():
    m = Utf16Mapper("élève")
    assert m.to_utf16(3) == 3
    assert m.to_codepoint(3) == 3


def test_utf16_mapper_astral():
    text = "a😀b𝔸c"
    m = Utf16Mapper(text)
    assert [m.to_utf16(i) for i in range(len(text) + 1)] == [0, 1, 3, 4, 6, 7]
    for i in range(len(text) + 1):
        assert m.to_codepoint(m.to_utf16(i)) == i
    assert len(text[:3].encode("utf-16-le")) // 2 == m.to_utf16(3)


def test_minimal_edit():
    assert minimal_edit("Les enfant", "Les enfants") == (10, 0, "s")
    assert minimal_edit("enfant", "enfants") == (6, 0, "s")
    assert minimal_edit("a", "à") == (0, 0, "à")
    assert minimal_edit(" ,", ",") == (0, 1, "")


def test_chunk_text_keeps_paragraphs():
    paras = ["Phrase numéro %d. Une autre phrase ici." % i for i in range(200)]
    text = "\n".join(paras)
    chunks = chunk_text(text, max_chars=1000)
    assert len(chunks) > 1
    assert "".join(c.text for c in chunks) == text
    for c in chunks:
        assert text[c.start:c.start + len(c.text)] == c.text
        assert c.start == 0 or text[c.start - 1] == "\n"


def test_chunk_text_long_paragraph_split_on_sentences():
    text = " ".join("Voici la phrase %d du paragraphe." % i for i in range(300))
    chunks = chunk_text(text, max_chars=500)
    assert "".join(c.text for c in chunks) == text
    for c in chunks[1:]:
        assert text[c.start - 1] == " " and c.text[0] == "V"
