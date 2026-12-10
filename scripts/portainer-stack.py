#!/usr/bin/env python3
"""Fichier de stack autonome pour Portainer (ou tout « docker compose » sans le dépôt).

Portainer déploie une stack à partir d'un seul fichier, sans les contextes de construction ni
les chemins relatifs du dépôt. Ce script dérive ce fichier de deploy/docker-compose.yml (et des
fichiers complémentaires demandés) pour qu'il ne diverge jamais de la configuration de référence :
  - sections « build » et secret de construction retirés (les images sont chargées ou tirées
    du registre interne) ;
  - noms fixes de réseaux, volumes et secrets retirés (Portainer les préfixe du nom de la stack) ;
  - chemin du jeton d'administration exigé en absolu (ADMIN_TOKEN_PATH) ;
  - convertisseur toujours présent sauf --sans-conversion (les profils Compose ne sont pas
    réglables dans toutes les versions de Portainer).
Les variables ${...} restent à renseigner dans l'éditeur de variables de Portainer.

  scripts/portainer-stack.py [--complement auth] [--sans-conversion] [--sortie fichier]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FICHIER_DEFAUT = ROOT / "deploy" / "portainer" / "correcteur-stack.yml"
EN_TETE = """\
# Stack Portainer du correcteur — fichier GÉNÉRÉ par scripts/portainer-stack.py depuis
# deploy/docker-compose.yml : ne pas le modifier à la main.
# Portainer : Stacks > Add stack > Web editor (ou Upload), coller ce fichier, puis renseigner
# au moins ADMIN_TOKEN_PATH (chemin ABSOLU, sur l'hôte Docker, du fichier du jeton
# d'administration) ; les autres variables ont des valeurs par défaut (voir deploy/.env.example).
# Les images doivent être présentes sur l'hôte (scripts/install-airgap.sh) ou dans le registre
# interne (REGISTRY). Guide : docs/AIRGAP.md, section Portainer.
"""
SECRET_RE = re.compile(r"^\$\{(?P<var>[A-Z_]+):-\.?/?[^}]*\}$")


def compose_config(complements: list[str], conversion: bool) -> dict:
    cmd = ["docker", "compose", "-f", str(ROOT / "deploy" / "docker-compose.yml")]
    for c in complements:
        f = ROOT / "deploy" / f"docker-compose.{c}.yml"
        if not f.is_file():
            sys.exit(f"Complément inconnu : {c}")
        cmd += ["-f", str(f)]
    if conversion:
        cmd += ["--profile", "conversion"]
    cmd += ["config", "--no-interpolate", "--no-path-resolution", "--format", "json"]
    # Un fichier d'environnement vide : seules les valeurs par défaut écrites dans les fichiers.
    r = subprocess.run(cmd, capture_output=True, text=True, check=False,
                       env={"PATH": "/usr/bin:/bin:/usr/local/bin", "COMPOSE_PROFILES": ""})
    if r.returncode:
        sys.exit(f"docker compose config a échoué :\n{r.stderr[:2000]}")
    return json.loads(r.stdout)


def autonome(cfg: dict, conversion: bool) -> dict:
    cfg.pop("name", None)
    for svc in cfg.get("services", {}).values():
        env = svc.get("environment")
        if isinstance(env, list):  # forme liste produite par certaines fusions
            svc["environment"] = dict(sorted(tuple(e.split("=", 1)) if "=" in e else (e, None) for e in env))
    env_api = cfg.get("services", {}).get("api", {}).get("environment", {})
    if conversion and env_api.get("CONVERTER_ENABLED") == "${CONVERTER_ENABLED:-false}":
        env_api["CONVERTER_ENABLED"] = "${CONVERTER_ENABLED:-true}"  # convertisseur livré dans la stack
    utilises: set[str] = set()
    for svc in cfg.get("services", {}).values():
        for vol in svc.get("volumes", []):
            # Sans interpolation, Compose classe « ${DIR}:/cible » en volume nommé : c'est un montage.
            if isinstance(vol, dict) and vol.get("type") == "volume" and str(vol.get("source", "")).startswith(("${", "/")):
                vol["type"] = "bind"
                vol.pop("volume", None)
        svc.pop("build", None)
        svc.pop("profiles", None)
        for dep in (svc.get("depends_on") or {}).values():
            if isinstance(dep, dict) and dep.get("required") is True:
                del dep["required"]  # valeur par défaut ; clé inconnue des anciennes versions de Compose
        for s in svc.get("secrets", []):
            utilises.add(s["source"] if isinstance(s, dict) else s)
    for section in ("networks", "volumes", "secrets"):
        for v in (cfg.get(section) or {}).values():
            if isinstance(v, dict):
                v.pop("name", None)
    secrets = cfg.get("secrets") or {}
    for nom in list(secrets):
        if nom not in utilises:
            del secrets[nom]  # secret de construction (build_ca)
            continue
        f = secrets[nom].get("file", "")
        m = SECRET_RE.match(f)
        if m:
            secrets[nom]["file"] = "${" + m["var"] + ":?chemin absolu du fichier secret sur l'hôte}"
        elif not f.startswith("${") and not f.startswith("/"):
            sys.exit(f"Secret {nom} : chemin relatif {f!r} inutilisable dans Portainer")
    return cfg


def _scalaire(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    return json.dumps(str(v), ensure_ascii=False)  # chaîne entre guillemets doubles (YAML valide)


def yaml(v, indent: int = 0) -> list[str]:
    pad = "  " * indent
    lignes: list[str] = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, (dict, list)) and x:
                lignes.append(f"{pad}{k}:")
                lignes += yaml(x, indent + 1)
            else:
                lignes.append(f"{pad}{k}: {_scalaire(x) if not isinstance(x, (dict, list)) else ('{}' if isinstance(x, dict) else '[]')}")
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, dict) and x:
                sous = yaml(x, indent + 1)
                lignes.append(f"{pad}- {sous[0].lstrip()}")
                lignes += sous[1:]
            elif isinstance(x, list) and x:
                lignes.append(f"{pad}-")
                lignes += yaml(x, indent + 1)
            else:
                lignes.append(f"{pad}- {_scalaire(x)}")
    return lignes


def generer(complements: list[str], conversion: bool) -> str:
    cfg = autonome(compose_config(complements, conversion), conversion)
    return EN_TETE + "\n".join(yaml(cfg)) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--complement", action="append", default=[],
                    help="fichier complémentaire deploy/docker-compose.NOM.yml (répétable)")
    ap.add_argument("--sans-conversion", action="store_true", help="sans le convertisseur LibreOffice")
    ap.add_argument("--sortie", help=f"fichier produit (défaut : {FICHIER_DEFAUT.relative_to(ROOT)} ; - : sortie standard)")
    ap.add_argument("--verifier", action="store_true",
                    help="échec si le fichier par défaut diffère de la génération (aucune écriture)")
    a = ap.parse_args()
    texte = generer(a.complement, not a.sans_conversion)
    if a.verifier:
        if not FICHIER_DEFAUT.is_file() or FICHIER_DEFAUT.read_text(encoding="utf-8") != texte:
            sys.exit(f"{FICHIER_DEFAUT.relative_to(ROOT)} n'est plus à jour : relancer scripts/portainer-stack.py")
        print("Stack Portainer à jour.")
        return
    if a.sortie == "-":
        sys.stdout.write(texte)
        return
    out = Path(a.sortie) if a.sortie else FICHIER_DEFAUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(texte, encoding="utf-8")
    print(f"Stack écrite : {out}")


if __name__ == "__main__":
    main()
