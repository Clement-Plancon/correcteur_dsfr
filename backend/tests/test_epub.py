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
    # Titre du livre (métadonnées), puis ordre de l'épine (la table des matières, hors épine, n'est pas
    # analysée) ; titres de fichier écartés.
    assert ex.segments[0].group == "metadonnees" and ex.segments[0].kind == "titre"
    texts = texts[1:]
    assert texts == ["Le dépard", "Les voyageur sont arrivés au port ; la mer était calme.",
                     "Ils ont pris le bateau & le train.", "Le retour", "Ils sont rentrés le lendemin."]
    assert ex.segments[1].kind == "titre" and ex.segments[1].group_label == "Section 1 (ch1.xhtml)"
    assert ex.segments[4].label.startswith("Section 2")
    assert texts[0] != "Récit" and ex.segments[0].text == "Récit"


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
        # La table des matières (nav) reçoit la correction du titre « Le dépard ».
        assert changed == {"OEBPS/ch1.xhtml", "OEBPS/ch2.xhtml", "OEBPS/nav.xhtml"}
        nav = b.read("OEBPS/nav.xhtml").decode()
        assert nav == a.read("OEBPS/nav.xhtml").decode().replace("dépard", "départ")
        ch1 = b.read("OEBPS/ch1.xhtml").decode()
        # Seuls les caractères corrigés changent : balises, entités et mise en page du source intactes.
        assert ch1 == a.read("OEBPS/ch1.xhtml").decode().replace("dépard", "départ").replace(
            "voyageur sont", "voyageurs sont").replace("bateau &amp; le", "bateau &lt;et&gt; le")
        etree.fromstring(b.read("OEBPS/ch1.xhtml"))  # XHTML toujours bien formé
    assert [s.text for s in A.extract(out).segments][5] == "Ils sont rentrés le lendemain."
    assert any(w.code == "epub-toc" for w in rep.warnings)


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


NCX = ("<?xml version='1.0' encoding='UTF-8'?><ncx xmlns='http://www.daisy.org/z3986/2005/ncx/' version='2005-1'>"
       "<docTitle><text>R&#233;cit</text></docTitle><navMap>"
       "<navPoint id='p1'><navLabel><text>  Le dépard </text></navLabel><content src='ch1.xhtml'/></navPoint>"
       "<navPoint id='p2'><navLabel><text>Le dépard, suite</text></navLabel><content src='ch2.xhtml'/></navPoint>"
       "</navMap></ncx>")


def _epub2(tmp_path, desc="Un récit de voyage &amp; de retour."):
    from .office_fixtures import EPUB_OPF
    opf = EPUB_OPF.replace('<item id="css"', '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
                           '<item id="css"').replace("<spine>", '<spine toc="ncx">').replace(
        "</metadata>", f"<dc:description>{desc}</dc:description></metadata>")
    return make_epub(tmp_path / "livre2.epub", {"OEBPS/content.opf": opf, "OEBPS/toc.ncx": NCX})


def test_metadonnees_et_ncx(tmp_path):
    src = _epub2(tmp_path, "Un récit de voyag &amp; de retour.")
    ex = A.extract(src)
    meta = [s for s in ex.segments if s.group == "metadonnees"]
    assert [s.text for s in meta] == ["Récit", "Un récit de voyag & de retour."]
    segs = {s.id: asdict(s) for s in ex.segments}
    edits = {}
    for s in ex.segments:
        for old, new in [("dépard", "départ"), ("voyag &", "voyage &")]:
            i = s.text.find(old)
            if i >= 0:
                edits.setdefault(s.id, []).append(Edit(i, i + len(old), new, old + s.id))
    out = tmp_path / "corrige.epub"
    rep = A.apply(src, edits, out, segs)
    A.verify(out)
    assert not rep.skipped and len(rep.applied) == 2
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
        opf_new = b.read("OEBPS/content.opf").decode()
        assert opf_new == a.read("OEBPS/content.opf").decode().replace("voyag &amp;", "voyage &amp;")
        ncx = b.read("OEBPS/toc.ncx").decode()
        # Entrée identique à l'ancien titre (espaces conservés) corrigée ; entrée rédigée autrement intacte.
        assert "<text>  Le départ </text>" in ncx and "<text>Le dépard, suite</text>" in ncx
        assert "R&#233;cit" in ncx  # le reste du NCX est recopié tel quel
        etree.fromstring(b.read("OEBPS/toc.ncx"))
    texts = [s.text for s in A.extract(out).segments]
    assert "Un récit de voyage & de retour." in texts


def test_metadonnee_modifiee_ignoree(tmp_path):
    src = _epub2(tmp_path)
    ex = A.extract(src)
    seg = next(s for s in ex.segments if s.meta.get("dc") == "description")
    d = asdict(seg)
    d["text"] = "autre texte"
    rep = A.apply(src, {seg.id: [Edit(0, 2, "Une", "x")]}, tmp_path / "o.epub", {seg.id: d})
    assert rep.applied == [] and rep.skipped[0]["suggestion_id"] == "x"
