"""Identification du format réel d'un fichier et contrôles de sécurité préalables.

L'extension et le type MIME déclarés par le navigateur ne sont jamais utilisés
pour décider du traitement : seule la structure du fichier compte. L'extension
sert uniquement à départager des formats texte (TXT, Markdown, CSV).
"""

from __future__ import annotations

import codecs
import zipfile
from pathlib import Path, PurePosixPath

from .base import DocumentError

# Limites anti « bombes de décompression ».
MAX_ZIP_ENTRIES = 10_000
MAX_ZIP_UNCOMPRESSED = 500 * 1024 * 1024
MAX_ZIP_RATIO = 150
MAX_ENTRY_UNCOMPRESSED = 200 * 1024 * 1024

OOXML_MAIN = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml": "docx",
    "application/vnd.ms-word.document.macroEnabled.main+xml": "docm",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml": "pptx",
    "application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml": "pptm",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml": "xlsx",
    "application/vnd.ms-excel.sheet.macroEnabled.main+xml": "xlsm",
}
ODF_MIME = {
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.presentation": "odp",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
    "application/epub+zip": "epub",
}


def check_zip(path: Path) -> zipfile.ZipFile:
    """Ouvre une archive ZIP après contrôle des tailles, du ratio et des chemins."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocumentError("Archive corrompue ou illisible.") from exc
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_ENTRIES:
        raise DocumentError("Le document contient un nombre anormal d’éléments.")
    total = 0
    compressed = max(1, path.stat().st_size)
    for i in infos:
        name = PurePosixPath(i.filename.replace("\\", "/"))
        if name.is_absolute() or ".." in name.parts:
            raise DocumentError("Le document contient des chemins internes invalides.")
        if i.file_size > MAX_ENTRY_UNCOMPRESSED:
            raise DocumentError("Un élément du document est anormalement volumineux une fois décompressé.")
        if i.flag_bits & 0x1:
            raise DocumentError("Les documents chiffrés ou protégés par mot de passe ne sont pas pris en charge.")
        total += i.file_size
    if total > MAX_ZIP_UNCOMPRESSED or total / compressed > MAX_ZIP_RATIO:
        raise DocumentError("Taux de compression anormal : le document est refusé par précaution "
                            "(protection contre les bombes de décompression).")
    return zf


def _zip_kind(path: Path) -> str:
    zf = check_zip(path)
    names = set(zf.namelist())
    if "[Content_Types].xml" in names:
        ct = zf.read("[Content_Types].xml").decode("utf-8", "replace")
        for mime, kind in OOXML_MAIN.items():
            if mime in ct:
                return kind
        return "ooxml-inconnu"
    if "mimetype" in names:
        mt = zf.read("mimetype")[:100].decode("ascii", "replace").strip()
        return ODF_MIME.get(mt, "zip")
    return "zip"


def ole_kind(path: Path) -> str:
    """Type d'un document « OLE2 » (anciens formats Office) d'après ses flux racine."""
    import olefile

    try:
        with olefile.OleFileIO(str(path)) as ole:
            roots = {e[0] for e in ole.listdir(streams=True, storages=True) if len(e) == 1}
    except Exception as exc:  # toute anomalie de structure
        raise DocumentError("Document Office ancien endommagé ou illisible.") from exc
    if "EncryptedPackage" in roots or "EncryptionInfo" in roots:
        return "ole-chiffre"
    if "WordDocument" in roots:
        return "doc"
    if "PowerPoint Document" in roots:
        return "ppt"
    if "Workbook" in roots or "Book" in roots:
        return "xls"
    return "ole-inconnu"


def sniff(path: Path, filename: str) -> str:
    """Renvoie un identifiant de format : docx, pptx, xlsx, odt, pdf, txt, md, csv, html, rtf, png…"""
    with path.open("rb") as f:
        head = f.read(8192)
    if not head:
        raise DocumentError("Le fichier est vide.")
    if head.startswith(b"PK\x03\x04"):
        return _zip_kind(path)
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return ole_kind(path)
    if head.startswith(b"{\\rtf"):
        return "rtf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    # Formats texte : le contenu doit être de l'UTF-8 (ou UTF-16 avec BOM) sans octets de contrôle binaires.
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        sample = head.decode("utf-16", "replace")
    else:
        try:
            sample = head.decode("utf-8")
        except UnicodeDecodeError as exc:
            # Coupure possible au milieu d'un caractère multioctet en fin d'échantillon.
            if exc.start < len(head) - 4:
                try:
                    sample = head.decode("cp1252")
                except UnicodeDecodeError:
                    return "binaire"
            else:
                sample = head[:exc.start].decode("utf-8")
    if any(ord(c) < 9 or 13 < ord(c) < 32 for c in sample if c not in "\x0c\x1b"):
        return "binaire"
    ext = Path(filename).suffix.lower()
    low = sample.lstrip().lower()
    if low.startswith(("<!doctype html", "<html")) or ext in {".html", ".htm", ".xhtml"}:
        return "html"
    if ext in {".md", ".markdown"}:
        return "md"
    if ext in {".csv", ".tsv"}:
        return "csv"
    if ext == ".eml" or (low.startswith(("from:", "received:", "return-path:", "mime-version:"))
                         and "\nsubject:" in low):
        return "eml"
    return "txt"


# Octets sans caractère en cp1252 (0x81, 0x8D, 0x8F, 0x90, 0x9D) : lus comme les caractères de
# contrôle C1 de même valeur et réécrits à l'identique, pour que le fichier ressorte inchangé.
_CP1252_UNDEFINED = {0x81, 0x8D, 0x8F, 0x90, 0x9D}


def _cp1252_decode(exc: UnicodeDecodeError):
    b = exc.object[exc.start]
    if b in _CP1252_UNDEFINED:
        return chr(b), exc.start + 1
    raise exc


def _cp1252_encode(exc: UnicodeEncodeError, xml: bool = False):
    out = b""
    for ch in exc.object[exc.start:exc.end]:
        if ord(ch) in _CP1252_UNDEFINED:
            out += bytes([ord(ch)])
        elif xml:
            out += f"&#{ord(ch)};".encode("ascii")
        else:
            raise exc
    return out, exc.end


codecs.register_error("correcteur-cp1252", _cp1252_decode)
codecs.register_error("correcteur-cp1252-enc", _cp1252_encode)
codecs.register_error("correcteur-cp1252-xml", lambda e: _cp1252_encode(e, xml=True))

# Encodages renvoyés par read_text_file : nom → (codec, marque d'ordre des octets).
_BOMS = {"utf-8-sig": ("utf-8", b"\xef\xbb\xbf"), "utf-16-le-bom": ("utf-16-le", b"\xff\xfe"),
         "utf-16-be-bom": ("utf-16-be", b"\xfe\xff")}


def read_text_file(path: Path) -> tuple[str, str]:
    """Lit un fichier texte et renvoie (texte, encodage). Fins de ligne et marque d'ordre des
    octets (BOM) sont conservées : ``encode_text`` réécrit le fichier dans le même encodage."""
    raw = path.read_bytes()
    for name, (codec, bom) in _BOMS.items():
        if raw.startswith(bom):
            try:
                return raw[len(bom):].decode(codec), name
            except UnicodeDecodeError:
                break
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="correcteur-cp1252"), "cp1252"


def encode_text(text: str, enc: str, xml: bool = False) -> bytes:
    """Encode ``text`` dans l'encodage renvoyé par ``read_text_file`` (BOM compris).

    ``xml`` : caractère non représentable écrit en référence numérique (HTML) au lieu d'une erreur.
    """
    if enc in _BOMS:
        codec, bom = _BOMS[enc]
        return bom + text.encode(codec, "xmlcharrefreplace" if xml else "strict")
    if enc == "cp1252":
        return text.encode("cp1252", "correcteur-cp1252-xml" if xml else "correcteur-cp1252-enc")
    return text.encode(enc, "xmlcharrefreplace" if xml else "strict")
