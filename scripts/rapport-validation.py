"""Rapport d'une validation locale (appelé par scripts/validate.sh).

Lit RAPPORT/etapes.tsv, écrit RAPPORT/rapport.json et RAPPORT/rapport.md, affiche le résumé et
renvoie le code de sortie : 0 si la validation est réussie, 1 sinon.

Règles :
- une étape exécutée en échec fait échouer la validation, quelle que soit sa catégorie ;
- une étape « obligatoire » non exécutée fait échouer la validation (jamais comptée réussie) ;
- une étape « en_ligne » non exécutée (base de vulnérabilités injoignable) fait échouer le mode
  release ; en mode complet elle est signalée à part, sans être comptée comme réussie ;
- une étape « facultative » non exécutée est signalée avec sa raison.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

CHAMPS = ["id", "libelle", "categorie", "statut", "duree_s", "code", "commande", "raison"]


def sortie(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rapport", type=Path)
    ap.add_argument("--mode", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--arbre", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--duree", type=int, default=0)
    ap.add_argument("--racine", type=Path)
    a = ap.parse_args()
    etapes = []
    for ligne in (a.rapport / "etapes.tsv").read_text().splitlines():
        if ligne.strip():
            e = dict(zip(CHAMPS, ligne.split("\t")))
            e["journal"] = f"journaux/{e['id']}.log"
            etapes.append(e)
    bloquants = []
    for e in etapes:
        if e["statut"] == "ECHEC":
            bloquants.append(f"{e['libelle']} : échec")
        elif e["statut"] == "NON_EXECUTE" and (e["categorie"] == "obligatoire"
                                               or (e["categorie"] == "en_ligne" and a.mode == "release")):
            bloquants.append(f"{e['libelle']} : non exécuté ({e['raison']})")
    en_ligne_absents = [e for e in etapes if e["categorie"] == "en_ligne" and e["statut"] == "NON_EXECUTE"]
    reussie = not bloquants and bool(etapes)
    env_file = (a.racine / "deploy" / ".env") if a.racine else None
    config = {}
    if env_file and env_file.exists():
        for ligne in env_file.read_text().splitlines():
            if "=" in ligne and not ligne.startswith("#"):
                k, v = ligne.split("=", 1)
                if k in {"VERSION", "REGISTRY", "WEB_PORT", "COMPOSE_PROFILES", "COMPOSE_COMPLEMENTS", "BASE_IMAGE",
                         "NODE_IMAGE", "CONVERTER_ENABLED", "OCR_ENABLED"}:
                    config[k] = v
    rapport = {
        "mode": a.mode, "resultat": "REUSSIE" if reussie else "ECHEC",
        "commit": a.commit, "arbre": a.arbre, "source": a.source,
        "date": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "duree_s": a.duree,
        "machine": {"systeme": platform.platform(), "processeurs": os.cpu_count(),
                    "memoire_go": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1),
                    "docker": sortie(["docker", "version", "--format", "{{.Server.Version}}"]),
                    "python": platform.python_version(), "node": sortie(["node", "--version"]),
                    "uv": sortie(["uv", "--version"])},
        "configuration_testee": config or "sans pile Docker (validation rapide)",
        "totaux": {s: sum(1 for e in etapes if e["statut"] == s) for s in ("REUSSI", "ECHEC", "NON_EXECUTE")},
        "bloquants": bloquants,
        "audits_en_ligne_non_executes": [e["libelle"] for e in en_ligne_absents],
        "etapes": etapes,
    }
    (a.rapport / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1))
    sym = {"REUSSI": "réussi", "ECHEC": "**ÉCHEC**", "NON_EXECUTE": "non exécuté"}
    md = [f"# Validation {a.mode} — {'réussie' if reussie else 'ÉCHEC'}", "",
          f"- Commit : `{a.commit}` (arbre `{a.arbre}`, source `{a.source}`)",
          f"- Date : {rapport['date']} ; durée totale : {a.duree} s",
          (f"- Machine : {rapport['machine']['systeme']}, {rapport['machine']['processeurs']} processeurs, "
           f"{rapport['machine']['memoire_go']} Go, Docker {rapport['machine']['docker'] or 'absent'}"),
          f"- Configuration testée : {json.dumps(config, ensure_ascii=False) if config else rapport['configuration_testee']}",
          (f"- Totaux : {rapport['totaux']['REUSSI']} réussis, {rapport['totaux']['ECHEC']} en échec, "
           f"{rapport['totaux']['NON_EXECUTE']} non exécutés"), ""]
    if bloquants:
        md += ["## Contrôles bloquants", ""] + [f"- {b}" for b in bloquants] + [""]
    if en_ligne_absents:
        md += ["## Audits en ligne non exécutés", "",
               "Base injoignable : aucune conclusion sur l'absence de vulnérabilité.", ""]
        md += [f"- {e['libelle']} : {e['raison']}" for e in en_ligne_absents] + [""]
    md += ["## Étapes", "", "| Étape | Catégorie | Résultat | Durée (s) | Commande ou raison |", "|---|---|---|---|---|"]
    for e in etapes:
        detail = e["raison"] if e["statut"] == "NON_EXECUTE" else f"`{e['commande'][:140]}`"
        md.append(f"| {e['libelle']} | {e['categorie']} | {sym[e['statut']]} | {e['duree_s']} | {detail} |")
    md += ["", "Journaux : `journaux/<étape>.log` (données de test synthétiques uniquement)."]
    (a.rapport / "rapport.md").write_text("\n".join(md) + "\n")
    print()
    print(f"{'✓' if reussie else '✗'} Validation {a.mode} {'réussie' if reussie else 'en ÉCHEC'} — "
          f"{rapport['totaux']['REUSSI']} réussis, {rapport['totaux']['ECHEC']} échecs, "
          f"{rapport['totaux']['NON_EXECUTE']} non exécutés ({a.duree} s)")
    for b in bloquants:
        print(f"  bloquant : {b}")
    for e in en_ligne_absents:
        print(f"  audit en ligne non exécuté : {e['libelle']} ({e['raison']})")
    print(f"  rapport : {a.rapport / 'rapport.md'}")
    return 0 if reussie else 1


if __name__ == "__main__":
    sys.exit(main())
