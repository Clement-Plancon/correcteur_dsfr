#!/usr/bin/env python3
"""Nomenclature logicielle (SBOM CycloneDX 1.5) des images Docker construites.

Pour chaque image : paquets Debian (dpkg), et selon l'image, bibliothèques Java de
LanguageTool (fichiers pom.properties des archives .jar) et moteurs tiers intégrés
(version et empreinte SHA-256 déclarées dans le Dockerfile). Les dépendances Python
de l'API et npm de l'interface font l'objet de nomenclatures séparées (scripts/sbom.sh).

Bibliothèque standard uniquement : utilisable sur le poste de construction sans installation.

    python3 scripts/sbom_images.py <répertoire_de_sortie> <image> [<image>…]
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Moteurs tiers téléchargés à la construction : (titre d'image, Dockerfile, préfixe des ARG, nom, licence).
ENGINES = {
    "correcteur-languagetool": ("services/languagetool/Dockerfile", "LT", "LanguageTool", "LGPL-2.1-or-later"),
    "correcteur-grammalecte": ("services/grammalecte/Dockerfile", "GRAMMALECTE", "Grammalecte", "GPL-3.0-or-later"),
    "correcteur-ia": ("services/ia/Dockerfile", "LLAMA", "llama.cpp (sources de llama-cpp-python)", "MIT"),
}


def run(*cmd: str) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def dockerfile_args(path: Path) -> dict[str, str]:
    args = {}
    for m in re.finditer(r"^ARG\s+(\w+)=(\S+)", path.read_text(encoding="utf-8"), re.MULTILINE):
        args[m.group(1)] = m.group(2)
    return args


def deb_components(image: str) -> list[dict]:
    try:
        out = run("docker", "run", "--rm", "--network", "none", "--entrypoint", "dpkg-query", image,
                  "-W", "-f", "${Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n")
    except subprocess.CalledProcessError:
        return []
    comps = []
    for line in out.splitlines():
        name, version, arch, src, src_version = line.split("\t")
        comps.append({
            "type": "library", "name": name, "version": version,
            "purl": f"pkg:deb/debian/{name}@{version}?arch={arch}&distro=debian-13",
            "bom-ref": f"deb:{name}@{version}",
            # Paquet source : les avis de sécurité Debian (DSA, DLA) le désignent.
            "properties": [{"name": "debian:source", "value": src},
                           {"name": "debian:source_version", "value": src_version}],
        })
    return comps


def jar_components(image: str, directory: str) -> list[dict]:
    """Bibliothèques Java : identifiants Maven lus dans chaque archive .jar copiée hors du conteneur."""
    cid = run("docker", "create", image).strip()
    comps: dict[str, dict] = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["docker", "cp", f"{cid}:{directory}", tmp], check=True, capture_output=True)
            for jar in sorted(Path(tmp).rglob("*.jar")):
                contenu = jar.read_bytes()
                digest = hashlib.sha256(contenu).hexdigest()
                sha1 = hashlib.sha1(contenu).hexdigest()  # identification par la recherche Maven Central
                found = False
                try:
                    with zipfile.ZipFile(jar) as z:
                        for n in z.namelist():
                            if n.startswith("META-INF/maven/") and n.endswith("/pom.properties"):
                                props = dict(
                                    line.split("=", 1) for line in z.read(n).decode("utf-8", "replace").splitlines()
                                    if "=" in line and not line.startswith("#"))
                                g, a, v = props.get("groupId"), props.get("artifactId"), props.get("version")
                                if g and a and v:
                                    ref = f"maven:{g}:{a}@{v}"
                                    comps.setdefault(ref, {
                                        "type": "library", "group": g, "name": a, "version": v,
                                        "purl": f"pkg:maven/{g}/{a}@{v}", "bom-ref": ref,
                                        "hashes": [{"alg": "SHA-256", "content": digest}],
                                    })
                                    found = True
                except zipfile.BadZipFile:
                    pass
                if not found:  # archive sans métadonnées Maven : nom de fichier et empreinte
                    ref = f"jar:{jar.name}:{digest[:12]}"
                    comps.setdefault(ref, {"type": "library", "name": jar.stem, "bom-ref": ref,
                                           "hashes": [{"alg": "SHA-256", "content": digest},
                                                      {"alg": "SHA-1", "content": sha1}]})
    finally:
        subprocess.run(["docker", "rm", cid], check=False, capture_output=True)
    return list(comps.values())


def image_sbom(image: str) -> dict:
    info = json.loads(run("docker", "image", "inspect", image))[0]
    labels = (info.get("Config") or {}).get("Labels") or {}
    title = labels.get("org.opencontainers.image.title", image)
    name, _, tag = image.rpartition(":")
    components = deb_components(image)
    if title in ENGINES:
        dockerfile, prefix, label, licence = ENGINES[title]
        a = dockerfile_args(ROOT / dockerfile)
        version = a.get(f"{prefix}_VERSION", "")
        if not version and (m := re.search(r"-([\d.]+)\.tar\.gz$", a.get(f"{prefix}_SDIST", ""))):
            version = m.group(1)
        url = a.get(f"{prefix}_URL", "").replace(f"${{{prefix}_VERSION}}", version)
        url = url.replace(f"${{{prefix}_SDIST}}", a.get(f"{prefix}_SDIST", ""))
        components.append({
            "type": "application", "name": label, "version": version, "bom-ref": f"engine:{label}@{version}",
            "licenses": [{"license": {"id": licence}}],
            "hashes": [{"alg": "SHA-256", "content": a[f"{prefix}_SHA256"]}] if f"{prefix}_SHA256" in a else [],
            "externalReferences": [{"type": "distribution", "url": url}],
        })
    if title == "correcteur-languagetool":
        components += jar_components(image, "/opt/languagetool")
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tools": {"components": [{"type": "application", "name": "scripts/sbom_images.py"}]},
            "component": {
                "type": "container", "name": name, "version": tag, "bom-ref": f"image:{image}",
                "hashes": [{"alg": "SHA-256", "content": info["Id"].split(":", 1)[1]}],
            },
        },
        "components": components,
    }


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for image in sys.argv[2:]:
        bom = image_sbom(image)
        f = out / f"image-{image.replace('/', '_').replace(':', '_')}.cdx.json"
        f.write_text(json.dumps(bom, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{f.name} : {len(bom['components'])} composants")


if __name__ == "__main__":
    main()
