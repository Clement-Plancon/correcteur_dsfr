"""EPUB : chapitres dans l'ordre de lecture, correction ciblée, archive conforme."""

import zipfile
from dataclasses import asdict

import pytest
from lxml import etree

from correcteur.documents.base import DocumentError, Edit
from correcteur.documents.detect import sniff
from correcteur.documents.epub_adapter import EpubAdapter

from .office_fixtures import make_epub

A = EpubAdapter()


def test_detection_et_extraction(tmp_path):
    src = make_epub(tmp_path / "livre.epub")
    assert sniff(src, "livre.epub") == "epub"
    ex = A.extract(src)
    texts = [s.text for s in ex.segments]
    # Ordre de l'épine (la table des matières, hors épine, n'est pas analysée) ; titres de fichier écartés.
    assert texts == ["Le dépard", "Les voyageur sont arrivés au port ; la mer était calme.",
                     "Ils ont pris le bateau & le train.", "Le retour", "Ils sont rentrés le lendemin."]
    assert ex.segments[0].kind == "titre" and ex.segments[0].group_label == "Section 1 (ch1.xhtml)"
    assert ex.segments[3].label.startswith("Section 2")


def test_correction_ciblee(tmp_path):
    src = make_epub(tmp_path / "livre.epub")
    ex = A.extract(src)
    segs = {s.id: asdict(s) for s in ex.segments}
    edits = {}
    for s in ex.segments:
        for old, new in [("dépard", "départ"), ("voyageur sont", "voyageurs sont"), ("lendemin", "lendemain"),
                         ("bateau & le", "bateau <et> le")]:
            i = s.text.find(old)
            if i >= 0:
                edits.setdefault(s.id, []).append(Edit(i, i + len(old), new, old))
    out = tmp_path / "corrige.epub"
    rep = A.apply(src, edits, out, segs)
    A.verify(out)
    assert len(rep.applied) == 4 and not rep.skipped
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        first = b.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        changed = {n for n in a.namelist() if a.read(n) != b.read(n)}
        assert changed == {"OEBPS/ch1.xhtml", "OEBPS/ch2.xhtml"}
        ch1 = b.read("OEBPS/ch1.xhtml").decode()
        # Seuls les caractères corrigés changent : balises, entités et mise en page du source intactes.
        assert ch1 == a.read("OEBPS/ch1.xhtml").decode().replace("dépard", "départ").replace(
            "voyageur sont", "voyageurs sont").replace("bateau &amp; le", "bateau &lt;et&gt; le")
        etree.fromstring(b.read("OEBPS/ch1.xhtml"))  # XHTML toujours bien formé
    assert [s.text for s in A.extract(out).segments][4] == "Ils sont rentrés le lendemain."


def test_epub_avec_drm_refuse(tmp_path):
    enc = ('<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
           'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData><enc:CipherData>'
           '<enc:CipherReference URI="OEBPS/ch1.xhtml"/></enc:CipherData></enc:EncryptedData></encryption>')
    src = make_epub(tmp_path / "drm.epub", {"META-INF/encryption.xml": enc})
    with pytest.raises(DocumentError, match="DRM"):
        A.extract(src)


def test_entites_xml_refusees(tmp_path):
    bomb = '<?xml version="1.0"?><!DOCTYPE html [<!ENTITY a "aaaa">]><html><body><p>&a;</p></body></html>'
    src = make_epub(tmp_path / "x.epub", {"OEBPS/ch2.xhtml": bomb})
    with pytest.raises(DocumentError, match="interdite"):
        A.extract(src)
