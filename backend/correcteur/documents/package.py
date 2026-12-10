"""Lecture et réécriture sûres des documents « paquets ZIP + XML » (OOXML, OpenDocument).

Principes :
- l'archive est contrôlée (taille, nombre d'entrées, taux de compression, chemins) avant lecture ;
- le XML est analysé sans DTD, sans entités externes ni accès réseau (XXE impossible) ;
- à l'écriture, seules les parties modifiées sont resérialisées ; toutes les autres entrées sont
  recopiées avec leur contenu, leur ordre, leurs dates et leurs attributs d'origine.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Self

from lxml import etree

from .base import DocumentError
from .detect import check_zip

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False,
                          huge_tree=False, remove_blank_text=False, strip_cdata=False)


def parse_xml(data: bytes) -> etree._ElementTree:
    # Recherche dans tout le contenu (une DTD peut suivre de longs commentaires) ; l'analyseur
    # lui-même ne charge ni DTD ni entité, ce contrôle rend le refus explicite.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise DocumentError("Le document contient une déclaration XML interdite (DTD ou entité).")
    try:
        return etree.ElementTree(etree.fromstring(data, _PARSER))
    except etree.XMLSyntaxError as exc:
        raise DocumentError("Le document contient une partie XML invalide.") from exc


def serialize(tree: etree._ElementTree, original: bytes) -> bytes:
    """Sérialise en UTF-8 en reprenant à l'identique la déclaration XML d'origine."""
    body = etree.tostring(tree.getroot(), encoding="UTF-8")
    if original.startswith(b"<?xml"):
        end = original.find(b"?>") + 2
        decl = original[:end]
        if b"encoding" in decl and b"utf-8" not in decl.lower():
            decl = b'<?xml version="1.0" encoding="UTF-8"?>'
        sep = original[end:end + 2] if original[end:end + 2] == b"\r\n" else original[end:end + 1]
        return decl + (sep if sep.strip() == b"" else b"") + body
    return body


class Package:
    """Accès en lecture à un paquet ZIP contrôlé."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.zip = check_zip(path)
        self.names = self.zip.namelist()
        self._trees: dict[str, etree._ElementTree] = {}
        self._raw: dict[str, bytes] = {}

    def has(self, name: str) -> bool:
        return name in self.names

    def read(self, name: str) -> bytes:
        if name not in self._raw:
            try:
                self._raw[name] = self.zip.read(name)
            except KeyError as exc:
                raise DocumentError("Le document est incomplet : une partie attendue est absente.") from exc
        return self._raw[name]

    def xml(self, name: str) -> etree._ElementTree:
        if name not in self._trees:
            self._trees[name] = parse_xml(self.read(name))
        return self._trees[name]

    def write(self, out: Path, modified: dict[str, etree._ElementTree | bytes]) -> None:
        """Écrit une copie du paquet où seules les parties ``modified`` sont remplacées (arbre XML, ou
        contenu binaire pour une partie non XML, comme un classeur incorporé)."""
        with zipfile.ZipFile(out, "w") as zout:
            for info in self.zip.infolist():
                new = modified.get(info.filename)
                if new is None:
                    data = self.zip.read(info.filename)
                elif isinstance(new, bytes):
                    data = new
                else:
                    data = serialize(new, self.read(info.filename))
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                zi.create_system = info.create_system
                zi.comment = info.comment
                zi.extra = info.extra
                zout.writestr(zi, data)
            zout.comment = self.zip.comment

    def close(self) -> None:
        self.zip.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
