"""Adaptateur EPUB (livres numériques EPUB 2 et 3, sans DRM).

Un EPUB est une archive ZIP : ``META-INF/container.xml`` désigne le paquet OPF, dont l'épine
(``spine``) donne l'ordre de lecture des documents XHTML. Chaque document est analysé comme une
page HTML (``html_adapter`` : blocs de texte visible) et corrigé de la même façon, en réécrivant
uniquement les caractères corrigés dans le source ; toutes les autres parties de l'archive (dont
``mimetype``, toujours en tête et non compressé) sont recopiées octet pour octet.

Refusés : EPUB protégés par DRM (documents de contenu chiffrés). Non analysés : métadonnées du
paquet (titre, description), images, scripts.
"""

from __future__ import annotations

import posixpath
from pathlib import Path
from urllib.parse import unquote

from lxml import etree

from .base import Adapter, ApplyReport, DocumentError, Edit, Extraction, Segment, Warning_
from .html_adapter import parse, rewrite
from .package import Package

OPF = "http://www.idpf.org/2007/opf"
CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
ENC = "http://www.w3.org/2001/04/xmlenc#"
XHTML_TYPES = {"application/xhtml+xml", "text/html"}
MAX_PART = 20 * 1024 * 1024
_XML = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False,
                       huge_tree=False, recover=False)


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise DocumentError("Un chapitre du livre n’est pas encodé en UTF-8 ou UTF-16.") from exc


def well_formed(data: bytes) -> bool:
    """Le document XHTML est du XML bien formé (sans charger de DTD ni d'entité)."""
    if b"<!ENTITY" in data:
        return False
    try:
        etree.fromstring(data, _XML)
        return True
    except etree.XMLSyntaxError:
        return False


class EpubAdapter(Adapter):
    format_id = "epub"
    label = "Livre numérique (EPUB)"
    extensions = (".epub",)
    mime = "application/epub+zip"
    reinjection = True
    limitations = (
        "Chapitres lus dans l’ordre de lecture ; seuls les caractères corrigés sont réécrits.",
        "Les EPUB protégés par DRM sont refusés ; métadonnées, images et scripts ne sont pas analysés.",
        ("La table des matières (nav, NCX) n’est pas mise à jour : un titre corrigé y garde son ancienne "
         "forme si elle n’est pas aussi corrigée."),
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _spine(self, pkg: Package) -> tuple[list[tuple[str, bool]], list[str]]:
        """Documents XHTML dans l'ordre de lecture (partie, linéaire) et notes sur le contenu."""
        if not pkg.has("mimetype") or pkg.read("mimetype").strip() != b"application/epub+zip":
            raise DocumentError("Livre numérique invalide (type « mimetype » absent ou incorrect).")
        if not pkg.has("META-INF/container.xml"):
            raise DocumentError("Livre numérique invalide (META-INF/container.xml absent).")
        root = pkg.xml("META-INF/container.xml").getroot()
        rf = root.find(f".//{{{CONTAINER}}}rootfile")
        opf = rf.get("full-path", "") if rf is not None else ""
        if not opf or not pkg.has(opf):
            raise DocumentError("Livre numérique invalide (paquet OPF introuvable).")
        doc = pkg.xml(opf).getroot()
        base = posixpath.dirname(opf)
        items: dict[str, tuple[str, str, str]] = {}
        for it in doc.iter(f"{{{OPF}}}item"):
            href = unquote(it.get("href", "").split("#")[0])
            full = posixpath.normpath(posixpath.join(base, href))
            items[it.get("id", "")] = (full, it.get("media-type", ""), it.get("properties", ""))
        parts: list[tuple[str, bool]] = []
        notes: list[str] = []
        for ref in doc.iter(f"{{{OPF}}}itemref"):
            item = items.get(ref.get("idref", ""))
            if item is None or item[1] not in XHTML_TYPES or not pkg.has(item[0]):
                continue
            if item[0] not in [p for p, _ in parts]:
                parts.append((item[0], ref.get("linear", "yes") != "no"))
        if any(t not in XHTML_TYPES and "image" not in t and "css" not in t and "font" not in t
               for _, t, _ in items.values()):
            notes.append("contenus non XHTML (scripts, médias)")
        if not parts:
            raise DocumentError("Le livre ne contient aucun chapitre lisible.")
        if pkg.has("META-INF/encryption.xml"):
            enc = pkg.xml("META-INF/encryption.xml").getroot()
            locked = set()
            for ref in enc.iter(f"{{{ENC}}}CipherReference"):
                locked.add(posixpath.normpath(unquote(ref.get("URI", ""))))
            if locked & {p for p, _ in parts}:
                raise DocumentError("Ce livre est protégé par des DRM (chapitres chiffrés) : il ne peut pas être "
                                    "analysé.")
            if locked:
                notes.append("polices chiffrées (obfuscation) recopiées sans modification")
        return parts, notes

    def _segments(self, pkg: Package) -> tuple[list[Segment], list[str]]:
        parts, notes = self._spine(pkg)
        segs: list[Segment] = []
        for n, (part, linear) in enumerate(parts, start=1):
            data = pkg.read(part)
            if len(data) > MAX_PART:
                raise DocumentError("Un chapitre du livre est trop volumineux.")
            if b"<!ENTITY" in data:
                raise DocumentError("Le livre contient une déclaration XML interdite (entité).")
            blocks, _ = parse(_decode(data))
            name = posixpath.basename(part)
            glabel = f"Section {n} ({name})" + ("" if linear else ", hors lecture continue")
            for i, b in enumerate(blocks):
                if b.tag == "title" or not b.text.strip():
                    continue  # titre du fichier : non affiché dans le livre
                prot = []
                for k, ch in enumerate(b.chars):
                    if ch.protected:
                        if prot and prot[-1][1] == k:
                            prot[-1][1] = k + 1
                        else:
                            prot.append([k, k + 1])
                kind = "titre" if b.tag in ("h1", "h2", "h3", "h4", "h5", "h6") else "paragraphe"
                segs.append(Segment(
                    id=f"{part}#b{i}", text=b.text, label=f"Section {n}, {b.label}", group=f"section-{n}",
                    group_label=glabel, kind=kind, page=n,
                    meta={"part": part, "index": i, "protected": prot},
                ))
        return segs, notes

    def extract(self, path: Path) -> Extraction:
        with Package(path) as pkg:
            segs, notes = self._segments(pkg)
            parts = {s.meta["part"] for s in segs}
            not_analyzed = ["métadonnées du livre (titre, auteur, description)", "texte des images",
                            "attributs (textes alternatifs, infobulles)"] + notes
            warnings = [Warning_("epub-toc", "La table des matières du livre (nav, NCX) reprend parfois les titres "
                                 "des chapitres : elle n’est pas mise à jour automatiquement.", "information")]
            if pkg.has("META-INF/signatures.xml"):
                warnings.append(Warning_("signature", "Le livre est signé : la signature ne sera plus valide après "
                                         "correction.", "avertissement"))
            return Extraction(segments=segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta={"sections": len(parts)})

    def apply(self, path: Path, edits: dict[str, list[Edit]], out: Path, segments: dict[str, dict]) -> ApplyReport:
        rep = ApplyReport(output_mime=self.mime)
        by_part: dict[str, dict[str, list[Edit]]] = {}
        for sid, lst in edits.items():
            part = segments.get(sid, {}).get("meta", {}).get("part")
            if not part:
                rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable"} for e in lst]
                continue
            by_part.setdefault(part, {})[sid] = lst
        with Package(path) as pkg:
            spine = {p for p, _ in self._spine(pkg)[0]}
            modified: dict[str, bytes] = {}
            for part, part_edits in by_part.items():
                if part not in spine:
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "chapitre introuvable"}
                                    for lst in part_edits.values() for e in lst]
                    continue
                data = pkg.read(part)
                bom = data.startswith(b"\xef\xbb\xbf")
                src = _decode(data)
                sub = ApplyReport()
                text = rewrite(src, part_edits, segments, sub)
                new = (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8", "xmlcharrefreplace")
                if well_formed(data) and not well_formed(new):
                    rep.skipped += [{"suggestion_id": sid, "reason": "le chapitre corrigé ne serait plus du XHTML "
                                     "valide"} for sid in sub.applied]
                    rep.skipped += sub.skipped
                    continue
                rep.applied += sub.applied
                rep.skipped += sub.skipped
                rep.warnings += sub.warnings
                if sub.applied:
                    modified[part] = new
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            self._segments(pkg)
            if pkg.zip.infolist()[0].filename != "mimetype":
                raise DocumentError("Le livre corrigé est invalide (mimetype n’est plus en tête).")
