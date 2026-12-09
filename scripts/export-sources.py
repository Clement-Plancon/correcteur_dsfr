#!/usr/bin/env python3
"""Paquet séparé des sources correspondantes des composants tiers livrés (critère P3).

    python3 scripts/export-sources.py RÉP_SBOM RÉP_SORTIE [--strict] [--sans-debian] [--sans-maven]

Lit les nomenclatures CycloneDX produites par ``scripts/sbom.sh`` (images construites, dépendances
Python et npm) et rassemble, pour chaque composant, sa source correspondante exacte :

- paquets Debian : paquet source (``.dsc``, archives amont et Debian) à la version exacte des
  images (propriétés ``debian:source`` / ``debian:source_version``), d'abord sur deb.debian.org,
  sinon sur snapshot.debian.org ; empreintes SHA-1 du dépôt vérifiées ;
- bibliothèques Java (dont les modules de LanguageTool) : archives ``-sources.jar`` de Maven
  Central aux mêmes coordonnées ; archives sans coordonnées Maven listées « à identifier » ;
- dépendances Python : distribution source (sdist) de PyPI, empreinte SHA-256 vérifiée ;
- dépendances npm livrées dans l'interface : archive du registre, intégrité SHA-512 vérifiée ;
- Grammalecte : archive officielle et ``services/grammalecte/server.py`` ;
- le correcteur lui-même : archive git de la révision courante (EUPL-1.2).

Toutes les sources sont jointes, quelle que soit la licence (une classification erronée ne peut
donc pas faire manquer une source due). Résultat : ``RÉP_SORTIE/`` (arborescence par origine),
``MANIFESTE.json`` et ``MANIFESTE.md`` (composant, licence connue, fichiers, empreintes, état).
Reprise possible : un fichier déjà présent avec la bonne empreinte n'est pas retéléchargé.
``--strict`` : code de sortie 1 si une source manque (utilisé avant une publication) ;
``--archive F.tar`` : archive du paquet de sources, distribuée à côté du paquet hors ligne.

Aucune donnée utilisateur n'est lue ; seules des adresses publiques de dépôts sont contactées, au
moment de la préparation de la publication (jamais à l'exécution du correcteur).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "correcteur-export-sources/1"}
DEBIAN = "https://deb.debian.org/debian"
SNAPSHOT = "https://snapshot.debian.org"
MAVEN = "https://repo1.maven.org/maven2"


def _get(url: str, essais: int = 4) -> bytes:
    attente = 2.0
    for n in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410) or n == essais - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if n == essais - 1:
                raise
        time.sleep(attente)
        attente *= 2
    raise RuntimeError("inaccessible")


def _empreinte(data: bytes, alg: str) -> str:
    return hashlib.new(alg, data).hexdigest()


def _telecharger(url: str, dest: Path, alg: str | None = None, attendu: str | None = None) -> str:
    """Télécharge ``url`` vers ``dest`` (empreinte vérifiée si connue) ; renvoie le SHA-256."""
    if dest.exists() and alg and attendu and _empreinte(dest.read_bytes(), alg) == attendu:
        return _empreinte(dest.read_bytes(), "sha256")
    data = _get(url)
    if alg and attendu and _empreinte(data, alg) != attendu:
        raise ValueError(f"empreinte {alg} différente pour {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".partiel")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return _empreinte(data, "sha256")


class Manifeste:
    def __init__(self, sortie: Path) -> None:
        self.sortie = sortie
        self.entrees: list[dict] = []

    def ajouter(self, origine: str, nom: str, version: str, licence: str, etat: str,
                fichiers: list[tuple[Path, str]] | None = None, note: str = "") -> None:
        self.entrees.append({
            "origine": origine, "composant": nom, "version": version, "licence": licence or "voir le paquet",
            "etat": etat, "note": note,
            "fichiers": [{"chemin": str(p.relative_to(self.sortie)), "sha256": h} for p, h in (fichiers or [])],
        })
        marque = "✓" if etat == "joint" else "!"
        print(f"{marque} {origine} {nom} {version} : {etat}{' — ' + note if note else ''}", flush=True)

    def manquants(self) -> list[dict]:
        return [e for e in self.entrees if e["etat"] != "joint"]

    def ecrire(self) -> None:
        (self.sortie / "MANIFESTE.json").write_text(json.dumps(
            {"composants": self.entrees}, ensure_ascii=False, indent=1), encoding="utf-8")
        lignes = ["# Sources correspondantes des composants livrés", "",
                  "Produit par `scripts/export-sources.py` à partir des nomenclatures du paquet.", "",
                  f"- composants : {len(self.entrees)}",
                  f"- sources jointes : {sum(e['etat'] == 'joint' for e in self.entrees)}",
                  f"- sources manquantes ou à identifier : {len(self.manquants())}", "",
                  "| Origine | Composant | Version | Licence | État | Fichiers |", "|---|---|---|---|---|---|"]
        for e in self.entrees:
            fic = "<br>".join(f["chemin"] for f in e["fichiers"]) or e["note"]
            lignes.append(f"| {e['origine']} | {e['composant']} | {e['version']} | {e['licence']} | {e['etat']} | {fic} |")
        (self.sortie / "MANIFESTE.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def _composants(sbom: Path) -> list[tuple[str, dict]]:
    out = []
    for f in sorted(sbom.glob("*.cdx.json")):
        for c in json.loads(f.read_text(encoding="utf-8")).get("components", []):
            out.append((f.name, c))
    return out


def _licence(c: dict) -> str:
    noms = []
    for lic in c.get("licenses", []):
        x = lic.get("license", {})
        noms.append(x.get("id") or x.get("name") or lic.get("expression", ""))
    return " / ".join(n for n in noms if n)


def debian(composants, man: Manifeste) -> None:
    sources = {}
    for _, c in composants:
        p = {x["name"]: x["value"] for x in c.get("properties", [])}
        if "debian:source" in p:
            sources[(p["debian:source"], p["debian:source_version"])] = True
    for src, ver in sorted(sources):
        rep = man.sortie / "debian" / src
        try:
            info = json.loads(_get(f"{SNAPSHOT}/mr/package/{urllib.parse.quote(src)}/"
                                   f"{urllib.parse.quote(ver)}/srcfiles?fileinfo=1"))
            fichiers = []
            for h, occurrences in info["fileinfo"].items():
                occ = next((o for o in occurrences if o.get("archive_name") == "debian"), occurrences[0])
                dest = rep / occ["name"]
                try:
                    sha = _telecharger(f"{DEBIAN}{occ['path']}/{occ['name']}", dest, "sha1", h)
                except (urllib.error.URLError, ValueError):
                    sha = _telecharger(f"{SNAPSHOT}/file/{h}", dest, "sha1", h)
                fichiers.append((dest, sha))
            man.ajouter("debian", src, ver, "", "joint", fichiers)
        except Exception as exc:  # noqa: BLE001 - recensé dans le manifeste
            man.ajouter("debian", src, ver, "", "manquant", note=f"{type(exc).__name__}: {exc}"[:160])


def _identifier_jar(sha1: str) -> tuple[str, str, str] | None:
    """Coordonnées Maven d'une archive d'après son empreinte SHA-1 (recherche Maven Central)."""
    try:
        r = json.loads(_get(f"https://search.maven.org/solrsearch/select?q=1:%22{sha1}%22&rows=1&wt=json"))
        docs = r.get("response", {}).get("docs", [])
    except Exception:  # noqa: BLE001
        return None
    if not docs:
        return None
    return docs[0]["g"], docs[0]["a"], docs[0]["v"]


def maven(composants, man: Manifeste) -> None:
    vus = set()
    for fichier, c in composants:
        purl = c.get("purl", "")
        if purl.startswith("pkg:maven/"):
            g, a, v = c.get("group", ""), c["name"], c.get("version", "")
            if (g, a, v) in vus:
                continue
            vus.add((g, a, v))
            nom = f"{a}-{v}-sources.jar"
            dest = man.sortie / "maven" / g / nom
            url = f"{MAVEN}/{g.replace('.', '/')}/{a}/{v}/{nom}"
            try:
                sha1 = _get(url + ".sha1").decode().split()[0].strip()
                man.ajouter("maven", f"{g}:{a}", v, _licence(c), "joint", [(dest, _telecharger(url, dest, "sha1", sha1))])
            except Exception as exc:  # noqa: BLE001
                man.ajouter("maven", f"{g}:{a}", v, _licence(c), "manquant", note=f"{type(exc).__name__}: {exc}"[:160])
        elif c.get("bom-ref", "").startswith("jar:"):
            h = next((x["content"] for x in c.get("hashes", []) if x.get("alg") == "SHA-256"), "")
            sha1 = next((x["content"] for x in c.get("hashes", []) if x.get("alg") == "SHA-1"), "")
            gav = _identifier_jar(sha1) if sha1 else None
            if gav is None:
                man.ajouter("java", c["name"], h[:12], _licence(c), "à identifier",
                            note=f"archive sans coordonnées Maven ni correspondance par empreinte ({fichier})")
                continue
            g, a, v = gav
            if (g, a, v) in vus:
                continue
            vus.add((g, a, v))
            nom = f"{a}-{v}-sources.jar"
            dest = man.sortie / "maven" / g / nom
            url = f"{MAVEN}/{g.replace('.', '/')}/{a}/{v}/{nom}"
            try:
                sha1s = _get(url + ".sha1").decode().split()[0].strip()
                man.ajouter("maven", f"{g}:{a}", v, _licence(c), "joint", [(dest, _telecharger(url, dest, "sha1", sha1s))],
                            note=f"identifié par empreinte ({c['name']}.jar)")
            except Exception as exc:  # noqa: BLE001
                man.ajouter("maven", f"{g}:{a}", v, _licence(c), "manquant", note=f"{type(exc).__name__}: {exc}"[:160])


def pypi(composants, man: Manifeste) -> None:
    for fichier, c in composants:
        if not c.get("purl", "").startswith("pkg:pypi/") or not fichier.startswith("api-python"):
            continue
        nom, ver = c["name"], c.get("version", "")
        try:
            info = json.loads(_get(f"https://pypi.org/pypi/{urllib.parse.quote(nom)}/{urllib.parse.quote(ver)}/json"))
            sd = next((u for u in info["urls"] if u["packagetype"] == "sdist"), None)
            licence = info["info"].get("license_expression") or (info["info"].get("license") or "")[:40]
            if sd is None:
                man.ajouter("pypi", nom, ver, licence, "manquant", note="aucune distribution source publiée")
                continue
            dest = man.sortie / "pypi" / sd["filename"]
            man.ajouter("pypi", nom, ver, licence, "joint",
                        [(dest, _telecharger(sd["url"], dest, "sha256", sd["digests"]["sha256"]))])
        except Exception as exc:  # noqa: BLE001
            man.ajouter("pypi", nom, ver, "", "manquant", note=f"{type(exc).__name__}: {exc}"[:160])


def npm(composants, man: Manifeste) -> None:
    for fichier, c in composants:
        if not c.get("purl", "").startswith("pkg:npm/") or not fichier.startswith("web-npm"):
            continue
        nom = f"{c['group']}/{c['name']}" if c.get("group") else c["name"]
        ver = c.get("version", "")
        try:
            meta = json.loads(_get(f"https://registry.npmjs.org/{nom.replace('/', '%2F')}/{urllib.parse.quote(ver)}"))
            dist = meta["dist"]
            dest = man.sortie / "npm" / Path(urllib.parse.urlparse(dist["tarball"]).path).name
            data = _get(dist["tarball"])
            alg, b64 = dist["integrity"].split("-", 1)
            if base64.b64encode(hashlib.new(alg, data).digest()).decode() != b64:
                raise ValueError("intégrité différente")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            man.ajouter("npm", nom, ver, meta.get("license", "") if isinstance(meta.get("license"), str) else "",
                        "joint", [(dest, _empreinte(data, "sha256"))])
        except Exception as exc:  # noqa: BLE001
            man.ajouter("npm", nom, ver, _licence(c), "manquant", note=f"{type(exc).__name__}: {exc}"[:160])


def locales(man: Manifeste) -> None:
    rep = man.sortie / "correcteur"
    rep.mkdir(parents=True, exist_ok=True)
    gl = sorted((ROOT / "services/grammalecte/vendor").glob("*.zip"))
    fichiers = []
    for f in [*gl, ROOT / "services/grammalecte/server.py"]:
        if f.exists():
            dest = man.sortie / "grammalecte" / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(f.read_bytes())
            fichiers.append((dest, _empreinte(dest.read_bytes(), "sha256")))
    man.ajouter("projet", "Grammalecte et service", "2.3.0", "GPL-3.0-or-later (dictionnaire MPL-2.0)",
                "joint" if gl else "manquant", fichiers, "" if gl else "archive absente de services/grammalecte/vendor/")
    rev = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                         capture_output=True, text=True, check=True).stdout.strip()
    dest = rep / f"correcteur-{rev}.tar.gz"
    subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar.gz", "-o", str(dest), "HEAD"], check=True)
    man.ajouter("projet", "correcteur (API, interface, scripts, données dérivées)", rev,
                "EUPL-1.2 (modèles CC BY-SA 4.0, lexique MPL-2.0)", "joint",
                [(dest, _empreinte(dest.read_bytes(), "sha256"))])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sbom", type=Path)
    ap.add_argument("sortie", type=Path)
    ap.add_argument("--strict", action="store_true", help="échec si une source manque")
    ap.add_argument("--sans-debian", action="store_true")
    ap.add_argument("--sans-maven", action="store_true")
    ap.add_argument("--archive", type=Path, help="produire aussi cette archive .tar (paquet séparé, avec SHA256SUMS)")
    a = ap.parse_args(argv)
    a.sortie.mkdir(parents=True, exist_ok=True)
    composants = _composants(a.sbom)
    if not composants:
        print("Aucune nomenclature dans", a.sbom, file=sys.stderr)
        return 2
    man = Manifeste(a.sortie.resolve())
    locales(man)
    pypi(composants, man)
    npm(composants, man)
    if not a.sans_maven:
        maven(composants, man)
    if not a.sans_debian:
        debian(composants, man)
    man.ecrire()
    manq = man.manquants()
    print(f"{len(man.entrees) - len(manq)} sources jointes, {len(manq)} manquantes ou à identifier "
          f"(détail : {a.sortie / 'MANIFESTE.md'})")
    if a.strict and manq:
        return 1
    if a.archive:
        sommes = [f"{f['sha256']}  {f['chemin']}" for e in man.entrees for f in e["fichiers"]]
        (a.sortie / "SHA256SUMS").write_text("\n".join(sommes) + "\n", encoding="utf-8")
        with tarfile.open(a.archive, "w") as tar:
            tar.add(a.sortie, arcname=a.archive.name.removesuffix(".tar"))
        print("Archive :", a.archive)
    return 0


if __name__ == "__main__":
    sys.exit(main())
