"""Tests de sécurité des documents : entités XML, DTD, archives piégées, formats refusés,
contenus actifs, ressources limitées dans le sous-processus isolé.

Chaque cas reproduit une attaque connue et vérifie un refus explicite (message en français,
sans contenu du document) ou l'absence d'effet.
"""

import zipfile
from dataclasses import asdict
from pathlib import Path

import pytest

from correcteur.documents.base import DocumentError
from correcteur.documents.detect import check_zip, sniff
from correcteur.documents.docx_adapter import DocxAdapter
from correcteur.documents.html_adapter import HtmlAdapter
from correcteur.documents.odf_adapter import OdtAdapter
from correcteur.documents.package import parse_xml
from correcteur.documents.xlsx_adapter import XlsxAdapter

from .office_fixtures import make_docx, make_odf, make_xlsx

SECRET = Path("/etc/hostname")

XXE = (b'<?xml version="1.0"?>\n<!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/hostname">]>\n'
       b'<d>&x;</d>')
LAUGHS = (b'<?xml version="1.0"?>\n<!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">'
          b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;">]><l>&c;</l>')


@pytest.mark.parametrize("payload", [XXE, LAUGHS], ids=["entite-externe", "milliard-de-rires"])
def test_dtd_et_entites_refusees(payload):
    with pytest.raises(DocumentError, match="DTD ou entité"):
        parse_xml(payload)


def test_dtd_apres_un_long_commentaire():
    data = b'<?xml version="1.0"?>\n<!--' + b"x" * 5000 + b'-->\n' + XXE.split(b"\n", 1)[1]
    with pytest.raises(DocumentError):
        parse_xml(data)


def test_xxe_en_utf16_sans_effet():
    """Encodé en UTF-16, le motif « <!DOCTYPE » n'apparaît pas en octets : l'analyseur ne doit
    alors ni charger la DTD ni résoudre l'entité."""
    data = XXE.decode().replace('version="1.0"', 'version="1.0" encoding="UTF-16"').encode("utf-16")
    try:
        tree = parse_xml(data)
    except DocumentError:
        return
    text = "".join(tree.getroot().itertext())
    if SECRET.exists() and SECRET.read_text().strip():
        assert SECRET.read_text().strip() not in text


def test_xxe_dans_un_docx(tmp_path):
    body = '<w:p><w:r><w:t>&x;</w:t></w:r></w:p>'
    path = make_docx(tmp_path / "x.docx", body)
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts["word/document.xml"] = (b'<?xml version="1.0"?><!DOCTYPE w:document [<!ENTITY x SYSTEM '
                                  b'"file:///etc/hostname">]>' + parts["word/document.xml"].split(b"?>", 1)[1])
    with zipfile.ZipFile(path, "w") as z:
        for n, d in parts.items():
            z.writestr(n, d)
    with pytest.raises(DocumentError, match="DTD ou entité"):
        DocxAdapter().extract(path)


def test_xxe_dans_un_odt_et_un_xlsx(tmp_path):
    odt = make_odf(tmp_path / "x.odt", "odt",
                   '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/hostname">]><office:document-content/>')
    with pytest.raises(DocumentError):
        OdtAdapter().extract(odt)
    xlsx = make_xlsx(tmp_path / "x.xlsx", {
        "xl/sharedStrings.xml": '<?xml version="1.0"?><!DOCTYPE s [<!ENTITY e SYSTEM "file:///etc/hostname">]>'
                                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                                '<si><t>&e;</t></si></sst>'})
    with pytest.raises(DocumentError):
        XlsxAdapter().extract(xlsx)


def _zip(tmp_path, entries: dict[str, bytes], name="a.docx") -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in entries.items():
            z.writestr(n, d)
    return path


def test_archives_piegees(tmp_path):
    # Taux de compression anormal (bombe de décompression).
    with pytest.raises(DocumentError, match="compression"):
        check_zip(_zip(tmp_path, {"a.xml": b"\0" * (30 * 1024 * 1024)}, "bombe.docx"))
    # Chemins absolus ou remontant l'arborescence.
    for evil in ("../../etc/passwd", "/etc/passwd", "a/../../b"):
        with pytest.raises(DocumentError, match="chemins"):
            check_zip(_zip(tmp_path, {evil: b"x"}, "chemin.docx"))
    # Trop d'éléments.
    many = tmp_path / "nombreux.docx"
    with zipfile.ZipFile(many, "w", zipfile.ZIP_STORED) as z:
        for i in range(10_001):
            z.writestr(f"p/{i}", b"")
    with pytest.raises(DocumentError, match="nombre anormal"):
        check_zip(many)
    # Archive tronquée.
    trunc = tmp_path / "tronque.docx"
    trunc.write_bytes(make_docx(tmp_path / "ok.docx").read_bytes()[:200])
    with pytest.raises(DocumentError):
        check_zip(trunc)


def test_formats_a_macros_et_chiffres_identifies(tmp_path):
    base = make_docx(tmp_path / "m.docx")
    with zipfile.ZipFile(base) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
        b"wordprocessingml.document.main+xml", b"PLACEHOLDER").replace(
        b"application/vnd.openxmlformats-officedocument.PLACEHOLDER",
        b"application/vnd.ms-word.document.macroEnabled.main+xml")
    macro = _zip(tmp_path, parts, "piege.docx")
    assert sniff(macro, "anodin.docx") == "docm"  # l'extension ne trompe pas l'identification
    # Paquet OOXML chiffré : conteneur OLE avec EncryptionInfo / EncryptedPackage.
    ole = tmp_path / "chiffre.docx"
    _write_ole(ole, base)
    assert sniff(ole, "chiffre.docx") == "ole-chiffre"


def _write_ole(path: Path, source: Path) -> None:
    """Chiffre un DOCX par mot de passe (format « Agile » d'Office, conteneur OLE)."""
    from msoffcrypto.format.ooxml import OOXMLFile

    with source.open("rb") as f, path.open("wb") as out:
        OOXMLFile(f).encrypt("motdepasse", out)


def test_html_actif_jamais_analyse_ni_modifie(tmp_path):
    src = ('<!doctype html><html><head><title>Titre</title><script>var s = "fote dans le script";</script>'
           '<style>p::after{content:"fote"}</style></head><body onload="alert(1)">'
           '<p>Une fote visible.</p><iframe srcdoc="fote"></iframe></body></html>')
    p = tmp_path / "a.html"
    p.write_text(src, encoding="utf-8")
    ex = HtmlAdapter().extract(p)
    texts = [s.text for s in ex.segments]
    assert texts == ["Titre", "Une fote visible."]
    seg = next(s for s in ex.segments if s.text.startswith("Une"))
    from correcteur.documents.base import Edit

    out = tmp_path / "b.html"
    HtmlAdapter().apply(p, {seg.id: [Edit(4, 8, "faute", "x")]}, out, {seg.id: asdict(seg)})
    assert out.read_text(encoding="utf-8") == src.replace("Une fote visible", "Une faute visible")


def test_document_texte_binaire_deguise(tmp_path):
    p = tmp_path / "rapport.txt"
    p.write_bytes(b"MZ\x90\x00\x03\x00\x00\x00\x04\x00" + bytes(range(256)))
    assert sniff(p, "rapport.txt") == "binaire"
    p.write_bytes(b"")
    with pytest.raises(DocumentError, match="vide"):
        sniff(p, "vide.txt")


def test_sous_processus_isole_borne_en_memoire(tmp_path):
    """Le sous-processus de traitement a une limite d'espace d'adressage : une allocation
    démesurée échoue au lieu de saturer le serveur."""
    import os
    import subprocess
    import sys

    code = ("from correcteur.documents.sandbox import limit_resources; limit_resources(256, 30, 10, False); "
            "b = bytearray(2 * 1024 ** 3)")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60, check=False,
                       env={"PYTHONPATH": os.pathsep.join(sys.path), "PATH": "/usr/bin:/bin"})
    assert r.returncode != 0 and b"MemoryError" in r.stderr


def test_limites_appliquees_par_le_sous_processus(monkeypatch, tmp_path):
    """Les limites sont appliquées au début du sous-processus (SANDBOX_LIMITES), avant le
    confinement et toute lecture du document (pas de preexec_fn dans l'API multi-fil)."""
    from correcteur.documents import confinement, sandbox

    appels = []
    monkeypatch.setattr(sandbox, "limit_resources", lambda *a, **k: appels.append(("limites", a, k)))
    monkeypatch.setattr(confinement, "apply_from_env", lambda d: appels.append(("confinement",)) or 1)
    monkeypatch.setenv("SANDBOX_LIMITES", "1536,900,300")
    monkeypatch.chdir(tmp_path)
    sandbox.main(["extract", "txt", "absent", "sortie.json"])
    assert appels[0] == ("limites", (1536, 900, 300), {"new_session": False})
    assert appels[1] == ("confinement",)


def test_messages_d_erreur_sans_contenu(tmp_path):
    """Un document invalide produit un message générique : rien du contenu n'y figure."""
    secret = "Identifiant-confidentiel-8472"  # secret-factice (test)
    body = f'<w:p><w:r><w:t>{secret}</w:t></w:r></w:p><w:p>'  # XML mal formé
    path = make_docx(tmp_path / "x.docx", body)
    with pytest.raises(DocumentError) as exc:
        DocxAdapter().extract(path)
    assert secret not in str(exc.value)
