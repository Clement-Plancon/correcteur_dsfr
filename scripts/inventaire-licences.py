"""Inventaire des licences des composants livrés, à partir des nomenclatures CycloneDX.

    backend/.venv/bin/python scripts/inventaire-licences.py RÉP_SBOM [--sortie licences.md]

- dépendances npm : licence lue dans la nomenclature ;
- dépendances Python : licence lue dans les métadonnées des paquets installés (environnement de
  l'API, même verrouillage uv.lock), la nomenclature uv n'en portant pas ;
- images : moteurs et composants identifiés par scripts/sbom_images.py ; paquets Debian et
  bibliothèques Java comptés (leurs licences figurent dans les images : /usr/share/doc/*/copyright,
  archives des moteurs), à vérifier par THIRD_PARTY_LICENSES.md.
Échec si une dépendance npm ou Python n'a pas de licence identifiée, ou si sa licence n'appartient
pas à la liste des licences compatibles avec la distribution sous EUPL-1.2 (revue humaine exigée).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from importlib import metadata
from pathlib import Path

COMPATIBLES = {"MIT", "MIT-CMU", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "PSF-2.0", "Python-2.0", "MPL-2.0",
               "LGPL-2.1-or-later", "LGPL-3.0-or-later", "LGPL-2.1-only", "LGPL-3.0-only", "Unlicense", "0BSD", "CC0-1.0",
               "Zlib", "BlueOak-1.0.0", "HPND", "CC-BY-4.0", "EUPL-1.2", "Apache-2.0 OR BSD-3-Clause",
               "MIT OR Apache-2.0", "Apache-2.0 OR MIT", "BSD-3-Clause OR MIT", "Apache-2.0 OR BSD-2-Clause",
               "BSD-3-Clause AND Apache-2.0"}
COPYLEFT = re.compile(r"GPL|MPL|EPL|EUPL|CC-BY-SA|OSL|CDDL", re.IGNORECASE)
CLASSIFIEURS = {"MIT License": "MIT", "BSD License": "BSD-3-Clause", "Apache Software License": "Apache-2.0",
                "Python Software Foundation License": "PSF-2.0", "ISC License (ISCL)": "ISC",
                "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
                "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
                "GNU Lesser General Public License v3 or later (LGPLv3+)": "LGPL-3.0-or-later",
                "GNU Lesser General Public License v2 or later (LGPLv2+)": "LGPL-2.1-or-later"}
ALIAS = {"MIT License": "MIT", "BSD": "BSD-3-Clause", "Apache 2.0": "Apache-2.0", "Apache License 2.0": "Apache-2.0",
         "Apache Software License": "Apache-2.0", "BSD-3-Clause License": "BSD-3-Clause", "3-Clause BSD License": "BSD-3-Clause",
         "LGPLv3+": "LGPL-3.0-or-later", "Apache-2.0 license": "Apache-2.0", "PSFL": "PSF-2.0",
         "LGPL v3": "LGPL-3.0-only"}
# Licences composites examinées à la main (expression SPDX retenue et motif).
REVUES = {"pypdfium2": "BSD-3-Clause AND Apache-2.0"}  # PDFium (BSD-3/Apache-2.0) et ses dépendances, voir
# THIRD_PARTY_LICENSES.md : FreeType (FTL), libjpeg-turbo (IJG, BSD), OpenJPEG (BSD-2), zlib, lcms2 (MIT), ICU.


def licence_python(nom: str) -> str:
    if nom in REVUES:
        return REVUES[nom]
    try:
        m = metadata.metadata(nom)
    except metadata.PackageNotFoundError:
        return "inconnue (paquet absent de l'environnement)"
    expr = m.get("License-Expression")
    if expr:
        return expr.strip()
    lic = (m.get("License") or "").strip()
    if lic and len(lic) < 60 and "\n" not in lic:
        return ALIAS.get(lic, lic)
    for c in m.get_all("Classifier") or []:
        if c.startswith("License :: OSI Approved :: "):
            return CLASSIFIEURS.get(c.rsplit(" :: ", 1)[1], c.rsplit(" :: ", 1)[1])
    return "inconnue"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sbom", type=Path)
    ap.add_argument("--sortie", type=Path)
    a = ap.parse_args()
    lignes, problemes, copyleft = [], [], []
    deps: dict[str, list[tuple[str, str, str]]] = {"npm": [], "Python": []}
    images = {}
    for f in sorted(a.sbom.glob("*.cdx.json")):
        comps = json.loads(f.read_text()).get("components", [])
        for c in comps:
            purl = c.get("purl") or ""
            lic = " / ".join(x.get("license", {}).get("id") or x.get("license", {}).get("name") or x.get("expression", "")
                             for x in c.get("licenses", [])) or ""
            if purl.startswith("pkg:npm/"):
                deps["npm"].append((c["name"], c["version"], lic or "inconnue"))
            elif purl.startswith("pkg:pypi/"):
                deps["Python"].append((c["name"], c["version"], licence_python(c["name"])))
        if f.name.startswith("image-"):
            images[f.name] = {
                "debian": sum(1 for c in comps if (c.get("purl") or "").startswith("pkg:deb/")),
                "java": sum(1 for c in comps if (c.get("purl") or "").startswith("pkg:maven/")),
                "moteurs": [(c["name"], c.get("version", ""), c["licenses"][0]["license"].get("id", ""))
                            for c in comps if c.get("licenses")],
            }
    for eco, liste in deps.items():
        compte = Counter(lic for _, _, lic in liste)
        lignes += [f"## Dépendances {eco} ({len(liste)})", "", "| Licence | Composants |", "|---|---|"]
        lignes += [f"| {lic} | {n} |" for lic, n in compte.most_common()] + [""]
        for nom, ver, lic in liste:
            if lic.startswith("inconnue"):
                problemes.append(f"{eco} {nom} {ver} : licence non identifiée")
            elif lic not in COMPATIBLES:
                problemes.append(f"{eco} {nom} {ver} : licence « {lic} » hors liste (revue humaine)")
            if COPYLEFT.search(lic):
                copyleft.append(f"{eco} {nom} {ver} : {lic}")
    lignes += ["## Images", "", "| Image | Paquets Debian | Bibliothèques Java | Composants identifiés |", "|---|---|---|---|"]
    for nom, d in images.items():
        mot = ", ".join(f"{n} {v} ({lic})" for n, v, lic in d["moteurs"]) or "—"
        lignes.append(f"| {nom} | {d['debian']} | {d['java']} | {mot} |")
        copyleft += [f"image {nom} : {n} {v} ({lic})" for n, v, lic in d["moteurs"] if COPYLEFT.search(lic)]
    lignes += ["", ("Paquets Debian : licences dans `/usr/share/doc/<paquet>/copyright` de chaque image (archive "
                    "Debian, logiciels libres). Bibliothèques Java : livrées dans l'archive officielle de LanguageTool."), ""]
    lignes += ["## Composants à réciprocité (obligations de redistribution)", ""] + [f"- {c}" for c in copyleft] + [
        "", "Voir `THIRD_PARTY_LICENSES.md` (fourniture des sources, notices) et `docs/adr/0003-licences.md`.", ""]
    if problemes:
        lignes += ["## À examiner", ""] + [f"- {p}" for p in problemes] + [""]
    texte = "# Inventaire des licences\n\n" + "\n".join(lignes)
    if a.sortie:
        a.sortie.write_text(texte)
    print(texte if not a.sortie else f"Inventaire écrit dans {a.sortie}")
    for p in problemes:
        print(f"À examiner : {p}")
    print(f"{sum(len(v) for v in deps.values())} dépendances, {len(images)} images, {len(copyleft)} composants à "
          f"réciprocité, {len(problemes)} problème(s).")
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
