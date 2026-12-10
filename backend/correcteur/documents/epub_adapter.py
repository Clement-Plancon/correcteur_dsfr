"""Adaptateur EPUB (livres numériques EPUB 2 et 3, sans DRM).

Un EPUB est une archive ZIP : ``META-INF/container.xml`` désigne le paquet OPF, dont l'épine
(``spine``) donne l'ordre de lecture des documents XHTML. Chaque document est analysé comme une
page HTML (``html_adapter`` : blocs de texte visible) et corrigé de la même façon, en réécrivant
uniquement les caractères corrigés dans le source ; toutes les autres parties de l'archive (dont
``mimetype``, toujours en tête et non compressé) sont recopiées octet pour octet.

Le titre et la description du livre (métadonnées Dublin Core du paquet OPF) sont analysés et
corrigés en place. Quand un titre de chapitre est corrigé, la même correction est reportée dans la
table des matières (document ``nav`` d'EPUB 3 et ``toc.ncx`` d'EPUB 2) sur les entrées dont le
libellé reprend exactement l'ancien titre.

Refusés : EPUB protégés par DRM (documents de contenu chiffrés). Non analysés : autres
métadonnées (auteur, éditeur…), images, textes alternatifs, scripts.
"""

from __future__ import annotations

import html
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote

from lxml import etree

from .base import (
    Adapter,
    ApplyReport,
    DocumentError,
    Edit,
    Extraction,
    Segment,
    Warning_,
    apply_edits_to_string,
)
from .html_adapter import parse, rewrite
from .package import Package

OPF = "http://www.idpf.org/2007/opf"
CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
ENC = "http://www.w3.org/2001/04/xmlenc#"
XHTML_TYPES = {"application/xhtml+xml", "text/html"}
NCX_TYPE = "application/x-dtbncx+xml"
MAX_PART = 20 * 1024 * 1024
# Métadonnées analysées : élément Dublin Core → (libellé, nature du segment).
META_DC = {"title": ("titre du livre", "titre"), "description": ("description du livre", "paragraphe")}
_META_RE = re.compile(r"<(?P<tag>(?:[\w.-]+:)?(?P<name>title|description))\b(?P<attrs>[^>]*)>(?P<body>[^<]*)</(?P=tag)\s*>")
_NCX_TEXT_RE = re.compile(r"(<(?:[\w.-]+:)?text\b[^>]*>)([^<]*)(</(?:[\w.-]+:)?text\s*>)")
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
        ("Les EPUB protégés par DRM sont refusés ; seuls le titre et la description du livre sont analysés "
         "parmi les métadonnées ; images, textes alternatifs et scripts ne sont pas analysés."),
        ("Table des matières (nav, NCX) : un titre corrigé y est reporté quand l’entrée reprend exactement "
         "l’ancien titre ; une entrée rédigée autrement (abrégée, numérotée) garde sa forme."),
    )

    def detect(self, path: Path, head: bytes) -> bool:  # pragma: no cover
        return False

    def _opf(self, pkg: Package) -> tuple[str, etree._Element, dict[str, tuple[str, str, str]]]:
        """Chemin du paquet OPF, sa racine et ses éléments (id → chemin, type, propriétés)."""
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
        return opf, doc, items

    def _spine(self, pkg: Package) -> tuple[list[tuple[str, bool]], list[str]]:
        """Documents XHTML dans l'ordre de lecture (partie, linéaire) et notes sur le contenu."""
        _, doc, items = self._opf(pkg)
        parts: list[tuple[str, bool]] = []
        notes: list[str] = []
        for ref in doc.iter(f"{{{OPF}}}itemref"):
            item = items.get(ref.get("idref", ""))
            if item is None or item[1] not in XHTML_TYPES or not pkg.has(item[0]):
                continue
            if item[0] not in [p for p, _ in parts]:
                parts.append((item[0], ref.get("linear", "yes") != "no"))
        if any(t not in XHTML_TYPES and "image" not in t and "css" not in t and "font" not in t
               and t != NCX_TYPE for _, t, _ in items.values()):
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

    def _tables(self, pkg: Package, spine: set[str]) -> list[tuple[str, str]]:
        """Tables des matières hors épine : (chemin, « nav » ou « ncx »)."""
        _, doc, items = self._opf(pkg)
        toc = ""
        for sp in doc.iter(f"{{{OPF}}}spine"):
            toc = sp.get("toc", "")
        out: list[tuple[str, str]] = []
        for iid, (full, mtype, props) in items.items():
            if full in spine or not pkg.has(full):
                continue
            if mtype in XHTML_TYPES and "nav" in props.split():
                out.append((full, "nav"))
            elif mtype == NCX_TYPE or (iid == toc and iid):
                out.append((full, "ncx"))
        return out

    @staticmethod
    def _metadata_span(src: str) -> tuple[int, int]:
        """Étendue du bloc ``<metadata>`` du paquet OPF (0, 0 s'il est absent)."""
        m = re.search(r"<(?:[\w.-]+:)?metadata\b", src)
        if not m:
            return 0, 0
        e = re.search(r"</(?:[\w.-]+:)?metadata\s*>", src[m.end():])
        return (m.start(), m.end() + e.start()) if e else (0, 0)

    def _meta_matches(self, src: str) -> list[tuple[str, int, re.Match]]:
        """Titre et description du livre : (nom Dublin Core, rang, correspondance)."""
        a, b = self._metadata_span(src)
        seen: dict[str, int] = {}
        out = []
        for m in _META_RE.finditer(src, a, b):
            name = m.group("name")
            k = seen.get(name, 0)
            seen[name] = k + 1
            out.append((name, k, m))
        return out

    def _meta_segments(self, pkg: Package) -> list[Segment]:
        opf, _, _ = self._opf(pkg)
        src = _decode(pkg.read(opf))
        segs = []
        for name, k, m in self._meta_matches(src):
            text = html.unescape(m.group("body"))
            if not text.strip() or len(text) > 20000:
                continue
            label, kind = META_DC[name]
            segs.append(Segment(
                id=f"{opf}#meta-{name}-{k}", text=text, label=f"Métadonnées, {label}", group="metadonnees",
                group_label="Métadonnées du livre", kind=kind,
                meta={"part": opf, "dc": name, "rank": k, "protected": []},
            ))
        return segs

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
            meta = self._meta_segments(pkg)
            not_analyzed = ["autres métadonnées du livre (auteur, éditeur, sujets)", "texte des images",
                            "attributs (textes alternatifs, infobulles)"] + notes
            warnings = []
            if self._tables(pkg, parts):
                warnings.append(Warning_(
                    "epub-toc", "Un titre de chapitre corrigé est reporté dans la table des matières (nav, NCX) "
                    "lorsque l’entrée reprend exactement l’ancien titre ; vérifiez les entrées rédigées "
                    "autrement.", "information"))
            if pkg.has("META-INF/signatures.xml"):
                warnings.append(Warning_("signature", "Le livre est signé : la signature ne sera plus valide après "
                                         "correction.", "avertissement"))
            return Extraction(segments=meta + segs, warnings=warnings, not_analyzed=not_analyzed,
                              meta={"sections": len(parts)})

    def _apply_meta(self, src: str, edits: dict[str, list[Edit]], segments: dict[str, dict],
                    rep: ApplyReport) -> str:
        """Titre et description corrigés dans le paquet OPF (texte de l'élément réécrit)."""
        found = {(name, k): m for name, k, m in self._meta_matches(src)}
        repl: list[tuple[int, int, str]] = []
        for sid, lst in edits.items():
            meta = segments.get(sid, {}).get("meta", {})
            m = found.get((meta.get("dc"), meta.get("rank")))
            if m is None or html.unescape(m.group("body")) != segments[sid].get("text"):
                rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "paragraphe introuvable ou modifié"}
                                for e in lst]
                continue
            new, applied, skipped = apply_edits_to_string(segments[sid]["text"], lst)
            rep.applied += applied
            rep.skipped += skipped
            if applied:
                repl.append((m.start("body"), m.end("body"), html.escape(new, quote=False)))
        for a, b, r in sorted(repl, reverse=True):
            src = src[:a] + r + src[b:]
        return src

    @staticmethod
    def _norm(t: str) -> str:
        return " ".join(t.split())

    def _sync_tables(self, pkg: Package, spine: set[str], titles: dict[str, tuple[str, list[Edit]]],
                     modified: dict[str, bytes]) -> int:
        """Reporte les titres corrigés dans la table des matières ; renvoie le nombre d'entrées corrigées."""
        if not titles:
            return 0
        n = 0
        for part, kind in self._tables(pkg, spine):
            data = pkg.read(part)
            if len(data) > MAX_PART or b"<!ENTITY" in data:
                continue
            bom = data.startswith(b"\xef\xbb\xbf")
            src = _decode(data)
            count = 0
            if kind == "nav":
                blocks, _ = parse(src)
                part_edits: dict[str, list[Edit]] = {}
                segs: dict[str, dict] = {}
                for i, blk in enumerate(blocks):
                    hit = titles.get(self._norm(blk.text))
                    if hit is None or blk.tag == "title":
                        continue
                    old, lst = hit
                    if blk.text.strip() != old.strip():
                        continue  # espaces intérieurs différents : décalages incertains
                    shift = (len(blk.text) - len(blk.text.lstrip())) - (len(old) - len(old.lstrip()))
                    sid = f"toc{i}"
                    segs[sid] = {"text": blk.text, "meta": {"index": i}}
                    part_edits[sid] = [Edit(e.start + shift, e.end + shift, e.replacement, f"{sid}-{k}")
                                       for k, e in enumerate(lst)]
                if not part_edits:
                    continue
                sub = ApplyReport()
                new_src = rewrite(src, part_edits, segs, sub)
                count = len({a.split("-")[0] for a in sub.applied})
            else:
                def repl(m: re.Match) -> str:
                    nonlocal count
                    text = html.unescape(m.group(2))
                    hit = titles.get(self._norm(text))
                    if hit is None:
                        return m.group(0)
                    old, lst = hit
                    new, applied, _ = apply_edits_to_string(old, lst)
                    if not applied:
                        return m.group(0)
                    count += 1
                    lead = text[:len(text) - len(text.lstrip())]
                    trail = text[len(text.rstrip()):]
                    return m.group(1) + html.escape(lead + new.strip() + trail, quote=False) + m.group(3)
                new_src = _NCX_TEXT_RE.sub(repl, src)
            if not count:
                continue
            new = (b"\xef\xbb\xbf" if bom else b"") + new_src.encode("utf-8", "xmlcharrefreplace")
            if well_formed(data) and not well_formed(new):
                continue
            modified[part] = new
            n += count
        return n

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
            opf = self._opf(pkg)[0]
            spine = {p for p, _ in self._spine(pkg)[0]}
            modified: dict[str, bytes] = {}
            titles: dict[str, tuple[str, list[Edit]]] = {}
            for part, part_edits in by_part.items():
                if part not in spine and part != opf:
                    rep.skipped += [{"suggestion_id": e.suggestion_id, "reason": "chapitre introuvable"}
                                    for lst in part_edits.values() for e in lst]
                    continue
                data = pkg.read(part)
                bom = data.startswith(b"\xef\xbb\xbf")
                src = _decode(data)
                sub = ApplyReport()
                if part == opf:
                    text = self._apply_meta(src, part_edits, segments, sub)
                else:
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
                    if part != opf:
                        done = set(sub.applied)
                        for sid, lst in part_edits.items():
                            seg = segments.get(sid, {})
                            ok = [e for e in lst if e.suggestion_id in done]
                            if seg.get("kind") == "titre" and ok and seg.get("text", "").strip():
                                titles[self._norm(seg["text"])] = (seg["text"], ok)
            synced = self._sync_tables(pkg, spine, titles, modified)
            if synced:
                rep.warnings.append(Warning_("epub-toc", f"{synced} entrée(s) de la table des matières ont reçu "
                                             "la correction du titre correspondant.", "information"))
            pkg.write(out, modified)
        rep.output_name = path.name
        return rep

    def verify(self, out: Path) -> None:
        with Package(out) as pkg:
            self._segments(pkg)
            if pkg.zip.infolist()[0].filename != "mimetype":
                raise DocumentError("Le livre corrigé est invalide (mimetype n’est plus en tête).")
