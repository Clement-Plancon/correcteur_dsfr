"""Audit des vulnérabilités connues des dépendances, à partir des nomenclatures CycloneDX.

    python3 scripts/audit-vulnerabilites.py dist/sbom/*.cdx.json [--sortie rapport.json]

Interroge la base publique OSV (api.osv.dev) : seuls les noms et versions des paquets sont
envoyés, jamais de contenu. Écosystèmes : PyPI, npm, Maven (bibliothèques Java des images) et
Debian 13 (paquets des images, par paquet source, tels que les désignent les avis DSA/DLA/CVE).

Résultat :
- code 0 : aucune vulnérabilité corrigeable hors exceptions ;
- code 1 : au moins une vulnérabilité pour laquelle une version corrigée existe ;
- code 77 : base injoignable. L'audit n'a PAS eu lieu : ce n'est pas une absence de vulnérabilité.

Les vulnérabilités Debian sans correctif publié (souvent jugées mineures par l'équipe de sécurité
Debian) sont comptées et listées à part, sans faire échouer l'audit : aucune mise à jour ne permet
de les corriger. Exceptions justifiées et datées : scripts/audit-exceptions.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

API = "https://api.osv.dev/v1"
EXCEPTIONS = Path(__file__).with_name("audit-exceptions.json")


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def paquets(sbom: Path) -> list[tuple[str, str, str, str]]:
    """(écosystème, nom, version, origine) de chaque composant interrogeable."""
    out = []
    for c in json.loads(sbom.read_text()).get("components", []):
        purl = c.get("purl") or ""
        props = {p["name"]: p["value"] for p in c.get("properties", [])}
        if purl.startswith("pkg:pypi/"):
            out.append(("PyPI", c["name"], c["version"], sbom.name))
        elif purl.startswith("pkg:npm/"):
            name = unquote(purl[len("pkg:npm/"):].rsplit("@", 1)[0])
            out.append(("npm", name, c["version"], sbom.name))
        elif purl.startswith("pkg:maven/"):
            g, a = purl[len("pkg:maven/"):].rsplit("@", 1)[0].split("/", 1)
            out.append(("Maven", f"{g}:{a}", c["version"], sbom.name))
        elif purl.startswith("pkg:deb/"):
            src = props.get("debian:source") or c["name"]
            ver = props.get("debian:source_version") or c["version"]
            out.append(("Debian:13", src, ver, sbom.name))
    return out


def corrigeable(vuln: dict, ecosysteme: str, nom: str) -> bool:
    for aff in vuln.get("affected", []):
        pkg = aff.get("package", {})
        if pkg.get("ecosystem") != ecosysteme or pkg.get("name") != nom:
            continue
        for rng in aff.get("ranges", []):
            if any("fixed" in ev for ev in rng.get("events", [])):
                return True
    return False


def severite(vuln: dict) -> str:
    db = vuln.get("database_specific") or {}
    if isinstance(db.get("severity"), str):
        return db["severity"]
    for aff in vuln.get("affected", []):
        eco = (aff.get("ecosystem_specific") or {}).get("urgency")
        if eco:
            return f"urgence Debian : {eco}"
    return ", ".join(s.get("type", "") for s in vuln.get("severity", [])) or "non précisée"


def exceptions_valides() -> dict[str, str]:
    if not EXCEPTIONS.exists():
        return {}
    today = dt.date.today().isoformat()
    return {e["id"]: e["justification"] for e in json.loads(EXCEPTIONS.read_text())
            if e.get("revoir_avant", "9999-12-31") >= today}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sboms", nargs="+", type=Path)
    ap.add_argument("--sortie", type=Path)
    args = ap.parse_args()
    uniques = sorted({p[:3]: p for s in args.sboms for p in paquets(s)}.values())
    if not uniques:
        print("Aucun composant interrogeable dans les nomenclatures fournies.")
        return 1
    try:
        resultats = []
        for i in range(0, len(uniques), 500):
            lot = uniques[i:i + 500]
            r = _post(f"{API}/querybatch", {"queries": [
                {"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v, _ in lot]})
            resultats += r["results"]
        ids = sorted({v["id"] for r in resultats for v in r.get("vulns", [])})
        with ThreadPoolExecutor(8) as ex:
            details = dict(zip(ids, ex.map(lambda i: _get(f"{API}/vulns/{i}"), ids)))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"Base OSV injoignable ({type(exc).__name__}) : audit non réalisé, aucune conclusion possible.")
        return 77
    exc_ok = exceptions_valides()
    bloquantes, sans_correctif, exemptees = [], [], []
    for (eco, nom, ver, origine), r in zip(uniques, resultats):
        for v in r.get("vulns", []):
            d = details[v["id"]]
            entree = {"id": v["id"], "ecosysteme": eco, "paquet": nom, "version": ver, "origine": origine,
                      "severite": severite(d), "resume": (d.get("summary") or "")[:160]}
            if v["id"] in exc_ok or any(a in exc_ok for a in d.get("aliases", [])):
                entree["justification"] = exc_ok.get(v["id"]) or next(exc_ok[a] for a in d["aliases"] if a in exc_ok)
                exemptees.append(entree)
            elif corrigeable(d, eco, nom):
                bloquantes.append(entree)
            else:
                sans_correctif.append(entree)
    rapport = {
        "date": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "base": "OSV (api.osv.dev)", "composants_interroges": len(uniques),
        "par_ecosysteme": {e: sum(1 for u in uniques if u[0] == e) for e in sorted({u[0] for u in uniques})},
        "vulnerabilites_corrigeables": bloquantes, "sans_correctif_publie": sans_correctif, "exceptions": exemptees,
    }
    if args.sortie:
        args.sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1))
    print(f"{len(uniques)} composants interrogés {rapport['par_ecosysteme']}")
    print(f"{len(bloquantes)} vulnérabilité(s) corrigeable(s), {len(sans_correctif)} sans correctif publié, "
          f"{len(exemptees)} en exception justifiée")
    for b in bloquantes:
        print(f"  {b['id']} {b['ecosysteme']} {b['paquet']} {b['version']} ({b['severite']}) — {b['origine']}")
    return 1 if bloquantes else 0


if __name__ == "__main__":
    sys.exit(main())
