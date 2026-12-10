#!/usr/bin/env python3
"""Dérive le lexique morphologique compact du moteur de règles depuis le lexique Grammalecte.

Source : « Lexique des formes fléchies du français », Grammalecte / Dicollecte, version 7.7,
Mozilla Public License 2.0 (https://grammalecte.net/dic/lexique-grammalecte-fr-v7.7.zip).
Le fichier produit est une modification de ce fichier (colonnes retenues, doublons retirés) :
il reste sous MPL-2.0 (voir backend/correcteur/data/lexique/LISEZMOI.md).

Exécution (une seule fois, hors ligne une fois l'archive obtenue) :
    python scripts/lexique-deriver.py lexique-grammalecte-fr-v7.7.zip

Le résultat est déterministe (gzip sans date) : backend/correcteur/data/lexique/lexique-fr.tsv.gz
Colonnes : forme, lemme, étiquettes, occurrences (total des corpus de Grammalecte), sous-dictionnaire.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import sys
import zipfile
from pathlib import Path

SHA256 = "bdccf2065e252010253171000a38de84581407896b6bc60aca7d4d69dab7e4d2"
NOM = "lexique-grammalecte-fr-v7.7.txt"
SORTIE = Path(__file__).resolve().parent.parent / "backend/correcteur/data/lexique/lexique-fr.tsv.gz"


def main() -> None:
    archive = Path(sys.argv[1])
    empreinte = hashlib.sha256(archive.read_bytes()).hexdigest()
    if empreinte != SHA256:
        sys.exit(f"Empreinte inattendue : {empreinte}")
    lignes: list[str] = []
    vus: set[tuple[str, str, str]] = set()
    with zipfile.ZipFile(archive) as z, z.open(NOM) as f:
        for brut in io.TextIOWrapper(f, encoding="utf-8"):
            champs = brut.rstrip("\n").split("\t")
            if len(champs) < 20 or not champs[0].isdigit():
                continue
            forme, lemme, tags, sousdic, occ = champs[2], champs[3], champs[4], champs[10], champs[15]
            cle = (forme, lemme, tags)
            if cle in vus:
                continue
            vus.add(cle)
            lignes.append(f"{forme}\t{lemme}\t{tags}\t{int(occ or 0)}\t{sousdic}\n")
    lignes.sort()
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    tampon = io.BytesIO()
    with gzip.GzipFile(fileobj=tampon, mode="wb", compresslevel=9, mtime=0, filename="") as g:
        g.write("# Lexique Grammalecte 7.7 (MPL-2.0), colonnes : forme lemme étiquettes occurrences sous-dictionnaire\n".encode())
        g.write("".join(lignes).encode("utf-8"))
    SORTIE.write_bytes(tampon.getvalue())
    print(f"{len(lignes)} entrées → {SORTIE} ({len(tampon.getvalue())} octets)")


if __name__ == "__main__":
    main()
